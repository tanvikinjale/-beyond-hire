"""Database tables as Python classes (SQLAlchemy 2.0).

Timestamps are ISO-8601 text and flags are 0/1, because that is what the API has always returned. Only calendar times
are real timestamps, so that Postgres can compare them.

After changing this file:  alembic revision --autogenerate -m "what changed"
"""
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import DateTime, Double, ForeignKey, Index, Text, event, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


STAGES = ["New", "Shortlisted", "Interview", "Offer", "Hired", "Rejected"]


class Base(DeclarativeBase):
    type_annotation_map = {str: Text, float: Double, datetime: DateTime(timezone=True)}

    def to_dict(self):
        return {c.key: getattr(self, c.key) for c in self.__table__.columns}


def strip_nul(v):
    """Remove NUL characters, which messy resumes and sheets can contain and Postgres refuses to store."""
    if isinstance(v, str):
        return v.replace("\x00", "")
    if isinstance(v, list):
        return [strip_nul(i) for i in v]
    if isinstance(v, dict):
        return {strip_nul(k): strip_nul(i) for k, i in v.items()}
    return v


@event.listens_for(Base, "before_insert", propagate=True)
@event.listens_for(Base, "before_update", propagate=True)
def _clean_row(mapper, connection, row):
    for key, value in list(row.__dict__.items()):
        if key in mapper.columns and isinstance(value, (str, list, dict)):
            cleaned = strip_nul(value)
            if cleaned != value:
                setattr(row, key, cleaned)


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


class RankingJob(Base):
    """A ranking that hasn't finished yet. The row is deleted when it ends. See app/agents/ranking_runs.py."""
    __tablename__ = "ranking_jobs"

    id: Mapped[str] = mapped_column(primary_key=True)  # becomes the id of the Run
    opening_id: Mapped[int] = mapped_column(ForeignKey("openings.id", ondelete="CASCADE"))
    speed: Mapped[str]
    inputs: Mapped[Any] = mapped_column(JSONB)  # job description, file paths, settings
    progress: Mapped[Any] = mapped_column(JSONB)  # what the progress page shows
    restarts: Mapped[int] = mapped_column(server_default=text("0"))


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

    # selectin: loaded together with the candidates, in one extra query for the whole list
    fairness: Mapped[Optional["FairnessCheck"]] = relationship(lazy="selectin", viewonly=True)


class CandidateEvent(Base):
    """History of a candidate. kind: 'created', 'stage' (moved), or 'agent' (an agent did something, described in note)."""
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


class AgentAction(Base):
    """Something an agent suggested, and what HR decided. Nothing happens until HR approves it.

    status: pending -> rejected, or pending -> done / failed once approved.
    ("approved" is kept for later actions that take time to finish, such as sending an email.)
    """
    __tablename__ = "agent_actions"
    __table_args__ = (Index("ix_actions_status", "status"), Index("ix_actions_cand", "candidate_id"))

    id: Mapped[int] = mapped_column(primary_key=True)
    opening_id: Mapped[Optional[int]] = mapped_column(ForeignKey("openings.id", ondelete="CASCADE"))
    candidate_id: Mapped[Optional[int]] = mapped_column(ForeignKey("candidates.id", ondelete="CASCADE"))
    agent: Mapped[str]
    action_type: Mapped[str]
    payload: Mapped[Any] = mapped_column(JSONB)  # the details, e.g. {"stage": "Interview", "note": ""}
    status: Mapped[str] = _text("pending")
    reason: Mapped[Optional[str]] = _text("")  # why the agent suggests it
    created_at: Mapped[Optional[str]]
    decided_by: Mapped[Optional[str]]
    decided_at: Mapped[Optional[str]]
    note: Mapped[Optional[str]] = _text("")  # why HR rejected it, what HR edited, or why it failed


class InterviewKit(Base):
    """Interview questions for a candidate. The newest is the one in use; older ones are kept."""
    __tablename__ = "interview_kits"
    __table_args__ = (Index("ix_kits_cand", "candidate_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    candidate_id: Mapped[int] = mapped_column(ForeignKey("candidates.id", ondelete="CASCADE"))
    questions: Mapped[Any] = mapped_column(JSONB)  # [{"question", "good_answer", "skill"}, ...]
    engine: Mapped[str]  # the Gemini model that wrote them, or "template"
    created_by: Mapped[Optional[str]]
    created_at: Mapped[Optional[str]]


class FairnessCheck(Base):
    """The AI's score for a resume with personal details, and without (the one that counts). See app/agents/fairness.py."""
    __tablename__ = "fairness_checks"

    candidate_id: Mapped[int] = mapped_column(ForeignKey("candidates.id", ondelete="CASCADE"), primary_key=True)
    score: Mapped[float]
    blind_score: Mapped[float]
    engine: Mapped[str]  # the model that gave both scores, or "local"
    flagged: Mapped[int]  # 1 = the gap was too large
    blind_summary: Mapped[Optional[str]]
    reviewed_by: Mapped[Optional[str]]  # who in HR looked at a flagged one
    created_at: Mapped[Optional[str]]


class Interview(Base):
    """A booked interview. Who takes part is in calendar_events. Cancelling deletes it; the timeline keeps the story."""
    __tablename__ = "interviews"
    __table_args__ = (Index("ix_interviews_cand", "candidate_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    candidate_id: Mapped[int] = mapped_column(ForeignKey("candidates.id", ondelete="CASCADE"))
    starts_at: Mapped[datetime]
    ends_at: Mapped[datetime]
    booked_by: Mapped[Optional[str]]
    created_at: Mapped[Optional[str]]


class CalendarEvent(Base):
    """When someone is busy: an interview booked here, or a made-up meeting (scripts/add_practice_meetings.py)."""
    __tablename__ = "calendar_events"
    __table_args__ = (Index("ix_calendar_user", "user_id", "starts_at"), Index("ix_calendar_interview", "interview_id"))

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    interview_id: Mapped[Optional[int]] = mapped_column(ForeignKey("interviews.id", ondelete="CASCADE"))
    starts_at: Mapped[datetime]
    ends_at: Mapped[datetime]
    title: Mapped[str]


class Email(Base):
    """An email HR approved. Nothing is really sent yet: this table is the whole "send"."""
    __tablename__ = "emails"
    __table_args__ = (Index("ix_emails_cand", "candidate_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    candidate_id: Mapped[int] = mapped_column(ForeignKey("candidates.id", ondelete="CASCADE"))
    kind: Mapped[str]  # one of outreach.KINDS
    to_address: Mapped[str]
    subject: Mapped[str]
    body: Mapped[str]
    approved_by: Mapped[Optional[str]]
    created_at: Mapped[Optional[str]]


class Debrief(Base):
    """The interviewers' comments, summed up. The newest is the one in use; older ones are kept. See app/agents/debrief.py."""
    __tablename__ = "debriefs"
    __table_args__ = (Index("ix_debriefs_cand", "candidate_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    candidate_id: Mapped[int] = mapped_column(ForeignKey("candidates.id", ondelete="CASCADE"))
    points_for: Mapped[Any] = mapped_column(JSONB)  # [{"point", "comment_ids"}, ...], and the same for the next two
    points_against: Mapped[Any] = mapped_column(JSONB)
    disagreements: Mapped[Any] = mapped_column(JSONB)
    suggestion: Mapped[Optional[str]]  # advance, more_info or reject. Empty without AI.
    reason: Mapped[Optional[str]]
    comment_ids: Mapped[Any] = mapped_column(JSONB)  # every comment that was read
    engine: Mapped[str]  # the Gemini model that wrote it, or "template"
    created_by: Mapped[Optional[str]]
    created_at: Mapped[Optional[str]]


class AgentMemory(Base):
    """Why HR decided against the AI's view. The AI sees the newest ones in later reviews. See app/agents/memory.py."""
    __tablename__ = "agent_memory"
    __table_args__ = (Index("ix_memory_opening", "opening_id"), Index("ix_memory_cand", "candidate_id"))

    id: Mapped[int] = mapped_column(primary_key=True)
    opening_id: Mapped[int] = mapped_column(ForeignKey("openings.id", ondelete="CASCADE"))
    candidate_id: Mapped[int] = mapped_column(ForeignKey("candidates.id", ondelete="CASCADE"))
    ai_view: Mapped[str]  # "The resume scored 82 out of 100"
    decision: Mapped[str]  # "HR rejected them"
    reason: Mapped[str]  # without names and gender words, as the AI sees it
    created_by: Mapped[Optional[str]]
    created_at: Mapped[Optional[str]]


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


class PasswordReset(Base):
    """A "forgot password" link that hasn't been used yet. As with sessions, only a hash of its secret is stored."""
    __tablename__ = "password_resets"

    token_hash: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    expires_at: Mapped[str]
