"""ORM → Pydantic conversion for the shared frontend contracts."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.seed import ensure_profile
from app.models import Category, FinancialProfile, Goal, Transaction, User
from app.schemas.auth import ProfileOut, UserSettingsOut
from app.schemas.finance import FinanceSnapshot, GoalOut, TransactionOut
from app.services.finance.calculations import merged_settings


def category_map(db: Session) -> dict[str, Category]:
    return {category.id: category for category in db.scalars(select(Category)).all()}


def transaction_out(transaction: Transaction) -> TransactionOut:
    return TransactionOut(
        id=transaction.id,
        title=transaction.title,
        amount=int(transaction.amount),
        type=transaction.type,  # type: ignore[arg-type]
        category=transaction.category_id,  # type: ignore[arg-type]
        date=transaction.date,
        note=transaction.note,
        merchant=transaction.merchant,
    )


def goal_out(goal: Goal) -> GoalOut:
    return GoalOut(
        id=goal.id,
        name=goal.name,
        target_amount=int(goal.target_amount),
        saved_amount=int(goal.saved_amount),
        deadline=goal.deadline,
        category=goal.category,
        monthly_contribution=int(goal.monthly_contribution),
        color=goal.color,  # type: ignore[arg-type]
        icon=goal.icon,
        note=goal.note,
    )


def profile_out(db: Session, user: User) -> tuple[FinancialProfile, ProfileOut]:
    profile = ensure_profile(db, user)
    settings = merged_settings(profile)
    model = ProfileOut(
        id=user.id,
        name=user.name,
        email=user.email,
        phone=profile.phone,
        city=profile.city,
        job_title=profile.job_title,
        monthly_income=int(profile.monthly_income),
        joined_at=profile.joined_at,
        plan=profile.plan,  # type: ignore[arg-type]
        settings=UserSettingsOut(**settings),
    )
    return profile, model


def snapshot_out(db: Session, user: User) -> FinanceSnapshot:
    profile, profile_model = profile_out(db, user)
    transactions = db.scalars(
        select(Transaction)
        .where(Transaction.user_id == user.id)
        .order_by(Transaction.date.desc(), Transaction.created_at.desc())
    ).all()
    goals = db.scalars(
        select(Goal).where(Goal.user_id == user.id).order_by(Goal.deadline.asc())
    ).all()
    return FinanceSnapshot(
        profile=profile_model,
        balance=int(profile.current_balance),
        transactions=[transaction_out(txn) for txn in transactions],
        goals=[goal_out(goal) for goal in goals],
    )
