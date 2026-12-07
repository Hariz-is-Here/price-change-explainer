"""Things every reader needs: Source, Issue and the value parsers.

All money and quantities become Decimal, never float, so sums come out exact.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from openpyxl.utils.datetime import from_excel


@dataclass(frozen=True)
class Source:
    """Where a value came from, so every number and remark can be traced back."""

    file: str
    sheet: str  # empty for text files
    row: int  # line number in a text file, row number in a spreadsheet

    def __str__(self) -> str:
        if self.sheet:
            return f"{self.file}, sheet '{self.sheet}', row {self.row}"
        return f"{self.file}, line {self.row}"


@dataclass(frozen=True)
class Issue:
    """Something odd in the data. It is reported, never quietly fixed or dropped."""

    severity: str  # "error", "warning" or "info"
    check: str  # short name of the check, for example "unmatched_supplier"
    message: str
    source: Source | None = None


def read_text(path: Path) -> str:
    """Read a text export. SAP downloads are plain ASCII, but accept UTF-8 and Windows-1252 too."""
    raw = path.read_bytes()
    if b"\x00" in raw:
        raise ValueError("contains NUL bytes, so it is not a text file")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252")


def strip_zeros(code: object) -> str:
    """SAP pads material and vendor numbers with zeros: 000000000000100005 becomes 100005."""
    if isinstance(code, float) and code.is_integer():
        code = int(code)
    text = str(code).strip()
    return text.lstrip("0") or "0"


# ---------- SAP list output ----------


def parse_sap_number(text: str) -> Decimal | None:
    """SAP list number: comma decimals, dots for thousands, minus at the end ('3,45-')."""
    s = text.strip()
    if not s:
        return None
    negative = s.endswith("-") or s.startswith("-")
    s = s.strip("-").replace(".", "").replace(",", ".")
    try:
        value = Decimal(s)
    except InvalidOperation:
        raise ValueError(f"not a SAP number: {text!r}") from None
    return -value if negative else value


def parse_sap_date(text: str) -> date | None:
    """SAP date dd.mm.yyyy. 31.12.9999 means 'no end date' and is kept as it is."""
    s = text.strip()
    if not s:
        return None
    return datetime.strptime(s, "%d.%m.%Y").date()


# ---------- Spreadsheet cells ----------

# Dates in the company files come in several forms. Day comes first, as in Malaysia.
_DATE_FORMATS = ("%d-%b-%y", "%d-%b-%Y", "%d/%m/%Y", "%d/%m/%y", "%d.%m.%Y", "%Y-%m-%d")


def parse_excel_date(value: object) -> date | None:
    """A date cell: a real Excel date, text like '01-Oct-25' or '01/01/2024', or an Excel day number."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, (int, float)) and not isinstance(value, bool) and 20000 < value < 80000:
        return from_excel(value).date()  # a date cell that lost its date format
    if isinstance(value, str):
        s = value.strip()
        if not s:
            return None
        for fmt in _DATE_FORMATS:
            try:
                return datetime.strptime(s, fmt).date()
            except ValueError:
                continue
    raise ValueError(f"not a date: {value!r}")


def to_decimal(value: object) -> Decimal | None:
    """A number from a cell. A float goes through str() so 0.1117 stays exactly 0.1117."""
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError(f"not a number: {value!r}")
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, str):
        s = value.strip().replace(",", "")
        if not s:
            return None
        try:
            return Decimal(s)
        except InvalidOperation:
            raise ValueError(f"not a number: {value!r}") from None
    raise ValueError(f"not a number: {value!r}")


_PRICE_WITH_CURRENCY = re.compile(r"^([A-Z]{3})\s*([\d.,]+)$")
_NO_PRICE_WORDS = {"-", "TBC", "N/A", "NA", "NIL"}


def parse_price(value: object) -> tuple[Decimal | None, str | None]:
    """A price cell. Usually a number, sometimes text like 'EUR 1.82'.

    Returns (price, currency written inside the cell or None).
    """
    if isinstance(value, str):
        s = value.strip().upper()
        if not s or s in _NO_PRICE_WORDS:
            return None, None
        match = _PRICE_WITH_CURRENCY.match(s)
        if match:
            return Decimal(match.group(2).replace(",", "")), match.group(1)
    return to_decimal(value), None


def parse_per(value: object) -> Decimal | None:
    """Price unit: the price is for 1, 100 or 1000 pieces. 'pc', 'EA' and similar mean 1."""
    if value is None:
        return None
    if isinstance(value, str):
        s = value.strip().lower()
        if s in {"pc", "pcs", "ea", "each", "unit"}:
            return Decimal(1)
        match = re.fullmatch(r"(\d+)\s*(pc|pcs|ea)?", s)
        if match:
            return Decimal(match.group(1))
        raise ValueError(f"not a price unit: {value!r}")
    return to_decimal(value)


def cell_text(value: object) -> str | None:
    """Text of a cell with spaces trimmed at both ends. Blank becomes None."""
    if value is None:
        return None
    text = str(value).strip()
    return text or None
