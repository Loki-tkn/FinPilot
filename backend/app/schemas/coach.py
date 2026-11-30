from __future__ import annotations

from typing import Literal

from pydantic import Field

from app.schemas.common import CamelModel
from app.schemas.evidence import Evidence, VerificationSummary


class ChatMessageOut(CamelModel):
    id: str
    role: Literal["user", "assistant"]
    content: str
    created_at: str
    suggestions: list[str] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)
    caveats: list[str] = Field(default_factory=list)
    verification: VerificationSummary | None = None
    mode: Literal["gemini", "fallback"] | None = None


class ChatSessionOut(CamelModel):
    id: str
    title: str
    messages: list[ChatMessageOut]
    created_at: str
    updated_at: str


class SendMessageInput(CamelModel):
    content: str = Field(min_length=1, max_length=2000)


class CoachReplyOut(CamelModel):
    session_id: str
    message: ChatMessageOut
    mode: Literal["gemini", "fallback"]
    tools_used: list[str] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)
    caveats: list[str] = Field(default_factory=list)
    verification: VerificationSummary = Field(
        default_factory=lambda: VerificationSummary(status="passed", orphan_numbers=0)
    )


class CoachStartersOut(CamelModel):
    starters: list[str]


class ToolCallLogOut(CamelModel):
    id: str
    message_id: str
    tool_name: str
    args_json: dict
    result_json: dict
    truncated: bool
    evidence_ids: list[str] = Field(default_factory=list)
    duration_ms: int
    created_at: str
