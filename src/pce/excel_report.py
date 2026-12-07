"""The Excel download for one product, so procurement can pass the answer on.

Four sheets: a summary (with the AI's words when there is a saved answer), the items, every supplier
remark behind the changes with its file, sheet and row, and the quotes for next year. All numbers come
from the comparison, never from the AI.

Supplier text is untrusted. openpyxl would save text starting with = as a formula, which Excel runs
when the file is opened, so every such cell is switched back to plain text before saving.
"""

from __future__ import annotations

from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.worksheet.worksheet import Worksheet

from pce.compare import Evidence, ProductComparison
from pce.report import PARTS

REMARK_COLUMNS = ["ID", "Item", "Supplier", "Supplier as written", "Date", "Price before", "Price after",
                  "Currency", "Change (%)", "Remark", "Reason status", "AI flag", "File", "Sheet", "Row"]


def product_workbook(c: ProductComparison, saved: dict | None, view: dict) -> bytes:
    wb = Workbook()
    _summary(wb.active, c, saved)
    _items(wb.create_sheet("Items"), view)
    _remarks(wb.create_sheet("Reasons"), [e for item in view["changed"] for s in item.suppliers for e in s.evidence],
             view, this_year=True)
    _remarks(wb.create_sheet("Next year"), view["upcoming"], view, this_year=False)
    for ws in wb.worksheets:
        _text_stays_text(ws)
    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def _summary(ws: Worksheet, c: ProductComparison, saved: dict | None) -> None:
    ws.title = "Summary"
    ws.append(["Product", c.product, c.description])
    ws.append(["Last year (MYR)", c.old_total, f"old product BOM, {c.old_date:%d.%m.%Y}", str(c.old_source or "")])
    ws.append(["This year (MYR)", c.new_total, f"SAP costing, {c.new_date:%d.%m.%Y}", str(c.new_source)])
    ws.append(["Change (MYR)", c.change])
    ws.append(["Change (%)", c.change_pct])
    for part, label, _ in PARTS:
        ws.append([f"From {label} (MYR)", c.total(part)])
    ws.append([])
    if saved is None:
        ws.append(["AI answer", "Not asked yet. The numbers and the suppliers' own remarks are complete without it."])
    else:
        answer = saved["answer"]
        ws.append(["AI answer", answer["summary"]])
        ws.append(["Answered by", saved.get("model"), saved.get("asked_at")])
        for theme in answer["themes"]:
            ws.append(["Theme", theme["title"], theme["explanation"], ", ".join(theme["evidence_ids"])])
        ws.append(["Next year", answer["outlook"]["explanation"]])
    for row in ws.iter_rows(min_col=1, max_col=1):
        row[0].font = Font(bold=True)
    _widths(ws, [22, 18, 70, 50])
    for row in ws.iter_rows(min_col=3, max_col=3):
        row[0].alignment = Alignment(wrap_text=True, vertical="top")


def _items(ws: Worksheet, view: dict) -> None:
    ws.append(["Item", "Description", "Status", "Last year (MYR)", "This year (MYR)", "Change (MYR)",
               "Share of change (%)"] + [f"{label} (MYR)" for _, label, _ in PARTS] +
              ["AI explanation", "Last year source", "This year source"])
    for item in view["changed"] + view["same"]:
        ws.append([item.material, item.description, item.status, item.old_value, item.new_value, item.change,
                   item.share_of_change] + [getattr(item, part) for part, _, _ in PARTS] +
                  [view["words"].get(item.material, ""), str(item.old_source or ""), str(item.new_source or "")])
    _header(ws, [10, 30, 9, 14, 14, 13, 12, 13, 13, 11, 13, 10, 60, 50, 50])


def _remarks(ws: Worksheet, rows: list[Evidence], view: dict, this_year: bool) -> None:
    """One row per price list row. This year's rows carry the supplier's reason status; next year's
    quotes only say whether a remark was written."""
    ws.append(REMARK_COLUMNS)
    for e in rows:
        flag = view["flags"].get(e.id)
        status = view["supplier_status"].get((e.material, e.vendor), "") if this_year else e.remark_status
        ws.append([e.id, e.material, e.vendor, e.supplier_as_written, e.effective, e.previous_price, e.price,
                   e.currency, e.change_pct, e.remark or "(blank, no reason recorded)", status,
                   f"{flag['problem']}: {flag['note']}" if flag else "", e.source.file, e.source.sheet, e.source.row])
    for row in ws.iter_rows(min_row=2, min_col=5, max_col=5):
        row[0].number_format = "dd.mm.yyyy"
    _header(ws, [6, 9, 9, 32, 11, 12, 12, 9, 11, 45, 18, 40, 45, 14, 6])


def _header(ws: Worksheet, widths: list[int]) -> None:
    for cell in ws[1]:
        cell.font = Font(bold=True)
    ws.freeze_panes = "A2"
    _widths(ws, widths)


def _widths(ws: Worksheet, widths: list[int]) -> None:
    for column, width in zip("ABCDEFGHIJKLMNOP", widths):
        ws.column_dimensions[column].width = width


def _text_stays_text(ws: Worksheet) -> None:
    for row in ws.iter_rows():
        for cell in row:
            if cell.data_type == "f":
                cell.data_type = "s"
