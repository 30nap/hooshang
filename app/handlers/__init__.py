"""Handler registration entrypoint assembling common, games, and entertainment modules."""

from __future__ import annotations

from typing import TYPE_CHECKING

from telebot import TeleBot

from app.handlers.common import register_common_handlers
from app.handlers.entertainment import register_entertainment_handlers
from app.handlers.games import register_game_handlers

if TYPE_CHECKING:
    from app.bot import BotContext


def register_all_handlers(bot: TeleBot, ctx: BotContext) -> None:
    """Attach all message and callback handlers to the TeleBot instance in priority order."""
    register_common_handlers(bot, ctx)
    register_game_handlers(bot, ctx)
    register_entertainment_handlers(bot, ctx)
