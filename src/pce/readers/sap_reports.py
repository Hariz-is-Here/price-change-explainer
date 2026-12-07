"""Readers for the three SAP list downloads (semicolon files):
SAP_EXPORT_BOM.csv, SAP_EXPORT_COSTED_BOM.csv and SAP_EXPORT_PRICE_CONDITIONS.csv.

They are printed reports, not clean tables: a page heading and the column header
repeat on every page, an underline of dashes follows the header, subtotal lines
start with '*', numbers use comma decimals with the minus at the end, and codes
are padded with zeros. Every line is sorted into one of those kinds and counted,
so nothing is skipped without a trace.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path

from pce.readers.common import (
    Issue,
    Source,
    parse_sap_date,
    parse_sap_number,
    read_text,
    strip_zeros,
)


@dataclass
class SapReport:
    """One SAP list download, split into its kinds of lines."""

    file: str
    title: str = ""
    header: list[str] = field(default_factory=list)
    rows: list[tuple[dict[str, str], Source]] = field(default_factory=list)
    subtotals: list[tuple[list[str], Source]] = field(default_factory=list)
    meta: dict[str, str] = field(default_factory=dict)  # for example {"Costing date": "01.12.2026"}
    line_counts: Counter = field(default_factory=Counter)
    issues: list[Issue] = field(default_factory=list)


def _is_underline(parts: list[str]) -> bool:
    return any(parts) and all(set(p) <= {"-"} for p in parts)


def _check_grand_total(report: SapReport, parts: list[str], source: Source) -> None:
    """The last line states how many data rows the report has. Compare with what was read so far."""
    numbers = [p for p in parts[1:] if p.isdigit()]
    if numbers and int(numbers[0]) != len(report.rows):
        report.issues.append(Issue(
            "error", "grand_total_mismatch",
            f"{report.file}: report says {numbers[0]} rows, {len(report.rows)} read", source))


_META = re.compile(r"([A-Za-z][A-Za-z ]*?):\s+(\S+)")


def read_sap_report(path: Path) -> SapReport:
    report = SapReport(file=path.name)
    lines = read_text(path).splitlines()
    for index, line in enumerate(lines):
        parts = [p.strip() for p in line.split(";")]
        source = Source(path.name, "", index + 1)
        next_parts = lines[index + 1].split(";") if index + 1 < len(lines) else []

        if not any(parts):
            report.line_counts["blank"] += 1
        elif _is_underline(parts):
            report.line_counts["underline"] += 1
        elif parts[0] == "**":
            # Grand total at the end, for example '**;;;Total lines;214'. Checked below.
            _check_grand_total(report, parts, source)
            report.line_counts["grand total"] += 1
        elif parts[0] == "*":
            report.subtotals.append((parts, source))
            report.line_counts["subtotal"] += 1
        elif parts[0].isdigit():
            if not report.header:
                report.issues.append(Issue("error", "row_before_header", "data row before the column header", source))
                report.line_counts["unused"] += 1
            elif len(parts) != len(report.header):
                report.issues.append(Issue(
                    "warning", "malformed_row",
                    f"expected {len(report.header)} fields, found {len(parts)}; row left out", source))
                report.line_counts["unused"] += 1
            else:
                report.rows.append((dict(zip(report.header, parts)), source))
                report.line_counts["data"] += 1
        elif report.header and parts == report.header:
            report.line_counts["repeated header"] += 1
        elif all(parts) and _is_underline([p.strip() for p in next_parts]):
            # The column header is the line just above the dashes.
            report.header = parts
            report.line_counts["header"] += 1
        elif parts[0] and not any(parts[1:]):
            # Page heading: title, plant, run date, page number.
            if not report.title:
                report.title = parts[0]
            for key, value in _META.findall(parts[0]):
                report.meta.setdefault(key.strip(), value)
            report.line_counts["page heading"] += 1
        else:
            report.issues.append(Issue("warning", "unrecognised_line", f"line not understood: {line[:80]!r}", source))
            report.line_counts["unused"] += 1

    if not report.header:
        report.issues.append(Issue("error", "no_header", f"{path.name}: no column header found"))
    return report


def _require(report: SapReport, columns: list[str]) -> bool:
    missing = [c for c in columns if c not in report.header]
    if missing:
        report.issues.append(Issue("error", "missing_columns", f"{report.file}: missing columns {missing}"))
        return False
    return True


def _subtotal(parts: list[str], label: re.Pattern) -> tuple[str, list[str]] | None:
    """Find a subtotal label like 'Components for 000000000000200001:' and the values after it."""
    for i, part in enumerate(parts):
        match = label.fullmatch(part)
        if match:
            return strip_zeros(match.group(1)), [p for p in parts[i + 1:] if p]
    return None


# ---------- SAP_EXPORT_BOM.csv ----------

@dataclass(frozen=True)
class BomLine:
    product: str
    product_description: str
    item_no: str
    material: str
    material_description: str
    qty: Decimal
    uom: str
    valid_from: date | None
    source: Source


@dataclass
class BomFile:
    lines: list[BomLine]
    report: SapReport


_BOM_COLUMNS = ["Product", "Product description", "Item", "Component", "Component description", "Qty", "UoM", "Valid from"]


def read_bom(path: Path) -> BomFile:
    report = read_sap_report(path)
    lines: list[BomLine] = []
    if not _require(report, _BOM_COLUMNS):
        return BomFile(lines, report)
    for row, source in report.rows:
        try:
            lines.append(BomLine(
                product=strip_zeros(row["Product"]),
                product_description=row["Product description"],
                item_no=row["Item"],
                material=strip_zeros(row["Component"]),
                material_description=row["Component description"],
                qty=parse_sap_number(row["Qty"]),
                uom=row["UoM"],
                valid_from=parse_sap_date(row["Valid from"]),
                source=source,
            ))
        except ValueError as error:
            report.issues.append(Issue("warning", "bad_value", f"{error}; row left out", source))

    # Check: each product's line count matches its 'Components for ...: N' subtotal.
    counts = Counter(line.product for line in lines)
    label = re.compile(r"Components for (\d+):")
    for parts, source in report.subtotals:
        found = _subtotal(parts, label)
        if found and found[1] and int(found[1][0]) != counts.get(found[0], 0):
            report.issues.append(Issue(
                "error", "subtotal_mismatch",
                f"product {found[0]}: SAP says {found[1][0]} components, {counts.get(found[0], 0)} read", source))
    return BomFile(lines, report)


# ---------- SAP_EXPORT_COSTED_BOM.csv ----------

@dataclass(frozen=True)
class CostedLine:
    product: str
    product_description: str
    item_no: str
    material: str
    material_description: str
    qty: Decimal
    uom: str
    unit_cost: Decimal
    value: Decimal
    currency: str
    source: Source


@dataclass
class CostedBomFile:
    lines: list[CostedLine]
    totals: dict[str, tuple[Decimal, str, Source]]  # product -> (material cost, currency, where)
    costing_date: date | None
    report: SapReport


_COSTED_COLUMNS = _BOM_COLUMNS[:7] + ["Unit cost", "Value", "Crcy"]


def read_costed_bom(path: Path) -> CostedBomFile:
    report = read_sap_report(path)
    lines: list[CostedLine] = []
    totals: dict[str, tuple[Decimal, str, Source]] = {}
    costing_date = None
    if "Costing date" in report.meta:
        costing_date = parse_sap_date(report.meta["Costing date"])
    else:
        report.issues.append(Issue("error", "no_costing_date", f"{report.file}: no 'Costing date' in the heading"))
    if not _require(report, _COSTED_COLUMNS):
        return CostedBomFile(lines, totals, costing_date, report)

    for row, source in report.rows:
        try:
            lines.append(CostedLine(
                product=strip_zeros(row["Product"]),
                product_description=row["Product description"],
                item_no=row["Item"],
                material=strip_zeros(row["Component"]),
                material_description=row["Component description"],
                qty=parse_sap_number(row["Qty"]),
                uom=row["UoM"],
                unit_cost=parse_sap_number(row["Unit cost"]),
                value=parse_sap_number(row["Value"]),
                currency=row["Crcy"],
                source=source,
            ))
        except ValueError as error:
            report.issues.append(Issue("warning", "bad_value", f"{error}; row left out", source))

    label = re.compile(r"Material cost (\d+):")
    for parts, source in report.subtotals:
        found = _subtotal(parts, label)
        if found and found[1]:
            currency = found[1][1] if len(found[1]) > 1 else ""
            totals[found[0]] = (parse_sap_number(found[1][0]), currency, source)

    # Check: the line values add up to SAP's material cost for each product.
    for product, (total, _currency, source) in totals.items():
        added = sum((line.value for line in lines if line.product == product), Decimal(0))
        if abs(added - total) > Decimal("0.0001") * max(1, len(lines)):
            report.issues.append(Issue(
                "error", "total_mismatch", f"product {product}: lines add up to {added}, SAP total is {total}", source))
    return CostedBomFile(lines, totals, costing_date, report)


# ---------- SAP_EXPORT_PRICE_CONDITIONS.csv ----------

@dataclass(frozen=True)
class PriceCondition:
    """A supplier's price for an item in SAP, valid between two dates.

    Careful: this export rounds the price to 2 decimals. The exact price is in the price list.
    """

    vendor: str
    vendor_name: str
    material: str
    material_description: str
    price: Decimal
    currency: str
    per: Decimal
    uom: str
    valid_from: date
    valid_to: date
    change_pct: Decimal | None
    source: Source

    def valid_on(self, day: date) -> bool:
        return self.valid_from <= day <= self.valid_to


@dataclass
class PriceConditionsFile:
    conditions: list[PriceCondition]
    report: SapReport


_CONDITION_COLUMNS = ["Vendor", "Vendor name", "Material", "Material description", "Net price", "Crcy",
                      "Per", "UoM", "Valid from", "Valid to", "Chg %"]


def read_price_conditions(path: Path) -> PriceConditionsFile:
    report = read_sap_report(path)
    conditions: list[PriceCondition] = []
    if not _require(report, _CONDITION_COLUMNS):
        return PriceConditionsFile(conditions, report)
    for row, source in report.rows:
        try:
            conditions.append(PriceCondition(
                vendor=strip_zeros(row["Vendor"]),
                vendor_name=row["Vendor name"],
                material=strip_zeros(row["Material"]),
                material_description=row["Material description"],
                price=parse_sap_number(row["Net price"]),
                currency=row["Crcy"],
                per=parse_sap_number(row["Per"]),
                uom=row["UoM"],
                valid_from=parse_sap_date(row["Valid from"]),
                valid_to=parse_sap_date(row["Valid to"]),
                change_pct=parse_sap_number(row["Chg %"]),
                source=source,
            ))
        except ValueError as error:
            report.issues.append(Issue("warning", "bad_value", f"{error}; row left out", source))

    counts = Counter(c.vendor for c in conditions)
    label = re.compile(r"Vendor (\d+):")
    for parts, source in report.subtotals:
        found = _subtotal(parts, label)
        if found and found[1] and int(found[1][0]) != counts.get(found[0], 0):
            report.issues.append(Issue(
                "error", "subtotal_mismatch",
                f"vendor {found[0]}: SAP says {found[1][0]} lines, {counts.get(found[0], 0)} read", source))

    # Check: no supplier has two prices valid on the same day for the same item.
    by_key: dict[tuple[str, str], list[PriceCondition]] = {}
    for c in conditions:
        by_key.setdefault((c.vendor, c.material), []).append(c)
    for (vendor, material), items in by_key.items():
        items.sort(key=lambda c: c.valid_from)
        for before, after in zip(items, items[1:]):
            if after.valid_from <= before.valid_to:
                report.issues.append(Issue(
                    "warning", "overlapping_prices",
                    f"vendor {vendor}, item {material}: two prices valid at the same time", after.source))
    return PriceConditionsFile(conditions, report)
