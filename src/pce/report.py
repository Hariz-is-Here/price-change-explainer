"""Shows a product comparison: a plain text report for people, CSV tables and one JSON file per product.

The JSON file is what the AI step will read. It holds the numbers worked out in compare.py
and the evidence rows with their IDs, so every reason can be traced to file, sheet and row.
"""

from __future__ import annotations

import json
from dataclasses import fields, is_dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

from pce.clean import SOURCE_COLUMNS, source_cells, write_csv
from pce.compare import Evidence, ItemChange, ProductComparison, SupplierChange
from pce.readers.common import Source

# The parts of a change: (field, words for the product line, short word for the item lines)
PARTS = [("price_effect", "supplier prices", "price"), ("exchange_effect", "exchange rates", "rate"),
         ("quantity_effect", "quantities", "qty"), ("other_effect", "new, removed or re-sourced items", "other"),
         ("rounding", "rounding", "rounding")]
ALWAYS_SHOWN = {"price_effect", "exchange_effect", "rounding"}


def signed(value: Decimal | None, suffix: str = "") -> str:
    return "" if value is None else f"{value:+}{suffix}"


def quoted(text: str | None) -> str:
    """Supplier text in quotes, with anything odd escaped, so it can't mess up the report."""
    return json.dumps(text, ensure_ascii=False) if text else "(blank)"


def count_of(n: int, word: str, words: str) -> str:
    return f"{n} {word if n == 1 else words}"


def _date(day: date) -> str:
    return f"{day:%d.%m.%Y}"


# ---------- Text report ----------

def text_report(c: ProductComparison) -> str:
    lines: list[str] = []
    add = lines.append
    add(f"{c.product} {c.description}")
    add(f"Material cost {c.old_total} MYR on {_date(c.old_date)} (last year's BOM)  ->  "
        f"{c.new_total} MYR on {_date(c.new_date)} (SAP)")
    add(f"Change {signed(c.change)} MYR ({signed(c.change_pct, '%')}), made of: " + ", ".join(
        f"{label} {signed(c.total(part))}" for part, label, _ in PARTS if c.total(part) or part in ALWAYS_SHOWN))
    if c.new_product_cost is not None:
        add(f"With last year's labour ({c.labour_rate:.0%}) and overhead ({c.overhead_rate:.0%}) rates, the product "
            f"cost goes from {c.old_product_cost} to about {c.new_product_cost} MYR.")

    up = sorted((i for i in c.items if i.change > 0), key=lambda i: i.change, reverse=True)
    down = sorted((i for i in c.items if i.change < 0), key=lambda i: i.change)
    same = [i for i in c.items if i.change == 0]
    add("")
    add(f"{count_of(len(up), 'item', 'items')} went up, {len(down)} went down, {len(same)} did not change.")
    for title, group in (("Up", up), ("Down", down)):
        if group:
            add("")
            add(f"{title} (share = part of the product's change):")
            for item in group:
                lines.extend(_item_lines(item))

    if c.rates:
        add("")
        add("Exchange rates (MYR for 1 unit): " + ", ".join(
            f"{r.currency} {r.old_rate} -> {r.new_rate}" for r in c.rates))

    quotes = [(item, s, e) for item in c.items for s in item.suppliers for e in s.upcoming
              if e.no_reply_yet or e.change_pct]  # quotes that change the price, or have no reply yet
    add("")
    add(f"Next: the quotes dated after {_date(c.new_date)} would change the material cost by "
        f"{signed(c.upcoming_effect)} MYR at today's exchange rates. "
        f"{count_of(c.quotes_waiting, 'quote has', 'quotes have')} no reply from the supplier yet.")
    for item, s, e in quotes:
        what = "no reply yet" if e.no_reply_yet else (
            f"{e.previous_price} -> {e.price} {e.currency} ({signed(e.change_pct, '%')}) {quoted(e.remark)}")
        add(f"  [{e.id}] {item.material} {s.vendor_name}, from {_date(e.effective)}: {what}")

    add("")
    add("Check: item changes add up to the product change: " + ("yes" if c.adds_up else "NO"))
    return "\n".join(lines)


def _item_lines(item: ItemChange) -> list[str]:
    split = "  ".join(f"{short} {signed(getattr(item, part))}"
                      for part, _, short in PARTS[:-1] if getattr(item, part))
    lines = [f"  {item.material} {item.description[:30]:30} {item.old_value:>9} -> {item.new_value:>9}  "
             f"{signed(item.change):>9}  share {signed(item.share_of_change, '%'):>7}  {split}"]
    for s in item.suppliers:
        lines.append("      " + _supplier_line(s))
        for e in s.evidence:
            if e.kind != "no change":
                lines.append("        " + _evidence_line(e))
    lines.extend(f"      Note: {note}" for note in item.notes)
    return lines


def _supplier_line(s: SupplierChange) -> str:
    if s.old is None or s.new is None:
        return f"{s.vendor_name}: {s.reason_status}"
    old, new = s.old, s.new
    change = ""
    if old.currency == new.currency and old.price:
        change = f" ({(new.price / new.per - old.price / old.per) / (old.price / old.per):+.1%})"
    return (f"{s.vendor_name}: {old.price} -> {new.price} {new.currency} per {new.per.normalize():f}{change}, "
            f"{s.reason_status}")


def _evidence_line(e: Evidence) -> str:
    text = (f"[{e.id}] {_date(e.effective)} {e.kind}: {e.previous_price} -> {e.price} "
            f"({signed(e.change_pct, '%')}) {quoted(e.remark)}")
    if e.uncertain:
        text += " (ends with '?')"
    text += f"  {e.source}"
    if e.sap_note:
        text += f"\n          SAP: {e.sap_note}"
    return text


# ---------- Files ----------

def plain(value: object) -> object:
    """Turn the comparison into JSON-ready values. Money stays exact: Decimals are written as text."""
    if isinstance(value, Source):
        return {"file": value.file, "sheet": value.sheet, "row": value.row}
    if is_dataclass(value):
        return {f.name: plain(getattr(value, f.name)) for f in fields(value)}
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, date):
        return value.isoformat()
    return value


def product_json(c: ProductComparison) -> dict:
    data = plain(c)
    data["totals"] = {part: str(c.total(part)) for part, _, _ in PARTS}
    data["adds_up"] = c.adds_up
    return data


def write_comparison_files(comparisons: list[ProductComparison], out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for c in comparisons:
        path = out_dir / f"{c.product}.json"
        path.write_text(json.dumps(product_json(c), indent=2, ensure_ascii=False), encoding="utf-8")
        written.append(path)

    written.append(write_csv(
        out_dir / "products.csv",
        ["product", "description", "old_date", "new_date", "old_material_cost", "new_material_cost", "change",
         "change_pct"] + [part for part, _, _ in PARTS] + ["adds_up", "old_product_cost", "new_product_cost_estimate",
                                                        "upcoming_effect", "quotes_waiting"],
        [[c.product, c.description, c.old_date, c.new_date, c.old_total, c.new_total, c.change, c.change_pct]
         + [c.total(part) for part, _, _ in PARTS]
         + [c.adds_up, c.old_product_cost, c.new_product_cost, c.upcoming_effect, c.quotes_waiting]
         for c in comparisons]))

    written.append(write_csv(
        out_dir / "items.csv",
        ["product", "material", "description", "status", "old_qty", "new_qty", "old_unit_cost", "new_unit_cost",
         "old_value", "new_value", "change", "share_of_change_pct"] + [part for part, _, _ in PARTS]
        + ["suppliers", "notes", "old_file", "old_sheet", "old_row", "new_file", "new_sheet", "new_row"],
        [[c.product, i.material, i.description, i.status, i.old_qty, i.new_qty, i.old_unit_cost, i.new_unit_cost,
          i.old_value, i.new_value, i.change, i.share_of_change] + [getattr(i, part) for part, _, _ in PARTS]
         + ["; ".join(_supplier_line(s) for s in i.suppliers), " ".join(i.notes)]
         + source_cells(i.old_source) + source_cells(i.new_source)
         for c in comparisons for i in c.items]))

    written.append(write_csv(
        out_dir / "evidence.csv",
        ["product", "id", "material", "vendor", "supplier_as_written", "kind", "effective", "previous_price", "price",
         "currency", "per", "change_pct", "remark", "remark_status", "uncertain", "no_reply_yet", "sap_note"]
        + SOURCE_COLUMNS,
        [[c.product, e.id, e.material, e.vendor, e.supplier_as_written, e.kind, e.effective, e.previous_price,
          e.price, e.currency, e.per, e.change_pct, e.remark, e.remark_status, e.uncertain, e.no_reply_yet,
          e.sap_note] + source_cells(e.source)
         for c in comparisons for i in c.items for s in i.suppliers for e in s.evidence + s.upcoming]))
    return written
