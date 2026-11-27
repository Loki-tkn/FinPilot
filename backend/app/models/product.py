from __future__ import annotations

import datetime as dt
from typing import Any

from sqlalchemy import JSON, BigInteger, DateTime, Float, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin


class Product(Base):
    __tablename__ = "products"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    brand: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    category_label: Mapped[str] = mapped_column(String(80), nullable=False)
    price: Mapped[int] = mapped_column(BigInteger, nullable=False)
    emoji: Mapped[str] = mapped_column(String(16), default="📦", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    intent: Mapped[str] = mapped_column(String(10), default="want", nullable=False)
    lifespan_months: Mapped[int] = mapped_column(BigInteger, default=36, nullable=False)


class ProductScan(IdMixin, TimestampMixin, Base):
    __tablename__ = "product_scans"
    __table_args__ = (Index("ix_product_scans_user_created", "user_id", "created_at"),)

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    product_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("products.id"), nullable=True
    )
    source: Mapped[str] = mapped_column(String(10), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    attributes: Mapped[list[dict[str, str]]] = mapped_column(JSON, default=list, nullable=False)
    image_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    provider: Mapped[str] = mapped_column(String(40), default="heuristic", nullable=False)
    raw_extraction: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


class PurchaseAnalysis(IdMixin, TimestampMixin, Base):
    __tablename__ = "purchase_analyses"
    __table_args__ = (Index("ix_purchase_analyses_user_created", "user_id", "created_at"),)

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    product_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("products.id"), nullable=True
    )
    product_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    price: Mapped[int] = mapped_column(BigInteger, nullable=False)
    decision: Mapped[str] = mapped_column(String(24), nullable=False)
    score: Mapped[int] = mapped_column(BigInteger, nullable=False)
    assessment: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    recorded_transaction_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True
    )
    recorded_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
