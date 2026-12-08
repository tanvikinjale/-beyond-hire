import io
import json
import re
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import auth, config, db, ranker, scoring
from .auth import current_user, require_hr
from .extract import extract_bytes, clean

app = FastAPI(title="Beyond Hire", docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/static", StaticFiles(directory=config.STATIC_DIR), name="static")
auth.bootstrap_admin()

PUBLIC_PATHS = {"/login", "/api/auth/login", "/healthz", "/favicon.ico"}


def is_public(path):
    return path in PUBLIC_PATHS or path.startswith("/static/")


@app.middleware("http")
async def auth_gate(request: Request, call_next):
    path = request.url.path
    request.state.user = auth.user_from_request(request)
    if not request.state.user and not is_public(path):
        if path.startswith("/api/"):
            return JSONResponse({"detail": "Please sign in"}, status_code=401)
        nxt = path if path != "/" else ""
        return RedirectResponse("/login" + (f"?next={nxt}" if nxt else ""), status_code=302)
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "same-origin")
    if path.startswith("/api/"):
        resp.headers.setdefault("Cache-Control", "no-store")
    return resp


# ---------------- pages ----------------
def page(name):
    return FileResponse(config.STATIC_DIR / name)


@app.get("/login")
def login_page(request: Request):
    if request.state.user:
        return RedirectResponse("/", status_code=302)
    return page("login.html")


@app.get("/team")
def team_page(request: Request):
    return page("team.html")


@app.get("/")
def home():
    return page("index.html")


@app.get("/openings/{oid}")
def opening_page(oid: int):
    return page("opening.html")


@app.get("/openings/{oid}/ranker")
def ranker_page(oid: int):
    return page("ranker.html")


@app.get("/candidates/{cid}")
def candidate_page(cid: int):
    return page("candidate.html")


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
    db.x("UPDATE users SET password_hash=?, must_change=0 WHERE id=?", (auth.hash_password(body.new), u["id"]))
    auth.end_user_sessions(u["id"], except_token=request.cookies.get(auth.COOKIE))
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
def list_users(u=Depends(require_hr)):
    return [auth.public_user(r) for r in db.q("SELECT * FROM users ORDER BY active DESC, role, name")]


@app.post("/api/users")
def add_user(body: UserIn, u=Depends(require_hr)):
    return auth.public_user(auth.create_user(body.name, body.email, body.role, body.password, must_change=True))


@app.patch("/api/users/{uid}")
def update_user(uid: int, body: UserPatch, u=Depends(require_hr)):
    target = db.q("SELECT * FROM users WHERE id=?", (uid,), one=True)
    if not target:
        raise HTTPException(404, "User not found")
    demoting_self = uid == u["id"] and ((body.role and body.role != "HR") or body.active is False)
    if demoting_self:
        raise HTTPException(400, "You can't remove your own HR access. Ask another HR user.")
    if body.role is not None:
        if body.role not in auth.ROLES:
            raise HTTPException(400, "Role must be HR or Interviewer")
        db.x("UPDATE users SET role=? WHERE id=?", (body.role, uid))
    if body.name is not None and body.name.strip():
        db.x("UPDATE users SET name=? WHERE id=?", (body.name.strip(), uid))
    if body.active is not None:
        db.x("UPDATE users SET active=? WHERE id=?", (1 if body.active else 0, uid))
        if not body.active:
            auth.end_user_sessions(uid)
    if body.password:
        auth.check_password_rules(body.password)
        db.x("UPDATE users SET password_hash=?, must_change=1 WHERE id=?", (auth.hash_password(body.password), uid))
        auth.end_user_sessions(uid)
    return auth.public_user(db.q("SELECT * FROM users WHERE id=?", (uid,), one=True))


@app.get("/api/config")
def api_config():
    return {"gemini": config.gemini_enabled(), "model": config.GEMINI_MODEL if config.gemini_enabled() else "local",
            "weights": [config.W_LLM, config.W_EMBED, config.W_ACADEMIC], "stages": db.STAGES,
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


def _get_opening(oid):
    o = db.q("SELECT * FROM openings WHERE id=?", (oid,), one=True)
    if not o:
        raise HTTPException(404, "Opening not found")
    return o


STAGE_SQL = ", ".join(f"SUM(CASE WHEN stage='{s}' THEN 1 ELSE 0 END) AS \"{s}\"" for s in db.STAGES)


@app.get("/api/openings")
def list_openings():
    rows = db.q(f"""SELECT o.*, COUNT(c.id) AS candidates, {STAGE_SQL}
                    FROM openings o LEFT JOIN candidates c ON c.opening_id=o.id
                    GROUP BY o.id ORDER BY CASE o.status WHEN 'Open' THEN 0 WHEN 'On hold' THEN 1 ELSE 2 END, o.created_at DESC""")
    for r in rows:
        r["pipeline"] = {s: r.pop(s) or 0 for s in db.STAGES}
    return rows


@app.post("/api/openings")
def create_opening(body: OpeningIn, u=Depends(require_hr)):
    if not body.title.strip():
        raise HTTPException(400, "Title is required")
    d = body.model_dump()
    t = db.now()
    oid = db.x(f"INSERT INTO openings({','.join(d)}, created_at, updated_at) VALUES({','.join('?' * len(d))},?,?)",
               (*d.values(), t, t))
    return _get_opening(oid)


@app.get("/api/openings/{oid}")
def get_opening(oid: int):
    return _get_opening(oid)


@app.patch("/api/openings/{oid}")
def update_opening(oid: int, body: OpeningPatch, u=Depends(require_hr)):
    _get_opening(oid)
    d = {k: v for k, v in body.model_dump().items() if v is not None}
    if d:
        db.x(f"UPDATE openings SET {', '.join(f'{k}=?' for k in d)}, updated_at=? WHERE id=?", (*d.values(), db.now(), oid))
    return _get_opening(oid)


@app.delete("/api/openings/{oid}")
def delete_opening(oid: int, u=Depends(require_hr)):
    _get_opening(oid)
    db.x("DELETE FROM comments WHERE candidate_id IN (SELECT id FROM candidates WHERE opening_id=?)", (oid,))
    db.x("DELETE FROM candidate_events WHERE candidate_id IN (SELECT id FROM candidates WHERE opening_id=?)", (oid,))
    db.x("DELETE FROM candidates WHERE opening_id=?", (oid,))
    db.x("DELETE FROM runs WHERE opening_id=?", (oid,))
    db.x("DELETE FROM openings WHERE id=?", (oid,))
    shutil.rmtree(config.RESUME_DIR / str(oid), ignore_errors=True)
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
    o = _get_opening(oid)
    counts = db.q(f"SELECT COUNT(*) AS total, {STAGE_SQL}, AVG(final_score) AS avg_score, "
                  "SUM(CASE WHEN final_score IS NOT NULL THEN 1 ELSE 0 END) AS scored FROM candidates WHERE opening_id=?",
                  (oid,), one=True)
    pipeline = {s: counts.get(s) or 0 for s in db.STAGES}
    top = [db.candidate_out(r) for r in db.q(
        "SELECT * FROM candidates WHERE opening_id=? AND final_score IS NOT NULL AND stage!='Rejected' "
        "ORDER BY final_score DESC LIMIT 5", (oid,))]
    runs = db.q("SELECT * FROM runs WHERE opening_id=? ORDER BY created_at DESC LIMIT 10", (oid,))
    for r in runs:
        r["stats"] = json.loads(r["stats"] or "{}")
    created = datetime.fromisoformat(o["created_at"])
    days_open = (datetime.now(timezone.utc) - created).days
    return {"opening": o, "total": counts["total"] or 0, "scored": counts["scored"] or 0,
            "avg_score": round(counts["avg_score"], 1) if counts["avg_score"] is not None else None,
            "pipeline": pipeline, "top": top, "runs": runs, "days_open": days_open}


# ---------------- candidates ----------------
@app.get("/api/openings/{oid}/candidates")
def list_candidates(oid: int, run: Optional[str] = None, stage: Optional[str] = None):
    sql, params = "SELECT * FROM candidates WHERE opening_id=?", [oid]
    if run:
        sql += " AND run_id=?"
        params.append(run)
    if stage:
        sql += " AND stage=?"
        params.append(stage)
    sql += " ORDER BY final_score IS NULL, final_score DESC, id"
    return [db.candidate_out(r) for r in db.q(sql, params)]


class CandidatePatch(BaseModel):
    stage: Optional[str] = None
    notes: Optional[str] = None
    note: str = ""    # optional reason, saved as a comment on the stage change


def _get_candidate(cid):
    c = db.q("SELECT * FROM candidates WHERE id=?", (cid,), one=True)
    if not c:
        raise HTTPException(404, "Candidate not found")
    return c


@app.patch("/api/candidates/{cid}")
def update_candidate(cid: int, body: CandidatePatch, u=Depends(current_user)):
    cur = _get_candidate(cid)
    if body.stage is not None and body.stage not in db.STAGES:
        raise HTTPException(400, "Invalid stage")
    actor = u["name"]
    if body.stage is not None and body.stage != cur["stage"]:
        db.x("UPDATE candidates SET stage=? WHERE id=?", (body.stage, cid))
        db.add_event(cid, "stage", cur["stage"], body.stage, actor, body.note.strip()[:2000])
        if body.note.strip():
            db.x("INSERT INTO comments(candidate_id, author, role, stage, body, created_at, user_id) VALUES(?,?,?,?,?,?,?)",
                 (cid, actor, u["role"], body.stage, body.note.strip()[:2000], db.now(), u["id"]))
    if body.notes is not None:
        db.x("UPDATE candidates SET notes=? WHERE id=?", (body.notes, cid))
    return db.candidate_out(_get_candidate(cid))


@app.get("/api/candidates/{cid}")
def candidate_detail(cid: int):
    c = db.candidate_out(_get_candidate(cid))
    c["opening"] = db.q("SELECT id, title, department, status FROM openings WHERE id=?", (c["opening_id"],), one=True)
    c["events"] = db.q("SELECT * FROM candidate_events WHERE candidate_id=? ORDER BY created_at, id", (cid,))
    c["comments"] = db.q("SELECT * FROM comments WHERE candidate_id=? ORDER BY created_at DESC, id DESC", (cid,))
    # neighbours within the opening for prev/next navigation
    ids = [r["id"] for r in db.q("SELECT id FROM candidates WHERE opening_id=? ORDER BY final_score IS NULL, final_score DESC, id",
                                 (c["opening_id"],))]
    i = ids.index(cid)
    c["prev_id"] = ids[i - 1] if i > 0 else None
    c["next_id"] = ids[i + 1] if i < len(ids) - 1 else None
    c["position"], c["of"] = i + 1, len(ids)
    return c


class CommentIn(BaseModel):
    body: str


@app.post("/api/candidates/{cid}/comments")
def add_comment(cid: int, body: CommentIn, u=Depends(current_user)):
    c = _get_candidate(cid)
    text = body.body.strip()
    if not text:
        raise HTTPException(400, "Comment is empty")
    mid = db.x("INSERT INTO comments(candidate_id, author, role, stage, body, created_at, user_id) VALUES(?,?,?,?,?,?,?)",
               (cid, u["name"], u["role"], c["stage"], text[:5000], db.now(), u["id"]))
    return db.q("SELECT * FROM comments WHERE id=?", (mid,), one=True)


@app.delete("/api/comments/{mid}")
def delete_comment(mid: int, u=Depends(current_user)):
    m = db.q("SELECT * FROM comments WHERE id=?", (mid,), one=True)
    if not m:
        raise HTTPException(404, "Comment not found")
    if u["role"] != "HR" and m.get("user_id") != u["id"]:
        raise HTTPException(403, "You can only delete your own comments")
    db.x("DELETE FROM comments WHERE id=?", (mid,))
    return {"ok": True}


@app.delete("/api/candidates/{cid}")
def delete_candidate(cid: int, u=Depends(require_hr)):
    db.x("DELETE FROM comments WHERE candidate_id=?", (cid,))
    db.x("DELETE FROM candidate_events WHERE candidate_id=?", (cid,))
    db.x("DELETE FROM candidates WHERE id=?", (cid,))
    return {"ok": True}


@app.get("/api/candidates/{cid}/resume")
def candidate_resume(cid: int):
    c = db.q("SELECT resume_path FROM candidates WHERE id=?", (cid,), one=True)
    if not c or not c["resume_path"]:
        raise HTTPException(404, "No resume stored")
    p = Path(c["resume_path"]).resolve()
    if config.RESUME_DIR.resolve() not in p.parents or not p.exists():
        raise HTTPException(404, "Resume file missing")
    return FileResponse(p, filename=p.name, content_disposition_type="inline")


# ---------------- ranking ----------------
def _safe(name):
    return re.sub(r"[^\w.\-]", "_", Path(name or "file").name)[:120]


async def _save(f: UploadFile, folder: Path, allowed):
    ext = Path(f.filename or "").suffix.lower()
    if ext not in allowed:
        raise HTTPException(400, f"Unsupported file type: {f.filename}")
    data = await f.read()
    if len(data) > config.MAX_FILE_MB * 1024 * 1024:
        raise HTTPException(400, f"{f.filename} exceeds {config.MAX_FILE_MB} MB")
    p = folder / _safe(f.filename)
    i = 1
    while p.exists():
        p = folder / f"{p.stem}_{i}{p.suffix}"
        i += 1
    p.write_bytes(data)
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
    o = _get_opening(oid)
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
    run_dir.mkdir(parents=True, exist_ok=True)
    sheets = [await _save(f, run_dir, config.SHEET_EXTS) for f in sheet_files]
    resumes = [await _save(f, run_dir, config.RESUME_EXTS) for f in resume_files]
    top_k = max(1, min(int(top_k), 50))
    shortlist = max(1, min(int(shortlist), 200))
    job = ranker.start(oid, jd, o["skills"], sheets, resumes, run_dir, top_k, shortlist, (w_llm, w_embed, w_academic), speed)
    return {"job_id": job.id}


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str, u=Depends(require_hr)):
    job = ranker.JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    return job.out()


@app.get("/api/openings/{oid}/export")
def export(oid: int, run: Optional[str] = None):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    o = _get_opening(oid)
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
