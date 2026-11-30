"""Purchase-intent detection and Vietnamese price extraction for Coach enforcement."""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Product

_PURCHASE_KEYWORDS = (
    "có nên mua",
    "nên mua",
    "mua được không",
    "đủ tiền mua",
    "mua nổi",
    "có nên sắm",
    "cân nhắc mua",
    "mua iphone",
    "mua macbook",
    "mua laptop",
    "mua tai nghe",
    "mua đồng hồ",
    "mua xe",
)

# Matches e.g. "35 triệu", "34,99 triệu", "34tr9", "2.500.000", "500k", "25 củ"
_PRICE_MILLION_RE = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*(?:triệu|tr|củ)(?:\s*(\d{1,3}))?",
    flags=re.IGNORECASE,
)
_PRICE_K_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:k|nghìn|ngàn)\b", flags=re.IGNORECASE)
_PRICE_VND_RE = re.compile(r"\b(\d{1,3}(?:[.,]\d{3}){1,3}|\d{6,11})\s*(?:đ|vnd|vnđ|d)?\b", flags=re.IGNORECASE)


def extract_price_vnd(text: str) -> int | None:
    """Extract an approximate VND price from Vietnamese user text."""
    m = _PRICE_MILLION_RE.search(text)
    if m:
        whole = float(m.group(1).replace(",", "."))
        frac_str = m.group(2)
        value = whole * 1_000_000
        if frac_str:
            # e.g. "34tr9" -> 34.9M, "2tr500" -> 2.5M
            scale = 10 ** (6 - len(frac_str))
            value += int(frac_str) * max(1, scale)
        return int(round(value))

    m = _PRICE_K_RE.search(text)
    if m:
        whole = float(m.group(1).replace(",", "."))
        return int(round(whole * 1_000))

    for m in _PRICE_VND_RE.finditer(text):
        digits = re.sub(r"[.,]", "", m.group(1))
        if digits.isdigit():
            val = int(digits)
            if val >= 50_000:
                return val
    return None


def match_catalog_product(db: Session, text: str) -> Product | None:
    """Find a matching catalogue product mentioned in the user message."""
    lowered = text.lower()
    products = list(db.scalars(select(Product)).all())
    # Exact or strong substring match first
    best: Product | None = None
    best_len = 0
    for product in products:
        pname = product.name.lower()
        # Check full name or meaningful prefix tokens (e.g. "iphone 16 pro max", "macbook air")
        tokens = [tok for tok in re.split(r"[\s\"']+", pname) if len(tok) >= 2]
        if pname in lowered:
            return product
        # Match first 2-3 identifying tokens (e.g., "iphone 16", "sony wh-1000xm5", "apple watch")
        for n in (4, 3, 2):
            if len(tokens) >= n:
                phrase = " ".join(tokens[:n])
                if phrase in lowered and len(phrase) > best_len:
                    best = product
                    best_len = len(phrase)
    return best


def detect_purchase_intent(db: Session, text: str) -> dict[str, Any]:
    """Detect whether the message asks about buying something and extract product/price."""
    lowered = text.lower()
    has_keyword = any(kw in lowered for kw in _PURCHASE_KEYWORDS)
    price = extract_price_vnd(text)
    product = match_catalog_product(db, text)

    if not has_keyword and not (product and "mua" in lowered):
        return {"is_purchase": False, "price": price, "product": product}

    resolved_price = price or (int(product.price) if product else None)
    return {
        "is_purchase": True,
        "price": resolved_price,
        "product": product,
    }
