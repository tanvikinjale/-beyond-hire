"""Signing in and out, and your own password."""
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .. import auth, config
from ..auth import current_user
from ..database import session_scope
from ..models import User

router = APIRouter()


class LoginIn(BaseModel):
    email: str
    password: str


@router.post("/api/auth/login")
def login(body: LoginIn, request: Request):
    # throttle per account (can't be dodged by spoofing IP headers) and per client address
    ip = request.client.host if request.client else "?"
    keys = ["acct|" + body.email.strip().lower(), "ip|" + ip]
    for k in keys:
        auth.throttle_check(k)
    u = auth.get_user_by_email(body.email)
    if not u or not u["active"] or not auth.verify_password(body.password, u["password_hash"]):
        for k in keys:
            auth.throttle_fail(k)
        raise HTTPException(401, "Incorrect email or password")
    auth.throttle_clear(keys[0])
    token = auth.new_session(u["id"])
    resp = JSONResponse({"user": auth.public_user(u)})
    resp.set_cookie(auth.COOKIE, token, max_age=auth.SESSION_DAYS * 86400, httponly=True,
                    secure=config.COOKIE_SECURE, samesite="lax", path="/")
    return resp


class ForgotIn(BaseModel):
    email: str


@router.post("/api/auth/forgot")
def forgot_password(body: ForgotIn, request: Request, background: BackgroundTasks):
    """Ask the HR Admins for a new password. The answer is the same whether or not the account exists, so nobody can find out who has one."""
    ip = request.client.host if request.client else "?"
    keys = ["reset|" + body.email.strip().lower(), "resetip|" + ip]
    for k in keys:
        auth.throttle_check(k)
    for k in keys:
        auth.throttle_fail(k)  # counts every request, so nobody can flood the server with them
    background.add_task(auth.request_reset, body.email)
    return {"ok": True}


@router.post("/api/auth/logout")
def logout(request: Request):
    auth.end_session(request.cookies.get(auth.COOKIE))
    resp = JSONResponse({"ok": True})
    resp.delete_cookie(auth.COOKIE, path="/")
    return resp


@router.get("/api/me")
def me(u=Depends(current_user)):
    return auth.public_user(u)


class PasswordIn(BaseModel):
    current: str
    new: str


@router.post("/api/me/password")
def change_password(body: PasswordIn, request: Request, u=Depends(current_user)):
    if not auth.verify_password(body.current, u["password_hash"]):
        raise HTTPException(400, "Current password is incorrect")
    auth.check_password_rules(body.new)
    with session_scope() as s:
        user = s.get(User, u["id"])
        user.password_hash, user.must_change = auth.hash_password(body.new), 0
        auth.end_user_sessions(s, u["id"], except_token=request.cookies.get(auth.COOKIE))
    return {"ok": True}
