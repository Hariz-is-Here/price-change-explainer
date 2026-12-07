"""Helpers for reading the company's Excel files with openpyxl.

Formulas are never run: a formula cell is reported and its value ignored.
Cell colours are read because they carry meaning (yellow = no reply yet).
"""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal

from openpyxl.worksheet.worksheet import Worksheet

from pce.readers.common import Issue, Source

_PLAIN = (str, int, float, Decimal, datetime, date)


def norm(text: object) -> str:
    """Header text reduced to lowercase letters, digits and '%': 'Unit Cost (avg)' -> 'unitcostavg'."""
    return re.sub(r"[^a-z0-9%]", "", str(text).lower())


def _merged_values(ws: Worksheet) -> dict[tuple[int, int], object]:
    """For cells inside a merged block, the value shown on screen is the top-left cell's value."""
    values: dict[tuple[int, int], object] = {}
    for block in ws.merged_cells.ranges:
        top_left = ws.cell(block.min_row, block.min_col).value
        for row in range(block.min_row, block.max_row + 1):
            for col in range(block.min_col, block.max_col + 1):
                if (row, col) != (block.min_row, block.min_col):
                    values[(row, col)] = top_left
    return values


def _is_yellowish(rgb: str) -> bool:
    red, green, blue = int(rgb[0:2], 16), int(rgb[2:4], 16), int(rgb[4:6], 16)
    return red >= 0xE0 and green >= 0xC0 and blue <= 0xD8 and red - blue >= 0x20


class SheetReader:
    """Reads cell values from one sheet safely and collects the issues it finds."""

    def __init__(self, ws: Worksheet, file_name: str, use_merged: bool):
        self.ws = ws
        self.file = file_name
        self.merged = _merged_values(ws) if use_merged else {}
        self.issues: list[Issue] = []

    def source(self, row: int) -> Source:
        return Source(self.file, self.ws.title, row)

    def value(self, row: int, col: int) -> object:
        cell = self.ws.cell(row, col)
        value = cell.value
        if value is None and (row, col) in self.merged:
            value = self.merged[(row, col)]
        if cell.data_type == "f":
            self.issues.append(Issue(
                "warning", "formula_ignored",
                f"cell {cell.coordinate} holds a formula; it is not run and the cell is treated as empty",
                self.source(row)))
            return None
        if value is not None and (isinstance(value, bool) or not isinstance(value, _PLAIN)):
            self.issues.append(Issue(
                "warning", "odd_cell", f"cell {cell.coordinate} has unexpected content; treated as empty",
                self.source(row)))
            return None
        return value

    def row_is_empty(self, row: int) -> bool:
        return all(self.value(row, col) is None for col in range(1, self.ws.max_column + 1))

    def row_is_yellow(self, row: int) -> bool:
        for col in range(1, self.ws.max_column + 1):
            fill = self.ws.cell(row, col).fill
            color = fill.fgColor if fill is not None and fill.fill_type else None
            if color is not None and color.type == "rgb" and isinstance(color.rgb, str) and _is_yellowish(color.rgb[-6:]):
                return True
        return False

    def row_is_hidden(self, row: int) -> bool:
        dimension = self.ws.row_dimensions.get(row)
        return bool(dimension is not None and dimension.hidden)

    def find_header(self, synonyms: dict[str, str], minimum: int, last_row: int = 25) -> tuple[int, dict[str, int]] | None:
        """Find the header row: the first row where at least `minimum` cells are known column names.

        Returns (row number, {field name: column number}).
        """
        for row in range(1, min(self.ws.max_row, last_row) + 1):
            columns: dict[str, int] = {}
            for col in range(1, self.ws.max_column + 1):
                value = self.ws.cell(row, col).value
                if isinstance(value, str) and norm(value) in synonyms:
                    columns.setdefault(synonyms[norm(value)], col)
            if len(columns) >= minimum:
                return row, columns
        return None
