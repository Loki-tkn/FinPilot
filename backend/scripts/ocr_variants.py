"""Dev tool: show every OCR variant for an image (preprocessing comparison).

Usage: python scripts/ocr_variants.py <image> [--lines]
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.receipt import ocr  # noqa: E402

show_lines = "--lines" in sys.argv
for path in [a for a in sys.argv[1:] if not a.startswith("--")]:
    started = time.perf_counter()
    result = ocr.run_ocr(Path(path).read_bytes())
    print(f"\n######## {Path(path).name}  {time.perf_counter() - started:.1f}s  best={result.best_variant}  steps={result.preprocessing}")
    for v in result.variants:
        print(f"  {v.name:8s} psm{v.psm:<2d} words={v.word_count:3d} mean={v.mean_confidence:.2f} quality={v.quality:6.1f}")
        if "--all" in sys.argv:
            for line in v.lines:
                print(f"      {line.confidence:.2f} | {line.text}")
    if show_lines:
        for line in result.lines:
            print(f"    {line.confidence:.2f} | {line.text}")
