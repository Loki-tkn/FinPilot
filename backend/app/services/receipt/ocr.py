"""Local receipt OCR with Tesseract (no network, no paid APIs).

Pipeline: decode & validate image → quality checks → preprocess → Tesseract
(``image_to_data`` for per-word confidence) → group words into lines.
"""
from __future__ import annotations

import io
import logging
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter, ImageOps, ImageStat, UnidentifiedImageError

from app.core.config import settings
from app.core.errors import AppError

logger = logging.getLogger("finpilot.receipt")

BACKEND_ROOT = Path(__file__).resolve().parents[3]
_WINDOWS_CANDIDATES = (
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe"),
)

MIN_SIDE_PX = 200
MAX_PIXELS = 40_000_000  # refuse decompression bombs
TARGET_WIDTH = 1600
# Variance of the edge map below this is typical of out-of-focus photos.
BLUR_THRESHOLD = 60.0


@dataclass
class OcrSegment:
    """One text box as recognised by the engine (PaddleOCR: one detected text line)."""

    index: int  # position in reading order
    row: int  # index of the visual row (OcrLine) it belongs to
    text: str
    confidence: float  # 0..1
    bbox: tuple[int, int, int, int]  # left, top, right, bottom in original-image pixels
    polygon: list[tuple[int, int]] = field(default_factory=list)  # 4 corners, original pixels


@dataclass
class OcrLine:
    text: str
    confidence: float  # 0..1, mean of word confidences
    bbox: tuple[int, int, int, int] | None = None
    segments: list[OcrSegment] = field(default_factory=list)


@dataclass
class OcrResult:
    lines: list[OcrLine]
    languages: str
    mean_confidence: float
    word_count: int
    blur_score: float
    width: int
    height: int
    warnings: list[str] = field(default_factory=list)
    # All OCR passes (different preprocessing / segmentation) for comparison and debugging.
    variants: list["OcrVariant"] = field(default_factory=list)
    best_variant: str = ""
    preprocessing: list[str] = field(default_factory=list)
    engine: str = "tesseract"
    # Engine/model details for the debug record (model names, versions).
    engine_info: dict[str, object] = field(default_factory=dict)
    # Every recognised text box in reading order (PaddleOCR), including low-confidence ones.
    segments: list[OcrSegment] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "\n".join(line.text for line in self.lines)


def _resolve_tesseract_cmd() -> str | None:
    if settings.tesseract_cmd:
        return settings.tesseract_cmd if Path(settings.tesseract_cmd).exists() else None
    found = shutil.which("tesseract")
    if found:
        return found
    for candidate in _WINDOWS_CANDIDATES:
        if Path(candidate).exists():
            return candidate
    return None


def _resolve_tessdata_dir() -> str | None:
    if settings.tessdata_dir:
        return settings.tessdata_dir
    local = BACKEND_ROOT / "tessdata"
    if (local / "eng.traineddata").exists():
        return str(local)
    return None


def _available_languages(pytesseract_module, config: str) -> set[str]:
    try:
        return set(pytesseract_module.get_languages(config=config))
    except Exception:  # noqa: BLE001 - treat as unknown
        return set()


def _tessdata_config(tessdata_dir: str | None) -> str:
    """Point Tesseract at the language data via TESSDATA_PREFIX.

    Passing ``--tessdata-dir`` through pytesseract breaks on Windows (quotes are kept
    literally and paths with spaces split), so the environment variable is used instead.
    It is inherited by the tesseract subprocess. Returns extra CLI config (always empty).
    """
    if tessdata_dir:
        os.environ["TESSDATA_PREFIX"] = str(Path(tessdata_dir))
    return ""


def ocr_status() -> dict[str, object]:
    """Diagnostics for /scanner/ocr-status (no secrets)."""
    cmd = _resolve_tesseract_cmd()
    if not cmd:
        return {"available": False, "languages": [], "reason": "tesseract_not_found"}
    import pytesseract

    pytesseract.pytesseract.tesseract_cmd = cmd
    langs = _available_languages(pytesseract, _tessdata_config(_resolve_tessdata_dir()))
    try:
        version = str(pytesseract.get_tesseract_version())
    except Exception:  # noqa: BLE001
        version = "unknown"
    return {"available": True, "version": version, "languages": sorted(langs - {"osd"})}


def load_image(data: bytes) -> Image.Image:
    """Decode and validate an uploaded image; raise AppError with a clear message."""
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except Image.DecompressionBombError as exc:
        raise AppError("Ảnh quá lớn để xử lý. Hãy dùng ảnh dưới 40 megapixel.", 413) from exc
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        raise AppError(
            "Không đọc được tệp ảnh (tệp hỏng hoặc định dạng không hỗ trợ). Hãy dùng JPG, PNG hoặc WebP.",
            422,
            "validation_error",
        ) from exc
    image = ImageOps.exif_transpose(image)
    if getattr(image, "n_frames", 1) > 1:
        image.seek(0)
    width, height = image.size
    if min(width, height) < MIN_SIDE_PX:
        raise AppError(
            f"Ảnh quá nhỏ ({width}×{height}px) để đọc chữ. Hãy chụp lại hóa đơn rõ hơn, cạnh ngắn tối thiểu {MIN_SIDE_PX}px.",
            422,
            "image_too_small",
        )
    return image


def _to_grayscale(image: Image.Image) -> Image.Image:
    if image.mode in ("RGBA", "LA", "P"):
        background = Image.new("RGB", image.size, (255, 255, 255))
        rgba = image.convert("RGBA")
        background.paste(rgba, mask=rgba.split()[-1])
        image = background
    return image.convert("L")


def blur_score(gray: Image.Image) -> float:
    """Variance of an edge map on a normalised-size copy; low means blurry/featureless."""
    sample = gray.copy()
    sample.thumbnail((1000, 1000))
    edges = sample.filter(ImageFilter.FIND_EDGES)
    return float(ImageStat.Stat(edges).var[0])


def _resize_for_ocr(gray: Image.Image) -> Image.Image:
    width, height = gray.size
    if width < TARGET_WIDTH:
        scale = TARGET_WIDTH / width
        return gray.resize((TARGET_WIDTH, int(height * scale)), Image.Resampling.LANCZOS)
    if width > 2600:
        scale = 2600 / width
        return gray.resize((2600, int(height * scale)), Image.Resampling.LANCZOS)
    return gray


def preprocess(gray: Image.Image) -> Image.Image:
    """Variant A: upscale small images, normalise contrast (good for scans/screenshots)."""
    gray = ImageOps.autocontrast(_resize_for_ocr(gray), cutoff=1)
    return gray.filter(ImageFilter.SHARPEN)


def _otsu_threshold(gray: Image.Image) -> int:
    hist = gray.histogram()[:256]
    total = sum(hist)
    sum_all = sum(i * h for i, h in enumerate(hist))
    weight_bg = sum_bg = 0.0
    best_t, best_var = 127, -1.0
    for t, count in enumerate(hist):
        weight_bg += count
        if weight_bg == 0:
            continue
        weight_fg = total - weight_bg
        if weight_fg == 0:
            break
        sum_bg += t * count
        mean_bg = sum_bg / weight_bg
        mean_fg = (sum_all - sum_bg) / weight_fg
        between = weight_bg * weight_fg * (mean_bg - mean_fg) ** 2
        if between > best_var:
            best_var, best_t = between, t
    return best_t


def crop_to_paper(gray: Image.Image) -> Image.Image:
    """Crop a photographed receipt to the bright paper area (drops table/background)."""
    sample = gray.copy()
    sample.thumbnail((600, 600))
    threshold = _otsu_threshold(sample)
    mask = sample.point(lambda p: 255 if p > threshold else 0).filter(ImageFilter.MinFilter(5))
    bbox = mask.getbbox()
    if not bbox:
        return gray
    sx, sy = gray.size[0] / sample.size[0], gray.size[1] / sample.size[1]
    left, top, right, bottom = bbox
    area_ratio = ((right - left) * (bottom - top)) / (sample.size[0] * sample.size[1])
    if not 0.15 <= area_ratio <= 0.97:
        return gray
    margin = 6
    box = (
        max(0, int((left - margin) * sx)),
        max(0, int((top - margin) * sy)),
        min(gray.size[0], int((right + margin) * sx)),
        min(gray.size[1], int((bottom + margin) * sy)),
    )
    return gray.crop(box)


def _row_profile_score(binary: Image.Image) -> float:
    """Variance of per-row ink. Highest when text lines are horizontal (rows alternate
    between full-ink and empty)."""
    profile = list(binary.resize((1, binary.size[1]), Image.Resampling.BOX).getdata())
    mean = sum(profile) / len(profile)
    return sum((p - mean) ** 2 for p in profile) / len(profile)


def estimate_skew(gray: Image.Image, max_angle: float = 15.0, step: float = 0.5) -> float:
    """Estimate the rotation (degrees) that makes text lines horizontal. 0 when unsure."""
    sample = crop_to_paper(gray)
    sample = sample.copy()
    sample.thumbnail((700, 700))
    if min(sample.size) < 100:
        return 0.0
    threshold = _otsu_threshold(sample)
    ink = sample.point(lambda p: 255 if p < threshold else 0)  # text = white on black
    base = _row_profile_score(ink)
    best_angle, best_score = 0.0, base
    steps = int(max_angle / step)
    for i in range(-steps, steps + 1):
        angle = i * step
        if angle == 0:
            continue
        score = _row_profile_score(ink.rotate(angle, resample=Image.Resampling.BILINEAR, fillcolor=0))
        if score > best_score:
            best_angle, best_score = angle, score
    # Only rotate when it clearly helps; noise can make tiny angles win by a hair.
    if abs(best_angle) < 1.0 or best_score < base * 1.08:
        return 0.0
    return best_angle


def _corner_color(gray: Image.Image) -> int:
    w, h = gray.size
    s = max(4, min(w, h) // 40)
    boxes = ((0, 0, s, s), (w - s, 0, w, s), (0, h - s, s, h), (w - s, h - s, w, h))
    values = [ImageStat.Stat(gray.crop(box)).mean[0] for box in boxes]
    return int(sorted(values)[1])  # robust to one bright corner


def deskew(gray: Image.Image) -> tuple[Image.Image, float]:
    angle = estimate_skew(gray)
    if not angle:
        return gray, 0.0
    # Fill the new corners with the photo's own background so the paper crop still works.
    fill = _corner_color(gray)
    return gray.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=fill), angle


def _group_lines(data: dict[str, list]) -> tuple[list[OcrLine], list[float]]:
    """Group Tesseract words into visual rows, top to bottom.

    Tesseract often puts a right-aligned amount in a different block from its label
    ("TỔNG CỘNG" … "162,700"); grouping by block alone separates them. Words are first
    grouped by Tesseract line, then lines whose vertical centres overlap are merged into
    one row ordered left to right.
    """
    groups: dict[tuple[int, int, int], list[tuple[int, int, int, str, float]]] = {}
    confidences: list[float] = []
    for i, raw in enumerate(data.get("text", [])):
        word = str(raw).strip()
        try:
            conf = float(data["conf"][i])
        except (TypeError, ValueError):
            conf = -1.0
        if not word or conf < 0:
            continue
        key = (int(data["block_num"][i]), int(data["par_num"][i]), int(data["line_num"][i]))
        top = int(data["top"][i]) if data.get("top") else 0
        height = int(data["height"][i]) if data.get("height") else 0
        width = int(data["width"][i]) if data.get("width") else 0
        groups.setdefault(key, []).append((int(data["left"][i]), top, height, word, conf / 100.0, width))
        confidences.append(conf / 100.0)

    segments: list[dict] = []
    for key, words in groups.items():
        words.sort()
        tops = [w[1] for w in words]
        bottoms = [w[1] + w[2] for w in words]
        segments.append(
            {
                "left": words[0][0],
                "right": max(w[0] + w[5] for w in words),
                "top": min(tops),
                "bottom": max(bottoms),
                "words": words,
                "order": key,
            }
        )
    # Rows: merge segments whose vertical extents overlap by ≥ 50 % of the smaller one.
    has_geometry = any(seg["bottom"] > seg["top"] for seg in segments)
    if has_geometry:
        segments.sort(key=lambda s: (s["top"], s["left"]))
    else:
        segments.sort(key=lambda s: s["order"])
    rows: list[dict] = []
    for seg in segments:
        target = None
        if has_geometry:
            for row in rows[-3:]:
                overlap = min(row["bottom"], seg["bottom"]) - max(row["top"], seg["top"])
                smaller = max(1, min(row["bottom"] - row["top"], seg["bottom"] - seg["top"]))
                # Only pieces side by side (label ... amount) form one row. Pieces stacked at the
                # same x on a tilted photo, or a full-width separator, are separate rows.
                side_by_side = seg["left"] >= row["right"] - 2 or seg["right"] <= row["left"] + 2
                if overlap >= 0.5 * smaller and side_by_side:
                    target = row
                    break
        if target is None:
            rows.append(
                {"top": seg["top"], "bottom": seg["bottom"], "left": seg["left"], "right": seg["right"], "words": list(seg["words"])}
            )
        else:
            target["words"].extend(seg["words"])
            target["top"] = min(target["top"], seg["top"])
            target["bottom"] = max(target["bottom"], seg["bottom"])
            target["left"] = min(target["left"], seg["left"])
            target["right"] = max(target["right"], seg["right"])
    lines: list[OcrLine] = []
    for row in rows:
        words = sorted(row["words"], key=lambda w: w[0])
        text = " ".join(w[3] for w in words)
        conf = sum(w[4] for w in words) / len(words)
        lines.append(OcrLine(text=text, confidence=round(conf, 3)))
    return lines, confidences


def _flatten(gray: Image.Image) -> Image.Image:
    """Remove uneven lighting/shadows and boost faint print (expects an already-sized page).

    background = heavy blur; text = how much darker each pixel is than its surroundings,
    amplified ×4, then inverted back to dark-on-white.
    """
    gray = gray.filter(ImageFilter.GaussianBlur(0.8))
    radius = max(12, gray.size[0] // 60)
    background = gray.filter(ImageFilter.GaussianBlur(radius))
    darkness = ImageChops.subtract(background, gray, scale=0.25)
    return ImageOps.autocontrast(ImageOps.invert(darkness), cutoff=0.5)


def flatten_illumination(gray: Image.Image) -> Image.Image:
    """Crop to the paper, resize, then flatten illumination (kept for callers/tests)."""
    return _flatten(_resize_for_ocr(crop_to_paper(gray)))


# ── paper detection & perspective correction ────────────────────────────────────


@dataclass
class PaperRegion:
    box: tuple[int, int, int, int]  # left, top, right, bottom (original pixels)
    quad: tuple[tuple[float, float], ...] | None  # tl, tr, br, bl when the paper is a clear quadrilateral
    area_ratio: float


def _components(mask: Image.Image, min_size: int) -> list[list[int]]:
    """4-connected white components with at least ``min_size`` pixels (BFS on a small mask)."""
    w, h = mask.size
    data = mask.tobytes()
    seen = bytearray(w * h)
    found: list[list[int]] = []
    for start in range(w * h):
        if not data[start] or seen[start]:
            continue
        seen[start] = 1
        stack = [start]
        component: list[int] = []
        while stack:
            idx = stack.pop()
            component.append(idx)
            x = idx % w
            for nxt in (idx - 1 if x > 0 else -1, idx + 1 if x < w - 1 else -1, idx - w, idx + w):
                if 0 <= nxt < w * h and data[nxt] and not seen[nxt]:
                    seen[nxt] = 1
                    stack.append(nxt)
        if len(component) >= min_size:
            found.append(component)
    return found


def _largest_component(mask: Image.Image) -> list[int]:
    components = _components(mask, 1)
    return max(components, key=len) if components else []


def _polygon_area(points: list[tuple[float, float]]) -> float:
    area = 0.0
    for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1]):
        area += x1 * y2 - x2 * y1
    return abs(area) / 2


def find_paper(gray: Image.Image) -> PaperRegion | None:
    """Locate the receipt paper (largest bright region) in a photo.

    Returns None when the paper fills the frame (scans, screenshots) or nothing paper-like
    is found. ``quad`` is set when the region is a clean quadrilateral (for perspective
    correction); otherwise only the bounding box is used.
    """
    small = gray.copy()
    small.thumbnail((320, 320))
    w, h = small.size
    if min(w, h) < 40:
        return None
    threshold = _otsu_threshold(small)
    # Opening removes thin bright text/edges so the paper is one blob.
    mask = small.point(lambda p: 255 if p > threshold else 0).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.MaxFilter(3))
    components = _components(mask, max(20, int(0.005 * w * h)))
    if not components:
        return None
    component = max(components, key=len)

    def x_range(comp: list[int]) -> tuple[int, int]:
        xs_ = [i % w for i in comp]
        return min(xs_), max(xs_)

    # A QR code or dense text block can split the paper into several bright regions. Keep
    # every large region that lines up horizontally with the main one, so nothing is cut off.
    main_left, main_right = x_range(component)
    paper = list(component)
    merged = False
    for other in components:
        if other is component or len(other) < 0.05 * len(component):
            continue
        left_o, right_o = x_range(other)
        overlap = min(main_right, right_o) - max(main_left, left_o)
        if overlap >= 0.6 * min(main_right - main_left, right_o - left_o):
            paper.extend(other)
            merged = True
    area_ratio = len(paper) / (w * h)
    if not 0.06 <= area_ratio <= 0.97:
        return None
    xs = [i % w for i in paper]
    ys = [i // w for i in paper]
    left, right, top, bottom = min(xs), max(xs), min(ys), max(ys)
    if (right - left) >= 0.95 * w and (bottom - top) >= 0.95 * h:
        return None  # paper fills the frame
    sx, sy = gray.size[0] / w, gray.size[1] / h
    margin = max(2, int(0.02 * max(w, h)))
    box = (
        max(0, int((left - margin) * sx)),
        max(0, int((top - margin) * sy)),
        min(gray.size[0], int((right + 1 + margin) * sx)),
        min(gray.size[1], int((bottom + 1 + margin) * sy)),
    )
    # Corner extremes of the component → candidate quadrilateral.
    sums = [x + y for x, y in zip(xs, ys)]
    diffs = [x - y for x, y in zip(xs, ys)]
    tl = paper[sums.index(min(sums))]
    br = paper[sums.index(max(sums))]
    tr = paper[diffs.index(max(diffs))]
    bl = paper[diffs.index(min(diffs))]
    corners = [(i % w, i // w) for i in (tl, tr, br, bl)]
    quad_area = _polygon_area([(float(x), float(y)) for x, y in corners])
    quad: tuple[tuple[float, float], ...] | None = None
    # Accept the quad only when the blob really is one quadrilateral (component ≈ quad area).
    if not merged and quad_area > 0 and 0.88 <= len(component) / quad_area <= 1.12:
        bbox_area = (right - left + 1) * (bottom - top + 1)
        if quad_area < 0.92 * bbox_area:  # visibly rotated/keystoned; otherwise a crop is enough
            # Grow the quad ~4 % around its centre: print often runs to the paper edge and the
            # mask opening shaves a few pixels off, which cut the last digit of amounts.
            cx = sum(x for x, _ in corners) / 4
            cy = sum(y for _, y in corners) / 4
            grown = [(cx + (x - cx) * 1.04, cy + (y - cy) * 1.04) for x, y in corners]
            quad = tuple(
                (min(max(0.0, x), w - 1) * sx, min(max(0.0, y), h - 1) * sy) for x, y in grown
            )
    return PaperRegion(box=box, quad=quad, area_ratio=round(area_ratio, 3))


def _solve_linear(matrix: list[list[float]], vector: list[float]) -> list[float] | None:
    n = len(vector)
    a = [row[:] + [vector[i]] for i, row in enumerate(matrix)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(a[r][col]))
        if abs(a[pivot][col]) < 1e-9:
            return None
        a[col], a[pivot] = a[pivot], a[col]
        for r in range(n):
            if r != col:
                factor = a[r][col] / a[col][col]
                for c in range(col, n + 1):
                    a[r][c] -= factor * a[col][c]
    return [a[i][n] / a[i][i] for i in range(n)]


def warp_quad(gray: Image.Image, quad: tuple[tuple[float, float], ...]) -> Image.Image | None:
    """Perspective-correct the paper quadrilateral (tl, tr, br, bl) to an upright rectangle."""
    tl, tr, br, bl = quad

    def dist(a: tuple[float, float], b: tuple[float, float]) -> float:
        return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5

    width = int(max(dist(tl, tr), dist(bl, br)))
    height = int(max(dist(tl, bl), dist(tr, br)))
    if width < 50 or height < 50:
        return None
    # Solve the 8 PERSPECTIVE coefficients mapping output (x, y) → input (u, v).
    targets = [(0, 0), (width, 0), (width, height), (0, height)]
    rows: list[list[float]] = []
    values: list[float] = []
    for (x, y), (u, v) in zip(targets, quad):
        rows.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        values.append(u)
        rows.append([0, 0, 0, x, y, 1, -v * x, -v * y])
        values.append(v)
    coeffs = _solve_linear(rows, values)
    if coeffs is None:
        return None
    fill: int | tuple[int, ...] = 255 if gray.mode == "L" else (255,) * len(gray.getbands())
    return gray.transform((width, height), Image.Transform.PERSPECTIVE, coeffs, Image.Resampling.BICUBIC, fillcolor=fill)


# ── page preparation & variants ─────────────────────────────────────────────────

OCR_TARGET_WIDTH = 1800
OCR_MAX_WIDTH = 2600
OCR_MAX_PIXELS = 24_000_000  # long receipts: cap the work per Tesseract call


@dataclass
class PreparedPage:
    image: Image.Image
    steps: list[str] = field(default_factory=list)
    cropped: bool = False


def _scale_page(gray: Image.Image) -> tuple[Image.Image, str | None]:
    width, height = gray.size
    scale = 1.0
    if width < OCR_TARGET_WIDTH:
        scale = OCR_TARGET_WIDTH / width
    elif width > OCR_MAX_WIDTH:
        scale = OCR_MAX_WIDTH / width
    if width * scale * height * scale > OCR_MAX_PIXELS:
        scale = (OCR_MAX_PIXELS / (width * height)) ** 0.5
    if abs(scale - 1.0) < 0.05:
        return gray, None
    resized = gray.resize((max(1, int(width * scale)), max(1, int(height * scale))), Image.Resampling.LANCZOS)
    return resized, (f"Phóng to ×{scale:.1f}" if scale > 1 else f"Thu nhỏ ×{scale:.2f}")


def prepare_page(gray: Image.Image) -> PreparedPage:
    """Paper detection → perspective correction or crop → residual deskew → scaling."""
    steps: list[str] = []
    page = gray
    cropped = False
    region = find_paper(gray)
    if region is not None:
        warped = warp_quad(gray, region.quad) if region.quad else None
        if warped is not None:
            page = warped
            steps.append("Chỉnh phối cảnh theo mép giấy")
        else:
            page = gray.crop(region.box)
            steps.append("Cắt theo mép giấy")
        cropped = True
    page, angle = deskew(page)
    if angle:
        steps.append(f"Xoay thẳng {abs(angle):.1f}°")
    page, scale_step = _scale_page(page)
    if scale_step:
        steps.append(scale_step)
    return PreparedPage(image=page, steps=steps, cropped=cropped)


def _noise_level(gray: Image.Image) -> float:
    sample = gray.copy()
    sample.thumbnail((600, 600))
    return float(ImageStat.Stat(ImageChops.difference(sample, sample.filter(ImageFilter.MedianFilter(3)))).mean[0])


def find_rule_rows(binary: Image.Image) -> list[tuple[int, int]]:
    """Thin horizontal separators ("-----", "=====", printed lines) spanning the page width.

    Tesseract reads them as long garbage rows and often swallows the text line next to them
    (e.g. "TOTAL 19.50" under a "=====" rule). Returns (top, bottom) pixel-row bands.
    """
    width, height = binary.size
    profile = list(binary.resize((1, height), Image.Resampling.BOX).getdata())  # 255 = white
    max_band = max(6, height // 120)
    bands: list[tuple[int, int]] = []
    y = 0
    while y < height:
        if 255 - profile[y] < 0.45 * 255:  # less than 45 % of the row is ink
            y += 1
            continue
        start = y
        while y < height and 255 - profile[y] >= 0.3 * 255:
            y += 1
        if y - start <= max_band:
            band = ImageOps.invert(binary.crop((0, start, width, y)))
            box = band.getbbox()
            if box and (box[2] - box[0]) >= 0.6 * width:
                bands.append((max(0, start - 1), min(height, y + 1)))
        y += 1
    return bands


def _whiten_rows(img: Image.Image, bands: list[tuple[int, int]]) -> Image.Image:
    if not bands:
        return img
    out = img.copy()
    for top, bottom in bands:
        out.paste(255, (0, top, out.size[0], bottom))
    return out


def build_variants(page: Image.Image, original: Image.Image | None) -> list[tuple[str, Image.Image]]:
    """Several preprocessings of the same page; OCR results are compared afterwards."""
    base = ImageOps.autocontrast(page, cutoff=1).filter(ImageFilter.SHARPEN)
    flat = _flatten(page)
    threshold = _otsu_threshold(flat)
    binary = flat.point(lambda p: 255 if p > threshold else 0)
    rules = find_rule_rows(binary)
    variants: list[tuple[str, Image.Image]] = [("base", base)]
    if rules:
        # Separator rules removed from every variant; the plain base is kept for comparison.
        variants.append(("clean", _whiten_rows(base, rules)))
        flat, binary = _whiten_rows(flat, rules), _whiten_rows(binary, rules)
    variants.append(("flat", flat))
    variants.append(("binary", binary))
    brightness = ImageStat.Stat(page).mean[0]
    if _noise_level(page) > 5.0 or brightness < 110:
        # Low light / sensor noise: median denoise before contrast stretch.
        variants.append(("denoise", ImageOps.autocontrast(page.filter(ImageFilter.MedianFilter(3)), cutoff=2)))
    if original is not None:
        # Safety net when paper detection cut something off: the whole photo. Flattened, because
        # a dark table/background around the paper makes Tesseract see one empty block.
        variants.append(("full", _flatten(_resize_for_ocr(original))))
    return variants


# ── Tesseract runs ──────────────────────────────────────────────────────────────


@dataclass
class OcrVariant:
    name: str
    psm: int
    lines: list[OcrLine]
    mean_confidence: float
    word_count: int

    @property
    def quality(self) -> float:
        return variant_quality(self.lines)

    @property
    def text(self) -> str:
        return "\n".join(line.text for line in self.lines)


def variant_quality(lines: list[OcrLine]) -> float:
    """Confident words dominate the score; garbage from noise has low confidence."""
    return sum(line.confidence * len(line.text.split()) for line in lines if line.confidence >= 0.6)


def _tesseract_lines(img: Image.Image, lang: str, psm: int) -> tuple[list[OcrLine], list[float]]:
    import pytesseract

    try:
        raw = pytesseract.image_to_data(
            img,
            lang=lang,
            config=f"--oem 1 --psm {psm} -c preserve_interword_spaces=1",
            output_type=pytesseract.Output.DICT,
            timeout=settings.ocr_timeout_seconds,
        )
    except pytesseract.TesseractError as exc:  # subclass of RuntimeError: must come first
        logger.warning("Tesseract failed: %s", exc)
        raise AppError(
            "Tesseract không xử lý được ảnh này (thiếu dữ liệu ngôn ngữ hoặc ảnh lỗi). Hãy thử ảnh khác.",
            503 if "traineddata" in str(exc) or "load any languages" in str(exc) else 422,
            "ocr_failed",
        ) from exc
    except RuntimeError as exc:
        if "timeout" not in str(exc).lower():
            raise
        raise AppError(
            "OCR mất quá nhiều thời gian. Hãy thử ảnh nhỏ hơn hoặc cắt sát phần hóa đơn.",
            504,
            "ocr_timeout",
        ) from exc
    return _group_lines(raw)


def _run_variant(name: str, img: Image.Image, lang: str, psm: int) -> OcrVariant:
    lines, confs = _tesseract_lines(img, lang, psm)
    mean = round(sum(confs) / len(confs), 3) if confs else 0.0
    return OcrVariant(name=name, psm=psm, lines=lines, mean_confidence=mean, word_count=len(confs))


def detect_orientation(img: Image.Image) -> tuple[int, float]:
    """Tesseract OSD: degrees to rotate clockwise (0/90/180/270) and its confidence."""
    import pytesseract

    sample = img.copy()
    sample.thumbnail((1600, 1600))
    try:
        osd = pytesseract.image_to_osd(sample, config="--psm 0", output_type=pytesseract.Output.DICT, timeout=15)
    except Exception:  # noqa: BLE001 - too little text, missing osd data, …
        return 0, 0.0
    try:
        return int(osd.get("rotate", 0)) % 360, float(osd.get("orientation_conf", 0.0))
    except (TypeError, ValueError):
        return 0, 0.0


GOOD_ENOUGH_MEAN = 0.88
GOOD_ENOUGH_WORDS = 25


def run_ocr(data: bytes) -> OcrResult:
    """OCR a receipt image. Raises AppError for unavailable engine, bad images, or timeouts.

    Several preprocessed variants are OCR'd (in parallel) and all results are returned in
    ``variants`` so the parser can compare them; ``lines`` is the best single variant.
    """
    cmd = _resolve_tesseract_cmd()
    if not cmd:
        raise AppError(
            "Chưa cài Tesseract OCR trên máy chủ nên chưa thể đọc hóa đơn. "
            "Cài Tesseract (Windows: winget install UB-Mannheim.TesseractOCR) hoặc đặt TESSERACT_CMD, "
            "sau đó khởi động lại backend. Bạn vẫn có thể nhập giao dịch thủ công.",
            503,
            "ocr_unavailable",
        )
    import pytesseract

    pytesseract.pytesseract.tesseract_cmd = cmd
    image = load_image(data)
    gray = _to_grayscale(image)
    score = blur_score(gray)
    warnings: list[str] = []
    if score < BLUR_THRESHOLD:
        warnings.append(
            "Ảnh có vẻ bị mờ hoặc thiếu nét; kết quả OCR có thể sai. Hãy kiểm tra kỹ từng trường."
        )

    tess_config = _tessdata_config(_resolve_tessdata_dir())
    available = _available_languages(pytesseract, tess_config)
    wanted = [lang for lang in settings.ocr_languages.split("+") if lang]
    langs = [lang for lang in wanted if not available or lang in available]
    if "vie" in wanted and available and "vie" not in available:
        warnings.append(
            "Chưa cài gói tiếng Việt cho Tesseract (vie.traineddata) nên dấu tiếng Việt có thể đọc sai."
        )
    lang_str = "+".join(langs or ["eng"])

    prepared = prepare_page(gray)
    steps = list(prepared.steps)

    # 1. Fast path: one plain pass. Clean scans/screenshots stop here.
    first = _run_variant("base", ImageOps.autocontrast(prepared.image, cutoff=1).filter(ImageFilter.SHARPEN), lang_str, 4)
    variants: list[OcrVariant] = [first]

    # 2. Orientation: only when the first pass is weak (sideways / upside-down photos).
    if first.mean_confidence < 0.75 or first.word_count < 15:
        rotate, confidence = detect_orientation(prepared.image)
        if rotate and confidence >= 1.5:
            turned = prepared.image.rotate(-rotate, expand=True, fillcolor=255)
            candidate = _run_variant("base", ImageOps.autocontrast(turned, cutoff=1).filter(ImageFilter.SHARPEN), lang_str, 4)
            if candidate.quality > first.quality * 1.2:  # compare, do not trust OSD blindly
                prepared = PreparedPage(image=turned, steps=steps + [f"Xoay hướng ảnh {rotate}°"], cropped=prepared.cropped)
                steps = prepared.steps
                first = candidate
                variants = [first]

    good_enough = first.mean_confidence >= GOOD_ENOUGH_MEAN and first.word_count >= GOOD_ENOUGH_WORDS
    if not good_enough:
        # 3. Alternative preprocessings, OCR'd in parallel (each Tesseract call is a subprocess).
        from concurrent.futures import ThreadPoolExecutor

        extra = [
            (name, img)
            for name, img in build_variants(prepared.image, gray if prepared.cropped else None)
            if name != "base"
        ]
        with ThreadPoolExecutor(max_workers=min(4, len(extra) or 1)) as pool:
            futures = [pool.submit(_run_variant, name, img, lang_str, 4) for name, img in extra]
            variants.extend(f.result() for f in futures)
        full = next((v for v in variants if v.name == "full"), None)
        cropped = [v for v in variants if v.name != "full"]
        if full is not None and cropped and full.quality > 1.15 * max(v.quality for v in cropped):
            # The uncropped photo reads clearly more text: paper detection cut part of the
            # receipt off. Redo the passes on the whole (deskewed, scaled) photo instead.
            whole, angle = deskew(gray)
            whole, _ = _scale_page(whole)
            steps = [s for s in steps if not s.startswith(("Cắt", "Chỉnh phối cảnh"))]
            steps.append("Bỏ cắt mép giấy (cắt làm mất chữ)")
            redo = [(f"whole-{name}", img) for name, img in build_variants(whole, None) if name in ("base", "flat")]
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures = [pool.submit(_run_variant, name, img, lang_str, 4) for name, img in redo]
                variants = [full, *(f.result() for f in futures)]
        best = max(variants, key=lambda v: v.quality)
        if best.word_count < 20:
            # Sparse layout: try "single uniform block" and "sparse text" segmentation too.
            source = dict(build_variants(prepared.image, None)).get(best.name, prepared.image)
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures = [pool.submit(_run_variant, best.name, source, lang_str, psm) for psm in (6, 11)]
                variants.extend(f.result() for f in futures)

    best = max(variants, key=lambda v: v.quality)
    return OcrResult(
        lines=best.lines,
        languages=lang_str,
        mean_confidence=best.mean_confidence,
        word_count=best.word_count,
        blur_score=round(score, 1),
        width=image.size[0],
        height=image.size[1],
        warnings=warnings,
        variants=variants,
        best_variant=f"{best.name}/psm{best.psm}",
        preprocessing=steps,
    )
