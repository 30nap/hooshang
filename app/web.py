"""Flask WSGI webhook application compatible with PythonAnywhere free tier."""

from __future__ import annotations

import logging
import secrets
from typing import Any

from flask import Flask, jsonify, request
from telebot import TeleBot
from telebot.types import Update

from app.bot import create_bot
from app.config import Settings, get_settings
from app.database import Database

logger = logging.getLogger(__name__)


def create_app(
    *,
    settings: Settings | None = None,
    db: Database | None = None,
    bot: TeleBot | None = None,
) -> Flask:
    """Create and configure the Flask WSGI app serving Telegram webhooks."""
    cfg = settings or get_settings()
    logging.basicConfig(
        level=getattr(logging, cfg.log_level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )

    database = db or Database(cfg.database_url)
    database.init_db()

    if bot is None:
        tele_bot, _ = create_bot(cfg, database)
    else:
        tele_bot = bot

    flask_app = Flask(__name__)
    flask_app.config["HOOSHANG_SETTINGS"] = cfg
    flask_app.config["HOOSHANG_DB"] = database
    flask_app.config["HOOSHANG_BOT"] = tele_bot

    @flask_app.get("/")
    def healthcheck() -> tuple[Any, int]:
        return jsonify({"status": "ok", "service": "hooshang-group-games"}), 200

    @flask_app.post("/webhook/<hook_secret>")
    def telegram_webhook(hook_secret: str) -> tuple[str, int]:
        expected_path = cfg.resolved_webhook_path_secret
        if not secrets.compare_digest(hook_secret, expected_path):
            return "Forbidden", 403

        if cfg.webhook_secret:
            header_secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
            if not secrets.compare_digest(header_secret, cfg.webhook_secret):
                return "Forbidden", 403

        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return "Invalid JSON payload", 400

        try:
            update = Update.de_json(payload)
            if update is not None:
                tele_bot.process_new_updates([update])
        except Exception:
            logger.exception("Unhandled exception processing Telegram webhook update")

        return "OK", 200

    return flask_app
