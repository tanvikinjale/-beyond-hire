"""The steps of a resume ranking (port of tanvikinjale/resume-ranker), and its live progress (Job).

Each step takes the job and p, what's known so far: the inputs (see app/ranking/graph.py) plus what earlier steps
returned. It returns only what it adds, and never changes p. app/ranking/graph.py runs the steps in order.

Every candidate is a dict with a number, "i", which is also the position of their progress row in job.items.
"""
import re
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path

from sqlalchemy import delete, select, update

from ..agents import fairness, proposals
from ..ai import scoring
from ..core import config, files
from ..core.database import add_event, now, session_scope
from ..core.models import Candidate, Opening, RankingJob, Run, strip_nul
from . import repeats
from .extract import MIN_TEXT, clean, dedupe, extract_bytes, fetch_drive, fingerprint, load_sheet

JOBS = {}  # running and finished rankings, by id

STAGE_DEFS = [
    ("sheets", "Read candidate sheets"),
    ("extract", "Extract resume text"),
    ("semantic", "Semantic similarity"),
    ("review", "AI review"),
    ("score", "Final scoring"),
    ("fairness", "Fairness check"),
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
        self.thinking = SPEEDS[speed][1]
        # Gemini models for the AI review, best first; empty = local scorer
        self.models = _review_models(speed) if config.gemini_enabled() else []
        self.concurrency = SPEEDS[speed][2] if self.models else 8  # reviews at the same time
        self.review_slots = threading.Semaphore(self.concurrency)
        self.first_model = 0     # position in models of the first one still within its quota
        self.ai_calls = 0        # requests sent to Gemini so far
        self.lock = threading.Lock()
        self.save_lock = threading.Lock()

    def log(self, msg, level="info"):
        with self.lock:
            self.logs.append({"t": _ts(), "msg": msg, "level": level})
            self.logs = self.logs[-400:]

    def count_ai_call(self):
        """Called before every request to Gemini. Raises LimitError once this ranking has used up its share."""
        with self.lock:
            if self.ai_calls >= config.MAX_AI_CALLS:
                raise scoring.LimitError(f"this ranking reached its limit of {config.MAX_AI_CALLS} AI calls")
            self.ai_calls += 1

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
        c["i"] = it["i"]

    # what the progress page needs after a restart
    SAVED = ("started", "stage", "progress", "stages", "items", "logs", "review_secs", "ai_calls")

    def progress_data(self):
        with self.lock:
            return strip_nul({name: getattr(self, name) for name in self.SAVED})

    def save_progress(self):
        with self.save_lock:  # parallel reviews take turns, so an older copy can't replace a newer one
            with session_scope() as s:
                s.execute(update(RankingJob).where(RankingJob.id == self.id).values(progress=self.progress_data()))

    @classmethod
    def restore(cls, row):
        """The Job of a ranking that was cut off, from its ranking_jobs row."""
        job = cls(row.opening_id, row.speed)
        job.id = row.id
        for name in cls.SAVED:
            if name in row.progress:  # it may have been saved by an older version of the app
                setattr(job, name, row.progress[name])
        return job

    @classmethod
    def finished_run(cls, run):
        """The Job of a ranking that finished before the server last restarted. Its details are gone."""
        job = cls(run.opening_id, run.stats.get("speed", "balanced"))
        job.id = run.id
        job.started -= run.stats.get("seconds", 0)
        for stage in job.stages:
            stage["status"] = "done"
        job.finish(run.stats)
        return job

    def finish(self, stats):
        self.stats = stats
        self.stage = "Done"
        self.progress = 100
        self.status = "done"
        self.finished = time.time()
        self.log(f"Finished in {self.finished - self.started:.1f}s", "ok")

    def fail(self, error):
        for s in self.stages:
            if s["status"] == "running":
                s.update(status="error", end=time.time())
        self.error = str(error)
        self.status = "error"
        self.finished = time.time()
        self.log(f"Error: {error}", "error")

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


# ---------------- the steps ----------------
def _copy(cands):
    return [dict(c) for c in cands]


def read_sheets(job, p):
    job.log(f"Engine: {'Gemini' if config.gemini_enabled() else 'local keyword + TF-IDF (no API key)'} · speed: {job.speed}")
    job.stage_start("sheets", 3, f"{len(p['sheet_paths'])} sheet(s), {len(p['resume_paths'])} resume file(s)")
    cands = []
    for sp in p["sheet_paths"]:
        rows = load_sheet(Path(sp))
        job.log(f"{Path(sp).name}: {len(rows)} rows")
        cands += rows
    before = len(cands)
    cands = dedupe(cands)
    if before != len(cands):
        job.log(f"Removed {before - len(cands)} duplicate row(s) (same email / phone / name)")
    cands = _attach_uploads(cands, [Path(r) for r in p["resume_paths"]], job)
    if not cands:
        raise ValueError("No candidates found. Upload a candidate sheet and/or resume files.")
    job.items = []  # empty already, unless a restart made this step run again
    for c in cands:
        job.add_item(c)
    total = len(cands)
    job.stage_end("sheets", f"{total} candidates")
    return {"cands": cands}


def extract(job, p):
    cands = _copy(p["cands"])
    total = len(cands)
    job.stage_start("extract", 8, f"{total} resumes")
    seen = {}  # fingerprint -> the first candidate with that resume
    copies = []
    for i, c in enumerate(cands):
        it = job.items[c["i"]]
        it["status"] = "reading"
        from_file = c.get("placeholder_name")  # known only from the uploaded file, not from a sheet
        try:
            data = None
            if c.get("resume_path"):
                fname = Path(c["resume_path"]).name
                data = files.read(c["resume_path"])
            elif c.get("resume_link", "").startswith("http"):
                it["note"] = "downloading from Drive"
                data, fname = fetch_drive(c["resume_link"])
                safe = re.sub(r"[^\w.\-]", "_", fname)
                path = Path(p["run_dir"]) / f"drive_{i}_{safe}"
                files.save(path, data)
                c["resume_path"] = str(path)
            else:
                c["status"] = "No resume provided"
            if data is not None:
                c["fingerprint"] = fingerprint(data)  # in case the text can't be read
                c["text"] = clean(extract_bytes(data, fname))
                c["fingerprint"] = fingerprint(data, c["text"])
            if c.get("text") is not None and len(c["text"]) < MIN_TEXT:
                c["status"] = "Resume unreadable (scanned or empty)"
                c.pop("text")
        except Exception as e:
            c["status"] = f"Resume read failed: {e}"[:200]
        # Rows of a sheet are always kept: they come first, and they are people HR listed
        first = seen.setdefault(c["fingerprint"], c) if c.get("fingerprint") else c
        if first is not c and from_file:
            copies.append(c["i"])
            it.update(status="duplicate", note=f"same resume as {first['name']}")
            job.log(f"{c['source_file']}: skipped, it's the same resume as {first['name']}'s", "warn")
            job.progress = 8 + int(17 * (i + 1) / total)
            continue
        if c.get("text"):
            if c.get("placeholder_name") and (found := scoring.guess_name(c["text"])):
                c["name"] = it["name"] = found
                del c["placeholder_name"]
            # All scoring uses this copy, so it can't depend on who someone is. A name taken from the filename is only a
            # guess ("Backend Resume Final"), so it isn't hidden.
            c["blind"] = fairness.blind_copy(c["text"], [None if c.get("placeholder_name") else c["name"]])
            it.update(status="read", note=f"{len(c['text']):,} chars")
        else:
            it.update(status="error", note=c.get("status", "unreadable"))
            job.log(f"{c['name']}: {it['note']}", "warn")
        job.progress = 8 + int(17 * (i + 1) / total)
    cands = [c for c in cands if c["i"] not in copies]
    ready = [c for c in cands if c.get("text")]
    skipped = f", {len(copies)} duplicate{'' if len(copies) == 1 else 's'} skipped" if copies else ""
    job.stage_end("extract", f"{len(ready)} of {len(cands)} readable{skipped}")
    if not ready:
        raise ValueError("None of the resumes could be read.")
    return {"cands": cands}


def semantic(job, p):
    """Compare every resume with the job description, and pick the closest ones for the AI review."""
    cands = _copy(p["cands"])
    ready = [c for c in cands if c.get("text")]
    job.stage_start("semantic", 27, "Gemini embeddings" if config.gemini_enabled() else "local TF-IDF")
    for c in ready:
        job.items[c["i"]]["status"] = "embedding"
    engine_embed = "local TF-IDF"
    sims = None
    if config.gemini_enabled():
        try:
            qv = scoring.gemini_embed([p["jd"]], "RETRIEVAL_QUERY", job.log, job.count_ai_call)[0]
            dv = scoring.gemini_embed([c["blind"] for c in ready], "RETRIEVAL_DOCUMENT", job.log, job.count_ai_call)
            sims = [scoring.cosine(qv, d) for d in dv]
            engine_embed = config.EMBED_MODEL
        except Exception as e:
            job.log(f"Gemini embeddings failed ({str(e)[:120]}); using local TF-IDF", "warn")
    if sims is None:
        sims = scoring.tfidf_similarity(p["jd"], [c["blind"] for c in ready])
    for c, s in zip(ready, scoring.minmax(sims)):
        c["semantic_score"] = s
        job.items[c["i"]]["semantic"] = s
    ready.sort(key=lambda c: c["semantic_score"], reverse=True)
    n_short = max(p["shortlist"], p["top_k"])
    short, rest = ready[:n_short], ready[n_short:]
    for c in short:
        job.items[c["i"]].update(status="queued_review", note="waiting for AI review")
    for c in rest:
        c["status"] = "Below semantic shortlist"
        job.items[c["i"]].update(status="skipped", note=f"below shortlist (semantic {c['semantic_score']})")
    job.stage_end("semantic", f"{engine_embed} · top {len(short)} shortlisted" + (f", {len(rest)} below cut-off" if rest else ""))
    # best first, then those below the cut-off, then the unreadable ones
    return {"cands": short + rest + [c for c in cands if not c.get("text")], "short": [c["i"] for c in short],
            "fetched": len(ready), "embedding": engine_embed}


def prepare_review(job, p):
    n = len(p["short"])
    if job.models:
        low = " (low thinking)" if job.thinking and not scoring.is_lite(job.models[0]) else ""
        job.stage_start("review", 32, f"{n} resumes · {job.models[0]}{low} · {job.concurrency} in parallel")
    else:
        job.stage_start("review", 32, f"{n} resumes · local scorer")
    return {}


def review(job, p, c):
    """AI review of one candidate. Tries each model in turn, then the local scorer, so there's always an answer."""
    timeout_s = SPEEDS[job.speed][3]
    it = job.items[c["i"]]
    it["status"] = "reviewing"
    t0 = time.time()
    r = by = None
    cached = False
    idx = job.first_model
    while idx < len(job.models):
        m = job.models[idx]
        it["note"] = f"reviewing with {m}"
        try:
            # lite models answer in 1-5s; if one stalls (Gemini often holds a request ~30s before a 503), move on fast
            t_out = min(timeout_s, 15) if scoring.is_lite(m) else timeout_s
            r, cached = scoring.gemini_review(p["jd"], c["blind"], m, thinking=job.thinking, timeout_s=t_out,
                                               before_call=job.count_ai_call, lessons=p.get("lessons") or ())
            by = m
            break
        except scoring.QuotaError:
            switched = False
            with job.lock:
                if job.first_model <= idx:
                    job.first_model = idx + 1
                    switched = True
            if switched:
                job.log(f"{m}: quota used up (429), switching to next model for remaining resumes", "warn")
            idx = max(idx + 1, job.first_model)
        except scoring.LimitError:
            idx += 1  # the next model can still have a cached answer, which is free
        except scoring.BusyError as e:
            job.log(f"{c['name']}: {m} busy/slow ({str(e)[:60]}), trying next model", "warn")
            idx += 1
        except Exception as e:
            job.log(f"{c['name']}: Gemini error {str(e)[:100]}; using local scorer", "warn")
            break
    if r is None:
        r, by = scoring.local_review(p["jd"], c["blind"], scoring.jd_skills(p["jd"], p["skills"])), "local"
    secs = round(time.time() - t0, 1)
    if not cached and by != "local":
        job.review_secs.append(secs)
    it.update(status="reviewed", model=by + (" (cached)" if cached else ""), secs=secs,
              note=r.get("one_line_summary", "")[:140])
    if _ai_found_name(c, r):
        it["name"] = r["candidate_name"]
    with job.lock:
        reviewed = sum(i["status"] == "reviewed" for i in job.items)
        job.progress = 32 + int(58 * reviewed / len(p["short"]))
    job.log(f"{it['name']}: AI fit {r['overall']} · {by}{' · cached' if cached else ''} · {secs}s")
    return {"reviews": [{"i": c["i"], "review": r, "scored_by": by}]}


def _ai_found_name(c, r):
    """When the app couldn't find the name, it isn't hidden either, so the AI may have read it."""
    return c.get("placeholder_name") and r.get("candidate_name") and "[" not in r["candidate_name"]


def _models_used(p):
    return sorted({r["scored_by"] for r in p["reviews"]})


def score(job, p):
    """Combine AI review, semantic similarity and academics into the final score, and rank."""
    by_local = sum(r["scored_by"] == "local" for r in p["reviews"])
    if by_local and job.models and job.ai_calls >= config.MAX_AI_CALLS:
        job.log(f"This ranking reached its limit of {config.MAX_AI_CALLS} AI calls, so {by_local} of {len(p['short'])} resumes "
                "got the local scorer. To change the limit, set MAX_AI_CALLS in .env.", "warn")
    avg = (sum(job.review_secs) / len(job.review_secs)) if job.review_secs else 0
    job.stage_end("review", f"{len(p['short'])} reviewed · models: {', '.join(_models_used(p))}" + (f" · avg {avg:.1f}s each" if avg else ""))
    cands = _copy(p["cands"])
    reviews = {r["i"]: r for r in p["reviews"]}
    short, others = [c for c in cands if c["i"] in reviews], [c for c in cands if c["i"] not in reviews]
    for c in short:
        c.update(reviews[c["i"]])  # adds "review" and "scored_by"
    job.stage_start("score", 92)
    tot = sum(p["weights"]) or 1
    w_llm, w_emb, w_acad = (w / tot for w in p["weights"])
    for c in short:
        r = c["review"]
        if _ai_found_name(c, r):
            c["name"] = r["candidate_name"]
        acad = _academic(c)
        c["final_score"] = round(w_llm * r["overall"] + w_emb * c["semantic_score"] + w_acad * (acad if acad is not None else 50.0), 2)
        c["status"] = "Ranked"
    short.sort(key=lambda c: c["final_score"], reverse=True)
    for i, c in enumerate(short, 1):
        c["rank"] = i
        job.items[c["i"]].update(status="ranked", score=c["final_score"], note=f"#{i} · " + (job.items[c["i"]]["note"] or ""))
    job.stage_end("score", f"weights AI {w_llm:.2f} · semantic {w_emb:.2f} · academic {w_acad:.2f}")
    # Top picks are suggested for Shortlisted when the results are saved, if they are at least a partial match (>= 50)
    picks = [c["i"] for c in short if c["rank"] <= p["top_k"] and c["final_score"] >= 50]
    return {"cands": short + others, "weights": [w_llm, w_emb, w_acad], "picks": picks}


def _suggest_shortlisting(s, row, check):
    """HR decides who is shortlisted. The interview kit and the draft email follow once they approve."""
    reason = f"Ranked #{row.rank} with a score of {row.final_score}"
    if row.summary:
        reason += f": {row.summary}"
    if check and check["flagged"]:
        reason += " Look at the fairness check first: it found a gap."
    proposals.propose(s, agent="Resume Ranker", action_type="change_stage", candidate=row, reason=reason,
                    payload={"stage": "Shortlisted", "from_stage": "New"})


def save(job, p):
    w = p["weights"]
    checks = fairness.finish(job, p)
    job.stage_start("save", 97)
    repeats.add_missing_fingerprints(job.opening_id)
    updated = kept = suggested = 0
    stats = {"total": len(p["cands"]), "fetched": p["fetched"], "scored": len(p["short"]), "top_k": min(p["top_k"], len(p["short"])),
             "model": ", ".join(_models_used(p)) if config.gemini_enabled() else "local", "embedding": p["embedding"],
             "weights": [round(w[0], 2), round(w[1], 2), round(w[2], 2)], "speed": job.speed, "ai_calls": job.ai_calls,
             "seconds": round(time.time() - job.started, 1)}
    with session_scope() as s:
        # In the same transaction as the results, so a restart can never save them twice
        unfinished = s.execute(delete(RankingJob).where(RankingJob.id == job.id))
        if not unfinished.rowcount:  # the row is deleted together with its opening
            raise ValueError("This opening was deleted, so there's nowhere to save the results.")
        # Two rankings of one opening save one after the other, so they can't both add the same person
        s.execute(select(Opening.id).where(Opening.id == job.opening_id).with_for_update())
        run = Run(id=job.id, opening_id=job.opening_id, created_at=now())
        s.add(run)
        known = repeats.Known(s, job.opening_id)
        for c in p["cands"]:
            r = c.get("review") or {}
            row = Candidate(
                opening_id=job.opening_id, run_id=job.id, rank=c.get("rank"), name=c["name"], email=c.get("email"),
                phone=c.get("phone"), branch=c.get("branch"), cgpa=c.get("cgpa"), be_percent=c.get("be_percent"),
                final_score=c.get("final_score"), llm_score=r.get("overall"), skills_score=r.get("skills_match"),
                projects_score=r.get("experience_projects"), education_score=r.get("education_fit"),
                semantic_score=c.get("semantic_score"), matched_skills=r.get("matched_skills", []),
                missing_skills=r.get("missing_skills", []), strengths=r.get("strengths", ""),
                concerns=r.get("concerns", ""), summary=r.get("one_line_summary", ""),
                resume_path=c.get("resume_path"), resume_link=c.get("resume_link"), source_file=c.get("source_file"),
                resume_fingerprint=c.get("fingerprint"),
                scored_by=c.get("scored_by"), status=c.get("status", ""), stage="New",
                created_at=now())
            if old := known.take(row.email, row.resume_fingerprint):
                if repeats.update_candidate(s, old, row):
                    updated += 1
                else:
                    kept += 1
                row = old
            else:
                s.add(row)
                s.flush()  # sends the INSERT now, so the new id is available
                note = (f"Ranked #{c['rank']} with score {c['final_score']}" if c.get("rank") else c.get("status", ""))
                add_event(s, row.id, "created", None, "New", "Resume Ranker", note)
            if c["i"] in p["picks"] and row.stage == "New":
                _suggest_shortlisting(s, row, checks.get(c["i"]))
                suggested += 1
            if c["i"] in checks:
                fairness.record(s, row, checks[c["i"]])
            job.items[c["i"]]["cid"] = row.id
        stats.update(updated=updated, kept=kept)
        run.stats = stats
    again = f", {updated + kept} of them already in this opening" if updated + kept else ""
    inbox = f", {suggested} suggested for Shortlisted in the inbox" if suggested else ""
    job.stage_end("save", f"{len(p['cands'])} candidates saved{again}{inbox}")
    job.finish(stats)
    return {}
