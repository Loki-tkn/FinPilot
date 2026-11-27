from __future__ import annotations

import io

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
    assert body["imported"] == 2
    assert body["skipped"] == 1
    assert body["snapshot"]["balance"] == 30_000_000 - 45_000
