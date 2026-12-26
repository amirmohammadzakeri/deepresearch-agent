"""Configuration for the deep-research agent.

Loads settings from environment / .env. Defaults target the OpenCode
provider currently in use (mohaymen gateway) and the Firefox MCP server
used for web search and browsing.
"""
from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(REPO_ROOT / ".env")


def _default_npx() -> str:
    """Locate npx.cmd on Windows, npx elsewhere."""
    if os.name == "nt":
        for candidate in (
            r"C:\Program Files\nodejs\npx.cmd",
            r"C:\Program Files (x86)\nodejs\npx.cmd",
        ):
            if Path(candidate).exists():
                return candidate
    found = shutil.which("npx")
    return found or "npx"


def _default_firefox_profile() -> str:
    return str(Path(os.environ.get("USERPROFILE", str(Path.home()))) / ".deep-research" / "firefox-profile")


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class Settings:
    # --- LLM (OpenCode provider) ---
    llm_base_url: str = os.environ.get(
        "LLM_BASE_URL", "https://ai-gateway.cloud.mohaymen.ir/v1"
    )
    llm_api_key: str = os.environ.get("LLM_API_KEY") or os.environ.get("LLM_KEY", "")
    llm_model: str = os.environ.get("LLM_MODEL", "deepseek/deepseek-v4.1-flash")
    # Cheaper/faster model for the planner; falls back to the main model.
    planner_model: str = os.environ.get("PLANNER_MODEL", "")
    # Model for the critic (questioner) sub-agent; falls back to the main model.
    critic_model: str = os.environ.get("CRITIC_MODEL", "")

    # --- Research behaviour ---
    # The number of research topics is chosen by the planner from the question
    # (a queue), NOT tied to how many researchers run at once. `max_concurrency`
    # is the size of the worker pool that drains that queue.
    min_topics: int = int(os.environ.get("MIN_TOPICS", "5"))
    max_topics: int = int(os.environ.get("MAX_TOPICS", "12"))
    max_concurrency: int = int(
        os.environ.get("MAX_CONCURRENCY") or os.environ.get("MAX_SUBAGENTS") or "3"
    )
    min_subagents: int = int(os.environ.get("MIN_SUBAGENTS", "3"))  # legacy, unused
    max_subagents: int = int(os.environ.get("MAX_SUBAGENTS", "3"))  # legacy alias
    max_searches_per_agent: int = int(os.environ.get("MAX_SEARCHES_PER_AGENT", "3"))
    max_reads_per_agent: int = int(os.environ.get("MAX_READS_PER_AGENT", "5"))
    # Before a run starts, the agent asks the user a few scoping questions and
    # folds the replies into the planner/writer prompts as guidance.
    ask_clarifications: bool = _env_bool("ASK_CLARIFICATIONS", True)
    max_clarifications: int = int(os.environ.get("MAX_CLARIFICATIONS", "3"))
    # ...and runs one reconnaissance search first so those questions are
    # grounded in what is actually on the web (adds browser latency).
    clarify_with_search: bool = _env_bool("CLARIFY_WITH_SEARCH", True)
    clarify_search_results: int = int(os.environ.get("CLARIFY_SEARCH_RESULTS", "5"))
    # Distil a long question into a short keyword search query before that search.
    clarify_distill_query: bool = _env_bool("CLARIFY_DISTILL_QUERY", True)
    # After the first research round, a critic (questioner) sub-agent reviews the
    # briefs for caveats (contradictions, gaps, unsupported claims) and turns
    # them into follow-up subtopics for another research round. 0 disables it.
    critic_rounds: int = int(os.environ.get("CRITIC_ROUNDS", "1"))
    max_followup_topics: int = int(os.environ.get("MAX_FOLLOWUP_TOPICS", "5"))
    read_max_chars: int = int(os.environ.get("READ_MAX_CHARS", "12000"))
    search_max_results: int = int(os.environ.get("SEARCH_MAX_RESULTS", "8"))
    agent_timeout_seconds: int = int(os.environ.get("AGENT_TIMEOUT_SECONDS", "600"))
    # The agentic writer drafts the report section by section. Cap how many
    # sections the outline may produce.
    max_report_sections: int = int(os.environ.get("MAX_REPORT_SECTIONS", "8"))
    # Output-length ceilings in tokens. 0 means "do not send a limit" — the
    # model/provider decides, so the report is bounded only by the evidence.
    # Set a positive value to cap (or to push past a low provider default).
    researcher_max_tokens: int = int(os.environ.get("RESEARCHER_MAX_TOKENS", "0"))
    writer_max_tokens: int = int(os.environ.get("WRITER_MAX_TOKENS", "0"))
    section_max_tokens: int = int(os.environ.get("SECTION_MAX_TOKENS", "0"))

    # --- Firefox MCP (search + browse backend) ---
    firefox_command: str = os.environ.get("FIREFOX_MCP_COMMAND") or _default_npx()
    firefox_package: str = os.environ.get("FIREFOX_MCP_PACKAGE", "@mozilla/firefox-mcp@latest")
    firefox_profile: str = os.environ.get("FIREFOX_PROFILE") or _default_firefox_profile()
    firefox_viewport: str = os.environ.get("FIREFOX_VIEWPORT", "1280x720")
    firefox_headless: bool = _env_bool("FIREFOX_HEADLESS", True)
    firefox_start_url: str = os.environ.get("FIREFOX_START_URL", "about:blank")
    # Optional corporate proxy (mirrors the OpenCode firefox MCP config).
    proxy_host: str = os.environ.get("PROXY_HOST", "")
    proxy_port: str = os.environ.get("PROXY_PORT", "")
    tool_timeout_seconds: int = int(os.environ.get("FIREFOX_TOOL_TIMEOUT_SECONDS", "120"))

    # --- Persistence ---
    # Each finished run is written here as <run_id>.md (report) and
    # <run_id>.json (full snapshot: report, sources, subtopics).
    runs_dir: str = os.environ.get("RUNS_DIR") or str(REPO_ROOT / "runs")

    # --- Platform projects ---
    # Registry for platform-level projects (JSON store) that group research
    # runs, translation jobs, and the books imported into each project.
    platform_data_dir: str = os.environ.get("PLATFORM_DATA_DIR", "") or str(REPO_ROOT / "platform")

    # --- Translation agent ---
    # Library root for the translation engine: imported DOCX sources, the
    # SQLite state database, and export bundles live here.
    translation_library_dir: str = os.environ.get(
        "TRANSLATION_LIBRARY_DIR", ""
    ) or str(REPO_ROOT / "library")
    # Default generation model for translation projects; a project's TOML
    # config (`generation.generation_model`) overrides it.
    translation_model: str = os.environ.get("TRANSLATION_MODEL", "")

    # --- Web servers ---
    frontend_dist: str = str(REPO_ROOT / "frontend" / "dist")
    allowed_origins: list[str] = field(
        default_factory=lambda: [
            o.strip()
            for o in os.environ.get(
                "ALLOWED_ORIGINS",
                "http://localhost:5173,http://127.0.0.1:5173",
            ).split(",")
            if o.strip()
        ]
    )

    def firefox_args(self) -> list[str]:
        args = [self.firefox_command, "-y", self.firefox_package]
        if self.firefox_profile:
            args += ["--profilePath", self.firefox_profile]
        if self.firefox_viewport:
            args += ["--viewport", self.firefox_viewport]
        if self.firefox_headless:
            args.append("--headless")
        args += ["--toolPreset", "slim", "--startUrl", self.firefox_start_url]
        if self.proxy_host and self.proxy_port:
            args += [
                "--pref", "network.proxy.type=1",
                "--pref", f"network.proxy.http={self.proxy_host}",
                "--pref", f"network.proxy.http_port={self.proxy_port}",
                "--pref", f"network.proxy.ssl={self.proxy_host}",
                "--pref", f"network.proxy.ssl_port={self.proxy_port}",
                "--pref", "network.proxy.share_proxy_settings=true",
            ]
        return args


settings = Settings()
