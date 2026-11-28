"""Local development polling entrypoint (`python -m app.main`)."""

from __future__ import annotations

import logging

from app.bot import create_bot, setup_bot_commands
from app.config import get_settings
from app.database import Database

logger = logging.getLogger(__name__)


def main() -> None:
    """Initialize SQLite/DB, clear any active webhook, and run local polling."""
    settings = get_settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )

    db = Database(settings.database_url)
    db.init_db()

    bot, _ = create_bot(settings, db)
    try:
        bot.remove_webhook()
    except Exception as exc:  # noqa: BLE001 - non-fatal in offline environments
        logger.warning("Could not remove webhook before polling: %s", exc)

    setup_bot_commands(bot, settings.default_language)
    logger.info("Starting Hooshang Group Game & Entertainment Bot (polling mode)...")
    try:
        bot.infinity_polling(timeout=30, long_polling_timeout=30, skip_pending=True)
    finally:
        db.close()


if __name__ == "__main__":
    main()
