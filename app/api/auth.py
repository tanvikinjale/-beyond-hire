"""Signing in and out, and your own password."""
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .. import config
from ..core import passwords
from ..services import accounts, sessions, throttle
from .access import COOKIE, current_user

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
        throttle.check(k)
    u = accounts.get_user_by_email(body.email)
    if not u or not u["active"] or not passwords.verify_password(body.password, u["password_hash"]):
        for k in keys:
            throttle.fail(k)
        raise HTTPException(401, "Incorrect email or password")
    throttle.clear(keys[0])
    token = sessions.start(u["id"])
    resp = JSONResponse({"user": accounts.public_user(u)})
    resp.set_cookie(COOKIE, token, max_age=sessions.SESSION_DAYS * 86400, httponly=True,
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
        throttle.check(k)
    for k in keys:
        throttle.fail(k)  # counts every request, so nobody can flood the server with them
    background.add_task(accounts.request_reset, body.email)
    return {"ok": True}


@router.post("/api/auth/logout")
def logout(request: Request):
    sessions.end(request.cookies.get(COOKIE))
    resp = JSONResponse({"ok": True})
    resp.delete_cookie(COOKIE, path="/")
    return resp


@router.get("/api/me")
def me(u=Depends(current_user)):
    return accounts.public_user(u)


class PasswordIn(BaseModel):
    current: str
    new: str


@router.post("/api/me/password")
def change_password(body: PasswordIn, request: Request, u=Depends(current_user)):
    accounts.change_own_password(u, body.current, body.new, request.cookies.get(COOKIE))
    return {"ok": True}
