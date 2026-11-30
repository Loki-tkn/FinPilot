from __future__ import annotations

import datetime as dt
import hashlib
import json
from types import SimpleNamespace

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

from app.api.routes import scanner as scanner_routes
from app.core import gemini_client
from app.core.config import DEFAULT_JWT_SECRET, Settings, validate_production_settings
from app.models import ChatMessage, ToolCall, User
from app.schemas.evidence import Evidence, SourceRef
from app.services.ai.anonymizer import anonymize_text
from app.services.ai.evidence import (
    format_evidence_value,
    make_error_evidence,
    make_evidence,
    stable_evidence_id,
)
from app.services.ai.tools import TOOL_HANDLERS, execute_tool, execute_tool_with_evidence
from app.services.ai.verifier import (
    build_slot_map,
    find_orphan_numbers,
    parse_writer_json,
    verify_and_render,
)
from app.services.vision.provider import ExtractedProduct


def test_evidence_id_is_stable_and_formatting_is_vietnamese():
    id1 = stable_evidence_id("get_finance_overview", "balance", {"a": 1, "b": "x"}, "2026-11-30")
    id2 = stable_evidence_id("get_finance_overview", "balance", {"b": "x", "a": 1}, "2026-11-30")
    assert id1 == id2
    assert id1.startswith("ev-")

    ev_vnd = make_evidence(
        tool="t",
        kind="metric",
        claim_key="balance",
        label="Số dư",
        value=84_500_000,
        unit="VND",
        formula="balance",
        inputs={"balance": 84_500_000},
        sources=[SourceRef(type="profile", id="u1")],
        as_of="2026-11-30",
    )
    assert format_evidence_value(ev_vnd) == "84.500.000 ₫"

    ev_pct = make_evidence(
        tool="t",
        kind="metric",
        claim_key="rate",
        label="Tỷ lệ",
        value=21.5,
        unit="percent",
        formula="x",
        inputs={},
        as_of="2026-11-30",
    )
    assert format_evidence_value(ev_pct) == "21,5%"

    ev_mon = make_evidence(
        tool="t",
        kind="metric",
        claim_key="buf",
        label="Quỹ",
        value=3,
        unit="month",
        formula="x",
        inputs={},
        as_of="2026-11-30",
    )
    assert format_evidence_value(ev_mon) == "3 tháng"

    err_ev = make_error_evidence("simulate_purchase", "Thiếu giá")
    assert err_ev.confidence == "low"
    assert err_ev.value == "Thiếu giá"


def test_anonymizer_masks_pii():
    raw = "Chuyen khoan Nguyen Van An SĐT 0901234567 TK 19034567890123 email test@example.com"
    masked = anonymize_text(raw)
    assert "0901234567" not in masked
    assert "19034567890123" not in masked
    assert "test@example.com" not in masked
    assert "Nguyen Van An" not in masked


def test_all_tools_emit_valid_evidence_and_cache(client, demo_auth, db_session):
    from sqlalchemy import select

    user = db_session.scalar(select(User).where(User.email == "demo@finpilot.vn"))
    assert user is not None

    tool_args = {
        "get_finance_overview": {},
        "get_spending_summary": {},
        "get_cashflow": {"months": 6},
        "get_goals": {},
        "get_recent_transactions": {"limit": 5},
        "simulate_purchase": {"product_name": "iPhone 16 Pro Max 256GB", "price": 34_990_000},
        "get_financial_insights": {},
    }
    assert set(tool_args.keys()) == set(TOOL_HANDLERS.keys())

    cache: dict = {}
    for name, args in tool_args.items():
        res1, ev1, from_cache1 = execute_tool_with_evidence(name, args, db_session, user, cache=cache)
        assert from_cache1 is False
        assert "error" not in res1
        assert len(ev1) >= 1
        for ev in ev1:
            assert ev.formula
            assert ev.as_of
            assert ev.method_version == "methodology-v1"
            assert len(ev.sources) <= 20

        _, _, from_cache2 = execute_tool_with_evidence(name, args, db_session, user, cache=cache)
        assert from_cache2 is True

    wrapped = execute_tool("unknown_xyz", {}, db_session, user)
    assert "error" in wrapped["result"]
    assert wrapped["evidence"][0]["confidence"] == "low"


def test_verifier_blocks_orphan_numbers_and_strips_unknown_slots():
    ev1 = make_evidence(
        tool="get_finance_overview",
        kind="metric",
        claim_key="balance",
        label="Số dư",
        value=84_500_000,
        unit="VND",
        formula="balance",
        inputs={"balance": 84_500_000},
        as_of="2026-11-30",
    )
    slot_map = build_slot_map([ev1])

    # Clean JSON with slot
    ok_res = verify_and_render(
        json.dumps({"answer": "Số dư hiện tại là [[E1]].", "usedEvidence": ["E1"], "caveats": []}),
        slot_map,
    )
    assert ok_res.ok is True
    assert ok_res.rendered_text == "Số dư hiện tại là 84.500.000 ₫."
    assert ok_res.verification.status == "passed"
    assert ok_res.verification.orphan_numbers == 0

    # Orphan numbers detected
    assert find_orphan_numbers("Bạn có 99.000.000 ₫ và 15% lãi.") == ["99.000.000", "15%"]
    bad_res = verify_and_render(
        json.dumps({"answer": "Số dư [[E1]] nhưng chi tiêu 12.500.000.", "usedEvidence": ["E1"], "caveats": []}),
        slot_map,
    )
    assert bad_res.ok is False
    assert bad_res.error_reason == "orphan_numbers"
    assert bad_res.verification.orphan_numbers >= 1

    # Unknown slot sentence stripped -> repaired
    rep_res = verify_and_render(
        json.dumps({"answer": "Số dư là [[E1]]. Mục tiêu đạt [[E999]].", "usedEvidence": ["E1"], "caveats": []}),
        slot_map,
    )
    assert rep_res.ok is True
    assert "E999" not in rep_res.rendered_text
    assert rep_res.verification.status == "repaired"

    # Malformed JSON
    assert parse_writer_json("not json at all") is None


def test_mocked_gemini_two_step_happy_retry_and_block(client, auth, db_session, monkeypatch):
    monkeypatch.setattr(gemini_client, "is_configured", lambda: True)
    headers = auth["headers"]
    session = client.post("/api/coach/sessions", headers=headers).json()

    # 1. Happy 2-step flow: Step 1 calls tool -> Step 2 writes valid JSON with slots
    calls = iter(
        [
            {"candidates": [{"content": {"parts": [{"functionCall": {"name": "get_finance_overview", "args": {}}}]}}]},
            {"candidates": [{"content": {"parts": [{"text": "Đã lấy số dư và chi tiêu."}]}}]},
            {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": json.dumps(
                                        {
                                            "answer": "Số dư hiện tại là [[E1]] và có thể chi an toàn [[E10]]. Lưu ý: gợi ý tham khảo.",
                                            "usedEvidence": ["E1", "E10"],
                                            "caveats": ["Dữ liệu thử nghiệm"],
                                        }
                                    )
                                }
                            ]
                        }
                    }
                ]
            },
        ]
    )
    monkeypatch.setattr(gemini_client, "generate_content", lambda body, timeout=None: next(calls))

    res = client.post(
        f"/api/coach/sessions/{session['id']}/messages",
        headers=headers,
        json={"content": "Tổng quan tài chính của tôi?"},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["mode"] == "gemini"
    assert body["verification"]["status"] == "passed"
    assert body["verification"]["orphanNumbers"] == 0
    assert len(body["evidence"]) >= 2
    assert len(body["message"]["suggestions"]) > 0

    # 2. Bad JSON -> retry -> valid JSON
    calls2 = iter(
        [
            {"candidates": [{"content": {"parts": [{"functionCall": {"name": "get_finance_overview", "args": {}}}]}}]},
            {"candidates": [{"content": {"parts": [{"text": "Xong bước 1"}]}}]},
            {"candidates": [{"content": {"parts": [{"text": "{bad json"}]}}]},
            {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": json.dumps(
                                        {
                                            "answer": "Số dư hiện có là [[E1]].",
                                            "usedEvidence": ["E1"],
                                            "caveats": [],
                                        }
                                    )
                                }
                            ]
                        }
                    }
                ]
            },
        ]
    )
    monkeypatch.setattr(gemini_client, "generate_content", lambda body, timeout=None: next(calls2))
    res2 = client.post(
        f"/api/coach/sessions/{session['id']}/messages",
        headers=headers,
        json={"content": "Số dư của tôi bao nhiêu?"},
    )
    assert res2.status_code == 200
    assert res2.json()["mode"] == "gemini"

    # 3. Orphan numbers twice -> blocked -> deterministic fallback with reason=verifier_blocked
    calls3 = iter(
        [
            {"candidates": [{"content": {"parts": [{"functionCall": {"name": "get_finance_overview", "args": {}}}]}}]},
            {"candidates": [{"content": {"parts": [{"text": "Xong"}]}}]},
            {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": json.dumps(
                                        {
                                            "answer": "Bạn có 999.000.000 ₫ trong ví.",
                                            "usedEvidence": [],
                                            "caveats": [],
                                        }
                                    )
                                }
                            ]
                        }
                    }
                ]
            },
            {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": json.dumps(
                                        {
                                            "answer": "Bạn vẫn có 888.000.000 ₫.",
                                            "usedEvidence": [],
                                            "caveats": [],
                                        }
                                    )
                                }
                            ]
                        }
                    }
                ]
            },
        ]
    )
    monkeypatch.setattr(gemini_client, "generate_content", lambda body, timeout=None: next(calls3))
    res3 = client.post(
        f"/api/coach/sessions/{session['id']}/messages",
        headers=headers,
        json={"content": "Tôi có bao nhiêu tiền?"},
    )
    assert res3.status_code == 200
    b3 = res3.json()
    assert b3["mode"] == "fallback"
    assert b3["verification"]["status"] == "blocked"
    assert b3["verification"]["reason"] == "verifier_blocked"
    assert "999.000.000" not in b3["message"]["content"]
    assert "888.000.000" not in b3["message"]["content"]


def test_purchase_question_enforces_simulate_purchase(client, demo_auth, monkeypatch):
    monkeypatch.setattr(gemini_client, "is_configured", lambda: True)
    headers = demo_auth["headers"]
    session = client.post("/api/coach/sessions", headers=headers).json()

    # Model ignores simulate_purchase even after nudge -> forced fallback executes simulate_purchase
    calls = iter(
        [
            {"candidates": [{"content": {"parts": [{"text": "Bạn nên mua ngay đi!"}]}}]},
            {"candidates": [{"content": {"parts": [{"text": "Tôi vẫn nghĩ nên mua."}]}}]},
        ]
    )
    monkeypatch.setattr(gemini_client, "generate_content", lambda body, timeout=None: next(calls))

    res = client.post(
        f"/api/coach/sessions/{session['id']}/messages",
        headers=headers,
        json={"content": "Tôi có nên mua iPhone 16 Pro Max?"},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["mode"] == "fallback"
    assert "simulate_purchase" in body["toolsUsed"]
    assert any(ev["claimKey"] == "purchase_decision" for ev in body["evidence"])


def test_section_1_5_security_hardening(client, auth, db_session, monkeypatch):
    # 1. Production JWT secret check
    bad_prod = Settings(
        app_name="FinPilot",
        environment="production",
        api_prefix="/api",
        database_url="sqlite://",
        jwt_secret=DEFAULT_JWT_SECRET,
        jwt_algorithm="HS256",
        access_token_minutes=60,
        cors_origins=("http://localhost:3000",),
        seed_on_startup=False,
        demo_email="demo@finpilot.vn",
        demo_password="x",
        gemini_api_key="",
        gemini_model="gemini-2.5-flash",
        gemini_timeout_seconds=30,
        ai_max_history_messages=16,
        ai_max_output_tokens=900,
        ai_rate_limit_per_hour=40,
        coach_max_message_chars=2000,
        max_upload_bytes=8_000_000,
    )
    with pytest.raises(RuntimeError):
        validate_production_settings(bad_prod)

    # 2. Magic bytes check rejects spoofed content-type
    headers = auth["headers"]
    spoof = client.post(
        "/api/scanner/scan",
        headers=headers,
        files={"file": ("evil.jpg", b"not-a-real-image-payload", "image/jpeg")},
    )
    assert spoof.status_code == 422

    # Real PNG magic bytes accepted
    png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    ok_scan = client.post(
        "/api/scanner/scan",
        headers=headers,
        files={"file": ("iphone.png", png_bytes, "image/png")},
        data={"name": "iPhone 16 Pro Max"},
    )
    assert ok_scan.status_code == 200

    # 3. Scanner rate limit enforced
    monkeypatch.setattr(scanner_routes, "settings", SimpleNamespace(ai_rate_limit_per_hour=1, max_upload_bytes=8_000_000))
    # First request after limit=1 (bucket already has 1 from above) -> 429
    limited = client.post(
        "/api/scanner/scan",
        headers=headers,
        data={"name": "iPhone 16"},
    )
    assert limited.status_code == 429

    # 4. Deterministic custom product ID using sha1
    expected_digest = hashlib.sha1(b"ban phim co custom").hexdigest()[:8]
    from app.services.vision import service as vision_service

    monkeypatch.setattr(
        vision_service,
        "_heuristic",
        lambda _db: SimpleNamespace(
            name="heuristic",
            extract=lambda *_args, **_kw: ExtractedProduct(
                name="Bàn phím cơ custom",
                brand="Custom",
                category="electronics",
                category_label="Phụ kiện",
                price=2_000_000,
                emoji="⌨️",
                description="Bàn phím cơ",
                intent="want",
                lifespan_months=36,
                confidence=0.8,
                raw={},
            ),
        ),
    )
    custom_scan = vision_service.scan(
        db_session,
        db_session.query(User).first(),
        image=None,
        filename=None,
        content_type=None,
        name="Bàn phím cơ custom",
        price=2_000_000,
    )
    assert custom_scan.product.id.startswith("custom-")
    assert len(custom_scan.product.id) == len("custom-") + 8


def test_alembic_upgrade_head_creates_evidence_schema(tmp_path):
    db_file = tmp_path / "alembic_test.db"
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_file}")
    # Ensure env.py uses the temp URL by monkeypatching settings.database_url?
    # Note: alembic/env.py reads settings.database_url directly, so test via env override
    import app.core.config as cfg_mod

    orig = cfg_mod.settings
    cfg_mod.settings = SimpleNamespace(**{**orig.__dict__, "database_url": f"sqlite:///{db_file}"})
    try:
        command.upgrade(cfg, "head")
    finally:
        cfg_mod.settings = orig

    engine = create_engine(f"sqlite:///{db_file}")
    insp = inspect(engine)
    assert "tool_calls" in insp.get_table_names()
    chat_cols = {col["name"] for col in insp.get_columns("chat_messages")}
    assert {"evidence", "caveats", "verification", "mode"}.issubset(chat_cols)
    engine.dispose()
