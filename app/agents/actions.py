"""Proposals from agents, and what happens when HR decides on them.

An agent calls propose(). Nothing else happens until HR calls approve() or reject() from the inbox.

To add a kind of action: write its payload model, write a function that carries it out, and add both to ACTIONS.
"""
import logging
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select

from .. import pipeline
from ..database import add_event, now
from ..models import STAGES, AgentAction, Candidate, FairnessCheck

log = logging.getLogger(__name__)


class ActionError(Exception):
    """Something HR should be told about. The message is shown as it is."""


class AlreadyDecided(ActionError):
    pass


# ---------------- the kinds of action ----------------
class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid")  # refuse fields we don't know, so a typo can't pass silently


class ChangeStage(Payload):
    stage: Literal[tuple(STAGES)]
    note: str = Field("", max_length=2000)


def change_stage(s, action, payload, approver):
    c = s.get(Candidate, action.candidate_id, with_for_update=True)
    if c.stage == payload.stage:
        raise ActionError(f"{c.name} is already in {payload.stage}")
    note = " · ".join(filter(None, [payload.note.strip(), f"Approved by {approver}"]))
    pipeline.move(s, c, payload.stage, action.agent, note)


class ReviewFairness(Payload):
    note: str = Field("", max_length=2000)


def review_fairness(s, action, payload, approver):
    """HR looked at a gap the fairness agent found. Records that, and nothing else."""
    s.get(FairnessCheck, action.candidate_id).reviewed_by = approver
    add_event(s, action.candidate_id, "agent", None, None, action.agent,
              " · ".join(filter(None, [f"{approver} reviewed the fairness gap", payload.note.strip()])))


# action type -> (what its payload must look like, the function that carries it out)
ACTIONS = {
    "change_stage": (ChangeStage, change_stage),
    "review_fairness": (ReviewFairness, review_fairness),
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
                         payload=_check(action_type, payload).model_dump(), reason=reason, status="pending", created_at=now())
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
    new = payload.model_dump()
    changed = [f'{k} was "{v}"' if v else f"{k} was empty" for k, v in action.payload.items() if new[k] != v]
    if changed:
        action.note = f"Edited before approval: {', '.join(changed)}"
        action.payload = new
    action.decided_by, action.decided_at = approver, now()
    try:
        with s.begin_nested():  # if it fails halfway, undo its changes but still save that it failed
            ACTIONS[action.action_type][1](s, action, payload, approver)
        action.status = "done"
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
