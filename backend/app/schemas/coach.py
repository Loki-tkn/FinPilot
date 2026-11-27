from __future__ import annotations

from typing import Literal

from pydantic import Field

from app.schemas.common import CamelModel


class ChatMessageOut(CamelModel):
    id: str
    role: Literal["user", "assistant"]
    content: str
    created_at: str
    suggestions: list[str] = Field(default_factory=list)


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


class CoachStartersOut(CamelModel):
    starters: list[str]
