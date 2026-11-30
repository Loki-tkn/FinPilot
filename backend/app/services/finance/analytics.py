"""Financial analytics: data quality scoring, anomaly/recurring detection,
deterministic scenarios, fixed-seed bootstrap forecasts, and read-only What-if.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import math
import random
import re
from collections import defaultdict
from collections.abc import Sequence
from typing import Any

from app.methodology.v1 import CURRENT_METHOD_VERSION, param_value
from app.schemas.evidence import ConfidenceLevel, Evidence, SourceRef
from app.services.ai.anonymizer import anonymize_text
from app.services.ai.evidence import make_evidence
from app.services.finance.calculations import (
    _get,
    get_average_monthly,
    get_cashflow_series,
    goal_progress,
    jround,
    merged_settings,
    month_key,
    month_keys_back,
    sum_by_type,
    total_goal_contributions,
    transaction_date,
)

_SPACE_RE = re.compile(r"\s+")
_NON_ALNUM_RE = re.compile(r"[^\w\s]", flags=re.UNICODE)


def _normalize_merchant_key(txn: Any) -> str:
    raw = str(_get(txn, "merchant") or _get(txn, "title") or "").lower().strip()
    raw = _NON_ALNUM_RE.sub(" ", raw)
    raw = _SPACE_RE.sub(" ", raw).strip()
    return raw[:64] or "khac"


def _percentile(sorted_vals: list[float], p: float) -> int:
    if not sorted_vals:
        return 0
    if len(sorted_vals) == 1:
        return jround(sorted_vals[0])
    pos = (len(sorted_vals) - 1) * p
    low = int(math.floor(pos))
    high = min(len(sorted_vals) - 1, low + 1)
    frac = pos - low
    return jround(sorted_vals[low] * (1 - frac) + sorted_vals[high] * frac)


def detect_anomalies_and_recurring(
    transactions: Sequence[Any],
    *,
    as_of: str | None = None,
) -> dict[str, Any]:
    """Detect expense anomalies (IQR / log z-score) and ~30-day recurring expenses."""
    resolved_as_of = as_of or dt.date.today().isoformat()
    iqr_mult = float(param_value("anomaly_iqr_multiplier"))
    z_thresh = float(param_value("anomaly_log_zscore_threshold"))
    min_days = int(param_value("recurring_interval_min_days"))
    max_days = int(param_value("recurring_interval_max_days"))

    expenses = [t for t in transactions if _get(t, "type") == "expense" and int(_get(t, "amount") or 0) > 0]

    # Group by category for anomaly detection
    by_cat: dict[str, list[Any]] = defaultdict(list)
    for t in expenses:
        cat = str(_get(t, "category_id") or _get(t, "category") or "other")
        by_cat[cat].append(t)

    anomalies: list[dict[str, Any]] = []
    for cat, items in by_cat.items():
        if len(items) < 4:
            continue
        amounts = sorted(float(_get(t, "amount") or 0) for t in items)
        n = len(amounts)
        q1 = amounts[n // 4]
        q3 = amounts[(3 * n) // 4]
        iqr = q3 - q1
        upper_iqr = q3 + iqr_mult * iqr

        logs = [math.log1p(float(_get(t, "amount") or 0)) for t in items]
        mean_log = sum(logs) / len(logs)
        var_log = sum((x - mean_log) ** 2 for x in logs) / len(logs)
        std_log = math.sqrt(var_log)

        for t in items:
            amt = float(_get(t, "amount") or 0)
            z = ((math.log1p(amt) - mean_log) / std_log) if std_log > 1e-9 else 0.0
            is_iqr_outlier = iqr > 0 and amt > upper_iqr
            is_z_outlier = z >= z_thresh
            if is_iqr_outlier or is_z_outlier:
                reason = (
                    f"Vượt ngưỡng IQR danh mục ({jround(upper_iqr):,}".replace(",", ".") + " ₫)"
                    if is_iqr_outlier
                    else f"Lệch {z:.1f} độ lệch chuẩn (log) trong danh mục {cat}"
                )
                anomalies.append(
                    {
                        "transaction_id": str(_get(t, "id") or ""),
                        "title": anonymize_text(str(_get(t, "title") or "")),
                        "category": cat,
                        "amount": int(amt),
                        "date": transaction_date(t).isoformat(),
                        "reason": reason,
                        "z_score": round(z, 2),
                    }
                )

    anomalies.sort(key=lambda row: row["amount"], reverse=True)

    # Group by normalized merchant/title for ~30-day recurring expenses
    by_merchant: dict[str, list[Any]] = defaultdict(list)
    for t in expenses:
        key = _normalize_merchant_key(t)
        if key != "khac":
            by_merchant[key].append(t)

    recurring: list[dict[str, Any]] = []
    for key, items in by_merchant.items():
        if len(items) < 2:
            continue
        items_sorted = sorted(items, key=transaction_date)
        dates = [transaction_date(t) for t in items_sorted]
        intervals = [(dates[i] - dates[i - 1]).days for i in range(1, len(dates))]
        if not intervals:
            continue
        avg_interval = sum(intervals) / len(intervals)
        amounts = [int(_get(t, "amount") or 0) for t in items_sorted]
        avg_amount = sum(amounts) / len(amounts)
        if avg_amount <= 0:
            continue
        max_dev = max(abs(a - avg_amount) / avg_amount for a in amounts)
        if min_days <= avg_interval <= max_days and max_dev <= 0.25:
            sample = items_sorted[-1]
            recurring.append(
                {
                    "merchant_key": key,
                    "title": anonymize_text(str(_get(sample, "title") or key)),
                    "category": str(_get(sample, "category_id") or _get(sample, "category") or "other"),
                    "average_amount": jround(avg_amount),
                    "avg_interval_days": round(avg_interval, 1),
                    "occurrences": len(items_sorted),
                    "transaction_ids": [str(_get(t, "id") or "") for t in items_sorted],
                }
            )

    recurring.sort(key=lambda row: row["average_amount"], reverse=True)

    ev_list: list[Evidence] = []
    if anomalies:
        ev_list.append(
            make_evidence(
                tool="analytics",
                kind="metric",
                claim_key="anomaly_count",
                label="Số giao dịch chi tiêu bất thường",
                value=len(anomalies),
                unit="count",
                formula=f"count(expense > Q3 + {iqr_mult}*IQR OR log_z >= {z_thresh})",
                inputs={
                    "expense_count": len(expenses),
                    "iqr_multiplier": iqr_mult,
                    "log_zscore_threshold": z_thresh,
                },
                sources=[
                    SourceRef(type="transaction", id=a["transaction_id"], label=a["title"])
                    for a in anomalies[:20]
                    if a["transaction_id"]
                ],
                as_of=resolved_as_of,
                assumptions=["So sánh trong từng danh mục có tối thiểu 4 giao dịch chi tiêu."],
                confidence="medium",
            )
        )
    if recurring:
        monthly_recurring_total = sum(r["average_amount"] for r in recurring)
        rec_sources: list[SourceRef] = []
        for r in recurring:
            for tid in r["transaction_ids"]:
                if tid:
                    rec_sources.append(SourceRef(type="transaction", id=tid, label=r["title"]))
        ev_list.append(
            make_evidence(
                tool="analytics",
                kind="metric",
                claim_key="recurring_monthly_total",
                label="Tổng chi phí định kỳ hàng tháng ước tính",
                value=monthly_recurring_total,
                unit="VND",
                formula=f"sum(avg_amount where {min_days}<=interval<={max_days}d and dev<=25%)",
                inputs={
                    "recurring_groups": len(recurring),
                    "min_days": min_days,
                    "max_days": max_days,
                },
                sources=rec_sources[:20],
                as_of=resolved_as_of,
                assumptions=["Nhóm theo tên giao dịch/merchant chuẩn hóa với chu kỳ 25–35 ngày."],
                confidence="high" if len(recurring) >= 2 else "medium",
            )
        )

    return {
        "anomalies": anomalies,
        "recurring": recurring,
        "evidence": ev_list,
    }


def compute_data_quality(
    transactions: Sequence[Any],
    monthly_income: int,
    settings: dict[str, Any] | None = None,
    *,
    today: dt.date | None = None,
) -> dict[str, Any]:
    """Compute a 0–100 data quality score and map to confidence & actionable todo list."""
    today = today or dt.date.today()
    min_months = int(param_value("data_quality_min_months"))
    high_thresh = int(param_value("data_quality_high_threshold"))
    med_thresh = int(param_value("data_quality_medium_threshold"))
    insuff_thresh = int(param_value("data_quality_insufficient_threshold"))

    months_seen = {month_key(transaction_date(t)) for t in transactions}
    months_with_data = len(months_seen)

    # 1. History depth (max 35 pts)
    if months_with_data >= 6:
        history_score = 35
    elif months_with_data >= min_months:
        history_score = 26 + (months_with_data - min_months) * 3
    elif months_with_data > 0:
        history_score = months_with_data * 7
    else:
        history_score = 0

    # 2. Categorization quality (max 20 pts)
    total_txns = len(transactions)
    uncategorized = sum(
        1
        for t in transactions
        if str(_get(t, "category_id") or _get(t, "category") or "other") == "other"
    )
    uncat_ratio = (uncategorized / total_txns) if total_txns else 1.0
    if total_txns == 0:
        cat_score = 0
    else:
        cat_score = max(0, jround(20 * (1 - min(1.0, uncat_ratio * 1.5))))

    # 3. Continuity / gaps in last 6 months (max 15 pts)
    last_6 = month_keys_back(6, today=today)
    if months_with_data == 0:
        gap_count = 6
        continuity_score = 0
    else:
        # Count gaps only after the user's earliest month within the 6-month window
        earliest = min(months_seen)
        active_window = [k for k in last_6 if k >= earliest]
        gap_count = sum(1 for k in active_window if k not in months_seen)
        continuity_score = max(0, 15 - gap_count * 4)

    # 4. Anomalies / duplicates cleanliness (max 15 pts)
    seen_sigs: set[tuple[str, int, str]] = set()
    dup_count = 0
    for t in transactions:
        sig = (
            transaction_date(t).isoformat(),
            int(_get(t, "amount") or 0),
            str(_get(t, "title") or "").strip().lower(),
        )
        if sig in seen_sigs:
            dup_count += 1
        else:
            seen_sigs.add(sig)
    anomaly_info = detect_anomalies_and_recurring(transactions, as_of=today.isoformat())
    anomaly_count = len(anomaly_info["anomalies"])
    cleanliness_score = max(0, 15 - dup_count * 3 - min(6, anomaly_count * 2))

    # 5. Income stability (max 15 pts)
    income_by_month: dict[str, int] = defaultdict(int)
    for t in transactions:
        if _get(t, "type") == "income":
            income_by_month[month_key(transaction_date(t))] += int(_get(t, "amount") or 0)
    income_vals = [v for v in income_by_month.values() if v > 0]
    if len(income_vals) >= 2:
        mean_inc = sum(income_vals) / len(income_vals)
        std_inc = math.sqrt(sum((x - mean_inc) ** 2 for x in income_vals) / len(income_vals))
        income_cv = (std_inc / mean_inc) if mean_inc > 0 else 1.0
        stability_score = max(0, min(15, jround(15 * (1 - min(1.0, income_cv)))))
    elif len(income_vals) == 1 or monthly_income > 0:
        income_cv = 0.0
        stability_score = 8
    else:
        income_cv = 1.0
        stability_score = 0

    total_score = max(
        0,
        min(
            100,
            history_score + cat_score + continuity_score + cleanliness_score + stability_score,
        ),
    )

    if total_score >= high_thresh:
        confidence: ConfidenceLevel = "high"
    elif total_score >= med_thresh:
        confidence = "medium"
    else:
        confidence = "low"

    todo_list: list[str] = []
    if months_with_data < min_months:
        todo_list.append(f"Thêm dữ liệu {min_months - months_with_data} tháng nữa để đủ {min_months} tháng cơ sở")
    if uncategorized > 0 and uncat_ratio > 0.15:
        todo_list.append(f"Phân loại {uncategorized} giao dịch đang ở nhóm 'Khác'")
    if gap_count > 0 and months_with_data > 0:
        todo_list.append(f"Bổ sung giao dịch cho {gap_count} tháng bị trống trong 6 tháng gần đây")
    if dup_count > 0:
        todo_list.append(f"Kiểm tra {dup_count} giao dịch nghi trùng ngày/số tiền")
    if monthly_income <= 0 and not income_vals:
        todo_list.append("Cập nhật thu nhập hàng tháng trong Cài đặt hoặc thêm giao dịch thu nhập")

    is_sufficient = total_score >= insuff_thresh and (total_txns > 0 or monthly_income > 0)

    components = [
        {
            "key": "history_depth",
            "label": "Độ dày lịch sử giao dịch",
            "score": history_score,
            "max_score": 35,
            "detail": f"{months_with_data} tháng có giao dịch (mục tiêu ≥ {min_months} tháng)",
        },
        {
            "key": "categorization",
            "label": "Tỷ lệ đã phân loại danh mục",
            "score": cat_score,
            "max_score": 20,
            "detail": f"{uncategorized}/{total_txns} giao dịch chưa phân loại cụ thể",
        },
        {
            "key": "continuity",
            "label": "Độ liên tục theo tháng",
            "score": continuity_score,
            "max_score": 15,
            "detail": f"{gap_count} tháng trống trong cửa sổ hoạt động",
        },
        {
            "key": "cleanliness",
            "label": "Ít trùng lặp & bất thường",
            "score": cleanliness_score,
            "max_score": 15,
            "detail": f"{dup_count} nghi trùng lặp, {anomaly_count} bất thường",
        },
        {
            "key": "income_stability",
            "label": "Độ ổn định thu nhập",
            "score": stability_score,
            "max_score": 15,
            "detail": f"Hệ số biến động thu nhập CV = {income_cv:.2f}",
        },
    ]

    return {
        "score": total_score,
        "confidence": confidence,
        "is_sufficient": is_sufficient,
        "months_with_data": months_with_data,
        "uncategorized_ratio": round(uncat_ratio, 3),
        "income_cv": round(income_cv, 3),
        "todo_list": todo_list,
        "components": components,
    }


def deterministic_scenarios(
    monthly_income: int,
    monthly_expense: int,
    balance: int,
) -> list[dict[str, Any]]:
    """3 deterministic cashflow scenarios (bad / base / good) parameterized by methodology v1."""
    bad_inc_d = float(param_value("scenario_bad_income_delta"))
    bad_exp_d = float(param_value("scenario_bad_expense_delta"))
    good_inc_d = float(param_value("scenario_good_income_delta"))
    good_exp_d = float(param_value("scenario_good_expense_delta"))

    configs = [
        ("bad", "Kịch bản thận trọng (xấu)", 1.0 + bad_inc_d, 1.0 + bad_exp_d),
        ("base", "Kịch bản cơ sở", 1.0, 1.0),
        ("good", "Kịch bản tích cực (tốt)", 1.0 + good_inc_d, 1.0 + good_exp_d),
    ]
    rows: list[dict[str, Any]] = []
    for key, label, inc_mul, exp_mul in configs:
        inc = max(0, jround(monthly_income * inc_mul))
        exp = max(0, jround(monthly_expense * exp_mul))
        net = inc - exp
        rows.append(
            {
                "scenario": key,
                "label": label,
                "monthly_income": inc,
                "monthly_expense": exp,
                "monthly_net": net,
                "balance_6m": jround(balance + net * 6),
                "balance_12m": jround(balance + net * 12),
            }
        )
    return rows


def bootstrap_cashflow_projection(
    transactions: Sequence[Any],
    balance: int,
    *,
    horizon_months: int = 6,
    user_id: str = "anon",
    as_of: str | None = None,
    purchase_price: int = 0,
    today: dt.date | None = None,
) -> dict[str, Any]:
    """Fixed-seed bootstrap sampling over historical monthly net cashflows (P10/P50/P90)."""
    today = today or dt.date.today()
    resolved_as_of = as_of or today.isoformat()
    n_sims = int(param_value("bootstrap_simulations"))
    min_months = int(param_value("data_quality_min_months"))

    # Collect non-empty historical months' net cashflow
    month_nets: list[int] = []
    by_month: dict[str, list[Any]] = defaultdict(list)
    for t in transactions:
        by_month[month_key(transaction_date(t))].append(t)
    for key in sorted(by_month.keys()):
        totals = sum_by_type(by_month[key])
        month_nets.append(totals["income"] - totals["expense"])

    seed_raw = f"{user_id}:{resolved_as_of}:{horizon_months}:{purchase_price}:{CURRENT_METHOD_VERSION}"
    seed_int = int(hashlib.sha1(seed_raw.encode("utf-8")).hexdigest()[:16], 16)
    seed_key = hashlib.sha1(seed_raw.encode("utf-8")).hexdigest()[:10]

    if len(month_nets) < min_months:
        return {
            "sufficient": False,
            "horizon_months": horizon_months,
            "simulations": 0,
            "seed_key": seed_key,
            "p10_end_balance": 0,
            "p50_end_balance": 0,
            "p90_end_balance": 0,
            "series": [],
            "assumptions": [
                f"Cần tối thiểu {min_months} tháng giao dịch để chạy mô phỏng bootstrap (hiện có {len(month_nets)} tháng)."
            ],
        }

    rng = random.Random(seed_int)
    start_bal = int(balance) - int(purchase_price)
    step_balances: list[list[float]] = [[] for _ in range(horizon_months)]

    for _ in range(n_sims):
        cur = float(start_bal)
        for m_idx in range(horizon_months):
            cur += rng.choice(month_nets)
            step_balances[m_idx].append(cur)

    series: list[dict[str, Any]] = []
    for m_idx in range(horizon_months):
        vals = sorted(step_balances[m_idx])
        month_num = (today.month + m_idx) % 12 + 1
        series.append(
            {
                "month": f"T{month_num}",
                "p10": _percentile(vals, 0.10),
                "p50": _percentile(vals, 0.50),
                "p90": _percentile(vals, 0.90),
            }
        )

    last = series[-1] if series else {"p10": start_bal, "p50": start_bal, "p90": start_bal}
    return {
        "sufficient": True,
        "horizon_months": horizon_months,
        "simulations": n_sims,
        "seed_key": seed_key,
        "p10_end_balance": last["p10"],
        "p50_end_balance": last["p50"],
        "p90_end_balance": last["p90"],
        "series": series,
        "assumptions": [
            f"Lấy mẫu có hoàn lại {n_sims} lần từ {len(month_nets)} tháng dòng tiền ròng lịch sử.",
            f"Seed cố định ({seed_key}) theo user và ngày {resolved_as_of} để tái lập kết quả.",
        ],
    }


def build_finance_insights(
    *,
    user_id: str,
    profile: Any,
    balance: int,
    transactions: Sequence[Any],
    today: dt.date | None = None,
) -> dict[str, Any]:
    """Bundle data quality, anomalies, recurring expenses, scenarios, and bootstrap forecasts."""
    today = today or dt.date.today()
    resolved_as_of = today.isoformat()
    monthly_income = int(_get(profile, "monthly_income") or 0)
    settings = dict(_get(profile, "settings") or {})

    quality = compute_data_quality(transactions, monthly_income, settings, today=today)
    anom = detect_anomalies_and_recurring(transactions, as_of=resolved_as_of)

    average = get_average_monthly(transactions)
    eff_income = average["income"] or monthly_income
    eff_expense = average["expense"] or jround(
        eff_income * float(param_value("fallback_expense_to_income_ratio"))
    )
    scenarios = deterministic_scenarios(eff_income, eff_expense, balance)
    b6 = bootstrap_cashflow_projection(
        transactions, balance, horizon_months=6, user_id=user_id, as_of=resolved_as_of, today=today
    )
    b12 = bootstrap_cashflow_projection(
        transactions, balance, horizon_months=12, user_id=user_id, as_of=resolved_as_of, today=today
    )

    evidence: list[Evidence] = [
        make_evidence(
            tool="analytics",
            kind="metric",
            claim_key="data_quality_score",
            label="Điểm chất lượng dữ liệu",
            value=quality["score"],
            unit="count",
            formula="history(35) + categorization(20) + continuity(15) + cleanliness(15) + stability(15)",
            inputs={
                "months_with_data": quality["months_with_data"],
                "uncategorized_ratio": quality["uncategorized_ratio"],
                "income_cv": quality["income_cv"],
            },
            sources=[SourceRef(type="profile", id=user_id, label="Hồ sơ tài chính")],
            as_of=resolved_as_of,
            assumptions=quality["todo_list"] or ["Dữ liệu đủ độ phủ và nhất quán."],
            confidence=quality["confidence"],
        ),
        *anom["evidence"],
    ]

    if b6["sufficient"]:
        evidence.append(
            make_evidence(
                tool="analytics",
                kind="projection",
                claim_key="bootstrap_6m_p50",
                label="Dự báo số dư trung vị (P50) sau 6 tháng",
                value=b6["p50_end_balance"],
                unit="VND",
                formula=f"bootstrap(n={b6['simulations']}, seed={b6['seed_key']}, horizon=6m)",
                inputs={
                    "balance": balance,
                    "p10": b6["p10_end_balance"],
                    "p50": b6["p50_end_balance"],
                    "p90": b6["p90_end_balance"],
                },
                sources=[SourceRef(type="profile", id=user_id, label="Dòng tiền lịch sử")],
                as_of=resolved_as_of,
                assumptions=b6["assumptions"],
                confidence=quality["confidence"],
            )
        )

    return {
        "as_of": resolved_as_of,
        "method_version": CURRENT_METHOD_VERSION,
        "data_quality": quality,
        "anomalies": anom["anomalies"],
        "recurring": anom["recurring"],
        "scenarios": scenarios,
        "bootstrap_6m": b6,
        "bootstrap_12m": b12,
        "evidence": evidence,
    }


def run_whatif(
    *,
    user_id: str,
    profile: Any,
    balance: int,
    transactions: Sequence[Any],
    goals: Sequence[Any],
    params: dict[str, Any],
    product: dict[str, Any] | None = None,
    today: dt.date | None = None,
) -> dict[str, Any]:
    """Pure read-only What-if recalculation with user-adjusted assumptions."""
    from app.services.purchase.engine import assess_purchase

    today = today or dt.date.today()
    resolved_as_of = today.isoformat()
    average = get_average_monthly(transactions)
    base_income = average["income"] or int(_get(profile, "monthly_income") or 0)
    base_expense = average["expense"] or jround(
        base_income * float(param_value("fallback_expense_to_income_ratio"))
    )

    adj_income = (
        int(params["monthly_income"])
        if params.get("monthly_income") is not None
        else base_income
    )
    exp_delta_pct = float(params.get("monthly_expense_delta_percent") or 0.0)
    adj_expense = max(0, jround(base_expense * (1.0 + exp_delta_pct / 100.0)))
    adj_net = adj_income - adj_expense

    settings = merged_settings(profile)
    buffer_months = int(settings.get("safetyBufferMonths") or 0)
    safety_buffer = jround(adj_expense * buffer_months)

    active_goals = [g for g in goals if goal_progress(g) < 100]
    base_commitments = total_goal_contributions(active_goals)
    goal_delta = int(params.get("goal_contribution_delta") or 0)
    adj_commitments = max(0, base_commitments + goal_delta)
    safe_to_spend = max(0, jround(balance - safety_buffer - adj_commitments))

    scenarios = deterministic_scenarios(adj_income, adj_expense, balance)
    assessment = None
    price = params.get("price")
    if price and int(price) > 0:
        resolved_product = product or {
            "id": params.get("product_id"),
            "name": params.get("product_name") or "Món đồ giả định",
            "intent": params.get("intent") or "want",
            "lifespan_months": 36,
        }
        assessment = assess_purchase(
            product=resolved_product,
            price=int(price),
            monthly_income=adj_income,
            settings=dict(_get(profile, "settings") or {}),
            balance=balance,
            transactions=transactions,
            goals=goals,
            override_expense=adj_expense,
            override_income=adj_income,
        )

    evidence = [
        make_evidence(
            tool="whatif",
            kind="projection",
            claim_key="whatif_monthly_net",
            label="Dòng tiền ròng/tháng (Giả định do bạn chỉnh)",
            value=adj_net,
            unit="VND",
            formula="adjusted_income - base_expense * (1 + expense_delta_pct/100)",
            inputs={
                "adjusted_income": adj_income,
                "base_expense": base_expense,
                "expense_delta_percent": exp_delta_pct,
                "adjusted_expense": adj_expense,
            },
            sources=[SourceRef(type="profile", id=user_id, label="Giả định người dùng")],
            as_of=resolved_as_of,
            assumptions=["Giả định do bạn chỉnh (chỉ mô phỏng, không ghi vào cơ sở dữ liệu)."],
            confidence="medium",
        ),
        make_evidence(
            tool="whatif",
            kind="projection",
            claim_key="whatif_safe_to_spend",
            label="Số tiền chi an toàn (Giả định do bạn chỉnh)",
            value=safe_to_spend,
            unit="VND",
            formula="max(0, balance - adjusted_expense * buffer_months - adjusted_goal_commitments)",
            inputs={
                "balance": balance,
                "safety_buffer": safety_buffer,
                "goal_commitments": adj_commitments,
            },
            sources=[SourceRef(type="profile", id=user_id, label="Giả định người dùng")],
            as_of=resolved_as_of,
            assumptions=["Giả định do bạn chỉnh (chỉ mô phỏng, không ghi vào cơ sở dữ liệu)."],
            confidence="medium",
        ),
    ]

    return {
        "is_user_adjusted": True,
        "label": "Giả định do bạn chỉnh",
        "monthly_income": adj_income,
        "monthly_expense": adj_expense,
        "monthly_net": adj_net,
        "safety_buffer": safety_buffer,
        "safe_to_spend": safe_to_spend,
        "assessment": assessment,
        "scenarios": scenarios,
        "evidence": evidence,
    }
