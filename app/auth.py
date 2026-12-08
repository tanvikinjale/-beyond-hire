"""User accounts, password hashing and cookie sessions (stdlib only)."""
import hashlib
import hmac
import os
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request

from . import db

COOKIE = "bh_session"
SESSION_DAYS = 14
ROLES = ("HR", "Interviewer")
PBKDF2_ITER = 260_000

db.x("""CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    role TEXT NOT NULL DEFAULT 'Interviewer',
    password_hash TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1,
    must_change INTEGER NOT NULL DEFAULT 0,
    created_at TEXT,
    last_login TEXT
)""")
if "user_id" not in [r["name"] for r in db.q("PRAGMA table_info(comments)")]:
    db.x("ALTER TABLE comments ADD COLUMN user_id INTEGER")
db.x("""CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT,
    expires_at TEXT
)""")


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
    return db.q("SELECT * FROM users WHERE lower(email)=lower(?)", (email.strip(),), one=True)


def create_user(name, email, role, password, must_change=True):
    if role not in ROLES:
        raise HTTPException(400, "Role must be HR or Interviewer")
    if not name.strip() or "@" not in email:
        raise HTTPException(400, "Name and a valid email are required")
    check_password_rules(password)
    if get_user_by_email(email):
        raise HTTPException(400, "A user with that email already exists")
    uid = db.x("INSERT INTO users(name, email, role, password_hash, must_change, created_at) VALUES(?,?,?,?,?,?)",
               (name.strip(), email.strip().lower(), role, hash_password(password), 1 if must_change else 0, db.now()))
    return db.q("SELECT * FROM users WHERE id=?", (uid,), one=True)


def bootstrap_admin():
    """Create the first HR admin from ADMIN_EMAIL / ADMIN_PASSWORD if there are no users yet."""
    if db.q("SELECT COUNT(*) AS n FROM users", one=True)["n"]:
        return
    email, pw = os.getenv("ADMIN_EMAIL", "").strip(), os.getenv("ADMIN_PASSWORD", "")
    if email and pw:
        create_user(os.getenv("ADMIN_NAME", "HR Admin"), email, "HR", pw, must_change=False)
        print(f"[auth] Created first HR admin: {email}")
    else:
        print("[auth] No users exist. Set ADMIN_EMAIL and ADMIN_PASSWORD, or run: python -m app.create_user")


# ---------------- sessions ----------------
def _th(token):
    return hashlib.sha256(token.encode()).hexdigest()


def new_session(user_id):
    token = secrets.token_urlsafe(32)
    exp = datetime.now(timezone.utc) + timedelta(days=SESSION_DAYS)
    db.x("INSERT INTO sessions(token_hash, user_id, created_at, expires_at) VALUES(?,?,?,?)",
         (_th(token), user_id, db.now(), exp.isoformat(timespec="seconds")))
    db.x("UPDATE users SET last_login=? WHERE id=?", (db.now(), user_id))
    return token


def end_session(token):
    if token:
        db.x("DELETE FROM sessions WHERE token_hash=?", (_th(token),))


def end_user_sessions(user_id, except_token=None):
    if except_token:
        db.x("DELETE FROM sessions WHERE user_id=? AND token_hash!=?", (user_id, _th(except_token)))
    else:
        db.x("DELETE FROM sessions WHERE user_id=?", (user_id,))


def user_from_request(request: Request):
    token = request.cookies.get(COOKIE)
    if not token:
        return None
    row = db.q("""SELECT u.* , s.expires_at FROM sessions s JOIN users u ON u.id = s.user_id
                  WHERE s.token_hash=?""", (_th(token),), one=True)
    if not row or not row["active"] or row["expires_at"] < datetime.now(timezone.utc).isoformat(timespec="seconds"):
        return None
    return row


def current_user(request: Request):
    u = getattr(request.state, "user", None)
    if not u:
        raise HTTPException(401, "Please sign in")
    return u


def require_hr(request: Request):
    u = current_user(request)
    if u["role"] != "HR":
        raise HTTPException(403, "Only HR can do this")
    return u


# ---------------- login throttling ----------------
_fails = {}
_fail_lock = threading.Lock()
MAX_FAILS, WINDOW = 8, 15 * 60


def throttle_check(key):
    now = time.time()
    limit = MAX_FAILS if key.startswith("acct|") else MAX_FAILS * 4  # many people may share an office IP
    with _fail_lock:
        hits = [t for t in _fails.get(key, []) if now - t < WINDOW]
        _fails[key] = hits
        if len(hits) >= limit:
            raise HTTPException(429, "Too many failed sign-in attempts. Try again in 15 minutes.")


def throttle_fail(key):
    with _fail_lock:
        _fails.setdefault(key, []).append(time.time())


def throttle_clear(key):
    with _fail_lock:
        _fails.pop(key, None)
