"""Print PaddleOCR rows (reading order) for receipt images.

Usage: python scripts/paddle_lines.py <image> [<image> ...] [--segments]
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.stdout.reconfigure(encoding="utf-8")

from app.services.receipt import paddle_ocr  # noqa: E402

show_segments = "--segments" in sys.argv
# Experiment switches: --no-perspective, --min-width=N
if "--no-perspective" in sys.argv:
    paddle_ocr.USE_PERSPECTIVE = False
for arg in sys.argv:
    if arg.startswith("--min-width="):
        paddle_ocr.PAGE_MIN_WIDTH = int(arg.split("=", 1)[1])
for path in [a for a in sys.argv[1:] if not a.startswith("--")]:
    started = time.perf_counter()
    result = paddle_ocr.run_ocr(Path(path).read_bytes())
    print(f"== {path}  {time.perf_counter() - started:.1f}s  words={result.word_count} conf={result.mean_confidence}")
    print("   steps:", result.preprocessing, result.engine_info)
    for i, line in enumerate(result.lines):
        print(f"{i:3d} {line.confidence:.2f} | {line.text}")
        if show_segments:
            for seg in line.segments:
                print(f"       #{seg.index} {seg.confidence:.2f} {seg.bbox} {seg.text}")
