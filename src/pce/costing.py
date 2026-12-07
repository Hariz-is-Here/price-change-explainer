"""How SAP costs a BOM line, and checks that SAP's numbers can be rebuilt from the files.

SAP's rule (found by testing it, and written at the bottom of the old BOM sheets):
the unit cost of an item is the simple average of every supplier's price valid on the
costing date, each converted to MYR at the newest exchange rate on or before that date.

SAP decides which suppliers count (its price conditions). But the price conditions export
rounds prices to 2 decimals, so the exact prices come from the item manager's price lists.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from pce.readers.common import Issue, Source
from pce.readers.price_lists import PriceEntry
from pce.readers.sap_reports import CostedLine, PriceCondition
from pce.readers.se16 import FxRate

HOME_CURRENCY = "MYR"
SAP_ROUNDING = Decimal("0.005")  # the price conditions export shows 2 decimals
UNIT_TOLERANCE = Decimal("0.000006")  # SAP shows unit costs with 5 decimals

EntriesByKey = dict[tuple[str, str], list[PriceEntry]]  # (item, SAP vendor) -> price list rows


def fx_rate_row(rates: list[FxRate], currency: str, day: date) -> FxRate | None:
    """The TCURR row SAP uses for a currency on a day: the newest one on or before the day."""
    usable = [r for r in rates
              if r.from_currency == currency and r.to_currency == HOME_CURRENCY and r.valid_from <= day]
    return max(usable, key=lambda r: r.valid_from, default=None)


def fx_rate(rates: list[FxRate], currency: str, day: date) -> Decimal | None:
    """MYR for 1 unit of the currency on a day."""
    if currency == HOME_CURRENCY:
        return Decimal(1)
    row = fx_rate_row(rates, currency, day)
    return row.rate if row else None


def price_on(entries: list[PriceEntry], day: date) -> PriceEntry | None:
    """A supplier's confirmed price on a day: the newest row dated on or before it that is not pending."""
    usable = [e for e in entries if e.effective <= day and not e.pending]
    return max(usable, key=lambda e: e.effective, default=None)


def agrees_with_sap(entry: PriceEntry, condition: PriceCondition) -> bool:
    """True when the price list price is SAP's price, allowing for SAP's 2-decimal rounding.

    Compared per single piece, because one may be 'per 1000' and the other has no price unit.
    """
    if entry.price is None or (entry.currency and entry.currency != condition.currency):
        return False
    per = entry.per or condition.per
    return abs(entry.price / per - condition.price / condition.per) <= SAP_ROUNDING / condition.per


def sap_disagreement(entry: PriceEntry, conditions: list[PriceCondition]) -> tuple[str, PriceCondition | None] | None:
    """How SAP differs from one price list row on the row's date. None when they agree.

    conditions: SAP's prices for the same item and vendor. The answer is one of
      ("no_sap_price_on_date", None)   SAP has no price for that date
      ("sap_price_differs", c)         SAP changed the price on the same date, but to another price
      ("change_not_in_sap", c)         SAP never got this change and kept its older price c
    """
    condition = next((c for c in conditions if c.valid_on(entry.effective)), None)
    if condition is None:
        return "no_sap_price_on_date", None
    if agrees_with_sap(entry, condition):
        return None
    if condition.valid_from == entry.effective:
        return "sap_price_differs", condition
    return "change_not_in_sap", condition


@dataclass(frozen=True)
class SupplierCost:
    vendor: str
    price: Decimal
    currency: str
    per: Decimal
    rate: Decimal
    myr_per_unit: Decimal
    from_price_list: bool  # False when only SAP's rounded price was available
    source: Source  # the price list row (or SAP line) the price came from


def supplier_costs(material: str, day: date, conditions: list[PriceCondition], entries: EntriesByKey,
                   rates: list[FxRate], issues: list[Issue]) -> list[SupplierCost]:
    """Each SAP supplier's exact price for one item on one day, converted to MYR."""
    costs = []
    for condition in conditions:
        if condition.material != material or not condition.valid_on(day):
            continue
        entry = price_on(entries.get((material, condition.vendor), []), day)
        if entry is None:
            issues.append(Issue(
                "warning", "no_price_list_price",
                f"item {material}, vendor {condition.vendor}: no confirmed price in the price list on {day}; "
                f"SAP's rounded price {condition.price} used", condition.source))
            price, currency, per, source, exact = condition.price, condition.currency, condition.per, condition.source, False
        elif agrees_with_sap(entry, condition):
            # Same price, only more decimals: use the exact one from the price list.
            price, currency, per, source, exact = (entry.price, entry.currency or condition.currency,
                                                   entry.per or condition.per, entry.source, True)
        else:
            # The price list and SAP disagree. SAP costed the BOM with its own price, so that is the one
            # that explains SAP's cost. The disagreement itself is reported by the history check in clean.py.
            issues.append(Issue(
                "info", "sap_price_used",
                f"item {material}, vendor {condition.vendor}: SAP's {condition.price} {condition.currency} used for "
                f"costing; the price list says {entry.price} {entry.currency}", condition.source))
            price, currency, per, source, exact = condition.price, condition.currency, condition.per, condition.source, False
        rate = fx_rate(rates, currency, day)
        if rate is None:
            issues.append(Issue("error", "no_fx_rate", f"no {currency} exchange rate on or before {day}", source))
            continue
        costs.append(SupplierCost(condition.vendor, price, currency, per, rate, price / per * rate, exact, source))
    return costs


@dataclass(frozen=True)
class UnitCostCheck:
    product: str
    material: str
    sap_unit_cost: Decimal
    rebuilt_unit_cost: Decimal | None
    suppliers: tuple[SupplierCost, ...]
    source: Source  # the SAP costed BOM line

    @property
    def matches(self) -> bool:
        return (self.rebuilt_unit_cost is not None
                and abs(self.rebuilt_unit_cost - self.sap_unit_cost) <= UNIT_TOLERANCE)


def check_unit_costs(costed: list[CostedLine], day: date, conditions: list[PriceCondition],
                     entries: EntriesByKey, rates: list[FxRate]) -> tuple[list[UnitCostCheck], list[Issue]]:
    """Rebuild every SAP unit cost from the files. A mismatch means something was read wrong."""
    issues: list[Issue] = []
    by_material: dict[str, list[SupplierCost]] = {}
    checks = []
    for line in costed:
        if line.material not in by_material:
            by_material[line.material] = supplier_costs(line.material, day, conditions, entries, rates, issues)
        costs = by_material[line.material]
        rebuilt = sum((c.myr_per_unit for c in costs), Decimal(0)) / len(costs) if costs else None
        check = UnitCostCheck(line.product, line.material, line.unit_cost, rebuilt, tuple(costs), line.source)
        checks.append(check)
        if not costs:
            issues.append(Issue("error", "no_sap_supplier",
                                f"item {line.material}: no SAP supplier price valid on {day}", line.source))
        elif not check.matches:
            issues.append(Issue(
                "warning", "unit_cost_not_rebuilt",
                f"product {line.product}, item {line.material}: SAP unit cost {line.unit_cost}, "
                f"rebuilt from the files {rebuilt:.5f}", line.source))
    return checks, issues
