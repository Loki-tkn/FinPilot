"""Dev tool: show how a file would be imported (column mapping + parsed rows) without saving.

Usage: python scripts/import_preview.py <file> [password]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.errors import AppError  # noqa: E402
from app.services.finance import importer  # noqa: E402

path = Path(sys.argv[1])
password = sys.argv[2] if len(sys.argv) > 2 else None
raw = path.read_bytes()
try:
    header, data, first_line, mapping = importer.find_table(importer.read_tables(raw, password))
except AppError as exc:
    print(f"ERROR {exc.status_code} {exc.code}: {exc.message}")
    raise SystemExit(0)
print("header line:", first_line - 1)
print("columns:", {k: mapping.labels[k] for k in mapping.columns})
for offset, row in enumerate(data[:25]):
    get = lambda n: row[mapping.columns[n]] if n in mapping.columns and mapping.columns[n] < len(row) else None  # noqa: E731
    amount, err = importer.parse_signed_amount(get("amount"))
    print(
        f"  line {first_line + offset}: date={importer.parse_date(get('date'))} amount={amount} err={err} "
        f"title={importer.cell_text(get('title'))!r} status={importer.cell_text(get('status'))!r} "
        f"ref={importer.cell_text(get('ref'))!r}"
    )
