"""Reader for last year's product costing sheets: Old Product Bom/OldBOM_FY2025_<product>.xlsx.

Layout of the costing sheet (found by its column header, not by sheet name):
- a few heading rows with the product number, name and costing date
- a column header (Item, Part No, ..., Supplier, Cur, Price, Per, MYR / unit, Unit Cost (avg), Ext. Cost)
- category rows ('PLASTIC PARTS'), then one row per item, followed by one row for each
  extra supplier of that item (supplier columns filled, item columns empty)
- 'Sub-total ...' rows, then TOTAL MATERIAL COST, labour, overhead and TOTAL PRODUCT COST

A second sheet holds the exchange rates used for the costing.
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
    strip_zeros,
    to_decimal,
)
from pce.readers.excel import SheetReader, norm

_COLUMNS = {
    "item": "item", "partno": "part_no", "partdescription": "description", "qty": "qty", "uom": "uom",
    "supplier": "supplier", "origin": "origin", "cur": "currency", "price": "price", "per": "per",
    "myrunit": "myr_per_unit", "unitcostavg": "unit_cost", "extcost": "ext_cost",
}
_NEEDED = ["part_no", "qty", "supplier", "currency", "price", "per", "myr_per_unit", "unit_cost", "ext_cost"]
_FX_COLUMNS = {"currency": "currency", "myrper1unit": "rate", "validfrom": "valid_from"}

# Rounding used in the sheets: MYR / unit and unit cost to 5 decimals, extended cost to 4.
_TOL_UNIT = Decimal("0.00001")
_TOL_EXT = Decimal("0.0001")


@dataclass(frozen=True)
class OldSupplierPrice:
    supplier_raw: str
    origin: str | None
    currency: str
    price: Decimal
    per: Decimal
    myr_per_unit: Decimal
    source: Source


@dataclass
class OldBomItem:
    product: str
    item_no: str
    material: str
    description: str
    category: str
    qty: Decimal
    uom: str
    unit_cost: Decimal
    ext_cost: Decimal
    source: Source
    suppliers: list[OldSupplierPrice] = field(default_factory=list)


@dataclass
class OldBom:
    product: str
    description: str
    file: str
    costing_date: date | None = None
    items: list[OldBomItem] = field(default_factory=list)
    fx: dict[str, tuple[Decimal, date | None, Source]] = field(default_factory=dict)
    total_material: Decimal | None = None
    labour: Decimal | None = None
    overhead: Decimal | None = None
    total_product: Decimal | None = None
    total_source: Source | None = None
    line_counts: Counter = field(default_factory=Counter)
    issues: list[Issue] = field(default_factory=list)


def read_old_bom(path: Path) -> OldBom:
    match = re.search(r"OldBOM_[A-Za-z]*\d*_(\d+)", path.name)
    bom = OldBom(product=match.group(1) if match else "", description="", file=path.name)
    if not match:
        bom.issues.append(Issue("warning", "file_name", f"{path.name}: no product number in the file name"))

    workbook = openpyxl.load_workbook(path)
    costing = fx_sheet = None
    for ws in workbook.worksheets:
        # Merged cells are only for looks here, so they are read as they are (use_merged=False).
        reader = SheetReader(ws, path.name, use_merged=False)
        if costing is None and (found := reader.find_header(_COLUMNS, minimum=len(_NEEDED))):
            costing = (reader, *found)
        elif fx_sheet is None and (found := reader.find_header(_FX_COLUMNS, minimum=2)):
            fx_sheet = (reader, *found)

    if costing is None:
        bom.issues.append(Issue("error", "no_costing_sheet", f"{path.name}: no sheet with the costing columns"))
        return bom
    if fx_sheet is not None:
        _read_fx(bom, *fx_sheet)
    else:
        bom.issues.append(Issue("warning", "no_fx_sheet", f"{path.name}: no exchange rate sheet found"))

    reader, header_row, columns = costing
    _read_heading(bom, reader, header_row)
    _read_items(bom, reader, header_row, columns)
    _check(bom)
    bom.issues.extend(reader.issues)
    if fx_sheet is not None:
        bom.issues.extend(fx_sheet[0].issues)
    return bom


def _read_heading(bom: OldBom, reader: SheetReader, header_row: int) -> None:
    """Product number, name and costing date from the rows above the column header."""
    for row in range(1, header_row):
        values = [reader.value(row, col) for col in range(1, reader.ws.max_column + 1)]
        for i, value in enumerate(values):
            after = [v for v in values[i + 1:] if v is not None]
            if norm(value) == "product" and after:
                product = strip_zeros(after[0])
                if bom.product and product != bom.product:
                    bom.issues.append(Issue(
                        "warning", "product_mismatch",
                        f"file name says product {bom.product}, the sheet says {product}", reader.source(row)))
                bom.product = bom.product or product
                if len(after) > 1:
                    bom.description = str(after[1]).strip()
            elif norm(value) == "costingdate" and after:
                try:
                    bom.costing_date = parse_excel_date(after[0])
                except ValueError as error:
                    bom.issues.append(Issue("warning", "bad_value", str(error), reader.source(row)))


def _read_items(bom: OldBom, reader: SheetReader, header_row: int, columns: dict[str, int]) -> None:
    category = ""
    current: OldBomItem | None = None

    def get(row: int, name: str) -> object:
        return reader.value(row, columns[name]) if name in columns else None

    for row in range(header_row + 1, reader.ws.max_row + 1):
        if reader.row_is_empty(row):
            bom.line_counts["blank"] += 1
            continue
        first = cell_text(reader.value(row, 1))
        part_no = get(row, "part_no")
        supplier = cell_text(get(row, "supplier"))
        try:
            if part_no is not None:
                current = OldBomItem(
                    product=bom.product,
                    item_no=first or "",
                    material=strip_zeros(part_no),
                    description=cell_text(get(row, "description")) or "",
                    category=category,
                    qty=to_decimal(get(row, "qty")),
                    uom=cell_text(get(row, "uom")) or "",
                    unit_cost=to_decimal(get(row, "unit_cost")),
                    ext_cost=to_decimal(get(row, "ext_cost")),
                    source=reader.source(row),
                )
                bom.items.append(current)
                bom.line_counts["item"] += 1
            elif supplier and current is not None:
                bom.line_counts["extra supplier"] += 1
            elif first:
                category = _read_label_row(bom, reader, row, first, get(row, "ext_cost")) or category
                continue
            else:
                bom.issues.append(Issue("warning", "unrecognised_row", "row not understood; left out", reader.source(row)))
                bom.line_counts["unused"] += 1
                continue

            if supplier:
                current.suppliers.append(OldSupplierPrice(
                    supplier_raw=supplier,
                    origin=cell_text(get(row, "origin")),
                    currency=(cell_text(get(row, "currency")) or "").upper(),
                    price=to_decimal(get(row, "price")),
                    per=parse_per(get(row, "per")),
                    myr_per_unit=to_decimal(get(row, "myr_per_unit")),
                    source=reader.source(row),
                ))
        except (ValueError, TypeError) as error:
            bom.issues.append(Issue("warning", "bad_value", f"{error}; row left out", reader.source(row)))
            bom.line_counts["unused"] += 1
            if part_no is not None:
                current = None  # so the next supplier rows are not added to the wrong item


def _read_label_row(bom: OldBom, reader: SheetReader, row: int, label: str, value: object) -> str | None:
    """Rows with text in the first column only: categories, subtotals, totals and notes.

    Returns the category name when the row starts a new category.
    """
    low = label.lower()
    amount = to_decimal(value) if value is not None else None
    if low.startswith(("sub-total", "subtotal")):
        bom.line_counts["subtotal"] += 1
    elif low.startswith("total material"):
        bom.total_material, bom.total_source = amount, reader.source(row)
        bom.line_counts["total"] += 1
    elif "labour" in low:
        bom.labour = amount
        bom.line_counts["total"] += 1
    elif "overhead" in low:
        bom.overhead = amount
        bom.line_counts["total"] += 1
    elif low.startswith("total product"):
        bom.total_product = amount
        bom.line_counts["total"] += 1
    elif label.isupper():
        bom.line_counts["category"] += 1
        return label.title()
    else:
        bom.line_counts["note"] += 1
    return None


def _read_fx(bom: OldBom, reader: SheetReader, header_row: int, columns: dict[str, int]) -> None:
    for row in range(header_row + 1, reader.ws.max_row + 1):
        currency = cell_text(reader.value(row, columns["currency"]))
        if not currency:
            continue
        try:
            rate = to_decimal(reader.value(row, columns["rate"]))
            valid_from = parse_excel_date(reader.value(row, columns["valid_from"])) if "valid_from" in columns else None
            bom.fx[currency.upper()] = (rate, valid_from, reader.source(row))
        except ValueError as error:
            bom.issues.append(Issue("warning", "bad_value", f"{error}; rate left out", reader.source(row)))


def _check(bom: OldBom) -> None:
    """The sheet's own numbers must agree with each other. Differences are reported, not fixed."""
    for item in bom.items:
        if not item.suppliers:
            bom.issues.append(Issue("warning", "no_supplier", f"item {item.material} has no supplier price", item.source))
            continue
        # Unit cost = simple average of the suppliers' MYR prices (the note in the sheet says so).
        average = sum((s.myr_per_unit for s in item.suppliers), Decimal(0)) / len(item.suppliers)
        if abs(average - item.unit_cost) > _TOL_UNIT:
            bom.issues.append(Issue(
                "warning", "average_mismatch",
                f"item {item.material}: unit cost {item.unit_cost} but suppliers average {average:.5f}", item.source))
        for s in item.suppliers:
            rate = Decimal(1) if s.currency == "MYR" else bom.fx.get(s.currency, (None,))[0]
            if rate is None:
                bom.issues.append(Issue("warning", "no_fx_rate", f"no exchange rate for {s.currency}", s.source))
            elif abs(s.price / s.per * rate - s.myr_per_unit) > _TOL_UNIT:
                bom.issues.append(Issue(
                    "warning", "conversion_mismatch",
                    f"item {item.material}: {s.price} {s.currency} per {s.per} does not give {s.myr_per_unit} MYR",
                    s.source))
        if abs(item.qty * item.unit_cost - item.ext_cost) > _TOL_EXT:
            bom.issues.append(Issue(
                "warning", "ext_cost_mismatch", f"item {item.material}: qty x unit cost is not the extended cost",
                item.source))
    if bom.total_material is None:
        bom.issues.append(Issue("error", "no_total", f"{bom.file}: no TOTAL MATERIAL COST row"))
    else:
        added = sum((item.ext_cost for item in bom.items), Decimal(0))
        if abs(added - bom.total_material) > Decimal("0.001"):
            bom.issues.append(Issue(
                "error", "total_mismatch",
                f"{bom.file}: items add up to {added}, the sheet total is {bom.total_material}", bom.total_source))
