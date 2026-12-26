"""FastAPI application for the researcher agent platform (research + translation)."""
from __future__ import annotations

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, field_validator

from .config import settings
from .firefox import shutdown_browser
from .runs import TERMINAL, manager
from .translation.translation_api import router as translation_router, run_manager as translation_run_manager
from .platform_api import router as platform_router
from . import agents

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
logger = logging.getLogger("main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("researcher agent platform starting (model=%s)", settings.llm_model)
    yield
    await manager.shutdown()
    await translation_run_manager.shutdown()
    await shutdown_browser()


app = FastAPI(title="Researcher Agent Platform", version="0.2.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class Clarification(BaseModel):
    question: str = ""
    answer: str = ""


class ResearchRequest(BaseModel):
    query: str
    clarifications: list[Clarification] = []
    project_id: str | None = None  # platform project to attach the run to

    @field_validator("query")
    @classmethod
    def _non_empty(cls, v: str) -> str:
        v = (v or "").strip()
        if not v:
            raise ValueError("query must not be empty")
        return v


class ClarifyRequest(BaseModel):
    query: str

    @field_validator("query")
    @classmethod
    def _non_empty(cls, v: str) -> str:
        v = (v or "").strip()
        if not v:
            raise ValueError("query must not be empty")
        return v


@app.get("/api/health")
async def health() -> dict:
    return {
        "status": "ok",
        "model": settings.llm_model,
        "base_url": settings.llm_base_url,
        "min_topics": settings.min_topics,
        "max_topics": settings.max_topics,
        "max_concurrency": settings.max_concurrency,
        "ask_clarifications": settings.ask_clarifications,
        "max_clarifications": settings.max_clarifications,
        "clarify_with_search": settings.clarify_with_search,
        "critic_rounds": settings.critic_rounds,
        "max_followup_topics": settings.max_followup_topics,
    }


@app.get("/api/agents")
async def agents_registry() -> dict:
    """Agent registry for the frontend nav."""
    return {
        "agents": [
            {
                "id": "research",
                "name": "Deep Research",
                "description": "Multi-agent web research with clarifications, critic rounds, and cited reports.",
                "endpoint_prefix": "/api/research",
            },
            {
                "id": "translation",
                "name": "Expert Translation",
                "description": "Author-aware translation and commentary with human review and versioned exports.",
                "endpoint_prefix": "/api/translation",
            },
        ]
    }


app.include_router(translation_router)
app.include_router(platform_router)


@app.post("/api/clarify")
async def clarify(req: ClarifyRequest) -> dict:
    """Ask the agent for scoping questions to guide the upcoming research."""
    if not settings.ask_clarifications:
        return {"questions": []}
    questions = await agents.make_clarifications(req.query)
    return {"questions": questions}


@app.post("/api/research")
async def create_research(req: ResearchRequest) -> dict:
    clarifications = [c.model_dump() for c in req.clarifications]
    run = manager.create(req.query, clarifications, req.project_id)
    if req.project_id:
        try:
            from .platform import _default_store

            _default_store().add_task(req.project_id, "research", req.query, run.id)
        except Exception:  # noqa: BLE001
            logger.warning("could not attach run %s to project %s", run.id, req.project_id,
                           exc_info=True)
    manager.start(run)
    return {"run_id": run.id, "query": run.query, "clarifications": run.clarifications}


@app.get("/api/research/{run_id}")
async def get_research(run_id: str) -> dict:
    run = manager.get(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="run not found")
    return run.snapshot()


@app.get("/api/research/{run_id}/events")
async def research_events(run_id: str) -> StreamingResponse:
    run = manager.get(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="run not found")

    async def event_stream():
        queue = run.subscribe()
        last_seq = 0
        try:
            # Snapshot once: replay what already happened, then drain the live
            # queue. Checking the *live* history for a terminal here can close
            # the stream mid-run and silently drop the events queued during the
            # replay (e.g. the report and its `done`).
            history = list(run.history)
            for event in history:
                last_seq = event.get("seq", last_seq)
                yield _sse(event)
            if any(e.get("type") in TERMINAL for e in history):
                return
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=15)
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
                    continue
                if event.get("seq", 0) <= last_seq:
                    continue
                last_seq = event.get("seq", last_seq)
                yield _sse(event)
                if event.get("type") in TERMINAL:
                    break
        finally:
            run.unsubscribe(queue)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


# serve the built frontend if present
dist = Path(settings.frontend_dist)
if (dist / "index.html").exists():
    app.mount("/", StaticFiles(directory=str(dist), html=True), name="frontend")
else:
    logger.warning("frontend build not found at %s (run `npm run build` in frontend/)", dist)
