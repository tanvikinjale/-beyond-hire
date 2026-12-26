"""Sends a record ("trace") of every ranking step and AI call to LangSmith, a website for looking into AI apps.

It's off without LANGSMITH_API_KEY. LangSmith is run by another company, so resumes, names, prompts and answers are hidden
before anything is sent. What stays: models, scores, times, token counts and the kind of error. LANGSMITH_SHOW_TEXT=1 sends
everything, for testing with made-up resumes only.

LangGraph records the steps of a ranking by itself. gemini_call and agent add the rest.
"""
import json
import logging
import re
from contextlib import contextmanager

import langsmith

from ..core import config

log = logging.getLogger(__name__)

HIDDEN = "[hidden]"
# Only values under these names are sent. A new field stays hidden until it's added here, so never add one that can hold
# something from a resume, or something that a person typed.
SHOWN = {
    # AI calls
    "model", "count", "input_tokens", "output_tokens", "total_tokens", "usage_metadata",
    # rankings
    "opening_id", "speed", "continued", "top_k", "shortlist", "weights", "fetched", "embedding", "i", "short", "picks",
    "scored_by", "rank", "semantic_score", "final_score", "overall", "skills_match", "experience_projects", "education_fit",
    "checked", "score", "blind_score", "engine", "flagged",
    # added by LangSmith and LangGraph
    "ls_provider", "ls_model_name", "ls_model_type", "ls_integration", "ls_method", "ls_run_depth", "thread_id",
    "langgraph_step", "langgraph_node", "langgraph_triggers", "langgraph_path", "langgraph_checkpoint_ns", "checkpoint_ns",
}


def _hide(value, shown=False):
    if isinstance(value, dict):
        return {k: _error_kind(v) if k == "error" else _hide(v, shown or k in SHOWN) for k, v in value.items()}
    if isinstance(value, list):
        return [_hide(v, shown) for v in value]
    return value if shown or value is None else HIDDEN


def _error_kind(error):
    """"ClientError 429" from a full error message, which can quote the resume or the AI's answer."""
    found = re.match(r"(\w+)\(['\"]?([45]\d\d\b)?", str(error or ""))
    return " ".join(filter(None, found.groups())) if found else (error and HIDDEN)


def _start():
    if not config.LANGSMITH_API_KEY:
        # Set explicitly: otherwise LANGSMITH_TRACING=true alone would make LangGraph send whole resumes
        langsmith.configure(enabled=False)
        return
    try:
        address = langsmith.agent_address(config.LANGSMITH_AGENT_ID, config.LANGSMITH_AGENT_ENVIRONMENT)
    except langsmith.utils.LangSmithUserError as e:  # a typing mistake in .env shouldn't stop the app
        print(f"[langsmith] Off, because of a wrong setting: {e}", flush=True)
        langsmith.configure(enabled=False)
        return
    # The "anonymizer" sees all inputs, outputs, errors and metadata before they are sent
    client = langsmith.Client(api_url=config.LANGSMITH_ENDPOINT, api_key=config.LANGSMITH_API_KEY,
                              anonymizer=None if config.LANGSMITH_SHOW_TEXT else _hide)
    langsmith.configure(enabled=True, client=client, address=address)
    if config.LANGSMITH_SHOW_TEXT:
        print("[langsmith] LANGSMITH_SHOW_TEXT is on: whole resumes are sent to LangSmith. Use made-up resumes only.", flush=True)


_start()


@contextmanager
def gemini_call(name, model, kind="llm", **inputs):
    """Record one request to Gemini. Gives a function to call with the response."""
    with langsmith.trace(name, run_type=kind, inputs={"model": model, **inputs},
                         metadata={"ls_provider": "google", "ls_model_name": model}) as run:
        def done(response):
            try:
                run.end(outputs=_answer(response))
                usage = getattr(response, "usage_metadata", None)
                if usage:
                    tokens_in = usage.prompt_token_count or 0
                    tokens_out = (usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0)  # both are paid for
                    run.set(usage_metadata={"input_tokens": tokens_in, "output_tokens": tokens_out, "total_tokens": tokens_in + tokens_out})
            except Exception:  # a problem with the record must never cost us the answer
                log.warning("Couldn't record a Gemini answer for LangSmith", exc_info=True)
        yield done


def _answer(response):
    embeddings = getattr(response, "embeddings", None)
    if embeddings is not None:
        return {"count": len(embeddings)}
    try:
        answer = json.loads(response.text)  # so that the scores can be shown without the text around them
    except (TypeError, ValueError):
        answer = None
    return answer if isinstance(answer, dict) else {"text": response.text}


def agent(name):
    """Groups an agent's Gemini calls under its name. Use as: with tracing.agent("Debrief agent") as run"""
    return langsmith.trace(name, run_type="chain")
