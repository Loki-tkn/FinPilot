"""Smart Receipt Scanner: parser rules, local OCR on generated receipts, errors, save flow."""
from __future__ import annotations

import datetime as dt
import difflib
import io

import pytest
from sqlalchemy import select

from app.models import ProductScan, User
from app.services.ai.fallback import build_reply_with_evidence
from app.services.ai.tools import execute_tool_with_evidence
from app.services.receipt import ocr
from app.services.receipt.parser import Line, fold, parse_number, parse_receipt
from tests.conftest import register_user
from tests.receipt_images import (
    NON_RECEIPT_TEXT,
    SAMPLES,
    blank_image,
    fonts_available,
    photo_without_text,
    render_receipt,
    sample_bytes,
    tiny_image,
)

TODAY = dt.date(2025, 6, 1)


def _lines(*texts: str, conf: float = 0.93) -> list[Line]:
    return [Line(t, conf) for t in texts]


# ── parser rules (no OCR engine needed) ─────────────────────────────────────────


@pytest.mark.parametrize(
    "raw, expected, decimals",
    [
        ("1.250.000", 1_250_000, False),
        ("187.500", 187_500, False),
        ("1,234.56", 1234.56, True),
        ("1.234,56", 1234.56, True),
        ("12.50", 12.5, True),
        ("98,100", 98_100, False),
        ("9.34", 9.34, True),
    ],
)
def test_parse_number_formats(raw, expected, decimals):
    value, has_decimals = parse_number(raw)
    assert float(value) == pytest.approx(expected)
    assert has_decimals is decimals


def test_vietnamese_receipt_without_diacritics_from_ocr():
    parsed = parse_receipt(
        _lines(
            "SIEU THI CO.OPMART",
            "MST: 0301175691",
            "HOA DON BAN LE",
            "Ngay: 15/03/2025 18:42",
            "Sua tuoi Vinamilk 2 x 32.000 64.000",
            "Banh mi 1 x 28.500 28.500",
            "Tong cong: 92.500",
            "Tien khach dua: 100.000",
            "Tien thua: 7.500",
        ),
        today=TODAY,
    )
    assert parsed.merchant.value == "SIEU THI CO.OPMART"
    assert parsed.date.value == "2025-03-15"
    assert parsed.total.value == 92_500  # not the cash given, not the change
    assert parsed.currency.value == "VND"
    assert parsed.category.value == "shopping"
    assert [i.amount for i in parsed.items] == [64_000, 28_500]
    assert parsed.items[0].quantity == 2 and parsed.items[0].unit_price == 32_000


def test_grand_total_beats_subtotal_and_vat_line():
    parsed = parse_receipt(
        _lines(
            "NHA HANG PHO 24",
            "Ngay 10/05/2025",
            "Tong tien hang: 200.000",
            "Thue VAT 8%: 16.000",
            "Tong thanh toan (da gom VAT): 216.000 d",
        ),
        today=TODAY,
    )
    assert parsed.total.value == 216_000
    assert parsed.total.confidence >= 0.8
    assert parsed.currency.value == "VND"
    assert parsed.category.value == "food"


def test_english_usd_receipt():
    parsed = parse_receipt(
        _lines(
            "THE GOLDEN SPOON",
            "Date: 03/14/2025 7:32 PM",
            "Burger 12.50",
            "Subtotal $19.74",
            "Tax $1.58",
            "TOTAL $21.32",
            "CASH $25.00",
            "CHANGE $3.68",
        ),
        today=TODAY,
    )
    assert parsed.total.value == pytest.approx(21.32)
    assert parsed.currency.value == "USD"
    assert parsed.date.value == "2025-03-14"


def test_missing_values_are_null_not_guessed():
    parsed = parse_receipt(_lines("CUA HANG ABC", "Cam on quy khach"), today=TODAY)
    assert parsed.total.value is None and parsed.total.needs_review
    assert parsed.date.value is None and parsed.date.needs_review
    assert parsed.currency.value is None
    assert set(parsed.review_fields) >= {"total", "date", "currency"}
    assert any("tổng tiền" in w for w in parsed.warnings)


def test_ambiguous_us_date_is_flagged_for_review():
    parsed = parse_receipt(_lines("FRESH MART", "04/05/2025", "TOTAL $9.34"), today=TODAY)
    assert parsed.date.value == "2025-04-05"  # mm/dd for a USD receipt
    assert parsed.date.needs_review


def test_future_and_invalid_dates_are_rejected():
    parsed = parse_receipt(_lines("SHOP", "Ngay 31/02/2025", "Ngay 01/01/2099", "Tong cong 50.000"), today=TODAY)
    assert parsed.date.value is None


def test_malformed_amount_is_kept_but_flagged():
    parsed = parse_receipt(_lines("PETROLIMEX", "Thanh tien: 4150.000 VND"), today=TODAY)
    assert parsed.total.needs_review


def test_unknown_currency_without_markers():
    parsed = parse_receipt(_lines("SHOP", "TOTAL 12.50"), today=TODAY)
    assert parsed.currency.value is None
    assert parsed.total.value == pytest.approx(12.5)


def test_fold_strips_vietnamese_marks():
    assert fold("Tổng Thanh Toán Đã Gồm") == "tong thanh toan da gom"


# ── OCR integration (real Tesseract on generated receipt images) ────────────────

ocr_ready = pytest.mark.skipif(
    not (ocr._resolve_tesseract_cmd() and fonts_available()),
    reason="Tesseract binary or a Vietnamese-capable font is not installed",
)


def _similar(a: str | None, b: str | None) -> float:
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, fold(a), fold(b)).ratio()


def _scan(client, headers, data: bytes, name: str = "receipt.png", mime: str = "image/png"):
    return client.post("/api/scanner/receipt", headers=headers, files={"file": (name, data, mime)})


@ocr_ready
@pytest.mark.parametrize("sample", SAMPLES, ids=[s.key for s in SAMPLES])
@pytest.mark.parametrize(
    "variant",
    [
        {},
        {"rotate": 2.5, "noise": True, "paper": 235, "fmt": "JPEG"},
        {"width": 700, "font_size": 20},
    ],
    ids=["clean", "photo", "small"],
)
def test_ocr_extracts_receipt_fields(client, auth, sample, variant):
    mime = "image/jpeg" if variant.get("fmt") == "JPEG" else "image/png"
    res = _scan(client, auth["headers"], sample_bytes(sample, **variant), mime=mime)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["engine"] == "tesseract" and "vie" in body["languages"]

    # Each field is either correct or explicitly flagged for review. Never silently wrong.
    for key, truth in (
        ("date", sample.date),
        ("total", sample.total),
        ("currency", sample.currency),
        ("category", sample.category),
    ):
        field = body[key]
        if field["value"] != truth:
            assert field["needsReview"], f"{key}: {field} vs {truth}"
    merchant = body["merchant"]
    assert _similar(merchant["value"], sample.merchant) >= 0.85 or merchant["needsReview"]

    if not variant:  # clean receipts must be read exactly
        assert body["date"]["value"] == sample.date
        assert body["total"]["value"] == sample.total
        assert body["currency"]["value"] == sample.currency
    if sample.currency == "VND" and body["total"]["value"] == sample.total:
        assert body["amountVnd"] == sample.total
    if sample.currency != "VND":
        assert body["amountVnd"] is None
        assert any("quy đổi" in w for w in body["warnings"])


@ocr_ready
def test_different_receipts_give_different_results(client, auth):
    seen = set()
    for sample in SAMPLES:
        body = _scan(client, auth["headers"], sample_bytes(sample)).json()
        seen.add((body["merchant"]["value"], body["total"]["value"], body["date"]["value"]))
    assert len(seen) == len(SAMPLES)


@ocr_ready
@pytest.mark.parametrize(
    "data, expected_code",
    [
        (lambda: sample_bytes(SAMPLES[0], blur=4), "image_unreadable"),
        (lambda: blank_image(), "ocr_no_text"),
        (lambda: photo_without_text(), {"ocr_no_text", "image_unreadable", "receipt_not_detected"}),
        (lambda: render_receipt(NON_RECEIPT_TEXT), "receipt_not_detected"),
        (lambda: tiny_image(), "image_too_small"),
        (lambda: b"\x89PNG\r\n\x1a\n" + b"\x00" * 64, "validation_error"),
    ],
    ids=["blurry", "blank", "photo_no_text", "not_a_receipt", "tiny", "corrupt_png"],
)
def test_unusable_images_fail_with_clear_errors(client, auth, data, expected_code):
    res = _scan(client, auth["headers"], data())
    assert res.status_code == 422, res.text
    code = res.json()["code"]
    assert code in expected_code if isinstance(expected_code, set) else code == expected_code
    assert res.json()["detail"]


@pytest.mark.parametrize(
    "payload, name, mime",
    [
        (b"%PDF-1.7\n1 0 obj<<>>endobj", "hoa-don.pdf", "application/pdf"),
        (b"Tong cong 50.000", "receipt.txt", "text/plain"),
        (b"\x00\x00\x00\x18ftypheic", "photo.heic", "image/heic"),
    ],
    ids=["pdf", "text", "heic"],
)
def test_unsupported_formats_are_rejected(client, auth, payload, name, mime):
    res = _scan(client, auth["headers"], payload, name=name, mime=mime)
    assert res.status_code == 415
    assert res.json()["code"] == "unsupported_media_type"


def test_empty_and_oversized_uploads(client, auth):
    assert _scan(client, auth["headers"], b"").status_code == 422
    big = b"\x89PNG\r\n\x1a\n" + b"\x00" * (8 * 1024 * 1024 + 10)
    assert _scan(client, auth["headers"], big).status_code == 413


def test_scan_requires_auth(client):
    assert client.post("/api/scanner/receipt", files={"file": ("r.png", blank_image(), "image/png")}).status_code == 401


def test_missing_tesseract_returns_503(client, auth, monkeypatch):
    monkeypatch.setattr(ocr, "_resolve_tesseract_cmd", lambda: None)
    res = _scan(client, auth["headers"], blank_image())
    assert res.status_code == 503
    assert res.json()["code"] == "ocr_unavailable"
    assert "Tesseract" in res.json()["detail"]


@ocr_ready
def test_ocr_timeout_returns_504(client, auth, monkeypatch):
    import pytesseract

    def slow(*_a, **_kw):
        raise RuntimeError("Tesseract process timeout")

    monkeypatch.setattr(pytesseract, "image_to_data", slow)
    res = _scan(client, auth["headers"], sample_bytes(SAMPLES[1]))
    assert res.status_code == 504
    assert res.json()["code"] == "ocr_timeout"


@ocr_ready
def test_ocr_status_endpoint(client, auth):
    body = client.get("/api/scanner/ocr-status", headers=auth["headers"]).json()
    assert body["available"] is True
    assert "vie" in body["languages"] and "eng" in body["languages"]


# ── review → save → visible across the app, user-scoped ─────────────────────────


@ocr_ready
def test_scan_edit_and_save_updates_dashboard_transactions_and_coach(client, db_session):
    alice = register_user(client, email="alice@example.com", name="Alice", monthly_income=20_000_000)
    bob = register_user(client, email="bob@example.com", name="Bob", monthly_income=20_000_000)
    pharmacy = next(s for s in SAMPLES if s.key == "vn_pharmacy")

    scan = _scan(client, alice["headers"], sample_bytes(pharmacy)).json()
    assert scan["amountVnd"] == 1_250_000

    before = client.get("/api/finance/snapshot", headers=alice["headers"]).json()
    before_overview = client.get("/api/finance/overview", headers=alice["headers"]).json()

    # The user edits the reviewed fields: merchant typo fix, today's date, category change,
    # amount correction. Only what the user confirms is saved.
    today = dt.date.today().isoformat()
    edited = {
        "title": "Hóa đơn Nhà thuốc Long Châu",
        "merchant": "Nhà thuốc Long Châu",
        "amount": 1_200_000,
        "type": "expense",
        "category": "health",
        "date": today,
        "note": "Quét từ hóa đơn",
    }
    saved = client.post("/api/transactions", headers=alice["headers"], json=edited)
    assert saved.status_code == 201, saved.text
    snapshot = saved.json()
    assert snapshot["balance"] == before["balance"] - 1_200_000
    txn = next(t for t in snapshot["transactions"] if t["merchant"] == "Nhà thuốc Long Châu")
    assert txn["amount"] == 1_200_000 and txn["category"] == "health" and txn["date"] == today

    # Dashboard overview
    overview = client.get("/api/finance/overview", headers=alice["headers"]).json()
    assert overview["monthlyExpense"] == before_overview["monthlyExpense"] + 1_200_000
    assert any(c["category"] == "health" for c in overview["spendingByCategory"])

    # Transactions page (server-side search)
    page = client.get("/api/transactions", headers=alice["headers"], params={"search": "Long Châu"}).json()
    assert page["total"] == 1 and page["items"][0]["amount"] == 1_200_000

    # AI Coach context (same backend tools the coach uses)
    user = db_session.scalar(select(User).where(User.email == "alice@example.com"))
    result, _ev, _ = execute_tool_with_evidence("get_spending_summary", {}, db_session, user)
    assert result["totalExpense"] >= 1_200_000
    assert any(c["label"] == "Sức khỏe" and c["amount"] >= 1_200_000 for c in result["topCategories"])
    reply, *_ = build_reply_with_evidence(db_session, user, "Tháng này tôi chi tiêu thế nào?")
    assert "1.200.000" in reply

    # User scoping: Bob sees none of it, and the scan record belongs to Alice only
    bob_page = client.get("/api/transactions", headers=bob["headers"], params={"search": "Long Châu"}).json()
    assert bob_page["total"] == 0
    bob_snapshot = client.get("/api/finance/snapshot", headers=bob["headers"]).json()
    assert all(t.get("merchant") != "Nhà thuốc Long Châu" for t in bob_snapshot["transactions"])
    record = db_session.get(ProductScan, scan["scanId"])
    assert record.user_id == user.id and record.source == "receipt" and record.provider == "tesseract"


def test_invalid_reviewed_values_are_rejected_by_transactions_api(client, auth):
    bad = {"title": "Hóa đơn", "amount": 0, "type": "expense", "category": "food", "date": "2025-01-01"}
    assert client.post("/api/transactions", headers=auth["headers"], json=bad).status_code == 422
    bad_cat = {**bad, "amount": 50_000, "category": "groceries"}
    assert client.post("/api/transactions", headers=auth["headers"], json=bad_cat).status_code == 422


# ── regressions from real photographed receipts (OCR output captured from Tesseract) ──


def _ocr(*rows: tuple[float, str]) -> list[Line]:
    return [Line(text, conf) for conf, text in rows]


# Real Vietnamese restaurant bill photographed on a table (Wikimedia Commons sample).
# The bold total line was split from its label by the OCR; a USD conversion line follows.
REAL_VN_RESTAURANT = _ocr(
    (0.22, "Nmmuemnnheeebmeso nhe, iu bó kỹ, Pax °3"),
    (0.87, "Cashier - MAI"),
    (0.83, "Printed 1 times at 03.2204 PM"),
    (0.88, "Customer name :"),
    (0.70, "Beverage"),
    (0.76, "Vn Coffee _."),
    (0.64, "2x 45000. = 90,000"),
    (0.68, "alba Water Sparkling ‘"),
    (0.75, "xX 80000 =. 120,000 |"),
    (0.90, "Thai Curry Prawns"),
    (0.77, "' x 250,000 = 250,000"),
    (0.95, "Goat cheese and Chorizo panini"),
    (0.88, "1 x 170,000 = 170,000"),
    (0.44, "- ; 1,030,000"),
    (0.69, "Final tot ep 4515"),
    (0.69, "Ving! total in USD:"),
)


def test_real_vn_restaurant_photo_is_honest_partial_result():
    parsed = parse_receipt(REAL_VN_RESTAURANT, today=TODAY)
    assert parsed.merchant.value is None  # garbage header line is not shown as a merchant
    assert parsed.total.value is None  # total label unreadable: not guessed
    assert parsed.currency.value == "VND" and parsed.currency.needs_review  # not "USD" from the conversion line
    assert parsed.amount_candidates[0].value == 1_030_000  # the real total is offered first
    names = [i.name for i in parsed.items]
    assert "Vn Coffee" in names and "Goat cheese and Chorizo panini" in names
    assert any("chọn một số tiền" in w for w in parsed.warnings)


def test_conversion_total_line_never_wins():
    parsed = parse_receipt(
        _lines("CAFE SAIGON", "Final total : 1,030,000", "Final total in USD : 46.18"), today=TODAY
    )
    assert parsed.total.value == 1_030_000
    assert parsed.currency.value != "USD"


# Real dot-matrix receipt (faint purple print) after the photo preprocessing pipeline.
REAL_PG_STORE = _ocr(
    (0.85, "CHIN H, MEEN & SON’S LTR."),
    (0.71, "- Lae Retail Branch"),
    (0.73, "‘VAT REG. NO. Bli"),
    (0.90, "TAX INVOICE NO. 4104784 30 MAR 13"),
    (0.91, "Cashier: Lote Kirino 19:53:17"),
    (0.79, "Choking band, Abot C2"),
    (0.85, "i 19.50 19.58"),
    (0.78, "TOTAL 17,20"),
    (0.85, "Cash 20.80"),
    (0.72, "TOTAL INCLUDES VAT OF g 1.77"),
    (0.93, "3/6/12 months warranty on part"),
)


def test_real_dot_matrix_receipt():
    parsed = parse_receipt(REAL_PG_STORE, today=TODAY)
    assert parsed.date.value == "2013-03-30"  # "30 MAR 13", not the "3/6/12 months" warranty
    assert parsed.merchant.value.startswith("CHIN H")
    # OCR misread the total (19.50 → 17,20); the item cross-check flags it instead of trusting it.
    assert parsed.total.needs_review and parsed.total.confidence <= 0.5
    assert any("nhỏ hơn giá một món" in w for w in parsed.warnings)
    assert 19.5 in [c.value for c in parsed.amount_candidates]
    assert parsed.items and parsed.items[0].name.startswith("Choking band")
    assert 4104784 not in [c.value for c in parsed.amount_candidates]  # invoice number is not money


# Real Swiss restaurant bill: CHF, a merged total line and a EUR conversion line.
REAL_SWISS = _ocr(
    (0.92, "Grosse Scheidegg"),
    (0.96, "3818 Grindelwald"),
    (0.47, "Rech. Nr. 4572 30.07. 2007/ 13:29: 17"),
    (0.91, "2xLatte Macchiato a 4.50 CHF 9.00"),
    (0.90, "IxSchweinschnitzel a 22.00 CHF 22.00"),
    (0.87, "Incl. 7.6% MwSt 54.50 CHF: 3.85"),
    (0.90, "Entspricht in Euro 36.33 EUR"),
    (0.93, "Tel.: 033 853 67 16"),
)


def test_real_swiss_bill_currency_and_noise():
    parsed = parse_receipt(REAL_SWISS, today=TODAY)
    assert parsed.currency.value == "CHF"  # not EUR from the conversion line
    assert parsed.date.value == "2007-07-30"
    values = [c.value for c in parsed.amount_candidates]
    assert 54.5 in values
    assert 30.07 not in values and 7.6 not in values and 36.33 not in values  # date, percent, conversion
    assert all(i.amount != 3818 for i in parsed.items)  # postcode is not an item


def test_dropped_decimal_point_is_recovered_with_low_confidence():
    parsed = parse_receipt(_lines("BERGHOTEL", "Total : CHF 54 50"), today=TODAY)
    assert parsed.total.value == pytest.approx(54.5)
    assert parsed.total.needs_review


# Real mobile-money screenshot.
REAL_OPAY = _ocr(
    (0.93, "OPay Transaction Receipt"),
    (0.24, "70,000.00"),
    (0.95, "SUCCESS"),
    (0.86, "Sept 06,2024, 21:25"),
    (0.94, "Recipient Details MARY ABOSEDE BABATUNDE"),
    (0.96, "806 064 4366"),
    (0.92, "Transaction Reference 240806018180925273"),
)


def test_real_transfer_screenshot():
    parsed = parse_receipt(REAL_OPAY, today=dt.date(2025, 1, 1))
    assert parsed.merchant.value == "OPay"
    assert parsed.date.value == "2024-09-06"
    assert parsed.total.value is None
    assert [c.value for c in parsed.amount_candidates] == [70000.0]  # no phone/reference numbers
    assert parsed.items == []


def test_receipt_like_image_without_fields_returns_partial_result(monkeypatch, client, auth):
    from app.services.receipt import service as receipt_service

    fake = ocr.OcrResult(
        lines=[ocr.OcrLine("Cashier - MAI", 0.9), ocr.OcrLine("Final tot ep", 0.7), ocr.OcrLine("Thank you", 0.9)],
        languages="vie+eng", mean_confidence=0.8, word_count=8, blur_score=900.0, width=900, height=1200,
    )
    monkeypatch.setattr(receipt_service.engine, "run_ocr", lambda _data: fake)
    res = _scan(client, auth["headers"], blank_image())
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["total"]["value"] is None and body["total"]["needsReview"]
    assert any("không đọc được số tiền" in w for w in body["warnings"])


# Real HCMC Metro ticket photographed in hand (user report: 17000 read as 47000).
# OCR output after deskew; Tesseract read the thermal "7" as "/".
REAL_METRO_TICKET = _ocr(
    (0.87, "CTY TNHH MTV DUONG SAT DO THI SO 1"),
    (0.93, "THANH PHO HO CHI MINH"),
    (0.93, "So 29 Le Quy Don, P.Xuan Hoa, TPHCM"),
    (0.78, "PHIEU DI TAU s ng"),
    (0.93, "GA BEN THANH - GA DAI HOC QUOC GIA"),
    (0.80, "y Gia ve: 1/000 VND / luot ="),
    (0.78, "4¢ Phuong thuc thanh toan: khong tien mat"),
    (0.94, "Co hieu luc den 4:0:0 - 23/11/2026"),
    (0.00, "2503897 56674839270"),
    (0.92, "Xuat phieu luc: 22:39:54 - 22/11/2026"),
    (0.87, "a Diem han ve: GA BEN THANH"),
    (0.71, "we) lien he: 1900638885"),
)


def test_real_metro_ticket():
    parsed = parse_receipt(REAL_METRO_TICKET, today=dt.date(2026, 12, 2))
    assert parsed.merchant.value == "CTY TNHH MTV DUONG SAT DO THI SO 1"  # company line, not "address"
    assert parsed.date.value == "2026-11-22"  # issue date, not the "hiệu lực đến" expiry
    assert parsed.total.value == 17_000  # "Giá vé" is the amount paid; "1/000" repaired …
    assert parsed.total.needs_review  # … but never trusted without review
    assert parsed.currency.value == "VND"
    assert parsed.category.value == "transport"


def test_ticket_price_keyword_and_expiry_date():
    parsed = parse_receipt(
        _lines("CONG TY XE BUYT SAI GON", "Gia ve: 7.000 VND", "Han su dung: 30/12/2026", "Ngay ban: 01/12/2026"),
        today=dt.date(2026, 12, 2),
    )
    assert parsed.total.value == 7_000
    assert parsed.date.value == "2026-12-01"
    assert parsed.category.value == "transport"


def test_mixed_separators_do_not_swallow_real_date():
    parsed = parse_receipt(_lines("SHOP", "4:0:0 - 23/11/2026", "Tong cong 50.000"), today=dt.date(2026, 12, 2))
    assert parsed.date.value == "2026-11-23"


def test_ocr_fragment_is_not_a_merchant():
    parsed = parse_receipt(_lines("HI. EU D1", "Tong cong 50.000"), today=TODAY)
    assert parsed.merchant.value is None


@pytest.mark.skipif(not fonts_available(), reason="needs a TrueType font")
def test_deskew_estimates_photo_tilt():
    from PIL import Image

    sample = next(s for s in SAMPLES if s.key == "vn_pharmacy")
    tilted = Image.open(io.BytesIO(sample_bytes(sample, rotate=7.0))).convert("L")
    straight = Image.open(io.BytesIO(sample_bytes(sample))).convert("L")
    assert abs(ocr.estimate_skew(tilted) + 7.0) <= 1.5
    assert ocr.estimate_skew(straight) == 0.0


@ocr_ready
def test_tilted_photo_is_read_after_deskew(client, auth):
    sample = next(s for s in SAMPLES if s.key == "vn_pharmacy")
    body = _scan(client, auth["headers"], sample_bytes(sample, rotate=7.0, noise=True, paper=235, fmt="JPEG"), mime="image/jpeg").json()
    assert body["total"]["value"] == 1_250_000
    assert body["date"]["value"] == "2025-04-07"
