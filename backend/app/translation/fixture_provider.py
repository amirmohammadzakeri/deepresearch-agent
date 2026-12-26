"""Deterministic offline provider for plumbing tests and CI.

It consumes the JSON context blob embedded in the user prompt (see runs.py) and
emits schema-valid artifacts. With approved glossary renderings available it
substitutes renderings into the "translation" so the terminology check passes
by construction; otherwise it marks the check-failing state honestly.
"""
from __future__ import annotations

import json
import re


def respond(role: str, user: str, required_keys: list[str]) -> dict:
    try:
        ctx = json.loads(user)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", user, re.DOTALL)  # context blob embedded after instructions
        if not match:
            return {"echo": user[:200]}
        ctx = json.loads(match.group(0))

    task = ctx.get("task", "")
    if task == "analyze":
        return _brief(ctx)
    if task == "translate":
        return _translation(ctx)
    if task == "commentary":
        return _commentary(ctx)
    return {"echo": user[:200]}


def _brief(ctx: dict) -> dict:
    passages = ctx.get("passages", [])
    joined = " ".join(p["text"] for p in passages)
    key_terms = [
        {"term": t["term"], "sense": t["sense"], "glossary_entry_id": t["glossary_entry_id"], "evidence_ids": []}
        for t in ctx.get("glossary", [])
        if t["term"].lower() in joined.lower()
    ]
    return {
        "passage_ids": [p["passage_id"] for p in passages],
        "working_language": ctx.get("working_language", "en"),
        "literal_sense": joined[:400] + ("…" if len(joined) > 400 else ""),
        "argument": {"claims": [], "premises": [], "assumptions": [], "objections": [], "responses": []},
        "key_terms": key_terms,
        "cross_references": [],
        "ambiguities": [],
        "open_questions": [],
        "evidence_snapshot_id": ctx.get("evidence_snapshot_id", ""),
    }


def _translation(ctx: dict) -> dict:
    lang = ctx.get("target_language", "en")
    glossary = ctx.get("glossary", [])
    segments = []
    for p in ctx.get("passages", []):
        text = p["text"]
        for g in glossary:
            if g["language"] != lang:
                continue
            # Locked term mapping applied for the active sense (citation-form substitution).
            if g["term"] in text:
                text = text.replace(g["term"], g["rendering"])
        segments.append({"passage_id": p["passage_id"], "text": text})
    return {
        "segments": segments,
        "text": " ".join(s["text"] for s in segments),
        "proposals": [],
        "constraints": [],
        "decision_requests": [],
        "notes": "fixture translation: glossary renderings applied to source text",
    }


def _commentary(ctx: dict) -> dict:
    passages = ctx.get("passages", [])
    evidence = ctx.get("evidence_ids", [])
    first = passages[0]["text"][:200] if passages else ""
    claims = []
    if evidence:
        claims.append({"section": "meaning", "text": f"The passage opens: “{first}”.",
                       "evidence": [{"evidence_id": evidence[0], "asserted_support": "direct"}]})
    return {
        "passage_ids": [p["passage_id"] for p in passages],
        "target_language": ctx.get("commentary_language", "en"),
        "title": f"Commentary on {' '.join(p['passage_id'] for p in passages[:3])}",
        "sections": {
            "meaning": f"This unit discusses: {first}",
            "argument_structure": "",
            "cross_work_context": "",
            "alternative_readings": "",
            "translation_notes": "",
        },
        "claims": claims,
        "uncited_assertions": [],
        "evidence_snapshot_id": ctx.get("evidence_snapshot_id", ""),
    }
