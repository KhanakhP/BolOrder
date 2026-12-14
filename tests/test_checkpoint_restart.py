"""A conversation paused for the shop or the owner carries on after the process restarts.

Runs against a SQLite file always, and against Postgres when TEST_POSTGRES_URL is set, e.g.
  docker run -d -e POSTGRES_PASSWORD=test -p 55432:5432 postgres:16-alpine
  TEST_POSTGRES_URL=postgresql://postgres:test@127.0.0.1:55432/postgres \
    pytest tests/test_checkpoint_restart.py
"""

from __future__ import annotations

import os

import pytest

from bolorder.conversation import Conversation
from bolorder.db import is_postgres
from bolorder.matching import ProductMatcher
from bolorder.matching.docs import DocumentIndex
from bolorder.messaging import RecordingMessenger
from bolorder.runtime import checkpoint_target, make_checkpointer
from bolorder.tools import Services
from tests.conftest import DATA
from tests.fakes import TODAY, ScriptedLLM, order

SCRIPT = {
    "suraj chai do peti": order(("suraj chai", 2, "peti")),
    "aadha kilo wala premium kadak": order(("suraj premium kadak aadha kilo", 2, "peti")),
    "das peti swarn singdana tel pandrah litre": order(("swarn singdana tel pandrah litre",
                                                        10, "peti")),
}
PG_URL = os.getenv("TEST_POSTGRES_URL")


@pytest.fixture(params=["sqlite", "postgres"])
def target(request, tmp_path):
    if request.param == "postgres" and not PG_URL:
        pytest.skip("set TEST_POSTGRES_URL to run against Postgres")
    return PG_URL if request.param == "postgres" else str(tmp_path / "checkpoints.db")


def _process(repo, tmp_path, target):
    """Everything one bot process holds in memory, built from scratch."""
    msgs = RecordingMessenger()
    svc = Services(repo=repo, matcher=ProductMatcher(repo.products(),
                                                     history=repo.purchased_skus),
                   llm=ScriptedLLM(SCRIPT), messenger=msgs,
                   docs=DocumentIndex(DATA / "circulars"), owner_chat_id="OWNER",
                   today=lambda: TODAY, units_csv=str(DATA / "units.csv"),
                   invoice_dir=str(tmp_path / "invoices"))
    saver = make_checkpointer(target)
    return Conversation(svc, saver), saver, msgs


def _close(saver):
    pool = getattr(saver, "conn", None)
    if hasattr(pool, "close"):
        pool.close()


def test_clarify_question_survives_a_restart(repo, tmp_path, target):
    rid = "R-014"
    conv, saver, _ = _process(repo, tmp_path, target)
    state = conv.handle_message(rid, text="suraj chai do peti")
    assert state["pending"]["kind"] == "retailer_reply"
    _close(saver)
    del conv, saver  # the process stops

    conv, saver, msgs = _process(repo, tmp_path, target)  # a new process starts
    assert conv.pending(rid)["kind"] == "retailer_reply"
    state = conv.handle_message(rid, text="aadha kilo wala premium kadak")
    assert state["pending"]["kind"] == "confirm"
    assert state["lines"][0]["sku"] == "TEA-PRM-500"
    assert msgs.to(rid)[-1].text.startswith("Please check your order")
    _close(saver)


def test_owner_approval_survives_a_restart(repo, tmp_path, target):
    rid = "R-001"  # close to its credit limit, so the order goes to the owner
    conv, saver, _ = _process(repo, tmp_path, target)
    state = conv.handle_message(rid, text="das peti swarn singdana tel pandrah litre")
    assert state["pending"]["kind"] == "owner"
    draft_id = state["draft_id"]
    _close(saver)
    del conv, saver

    conv, saver, _ = _process(repo, tmp_path, target)
    state = conv.owner_decision(draft_id, "approve")
    assert state["pending"]["kind"] == "confirm"
    state = conv.press_confirm(rid, True)
    assert state["outcome"] == "confirmed"
    _close(saver)


def test_checkpoint_target_prefers_checkpoint_db_then_postgres_database_url(monkeypatch):
    monkeypatch.delenv("CHECKPOINT_DB", raising=False)
    monkeypatch.setenv("DATABASE_URL", "sqlite:///bolorder.db")
    assert checkpoint_target() == "checkpoints.db"
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@host/db")
    assert checkpoint_target() == "postgresql://u:p@host/db"
    monkeypatch.setenv("CHECKPOINT_DB", "/app/state/checkpoints.db")
    assert checkpoint_target() == "/app/state/checkpoints.db"
    assert checkpoint_target("x.db") == "x.db"
    assert not is_postgres("sqlite:///x.db") and is_postgres("postgres://u@h/d")
