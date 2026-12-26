"""FastAPI adapter over the translation engine services (PLAN §5.3).

One endpoint maps to one service operation — the same discipline the retired
CLI followed: no domain rules, SQL, or prompt construction live here. Runs are
executed on a worker thread (the engine is synchronous SQLite) and reported
through the same SSE event-stream pattern the research agent uses.
"""
from __future__ import annotations

import asyncio
import json
import logging
import shutil
import tempfile
import uuid
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, field_validator

from . import __version__, config as tcfg, db, documents, exports as exports_mod
from . import review as review_mod
from . import runs as engine_runs
from . import scheduler
from .errors import BudgetExhaustedError, ConflictError, EngineError, ExportRefusedError
from .errors import BlockedError, ProviderError, UsageError

logger = logging.getLogger("translation_api")

router = APIRouter(prefix="/api/translation", tags=["translation"])

TERMINAL = {"done", "error"}

_STATUS_CODES = {
    UsageError: 400,
    ConflictError: 409,
    BlockedError: 409,
    BudgetExhaustedError: 400,
    ExportRefusedError: 409,
    ProviderError: 502,
}


def _library_root() -> Path:
    from ..config import settings

    root = Path(settings.translation_library_dir)
    if not (root / "state").exists():
        _init_library(root)
    return root


def _init_library(root: Path) -> None:
    (root / "sources").mkdir(parents=True, exist_ok=True)
    (root / "state" / "artifacts").mkdir(parents=True, exist_ok=True)
    (root / "state" / "logs").mkdir(parents=True, exist_ok=True)
    (root / "exports").mkdir(parents=True, exist_ok=True)
    (root / "graphrag").mkdir(parents=True, exist_ok=True)
    conn = db.connect(root)
    with conn:
        conn.execute("INSERT OR REPLACE INTO meta VALUES ('library_version', ?)", (__version__,))
        conn.execute("INSERT OR REPLACE INTO meta VALUES ('created_at', ?)", (db.now_utc(),))


def _conn():
    return db.connect(_library_root())


def _http(e: EngineError) -> HTTPException:
    return HTTPException(
        status_code=_STATUS_CODES.get(type(e), 500),
        detail={"code": e.code, "message": str(e), "details": e.details,
                "remediation": e.remediation},
    )


# ------------------------------------------------------------------ schemas
class ProjectCreate(BaseModel):
    name: str
    document_id: str
    target_language: str = "de"
    commentary_language: str = "en"
    outputs: list[str] = ["translation", "commentary"]
    provider: str = "fixture"
    orchestrator: str = "maf"
    generation_model: str = ""  # empty → settings.translation_model or "fixture-1"
    working_language: str = "en"
    translation_group_passages: int = 6
    retrieval_mode: str = "same_book_cross_corpus"
    allow_draft_export: bool = False
    # None omits the budget key → engine default (2000 calls). 0 forbids spend.
    budget_max_model_calls: int | None = None

    @field_validator("name", "document_id")
    @classmethod
    def _non_empty(cls, v: str) -> str:
        v = (v or "").strip()
        if not v:
            raise ValueError("must not be empty")
        return v


class TranslateRequest(BaseModel):
    """One-call translation: the project record is created automatically."""

    document_id: str
    target_language: str = "de"
    commentary_language: str = "en"
    outputs: list[str] = ["translation", "commentary"]
    provider: str = "fixture"
    project_id: str | None = None  # platform project to group the job under


class RunStart(BaseModel):
    dry_run: bool = False


class ReviewDecision(BaseModel):
    action: str  # approve | reject | dispute | annotate | edit
    version: int
    note: str = ""
    replacement_text: str = ""  # required for action=edit (complete replacement content)

    @field_validator("action")
    @classmethod
    def _known_action(cls, v: str) -> str:
        if v not in {"approve", "reject", "dispute", "annotate", "edit"}:
            raise ValueError("action must be approve|reject|dispute|annotate|edit")
        return v


class GlossaryAdd(BaseModel):
    term: str
    sense: str
    language: str
    rendering: str
    alternatives: str = ""
    note: str = ""


class ExportCreate(BaseModel):
    project_id: str
    state: str = "reviewed"  # reviewed | draft
    outputs: list[str] = ["translation", "commentary"]
    formats: list[str] = ["md", "json"]

    @field_validator("state")
    @classmethod
    def _known_state(cls, v: str) -> str:
        if v not in {"reviewed", "draft"}:
            raise ValueError("state must be reviewed|draft")
        return v


class TriageAction(BaseModel):
    action: str  # accept | reject | withdraw | stale
    reason: str = ""


class DecisionResolve(BaseModel):
    action: str  # accept | edit | reject | supersede
    reason: str


def _attach_to_platform(project_id: str | None, kind: str, ref_id: str,
                        title: str = "") -> None:
    """Best-effort: group an agent artifact (book or task) under a platform project."""
    if not project_id:
        return
    try:
        from ..platform import _default_store

        store = _default_store()
        if kind == "book_ids":
            store.attach_book(project_id, ref_id)
        else:
            store.add_task(project_id, kind, title, ref_id)
    except Exception:  # noqa: BLE001
        logger.warning("could not attach %s to platform project %s", ref_id, project_id,
                       exc_info=True)


# ------------------------------------------------------------------ books
@router.post("/books")
async def import_book(
    file: UploadFile = File(...),
    title: str = Form(""),
    author: str = Form(""),
    edition: str = Form(""),
    language: str = Form(""),
    role: str = Form("target"),
    group_size: int = Form(6),
    force_duplicate: bool = Form(False),
    project_id: str = Form(""),
) -> dict:
    if role not in {"target", "reference"}:
        raise HTTPException(status_code=400, detail="role must be target|reference")
    if not (file.filename or "").lower().endswith(".docx"):
        raise HTTPException(status_code=400, detail="only .docx files are supported")
    if language and not tcfg.BCP47_RE.match(language):
        raise HTTPException(status_code=400, detail=f"{language!r} is not a valid BCP 47 tag")

    tmp_dir = Path(tempfile.mkdtemp(prefix="et-import-"))
    try:
        docx_path = tmp_dir / Path(file.filename).name
        with docx_path.open("wb") as out:
            shutil.copyfileobj(file.file, out)
        conn = _conn()
        try:
            result = documents.import_book(
                conn, _library_root(), docx_path, title=title or docx_path.stem,
                author=author, edition=edition, language=language, role=role,
                group_size=group_size, force_duplicate=force_duplicate)
            if not result.get("duplicate"):
                _attach_to_platform(project_id or None, "book_ids", result["document_id"])
            return result
        finally:
            conn.close()
    except EngineError as e:
        raise _http(e) from e
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


@router.get("/books")
def list_books() -> dict:
    conn = _conn()
    try:
        rows = [dict(r) for r in conn.execute(
            "SELECT id, title, author, language, role, passage_count, status, created_at "
            "FROM documents ORDER BY created_at DESC")]
        return {"documents": rows}
    finally:
        conn.close()


@router.get("/books/{doc_id}")
def show_book(doc_id: str) -> dict:
    conn = _conn()
    try:
        row = conn.execute("SELECT * FROM documents WHERE id=?", (doc_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="document not found")
        data = dict(row)
        data["coverage"] = documents.coverage_report(conn, doc_id)
        data["chapters"] = [dict(r) for r in conn.execute(
            "SELECT id, ordinal, title FROM chapters WHERE document_id=? ORDER BY ordinal", (doc_id,))]
        return data
    except EngineError as e:
        raise _http(e) from e
    finally:
        conn.close()


@router.delete("/books/{doc_id}")
def remove_book(doc_id: str) -> dict:
    conn = _conn()
    try:
        return documents.remove_document(conn, _library_root(), doc_id)
    except EngineError as e:
        raise _http(e) from e
    finally:
        conn.close()


# ------------------------------------------------------------------ projects
def _build_project_cfg(*, name: str, document_id: str, target_language: str,
                       commentary_language: str, outputs: list[str], provider: str,
                       orchestrator: str = "maf", generation_model: str = "",
                       working_language: str = "en", translation_group_passages: int = 6,
                       retrieval_mode: str = "same_book_cross_corpus",
                       allow_draft_export: bool = False,
                       budget_max_model_calls: int | None = None) -> dict:
    from ..config import settings

    cfg: dict = {
        "schema_version": 1,
        "project": {
            "name": name,
            "target_language": target_language,
            "commentary_language": commentary_language,
            "outputs": outputs,
        },
        "source": {"document_id": document_id},
        "generation": {
            "working_language": working_language,
            "translation_group_passages": translation_group_passages,
            "provider": provider,
            "orchestrator": orchestrator,
            "generation_model": generation_model
            or settings.translation_model
            or ("fixture-1" if provider == "fixture" else settings.translation_model or "gpt-4.1-mini"),
        },
        "retrieval": {"mode": retrieval_mode},
        "review": {"allow_draft_export": allow_draft_export},
    }
    if budget_max_model_calls is not None:
        cfg["budget"] = {"max_model_calls_per_book": budget_max_model_calls}
    return tcfg.validate_config(cfg)


def _create_project_record(conn, cfg: dict) -> str:
    pid = f"prj_{uuid.uuid4().hex[:12]}"
    with conn:
        try:
            conn.execute("INSERT INTO projects VALUES (?,?,?,?,?,?)",
                         (pid, cfg["project"]["name"], json.dumps(cfg, ensure_ascii=False),
                          tcfg.config_hash(cfg), "active", db.now_utc()))
        except Exception as e:
            raise UsageError(f"could not create project: {e}") from e
        doc_id = cfg["source"]["document_id"]
        if not conn.execute("SELECT 1 FROM documents WHERE id=?", (doc_id,)).fetchone():
            raise UsageError(f"source.document_id {doc_id} not found in this library")
        conn.execute("INSERT OR REPLACE INTO project_documents VALUES (?,?,?)",
                     (pid, doc_id, "target"))
    return pid


@router.post("/projects")
def create_project(req: ProjectCreate) -> dict:
    try:
        cfg = _build_project_cfg(
            name=req.name, document_id=req.document_id,
            target_language=req.target_language, commentary_language=req.commentary_language,
            outputs=req.outputs, provider=req.provider, orchestrator=req.orchestrator,
            generation_model=req.generation_model, working_language=req.working_language,
            translation_group_passages=req.translation_group_passages,
            retrieval_mode=req.retrieval_mode, allow_draft_export=req.allow_draft_export,
            budget_max_model_calls=req.budget_max_model_calls)
    except EngineError as e:
        raise _http(e) from e

    conn = _conn()
    try:
        pid = _create_project_record(conn, cfg)
        return {"project_id": pid, "config_hash": tcfg.config_hash(cfg)}
    except EngineError as e:
        raise _http(e) from e
    finally:
        conn.close()


@router.post("/translate")
async def translate(req: TranslateRequest) -> dict:
    """One-call translation: auto-create the project record and start the run.

    The project is an internal bookkeeping unit — the UI never asks for it. The
    name is derived from the book title with a timestamp so re-translating a
    book (new versions, another language) never collides.
    """
    conn = _conn()
    try:
        doc = conn.execute("SELECT title FROM documents WHERE id=?", (req.document_id,)).fetchone()
        if not doc:
            raise UsageError(f"document not found: {req.document_id}")
        name = f"{doc['title']} · {db.now_utc()}"
        cfg = _build_project_cfg(
            name=name, document_id=req.document_id, target_language=req.target_language,
            commentary_language=req.commentary_language, outputs=req.outputs,
            provider=req.provider)
        pid = _create_project_record(conn, cfg)
    except EngineError as e:
        raise _http(e) from e
    finally:
        conn.close()
    _attach_to_platform(req.project_id, "translation", pid, title=doc["title"])
    try:
        return {"project_id": pid, "run": run_manager.start(pid, dry_run=False)}
    except EngineError as e:
        raise _http(e) from e


@router.get("/projects")
def list_projects() -> dict:
    conn = _conn()
    try:
        rows = [dict(r) for r in conn.execute(
            "SELECT id, name, status, created_at FROM projects ORDER BY created_at DESC")]
        return {"projects": rows}
    finally:
        conn.close()


def _project_status(conn, project_id: str) -> dict:
    row = conn.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
    if not row:
        raise UsageError(f"project not found: {project_id}")
    cfg = json.loads(row["config"])
    outputs = cfg["project"].get("outputs", [])
    langs = {"translation": cfg["project"].get("target_language", "en"),
             "commentary": cfg["project"].get("commentary_language", "en")}
    coverage = {}
    for ot in outputs:
        total_groups = conn.execute(
            "SELECT COUNT(DISTINCT g.id) c FROM passage_groups g JOIN project_documents pd "
            "ON pd.document_id=g.document_id AND pd.role='target' WHERE pd.project_id=?",
            (project_id,)).fetchone()["c"]
        done = conn.execute(
            "SELECT COUNT(DISTINCT group_id) c FROM outputs WHERE project_id=? AND output_type=? AND language=?",
            (project_id, ot, langs[ot])).fetchone()["c"]
        coverage[ot] = {"groups_with_output": done, "groups_total": total_groups,
                        "complete": done >= total_groups}
    open_reviews = conn.execute("SELECT COUNT(*) c FROM review_tasks WHERE status='open'").fetchone()["c"]
    open_proposals = conn.execute("SELECT COUNT(*) c FROM proposals WHERE status='open'").fetchone()["c"]
    open_work = conn.execute("SELECT COUNT(*) c FROM work_items WHERE project_id=? AND status='ready'",
                             (project_id,)).fetchone()["c"]
    calls = conn.execute("SELECT COALESCE(SUM(calls),0) c FROM usage_records").fetchone()["c"]
    return {"project": project_id, "name": row["name"], "outputs": outputs, "coverage": coverage,
            "open_reviews": open_reviews, "open_proposals": open_proposals,
            "open_work_items": open_work, "model_calls_used": calls,
            "budget_max_model_calls": cfg.get("budget", {}).get("max_model_calls_per_book", 0)}


@router.get("/projects/{project_id}")
def show_project(project_id: str) -> dict:
    conn = _conn()
    try:
        row = conn.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
        if not row:
            raise UsageError(f"project not found: {project_id}")
        data = dict(row)
        data["config"] = json.loads(row["config"])
        data["documents"] = [dict(r) for r in conn.execute(
            "SELECT document_id, role FROM project_documents WHERE project_id=?", (project_id,))]
        data["status"] = _project_status(conn, project_id)
        return data
    except EngineError as e:
        raise _http(e) from e
    finally:
        conn.close()


# ------------------------------------------------------------------ runs
class TranslationRunManager:
    """Drives the synchronous engine on a worker thread; SSE-style event fan-out."""

    def __init__(self) -> None:
        self._tasks: dict[str, asyncio.Task] = {}
        self._history: dict[str, list[dict]] = {}
        self._subscribers: dict[str, set] = {}
        self._seq: dict[str, int] = {}

    def emit(self, run_id: str, event: dict) -> None:
        self._seq[run_id] = self._seq.get(run_id, 0) + 1
        event = {**event, "seq": self._seq[run_id]}
        self._history.setdefault(run_id, []).append(event)
        for q in list(self._subscribers.get(run_id, set())):
            q.put_nowait(event)

    def subscribe(self, run_id: str) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue()
        self._subscribers.setdefault(run_id, set()).add(q)
        return q

    def unsubscribe(self, run_id: str, q: asyncio.Queue) -> None:
        self._subscribers.get(run_id, set()).discard(q)

    def history(self, run_id: str) -> list[dict]:
        return list(self._history.get(run_id, []))

    def start(self, project_id: str, dry_run: bool = False) -> dict:
        if dry_run:
            conn = _conn()
            try:
                return engine_runs.start_run(conn, _library_root(), project_id, dry_run=True)
            finally:
                conn.close()
        run_id = f"run_{uuid.uuid4().hex[:12]}"
        self.emit(run_id, {"type": "start", "run_id": run_id, "project_id": project_id})
        self._tasks[run_id] = asyncio.get_running_loop().create_task(self._execute(run_id, project_id))
        return {"run_id": run_id, "project_id": project_id, "state": "running"}

    def _progress_snapshot(self, project_id: str) -> dict | None:
        conn = _conn()
        try:
            return _project_status(conn, project_id)
        except EngineError:
            return None
        finally:
            conn.close()

    async def _execute(self, run_id: str, project_id: str) -> None:
        last: tuple | None = None

        def progress() -> None:
            nonlocal last
            snap = self._progress_snapshot(project_id)
            if snap is None:
                return
            marker = ({k: v["groups_with_output"] for k, v in snap["coverage"].items()},
                      snap["open_reviews"], snap["open_work_items"])
            if marker != last:
                last = marker
                self.emit(run_id, {"type": "progress", "coverage": snap["coverage"],
                                   "open_reviews": snap["open_reviews"],
                                   "open_work_items": snap["open_work_items"],
                                   "model_calls_used": snap["model_calls_used"]})

        def work() -> dict:
            conn = db.connect(_library_root())
            try:
                return engine_runs.start_run(conn, _library_root(), project_id, resume_run_id=run_id)
            finally:
                conn.close()

        thread_task = asyncio.get_running_loop().run_in_executor(None, work)
        try:
            while True:
                done, _ = await asyncio.wait({thread_task}, timeout=2)
                if done:
                    break
                progress()
            result = thread_task.result()
            progress()
            self.emit(run_id, {"type": "done", "result": result})
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.exception("translation run %s failed", run_id)
            remediation = getattr(exc, "remediation", "")
            self.emit(run_id, {"type": "error",
                               "message": f"{type(exc).__name__}: {exc}",
                               "remediation": remediation})
        finally:
            self._tasks.pop(run_id, None)

    async def shutdown(self) -> None:
        for task in list(self._tasks.values()):
            task.cancel()


run_manager = TranslationRunManager()


@router.post("/projects/{project_id}/runs")
async def start_run(project_id: str, req: RunStart) -> dict:
    """async so the run task is created on the event loop (SSE fan-out needs it)."""
    try:
        return run_manager.start(project_id, dry_run=req.dry_run)
    except EngineError as e:
        raise _http(e) from e


@router.get("/runs/{run_id}")
def get_run(run_id: str) -> dict:
    conn = _conn()
    try:
        row = conn.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="run not found")
        data = dict(row)
        data["requested_outputs"] = json.loads(row["requested_outputs"])
        data["stats"] = json.loads(row["stats"] or "{}")
        data["events"] = run_manager.history(run_id)
        return data
    finally:
        conn.close()


@router.get("/runs/{run_id}/events")
async def run_events(run_id: str) -> StreamingResponse:
    conn = _conn()
    try:
        row = conn.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="run not found")
        project_id = row["project_id"]
        state = row["state"]
    finally:
        conn.close()

    async def event_stream():
        queue = run_manager.subscribe(run_id)
        try:
            last_seq = 0
            # Replay what already happened (also covers restarted servers: the
            # run row is durable in SQLite even though event history is not).
            for event in run_manager.history(run_id):
                last_seq = event.get("seq", last_seq)
                yield _sse(event)
            if state in {"complete", "awaiting_review", "budget_exhausted", "paused",
                         "cancelled", "failed"}:
                yield _sse({"type": "done", "result": {"run_id": run_id, "state": state}})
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
            run_manager.unsubscribe(run_id, queue)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive",
                 "X-Accel-Buffering": "no"},
    )


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


# ------------------------------------------------------------------ review
@router.get("/review/queue")
def review_queue(status: str = "open", task_type: str | None = None,
                 limit: int = 50, offset: int = 0) -> dict:
    conn = _conn()
    try:
        rows = review_mod.queue(conn, task_type=task_type, status=status, limit=limit, offset=offset)
        return {"tasks": rows}
    finally:
        conn.close()


@router.get("/review/tasks/{task_id}")
def review_show(task_id: str) -> dict:
    conn = _conn()
    try:
        return review_mod.show_task(conn, task_id)
    except EngineError as e:
        raise _http(e) from e
    finally:
        conn.close()


@router.post("/review/tasks/{task_id}/decide")
def review_decide(task_id: str, req: ReviewDecision) -> dict:
    conn = _conn()
    tmp_path: Path | None = None
    try:
        replacement_file = None
        if req.action == "edit":
            if not req.replacement_text.strip():
                raise HTTPException(status_code=400,
                                    detail="edit requires replacement_text (complete replacement content)")
            tmp_path = Path(tempfile.mkdtemp(prefix="et-edit-")) / "replacement.md"
            tmp_path.write_text(req.replacement_text, encoding="utf-8")
            replacement_file = tmp_path
        return review_mod.decide(conn, task_id, req.action, req.version,
                                 note=req.note, replacement_file=replacement_file)
    except EngineError as e:
        raise _http(e) from e
    finally:
        conn.close()
        if tmp_path:
            shutil.rmtree(tmp_path.parent, ignore_errors=True)


# ------------------------------------------------------------------ glossary
@router.get("/glossary")
def glossary_list(language: str | None = None) -> dict:
    conn = _conn()
    try:
        sql, params = "SELECT * FROM glossary ORDER BY term", []
        if language:
            sql += " WHERE language=?"
            params.append(language)
        return {"entries": [dict(r) for r in conn.execute(sql, params)]}
    finally:
        conn.close()


@router.post("/glossary")
def glossary_add(req: GlossaryAdd) -> dict:
    conn = _conn()
    try:
        gid = f"gl_{uuid.uuid4().hex[:12]}"
        with conn:
            conn.execute("INSERT INTO glossary VALUES (?,?,?,?,?,?,?,?,?,?)",
                         (gid, req.term, req.sense, req.language, req.rendering,
                          req.alternatives, "proposed", "human", req.note, db.now_utc()))
        return {"glossary_id": gid, "status": "proposed"}
    finally:
        conn.close()


@router.post("/glossary/{glossary_id}/approve")
def glossary_approve(glossary_id: str) -> dict:
    conn = _conn()
    try:
        row = conn.execute("SELECT * FROM glossary WHERE id=?", (glossary_id,)).fetchone()
        if not row:
            raise UsageError(f"glossary entry not found: {glossary_id}")
        with conn:
            conn.execute("UPDATE glossary SET status='approved' WHERE id=?", (glossary_id,))
            conn.execute("INSERT OR REPLACE INTO idempotency VALUES (?,?,?)",
                         (f"glossary-approve:{glossary_id}",
                          json.dumps({"glossary_id": glossary_id, "status": "approved"}), db.now_utc()))
            conn.execute("INSERT INTO audit_log (command, payload, created_at) VALUES (?,?,?)",
                         ("glossary.approve", json.dumps({"glossary_id": glossary_id}), db.now_utc()))
        return {"glossary_id": glossary_id, "status": "approved"}
    except EngineError as e:
        raise _http(e) from e
    finally:
        conn.close()


# ------------------------------------------------------------------ exports
@router.post("/exports")
def create_export(req: ExportCreate) -> dict:
    conn = _conn()
    try:
        return exports_mod.create_export(conn, _library_root(), req.project_id,
                                         outputs=req.outputs, state=req.state,
                                         formats=req.formats)
    except EngineError as e:
        raise _http(e) from e
    finally:
        conn.close()


@router.get("/projects/{project_id}/exports")
def list_exports(project_id: str) -> dict:
    conn = _conn()
    try:
        return exports_mod.export_status(conn, _library_root(), project_id)
    except EngineError as e:
        raise _http(e) from e
    finally:
        conn.close()


@router.get("/projects/{project_id}/exports/{dir_name}/{file_name}")
def download_export(project_id: str, dir_name: str, file_name: str):
    """Serve one file of an export bundle; refuses paths outside the bundle."""
    conn = _conn()
    try:
        row = conn.execute("SELECT config FROM projects WHERE id=?", (project_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="project not found")
        directory = json.loads(row["config"]).get("export", {}).get("directory", "exports")
    finally:
        conn.close()

    bundle = (_library_root() / directory / dir_name).resolve()
    target = (bundle / file_name).resolve()
    if bundle not in target.parents:
        raise HTTPException(status_code=400, detail="invalid export path")
    if not target.is_file():
        raise HTTPException(status_code=404, detail="export file not found")
    return FileResponse(target, filename=target.name)


# ------------------------------------------------------------------ work graph
@router.get("/projects/{project_id}/decisions")
def list_decisions(project_id: str, status: str | None = None) -> dict:
    """Terminology/interpretation decisions the engine proposes while translating."""
    conn = _conn()
    try:
        sql, params = ("SELECT * FROM decisions WHERE project_id=? ORDER BY created_at DESC",
                       [project_id])
        if status:
            sql += " AND status=?"
            params.append(status)
        return {"decisions": [dict(r) for r in conn.execute(sql, params)]}
    finally:
        conn.close()


@router.get("/projects/{project_id}/proposals")
def list_proposals(project_id: str, status: str | None = None) -> dict:
    """Revision proposals raised against exact output versions."""
    conn = _conn()
    try:
        sql, params = "SELECT * FROM proposals WHERE target_output_id IN (SELECT id FROM outputs WHERE project_id=?) ORDER BY created_at DESC", [project_id]
        if status:
            sql += " AND status=?"
            params.append(status)
        return {"proposals": [dict(r) for r in conn.execute(sql, params)]}
    finally:
        conn.close()


@router.post("/proposals/{proposal_id}/triage")
def triage_proposal(proposal_id: str, req: TriageAction) -> dict:
    conn = _conn()
    try:
        return scheduler.triage_proposal(conn, proposal_id, req.action, req.reason)
    except EngineError as e:
        raise _http(e) from e
    finally:
        conn.close()


@router.post("/decisions/{decision_id}/resolve")
def resolve_decision(decision_id: str, req: DecisionResolve) -> dict:
    conn = _conn()
    try:
        return scheduler.resolve_decision(conn, decision_id, req.action, req.reason)
    except EngineError as e:
        raise _http(e) from e
    finally:
        conn.close()
