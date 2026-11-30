from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_confirmation
from app.db.session import get_db
from app.models import User
from app.schemas.evidence import FinanceInsightsOut
from app.schemas.finance import DashboardOverview, FinanceSnapshot, SpendingSummary
from app.services.finance import service

router = APIRouter(prefix="/finance", tags=["finance"])


@router.get("/snapshot", response_model=FinanceSnapshot)
def snapshot(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> FinanceSnapshot:
    return service.get_snapshot(db, user)


@router.get("/overview", response_model=DashboardOverview)
def overview(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> DashboardOverview:
    return service.get_overview(db, user)


@router.get("/summary", response_model=SpendingSummary)
def summary(
    month: str | None = Query(default=None, description="YYYY-MM"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SpendingSummary:
    return service.get_summary(db, user, month)


@router.get("/insights", response_model=FinanceInsightsOut)
def insights(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> FinanceInsightsOut:
    return service.get_insights(db, user)


@router.post("/reset", response_model=FinanceSnapshot)
def reset(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: bool = Depends(require_confirmation),
) -> FinanceSnapshot:
    return service.reset(db, user)
