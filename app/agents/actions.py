"""Proposals from agents, and what happens when HR decides on them.

An agent calls propose(). Nothing else happens until HR calls approve() or reject() from the inbox.

To add a kind of action: write its payload model, write a function that carries it out, and add both to ACTIONS.
"""
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import List, Literal, Optional

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select

from .. import pipeline
from ..database import add_event, now, run_after_commit
from ..models import STAGES, AgentAction, CalendarEvent, Candidate, Email, FairnessCheck, Interview, User
from . import outreach, scheduler

log = logging.getLogger(__name__)


class ActionError(Exception):
    """Something HR should be told about. The message is shown as it is."""


class AlreadyDecided(ActionError):
    pass


class ChooseAgain(ActionError):
    """HR can solve this by choosing something else, so the suggestion stays in the inbox."""


# ---------------- the kinds of action ----------------
class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid")  # refuse fields we don't know, so a typo can't pass silently

    def describe_change(self, field, old):
        """How the inbox words an edit HR made before approving."""
        return f'{field} was "{old}"' if old else f"{field} was empty"


class ChangeStage(Payload):
    stage: Literal[tuple(STAGES)]
    note: str = Field("", max_length=2000)
    from_stage: Optional[Literal[tuple(STAGES)]] = None  # only makes sense while they're still in this stage


def change_stage(s, action, payload, approver):
    c = s.get(Candidate, action.candidate_id, with_for_update=True)
    if c.stage == payload.stage:
        raise ActionError(f"{c.name} is already in {payload.stage}")
    if payload.from_stage and c.stage != payload.from_stage:
        raise ActionError(f"{c.name} was moved to {c.stage} in the meantime, so they stay there")
    note = " · ".join(filter(None, [payload.note.strip(), f"Approved by {approver}"]))
    pipeline.move(s, c, payload.stage, action.agent, note)


class ReviewFairness(Payload):
    note: str = Field("", max_length=2000)


def review_fairness(s, action, payload, approver):
    """HR looked at a gap the fairness agent found. Records that, and nothing else."""
    s.get(FairnessCheck, action.candidate_id).reviewed_by = approver
    add_event(s, action.candidate_id, "agent", None, None, action.agent,
              " · ".join(filter(None, [f"{approver} reviewed the fairness gap", payload.note.strip()])))


class Person(Payload):
    id: int
    name: str


class ScheduleInterview(Payload):
    slots: List[AwareDatetime] = Field(max_length=10)  # the suggested times
    start: AwareDatetime  # the one HR picked
    minutes: int = Field(ge=15, le=240)
    interviewers: List[Person] = Field(min_length=1, max_length=10)
    note: str = Field("", max_length=2000)

    def describe_change(self, field, old):
        if field == "start":
            return None if self.start in self.slots else "HR entered a different time"
        if field == "note":
            return None  # HR's own words, they are on the timeline
        return super().describe_change(field, old)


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
    run_after_commit(s, lambda: outreach.draft_in_background(action.candidate_id, outreach.CONFIRMATION))


class SendEmail(Payload):
    kind: Literal[outreach.KINDS]
    interview_id: Optional[int] = None
    to: str = Field(max_length=320)  # empty when the resume had no address: HR adds it
    subject: str = Field(min_length=1, max_length=200, pattern=r"^[^\r\n]+$")  # a line break could add hidden recipients
    body: str = Field(min_length=1, max_length=5000)

    def describe_change(self, field, old):
        if field in ("subject", "body"):
            return "the message changed" if field == "body" else "the subject changed"
        return super().describe_change(field, old)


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


# action type -> (what its payload must look like, the function that carries it out)
ACTIONS = {
    "change_stage": (ChangeStage, change_stage),
    "review_fairness": (ReviewFairness, review_fairness),
    "schedule_interview": (ScheduleInterview, schedule_interview),
    "send_email": (SendEmail, send_email),
}


def _check(action_type, payload):
    try:
        return ACTIONS[action_type][0].model_validate(payload)
    except ValidationError as e:
        problem = e.errors()[0]
        field = ".".join(str(part) for part in problem["loc"])
        raise ActionError(f"{field}: {problem['msg']}" if field else problem["msg"])


# ---------------- propose and decide ----------------
def propose(s, *, agent, action_type, candidate, payload, reason=""):
    """Put a suggestion in HR's inbox. This is the only thing an agent may do by itself."""
    action = AgentAction(opening_id=candidate.opening_id, candidate_id=candidate.id, agent=agent, action_type=action_type,
                         payload=_check(action_type, payload).model_dump(mode="json"), reason=reason, status="pending", created_at=now())
    s.add(action)
    s.flush()
    return action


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
    payload = _check(action.action_type, action.payload if edited is None else edited)
    new = payload.model_dump(mode="json")  # mode="json": dates become text, as they are stored
    changed = [payload.describe_change(k, v) for k, v in action.payload.items() if new[k] != v]
    if any(changed):
        action.note = f"Edited before approval: {', '.join(filter(None, changed))}"
    action.payload = new
    action.decided_by, action.decided_at = approver, now()
    try:
        with s.begin_nested():  # if it fails halfway, undo its changes but still save that it failed
            ACTIONS[action.action_type][1](s, action, payload, approver)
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
