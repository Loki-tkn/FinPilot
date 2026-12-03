"""Purchase analyses: product resolution, evaluation persistence and recording."""

from __future__ import annotations

import datetime as dt

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.base import utcnow
from app.models import Goal, Product, PurchaseAnalysis, Transaction, User
from app.schemas.evidence import WhatIfInput, WhatIfOut
from app.schemas.finance import FinanceSnapshot
from app.schemas.product import ProductOut
from app.schemas.purchase import (
    PurchaseAnalysisInput,
    PurchaseAnalysisOut,
    PurchaseAssessmentOut,
    PurchaseRecordInput,
    PurchaseRecordOut,
)
from app.services.finance.serializers import profile_out, snapshot_out
from app.services.purchase.engine import assess_purchase

PRODUCT_CATEGORY_TO_TRANSACTION = {
    "electronics": "shopping",
    "audio": "shopping",
    "home": "housing",
    "fashion": "shopping",
    "fitness": "health",
    "education": "education",
    "other": "other",
}


def list_products(db: Session) -> list[ProductOut]:
    products = db.scalars(select(Product).order_by(Product.name.asc())).all()
    return [ProductOut.model_validate(product) for product in products]


def get_product(db: Session, product_id: str) -> ProductOut:
    product = db.get(Product, product_id)
    if not product:
        raise AppError("Không tìm thấy sản phẩm.", 404)
    return ProductOut.model_validate(product)


def _resolve(
    db: Session, payload: PurchaseAnalysisInput
) -> tuple[str | None, dict, ProductOut]:
    if payload.product_id:
        product = db.get(Product, payload.product_id)
        if not product:
            raise AppError("Không tìm thấy sản phẩm.", 404)
        model = ProductOut.model_validate(product)
        return product.id, model.model_dump(), model

    assert payload.product is not None  # validated by the schema
    incoming = payload.product
    existing = db.get(Product, incoming.id)
    model = incoming
    if existing:
        model = ProductOut(
            **{
                **ProductOut.model_validate(existing).model_dump(),
                **incoming.model_dump(exclude_unset=True),
            }
        )
    return (existing.id if existing else None), model.model_dump(), model


def _serialize(analysis: PurchaseAnalysis) -> PurchaseAnalysisOut:
    return PurchaseAnalysisOut(
        id=analysis.id,
        product=ProductOut.model_validate(analysis.product_snapshot),
        price=int(analysis.price),
        assessment=PurchaseAssessmentOut.model_validate(analysis.assessment),
        created_at=analysis.created_at.isoformat(),
    )


def analyze(
    db: Session, user: User, payload: PurchaseAnalysisInput
) -> PurchaseAnalysisOut:
    product_id, product_dict, product_model = _resolve(db, payload)
    profile, _ = profile_out(db, user)
    transactions = db.scalars(
        select(Transaction).where(Transaction.user_id == user.id)
    ).all()
    goals = db.scalars(select(Goal).where(Goal.user_id == user.id)).all()

    assessment = assess_purchase(
        product=product_dict,
        price=int(payload.price),
        monthly_income=int(profile.monthly_income),
        settings=dict(profile.settings or {}),
        balance=int(profile.current_balance),
        transactions=transactions,
        goals=goals,
    )
    assessment_model = PurchaseAssessmentOut.model_validate(assessment)

    analysis = PurchaseAnalysis(
        user_id=user.id,
        product_id=product_id,
        product_snapshot=product_model.model_dump(by_alias=True),
        price=int(payload.price),
        decision=assessment_model.decision,
        score=assessment_model.score,
        assessment=assessment_model.model_dump(by_alias=True),
    )
    db.add(analysis)
    db.commit()
    db.refresh(analysis)
    return _serialize(analysis)


def list_analyses(db: Session, user: User, limit: int = 20) -> list[PurchaseAnalysisOut]:
    rows = db.scalars(
        select(PurchaseAnalysis)
        .where(PurchaseAnalysis.user_id == user.id)
        .order_by(PurchaseAnalysis.created_at.desc())
        .limit(min(50, max(1, limit)))
    ).all()
    return [_serialize(row) for row in rows]


def _get_analysis(db: Session, user: User, analysis_id: str) -> PurchaseAnalysis:
    analysis = db.scalar(
        select(PurchaseAnalysis).where(
            PurchaseAnalysis.id == analysis_id, PurchaseAnalysis.user_id == user.id
        )
    )
    if not analysis:
        raise AppError("Không tìm thấy phân tích mua hàng.", 404)
    return analysis


def record_purchase(
    db: Session, user: User, payload: PurchaseRecordInput
) -> PurchaseRecordOut:
    if not payload.confirm:
        raise AppError(
            "Cần xác nhận trước khi ghi nhận giao dịch tài chính.", 428, "confirmation_required"
        )

    analysis = _get_analysis(db, user, payload.analysis_id)
    if analysis.recorded_transaction_id:
        raise AppError("Phân tích này đã được ghi nhận thành giao dịch.", 409, "already_recorded")

    profile, _ = profile_out(db, user)
    price = int(analysis.price)
    if price > int(profile.current_balance):
        raise AppError("Số dư không đủ để ghi nhận giao dịch này.", 400, "insufficient_balance")

    product = ProductOut.model_validate(analysis.product_snapshot)
    transaction = Transaction(
        user_id=user.id,
        title=payload.title or f"Mua {product.name}",
        amount=price,
        type="expense",
        category_id=PRODUCT_CATEGORY_TO_TRANSACTION.get(product.category, "other"),
        # Local calendar date (same as the rest of the finance code). The UTC date is a day
        # behind in Vietnam between 00:00 and 07:00.
        date=dt.date.today(),
        note="Ghi nhận từ Purchase Coach",
        merchant=product.brand,
    )
    db.add(transaction)
    db.flush()
    profile.current_balance = int(profile.current_balance) - price
    analysis.recorded_transaction_id = transaction.id
    analysis.recorded_at = utcnow()
    db.commit()
    db.refresh(transaction)

    snapshot: FinanceSnapshot = snapshot_out(db, user)
    return PurchaseRecordOut(transaction_id=transaction.id, snapshot=snapshot)


def whatif(db: Session, user: User, payload: WhatIfInput) -> WhatIfOut:
    from app.services.finance.analytics import run_whatif

    profile, _ = profile_out(db, user)
    transactions = db.scalars(
        select(Transaction).where(Transaction.user_id == user.id)
    ).all()
    goals = db.scalars(select(Goal).where(Goal.user_id == user.id)).all()

    product_dict = None
    if payload.product_id:
        product = db.get(Product, payload.product_id)
        if product:
            product_dict = ProductOut.model_validate(product).model_dump()

    raw = run_whatif(
        user_id=user.id,
        profile=profile,
        balance=int(profile.current_balance),
        transactions=transactions,
        goals=goals,
        params=payload.model_dump(),
        product=product_dict,
    )
    return WhatIfOut.model_validate(raw)
