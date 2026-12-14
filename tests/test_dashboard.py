"""The owner dashboard approves a conversation that the bot paused, through the shared
database and checkpoint files."""

import sqlite3
from pathlib import Path

import pytest

from bolorder.conversation import Conversation
from bolorder.db import Repo
from bolorder.matching import ProductMatcher
from bolorder.matching.docs import DocumentIndex
from bolorder.messaging import RecordingMessenger
from bolorder.tools import Services
from tests.conftest import DATA
from tests.fakes import TODAY, ScriptedLLM, order

ROOT = Path(__file__).resolve().parents[1]
OIL = "das peti swarn singdana tel pandrah litre"


@pytest.fixture(autouse=True)
def _fresh_streamlit_cache():
    """The dashboard caches its conversation with st.cache_resource; without clearing it,
    a second test would see the first test's database."""
    st = pytest.importorskip("streamlit")
    st.cache_resource.clear()
    yield
    st.cache_resource.clear()


def test_dashboard_approve_resumes_paused_conversation(tmp_path, monkeypatch):
    pytest.importorskip("streamlit")
    from langgraph.checkpoint.sqlite import SqliteSaver
    from streamlit.testing.v1 import AppTest

    db_url = f"sqlite:///{tmp_path / 'shared.db'}"
    ckpt = str(tmp_path / "ckpt.db")
    repo = Repo(db_url)
    repo.load_csv_dir(DATA)
    svc = Services(repo=repo, matcher=ProductMatcher(repo.products()),
                   llm=ScriptedLLM({OIL: order(("swarn singdana tel pandrah litre", 10, "peti"))}),
                   messenger=RecordingMessenger(), docs=DocumentIndex(DATA / "circulars"),
                   owner_chat_id="OWNER", today=lambda: TODAY,
                   units_csv=str(DATA / "units.csv"), invoice_dir=str(tmp_path))
    bot_side = Conversation(svc, SqliteSaver(sqlite3.connect(ckpt, check_same_thread=False)))
    draft = bot_side.handle_message("R-001", text=OIL)["draft_id"]
    assert bot_side.pending("R-001")["kind"] == "owner"

    monkeypatch.chdir(ROOT)
    for k, v in {"DATABASE_URL": db_url, "CHECKPOINT_DB": ckpt, "PROFILE": "lite",
                 "LLM_MODELS": "fake-provider/none", "VOICE_REPLIES": "0",
                 "TELEGRAM_BOT_TOKEN": "", "TELEGRAM_OWNER_CHAT_ID": "OWNER"}.items():
        monkeypatch.setenv(k, v)
    at = AppTest.from_file(str(ROOT / "dashboard" / "app.py"), default_timeout=60).run()
    assert not at.exception, at.exception
    at.button(key=f"{draft}-ok").click().run()
    assert not at.exception, at.exception

    assert Repo(db_url).order(draft)[0].owner_decision == "approved"
    assert bot_side.pending("R-001")["kind"] == "confirm"


def test_dashboard_approve_keeps_the_unit_the_shop_said(tmp_path, monkeypatch):
    """10 single tins (dabba) must stay 10 units, not become 10 cases of 4."""
    pytest.importorskip("streamlit")
    from langgraph.checkpoint.sqlite import SqliteSaver
    from streamlit.testing.v1 import AppTest

    msg = "das dabba swarn singdana tel paanch litre"
    db_url = f"sqlite:///{tmp_path / 'shared.db'}"
    ckpt = str(tmp_path / "ckpt.db")
    repo = Repo(db_url)
    repo.load_csv_dir(DATA)
    svc = Services(repo=repo, matcher=ProductMatcher(repo.products()),
                   llm=ScriptedLLM({msg: order(("swarn singdana tel paanch litre", 10, "dabba"))}),
                   messenger=RecordingMessenger(), docs=DocumentIndex(DATA / "circulars"),
                   owner_chat_id="OWNER", today=lambda: TODAY,
                   units_csv=str(DATA / "units.csv"), invoice_dir=str(tmp_path))
    bot_side = Conversation(svc, SqliteSaver(sqlite3.connect(ckpt, check_same_thread=False)))
    draft = bot_side.handle_message("R-001", text=msg)["draft_id"]     # over credit
    assert bot_side.pending("R-001")["kind"] == "owner"

    monkeypatch.chdir(ROOT)
    for k, v in {"DATABASE_URL": db_url, "CHECKPOINT_DB": ckpt, "PROFILE": "lite",
                 "LLM_MODELS": "fake-provider/none", "VOICE_REPLIES": "0",
                 "TELEGRAM_BOT_TOKEN": "", "TELEGRAM_OWNER_CHAT_ID": "OWNER"}.items():
        monkeypatch.setenv(k, v)
    at = AppTest.from_file(str(ROOT / "dashboard" / "app.py"), default_timeout=60).run()
    assert not at.exception, at.exception
    assert at.selectbox(key=f"{draft}-unit0").value == "unit"
    at.button(key=f"{draft}-ok").click().run()
    assert not at.exception, at.exception
    _, lines = Repo(db_url).order(draft)
    assert [(ln.sku, ln.units) for ln in lines] == [("OIL-GNT-5000", 10)]
