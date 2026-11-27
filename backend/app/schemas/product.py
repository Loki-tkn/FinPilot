from __future__ import annotations

from typing import Literal

from pydantic import Field

from app.schemas.common import PRODUCT_CATEGORIES, CamelModel

ProductCategory = Literal[
    "electronics", "audio", "home", "fashion", "fitness", "education", "other"
]
PurchaseIntent = Literal["need", "want"]


class ProductOut(CamelModel):
    id: str = Field(max_length=64)
    name: str = Field(min_length=1, max_length=200)
    brand: str = Field(default="Chưa xác định", max_length=120)
    category: ProductCategory = "other"
    category_label: str = Field(default="Sản phẩm khác", max_length=80)
    price: int = Field(ge=0, le=100_000_000_000)
    emoji: str = Field(default="📦", max_length=16)
    description: str = Field(default="", max_length=2000)
    intent: PurchaseIntent = "want"
    lifespan_months: int = Field(default=36, ge=1, le=600)


class ScanAttribute(CamelModel):
    label: str
    value: str


class ScanResultOut(CamelModel):
    product: ProductOut
    confidence: float = Field(ge=0, le=1)
    source: Literal["image", "manual"]
    scanned_at: str
    attributes: list[ScanAttribute]
    scan_id: str | None = None
    provider: str = "heuristic"
