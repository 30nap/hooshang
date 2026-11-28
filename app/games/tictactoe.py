"""Two-player interactive 3x3 Tic-Tac-Toe game engine."""

from __future__ import annotations

import random
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session
from telebot.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.config import Settings
from app.games.base import (
    BaseGame,
    GameActionResult,
    add_player_to_state,
    award_game_winners,
    deadline_iso,
    get_player_mention,
    get_player_name,
    is_deadline_passed,
)
from app.models import GameSession
from app.utils import utcnow

_WIN_LINES: tuple[tuple[int, int, int], ...] = (
    (0, 1, 2),
    (3, 4, 5),
    (6, 7, 8),
    (0, 3, 6),
    (1, 4, 7),
    (2, 5, 8),
    (0, 4, 8),
    (2, 4, 6),
)


class TicTacToeGame(BaseGame):
    """2-player interactive inline Tic-Tac-Toe."""

    game_type = "ttt"
    title_fa = "❌⭕ دوز دو نفره"
    title_en = "❌⭕ Tic-Tac-Toe"
    min_players = 2
    max_players = 2

    def create_initial_state(
        self,
        session: Session,
        chat_id: int,
        creator_id: int,
        creator_name: str,
        creator_username: str | None,
        lang: str,
        settings: Settings,
        args: str = "",
    ) -> tuple[str, dict[str, Any], datetime | None]:
        invited_id: int | None = None
        if args.strip().isdigit():
            parsed = int(args.strip())
            if parsed != creator_id:
                invited_id = parsed

        state: dict[str, Any] = {
            "players": {},
            "player_order": [],
            "invited_id": invited_id,
            "symbols": {},
            "board": [None] * 9,
            "turn_uid": None,
            "turn_deadline": None,
            "winner_uid": None,
            "is_draw": False,
        }
        add_player_to_state(state, creator_id, creator_name, creator_username)
        expires = utcnow() + timedelta(seconds=settings.game_lobby_timeout_seconds)
        return "lobby", state, expires

    def render(
        self,
        game_session: GameSession,
        state: dict[str, Any],
        lang: str,
    ) -> tuple[str, InlineKeyboardMarkup | None]:
        gid = game_session.id
        order: list[int] = state.get("player_order", [])
        creator_mention = get_player_mention(state, order[0]) if order else "-"

        if game_session.status == "lobby":
            if lang == "fa":
                text = (
                    "❌⭕ <b>چالش دوز دو نفره</b>\n\n"
                    f"👤 بازیکن اول: {creator_mention}\n"
                    "⏳ منتظر حریف برای قبول چالش..."
                )
                kb = InlineKeyboardMarkup(
                    [
                        [
                            InlineKeyboardButton("⚔️ قبول چالش", callback_data=f"g:{gid}:join"),
                            InlineKeyboardButton("❌ لغو", callback_data=f"g:{gid}:cancel"),
                        ]
                    ]
                )
            else:
                text = (
                    "❌⭕ <b>Tic-Tac-Toe Challenge</b>\n\n"
                    f"👤 Challenger: {creator_mention}\n"
                    "⏳ Waiting for an opponent..."
                )
                kb = InlineKeyboardMarkup(
                    [
                        [
                            InlineKeyboardButton("⚔️ Accept Challenge", callback_data=f"g:{gid}:join"),
                            InlineKeyboardButton("❌ Cancel", callback_data=f"g:{gid}:cancel"),
                        ]
                    ]
                )
            return text, kb

        symbols: dict[str, str] = state.get("symbols", {})
        p1, p2 = order[0], order[1]
        p1_line = f"{symbols.get(str(p1), '❌')} {get_player_mention(state, p1)}"
        p2_line = f"{symbols.get(str(p2), '⭕')} {get_player_mention(state, p2)}"
        board: list[str | None] = state.get("board", [None] * 9)

        rows: list[list[InlineKeyboardButton]] = []
        for r in range(3):
            row: list[InlineKeyboardButton] = []
            for c in range(3):
                idx = r * 3 + c
                cell = board[idx]
                label = cell if cell else "⬜"
                cb = f"g:{gid}:move:{idx}" if game_session.status == "active" else f"g:{gid}:noop"
                row.append(InlineKeyboardButton(label, callback_data=cb))
            rows.append(row)

        if game_session.status == "finished":
            winner_uid = state.get("winner_uid")
            if state.get("is_draw"):
                res_line = "🤝 <b>بازی مساوی شد!</b> (+۲۵ سکه به هر دو)" if lang == "fa" else "🤝 <b>It's a Draw!</b> (+25 coins each)"
            else:
                w_mention = get_player_mention(state, int(winner_uid))
                res_line = f"🏆 <b>{w_mention} برنده شد!</b> (+۷۰ سکه)" if lang == "fa" else f"🏆 <b>{w_mention} Wins!</b> (+70 coins)"
            text = f"❌⭕ <b>دوز دو نفره</b>\n{p1_line}  vs  {p2_line}\n\n{res_line}"
            return text, InlineKeyboardMarkup(rows)

        turn_uid = int(state["turn_uid"])
        turn_sym = symbols.get(str(turn_uid), "❌")
        turn_mention = get_player_mention(state, turn_uid)

        if lang == "fa":
            rows.append(
                [
                    InlineKeyboardButton("⏰ ادعای برد (تاخیر حریف)", callback_data=f"g:{gid}:timeout"),
                    InlineKeyboardButton("❌ لغو", callback_data=f"g:{gid}:cancel"),
                ]
            )
            text = (
                f"❌⭕ <b>دوز دو نفره</b>\n{p1_line}  vs  {p2_line}\n\n"
                f"🎯 نوبت: {turn_sym} {turn_mention}"
            )
        else:
            rows.append(
                [
                    InlineKeyboardButton("⏰ Claim Timeout", callback_data=f"g:{gid}:timeout"),
                    InlineKeyboardButton("❌ Cancel", callback_data=f"g:{gid}:cancel"),
                ]
            )
            text = (
                f"❌⭕ <b>Tic-Tac-Toe</b>\n{p1_line}  vs  {p2_line}\n\n"
                f"🎯 Turn: {turn_sym} {turn_mention}"
            )
        return text, InlineKeyboardMarkup(rows)

    def handle_action(
        self,
        session: Session,
        game_session: GameSession,
        state: dict[str, Any],
        *,
        user_id: int,
        display_name: str,
        username: str | None,
        is_admin: bool,
        action: str,
        param: str | None,
        lang: str,
        settings: Settings,
    ) -> GameActionResult:
        if action == "noop" or game_session.status in ("finished", "cancelled"):
            return GameActionResult(edit_message=False)

        order: list[int] = state.get("player_order", [])
        if action == "join" and game_session.status == "lobby":
            if user_id in order:
                return GameActionResult(
                    edit_message=False,
                    alert_text="خودت که این چالش رو ساختی! منتظر حریف بمون 😄" if lang == "fa" else "You created this challenge! Wait for a friend 😄",
                )
            invited_id = state.get("invited_id")
            if invited_id and user_id != int(invited_id):
                return GameActionResult(
                    edit_message=False,
                    alert_text="این چالش اختصاصی برای کاربر دیگری فرستاده شده!" if lang == "fa" else "This duel was sent to another player!",
                )
            add_player_to_state(state, user_id, display_name, username)
            p1, p2 = state["player_order"][0], state["player_order"][1]
            first, second = (p1, p2) if random.choice([True, False]) else (p2, p1)
            state["symbols"] = {str(first): "❌", str(second): "⭕"}
            state["turn_uid"] = first
            state["turn_deadline"] = deadline_iso(settings.game_turn_timeout_seconds)
            game_session.status = "active"
            game_session.expires_at = utcnow() + timedelta(minutes=15)
            return GameActionResult(alert_text="بازی شروع شد! ❌⭕" if lang == "fa" else "Match started! ❌⭕")

        if game_session.status != "active":
            return GameActionResult(edit_message=False)

        if user_id not in order:
            return GameActionResult(
                edit_message=False,
                alert_text="این بازی دونفره تکمیل شده!" if lang == "fa" else "You're not in this match!",
            )

        if action == "timeout":
            turn_uid = int(state["turn_uid"])
            if user_id == turn_uid:
                return GameActionResult(
                    edit_message=False,
                    alert_text="الان نوبت خودته! حرکتت رو بزن 😄" if lang == "fa" else "It's your own turn!",
                )
            if not is_deadline_passed(state.get("turn_deadline")):
                return GameActionResult(
                    edit_message=False,
                    alert_text="هنوز زمان نوبت حریف تموم نشده!" if lang == "fa" else "Opponent still has time left!",
                )
            state["winner_uid"] = user_id
            game_session.status = "finished"
            award_game_winners(session, game_session, state, {user_id}, settings, coins_winner=70)
            return GameActionResult(alert_text="حریف وقتش تموم شد — بردی! 🏆" if lang == "fa" else "Opponent timed out — you win! 🏆")

        if action == "move" and param is not None:
            if user_id != int(state["turn_uid"]):
                return GameActionResult(
                    edit_message=False,
                    alert_text="نوبت تو نیست!" if lang == "fa" else "Not your turn!",
                )
            try:
                idx = int(param)
            except ValueError:
                return GameActionResult(edit_message=False)
            board: list[str | None] = state["board"]
            if not (0 <= idx < 9) or board[idx] is not None:
                return GameActionResult(
                    edit_message=False,
                    alert_text="این خونه پره!" if lang == "fa" else "Square already taken!",
                )

            sym = state["symbols"][str(user_id)]
            board[idx] = sym
            if self._has_won(board, sym):
                state["winner_uid"] = user_id
                game_session.status = "finished"
                award_game_winners(session, game_session, state, {user_id}, settings, coins_winner=70)
                return GameActionResult(alert_text="تبریک! بردی 🏆" if lang == "fa" else "You win! 🏆")

            if all(cell is not None for cell in board):
                state["is_draw"] = True
                game_session.status = "finished"
                award_game_winners(
                    session,
                    game_session,
                    state,
                    set(),
                    settings,
                    xp_participant=15,
                    coins_participant=25,
                )
                return GameActionResult(alert_text="مساوی شد 🤝" if lang == "fa" else "Draw! 🤝")

            other_uid = order[1] if order[0] == user_id else order[0]
            state["turn_uid"] = other_uid
            state["turn_deadline"] = deadline_iso(settings.game_turn_timeout_seconds)
            return GameActionResult(
                alert_text=f"نوبت {get_player_name(state, other_uid)}" if lang == "fa" else f"{get_player_name(state, other_uid)}'s turn"
            )

        return GameActionResult(edit_message=False)

    @staticmethod
    def _has_won(board: list[str | None], sym: str) -> bool:
        return any(board[a] == sym and board[b] == sym and board[c] == sym for a, b, c in _WIN_LINES)
