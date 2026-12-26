"""Starting a resume ranking, and following its progress."""
import uuid
from pathlib import Path
from typing import List

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from starlette.concurrency import run_in_threadpool

from .. import config, files, ranker
from ..agents import ranking_runs
from ..database import session_scope
from ..models import STAGES, Run
from ..services import openings
from .access import require_hr
from .common import safe_name

router = APIRouter()


@router.get("/api/config")
def api_config():
    return {"gemini": config.gemini_enabled(), "model": config.GEMINI_MODEL if config.gemini_enabled() else "local",
            "weights": [config.W_LLM, config.W_EMBED, config.W_ACADEMIC], "stages": STAGES,
            "lite_model": (config.GEMINI_FALLBACK_MODELS or [config.GEMINI_MODEL])[0]}


async def _save(f: UploadFile, folder: Path, allowed, taken):
    """Keep an uploaded file. taken: the names already used in this folder."""
    ext = Path(f.filename or "").suffix.lower()
    if ext not in allowed:
        raise HTTPException(400, f"Unsupported file type: {f.filename}")
    data = await f.read()
    if len(data) > config.MAX_FILE_MB * 1024 * 1024:
        raise HTTPException(400, f"{f.filename} exceeds {config.MAX_FILE_MB} MB")
    p = folder / safe_name(f.filename)
    i = 1
    while p.name.lower() in taken:
        p = folder / f"{p.stem}_{i}{p.suffix}"
        i += 1
    taken.add(p.name.lower())
    await run_in_threadpool(files.save, p, data)
    return p


@router.post("/api/openings/{oid}/rank")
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
    with session_scope() as s:
        o = openings.find(s, oid)
    jd = (jd_text or o.description or "").strip()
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
    job = ranking_runs.start(oid, jd, o.skills, sheets, resumes, run_dir, top_k, shortlist, (w_llm, w_embed, w_academic), speed)
    return {"job_id": job.id}


@router.get("/api/jobs/{job_id}")
def job_status(job_id: str, u=Depends(require_hr)):
    job = ranker.JOBS.get(job_id)
    if not job:
        with session_scope() as s:
            run = s.get(Run, job_id)
        if not run:
            raise HTTPException(404, "Job not found")
        job = ranker.Job.finished_run(run)
    return job.out()
