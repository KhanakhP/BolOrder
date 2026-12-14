"""Fixed column lists for the data CSVs and a header checker (working code, tested)."""

from __future__ import annotations

import csv
from pathlib import Path

CANONICAL_UNITS = {"unit", "case", "dozen", "strip", "kg"}

COLUMNS: dict[str, list[str]] = {
    "products.csv": [
        "sku", "brand", "product", "variant", "pack_size", "pack_unit", "case_qty", "strip_qty",
        "mrp", "rate", "gst_pct", "category", "aliases",
    ],
    "retailers.csv": [
        "retailer_id", "shop_name", "owner_name", "telegram_user_id", "area", "language",
        "price_tier", "credit_limit", "outstanding", "usual_order_day",
    ],
    "stock.csv": ["sku", "on_hand_units", "reserved_units", "next_restock_date"],
    "schemes.csv": ["scheme_id", "applies_to", "type", "params", "valid_from", "valid_to", "tiers"],
    "units.csv": ["spoken", "canonical", "note"],
    "orders.csv": ["order_id", "retailer_id", "created_at", "status", "total"],
    "order_lines.csv": ["order_id", "sku", "units", "unit_rate", "free_units", "discount_pct",
                        "line_total"],
}


def check_data_dir(data_dir: str | Path) -> list[str]:
    """Return a list of problems; empty means every file exists with the right header."""
    data_dir = Path(data_dir)
    problems: list[str] = []
    for name, expected in COLUMNS.items():
        path = data_dir / name
        if not path.exists():
            problems.append(f"missing {name}")
            continue
        with open(path, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            if reader.fieldnames != expected:
                problems.append(f"{name}: expected {expected}, got {reader.fieldnames}")
                continue
            if name == "units.csv":
                for i, row in enumerate(reader, start=2):
                    if row["canonical"] not in CANONICAL_UNITS:
                        problems.append(f"units.csv row {i}: unknown unit {row['canonical']!r}")
    return problems
