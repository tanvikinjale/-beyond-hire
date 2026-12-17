"""The ranking workflow, built with LangGraph: which step runs when. The steps themselves are in app/ranker.py.

Starting, saving and continuing runs is in ranking_runs.py.

read_sheets -> extract -> semantic -> prepare_review -> review (one per candidate, in parallel) -> score -> save
"""
import operator
import threading
from typing import Annotated, List, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from langgraph.types import Send

from .. import ranker

# Normal runs take 7 rounds (all the parallel reviews together count as one). The limit stops a run that loops by mistake.
MAX_ROUNDS = 15

STOPPING = threading.Event()  # set when the server is shutting down


class ServerStopping(Exception):
    pass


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
        if STOPPING.is_set():
            raise ServerStopping
        job = runtime.context
        added = function(job, state)
        job.save_progress()  # LangGraph saves `added` right after this
        return added
    return run


_run_review = _step(lambda job, p: ranker.review(job, p, p["cand"]))


def _review(state: dict, runtime: Runtime):
    """All reviews start at once, but only a few at a time get a slot to call the AI."""
    with runtime.context.review_slots:
        return _run_review(state, runtime)


def _review_each(state: State):
    """Start one review per shortlisted candidate. Each gets only what it needs."""
    cands = {c["i"]: c for c in state["cands"]}
    return [Send("review", {"jd": state["jd"], "skills": state["skills"], "short": state["short"], "cand": cands[i]})
            for i in state["short"]]


def build(saver):
    """saver is where LangGraph keeps the result of each step."""
    g = StateGraph(State, context_schema=ranker.Job)
    for function in (ranker.read_sheets, ranker.extract, ranker.semantic, ranker.prepare_review, ranker.score, ranker.save):
        g.add_node(function.__name__, _step(function))
    g.add_node("review", _review, input_schema=dict)
    g.add_edge(START, "read_sheets")
    g.add_edge("read_sheets", "extract")
    g.add_edge("extract", "semantic")
    g.add_edge("semantic", "prepare_review")
    g.add_conditional_edges("prepare_review", _review_each, ["review"])
    g.add_edge("review", "score")  # waits for every review
    g.add_edge("score", "save")
    g.add_edge("save", END)
    return g.compile(checkpointer=saver)
