"""Handlers for group entertainment services, live polls, riddle replies, and optional AI host."""

from __future__ import annotations

import logging
import random
from typing import TYPE_CHECKING

from sqlalchemy import select
from telebot import TeleBot
from telebot.types import CallbackQuery, Message, User

from app.i18n import normalize_lang, t
from app.keyboards import (
    build_fun_hub_keyboard,
    build_hafez_keyboard,
    build_luck_keyboard,
    build_riddle_keyboard,
    build_tod_circle_keyboard,
    build_wyr_keyboard,
)
from app.models import GameSession, GroupPoll
from app.services.economy import (
    get_or_create_group_settings,
    get_or_create_profile,
    record_riddle_solve,
)
from app.services.entertainment import (
    check_riddle_guess,
    compute_ship,
    create_riddle_poll,
    create_wyr_poll,
    format_hafez_fortune,
    format_riddle_text,
    format_tod_circle_text,
    format_wyr_poll,
    get_daily_luck,
    pick_fun_award,
    pick_truth_or_dare,
    remove_poll_vote,
    upsert_poll_vote,
)
from app.utils import (
    display_name_from_user,
    ensure_utc,
    esc,
    is_group_chat,
    safe_answer_callback,
    safe_edit_message,
    send_safe_message,
    user_mention,
    utcnow,
)

if TYPE_CHECKING:
    from app.bot import BotContext

logger = logging.getLogger(__name__)


def _cmd_args(message: Message) -> str:
    raw = (message.text or "").strip()
    parts = raw.split(maxsplit=1)
    return parts[1].strip() if len(parts) > 1 else ""


def _check_fun_enabled(ctx: BotContext, chat_id: int, title: str = "") -> tuple[bool, bool, str]:
    with ctx.db.session() as session:
        gs = get_or_create_group_settings(
            session,
            chat_id,
            title=title,
            default_language=ctx.settings.default_language,
        )
        session.commit()
        return gs.fun_enabled, gs.ai_enabled, normalize_lang(gs.language)


def _send_tod_circle(bot: TeleBot, ctx: BotContext, chat_id: int, lang: str, reply_to: int | None = None) -> None:
    with ctx.db.session() as session:
        poll = GroupPoll(chat_id=chat_id, poll_type="tod_circle", question_key="circle")
        poll.set_payload({"last_prompt": None, "selected_uid": None, "selected_name": None})
        session.add(poll)
        session.flush()
        text = format_tod_circle_text(poll.get_payload(), [], lang)
        poll_id = poll.id
        session.commit()

    sent = send_safe_message(
        bot,
        chat_id,
        text,
        reply_markup=build_tod_circle_keyboard(poll_id, lang),
        reply_to_message_id=reply_to,
    )
    if sent:
        with ctx.db.session() as session:
            p = session.get(GroupPoll, poll_id)
            if p:
                p.message_id = sent[0].message_id
                session.commit()


def _send_wyr_poll(bot: TeleBot, ctx: BotContext, chat_id: int, lang: str, reply_to: int | None = None) -> None:
    with ctx.db.session() as session:
        poll = create_wyr_poll(session, chat_id, lang)
        text = format_wyr_poll(poll, [], lang)
        poll_id = poll.id
        session.commit()

    sent = send_safe_message(
        bot,
        chat_id,
        text,
        reply_markup=build_wyr_keyboard(poll_id, lang),
        reply_to_message_id=reply_to,
    )
    if sent:
        with ctx.db.session() as session:
            p = session.get(GroupPoll, poll_id)
            if p:
                p.message_id = sent[0].message_id
                session.commit()


def _send_riddle(bot: TeleBot, ctx: BotContext, chat_id: int, lang: str, reply_to: int | None = None) -> None:
    with ctx.db.session() as session:
        poll = create_riddle_poll(session, chat_id, lang)
        text = format_riddle_text(poll, lang)
        poll_id = poll.id
        session.commit()

    sent = send_safe_message(
        bot,
        chat_id,
        text,
        reply_markup=build_riddle_keyboard(poll_id, lang),
        reply_to_message_id=reply_to,
    )
    if sent:
        with ctx.db.session() as session:
            p = session.get(GroupPoll, poll_id)
            if p:
                p.message_id = sent[0].message_id
                session.commit()


def _send_luck(
    bot: TeleBot,
    ctx: BotContext,
    chat_id: int,
    user: User,
    lang: str,
    reply_to: int | None = None,
) -> None:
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
        text = get_daily_luck(session, profile, lang)
        can_reroll = (profile.luck_reroll_tokens or 0) > 0
        session.commit()
    send_safe_message(
        bot,
        chat_id,
        text,
        reply_markup=build_luck_keyboard(lang, can_reroll=can_reroll),
        reply_to_message_id=reply_to,
    )


def register_entertainment_handlers(bot: TeleBot, ctx: BotContext) -> None:
    """Register /fun and individual entertainment commands, callbacks, and reply handlers."""

    @bot.message_handler(commands=["fun"])
    def cmd_fun_hub(message: Message) -> None:
        in_group = is_group_chat(message.chat.type)
        enabled, _, lang = _check_fun_enabled(
            ctx, message.chat.id, getattr(message.chat, "title", None) or ""
        )
        if in_group and not enabled:
            send_safe_message(bot, message.chat.id, t(lang, "fun_disabled"))
            return
        send_safe_message(
            bot,
            message.chat.id,
            t(lang, "fun_hub_title"),
            reply_markup=build_fun_hub_keyboard(lang, is_group=in_group),
        )

    @bot.message_handler(commands=["fal", "hafez"])
    def cmd_fal(message: Message) -> None:
        enabled, _, lang = _check_fun_enabled(
            ctx, message.chat.id, getattr(message.chat, "title", None) or ""
        )
        if is_group_chat(message.chat.type) and not enabled:
            send_safe_message(bot, message.chat.id, t(lang, "fun_disabled"))
            return
        target = display_name_from_user(message.from_user) if message.from_user else None
        send_safe_message(
            bot,
            message.chat.id,
            format_hafez_fortune(lang, target_name=target),
            reply_markup=build_hafez_keyboard(lang),
            reply_to_message_id=message.message_id,
        )

    @bot.message_handler(commands=["luck"])
    def cmd_luck(message: Message) -> None:
        if not message.from_user:
            return
        enabled, _, lang = _check_fun_enabled(
            ctx, message.chat.id, getattr(message.chat, "title", None) or ""
        )
        if is_group_chat(message.chat.type) and not enabled:
            send_safe_message(bot, message.chat.id, t(lang, "fun_disabled"))
            return
        _send_luck(bot, ctx, message.chat.id, message.from_user, lang, reply_to=message.message_id)

    @bot.message_handler(commands=["tod"])
    def cmd_tod(message: Message) -> None:
        enabled, _, lang = _check_fun_enabled(
            ctx, message.chat.id, getattr(message.chat, "title", None) or ""
        )
        if not is_group_chat(message.chat.type):
            send_safe_message(bot, message.chat.id, t(lang, "group_only"))
            return
        if not enabled:
            send_safe_message(bot, message.chat.id, t(lang, "fun_disabled"))
            return
        _send_tod_circle(bot, ctx, message.chat.id, lang, reply_to=message.message_id)

    @bot.message_handler(commands=["wyr"])
    def cmd_wyr(message: Message) -> None:
        enabled, _, lang = _check_fun_enabled(
            ctx, message.chat.id, getattr(message.chat, "title", None) or ""
        )
        if not is_group_chat(message.chat.type):
            send_safe_message(bot, message.chat.id, t(lang, "group_only"))
            return
        if not enabled:
            send_safe_message(bot, message.chat.id, t(lang, "fun_disabled"))
            return
        _send_wyr_poll(bot, ctx, message.chat.id, lang, reply_to=message.message_id)

    @bot.message_handler(commands=["riddle"])
    def cmd_riddle(message: Message) -> None:
        enabled, _, lang = _check_fun_enabled(
            ctx, message.chat.id, getattr(message.chat, "title", None) or ""
        )
        if is_group_chat(message.chat.type) and not enabled:
            send_safe_message(bot, message.chat.id, t(lang, "fun_disabled"))
            return
        _send_riddle(bot, ctx, message.chat.id, lang, reply_to=message.message_id)

    @bot.message_handler(commands=["ship"])
    def cmd_ship(message: Message) -> None:
        if not message.from_user:
            return
        enabled, _, lang = _check_fun_enabled(
            ctx, message.chat.id, getattr(message.chat, "title", None) or ""
        )
        if is_group_chat(message.chat.type) and not enabled:
            send_safe_message(bot, message.chat.id, t(lang, "fun_disabled"))
            return

        args = _cmd_args(message)
        if message.reply_to_message and message.reply_to_message.from_user:
            name_a = display_name_from_user(message.from_user)
            name_b = display_name_from_user(message.reply_to_message.from_user)
        elif len(args.split()) >= 2:
            tokens = args.split(maxsplit=1)
            name_a, name_b = tokens[0], tokens[1]
        elif args:
            name_a = display_name_from_user(message.from_user)
            name_b = args
        else:
            msg = (
                "💘 روی پیام یک نفر ریپلای کن و بزن /ship یا بنویس: <code>/ship علی مریم</code>"
                if lang == "fa"
                else "💘 Reply to someone with /ship or write: <code>/ship Alice Bob</code>"
            )
            send_safe_message(bot, message.chat.id, msg, reply_to_message_id=message.message_id)
            return

        send_safe_message(
            bot,
            message.chat.id,
            compute_ship(name_a, name_b, lang),
            reply_to_message_id=message.message_id,
        )

    @bot.message_handler(commands=["award"])
    def cmd_award(message: Message) -> None:
        if not message.from_user:
            return
        enabled, _, lang = _check_fun_enabled(
            ctx, message.chat.id, getattr(message.chat, "title", None) or ""
        )
        if is_group_chat(message.chat.type) and not enabled:
            send_safe_message(bot, message.chat.id, t(lang, "fun_disabled"))
            return

        target_user = (
            message.reply_to_message.from_user
            if message.reply_to_message and message.reply_to_message.from_user
            else message.from_user
        )
        mention = user_mention(target_user.id, display_name_from_user(target_user))
        send_safe_message(
            bot,
            message.chat.id,
            pick_fun_award(mention, lang),
            reply_to_message_id=message.message_id,
        )

    @bot.message_handler(commands=["roast"])
    def cmd_roast(message: Message) -> None:
        if not message.from_user:
            return
        enabled, ai_allowed, lang = _check_fun_enabled(
            ctx, message.chat.id, getattr(message.chat, "title", None) or ""
        )
        if is_group_chat(message.chat.type) and not enabled:
            send_safe_message(bot, message.chat.id, t(lang, "fun_disabled"))
            return

        args = _cmd_args(message)
        if message.reply_to_message and message.reply_to_message.from_user:
            target_name = display_name_from_user(message.reply_to_message.from_user)
        elif args:
            target_name = args[:60]
        else:
            target_name = display_name_from_user(message.from_user)

        roast = ctx.ai_client.generate_roast(target_name, lang, ai_allowed=ai_allowed)
        send_safe_message(
            bot,
            message.chat.id,
            f"🔥 {esc(roast)}",
            reply_to_message_id=message.message_id,
        )

    @bot.message_handler(commands=["compliment", "praise"])
    def cmd_compliment(message: Message) -> None:
        if not message.from_user:
            return
        enabled, ai_allowed, lang = _check_fun_enabled(
            ctx, message.chat.id, getattr(message.chat, "title", None) or ""
        )
        if is_group_chat(message.chat.type) and not enabled:
            send_safe_message(bot, message.chat.id, t(lang, "fun_disabled"))
            return

        args = _cmd_args(message)
        if message.reply_to_message and message.reply_to_message.from_user:
            target_name = display_name_from_user(message.reply_to_message.from_user)
        elif args:
            target_name = args[:60]
        else:
            target_name = display_name_from_user(message.from_user)

        compliment = ctx.ai_client.generate_compliment(target_name, lang, ai_allowed=ai_allowed)
        send_safe_message(
            bot,
            message.chat.id,
            f"💚 {esc(compliment)}",
            reply_to_message_id=message.message_id,
        )

    @bot.message_handler(commands=["story"])
    def cmd_story(message: Message) -> None:
        enabled, ai_allowed, lang = _check_fun_enabled(
            ctx, message.chat.id, getattr(message.chat, "title", None) or ""
        )
        if is_group_chat(message.chat.type) and not enabled:
            send_safe_message(bot, message.chat.id, t(lang, "fun_disabled"))
            return
        topic = _cmd_args(message) or None
        story = ctx.ai_client.generate_story_starter(topic, lang, ai_allowed=ai_allowed)
        send_safe_message(bot, message.chat.id, f"📖 {esc(story)}")

    @bot.callback_query_handler(func=lambda call: (call.data or "").startswith("fun:"))
    def cb_fun_hub(call: CallbackQuery) -> None:
        if not call.message or not call.from_user:
            return
        chat_id = call.message.chat.id
        in_group = is_group_chat(call.message.chat.type)
        enabled, ai_allowed, lang = _check_fun_enabled(
            ctx, chat_id, getattr(call.message.chat, "title", None) or ""
        )
        if in_group and not enabled:
            safe_answer_callback(bot, call.id, t(lang, "fun_disabled"), show_alert=True)
            return

        action = (call.data or "").split(":")[1]
        if action in ("tod", "wyr") and not in_group:
            safe_answer_callback(bot, call.id, t(lang, "group_only"), show_alert=True)
            return

        if action == "luck_reroll":
            with ctx.db.session() as session:
                profile = get_or_create_profile(
                    session,
                    chat_id,
                    call.from_user.id,
                    display_name=display_name_from_user(call.from_user),
                    username=getattr(call.from_user, "username", None),
                    starter_coins=ctx.settings.starter_coins,
                )
                if (profile.luck_reroll_tokens or 0) <= 0:
                    session.commit()
                    safe_answer_callback(
                        bot,
                        call.id,
                        "🔮 مهره شانس نداری! از /shop تهیه کن." if lang == "fa" else "🔮 No Luck Charm tokens! Buy one in /shop.",
                        show_alert=True,
                    )
                    return
                profile.luck_reroll_tokens -= 1
                text = get_daily_luck(session, profile, lang, force_reroll=True)
                can_more = profile.luck_reroll_tokens > 0
                session.commit()
            safe_answer_callback(bot, call.id, "🔮 شانس دوباره سنجیده شد!" if lang == "fa" else "🔮 Luck rerolled!")
            safe_edit_message(
                bot,
                chat_id,
                call.message.message_id,
                text=text,
                reply_markup=build_luck_keyboard(lang, can_reroll=can_more),
            )
            return

        safe_answer_callback(bot, call.id)

        if action == "fal":
            send_safe_message(
                bot,
                chat_id,
                format_hafez_fortune(lang, target_name=display_name_from_user(call.from_user)),
                reply_markup=build_hafez_keyboard(lang),
            )
        elif action == "fal_again":
            safe_edit_message(
                bot,
                chat_id,
                call.message.message_id,
                text=format_hafez_fortune(lang, target_name=display_name_from_user(call.from_user)),
                reply_markup=build_hafez_keyboard(lang),
            )
        elif action == "luck":
            _send_luck(bot, ctx, chat_id, call.from_user, lang)
        elif action == "tod":
            _send_tod_circle(bot, ctx, chat_id, lang)
        elif action == "wyr":
            _send_wyr_poll(bot, ctx, chat_id, lang)
        elif action == "riddle":
            _send_riddle(bot, ctx, chat_id, lang)
        elif action == "story":
            story = ctx.ai_client.generate_story_starter(None, lang, ai_allowed=ai_allowed)
            send_safe_message(bot, chat_id, f"📖 {esc(story)}")
        elif action == "roast":
            roast = ctx.ai_client.generate_roast(display_name_from_user(call.from_user), lang, ai_allowed=ai_allowed)
            send_safe_message(bot, chat_id, f"🔥 {esc(roast)}")
        elif action == "compliment":
            comp = ctx.ai_client.generate_compliment(display_name_from_user(call.from_user), lang, ai_allowed=ai_allowed)
            send_safe_message(bot, chat_id, f"💚 {esc(comp)}")

    @bot.callback_query_handler(func=lambda call: (call.data or "").startswith("poll:"))
    def cb_entertainment_polls(call: CallbackQuery) -> None:
        if not call.message or not call.from_user:
            return
        parts = (call.data or "").split(":")
        if len(parts) < 3:
            return
        kind = parts[1]
        try:
            poll_id = int(parts[2])
        except ValueError:
            safe_answer_callback(bot, call.id)
            return

        chat_id = call.message.chat.id
        msg_id = call.message.message_id
        user = call.from_user
        uname = display_name_from_user(user)

        with ctx.db.session() as session:
            gs = get_or_create_group_settings(
                session,
                chat_id,
                title=getattr(call.message.chat, "title", None) or "",
                default_language=ctx.settings.default_language,
            )
            lang = normalize_lang(gs.language)
            poll = session.get(GroupPoll, poll_id)
            if poll is None or poll.chat_id != chat_id:
                session.commit()
                safe_answer_callback(bot, call.id)
                return

            if kind == "wyr" and len(parts) > 3:
                if poll.is_closed:
                    session.commit()
                    safe_answer_callback(bot, call.id, "این نظرسنجی بسته شده است." if lang == "fa" else "This poll is closed.")
                    return
                choice = parts[3]
                if choice not in ("A", "B"):
                    session.commit()
                    return
                votes = upsert_poll_vote(session, poll.id, user.id, uname, choice)
                text = format_wyr_poll(poll, votes, lang)
                kb = build_wyr_keyboard(poll.id, lang)
                session.commit()
                safe_answer_callback(bot, call.id, "✅ رأی تو ثبت شد" if lang == "fa" else "✅ Vote saved")
                safe_edit_message(bot, chat_id, msg_id, text=text, reply_markup=kb)
                return

            if kind == "wyr_close":
                poll.is_closed = True
                votes = list(poll.votes)
                text = format_wyr_poll(poll, votes, lang)
                kb = build_wyr_keyboard(poll.id, lang, closed=True)
                session.commit()
                safe_answer_callback(bot, call.id, "🔒 بسته شد" if lang == "fa" else "🔒 Closed")
                safe_edit_message(bot, chat_id, msg_id, text=text, reply_markup=kb)
                return

            if kind == "tod_join":
                if poll.is_closed:
                    session.commit()
                    safe_answer_callback(bot, call.id)
                    return
                votes = upsert_poll_vote(session, poll.id, user.id, uname, "join")
                payload = poll.get_payload()
                text = format_tod_circle_text(payload, votes, lang)
                kb = build_tod_circle_keyboard(poll.id, lang, selected_name=payload.get("selected_name"))
                session.commit()
                safe_answer_callback(bot, call.id, "به حلقه اضافه شدی 🎉" if lang == "fa" else "Joined circle 🎉")
                safe_edit_message(bot, chat_id, msg_id, text=text, reply_markup=kb)
                return

            if kind == "tod_leave":
                if poll.is_closed:
                    session.commit()
                    safe_answer_callback(bot, call.id)
                    return
                votes = remove_poll_vote(session, poll.id, user.id)
                payload = poll.get_payload()
                if payload.get("selected_uid") == user.id:
                    payload["selected_uid"] = None
                    payload["selected_name"] = None
                    poll.set_payload(payload)
                text = format_tod_circle_text(payload, votes, lang)
                kb = build_tod_circle_keyboard(poll.id, lang, selected_name=payload.get("selected_name"))
                session.commit()
                safe_answer_callback(bot, call.id, "از حلقه خارج شدی" if lang == "fa" else "Left circle")
                safe_edit_message(bot, chat_id, msg_id, text=text, reply_markup=kb)
                return

            if kind == "tod_spin":
                if poll.is_closed:
                    session.commit()
                    safe_answer_callback(bot, call.id)
                    return
                votes = [v for v in poll.votes if v.choice == "join"]
                if not votes:
                    session.commit()
                    safe_answer_callback(
                        bot,
                        call.id,
                        "اول چند نفر دکمه «🙋 عضویت» را بزنند!" if lang == "fa" else "Wait for at least 1 player to join the circle!",
                        show_alert=True,
                    )
                    return
                chosen_vote = random.choice(votes)
                payload = poll.get_payload()
                payload["selected_uid"] = chosen_vote.user_id
                payload["selected_name"] = chosen_vote.display_name
                mention = user_mention(chosen_vote.user_id, chosen_vote.display_name)
                payload["last_prompt"] = (
                    f"🍾 <b>بطری چرخید و روی {mention} ایستاد!</b>\nحالا دکمه «💬 حقیقت» یا «🔥 جرات» را بزن:"
                    if lang == "fa"
                    else f"🍾 <b>The bottle landed on {mention}!</b>\nNow tap '💬 Truth' or '🔥 Dare' below:"
                )
                poll.set_payload(payload)
                text = format_tod_circle_text(payload, votes, lang)
                kb = build_tod_circle_keyboard(poll.id, lang, selected_name=chosen_vote.display_name)
                session.commit()
                safe_answer_callback(
                    bot,
                    call.id,
                    f"🍾 روی {chosen_vote.display_name} ایستاد!" if lang == "fa" else f"🍾 Landed on {chosen_vote.display_name}!",
                )
                safe_edit_message(bot, chat_id, msg_id, text=text, reply_markup=kb)
                return

            if kind in ("tod_truth", "tod_dare"):
                if poll.is_closed:
                    session.commit()
                    safe_answer_callback(bot, call.id)
                    return
                votes = [v for v in poll.votes if v.choice == "join"]
                payload = poll.get_payload()
                sel_uid = payload.get("selected_uid")
                sel_name = payload.get("selected_name")
                target_mention: str | None = None
                if sel_uid and sel_name:
                    target_mention = user_mention(int(sel_uid), str(sel_name))
                elif votes:
                    chosen_vote = random.choice(votes)
                    target_mention = user_mention(chosen_vote.user_id, chosen_vote.display_name)

                prompt_kind = "truth" if kind == "tod_truth" else "dare"
                prompt_text = pick_truth_or_dare(
                    prompt_kind,  # type: ignore[arg-type]
                    lang,
                    target_mention=target_mention,
                )
                payload["last_prompt"] = prompt_text
                payload["selected_uid"] = None
                payload["selected_name"] = None
                poll.set_payload(payload)
                text = format_tod_circle_text(payload, votes, lang)
                kb = build_tod_circle_keyboard(poll.id, lang)
                session.commit()
                safe_answer_callback(bot, call.id)
                safe_edit_message(bot, chat_id, msg_id, text=text, reply_markup=kb)
                return

            if kind == "tod_close":
                poll.is_closed = True
                votes = [v for v in poll.votes if v.choice == "join"]
                text = format_tod_circle_text(poll.get_payload(), votes, lang, is_closed=True)
                session.commit()
                safe_answer_callback(bot, call.id, "🔒 حلقه بسته شد" if lang == "fa" else "🔒 Circle closed")
                safe_edit_message(bot, chat_id, msg_id, text=text, reply_markup=None)
                return

            if kind == "riddle_hint":
                text = format_riddle_text(poll, lang, show_hint=True)
                kb = build_riddle_keyboard(poll.id, lang, solved_or_revealed=poll.is_closed)
                session.commit()
                safe_answer_callback(bot, call.id)
                safe_edit_message(bot, chat_id, msg_id, text=text, reply_markup=kb)
                return

            if kind == "riddle_reveal":
                payload = poll.get_payload()
                payload["revealed"] = True
                poll.set_payload(payload)
                poll.is_closed = True
                text = format_riddle_text(poll, lang)
                kb = build_riddle_keyboard(poll.id, lang, solved_or_revealed=True)
                session.commit()
                safe_answer_callback(bot, call.id)
                safe_edit_message(bot, chat_id, msg_id, text=text, reply_markup=kb)
                return

    @bot.message_handler(
        content_types=["text"],
        func=lambda msg: bool(msg.reply_to_message and msg.text and not msg.text.startswith("/")),
    )
    def handle_reply_interactions(message: Message) -> None:
        """Route direct replies to bot messages for active text games or open Riddles."""
        if not message.reply_to_message or not message.from_user or not message.text:
            return

        chat_id = message.chat.id
        replied_msg_id = message.reply_to_message.message_id
        user = message.from_user
        uname = display_name_from_user(user)
        guess_text = message.text.strip()

        with ctx.db.session() as session:
            gs_cfg = get_or_create_group_settings(
                session,
                chat_id,
                title=getattr(message.chat, "title", None) or "",
                default_language=ctx.settings.default_language,
            )
            lang = normalize_lang(gs_cfg.language)

            # 1) Check if reply targets an active GameSession (WordGuessGame / CodebreakerGame)
            game_session = session.execute(
                select(GameSession).where(
                    GameSession.chat_id == chat_id,
                    GameSession.message_id == replied_msg_id,
                    GameSession.status == "active",
                )
            ).scalar_one_or_none()
            if game_session is not None:
                engine = ctx.registry.get(game_session.game_type)
                if engine is not None:
                    state = game_session.get_state()
                    exp = ensure_utc(game_session.expires_at)
                    if exp is not None and exp <= utcnow():
                        engine.on_cancel(session, game_session, state, ctx.settings)
                        game_session.set_state(state)
                        game_session.status = "cancelled"
                        session.commit()
                        safe_edit_message(bot, chat_id, replied_msg_id, text=t(lang, "game_expired_ok"), reply_markup=None)
                        return

                    res = engine.handle_reply(
                        session,
                        game_session,
                        state,
                        user_id=user.id,
                        display_name=uname,
                        username=getattr(user, "username", None),
                        text=guess_text,
                        lang=lang,
                        settings=ctx.settings,
                    )
                    if res is not None:
                        game_session.set_state(state)
                        new_text, new_markup = engine.render(game_session, state, lang)
                        session.commit()
                        if res.edit_message:
                            safe_edit_message(bot, chat_id, replied_msg_id, text=new_text, reply_markup=new_markup)
                        if res.announce_text:
                            send_safe_message(
                                bot,
                                chat_id,
                                res.announce_text,
                                reply_to_message_id=message.message_id,
                            )
                        return

            # 2) Check if reply targets an open GroupPoll riddle
            riddle_poll = session.execute(
                select(GroupPoll).where(
                    GroupPoll.chat_id == chat_id,
                    GroupPoll.message_id == replied_msg_id,
                    GroupPoll.poll_type == "riddle",
                    GroupPoll.is_closed.is_(False),
                )
            ).scalar_one_or_none()
            if riddle_poll is not None:
                payload = riddle_poll.get_payload()
                if check_riddle_guess(payload, guess_text):
                    payload["solved_by"] = uname
                    riddle_poll.set_payload(payload)
                    riddle_poll.is_closed = True
                    record_riddle_solve(
                        session,
                        chat_id,
                        user.id,
                        display_name=uname,
                        username=getattr(user, "username", None),
                        coins_prize=30,
                        xp_prize=15,
                        starter_coins=ctx.settings.starter_coins,
                    )
                    updated_text = format_riddle_text(riddle_poll, lang)
                    kb = build_riddle_keyboard(riddle_poll.id, lang, solved_or_revealed=True)
                    session.commit()
                    safe_edit_message(bot, chat_id, replied_msg_id, text=updated_text, reply_markup=kb)
                    win_msg = (
                        f"🎉 آفرین {user_mention(user.id, uname)}! درست حدس زدی (+۳۰ سکه 🪙 و +۱۵ XP)"
                        if lang == "fa"
                        else f"🎉 Spot on {user_mention(user.id, uname)}! Correct answer (+30 coins 🪙 & +15 XP)"
                    )
                    send_safe_message(bot, chat_id, win_msg, reply_to_message_id=message.message_id)
                    return

                # Wrong reply directly to riddle -> silently increment attempts counter on the card
                if len(guess_text) <= 40:
                    payload["attempts"] = int(payload.get("attempts", 0)) + 1
                    riddle_poll.set_payload(payload)
                    updated_text = format_riddle_text(riddle_poll, lang)
                    kb = build_riddle_keyboard(riddle_poll.id, lang, solved_or_revealed=False)
                    session.commit()
                    safe_edit_message(bot, chat_id, replied_msg_id, text=updated_text, reply_markup=kb)
                    return

            session.commit()
