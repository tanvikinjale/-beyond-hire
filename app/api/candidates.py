"""Candidates: the list, their page, stage changes, comments, and asking the agents for something."""
import mimetypes
from pathlib import Path
from typing import Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import delete, select

from ..agents import debrief, interview_kit, outreach, scheduler
from ..core import config, files
from ..core.database import candidate_out, session_scope
from ..core.models import Candidate
from ..services import candidates, export, openings
from .access import current_user, require_hr
from .common import safe_name

router = APIRouter()


@router.get("/api/openings/{oid}/candidates")
def list_candidates(oid: int, run: Optional[str] = None, stage: Optional[str] = None):
    with session_scope() as s:
        return candidates.in_opening(s, oid, run, stage)


class CandidatePatch(BaseModel):
    stage: Optional[str] = None
    notes: Optional[str] = None
    note: str = ""    # optional reason, saved as a comment on the stage change
    remember: bool = False  # HR only: also teach the AI this reason, if the move goes against its view


@router.patch("/api/candidates/{cid}")
def update_candidate(cid: int, body: CandidatePatch, u=Depends(current_user)):
    with session_scope() as s:
        c = candidates.find(s, cid)
        if body.stage is not None:
            candidates.change_stage(s, c, body.stage, u, body.note, body.remember)
        if body.notes is not None:
            c.notes = body.notes
        s.flush()
        return candidate_out(c)


@router.get("/api/candidates/{cid}")
def candidate_detail(cid: int):
    with session_scope() as s:
        return candidates.page(s, cid)


@router.post("/api/candidates/{cid}/interview-kit")
def create_interview_kit(cid: int, u=Depends(require_hr)):
    """Write new interview questions. With Gemini this can take up to a minute."""
    try:
        kit = interview_kit.create(cid, u["name"])
    except interview_kit.AlreadyWriting:
        raise HTTPException(409, "A kit is already being written for this candidate")
    if not kit:
        raise HTTPException(404, "Candidate not found")
    return kit


@router.post("/api/candidates/{cid}/interview-times")
def suggest_interview_times(cid: int, u=Depends(require_hr)):
    """Ask the scheduler agent to put three possible times in the inbox."""
    try:
        with session_scope() as s:
            action = scheduler.suggest(s, cid)
            if not action:
                raise HTTPException(404, "Candidate not found")
            return action.to_dict()
    except scheduler.CannotSuggest as e:
        raise HTTPException(400, str(e))


@router.post("/api/candidates/{cid}/debrief")
def create_debrief(cid: int, u=Depends(require_hr)):
    """Sum up the comments about this candidate. With Gemini this can take up to a minute."""
    try:
        if not debrief.create(cid, u["name"]):
            raise HTTPException(404, "Candidate not found")
    except debrief.NoComments:
        raise HTTPException(400, "There are no comments to sum up yet")
    return {"ok": True}


@router.post("/api/candidates/{cid}/email-draft")
def draft_email(cid: int, u=Depends(require_hr)):
    """Ask the outreach agent for the email that fits now. The draft goes to the inbox. Can take up to a minute."""
    try:
        action = outreach.draft(cid)
    except outreach.CannotDraft as e:
        raise HTTPException(400, str(e))
    if not action:
        raise HTTPException(404, "Candidate not found")
    return action


@router.delete("/api/interviews/{iid}")
def cancel_interview(iid: int, u=Depends(require_hr)):
    with session_scope() as s:
        candidates.cancel_interview(s, iid, u)
    return {"ok": True}


class CommentIn(BaseModel):
    body: str


@router.post("/api/candidates/{cid}/comments")
def add_comment(cid: int, body: CommentIn, u=Depends(current_user)):
    with session_scope() as s:
        return candidates.add_comment(s, cid, u, body.body).to_dict()


@router.delete("/api/comments/{mid}")
def delete_comment(mid: int, u=Depends(current_user)):
    with session_scope() as s:
        candidates.delete_comment(s, mid, u)
    return {"ok": True}


@router.delete("/api/candidates/{cid}")
def delete_candidate(cid: int, u=Depends(require_hr)):
    with session_scope() as s:
        # the database also deletes the candidate's events and comments (ON DELETE CASCADE)
        s.execute(delete(Candidate).where(Candidate.id == cid))
    return {"ok": True}


@router.get("/api/candidates/{cid}/resume")
def candidate_resume(cid: int):
    with session_scope() as s:
        path = s.scalar(select(Candidate.resume_path).where(Candidate.id == cid))
    if not path:
        raise HTTPException(404, "No resume stored")
    p = Path(path)
    if not config.RESUME_BUCKET and config.RESUME_DIR.resolve() not in p.resolve().parents:
        raise HTTPException(404, "Resume file missing")
    try:
        data = files.read(p)
    except FileNotFoundError:
        raise HTTPException(404, "Resume file missing")
    # Files from Drive can have any type. Only show the usual ones in the browser: a web page, for example, could run code.
    known = p.suffix.lower() in config.RESUME_EXTS
    return Response(data, media_type=(mimetypes.guess_type(p.name)[0] or "text/plain") if known else "application/octet-stream",
                    headers={"Content-Disposition": f"{'inline' if known else 'attachment'}; filename*=utf-8''{quote(p.name)}"})


@router.get("/api/openings/{oid}/export")
def export_candidates(oid: int, run: Optional[str] = None):
    with session_scope() as s:
        title = openings.find(s, oid).title
        found = candidates.in_opening(s, oid, run)
    fname = safe_name(f"{title}_candidates.xlsx")
    return Response(export.workbook(found), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{fname}"'})
