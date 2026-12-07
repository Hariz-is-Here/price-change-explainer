"""Supplier name matching and the file safety checks."""

import zipfile

import pytest

from make_files import write_master_list
from pce.matching import SupplierMatcher, normalise
from pce.safety import check_file, is_excel_temp_file

VENDORS = {
    "100001": "MAJU TRADING SDN BHD",
    "100002": "PERKASA INDUSTRIES SDN BHD",
    "100011": "SHENZHEN BRIGHT PLASTICS CO LTD",
    "100012": "SHENZHEN BRIGHT METALS CO LTD",
    "100013": "GUANGZHOU PEARL COMPONENTS LTD",
}


def test_normalise_drops_case_punctuation_and_legal_endings():
    assert normalise("Perkasa Industries Sdn. Bhd.") == "PERKASA INDUSTRIES"
    assert normalise("  maju   trading sdn bhd ") == "MAJU TRADING"


@pytest.mark.parametrize("written, vendor, method", [
    ("MAJU TRADING SDN BHD", "100001", "same name"),
    ("Perkasa Industries Sdn. Bhd.", "100002", "same name"),
    ("Guangzhou Pearl", "100013", "short name"),
    ("Perkasa Industires", "100002", "close spelling"),  # typo
    ("Penang Precision Parts", None, "no match"),  # not in SAP: reported, never guessed
    ("Shenzhen Bright", None, "no match"),  # could be either Shenzhen Bright: too close to call
])
def test_supplier_matching(written, vendor, method):
    match = SupplierMatcher(VENDORS).match(written)
    assert (match.vendor, match.method) == (vendor, method)


def test_real_workbook_is_accepted(tmp_path):
    assert check_file(write_master_list(tmp_path)) is None


def test_wrong_type_empty_and_binary_files_are_refused(tmp_path):
    program = tmp_path / "PriceList_1.exe"
    program.write_bytes(b"MZ")
    empty = tmp_path / "empty.csv"
    empty.write_bytes(b"")
    binary = tmp_path / "SAP_EXPORT_BOM.csv"
    binary.write_bytes(b"Product;\x00\x01")
    renamed = tmp_path / "PriceList_2.xlsx"
    renamed.write_text("this is not a workbook")
    assert "not accepted" in check_file(program)
    assert "empty" in check_file(empty)
    assert "not a text file" in check_file(binary)
    assert "not a real .xlsx" in check_file(renamed)


def test_workbook_with_macros_is_refused(tmp_path):
    path = tmp_path / "PriceList_3.xlsx"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("xl/vbaProject.bin", b"macro code")
    assert "macros" in check_file(path)


def test_zip_bomb_is_refused(tmp_path):
    path = tmp_path / "PriceList_4.xlsx"
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("xl/worksheets/sheet1.xml", b"0" * (5 * 1024 * 1024))  # 5 MB of zeros packs very small
    assert "suspicious" in check_file(path)


def test_excel_lock_files_are_skipped(tmp_path):
    assert is_excel_temp_file(tmp_path / "~$PriceList_100005.xlsx")
    assert not is_excel_temp_file(tmp_path / "PriceList_100005.xlsx")
