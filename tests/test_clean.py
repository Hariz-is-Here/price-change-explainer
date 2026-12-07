"""The whole clean step on the tiny made-up data set (see make_files.py)."""

import csv
import hashlib
from datetime import date
from decimal import Decimal

from make_files import add_row, set_cell
from pce.clean import _cell, load, write_clean_files
from pce.cli import main


def checks(data):
    return {issue.check for issue in data.issues}


def fingerprint(folder):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.rglob("*") if p.is_file()}


def test_everything_is_read_and_every_unit_cost_rebuilds(source_folders):
    data = load(*source_folders)
    assert [f.status for f in data.files] == ["read"] * 9
    assert (len(data.bom), len(data.costed), len(data.conditions)) == (2, 2, 4)
    assert (len(data.vendors), len(data.materials), len(data.fx_rates)) == (2, 3, 2)
    assert list(data.old_boms) == ["200001"] and len(data.price_entries) == 8
    assert data.costing_date == date(2026, 12, 1)
    assert all(check.matches for check in data.unit_cost_checks) and len(data.unit_cost_checks) == 2
    # The only finding: a supplier in a price list that is not in SAP's vendor list.
    assert checks(data) == {"unmatched_supplier"}


def test_source_files_are_never_changed(source_folders, tmp_path):
    before = [fingerprint(folder) for folder in source_folders]
    write_clean_files(load(*source_folders), tmp_path / "out")
    assert [fingerprint(folder) for folder in source_folders] == before


def test_clean_tables_point_back_to_the_source(source_folders, tmp_path):
    written = write_clean_files(load(*source_folders), tmp_path / "out")
    assert len(written) == 15
    with (tmp_path / "out" / "price_history.csv").open(encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    resin = next(r for r in rows if r["remark"] == "Resin price up")
    assert (resin["vendor"], resin["source_file"], resin["source_sheet"], resin["source_row"]) == (
        "100002", "PriceList_100005_SEAL_RING.xlsx", "Sheet1", "6")


def test_text_that_excel_would_run_as_a_formula_is_made_harmless():
    assert _cell("=HYPERLINK(\"http://example.com\")") == "'=HYPERLINK(\"http://example.com\")"
    assert _cell("@SUM(A1)") == "'@SUM(A1)"
    assert _cell("Volume discount") == "Volume discount"
    assert _cell(Decimal("-0.035")) == "-0.035"  # numbers are not touched


def test_price_list_and_sap_disagree_on_the_same_date(source_folders):
    _, company = source_folders
    set_cell(company / "price_lists" / "PriceList_100005_SEAL_RING.xlsx", "D6", 0.1866)  # SAP has 0.17
    data = load(*source_folders)
    assert {"sap_price_differs", "sap_price_used"} <= checks(data)


def test_price_change_that_sap_never_got(source_folders):
    _, company = source_folders
    add_row(company / "price_lists" / "PriceList_100005_SEAL_RING.xlsx",
            [date(2026, 7, 1), "Shenzhen Bright", "USD", 0.1850, "freight up"])  # SAP stays at 0.17
    data = load(*source_folders)
    assert "change_not_in_sap" in checks(data)


def test_a_bad_file_is_reported_and_the_rest_still_runs(source_folders):
    _, company = source_folders
    (company / "price_lists" / "PriceList_100099_BROKEN.xlsx").write_text("not a workbook")
    data = load(*source_folders)
    assert "file_refused" in checks(data)
    assert all(check.matches for check in data.unit_cost_checks)


def test_missing_export_file(source_folders):
    exports, _ = source_folders
    (exports / "SE16_TCURR.txt").unlink()
    data = load(*source_folders)
    assert {"file_missing", "no_fx_rate"} <= checks(data)


def test_clean_command(source_folders, tmp_path, capsys):
    exports, company = source_folders
    code = main(["clean", "--exports", str(exports), "--company", str(company), "--out", str(tmp_path / "out")])
    assert code == 0
    assert "2 of 2 match SAP" in capsys.readouterr().out
    assert (tmp_path / "out" / "data_quality.csv").exists()
