"""The ranking workflow, built with LangGraph: which step runs when. The steps themselves are in app/ranker.py.

read_sheets -> extract -> semantic -> prepare_review -> review (one per candidate, in parallel) -> score -> save
"""
import logging
import operator
import threading
from typing import Annotated, List, TypedDict

from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from langgraph.types import Send

from .. import ranker

log = logging.getLogger(__name__)

# Normal runs take 7 rounds (all the parallel reviews together count as one). The limit stops a run that loops by mistake.
MAX_ROUNDS = 15


class State(TypedDict, total=False):
    """Everything a run knows. Only plain data (text, numbers, lists, dicts), so it can be saved."""
    # inputs
    jd: str
    skills: str
    sheet_paths: List[str]
    resume_paths: List[str]
    run_dir: str
    top_k: int
    shortlist: int
    weights: List[float]
    # added by the steps
    cands: List[dict]
    short: List[int]  # numbers ("i") of the candidates who get an AI review
    fetched: int
    embedding: str
    reviews: Annotated[List[dict], operator.add]  # parallel reviews are added together, not overwritten


def _step(function):
    """Turn function(job, state) into a LangGraph step."""
    def run(state: State, runtime: Runtime):
        return function(runtime.context, state)
    return run


def _review_each(state: State):
    """Start one review per shortlisted candidate. Each gets only what it needs."""
    cands = {c["i"]: c for c in state["cands"]}
    return [Send("review", {"jd": state["jd"], "skills": state["skills"], "short": state["short"], "cand": cands[i]})
            for i in state["short"]]


def _build():
    g = StateGraph(State, context_schema=ranker.Job)
    for function in (ranker.read_sheets, ranker.extract, ranker.semantic, ranker.prepare_review, ranker.score, ranker.save):
        g.add_node(function.__name__, _step(function))
    g.add_node("review", _step(lambda job, p: ranker.review(job, p, p["cand"])), input_schema=dict)
    g.add_edge(START, "read_sheets")
    g.add_edge("read_sheets", "extract")
    g.add_edge("extract", "semantic")
    g.add_edge("semantic", "prepare_review")
    g.add_conditional_edges("prepare_review", _review_each, ["review"])
    g.add_edge("review", "score")  # waits for every review
    g.add_edge("score", "save")
    g.add_edge("save", END)
    return g.compile()


GRAPH = _build()


def start(opening_id, jd, skills, sheet_paths, resume_paths, run_dir, top_k, shortlist, weights, speed="balanced"):
    """Start a ranking in the background. Returns its Job, which the progress page reads."""
    job = ranker.Job(opening_id, speed if speed in ranker.SPEEDS else "balanced")
    ranker.JOBS[job.id] = job
    inputs = {"jd": jd, "skills": skills, "sheet_paths": [str(p) for p in sheet_paths],
              "resume_paths": [str(p) for p in resume_paths], "run_dir": str(run_dir), "top_k": top_k,
              "shortlist": shortlist, "weights": list(weights)}
    threading.Thread(target=_run, args=(job, inputs), daemon=True).start()
    return job


def _run(job, inputs):
    try:
        GRAPH.invoke(inputs, {"max_concurrency": job.concurrency, "recursion_limit": MAX_ROUNDS}, context=job)
    except GraphRecursionError:
        log.error("Ranking %s stopped after %s rounds", job.id, MAX_ROUNDS)
        job.fail("This ranking took more steps than it should, so it was stopped.")
    except Exception as e:
        log.exception("Ranking %s failed", job.id)
        job.fail(e)
