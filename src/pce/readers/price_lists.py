"""Reader for the item manager's price lists: price_lists/PriceList_<item>_<name>.xlsx.

There are four layouts and the sheet name says nothing about which one a file uses:
- simple history:  Date | Supplier | Cur | Price | Why
- master list:     Supplier | Local/OS | Effective | Cur | Per | Old Price | New Price | % | Reason (supplier) | Date rec'd
                   (the supplier cell is merged down over all its rows)
- numbered log:    No. | Date | Vendor | Curr | Before | After | Chg | Remarks
- year blocks:     Eff. Date | Supplier Name | Origin | CCY | UOM Qty | Unit Price | chg % | Supplier remarks | Recv
                   (with '--- 2026 ---' rows between the years)

So the reader finds the header row and maps columns by their names. On top of that:
dates come as real dates or as text in several forms, a price can be text like 'EUR 1.82',
the price unit can be 'pc', and a yellow row means the supplier has not replied yet.

The remark is kept exactly as written (only trimmed). It is supplier text: untrusted data.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path

import openpyxl

from pce.readers.common import (
    Issue,
    Source,
    cell_text,
    parse_excel_date,
    parse_per,
    parse_price,
    to_decimal,
)
from pce.readers.excel import SheetReader

_COLUMNS = {
    "date": "date", "effective": "date", "effdate": "date",
    "supplier": "supplier", "vendor": "supplier", "suppliername": "supplier",
    "localos": "origin", "origin": "origin",
    "cur": "currency", "curr": "currency", "ccy": "currency",
    "per": "per", "uomqty": "per",
    "oldprice": "old_price", "before": "old_price",
    "price": "price", "newprice": "price", "after": "price", "unitprice": "price",
    "%": "change", "chg": "change", "chg%": "change",
    "why": "remark", "reasonsupplier": "remark", "remarks": "remark", "supplierremarks": "remark",
    "daterecd": "received", "recv": "received",
    "no": "number",
}
_NEEDED = ["date", "supplier", "currency", "price", "remark"]
_YEAR_HEADING = re.compile(r"^-*\s*\d{4}\s*-*$")


@dataclass(frozen=True)
class PriceEntry:
    """One price from a supplier for one item, from one row of a price list."""

    material: str
    supplier_raw: str  # as written; matched to an SAP vendor later
    origin: str | None
    effective: date
    currency: str | None
    per: Decimal | None  # None when the layout has no price unit column
    old_price: Decimal | None
    price: Decimal | None  # None when the supplier has not given a price yet
    change: Decimal | None  # change written in the sheet, as a fraction (0.05 = 5%)
    remark: str | None  # exactly as written, trimmed; None when blank
    received: date | None
    yellow: bool  # yellow row = no reply yet from the supplier
    layout: str
    source: Source

    @property
    def pending(self) -> bool:
        """Not a confirmed price: no reply yet, or no price written."""
        return self.yellow or self.price is None


@dataclass
class PriceListFile:
    file: str
    material: str
    layout: str = ""
    entries: list[PriceEntry] = field(default_factory=list)
    line_counts: Counter = field(default_factory=Counter)
    issues: list[Issue] = field(default_factory=list)


def _layout_name(columns: dict[str, int]) -> str:
    if "number" in columns:
        return "numbered log"
    if "old_price" in columns:
        return "master list"
    if "per" in columns:
        return "year blocks"
    return "simple history"


def _parse_change(value: object) -> Decimal | None:
    """Change column: a fraction (0.0565) or text like '+4.5%'."""
    if isinstance(value, str):
        s = value.strip().replace("%", "")
        if not s:
            return None
        return to_decimal(s) / 100
    return to_decimal(value)


def read_price_list(path: Path) -> PriceListFile:
    match = re.search(r"PriceList_(\d+)", path.name)
    result = PriceListFile(file=path.name, material=match.group(1) if match else "")
    if not match:
        result.issues.append(Issue("warning", "file_name", f"{path.name}: no item number in the file name"))

    workbook = openpyxl.load_workbook(path)
    found = None
    for ws in workbook.worksheets:
        # Merged cells matter here: the master list merges the supplier name down its rows.
        reader = SheetReader(ws, path.name, use_merged=True)
        if header := reader.find_header(_COLUMNS, minimum=len(_NEEDED)):
            found = (reader, *header)
            break
    if found is None:
        result.issues.append(Issue("error", "no_header", f"{path.name}: no sheet with price list columns"))
        return result

    reader, header_row, columns = found
    result.layout = _layout_name(columns)
    _check_item_number(result, reader, header_row)

    def get(row: int, name: str) -> object:
        return reader.value(row, columns[name]) if name in columns else None

    for row in range(header_row + 1, reader.ws.max_row + 1):
        source = reader.source(row)
        if reader.row_is_empty(row):
            result.line_counts["blank"] += 1
            continue
        supplier = cell_text(get(row, "supplier"))
        date_value = get(row, "date")
        first = cell_text(reader.value(row, 1)) or ""
        if _YEAR_HEADING.match(first) and supplier is None:
            result.line_counts["year heading"] += 1  # '--- 2026 ---'
            continue
        if supplier is None and date_value is None:
            result.line_counts["note"] += 1
            continue
        if supplier is None:
            result.issues.append(Issue("warning", "no_supplier", "price row without a supplier; left out", source))
            result.line_counts["unused"] += 1
            continue
        if reader.row_is_hidden(row):
            result.issues.append(Issue("info", "hidden_row", "this row is hidden in Excel; it is still read", source))

        try:
            effective = parse_excel_date(date_value)
            if effective is None:
                raise ValueError("no effective date")
            price, currency_in_cell = parse_price(get(row, "price"))
            currency = (cell_text(get(row, "currency")) or "").upper() or currency_in_cell
            if currency_in_cell and currency_in_cell != currency:
                result.issues.append(Issue(
                    "warning", "currency_conflict",
                    f"price cell says {currency_in_cell} but the currency column says {currency}", source))
            entry = PriceEntry(
                material=result.material,
                supplier_raw=supplier,
                origin=cell_text(get(row, "origin")),
                effective=effective,
                currency=currency,
                per=parse_per(get(row, "per")),
                old_price=parse_price(get(row, "old_price"))[0],
                price=price,
                change=_parse_change(get(row, "change")),
                remark=cell_text(get(row, "remark")),
                received=_safe_date(result, get(row, "received"), source),
                yellow=reader.row_is_yellow(row),
                layout=result.layout,
                source=source,
            )
        except ValueError as error:
            result.issues.append(Issue("warning", "bad_value", f"{error}; row left out", source))
            result.line_counts["unused"] += 1
            continue
        result.entries.append(entry)
        result.line_counts["price"] += 1
        if entry.price is None and not entry.yellow:
            result.issues.append(Issue("info", "no_price", "no price written in this row", source))

    _check_entries(result)
    result.issues.extend(reader.issues)
    return result


def _safe_date(result: PriceListFile, value: object, source: Source) -> date | None:
    try:
        return parse_excel_date(value)
    except ValueError as error:
        result.issues.append(Issue("info", "bad_value", f"received date: {error}", source))
        return None


def _check_item_number(result: PriceListFile, reader: SheetReader, header_row: int) -> None:
    """The item number in the sheet heading should match the one in the file name."""
    for row in range(1, header_row):
        for col in range(1, reader.ws.max_column + 1):
            value = reader.value(row, col)
            if isinstance(value, (int, str)) and (match := re.search(r"\b(\d{6})\b", str(value))):
                if result.material and match.group(1) != result.material:
                    result.issues.append(Issue(
                        "warning", "item_mismatch",
                        f"file name says item {result.material}, the sheet says {match.group(1)}",
                        reader.source(row)))
                return


def _check_entries(result: PriceListFile) -> None:
    """Checks inside one price list: duplicates and the written change.

    The 'old price = previous price' check needs matched supplier names, so it runs in clean.py.
    """
    seen: dict[tuple[str, date], PriceEntry] = {}
    for entry in result.entries:
        key = (entry.supplier_raw.upper(), entry.effective)
        if key in seen and seen[key].price != entry.price:
            result.issues.append(Issue(
                "warning", "conflicting_entries",
                f"{entry.supplier_raw}: two different prices for {entry.effective} "
                f"(also at row {seen[key].source.row})", entry.source))
        seen.setdefault(key, entry)

        if entry.old_price and entry.price is not None and entry.change is not None:
            actual = (entry.price - entry.old_price) / entry.old_price
            if abs(actual - entry.change) > Decimal("0.005"):
                result.issues.append(Issue(
                    "info", "change_mismatch",
                    f"written change {entry.change:.1%} but the prices give {actual:.1%}", entry.source))
