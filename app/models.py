"""Database tables as Python classes (SQLAlchemy 2.0).

These match the SQLite tables in db.py and auth.py column for column, except that JSON stored as text
there is real JSONB here. Timestamps stay ISO-8601 text and flags stay 0/1 so API responses don't change.

After changing this file:  alembic revision --autogenerate -m "what changed"
"""
from typing import Any, Optional

from sqlalchemy import Double, ForeignKey, Index, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    type_annotation_map = {str: Text, float: Double}


def _text(default):
    """Optional text column with a default filled in by the database."""
    return mapped_column(Text, server_default=text(f"'{default}'"))


class Opening(Base):
    __tablename__ = "openings"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str]
    department: Mapped[Optional[str]] = _text("")
    location: Mapped[Optional[str]] = _text("")
    employment_type: Mapped[Optional[str]] = _text("Full-time")
    experience: Mapped[Optional[str]] = _text("")
    positions: Mapped[Optional[int]] = mapped_column(server_default=text("1"))
    status: Mapped[Optional[str]] = _text("Open")
    hiring_manager: Mapped[Optional[str]] = _text("")
    interviewers: Mapped[Optional[str]] = _text("")
    skills: Mapped[Optional[str]] = _text("")
    description: Mapped[Optional[str]] = _text("")
    created_at: Mapped[Optional[str]]
    updated_at: Mapped[Optional[str]]


class Run(Base):
    """One run of the resume ranker."""
    __tablename__ = "runs"

    id: Mapped[str] = mapped_column(primary_key=True)
    opening_id: Mapped[Optional[int]] = mapped_column(ForeignKey("openings.id", ondelete="CASCADE"))
    created_at: Mapped[Optional[str]]
    stats: Mapped[Optional[Any]] = mapped_column(JSONB)


class Candidate(Base):
    __tablename__ = "candidates"

    id: Mapped[int] = mapped_column(primary_key=True)
    opening_id: Mapped[Optional[int]] = mapped_column(ForeignKey("openings.id", ondelete="CASCADE"))
    run_id: Mapped[Optional[str]]
    rank: Mapped[Optional[int]]
    name: Mapped[Optional[str]]
    email: Mapped[Optional[str]]
    phone: Mapped[Optional[str]]
    branch: Mapped[Optional[str]]
    cgpa: Mapped[Optional[float]]
    be_percent: Mapped[Optional[float]]
    final_score: Mapped[Optional[float]]
    llm_score: Mapped[Optional[float]]
    skills_score: Mapped[Optional[float]]
    projects_score: Mapped[Optional[float]]
    education_score: Mapped[Optional[float]]
    semantic_score: Mapped[Optional[float]]
    matched_skills: Mapped[Optional[Any]] = mapped_column(JSONB)
    missing_skills: Mapped[Optional[Any]] = mapped_column(JSONB)
    strengths: Mapped[Optional[str]]
    concerns: Mapped[Optional[str]]
    summary: Mapped[Optional[str]]
    resume_path: Mapped[Optional[str]]
    resume_link: Mapped[Optional[str]]
    source_file: Mapped[Optional[str]]
    scored_by: Mapped[Optional[str]]
    status: Mapped[Optional[str]]
    stage: Mapped[Optional[str]] = _text("New")
    notes: Mapped[Optional[str]] = _text("")
    created_at: Mapped[Optional[str]]


class CandidateEvent(Base):
    """History of a candidate: kind is 'created' or 'stage'."""
    __tablename__ = "candidate_events"
    __table_args__ = (Index("ix_events_cand", "candidate_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    candidate_id: Mapped[Optional[int]] = mapped_column(ForeignKey("candidates.id", ondelete="CASCADE"))
    kind: Mapped[Optional[str]]
    from_stage: Mapped[Optional[str]]
    to_stage: Mapped[Optional[str]]
    actor: Mapped[Optional[str]] = _text("")
    note: Mapped[Optional[str]] = _text("")
    created_at: Mapped[Optional[str]]


class Comment(Base):
    __tablename__ = "comments"
    __table_args__ = (Index("ix_comments_cand", "candidate_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    candidate_id: Mapped[Optional[int]] = mapped_column(ForeignKey("candidates.id", ondelete="CASCADE"))
    author: Mapped[Optional[str]] = _text("")
    role: Mapped[Optional[str]] = _text("")
    stage: Mapped[Optional[str]] = _text("")
    body: Mapped[Optional[str]]
    created_at: Mapped[Optional[str]]
    user_id: Mapped[Optional[int]]


class CacheEntry(Base):
    """Saved AI results, so the same resume is never paid for twice."""
    __tablename__ = "cache"

    key: Mapped[str] = mapped_column(primary_key=True)
    value: Mapped[Optional[Any]] = mapped_column(JSONB)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    email: Mapped[str] = mapped_column(unique=True)
    role: Mapped[str] = _text("Interviewer")
    password_hash: Mapped[str]
    active: Mapped[int] = mapped_column(server_default=text("1"))
    must_change: Mapped[int] = mapped_column(server_default=text("0"))
    created_at: Mapped[Optional[str]]
    last_login: Mapped[Optional[str]]


class UserSession(Base):
    """A signed-in browser. Only a hash of the cookie is stored, never the cookie itself."""
    __tablename__ = "sessions"

    token_hash: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    created_at: Mapped[Optional[str]]
    expires_at: Mapped[Optional[str]]
