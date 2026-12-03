"""Minimal Gemini REST client used by the AI Coach.

Kept dependency-free (httpx only) and strictly server-side: the API key never
leaves this process.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx

from app.core.config import settings

logger = logging.getLogger("finpilot.gemini")

BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"


class GeminiError(Exception):
    """Raised when Gemini is not configured or returns an unusable response."""


def is_configured() -> bool:
    return bool(settings.gemini_api_key)


def _google_error(response: httpx.Response) -> tuple[str, str, list[str]]:
    """Extract (status, message, reasons) from Google's JSON error body, if any."""
    try:
        err = response.json().get("error") or {}
    except (ValueError, AttributeError):
        return "", "", []
    if not isinstance(err, dict):
        return "", "", []
    reasons = [
        str(d.get("reason"))
        for d in err.get("details") or []
        if isinstance(d, dict) and d.get("reason")
    ]
    return str(err.get("status") or ""), str(err.get("message") or ""), reasons


def _http_error_message(status: int, google_status: str = "", message: str = "", reasons: list[str] | None = None) -> str:
    """Vietnamese, user-safe description of a Gemini HTTP failure (never includes the key)."""
    lowered = message.lower()
    reason_set = set(reasons or [])
    if "free tier" in lowered or "billing" in lowered:
        hint = (
            "dự án Google của khóa API chưa bật thanh toán (Gemini free tier không khả dụng cho dự án này). "
            "Hãy bật billing tại https://aistudio.google.com/billing hoặc dùng khóa từ dự án khác"
        )
    elif "API_KEY_INVALID" in reason_set or "api key not valid" in lowered:
        hint = "khóa API không hợp lệ, hãy kiểm tra lại GEMINI_API_KEY"
    elif "SERVICE_DISABLED" in reason_set or "has not been used" in lowered or "is disabled" in lowered:
        hint = "Generative Language API chưa được bật cho dự án Google của khóa này"
    elif "API_KEY_SERVICE_BLOCKED" in reason_set or "referer" in lowered or "ip address" in lowered:
        hint = "khóa API đang bị giới hạn (ứng dụng/IP/API) nên không gọi được Gemini"
    elif "location" in lowered and "not supported" in lowered:
        hint = "khu vực hiện tại không được Gemini API hỗ trợ"
    elif status in (401, 403):
        hint = "khóa API không có quyền gọi Gemini"
    elif status == 402:
        hint = "tài khoản/khóa API cần thanh toán hoặc đã hết hạn mức"
    elif status == 429:
        hint = "đã vượt giới hạn yêu cầu, hãy thử lại sau"
    elif status == 400:
        hint = "yêu cầu bị từ chối (dữ liệu hoặc mô hình không được hỗ trợ)"
    elif status >= 500:
        hint = "dịch vụ Gemini đang gặp sự cố"
    else:
        hint = "yêu cầu không thành công"
    return f"Gemini trả về HTTP {status}: {hint}."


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
        google_status, message, reasons = _google_error(response)
        logger.warning(
            "Gemini HTTP %s (%s %s): %s", response.status_code, google_status, reasons, message[:300]
        )
        raise GeminiError(_http_error_message(response.status_code, google_status, message, reasons))

    try:
        payload = response.json()
    except ValueError as exc:
        raise GeminiError("Gemini trả về dữ liệu không phải JSON.") from exc

    if not isinstance(payload, dict):
        raise GeminiError("Gemini trả về dữ liệu không hợp lệ.")
    return payload


def response_parts(payload: dict[str, Any]) -> list[dict[str, Any]]:
    candidates = payload.get("candidates") or []
    if not candidates or not isinstance(candidates[0], dict):
        return []
    content = candidates[0].get("content") or {}
    parts = content.get("parts") or [] if isinstance(content, dict) else []
    return [part for part in parts if isinstance(part, dict)]


def finish_reason(payload: dict[str, Any]) -> str | None:
    """Return Gemini's finishReason (e.g. STOP, MAX_TOKENS, SAFETY) when present."""
    candidates = payload.get("candidates") or []
    if candidates and isinstance(candidates[0], dict):
        reason = candidates[0].get("finishReason")
        return str(reason) if reason else None
    return None


def block_reason(payload: dict[str, Any]) -> str | None:
    feedback = payload.get("promptFeedback")
    if isinstance(feedback, dict) and feedback.get("blockReason"):
        return str(feedback["blockReason"])
    return None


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
