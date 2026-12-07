"""Readers for the SAP list downloads and the SE16 tables."""

from datetime import date
from decimal import Decimal

from make_files import SAP_BOM, SAP_COSTED_BOM, SAP_PRICE_CONDITIONS, SE16_LFA1, SE16_TCURR, write_text
from pce.readers.sap_reports import read_bom, read_costed_bom, read_price_conditions
from pce.readers.se16 import inverted_date, read_fx_rates, read_vendors


def checks(issues):
    return {issue.check for issue in issues}


def test_bom_every_line_is_accounted_for(tmp_path):
    bom = read_bom(write_text(tmp_path / "SAP_EXPORT_BOM.csv", SAP_BOM))
    assert [(line.product, line.material, line.qty) for line in bom.lines] == [
        ("200001", "100005", Decimal(1)), ("200001", "100006", Decimal(2))]
    assert bom.report.issues == []
    counts = bom.report.line_counts
    assert sum(counts.values()) == len(SAP_BOM.splitlines())
    assert counts["data"] == 2 and counts["subtotal"] == 1 and counts["grand total"] == 1


def test_bom_page_break_repeats_the_header(tmp_path):
    page_break = ("\n;;;;;;;\nBill of Material Listing - Material/Plant;;;;;;;\n"
                  "Run date: 01.12.2026  08:15:42   Page 2;;;;;;;\n"
                  "Product;Product description;Item;Component;Component description;Qty;UoM;Valid from\n"
                  "-------;-------------------;----;---------;---------------------;---;---;----------")
    lines = SAP_BOM.splitlines()
    text = "\n".join(lines[:7]) + page_break + "\n" + "\n".join(lines[7:]) + "\n"
    bom = read_bom(write_text(tmp_path / "SAP_EXPORT_BOM.csv", text))
    assert len(bom.lines) == 2
    assert bom.report.line_counts["repeated header"] == 1
    assert bom.report.issues == []


def test_bom_wrong_subtotal_and_grand_total_are_errors(tmp_path):
    text = SAP_BOM.replace("Components for 000000000000200001:;2", "Components for 000000000000200001:;3")
    text = text.replace("Total lines;2", "Total lines;5")
    bom = read_bom(write_text(tmp_path / "SAP_EXPORT_BOM.csv", text))
    assert checks(bom.report.issues) == {"subtotal_mismatch", "grand_total_mismatch"}


def test_bom_broken_row_is_reported_not_skipped_quietly(tmp_path):
    text = SAP_BOM.replace(";2,000;EA;01.01.2024", ";2,000;EA")  # one field missing
    bom = read_bom(write_text(tmp_path / "SAP_EXPORT_BOM.csv", text))
    assert len(bom.lines) == 1
    assert "malformed_row" in checks(bom.report.issues)
    assert bom.report.line_counts["unused"] == 1


def test_costed_bom_reads_costing_date_and_totals(tmp_path):
    costed = read_costed_bom(write_text(tmp_path / "SAP_EXPORT_COSTED_BOM.csv", SAP_COSTED_BOM))
    assert costed.costing_date == date(2026, 12, 1)
    assert costed.lines[0].unit_cost == Decimal("0.72196")
    assert costed.totals["200001"][:2] == (Decimal("2.9132"), "MYR")
    assert costed.report.issues == []


def test_costed_bom_total_that_does_not_add_up(tmp_path):
    text = SAP_COSTED_BOM.replace(";;;;2,9132;MYR", ";;;;3,9132;MYR")
    costed = read_costed_bom(write_text(tmp_path / "SAP_EXPORT_COSTED_BOM.csv", text))
    assert checks(costed.report.issues) == {"total_mismatch"}


def test_price_conditions(tmp_path):
    result = read_price_conditions(write_text(tmp_path / "SAP_EXPORT_PRICE_CONDITIONS.csv", SAP_PRICE_CONDITIONS))
    assert result.report.issues == []
    first, *_, last = result.conditions
    assert (first.vendor, first.material, first.price, first.per) == ("100001", "100005", Decimal("0.70"), 1)
    assert first.change_pct is None and last.change_pct == Decimal("4.71")
    assert last.valid_on(date(2026, 12, 1)) and not last.valid_on(date(2025, 12, 31))


def test_price_conditions_overlap_is_reported(tmp_path):
    text = SAP_PRICE_CONDITIONS.replace("01.01.2025;31.12.2025", "01.01.2025;30.06.2026")
    result = read_price_conditions(write_text(tmp_path / "SAP_EXPORT_PRICE_CONDITIONS.csv", text))
    assert checks(result.report.issues) == {"overlapping_prices"}


def test_inverted_tcurr_date():
    assert inverted_date("79738998") == date(2026, 10, 1)
    assert inverted_date("79748798") == date(2025, 12, 1)


def test_fx_rates_use_the_factors(tmp_path):
    text = SE16_TCURR.replace("selected:   2", "selected:   3") + "M\tJPY\tMYR\t79738998\t3.1\t100\t1\n"
    rates, table = read_fx_rates(write_text(tmp_path / "SE16_TCURR.txt", text))
    assert table.issues == []
    assert [(r.from_currency, r.valid_from, r.rate) for r in rates] == [
        ("USD", date(2026, 10, 1), Decimal("4.4")),
        ("USD", date(2025, 12, 1), Decimal("4.5")),
        ("JPY", date(2026, 10, 1), Decimal("0.031")),  # 100 JPY = 3.1 MYR
    ]


def test_se16_count_must_match(tmp_path):
    vendors, table = read_vendors(write_text(tmp_path / "SE16_LFA1.txt", SE16_LFA1.replace("selected:   2", "selected:   3")))
    assert [v.vendor for v in vendors] == ["100001", "100002"]
    assert checks(table.issues) == {"count_mismatch"}
