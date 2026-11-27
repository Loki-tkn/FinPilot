"""Deterministic coach used when Gemini is not configured or unavailable.

All numbers come from the database through the finance calculations – the
fallback never invents balances.
"""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Goal, Transaction, User
from app.services.finance.calculations import (
    build_overview,
    get_average_monthly,
    goal_progress,
    goal_remaining,
    months_until,
    merged_settings,
)
from app.services.finance.serializers import category_map, profile_out
from app.services.purchase.engine import format_currency, format_percent

STARTERS = [
    "Tháng này tôi chi tiêu thế nào?",
    "Làm sao để tiết kiệm 30% thu nhập?",
    "Tôi có nên mua iPhone 16 Pro Max?",
    "Mục tiêu du lịch Nhật Bản của tôi ổn không?",
    "Phân bổ thu nhập thế nào là hợp lý?",
]

INTENTS: list[dict[str, Any]] = [
    {
        "id": "greeting",
        "keywords": ["xin chào", "chào", "hello", "hi", "hey"],
        "reply": (
            "Chào {name} 👋 Mình là FinPilot Coach.\n\n"
            "Tóm tắt tháng này:\n"
            "• Số dư: {balance}\n"
            "• Thu nhập: {monthlyIncome}\n"
            "• Chi tiêu: {monthlyExpense}\n"
            "• Tiết kiệm: {monthlyNet} ({savingsRate})\n\n"
            "Bạn muốn mình phân tích khoản chi nào trước?"
        ),
        "suggestions": [
            "Chi tiêu tháng này có gì bất thường?",
            "Tôi đang tiến độ mục tiêu thế nào?",
            "Gợi ý cách phân bổ thu nhập",
        ],
    },
    {
        "id": "purchase",
        "keywords": ["có nên mua", "nên mua", "mua iphone", "mua macbook", "sắm", "mua gì"],
        "reply": (
            "Trước khi chốt một món đồ, mình chạy 3 bước trong Purchase Coach:\n\n"
            "1. Khả năng chi trả – sau khi mua phải còn quỹ an toàn {bufMonths} tháng chi phí, "
            "khoảng {safetyBuffer}.\n"
            "2. Tác động mục tiêu – mục tiêu gần nhất còn thiếu {goalRemaining}.\n"
            "3. Thời điểm – nếu chưa an toàn, chờ thêm 1–2 tháng thường rẻ hơn đi vay.\n\n"
            "Bạn hãy quét sản phẩm ở mục Scan sản phẩm, mình sẽ đưa ra BUY / WAIT / AVOID kèm con số."
        ),
        "suggestions": [
            "Tôi có nên mua iPhone 16 Pro Max?",
            "Quỹ an toàn của tôi nên là bao nhiêu?",
            "Mở Purchase Coach giúp tôi",
        ],
    },
    {
        "id": "spending",
        "keywords": ["chi tiêu", "chi nhiều", "tiêu nhiều", "ăn uống", "mua sắm", "bất thường", "ngân sách"],
        "reply": (
            "Tháng này bạn đã chi {monthlyExpense}, tương đương {expenseRatio} thu nhập.\n\n"
            "Danh mục lớn nhất là {topCategory} với {topCategoryAmount} ({topCategoryShare} tổng chi tiêu).\n\n"
            "• Tỷ lệ tiết kiệm hiện tại: {savingsRate} – {savingsComment}\n"
            "• Bạn còn khoảng {safeToSpend} có thể chi tiêu an toàn\n\n"
            "Gợi ý: giảm 15% chi tiêu không thiết yếu trong 2 tháng sẽ tăng quỹ dự phòng thêm khoảng {savingSuggestion}."
        ),
        "suggestions": [
            "Làm sao giảm chi tiêu ăn uống?",
            "Tỷ lệ tiết kiệm của tôi ổn chưa?",
            "Tôi nên đặt hạn mức cho danh mục nào?",
        ],
    },
    {
        "id": "savings",
        "keywords": ["tiết kiệm", "để dành", "quỹ an toàn", "khẩn cấp"],
        "reply": (
            "Mục tiêu tiết kiệm của bạn là {savingsTarget} thu nhập, hiện tại đạt {savingsRate}.\n\n"
            "• Thu nhập tháng: {monthlyIncome}\n• Chi tiêu tháng: {monthlyExpense}\n• Còn lại: {monthlyNet}\n\n"
            "Quỹ an toàn khuyến nghị {bufMonths} tháng chi phí, khoảng {safetyBuffer}. "
            "Số dư hiện tại {balance} {bufferStatus}.\n\n"
            "Ba việc nên làm ngay:\n"
            "1. Trích {monthlyNet} sang tài khoản tiết kiệm khi nhận lương.\n"
            "2. Giữ quỹ khẩn cấp tách riêng.\n"
            "3. Tự động góp {goalMonthly} mỗi tháng cho mục tiêu ưu tiên."
        ),
        "suggestions": [
            "Tôi nên góp bao nhiêu cho mục tiêu?",
            "Quỹ khẩn cấp nên để ở đâu?",
            "Tôi có nên đầu tư phần tiết kiệm?",
        ],
    },
    {
        "id": "goals",
        "keywords": ["mục tiêu", "tiến độ", "du lịch", "nhật bản", "macbook", "ielts", "đặt cọc"],
        "reply": (
            "Mục tiêu gần nhất của bạn là {goalName}: đã tích luỹ {goalSaved}/{goalTarget} ({goalProgress}), "
            "còn thiếu {goalRemaining} và {goalMonths} tháng nữa tới hạn.\n\n"
            "Với mức góp hiện tại {goalMonthly}/tháng, bạn {goalOutlook}.\n\n"
            "Mẹo tăng tốc: tăng mức góp thêm 20%, dùng tiền thưởng để góp bổ sung, "
            "và đánh dấu cột mốc 50% / 75% để giữ động lực."
        ),
        "suggestions": [
            "Tôi có nên mua iPhone 16 Pro Max?",
            "Tăng mức góp mục tiêu thêm bao nhiêu?",
            "Mục tiêu nào nên ưu tiên trước?",
        ],
    },
    {
        "id": "allocation",
        "keywords": ["phân bổ", "50/30/20", "chia thu nhập", "hợp lý"],
        "reply": (
            "Với thu nhập trung bình khoảng {monthlyIncome}/tháng, mình gợi ý 50 – 30 – 20:\n\n"
            "• 50% nhu cầu thiết yếu: {needBudget}\n"
            "• 30% mong muốn: {wantBudget}\n"
            "• 20% tương lai: {futureBudget}\n\n"
            "Hiện tại bạn tiết kiệm {savingsRate} – {savingsComment}. "
            "Ưu tiên lấp đầy quỹ khẩn cấp trước, rồi tăng dần tỷ lệ đầu tư."
        ),
        "suggestions": [
            "Chi tiêu cố định của tôi có cao quá không?",
            "Tôi nên tăng tỷ lệ tiết kiệm thế nào?",
            "Mục tiêu nào nên ưu tiên trước?",
        ],
    },
    {
        "id": "income",
        "keywords": ["tăng thu nhập", "lương", "freelance", "thu nhập thêm", "kiếm thêm"],
        "reply": (
            "Thu nhập tháng này của bạn là {monthlyIncome}. Bạn có nhiều nguồn thu – đây là điểm mạnh.\n\n"
            "Để tăng thu nhập bền vững:\n"
            "1. Chuẩn hoá portfolio và tăng 10–15% giá cho khách hàng mới.\n"
            "2. Giữ 1–2 khách retainer thay vì dự án lẻ.\n"
            "3. Dành 5% thu nhập cho kỹ năng.\n\n"
            "Khi thu nhập tăng, hãy nâng mức tiết kiệm trước khi nâng chi tiêu."
        ),
        "suggestions": [
            "Tôi nên đầu tư vào kỹ năng gì?",
            "Phân bổ thu nhập thế nào là hợp lý?",
            "Tôi đang tiến độ mục tiêu thế nào?",
        ],
    },
]

FALLBACK = {
    "reply": (
        "Mình chưa chắc đã hiểu đúng câu hỏi, nhưng đây là bức tranh tài chính hiện tại:\n\n"
        "• Số dư: {balance}\n• Thu nhập tháng: {monthlyIncome}\n• Chi tiêu tháng: {monthlyExpense}\n"
        "• Tiết kiệm: {monthlyNet} ({savingsRate})\n• Có thể chi tiêu an toàn: {safeToSpend}\n\n"
        "Bạn có thể hỏi mình về chi tiêu, tiết kiệm, mục tiêu hoặc một món đồ cụ thể trước khi mua."
    ),
    "suggestions": [
        "Chi tiêu tháng này có gì bất thường?",
        "Làm sao để tiết kiệm 30% thu nhập?",
        "Tôi có nên mua iPhone 16 Pro Max?",
    ],
}


def _matches(message: str, keyword: str) -> bool:
    if re.fullmatch(r"[a-z0-9 ]+", keyword):
        return re.search(rf"(^|[^a-z0-9]){re.escape(keyword)}([^a-z0-9]|$)", message) is not None
    return keyword in message


def _values(db: Session, user: User) -> dict[str, str]:
    profile, _ = profile_out(db, user)
    transactions = db.scalars(select(Transaction).where(Transaction.user_id == user.id)).all()
    goals = db.scalars(select(Goal).where(Goal.user_id == user.id)).all()
    overview = build_overview(
        profile, int(profile.current_balance), transactions, goals, category_map(db)
    )
    settings = merged_settings(profile)
    average = get_average_monthly(transactions)

    active = sorted(
        [goal for goal in goals if goal_progress(goal) < 100],
        key=lambda goal: goal.deadline,
    )
    goal = overview["upcoming_goal"] or (active[0] if active else (goals[0] if goals else None))

    monthly_income = overview["monthly_income"] or int(profile.monthly_income)
    monthly_expense = overview["monthly_expense"]
    buffer_months = int(settings.get("safetyBufferMonths") or 0)
    safety_buffer = round((average["expense"] or monthly_income * 0.6) * buffer_months)
    savings_target = int(settings.get("savingsTargetPercent") or 0)
    savings_rate = overview["savings_rate"]
    top = overview["spending_by_category"][0] if overview["spending_by_category"] else None

    goal_months = months_until(goal.deadline) if goal else 0
    goal_need = goal_remaining(goal) if goal else 0
    months_needed = (
        max(1, -(-goal_need // max(int(goal.monthly_contribution), 1))) if goal else 0
    )
    if not goal:
        outlook = "chưa có mục tiêu nào đang hoạt động"
    elif months_needed <= goal_months:
        outlook = f"đang đúng tiến độ (cần khoảng {months_needed} tháng, còn {goal_months} tháng)"
    else:
        needed = -(-goal_need // max(goal_months, 1)) - int(goal.monthly_contribution)
        outlook = f"cần thêm khoảng {format_currency(max(0, needed))}/tháng để kịp hạn"

    return {
        "name": user.name,
        "balance": format_currency(overview["balance"]),
        "monthlyIncome": format_currency(monthly_income),
        "monthlyExpense": format_currency(monthly_expense),
        "monthlyNet": format_currency(overview["monthly_net"]),
        "savingsRate": format_percent(savings_rate),
        "savingsTarget": format_percent(savings_target),
        "savingsComment": (
            f"cao hơn mục tiêu {format_percent(savings_target)} – rất tốt"
            if savings_rate >= savings_target
            else f"thấp hơn mục tiêu {format_percent(savings_target)} một chút"
        ),
        "expenseRatio": format_percent((monthly_expense / monthly_income * 100) if monthly_income else 0),
        "topCategory": top["label"] if top else "Chưa có dữ liệu",
        "topCategoryAmount": format_currency(top["amount"] if top else 0),
        "topCategoryShare": format_percent(top["share"] if top else 0, 1),
        "savingSuggestion": format_currency(round(monthly_expense * 0.12)),
        "safetyBuffer": format_currency(safety_buffer),
        "bufMonths": str(buffer_months),
        "safeToSpend": format_currency(overview["safe_to_spend"]),
        "bufferStatus": (
            "đang bao phủ đầy đủ quỹ an toàn"
            if overview["balance"] >= safety_buffer
            else f"còn thiếu {format_currency(safety_buffer - overview['balance'])} so với quỹ an toàn"
        ),
        "goalName": goal.name if goal else "Chưa có mục tiêu",
        "goalSaved": format_currency(goal.saved_amount if goal else 0),
        "goalTarget": format_currency(goal.target_amount if goal else 0),
        "goalProgress": format_percent(goal_progress(goal) if goal else 0),
        "goalRemaining": format_currency(goal_need),
        "goalMonths": str(goal_months),
        "goalMonthly": format_currency(goal.monthly_contribution if goal else 0),
        "goalOutlook": outlook,
        "needBudget": format_currency(round(monthly_income * 0.5)),
        "wantBudget": format_currency(round(monthly_income * 0.3)),
        "futureBudget": format_currency(round(monthly_income * 0.2)),
    }


def _fill(template: str, values: dict[str, str]) -> str:
    return re.sub(r"\{(\w+)\}", lambda match: values.get(match.group(1), match.group(0)), template)


def build_reply(db: Session, user: User, message: str) -> tuple[str, list[str]]:
    values = _values(db, user)
    normalized = message.lower()
    for intent in INTENTS:
        if any(_matches(normalized, keyword) for keyword in intent["keywords"]):
            return _fill(intent["reply"], values), list(intent["suggestions"])
    return _fill(FALLBACK["reply"], values), list(FALLBACK["suggestions"])


def welcome(db: Session, user: User) -> tuple[str, list[str]]:
    profile, _ = profile_out(db, user)
    transactions = db.scalars(select(Transaction).where(Transaction.user_id == user.id)).all()
    goals = db.scalars(select(Goal).where(Goal.user_id == user.id)).all()
    overview = build_overview(
        profile, int(profile.current_balance), transactions, goals, category_map(db)
    )
    content = (
        f"Chào {user.name} 👋 Mình là FinPilot Coach. Mình đã đọc dữ liệu tài chính của bạn.\n\n"
        f"Tháng này bạn đã tiết kiệm {format_currency(overview['monthly_net'])} "
        f"({format_percent(overview['savings_rate'])}), và còn khoảng "
        f"{format_currency(overview['safe_to_spend'])} có thể chi tiêu an toàn.\n\n"
        "Bạn muốn mình phân tích điều gì trước?"
    )
    return content, STARTERS[:3]
