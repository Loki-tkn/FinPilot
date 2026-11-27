"""Pure finance math – a Python port of ``lib/finance.ts``.

All functions take plain dicts/ORM objects exposing snake_case attributes so they
can be reused by API routes, the purchase engine and AI tools.
"""

from __future__ import annotations

import datetime as dt
import math
from collections.abc import Iterable, Sequence
from typing import Any

DEFAULT_SETTINGS: dict[str, Any] = {
    "safetyBufferMonths": 3,
    "savingsTargetPercent": 30,
    "notifyBudgetAlerts": True,
    "notifyWeeklyDigest": True,
    "notifyGoalMilestones": False,
    "hiddenBalance": False,
}

CATEGORY_FALLBACK = {"label": "Khác", "color": "#94a3b8", "icon": "CircleEllipsis"}


def jround(value: float) -> int:
    """JavaScript-style ``Math.round`` (half away from zero)."""
    if value >= 0:
        return int(math.floor(value + 0.5))
    return -int(math.floor(-value + 0.5))


def _get(item: Any, key: str, default: Any = None) -> Any:
    if isinstance(item, dict):
        return item.get(key, default)
    return getattr(item, key, default)


def month_key(value: dt.date | dt.datetime | str) -> str:
    if isinstance(value, str):
        value = dt.date.fromisoformat(value[:10])
    return f"{value.year}-{value.month:02d}"


def month_keys_back(count: int, today: dt.date | None = None) -> list[str]:
    today = today or dt.date.today()
    keys: list[str] = []
    year, month = today.year, today.month
    for offset in range(count - 1, -1, -1):
        m = month - offset
        y = year
        while m <= 0:
            m += 12
            y -= 1
        keys.append(f"{y}-{m:02d}")
    return keys


def transaction_date(transaction: Any) -> dt.date:
    value = _get(transaction, "date")
    if isinstance(value, str):
        return dt.date.fromisoformat(value[:10])
    return value


def in_month(transactions: Iterable[Any], key: str) -> list[Any]:
    return [txn for txn in transactions if month_key(transaction_date(txn)) == key]


def sum_by_type(transactions: Iterable[Any]) -> dict[str, int]:
    income = expense = 0
    for txn in transactions:
        if _get(txn, "type") == "income":
            income += int(_get(txn, "amount") or 0)
        else:
            expense += int(_get(txn, "amount") or 0)
    return {"income": income, "expense": expense}


def get_cashflow_series(transactions: Sequence[Any], months: int = 6) -> list[dict[str, Any]]:
    series: list[dict[str, Any]] = []
    for key in month_keys_back(months):
        totals = sum_by_type(in_month(transactions, key))
        year, month = key.split("-")
        series.append(
            {
                "month": key,
                "label": f"T{int(month)}/{year[2:]}",
                "income": totals["income"],
                "expense": totals["expense"],
                "net": totals["income"] - totals["expense"],
            }
        )
    return series


def get_category_spending(
    transactions: Sequence[Any],
    key: str,
    categories: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    categories = categories or {}
    month_transactions = [txn for txn in in_month(transactions, key) if _get(txn, "type") == "expense"]
    total = sum(int(_get(txn, "amount") or 0) for txn in month_transactions)

    totals: dict[str, int] = {}
    for txn in month_transactions:
        category_id = str(_get(txn, "category_id") or _get(txn, "category") or "other")
        totals[category_id] = totals.get(category_id, 0) + int(_get(txn, "amount") or 0)

    rows: list[dict[str, Any]] = []
    for category_id, amount in totals.items():
        meta = categories.get(category_id)
        label = _get(meta, "label", CATEGORY_FALLBACK["label"])
        color = _get(meta, "color", CATEGORY_FALLBACK["color"])
        icon = _get(meta, "icon", CATEGORY_FALLBACK["icon"])
        rows.append(
            {
                "category": category_id,
                "label": label,
                "amount": amount,
                "color": color,
                "icon": icon,
                "share": (amount / total * 100) if total else 0.0,
            }
        )
    rows.sort(key=lambda row: row["amount"], reverse=True)
    return rows


def get_average_monthly(transactions: Sequence[Any], months: int = 3) -> dict[str, int]:
    income = expense = 0
    for key in month_keys_back(months):
        totals = sum_by_type(in_month(transactions, key))
        income += totals["income"]
        expense += totals["expense"]
    return {
        "income": jround(income / months),
        "expense": jround(expense / months),
        "net": jround((income - expense) / months),
    }


def goal_progress(goal: Any) -> int:
    target = int(_get(goal, "target_amount") or 0)
    if not target:
        return 0
    saved = int(_get(goal, "saved_amount") or 0)
    return min(100, jround(saved / target * 100))


def goal_remaining(goal: Any) -> int:
    target = int(_get(goal, "target_amount") or 0)
    saved = int(_get(goal, "saved_amount") or 0)
    return max(0, target - saved)


def total_goal_contributions(goals: Iterable[Any]) -> int:
    return sum(int(_get(goal, "monthly_contribution") or 0) for goal in goals)


def merged_settings(profile: Any) -> dict[str, Any]:
    raw = _get(profile, "settings") or {}
    if not isinstance(raw, dict):
        raw = {}
    merged = dict(DEFAULT_SETTINGS)
    merged.update({key: value for key, value in raw.items() if value is not None})
    return merged


def _change_percent(now: int, before: int) -> float:
    if before == 0:
        return 100.0 if now > 0 else 0.0
    return (now - before) / before * 100


def build_overview(
    profile: Any,
    balance: int,
    transactions: Sequence[Any],
    goals: Sequence[Any],
    categories: dict[str, Any] | None = None,
) -> dict[str, Any]:
    current_key = month_key(dt.date.today())
    previous_key = month_keys_back(2)[0]

    current = sum_by_type(in_month(transactions, current_key))
    previous = sum_by_type(in_month(transactions, previous_key))
    monthly_net = current["income"] - current["expense"]
    average = get_average_monthly(transactions)

    profile_settings = merged_settings(profile)
    buffer_months = float(profile_settings.get("safetyBufferMonths") or 0)
    safety_buffer = average["expense"] * buffer_months
    active_goals = [goal for goal in goals if goal_progress(goal) < 100]
    goal_commitments = total_goal_contributions(active_goals)
    safe_to_spend = max(0, jround(balance - safety_buffer - goal_commitments))

    upcoming = None
    if active_goals:
        upcoming = min(active_goals, key=lambda goal: _get(goal, "deadline"))

    return {
        "balance": balance,
        "monthly_income": current["income"],
        "monthly_expense": current["expense"],
        "monthly_net": monthly_net,
        "savings_rate": (monthly_net / current["income"] * 100) if current["income"] else 0.0,
        "income_change_percent": _change_percent(current["income"], previous["income"]),
        "expense_change_percent": _change_percent(current["expense"], previous["expense"]),
        "cashflow": get_cashflow_series(transactions),
        "spending_by_category": get_category_spending(transactions, current_key, categories),
        "goal_total_saved": sum(int(_get(goal, "saved_amount") or 0) for goal in goals),
        "goal_total_target": sum(int(_get(goal, "target_amount") or 0) for goal in goals),
        "active_goals": len(active_goals),
        "upcoming_goal": upcoming,
        "safe_to_spend": safe_to_spend,
    }


def months_until(deadline: dt.date, today: dt.date | None = None) -> int:
    today = today or dt.date.today()
    months = (deadline.year - today.year) * 12 + (deadline.month - today.month)
    return max(months, 0)


def goal_projection(goal: Any, today: dt.date | None = None) -> dict[str, Any]:
    remaining = goal_remaining(goal)
    deadline = _get(goal, "deadline")
    months_left = months_until(deadline, today)
    contribution = int(_get(goal, "monthly_contribution") or 0)
    months_to_complete = 0 if remaining == 0 else (math.ceil(remaining / contribution) if contribution > 0 else None)
    needed_per_month = math.ceil(remaining / months_left) if months_left > 0 else remaining
    return {
        "goal_id": str(_get(goal, "id")),
        "percent": float(goal_progress(goal)),
        "remaining": remaining,
        "months_to_complete": months_to_complete,
        "months_left": months_left,
        "on_track": months_to_complete is not None and months_to_complete <= months_left,
        "needed_per_month": needed_per_month,
    }
