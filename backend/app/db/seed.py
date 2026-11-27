"""Idempotent reference/demo seeding."""

from __future__ import annotations

import logging
import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hash_password
from app.db.seed_data import (
    CATEGORIES,
    DEMO_GOALS,
    DEMO_TRANSACTIONS,
    PRODUCTS,
    SEED_BALANCE,
    SEED_PROFILE,
    date_for,
    goal_deadline,
)
from app.models import Category, FinancialProfile, Goal, Product, Transaction, User

logger = logging.getLogger("finpilot.seed")


def seed_categories(db: Session) -> None:
    existing = {row.id for row in db.scalars(select(Category)).all()}
    for category_id, label, color, icon, kind in CATEGORIES:
        if category_id in existing:
            continue
        db.add(
            Category(id=category_id, label=label, color=color, icon=icon, kind=kind)
        )
    db.flush()


def seed_products(db: Session) -> None:
    existing = {row.id for row in db.scalars(select(Product)).all()}
    for product in PRODUCTS:
        if product["id"] in existing:
            continue
        db.add(Product(**product))
    db.flush()


def seed_reference_data(db: Session) -> None:
    seed_categories(db)
    seed_products(db)
    db.commit()


def ensure_profile(db: Session, user: User) -> FinancialProfile:
    profile = db.scalar(select(FinancialProfile).where(FinancialProfile.user_id == user.id))
    if profile:
        return profile
    profile = FinancialProfile(
        user_id=user.id,
        joined_at=user.created_at.date() if user.created_at else None,
        settings=dict(SEED_PROFILE["settings"]),
        current_balance=0,
        monthly_income=0,
    )
    db.add(profile)
    db.flush()
    return profile


def _seed_demo_transactions(db: Session, user: User) -> None:
    for index, row in enumerate(DEMO_TRANSACTIONS):
        month_offset, day, title, merchant, amount, txn_type, category, note = row
        db.add(
            Transaction(
                id=str(uuid.uuid4()),
                user_id=user.id,
                title=title,
                merchant=merchant,
                amount=amount,
                type=txn_type,
                category_id=category,
                date=date_for(month_offset, day),
                note=note,
            )
        )


def _seed_demo_goals(db: Session, user: User) -> None:
    for goal in DEMO_GOALS:
        data = dict(goal)
        deadline_months = data.pop("deadline_months")
        db.add(
            Goal(
                id=str(uuid.uuid4()),
                user_id=user.id,
                deadline=goal_deadline(deadline_months),
                **data,
            )
        )


def seed_demo_user(db: Session) -> User | None:
    """Create the demo account with the same seed data as mock mode."""
    email = settings.demo_email.lower()
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        user = User(
            id=str(uuid.uuid4()),
            email=email,
            name=str(SEED_PROFILE["name"]),
            password_hash=hash_password(settings.demo_password),
            is_demo=True,
        )
        db.add(user)
        db.flush()

        profile = ensure_profile(db, user)
        profile.phone = str(SEED_PROFILE["phone"])
        profile.city = str(SEED_PROFILE["city"])
        profile.job_title = str(SEED_PROFILE["job_title"])
        profile.monthly_income = int(SEED_PROFILE["monthly_income"])
        profile.plan = str(SEED_PROFILE["plan"])
        profile.current_balance = SEED_BALANCE
        profile.settings = dict(SEED_PROFILE["settings"])
        _seed_demo_transactions(db, user)
        _seed_demo_goals(db, user)
    else:
        ensure_profile(db, user)

    db.commit()
    return user


def seed_new_user(db: Session, user: User, monthly_income: int = 0) -> FinancialProfile:
    profile = ensure_profile(db, user)
    profile.monthly_income = monthly_income
    profile.current_balance = 0
    profile.settings = dict(SEED_PROFILE["settings"])
    db.commit()
    return profile


def reset_user_data(db: Session, user: User) -> None:
    """Restore the demo dataset for the demo user, clear data for others."""
    db.execute(delete(Goal).where(Goal.user_id == user.id))
    db.execute(delete(Transaction).where(Transaction.user_id == user.id))
    profile = ensure_profile(db, user)

    if user.is_demo:
        _seed_demo_transactions(db, user)
        _seed_demo_goals(db, user)
        profile.current_balance = SEED_BALANCE
        profile.monthly_income = int(SEED_PROFILE["monthly_income"])
        profile.settings = dict(SEED_PROFILE["settings"])
    else:
        profile.current_balance = 0
    db.commit()


def ensure_seed_data(db: Session) -> None:
    seed_reference_data(db)
    if settings.seed_on_startup:
        seed_demo_user(db)
