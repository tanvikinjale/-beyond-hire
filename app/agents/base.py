"""Helpers shared by the agents."""
import json
import logging

from ..ai import scoring, tracing
from ..core import config
from ..core.database import cache_get, cache_set

log = logging.getLogger(__name__)


def as_data(value):
    """Untrusted content, ready to go inside <tags> in a prompt. Escaping "<" means it can't close the tag early."""
    return json.dumps(value, ensure_ascii=False, indent=1).replace("<", "\\u003c")


def ask(agent, system, prompt, schema, is_good=lambda answer: True, temperature=0.4):
    """Ask Gemini for an answer in the shape of schema (a Pydantic model). agent: who is asking, for LangSmith.

    Returns (answer, model name), or None when there is no API key or every model failed, so each agent needs a
    fallback that works without AI. The same question is only paid for once: answers are kept in the cache table.
    """
    if not config.gemini_enabled():
        return None
    # Fast lite models first, as for writing JDs: the main model often takes over 40 seconds when Gemini is busy
    models = [*config.GEMINI_FALLBACK_MODELS, config.GEMINI_MODEL]
    key = scoring.cache_key("agent", *models, system, prompt)
    hit = cache_get(key)
    if hit:
        return schema.model_validate(hit["answer"]), hit["model"]
    with tracing.agent(agent) as run:
        for model in models:
            try:
                answer = scoring.gemini_structured(model, system, prompt, schema, thinking="low", temperature=temperature,
                                                   timeout_s=20 if scoring.is_lite(model) else 40)
            except Exception as e:  # busy, out of quota or an unusable answer: the next model may still work
                log.warning("%s didn't answer: %s", model, str(e)[:200])
                continue
            if is_good(answer):
                cache_set(key, {"answer": answer.model_dump(), "model": model})
                run.end(outputs={"model": model})
                return answer, model
            log.warning("%s gave an answer we can't use", model)
        run.end(outputs={"model": None})
    return None
