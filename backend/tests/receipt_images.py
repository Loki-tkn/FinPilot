"""Synthetic receipt images for OCR tests (generated at test time, nothing binary committed).

Each receipt carries its ground truth so tests can assert on extracted values.
"""
from __future__ import annotations

import io
import random
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONT_CANDIDATES = (
    r"C:\Windows\Fonts\arial.ttf",
    r"C:\Windows\Fonts\cour.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    "/Library/Fonts/Arial.ttf",
)
MONO_CANDIDATES = (
    r"C:\Windows\Fonts\cour.ttf",
    r"C:\Windows\Fonts\consola.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
)


def _font(candidates: tuple[str, ...], size: int) -> ImageFont.FreeTypeFont | None:
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return None


def fonts_available() -> bool:
    return _font(FONT_CANDIDATES, 20) is not None


@dataclass
class SampleReceipt:
    key: str
    lines: list[str]
    merchant: str | None
    date: str | None  # ISO
    total: int | float | None
    currency: str | None
    category: str | None
    mono: bool = False


SAMPLES: list[SampleReceipt] = [
    SampleReceipt(
        key="vn_supermarket",
        lines=[
            "SIÊU THỊ CO.OPMART CỐNG QUỲNH",
            "189C Cống Quỳnh, Q.1, TP.HCM",
            "MST: 0301175691",
            "HÓA ĐƠN BÁN LẺ",
            "Ngày: 15/03/2025  18:42",
            "Số HĐ: 000123",
            "--------------------------------",
            "Sữa tươi Vinamilk 1L    2 x 32.000    64.000",
            "Bánh mì sandwich        1 x 28.500    28.500",
            "Trứng gà hộp 10         1 x 45.000    45.000",
            "Táo Envy                1 x 50.000    50.000",
            "--------------------------------",
            "Tổng cộng:                       187.500",
            "Tiền khách đưa:                  200.000",
            "Tiền thừa:                        12.500",
            "Cảm ơn quý khách!",
        ],
        merchant="SIÊU THỊ CO.OPMART CỐNG QUỲNH",
        date="2025-03-15",
        total=187_500,
        currency="VND",
        category="shopping",
        mono=True,
    ),
    SampleReceipt(
        key="vn_cafe",
        lines=[
            "HIGHLANDS COFFEE",
            "Chi nhánh Nguyễn Huệ",
            "PHIẾU THANH TOÁN",
            "Ngày 02/01/2025 09:15",
            "Phin sữa đá                39.000",
            "Trà sen vàng               45.000",
            "Bánh mì que                25.000",
            "Tạm tính                  109.000",
            "Giảm giá                  -10.900",
            "Thành tiền                 98.100 đ",
            "Wifi: highlands2025",
        ],
        merchant="HIGHLANDS COFFEE",
        date="2025-01-02",
        total=98_100,
        currency="VND",
        category="food",
    ),
    SampleReceipt(
        key="en_restaurant_usd",
        lines=[
            "THE GOLDEN SPOON",
            "123 Main Street, Springfield",
            "Tel: (555) 123-4567",
            "Date: 03/14/2025   7:32 PM",
            "Burger Deluxe            12.50",
            "French Fries              4.25",
            "Coca-Cola                 2.99",
            "Subtotal                $19.74",
            "Tax 8%                   $1.58",
            "TOTAL                   $21.32",
            "CASH                    $25.00",
            "CHANGE                   $3.68",
            "Thank you for dining with us!",
        ],
        merchant="THE GOLDEN SPOON",
        date="2025-03-14",
        total=21.32,
        currency="USD",
        category="food",
    ),
    SampleReceipt(
        key="vn_pharmacy",
        lines=[
            "NHÀ THUỐC LONG CHÂU",
            "379 Hai Bà Trưng, Q.3",
            "Ngày 7 tháng 4 năm 2025",
            "Panadol Extra             2   25.000    50.000",
            "Vitamin C 1000mg          1  200.000   200.000",
            "Khẩu trang y tế           1 1.000.000 1.000.000",
            "Tổng thanh toán:     1.250.000 VNĐ",
            "Hotline: 1800 6928",
        ],
        merchant="NHÀ THUỐC LONG CHÂU",
        date="2025-04-07",
        total=1_250_000,
        currency="VND",
        category="health",
    ),
    SampleReceipt(
        key="vn_petrol",
        lines=[
            "PETROLIMEX",
            "CỬA HÀNG XĂNG DẦU SỐ 12",
            "Thời gian: 2025-05-20 07:10",
            "Mặt hàng: Xăng RON 95-III",
            "Số lượng: 6,12 lít",
            "Đơn giá: 24.510",
            "Thành tiền: 150.000 VND",
        ],
        merchant="PETROLIMEX",
        date="2025-05-20",
        total=150_000,
        currency="VND",
        category="transport",
    ),
    SampleReceipt(
        key="en_grocery_amount_due",
        lines=[
            "FRESH MART GROCERY",
            "Receipt #48213",
            "12 Mar 2025 10:05",
            "Milk 2L                   3.49",
            "Bread                     2.75",
            "Eggs 12ct                 4.10",
            "Sub Total                10.34",
            "Discount                 -1.00",
            "AMOUNT DUE         USD    9.34",
            "VISA ****1234             9.34",
        ],
        merchant="FRESH MART GROCERY",
        date="2025-03-12",
        total=9.34,
        currency="USD",
        category="shopping",
    ),
]


def render_receipt(
    lines: list[str],
    *,
    mono: bool = False,
    width: int = 900,
    font_size: int = 30,
    rotate: float = 0.0,
    noise: bool = False,
    blur: float = 0.0,
    paper: int = 255,
    fmt: str = "PNG",
    seed: int = 7,
) -> bytes:
    font = _font(MONO_CANDIDATES if mono else FONT_CANDIDATES, font_size) or _font(FONT_CANDIDATES, font_size)
    if font is None:
        raise RuntimeError("No TrueType font with Vietnamese glyphs available")
    line_h = int(font_size * 1.55)
    height = 80 + line_h * len(lines) + 60
    image = Image.new("L", (width, height), paper)
    draw = ImageDraw.Draw(image)
    y = 60
    for line in lines:
        draw.text((50, y), line, fill=20, font=font)
        y += line_h
    if noise:
        rng = random.Random(seed)
        px = image.load()
        for _ in range(width * height // 60):
            x, yy = rng.randrange(width), rng.randrange(height)
            px[x, yy] = max(0, min(255, px[x, yy] + rng.randint(-60, 60)))
    if rotate:
        image = image.rotate(rotate, expand=True, fillcolor=paper, resample=Image.Resampling.BICUBIC)
    if blur:
        image = image.filter(ImageFilter.GaussianBlur(blur))
    out = io.BytesIO()
    if fmt == "JPEG":
        image.convert("RGB").save(out, "JPEG", quality=70)
    else:
        image.save(out, fmt)
    return out.getvalue()


def sample_bytes(sample: SampleReceipt, **kwargs) -> bytes:
    return render_receipt(sample.lines, mono=sample.mono, **kwargs)


def blank_image(size: tuple[int, int] = (800, 1000), color: int = 255) -> bytes:
    out = io.BytesIO()
    Image.new("L", size, color).save(out, "PNG")
    return out.getvalue()


def photo_without_text(size: tuple[int, int] = (900, 700), seed: int = 3) -> bytes:
    """Smooth colour gradient with soft blobs, like a photo of a non-document scene."""
    rng = random.Random(seed)
    image = Image.new("RGB", size)
    px = image.load()
    for x in range(size[0]):
        for y in range(0, size[1]):
            px[x, y] = (int(80 + 120 * x / size[0]), int(140 + 60 * y / size[1]), 170)
    draw = ImageDraw.Draw(image)
    for _ in range(6):
        cx, cy, r = rng.randrange(size[0]), rng.randrange(size[1]), rng.randrange(40, 160)
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(rng.randrange(256), rng.randrange(256), rng.randrange(256)))
    image = image.filter(ImageFilter.GaussianBlur(6))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=85)
    return out.getvalue()


def tiny_image() -> bytes:
    out = io.BytesIO()
    Image.new("L", (120, 90), 255).save(out, "PNG")
    return out.getvalue()


# ── photo-like degradations (used for synthetic tests and to stress real photos) ────


def _to_image(data: bytes) -> Image.Image:
    return Image.open(io.BytesIO(data)).convert("RGB")


def _jpeg(image: Image.Image, quality: int = 80) -> bytes:
    out = io.BytesIO()
    image.convert("RGB").save(out, "JPEG", quality=quality)
    return out.getvalue()


def _perspective_coeffs(src_quad, dst_quad):
    """Coefficients for Image.transform(PERSPECTIVE): output point (dst) → input point (src)."""
    from app.services.receipt.ocr import _solve_linear

    rows, values = [], []
    for (x, y), (u, v) in zip(dst_quad, src_quad):
        rows.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        values.append(u)
        rows.append([0, 0, 0, x, y, 1, -v * x, -v * y])
        values.append(v)
    return _solve_linear(rows, values)


def tilt(data: bytes, degrees: float = 9.0, background: tuple[int, int, int] = (55, 45, 40)) -> bytes:
    image = _to_image(data)
    return _jpeg(image.rotate(degrees, expand=True, fillcolor=background, resample=Image.Resampling.BICUBIC))


def low_light(data: bytes) -> bytes:
    """Dim, low-contrast, noisy JPEG (evening photo without flash)."""
    from PIL import ImageEnhance

    image = ImageEnhance.Brightness(_to_image(data)).enhance(0.42)
    image = ImageEnhance.Contrast(image).enhance(0.8)
    noise = Image.effect_noise(image.size, 28).convert("RGB")
    return _jpeg(Image.blend(image, noise, 0.12), quality=70)


def blurry(data: bytes) -> bytes:
    image = _to_image(data)
    return _jpeg(image.filter(ImageFilter.GaussianBlur(max(0.8, image.size[0] / 750))))


def keystone(data: bytes, background: tuple[int, int, int] = (60, 50, 45)) -> bytes:
    """Photo taken at an angle: the paper becomes a trapezoid on a dark table."""
    image = _to_image(data)
    w, h = image.size
    canvas_w, canvas_h = int(w * 1.3), int(h * 1.15)
    dst = [(0.20 * canvas_w, 0.06 * canvas_h), (0.80 * canvas_w, 0.08 * canvas_h),
           (0.92 * canvas_w, 0.94 * canvas_h), (0.06 * canvas_w, 0.92 * canvas_h)]
    src = [(0, 0), (w, 0), (w, h), (0, h)]
    coeffs = _perspective_coeffs(src, dst)
    warped = image.transform((canvas_w, canvas_h), Image.Transform.PERSPECTIVE, coeffs,
                             Image.Resampling.BICUBIC, fillcolor=background)
    return _jpeg(warped)


DEGRADATIONS = {"tilted": tilt, "low_light": low_light, "blurry": blurry, "keystone": keystone}


def on_table(data: bytes, *, angle: float = 4.0, perspective: bool = False) -> bytes:
    """A synthetic receipt photographed on a dark table (crop, deskew, perspective tests)."""
    receipt = _to_image(data)
    w, h = receipt.size
    canvas = Image.new("RGB", (int(w * 1.5), int(h * 1.25)), (70, 55, 45))
    rng = random.Random(11)
    px = canvas.load()
    for _ in range(canvas.size[0] * canvas.size[1] // 40):  # wood-like speckle
        x, y = rng.randrange(canvas.size[0]), rng.randrange(canvas.size[1])
        shade = rng.randint(-25, 25)
        px[x, y] = tuple(max(0, min(255, c + shade)) for c in px[x, y])
    canvas.paste(receipt, ((canvas.size[0] - w) // 2, (canvas.size[1] - h) // 2))
    photo = canvas.rotate(angle, expand=False, fillcolor=(70, 55, 45), resample=Image.Resampling.BICUBIC)
    data = _jpeg(photo, quality=85)
    return keystone(data, background=(70, 55, 45)) if perspective else data


LONG_ITEMS = [
    ("Gạo ST25 túi 5kg", 1, 189_000), ("Dầu ăn Tường An 1L", 2, 52_000), ("Nước mắm Nam Ngư 500ml", 1, 38_500),
    ("Đường trắng Biên Hòa 1kg", 1, 27_000), ("Sữa đặc Ông Thọ", 3, 24_500), ("Mì Hảo Hảo thùng", 1, 115_000),
    ("Trứng gà ta hộp 10", 2, 42_000), ("Thịt ba chỉ 500g", 1, 79_000), ("Cá basa phi lê", 1, 65_000),
    ("Rau muống bó", 2, 9_000), ("Cà chua 1kg", 1, 28_000), ("Hành tây 500g", 1, 17_500),
    ("Tỏi Lý Sơn 200g", 1, 45_000), ("Nước suối Aquafina 1.5L", 6, 9_500), ("Bia Saigon lon", 6, 16_000),
    ("Coca-Cola lon 320ml", 6, 9_800), ("Bột giặt OMO 3kg", 1, 179_000), ("Nước rửa chén Sunlight", 1, 39_900),
    ("Kem đánh răng P/S", 2, 32_000), ("Dầu gội Clear 650g", 1, 159_000), ("Giấy vệ sinh Pulppy", 1, 72_000),
    ("Khăn giấy Tempo", 2, 21_000), ("Bánh quy Cosy", 2, 33_500), ("Snack Oishi", 4, 6_000),
    ("Cà phê G7 hộp", 1, 54_000), ("Trà Lipton túi lọc", 1, 41_000), ("Sữa chua Vinamilk lốc", 2, 28_000),
    ("Phô mai Con Bò Cười", 1, 36_500), ("Xúc xích Đức Việt", 1, 47_000), ("Chả lụa 500g", 1, 85_000),
    ("Táo Mỹ 1kg", 1, 89_000), ("Chuối già nải", 1, 32_000), ("Nho xanh 500g", 1, 75_000),
    ("Bánh mì sandwich", 1, 28_500), ("Bơ Tường An 200g", 1, 29_000),
]


def long_receipt_lines() -> tuple[list[str], int]:
    lines = [
        "SIÊU THỊ CO.OPMART NGUYỄN KIỆM",
        "571 Nguyễn Kiệm, P.9, Q.Phú Nhuận",
        "HÓA ĐƠN BÁN LẺ",
        "Ngày: 28/02/2026  19:05",
        "--------------------------------",
    ]
    subtotal = 0
    for name, qty, price in LONG_ITEMS:
        amount = qty * price
        subtotal += amount
        lines.append(f"{name:<24} {qty} x {price:,}  {amount:,}".replace(",", "."))
    discount = 50_000
    total = subtotal - discount
    cash = ((total // 100_000) + 1) * 100_000
    lines += [
        "--------------------------------",
        f"Tổng tiền hàng:          {subtotal:,}".replace(",", "."),
        f"Giảm giá thành viên:     -{discount:,}".replace(",", "."),
        f"Tổng thanh toán:         {total:,}".replace(",", "."),
        f"Tiền khách đưa:          {cash:,}".replace(",", "."),
        f"Tiền thừa:               {cash - total:,}".replace(",", "."),
        "Cảm ơn quý khách!",
    ]
    return lines, total


NON_RECEIPT_TEXT = [
    "Chương 1. Giới thiệu",
    "Tài liệu này mô tả cách sử dụng ứng dụng",
    "quản lý tài chính cá nhân cho sinh viên.",
    "Hãy đọc kỹ hướng dẫn trước khi bắt đầu.",
]
