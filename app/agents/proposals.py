"""Suggestions from agents. propose() puts one in HR's inbox, and that is the only thing an agent may do by itself.

This file knows what a suggestion looks like, not how it's carried out. That's in actions.py, which agents don't need.
"""
from typing import List, Literal, Optional

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationError

from ..core.database import now
from ..core.models import STAGES, AgentAction

INVITE, CONFIRMATION, REJECTION = EMAIL_KINDS = ("shortlist_invite", "interview_confirmation", "rejection")


class ActionError(Exception):
    """Something HR should be told about. The message is shown as it is."""


# ---------------- what each kind of suggestion contains ----------------
class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid")  # refuse fields we don't know, so a typo can't pass silently

    def describe_change(self, field, old):
        """How the inbox words an edit HR made before approving."""
        return f'{field} was "{old}"' if old else f"{field} was empty"


class ChangeStage(Payload):
    stage: Literal[tuple(STAGES)]
    note: str = Field("", max_length=2000)
    from_stage: Optional[Literal[tuple(STAGES)]] = None  # only makes sense while they're still in this stage


class ReviewFairness(Payload):
    note: str = Field("", max_length=2000)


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


class SendEmail(Payload):
    kind: Literal[EMAIL_KINDS]
    interview_id: Optional[int] = None
    to: str = Field(max_length=320)  # empty when the resume had no address: HR adds it
    subject: str = Field(min_length=1, max_length=200, pattern=r"^[^\r\n]+$")  # a line break could add hidden recipients
    body: str = Field(min_length=1, max_length=5000)

    def describe_change(self, field, old):
        if field in ("subject", "body"):
            return "the message changed" if field == "body" else "the subject changed"
        return super().describe_change(field, old)


PAYLOADS = {"change_stage": ChangeStage, "review_fairness": ReviewFairness, "schedule_interview": ScheduleInterview, "send_email": SendEmail}


# ---------------- suggest ----------------
def check(action_type, payload):
    try:
        return PAYLOADS[action_type].model_validate(payload)
    except ValidationError as e:
        problem = e.errors()[0]
        field = ".".join(str(part) for part in problem["loc"])
        raise ActionError(f"{field}: {problem['msg']}" if field else problem["msg"])


def propose(s, *, agent, action_type, candidate, payload, reason=""):
    """Put a suggestion in HR's inbox. This is the only thing an agent may do by itself."""
    action = AgentAction(opening_id=candidate.opening_id, candidate_id=candidate.id, agent=agent, action_type=action_type,
                         payload=check(action_type, payload).model_dump(mode="json"), reason=reason, status="pending", created_at=now())
    s.add(action)
    s.flush()
    return action
