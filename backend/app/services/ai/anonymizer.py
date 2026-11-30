"""Lightweight PII anonymization before sending transaction text to external LLMs."""

from __future__ import annotations

import re

_PHONE_RE = re.compile(r"(?<!\d)(?:\+?84|0)(?:[\s.\-]?\d){8,10}(?!\d)")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_ACCOUNT_RE = re.compile(r"\b\d{8,19}\b")
_TRANSFER_NAME_RE = re.compile(
    r"\b(?:chuyen\s*khoan|ck|nhan\s*tu|gui\s*cho|chuyển\s*khoản|nhận\s*từ|gửi\s*cho)\s+([A-ZÀ-Ỹ][A-Za-zÀ-ỹ]+(?:\s+[A-ZÀ-Ỹ][A-Za-zÀ-ỹ]+){1,3})",
    flags=re.IGNORECASE,
)


def anonymize_text(text: str | None) -> str:
    """Mask phone numbers, emails, bank/account numbers and recipient names."""
    if not text:
        return ""
    cleaned = _EMAIL_RE.sub("[email]", text)
    cleaned = _PHONE_RE.sub("[sđt]", cleaned)
    cleaned = _ACCOUNT_RE.sub("[số-tk]", cleaned)
    cleaned = _TRANSFER_NAME_RE.sub(
        lambda m: m.group(0).replace(m.group(1), "[người-nhận]"),
        cleaned,
    )
    return cleaned.strip()
