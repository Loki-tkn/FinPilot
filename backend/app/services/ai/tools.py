"""Gemini function-calling tools.

The model can only ask for these read-only computations; every number is
produced by backend services from the authenticated user's rows. No raw SQL,
no user IDs and no free-form database access is exposed.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import Goal, Product, Transaction, User
from app.services.finance.calculations import (
    build_overview,
    get_cashflow_series,
    get_category_spending,
    goal_progress,
    goal_projection,
    goal_remaining,
    merged_settings,
    month_key,
)
from app.services.finance.serializers import category_map, profile_out
from app.services.purchase.engine import assess_purchase

TOOL_DECLARATIONS: list[dict[str, Any]] = [
    {
        "name": "get_finance_overview",
        "description": "Tổng quan tài chính tháng hiện tại: số dư, thu nhập, chi tiêu, tỷ lệ tiết kiệm, quỹ an toàn và số tiền có thể chi an toàn.",
        "parameters": {"type": "OBJECT", "properties": {}},
    },
    {
        "name": "get_spending_summary",
        "description": "Tổng hợp chi tiêu theo danh mục của một tháng (mặc định tháng hiện tại).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "month": {
                    "type": "STRING",
                    "description": "Tháng dạng YYYY-MM. Bỏ trống để lấy tháng hiện tại.",
                }
            },
        },
    },
    {
        "name": "get_cashflow",
        "description": "Dòng tiền thu/chi ròng của các tháng gần nhất.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "months": {"type": "INTEGER", "description": "Số tháng, 3-12."}
            },
        },
    },
    {
        "name": "get_goals",
        "description": "Danh sách mục tiêu tiết kiệm kèm tiến độ, số còn thiếu và dự báo tháng hoàn thành.",
        "parameters": {"type": "OBJECT", "properties": {}},
    },
    {
        "name": "get_recent_transactions",
        "description": "Các giao dịch gần nhất (chỉ tiêu đề, số tiền, loại, danh mục, ngày).",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "limit": {"type": "INTEGER", "description": "Số giao dịch, tối đa 10."}
            },
        },
    },
    {
        "name": "simulate_purchase",
        "description": "Mô phỏng một quyết định mua: BUY/WAIT/AVOID, điểm an toàn, ảnh hưởng mục tiêu và số dư còn lại. Luôn dùng công cụ này trước khi khuyên mua.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "product_name": {
                    "type": "STRING",
                    "description": "Tên sản phẩm người dùng đang cân nhắc.",
                },
                "price": {
                    "type": "INTEGER",
                    "description": "Giá sản phẩm bằng VND.",
                },
                "intent": {
                    "type": "STRING",
                    "description": "need nếu thiết yếu, want nếu là mong muốn.",
                },
            },
            "required": ["price"],
        },
    },
]


def _transactions(db: Session, user: User) -> list[Transaction]:
    return list(
        db.scalars(select(Transaction).where(Transaction.user_id == user.id)).all()
    )


def _goals(db: Session, user: User) -> list[Goal]:
    return list(db.scalars(select(Goal).where(Goal.user_id == user.id)).all())


def _overview(db: Session, user: User, profile: Any) -> dict[str, Any]:
    return build_overview(
        profile,
        int(profile.current_balance),
        _transactions(db, user),
        _goals(db, user),
        category_map(db),
    )


def _tool_overview(db: Session, user: User, _: dict[str, Any]) -> dict[str, Any]:
    profile, _model = profile_out(db, user)
    overview = _overview(db, user, profile)
    upcoming = overview["upcoming_goal"]
    return {
        "balance": overview["balance"],
        "monthlyIncome": overview["monthly_income"],
        "monthlyExpense": overview["monthly_expense"],
        "monthlyNet": overview["monthly_net"],
        "savingsRatePercent": round(overview["savings_rate"], 1),
        "safeToSpend": overview["safe_to_spend"],
        "safetyBufferMonths": merged_settings(profile).get("safetyBufferMonths"),
        "upcomingGoal": (
            {"name": upcoming.name, "progressPercent": goal_progress(upcoming)}
            if upcoming
            else None
        ),
    }


def _tool_spending(db: Session, user: User, args: dict[str, Any]) -> dict[str, Any]:
    key = str(args.get("month") or month_key(dt.date.today()))
    try:
        dt.datetime.strptime(key, "%Y-%m")
    except ValueError as exc:
        raise AppError("Tháng phải có định dạng YYYY-MM.", 422) from exc
    rows = get_category_spending(_transactions(db, user), key, category_map(db))
    total = sum(row["amount"] for row in rows)
    return {
        "month": key,
        "totalExpense": total,
        "topCategories": [
            {
                "label": row["label"],
                "amount": row["amount"],
                "sharePercent": round(row["share"], 1),
            }
            for row in rows[:5]
        ],
    }


def _tool_cashflow(db: Session, user: User, args: dict[str, Any]) -> dict[str, Any]:
    months = min(12, max(3, int(args.get("months") or 6)))
    return {"months": get_cashflow_series(_transactions(db, user), months)}


def _tool_goals(db: Session, user: User, _: dict[str, Any]) -> dict[str, Any]:
    goals = _goals(db, user)
    return {
        "goals": [
            {
                **goal_projection(goal),
                "name": goal.name,
                "targetAmount": int(goal.target_amount),
                "savedAmount": int(goal.saved_amount),
                "monthlyContribution": int(goal.monthly_contribution),
            }
            for goal in goals
        ]
    }


def _tool_recent_transactions(db: Session, user: User, args: dict[str, Any]) -> dict[str, Any]:
    limit = min(10, max(1, int(args.get("limit") or 5)))
    rows = db.scalars(
        select(Transaction)
        .where(Transaction.user_id == user.id)
        .order_by(Transaction.date.desc(), Transaction.created_at.desc())
        .limit(limit)
    ).all()
    return {
        "transactions": [
            {
                "date": row.date.isoformat(),
                "title": row.title,
                "amount": int(row.amount),
                "type": row.type,
                "category": row.category_id,
            }
            for row in rows
        ]
    }


def _resolve_product(db: Session, name: str | None, intent: str | None) -> dict[str, Any]:
    if name:
        needle = f"%{name.strip().lower()}%"
        product = db.scalar(select(Product).where(Product.name.ilike(needle)).limit(1))
        if product:
            return {
                "id": product.id,
                "name": product.name,
                "intent": product.intent,
                "lifespan_months": product.lifespan_months,
            }
    return {
        "id": None,
        "name": name or "Sản phẩm đang cân nhắc",
        "intent": "need" if intent == "need" else "want",
        "lifespan_months": 36,
    }


def _tool_simulate(db: Session, user: User, args: dict[str, Any]) -> dict[str, Any]:
    try:
        price = int(args.get("price") or 0)
    except (TypeError, ValueError) as exc:
        raise AppError("Giá sản phẩm không hợp lệ.", 422) from exc
    if price <= 0:
        raise AppError("Cần giá sản phẩm để mô phỏng.", 422)

    profile, _model = profile_out(db, user)
    product = _resolve_product(db, args.get("product_name"), args.get("intent"))
    assessment = assess_purchase(
        product=product,
        price=price,
        monthly_income=int(profile.monthly_income),
        settings=dict(profile.settings or {}),
        balance=int(profile.current_balance),
        transactions=_transactions(db, user),
        goals=_goals(db, user),
    )
    return {
        "productName": product["name"],
        "price": price,
        "decision": assessment["decision"],
        "score": assessment["score"],
        "headline": assessment["headline"],
        "summary": assessment["summary"],
        "waitMonths": assessment["wait_months"],
        "remainingAfter": assessment["affordability"]["remaining_after"],
        "safetyBuffer": assessment["affordability"]["safety_buffer"],
        "goalImpacts": assessment["goal_impacts"],
        "reasons": [reason["text"] for reason in assessment["reasons"]],
    }


TOOL_HANDLERS = {
    "get_finance_overview": _tool_overview,
    "get_spending_summary": _tool_spending,
    "get_cashflow": _tool_cashflow,
    "get_goals": _tool_goals,
    "get_recent_transactions": _tool_recent_transactions,
    "simulate_purchase": _tool_simulate,
}


def execute_tool(name: str, args: dict[str, Any], db: Session, user: User) -> dict[str, Any]:
    handler = TOOL_HANDLERS.get(name)
    if not handler:
        return {"error": f"unknown_tool:{name}"}
    try:
        return handler(db, user, args or {})
    except AppError as exc:
        return {"error": exc.message}
    except Exception as exc:  # noqa: BLE001 - never leak internals to the model
        return {"error": f"tool_failed:{exc.__class__.__name__}"}
