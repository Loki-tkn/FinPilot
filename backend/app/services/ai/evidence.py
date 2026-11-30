"""Evidence builders, stable ID hashing, and Vietnamese value rendering."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
from typing import Any

from app.methodology.v1 import CURRENT_METHOD_VERSION
from app.schemas.evidence import (
    ConfidenceLevel,
    Evidence,
    EvidenceKind,
    EvidenceUnit,
    SourceRef,
)

MAX_SOURCES_PER_EVIDENCE = 20


def stable_evidence_id(
    tool: str,
    claim_key: str,
    inputs: dict[str, Any],
    as_of: str,
) -> str:
    """Return a deterministic short ID for an Evidence claim."""
    canonical = json.dumps(
        {"tool": tool, "claim_key": claim_key, "inputs": inputs, "as_of": as_of},
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    )
    digest = hashlib.sha1(canonical.encode("utf-8")).hexdigest()[:10]
    return f"ev-{digest}"


def make_evidence(
    *,
    tool: str,
    kind: EvidenceKind,
    claim_key: str,
    label: str,
    value: float | int | str,
    unit: EvidenceUnit,
    formula: str,
    inputs: dict[str, float | int | str],
    sources: list[SourceRef] | None = None,
    as_of: str | None = None,
    method_version: str = CURRENT_METHOD_VERSION,
    assumptions: list[str] | None = None,
    confidence: ConfidenceLevel = "high",
    evidence_id: str | None = None,
) -> Evidence:
    resolved_as_of = as_of or dt.date.today().isoformat()
    clean_inputs: dict[str, float | int | str] = {}
    for k, v in inputs.items():
        if isinstance(v, bool):
            clean_inputs[k] = int(v)
        elif isinstance(v, (int, float, str)):
            clean_inputs[k] = v
        else:
            clean_inputs[k] = str(v)

    clean_value: float | int | str = value
    if isinstance(value, bool):
        clean_value = int(value)
    elif isinstance(value, float):
        clean_value = round(value, 2)

    trimmed_sources = list(sources or [])[:MAX_SOURCES_PER_EVIDENCE]
    ev_id = evidence_id or stable_evidence_id(tool, claim_key, clean_inputs, resolved_as_of)

    return Evidence(
        id=ev_id,
        kind=kind,
        claim_key=claim_key,
        label=label,
        value=clean_value,
        unit=unit,
        formula=formula,
        inputs=clean_inputs,
        sources=trimmed_sources,
        as_of=resolved_as_of,
        method_version=method_version,
        assumptions=list(assumptions or []),
        confidence=confidence,
    )


def make_error_evidence(tool: str, message: str, as_of: str | None = None) -> Evidence:
    """Wrap a tool execution error as low-confidence Evidence instead of leaking raw traces."""
    return make_evidence(
        tool=tool,
        kind="reference",
        claim_key=f"{tool}_error",
        label=f"Lỗi công cụ {tool}",
        value=message,
        unit="text",
        formula="error_fallback",
        inputs={"tool": tool},
        sources=[],
        as_of=as_of,
        assumptions=["Không thể hoàn thành phép tính do dữ liệu đầu vào hoặc trạng thái tạm thời."],
        confidence="low",
    )


def format_evidence_value(evidence: Evidence) -> str:
    """Format an Evidence value in Vietnamese locale style."""
    val = evidence.value
    unit = evidence.unit
    if unit == "VND":
        num = round(float(val)) if isinstance(val, (int, float)) else 0
        return f"{num:,}".replace(",", ".") + " ₫"
    if unit == "percent":
        if isinstance(val, int) or (isinstance(val, float) and val.is_integer()):
            return f"{int(val)}%"
        if isinstance(val, float):
            return f"{val:.1f}".replace(".", ",") + "%"
        return f"{val}%"
    if unit == "month":
        if isinstance(val, float) and not val.is_integer():
            return f"{val:.1f}".replace(".", ",") + " tháng"
        return f"{int(float(val))} tháng" if isinstance(val, (int, float)) else f"{val} tháng"
    if unit == "count":
        return f"{int(val)}" if isinstance(val, (int, float)) else str(val)
    return str(val)
