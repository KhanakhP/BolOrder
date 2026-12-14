"""Telegram front end (python-telegram-bot 21+).

    python bot/telegram_bot.py                 # long polling, for your laptop
    WEBHOOK_URL=https://<app>.onrender.com python bot/telegram_bot.py   # webhook, for Render

Retailers link their Telegram account once with /register R-014 (demo convenience; in a
real deployment the distributor would register numbers). The owner's chat is
TELEGRAM_OWNER_CHAT_ID; only that chat may press Approve / Reject.
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from telegram import Update  # noqa: E402
from telegram.ext import (  # noqa: E402
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from bolorder.audio import to_wav16k  # noqa: E402
from bolorder.conversation import Conversation  # noqa: E402
from bolorder.runtime import build_conversation  # noqa: E402

log = logging.getLogger("bolorder.bot")
HELP = ("Send your order as a voice note or a message, e.g. 'do peti Suraj Premium Kadak "
        "aadha kilo'. First link your shop with /register <shop id>, e.g. /register R-014.")


class Handlers:
    def __init__(self, conv: Conversation) -> None:
        self.conv = conv
        self.repo = conv.svc.repo
        self.owner = str(conv.svc.owner_chat_id or "")

    def _retailer(self, update: Update):
        return self.repo.retailer_by_telegram(str(update.effective_user.id))

    async def start(self, update: Update, _: ContextTypes.DEFAULT_TYPE) -> None:
        await update.message.reply_text(HELP)

    async def register(self, update: Update, ctx: ContextTypes.DEFAULT_TYPE) -> None:
        rid = (ctx.args or [""])[0].upper()
        if self.repo.link_telegram(rid, str(update.effective_user.id)):
            shop = self.repo.retailer(rid)
            await update.message.reply_text(f"Linked to {shop.shop_name} ({rid}). {HELP}")
        else:
            await update.message.reply_text("Unknown shop id. Example: /register R-014")

    async def text(self, update: Update, _: ContextTypes.DEFAULT_TYPE) -> None:
        r = self._retailer(update)
        if r is None:
            await update.message.reply_text(HELP)
            return
        await asyncio.to_thread(self.conv.handle_message, r.retailer_id,
                                text=update.message.text)

    async def voice(self, update: Update, _: ContextTypes.DEFAULT_TYPE) -> None:
        r = self._retailer(update)
        if r is None:
            await update.message.reply_text(HELP)
            return
        media = update.message.voice or update.message.audio
        tg_file = await media.get_file()
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "note.ogg"
            await tg_file.download_to_drive(str(src))
            wav = await asyncio.to_thread(to_wav16k, src, Path(d) / "note.wav")
            await asyncio.to_thread(self.conv.handle_message, r.retailer_id, audio_path=wav)

    async def button(self, update: Update, _: ContextTypes.DEFAULT_TYPE) -> None:
        q = update.callback_query
        await q.answer()
        data = q.data or ""
        if data.startswith("confirm:"):
            r = self._retailer(update)
            if r is not None:
                await asyncio.to_thread(self.conv.press_confirm, r.retailer_id,
                                        data == "confirm:yes")
        elif data.startswith("owner:"):
            if str(update.effective_chat.id) != self.owner:
                await q.edit_message_reply_markup(None)
                return
            _, decision, draft_id = data.split(":", 2)
            try:
                await asyncio.to_thread(self.conv.owner_decision, draft_id, decision)
                await q.edit_message_text(f"{q.message.text}\n\nDecision: {decision}")
            except (KeyError, ValueError) as e:
                await q.edit_message_text(f"{q.message.text}\n\n{e}")


async def on_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Network blips while polling are retried by the library: one line, no traceback.
    Anything else is a real bug: log it in full."""
    from telegram.error import NetworkError, TimedOut

    err = context.error
    if isinstance(err, (NetworkError, TimedOut)):
        log.warning("Telegram network error (retrying): %s", err)
    else:
        log.error("Unhandled error for update %s", update, exc_info=err)


def build_app(conv: Conversation | None = None) -> Application:
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    h = Handlers(conv or build_conversation())
    app = Application.builder().token(token).build()
    app.add_handler(CommandHandler(["start", "help"], h.start))
    app.add_handler(CommandHandler("register", h.register))
    app.add_handler(MessageHandler(filters.VOICE | filters.AUDIO, h.voice))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, h.text))
    app.add_handler(CallbackQueryHandler(h.button))
    app.add_error_handler(on_error)
    return app


def main() -> None:
    from dotenv import load_dotenv

    load_dotenv()
    logging.basicConfig(level=logging.INFO)
    app = build_app()
    webhook = os.getenv("WEBHOOK_URL")
    if webhook:
        port = int(os.getenv("PORT", "8080"))
        app.run_webhook(listen="0.0.0.0", port=port, url_path="telegram",
                        webhook_url=f"{webhook.rstrip('/')}/telegram",
                        secret_token=os.getenv("WEBHOOK_SECRET"))
    else:
        app.run_polling()


if __name__ == "__main__":
    main()
