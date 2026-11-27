from __future__ import annotations

import datetime as dt
import re
from typing import Literal

from pydantic import Field, field_validator

from app.schemas.common import CamelModel

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class RegisterInput(CamelModel):
    name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=6, max_length=72)
    monthly_income: int = Field(default=0, ge=0, le=10_000_000_000)

    @field_validator("email")
    @classmethod
    def _valid_email(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not EMAIL_RE.match(normalized):
            raise ValueError("Email không hợp lệ.")
        return normalized


class LoginInput(CamelModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=72)

    @field_validator("email")
    @classmethod
    def _normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class AuthSessionOut(CamelModel):
    email: str
    name: str
    signed_in_at: dt.datetime
    is_demo: bool


class TokenOut(CamelModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    session: AuthSessionOut


class UserSettingsOut(CamelModel):
    currency: Literal["VND"] = "VND"
    locale: Literal["vi-VN"] = "vi-VN"
    safety_buffer_months: int = 3
    savings_target_percent: int = 30
    notify_budget_alerts: bool = True
    notify_weekly_digest: bool = True
    notify_goal_milestones: bool = False
    hidden_balance: bool = False


class UserSettingsUpdate(CamelModel):
    currency: Literal["VND"] | None = None
    locale: Literal["vi-VN"] | None = None
    safety_buffer_months: int | None = Field(default=None, ge=0, le=24)
    savings_target_percent: int | None = Field(default=None, ge=0, le=90)
    notify_budget_alerts: bool | None = None
    notify_weekly_digest: bool | None = None
    notify_goal_milestones: bool | None = None
    hidden_balance: bool | None = None


class ProfileOut(CamelModel):
    id: str
    name: str
    email: str
    phone: str
    city: str
    job_title: str
    monthly_income: int
    joined_at: dt.date
    plan: Literal["Free", "Plus", "Pro"]
    settings: UserSettingsOut


class ProfileUpdate(CamelModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    email: str | None = Field(default=None, min_length=3, max_length=255)
    phone: str | None = Field(default=None, max_length=40)
    city: str | None = Field(default=None, max_length=120)
    job_title: str | None = Field(default=None, max_length=120)
    monthly_income: int | None = Field(default=None, ge=0, le=10_000_000_000)
    settings: UserSettingsUpdate | None = None

    @field_validator("email")
    @classmethod
    def _validate_optional_email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().lower()
        if not EMAIL_RE.match(normalized):
            raise ValueError("Email không hợp lệ.")
        return normalized
