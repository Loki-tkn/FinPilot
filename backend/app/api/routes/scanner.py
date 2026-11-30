from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.errors import AppError
from app.core.rate_limit import check_rate_limit
from app.db.session import get_db
from app.models import User
from app.schemas.product import ScanResultOut
from app.services.vision import service

router = APIRouter(prefix="/scanner", tags=["scanner"])


def detect_image_mime(data: bytes) -> str | None:
    """Validate image file signatures (JPEG, PNG, WebP, GIF) via magic bytes."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    return None


@router.post("/scan", response_model=ScanResultOut)
async def scan_product(
    file: UploadFile | None = File(default=None),
    name: str | None = Form(default=None),
    price: int | None = Form(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ScanResultOut:
    check_rate_limit(user.id, "scanner", settings.ai_rate_limit_per_hour)

    image: bytes | None = None
    detected_mime: str | None = None
    if file is not None:
        image = await file.read()
        if not image:
            image = None
        if image and len(image) > settings.max_upload_bytes:
            raise AppError("Hình ảnh tối đa 8MB.", 413)
        if image:
            detected_mime = detect_image_mime(image)
            if not detected_mime:
                raise AppError(
                    "Vui lòng chọn tệp hình ảnh hợp lệ (JPG, PNG, WebP).",
                    422,
                    "validation_error",
                )

    trimmed = (name or "").strip() or None
    if price is not None and price < 0:
        raise AppError("Giá sản phẩm không hợp lệ.", 422, "validation_error")

    return await run_in_threadpool(
        service.scan,
        db,
        user,
        image=image,
        filename=file.filename if file else None,
        content_type=detected_mime or (file.content_type if file else None),
        name=trimmed,
        price=price,
    )
