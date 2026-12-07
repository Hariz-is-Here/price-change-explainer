"""The small value parsers in readers/common.py."""

from datetime import date, datetime
from decimal import Decimal

import pytest

from pce.readers.common import (
    parse_excel_date,
    parse_per,
    parse_price,
    parse_sap_date,
    parse_sap_number,
    read_text,
    strip_zeros,
    to_decimal,
)


@pytest.mark.parametrize("text, expected", [
    ("0,72196", Decimal("0.72196")),
    ("3,45-", Decimal("-3.45")),  # SAP puts the minus at the end
    ("1.234,50", Decimal("1234.50")),  # dot for thousands
    ("1.000", Decimal("1000")),  # 'per 1.000' in the price conditions
    ("  ", None),
])
def test_sap_number(text, expected):
    assert parse_sap_number(text) == expected


def test_sap_number_rejects_text():
    with pytest.raises(ValueError):
        parse_sap_number("abc")


def test_sap_date_keeps_the_no_end_date():
    assert parse_sap_date("01.12.2026") == date(2026, 12, 1)
    assert parse_sap_date("31.12.9999") == date(9999, 12, 31)


@pytest.mark.parametrize("code, expected", [
    ("000000000000100005", "100005"),
    ("0000100001", "100001"),
    (100005.0, "100005"),  # a number cell in Excel
    ("0000", "0"),
])
def test_strip_zeros(code, expected):
    assert strip_zeros(code) == expected


@pytest.mark.parametrize("value, expected", [
    (datetime(2026, 1, 1, 0, 0), date(2026, 1, 1)),
    ("01-Oct-25", date(2025, 10, 1)),
    ("01-Jan-2025", date(2025, 1, 1)),
    ("01/02/2026", date(2026, 2, 1)),  # day first, as in Malaysia
    ("01.07.2026", date(2026, 7, 1)),
    (46023, date(2026, 1, 1)),  # a date cell that lost its format
    ("", None),
    (None, None),
])
def test_excel_date(value, expected):
    assert parse_excel_date(value) == expected


def test_excel_date_rejects_other_text():
    with pytest.raises(ValueError):
        parse_excel_date("next month")


def test_to_decimal_keeps_the_digits_as_shown():
    assert to_decimal(0.1117) == Decimal("0.1117")  # not 0.11169999999...
    assert to_decimal("1,234.5") == Decimal("1234.5")
    with pytest.raises(ValueError):
        to_decimal(True)


@pytest.mark.parametrize("value, expected", [
    (0.7012, (Decimal("0.7012"), None)),
    ("EUR 1.82", (Decimal("1.82"), "EUR")),
    ("usd 0.17", (Decimal("0.17"), "USD")),
    ("TBC", (None, None)),
    ("-", (None, None)),
    (None, (None, None)),
])
def test_price(value, expected):
    assert parse_price(value) == expected


@pytest.mark.parametrize("value, expected", [("pc", 1), ("EA", 1), ("1000", 1000), (100, 100), (None, None)])
def test_price_unit(value, expected):
    assert parse_per(value) == expected


def test_price_unit_rejects_other_text():
    with pytest.raises(ValueError):
        parse_per("box")


def test_read_text_accepts_windows_text_and_refuses_binary(tmp_path):
    windows = tmp_path / "a.txt"
    windows.write_bytes("Caf\xe9".encode("cp1252"))
    assert read_text(windows) == "Caf\xe9"

    binary = tmp_path / "b.txt"
    binary.write_bytes(b"abc\x00def")
    with pytest.raises(ValueError):
        read_text(binary)
