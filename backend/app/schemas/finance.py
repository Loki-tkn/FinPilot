from __future__ import annotations

import datetime as dt
from typing import Literal

from pydantic import Field, field_validator, model_validator

from app.schemas.auth import ProfileOut, UserSettingsOut
from app.schemas.common import (
    GOAL_COLORS,
    TRANSACTION_CATEGORIES,
    TRANSACTION_TYPES,
    CamelModel,
)

TransactionType = Literal["income", "expense"]
TransactionCategory = Literal[
    "salary",
    "freelance",
    "investment",
    "food",
    "shopping",
    "transport",
    "bills",
    "entertainment",
    "health",
    "education",
    "housing",
    "other",
]
GoalColor = Literal["blue", "teal", "violet", "amber", "emerald", "rose"]
SortOption = Literal["newest", "oldest", "amount-desc", "amount-asc"]


class TransactionInput(CamelModel):
    title: str = Field(min_length=1, max_length=200)
    amount: int = Field(gt=0, le=100_000_000_000)
    type: TransactionType
    category: TransactionCategory
    date: dt.date
    note: str | None = Field(default=None, max_length=1000)
    merchant: str | None = Field(default=None, max_length=160)

    @field_validator("note", "merchant", mode="before")
    @classmethod
    def _blank_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value


class TransactionOut(CamelModel):
    id: str
    title: str
    amount: int
    type: TransactionType
    category: TransactionCategory
    date: dt.date
    note: str | None = None
    merchant: str | None = None


class TransactionTotals(CamelModel):
    income: int
    expense: int


class TransactionPage(CamelModel):
    items: list[TransactionOut]
    total: int
    page: int
    page_size: int
    pages: int
    totals: TransactionTotals


class CsvImportResult(CamelModel):
    imported: int
    skipped: int
    # Rows whose transaction ID was already imported (same statement uploaded again).
    duplicates: int = 0
    errors: list[str]
    # Which file column was used for each field, e.g. {"amount": "Số Tiền", "date": "Thời gian"}.
    columns: dict[str, str] = {}
    snapshot: "FinanceSnapshot"


class GoalOut(CamelModel):
    id: str
    name: str
    target_amount: int
    saved_amount: int
    deadline: dt.date
    category: str
    monthly_contribution: int
    color: GoalColor
    icon: str
    note: str | None = None


class GoalInput(CamelModel):
    name: str = Field(min_length=1, max_length=160)
    target_amount: int = Field(gt=0, le=100_000_000_000)
    saved_amount: int = Field(default=0, ge=0, le=100_000_000_000)
    deadline: dt.date
    category: str = Field(default="Khác", max_length=80)
    monthly_contribution: int = Field(default=0, ge=0, le=100_000_000_000)
    color: GoalColor = "blue"
    icon: str = Field(default="Target", max_length=40)
    note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def _saved_within_target(self) -> "GoalInput":
        if self.saved_amount > self.target_amount:
            raise ValueError("Số tiền đã tích luỹ không được lớn hơn mục tiêu.")
        return self


class GoalContributionInput(CamelModel):
    amount: int = Field(gt=0, le=100_000_000_000)


class GoalProjectionOut(CamelModel):
    goal_id: str
    percent: float
    remaining: int
    months_to_complete: int | None
    months_left: int
    on_track: bool
    needed_per_month: int


class CashflowPoint(CamelModel):
    month: str
    label: str
    income: int
    expense: int
    net: int


class CategorySpending(CamelModel):
    category: TransactionCategory
    label: str
    amount: int
    color: str
    share: float
    icon: str


class DashboardOverview(CamelModel):
    balance: int
    monthly_income: int
    monthly_expense: int
    monthly_net: int
    savings_rate: float
    income_change_percent: float
    expense_change_percent: float
    cashflow: list[CashflowPoint]
    spending_by_category: list[CategorySpending]
    goal_total_saved: int
    goal_total_target: int
    active_goals: int
    upcoming_goal: GoalOut | None
    safe_to_spend: int


class SpendingSummary(CamelModel):
    month: str
    total_income: int
    total_expense: int
    net: int
    categories: list[CategorySpending]
    cashflow: list[CashflowPoint]


class FinanceSnapshot(CamelModel):
    profile: ProfileOut
    balance: int
    transactions: list[TransactionOut]
    goals: list[GoalOut]


CsvImportResult.model_rebuild()
