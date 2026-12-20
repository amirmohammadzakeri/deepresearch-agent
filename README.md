# Deep Research Agent

A web-based deep-research agent that answers questions by **planning a queue of research
topics, draining it with a small pool of researcher agents over the live web, and building a
cited report section by section** — with live progress streaming in the browser.

```
question ─▶ clarify ─▶ planner ─▶ topic queue ─▶ researcher pool ─▶ briefs ─▶ outliner ─▶ section writers ─▶ assemble
            (ask user  (N topics)  (size from   (MAX_CONCURRENCY   (per-topic) (sections)  (tool-using, can    (+ sources)
             to guide)               the question)  workers pull)                             do follow-ups)
```

| Layer | Technology |
| --- | --- |
| LLM | The provider currently configured in OpenCode (mohaymen gateway) via an OpenAI-compatible API |
| Multi-agent orchestration | **Microsoft Agent Framework** (`Agent`, `@tool`; a worker pool drains an `asyncio.Queue`) |
| Web search & browsing | **Firefox MCP** (`@mozilla/firefox-mcp`) driven over JSON-RPC/stdio |
| Backend | Python · FastAPI · SSE streaming |
| Frontend | React · Vite · assistant-ui |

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

- Python 3.11+ (works on 3.14) and Node.js 18+.
- A valid LLM key for the OpenAI-compatible gateway (set as `LLM_KEY`).
- Firefox is launched automatically by the MCP server.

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

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/api/health` | Model + configuration info |
| `POST` | `/api/clarify` | Body `{"query": "..."}` → `{"questions": [...]}` scoping questions |
| `POST` | `/api/research` | Body `{"query": "...", "clarifications": [{"question":"...","answer":"..."}]}` → `{"run_id": "..."}` |
| `GET` | `/api/research/{run_id}` | Current state (report, sources, status) |
| `GET` | `/api/research/{run_id}/events` | Server-Sent Events stream of progress |

Event types streamed over SSE: `status`, `clarifying`, `plan`, `subagent_start`, `search`,
`search_results`, `read`, `read_done`, `subagent_done`, `outline`, `section_start`,
`section_done`, `warning`, `report`, `sources`, `done`, `error`.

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
| `MAX_REPORT_SECTIONS` | `8` | Cap on report sections the outliner may produce |
| `MAX_SEARCHES_PER_AGENT` | `3` | Search budget per subagent |
| `MAX_READS_PER_AGENT` | `5` | Page-read budget per subagent |
| `READ_MAX_CHARS` | `12000` | Characters read per page |
| `RESEARCHER_MAX_TOKENS` | `0` | Token ceiling for researcher briefs (`0` = no limit) |
| `WRITER_MAX_TOKENS` | `0` | Token ceiling for the final report (`0` = no limit) |
| `RUNS_DIR` | `./runs` | Where finished runs are saved |
| `FIREFOX_HEADLESS` | `true` | Run the browser headless |
| `PROXY_HOST` / `PROXY_PORT` | — | Optional proxy for the browser |

## Project layout

```
backend/app/
  config.py    # settings
  firefox.py   # async Firefox-MCP client + search()/read() + DuckDuckGo HTML parsing
  llm.py       # Agent Framework OpenAI-compatible client factory
  agents.py    # planner, parallel researchers, writer, orchestration
  runs.py      # run manager + event fan-out + on-disk persistence
  main.py      # FastAPI app + SSE
frontend/src/
  App.jsx          # runtime + chat thread + research side panel
  researchAdapter.js # SSE -> assistant-ui ChatModelAdapter bridge
  components/      # ProgressTimeline, SourcesPanel, thread.aui.tsx, ...
  api.js           # backend client
runs/            # saved runs: <run_id>.md (report) + <run_id>.json (snapshot)
```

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
