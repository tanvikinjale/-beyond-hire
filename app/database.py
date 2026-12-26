"""Postgres connection, plus the small database helpers shared by the rest of the app."""
from contextlib import contextmanager
from datetime import datetime, timezone
from functools import lru_cache

from sqlalchemy import create_engine, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import OperationalError, ProgrammingError
from sqlalchemy.orm import Session

from . import config
from .models import CacheEntry, CandidateEvent, PasswordReset, User, strip_nul


@lru_cache(maxsize=1)
def get_engine():
    if not config.DATABASE_URL:
        raise RuntimeError("DATABASE_URL is not set. Copy the DATABASE_URL line from .env.example into .env")
    # pool_pre_ping: hosted databases drop idle connections, so check each one before using it
    return create_engine(config.DATABASE_URL, pool_pre_ping=True)


@contextmanager
def session_scope():
    """Run a block of database work: save it all if it succeeds, undo it all if it fails."""
    with Session(get_engine(), expire_on_commit=False) as session:
        with session.begin():
            yield session
        for job in session.info.pop("after_commit", []):
            job()


def run_after_commit(s, job):
    """Call job() once everything in this block of work is safely saved. If the work fails, job() never runs."""
    s.info.setdefault("after_commit", []).append(job)


def check_ready():
    """Stop at startup with a clear message if the database is off or its tables are missing."""
    try:
        with session_scope() as s:
            s.scalar(select(User.id).limit(1))
            s.scalar(select(PasswordReset.token_hash).limit(1))  # the newest table
    except OperationalError as e:
        raise SystemExit(f"Can't connect to Postgres. Is it running? (docker compose up -d db)\n{e.orig}")
    except ProgrammingError as e:
        raise SystemExit(f"The database tables are missing or out of date. Run: alembic upgrade head\n{e.orig}")


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---------- cache ----------
def cache_get(key):
    with session_scope() as s:
        return s.scalar(select(CacheEntry.value).where(CacheEntry.key == key))


def cache_set(key, value):
    value = strip_nul(value)
    with session_scope() as s:
        s.execute(insert(CacheEntry).values(key=key, value=value)
                  .on_conflict_do_update(index_elements=[CacheEntry.key], set_={"value": value}))


# ---------- candidates ----------
def add_event(s, candidate_id, kind, from_stage, to_stage, actor="", note=""):
    s.add(CandidateEvent(candidate_id=candidate_id, kind=kind, from_stage=from_stage, to_stage=to_stage,
                         actor=actor, note=note, created_at=now()))


def candidate_out(c):
    """A candidate as the API returns it: with the fairness check, and has_resume instead of the server's file path."""
    d = c.to_dict()
    d["matched_skills"] = d["matched_skills"] or []
    d["missing_skills"] = d["missing_skills"] or []
    d["fairness"] = c.fairness.to_dict() if c.fairness else None
    d["has_resume"] = bool(d.pop("resume_path"))
    return d
