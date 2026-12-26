"""Review operations: queue, exact-version decisions, edit creating a new version (PLAN §8.6, §18.8)."""
from __future__ import annotations

import json
import uuid
from pathlib import Path

from . import db, runs as runs_mod
from .errors import UsageError, ConflictError

REVIEW_STATES = {"unreviewed", "approved", "disputed", "deprecated"}


def queue(conn, *, task_type: str | None = None, status: str = "open", limit: int = 50, offset: int = 0) -> list[dict]:
    sql = ("SELECT rt.*, o.output_type, o.language, o.version, o.review_state FROM review_tasks rt "
           "JOIN outputs o ON o.id=rt.output_id WHERE rt.status=?")
    params: list = [status]
    if task_type:
        sql += " AND rt.type=?"
        params.append(task_type)
    sql += " ORDER BY rt.created_at LIMIT ? OFFSET ?"
    params += [limit, offset]
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def show_task(conn, task_id: str) -> dict:
    row = conn.execute("SELECT * FROM review_tasks WHERE id=?", (task_id,)).fetchone()
    if not row:
        raise UsageError(f"review task not found: {task_id}")
    out = conn.execute("SELECT * FROM outputs WHERE id=?", (row["output_id"],)).fetchone()
    checks = [dict(r) for r in conn.execute("SELECT name, passed, details FROM output_checks WHERE output_id=?",
                                            (row["output_id"],)).fetchall()]
    snap = conn.execute("SELECT items FROM evidence_snapshots WHERE output_id=? ORDER BY rowid DESC LIMIT 1",
                        (row["output_id"],)).fetchone()
    return {
        "task_id": task_id,
        "type": row["type"],
        "reason": row["reason"],
        "status": row["status"],
        "output": {
            "output_id": out["id"], "output_type": out["output_type"], "language": out["language"],
            "version": out["version"], "review_state": out["review_state"],
            "text": out["text"], "segments": json.loads(out["segments"]),
        },
        "checks": checks,
        "evidence": json.loads(snap["items"]) if snap else [],
    }


def decide(conn, task_id: str, action: str, version: int, *, note: str = "",
           replacement_file: Path | None = None) -> dict:
    row = conn.execute("SELECT * FROM review_tasks WHERE id=?", (task_id,)).fetchone()
    if not row:
        raise UsageError(f"review task not found: {task_id}")
    if action not in {"approve", "reject", "dispute", "annotate", "edit"}:
        raise UsageError("action must be one of approve|reject|dispute|annotate|edit")
    out = conn.execute("SELECT * FROM outputs WHERE id=?", (row["output_id"],)).fetchone()

    # Every review action names the exact output version it decides (PLAN §18.8).
    if out["version"] != version:
        raise ConflictError(
            f"task {task_id} refers to version {out['version']}, not version {version}",
            details={"current_version": out["version"]},
            remediation="re-run et review show and decide on the current version",
        )

    idem_key = f"review:{task_id}:{action}:{version}"
    existing = conn.execute("SELECT result FROM idempotency WHERE key=?", (idem_key,)).fetchone()
    if existing:
        result = json.loads(existing["result"])
        result["noop"] = True
        return result

    ts = db.now_utc()
    result: dict = {"task_id": task_id, "output_version_id": out["id"], "action": action, "version": version}

    with conn:
        conn.execute("INSERT INTO review_decisions VALUES (?,?,?,?,?,?,?,?)",
                     (f"rd_{uuid.uuid4().hex[:12]}", task_id, out["id"], version, action,
                      "local-reviewer", note, ts))

        if action == "approve":
            conn.execute("UPDATE outputs SET review_state='approved' WHERE id=?", (out["id"],))
            conn.execute("UPDATE review_tasks SET status='resolved', resolved_at=?, resolution='approved' WHERE id=?",
                         (ts, task_id))
            result["review_state"] = "approved"
        elif action == "reject":
            conn.execute("UPDATE review_tasks SET status='resolved', resolved_at=?, resolution='rejected' WHERE id=?",
                         (ts, task_id))
            result["review_state"] = out["review_state"]
        elif action == "dispute":
            conn.execute("UPDATE outputs SET review_state='disputed' WHERE id=?", (out["id"],))
            conn.execute("UPDATE review_tasks SET status='resolved', resolved_at=?, resolution='disputed' WHERE id=?",
                         (ts, task_id))
            result["review_state"] = "disputed"
        elif action == "annotate":
            result["review_state"] = out["review_state"]
        elif action == "edit":
            if replacement_file is None:
                raise UsageError("edit requires --file with the complete replacement content")
            new_text = replacement_file.read_text(encoding="utf-8")
            new_version = out["version"] + 1
            new_id = f"out_{uuid.uuid4().hex[:12]}"
            conn.execute(
                "INSERT INTO outputs (id, project_id, group_id, passage_ids, output_type, language, version, "
                "text, segments, artifact, origin, run_id, lineage, review_state, release_state, created_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (new_id, out["project_id"], out["group_id"], out["passage_ids"], out["output_type"],
                 out["language"], new_version, new_text, out["segments"], "{}", "human", None,
                 json.dumps({"edited_from": out["id"], "base_version": out["version"]}),
                 "unreviewed", "draft", ts))
            conn.execute("UPDATE review_tasks SET status='resolved', resolved_at=?, resolution='edited' WHERE id=?",
                         (ts, task_id))
            conn.execute("INSERT INTO review_tasks VALUES (?,?,?,?,?,?,?,?)",
                         (f"rev_{uuid.uuid4().hex[:12]}", new_id, "edited_version",
                          "human edit created a new version; approval is not inherited",
                          "open", ts, None, None))
            result.update({"new_output_id": new_id, "new_version": new_version,
                           "review_state": "unreviewed",
                           "note": "new version created; approval is not inherited"})

        conn.execute("INSERT INTO idempotency VALUES (?,?,?)",
                     (idem_key, json.dumps(result), ts))
        conn.execute("INSERT INTO audit_log (command, payload, created_at) VALUES (?,?,?)",
                     (f"reviews.decide:{action}", json.dumps(result), ts))
    return result
