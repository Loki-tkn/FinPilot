from __future__ import annotations

from typing import Any

from pydantic import Field

from app.schemas.common import CamelModel


class ReceiptFieldOut(CamelModel):
    """An extracted value. ``value`` is null when it could not be read (never guessed)."""

    value: str | float | int | None = None
    confidence: float = Field(ge=0, le=1)
    needs_review: bool
    source: str | None = Field(default=None, description="OCR text the value was read from")


class ReceiptItemOut(CamelModel):
    name: str
    quantity: float | None = None
    unit_price: float | None = None
    amount: float | None = None
    discount: float | None = None
    confidence: float = Field(ge=0, le=1)


class ReceiptCheckOut(CamelModel):
    """Consistency check between extracted amounts (e.g. paid − change = total)."""

    name: str
    status: str  # ok | mismatch | info
    message: str


class OcrVariantOut(CamelModel):
    name: str
    psm: int
    words: int
    confidence: float
    chosen: bool = False


class OcrBoxOut(CamelModel):
    """One recognised text box exactly as the OCR engine returned it."""

    index: int = Field(description="Position in reading order")
    row: int = Field(description="Index of the line (visual row) it belongs to")
    text: str
    confidence: float = Field(ge=0, le=1)
    bbox: list[int] = Field(description="[left, top, right, bottom] in OCR page pixels")
    polygon: list[list[int]] = Field(default=[], description="4 corners [x, y] in OCR page pixels")


class OcrRawLineOut(CamelModel):
    """A visual row of the receipt: boxes side by side, left to right."""

    index: int
    text: str
    confidence: float = Field(ge=0, le=1)
    bbox: list[int] | None = None
    box_indexes: list[int] = []


class RawOcrOut(CamelModel):
    """Complete OCR output in reading order. Nothing is filtered out or corrected."""

    engine: str
    models: list[str] = []
    languages: str
    text: str
    lines: list[OcrRawLineOut]
    boxes: list[OcrBoxOut] = []
    mean_confidence: float = Field(ge=0, le=1)
    word_count: int
    page_width: int | None = Field(default=None, description="Size of the image the boxes refer to")
    page_height: int | None = None
    rotation: int = 0
    seconds: float | None = None


class ExtractedDataOut(CamelModel):
    """Fields parsed from ``rawOcr``. A field is null when it is not identifiable (never guessed)."""

    merchant: ReceiptFieldOut
    date: ReceiptFieldOut
    total: ReceiptFieldOut
    currency: ReceiptFieldOut
    subtotal: ReceiptFieldOut | None = None
    tax: ReceiptFieldOut | None = None
    discount: ReceiptFieldOut | None = None
    items: list[ReceiptItemOut] = []


class ReceiptScanOut(CamelModel):
    scan_id: str
    engine: str
    languages: str
    ocr_confidence: float = Field(ge=0, le=1)
    merchant: ReceiptFieldOut
    date: ReceiptFieldOut
    total: ReceiptFieldOut
    currency: ReceiptFieldOut
    category: ReceiptFieldOut
    # Total in VND when the receipt currency is VND; null otherwise (no conversion is invented).
    amount_vnd: int | None = None
    items: list[ReceiptItemOut]
    # Subtotal, discount, tax, service, paid (cash/card given) and change – read, never computed.
    summary: dict[str, ReceiptFieldOut] = {}
    tax_included: bool = False
    checks: list[ReceiptCheckOut] = []
    # Money values printed on the receipt (largest first). Shown as pick-one suggestions when
    # the total line could not be read; never applied automatically.
    amount_candidates: list[ReceiptFieldOut] = []
    review_fields: list[str]
    warnings: list[str]
    raw_text: str
    preprocessing: list[str] = []
    ocr_variants: list[OcrVariantOut] = []
    raw_ocr: RawOcrOut | None = None
    extracted_data: ExtractedDataOut | None = None
    scanned_at: str


class ReceiptDebugOut(CamelModel):
    """Stored OCR text and extraction of one scan (for debugging wrong reads)."""

    scan_id: str
    created_at: str
    filename: str | None = None
    provider: str
    confidence: float
    extraction: dict[str, Any]


class OcrStatusOut(CamelModel):
    available: bool
    engine: str | None = None
    version: str | None = None
    languages: list[str] = []
    models: list[str] = []
    models_loaded: bool | None = None
    cache_dir: str | None = None
    reason: str | None = None
