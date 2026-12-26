"""Candidates: moving them through the stages, comments, interviews, and everything on their page."""
from datetime import datetime, timezone

from sqlalchemy import select

from ..agents import debrief, interview_kit, memory, outreach, scheduler
from ..core.database import add_event, candidate_out, now
from ..core.models import STAGES, CalendarEvent, Candidate, CandidateEvent, Comment, Email, Interview, Opening, User
from . import pipeline
from .accounts import is_hr
from .errors import NotAllowed, NotFound, Refused

BEST_FIRST = (Candidate.final_score.desc().nulls_last(), Candidate.id)


def find(s, cid):
    c = s.get(Candidate, cid)
    if not c:
        raise NotFound("Candidate not found")
    return c


def in_opening(s, oid, run=None, stage=None):
    """The candidates of an opening, best first."""
    stmt = select(Candidate).where(Candidate.opening_id == oid)
    if run:
        stmt = stmt.where(Candidate.run_id == run)
    if stage:
        stmt = stmt.where(Candidate.stage == stage)
    return [candidate_out(c) for c in s.scalars(stmt.order_by(*BEST_FIRST))]


# ---------------- stages ----------------
def change_stage(s, c, stage, user, note="", remember=False):
    """Move a candidate because someone chose to. Does nothing if they're already in that stage.

    note: why, also saved as a comment. remember: teach the AI this reason too, if HR decides against its view.
    """
    if stage not in STAGES:
        raise Refused("Invalid stage")
    if stage == c.stage:
        return
    note = note.strip()[:2000]
    view = memory.ai_view(s, c) if remember and note and is_hr(user) else None
    teach = view and stage in view["against"]
    if teach:
        try:
            memory.check_reason(note)
        except memory.NotAllowed as e:
            raise Refused(str(e))
    pipeline.move(s, c, stage, user["name"], note)
    if note:
        _save_comment(s, c, user, note)
    if teach:
        memory.remember(s, c, view, stage, note, user["name"])


# ---------------- comments ----------------
def _save_comment(s, c, user, text):
    m = Comment(candidate_id=c.id, author=user["name"], role=user["role"], stage=c.stage, body=text, created_at=now(), user_id=user["id"])
    s.add(m)
    s.flush()
    return m


def add_comment(s, cid, user, text):
    c, text = find(s, cid), text.strip()
    if not text:
        raise Refused("Comment is empty")
    return _save_comment(s, c, user, text[:5000])


def delete_comment(s, mid, user):
    m = s.get(Comment, mid)
    if not m:
        raise NotFound("Comment not found")
    if not is_hr(user) and m.user_id != user["id"]:
        raise NotAllowed("You can only delete your own comments")
    s.delete(m)


# ---------------- interviews ----------------
def interviews(s, cid):
    rows = s.scalars(select(Interview).where(Interview.candidate_id == cid).order_by(Interview.starts_at)).all()
    people = s.execute(select(CalendarEvent.interview_id, User.name).join(User, User.id == CalendarEvent.user_id)
                       .where(CalendarEvent.interview_id.in_([i.id for i in rows])).order_by(User.name)).all()
    return [{**i.to_dict(), "minutes": round((i.ends_at - i.starts_at).total_seconds() / 60),
             "over": i.ends_at <= datetime.now(timezone.utc), "interviewers": [name for iid, name in people if iid == i.id]}
            for i in rows]


def cancel_interview(s, iid, user):
    i = s.get(Interview, iid, with_for_update=True)
    if not i:
        raise NotFound("Interview not found")
    if i.ends_at <= datetime.now(timezone.utc):
        raise Refused("This interview is already over")
    minutes = round((i.ends_at - i.starts_at).total_seconds() / 60)
    add_event(s, i.candidate_id, "interview", None, None, user["name"],
              f"Cancelled the interview of {scheduler.when(i.starts_at, minutes)}")
    s.delete(i)  # the database also frees the time in the interviewers' calendars


# ---------------- their page ----------------
def page(s, cid):
    """Everything the candidate page shows."""
    row = find(s, cid)
    c = candidate_out(row)
    o = s.get(Opening, row.opening_id)
    c["opening"] = {"id": o.id, "title": o.title, "department": o.department, "status": o.status}
    c["events"] = [e.to_dict() for e in s.scalars(
        select(CandidateEvent).where(CandidateEvent.candidate_id == cid)
        .order_by(CandidateEvent.created_at, CandidateEvent.id))]
    c["comments"] = [m.to_dict() for m in s.scalars(
        select(Comment).where(Comment.candidate_id == cid).order_by(Comment.created_at.desc(), Comment.id.desc()))]
    kit = interview_kit.latest(s, cid)
    c["interview_kit"] = kit.to_dict() if kit else None
    c["ai_view"] = memory.ai_view(s, row)
    c["debrief"] = debrief.current(s, cid, [m["id"] for m in c["comments"]])
    c["interviews"] = interviews(s, cid)
    c["times_suggested"] = scheduler.has_pending(s, cid)
    c["emails"] = [e.to_dict() for e in s.scalars(select(Email).where(Email.candidate_id == cid).order_by(Email.id.desc()))]
    c["outreach"] = outreach.status(s, row)
    c["interview_kit_pending"] = interview_kit.is_being_written(cid)
    # neighbours within the opening for prev/next navigation
    ids = s.scalars(select(Candidate.id).where(Candidate.opening_id == row.opening_id).order_by(*BEST_FIRST)).all()
    i = ids.index(cid)
    c["prev_id"] = ids[i - 1] if i > 0 else None
    c["next_id"] = ids[i + 1] if i < len(ids) - 1 else None
    c["position"], c["of"] = i + 1, len(ids)
    return c
