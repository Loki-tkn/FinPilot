"""Minimal Gemini REST client used by both the vision and AI services.

Kept dependency-free (httpx only) and strictly server-side: the API key never
leaves this process.
"""

from __future__ import annotations

from typing import Any

import httpx

from app.core.config import settings

BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"


class GeminiError(Exception):
    """Raised when Gemini is not configured or returns an unusable response."""


def is_configured() -> bool:
    return bool(settings.gemini_api_key)


def generate_content(body: dict[str, Any], *, timeout: int | None = None) -> dict[str, Any]:
    if not settings.gemini_api_key:
        raise GeminiError("GEMINI_API_KEY chưa được cấu hình.")

    url = f"{BASE_URL}/{settings.gemini_model}:generateContent"
    try:
        response = httpx.post(
            url,
            headers={
                "x-goog-api-key": settings.gemini_api_key,
                "Content-Type": "application/json",
            },
            json=body,
            timeout=timeout or settings.gemini_timeout_seconds,
        )
    except httpx.HTTPError as exc:
        raise GeminiError(f"Không kết nối được Gemini: {exc.__class__.__name__}") from exc

    if response.status_code >= 400:
        raise GeminiError(f"Gemini trả về HTTP {response.status_code}.")

    try:
        payload = response.json()
    except ValueError as exc:
        raise GeminiError("Gemini trả về dữ liệu không phải JSON.") from exc

    if not isinstance(payload, dict):
        raise GeminiError("Gemini trả về dữ liệu không hợp lệ.")
    return payload


def response_parts(payload: dict[str, Any]) -> list[dict[str, Any]]:
    candidates = payload.get("candidates") or []
    if not candidates:
        return []
    content = candidates[0].get("content") or {}
    parts = content.get("parts") or []
    return [part for part in parts if isinstance(part, dict)]


def text_from_parts(parts: list[dict[str, Any]]) -> str:
    chunks = [str(part.get("text", "")) for part in parts if part.get("text")]
    return "\n".join(chunk for chunk in chunks if chunk.strip()).strip()


def function_calls_from_parts(parts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    calls = []
    for part in parts:
        call = part.get("functionCall")
        if isinstance(call, dict) and call.get("name"):
            calls.append({"name": call["name"], "args": call.get("args") or {}})
    return calls
