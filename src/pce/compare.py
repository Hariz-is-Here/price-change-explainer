"""Compares this year's SAP costing with last year's costing sheet, product by product.

Every number here is worked out in code. The AI never calculates anything. For each item:

    change = value in SAP's costed BOM now  minus  extended cost in last year's BOM

and the change is split into parts that always add up to it exactly:

    price      suppliers changed their price (worked out at last year's exchange rates)
    exchange   the rate moved, so the same foreign price costs more or less in MYR
    quantity   the BOM quantity changed
    other      the item is new or gone, or its list of suppliers changed
    rounding   both files round each line to 4 decimals; this small part keeps the sum exact

The item changes add up exactly to the change in the product's material cost.

Each item also gets its evidence: its suppliers' price list rows dated between the two
costings (with the remark exactly as written), the quotes dated after SAP's costing (the
2027 prices), and every place where SAP and the price list disagree. Each piece of
evidence has an ID (E1, E2, ...) and points back to its file, sheet and row.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from itertools import count

from pce.clean import CleanData
from pce.costing import HOME_CURRENCY, SupplierCost, UnitCostCheck, fx_rate, fx_rate_row, price_on, sap_disagreement
from pce.readers.common import Source
from pce.readers.old_bom import OldBom, OldBomItem, OldSupplierPrice
from pce.readers.price_lists import PriceEntry
from pce.readers.sap_reports import CostedLine, PriceCondition


def round_to(value: Decimal, places: str) -> Decimal:
    return value.quantize(Decimal(places), rounding=ROUND_HALF_UP)


def percent(part: Decimal, whole: Decimal | None, places: str = "0.1") -> Decimal | None:
    return round_to(part / whole * 100, places) if whole else None


def remark_status(remark: str | None) -> str:
    """'blank' when nothing was written, or only a placeholder like '-' or '?'. Otherwise 'written'.

    Whether a written remark is a real reason or too vague ('price up', 'see email') is not
    decided here. That needs reading, and the AI's answer is checked against these rows.
    """
    return "written" if remark and re.search(r"[A-Za-z0-9]", remark) else "blank"


@dataclass(frozen=True)
class Evidence:
    """One price list row that helps explain an item, and where it came from.

    id is E1, E2, ... and unique within one product. kind is "price change", "no change",
    "first price", "no reply yet", or "upcoming" for a row dated after SAP's costing (the 2027 prices).
    change_pct is per piece, against the supplier's previous confirmed price.
    The remark is kept exactly as written, only trimmed. It is supplier text, so it is data and never
    an instruction. remark_status is "written" or "blank", and uncertain means it ends with '?'.
    no_reply_yet means a yellow row or no price: the supplier has not confirmed.
    sap_note says where SAP disagrees with this row.
    """

    id: str
    kind: str
    material: str
    vendor: str
    supplier_as_written: str
    effective: date
    price: Decimal | None
    currency: str
    per: Decimal
    previous_price: Decimal | None
    change_pct: Decimal | None
    remark: str | None
    remark_status: str
    uncertain: bool
    no_reply_yet: bool
    sap_note: str | None
    source: Source


@dataclass(frozen=True)
class SupplierChange:
    """One supplier of one item: last year's price, the price SAP uses now, and the rows in between.

    old is the row in last year's BOM (None for a new supplier). new is the price SAP costs with now
    (None when the supplier was dropped). price_effect and exchange_effect are the MYR this supplier
    adds to the item's change, as its share of the average.
    reason_status is "no change", "reason given", "some reasons missing", "no reason recorded",
    "unexplained" (the price moved but the price list has no row for it), "added" or "dropped".
    evidence holds the price list rows between the two costing dates, upcoming the rows after SAP's
    costing date. upcoming_effect is the MYR change on the item if the latest confirmed quote applies,
    at today's rate.
    """

    vendor: str
    vendor_name: str
    old: OldSupplierPrice | None
    new: SupplierCost | None
    old_rate: Decimal | None
    new_rate: Decimal | None
    price_effect: Decimal
    exchange_effect: Decimal
    reason_status: str
    evidence: tuple[Evidence, ...]
    upcoming: tuple[Evidence, ...]
    upcoming_effect: Decimal | None


@dataclass
class ItemChange:
    """One item of the product, last year against now.

    status is "up", "down", "same", "new item" or "removed". old_value is 0 for a new item and
    new_value is 0 for an item that is gone. old_source is the item's row in last year's BOM,
    new_source the line in SAP's costed BOM. share_of_change is the item's % of the product's change.
    """

    material: str
    description: str
    status: str
    old_qty: Decimal | None
    new_qty: Decimal | None
    old_unit_cost: Decimal | None
    new_unit_cost: Decimal | None
    old_value: Decimal
    new_value: Decimal
    change: Decimal
    price_effect: Decimal
    exchange_effect: Decimal
    quantity_effect: Decimal
    other_effect: Decimal
    rounding: Decimal
    suppliers: list[SupplierChange]
    notes: list[str]
    old_source: Source | None
    new_source: Source | None
    share_of_change: Decimal | None = None

    @property
    def parts_add_up(self) -> bool:
        parts = self.price_effect + self.exchange_effect + self.quantity_effect + self.other_effect + self.rounding
        return parts == self.change


@dataclass(frozen=True)
class RateChange:
    """One currency's rate last year and now. The old rate comes from last year's BOM (its FX sheet,
    or TCURR when the sheet has no rate). The new one is the TCURR line SAP used."""

    currency: str
    old_rate: Decimal | None
    old_source: Source | None
    new_rate: Decimal | None
    new_source: Source | None


@dataclass
class ProductComparison:
    """One product: last year's BOM against SAP's costing now.

    old_total is TOTAL MATERIAL COST in last year's BOM, new_total the material cost in SAP's costed BOM.
    labour_rate and overhead_rate are shares of material cost in last year's BOM (0.08 = 8%).
    new_product_cost is an estimate: this year's material cost with last year's labour and overhead rates.
    upcoming_effect is the MYR change if every confirmed 2027 quote applies, at today's exchange rates.
    quotes_waiting counts the 2027 rows where the supplier has not replied yet.
    """

    product: str
    description: str
    old_date: date
    new_date: date
    old_total: Decimal
    new_total: Decimal
    change: Decimal
    change_pct: Decimal | None
    items: list[ItemChange]
    rates: list[RateChange]
    labour_rate: Decimal | None
    overhead_rate: Decimal | None
    old_product_cost: Decimal | None
    new_product_cost: Decimal | None
    upcoming_effect: Decimal
    quotes_waiting: int
    old_source: Source | None
    new_source: Source

    def total(self, part: str) -> Decimal:
        """Sum of one part over the items, for example total('price_effect')."""
        return sum((getattr(item, part) for item in self.items), Decimal(0))

    @property
    def adds_up(self) -> bool:
        """The item changes add up exactly to the product change, and each item's parts to its change."""
        return self.total("change") == self.change and all(item.parts_add_up for item in self.items)


def compare_products(data: CleanData, products: list[str] | None = None) -> tuple[list[ProductComparison], list[str]]:
    """Compare the given products (all of them when None). Returns the results and the products left out."""
    wanted = products
    if wanted is None:
        wanted = sorted({line.product for line in data.costed} | set(data.old_boms))
    results, skipped = [], []
    for product in wanted:
        result = compare_product(data, product)
        if result is None:
            skipped.append(product)
        else:
            results.append(result)
    return results, skipped


def compare_product(data: CleanData, product: str) -> ProductComparison | None:
    """None when the product cannot be compared (no old BOM, not in SAP, or a total is missing)."""
    bom = data.old_boms.get(product)
    if (bom is None or bom.total_material is None or bom.costing_date is None
            or data.costing_date is None or product not in data.sap_totals):
        return None
    return _ProductBuilder(data, bom).build()


def _by_material(rows: list) -> dict[str, list]:
    """Group BOM lines by item, keeping the order of the file. An item listed twice is added up."""
    grouped: dict[str, list] = {}
    for row in rows:
        grouped.setdefault(row.material, []).append(row)
    return grouped


class _ProductBuilder:
    def __init__(self, data: CleanData, bom: OldBom):
        self.data = data
        self.bom = bom
        self.product = bom.product
        self.old_day: date = bom.costing_date
        self.new_day: date = data.costing_date
        self.ids = count(1)

    def build(self) -> ProductComparison:
        data, bom = self.data, self.bom
        lines = [line for line in data.costed if line.product == self.product]
        checks = {c.material: c for c in data.unit_cost_checks if c.product == self.product}
        olds, news = _by_material(bom.items), _by_material(lines)
        order = list(news) + [m for m in olds if m not in news]
        items = [self.item(m, olds.get(m, []), news.get(m, []), checks.get(m)) for m in order]

        new_total, _, new_source = data.sap_totals[self.product]
        change = new_total - bom.total_material
        for item in items:
            item.share_of_change = percent(item.change, change)

        labour = overhead = old_cost = new_cost = None
        if bom.labour is not None and bom.overhead is not None and bom.total_material:
            labour, overhead = bom.labour / bom.total_material, bom.overhead / bom.total_material
            old_cost = bom.total_product
            new_cost = round_to(new_total * (1 + labour + overhead), "0.0001")

        suppliers = [s for item in items for s in item.suppliers]
        currencies = sorted({p.currency for s in suppliers for p in (s.old, s.new) if p} - {HOME_CURRENCY})
        upcoming = [s.upcoming_effect for s in suppliers if s.upcoming_effect is not None]
        return ProductComparison(
            product=self.product,
            description=bom.description or (lines[0].product_description if lines else ""),
            old_date=self.old_day,
            new_date=self.new_day,
            old_total=bom.total_material,
            new_total=new_total,
            change=change,
            change_pct=percent(change, bom.total_material, "0.01"),
            items=items,
            rates=[self.rate_change(c) for c in currencies],
            labour_rate=labour,
            overhead_rate=overhead,
            old_product_cost=old_cost,
            new_product_cost=new_cost,
            upcoming_effect=round_to(sum(upcoming, Decimal(0)), "0.0001"),
            quotes_waiting=sum(e.no_reply_yet for s in suppliers for e in s.upcoming),
            old_source=bom.total_source,
            new_source=new_source,
        )

    def item(self, material: str, olds: list[OldBomItem], news: list[CostedLine],
             check: UnitCostCheck | None) -> ItemChange:
        old, new = (olds[0] if olds else None), (news[0] if news else None)
        old_qty = sum((i.qty for i in olds), Decimal(0)) if olds else None
        new_qty = sum((line.qty for line in news), Decimal(0)) if news else None
        old_value = sum((i.ext_cost for i in olds), Decimal(0))
        new_value = sum((line.value for line in news), Decimal(0))
        change = new_value - old_value
        notes: list[str] = []

        old_suppliers = {self.vendor_key(s): s for s in old.suppliers} if old else {}
        new_suppliers = {c.vendor: c for c in check.suppliers} if check else {}
        currencies = {s.currency for s in old_suppliers.values()} | {c.currency for c in new_suppliers.values()}
        rates_known = all(self.old_rate(currency) is not None for currency in currencies)
        split = bool(old and new and old_suppliers and set(old_suppliers) == set(new_suppliers) and rates_known)

        suppliers = []
        for vendor in sorted(set(old_suppliers) | set(new_suppliers)):
            supplier = self.supplier(material, vendor, old_suppliers.get(vendor), new_suppliers.get(vendor),
                                     new_qty, len(new_suppliers), split, notes)
            suppliers.append(supplier)

        price = exchange = quantity = other = Decimal(0)
        if old is None:
            other = change
            notes.append("Not in last year's BOM, so its whole value is new.")
        elif new is None:
            other = change
            notes.append("No longer in SAP's BOM, so last year's value is gone.")
        else:
            quantity = (new_qty - old_qty) * old.unit_cost
            if split:
                price = sum((s.price_effect for s in suppliers), Decimal(0))
                exchange = sum((s.exchange_effect for s in suppliers), Decimal(0))
            else:
                other = new_qty * (new.unit_cost - old.unit_cost)
                notes.append("The suppliers are not the same as last year, so the change is not split "
                             "into price and exchange rate.")
        parts = [round_to(p, "0.0001") for p in (price, exchange, quantity, other)]
        if change > 0:
            status = "up"
        elif change < 0:
            status = "down"
        else:
            status = "same"
        return ItemChange(
            material=material,
            description=new.material_description if new else old.description,
            status="new item" if old is None else "removed" if new is None else status,
            old_qty=old_qty, new_qty=new_qty,
            old_unit_cost=old.unit_cost if old else None,
            new_unit_cost=new.unit_cost if new else None,
            old_value=old_value, new_value=new_value, change=change,
            price_effect=parts[0], exchange_effect=parts[1], quantity_effect=parts[2], other_effect=parts[3],
            rounding=change - sum(parts),
            suppliers=suppliers, notes=notes,
            old_source=old.source if old else None,
            new_source=new.source if new else None,
        )

    def vendor_key(self, supplier: OldSupplierPrice) -> str:
        """SAP vendor number of an old BOM supplier. An unmatched name keeps its own key, so it never
        counts as the same supplier as anyone in SAP."""
        return self.data.vendor_of(supplier.supplier_raw) or f"? {supplier.supplier_raw}"

    def old_rate(self, currency: str) -> Decimal | None:
        """Last year's rate: from the old BOM's FX sheet, or TCURR on the old costing date."""
        if currency == HOME_CURRENCY:
            return Decimal(1)
        if currency in self.bom.fx:
            return self.bom.fx[currency][0]
        return fx_rate(self.data.fx_rates, currency, self.old_day)

    def rate_change(self, currency: str) -> RateChange:
        old_source = self.bom.fx[currency][2] if currency in self.bom.fx else None
        if old_source is None and (row := fx_rate_row(self.data.fx_rates, currency, self.old_day)):
            old_source = row.source
        new_row = fx_rate_row(self.data.fx_rates, currency, self.new_day)
        return RateChange(currency, self.old_rate(currency), old_source,
                          new_row.rate if new_row else None, new_row.source if new_row else None)

    def supplier(self, material: str, vendor: str, old: OldSupplierPrice | None, new: SupplierCost | None,
                 qty: Decimal | None, n_suppliers: int, split: bool, notes: list[str]) -> SupplierChange:
        data = self.data
        name = data.vendors[vendor].name if vendor in data.vendors else (old.supplier_raw if old else vendor)
        price_effect = exchange_effect = Decimal(0)
        if split and old and new:
            share = qty / n_suppliers
            old_myr = old.price / old.per * self.old_rate(old.currency)
            new_at_old_rate = new.price / new.per * self.old_rate(new.currency)
            price_effect = round_to((new_at_old_rate - old_myr) * share, "0.000001")
            exchange_effect = round_to((new.myr_per_unit - new_at_old_rate) * share, "0.000001")

        entries = data.entries_by_key.get((material, vendor), [])
        evidence, upcoming = self.evidence(entries, data.sap_prices(material, vendor))

        if old is None:
            status = "added"
        elif new is None:
            status = "dropped"
        elif old.currency == new.currency and old.price / old.per == new.price / new.per:
            status = "no change"
        else:
            written = [e.remark_status == "written" for e in evidence if e.kind in ("price change", "first price")]
            if not written:
                status = "unexplained"
            elif all(written):
                status = "reason given"
            elif any(written):
                status = "some reasons missing"
            else:
                status = "no reason recorded"

        if new is not None and not new.from_price_list:
            latest = price_on(entries, self.new_day)
            if latest is None:
                notes.append(f"{name}: the price list has no confirmed price, so SAP's rounded price "
                             f"{new.price} {new.currency} is used.")
            else:
                notes.append(f"{name}: SAP costs {new.price} {new.currency}, but the price list says {latest.price} "
                             f"{latest.currency} from {latest.effective:%d.%m.%Y} ({latest.source}). "
                             f"The figures here follow SAP, so SAP's cost may need checking.")

        upcoming_effect = None
        confirmed = [e for e in upcoming if not e.no_reply_yet]
        if confirmed and new is not None and qty:
            latest = max(confirmed, key=lambda e: e.effective)
            rate = fx_rate(data.fx_rates, latest.currency, self.new_day)
            if rate is not None:
                upcoming_effect = (latest.price / latest.per * rate - new.myr_per_unit) * qty / n_suppliers

        return SupplierChange(
            vendor=vendor, vendor_name=name, old=old, new=new,
            old_rate=self.old_rate(old.currency) if old else None,
            new_rate=new.rate if new else None,
            price_effect=price_effect, exchange_effect=exchange_effect, reason_status=status,
            evidence=evidence, upcoming=upcoming, upcoming_effect=upcoming_effect,
        )

    def evidence(self, entries: list[PriceEntry],
                 conditions: list[PriceCondition]) -> tuple[tuple[Evidence, ...], tuple[Evidence, ...]]:
        """The supplier's rows between the two costings, and the rows after SAP's costing date."""
        default_per = conditions[-1].per if conditions else Decimal(1)
        between, upcoming = [], []
        previous: tuple[PriceEntry, Decimal] | None = None
        for entry in entries:
            per = entry.per or default_per
            if self.old_day < entry.effective <= self.new_day:
                between.append(self.one_evidence(entry, per, previous, conditions, after=False))
            elif entry.effective > self.new_day:
                upcoming.append(self.one_evidence(entry, per, previous, conditions, after=True))
            if not entry.pending:
                previous = (entry, per)
        return tuple(between), tuple(upcoming)

    def one_evidence(self, entry: PriceEntry, per: Decimal, previous: tuple[PriceEntry, Decimal] | None,
                     conditions: list[PriceCondition], after: bool) -> Evidence:
        before, before_per = previous if previous else (None, None)
        change = None
        if entry.price is not None and before is not None and before.currency == entry.currency:
            change = percent(entry.price / per - before.price / before_per, before.price / before_per)

        if after:
            kind = "upcoming"
        elif entry.pending:
            kind = "no reply yet"
        elif before is None:
            kind = "first price"
        elif entry.currency == before.currency and entry.price / per == before.price / before_per:
            kind = "no change"
        else:
            kind = "price change"

        sap_note = None
        if conditions and not after and not entry.pending:
            found = sap_disagreement(entry, conditions)
            if found and found[1] is None:
                sap_note = "SAP has no price from this supplier on this date."
            elif found and found[0] == "sap_price_differs":
                c = found[1]
                sap_note = f"SAP changed the price on this date too, but to {c.price} {c.currency} per {c.per}."
            elif found:
                c = found[1]
                sap_note = (f"SAP never got this change. It kept {c.price} {c.currency} per {c.per} "
                            f"from {c.valid_from:%d.%m.%Y}.")

        return Evidence(
            id=f"E{next(self.ids)}", kind=kind, material=entry.material,
            vendor=self.data.vendor_of(entry.supplier_raw) or "", supplier_as_written=entry.supplier_raw,
            effective=entry.effective, price=entry.price, currency=entry.currency or "", per=per,
            previous_price=before.price if before else None, change_pct=change,
            remark=entry.remark, remark_status=remark_status(entry.remark),
            uncertain=bool(entry.remark and entry.remark.rstrip().endswith("?") and remark_status(entry.remark) == "written"),
            no_reply_yet=entry.pending, sap_note=sap_note, source=entry.source,
        )
