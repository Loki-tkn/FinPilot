from __future__ import annotations

import io

import pytest

from tests.conftest import register_user


def _transaction(**overrides):
    payload = {
        "title": "Cà phê sáng",
        "amount": 65_000,
        "type": "expense",
        "category": "food",
        "date": "2026-11-20",
        "note": "Demo",
        "merchant": "Highlands",
    }
    payload.update(overrides)
    return payload


def test_create_transaction_updates_balance(client, auth):
    before = client.get("/api/finance/snapshot", headers=auth["headers"]).json()["balance"]
    response = client.post("/api/transactions", headers=auth["headers"], json=_transaction())
    assert response.status_code == 201, response.text
    snapshot = response.json()
    assert snapshot["balance"] == before - 65_000
    assert snapshot["transactions"][0]["title"] == "Cà phê sáng"


def test_update_transaction_reverses_old_amount(client, auth):
    created = client.post(
        "/api/transactions",
        headers=auth["headers"],
        json=_transaction(amount=100_000, type="expense"),
    ).json()
    txn_id = created["transactions"][0]["id"]
    balance_after_create = created["balance"]

    updated = client.put(
        f"/api/transactions/{txn_id}",
        headers=auth["headers"],
        json=_transaction(amount=50_000, type="expense", title="Cà phê chiều"),
    )
    assert updated.status_code == 200
    assert updated.json()["balance"] == balance_after_create + 50_000


def test_delete_requires_confirmation(client, auth):
    created = client.post("/api/transactions", headers=auth["headers"], json=_transaction()).json()
    txn_id = created["transactions"][0]["id"]

    missing = client.delete(f"/api/transactions/{txn_id}", headers=auth["headers"])
    assert missing.status_code == 428
    assert missing.json()["code"] == "confirmation_required"

    deleted = client.delete(
        f"/api/transactions/{txn_id}?confirm=true", headers=auth["headers"]
    )
    assert deleted.status_code == 200
    assert len(deleted.json()["transactions"]) == 0


def test_search_filters_and_pagination(client, auth):
    for index in range(5):
        client.post(
            "/api/transactions",
            headers=auth["headers"],
            json=_transaction(
                title=f"Grab chuyến {index}",
                amount=100_000 + index,
                type="income" if index == 0 else "expense",
                category="transport",
                date=f"2026-11-1{index}",
            ),
        )

    page = client.get(
        "/api/transactions?page=1&pageSize=2&sort=amount-desc", headers=auth["headers"]
    ).json()
    assert page["total"] == 5
    assert page["pages"] == 3
    assert len(page["items"]) == 2
    assert page["items"][0]["amount"] == 100_004

    searched = client.get("/api/transactions?search=grab", headers=auth["headers"]).json()
    assert searched["total"] == 5

    income = client.get("/api/transactions?type=income", headers=auth["headers"]).json()
    assert income["total"] == 1

    november = client.get("/api/transactions?month=2026-11", headers=auth["headers"]).json()
    assert november["total"] == 5


def test_invalid_transaction_is_rejected(client, auth):
    response = client.post(
        "/api/transactions",
        headers=auth["headers"],
        json=_transaction(amount=-5),
    )
    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


def test_csv_import(client, auth):
    csv_body = (
        "title,amount,type,category,date,merchant,note\n"
        "Lương tháng 11,30000000,income,salary,2026-11-05,Công ty,\n"
        "Ăn trưa,45000,expense,food,2026-11-06,Quán,\n"
        "Dòng lỗi,-10,expense,food,2026-11-07,\n"
    )
    response = client.post(
        "/api/transactions/import",
        headers=auth["headers"],
        files={"file": ("data.csv", io.BytesIO(csv_body.encode("utf-8")), "text/csv")},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    # Statement-style signed amounts are accepted: "-10" with type expense is a 10 ₫ expense.
    assert body["imported"] == 3
    assert body["skipped"] == 0
    assert body["snapshot"]["balance"] == 30_000_000 - 45_000 - 10


def _xlsx(rows, *, title_row=None):
    import datetime as dt  # noqa: F401
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    if title_row:
        ws.append([title_row])
        ws.append([])
    for row in rows:
        ws.append(row)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _upload(client, auth, data, name="data.xlsx", mime=XLSX_MIME):
    return client.post("/api/transactions/import", headers=auth["headers"], files={"file": (name, io.BytesIO(data), mime)})


def test_xlsx_import_with_real_excel_cells(client, auth):
    import datetime as dt

    data = _xlsx(
        [
            ["Title", "Amount", "Type", "Category", "Date", "Merchant", "Note"],
            ["Lương tháng 11", 30_000_000, "thu", "salary", dt.datetime(2026, 11, 5), "Công ty", None],
            ["Ăn trưa", "45.000", "chi", "food", "06/11/2026", "Quán", "text amount"],
            ["Vé metro", 17000.0, "expense", "transport", dt.date(2026, 11, 22), "Metro", None],
            [None, None, None, None, None, None, None],  # blank row is ignored
            ["Lẻ xu", 12.5, "expense", "food", dt.datetime(2026, 11, 7), None, None],
            ["Công thức", "=B3*2", "expense", "food", dt.datetime(2026, 11, 8), None, None],
        ],
        title_row="Sổ chi tiêu tháng 11",
    )
    res = _upload(client, auth, data)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["imported"] == 3
    assert body["skipped"] == 2  # decimal amount + formula without a calculated value
    assert any("phần lẻ" in e for e in body["errors"])
    assert body["snapshot"]["balance"] == 30_000_000 - 45_000 - 17_000
    by_title = {t["title"]: t for t in body["snapshot"]["transactions"]}
    assert by_title["Lương tháng 11"]["type"] == "income" and by_title["Lương tháng 11"]["date"] == "2026-11-05"
    assert by_title["Ăn trưa"]["amount"] == 45_000 and by_title["Ăn trưa"]["date"] == "2026-11-06"
    assert by_title["Vé metro"]["date"] == "2026-11-22" and by_title["Vé metro"]["category"] == "transport"
    # Error lines refer to real spreadsheet rows (title row + blank row + header = data starts at row 4)
    assert any(e.startswith("Dòng 8") for e in body["errors"])


def test_unknown_headers_are_inferred_from_content(client, auth):
    # No "title"/"amount" names: the text column and the money column are detected by content.
    res = _upload(client, auth, _xlsx([["Món", "Giá"], ["Bánh mì", 25000], ["Cà phê", "45.000"]]))
    assert res.status_code == 200, res.text
    assert res.json()["imported"] == 2


def test_file_without_any_amount_column_is_rejected(client, auth):
    res = _upload(client, auth, _xlsx([["Ghi chú"], ["xin chào"], ["tạm biệt"]]))
    assert res.status_code == 422
    assert "số tiền" in res.json()["detail"]


def test_corrupt_legacy_xls_is_a_clear_error(client, auth):
    xls = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 512
    res = _upload(client, auth, xls, name="old.xls", mime="application/vnd.ms-excel")
    assert res.status_code == 422 and ".xls" in res.json()["detail"]

    import zipfile

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("hello.txt", "not a workbook")
    assert _upload(client, auth, buf.getvalue(), name="fake.xlsx").status_code == 422

    assert _upload(client, auth, b"PK\x03\x04garbage", name="broken.xlsx").status_code == 422


def test_xlsx_row_limit(client, auth):
    from app.services.finance import service as finance_service

    rows = [["title", "amount"]] + [[f"Row {i}", 1000] for i in range(finance_service.MAX_IMPORT_ROWS + 1)]
    res = _upload(client, auth, _xlsx(rows))
    assert res.status_code == 413


def _cp1258(text: str) -> bytes:
    """Encode like Excel on Vietnamese Windows: precomposed letters become base + combining mark."""
    import unicodedata

    out = bytearray()
    for ch in text:
        try:
            out += ch.encode("cp1258")
            continue
        except UnicodeEncodeError:
            pass
        base, *marks = unicodedata.normalize("NFD", ch)
        for i, mark in enumerate(marks):  # compose the base with one mark cp1258 has precomposed
            composed = unicodedata.normalize("NFC", base + mark)
            rest = "".join(m for j, m in enumerate(marks) if j != i)
            try:
                out += (composed + rest).encode("cp1258")
                break
            except UnicodeEncodeError:
                continue
        else:
            out += (base + "".join(marks)).encode("cp1258")
    return bytes(out)


def test_windows_1258_csv_is_decoded(client, auth):
    res = _upload(client, auth, _cp1258("title,amount\nĂn trưa ở quán Phở Hồng,45000\n"), name="data.csv", mime="text/csv")
    assert res.status_code == 200, res.text
    titles = [t["title"] for t in res.json()["snapshot"]["transactions"]]
    assert "Ăn trưa ở quán Phở Hồng" in titles  # NFC, identical to typed text


# ── bank / e-wallet statements and more formats ──────────────────────────────────

# The user's MoMo statement export (multi-line header cells, signed amounts, status, IDs).
MOMO_CSV = (
    "\ufeffSTT,Thời gian ,Mã giao dịch,Loại giao dịch,Tài khoản chuyển,\"Tên định danh\n Tài khoản chuyển\","
    "Tài khoản nhận,\"Tên định danh \nTài khoản nhận\",Số Tiền,Số Dư Sau giao dịch,Trạng Thái GD,,,,\n"
    "1,26/11/2026 20:49:12,158851844178,Thanh toán METRO HCM,0934874417,TRẦN KHÔI NGUYÊN,m4b_19601,METRO HCM,\"-17,000\",\"52,000\",Thành công,,,,\n"
    "2,02/11/2026 14:52:41,154740551979,Nhận từ TRAN KHOI NGUYEN,970436_1050596941,TRAN KHOI NGUYEN,0934874417,TRẦN KHÔI NGUYÊN,\"100,000\",\"132,000\",Thành công,,,,\n"
    "3,02/10/2026 07:26:30,149580107726,GRAB,0934874417,Ví MoMo,m4becomgrab,GRAB,\"-22,000\",\"97,000\",Thành công,,,,\n"
    "4,30/09/2026 16:49:15,149314568830,GRAB,0934874417,Ví MoMo,m4becomgrab,GRAB,\"-20,000\",\"204,000\",Thất bại,,,,\n"
    "5,30/09/2026 10:41:16,149265819865,Thanh toán cho CTY TNHH MTV DUONG SAT DO THI SO 1 TP HO CHI MINH (Techcombank),"
    "0934874417,TRẦN KHÔI NGUYÊN,w2b_970407,CTY TNHH MTV DUONG SAT DO THI SO 1 TP HO CHI MINH (Techcombank),\"-16,000\",\"220,000\",Thành công,,,,\n"
)


def test_momo_statement_csv_imports_with_correct_semantics(client, auth):
    res = _upload(client, auth, MOMO_CSV.encode("utf-8"), name="momo.csv", mime="text/csv")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["imported"] == 4
    assert body["skipped"] == 1 and "Thất bại" in body["errors"][0]  # failed payment is not imported
    assert body["columns"]["amount"] == "Số Tiền" and body["columns"]["date"] == "Thời gian"
    assert body["snapshot"]["balance"] == 100_000 - 17_000 - 22_000 - 16_000
    txns = {t["title"]: t for t in body["snapshot"]["transactions"]}
    metro = txns["Thanh toán METRO HCM"]
    assert metro["type"] == "expense" and metro["amount"] == 17_000 and metro["date"] == "2026-11-26"
    assert metro["merchant"] == "METRO HCM" and metro["category"] == "transport"
    assert "Mã GD: 158851844178" in metro["note"]
    received = txns["Nhận từ TRAN KHOI NGUYEN"]
    assert received["type"] == "income" and received["amount"] == 100_000 and received["merchant"] == "TRAN KHOI NGUYEN"
    assert txns["GRAB"]["category"] == "transport"

    # Importing the same statement again adds nothing (transaction IDs are remembered).
    again = _upload(client, auth, MOMO_CSV.encode("utf-8"), name="momo.csv", mime="text/csv").json()
    assert again["imported"] == 0 and again["duplicates"] == 4
    assert again["snapshot"]["balance"] == body["snapshot"]["balance"]


def test_real_legacy_xls_file(client, auth):
    import datetime as dt

    xlwt = pytest.importorskip("xlwt")
    wb = xlwt.Workbook()
    ws = wb.add_sheet("Sao ke")
    date_style = xlwt.easyxf(num_format_str="DD/MM/YYYY")
    ws.write(0, 0, "SAO KÊ TÀI KHOẢN")  # preamble row above the header
    for col, name in enumerate(["Ngày giao dịch", "Diễn giải", "Ghi nợ", "Ghi có", "Số dư"]):
        ws.write(2, col, name)
    ws.write(3, 0, dt.datetime(2026, 11, 5), date_style)
    ws.write(3, 1, "LUONG THANG 11")
    ws.write(3, 3, 20_000_000)
    ws.write(3, 4, 20_000_000)
    ws.write(4, 0, dt.datetime(2026, 11, 6), date_style)
    ws.write(4, 1, "THANH TOAN HIGHLANDS COFFEE")
    ws.write(4, 2, 59_000)
    ws.write(4, 4, 19_941_000)
    buf = io.BytesIO()
    wb.save(buf)
    res = _upload(client, auth, buf.getvalue(), name="saoke.xls", mime="application/vnd.ms-excel")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["imported"] == 2
    txns = {t["title"]: t for t in body["snapshot"]["transactions"]}
    assert txns["LUONG THANG 11"]["type"] == "income" and txns["LUONG THANG 11"]["category"] == "salary"
    assert txns["THANH TOAN HIGHLANDS COFFEE"]["type"] == "expense" and txns["THANH TOAN HIGHLANDS COFFEE"]["category"] == "food"
    assert txns["THANH TOAN HIGHLANDS COFFEE"]["date"] == "2026-11-06"


def _encrypted_xlsx(rows, password: str) -> bytes:
    from msoffcrypto.format.ooxml import OOXMLFile

    plain = io.BytesIO(_xlsx(rows))
    out = io.BytesIO()
    OOXMLFile(plain).encrypt(password, out)
    return out.getvalue()


def test_password_protected_excel(client, auth):
    data = _encrypted_xlsx([["Thời gian", "Nội dung", "Số tiền"], ["20/11/2026", "Vé metro", -17000]], "0934874417")
    missing = _upload(client, auth, data)
    assert missing.status_code == 422 and missing.json()["code"] == "file_password_required"
    wrong = client.post(
        "/api/transactions/import", headers=auth["headers"],
        files={"file": ("s.xlsx", io.BytesIO(data), XLSX_MIME)}, data={"password": "sai-mat-khau"},
    )
    assert wrong.status_code == 422 and wrong.json()["code"] == "file_password_invalid"
    ok = client.post(
        "/api/transactions/import", headers=auth["headers"],
        files={"file": ("s.xlsx", io.BytesIO(data), XLSX_MIME)}, data={"password": "0934874417"},
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["imported"] == 1 and ok.json()["snapshot"]["balance"] == -17_000


def test_semicolon_windows_1258_csv(client, auth):
    text = "Ngày;Nội dung;Số tiền;Danh mục\r\n05/11/2026;Ăn trưa;45.000;Ăn uống\r\n06/11/2026;Lương;+10.000.000;Lương\r\n"
    res = _upload(client, auth, _cp1258(text), name="excel.csv", mime="text/csv")
    assert res.status_code == 200, res.text
    txns = {t["title"]: t for t in res.json()["snapshot"]["transactions"]}
    assert txns["Ăn trưa"]["category"] == "food" and txns["Ăn trưa"]["amount"] == 45_000
    assert txns["Lương"]["type"] == "income" and txns["Lương"]["category"] == "salary"


def test_statement_amount_formats(client, auth):
    rows = [
        ["Date", "Description", "Amount"],
        ["2026-11-01", "Refund", "+250,000.00"],
        ["2026-11-02", "Grab ride", "(85.000)"],
        ["2026-11-03", "Bad", "12,5"],
        ["2026-11-04", "Bad date", "-10,000"],
    ]
    rows[4][0] = "31/02/2026"
    res = _upload(client, auth, _xlsx(rows))
    body = res.json()
    assert body["imported"] == 2 and body["skipped"] == 2
    txns = {t["title"]: t for t in body["snapshot"]["transactions"]}
    assert txns["Refund"]["type"] == "income" and txns["Refund"]["amount"] == 250_000
    assert txns["Grab ride"]["type"] == "expense" and txns["Grab ride"]["amount"] == 85_000


def test_pdf_is_rejected_with_hint(client, auth):
    res = _upload(client, auth, b"%PDF-1.7 statement", name="saoke.pdf", mime="application/pdf")
    assert res.status_code == 415
