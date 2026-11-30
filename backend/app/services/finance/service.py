"""Finance snapshot, KPIs, transaction CRUD, search, CSV import and summaries."""

from __future__ import annotations

import csv
import datetime as dt
import io
import math
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.seed import reset_user_data
from app.models import Category, FinancialProfile, Goal, Transaction, User
from app.schemas.evidence import FinanceInsightsOut
from app.schemas.finance import (
    CategorySpending,
    CsvImportResult,
    DashboardOverview,
    FinanceSnapshot,
    GoalOut,
    SpendingSummary,
    TransactionInput,
    TransactionOut,
    TransactionPage,
    TransactionTotals,
)
from app.services.finance.calculations import (
    build_overview,
    get_cashflow_series,
    get_category_spending,
    in_month,
    month_key,
    month_keys_back,
    sum_by_type,
)
from app.services.finance.serializers import (
    category_map,
    goal_out,
    profile_out,
    snapshot_out,
    transaction_out,
)

VALID_CATEGORY_IDS = {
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
}


def get_snapshot(db: Session, user: User) -> FinanceSnapshot:
    return snapshot_out(db, user)


def get_overview(db: Session, user: User) -> DashboardOverview:
    profile, _ = profile_out(db, user)
    transactions = db.scalars(select(Transaction).where(Transaction.user_id == user.id)).all()
    goals = db.scalars(select(Goal).where(Goal.user_id == user.id)).all()
    raw = build_overview(
        profile, int(profile.current_balance), transactions, goals, category_map(db)
    )
    raw["spending_by_category"] = [
        CategorySpending(**row) for row in raw["spending_by_category"]
    ]
    if raw.get("upcoming_goal") is not None:
        raw["upcoming_goal"] = goal_out(raw["upcoming_goal"])
    return DashboardOverview(**raw)


def get_summary(db: Session, user: User, month: str | None = None) -> SpendingSummary:
    key = month or month_key(dt.date.today())
    try:
        dt.datetime.strptime(key, "%Y-%m")
    except ValueError as exc:
        raise AppError("Tháng phải có định dạng YYYY-MM.", 422, "validation_error") from exc

    profile, _ = profile_out(db, user)
    transactions = db.scalars(select(Transaction).where(Transaction.user_id == user.id)).all()
    totals = sum_by_type(in_month(transactions, key))
    return SpendingSummary(
        month=key,
        total_income=totals["income"],
        total_expense=totals["expense"],
        net=totals["income"] - totals["expense"],
        categories=[
            CategorySpending(**row)
            for row in get_category_spending(transactions, key, category_map(db))
        ],
        cashflow=get_cashflow_series(transactions, 6),
    )


def get_insights(db: Session, user: User) -> FinanceInsightsOut:
    from app.services.finance.analytics import build_finance_insights

    profile, _ = profile_out(db, user)
    transactions = db.scalars(select(Transaction).where(Transaction.user_id == user.id)).all()
    raw = build_finance_insights(
        user_id=user.id,
        profile=profile,
        balance=int(profile.current_balance),
        transactions=transactions,
    )
    return FinanceInsightsOut.model_validate(raw)


def reset(db: Session, user: User) -> FinanceSnapshot:
    reset_user_data(db, user)
    return snapshot_out(db, user)


# ── Transactions ─────────────────────────────────────────────────────────────


def _signed(transaction_type: str, amount: int) -> int:
    return amount if transaction_type == "income" else -amount


def _apply_balance(db: Session, user: User, delta: int) -> FinancialProfile:
    profile, _ = profile_out(db, user)
    profile.current_balance = int(profile.current_balance) + delta
    return profile


def get_transaction(db: Session, user: User, transaction_id: str) -> Transaction:
    transaction = db.scalar(
        select(Transaction).where(
            Transaction.id == transaction_id, Transaction.user_id == user.id
        )
    )
    if not transaction:
        raise AppError("Không tìm thấy giao dịch.", 404)
    return transaction


def create_transaction(db: Session, user: User, payload: TransactionInput) -> Transaction:
    if payload.category not in VALID_CATEGORY_IDS:
        raise AppError("Danh mục không hợp lệ.", 422, "validation_error")
    transaction = Transaction(
        user_id=user.id,
        title=payload.title.strip(),
        amount=int(payload.amount),
        type=payload.type,
        category_id=payload.category,
        date=payload.date,
        note=payload.note,
        merchant=payload.merchant,
    )
    db.add(transaction)
    _apply_balance(db, user, _signed(payload.type, int(payload.amount)))
    db.commit()
    db.refresh(transaction)
    return transaction


def update_transaction(
    db: Session, user: User, transaction_id: str, payload: TransactionInput
) -> Transaction:
    transaction = get_transaction(db, user, transaction_id)
    _apply_balance(db, user, -_signed(transaction.type, int(transaction.amount)))
    transaction.title = payload.title.strip()
    transaction.amount = int(payload.amount)
    transaction.type = payload.type
    transaction.category_id = payload.category
    transaction.date = payload.date
    transaction.note = payload.note
    transaction.merchant = payload.merchant
    _apply_balance(db, user, _signed(payload.type, int(payload.amount)))
    db.commit()
    db.refresh(transaction)
    return transaction


def delete_transaction(db: Session, user: User, transaction_id: str) -> None:
    transaction = get_transaction(db, user, transaction_id)
    _apply_balance(db, user, -_signed(transaction.type, int(transaction.amount)))
    db.delete(transaction)
    db.commit()


def list_transactions(
    db: Session,
    user: User,
    *,
    search: str | None = None,
    transaction_type: str | None = None,
    category: str | None = None,
    month: str | None = None,
    sort: str = "newest",
    page: int = 1,
    page_size: int = 20,
) -> TransactionPage:
    page = max(1, page)
    page_size = min(100, max(1, page_size))

    filters = [Transaction.user_id == user.id]
    if transaction_type and transaction_type != "all":
        if transaction_type not in {"income", "expense"}:
            raise AppError("Loại giao dịch không hợp lệ.", 422, "validation_error")
        filters.append(Transaction.type == transaction_type)
    if category and category != "all":
        filters.append(Transaction.category_id == category)
    if month and month != "all":
        try:
            start = dt.datetime.strptime(month, "%Y-%m").date()
        except ValueError as exc:
            raise AppError("Tháng phải có định dạng YYYY-MM.", 422, "validation_error") from exc
        next_month = dt.date(start.year + (start.month // 12), (start.month % 12) + 1, 1)
        filters.append(Transaction.date >= start)
        filters.append(Transaction.date < next_month)
    if search and search.strip():
        term = f"%{search.strip().lower()}%"
        filters.append(
            or_(
                func.lower(Transaction.title).like(term),
                func.lower(func.coalesce(Transaction.merchant, "")).like(term),
                func.lower(func.coalesce(Transaction.note, "")).like(term),
            )
        )

    base = select(Transaction).where(*filters)
    ordering = {
        "oldest": (Transaction.date.asc(), Transaction.created_at.asc()),
        "amount-desc": (Transaction.amount.desc(),),
        "amount-asc": (Transaction.amount.asc(),),
        "newest": (Transaction.date.desc(), Transaction.created_at.desc()),
    }.get(sort, (Transaction.date.desc(), Transaction.created_at.desc()))

    total = db.scalar(select(func.count(Transaction.id)).where(*filters)) or 0
    rows = db.scalars(
        base.order_by(*ordering).offset((page - 1) * page_size).limit(page_size)
    ).all()

    aggregate = db.execute(
        select(Transaction.type, func.coalesce(func.sum(Transaction.amount), 0))
        .where(*filters)
        .group_by(Transaction.type)
    ).all()
    totals = {"income": 0, "expense": 0}
    for txn_type, amount in aggregate:
        totals[txn_type] = int(amount or 0)

    return TransactionPage(
        items=[transaction_out(row) for row in rows],
        total=int(total),
        page=page,
        page_size=page_size,
        pages=max(1, math.ceil(total / page_size)),
        totals=TransactionTotals(**totals),
    )


def _parse_csv_date(raw: str) -> dt.date | None:
    raw = (raw or "").strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return dt.datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    return None


def import_csv(db: Session, user: User, raw: bytes) -> CsvImportResult:
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise AppError("Tệp CSV phải được mã hoá UTF-8.", 422, "validation_error") from exc

    if len(text) > 2_000_000:
        raise AppError("Tệp CSV tối đa 2MB.", 413)

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise AppError("Tệp CSV không có dòng tiêu đề.", 422, "validation_error")

    normalized = {name.strip().lower(): name for name in reader.fieldnames if name}
    if "title" not in normalized or "amount" not in normalized:
        raise AppError(
            "CSV cần cột title và amount (tuỳ chọn: type, category, date, note, merchant).",
            422,
            "validation_error",
        )

    imported = 0
    skipped = 0
    errors: list[str] = []
    profile, _ = profile_out(db, user)

    for line_number, row in enumerate(reader, start=2):
        cooked = {key: (row.get(original) or "").strip() for key, original in normalized.items()}
        raw_amount = cooked.get("amount", "")
        if "-" in raw_amount:
            skipped += 1
            if len(errors) < 20:
                errors.append(f"Dòng {line_number}: số tiền phải lớn hơn 0.")
            continue
        amount_digits = "".join(ch for ch in raw_amount if ch.isdigit())
        txn_type = (cooked.get("type") or "expense").lower()
        txn_type = {"thu": "income", "chi": "expense"}.get(txn_type, txn_type)
        category = (cooked.get("category") or "other").lower()
        parsed_date = _parse_csv_date(cooked.get("date") or "") or dt.date.today()

        try:
            payload = TransactionInput(
                title=cooked.get("title") or "",
                amount=int(amount_digits) if amount_digits else 0,
                type=txn_type,
                category=category if category in VALID_CATEGORY_IDS else "other",
                date=parsed_date,
                note=cooked.get("note") or None,
                merchant=cooked.get("merchant") or None,
            )
        except Exception as exc:  # noqa: BLE001 - report the row, keep importing
            skipped += 1
            if len(errors) < 20:
                errors.append(f"Dòng {line_number}: {exc}")
            continue

        db.add(
            Transaction(
                user_id=user.id,
                title=payload.title,
                amount=int(payload.amount),
                type=payload.type,
                category_id=payload.category,
                date=payload.date,
                note=payload.note,
                merchant=payload.merchant,
            )
        )
        profile.current_balance = int(profile.current_balance) + _signed(
            payload.type, int(payload.amount)
        )
        imported += 1

    db.commit()
    return CsvImportResult(
        imported=imported,
        skipped=skipped,
        errors=errors,
        snapshot=snapshot_out(db, user),
    )


def recent_month_keys(count: int = 6) -> list[str]:
    return month_keys_back(count)


def transaction_orm_to_dict(transaction: Transaction) -> dict[str, Any]:
    return {
        "id": transaction.id,
        "title": transaction.title,
        "amount": int(transaction.amount),
        "type": transaction.type,
        "category": transaction.category_id,
        "date": transaction.date.isoformat(),
        "merchant": transaction.merchant,
    }


def category_rows_to_models(rows: list[dict[str, Any]]) -> list[CategorySpending]:
    return [CategorySpending(**row) for row in rows]


def goals_to_out(goals: list[Goal]) -> list[GoalOut]:
    return [goal_out(goal) for goal in goals]


def get_category(db: Session, category_id: str) -> Category | None:
    return db.get(Category, category_id)


def transactions_out(rows: list[Transaction]) -> list[TransactionOut]:
    return [transaction_out(row) for row in rows]
