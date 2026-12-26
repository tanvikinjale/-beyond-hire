"""What every test needs: a database of its own, made-up people, and ways to sign in and rank.

The tests never touch your real data. They delete and rebuild the database beyond_hire_test, keep files in a temporary
folder, and turn off Gemini, LangSmith and the storage bucket. Set TEST_DATABASE_URL to use another local Postgres.
"""
import logging
import os
import shutil
import tempfile
import time
from pathlib import Path

import psycopg
import pytest
from psycopg import sql
from sqlalchemy.engine import make_url

ROOT = Path(__file__).parent.parent
TEST_URL = os.getenv("TEST_DATABASE_URL") or "postgresql://beyond:beyond@127.0.0.1:5433/beyond_hire_test"
FILES = tempfile.mkdtemp(prefix="beyond_hire_test_")

# Set before the app is imported, because it reads its settings then. These win over the ones in .env.
os.environ.update(DATABASE_URL=TEST_URL, DATA_DIR=FILES, GEMINI_API_KEY="", LANGSMITH_API_KEY="", LANGSMITH_TRACING="false",
                  LANGCHAIN_TRACING_V2="false", RESUME_BUCKET="", MCP_TOKEN="", COOKIE_SECURE="0", ADMIN_EMAIL="", ADMIN_PASSWORD="",
                  W_LLM="0.60", W_EMBED="0.25", W_ACADEMIC="0.15", FAIRNESS_GAP="10", TIMEZONE="Asia/Kolkata")

PASSWORD = "made-up-password"  # of every person in the tests
JD = (ROOT / "eval" / "job.txt").read_text(encoding="utf-8")
SKILLS = "Python, SQL, FastAPI, PostgreSQL, Docker"


def new_database():
    """Start from an empty database, built by the migrations. So every test run also tests those."""
    url = make_url(TEST_URL)
    if url.host not in ("127.0.0.1", "localhost") or not (url.database or "").endswith("_test"):
        pytest.exit("The tests delete their database first, so it must be on this computer with a name ending in _test.", 2)
    try:
        server = psycopg.connect(url.set(drivername="postgresql", database="postgres").render_as_string(hide_password=False),
                                 autocommit=True, connect_timeout=5)
    except psycopg.OperationalError as e:
        pytest.exit(f"Can't connect to Postgres. Is it running? (docker compose up -d db)\n{e}", 2)
    with server:
        name = sql.Identifier(url.database)
        server.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(name))
        server.execute(sql.SQL("CREATE DATABASE {}").format(name))
    from alembic import command
    from alembic.config import Config
    command.upgrade(Config(str(ROOT / "alembic.ini")), "head")


@pytest.fixture(scope="session")
def app():
    """The real app, started once for all tests."""
    new_database()
    logging.getLogger("alembic").setLevel(logging.WARNING)
    from fastapi.testclient import TestClient

    from app import main
    from app.core import config, passwords
    assert not config.gemini_enabled() and config.DATABASE_URL.endswith("_test")
    passwords.PBKDF2_ITER = 1000  # real passwords are slow to check on purpose, which would only slow the tests down
    with TestClient(main.app):  # "with" runs what happens when the server starts and stops
        yield main.app
    from app.core.database import get_engine
    get_engine().dispose()
    shutil.rmtree(FILES, ignore_errors=True)


def wait_until(ready, what, seconds=30):
    end = time.monotonic() + seconds
    while not ready():
        assert time.monotonic() < end, f"Waited {seconds} seconds for {what}"
        time.sleep(0.02)


def wait_for_agents():
    """Interview kits and email drafts are written in the background. Wait until none is being written."""
    from app.agents import interview_kit, outreach
    wait_until(lambda: not interview_kit._writing and not outreach._writing, "the agents")


@pytest.fixture(autouse=True)
def clean(app):
    """Every test starts without data, so they can run in any order."""
    from sqlalchemy import text

    from app.core.database import session_scope
    from app.core.models import Base
    from app.ranking import graph, ranker
    from app.services import throttle
    with session_scope() as s:
        s.execute(text(f"TRUNCATE {', '.join(Base.metadata.tables)} RESTART IDENTITY CASCADE"))
    throttle._fails.clear()
    ranker.JOBS.clear()
    graph.STOPPING.clear()
    yield
    wait_for_agents()  # so that they can't write into the next test


@pytest.fixture
def browser(app):
    """browser() is a new browser in which nobody is signed in."""
    from fastapi.testclient import TestClient
    return lambda: TestClient(app)


@pytest.fixture
def person(app):
    """person("HR") adds someone with that role and returns their account."""
    from app.services import accounts

    def add(role, email=None, must_change=False):
        name = role.replace(" ", "").lower()
        return accounts.create_user(f"Test {role}", email or f"{name}@example.test", role, PASSWORD, must_change=must_change)
    return add


@pytest.fixture
def signed_in(browser, person):
    """signed_in("HR") adds someone with that role and returns the browser they're signed in to."""
    def start(role, **details):
        client = browser()
        answer = client.post("/api/auth/login", json={"email": person(role, **details)["email"], "password": PASSWORD})
        assert answer.status_code == 200, answer.text
        return client
    return start


@pytest.fixture
def hr(signed_in):
    return signed_in("HR")


@pytest.fixture
def opening(hr):
    return hr.post("/api/openings", json={"title": "Backend Developer", "description": JD, "skills": SKILLS}).json()


@pytest.fixture
def candidate(opening):
    """candidate("Asha Verma", stage="Interview") adds someone to the opening and returns their id."""
    from app.core.database import now, session_scope
    from app.core.models import Candidate

    def add(name="Asha Verma", **details):
        with session_scope() as s:
            c = Candidate(**{"opening_id": opening["id"], "name": name, "email": "asha@example.test", "stage": "New", "final_score": 60.0,
                             "llm_score": 60.0, "matched_skills": ["Python"], "missing_skills": ["Docker"], "created_at": now(), **details})
            s.add(c)
            s.flush()
            return c.id
    return add


@pytest.fixture
def rank(hr, opening):
    """rank({"asha.txt": text}, sheet="Name,Email...") does a whole ranking and returns the finished job."""
    def run(resumes=None, sheet=None, **settings):
        uploads = [("resume_files", (name, text.encode())) for name, text in (resumes or {}).items()]
        uploads += [("sheet_files", ("people.csv", sheet.encode()))] if sheet else []
        started = hr.post(f"/api/openings/{opening['id']}/rank", files=uploads, data={"speed": "fast", **settings})
        assert started.status_code == 200, started.text
        address = f"/api/jobs/{started.json()['job_id']}"
        wait_until(lambda: hr.get(address).json()["status"] != "running", "the ranking")
        wait_for_agents()
        return hr.get(address).json()
    return run


@pytest.fixture
def candidates(hr, opening):
    """candidates() is everyone in the opening, best first."""
    return lambda: hr.get(f"/api/openings/{opening['id']}/candidates").json()


@pytest.fixture
def resume():
    """resume("strong_01") is the text of a made-up resume from the evaluation."""
    return lambda name: (ROOT / "eval" / "synthetic_resumes" / f"{name}.txt").read_text(encoding="utf-8")
