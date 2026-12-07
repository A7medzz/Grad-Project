"""SQLite storage: records, full-text (FTS5/BM25) indexes, jobs and audit-friendly timestamps.

SQLite is the local development database. The schema keeps the provenance rules of the
architecture (source role, origin, unknown dates stay NULL, passages bound to versions),
so moving to PostgreSQL + pgvector later is a storage change, not a model change."""
from __future__ import annotations

import os
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = Path(os.environ.get("PLATFORM_DB", ROOT / "data" / "db" / "platform.sqlite"))
UPLOADS = Path(os.environ.get("PLATFORM_UPLOADS", ROOT / "data" / "uploads"))

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS investigations (
  id TEXT PRIMARY KEY, title TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '',
  revision INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS documents (
  id TEXT PRIMARY KEY,                -- document version id
  document_id TEXT NOT NULL,
  investigation_id TEXT REFERENCES investigations(id) ON DELETE CASCADE,  -- NULL = shared dataset index
  title TEXT NOT NULL, outlet TEXT NOT NULL,
  source_role TEXT NOT NULL CHECK (source_role IN ('claim_source','candidate_evidence','previous_check','reaction')),
  origin TEXT NOT NULL CHECK (origin IN ('user_upload','url_fetch','pasted_text','dataset')),
  language TEXT NOT NULL, canonical_url TEXT, file_name TEXT, file_key TEXT, page_count INTEGER,
  published_at TEXT, retrieved_at TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1,
  original_text TEXT NOT NULL, dataset TEXT, content_hash TEXT
);
CREATE INDEX IF NOT EXISTS documents_inv ON documents(investigation_id);
CREATE INDEX IF NOT EXISTS documents_hash ON documents(investigation_id, content_hash);
CREATE TABLE IF NOT EXISTS passages (
  rid INTEGER PRIMARY KEY, id TEXT NOT NULL UNIQUE,
  version_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  page INTEGER, paragraph INTEGER NOT NULL, char_start INTEGER NOT NULL, char_end INTEGER NOT NULL,
  text TEXT NOT NULL, text_en TEXT, language TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS passages_version ON passages(version_id);
-- Pre-normalised tokens (core.nlp.tokenize); rowid = passages.rid. Columns: text, English translation, document title.
CREATE VIRTUAL TABLE IF NOT EXISTS passages_fts USING fts5(search, search_en, title, tokenize = 'unicode61 remove_diacritics 0');
CREATE TABLE IF NOT EXISTS fact_checks (
  rid INTEGER PRIMARY KEY, id TEXT NOT NULL UNIQUE,
  claim TEXT NOT NULL, claim_en TEXT, language TEXT NOT NULL,
  publisher TEXT, published_at TEXT, claim_date TEXT, verdict_original TEXT, url TEXT, dataset TEXT NOT NULL
);
CREATE VIRTUAL TABLE IF NOT EXISTS fact_checks_fts USING fts5(search, search_en, tokenize = 'unicode61 remove_diacritics 0');
CREATE TABLE IF NOT EXISTS jobs (
  id TEXT PRIMARY KEY, investigation_id TEXT NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
  input_kind TEXT NOT NULL, label TEXT NOT NULL, input_json TEXT NOT NULL,
  state TEXT NOT NULL, progress INTEGER NOT NULL DEFAULT 0, outcome TEXT, message_key TEXT,
  document_id TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS jobs_inv ON jobs(investigation_id);
CREATE TABLE IF NOT EXISTS attached (
  investigation_id TEXT NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
  passage_id TEXT NOT NULL, created_at TEXT NOT NULL,
  PRIMARY KEY (investigation_id, passage_id)
);
-- Vectors for content added after the bulk dataset load (private uploads).
CREATE TABLE IF NOT EXISTS extra_vectors (kind TEXT NOT NULL, rid INTEGER NOT NULL, vec BLOB NOT NULL, PRIMARY KEY (kind, rid));
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);

-- F03: one summary/extraction run per request for an exact document version. Execution state and
-- domain outcome are separate; method/model/prompt revision are recorded for every run.
CREATE TABLE IF NOT EXISTS summary_runs (
  id TEXT PRIMARY KEY,
  investigation_id TEXT NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
  version_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  state TEXT NOT NULL CHECK (state IN ('queued','running','succeeded','failed','cancelled')),
  progress INTEGER NOT NULL DEFAULT 0, outcome TEXT, message_key TEXT,
  method TEXT NOT NULL, model TEXT, prompt_version TEXT NOT NULL,
  summary_json TEXT, stats_json TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS summary_runs_inv ON summary_runs(investigation_id, version_id);
-- A claim is either proposed by a run (tied to an exact source span) or entered directly. Its text, slots
-- and status live in append-only revisions; claims.revision is the optimistic-lock counter.
CREATE TABLE IF NOT EXISTS claims (
  id TEXT PRIMARY KEY,
  investigation_id TEXT NOT NULL REFERENCES investigations(id) ON DELETE CASCADE,
  origin TEXT NOT NULL CHECK (origin IN ('extracted','direct')),
  run_id TEXT REFERENCES summary_runs(id) ON DELETE SET NULL,
  version_id TEXT REFERENCES documents(id) ON DELETE CASCADE,
  passage_id TEXT, page INTEGER, span_start INTEGER, span_end INTEGER, source_quote TEXT,
  kind TEXT NOT NULL CHECK (kind IN ('factual','opinion','unverifiable')),
  grounding_json TEXT NOT NULL DEFAULT '{}',
  revision INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS claims_inv ON claims(investigation_id);
CREATE TABLE IF NOT EXISTS claim_revisions (
  claim_id TEXT NOT NULL REFERENCES claims(id) ON DELETE CASCADE,
  revision INTEGER NOT NULL,
  text TEXT NOT NULL, language TEXT NOT NULL, slots_json TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('proposed','selected','rejected')),
  author TEXT NOT NULL CHECK (author IN ('ai','user')),
  change TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL,
  PRIMARY KEY (claim_id, revision)
);
-- F04: previous-check retrieval saved against the claim content it was run for (input_hash), so a later
-- edit makes it visibly stale instead of silently re-labelled.
CREATE TABLE IF NOT EXISTS fact_check_runs (
  id TEXT PRIMARY KEY,
  claim_id TEXT NOT NULL REFERENCES claims(id) ON DELETE CASCADE,
  claim_revision INTEGER NOT NULL, input_hash TEXT NOT NULL,
  outcome TEXT NOT NULL CHECK (outcome IN ('same_claim_found','related_only','no_match')),
  results_json TEXT NOT NULL, config_json TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS fact_check_runs_claim ON fact_check_runs(claim_id, created_at);
"""

_local = threading.local()


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def connect(path: Path | None = None) -> sqlite3.Connection:
    p = Path(path or DB_PATH)
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(p, timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    return conn


def db() -> sqlite3.Connection:
    """One connection per thread (API requests and worker threads)."""
    conn = getattr(_local, "conn", None)
    if conn is None:
        conn = _local.conn = connect()
    return conn


def fts_text(tokens: list[str]) -> str:
    return " ".join(tokens)
