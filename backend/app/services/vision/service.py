"""Scan orchestration: extract → match catalogue → persist scan."""

from __future__ import annotations

import hashlib
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import gemini_client
from app.core.errors import AppError
from app.models import Product, ProductScan, User
from app.schemas.product import ProductOut, ScanAttribute, ScanResultOut
from app.services.vision.provider import (
    ExtractedProduct,
    GeminiVisionProvider,
    HeuristicVisionProvider,
    build_provider,
)

logger = logging.getLogger("finpilot.vision")


def _format_price(value: int) -> str:
    return f"{int(value):,}".replace(",", ".") + " ₫"


def _catalogue(db: Session) -> list[Product]:
    return list(db.scalars(select(Product)).all())


def _match_existing(db: Session, extraction: ExtractedProduct) -> Product | None:
    matched_id = extraction.raw.get("matchedProductId")
    if matched_id:
        product = db.get(Product, matched_id)
        if product:
            return product

    name = extraction.name.strip().lower()
    if not name:
        return None
    for product in _catalogue(db):
        if product.name.lower() == name:
            return product
    for product in _catalogue(db):
        if product.name.lower() in name or name in product.name.lower():
            return product
    return None


def _heuristic(db: Session) -> HeuristicVisionProvider:
    from app.db.seed_data import PRODUCTS, SCAN_KEYWORDS

    return HeuristicVisionProvider(SCAN_KEYWORDS, PRODUCTS)


def scan(
    db: Session,
    user: User,
    *,
    image: bytes | None,
    filename: str | None,
    content_type: str | None,
    name: str | None,
    price: int | None,
) -> ScanResultOut:
    hint = (name or "").strip()
    if not image and not hint:
        raise AppError("Hãy tải ảnh sản phẩm hoặc nhập tên sản phẩm.", 422, "validation_error")

    provider = build_provider() if image else _heuristic(db)
    extraction: ExtractedProduct | None = None

    if image and isinstance(provider, GeminiVisionProvider):
        mime_type = content_type or "image/jpeg"
        if not mime_type.startswith("image/"):
            raise AppError("Tệp tải lên phải là hình ảnh.", 422, "validation_error")
        try:
            extraction = provider.extract(image, mime_type, hint or filename)
        except gemini_client.GeminiError as exc:
            logger.warning("Vision provider failed, using heuristic fallback: %s", exc)
            extraction = None
        if extraction is None:
            provider = _heuristic(db)

    if extraction is None:
        extraction = provider.extract(
            image or b"", content_type or "image/jpeg", hint or filename
        )

    if extraction is None:
        raise AppError("Không nhận diện được sản phẩm. Thử nhập tên sản phẩm.", 422)

    if price and price > 0:
        extraction.price = int(price)

    existing = _match_existing(db, extraction)
    if existing:
        product = ProductOut.model_validate(existing)
        if price and price > 0:
            product.price = int(price)
        product_id = existing.id
    else:
        digest = hashlib.sha1(
            extraction.name.strip().lower().encode("utf-8")
        ).hexdigest()[:8]
        product = ProductOut(
            id=f"custom-{digest}",
            name=extraction.name,
            brand=extraction.brand,
            category=extraction.category,  # type: ignore[arg-type]
            category_label=extraction.category_label,
            price=max(0, extraction.price),
            emoji=extraction.emoji,
            description=extraction.description,
            intent=extraction.intent,  # type: ignore[arg-type]
            lifespan_months=extraction.lifespan_months,
        )
        product_id = None

    attributes = [
        ScanAttribute(label="Thương hiệu", value=product.brand),
        ScanAttribute(label="Danh mục", value=product.category_label),
        ScanAttribute(label="Giá tham khảo", value=_format_price(product.price)),
        ScanAttribute(label="Vòng đời ước tính", value=f"{product.lifespan_months} tháng"),
        ScanAttribute(label="Tình trạng", value="Mới 100% – có bảo hành"),
        ScanAttribute(
            label="Nguồn nhận diện",
            value="Nhập thủ công" if not image else "Hình ảnh sản phẩm",
        ),
    ]

    record = ProductScan(
        user_id=user.id,
        product_id=product_id,
        source="image" if image else "manual",
        confidence=round(max(0.0, min(0.99, extraction.confidence)), 2),
        attributes=[attribute.model_dump(by_alias=True) for attribute in attributes],
        image_filename=filename,
        provider=provider.name,
        raw_extraction=extraction.raw,
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    return ScanResultOut(
        product=product,
        confidence=record.confidence,
        source=record.source,  # type: ignore[arg-type]
        scanned_at=record.created_at.isoformat(),
        attributes=attributes,
        scan_id=record.id,
        provider=record.provider,
    )
