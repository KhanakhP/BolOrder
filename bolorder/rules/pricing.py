"""Tier pricing and line quotes. Rates in products.csv are tier C (base) rates, GST included."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date

from bolorder.rules.schemes import apply_scheme, best_scheme

# Mock business rule: better tiers get a small discount on the base rate.
TIER_DISCOUNT = {"A": 0.03, "B": 0.015, "C": 0.0}


@dataclass
class LineQuote:
    sku: str
    units: int
    unit_rate: float
    free_units: int
    discount_pct: float
    scheme_id: str | None
    line_total: float

    def as_dict(self) -> dict:
        return asdict(self)


def tier_rate(rate: float, tier: str) -> float:
    if tier not in TIER_DISCOUNT:
        raise ValueError(f"unknown price tier {tier!r}")
    return round(rate * (1 - TIER_DISCOUNT[tier]), 2)


def quote_line(product, units: int, tier: str, schemes, on: date) -> LineQuote:
    rate = tier_rate(product.rate, tier)
    scheme = best_scheme(schemes, product.sku, product.category, tier, units, rate, on)
    free, pct = apply_scheme(units, scheme.type, scheme.params_dict) if scheme else (0, 0.0)
    total = round(units * rate * (1 - pct / 100), 2)
    return LineQuote(product.sku, units, rate, free, pct,
                     scheme.scheme_id if scheme else None, total)
