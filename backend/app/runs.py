"""In-memory run manager with event streaming and on-disk persistence."""
from __future__ import annotations

import asyncio
import json
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import agents
from .config import settings

logger = logging.getLogger("runs")

TERMINAL = {"done", "error"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Run:
    def __init__(self, query: str, clarifications: list[dict[str, Any]] | None = None,
                 project_id: str | None = None) -> None:
        self.id = uuid.uuid4().hex[:12]
        self.query = query
        self.clarifications: list[dict[str, Any]] = clarifications or []
        # Platform project this run belongs to (grouping only; may be None).
        self.project_id: str | None = project_id
        self.status = "pending"
        self.history: list[dict[str, Any]] = []
        self.subscribers: set[asyncio.Queue] = set()
        self.report: str | None = None
        self.sources: list[dict[str, Any]] = []
        self.subtopics: list[dict[str, Any]] = []
        self.error: str | None = None
        self.created_at = _now()
        self.finished_at: str | None = None
        self._seq = 0

    # ------------------------------------------------------------------ #
    def emit(self, event: dict[str, Any]) -> None:
        self._seq += 1
        event = {**event, "seq": self._seq}
        self.history.append(event)

        etype = event.get("type")
        if etype == "report":
            self.report = event.get("markdown")
        elif etype == "plan":
            self.subtopics = event.get("subtopics", [])
        elif etype == "sources":
            self.sources = event.get("sources", [])
        elif etype == "error":
            self.error = event.get("message")
            self.status = "error"
        elif etype == "done":
            self.status = "done"
            self.sources = event.get("sources", self.sources)

        if etype in TERMINAL and self.finished_at is None:
            self.finished_at = _now()
        if etype == "report" or etype in TERMINAL:
            self._persist()

        for q in list(self.subscribers):
            q.put_nowait(event)

    def _persist(self) -> None:
        """Write the report and a full snapshot to disk (best-effort)."""
        try:
            out = Path(settings.runs_dir)
            out.mkdir(parents=True, exist_ok=True)
            (out / f"{self.id}.json").write_text(
                json.dumps(self.snapshot(), ensure_ascii=False, indent=2), encoding="utf-8"
            )
            if self.report:
                (out / f"{self.id}.md").write_text(self.report, encoding="utf-8")
        except Exception:  # noqa: BLE001
            logger.warning("failed to persist run %s", self.id, exc_info=True)

    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue()
        self.subscribers.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self.subscribers.discard(q)

    def snapshot(self) -> dict[str, Any]:
        return {
            "run_id": self.id,
            "query": self.query,
            "clarifications": self.clarifications,
            "project_id": self.project_id,
            "status": self.status,
            "report": self.report,
            "sources": self.sources,
            "subtopics": self.subtopics,
            "error": self.error,
            "created_at": self.created_at,
            "finished_at": self.finished_at,
        }


class RunManager:
    def __init__(self) -> None:
        self.runs: dict[str, Run] = {}
        self._tasks: dict[str, asyncio.Task] = {}

    def create(self, query: str, clarifications: list[dict[str, Any]] | None = None,
               project_id: str | None = None) -> Run:
        run = Run(query, clarifications, project_id)
        self.runs[run.id] = run
        return run

    def get(self, run_id: str) -> Run | None:
        run = self.runs.get(run_id)
        if run is not None:
            return run
        return self._load(run_id)

    def _load(self, run_id: str) -> Run | None:
        """Rehydrate a finished run from ``RUNS_DIR`` after a restart."""
        path = Path(settings.runs_dir) / f"{run_id}.json"
        if not path.exists():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            logger.warning("failed to load persisted run %s", run_id, exc_info=True)
            return None

        run = Run(data.get("query", ""), data.get("clarifications", []),
                  data.get("project_id"))
        run.id = data.get("run_id", run_id)
        run.status = data.get("status", "done")
        run.report = data.get("report")
        run.sources = data.get("sources", [])
        run.subtopics = data.get("subtopics", [])
        run.error = data.get("error")
        run.created_at = data.get("created_at", run.created_at)
        run.finished_at = data.get("finished_at")
        # A restored run is already terminal: seed history so the event stream
        # replays a snapshot and closes instead of waiting for live events.
        if run.subtopics:
            run.emit({"type": "plan", "subtopics": run.subtopics})
        if run.report:
            run.emit({"type": "report", "markdown": run.report})
        if run.sources:
            run.emit({"type": "sources", "sources": run.sources})
        if run.error:
            run.emit({"type": "error", "message": run.error})
        else:
            run.emit({"type": "done", "sources": run.sources})
        self.runs[run.id] = run
        return run

    def start(self, run: Run) -> None:
        self._tasks[run.id] = asyncio.create_task(self._execute(run))

    async def _execute(self, run: Run) -> None:
        run.status = "running"
        try:
            result = await agents.research(run.query, run.emit, run.clarifications)
            run.emit({"type": "sources", "sources": result["sources"]})
            run.emit({"type": "done", "sources": result["sources"]})
        except asyncio.CancelledError:  # noqa: PERF203
            run.status = "cancelled"
            run.emit({"type": "error", "message": "Run cancelled"})
            raise
        except Exception as exc:  # noqa: BLE001
            logger.exception("run %s failed", run.id)
            run.emit({"type": "error", "message": f"{type(exc).__name__}: {exc}"})
        finally:
            self._tasks.pop(run.id, None)

    async def shutdown(self) -> None:
        for task in list(self._tasks.values()):
            task.cancel()


manager = RunManager()
