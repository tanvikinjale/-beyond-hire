"""Accounts: who there is, what their role allows, and their passwords. Being signed in is in sessions.py."""
import os

from sqlalchemy import func, select

from ..core import passwords
from ..core.database import now, session_scope
from ..core.models import User
from . import sessions, throttle
from .errors import NotFound, Refused

ADMIN = "HR Admin"  # everything HR can do, plus managing accounts
ROLES = (ADMIN, "HR", "Interviewer")


def is_hr(u):
    return u["role"] in (ADMIN, "HR")


def check_password_rules(pw: str):
    if len(pw or "") < 8:
        raise Refused("Password must be at least 8 characters")


# ---------------- accounts ----------------
def public_user(u):
    return {k: u[k] for k in ("id", "name", "email", "role", "active", "must_change", "created_at", "last_login", "reset_requested_at")} if u else None


def get_user_by_email(email):
    with session_scope() as s:
        u = s.scalar(select(User).where(func.lower(User.email) == email.strip().lower()))
        return u.to_dict() if u else None


def create_user(name, email, role, password, must_change=True):
    if role not in ROLES:
        raise Refused("Role must be HR Admin, HR or Interviewer")
    if not name.strip() or "@" not in email:
        raise Refused("Name and a valid email are required")
    check_password_rules(password)
    if get_user_by_email(email):
        raise Refused("A user with that email already exists")
    with session_scope() as s:
        u = User(name=name.strip(), email=email.strip().lower(), role=role, password_hash=passwords.hash_password(password),
                 must_change=1 if must_change else 0, created_at=now())
        s.add(u)
        s.flush()  # sends the INSERT now, so the new id is available
        return u.to_dict()


def bootstrap_admin():
    """Create the first HR admin from ADMIN_EMAIL / ADMIN_PASSWORD if there are no users yet."""
    with session_scope() as s:
        if s.scalar(select(User.id).limit(1)) is not None:
            return
    email, pw = os.getenv("ADMIN_EMAIL", "").strip(), os.getenv("ADMIN_PASSWORD", "")
    if email and pw:
        create_user(os.getenv("ADMIN_NAME", "HR Admin"), email, ADMIN, pw, must_change=False)
        print(f"[auth] Created first HR admin: {email}")
    else:
        print("[auth] No users exist. Set ADMIN_EMAIL and ADMIN_PASSWORD, or run: python -m app.cli.create_user")


def change(s, uid, by, *, name=None, role=None, active=None, password=None):
    """Changes made by an HR Admin. What isn't given stays as it is. A new password is temporary: they must choose their own when they sign in."""
    target = s.get(User, uid)
    if not target:
        raise NotFound("User not found")
    demoting_self = uid == by["id"] and ((role and role != ADMIN) or active is False)
    if demoting_self:
        raise Refused("You can't remove your own admin access. Ask another HR Admin.")
    if role is not None:
        if role not in ROLES:
            raise Refused("Role must be HR Admin, HR or Interviewer")
        target.role = role
    if name is not None and name.strip():
        target.name = name.strip()
    if active is not None:
        target.active = 1 if active else 0
        if not active:
            sessions.end_all(s, uid)
    if password:
        check_password_rules(password)
        target.password_hash, target.must_change = passwords.hash_password(password), 1
        target.reset_requested_at = None
        throttle.clear("acct|" + target.email)  # failed sign-ins must not block the new password
        sessions.end_all(s, uid)
    s.flush()
    return target


# ---------------- passwords ----------------
def request_reset(email):
    """Show the HR Admins on the Team page that this person needs a new password. Nothing about the account changes."""
    with session_scope() as s:
        u = s.scalar(select(User).where(func.lower(User.email) == email.strip().lower()))
        if u and u.active:
            u.reset_requested_at = now()


def set_password(user_id, password):
    check_password_rules(password)
    with session_scope() as s:
        u = s.get(User, user_id)
        u.password_hash, u.must_change, u.reset_requested_at = passwords.hash_password(password), 0, None
        sessions.end_all(s, user_id)


def change_own_password(user, current, new, token):
    """token: of the browser they're using, which stays signed in. The others are signed out."""
    if not passwords.verify_password(current, user["password_hash"]):
        raise Refused("Current password is incorrect")
    check_password_rules(new)
    with session_scope() as s:
        u = s.get(User, user["id"])
        u.password_hash, u.must_change = passwords.hash_password(new), 0
        sessions.end_all(s, u.id, except_token=token)
