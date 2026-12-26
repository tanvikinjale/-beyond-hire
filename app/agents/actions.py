"""What happens when HR decides on a suggestion. Nothing is carried out until approve() is called from the inbox.

To add a kind of action: add what it contains to PAYLOADS in proposals.py, and the function that carries it out to ACTIONS here.
"""
import logging
import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from ..core.database import add_event, now, run_after_commit
from ..core.models import AgentAction, CalendarEvent, Candidate, Email, FairnessCheck, Interview, User
from ..services import pipeline
from . import outreach, scheduler
from .proposals import CONFIRMATION, ActionError, check

log = logging.getLogger(__name__)


class AlreadyDecided(ActionError):
    pass


class ChooseAgain(ActionError):
    """HR can solve this by choosing something else, so the suggestion stays in the inbox."""


# ---------------- carrying them out ----------------
def change_stage(s, action, payload, approver):
    c = s.get(Candidate, action.candidate_id, with_for_update=True)
    if c.stage == payload.stage:
        raise ActionError(f"{c.name} is already in {payload.stage}")
    if payload.from_stage and c.stage != payload.from_stage:
        raise ActionError(f"{c.name} was moved to {c.stage} in the meantime, so they stay there")
    note = " · ".join(filter(None, [payload.note.strip(), f"Approved by {approver}"]))
    pipeline.move(s, c, payload.stage, action.agent, note)


def review_fairness(s, action, payload, approver):
    """HR looked at a gap the fairness agent found. Records that, and nothing else."""
    s.get(FairnessCheck, action.candidate_id).reviewed_by = approver
    add_event(s, action.candidate_id, "agent", None, None, action.agent,
              " · ".join(filter(None, [f"{approver} reviewed the fairness gap", payload.note.strip()])))


def schedule_interview(s, action, payload, approver):
    c = s.get(Candidate, action.candidate_id, with_for_update=True)
    if c.stage in ("Hired", "Rejected"):
        raise ActionError(f"{c.name} is in {c.stage}")
    if scheduler.next_interview(s, c.id):
        raise ActionError(f"{c.name} already has an interview booked")
    if payload.start <= datetime.now(timezone.utc):
        raise ChooseAgain("That time has passed. Choose another one.")
    # The locks make two bookings for the same person wait for each other, so both can't take the same time.
    # They are always taken in the same order (by id), so the two can't end up waiting for each other forever.
    ids = {p.id for p in payload.interviewers}
    people = s.scalars(select(User).where(User.id.in_(ids), User.active == 1).order_by(User.id).with_for_update()).all()
    if len(people) != len(ids):
        raise ActionError("One of the interviewers no longer has an active account. Suggest new times on the candidate's page.")
    end = payload.start + timedelta(minutes=payload.minutes)
    busy = {user_id for user_id, *_ in scheduler.busy_times(s, ids, payload.start, end)}
    if busy:
        names = ", ".join(p.name for p in people if p.id in busy)
        raise ChooseAgain(f"{names} {'is' if len(busy) == 1 else 'are'} busy at that time. Choose another one.")
    interview = Interview(candidate_id=c.id, starts_at=payload.start, ends_at=end, booked_by=approver, created_at=now())
    s.add(interview)
    s.flush()
    s.add_all(CalendarEvent(user_id=p.id, interview_id=interview.id, starts_at=payload.start, ends_at=end,
                            title=f"Interview: {c.name}") for p in people)
    booked = f"Interview booked for {scheduler.when(payload.start, payload.minutes)} with {', '.join(p.name for p in people)}"
    add_event(s, c.id, "agent", None, None, action.agent,
              " · ".join(filter(None, [booked, payload.note.strip(), f"Approved by {approver}"])))
    run_after_commit(s, lambda: outreach.draft_in_background(action.candidate_id, CONFIRMATION))


EMAIL_ADDRESS = re.compile(r"[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+")


def send_email(s, action, payload, approver):
    """For now "sending" only saves the email. A real email service would be called from here."""
    c = s.get(Candidate, action.candidate_id, with_for_update=True)
    if outdated := outreach.why_outdated(s, c, payload.kind, payload.interview_id):
        raise ActionError(f"{outdated}, so this email wasn't sent")
    to = payload.to.strip()
    if not EMAIL_ADDRESS.fullmatch(to):
        raise ChooseAgain("Enter one valid email address for the candidate" if to else "There's no email address. Click Edit to add one.")
    s.add(Email(candidate_id=c.id, kind=payload.kind, to_address=to, subject=payload.subject, body=payload.body,
                approved_by=approver, created_at=now()))
    add_event(s, c.id, "agent", None, None, action.agent,
              f"Email to {to}: \"{payload.subject}\" · Approved by {approver} · Test mode, not really sent")


ACTIONS = {"change_stage": change_stage, "review_fairness": review_fairness, "schedule_interview": schedule_interview, "send_email": send_email}


# ---------------- decide ----------------
def _get_pending(s, action_id):
    # the lock makes a second click wait for the first, so an action can't run twice
    action = s.scalar(select(AgentAction).where(AgentAction.id == action_id).with_for_update())
    if not action:
        return None
    if action.status != "pending":
        raise AlreadyDecided(f"This was already decided by {action.decided_by}")
    return action


def approve(s, action_id, approver, edited=None):
    """Carry out a proposal, with HR's changes if there are any. Returns the action, or None if there's no such action."""
    action = _get_pending(s, action_id)
    if not action:
        return None
    payload = check(action.action_type, action.payload if edited is None else edited)
    new = payload.model_dump(mode="json")  # mode="json": dates become text, as they are stored
    changed = [payload.describe_change(k, v) for k, v in action.payload.items() if new[k] != v]
    if any(changed):
        action.note = f"Edited before approval: {', '.join(filter(None, changed))}"
    action.payload = new
    action.decided_by, action.decided_at = approver, now()
    try:
        with s.begin_nested():  # if it fails halfway, undo its changes but still save that it failed
            ACTIONS[action.action_type](s, action, payload, approver)
        action.status = "done"
    except ChooseAgain:
        raise  # undoes everything, including the decision
    except ActionError as e:
        action.status, action.note = "failed", str(e)
    except Exception:
        log.exception("Agent action %s failed", action_id)
        action.status, action.note = "failed", "Something went wrong on the server. Nothing was changed."
    s.flush()
    return action


def reject(s, action_id, approver, reason=""):
    """Turn a proposal down. Nothing is carried out."""
    action = _get_pending(s, action_id)
    if not action:
        return None
    action.status, action.note = "rejected", reason.strip()
    action.decided_by, action.decided_at = approver, now()
    s.flush()
    return action
