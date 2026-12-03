"""Choose the receipt OCR engine: PaddleOCR (primary) with an optional Tesseract fallback."""
from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager

from app.core.config import settings
from app.core.errors import AppError
from app.services.receipt import ocr, paddle_ocr
from app.services.receipt.ocr import OcrResult

logger = logging.getLogger("finpilot.receipt")

FALLBACK_WARNING = (
    "PaddleOCR chưa sẵn sàng trên máy chủ nên lần quét này dùng Tesseract (kém chính xác hơn). "
    "Xem hướng dẫn cài đặt PaddleOCR trong README."
)


_override: str | None = None


def configured_engine() -> str:
    if _override:
        return _override
    return "tesseract" if settings.ocr_engine == "tesseract" else "paddle"


@contextmanager
def use_engine(name: str) -> Iterator[None]:
    """Temporarily select an engine ("paddle" / "tesseract"); for tests and dev scripts."""
    global _override
    if name not in ("paddle", "tesseract"):
        raise ValueError(f"unknown OCR engine {name!r}")
    previous, _override = _override, name
    try:
        yield
    finally:
        _override = previous


def _tesseract_available() -> bool:
    return ocr._resolve_tesseract_cmd() is not None


def run_ocr(data: bytes) -> OcrResult:
    if configured_engine() == "tesseract":
        return ocr.run_ocr(data)
    try:
        return paddle_ocr.run_ocr(data)
    except paddle_ocr.PaddleUnavailable as exc:
        if settings.ocr_fallback_tesseract and _tesseract_available():
            logger.warning("PaddleOCR unavailable (%s); falling back to Tesseract", exc)
            result = ocr.run_ocr(data)
            result.warnings.insert(0, FALLBACK_WARNING)
            return result
        raise AppError(
            "Chưa cài hoặc chưa tải được PaddleOCR trên máy chủ nên chưa thể đọc hóa đơn. "
            "Cài theo README (Python 3.13, pip install -r requirements-ocr.txt; lần đầu cần Internet "
            "để tải mô hình), sau đó khởi động lại backend. Bạn vẫn có thể nhập giao dịch thủ công.",
            503,
            "ocr_unavailable",
        ) from exc


def status() -> dict[str, object]:
    """Diagnostics for /scanner/ocr-status (no secrets)."""
    engine = configured_engine()
    paddle = paddle_ocr.status()
    tesseract = ocr.ocr_status()
    if engine == "paddle" and paddle["installed"] and not paddle["error"]:
        return {
            "available": True,
            "engine": paddle_ocr.ENGINE_NAME,
            "version": paddle["paddleocrVersion"],
            "languages": ["vi", "en"],
            "models": [paddle["detModel"], paddle["recModel"]],
            "modelsLoaded": paddle["loaded"],
            "cacheDir": paddle["modelDir"],
            "reason": None,
        }
    if engine == "paddle" and settings.ocr_fallback_tesseract and tesseract.get("available"):
        reason = "paddle_not_installed" if not paddle["installed"] else "paddle_load_failed"
        return {**tesseract, "engine": "tesseract", "reason": f"{reason}; using tesseract fallback"}
    if engine == "paddle":
        return {
            "available": False,
            "engine": paddle_ocr.ENGINE_NAME,
            "languages": [],
            "reason": "paddle_not_installed" if not paddle["installed"] else "paddle_load_failed",
        }
    return {**tesseract, "engine": "tesseract"}
