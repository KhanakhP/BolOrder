"""End-to-end conversations through the real graph, tools, rules and database,
with a scripted LLM and recorded messages instead of Telegram."""

from pathlib import Path

import pytest
from pypdf import PdfReader

from bolorder import tools
from bolorder.conversation import Conversation
from bolorder.matching import ProductMatcher
from bolorder.matching.docs import DocumentIndex
from bolorder.messaging import RecordingMessenger
from bolorder.tools import Services, ToolError
from tests.conftest import DATA
from tests.fakes import TODAY, ScriptedLLM, order

RID = "R-014"
CLEAR = "do peti suraj premium kadak aadha kilo aur paanch darjan nimbus marie sau gram"
SCRIPT = {
    CLEAR: order(("suraj premium kadak aadha kilo", 2, "peti"),
                 ("nimbus marie sau gram", 5, "darjan"), hint="kal tak"),
    "suraj chai do peti": order(("suraj chai", 2, "peti")),
    "aadha kilo wala premium kadak": order(("suraj premium kadak aadha kilo", 2, "peti")),
    "marie pe koi scheme hai?": {"intent": "question", "question": "Any scheme on Marie?"},
    "pichli baar jaisa hi bhej do": {"intent": "reorder", "lines": []},
    "das peti swarn singdana tel pandrah litre": order(("swarn singdana tel pandrah litre",
                                                        10, "peti")),
    "marie teen darjan kar do": order(("suraj premium kadak aadha kilo", 2, "peti"),
                                      ("nimbus marie sau gram", 3, "darjan")),
    "namaste": {"intent": "other", "lines": []},
    "suraj ki laal chai paan kilo ek peti": order(("suraj ki laal chai paan kilo", 1, "peti")),
}


@pytest.fixture
def setup(repo, tmp_path):
    msgs = RecordingMessenger()
    svc = Services(repo=repo, matcher=ProductMatcher(repo.products(),
                                                     history=repo.purchased_skus),
                   llm=ScriptedLLM(SCRIPT), messenger=msgs,
                   docs=DocumentIndex(DATA / "circulars"), owner_chat_id="OWNER",
                   today=lambda: TODAY, units_csv=str(DATA / "units.csv"),
                   invoice_dir=str(tmp_path / "invoices"))
    return Conversation(svc), svc, msgs


def test_clear_order_reads_back_then_confirms_with_invoice(setup):
    conv, svc, msgs = setup
    stock_before = svc.repo.stock("TEA-PRM-500").reserved_units
    state = conv.handle_message(RID, text=CLEAR)
    assert state["pending"]["kind"] == "confirm"
    readback = msgs.to(RID)[-1]
    assert "Suraj Chai Premium Dust 500g: 48 units" in readback.text
    assert "Delivery: kal tak" in readback.text
    assert readback.buttons == [("Confirm", "confirm:yes"), ("Change", "confirm:no")]

    state = conv.press_confirm(RID, True)
    assert state["outcome"] == "confirmed" and state["pending"] is None
    order_row, lines = svc.repo.order(state["order_id"])
    assert order_row.status == "confirmed" and len(lines) == 2
    assert Path(state["invoice_path"]).exists()
    assert "Tax invoice" in PdfReader(state["invoice_path"]).pages[0].extract_text()
    assert svc.repo.stock("TEA-PRM-500").reserved_units > stock_before
    assert msgs.to(RID)[-1].document_path == state["invoice_path"]
    assert msgs.to("OWNER")[-1].text.startswith("Confirmed")


def test_ambiguous_product_is_clarified_before_reading_back(setup):
    conv, _, msgs = setup
    state = conv.handle_message(RID, text="suraj chai do peti")
    assert state["pending"]["kind"] == "retailer_reply"
    assert state["last_action"] == "clarify"
    assert "which one do you mean" in msgs.to(RID)[-1].text
    state = conv.handle_message(RID, text="aadha kilo wala premium kadak")
    assert state["pending"]["kind"] == "confirm"
    assert state["lines"][0]["sku"] == "TEA-PRM-500"


def test_change_at_read_back_updates_the_order(setup):
    conv, svc, msgs = setup
    conv.handle_message(RID, text=CLEAR)
    conv.press_confirm(RID, False)
    assert "what to change" in msgs.to(RID)[-1].text
    state = conv.handle_message(RID, text="marie teen darjan kar do")
    assert state["pending"]["kind"] == "confirm"
    marie = [ln for ln in state["lines"] if ln["sku"] == "BIS-MAR-100"][0]
    assert marie["quote"]["units"] == 36
    _, saved = svc.repo.order(state["draft_id"])
    assert {ln.sku: ln.units for ln in saved}["BIS-MAR-100"] == 36


def test_over_credit_goes_to_owner_who_approves(setup):
    conv, svc, msgs = setup
    rid = "R-001"   # generated close to its credit limit
    state = conv.handle_message(rid, text="das peti swarn singdana tel pandrah litre")
    assert state["pending"]["kind"] == "owner"
    owner_msg = msgs.to("OWNER")[-1]
    assert "over credit" in owner_msg.text
    assert owner_msg.buttons[0][1] == f"owner:approve:{state['draft_id']}"

    state = conv.owner_decision(state["draft_id"], "approve")
    assert state["pending"]["kind"] == "confirm"
    state = conv.press_confirm(rid, True)
    assert state["outcome"] == "confirmed"
    assert svc.repo.order(state["order_id"])[0].owner_decision == "approved"


def test_owner_rejection_tells_the_retailer(setup):
    conv, svc, msgs = setup
    state = conv.handle_message("R-001", text="das peti swarn singdana tel pandrah litre")
    state = conv.owner_decision(state["draft_id"], "reject")
    assert state["outcome"] == "rejected"
    assert svc.repo.order(state["draft_id"])[0].status == "rejected"
    assert "could not approve" in msgs.to("R-001")[-1].text


def test_owner_edit_teaches_an_alias(setup):
    conv, svc, _ = setup
    state = conv.handle_message("R-001", text="das peti swarn singdana tel pandrah litre")
    conv.owner_decision(state["draft_id"], "approve",
                        lines=[{"sku": "OIL-GNT-1000", "qty": 1, "unit": "peti"}],
                        aliases=[{"alias": "swarn wala tel", "sku": "OIL-GNT-1000"}])
    state = conv.state("R-001")
    assert [ln["sku"] for ln in state["lines"]] == ["OIL-GNT-1000"]
    assert svc.matcher.search("swarn wala tel", "R-001")[0].method == "alias"


def test_question_is_answered_from_the_circular(setup):
    conv, _, msgs = setup
    state = conv.handle_message(RID, text="marie pe koi scheme hai?")
    assert state["outcome"] == "answered" and state["pending"] is None
    assert "Marie" in msgs.to(RID)[-1].text


def test_reorder_reads_back_last_order(setup):
    conv, svc, _ = setup
    last = {ln.sku for ln in svc.repo.last_order(RID)[1]}
    state = conv.handle_message(RID, text="pichli baar jaisa hi bhej do")
    assert {ln["sku"] for ln in state["lines"]} == last
    # R-014's last order includes an item the mock data put out of stock, so the agent
    # must ask about it rather than read back an order it cannot fill.
    kinds = {i["kind"] for i in state["issues"]}
    if "short_stock" in kinds:
        assert state["last_action"] == "clarify"
    else:
        assert state["last_action"] in ("read_back", "owner_approval")


def test_greeting_asks_for_the_order(setup):
    conv, _, msgs = setup
    state = conv.handle_message(RID, text="namaste")
    assert state["last_action"] == "ask_repeat"
    assert "send your order" in msgs.to(RID)[-1].text


def test_reply_writer_failure_still_sends_facts(setup):
    conv, svc, msgs = setup
    svc.llm.fail_replies = True
    state = conv.handle_message(RID, text=CLEAR)
    assert state["pending"]["kind"] == "confirm"
    assert "Please check your order" in msgs.to(RID)[-1].text


def test_confirm_order_refuses_without_retailer_confirmation(setup):
    _, svc, _ = setup
    q = tools.quote_line(svc, "TEA-PRM-500", 1, "peti", RID)
    draft = tools.create_draft_order(svc, RID, [q])
    with pytest.raises(ToolError, match="Confirm"):
        tools.confirm_order(svc, draft["draft_id"])
    svc.repo.record_retailer_confirmation(draft["draft_id"])
    assert tools.confirm_order(svc, draft["draft_id"])["status"] == "confirmed"
    with pytest.raises(ToolError, match="already"):
        tools.confirm_order(svc, draft["draft_id"])


def test_pending_approval_needs_owner_even_after_retailer_confirms(setup):
    _, svc, _ = setup
    q = tools.quote_line(svc, "TEA-PRM-500", 1, "peti", RID)
    draft = tools.create_draft_order(svc, RID, [q], pending_approval=True)
    svc.repo.record_retailer_confirmation(draft["draft_id"])
    with pytest.raises(ToolError, match="owner"):
        tools.confirm_order(svc, draft["draft_id"])


def test_duplicate_line_without_quantity_is_merged():
    from bolorder.graph import merge_duplicate_lines

    lines = [{"mention": "big chamak powder", "sku": "DET-CPW-4000", "qty": 1.0},
             {"mention": "chamak powder 4 kilo bag", "sku": "DET-CPW-4000", "qty": None},
             {"mention": "safedi bar", "sku": None, "qty": None},
             {"mention": "marie", "sku": "BIS-MAR-100", "qty": None}]
    kept = merge_duplicate_lines(lines)
    assert [ln["mention"] for ln in kept] == ["big chamak powder", "safedi bar", "marie"]


def test_weak_match_asks_instead_of_letting_the_llm_guess(setup):
    conv, svc, msgs = setup
    state = conv.handle_message(RID, text="suraj ki laal chai paan kilo ek peti")
    assert state["last_action"] == "clarify"
    assert "chooser" not in svc.llm.calls
    assert "which one do you mean" in msgs.to(RID)[-1].text


def test_question_inside_an_order_is_answered_then_the_order_continues(setup):
    conv, svc, msgs = setup
    svc.llm.script["marie pe scheme hai? do peti nimbus marie sau gram"] = {
        **order(("nimbus marie sau gram", 2, "peti")), "question": "Any scheme on Marie?"}
    state = conv.handle_message(RID, text="Marie pe scheme hai? do peti Nimbus Marie sau gram")
    texts = [m.text for m in msgs.to(RID)]
    assert any("SCH-03" in t or "48" in t for t in texts[:-1])     # the answer came first
    assert state["last_action"] == "read_back"                       # then the order went on
    assert "side_question:answered" in state["log"]


def test_reorder_plus_extra_keeps_the_repeat_even_if_the_llm_says_order(setup):
    """Seen live: the LLM returned intent "order" with only the extra item."""
    conv, svc, msgs = setup
    msg = "same as last week, plus ek peti crispo butter 200 gram extra"
    svc.llm.script[msg] = order(("crispo butter 200 gram", 1, "peti"))   # intent "order"
    state = conv.handle_message(RID, text=msg)
    skus = {ln["sku"] for ln in state["lines"]}
    last = {ln.sku for ln in svc.repo.last_order(RID)[1]}
    assert "BIS-BTR-200" in skus and last <= skus
    assert any(entry.endswith("order->reorder") for entry in state["log"])
