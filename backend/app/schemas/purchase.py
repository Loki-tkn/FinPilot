from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from app.schemas.common import CamelModel
from app.schemas.finance import FinanceSnapshot
from app.schemas.product import ProductOut

PurchaseDecision = Literal["BUY", "WAIT", "AVOID", "INSUFFICIENT_DATA"]


class PurchaseAnalysisInput(CamelModel):
    product_id: str | None = Field(default=None, max_length=64)
    product: ProductOut | None = None
    price: int = Field(ge=1, le=100_000_000_000)

    @model_validator(mode="after")
    def _need_product(self) -> "PurchaseAnalysisInput":
        if not self.product_id and not self.product:
            raise ValueError("Cần productId hoặc thông tin sản phẩm.")
        return self


class PurchaseReasonOut(CamelModel):
    tone: Literal["positive", "negative", "neutral"]
    text: str


class GoalImpactOut(CamelModel):
    goal_id: str
    goal_name: str
    delay_months: int
    color: str


class AffordabilityOut(CamelModel):
    price: int
    balance: int
    remaining_after: int
    safety_buffer: int
    shortfall: int
    percent_of_balance: float
    percent_of_income: float
    monthly_savings: int
    months_to_save: int


class ProjectionPointOut(CamelModel):
    month: str
    buy_now: int
    wait: int


class PurchaseAssessmentOut(CamelModel):
    decision: PurchaseDecision
    score: int
    headline: str
    summary: str
    reasons: list[PurchaseReasonOut]
    affordability: AffordabilityOut
    goal_impacts: list[GoalImpactOut]
    projection: list[ProjectionPointOut]
    wait_months: int


class PurchaseAnalysisOut(CamelModel):
    id: str
    product: ProductOut
    price: int
    assessment: PurchaseAssessmentOut
    created_at: str


class PurchaseAnalysisResult(CamelModel):
    analysis: PurchaseAnalysisOut
    snapshot: FinanceSnapshot


class PurchaseRecordInput(CamelModel):
    analysis_id: str = Field(min_length=1, max_length=64)
    confirm: bool = False
    title: str | None = Field(default=None, max_length=200)


class PurchaseRecordOut(CamelModel):
    transaction_id: str
    snapshot: FinanceSnapshot
