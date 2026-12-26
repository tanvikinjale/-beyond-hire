"""Starts rankings in the background, and saves their progress so a restarted server can finish them.

Saved progress is in two places:
- ranking_jobs: one row per unfinished ranking, with its inputs and what the progress page shows.
- LangGraph's checkpoint tables: what each finished step and each finished AI review returned.

Both contain resume data, so both are deleted as soon as a ranking ends.
"""
import logging
import threading
import time

import psycopg
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.errors import GraphRecursionError
from psycopg.rows import dict_row
from sqlalchemy import delete, select, text
from sqlalchemy.exc import OperationalError

from ..agents import memory
from ..core import config
from ..core.database import get_engine, session_scope
from ..core.models import RankingJob, strip_nul
from . import graph, ranker

log = logging.getLogger(__name__)

MAX_RESTARTS = 5  # a ranking that keeps crashing the server must not do so forever


def start(opening_id, jd, skills, sheet_paths, resume_paths, run_dir, top_k, shortlist, weights, speed="balanced"):
    """Start a ranking in the background. Returns its Job, which the progress page reads."""
    job = ranker.Job(opening_id, speed if speed in ranker.SPEEDS else "balanced")
    with session_scope() as s:
        lessons = memory.lessons(s, opening_id)
    if lessons and config.gemini_enabled():
        job.log(f"The AI will take HR's reasons from {len(lessons)} earlier decision{'' if len(lessons) == 1 else 's'} into account")
    inputs = strip_nul({"jd": jd, "skills": skills, "sheet_paths": [str(p) for p in sheet_paths],
                        "resume_paths": [str(p) for p in resume_paths], "run_dir": str(run_dir), "top_k": top_k,
                        "shortlist": shortlist, "weights": list(weights), "lessons": lessons})
    with session_scope() as s:
        s.add(RankingJob(id=job.id, opening_id=opening_id, speed=job.speed, inputs=inputs, progress=job.progress_data()))
    _launch(job, inputs)
    return job


def continue_unfinished():
    """Called when the server starts: carry on with the rankings that were cut off."""
    graph.STOPPING.clear()
    _delete_leftovers()
    with session_scope() as s:
        rows = s.scalars(select(RankingJob)).all()
    for row in rows:
        _launch(ranker.Job.restore(row), row.inputs, restarted=True)


def stop():
    """Called when the server stops: reviews that haven't begun are left for the next start."""
    graph.STOPPING.set()


def _launch(job, inputs, restarted=False):
    ranker.JOBS[job.id] = job
    threading.Thread(target=_run, args=(job, inputs, restarted), daemon=True).start()


def _run(job, inputs, restarted):
    try:
        for tries_left in (2, 1, 0):
            try:
                _work(job, inputs, restarted)
                break
            except (psycopg.OperationalError, OperationalError):
                if not tries_left or graph.STOPPING.is_set():
                    raise
                log.warning("Ranking %s lost the database, trying again", job.id, exc_info=True)
                job.log("Lost the connection to the database, trying again", "warn")
                time.sleep(3)
    except Exception as e:
        if graph.STOPPING.is_set():
            return  # not a failure: the next start carries on from the saved progress
        if isinstance(e, GraphRecursionError):
            e = "This ranking took more steps than it should, so it was stopped."
        log.exception("Ranking %s failed", job.id)
        job.fail(e)
        _forget(job.id)


def _work(job, inputs, restarted):
    url = get_engine().url.set(drivername="postgresql").render_as_string(hide_password=False)
    with psycopg.connect(url, autocommit=True, prepare_threshold=0, row_factory=dict_row) as connection:
        # Only one server may work on a ranking. The lock opens by itself when this connection closes, even in a crash.
        connection.execute("SELECT pg_advisory_lock(hashtextextended(%s, 0))", [job.id])
        with session_scope() as s:
            row = s.get(RankingJob, job.id)
            if row and restarted:
                row.restarts += 1
        if not row:  # already finished, for example by another server we were waiting for
            ranker.JOBS.pop(job.id, None)
            return
        if row.restarts > MAX_RESTARTS:
            raise RuntimeError(f"The server restarted {MAX_RESTARTS} times during this ranking, so it was stopped.")
        if restarted:
            job.log("The server restarted. Continuing where the ranking stopped.", "warn")
        saver = PostgresSaver(connection)
        # LangGraph saves results with the same threads that run the steps. So there's one for every review, waiting or
        # not, plus a few spare: otherwise a finished review would only be saved once no more reviews were waiting.
        threads = max(inputs["shortlist"], inputs["top_k"]) + 4
        settings = {"configurable": {"thread_id": job.id}, "max_concurrency": threads, "recursion_limit": graph.MAX_ROUNDS,
                    # how it appears in LangSmith
                    "run_name": "Resume ranking",
                    "metadata": {"opening_id": job.opening_id, "speed": job.speed, "continued": restarted}}
        begun = saver.get_tuple(settings) is not None
        # No inputs means: continue from what was saved. "sync": don't begin a step until the previous one is saved.
        graph.build(saver).invoke(None if begun else inputs, settings, context=job, durability="sync")
        if job.status == "running":  # for example, continued by a newer version of the app with different steps
            raise RuntimeError("The ranking stopped before its results were saved. Please run it again.")
    _delete_leftovers()


def _forget(job_id):
    with session_scope() as s:
        s.execute(delete(RankingJob).where(RankingJob.id == job_id))
    _delete_leftovers()


def _delete_leftovers():
    """Delete LangGraph's data for every ranking that has ended, or whose opening was deleted."""
    with session_scope() as s:
        for table in ("checkpoints", "checkpoint_blobs", "checkpoint_writes"):
            s.execute(text(f"DELETE FROM {table} WHERE thread_id NOT IN (SELECT id FROM ranking_jobs)"))
