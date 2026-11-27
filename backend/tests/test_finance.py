from __future__ import annotations

import datetime as dt

from tests.conftest import register_user


def test_overview_matches_created_transactions(client):
    auth = register_user(client, email="overview@example.com", monthly_income=32_000_000)
    headers = auth["headers"]
    today = dt.date.today().isoformat()

    client.post(
        "/api/transactions",
        headers=headers,
        json={
            "title": "Lương",
            "amount": 32_000_000,
            "type": "income",
            "category": "salary",
            "date": today,
        },
    )
    client.post(
        "/api/transactions",
        headers=headers,
        json={
            "title": "Thuê nhà",
            "amount": 8_500_000,
            "type": "expense",
            "category": "housing",
            "date": today,
        },
    )
    client.post(
        "/api/transactions",
        headers=headers,
        json={
            "title": "Ăn trưa",
            "amount": 200_000,
            "type": "expense",
            "category": "food",
            "date": today,
        },
    )

    overview = client.get("/api/finance/overview", headers=headers).json()
    assert overview["balance"] == 32_000_000 - 8_700_000
    assert overview["monthlyIncome"] == 32_000_000
    assert overview["monthlyExpense"] == 8_700_000
    assert overview["monthlyNet"] == 23_300_000
    assert round(overview["savingsRate"], 1) == 72.8
    assert overview["spendingByCategory"][0]["label"] == "Nhà ở"
    assert len(overview["cashflow"]) == 6

    summary = client.get("/api/finance/summary", headers=headers).json()
    assert summary["totalExpense"] == 8_700_000
    assert summary["totalIncome"] == 32_000_000
    assert {row["category"] for row in summary["categories"]} == {"housing", "food"}


def test_spending_summary_rejects_bad_month(client, auth):
    response = client.get("/api/finance/summary?month=11-2026", headers=auth["headers"])
    assert response.status_code == 422


def test_safe_to_spend_respects_buffer_and_goals(client):
    auth = register_user(client, email="safe@example.com", monthly_income=20_000_000)
    headers = auth["headers"]
    today = dt.date.today().isoformat()
    client.post(
        "/api/transactions",
        headers=headers,
        json={
            "title": "Thu nhập",
            "amount": 30_000_000,
            "type": "income",
            "category": "salary",
            "date": today,
        },
    )
    client.post(
        "/api/goals",
        headers=headers,
        json={
            "name": "Du lịch",
            "targetAmount": 30_000_000,
            "savedAmount": 0,
            "deadline": "2027-06-15",
            "category": "Du lịch",
            "monthlyContribution": 2_000_000,
            "color": "teal",
            "icon": "Plane",
        },
    )
    overview = client.get("/api/finance/overview", headers=headers).json()
    assert overview["safeToSpend"] < overview["balance"]
    assert overview["activeGoals"] == 1


def test_reset_requires_confirmation_and_restores_demo(client, demo_auth):
    headers = demo_auth["headers"]
    client.post(
        "/api/transactions",
        headers=headers,
        json={
            "title": "Mua sắm",
            "amount": 500_000,
            "type": "expense",
            "category": "shopping",
            "date": dt.date.today().isoformat(),
        },
    )
    assert len(client.get("/api/finance/snapshot", headers=headers).json()["transactions"]) == 67

    missing = client.post("/api/finance/reset", headers=headers)
    assert missing.status_code == 428

    reset = client.post("/api/finance/reset?confirm=true", headers=headers)
    assert reset.status_code == 200
    snapshot = reset.json()
    assert len(snapshot["transactions"]) == 66
    assert snapshot["balance"] == 84_500_000
