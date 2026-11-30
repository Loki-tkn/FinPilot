"""Pydantic schemas for Evidence, Verification, Methodology, Data Quality, Scenarios & What-if."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from app.schemas.common import CamelModel
from app.schemas.purchase import PurchaseAssessmentOut

SourceType = Literal["transaction", "goal", "profile", "reference"]
EvidenceKind = Literal["metric", "projection", "rule", "reference"]
EvidenceUnit = Literal["VND", "month", "percent", "count", "text"]
ConfidenceLevel = Literal["high", "medium", "low"]
VerificationStatus = Literal["passed", "repaired", "blocked"]


class SourceRef(CamelModel):
    type: SourceType
    id: str
    label: str | None = None


class Evidence(CamelModel):
    id: str
    kind: EvidenceKind
    claim_key: str
    label: str
    value: float | int | str
    unit: EvidenceUnit
    formula: str
    inputs: dict[str, float | int | str]
    sources: list[SourceRef] = Field(default_factory=list, max_length=20)
    as_of: str
    method_version: str
    assumptions: list[str] = Field(default_factory=list)
    confidence: ConfidenceLevel


class VerificationSummary(CamelModel):
    status: VerificationStatus
    orphan_numbers: int = 0
    reason: str | None = None


class MethodologyParamOut(CamelModel):
    name: str
    group: str
    label: str
    value: float | int | str
    unit: str
    type: Literal["heuristic", "policy", "user_setting"]
    rationale: str


class MethodologyOut(CamelModel):
    version: str
    disclaimer: str
    params: list[MethodologyParamOut]


class DataQualityComponentOut(CamelModel):
    key: str
    label: str
    score: int
    max_score: int
    detail: str


class DataQualityOut(CamelModel):
    score: int
    confidence: ConfidenceLevel
    is_sufficient: bool
    months_with_data: int
    uncategorized_ratio: float
    income_cv: float
    todo_list: list[str] = Field(default_factory=list)
    components: list[DataQualityComponentOut] = Field(default_factory=list)


class AnomalyOut(CamelModel):
    transaction_id: str
    title: str
    category: str
    amount: int
    date: str
    reason: str
    z_score: float


class RecurringExpenseOut(CamelModel):
    merchant_key: str
    title: str
    category: str
    average_amount: int
    avg_interval_days: float
    occurrences: int
    transaction_ids: list[str] = Field(default_factory=list)


class ScenarioPointOut(CamelModel):
    scenario: Literal["bad", "base", "good"]
    label: str
    monthly_income: int
    monthly_expense: int
    monthly_net: int
    balance_6m: int
    balance_12m: int


class ForecastBandPointOut(CamelModel):
    month: str
    p10: int
    p50: int
    p90: int


class BootstrapForecastOut(CamelModel):
    sufficient: bool
    horizon_months: int
    simulations: int
    seed_key: str
    p10_end_balance: int
    p50_end_balance: int
    p90_end_balance: int
    series: list[ForecastBandPointOut] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)


class FinanceInsightsOut(CamelModel):
    as_of: str
    method_version: str
    data_quality: DataQualityOut
    anomalies: list[AnomalyOut] = Field(default_factory=list)
    recurring: list[RecurringExpenseOut] = Field(default_factory=list)
    scenarios: list[ScenarioPointOut] = Field(default_factory=list)
    bootstrap_6m: BootstrapForecastOut
    bootstrap_12m: BootstrapForecastOut
    evidence: list[Evidence] = Field(default_factory=list)


class WhatIfInput(CamelModel):
    monthly_income: int | None = Field(default=None, ge=0, le=100_000_000_000)
    monthly_expense_delta_percent: float = Field(default=0.0, ge=-80.0, le=200.0)
    goal_contribution_delta: int = Field(default=0, ge=-100_000_000, le=100_000_000)
    price: int | None = Field(default=None, ge=1, le=100_000_000_000)
    product_id: str | None = Field(default=None, max_length=64)
    product_name: str | None = Field(default=None, max_length=200)
    intent: Literal["need", "want"] = "want"


class WhatIfOut(CamelModel):
    is_user_adjusted: bool = True
    label: str = "Giả định do bạn chỉnh"
    monthly_income: int
    monthly_expense: int
    monthly_net: int
    safety_buffer: int
    safe_to_spend: int
    assessment: PurchaseAssessmentOut | None = None
    scenarios: list[ScenarioPointOut] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)
