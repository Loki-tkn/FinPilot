"""Gemini function-calling tools with structured Evidence emission.

Every tool is strictly read-only, scoped by authenticated user, anonymizes
transaction titles/notes before sending to external LLMs, and returns
``{"result": ..., "evidence": [...]}`` so every number is traceable.
"""

from __future__ import annotations

import datetime as dt
import json
import math
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.methodology.v1 import param_value
from app.models import Goal, Product, Transaction, User
from app.schemas.evidence import ConfidenceLevel, Evidence, SourceRef
from app.services.ai.anonymizer import anonymize_text
from app.services.ai.evidence import make_error_evidence, make_evidence
from app.services.finance.analytics import (
    bootstrap_cashflow_projection,
    compute_data_quality,
    detect_anomalies_and_recurring,
)
from app.services.finance.calculations import (
    build_overview,
    get_average_monthly,
    get_cashflow_series,
    get_category_spending,
    goal_progress,
    goal_projection,
    goal_remaining,
    in_month,
    jround,
    merged_settings,
    month_key,
    months_until,
    total_goal_contributions,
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
        "description": "Dòng tiền thu/chi ròng của các tháng gần nhất và dự báo khoảng P10/P50/P90 nếu đủ dữ liệu.",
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
        "description": "Các giao dịch gần nhất (tiêu đề đã ẩn danh PII, số tiền, loại, danh mục, ngày).",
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
    {
        "name": "get_financial_insights",
        "description": "Kiểm tra chất lượng dữ liệu, giao dịch bất thường, khoản chi định kỳ và kịch bản 6-12 tháng.",
        "parameters": {"type": "OBJECT", "properties": {}},
    },
]


def _transactions(db: Session, user: User) -> list[Transaction]:
    return list(
        db.scalars(select(Transaction).where(Transaction.user_id == user.id)).all()
    )


def _goals(db: Session, user: User) -> list[Goal]:
    return list(db.scalars(select(Goal).where(Goal.user_id == user.id)).all())


def _txn_sources(txns: list[Transaction], limit: int = 20) -> list[SourceRef]:
    return [
        SourceRef(type="transaction", id=t.id, label=anonymize_text(t.title))
        for t in txns[:limit]
    ]


def _confidence_for(txns: list[Transaction], monthly_income: int, settings_dict: dict[str, Any]) -> tuple[ConfidenceLevel, list[str]]:
    dq = compute_data_quality(txns, monthly_income, settings_dict)
    assumptions = list(dq["todo_list"]) if dq["todo_list"] else ["Dữ liệu lịch sử đạt độ tin cậy tốt."]
    return dq["confidence"], assumptions


def _tool_overview(db: Session, user: User, _: dict[str, Any]) -> tuple[dict[str, Any], list[Evidence]]:
    profile, _model = profile_out(db, user)
    txns = _transactions(db, user)
    goals = _goals(db, user)
    overview = build_overview(
        profile,
        int(profile.current_balance),
        txns,
        goals,
        category_map(db),
    )
    settings_dict = merged_settings(profile)
    average = get_average_monthly(txns)
    today_iso = dt.date.today().isoformat()
    current_key = month_key(dt.date.today())
    month_txns = in_month(txns, current_key)
    income_txns = [t for t in month_txns if t.type == "income"]
    expense_txns = [t for t in month_txns if t.type == "expense"]

    monthly_income = overview["monthly_income"]
    declared_income = int(profile.monthly_income)
    effective_income = monthly_income or declared_income
    monthly_expense = overview["monthly_expense"]
    monthly_net = overview["monthly_net"]
    balance = overview["balance"]
    buf_months = int(settings_dict.get("safetyBufferMonths") or param_value("default_safety_buffer_months"))
    savings_target = int(settings_dict.get("savingsTargetPercent") or param_value("savings_rate_strong_threshold"))
    fallback_ratio = float(param_value("fallback_expense_to_income_ratio"))
    avg_expense = average["expense"] or jround(declared_income * fallback_ratio)
    safety_buffer = jround(avg_expense * buf_months)
    active_goals = [g for g in goals if goal_progress(g) < 100]
    goal_commitments = total_goal_contributions(active_goals)
    emergency_months = round(balance / avg_expense, 1) if avg_expense > 0 else 0.0
    conf, dq_assumptions = _confidence_for(txns, declared_income, settings_dict)
    profile_src = [SourceRef(type="profile", id=user.id, label="Hồ sơ tài chính")]

    upcoming = overview["upcoming_goal"]
    ev_list: list[Evidence] = [
        make_evidence(
            tool="get_finance_overview",
            kind="metric",
            claim_key="balance",
            label="Số dư khả dụng hiện tại",
            value=balance,
            unit="VND",
            formula="profile.current_balance",
            inputs={"balance": balance},
            sources=profile_src,
            as_of=today_iso,
            confidence="high",
        ),
        make_evidence(
            tool="get_finance_overview",
            kind="metric",
            claim_key="monthly_income",
            label="Thu nhập tháng hiện tại",
            value=effective_income,
            unit="VND",
            formula="sum(income_transactions in current_month) or profile.monthly_income",
            inputs={"month_income_txns": monthly_income, "declared_income": declared_income},
            sources=_txn_sources(income_txns) or profile_src,
            as_of=today_iso,
            assumptions=dq_assumptions if monthly_income > 0 else ["Chưa có giao dịch thu nhập tháng này, dùng thu nhập khai báo."],
            confidence=conf if monthly_income > 0 else "medium",
        ),
        make_evidence(
            tool="get_finance_overview",
            kind="metric",
            claim_key="monthly_expense",
            label="Chi tiêu tháng hiện tại",
            value=monthly_expense,
            unit="VND",
            formula="sum(expense_transactions in current_month)",
            inputs={"expense_count": len(expense_txns), "month": current_key},
            sources=_txn_sources(expense_txns) or profile_src,
            as_of=today_iso,
            assumptions=dq_assumptions,
            confidence=conf,
        ),
        make_evidence(
            tool="get_finance_overview",
            kind="metric",
            claim_key="monthly_net",
            label="Tiết kiệm ròng tháng hiện tại",
            value=monthly_net,
            unit="VND",
            formula="monthly_income - monthly_expense",
            inputs={"monthly_income": monthly_income, "monthly_expense": monthly_expense},
            sources=_txn_sources(month_txns) or profile_src,
            as_of=today_iso,
            assumptions=dq_assumptions,
            confidence=conf,
        ),
        make_evidence(
            tool="get_finance_overview",
            kind="metric",
            claim_key="savings_rate_percent",
            label="Tỷ lệ tiết kiệm tháng hiện tại",
            value=round(overview["savings_rate"], 1),
            unit="percent",
            formula="(monthly_net / monthly_income) * 100",
            inputs={"monthly_net": monthly_net, "monthly_income": monthly_income},
            sources=_txn_sources(month_txns) or profile_src,
            as_of=today_iso,
            assumptions=dq_assumptions,
            confidence=conf,
        ),
        make_evidence(
            tool="get_finance_overview",
            kind="rule",
            claim_key="savings_target_percent",
            label="Mục tiêu tỷ lệ tiết kiệm cá nhân",
            value=savings_target,
            unit="percent",
            formula="profile.settings.savingsTargetPercent",
            inputs={"savings_target_percent": savings_target},
            sources=profile_src,
            as_of=today_iso,
            confidence="high",
        ),
        make_evidence(
            tool="get_finance_overview",
            kind="metric",
            claim_key="safety_buffer",
            label="Quỹ an toàn khuyến nghị",
            value=safety_buffer,
            unit="VND",
            formula="avg_monthly_expense(3m) * safety_buffer_months",
            inputs={"avg_monthly_expense_3m": avg_expense, "safety_buffer_months": buf_months},
            sources=_txn_sources(txns, 10) or profile_src,
            as_of=today_iso,
            assumptions=dq_assumptions,
            confidence=conf,
        ),
        make_evidence(
            tool="get_finance_overview",
            kind="rule",
            claim_key="safety_buffer_months",
            label="Số tháng quỹ an toàn cấu hình",
            value=buf_months,
            unit="month",
            formula="profile.settings.safetyBufferMonths",
            inputs={"safety_buffer_months": buf_months},
            sources=profile_src,
            as_of=today_iso,
            confidence="high",
        ),
        make_evidence(
            tool="get_finance_overview",
            kind="metric",
            claim_key="emergency_fund_months",
            label="Số tháng chi phí quỹ hiện tại bao phủ",
            value=emergency_months,
            unit="month",
            formula="balance / avg_monthly_expense(3m)",
            inputs={"balance": balance, "avg_monthly_expense_3m": avg_expense},
            sources=profile_src,
            as_of=today_iso,
            assumptions=dq_assumptions,
            confidence=conf,
        ),
        make_evidence(
            tool="get_finance_overview",
            kind="metric",
            claim_key="safe_to_spend",
            label="Số tiền có thể chi tiêu an toàn",
            value=overview["safe_to_spend"],
            unit="VND",
            formula="max(0, balance - safety_buffer - active_goal_commitments)",
            inputs={
                "balance": balance,
                "safety_buffer": safety_buffer,
                "active_goal_commitments": goal_commitments,
            },
            sources=profile_src + [SourceRef(type="goal", id=g.id, label=g.name) for g in active_goals[:5]],
            as_of=today_iso,
            assumptions=dq_assumptions,
            confidence=conf,
        ),
    ]

    if upcoming:
        ev_list.append(
            make_evidence(
                tool="get_finance_overview",
                kind="metric",
                claim_key="upcoming_goal_progress",
                label=f"Tiến độ mục tiêu gần nhất ({upcoming.name})",
                value=goal_progress(upcoming),
                unit="percent",
                formula="(saved_amount / target_amount) * 100",
                inputs={"saved_amount": int(upcoming.saved_amount), "target_amount": int(upcoming.target_amount)},
                sources=[SourceRef(type="goal", id=upcoming.id, label=upcoming.name)],
                as_of=today_iso,
                confidence="high",
            )
        )

    result = {
        "balance": balance,
        "monthlyIncome": effective_income,
        "monthlyExpense": monthly_expense,
        "monthlyNet": monthly_net,
        "savingsRatePercent": round(overview["savings_rate"], 1),
        "savingsTargetPercent": savings_target,
        "safeToSpend": overview["safe_to_spend"],
        "safetyBuffer": safety_buffer,
        "safetyBufferMonths": buf_months,
        "emergencyFundMonths": emergency_months,
        "upcomingGoal": (
            {"name": upcoming.name, "progressPercent": goal_progress(upcoming)}
            if upcoming
            else None
        ),
    }
    return result, ev_list


def _tool_spending(db: Session, user: User, args: dict[str, Any]) -> tuple[dict[str, Any], list[Evidence]]:
    key = str(args.get("month") or month_key(dt.date.today()))
    try:
        dt.datetime.strptime(key, "%Y-%m")
    except ValueError as exc:
        raise AppError("Tháng phải có định dạng YYYY-MM.", 422) from exc

    txns = _transactions(db, user)
    profile, _ = profile_out(db, user)
    settings_dict = merged_settings(profile)
    conf, dq_assumptions = _confidence_for(txns, int(profile.monthly_income), settings_dict)

    month_expenses = [t for t in in_month(txns, key) if t.type == "expense"]
    rows = get_category_spending(txns, key, category_map(db))
    total = sum(row["amount"] for row in rows)
    today_iso = dt.date.today().isoformat()

    ev_list: list[Evidence] = [
        make_evidence(
            tool="get_spending_summary",
            kind="metric",
            claim_key="spending_month_total",
            label=f"Tổng chi tiêu tháng {key}",
            value=total,
            unit="VND",
            formula="sum(expense_transactions in month)",
            inputs={"month": key, "transaction_count": len(month_expenses)},
            sources=_txn_sources(month_expenses),
            as_of=today_iso,
            assumptions=dq_assumptions,
            confidence=conf,
        )
    ]

    if rows:
        top = rows[0]
        top_txns = [t for t in month_expenses if t.category_id == top["category"]]
        ev_list.extend(
            [
                make_evidence(
                    tool="get_spending_summary",
                    kind="metric",
                    claim_key="top_category_label",
                    label="Danh mục chi tiêu lớn nhất",
                    value=top["label"],
                    unit="text",
                    formula="argmax_category(sum(expense))",
                    inputs={"month": key, "category": top["category"]},
                    sources=_txn_sources(top_txns),
                    as_of=today_iso,
                    confidence=conf,
                ),
                make_evidence(
                    tool="get_spending_summary",
                    kind="metric",
                    claim_key="top_category_amount",
                    label=f"Chi tiêu nhóm {top['label']} ({key})",
                    value=top["amount"],
                    unit="VND",
                    formula="sum(expense in top_category)",
                    inputs={"month": key, "category": top["category"], "txn_count": len(top_txns)},
                    sources=_txn_sources(top_txns),
                    as_of=today_iso,
                    confidence=conf,
                ),
                make_evidence(
                    tool="get_spending_summary",
                    kind="metric",
                    claim_key="top_category_share",
                    label=f"Tỷ trọng nhóm {top['label']}",
                    value=round(top["share"], 1),
                    unit="percent",
                    formula="(top_category_amount / total_month_expense) * 100",
                    inputs={"top_category_amount": top["amount"], "total_expense": total},
                    sources=_txn_sources(top_txns),
                    as_of=today_iso,
                    confidence=conf,
                ),
            ]
        )

    result = {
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
    return result, ev_list


def _tool_cashflow(db: Session, user: User, args: dict[str, Any]) -> tuple[dict[str, Any], list[Evidence]]:
    months = min(12, max(3, int(args.get("months") or 6)))
    txns = _transactions(db, user)
    profile, _ = profile_out(db, user)
    series = get_cashflow_series(txns, months)
    today_iso = dt.date.today().isoformat()
    conf, dq_assumptions = _confidence_for(txns, int(profile.monthly_income), merged_settings(profile))

    avg_net = jround(sum(p["net"] for p in series) / len(series)) if series else 0
    latest_net = series[-1]["net"] if series else 0
    ev_list: list[Evidence] = [
        make_evidence(
            tool="get_cashflow",
            kind="metric",
            claim_key="cashflow_avg_net",
            label=f"Dòng tiền ròng trung bình {months} tháng",
            value=avg_net,
            unit="VND",
            formula=f"sum(monthly_net over {months}m) / {months}",
            inputs={"months": months, "sum_net": sum(p["net"] for p in series)},
            sources=_txn_sources(txns),
            as_of=today_iso,
            assumptions=dq_assumptions,
            confidence=conf,
        ),
        make_evidence(
            tool="get_cashflow",
            kind="metric",
            claim_key="cashflow_latest_net",
            label="Dòng tiền ròng tháng gần nhất",
            value=latest_net,
            unit="VND",
            formula="latest_month.income - latest_month.expense",
            inputs={"month": series[-1]["month"] if series else today_iso[:7]},
            sources=_txn_sources(txns, 10),
            as_of=today_iso,
            confidence=conf,
        ),
    ]

    b6 = bootstrap_cashflow_projection(
        txns,
        int(profile.current_balance),
        horizon_months=6,
        user_id=user.id,
        as_of=today_iso,
    )
    if b6["sufficient"]:
        ev_list.append(
            make_evidence(
                tool="get_cashflow",
                kind="projection",
                claim_key="cashflow_bootstrap_6m_p50",
                label="Dự báo số dư trung vị (P50) sau 6 tháng",
                value=b6["p50_end_balance"],
                unit="VND",
                formula=f"bootstrap_p50(n={b6['simulations']}, seed={b6['seed_key']})",
                inputs={
                    "balance": int(profile.current_balance),
                    "p10": b6["p10_end_balance"],
                    "p90": b6["p90_end_balance"],
                },
                sources=[SourceRef(type="profile", id=user.id, label="Lịch sử dòng tiền")],
                as_of=today_iso,
                assumptions=b6["assumptions"],
                confidence=conf,
            )
        )

    return {"months": series, "bootstrap6m": b6}, ev_list


def _tool_goals(db: Session, user: User, _: dict[str, Any]) -> tuple[dict[str, Any], list[Evidence]]:
    goals = _goals(db, user)
    today_iso = dt.date.today().isoformat()
    active = sorted(
        [g for g in goals if goal_progress(g) < 100],
        key=lambda g: g.deadline,
    )
    priority = active[0] if active else (goals[0] if goals else None)

    ev_list: list[Evidence] = []
    if priority:
        proj = goal_projection(priority)
        src = [SourceRef(type="goal", id=priority.id, label=priority.name)]
        ev_list.extend(
            [
                make_evidence(
                    tool="get_goals",
                    kind="metric",
                    claim_key="priority_goal_name",
                    label="Mục tiêu ưu tiên gần hạn nhất",
                    value=priority.name,
                    unit="text",
                    formula="min_deadline(active_goals)",
                    inputs={"goal_id": priority.id},
                    sources=src,
                    as_of=today_iso,
                    confidence="high",
                ),
                make_evidence(
                    tool="get_goals",
                    kind="metric",
                    claim_key="priority_goal_saved",
                    label=f"Số tiền đã tích luỹ ({priority.name})",
                    value=int(priority.saved_amount),
                    unit="VND",
                    formula="goal.saved_amount",
                    inputs={"goal_id": priority.id},
                    sources=src,
                    as_of=today_iso,
                    confidence="high",
                ),
                make_evidence(
                    tool="get_goals",
                    kind="metric",
                    claim_key="priority_goal_target",
                    label=f"Mục tiêu cần đạt ({priority.name})",
                    value=int(priority.target_amount),
                    unit="VND",
                    formula="goal.target_amount",
                    inputs={"goal_id": priority.id},
                    sources=src,
                    as_of=today_iso,
                    confidence="high",
                ),
                make_evidence(
                    tool="get_goals",
                    kind="metric",
                    claim_key="priority_goal_remaining",
                    label=f"Số tiền còn thiếu ({priority.name})",
                    value=goal_remaining(priority),
                    unit="VND",
                    formula="max(0, target_amount - saved_amount)",
                    inputs={
                        "target_amount": int(priority.target_amount),
                        "saved_amount": int(priority.saved_amount),
                    },
                    sources=src,
                    as_of=today_iso,
                    confidence="high",
                ),
                make_evidence(
                    tool="get_goals",
                    kind="metric",
                    claim_key="priority_goal_progress",
                    label=f"Tiến độ ({priority.name})",
                    value=goal_progress(priority),
                    unit="percent",
                    formula="(saved_amount / target_amount) * 100",
                    inputs={
                        "saved_amount": int(priority.saved_amount),
                        "target_amount": int(priority.target_amount),
                    },
                    sources=src,
                    as_of=today_iso,
                    confidence="high",
                ),
                make_evidence(
                    tool="get_goals",
                    kind="metric",
                    claim_key="priority_goal_monthly",
                    label=f"Mức góp hàng tháng ({priority.name})",
                    value=int(priority.monthly_contribution),
                    unit="VND",
                    formula="goal.monthly_contribution",
                    inputs={"goal_id": priority.id},
                    sources=src,
                    as_of=today_iso,
                    confidence="high",
                ),
                make_evidence(
                    tool="get_goals",
                    kind="projection",
                    claim_key="priority_goal_months_left",
                    label=f"Số tháng còn lại tới hạn ({priority.name})",
                    value=months_until(priority.deadline),
                    unit="month",
                    formula="months_between(today, deadline)",
                    inputs={"deadline": priority.deadline.isoformat()},
                    sources=src,
                    as_of=today_iso,
                    confidence="high",
                ),
                make_evidence(
                    tool="get_goals",
                    kind="projection",
                    claim_key="priority_goal_months_needed",
                    label=f"Số tháng dự kiến hoàn thành ({priority.name})",
                    value=int(proj["months_to_complete"] or 0),
                    unit="month",
                    formula="ceil(remaining / monthly_contribution)",
                    inputs={
                        "remaining": proj["remaining"],
                        "monthly_contribution": int(priority.monthly_contribution),
                    },
                    sources=src,
                    as_of=today_iso,
                    assumptions=["Giả định duy trì đều mức góp hàng tháng hiện tại."],
                    confidence="medium",
                ),
            ]
        )

    return {
        "goals": [
            {
                **goal_projection(goal),
                "id": goal.id,
                "name": goal.name,
                "targetAmount": int(goal.target_amount),
                "savedAmount": int(goal.saved_amount),
                "monthlyContribution": int(goal.monthly_contribution),
            }
            for goal in goals
        ]
    }, ev_list


def _tool_recent_transactions(
    db: Session, user: User, args: dict[str, Any]
) -> tuple[dict[str, Any], list[Evidence]]:
    limit = min(10, max(1, int(args.get("limit") or 5)))
    rows = list(
        db.scalars(
            select(Transaction)
            .where(Transaction.user_id == user.id)
            .order_by(Transaction.date.desc(), Transaction.created_at.desc())
            .limit(limit)
        ).all()
    )
    today_iso = dt.date.today().isoformat()
    expense_sum = sum(int(r.amount) for r in rows if r.type == "expense")
    ev_list = [
        make_evidence(
            tool="get_recent_transactions",
            kind="metric",
            claim_key="recent_transactions_count",
            label="Số giao dịch gần nhất đã kiểm tra",
            value=len(rows),
            unit="count",
            formula=f"count(latest {limit} transactions)",
            inputs={"limit": limit},
            sources=_txn_sources(rows),
            as_of=today_iso,
            confidence="high",
        ),
        make_evidence(
            tool="get_recent_transactions",
            kind="metric",
            claim_key="recent_transactions_expense_sum",
            label=f"Tổng chi trong {len(rows)} giao dịch gần nhất",
            value=expense_sum,
            unit="VND",
            formula="sum(expense in recent_transactions)",
            inputs={"count": len(rows)},
            sources=_txn_sources(rows),
            as_of=today_iso,
            confidence="high",
        ),
    ]
    return {
        "transactions": [
            {
                "id": row.id,
                "date": row.date.isoformat(),
                "title": anonymize_text(row.title),
                "amount": int(row.amount),
                "type": row.type,
                "category": row.category_id,
            }
            for row in rows
        ]
    }, ev_list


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
                "price": int(product.price),
            }
    return {
        "id": None,
        "name": name or "Sản phẩm đang cân nhắc",
        "intent": "need" if intent == "need" else "want",
        "lifespan_months": 36,
    }


def _tool_simulate(db: Session, user: User, args: dict[str, Any]) -> tuple[dict[str, Any], list[Evidence]]:
    product = _resolve_product(db, args.get("product_name"), args.get("intent"))
    raw_price = args.get("price") or product.get("price") or 0
    try:
        price = int(raw_price)
    except (TypeError, ValueError) as exc:
        raise AppError("Giá sản phẩm không hợp lệ.", 422) from exc
    if price <= 0:
        raise AppError("Cần giá sản phẩm để mô phỏng.", 422)

    profile, _model = profile_out(db, user)
    txns = _transactions(db, user)
    goals = _goals(db, user)
    settings_dict = merged_settings(profile)
    conf, dq_assumptions = _confidence_for(txns, int(profile.monthly_income), settings_dict)
    today_iso = dt.date.today().isoformat()

    assessment = assess_purchase(
        product=product,
        price=price,
        monthly_income=int(profile.monthly_income),
        settings=dict(profile.settings or {}),
        balance=int(profile.current_balance),
        transactions=txns,
        goals=goals,
    )
    aff = assessment["affordability"]
    profile_src = [SourceRef(type="profile", id=user.id, label="Hồ sơ tài chính")]
    goal_sources = [
        SourceRef(type="goal", id=gi["goal_id"], label=gi["goal_name"])
        for gi in assessment["goal_impacts"]
    ]

    ev_list: list[Evidence] = [
        make_evidence(
            tool="simulate_purchase",
            kind="rule",
            claim_key="purchase_decision",
            label=f"Kết luận mua sắm ({product['name']})",
            value=assessment["decision"],
            unit="text",
            formula="purchase_engine_decision(score, balance, safety_buffer, price_to_income)",
            inputs={
                "score": assessment["score"],
                "price": price,
                "balance": aff["balance"],
                "safety_buffer": aff["safety_buffer"],
            },
            sources=profile_src + goal_sources,
            as_of=today_iso,
            assumptions=dq_assumptions,
            confidence=conf if assessment["decision"] != "INSUFFICIENT_DATA" else "low",
        ),
        make_evidence(
            tool="simulate_purchase",
            kind="metric",
            claim_key="purchase_score",
            label="Điểm an toàn tài chính khi mua",
            value=assessment["score"],
            unit="count",
            formula="clamp(100 - pti_penalty - buffer_penalty + intent_adj - goal_delay_penalty, 8, 97)",
            inputs={"price": price, "remaining_after": aff["remaining_after"], "safety_buffer": aff["safety_buffer"]},
            sources=profile_src,
            as_of=today_iso,
            assumptions=dq_assumptions,
            confidence=conf,
        ),
        make_evidence(
            tool="simulate_purchase",
            kind="metric",
            claim_key="purchase_price",
            label=f"Giá sản phẩm ({product['name']})",
            value=price,
            unit="VND",
            formula="input_price",
            inputs={"product_name": product["name"], "price": price},
            sources=profile_src,
            as_of=today_iso,
            confidence="high",
        ),
        make_evidence(
            tool="simulate_purchase",
            kind="metric",
            claim_key="purchase_remaining_after",
            label="Số dư còn lại sau khi mua",
            value=aff["remaining_after"],
            unit="VND",
            formula="balance - price",
            inputs={"balance": aff["balance"], "price": price},
            sources=profile_src,
            as_of=today_iso,
            confidence="high",
        ),
        make_evidence(
            tool="simulate_purchase",
            kind="metric",
            claim_key="purchase_safety_buffer",
            label="Quỹ an toàn yêu cầu",
            value=aff["safety_buffer"],
            unit="VND",
            formula="avg_monthly_expense(3m) * safety_buffer_months",
            inputs={"safety_buffer_months": int(settings_dict.get("safetyBufferMonths") or 3)},
            sources=_txn_sources(txns, 10) or profile_src,
            as_of=today_iso,
            assumptions=dq_assumptions,
            confidence=conf,
        ),
        make_evidence(
            tool="simulate_purchase",
            kind="metric",
            claim_key="purchase_shortfall",
            label="Thiếu hụt so với quỹ an toàn sau mua",
            value=aff["shortfall"],
            unit="VND",
            formula="max(0, safety_buffer - remaining_after)",
            inputs={"safety_buffer": aff["safety_buffer"], "remaining_after": aff["remaining_after"]},
            sources=profile_src,
            as_of=today_iso,
            confidence=conf,
        ),
        make_evidence(
            tool="simulate_purchase",
            kind="metric",
            claim_key="purchase_percent_of_income",
            label="Tỷ lệ giá so với thu nhập tháng",
            value=round(aff["percent_of_income"], 1),
            unit="percent",
            formula="(price / effective_monthly_income) * 100",
            inputs={"price": price},
            sources=profile_src,
            as_of=today_iso,
            confidence=conf,
        ),
        make_evidence(
            tool="simulate_purchase",
            kind="metric",
            claim_key="purchase_monthly_savings",
            label="Mức tiết kiệm tháng dùng để ước lượng chờ",
            value=aff["monthly_savings"],
            unit="VND",
            formula="max(500000, effective_income - monthly_expense)",
            inputs={"monthly_savings": aff["monthly_savings"]},
            sources=_txn_sources(txns, 10) or profile_src,
            as_of=today_iso,
            confidence=conf,
        ),
        make_evidence(
            tool="simulate_purchase",
            kind="projection",
            claim_key="purchase_wait_months",
            label="Số tháng nên chờ trước khi mua",
            value=assessment["wait_months"],
            unit="month",
            formula="0 if BUY else clamp(ceil(gap / monthly_savings), 1, 24)",
            inputs={"shortfall": aff["shortfall"], "monthly_savings": aff["monthly_savings"]},
            sources=profile_src,
            as_of=today_iso,
            assumptions=["Ước lượng theo tốc độ tiết kiệm trung bình hàng tháng hiện tại."],
            confidence=conf,
        ),
    ]

    if assessment["goal_impacts"]:
        top_gi = assessment["goal_impacts"][0]
        ev_list.append(
            make_evidence(
                tool="simulate_purchase",
                kind="projection",
                claim_key="purchase_goal_delay_months",
                label=f"Độ trễ mục tiêu ({top_gi['goal_name']})",
                value=top_gi["delay_months"],
                unit="month",
                formula="max(1, round(price / goal.monthly_contribution))",
                inputs={"price": price, "goal_id": top_gi["goal_id"]},
                sources=[SourceRef(type="goal", id=top_gi["goal_id"], label=top_gi["goal_name"])],
                as_of=today_iso,
                assumptions=["Giả định số tiền mua món đồ sẽ làm giảm tương ứng phần đóng góp vào mục tiêu."],
                confidence="medium",
            )
        )

    b6_after = bootstrap_cashflow_projection(
        txns,
        int(profile.current_balance),
        horizon_months=6,
        user_id=user.id,
        as_of=today_iso,
        purchase_price=price,
    )
    if b6_after["sufficient"]:
        ev_list.append(
            make_evidence(
                tool="simulate_purchase",
                kind="projection",
                claim_key="purchase_bootstrap_6m_p50",
                label="Số dư trung vị (P50) sau 6 tháng nếu mua ngay",
                value=b6_after["p50_end_balance"],
                unit="VND",
                formula=f"bootstrap_p50(start=balance-price, n={b6_after['simulations']}, seed={b6_after['seed_key']})",
                inputs={"start_balance": aff["remaining_after"], "p10": b6_after["p10_end_balance"], "p90": b6_after["p90_end_balance"]},
                sources=profile_src,
                as_of=today_iso,
                assumptions=b6_after["assumptions"],
                confidence=conf,
            )
        )

    result = {
        "productName": product["name"],
        "price": price,
        "decision": assessment["decision"],
        "score": assessment["score"],
        "headline": assessment["headline"],
        "summary": assessment["summary"],
        "waitMonths": assessment["wait_months"],
        "remainingAfter": aff["remaining_after"],
        "safetyBuffer": aff["safety_buffer"],
        "shortfall": aff["shortfall"],
        "goalImpacts": assessment["goal_impacts"],
        "reasons": [reason["text"] for reason in assessment["reasons"]],
        "bootstrap6m": b6_after,
    }
    return result, ev_list


def _tool_insights(db: Session, user: User, _: dict[str, Any]) -> tuple[dict[str, Any], list[Evidence]]:
    from app.services.finance.analytics import build_finance_insights

    profile, _ = profile_out(db, user)
    txns = _transactions(db, user)
    insights = build_finance_insights(
        user_id=user.id,
        profile=profile,
        balance=int(profile.current_balance),
        transactions=txns,
    )
    result = {
        "dataQuality": {
            "score": insights["data_quality"]["score"],
            "confidence": insights["data_quality"]["confidence"],
            "isSufficient": insights["data_quality"]["is_sufficient"],
            "todoList": insights["data_quality"]["todo_list"],
        },
        "anomalies": insights["anomalies"][:5],
        "recurring": insights["recurring"][:5],
        "scenarios": insights["scenarios"],
    }
    return result, insights["evidence"]


TOOL_HANDLERS = {
    "get_finance_overview": _tool_overview,
    "get_spending_summary": _tool_spending,
    "get_cashflow": _tool_cashflow,
    "get_goals": _tool_goals,
    "get_recent_transactions": _tool_recent_transactions,
    "simulate_purchase": _tool_simulate,
    "get_financial_insights": _tool_insights,
}


def execute_tool_with_evidence(
    name: str,
    args: dict[str, Any],
    db: Session,
    user: User,
    *,
    cache: dict[str, tuple[dict[str, Any], list[Evidence]]] | None = None,
) -> tuple[dict[str, Any], list[Evidence], bool]:
    """Execute a read-only tool and return ``(result, evidence_list, from_cache)``."""
    clean_args = args or {}
    cache_key = f"{name}:{json.dumps(clean_args, sort_keys=True, ensure_ascii=False, default=str)}"
    if cache is not None and cache_key in cache:
        cached_result, cached_ev = cache[cache_key]
        return cached_result, cached_ev, True

    handler = TOOL_HANDLERS.get(name)
    if not handler:
        msg = f"unknown_tool:{name}"
        return {"error": msg}, [make_error_evidence(name, msg)], False

    try:
        result, ev_list = handler(db, user, clean_args)
    except AppError as exc:
        return {"error": exc.message}, [make_error_evidence(name, exc.message)], False
    except Exception as exc:  # noqa: BLE001 - never leak internals to the model
        msg = f"tool_failed:{exc.__class__.__name__}"
        return {"error": msg}, [make_error_evidence(name, msg)], False

    if cache is not None:
        cache[cache_key] = (result, ev_list)
    return result, ev_list, False


def execute_tool(name: str, args: dict[str, Any], db: Session, user: User) -> dict[str, Any]:
    """Structured tool return contract: ``{"result": ..., "evidence": [...]}``."""
    result, ev_list, _ = execute_tool_with_evidence(name, args, db, user)
    return {
        "result": result,
        "evidence": [ev.model_dump(by_alias=True) for ev in ev_list],
    }
