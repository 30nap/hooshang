"""Handlers for multiplayer & solo games, lobby creation, inline callbacks, expiration & rematch."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from sqlalchemy import select
from telebot import TeleBot
from telebot.types import CallbackQuery, Message, User

from app.i18n import normalize_lang, t
from app.keyboards import build_active_games_keyboard, build_games_hub_keyboard
from app.models import GameSession
from app.services.economy import get_or_create_group_settings
from app.utils import (
    display_name_from_user,
    ensure_utc,
    is_chat_admin,
    is_group_chat,
    safe_answer_callback,
    safe_edit_message,
    send_safe_message,
    utcnow,
)

if TYPE_CHECKING:
    from app.bot import BotContext

logger = logging.getLogger(__name__)


def expire_stale_games(
    ctx: BotContext,
    chat_id: int,
    game_type: str | None = None,
    *,
    bot: TeleBot | None = None,
) -> int:
    """Auto-cancel any expired active/lobby games, refund coins, and clean up stale messages."""
    now = utcnow()
    expired_msgs: list[tuple[int, str]] = []
    with ctx.db.session() as session:
        gs_cfg = get_or_create_group_settings(
            session,
            chat_id,
            default_language=ctx.settings.default_language,
        )
        lang = normalize_lang(gs_cfg.language)
        stmt = select(GameSession).where(
            GameSession.chat_id == chat_id,
            GameSession.status.in_(("lobby", "active")),
        )
        if game_type:
            stmt = stmt.where(GameSession.game_type == game_type)
        open_games = list(session.execute(stmt).scalars().all())
        changed = False
        for gs in open_games:
            exp = ensure_utc(gs.expires_at)
            if exp is not None and exp <= now:
                engine = ctx.registry.get(gs.game_type)
                state = gs.get_state()
                if engine is not None:
                    engine.on_cancel(session, gs, state, ctx.settings)
                    gs.set_state(state)
                gs.status = "cancelled"
                changed = True
                if gs.message_id:
                    expired_msgs.append((int(gs.message_id), lang))
        if changed:
            session.commit()

    if bot is not None:
        for msg_id, msg_lang in expired_msgs:
            safe_edit_message(bot, chat_id, msg_id, text=t(msg_lang, "game_expired_ok"), reply_markup=None)
    return len(expired_msgs)


def _launch_game(
    bot: TeleBot,
    ctx: BotContext,
    *,
    chat_id: int,
    chat_type: str | None,
    chat_title: str,
    user: User,
    game_type: str,
    args: str = "",
    reply_to_message_id: int | None = None,
) -> str | None:
    """Create a new GameSession and send the interactive game message.

    Returns an error string if blocked/invalid, or None on success.
    """
    expire_stale_games(ctx, chat_id, game_type, bot=bot)
    creator_name = display_name_from_user(user)
    in_group = is_group_chat(chat_type)

    with ctx.db.session() as session:
        group_cfg = get_or_create_group_settings(
            session,
            chat_id,
            title=chat_title,
            default_language=ctx.settings.default_language,
        )
        lang = normalize_lang(group_cfg.language)
        engine = ctx.registry.get(game_type)
        if engine is None:
            session.commit()
            return t(lang, "unknown_game")

        if not in_group and not engine.allow_private:
            session.commit()
            return t(lang, "group_only")

        if not group_cfg.games_enabled:
            session.commit()
            return t(lang, "games_disabled")

        existing = session.execute(
            select(GameSession).where(
                GameSession.chat_id == chat_id,
                GameSession.game_type == game_type,
                GameSession.status.in_(("lobby", "active")),
            )
        ).scalar_one_or_none()
        if existing is not None:
            session.commit()
            return t(lang, "game_already_active")

        effective_args = args
        if not in_group and not effective_args and game_type in ("ttt", "rps"):
            effective_args = "bot"

        try:
            init_status, state, expires_at = engine.create_initial_state(
                session,
                chat_id,
                user.id,
                creator_name,
                getattr(user, "username", None),
                lang,
                ctx.settings,
                args=effective_args,
            )
        except ValueError as exc:
            session.rollback()
            return str(exc)

        game_session = GameSession(
            chat_id=chat_id,
            game_type=game_type,
            status=init_status,
            creator_id=user.id,
            expires_at=expires_at,
        )
        game_session.set_state(state)
        session.add(game_session)
        session.flush()
        text, markup = engine.render(game_session, state, lang)
        session.commit()
        game_id = game_session.id

    sent = send_safe_message(
        bot,
        chat_id,
        text,
        reply_markup=markup,
        reply_to_message_id=reply_to_message_id,
    )
    if sent:
        with ctx.db.session() as session:
            gs = session.get(GameSession, game_id)
            if gs is not None:
                gs.message_id = sent[0].message_id
                session.commit()
    return None


def start_game_from_callback(
    bot: TeleBot,
    ctx: BotContext,
    call: CallbackQuery,
    game_type: str,
) -> None:
    """Start a game triggered from the /games hub inline keyboard."""
    if not call.message or not call.from_user:
        return
    err = _launch_game(
        bot,
        ctx,
        chat_id=call.message.chat.id,
        chat_type=call.message.chat.type,
        chat_title=getattr(call.message.chat, "title", None) or "",
        user=call.from_user,
        game_type=game_type,
    )
    if err:
        safe_answer_callback(bot, call.id, err, show_alert=True)
        return
    safe_answer_callback(bot, call.id)


def send_active_games_panel(bot: TeleBot, ctx: BotContext, chat_id: int, lang: str) -> None:
    """List open lobby/active games in the chat with cancel buttons."""
    expire_stale_games(ctx, chat_id, bot=bot)
    with ctx.db.session() as session:
        open_games = list(
            session.execute(
                select(GameSession)
                .where(
                    GameSession.chat_id == chat_id,
                    GameSession.status.in_(("lobby", "active")),
                )
                .order_by(GameSession.id.desc())
            )
            .scalars()
            .all()
        )
    if not open_games:
        send_safe_message(bot, chat_id, t(lang, "no_active_games"))
        return
    send_safe_message(
        bot,
        chat_id,
        t(lang, "active_games_title"),
        reply_markup=build_active_games_keyboard(open_games, ctx.registry, lang),
    )


def _command_args(message: Message) -> str:
    text = (message.text or "").strip()
    parts = text.split(maxsplit=1)
    return parts[1].strip() if len(parts) > 1 else ""


def register_game_handlers(bot: TeleBot, ctx: BotContext) -> None:
    """Register game launcher commands, activegames, cancelgame, and g:* callbacks."""
    from app.bot import resolve_bot_username

    @bot.message_handler(commands=["games", "play"])
    def cmd_games_hub(message: Message) -> None:
        in_group = is_group_chat(message.chat.type)
        with ctx.db.session() as session:
            gs = get_or_create_group_settings(
                session,
                message.chat.id,
                title=getattr(message.chat, "title", None) or "",
                default_language=ctx.settings.default_language,
            )
            session.commit()
            lang = normalize_lang(gs.language)
            if in_group and not gs.games_enabled:
                send_safe_message(bot, message.chat.id, t(lang, "games_disabled"))
                return

        bot_username = None if in_group else resolve_bot_username(bot, ctx)
        title_key = "games_hub_title" if in_group else "games_hub_private_title"
        send_safe_message(
            bot,
            message.chat.id,
            t(lang, title_key),
            reply_markup=build_games_hub_keyboard(
                lang,
                is_group=in_group,
                bot_username=bot_username,
            ),
        )

    def _register_game_cmd(cmd: str, game_type: str, allow_reply_invite: bool = False) -> None:
        @bot.message_handler(commands=[cmd])
        def _handler(message: Message) -> None:
            if not message.from_user:
                return
            args = _command_args(message)
            if (
                allow_reply_invite
                and message.reply_to_message
                and message.reply_to_message.from_user
                and not message.reply_to_message.from_user.is_bot
            ):
                inv = str(message.reply_to_message.from_user.id)
                args = f"{inv} {args}".strip() if args else inv

            err = _launch_game(
                bot,
                ctx,
                chat_id=message.chat.id,
                chat_type=message.chat.type,
                chat_title=getattr(message.chat, "title", None) or "",
                user=message.from_user,
                game_type=game_type,
                args=args,
                reply_to_message_id=message.message_id,
            )
            if err:
                send_safe_message(
                    bot,
                    message.chat.id,
                    err,
                    reply_to_message_id=message.message_id,
                )

    _register_game_cmd("spy", "spy")
    _register_game_cmd("ttt", "ttt", allow_reply_invite=True)
    _register_game_cmd("rps", "rps", allow_reply_invite=True)
    _register_game_cmd("quiz", "quiz")
    _register_game_cmd("word", "word")
    _register_game_cmd("dice", "dice")
    _register_game_cmd("bj", "bj")
    _register_game_cmd("mine", "mine")
    _register_game_cmd("code", "code")

    @bot.message_handler(commands=["activegames"])
    def cmd_active_games(message: Message) -> None:
        with ctx.db.session() as session:
            gs_cfg = get_or_create_group_settings(
                session,
                message.chat.id,
                title=getattr(message.chat, "title", None) or "",
                default_language=ctx.settings.default_language,
            )
            session.commit()
            lang = normalize_lang(gs_cfg.language)
        send_active_games_panel(bot, ctx, message.chat.id, lang)

    @bot.message_handler(commands=["cancelgame"])
    def cmd_cancel_game(message: Message) -> None:
        if not message.from_user:
            return
        chat_id = message.chat.id
        admin = is_chat_admin(bot, chat_id, message.from_user.id, message.chat.type)
        filter_type = _command_args(message).lower().lstrip("/")

        with ctx.db.session() as session:
            gs_cfg = get_or_create_group_settings(
                session,
                chat_id,
                title=getattr(message.chat, "title", None) or "",
                default_language=ctx.settings.default_language,
            )
            lang = normalize_lang(gs_cfg.language)
            stmt = (
                select(GameSession)
                .where(
                    GameSession.chat_id == chat_id,
                    GameSession.status.in_(("lobby", "active")),
                )
                .order_by(GameSession.id.desc())
            )
            if filter_type:
                stmt = stmt.where(GameSession.game_type == filter_type)
            open_games = list(session.execute(stmt).scalars().all())
            if not open_games:
                session.commit()
                send_safe_message(bot, chat_id, t(lang, "no_active_games"))
                return

            target = open_games[0]
            if target.creator_id != message.from_user.id and not admin:
                session.commit()
                send_safe_message(bot, chat_id, t(lang, "not_allowed_cancel"))
                return

            engine = ctx.registry.get(target.game_type)
            state = target.get_state()
            if engine is not None:
                engine.on_cancel(session, target, state, ctx.settings)
                target.set_state(state)
            target.status = "cancelled"
            msg_id = target.message_id
            session.commit()

        if msg_id:
            safe_edit_message(bot, chat_id, msg_id, text=t(lang, "game_cancelled_ok"), reply_markup=None)
        else:
            send_safe_message(bot, chat_id, t(lang, "game_cancelled_ok"))

    @bot.callback_query_handler(func=lambda call: (call.data or "").startswith("g:"))
    def cb_game_action(call: CallbackQuery) -> None:
        if not call.message or not call.from_user:
            return
        parts = (call.data or "").split(":", maxsplit=3)
        if len(parts) < 3:
            return
        try:
            game_id = int(parts[1])
        except ValueError:
            safe_answer_callback(bot, call.id)
            return

        action = parts[2]
        param = parts[3] if len(parts) > 3 else None
        chat_id = call.message.chat.id
        chat_type = call.message.chat.type
        chat_title = getattr(call.message.chat, "title", None) or ""
        msg_id = call.message.message_id
        user = call.from_user
        admin = is_chat_admin(bot, chat_id, user.id, chat_type)

        with ctx.db.session() as session:
            gs_cfg = get_or_create_group_settings(
                session,
                chat_id,
                title=chat_title,
                default_language=ctx.settings.default_language,
            )
            lang = normalize_lang(gs_cfg.language)
            game_session = session.get(GameSession, game_id)
            if game_session is None or game_session.chat_id != chat_id:
                session.commit()
                safe_answer_callback(
                    bot,
                    call.id,
                    "این بازی دیگر در دسترس نیست." if lang == "fa" else "Game not found.",
                )
                return

            engine = ctx.registry.get(game_session.game_type)
            if engine is None:
                session.commit()
                safe_answer_callback(bot, call.id)
                return

            state = game_session.get_state()

            # Auto-expire stale sessions on interaction
            exp = ensure_utc(game_session.expires_at)
            if game_session.status in ("lobby", "active") and exp is not None and exp <= utcnow():
                engine.on_cancel(session, game_session, state, ctx.settings)
                game_session.set_state(state)
                game_session.status = "cancelled"
                session.commit()
                safe_answer_callback(bot, call.id, t(lang, "game_expired_ok"), show_alert=True)
                safe_edit_message(bot, chat_id, msg_id, text=t(lang, "game_expired_ok"), reply_markup=None)
                return

            if action == "rematch":
                if game_session.status not in ("finished", "cancelled"):
                    session.commit()
                    safe_answer_callback(bot, call.id)
                    return
                rematch_args = str(state.get("rematch_args") or "")
                gtype = game_session.game_type
                session.commit()
                err = _launch_game(
                    bot,
                    ctx,
                    chat_id=chat_id,
                    chat_type=chat_type,
                    chat_title=chat_title,
                    user=user,
                    game_type=gtype,
                    args=rematch_args,
                )
                if err:
                    safe_answer_callback(bot, call.id, err, show_alert=True)
                else:
                    safe_answer_callback(bot, call.id)
                return

            if action == "cancel":
                if game_session.status in ("finished", "cancelled"):
                    session.commit()
                    safe_answer_callback(bot, call.id)
                    return
                if user.id != game_session.creator_id and not admin:
                    session.commit()
                    safe_answer_callback(bot, call.id, t(lang, "not_allowed_cancel"), show_alert=True)
                    return
                engine.on_cancel(session, game_session, state, ctx.settings)
                game_session.set_state(state)
                game_session.status = "cancelled"
                target_msg_id = game_session.message_id or msg_id
                session.commit()
                safe_answer_callback(bot, call.id, t(lang, "game_cancelled_ok"))
                safe_edit_message(bot, chat_id, target_msg_id, text=t(lang, "game_cancelled_ok"), reply_markup=None)
                if target_msg_id != msg_id:
                    safe_edit_message(bot, chat_id, msg_id, reply_markup=None)
                return

            result = engine.handle_action(
                session,
                game_session,
                state,
                user_id=user.id,
                display_name=display_name_from_user(user),
                username=getattr(user, "username", None),
                is_admin=admin,
                action=action,
                param=param,
                lang=lang,
                settings=ctx.settings,
            )

            if result.edit_message:
                game_session.set_state(state)
                new_text, new_markup = engine.render(game_session, state, lang)
            else:
                new_text, new_markup = None, None
            session.commit()

        safe_answer_callback(bot, call.id, result.alert_text, show_alert=result.show_alert)
        if result.edit_message and new_text is not None:
            safe_edit_message(bot, chat_id, msg_id, text=new_text, reply_markup=new_markup)
        if result.announce_text:
            send_safe_message(bot, chat_id, result.announce_text)
