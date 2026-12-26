"""User accounts, password hashing and cookie sessions."""
import hashlib
import hmac
import os
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request
from sqlalchemy import delete, func, select

from . import config, mailer
from .database import now, session_scope
from .models import PasswordReset, User, UserSession

COOKIE = "bh_session"
SESSION_DAYS = 14
RESET_MINUTES = 60
ADMIN = "HR Admin"  # everything HR can do, plus managing accounts
ROLES = (ADMIN, "HR", "Interviewer")
PBKDF2_ITER = 260_000


# ---------------- passwords ----------------
def hash_password(pw: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), PBKDF2_ITER)
    return f"pbkdf2_sha256${PBKDF2_ITER}${salt}${dk.hex()}"


def verify_password(pw: str, stored: str) -> bool:
    try:
        _, it, salt, h = stored.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), int(it))
        return hmac.compare_digest(dk.hex(), h)
    except Exception:
        return False


def check_password_rules(pw: str):
    if len(pw or "") < 8:
        raise HTTPException(400, "Password must be at least 8 characters")


# ---------------- users ----------------
def public_user(u):
    return {k: u[k] for k in ("id", "name", "email", "role", "active", "must_change", "created_at", "last_login")} if u else None


def get_user_by_email(email):
    with session_scope() as s:
        u = s.scalar(select(User).where(func.lower(User.email) == email.strip().lower()))
        return u.to_dict() if u else None


def create_user(name, email, role, password, must_change=True):
    if role not in ROLES:
        raise HTTPException(400, "Role must be HR Admin, HR or Interviewer")
    if not name.strip() or "@" not in email:
        raise HTTPException(400, "Name and a valid email are required")
    check_password_rules(password)
    if get_user_by_email(email):
        raise HTTPException(400, "A user with that email already exists")
    with session_scope() as s:
        u = User(name=name.strip(), email=email.strip().lower(), role=role, password_hash=hash_password(password),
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
        print("[auth] No users exist. Set ADMIN_EMAIL and ADMIN_PASSWORD, or run: python -m app.create_user")


# ---------------- sessions ----------------
def _th(token):
    return hashlib.sha256(token.encode()).hexdigest()


def new_session(user_id):
    token = secrets.token_urlsafe(32)
    exp = datetime.now(timezone.utc) + timedelta(days=SESSION_DAYS)
    with session_scope() as s:
        s.add(UserSession(token_hash=_th(token), user_id=user_id, created_at=now(),
                          expires_at=exp.isoformat(timespec="seconds")))
        s.get(User, user_id).last_login = now()
    return token


def end_session(token):
    if token:
        with session_scope() as s:
            s.execute(delete(UserSession).where(UserSession.token_hash == _th(token)))


def end_user_sessions(s, user_id, except_token=None):
    """Sign this person out everywhere, and cancel any password reset links they were sent."""
    s.execute(delete(PasswordReset).where(PasswordReset.user_id == user_id))
    stmt = delete(UserSession).where(UserSession.user_id == user_id)
    if except_token:
        stmt = stmt.where(UserSession.token_hash != _th(except_token))
    s.execute(stmt)


# ---------------- forgotten passwords ----------------
def can_send_resets():
    """With no email service, a local copy of the app prints the link in its terminal. A deployed one never does."""
    return mailer.enabled() or not config.COOKIE_SECURE


def send_reset(email):
    """Email a one-time link, if this is someone's account. Runs after the answer is sent, so its speed reveals nothing."""
    u = get_user_by_email(email)
    if not u or not u["active"]:
        return
    token = secrets.token_urlsafe(32)
    exp = datetime.now(timezone.utc) + timedelta(minutes=RESET_MINUTES)
    with session_scope() as s:
        s.execute(delete(PasswordReset).where(PasswordReset.expires_at < now()))
        s.add(PasswordReset(token_hash=_th(token), user_id=u["id"], expires_at=exp.isoformat(timespec="seconds")))
    # After the #, so the browser never sends the secret to a server where it could end up in a log
    link = f"{config.APP_URL}/reset-password#{token}"
    if not mailer.enabled():
        print(f"[auth] No email service is set up. Password reset link: {link}", flush=True)
        return
    try:
        mailer.send(u["email"], "Reset your Beyond Hire password",
                    f"Hello {u['name']},\n\nOpen this link to choose a new password:\n{link}\n\n"
                    f"It works once, for {RESET_MINUTES} minutes. If you didn't ask for it, ignore this email: "
                    "your password stays the same.\n\nBeyond Hire")
    except OSError as e:
        print(f"[auth] Could not send a password reset email: {e}", flush=True)


def reset_password(token, password):
    check_password_rules(password)
    with session_scope() as s:
        # Deleting the link while reading it means it can't be used twice, even by two requests at once
        user_id = s.scalar(delete(PasswordReset).where(PasswordReset.token_hash == _th(token), PasswordReset.expires_at > now())
                           .returning(PasswordReset.user_id))
        u = s.get(User, user_id) if user_id else None
        if not u or not u.active:
            raise HTTPException(400, "This link has expired or was already used. Ask for a new one.")
        u.password_hash, u.must_change = hash_password(password), 0
        end_user_sessions(s, u.id)
        email = u.email
    throttle_clear("acct|" + email)


def user_from_request(request: Request):
    token = request.cookies.get(COOKIE)
    if not token:
        return None
    with session_scope() as s:
        row = s.execute(select(User, UserSession.expires_at).join(UserSession, UserSession.user_id == User.id)
                        .where(UserSession.token_hash == _th(token))).first()
    if not row or not row.User.active or row.expires_at < now():
        return None
    return row.User.to_dict()


def current_user(request: Request):
    u = getattr(request.state, "user", None)
    if not u:
        raise HTTPException(401, "Please sign in")
    return u


def is_hr(u):
    return u["role"] in (ADMIN, "HR")


def require_hr(request: Request):
    u = current_user(request)
    if not is_hr(u):
        raise HTTPException(403, "Only HR can do this")
    return u


def require_admin(request: Request):
    u = current_user(request)
    if u["role"] != ADMIN:
        raise HTTPException(403, "Only an HR Admin can do this")
    return u


# ---------------- throttling of sign-ins and reset emails ----------------
_fails = {}
_fail_lock = threading.Lock()
MAX_FAILS, WINDOW = 8, 15 * 60


def throttle_check(key):
    now = time.time()
    kind = key.split("|")[0]
    limit = {"acct": MAX_FAILS, "reset": 3}.get(kind, MAX_FAILS * 4)  # many people may share an office IP
    with _fail_lock:
        hits = [t for t in _fails.get(key, []) if now - t < WINDOW]
        _fails[key] = hits
        if len(hits) >= limit:
            raise HTTPException(429, "Too many attempts. Try again in 15 minutes.")


def throttle_fail(key):
    with _fail_lock:
        _fails.setdefault(key, []).append(time.time())


def throttle_clear(key):
    with _fail_lock:
        _fails.pop(key, None)
