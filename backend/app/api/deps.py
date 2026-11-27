from __future__ import annotations

from fastapi import Depends, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models import User

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or not credentials.credentials:
        raise AppError("Vui lòng đăng nhập để tiếp tục.", 401)
    user_id = decode_access_token(credentials.credentials)
    user = db.scalar(select(User).where(User.id == user_id))
    if not user:
        raise AppError("Tài khoản không tồn tại.", 401)
    return user


def require_confirmation(confirm: bool = Query(default=False)) -> bool:
    if not confirm:
        raise AppError(
            "Thao tác này thay đổi dữ liệu tài chính. Cần xác nhận (confirm=true).",
            428,
            "confirmation_required",
        )
    return confirm
