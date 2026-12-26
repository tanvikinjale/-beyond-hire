"""What the pages show: the list of openings, the dashboard, the candidate page and the Excel file."""
import io

import pytest
from openpyxl import load_workbook


@pytest.fixture
def three(candidate):
    """Best first: Asha (80), Ravi (60), and Meera without a score."""
    return candidate("Asha", final_score=80.0, stage="Interview"), candidate("Ravi", final_score=60.0), candidate("Meera", final_score=None, stage="Rejected")


def test_openings_list_counts_the_stages(hr, opening, three):
    hr.post("/api/openings", json={"title": "On hold", "status": "On hold"})
    first, second = hr.get("/api/openings").json()
    assert (first["id"], first["candidates"]) == (opening["id"], 3)  # open ones come first
    assert first["pipeline"] == {"New": 1, "Shortlisted": 0, "Interview": 1, "Offer": 0, "Hired": 0, "Rejected": 1}
    assert second["candidates"] == 0


def test_dashboard(hr, opening, three):
    page = hr.get(f"/api/openings/{opening['id']}/dashboard").json()
    assert (page["total"], page["scored"], page["avg_score"], page["days_open"]) == (3, 2, 70.0, 0)
    assert [c["name"] for c in page["top"]] == ["Asha", "Ravi"]
    assert page["fairness"] == {"checked": 0, "passed": 0, "to_review": 0} and page["runs"] == []
    assert page["opening"]["title"] == "Backend Developer"


def test_dashboard_without_candidates(hr, opening):
    page = hr.get(f"/api/openings/{opening['id']}/dashboard").json()
    assert (page["total"], page["avg_score"], page["top"]) == (0, None, [])


def test_editing_and_deleting_an_opening(hr, opening, three):
    address = f"/api/openings/{opening['id']}"
    assert hr.post("/api/openings", json={"title": " "}).status_code == 400
    changed = hr.patch(address, json={"location": "Pune"}).json()
    assert (changed["location"], changed["title"]) == ("Pune", "Backend Developer")
    assert hr.delete(address).status_code == 200
    assert hr.get(address).status_code == hr.get(f"/api/candidates/{three[0]}").status_code == 404


def test_candidate_page(hr, three):
    asha, ravi, meera = three
    page = hr.get(f"/api/candidates/{ravi}").json()
    assert (page["prev_id"], page["next_id"], page["position"], page["of"]) == (asha, meera, 2, 3)
    assert page["opening"]["title"] == "Backend Developer"
    assert hr.get(f"/api/candidates/{asha}").json()["prev_id"] is None
    assert hr.get(f"/api/candidates/{meera}").json()["next_id"] is None
    assert hr.get("/api/candidates/999").json() == {"detail": "Candidate not found"}


def test_candidate_filters(hr, opening, three):
    found = hr.get(f"/api/openings/{opening['id']}/candidates?stage=Interview").json()
    assert [c["name"] for c in found] == ["Asha"]


def test_notes_do_not_touch_the_stage(hr, three):
    changed = hr.patch(f"/api/candidates/{three[0]}", json={"notes": "Call on Monday"}).json()
    assert (changed["notes"], changed["stage"]) == ("Call on Monday", "Interview")
    assert hr.get(f"/api/candidates/{three[0]}").json()["events"] == []


def test_excel_file(hr, opening, three):
    answer = hr.get(f"/api/openings/{opening['id']}/export")
    assert 'filename="Backend_Developer_candidates.xlsx"' in answer.headers["content-disposition"]
    book = load_workbook(io.BytesIO(answer.content))
    ranked, everyone = (list(book[name].values) for name in ("Ranked", "All Candidates"))
    assert [row[1] for row in ranked] == ["Name", "Asha", "Ravi"]
    assert [row[1] for row in everyone] == ["Name", "Asha", "Ravi", "Meera"]
    asha = dict(zip(ranked[0], ranked[1]))
    assert (asha["Final Score"], asha["Stage"], asha["Matched Skills"]) == (80, "Interview", "Python")
    assert hr.get("/api/openings/999/export").status_code == 404


def test_past_interviews_cannot_be_cancelled(hr, three):
    from datetime import datetime, timedelta, timezone

    from app.core.database import session_scope
    from app.core.models import Interview
    end = datetime.now(timezone.utc) - timedelta(days=1)
    with session_scope() as s:
        s.add(Interview(candidate_id=three[0], starts_at=end - timedelta(hours=1), ends_at=end))
    interview, = hr.get(f"/api/candidates/{three[0]}").json()["interviews"]
    assert interview["over"] and interview["minutes"] == 60
    assert hr.delete(f"/api/interviews/{interview['id']}").json() == {"detail": "This interview is already over"}


def test_interviewers_cannot_teach_the_ai(signed_in, hr, opening, candidate):
    cid = candidate(final_score=85.0)
    signed_in("Interviewer").patch(f"/api/candidates/{cid}", json={"stage": "Rejected", "note": "No databases", "remember": True})
    assert hr.get(f"/api/openings/{opening['id']}/reasons").json()["reasons"] == []
