from __future__ import annotations

import base64
import hashlib
import hmac
import os
from typing import Any

from fastapi import HTTPException, Request, status
from sqlalchemy.orm import Session

from .config import DEMO_ENABLED, SESSION_SECRET
from .models import User


def tracking_token_for(order_id: int) -> str:
    if not SESSION_SECRET:
        raise RuntimeError("SESSION_SECRET is required to create tracking links.")
    raw = hmac.new(
        SESSION_SECRET.encode("utf-8"),
        f"omsk-delivery-tracking:{order_id}".encode("utf-8"),
        hashlib.sha256,
    ).digest()
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def tracking_token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def serialize_user(user: User) -> dict[str, Any]:
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "phone": user.phone,
        "role": user.role,
        "driverId": user.driver_id,
        "isDemo": user.is_demo,
    }


def current_session_user(request: Request, db: Session) -> User | None:
    user_id = request.session.get("od_user_id")
    if not user_id:
        return None
    user = db.get(User, int(user_id))
    if not user or not user.is_active:
        request.session.clear()
        return None
    return user


def require_user(request: Request, db: Session) -> User:
    user = current_session_user(request, db)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Требуется вход.")
    return user


def require_roles(user: User, *roles: str) -> None:
    if user.role not in roles:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Недостаточно прав.")


def require_demo_login(password: str | None) -> None:
    if not DEMO_ENABLED:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Демо-вход отключён.")
    configured_password = os.getenv("OD_DEMO_PASSWORD")
    if configured_password:
        if not password or not hmac.compare_digest(configured_password, password):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Неверный пароль.")
    elif password != "demo":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Для локального демо-входа укажите код demo.",
        )
