"""The approval inbox: what agents suggest, and HR's decisions."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from ..agents import actions
from ..core.database import session_scope
from ..core.models import AgentAction, Candidate, Opening
from .access import require_hr

router = APIRouter()


def _inbox(s, *where, order, limit=None):
    rows = s.execute(select(AgentAction, Candidate.name, Candidate.stage, Opening.title)
                     .outerjoin(Candidate, Candidate.id == AgentAction.candidate_id)
                     .outerjoin(Opening, Opening.id == AgentAction.opening_id)
                     .where(*where).order_by(*order).limit(limit))
    return [{**a.to_dict(), "candidate_name": name, "candidate_stage": stage, "opening_title": title}
            for a, name, stage, title in rows]


@router.get("/api/inbox")
def inbox(u=Depends(require_hr)):
    """What agents suggest: everything waiting for a decision (oldest first), and the last 20 decisions."""
    with session_scope() as s:
        return {"pending": _inbox(s, AgentAction.status == "pending", order=[AgentAction.id]),
                "recent": _inbox(s, AgentAction.status != "pending", limit=20,
                                 order=[AgentAction.decided_at.desc(), AgentAction.id.desc()])}


def _decide(decide, aid, *args):
    try:
        with session_scope() as s:
            if not decide(s, aid, *args):
                raise HTTPException(404, "Suggestion not found")
            return _inbox(s, AgentAction.id == aid, order=[AgentAction.id])[0]
    except actions.AlreadyDecided as e:
        raise HTTPException(409, str(e))
    except actions.ActionError as e:
        raise HTTPException(400, str(e))


class ApproveIn(BaseModel):
    payload: Optional[dict] = None   # HR's edited version; leave out to approve it as suggested


class RejectIn(BaseModel):
    reason: str = Field("", max_length=2000)


@router.post("/api/inbox/{aid}/approve")
def approve_action(aid: int, body: ApproveIn, u=Depends(require_hr)):
    """Carry out the suggestion. Check "status" in the answer: "done", or "failed" with the cause in "note"."""
    return _decide(actions.approve, aid, u["name"], body.payload)


@router.post("/api/inbox/{aid}/reject")
def reject_action(aid: int, body: RejectIn, u=Depends(require_hr)):
    return _decide(actions.reject, aid, u["name"], body.reason)
