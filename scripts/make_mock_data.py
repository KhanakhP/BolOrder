"""Generate a fictional distributor: products with seed aliases, retailers, stock, schemes,
8 weeks of order history and 3 scheme circular PDFs.

Usage: python scripts/make_mock_data.py [--today 2026-12-09] [--out data] [--seed 7]

All brands, shops and people are fictional. The seed aliases are Hinglish written in Latin
script from simple patterns (size words, price points, packet colours). Before you record
voice notes, have native Hindi and Gujarati speakers edit them and add the Gujarati forms
they actually use: the evaluation is only as real as these aliases.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
from datetime import date, timedelta
from pathlib import Path

# (category, sku prefix, spoken word, packaging word)
CATEGORIES = {
    "tea": ("TEA", "chai", "packet"),
    "biscuits": ("BIS", "biscuit", "packet"),
    "namkeen": ("NMK", "namkeen", "packet"),
    "soap": ("SOP", "sabun", "box"),
    "detergent": ("DET", "powder", "packet"),
    "oil": ("OIL", "tel", "dabba"),
    "spices": ("SPC", "masala", "packet"),
    "staples": ("STP", "", "bori"),
}

# brand -> (category, nickname, packet colour, [(product, code, variant, spoken words)], sizes)
# sizes: (pack_size, pack_unit, case_qty, mrp)
BRANDS = [
    ("Suraj Chai", "tea", "suraj", "laal", [
        ("Premium Dust", "PRM", "Kadak", "premium kadak"),
        ("Elaichi", "ELC", "", "elaichi"),
        ("Masala Chai", "MSL", "", "masala chai")],
     [(100, "g", 48, 30), (250, "g", 24, 70), (500, "g", 24, 140), (1000, "g", 12, 270)]),
    ("Pahadi Tea", "tea", "pahadi", "hara", [
        ("Gold Leaf", "GLD", "", "gold leaf"),
        ("Kadak Dust", "KDK", "Kadak", "kadak dust"),
        ("Green Tea", "GRN", "", "green tea")],
     [(100, "g", 48, 35), (250, "g", 24, 80), (500, "g", 24, 155), (1000, "g", 12, 300)]),
    ("Nimbus", "biscuits", "nimbus", "peela", [
        ("Marie", "MAR", "", "marie"),
        ("Glucose", "GLU", "", "glucose"),
        ("Cream Orange", "CRO", "", "orange cream"),
        ("Coconut", "CNT", "", "nariyal")],
     [(100, "g", 48, 10), (200, "g", 24, 20), (400, "g", 12, 40)]),
    ("Crispo", "biscuits", "crispo", "neela", [
        ("Marie Lite", "MRL", "", "marie lite"),
        ("Butter", "BTR", "", "butter"),
        ("Jeera", "JRA", "", "jeera"),
        ("Chocolate", "CHC", "", "chocolate")],
     [(100, "g", 48, 10), (200, "g", 24, 25), (400, "g", 12, 45)]),
    ("Chatpata", "namkeen", "chatpata", "kesari", [
        ("Bhujia", "BHJ", "", "bhujia"),
        ("Mixture", "MIX", "", "mixture"),
        ("Moong Dal", "MNG", "", "moong dal"),
        ("Aloo Sev", "ALS", "", "aloo sev"),
        ("Chana Dal", "CHD", "", "chana dal")],
     [(40, "g", 60, 10), (200, "g", 24, 50), (400, "g", 12, 95)]),
    ("Desi Swad", "namkeen", "desi swad", "laal", [
        ("Bhujia", "DBH", "", "bhujia"),
        ("Mixture", "DMX", "", "mixture"),
        ("Navratan", "NVR", "", "navratan"),
        ("Mathri", "MTH", "", "mathri")],
     [(40, "g", 60, 10), (200, "g", 24, 45), (400, "g", 12, 90)]),
    ("Neelam", "soap", "neelam", "hara", [
        ("Neem", "NEM", "", "neem"),
        ("Sandal", "SDL", "", "chandan"),
        ("Lime", "LIM", "", "nimbu"),
        ("Rose", "ROS", "", "gulab")],
     [(75, "g", 72, 20), (125, "g", 48, 35)]),
    ("Kesar Glow", "soap", "kesar", "peela", [
        ("Haldi", "HLD", "", "haldi"),
        ("Aloe", "ALO", "", "aloe"),
        ("Milk", "MLK", "", "doodh")],
     [(75, "g", 72, 25), (125, "g", 48, 40)]),
    ("Safedi", "detergent", "safedi", "neela", [
        ("Powder", "PWD", "", "safedi powder")],
     [(500, "g", 24, 45), (1000, "g", 12, 85), (2000, "g", 6, 160)]),
    ("Safedi", "detergent", "safedi", "neela", [
        ("Bar", "BAR", "", "safedi bar")],
     [(150, "g", 48, 10), (250, "g", 36, 18)]),
    ("Chamak", "detergent", "chamak", "laal", [
        ("Powder", "CPW", "", "chamak powder")],
     [(500, "g", 24, 50), (1000, "g", 12, 95), (4000, "g", 4, 360)]),
    ("Chamak", "detergent", "chamak", "laal", [
        ("Liquid", "CLQ", "", "chamak liquid")],
     [(500, "ml", 24, 99), (1000, "ml", 12, 189)]),
    ("Swarn", "oil", "swarn", "peela", [
        ("Groundnut Oil", "GNT", "", "singdana tel")],
     [(1000, "ml", 12, 210), (5000, "ml", 4, 1000), (15000, "ml", 1, 2900)]),
    ("Swarn", "oil", "swarn", "peela", [
        ("Kachi Ghani Mustard Oil", "MST", "", "sarson tel")],
     [(1000, "ml", 12, 190), (5000, "ml", 4, 900)]),
    ("Tilak", "oil", "tilak", "safed", [
        ("Cottonseed Oil", "CTS", "", "kapasiya tel")],
     [(1000, "ml", 12, 170), (5000, "ml", 4, 820), (15000, "ml", 1, 2400)]),
    ("Tilak", "oil", "tilak", "safed", [
        ("Sunflower Oil", "SUN", "", "sunflower tel")],
     [(1000, "ml", 12, 180), (5000, "ml", 4, 860)]),
    ("Masala Mahal", "spices", "mahal", "laal", [
        ("Haldi Powder", "HAL", "", "haldi"),
        ("Mirch Powder", "MRC", "", "laal mirch"),
        ("Dhaniya Powder", "DHN", "", "dhaniya"),
        ("Garam Masala", "GRM", "", "garam masala"),
        ("Jeera Powder", "JER", "", "jeera powder"),
        ("Chai Masala", "CMS", "", "chai masala")],
     [(50, "g", 96, 20), (100, "g", 48, 38), (200, "g", 24, 72), (500, "g", 12, 170)]),
    ("Rasoi Raja", "spices", "rasoi raja", "hara", [
        ("Haldi Powder", "RHL", "", "haldi"),
        ("Mirch Powder", "RMR", "", "laal mirch"),
        ("Dhaniya Powder", "RDN", "", "dhaniya"),
        ("Kitchen King", "KTK", "", "kitchen king")],
     [(50, "g", 96, 18), (100, "g", 48, 35), (200, "g", 24, 66)]),
    ("Khet Fresh", "staples", "khet", "safed", [
        ("Atta", "ATA", "", "atta")],
     [(1000, "g", 10, 55), (5000, "g", 4, 260), (10000, "g", 2, 500)]),
    ("Khet Fresh", "staples", "khet", "safed", [
        ("Besan", "BSN", "", "besan"),
        ("Sooji", "SJI", "", "sooji"),
        ("Poha", "PHA", "", "poha")],
     [(500, "g", 20, 50), (1000, "g", 10, 95)]),
    ("Khet Fresh", "staples", "khet", "safed", [
        ("Basmati Rice", "BSM", "", "basmati chawal")],
     [(1000, "g", 10, 120), (5000, "g", 4, 580)]),
]

SIZE_WORDS = {
    ("g", 100): "sau gram", ("g", 250): "paav kilo", ("g", 500): "aadha kilo",
    ("g", 1000): "ek kilo", ("g", 2000): "do kilo", ("g", 4000): "chaar kilo",
    ("g", 5000): "paanch kilo", ("g", 10000): "das kilo",
    ("ml", 500): "aadha litre", ("ml", 1000): "ek litre", ("ml", 5000): "paanch litre",
    ("ml", 15000): "pandrah litre dabba",
}
PRICE_WORDS = {10: "das", 18: "atharah", 20: "bees", 25: "pachees", 30: "tees"}


def size_token(size: int, unit: str) -> str:
    if unit == "g":
        return f"{size // 1000}kg" if size >= 1000 and size % 1000 == 0 else f"{size}g"
    return f"{size // 1000}l" if size >= 1000 and size % 1000 == 0 else f"{size}ml"


def aliases_for(brand, category, nick, colour, words, size, unit, mrp, sizes) -> list[str]:
    _, cat_word, pack_word = CATEGORIES[category]
    tok = size_token(size, unit)
    out = [f"{nick} {words}", f"{words} {tok}", f"{nick} {words} {tok}"]
    if (unit, size) in SIZE_WORDS:
        out.append(f"{words} {SIZE_WORDS[(unit, size)]}")
        out.append(f"{nick} {SIZE_WORDS[(unit, size)]}")
    if mrp in PRICE_WORDS:
        out += [f"{mrp} wala {words}", f"{PRICE_WORDS[mrp]} rupaye wala {words}"]
    if cat_word:
        out.append(f"{nick} wala {cat_word}")
        out.append(f"{colour} {pack_word} {cat_word}")
    if size == min(s[0] for s in sizes):
        out.append(f"chhota {words}")
    if size == max(s[0] for s in sizes):
        out.append(f"bada {words}")
    seen, unique = set(), []
    for a in out:
        a = " ".join(a.lower().split())
        if a not in seen:
            seen.add(a)
            unique.append(a)
    return unique


def make_products() -> list[dict]:
    rows = []
    for brand, category, nick, colour, items, sizes in BRANDS:
        prefix = CATEGORIES[category][0]
        for product, code, variant, words in items:
            for size, unit, case_qty, mrp in sizes:
                rows.append({
                    "sku": f"{prefix}-{code}-{size}",
                    "brand": brand, "product": product, "variant": variant,
                    "pack_size": size, "pack_unit": unit, "case_qty": case_qty,
                    "strip_qty": 12 if mrp <= 10 and category == "namkeen" else "",
                    "mrp": mrp, "rate": round(mrp * 0.88, 2),
                    "gst_pct": 5 if category in {"tea", "staples", "oil", "spices"} else 18,
                    "category": category,
                    "aliases": " | ".join(
                        aliases_for(brand, category, nick, colour, words, size, unit, mrp, sizes)
                    ),
                })
    return rows


FIRST = ["Ramesh", "Suresh", "Mahesh", "Kiran", "Hetal", "Nilesh", "Jignesh", "Pooja", "Anil",
         "Bhavna", "Dinesh", "Kalpesh", "Meena", "Paresh", "Rakesh", "Sejal", "Vipul", "Asha"]
LAST = ["Patel", "Shah", "Desai", "Mehta", "Joshi", "Sharma", "Gupta", "Verma", "Bhatt",
        "Trivedi", "Parikh", "Chauhan", "Rathod", "Solanki", "Agarwal"]
SHOP = ["General Store", "Kirana", "Provision Store", "Traders", "Mart", "Super Store"]
AREAS = ["Varachha", "Adajan", "Katargam", "Udhna", "Piplod", "Vesu", "Athwa", "Rander", "Pal",
         "Bhatar"]
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]


def make_retailers(rng: random.Random) -> list[dict]:
    langs = ["gu"] * 12 + ["hi"] * 12 + ["en"] * 6
    rng.shuffle(langs)
    rows = []
    for i in range(30):
        last = rng.choice(LAST)
        limit = rng.choice([20000, 30000, 50000, 75000, 100000])
        near_limit = i < 5
        outstanding = round(limit * (rng.uniform(0.9, 0.98) if near_limit
                                     else rng.uniform(0.0, 0.6)), -2)
        rows.append({
            "retailer_id": f"R-{i + 1:03d}",
            "shop_name": f"{last} {rng.choice(SHOP)}",
            "owner_name": f"{rng.choice(FIRST)} {last}",
            "telegram_user_id": "",
            "area": rng.choice(AREAS), "language": langs[i],
            "price_tier": rng.choice("AABBC"),
            "credit_limit": limit, "outstanding": outstanding,
            "usual_order_day": rng.choice(DAYS),
        })
    return rows


def make_stock(rng: random.Random, products: list[dict], today: date) -> list[dict]:
    low = set(rng.sample([p["sku"] for p in products], 12))
    rows = []
    for p in products:
        if p["sku"] in low:
            units = rng.choice([0, 0, 4, 6, 10])
            restock = (today + timedelta(days=rng.randint(2, 6))).isoformat()
        else:
            units, restock = int(p["case_qty"]) * rng.randint(8, 60), ""
        rows.append({"sku": p["sku"], "on_hand_units": units, "reserved_units": 0,
                     "next_restock_date": restock})
    return rows


def make_schemes(today: date) -> list[dict]:
    start, end = today - timedelta(days=8), today + timedelta(days=22)

    def row(sid, applies, typ, params, tiers, s=start, e=end):
        return {"scheme_id": sid, "applies_to": applies, "type": typ,
                "params": json.dumps(params), "valid_from": s.isoformat(),
                "valid_to": e.isoformat(), "tiers": tiers}

    return [
        row("SCH-01", "TEA-PRM-500", "buy_x_get_y", {"buy": 10, "free": 1}, "A|B"),
        row("SCH-02", "category:soap", "pct_off", {"pct": 3}, "A|B|C"),
        row("SCH-03", "BIS-MAR-100", "buy_x_get_y", {"buy": 48, "free": 4}, "A|B|C"),
        row("SCH-04", "category:spices", "pct_off", {"pct": 2}, "A"),
        row("SCH-05", "OIL-GNT-15000", "pct_off", {"pct": 5}, "A|B|C",
            today - timedelta(days=60), today - timedelta(days=30)),
        row("SCH-06", "DET-PWD-1000", "buy_x_get_y", {"buy": 12, "free": 1}, "A|B|C"),
    ]


def make_history(rng: random.Random, retailers, products, today: date):
    by_sku = {p["sku"]: p for p in products}
    skus = list(by_sku)
    orders, lines = [], []
    n = 0
    for r in retailers:
        core = rng.sample(skus, rng.randint(4, 8))
        day_index = DAYS.index(r["usual_order_day"])
        for week in range(8, 0, -1):
            d = today - timedelta(weeks=week)
            d = d - timedelta(days=d.weekday()) + timedelta(days=day_index)
            basket = core + rng.sample(skus, rng.randint(0, 2))
            n += 1
            oid = f"H-{n:05d}"
            total = 0.0
            for sku in basket:
                p = by_sku[sku]
                units = int(p["case_qty"]) * rng.randint(1, 3)
                line_total = round(units * float(p["rate"]), 2)
                total += line_total
                lines.append({"order_id": oid, "sku": sku, "units": units,
                              "unit_rate": p["rate"], "free_units": 0, "discount_pct": 0,
                              "line_total": line_total})
            orders.append({"order_id": oid, "retailer_id": r["retailer_id"],
                           "created_at": f"{d.isoformat()}T10:00:00", "status": "confirmed",
                           "total": round(total, 2)})
    return orders, lines


CIRCULARS = {
    "circular_tea_biscuits.pdf": (
        "Scheme Circular: Tea and Biscuits",
        [
            "Valid from {start} to {end}. Tier A aur B retailers ke liye.",
            "Suraj Chai Premium Kadak 500 g (TEA-PRM-500): 10 packet lo, 1 packet free.",
            "Nimbus Marie 100 g (BIS-MAR-100): har 48 packet par 4 packet free (Tier A, B, C).",
            "Scheme sirf bill par lagegi. Cash discount alag se nahi milega.",
        ],
    ),
    "circular_soap_spices.pdf": (
        "Scheme Circular: Soap and Spices",
        [
            "Valid from {start} to {end}.",
            "Saare sabun (Neelam aur Kesar Glow): 3% discount, sabhi tiers ke liye.",
            "Masala Mahal aur Rasoi Raja masale: 2% discount, sirf Tier A retailers.",
            "Swarn Groundnut Oil 15 litre ka purana 5% offer khatam ho gaya hai.",
        ],
    ),
    "circular_detergent_policy.pdf": (
        "Detergent Offer and Delivery Policy",
        [
            "Safedi Powder 1 kg (DET-PWD-1000): 12 packet par 1 packet free, sabhi tiers.",
            "Delivery: 2 baje se pehle ka order agle din deliver hoga. Sunday delivery nahi.",
            "Return: damaged maal 3 din ke andar wapas, invoice number ke saath.",
            "Credit limit se upar ka order owner approval ke baad hi jayega.",
        ],
    ),
}


def write_circulars(out_dir: Path, today: date) -> None:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    start, end = today - timedelta(days=8), today + timedelta(days=22)
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, (title, paras) in CIRCULARS.items():
        c = canvas.Canvas(str(out_dir / name), pagesize=A4)
        c.setFont("Helvetica-Bold", 16)
        c.drawString(60, 780, title)
        c.setFont("Helvetica", 11)
        c.drawString(60, 760, "Mehta Distributors (fictional), Surat")
        y = 720
        for p in paras:
            c.drawString(60, y, p.format(start=start.isoformat(), end=end.isoformat()))
            y -= 24
        c.save()


def write_csv(path: Path, rows: list[dict], columns: list[str]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def generate(out: Path, today: date, seed: int = 7) -> dict[str, int]:
    from bolorder.catalog_schema import COLUMNS

    rng = random.Random(seed)
    products = make_products()
    retailers = make_retailers(rng)
    stock = make_stock(rng, products, today)
    schemes = make_schemes(today)
    orders, lines = make_history(rng, retailers, products, today)
    out.mkdir(parents=True, exist_ok=True)
    for name, rows in [("products.csv", products), ("retailers.csv", retailers),
                       ("stock.csv", stock), ("schemes.csv", schemes),
                       ("orders.csv", orders), ("order_lines.csv", lines)]:
        write_csv(out / name, rows, COLUMNS[name])
    write_circulars(out / "circulars", today)
    return {"products": len(products), "retailers": len(retailers), "orders": len(orders),
            "order_lines": len(lines), "schemes": len(schemes)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--today", default=date.today().isoformat())
    ap.add_argument("--out", default="data")
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()
    counts = generate(Path(args.out), date.fromisoformat(args.today), args.seed)
    print(counts)


if __name__ == "__main__":
    main()
