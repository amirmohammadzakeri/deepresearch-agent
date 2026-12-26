"""Ingestion: DOCX parsing, passage segmentation, generation groups (PLAN §8.1)."""
from __future__ import annotations

import hashlib
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

from . import db
from .errors import UsageError, ConflictError


def _docx_paragraphs(path: Path) -> list[tuple[str, str, int]]:
    """Yield (text, style_name, heading_level) for non-empty body paragraphs."""
    try:
        import docx  # python-docx
    except ImportError as e:  # pragma: no cover
        raise UsageError("python-docx is required for DOCX import: pip install python-docx") from e

    document = docx.Document(str(path))
    rows: list[tuple[str, str, int]] = []
    for para in document.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        style = (para.style.name if para.style is not None else "") or ""
        level = 0
        if style.lower().startswith("heading"):
            try:
                level = int(style.split()[-1])
            except ValueError:
                level = 1
        rows.append((text, style, level))
    if not rows:
        raise UsageError(f"{path.name}: no text content found in DOCX body")
    return rows


def import_book(
    conn,
    library_root: Path,
    docx_path: Path,
    *,
    title: str,
    author: str,
    edition: str,
    language: str,
    role: str = "reference",
    group_size: int = 6,
    force_duplicate: bool = False,
) -> dict:
    """Import one DOCX: immutable original, segmentation, groups, FTS index."""
    if not docx_path.exists():
        raise UsageError(f"file not found: {docx_path}")
    if docx_path.suffix.lower() != ".docx":
        raise UsageError(f"only .docx files are supported in the pilot (got {docx_path.name}); "
                         "save legacy .doc as .docx before import")

    sha = hashlib.sha256(docx_path.read_bytes()).hexdigest()
    existing = conn.execute("SELECT id FROM documents WHERE sha256=?", (sha,)).fetchone()
    if existing and not force_duplicate:
        return {"document_id": existing["id"], "duplicate": True,
                "message": "identical content already imported in this library"}

    doc_id = f"doc_{uuid.uuid4().hex[:12]}"
    dest = library_root / "sources" / doc_id
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copy2(docx_path, dest / "original.docx")

    rows = _docx_paragraphs(docx_path)
    ts = db.now_utc()

    # Chapter structure from heading paragraphs; text before the first heading is front matter.
    chapters: list[tuple[str, int, str]] = []
    current_chapter_id: str | None = None
    passages: list[tuple[str, str | None, str, int, int]] = []
    stream_len = 0

    for text, style, level in rows:
        if level > 0:
            ch_id = f"ch_{uuid.uuid4().hex[:12]}"
            chapters.append((ch_id, len(chapters), text))
            current_chapter_id = ch_id

        p_id = f"psg_{uuid.uuid4().hex[:12]}"
        start = stream_len
        stream_len += len(text) + 1
        passages.append((p_id, current_chapter_id, text, start, stream_len - 1))

    # Groups of contiguous passages (generation units, PLAN §8.1).
    groups: list[tuple[str, int, list[str]]] = []
    for i in range(0, len(passages), group_size):
        chunk = passages[i:i + group_size]
        g_id = f"grp_{uuid.uuid4().hex[:12]}"
        groups.append((g_id, len(groups), [p[0] for p in chunk]))

    with conn:
        conn.execute(
            "INSERT INTO documents VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (doc_id, str(dest / "original.docx"), sha, title, author, edition, language, role,
             len(chapters), len(passages), len(groups), "imported", ts),
        )
        for ch_id, ordinal, ch_title in chapters:
            conn.execute("INSERT INTO chapters VALUES (?,?,?,?)", (ch_id, doc_id, ordinal, ch_title))
        for ordinal, (p_id, ch_id, text, start, end) in enumerate(passages):
            conn.execute("INSERT INTO passages VALUES (?,?,?,?,?,?,?)", (p_id, doc_id, ch_id, ordinal, text, start, end))
        for g_id, ordinal, p_ids in groups:
            conn.execute("INSERT INTO passage_groups VALUES (?,?,?,?)", (g_id, doc_id, ordinal, len(p_ids)))
            for j, p_id in enumerate(p_ids):
                conn.execute("INSERT INTO group_passages VALUES (?,?,?)", (g_id, p_id, j))
        for p_id, _c, text, _s, _e in passages:
            conn.execute("INSERT INTO passages_fts (passage_id, text) VALUES (?,?)", (p_id, text))

    return {
        "document_id": doc_id,
        "duplicate": False,
        "chapters": len(chapters),
        "passages": len(passages),
        "groups": len(groups),
        "characters": stream_len,
        "coverage": "complete",
        "path": str(dest / "original.docx"),
    }


def coverage_report(conn, doc_id: str) -> dict:
    doc = conn.execute("SELECT * FROM documents WHERE id=?", (doc_id,)).fetchone()
    if not doc:
        raise UsageError(f"document not found: {doc_id}")
    n_pass = conn.execute("SELECT COUNT(*) c FROM passages WHERE document_id=?", (doc_id,)).fetchone()["c"]
    n_grp = conn.execute(
        "SELECT COUNT(*) c FROM group_passages gp JOIN passage_groups g ON g.id=gp.group_id "
        "WHERE g.document_id=?", (doc_id,)).fetchone()["c"]
    return {
        "document_id": doc_id,
        "passages": n_pass,
        "grouped_passages": n_grp,
        "coverage_complete": n_pass == n_grp,
        "ordering": "document-global ordinal ascending",
    }


def remove_document(conn, library_root: Path, doc_id: str) -> dict:
    doc = conn.execute("SELECT * FROM documents WHERE id=?", (doc_id,)).fetchone()
    if not doc:
        raise UsageError(f"document not found: {doc_id}")
    with conn:
        p_ids = [r["id"] for r in conn.execute("SELECT id FROM passages WHERE document_id=?", (doc_id,))]
        for pid in p_ids:
            conn.execute("DELETE FROM passages_fts WHERE passage_id=?", (pid,))
        conn.execute("DELETE FROM group_passages WHERE group_id IN (SELECT id FROM passage_groups WHERE document_id=?)", (doc_id,))
        conn.execute("DELETE FROM passage_groups WHERE document_id=?", (doc_id,))
        conn.execute("DELETE FROM passages WHERE document_id=?", (doc_id,))
        conn.execute("DELETE FROM chapters WHERE document_id=?", (doc_id,))
        conn.execute("DELETE FROM project_documents WHERE document_id=?", (doc_id,))
        conn.execute("DELETE FROM documents WHERE id=?", (doc_id,))
    shutil.rmtree(library_root / "sources" / doc_id, ignore_errors=True)
    return {"document_id": doc_id, "removed": True}
