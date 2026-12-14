"""Re-check the scripted labels against the CSVs, without using the BolOrder code.

For each note: every sku exists; whether any line is short of stock; the order value
(base rate x units, an upper bound since tiers and schemes only lower it) against the
shop's available credit and 3x its average order. Flags labels that disagree with the data
and totals within 15% of a limit, where the label is fragile.

    python scripts/check_scripted_set.py eval/scripted
"""

from __future__ import annotations

import csv
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"


def rows(name: str) -> list[dict]:
    with open(DATA / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def main(label_dir: str) -> int:
    products = {p["sku"]: p for p in rows("products.csv")}
    stock = {s["sku"]: int(s["on_hand_units"]) - int(s["reserved_units"])
             for s in rows("stock.csv")}
    shops = {r["retailer_id"]: r for r in rows("retailers.csv")}
    totals = defaultdict(list)
    for o in rows("orders.csv"):
        totals[o["retailer_id"]].append(float(o["total"]))

    def units(line: dict) -> int:
        p = products[line["sku"]]
        q = line["qty"]
        return int({"unit": q, "case": q * int(p["case_qty"]), "dozen": q * 12,
                    "strip": q * int(p["strip_qty"] or 0)}[line["unit"]])

    problems = 0
    for path in sorted(Path(label_dir).glob("*.json")):
        lab = json.loads(path.read_text(encoding="utf-8"))
        exp, rid = lab["expected"], lab["retailer_id"]
        lines = exp.get("lines", [])
        bad = [ln["sku"] for ln in lines if ln["sku"] not in products]
        bad += [s for s in exp.get("candidate_skus", []) if s not in products]
        if bad:
            print(f"{lab['note_id']}: unknown skus {bad}")
            problems += 1
            continue
        short = [ln["sku"] for ln in lines if units(ln) > stock[ln["sku"]]]
        value = sum(units(ln) * float(products[ln["sku"]]["rate"]) for ln in lines)
        shop = shops[rid]
        avail = float(shop["credit_limit"]) - float(shop["outstanding"])
        big = 3 * statistics.mean(totals[rid])
        action = exp["action"]
        note = ""
        if action == "confirm":
            if short or value > avail or value > big:
                note = f"DISAGREES: short={short} value={value:.0f} avail={avail:.0f} 3x={big:.0f}"
            elif value > 0.85 * min(avail, big):
                note = f"fragile: value {value:.0f} near limit {min(avail, big):.0f}"
        elif action == "owner_approval":
            if short:
                note = f"DISAGREES: short stock {short} would be asked first"
            elif value * 0.97 <= min(avail, big):   # tier A discount can lower the value 3%
                note = f"DISAGREES: value {value:.0f} under limits {avail:.0f} / {big:.0f}"
            elif value * 0.97 < 1.15 * min(avail, big):
                note = f"fragile: value {value:.0f} near limit {min(avail, big):.0f}"
        elif exp.get("clarify_reason") == "short_stock" and not short:
            note = "DISAGREES: no line is short of stock"
        if note:
            problems += note.startswith("DISAGREES")
            print(f"{lab['note_id']} {action}: {note}")
    print(f"checked {len(list(Path(label_dir).glob('*.json')))} labels, {problems} disagree")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "eval/scripted"))
