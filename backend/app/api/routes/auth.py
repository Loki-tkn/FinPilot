from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import AppError
from app.core.security import create_access_token, hash_password, verify_password
from app.db.base import utcnow
from app.db.seed import ensure_profile, seed_demo_user, seed_new_user
from app.db.session import get_db
from app.models import User
from app.schemas.auth import AuthSessionOut, LoginInput, RegisterInput, TokenOut
from app.api.deps import get_current_user

router = APIRouter(prefix="/auth", tags=["auth"])


def _token_response(user: User) -> TokenOut:
    token, expires_in = create_access_token(user.id)
    return TokenOut(
        access_token=token,
        expires_in=expires_in,
        session=AuthSessionOut(
            email=user.email,
            name=user.name,
            signed_in_at=user.last_login_at or utcnow(),
            is_demo=user.is_demo,
        ),
    )


@router.post("/register", response_model=TokenOut, status_code=201)
def register(payload: RegisterInput, db: Session = Depends(get_db)) -> TokenOut:
    email = str(payload.email).lower()
    existing = db.scalar(select(User).where(User.email == email))
    if existing:
        raise AppError("Email này đã được sử dụng.", 409, "email_taken")

    user = User(
        email=email,
        name=payload.name.strip(),
        password_hash=hash_password(payload.password),
        is_demo=False,
        last_login_at=utcnow(),
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError("Email này đã được sử dụng.", 409, "email_taken") from exc

    ensure_profile(db, user)
    db.commit()
    seed_new_user(db, user, monthly_income=payload.monthly_income)
    db.refresh(user)
    return _token_response(user)


def _authenticate(db: Session, email: str, password: str) -> User:
    user = db.scalar(select(User).where(User.email == email.lower()))
    if not user or not verify_password(password, user.password_hash):
        raise AppError("Email hoặc mật khẩu không đúng.", 401, "invalid_credentials")
    user.last_login_at = utcnow()
    db.commit()
    db.refresh(user)
    return user


@router.post("/login", response_model=TokenOut)
def login(payload: LoginInput, db: Session = Depends(get_db)) -> TokenOut:
    user = _authenticate(db, str(payload.email), payload.password)
    return _token_response(user)


@router.post("/demo", response_model=TokenOut)
def demo_login(db: Session = Depends(get_db)) -> TokenOut:
    user = db.scalar(select(User).where(User.email == settings.demo_email))
    if user is None:
        user = seed_demo_user(db)
    if user is None:
        raise AppError("Tài khoản demo chưa được khởi tạo.", 503)
    user.last_login_at = utcnow()
    db.commit()
    db.refresh(user)
    return _token_response(user)


@router.get("/me", response_model=AuthSessionOut)
def me(user: User = Depends(get_current_user)) -> AuthSessionOut:
    return AuthSessionOut(
        email=user.email,
        name=user.name,
        signed_in_at=user.last_login_at or user.created_at or dt.datetime.now(dt.timezone.utc),
        is_demo=user.is_demo,
    )


@router.post("/logout", status_code=204)
def logout(user: User = Depends(get_current_user)) -> Response:
    # JWTs are stateless; the client drops its token. Kept for a predictable contract.
    return Response(status_code=204)
