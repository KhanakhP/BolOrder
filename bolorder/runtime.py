"""Build the real Services and Conversation from settings (used by the bot, dashboard, MCP)."""

from __future__ import annotations

import atexit
import logging
import os
import sqlite3
from pathlib import Path

from bolorder.config import Settings, load_settings
from bolorder.conversation import Conversation
from bolorder.db import Repo, is_postgres, libpq_url
from bolorder.llm.client import LLMClient
from bolorder.matching.docs import DocumentIndex
from bolorder.matching.matcher import ProductMatcher
from bolorder.messaging import ConsoleMessenger, TelegramMessenger
from bolorder.tools import Services

log = logging.getLogger(__name__)


def build_services(settings: Settings | None = None, data_dir: str = "data",
                   messenger=None) -> Services:
    settings = settings or load_settings()
    repo = Repo(settings.database_url)
    if not repo.products():
        log.info("empty database: loading %s", data_dir)
        repo.load_csv_dir(data_dir)

    encoder = None
    if settings.use_local_embeddings:
        from bolorder.matching.embed import load_encoder

        encoder = load_encoder()
    matcher = ProductMatcher(repo.products(), repo.aliases(), encoder=encoder,
                             history=repo.purchased_skus)

    if messenger is None:
        messenger = TelegramMessenger(settings.telegram_bot_token) \
            if settings.telegram_bot_token else ConsoleMessenger()

    def stt(wav_path: str, language: str):
        from bolorder.stt import get_engine

        return get_engine(settings.stt_engine_for(language)).transcribe(wav_path, language)

    def tts(text: str, language: str) -> str | None:
        if os.getenv("VOICE_REPLIES", "1") == "0":
            return None
        from bolorder.tts import get_engine

        return get_engine(settings.tts_engine_for(language)).speak(text, language)

    circulars = Path(data_dir) / "circulars"
    return Services(repo=repo, matcher=matcher, llm=LLMClient(), messenger=messenger,
                    settings=settings,
                    docs=DocumentIndex(circulars) if circulars.exists() else None,
                    stt=stt, tts=tts, owner_chat_id=settings.telegram_owner_chat_id,
                    units_csv=str(Path(data_dir) / "units.csv"))


def checkpoint_target(checkpoint_db: str | None = None) -> str:
    """Where paused conversations are kept: CHECKPOINT_DB, else DATABASE_URL when that is
    Postgres (one Neon database holds both), else a local SQLite file."""
    if checkpoint_db:
        return checkpoint_db
    if os.getenv("CHECKPOINT_DB"):
        return os.environ["CHECKPOINT_DB"]
    if is_postgres(os.getenv("DATABASE_URL")):
        return os.environ["DATABASE_URL"]
    return "checkpoints.db"


def make_checkpointer(target: str):
    """SQLite file or Postgres URL -> a LangGraph checkpointer. Postgres uses a small pool
    that checks each connection before use, because hosted Postgres (Neon) closes idle ones."""
    if is_postgres(target):
        from langgraph.checkpoint.postgres import PostgresSaver
        from psycopg.rows import dict_row
        from psycopg_pool import ConnectionPool

        pool = ConnectionPool(libpq_url(target), min_size=1, max_size=4, open=True,
                              check=ConnectionPool.check_connection,
                              kwargs={"autocommit": True, "prepare_threshold": 0,
                                      "row_factory": dict_row})
        atexit.register(pool.close)  # otherwise the pool's threads hold up exit for seconds
        saver = PostgresSaver(pool)
        saver.setup()  # creates or migrates its tables; safe to run on every start
        return saver
    from langgraph.checkpoint.sqlite import SqliteSaver

    return SqliteSaver(sqlite3.connect(target, check_same_thread=False))


def build_conversation(svc: Services | None = None,
                       checkpoint_db: str | None = None) -> Conversation:
    """A Conversation whose paused threads survive restarts (SQLite or Postgres checkpoints)."""
    svc = svc or build_services()
    return Conversation(svc, make_checkpointer(checkpoint_target(checkpoint_db)))
