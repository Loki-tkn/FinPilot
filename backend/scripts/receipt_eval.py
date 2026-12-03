"""Dev evaluation: OCR + parser accuracy on synthetic receipts (prints a table)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.receipt_images import SAMPLES, sample_bytes  # noqa: E402
from app.services.receipt.ocr import run_ocr  # noqa: E402
from app.services.receipt.parser import Line, parse_receipt  # noqa: E402

VARIANTS = {
    "clean": {},
    "photo": {"rotate": 2.5, "noise": True, "paper": 235, "fmt": "JPEG"},
    "small": {"width": 700, "font_size": 20},
}
fields = ("merchant", "date", "total", "currency", "category")
hits = {f: 0 for f in fields}
n = 0
for s in SAMPLES:
    for variant, kw in VARIANTS.items():
        ocr = run_ocr(sample_bytes(s, **kw))
        parsed = parse_receipt([Line(l.text, l.confidence) for l in ocr.lines])
        n += 1
        truth = {"merchant": s.merchant, "date": s.date, "total": s.total, "currency": s.currency, "category": s.category}
        cells = []
        for f in fields:
            got = getattr(parsed, f)
            if f == "merchant":
                ok = got.value is not None and got.value.lower() == (truth[f] or "").lower()
            else:
                ok = got.value == truth[f]
            hits[f] += ok
            flag = "R" if got.needs_review else " "
            cells.append(f"{'OK ' if ok else 'BAD'}{flag} {f}={got.value!r}({got.confidence})")
        print(f"\n{s.key:24s} [{variant}] ocr={ocr.mean_confidence} items={len(parsed.items)} warn={parsed.warnings}")
        for c in cells:
            print("    " + c)
        for item in parsed.items:
            print(f"      item: {item.name!r} q={item.quantity} u={item.unit_price} a={item.amount} c={item.confidence}")
print("\nACCURACY over", n, "images:", {f: f"{hits[f]}/{n}" for f in fields})
