from __future__ import annotations

from types import SimpleNamespace

from app.api.routes import coach as coach_routes


def test_session_has_welcome_message(client, auth):
    response = client.post("/api/coach/sessions", headers=auth["headers"])
    assert response.status_code == 201
    session = response.json()
    assert len(session["messages"]) == 1
    assert session["messages"][0]["role"] == "assistant"
    assert "FinPilot Coach" in session["messages"][0]["content"]
    assert session["messages"][0]["suggestions"]


def test_fallback_reply_without_gemini_key(client, auth):
    headers = auth["headers"]
    session = client.post("/api/coach/sessions", headers=headers).json()
    response = client.post(
        f"/api/coach/sessions/{session['id']}/messages",
        headers=headers,
        json={"content": "Tháng này tôi chi tiêu thế nào?"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["mode"] == "fallback"
    assert body["message"]["role"] == "assistant"
    assert body["message"]["content"]
    assert "get_finance_overview" in body["toolsUsed"]
    assert "get_spending_summary" in body["toolsUsed"]
    assert len(body["evidence"]) >= 1
    assert body["verification"]["status"] == "passed"
    assert body["verification"]["orphanNumbers"] == 0

    stored = client.get(f"/api/coach/sessions/{session['id']}", headers=headers).json()
    assert [message["role"] for message in stored["messages"]] == [
        "assistant",
        "user",
        "assistant",
    ]
    assert len(stored["messages"][2]["evidence"]) >= 1

    tool_calls = client.get(
        f"/api/coach/sessions/{session['id']}/tool-calls", headers=headers
    )
    assert tool_calls.status_code == 200
    assert len(tool_calls.json()) >= 2


def test_message_length_is_validated(client, auth):
    headers = auth["headers"]
    session = client.post("/api/coach/sessions", headers=headers).json()
    response = client.post(
        f"/api/coach/sessions/{session['id']}/messages",
        headers=headers,
        json={"content": "x" * 2500},
    )
    assert response.status_code == 422


def test_sessions_are_user_scoped(client):
    from tests.conftest import register_user

    first = register_user(client, email="coach-a@example.com")
    second = register_user(client, email="coach-b@example.com")
    session = client.post("/api/coach/sessions", headers=first["headers"]).json()

    assert (
        client.get(f"/api/coach/sessions/{session['id']}", headers=second["headers"]).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/coach/sessions/{session['id']}/messages",
            headers=second["headers"],
            json={"content": "Xin chào"},
        ).status_code
        == 404
    )
    assert client.get("/api/coach/sessions", headers=second["headers"]).json() == []


def test_rate_limit_is_enforced(client, auth, monkeypatch):
    monkeypatch.setattr(coach_routes, "settings", SimpleNamespace(ai_rate_limit_per_hour=1))
    headers = auth["headers"]
    session = client.post("/api/coach/sessions", headers=headers).json()

    first = client.post(
        f"/api/coach/sessions/{session['id']}/messages",
        headers=headers,
        json={"content": "Xin chào"},
    )
    assert first.status_code == 200

    second = client.post(
        f"/api/coach/sessions/{session['id']}/messages",
        headers=headers,
        json={"content": "Tiếp tục"},
    )
    assert second.status_code == 429
