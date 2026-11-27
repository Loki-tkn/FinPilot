from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.errors import AppError
from app.db.session import get_db
from app.models import User
from app.schemas.auth import ProfileUpdate
from app.schemas.finance import FinanceSnapshot
from app.services.finance.serializers import profile_out, snapshot_out

router = APIRouter(tags=["profile"])


@router.patch("/profile", response_model=FinanceSnapshot)
def update_profile(
    payload: ProfileUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FinanceSnapshot:
    profile, _ = profile_out(db, user)

    if payload.name is not None:
        user.name = payload.name.strip()
    if payload.email is not None:
        email = str(payload.email).lower()
        if email != user.email:
            taken = db.scalar(select(User).where(User.email == email, User.id != user.id))
            if taken:
                raise AppError("Email này đã được sử dụng.", 409, "email_taken")
            user.email = email
    if payload.phone is not None:
        profile.phone = payload.phone
    if payload.city is not None:
        profile.city = payload.city
    if payload.job_title is not None:
        profile.job_title = payload.job_title
    if payload.monthly_income is not None:
        profile.monthly_income = int(payload.monthly_income)
    if payload.settings is not None:
        # Persist camelCase keys to match the JSON shape used by seeds and the frontend.
        updates = payload.settings.model_dump(exclude_none=True, by_alias=True)
        merged = dict(profile.settings or {})
        merged.update(updates)
        profile.settings = merged

    db.commit()
    return snapshot_out(db, user)
