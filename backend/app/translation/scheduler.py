"""Translation work graph: proposals, decisions, work items (PLAN §7.5, §8.5).

Proposals are untrusted artifacts: triage and decision resolution never edit
translation text directly — only scheduled revision jobs create new versions.
"""
from __future__ import annotations

import json
import uuid

from . import db
from .errors import UsageError, ConflictError


def triage_proposal(conn, proposal_id: str, action: str, reason: str) -> dict:
    row = conn.execute("SELECT * FROM proposals WHERE id=?", (proposal_id,)).fetchone()
    if not row:
        raise UsageError(f"proposal not found: {proposal_id}")
    if action not in {"accept", "reject", "withdraw", "stale"}:
        raise UsageError("action must be one of accept|reject|withdraw|stale")
    idem_key = f"triage:{proposal_id}:{action}"
    existing = conn.execute("SELECT result FROM idempotency WHERE key=?", (idem_key,)).fetchone()
    if existing:
        return json.loads(existing["result"])
    if row["status"] not in {"open", "grouped"}:
        raise ConflictError(
            f"proposal {proposal_id} is already '{row['status']}'",
            details={"proposal_id": proposal_id, "status": row["status"]},
            remediation="inspect et translate proposals and choose an open proposal",
        )

    result: dict = {"proposal_id": proposal_id, "action": action}
    with conn:
        if action == "accept":
            target = conn.execute("SELECT * FROM outputs WHERE id=?", (row["target_output_id"],)).fetchone()
            if target is None:
                raise ConflictError(f"proposal {proposal_id} targets a nonexistent output")
            # Revalidation against the unit's current version (PLAN §6.5, §7.5):
            # a revision creates a new version row, so compare against the max version.
            current = conn.execute(
                "SELECT MAX(version) v FROM outputs WHERE project_id=? AND group_id=? "
                "AND output_type=? AND language=?",
                (target["project_id"], target["group_id"], target["output_type"],
                 target["language"])).fetchone()["v"]
            if current != row["target_version"]:
                conn.execute("UPDATE proposals SET status='stale' WHERE id=?", (proposal_id,))
                result.update({"status": "stale",
                               "reason": f"target advanced to version {target['version']} since the proposal "
                                         f"was raised against version {row['target_version']}"})
            else:
                item_id = f"wi_{uuid.uuid4().hex[:12]}"
                conn.execute(
                    "INSERT INTO work_items VALUES (?,?,?,?,?,?,?,?,?)",
                    (item_id, target["project_id"], "revision", target["id"], "ready",
                     json.dumps({"proposal_id": proposal_id, "reason": reason or row["rationale"][:200]}),
                     db.now_utc(), None, 0))
                conn.execute("UPDATE proposals SET status='accepted for job' WHERE id=?", (proposal_id,))
                result.update({"status": "accepted for job", "work_item_id": item_id,
                               "output_id": target["id"]})
        else:
            status = {"reject": "rejected", "withdraw": "withdrawn", "stale": "stale"}[action]
            conn.execute("UPDATE proposals SET status=? WHERE id=?", (status, proposal_id))
            result["status"] = status
        conn.execute("INSERT INTO idempotency VALUES (?,?,?)",
                     (f"triage:{proposal_id}:{action}", json.dumps(result), db.now_utc()))
        conn.execute("INSERT INTO audit_log (command, payload, created_at) VALUES (?,?,?)",
                     ("translation.triageProposal", json.dumps(result), db.now_utc()))
    return result


def resolve_decision(conn, decision_id: str, action: str, reason: str,
                     value: dict | None = None) -> dict:
    row = conn.execute("SELECT * FROM decisions WHERE id=?", (decision_id,)).fetchone()
    if not row:
        raise UsageError(f"decision not found: {decision_id}")
    if action not in {"accept", "edit", "reject", "supersede"}:
        raise UsageError("action must be one of accept|edit|reject|supersede")
    if row["status"] in {"approved", "superseded"}:
        raise ConflictError(f"decision {decision_id} is already '{row['status']}'",
                            remediation="use supersede to replace an approved decision")

    key = row["key"]
    language = row["language"]
    term = key.split(":", 1)[-1]

    candidates: list[dict] = []
    if action in {"accept", "edit"}:
        # Find affected translation outputs by declared key (term occurrence in source spans).
        outputs = conn.execute(
            "SELECT o.* FROM outputs o JOIN project_documents pd ON pd.project_id=o.project_id "
            "AND pd.role='target' WHERE o.project_id=? AND o.output_type='translation' AND o.language=? "
            "ORDER BY o.group_id, o.version",
            (row["project_id"], language)).fetchall()
        current_by_group: dict[str, sqlite3_Row] = {}
        for o in outputs:
            current_by_group[o["group_id"]] = o  # highest version wins (ordered)
        for g_id, o in current_by_group.items():
            passage_ids = json.loads(o["passage_ids"])
            affected = any(
                term.lower() in conn.execute("SELECT text FROM passages WHERE id=?", (pid,)).fetchone()["text"].lower()
                for pid in passage_ids if conn.execute("SELECT text FROM passages WHERE id=?", (pid,)).fetchone()
            ) if term else False
            if not affected:
                candidates.append({"unit": g_id, "output_id": o["id"], "disposition": "no_change",
                                   "reason": "declared key term does not occur in this unit's source"})
                continue
            open_item = conn.execute(
                "SELECT id FROM work_items WHERE target_output_id=? AND status='ready'", (o["id"],)).fetchone()
            if open_item:
                candidates.append({"unit": g_id, "output_id": o["id"], "disposition": "already_queued",
                                   "work_item_id": open_item["id"]})
                continue
            item_id = f"wi_{uuid.uuid4().hex[:12]}"
            with conn:
                conn.execute(
                    "INSERT INTO work_items VALUES (?,?,?,?,?,?,?,?,?)",
                    (item_id, row["project_id"], "revision", o["id"], "ready",
                     json.dumps({"decision_id": decision_id, "key": key, "reason": reason[:200]}),
                     db.now_utc(), None, 0))
            candidates.append({"unit": g_id, "output_id": o["id"], "disposition": "queued",
                               "work_item_id": item_id})

    with conn:
        new_status = {"accept": "approved", "edit": "approved", "reject": "disputed", "supersede": "superseded"}[action]
        conn.execute("UPDATE decisions SET status=?, resolved_at=? WHERE id=?",
                     (new_status, db.now_utc(), decision_id))
        if action == "edit" and value:
            conn.execute("UPDATE decisions SET value_json=? WHERE id=?", (json.dumps(value), decision_id))
        conn.execute("INSERT INTO audit_log (command, payload, created_at) VALUES (?,?,?)",
                     ("translation.resolveDecision",
                      json.dumps({"decision_id": decision_id, "action": action}), db.now_utc()))

    return {"decision_id": decision_id, "status": new_status, "candidates": candidates}


def unit_history(conn, unit_id: str) -> dict:
    """Lineage from proposals/decisions to versions, checks, and work (PLAN §8.6)."""
    rows = [dict(r) for r in conn.execute(
        "SELECT id, version, origin, run_id, lineage, review_state, release_state, created_at "
        "FROM outputs WHERE group_id=? ORDER BY version", (unit_id,)).fetchall()]
    if not rows:
        raise UsageError(f"no versions found for unit {unit_id}")
    work = [dict(r) for r in conn.execute(
        "SELECT * FROM work_items WHERE target_output_id IN (SELECT id FROM outputs WHERE group_id=?)",
        (unit_id,)).fetchall()]
    return {"unit_id": unit_id, "versions": rows, "work_items": work}
