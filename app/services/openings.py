"""Openings: the list with its counts, and the dashboard."""
from datetime import datetime, timezone

from sqlalchemy import case, func, select

from ..core.database import candidate_out
from ..core.models import STAGES, Candidate, FairnessCheck, Opening, Run
from .candidates import BEST_FIRST
from .errors import NotFound

# one "how many candidates are in this stage" column per stage
STAGE_COUNTS = [func.count(Candidate.id).filter(Candidate.stage == st) for st in STAGES]


def find(s, oid):
    o = s.get(Opening, oid)
    if not o:
        raise NotFound("Opening not found")
    return o


def with_counts(s):
    """Every opening with its number of candidates per stage. Open ones first, then the newest."""
    status_order = case((Opening.status == "Open", 0), (Opening.status == "On hold", 1), else_=2)
    rows = s.execute(select(Opening, func.count(Candidate.id), *STAGE_COUNTS)
                     .outerjoin(Candidate, Candidate.opening_id == Opening.id)
                     .group_by(Opening.id).order_by(status_order, Opening.created_at.desc(), Opening.id))
    return [{**o.to_dict(), "candidates": total, "pipeline": dict(zip(STAGES, counts))}
            for o, total, *counts in rows]


def dashboard(s, oid):
    o = find(s, oid).to_dict()
    total, scored, avg_score, *counts = s.execute(
        select(func.count(), func.count(Candidate.final_score), func.avg(Candidate.final_score), *STAGE_COUNTS)
        .where(Candidate.opening_id == oid)).one()
    top = [candidate_out(c) for c in s.scalars(
        select(Candidate).where(Candidate.opening_id == oid, Candidate.final_score.is_not(None),
                                Candidate.stage != "Rejected").order_by(*BEST_FIRST).limit(5))]
    # FILTER counts only the rows that match
    checked, passed, to_review = s.execute(
        select(func.count(), func.count().filter(FairnessCheck.flagged == 0),
               func.count().filter(FairnessCheck.flagged == 1, FairnessCheck.reviewed_by.is_(None)))
        .select_from(FairnessCheck).join(Candidate).where(Candidate.opening_id == oid)).one()
    runs = [{**r.to_dict(), "stats": r.stats or {}} for r in s.scalars(
        select(Run).where(Run.opening_id == oid).order_by(Run.created_at.desc()).limit(10))]
    created = datetime.fromisoformat(o["created_at"])
    days_open = (datetime.now(timezone.utc) - created).days
    return {"opening": o, "total": total, "scored": scored,
            "avg_score": round(avg_score, 1) if avg_score is not None else None,
            "pipeline": dict(zip(STAGES, counts)), "top": top, "runs": runs, "days_open": days_open,
            "fairness": {"checked": checked, "passed": passed, "to_review": to_review}}
