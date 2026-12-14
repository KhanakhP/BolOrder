"""Find active schemes and apply them. Types: buy_x_get_y, pct_off."""

from __future__ import annotations

from datetime import date


def scheme_applies(scheme, sku: str, category: str, tier: str, on: date) -> bool:
    target = scheme.applies_to
    hits = target == sku or target == f"category:{category}"
    in_dates = date.fromisoformat(scheme.valid_from) <= on <= date.fromisoformat(scheme.valid_to)
    return hits and in_dates and tier in scheme.tier_list


def apply_scheme(units: int, scheme_type: str, params: dict) -> tuple[int, float]:
    """Return (free_units, discount_pct) for `units` bought."""
    if scheme_type == "buy_x_get_y":
        buy, free = int(params["buy"]), int(params["free"])
        return (units // buy) * free, 0.0
    if scheme_type == "pct_off":
        return 0, float(params["pct"])
    raise ValueError(f"unknown scheme type {scheme_type!r}")


def best_scheme(schemes, sku: str, category: str, tier: str, units: int, unit_rate: float,
                on: date):
    """Pick the scheme worth the most money to the retailer; None if nothing applies."""
    best, best_value = None, 0.0
    for s in schemes:
        if not scheme_applies(s, sku, category, tier, on):
            continue
        free, pct = apply_scheme(units, s.type, s.params_dict)
        value = free * unit_rate + units * unit_rate * pct / 100
        if value > best_value:
            best, best_value = s, value
    return best
