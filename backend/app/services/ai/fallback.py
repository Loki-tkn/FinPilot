"""Deterministic coach used when Gemini is unavailable or blocked by the verifier.

Uses the exact same backend tools, Evidence objects, and Vietnamese slot
renderer as Gemini mode so numbers, formulas, and citations stay 100% consistent.
"""

from __future__ import annotations

import datetime as dt
import json
import logging
import re
import time
from typing import Any

from sqlalchemy.orm import Session

from app.methodology.v1 import param_value
from app.models import User
from app.schemas.evidence import Evidence, SourceRef, VerificationSummary
from app.services.ai.evidence import make_evidence
from app.services.ai.purchase_intent import detect_purchase_intent
from app.services.ai.tools import execute_tool_with_evidence
from app.services.ai.verifier import verify_and_render

logger = logging.getLogger("finpilot.coach")

# Literal (non-financial) text such as the user's name or a product name is injected with
# {{key}} markers *after* verification, so digits inside names ("Trần Văn 2005",
# "Dell XPS 13") are never mistaken for unsupported financial figures.
_LITERAL_RE = re.compile(r"\{\{([a-z_]+)\}\}")

EXAMPLE_PURCHASE_QUESTION = "Tôi có nên mua iPhone 16 Pro Max giá 34 triệu?"

# Used only if a template still fails verification. Every number is an evidence slot, so it
# cannot fabricate figures; slots without evidence are dropped by the verifier.
SAFE_TEMPLATE = (
    "Mình chưa thể đưa ra câu trả lời chi tiết có số liệu đã kiểm chứng cho câu hỏi này.\n\n"
    "Số liệu tài chính hiện có của bạn:\n"
    "• Số dư: [[balance]]\n"
    "• Thu nhập tháng: [[monthly_income]]\n"
    "• Chi tiêu tháng: [[monthly_expense]]\n"
    "• Có thể chi tiêu an toàn: [[safe_to_spend]]\n\n"
    "Bạn hãy hỏi cụ thể hơn (ví dụ kèm tên sản phẩm và giá), hoặc cập nhật thu nhập và giao dịch "
    "để mình phân tích chính xác hơn."
)

# Final fallback when not even basic evidence exists. Contains no numbers at all.
NO_EVIDENCE_REPLY = (
    "Mình chưa có đủ dữ liệu tài chính đã kiểm chứng để trả lời câu hỏi này. "
    "Hãy cập nhật thu nhập hằng tháng trong Cài đặt và thêm vài giao dịch gần đây, "
    "sau đó hỏi lại để mình phân tích dựa trên số liệu thật của bạn."
)

STARTERS = [
    "Tháng này tôi chi tiêu thế nào?",
    "Làm sao để tiết kiệm 30% thu nhập?",
    "Tôi có nên mua iPhone 16 Pro Max?",
    "Mục tiêu du lịch Nhật Bản của tôi ổn không?",
    "Phân bổ thu nhập thế nào là hợp lý?",
]

INTENT_KEYWORDS: list[tuple[str, list[str], list[str]]] = [
    (
        "greeting",
        ["xin chào", "chào", "hello", "hi", "hey"],
        [
            "Chi tiêu tháng này có gì bất thường?",
            "Tôi đang tiến độ mục tiêu thế nào?",
            "Gợi ý cách phân bổ thu nhập",
        ],
    ),
    (
        "purchase",
        ["có nên mua", "nên mua", "mua iphone", "mua macbook", "sắm", "mua gì", "mua được không"],
        [
            "Tôi có nên mua iPhone 16 Pro Max?",
            "Quỹ an toàn của tôi nên là bao nhiêu?",
            "Mở Purchase Coach giúp tôi",
        ],
    ),
    (
        "spending",
        ["chi tiêu", "chi nhiều", "tiêu nhiều", "ăn uống", "mua sắm", "bất thường", "ngân sách"],
        [
            "Làm sao giảm chi tiêu ăn uống?",
            "Tỷ lệ tiết kiệm của tôi ổn chưa?",
            "Tôi nên đặt hạn mức cho danh mục nào?",
        ],
    ),
    (
        "savings",
        ["tiết kiệm", "để dành", "quỹ an toàn", "khẩn cấp"],
        [
            "Tôi nên góp bao nhiêu cho mục tiêu?",
            "Quỹ khẩn cấp nên để ở đâu?",
            "Tôi có nên đầu tư phần tiết kiệm?",
        ],
    ),
    (
        "goals",
        ["mục tiêu", "tiến độ", "du lịch", "nhật bản", "macbook", "ielts", "đặt cọc"],
        [
            "Tôi có nên mua iPhone 16 Pro Max?",
            "Tăng mức góp mục tiêu thêm bao nhiêu?",
            "Mục tiêu nào nên ưu tiên trước?",
        ],
    ),
    (
        "allocation",
        ["phân bổ", "50/30/20", "chia thu nhập", "hợp lý"],
        [
            "Chi tiêu cố định của tôi có cao quá không?",
            "Tôi nên tăng tỷ lệ tiết kiệm thế nào?",
            "Mục tiêu nào nên ưu tiên trước?",
        ],
    ),
    (
        "income",
        ["tăng thu nhập", "lương", "freelance", "thu nhập thêm", "kiếm thêm"],
        [
            "Tôi nên đầu tư vào kỹ năng gì?",
            "Phân bổ thu nhập thế nào là hợp lý?",
            "Tôi đang tiến độ mục tiêu thế nào?",
        ],
    ),
]

DEFAULT_SUGGESTIONS = [
    "Chi tiêu tháng này có gì bất thường?",
    "Làm sao để tiết kiệm 30% thu nhập?",
    "Tôi có nên mua iPhone 16 Pro Max?",
]


def _matches(message: str, keyword: str) -> bool:
    if re.fullmatch(r"[a-z0-9 ]+", keyword):
        # Unicode-aware boundaries: "hi" must not match inside Vietnamese words like "hiện".
        return re.search(rf"(?<!\w){re.escape(keyword)}(?!\w)", message) is not None
    return keyword in message


def classify_intent(message: str) -> tuple[str, list[str]]:
    normalized = message.lower()
    for intent_id, keywords, suggestions in INTENT_KEYWORDS:
        if any(_matches(normalized, kw) for kw in keywords):
            return intent_id, list(suggestions)
    return "fallback", list(DEFAULT_SUGGESTIONS)


def suggest_for_message(message: str) -> list[str]:
    _, suggestions = classify_intent(message)
    return suggestions


def _run_tool_logged(
    name: str,
    args: dict[str, Any],
    db: Session,
    user: User,
    cache: dict[str, tuple[dict[str, Any], list[Evidence]]],
    tool_logs: list[dict[str, Any]],
) -> tuple[dict[str, Any], list[Evidence]]:
    started = time.perf_counter()
    result, ev_list, _ = execute_tool_with_evidence(name, args, db, user, cache=cache)
    duration_ms = max(0, int((time.perf_counter() - started) * 1000))
    serialized = json.dumps(result, ensure_ascii=False, default=str)
    truncated = len(serialized) > 16_000
    stored_result = {"truncated": True, "preview": serialized[:4000]} if truncated else result
    tool_logs.append(
        {
            "tool_name": name,
            "args_json": args,
            "result_json": stored_result,
            "truncated": truncated,
            "evidence_ids": [ev.id for ev in ev_list],
            "duration_ms": duration_ms,
        }
    )
    return result, ev_list


def _slot_map_by_claim(evidence_list: list[Evidence]) -> dict[str, Evidence]:
    mapping: dict[str, Evidence] = {}
    for ev in evidence_list:
        if ev.claim_key not in mapping:
            mapping[ev.claim_key] = ev
    return mapping


def _literal_marker(index: int) -> str:
    # Letters only, so the verifier's number regex can never match inside a marker.
    letters = ""
    index += 1
    while index:
        index, rem = divmod(index - 1, 26)
        letters = chr(ord("a") + rem) + letters
    return f"zzlit{letters}zz"


def _verify_template(
    template: str,
    by_claim: dict[str, Evidence],
    *,
    caveats: list[str],
    allowed_texts: list[str] | None,
    literals: dict[str, str],
):
    markers: dict[str, str] = {}

    def _swap(match: re.Match[str]) -> str:
        key = match.group(1)
        if key not in literals:
            return ""
        marker = markers.setdefault(key, _literal_marker(len(markers)))
        return marker

    masked = _LITERAL_RE.sub(_swap, template)
    used_keys = re.findall(r"\[\[([A-Za-z0-9_\-]+)\]\]", masked)
    used_slots = [k for k in dict.fromkeys(used_keys) if k in by_claim]
    res = verify_and_render(
        "",
        by_claim,
        allowed_texts=allowed_texts,
        already_parsed={"answer": masked, "used_evidence": used_slots, "caveats": list(caveats)},
    )
    if res.ok:
        text = res.rendered_text
        for key, marker in markers.items():
            text = text.replace(marker, literals[key])
        res.rendered_text = text.strip()
    return res


def _render_from_template(
    template: str,
    evidence_list: list[Evidence],
    *,
    caveats: list[str] | None = None,
    allowed_texts: list[str] | None = None,
    verification_reason: str | None = None,
    literals: dict[str, str] | None = None,
) -> tuple[str, list[Evidence], list[str], VerificationSummary]:
    """Render a slot template; guaranteed to return a non-empty Vietnamese reply."""
    by_claim = _slot_map_by_claim(evidence_list)
    caveat_list = list(caveats or [])
    lit = {k: str(v) for k, v in (literals or {}).items()}
    res = _verify_template(
        template, by_claim, caveats=caveat_list, allowed_texts=allowed_texts, literals=lit
    )
    block_reason = verification_reason
    if not res.ok or not res.rendered_text:
        # A template should never fail; if it does, log it loudly and degrade to a safe,
        # evidence-only answer instead of returning an empty message.
        logger.warning(
            "Coach template failed verification (%s, orphans=%s); using safe template.",
            res.error_reason,
            res.orphan_tokens,
        )
        block_reason = verification_reason or res.error_reason or "template_blocked"
        res = _verify_template(
            SAFE_TEMPLATE, by_claim, caveats=caveat_list, allowed_texts=None, literals={}
        )
        if not res.ok or not res.used_evidence:
            return (
                NO_EVIDENCE_REPLY,
                [],
                caveat_list,
                VerificationSummary(status="blocked", orphan_numbers=0, reason=block_reason),
            )
    if block_reason:
        summary = VerificationSummary(status="blocked", orphan_numbers=0, reason=block_reason)
    else:
        summary = res.verification
    return res.rendered_text, res.used_evidence, res.caveats, summary


def build_reply_with_evidence(
    db: Session,
    user: User,
    message: str,
    *,
    verification_reason: str | None = None,
    previous_user_text: str | None = None,
) -> tuple[str, list[str], list[Evidence], list[str], VerificationSummary, list[dict[str, Any]]]:
    """Build a deterministic reply backed by backend tools and Evidence objects."""
    cache: dict[str, tuple[dict[str, Any], list[Evidence]]] = {}
    tool_logs: list[dict[str, Any]] = []
    all_evidence: list[Evidence] = []
    caveats: list[str] = []

    ov_res, ov_ev = _run_tool_logged("get_finance_overview", {}, db, user, cache, tool_logs)
    all_evidence.extend(ov_ev)

    ins_res, ins_ev = _run_tool_logged("get_financial_insights", {}, db, user, cache, tool_logs)
    all_evidence.extend(ins_ev)
    dq = ins_res.get("dataQuality") or {}
    if dq.get("confidence") != "high" and dq.get("todoList"):
        caveats.extend(dq["todoList"][:2])

    intent_id, suggestions = classify_intent(message)
    purchase_info = detect_purchase_intent(db, message, previous_user_text=previous_user_text)
    if purchase_info["is_purchase"]:
        intent_id = "purchase"
        suggestions = next(list(s) for key, _kw, s in INTENT_KEYWORDS if key == "purchase")

    today_iso = dt.date.today().isoformat()
    profile_src = [SourceRef(type="profile", id=user.id, label="Hồ sơ tài chính")]
    allowed_texts: list[str] = []
    # Free text (names) is inserted after verification; see _LITERAL_RE.
    literals: dict[str, str] = {
        "user_name": user.name,
        "example_question": EXAMPLE_PURCHASE_QUESTION,
    }

    if intent_id == "purchase":
        price = purchase_info.get("price")
        product = purchase_info.get("product")
        if product:
            allowed_texts.append(product.name)
        if price and price > 0:
            sim_args = {
                "product_name": product.name
                if product
                else (purchase_info.get("product_phrase") or "Sản phẩm đang cân nhắc"),
                "price": int(price),
                "intent": product.intent if product else "want",
            }
            sim_res, sim_ev = _run_tool_logged("simulate_purchase", sim_args, db, user, cache, tool_logs)
            all_evidence.extend(sim_ev)

            decision = sim_res.get("decision", "INSUFFICIENT_DATA")
            pname = sim_res.get("productName", "Sản phẩm")
            literals["product_name"] = pname
            price_note = (
                " (giá tham khảo trong danh mục, nhắn kèm giá thực tế để tính chính xác hơn)"
                if purchase_info.get("price_source") == "catalog"
                else ""
            )
            if decision == "INSUFFICIENT_DATA":
                template = (
                    "Chưa đủ dữ liệu để kết luận có nên mua {{product_name}} ([[purchase_price]]) hay không.\n\n"
                    "• Kết luận: [[purchase_decision]] (điểm an toàn: [[purchase_score]]).\n"
                    "• Vui lòng cập nhật thu nhập hoặc thêm giao dịch gần đây để tính quỹ an toàn chính xác.\n\n"
                    "Lưu ý: đây là gợi ý tham khảo, không phải lời khuyên đầu tư."
                )
            else:
                goal_line = ""
                if any(ev.claim_key == "purchase_goal_delay_months" for ev in sim_ev):
                    goal_line = "\n• Mục tiêu ưu tiên có thể chậm khoảng [[purchase_goal_delay_months]]."
                wait_line = ""
                if decision != "BUY":
                    wait_line = "\n• Thời gian chờ gợi ý: [[purchase_wait_months]] (tiết kiệm [[purchase_monthly_savings]]/tháng)."
                template = (
                    f"Kết quả mô phỏng mua {{{{product_name}}}} giá [[purchase_price]]{price_note}: **[[purchase_decision]]** "
                    "(điểm an toàn: [[purchase_score]]).\n\n"
                    "• Số dư còn lại sau mua: [[purchase_remaining_after]] (quỹ an toàn yêu cầu: [[purchase_safety_buffer]]).\n"
                    "• Tỷ trọng giá trị món đồ so với thu nhập tháng: [[purchase_percent_of_income]]."
                    f"{wait_line}{goal_line}\n\n"
                    "Lưu ý: đây là gợi ý tham khảo, không phải lời khuyên đầu tư."
                )
        else:
            _, goals_ev = _run_tool_logged("get_goals", {}, db, user, cache, tool_logs)
            all_evidence.extend(goals_ev)
            has_goal = any(ev.claim_key == "priority_goal_remaining" for ev in goals_ev)
            goal_sentence = (
                "2. Tác động mục tiêu – mục tiêu gần nhất hiện còn thiếu [[priority_goal_remaining]].\n"
                if has_goal
                else "2. Tác động mục tiêu – kiểm tra tiến độ các mục tiêu đang hoạt động.\n"
            )
            template = (
                "Để đánh giá chính xác bạn có nên mua món đồ này hay không, mình cần biết mức giá dự kiến (VND).\n\n"
                "1. Khả năng chi trả – sau mua cần giữ quỹ an toàn [[safety_buffer_months]] (~[[safety_buffer]]). Hiện bạn còn [[safe_to_spend]] có thể chi an toàn.\n"
                f"{goal_sentence}"
                "3. Thời điểm – hãy nhắn kèm tên sản phẩm và giá (ví dụ: \"{{example_question}}\") hoặc quét tại Purchase Coach.\n\n"
                "Lưu ý: đây là gợi ý tham khảo."
            )

    elif intent_id == "greeting":
        template = (
            "Chào {{user_name}} 👋 Mình là FinPilot Coach.\n\n"
            "Tóm tắt tháng này:\n"
            "• Số dư: [[balance]]\n"
            "• Thu nhập: [[monthly_income]]\n"
            "• Chi tiêu: [[monthly_expense]]\n"
            "• Tiết kiệm ròng: [[monthly_net]] ([[savings_rate_percent]])\n\n"
            "Bạn muốn mình phân tích khoản chi nào trước?"
        )

    elif intent_id == "spending":
        sp_res, sp_ev = _run_tool_logged("get_spending_summary", {}, db, user, cache, tool_logs)
        all_evidence.extend(sp_ev)
        monthly_income = int(ov_res.get("monthlyIncome") or 0)
        monthly_expense = int(ov_res.get("monthlyExpense") or 0)
        exp_ratio = round((monthly_expense / monthly_income * 100), 1) if monthly_income else 0.0
        reduction = round(monthly_expense * 0.12)
        all_evidence.extend(
            [
                make_evidence(
                    tool="get_spending_summary",
                    kind="metric",
                    claim_key="expense_to_income_ratio",
                    label="Tỷ lệ chi tiêu trên thu nhập tháng",
                    value=exp_ratio,
                    unit="percent",
                    formula="(monthly_expense / monthly_income) * 100",
                    inputs={"monthly_expense": monthly_expense, "monthly_income": monthly_income},
                    sources=profile_src,
                    as_of=today_iso,
                    confidence=dq.get("confidence", "medium"),
                ),
                make_evidence(
                    tool="get_spending_summary",
                    kind="projection",
                    claim_key="spending_cut_suggestion_amount",
                    label="Mức tăng quỹ dự phòng nếu giảm chi không thiết yếu",
                    value=reduction,
                    unit="VND",
                    formula="monthly_expense * 0.12",
                    inputs={"monthly_expense": monthly_expense},
                    sources=profile_src,
                    as_of=today_iso,
                    assumptions=["Ước lượng thận trọng khi tiết giảm chi tiêu không thiết yếu."],
                    confidence="medium",
                ),
            ]
        )
        has_top = any(ev.claim_key == "top_category_amount" for ev in sp_ev)
        top_line = (
            "Danh mục chi lớn nhất là [[top_category_label]] với [[top_category_amount]] ([[top_category_share]] tổng chi tiêu).\n\n"
            if has_top
            else "Tháng này chưa ghi nhận giao dịch chi tiêu nào theo danh mục.\n\n"
        )
        anom_line = (
            "• Phát hiện [[anomaly_count]] giao dịch bất thường cần rà soát.\n"
            if any(ev.claim_key == "anomaly_count" for ev in ins_ev)
            else ""
        )
        template = (
            "Tháng này bạn đã chi [[monthly_expense]], tương đương [[expense_to_income_ratio]] thu nhập.\n\n"
            f"{top_line}"
            "• Tỷ lệ tiết kiệm hiện tại: [[savings_rate_percent]] (mục tiêu: [[savings_target_percent]])\n"
            "• Bạn còn khoảng [[safe_to_spend]] có thể chi tiêu an toàn\n"
            f"{anom_line}\n"
            "Gợi ý: tiết giảm chi tiêu không thiết yếu có thể tăng quỹ dự phòng thêm khoảng [[spending_cut_suggestion_amount]]/tháng."
        )

    elif intent_id == "savings":
        _, goals_ev = _run_tool_logged("get_goals", {}, db, user, cache, tool_logs)
        all_evidence.extend(goals_ev)
        balance = int(ov_res.get("balance") or 0)
        safety_buffer = int(ov_res.get("safetyBuffer") or 0)
        gap = max(0, safety_buffer - balance)
        if gap > 0:
            all_evidence.append(
                make_evidence(
                    tool="get_finance_overview",
                    kind="metric",
                    claim_key="safety_buffer_gap",
                    label="Phần còn thiếu so với quỹ an toàn",
                    value=gap,
                    unit="VND",
                    formula="max(0, safety_buffer - balance)",
                    inputs={"safety_buffer": safety_buffer, "balance": balance},
                    sources=profile_src,
                    as_of=today_iso,
                    confidence=dq.get("confidence", "medium"),
                )
            )
            buffer_phrase = "còn thiếu [[safety_buffer_gap]] so với quỹ an toàn"
        else:
            buffer_phrase = "đang bao phủ đầy đủ quỹ an toàn (đạt [[emergency_fund_months]] chi phí)"

        goal_step = (
            "3. Tự động góp [[priority_goal_monthly]] mỗi tháng cho mục tiêu [[priority_goal_name]]."
            if any(ev.claim_key == "priority_goal_monthly" for ev in goals_ev)
            else "3. Thiết lập mức góp hàng tháng tự động cho mục tiêu ưu tiên."
        )
        template = (
            "Mục tiêu tiết kiệm của bạn là [[savings_target_percent]] thu nhập, hiện tại đạt [[savings_rate_percent]].\n\n"
            "• Thu nhập tháng: [[monthly_income]]\n• Chi tiêu tháng: [[monthly_expense]]\n• Còn lại: [[monthly_net]]\n\n"
            f"Quỹ an toàn khuyến nghị [[safety_buffer_months]] chi phí, khoảng [[safety_buffer]]. Số dư hiện tại [[balance]] {buffer_phrase}.\n\n"
            "Ba việc nên làm ngay:\n"
            "1. Trích [[monthly_net]] sang tài khoản tiết kiệm khi nhận lương.\n"
            "2. Giữ quỹ khẩn cấp tách riêng.\n"
            f"{goal_step}"
        )

    elif intent_id == "goals":
        goals_res, goals_ev = _run_tool_logged("get_goals", {}, db, user, cache, tool_logs)
        all_evidence.extend(goals_ev)
        if goals_res.get("goals"):
            template = (
                "Mục tiêu gần nhất của bạn là [[priority_goal_name]]: đã tích luỹ [[priority_goal_saved]] / [[priority_goal_target]] "
                "([[priority_goal_progress]]), còn thiếu [[priority_goal_remaining]] và còn [[priority_goal_months_left]] tới hạn.\n\n"
                "Với mức góp hiện tại [[priority_goal_monthly]]/tháng, dự kiến cần khoảng [[priority_goal_months_needed]] để hoàn thành.\n\n"
                "Lưu ý: đây là ước lượng tham khảo theo mức góp hiện tại."
            )
        else:
            template = (
                "Hiện bạn chưa có mục tiêu tiết kiệm nào. Với số tiền có thể chi an toàn [[safe_to_spend]] "
                "và tiết kiệm ròng [[monthly_net]]/tháng, bạn có thể tạo mục tiêu đầu tiên trong trang Mục tiêu."
            )

    elif intent_id == "allocation":
        monthly_income = int(ov_res.get("monthlyIncome") or 0)
        needs_pct = int(param_value("allocation_needs_percent"))
        wants_pct = int(param_value("allocation_wants_percent"))
        future_pct = int(param_value("allocation_future_percent"))
        all_evidence.extend(
            [
                make_evidence(
                    tool="get_finance_overview",
                    kind="rule",
                    claim_key="allocation_need_budget",
                    label=f"Ngân sách nhu cầu thiết yếu ({needs_pct}%)",
                    value=round(monthly_income * needs_pct / 100),
                    unit="VND",
                    formula=f"monthly_income * {needs_pct}%",
                    inputs={"monthly_income": monthly_income, "percent": needs_pct},
                    sources=profile_src,
                    as_of=today_iso,
                    assumptions=["Theo khung phân bổ tham khảo 50/30/20."],
                    confidence="medium",
                ),
                make_evidence(
                    tool="get_finance_overview",
                    kind="rule",
                    claim_key="allocation_want_budget",
                    label=f"Ngân sách mong muốn ({wants_pct}%)",
                    value=round(monthly_income * wants_pct / 100),
                    unit="VND",
                    formula=f"monthly_income * {wants_pct}%",
                    inputs={"monthly_income": monthly_income, "percent": wants_pct},
                    sources=profile_src,
                    as_of=today_iso,
                    assumptions=["Theo khung phân bổ tham khảo 50/30/20."],
                    confidence="medium",
                ),
                make_evidence(
                    tool="get_finance_overview",
                    kind="rule",
                    claim_key="allocation_future_budget",
                    label=f"Ngân sách tương lai & tiết kiệm ({future_pct}%)",
                    value=round(monthly_income * future_pct / 100),
                    unit="VND",
                    formula=f"monthly_income * {future_pct}%",
                    inputs={"monthly_income": monthly_income, "percent": future_pct},
                    sources=profile_src,
                    as_of=today_iso,
                    assumptions=["Theo khung phân bổ tham khảo 50/30/20."],
                    confidence="medium",
                ),
            ]
        )
        template = (
            "Với thu nhập khoảng [[monthly_income]]/tháng, bạn có thể tham khảo khung phân bổ 50/30/20:\n\n"
            "• Nhu cầu thiết yếu (50% nhu cầu): [[allocation_need_budget]]\n"
            "• Mong muốn (30% mong muốn): [[allocation_want_budget]]\n"
            "• Tương lai & dự phòng (20% tương lai): [[allocation_future_budget]]\n\n"
            "Hiện tại bạn tiết kiệm [[savings_rate_percent]] (mục tiêu [[savings_target_percent]]). "
            "Lưu ý: đây là gợi ý tham khảo, không phải lời khuyên đầu tư."
        )

    elif intent_id == "income":
        template = (
            "Thu nhập tháng này của bạn là [[monthly_income]] và số tiền có thể chi an toàn là [[safe_to_spend]].\n\n"
            "Để tối ưu dòng tiền khi tăng thu nhập:\n"
            "1. Giữ tỷ lệ tiết kiệm tối thiểu bằng hoặc cao hơn mục tiêu [[savings_target_percent]] hiện tại (đang đạt [[savings_rate_percent]]).\n"
            "2. Ưu tiên lấp đầy quỹ an toàn [[safety_buffer]] ([[safety_buffer_months]]) trước khi nâng chi tiêu cố định.\n"
            "3. Phân bổ phần thu nhập tăng thêm cho các mục tiêu ưu tiên."
        )

    else:
        template = (
            "Đây là bức tranh tài chính hiện tại của bạn:\n\n"
            "• Số dư: [[balance]]\n"
            "• Thu nhập tháng: [[monthly_income]]\n"
            "• Chi tiêu tháng: [[monthly_expense]]\n"
            "• Tiết kiệm ròng: [[monthly_net]] ([[savings_rate_percent]])\n"
            "• Có thể chi tiêu an toàn: [[safe_to_spend]]\n\n"
            "Bạn có thể hỏi mình về chi tiêu, tiết kiệm, mục tiêu hoặc một món đồ cụ thể kèm giá trước khi mua."
        )

    rendered, used_ev, final_caveats, verification = _render_from_template(
        template,
        all_evidence,
        caveats=caveats,
        allowed_texts=allowed_texts,
        verification_reason=verification_reason,
        literals=literals,
    )
    return rendered, suggestions, used_ev, final_caveats, verification, tool_logs


def build_reply(db: Session, user: User, message: str) -> tuple[str, list[str]]:
    rendered, suggestions, *_ = build_reply_with_evidence(db, user, message)
    return rendered, suggestions


def welcome_with_evidence(
    db: Session, user: User
) -> tuple[str, list[str], list[Evidence], list[str], VerificationSummary, list[dict[str, Any]]]:
    cache: dict[str, tuple[dict[str, Any], list[Evidence]]] = {}
    tool_logs: list[dict[str, Any]] = []
    _, ov_ev = _run_tool_logged("get_finance_overview", {}, db, user, cache, tool_logs)
    template = (
        "Chào {{user_name}} 👋 Mình là FinPilot Coach. Mình đã đọc dữ liệu tài chính của bạn.\n\n"
        "Tháng này bạn đã tiết kiệm [[monthly_net]] ([[savings_rate_percent]]), "
        "và còn khoảng [[safe_to_spend]] có thể chi tiêu an toàn.\n\n"
        "Bạn muốn mình phân tích điều gì trước?"
    )
    rendered, used_ev, caveats, verification = _render_from_template(
        template, ov_ev, literals={"user_name": user.name}
    )
    return rendered, STARTERS[:3], used_ev, caveats, verification, tool_logs


def welcome(db: Session, user: User) -> tuple[str, list[str]]:
    rendered, suggestions, *_ = welcome_with_evidence(db, user)
    return rendered, suggestions
