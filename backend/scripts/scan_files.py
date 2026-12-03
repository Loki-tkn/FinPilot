"""Dev tool: run the full receipt pipeline (OCR → parse → validate) on image files.

Usage: python scripts/scan_files.py <image>[#degradation] [...] [--lines] [--engine=paddle|tesseract]
Degradations (tests/receipt_images.py): tilted, low_light, blurry, keystone.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8")

from app.core.errors import AppError  # noqa: E402
from app.services.receipt import engine  # noqa: E402
from app.services.receipt.parser import SUMMARY_KINDS, Line, parse_variants  # noqa: E402
from app.services.receipt.service import MIN_WORDS, UNREADABLE_CONFIDENCE  # noqa: E402

show_lines = "--lines" in sys.argv
engine_name = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--engine=")), None)
if engine_name:
    engine._override = engine_name

for arg in [a for a in sys.argv[1:] if not a.startswith("--")]:
    path, _, degradation = arg.partition("#")
    data = Path(path).read_bytes()
    if degradation:
        from tests.receipt_images import DEGRADATIONS

        data = DEGRADATIONS[degradation](data)
    started = time.perf_counter()
    print(f"\n######## {Path(path).name}{'#' + degradation if degradation else ''} ({len(data)} bytes)")
    try:
        result = engine.run_ocr(data)
    except AppError as exc:
        print(f"  ERROR {exc.status_code} {exc.code}: {exc.message}")
        continue
    elapsed = time.perf_counter() - started
    print(
        f"  {elapsed:.1f}s engine={result.engine} best={result.best_variant} ocr_conf={result.mean_confidence} "
        f"words={result.word_count} steps={result.preprocessing} passes={[f'{v.name}/psm{v.psm}' for v in result.variants]}"
    )
    if result.word_count < MIN_WORDS or result.mean_confidence < UNREADABLE_CONFIDENCE:
        print("  -> would be rejected by quality gate")
    if show_lines:
        for line in result.lines:
            print(f"    {line.confidence:.2f} | {line.text}")
    parsed = parse_variants(
        [(f"{v.name}/psm{v.psm}", [Line(l.text, l.confidence) for l in v.lines]) for v in result.variants if v.word_count >= MIN_WORDS]
    )
    for name in ("merchant", "date", "total", "currency", "category"):
        f = getattr(parsed, name)
        print(f"  {name:9s} = {f.value!r:38} conf={f.confidence:<5} review={f.needs_review!s:5} src={f.source!r}")
    for kind in SUMMARY_KINDS:
        if kind in parsed.summary:
            f = parsed.summary[kind]
            print(f"  {kind:9s} = {f.value!r:38} conf={f.confidence}")
    for check in parsed.checks:
        print(f"  check {check.name}: {check.status} – {check.message}")
    for item in parsed.items[:10]:
        print(f"    item {item.name!r} q={item.quantity} u={item.unit_price} disc={item.discount} a={item.amount}")
    print(f"  warnings={parsed.warnings}")
    print(f"  amount candidates: {[c.value for c in parsed.amount_candidates]}")
