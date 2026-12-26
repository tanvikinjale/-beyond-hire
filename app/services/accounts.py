"""Changing someone's account, which only HR Admins do."""
from .. import auth
from ..models import User
from .errors import NotFound, Refused


def change(s, uid, by, *, name=None, role=None, active=None, password=None):
    """Change what's given and leave the rest. A new password is temporary: they must choose their own when they sign in."""
    target = s.get(User, uid)
    if not target:
        raise NotFound("User not found")
    demoting_self = uid == by["id"] and ((role and role != auth.ADMIN) or active is False)
    if demoting_self:
        raise Refused("You can't remove your own admin access. Ask another HR Admin.")
    if role is not None:
        if role not in auth.ROLES:
            raise Refused("Role must be HR Admin, HR or Interviewer")
        target.role = role
    if name is not None and name.strip():
        target.name = name.strip()
    if active is not None:
        target.active = 1 if active else 0
        if not active:
            auth.end_user_sessions(s, uid)
    if password:
        auth.check_password_rules(password)
        target.password_hash, target.must_change = auth.hash_password(password), 1
        target.reset_requested_at = None
        auth.throttle_clear("acct|" + target.email)  # failed sign-ins must not block the new password
        auth.end_user_sessions(s, uid)
    s.flush()
    return target
