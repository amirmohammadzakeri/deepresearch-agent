"""FastAPI adapter for platform-level projects (tasks + books)."""
from __future__ import annotations

import logging
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, field_validator

from .platform import PlatformError, PlatformStore, _default_store

logger = logging.getLogger("platform_api")

router = APIRouter(prefix="/api/platform", tags=["platform"])


def _store() -> PlatformStore:
    return _default_store()


def _http(e: PlatformError) -> HTTPException:
    return HTTPException(status_code=404 if "not found" in str(e) else 400, detail=str(e))


class ProjectCreate(BaseModel):
    name: str

    @field_validator("name")
    @classmethod
    def _non_empty(cls, v: str) -> str:
        v = (v or "").strip()
        if not v:
            raise ValueError("name must not be empty")
        return v


class ProjectRename(ProjectCreate):
    pass


@router.get("/projects")
def list_projects() -> dict:
    try:
        return {"projects": _store().list()}
    except PlatformError as e:
        raise _http(e) from e


@router.post("/projects")
def create_project(req: ProjectCreate) -> dict:
    try:
        return _store().create(req.name)
    except PlatformError as e:
        raise _http(e) from e


@router.post("/projects/{project_id}/tasks")
def add_task(project_id: str, req: dict) -> dict:
    """Register a task of type ``research`` or ``translation`` under a project."""
    try:
        return _store().add_task(
            project_id,
            str(req.get("type", "")),
            str(req.get("title", "")),
            str(req.get("ref_id", "")),
        )
    except PlatformError as e:
        raise _http(e) from e


def _task_status(task: dict) -> dict:
    """Join one task with the live status of the agent artifact it points to."""
    ref_id, task_type = task["ref_id"], task["type"]
    out = {**task, "status": "unknown"}

    if task_type == "research":
        from .runs import manager as research_manager

        run = research_manager.get(ref_id)
        if run is None:
            out["status"] = "missing"
        else:
            out.update(status=run.status, query=run.query,
                       created_at=run.created_at, finished_at=run.finished_at)
        return out

    if task_type == "translation":
        from .translation.errors import EngineError
        from .translation.translation_api import _conn as et_conn, _project_status

        conn = et_conn()
        try:
            summary = _project_status(conn, ref_id)
            coverage = summary.get("coverage", {})
            complete = bool(coverage) and all(c.get("complete") for c in coverage.values())
            out.update(status="completed" if complete else "in_progress", engine=summary)
        except EngineError:
            out["status"] = "missing"
        finally:
            conn.close()
    return out


@router.get("/projects/{project_id}")
def show_project(project_id: str) -> dict:
    """Project detail with joined views of everything that hangs under it."""
    store = _store()
    try:
        project = store.get(project_id)
    except PlatformError as e:
        raise _http(e) from e

    data = {**project, "books": [], "tasks": []}

    # Books: joined from the translation library (metadata only).
    if project["book_ids"]:
        from .config import settings
        from .translation import db as et_db

        try:
            conn = et_db.connect(Path(settings.translation_library_dir))
            try:
                for doc_id in project["book_ids"]:
                    row = conn.execute(
                        "SELECT id, title, author, language, passage_count, chapter_count, "
                        "group_count, created_at FROM documents WHERE id=?", (doc_id,)).fetchone()
                    if row:
                        data["books"].append(dict(row))
            finally:
                conn.close()
        except Exception:  # noqa: BLE001
            logger.warning("could not join books for project %s", project_id, exc_info=True)

    # Tasks: each joined with the live status of the underlying agent work.
    for task in project["tasks"]:
        try:
            data["tasks"].append(_task_status(task))
        except Exception:  # noqa: BLE001
            logger.warning("could not resolve task %s", task.get("id"), exc_info=True)
            data["tasks"].append({**task, "status": "unknown"})

    return data


@router.post("/projects/{project_id}/rename")
def rename_project(project_id: str, req: ProjectRename) -> dict:
    try:
        return _store().rename(project_id, req.name)
    except PlatformError as e:
        raise _http(e) from e


@router.delete("/projects/{project_id}")
def delete_project(project_id: str) -> dict:
    try:
        return _store().delete(project_id)
    except PlatformError as e:
        raise _http(e) from e
