"""Signing in, passwords and accounts."""
from conftest import PASSWORD


def sign_in(client, email, password=PASSWORD):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def test_sign_in_and_out(browser, person):
    person("HR", email="asha@example.test")
    client = browser()
    answer = sign_in(client, " Asha@Example.test ")
    assert answer.status_code == 200
    assert "password" not in answer.text  # not even the scrambled one
    cookie = answer.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    assert client.get("/api/me").json()["email"] == "asha@example.test"

    token = client.cookies["bh_session"]
    client.post("/api/auth/logout")
    client.cookies.set("bh_session", token)  # someone who copied the cookie is signed out too
    assert client.get("/api/me").status_code == 401


def test_wrong_password_and_unknown_email_look_the_same(browser, person):
    person("HR", email="asha@example.test")
    wrong, unknown = sign_in(browser(), "asha@example.test", "not-the-password"), sign_in(browser(), "nobody@example.test")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_too_many_wrong_passwords_lock_the_account(browser, person):
    person("HR", email="asha@example.test")
    for _ in range(8):
        assert sign_in(browser(), "asha@example.test", "wrong").status_code == 401
    assert sign_in(browser(), "asha@example.test").status_code == 429  # now even the right one


def test_expired_session(signed_in):
    from sqlalchemy import update

    from app.core.database import session_scope
    from app.core.models import UserSession
    client = signed_in("HR")
    with session_scope() as s:
        s.execute(update(UserSession).values(expires_at="2020-01-01T00:00:00+00:00"))
    assert client.get("/api/me").status_code == 401


def test_changing_the_password_signs_out_other_browsers(browser, signed_in):
    here, there = signed_in("HR"), browser()
    sign_in(there, "hr@example.test")
    assert here.post("/api/me/password", json={"current": "wrong", "new": "another-password"}).status_code == 400
    assert here.post("/api/me/password", json={"current": PASSWORD, "new": "short"}).status_code == 400
    assert here.post("/api/me/password", json={"current": PASSWORD, "new": "another-password"}).status_code == 200
    assert here.get("/api/me").status_code == 200
    assert there.get("/api/me").status_code == 401
    assert sign_in(browser(), "hr@example.test").status_code == 401
    assert sign_in(browser(), "hr@example.test", "another-password").status_code == 200


def test_new_person_must_choose_their_own_password(browser, signed_in):
    admin = signed_in("HR Admin")
    new = {"name": "Ravi", "email": "ravi@example.test", "role": "HR", "password": "temporary-one"}
    assert admin.post("/api/users", json=new).status_code == 200
    assert admin.post("/api/users", json=new).status_code == 400  # the address is taken

    ravi = browser()
    sign_in(ravi, "ravi@example.test", "temporary-one")
    assert ravi.get("/api/openings").status_code == 403
    assert ravi.post("/api/me/password", json={"current": "temporary-one", "new": "chosen-by-ravi"}).status_code == 200
    assert ravi.get("/api/openings").status_code == 200


def test_forgotten_password(browser, person, signed_in):
    admin, asha = signed_in("HR Admin"), person("HR", email="asha@example.test")

    def waiting():
        return [u["email"] for u in admin.get("/api/users").json() if u["reset_requested_at"]]
    known = browser().post("/api/auth/forgot", json={"email": "asha@example.test"})
    unknown = browser().post("/api/auth/forgot", json={"email": "nobody@example.test"})
    assert known.status_code == unknown.status_code == 200 and known.json() == unknown.json()  # doesn't tell who has an account
    assert waiting() == ["asha@example.test"]

    for _ in range(8):
        sign_in(browser(), "asha@example.test", "guess")
    assert admin.patch(f"/api/users/{asha['id']}", json={"password": "temporary-one"}).status_code == 200
    assert waiting() == []
    answer = sign_in(browser(), "asha@example.test", "temporary-one")  # the wrong guesses don't block the new password
    assert answer.status_code == 200 and answer.json()["user"]["must_change"]


def test_too_many_reset_requests(browser):
    answers = [browser().post("/api/auth/forgot", json={"email": "asha@example.test"}).status_code for _ in range(4)]
    assert answers == [200, 200, 200, 429]


def test_deactivated_person_is_signed_out(browser, signed_in):
    admin, hr = signed_in("HR Admin"), signed_in("HR")
    assert admin.patch(f"/api/users/{hr.get('/api/me').json()['id']}", json={"active": False}).status_code == 200
    assert hr.get("/api/me").status_code == 401
    assert sign_in(browser(), "hr@example.test").status_code == 401


def test_admins_cannot_lock_themselves_out(signed_in):
    admin = signed_in("HR Admin")
    me = f"/api/users/{admin.get('/api/me').json()['id']}"
    assert admin.patch(me, json={"role": "HR"}).status_code == 400
    assert admin.patch(me, json={"active": False}).status_code == 400
    assert admin.get("/api/users").status_code == 200
