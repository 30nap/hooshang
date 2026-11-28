"""Shared pytest fixtures for Hooshang group game & entertainment bot tests."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest
from telebot import TeleBot

from app.bot import BotContext, create_bot
from app.config import Settings
from app.database import Database


@pytest.fixture()
def settings(tmp_path: Path) -> Settings:
    db_file = tmp_path / "test_hooshang.db"
    return Settings(
        telegram_bot_token="123456:TEST_TOKEN",
        webhook_url="https://example.pythonanywhere.com",
        webhook_secret="super-secret-hook",
        database_url=f"sqlite:///{db_file}",
        default_language="fa",
        bot_username="HooshangTestBot",
        daily_reward_coins=100,
        starter_coins=200,
        game_turn_timeout_seconds=60,
        game_lobby_timeout_seconds=300,
        gemini_api_key="",
    )


@pytest.fixture()
def db(settings: Settings) -> Database:
    database = Database(settings.database_url)
    database.init_db()
    yield database
    database.close()


@pytest.fixture()
def bot_bundle(settings: Settings, db: Database) -> tuple[TeleBot, BotContext]:
    bot, ctx = create_bot(settings, db)
    sent_counter = {"id": 1000}

    def _fake_send_message(**kwargs):
        sent_counter["id"] += 1
        msg = MagicMock()
        msg.message_id = sent_counter["id"]
        msg.chat = MagicMock(id=kwargs["chat_id"], type="supergroup", title="Test Group")
        msg.text = kwargs.get("text", "")
        return msg

    bot.send_message = MagicMock(side_effect=_fake_send_message)
    bot.edit_message_text = MagicMock(return_value=True)
    bot.edit_message_reply_markup = MagicMock(return_value=True)
    bot.answer_callback_query = MagicMock(return_value=True)
    bot.get_me = MagicMock(return_value=MagicMock(id=999999, username="HooshangTestBot"))
    bot.get_chat_member = MagicMock(return_value=MagicMock(status="member"))
    return bot, ctx
