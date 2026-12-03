from __future__ import annotations

import datetime as dt

from app.methodology.v1 import CURRENT_METHOD_VERSION
from app.services.finance.analytics import (
    bootstrap_cashflow_projection,
    compute_data_quality,
    detect_anomalies_and_recurring,
    deterministic_scenarios,
)
from app.services.purchase.engine import assess_purchase


def _make_txn(idx: int, days_ago: int, amount: int, txn_type: str = "expense", cat: str = "food", title: str = "Ăn uống"):
    return {
        "id": f"txn-{idx}",
        "title": title,
        "amount": amount,
        "type": txn_type,
        "category_id": cat,
        "date": (dt.date.today() - dt.timedelta(days=days_ago)).isoformat(),
        "merchant": title,
    }


def test_methodology_and_insights_endpoints(client, demo_auth):
    headers = demo_auth["headers"]

    m_res = client.get("/api/methodology", headers=headers)
    assert m_res.status_code == 200
    m_body = m_res.json()
    assert m_body["version"] == CURRENT_METHOD_VERSION
    assert len(m_body["params"]) >= 10
    assert "tham khảo" in m_body["disclaimer"]

    i_res = client.get("/api/finance/insights", headers=headers)
    assert i_res.status_code == 200
    i_body = i_res.json()
    assert 0 <= i_body["dataQuality"]["score"] <= 100
    assert i_body["dataQuality"]["confidence"] in {"high", "medium", "low"}
    assert len(i_body["scenarios"]) == 3
    assert i_body["bootstrap6m"]["sufficient"] is True
    assert (
        i_body["bootstrap6m"]["p10EndBalance"]
        <= i_body["bootstrap6m"]["p50EndBalance"]
        <= i_body["bootstrap6m"]["p90EndBalance"]
    )


def test_snapshot_reproducibility_for_bootstrap_and_purchase_engine():
    txns = [
        _make_txn(1, 150, 30_000_000, "income", "salary", "Lương T1"),
        _make_txn(2, 145, 14_000_000, "expense", "housing", "Thuê nhà"),
        _make_txn(3, 120, 30_000_000, "income", "salary", "Lương T2"),
        _make_txn(4, 115, 16_000_000, "expense", "housing", "Thuê nhà"),
        _make_txn(5, 90, 32_000_000, "income", "salary", "Lương T3"),
        _make_txn(6, 85, 15_000_000, "expense", "housing", "Thuê nhà"),
        _make_txn(7, 60, 31_000_000, "income", "salary", "Lương T4"),
        _make_txn(8, 55, 17_000_000, "expense", "housing", "Thuê nhà"),
    ]
    fixed_date = dt.date(2026, 11, 30)
    b1 = bootstrap_cashflow_projection(
        txns, 80_000_000, horizon_months=6, user_id="user-snap", as_of="2026-11-30", today=fixed_date
    )
    b2 = bootstrap_cashflow_projection(
        txns, 80_000_000, horizon_months=6, user_id="user-snap", as_of="2026-11-30", today=fixed_date
    )
    assert b1 == b2
    assert b1["sufficient"] is True

    product = {"id": "p1", "name": "Laptop", "intent": "want", "lifespan_months": 36}
    a1 = assess_purchase(
        product=product,
        price=25_000_000,
        monthly_income=30_000_000,
        settings={"safetyBufferMonths": 3},
        balance=80_000_000,
        transactions=txns,
        goals=[],
    )
    a2 = assess_purchase(
        product=product,
        price=25_000_000,
        monthly_income=30_000_000,
        settings={"safetyBufferMonths": 3},
        balance=80_000_000,
        transactions=txns,
        goals=[],
    )
    assert a1 == a2
    assert a1["method_version"] == CURRENT_METHOD_VERSION


def test_insufficient_history_disables_fake_bootstrap_intervals():
    txns = [_make_txn(1, 5, 2_000_000, "expense", "other", "Lặt vặt")]
    dq = compute_data_quality(txns, monthly_income=0)
    assert dq["confidence"] == "low"
    assert len(dq["todo_list"]) >= 2

    b = bootstrap_cashflow_projection(txns, 10_000_000, horizon_months=6, user_id="u", as_of="2026-11-30")
    assert b["sufficient"] is False
    assert b["series"] == []


def test_anomalies_and_recurring_detection():
    today = dt.date.today()
    txns = [
        {"id": "a1", "title": "Cơm trưa", "amount": 50_000, "type": "expense", "category_id": "food", "date": (today - dt.timedelta(days=10)).isoformat(), "merchant": "Quán A"},
        {"id": "a2", "title": "Phở sáng", "amount": 55_000, "type": "expense", "category_id": "food", "date": (today - dt.timedelta(days=8)).isoformat(), "merchant": "Quán B"},
        {"id": "a3", "title": "Bún bò", "amount": 60_000, "type": "expense", "category_id": "food", "date": (today - dt.timedelta(days=6)).isoformat(), "merchant": "Quán C"},
        {"id": "a4", "title": "Cà phê", "amount": 45_000, "type": "expense", "category_id": "food", "date": (today - dt.timedelta(days=4)).isoformat(), "merchant": "Quán D"},
        {"id": "a5", "title": "Tiệc sinh nhật lớn", "amount": 4_500_000, "type": "expense", "category_id": "food", "date": (today - dt.timedelta(days=2)).isoformat(), "merchant": "Nhà hàng X"},
        {"id": "r1", "title": "Internet FPT", "amount": 250_000, "type": "expense", "category_id": "bills", "date": (today - dt.timedelta(days=60)).isoformat(), "merchant": "FPT Telecom"},
        {"id": "r2", "title": "Internet FPT", "amount": 250_000, "type": "expense", "category_id": "bills", "date": (today - dt.timedelta(days=30)).isoformat(), "merchant": "FPT Telecom"},
        {"id": "r3", "title": "Internet FPT", "amount": 250_000, "type": "expense", "category_id": "bills", "date": today.isoformat(), "merchant": "FPT Telecom"},
    ]
    res = detect_anomalies_and_recurring(txns)
    assert any(a["transaction_id"] == "a5" for a in res["anomalies"])
    assert any("fpt" in r["merchant_key"] for r in res["recurring"])


def test_whatif_is_read_only_and_recalculates(client, demo_auth):
    headers = demo_auth["headers"]
    before = client.get("/api/finance/snapshot", headers=headers).json()

    res = client.post(
        "/api/purchase/whatif",
        headers=headers,
        json={
            "monthlyIncome": 60_000_000,
            "monthlyExpenseDeltaPercent": -20.0,
            "goalContributionDelta": 0,
            "price": 27_990_000,
            "productId": "prod-macbook-air-m3",
        },
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["isUserAdjusted"] is True
    assert body["label"] == "Giả định do bạn chỉnh"
    assert body["monthlyIncome"] == 60_000_000
    assert body["assessment"]["decision"] in {"BUY", "WAIT", "AVOID"}
    assert len(body["evidence"]) >= 2

    after = client.get("/api/finance/snapshot", headers=headers).json()
    assert after["balance"] == before["balance"]
    assert after["profile"]["monthlyIncome"] == before["profile"]["monthlyIncome"]

    # Deterministic scenarios ordering: bad <= base <= good for net
    sc = deterministic_scenarios(30_000_000, 15_000_000, 50_000_000)
    assert sc[0]["monthly_net"] < sc[1]["monthly_net"] < sc[2]["monthly_net"]
