"""Common group/private handlers: onboarding, hubs, profile, daily bonus, leaderboard, and admin settings."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from telebot import TeleBot
from telebot.types import CallbackQuery, Message, User

from app.i18n import normalize_lang, t
from app.keyboards import (
    build_fun_hub_keyboard,
    build_games_hub_keyboard,
    build_group_main_keyboard,
    build_private_welcome_keyboard,
    build_settings_keyboard,
)
from app.services.economy import (
    claim_daily_reward,
    get_leaderboard,
    get_or_create_group_settings,
    get_or_create_profile,
    level_from_xp,
    reset_group_scores,
)
from app.utils import (
    display_name_from_user,
    esc,
    format_num,
    is_chat_admin,
    is_group_chat,
    safe_answer_callback,
    safe_edit_message,
    send_safe_message,
    user_mention,
)

if TYPE_CHECKING:
    from app.bot import BotContext

logger = logging.getLogger(__name__)


def _group_lang(ctx: BotContext, chat_id: int, chat_title: str = "") -> str:
    with ctx.db.session() as session:
        gs = get_or_create_group_settings(
            session,
            chat_id,
            title=chat_title,
            default_language=ctx.settings.default_language,
        )
        session.commit()
        return normalize_lang(gs.language)


def _render_profile_text(ctx: BotContext, chat_id: int, user: User, lang: str) -> str:
    uid = int(user.id)
    name = display_name_from_user(user)
    username = getattr(user, "username", None)
    with ctx.db.session() as session:
        profile = get_or_create_profile(
            session,
            chat_id,
            uid,
            display_name=name,
            username=username,
            starter_coins=ctx.settings.starter_coins,
        )
        session.commit()
        played = profile.games_played
        won = profile.games_won
        win_rate = round((won / played) * 100) if played else 0
        return t(
            lang,
            "profile_card",
            name=esc(profile.display_name),
            level=format_num(level_from_xp(profile.xp), lang),
            xp=format_num(profile.xp, lang),
            coins=format_num(profile.coins, lang),
            played=format_num(played, lang),
            won=format_num(won, lang),
            win_rate=format_num(win_rate, lang),
            streak=format_num(profile.win_streak, lang),
            best_streak=format_num(profile.best_streak, lang),
        )


def _render_leaderboard_text(ctx: BotContext, chat_id: int, lang: str) -> str:
    with ctx.db.session() as session:
        leaders = get_leaderboard(session, chat_id, limit=10)
    if not leaders:
        return t(lang, "leaderboard_empty")
    medals = ("🥇", "🥈", "🥉")
    lines = [t(lang, "leaderboard_title")]
    for idx, prof in enumerate(leaders):
        prefix = medals[idx] if idx < 3 else f"{format_num(idx + 1, lang)}."
        mention = user_mention(prof.user_id, prof.display_name)
        lvl = format_num(level_from_xp(prof.xp), lang)
        xp = format_num(prof.xp, lang)
        coins = format_num(prof.coins, lang)
        won = format_num(prof.games_won, lang)
        if lang == "fa":
            lines.append(f"{prefix} {mention} — سطح {lvl} | {xp} XP | 🪙 {coins} | 🏆 {won}")
        else:
            lines.append(f"{prefix} {mention} — Lv.{lvl} | {xp} XP | 🪙 {coins} | 🏆 {won}")
    return "\n".join(lines)


def _claim_daily_text(ctx: BotContext, chat_id: int, user: User, lang: str) -> str:
    uid = int(user.id)
    name = display_name_from_user(user)
    username = getattr(user, "username", None)
    with ctx.db.session() as session:
        profile = get_or_create_profile(
            session,
            chat_id,
            uid,
            display_name=name,
            username=username,
            starter_coins=ctx.settings.starter_coins,
        )
        claimed, balance, remaining = claim_daily_reward(
            session,
            profile,
            reward_coins=ctx.settings.daily_reward_coins,
        )
        session.commit()

    if claimed:
        return t(
            lang,
            "daily_claimed",
            coins=format_num(ctx.settings.daily_reward_coins, lang),
            balance=format_num(balance, lang),
        )
    assert remaining is not None
    total_mins = max(1, int(remaining.total_seconds() // 60))
    hours, minutes = divmod(total_mins, 60)
    return t(
        lang,
        "daily_already",
        hours=format_num(hours, lang),
        minutes=format_num(minutes, lang),
    )


def register_common_handlers(bot: TeleBot, ctx: BotContext) -> None:
    """Register /start, /help, /menu, /profile, /daily, /top, /settings, and hub callbacks."""
    from app.bot import resolve_bot_username

    @bot.message_handler(commands=["start", "menu"])
    def cmd_start(message: Message) -> None:
        chat_id = message.chat.id
        title = getattr(message.chat, "title", None) or ""
        lang = _group_lang(ctx, chat_id, title)
        if is_group_chat(message.chat.type):
            send_safe_message(
                bot,
                chat_id,
                t(lang, "welcome_group"),
                reply_markup=build_group_main_keyboard(lang),
            )
            return

        bot_username = resolve_bot_username(bot, ctx)
        send_safe_message(
            bot,
            chat_id,
            t(lang, "welcome_private"),
            reply_markup=build_private_welcome_keyboard(bot_username, lang),
        )

    @bot.message_handler(commands=["help"])
    def cmd_help(message: Message) -> None:
        title = getattr(message.chat, "title", None) or ""
        lang = _group_lang(ctx, message.chat.id, title)
        send_safe_message(
            bot,
            message.chat.id,
            t(lang, "help_text"),
            reply_markup=build_group_main_keyboard(lang) if is_group_chat(message.chat.type) else None,
        )

    @bot.message_handler(commands=["profile"])
    def cmd_profile(message: Message) -> None:
        if not message.from_user:
            return
        lang = _group_lang(ctx, message.chat.id, getattr(message.chat, "title", None) or "")
        text = _render_profile_text(ctx, message.chat.id, message.from_user, lang)
        send_safe_message(bot, message.chat.id, text, reply_to_message_id=message.message_id)

    @bot.message_handler(commands=["daily"])
    def cmd_daily(message: Message) -> None:
        if not message.from_user:
            return
        lang = _group_lang(ctx, message.chat.id, getattr(message.chat, "title", None) or "")
        text = _claim_daily_text(ctx, message.chat.id, message.from_user, lang)
        send_safe_message(bot, message.chat.id, text, reply_to_message_id=message.message_id)

    @bot.message_handler(commands=["top", "leaderboard"])
    def cmd_top(message: Message) -> None:
        lang = _group_lang(ctx, message.chat.id, getattr(message.chat, "title", None) or "")
        send_safe_message(bot, message.chat.id, _render_leaderboard_text(ctx, message.chat.id, lang))

    @bot.message_handler(commands=["settings"])
    def cmd_settings(message: Message) -> None:
        if not message.from_user:
            return
        chat_id = message.chat.id
        with ctx.db.session() as session:
            gs = get_or_create_group_settings(
                session,
                chat_id,
                title=getattr(message.chat, "title", None) or "",
                default_language=ctx.settings.default_language,
            )
            session.commit()
            lang = normalize_lang(gs.language)
            if not is_chat_admin(bot, chat_id, message.from_user.id, message.chat.type):
                send_safe_message(bot, chat_id, t(lang, "admin_only"))
                return
            send_safe_message(
                bot,
                chat_id,
                t(lang, "settings_title"),
                reply_markup=build_settings_keyboard(gs),
            )

    @bot.message_handler(content_types=["new_chat_members"])
    def on_added_to_group(message: Message) -> None:
        if not message.new_chat_members:
            return
        try:
            bot_id = bot.get_me().id
        except Exception:  # noqa: BLE001
            return
        if any(m.id == bot_id for m in message.new_chat_members):
            lang = _group_lang(ctx, message.chat.id, getattr(message.chat, "title", None) or "")
            send_safe_message(
                bot,
                message.chat.id,
                t(lang, "welcome_group"),
                reply_markup=build_group_main_keyboard(lang),
            )

    @bot.callback_query_handler(func=lambda call: (call.data or "").startswith("hub:"))
    def cb_hub_navigation(call: CallbackQuery) -> None:
        if not call.message or not call.from_user:
            return
        chat_id = call.message.chat.id
        msg_id = call.message.message_id
        data = call.data or ""
        parts = data.split(":")
        action = parts[1] if len(parts) > 1 else "main"
        lang = _group_lang(ctx, chat_id, getattr(call.message.chat, "title", None) or "")

        if action == "main":
            safe_answer_callback(bot, call.id)
            safe_edit_message(
                bot,
                chat_id,
                msg_id,
                text=t(lang, "welcome_group"),
                reply_markup=build_group_main_keyboard(lang),
            )
            return

        if action == "games":
            safe_answer_callback(bot, call.id)
            safe_edit_message(
                bot,
                chat_id,
                msg_id,
                text=t(lang, "games_hub_title"),
                reply_markup=build_games_hub_keyboard(lang),
            )
            return

        if action == "fun":
            safe_answer_callback(bot, call.id)
            safe_edit_message(
                bot,
                chat_id,
                msg_id,
                text=t(lang, "fun_hub_title"),
                reply_markup=build_fun_hub_keyboard(lang),
            )
            return

        if action == "help":
            safe_answer_callback(bot, call.id)
            send_safe_message(bot, chat_id, t(lang, "help_text"))
            return

        if action == "profile":
            safe_answer_callback(bot, call.id)
            send_safe_message(bot, chat_id, _render_profile_text(ctx, chat_id, call.from_user, lang))
            return

        if action == "daily":
            text = _claim_daily_text(ctx, chat_id, call.from_user, lang)
            safe_answer_callback(bot, call.id, text, show_alert=True)
            return

        if action == "top":
            safe_answer_callback(bot, call.id)
            send_safe_message(bot, chat_id, _render_leaderboard_text(ctx, chat_id, lang))
            return

        if action == "settings":
            if not is_chat_admin(bot, chat_id, call.from_user.id, call.message.chat.type):
                safe_answer_callback(bot, call.id, t(lang, "admin_only"), show_alert=True)
                return
            with ctx.db.session() as session:
                gs = get_or_create_group_settings(
                    session,
                    chat_id,
                    title=getattr(call.message.chat, "title", None) or "",
                    default_language=ctx.settings.default_language,
                )
                session.commit()
                safe_answer_callback(bot, call.id)
                safe_edit_message(
                    bot,
                    chat_id,
                    msg_id,
                    text=t(gs.language, "settings_title"),
                    reply_markup=build_settings_keyboard(gs),
                )
            return

        if action == "game" and len(parts) > 2:
            from app.handlers.games import start_game_from_callback

            start_game_from_callback(bot, ctx, call, parts[2])
            return

    @bot.callback_query_handler(func=lambda call: (call.data or "").startswith("set:"))
    def cb_group_settings(call: CallbackQuery) -> None:
        if not call.message or not call.from_user:
            return
        chat_id = call.message.chat.id
        msg_id = call.message.message_id
        action = (call.data or "").split(":")[1]

        with ctx.db.session() as session:
            gs = get_or_create_group_settings(
                session,
                chat_id,
                title=getattr(call.message.chat, "title", None) or "",
                default_language=ctx.settings.default_language,
            )
            lang = normalize_lang(gs.language)
            if not is_chat_admin(bot, chat_id, call.from_user.id, call.message.chat.type):
                session.commit()
                safe_answer_callback(bot, call.id, t(lang, "admin_only"), show_alert=True)
                return

            confirm_reset = False
            toast: str | None = None
            if action == "lang":
                gs.language = "en" if gs.language == "fa" else "fa"
                lang = gs.language
                toast = "🌐 Language switched!" if lang == "en" else "🌐 زبان به فارسی تغییر کرد!"
            elif action == "games":
                gs.games_enabled = not gs.games_enabled
            elif action == "fun":
                gs.fun_enabled = not gs.fun_enabled
            elif action == "ai":
                gs.ai_enabled = not gs.ai_enabled
            elif action == "reset_ask":
                confirm_reset = True
            elif action == "reset_confirm":
                reset_group_scores(session, chat_id)
                toast = t(lang, "scores_reset_done")

            session.commit()
            safe_answer_callback(bot, call.id, toast)
            safe_edit_message(
                bot,
                chat_id,
                msg_id,
                text=t(lang, "settings_title"),
                reply_markup=build_settings_keyboard(gs, confirm_reset=confirm_reset),
            )
