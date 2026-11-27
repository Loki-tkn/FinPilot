from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_confirmation
from app.db.session import get_db
from app.models import User
from app.schemas.finance import (
    FinanceSnapshot,
    GoalContributionInput,
    GoalInput,
    GoalOut,
    GoalProjectionOut,
)
from app.services.finance import service as finance_service
from app.services.goals import service

router = APIRouter(prefix="/goals", tags=["goals"])


@router.get("", response_model=list[GoalOut])
def list_goals(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[GoalOut]:
    return service.list_goals(db, user)


@router.post("", response_model=FinanceSnapshot, status_code=201)
def create_goal(
    payload: GoalInput,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FinanceSnapshot:
    service.create_goal(db, user, payload)
    return finance_service.get_snapshot(db, user)


@router.put("/{goal_id}", response_model=FinanceSnapshot)
def update_goal(
    goal_id: str,
    payload: GoalInput,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FinanceSnapshot:
    service.update_goal(db, user, goal_id, payload)
    return finance_service.get_snapshot(db, user)


@router.delete("/{goal_id}", response_model=FinanceSnapshot)
def delete_goal(
    goal_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: bool = Depends(require_confirmation),
) -> FinanceSnapshot:
    service.delete_goal(db, user, goal_id)
    return finance_service.get_snapshot(db, user)


@router.post("/{goal_id}/contributions", response_model=FinanceSnapshot)
def contribute(
    goal_id: str,
    payload: GoalContributionInput,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FinanceSnapshot:
    service.contribute(db, user, goal_id, payload)
    return finance_service.get_snapshot(db, user)


@router.get("/{goal_id}/projection", response_model=GoalProjectionOut)
def projection(
    goal_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GoalProjectionOut:
    return service.projection(db, user, goal_id)
