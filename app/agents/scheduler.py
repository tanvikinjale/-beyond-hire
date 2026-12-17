"""Scheduler agent: finds times when all of an opening's interviewers are free, and suggests three of them to HR.

It uses plain rules, not AI: whether someone is free has one right answer. It books nothing. HR picks a time in the
inbox, and actions.schedule_interview() does the booking.
"""
import logging
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select

from .. import config
from ..database import session_scope
from ..models import AgentAction, CalendarEvent, Candidate, Interview, Opening, User

log = logging.getLogger(__name__)

AGENT = "Scheduler agent"
ZONE = ZoneInfo(config.TIMEZONE)
MINUTES = 45                             # length of an interview
DAY_STARTS, DAY_ENDS = time(10), time(17)
LUNCH = time(13), time(14)
NOTICE = timedelta(hours=24)             # the candidate gets at least this much warning
DAYS_AHEAD = 14
SUGGESTIONS = 3


class CannotSuggest(Exception):
    """The message tells HR what to do about it."""


def when(start, minutes):
    """Fri 18 Dec 2026, 10:00-10:45 (IST)"""
    start = start.astimezone(ZONE)
    return f"{start:%a %d %b %Y, %H:%M}-{start + timedelta(minutes=minutes):%H:%M} ({start:%Z})"


# ---------------- who and when ----------------
def find_interviewers(s, opening):
    """Match the names typed on the opening to accounts. Returns (users, names without exactly one match)."""
    users, unknown = [], []
    for typed in filter(None, (part.strip() for part in (opening.interviewers or "").split(","))):
        found = s.scalars(select(User).where(
            User.active == 1, or_(func.lower(User.name) == typed.lower(), func.lower(User.email) == typed.lower()))).all()
        if len(found) != 1:
            unknown.append(typed)
        elif found[0] not in users:
            users.append(found[0])
    return users, unknown


def busy_times(s, user_ids, start, end):
    """[(user id, start, end)] for everything in these people's calendars that touches this period."""
    return s.execute(select(CalendarEvent.user_id, CalendarEvent.starts_at, CalendarEvent.ends_at).where(
        CalendarEvent.user_id.in_(user_ids), CalendarEvent.starts_at < end, CalendarEvent.ends_at > start)).all()


def _offered_times(s, user_ids):
    """Times already suggested for other candidates. Without this, everyone would be offered the same three."""
    waiting = s.scalars(select(AgentAction.payload).where(
        AgentAction.action_type == "schedule_interview", AgentAction.status == "pending"))
    for p in waiting:
        if user_ids & {person["id"] for person in p["interviewers"]}:
            for slot in p["slots"]:
                start = datetime.fromisoformat(slot)
                yield start, start + timedelta(minutes=p["minutes"])


def pick_slots(taken, now):
    """Up to three free times on working days. taken is a list of (start, end)."""
    length, earliest = timedelta(minutes=MINUTES), now + NOTICE
    first_day = earliest.astimezone(ZONE).date()
    days = []  # the free times of each day that has any
    for n in range(DAYS_AHEAD):
        day = first_day + timedelta(days=n)
        if day.weekday() >= 5:
            continue
        opens, closes, lunch, lunch_ends = (datetime.combine(day, t, ZONE) for t in (DAY_STARTS, DAY_ENDS, *LUNCH))
        free, start = [], opens
        while start + length <= closes:
            end = start + length
            blocked = [(lunch, lunch_ends), *taken]
            if start >= earliest and not any(start < b_end and end > b_start for b_start, b_end in blocked):
                free.append(start)
            start += timedelta(minutes=30)
        if free:
            days.append(free)

    picked = []
    for i, free in enumerate(days[:SUGGESTIONS]):  # different days, in turn a morning and an afternoon
        preferred = [t for t in free if (t.time() < LUNCH[0]) == (i % 2 == 0)]
        picked.append((preferred or free)[0])
    for t in (t for free in days for t in free):  # a full calendar can have fewer than three days with room
        if len(picked) >= SUGGESTIONS:
            break
        if all(abs(t - p) >= length for p in picked):
            picked.append(t)
    return sorted(picked)


# ---------------- suggest ----------------
def has_pending(s, candidate_id):
    return s.scalar(select(AgentAction.id).where(
        AgentAction.candidate_id == candidate_id, AgentAction.action_type == "schedule_interview",
        AgentAction.status == "pending").limit(1)) is not None


def next_interview(s, candidate_id):
    return s.scalar(select(Interview).where(Interview.candidate_id == candidate_id, Interview.ends_at > func.now())
                    .order_by(Interview.starts_at).limit(1))


def suggest(s, candidate_id):
    """Put three times in HR's inbox. Returns the action, or None if there's no such candidate."""
    from . import actions  # imported here because actions.py needs this file too

    c = s.get(Candidate, candidate_id, with_for_update=True)  # the lock stops a double click from suggesting twice
    if not c:
        return None
    if has_pending(s, c.id):
        raise CannotSuggest("Suggested times are already waiting in the inbox")
    if next_interview(s, c.id):
        raise CannotSuggest(f"{c.name} already has an interview booked")
    if c.stage in ("Hired", "Rejected"):
        raise CannotSuggest(f"{c.name} is in {c.stage}")
    people, unknown = find_interviewers(s, s.get(Opening, c.opening_id))
    if not people:
        problem = f"No single active account matches: {', '.join(unknown)}" if unknown else "This opening has no interviewers"
        raise CannotSuggest(f"{problem}. On the opening's Job Description tab, enter interviewers by the name or email "
                            "they have in Team & access.")
    now = datetime.now(timezone.utc)
    ids = {person.id for person in people}
    taken = [(start, end) for _, start, end in busy_times(s, ids, now, now + NOTICE + timedelta(days=DAYS_AHEAD + 1))]
    slots = pick_slots(taken + list(_offered_times(s, ids)), now)
    if not slots:
        raise CannotSuggest(f"{', '.join(p.name for p in people)} have no free time together in the next {DAYS_AHEAD} days")
    reason = f"{'Everyone is' if len(people) > 1 else people[0].name + ' is'} free at these times"
    if unknown:
        reason += f". Left out, because no single active account matches: {', '.join(unknown)}"
    return actions.propose(s, agent=AGENT, action_type="schedule_interview", candidate=c, reason=reason, payload={
        "slots": slots, "start": slots[0], "minutes": MINUTES,
        "interviewers": [{"id": person.id, "name": person.name} for person in people]})


def suggest_quietly(candidate_id):
    """After a move to Interview. If no times can be suggested, the move still counts and HR can use the button."""
    try:
        with session_scope() as s:
            suggest(s, candidate_id)
    except CannotSuggest as e:
        log.info("No interview times suggested for candidate %s: %s", candidate_id, e)
    except Exception:
        log.exception("Couldn't suggest interview times for candidate %s", candidate_id)
