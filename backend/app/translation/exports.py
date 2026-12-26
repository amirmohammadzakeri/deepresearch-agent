"""Export service: labelled, checksummed bundles with manifests (PLAN §18.9)."""
from __future__ import annotations

import hashlib
import json
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

from . import db
from .errors import ExportRefusedError, UsageError

UNREVIEWED_HEADER = "UNREVIEWED DRAFT — NOT EXPERT APPROVED"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def create_export(conn, library_root: Path, project_id: str, *, outputs: list[str],
                  state: str, formats: list[str], out_dir: Path | None = None,
                  force: bool = False, allow_external: bool = False) -> dict:
    proj = conn.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
    if not proj:
        raise UsageError(f"project not found: {project_id}")
    cfg = json.loads(proj["config"])
    proj_cfg = cfg.get("project", {})

    if state == "draft" and not cfg.get("review", {}).get("allow_draft_export", False):
        raise ExportRefusedError(
            "draft export refused: review.allow_draft_export is false",
            remediation="enable allow_draft_export in the project config or export state=reviewed")

    root = (out_dir or library_root / cfg.get("export", {}).get("directory", "exports")).resolve()
    if allow_external:
        root.mkdir(parents=True, exist_ok=True)
    else:
        library_resolved = library_root.resolve()
        if library_resolved not in root.parents and root != library_resolved:
            raise ExportRefusedError(
                f"output path {root} is outside the library; pass --allow-external-output to override")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    export_dir = root / f"export-{stamp}-{uuid.uuid4().hex[:6]}"
    tmp_dir = export_dir.with_suffix(".tmp")

    # Reviewed export: every eligible passage must have an approved current version (PLAN §18.9).
    doc_rows = conn.execute(
        "SELECT document_id FROM project_documents WHERE project_id=? AND role='target'",
        (project_id,)).fetchall()
    if not doc_rows:
        raise ExportRefusedError("project has no target document")
    doc_id = doc_rows[0]["document_id"]

    passages = [dict(r) for r in conn.execute(
        "SELECT * FROM passages WHERE document_id=? ORDER BY ordinal", (doc_id,)).fetchall()]
    lang_map = {"translation": proj_cfg.get("target_language", "en"),
                "commentary": proj_cfg.get("commentary_language", "en")}

    per_passage_status: dict[str, dict] = {}
    blocking: list[str] = []
    chosen: dict[str, dict] = {}

    for output_type in outputs:
        if output_type not in ("translation", "commentary"):
            raise UsageError(f"--outputs must be translation and/or commentary, got {output_type}")
        language = lang_map[output_type]
        rows = [dict(r) for r in conn.execute(
            "SELECT * FROM outputs WHERE project_id=? AND output_type=? AND language=? ORDER BY group_id, version",
            (project_id, output_type, language)).fetchall()]
        current_by_group: dict[str, dict] = {}
        for r in rows:
            current_by_group[r["group_id"]] = r
        for psg in passages:
            g = conn.execute(
                "SELECT group_id FROM group_passages WHERE passage_id=?", (psg["id"],)).fetchone()
            row = current_by_group.get(g["group_id"]) if g else None
            if row is None:
                per_passage_status[psg["id"]] = {"output_type": output_type, "status": "missing"}
                blocking.append(f"{psg['id']}: no {output_type} version")
                continue
            if state == "reviewed" and row["review_state"] != "approved":
                per_passage_status[psg["id"]] = {"output_type": output_type, "status": row["review_state"]}
                blocking.append(f"{psg['id']}: {output_type} version {row['version']} is "
                                f"{row['review_state']}, not approved")
        chosen[output_type] = current_by_group

    if blocking and state == "reviewed":
        raise ExportRefusedError(
            f"reviewed export refused: {len(blocking)} blocking passages",
            details={"blocking": blocking[:20]},
            remediation="approve the exact current versions or export --state draft")

    try:
        tmp_dir.mkdir(parents=True)
        files: dict[str, str] = {}

        passage_rows = []
        for psg in passages:
            entry = {"passage_id": psg["id"], "chapter_id": psg["chapter_id"], "ordinal": psg["ordinal"],
                     "char_start": psg["char_start"], "char_end": psg["char_end"]}
            for ot, groups_map in chosen.items():
                g = conn.execute("SELECT group_id FROM group_passages WHERE passage_id=?",
                                 (psg["id"],)).fetchone()
                row = groups_map.get(g["group_id"]) if g else None
                if row:
                    entry[f"{ot}_output_id"] = row["id"]
                    entry[f"{ot}_version"] = row["version"]
                    entry[f"{ot}_review_state"] = row["review_state"]
            passage_rows.append(entry)

        if "translation" in chosen:
            lang = lang_map["translation"]
            segments_by_passage = {}
            for row in chosen["translation"].values():
                for seg in json.loads(row["segments"]):
                    segments_by_passage[seg["passage_id"]] = seg["text"]
            if "md" in formats:
                p = tmp_dir / f"translation.{lang}.md"
                lines = []
                if state == "draft":
                    lines.append(f"> **{UNREVIEWED_HEADER}**\n")
                for psg in passages:
                    lines.append(f"<!-- passage: {psg['id']} -->")
                    lines.append(segments_by_passage.get(psg["id"], "«missing»"))
                    lines.append("")
                p.write_text("\n".join(lines), encoding="utf-8")
                files["translation_md"] = str(p)
            if "json" in formats:
                p = tmp_dir / f"translation.{lang}.json"
                p.write_text(json.dumps(
                    {"output_type": "translation", "language": lang, "export_state": state,
                     "segments": [{"passage_id": k, "text": v} for k, v in segments_by_passage.items()]},
                    ensure_ascii=False, indent=2), encoding="utf-8")
                files["translation_json"] = str(p)

        if "commentary" in chosen:
            lang = lang_map["commentary"]
            by_passage: dict[str, dict] = {}
            for row in chosen["commentary"].values():
                artifact = json.loads(row["artifact"])
                for pid in json.loads(row["passage_ids"]):
                    by_passage[pid] = artifact
            if "md" in formats:
                p = tmp_dir / f"commentary.{lang}.md"
                lines = []
                if state == "draft":
                    lines.append(f"> **{UNREVIEWED_HEADER}**\n")
                for psg in passages:
                    art = by_passage.get(psg["id"])
                    if not art:
                        continue
                    lines.append(f"## {psg['id']}")
                    sections = art.get("sections", {})
                    for heading in ("meaning", "argument_structure", "cross_work_context",
                                    "alternative_readings", "translation_notes"):
                        body = sections.get(heading, "")
                        if body:
                            lines.append(f"### {heading.replace('_', ' ').title()}\n{body}")
                    for i, claim in enumerate(art.get("claims", [])):
                        for ev in claim.get("evidence", []):
                            lines.append(f"[{claim.get('section', 'claim')}:{i}] ({ev['asserted_support']}) "
                                         f"evidence={ev['evidence_id']}")
                    lines.append("")
                p.write_text("\n".join(lines), encoding="utf-8")
                files["commentary_md"] = str(p)
            if "json" in formats:
                p = tmp_dir / f"commentary.{lang}.json"
                p.write_text(json.dumps(
                    {"output_type": "commentary", "language": lang, "export_state": state,
                     "artifacts": list(chosen["commentary"].values())},
                    ensure_ascii=False, indent=2), encoding="utf-8")
                files["commentary_json"] = str(p)

        p = tmp_dir / "passages.jsonl"
        p.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in passage_rows), encoding="utf-8")
        files["passages_jsonl"] = str(p)

        p = tmp_dir / "evidence.jsonl"
        ev_lines = []
        for row in conn.execute(
                "SELECT es.items FROM evidence_snapshots es JOIN outputs o ON o.id=es.output_id "
                "WHERE o.project_id=?", (project_id,)).fetchall():
            for item in json.loads(row["items"]):
                ev_lines.append(json.dumps(item, ensure_ascii=False))
        p.write_text("\n".join(ev_lines), encoding="utf-8")
        files["evidence_jsonl"] = str(p)

        checksums = {Path(fp).name: _sha256(Path(fp)) for fp in files.values()}
        manifest = {
            "schema_version": 1,
            "project_id": project_id,
            "source_documents": [{"document_id": doc_id, "edition": ""}],
            "output_types": outputs,
            "languages": {k: v for k, v in lang_map.items() if k in chosen},
            "export_state": state,
            "contains_unreviewed_material": state == "draft",
            "created_at": db.now_utc(),
            "engine_version": "0.1.0",
            "config_hash": proj["config_hash"],
            "per_passage_status": per_passage_status,
            "counts": {"passages": len(passages)},
            "file_checksums_sha256": checksums,
        }
        if state == "reviewed":
            approvals = {}
            for ot, groups_map in chosen.items():
                for row in groups_map.values():
                    dec = conn.execute(
                        "SELECT reviewer, created_at, note FROM review_decisions WHERE output_id=? AND "
                        "output_version=? AND action='approve' ORDER BY created_at DESC LIMIT 1",
                        (row["id"], row["version"])).fetchone()
                    if dec:
                        approvals[row["id"]] = {"reviewer": dec["reviewer"], "timestamp": dec["created_at"],
                                                "note": dec["note"], "version": row["version"]}
            manifest["approvals"] = approvals
        p = tmp_dir / "manifest.json"
        p.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        files["manifest"] = str(p)

        # Atomic rename after all files validate (PLAN §18.9.6).
        export_dir.parent.mkdir(parents=True, exist_ok=True)
        if export_dir.exists():
            if not force:
                raise ExportRefusedError(f"output directory already exists: {export_dir}")
            shutil.rmtree(export_dir)
        tmp_dir.rename(export_dir)
    except Exception:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise

    with conn:
        conn.execute("INSERT INTO audit_log (command, payload, created_at) VALUES (?,?,?)",
                     ("exports.create", json.dumps({"project_id": project_id, "state": state,
                                                    "dir": str(export_dir)}), db.now_utc()))
    return {"export_dir": str(export_dir), "state": state, "files": list(checksums), "manifest": manifest}


def export_status(conn, library_root: Path, project_id: str) -> dict:
    cfg = json.loads(conn.execute("SELECT config FROM projects WHERE id=?", (project_id,)).fetchone()["config"])
    root = library_root / cfg.get("export", {}).get("directory", "exports")
    exports = []
    if root.exists():
        for d in sorted(root.iterdir()):
            mf = d / "manifest.json"
            if d.is_dir() and mf.exists():
                m = json.loads(mf.read_text(encoding="utf-8"))
                exports.append({"dir": d.name, "state": m.get("export_state"),
                                "created_at": m.get("created_at")})
    return {"project_id": project_id, "exports": exports}
