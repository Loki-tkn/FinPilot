from __future__ import annotations

from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.errors import AppError
from app.core.rate_limit import check_rate_limit
from app.db.session import get_db
from app.models import User
from app.schemas.receipt import OcrStatusOut, ReceiptDebugOut, ReceiptScanOut
from app.services.receipt import engine
from app.services.receipt import service

router = APIRouter(prefix="/scanner", tags=["scanner"])


def detect_image_mime(data: bytes) -> str | None:
    """Validate image file signatures (JPEG, PNG, WebP, GIF, BMP, TIFF) via magic bytes."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if data.startswith(b"BM"):
        return "image/bmp"
    if data.startswith((b"II*\x00", b"MM\x00*")):
        return "image/tiff"
    return None


@router.get("/ocr-status", response_model=OcrStatusOut)
def ocr_status(_: User = Depends(get_current_user)) -> OcrStatusOut:
    return OcrStatusOut.model_validate(engine.status())


@router.get("/receipts/{scan_id}", response_model=ReceiptDebugOut)
def receipt_scan_debug(
    scan_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReceiptDebugOut:
    """Raw OCR text (every pass) and structured extraction of one of your scans."""
    return service.get_scan_debug(db, user, scan_id)


@router.post("/receipt", response_model=ReceiptScanOut)
async def scan_receipt(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReceiptScanOut:
    """OCR a receipt image. Returns fields for review; does NOT create a transaction."""
    check_rate_limit(user.id, "scanner", settings.ai_rate_limit_per_hour)
    image = await file.read()
    if not image:
        raise AppError("Tệp ảnh rỗng. Vui lòng chọn lại ảnh hóa đơn.", 422, "validation_error")
    if len(image) > settings.max_upload_bytes:
        raise AppError("Hình ảnh tối đa 8MB.", 413)
    if not detect_image_mime(image):
        raise AppError(
            "Định dạng không được hỗ trợ. Hãy tải ảnh hóa đơn dạng JPG, PNG hoặc WebP "
            "(PDF và HEIC chưa được hỗ trợ).",
            415,
            "unsupported_media_type",
        )
    return await run_in_threadpool(
        service.scan_receipt, db, user, image=image, filename=file.filename
    )
