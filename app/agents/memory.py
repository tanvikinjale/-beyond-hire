"""Learning from HR: when HR decides against the AI's view, their reason is kept and shown to the AI in later resume
reviews for the same opening.

These reasons influence scores, so they're kept per opening, hide who the candidate was, may not mention personal
matters, and HR can read and delete every one of them.
"""
import re

from sqlalchemy import select

from ..core.database import add_event, now
from ..core.models import STAGES, AgentMemory, Comment
from . import debrief
from .fairness import blind_copy

AGENT = "Learning agent"
MAX_REASONS = 5  # how many the AI sees, the newest first
MAX_LENGTH = 300
FLOW = [stage for stage in STAGES if stage != "Rejected"]


class NotAllowed(Exception):
    """The message tells HR why."""


# ---------------- is this decision against the AI's view? ----------------
def ai_view(s, c):
    """{"text": what the AI thought, "against": [the stages that go against it]}, or None if it had no clear view."""
    forward = FLOW if c.stage == "Rejected" else FLOW[FLOW.index(c.stage) + 1:]
    ids = s.scalars(select(Comment.id).where(Comment.candidate_id == c.id)).all()
    d = debrief.current(s, c.id, ids)
    if d and d["suggestion"] and not d["outdated"]:
        if d["suggestion"] == "advance":
            return {"text": "The debrief suggested moving forward", "against": ["Rejected"] if c.stage != "Rejected" else []}
        if d["suggestion"] == "reject":
            return {"text": "The debrief suggested not moving forward", "against": forward}
        return None  # it wanted to know more, so no decision goes against it
    if c.final_score is None or c.stage not in ("New", "Shortlisted"):
        return None  # after an interview, people know more than the resume score does
    text = f"The resume scored {round(c.final_score)} out of 100"
    if c.final_score < 50:
        return {"text": text, "against": forward}
    if c.final_score >= 70 or c.stage == "Shortlisted":
        return {"text": text, "against": ["Rejected"]}
    return None


# ---------------- keep a reason ----------------
_PERSONAL = re.compile(
    r"\b(?:marri\w+|unmarried|husband|wife|spouse|pregnan\w+|maternity|paternity|kids|has (?:a )?child\w*|family|religio\w+|hindus?|muslims?"
    r"|christians?|sikhs?|jains?|buddhists?|caste|brahmins?|dalits?|obc|too (?:old|young)|years old|his age|her age|their age|overage|gender"
    r"|males?|females?|wom[ae]n|girls?|boys?|lady|ladies|disab\w+|handicap\w*|pregnancy|accent|home ?town|village|nationality|ethnic\w*|race(?! condition)"
    r"|(?:people|candidates?|guys|someone|anyone|those) from|tier[ -]?\d"
    r"|(?:college|universit(?:y|ies)|institute|school)s?(?! (?:project|course|assignment|work|level)))\b", re.I)


def check_reason(reason):
    """Biased reasons really do lower scores, even when the prompt says to ignore them. So they never get that far."""
    found = _PERSONAL.search(reason)
    if found or "[college]" in blind_copy(reason, []):
        about = f' ("{found[0]}")' if found else " (a college)"
        raise NotAllowed(f"The AI shouldn't learn from who someone is or where they come from{about}. Give a reason about the job, or skip this.")


def remember(s, candidate, view, stage, reason, by):
    """Call check_reason() first."""
    reason = " ".join(blind_copy(reason, [candidate.name]).split())[:MAX_LENGTH]
    s.add(AgentMemory(opening_id=candidate.opening_id, candidate_id=candidate.id, ai_view=view["text"],
                      decision="HR rejected them" if stage == "Rejected" else f"HR moved them to {stage}",
                      reason=reason, created_by=by, created_at=now()))
    add_event(s, candidate.id, "agent", None, None, AGENT, f"Saved {by}'s reason for future resume reviews of this opening")


# ---------------- use them ----------------
def for_opening(s, opening_id):
    return s.scalars(select(AgentMemory).where(AgentMemory.opening_id == opening_id).order_by(AgentMemory.id.desc())).all()


def lessons(s, opening_id):
    """What the AI sees in a resume review."""
    return [{"ai": m.ai_view, "hr": m.decision, "reason": m.reason} for m in for_opening(s, opening_id)[:MAX_REASONS]]
