import json
import sqlite3
import threading
from datetime import datetime, timezone

from .config import DB_PATH

_lock = threading.RLock()
_conn = sqlite3.connect(DB_PATH, check_same_thread=False)
_conn.row_factory = sqlite3.Row
_conn.execute("PRAGMA foreign_keys = ON")

STAGES = ["New", "Shortlisted", "Interview", "Offer", "Hired", "Rejected"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS openings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    department TEXT DEFAULT '',
    location TEXT DEFAULT '',
    employment_type TEXT DEFAULT 'Full-time',
    experience TEXT DEFAULT '',
    positions INTEGER DEFAULT 1,
    status TEXT DEFAULT 'Open',
    hiring_manager TEXT DEFAULT '',
    interviewers TEXT DEFAULT '',
    skills TEXT DEFAULT '',
    description TEXT DEFAULT '',
    created_at TEXT,
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    opening_id INTEGER REFERENCES openings(id) ON DELETE CASCADE,
    created_at TEXT,
    stats TEXT
);
CREATE TABLE IF NOT EXISTS candidates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    opening_id INTEGER REFERENCES openings(id) ON DELETE CASCADE,
    run_id TEXT,
    rank INTEGER,
    name TEXT, email TEXT, phone TEXT, branch TEXT,
    cgpa REAL, be_percent REAL,
    final_score REAL, llm_score REAL, skills_score REAL, projects_score REAL,
    education_score REAL, semantic_score REAL,
    matched_skills TEXT, missing_skills TEXT,
    strengths TEXT, concerns TEXT, summary TEXT,
    resume_path TEXT, resume_link TEXT, source_file TEXT,
    scored_by TEXT, status TEXT,
    stage TEXT DEFAULT 'New',
    notes TEXT DEFAULT '',
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS candidate_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    candidate_id INTEGER REFERENCES candidates(id) ON DELETE CASCADE,
    kind TEXT,              -- created | stage
    from_stage TEXT,
    to_stage TEXT,
    actor TEXT DEFAULT '',
    note TEXT DEFAULT '',
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS comments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    candidate_id INTEGER REFERENCES candidates(id) ON DELETE CASCADE,
    author TEXT DEFAULT '',
    role TEXT DEFAULT '',
    stage TEXT DEFAULT '',
    body TEXT,
    created_at TEXT
);
CREATE INDEX IF NOT EXISTS ix_events_cand ON candidate_events(candidate_id);
CREATE INDEX IF NOT EXISTS ix_comments_cand ON comments(candidate_id);
CREATE TABLE IF NOT EXISTS cache (
    key TEXT PRIMARY KEY,
    value TEXT
);
"""

with _lock:
    _conn.executescript(SCHEMA)
    # Backfill history for candidates created before events existed
    _conn.execute("""INSERT INTO candidate_events(candidate_id, kind, from_stage, to_stage, actor, note, created_at)
        SELECT c.id, 'created', NULL, 'New', 'Resume Ranker', 'Added via resume ranker', c.created_at FROM candidates c
        WHERE NOT EXISTS (SELECT 1 FROM candidate_events e WHERE e.candidate_id = c.id)""")
    _conn.execute("""INSERT INTO candidate_events(candidate_id, kind, from_stage, to_stage, actor, note, created_at)
        SELECT c.id, 'stage', 'New', c.stage, '', '', c.created_at FROM candidates c
        WHERE c.stage != 'New' AND NOT EXISTS (SELECT 1 FROM candidate_events e WHERE e.candidate_id = c.id AND e.kind = 'stage')""")
    # Move legacy single-note field into comments
    _conn.execute("""INSERT INTO comments(candidate_id, author, role, stage, body, created_at)
        SELECT id, 'Earlier note', '', stage, notes, created_at FROM candidates
        WHERE COALESCE(notes, '') != '' AND NOT EXISTS (SELECT 1 FROM comments m WHERE m.candidate_id = candidates.id)""")
    _conn.commit()


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def q(sql, params=(), one=False):
    with _lock:
        cur = _conn.execute(sql, params)
        rows = cur.fetchall()
    rows = [dict(r) for r in rows]
    return (rows[0] if rows else None) if one else rows


def x(sql, params=()):
    with _lock:
        cur = _conn.execute(sql, params)
        _conn.commit()
        return cur.lastrowid


# ---------- cache helpers ----------
def cache_get(key):
    row = q("SELECT value FROM cache WHERE key=?", (key,), one=True)
    return json.loads(row["value"]) if row else None


def cache_set(key, value):
    x("INSERT OR REPLACE INTO cache(key, value) VALUES(?, ?)", (key, json.dumps(value)))


# ---------- candidates ----------
JSON_FIELDS = ("matched_skills", "missing_skills")


def add_event(candidate_id, kind, from_stage, to_stage, actor="", note="", at=None):
    x("INSERT INTO candidate_events(candidate_id, kind, from_stage, to_stage, actor, note, created_at) VALUES(?,?,?,?,?,?,?)",
      (candidate_id, kind, from_stage, to_stage, actor, note, at or now()))


def candidate_out(row):
    if not row:
        return row
    for f in JSON_FIELDS:
        try:
            row[f] = json.loads(row[f] or "[]")
        except Exception:
            row[f] = []
    row["has_resume"] = bool(row.get("resume_path"))
    row.pop("resume_path", None)
    return row
