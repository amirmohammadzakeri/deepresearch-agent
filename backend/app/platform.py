"""Platform-level projects: a shared registry grouping work across agents.

A project is the researcher's organisational unit. It holds the books they
import and a list of **tasks** — each task is one unit of agent work of type
``research`` (a deep-research run) or ``translation`` (a translation job).
Storage is a single JSON file; the translation engine keeps its own SQLite
state internally and is linked from here by id.
"""
from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

SCHEMA_VERSION = 1
TASK_TYPES = {"research", "translation"}


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class PlatformError(Exception):
    pass


class PlatformStore:
    """JSON-file-backed project registry. All mutations hold a lock and rewrite."""

    def __init__(self, data_dir: Path) -> None:
        self.path = Path(data_dir) / "projects.json"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ io
    def _load(self) -> dict:
        if not self.path.exists():
            return {"schema_version": SCHEMA_VERSION, "projects": []}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            # A corrupted registry should not take the platform down; keep a
            # backup next to it and start fresh.
            backup = self.path.with_suffix(".corrupt.json")
            self.path.replace(backup)
            data = {"schema_version": SCHEMA_VERSION, "projects": []}
        for i, project in enumerate(data["projects"]):
            data["projects"][i] = self._normalize(project)
        return data

    @staticmethod
    def _normalize(project: dict) -> dict:
        """Normalize one project record; migrate the pre-task shape to tasks."""
        if "tasks" not in project:
            tasks: list[dict] = []
            for rid in project.pop("research_run_ids", []):
                tasks.append({"id": f"task_{uuid.uuid4().hex[:8]}", "type": "research",
                              "title": "Research run", "ref_id": rid, "created_at": _now()})
            for pid in project.pop("translation_ids", []):
                tasks.append({"id": f"task_{uuid.uuid4().hex[:8]}", "type": "translation",
                              "title": "Translation job", "ref_id": pid, "created_at": _now()})
            project["tasks"] = tasks
        project.setdefault("book_ids", [])
        return project

    def _save(self, data: dict) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    # ------------------------------------------------------------------ api
    def create(self, name: str) -> dict:
        with self._lock:
            data = self._load()
            project = {
                "id": f"proj_{uuid.uuid4().hex[:12]}",
                "name": (name or "").strip() or "Untitled project",
                "created_at": _now(),
                "book_ids": [],
                "tasks": [],
            }
            data["projects"].insert(0, project)
            self._save(data)
            return project

    def list(self) -> list[dict]:
        with self._lock:
            return list(self._load()["projects"])

    def get(self, project_id: str) -> dict:
        with self._lock:
            project = self._find(self._load(), project_id)
        if project is None:
            raise PlatformError(f"project not found: {project_id}")
        return project

    def rename(self, project_id: str, name: str) -> dict:
        with self._lock:
            data = self._load()
            project = self._find(data, project_id)
            if project is None:
                raise PlatformError(f"project not found: {project_id}")
            project["name"] = (name or "").strip() or project["name"]
            self._save(data)
            return project

    def delete(self, project_id: str) -> dict:
        """Remove the project grouping only; agent-side data is left intact."""
        with self._lock:
            data = self._load()
            before = len(data["projects"])
            data["projects"] = [p for p in data["projects"] if p["id"] != project_id]
            if len(data["projects"]) == before:
                raise PlatformError(f"project not found: {project_id}")
            self._save(data)
            return {"deleted": project_id}

    def attach_book(self, project_id: str, document_id: str) -> dict:
        with self._lock:
            data = self._load()
            project = self._find(data, project_id)
            if project is None:
                raise PlatformError(f"project not found: {project_id}")
            if document_id not in project["book_ids"]:
                project["book_ids"].insert(0, document_id)
            self._save(data)
            return project

    def detach_book(self, project_id: str, document_id: str) -> dict:
        with self._lock:
            data = self._load()
            project = self._find(data, project_id)
            if project is None:
                raise PlatformError(f"project not found: {project_id}")
            project["book_ids"] = [b for b in project["book_ids"] if b != document_id]
            self._save(data)
            return project

    def add_task(self, project_id: str, task_type: str, title: str, ref_id: str) -> dict:
        """Register one unit of agent work under the project."""
        if task_type not in TASK_TYPES:
            raise PlatformError(f"unknown task type: {task_type}")
        with self._lock:
            data = self._load()
            project = self._find(data, project_id)
            if project is None:
                raise PlatformError(f"project not found: {project_id}")
            task = {
                "id": f"task_{uuid.uuid4().hex[:8]}",
                "type": task_type,
                "title": (title or "").strip() or f"{task_type} task",
                "ref_id": ref_id,
                "created_at": _now(),
            }
            project["tasks"].insert(0, task)
            self._save(data)
            return task

    def get_task(self, project_id: str, task_id: str) -> dict:
        project = self.get(project_id)
        task = next((t for t in project["tasks"] if t["id"] == task_id), None)
        if task is None:
            raise PlatformError(f"task not found: {task_id}")
        return task

    # ------------------------------------------------------------ internals
    @staticmethod
    def _find(data: dict, project_id: str) -> dict | None:
        return next((p for p in data["projects"] if p["id"] == project_id), None)


def _default_store() -> PlatformStore:
    from .config import settings

    return PlatformStore(Path(settings.platform_data_dir))
