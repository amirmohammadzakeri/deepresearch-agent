"""Research orchestration built on Microsoft Agent Framework.

Pipeline
--------
1. **Planner**     – decomposes the question into a *subject-sized queue* of
   subtopics. The number of topics is chosen from the question itself, not from
   how many researchers run at once.
2. **Researchers** – a fixed pool of worker agents drains that queue
   concurrently; each worker pulls the next subtopic, researches it with
   Firefox-backed ``web_search`` / ``read_page`` tools, and returns a sourced
   brief.
3. **Outliner**    – an agent turns the collected briefs into a report skeleton
   (a list of sections).
4. **Section writers** – the report is *not* produced by a single LLM call.
   Every section is written by its own tool-using agent that can carry out
   follow-up research to close gaps, and the sections are then stitched into one
   cited markdown report.
5. **Critic rounds** – a questioner sub-agent reviews the collected briefs for
   caveats (contradictions, unsupported claims, gaps against the question and
   the user's guidance) and plans follow-up topics; another research round
   drains them before the report is written.
6. **Citation pass** – sources are collected from the actual browser reads and
   the section drafts' URL citations are normalised to ``[n]``.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
from dataclasses import dataclass, field
from typing import Annotated, Any, Callable

from agent_framework import Agent, tool

from .config import settings
from .firefox import FirefoxMCP, SearchResult, get_browser
from .llm import critic_client, make_client, planner_client

logger = logging.getLogger("agents")

Emit = Callable[[dict[str, Any]], None]

# --------------------------------------------------------------------------- #
# data types
# --------------------------------------------------------------------------- #


@dataclass
class Subtopic:
    id: str
    title: str
    objective: str
    queries: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "objective": self.objective,
            "queries": self.queries,
        }


@dataclass
class Section:
    id: str
    title: str
    focus: str = ""
    subtopics: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "focus": self.focus,
            "subtopics": self.subtopics,
        }


@dataclass
class Source:
    url: str
    title: str
    subtopics: set[str] = field(default_factory=set)

    def as_dict(self) -> dict[str, Any]:
        from urllib.parse import urlparse

        return {
            "url": self.url,
            "title": self.title,
            "domain": urlparse(self.url).netloc,
            "subtopics": sorted(self.subtopics),
        }


# --------------------------------------------------------------------------- #
# planner
# --------------------------------------------------------------------------- #

PLANNER_INSTRUCTIONS = """You are the lead research planner for a deep-research agent.

Given a user's research question, produce a QUEUE of independent, non-overlapping research
topics that together fully answer it. The number of topics must fit the question: a narrow
question needs few, a broad or multi-faceted one needs many. Aim for {min_topics}-{max_topics}
topics, and use the higher end only when the question genuinely spans that many distinct angles.

Rules:
- Start wide, then narrow: every important angle of the question must be covered.
- Each topic must attack the question from a distinct angle (e.g. definitions/foundations,
  current state of the art, evidence & data, limitations/risks, practical guidance, key
  players, costs, regulation, comparisons, ...) and be answerable with web search + reading.
- Prefer specific, search-friendly framing over vague themes; give 1-3 seed queries per topic.

Return ONLY valid JSON, no prose, in exactly this shape:
{{"subtopics":[{{"id":"s1","title":"short title","objective":"one sentence describing what to determine","queries":["search query 1","search query 2"]}}]}}"""


async def make_plan(query: str, emit: Emit, guidance: str = "") -> list[Subtopic]:
    emit({"type": "status", "stage": "planning", "message": "Planning the research topics"})
    agent = Agent(
        client=planner_client(),
        name="Planner",
        instructions=PLANNER_INSTRUCTIONS.format(
            min_topics=settings.min_topics, max_topics=settings.max_topics
        ),
    )
    prompt = f"Research question:\n{query}\n\n"
    if guidance:
        prompt += f"User guidance (from clarifying questions):\n{guidance}\n\n"
    prompt += "Return the JSON plan now."
    try:
        result = await asyncio.wait_for(agent.run(prompt), timeout=settings.agent_timeout_seconds)
        raw = result.text or ""
        subtopics = _parse_plan(raw)
    except Exception as exc:  # noqa: BLE001
        logger.warning("planner failed: %s", exc)
        subtopics = []

    if not subtopics:
        subtopics = _fallback_plan(query)
    subtopics = subtopics[: settings.max_topics]
    emit({"type": "plan", "subtopics": [s.as_dict() for s in subtopics]})
    return subtopics


def _extract_json(raw: str) -> dict[str, Any] | None:
    """Extract the outermost JSON object from an LLM reply, if any.

    Tolerates code fences and surrounding prose; returns ``None`` when no valid
    JSON object can be recovered.
    """
    text = (raw or "").strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fence:
        text = fence.group(1).strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def _parse_plan(raw: str) -> list[Subtopic]:
    data = _extract_json(raw)
    if data is None:
        return []
    items = data.get("subtopics")
    if not isinstance(items, list):
        return []
    out: list[Subtopic] = []
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or f"Subtopic {i + 1}").strip()
        objective = str(item.get("objective") or title).strip()
        queries = [str(q).strip() for q in (item.get("queries") or []) if str(q).strip()]
        out.append(
            Subtopic(id=str(item.get("id") or f"s{i + 1}"), title=title,
                     objective=objective, queries=queries)
        )
    return out


_FALLBACK_ANGLES = [
    ("Foundations & definitions", "Define the core concepts, scope and history."),
    ("Current state of the art", "Establish what is known and the latest developments."),
    ("Evidence, data & examples", "Find concrete evidence, data points and case studies."),
    ("Key players & landscape", "Identify the main actors, products and approaches."),
    ("Comparisons & alternatives", "Compare the leading options and how they differ."),
    ("Costs & economics", "Gather cost, pricing and economic considerations."),
    ("Regulation & governance", "Cover rules, standards and governance questions."),
    ("Limitations, risks & open problems", "Identify trade-offs, failure modes and debates."),
    ("Practical guidance", "Gather actionable recommendations and best practices."),
    ("Outlook & future directions", "Establish likely near-term developments."),
]


def _fallback_plan(query: str) -> list[Subtopic]:
    n = max(1, min(settings.min_topics, settings.max_topics))
    angles = _FALLBACK_ANGLES[:n] if n <= len(_FALLBACK_ANGLES) else _FALLBACK_ANGLES
    return [
        Subtopic(id=f"s{i + 1}", title=t, objective=o, queries=[query])
        for i, (t, o) in enumerate(angles[:n])
    ]


# --------------------------------------------------------------------------- #
# clarification: ask the user to steer the research before it runs
# --------------------------------------------------------------------------- #

CLARIFY_INSTRUCTIONS = """You scope a deep-research task before it runs.

Given the user's research question, ask a few short questions whose answers would
materially change what the research should cover, emphasise or assume. Steer toward:
- the user's goal or the decision the research feeds into,
- the intended audience or required level of expertise,
- the desired scope (timeframe, geography, industry, depth vs breadth),
- source or evidence preferences (academic, official, practical, comparative).

Rules:
- Ask at most {max_questions} questions; fewer is fine, and none is acceptable if the
  question is already unambiguous.
- Only ask when the answer is genuinely uncertain from the question itself; never ask
  for something the user already stated.
- Each question is one short, self-contained sentence answerable in a few words.
- Never ask for personal or identifying information.
- If a preliminary web search is supplied, ground your questions in it: refer to concrete
  terms, organisations, tools, approaches or timeframes you actually saw, and ask which
  the user means or which matter most. Never invent options that are not in the results.
- Return ONLY valid JSON, no prose, in exactly this shape:
{{"questions":["question 1","question 2"]}}"""


async def _reconnaissance(query: str) -> str:
    """Run one quick web search to give the clarifier grounding; best-effort."""
    try:
        browser = await get_browser()
        results = await browser.search(query, settings.clarify_search_results)
    except Exception as exc:  # noqa: BLE001
        logger.warning("clarify reconnaissance search failed: %s", exc)
        return ""
    if not results:
        return ""
    lines: list[str] = []
    for i, r in enumerate(results, 1):
        lines.append(f"{i}. {r.title} — {r.url}")
        if r.snippet:
            lines.append(f"   {r.snippet}")
    return "\n".join(lines)


SEARCH_QUERY_INSTRUCTIONS = """You turn a user's research question into the single best
web-search query.

Rules:
- Output ONLY the query text — no quotes, no "Search query:" label, no explanation.
- Use 3-8 keywords or short phrases. Keep names, products, acronyms, versions and years.
- Drop filler and framing ("what are", "how do I", "best practices for", "please",
  "I want to understand", "can you").
- Keep the user's specific angle (e.g. "compared", "cost", "risks") if it is the point.
- Do not answer the question and do not add words the user did not imply."""

# Common English filler words dropped by the heuristic fallback.
_SEARCH_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "best", "but", "by", "can", "could",
    "do", "does", "for", "from", "how", "i", "in", "into", "is", "it", "its", "me",
    "my", "of", "on", "or", "should", "so", "some", "that", "the", "their", "them",
    "then", "there", "these", "this", "to", "understanding", "vs", "want", "was",
    "we", "what", "when", "where", "which", "who", "why", "will", "with", "would",
    "you", "your",
}


def _heuristic_search_query(query: str, max_words: int = 10) -> str:
    """Cheap fallback: strip filler words and cap the length."""
    words = re.findall(r"[A-Za-z0-9][A-Za-z0-9'./+-]*", query)
    kept = [w for w in words if w.lower() not in _SEARCH_STOPWORDS]
    if not kept:
        kept = words
    return " ".join(kept[:max_words]) or query.strip()


async def _search_query(query: str) -> str:
    """Distil a conversational question into a short, keyword-style search query.

    A long question ("What are the best practices for building multi-agent
    deep-research systems?") makes a poor DuckDuckGo query; this reduces it to its
    keywords before the reconnaissance search. Falls back to a heuristic on failure.
    """
    if not settings.clarify_distill_query:
        return query
    agent = Agent(
        client=planner_client(),
        name="QueryDistiller",
        instructions=SEARCH_QUERY_INSTRUCTIONS,
    )
    try:
        result = await asyncio.wait_for(
            agent.run(f"Research question:\n{query}\n\nSearch query:"),
            timeout=settings.agent_timeout_seconds,
        )
        text = (result.text or "").strip()
        for line in text.splitlines():
            line = line.strip().strip('"').strip("'")
            line = re.sub(r"^(?:search\s*query|query)\s*[:\-]\s*", "", line, flags=re.IGNORECASE)
            line = line.strip()
            if line:
                return line[:200]
    except Exception as exc:  # noqa: BLE001
        logger.warning("search-query distillation failed: %s", exc)
    return _heuristic_search_query(query)


async def make_clarifications(query: str) -> list[str]:
    """Ask the model for a few scoping questions that would sharpen this research.

    With ``CLARIFY_WITH_SEARCH`` on, the question is first distilled into a short
    search query and one reconnaissance search grounds the questions in what is
    actually on the web before they are generated.
    """
    if not query.strip():
        return []
    context = ""
    if settings.clarify_with_search:
        search_query = await _search_query(query)
        if search_query and search_query != query:
            logger.info("clarify search query: %r", search_query)
        context = await _reconnaissance(search_query)
    agent = Agent(
        client=planner_client(),
        name="Clarifier",
        instructions=CLARIFY_INSTRUCTIONS.format(max_questions=settings.max_clarifications),
    )
    prompt = f"Research question:\n{query}\n\n"
    if context:
        prompt += f"Preliminary web search results (for grounding):\n{context}\n\n"
    prompt += "Return the JSON questions now."
    try:
        result = await asyncio.wait_for(agent.run(prompt), timeout=settings.agent_timeout_seconds)
        return _parse_clarifications(result.text or "")
    except Exception as exc:  # noqa: BLE001
        logger.warning("clarifier failed: %s", exc)
        return []


def _parse_clarifications(raw: str) -> list[str]:
    text = (raw or "").strip()
    data = _extract_json(text)
    questions: list[str] = []
    if data is not None:
        items = data.get("questions")
        if isinstance(items, list):
            questions = [str(q).strip() for q in items if str(q).strip()]
    else:
        # tolerate a plain list of questions, one per line
        questions = [
            re.sub(r"^\s*(?:[-*\d.)\]]+)\s*", "", line).strip()
            for line in text.splitlines()
            if line.strip()
        ]
    # de-duplicate while preserving order, and honour the configured cap
    seen: set[str] = set()
    unique = [q for q in questions if not (q.lower() in seen or seen.add(q.lower()))]
    return unique[: max(1, settings.max_clarifications)]


def _format_guidance(clarifications: list[dict[str, Any]] | None) -> str:
    """Turn the user's answers to clarifying questions into a guidance block.

    Answers are collected as free text (usually one reply covering all questions),
    so they are folded in as a single binding note rather than parsed per question.
    """
    if not clarifications:
        return ""
    questions = [str(c.get("question") or "").strip() for c in clarifications]
    answers = [
        str(c.get("answer") or "").strip()
        for c in clarifications
        if str(c.get("answer") or "").strip()
    ]
    if not answers:
        return ""
    lines = [
        "The user was asked clarifying questions before this run and replied as follows.",
        "Treat this as binding guidance on scope, emphasis, audience and assumptions;",
        "it takes precedence over generic assumptions you would otherwise make.",
    ]
    asked = [q for q in questions if q]
    if asked:
        lines.append("Questions asked:")
        lines.extend(f"- {q}" for q in asked)
    lines.append(f"User's reply: {answers[0]}")
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# critic (questioner): review the briefs, find caveats, plan follow-up research
# --------------------------------------------------------------------------- #

CRITIC_INSTRUCTIONS = """You are the questioner — a critical reviewer for a deep-research agent.

You are given the user's research question, any binding user guidance, and the research
briefs collected so far. Your job is to find what the briefs do NOT yet establish:
- contradictions or disagreements between sources that the briefs left unresolved,
- claims presented without a source, or evidence that looks thin, outdated or second-hand,
- important angles of the question (or of the user's guidance) the briefs never covered,
- vagueness where a concrete fact, number, date or comparison is needed.

Rules:
- Ground every caveat in the briefs: say what is missing or conflicting, not generic advice.
- Only propose follow-up topics where new evidence would actually change the answer; an
  empty topic list is acceptable when the briefs already answer the question.
- At most {max_topics} topics; prefer fewer, sharper ones. Give 1-3 seed queries per topic.
- Return ONLY valid JSON, no prose, in exactly this shape:
{{"caveats":["one caveat per string"],"subtopics":[{{"id":"f1","title":"short title","objective":"one sentence describing what to determine","queries":["search query 1"]}}]}}"""


async def make_critique(
    query: str,
    subtopics: list[Subtopic],
    findings: dict[str, str],
    emit: Emit,
    guidance: str = "",
    round_no: int = 1,
) -> tuple[list[str], list[Subtopic]]:
    """Review the accumulated briefs for caveats and plan follow-up research.

    Returns ``(caveats, followup_subtopics)``; either may be empty. On failure the
    run degrades gracefully to the evidence already gathered.
    """
    emit(
        {
            "type": "status",
            "stage": "critic",
            "message": f"Reviewer checking the findings for caveats (round {round_no})",
        }
    )
    agent = Agent(
        client=critic_client(),
        name="Critic",
        instructions=CRITIC_INSTRUCTIONS.format(max_topics=settings.max_followup_topics),
    )
    prompt = f"Research question:\n{query}\n\n"
    if guidance:
        prompt += f"User guidance (from clarifying questions):\n{guidance}\n\n"
    prompt += f"Research briefs collected so far:\n{_brief_block(subtopics, findings)}\n\n"
    prompt += "Return the JSON critique now."
    try:
        result = await asyncio.wait_for(agent.run(prompt), timeout=settings.agent_timeout_seconds)
        caveats, followups = _parse_critique(result.text or "")
    except Exception as exc:  # noqa: BLE001
        logger.warning("critic round %d failed: %s", round_no, exc)
        emit({"type": "warning", "message": f"Critic round {round_no} failed: {exc}"})
        return [], []

    # Renumber so follow-up ids can never collide with planner ids across rounds.
    followups = [
        Subtopic(id=f"f{round_no}_{i + 1}", title=t.title, objective=t.objective, queries=t.queries)
        for i, t in enumerate(followups[: settings.max_followup_topics])
    ]
    emit({"type": "critique", "caveats": caveats})
    if followups:
        emit({"type": "followup_plan", "subtopics": [s.as_dict() for s in followups]})
    return caveats, followups


def _parse_critique(raw: str) -> tuple[list[str], list[Subtopic]]:
    data = _extract_json(raw)
    if data is None:
        return [], []
    caveats = [str(c).strip() for c in (data.get("caveats") or []) if str(c).strip()]
    items = data.get("subtopics")
    out: list[Subtopic] = []
    if isinstance(items, list):
        for i, item in enumerate(items):
            if not isinstance(item, dict):
                continue
            title = str(item.get("title") or f"Follow-up {i + 1}").strip()
            objective = str(item.get("objective") or title).strip()
            queries = [str(q).strip() for q in (item.get("queries") or []) if str(q).strip()]
            out.append(
                Subtopic(id=str(item.get("id") or f"f{i + 1}"), title=title,
                         objective=objective, queries=queries)
            )
    return caveats, out


# --------------------------------------------------------------------------- #
# tools (Firefox-backed) — shared by researchers and section writers
# --------------------------------------------------------------------------- #

RESEARCHER_INSTRUCTIONS = """You are a focused web-research subagent.

Objective: {objective}

Method:
- Search first, then open promising pages. Start wide with a search, then narrow.
- Prefer primary and authoritative sources (official docs, papers, reputable outlets).
- Avoid low-quality SEO/aggregator farms and encyclopedias when better sources exist.
- Budget: at most {max_searches} searches and {max_reads} page reads. Use them well.
- Do not fabricate. If evidence is missing or conflicting, say so.

Output (markdown, thorough):
- A detailed set of findings, each grounded in the sources you read. Favour depth over
  brevity: include concrete facts, numbers, names, dates, and the trade-offs or nuance you
  saw on the pages rather than one-line summaries.
- Cover every part of your objective; do not drop a sub-question for the sake of brevity.
- After each finding, cite the source URL in parentheses, e.g. (https://...).
- Call out disagreements, caveats and open questions between sources.
- End with a short "Bottom line".
Do not include a "Sources" section; the orchestrator collects sources automatically."""


def _make_tools(browser: FirefoxMCP, ctx: "AgentContext") -> list:
    @tool
    async def web_search(
        query: Annotated[str, "A concise web search query."],
    ) -> str:
        """Search the web and return a ranked list of results (title, URL, snippet)."""
        if ctx.searches >= settings.max_searches_per_agent:
            return (
                f"Search budget exhausted ({settings.max_searches_per_agent}). "
                "Use read_page on URLs you already have, or finish with current findings."
            )
        ctx.searches += 1
        ctx.emit({"type": "search", "subtopic": ctx.subtopic.id, "query": query})
        try:
            results = await browser.search(query, settings.search_max_results)
        except Exception as exc:  # noqa: BLE001
            logger.warning("search failed: %s", exc)
            # Resolve the "search" event we emitted above, otherwise the UI row
            # stays pending once the run moves on.
            ctx.emit(
                {
                    "type": "search_results",
                    "subtopic": ctx.subtopic.id,
                    "query": query,
                    "count": 0,
                    "results": [],
                }
            )
            return f"Search failed: {exc}. Try a different query or a direct URL."
        ctx.emit(
            {
                "type": "search_results",
                "subtopic": ctx.subtopic.id,
                "query": query,
                "count": len(results),
                "results": [r.as_dict() for r in results],
            }
        )
        if not results:
            return "No results found. Try different keywords or read a known URL directly."
        lines = [f"{i + 1}. {r.title}\n   {r.url}\n   {r.snippet}" for i, r in enumerate(results)]
        return "Search results:\n" + "\n".join(lines)

    @tool
    async def read_page(
        url: Annotated[str, "Full http(s) URL of the page to read."],
    ) -> str:
        """Open a web page and return its readable text content."""
        if ctx.reads >= settings.max_reads_per_agent:
            return (
                f"Read budget exhausted ({settings.max_reads_per_agent}). "
                "Finish with the evidence you already have."
            )
        ctx.reads += 1
        ctx.emit({"type": "read", "subtopic": ctx.subtopic.id, "url": url})
        try:
            page = await browser.read(url, settings.read_max_chars)
        except Exception as exc:  # noqa: BLE001
            logger.warning("read failed for %s: %s", url, exc)
            # Pair the "read" event above with a terminal read_done, otherwise
            # the UI row spins forever after the run (and report) move on.
            ctx.emit(
                {"type": "read_done", "subtopic": ctx.subtopic.id, "url": url, "title": url}
            )
            return f"Failed to read {url}: {exc}"
        title = page.title or url
        ctx.add_source(page.url, title)
        ctx.emit({"type": "read_done", "subtopic": ctx.subtopic.id, "url": page.url, "title": title})
        if not page.text:
            return f"Page at {page.url} returned no readable text."
        return f"Content of {page.url}:\n\n{page.text}"

    return [web_search, read_page]


# --------------------------------------------------------------------------- #
# research context
# --------------------------------------------------------------------------- #


class AgentContext:
    """Per-worker state: budgets, sources and event emission.

    ``subtopic`` is the unit the worker is currently acting on. For researchers
    it is a planned subtopic; for section writers it is a synthetic subtopic
    whose id is the report section id, so the UI can track it separately.
    """

    def __init__(self, subtopic: Subtopic, emit: Emit, sources: dict[str, Source]):
        self.subtopic = subtopic
        self.emit = emit
        self.sources = sources
        self.searches = 0
        self.reads = 0
        self.findings: str = ""

    def add_source(self, url: str, title: str) -> None:
        if url not in self.sources:
            self.sources[url] = Source(url=url, title=title)
        self.sources[url].subtopics.add(self.subtopic.id)


# --------------------------------------------------------------------------- #
# orchestration
# --------------------------------------------------------------------------- #


async def research(
    query: str,
    emit: Emit,
    clarifications: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run the full research pipeline. Returns the final report + sources.

    ``clarifications`` carries the user's answers to the pre-run clarifying
    questions; they are folded into the planner, researcher and writer prompts as
    guidance so the research is shaped by the user's intent.
    """
    emit({"type": "status", "stage": "starting", "message": "Starting research run"})
    browser = await get_browser()
    sources: dict[str, Source] = {}
    guidance = _format_guidance(clarifications)

    # 1) plan a queue of topics whose size is chosen from the question
    subtopics = await make_plan(query, emit, guidance)

    # 2) a fixed pool of researchers drains the queue
    findings = await _research_queue(query, subtopics, sources, emit, browser, guidance)

    # 3) critic rounds: a questioner reviews the briefs for caveats and plans
    #    follow-up topics; another research round drains them. Each round sees
    #    all briefs collected so far, so it can also flag what round 2 left open.
    for round_no in range(1, settings.critic_rounds + 1):
        _caveats, followups = await make_critique(
            query, subtopics, findings, emit, guidance, round_no
        )
        if not followups:
            break
        subtopics.extend(followups)
        findings.update(
            await _research_queue(query, followups, sources, emit, browser, guidance)
        )

    # 4) agentically compose the report, section by section
    report = await _compose_report(
        query, subtopics, findings, sources, emit, browser, guidance
    )

    sources_list = [s.as_dict() for s in sources.values()]
    return {"report": report, "sources": sources_list, "subtopics": [s.as_dict() for s in subtopics]}


async def _research_queue(
    query: str,
    subtopics: list[Subtopic],
    sources: dict[str, Source],
    emit: Emit,
    browser: FirefoxMCP,
    guidance: str = "",
) -> dict[str, str]:
    """Drain the subtopic queue with a bounded pool of researcher agents.

    The number of topics is decoupled from the pool size: ``max_concurrency``
    workers pull topics one at a time until the queue is empty, so a plan with
    many topics simply takes more rounds on the same workers.
    """
    queue: asyncio.Queue[Subtopic] = asyncio.Queue()
    for st in subtopics:
        queue.put_nowait(st)

    concurrency = max(1, min(settings.max_concurrency, len(subtopics)))
    emit(
        {
            "type": "status",
            "stage": "researching",
            "message": (
                f"{len(subtopics)} topics queued · {concurrency} researchers "
                "working through them"
            ),
        }
    )

    findings: dict[str, str] = {}

    async def worker(_wid: int) -> None:
        while True:
            try:
                st = queue.get_nowait()
            except asyncio.QueueEmpty:
                return

            ctx = AgentContext(st, emit, sources)
            emit({"type": "subagent_start", **st.as_dict()})
            agent = Agent(
                client=make_client(),
                name=f"Researcher_{st.id}",
                instructions=RESEARCHER_INSTRUCTIONS.format(
                    objective=st.objective,
                    max_searches=settings.max_searches_per_agent,
                    max_reads=settings.max_reads_per_agent,
                ),
                tools=_make_tools(browser, ctx),
                default_options=_chat_defaults(settings.researcher_max_tokens),
            )
            hint = (
                " Suggested starting queries: " + "; ".join(st.queries) + "."
                if st.queries
                else ""
            )
            prompt = f"Overall research question:\n{query}\n\n"
            if guidance:
                prompt += f"User guidance (from clarifying questions):\n{guidance}\n\n"
            prompt += (
                f"Your assigned topic [{st.id}] {st.title} — {st.objective}.{hint}\n\n"
                "Research this topic now and return your findings."
            )
            try:
                result = await asyncio.wait_for(
                    agent.run(prompt), timeout=settings.agent_timeout_seconds
                )
                text = (result.text or "").strip()
            except Exception as exc:  # noqa: BLE001
                logger.exception("research on %s failed: %s", st.id, exc)
                emit({"type": "warning", "message": f"Topic {st.id} failed: {exc}"})
                text = f"(research on this topic failed: {exc})"

            findings[st.id] = text
            ctx.findings = text
            emit({"type": "subagent_done", "subtopic": st.id, "chars": len(text)})
            queue.task_done()

    await asyncio.gather(*(worker(i) for i in range(concurrency)))
    return findings


# --------------------------------------------------------------------------- #
# agentic writer: outline -> section writers (with tools) -> assemble
# --------------------------------------------------------------------------- #

OUTLINE_INSTRUCTIONS = """You are the lead author planning a deep-research report.

Given a user's question and a set of research briefs, design the report's structure: a title
and an ordered list of sections. Each section must be substantial (a report section, not a
bullet), map to the briefs that support it, and together the sections must fully answer the
question.

Rules:
- Write a concise, descriptive report title (at most ~12 words). Never repeat the user's
  question verbatim and never use a multi-line title.
- Produce {max_sections} sections at most; fewer is fine if the material is thin.
- Order them logically (e.g. background -> core analysis -> comparisons -> risks -> outlook).
- Every section must be supported by the briefs provided (list their subtopic ids).
- Return ONLY valid JSON, no prose, in exactly this shape:
{{"title":"report title","sections":[{{"id":"r1","title":"section title","focus":"what this section must establish","subtopics":["s1","s2"]}}]}}"""

SECTION_INSTRUCTIONS = """You are writing ONE section of a larger deep-research report.

Overall question:
{query}

Section you must write: {title}
What this section must establish: {focus}

Method:
- The research briefs below are your primary evidence. You may run additional
  web_search / read_page calls to close gaps the briefs leave open, then write.
- Cite every source you rely on as a parenthesised URL, e.g. (https://...) — the
  application renumbers them into [n] automatically.
- Never invent facts, numbers or quotes.

Write ONLY this section's body in markdown:
- Start directly with the section's content. Never narrate your own process: no
  "Let me…", "I'll…", "Now I…", planning notes, or meta-commentary about closing
  gaps or reading pages — output only the finished section.
- Do not repeat the section title as a heading (it is added automatically).
- No document title and no "Sources"/"References" section.
- Use sub-headings, paragraphs and bullet lists as needed.
- Be detailed and concrete: include facts, numbers, names, dates and trade-offs.
- Favour depth over brevity; there is no length limit on this section."""

INTRO_INSTRUCTIONS = """You write the opening of a deep-research report. Given the user's
question and the section-by-section findings, write a short executive summary (1-3 tight
paragraphs) that states the headline conclusions and signposts the rest of the report.

Rules:
- No heading, no "Sources" section, no bullet lists, no process narration or preamble.
- Start directly with the summary.
- Do not invent facts; only use what is in the summaries.
- Be substantive but concise — this is an opener, not the report body."""


async def _compose_report(
    query: str,
    subtopics: list[Subtopic],
    findings: dict[str, str],
    sources: dict[str, Source],
    emit: Emit,
    browser: FirefoxMCP,
    guidance: str = "",
) -> str:
    brief_block = _brief_block(subtopics, findings)

    # a) outline
    emit({"type": "status", "stage": "outlining", "message": "Outlining the report"})
    title, sections = await _make_outline(query, subtopics, brief_block, emit, guidance)

    # b) write each section with its own tool-using agent (the report is built
    #    across many agent calls, not squeezed out of one)
    emit(
        {
            "type": "status",
            "stage": "writing",
            "message": f"Writing {len(sections)} report sections",
        }
    )
    contents = await _draft_sections(
        query, sections, subtopics, findings, sources, emit, browser, guidance
    )

    # c) a short opener, then assemble deterministically
    intro = await _write_intro(query, sections, contents, emit, guidance)

    body = _assemble(title, intro, sections, contents, sources)
    emit({"type": "report", "markdown": body, "source_count": len(sources)})
    return body


def _fallback_title(query: str) -> str:
    """Build a clean, single-line fallback title from the raw question.

    The question may span several lines/paragraphs; the report heading must not,
    so whitespace is collapsed and the title is trimmed to the first sentence.
    """
    q = re.sub(r"\s+", " ", (query or "").strip())
    if not q:
        return "Research report"
    head = re.split(r"(?<=[.!?])\s+", q)[0].strip() or q
    if len(head) > 120:
        head = head[:117].rstrip() + "…"
    return f"Research report: {head}"


async def _make_outline(
    query: str,
    subtopics: list[Subtopic],
    brief_block: str,
    emit: Emit,
    guidance: str = "",
) -> tuple[str, list[Section]]:
    title = _fallback_title(query)
    sections: list[Section] = []
    agent = Agent(
        client=make_client(),
        name="Outliner",
        instructions=OUTLINE_INSTRUCTIONS.format(max_sections=settings.max_report_sections),
        default_options=_chat_defaults(settings.writer_max_tokens),
    )
    prompt = f"Research question:\n{query}\n\n"
    if guidance:
        prompt += f"User guidance (from clarifying questions):\n{guidance}\n\n"
    prompt += f"Research briefs:\n{brief_block}\n\nReturn the JSON outline now."
    try:
        result = await asyncio.wait_for(agent.run(prompt), timeout=settings.agent_timeout_seconds)
        title, sections = _parse_outline(result.text or "", query)
    except Exception as exc:  # noqa: BLE001
        logger.warning("outliner failed: %s", exc)

    if not sections:
        # fallback: one section per subtopic
        sections = [
            Section(id=f"r{i + 1}", title=st.title, focus=st.objective, subtopics=[st.id])
            for i, st in enumerate(subtopics)
        ]
    sections = sections[: settings.max_report_sections]
    emit({"type": "outline", "sections": [s.as_dict() for s in sections]})
    return title, sections


def _parse_outline(raw: str, query: str) -> tuple[str, list[Section]]:
    fallback = _fallback_title(query)
    data = _extract_json(raw)
    if data is None:
        return fallback, []
    # Collapse whitespace: a model may echo a multi-line question into the title.
    title = re.sub(r"\s+", " ", str(data.get("title") or "").strip())
    if not title or len(title) > 200:
        title = fallback
    items = data.get("sections")
    if not isinstance(items, list):
        return title, []
    out: list[Section] = []
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        stitle = re.sub(r"\s+", " ", str(item.get("title") or f"Section {i + 1}").strip())
        focus = re.sub(r"\s+", " ", str(item.get("focus") or stitle).strip())
        subs = [str(s).strip() for s in (item.get("subtopics") or []) if str(s).strip()]
        out.append(Section(id=str(item.get("id") or f"r{i + 1}"), title=stitle, focus=focus,
                           subtopics=subs))
    return title, out


# Lines an LLM writes when it narrates its own process instead of the report.
_NARRATION_RE = re.compile(
    r"^(?:let me|let's|i'll|i will|i need|i should|i'm|i am|"
    r"now,? i\b|next,? i\b|first,? i\b|before writing|to close the gap|"
    r"to fill the gap|to cover the gap)\b",
    re.IGNORECASE,
)


def _norm_title(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def _clean_section_body(title: str, text: str) -> str:
    """Strip writer artefacts the model may prepend to a section.

    Removes a leading duplicate of the section title (added again by the
    assembler) and any leading block of process narration such as
    ``"Let me capture the remaining content..."``. Only the leading region is
    touched, so body prose that happens to contain such phrases is preserved.
    """
    text = (text or "").strip()
    if not text:
        return text
    lines = text.splitlines()
    target = _norm_title(title)
    while lines:
        first = lines[0].strip()
        if not first:
            lines.pop(0)
            continue
        heading_text = re.sub(r"^#{1,6}\s*", "", first)
        if target and _norm_title(heading_text) == target:
            lines.pop(0)
            continue
        if not first.startswith("#") and _NARRATION_RE.match(first):
            lines.pop(0)
            continue
        break
    cleaned = re.sub(r"\n{3,}", "\n\n", "\n".join(lines).strip())
    return cleaned


async def _draft_sections(
    query: str,
    sections: list[Section],
    subtopics: list[Subtopic],
    findings: dict[str, str],
    sources: dict[str, Source],
    emit: Emit,
    browser: FirefoxMCP,
    guidance: str = "",
) -> dict[str, str]:
    """Write every section, with a bounded number of section agents at once."""
    by_id = {st.id: st for st in subtopics}
    contents: dict[str, str] = {}

    concurrency = max(1, min(settings.max_concurrency, len(sections)))
    queue: asyncio.Queue[Section] = asyncio.Queue()
    for sec in sections:
        queue.put_nowait(sec)

    async def worker(_wid: int) -> None:
        while True:
            try:
                sec = queue.get_nowait()
            except asyncio.QueueEmpty:
                return

            briefs = _section_briefs(sec, by_id, findings)
            ctx = AgentContext(
                Subtopic(id=sec.id, title=sec.title, objective=sec.focus), emit, sources
            )
            emit({"type": "section_start", "section": sec.id, "title": sec.title})
            agent = Agent(
                client=make_client(),
                name=f"Section_{sec.id}",
                instructions=SECTION_INSTRUCTIONS.format(
                    query=query, title=sec.title, focus=sec.focus
                ),
                tools=_make_tools(browser, ctx),
                default_options=_chat_defaults(settings.section_max_tokens),
            )
            prompt = ""
            if guidance:
                prompt += f"User guidance (from clarifying questions):\n{guidance}\n\n"
            prompt += (
                f"Evidence briefs for your section:\n\n{briefs}\n\n"
                f"Write the section '{sec.title}' now."
            )
            try:
                result = await asyncio.wait_for(
                    agent.run(prompt), timeout=settings.agent_timeout_seconds * 2
                )
                text = (result.text or "").strip()
            except Exception as exc:  # noqa: BLE001
                logger.exception("section %s failed: %s", sec.id, exc)
                emit({"type": "warning", "message": f"Section {sec.id} failed: {exc}"})
                text = briefs
            contents[sec.id] = _clean_section_body(sec.title, text)
            emit({"type": "section_done", "section": sec.id, "chars": len(text)})
            queue.task_done()

    await asyncio.gather(*(worker(i) for i in range(concurrency)))
    return contents


def _section_briefs(
    section: Section, by_id: dict[str, Subtopic], findings: dict[str, str]
) -> str:
    chosen = [by_id[s] for s in section.subtopics if s in by_id]
    if not chosen:
        chosen = list(by_id.values())
    parts = []
    for st in chosen:
        text = (findings.get(st.id) or "").strip() or "(no findings)"
        parts.append(f"### {st.title}\n[subtopic {st.id}] {st.objective}\n\n{text}")
    return "\n\n".join(parts) or "(no briefs available)"


async def _write_intro(
    query: str,
    sections: list[Section],
    contents: dict[str, str],
    emit: Emit,
    guidance: str = "",
) -> str:
    summaries = []
    for sec in sections:
        body = (contents.get(sec.id) or "").strip()
        if body:
            summaries.append(f"## {sec.title}\n{body[:800]}")
    if not summaries:
        return ""
    try:
        agent = Agent(
            client=make_client(),
            name="Intro",
            instructions=INTRO_INSTRUCTIONS,
            default_options=_chat_defaults(settings.writer_max_tokens),
        )
        prompt = f"Research question:\n{query}\n\n"
        if guidance:
            prompt += f"User guidance (from clarifying questions):\n{guidance}\n\n"
        prompt += "\n\n".join(summaries) + "\n\nWrite the executive summary now."
        result = await asyncio.wait_for(agent.run(prompt), timeout=settings.agent_timeout_seconds)
        return (result.text or "").strip()
    except Exception as exc:  # noqa: BLE001
        logger.warning("intro failed: %s", exc)
        return ""


def _assemble(
    title: str,
    intro: str,
    sections: list[Section],
    contents: dict[str, str],
    sources: dict[str, Source],
) -> str:
    title = re.sub(r"\s+", " ", (title or "").strip()) or "Research report"
    parts: list[str] = [f"# {title}"]
    if intro:
        parts.append(intro)
    for sec in sections:
        body = (contents.get(sec.id) or "").strip()
        if not body:
            continue
        parts.append(f"## {sec.title}\n\n{body}")
    body = "\n\n".join(parts).strip()

    source_list = list(sources.values())
    body = _normalize_citations(body, source_list)
    if source_list:
        lines = [
            f"- [{i + 1}] {s.title or s.url} — {s.url}"
            for i, s in enumerate(source_list)
        ]
        body = body.rstrip() + "\n\n## Sources\n\n" + "\n".join(lines)
    return body


def _normalize_citations(text: str, sources: list[Source]) -> str:
    """Rewrite URL citations into [n] matching the appended source list."""
    index = {s.url: i + 1 for i, s in enumerate(sources)}
    # longest URLs first so a shorter URL doesn't clip a longer one
    ordered = sorted(sources, key=lambda s: len(s.url), reverse=True)
    for s in ordered:
        n = index[s.url]
        url = s.url
        # markdown link [label](url) -> label [n]
        text = re.sub(
            r"\[([^\]]*)\]\(\s*" + re.escape(url) + r"\s*\)",
            lambda m: f"{m.group(1).strip()} [{n}]" if m.group(1).strip() else f"[{n}]",
            text,
        )
        text = text.replace(f"(<{url}>)", f"[{n}]")
        text = text.replace(f"({url})", f"[{n}]")
        text = text.replace(f"[{url}]", f"[{n}]")
        text = text.replace(f"<{url}>", f"[{n}]")
        text = text.replace(url, f"[{n}]")
    return text


def _brief_block(subtopics: list[Subtopic], findings: dict[str, str]) -> str:
    parts = []
    for st in subtopics:
        text = (findings.get(st.id) or "").strip() or "(no findings)"
        parts.append(f"### {st.title}\n[subtopic {st.id}] {st.objective}\n\n{text}")
    return "\n\n".join(parts) or "(no findings)"


def _chat_defaults(max_tokens: int) -> dict[str, Any] | None:
    """Build Agent default_options, setting a token ceiling only when configured.

    ``max_tokens <= 0`` means "no limit from us" — the provider default applies,
    so we do not accidentally cap a model that could write more.
    """
    if max_tokens and max_tokens > 0:
        return {"max_tokens": max_tokens}
    return None
