"""Reads every source file, checks it and builds one clean data set.

    python -m pce clean --exports <folder> --company <folder>

The source folders are only read, never changed. The clean tables are also written as
CSV files, so anyone can compare them with the original files.
"""

from __future__ import annotations

import csv
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path

from pce.costing import EntriesByKey, UnitCostCheck, check_unit_costs, price_on, sap_disagreement
from pce.matching import SupplierMatch, SupplierMatcher
from pce.readers.common import Issue, Source
from pce.readers.old_bom import OldBom, read_old_bom
from pce.readers.price_lists import PriceEntry, read_price_list
from pce.readers.sap_reports import (
    BomLine,
    CostedLine,
    PriceCondition,
    read_bom,
    read_costed_bom,
    read_price_conditions,
)
from pce.readers.se16 import FxRate, Material, Vendor, read_fx_rates, read_materials, read_vendors
from pce.safety import check_file, is_excel_temp_file

EXPORT_FILES = {
    "SAP BOM": "SAP_EXPORT_BOM.csv",
    "SAP costed BOM": "SAP_EXPORT_COSTED_BOM.csv",
    "SAP price conditions": "SAP_EXPORT_PRICE_CONDITIONS.csv",
    "SAP vendors": "SE16_LFA1.txt",
    "SAP materials": "SE16_MARA.txt",
    "SAP exchange rates": "SE16_TCURR.txt",
}
_OLD_BOM = re.compile(r"^OldBOM_.*\.xlsx$", re.IGNORECASE)
_PRICE_LIST = re.compile(r"^PriceList_.*\.xlsx$", re.IGNORECASE)
_SEVERITY_ORDER = {"error": 0, "warning": 1, "info": 2}


@dataclass
class FileRead:
    file: str
    kind: str
    status: str  # "read", "refused", "failed" or "missing"
    detail: str = ""
    line_counts: dict = field(default_factory=dict)


@dataclass
class CleanData:
    exports_dir: Path
    company_dir: Path
    files: list[FileRead] = field(default_factory=list)
    bom: list[BomLine] = field(default_factory=list)
    costed: list[CostedLine] = field(default_factory=list)
    sap_totals: dict[str, tuple[Decimal, str, Source]] = field(default_factory=dict)
    costing_date: date | None = None
    conditions: list[PriceCondition] = field(default_factory=list)
    vendors: dict[str, Vendor] = field(default_factory=dict)
    materials: dict[str, Material] = field(default_factory=dict)
    fx_rates: list[FxRate] = field(default_factory=list)
    old_boms: dict[str, OldBom] = field(default_factory=dict)
    price_entries: list[PriceEntry] = field(default_factory=list)
    matches: dict[str, SupplierMatch] = field(default_factory=dict)  # supplier name as written -> match
    entries_by_key: EntriesByKey = field(default_factory=dict)
    unit_cost_checks: list[UnitCostCheck] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)

    def vendor_of(self, supplier_raw: str) -> str | None:
        match = self.matches.get(supplier_raw)
        return match.vendor if match else None

    def sap_prices(self, material: str, vendor: str) -> list[PriceCondition]:
        """SAP's price conditions for one item from one vendor, oldest first."""
        return sorted((c for c in self.conditions if c.material == material and c.vendor == vendor),
                      key=lambda c: c.valid_from)


# ---------- Loading ----------

def load(exports_dir: Path, company_dir: Path) -> CleanData:
    data = CleanData(Path(exports_dir), Path(company_dir))
    _load_exports(data)
    _load_company_files(data)
    _match_suppliers(data)
    _cross_checks(data)
    _check_history_against_sap(data)
    if data.costing_date and data.costed:
        checks, issues = check_unit_costs(data.costed, data.costing_date, data.conditions,
                                          data.entries_by_key, data.fx_rates)
        data.unit_cost_checks = checks
        data.issues.extend(issues)
    _check_old_bom_prices(data)
    data.issues = sorted(dict.fromkeys(data.issues), key=_issue_order)
    return data


def _issue_order(issue: Issue) -> tuple:
    source = issue.source
    return (_SEVERITY_ORDER.get(issue.severity, 9), issue.check,
            source.file if source else "", source.row if source else 0)


def _find(folder: Path, name: str) -> Path | None:
    if not folder.is_dir():
        return None
    for path in folder.iterdir():
        if path.name.lower() == name.lower():
            return path
    return None


def _read_safely(data: CleanData, path: Path, kind: str, reader):
    """Run one reader. A refused or broken file is reported and skipped; it never stops the run."""
    reason = check_file(path)
    if reason:
        data.files.append(FileRead(path.name, kind, "refused", reason))
        data.issues.append(Issue("error", "file_refused", f"{path.name}: {reason}"))
        return None
    try:
        return reader(path)
    except Exception as error:  # a damaged file must not crash the whole run
        data.files.append(FileRead(path.name, kind, "failed", str(error)))
        data.issues.append(Issue("error", "file_failed", f"{path.name}: could not be read ({error})"))
        return None


def _load_exports(data: CleanData) -> None:
    if not data.exports_dir.is_dir():
        data.issues.append(Issue("error", "folder_missing", f"export folder not found: {data.exports_dir}"))
    for kind, name in EXPORT_FILES.items():
        path = _find(data.exports_dir, name)
        if path is None:
            data.files.append(FileRead(name, kind, "missing"))
            data.issues.append(Issue("error", "file_missing", f"{name} not found in the export folder"))
            continue
        if kind == "SAP BOM" and (result := _read_safely(data, path, kind, read_bom)):
            data.bom, report = result.lines, result.report
        elif kind == "SAP costed BOM" and (result := _read_safely(data, path, kind, read_costed_bom)):
            data.costed, data.sap_totals, data.costing_date = result.lines, result.totals, result.costing_date
            report = result.report
        elif kind == "SAP price conditions" and (result := _read_safely(data, path, kind, read_price_conditions)):
            data.conditions, report = result.conditions, result.report
        elif kind == "SAP vendors" and (result := _read_safely(data, path, kind, read_vendors)):
            data.vendors, report = {v.vendor: v for v in result[0]}, result[1]
        elif kind == "SAP materials" and (result := _read_safely(data, path, kind, read_materials)):
            data.materials, report = {m.material: m for m in result[0]}, result[1]
        elif kind == "SAP exchange rates" and (result := _read_safely(data, path, kind, read_fx_rates)):
            data.fx_rates, report = result[0], result[1]
        else:
            continue
        data.files.append(FileRead(path.name, kind, "read", line_counts=dict(report.line_counts)))
        data.issues.extend(report.issues)


def _load_company_files(data: CleanData) -> None:
    if not data.company_dir.is_dir():
        data.issues.append(Issue("error", "folder_missing", f"company files folder not found: {data.company_dir}"))
        return
    for path in sorted(data.company_dir.rglob("*")):
        if not path.is_file() or is_excel_temp_file(path) or path.name.startswith("."):
            continue
        if _OLD_BOM.match(path.name):
            bom = _read_safely(data, path, "old BOM", read_old_bom)
            if bom is None:
                continue
            data.files.append(FileRead(path.name, "old BOM", "read", line_counts=dict(bom.line_counts)))
            data.issues.extend(bom.issues)
            if bom.product in data.old_boms:
                data.issues.append(Issue("warning", "duplicate_file",
                                         f"two old BOM files for product {bom.product}; {path.name} is not used"))
            else:
                data.old_boms[bom.product] = bom
        elif _PRICE_LIST.match(path.name):
            prices = _read_safely(data, path, "price list", read_price_list)
            if prices is None:
                continue
            data.files.append(FileRead(path.name, "price list", "read", prices.layout, dict(prices.line_counts)))
            data.issues.extend(prices.issues)
            data.price_entries.extend(prices.entries)
        else:
            data.files.append(FileRead(path.name, "other", "ignored", "not an old BOM or a price list"))
            data.issues.append(Issue("info", "file_ignored", f"{path.name}: not an old BOM or a price list, ignored"))


# ---------- Matching and checks across files ----------

def _match_suppliers(data: CleanData) -> None:
    matcher = SupplierMatcher({v.vendor: v.name for v in data.vendors.values()})
    rows = [(s.supplier_raw, s.source) for bom in data.old_boms.values() for item in bom.items for s in item.suppliers]
    rows += [(e.supplier_raw, e.source) for e in data.price_entries]
    for raw, source in rows:
        match = data.matches.setdefault(raw, matcher.match(raw))
        if match.vendor is None:
            data.issues.append(Issue("warning", "unmatched_supplier",
                                     f"supplier '{raw}' is not in SAP's vendor list (LFA1)", source))
        elif match.method == "close spelling":
            name = data.vendors[match.vendor].name
            data.issues.append(Issue("info", "supplier_spelling",
                                     f"'{raw}' read as {name} (close spelling, score {match.score})", source))
    by_key: EntriesByKey = defaultdict(list)
    for entry in data.price_entries:
        if vendor := data.vendor_of(entry.supplier_raw):
            by_key[(entry.material, vendor)].append(entry)
    for entries in by_key.values():
        entries.sort(key=lambda e: e.effective)
    data.entries_by_key = dict(by_key)


def _cross_checks(data: CleanData) -> None:
    known = set(data.materials)
    if known:
        for line in data.bom:
            if line.material not in known:
                data.issues.append(Issue("warning", "unknown_item", f"item {line.material} is not in MARA", line.source))
        for bom in data.old_boms.values():
            for item in bom.items:
                if item.material not in known:
                    data.issues.append(Issue("warning", "unknown_item", f"item {item.material} is not in MARA", item.source))
        for material in sorted({e.material for e in data.price_entries} - known):
            data.issues.append(Issue("warning", "unknown_item", f"price list for item {material}, which is not in MARA"))

    sap_products = {line.product for line in data.costed}
    for product in sorted(sap_products - set(data.old_boms)):
        data.issues.append(Issue("warning", "no_old_bom", f"product {product} has no old BOM file, so it cannot be compared"))
    for product in sorted(set(data.old_boms) - sap_products):
        data.issues.append(Issue("warning", "not_in_sap", f"old BOM for product {product}, which is not in SAP's costed BOM"))

    bom_lines = Counter((line.product, line.material, line.qty) for line in data.bom)
    costed_lines = Counter((line.product, line.material, line.qty) for line in data.costed)
    if data.bom and data.costed and bom_lines != costed_lines:
        data.issues.append(Issue("warning", "bom_files_differ",
                                 "SAP_EXPORT_BOM and SAP_EXPORT_COSTED_BOM do not list the same items and quantities"))

    # Where a price list has an old price, it should be the supplier's previous price.
    for (material, vendor), entries in data.entries_by_key.items():
        priced = [e for e in entries if e.price is not None]
        for before, after in zip(priced, priced[1:]):
            if after.old_price is not None and after.old_price != before.price:
                data.issues.append(Issue(
                    "info", "old_price_mismatch",
                    f"item {material}, vendor {vendor}: old price {after.old_price}, "
                    f"but the previous row (row {before.source.row}) says {before.price}", after.source))

    # Suppliers in a price list that SAP does not buy this item from.
    sap_pairs = {(c.material, c.vendor) for c in data.conditions}
    for (material, vendor), entries in data.entries_by_key.items():
        if data.conditions and (material, vendor) not in sap_pairs:
            data.issues.append(Issue("info", "no_sap_price",
                                     f"item {material}: vendor {vendor} is in the price list but has no SAP price",
                                     entries[0].source))


def _check_history_against_sap(data: CleanData) -> None:
    """Every confirmed price in a price list, up to SAP's costing date, should be SAP's price on that date too.

    Two kinds of mismatch:
      sap_price_differs      SAP has a change on the same date, but with another price (a typo somewhere)
      change_not_in_sap      the price list has a change SAP never got; SAP kept its older price
    2027 quotes are skipped: SAP does not have next year's prices yet.
    """
    if not data.conditions or data.costing_date is None:
        return
    for (material, vendor), entries in data.entries_by_key.items():
        conditions = data.sap_prices(material, vendor)
        if not conditions:
            continue  # already reported as no_sap_price
        for entry in entries:
            if entry.pending or entry.effective > data.costing_date:
                continue
            found = sap_disagreement(entry, conditions)
            if found is None:
                continue
            check, condition = found
            if condition is None:
                message = (f"item {material}, vendor {vendor}: price list has {entry.price} {entry.currency} from "
                           f"{entry.effective}, SAP has no price for that date")
            elif check == "sap_price_differs":
                message = (f"item {material}, vendor {vendor}, from {entry.effective}: price list says {entry.price} "
                           f"{entry.currency}, SAP says {condition.price} {condition.currency} per {condition.per} "
                           f"({condition.source})")
            else:
                message = (f"item {material}, vendor {vendor}: price list changes to {entry.price} {entry.currency} "
                           f"on {entry.effective}, SAP still had {condition.price} {condition.currency} per "
                           f"{condition.per} from {condition.valid_from} ({condition.source})")
            data.issues.append(Issue("warning", check, message, entry.source))
        dates = {entry.effective for entry in entries}
        for condition in conditions:
            if condition.valid_from not in dates and condition.valid_from <= data.costing_date:
                data.issues.append(Issue(
                    "info", "sap_change_not_in_price_list",
                    f"item {material}, vendor {vendor}: SAP price {condition.price} {condition.currency} from "
                    f"{condition.valid_from} has no row in the price list", condition.source))


def _check_old_bom_prices(data: CleanData) -> None:
    """Each supplier price in last year's costing should match that supplier's price list on the costing date."""
    for bom in data.old_boms.values():
        if bom.costing_date is None:
            continue
        for item in bom.items:
            for s in item.suppliers:
                vendor = data.vendor_of(s.supplier_raw)
                if vendor is None:
                    continue
                entry = price_on(data.entries_by_key.get((item.material, vendor), []), bom.costing_date)
                if entry is None:
                    data.issues.append(Issue("info", "old_price_not_in_price_list",
                                             f"item {item.material}, vendor {vendor}: no price list row on "
                                             f"{bom.costing_date} to compare with", s.source))
                elif entry.currency != s.currency or entry.price / (entry.per or s.per) != s.price / s.per:
                    data.issues.append(Issue(
                        "warning", "old_bom_price_differs",
                        f"item {item.material}, vendor {vendor}: old BOM has {s.price} {s.currency} per {s.per}, "
                        f"price list has {entry.price} {entry.currency} ({entry.source})", s.source))


# ---------- Writing the clean tables ----------

def _cell(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "yes" if value else ""
    if isinstance(value, (Decimal, int, float, date)):
        return str(value)
    text = str(value)
    # A cell starting with = + - or @ could run as a formula when the CSV is opened in Excel.
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def source_cells(source: Source | None) -> list:
    return [source.file, source.sheet, source.row] if source else ["", "", ""]


SOURCE_COLUMNS = ["source_file", "source_sheet", "source_row"]


def write_csv(path: Path, header: list[str], rows: list[list]) -> Path:
    """Write one table as CSV (UTF-8 with BOM so Excel shows accents and Malay text correctly)."""
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows([[_cell(v) for v in row] for row in rows])
    return path


def write_clean_files(data: CleanData, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    match = lambda raw: data.matches.get(raw, SupplierMatch(None, "", 0))  # noqa: E731
    written = [
        write_csv(out_dir / "sap_bom.csv",
               ["product", "product_description", "item_no", "material", "material_description", "qty", "uom",
                "valid_from"] + SOURCE_COLUMNS,
               [[b.product, b.product_description, b.item_no, b.material, b.material_description, b.qty, b.uom,
                 b.valid_from] + source_cells(b.source) for b in data.bom]),
        write_csv(out_dir / "sap_costed_bom.csv",
               ["product", "product_description", "item_no", "material", "material_description", "qty", "uom",
                "unit_cost", "value", "currency"] + SOURCE_COLUMNS,
               [[c.product, c.product_description, c.item_no, c.material, c.material_description, c.qty, c.uom,
                 c.unit_cost, c.value, c.currency] + source_cells(c.source) for c in data.costed]),
        write_csv(out_dir / "sap_material_cost_totals.csv", ["product", "material_cost", "currency", "costing_date"] + SOURCE_COLUMNS,
               [[p, t[0], t[1], data.costing_date] + source_cells(t[2]) for p, t in sorted(data.sap_totals.items())]),
        write_csv(out_dir / "sap_price_conditions.csv",
               ["vendor", "vendor_name", "material", "material_description", "price", "currency", "per", "uom",
                "valid_from", "valid_to", "change_pct"] + SOURCE_COLUMNS,
               [[c.vendor, c.vendor_name, c.material, c.material_description, c.price, c.currency, c.per, c.uom,
                 c.valid_from, c.valid_to, c.change_pct] + source_cells(c.source) for c in data.conditions]),
        write_csv(out_dir / "vendors.csv", ["vendor", "name", "country", "city", "currency"] + SOURCE_COLUMNS,
               [[v.vendor, v.name, v.country, v.city, v.currency] + source_cells(v.source) for v in data.vendors.values()]),
        write_csv(out_dir / "materials.csv", ["material", "type", "group", "description", "uom"] + SOURCE_COLUMNS,
               [[m.material, m.material_type, m.group, m.description, m.uom] + source_cells(m.source)
                for m in data.materials.values()]),
        write_csv(out_dir / "fx_rates.csv", ["from_currency", "to_currency", "valid_from", "rate"] + SOURCE_COLUMNS,
               [[r.from_currency, r.to_currency, r.valid_from, r.rate] + source_cells(r.source) for r in data.fx_rates]),
        write_csv(out_dir / "old_bom_items.csv",
               ["product", "item_no", "material", "description", "category", "qty", "uom", "unit_cost",
                "ext_cost"] + SOURCE_COLUMNS,
               [[i.product, i.item_no, i.material, i.description, i.category, i.qty, i.uom, i.unit_cost,
                 i.ext_cost] + source_cells(i.source) for b in data.old_boms.values() for i in b.items]),
        write_csv(out_dir / "old_bom_supplier_prices.csv",
               ["product", "material", "supplier_as_written", "vendor", "match", "origin", "currency", "price", "per",
                "myr_per_unit"] + SOURCE_COLUMNS,
               [[i.product, i.material, s.supplier_raw, match(s.supplier_raw).vendor, match(s.supplier_raw).method,
                 s.origin, s.currency, s.price, s.per, s.myr_per_unit] + source_cells(s.source)
                for b in data.old_boms.values() for i in b.items for s in i.suppliers]),
        write_csv(out_dir / "old_bom_totals.csv",
               ["product", "description", "costing_date", "total_material", "labour", "overhead",
                "total_product"] + SOURCE_COLUMNS,
               [[b.product, b.description, b.costing_date, b.total_material, b.labour, b.overhead,
                 b.total_product] + source_cells(b.total_source) for b in data.old_boms.values()]),
        write_csv(out_dir / "old_bom_fx_rates.csv", ["product", "currency", "rate", "valid_from"] + SOURCE_COLUMNS,
               [[b.product, cur, fx[0], fx[1]] + source_cells(fx[2]) for b in data.old_boms.values()
                for cur, fx in b.fx.items()]),
        write_csv(out_dir / "price_history.csv",
               ["material", "supplier_as_written", "vendor", "match", "origin", "effective", "currency", "per",
                "old_price", "price", "change", "remark", "received", "no_reply_yet", "layout"] + SOURCE_COLUMNS,
               [[e.material, e.supplier_raw, match(e.supplier_raw).vendor, match(e.supplier_raw).method, e.origin,
                 e.effective, e.currency, e.per, e.old_price, e.price, e.change, e.remark, e.received, e.yellow,
                 e.layout] + source_cells(e.source) for e in data.price_entries]),
        write_csv(out_dir / "unit_cost_check.csv",
               ["product", "material", "sap_unit_cost", "rebuilt_unit_cost", "matches", "suppliers"] + SOURCE_COLUMNS,
               [[c.product, c.material, c.sap_unit_cost,
                 None if c.rebuilt_unit_cost is None else round(c.rebuilt_unit_cost, 6), c.matches,
                 "; ".join(f"{s.vendor}: {s.price} {s.currency}/{s.per} x {s.rate} = {s.myr_per_unit:.5f}"
                           for s in c.suppliers)] + source_cells(c.source) for c in data.unit_cost_checks]),
        write_csv(out_dir / "data_quality.csv", ["severity", "check", "message"] + SOURCE_COLUMNS,
               [[i.severity, i.check, i.message] + source_cells(i.source) for i in data.issues]),
        write_csv(out_dir / "files_read.csv", ["file", "kind", "status", "detail", "lines"],
               [[f.file, f.kind, f.status, f.detail, ", ".join(f"{k} {v}" for k, v in f.line_counts.items())]
                for f in data.files]),
    ]
    return written


def summary(data: CleanData) -> str:
    """A short plain-text summary for the console."""
    statuses = Counter(f.status for f in data.files)
    matched = sum(c.matches for c in data.unit_cost_checks)
    by_severity = Counter(i.severity for i in data.issues)
    by_check = Counter((i.severity, i.check) for i in data.issues)
    lines = [
        f"Files: {len(data.files)} ({', '.join(f'{n} {s}' for s, n in statuses.items())})",
        f"SAP: {len(data.bom)} BOM lines, {len(data.costed)} costed lines for {len(data.sap_totals)} products, "
        f"{len(data.conditions)} price conditions, {len(data.vendors)} vendors, {len(data.materials)} materials, "
        f"{len(data.fx_rates)} exchange rates, costing date {data.costing_date}",
        f"Company files: {len(data.old_boms)} old BOMs, {len(data.price_entries)} price list rows",
        f"Unit costs rebuilt from the files: {matched} of {len(data.unit_cost_checks)} match SAP",
        f"Data quality: {by_severity.get('error', 0)} errors, {by_severity.get('warning', 0)} warnings, "
        f"{by_severity.get('info', 0)} notes",
    ]
    lines += [f"  {severity:7} {check}: {n}" for (severity, check), n in sorted(
        by_check.items(), key=lambda kv: (_SEVERITY_ORDER.get(kv[0][0], 9), kv[0][1]))]
    return "\n".join(lines)
