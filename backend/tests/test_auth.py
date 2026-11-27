from __future__ import annotations

from tests.conftest import register_user


def test_register_login_and_me(client):
    created = register_user(client, email="an@example.com", monthly_income=32_000_000)
    assert created["session"]["email"] == "an@example.com"
    assert created["session"]["isDemo"] is False

    me = client.get("/api/auth/me", headers=created["headers"])
    assert me.status_code == 200
    assert me.json()["email"] == "an@example.com"


def test_register_rejects_duplicate_email(client):
    register_user(client, email="dup@example.com")
    response = client.post(
        "/api/auth/register",
        json={"name": "Khác", "email": "dup@example.com", "password": "secret123"},
    )
    assert response.status_code == 409
    assert response.json()["code"] == "email_taken"


def test_login_rejects_wrong_password(client):
    register_user(client, email="secure@example.com")
    response = client.post(
        "/api/auth/login", json={"email": "secure@example.com", "password": "wrong-pass"}
    )
    assert response.status_code == 401
    assert response.json()["code"] == "invalid_credentials"


def test_login_returns_token(client):
    register_user(client, email="login@example.com", password="secret123")
    response = client.post(
        "/api/auth/login", json={"email": "login@example.com", "password": "secret123"}
    )
    assert response.status_code == 200
    assert response.json()["accessToken"]


def test_demo_account_is_seeded_with_data(client):
    response = client.post("/api/auth/demo")
    assert response.status_code == 200
    body = response.json()
    assert body["session"]["isDemo"] is True
    headers = {"Authorization": f"Bearer {body['accessToken']}"}

    snapshot = client.get("/api/finance/snapshot", headers=headers).json()
    assert snapshot["profile"]["email"] == "demo@finpilot.vn"
    assert snapshot["balance"] == 84_500_000
    assert len(snapshot["transactions"]) == 66
    assert len(snapshot["goals"]) == 5


def test_missing_token_is_rejected(client):
    response = client.get("/api/finance/snapshot")
    assert response.status_code == 401


def test_invalid_token_is_rejected(client):
    response = client.get(
        "/api/finance/snapshot", headers={"Authorization": "Bearer not-a-real-token"}
    )
    assert response.status_code == 401


def test_password_is_hashed_in_database(client, db_session):
    from app.models import User

    register_user(client, email="hash@example.com", password="secret123")
    user = db_session.query(User).filter(User.email == "hash@example.com").one()
    assert user.password_hash != "secret123"
    assert user.password_hash.startswith("$2")
