from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models import User
from app.schemas.evidence import WhatIfInput, WhatIfOut
from app.schemas.purchase import (
    PurchaseAnalysisInput,
    PurchaseAnalysisOut,
    PurchaseRecordInput,
    PurchaseRecordOut,
)
from app.services.purchase import service

router = APIRouter(prefix="/purchase", tags=["purchase"])


@router.post("/analyses", response_model=PurchaseAnalysisOut, status_code=201)
def create_analysis(
    payload: PurchaseAnalysisInput,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PurchaseAnalysisOut:
    return service.analyze(db, user, payload)


@router.get("/analyses", response_model=list[PurchaseAnalysisOut])
def list_analyses(
    limit: int = Query(default=20, ge=1, le=50),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[PurchaseAnalysisOut]:
    return service.list_analyses(db, user, limit)


@router.post("/purchases", response_model=PurchaseRecordOut, status_code=201)
def record_purchase(
    payload: PurchaseRecordInput,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PurchaseRecordOut:
    return service.record_purchase(db, user, payload)


@router.post("/whatif", response_model=WhatIfOut)
def simulate_whatif(
    payload: WhatIfInput,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WhatIfOut:
    return service.whatif(db, user, payload)
