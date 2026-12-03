"""Dev tool: write the synthetic test receipts (tests/receipt_images.py) to image files.

Usage: python scripts/render_samples.py <out_dir>
Writes each sample clean / photo / blurry / rotated 90° / upside-down, plus a long receipt.
"""
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PIL import Image  # noqa: E402

from tests.receipt_images import SAMPLES, long_receipt_lines, on_table, render_receipt, sample_bytes  # noqa: E402

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)


def rotated(data: bytes, degrees: int) -> bytes:
    buf = io.BytesIO()
    Image.open(io.BytesIO(data)).rotate(degrees, expand=True).save(buf, "PNG")
    return buf.getvalue()


for s in SAMPLES:
    clean = sample_bytes(s)
    (out / f"{s.key}.png").write_bytes(clean)
    (out / f"{s.key}_photo.jpg").write_bytes(on_table(sample_bytes(s, fmt="JPEG"), angle=5.0, perspective=True))
    (out / f"{s.key}_blurry.png").write_bytes(sample_bytes(s, blur=1.6))
    (out / f"{s.key}_rot90.png").write_bytes(rotated(clean, 90))
    (out / f"{s.key}_rot180.png").write_bytes(rotated(clean, 180))
lines, total = long_receipt_lines()
(out / "long_receipt.png").write_bytes(render_receipt(lines, mono=True, width=900, font_size=26))
print(f"wrote samples to {out}; long receipt total={total}")
