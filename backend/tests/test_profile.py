from __future__ import annotations

from tests.conftest import register_user


def test_update_profile_and_settings(client, auth):
    headers = auth["headers"]
    response = client.patch(
        "/api/profile",
        headers=headers,
        json={
            "name": "Minh Anh",
            "city": "Hà Nội",
            "monthlyIncome": 45_000_000,
            "settings": {"safetyBufferMonths": 6, "savingsTargetPercent": 25},
        },
    )
    assert response.status_code == 200, response.text
    profile = response.json()["profile"]
    assert profile["name"] == "Minh Anh"
    assert profile["city"] == "Hà Nội"
    assert profile["monthlyIncome"] == 45_000_000
    assert profile["settings"]["safetyBufferMonths"] == 6
    assert profile["settings"]["savingsTargetPercent"] == 25
    # Unchanged settings keep their defaults.
    assert profile["settings"]["notifyWeeklyDigest"] is True


def test_update_email_rejects_duplicate(client):
    first = register_user(client, email="first@example.com")
    register_user(client, email="second@example.com")

    response = client.patch(
        "/api/profile",
        headers=first["headers"],
        json={"email": "second@example.com"},
    )
    assert response.status_code == 409
    assert response.json()["code"] == "email_taken"


def test_settings_are_validated(client, auth):
    response = client.patch(
        "/api/profile",
        headers=auth["headers"],
        json={"settings": {"savingsTargetPercent": 150}},
    )
    assert response.status_code == 422
