"""Field-level OCR benchmark on real receipt photos (+ degraded copies of them).

Used by ``scripts/receipt_benchmark.py`` (report) and ``tests/test_real_receipt_benchmark.py``
(regression gate). Images live in tests/data/real_receipts/ and are not committed.

Per field the outcome is one of:
  correct        value equals the ground truth
  correct_null   nothing printed/legible and nothing returned
  flagged_wrong  wrong value, but marked "needs review" (user is asked to check)
  silent_wrong   wrong value presented as confident  ← must never happen
  missing        legible on the receipt but not returned (user types it)
  invented       value returned although nothing is printed (flagged or not)
"""
from __future__ import annotations

import difflib
import json
import re
import time
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any

from app.core.errors import AppError
from app.services.receipt import engine
from app.services.receipt.parser import Field, Line, ParsedReceipt, fold, parse_variants
from app.services.receipt.service import MIN_WORDS, UNREADABLE_CONFIDENCE

DATA_DIR = Path(__file__).resolve().parent / "data"
IMAGE_DIR = DATA_DIR / "real_receipts"
FIELDS = ("merchant", "date", "total", "currency", "category", "subtotal", "discount", "tax", "paid", "change")
SUMMARY = ("subtotal", "discount", "tax", "paid", "change")


@dataclass
class CaseResult:
    name: str
    seconds: float
    rejected: str | None = None
    outcomes: dict[str, str] = field(default_factory=dict)
    values: dict[str, Any] = field(default_factory=dict)
    items: int = 0


def load_cases() -> tuple[list[dict[str, Any]], list[str]]:
    spec = json.loads((DATA_DIR / "real_receipts.json").read_text(encoding="utf-8"))
    return spec["cases"], spec.get("degrade", [])


def available() -> bool:
    cases, _ = load_cases()
    return IMAGE_DIR.exists() and all((IMAGE_DIR / c["file"]).exists() for c in cases)


def scan(data: bytes) -> ParsedReceipt:
    """The same pipeline as the API, without the database (engine: see ``run_benchmark``)."""
    result = engine.run_ocr(data)
    if result.word_count < MIN_WORDS:
        raise AppError("no text", 422, "ocr_no_text")
    if result.mean_confidence < UNREADABLE_CONFIDENCE:
        raise AppError("unreadable", 422, "image_unreadable")
    usable = [v for v in result.variants if v.word_count >= MIN_WORDS] or []
    return parse_variants(
        [(f"{v.name}/psm{v.psm}", [Line(line.text, line.confidence) for line in v.lines]) for v in usable]
        or [("best", [Line(line.text, line.confidence) for line in result.lines])]
    )


def _same_merchant(value: str | None, accepted: list[str] | None) -> bool:
    if value is None or not accepted:
        return False
    norm = re.sub(r"[^a-z0-9]", "", fold(value))
    for candidate in accepted:
        cand = re.sub(r"[^a-z0-9]", "", fold(candidate))
        if cand and (cand in norm or norm in cand and len(norm) >= 0.6 * len(cand)):
            return True
        if difflib.SequenceMatcher(None, norm, cand).ratio() >= 0.85:
            return True
    return False


def _same_value(name: str, value: Any, truth: Any) -> bool:
    if value is None or truth is None:
        return False
    if name in ("total",) + SUMMARY:
        return abs(Decimal(str(value)) - Decimal(str(truth))) <= Decimal("0.011") * max(Decimal(1), abs(Decimal(str(truth))) / 100)
    return str(value) == str(truth)


def outcome(name: str, f: Field | None, truth_case: dict[str, Any]) -> str:
    truth_key = "merchant_any" if name == "merchant" else name
    if truth_key not in truth_case:
        return "n/a"
    truth = truth_case[truth_key]
    value = f.value if f is not None else None
    review = f.needs_review if f is not None else True
    if truth is None:
        if value is None:
            return "correct_null"
        return "invented"
    if value is None:
        return "missing"
    correct = _same_merchant(value, truth) if name == "merchant" else _same_value(name, value, truth)
    if correct:
        return "correct"
    return "flagged_wrong" if review else "silent_wrong"


def evaluate(name: str, data: bytes, truth: dict[str, Any]) -> CaseResult:
    started = time.perf_counter()
    try:
        parsed = scan(data)
    except AppError as exc:
        result = CaseResult(name=name, seconds=time.perf_counter() - started, rejected=exc.code)
        for f in FIELDS:
            key = "merchant_any" if f == "merchant" else f
            if key in truth:
                result.outcomes[f] = "correct_null" if truth[key] is None else ("rejected_ok" if truth.get("reject_ok") else "missing")
        return result
    result = CaseResult(name=name, seconds=time.perf_counter() - started, items=len(parsed.items))
    for f in FIELDS:
        field_obj = parsed.summary.get(f) if f in SUMMARY else getattr(parsed, f)
        result.outcomes[f] = outcome(f, field_obj, truth)
        result.values[f] = None if field_obj is None else (field_obj.value, round(field_obj.confidence, 2), field_obj.needs_review)
    return result


def run_benchmark(include_degraded: bool = True, progress=None, engine_name: str | None = None) -> list[CaseResult]:
    if engine_name:
        with engine.use_engine(engine_name):
            return run_benchmark(include_degraded, progress)
    from tests.receipt_images import DEGRADATIONS

    cases, degrade = load_cases()
    results: list[CaseResult] = []
    for case in cases:
        data = (IMAGE_DIR / case["file"]).read_bytes()
        results.append(evaluate(case["file"], data, case))
        if progress:
            progress(results[-1])
        if include_degraded and case["file"] in degrade:
            for kind, fn in DEGRADATIONS.items():
                # The degraded copy has the same ground truth (items count not required).
                truth = {k: v for k, v in case.items() if k != "items"}
                results.append(evaluate(f"{case['file']}#{kind}", fn(data), truth))
                if progress:
                    progress(results[-1])
    return results


def summarize(results: list[CaseResult]) -> dict[str, dict[str, int]]:
    table: dict[str, dict[str, int]] = {}
    for f in FIELDS:
        counts: dict[str, int] = {}
        for r in results:
            status = r.outcomes.get(f, "n/a")
            if status == "n/a":
                continue
            counts[status] = counts.get(status, 0) + 1
        table[f] = counts
    return table
