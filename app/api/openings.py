"""Job openings, their dashboard, and help with writing the job description."""
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy import case, delete, func, select

from .. import files, scoring
from ..agents import memory
from ..auth import require_hr
from ..database import candidate_out, now, session_scope
from ..extract import clean, extract_bytes
from ..models import STAGES, AgentMemory, Candidate, FairnessCheck, Opening, Run
from .common import BEST_FIRST, find_opening

router = APIRouter()


class OpeningIn(BaseModel):
    title: str
    department: str = ""
    location: str = ""
    employment_type: str = "Full-time"
    experience: str = ""
    positions: int = 1
    status: str = "Open"
    hiring_manager: str = ""
    interviewers: str = ""
    skills: str = ""
    description: str = ""


class OpeningPatch(BaseModel):
    title: Optional[str] = None
    department: Optional[str] = None
    location: Optional[str] = None
    employment_type: Optional[str] = None
    experience: Optional[str] = None
    positions: Optional[int] = None
    status: Optional[str] = None
    hiring_manager: Optional[str] = None
    interviewers: Optional[str] = None
    skills: Optional[str] = None
    description: Optional[str] = None


@router.get("/api/openings/{oid}/reasons")
def list_reasons(oid: int, u=Depends(require_hr)):
    """Why HR decided against the AI, newest first. The AI sees the first "used" of them."""
    with session_scope() as s:
        find_opening(s, oid)
        reasons = [m.to_dict() for m in memory.for_opening(s, oid)]
    return {"reasons": reasons, "used": min(memory.MAX_REASONS, len(reasons))}


@router.delete("/api/reasons/{mid}")
def delete_reason(mid: int, u=Depends(require_hr)):
    with session_scope() as s:
        if not s.execute(delete(AgentMemory).where(AgentMemory.id == mid)).rowcount:
            raise HTTPException(404, "Reason not found")
    return {"ok": True}


# one "how many candidates are in this stage" column per stage
STAGE_COUNTS = [func.count(Candidate.id).filter(Candidate.stage == st) for st in STAGES]


@router.get("/api/openings")
def list_openings():
    status_order = case((Opening.status == "Open", 0), (Opening.status == "On hold", 1), else_=2)
    with session_scope() as s:
        rows = s.execute(select(Opening, func.count(Candidate.id), *STAGE_COUNTS)
                         .outerjoin(Candidate, Candidate.opening_id == Opening.id)
                         .group_by(Opening.id).order_by(status_order, Opening.created_at.desc(), Opening.id))
        return [{**o.to_dict(), "candidates": total, "pipeline": dict(zip(STAGES, counts))}
                for o, total, *counts in rows]


@router.post("/api/openings")
def create_opening(body: OpeningIn, u=Depends(require_hr)):
    if not body.title.strip():
        raise HTTPException(400, "Title is required")
    t = now()
    with session_scope() as s:
        o = Opening(**body.model_dump(), created_at=t, updated_at=t)
        s.add(o)
        s.flush()  # sends the INSERT now, so the new id is available
        return o.to_dict()


@router.get("/api/openings/{oid}")
def get_opening(oid: int):
    with session_scope() as s:
        return find_opening(s, oid).to_dict()


@router.patch("/api/openings/{oid}")
def update_opening(oid: int, body: OpeningPatch, u=Depends(require_hr)):
    d = {k: v for k, v in body.model_dump().items() if v is not None}
    with session_scope() as s:
        o = find_opening(s, oid)
        if d:
            for k, v in d.items():
                setattr(o, k, v)
            o.updated_at = now()
            s.flush()
        return o.to_dict()


@router.delete("/api/openings/{oid}")
def delete_opening(oid: int, u=Depends(require_hr)):
    with session_scope() as s:
        find_opening(s, oid)
        # the database also deletes its runs, candidates, events and comments (ON DELETE CASCADE)
        s.execute(delete(Opening).where(Opening.id == oid))
    files.delete_opening(oid)
    return {"ok": True}


@router.post("/api/extract-text")
async def extract_text(file: UploadFile = File(...), u=Depends(require_hr)):
    """Turn an uploaded JD (pdf/docx/txt) into text for the Add Opening form."""
    data = await file.read()
    try:
        return {"text": clean(extract_bytes(data, file.filename or "jd.txt"))}
    except Exception as e:
        raise HTTPException(400, f"Could not read file: {e}")


class JDGenIn(BaseModel):
    title: str
    department: str = ""
    location: str = ""
    employment_type: str = ""
    experience: str = ""
    positions: int = 1
    hiring_manager: str = ""
    skills: str = ""
    description: str = ""   # optional rough notes to build on


@router.post("/api/generate-jd")
def generate_jd(body: JDGenIn, u=Depends(require_hr)):
    if not body.title.strip():
        raise HTTPException(400, "Enter a job title first")
    d = body.model_dump()
    d.pop("hiring_manager", None)  # not useful in the public JD
    text, engine = scoring.generate_jd(d)
    return {"text": text, "engine": engine}


@router.get("/api/openings/{oid}/dashboard")
def dashboard(oid: int):
    with session_scope() as s:
        o = find_opening(s, oid).to_dict()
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
