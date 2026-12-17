"""Postgres connection: one engine (the connection pool) and a session factory.

Not used by the running app yet. Phase 0c moves the app from db.py (SQLite) to this.
"""
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from . import config


@lru_cache(maxsize=1)
def get_engine():
    if not config.DATABASE_URL:
        raise RuntimeError("DATABASE_URL is not set. Copy the DATABASE_URL line from .env.example into .env")
    # pool_pre_ping: hosted databases drop idle connections, so check each one before using it
    return create_engine(config.DATABASE_URL, pool_pre_ping=True)


@contextmanager
def session_scope():
    """Run a block of database work: save it all if it succeeds, undo it all if it fails."""
    with Session(get_engine(), expire_on_commit=False) as session, session.begin():
        yield session
