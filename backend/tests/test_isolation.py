from __future__ import annotations

import datetime as dt

from tests.conftest import register_user


def test_transactions_are_isolated_between_users(client):
    alice = register_user(client, email="alice@example.com")
    bob = register_user(client, email="bob@example.com")

    created = client.post(
        "/api/transactions",
        headers=alice["headers"],
        json={
            "title": "Bí mật của Alice",
            "amount": 1_000_000,
            "type": "expense",
            "category": "shopping",
            "date": dt.date.today().isoformat(),
        },
    ).json()
    txn_id = created["transactions"][0]["id"]

    bob_snapshot = client.get("/api/finance/snapshot", headers=bob["headers"]).json()
    assert bob_snapshot["transactions"] == []
    assert bob_snapshot["balance"] == 0

    update = client.put(
        f"/api/transactions/{txn_id}",
        headers=bob["headers"],
        json={
            "title": "Đã chiếm",
            "amount": 1,
            "type": "expense",
            "category": "other",
            "date": dt.date.today().isoformat(),
        },
    )
    assert update.status_code == 404
    assert (
        client.delete(f"/api/transactions/{txn_id}?confirm=true", headers=bob["headers"]).status_code
        == 404
    )

    alice_snapshot = client.get("/api/finance/snapshot", headers=alice["headers"]).json()
    assert len(alice_snapshot["transactions"]) == 1
    assert alice_snapshot["transactions"][0]["title"] == "Bí mật của Alice"


def test_goals_are_isolated(client):
    alice = register_user(client, email="goal-a@example.com")
    bob = register_user(client, email="goal-b@example.com")

    goal = client.post(
        "/api/goals",
        headers=alice["headers"],
        json={
            "name": "Mục tiêu riêng",
            "targetAmount": 10_000_000,
            "savedAmount": 0,
            "deadline": "2027-12-15",
            "category": "Khác",
            "monthlyContribution": 1_000_000,
            "color": "blue",
            "icon": "Target",
        },
    ).json()["goals"][0]

    assert client.get("/api/goals", headers=bob["headers"]).json() == []
    assert (
        client.put(
            f"/api/goals/{goal['id']}",
            headers=bob["headers"],
            json={
                "name": "Chiếm",
                "targetAmount": 1,
                "savedAmount": 0,
                "deadline": "2027-12-15",
                "category": "Khác",
                "monthlyContribution": 0,
                "color": "blue",
                "icon": "Target",
            },
        ).status_code
        == 404
    )


def test_purchase_analyses_are_isolated(client):
    alice = register_user(client, email="analysis-a@example.com", monthly_income=32_000_000)
    bob = register_user(client, email="analysis-b@example.com", monthly_income=32_000_000)

    analysis = client.post(
        "/api/purchase/analyses",
        headers=alice["headers"],
        json={"productId": "prod-air-purifier", "price": 3_990_000},
    ).json()

    assert client.get("/api/purchase/analyses", headers=bob["headers"]).json() == []
    response = client.post(
        "/api/purchase/purchases",
        headers=bob["headers"],
        json={"analysisId": analysis["id"], "confirm": True},
    )
    assert response.status_code == 404
