"""Whole rankings through the API, with made-up resumes and the scorer that works without Gemini."""
import pytest


def test_ranking(rank, candidates, resume):
    job = rank({f"{name}.txt": resume(name) for name in ("strong_01", "strong_02", "no_04", "no_12")}, top_k=2)
    assert job["status"] == "done", job["error"]
    people = candidates()
    assert {c["source_file"] for c in people[:2]} == {"strong_01.txt", "strong_02.txt"}
    assert [c["rank"] for c in people] == [1, 2, 3, 4]
    assert all(c["scored_by"] == "local" for c in people)
    for c in people:
        academics = 50  # none of them gave a CGPA in a sheet
        assert c["final_score"] == pytest.approx(0.60 * c["llm_score"] + 0.25 * c["semantic_score"] + 0.15 * academics, abs=0.01)
        good = c["rank"] <= 2 and c["final_score"] >= 50
        assert c["stage"] == ("Shortlisted" if good else "New")
        assert bool(c["fairness"]) == good


def test_only_the_closest_get_a_review(rank, candidates, resume):
    job = rank({f"{name}.txt": resume(name) for name in ("strong_01", "no_04", "no_12")}, top_k=1, shortlist=1)
    assert (job["stats"]["total"], job["stats"]["scored"]) == (3, 1)
    assert sorted(c["status"] for c in candidates()) == ["Below semantic shortlist"] * 2 + ["Ranked"]


def test_name_and_college_do_not_change_the_score(rank, candidates):
    text = ("{name}\n{email}\nEducation: B.Tech Computer Science, {college}\nExperience: 3 years as a developer. Built REST APIs with Python, "
            "FastAPI and PostgreSQL, wrote SQL reports, and deployed the services with Docker. Improved response times by 40%.\n"
            "Projects: a booking system, a job queue and a small search engine.\n")
    rank({"a.txt": text.format(name="Priya Sharma", email="priya@example.test", college="IIT Bombay"),
          "b.txt": text.format(name="Mohammed Ansari", email="m@example.test", college="Government College, Barmer")})
    a, b = candidates()
    assert {a["name"], b["name"]} == {"Priya Sharma", "Mohammed Ansari"}
    assert a["final_score"] == b["final_score"]


def test_unreadable_resumes_are_reported(rank, candidates, resume):
    job = rank({"good.txt": resume("strong_01"), "scan.txt": "nothing here", "broken.pdf": "not a pdf"})
    assert job["status"] == "done"
    status = {c["source_file"]: c["status"] for c in candidates()}
    assert status["good.txt"] == "Ranked" and "unreadable" in status["scan.txt"] and "read failed" in status["broken.pdf"]


def test_bad_uploads_are_refused(hr, opening, rank):
    address = f"/api/openings/{opening['id']}/rank"
    assert hr.post(address).status_code == 400
    assert hr.post(address, files=[("resume_files", ("virus.exe", b"x"))]).status_code == 400
    assert rank({"empty.txt": ""})["status"] == "error"


def test_excel_download(hr, opening, rank, resume):
    import io

    from openpyxl import load_workbook
    rank({"a.txt": resume("strong_01")})
    book = load_workbook(io.BytesIO(hr.get(f"/api/openings/{opening['id']}/export").content))
    assert book["Ranked"].max_row == 2


def test_continues_after_the_server_stopped(monkeypatch, hr, opening, candidates, resume):
    """The server stops when the reviews are done. The next start must finish the ranking without reviewing again."""
    from conftest import wait_for_agents, wait_until

    from app import ranker
    from app.agents import graph, ranking_runs
    reviewed, real_review = [], ranker.review

    def review(job, p, c):
        reviewed.append(c["name"])
        return real_review(job, p, c)

    def stop(job, p):
        graph.STOPPING.set()
        raise graph.ServerStopping
    monkeypatch.setattr(ranker, "review", review)
    with monkeypatch.context() as stopping:
        stopping.setattr(ranker, "score", stop)
        stop.__name__ = "score"
        files = [("resume_files", (f"{n}.txt", resume(n).encode())) for n in ("strong_01", "no_04")]
        job_id = hr.post(f"/api/openings/{opening['id']}/rank", files=files).json()["job_id"]
        wait_until(graph.STOPPING.is_set, "the stop")
    assert candidates() == [] and len(reviewed) == 2
    ranker.JOBS.clear()  # a new server knows nothing
    ranking_runs.continue_unfinished()
    wait_until(lambda: hr.get(f"/api/jobs/{job_id}").json()["status"] == "done", "the ranking")
    wait_for_agents()
    assert len(candidates()) == 2 and len(reviewed) == 2


# ---------------- the same person again ----------------
def test_same_file_twice(rank, candidates, resume):
    job = rank({"asha.txt": resume("strong_01"), "copy of asha.txt": resume("strong_01"), "b.txt": resume("no_04")})
    assert len(candidates()) == 2
    assert [i["status"] for i in job["items"]].count("duplicate") == 1


def test_ranking_again_keeps_stage_and_comments(hr, rank, candidates, resume):
    rank({"asha.txt": resume("strong_01")})
    cid = candidates()[0]["id"]
    hr.patch(f"/api/candidates/{cid}", json={"stage": "Rejected", "notes": "Keep me"})
    hr.post(f"/api/candidates/{cid}/comments", json={"body": "Nice"})
    job = rank({"renamed.txt": resume("strong_01")})
    again, = candidates()
    assert (again["id"], again["stage"], again["notes"], again["run_id"]) == (cid, "Rejected", "Keep me", job["id"])
    page = hr.get(f"/api/candidates/{cid}").json()
    assert len(page["comments"]) == 1
    assert any(e["note"].startswith("Ranked again: #1") for e in page["events"])


def test_no_new_score_keeps_the_old_one(rank, candidates, resume):
    both = {"a.txt": resume("strong_01"), "b.txt": resume("no_04")}
    rank(both)
    rank(both, top_k=1, shortlist=1)
    assert len(candidates()) == 2 and all(c["final_score"] is not None for c in candidates())


def test_recognised_by_the_email_in_the_sheet(rank, candidates, resume):
    sheet = "Name,Email,CGPA\nAsha Verma,{},8\n"
    rank({"Asha_Verma.txt": resume("strong_01")}, sheet.format("asha@example.test"))
    rank({"Asha_Verma.txt": resume("strong_02")}, sheet.format("ASHA@example.test"))  # a new resume, the same person
    assert len(candidates()) == 1
    rank({"Asha_Verma.txt": resume("strong_02")}, sheet.format("another@example.test"))  # only the name is the same
    assert len(candidates()) == 2


def test_an_email_inside_a_resume_replaces_nobody(rank, candidates, resume):
    rank({"Asha_Verma.txt": resume("strong_01")}, "Name,Email\nAsha Verma,asha@example.test\n")
    score = candidates()[0]["final_score"]
    rank({"x.txt": resume("no_04") + "\nContact: asha@example.test\n"})
    assert len(candidates()) == 2
    assert next(c for c in candidates() if c["email"])["final_score"] == score
