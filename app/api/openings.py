"""Job openings, their dashboard, and help with writing the job description."""
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy import delete

from ..agents import memory
from ..ai import scoring
from ..core import files
from ..core.database import now, session_scope
from ..core.models import AgentMemory, Opening
from ..ranking.extract import clean, extract_bytes
from ..services import openings
from .access import require_hr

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
        openings.find(s, oid)
        reasons = [m.to_dict() for m in memory.for_opening(s, oid)]
    return {"reasons": reasons, "used": min(memory.MAX_REASONS, len(reasons))}


@router.delete("/api/reasons/{mid}")
def delete_reason(mid: int, u=Depends(require_hr)):
    with session_scope() as s:
        if not s.execute(delete(AgentMemory).where(AgentMemory.id == mid)).rowcount:
            raise HTTPException(404, "Reason not found")
    return {"ok": True}


@router.get("/api/openings")
def list_openings():
    with session_scope() as s:
        return openings.with_counts(s)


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
        return openings.find(s, oid).to_dict()


@router.patch("/api/openings/{oid}")
def update_opening(oid: int, body: OpeningPatch, u=Depends(require_hr)):
    d = {k: v for k, v in body.model_dump().items() if v is not None}
    with session_scope() as s:
        o = openings.find(s, oid)
        if d:
            for k, v in d.items():
                setattr(o, k, v)
            o.updated_at = now()
            s.flush()
        return o.to_dict()


@router.delete("/api/openings/{oid}")
def delete_opening(oid: int, u=Depends(require_hr)):
    with session_scope() as s:
        openings.find(s, oid)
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
        return openings.dashboard(s, oid)
