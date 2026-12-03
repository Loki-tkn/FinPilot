"""Regression gate on real receipt photos (skipped when the images are not present).

Images: tests/data/real_receipts/ (git-ignored). Ground truth: tests/data/real_receipts.json.
Run the human-readable report with:  python scripts/receipt_benchmark.py
"""
from __future__ import annotations

import pytest

from app.services.receipt import ocr
from tests import receipt_benchmark as bench

pytestmark = pytest.mark.skipif(
    not (ocr._resolve_tesseract_cmd() and bench.available()),
    reason="real receipt images or Tesseract not available",
)


@pytest.fixture(scope="module")
def results():
    return bench.run_benchmark(include_degraded=True, engine_name="tesseract")


def test_never_silently_wrong_and_never_invented(results):
    bad = [
        (r.name, f, status)
        for r in results
        for f, status in r.outcomes.items()
        if status in ("silent_wrong", "invented")
    ]
    assert bad == []


def test_originals_field_accuracy(results):
    originals = [r for r in results if "#" not in r.name]
    table = bench.summarize(originals)

    def good(field: str) -> int:
        return table[field].get("correct", 0) + table[field].get("correct_null", 0)

    # 8 real photos. Measured: total 7, date 8, currency 8, merchant 7 (see report).
    assert good("total") >= 7
    assert good("date") >= 7
    assert good("currency") >= 7
    assert good("merchant") >= 6


def test_degraded_copies_keep_totals_usable(results):
    degraded = [r for r in results if "#" in r.name]
    statuses = [r.outcomes.get("total") for r in degraded]
    # Correct or explicitly flagged for review on every tilted / low-light / blurry / keystone copy.
    assert all(s in ("correct", "flagged_wrong") for s in statuses), statuses
    assert statuses.count("correct") >= 7
