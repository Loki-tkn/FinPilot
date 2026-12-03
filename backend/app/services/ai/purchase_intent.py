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

# Matches e.g. "35 triệu", "34,99 triệu", "34tr9", "3 triệu rưỡi", "1 tỷ 2", "25 củ"
_PRICE_BIG_RE = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*(tỷ|tỉ|ty|triệu|trieu|tr|củ)(?![a-zà-ỹ])(?:\s*(rưỡi|ruoi|\d{1,3}(?!\d)))?",
    flags=re.IGNORECASE,
)
_UNIT_VALUE = {"tỷ": 1_000_000_000, "tỉ": 1_000_000_000, "ty": 1_000_000_000}
_PRICE_K_RE = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*(?:k|nghìn|ngàn|nghin|ngan)(?![a-zà-ỹ])(?:\s*(rưỡi|ruoi))?",
    flags=re.IGNORECASE,
)
_PRICE_VND_RE = re.compile(r"\b(\d{1,3}(?:[.,]\d{3}){1,3}|\d{6,11})\s*(?:đ|vnd|vnđ|d)?\b", flags=re.IGNORECASE)


def _price_match(text: str) -> re.Match[str] | None:
    return _PRICE_BIG_RE.search(text) or _PRICE_K_RE.search(text)


def extract_price_vnd(text: str) -> int | None:
    """Extract an approximate VND price from Vietnamese user text."""
    m = _PRICE_BIG_RE.search(text)
    if m:
        whole = float(m.group(1).replace(",", "."))
        unit = _UNIT_VALUE.get(m.group(2).lower(), 1_000_000)
        value = whole * unit
        tail = (m.group(3) or "").lower()
        if tail in ("rưỡi", "ruoi"):
            # "3 triệu rưỡi" -> 3.5M
            value += unit / 2
        elif tail:
            # "34tr9" -> 34.9M, "2tr500" -> 2.5M, "1 tỷ 2" -> 1.2B
            value += int(tail) * unit / (10 ** len(tail))
        return int(round(value))

    m = _PRICE_K_RE.search(text)
    if m:
        whole = float(m.group(1).replace(",", "."))
        value = whole * 1_000
        if (m.group(2) or "").lower() in ("rưỡi", "ruoi"):
            value += 500
        return int(round(value))

    for m in _PRICE_VND_RE.finditer(text):
        digits = re.sub(r"[.,]", "", m.group(1))
        if digits.isdigit():
            val = int(digits)
            if val >= 50_000:
                return val
    return None


# Distinctive, unambiguous brand/product words. Generic words ("laptop", "apple", "air")
# are excluded because they would map different products to the same catalogue item.
_BRAND_KEYWORDS: dict[str, tuple[str, ...]] = {
    "prod-iphone-16-pro": ("iphone",),
    "prod-macbook-air-m3": ("macbook",),
    "prod-sony-xm5": ("sony",),
    "prod-apple-watch-10": ("apple watch",),
    "prod-ielts-course": ("ielts",),
    "prod-camera": ("fujifilm",),
}


def _match_by_brand_keyword(lowered: str, products: list[Product]) -> Product | None:
    """Resolve e.g. 'có nên mua iPhone không?' to the single catalogue iPhone."""
    by_id = {product.id: product for product in products}
    hits = [
        by_id[product_id]
        for product_id, words in _BRAND_KEYWORDS.items()
        if product_id in by_id
        and any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", lowered) for w in words)
    ]
    return hits[0] if len(hits) == 1 else None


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
    if best is None:
        best = _match_by_brand_keyword(lowered, products)
    return best


# Follow-up / what-if phrasing: "còn X 3 triệu thì sao", "vậy nếu ... thì sao", "... được không".
_FOLLOW_UP_CUES = ("thì sao", "thi sao", "được không", "duoc khong", "ổn không", "on khong", "thế nào", "sao nhỉ")
_FOLLOW_UP_PREFIXES = ("còn ", "con ", "vậy ", "vay ", "thế còn", "the con", "nếu ", "neu ", "thế ", "the ")
# Messages about these topics mention amounts without being purchases
# ("nếu lương 30 triệu thì sao"), so they must not be treated as purchase follow-ups.
_NON_PURCHASE_TOPICS = (
    "thu nhập", "lương", "tiết kiệm", "để dành", "mục tiêu", "ngân sách", "chi tiêu",
    "nợ", "vay", "trả góp", "đầu tư", "quỹ", "số dư",
)
_LEADING_FILLER_RE = re.compile(
    r"^(?:(?:thế|vậy|còn|nếu|tôi|mình|em|anh|chị|muốn|định|có|nên|mua|sắm|một|cái|chiếc|bộ|đôi|con|"
    r"giá|khoảng|tầm|tầm giá|với|thì|là)\s+)+",
    flags=re.IGNORECASE,
)


def extract_product_phrase(text: str) -> str | None:
    """Best-effort product name from free text, e.g. 'còn Vợt cầu lông 3 triệu rưỡi' -> 'Vợt cầu lông'."""
    m = _price_match(text)
    head = text[: m.start()] if m else text
    head = re.split(r"[?!.,;:\n]", head)[-1]
    for cue in _FOLLOW_UP_CUES:
        head = re.sub(re.escape(cue), " ", head, flags=re.IGNORECASE)
    head = re.sub(r"\bgiá\s*$", "", head.strip(), flags=re.IGNORECASE).strip()
    head = _LEADING_FILLER_RE.sub("", head).strip()
    head = re.sub(r"\s+(?:giá|khoảng|tầm|với)$", "", head, flags=re.IGNORECASE).strip()
    if len(head) < 2 or len(head) > 80 or not re.search(r"[a-zà-ỹ]", head, flags=re.IGNORECASE):
        return None
    return head[0].upper() + head[1:]


def _is_purchase_follow_up(lowered: str, price: int | None, previous_was_purchase: bool) -> bool:
    if not price or any(topic in lowered for topic in _NON_PURCHASE_TOPICS):
        return False
    if previous_was_purchase:
        # Previous turn was a purchase question; a new message naming a price continues it.
        return True
    stripped = lowered.strip()
    return any(cue in lowered for cue in _FOLLOW_UP_CUES) and any(
        stripped.startswith(prefix) for prefix in _FOLLOW_UP_PREFIXES
    )


def detect_purchase_intent(
    db: Session, text: str, *, previous_user_text: str | None = None
) -> dict[str, Any]:
    """Detect whether the message asks about buying something and extract product/price.

    ``previous_user_text`` lets short follow-ups ("còn vợt cầu lông 3 triệu rưỡi thì sao")
    inherit the purchase context of the previous question.
    """
    lowered = text.lower()
    has_keyword = any(kw in lowered for kw in _PURCHASE_KEYWORDS)
    price = extract_price_vnd(text)
    product = match_catalog_product(db, text)

    previous_was_purchase = False
    if previous_user_text and not has_keyword:
        prev_lower = previous_user_text.lower()
        previous_was_purchase = any(kw in prev_lower for kw in _PURCHASE_KEYWORDS) or (
            "mua" in prev_lower and extract_price_vnd(previous_user_text) is not None
        )

    is_purchase = (
        has_keyword
        or bool(product and "mua" in lowered)
        or _is_purchase_follow_up(lowered, price, previous_was_purchase)
    )
    if not is_purchase:
        return {"is_purchase": False, "price": price, "product": product}

    resolved_price = price or (int(product.price) if product else None)
    price_source = "message" if price else ("catalog" if product else None)
    return {
        "is_purchase": True,
        "price": resolved_price,
        "product": product,
        "price_source": price_source,
        "product_phrase": None if product else extract_product_phrase(text),
    }
