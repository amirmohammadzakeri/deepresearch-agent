# Researcher Agent Platform

A single web app hosting **agents built for researchers**, each with its own UI, served by one
FastAPI backend with one shared frontend. Two agents ship today:

- **Deep Research** (`#/`) — answers questions by planning a queue of research topics, draining
  it with a pool of researcher agents over the live web, and building a cited report section by
  section, with live progress streaming in the browser.
- **Expert Translation** (`#/translation`) — an author-aware translation & commentary engine:
  import a philosophical/scientific book (.docx), draft translation + commentary passage-group
  by passage-group with deterministic quality checks, resolve the human review queue, and
  export versioned, checksummed bundles. Designed around a full spec in
  [docs/translation/PLAN.md](docs/translation/PLAN.md).

```
question ─▶ clarify ─▶ planner ─▶ topic queue ─▶ researcher pool ─▶ briefs ─▶ critic ─▶ follow-up queue ─▶ outliner ─▶ section writers ─▶ assemble
            (ask user  (N topics)  (size from   (MAX_CONCURRENCY   (per-topic) (finds     (another drain     (sections)  (tool-using, can    (+ sources)
             to guide)               the question)  workers pull)                             caveats,   round, CRITIC_ROUNDS)             do follow-ups)
                                                                                                plans gaps)
```

```
.docx ─▶ import/segment ─▶ passage groups ─▶ evidence pack ─▶ analyst ─▶ translator + commentary writer ─▶ deterministic checks ─▶ review queue ─▶ export bundle
                                      (SQLite + FTS5 library)                                        (failures open      (version-exact    (manifest +
                                                                                                      review tasks)       approvals)        checksums)
```

| Layer | Technology |
| --- | --- |
| LLM | Shared OpenAI-compatible gateway (`LLM_BASE_URL` / `LLM_KEY` in `.env`) |
| Multi-agent orchestration | **Microsoft Agent Framework** (research: `Agent` + `@tool`; translation: `MafGateway` adapter with a direct-call ablation mode) |
| Web search & browsing | **Firefox MCP** (`@mozilla/firefox-mcp`) driven over JSON-RPC/stdio (research agent) |
| Translation state | **SQLite (WAL + FTS5)** as the sole durable authority for the translation library |
| Backend | Python · FastAPI · SSE streaming |
| Frontend | React · Vite · assistant-ui · Tailwind v4 |

## Why this design

Research on the current state of the art converged on the same shape, which this project follows:

- **Clarify/plan → queue → drain → synthesise.** A single planner decides how many topics the
  question needs (not how many agents exist). A fixed pool of researchers pulls topics off the
  queue, so a 12-topic question still runs on, say, 3 workers.
- **Iterative search → read → judge → refine**, not one-shot RAG.
- **Compress before synthesis.** Researchers return sourced briefs so the writer works from
  distilled evidence rather than raw pages.
- **Agentic report writing.** The report is *not* one LLM call: an outliner designs the
  structure, then each section is written by its own tool-using agent (which can run extra
  searches/reads to close gaps), and the sections are assembled deterministically.
- **Citations from real reads.** Sources are collected from the pages the agents actually
  opened; section drafts cite URLs, which are normalised to `[n]` and matched with a
  deterministic source list.

## Requirements

- Python 3.12+ and Node.js 18+.
- A valid LLM key for the OpenAI-compatible gateway (set as `LLM_KEY`).
- Firefox is launched automatically by the MCP server (research agent only).

## Setup

```powershell
# 1) Python environment
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 2) Configuration
copy .env.example .env
# then edit .env and set LLM_KEY (the gateway key already used by OpenCode)

# 3) Frontend build
cd frontend
npm install
npm run build
cd ..
```

## Run

```powershell
# From the repository root. FastAPI serves the built frontend at http://127.0.0.1:8000
cd backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open <http://127.0.0.1:8000>.

For frontend development with hot reload:

```powershell
cd frontend
npm run dev        # http://localhost:5173, proxies /api to the backend on :8000
```

## API

Both agents are served by one app. `GET /api/agents` lists the registered agents.

### Research agent

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/api/health` | Model + configuration info |
| `POST` | `/api/clarify` | Body `{"query": "..."}` → `{"questions": [...]}` scoping questions |
| `POST` | `/api/research` | Body `{"query": "...", "clarifications": [{"question":"...","answer":"..."}]}` → `{"run_id": "..."}` |
| `GET` | `/api/research/{run_id}` | Current state (report, sources, status) |
| `GET` | `/api/research/{run_id}/events` | Server-Sent Events stream of progress |

Event types streamed over SSE: `status`, `clarifying`, `plan`, `subagent_start`, `search`,
`search_results`, `read`, `read_done`, `subagent_done`, `critique`, `followup_plan`,
`outline`, `section_start`, `section_done`, `warning`, `report`, `sources`, `done`, `error`.

### Guided research flow

Before a run starts, the frontend calls `POST /api/clarify` so the agent can ask a few
scoping questions. The questions render inline in the thread through an assistant-ui
**human-in-the-loop tool** (`ask_clarifications`): the run pauses, the user fills in an
answer per question (or skips), and the answers are sent as `clarifications` on
`POST /api/research`. The pipeline folds them into the planner, researcher, outliner and
writer prompts as guidance, so the report reflects the user's intent (goal, audience,
scope, source preferences). Set `ASK_CLARIFICATIONS=false` to disable the step entirely.

With `CLARIFY_WITH_SEARCH=true` (the default), one reconnaissance search runs first and its
results are given to the clarifier, so the questions name concrete tools, terms and
approaches from the actual web instead of being generated from the query's wording alone.
The question is first distilled into a short keyword query (`CLARIFY_DISTILL_QUERY`) so a
long conversational question searches well; `CLARIFY_SEARCH_RESULTS` caps how many results
feed the clarifier. Set `CLARIFY_WITH_SEARCH=false` to ask questions without searching.

### Critic rounds (questioner sub-agent)

After the first research round drains, a **critic sub-agent** reads all the briefs together
with the question and the user's guidance and hunts for caveats: contradictions between
sources, unsupported claims, gaps against the question or guidance, and thin or outdated
evidence. Each caveat is flagged in the sidebar ("Reviewer caveats"), and where new
evidence would actually change the answer the critic plans follow-up topics (`f…` ids) that
join the topic queue for another research round by the same worker pool. The outliner and
section writers then see round-1 and follow-up briefs alike.

`CRITIC_ROUNDS` (default `1`) controls how many critique → re-research cycles run; each
round reviews everything collected so far, so it can also flag what the previous round left
open. `MAX_FOLLOWUP_TOPICS` caps the follow-ups per round, `CRITIC_MODEL` picks a
cheaper/faster model for the critic, and `CRITIC_ROUNDS=0` skips the step entirely (the
pipeline then behaves exactly as before). If the critic fails or finds nothing, the run
continues on the evidence already gathered.

### Translation agent

The translation engine is a synchronous, SQLite-backed service; the FastAPI layer
(`backend/app/translation/translation_api.py`) is a thin adapter over it — one endpoint per
service operation, the same discipline the design doc mandates. Long runs execute on a worker
thread and report through the same SSE pattern as research runs.

| Method | Path | Description |
| --- | --- | --- |
| `POST` | `/api/translation/books` | Upload a .docx → segmentation + generation groups |
| `GET` | `/api/translation/books` / `GET /books/{id}` · `DELETE /books/{id}` | Inspect / remove imported books |
| `POST` / `GET` | `/api/translation/projects` | Create (validated config) / list projects |
| `GET` | `/api/translation/projects/{id}` | Project + config + coverage status |
| `POST` | `/api/translation/projects/{id}/runs` | Body `{"dry_run": bool}` — plan only, or run on a worker thread |
| `GET` | `/api/translation/runs/{id}` / `GET /runs/{id}/events` | Run state / SSE progress (`start`, `progress`, `done`, `error`) |
| `GET` | `/api/translation/review/queue` / `GET /review/tasks/{id}` | Human review queue and task detail (output text, checks, evidence) |
| `POST` | `/api/translation/review/tasks/{id}/decide` | `approve` / `reject` / `dispute` / `annotate` / `edit` (version-exact) |
| `GET` / `POST` | `/api/translation/glossary` (+ `/glossary/{id}/approve`) | Locked term→rendering entries per sense and language |
| `POST` | `/api/translation/exports` | Labelled, checksummed export bundle (refuses unapproved reviewed exports) |
| `GET` | `/api/translation/projects/{id}/exports[/...]` | List bundles / download files |
| `POST` | `/api/translation/proposals/{id}/triage`, `/decisions/{id}/resolve` | Non-linear revision work graph |

Key engine properties (details in `docs/translation/PLAN.md`):

- **Structured role calls.** analyst → shared comprehension brief → translator and
  commentary-writer branches; every role call is JSON-schema-checked before handoff. The
  `MafGateway` adapter runs each call through a fixed two-executor Agent-Framework workflow;
  `orchestrator = "direct"` is the ablation baseline.
- **Deterministic checks** on every artifact (passage coverage/alignment, glossary-by-sense,
  citation resolution and quote fidelity, non-empty output). Failures open review tasks
  automatically instead of silently passing.
- **Human review is version-exact.** Every decision names the output version it decides;
  edits create a new version whose approval is not inherited; idempotency keys make replayed
  decisions no-ops.
- **Exports refuse unapproved material** (`review.allow_draft_export` gates draft bundles) and
  carry a SHA-256 manifest with per-passage provenance and approval records.
- **Offline testing:** `provider = "fixture"` is a deterministic offline LLM, so the whole
  import → run → review → export flow runs with no API key.

## Configuration

All settings are environment variables (see `.env.example`). Key ones:

| Variable | Default | Purpose |
| --- | --- | --- |
| `LLM_KEY` / `LLM_API_KEY` | — | Gateway API key |
| `LLM_BASE_URL` | `https://ai-gateway.cloud.mohaymen.ir/v1` | OpenAI-compatible endpoint |
| `LLM_MODEL` | `deepseek/deepseek-v4.1-flash` | Model for researchers and writer |
| `MIN_TOPICS` / `MAX_TOPICS` | `5` / `12` | Range for the planner's topic queue |
| `MAX_CONCURRENCY` | `3` | Size of the researcher worker pool |
| `ASK_CLARIFICATIONS` | `true` | Ask the user scoping questions before the run |
| `MAX_CLARIFICATIONS` | `3` | Cap on clarifying questions asked |
| `CLARIFY_WITH_SEARCH` | `true` | Run one reconnaissance search to ground the questions |
| `CLARIFY_SEARCH_RESULTS` | `5` | Results kept from that reconnaissance search |
| `CLARIFY_DISTILL_QUERY` | `true` | Distil the question into a short keyword search query first |
| `CRITIC_ROUNDS` | `1` | Critique → re-research cycles after round 1 (`0` = off) |
| `MAX_FOLLOWUP_TOPICS` | `5` | Follow-up topics the critic may plan per round |
| `CRITIC_MODEL` | (main model) | Model for the critic sub-agent |
| `MAX_REPORT_SECTIONS` | `8` | Cap on report sections the outliner may produce |
| `MAX_SEARCHES_PER_AGENT` | `3` | Search budget per subagent |
| `MAX_READS_PER_AGENT` | `5` | Page-read budget per subagent |
| `READ_MAX_CHARS` | `12000` | Characters read per page |
| `RESEARCHER_MAX_TOKENS` | `0` | Token ceiling for researcher briefs (`0` = no limit) |
| `WRITER_MAX_TOKENS` | `0` | Token ceiling for the final report (`0` = no limit) |
| `RUNS_DIR` | `./runs` | Where finished runs are saved |
| `TRANSLATION_LIBRARY_DIR` | `./library` | Translation engine library (sources, SQLite state, exports) |
| `TRANSLATION_MODEL` | — | Default model for translation projects (project config overrides) |
| `FIREFOX_HEADLESS` | `true` | Run the browser headless |
| `PROXY_HOST` / `PROXY_PORT` | — | Optional proxy for the browser |

## Project layout

```
backend/app/
  config.py    # platform settings (LLM provider, research + translation knobs)
  firefox.py   # async Firefox-MCP client + search()/read() + DuckDuckGo HTML parsing
  llm.py       # Agent Framework OpenAI-compatible client factory (research)
  agents.py    # planner, parallel researchers, critic (questioner), writer, orchestration
  runs.py      # run manager + event fan-out + on-disk persistence
  main.py      # FastAPI app: research routes + translation router + SSE
  translation/ # Expert Translation agent
    runs.py            # run engine: evidence → analyst → translator/commentary → checks
    review.py          # version-exact human review decisions
    exports.py         # labelled, checksummed export bundles
    scheduler.py       # non-linear revision work graph (proposals/decisions)
    documents.py       # DOCX import, passage segmentation, generation groups
    evidence.py        # FTS5 evidence packs with quote-fidelity snapshots
    llm.py / maf_adapter.py  # Gateway abstraction + Agent Framework adapter (fixture/openai)
    db.py              # SQLite (WAL + FTS5) schema — the sole durable authority
    translation_api.py # FastAPI adapter over the services
frontend/src/
  App.jsx            # research view (runtime + chat thread + side panel) + hash routing
  translation/
    TranslationPage.jsx  # books / projects / glossary / run / review / exports UI
  translationApi.js  # translation backend client
  researchAdapter.js # SSE -> assistant-ui ChatModelAdapter bridge
  components/        # ProgressTimeline, SourcesPanel, AgentSwitch, thread.aui.tsx, ...
  api.js             # research backend client
backend/tests/     # service-layer acceptance tests (fixture provider, offline)
docs/translation/  # full engine design spec (PLAN.md)
runs/              # saved research runs: <run_id>.md (report) + <run_id>.json (snapshot)
library/           # translation library (gitignored): sources, state, exports
```

## Testing

```powershell
cd backend
python -m pytest tests/ -q
```

The suite runs fully offline: translation tests use the deterministic `fixture` provider, and
the MAF adapter tests verify the Agent-Framework workflow matches direct role calls exactly.

## Notes & limitations

- Runs are held **in memory** for live streaming/browsing; finished runs are also written to
  `RUNS_DIR` (`./runs` by default) as `<run_id>.md` and `<run_id>.json`. Restarting the
  backend clears the in-memory copies, but re-running a finished `run_id` still reads from disk.
- A single Firefox instance is shared and its operations are serialised with a lock, so
  "parallel" subagents interleave browser calls rather than truly browsing at once.
- Search uses DuckDuckGo's HTML endpoint (the JS search page is bot-challenged). Bing also
  works; swap `SEARCH_ENDPOINT` in `backend/app/firefox.py` to change engines.
- Research is framed as a multi-step task; guardrails are applied at the task level. Review
  outputs before acting on them.
