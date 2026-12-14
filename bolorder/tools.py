"""The 12 BolOrder tools as plain functions over a Services bundle.

The agent graph and the MCP server both call these, so behaviour is identical everywhere.
Safety rules live here in code: `confirm_order` refuses unless the database shows the
retailer pressed Confirm (and, for exceptions, the owner approved). No tool can set those
flags; only the bot's button handlers and the owner's dashboard can.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date

from bolorder.config import Settings
from bolorder.db import Repo
from bolorder.fmt import money
from bolorder.matching.docs import DocumentIndex
from bolorder.matching.matcher import ProductMatcher
from bolorder.messaging import Messenger
from bolorder.rules.credit import available_credit
from bolorder.rules.pricing import quote_line as price_line
from bolorder.rules.units import UnitError, canonical_unit, to_units


class ToolError(ValueError):
    pass


@dataclass
class Services:
    repo: Repo
    matcher: ProductMatcher
    llm: object                                   # LLMClient or a test double
    messenger: Messenger
    settings: Settings = field(default_factory=Settings)
    docs: DocumentIndex | None = None
    stt: Callable | None = None                   # (wav_path, language) -> Transcript
    tts: Callable | None = None                   # (text, language) -> ogg path or None
    owner_chat_id: str | None = None
    today: Callable[[], date] = date.today
    units_csv: str = "data/units.csv"
    invoice_dir: str = "invoices"


def _product(svc: Services, sku: str):
    p = svc.repo.product(sku)
    if p is None:
        raise ToolError(f"unknown sku {sku!r}")
    return p


def search_catalog(svc: Services, mention: str, retailer_id: str | None = None,
                   k: int = 5) -> list[dict]:
    """Ranked catalog candidates for a spoken product mention."""
    return [{**c.model_dump(), "name": _product(svc, c.sku).name}
            for c in svc.matcher.search(mention, retailer_id, k=k)]


def get_product(svc: Services, sku: str) -> dict:
    p = _product(svc, sku)
    return {**p.model_dump(exclude={"aliases"}), "name": p.name}


def get_stock(svc: Services, sku: str) -> dict:
    st = svc.repo.stock(sku)
    if st is None:
        raise ToolError(f"no stock record for {sku!r}")
    return {"sku": sku, "available_units": st.available,
            "next_restock_date": st.next_restock_date}


def quote_line(svc: Services, sku: str, qty: float, unit: str, retailer_id: str) -> dict:
    """Price one line. `unit` may be spoken ('peti') or canonical ('case')."""
    p = _product(svc, sku)
    retailer = svc.repo.retailer(retailer_id)
    if retailer is None:
        raise ToolError(f"unknown retailer {retailer_id!r}")
    canonical = canonical_unit(unit, svc.units_csv)
    if canonical is None:
        raise ToolError(f"unknown unit {unit!r}")
    try:
        units = to_units(qty, canonical, p.case_qty, p.pack_size, p.pack_unit, p.strip_qty)
    except UnitError as e:
        raise ToolError(str(e)) from e
    q = price_line(p, units, retailer.price_tier, svc.repo.schemes(), svc.today())
    return {**q.as_dict(), "name": p.name, "qty": qty, "unit": canonical}


def get_credit_status(svc: Services, retailer_id: str) -> dict:
    r = svc.repo.retailer(retailer_id)
    if r is None:
        raise ToolError(f"unknown retailer {retailer_id!r}")
    return {"retailer_id": retailer_id, "credit_limit": r.credit_limit,
            "outstanding": r.outstanding,
            "available": available_credit(r.credit_limit, r.outstanding)}


def get_last_order(svc: Services, retailer_id: str) -> dict:
    found = svc.repo.last_order(retailer_id)
    if found is None:
        return {"retailer_id": retailer_id, "order_id": None, "lines": []}
    order, lines = found
    return {"retailer_id": retailer_id, "order_id": order.order_id,
            "created_at": order.created_at,
            "lines": [{"sku": ln.sku, "units": ln.units, "name": _product(svc, ln.sku).name}
                      for ln in lines]}


def search_documents(svc: Services, query: str, k: int = 3) -> list[dict]:
    return svc.docs.search(query, k) if svc.docs else []


def search_documents_multi(svc: Services, queries: list[str], k: int = 3) -> list[dict]:
    """Search with several phrasings of one question (the shop owner's own words and the
    English version) and keep the best-scoring distinct excerpts. The circulars mix Hindi,
    Gujarati and English, so a translated question alone can miss the right line."""
    best: dict[tuple, dict] = {}
    for q in dict.fromkeys(q.strip() for q in queries if q and q.strip()):
        for h in search_documents(svc, q, k):
            key = (h["file"], h["page"], h["text"])
            if key not in best or h["score"] > best[key]["score"]:
                best[key] = h
    return sorted(best.values(), key=lambda h: -h["score"])[:k + 1]


def offers_for(svc: Services, question: str, retailer_id: str, k: int = 3,
               min_score: float = 0.6) -> list[str]:
    """Catalogue facts for a question: the products it seems to name and the schemes active
    today for this shop's tier. Taken from the scheme table, the source of truth, so a
    question like "haldi sabun par offer?" is answered even though the circular only says
    "saare sabun"."""
    from bolorder.rules.schemes import scheme_applies

    retailer = svc.repo.retailer(retailer_id) if svc.repo else None
    if retailer is None or svc.matcher is None:
        return []
    facts = [f"This shop is price tier {retailer.price_tier}; schemes below are the ones "
             f"valid for this shop today."]
    for c in svc.matcher.search(question, retailer_id, k=k):
        if c.score < min_score:
            continue
        p = _product(svc, c.sku)
        active = [s for s in svc.repo.schemes()
                  if scheme_applies(s, p.sku, p.category, retailer.price_tier, svc.today())]
        offers = "; ".join(_describe_scheme(s) for s in active) or "no active scheme"
        facts.append(f"{p.name} ({p.category}): {offers}")
    return facts


def _describe_scheme(s) -> str:
    prm = s.params_dict
    what = (f"buy {prm['buy']} get {prm['free']} free" if s.type == "buy_x_get_y"
            else f"{prm['pct']:g}% off" if s.type == "pct_off" else s.type)
    return f"{what} ({s.scheme_id}, valid till {s.valid_to})"


def create_draft_order(svc: Services, retailer_id: str, lines: list[dict],
                       pending_approval: bool = False, note: str = "") -> dict:
    """lines: priced lines (sku, units, unit_rate, free_units, discount_pct, line_total)."""
    if not lines:
        raise ToolError("an order needs at least one line")
    status = "pending_approval" if pending_approval else "draft"
    draft_id = svc.repo.create_order(retailer_id, lines, status=status, note=note)
    order, _ = svc.repo.order(draft_id)
    return {"draft_id": draft_id, "status": status, "total": order.total}


def request_owner_approval(svc: Services, draft_id: str, reason: str) -> dict:
    found = svc.repo.order(draft_id)
    if found is None:
        raise ToolError(f"unknown draft {draft_id!r}")
    order, lines = found
    retailer = svc.repo.retailer(order.retailer_id)
    if order.status != "pending_approval":
        svc.repo.set_order_status(draft_id, "pending_approval")
    if svc.owner_chat_id:
        items = "\n".join(
            f"- {_product(svc, ln.sku).name}: {ln.units} units, Rs {money(ln.line_total)}"
            for ln in lines) or "- (no priced lines yet)"
        svc.messenger.send(
            svc.owner_chat_id,
            f"Approval needed: {retailer.shop_name} ({retailer.retailer_id})\n"
            f"Reason: {reason}\nOrder {draft_id}, total Rs {money(order.total)}\n{items}\n"
            "Fix product matches on the dashboard, or decide here.",
            buttons=[("Approve", f"owner:approve:{draft_id}"),
                     ("Reject", f"owner:reject:{draft_id}")])
    return {"draft_id": draft_id, "notified_owner": bool(svc.owner_chat_id)}


def confirm_order(svc: Services, draft_id: str) -> dict:
    found = svc.repo.order(draft_id)
    if found is None:
        raise ToolError(f"unknown draft {draft_id!r}")
    order, lines = found
    if order.status not in ("draft", "pending_approval"):
        raise ToolError(f"order {draft_id} is already {order.status}")
    if not order.retailer_confirmed:
        raise ToolError("the retailer has not pressed Confirm for this order")
    if order.status == "pending_approval" and order.owner_decision != "approved":
        raise ToolError("this order needs the owner's approval first")
    payload = [ln.model_dump() for ln in lines]
    svc.repo.set_order_status(draft_id, "confirmed")
    svc.repo.reserve_stock(payload)
    svc.repo.add_outstanding(order.retailer_id, order.total)
    return {"order_id": draft_id, "status": "confirmed", "total": order.total}


def generate_invoice(svc: Services, order_id: str) -> dict:
    from bolorder.invoice import write_invoice

    found = svc.repo.order(order_id)
    if found is None:
        raise ToolError(f"unknown order {order_id!r}")
    order, lines = found
    if order.status != "confirmed":
        raise ToolError("only confirmed orders get an invoice")
    retailer = svc.repo.retailer(order.retailer_id)
    products = {ln.sku: _product(svc, ln.sku) for ln in lines}
    path = write_invoice(order, lines, retailer, products, svc.invoice_dir)
    return {"order_id": order_id, "path": path}


def add_alias(svc: Services, alias_text: str, sku: str, retailer_id: str | None = None) -> dict:
    _product(svc, sku)
    svc.repo.add_alias(alias_text, sku, retailer_id)
    svc.matcher.add_learned(alias_text, sku, retailer_id)
    return {"alias": alias_text.strip().lower(), "sku": sku, "retailer_id": retailer_id}


TOOLS = {
    "search_catalog": search_catalog, "get_product": get_product, "get_stock": get_stock,
    "quote_line": quote_line, "get_credit_status": get_credit_status,
    "get_last_order": get_last_order, "search_documents": search_documents,
    "create_draft_order": create_draft_order, "request_owner_approval": request_owner_approval,
    "confirm_order": confirm_order, "generate_invoice": generate_invoice,
    "add_alias": add_alias,
}
