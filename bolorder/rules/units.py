"""Convert a spoken quantity and unit into sellable units (packets, bars, bottles)."""

from __future__ import annotations

import csv
from functools import lru_cache
from pathlib import Path

CANONICAL = {"unit", "case", "dozen", "strip", "kg"}
EXTRA_SPOKEN = {  # English and common spellings, on top of data/units.csv
    "units": "unit", "pcs": "unit", "piece": "unit", "pieces": "unit", "nang": "unit",
    "packets": "unit", "pkt": "unit", "dabbe": "unit", "bottle": "unit", "bottles": "unit",
    "cases": "case", "carton": "case", "cartons": "case", "boxes": "case", "peti": "case",
    "petiyan": "case", "dozen": "dozen", "darjan": "dozen", "kg": "kg", "kilo": "kg",
    "kgs": "kg", "kilogram": "kg", "ladi": "strip", "strips": "strip",
    # Devanagari and Gujarati unit words after transliteration
    "pet": "case", "petii": "case", "dazan": "dozen", "darjana": "dozen", "darjn": "dozen",
    "paiket": "unit", "paket": "unit", "pekat": "unit", "pakit": "unit", "dabb": "unit",
    "dabbo": "unit", "dabba": "unit", "nag": "unit", "boks": "case", "baks": "case",
    "ladii": "strip", "lad": "strip", "dajhan": "dozen", "peket": "unit", "namg": "unit",
    # typos and speech-to-text variants of "peti" seen in live tests
    "pati": "case", "petti": "case", "pete": "case", "pethe": "case", "peten": "case",
    "petem": "case",
}


class UnitError(ValueError):
    pass


@lru_cache(maxsize=4)
def _spoken_map(units_csv: str) -> dict[str, str]:
    mapping = dict(EXTRA_SPOKEN)
    path = Path(units_csv)
    if path.exists():
        with open(path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                mapping[row["spoken"].strip().lower()] = row["canonical"].strip()
    for c in CANONICAL:
        mapping[c] = c
    return mapping


def canonical_unit(spoken: str | None, units_csv: str = "data/units.csv") -> str | None:
    """'peti' -> 'case'; None or unknown words -> None."""
    if not spoken:
        return None
    mapping = _spoken_map(units_csv)
    word = spoken.strip().lower()
    if word in mapping:
        return mapping[word]
    from bolorder.matching.normalize import to_latin

    latin = to_latin(word).strip()   # "पेटी" / "પેટી" -> "peti"
    return mapping.get(latin)


def to_units(qty: float, unit: str, case_qty: int, pack_size: float, pack_unit: str,
             strip_qty: int | None = None) -> int:
    """Sellable units for a quantity in a canonical unit. Raises UnitError when impossible."""
    if qty <= 0:
        raise UnitError("quantity must be positive")
    if unit == "unit":
        units = qty
    elif unit == "case":
        units = qty * case_qty
    elif unit == "dozen":
        units = qty * 12
    elif unit == "strip":
        if not strip_qty:
            raise UnitError("this product is not sold in strips")
        units = qty * strip_qty
    elif unit == "kg":
        grams = {"g": 1, "kg": 1000, "ml": 1, "l": 1000}.get(pack_unit)
        if grams is None:
            raise UnitError(f"cannot convert kg to packs of {pack_unit}")
        units = qty * 1000 / (pack_size * grams)
    else:
        raise UnitError(f"unknown unit {unit!r}")
    if abs(units - round(units)) > 1e-6:
        raise UnitError(f"{qty} {unit} is not a whole number of packs")
    return int(round(units))
