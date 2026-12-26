"""Project configuration: TOML template, validation, effective snapshots (PLAN §18.3)."""
from __future__ import annotations

import hashlib
import json
import re
import tomllib
from pathlib import Path

from .errors import UsageError

CONFIG_TEMPLATE = """\
schema_version = 1

[project]
name = "Author — Main Work"
target_language = "de"        # BCP 47
commentary_language = "en"    # independent of target_language
outputs = ["translation", "commentary"]

[source]
document_id = "doc_..."       # assigned by `et book import`

[author_kb]
ids = []

[generation]
working_language = "en"
translation_group_passages = 6
provider = "fixture"          # fixture | openai (credentials via ET_OPENAI_API_KEY)
orchestrator = "maf"          # maf | direct (ablation baseline)
generation_model = "gpt-4.1-mini"
embedding_model = "text-embedding-3-small"

[retrieval]
mode = "same_book_cross_corpus"   # same_book | same_book_cross_corpus
cross_corpus_k = 8
evidence_token_budget = 12000

[review]
allow_draft_export = false

[revision]
auto_reopen_existing_decision_mismatch = true
max_revisions_per_unit = 3
max_cascade_depth = 2
max_automated_revisions_per_book = 40

[budget]
max_model_calls_per_book = 2000
max_tokens_per_book = 8000000
max_wall_clock_minutes = 360

[worker]
mode = "foreground"
concurrency = 1
lease_seconds = 900

[export]
directory = "exports"
formats = ["md", "json"]
include_evidence = true
"""

KNOWN_KEYS = {
    "schema_version",
    "project.name", "project.target_language", "project.commentary_language", "project.outputs",
    "source.document_id",
    "author_kb.ids",
    "generation.working_language", "generation.translation_group_passages",
    "generation.provider", "generation.generation_model", "generation.embedding_model",
    "generation.orchestrator",
    "retrieval.mode", "retrieval.cross_corpus_k", "retrieval.evidence_token_budget",
    "review.allow_draft_export",
    "revision.auto_reopen_existing_decision_mismatch", "revision.max_revisions_per_unit",
    "revision.max_cascade_depth", "revision.max_automated_revisions_per_book",
    "budget.max_model_calls_per_book", "budget.max_tokens_per_book",
    "budget.max_wall_clock_minutes",
    "worker.mode", "worker.concurrency", "worker.lease_seconds",
    "export.directory", "export.formats", "export.include_evidence",
}

OUTPUT_TYPES = {"translation", "commentary"}
PROVIDERS = {"fixture", "openai"}
ORCHESTRATORS = {"maf", "direct"}
RETRIEVAL_MODES = {"same_book", "same_book_cross_corpus"}


BCP47_RE = re.compile(r"^[a-zA-Z]{2,3}(-[a-zA-Z0-9]+)*$")


def _flatten(cfg: dict, prefix: str = "") -> dict[str, object]:
    flat: dict[str, object] = {}
    for k, v in cfg.items():
        key = f"{prefix}{k}"
        if isinstance(v, dict):
            flat.update(_flatten(v, prefix=key + "."))
        else:
            flat[key] = v
    return flat


def validate_config(raw: dict) -> dict:
    """Validate a parsed TOML config dict; return it unchanged when valid."""
    flat = _flatten(raw)
    unknown = sorted(set(flat) - KNOWN_KEYS)
    if unknown:
        raise UsageError(f"unknown configuration keys: {', '.join(unknown)}")

    if raw.get("schema_version") != 1:
        raise UsageError(f"schema_version must be 1, got {raw.get('schema_version')!r}")

    proj = raw.get("project", {})
    for tag_key in ("target_language", "commentary_language"):
        tag = proj.get(tag_key, "")
        if not isinstance(tag, str) or not BCP47_RE.match(tag):
            raise UsageError(f"project.{tag_key}: {tag!r} is not a valid BCP 47 language tag")

    outputs = proj.get("outputs", ["translation", "commentary"])
    if not isinstance(outputs, list) or any(o not in OUTPUT_TYPES for o in outputs):
        raise UsageError("project.outputs must be a subset of ['translation', 'commentary']")

    gen = raw.get("generation", {})
    if "provider" in gen and gen["provider"] not in PROVIDERS:
        raise UsageError(f"generation.provider must be one of {sorted(PROVIDERS)}")
    if "orchestrator" in gen and gen["orchestrator"] not in ORCHESTRATORS:
        raise UsageError(f"generation.orchestrator must be one of {sorted(ORCHESTRATORS)}")
    n = gen.get("translation_group_passages", 6)
    if not isinstance(n, int) or not 1 <= n <= 50:
        raise UsageError("generation.translation_group_passages must be an integer in [1, 50]")

    retr = raw.get("retrieval", {})
    if "mode" in retr and retr["mode"] not in RETRIEVAL_MODES:
        raise UsageError(f"retrieval.mode must be one of {sorted(RETRIEVAL_MODES)}")

    for section, key in (("budget", "max_model_calls_per_book"), ("budget", "max_tokens_per_book")):
        v = raw.get(section, {}).get(key, 0)
        if not isinstance(v, int) or v < 0:
            raise UsageError(f"{section}.{key} must be a non-negative integer (0 = no automated spend)")

    formats = raw.get("export", {}).get("formats", ["md"])
    if not isinstance(formats, list) or any(f not in ("md", "json") for f in formats):
        raise UsageError("export.formats must be a subset of ['md', 'json']")

    return raw


def load_config(path: Path) -> dict:
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise UsageError(f"config file not found: {path}")
    except tomllib.TOMLDecodeError as e:
        raise UsageError(f"invalid TOML in {path}: {e}")
    return validate_config(raw)


def config_hash(raw: dict) -> str:
    canonical = json.dumps(raw, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]
