"""Deterministic purchase decision engine – a Python port of
``lib/purchase-engine.ts``.

The engine is pure: it never touches the database, so the same math powers the
REST API and the AI coach's ``simulate_purchase`` tool.
"""

from __future__ import annotations

import datetime as dt
import math
from collections.abc import Sequence
from typing import Any

from app.services.finance.calculations import (
    get_average_monthly,
    goal_progress,
    jround,
    merged_settings,
    month_key,
    transaction_date,
)


def format_currency(value: float | int) -> str:
    rounded = jround(float(value))
    return f"{rounded:,}".replace(",", ".") + " ₫"


def format_percent(value: float, digits: int = 0) -> str:
    return f"{value:.{digits}f}".replace(".", ",") + "%"


def clamp(value: float, low: float, high: float) -> float:
    return min(high, max(low, value))


def _projection_months(count: int = 6) -> list[str]:
    today = dt.date.today()
    return [f"T{(today.month + index) % 12 or 12}" for index in range(1, count + 1)]


def _goal_impacts(price: int, goals: Sequence[Any]) -> list[dict[str, Any]]:
    impacts = []
    for goal in goals:
        contribution = int(getattr(goal, "monthly_contribution", 0) or 0)
        if contribution <= 0 or goal_progress(goal) >= 100:
            continue
        impacts.append(
            {
                "goal_id": goal.id,
                "goal_name": goal.name,
                "delay_months": max(1, jround(price / contribution)),
                "color": goal.color,
            }
        )
    impacts.sort(key=lambda item: item["delay_months"], reverse=True)
    return impacts[:3]


def _has_data(transactions: Sequence[Any], monthly_income: int) -> bool:
    average = get_average_monthly(transactions)
    return monthly_income > 0 or average["income"] > 0 or average["expense"] > 0


def assess_purchase(
    *,
    product: dict[str, Any],
    price: int,
    monthly_income: int,
    settings: dict[str, Any],
    balance: int,
    transactions: Sequence[Any],
    goals: Sequence[Any],
) -> dict[str, Any]:
    price = int(price)
    balance = int(balance)
    average = get_average_monthly(transactions)
    effective_income = max(average["income"], int(monthly_income))
    monthly_expense = average["expense"] or jround(int(monthly_income) * 0.6)
    monthly_savings = max(500_000, effective_income - monthly_expense)

    buffer_months = int(merged_settings({"settings": settings}).get("safetyBufferMonths") or 0)
    safety_buffer = jround(monthly_expense * buffer_months)
    remaining_after = balance - price
    shortfall = max(0, safety_buffer - remaining_after)
    percent_of_balance = (price / balance * 100) if balance else 100.0
    percent_of_income = (price / effective_income * 100) if effective_income else 100.0
    price_to_income = (price / effective_income) if effective_income else 99.0

    goal_impacts = _goal_impacts(price, goals)
    max_delay = goal_impacts[0]["delay_months"] if goal_impacts else 0
    intent = product.get("intent", "want")
    lifespan = max(1, int(product.get("lifespan_months") or 36))

    affordability = {
        "price": price,
        "balance": balance,
        "remaining_after": remaining_after,
        "safety_buffer": safety_buffer,
        "shortfall": shortfall,
        "percent_of_balance": percent_of_balance,
        "percent_of_income": percent_of_income,
        "monthly_savings": monthly_savings,
        "months_to_save": max(1, math.ceil(price / monthly_savings)),
    }

    if not _has_data(transactions, monthly_income):
        return {
            "decision": "INSUFFICIENT_DATA",
            "score": 0,
            "headline": "Chưa đủ dữ liệu để kết luận",
            "summary": (
                "FinPilot cần ít nhất vài giao dịch hoặc thu nhập hàng tháng để tính quỹ an toàn "
                "và điểm an toàn. Hãy thêm giao dịch hoặc cập nhật thu nhập trong Cài đặt."
            ),
            "reasons": [
                {
                    "tone": "neutral",
                    "text": "Chưa có giao dịch nào trong 3 tháng gần nhất và thu nhập hàng tháng đang là 0.",
                },
                {
                    "tone": "neutral",
                    "text": "Mọi phép tính BUY / WAIT / AVOID đều dựa trên thu nhập và chi tiêu trung bình của bạn.",
                },
            ],
            "affordability": affordability,
            "goal_impacts": goal_impacts,
            "projection": [
                {"month": label, "buy_now": 0, "wait": 0}
                for label in _projection_months(6)
            ],
            "wait_months": 0,
        }

    score = 100.0
    score -= min(40, price_to_income * 25)
    if remaining_after < 0:
        score -= 55
    elif remaining_after < safety_buffer * 0.5:
        score -= 30
    elif remaining_after < safety_buffer:
        score -= 18
    elif remaining_after < safety_buffer * 1.3:
        score -= 8
    score += 6 if intent == "need" else -4
    score -= min(8, max_delay * 0.8)
    score = jround(clamp(score, 8, 97))

    if price > balance or remaining_after < 0:
        decision = "AVOID"
    elif score < 45:
        decision = "AVOID"
    elif score < 68:
        decision = "WAIT"
    else:
        decision = "BUY"

    if decision == "WAIT" and price_to_income > 2:
        decision = "AVOID"
    if decision == "BUY" and remaining_after < safety_buffer * 0.9:
        decision = "WAIT"

    wait_months = (
        0
        if decision == "BUY"
        else int(
            clamp(
                math.ceil(
                    (max(0, price - balance) if decision == "AVOID" else shortfall)
                    / monthly_savings
                )
                or 1,
                1,
                24,
            )
        )
    )

    reasons: list[dict[str, str]] = []
    if remaining_after < 0:
        reasons.append(
            {
                "tone": "negative",
                "text": f"Số dư hiện tại {format_currency(balance)} không đủ cho món đồ {format_currency(price)}.",
            }
        )
    elif remaining_after < safety_buffer:
        reasons.append(
            {
                "tone": "negative",
                "text": (
                    f"Sau khi mua, số dư còn {format_currency(remaining_after)} – thấp hơn quỹ an toàn "
                    f"{format_currency(safety_buffer)} ({buffer_months} tháng chi phí)."
                ),
            }
        )
    else:
        reasons.append(
            {
                "tone": "positive",
                "text": (
                    f"Sau khi mua vẫn còn {format_currency(remaining_after)}, cao hơn quỹ an toàn "
                    f"{format_currency(safety_buffer)}."
                ),
            }
        )

    reasons.append(
        {
            "tone": "negative" if percent_of_income > 100 else "neutral",
            "text": (
                f"Giá trị món đồ bằng {format_percent(percent_of_income)} thu nhập trung bình tháng "
                f"({format_currency(effective_income)})."
            ),
        }
    )

    if intent == "need":
        reasons.append(
            {
                "tone": "positive",
                "text": "Đây là nhu cầu thiết yếu, ưu tiên cao hơn các khoản mua sắm giải trí.",
            }
        )
    else:
        reasons.append(
            {
                "tone": "neutral",
                "text": (
                    f'Đây là khoản "mong muốn". Chi phí sở hữu khoảng '
                    f"{format_currency(jround(price / lifespan))}/tháng trong {lifespan} tháng sử dụng."
                ),
            }
        )

    if goal_impacts:
        reasons.append(
            {
                "tone": "negative" if max_delay >= 6 else "neutral",
                "text": (
                    f'Nếu mua, mục tiêu "{goal_impacts[0]["goal_name"]}" có thể chậm khoảng '
                    f"{max_delay} tháng với mức góp hiện tại."
                ),
            }
        )

    reasons.append(
        {
            "tone": "neutral",
            "text": (
                f"Bạn đang tiết kiệm khoảng {format_currency(monthly_savings)}/tháng, tức "
                f"{max(1, math.ceil(price / monthly_savings))} tháng thu nhập ròng cho món đồ này."
            ),
        }
    )

    headline = {"BUY": "Có thể mua ngay", "WAIT": "Nên chờ thêm", "AVOID": "Chưa nên mua"}[decision]
    if decision == "BUY":
        summary = (
            f"Khoản mua này vẫn giữ được quỹ an toàn {buffer_months} tháng. Hãy thanh toán bằng tiền mặt "
            "và trích lại khoản tiết kiệm ngay trong tháng."
        )
    elif decision == "WAIT":
        summary = (
            f"Bạn đủ khả năng chi trả nhưng nên chờ khoảng {wait_months} tháng để quỹ an toàn không bị "
            "ảnh hưởng. Nếu mua ngay, hãy bù lại quỹ trong 2–3 tháng tới."
        )
    else:
        summary = (
            "Món đồ này vượt quá vùng an toàn tài chính hiện tại. Hãy tăng thu nhập hoặc tiết kiệm thêm "
            f"{format_currency(max(0, price - balance))} trước khi quyết định."
        )

    projection = []
    for index, label in enumerate(_projection_months(6), start=1):
        projection.append(
            {
                "month": label,
                "buy_now": jround(remaining_after + monthly_savings * index),
                "wait": jround(
                    balance
                    + monthly_savings * index
                    - (price if index >= max(wait_months, 1) else 0)
                ),
            }
        )

    return {
        "decision": decision,
        "score": score,
        "headline": headline,
        "summary": summary,
        "reasons": reasons,
        "affordability": affordability,
        "goal_impacts": goal_impacts,
        "projection": projection,
        "wait_months": wait_months,
    }


def decision_label(decision: str) -> str:
    return {
        "BUY": "Có thể mua ngay",
        "WAIT": "Nên chờ thêm",
        "AVOID": "Chưa nên mua",
        "INSUFFICIENT_DATA": "Chưa đủ dữ liệu",
    }.get(decision, decision)


def transaction_month(transaction: Any) -> str:
    return month_key(transaction_date(transaction))
