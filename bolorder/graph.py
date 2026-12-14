"""The LangGraph order flow (see the agent flow diagram in the build doc).

transcribe -> understand -> side_question -> resolve -> check -> route -> one of:
  ask_repeat / clarify  -> wait_retailer (pause) -> transcribe ...
  owner_approval        -> wait_owner (pause)    -> read_back | END
  read_back             -> wait_confirm (pause)  -> finalize | transcribe (change request)
  answer_question       -> END

Nodes that send messages never pause, and pausing nodes never send messages: LangGraph
re-runs a paused node from the top when it resumes, so this split stops duplicate messages.
"""

from __future__ import annotations

import logging
import operator
import os
import re
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from pydantic import BaseModel

from bolorder import tools
from bolorder.fmt import money, spoken_read_back
from bolorder.llm.client import LLMError
from bolorder.llm.schemas import ChooserResult, UnderstandResult
from bolorder.llm.templates import render
from bolorder.rules.route import LARGE_ORDER_FACTOR, Issue, Route, match_thresholds, route
from bolorder.rules.units import canonical_unit
from bolorder.tools import Services, ToolError

log = logging.getLogger(__name__)
LANGUAGE_NAMES = {"hi": "Hindi", "gu": "Gujarati", "en": "English"}
NODE_NAMES = (
    "transcribe", "understand", "resolve", "check", "route", "ask_repeat", "clarify",
    "wait_retailer", "owner_approval", "wait_owner", "read_back", "wait_confirm", "finalize",
    "answer_question",
)


class OrderState(TypedDict, total=False):
    retailer_id: str
    chat_id: str
    language: str
    text: str | None
    audio_path: str | None
    transcript: str
    stt_confidence: float | None
    history: list[str]
    understanding: dict
    lines: list[dict]
    issues: list[dict]
    route: str
    rounds: int
    question: str
    draft_id: str | None
    total: float
    owner_decision: str | None
    confirmed: bool
    order_id: str | None
    invoice_path: str | None
    last_action: str
    outcome: str
    log: Annotated[list[str], operator.add]


def stt_min_confidence() -> float:
    return float(os.getenv("STT_MIN_CONFIDENCE", "0.35"))


def build_graph(svc: Services, checkpointer=None):
    trace = _tracer()

    # ------------------------------------------------------------ helpers
    def say(state: OrderState, purpose: str, facts: str, buttons=None, document=None,
            keep: tuple[float, ...] = (), spoken: str | None = None) -> str:
        """Send `facts` worded by the LLM in the shop's language. The wording may not add or
        change a number, and must keep every number in `keep` (quantities, totals).
        The voice reply speaks `spoken` when given, otherwise the same text."""
        lang = state.get("language", "en")
        text = facts
        try:
            system, user = render("reply", language_name=LANGUAGE_NAMES.get(lang, "English"),
                                  purpose=purpose, facts=facts)
            text = svc.llm.complete_json(system, user, _Reply).text
            if not numbers_kept(facts, text, keep):
                # quantities, prices and totals come from code; a reply that drops or
                # changes one must not reach the shop
                log.warning("reply changed the numbers, sending facts as written: %r", text)
                text = facts
        except (LLMError, AttributeError) as e:
            log.warning("reply writer failed, sending facts as written: %s", e)
        audio = None
        if svc.tts is not None:
            try:
                audio = svc.tts(spoken or text, lang)
            except Exception as e:  # voice is a bonus; the text still goes out
                log.warning("TTS failed: %s", e)
        svc.messenger.send(state["chat_id"], text, audio_path=audio, buttons=buttons,
                           document_path=document)
        return text

    def name(sku: str) -> str:
        return svc.repo.product(sku).name

    # ------------------------------------------------------------ nodes
    def transcribe(state: OrderState) -> dict:
        if state.get("text"):
            return {"transcript": state["text"].strip(), "stt_confidence": None,
                    "log": ["transcribe:text"]}
        audio = state.get("audio_path")
        if not audio or svc.stt is None:
            return {"transcript": "", "stt_confidence": 0.0, "log": ["transcribe:none"]}
        from bolorder.audio import to_wav16k

        wav = audio if audio.endswith(".wav") else to_wav16k(audio)
        t = svc.stt(wav, state.get("language", "hi"))
        return {"transcript": t.text, "stt_confidence": t.confidence,
                "log": [f"transcribe:{t.engine}"]}

    def understand(state: OrderState) -> dict:
        transcript = state.get("transcript", "")
        if not transcript:
            return {"understanding": {"intent": "other", "lines": []}}
        history = state.get("history") or []
        context = ""
        if history:
            context = ("This message continues a conversation. Earlier:\n" + "\n".join(history)
                       + "\nReturn the full, updated order: keep earlier items, apply the "
                         "answer or change in the new message.")
        system, user = render("understand", message=transcript, context=context)
        try:
            u = svc.llm.complete_json(system, user, UnderstandResult)
        except LLMError as e:
            log.warning("understand failed: %s", e)
            return {"understanding": {"intent": "other", "lines": []}, "log": ["understand:fail"]}
        out = u.model_dump()
        if out["intent"] in ("order", "other") and not history and asks_for_reorder(transcript):
            # The LLM sometimes drops "same as last week" when extra items follow; the
            # read-back would then miss the whole repeat order. Phrases are checked in code.
            out["intent"] = "reorder"
            return {"understanding": out, "log": [f"understand:{u.intent}->reorder"]}
        return {"understanding": out, "log": [f"understand:{u.intent}"]}

    def resolve(state: OrderState) -> dict:
        u = state["understanding"]
        rid = state["retailer_id"]
        lines: list[dict] = []
        if u["intent"] == "reorder":
            for ln in tools.get_last_order(svc, rid)["lines"]:
                lines.append({"mention": ln["name"], "sku": ln["sku"], "qty": ln["units"],
                              "spoken_unit": "unit", "chosen_by": "reorder", "options": []})
        min_score, min_margin = match_thresholds()
        for raw in u.get("lines", []):
            cands = svc.matcher.search(raw["mention"], rid, k=5)
            line = {"mention": raw["mention"], "qty": raw.get("qty"),
                    "spoken_unit": raw.get("spoken_unit"), "sku": None, "chosen_by": None,
                    "options": [{"sku": c.sku, "name": name(c.sku), "score": c.score}
                                for c in cands[:3]]}
            if cands:
                top, second = cands[0], (cands[1] if len(cands) > 1 else None)
                clear = top.method == "alias" or (
                    top.score >= min_score
                    and (second is None or top.score - second.score > min_margin))
                if clear:
                    line.update(sku=top.sku, chosen_by="search")
                elif top.score < min_score:
                    # Weak search result: the LLM may only break near-ties between strong
                    # candidates, never guess (a misheard size once made it pick 1 kg).
                    line.update(unsure_reason="no close match in the catalogue")
                else:
                    others = [o["mention"] for o in u.get("lines", []) if o is not raw]
                    line.update(_choose(raw["mention"], cands, rid, others))
            lines.append(line)
        return {"lines": merge_duplicate_lines(lines)}

    def _choose(mention: str, cands, rid: str, others: list[str] | None = None) -> dict:
        listing = "\n".join(
            f"- {c.sku}: {name(c.sku)}, MRP Rs {money(svc.repo.product(c.sku).mrp)} "
            f"(match {c.score:.2f})" for c in cands)
        bought = sorted(svc.repo.purchased_skus(rid) & {c.sku for c in cands})
        system, user = render("chooser", mention=mention, candidates=listing,
                              others="; ".join(others or []) or "none",
                              history=", ".join(bought) or "none")
        try:
            res = svc.llm.complete_json(system, user, ChooserResult)
        except LLMError:
            return {"unsure_reason": "could not decide"}
        if not res.unsure and res.sku in {c.sku for c in cands}:
            return {"sku": res.sku, "chosen_by": "llm"}
        return {"unsure_reason": res.reason or "more than one product fits"}

    def check(state: OrderState) -> dict:
        u = state.get("understanding", {})
        rid = state["retailer_id"]
        issues: list[Issue] = []
        if u.get("intent") == "question":
            return {"issues": [], "total": 0.0}
        conf = state.get("stt_confidence")
        if conf is not None and conf < stt_min_confidence():
            issues.append(Issue("low_stt_confidence", detail=f"{conf:.2f}"))
        lines = [dict(ln) for ln in state.get("lines", [])]
        if not lines:
            issues.append(Issue("nothing_understood"))
        for i, ln in enumerate(lines):
            ln.pop("quote", None)
            if ln["sku"] is None:
                issues.append(Issue("unsure_match", i, ln.get("unsure_reason", "")))
                continue
            if ln.get("qty") is None:
                issues.append(Issue("missing_qty", i, "quantity not said"))
                continue
            if canonical_unit(ln.get("spoken_unit"), svc.units_csv) is None:
                issues.append(Issue("missing_qty", i, "unit not clear (packets or peti?)"))
                continue
            try:
                q = tools.quote_line(svc, ln["sku"], ln["qty"], ln["spoken_unit"], rid)
            except ToolError as e:
                issues.append(Issue("missing_qty", i, str(e)))
                continue
            stock = tools.get_stock(svc, ln["sku"])
            if stock["available_units"] < q["units"] + q["free_units"]:
                issues.append(Issue("short_stock", i,
                                    f"{stock['available_units']} units available"
                                    + (f", restock {stock['next_restock_date']}"
                                       if stock["next_restock_date"] else "")))
            ln["quote"] = q
        total = round(sum(ln["quote"]["line_total"] for ln in lines if "quote" in ln), 2)
        priced_all = all("quote" in ln for ln in lines) and lines
        if priced_all:
            credit = tools.get_credit_status(svc, rid)
            if total > credit["available"]:
                issues.append(Issue(
                    "over_credit",
                    detail=f"order Rs {money(total)}, available credit Rs "
                           f"{money(credit['available'])}"))
            avg = svc.repo.average_order_value(rid)
            if avg and total > LARGE_ORDER_FACTOR * avg:
                issues.append(Issue("large_order",
                                    detail=f"order Rs {money(total)} vs usual Rs {avg:.0f}"))
        return {"lines": lines, "issues": [vars(x) for x in issues], "total": total}

    def route_node(state: OrderState) -> dict:
        issues = [Issue(**i) for i in state.get("issues", [])]
        is_question = state.get("understanding", {}).get("intent") == "question"
        r = route(issues, state.get("rounds", 0), is_question)
        return {"route": r.value, "log": [f"route:{r.value}"]}

    def ask_repeat(state: OrderState) -> dict:
        question = say(state, "ask to repeat",
                       "Sorry, I could not understand that clearly. Please send your order "
                       "again: product name, size and quantity.")
        return {"question": question, "last_action": "ask_repeat",
                "history": _hist(state, question)}

    def clarify(state: OrderState) -> dict:
        lines = state["lines"]
        asks = []
        for issue in state["issues"]:
            ln = lines[issue["line_index"]] if issue.get("line_index") is not None else None
            if issue["kind"] == "unsure_match":
                opts = " or ".join(o["name"] for o in ln["options"]) or "a product from our list"
                asks.append(f"For '{ln['mention']}', which one do you mean: {opts}?")
            elif issue["kind"] == "missing_qty":
                asks.append(f"For {name(ln['sku'])}: how many, and packets or peti? "
                            f"({issue['detail']})")
            elif issue["kind"] == "short_stock":
                asks.append(f"Only {issue['detail']} of {name(ln['sku'])}. "
                            "Shall I send what is available?")
        available = [int(m.group(1)) for i in state["issues"] if i["kind"] == "short_stock"
                     for m in [re.match(r"(\d+) units available", i.get("detail", ""))] if m]
        question = say(state, "ask the shop owner to clarify", "\n".join(asks),
                       keep=tuple(a for a in available if a > 0))
        return {"question": question, "last_action": "clarify",
                "history": _hist(state, question)}

    def wait_retailer(state: OrderState) -> dict:
        reply = interrupt({"kind": "retailer_reply", "question": state.get("question", "")})
        return {"text": reply.get("text"), "audio_path": reply.get("audio_path"),
                "rounds": state.get("rounds", 0) + 1}

    def owner_approval(state: OrderState) -> dict:
        rid = state["retailer_id"]
        priced = [ln["quote"] for ln in state["lines"] if "quote" in ln]
        reasons = [f"{i['kind'].replace('_', ' ')}: {i['detail']}".strip(": ")
                   for i in state["issues"]]
        unresolved = [ln["mention"] for ln in state["lines"] if "quote" not in ln]
        if unresolved:
            reasons.append("not settled with the shop: " + ", ".join(unresolved))
        draft_id = state.get("draft_id")
        if draft_id is None:
            draft_id = svc.repo.create_order(rid, priced, status="pending_approval",
                                             note="; ".join(reasons))
        else:
            svc.repo.replace_order_lines(draft_id, priced)
        tools.request_owner_approval(svc, draft_id, "; ".join(reasons) or "check needed")
        say(state, "tell the shop owner their order is waiting for approval",
            "Your order has gone to the owner for approval. You will get the final details "
            "here shortly.")
        return {"draft_id": draft_id, "last_action": "owner_approval"}

    def wait_owner(state: OrderState) -> dict:
        decision = interrupt({"kind": "owner", "draft_id": state["draft_id"]})
        rid = state["retailer_id"]
        for a in decision.get("aliases") or []:
            tools.add_alias(svc, a["alias"], a["sku"], rid)
        if decision.get("decision") != "approve":
            svc.repo.record_owner_decision(state["draft_id"], "rejected")
            return {"owner_decision": "rejected"}
        lines = state["lines"]
        if decision.get("lines"):
            lines = []
            for ed in decision["lines"]:
                q = tools.quote_line(svc, ed["sku"], ed["qty"], ed.get("unit", "unit"), rid)
                lines.append({"mention": name(ed["sku"]), "sku": ed["sku"], "qty": ed["qty"],
                              "spoken_unit": ed.get("unit", "unit"), "chosen_by": "owner",
                              "options": [], "quote": q})
        svc.repo.record_owner_decision(state["draft_id"], "approved")
        return {"owner_decision": "approved", "lines": lines}

    def owner_rejected(state: OrderState) -> dict:
        say(state, "tell the shop owner the order was not approved",
            "Sorry, the owner could not approve this order right now. They will call you.")
        return {"outcome": "rejected"}

    def read_back(state: OrderState) -> dict:
        priced = [ln for ln in state["lines"] if "quote" in ln]
        payload = [ln["quote"] for ln in priced]
        draft_id = state.get("draft_id")
        if draft_id is None:
            draft_id = svc.repo.create_order(state["retailer_id"], payload, status="draft")
        else:
            svc.repo.replace_order_lines(draft_id, payload)
        total = round(sum(q["line_total"] for q in payload), 2)
        rows = []
        for ln in priced:
            q = ln["quote"]
            free = f" + {q['free_units']} free" if q["free_units"] else ""
            rows.append(f"- {q['name']}: {q['units']} units{free}, Rs {money(q['line_total'])}")
        hint = state.get("understanding", {}).get("delivery_hint")
        facts = ("Please check your order:\n" + "\n".join(rows) + f"\nTotal: Rs {money(total)}"
                 + (f"\nDelivery: {hint}" if hint else "")
                 + "\nPress Confirm, or tell me what to change.")
        keep = tuple(v for q in payload for v in (q["units"], q["free_units"]) if v) + (total,)
        text = say(state, "read back the order and ask for confirmation", facts,
                   buttons=[("Confirm", "confirm:yes"), ("Change", "confirm:no")], keep=keep,
                   spoken=spoken_read_back(state.get("language", "en"), len(payload), total))
        return {"draft_id": draft_id, "total": total, "last_action": "read_back",
                "history": _hist(state, text)}

    def wait_confirm(state: OrderState) -> dict:
        answer = interrupt({"kind": "confirm", "draft_id": state["draft_id"]})
        if answer.get("confirm"):
            svc.repo.record_retailer_confirmation(state["draft_id"])
            return {"confirmed": True}
        return {"confirmed": False, "text": answer.get("text"),
                "audio_path": answer.get("audio_path"), "rounds": state.get("rounds", 0) + 1}

    def finalize(state: OrderState) -> dict:
        try:
            done = tools.confirm_order(svc, state["draft_id"])
            invoice = tools.generate_invoice(svc, done["order_id"])["path"]
        except ToolError as e:
            say(state, "explain a problem", f"Sorry, this order could not be confirmed: {e}")
            return {"outcome": "error"}
        say(state, "confirm the order is booked",
            f"Order {done['order_id']} is confirmed. Total Rs {money(done['total'])}. "
            "Invoice attached.", document=invoice, keep=(done["total"],))
        if svc.owner_chat_id:
            svc.messenger.send(svc.owner_chat_id,
                               f"Confirmed {done['order_id']} for {state['retailer_id']}: "
                               f"Rs {money(done['total'])}")
        return {"order_id": done["order_id"], "invoice_path": invoice, "outcome": "confirmed"}

    def answer_question(state: OrderState) -> dict:
        question = state["understanding"].get("question") or state.get("transcript", "")
        _answer(state, question)
        return {"outcome": "answered", "last_action": "answer_question"}

    def side_question(state: OrderState) -> dict:
        """A message that orders and also asks something ("Marie pe scheme hai? do peti
        bhejo") gets the answer first, then the order carries on. Only on the first message
        of a thread, so a later turn that repeats the order does not answer again."""
        u = state["understanding"]
        if u.get("intent") in ("order", "reorder") and u.get("question") \
                and not state.get("history"):
            _answer(state, u["question"])
            return {"log": ["side_question:answered"]}
        return {}

    def _answer(state: OrderState, question: str) -> None:
        hits = tools.search_documents_multi(svc, [state.get("transcript", ""), question], k=3)
        excerpts = "\n".join(f"[{h['file']}, page {h['page']}] {h['text']}" for h in hits)
        facts = tools.offers_for(svc, state.get("transcript") or question, state["retailer_id"])
        lang = state.get("language", "en")
        try:
            system, user = render("answer_question", question=question,
                                  facts="\n".join(facts) or "(none)",
                                  excerpts=excerpts or "(no excerpts found)",
                                  language_name=LANGUAGE_NAMES.get(lang, "English"))
            reply = svc.llm.complete_json(system, user, _Answer)
            text = reply.text
        except LLMError:
            text = (f"From {hits[0]['file']}: {hits[0]['text']}" if hits
                    else "I will check with the owner and reply.")
        audio = None
        if svc.tts is not None:
            try:
                audio = svc.tts(text, lang)
            except Exception as e:
                log.warning("TTS failed: %s", e)
        svc.messenger.send(state["chat_id"], text, audio_path=audio)

    # ------------------------------------------------------------ wiring
    g = StateGraph(OrderState)
    nodes = {"transcribe": transcribe, "understand": understand, "resolve": resolve,
             "check": check, "route": route_node, "ask_repeat": ask_repeat, "clarify": clarify,
             "wait_retailer": wait_retailer, "owner_approval": owner_approval,
             "wait_owner": wait_owner, "owner_rejected": owner_rejected,
             "read_back": read_back, "wait_confirm": wait_confirm, "finalize": finalize,
             "answer_question": answer_question, "side_question": side_question}
    for n, fn in nodes.items():
        g.add_node(n, trace(fn, n))
    g.add_edge(START, "transcribe")
    g.add_edge("transcribe", "understand")
    g.add_edge("understand", "side_question")
    g.add_edge("side_question", "resolve")
    g.add_edge("resolve", "check")
    g.add_edge("check", "route")
    g.add_conditional_edges("route", lambda s: s["route"], {
        Route.ASK_REPEAT.value: "ask_repeat", Route.CLARIFY.value: "clarify",
        Route.OWNER_APPROVAL.value: "owner_approval", Route.READ_BACK.value: "read_back",
        Route.ANSWER_QUESTION.value: "answer_question"})
    g.add_edge("ask_repeat", "wait_retailer")
    g.add_edge("clarify", "wait_retailer")
    g.add_edge("wait_retailer", "transcribe")
    g.add_edge("owner_approval", "wait_owner")
    g.add_conditional_edges("wait_owner", lambda s: s["owner_decision"],
                            {"approved": "read_back", "rejected": "owner_rejected"})
    g.add_edge("owner_rejected", END)
    g.add_edge("read_back", "wait_confirm")
    g.add_conditional_edges("wait_confirm", lambda s: "yes" if s.get("confirmed") else "no",
                            {"yes": "finalize", "no": "transcribe"})
    g.add_edge("finalize", END)
    g.add_edge("answer_question", END)
    return g.compile(checkpointer=checkpointer)


_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def numbers_in(text: str) -> set[float]:
    """Every number in a text, Devanagari and Gujarati digits included, commas ignored."""
    from bolorder.matching.normalize import INDIC_DIGITS

    out = set()
    for m in _NUMBER.findall(text.translate(INDIC_DIGITS)):
        try:
            out.add(round(float(m.replace(",", "")), 2))
        except ValueError:
            continue
    return out


def numbers_kept(facts: str, reply: str, keep=()) -> bool:
    """No number in the reply that is not in the facts (1-9 allowed, for list numbering),
    and every number in `keep` is still there. Dropping other numbers, such as per-line
    prices, is allowed: replays of 72 real replies showed the model summarises those."""
    allowed, got = numbers_in(facts), numbers_in(reply)
    extra = {x for x in got - allowed if not (x.is_integer() and 1 <= x <= 9)}
    return not extra and {round(float(k), 2) for k in keep} <= got


REORDER_PATTERNS = [
    r"\bpich+h?[ae]?l[aie]* ?ba+r\b", r"\bpich+h?l[aie]* order\b", r"\bpehle jaisa\b",
    r"\blast (time|week|month|order|baar)\b", r"\bsame (as|order)\b", r"\brepeat\b",
    r"\bga[iy]a* va?kha?t", r"\baagal jevu\b", r"\bpachhla order\b"]


def asks_for_reorder(transcript: str) -> bool:
    """"Same as last time" in Hinglish, Hindi, Gujarati (any script) or English."""
    from bolorder.matching.normalize import to_latin

    text = f"{transcript.lower()} {to_latin(transcript).lower()}"
    return any(re.search(p, text) for p in REORDER_PATTERNS)


def merge_duplicate_lines(lines: list[dict]) -> list[dict]:
    """The LLM sometimes lists one product twice: once with the quantity and once with an
    extra detail but no quantity ("1 case big Chamak powder, the 4 kilo bag"). When two
    lines resolve to the same product and only one has a quantity, keep that one. The
    retailer still sees the whole order at read-back before anything is confirmed."""
    with_qty = {ln["sku"] for ln in lines if ln.get("sku") and ln.get("qty") is not None}
    return [ln for ln in lines
            if not (ln.get("sku") in with_qty and ln.get("qty") is None)]


def _hist(state: OrderState, our_text: str) -> list[str]:
    said = state.get("transcript", "")
    return [*(state.get("history") or []), f"Shop owner said: {said}", f"We replied: {our_text}"]


def _tracer():
    """Wrap nodes with Langfuse spans when Langfuse keys are configured; otherwise no-op."""
    if not (os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY")):
        return lambda fn, name: fn
    try:
        from langfuse import observe
    except ImportError:
        return lambda fn, name: fn
    return lambda fn, name: observe(name=name)(fn)


class _Reply(BaseModel):
    text: str


class _Answer(BaseModel):
    text: str
    sources: list[str] = []
    found: bool = True
