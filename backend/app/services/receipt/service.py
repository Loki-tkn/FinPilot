"""Receipt scan orchestration: OCR (several passes) → quality gates → compare & parse →
validate → persist a debug record.

The scan never creates a transaction. The user reviews the extracted fields and saves
through the regular ``POST /transactions`` endpoint.
"""
from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import ProductScan, User
from app.schemas.receipt import (
    ExtractedDataOut,
    OcrBoxOut,
    OcrRawLineOut,
    OcrVariantOut,
    RawOcrOut,
    ReceiptCheckOut,
    ReceiptDebugOut,
    ReceiptFieldOut,
    ReceiptItemOut,
    ReceiptScanOut,
)
from app.services.receipt import engine
from app.services.receipt.ocr import OcrResult
from app.services.receipt.parser import SUMMARY_KINDS, Field, Line, fold, parse_receipt, parse_variants

logger = logging.getLogger("finpilot.receipt")

# Words that show the image is a receipt even if no field could be extracted.
_RECEIPT_KEYWORDS = (
    "total", "tong cong", "tong tien", "thanh tien", "thanh toan", "hoa don", "receipt", "invoice",
    "cashier", "thu ngan", "subtotal", "tam tinh", "change", "tien thua", "amount", "qty", "so luong",
)

MIN_WORDS = 4
UNREADABLE_CONFIDENCE = 0.5
LOW_QUALITY_CONFIDENCE = 0.7
# Generous limits only guard against pathological images; a long receipt is ~3–6k chars.
MAX_RAW_TEXT = 30000
MAX_RAW_BOXES = 3000
MAX_VARIANT_TEXT = 4000  # per OCR pass in the debug record


def build_raw_ocr(result: OcrResult) -> RawOcrOut:
    """Complete OCR output in reading order (every line and box, low-confidence ones too)."""
    lines: list[OcrRawLineOut] = []
    for i, line in enumerate(result.lines):
        lines.append(
            OcrRawLineOut(
                index=i,
                text=line.text,
                confidence=round(max(0.0, min(1.0, line.confidence)), 3),
                bbox=list(line.bbox) if line.bbox else None,
                box_indexes=[segment.index for segment in line.segments],
            )
        )
    boxes = [
        OcrBoxOut(
            index=s.index,
            row=s.row,
            text=s.text,
            confidence=round(max(0.0, min(1.0, s.confidence)), 3),
            bbox=list(s.bbox),
            polygon=[list(point) for point in s.polygon],
        )
        for s in result.segments[:MAX_RAW_BOXES]
    ]
    info = result.engine_info
    models = [str(info[key]) for key in ("detModel", "recModel") if info.get(key)]
    return RawOcrOut(
        engine=result.engine,
        models=models,
        languages=result.languages,
        text=result.text[:MAX_RAW_TEXT],
        lines=lines,
        boxes=boxes,
        mean_confidence=round(max(0.0, min(1.0, result.mean_confidence)), 3),
        word_count=result.word_count,
        page_width=info.get("pageWidth") or result.width,
        page_height=info.get("pageHeight") or result.height,
        rotation=int(info.get("rotation") or 0),
        seconds=info.get("seconds"),
    )


def _field_out(field: Field) -> ReceiptFieldOut:
    return ReceiptFieldOut(
        value=field.value,
        confidence=round(max(0.0, min(1.0, field.confidence)), 3),
        needs_review=field.needs_review,
        source=(field.source or None) and str(field.source)[:200],
    )


def scan_receipt(db: Session, user: User, *, image: bytes, filename: str | None) -> ReceiptScanOut:
    result = engine.run_ocr(image)

    if result.word_count < MIN_WORDS:
        raise AppError(
            "Không tìm thấy chữ trên ảnh. Hãy chụp toàn bộ hóa đơn, đủ sáng và không bị che.",
            422,
            "ocr_no_text",
        )
    if result.mean_confidence < UNREADABLE_CONFIDENCE:
        raise AppError(
            "Ảnh quá mờ hoặc chất lượng thấp nên không đọc được hóa đơn "
            f"(độ tin cậy OCR {round(result.mean_confidence * 100)}%). "
            "Hãy chụp lại gần hơn, giữ máy ổn định và đủ ánh sáng.",
            422,
            "image_unreadable",
        )

    usable = [v for v in result.variants if v.word_count >= MIN_WORDS]
    if usable:
        # Compare all OCR passes field by field instead of trusting a single one.
        parsed = parse_variants(
            [(f"{v.name}/psm{v.psm}", [Line(line.text, line.confidence) for line in v.lines]) for v in usable]
        )
    else:
        parsed = parse_receipt([Line(line.text, line.confidence) for line in result.lines])

    all_text = fold("\n".join(v.text for v in usable) or result.text)
    looks_like_receipt = any(keyword in all_text for keyword in _RECEIPT_KEYWORDS)
    nothing_extracted = (
        parsed.total.value is None
        and parsed.date.value is None
        and parsed.currency.value is None
        and not parsed.items
        and not parsed.amount_candidates
    )
    if nothing_extracted and not looks_like_receipt:
        raise AppError(
            "Ảnh có chữ nhưng không giống hóa đơn (không thấy tổng tiền, ngày hay đơn giá). "
            "Hãy chọn đúng ảnh hóa đơn hoặc nhập giao dịch thủ công.",
            422,
            "receipt_not_detected",
        )

    warnings = list(result.warnings)
    if nothing_extracted:
        warnings.append(
            "Ảnh giống hóa đơn nhưng OCR không đọc được số tiền, ngày hay đơn vị tiền. "
            "Hãy chụp lại rõ hơn hoặc điền thông tin theo văn bản OCR bên dưới."
        )
    if result.mean_confidence < LOW_QUALITY_CONFIDENCE:
        warnings.append("Chất lượng ảnh chưa tốt; hãy kiểm tra kỹ các trường được đánh dấu.")
    warnings.extend(parsed.warnings)
    if parsed.currency.value not in (None, "VND"):
        warnings.append(
            f"Hóa đơn dùng {parsed.currency.value}. FinPilot lưu giao dịch bằng VND, "
            "hãy nhập số tiền đã quy đổi."
        )
    warnings = list(dict.fromkeys(warnings))

    amount_vnd: int | None = None
    if parsed.currency.value == "VND" and isinstance(parsed.total.value, int):
        amount_vnd = parsed.total.value

    fields = {
        "merchant": _field_out(parsed.merchant),
        "date": _field_out(parsed.date),
        "total": _field_out(parsed.total),
        "currency": _field_out(parsed.currency),
        "category": _field_out(parsed.category),
    }
    summary = {kind: _field_out(parsed.summary[kind]) for kind in SUMMARY_KINDS if kind in parsed.summary}
    items = [
        ReceiptItemOut(
            name=item.name,
            quantity=item.quantity,
            unit_price=item.unit_price,
            amount=item.amount,
            discount=item.discount,
            confidence=item.confidence,
        )
        for item in parsed.items
    ]
    checks = [ReceiptCheckOut(name=c.name, status=c.status, message=c.message) for c in parsed.checks]
    chosen = result.best_variant
    variants_out = [
        OcrVariantOut(
            name=v.name,
            psm=v.psm,
            words=v.word_count,
            confidence=v.mean_confidence,
            chosen=f"{v.name}/psm{v.psm}" == chosen,
        )
        for v in result.variants
    ]
    candidates = [_field_out(candidate) for candidate in parsed.amount_candidates]
    raw_ocr = build_raw_ocr(result)
    extracted = ExtractedDataOut(
        merchant=fields["merchant"],
        date=fields["date"],
        total=fields["total"],
        currency=fields["currency"],
        subtotal=summary.get("subtotal"),
        tax=summary.get("tax"),
        discount=summary.get("discount"),
        items=items,
    )

    # Debug record in the existing scans table (user-scoped, deleted with the user): raw OCR
    # text of every pass plus the structured result, so wrong reads can be investigated.
    record = ProductScan(
        user_id=user.id,
        product_id=None,
        source="receipt",
        confidence=round(result.mean_confidence, 2),
        attributes=[
            {"label": name, "value": "" if f.value is None else str(f.value)} for name, f in fields.items()
        ],
        image_filename=(filename or None) and filename[:255],
        provider=result.engine,
        raw_extraction={
            # Complete OCR output (lines + boxes with bbox/confidence) and the parsed fields.
            "rawOcr": raw_ocr.model_dump(by_alias=True),
            "extractedData": extracted.model_dump(by_alias=True),
            "engineInfo": result.engine_info,
            "fields": {name: f.model_dump(by_alias=True) for name, f in fields.items()},
            "summary": {name: f.model_dump(by_alias=True) for name, f in summary.items()},
            "items": [item.model_dump(by_alias=True) for item in items],
            "checks": [check.model_dump(by_alias=True) for check in checks],
            "warnings": warnings,
            "amountCandidates": [c.model_dump(by_alias=True) for c in candidates],
            "rawText": result.text[:MAX_RAW_TEXT],
            "chosenVariant": chosen,
            "preprocessing": result.preprocessing,
            "variants": [
                {
                    "name": v.name,
                    "psm": v.psm,
                    "words": v.word_count,
                    "meanConfidence": v.mean_confidence,
                    "lines": [{"text": line.text, "confidence": line.confidence} for line in v.lines][:200],
                    "text": v.text[:MAX_VARIANT_TEXT],
                }
                for v in result.variants
            ],
            "languages": result.languages,
            "blurScore": result.blur_score,
            "wordCount": result.word_count,
            "imageSize": [result.width, result.height],
        },
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    return ReceiptScanOut(
        scan_id=record.id,
        engine=result.engine,
        languages=result.languages,
        ocr_confidence=round(result.mean_confidence, 3),
        amount_vnd=amount_vnd,
        items=items,
        summary=summary,
        tax_included=parsed.tax_included,
        checks=checks,
        amount_candidates=candidates,
        review_fields=parsed.review_fields,
        warnings=warnings,
        raw_text=result.text[:MAX_RAW_TEXT],
        preprocessing=result.preprocessing,
        ocr_variants=variants_out,
        raw_ocr=raw_ocr,
        extracted_data=extracted,
        scanned_at=record.created_at.isoformat(),
        **fields,
    )


def get_scan_debug(db: Session, user: User, scan_id: str) -> ReceiptDebugOut:
    """The stored OCR text and extraction of one of the caller's receipt scans."""
    record = db.scalar(
        select(ProductScan).where(
            ProductScan.id == scan_id, ProductScan.user_id == user.id, ProductScan.source == "receipt"
        )
    )
    if record is None:
        raise AppError("Không tìm thấy lần quét hóa đơn.", 404)
    return ReceiptDebugOut(
        scan_id=record.id,
        created_at=record.created_at.isoformat(),
        filename=record.image_filename,
        provider=record.provider,
        confidence=record.confidence,
        extraction=dict(record.raw_extraction or {}),
    )
