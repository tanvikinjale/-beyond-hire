"""Candidates: the list, their page, stage changes, comments, and asking the agents for something."""
import io
import mimetypes
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel
from sqlalchemy import delete, select

from .. import auth, config, files, pipeline
from ..agents import debrief, interview_kit, memory, outreach, scheduler
from ..auth import current_user, require_hr
from ..database import add_event, candidate_out, now, session_scope
from ..models import STAGES, CalendarEvent, Candidate, CandidateEvent, Comment, Email, Interview, Opening, User
from .common import BEST_FIRST, find_opening, safe_name

router = APIRouter()


@router.get("/api/openings/{oid}/candidates")
def list_candidates(oid: int, run: Optional[str] = None, stage: Optional[str] = None):
    stmt = select(Candidate).where(Candidate.opening_id == oid)
    if run:
        stmt = stmt.where(Candidate.run_id == run)
    if stage:
        stmt = stmt.where(Candidate.stage == stage)
    with session_scope() as s:
        return [candidate_out(c) for c in s.scalars(stmt.order_by(*BEST_FIRST))]


class CandidatePatch(BaseModel):
    stage: Optional[str] = None
    notes: Optional[str] = None
    note: str = ""    # optional reason, saved as a comment on the stage change
    remember: bool = False  # HR only: also teach the AI this reason, if the move goes against its view


def _get_candidate(s, cid):
    c = s.get(Candidate, cid)
    if not c:
        raise HTTPException(404, "Candidate not found")
    return c


def _add_comment(s, cid, u, stage, text):
    m = Comment(candidate_id=cid, author=u["name"], role=u["role"], stage=stage, body=text, created_at=now(), user_id=u["id"])
    s.add(m)
    s.flush()
    return m


@router.patch("/api/candidates/{cid}")
def update_candidate(cid: int, body: CandidatePatch, u=Depends(current_user)):
    with session_scope() as s:
        c = _get_candidate(s, cid)
        if body.stage is not None and body.stage not in STAGES:
            raise HTTPException(400, "Invalid stage")
        if body.stage is not None and body.stage != c.stage:
            note = body.note.strip()[:2000]
            view = memory.ai_view(s, c) if body.remember and note and auth.is_hr(u) else None
            teach = view and body.stage in view["against"]
            if teach:
                try:
                    memory.check_reason(note)
                except memory.NotAllowed as e:
                    raise HTTPException(400, str(e))
            pipeline.move(s, c, body.stage, u["name"], note)
            if note:
                _add_comment(s, cid, u, body.stage, note)
            if teach:
                memory.remember(s, c, view, body.stage, note, u["name"])
        if body.notes is not None:
            c.notes = body.notes
        s.flush()
        return candidate_out(c)


def _interviews(s, cid):
    rows = s.scalars(select(Interview).where(Interview.candidate_id == cid).order_by(Interview.starts_at)).all()
    people = s.execute(select(CalendarEvent.interview_id, User.name).join(User, User.id == CalendarEvent.user_id)
                       .where(CalendarEvent.interview_id.in_([i.id for i in rows])).order_by(User.name)).all()
    return [{**i.to_dict(), "minutes": round((i.ends_at - i.starts_at).total_seconds() / 60),
             "over": i.ends_at <= datetime.now(timezone.utc), "interviewers": [name for iid, name in people if iid == i.id]}
            for i in rows]


@router.get("/api/candidates/{cid}")
def candidate_detail(cid: int):
    with session_scope() as s:
        row = _get_candidate(s, cid)
        c = candidate_out(row)
        o = s.get(Opening, row.opening_id)
        c["opening"] = {"id": o.id, "title": o.title, "department": o.department, "status": o.status}
        c["events"] = [e.to_dict() for e in s.scalars(
            select(CandidateEvent).where(CandidateEvent.candidate_id == cid)
            .order_by(CandidateEvent.created_at, CandidateEvent.id))]
        c["comments"] = [m.to_dict() for m in s.scalars(
            select(Comment).where(Comment.candidate_id == cid).order_by(Comment.created_at.desc(), Comment.id.desc()))]
        kit = interview_kit.latest(s, cid)
        c["interview_kit"] = kit.to_dict() if kit else None
        c["ai_view"] = memory.ai_view(s, row)
        c["debrief"] = debrief.current(s, cid, [m["id"] for m in c["comments"]])
        c["interviews"] = _interviews(s, cid)
        c["times_suggested"] = scheduler.has_pending(s, cid)
        c["emails"] = [e.to_dict() for e in s.scalars(select(Email).where(Email.candidate_id == cid).order_by(Email.id.desc()))]
        c["outreach"] = outreach.status(s, row)
        c["interview_kit_pending"] = interview_kit.is_being_written(cid)
        # neighbours within the opening for prev/next navigation
        ids = s.scalars(select(Candidate.id).where(Candidate.opening_id == row.opening_id).order_by(*BEST_FIRST)).all()
    i = ids.index(cid)
    c["prev_id"] = ids[i - 1] if i > 0 else None
    c["next_id"] = ids[i + 1] if i < len(ids) - 1 else None
    c["position"], c["of"] = i + 1, len(ids)
    return c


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
        i = s.get(Interview, iid, with_for_update=True)
        if not i:
            raise HTTPException(404, "Interview not found")
        if i.ends_at <= datetime.now(timezone.utc):
            raise HTTPException(400, "This interview is already over")
        minutes = round((i.ends_at - i.starts_at).total_seconds() / 60)
        add_event(s, i.candidate_id, "interview", None, None, u["name"],
                  f"Cancelled the interview of {scheduler.when(i.starts_at, minutes)}")
        s.delete(i)  # the database also frees the time in the interviewers' calendars
    return {"ok": True}


class CommentIn(BaseModel):
    body: str


@router.post("/api/candidates/{cid}/comments")
def add_comment(cid: int, body: CommentIn, u=Depends(current_user)):
    with session_scope() as s:
        c = _get_candidate(s, cid)
        text = body.body.strip()
        if not text:
            raise HTTPException(400, "Comment is empty")
        return _add_comment(s, cid, u, c.stage, text[:5000]).to_dict()


@router.delete("/api/comments/{mid}")
def delete_comment(mid: int, u=Depends(current_user)):
    with session_scope() as s:
        m = s.get(Comment, mid)
        if not m:
            raise HTTPException(404, "Comment not found")
        if not auth.is_hr(u) and m.user_id != u["id"]:
            raise HTTPException(403, "You can only delete your own comments")
        s.delete(m)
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
def export(oid: int, run: Optional[str] = None):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    with session_scope() as s:
        title = find_opening(s, oid).title
    cands = list_candidates(oid, run)
    wb = Workbook()
    cols = ["Rank", "Name", "Email", "Phone", "Branch", "CGPA", "Stage", "Final Score", "AI Fit", "Skills",
            "Projects/Exp", "Education", "Semantic", "Matched Skills", "Missing Skills", "Summary", "Strengths",
            "Concerns", "Resume Link", "Source File", "Scored By", "Status", "Notes"]

    def row(c):
        return [c["rank"], c["name"], c["email"], c["phone"], c["branch"], c["cgpa"], c["stage"], c["final_score"],
                c["llm_score"], c["skills_score"], c["projects_score"], c["education_score"], c["semantic_score"],
                ", ".join(c["matched_skills"]), ", ".join(c["missing_skills"]), c["summary"], c["strengths"],
                c["concerns"], c["resume_link"], c["source_file"], c["scored_by"], c["status"], c["notes"]]

    def sheet(ws, rows):
        ws.append(cols)
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="1E2A5A")
        for c in rows:
            ws.append(row(c))
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions

    ws = wb.active
    ws.title = "Ranked"
    sheet(ws, [c for c in cands if c["final_score"] is not None])
    sheet(wb.create_sheet("All Candidates"), cands)
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    fname = safe_name(f"{title}_candidates.xlsx")
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="{fname}"'})
