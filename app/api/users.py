"""Accounts, managed by HR Admins."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from .. import auth
from ..auth import require_admin
from ..database import session_scope
from ..models import User

router = APIRouter()


class UserIn(BaseModel):
    name: str
    email: str
    role: str = "Interviewer"
    password: str


class UserPatch(BaseModel):
    name: Optional[str] = None
    role: Optional[str] = None
    active: Optional[bool] = None
    password: Optional[str] = None   # admin reset; user must change it at next sign-in


@router.get("/api/users")
def list_users(u=Depends(require_admin)):
    with session_scope() as s:
        users = s.scalars(select(User).order_by(User.active.desc(), User.role, User.name.collate("C"), User.id))
        return [auth.public_user(r.to_dict()) for r in users]


@router.post("/api/users")
def add_user(body: UserIn, u=Depends(require_admin)):
    return auth.public_user(auth.create_user(body.name, body.email, body.role, body.password, must_change=True))


@router.patch("/api/users/{uid}")
def update_user(uid: int, body: UserPatch, u=Depends(require_admin)):
    with session_scope() as s:
        target = s.get(User, uid)
        if not target:
            raise HTTPException(404, "User not found")
        demoting_self = uid == u["id"] and ((body.role and body.role != auth.ADMIN) or body.active is False)
        if demoting_self:
            raise HTTPException(400, "You can't remove your own admin access. Ask another HR Admin.")
        if body.role is not None:
            if body.role not in auth.ROLES:
                raise HTTPException(400, "Role must be HR Admin, HR or Interviewer")
            target.role = body.role
        if body.name is not None and body.name.strip():
            target.name = body.name.strip()
        if body.active is not None:
            target.active = 1 if body.active else 0
            if not body.active:
                auth.end_user_sessions(s, uid)
        if body.password:
            auth.check_password_rules(body.password)
            target.password_hash, target.must_change = auth.hash_password(body.password), 1
            target.reset_requested_at = None
            auth.throttle_clear("acct|" + target.email)  # failed sign-ins must not block the new password
            auth.end_user_sessions(s, uid)
        s.flush()
        return auth.public_user(target.to_dict())
