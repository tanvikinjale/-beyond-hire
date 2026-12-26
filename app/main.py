import io
import re
import mimetypes
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote
from typing import List, Optional

from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import case, delete, func, select
from sqlalchemy.exc import DataError
from starlette.concurrency import run_in_threadpool
from starlette.routing import Route

from . import auth, config, files, mcp_server, pipeline, ranker, scoring
from .agents import actions, debrief, interview_kit, memory, outreach, ranking_runs, scheduler
from .auth import current_user, require_admin, require_hr
from .database import add_event, candidate_out, check_ready, now, session_scope
from .extract import extract_bytes, clean
from .models import STAGES, AgentAction, AgentMemory, Candidate, CalendarEvent, CandidateEvent, Comment, Email, FairnessCheck, Interview, Opening, Run, User


@asynccontextmanager
async def lifespan(app):
    """Runs once when the server starts (before yield) and once when it stops (after yield)."""
    ranking_runs.continue_unfinished()
    async with mcp_server.endpoint.running():
        yield
    ranking_runs.stop()


app = FastAPI(title="Beyond Hire", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
check_ready()
files.check_ready()
auth.bootstrap_admin()


# These work without signing in
PUBLIC_PATHS = {"/api/auth/login", "/api/auth/forgot", "/api/auth/reset"}
# All that someone with a temporary password can use until they choose their own
TEMP_PASSWORD_PATHS = PUBLIC_PATHS | {"/api/me", "/api/me/password", "/api/auth/logout"}


@app.middleware("http")
async def auth_gate(request: Request, call_next):
    """Every /api/ call needs a signed-in user, except signing in or resetting a password. The pages hold no data, so anyone can load them."""
    path = request.url.path
    is_api = path.startswith("/api/")
    if is_api:
        request.state.user = await run_in_threadpool(auth.user_from_request, request)
        if not request.state.user and path not in PUBLIC_PATHS:
            return JSONResponse({"detail": "Please sign in"}, status_code=401)
        if request.state.user and request.state.user["must_change"] and path not in TEMP_PASSWORD_PATHS:
            return JSONResponse({"detail": "Choose your own password first"}, status_code=403)
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "same-origin")
    if is_api or path == "/mcp":
        resp.headers.setdefault("Cache-Control", "no-store")
    return resp


@app.exception_handler(DataError)
async def bad_value(request: Request, exc: DataError):
    """Postgres refused a value, e.g. a number that is too big for its column."""
    return JSONResponse({"detail": "One of the values is not valid"}, status_code=400)


@app.get("/healthz")
def healthz():
    return {"ok": True}


# ---------------- auth & users ----------------
class LoginIn(BaseModel):
    email: str
    password: str


@app.post("/api/auth/login")
def login(body: LoginIn, request: Request):
    # throttle per account (can't be dodged by spoofing IP headers) and per client address
    ip = request.client.host if request.client else "?"
    keys = ["acct|" + body.email.strip().lower(), "ip|" + ip]
    for k in keys:
        auth.throttle_check(k)
    u = auth.get_user_by_email(body.email)
    if not u or not u["active"] or not auth.verify_password(body.password, u["password_hash"]):
        for k in keys:
            auth.throttle_fail(k)
        raise HTTPException(401, "Incorrect email or password")
    auth.throttle_clear(keys[0])
    token = auth.new_session(u["id"])
    resp = JSONResponse({"user": auth.public_user(u)})
    resp.set_cookie(auth.COOKIE, token, max_age=auth.SESSION_DAYS * 86400, httponly=True,
                    secure=config.COOKIE_SECURE, samesite="lax", path="/")
    return resp


class ForgotIn(BaseModel):
    email: str


@app.post("/api/auth/forgot")
def forgot_password(body: ForgotIn, request: Request, background: BackgroundTasks):
    """The answer is the same whether or not the account exists, so nobody can find out who has one."""
    if not auth.can_send_resets():
        raise HTTPException(503, "Password reset emails aren't set up yet. Ask your HR Admin to reset your password.")
    ip = request.client.host if request.client else "?"
    keys = ["reset|" + body.email.strip().lower(), "resetip|" + ip]
    for k in keys:
        auth.throttle_check(k)
    for k in keys:
        auth.throttle_fail(k)  # counts every request, so nobody's mailbox can be flooded
    background.add_task(auth.send_reset, body.email)
    return {"ok": True}


class ResetIn(BaseModel):
    token: str
    password: str


@app.post("/api/auth/reset")
def reset_password(body: ResetIn):
    auth.reset_password(body.token, body.password)
    return {"ok": True}


@app.post("/api/auth/logout")
def logout(request: Request):
    auth.end_session(request.cookies.get(auth.COOKIE))
    resp = JSONResponse({"ok": True})
    resp.delete_cookie(auth.COOKIE, path="/")
    return resp


@app.get("/api/me")
def me(u=Depends(current_user)):
    return auth.public_user(u)


class PasswordIn(BaseModel):
    current: str
    new: str


@app.post("/api/me/password")
def change_password(body: PasswordIn, request: Request, u=Depends(current_user)):
    if not auth.verify_password(body.current, u["password_hash"]):
        raise HTTPException(400, "Current password is incorrect")
    auth.check_password_rules(body.new)
    with session_scope() as s:
        user = s.get(User, u["id"])
        user.password_hash, user.must_change = auth.hash_password(body.new), 0
        auth.end_user_sessions(s, u["id"], except_token=request.cookies.get(auth.COOKIE))
    return {"ok": True}


class UserIn(BaseModel):
    name: str
    email: str
    role: str = "Interviewer"
    password: str


class UserPatch(BaseModel):
    name: Optional[str] = None
    role: Optional[str] = None
    active: Optional[bool] = None
    password: Optional[str] = None   # admin reset; user must change it at next sign-in


@app.get("/api/users")
def list_users(u=Depends(require_admin)):
    with session_scope() as s:
        users = s.scalars(select(User).order_by(User.active.desc(), User.role, User.name.collate("C"), User.id))
        return [auth.public_user(r.to_dict()) for r in users]


@app.post("/api/users")
def add_user(body: UserIn, u=Depends(require_admin)):
    return auth.public_user(auth.create_user(body.name, body.email, body.role, body.password, must_change=True))


@app.patch("/api/users/{uid}")
def update_user(uid: int, body: UserPatch, u=Depends(require_admin)):
    with session_scope() as s:
        target = s.get(User, uid)
        if not target:
            raise HTTPException(404, "User not found")
        demoting_self = uid == u["id"] and ((body.role and body.role != auth.ADMIN) or body.active is False)
        if demoting_self:
            raise HTTPException(400, "You can't remove your own admin access. Ask another HR Admin.")
        if body.role is not None:
            if body.role not in auth.ROLES:
                raise HTTPException(400, "Role must be HR Admin, HR or Interviewer")
            target.role = body.role
        if body.name is not None and body.name.strip():
            target.name = body.name.strip()
        if body.active is not None:
            target.active = 1 if body.active else 0
            if not body.active:
                auth.end_user_sessions(s, uid)
        if body.password:
            auth.check_password_rules(body.password)
            target.password_hash, target.must_change = auth.hash_password(body.password), 1
            auth.end_user_sessions(s, uid)
        s.flush()
        return auth.public_user(target.to_dict())


@app.get("/api/config")
def api_config():
    return {"gemini": config.gemini_enabled(), "model": config.GEMINI_MODEL if config.gemini_enabled() else "local",
            "weights": [config.W_LLM, config.W_EMBED, config.W_ACADEMIC], "stages": STAGES,
            "lite_model": (config.GEMINI_FALLBACK_MODELS or [config.GEMINI_MODEL])[0]}


# ---------------- openings ----------------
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


def _get_opening(s, oid):
    o = s.get(Opening, oid)
    if not o:
        raise HTTPException(404, "Opening not found")
    return o


@app.get("/api/openings/{oid}/reasons")
def list_reasons(oid: int, u=Depends(require_hr)):
    """Why HR decided against the AI, newest first. The AI sees the first "used" of them."""
    with session_scope() as s:
        _get_opening(s, oid)
        reasons = [m.to_dict() for m in memory.for_opening(s, oid)]
    return {"reasons": reasons, "used": min(memory.MAX_REASONS, len(reasons))}


@app.delete("/api/reasons/{mid}")
def delete_reason(mid: int, u=Depends(require_hr)):
    with session_scope() as s:
        if not s.execute(delete(AgentMemory).where(AgentMemory.id == mid)).rowcount:
            raise HTTPException(404, "Reason not found")
    return {"ok": True}


# one "how many candidates are in this stage" column per stage
STAGE_COUNTS = [func.count(Candidate.id).filter(Candidate.stage == st) for st in STAGES]
BEST_FIRST = (Candidate.final_score.desc().nulls_last(), Candidate.id)


@app.get("/api/openings")
def list_openings():
    status_order = case((Opening.status == "Open", 0), (Opening.status == "On hold", 1), else_=2)
    with session_scope() as s:
        rows = s.execute(select(Opening, func.count(Candidate.id), *STAGE_COUNTS)
                         .outerjoin(Candidate, Candidate.opening_id == Opening.id)
                         .group_by(Opening.id).order_by(status_order, Opening.created_at.desc(), Opening.id))
        return [{**o.to_dict(), "candidates": total, "pipeline": dict(zip(STAGES, counts))}
                for o, total, *counts in rows]


@app.post("/api/openings")
def create_opening(body: OpeningIn, u=Depends(require_hr)):
    if not body.title.strip():
        raise HTTPException(400, "Title is required")
    t = now()
    with session_scope() as s:
        o = Opening(**body.model_dump(), created_at=t, updated_at=t)
        s.add(o)
        s.flush()  # sends the INSERT now, so the new id is available
        return o.to_dict()


@app.get("/api/openings/{oid}")
def get_opening(oid: int):
    with session_scope() as s:
        return _get_opening(s, oid).to_dict()


@app.patch("/api/openings/{oid}")
def update_opening(oid: int, body: OpeningPatch, u=Depends(require_hr)):
    d = {k: v for k, v in body.model_dump().items() if v is not None}
    with session_scope() as s:
        o = _get_opening(s, oid)
        if d:
            for k, v in d.items():
                setattr(o, k, v)
            o.updated_at = now()
            s.flush()
        return o.to_dict()


@app.delete("/api/openings/{oid}")
def delete_opening(oid: int, u=Depends(require_hr)):
    with session_scope() as s:
        _get_opening(s, oid)
        # the database also deletes its runs, candidates, events and comments (ON DELETE CASCADE)
        s.execute(delete(Opening).where(Opening.id == oid))
    files.delete_opening(oid)
    return {"ok": True}


@app.post("/api/extract-text")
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


@app.post("/api/generate-jd")
def generate_jd(body: JDGenIn, u=Depends(require_hr)):
    if not body.title.strip():
        raise HTTPException(400, "Enter a job title first")
    d = body.model_dump()
    d.pop("hiring_manager", None)  # not useful in the public JD
    text, engine = scoring.generate_jd(d)
    return {"text": text, "engine": engine}


@app.get("/api/openings/{oid}/dashboard")
def dashboard(oid: int):
    with session_scope() as s:
        o = _get_opening(s, oid).to_dict()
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


# ---------------- candidates ----------------
@app.get("/api/openings/{oid}/candidates")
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


@app.patch("/api/candidates/{cid}")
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


@app.get("/api/candidates/{cid}")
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


@app.post("/api/candidates/{cid}/interview-kit")
def create_interview_kit(cid: int, u=Depends(require_hr)):
    """Write new interview questions. With Gemini this can take up to a minute."""
    try:
        kit = interview_kit.create(cid, u["name"])
    except interview_kit.AlreadyWriting:
        raise HTTPException(409, "A kit is already being written for this candidate")
    if not kit:
        raise HTTPException(404, "Candidate not found")
    return kit


@app.post("/api/candidates/{cid}/interview-times")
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


@app.post("/api/candidates/{cid}/debrief")
def create_debrief(cid: int, u=Depends(require_hr)):
    """Sum up the comments about this candidate. With Gemini this can take up to a minute."""
    try:
        if not debrief.create(cid, u["name"]):
            raise HTTPException(404, "Candidate not found")
    except debrief.NoComments:
        raise HTTPException(400, "There are no comments to sum up yet")
    return {"ok": True}


@app.post("/api/candidates/{cid}/email-draft")
def draft_email(cid: int, u=Depends(require_hr)):
    """Ask the outreach agent for the email that fits now. The draft goes to the inbox. Can take up to a minute."""
    try:
        action = outreach.draft(cid)
    except outreach.CannotDraft as e:
        raise HTTPException(400, str(e))
    if not action:
        raise HTTPException(404, "Candidate not found")
    return action


@app.delete("/api/interviews/{iid}")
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


@app.post("/api/candidates/{cid}/comments")
def add_comment(cid: int, body: CommentIn, u=Depends(current_user)):
    with session_scope() as s:
        c = _get_candidate(s, cid)
        text = body.body.strip()
        if not text:
            raise HTTPException(400, "Comment is empty")
        return _add_comment(s, cid, u, c.stage, text[:5000]).to_dict()


@app.delete("/api/comments/{mid}")
def delete_comment(mid: int, u=Depends(current_user)):
    with session_scope() as s:
        m = s.get(Comment, mid)
        if not m:
            raise HTTPException(404, "Comment not found")
        if not auth.is_hr(u) and m.user_id != u["id"]:
            raise HTTPException(403, "You can only delete your own comments")
        s.delete(m)
    return {"ok": True}


@app.delete("/api/candidates/{cid}")
def delete_candidate(cid: int, u=Depends(require_hr)):
    with session_scope() as s:
        # the database also deletes the candidate's events and comments (ON DELETE CASCADE)
        s.execute(delete(Candidate).where(Candidate.id == cid))
    return {"ok": True}


@app.get("/api/candidates/{cid}/resume")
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


# ---------------- ranking ----------------
def _safe(name):
    return re.sub(r"[^\w.\-]", "_", Path(name or "file").name)[:120]


async def _save(f: UploadFile, folder: Path, allowed, taken):
    """Keep an uploaded file. taken: the names already used in this folder."""
    ext = Path(f.filename or "").suffix.lower()
    if ext not in allowed:
        raise HTTPException(400, f"Unsupported file type: {f.filename}")
    data = await f.read()
    if len(data) > config.MAX_FILE_MB * 1024 * 1024:
        raise HTTPException(400, f"{f.filename} exceeds {config.MAX_FILE_MB} MB")
    p = folder / _safe(f.filename)
    i = 1
    while p.name.lower() in taken:
        p = folder / f"{p.stem}_{i}{p.suffix}"
        i += 1
    taken.add(p.name.lower())
    await run_in_threadpool(files.save, p, data)
    return p


@app.post("/api/openings/{oid}/rank")
async def rank(oid: int,
               sheet_files: List[UploadFile] = File(default=[]),
               resume_files: List[UploadFile] = File(default=[]),
               jd_text: str = Form(""),
               top_k: int = Form(10),
               shortlist: int = Form(30),
               w_llm: float = Form(config.W_LLM),
               w_embed: float = Form(config.W_EMBED),
               w_academic: float = Form(config.W_ACADEMIC),
               speed: str = Form("balanced"),
               u=Depends(require_hr)):
    o = get_opening(oid)
    jd = (jd_text or o["description"] or "").strip()
    if len(jd) < 50:
        raise HTTPException(400, "Job description must be at least 50 characters. Add it on the opening's Job Description tab.")
    sheet_files = [f for f in sheet_files if f.filename]
    resume_files = [f for f in resume_files if f.filename]
    if not sheet_files and not resume_files:
        raise HTTPException(400, "Upload a candidate sheet and/or resume files.")
    if min(w_llm, w_embed, w_academic) < 0 or (w_llm + w_embed + w_academic) <= 0:
        raise HTTPException(400, "Weights must be non-negative and not all zero.")
    run_dir = config.RESUME_DIR / str(oid) / uuid.uuid4().hex[:8]
    taken = set()
    sheets = [await _save(f, run_dir, config.SHEET_EXTS, taken) for f in sheet_files]
    resumes = [await _save(f, run_dir, config.RESUME_EXTS, taken) for f in resume_files]
    top_k = max(1, min(int(top_k), 50))
    shortlist = max(1, min(int(shortlist), 200))
    job = ranking_runs.start(oid, jd, o["skills"], sheets, resumes, run_dir, top_k, shortlist, (w_llm, w_embed, w_academic), speed)
    return {"job_id": job.id}


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str, u=Depends(require_hr)):
    job = ranker.JOBS.get(job_id)
    if not job:
        with session_scope() as s:
            run = s.get(Run, job_id)
        if not run:
            raise HTTPException(404, "Job not found")
        job = ranker.Job.finished_run(run)
    return job.out()


@app.get("/api/openings/{oid}/export")
def export(oid: int, run: Optional[str] = None):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    o = get_opening(oid)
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
    fname = _safe(f"{o['title']}_candidates.xlsx")
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="{fname}"'})


# ---------------- approval inbox ----------------
def _inbox(s, *where, order, limit=None):
    rows = s.execute(select(AgentAction, Candidate.name, Candidate.stage, Opening.title)
                     .outerjoin(Candidate, Candidate.id == AgentAction.candidate_id)
                     .outerjoin(Opening, Opening.id == AgentAction.opening_id)
                     .where(*where).order_by(*order).limit(limit))
    return [{**a.to_dict(), "candidate_name": name, "candidate_stage": stage, "opening_title": title}
            for a, name, stage, title in rows]


@app.get("/api/inbox")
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


@app.post("/api/inbox/{aid}/approve")
def approve_action(aid: int, body: ApproveIn, u=Depends(require_hr)):
    """Carry out the suggestion. Check "status" in the answer: "done", or "failed" with the cause in "note"."""
    return _decide(actions.approve, aid, u["name"], body.payload)


@app.post("/api/inbox/{aid}/reject")
def reject_action(aid: int, body: RejectIn, u=Depends(require_hr)):
    return _decide(actions.reject, aid, u["name"], body.reason)


# ---------------- MCP server ----------------
app.router.routes.append(Route("/mcp", mcp_server.endpoint))  # not under /api/: it has its own token instead of a sign-in


# ---------------- React app ----------------
# Keep this last: the second route answers every address the routes above didn't.
app.mount("/assets", StaticFiles(directory=config.FRONTEND_DIR / "assets", check_dir=False), name="assets")


@app.get("/{path:path}")
def react_app(path: str):
    """Every page is the same index.html; React reads the address and shows the right one."""
    if path.startswith("api/"):
        raise HTTPException(404, "Not found")
    index = config.FRONTEND_DIR / "index.html"
    if not index.is_file():
        raise HTTPException(503, "The React app isn't built yet. In the frontend folder, run: npm install, then npm run build")
    # no-cache: check for a new version on every visit, so people get updates straight after a deploy
    return FileResponse(index, headers={"Cache-Control": "no-cache"})
