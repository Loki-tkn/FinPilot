"""Local receipt OCR with PaddleOCR (official PP-OCRv6 models, no paid or remote OCR).

Pipeline: decode & validate image → orient/correct perspective/scale (Pillow) → split very
long receipts into overlapping tiles → PaddleOCR (text detection + recognition, document and
text-line orientation classifiers) → every recognised text box with its polygon and score →
visual rows in reading order (top to bottom, left to right, skew compensated).

The models are downloaded automatically by PaddleOCR on first use into the PaddleX cache
(``~/.paddlex/official_models`` or ``PADDLE_OCR_MODEL_DIR``); nothing is vendored in the repo.
"""
from __future__ import annotations

import importlib.util
import logging
import math
import os
import statistics
import threading
import time
from dataclasses import dataclass
from importlib import metadata
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps, ImageStat

from app.core.config import settings
from app.core.errors import AppError
from app.services.receipt import ocr
from app.services.receipt.ocr import OcrLine, OcrResult, OcrSegment, OcrVariant

logger = logging.getLogger("finpilot.receipt.paddle")

ENGINE_NAME = "paddleocr"
# Page sizes fed to PaddleOCR. Narrow photos are upscaled (small print, diacritics); wide ones
# are reduced, which keeps CPU time at a few seconds without losing receipt-sized text.
PAGE_MIN_WIDTH = 960
PAGE_MAX_WIDTH = 1600
MAX_UPSCALE = 2.5
# Long receipts: pages taller than this (relative to width) are OCR'd in overlapping tiles so
# text is never shrunk below a readable size.
TILE_MIN_ASPECT = 2.6
TILE_OVERLAP = 220
# Text boxes below this score stay in the raw OCR output but are not used for extraction.
PARSE_MIN_CONFIDENCE = 0.5
LOW_LIGHT_BRIGHTNESS = 105
# PaddleOCR detects tilted text lines itself; warping the paper first lost text in tests.
USE_PERSPECTIVE = False
USE_TEXTLINE_ORIENTATION = True  # per-line 0/180° classifier (upside-down receipts)
# PaddleOCR's page orientation classifier rotated an upright, keystoned photo by 270° in tests
# and garbled it. Sideways pages are detected from the box shapes instead and both rotations
# are compared (see run_ocr).
USE_DOC_ORIENTATION = False
SIDEWAYS_RATIO = 0.5
# Keep every recognised box (score filtering happens later, raw output stays complete).
PREDICT_KWARGS: dict[str, Any] = {"text_rec_score_thresh": 0.0}

_load_lock = threading.Lock()
_predict_lock = threading.Lock()  # a PaddleOCR pipeline is not safe for concurrent predict()
_engine: Any = None
_load_error: str | None = None
_load_seconds: float | None = None


class PaddleUnavailable(Exception):
    """PaddleOCR is not installed or its models could not be loaded."""


# ── installation, model loading, status ───────────────────────────────────────


def installed() -> bool:
    return importlib.util.find_spec("paddleocr") is not None and importlib.util.find_spec("paddle") is not None


def _version(package: str) -> str | None:
    try:
        return metadata.version(package)
    except metadata.PackageNotFoundError:
        return None


def model_cache_dir() -> Path:
    base = settings.paddle_model_dir or os.environ.get("PADDLE_PDX_CACHE_HOME") or str(Path.home() / ".paddlex")
    return Path(base) / "official_models"


def _configure_environment() -> None:
    # The model hoster connectivity check runs on every start and slows it down; downloads
    # still happen when a model is missing.
    os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
    if settings.paddle_model_dir:
        os.environ["PADDLE_PDX_CACHE_HOME"] = settings.paddle_model_dir


def engine_kwargs() -> dict[str, Any]:
    kwargs: dict[str, Any] = {
        "text_detection_model_name": settings.paddle_det_model,
        "text_recognition_model_name": settings.paddle_rec_model,
        # Rotated photos (90/180/270°) and upside-down text lines.
        "use_doc_orientation_classify": USE_DOC_ORIENTATION,
        "use_textline_orientation": USE_TEXTLINE_ORIENTATION,
        # UVDoc unwarping is slow on CPU and bends straight receipts; perspective is corrected
        # by the Pillow step before OCR instead.
        "use_doc_unwarping": False,
        "device": settings.paddle_device,
        "enable_mkldnn": settings.paddle_enable_mkldnn,
    }
    if settings.paddle_cpu_threads > 0:
        kwargs["cpu_threads"] = settings.paddle_cpu_threads
    return kwargs


def get_engine() -> Any:
    """The shared PaddleOCR pipeline (created once; downloads the models on first use)."""
    global _engine, _load_error, _load_seconds
    if _engine is not None:
        return _engine
    if not installed():
        raise PaddleUnavailable("paddleocr/paddlepaddle not installed")
    with _load_lock:
        if _engine is None:
            _configure_environment()
            started = time.perf_counter()
            try:
                from paddleocr import PaddleOCR

                _engine = PaddleOCR(**engine_kwargs())
            except Exception as exc:  # noqa: BLE001 - download/network/runtime errors
                _load_error = f"{exc.__class__.__name__}: {str(exc)[:300]}"
                logger.warning("PaddleOCR could not be loaded: %s", _load_error)
                raise PaddleUnavailable(_load_error) from exc
            _load_error = None
            _load_seconds = round(time.perf_counter() - started, 1)
            logger.info(
                "PaddleOCR ready in %.1fs (%s + %s, cache %s)",
                _load_seconds, settings.paddle_det_model, settings.paddle_rec_model, model_cache_dir(),
            )
    return _engine


def preload_in_background() -> None:
    """Load (and on first run download) the models without blocking startup."""
    if not installed():
        return

    def _load() -> None:
        try:
            get_engine()
        except PaddleUnavailable:
            pass  # reported by status() and on the first scan

    threading.Thread(target=_load, name="paddleocr-preload", daemon=True).start()


def status() -> dict[str, object]:
    return {
        "engine": ENGINE_NAME,
        "installed": installed(),
        "loaded": _engine is not None,
        "loadSeconds": _load_seconds,
        "error": _load_error,
        "paddleocrVersion": _version("paddleocr"),
        "paddleVersion": _version("paddlepaddle") or _version("paddlepaddle-gpu"),
        "detModel": settings.paddle_det_model,
        "recModel": settings.paddle_rec_model,
        "device": settings.paddle_device,
        "modelDir": str(model_cache_dir()),
    }


# ── image preparation ──────────────────────────────────────────────────────────


@dataclass
class Page:
    image: Image.Image  # RGB, the image that is OCR'd (bounding boxes refer to it)
    steps: list[str]
    scale: float


def _to_rgb(image: Image.Image) -> Image.Image:
    if image.mode in ("RGBA", "LA", "P"):
        background = Image.new("RGB", image.size, (255, 255, 255))
        rgba = image.convert("RGBA")
        background.paste(rgba, mask=rgba.split()[-1])
        return background
    return image.convert("RGB")


def prepare_page(image: Image.Image) -> Page:
    """Perspective correction (when the paper is a clear tilted quadrilateral), low-light
    contrast stretch and scaling. Rotation by 90/180/270° is left to PaddleOCR's classifier."""
    rgb = _to_rgb(image)
    gray = rgb.convert("L")
    steps: list[str] = []
    region = ocr.find_paper(gray)
    if USE_PERSPECTIVE and region is not None and region.quad:
        warped = ocr.warp_quad(rgb, region.quad)
        if warped is not None:
            rgb = warped
            steps.append("Chỉnh phối cảnh theo mép giấy")
    brightness = ImageStat.Stat(rgb.convert("L")).mean[0]
    if brightness < LOW_LIGHT_BRIGHTNESS:
        rgb = ImageOps.autocontrast(rgb, cutoff=1)
        steps.append("Tăng tương phản (ảnh thiếu sáng)")
    width, height = rgb.size
    scale = 1.0
    if width > PAGE_MAX_WIDTH:
        scale = PAGE_MAX_WIDTH / width
    elif width < PAGE_MIN_WIDTH:
        scale = min(MAX_UPSCALE, PAGE_MIN_WIDTH / width)
    if abs(scale - 1.0) >= 0.05:
        rgb = rgb.resize((max(1, round(width * scale)), max(1, round(height * scale))), Image.Resampling.LANCZOS)
        steps.append(f"Phóng to ×{scale:.1f}" if scale > 1 else f"Thu nhỏ ×{scale:.2f}")
    else:
        scale = 1.0
    return Page(image=rgb, steps=steps, scale=scale)


def tile_ranges(width: int, height: int) -> list[tuple[int, int]]:
    """Vertical (top, bottom) ranges; a single range unless the receipt is very long."""
    if height <= TILE_MIN_ASPECT * width:
        return [(0, height)]
    tile = int(1.6 * width) + TILE_OVERLAP
    step = tile - TILE_OVERLAP
    ranges: list[tuple[int, int]] = []
    top = 0
    while True:
        bottom = min(height, top + tile)
        ranges.append((top, bottom))
        if bottom >= height:
            break
        top += step
    return ranges


# ── recognition ────────────────────────────────────────────────────────────────


@dataclass
class _Box:
    text: str
    score: float
    poly: list[tuple[float, float]]  # tl, tr, br, bl (page pixels)
    flipped: bool = False  # the text-line classifier turned this line by 180°

    @property
    def bbox(self) -> tuple[int, int, int, int]:
        xs = [p[0] for p in self.poly]
        ys = [p[1] for p in self.poly]
        return int(min(xs)), int(min(ys)), int(math.ceil(max(xs))), int(math.ceil(max(ys)))


def _as_points(poly: Any) -> list[tuple[float, float]]:
    points = [(float(p[0]), float(p[1])) for p in list(poly)]
    if len(points) == 4:
        return points
    xs = [p[0] for p in points] or [0.0]
    ys = [p[1] for p in points] or [0.0]
    return [(min(xs), min(ys)), (max(xs), min(ys)), (max(xs), max(ys)), (min(xs), max(ys))]


def _predict(image: Image.Image) -> tuple[list[_Box], int]:
    """Run PaddleOCR on one RGB image; returns boxes and the document rotation applied."""
    import numpy as np

    engine = get_engine()
    array = np.asarray(image)[:, :, ::-1].copy()  # RGB → BGR as PaddleOCR expects
    with _predict_lock:
        try:
            results = engine.predict(array, **PREDICT_KWARGS)
        except Exception as exc:  # noqa: BLE001 - inference errors must not crash the API
            logger.exception("PaddleOCR inference failed")
            raise AppError(
                "PaddleOCR không xử lý được ảnh này. Hãy thử chụp lại hoặc dùng ảnh khác.",
                422,
                "ocr_failed",
            ) from exc
    if not results:
        return [], 0
    res = results[0]
    angle = 0
    doc = res.get("doc_preprocessor_res") if hasattr(res, "get") else None
    if doc is not None:
        try:
            angle = int(doc.get("angle", 0) or 0) % 360
        except (TypeError, ValueError, AttributeError):
            angle = 0
    texts, scores, polys = res["rec_texts"], res["rec_scores"], res["rec_polys"]
    try:
        flips = [int(a) == 1 for a in (res.get("textline_orientation_angles") or [])]
    except (TypeError, ValueError):
        flips = []
    if len(flips) != len(texts):
        flips = [False] * len(texts)
    boxes = [
        _Box(text=str(text), score=float(score), poly=_as_points(poly), flipped=flip)
        for text, score, poly, flip in zip(texts, scores, polys, flips)
    ]
    return boxes, angle


def _skew(boxes: list[_Box]) -> float:
    """Median text-line angle (radians) from the top edges of wide boxes."""
    angles = []
    for box in boxes:
        (x1, y1), (x2, y2) = box.poly[0], box.poly[1]
        width = math.hypot(x2 - x1, y2 - y1)
        height = math.hypot(box.poly[3][0] - x1, box.poly[3][1] - y1)
        if width >= 2.5 * max(1.0, height) and width > 20:
            angles.append(math.atan2(y2 - y1, x2 - x1))
    if len(angles) < 3:
        return 0.0
    angle = statistics.median(angles)
    return angle if abs(angle) <= math.radians(30) else 0.0


def order_boxes(boxes: list[_Box]) -> list[list[_Box]]:
    """Group boxes into visual rows in reading order.

    Receipts print a label on the left and its amount on the right; PaddleOCR detects them as
    separate boxes. Boxes whose (de-skewed) vertical centres are close and that sit side by
    side form one row; rows are sorted top to bottom and boxes left to right.
    """
    if not boxes:
        return []
    theta = _skew(boxes)
    cos_t, sin_t = math.cos(theta), math.sin(theta)

    def geom(box: _Box) -> tuple[float, float, float, float, float]:
        rx = [x * cos_t + y * sin_t for x, y in box.poly]
        ry = [-x * sin_t + y * cos_t for x, y in box.poly]
        return (min(ry) + max(ry)) / 2, max(1.0, max(ry) - min(ry)), min(rx), max(rx), min(ry)

    items = sorted(((geom(b), b) for b in boxes), key=lambda item: (item[0][4], item[0][2]))
    rows: list[dict[str, Any]] = []
    for (cy, h, x0, x1, _top), box in items:
        target = None
        for row in rows[-4:]:
            close = abs(cy - row["cy"]) <= 0.5 * min(h, row["h"])
            side_by_side = all(
                min(x1, ox1) - max(x0, ox0) <= 0.3 * min(x1 - x0, ox1 - ox0) for ox0, ox1 in row["spans"]
            )
            if close and side_by_side:
                target = row
                break
        if target is None:
            rows.append({"cy": cy, "h": h, "spans": [(x0, x1)], "boxes": [(x0, box)]})
        else:
            n = len(target["boxes"])
            target["cy"] = (target["cy"] * n + cy) / (n + 1)
            target["h"] = max(target["h"], h)
            target["spans"].append((x0, x1))
            target["boxes"].append((x0, box))
    rows.sort(key=lambda r: r["cy"])
    return [[box for _, box in sorted(row["boxes"], key=lambda item: item[0])] for row in rows]


def _line(boxes: list[_Box], row_index: int, start: int) -> OcrLine:
    segments = [
        OcrSegment(
            index=start + i,
            row=row_index,
            text=box.text,
            confidence=round(box.score, 3),
            bbox=box.bbox,
            polygon=[(int(round(x)), int(round(y))) for x, y in box.poly],
        )
        for i, box in enumerate(boxes)
    ]
    weights = [max(1, len(box.text.strip())) for box in boxes]
    confidence = sum(box.score * w for box, w in zip(boxes, weights)) / sum(weights)
    lefts, tops, rights, bottoms = zip(*(box.bbox for box in boxes))
    return OcrLine(
        text=" ".join(box.text.strip() for box in boxes),
        confidence=round(confidence, 3),
        bbox=(min(lefts), min(tops), max(rights), max(bottoms)),
        segments=segments,
    )


def recognize(page: Image.Image) -> tuple[list[_Box], int, int]:
    """OCR the page (tiled when long); returns boxes in page pixels, rotation and tile count."""
    width, height = page.size
    ranges = tile_ranges(width, height)
    if len(ranges) == 1:
        boxes, angle = _predict(page)
        return [b for b in boxes if b.text.strip()], angle, 1
    collected: list[_Box] = []
    for i, (top, bottom) in enumerate(ranges):
        boxes, _ = _predict(page.crop((0, top, width, bottom)))
        # Each tile owns the middle of its overlap with the neighbours, so a text line that
        # appears in two tiles is kept once.
        own_top = top + (TILE_OVERLAP / 2 if i > 0 else 0)
        own_bottom = bottom - (TILE_OVERLAP / 2 if i < len(ranges) - 1 else 0)
        for box in boxes:
            if not box.text.strip():
                continue
            shifted = _Box(box.text, box.score, [(x, y + top) for x, y in box.poly], box.flipped)
            cy = (shifted.bbox[1] + shifted.bbox[3]) / 2
            if own_top <= cy < own_bottom or (i == len(ranges) - 1 and cy >= own_bottom):
                collected.append(shifted)
    return collected, 0, len(ranges)


def text_quality(boxes: list[_Box]) -> float:
    """Confident characters dominate; garbage from a wrong orientation scores low."""
    return sum(b.score * len(b.text.strip()) for b in boxes if b.score >= 0.6)


def flipped_ratio(boxes: list[_Box]) -> float:
    """Share of text (by characters) that PaddleOCR had to turn 180° to read."""
    total = sum(len(b.text.strip()) for b in boxes)
    if not total:
        return 0.0
    return sum(len(b.text.strip()) for b in boxes if b.flipped) / total


def orientation_score(boxes: list[_Box]) -> float:
    """Text quality of an upright page: lines read upside down count against it, because the
    rows of an upside-down page come out in reverse order even when each line reads well."""
    return text_quality(boxes) * (1.0 - flipped_ratio(boxes))


def looks_sideways(boxes: list[_Box]) -> bool:
    """Most multi-character text boxes are taller than wide → the page is rotated 90°/270°."""
    words = [b for b in boxes if len(b.text.strip()) >= 3]
    if len(words) < 3:
        return False
    tall = 0
    for b in words:
        left, top, right, bottom = b.bbox
        if (bottom - top) > 1.3 * (right - left):
            tall += 1
    return tall / len(words) >= SIDEWAYS_RATIO


def run_ocr(data: bytes) -> OcrResult:
    """OCR a receipt image with PaddleOCR. Raises PaddleUnavailable when it cannot run."""
    if not installed():
        raise PaddleUnavailable("paddleocr/paddlepaddle not installed")
    image = ocr.load_image(data)
    gray = image.convert("L")
    score = ocr.blur_score(gray)
    warnings: list[str] = []
    if score < ocr.BLUR_THRESHOLD:
        warnings.append("Ảnh có vẻ bị mờ hoặc thiếu nét; kết quả OCR có thể sai. Hãy kiểm tra kỹ từng trường.")

    get_engine()  # model loading errors → PaddleUnavailable (caller may fall back)
    started = time.perf_counter()
    page = prepare_page(image)
    boxes, angle, tiles = recognize(page.image)
    turns: tuple[int, ...] = ()
    if looks_sideways(boxes):
        # PaddleOCR reads vertical lines by turning each crop, so the unrotated read can look
        # fine while rows come out in the wrong order. Compare both quarter turns.
        turns = (90, 270)
    elif len(boxes) >= 3 and flipped_ratio(boxes) >= 0.6:
        turns = (180,)  # upside-down page: lines read, but bottom-to-top
    if turns:
        original_quality = text_quality(boxes)
        best: tuple[float, list[_Box], int, int, Image.Image] | None = None
        for turn in turns:
            turned = page.image.rotate(turn, expand=True)  # counter-clockwise
            t_boxes, _t_angle, t_tiles = recognize(turned)
            score = orientation_score(t_boxes)
            if best is None or score > best[0]:
                best = (score, t_boxes, (360 - turn) % 360, t_tiles, turned)
        # Keep the original only when every turn reads clearly less text.
        if best is not None and text_quality(best[1]) >= 0.7 * original_quality:
            _, boxes, angle, tiles, chosen = best
            page = Page(image=chosen, steps=page.steps, scale=page.scale)
    steps = list(page.steps)
    if angle:
        steps.insert(0, f"Xoay hướng ảnh {angle}°")
    if tiles > 1:
        steps.append(f"Hóa đơn dài: đọc {tiles} đoạn chồng lên nhau")

    rows = order_boxes(boxes)
    lines: list[OcrLine] = []
    parse_lines: list[OcrLine] = []
    segments: list[OcrSegment] = []
    for row in rows:
        line = _line(row, len(lines), len(segments))
        lines.append(line)
        segments.extend(line.segments)
        confident = [b for b in row if b.score >= PARSE_MIN_CONFIDENCE]
        if confident:
            parse_lines.append(_line(confident, len(parse_lines), 0))

    tokens = [(len(s.text.split()), s.confidence) for s in segments]
    word_count = sum(n for n, _ in tokens)
    mean = round(sum(n * c for n, c in tokens) / word_count, 3) if word_count else 0.0
    parse_tokens = sum(len(line.text.split()) for line in parse_lines)
    parse_mean = (
        round(sum(len(l.text.split()) * l.confidence for l in parse_lines) / parse_tokens, 3) if parse_tokens else 0.0
    )
    seconds = round(time.perf_counter() - started, 2)
    variant = OcrVariant(name="paddle", psm=0, lines=parse_lines, mean_confidence=parse_mean, word_count=parse_tokens)
    return OcrResult(
        lines=lines,
        languages="vi+en",
        mean_confidence=mean,
        word_count=word_count,
        blur_score=round(score, 1),
        width=image.size[0],
        height=image.size[1],
        warnings=warnings,
        variants=[variant],
        best_variant="paddle/psm0",
        preprocessing=steps,
        engine=ENGINE_NAME,
        engine_info={
            "detModel": settings.paddle_det_model,
            "recModel": settings.paddle_rec_model,
            "paddleocrVersion": _version("paddleocr"),
            "device": settings.paddle_device,
            "pageWidth": page.image.size[0],
            "pageHeight": page.image.size[1],
            "pageScale": round(page.scale, 3),
            "rotation": angle,
            "tiles": tiles,
            "seconds": seconds,
        },
        segments=segments,
    )
