"""E2E: run the real translation engine on ONE group (first 3 passages) via a live provider.

Usage (from backend/):
    LLM_BASE_URL=https://api.avalai.ir/v1 LLM_KEY=... TRANSLATION_MODEL=deepseek-v4.1-flash \
        python -I tests/e2e_three_passages.py <project_id> [--passages 3]
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.translation import db, runs
from app.translation.llm import Gateway
from app.translation import maf_adapter
from app.translation.config import load_config


def main() -> int:
    project_id = sys.argv[1] if len(sys.argv) > 1 else "prj_cd2ee37ef307"
    n = int(sys.argv[sys.argv.index("--passages") + 1]) if "--passages" in sys.argv else 3

    library_root = Path(os.environ.get("TRANSLATION_LIBRARY_DIR", "../library")).resolve()
    conn = db.connect(library_root)
    cfg = load_config(library_root / "state" / "project.toml") if False else json.loads(
        conn.execute("SELECT config FROM projects WHERE id=?", (project_id,)).fetchone()[0])
    doc_id = runs._target_document(conn, project_id)

    groups = [dict(r) for r in conn.execute(
        "SELECT * FROM passage_groups WHERE document_id=? ORDER BY ordinal", (doc_id,)).fetchall()]
    group = groups[0]
    passages = [dict(r) for r in conn.execute(
        "SELECT p.id AS passage_id, p.text FROM passages p JOIN group_passages gp ON gp.passage_id=p.id "
        "WHERE gp.group_id=? ORDER BY gp.ordinal", (group["id"],)).fetchall()]
    print(f"project={project_id} doc={doc_id} group={group['id']} "
          f"(group has {len(passages)} passages; using first {n})\n")
    passages = passages[:n]

    provider = cfg.get("generation", {}).get("provider", "openai")
    model = cfg.get("generation", {}).get("generation_model") or os.environ.get("TRANSLATION_MODEL", "deepseek-v4.1-flash")
    orchestrator = cfg.get("generation", {}).get("orchestrator", "maf")
    print(f"provider={provider} model={model} orchestrator={orchestrator}\n")
    gateway = maf_adapter.build_gateway(provider, model,
                                        cfg.get("generation", {}).get("embedding_model", "fixture-embed"),
                                        usage_sink=[])

    try:
        plan = runs.process_group(conn, "run_e2e", project_id, cfg, gateway, group, passages)
    except Exception as e:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        print(f"FAILED: {type(e).__name__}: {e}")
        remediation = getattr(e, "remediation", "")
        if remediation:
            print(f"remediation: {remediation}")
        return 1

    print(json.dumps(plan, ensure_ascii=False, indent=2)[:4000])
    print("\nusage:", gateway.usage_sink)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
