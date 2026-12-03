from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.api.deps import get_current_user, require_confirmation
from app.core.config import settings
from app.core.errors import AppError
from app.db.session import get_db
from app.models import User
from app.schemas.finance import (
    CsvImportResult,
    FinanceSnapshot,
    TransactionInput,
    TransactionPage,
)
from app.services.finance import service

router = APIRouter(prefix="/transactions", tags=["transactions"])


@router.get("", response_model=TransactionPage)
def list_transactions(
    search: str | None = Query(default=None, max_length=200),
    type: str | None = Query(default=None),
    category: str | None = Query(default=None),
    month: str | None = Query(default=None),
    sort: str = Query(default="newest"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100, alias="pageSize"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TransactionPage:
    return service.list_transactions(
        db,
        user,
        search=search,
        transaction_type=type,
        category=category,
        month=month,
        sort=sort,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=FinanceSnapshot, status_code=201)
def create_transaction(
    payload: TransactionInput,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FinanceSnapshot:
    service.create_transaction(db, user, payload)
    return service.get_snapshot(db, user)


@router.post("/import", response_model=CsvImportResult)
async def import_csv(
    file: UploadFile = File(...),
    # Only for password-protected Excel statements. Used in memory to decrypt; never stored or logged.
    password: str | None = Form(default=None, max_length=256),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CsvImportResult:
    raw = await file.read()
    if not raw:
        raise AppError("Tệp nhập rỗng.", 422, "validation_error")
    if len(raw) > settings.max_upload_bytes:
        raise AppError("Tệp nhập tối đa 8MB.", 413)
    return await run_in_threadpool(service.import_csv, db, user, raw, password or None)


@router.put("/{transaction_id}", response_model=FinanceSnapshot)
def update_transaction(
    transaction_id: str,
    payload: TransactionInput,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FinanceSnapshot:
    service.update_transaction(db, user, transaction_id, payload)
    return service.get_snapshot(db, user)


@router.delete("/{transaction_id}", response_model=FinanceSnapshot)
def delete_transaction(
    transaction_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: bool = Depends(require_confirmation),
) -> FinanceSnapshot:
    service.delete_transaction(db, user, transaction_id)
    return service.get_snapshot(db, user)
