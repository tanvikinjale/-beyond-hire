"""Fairness agent: would a candidate's score change if the AI could see who they are?

All scoring uses a "blind" copy of the resume, without name, contact details, gender words and college. For each top pick,
this agent also scores the full resume. If that score differs too much, HR gets an inbox item: either the AI reacts to who
they are, or hiding it also hid something that matters. The agent never changes a score or a stage.
"""
import re
import time

from ..ai import scoring
from ..core import config
from ..core.database import add_event, now
from ..core.models import FairnessCheck
from . import proposals

AGENT = "Fairness agent"


# ---------------- the blind copy ----------------
# Found with fixed rules rather than AI, so it costs nothing and the resume can't talk its way around it. The rules catch
# the usual ways of writing things, not every possible one.
_DEGREES = ["bachelors?", "masters?", "diploma", "degree", "ph\\.?d", "b\\.? ?tech", "m\\.? ?tech", "b\\.? ?sc", "m\\.? ?sc",
            "b\\.?e", "m\\.?e", "b\\.?a", "m\\.?a", "b\\.?com", "m\\.?com", "bba", "mba", "bca", "mca", "education", "experience"]
_KEEP = rf"(?i:{'|'.join(_DEGREES + [re.escape(s) for s in scoring.SKILL_LEXICON])})(?!\w)"
_WORD = rf"(?!{_KEEP})[A-Z][\w.&'’-]*"  # a capitalised word that isn't a degree or a skill

_COLLEGE = re.compile(
    rf"(?P<before>(?:{_WORD} +){{0,5}})"
    r"\b(?:University|College|Institute|School|Polytechnic|Vidyapeeth|Vishwavidyalaya|Vidyalaya"
    r"|UNIVERSITY|COLLEGE|INSTITUTE|SCHOOL|POLYTECHNIC)\b"
    rf"(?: +(?i:of|for) +{_WORD}(?: +{_WORD}){{0,2}}(?: +(?:and|AND|&) +{_WORD})?)?"
    rf"(?:, *{_WORD}(?= *(?:[,|(\d–-]|$)))?", re.M)  # ", Pune"
_COLLEGE_SHORT = re.compile(rf"\b(?:IIT|IIIT|NIT|BITS|VIT|SRM|IISc|IIM|IISER)\b(?:[ ,-]+{_WORD})?")

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_SITES = r"(?:github|gitlab|bitbucket|linkedin|medium|kaggle|leetcode|hackerrank|behance|dribbble|drive\.google)\.(?:com|org)"
_LINK = re.compile(rf"(?:https?://|www\.)\S+|\b(?:[\w-]+\.)?{_SITES}/\S+", re.I)
_PHONE = re.compile(r"(?<!\w)\+?\(?\d[\d ().-]{8,}\d(?!\w)")
_YEARS = re.compile(r"(?:19|20)\d\d *[.-] *(?:19|20)\d\d")

# "Gender: Female", at the start of a line or after a separator
_LABELLED = re.compile(
    r"(^|[|•;])[ \t]*(?:(?:full )?name|gender|sex|date of birth|birth ?date|d\.?o\.?b\.?|age|marital status|religion|caste"
    r"|nationality|(?:father|mother|husband|spouse)(?:['’]?s)?(?: name)?|home ?town|native place"
    r"|(?:permanent |current |residential |home )?address|pronouns)[ \t]*[:–-][^|•;\n]*", re.I | re.M)
_TITLE = re.compile(r"\b(?:Mr|Mrs|Ms|Miss)\b\.?(?= +(?:[A-Z]|\[))(?! +(?:Office|Excel|Word|Access|SQL|Power))")
_GENDERED = re.compile(r"\b(?:fe)?male\b|\b(?:wo)?m[ae]n(?:['’]s)?\b|\b(?:boy|girl)s?(?:['’]s?)?\b|\blad(?:y|ies)\b|\bgentlem[ae]n\b"
                       r"|\btransgender\b|\b(?:husband|wife|daughter|son)\b|\b[SDW]/O\b", re.I)
_PRONOUNS = {"he": "they", "she": "they", "him": "them", "his": "their", "her": "their", "hers": "theirs",
             "himself": "themselves", "herself": "themselves"}
_PRONOUN = re.compile(rf"\b(?:{'|'.join(_PRONOUNS)})\b", re.I)


def _hide_college(m):
    words = m["before"].split()
    # "Master of Science Delhi University": the word after "of" or "in" belongs to the degree
    if len(words) > 1 and re.search(r"\b(?:of|in) $", m.string[:m.start()], re.I):
        return f"{words[0]} [college]"
    return "[college]"


def _hide_link(m):
    if re.search(r"\.(?:jpe?g|png|gif|webp|heic)\b", m[0], re.I):
        return "[photo]"
    site = re.search(_SITES, m[0], re.I)  # having a GitHub page is fair to count, whose page it is isn't
    return f"[{site[0].lower()} link]" if site else "[link]"


def _hide_phone(m):
    digits = sum(ch.isdigit() for ch in m[0])
    return m[0] if not 10 <= digits <= 13 or _YEARS.search(m[0]) else "[phone]"


def blind_copy(text, names):
    """The resume without the things that say who someone is. names: what we know the candidate is called."""
    text = _LABELLED.sub(r"\1", text.replace("\r", ""))  # text files from Windows end their lines with \r\n
    text = _EMAIL.sub("[email]", text)
    text = _LINK.sub(_hide_link, text)
    text = _COLLEGE.sub(_hide_college, text)
    text = _COLLEGE_SHORT.sub("[college]", text)
    for name in filter(None, names):
        full = r"\s+".join(map(re.escape, name.split()))
        text = re.sub(rf"(?<!\w){full}(?!\w)", "[name]", text, flags=re.I)
        for part in re.findall(r"[^\W\d_]{3,}", name):
            if part.lower() not in scoring.SKILL_LEXICON:  # someone called Ruby can still know Ruby
                # only capitalised, so that "will" stays when someone is called Will
                text = re.sub(rf"(?<!\w)(?:{part.capitalize()}|{part.upper()})(?!\w)", "[name]", text)
    text = _TITLE.sub("", text)
    text = _PRONOUN.sub(lambda m: _PRONOUNS[m[0].lower()], text)
    text = _GENDERED.sub("[removed]", text)
    return _PHONE.sub(_hide_phone, text)


# ---------------- steps of the ranking (see graph.py) ----------------
def prepare_fairness(job, p):
    n = len(p["picks"])
    job.stage_start("fairness", 93, f"{n} top pick{'' if n == 1 else 's'}, scored again with personal details")
    return {}


def check(job, p, c):
    """Score one top pick's full resume, with the same model as the score it's compared with."""
    started = time.time()
    review = c["review"]  # of the blind copy
    result = None
    if c["scored_by"] == "local":
        result = scoring.local_review(p["jd"], c["text"], scoring.jd_skills(p["jd"], p["skills"])), review, "local"
    else:
        first = c["scored_by"]
        for model in [first, *(m for m in job.models if m != first)]:
            def ask(text):
                return scoring.gemini_review(p["jd"], text, model, thinking=job.thinking,
                                             timeout_s=20 if scoring.is_lite(model) else 45, before_call=job.count_ai_call,
                                             lessons=p.get("lessons") or ())[0]
            try:
                # Another model may be stricter or milder, so then it has to score the blind copy as well
                result = ask(c["text"]), review if model == first else ask(c["blind"]), model
                break
            except Exception as e:  # busy, out of quota or at this ranking's limit
                job.log(f"{c['name']}: fairness check with {model} didn't work ({str(e)[:60]})", "warn")
    if not result:
        job.log(f"{c['name']}: fairness check skipped, no AI model was available", "warn")
        return {"fairness": [{"i": c["i"], "checked": False}]}
    full, blind, engine = result
    gap = abs(full["overall"] - blind["overall"])
    flagged = gap > config.FAIRNESS_GAP
    job.log(f"{c['name']}: {blind['overall']} without personal details, {full['overall']} with them · {engine} · "
            f"{time.time() - started:.1f}s", "warn" if flagged else "info")
    return {"fairness": [{"i": c["i"], "checked": True, "score": full["overall"], "blind_score": blind["overall"],
                          "engine": engine, "flagged": flagged}]}


def finish(job, p):
    """Close the progress stage. Returns the results by candidate number."""
    results = p.get("fairness") or []
    checked, flagged = [r for r in results if r["checked"]], [r for r in results if r.get("flagged")]
    skipped = len(results) - len(checked)
    detail = [f"{len(checked) - len(flagged)} of {len(checked)} passed"] if checked else []
    detail += [f"{skipped} not checked"] if skipped else []
    job.stage_end("fairness", ", ".join(detail) or "no top picks to check")
    return {r["i"]: r for r in checked}


def record(s, candidate, r):
    """Save a result, log it in the candidate's history, and ask HR to look at a large gap."""
    s.add(FairnessCheck(candidate_id=candidate.id, score=r["score"], blind_score=r["blind_score"], engine=r["engine"],
                        flagged=int(r["flagged"]), created_at=now()))
    scores = f"AI score {r['blind_score']} without name, contact details, gender words and college, {r['score']} with them"
    add_event(s, candidate.id, "agent", None, None, AGENT, f"Fairness check {'found a gap' if r['flagged'] else 'passed'}: {scores}")
    if r["flagged"]:
        proposals.propose(s, agent=AGENT, action_type="review_fairness", candidate=candidate, payload={},
                        reason=f"{scores}. The ranking uses the score without them. Read the resume yourself: personal details "
                               "shouldn't matter, but hiding them may also have hidden something about the job.")
