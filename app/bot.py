"""TeleBot factory, shared runtime context, and handler registration."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from telebot import TeleBot, apihelper

from app.config import Settings, apply_proxy_env
from app.database import Database
from app.games import GameRegistry, build_game_registry
from app.handlers import register_all_handlers
from app.keyboards import get_bot_commands
from app.services.optional_ai import OptionalAIClient

logger = logging.getLogger(__name__)


@dataclass
class BotContext:
    """Shared dependency container passed to all bot handlers."""

    settings: Settings
    db: Database
    registry: GameRegistry
    ai_client: OptionalAIClient
    bot_username: str | None = None


def resolve_bot_username(bot: TeleBot, ctx: BotContext) -> str | None:
    """Lazily fetch and cache bot username when not specified in settings."""
    if ctx.bot_username:
        return ctx.bot_username
    try:
        me = bot.get_me()
        if getattr(me, "username", None):
            ctx.bot_username = str(me.username)
    except Exception as exc:  # noqa: BLE001 - non-fatal convenience lookup
        logger.debug("Could not resolve bot username via get_me: %s", exc)
    return ctx.bot_username


def create_bot(settings: Settings, db: Database) -> tuple[TeleBot, BotContext]:
    """Create a synchronous, WSGI-safe TeleBot instance with all handlers registered."""
    apply_proxy_env(settings)
    if settings.proxy_url:
        apihelper.proxy = {"http": settings.proxy_url, "https": settings.proxy_url}

    bot = TeleBot(
        token=settings.telegram_bot_token,
        parse_mode="HTML",
        threaded=False,
    )
    ctx = BotContext(
        settings=settings,
        db=db,
        registry=build_game_registry(),
        ai_client=OptionalAIClient(
            api_key=settings.gemini_api_key,
            model=settings.gemini_chat_model,
        ),
        bot_username=settings.bot_username,
    )
    register_all_handlers(bot, ctx)
    return bot, ctx


def setup_bot_commands(bot: TeleBot, lang: str = "fa") -> None:
    """Register Telegram slash commands menu cleanly (non-fatal on network failure)."""
    try:
        bot.set_my_commands(get_bot_commands(lang))
    except Exception as exc:  # noqa: BLE001 - startup convenience only
        logger.warning("Could not set bot commands: %s", exc)
