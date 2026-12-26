"""Evidence pack construction (PLAN §8.3): same-book context + cross-corpus FTS + glossary."""
from __future__ import annotations

import uuid


def build_evidence_pack(
    conn,
    project_id: str,
    doc_id: str,
    group_passages: list[dict],
    retrieval_mode: str,
    cross_corpus_k: int,
) -> list[dict]:
    """Return evidence items shaped per PLAN §8.3; exact quotations fetched from stored passages."""
    items: list[dict] = []
    seen: set[str] = set()

    def _pid(row) -> str:
        try:
            return row["id"]
        except (KeyError, IndexError):
            return row["passage_id"]

    def add(psg_row, signal: str, why: str) -> None:
        if psg_row is None:
            return
        pid = _pid(psg_row)
        if pid in seen:
            return
        seen.add(pid)
        chapter_id = psg_row.get("chapter_id") if hasattr(psg_row, "get") else psg_row["chapter_id"]
        items.append({
            "evidence_id": f"ev_{uuid.uuid4().hex[:12]}",
            "work_id": doc_id,
            "edition_id": doc_id,
            "chapter_id": chapter_id,
            "passage_id": pid,
            "source_revision": "rev_1",
            "span": {"start": 0, "end": len(psg_row["text"])},
            "quote": psg_row["text"],
            "retrieval_signal": signal,
            "suggested_by": "human" if signal == "pinned_reference" else signal,
            "why_included": why,
        })

    # 1. Local context: the group itself is always in the pack.
    for p in group_passages:
        add(p, "local", "member of the generation group")

    # 2. Cross-corpus lexical search over the authorized corpus (FTS5).
    if retrieval_mode == "same_book_cross_corpus" and group_passages:
        terms = " OR ".join(
            '"' + w.replace('"', "") + '"'
            for p in group_passages
            for w in p["text"].split()
            if len(w) > 4
        )[:1000]
        if terms:
            try:
                hits = conn.execute(
                    "SELECT passage_id FROM passages_fts WHERE passages_fts MATCH ? "
                    "ORDER BY bm25(passages_fts) LIMIT ?",
                    (terms, cross_corpus_k),
                ).fetchall()
            except Exception:
                hits = []
            for h in hits:
                row = conn.execute("SELECT * FROM passages WHERE id=?", (h["passage_id"],)).fetchone()
                add(row, "lexical", "cross-corpus lexical match (FTS5)")

    return items


def snapshot_quotes(conn, items: list[dict]) -> bool:
    """Verify every quoted span is byte-for-byte faithful to the stored passage (PLAN §8.3 step 6)."""
    for it in items:
        row = conn.execute("SELECT text FROM passages WHERE id=?", (it["passage_id"],)).fetchone()
        if row is None or row["text"] != it["quote"]:
            return False
    return True
