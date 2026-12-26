"""The rules on their own, without the web."""
import re

import pytest
from conftest import ROOT


def test_services_do_not_know_about_the_web():
    for file in (ROOT / "app" / "services").glob("*.py"):
        assert not re.search(r"^\s*(?:from|import) (?:fastapi|starlette)|HTTPException", file.read_text(encoding="utf-8"), re.M), file.name


def test_a_refused_move_changes_nothing(candidate):
    from app.core.database import session_scope
    from app.services import candidates, errors
    cid, someone = candidate(final_score=85.0), {"id": 1, "name": "Test HR", "role": "HR"}
    for stage, note in (("Promoted", ""), ("Rejected", "She is married")):
        with pytest.raises(errors.Refused), session_scope() as s:
            candidates.change_stage(s, candidates.find(s, cid), stage, someone, note, remember=True)
    with session_scope() as s:
        page = candidates.page(s, cid)
    assert page["stage"] == "New" and page["events"] == page["comments"] == []
