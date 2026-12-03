"""Regression tests for the AI Coach: no blank replies, follow-up purchases, Gemini errors."""
from __future__ import annotations

import json

import pytest
from sqlalchemy import select

from app.core import gemini_client
from app.models import User
from app.services.ai import service as coach_service
from app.services.ai.fallback import (
    NO_EVIDENCE_REPLY,
    _render_from_template,
    build_reply_with_evidence,
    welcome_with_evidence,
)
from tests.conftest import register_user


@pytest.fixture()
def gemini_on(monkeypatch):
    monkeypatch.setattr(gemini_client, "is_configured", lambda: True)


# ── coach ──────────────────────────────────────────────────────────────────────

COACH_QUESTIONS = [
    "Xin chào",
    "Tôi có nên mua iPhone không?",
    "Có nên mua iPhone 16 Pro Max giá 34 triệu?",
    "Tôi muốn mua laptop Dell XPS 13 9340 có nên không?",
    "Tôi có nên mua xe máy Honda Vision 2024 giá 35 triệu?",
    "Tháng này tôi chi tiêu thế nào?",
    "Quỹ khẩn cấp của tôi cần bao nhiêu?",
    "Tiến độ mục tiêu của tôi thế nào?",
    "Phân bổ thu nhập thế nào là hợp lý?",
    "Thu nhập hiện tại của tôi ra sao?",
    "abc xyz 123",
]


@pytest.mark.parametrize("name, income", [("Trần Văn 2005", 0), ("Lan", 20_000_000)])
def test_fallback_never_blank_for_any_user(client, db_session, name, income):
    register_user(client, email=f"u{income}@example.com", name=name, monthly_income=income)
    user = db_session.scalar(select(User).where(User.email == f"u{income}@example.com"))
    welcome = welcome_with_evidence(db_session, user)
    assert welcome[0].strip() and name in welcome[0]
    for question in COACH_QUESTIONS:
        reply, *_rest = build_reply_with_evidence(db_session, user, question)
        assert reply.strip(), question
        assert "[[" not in reply and "{{" not in reply and "zzlit" not in reply


def test_generic_iphone_question_runs_purchase_simulation(client, demo_auth, db_session):
    user = db_session.scalar(select(User).where(User.email == "demo@finpilot.vn"))
    reply, _s, used_ev, _c, verification, logs = build_reply_with_evidence(
        db_session, user, "Tôi có nên mua iPhone không?"
    )
    assert "simulate_purchase" in [log["tool_name"] for log in logs]
    assert any(ev.claim_key == "purchase_decision" for ev in used_ev)
    assert "giá tham khảo trong danh mục" in reply
    assert verification.status == "passed"


def test_purchase_without_price_asks_for_price_instead_of_blank(client, demo_auth, db_session):
    user = db_session.scalar(select(User).where(User.email == "demo@finpilot.vn"))
    reply, *_ = build_reply_with_evidence(db_session, user, "Tôi muốn mua laptop Dell XPS 13 9340 có nên không?")
    assert "mức giá dự kiến" in reply
    assert "Tôi có nên mua iPhone 16 Pro Max giá 34 triệu?" in reply


def test_template_with_orphan_number_degrades_to_safe_reply(client, demo_auth, db_session):
    user = db_session.scalar(select(User).where(User.email == "demo@finpilot.vn"))
    _, _, used_ev, *_ = build_reply_with_evidence(db_session, user, "Xin chào")
    text, ev, _c, verification = _render_from_template("Bạn có 999 triệu [[balance]].", used_ev)
    assert text.strip() and "999" not in text
    assert "chưa thể đưa ra câu trả lời chi tiết" in text
    assert verification.status == "blocked"
    # No evidence at all -> explanatory message without any numbers.
    text2, *_ = _render_from_template("Bạn có 999 triệu.", [])
    assert text2 == NO_EVIDENCE_REPLY


def _send(client, headers, content):
    session = client.post("/api/coach/sessions", headers=headers).json()
    res = client.post(f"/api/coach/sessions/{session['id']}/messages", headers=headers, json={"content": content})
    assert res.status_code == 200, res.text
    return res.json()


def test_coach_without_key_explains_fallback(client, demo_auth):
    body = _send(client, demo_auth["headers"], "Tôi có nên mua iPhone không?")
    assert body["mode"] == "fallback"
    assert body["message"]["content"].strip()
    assert any("Chưa cấu hình Gemini" in c for c in body["caveats"])


def test_coach_gemini_http_error_falls_back_with_reason(client, demo_auth, monkeypatch, gemini_on):
    def boom(body, timeout=None):
        raise gemini_client.GeminiError("Gemini trả về HTTP 402: tài khoản/khóa API cần thanh toán hoặc đã hết hạn mức.")

    monkeypatch.setattr(gemini_client, "generate_content", boom)
    body = _send(client, demo_auth["headers"], "Tháng này tôi chi tiêu thế nào?")
    assert body["mode"] == "fallback"
    assert body["message"]["content"].strip()
    assert any("HTTP 402" in c for c in body["caveats"])
    assert body["verification"]["status"] != "blocked"


def test_coach_unexpected_pipeline_error_still_answers(client, demo_auth, monkeypatch, gemini_on):
    def broken(*_a, **_kw):
        raise KeyError("candidates")

    monkeypatch.setattr(coach_service, "_generate_two_step", broken)
    body = _send(client, demo_auth["headers"], "Xin chào")
    assert body["mode"] == "fallback"
    assert body["message"]["content"].strip()


def test_coach_blocked_gemini_draft_gives_nonblank_verified_reply(client, demo_auth, monkeypatch, gemini_on, db_session):
    """Reproduces the screenshot: Gemini draft blocked (orphan numbers) for a user whose name has digits."""
    register_user(client, email="digits@example.com", name="Minh 1999", monthly_income=15_000_000)
    login = client.post("/api/auth/login", json={"email": "digits@example.com", "password": "secret123"})
    headers = {"Authorization": f"Bearer {login.json()['accessToken']}"}

    def writer_with_orphans(body, timeout=None):
        if "tools" in body:
            return {"candidates": [{"content": {"parts": [{"text": "Đã đủ dữ liệu."}]}}]}
        return {"candidates": [{"content": {"parts": [{"text": json.dumps({"answer": "Bạn tiết kiệm 12 triệu mỗi tháng.", "usedEvidence": [], "caveats": []})}]}}]}

    monkeypatch.setattr(gemini_client, "generate_content", writer_with_orphans)
    body = _send(client, headers, "Xin chào")
    assert body["mode"] == "fallback"
    assert body["verification"]["status"] == "blocked"
    content = body["message"]["content"]
    assert content.strip() and "Minh 1999" in content
    assert "12 triệu" not in content
    assert any("bị chặn" in c for c in body["caveats"])


def test_writer_config_disables_thinking_for_flash(monkeypatch):
    import dataclasses

    flash = dataclasses.replace(coach_service.settings, gemini_model="gemini-2.5-flash")
    monkeypatch.setattr(coach_service, "settings", flash)
    cfg = coach_service._writer_generation_config()
    assert cfg["maxOutputTokens"] >= 2048
    assert cfg["thinkingConfig"] == {"thinkingBudget": 0}

    pro = dataclasses.replace(coach_service.settings, gemini_model="gemini-2.5-pro")
    monkeypatch.setattr(coach_service, "settings", pro)
    assert "thinkingConfig" not in coach_service._writer_generation_config()


# ── follow-up purchase questions & Vietnamese prices ─────────────────────────


@pytest.mark.parametrize(
    "text, expected",
    [
        ("còn Vợt cầu lông 3 triệu rưỡi thì sao", 3_500_000),
        ("3 triệu rưỡi", 3_500_000),
        ("2tr5", 2_500_000),
        ("1 triệu 2", 1_200_000),
        ("34tr9", 34_900_000),
        ("1,5 tỷ", 1_500_000_000),
        ("1 tỷ 2", 1_200_000_000),
        ("350k", 350_000),
        ("27.990.000 đ", 27_990_000),
        ("giá 34,99 triệu", 34_990_000),
        ("iPhone 16 Pro Max", None),
    ],
)
def test_vietnamese_price_parsing(text, expected):
    from app.services.ai.purchase_intent import extract_price_vnd

    assert extract_price_vnd(text) == expected


def test_follow_up_purchase_question_is_simulated_with_exact_price(client, demo_auth):
    """Reproduces the screenshot: a follow-up without 'mua' fell through to the generic overview."""
    headers = demo_auth["headers"]
    session = client.post("/api/coach/sessions", headers=headers).json()
    url = f"/api/coach/sessions/{session['id']}/messages"
    first = client.post(url, headers=headers, json={"content": "Tôi có nên mua iPhone không?"})
    assert first.status_code == 200
    res = client.post(url, headers=headers, json={"content": "còn Vợt cầu lông 3 triệu rưỡi thì sao"})
    assert res.status_code == 200, res.text
    body = res.json()
    content = body["message"]["content"]
    assert "simulate_purchase" in body["toolsUsed"]
    assert "Vợt cầu lông" in content
    assert "3.500.000" in content
    assert "bức tranh tài chính hiện tại" not in content
    decision = next(e for e in body["evidence"] if e["claimKey"] == "purchase_decision")
    assert decision["value"] in {"BUY", "WAIT", "AVOID", "INSUFFICIENT_DATA"}


def test_standalone_what_if_purchase_without_history(client, demo_auth, db_session):
    user = db_session.scalar(select(User).where(User.email == "demo@finpilot.vn"))
    reply, _s, used_ev, _c, _v, logs = build_reply_with_evidence(
        db_session, user, "còn Vợt cầu lông 3 triệu rưỡi thì sao"
    )
    assert "simulate_purchase" in [log["tool_name"] for log in logs]
    assert "Vợt cầu lông" in reply and "3.500.000" in reply


@pytest.mark.parametrize(
    "text",
    ["nếu lương 30 triệu thì sao", "nếu thu nhập tăng 5 triệu thì sao", "tiết kiệm 3 triệu rưỡi thì sao"],
)
def test_income_what_ifs_are_not_purchases(client, demo_auth, db_session, text):
    user = db_session.scalar(select(User).where(User.email == "demo@finpilot.vn"))
    _r, _s, _e, _c, _v, logs = build_reply_with_evidence(
        db_session, user, text, previous_user_text="Tôi có nên mua iPhone không?"
    )
    assert "simulate_purchase" not in [log["tool_name"] for log in logs]


# ── Gemini error messages ─────────────────────────────────────────────────────


def _fake_http_error(status, message, reasons=()):
    import httpx

    body = {"error": {"code": status, "message": message, "status": "PERMISSION_DENIED",
                      "details": [{"reason": r} for r in reasons]}}
    return httpx.Response(status, json=body, request=httpx.Request("POST", "https://example.invalid"))


@pytest.mark.parametrize(
    "status, message, reasons, expected",
    [
        (403, "The Gemini API free tier is not available for this project. Please set up billing.", (), "chưa bật thanh toán"),
        (400, "API key not valid. Please pass a valid API key.", ("API_KEY_INVALID",), "khóa API không hợp lệ"),
        (403, "Generative Language API has not been used in project 1 before or it is disabled.", ("SERVICE_DISABLED",), "chưa được bật"),
        (429, "Resource has been exhausted.", (), "vượt giới hạn"),
    ],
)
def test_gemini_http_errors_report_real_cause(monkeypatch, status, message, reasons, expected):
    import dataclasses

    monkeypatch.setattr(gemini_client, "settings", dataclasses.replace(gemini_client.settings, gemini_api_key="test-key"))
    monkeypatch.setattr(gemini_client.httpx, "post", lambda *a, **kw: _fake_http_error(status, message, reasons))
    with pytest.raises(gemini_client.GeminiError) as info:
        gemini_client.generate_content({"contents": []})
    text = str(info.value)
    assert f"HTTP {status}" in text and expected in text
    assert "test-key" not in text
