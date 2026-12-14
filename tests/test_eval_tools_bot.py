import asyncio
import json
import sys
from pathlib import Path

import httpx
import pytest

from bolorder import tools
from bolorder.evaluation import NoteResult, observed_action, summarize, wer
from bolorder.labels import validate_dir
from bolorder.matching import ProductMatcher
from bolorder.messaging import RecordingMessenger, TelegramMessenger
from bolorder.tools import Services
from tests.conftest import DATA
from tests.fakes import TODAY, ScriptedLLM, order

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "eval" / "label_examples"


# ---------------------------------------------------------------- metrics

def test_wer_ignores_script_and_counts_edits():
    assert wer("kadak chai do peti", "कड़क चाय दो पेटी") == 0.0
    assert wer("do peti marie", "do marie") == pytest.approx(1 / 3)
    assert wer("", "") == 0.0


def r(nid, exp, obs, exp_lines, obs_lines):
    return NoteResult(nid, "x", exp, obs, exp_lines, obs_lines)


def test_summary_metrics():
    results = [
        r("1", "confirm", "confirm", [("A", 24)], [("A", 24)]),            # perfect
        r("2", "confirm", "confirm", [("A", 24)], [("B", 24)]),            # false confirm
        r("3", "confirm", "clarify", [("A", 24)], []),                     # unnecessary ask
        r("4", "clarify", "confirm", [], [("C", 6)]),                      # false confirm
        r("5", "answer_question", "answer_question", [], []),
    ]
    m = summarize(results)
    assert m.action_accuracy == pytest.approx(3 / 5)
    assert m.exact_order_match == pytest.approx(1 / 3)
    assert m.false_confirm_rate == pytest.approx(2 / 3)
    assert m.unnecessary_clarification_rate == pytest.approx(1 / 3)
    assert m.line_precision == pytest.approx(1 / 3) and m.line_recall == pytest.approx(1 / 3)


def test_observed_action_mapping():
    assert observed_action({"pending": {"kind": "confirm"}}) == "confirm"
    assert observed_action({"pending": {"kind": "owner"}}) == "owner_approval"
    assert observed_action({"pending": {"kind": "retailer_reply"},
                            "last_action": "ask_repeat"}) == "ask_repeat"
    assert observed_action({"pending": None, "outcome": "answered"}) == "answer_question"


def test_run_e2e_on_the_two_example_labels(repo):
    sys.path.insert(0, str(ROOT / "eval"))
    from run_e2e import run_notes

    labels, problems = validate_dir(EXAMPLES)
    assert problems == []
    transcripts = {lab.note_id: lab.reference_transcript for lab in labels}
    llm = ScriptedLLM({
        transcripts["vn_017"]: order(("Suraj chai", 2, "peti")),
        transcripts["vn_018"]: order(("Suraj premium kadak aadha kilo", 2, "peti"),
                                     ("Nimbus Marie sau gram wala", 5, "darjan"),
                                     hint="kal tak"),
    })
    results = {x.note_id: x for x in run_notes(labels, transcripts, llm, DATA)}
    assert results["vn_017"].observed_action == "clarify"
    assert results["vn_018"].observed_action == "confirm" and results["vn_018"].lines_match
    m = summarize(list(results.values()))
    assert m.action_accuracy == 1.0 and m.false_confirm_rate == 0.0


# ---------------------------------------------------------------- MCP server

@pytest.fixture
def svc(repo, tmp_path):
    return Services(repo=repo, matcher=ProductMatcher(repo.products()), llm=ScriptedLLM({}),
                    messenger=RecordingMessenger(), owner_chat_id="OWNER",
                    today=lambda: TODAY, units_csv=str(DATA / "units.csv"),
                    invoice_dir=str(tmp_path))


def test_mcp_server_lists_and_calls_tools(svc):
    sys.path.insert(0, str(ROOT))
    from mcp_server.server import create_server

    server = create_server(svc)
    names = {t.name for t in asyncio.run(server.list_tools())}
    assert len(names) == 11 and "add_alias" not in names and "confirm_order" in names
    assert "add_alias" in {t.name for t in asyncio.run(create_server(svc, True).list_tools())}

    result = asyncio.run(server.call_tool("quote_line", {"sku": "TEA-PRM-500", "qty": 1,
                                                         "unit": "peti",
                                                         "retailer_id": "R-014"}))
    payload = json.loads(result.content[0].text)
    assert payload["units"] == 24 and payload["sku"] == "TEA-PRM-500"


def test_tools_reject_bad_input(svc):
    with pytest.raises(tools.ToolError):
        tools.quote_line(svc, "TEA-PRM-500", 1, "bori", "R-014")
    with pytest.raises(tools.ToolError):
        tools.get_product(svc, "NOPE")
    with pytest.raises(tools.ToolError):
        tools.create_draft_order(svc, "R-014", [])


def test_owner_notification_has_buttons(svc):
    q = tools.quote_line(svc, "TEA-PRM-500", 1, "peti", "R-014")
    draft = tools.create_draft_order(svc, "R-014", [q], pending_approval=True)
    tools.request_owner_approval(svc, draft["draft_id"], "over credit")
    (msg,) = svc.messenger.to("OWNER")
    assert "over credit" in msg.text and msg.buttons[1][1].startswith("owner:reject:")


# ---------------------------------------------------------------- Telegram client

def test_telegram_messenger_sends_text_buttons_voice_and_file(tmp_path):
    calls = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append((req.url.path.rsplit("/", 1)[-1], req.content))
        return httpx.Response(200, json={"ok": True})

    voice, pdf = tmp_path / "v.ogg", tmp_path / "i.pdf"
    voice.write_bytes(b"OggS")
    pdf.write_bytes(b"%PDF")
    m = TelegramMessenger("T", client=httpx.Client(transport=httpx.MockTransport(handler)))
    m.send("42", "hello", audio_path=str(voice), buttons=[("Confirm", "confirm:yes")],
           document_path=str(pdf))
    assert [c[0] for c in calls] == ["sendMessage", "sendVoice", "sendDocument"]
    assert b"confirm%3Ayes" in calls[0][1] and b"OggS" in calls[1][1]


def test_bot_module_builds_handlers(monkeypatch, svc):
    pytest.importorskip("telegram")
    sys.path.insert(0, str(ROOT))
    from bolorder.conversation import Conversation
    from bot.telegram_bot import build_app

    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123456:TEST")
    app = build_app(Conversation(svc))
    assert len(app.handlers[0]) == 5
    assert len(app.error_handlers) == 1


def test_bot_error_handler_keeps_network_blips_short(caplog):
    pytest.importorskip("telegram")
    import asyncio
    from types import SimpleNamespace

    sys.path.insert(0, str(ROOT))
    from telegram.error import NetworkError

    from bot.telegram_bot import on_error

    caplog.set_level("WARNING")
    asyncio.run(on_error(None, SimpleNamespace(error=NetworkError("httpx.ReadError"))))
    asyncio.run(on_error(None, SimpleNamespace(error=ValueError("real bug"))))
    warn, err = caplog.records
    assert warn.levelname == "WARNING" and warn.exc_info is None
    assert err.levelname == "ERROR" and err.exc_info is not None


def test_check_answer_needs_every_fact_and_no_forbidden_one():
    from bolorder.evaluation import check_answer

    reply = "Haan, Nimbus Marie 100 g par 48 lene par 4 packet free (SCH-03)."
    assert check_answer(reply, ["48|४८", "free|मुफ्त"], [])
    assert not check_answer(reply, ["48", "12"], [])
    assert not check_answer(reply, ["48"], ["SCH-03"])


def test_answer_facts_only_on_questions():
    from bolorder.labels import Expected

    Expected(action="answer_question", answer_must=["3%"])
    with pytest.raises(ValueError):
        Expected(action="confirm", lines=[{"sku": "BIS-MAR-100", "qty": 1, "unit": "case"}],
                 answer_must=["3%"])
