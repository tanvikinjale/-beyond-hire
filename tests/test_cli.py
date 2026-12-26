"""The commands for the terminal."""
import pytest
from conftest import PASSWORD


@pytest.fixture
def answers(monkeypatch):
    """answers("Asha", "asha@example.test", password="...") is what someone types."""
    def type_in(*lines, password):
        typed = iter(lines)
        monkeypatch.setattr("builtins.input", lambda question: next(typed))
        monkeypatch.setattr("getpass.getpass", lambda question: password)
    return type_in


def sign_in(browser, password):
    return browser().post("/api/auth/login", json={"email": "asha@example.test", "password": password}).json()


def test_create_user_and_reset_password(browser, answers):
    from app.cli import create_user, reset_password
    answers("Asha", "asha@example.test", "", password="short")
    with pytest.raises(SystemExit, match="at least 8"):
        create_user.main()
    answers("Asha", "asha@example.test", "", password=PASSWORD)
    create_user.main()
    user = sign_in(browser, PASSWORD)["user"]
    assert (user["role"], user["must_change"]) == ("HR Admin", 0)

    answers("asha@example.test", password="another-password")
    reset_password.main()
    assert "user" in sign_in(browser, "another-password") and "user" not in sign_in(browser, PASSWORD)
