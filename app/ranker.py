"""Ranking pipeline (port of tanvikinjale/resume-ranker) with detailed in-memory job tracking."""
import re
import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from . import config, scoring
from .database import add_event, now, session_scope
from .extract import dedupe, extract_bytes, extract_file, clean, fetch_drive, load_sheet
from .models import Candidate, Run

JOBS = {}
_jobs_lock = threading.Lock()

STAGE_DEFS = [
    ("sheets", "Read candidate sheets"),
    ("extract", "Extract resume text"),
    ("semantic", "Semantic similarity"),
    ("review", "AI review"),
    ("score", "Final scoring"),
    ("save", "Save results"),
]

# speed presets: (review models, thinking level, parallel reviews, per-call timeout s)
SPEEDS = {
    "fast": ("lite", None, 6, 30),
    "balanced": ("main+lite", "low", 4, 45),
    "accurate": ("main+lite", None, 3, 90),
}


def _ts():
    return datetime.now().strftime("%H:%M:%S")


class Job:
    def __init__(self, opening_id, speed):
        self.id = uuid.uuid4().hex[:12]
        self.opening_id = opening_id
        self.speed = speed
        self.status = "running"
        self.stage = "Queued"
        self.progress = 0
        self.logs = []
        self.stats = None
        self.error = None
        self.started = time.time()
        self.finished = None
        self.stages = [{"key": k, "label": l, "status": "pending", "start": None, "end": None, "detail": ""} for k, l in STAGE_DEFS]
        self.items = []          # per-candidate progress rows
        self.review_secs = []    # durations of non-cached reviews, for ETA
        self.concurrency = 1
        self.lock = threading.Lock()

    def log(self, msg, level="info"):
        with self.lock:
            self.logs.append({"t": _ts(), "msg": msg, "level": level})
            self.logs = self.logs[-400:]

    def stage_start(self, key, progress, detail=""):
        for s in self.stages:
            if s["key"] == key:
                s.update(status="running", start=time.time(), detail=detail)
                self.stage = s["label"]
        self.progress = progress
        self.log(f"▶ {self.stage}{' · ' + detail if detail else ''}", "stage")

    def stage_end(self, key, detail=None, status="done"):
        for s in self.stages:
            if s["key"] == key:
                s.update(status=status, end=time.time())
                if detail is not None:
                    s["detail"] = detail
                self.log(f"✓ {s['label']} done in {s['end'] - s['start']:.1f}s{' · ' + s['detail'] if s['detail'] else ''}", "ok")

    def add_item(self, c):
        it = {"i": len(self.items), "name": c["name"], "file": c.get("source_file", ""), "status": "queued",
              "note": "", "semantic": None, "score": None, "model": None, "secs": None}
        self.items.append(it)
        c["_item"] = it
        return it

    def eta(self):
        pending = sum(1 for it in self.items if it["status"] in ("queued_review", "reviewing"))
        if not pending or not self.review_secs:
            return None
        avg = sum(self.review_secs[-10:]) / len(self.review_secs[-10:])
        waves = -(-pending // max(1, self.concurrency))  # ceil
        return max(5, round(avg * waves))

    def out(self):
        now = time.time()
        stages = []
        for s in self.stages:
            d = dict(s)
            d["secs"] = round(((s["end"] or now) - s["start"]), 1) if s["start"] else None
            d.pop("start"); d.pop("end")
            stages.append(d)
        return {"id": self.id, "opening_id": self.opening_id, "status": self.status, "stage": self.stage,
                "progress": self.progress, "logs": self.logs[-150:], "stats": self.stats, "error": self.error,
                "elapsed": round((self.finished or now) - self.started, 1), "eta": self.eta(), "speed": self.speed,
                "concurrency": self.concurrency, "stages": stages, "items": self.items}


def start(opening_id, jd, skills, sheet_paths, resume_paths, run_dir, top_k, shortlist, weights, speed="balanced"):
    speed = speed if speed in SPEEDS else "balanced"
    job = Job(opening_id, speed)
    with _jobs_lock:
        JOBS[job.id] = job
    t = threading.Thread(target=_run, args=(job, jd, skills, sheet_paths, resume_paths, run_dir, top_k, shortlist, weights), daemon=True)
    t.start()
    return job


def _academic(c):
    if c.get("cgpa") and 0 < c["cgpa"] <= 10:
        return c["cgpa"] * 10
    if c.get("be_percent") and 0 < c["be_percent"] <= 100:
        return c["be_percent"]
    return None


def _norm(s):
    return re.sub(r"[^a-z]", " ", (s or "").lower()).split()


def _attach_uploads(cands, uploads, job):
    """Match uploaded resume files to sheet rows by name/email in the filename; others become new candidates."""
    remaining = []
    for p in uploads:
        stem = p.stem.lower()
        toks = set(_norm(stem))
        hit = None
        for c in cands:
            if c.get("resume_path"):
                continue
            name_toks = [t for t in _norm(c["name"]) if len(t) > 1]
            if (c.get("email") and c["email"].split("@")[0] in stem) or (name_toks and all(t in toks for t in name_toks)):
                hit = c
                break
        if hit:
            hit["resume_path"] = str(p)
            job.log(f"Matched {p.name} → {hit['name']} (sheet row)")
        else:
            remaining.append(p)
    for p in remaining:
        cands.append({"name": p.stem.replace("_", " ").replace("-", " ").title(), "email": "", "phone": "",
                      "branch": "", "cgpa": None, "be_percent": None, "resume_link": "",
                      "resume_path": str(p), "source_file": p.name, "placeholder_name": True})
    if remaining:
        job.log(f"{len(remaining)} resume file(s) had no sheet match, added as new candidates")
    return cands


def _review_models(speed):
    main, lite = config.GEMINI_MODEL, list(config.GEMINI_FALLBACK_MODELS)
    if SPEEDS[speed][0] == "lite":
        return lite or [main]
    return [main] + lite


def _run(job, jd, skills, sheet_paths, resume_paths, run_dir, top_k, shortlist, weights):
    try:
        use_gemini = config.gemini_enabled()
        _, thinking, conc, timeout_s = SPEEDS[job.speed]
        job.log(f"Engine: {'Gemini' if use_gemini else 'local keyword + TF-IDF (no API key)'} · speed: {job.speed}")

        # ---- 1. sheets ----
        job.stage_start("sheets", 3, f"{len(sheet_paths)} sheet(s), {len(resume_paths)} resume file(s)")
        cands = []
        for sp in sheet_paths:
            rows = load_sheet(sp)
            job.log(f"{sp.name}: {len(rows)} rows")
            cands += rows
        before = len(cands)
        cands = dedupe(cands)
        if before != len(cands):
            job.log(f"Removed {before - len(cands)} duplicate row(s) (same email / phone / name)")
        cands = _attach_uploads(cands, resume_paths, job)
        if not cands:
            raise ValueError("No candidates found. Upload a candidate sheet and/or resume files.")
        for c in cands:
            job.add_item(c)
        total = len(cands)
        job.stage_end("sheets", f"{total} candidates")

        # ---- 2. extract ----
        job.stage_start("extract", 8, f"{total} resumes")
        for i, c in enumerate(cands):
            it = c["_item"]
            it["status"] = "reading"
            try:
                if c.get("resume_path"):
                    c["text"] = extract_file(Path(c["resume_path"]))
                elif c.get("resume_link", "").startswith("http"):
                    it["note"] = "downloading from Drive"
                    data, fname = fetch_drive(c["resume_link"])
                    safe = re.sub(r"[^\w.\-]", "_", fname)
                    p = run_dir / f"drive_{i}_{safe}"
                    p.write_bytes(data)
                    c["resume_path"] = str(p)
                    c["text"] = clean(extract_bytes(data, fname))
                else:
                    c["status"] = "No resume provided"
                if c.get("text") is not None and len(c["text"]) < 200:
                    c["status"] = "Resume unreadable (scanned or empty)"
                    c.pop("text")
            except Exception as e:
                c["status"] = f"Resume read failed: {e}"[:200]
            if c.get("text"):
                it.update(status="read", note=f"{len(c['text']):,} chars")
            else:
                it.update(status="error", note=c.get("status", "unreadable"))
                job.log(f"{c['name']}: {it['note']}", "warn")
            job.progress = 8 + int(17 * (i + 1) / total)
        ready = [c for c in cands if c.get("text")]
        job.stage_end("extract", f"{len(ready)} of {total} readable")
        if not ready:
            raise ValueError("None of the resumes could be read.")

        # ---- 3. semantic ----
        job.stage_start("semantic", 27, "Gemini embeddings" if use_gemini else "local TF-IDF")
        for c in ready:
            c["_item"]["status"] = "embedding"
        engine_embed = "local TF-IDF"
        sims = None
        if use_gemini:
            try:
                qv = scoring.gemini_embed([jd], "RETRIEVAL_QUERY", job.log)[0]
                dv = scoring.gemini_embed([c["text"] for c in ready], "RETRIEVAL_DOCUMENT", job.log)
                sims = [scoring.cosine(qv, d) for d in dv]
                engine_embed = config.EMBED_MODEL
            except Exception as e:
                job.log(f"Gemini embeddings failed ({str(e)[:120]}); using local TF-IDF", "warn")
        if sims is None:
            sims = scoring.tfidf_similarity(jd, [c["text"] for c in ready])
        for c, s in zip(ready, scoring.minmax(sims)):
            c["semantic_score"] = s
            c["_item"]["semantic"] = s
        ready.sort(key=lambda c: c["semantic_score"], reverse=True)
        n_short = max(shortlist, top_k)
        short, rest = ready[:n_short], ready[n_short:]
        for c in short:
            c["_item"].update(status="queued_review", note="waiting for AI review")
        for c in rest:
            c["status"] = "Below semantic shortlist"
            c["_item"].update(status="skipped", note=f"below shortlist (semantic {c['semantic_score']})")
        job.stage_end("semantic", f"{engine_embed} · top {len(short)} shortlisted" + (f", {len(rest)} below cut-off" if rest else ""))

        # ---- 4. AI review ----
        jd_sk = scoring.jd_skills(jd, skills)
        models = _review_models(job.speed) if use_gemini else []
        job.concurrency = conc if use_gemini else 8
        job.stage_start("review", 32, (f"{len(short)} resumes · {models[0]}{' (low thinking)' if thinking and not scoring.is_lite(models[0]) else ''} · {job.concurrency} in parallel"
                                       if use_gemini else f"{len(short)} resumes · local scorer"))
        done = [0]
        state = {"base": 0}  # index of first model still within quota

        def review(c):
            it = c["_item"]
            it["status"] = "reviewing"
            t0 = time.time()
            r = by = None
            cached = False
            idx = state["base"]
            while use_gemini and idx < len(models):
                m = models[idx]
                it["note"] = f"reviewing with {m}"
                try:
                    # lite models answer in 1-5s; if one stalls (Gemini often holds a request ~30s before a 503), move on fast
                    t_out = min(timeout_s, 15) if scoring.is_lite(m) else timeout_s
                    r, cached = scoring.gemini_review(jd, c["text"], m, thinking=thinking, timeout_s=t_out)
                    by = m
                    break
                except scoring.QuotaError:
                    switched = False
                    with job.lock:
                        if state["base"] <= idx:
                            state["base"] = idx + 1
                            switched = True
                    if switched:
                        job.log(f"{m}: quota used up (429), switching to next model for remaining resumes", "warn")
                    idx = max(idx + 1, state["base"])
                except scoring.BusyError as e:
                    job.log(f"{c['name']}: {m} busy/slow ({str(e)[:60]}), trying next model", "warn")
                    idx += 1
                except Exception as e:
                    job.log(f"{c['name']}: Gemini error {str(e)[:100]}; using local scorer", "warn")
                    break
            if r is None:
                r, by = scoring.local_review(jd, c["text"], jd_sk, scoring.guess_name(c["text"])), "local"
            secs = round(time.time() - t0, 1)
            if not cached and by != "local":
                job.review_secs.append(secs)
            c["review"], c["scored_by"] = r, by
            it.update(status="reviewed", model=by + (" (cached)" if cached else ""), secs=secs,
                      note=r.get("one_line_summary", "")[:140])
            if c.get("placeholder_name") and r.get("candidate_name"):
                it["name"] = r["candidate_name"]
            with job.lock:
                done[0] += 1
                job.progress = 32 + int(58 * done[0] / len(short))
            job.log(f"{it['name']}: AI fit {r['overall']} · {by}{' · cached' if cached else ''} · {secs}s")

        with ThreadPoolExecutor(max_workers=job.concurrency) as ex:
            list(ex.map(review, short))
        used = sorted({c["scored_by"] for c in short})
        avg = (sum(job.review_secs) / len(job.review_secs)) if job.review_secs else 0
        job.stage_end("review", f"{len(short)} reviewed · models: {', '.join(used)}" + (f" · avg {avg:.1f}s each" if avg else ""))

        # ---- 5. final score ----
        job.stage_start("score", 92)
        tot = sum(weights) or 1
        w_llm, w_emb, w_acad = (w / tot for w in weights)
        for c in short:
            r = c["review"]
            if c.get("placeholder_name") and r.get("candidate_name"):
                c["name"] = r["candidate_name"]
            acad = _academic(c)
            c["final_score"] = round(w_llm * r["overall"] + w_emb * c["semantic_score"] + w_acad * (acad if acad is not None else 50.0), 2)
            c["status"] = "Ranked"
        short.sort(key=lambda c: c["final_score"], reverse=True)
        for i, c in enumerate(short, 1):
            c["rank"] = i
            c["_item"].update(status="ranked", score=c["final_score"], note=f"#{i} · " + (c["_item"]["note"] or ""))
        job.stage_end("score", f"weights AI {w_llm:.2f} · semantic {w_emb:.2f} · academic {w_acad:.2f}")

        # ---- 6. save ----
        job.stage_start("save", 96)
        stats = {"total": total, "fetched": len(ready), "scored": len(short), "top_k": min(top_k, len(short)),
                 "model": ", ".join(used) if use_gemini else "local", "embedding": engine_embed,
                 "weights": [round(w_llm, 2), round(w_emb, 2), round(w_acad, 2)], "speed": job.speed,
                 "seconds": round(time.time() - job.started, 1)}
        with session_scope() as s:
            s.add(Run(id=job.id, opening_id=job.opening_id, created_at=now(), stats=stats))
            for c in short + rest + [c for c in cands if not c.get("text")]:
                r = c.get("review") or {}
                # Auto-shortlist top-K picks that are at least a partial match (>= 50)
                top = c.get("rank") and c["rank"] <= top_k and c["final_score"] >= 50
                row = Candidate(
                    opening_id=job.opening_id, run_id=job.id, rank=c.get("rank"), name=c["name"], email=c.get("email"),
                    phone=c.get("phone"), branch=c.get("branch"), cgpa=c.get("cgpa"), be_percent=c.get("be_percent"),
                    final_score=c.get("final_score"), llm_score=r.get("overall"), skills_score=r.get("skills_match"),
                    projects_score=r.get("experience_projects"), education_score=r.get("education_fit"),
                    semantic_score=c.get("semantic_score"), matched_skills=r.get("matched_skills", []),
                    missing_skills=r.get("missing_skills", []), strengths=r.get("strengths", ""),
                    concerns=r.get("concerns", ""), summary=r.get("one_line_summary", ""),
                    resume_path=c.get("resume_path"), resume_link=c.get("resume_link"), source_file=c.get("source_file"),
                    scored_by=c.get("scored_by"), status=c.get("status", ""), stage="Shortlisted" if top else "New",
                    created_at=now())
                s.add(row)
                s.flush()  # sends the INSERT now, so the new id is available
                note = (f"Ranked #{c['rank']} with score {c['final_score']}" if c.get("rank") else c.get("status", ""))
                add_event(s, row.id, "created", None, "New", "Resume Ranker", note)
                if top:
                    add_event(s, row.id, "stage", "New", "Shortlisted", "Resume Ranker", "Auto-shortlisted: top pick with score ≥ 50")
                c["_item"]["cid"] = row.id
        job.stage_end("save", f"{len(cands)} candidates saved")
        job.stats = stats
        job.stage = "Done"
        job.progress = 100
        job.status = "done"
        job.finished = time.time()
        job.log(f"Finished in {job.finished - job.started:.1f}s", "ok")
    except Exception as e:
        traceback.print_exc()
        for s in job.stages:
            if s["status"] == "running":
                s.update(status="error", end=time.time())
        job.error = str(e)
        job.status = "error"
        job.finished = time.time()
        job.log(f"Error: {e}", "error")
