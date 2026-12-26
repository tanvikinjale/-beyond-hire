"""Who may use which address of the API.

A new address makes test_every_route_is_listed fail until it's added here, so nobody can forget to decide who may use it.
"""
import re

import pytest
from fastapi.routing import iter_route_contexts

ANYONE, SIGNED_IN, HR, ADMIN = "anyone", "signed in", "HR", "HR Admin"
ROUTES = {
    "POST /api/auth/login": ANYONE,
    "POST /api/auth/forgot": ANYONE,

    "POST /api/auth/logout": SIGNED_IN,
    "GET /api/me": SIGNED_IN,
    "POST /api/me/password": SIGNED_IN,
    "GET /api/config": SIGNED_IN,
    "GET /api/openings": SIGNED_IN,
    "GET /api/openings/{oid}": SIGNED_IN,
    "GET /api/openings/{oid}/dashboard": SIGNED_IN,
    "GET /api/openings/{oid}/candidates": SIGNED_IN,
    "GET /api/openings/{oid}/export": SIGNED_IN,
    "GET /api/candidates/{cid}": SIGNED_IN,
    "PATCH /api/candidates/{cid}": SIGNED_IN,
    "GET /api/candidates/{cid}/resume": SIGNED_IN,
    "POST /api/candidates/{cid}/comments": SIGNED_IN,
    "DELETE /api/comments/{mid}": SIGNED_IN,  # interviewers: only their own, see test_hiring.py

    "POST /api/openings": HR,
    "PATCH /api/openings/{oid}": HR,
    "DELETE /api/openings/{oid}": HR,
    "GET /api/openings/{oid}/reasons": HR,
    "DELETE /api/reasons/{mid}": HR,
    "POST /api/extract-text": HR,
    "POST /api/generate-jd": HR,
    "POST /api/openings/{oid}/rank": HR,
    "GET /api/jobs/{job_id}": HR,
    "DELETE /api/candidates/{cid}": HR,
    "POST /api/candidates/{cid}/interview-kit": HR,
    "POST /api/candidates/{cid}/interview-times": HR,
    "POST /api/candidates/{cid}/debrief": HR,
    "POST /api/candidates/{cid}/email-draft": HR,
    "DELETE /api/interviews/{iid}": HR,
    "GET /api/inbox": HR,
    "POST /api/inbox/{aid}/approve": HR,
    "POST /api/inbox/{aid}/reject": HR,

    "GET /api/users": ADMIN,
    "POST /api/users": ADMIN,
    "PATCH /api/users/{uid}": ADMIN,
}
# All that someone with a temporary password can use
WITH_TEMPORARY_PASSWORD = {"POST /api/auth/login", "POST /api/auth/forgot", "POST /api/auth/logout", "GET /api/me", "POST /api/me/password"}
MAY_USE = {"Interviewer": {ANYONE, SIGNED_IN}, "HR": {ANYONE, SIGNED_IN, HR}, "HR Admin": {ANYONE, SIGNED_IN, HR, ADMIN}}


def call(client, route):
    """Use an address, with an id that doesn't exist. Being let in then usually means "not found" or "something is missing"."""
    method, path = route.split()
    return client.request(method, re.sub(r"{\w+}", "999999", path), json={} if method in ("POST", "PATCH") else None).status_code


def test_every_route_is_listed(app):
    # app.routes alone doesn't show the routes inside the files of app/api/
    routes = [route for route in iter_route_contexts(app.routes) if (route.path or "").startswith("/api/")]
    found = {f"{method} {route.path}" for route in routes for method in route.methods - {"HEAD"}}
    assert found == set(ROUTES)


def test_signed_out(browser):
    for route, who in ROUTES.items():
        assert (call(browser(), route) == 401) == (who != ANYONE), route


@pytest.mark.parametrize("role", MAY_USE)
def test_role(signed_in, role):
    client = signed_in(role)
    for route, who in ROUTES.items():
        if route != "POST /api/auth/logout":
            status = call(client, route)
            assert status not in (401, 500), route
            assert (status == 403) == (who not in MAY_USE[role]), f"{role}: {route} gave {status}"


def test_temporary_password(signed_in):
    client = signed_in("HR Admin", must_change=True)
    for route in ROUTES:
        if route != "POST /api/auth/logout":
            assert (call(client, route) == 403) == (route not in WITH_TEMPORARY_PASSWORD), route


def test_unknown_address(hr):
    assert hr.get("/api/nothing-here").status_code == 404


def test_mcp_is_off_without_a_token(browser):
    assert browser().post("/mcp", json={}).status_code == 404
