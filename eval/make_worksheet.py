"""Writes the evaluation worksheet: the known correct answer for each product kept unseen.

    python eval/make_worksheet.py --exports <folder> --company <folder> [--out eval/worksheet.csv]

One line per price list row the app shows for a product (the rows dated between the two costings,
and the 2027 quotes), with its file, sheet and row. Two things are added to each line:

- source_check: the row is opened again straight from the Excel file with openpyxl, not through the
  app's readers, and "ok" means the remark really is in that row of that sheet.
- gold: the correct label for the row. Blank remarks, rows where the price did not move and 2027
  quotes are labelled by their kind. Every written remark on a price change gets its label from
  eval/labels.csv, which was written by reading each remark. A remark that is not in labels.csv
  stops the script, so nothing is labelled by a guess.

score.py compares the AI's answers with this file.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

from openpyxl import load_workbook

from pce.clean import load
from pce.compare import compare_products

HERE = Path(__file__).resolve().parent
REASON_KINDS = ("price change", "first price")
COLUMNS = ["product", "item", "item_status", "supplier", "vendor", "supplier_status", "id", "kind", "date",
           "price", "currency", "change_pct", "remark", "ends_with_question_mark", "no_reply_yet",
           "file", "sheet", "row", "source_check", "gold", "why"]


def holdout_products() -> list[str]:
    """The product lines of holdout.txt: six digits, then the description in capitals."""
    lines = (HERE / "holdout.txt").read_text(encoding="utf-8").splitlines()
    return [match.group(1) for line in lines if (match := re.match(r"(\d{6})\s+[A-Z]", line))]


def read_labels(path: Path) -> dict[tuple[str, str], tuple[str, str]]:
    """(remark, direction) -> (label, why). direction is up, down or any."""
    with path.open(encoding="utf-8", newline="") as f:
        return {(row["remark"], row["direction"]): (row["label"], row["why"]) for row in csv.DictReader(f)}


def direction(change_pct) -> str:
    if change_pct is None or change_pct == 0:
        return "same"
    return "up" if change_pct > 0 else "down"


def gold_label(e, labels) -> tuple[str, str]:
    if e.kind == "upcoming":
        return "2027 quote", "dated after this year's costing, only for the outlook"
    if e.kind not in REASON_KINDS:
        return "not a change", f"kind is {e.kind}, so it explains no change"
    if e.remark_status != "written":
        return "blank", "nothing written, so no reason recorded"
    for key in ((e.remark, direction(e.change_pct)), (e.remark, "any")):
        if key in labels:
            return labels[key]
    raise SystemExit(f"No label for {e.remark!r} ({direction(e.change_pct)}). Add it to eval/labels.csv.")


class SourceCheck:
    """Opens each price list once, straight from the company folder, and looks at the row given."""

    def __init__(self, company: Path):
        self.files = {path.name: path for path in company.rglob("*.xlsx")}
        self.books = {}

    def __call__(self, e) -> str:
        path = self.files.get(e.source.file)
        if path is None:
            return "file not found"
        if path not in self.books:
            self.books[path] = load_workbook(path, read_only=True, data_only=True)
        book = self.books[path]
        if e.source.sheet not in book.sheetnames:
            return "sheet not found"
        cells = next(book[e.source.sheet].iter_rows(min_row=e.source.row, max_row=e.source.row, values_only=True), ())
        text = " ".join(str(value) for value in cells if value is not None)
        if e.remark_status == "written":
            return "ok" if e.remark in text else "remark not in this row"
        return "ok" if text.strip() else "row is empty"


def worksheet_lines(comparisons, labels, check) -> list[dict]:
    lines = []
    for c in comparisons:
        for item in c.items:
            for s in item.suppliers:
                for e in s.evidence + s.upcoming:
                    gold, why = gold_label(e, labels)
                    lines.append({
                        "product": c.product, "item": item.material, "item_status": item.status,
                        "supplier": s.vendor_name, "vendor": s.vendor, "supplier_status": s.reason_status,
                        "id": e.id, "kind": e.kind, "date": e.effective.isoformat(),
                        "price": "" if e.price is None else str(e.price), "currency": e.currency,
                        "change_pct": "" if e.change_pct is None else f"{e.change_pct:+}",
                        "remark": e.remark or "", "ends_with_question_mark": "yes" if e.uncertain else "",
                        "no_reply_yet": "yes" if e.no_reply_yet else "",
                        "file": e.source.file, "sheet": e.source.sheet, "row": e.source.row,
                        "source_check": check(e), "gold": gold, "why": why,
                    })
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python eval/make_worksheet.py")
    parser.add_argument("--exports", required=True)
    parser.add_argument("--company", required=True)
    parser.add_argument("--products", nargs="+", default=None, help="default: the products in eval/holdout.txt")
    parser.add_argument("--labels", default=str(HERE / "labels.csv"))
    parser.add_argument("--out", default=str(HERE / "worksheet.csv"))
    args = parser.parse_args(argv)

    data = load(Path(args.exports), Path(args.company))
    comparisons, skipped = compare_products(data, args.products or holdout_products())
    if skipped:
        raise SystemExit(f"Could not compare {skipped}")
    lines = worksheet_lines(comparisons, read_labels(Path(args.labels)), SourceCheck(Path(args.company)))
    with Path(args.out).open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(lines)

    bad = [line for line in lines if line["source_check"] != "ok"]
    counts = {}
    for line in lines:
        counts[line["gold"]] = counts.get(line["gold"], 0) + 1
    print(f"{len(lines)} rows for {len(comparisons)} products written to {args.out}")
    print("Gold labels: " + ", ".join(f"{label} {n}" for label, n in sorted(counts.items())))
    print(f"Source check: {len(lines) - len(bad)} ok, {len(bad)} not ok")
    for line in bad:
        print(f"  {line['product']} {line['id']} {line['file']} {line['sheet']} row {line['row']}: {line['source_check']}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
