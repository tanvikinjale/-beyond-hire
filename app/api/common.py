"""Small helpers that several API files use."""
import re
from pathlib import Path

from fastapi import HTTPException

from ..models import Candidate, Opening

BEST_FIRST = (Candidate.final_score.desc().nulls_last(), Candidate.id)


def find_opening(s, oid):
    o = s.get(Opening, oid)
    if not o:
        raise HTTPException(404, "Opening not found")
    return o


def safe_name(name):
    """A file name without anything that could point to another folder."""
    return re.sub(r"[^\w.\-]", "_", Path(name or "file").name)[:120]
