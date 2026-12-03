"""OCR accuracy regressions: preprocessing, multi-pass comparison, summary amounts, validation.

Parser tests replay OCR output captured from real photos (no Tesseract needed). OCR tests use
generated photo-like receipts (long, keystoned, low-light, upside-down, ruled separators).
"""
from __future__ import annotations

import datetime as dt
import io

import pytest
from PIL import Image, ImageDraw

from app.services.receipt import ocr
from app.services.receipt.parser import (
    Line,
    classify_summary,
    parse_receipt,
    parse_variants,
    repair_numbers,
    repair_summary_numbers,
)
from tests.conftest import register_user
from tests.receipt_images import (
    SAMPLES,
    fonts_available,
    keystone,
    long_receipt_lines,
    low_light,
    on_table,
    render_receipt,
    sample_bytes,
)

TODAY = dt.date(2026, 12, 3)


def _lines(*rows: tuple[float, str]) -> list[Line]:
    return [Line(text, conf) for conf, text in rows]


def _plain(*texts: str, conf: float = 0.93) -> list[Line]:
    return [Line(t, conf) for t in texts]


# ── the user's WinMart receipt: three OCR passes captured from the new pipeline ─────

WINMART_BASE = _lines(
    (0.68, "PHIEU TÍNH TIEN (1E S2)"),
    (0.61, "03/12/2026 11:16|MSCH:3352|PTT:335201261200465"),
    (0.60, "NV:09010845|Mð ve CQT: TY M1-26-MX4H6-12046500465"),
    (0.94, "Mặt hàng KM T.Tién"),
    (0.78, "GOLDEN FARM MI sợi tròn ... 42 200"),
    (0.81, "OTOK! OTOKI Mi Ý 500g -7,400 36.60C"),
    (0.82, "VINAMILK Sữa tiệt trùng kđ.. 84,000"),
    (0.90, "2 X 42,000"),
    (0.93, "TONG TIEN HANG -7 400 162,700"),
    (0.90, "Tiền can thanh toán 1 62,700"),
    (0.79, "SDT Khách: ***939 Điểm tích lũy: oO"),
    (0.35, "\\ Truy cap muathoadon winmartyn [rong IO Pray"),
)
WINMART_FLAT = _lines(
    (0.70, "PHiÉU TÍNH TIEN E2?"),
    (0.61, "03/12/2026 11:16|MSCH.3352|PTT:335201261200465"),
    (0.92, "Mặt hàng KM T.Tidn"),
    (0.87, "GOLDEN FARM MI sợi tròn ... 42 20C"),
    (0.81, "OTOKI OTOKI Mi Ý 500g -7,400 36,50"),
    (0.78, "VINAMILK Sữa tiệt trùng k.đ.. 84.00"),
    (0.94, "2 x 42,000"),
    (0.94, "TONG TIEN HANG -7 400 162,700"),
    (0.90, "Tiền cần thanh toán 162, .700"),
    (0.47, "Ầ BẠN Ly © ry xuanoado on ny winmart\\ rt. vn trong, go 10 p9."),
)
# The original single-pass output that produced the user's bug report (no total, EUR, wrong merchant).
WINMART_OLD = _lines(
    (0.93, "PHiÉU TÍNH TIEN"),
    (0.64, "03/12/2026 11:16JMSCH:3362|PTT:335201261200465"),
    (0.87, "Mã CQT: M1-26-MX4H6-12046500465"),
    (0.91, "Mat hang KM T.Tién"),
    (0.85, "GOLDEN FARM MI sql iron ... 42.200"),
    (0.90, "OTOKI OTOKI Mi Ý 500g -7.400 36.600"),
    (0.91, "VINAMILK Sữa tiệt trùng Kđ.. 84,000"),
    (0.90, "2 x 42,000"),
    (0.15, "TONG TIENHANG ~—--7,400,—~C*«~*«“« «ZO"),
    (0.88, "Tiền can thanh toán"),
    (0.78, "SBT Khách: ***939 Điểm tich iGy:"),
    (0.60, "Truy cap Z£V19AXY\\C2C€AXCẢCO2FY winmartyna trong 60 phut"),
)


def test_winmart_receipt_is_read_completely_from_multiple_passes():
    parsed = parse_variants([("base", WINMART_BASE), ("flat", WINMART_FLAT), ("old", WINMART_OLD)], today=TODAY)
    assert parsed.total.value == 162_700 and not parsed.total.needs_review
    assert parsed.summary["subtotal"].value == 162_700
    assert parsed.summary["discount"].value == 7_400
    assert parsed.currency.value == "VND"  # not EUR from "C€A" OCR noise
    assert parsed.merchant.value == "WinMart"  # from the footer domain, not the table header
    assert parsed.category.value == "shopping"
    assert parsed.date.value == "2026-12-03"
    items = {item.name.split()[0]: item for item in parsed.items}
    # Item amounts are best effort (these passes read 36,500 as 36,600); structure is checked.
    assert items["OTOKI"].discount == 7_400 and "-7" not in items["OTOKI"].name
    assert items["VINAMILK"].quantity == 2 and items["VINAMILK"].unit_price == 42_000
    assert {c.name: c.status for c in parsed.checks}["summary"] == "ok"


def test_old_single_pass_no_longer_guesses_currency_or_merchant():
    parsed = parse_receipt(WINMART_OLD, today=TODAY)
    assert parsed.currency.value != "EUR"
    assert parsed.merchant.value in (None, "WinMart")
    assert parsed.total.value is None or parsed.total.needs_review  # nothing printed next to the label


# ── summary lines: total vs subtotal, cash, change, tax, discount ───────────────────


@pytest.mark.parametrize(
    "text, kind",
    [
        ("TỔNG TIỀN HÀNG -7,400 162,700", "subtotal"),
        ("Tiền cần thanh toán 162,700", "total"),
        ("Tổngthanh toan: 1.250.000 VNĐ", "total"),
        ("Tổng thanh toán (đã gồm VAT): 216.000 đ", "total"),
        ("Tạm tính 109.000", "subtotal"),
        ("Giảm giá -10.900", "discount"),
        ("Thuế VAT 8%: 16.000", "tax"),
        ("TOTAL INCLUDES VAT OF : 1.77", "tax"),
        ("Tiền khách đưa: 200.000", "paid"),
        ("CASH $25.00", "paid"),
        ("VISA ****1234 9.34", "paid"),
        ("Tiền thừa: 12.500", "change"),
        ("CHANGE $3.68", "change"),
        ("Phí dịch vụ 5%: 15.000", "service"),
        ("AMOUNT DUE USD 9.34", "total"),
        ("Gia ve: 17000 VND / luot", "total"),
    ],
)
def test_summary_line_classification(text, kind):
    assert classify_summary(text)[0] == kind


def test_number_repairs():
    assert repair_summary_numbers("Tiền can thanh toán 1 62,700") == "Tiền can thanh toán 162,700"
    assert repair_summary_numbers("TONG TIEN HANG -7 400 162,700") == "TONG TIEN HANG -7400 162,700"
    assert repair_numbers("Tiền cần thanh toán 162, .700") == "Tiền cần thanh toán 162,700"
    assert repair_numbers("2O0.000") == "200.000"
    # Not applied to item lines with a quantity: "2 25.000" stays two numbers.
    assert repair_numbers("Panadol Extra 2 25.000 50.000") == "Panadol Extra 2 25.000 50.000"


def test_final_total_is_not_cash_or_change():
    parsed = parse_receipt(
        _plain(
            "CIRCLE K", "Ngày 01/12/2026", "Bánh mì 25.000", "Nước suối 10.000",
            "Tổng cộng: 35.000", "Tiền khách đưa: 50.000", "Tiền thừa: 15.000",
        ),
        today=TODAY,
    )
    assert parsed.total.value == 35_000 and not parsed.total.needs_review
    assert parsed.summary["paid"].value == 50_000 and parsed.summary["change"].value == 15_000
    assert any(c.name == "payment" and c.status == "ok" for c in parsed.checks)


def test_missing_total_is_derived_from_paid_minus_change_and_flagged():
    parsed = parse_receipt(_plain("QUAN COM", "Com tam 45.000", "Tien khach dua 100.000", "Tien thua 55.000"), today=TODAY)
    assert parsed.total.value == 45_000
    assert parsed.total.needs_review
    assert any("tiền khách đưa trừ tiền thừa" in w for w in parsed.warnings)


def test_misread_total_is_replaced_by_printed_value_that_adds_up():
    # Real dot-matrix photo (faint print): TOTAL 19.50 read as 17.20; Cash 20.00 − Change 0.50.
    parsed = parse_receipt(
        _lines(
            (0.85, "CHIN H. MEEN & SON'S LTD."), (0.90, "TAX INVOICE NO. 4104784 30 MAR 13"),
            (0.92, "Choking band, Abot CD"), (0.93, "1 19.50 19.50"), (0.59, "TOTAL 17.20"),
            (0.91, "Cash 20.00"), (0.87, "CHANGE 0.50"), (0.87, "TOTAL INCLUDES VAT OF 1.77"),
        ),
        today=TODAY,
    )
    assert parsed.total.value == pytest.approx(19.5)
    assert parsed.total.needs_review  # chosen by cross-check → the user confirms it
    assert any("khớp tiền khách đưa − tiền thừa" in w for w in parsed.warnings)
    assert parsed.tax_included


def test_total_replaced_by_item_sum_when_no_payment_lines():
    # Real Swiss bill: "Total CHF 54.50" read as 84.50; the four items add up to 54.50.
    parsed = parse_receipt(
        _lines(
            (0.92, "Grosse Scheidegg"), (0.47, "Rech. Nr. 4572 30.07. 2007/ 13:29: 17"),
            (0.91, "2xLatte Macchiato a 4.50 CHF 9.00"), (0.80, "1xGloki a 5.00 CHF 5.00"),
            (0.90, "1xSchweinschnitzel a 22.00 CHF 22.00"), (0.77, "1xChasspatz a 18.50 CHF 18.50"),
            (0.74, "Total : CHF 84 50"), (0.87, "Incl. 7.6% MwSt 54.50 CHF: 3.85"),
        ),
        today=TODAY,
    )
    assert parsed.total.value == pytest.approx(54.5) and parsed.total.needs_review
    assert parsed.currency.value == "CHF"
    assert parsed.date.value == "2007-07-30"


def test_amount_on_the_row_next_to_a_tilted_total_label():
    # Real curved VN restaurant bill: the amount row sits just above "Final total".
    parsed = parse_receipt(
        _lines(
            (0.88, "Cashier - MAI"), (0.83, "Vn Coffee"), (0.76, "2 x 45,000 = 90,000"),
            (0.90, "Grilled Beef Salad"), (0.85, "1 x 255,000 = 255,000"),
            (0.52, "n 1,030,000"), (0.74, "Final total : - 4515"), (0.63, "Final total in USD: 45.18"),
        ),
        today=TODAY,
    )
    assert parsed.total.value == 1_030_000 and parsed.total.needs_review
    assert parsed.currency.value == "VND"  # the USD conversion line does not decide the currency
    assert parsed.merchant.value is None  # "Vn Coffee" is an item, not the store


def test_damaged_conversion_line_is_still_a_conversion():
    parsed = parse_receipt(
        _plain("Cashier MAI", "Coffee 2 x 45,000 = 90,000", "Final total : 90,000", "Final total ia USD ; 3.60"),
        today=TODAY,
    )
    assert parsed.total.value == 90_000 and parsed.currency.value == "VND"


def test_time_is_not_a_date():
    parsed = parse_receipt(_plain("Printed 1 times at 03.22.04 PM", "Tong cong 50.000"), today=TODAY)
    assert parsed.date.value is None


def test_summary_mismatch_flags_total_and_summary():
    parsed = parse_receipt(
        _plain("SHOP ABC", "Tạm tính 100.000", "Giảm giá -10.000", "Tổng thanh toán: 95.000"),
        today=TODAY,
    )
    assert parsed.total.needs_review and parsed.summary["subtotal"].needs_review
    assert any(c.name == "summary" and c.status == "mismatch" for c in parsed.checks)


def test_disagreeing_passes_are_flagged_and_agreeing_passes_confirm():
    a = _plain("SHOP", "Tổng cộng: 35.000", conf=0.9)
    b = _plain("SHOP", "Tổng cộng: 36.000", conf=0.9)
    disagree = parse_variants([("a", a), ("b", b)], today=TODAY)
    assert disagree.total.needs_review
    assert any("khác nhau" in w for w in disagree.warnings)
    agree = parse_variants([("a", a), ("c", list(a))], today=TODAY)
    single = parse_receipt(a, today=TODAY)
    assert agree.total.confidence > single.total.confidence


def test_merchant_spelled_differently_by_passes_needs_review():
    a = _plain("BERGHOTEL", "Total CHF 54.50")
    b = _plain("BERQHOTEL", "Total CHF 54.50")
    assert parse_variants([("a", a), ("b", b)], today=TODAY).merchant.needs_review


def test_noise_lines_do_not_set_currency_or_brand():
    parsed = parse_receipt(
        _lines((0.9, "CỬA HÀNG ABC"), (0.9, "Tổng tiền hàng 50.000"), (0.9, "Tiền cần thanh toán 50.000"),
               (0.35, "aeon Z£V C€A")),
        today=TODAY,
    )
    assert parsed.currency.value == "VND" and parsed.merchant.value == "CỬA HÀNG ABC"


# ── preprocessing (Pillow only) ─────────────────────────────────────────────────────


needs_font = pytest.mark.skipif(not fonts_available(), reason="needs a TrueType font")


@needs_font
def test_paper_is_found_on_a_table_photo():
    sample = next(s for s in SAMPLES if s.key == "vn_cafe")
    photo = Image.open(io.BytesIO(on_table(sample_bytes(sample), angle=0))).convert("L")
    region = ocr.find_paper(photo)
    assert region is not None
    left, top, right, bottom = region.box
    w, h = photo.size
    assert left > 0.1 * w and right < 0.9 * w and top > 0.05 * h and bottom < 0.95 * h


@needs_font
def test_keystoned_photo_gets_perspective_corrected():
    sample = next(s for s in SAMPLES if s.key == "vn_cafe")
    photo = Image.open(io.BytesIO(keystone(sample_bytes(sample)))).convert("L")
    prepared = ocr.prepare_page(photo)
    assert any("phối cảnh" in step or "Cắt" in step for step in prepared.steps)


def test_scan_or_screenshot_is_not_cropped():
    page = Image.new("L", (900, 1200), 255)
    ImageDraw.Draw(page).text((50, 50), "TOTAL 10.00", fill=0)
    assert ocr.find_paper(page) is None


def test_separator_rules_are_detected():
    img = Image.new("L", (1000, 1200), 255)
    draw = ImageDraw.Draw(img)
    for x in range(20, 980, 14):
        draw.rectangle((x, 400, x + 9, 403), fill=0)  # "=====" top bar
        draw.rectangle((x, 408, x + 9, 411), fill=0)  # bottom bar
    draw.rectangle((40, 800, 200, 830), fill=0)  # a word-sized blob is not a rule
    bands = ocr.find_rule_rows(img)
    assert bands and all(top >= 395 and bottom <= 416 for top, bottom in bands)


def test_words_side_by_side_form_one_row_stacked_words_do_not():
    data = {
        "text": ["TOTAL", "162,700", "Final", "USD"],
        "conf": [90, 90, 90, 90],
        "block_num": [1, 2, 3, 3],
        "par_num": [1, 1, 1, 1],
        "line_num": [1, 1, 1, 2],
        "left": [10, 600, 10, 12],
        "top": [100, 104, 200, 222],
        "width": [120, 150, 100, 80],
        "height": [30, 30, 30, 30],
    }
    lines, _ = ocr._group_lines(data)
    assert [line.text for line in lines] == ["TOTAL 162,700", "Final", "USD"]


# ── real OCR on generated photo-like receipts ───────────────────────────────────────

ocr_ready = pytest.mark.skipif(
    not (ocr._resolve_tesseract_cmd() and fonts_available()), reason="Tesseract or font not installed"
)


def _scan(client, headers, data: bytes, mime: str = "image/jpeg"):
    return client.post("/api/scanner/receipt", headers=headers, files={"file": ("r.jpg", data, mime)})


@ocr_ready
def test_long_receipt_photo(client, auth):
    lines, total = long_receipt_lines()
    photo = on_table(render_receipt(lines, mono=True, width=1100, font_size=28), angle=2.0)
    res = _scan(client, auth["headers"], photo)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["total"]["value"] == total
    assert body["summary"]["discount"]["value"] == 50_000
    assert body["summary"]["paid"]["value"] - body["summary"]["change"]["value"] == total
    assert len(body["items"]) >= 25
    assert any(c["name"] == "payment" and c["status"] == "ok" for c in body["checks"])


@ocr_ready
def test_keystoned_table_photo(client, auth):
    sample = next(s for s in SAMPLES if s.key == "en_restaurant_usd")
    body = _scan(client, auth["headers"], on_table(sample_bytes(sample), angle=3.0, perspective=True)).json()
    assert body["total"]["value"] == pytest.approx(21.32) or body["total"]["needsReview"]
    assert body["summary"]["paid"]["value"] == pytest.approx(25.0)
    assert any(step for step in body["preprocessing"])


@ocr_ready
def test_low_light_photo_never_silently_wrong(client, auth):
    for sample in SAMPLES[:3]:
        res = _scan(client, auth["headers"], low_light(sample_bytes(sample)))
        if res.status_code != 200:
            assert res.json()["code"] in ("image_unreadable", "ocr_no_text")
            continue
        body = res.json()
        for key, truth in (("total", sample.total), ("date", sample.date)):
            assert body[key]["value"] in (truth, None) or body[key]["needsReview"], (sample.key, key, body[key])


@ocr_ready
def test_upside_down_photo_is_turned(client, auth):
    sample = next(s for s in SAMPLES if s.key == "vn_pharmacy")
    upside_down = Image.open(io.BytesIO(sample_bytes(sample))).rotate(180, expand=True)
    out = io.BytesIO()
    upside_down.save(out, "PNG")
    body = _scan(client, auth["headers"], out.getvalue(), mime="image/png").json()
    assert body["total"]["value"] == 1_250_000
    assert any("Xoay hướng" in step for step in body["preprocessing"])


@ocr_ready
def test_ruled_separators_do_not_swallow_the_total(client, auth):
    rows = [
        "CHIN H. MEEN & SON'S LTD.", "Lae Retail Branch", "30 MAR 13 10:53:17",
        "================================", "Choking band, Abot CD", "   1        19.50      19.50",
        "================================", "TOTAL                      19.50", "     Cash          20.00",
        "CHANGE                      0.50",
    ]
    body = _scan(client, auth["headers"], render_receipt(rows, mono=True), mime="image/png").json()
    assert body["total"]["value"] == pytest.approx(19.5)
    assert body["summary"]["change"]["value"] == pytest.approx(0.5)


@ocr_ready
def test_raw_ocr_and_structured_data_are_kept_for_debugging(client, auth):
    sample = next(s for s in SAMPLES if s.key == "vn_supermarket")
    body = _scan(client, auth["headers"], sample_bytes(sample, rotate=2.5, noise=True, paper=235, fmt="JPEG")).json()
    debug = client.get(f"/api/scanner/receipts/{body['scanId']}", headers=auth["headers"])
    assert debug.status_code == 200
    extraction = debug.json()["extraction"]
    assert extraction["rawText"] and extraction["variants"] and extraction["variants"][0]["lines"]
    assert extraction["fields"]["total"]["value"] == body["total"]["value"]
    assert "summary" in extraction and "checks" in extraction
    other = register_user(client, email="other@example.com")
    assert client.get(f"/api/scanner/receipts/{body['scanId']}", headers=other["headers"]).status_code == 404
