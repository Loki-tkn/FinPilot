"""Goals CRUD, contributions and progress projections."""

from __future__ import annotations

import datetime as dt

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import Goal, User
from app.schemas.finance import GoalContributionInput, GoalInput, GoalOut, GoalProjectionOut
from app.services.finance.calculations import goal_projection, goal_progress, goal_remaining
from app.services.finance.serializers import goal_out, profile_out


def list_goals(db: Session, user: User) -> list[GoalOut]:
    goals = db.scalars(
        select(Goal).where(Goal.user_id == user.id).order_by(Goal.deadline.asc())
    ).all()
    return [goal_out(goal) for goal in goals]


def get_goal(db: Session, user: User, goal_id: str) -> Goal:
    goal = db.scalar(select(Goal).where(Goal.id == goal_id, Goal.user_id == user.id))
    if not goal:
        raise AppError("Không tìm thấy mục tiêu.", 404)
    return goal


def create_goal(db: Session, user: User, payload: GoalInput) -> GoalOut:
    goal = Goal(
        user_id=user.id,
        name=payload.name.strip(),
        target_amount=int(payload.target_amount),
        saved_amount=int(payload.saved_amount),
        deadline=payload.deadline,
        category=payload.category,
        monthly_contribution=int(payload.monthly_contribution),
        color=payload.color,
        icon=payload.icon,
        note=payload.note,
    )
    db.add(goal)
    db.commit()
    db.refresh(goal)
    return goal_out(goal)


def update_goal(db: Session, user: User, goal_id: str, payload: GoalInput) -> GoalOut:
    goal = get_goal(db, user, goal_id)
    goal.name = payload.name.strip()
    goal.target_amount = int(payload.target_amount)
    goal.saved_amount = int(payload.saved_amount)
    goal.deadline = payload.deadline
    goal.category = payload.category
    goal.monthly_contribution = int(payload.monthly_contribution)
    goal.color = payload.color
    goal.icon = payload.icon
    goal.note = payload.note
    db.commit()
    db.refresh(goal)
    return goal_out(goal)


def delete_goal(db: Session, user: User, goal_id: str) -> None:
    goal = get_goal(db, user, goal_id)
    db.delete(goal)
    db.commit()


def contribute(
    db: Session, user: User, goal_id: str, payload: GoalContributionInput
) -> tuple[GoalOut, int]:
    goal = get_goal(db, user, goal_id)
    profile, _ = profile_out(db, user)
    amount = int(payload.amount)

    if amount > int(profile.current_balance):
        raise AppError("Số dư không đủ để thực hiện giao dịch này.", 400, "insufficient_balance")
    remaining = goal_remaining(goal)
    if remaining <= 0:
        raise AppError("Mục tiêu này đã hoàn thành.", 400, "goal_completed")
    if amount > remaining:
        raise AppError(
            f"Chỉ cần góp thêm {remaining} ₫ để hoàn thành mục tiêu.",
            400,
            "contribution_exceeds_remaining",
        )

    from app.models.finance import GoalContribution
    from app.db.base import utcnow

    goal.saved_amount = int(goal.saved_amount) + amount
    profile.current_balance = int(profile.current_balance) - amount
    db.add(
        GoalContribution(
            goal_id=goal.id,
            user_id=user.id,
            amount=amount,
            balance_after=int(profile.current_balance),
            contributed_at=utcnow(),
        )
    )
    db.commit()
    db.refresh(goal)
    return goal_out(goal), int(profile.current_balance)


def projection(db: Session, user: User, goal_id: str) -> GoalProjectionOut:
    goal = get_goal(db, user, goal_id)
    return GoalProjectionOut(**goal_projection(goal))


def summary(goals: list[Goal]) -> dict[str, int]:
    return {
        "saved": sum(int(goal.saved_amount) for goal in goals),
        "target": sum(int(goal.target_amount) for goal in goals),
        "active": sum(1 for goal in goals if goal_progress(goal) < 100),
        "monthly_commitment": sum(
            int(goal.monthly_contribution)
            for goal in goals
            if goal_progress(goal) < 100
        ),
        "remaining": sum(goal_remaining(goal) for goal in goals),
    }


def is_overdue(goal: Goal, today: dt.date | None = None) -> bool:
    return goal.deadline < (today or dt.date.today())
