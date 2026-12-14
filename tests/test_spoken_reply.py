"""The read-back text keeps the full list; the voice reply says only item count and total."""

from __future__ import annotations

from bolorder.conversation import Conversation
from bolorder.fmt import rupees_spoken, spoken_read_back
from bolorder.matching import ProductMatcher
from bolorder.matching.docs import DocumentIndex
from bolorder.messaging import RecordingMessenger
from bolorder.tools import Services
from tests.conftest import DATA
from tests.fakes import TODAY, ScriptedLLM, order

CLEAR = "do peti suraj premium kadak aadha kilo aur paanch darjan nimbus marie sau gram"
SCRIPT = {CLEAR: order(("suraj premium kadak aadha kilo", 2, "peti"),
                       ("nimbus marie sau gram", 5, "darjan"))}


def test_rupees_are_spoken_with_paise_not_a_decimal_point():
    assert rupees_spoken(5824.8, "paise", "rupees") == "5824 rupees 80 paise"
    assert rupees_spoken(1229, "paise", "rupees") == "1229 rupees"
    assert rupees_spoken(21409.25, "पैसे", "रुपये") == "21409 रुपये 25 पैसे"


def test_spoken_summary_in_each_language():
    assert spoken_read_back("hi", 2, 5824.8).startswith("आपके ऑर्डर में 2 आइटम हैं, कुल 5824 रुपये 80 पैसे")
    assert "2 આઇટમ" in spoken_read_back("gu", 2, 5824.8)
    assert spoken_read_back("hi", 1, 100).startswith("आपके ऑर्डर में 1 आइटम है,")
    assert spoken_read_back("en", 1, 100).startswith("Your order has 1 item, total 100 rupees.")


def test_read_back_voice_is_short_and_text_is_full(repo, tmp_path):
    spoken = []

    def tts(text, language):
        spoken.append((text, language))
        return str(tmp_path / "reply.ogg")

    msgs = RecordingMessenger()
    svc = Services(repo=repo, matcher=ProductMatcher(repo.products(),
                                                     history=repo.purchased_skus),
                   llm=ScriptedLLM(SCRIPT), messenger=msgs, tts=tts,
                   docs=DocumentIndex(DATA / "circulars"), owner_chat_id="OWNER",
                   today=lambda: TODAY, units_csv=str(DATA / "units.csv"),
                   invoice_dir=str(tmp_path / "invoices"))
    state = Conversation(svc).handle_message("R-014", text=CLEAR)
    sent = msgs.to("R-014")[-1]
    assert sent.text.startswith("Please check your order:") and sent.text.count("\n- ") == 2
    assert sent.audio_path
    voice, lang = spoken[-1]
    total = state["total"]
    assert voice == spoken_read_back(lang, 2, total)
    assert len(voice) < len(sent.text)
