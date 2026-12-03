"""Deterministic receipt parser: OCR lines → merchant, date, total, currency, items, category.

Rules:
* Never invent a value. A field that cannot be read is returned as ``None``.
* Every field carries a confidence (OCR line confidence × rule reliability) and a
  ``needs_review`` flag so the UI can ask the user to check it.
* Keyword matching is accent-insensitive because Tesseract often drops Vietnamese
  diacritics ("Tổng thanh toán" → "Tong thanh toan").
"""
from __future__ import annotations

import datetime as dt
import re
import unicodedata
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from typing import Any, Iterable

REVIEW_THRESHOLD = 0.8


@dataclass
class Line:
    text: str
    confidence: float = 0.9


@dataclass
class Field:
    value: Any = None
    confidence: float = 0.0
    source: str | None = None  # the OCR text the value was read from

    @property
    def needs_review(self) -> bool:
        return self.value is None or self.confidence < REVIEW_THRESHOLD


@dataclass
class Item:
    name: str
    quantity: float | None
    unit_price: float | None
    amount: float | None
    confidence: float
    discount: float | int | None = None  # line discount printed next to the item ("-7,400")


@dataclass
class Check:
    """Result of a consistency check between extracted values."""

    name: str
    status: str  # "ok" | "mismatch" | "info"
    message: str


# Summary amounts besides the total, in display order.
SUMMARY_KINDS = ("subtotal", "discount", "tax", "service", "paid", "change")


@dataclass
class ParsedReceipt:
    merchant: Field
    date: Field
    total: Field
    currency: Field
    category: Field
    items: list[Item] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    amount_candidates: list[Field] = field(default_factory=list)
    summary: dict[str, Field] = field(default_factory=dict)
    tax_included: bool = False
    checks: list[Check] = field(default_factory=list)
    # Other printed values that could be the total (other total rows, rows next to the label,
    # other OCR passes). Validation may pick one when the best read does not add up.
    total_alternatives: list[Field] = field(default_factory=list)

    @property
    def review_fields(self) -> list[str]:
        names = ("merchant", "date", "total", "currency", "category")
        return [name for name in names if getattr(self, name).needs_review]


# ── text helpers ────────────────────────────────────────────────────────────────


def fold(text: str) -> str:
    """Lowercase, strip Vietnamese diacritics, map đ→d (for keyword matching only)."""
    text = text.replace("Đ", "D").replace("đ", "d")
    decomposed = unicodedata.normalize("NFD", text)
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return stripped.lower()


_VOWELS = "aeiouy"


@lru_cache(maxsize=2048)
def _keyword_pattern(keyword: str) -> re.Pattern[str]:
    """Word-bounded pattern for a folded keyword.

    PaddleOCR sometimes drops a whole letter carrying two diacritics ("Thành tiền" →
    "Thành tin", "Tổng cộng" → "Tồng cng"). In multi-word keywords, each word of 4+ letters
    may therefore miss one inner vowel. Single words are matched exactly (too ambiguous).
    """
    words = keyword.split(" ")
    if len(words) == 1:
        body = re.escape(keyword)
    else:
        parts = []
        for word in words:
            options = {word}
            if len(word) >= 4:
                options |= {word[:i] + word[i + 1 :] for i in range(1, len(word)) if word[i] in _VOWELS}
            parts.append("(?:" + "|".join(re.escape(o) for o in sorted(options, key=len, reverse=True)) + ")")
        body = " ".join(parts)
    return re.compile(rf"(?<![a-z0-9]){body}(?![a-z0-9])")


def _has_any(folded: str, keywords: Iterable[str]) -> bool:
    return any(_keyword_pattern(k).search(folded) for k in keywords)


# ── amounts ─────────────────────────────────────────────────────────────────────

# Money-like tokens: optional currency symbol, digits with optional thousand groups and
# an optional 1-2 digit decimal part, optional trailing currency marker.
_AMOUNT_RE = re.compile(
    r"(?<![\w.,/:#*-])"
    r"(?P<neg>-)?\s?(?P<sym>[$€£₫])?\s?"
    r"(?P<num>\d{1,3}(?P<sep>[.,])\d{3}(?:(?P=sep)\d{3})*(?:[.,]\d{1,2})?|\d{4,}[.,]\d{3}|\d+(?:[.,]\d{1,2})?)"
    r"(?![\d/:])"
    r"\s?(?P<suffix>₫|vnđ|vnd|đ|d|usd|eur)?(?![a-z0-9])",
    flags=re.IGNORECASE,
)


@dataclass
class AmountToken:
    value: Decimal
    raw: str
    symbol: str | None
    has_decimals: bool
    malformed: bool = False  # e.g. "4150.000": thousand groups that cannot be right


def parse_number(raw: str, currency_hint: str | None = None) -> tuple[Decimal, bool] | None:
    """Parse '1.250.000', '1,234.56', '12.50', '98 100' → (value, has_decimals)."""
    s = raw.strip().replace(" ", "")
    if not s or not re.fullmatch(r"\d[\d.,]*", s):
        return None
    has_dot, has_comma = "." in s, "," in s
    if has_dot and has_comma:
        decimal_sep = "." if s.rfind(".") > s.rfind(",") else ","
        thousands_sep = "," if decimal_sep == "." else "."
        integer, _, frac = s.rpartition(decimal_sep)
        integer = integer.replace(thousands_sep, "")
        if len(frac) not in (1, 2):
            return None
        return Decimal(f"{integer}.{frac}"), True
    sep = "." if has_dot else "," if has_comma else None
    if sep is None:
        return Decimal(s), False
    parts = s.split(sep)
    if len(parts) > 2:
        if all(len(p) == 3 for p in parts[1:]):
            return Decimal("".join(parts)), False
        return None
    head, tail = parts
    if len(tail) == 3 and len(head) > 3:
        # "4150.000": impossible grouping, usually an OCR misread. Caller lowers confidence.
        return Decimal(head + tail), False
    if len(tail) == 3:
        # "98.100" / "1,234": thousands grouping (VND never uses 3 decimals).
        return Decimal(head + tail), False
    if len(tail) in (1, 2):
        if currency_hint == "VND" and len(tail) == 2 and len(head) <= 3:
            # "12,50" on a VND receipt is not a money value; keep but mark decimals.
            return Decimal(f"{head}.{tail}"), True
        return Decimal(f"{head}.{tail}"), True
    return None


_ID_PREFIX_RE = re.compile(r"(?:#|\bno\.?|\bnr\.?|\bso\b|\bid\b|\bref\b)\s*:?\s*$", flags=re.IGNORECASE)


# Substrings that contain digits but are never money: dates, times, phone numbers, percents.
_NOT_MONEY_RE = re.compile(
    r"\b\d{1,2}\s?[./-]\s?\d{1,2}\s?[./-]\s?\d{2,4}\b"  # 30.07.2007, 15/03/25
    r"|\b\d{4}-\d{1,2}-\d{1,2}\b"  # 2025-05-20
    r"|\b\d{1,2}:\d{2}(?::\d{2})?\b"  # 18:42, 13:29:17
    r"|\+?\b\d{3,4}[ -]\d{3}[ -]\d{3,4}\b"  # 806 064 4366, 033 853 67
    r"|\b\d+(?:[.,]\d+)?\s?%"  # 7.6%
)


def _mask_not_money(text: str) -> str:
    return _NOT_MONEY_RE.sub(lambda m: " " * len(m.group(0)), text)


def find_amounts(text: str, currency_hint: str | None = None) -> list[AmountToken]:
    tokens: list[AmountToken] = []
    text = _mask_not_money(text)
    folded = fold(text)
    for m in _AMOUNT_RE.finditer(text):
        parsed = parse_number(m.group("num"), currency_hint)
        if not parsed:
            continue
        digits = re.sub(r"\D", "", m.group("num"))
        if len(digits) >= 8 and digits == m.group("num").strip():
            continue  # ungrouped long number: reference, phone or tax ID, not money
        if _ID_PREFIX_RE.search(folded[: m.start()]):
            continue  # "# 30552", "No. 4104784", "Số HĐ 000123"
        value, has_decimals = parsed
        if m.group("neg"):
            value = -value
        suffix = (m.group("suffix") or "").lower()
        symbol = m.group("sym") or (suffix or None)
        malformed = bool(re.match(r"\d{4,}[.,]\d{3}", m.group("num").replace(" ", "")))
        tokens.append(
            AmountToken(value=value, raw=m.group(0).strip(), symbol=symbol, has_decimals=has_decimals, malformed=malformed)
        )
    return tokens


# ── currency ────────────────────────────────────────────────────────────────────

_VN_MARKERS = (
    "tong cong", "thanh tien", "tong tien", "thanh toan", "hoa don", "tien thua", "khach", "ngay", "cam on",
    "tien hang", "phieu tinh tien", "mat hang", "diem tich luy", "tien mat", "ma cqt", "nhan vien",
    "so luong", "don gia", "chuyen khoan", "phieu",
)
_ISO_CURRENCIES = (
    "VND", "USD", "EUR", "GBP", "CHF", "JPY", "CNY", "KRW", "THB", "SGD", "MYR", "IDR", "PHP",
    "AUD", "CAD", "HKD", "TWD", "INR", "NZD", "SEK", "NOK", "DKK", "PGK", "NGN",
)
# A second total "in USD", "Entspricht in Euro", "Quy đổi"… is a conversion of the real
# total; it must not become the total or decide the currency.
_CONVERSION_RE = re.compile(
    # "in USD" also as OCR reads it ("in USI", "in USE", "totalin USD").
    r"in\s+(?:usd|us[a-z]\b|eur|euro|us\s?dollars?|dollars?|vnd|chf|gbp)\b|entspricht|equivalent|tuong duong|quy doi"
    r"|converted|exchange rate|ty gia"
    # "Final total ia USD", "Total tn EUR": total keyword, one short (OCR-damaged) word, code.
    r"|total\s*\w{1,3}\s+(?:usd|eur|euro|vnd|chf|gbp)\b",
)


def is_conversion_line(text: str) -> bool:
    return bool(_CONVERSION_RE.search(fold(text)))


def _currency_in(text: str) -> str | None:
    raw = text.lower()
    folded = fold(text)
    if "₫" in raw or "vnđ" in raw or _has_any(folded, ("vnd",)) or re.search(r"\d\s*dong\b", folded):
        return "VND"
    if re.search(r"\d\s?đ(?![a-zà-ỹ])", raw):
        return "VND"
    for code in _ISO_CURRENCIES[1:]:
        if _has_any(folded, (code.lower(),)):
            return code
    # Symbols only count next to a number: OCR noise ("C€A", "Z£V") is full of stray symbols.
    for symbol, code in (("$", "USD"), ("€", "EUR"), ("£", "GBP"), ("¥", "JPY")):
        if re.search(rf"{re.escape(symbol)}\s?\d|\d\s?{re.escape(symbol)}", raw):
            return code
    if _has_any(folded, ("euro",)):
        return "EUR"
    return None


def _vietnamese_evidence(lines: list[Line]) -> int:
    folded_all = fold(" ".join(line.text for line in lines))
    return sum(1 for marker in _VN_MARKERS if marker in folded_all)


def detect_currency(lines: list[Line], total_line: Line | None) -> Field:
    if total_line is not None:
        found = _currency_in(total_line.text)
        if not found and re.search(r"\d\s?[dđ]\s*$", total_line.text.lower()):
            found = "VND"  # "98.100 d": the đ sign often loses its stroke in OCR
        if found:
            return Field(found, round(min(0.97, total_line.confidence + 0.02), 3), total_line.text)
    counts: dict[str, tuple[int, float, str]] = {}
    for line in lines:
        if is_conversion_line(line.text) or line.confidence < 0.5:
            continue  # conversions, and garbage lines whose "symbols" are noise
        found = _currency_in(line.text)
        if found:
            n, conf, src = counts.get(found, (0, 0.0, line.text))
            counts[found] = (n + 1, max(conf, line.confidence), src)
    vn_evidence = _vietnamese_evidence(lines)
    grouped_whole = [
        t
        for line in lines
        if not is_conversion_line(line.text)
        for t in find_amounts(line.text)
        if re.search(r"\d[.,]\d{3}\b", t.raw) and not t.has_decimals and t.value >= 10_000
    ]
    if counts:
        best = max(counts.items(), key=lambda kv: kv[1][0])
        currency, (n, conf, src) = best
        # One weak foreign symbol on a clearly Vietnamese receipt is more likely OCR noise, and
        # one foreign code among many "45,000"-style amounts is a conversion line OCR damaged.
        noise = currency != "VND" and n == 1 and ((conf < 0.8 and vn_evidence >= 3) or len(grouped_whole) >= 3)
        if not noise:
            reliability = 0.95 if n >= 2 else 0.85
            return Field(currency, round(min(0.9, conf * reliability), 3), src)
    if vn_evidence >= 2:
        # Vietnamese wording and no other currency symbol: VND, but ask the user to confirm.
        return Field("VND", 0.7, "suy ra từ ngôn ngữ hóa đơn")
    # Several thousand-grouped whole amounts and no decimals (e.g. "45,000 … 1,030,000") is
    # typical of VND receipts printed in English. Still flagged for the user to confirm.
    grouped = [
        t
        for line in lines
        if not is_conversion_line(line.text)
        for t in find_amounts(line.text)
        if re.search(r"\d[.,]\d{3}\b", t.raw) and not t.has_decimals and t.value >= 10_000
    ]
    decimals = [t for line in lines if not is_conversion_line(line.text) for t in find_amounts(line.text) if t.has_decimals]
    if len(grouped) >= 3 and len(decimals) <= len(grouped) // 3:
        return Field("VND", 0.6, "suy ra từ định dạng số tiền (nghìn đồng)")
    return Field(None, 0.0)


# ── total ───────────────────────────────────────────────────────────────────────

# The amount actually payable. Checked before any other summary keyword.
_STRONG_TOTAL = (
    "tong thanh toan", "tong tien thanh toan", "tien can thanh toan", "so tien can thanh toan",
    "can thanh toan", "phai thanh toan", "so tien thanh toan", "khach phai tra", "khach can tra",
    "tong phai tra", "tong tien phai tra", "grand total", "amount due", "total due", "balance due",
    "total amount", "amount payable", "total payable", "net total", "total to pay",
)
# (keywords, reliability). Higher reliability wins; within a tier the last line wins
# (grand totals are printed after subtotals).
_TOTAL_TIERS: list[tuple[tuple[str, ...], float]] = [
    (_STRONG_TOTAL, 0.95),
    (("tong cong", "tong tien", "tong so tien", "total", "tong"), 0.88),
    # Single-price documents (metro/bus/train tickets, parking): the fare is the amount paid.
    (("gia ve", "tien ve", "fare", "ticket price", "gia cuoc"), 0.85),
    (("thanh tien", "thanh toan", "amount", "net"), 0.7),
]
# Other summary lines. Order matters: change/paid before subtotal before discount/tax, and
# all of them before the weaker total keywords ("TỔNG TIỀN HÀNG" is goods subtotal, not total).
_SUMMARY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "change": ("tien thua", "tien thoi", "tien tra lai", "tra lai khach", "tra lai", "change", "tien du"),
    "paid": (
        "tien khach dua", "khach dua", "tien mat khach dua", "tien khach tra", "khach tra", "tien nhan",
        "tien mat", "cash", "tendered", "amount paid", "paid", "thanh toan the", "quet the", "the tin dung",
        "the ngan hang", "card", "visa", "master", "mastercard", "chuyen khoan", "momo", "zalopay", "vnpay",
        "shopeepay", "payment",
    ),
    "subtotal": (
        "tong tien hang", "tien hang", "cong tien hang", "tong cong tien hang", "tam tinh", "subtotal",
        "sub total", "sub-total", "tong truoc thue", "items total",
    ),
    "discount": (
        "giam gia", "chiet khau", "khuyen mai", "km", "discount", "voucher", "coupon", "uu dai", "giam tru",
    ),
    "tax": ("vat", "thue", "gtgt", "tax", "mwst", "gst", "incl", "inkl"),
    "service": (
        "phi dich vu", "phi phuc vu", "service charge", "service fee", "svc", "tip", "phi giao hang",
        "delivery fee", "phi van chuyen", "shipping",
    ),
}
_SUMMARY_ORDER = ("change", "paid", "subtotal", "discount", "tax", "service")
_TAX_INCLUDED = ("incl", "includes", "included", "da gom", "bao gom", "da bao gom")
# Kept for callers that only need "is this a non-total summary/table line".
_NOT_TOTAL = tuple(k for kind in _SUMMARY_ORDER for k in _SUMMARY_KEYWORDS[kind]) + (
    "don gia", "unit price", "so luong", "qty", "diem", "points",
)


def classify_summary(text: str) -> tuple[str, float] | None:
    """Which receipt summary line this is: total / subtotal / discount / tax / service / paid / change."""
    folded = fold(text)
    # OCR often drops the space between words ("Tổngthanh toán", "TONG TIENHANG").
    compact = re.sub(r"[^a-z]", "", folded)

    def has(keywords: tuple[str, ...]) -> bool:
        if _has_any(folded, keywords):
            return True
        return any(
            " " in k and len(k.replace(" ", "")) >= 7 and k.replace(" ", "") in compact for k in keywords
        )

    if has(_STRONG_TOTAL):
        return "total", 0.95
    for kind in _SUMMARY_ORDER:
        if has(_SUMMARY_KEYWORDS[kind]):
            return kind, 0.9
    for keywords, reliability in _TOTAL_TIERS[1:]:
        if has(keywords):
            return "total", reliability
    return None


def repair_numbers(text: str) -> str:
    """Light, safe OCR repairs inside numbers: 'O'/'o' between digits → 0, '162, .700' → '162,700'."""
    text = re.sub(r"(?<=\d)[Oo](?=\d)|(?<=\d[.,]\d\d)[Oo]\b", "0", text)
    # "162, .700" / "162. 700" → "162,700"; not "Q.1, 189C" (digits followed by a letter).
    return re.sub(r"(?<=\d)([.,])(?:\s*[.,]|\s+)\s*(?=\d{3}(?![\d\w]))", r"\1", text)


def repair_summary_numbers(text: str) -> str:
    """Stronger repairs for summary lines only, where the line holds one amount:
    '1 62,700' → '162,700' (digit split off by a gap), '-7 400' → '-7400' (space as thousands)."""
    text = repair_numbers(text)

    def join_split(m: re.Match[str]) -> str:
        head = m.group(1) + m.group(2)
        return head + m.group(3) if len(head) <= 3 else m.group(0)

    text = re.sub(r"(?<![\d.,])(\d{1,2}) (\d{1,2})([.,]\d{3})(?!\d)", join_split, text)
    return re.sub(r"(?<![\d.,])(-?\d{1,3}) (\d{3})(?![\d.,])", r"\1\2", text)


def _money_like(token: AmountToken, currency_hint: str | None) -> bool:
    if token.has_decimals or token.symbol:
        return True
    if currency_hint not in (None, "VND"):
        return False
    return abs(token.value) >= 1000


def _money_tokens(text: str, currency_hint: str | None) -> list[AmountToken]:
    tokens = find_amounts(text, currency_hint)
    if currency_hint == "VND":
        tokens = [t for t in tokens if abs(t.value) >= 1000 and not t.has_decimals]
    return [t for t in tokens if t.value > 0]


def detect_summary(lines: list[Line], currency_hint: str | None) -> tuple[dict[str, Field], bool]:
    """Subtotal, discount, tax, service charge, amount paid and change (never the total)."""
    found: dict[str, Field] = {}
    tax_included = False
    for line in lines:
        kind_rel = classify_summary(line.text)
        if not kind_rel or kind_rel[0] == "total" or is_conversion_line(line.text):
            continue
        kind, reliability = kind_rel
        tokens = [
            t
            for t in find_amounts(repair_summary_numbers(line.text), currency_hint)
            if t.value != 0 and _money_like(t, currency_hint)
        ]
        if not tokens:
            continue
        confidence = round(reliability * line.confidence, 3)
        if kind == "subtotal":
            negatives = [t for t in tokens if t.value < 0]
            if negatives and "discount" not in found:
                # "TỔNG TIỀN HÀNG  -7,400  162,700": total discount column on the subtotal line.
                found["discount"] = Field(_as_number_abs(negatives[-1]), confidence, line.text)
            tokens = [t for t in tokens if t.value > 0]
            if not tokens:
                continue
        token = tokens[-1]
        value = _as_number_abs(token)
        if kind == "tax" and _has_any(fold(line.text), _TAX_INCLUDED):
            tax_included = True
        # Grand subtotals are printed last; for the others the first occurrence is the summary.
        if kind not in found or kind == "subtotal":
            found[kind] = Field(value, confidence, line.text)
    return found, tax_included


def _as_number_abs(token: AmountToken) -> float | int:
    value = abs(token.value)
    return float(value) if token.has_decimals else int(value)


_SLASH_DIGIT_RE = re.compile(r"(?<![\d/])(\d{1,2})/(\d{3})(?![\d/])\s*(vnd|vnđ|đ|d)?", re.IGNORECASE)


def _repair_slash_digit(text: str) -> AmountToken | None:
    """Repair the common OCR confusion 7 → '/' inside an amount ("1/000 VND" → 17000).

    Only used on total-keyword lines, only when the line has no readable amount, and the
    result is always low-confidence so the user reviews it.
    """
    m = _SLASH_DIGIT_RE.search(text)
    if not m:
        return None
    value = Decimal(f"{m.group(1)}7{m.group(2)}")
    return AmountToken(value=value, raw=m.group(0).strip(), symbol=(m.group(3) or None), has_decimals=False)


_SECOND_LABEL_RE = re.compile(
    r"\b(incl|inkl|vat|mwst|tax|thue|cash|change|tien mat|tien thua|khach dua|tien khach)\b"
)


def _fold_with_map(text: str) -> tuple[str, list[int]]:
    """Like fold() but character by character, with the original index of every folded char."""
    out: list[str] = []
    index_map: list[int] = []
    for index, ch in enumerate(text):
        for folded_ch in fold(ch) if not ch.isspace() else " ":
            out.append(folded_ch)
            index_map.append(index)
    return "".join(out), index_map


def _cut_at_second_label(line: Line) -> Line:
    folded, index_map = _fold_with_map(line.text)
    total_at = min((m.start() for m in re.finditer(r"tong|total|thanh toan|thanh tien|gia ve", folded)), default=None)
    if total_at is None:
        return line
    for m in _SECOND_LABEL_RE.finditer(folded):
        # Only a label that follows an amount (otherwise it is part of the total label itself,
        # e.g. "Tổng thanh toán (đã gồm VAT)").
        if m.start() > total_at and re.search(r"\d", folded[total_at : m.start()]):
            return Line(line.text[: index_map[m.start()]].rstrip(" :|,"), line.confidence)
    return line


def _amount_only(text: str) -> bool:
    """A row holding just one amount (its label sits on the row above/below on tilted photos).
    Item rows ("1  19.50  19.50": qty, price, amount) have several numbers and do not count."""
    letters = re.sub(r"(?i)vnd|vnđ|usd|eur|chf", "", text)
    if sum(ch.isalpha() for ch in letters) > 4 or classify_summary(text) is not None:
        return False
    return len(find_amounts(repair_summary_numbers(text))) == 1


def detect_total(lines: list[Line], currency_hint: str | None) -> tuple[Field, Line | None]:
    candidates = detect_total_candidates(lines, currency_hint)
    if not candidates:
        return Field(None, 0.0), None
    return candidates[0]


def detect_total_candidates(lines: list[Line], currency_hint: str | None) -> list[tuple[Field, Line]]:
    """All plausible totals, best first. Alternatives (other total rows, amount-only rows next
    to the total label) let validation pick a printed value that adds up when the best read
    does not."""
    found: list[tuple[float, int, AmountToken, Line]] = []
    for index, line in enumerate(lines):
        # OCR sometimes joins the total row with the next summary row
        # ("Total: CHF 54.50 Incl. 7.6% MwSt 3.85"): only read the part before the second label.
        line = _cut_at_second_label(line)
        kind_rel = classify_summary(line.text)
        # "Tổng thanh toán (đã gồm VAT)" is still the grand total (strong keywords win);
        # subtotal / cash / change / tax lines are never the total.
        if not kind_rel or kind_rel[0] != "total":
            continue
        reliability = kind_rel[1]
        conversion = is_conversion_line(line.text)
        for offset in (-1, 1):
            # Curved/tilted photos put the amount on its own row just above or below the label.
            adjacent = index + offset
            if 0 <= adjacent < len(lines) and _amount_only(lines[adjacent].text) and not conversion:
                for token in _money_tokens(repair_summary_numbers(lines[adjacent].text), currency_hint):
                    if _money_like(token, currency_hint):
                        merged = Line(f"{line.text} | {lines[adjacent].text}", min(line.confidence, lines[adjacent].confidence))
                        found.append((reliability - 0.12, index, token, merged))
        tokens = [t for t in _money_tokens(repair_summary_numbers(line.text), currency_hint) if _money_like(t, currency_hint)]
        source_line = line
        if not tokens:
            repaired = _repair_slash_digit(line.text)
            if repaired is not None:
                # "Giá vé: 1/000 VND": thermal-print "7" read as "/". Low confidence → review.
                tokens = [repaired]
                reliability *= 0.6
        if currency_hint != "VND" and not any(t.has_decimals for t in tokens):
            # "Total : CHF 54 50": OCR dropped the decimal point. Recover it on this line
            # before borrowing a number from the next one, but trust it less.
            split = re.search(r"(?<![\d.,])(\d{1,6})\s(\d{2})\s*$", line.text)
            if split:
                tokens = [AmountToken(Decimal(f"{split.group(1)}.{split.group(2)}"), split.group(0), None, True)]
                reliability *= 0.75
        if not tokens and index + 1 < len(lines):
            # "TỔNG CỘNG" on one line and the number on the next (common on photos).
            nxt = lines[index + 1]
            if classify_summary(nxt.text) is None:
                tokens = [
                    t for t in _money_tokens(repair_summary_numbers(nxt.text), currency_hint) if _money_like(t, currency_hint)
                ]
                source_line = Line(f"{line.text} {nxt.text}", min(line.confidence, nxt.confidence))
                reliability -= 0.08
        if not tokens:
            continue
        if conversion:
            reliability -= 0.3  # "Final total in USD": a conversion, not the amount paid
        # The amount is printed at the end of the line; the others stay as alternatives.
        found.append((reliability, index, tokens[-1], source_line))
        for token in tokens[:-1]:
            found.append((reliability - 0.2, index, token, source_line))
    # Best first: highest reliability, then the later line (grand totals come last).
    found.sort(key=lambda c: (c[0], c[1]), reverse=True)
    results: list[tuple[Field, Line]] = []
    seen: set[Decimal] = set()
    for reliability, _index, token, line in found:
        if token.value in seen:
            continue
        seen.add(token.value)
        value: float | int = float(token.value) if token.has_decimals else int(token.value)
        if token.malformed:
            reliability *= 0.5
        results.append((Field(value, round(max(0.0, reliability) * line.confidence, 3), line.text), line))
    return results


# ── date ────────────────────────────────────────────────────────────────────────

_MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3, "apr": 4, "april": 4,
    "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7, "aug": 8, "august": 8, "sep": 9, "sept": 9,
    "september": 9, "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}
_MONTH_NAMES = "|".join(sorted(_MONTHS, key=len, reverse=True))
_DATE_KEYWORDS = ("ngay", "date", "thoi gian", "time", "ngay ban", "ngay in", "dated")
_ISSUE_DATE_KEYWORDS = ("xuat phieu", "ngay xuat", "ngay ban", "ngay giao dich", "issued", "issue date", "transaction date")
_NOT_TRANSACTION_DATE = (
    "hieu luc", "het han", "han su dung", "hsd", "expire", "expires", "expiry", "valid until", "valid thru",
    "bao hanh", "warranty", "han thanh toan", "due date",
)

_ISO_RE = re.compile(r"(?<!\d)(\d{4})[-/.](\d{2}|\d)[-/.](\d{2}(?=\d{2}:\d{2})|\d{1,2}(?!\d))")
# Same separator on both sides ("23/11/2026", "30. 07. 2007"), so "4:0:0 - 23/11/2026" does not
# match "0 - 23/11" and swallow the real date.
# "/13:29:17" right after the year is a time ("30.07.2007/13:29:17"), not a longer number.
# PaddleOCR drops spaces: "Ngày:15/03/2025" (colon after a word is fine, after a digit it is a
# time) and "15/03/202518:42" (time glued to a 4-digit year).
_GLUED_TIME = r"(?=\d{1,2}:\d{2})"
_NUMERIC_RE = re.compile(
    r"(?<!\d)(?<!\d:)(\d{1,2})\s?([-/.])\s?(\d{1,2})\s?\2\s?(\d{4}(?:(?!\d)|" + _GLUED_TIME + r")|\d{2}(?!\d))"
    r"(?!/(?!\d{1,2}:\d{2})\d)"
)
_VN_WORDS_RE = re.compile(r"ngay\s*(\d{1,2})\s*thang\s*(\d{1,2})\s*nam\s*(\d{4})")
_EN_DMY_RE = re.compile(
    rf"(?<!\w)(\d{{1,2}})(?:st|nd|rd|th)?[\s-]+({_MONTH_NAMES})\.?[\s,-]+(\d{{4}}|\d{{2}})(?![\d:])"
)
_EN_MDY_RE = re.compile(
    # PaddleOCR often drops the spaces: "Sept06,2024,21:25".
    rf"(?<!\w)({_MONTH_NAMES})\.?\s*(\d{{1,2}})(?:st|nd|rd|th)?,?\s*(\d{{4}})(?!\d)"
)
# "3/6/12 months warranty", "30 ngày đổi trả": numbers followed by a duration word.
_DURATION_AFTER_RE = re.compile(r"^\s*(?:months?|thang|nam|years?|days?|ngay|weeks?|tuan)\b")


def _valid(year: int, month: int, day: int, today: dt.date) -> dt.date | None:
    if year < 100:
        year += 2000
    try:
        value = dt.date(year, month, day)
    except ValueError:
        return None
    if value.year < 2000 or value > today + dt.timedelta(days=1):
        return None
    return value


def detect_date(lines: list[Line], *, prefer_dmy: bool, today: dt.date | None = None) -> Field:
    today = today or dt.date.today()
    candidates: list[tuple[float, int, dt.date, Line]] = []
    folded_lines = [fold(line.text) for line in lines]
    for index, line in enumerate(lines):
        folded = folded_lines[index]
        neighbours = " ".join(folded_lines[max(0, index - 1) : index + 2])
        keyword_bonus = 0.05 if _has_any(folded, _DATE_KEYWORDS) else 0.0
        if _has_any(folded, _ISSUE_DATE_KEYWORDS):
            keyword_bonus += 0.06
        elif _has_any(neighbours, _ISSUE_DATE_KEYWORDS):
            keyword_bonus += 0.03  # OCR often splits "Xuất phiếu lúc:" from its date
        if _has_any(folded, _NOT_TRANSACTION_DATE):
            keyword_bonus -= 0.2  # "Có hiệu lực đến 23/11/2026" is an expiry, not the purchase
        found: list[tuple[dt.date, float]] = []
        for m in _ISO_RE.finditer(line.text):
            d = _valid(int(m.group(1)), int(m.group(2)), int(m.group(3)), today)
            if d:
                found.append((d, 0.95))
        for m in _VN_WORDS_RE.finditer(folded):
            d = _valid(int(m.group(3)), int(m.group(2)), int(m.group(1)), today)
            if d:
                found.append((d, 0.95))
        for m in _EN_DMY_RE.finditer(folded):
            d = _valid(int(m.group(3)), _MONTHS[m.group(2)], int(m.group(1)), today)
            if d:
                found.append((d, 0.93 if len(m.group(3)) == 4 else 0.86))
        for m in _EN_MDY_RE.finditer(folded):
            d = _valid(int(m.group(3)), _MONTHS[m.group(1)], int(m.group(2)), today)
            if d:
                found.append((d, 0.93))
        if not found:
            for m in _NUMERIC_RE.finditer(line.text):
                if _DURATION_AFTER_RE.match(fold(line.text[m.end():])):
                    continue
                if re.match(r"\s*(?:am|pm|a\.m|p\.m|gio|h\b)", fold(line.text[m.end():])):
                    continue  # "03.22.04 PM" is a time, not a date
                if len(m.group(4)) == 2 and 2000 + int(m.group(4)) < today.year - 20:
                    continue  # two-digit years far in the past are times/codes, not receipt dates
                a, b, year = int(m.group(1)), int(m.group(3)), int(m.group(4))
                dmy = _valid(year, b, a, today)
                mdy = _valid(year, a, b, today)
                if dmy and mdy and dmy != mdy:
                    # Both readings valid (e.g. 04/05/2025): ambiguous day/month order.
                    found.append((dmy if prefer_dmy else mdy, 0.78 if prefer_dmy else 0.6))
                elif dmy or mdy:
                    reliability = 0.9 if len(m.group(4)) == 4 else 0.8
                    found.append((dmy or mdy, reliability))  # type: ignore[arg-type]
        # Transaction dates are printed in the header; footers carry warranty/expiry dates.
        position_bonus = 0.03 * (1 - index / max(1, len(lines)))
        for value, reliability in found:
            candidates.append((reliability + keyword_bonus + position_bonus, index, value, line))
    if not candidates:
        return Field(None, 0.0)
    reliability, _index, value, line = max(candidates, key=lambda c: (c[0], -c[1]))
    return Field(value.isoformat(), round(min(0.97, reliability * line.confidence), 3), line.text)


# ── merchant ────────────────────────────────────────────────────────────────────

_MERCHANT_SKIP = (
    "hoa don", "phieu", "receipt", "invoice", "bill", "mst", "ma so thue", "tax", "tel", "dt", "sdt",
    "dien thoai", "hotline", "phone", "fax", "dia chi", "address", "ngay", "date", "so hd", "so phieu",
    "www", "http", "email", "cashier", "thu ngan", "khach hang", "customer",
    "chi nhanh", "branch", "thoi gian", "ky hieu", "mau so", "so may", "pos", "printed", "pax",
    "check in", "check out", "salesman", "vat reg", "reg no",
    # Summary lines (a rotated/garbled read can put "CHANGE TOTAL" first).
    "total", "subtotal", "change", "tong cong", "tong tien", "tien thua", "tien thoi",
    # The same words with the first letter lost at the paper edge.
    "ustomer", "ashier", "rinted", "alesman",
)
# Status/banner lines that are never a merchant name.
_STATUS_LINES = (
    "success", "successful", "approved", "paid", "completed", "thank you", "welcome", "customer copy",
    "merchant copy", "xin cam on", "cam on", "thanh cong", "da thanh toan", "copy",
)
_ADDRESS_HINTS = ("duong", "phuong", "quan", "street", "st.", "road", "ave", "tp.", "tp ", "q.", "p.", "huyen", "tinh", "district", "ward")
# "OPay Transaction Receipt", "Grab Receipt" → the brand before the document word.
_BRAND_DOC_RE = re.compile(r"^(?P<brand>.+?)\s+(?:(?:transaction|payment|sales|tax)\s+)?(?:receipt|invoice)$", re.IGNORECASE)


# Legal-entity words: a line with these is the seller even if it contains "đường" (street) or
# digits, e.g. "CTY TNHH MTV ĐƯỜNG SẮT ĐÔ THỊ SỐ 1".
_COMPANY_MARKERS = ("cty", "cong ty", "tnhh", "co phan", "jsc", "ltd", "llc", "inc", "corp", "corporation", "company")
_SECTION_HEADERS = ("beverage", "beverages", "drinks", "food", "foods", "do uong", "mon an", "thuc an", "items", "menu")
_CITY_WORDS = (
    "thanh pho", "tphcm", "tp hcm", "ho chi minh", "ha noi", "da nang", "hai phong", "can tho", "viet nam",
    "vietnam",
)
MERCHANT_MIN_LINE_CONFIDENCE = 0.5


# Column header rows of the item table ("Mặt hàng  KM  T.Tiền", "Item  Qty  Price").
_TABLE_HEADER = (
    "mat hang", "ten hang", "ten san pham", "t.tien", "thanh tien", "don gia", "so luong", "dvt",
    "qty", "unit price", "description", "item price",
)

# Retail chains whose name is often only a logo at the top but appears in the text (website,
# hotline, footer). Patterns are folded (lowercase, no accents).
_KNOWN_BRANDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("WinMart", ("winmart", "win mart", "vinmart")),
    ("Co.opmart", ("co.opmart", "coopmart", "co.op mart")),
    ("Co.op Food", ("co.op food", "coopfood")),
    ("Bách Hóa Xanh", ("bach hoa xanh", "bachhoaxanh")),
    ("Circle K", ("circle k", "circlek")),
    ("GS25", ("gs25",)),
    ("FamilyMart", ("familymart", "family mart")),
    ("7-Eleven", ("7-eleven", "7eleven", "7 eleven")),
    ("Ministop", ("ministop",)),
    ("Lotte Mart", ("lotte mart", "lottemart")),
    ("AEON", ("aeon",)),
    ("MM Mega Market", ("mega market", "mmvietnam")),
    ("Kingfoodmart", ("kingfoodmart",)),
    ("Highlands Coffee", ("highlands coffee", "highlandscoffee", "highlands")),
    ("Phúc Long", ("phuc long", "phuclong")),
    ("The Coffee House", ("the coffee house", "thecoffeehouse")),
    ("Starbucks", ("starbucks",)),
    ("Katinat", ("katinat",)),
    ("KFC", ("kfc",)),
    ("Lotteria", ("lotteria",)),
    ("Jollibee", ("jollibee",)),
    ("McDonald's", ("mcdonald",)),
    ("Pizza Hut", ("pizza hut", "pizzahut")),
    ("Nhà thuốc Long Châu", ("long chau", "nhathuoclongchau")),
    ("Pharmacity", ("pharmacity",)),
    ("Nhà thuốc An Khang", ("nhathuocankhang", "nha thuoc an khang")),
    ("Guardian", ("guardian",)),
    ("Petrolimex", ("petrolimex",)),
    ("PV Oil", ("pvoil", "pv oil")),
    ("Thế Giới Di Động", ("the gioi di dong", "thegioididong")),
    ("Điện Máy Xanh", ("dien may xanh", "dienmayxanh")),
    ("FPT Shop", ("fptshop", "fpt shop")),
    ("CellphoneS", ("cellphones",)),
    ("Uniqlo", ("uniqlo",)),
    ("Walmart", ("walmart",)),
    ("Tesco", ("tesco",)),
    ("Costco", ("costco",)),
)


def detect_brand(lines: list[Line]) -> Field:
    """Known chain mentioned anywhere in the text, tolerant to OCR typos in long names
    ("winmartyna", "winmiart" → WinMart). The name is read from the receipt, not guessed."""
    import difflib

    hits: dict[str, list[tuple[int, float, str]]] = {}
    for index, line in enumerate(lines):
        if line.confidence < 0.3:
            continue  # pure noise
        folded = fold(line.text)
        tokens = re.findall(r"[a-z0-9.]+", folded)
        for canonical, patterns in _KNOWN_BRANDS:
            matched = False
            for pattern in patterns:
                # Short names ("aeon", "kfc", "gs25") appear by chance in noise; need a clean line.
                if len(pattern) < 6 and line.confidence < 0.6:
                    continue
                if _has_any(folded, (pattern,)):
                    matched = True
                elif len(pattern) >= 6 and " " not in pattern:
                    # Long single-word names (also inside domains "winmart.vn"): substring or 1 typo.
                    if any(
                        pattern in token or difflib.SequenceMatcher(None, pattern, token[: len(pattern) + 1]).ratio() >= 0.85
                        for token in tokens
                        if len(token) >= len(pattern) - 1
                    ):
                        matched = True
                if matched:
                    break
            if matched:
                hits.setdefault(canonical, []).append((index, line.confidence, line.text))
    if not hits:
        return Field(None, 0.0)
    canonical, occurrences = max(hits.items(), key=lambda kv: (len(kv[1]), -kv[1][0][0]))
    first_index, _conf, source = occurrences[0]
    reliability = 0.85 if first_index <= 2 else 0.72  # header mention vs. footer/website only
    if len(occurrences) >= 2:
        reliability += 0.05
    return Field(canonical, round(min(0.9, reliability), 3), source)


MAX_ITEMS = 200  # long supermarket receipts exceed 50 lines; the cap only guards against garbage
MERCHANT_MIN_CONFIDENCE = 0.55  # below this an empty field is more useful than OCR noise


def detect_merchant(lines: list[Line]) -> Field:
    """Merchant from the header lines, cross-checked with known brand names in the text."""
    result = _detect_merchant(lines)
    if result.value is not None and result.confidence < MERCHANT_MIN_CONFIDENCE:
        return Field(None, 0.0)
    return result


def _detect_merchant(lines: list[Line]) -> Field:
    line_field = _merchant_from_header(lines)
    brand = detect_brand(lines)
    if brand.value is None:
        return line_field
    if line_field.value is None:
        return brand
    if fold(brand.value) in fold(line_field.value) or any(
        pattern in fold(line_field.value) for name, patterns in _KNOWN_BRANDS if name == brand.value for pattern in patterns
    ):
        # The header line names the same chain (and is more specific, e.g. the branch).
        return Field(line_field.value, max(line_field.confidence, brand.confidence), line_field.source)
    return line_field if line_field.confidence >= brand.confidence else brand


_LEADING_JUNK_RE = re.compile(r"^(?:(?:[^\w\s]+\w?|\w|\w?[^\w\s]+)\s+)+(?=[^\W\d_]{3,})")


def _merchant_from_header(lines: list[Line]) -> Field:
    for position, line in enumerate(lines[:6]):
        text = line.text.strip(" -_=*:|.,'\"`~“”‘’")
        # OCR noise before the name ("Ñ +t CTY TNHH …" → "CTY TNHH …").
        text = _LEADING_JUNK_RE.sub("", text)
        if fold(text).strip(" :") in _SECTION_HEADERS:
            break  # the item list starts here; the merchant is always above it
        if _has_any(fold(text), _TABLE_HEADER) or re.search(r"\bt\.\s?ti|\bhang\s+km\b|\bkm\s+t\b", fold(text)):
            break  # item table header row (also OCR-damaged: "Mét hang KM T.Tidr")
        if any(t.has_decimals or t.value >= 1000 for t in find_amounts(text)) and _QTY_X_RE.search(text):
            break  # first priced item line
        if position + 1 < len(lines):
            following = lines[position + 1].text
            if _QTY_X_RE.search(following) and any(t.has_decimals or t.value >= 1000 for t in find_amounts(following)):
                break  # "Vn Coffee" above "2 x 45,000 = 90,000" is an item name, not the store
        if line.confidence < MERCHANT_MIN_LINE_CONFIDENCE:
            continue  # OCR noise; better to leave the merchant empty than to show garbage
        brand = _BRAND_DOC_RE.match(text)
        if brand and sum(ch.isalpha() for ch in brand.group("brand")) >= 2:
            reliability = 0.8 if position == 0 else 0.7
            return Field(brand.group("brand")[:160], round(reliability * line.confidence, 3), line.text)
        folded = fold(text)
        if folded.strip(" !.") in _STATUS_LINES or _has_any(folded, ("thank you", "cam on")):
            continue
        letters = sum(ch.isalpha() for ch in text)
        digits = sum(ch.isdigit() for ch in text)
        if letters < 3 or digits > letters * 0.4:
            continue
        if not re.search(r"[^\W\d_]{3,}", text):
            continue  # OCR fragments like "HI. EU D1" contain no real word
        if _has_any(folded, _MERCHANT_SKIP) or "@" in text:
            continue
        is_company = _has_any(folded, _COMPANY_MARKERS)
        if digits and not is_company and any(hint in folded for hint in _ADDRESS_HINTS):
            continue
        if not is_company and _has_any(folded, _CITY_WORDS):
            continue  # "THÀNH PHỐ HỒ CHÍ MINH" is part of the address block
        if find_amounts(text) and digits >= 4:
            continue
        reliability = 0.88 if position == 0 else 0.75
        return Field(text[:160], round(reliability * line.confidence, 3), line.text)
    return Field(None, 0.0)


# ── items (best effort) ─────────────────────────────────────────────────────────

_ITEM_SKIP = _NOT_TOTAL + tuple(k for kws, _ in _TOTAL_TIERS for k in kws) + _MERCHANT_SKIP + (
    "cam on", "thank", "wifi", "pass", "so luong", "don gia", "mat hang",
)
_QTY_X_RE = re.compile(r"(?<![\w.,])(\d{1,3}(?:[.,]\d{1,3})?)\s*[xX×*]\s*(?=\S)")


def _as_number(token: AmountToken) -> float | int:
    return float(token.value) if token.has_decimals else int(token.value)


_LINE_END_SPLIT_RE = re.compile(r"(?<![\d.,])(\d{1,3}) (\d{3})\s*$")


def detect_items(lines: list[Line], currency_hint: str | None) -> list[Item]:
    """Best-effort line items: 'name [qty x unit | qty unit] [-discount] amount'. Never required."""
    items: list[Item] = []
    # Many POS printers put the item name on its own line and "1 x 115,000 = 115,000" below.
    pending_name: str | None = None
    for line in lines:
        # "42 200" at the end of an item line is one amount with a space as thousands separator.
        text = _LINE_END_SPLIT_RE.sub(r"\1\2", repair_numbers(line.text))
        folded = fold(text)
        kind = classify_summary(text)
        if kind and kind[0] in ("total", "subtotal") and find_amounts(text) and items:
            break  # items are listed before the totals; what follows is footer text
        if line.confidence < 0.5:
            pending_name = None
            continue  # OCR noise rows (logos, QR codes, faint footers)
        if (
            _has_any(folded, _ITEM_SKIP)
            or classify_summary(text) is not None
            or is_conversion_line(text)
            or _has_any(folded, ("final", "tot"))
        ):
            pending_name = None
            continue
        money = _money_tokens(text, currency_hint)
        # The line amount must look like money ("45.000", "12.50", "$3", ≥ 1000), not a bare
        # small number such as a chapter or table number.
        if not money or not (money[-1].has_decimals or money[-1].symbol or money[-1].value >= 1000):
            letters = sum(ch.isalpha() for ch in text)
            pending_name = text.strip(" -:.,*|_‘’'\"") if letters >= 3 and not find_amounts(text) else None
            continue
        if currency_hint not in (None, "VND") and not money[-1].has_decimals:
            # USD/EUR/CHF prices carry cents; "3818 Grindelwald" is a postcode, not an item.
            continue
        masked = _mask_not_money(text)  # same length, so indices still map to `text`
        all_matches = [m for m in _AMOUNT_RE.finditer(masked) if parse_number(m.group("num"), currency_hint)]
        negatives = [m for m in all_matches if m.group("neg")]
        matches = [m for m in all_matches if not m.group("neg")]
        if not matches:
            continue
        discount: float | int | None = None
        if negatives:
            # "OTOKI Mì Ý 500g  -7,400  36,500": line discount column, not part of the name.
            parsed_discount = parse_number(negatives[-1].group("num"), currency_hint)
            if parsed_discount:
                value, has_decimals = parsed_discount
                discount = float(value) if has_decimals else int(value)
        quantity: float | None = None
        unit_price: float | int | None = None
        name_end = matches[-1].start()
        qty_x = _QTY_X_RE.search(masked)
        if qty_x and qty_x.start() < matches[-1].start():
            # "Sữa tươi 1L 2 x 32.000 64.000"
            quantity = float(qty_x.group(1).replace(",", "."))
            name_end = qty_x.start()
            if len(money) >= 2:
                unit_price = _as_number(money[-2])
        elif len(matches) >= 3:
            # "Panadol Extra 2 25.000 50.000": qty, unit price, amount
            q = parse_number(matches[-3].group("num"))
            if q and not q[1] and 0 < q[0] < 1000:
                quantity = float(q[0])
                name_end = matches[-3].start()
                unit_price = _as_number(money[-2]) if len(money) >= 2 else None
            else:
                name_end = matches[-2].start()
        elif len(matches) == 2 and len(money) == 2:
            name_end = matches[-2].start()
        if negatives:
            name_end = min(name_end, negatives[0].start())
        name = text[:name_end].strip(" -:.,*|ˆ'‘’\"")
        if qty_x and qty_x.start() <= 2 and sum(ch.isalpha() for ch in name) < 2:
            # "2xLatte Macchiato a 4.50 CHF 9.00": quantity first, name between it and the price.
            price_starts = [m.start() for m in matches if m.start() > qty_x.end()]
            if price_starts:
                name = re.sub(r"\s+(?:a|@|à|chf|eur|usd)\s*$", "", text[qty_x.end() : price_starts[0]], flags=re.I)
                name = name.strip(" -:.,*|ˆ'‘’\"")
        if sum(ch.isalpha() for ch in name) < 3 and pending_name:
            name = pending_name  # "Vn Coffee" / "2 x 45,000 = 90,000"
        pending_name = None
        if sum(ch.isalpha() for ch in name) < 2:
            # "2 x 42,000" under "VINAMILK … 84,000": quantity × unit price of the previous item.
            if qty_x and quantity and items and items[-1].quantity is None and items[-1].amount:
                unit = _as_number(money[-1])
                if abs(Decimal(str(quantity)) * Decimal(str(unit)) - Decimal(str(items[-1].amount))) <= Decimal("0.01") * Decimal(str(items[-1].amount)):
                    items[-1].quantity = quantity
                    items[-1].unit_price = unit
            continue
        items.append(
            Item(
                name=name[:120],
                quantity=quantity,
                unit_price=unit_price,
                amount=_as_number(money[-1]),
                confidence=round(line.confidence, 3),
                discount=discount,
            )
        )
    return items[:MAX_ITEMS]


# ── category suggestion ─────────────────────────────────────────────────────────

_CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "transport": (
        "duong sat", "metro", "di tau", "ve tau", "phieu di tau", "hanh khach", "xe buyt", "xe bus",
        "ve luot", "nha ga", "san bay", "vietjet", "vietnam airlines", "bamboo airways",
        "xang", "xang dau", "petrolimex", "ron 95", "ron95", "ron 92", "e5", "diesel", "dau diesel",
        "grab", "gojek", "be group", "taxi", "xanh sm", "vinasun", "mai linh", "gui xe", "ve xe",
        "parking", "vetc", "toll", "fuel", "gas station", "shell", "uber",
    ),
    "health": (
        "nha thuoc", "pharmacy", "thuoc", "benh vien", "phong kham", "clinic", "hospital", "long chau",
        "pharmacity", "an khang", "guardian", "medical", "nha khoa", "dental",
    ),
    "bills": (
        "tien dien", "evn", "dien luc", "tien nuoc", "cap nuoc", "sawaco", "internet", "viettel", "vnpt",
        "fpt telecom", "mobifone", "vinaphone", "cuoc", "electricity", "water bill", "utility",
    ),
    "entertainment": (
        "cgv", "lotte cinema", "galaxy cinema", "bhd", "cinema", "rap phim", "karaoke", "ve xem phim",
        "netflix", "concert", "bowling", "game",
    ),
    "education": ("fahasa", "nha sach", "hoc phi", "tuition", "bookstore", "khoa hoc", "course", "truong"),
    "housing": ("tien nha", "thue nha", "rent", "apartment", "chung cu", "phi quan ly", "noi that"),
    "food": (
        "cafe", "coffee", "ca phe", "tra sua", "milk tea", "nha hang", "restaurant", "quan an", "pho",
        "bun", "com tam", "banh mi", "highlands", "starbucks", "phuc long", "trung nguyen", "kfc",
        "lotteria", "jollibee", "mcdonald", "pizza", "burger", "dining", "bakery", "bistro", "kitchen",
        "grill", "an uong", "lau", "nuong", "tea", "food",
    ),
    "shopping": (
        "sieu thi", "supermarket", "mart", "coopmart", "co.opmart", "co.op", "winmart", "vinmart",
        "bach hoa", "lotte mart", "aeon", "big c", "circle k", "familymart", "family mart", "7-eleven",
        "ministop", "grocery", "shop", "store", "thoi trang", "uniqlo", "mall", "dien may", "the gioi di dong",
    ),
}


def suggest_category(merchant: str | None, lines: list[Line]) -> Field:
    merchant_folded = fold(merchant or "")
    body_folded = fold(" ".join(line.text for line in lines[:12]))
    best: tuple[float, str, str] | None = None
    for category, keywords in _CATEGORY_KEYWORDS.items():
        merchant_hits = [k for k in keywords if _has_any(merchant_folded, (k,))]
        body_hits = [k for k in keywords if _has_any(body_folded, (k,))]
        if not merchant_hits and not body_hits:
            continue
        score = 2 * len(merchant_hits) + len(body_hits)
        if best is None or score > best[0]:
            best = (score, category, (merchant_hits or body_hits)[0])
    if best is None:
        return Field(None, 0.0)
    score, category, keyword = best
    confidence = 0.82 if score >= 3 else 0.7 if score >= 2 else 0.55
    return Field(category, confidence, f"từ khóa: {keyword}")


# ── orchestration ───────────────────────────────────────────────────────────────


def extract_receipt(lines: list[Line], *, today: dt.date | None = None) -> ParsedReceipt:
    """Read every field from one OCR pass. No cross-field validation (see ``finalize``)."""
    cleaned = [Line(repair_numbers(re.sub(r"\s+", " ", line.text).strip()), line.confidence) for line in lines]
    cleaned = [line for line in cleaned if line.text]

    # First pass without a hint to locate the total line, then detect currency from it.
    total, total_line = detect_total(cleaned, None)
    currency = detect_currency(cleaned, total_line)
    total_candidates = detect_total_candidates(cleaned, currency.value)
    if total_candidates:
        total, total_line = total_candidates[0]
    elif currency.value == "VND":
        total, total_line = Field(None, 0.0), None
    alternatives = [candidate for candidate, _line in total_candidates[1:]]

    vn_context = currency.value == "VND" or _vietnamese_evidence(cleaned) >= 1
    date = detect_date(cleaned, prefer_dmy=vn_context or currency.value not in ("USD",), today=today)
    merchant = detect_merchant(cleaned)
    items = detect_items(cleaned, currency.value)
    if merchant.value is not None and len(fold(merchant.value)) >= 4:
        name = re.sub(r"[^a-z0-9]", "", fold(merchant.value))
        if any(
            re.sub(r"[^a-z0-9]", "", fold(item.name)).startswith(name[: max(4, len(name) - 4)])
            for item in items
        ):
            merchant = Field(None, 0.0)  # the "merchant" line is the first item's name
    category = suggest_category(merchant.value, cleaned)
    summary, tax_included = detect_summary(cleaned, currency.value)

    inferred_currency = (currency.source or "").startswith("suy ra")
    if inferred_currency and total.value is None and not items and not summary:
        # No money amount was read at all: a currency would be a guess.
        currency = Field(None, 0.0)
    # VND inferred from Vietnamese wording is reliable when the total is a whole number ≥ 1.000.
    if (
        currency.value == "VND"
        and currency.source == "suy ra từ ngôn ngữ hóa đơn"
        and isinstance(total.value, int)
        and total.value >= 1000
    ):
        currency.confidence = 0.82

    return ParsedReceipt(
        merchant=merchant,
        date=date,
        total=total,
        currency=currency,
        category=category,
        items=items,
        amount_candidates=amount_candidates(cleaned, currency.value),
        summary=summary,
        tax_included=tax_included,
        total_alternatives=alternatives,
    )


def _dec(value: Any) -> Decimal:
    return Decimal(str(value))


def _close(a: Any, b: Any, currency: str | None) -> bool:
    a, b = _dec(a), _dec(b)
    whole = a == a.to_integral_value() and b == b.to_integral_value()
    if currency == "VND" or (currency is None and whole and max(abs(a), abs(b)) >= 1000):
        tolerance = max(Decimal(1), abs(b) * Decimal("0.001"))
    else:
        tolerance = Decimal("0.011")
    return abs(a - b) <= tolerance


def _fmt(value: Any, currency: str | None) -> str:
    number = _dec(value)
    if currency == "VND" or number == number.to_integral_value():
        return f"{int(number):,}".replace(",", ".")
    return f"{number:.2f}"


def _num(value: Decimal) -> float | int:
    return int(value) if value == value.to_integral_value() else float(value)


def finalize(parsed: ParsedReceipt) -> ParsedReceipt:
    """Cross-check extracted values, derive nothing that is not printed, flag inconsistencies."""
    warnings = list(parsed.warnings)
    checks: list[Check] = []
    currency = parsed.currency.value
    summary = parsed.summary
    total = parsed.total

    def get(kind: str) -> Decimal | None:
        f = summary.get(kind)
        return _dec(f.value) if f is not None and f.value is not None else None

    subtotal, discount, tax, service, paid, change = (get(kind) for kind in SUMMARY_KINDS)

    # 1. A missing total may only come from other printed amounts, and is always flagged.
    if total.value is None:
        if paid is not None and change is not None and paid > change:
            total = Field(
                _num(paid - change),
                0.55,
                f"Tính từ tiền khách đưa − tiền thừa ({summary['paid'].source} | {summary['change'].source})",
            )
            warnings.append("Không thấy dòng tổng tiền; số tiền được tính bằng tiền khách đưa trừ tiền thừa. Hãy kiểm tra lại.")
        elif subtotal is not None and discount is None and tax is None and service is None:
            total = Field(summary["subtotal"].value, round(min(0.6, summary["subtotal"].confidence), 3), summary["subtotal"].source)
            warnings.append("Không thấy dòng tổng thanh toán; số tiền được lấy theo dòng tổng tiền hàng. Hãy kiểm tra lại.")

    boost = 0.0
    cap = 1.0
    doubtful: set[str] = set()  # summary amounts that a failed check casts doubt on

    # 1b. When the read total does not add up, prefer another value printed on the receipt
    #     that does (faint digits are often misread: 19.50 → 17.20). Nothing is computed into
    #     the total here: only printed values are considered, and the result stays flagged.
    targets: list[tuple[Decimal, str]] = []
    if paid is not None and change is not None and paid > change:
        targets.append((paid - change, "khớp tiền khách đưa − tiền thừa"))
    if subtotal is not None:
        # Strict: every printed component applies. A discount read from the subtotal row itself
        # ("TỔNG TIỀN HÀNG  -7,400  162,700") means that subtotal is already net.
        net_subtotal = discount is not None and summary["discount"].source == summary["subtotal"].source
        base = subtotal - (discount if discount is not None and not net_subtotal else Decimal(0))
        base += service if service is not None else Decimal(0)
        for value in {base, base + tax} if tax is not None else {base}:  # tax may be included
            targets.append((value, "khớp tạm tính, giảm giá và thuế"))
    item_amounts = [_dec(item.amount) for item in parsed.items if item.amount is not None]
    largest_item = max(item_amounts) if item_amounts else None
    current = _dec(total.value) if total.value is not None else None
    replaced = False
    if current is not None:
        pool = [f for f in parsed.total_alternatives + parsed.amount_candidates if f.value is not None]
        fails_arithmetic = bool(targets) and not any(_close(current, tv, currency) for tv, _ in targets)
        below_item = largest_item is not None and current < largest_item
        replacement: Field | None = None
        reason = ""
        # Order of evidence: printed subtotal/payment arithmetic, then the sum of 3+ items, then
        # (only for a total below an item price) another value read next to the total label.
        if fails_arithmetic or below_item:
            for target, label in targets:
                matches = [f for f in pool if _close(f.value, target, currency)]
                if matches:
                    replacement, reason = max(matches, key=lambda f: f.confidence), label
                    break
        items_sum = sum(item_amounts, Decimal(0)) if item_amounts else None
        if replacement is None and not targets and len(item_amounts) >= 3 and not _close(current, items_sum, currency):
            # No subtotal/payment lines to check against: a printed value equal to the sum of
            # three or more items is the better total (e.g. "54.50" read as "84.50").
            matches = [f for f in pool if _close(f.value, items_sum, currency)]
            if matches:
                replacement, reason = max(matches, key=lambda f: f.confidence), "khớp tổng các món"
        if replacement is None and below_item:
            bigger = [f for f in parsed.total_alternatives if f.value is not None and _dec(f.value) >= largest_item]
            if bigger:
                replacement, reason = max(bigger, key=lambda f: f.confidence), "nằm cạnh dòng tổng tiền"
        if replacement is not None and not _close(replacement.value, current, currency):
            warnings.append(
                f"Tổng tiền đọc được ({_fmt(current, currency)}) không hợp lý; đã chọn "
                f"{_fmt(replacement.value, currency)} vì {reason}. Hãy kiểm tra lại."
            )
            total = Field(replacement.value, round(min(0.75, max(0.5, replacement.confidence)), 3), replacement.source)
            replaced = True

    t = _dec(total.value) if total.value is not None else None

    # 2. Subtotal − discount + tax + service charge = total (tax may already be included).
    if t is not None and subtotal is not None:
        options = {subtotal}
        for d in ([discount] if discount is not None else []) + [Decimal(0)]:
            for x in ([tax] if tax is not None else []) + [Decimal(0)]:
                for s in ([service] if service is not None else []) + [Decimal(0)]:
                    options.add(subtotal - d + x + s)
        if any(_close(option, t, currency) for option in options):
            checks.append(Check("summary", "ok", "Tổng tiền khớp với tạm tính, giảm giá, thuế và phí."))
            boost += 0.04
        else:
            message = (
                f"Tổng tiền {_fmt(t, currency)} không khớp với tạm tính {_fmt(subtotal, currency)}"
                + (f", giảm giá {_fmt(discount, currency)}" if discount is not None else "")
                + (f", thuế {_fmt(tax, currency)}" if tax is not None else "")
                + " – có thể OCR đọc sai một số."
            )
            checks.append(Check("summary", "mismatch", message))
            warnings.append(message)
            cap = min(cap, 0.7)
            doubtful.update({"subtotal", "discount", "tax", "service"})

    # 3. Amount paid − change = total (the cash given is never the amount spent).
    if t is not None and paid is not None:
        if change is not None:
            if _close(paid - change, t, currency):
                checks.append(Check("payment", "ok", "Tiền khách đưa − tiền thừa = tổng tiền."))
                boost += 0.04
            else:
                message = (
                    f"Tiền khách đưa {_fmt(paid, currency)} − tiền thừa {_fmt(change, currency)} "
                    f"≠ tổng tiền {_fmt(t, currency)} – hãy kiểm tra lại số tiền."
                )
                checks.append(Check("payment", "mismatch", message))
                warnings.append(message)
                cap = min(cap, 0.7)
                doubtful.update({"paid", "change"})
        elif _close(paid, t, currency):
            checks.append(Check("payment", "ok", "Số tiền thanh toán bằng tổng tiền."))
            boost += 0.02
        elif paid < t:
            message = f"Số tiền thanh toán {_fmt(paid, currency)} nhỏ hơn tổng tiền {_fmt(t, currency)} – hãy kiểm tra."
            checks.append(Check("payment", "mismatch", message))
            warnings.append(message)
            cap = min(cap, 0.7)
        else:
            checks.append(Check("payment", "info", f"Khách đưa {_fmt(paid, currency)}; không đọc được tiền thừa."))

    # 4. Items: their sum should match the total or the subtotal.
    amounts = [_dec(item.amount) for item in parsed.items if item.amount is not None]
    if t is not None and amounts:
        item_sum = sum(amounts, Decimal(0))
        targets = [t] + [v for v in (subtotal,) if v is not None]
        if discount is not None:
            targets += [t + discount] + ([subtotal - discount] if subtotal is not None else [])
        if any(_close(item_sum, target, currency) for target in targets):
            checks.append(Check("items", "ok", f"Tổng {len(amounts)} món đọc được khớp với hóa đơn."))
            boost += 0.05
        else:
            checks.append(
                Check(
                    "items",
                    "info",
                    f"Tổng các món đọc được ({_fmt(item_sum, currency)}) khác tổng tiền – danh sách món có thể thiếu hoặc đọc sai.",
                )
            )
        if t < max(amounts):
            # A total smaller than one of its own items is an OCR misread.
            cap = min(cap, 0.5)
            warnings.append("Tổng tiền đọc được nhỏ hơn giá một món trên hóa đơn – có thể OCR đọc sai số.")

    if t is not None and currency == "VND" and t != t.to_integral_value():
        cap = min(cap, 0.5)
    if replaced:
        cap = min(cap, 0.75)  # chosen by cross-check, not read directly: always reviewed
        # The amounts it was matched against may be misread the same way ("162" → "182" on
        # both the subtotal and the total), so they need review too.
        doubtful.update(SUMMARY_KINDS)
    for kind in doubtful:
        if kind in summary:
            f = summary[kind]
            summary[kind] = Field(f.value, round(min(f.confidence, 0.7), 3), f.source)

    if total.value is not None:
        total = Field(total.value, round(min(cap, 0.99, total.confidence + boost), 3), total.source)

    if total.value is None:
        warnings.append(
            "Không tìm thấy dòng tổng tiền. Hãy nhập số tiền"
            + (" hoặc chọn một số tiền đọc được trên hóa đơn." if parsed.amount_candidates else " thủ công.")
        )
    if parsed.date.value is None:
        warnings.append("Không đọc được ngày giao dịch. Vui lòng chọn ngày.")
    if currency is None:
        warnings.append("Không xác định được đơn vị tiền tệ. Vui lòng kiểm tra.")

    parsed.total = total
    parsed.warnings = list(dict.fromkeys(warnings))
    parsed.checks = checks
    return parsed


def parse_receipt(lines: list[Line], *, today: dt.date | None = None) -> ParsedReceipt:
    """Extract and validate one OCR pass."""
    return finalize(extract_receipt(lines, today=today))


# ── comparing OCR passes ────────────────────────────────────────────────────────

_FIELD_LABELS = {
    "merchant": "cửa hàng", "date": "ngày", "total": "tổng tiền", "currency": "đơn vị tiền",
    "category": "danh mục", "subtotal": "tạm tính", "discount": "giảm giá", "tax": "thuế",
    "service": "phí dịch vụ", "paid": "tiền khách đưa", "change": "tiền thừa",
}


def _value_key(name: str, value: Any) -> Any:
    if name == "merchant":
        return re.sub(r"[^a-z0-9]", "", fold(str(value)))
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return _dec(value).normalize()
    return str(value)


def vote_field(name: str, candidates: list[tuple[str, Field]]) -> tuple[Field, list[Any]]:
    """Pick a field value across OCR passes. Agreement raises confidence; a close
    disagreement lowers it (→ user review) and returns the rival values."""
    import difflib

    groups: dict[Any, list[tuple[str, Field]]] = {}
    for variant, f in candidates:
        if f.value is None:
            continue
        key = _value_key(name, f.value)
        if name == "merchant" and key not in groups:
            # The same name read with OCR typos ("CTY INHH MIV" / "CTY TNHH MTV") is agreement.
            similar = next(
                (k for k in groups if difflib.SequenceMatcher(None, k, key).ratio() >= 0.8), None
            )
            if similar is not None:
                key = similar
        groups.setdefault(key, []).append((variant, f))
    if not groups:
        return Field(None, 0.0), []
    scored = []
    for key, members in groups.items():
        best = max(members, key=lambda m: m[1].confidence)[1]
        best_key = _value_key(name, best.value)
        # Only identical reads count as confirmation; similar spellings do not.
        agreeing = len({variant for variant, f in members if _value_key(name, f.value) == best_key})
        spellings = {_value_key(name, f.value) for _, f in members}
        scored.append((best.confidence + 0.06 * (agreeing - 1), agreeing, key, best, len(spellings)))
    scored.sort(key=lambda s: (s[0], s[1]), reverse=True)
    score, _agreeing, _key, best, spellings = scored[0]
    # Agreement between passes cannot turn a weak read into a confident one.
    ceiling = 0.97 if best.confidence >= 0.6 else 0.79
    if spellings > 1:
        ceiling = min(ceiling, 0.75)  # passes read the name with different letters → user checks it
    field_out = Field(best.value, round(min(ceiling, score), 3), best.source)
    rivals = [s[3].value for s in scored[1:] if s[0] >= score - 0.1]
    if rivals:
        field_out.confidence = min(field_out.confidence, 0.6)
    return field_out, rivals


def merge_parses(named: list[tuple[str, ParsedReceipt]]) -> ParsedReceipt:
    """Combine several OCR passes of the same receipt field by field."""
    if len(named) == 1:
        return named[0][1]
    warnings: list[str] = []
    fields: dict[str, Field] = {}
    for name in ("merchant", "date", "total", "currency", "category"):
        field_out, rivals = vote_field(name, [(variant, getattr(parsed, name)) for variant, parsed in named])
        fields[name] = field_out
        if rivals and name in ("merchant", "date", "total"):
            currency = fields.get("currency", Field()).value

            def show(value: Any) -> str:
                return _fmt(value, currency) if isinstance(value, (int, float)) else str(value)

            warnings.append(
                f"Các lần đọc OCR cho {_FIELD_LABELS[name]} khác nhau "
                f"({show(field_out.value)} / {', '.join(show(r) for r in rivals[:2])}) – hãy kiểm tra."
            )
    summary: dict[str, Field] = {}
    for kind in SUMMARY_KINDS:
        field_out, _rivals = vote_field(kind, [(variant, parsed.summary.get(kind, Field())) for variant, parsed in named])
        if field_out.value is not None:
            summary[kind] = field_out
    total_value = fields["total"].value
    currency = fields["currency"].value

    printed_totals = [
        f.value
        for _, parsed in named
        for f in [parsed.total, *parsed.total_alternatives, *parsed.amount_candidates]
        if f.value is not None
    ]

    def item_score(parsed: ParsedReceipt) -> float:
        amounts = [item.amount for item in parsed.items if item.amount is not None]
        score = len(amounts) + sum(item.confidence for item in parsed.items)
        if amounts:
            item_sum = sum(_dec(a) for a in amounts)
            if total_value is not None and _close(item_sum, total_value, currency):
                score += 10  # the pass whose items add up to the total
            elif len(amounts) >= 3 and any(_close(item_sum, value, currency) for value in printed_totals):
                score += 5  # items add up to some printed amount (the total may be misread)
        return score

    primary = max((parsed for _, parsed in named), key=item_score)
    # Every other total value seen by any pass stays available to validation.
    alternatives: dict[Any, Field] = {}
    chosen_key = _value_key("total", total_value) if total_value is not None else None
    for _variant, parsed in named:
        for alt in [parsed.total, *parsed.total_alternatives]:
            if alt.value is None:
                continue
            key = _value_key("total", alt.value)
            if key != chosen_key and (key not in alternatives or alternatives[key].confidence < alt.confidence):
                alternatives[key] = alt
    candidates: dict[Any, Field] = {}
    for _variant, parsed in named:
        for candidate in parsed.amount_candidates:
            key = _value_key("amount", candidate.value)
            if key not in candidates or candidates[key].confidence < candidate.confidence:
                candidates[key] = candidate
    return ParsedReceipt(
        merchant=fields["merchant"],
        date=fields["date"],
        total=fields["total"],
        currency=fields["currency"],
        category=fields["category"],
        items=primary.items,
        warnings=warnings,
        amount_candidates=sorted(candidates.values(), key=lambda f: f.value, reverse=True)[:6],
        summary=summary,
        tax_included=any(parsed.tax_included for _, parsed in named),
        total_alternatives=sorted(alternatives.values(), key=lambda f: f.confidence, reverse=True),
    )


def parse_variants(variants: list[tuple[str, list[Line]]], *, today: dt.date | None = None) -> ParsedReceipt:
    """Extract every OCR pass, compare them field by field, then validate."""
    named = [(name, extract_receipt(lines, today=today)) for name, lines in variants if lines]
    if not named:
        return parse_receipt([], today=today)
    return finalize(merge_parses(named))


_PAYMENT_NOT_TOTAL = (
    "tien khach dua", "khach dua", "cash", "tien mat", "tien thua", "tien thoi", "tra lai", "change",
    "visa", "master", "card", "the tin dung", "quet the", "thanh toan the",
)


def amount_candidates(lines: list[Line], currency_hint: str | None, limit: int = 6) -> list[Field]:
    """Money values actually printed on the receipt, largest first, for the user to pick from
    when the total line was not found. These are suggestions, never auto-selected."""
    seen: dict[Decimal, Field] = {}
    for line in lines:
        folded = fold(line.text)
        if is_conversion_line(line.text) or _has_any(folded, ("tel", "fax", "hotline", "mst", "phone", "sdt")):
            continue
        kind = classify_summary(line.text)
        if _has_any(folded, _PAYMENT_NOT_TOTAL) or (kind and kind[0] in ("paid", "change")):
            continue  # cash given / change / card lines are never the amount spent
        text = repair_summary_numbers(line.text) if kind else line.text
        for token in _money_tokens(text, currency_hint):
            money_like = token.has_decimals or token.symbol or re.search(r"\d[.,]\d{3}\b", token.raw)
            if not money_like or token.malformed:
                continue
            value: float | int = float(token.value) if token.has_decimals else int(token.value)
            if token.value not in seen or seen[token.value].confidence < line.confidence:
                seen[token.value] = Field(value, round(line.confidence, 3), line.text)
    return sorted(seen.values(), key=lambda f: f.value, reverse=True)[:limit]
