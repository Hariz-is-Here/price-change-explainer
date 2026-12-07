"""Cuts the small sample in sample_data/ out of the legacy system's files. Nothing is edited by hand.

    python sample_data/make_sample.py --exports ..\\Capstone1\\exports --company ..\\Capstone1\\company_files

It keeps 3 products and only what they use: their BOM lines, the price conditions and SAP rows of
their items and suppliers, their old BOM files and their items' price lists. Every other line of
the SAP files (page headings, repeated headers, odd lines) is kept as it is, so the sample has the
same quirks as the real files and the same code reads both. The counts SAP prints (subtotals,
grand totals, "Number of entries selected") are lowered by the rows left out, so the readers'
checks still pass. Excel files are copied byte for byte.

The products kept unseen for the evaluation (eval/holdout.txt) are refused.
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
from collections import Counter
from pathlib import Path

from pce.clean import EXPORT_FILES, load
from pce.readers.common import strip_zeros

SAMPLE_PRODUCTS = ["200001", "200002", "200004"]
HERE = Path(__file__).resolve().parent
HOLDOUT_FILE = HERE.parent / "eval" / "holdout.txt"


def holdout_products() -> set[str]:
    text = HOLDOUT_FILE.read_text(encoding="utf-8")
    return set(re.findall(r"^(\d{6})\s{2,}\S", text, re.MULTILINE))


def read_lines(path: Path) -> list[str]:
    """Lines with their own line endings. latin-1 maps every byte to one character, so a line is
    written back exactly as it was read."""
    return path.read_bytes().decode("latin-1").splitlines(keepends=True)


def write_lines(path: Path, lines: list[str]) -> None:
    path.write_bytes("".join(lines).encode("latin-1"))


def fields(line: str) -> list[str]:
    return [part.strip() for part in line.rstrip("\r\n").split(";")]


def number_after(parts: list[str], label: str) -> str | None:
    """The number inside a subtotal label, for example 'Vendor 0000100019:' gives 100019."""
    for part in parts:
        if match := re.fullmatch(label, part):
            return strip_zeros(match.group(1))
    return None


def count_after_label(parts: list[str]) -> int | None:
    """The count printed after a subtotal label, for example 24 in '*;;;Vendor 0000100019:;24'."""
    for i, part in enumerate(parts):
        if part.endswith(":"):
            numbers = [p for p in parts[i + 1:] if p.isdigit()]
            return int(numbers[0]) if numbers else None
    return None


def lower_count(line: str, label: str, left_out: int) -> str:
    """Lowers the number printed after the label (a SAP count) by the rows left out."""
    match = re.search(label + r"(;*\s*)(\d+)", line)
    if not match or not left_out:
        return line
    start, end = match.span(2)
    return line[:start] + str(int(match.group(2)) - left_out) + line[end:]


def report_width(lines: list[str]) -> int | None:
    """Number of columns: the column header is the line just above the dashes."""
    for line, below in zip(lines, lines[1:]):
        parts, dashes = fields(line), fields(below)
        if all(parts) and any(dashes) and all(set(p) <= {"-"} for p in dashes):
            return len(parts)
    return None


def cut_bom_report(path: Path, out: Path) -> None:
    """SAP_EXPORT_BOM.csv or SAP_EXPORT_COSTED_BOM.csv. Rows are grouped by product with a subtotal
    after each product. Whole products are kept or left out, so only the grand total changes."""
    lines = read_lines(path)
    width = report_width(lines)
    kept, left_out = [], 0
    for line in lines:
        parts = fields(line)
        if parts[0].isdigit():
            if strip_zeros(parts[0]) in SAMPLE_PRODUCTS:
                kept.append(line)
            elif len(parts) == width:
                left_out += 1
            continue
        if parts[0] == "*" and number_after(parts, r"(?:Components for|Material cost) (\d+):") not in SAMPLE_PRODUCTS:
            continue
        if parts[0] == "**":
            line = lower_count(line, r"Total lines", left_out)
        kept.append(line)
    write_lines(out / path.name, kept)


def cut_price_conditions(path: Path, items: set[str], out: Path) -> None:
    """SAP_EXPORT_PRICE_CONDITIONS.csv. Rows are grouped by vendor with a count after each vendor.
    Only rows for the sample's items stay. Each vendor's count drops by its rows left out, and a
    vendor with no rows left loses its count line too."""
    lines = read_lines(path)
    width = report_width(lines)
    kept, left_out, left_out_by_vendor = [], 0, Counter()
    for line in lines:
        parts = fields(line)
        if parts[0].isdigit():
            if len(parts) > 2 and strip_zeros(parts[2]) in items:
                kept.append(line)
            elif len(parts) == width:
                left_out += 1
                left_out_by_vendor[strip_zeros(parts[0])] += 1
            continue
        if parts[0] == "*":
            vendor_left_out = left_out_by_vendor[number_after(parts, r"Vendor (\d+):")]
            if count_after_label(parts) == vendor_left_out:
                continue
            line = lower_count(line, r"Vendor \d+:", vendor_left_out)
        elif parts[0] == "**":
            line = lower_count(line, r"Total conditions", left_out)
        kept.append(line)
    write_lines(out / path.name, kept)


def cut_se16(path: Path, keep, out: Path) -> None:
    """One SE16 table: the heading, the column names and the rows keep() accepts, with the count lowered."""
    lines = read_lines(path)
    header = None
    kept, left_out = [], 0
    for line in lines:
        text = line.rstrip("\r\n")
        if not text.strip() or re.match(r"\s*(Table:|Number of entries selected:)", text):
            kept.append(line)
            continue
        parts = [p.strip() for p in text.split("\t")]
        if header is None:
            header = parts
        elif len(parts) == len(header) and not keep(dict(zip(header, parts))):
            left_out += 1
            continue
        kept.append(line)
    write_lines(out / path.name, [lower_count(line, r"Number of entries selected:", left_out) for line in kept])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cut sample_data/ out of the legacy system's files")
    parser.add_argument("--exports", required=True, help="folder with the SAP export files")
    parser.add_argument("--company", required=True, help="folder with the company's Excel files")
    parser.add_argument("--out", default=str(HERE), help="where to write the sample (default sample_data/)")
    args = parser.parse_args(argv)

    unseen = holdout_products() & set(SAMPLE_PRODUCTS)
    if unseen:
        print(f"Refused: {sorted(unseen)} are kept unseen for the evaluation.", file=sys.stderr)
        return 2

    exports, company, out = Path(args.exports), Path(args.company), Path(args.out)
    data = load(exports, company)
    items = {line.material for line in data.costed if line.product in SAMPLE_PRODUCTS}
    for product in SAMPLE_PRODUCTS:
        items |= {item.material for item in data.old_boms[product].items}
    vendors = {c.vendor for c in data.conditions if c.material in items}

    out_exports = out / "exports"
    out_boms = out / "company_files" / "Old Product Bom"
    out_lists = out / "company_files" / "price_lists"
    for folder in (out_exports, out_boms, out_lists):
        if folder.exists():
            shutil.rmtree(folder)
        folder.mkdir(parents=True)

    cut_bom_report(exports / EXPORT_FILES["SAP BOM"], out_exports)
    cut_bom_report(exports / EXPORT_FILES["SAP costed BOM"], out_exports)
    cut_price_conditions(exports / EXPORT_FILES["SAP price conditions"], items, out_exports)
    cut_se16(exports / EXPORT_FILES["SAP vendors"], lambda row: strip_zeros(row["LIFNR"]) in vendors, out_exports)
    cut_se16(exports / EXPORT_FILES["SAP materials"],
             lambda row: strip_zeros(row["MATNR"]) in items | set(SAMPLE_PRODUCTS), out_exports)
    shutil.copyfile(exports / EXPORT_FILES["SAP exchange rates"], out_exports / EXPORT_FILES["SAP exchange rates"])

    copied = 0
    for path in sorted(company.rglob("*.xlsx")):
        match = re.match(r"(OldBOM_FY\d+|PriceList)_(\d+)_", path.name)
        if match and match.group(1).startswith("OldBOM") and match.group(2) in SAMPLE_PRODUCTS:
            shutil.copyfile(path, out_boms / path.name)
            copied += 1
        elif match and match.group(1) == "PriceList" and match.group(2) in items:
            shutil.copyfile(path, out_lists / path.name)
            copied += 1

    print(f"Sample written to {out.resolve()}: products {', '.join(SAMPLE_PRODUCTS)}, "
          f"{len(items)} items, {len(vendors)} suppliers in SAP, {copied} Excel files.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
