"""Checks that a file is safe to open before any reader touches it.

The real files are small (under 100 KB). Limits are generous for real data but stop
files that are the wrong type, far too big, or built to attack the reader.
Formulas are handled in the readers: they are never run.

An .xlsx is a zip file, so its unpacked size is checked too. A compression ratio over 100 is far
beyond any real spreadsheet and typical of a 'zip bomb'. openpyxl uses defusedxml when it is
installed (that is why it is in pyproject.toml), so a booby-trapped file can't attack the XML parser.
"""

from __future__ import annotations

import zipfile
from pathlib import Path

ALLOWED_TYPES = {".csv", ".txt", ".xlsx"}
MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_UNZIPPED_BYTES = 100 * 1024 * 1024
MAX_COMPRESSION_RATIO = 100


def is_excel_temp_file(path: Path) -> bool:
    """Excel leaves '~$name.xlsx' lock files next to a workbook that is open. They are not data."""
    return path.name.startswith("~$")


def check_file(path: Path) -> str | None:
    """Return the reason the file is refused, or None when it is fine to read."""
    suffix = path.suffix.lower()
    if suffix not in ALLOWED_TYPES:
        return f"file type '{suffix or 'none'}' is not accepted (only .csv, .txt and .xlsx)"
    size = path.stat().st_size
    if size == 0:
        return "the file is empty"
    if size > MAX_FILE_BYTES:
        return f"the file is {size // (1024 * 1024)} MB, more than the 20 MB limit"

    if suffix == ".xlsx":
        if not zipfile.is_zipfile(path):
            return "not a real .xlsx file (it may be renamed or damaged)"
        with zipfile.ZipFile(path) as archive:
            parts = archive.infolist()
            if sum(p.file_size for p in parts) > MAX_UNZIPPED_BYTES:
                return "the workbook unpacks to more than 100 MB"
            for part in parts:
                if part.filename.lower().endswith("vbaproject.bin"):
                    return "the workbook contains macros"
                if part.file_size > 1024 * 1024 and part.compress_size and \
                        part.file_size / part.compress_size > MAX_COMPRESSION_RATIO:
                    return "the workbook is compressed in a suspicious way"
    else:
        with path.open("rb") as handle:
            if b"\x00" in handle.read(65536):
                return "not a text file"
    return None
