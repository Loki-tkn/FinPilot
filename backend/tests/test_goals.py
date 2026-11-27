from __future__ import annotations

import datetime as dt

from tests.conftest import register_user


def _goal(**overrides):
    payload = {
        "name": "Du lịch Nhật Bản",
        "targetAmount": 60_000_000,
        "savedAmount": 10_000_000,
        "deadline": (dt.date.today() + dt.timedelta(days=240)).isoformat(),
        "category": "Du lịch",
        "monthlyContribution": 2_000_000,
        "color": "teal",
        "icon": "Plane",
        "note": "Tokyo",
    }
    payload.update(overrides)
    return payload


def _fund(client, headers, amount=50_000_000):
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


def test_create_and_update_goal(client, auth):
    headers = auth["headers"]
    created = client.post("/api/goals", headers=headers, json=_goal())
    assert created.status_code == 201
    goal = created.json()["goals"][0]
    assert goal["name"] == "Du lịch Nhật Bản"
    assert goal["savedAmount"] == 10_000_000

    updated = client.put(
        f"/api/goals/{goal['id']}",
        headers=headers,
        json=_goal(name="Du lịch Hàn Quốc", targetAmount=40_000_000),
    )
    assert updated.status_code == 200
    assert updated.json()["goals"][0]["name"] == "Du lịch Hàn Quốc"


def test_contribution_moves_balance_and_saved_amount(client, auth):
    headers = auth["headers"]
    _fund(client, headers, 30_000_000)
    goal = client.post("/api/goals", headers=headers, json=_goal()).json()["goals"][0]

    before = client.get("/api/finance/snapshot", headers=headers).json()
    response = client.post(
        f"/api/goals/{goal['id']}/contributions",
        headers=headers,
        json={"amount": 5_000_000},
    )
    assert response.status_code == 200, response.text
    snapshot = response.json()
    assert snapshot["balance"] == before["balance"] - 5_000_000
    assert snapshot["goals"][0]["savedAmount"] == 15_000_000


def test_contribution_validates_available_balance(client, auth):
    headers = auth["headers"]
    goal = client.post("/api/goals", headers=headers, json=_goal()).json()["goals"][0]
    response = client.post(
        f"/api/goals/{goal['id']}/contributions", headers=headers, json={"amount": 1_000_000}
    )
    assert response.status_code == 400
    assert response.json()["code"] == "insufficient_balance"


def test_contribution_cannot_exceed_remaining(client, auth):
    headers = auth["headers"]
    _fund(client, headers, 100_000_000)
    goal = client.post(
        "/api/goals",
        headers=headers,
        json=_goal(targetAmount=20_000_000, savedAmount=19_000_000),
    ).json()["goals"][0]
    response = client.post(
        f"/api/goals/{goal['id']}/contributions", headers=headers, json={"amount": 5_000_000}
    )
    assert response.status_code == 400
    assert response.json()["code"] == "contribution_exceeds_remaining"


def test_goal_projection(client, auth):
    headers = auth["headers"]
    goal = client.post("/api/goals", headers=headers, json=_goal()).json()["goals"][0]
    projection = client.get(f"/api/goals/{goal['id']}/projection", headers=headers)
    assert projection.status_code == 200
    body = projection.json()
    assert body["remaining"] == 50_000_000
    assert body["monthsToComplete"] == 25
    assert body["neededPerMonth"] >= 1


def test_delete_goal_requires_confirmation(client, auth):
    headers = auth["headers"]
    goal = client.post("/api/goals", headers=headers, json=_goal()).json()["goals"][0]
    assert client.delete(f"/api/goals/{goal['id']}", headers=headers).status_code == 428
    deleted = client.delete(f"/api/goals/{goal['id']}?confirm=true", headers=headers)
    assert deleted.status_code == 200
    assert deleted.json()["goals"] == []
