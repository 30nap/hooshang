"""Shared utilities: Jalali/Tehran time helpers, HTML formatting, admin checks, and safe Telegram messaging."""

from __future__ import annotations

import html
import logging
from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

import jdatetime
from telebot import TeleBot
from telebot.apihelper import ApiTelegramException
from telebot.types import InlineKeyboardMarkup, Message, User

logger = logging.getLogger(__name__)

TEHRAN_TZ = ZoneInfo("Asia/Tehran")
ANONYMOUS_ADMIN_USER_ID = 1087968824
MAX_TELEGRAM_MESSAGE_LENGTH = 4000

JALALI_WEEKDAYS: tuple[str, ...] = (
    "شنبه",
    "یک‌شنبه",
    "دوشنبه",
    "سه‌شنبه",
    "چهارشنبه",
    "پنج‌شنبه",
    "جمعه",
)

JALALI_MONTHS: tuple[str, ...] = (
    "فروردین",
    "اردیبهشت",
    "خرداد",
    "تیر",
    "مرداد",
    "شهریور",
    "مهر",
    "آبان",
    "آذر",
    "دی",
    "بهمن",
    "اسفند",
)

_ASCII_TO_PERSIAN_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
_PERSIAN_ARABIC_TO_ASCII_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def to_persian_digits(text: str) -> str:
    """Convert ASCII digits to Persian numerals."""
    return str(text).translate(_ASCII_TO_PERSIAN_DIGITS)


def to_ascii_digits(text: str) -> str:
    """Normalize Persian/Arabic numerals to ASCII digits."""
    return str(text).translate(_PERSIAN_ARABIC_TO_ASCII_DIGITS)


def format_num(value: float | str, lang: str = "fa") -> str:
    """Format a number in Persian numerals when lang=='fa', otherwise standard ASCII."""
    raw = str(value)
    return to_persian_digits(raw) if lang == "fa" else raw


def utcnow() -> datetime:
    """Return current timezone-aware UTC datetime."""
    return datetime.now(UTC)


def ensure_utc(dt: datetime | None) -> datetime | None:
    """Ensure a datetime retrieved from SQLite is timezone-aware UTC."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def to_tehran(dt: datetime) -> datetime:
    """Convert a datetime to Asia/Tehran timezone."""
    aware = ensure_utc(dt)
    assert aware is not None
    return aware.astimezone(TEHRAN_TZ)


def tehran_date_str(now: datetime | None = None) -> str:
    """Return YYYY-MM-DD string in Asia/Tehran timezone."""
    return to_tehran(now or utcnow()).date().isoformat()


def format_jalali_datetime(
    dt: datetime,
    *,
    include_time: bool = True,
    include_weekday: bool = True,
) -> str:
    """Format a UTC/aware datetime as a readable Jalali string in Asia/Tehran time."""
    tehran_dt = to_tehran(dt)
    jdt = jdatetime.datetime.fromgregorian(datetime=tehran_dt)
    month_name = JALALI_MONTHS[jdt.month - 1]
    weekday_name = JALALI_WEEKDAYS[jdt.weekday()]
    date_part = f"{jdt.day} {month_name} {jdt.year}"
    if include_weekday:
        date_part = f"{weekday_name} {date_part}"
    if include_time:
        date_part = f"{date_part}، {jdt.hour:02d}:{jdt.minute:02d}"
    return to_persian_digits(date_part)


def esc(text: Any) -> str:
    """Escape HTML special characters for Telegram HTML parse mode."""
    return html.escape(str(text), quote=False)


def display_name_from_user(user: User | None, fallback: str = "Player") -> str:
    """Extract a clean human display name from a Telegram User object."""
    if user is None:
        return fallback
    parts = [p for p in (getattr(user, "first_name", None), getattr(user, "last_name", None)) if p]
    if parts:
        return " ".join(parts).strip()[:80]
    username = getattr(user, "username", None)
    if username:
        return f"@{username}"[:80]
    return fallback


def user_mention(user_id: int, name: str) -> str:
    """Build an HTML clickable Telegram mention link."""
    return f'<a href="tg://user?id={int(user_id)}">{esc(name)}</a>'


def is_group_chat(chat_type: str | None) -> bool:
    """Return True for Telegram group or supergroup chats."""
    return chat_type in {"group", "supergroup"}


def is_chat_admin(bot: TeleBot, chat_id: int, user_id: int, chat_type: str | None = None) -> bool:
    """Return True if user is creator/admin of the group (or in private chat)."""
    if chat_type == "private":
        return True
    if user_id == ANONYMOUS_ADMIN_USER_ID:
        return True
    try:
        member = bot.get_chat_member(chat_id, user_id)
        return getattr(member, "status", None) in {"creator", "administrator"}
    except ApiTelegramException as exc:
        logger.debug("Admin check failed for chat=%s user=%s: %s", chat_id, user_id, exc)
        return False
    except Exception:  # noqa: BLE001 - safe defensive fallback
        return False


def progress_bar(ratio: float, length: int = 10) -> str:
    """Build a crisp Unicode progress bar for polls and compatibility meters."""
    clamped = max(0.0, min(1.0, ratio))
    filled = round(clamped * length)
    return "█" * filled + "░" * (length - filled)


def split_message(text: str, max_length: int = MAX_TELEGRAM_MESSAGE_LENGTH) -> list[str]:
    """Split a long Telegram message cleanly on paragraph/line/space boundaries."""
    if not text:
        return []
    if len(text) <= max_length:
        return [text]

    chunks: list[str] = []
    remaining = text
    while remaining:
        if len(remaining) <= max_length:
            chunks.append(remaining)
            break
        window = remaining[:max_length]
        split_at = -1
        for sep in ("\n\n", "\n", " "):
            idx = window.rfind(sep)
            if idx > max_length // 3:
                split_at = idx + len(sep)
                break
        if split_at == -1:
            split_at = max_length
        chunk = remaining[:split_at].rstrip()
        if chunk:
            chunks.append(chunk)
        remaining = remaining[split_at:].lstrip("\n")
    return chunks


def send_safe_message(
    bot: TeleBot,
    chat_id: int,
    text: str,
    *,
    reply_markup: InlineKeyboardMarkup | None = None,
    parse_mode: str | None = "HTML",
    reply_to_message_id: int | None = None,
) -> list[Message]:
    """Send HTML-safe split message(s), falling back to plain text if HTML fails."""
    chunks = split_message(text.strip() or "...")
    sent: list[Message] = []
    for index, chunk in enumerate(chunks):
        is_first = index == 0
        is_last = index == len(chunks) - 1
        kwargs: dict[str, Any] = {
            "chat_id": chat_id,
            "text": chunk,
            "reply_markup": reply_markup if is_last else None,
            "disable_web_page_preview": True,
        }
        if is_first and reply_to_message_id is not None:
            kwargs["reply_to_message_id"] = reply_to_message_id
        if parse_mode is not None:
            kwargs["parse_mode"] = parse_mode

        try:
            msg = bot.send_message(**kwargs)
        except ApiTelegramException as exc:
            if parse_mode is not None and "parse entities" in str(exc).lower():
                kwargs.pop("parse_mode", None)
                msg = bot.send_message(**kwargs)
            elif reply_to_message_id is not None and "message to be replied not found" in str(exc).lower():
                kwargs.pop("reply_to_message_id", None)
                msg = bot.send_message(**kwargs)
            else:
                raise
        sent.append(msg)
    return sent


def safe_edit_message(
    bot: TeleBot,
    chat_id: int,
    message_id: int,
    *,
    text: str | None = None,
    reply_markup: InlineKeyboardMarkup | None = None,
    parse_mode: str | None = "HTML",
) -> None:
    """Safely edit message text or markup, ignoring benign Telegram 'not modified' errors."""
    try:
        if text is not None:
            trimmed = text.strip()
            if len(trimmed) > MAX_TELEGRAM_MESSAGE_LENGTH:
                trimmed = trimmed[: MAX_TELEGRAM_MESSAGE_LENGTH - 3].rstrip() + "..."
            try:
                bot.edit_message_text(
                    text=trimmed,
                    chat_id=chat_id,
                    message_id=message_id,
                    reply_markup=reply_markup,
                    parse_mode=parse_mode,
                    disable_web_page_preview=True,
                )
            except ApiTelegramException as exc:
                if parse_mode is not None and "parse entities" in str(exc).lower():
                    bot.edit_message_text(
                        text=trimmed,
                        chat_id=chat_id,
                        message_id=message_id,
                        reply_markup=reply_markup,
                        disable_web_page_preview=True,
                    )
                else:
                    raise
            return

        bot.edit_message_reply_markup(
            chat_id=chat_id,
            message_id=message_id,
            reply_markup=reply_markup,
        )
    except ApiTelegramException as exc:
        err = str(exc).lower()
        if "message is not modified" in err or "message to edit not found" in err:
            logger.debug("Ignoring benign message edit error: %s", exc)
            return
        logger.warning("Failed editing message %s in chat %s: %s", message_id, chat_id, exc)


def safe_answer_callback(
    bot: TeleBot,
    callback_query_id: str,
    text: str | None = None,
    *,
    show_alert: bool = False,
) -> None:
    """Answer callback query safely without crashing on expired query IDs."""
    try:
        bot.answer_callback_query(
            callback_query_id=callback_query_id,
            text=text[:200] if text else None,
            show_alert=show_alert,
        )
    except ApiTelegramException as exc:
        logger.debug("Ignoring callback answer error: %s", exc)
