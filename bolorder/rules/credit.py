"""Credit checks."""

from __future__ import annotations


def available_credit(limit: float, outstanding: float) -> float:
    return max(0.0, round(limit - outstanding, 2))


def exceeds_credit(order_total: float, limit: float, outstanding: float) -> bool:
    return order_total > available_credit(limit, outstanding)
