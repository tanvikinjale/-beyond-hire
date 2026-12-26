"""Accounts, managed by HR Admins."""
from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select

from ..core.database import session_scope
from ..core.models import User
from ..services import accounts
from .access import require_admin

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
        return [accounts.public_user(r.to_dict()) for r in users]


@router.post("/api/users")
def add_user(body: UserIn, u=Depends(require_admin)):
    return accounts.public_user(accounts.create_user(body.name, body.email, body.role, body.password, must_change=True))


@router.patch("/api/users/{uid}")
def update_user(uid: int, body: UserPatch, u=Depends(require_admin)):
    with session_scope() as s:
        return accounts.public_user(accounts.change(s, uid, u, **body.model_dump()).to_dict())
