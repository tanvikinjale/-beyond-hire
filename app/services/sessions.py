"""Who is signed in. The browser keeps a random token, and the database only a scrambled copy of it."""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select

from ..core.database import now, session_scope
from ..core.models import User, UserSession

SESSION_DAYS = 14


def _th(token):
    return hashlib.sha256(token.encode()).hexdigest()


def start(user_id):
    token = secrets.token_urlsafe(32)
    exp = datetime.now(timezone.utc) + timedelta(days=SESSION_DAYS)
    with session_scope() as s:
        s.add(UserSession(token_hash=_th(token), user_id=user_id, created_at=now(),
                          expires_at=exp.isoformat(timespec="seconds")))
        u = s.get(User, user_id)
        u.last_login, u.reset_requested_at = now(), None  # they got in, so they no longer need a reset
    return token


def end(token):
    if token:
        with session_scope() as s:
            s.execute(delete(UserSession).where(UserSession.token_hash == _th(token)))


def end_all(s, user_id, except_token=None):
    stmt = delete(UserSession).where(UserSession.user_id == user_id)
    if except_token:
        stmt = stmt.where(UserSession.token_hash != _th(except_token))
    s.execute(stmt)


def user_of(token):
    """The person this token belongs to, or None if it isn't valid (any more)."""
    if not token:
        return None
    with session_scope() as s:
        row = s.execute(select(User, UserSession.expires_at).join(UserSession, UserSession.user_id == User.id)
                        .where(UserSession.token_hash == _th(token))).first()
    if not row or not row.User.active or row.expires_at < now():
        return None
    return row.User.to_dict()
