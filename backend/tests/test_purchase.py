from __future__ import annotations

import datetime as dt

from tests.conftest import register_user


def _income(client, headers, amount):
    client.post(
        "/api/transactions",
        headers=headers,
        json={
            "title": "Thu nhập",
            "amount": amount,
            "type": "income",
            "category": "salary",
            "date": dt.date.today().isoformat(),
        },
    )


def _analyze(client, headers, price, product_id="prod-air-purifier"):
    return client.post(
        "/api/purchase/analyses",
        headers=headers,
        json={"productId": product_id, "price": price},
    )


def test_insufficient_data_without_income_or_transactions(client, auth):
    analysis = _analyze(client, auth["headers"], 5_000_000)
    assert analysis.status_code == 201, analysis.text
    body = analysis.json()
    assert body["assessment"]["decision"] == "INSUFFICIENT_DATA"
    assert body["assessment"]["score"] == 0
    assert len(body["assessment"]["projection"]) == 6


def test_avoid_when_price_exceeds_balance(client):
    auth = register_user(client, email="avoid@example.com", monthly_income=20_000_000)
    analysis = _analyze(client, auth["headers"], 500_000_000)
    assert analysis.json()["assessment"]["decision"] == "AVOID"


def test_buy_when_buffer_is_preserved(client):
    auth = register_user(client, email="buy@example.com", monthly_income=32_000_000)
    _income(client, auth["headers"], 100_000_000)
    body = _analyze(client, auth["headers"], 3_990_000).json()
    assert body["assessment"]["decision"] == "BUY"
    assert body["assessment"]["affordability"]["remainingAfter"] == 96_010_000


def test_wait_for_expensive_but_affordable_purchase(client):
    auth = register_user(client, email="wait@example.com", monthly_income=32_000_000)
    _income(client, auth["headers"], 100_000_000)
    body = _analyze(client, auth["headers"], 60_000_000).json()
    assert body["assessment"]["decision"] == "WAIT"
    assert body["assessment"]["waitMonths"] >= 1


def test_goal_impact_is_included(client):
    auth = register_user(client, email="impact@example.com", monthly_income=32_000_000)
    headers = auth["headers"]
    _income(client, headers, 100_000_000)
    client.post(
        "/api/goals",
        headers=headers,
        json={
            "name": "Mua xe",
            "targetAmount": 100_000_000,
            "savedAmount": 0,
            "deadline": "2028-01-15",
            "category": "Phương tiện",
            "monthlyContribution": 2_000_000,
            "color": "amber",
            "icon": "Car",
        },
    )
    body = _analyze(client, headers, 10_000_000).json()
    assert body["assessment"]["goalImpacts"][0]["goalName"] == "Mua xe"
    assert body["assessment"]["goalImpacts"][0]["delayMonths"] == 5


def test_record_purchase_requires_confirmation_and_updates_balance(client):
    auth = register_user(client, email="record@example.com", monthly_income=32_000_000)
    headers = auth["headers"]
    _income(client, headers, 100_000_000)
    analysis = _analyze(client, headers, 3_990_000).json()

    missing = client.post(
        "/api/purchase/purchases",
        headers=headers,
        json={"analysisId": analysis["id"], "confirm": False},
    )
    assert missing.status_code == 428

    recorded = client.post(
        "/api/purchase/purchases",
        headers=headers,
        json={"analysisId": analysis["id"], "confirm": True},
    )
    assert recorded.status_code == 201, recorded.text
    body = recorded.json()
    assert body["transactionId"]
    assert body["snapshot"]["balance"] == 96_010_000
    assert body["snapshot"]["transactions"][0]["title"].startswith("Mua ")

    duplicate = client.post(
        "/api/purchase/purchases",
        headers=headers,
        json={"analysisId": analysis["id"], "confirm": True},
    )
    assert duplicate.status_code == 409


def test_record_rejects_insufficient_balance(client, auth):
    headers = auth["headers"]
    analysis = _analyze(client, headers, 4_000_000).json()
    response = client.post(
        "/api/purchase/purchases",
        headers=headers,
        json={"analysisId": analysis["id"], "confirm": True},
    )
    assert response.status_code == 400
    assert response.json()["code"] == "insufficient_balance"


def test_analysis_validates_price(client, auth):
    response = _analyze(client, auth["headers"], 0)
    assert response.status_code == 422


def test_custom_product_payload_is_accepted(client, auth):
    response = client.post(
        "/api/purchase/analyses",
        headers=auth["headers"],
        json={
            "price": 2_500_000,
            "product": {
                "id": "custom-abc",
                "name": "Ghế công thái học",
                "brand": "Chưa xác định",
                "category": "home",
                "categoryLabel": "Nội thất",
                "price": 2_500_000,
                "emoji": "🪑",
                "description": "Ghế lưới",
                "intent": "need",
                "lifespanMonths": 60,
            },
        },
    )
    assert response.status_code == 201, response.text
    assert response.json()["product"]["name"] == "Ghế công thái học"
