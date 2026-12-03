"""Transaction import from CSV, Excel (.xlsx/.xlsm/.xls) and bank / e-wallet statements.

* Formats are detected from the file content (not the extension). Password-protected
  Excel files can be opened with a password that is used in memory only.
* Columns are matched by name (Vietnamese and English synonyms, accent-insensitive) and,
  when a name is unknown, by content. The header row may sit below a preamble.
* Statement semantics: signed amounts ("-17,000" = spending), debit/credit columns,
  date-time values, failed/cancelled rows skipped, transaction IDs used to skip
  duplicates when the same statement is imported again.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import re
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import Transaction, User
from app.schemas.finance import CsvImportResult, TransactionInput

MAX_IMPORT_ROWS = 10_000
MAX_UNCOMPRESSED_BYTES = 60 * 1024 * 1024  # zip-bomb guard for .xlsx
MAX_CSV_CHARS = 2_000_000
HEADER_SEARCH_ROWS = 30
REF_NOTE_PREFIX = "Mã GD: "

_ZIP_MAGIC = b"PK\x03\x04"
_OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"

VALID_CATEGORY_IDS = {
    "salary", "freelance", "investment", "food", "shopping", "transport", "bills",
    "entertainment", "health", "education", "housing", "other",
}
INCOME_CATEGORY_IDS = {"salary", "freelance", "investment"}


# ── helpers ─────────────────────────────────────────────────────────────────────


def fold(text: str) -> str:
    import unicodedata

    text = str(text).replace("Đ", "D").replace("đ", "d")
    text = "".join(ch for ch in unicodedata.normalize("NFD", text) if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", text).strip().lower()


def cell_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, dt.datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, dt.date):
        return value.isoformat()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return re.sub(r"\s+", " ", str(value)).strip()


# ── column mapping ──────────────────────────────────────────────────────────────

# Checked in order; each header is assigned to the first field whose synonym it matches.
# Specific fields come first so "Mã giao dịch" is not taken as a description and
# "Số dư sau giao dịch" is not taken as the amount.
_FIELD_SYNONYMS: list[tuple[str, tuple[str, ...]]] = [
    ("ref", ("ma giao dich", "ma gd", "so tham chieu", "ma tham chieu", "reference", "ref", "transaction id",
             "so but toan", "ma so giao dich", "trace")),
    ("status", ("trang thai", "status", "tinh trang")),
    # Names before "ignore": "Tên định danh Tài khoản chuyển" also contains "tài khoản chuyển".
    ("sender", ("ten dinh danh tai khoan chuyen", "ten nguoi chuyen", "nguoi chuyen", "ten tai khoan chuyen",
                "payer", "sender")),
    ("merchant", ("ten dinh danh tai khoan nhan", "ten nguoi nhan", "nguoi nhan", "ten tai khoan nhan",
                  "merchant", "cua hang", "noi ban", "doi tac", "don vi chap nhan", "payee", "beneficiary",
                  "counterparty", "ben nhan")),
    ("ignore", ("so du", "balance", "stt", "so thu tu", "tai khoan chuyen", "tai khoan nhan",
                "so tai khoan", "account number", "account no", "ma ngan hang")),
    ("debit", ("ghi no", "so tien ghi no", "debit", "tien ra", "rut ra", "withdrawal", "chi ra", "so tien chi")),
    ("credit", ("ghi co", "so tien ghi co", "credit", "tien vao", "deposit", "nap vao", "so tien thu")),
    ("date", ("ngay giao dich", "thoi gian giao dich", "ngay", "thoi gian", "date", "time", "ngay hach toan",
              "posting date", "transaction date", "ngay gio")),
    ("category", ("category", "danh muc", "nhom", "phan loai")),
    ("note", ("note", "ghi chu", "memo", "remark")),
    ("type", ("type", "loai thu chi", "thu/chi", "thu chi", "in/out", "kieu")),
    ("amount", ("amount", "so tien", "gia tri", "value", "money", "thanh tien", "tong tien", "so tien giao dich",
                "so tien (vnd)", "vnd")),
    ("title", ("noi dung", "dien giai", "mo ta", "description", "details", "chi tiet", "title", "ten giao dich",
               "loai giao dich", "giao dich", "transaction", "narrative", "ten", "name", "khoan muc")),
]
_TITLE_PRIORITY = ("noi dung", "dien giai", "description", "details", "chi tiet", "title", "ten giao dich", "mo ta")


def _match_field(header: str) -> str | None:
    folded = fold(header)
    if not folded:
        return None
    for name, synonyms in _FIELD_SYNONYMS:
        for synonym in synonyms:
            if folded == synonym or re.search(rf"(?<![a-z0-9]){re.escape(synonym)}(?![a-z0-9])", folded):
                return name
    return None


@dataclass
class ColumnMap:
    columns: dict[str, int] = field(default_factory=dict)
    labels: dict[str, str] = field(default_factory=dict)

    def has_amount(self) -> bool:
        return "amount" in self.columns or "debit" in self.columns or "credit" in self.columns


def map_columns(header: list[Any]) -> ColumnMap:
    mapping = ColumnMap()
    title_candidates: list[tuple[int, int, str]] = []
    for index, raw in enumerate(header):
        label = cell_text(raw)
        name = _match_field(label)
        if not name or name == "ignore":
            continue
        if name == "title":
            folded = fold(label)
            rank = next((i for i, s in enumerate(_TITLE_PRIORITY) if s in folded), len(_TITLE_PRIORITY))
            title_candidates.append((rank, index, label))
            continue
        if name not in mapping.columns:
            mapping.columns[name] = index
            mapping.labels[name] = label
    if title_candidates:
        _rank, index, label = min(title_candidates)
        mapping.columns["title"] = index
        mapping.labels["title"] = label
    return mapping


def _looks_numeric_money(value: Any) -> bool:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return True
    text = cell_text(value)
    if not text:
        return False
    digits = re.sub(r"\D", "", text)
    if not digits or len(digits) > 13:
        return False
    return bool(re.fullmatch(r"[+\-(]?\s*[\d.,\s]+\)?\s*(?:đ|₫|vnd|vnđ)?", text, flags=re.IGNORECASE))


def infer_missing_columns(mapping: ColumnMap, sample: list[list[Any]], width: int) -> None:
    """Content-based fallback for headers we do not recognise."""
    used = set(mapping.columns.values())
    if not mapping.has_amount():
        best: tuple[float, int] | None = None
        for col in range(width):
            if col in used:
                continue
            values = [row[col] for row in sample if col < len(row) and cell_text(row[col])]
            if len(values) < 1:
                continue
            ratio = sum(_looks_numeric_money(v) for v in values) / len(values)
            texts = [cell_text(v) for v in values]
            long_ids = sum(len(re.sub(r"\D", "", t)) >= 10 and not re.search(r"[.,]", t) for t in texts)
            sequential = all(t.isdigit() and int(t) <= len(sample) + 5 for t in texts)
            if ratio >= 0.8 and long_ids == 0 and not sequential:
                score = ratio + (0.1 if any(re.search(r"[.,]\d{3}", t) for t in texts) else 0)
                if best is None or score > best[0]:
                    best = (score, col)
        if best:
            mapping.columns["amount"] = best[1]
            mapping.labels["amount"] = f"cột {best[1] + 1}"
            used.add(best[1])
    if "date" not in mapping.columns:
        for col in range(width):
            if col in used:
                continue
            values = [row[col] for row in sample if col < len(row) and cell_text(row[col])]
            if values and sum(parse_date(v) is not None for v in values) / len(values) >= 0.8:
                mapping.columns["date"] = col
                mapping.labels["date"] = f"cột {col + 1}"
                used.add(col)
                break
    if "title" not in mapping.columns:
        for col in range(width):
            if col in used:
                continue
            values = [cell_text(row[col]) for row in sample if col < len(row) and cell_text(row[col])]
            if values and sum(bool(re.search(r"[^\W\d_]{2,}", v)) for v in values) / len(values) >= 0.8:
                mapping.columns["title"] = col
                mapping.labels["title"] = f"cột {col + 1}"
                break


# ── value parsing ───────────────────────────────────────────────────────────────

_DATE_FORMATS = (
    "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y/%m/%d", "%d/%m/%y",
    "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S",
    "%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d-%m-%Y %H:%M:%S", "%d-%m-%Y %H:%M",
    "%H:%M:%S %d/%m/%Y", "%H:%M %d/%m/%Y",
)


def parse_date(value: Any) -> dt.date | None:
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    text = cell_text(value)
    if not text:
        return None
    for fmt in _DATE_FORMATS:
        try:
            return dt.datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    m = re.search(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", text)  # date inside longer text
    if m:
        try:
            return dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        except ValueError:
            return None
    return None


def parse_signed_amount(value: Any) -> tuple[Decimal | None, str | None]:
    """'-17,000' → -17000; '(17.000)' → -17000; '17,000.00' → 17000; 17000.0 → 17000.
    Returns (value, error)."""
    if value is None or isinstance(value, bool):
        return None, None
    if isinstance(value, (int, float)):
        number = Decimal(str(value))
    else:
        text = cell_text(value)
        if not text:
            return None, None
        negative = text.startswith("-") or (text.startswith("(") and text.endswith(")")) or text.endswith("-")
        cleaned = re.sub(r"(?i)vnd|vnđ|đ|₫|\s|\+|-|\(|\)", "", text)
        if not cleaned:
            return None, None
        if not re.fullmatch(r"\d[\d.,]*", cleaned):
            return None, f"số tiền “{text}” không hợp lệ."
        from app.services.receipt.parser import parse_number

        parsed = parse_number(cleaned, "VND")
        if parsed is None:
            return None, f"số tiền “{text}” không hợp lệ."
        number = parsed[0]
        if negative:
            number = -number
    if number != number.to_integral_value():
        return None, f"số tiền {number:f} có phần lẻ; FinPilot lưu số nguyên VND."
    return number, None


_FAILED_STATUS = ("that bai", "fail", "failed", "huy", "da huy", "cancel", "canceled", "cancelled", "tu choi",
                  "rejected", "loi", "error", "dang xu ly", "pending", "cho xu ly", "hoan tien", "refunded")
_INCOME_TYPES = {"income", "thu", "in", "credit", "cr", "nhan", "+", "vao", "nap"}
_EXPENSE_TYPES = {"expense", "chi", "out", "debit", "dr", "chuyen", "-", "ra", "rut", "thanh toan"}
_INCOME_HINTS = ("nhan tu", "nhan tien", "received", "luong", "salary", "hoan tien", "refund", "nap tien vao")


def _category_from_label(value: str) -> str | None:
    folded = fold(value)
    if folded in VALID_CATEGORY_IDS:
        return folded
    labels = {
        "luong": "salary", "freelance": "freelance", "dau tu": "investment", "an uong": "food",
        "mua sam": "shopping", "di chuyen": "transport", "hoa don": "bills", "giai tri": "entertainment",
        "suc khoe": "health", "giao duc": "education", "nha o": "housing", "khac": "other",
    }
    return labels.get(folded)


def suggest_category(text: str, txn_type: str) -> str:
    folded = fold(text)
    if txn_type == "income":
        if re.search(r"\b(luong|salary|payroll)\b", folded):
            return "salary"
        if re.search(r"\b(lai|interest|co tuc|dividend)\b", folded):
            return "investment"
        return "other"
    from app.services.receipt.parser import Line, suggest_category as receipt_category

    suggestion = receipt_category(text, [Line(text, 1.0)])
    return suggestion.value if suggestion.value in VALID_CATEGORY_IDS else "other"


# ── readers ─────────────────────────────────────────────────────────────────────


def _decrypt_office(raw: bytes, password: str | None) -> bytes:
    import msoffcrypto

    try:
        office = msoffcrypto.OfficeFile(io.BytesIO(raw))
        encrypted = office.is_encrypted()
    except Exception:  # noqa: BLE001 - not an Office container
        return raw
    if not encrypted:
        return raw
    if not password:
        raise AppError(
            "Tệp Excel được bảo vệ bằng mật khẩu. Nhập mật khẩu của tệp (ví dụ mật khẩu sao kê do ngân hàng/ví gửi) để tiếp tục.",
            422,
            "file_password_required",
        )
    out = io.BytesIO()
    try:
        office.load_key(password=password)
        office.decrypt(out)
    except Exception as exc:  # noqa: BLE001 - wrong password or unsupported encryption
        raise AppError("Mật khẩu tệp không đúng (hoặc kiểu mã hoá chưa được hỗ trợ).", 422, "file_password_invalid") from exc
    return out.getvalue()


def _rows_xlsx(raw: bytes) -> list[list[list[Any]]]:
    import zipfile

    try:
        archive = zipfile.ZipFile(io.BytesIO(raw))
        names = set(archive.namelist())
        total = sum(info.file_size for info in archive.infolist())
    except zipfile.BadZipFile as exc:
        raise AppError("Tệp Excel bị hỏng hoặc không đúng định dạng .xlsx.", 422, "validation_error") from exc
    if "xl/workbook.xml" not in names:
        raise AppError("Tệp không phải bảng tính Excel.", 422, "validation_error")
    if total > MAX_UNCOMPRESSED_BYTES:
        raise AppError("Tệp Excel quá lớn sau khi giải nén.", 413)
    from openpyxl import load_workbook

    try:
        workbook = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001
        raise AppError("Không đọc được tệp Excel. Hãy lưu lại rồi thử lại.", 422, "validation_error") from exc
    sheets: list[list[list[Any]]] = []
    for sheet in workbook.worksheets:
        rows: list[list[Any]] = []
        for row in sheet.iter_rows(values_only=True):
            rows.append(list(row))
            if len(rows) > MAX_IMPORT_ROWS + HEADER_SEARCH_ROWS:
                raise AppError(f"Tệp có quá nhiều dòng (tối đa {MAX_IMPORT_ROWS:,}).".replace(",", "."), 413)
        sheets.append(rows)
    return sheets


def _rows_xls(raw: bytes) -> list[list[list[Any]]]:
    import xlrd

    try:
        book = xlrd.open_workbook(file_contents=raw, on_demand=True)
    except Exception as exc:  # noqa: BLE001
        raise AppError("Không đọc được tệp Excel .xls (tệp hỏng hoặc không phải bảng tính).", 422, "validation_error") from exc
    sheets: list[list[list[Any]]] = []
    for sheet_index in range(book.nsheets):
        sheet = book.sheet_by_index(sheet_index)
        if sheet.nrows > MAX_IMPORT_ROWS + HEADER_SEARCH_ROWS:
            raise AppError(f"Tệp có quá nhiều dòng (tối đa {MAX_IMPORT_ROWS:,}).".replace(",", "."), 413)
        rows: list[list[Any]] = []
        for r in range(sheet.nrows):
            row: list[Any] = []
            for c in range(sheet.ncols):
                ctype, value = sheet.cell_type(r, c), sheet.cell_value(r, c)
                if ctype == xlrd.XL_CELL_DATE:
                    try:
                        value = xlrd.xldate_as_datetime(value, book.datemode)
                    except Exception:  # noqa: BLE001
                        pass
                elif ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
                    value = None
                row.append(value)
            rows.append(row)
        sheets.append(rows)
    return sheets


def _decode_text(raw: bytes) -> str:
    import unicodedata

    for encoding in ("utf-8-sig", "utf-16"):
        try:
            if encoding == "utf-16" and not raw.startswith((b"\xff\xfe", b"\xfe\xff")):
                continue
            return unicodedata.normalize("NFC", raw.decode(encoding))
        except UnicodeDecodeError:
            continue
    # Excel "CSV" on Vietnamese Windows is saved in Windows-1258, which stores many letters as
    # base + combining mark; normalise to NFC so titles display and search like typed text.
    try:
        return unicodedata.normalize("NFC", raw.decode("cp1258"))
    except UnicodeDecodeError as exc:
        raise AppError("Không đọc được bảng mã của tệp CSV. Hãy lưu thành 'CSV UTF-8' hoặc .xlsx.", 422, "validation_error") from exc


def _rows_csv(raw: bytes) -> list[list[list[Any]]]:
    text = _decode_text(raw)
    if len(text) > MAX_CSV_CHARS:
        raise AppError("Tệp CSV tối đa 2MB.", 413)
    sample = text[:20_000]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        delimiter = dialect.delimiter
    except csv.Error:
        delimiter = ","
    rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))
    if len(rows) > MAX_IMPORT_ROWS + HEADER_SEARCH_ROWS:
        raise AppError(f"Tệp có quá nhiều dòng (tối đa {MAX_IMPORT_ROWS:,}).".replace(",", "."), 413)
    return [rows]


def read_tables(raw: bytes, password: str | None = None) -> list[list[list[Any]]]:
    """Return the sheets (lists of rows) of a CSV / xlsx / xlsm / xls file."""
    if raw.startswith(_OLE_MAGIC):
        # Either a legacy .xls workbook or a password-protected .xlsx/.xls container.
        raw = _decrypt_office(raw, password)
        if raw.startswith(_ZIP_MAGIC):
            return _rows_xlsx(raw)
        return _rows_xls(raw)
    if raw.startswith(_ZIP_MAGIC):
        return _rows_xlsx(raw)
    if raw[:5].lower() in (b"%pdf-",):
        raise AppError("Tệp PDF chưa được hỗ trợ. Hãy tải sao kê dạng Excel hoặc CSV.", 415, "unsupported_media_type")
    return _rows_csv(raw)


def find_table(sheets: list[list[list[Any]]]) -> tuple[list[Any], list[list[Any]], int, ColumnMap]:
    """Pick the first sheet/header row whose columns include an amount."""
    for rows in sheets:
        for index, row in enumerate(rows[:HEADER_SEARCH_ROWS]):
            if not row or not any(cell_text(v) for v in row):
                continue
            mapping = map_columns(row)
            if mapping.has_amount() or ("title" in mapping.columns and len(mapping.columns) >= 2):
                data = rows[index + 1 :]
                width = max((len(r) for r in [row, *data[:50]]), default=len(row))
                infer_missing_columns(mapping, [r for r in data[:50] if r and any(cell_text(v) for v in r)], width)
                if mapping.has_amount():
                    return row, data, index + 2, mapping
    # No recognisable header: try the first non-empty row as header and infer by content.
    for rows in sheets:
        non_empty = [i for i, r in enumerate(rows) if r and any(cell_text(v) for v in r)]
        if not non_empty:
            continue
        index = non_empty[0]
        mapping = map_columns(rows[index])
        data = rows[index + 1 :]
        width = max((len(r) for r in rows[index : index + 50]), default=0)
        infer_missing_columns(mapping, [r for r in data[:50] if r and any(cell_text(v) for v in r)], width)
        if mapping.has_amount():
            return rows[index], data, index + 2, mapping
    raise AppError(
        "Không tìm thấy cột số tiền trong tệp. Tệp cần một cột số tiền (ví dụ 'Số tiền', 'Amount', "
        "'Ghi nợ'/'Ghi có') và nên có cột ngày và nội dung.",
        422,
        "validation_error",
    )


# ── import ──────────────────────────────────────────────────────────────────────


def _existing_refs(db: Session, user: User) -> set[str]:
    notes = db.scalars(
        select(Transaction.note).where(Transaction.user_id == user.id, Transaction.note.like(f"%{REF_NOTE_PREFIX}%"))
    ).all()
    refs: set[str] = set()
    for note in notes:
        refs.update(re.findall(rf"{re.escape(REF_NOTE_PREFIX)}(\S+)", note or ""))
    return refs


def import_transactions(db: Session, user: User, raw: bytes, password: str | None = None) -> CsvImportResult:
    from app.services.finance.serializers import profile_out, snapshot_out

    header, data, first_line, mapping = find_table(read_tables(raw, password))
    if len(data) > MAX_IMPORT_ROWS:
        raise AppError(f"Tệp có quá nhiều dòng (tối đa {MAX_IMPORT_ROWS:,}).".replace(",", "."), 413)
    cols = mapping.columns

    def get(row: list[Any], name: str) -> Any:
        index = cols.get(name)
        return row[index] if index is not None and index < len(row) else None

    # Statement convention: if any amount is negative, positives are money received.
    signed_file = "amount" in cols and any(
        (parse_signed_amount(get(r, "amount"))[0] or 0) < 0 for r in data if r
    )

    imported = skipped = duplicates = 0
    errors: list[str] = []
    seen_refs = _existing_refs(db, user) if "ref" in cols else set()
    profile, _ = profile_out(db, user)

    def skip(line: int, message: str) -> None:
        nonlocal skipped
        skipped += 1
        if len(errors) < 20:
            errors.append(f"Dòng {line}: {message}")

    for offset, row in enumerate(data):
        line = first_line + offset
        if not row or not any(cell_text(v) for v in row):
            continue

        status = fold(cell_text(get(row, "status")))
        if status and any(word in status for word in _FAILED_STATUS):
            skip(line, f"giao dịch có trạng thái “{cell_text(get(row, 'status'))}”, không nhập.")
            continue

        # Amount and direction: signed amount, or separate debit/credit columns.
        amount: Decimal | None = None
        txn_type: str | None = None
        if "debit" in cols or "credit" in cols:
            debit, err_d = parse_signed_amount(get(row, "debit"))
            credit, err_c = parse_signed_amount(get(row, "credit"))
            if err_d or err_c:
                skip(line, err_d or err_c or "")
                continue
            if debit and abs(debit) > 0:
                amount, txn_type = abs(debit), "expense"
            elif credit and abs(credit) > 0:
                amount, txn_type = abs(credit), "income"
        if amount is None and "amount" in cols:
            value, error = parse_signed_amount(get(row, "amount"))
            if error:
                skip(line, error)
                continue
            if value is not None and value != 0:
                amount = abs(value)
                if value < 0:
                    txn_type = "expense"
                elif signed_file or cell_text(get(row, "amount")).startswith("+"):
                    txn_type = "income"
        if amount is None or amount == 0:
            if any(cell_text(get(row, k)) for k in ("title", "date")):
                skip(line, "không có số tiền.")
            continue  # summary/footer rows are ignored silently

        explicit_type = fold(cell_text(get(row, "type")))
        if explicit_type:
            if explicit_type in _INCOME_TYPES or explicit_type.startswith(("thu", "nhan", "income", "credit")):
                txn_type = "income"
            elif explicit_type in _EXPENSE_TYPES or explicit_type.startswith(("chi", "expense", "debit", "thanh toan")):
                txn_type = "expense"
            else:
                skip(line, f"loại giao dịch “{cell_text(get(row, 'type'))}” không rõ thu hay chi.")
                continue

        title = cell_text(get(row, "title"))
        if txn_type is None:
            # Unsigned amount without type: text decides ("Nhận từ…" = income), default spending.
            txn_type = "income" if any(h in fold(title) for h in _INCOME_HINTS) else "expense"

        sender = cell_text(get(row, "sender"))
        receiver = cell_text(get(row, "merchant"))
        merchant = (sender if txn_type == "income" else receiver) or receiver or None
        if not title:
            title = merchant or "Giao dịch nhập từ tệp"

        ref = cell_text(get(row, "ref"))
        if ref:
            if ref in seen_refs:
                duplicates += 1
                continue
            seen_refs.add(ref)

        raw_date = get(row, "date")
        parsed_date = parse_date(raw_date)
        if raw_date not in (None, "") and parsed_date is None:
            skip(line, f"ngày “{cell_text(raw_date)}” không đọc được.")
            continue
        if parsed_date is None:
            parsed_date = dt.date.today()

        category_raw = cell_text(get(row, "category"))
        category = _category_from_label(category_raw) if category_raw else None
        if category is None:
            category = suggest_category(f"{title} {merchant or ''}", txn_type)

        note_parts = [cell_text(get(row, "note"))]
        if ref:
            note_parts.append(f"{REF_NOTE_PREFIX}{ref}")
        note = " · ".join(p for p in note_parts if p) or None

        try:
            payload = TransactionInput(
                title=title[:200],
                amount=int(amount),
                type=txn_type,
                category=category,
                date=parsed_date,
                note=note[:1000] if note else None,
                merchant=merchant[:160] if merchant else None,
            )
        except Exception as exc:  # noqa: BLE001 - report the row, keep importing
            skip(line, str(exc))
            continue
        db.add(
            Transaction(
                user_id=user.id,
                title=payload.title,
                amount=int(payload.amount),
                type=payload.type,
                category_id=payload.category,
                date=payload.date,
                note=payload.note,
                merchant=payload.merchant,
            )
        )
        signed = int(payload.amount) if payload.type == "income" else -int(payload.amount)
        profile.current_balance = int(profile.current_balance) + signed
        imported += 1

    db.commit()
    return CsvImportResult(
        imported=imported,
        skipped=skipped,
        duplicates=duplicates,
        errors=errors,
        columns={name: mapping.labels[name] for name in mapping.columns if name in mapping.labels},
        snapshot=snapshot_out(db, user),
    )
