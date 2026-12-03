"""PaddleOCR receipt engine: reading order, tiling, orientation, engine selection, API contract
(rawOcr / extractedData), review → save, and real PaddleOCR runs on Vietnamese receipts.

Unit and API tests use fake OCR output and run everywhere. Tests marked ``paddle_ready`` run
the real PP-OCRv6 models and are skipped when paddleocr/paddlepaddle are not installed
(see README: Python 3.13 + requirements-ocr.txt).
"""
from __future__ import annotations

import datetime as dt
import io

import pytest
from PIL import Image

from app.core.errors import AppError
from app.models import ProductScan
from app.services.receipt import engine, ocr, paddle_ocr
from app.services.receipt import service as receipt_service
from app.services.receipt.ocr import OcrLine, OcrResult, OcrSegment, OcrVariant
from app.services.receipt.paddle_ocr import _Box, order_boxes
from tests import receipt_benchmark as bench
from tests.conftest import register_user
from tests.receipt_images import SAMPLES, fonts_available, long_receipt_lines, on_table, render_receipt, sample_bytes


def box(text: str, x0: float, y0: float, x1: float, y1: float, score: float = 0.97, dy: float = 0.0, flipped=False) -> _Box:
    """Axis-aligned box; ``dy`` lifts the right edge (tilted line)."""
    return _Box(text, score, [(x0, y0), (x1, y0 + dy), (x1, y1 + dy), (x0, y1)], flipped)


def texts(rows: list[list[_Box]]) -> list[str]:
    return [" ".join(b.text for b in row) for row in rows]


# ── reading order (no PaddleOCR needed) ───────────────────────────────────────────


def test_label_and_amount_boxes_form_one_row_in_reading_order():
    boxes = [
        box("162,700", 380, 390, 430, 406),  # amount detected first (right column)
        box("TỔNG TIỀN HÀNG", 77, 389, 209, 410),
        box("PHIẾU TÍNH TIỀN", 78, 212, 233, 232),
        box("-7,400", 288, 390, 331, 405),
        box("Tiền cần thanh toán", 80, 410, 201, 424),
        box("162,700", 376, 407, 430, 423),
    ]
    assert texts(order_boxes(boxes)) == [
        "PHIẾU TÍNH TIỀN",
        "TỔNG TIỀN HÀNG -7,400 162,700",
        "Tiền cần thanh toán 162,700",
    ]


def test_rows_stay_separate_on_a_tilted_photo():
    # Text slopes down 8 % to the right: the amount of row 1 sits lower than the label of row 2
    # would on a straight page. Skew compensation keeps label and amount together.
    rows = []
    for i, (label, amount) in enumerate([("Cà phê sữa", "39.000"), ("Trà sen", "45.000"), ("Tổng cộng", "84.000")]):
        y = 100 + i * 40
        rows += [
            box(label, 50, y, 300, y + 24, dy=20),  # 250 px wide → +20 px at the right edge
            box(amount, 700, y + 52, 820, y + 76, dy=10),
        ]
    assert texts(order_boxes(rows)) == ["Cà phê sữa 39.000", "Trà sen 45.000", "Tổng cộng 84.000"]


def test_stacked_boxes_at_the_same_x_are_not_merged():
    boxes = [box("GOLDEN FARM", 70, 300, 260, 318), box("2 X 42,000", 72, 310, 240, 330)]
    assert len(order_boxes(boxes)) == 2


def test_tile_ranges_cover_long_receipts_with_overlap():
    assert paddle_ocr.tile_ranges(1000, 2000) == [(0, 2000)]
    ranges = paddle_ocr.tile_ranges(900, 9000)
    assert ranges[0][0] == 0 and ranges[-1][1] == 9000 and len(ranges) > 3
    for (_, prev_bottom), (top, _) in zip(ranges, ranges[1:]):
        assert prev_bottom - top == paddle_ocr.TILE_OVERLAP


def test_tiled_recognition_keeps_lines_in_the_overlap_once(monkeypatch):
    page = Image.new("RGB", (500, 3000), "white")
    ranges = paddle_ocr.tile_ranges(*page.size)
    assert len(ranges) >= 2
    # Text lines (page y centres); the first lies in the overlap of tiles 0 and 1.
    line_ys = [ranges[1][0] + 40, ranges[1][0] + 400, page.size[1] - 30]
    calls: list[int] = []

    def predict(img):
        top = ranges[len(calls)][0]  # tiles are OCR'd top to bottom
        calls.append(top)
        found = [
            box(f"line{i}", 20, y - 10 - top, 300, y + 10 - top)
            for i, y in enumerate(line_ys)
            if top <= y - 10 and y + 10 <= top + img.size[1]
        ]
        return found, 0

    monkeypatch.setattr(paddle_ocr, "_predict", predict)
    boxes, _angle, tiles = paddle_ocr.recognize(page)
    assert tiles == len(ranges) == len(calls)
    assert sorted(b.text for b in boxes) == ["line0", "line1", "line2"]  # seen twice, kept once


def test_sideways_and_upside_down_detection():
    tall = [box(f"word{i}", 10 + 40 * i, 10, 40 + 40 * i, 200) for i in range(5)]
    wide = [box(f"word{i}", 10, 10 + 40 * i, 300, 40 + 40 * i) for i in range(5)]
    assert paddle_ocr.looks_sideways(tall) and not paddle_ocr.looks_sideways(wide)
    flipped = [box(b.text, *b.bbox, flipped=True) for b in wide]
    assert paddle_ocr.flipped_ratio(flipped) == 1.0 and paddle_ocr.flipped_ratio(wide) == 0.0
    assert paddle_ocr.orientation_score(flipped) == 0.0 < paddle_ocr.orientation_score(wide)


# ── engine selection ─────────────────────────────────────────────────────────────


def _fake_paddle_result() -> OcrResult:
    rows = [
        [("SIÊU THỊ CO.OPMART CỐNG QUỲNH", 0.97, (60, 40, 620, 80))],
        [("Ngày: 15/03/2025 18:42", 0.98, (60, 100, 420, 130))],
        [("Sữa tươi Vinamilk 1L", 0.96, (60, 160, 380, 190)), ("2 x 32.000", 0.95, (420, 160, 560, 190)), ("64.000", 0.99, (700, 160, 800, 190))],
        [("Bánh mì sandwich", 0.96, (60, 200, 360, 230)), ("1 x 28.500", 0.95, (420, 200, 560, 230)), ("28.500", 0.99, (700, 200, 800, 230))],
        [("@#", 0.21, (300, 240, 330, 260))],  # noise: kept in rawOcr, ignored by the parser
        [("Tổng cộng:", 0.97, (60, 280, 240, 310)), ("92.500", 0.99, (700, 280, 800, 310))],
        [("Tiền khách đưa:", 0.97, (60, 320, 280, 350)), ("100.000", 0.99, (690, 320, 800, 350))],
        [("Tiền thừa:", 0.97, (60, 360, 230, 390)), ("7.500", 0.99, (710, 360, 800, 390))],
    ]
    lines, parse_lines, segments = [], [], []
    for r, row in enumerate(rows):
        segs = []
        for text, conf, bb in row:
            segs.append(OcrSegment(len(segments) + len(segs), r, text, conf, bb, [(bb[0], bb[1]), (bb[2], bb[1]), (bb[2], bb[3]), (bb[0], bb[3])]))
        line = OcrLine(" ".join(s.text for s in segs), sum(s.confidence for s in segs) / len(segs), (segs[0].bbox[0], segs[0].bbox[1], segs[-1].bbox[2], segs[-1].bbox[3]), segs)
        lines.append(line)
        segments.extend(segs)
        confident = [s for s in segs if s.confidence >= 0.5]
        if confident:
            parse_lines.append(OcrLine(" ".join(s.text for s in confident), sum(s.confidence for s in confident) / len(confident)))
    words = sum(len(s.text.split()) for s in segments)
    return OcrResult(
        lines=lines, languages="vi+en", mean_confidence=0.95, word_count=words, blur_score=300.0, width=900, height=450,
        variants=[OcrVariant("paddle", 0, parse_lines, 0.96, words - 1)], best_variant="paddle/psm0",
        engine="paddleocr", segments=segments,
        engine_info={"detModel": "PP-OCRv6_small_det", "recModel": "PP-OCRv6_small_rec", "pageWidth": 900, "pageHeight": 450, "rotation": 0, "seconds": 1.2},
    )


def test_paddle_is_the_default_engine_and_tesseract_only_a_fallback(monkeypatch):
    monkeypatch.setattr(paddle_ocr, "run_ocr", lambda _d: _fake_paddle_result())
    with engine.use_engine("paddle"):
        assert engine.run_ocr(b"x").engine == "paddleocr"

    def unavailable(_d):
        raise paddle_ocr.PaddleUnavailable("not installed")

    monkeypatch.setattr(paddle_ocr, "run_ocr", unavailable)
    fallback = OcrResult(lines=[], languages="vie+eng", mean_confidence=0.9, word_count=10, blur_score=100, width=1, height=1)
    monkeypatch.setattr(ocr, "run_ocr", lambda _d: fallback)
    monkeypatch.setattr(engine, "_tesseract_available", lambda: True)
    with engine.use_engine("paddle"):
        result = engine.run_ocr(b"x")
    assert result.engine == "tesseract" and result.warnings[0] == engine.FALLBACK_WARNING

    monkeypatch.setattr(engine, "_tesseract_available", lambda: False)
    with engine.use_engine("paddle"), pytest.raises(AppError) as err:
        engine.run_ocr(b"x")
    assert err.value.status_code == 503 and err.value.code == "ocr_unavailable"


def test_no_engine_available_returns_503_from_the_api(client, auth, monkeypatch):
    def unavailable(_d):
        raise paddle_ocr.PaddleUnavailable("not installed")

    monkeypatch.setattr(paddle_ocr, "run_ocr", unavailable)
    monkeypatch.setattr(engine, "_tesseract_available", lambda: False)
    with engine.use_engine("paddle"):
        res = client.post("/api/scanner/receipt", headers=auth["headers"], files={"file": ("r.png", _png(), "image/png")})
    assert res.status_code == 503 and "PaddleOCR" in res.json()["detail"]


def _png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (400, 400), "white").save(buf, "PNG")
    return buf.getvalue()


# ── API contract: rawOcr + extractedData, debug record, review → save ──────────────


def test_scan_returns_complete_raw_ocr_and_extracted_data(client, auth, monkeypatch, db_session):
    monkeypatch.setattr(receipt_service.engine, "run_ocr", lambda _d: _fake_paddle_result())
    res = client.post("/api/scanner/receipt", headers=auth["headers"], files={"file": ("r.png", _png(), "image/png")})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["engine"] == "paddleocr"

    raw = body["rawOcr"]
    assert raw["engine"] == "paddleocr" and raw["models"] == ["PP-OCRv6_small_det", "PP-OCRv6_small_rec"]
    # Every line, in reading order, including the low-confidence noise line.
    assert [line["text"] for line in raw["lines"]][:3] == [
        "SIÊU THỊ CO.OPMART CỐNG QUỲNH",
        "Ngày: 15/03/2025 18:42",
        "Sữa tươi Vinamilk 1L 2 x 32.000 64.000",
    ]
    assert "@#" in [line["text"] for line in raw["lines"]]
    assert raw["text"].splitlines() == [line["text"] for line in raw["lines"]]
    assert len(raw["boxes"]) == 15 and [b["index"] for b in raw["boxes"]] == list(range(15))
    first = raw["boxes"][0]
    assert first["bbox"] == [60, 40, 620, 80] and first["confidence"] == 0.97 and len(first["polygon"]) == 4
    noise = next(b for b in raw["boxes"] if b["text"] == "@#")
    assert noise["confidence"] == 0.21 and noise["row"] == 4
    assert raw["lines"][2]["boxIndexes"] == [2, 3, 4]

    data = body["extractedData"]
    assert data["merchant"]["value"] == "SIÊU THỊ CO.OPMART CỐNG QUỲNH"
    assert data["date"]["value"] == "2025-03-15"
    assert data["total"]["value"] == 92_500 and data["currency"]["value"] == "VND"
    assert data["subtotal"] is None and data["tax"] is None and data["discount"] is None  # not printed → null
    assert [(i["name"], i["quantity"], i["unitPrice"], i["amount"]) for i in data["items"]] == [
        ("Sữa tươi Vinamilk 1L", 2, 32_000, 64_000),
        ("Bánh mì sandwich", 1, 28_500, 28_500),
    ]
    # Same values as the top-level fields the review form uses.
    assert body["total"] == data["total"] and body["merchant"] == data["merchant"]

    record = db_session.get(ProductScan, body["scanId"])
    assert record.provider == "paddleocr"
    assert record.raw_extraction["rawOcr"]["boxes"][0]["bbox"] == [60, 40, 620, 80]
    assert record.raw_extraction["extractedData"]["total"]["value"] == 92_500


def test_debug_record_is_user_scoped_and_review_saves_a_transaction(client, monkeypatch):
    monkeypatch.setattr(receipt_service.engine, "run_ocr", lambda _d: _fake_paddle_result())
    alice = register_user(client, email="alice.paddle@example.com", name="Alice")
    bob = register_user(client, email="bob.paddle@example.com", name="Bob")
    scan = client.post("/api/scanner/receipt", headers=alice["headers"], files={"file": ("r.png", _png(), "image/png")}).json()

    debug = client.get(f"/api/scanner/receipts/{scan['scanId']}", headers=alice["headers"])
    assert debug.status_code == 200
    assert debug.json()["extraction"]["rawOcr"]["lines"][0]["text"] == "SIÊU THỊ CO.OPMART CỐNG QUỲNH"
    assert client.get(f"/api/scanner/receipts/{scan['scanId']}", headers=bob["headers"]).status_code == 404
    assert client.get(f"/api/scanner/receipts/{scan['scanId']}").status_code == 401

    # The user corrects the merchant and amount in the review form, then saves.
    today = dt.date.today().isoformat()
    payload = {
        "title": "Co.opmart Cống Quỳnh",
        "merchant": "Co.opmart Cống Quỳnh",
        "amount": 95_000,
        "type": "expense",
        "category": "shopping",
        "date": today,
        "note": "Quét từ hóa đơn",
    }
    saved = client.post("/api/transactions", headers=alice["headers"], json=payload)
    assert saved.status_code == 201, saved.text
    page = client.get("/api/transactions", headers=alice["headers"], params={"search": "Cống Quỳnh"}).json()
    assert page["total"] == 1 and page["items"][0]["amount"] == 95_000 and page["items"][0]["date"] == today
    assert client.get("/api/transactions", headers=bob["headers"], params={"search": "Cống Quỳnh"}).json()["total"] == 0


def test_ocr_status_reports_paddle_models(client, auth, monkeypatch):
    monkeypatch.setattr(
        paddle_ocr, "status",
        lambda: {"installed": True, "loaded": True, "error": None, "paddleocrVersion": "3.8.0",
                 "detModel": "PP-OCRv6_small_det", "recModel": "PP-OCRv6_small_rec", "modelDir": "/m"},
    )
    with engine.use_engine("paddle"):
        body = client.get("/api/scanner/ocr-status", headers=auth["headers"]).json()
    assert body["available"] is True and body["engine"] == "paddleocr"
    assert body["models"] == ["PP-OCRv6_small_det", "PP-OCRv6_small_rec"] and body["languages"] == ["vi", "en"]


# ── real PaddleOCR on Vietnamese receipts ────────────────────────────────────────

paddle_ready = pytest.mark.skipif(
    not (paddle_ocr.installed() and fonts_available()),
    reason="paddleocr/paddlepaddle (Python ≤3.13) or a Vietnamese-capable font is not installed",
)
VN_SAMPLES = [s for s in SAMPLES if s.key.startswith("vn_")]


def _rotate(data: bytes, degrees: int) -> bytes:
    buf = io.BytesIO()
    Image.open(io.BytesIO(data)).rotate(degrees, expand=True).save(buf, "PNG")
    return buf.getvalue()


VARIANTS = {
    "clean": lambda s: sample_bytes(s),
    "photo": lambda s: on_table(sample_bytes(s, fmt="JPEG"), angle=5.0, perspective=True),
    "blurry": lambda s: sample_bytes(s, blur=1.6),
    "rot90": lambda s: _rotate(sample_bytes(s), 90),
    "rot180": lambda s: _rotate(sample_bytes(s), 180),
}


@paddle_ready
@pytest.mark.parametrize("variant", list(VARIANTS))
@pytest.mark.parametrize("sample", VN_SAMPLES, ids=[s.key for s in VN_SAMPLES])
def test_paddle_reads_vietnamese_receipts(client, auth, sample, variant):
    with engine.use_engine("paddle"):
        res = client.post(
            "/api/scanner/receipt", headers=auth["headers"], files={"file": ("r.png", VARIANTS[variant](sample), "image/png")}
        )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["engine"] == "paddleocr"
    raw = body["rawOcr"]
    assert raw["boxes"] and all(0 <= b["confidence"] <= 1 and len(b["bbox"]) == 4 for b in raw["boxes"])
    # Reading order: the merchant (first printed line) comes before the total line.
    lines = [line["text"] for line in raw["lines"]]
    total_line = next(i for i, t in enumerate(lines) if any(a in t for a in (f"{sample.total:,}".replace(",", "."),)))
    assert bench._same_merchant(lines[0], [sample.merchant]) or bench._same_merchant(lines[1], [sample.merchant])
    assert total_line > 1
    # Fields: correct, or explicitly flagged for review. Never silently wrong, never invented.
    for key, truth in (("total", sample.total), ("date", sample.date), ("currency", sample.currency)):
        field = body["extractedData"][key]
        if field["value"] is not None and field["value"] != truth:
            assert field["needsReview"], (key, field, truth)
    assert body["extractedData"]["total"]["value"] == sample.total


@paddle_ready
def test_paddle_reads_a_long_receipt_completely(client, auth):
    lines, total = long_receipt_lines()
    data = render_receipt(lines, mono=True, width=900, font_size=26)
    with engine.use_engine("paddle"):
        body = client.post("/api/scanner/receipt", headers=auth["headers"], files={"file": ("long.png", data, "image/png")}).json()
    assert body["extractedData"]["total"]["value"] == total
    assert len(body["extractedData"]["items"]) >= 30
    assert len(body["rawOcr"]["lines"]) >= len(lines) - 2  # every printed line is kept


def _very_long_receipt() -> tuple[list[str], int, int]:
    """~80 printed lines: tall enough to be OCR'd in several overlapping tiles."""
    from tests.receipt_images import LONG_ITEMS

    lines = ["SIÊU THỊ BÁCH HÓA XANH", "Ngày: 28/02/2026 19:05", "-" * 32]
    total = 0
    items = 0
    for round_ in (1, 2):
        for name, qty, price in LONG_ITEMS:
            amount = qty * price
            total += amount
            items += 1
            lines.append(f"{name[:18]:<18} L{round_} {qty} x {price:,}  {amount:,}".replace(",", "."))
    lines += ["-" * 32, f"Tổng thanh toán:     {total:,}".replace(",", "."), "Cảm ơn quý khách!"]
    return lines, total, items


@paddle_ready
def test_paddle_tiles_an_extremely_long_receipt(client, auth):
    lines, total, items = _very_long_receipt()
    data = render_receipt(lines, mono=True, width=900, font_size=26)
    with engine.use_engine("paddle"):
        body = client.post("/api/scanner/receipt", headers=auth["headers"], files={"file": ("long.png", data, "image/png")}).json()
    assert any("Hóa đơn dài" in step for step in body["preprocessing"]), body["preprocessing"]
    assert body["extractedData"]["total"]["value"] == total
    # Lines in the tile overlaps are kept once: about one OCR line per printed line.
    assert len(lines) - 3 <= len(body["rawOcr"]["lines"]) <= len(lines) + 3
    assert len(body["extractedData"]["items"]) >= items - 4


# ── real receipt photos (git-ignored images) ──────────────────────────────────────


@pytest.fixture(scope="module")
def paddle_benchmark():
    return bench.run_benchmark(include_degraded=True, engine_name="paddle")


@paddle_ready
@pytest.mark.skipif(not bench.available(), reason="real receipt images not available")
def test_paddle_real_receipts_never_silently_wrong(paddle_benchmark):
    bad = [(r.name, f, s) for r in paddle_benchmark for f, s in r.outcomes.items() if s in ("silent_wrong", "invented")]
    assert bad == []
    originals = bench.summarize([r for r in paddle_benchmark if "#" not in r.name])

    def good(name: str) -> int:
        return originals[name].get("correct", 0) + originals[name].get("correct_null", 0)

    # 8 real photos. Measured with PP-OCRv6 small: total 7, date 8, currency 8, merchant 7.
    assert good("total") >= 7 and good("date") >= 7 and good("currency") >= 7 and good("merchant") >= 6
    degraded = [r.outcomes.get("total") for r in paddle_benchmark if "#" in r.name]
    assert all(s in ("correct", "flagged_wrong") for s in degraded), degraded
    assert degraded.count("correct") >= 14  # measured 15 / 16
