"""Methodology v1 – centralized, versioned financial rules and heuristics.

Every threshold, weight and scenario parameter used by ``purchase/engine.py``,
``finance/calculations.py`` and ``finance/analytics.py`` lives here so rules
are transparent, auditable and reproducible by ``method_version``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

ParamType = Literal["heuristic", "policy", "user_setting"]

CURRENT_METHOD_VERSION = "methodology-v1"


@dataclass(frozen=True)
class MethodologyParam:
    name: str
    group: str
    label: str
    value: float | int | str
    unit: str
    type: ParamType
    rationale: str


METHODOLOGY_V1_PARAMS: tuple[MethodologyParam, ...] = (
    # ── Quỹ khẩn cấp ───────────────────────────────────────────────────────────
    MethodologyParam(
        name="emergency_fund_min_months",
        group="emergency_fund",
        label="Quỹ khẩn cấp tối thiểu",
        value=3,
        unit="month",
        type="heuristic",
        rationale="Quy tắc kinh nghiệm phổ biến cho người đi làm có thu nhập tương đối ổn định là tối thiểu 3 tháng chi phí.",
    ),
    MethodologyParam(
        name="emergency_fund_ideal_months",
        group="emergency_fund",
        label="Quỹ khẩn cấp lý tưởng",
        value=6,
        unit="month",
        type="heuristic",
        rationale="Mức 6 tháng giúp chống chịu tốt hơn khi thu nhập biến động hoặc làm việc tự do.",
    ),
    MethodologyParam(
        name="default_safety_buffer_months",
        group="emergency_fund",
        label="Số tháng quỹ an toàn mặc định",
        value=3,
        unit="month",
        type="user_setting",
        rationale="Giá trị mặc định khi người dùng chưa chỉnh trong Cài đặt.",
    ),
    MethodologyParam(
        name="fallback_expense_to_income_ratio",
        group="emergency_fund",
        label="Hệ số ước lượng chi phí khi chưa có giao dịch",
        value=0.6,
        unit="ratio",
        type="heuristic",
        rationale="Khi lịch sử giao dịch trống, tạm ước lượng chi phí hàng tháng bằng 60% thu nhập khai báo.",
    ),
    # ── Tỷ lệ tiết kiệm & phân bổ ──────────────────────────────────────────────
    MethodologyParam(
        name="savings_rate_low_threshold",
        group="savings_rate",
        label="Ngưỡng tỷ lệ tiết kiệm thấp",
        value=10,
        unit="percent",
        type="heuristic",
        rationale="Dưới 10% thu nhập dễ bị tổn thương khi phát sinh chi phí đột xuất (heuristic tham khảo).",
    ),
    MethodologyParam(
        name="savings_rate_good_threshold",
        group="savings_rate",
        label="Ngưỡng tỷ lệ tiết kiệm khá",
        value=20,
        unit="percent",
        type="heuristic",
        rationale="Mức 20% gắn với quy tắc phân bổ 50/30/20 làm mốc cân bằng tham khảo.",
    ),
    MethodologyParam(
        name="savings_rate_strong_threshold",
        group="savings_rate",
        label="Ngưỡng tỷ lệ tiết kiệm tốt",
        value=30,
        unit="percent",
        type="user_setting",
        rationale="Mục tiêu tiết kiệm mặc định của FinPilot cho phép tích lũy nhanh hơn cho các mục tiêu lớn.",
    ),
    MethodologyParam(
        name="allocation_needs_percent",
        group="savings_rate",
        label="Tỷ trọng nhu cầu thiết yếu (50/30/20)",
        value=50,
        unit="percent",
        type="heuristic",
        rationale="Khung phân bổ tham khảo dành 50% thu nhập cho nhà ở, ăn uống, hóa đơn thiết yếu.",
    ),
    MethodologyParam(
        name="allocation_wants_percent",
        group="savings_rate",
        label="Tỷ trọng mong muốn (50/30/20)",
        value=30,
        unit="percent",
        type="heuristic",
        rationale="Khung phân bổ tham khảo dành 30% cho mua sắm, giải trí, du lịch.",
    ),
    MethodologyParam(
        name="allocation_future_percent",
        group="savings_rate",
        label="Tỷ trọng tương lai (50/30/20)",
        value=20,
        unit="percent",
        type="heuristic",
        rationale="Khung phân bổ tham khảo dành 20% cho quỹ dự phòng, mục tiêu và đầu tư.",
    ),
    # ── Quyết định mua (Purchase Coach) ────────────────────────────────────────
    MethodologyParam(
        name="purchase_base_score",
        group="purchase_decision",
        label="Điểm cơ sở đánh giá mua sắm",
        value=100,
        unit="score",
        type="policy",
        rationale="Bắt đầu từ 100 điểm và trừ dần theo rủi ro thanh khoản và áp lực thu nhập.",
    ),
    MethodologyParam(
        name="purchase_price_to_income_weight",
        group="purchase_decision",
        label="Hệ số phạt theo tỷ lệ giá / thu nhập",
        value=25,
        unit="score",
        type="policy",
        rationale="Mỗi lần giá vượt 1 tháng thu nhập sẽ trừ 25 điểm, tối đa 40 điểm.",
    ),
    MethodologyParam(
        name="purchase_price_to_income_cap",
        group="purchase_decision",
        label="Trần điểm trừ tỷ lệ giá / thu nhập",
        value=40,
        unit="score",
        type="policy",
        rationale="Giới hạn mức phạt đơn yếu tố để giữ cân bằng với số dư hiện có.",
    ),
    MethodologyParam(
        name="purchase_price_to_income_avoid_threshold",
        group="purchase_decision",
        label="Ngưỡng giá / thu nhập buộc cân nhắc AVOID",
        value=2.0,
        unit="ratio",
        type="policy",
        rationale="Nếu giá vượt quá 2 lần thu nhập tháng và điểm chưa cao (WAIT), chuyển sang AVOID để tránh áp lực kéo dài.",
    ),
    MethodologyParam(
        name="purchase_safety_buffer_buy_floor_ratio",
        group="purchase_decision",
        label="Hệ số bảo vệ quỹ an toàn cho quyết định BUY",
        value=0.9,
        unit="ratio",
        type="policy",
        rationale="Chỉ khuyến nghị BUY khi số dư sau mua vẫn đạt ít nhất 90% quỹ an toàn.",
    ),
    MethodologyParam(
        name="purchase_safety_buffer_comfort_ratio",
        group="purchase_decision",
        label="Hệ số vùng đệm an toàn thoải mái",
        value=1.3,
        unit="ratio",
        type="policy",
        rationale="Số dư sau mua cao hơn 1,3 lần quỹ an toàn giúp tránh sụt quỹ khi phát sinh chi phí nhỏ.",
    ),
    MethodologyParam(
        name="purchase_safety_buffer_half_ratio",
        group="purchase_decision",
        label="Ngưỡng suy giảm nặng quỹ an toàn",
        value=0.5,
        unit="ratio",
        type="policy",
        rationale="Nếu số dư sau mua tụt xuống dưới 50% quỹ an toàn, trừ mạnh 30 điểm rủi ro.",
    ),
    MethodologyParam(
        name="purchase_buy_score_threshold",
        group="purchase_decision",
        label="Ngưỡng điểm tối thiểu để BUY",
        value=68,
        unit="score",
        type="policy",
        rationale="Từ 68 điểm trở lên thể hiện khả năng chi trả lành mạnh sau khi giữ quỹ an toàn.",
    ),
    MethodologyParam(
        name="purchase_wait_score_threshold",
        group="purchase_decision",
        label="Ngưỡng điểm tối thiểu để WAIT",
        value=45,
        unit="score",
        type="policy",
        rationale="Từ 45 đến dưới 68 điểm cho thấy có thể cân nhắc mua nếu chờ tích lũy thêm.",
    ),
    MethodologyParam(
        name="purchase_need_bonus",
        group="purchase_decision",
        label="Điểm cộng cho nhu cầu thiết yếu",
        value=6,
        unit="score",
        type="heuristic",
        rationale="Ưu tiên nhẹ (+6 điểm) cho các món đồ phục vụ nhu cầu thiết yếu hoặc công việc.",
    ),
    MethodologyParam(
        name="purchase_want_penalty",
        group="purchase_decision",
        label="Điểm trừ cho khoản mong muốn",
        value=4,
        unit="score",
        type="heuristic",
        rationale="Giảm nhẹ (-4 điểm) đối với chi tiêu mong muốn để khuyến khích cân nhắc kỹ.",
    ),
    MethodologyParam(
        name="purchase_goal_delay_weight",
        group="purchase_decision",
        label="Hệ số phạt theo số tháng trễ mục tiêu",
        value=0.8,
        unit="score",
        type="policy",
        rationale="Trừ 0,8 điểm cho mỗi tháng mục tiêu ưu tiên bị chậm lại, tối đa 8 điểm.",
    ),
    MethodologyParam(
        name="purchase_min_monthly_savings_floor",
        group="purchase_decision",
        label="Sàn tiết kiệm tháng để tính số tháng chờ",
        value=500_000,
        unit="VND",
        type="policy",
        rationale="Tránh chia cho 0 hoặc số quá nhỏ khi ước lượng thời gian tích lũy.",
    ),
    # ── Chất lượng dữ liệu & Bất thường ────────────────────────────────────────
    MethodologyParam(
        name="data_quality_min_months",
        group="data_quality",
        label="Số tháng dữ liệu tối thiểu để tin cậy cao",
        value=3,
        unit="month",
        type="policy",
        rationale="Cần tối thiểu 3 tháng giao dịch để trung bình thu chi không bị lệch bởi một tháng cá biệt.",
    ),
    MethodologyParam(
        name="data_quality_high_threshold",
        group="data_quality",
        label="Ngưỡng điểm chất lượng dữ liệu High",
        value=75,
        unit="score",
        type="policy",
        rationale="Điểm từ 75/100 trở lên tương ứng độ tin cậy cao.",
    ),
    MethodologyParam(
        name="data_quality_medium_threshold",
        group="data_quality",
        label="Ngưỡng điểm chất lượng dữ liệu Medium",
        value=50,
        unit="score",
        type="policy",
        rationale="Điểm từ 50–74/100 tương ứng độ tin cậy trung bình, cần lưu ý giả định.",
    ),
    MethodologyParam(
        name="data_quality_insufficient_threshold",
        group="data_quality",
        label="Ngưỡng tối thiểu tránh INSUFFICIENT_DATA",
        value=25,
        unit="score",
        type="policy",
        rationale="Dưới 25 điểm (hoặc không có thu nhập lẫn giao dịch) sẽ trả về INSUFFICIENT_DATA.",
    ),
    MethodologyParam(
        name="anomaly_iqr_multiplier",
        group="anomaly_detection",
        label="Hệ số IQR phát hiện giao dịch bất thường",
        value=1.5,
        unit="ratio",
        type="heuristic",
        rationale="Sử dụng quy tắc Tukey (Q3 + 1.5*IQR) hoặc z-score log >= 2.0 trong cùng danh mục.",
    ),
    MethodologyParam(
        name="anomaly_log_zscore_threshold",
        group="anomaly_detection",
        label="Ngưỡng z-score trên log số tiền",
        value=2.0,
        unit="score",
        type="heuristic",
        rationale="Bắt các khoản chi lệch hơn 2 độ lệch chuẩn trên thang log để giảm nhiễu do phân phối lệch phải.",
    ),
    MethodologyParam(
        name="recurring_interval_min_days",
        group="anomaly_detection",
        label="Chu kỳ tối thiểu khoản chi định kỳ",
        value=25,
        unit="count",
        type="heuristic",
        rationale="Khoảng cách trung bình từ 25–35 ngày giữa các giao dịch cùng merchant/tiêu đề được xem là định kỳ hàng tháng.",
    ),
    MethodologyParam(
        name="recurring_interval_max_days",
        group="anomaly_detection",
        label="Chu kỳ tối đa khoản chi định kỳ",
        value=35,
        unit="count",
        type="heuristic",
        rationale="Cho phép sai số ngày thanh toán giữa các tháng (28–31 ngày).",
    ),
    # ── Kịch bản & Bootstrap ───────────────────────────────────────────────────
    MethodologyParam(
        name="scenario_bad_income_delta",
        group="scenarios",
        label="Biến động thu nhập kịch bản xấu",
        value=-0.15,
        unit="ratio",
        type="heuristic",
        rationale="Giả định thu nhập giảm 15% (ví dụ giảm thưởng/freelance).",
    ),
    MethodologyParam(
        name="scenario_bad_expense_delta",
        group="scenarios",
        label="Biến động chi tiêu kịch bản xấu",
        value=0.15,
        unit="ratio",
        type="heuristic",
        rationale="Giả định chi tiêu tăng 15% do phát sinh ngoài kế hoạch.",
    ),
    MethodologyParam(
        name="scenario_good_income_delta",
        group="scenarios",
        label="Biến động thu nhập kịch bản tốt",
        value=0.10,
        unit="ratio",
        type="heuristic",
        rationale="Giả định thu nhập tăng 10% nhờ tăng thu phụ hoặc thưởng.",
    ),
    MethodologyParam(
        name="scenario_good_expense_delta",
        group="scenarios",
        label="Biến động chi tiêu kịch bản tốt",
        value=-0.10,
        unit="ratio",
        type="heuristic",
        rationale="Giả định tiết chế được 10% chi tiêu không thiết yếu.",
    ),
    MethodologyParam(
        name="bootstrap_simulations",
        group="scenarios",
        label="Số lần mô phỏng Bootstrap",
        value=1000,
        unit="count",
        type="policy",
        rationale="Chạy 1.000 lượt lấy mẫu có hoàn lại với seed cố định theo (user_id, as_of) để ước lượng P10/P50/P90.",
    ),
)

METHODOLOGY_V1: dict[str, MethodologyParam] = {
    param.name: param for param in METHODOLOGY_V1_PARAMS
}


def param_value(name: str, version: str = CURRENT_METHOD_VERSION) -> Any:
    if version != CURRENT_METHOD_VERSION:
        raise ValueError(f"Unsupported methodology version: {version}")
    return METHODOLOGY_V1[name].value


def get_methodology(version: str = CURRENT_METHOD_VERSION) -> dict[str, Any]:
    if version != CURRENT_METHOD_VERSION:
        raise ValueError(f"Unsupported methodology version: {version}")
    return {
        "version": CURRENT_METHOD_VERSION,
        "disclaimer": (
            "Các ngưỡng mang tính tham khảo/heuristic để hỗ trợ ra quyết định cá nhân, "
            "không phải lời khuyên đầu tư hay chuẩn tài chính bắt buộc."
        ),
        "params": [
            {
                "name": p.name,
                "group": p.group,
                "label": p.label,
                "value": p.value,
                "unit": p.unit,
                "type": p.type,
                "rationale": p.rationale,
            }
            for p in METHODOLOGY_V1_PARAMS
        ],
    }
