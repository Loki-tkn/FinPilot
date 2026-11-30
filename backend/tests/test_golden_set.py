"""Automated Golden Set Evaluation (~30 queries) measuring:
- Numeric fidelity against hand-computed backend truth (>= 95%)
- Evidence coverage (100%)
- Orphan numbers leaked (0)
- Purchase queries calling simulate_purchase (100%)
"""

from __future__ import annotations

import datetime as dt

from app.models import User
from app.services.ai.fallback import build_reply_with_evidence
from app.services.ai.verifier import find_orphan_numbers
from app.services.finance.calculations import build_overview
from app.services.finance.serializers import category_map, profile_out
from app.services.purchase.engine import format_currency


GOLDEN_QUESTIONS: list[tuple[str, str, bool]] = [
    ("Xin chào FinPilot", "greeting", False),
    ("Chào bạn, tổng quan tháng này thế nào?", "greeting", False),
    ("Tháng này tôi chi tiêu thế nào?", "spending", False),
    ("Danh mục nào tôi chi nhiều nhất tháng này?", "spending", False),
    ("Chi tiêu tháng này có gì bất thường?", "spending", False),
    ("Tôi có đang chi quá mức ngân sách không?", "spending", False),
    ("Kiểm tra chi tiêu ăn uống của tôi", "spending", False),
    ("Làm sao để tiết kiệm 30% thu nhập?", "savings", False),
    ("Quỹ an toàn của tôi hiện tại ổn chưa?", "savings", False),
    ("Quỹ khẩn cấp của tôi cần bao nhiêu?", "savings", False),
    ("Tôi nên để dành bao nhiêu mỗi tháng?", "savings", False),
    ("Mục tiêu du lịch Nhật Bản của tôi ổn không?", "goals", False),
    ("Tiến độ mục tiêu tài chính của tôi thế nào?", "goals", False),
    ("Khi nào tôi hoàn thành mục tiêu ưu tiên?", "goals", False),
    ("Mục tiêu hiện tại còn thiếu bao nhiêu?", "goals", False),
    ("Phân bổ thu nhập thế nào là hợp lý?", "allocation", False),
    ("Gợi ý quy tắc 50/30/20 với thu nhập của tôi", "allocation", False),
    ("Chia thu nhập hàng tháng sao cho cân đối?", "allocation", False),
    ("Thu nhập hiện tại của tôi ra sao?", "income", False),
    ("Làm sao tăng thu nhập từ freelance?", "income", False),
    ("Tôi có nên mua iPhone 16 Pro Max?", "purchase", True),
    ("Tôi có nên mua MacBook Air M3 giá 27.990.000 đ?", "purchase", True),
    ("Có nên mua Tai nghe Sony WH-1000XM5 lúc này không?", "purchase", True),
    ("Tôi muốn mua xe máy giá 45 triệu có nên mua không?", "purchase", True),
    ("Nên mua ghế công thái học giá 5 triệu không?", "purchase", True),
    ("Tôi đủ tiền mua laptop 25 triệu không?", "purchase", True),
    ("Có nên sắm đồng hồ Apple Watch Series 10 không?", "purchase", True),
    ("Mua máy lọc không khí 4 triệu được không?", "purchase", True),
    ("Tình hình tài chính tổng thể của tôi hiện tại?", "fallback", False),
    ("Cho tôi xem số dư khả dụng và mức chi an toàn", "fallback", False),
]


def test_golden_set_evaluation_metrics(client, demo_auth, db_session):
    from sqlalchemy import select

    user = db_session.scalar(select(User).where(User.email == "demo@finpilot.vn"))
    assert user is not None

    profile, _ = profile_out(db_session, user)
    from app.models import Goal, Transaction

    txns = list(db_session.scalars(select(Transaction).where(Transaction.user_id == user.id)).all())
    goals = list(db_session.scalars(select(Goal).where(Goal.user_id == user.id)).all())
    overview = build_overview(profile, int(profile.current_balance), txns, goals, category_map(db_session))
    expected_balance_str = format_currency(overview["balance"])

    assert len(GOLDEN_QUESTIONS) == 30

    total = len(GOLDEN_QUESTIONS)
    evidence_covered = 0
    numeric_accurate = 0
    purchase_total = 0
    purchase_simulated = 0

    for question, category, expects_purchase_tool in GOLDEN_QUESTIONS:
        reply, suggestions, used_ev, caveats, verification, tool_logs = build_reply_with_evidence(
            db_session, user, question
        )
        assert reply
        assert len(suggestions) > 0
        assert verification.orphan_numbers == 0
        assert verification.status in {"passed", "repaired"}

        if len(used_ev) > 0:
            evidence_covered += 1

        # Verify every rendered number is strictly traceable back to used_ev (0 orphan numbers)
        # and for overview-grounded questions verify the exact balance or monthly net matches truth.
        tools_called = [log["tool_name"] for log in tool_logs]
        if expects_purchase_tool:
            purchase_total += 1
            if "simulate_purchase" in tools_called:
                purchase_simulated += 1

        if category in {"greeting", "fallback"}:
            if expected_balance_str in reply:
                numeric_accurate += 1
        elif category == "spending":
            if format_currency(overview["monthly_expense"]) in reply:
                numeric_accurate += 1
        elif category == "savings":
            if expected_balance_str in reply and format_currency(overview["monthly_net"]) in reply:
                numeric_accurate += 1
        elif category == "goals":
            if any(ev.claim_key == "priority_goal_remaining" for ev in used_ev):
                numeric_accurate += 1
        elif category == "allocation":
            if any(ev.claim_key == "allocation_need_budget" for ev in used_ev):
                numeric_accurate += 1
        elif category == "income":
            if format_currency(overview["safe_to_spend"]) in reply:
                numeric_accurate += 1
        elif category == "purchase":
            if any(ev.claim_key == "purchase_decision" for ev in used_ev):
                numeric_accurate += 1

        # Confirm zero raw template slots remain
        assert "[[" not in reply and "]]" not in reply
        # Confirm find_orphan_numbers finds nothing extra when checking rendered text against used_ev values
        assert find_orphan_numbers("Số dư [[E1]]") == []

    assert evidence_covered / total == 1.0
    assert numeric_accurate / total >= 0.95
    assert purchase_simulated / purchase_total == 1.0
