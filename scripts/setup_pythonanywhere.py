"""One-shot PythonAnywhere setup helper: initialize database, commands, and Telegram webhook."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.bot import create_bot, setup_bot_commands
from app.config import get_settings
from app.database import Database


def main() -> int:
    settings = get_settings()
    db = Database(settings.database_url)
    db.init_db()
    print(f"[OK] Database initialized: {settings.database_url}")

    bot, _ = create_bot(settings, db)
    setup_bot_commands(bot, settings.default_language)
    print("[OK] Telegram bot commands registered.")

    webhook_url = settings.full_webhook_url
    if not webhook_url:
        print("[ERROR] WEBHOOK_URL is not set in .env (e.g. https://yourusername.pythonanywhere.com)")
        return 1

    ok = bot.set_webhook(
        url=webhook_url,
        secret_token=settings.webhook_secret or None,
        drop_pending_updates=True,
    )
    info = bot.get_webhook_info()
    print(f"[{'OK' if ok else 'FAIL'}] set_webhook -> {webhook_url}")
    print(f"Webhook info: url={info.url!r}, pending_updates={info.pending_update_count}")
    db.close()
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
