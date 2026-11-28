"""Two-player interactive 3x3 Tic-Tac-Toe engine with optional bets and smart Hooshang AI."""

from __future__ import annotations

import random
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session
from telebot.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.config import Settings
from app.games.base import (
    BOT_PLAYER_ID,
    BaseGame,
    GameActionResult,
    add_player_to_state,
    award_game_winners,
    deadline_iso,
    get_player_mention,
    get_player_name,
    get_turn_timeout,
    is_deadline_passed,
)
from app.models import GameSession
from app.services.economy import adjust_coins
from app.utils import format_num, to_ascii_digits, utcnow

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
MIN_TTT_BET = 10
MAX_TTT_BET = 500


class TicTacToeGame(BaseGame):
    """2-player (or vs Hooshang AI) interactive inline Tic-Tac-Toe."""

    game_type = "ttt"
    title_fa = "❌⭕ دوز دو نفره"
    title_en = "❌⭕ Tic-Tac-Toe"
    min_players = 2
    max_players = 2
    allow_private = True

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
        vs_bot = False
        bet = 0
        rematch_args = args.strip()

        for token in to_ascii_digits(args).strip().split():
            low = token.lower()
            if low in ("bot", "ai", "ربات", "هوشنگ"):
                vs_bot = True
            elif low.isdigit():
                val = int(low)
                # Large IDs (> 10000) come from reply-to-user invites
                if val > 10000 and val != creator_id:
                    invited_id = val
                elif val <= 10000:
                    bet = max(MIN_TTT_BET, min(val, MAX_TTT_BET))

        if vs_bot:
            bet = 0
            invited_id = None

        if bet > 0:
            ok, bal = adjust_coins(
                session,
                chat_id,
                creator_id,
                -bet,
                display_name=creator_name,
                username=creator_username,
                starter_coins=settings.starter_coins,
            )
            if not ok:
                raise ValueError(
                    f"سکه کافی برای شرط نداری! موجودی تو: {format_num(bal, lang)} سکه (شرط: {format_num(bet, lang)})"
                    if lang == "fa"
                    else f"Not enough coins for this bet! Balance: {bal}, bet: {bet}."
                )

        turn_timeout = get_turn_timeout(session, chat_id, settings)
        state: dict[str, Any] = {
            "players": {},
            "player_order": [],
            "invited_id": invited_id,
            "vs_bot": vs_bot,
            "bet": bet,
            "pot": bet,
            "turn_timeout": turn_timeout,
            "symbols": {},
            "board": [None] * 9,
            "win_line": [],
            "turn_uid": None,
            "turn_deadline": None,
            "winner_uid": None,
            "is_draw": False,
            "rematch_args": "bot" if vs_bot else (str(bet) if bet > 0 else rematch_args),
        }
        add_player_to_state(state, creator_id, creator_name, creator_username)

        if vs_bot:
            self._start_vs_bot(state, creator_id, lang, turn_timeout)
            return "active", state, utcnow() + timedelta(minutes=15)

        expires = utcnow() + timedelta(seconds=settings.game_lobby_timeout_seconds)
        return "lobby", state, expires

    def _start_vs_bot(
        self,
        state: dict[str, Any],
        human_id: int,
        lang: str,
        turn_timeout: int,
    ) -> None:
        bot_name = "هوشنگ" if lang == "fa" else "Hooshang"
        add_player_to_state(state, BOT_PLAYER_ID, bot_name, None)
        state["vs_bot"] = True
        state["symbols"] = {str(human_id): "❌", str(BOT_PLAYER_ID): "⭕"}
        state["turn_uid"] = human_id
        state["turn_deadline"] = deadline_iso(turn_timeout)

    def render(
        self,
        game_session: GameSession,
        state: dict[str, Any],
        lang: str,
    ) -> tuple[str, InlineKeyboardMarkup | None]:
        gid = game_session.id
        order: list[int] = state.get("player_order", [])
        creator_mention = get_player_mention(state, order[0]) if order else "-"
        bet = int(state.get("bet", 0))

        if game_session.status == "lobby":
            bet_note_fa = f"\n🪙 شرط ورودی: <b>{format_num(bet, lang)} سکه</b>" if bet else ""
            bet_note_en = f"\n🪙 Entry Wager: <b>{bet} coins</b>" if bet else ""
            if lang == "fa":
                text = (
                    "❌⭕ <b>چالش دوز دو نفره</b>\n\n"
                    f"👤 بازیکن اول: {creator_mention}{bet_note_fa}\n"
                    "⏳ منتظر حریف برای قبول چالش..."
                )
                rows = [
                    [
                        InlineKeyboardButton("⚔️ قبول چالش", callback_data=f"g:{gid}:join"),
                        InlineKeyboardButton("❌ لغو", callback_data=f"g:{gid}:cancel"),
                    ]
                ]
                if bet == 0 and not state.get("invited_id"):
                    rows.append(
                        [InlineKeyboardButton("🤖 بازی مقابل هوشنگ", callback_data=f"g:{gid}:vs_bot")]
                    )
            else:
                text = (
                    "❌⭕ <b>Tic-Tac-Toe Challenge</b>\n\n"
                    f"👤 Challenger: {creator_mention}{bet_note_en}\n"
                    "⏳ Waiting for an opponent..."
                )
                rows = [
                    [
                        InlineKeyboardButton("⚔️ Accept Challenge", callback_data=f"g:{gid}:join"),
                        InlineKeyboardButton("❌ Cancel", callback_data=f"g:{gid}:cancel"),
                    ]
                ]
                if bet == 0 and not state.get("invited_id"):
                    rows.append(
                        [InlineKeyboardButton("🤖 Play vs Hooshang", callback_data=f"g:{gid}:vs_bot")]
                    )
            return text, InlineKeyboardMarkup(rows)

        symbols: dict[str, str] = state.get("symbols", {})
        p1, p2 = order[0], order[1]
        p1_line = f"{symbols.get(str(p1), '❌')} {get_player_mention(state, p1)}"
        p2_line = f"{symbols.get(str(p2), '⭕')} {get_player_mention(state, p2)}"
        board: list[str | None] = state.get("board", [None] * 9)
        win_line = set(state.get("win_line", []))

        rows = []
        for r in range(3):
            row: list[InlineKeyboardButton] = []
            for c in range(3):
                idx = r * 3 + c
                cell = board[idx]
                if cell and idx in win_line:
                    label = "❎" if cell == "❌" else "🟢"
                else:
                    label = cell if cell else "⬜"
                cb = f"g:{gid}:move:{idx}" if game_session.status == "active" else f"g:{gid}:noop"
                row.append(InlineKeyboardButton(label, callback_data=cb))
            rows.append(row)

        title = self.title(lang)
        pot = int(state.get("pot", 0))

        if game_session.status == "finished":
            winner_uid = state.get("winner_uid")
            if state.get("is_draw"):
                if bet > 0:
                    res_line = (
                        f"🤝 <b>بازی مساوی شد!</b> (برگشت {format_num(bet, lang)} سکه)"
                        if lang == "fa"
                        else f"🤝 <b>It's a Draw!</b> ({bet} coins refunded)"
                    )
                else:
                    res_line = (
                        "🤝 <b>بازی مساوی شد!</b> (+۲۵ سکه به هر بازیکن)"
                        if lang == "fa"
                        else "🤝 <b>It's a Draw!</b> (+25 coins each)"
                    )
            elif winner_uid is not None and int(winner_uid) == BOT_PLAYER_ID:
                res_line = (
                    "🤖 <b>هوشنگ این دست را برد!</b> دفعه بعد جبران می‌کنی 😉"
                    if lang == "fa"
                    else "🤖 <b>Hooshang wins this round!</b> Better luck next rematch 😉"
                )
            else:
                w_mention = get_player_mention(state, int(winner_uid))
                if bet > 0:
                    res_line = (
                        f"🏆 <b>{w_mention} برنده شد!</b> (+{format_num(pot, lang)} سکه 🪙)"
                        if lang == "fa"
                        else f"🏆 <b>{w_mention} Wins!</b> (+{pot} coins 🪙)"
                    )
                else:
                    reward = 40 if state.get("vs_bot") else 70
                    res_line = (
                        f"🏆 <b>{w_mention} برنده شد!</b> (+{format_num(reward, lang)} سکه 🪙)"
                        if lang == "fa"
                        else f"🏆 <b>{w_mention} Wins!</b> (+{reward} coins 🪙)"
                    )

            rows.append(
                [
                    InlineKeyboardButton(
                        "🔄 بازی مجدد" if lang == "fa" else "🔄 Rematch",
                        callback_data=f"g:{gid}:rematch",
                    )
                ]
            )
            text = f"<b>{title}</b>\n{p1_line}  ⚔️  {p2_line}\n\n{res_line}"
            return text, InlineKeyboardMarkup(rows)

        turn_uid = int(state["turn_uid"])
        turn_sym = symbols.get(str(turn_uid), "❌")
        turn_mention = get_player_mention(state, turn_uid)

        if lang == "fa":
            ctrl_row = []
            if not state.get("vs_bot"):
                ctrl_row.append(
                    InlineKeyboardButton("⏰ ادعای برد (تاخیر حریف)", callback_data=f"g:{gid}:timeout")
                )
            ctrl_row.append(InlineKeyboardButton("❌ لغو", callback_data=f"g:{gid}:cancel"))
            rows.append(ctrl_row)
            bet_hdr = f" | 💰 جایزه: {format_num(pot, lang)} سکه" if bet > 0 else ""
            text = (
                f"<b>{title}</b>{bet_hdr}\n{p1_line}  ⚔️  {p2_line}\n\n"
                f"🎯 نوبت: {turn_sym} {turn_mention}"
            )
        else:
            ctrl_row = []
            if not state.get("vs_bot"):
                ctrl_row.append(
                    InlineKeyboardButton("⏰ Claim Timeout", callback_data=f"g:{gid}:timeout")
                )
            ctrl_row.append(InlineKeyboardButton("❌ Cancel", callback_data=f"g:{gid}:cancel"))
            rows.append(ctrl_row)
            bet_hdr = f" | 💰 Pot: {pot} coins" if bet > 0 else ""
            text = (
                f"<b>{title}</b>{bet_hdr}\n{p1_line}  ⚔️  {p2_line}\n\n"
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
        turn_timeout = int(state.get("turn_timeout") or get_turn_timeout(session, game_session.chat_id, settings))

        if action == "vs_bot" and game_session.status == "lobby":
            if user_id != game_session.creator_id and not is_admin:
                return GameActionResult(
                    edit_message=False,
                    alert_text="فقط سازنده بازی می‌تواند مقابل هوشنگ بازی کند." if lang == "fa" else "Only the creator can switch to vs AI.",
                )
            if int(state.get("bet", 0)) > 0:
                return GameActionResult(
                    edit_message=False,
                    alert_text="بازی با هوشنگ بدون شرط سکه است!" if lang == "fa" else "AI matches cannot use coin wagers!",
                )
            self._start_vs_bot(state, order[0], lang, turn_timeout)
            state["rematch_args"] = "bot"
            game_session.status = "active"
            game_session.expires_at = utcnow() + timedelta(minutes=15)
            return GameActionResult(alert_text="مبارزه با هوشنگ شروع شد! 🤖" if lang == "fa" else "Match vs Hooshang started! 🤖")

        if action == "join" and game_session.status == "lobby":
            if user_id in order:
                return GameActionResult(
                    edit_message=False,
                    alert_text="خودت این چالش را ساختی! منتظر حریف بمان 😄" if lang == "fa" else "You created this challenge! Wait for an opponent 😄",
                )
            invited_id = state.get("invited_id")
            if invited_id and user_id != int(invited_id):
                return GameActionResult(
                    edit_message=False,
                    alert_text="این چالش اختصاصی برای فرد دیگری فرستاده شده است!" if lang == "fa" else "This challenge was sent to another player!",
                )

            bet = int(state.get("bet", 0))
            if bet > 0:
                ok, bal = adjust_coins(
                    session,
                    game_session.chat_id,
                    user_id,
                    -bet,
                    display_name=display_name,
                    username=username,
                    starter_coins=settings.starter_coins,
                )
                if not ok:
                    return GameActionResult(
                        edit_message=False,
                        alert_text=(
                            f"سکه کافی نداری! موجودی: {format_num(bal, lang)} سکه"
                            if lang == "fa"
                            else f"Not enough coins! Balance: {bal}"
                        ),
                        show_alert=True,
                    )
                state["pot"] = int(state.get("pot", 0)) + bet

            add_player_to_state(state, user_id, display_name, username)
            p1, p2 = state["player_order"][0], state["player_order"][1]
            first, second = (p1, p2) if random.choice([True, False]) else (p2, p1)
            state["symbols"] = {str(first): "❌", str(second): "⭕"}
            state["turn_uid"] = first
            state["turn_deadline"] = deadline_iso(turn_timeout)
            game_session.status = "active"
            game_session.expires_at = utcnow() + timedelta(minutes=15)
            return GameActionResult(alert_text="بازی شروع شد! ❌⭕" if lang == "fa" else "Match started! ❌⭕")

        if game_session.status != "active":
            return GameActionResult(edit_message=False)

        if user_id not in order:
            return GameActionResult(
                edit_message=False,
                alert_text="ظرفیت این بازی دونفره تکمیل شده است!" if lang == "fa" else "You're not a player in this match!",
            )

        if action == "timeout" and not state.get("vs_bot"):
            turn_uid = int(state["turn_uid"])
            if user_id == turn_uid:
                return GameActionResult(
                    edit_message=False,
                    alert_text="الان نوبت خودت است! حرکتت را بزن 😄" if lang == "fa" else "It's your own turn!",
                )
            if not is_deadline_passed(state.get("turn_deadline")):
                return GameActionResult(
                    edit_message=False,
                    alert_text="هنوز مهلت نوبت حریف تمام نشده است!" if lang == "fa" else "Opponent still has time left!",
                )
            self._finish_with_winner(session, game_session, state, user_id, settings)
            return GameActionResult(
                alert_text="مهلت حریف تمام شد — برنده شدی! 🏆" if lang == "fa" else "Opponent timed out — you win! 🏆"
            )

        if action == "move" and param is not None:
            if user_id != int(state["turn_uid"]):
                return GameActionResult(
                    edit_message=False,
                    alert_text="الان نوبت تو نیست!" if lang == "fa" else "Not your turn!",
                )
            try:
                idx = int(param)
            except ValueError:
                return GameActionResult(edit_message=False)
            board: list[str | None] = state["board"]
            if not (0 <= idx < 9) or board[idx] is not None:
                return GameActionResult(
                    edit_message=False,
                    alert_text="این خانه قبلاً انتخاب شده است!" if lang == "fa" else "Square already taken!",
                )

            sym = state["symbols"][str(user_id)]
            board[idx] = sym
            win_coords = self._find_win_line(board, sym)
            if win_coords is not None:
                state["win_line"] = list(win_coords)
                self._finish_with_winner(session, game_session, state, user_id, settings)
                return GameActionResult(alert_text="تبریک! برنده شدی 🏆" if lang == "fa" else "You win! 🏆")

            if all(cell is not None for cell in board):
                self._finish_draw(session, game_session, state, settings)
                return GameActionResult(alert_text="بازی مساوی شد 🤝" if lang == "fa" else "Draw! 🤝")

            if state.get("vs_bot"):
                bot_sym = state["symbols"][str(BOT_PLAYER_ID)]
                bot_idx = self._choose_bot_move(board, bot_sym=bot_sym, human_sym=sym)
                if bot_idx is not None:
                    board[bot_idx] = bot_sym
                    bot_win = self._find_win_line(board, bot_sym)
                    if bot_win is not None:
                        state["win_line"] = list(bot_win)
                        self._finish_with_winner(session, game_session, state, BOT_PLAYER_ID, settings)
                        return GameActionResult(
                            alert_text="🤖 هوشنگ برنده شد!" if lang == "fa" else "🤖 Hooshang won!"
                        )
                    if all(cell is not None for cell in board):
                        self._finish_draw(session, game_session, state, settings)
                        return GameActionResult(alert_text="بازی مساوی شد 🤝" if lang == "fa" else "Draw! 🤝")
                state["turn_uid"] = user_id
                state["turn_deadline"] = deadline_iso(turn_timeout)
                return GameActionResult()

            other_uid = order[1] if order[0] == user_id else order[0]
            state["turn_uid"] = other_uid
            state["turn_deadline"] = deadline_iso(turn_timeout)
            return GameActionResult(
                alert_text=f"نوبت {get_player_name(state, other_uid)}" if lang == "fa" else f"{get_player_name(state, other_uid)}'s turn"
            )

        return GameActionResult(edit_message=False)

    def on_cancel(
        self,
        session: Session,
        game_session: GameSession,
        state: dict[str, Any],
        settings: Settings,
    ) -> None:
        bet = int(state.get("bet", 0))
        if bet <= 0 or state.get("refunded") or state.get("rewards_granted"):
            return
        state["refunded"] = True
        for uid in state.get("player_order", []):
            if int(uid) <= 0:
                continue
            info = state.get("players", {}).get(str(uid), {})
            adjust_coins(
                session,
                game_session.chat_id,
                int(uid),
                bet,
                display_name=str(info.get("name") or "Player"),
                username=info.get("username"),
                starter_coins=settings.starter_coins,
            )

    def _finish_with_winner(
        self,
        session: Session,
        game_session: GameSession,
        state: dict[str, Any],
        winner_uid: int,
        settings: Settings,
    ) -> None:
        state["winner_uid"] = winner_uid
        game_session.status = "finished"
        bet = int(state.get("bet", 0))
        pot = int(state.get("pot", 0))
        if bet > 0:
            deltas = {uid: (pot if uid == winner_uid else 0) for uid in state.get("player_order", []) if uid > 0}
            award_game_winners(
                session,
                game_session,
                state,
                {winner_uid},
                settings,
                custom_coin_deltas=deltas,
                xp_winner=40,
                xp_participant=15,
            )
            return

        coins_win = 40 if state.get("vs_bot") else 70
        coins_part = 5 if state.get("vs_bot") else 15
        award_game_winners(
            session,
            game_session,
            state,
            {winner_uid},
            settings,
            coins_winner=coins_win,
            coins_participant=coins_part,
        )

    def _finish_draw(
        self,
        session: Session,
        game_session: GameSession,
        state: dict[str, Any],
        settings: Settings,
    ) -> None:
        state["is_draw"] = True
        game_session.status = "finished"
        bet = int(state.get("bet", 0))
        if bet > 0:
            deltas = {uid: bet for uid in state.get("player_order", []) if uid > 0}
            award_game_winners(
                session,
                game_session,
                state,
                set(),
                settings,
                custom_coin_deltas=deltas,
                xp_participant=15,
            )
            return
        award_game_winners(
            session,
            game_session,
            state,
            set(),
            settings,
            xp_participant=15,
            coins_participant=15 if state.get("vs_bot") else 25,
        )

    @classmethod
    def _find_win_line(cls, board: list[str | None], sym: str) -> tuple[int, int, int] | None:
        for a, b, c in _WIN_LINES:
            if board[a] == sym and board[b] == sym and board[c] == sym:
                return (a, b, c)
        return None

    @classmethod
    def _choose_bot_move(cls, board: list[str | None], *, bot_sym: str, human_sym: str) -> int | None:
        empty = [i for i, cell in enumerate(board) if cell is None]
        if not empty:
            return None
        # 1. Win if possible
        for idx in empty:
            board[idx] = bot_sym
            if cls._find_win_line(board, bot_sym) is not None:
                board[idx] = None
                return idx
            board[idx] = None
        # 2. Block human immediate win
        for idx in empty:
            board[idx] = human_sym
            if cls._find_win_line(board, human_sym) is not None:
                board[idx] = None
                return idx
            board[idx] = None
        # 3. Slight smart heuristic (85% tactical center/corner, 15% playful)
        if random.random() < 0.85:
            if 4 in empty:
                return 4
            corners = [i for i in (0, 2, 6, 8) if i in empty]
            if corners:
                return random.choice(corners)
        return random.choice(empty)
