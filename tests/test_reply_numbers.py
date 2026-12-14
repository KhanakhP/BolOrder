"""The reply writer may reword a message but not change its numbers; money is printed exactly."""

from __future__ import annotations

import pytest

from bolorder.conversation import Conversation
from bolorder.fmt import money
from bolorder.graph import numbers_in, numbers_kept
from bolorder.matching import ProductMatcher
from bolorder.matching.docs import DocumentIndex
from bolorder.messaging import RecordingMessenger
from bolorder.tools import Services
from tests.conftest import DATA
from tests.fakes import TODAY, ScriptedLLM, order

FACTS = ("Please check your order:\n- Nimbus Marie 100g: 96 units + 8 free, Rs 844.8\n"
         "- Suraj Chai Premium Dust 500g: 48 units, Rs 4998.4\nTotal: Rs 5843.2\n"
         "Press Confirm, or tell me what to change.")
KEEP = (96, 8, 48, 5843.2)


def test_numbers_in_reads_indian_digits_and_commas():
    assert numbers_in("कुल Rs ५,८४३.२०, ૯૬ યુનિટ") == {5843.2, 96}
    assert numbers_in("Rs 21,409.25 and 1000ml") == {21409.25, 1000}


@pytest.mark.parametrize("reply", [
    FACTS,
    "आपका ऑर्डर: Nimbus Marie 100g - ९६ यूनिट + ८ फ्री; Suraj Chai Premium Dust 500g - 48 "
    "यूनिट। कुल Rs ५८४३.२। कृपया पुष्टि करें।",
    # per-line prices may be left out; the quantities and the total may not
    "1. Nimbus Marie 100g: 96 + 8 free\n2. Suraj Chai Premium Dust 500g: 48\nTotal Rs 5,843.20",
])
def test_rewording_that_keeps_the_numbers_passes(reply):
    assert numbers_kept(FACTS, reply, KEEP)


@pytest.mark.parametrize("reply", [
    "Nimbus Marie 100g: 96 units + 8 free. Suraj Chai 500g: 48 units. Total Rs 5843",  # rounded
    "Nimbus Marie 100g: 96 units. Suraj Chai 500g: 48 units. Total Rs 5843.2",  # free gone
    "Nimbus Marie 100g: 69 units + 8 free. Suraj Chai 500g: 48 units. Total Rs 5843.2",
    "Nimbus Marie 100g: 96 + 8 free, Suraj Chai 500g: 48. Total Rs 5843.2, 10% off",  # new
])
def test_changed_dropped_or_added_numbers_fail(reply):
    assert not numbers_kept(FACTS, reply, KEEP)


def test_money_keeps_paise_and_never_uses_exponents():
    assert money(844.8) == "844.8" and money(100) == "100"
    assert money(21409.25) == "21409.25"  # f"{x:g}" gives 21409.2
    assert money(1000000) == "1000000"  # f"{x:g}" gives 1e+06


CLEAR = "do peti suraj premium kadak aadha kilo aur paanch darjan nimbus marie sau gram"
SCRIPT = {CLEAR: order(("suraj premium kadak aadha kilo", 2, "peti"),
                       ("nimbus marie sau gram", 5, "darjan"))}


def _conv(repo, tmp_path, rewrite):
    msgs = RecordingMessenger()
    svc = Services(repo=repo, matcher=ProductMatcher(repo.products(),
                                                     history=repo.purchased_skus),
                   llm=ScriptedLLM(SCRIPT, rewrite=rewrite), messenger=msgs,
                   docs=DocumentIndex(DATA / "circulars"), owner_chat_id="OWNER",
                   today=lambda: TODAY, units_csv=str(DATA / "units.csv"),
                   invoice_dir=str(tmp_path / "invoices"))
    return Conversation(svc), msgs


def test_read_back_with_a_changed_quantity_is_sent_as_plain_facts(repo, tmp_path):
    conv, msgs = _conv(repo, tmp_path, rewrite=lambda f: f.replace("48 units", "84 units"))
    conv.handle_message("R-014", text=CLEAR)
    sent = msgs.to("R-014")[-1].text
    assert "48 units" in sent and "84 units" not in sent
    assert sent.startswith("Please check your order:")


def test_read_back_in_devanagari_digits_is_sent_as_written(repo, tmp_path):
    devanagari = str.maketrans("0123456789", "०१२३४५६७८९")
    conv, msgs = _conv(repo, tmp_path,
                       rewrite=lambda f: "कृपया देखें: " + f.translate(devanagari))
    conv.handle_message("R-014", text=CLEAR)
    assert msgs.to("R-014")[-1].text.startswith("कृपया देखें")
