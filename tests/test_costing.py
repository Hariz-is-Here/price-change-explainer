"""How SAP's unit cost is rebuilt: newest confirmed price, rounding allowance, exchange rate, average."""

from datetime import date
from decimal import Decimal as D

from pce.costing import agrees_with_sap, check_unit_costs, fx_rate, price_on, supplier_costs
from pce.readers.common import Source
from pce.readers.price_lists import PriceEntry
from pce.readers.sap_reports import CostedLine, PriceCondition
from pce.readers.se16 import FxRate

DAY = date(2026, 12, 1)
HERE = Source("test", "", 1)
RATES = [FxRate("USD", "MYR", date(2025, 12, 1), D("4.5"), HERE), FxRate("USD", "MYR", date(2026, 10, 1), D("4.4"), HERE)]


def entry(price, effective=date(2026, 1, 1), currency="USD", per=None, yellow=False):
    return PriceEntry("100005", "Shenzhen Bright", None, effective, currency, per, None,
                      None if price is None else D(price), None, None, None, yellow, "test", HERE)


def condition(vendor, price, currency="USD", per=1, valid_from=date(2026, 1, 1)):
    return PriceCondition(vendor, "", "100005", "", D(price), currency, D(per), "EA", valid_from,
                          date(9999, 12, 31), None, HERE)


def test_fx_rate_is_the_newest_on_or_before_the_day():
    assert fx_rate(RATES, "USD", DAY) == D("4.4")
    assert fx_rate(RATES, "USD", date(2026, 9, 30)) == D("4.5")
    assert fx_rate(RATES, "USD", date(2025, 1, 1)) is None
    assert fx_rate(RATES, "MYR", DAY) == 1


def test_price_on_skips_future_and_unconfirmed_rows():
    rows = [entry("0.16", date(2025, 1, 1)), entry("0.17", date(2026, 1, 1)),
            entry(None, date(2026, 6, 1)), entry("0.19", date(2026, 7, 1), yellow=True),
            entry("0.20", date(2027, 1, 1))]
    assert price_on(rows, DAY).price == D("0.17")
    assert price_on(rows, date(2024, 12, 31)) is None


def test_agrees_with_sap_allows_for_two_decimal_rounding():
    assert agrees_with_sap(entry("0.1688"), condition("2", "0.17"))
    assert not agrees_with_sap(entry("2.64"), condition("2", "2.46"))  # swapped digits
    assert not agrees_with_sap(entry("0.17", currency="EUR"), condition("2", "0.17"))
    # 'per 1000' in SAP, no price unit in the price list: same unit is assumed
    assert agrees_with_sap(entry("82.137", currency="MYR"), condition("1", "82.14", "MYR", per=1000))


def test_exact_price_list_price_is_used_when_it_agrees_with_sap():
    issues = []
    [cost] = supplier_costs("100005", DAY, [condition("2", "0.17")], {("100005", "2"): [entry("0.1688")]},
                            RATES, issues)
    assert (cost.price, cost.from_price_list, cost.myr_per_unit) == (D("0.1688"), True, D("0.1688") * D("4.4"))
    assert issues == []


def test_sap_price_is_used_when_the_price_list_disagrees():
    issues = []
    [cost] = supplier_costs("100005", DAY, [condition("2", "2.46")], {("100005", "2"): [entry("2.64")]},
                            RATES, issues)
    assert (cost.price, cost.from_price_list) == (D("2.46"), False)
    assert [i.check for i in issues] == ["sap_price_used"]


def test_no_price_list_row_falls_back_to_sap_with_a_warning():
    issues = []
    [cost] = supplier_costs("100005", DAY, [condition("2", "0.17")], {}, RATES, issues)
    assert cost.price == D("0.17")
    assert [i.check for i in issues] == ["no_price_list_price"]


def test_unit_cost_is_the_simple_average_of_the_sap_suppliers():
    conditions = [condition("1", "0.70", "MYR"), condition("2", "0.17"),
                  condition("3", "9.99", valid_from=date(2027, 1, 1))]  # not valid yet, so not counted
    entries = {("100005", "1"): [entry("0.7012", currency="MYR")], ("100005", "2"): [entry("0.1688")]}
    line = CostedLine("200001", "", "0010", "100005", "", D(1), "EA", D("0.72196"), D("0.7220"), "MYR", HERE)
    [check], issues = check_unit_costs([line], DAY, conditions, entries, RATES)
    assert check.rebuilt_unit_cost == (D("0.7012") + D("0.1688") * D("4.4")) / 2
    assert check.matches and issues == []
