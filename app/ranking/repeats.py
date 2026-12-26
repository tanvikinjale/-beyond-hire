"""Recognising candidates who are already in the opening, so ranking them again updates them instead of adding a copy.

Two things say that it's the same person: the email address in a candidate sheet, or a resume with the same words. A name is
never enough, because two people can share one. Nor is an email address inside a resume, because anyone can write someone
else's address there and so replace that person's scores.
"""
import logging
from pathlib import Path

from sqlalchemy import delete, or_, select, update

from ..core import files
from ..core.database import add_event, now, session_scope
from ..core.models import AgentAction, Candidate, FairnessCheck
from .extract import clean, extract_bytes, fingerprint

log = logging.getLogger(__name__)

# What a ranking finds out, apart from the resume file and the contact details
RESULTS = ("run_id", "rank", "final_score", "llm_score", "skills_score", "projects_score", "education_score", "semantic_score",
           "matched_skills", "missing_skills", "strengths", "concerns", "summary", "scored_by", "status")
RESUME = ("resume_path", "resume_link", "source_file", "resume_fingerprint")
DETAILS = ("email", "phone", "branch", "cgpa", "be_percent")


def add_missing_fingerprints(opening_id):
    """Candidates from before fingerprints existed get theirs the next time someone ranks for their opening."""
    with session_scope() as s:
        rows = s.execute(select(Candidate.id, Candidate.resume_path).where(
            Candidate.opening_id == opening_id, Candidate.resume_fingerprint.is_(None), Candidate.resume_path.is_not(None))).all()
    for candidate_id, path in rows:
        try:
            data = files.read(path)
        except Exception:  # the file is gone, so they can only be recognised by email
            log.warning("Can't read the resume of candidate %s", candidate_id)
            continue
        try:
            code = fingerprint(data, clean(extract_bytes(data, Path(path).name)))
        except Exception:  # a damaged file
            code = fingerprint(data)
        with session_scope() as s:
            s.execute(update(Candidate).where(Candidate.id == candidate_id).values(resume_fingerprint=code))


def _email(value):
    return (value or "").strip().lower()


class Known:
    """The candidates an opening already has. Each can be matched once per ranking."""

    def __init__(self, s, opening_id):
        # Locked until the results are saved, so a stage someone changes at the same moment isn't lost
        self.rows = list(s.scalars(select(Candidate).where(Candidate.opening_id == opening_id).order_by(Candidate.id).with_for_update()))
        # If there are copies from earlier, prefer the one HR has already done something with, then the oldest
        self.rows.sort(key=lambda row: row.stage == "New")

    def take(self, email, code):
        """The candidate with this email address or this resume, or None."""
        email = _email(email)
        found = next((r for r in self.rows if email and _email(r.email) == email), None)
        # Two different email addresses are two people, even with the same resume
        found = found or next((r for r in self.rows if code and r.resume_fingerprint == code
                               and not (email and _email(r.email))), None)
        if found:
            self.rows.remove(found)
        return found


def update_candidate(s, row, new):
    """Give a known candidate their new results. new: an unsaved Candidate. Returns False if the old results were kept.

    Stage, name, notes, comments and history always stay.
    """
    for field in DETAILS:
        if getattr(new, field) not in (None, ""):
            setattr(row, field, getattr(new, field))
    if new.final_score is None and row.final_score is not None:
        add_event(s, row.id, "agent", None, None, "Resume Ranker",
                  f"Ranked again without getting a score ({new.status}), so the earlier results were kept")
        return False
    before = row.final_score
    for field in RESULTS + (RESUME if new.resume_fingerprint else ()):
        setattr(row, field, getattr(new, field))
    _close_outdated(s, row)
    if new.final_score is not None:
        note = f"Ranked again: #{new.rank} with score {new.final_score}" + (f" (was {before})" if before is not None else "")
    else:
        note = f"Ranked again: {new.status}"
    add_event(s, row.id, "agent", None, None, "Resume Ranker", note)
    return True


def _close_outdated(s, row):
    """The old fairness check, and what's still in the inbox because of the old score."""
    s.execute(delete(FairnessCheck).where(FairnessCheck.candidate_id == row.id))
    old = or_(AgentAction.action_type == "review_fairness", AgentAction.agent == "Resume Ranker")
    s.execute(update(AgentAction).where(AgentAction.candidate_id == row.id, AgentAction.status == "pending", old)
              .values(status="failed", note="Ranked again, so this was about an old score", decided_by="Resume Ranker", decided_at=now()))
