"""Readers for the SE16 table downloads (tab separated): LFA1 vendors, MARA materials
and TCURR exchange rates.

Layout: 'Table: NAME', 'Number of entries selected: N', a blank line, the column
header, then one line per entry.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from pce.readers.common import Issue, Source, read_text, strip_zeros


@dataclass
class Se16Table:
    file: str
    name: str = ""
    header: list[str] = field(default_factory=list)
    rows: list[tuple[dict[str, str], Source]] = field(default_factory=list)
    line_counts: Counter = field(default_factory=Counter)
    issues: list[Issue] = field(default_factory=list)


def read_se16(path: Path) -> Se16Table:
    table = Se16Table(file=path.name)
    expected = None
    for number, line in enumerate(read_text(path).splitlines(), start=1):
        source = Source(path.name, "", number)
        if not line.strip():
            table.line_counts["blank"] += 1
            continue
        if match := re.match(r"\s*Table:\s*(\S+)", line):
            table.name = match.group(1)
            table.line_counts["heading"] += 1
            continue
        if match := re.match(r"\s*Number of entries selected:\s*(\d+)", line):
            expected = int(match.group(1))
            table.line_counts["heading"] += 1
            continue
        parts = [p.strip() for p in line.split("\t")]
        if not table.header:
            table.header = parts
            table.line_counts["header"] += 1
        elif len(parts) == len(table.header):
            table.rows.append((dict(zip(table.header, parts)), source))
            table.line_counts["data"] += 1
        else:
            table.issues.append(Issue(
                "warning", "malformed_row",
                f"expected {len(table.header)} fields, found {len(parts)}; row left out", source))
            table.line_counts["unused"] += 1

    if expected is not None and expected != len(table.rows):
        table.issues.append(Issue(
            "error", "count_mismatch", f"{path.name}: SAP says {expected} entries, {len(table.rows)} read"))
    return table


def _require(table: Se16Table, columns: list[str]) -> bool:
    missing = [c for c in columns if c not in table.header]
    if missing:
        table.issues.append(Issue("error", "missing_columns", f"{table.file}: missing columns {missing}"))
        return False
    return True


@dataclass(frozen=True)
class Vendor:
    vendor: str
    name: str
    country: str
    city: str
    currency: str
    source: Source


def read_vendors(path: Path) -> tuple[list[Vendor], Se16Table]:
    table = read_se16(path)
    vendors = []
    if _require(table, ["LIFNR", "NAME1", "LAND1", "ORT01", "WAERS"]):
        for row, source in table.rows:
            vendors.append(Vendor(strip_zeros(row["LIFNR"]), row["NAME1"], row["LAND1"],
                                  row["ORT01"], row["WAERS"], source))
    return vendors, table


@dataclass(frozen=True)
class Material:
    material: str
    material_type: str  # ROH = purchased item, VERP = packaging, FERT = finished product
    group: str
    description: str
    uom: str
    source: Source


def read_materials(path: Path) -> tuple[list[Material], Se16Table]:
    table = read_se16(path)
    materials = []
    if _require(table, ["MATNR", "MTART", "MATKL", "MAKTX", "MEINS"]):
        for row, source in table.rows:
            materials.append(Material(strip_zeros(row["MATNR"]), row["MTART"], row["MATKL"],
                                      row["MAKTX"], row["MEINS"], source))
    return materials, table


@dataclass(frozen=True)
class FxRate:
    from_currency: str
    to_currency: str
    valid_from: date
    rate: Decimal  # how many to_currency for 1 from_currency
    source: Source


def inverted_date(gdatu: str) -> date:
    """SAP stores TCURR dates 'inverted' so the newest sorts first: 99999999 minus yyyymmdd.

    Example: 79738998 -> 99999999 - 79738998 = 20261001 -> 1 Oct 2026.
    """
    plain = 99999999 - int(gdatu)
    return date(plain // 10000, plain // 100 % 100, plain % 100)


def read_fx_rates(path: Path) -> tuple[list[FxRate], Se16Table]:
    table = read_se16(path)
    rates = []
    if _require(table, ["KURST", "FCURR", "TCURR", "GDATU", "UKURS", "FFACT", "TFACT"]):
        for row, source in table.rows:
            try:
                # FFACT units of FCURR = UKURS x TFACT units of TCURR (all factors are 1 today).
                rate = Decimal(row["UKURS"].replace(",", ".")) * Decimal(row["TFACT"]) / Decimal(row["FFACT"])
                rates.append(FxRate(row["FCURR"], row["TCURR"], inverted_date(row["GDATU"]), rate, source))
            except (ValueError, InvalidOperation, ZeroDivisionError) as error:
                table.issues.append(Issue("warning", "bad_value", f"{error}; rate left out", source))
            if row["KURST"] != "M":
                table.issues.append(Issue("info", "rate_type", f"rate type {row['KURST']} (not M)", source))
    return rates, table
