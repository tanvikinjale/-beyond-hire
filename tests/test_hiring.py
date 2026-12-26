"""Moving candidates, comments, and the inbox where HR decides on what agents suggest."""
from conftest import wait_for_agents


def history(client, cid):
    return client.get(f"/api/candidates/{cid}").json()["events"]


def pending(client, kind=None):
    wait_for_agents()
    return [a for a in client.get("/api/inbox").json()["pending"] if kind in (None, a["action_type"])]


def stage(client, cid):
    return client.get(f"/api/candidates/{cid}").json()["stage"]


# ---------------- stages ----------------
def test_moving_someone_is_logged_with_the_real_name(signed_in, candidate):
    interviewer, cid = signed_in("Interviewer"), candidate()
    assert interviewer.patch(f"/api/candidates/{cid}", json={"stage": "Offer", "note": "Great talk"}).status_code == 200
    move = history(interviewer, cid)[-1]
    assert (move["from_stage"], move["to_stage"], move["actor"], move["note"]) == ("New", "Offer", "Test Interviewer", "Great talk")
    assert interviewer.get(f"/api/candidates/{cid}").json()["comments"][0]["body"] == "Great talk"


def test_unknown_stage_is_refused(hr, candidate):
    cid = candidate()
    assert hr.patch(f"/api/candidates/{cid}", json={"stage": "Promoted"}).status_code == 400
    assert stage(hr, cid) == "New" and history(hr, cid) == []


def test_shortlisting_writes_a_kit_and_only_drafts_the_email(hr, candidate):
    cid = candidate()
    hr.patch(f"/api/candidates/{cid}", json={"stage": "Shortlisted"})
    draft, = pending(hr)
    page = hr.get(f"/api/candidates/{cid}").json()
    assert page["interview_kit"]["questions"]
    assert draft["action_type"] == "send_email" and draft["payload"]["to"] == "asha@example.test"
    assert page["emails"] == []  # nothing is sent before HR approves


def test_candidate_never_shows_server_details(hr, candidate):
    page = hr.get(f"/api/candidates/{candidate(resume_path='C:/secret/asha.pdf', resume_fingerprint='abc')}").json()
    assert page["has_resume"] and "resume_path" not in page and "resume_fingerprint" not in page


# ---------------- comments ----------------
def test_comments(hr, signed_in, candidate):
    ann, ben, cid = signed_in("Interviewer", email="ann@example.test"), signed_in("Interviewer", email="ben@example.test"), candidate()
    first, second = (ann.post(f"/api/candidates/{cid}/comments", json={"body": text}).json()["id"] for text in ("One", "Two"))
    assert ann.post(f"/api/candidates/{cid}/comments", json={"body": "  "}).status_code == 400
    assert ben.delete(f"/api/comments/{first}").status_code == 403  # someone else's
    assert ann.delete(f"/api/comments/{first}").status_code == 200
    assert hr.delete(f"/api/comments/{second}").status_code == 200


# ---------------- inbox ----------------
def suggest_offer(cid):
    from app.agents import proposals
    from app.core.database import session_scope
    from app.core.models import Candidate
    with session_scope() as s:
        return proposals.propose(s, agent="Test agent", action_type="change_stage", candidate=s.get(Candidate, cid), payload={"stage": "Offer"}).id


def test_a_suggestion_does_nothing_until_hr_approves(hr, candidate):
    cid = candidate()
    aid = suggest_offer(cid)
    assert stage(hr, cid) == "New"
    assert hr.post(f"/api/inbox/{aid}/approve", json={}).json()["status"] == "done"
    assert stage(hr, cid) == "Offer"
    move = history(hr, cid)[-1]
    assert move["actor"] == "Test agent" and "Approved by Test HR" in move["note"]
    assert hr.post(f"/api/inbox/{aid}/approve", json={}).status_code == 409  # only once


def test_rejecting_a_suggestion_changes_nothing(hr, candidate):
    cid = candidate()
    aid = suggest_offer(cid)
    answer = hr.post(f"/api/inbox/{aid}/reject", json={"reason": "Too early"}).json()
    assert (answer["status"], answer["note"], answer["decided_by"]) == ("rejected", "Too early", "Test HR")
    assert stage(hr, cid) == "New" and pending(hr) == []


def test_hr_can_edit_a_suggestion_first(hr, candidate):
    cid = candidate()
    aid = suggest_offer(cid)
    assert hr.post(f"/api/inbox/{aid}/approve", json={"payload": {"stage": "Promoted"}}).status_code == 400
    assert "Edited" in hr.post(f"/api/inbox/{aid}/approve", json={"payload": {"stage": "Hired"}}).json()["note"]
    assert stage(hr, cid) == "Hired"


def test_an_outdated_email_is_not_sent(hr, candidate):
    cid = candidate()
    hr.patch(f"/api/candidates/{cid}", json={"stage": "Shortlisted"})
    invite, = pending(hr, "send_email")
    hr.patch(f"/api/candidates/{cid}", json={"stage": "Offer"})
    assert hr.post(f"/api/inbox/{invite['id']}/approve", json={}).json()["status"] == "failed"
    assert hr.get(f"/api/candidates/{cid}").json()["emails"] == []


def test_booking_an_interview(hr, signed_in, opening, candidate):
    signed_in("Interviewer")
    hr.patch(f"/api/openings/{opening['id']}", json={"interviewers": "Test Interviewer"})
    cid = candidate()
    hr.patch(f"/api/candidates/{cid}", json={"stage": "Interview"})
    times, = pending(hr, "schedule_interview")
    assert len(times["payload"]["slots"]) == 3
    assert hr.get(f"/api/candidates/{cid}").json()["interviews"] == []  # nothing is booked yet

    assert hr.post(f"/api/inbox/{times['id']}/approve", json={}).json()["status"] == "done"
    interview, = hr.get(f"/api/candidates/{cid}").json()["interviews"]
    assert interview["interviewers"] == ["Test Interviewer"]
    confirmation, = pending(hr, "send_email")
    assert confirmation["payload"]["kind"] == "interview_confirmation"

    assert hr.delete(f"/api/interviews/{interview['id']}").status_code == 200
    assert hr.get(f"/api/candidates/{cid}").json()["interviews"] == []


# ---------------- learning from HR ----------------
def test_reasons_about_who_someone_is_are_refused(hr, opening, candidate):
    cid = candidate(final_score=85.0)
    reject = {"stage": "Rejected", "remember": True}
    assert hr.patch(f"/api/candidates/{cid}", json={**reject, "note": "She is married"}).status_code == 400
    assert stage(hr, cid) == "New"
    assert hr.patch(f"/api/candidates/{cid}", json={**reject, "note": "No experience with large databases"}).status_code == 200
    reasons = hr.get(f"/api/openings/{opening['id']}/reasons").json()["reasons"]
    assert [r["reason"] for r in reasons] == ["No experience with large databases"]
