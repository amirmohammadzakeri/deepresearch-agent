"""MAF adapter seam tests (PLAN §6.2, §6.7).

Contract: replacing direct role calls with the MAF adapter changes nothing in
artifact schemas, prompt content, checks, or persisted state.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.translation.llm import Gateway  # noqa: E402
from app.translation.maf_adapter import MAF_AVAILABLE, MafGateway  # noqa: E402

CTX = {
    "task": "translate",
    "passages": [{"passage_id": "psg_a", "text": "The reverie of the mind."},
                 {"passage_id": "psg_b", "text": "Knowledge emerges from obstacles."}],
    "glossary": [{"glossary_entry_id": "gl_1", "term": "reverie", "sense": "daydream",
                  "language": "de", "rendering": "Tagtraum", "alternatives": []}],
    "target_language": "de",
    "evidence_snapshot_id": "evs_test",
}

REQUIRED = ["segments", "text", "proposals", "constraints", "decision_requests"]


@pytest.mark.skipif(not MAF_AVAILABLE, reason="agent-framework not installed")
def test_maf_fixture_gateway_matches_direct_gateway():
    direct = Gateway(provider="fixture", model="fixture-1")
    maf = MafGateway(provider="fixture", model="fixture-1")

    d = direct.complete_structured("translator", "sys", json.dumps(CTX), REQUIRED)
    m = maf.complete_structured("translator", "sys", json.dumps(CTX), REQUIRED)

    assert m.data == d.data
    assert m.data["segments"][0]["text"].startswith("The Tagtraum of the mind.")

    # Usage is recorded identically.
    assert maf.usage_sink and maf.usage_sink[0][0] == "translator"


@pytest.mark.skipif(not MAF_AVAILABLE, reason="agent-framework not installed")
def test_maf_gateway_validates_schema():
    maf = MafGateway(provider="fixture", model="fixture-1")
    from app.translation.errors import ProviderError
    with pytest.raises(ProviderError):
        maf.complete_structured("translator", "sys", json.dumps(CTX),
                                ["segments", "text", "proposals", "constraints",
                                 "decision_requests", "nonexistent_key"])


@pytest.mark.skipif(not MAF_AVAILABLE, reason="agent-framework not installed")
def test_maf_end_to_end_run(tmp_path):
    """Full service flow with generation.orchestrator='maf' (the default)."""
    import docx

    from app.translation import db, documents
    from app.translation import runs as runs_mod
    from app.translation.config import config_hash, validate_config

    library = tmp_path / "lib"
    (library / "state").mkdir(parents=True)
    conn = db.connect(library)

    book = docx.Document()
    book.add_heading("Chapter 1", level=1)
    for i in range(7):
        book.add_paragraph(f"Para {i}. The concept of reverie appears; the mind dreams while awake.")
    book.save(str(tmp_path / "book.docx"))

    result = documents.import_book(conn, library, tmp_path / "book.docx", title="T",
                                   author="", edition="", language="en", role="target")
    doc_id = result["document_id"]

    cfg = validate_config({
        "schema_version": 1,
        "project": {"name": "MAF E2E", "target_language": "de", "commentary_language": "en",
                    "outputs": ["translation", "commentary"]},
        "source": {"document_id": doc_id},
        "generation": {"provider": "fixture", "orchestrator": "maf", "generation_model": "fixture-1"},
    })
    project = "prj_mafe2e00001"
    with conn:
        conn.execute("INSERT INTO projects VALUES (?,?,?,?,?,?)",
                     (project, cfg["project"]["name"], json.dumps(cfg, ensure_ascii=False),
                      config_hash(cfg), "active", db.now_utc()))
        conn.execute("INSERT OR REPLACE INTO project_documents VALUES (?,?,?)",
                     (project, doc_id, "target"))

    result = runs_mod.start_run(conn, library, project)
    assert result["state"] == "complete", result

    # Usage was attributed to roles through the MAF adapter.
    roles = {r["role"] for r in conn.execute(
        "SELECT DISTINCT role FROM usage_records WHERE run_id=?", (result["run_id"],))}
    assert {"analyst", "translator", "commentary-writer"} <= roles
    conn.close()
