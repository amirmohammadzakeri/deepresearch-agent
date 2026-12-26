"""SQLite is the sole durable-state authority (PLAN §5.2, §18.4)."""
from __future__ import annotations

import sqlite3
import json
from pathlib import Path

SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS meta (
  key TEXT PRIMARY KEY, value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS documents (
  id TEXT PRIMARY KEY,
  path TEXT NOT NULL,
  sha256 TEXT UNIQUE NOT NULL,
  title TEXT NOT NULL DEFAULT '',
  author TEXT NOT NULL DEFAULT '',
  edition TEXT NOT NULL DEFAULT '',
  language TEXT NOT NULL DEFAULT '',
  role TEXT NOT NULL DEFAULT 'reference',
  chapter_count INTEGER NOT NULL DEFAULT 0,
  passage_count INTEGER NOT NULL DEFAULT 0,
  group_count INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'imported',
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS chapters (
  id TEXT PRIMARY KEY,
  document_id TEXT NOT NULL REFERENCES documents(id),
  ordinal INTEGER NOT NULL,
  title TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS passages (
  id TEXT PRIMARY KEY,
  document_id TEXT NOT NULL REFERENCES documents(id),
  chapter_id TEXT REFERENCES chapters(id),
  ordinal INTEGER NOT NULL,
  text TEXT NOT NULL,
  char_start INTEGER NOT NULL,
  char_end INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_passages_doc ON passages(document_id, ordinal);

CREATE TABLE IF NOT EXISTS passage_groups (
  id TEXT PRIMARY KEY,
  document_id TEXT NOT NULL REFERENCES documents(id),
  ordinal INTEGER NOT NULL,
  group_size INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS group_passages (
  group_id TEXT NOT NULL REFERENCES passage_groups(id),
  passage_id TEXT NOT NULL REFERENCES passages(id),
  ordinal INTEGER NOT NULL,
  PRIMARY KEY (group_id, passage_id)
);

CREATE VIRTUAL TABLE IF NOT EXISTS passages_fts USING fts5(
  passage_id UNINDEXED, text
);

CREATE TABLE IF NOT EXISTS glossary (
  id TEXT PRIMARY KEY,
  term TEXT NOT NULL,
  sense TEXT NOT NULL,
  language TEXT NOT NULL,
  rendering TEXT NOT NULL,
  alternatives TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'proposed',
  origin TEXT NOT NULL DEFAULT 'human',
  note TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL,
  UNIQUE(term, sense, language)
);

CREATE TABLE IF NOT EXISTS projects (
  id TEXT PRIMARY KEY,
  name TEXT UNIQUE NOT NULL,
  config TEXT NOT NULL,
  config_hash TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'active',
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS project_documents (
  project_id TEXT NOT NULL REFERENCES projects(id),
  document_id TEXT NOT NULL REFERENCES documents(id),
  role TEXT NOT NULL,
  PRIMARY KEY (project_id, document_id)
);

CREATE TABLE IF NOT EXISTS runs (
  id TEXT PRIMARY KEY,
  project_id TEXT NOT NULL REFERENCES projects(id),
  state TEXT NOT NULL,
  requested_outputs TEXT NOT NULL DEFAULT '[]',
  created_at TEXT NOT NULL,
  finished_at TEXT,
  error TEXT,
  stats TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS outputs (
  id TEXT PRIMARY KEY,
  project_id TEXT NOT NULL REFERENCES projects(id),
  group_id TEXT NOT NULL,
  passage_ids TEXT NOT NULL,
  output_type TEXT NOT NULL,
  language TEXT NOT NULL,
  version INTEGER NOT NULL,
  text TEXT NOT NULL,
  segments TEXT NOT NULL DEFAULT '[]',
  artifact TEXT NOT NULL DEFAULT '{}',
  origin TEXT NOT NULL DEFAULT 'llm',
  run_id TEXT,
  lineage TEXT NOT NULL DEFAULT '',
  review_state TEXT NOT NULL DEFAULT 'unreviewed',
  release_state TEXT NOT NULL DEFAULT 'draft',
  created_at TEXT NOT NULL,
  UNIQUE(project_id, group_id, output_type, language, version)
);

CREATE TABLE IF NOT EXISTS output_checks (
  id TEXT PRIMARY KEY,
  output_id TEXT NOT NULL REFERENCES outputs(id),
  name TEXT NOT NULL,
  passed INTEGER NOT NULL,
  details TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS evidence_snapshots (
  id TEXT PRIMARY KEY,
  output_id TEXT NOT NULL REFERENCES outputs(id),
  items TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS review_tasks (
  id TEXT PRIMARY KEY,
  output_id TEXT NOT NULL REFERENCES outputs(id),
  type TEXT NOT NULL,
  reason TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'open',
  created_at TEXT NOT NULL,
  resolved_at TEXT,
  resolution TEXT
);

CREATE TABLE IF NOT EXISTS review_decisions (
  id TEXT PRIMARY KEY,
  task_id TEXT NOT NULL REFERENCES review_tasks(id),
  output_id TEXT NOT NULL REFERENCES outputs(id),
  output_version INTEGER NOT NULL,
  action TEXT NOT NULL,
  reviewer TEXT NOT NULL DEFAULT 'local-reviewer',
  note TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS proposals (
  id TEXT PRIMARY KEY,
  origin_run_id TEXT,
  origin_output_id TEXT,
  target_output_id TEXT NOT NULL,
  target_version INTEGER NOT NULL,
  target_passage_id TEXT NOT NULL,
  target_span TEXT NOT NULL DEFAULT '{}',
  current_target_quote TEXT NOT NULL DEFAULT '',
  language TEXT NOT NULL,
  kind TEXT NOT NULL,
  severity TEXT NOT NULL DEFAULT 'major',
  rationale TEXT NOT NULL DEFAULT '',
  suggested_direction TEXT NOT NULL DEFAULT '',
  root_cause_key TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'open',
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS decisions (
  id TEXT PRIMARY KEY,
  project_id TEXT NOT NULL,
  language TEXT NOT NULL,
  key TEXT NOT NULL,
  scope_json TEXT NOT NULL DEFAULT '{}',
  value_json TEXT NOT NULL DEFAULT '{}',
  status TEXT NOT NULL DEFAULT 'proposed',
  supersedes TEXT,
  origin TEXT NOT NULL DEFAULT 'human',
  evidence TEXT NOT NULL DEFAULT '[]',
  created_at TEXT NOT NULL,
  resolved_at TEXT
);

CREATE TABLE IF NOT EXISTS forward_constraints (
  id TEXT PRIMARY KEY,
  origin_output_id TEXT,
  language TEXT NOT NULL,
  scope_json TEXT NOT NULL DEFAULT '{}',
  rule TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'proposed',
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS work_items (
  id TEXT PRIMARY KEY,
  project_id TEXT NOT NULL REFERENCES projects(id),
  kind TEXT NOT NULL,
  target_output_id TEXT,
  status TEXT NOT NULL DEFAULT 'ready',
  cause TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL,
  lease TEXT,
  attempts INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS usage_records (
  seq INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id TEXT,
  role TEXT NOT NULL,
  model TEXT NOT NULL,
  kind TEXT NOT NULL,
  calls INTEGER NOT NULL,
  tokens_in INTEGER NOT NULL DEFAULT 0,
  tokens_out INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_log (
  seq INTEGER PRIMARY KEY AUTOINCREMENT,
  command TEXT NOT NULL,
  payload TEXT NOT NULL DEFAULT '{}',
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS idempotency (
  key TEXT PRIMARY KEY,
  result TEXT NOT NULL,
  created_at TEXT NOT NULL
);
"""


def connect(library_root: Path) -> sqlite3.Connection:
    """Open (creating if needed) the library state database."""
    state_dir = library_root / "state"
    state_dir.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(state_dir / "state.sqlite3")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def now_utc() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def dump(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True)
