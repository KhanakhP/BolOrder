"""Conversation manager: routes each incoming event to a new graph run or to the paused one.

The Telegram bot, the dashboard and the evaluation all go through this class, so the
rules for "is this a new order or an answer to our question?" live in one place.
"""

from __future__ import annotations

import uuid

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from bolorder.graph import build_graph
from bolorder.tools import Services


class Conversation:
    def __init__(self, svc: Services, checkpointer=None) -> None:
        self.svc = svc
        self.graph = build_graph(svc, checkpointer or InMemorySaver())

    # ------------------------------------------------------------ state
    @staticmethod
    def _config(thread_id: str) -> dict:
        return {"configurable": {"thread_id": thread_id}}

    def pending(self, retailer_id: str) -> dict | None:
        """The interrupt the retailer's conversation is paused on, if any."""
        thread = self.svc.repo.thread_for(retailer_id)
        if not thread:
            return None
        snapshot = self.graph.get_state(self._config(thread))
        for task in snapshot.tasks:
            for intr in task.interrupts:
                return intr.value
        return None

    def state(self, retailer_id: str) -> dict:
        thread = self.svc.repo.thread_for(retailer_id)
        if not thread:
            return {}
        values = dict(self.graph.get_state(self._config(thread)).values)
        values["pending"] = self.pending(retailer_id)
        return values

    def _resume(self, retailer_id: str, payload: dict) -> dict:
        thread = self.svc.repo.thread_for(retailer_id)
        self.graph.invoke(Command(resume=payload), self._config(thread))
        return self.state(retailer_id)

    # ------------------------------------------------------------ events
    def handle_message(self, retailer_id: str, text: str | None = None,
                       audio_path: str | None = None) -> dict:
        """A voice note or text from a retailer."""
        waiting = self.pending(retailer_id)
        if waiting and waiting["kind"] == "retailer_reply":
            return self._resume(retailer_id, {"text": text, "audio_path": audio_path})
        if waiting and waiting["kind"] == "confirm":   # anything but Confirm is a change
            return self._resume(retailer_id, {"confirm": False, "text": text,
                                              "audio_path": audio_path})
        retailer = self.svc.repo.retailer(retailer_id)
        if waiting and waiting["kind"] == "owner":
            self.svc.messenger.send(retailer.telegram_user_id or retailer_id,
                                    "Your earlier order is still with the owner for approval.")
            return self.state(retailer_id)

        thread = f"{retailer_id}:{uuid.uuid4().hex[:8]}"
        self.svc.repo.set_thread(retailer_id, thread)
        start = {"retailer_id": retailer_id, "chat_id": retailer.telegram_user_id or retailer_id,
                 "language": retailer.language, "text": text, "audio_path": audio_path,
                 "rounds": 0, "history": [], "draft_id": None, "owner_decision": None,
                 "confirmed": False, "order_id": None, "outcome": "", "last_action": ""}
        self.graph.invoke(start, self._config(thread))
        return self.state(retailer_id)

    def press_confirm(self, retailer_id: str, confirm: bool) -> dict:
        """The retailer pressed Confirm or Change under a read-back."""
        waiting = self.pending(retailer_id)
        if not waiting or waiting["kind"] != "confirm":
            return self.state(retailer_id)
        if confirm:
            return self._resume(retailer_id, {"confirm": True})
        retailer = self.svc.repo.retailer(retailer_id)
        self.svc.messenger.send(retailer.telegram_user_id or retailer_id,
                                "Sure. Tell me what to change (voice note or text).")
        return self.state(retailer_id)

    def owner_decision(self, draft_id: str, decision: str, lines: list[dict] | None = None,
                       aliases: list[dict] | None = None) -> dict:
        """decision: 'approve' or 'reject'. lines: optional edited [{sku, qty, unit}];
        aliases: optional [{alias, sku}] learned from the owner's corrections."""
        found = self.svc.repo.order(draft_id)
        if found is None:
            raise KeyError(draft_id)
        retailer_id = found[0].retailer_id
        waiting = self.pending(retailer_id)
        if not waiting or waiting["kind"] != "owner" or waiting["draft_id"] != draft_id:
            raise ValueError(f"order {draft_id} is not waiting for an owner decision")
        return self._resume(retailer_id, {"decision": decision, "lines": lines,
                                          "aliases": aliases})
