"""Run engine: evidence pack → analyst → translator/commentary → deterministic checks (PLAN §6.5, §8.4–8.5).

Stages commit atomically to SQLite; provider calls never run inside a write
transaction. The translation scheduler's revision work items share this loop.
"""
from __future__ import annotations

import json
import uuid
from pathlib import Path

from . import db, evidence
from .errors import BudgetExhaustedError, BlockedError, ProviderError, UsageError
from .llm import Gateway


# ---------------------------------------------------------------- helpers
def _get_project(conn, project_id: str):
    row = conn.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
    if not row:
        raise UsageError(f"project not found: {project_id}")
    return row


def _load_config(conn, project_id: str) -> dict:
    return json.loads(_get_project(conn, project_id)["config"])


def _target_document(conn, project_id: str) -> str:
    rows = conn.execute(
        "SELECT document_id FROM project_documents WHERE project_id=? AND role='target'",
        (project_id,),
    ).fetchall()
    if not rows:
        raise UsageError(f"project {project_id} has no target document attached", remediation="et project attach")
    if len(rows) > 1:
        raise UsageError(f"project {project_id} has multiple target documents; pilot supports one")
    return rows[0]["document_id"]


def _current_output(conn, project_id: str, group_id: str, output_type: str, language: str):
    return conn.execute(
        "SELECT * FROM outputs WHERE project_id=? AND group_id=? AND output_type=? AND language=? "
        "ORDER BY version DESC LIMIT 1",
        (project_id, group_id, output_type, language),
    ).fetchone()


def _glossary_for(conn, language: str) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM glossary WHERE status='approved' AND language=? ORDER BY term", (language,)
    ).fetchall()
    return [
        {
            "glossary_entry_id": r["id"],
            "term": r["term"],
            "sense": r["sense"],
            "language": r["language"],
            "rendering": r["rendering"],
            "alternatives": [a for a in r["alternatives"].split("|") if a],
        }
        for r in rows
    ]


def _budget_usage(conn, run_id: str) -> int:
    row = conn.execute(
        "SELECT COALESCE(SUM(calls),0) c FROM usage_records WHERE run_id=?", (run_id,)
    ).fetchone()
    return row["c"]


# ---------------------------------------------------------------- checks
def run_deterministic_checks(conn, group_passages: list[dict], artifact: dict,
                             output_type: str, language: str, glossary: list[dict],
                             evidence_items: list[dict]) -> list[dict]:
    """Deterministic validator + verifier (PLAN §6.3, §8.5). Returns check rows."""
    checks: list[dict] = []

    if output_type == "translation":
        aligned = {s.get("passage_id") for s in artifact.get("segments", [])}
        expected = {p["passage_id"] for p in group_passages}
        ok = aligned == expected and all(s.get("text", "").strip() for s in artifact.get("segments", []))
        checks.append({"name": "passage_coverage_and_alignment", "passed": ok,
                       "details": f"aligned={len(aligned)} expected={len(expected)}"})

        failures = []
        for entry in glossary:
            for p in group_passages:
                if entry["term"].lower() not in p["text"].lower():
                    continue
                seg = next((s for s in artifact.get("segments", []) if s.get("passage_id") == p["passage_id"]), None)
                target_text = seg["text"] if seg else ""
                accepted = [entry["rendering"]] + entry.get("alternatives", [])
                if not any(a.lower() in target_text.lower() for a in accepted if a):
                    failures.append(f"{entry['term']} → {entry['rendering']} missing in {p['passage_id']}")
        checks.append({"name": "required_terms_by_sense", "passed": not failures,
                       "details": "; ".join(failures) or "all locked renderings present"})

    if output_type == "commentary":
        ev_by_id = {e["evidence_id"]: e for e in evidence_items}
        problems = []
        for claim in artifact.get("claims", []):
            for ev_ref in claim.get("evidence", []):
                eid = ev_ref.get("evidence_id")
                item = ev_by_id.get(eid)
                if item is None:
                    problems.append(f"{eid}: not in evidence snapshot")
                elif item["quote"] not in conn.execute(
                    "SELECT text FROM passages WHERE id=?", (item["passage_id"],)
                ).fetchone()["text"]:
                    problems.append(f"{eid}: quote not faithful to stored source")
        checks.append({"name": "citation_resolution_and_fidelity", "passed": not problems,
                       "details": "; ".join(problems) or "all citations resolve"})

    body = artifact.get("text", "") or json.dumps(artifact.get("sections", {}), ensure_ascii=False)
    checks.append({"name": "non_empty_output", "passed": bool(body.strip()), "details": f"chars={len(body)}"})
    return checks


# ---------------------------------------------------------------- group processing
def _call(gateway: Gateway, role: str, system: str, ctx: dict, required_keys: list[str],
          schema: dict[str, str] | None = None) -> dict:
    # Real providers need the schema in the prompt: "reply with the JSON artifact"
    # alone leaves the model guessing the shape, and the validator rejects it.
    type_note = ""
    if schema:
        type_note = " Value types: " + "; ".join(f"{k} = {v}" for k, v in schema.items()) + "."
    schema_note = (f"Your reply MUST be a single JSON object containing at least these top-level keys: "
                   f"{json.dumps(required_keys)}.{type_note}")
    correction = ""
    for attempt in range(3):
        user = (f"{system}\n{schema_note}{correction}\n\nCONTEXT_JSON:\n"
                f"{json.dumps(ctx, ensure_ascii=False)}")
        try:
            return gateway.complete_structured(role, system, user, required_keys).data
        except ProviderError as e:
            if attempt == 2:
                raise
            correction = (f"\n\nNOTE: your previous reply failed validation ({e}). "
                          "Re-reply with one JSON object containing exactly the required keys; "
                          "no prose, no markdown fencing.")
    raise ProviderError("unreachable")


def _as_text(value: object) -> str:
    """Coerce an untrusted artifact field to display text (engine expects strings)."""
    if isinstance(value, str):
        return value
    if value is None:
        return ""
    return json.dumps(value, ensure_ascii=False)


def _dict_items(value: object) -> list[dict]:
    """Keep only dict entries of an untrusted list field (e.g. proposals, ambiguities)."""
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def _evidence_ctx(items: list[dict], token_budget: int) -> list[dict]:
    """Evidence quotes for model context; ~4 chars/token budget cap on total quotes.

    The commentary-writer must READ what it cites — bare evidence_ids let it cite
    passages it has never seen (citation checks then verify storage, not grounding).
    """
    char_budget = max(int(token_budget), 0) * 4
    out: list[dict] = []
    for it in items:
        quote = it.get("quote", "")
        if char_budget - len(quote) < 0:
            break
        char_budget -= len(quote)
        out.append({"evidence_id": it.get("evidence_id"), "quote": quote,
                    "retrieval_signal": it.get("retrieval_signal")})
    return out


def process_group(conn, run_id: str, project_id: str, cfg: dict, gateway: Gateway,
                  group_row, group_passages: list[dict], dry_run: bool = False) -> dict:
    proj_cfg = cfg.get("project", {})
    gen_cfg = cfg.get("generation", {})
    retr_cfg = cfg.get("retrieval", {})
    outputs_requested = proj_cfg.get("outputs", [])

    evidence_items = evidence.build_evidence_pack(
        conn, project_id, group_row["document_id"], group_passages,
        retr_cfg.get("mode", "same_book_cross_corpus"), retr_cfg.get("cross_corpus_k", 8))
    ev_ids = [e["evidence_id"] for e in evidence_items]
    ev_snapshot_id = f"evs_{uuid.uuid4().hex[:12]}"

    plan: dict = {"group_id": group_row["id"], "outputs": [], "proposals": []}
    if dry_run:
        plan["outputs"] = outputs_requested
        return plan

    glossary_by_lang = {
        lang: _glossary_for(conn, lang)
        for lang in {proj_cfg.get("target_language", "de"), proj_cfg.get("commentary_language", "en")}
    }

    # Shared comprehension brief (language-neutral in purpose).
    brief = _call(gateway, "analyst",
                  "You are a comprehension analyst. Analyse the passage unit against the evidence. Reply only with the JSON artifact.",
                  {"task": "analyze", "passages": group_passages, "glossary": glossary_by_lang.get("en", []),
                   "working_language": gen_cfg.get("working_language", "en"),
                   "evidence_snapshot_id": ev_snapshot_id},
                  ["passage_ids", "literal_sense", "key_terms", "ambiguities"],
                  schema={
                      "passage_ids": "array of the passage_id strings you analysed",
                      "literal_sense": "STRING: plain-language summary of the shared literal sense",
                      "key_terms": "array of objects {term, sense}",
                      "ambiguities": "array of objects {issue, affects_shared_meaning (boolean)}",
                  })
    brief["literal_sense"] = _as_text(brief.get("literal_sense"))
    brief["ambiguities"] = _dict_items(brief.get("ambiguities"))

    # Hold contested shared meaning for expert resolution (PLAN §6.5).
    blocking_ambiguity = any(a.get("affects_shared_meaning") for a in brief["ambiguities"])

    # Commentary runs FIRST so the shared reading is settled before drafting;
    # the translator then receives that commentary as context.
    commentary_text = ""

    for output_type, lang_key in (("commentary", "commentary_language"), ("translation", "target_language")):
        if output_type not in outputs_requested:
            continue
        language = proj_cfg.get(lang_key, "en")
        if output_type == "translation":
            artifact = _call(gateway, "translator",
                             "You are a translator. Produce a faithful draft for the target language, honouring glossary and constraints. Reply only with the JSON artifact.",
                             {"task": "translate", "passages": group_passages,
                              "glossary": glossary_by_lang.get(language, []),
                              "target_language": language, "evidence_snapshot_id": ev_snapshot_id,
                              "commentary": commentary_text},
                             ["segments", "text", "proposals", "constraints", "decision_requests"],
                             schema={
                                 "segments": "array of objects {passage_id, text} — one per input passage, same order",
                                 "text": "STRING: the full draft with all segments joined",
                                 "proposals": "array of objects {target_output_id, target_version, kind, rationale}",
                                 "constraints": "array of objects {rule, scope (object)}",
                                 "decision_requests": "array of objects {key, scope (object), value (object), evidence (array)}",
                             })
        else:
            artifact = _call(gateway, "commentary-writer",
                             "You are a commentary writer. Write reader-facing commentary natively in the target language, grounded in the evidence quotes provided. Reply only with the JSON artifact.",
                             {"task": "commentary", "passages": group_passages,
                              "commentary_language": language, "evidence_ids": ev_ids,
                              "evidence": _evidence_ctx(evidence_items, retr_cfg.get("evidence_token_budget", 12000)),
                              "evidence_snapshot_id": ev_snapshot_id},
                             ["sections", "claims"],
                             schema={
                                 "sections": "object mapping section title → STRING body text",
                                 "claims": "array of objects {text, evidence (array of objects {evidence_id})}",
                             })
            commentary_text = artifact.get("text", "") or "\n\n".join(
                _as_text(v) for v in (artifact.get("sections") or {}).values()
                if isinstance(v, str))

        checks = run_deterministic_checks(conn, group_passages, artifact, output_type,
                                          language, glossary_by_lang.get(language, []), evidence_items)
        artifact["text"] = _as_text(artifact.get("text"))
        plan["outputs"].append({"output_type": output_type, "checks": checks})

        prev = _current_output(conn, project_id, group_row["id"], output_type, language)
        version = (prev["version"] + 1) if prev else 1
        output_id = f"out_{uuid.uuid4().hex[:12]}"
        ts = db.now_utc()
        failed = not all(c["passed"] for c in checks)

        # Untrusted translator artifacts: persist, validate, then triage (PLAN §8.5).
        valid_proposals = []
        for p in _dict_items(artifact.get("proposals")):
            target = conn.execute("SELECT * FROM outputs WHERE id=? AND project_id=?",
                                  (p.get("target_output_id", ""), project_id)).fetchone()
            if target is None or target["version"] != p.get("target_version"):
                continue  # stale or unknown target: not silently redirected
            valid_proposals.append(p)

        with conn:
            conn.execute(
                "INSERT INTO outputs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (output_id, project_id, group_row["id"], json.dumps([p["passage_id"] for p in group_passages]),
                 output_type, language, version, artifact.get("text", ""),
                 json.dumps(artifact.get("segments", []), ensure_ascii=False), json.dumps(artifact, ensure_ascii=False),
                 "llm", run_id,
                 json.dumps({"brief": brief.get("literal_sense", "")[:200], "cause": "initial_draft"}),
                 "unreviewed", "draft", ts))
            conn.execute("INSERT INTO evidence_snapshots VALUES (?,?,?)",
                         (f"snap_{uuid.uuid4().hex[:12]}", output_id, json.dumps(evidence_items, ensure_ascii=False)))
            for c in checks:
                conn.execute("INSERT INTO output_checks VALUES (?,?,?,?,?)",
                             (f"chk_{uuid.uuid4().hex[:12]}", output_id, c["name"], 1 if c["passed"] else 0, c["details"]))
            if failed:
                conn.execute("INSERT INTO review_tasks VALUES (?,?,?,?,?,?,?,?)",
                             (f"rev_{uuid.uuid4().hex[:12]}", output_id, "qa_failure",
                              "; ".join(c["name"] for c in checks if not c["passed"]),
                              "open", ts, None, None))
            for p in valid_proposals:
                conn.execute(
                    "INSERT INTO proposals VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (f"rp_{uuid.uuid4().hex[:12]}", run_id, output_id, p["target_output_id"],
                     p.get("target_version"), p.get("target_passage_id", ""), json.dumps(p.get("target_span", {})),
                     p.get("current_target_quote", ""), language, p.get("kind", "other"),
                     p.get("severity", "major"), p.get("rationale", ""), p.get("suggested_direction", ""),
                     p.get("root_cause_key", p.get("kind", "other")), "open", ts))
            for c in _dict_items(artifact.get("constraints")):
                conn.execute("INSERT INTO forward_constraints VALUES (?,?,?,?,?,?,?)",
                             (f"fc_{uuid.uuid4().hex[:12]}", output_id, language,
                              json.dumps(c.get("scope", {})), c.get("rule", ""), "proposed", ts))
            for d in _dict_items(artifact.get("decision_requests")):
                conn.execute(
                    "INSERT INTO decisions VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (f"td_{uuid.uuid4().hex[:12]}", project_id, language, d.get("key", ""),
                     json.dumps(d.get("scope", {})), json.dumps(d.get("value", {})),
                     "proposed", None, "llm", json.dumps(d.get("evidence", [])), ts, None))

    return plan


# ---------------------------------------------------------------- revision work
def process_revision_job(conn, run_id: str, project_id: str, cfg: dict, gateway: Gateway, item) -> dict:
    """A revision job produces a new version against the checked target (PLAN §6.5 step 5)."""
    target = conn.execute("SELECT * FROM outputs WHERE id=?", (item["target_output_id"],)).fetchone()
    if target is None:
        raise BlockedError(f"revision target {item['target_output_id']} no longer exists")
    group_row = conn.execute("SELECT * FROM passage_groups WHERE id=?", (target["group_id"],)).fetchone()
    group_passages = [
        dict(r) for r in conn.execute(
            "SELECT p.id AS passage_id, p.text FROM passages p JOIN group_passages gp ON gp.passage_id=p.id "
            "WHERE gp.group_id=? ORDER BY gp.ordinal", (target["group_id"],)).fetchall()
    ]
    language = target["language"]
    glossary = _glossary_for(conn, language)
    cause = json.loads(item["cause"] or "{}")
    ctx = {"task": "translate", "passages": group_passages, "glossary": glossary,
           "target_language": language, "revision_cause": cause}
    artifact = _call(gateway, "translator",
                     "You are a translator revising one unit for an accepted cause. Reply only with the JSON artifact.",
                     ctx, ["segments", "text", "proposals", "constraints", "decision_requests"])
    checks = run_deterministic_checks(conn, group_passages, artifact, "translation", language, glossary, [])
    new_version = target["version"] + 1
    output_id = f"out_{uuid.uuid4().hex[:12]}"
    ts = db.now_utc()
    failed = not all(c["passed"] for c in checks)
    with conn:
        conn.execute(
            "INSERT INTO outputs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (output_id, project_id, target["group_id"], target["passage_ids"], "translation", language,
             new_version, artifact.get("text", ""), json.dumps(artifact.get("segments", []), ensure_ascii=False),
             json.dumps(artifact, ensure_ascii=False), "llm", run_id,
             json.dumps({"cause": cause, "revises_version": target["version"]}),
             "unreviewed", "draft", ts))
        for c in checks:
            conn.execute("INSERT INTO output_checks VALUES (?,?,?,?,?)",
                         (f"chk_{uuid.uuid4().hex[:12]}", output_id, c["name"], 1 if c["passed"] else 0, c["details"]))
        if failed:
            conn.execute("INSERT INTO review_tasks VALUES (?,?,?,?,?,?,?,?)",
                         (f"rev_{uuid.uuid4().hex[:12]}", output_id, "qa_failure",
                          "; ".join(c["name"] for c in checks if not c["passed"]), "open", ts, None, None))
        conn.execute("UPDATE work_items SET status='done' WHERE id=?", (item["id"],))
    return {"work_item": item["id"], "output_id": output_id, "version": new_version, "checks_passed": not failed}


def resume_run(conn, library_root: Path, run_id: str, *, detach: bool = False) -> dict:
    row = conn.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
    if not row:
        raise UsageError(f"run not found: {run_id}")
    if row["state"] == "complete":
        return {"run_id": run_id, "state": "complete", "message": "run already complete (idempotent no-op)"}
    return start_run(conn, library_root, row["project_id"], detach=detach, resume_run_id=run_id)


# ---------------------------------------------------------------- run loop
def start_run(conn, library_root: Path, project_id: str, *, detach: bool = False,
              until: str | None = None, max_jobs: int | None = None, dry_run: bool = False,
              resume_run_id: str | None = None) -> dict:
    from pathlib import Path as _Path
    assert _Path is Path  # noqa: F821 — Path imported at module scope below

    cfg = _load_config(conn, project_id)
    proj_cfg = cfg.get("project", {})
    budget_cfg = cfg.get("budget", {})
    outputs_requested = proj_cfg.get("outputs", ["translation"])
    doc_id = _target_document(conn, project_id)

    groups = [dict(r) for r in conn.execute(
        "SELECT * FROM passage_groups WHERE document_id=? ORDER BY ordinal", (doc_id,)).fetchall()]
    group_passages_by_group = {
        g["id"]: [dict(r) for r in conn.execute(
            "SELECT p.id AS passage_id, p.text FROM passages p JOIN group_passages gp ON gp.passage_id=p.id "
            "WHERE gp.group_id=? ORDER BY gp.ordinal", (g["id"],)).fetchall()]
        for g in groups
    }

    if dry_run:
        pending = [g for g in groups
                   if any(_current_output(conn, project_id, g["id"], t, proj_cfg.get(lk, "en")) is None
                          for t, lk in (("translation", "target_language"), ("commentary", "commentary_language"))
                          if t in outputs_requested)]
        est_calls = len(pending) * (1 + len(outputs_requested))
        return {"plan": {"groups_total": len(groups), "groups_pending": len(pending),
                         "estimated_model_calls": est_calls,
                         "note": "dry run; no provider calls were made"}}

    if budget_cfg.get("max_model_calls_per_book", 0) == 0 and \
            "max_model_calls_per_book" in budget_cfg:
        raise BudgetExhaustedError("budget.max_model_calls_per_book is 0 — no automated spend permitted",
                                  remediation="raise the budget or use --dry-run")
    max_calls = budget_cfg.get("max_model_calls_per_book", 0) or 2000

    run_id = resume_run_id or f"run_{uuid.uuid4().hex[:12]}"
    from .maf_adapter import build_gateway

    gateway = build_gateway(
        cfg["generation"].get("provider", "fixture"),
        cfg["generation"].get("generation_model", "fixture-1"),
        cfg["generation"].get("embedding_model", ""),
    ) if cfg["generation"].get("orchestrator", "maf") == "maf" else Gateway(
        provider=cfg["generation"].get("provider", "fixture"),
        model=cfg["generation"].get("generation_model", "fixture-1"),
        embedding_model=cfg["generation"].get("embedding_model", ""))

    def flush_usage():
        agg: dict = {}
        for role, model, kind, calls, tin, tout in gateway.usage_sink:
            k = (role, model, kind)
            c, it, ot = agg.get(k, (0, 0, 0))
            agg[k] = (c + calls, it + tin, ot + tout)
        with conn:
            for (role, model, kind), (calls, tin, tout) in agg.items():
                conn.execute("INSERT INTO usage_records (run_id, role, model, kind, calls, tokens_in, tokens_out, created_at) VALUES (?,?,?,?,?,?,?,?)",
                             (run_id, role, model, kind, calls, tin, tout, db.now_utc()))
        gateway.usage_sink.clear()

    with conn:
        conn.execute("INSERT INTO runs VALUES (?,?,?,?,?,?,?,?)",
                     (run_id, project_id, "running", json.dumps(outputs_requested), db.now_utc(),
                      None, None, "{}"))

    processed: list[dict] = []
    try:
        # 1. Ready revision work items share the queue with initial drafting (PLAN §6.5).
        while True:
            item = conn.execute(
                "SELECT * FROM work_items WHERE project_id=? AND status='ready' ORDER BY created_at LIMIT 1",
                (project_id,)).fetchone()
            if item is None:
                break
            if _budget_usage(conn, run_id) >= max_calls:
                raise BudgetExhaustedError("model-call budget reached during revision work")
            processed.append(process_revision_job(conn, run_id, project_id, cfg, gateway, item))
            flush_usage()
            if max_jobs and len(processed) >= max_jobs:
                break

        # 2. Initial drafting for units without a current version.
        for g in groups:
            needed = [t for t, lk in (("translation", "target_language"), ("commentary", "commentary_language"))
                      if t in outputs_requested and _current_output(conn, project_id, g["id"], t, proj_cfg.get(lk, "en")) is None]
            if not needed:
                continue
            if max_jobs and len(processed) >= max_jobs:
                break
            calls_needed = 1 + len(needed)
            if _budget_usage(conn, run_id) + calls_needed > max_calls:
                raise BudgetExhaustedError("model-call budget reached before drafting all units")
            processed.append(process_group(conn, run_id, project_id, cfg, gateway, g,
                                           group_passages_by_group[g["id"]]))
            flush_usage()

    except BudgetExhaustedError:
        flush_usage()
        with conn:
            conn.execute("UPDATE runs SET state='budget_exhausted', finished_at=? WHERE id=?",
                         (db.now_utc(), run_id))
        raise
    except KeyboardInterrupt:
        flush_usage()
        with conn:
            conn.execute("UPDATE runs SET state='paused', finished_at=? WHERE id=?",
                         (db.now_utc(), run_id))
        raise

    flush_usage()
    open_reviews = conn.execute("SELECT COUNT(*) c FROM review_tasks WHERE status='open'").fetchone()["c"]
    open_work = conn.execute("SELECT COUNT(*) c FROM work_items WHERE project_id=? AND status='ready'",
                             (project_id,)).fetchone()["c"]
    state = "complete" if open_reviews == 0 and open_work == 0 else "awaiting_review"
    with conn:
        conn.execute("UPDATE runs SET state=?, finished_at=?, stats=? WHERE id=?",
                     (state, db.now_utc(), json.dumps({"groups_processed": len(processed)}), run_id))
    return {"run_id": run_id, "state": state, "groups_processed": len(processed),
            "open_reviews": open_reviews, "open_work_items": open_work}
