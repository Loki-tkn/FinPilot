"""Print the field-level OCR benchmark on real receipts (and degraded copies).

Usage: python scripts/receipt_benchmark.py [--engine=paddle|tesseract] [--originals] [--json out.json]
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests import receipt_benchmark as bench  # noqa: E402

if not bench.available():
    raise SystemExit(f"Put the benchmark images in {bench.IMAGE_DIR} (see tests/data/real_receipts.json).")

ORDER = ("correct", "correct_null", "flagged_wrong", "missing", "invented", "silent_wrong", "rejected_ok")


def progress(r: bench.CaseResult) -> None:
    status = r.rejected or " ".join(f"{k}={v}" for k, v in r.outcomes.items() if v not in ("n/a",))
    print(f"{r.name:34s} {r.seconds:5.1f}s items={r.items:<2} {status}", flush=True)


engine_name = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--engine=")), None)
print(f"engine: {engine_name or 'configured (OCR_ENGINE)'}")
results = bench.run_benchmark(include_degraded="--originals" not in sys.argv, progress=progress, engine_name=engine_name)
table = bench.summarize(results)
print(f"\n{len(results)} images, {sum(r.seconds for r in results):.0f}s total\n")
print(f"{'field':10s} " + " ".join(f"{k:>13s}" for k in ORDER))
for name, counts in table.items():
    print(f"{name:10s} " + " ".join(f"{counts.get(k, 0):>13d}" for k in ORDER))
if "--json" in sys.argv:
    out = Path(sys.argv[sys.argv.index("--json") + 1])
    out.write_text(
        json.dumps(
            {"summary": table, "cases": [{"name": r.name, "rejected": r.rejected, "outcomes": r.outcomes, "values": r.values, "seconds": round(r.seconds, 1)} for r in results]},
            ensure_ascii=False,
            indent=2,
            default=str,
        ),
        encoding="utf-8",
    )
