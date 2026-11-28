"""Common group/private handlers: onboarding, hubs, profile, daily streak, leaderboard, shop, transfer & settings."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Literal

from telebot import TeleBot
from telebot.types import CallbackQuery, Message, User

from app.i18n import normalize_lang, t
from app.keyboards import (
    build_fun_hub_keyboard,
    build_games_hub_keyboard,
    build_group_main_keyboard,
    build_help_keyboard,
    build_leaderboard_keyboard,
    build_private_welcome_keyboard,
    build_settings_keyboard,
    build_shop_keyboard,
)
from app.services.economy import (
    DAILY_STREAK_BONUS_CAP_DAYS,
    DAILY_STREAK_BONUS_PER_DAY,
    MAX_TRANSFER_AMOUNT,
    MIN_TRANSFER_AMOUNT,
    SHOP_ITEMS,
    claim_daily_reward,
    format_badge_label,
    get_leaderboard,
    get_or_create_group_settings,
    get_or_create_profile,
    level_from_xp,
    purchase_shop_item,
    rank_title,
    reset_group_scores,
    transfer_coins,
    xp_progress,
)
from app.utils import (
    display_name_from_user,
    esc,
    format_num,
    is_chat_admin,
    is_group_chat,
    progress_bar,
    safe_answer_callback,
    safe_edit_message,
    send_safe_message,
    to_ascii_digits,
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
        xp_cur, xp_req = xp_progress(profile.xp)
        xp_bar = progress_bar(xp_cur / xp_req, length=8)
        rank = rank_title(profile.xp, lang)

        title_line = ""
        if profile.equipped_title:
            title_lbl = format_badge_label(profile.equipped_title, lang)
            title_line = f"\n🏷 <i>{esc(title_lbl)}</i>"

        perk_parts: list[str] = []
        if profile.streak_shield:
            perk_parts.append("🛡 سپر رکورد" if lang == "fa" else "🛡 Streak Shield")
        if profile.luck_reroll_tokens > 0:
            perk_parts.append(
                f"🔮 {format_num(profile.luck_reroll_tokens, lang)} مهره شانس"
                if lang == "fa"
                else f"🔮 {profile.luck_reroll_tokens}x Luck Charm"
            )
        sep = "، " if lang == "fa" else ", "
        perks_str = sep.join(perk_parts) if perk_parts else ("ندارد" if lang == "fa" else "None")

        badges = profile.get_badges()
        badge_str = (
            sep.join(format_badge_label(b, lang) for b in badges[:6])
            if badges
            else ("هنوز ندارد" if lang == "fa" else "None yet")
        )

        return t(
            lang,
            "profile_card",
            name=esc(profile.display_name),
            title_line=title_line,
            rank=esc(rank),
            level=format_num(level_from_xp(profile.xp), lang),
            xp_bar=xp_bar,
            xp_cur=format_num(xp_cur, lang),
            xp_req=format_num(xp_req, lang),
            xp=format_num(profile.xp, lang),
            coins=format_num(profile.coins, lang),
            total_won=format_num(profile.total_coins_won, lang),
            played=format_num(played, lang),
            won=format_num(won, lang),
            win_rate=format_num(win_rate, lang),
            streak=format_num(profile.win_streak, lang),
            best_streak=format_num(profile.best_streak, lang),
            riddles=format_num(profile.riddles_solved, lang),
            daily_streak=format_num(profile.daily_streak, lang),
            perks=esc(perks_str),
            badges=esc(badge_str),
        )


def _render_leaderboard_text(
    ctx: BotContext,
    chat_id: int,
    lang: str,
    sort_by: Literal["xp", "coins", "streak", "wins"] = "xp",
) -> str:
    with ctx.db.session() as session:
        leaders = get_leaderboard(session, chat_id, sort_by=sort_by, limit=10)
    if not leaders:
        return t(lang, "leaderboard_empty")

    medals = ("🥇", "🥈", "🥉")
    title_key = f"leaderboard_title_{sort_by}"
    lines = [t(lang, title_key).rstrip("\n")]
    for idx, prof in enumerate(leaders):
        prefix = medals[idx] if idx < 3 else f"{format_num(idx + 1, lang)}."
        mention = user_mention(prof.user_id, prof.display_name)
        lvl = format_num(level_from_xp(prof.xp), lang)
        xp = format_num(prof.xp, lang)
        coins = format_num(prof.coins, lang)
        won = format_num(prof.games_won, lang)
        best_s = format_num(prof.best_streak, lang)
        if lang == "fa":
            lines.append(
                f"{prefix} {mention} — سطح {lvl} | {xp} XP | 🪙 {coins} | 🏆 {won} | 🔥 {best_s}"
            )
        else:
            lines.append(
                f"{prefix} {mention} — Lv.{lvl} | {xp} XP | 🪙 {coins} | 🏆 {won} | 🔥 {best_s}"
            )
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
        before_coins = profile.coins
        claimed, balance, remaining = claim_daily_reward(
            session,
            profile,
            reward_coins=ctx.settings.daily_reward_coins,
            streak_bonus_per_day=DAILY_STREAK_BONUS_PER_DAY,
        )
        daily_streak = profile.daily_streak
        session.commit()

    if claimed:
        gained = balance - before_coins
        bonus_days = min(max(0, daily_streak - 1), DAILY_STREAK_BONUS_CAP_DAYS)
        streak_bonus = bonus_days * DAILY_STREAK_BONUS_PER_DAY
        if streak_bonus > 0:
            streak_note = (
                f" (شامل +{format_num(streak_bonus, lang)} پاداش حضور متوالی)"
                if lang == "fa"
                else f" (includes +{streak_bonus} streak bonus)"
            )
        else:
            streak_note = ""
        return t(
            lang,
            "daily_claimed",
            coins=format_num(gained, lang),
            streak_note=streak_note,
            daily_streak=format_num(daily_streak, lang),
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


def _render_shop_bundle(ctx: BotContext, chat_id: int, user: User, lang: str):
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
        lines: list[str] = []
        for item in SHOP_ITEMS:
            iname = item.name_fa if lang == "fa" else item.name_en
            idesc = item.desc_fa if lang == "fa" else item.desc_en
            price = format_num(item.price, lang)
            lines.append(f"• <b>{esc(iname)}</b> — <b>{price} 🪙</b>\n  <i>{esc(idesc)}</i>")
        text = t(
            lang,
            "shop_title",
            coins=format_num(profile.coins, lang),
            catalog="\n".join(lines),
        )
        kb = build_shop_keyboard(profile, lang)
    return text, kb


def register_common_handlers(bot: TeleBot, ctx: BotContext) -> None:
    """Register /start, /help, /menu, /profile, /daily, /top, /shop, /give, /settings, and hub callbacks."""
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
            t(lang, "help_games"),
            reply_markup=build_help_keyboard(lang, active_tab="games"),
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
        if not is_group_chat(message.chat.type):
            send_safe_message(bot, message.chat.id, t(lang, "group_only"))
            return
        text = _render_leaderboard_text(ctx, message.chat.id, lang, sort_by="xp")
        send_safe_message(
            bot,
            message.chat.id,
            text,
            reply_markup=build_leaderboard_keyboard(lang, active_tab="xp"),
        )

    @bot.message_handler(commands=["shop"])
    def cmd_shop(message: Message) -> None:
        if not message.from_user:
            return
        lang = _group_lang(ctx, message.chat.id, getattr(message.chat, "title", None) or "")
        text, kb = _render_shop_bundle(ctx, message.chat.id, message.from_user, lang)
        send_safe_message(
            bot,
            message.chat.id,
            text,
            reply_markup=kb,
            reply_to_message_id=message.message_id,
        )

    @bot.message_handler(commands=["give", "pay"])
    def cmd_give(message: Message) -> None:
        if not message.from_user:
            return
        lang = _group_lang(ctx, message.chat.id, getattr(message.chat, "title", None) or "")
        if not is_group_chat(message.chat.type):
            send_safe_message(bot, message.chat.id, t(lang, "group_only"))
            return

        parts = (message.text or "").strip().split(maxsplit=1)
        arg = to_ascii_digits(parts[1]).strip() if len(parts) > 1 else ""
        if not message.reply_to_message or not message.reply_to_message.from_user or not arg.isdigit():
            send_safe_message(
                bot,
                message.chat.id,
                t(lang, "give_usage"),
                reply_to_message_id=message.message_id,
            )
            return

        target = message.reply_to_message.from_user
        if getattr(target, "is_bot", False):
            send_safe_message(bot, message.chat.id, t(lang, "give_no_bots"), reply_to_message_id=message.message_id)
            return

        amount = int(arg)
        sender_name = display_name_from_user(message.from_user)
        recv_name = display_name_from_user(target)
        with ctx.db.session() as session:
            status, s_bal, r_bal = transfer_coins(
                session,
                message.chat.id,
                sender_id=message.from_user.id,
                sender_name=sender_name,
                sender_username=getattr(message.from_user, "username", None),
                receiver_id=target.id,
                receiver_name=recv_name,
                receiver_username=getattr(target, "username", None),
                amount=amount,
                starter_coins=ctx.settings.starter_coins,
            )
            session.commit()

        if status == "self":
            out = t(lang, "give_self")
        elif status == "invalid_amount":
            out = t(
                lang,
                "give_invalid_amount",
                min_amt=format_num(MIN_TRANSFER_AMOUNT, lang),
                max_amt=format_num(MAX_TRANSFER_AMOUNT, lang),
            )
        elif status == "insufficient":
            out = t(lang, "give_insufficient", balance=format_num(s_bal, lang))
        else:
            out = t(
                lang,
                "give_success",
                sender=user_mention(message.from_user.id, sender_name),
                receiver=user_mention(target.id, recv_name),
                amount=format_num(amount, lang),
                sender_bal=format_num(s_bal, lang),
                receiver_bal=format_num(r_bal, lang),
            )
        send_safe_message(bot, message.chat.id, out, reply_to_message_id=message.message_id)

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
        chat_type = call.message.chat.type
        in_group = is_group_chat(chat_type)
        data = call.data or ""
        parts = data.split(":")
        action = parts[1] if len(parts) > 1 else "main"
        lang = _group_lang(ctx, chat_id, getattr(call.message.chat, "title", None) or "")

        if action == "main":
            safe_answer_callback(bot, call.id)
            if in_group:
                safe_edit_message(
                    bot,
                    chat_id,
                    msg_id,
                    text=t(lang, "welcome_group"),
                    reply_markup=build_group_main_keyboard(lang),
                )
            else:
                bot_username = resolve_bot_username(bot, ctx)
                safe_edit_message(
                    bot,
                    chat_id,
                    msg_id,
                    text=t(lang, "welcome_private"),
                    reply_markup=build_private_welcome_keyboard(bot_username, lang),
                )
            return

        if action == "games":
            safe_answer_callback(bot, call.id)
            bot_username = None if in_group else resolve_bot_username(bot, ctx)
            title_key = "games_hub_title" if in_group else "games_hub_private_title"
            safe_edit_message(
                bot,
                chat_id,
                msg_id,
                text=t(lang, title_key),
                reply_markup=build_games_hub_keyboard(
                    lang,
                    is_group=in_group,
                    bot_username=bot_username,
                ),
            )
            return

        if action == "fun":
            safe_answer_callback(bot, call.id)
            safe_edit_message(
                bot,
                chat_id,
                msg_id,
                text=t(lang, "fun_hub_title"),
                reply_markup=build_fun_hub_keyboard(lang, is_group=in_group),
            )
            return

        if action == "help":
            tab = parts[2] if len(parts) > 2 and parts[2] in ("games", "fun", "economy") else None
            safe_answer_callback(bot, call.id)
            if tab:
                safe_edit_message(
                    bot,
                    chat_id,
                    msg_id,
                    text=t(lang, f"help_{tab}"),
                    reply_markup=build_help_keyboard(lang, active_tab=tab),
                )
            else:
                send_safe_message(
                    bot,
                    chat_id,
                    t(lang, "help_games"),
                    reply_markup=build_help_keyboard(lang, active_tab="games"),
                )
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
            if not in_group:
                safe_answer_callback(bot, call.id, t(lang, "group_only"), show_alert=True)
                return
            tab = parts[2] if len(parts) > 2 and parts[2] in ("xp", "coins", "streak", "wins") else None
            safe_answer_callback(bot, call.id)
            sort_by: Literal["xp", "coins", "streak", "wins"] = tab or "xp"  # type: ignore[assignment]
            text = _render_leaderboard_text(ctx, chat_id, lang, sort_by=sort_by)
            kb = build_leaderboard_keyboard(lang, active_tab=sort_by)
            if tab:
                safe_edit_message(bot, chat_id, msg_id, text=text, reply_markup=kb)
            else:
                send_safe_message(bot, chat_id, text, reply_markup=kb)
            return

        if action == "shop":
            safe_answer_callback(bot, call.id)
            text, kb = _render_shop_bundle(ctx, chat_id, call.from_user, lang)
            send_safe_message(bot, chat_id, text, reply_markup=kb)
            return

        if action == "active":
            from app.handlers.games import send_active_games_panel

            safe_answer_callback(bot, call.id)
            send_active_games_panel(bot, ctx, chat_id, lang)
            return

        if action == "settings":
            if not is_chat_admin(bot, chat_id, call.from_user.id, chat_type):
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

    @bot.callback_query_handler(func=lambda call: (call.data or "").startswith("shop:"))
    def cb_shop(call: CallbackQuery) -> None:
        if not call.message or not call.from_user:
            return
        parts = (call.data or "").split(":", maxsplit=2)
        if len(parts) < 3 or parts[1] != "buy":
            return
        item_key = parts[2]
        chat_id = call.message.chat.id
        msg_id = call.message.message_id
        lang = _group_lang(ctx, chat_id, getattr(call.message.chat, "title", None) or "")
        uid = int(call.from_user.id)
        name = display_name_from_user(call.from_user)
        username = getattr(call.from_user, "username", None)

        with ctx.db.session() as session:
            profile = get_or_create_profile(
                session,
                chat_id,
                uid,
                display_name=name,
                username=username,
                starter_coins=ctx.settings.starter_coins,
            )
            status, item = purchase_shop_item(session, profile, item_key)
            session.commit()

        if status == "unknown" or item is None:
            safe_answer_callback(bot, call.id)
            return
        iname = item.name_fa if lang == "fa" else item.name_en
        if status == "insufficient":
            msg = (
                f"🪙 سکه کافی نداری! قیمت {iname}: {format_num(item.price, lang)} سکه"
                if lang == "fa"
                else f"🪙 Not enough coins! {iname} costs {item.price} coins."
            )
            safe_answer_callback(bot, call.id, msg, show_alert=True)
            return
        if status == "already_has":
            msg = "🛡 همین الان یک سپر رکورد فعال داری!" if lang == "fa" else "🛡 You already have an active Streak Shield!"
            safe_answer_callback(bot, call.id, msg, show_alert=True)
            return

        if status == "equipped":
            toast = f"✅ {iname} روی پروفایلت فعال شد!" if lang == "fa" else f"✅ Equipped {iname}!"
        else:
            toast = f"🎉 {iname} خریداری و فعال شد!" if lang == "fa" else f"🎉 Purchased {iname}!"
        safe_answer_callback(bot, call.id, toast)
        text, kb = _render_shop_bundle(ctx, chat_id, call.from_user, lang)
        safe_edit_message(bot, chat_id, msg_id, text=text, reply_markup=kb)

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
                toast = "🌐 Language switched to English!" if lang == "en" else "🌐 زبان ربات به فارسی تغییر کرد!"
            elif action == "games":
                gs.games_enabled = not gs.games_enabled
            elif action == "fun":
                gs.fun_enabled = not gs.fun_enabled
            elif action == "ai":
                gs.ai_enabled = not gs.ai_enabled
            elif action == "timeout":
                cur_t = getattr(gs, "turn_timeout_seconds", 90) or 90
                cycle = (60, 90, 120)
                nxt_t = cycle[(cycle.index(cur_t) + 1) % len(cycle)] if cur_t in cycle else 90
                gs.turn_timeout_seconds = nxt_t
                toast = (
                    f"⏱ مهلت نوبت روی {format_num(nxt_t, lang)} ثانیه تنظیم شد"
                    if lang == "fa"
                    else f"⏱ Turn timer set to {nxt_t}s"
                )
            elif action == "reset_ask":
                confirm_reset = True
            elif action == "reset_cancel":
                confirm_reset = False
                toast = "لغو شد" if lang == "fa" else "Cancelled"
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
