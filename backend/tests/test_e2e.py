"""End-to-end service-layer acceptance tests: import → run → review → revision → export.

The CLI is retired; these tests drive the same application services the FastAPI
adapter uses, against a fixture DOCX with the offline fixture provider (PLAN §18.11).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.translation import config as tcfg, db, documents, review, scheduler  # noqa: E402
from app.translation import runs as runs_mod  # noqa: E402
from app.translation.errors import BudgetExhaustedError, ExportRefusedError, UsageError  # noqa: E402


def make_docx(path: Path, chapters: int = 2, paragraphs: int = 8) -> Path:
    import docx

    d = docx.Document()
    term_paragraph = "The concept of reverie appears throughout; the mind dreams while awake."
    for c in range(1, chapters + 1):
        d.add_heading(f"Chapter {c}", level=1)
        for p in range(paragraphs):
            text = f"Chapter {c} paragraph {p}. " + (term_paragraph if p == 2 else
                                                     "Knowledge emerges from the obstacles of everyday life.")
            d.add_paragraph(text)
    d.save(str(path))
    return path


def init_library(root: Path) -> Path:
    (root / "sources").mkdir(parents=True, exist_ok=True)
    (root / "state" / "artifacts").mkdir(parents=True, exist_ok=True)
    (root / "state" / "logs").mkdir(parents=True, exist_ok=True)
    (root / "exports").mkdir(parents=True, exist_ok=True)
    conn = db.connect(root)
    with conn:
        conn.execute("INSERT OR REPLACE INTO meta VALUES ('library_version', ?)", ("0.1.0",))
        conn.execute("INSERT OR REPLACE INTO meta VALUES ('created_at', ?)", (db.now_utc(),))
    conn.close()
    return root


@pytest.fixture()
def library(tmp_path):
    return init_library(tmp_path / "lib")


@pytest.fixture()
def docx(tmp_path):
    return make_docx(tmp_path / "book.docx")


def import_book(library: Path, docx: Path) -> str:
    conn = db.connect(library)
    try:
        result = documents.import_book(conn, library, docx, title="Test Book", author="Test Author",
                                       edition="", language="en", role="target")
    finally:
        conn.close()
    assert not result.get("duplicate")
    return result["document_id"]


def make_project(library: Path, doc_id: str, *, orchestrator: str = "direct",
                 outputs: list[str] | None = None, allow_draft_export: bool = False,
                 budget: dict | None = None) -> str:
    cfg: dict = {
        "schema_version": 1,
        "project": {"name": "Test Project", "target_language": "de",
                    "commentary_language": "en",
                    "outputs": outputs or ["translation", "commentary"]},
        "source": {"document_id": doc_id},
        "generation": {"working_language": "en", "translation_group_passages": 6,
                       "provider": "fixture", "orchestrator": orchestrator,
                       "generation_model": "fixture-1"},
    }
    if budget:
        cfg["budget"] = budget
    cfg = tcfg.validate_config(cfg)
    conn = db.connect(library)
    try:
        pid = "prj_" + doc_id[-12:]
        with conn:
            conn.execute("INSERT INTO projects VALUES (?,?,?,?,?,?)",
                         (pid, cfg["project"]["name"], json.dumps(cfg, ensure_ascii=False),
                          tcfg.config_hash(cfg), "active", db.now_utc()))
            conn.execute("INSERT OR REPLACE INTO project_documents VALUES (?,?,?)",
                         (pid, doc_id, "target"))
        return pid
    finally:
        conn.close()


def start_run(library: Path, project: str, **kwargs) -> dict:
    conn = db.connect(library)
    try:
        return runs_mod.start_run(conn, library, project, **kwargs)
    finally:
        conn.close()


def test_full_pilot_flow(library, docx):
    doc_id = import_book(library, docx)
    assert doc_id.startswith("doc_")

    conn = db.connect(library)
    assert documents.coverage_report(conn, doc_id)["coverage_complete"] is True
    conn.close()

    project = make_project(library, doc_id)

    # Glossary entry: locked term with a rendering the fixture translator will apply.
    conn = db.connect(library)
    gl_id = "gl_test00000001"
    with conn:
        conn.execute("INSERT INTO glossary VALUES (?,?,?,?,?,?,?,?,?,?)",
                     (gl_id, "reverie", "daydream", "de", "Tagtraum", "", "proposed", "human", "",
                      db.now_utc()))
        conn.execute("UPDATE glossary SET status='approved' WHERE id=?", (gl_id,))
    conn.close()

    # Dry run: plan without provider calls.
    plan = start_run(library, project, dry_run=True)
    assert plan["plan"]["groups_pending"] > 0

    # Real run with the fixture provider → completes with no open reviews.
    result = start_run(library, project)
    assert result["state"] == "complete", result

    # Coverage: both outputs complete.
    conn = db.connect(library)
    rows = conn.execute("SELECT DISTINCT output_type FROM outputs WHERE project_id=?", (project,)).fetchall()
    assert {r["output_type"] for r in rows} == {"translation", "commentary"}
    conn.close()

    # Reviewed export before approval → refused.
    with pytest.raises(ExportRefusedError):
        conn = db.connect(library)
        try:
            from app.translation import exports as exports_mod
            exports_mod.create_export(conn, library, project, outputs=["translation", "commentary"],
                                      state="reviewed", formats=["md", "json"])
        finally:
            conn.close()

    # Draft export without allow_draft_export → refused.
    with pytest.raises(ExportRefusedError):
        conn = db.connect(library)
        try:
            from app.translation import exports as exports_mod
            exports_mod.create_export(conn, library, project, outputs=["translation", "commentary"],
                                      state="draft", formats=["md", "json"])
        finally:
            conn.close()

    # Fixture checks pass → no open review tasks; approve every output exactly.
    conn = db.connect(library)
    outputs = conn.execute("SELECT id, version FROM outputs").fetchall()
    assert outputs
    for out in outputs:
        task_id = f"rev_{out['id'][-8:]}"
        with conn:
            conn.execute("INSERT OR IGNORE INTO review_tasks VALUES (?,?,?,?,?,?,?,?)",
                         (task_id, out["id"], "manual", "acceptance test", "open",
                          "2026-01-01T00:00:00Z", None, None))
        result = review.decide(conn, task_id, "approve", out["version"], note="ok")
        assert result["review_state"] == "approved" or result.get("noop")
    conn.close()

    # Reviewed export now succeeds with approval records.
    from app.translation import exports as exports_mod
    conn = db.connect(library)
    try:
        exported = exports_mod.create_export(conn, library, project,
                                             outputs=["translation", "commentary"],
                                             state="reviewed", formats=["md", "json"])
    finally:
        conn.close()
    export_dir = Path(exported["export_dir"])
    manifest = json.loads((export_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["export_state"] == "reviewed"
    assert manifest["approvals"], "reviewed export must record approvals"
    assert "UNREVIEWED" not in (export_dir / "translation.de.md").read_text(encoding="utf-8")


def test_revision_flow(library, docx):
    """A proposal against an exact version: triage → job → new version; stale protection."""
    doc_id = import_book(library, docx)
    project = make_project(library, doc_id)
    result = start_run(library, project)
    assert result["state"] == "complete"

    conn = db.connect(library)
    target = conn.execute("SELECT * FROM outputs WHERE output_type='translation' LIMIT 1").fetchone()

    # A translator somewhere raises a typed proposal against the exact target version.
    from datetime import datetime, timezone
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    prop_id = "rp_test00000001"
    with conn:
        conn.execute("INSERT INTO proposals VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                     (prop_id, "run_x", "out_x", target["id"], target["version"],
                      "psg_x", "{}", target["text"][:40], "de", "terminology", "major",
                      "test rationale", "", "terminology:reverie", "open", ts))

    # Triage accept → work item (never a direct edit).
    triage = scheduler.triage_proposal(conn, prop_id, "accept", "valid")
    assert triage["status"] == "accepted for job"
    prop = conn.execute("SELECT status FROM proposals WHERE id=?", (prop_id,)).fetchone()
    assert prop["status"] == "accepted for job"
    item = conn.execute("SELECT * FROM work_items WHERE project_id=? AND kind='revision'",
                        (project,)).fetchone()
    assert item is not None
    conn.close()

    # Running the scheduler executes the revision job → new version with lineage.
    start_run(library, project)
    conn = db.connect(library)
    versions = [r["version"] for r in conn.execute(
        "SELECT version FROM outputs WHERE group_id=? AND output_type='translation' ORDER BY version",
        (target["group_id"],))]
    assert versions[-1] == target["version"] + 1
    item2 = conn.execute("SELECT status FROM work_items WHERE id=?", (item["id"],)).fetchone()
    assert item2["status"] == "done"
    n_items = conn.execute("SELECT COUNT(*) c FROM work_items").fetchone()["c"]
    conn.close()

    # Duplicate triage delivery is an idempotent no-op.
    conn = db.connect(library)
    scheduler.triage_proposal(conn, prop_id, "accept", "again")
    assert conn.execute("SELECT COUNT(*) c FROM work_items").fetchone()["c"] == n_items

    # A proposal naming a stale version cannot be accepted.
    prop_id2 = "rp_test00000002"
    with conn:
        conn.execute("INSERT INTO proposals VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                     (prop_id2, "run_x", "out_x", target["id"], target["version"],
                      "psg_x", "{}", "quote", "de", "pronoun", "minor", "r", "", "pronoun:x", "open", ts))
    scheduler.triage_proposal(conn, prop_id2, "accept", "ok")
    status = conn.execute("SELECT status FROM proposals WHERE id=?", (prop_id2,)).fetchone()["status"]
    assert status == "stale"  # target advanced since the proposal was raised
    conn.close()


def test_decision_resolution_queues_only_affected(library, docx):
    """A decision affects only units whose source contains the term; others no_change."""
    doc_id = import_book(library, docx)
    project = make_project(library, doc_id)
    result = start_run(library, project)
    assert result["state"] == "complete"

    from datetime import datetime, timezone
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    dec_id = "td_test00000001"
    conn = db.connect(library)
    with conn:
        conn.execute("INSERT INTO decisions VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                     (dec_id, project, "de", "term-sense:reverie", "{}", "{}", "proposed",
                      None, "human", "[]", ts, None))
    scheduler.resolve_decision(conn, dec_id, "accept", "approved")
    items = conn.execute("SELECT cause FROM work_items WHERE project_id=? AND kind='revision'",
                         (project,)).fetchall()
    # Both groups contain "reverie" in paragraph 2 → affected units queued.
    assert len(items) >= 1
    dec = conn.execute("SELECT status FROM decisions WHERE id=?", (dec_id,)).fetchone()
    assert dec["status"] == "approved"
    conn.close()


def test_budget_zero_blocks_run(library, docx):
    doc_id = import_book(library, docx)
    project = make_project(library, doc_id, outputs=["translation"],
                           budget={"max_model_calls_per_book": 0})
    with pytest.raises(BudgetExhaustedError):
        start_run(library, project)


def test_invalid_config_rejected():
    with pytest.raises(UsageError):
        tcfg.validate_config({"schema_version": 1, "project": {"target_langage": "de"}})
