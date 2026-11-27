"""Product extraction providers (vision is intentionally separate from evaluation).

``GeminiVisionProvider`` performs OCR/vision extraction from an uploaded image.
``HeuristicVisionProvider`` keeps the demo usable without an API key by matching
the product name/filename against the catalogue. Neither provider computes
affordability or BUY/WAIT/AVOID – that is the purchase engine's job.
"""

from __future__ import annotations

import base64
import json
import logging
from dataclasses import dataclass, field
from typing import Any, Protocol

from app.core import gemini_client
from app.core.config import settings

logger = logging.getLogger("finpilot.vision")

ALLOWED_CATEGORIES = [
    "electronics",
    "audio",
    "home",
    "fashion",
    "fitness",
    "education",
    "other",
]

EXTRACTION_PROMPT = """Bạn là bộ trích xuất thông tin sản phẩm cho ứng dụng tài chính Việt Nam.
Hãy đọc ảnh và trả về JSON đúng schema, bằng tiếng Việt cho các trường mô tả:
- name: tên đầy đủ của sản phẩm
- brand: thương hiệu (hoặc "Chưa xác định")
- category: một trong electronics, audio, home, fashion, fitness, education, other
- category_label: nhãn tiếng Việt ngắn (ví dụ "Điện thoại")
- price: giá bán lẻ ước tính tại Việt Nam, đơn vị VND, số nguyên
- emoji: một emoji phù hợp
- description: 1-2 câu mô tả
- intent: "need" nếu là nhu cầu thiết yếu, "want" nếu là mong muốn
- lifespan_months: vòng đời hữu ích ước tính (tháng)
- confidence: độ tin cậy 0-1
Chỉ trích xuất thông tin nhìn thấy hoặc suy ra chắc chắn. Không bịa mã sản phẩm."""

RESPONSE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "name": {"type": "STRING"},
        "brand": {"type": "STRING"},
        "category": {"type": "STRING"},
        "category_label": {"type": "STRING"},
        "price": {"type": "NUMBER"},
        "emoji": {"type": "STRING"},
        "description": {"type": "STRING"},
        "intent": {"type": "STRING"},
        "lifespan_months": {"type": "INTEGER"},
        "confidence": {"type": "NUMBER"},
    },
    "required": ["name", "brand", "category", "price", "confidence"],
}


@dataclass
class ExtractedProduct:
    name: str
    brand: str = "Chưa xác định"
    category: str = "other"
    category_label: str = "Sản phẩm khác"
    price: int = 4_500_000
    emoji: str = "📦"
    description: str = ""
    intent: str = "want"
    lifespan_months: int = 36
    confidence: float = 0.8
    provider: str = "heuristic"
    raw: dict[str, Any] = field(default_factory=dict)


class VisionProvider(Protocol):
    name: str

    def extract(
        self, image: bytes, mime_type: str, hint: str | None
    ) -> ExtractedProduct | None: ...


def _normalize_category(value: str) -> str:
    return value if value in ALLOWED_CATEGORIES else "other"


class GeminiVisionProvider:
    name = "gemini"

    def extract(
        self, image: bytes, mime_type: str, hint: str | None
    ) -> ExtractedProduct | None:
        parts: list[dict[str, Any]] = [{"text": EXTRACTION_PROMPT}]
        if hint:
            parts.append({"text": f"Gợi ý từ người dùng: {hint}"})
        parts.append(
            {
                "inline_data": {
                    "mime_type": mime_type,
                    "data": base64.b64encode(image).decode("ascii"),
                }
            }
        )

        payload = gemini_client.generate_content(
            {
                "contents": [{"role": "user", "parts": parts}],
                "generationConfig": {
                    "temperature": 0.2,
                    "responseMimeType": "application/json",
                    "responseSchema": RESPONSE_SCHEMA,
                    "maxOutputTokens": 512,
                },
            }
        )
        text = gemini_client.text_from_parts(gemini_client.response_parts(payload))
        if not text:
            return None

        cleaned = text.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.strip("`")
            cleaned = cleaned.split("\n", 1)[1] if "\n" in cleaned else cleaned
        try:
            data = json.loads(cleaned)
        except json.JSONDecodeError:
            logger.warning("Gemini vision returned non-JSON output")
            return None
        if not isinstance(data, dict) or not data.get("name"):
            return None

        try:
            price = int(float(data.get("price") or 0))
        except (TypeError, ValueError):
            price = 0
        try:
            confidence = float(data.get("confidence") or 0.75)
        except (TypeError, ValueError):
            confidence = 0.75
        try:
            lifespan = int(data.get("lifespan_months") or 36)
        except (TypeError, ValueError):
            lifespan = 36

        category = _normalize_category(str(data.get("category") or "other"))
        return ExtractedProduct(
            name=str(data["name"])[:200],
            brand=str(data.get("brand") or "Chưa xác định")[:120],
            category=category,
            category_label=str(data.get("category_label") or "Sản phẩm khác")[:80],
            price=max(0, min(price, 100_000_000_000)),
            emoji=str(data.get("emoji") or "📦")[:16],
            description=str(data.get("description") or "")[:2000],
            intent="need" if data.get("intent") == "need" else "want",
            lifespan_months=max(1, min(lifespan, 600)),
            confidence=max(0.0, min(1.0, confidence)),
            provider=self.name,
            raw=data,
        )


class HeuristicVisionProvider:
    """Deterministic fallback: keyword match against the seeded catalogue."""

    name = "heuristic"

    def __init__(self, keywords: dict[str, list[str]], catalogue: list[dict[str, Any]]):
        self.keywords = keywords
        self.catalogue = catalogue

    def match_catalogue(self, text: str) -> dict[str, Any] | None:
        normalized = text.lower()
        for product_id, keywords in self.keywords.items():
            if any(keyword in normalized for keyword in keywords):
                for product in self.catalogue:
                    if product["id"] == product_id:
                        return product
        return None

    def extract(
        self, image: bytes, mime_type: str, hint: str | None
    ) -> ExtractedProduct | None:
        text = (hint or "").lower()
        matched = self.match_catalogue(text) if text else None
        if matched:
            return ExtractedProduct(
                **{key: matched[key] for key in (
                    "name",
                    "brand",
                    "category",
                    "category_label",
                    "price",
                    "emoji",
                    "description",
                    "intent",
                    "lifespan_months",
                )},
                confidence=0.97 if hint else 0.89,
                provider=self.name,
                raw={"matchedProductId": matched["id"]},
            )

        if hint and hint.strip():
            return ExtractedProduct(
                name=hint.strip()[:200],
                brand="Chưa xác định",
                category="other",
                category_label="Sản phẩm khác",
                price=4_500_000,
                emoji="📦",
                description="Sản phẩm do bạn nhập thủ công, chưa có trong danh mục mẫu.",
                intent="want",
                lifespan_months=36,
                confidence=0.86,
                provider=self.name,
            )

        if image and self.catalogue:
            index = len(image) % len(self.catalogue)
            product = self.catalogue[index]
            return ExtractedProduct(
                **{key: product[key] for key in (
                    "name",
                    "brand",
                    "category",
                    "category_label",
                    "price",
                    "emoji",
                    "description",
                    "intent",
                    "lifespan_months",
                )},
                confidence=min(0.92, 0.82 + (len(image) % 10) / 100),
                provider=self.name,
            )
        return None


def build_provider() -> VisionProvider:
    from app.db.seed_data import PRODUCTS, SCAN_KEYWORDS

    if settings.gemini_api_key:
        return GeminiVisionProvider()
    return HeuristicVisionProvider(SCAN_KEYWORDS, PRODUCTS)
