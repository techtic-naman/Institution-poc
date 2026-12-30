"""Demo login: seeded accounts, one shared password from .env, signed expiring tokens.

This is not production security.
"""

import base64
import hashlib
import hmac
import json
import time
from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models import User

_bearer = HTTPBearer(auto_error=False)


def configured() -> bool:
    return bool(settings.demo_password) and len(settings.session_secret) >= 32


def password_ok(password: str) -> bool:
    return hmac.compare_digest(password.encode(), settings.demo_password.encode())


def _sign(body: str) -> str:
    return hmac.new(settings.session_secret.encode(), body.encode(), hashlib.sha256).hexdigest()


def make_token(user: User) -> str:
    claims = {"uid": user.id, "exp": int(time.time()) + settings.session_hours * 3600}
    body = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode()
    return f"{body}.{_sign(body)}"


def _user_id(token: str) -> int | None:
    body, _, signature = token.partition(".")
    if not configured() or not hmac.compare_digest(signature.encode(), _sign(body).encode()):
        return None
    claims = json.loads(base64.urlsafe_b64decode(body))
    return claims["uid"] if claims["exp"] > time.time() else None


def current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    uid = _user_id(credentials.credentials) if credentials else None
    user = db.get(User, uid) if uid else None
    if user is None:
        raise HTTPException(401, "Please log in.")
    return user


def admin_user(user: Annotated[User, Depends(current_user)]) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Only the demo administrator can do this.")
    return user


CurrentUser = Annotated[User, Depends(current_user)]
AdminUser = Annotated[User, Depends(admin_user)]
Db = Annotated[Session, Depends(get_db)]
