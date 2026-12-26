"""Who may use a route: add Depends(current_user), Depends(require_hr) or Depends(require_admin) to it."""
from fastapi import HTTPException, Request

from ..services import accounts, sessions

COOKIE = "bh_session"


def user_from_request(request: Request):
    return sessions.user_of(request.cookies.get(COOKIE))


def current_user(request: Request):
    u = getattr(request.state, "user", None)
    if not u:
        raise HTTPException(401, "Please sign in")
    return u


def require_hr(request: Request):
    u = current_user(request)
    if not accounts.is_hr(u):
        raise HTTPException(403, "Only HR can do this")
    return u


def require_admin(request: Request):
    u = current_user(request)
    if u["role"] != accounts.ADMIN:
        raise HTTPException(403, "Only an HR Admin can do this")
    return u
