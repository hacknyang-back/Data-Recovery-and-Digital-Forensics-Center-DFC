"""SQLite store (WAL) shared by professional features and education centers."""
import json
import sqlite3
import threading
import time

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS cases(id INTEGER PRIMARY KEY, name TEXT NOT NULL, description TEXT DEFAULT '',
  kind TEXT DEFAULT 'real', created REAL, closed INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS evidence(id INTEGER PRIMARY KEY, case_id INTEGER NOT NULL REFERENCES cases(id),
  label TEXT, path TEXT NOT NULL, kind TEXT, size INTEGER, md5 TEXT, sha1 TEXT, sha256 TEXT,
  is_device INTEGER DEFAULT 0, added REAL, last_verified REAL, verify_ok INTEGER);
CREATE TABLE IF NOT EXISTS evidence_parts(id INTEGER PRIMARY KEY, evidence_id INTEGER NOT NULL REFERENCES evidence(id),
  path TEXT NOT NULL, size INTEGER, sha256 TEXT);
CREATE TABLE IF NOT EXISTS custody(id INTEGER PRIMARY KEY, evidence_id INTEGER NOT NULL, ts REAL,
  actor TEXT, action TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, case_id INTEGER, ts REAL, action TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY, case_id INTEGER, kind TEXT, params TEXT, status TEXT,
  progress REAL DEFAULT 0, message TEXT DEFAULT '', result TEXT, provenance TEXT, created REAL, updated REAL);
CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY, case_id INTEGER NOT NULL, ts REAL, kind TEXT,
  ref TEXT, body TEXT, tags TEXT DEFAULT '[]');
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, case_id INTEGER NOT NULL, ts REAL, source TEXT,
  type TEXT, description TEXT, evidence_id INTEGER, ref TEXT, tags TEXT DEFAULT '[]');
CREATE TABLE IF NOT EXISTS progress(id INTEGER PRIMARY KEY, item TEXT NOT NULL, kind TEXT, score REAL,
  max_score REAL, detail TEXT, ts REAL);
CREATE TABLE IF NOT EXISTS academy_checks(who TEXT NOT NULL, course TEXT NOT NULL, unit TEXT NOT NULL, item TEXT NOT NULL,
  attempts INTEGER NOT NULL DEFAULT 0, reveals INTEGER NOT NULL DEFAULT 0, passed REAL, variant TEXT, rev INTEGER, PRIMARY KEY(who, course, unit, item));
CREATE TABLE IF NOT EXISTS academy_done(who TEXT NOT NULL, course TEXT NOT NULL, item TEXT NOT NULL, rev INTEGER, ts REAL NOT NULL,
  seen INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(who, course, item));
CREATE TABLE IF NOT EXISTS academy_place(who TEXT NOT NULL, course TEXT NOT NULL, unit TEXT NOT NULL, data TEXT NOT NULL, ts REAL NOT NULL,
  PRIMARY KEY(who, course, unit));
CREATE INDEX IF NOT EXISTS ix_events_case ON events(case_id, ts);
CREATE INDEX IF NOT EXISTS ix_jobs_case ON jobs(case_id, id);
CREATE INDEX IF NOT EXISTS ix_jobs_results ON jobs(case_id, id) WHERE result IS NOT NULL;
CREATE INDEX IF NOT EXISTS ix_jobs_hash ON jobs(case_id, id) WHERE kind='hash_evidence';
CREATE INDEX IF NOT EXISTS ix_jobs_pending ON jobs(case_id, kind) WHERE status IN ('queued','running');
CREATE INDEX IF NOT EXISTS ix_jobs_files ON jobs(case_id, id)
  WHERE status='done' AND kind IN ('carve','recover_deleted');
CREATE INDEX IF NOT EXISTS ix_audit_case ON audit(case_id, ts DESC);
CREATE INDEX IF NOT EXISTS ix_evidence_case ON evidence(case_id);
-- Disposable projection only. Even writes from an older DFC invalidate it in the same transaction.
CREATE TABLE IF NOT EXISTS job_summary_v1(id INTEGER PRIMARY KEY, facts TEXT);
CREATE TRIGGER IF NOT EXISTS job_summary_change AFTER UPDATE OF result,kind,id ON jobs BEGIN
  DELETE FROM job_summary_v1 WHERE id IN (OLD.id, NEW.id);
END;
CREATE TRIGGER IF NOT EXISTS job_summary_remove AFTER DELETE ON jobs BEGIN
  DELETE FROM job_summary_v1 WHERE id=OLD.id;
END;
CREATE TRIGGER IF NOT EXISTS job_summary_replace AFTER INSERT ON jobs BEGIN
  DELETE FROM job_summary_v1 WHERE id=NEW.id;
END;
"""

_local = threading.local()


def conn() -> sqlite3.Connection:
    c = getattr(_local, "c", None)
    if c is None:
        config.ensure_dirs()
        c = sqlite3.connect(config.DB_PATH, timeout=30)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA foreign_keys=ON")
        c.executescript(SCHEMA)
        _local.c = c
    return c


def close_thread():
    c = getattr(_local, "c", None)
    if c is not None:
        del _local.c
        c.close()


def q(sql, args=()):
    return [dict(r) for r in conn().execute(sql, args).fetchall()]


def one(sql, args=()):
    r = conn().execute(sql, args).fetchone()
    return dict(r) if r else None


def ex(sql, args=()) -> int:
    c = conn()
    with c:  # commits, or rolls back: a write that failed (disk full) must not keep the database locked for the others
        return c.execute(sql, args).lastrowid


def audit(case_id, action, **detail):
    ex("INSERT INTO audit(case_id, ts, action, detail) VALUES(?,?,?,?)",
       (case_id, time.time(), action, json.dumps(detail, ensure_ascii=False)))
