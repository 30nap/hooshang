"""Two-player Best-of-3 Rock-Paper-Scissors hidden-pick duel engine."""

from __future__ import annotations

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
    get_player_mention,
    get_player_name,
)
from app.models import GameSession
from app.utils import format_num, utcnow

_CHOICES = ("rock", "paper", "scissors")
_BEATS = {"rock": "scissors", "scissors": "paper", "paper": "rock"}
_EMOJI = {"rock": "🪨", "paper": "📄", "scissors": "✂️"}
_LABEL_FA = {"rock": "🪨 سنگ", "paper": "📄 کاغذ", "scissors": "✂️ قیچی"}
_LABEL_EN = {"rock": "🪨 Rock", "paper": "📄 Paper", "scissors": "✂️ Scissors"}


class RpsGame(BaseGame):
    """Best-of-3 hidden-selection Rock-Paper-Scissors duel."""

    game_type = "rps"
    title_fa = "🪨📄✂️ سنگ-کاغذ-قیچی"
    title_en = "🪨📄✂️ Rock-Paper-Scissors"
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
            "scores": {str(creator_id): 0},
            "picks": {},
            "round": 1,
            "last_summary": None,
            "winner_uid": None,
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
                    "🪨📄✂️ <b>دوئل سنگ-کاغذ-قیچی (۳ دستی)</b>\n\n"
                    f"👤 چالش‌گر: {creator_mention}\n"
                    "⏳ منتظر یک نفر برای قبول دوئل..."
                )
                kb = InlineKeyboardMarkup(
                    [
                        [
                            InlineKeyboardButton("⚔️ قبول دوئل", callback_data=f"g:{gid}:join"),
                            InlineKeyboardButton("❌ لغو", callback_data=f"g:{gid}:cancel"),
                        ]
                    ]
                )
            else:
                text = (
                    "🪨📄✂️ <b>Rock-Paper-Scissors Duel (Best of 3)</b>\n\n"
                    f"👤 Challenger: {creator_mention}\n"
                    "⏳ Waiting for an opponent..."
                )
                kb = InlineKeyboardMarkup(
                    [
                        [
                            InlineKeyboardButton("⚔️ Accept Duel", callback_data=f"g:{gid}:join"),
                            InlineKeyboardButton("❌ Cancel", callback_data=f"g:{gid}:cancel"),
                        ]
                    ]
                )
            return text, kb

        p1, p2 = order[0], order[1]
        scores = state.get("scores", {})
        s1 = int(scores.get(str(p1), 0))
        s2 = int(scores.get(str(p2), 0))
        score_line = (
            f"{get_player_mention(state, p1)} <b>{format_num(s1, lang)}</b> - "
            f"<b>{format_num(s2, lang)}</b> {get_player_mention(state, p2)}"
        )
        last_summary = state.get("last_summary")
        last_block = f"\n\n{last_summary}" if last_summary else ""

        if game_session.status == "finished":
            winner_uid = int(state["winner_uid"])
            w_mention = get_player_mention(state, winner_uid)
            if lang == "fa":
                text = (
                    f"🪨📄✂️ <b>پایان دوئل!</b>\n{score_line}{last_block}\n\n"
                    f"🏆 <b>برنده نهایی: {w_mention}</b> (+۷۰ سکه 🪙)"
                )
            else:
                text = (
                    f"🪨📄✂️ <b>Duel Finished!</b>\n{score_line}{last_block}\n\n"
                    f"🏆 <b>Match Winner: {w_mention}</b> (+70 coins 🪙)"
                )
            return text, None

        picks = state.get("picks", {})
        p1_status = "✅" if str(p1) in picks else "⏳"
        p2_status = "✅" if str(p2) in picks else "⏳"
        labels = _LABEL_FA if lang == "fa" else _LABEL_EN

        kb = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(labels["rock"], callback_data=f"g:{gid}:pick:rock"),
                    InlineKeyboardButton(labels["paper"], callback_data=f"g:{gid}:pick:paper"),
                    InlineKeyboardButton(labels["scissors"], callback_data=f"g:{gid}:pick:scissors"),
                ],
                [
                    InlineKeyboardButton(
                        "❌ لغو" if lang == "fa" else "❌ Cancel",
                        callback_data=f"g:{gid}:cancel",
                    )
                ],
            ]
        )

        if lang == "fa":
            text = (
                f"🪨📄✂️ <b>دوئل سنگ-کاغذ-قیچی — دست {format_num(state.get('round', 1), lang)}</b>\n"
                f"{score_line}{last_block}\n\n"
                f"وضعیت انتخاب مخفی: {get_player_name(state, p1)} {p1_status} | {get_player_name(state, p2)} {p2_status}\n"
                "👇 انتخابت رو بزن (حریف تا وقتی خودش نزنه نمی‌بینه!):"
            )
        else:
            text = (
                f"🪨📄✂️ <b>RPS Duel — Round {state.get('round', 1)}</b>\n"
                f"{score_line}{last_block}\n\n"
                f"Hidden picks: {get_player_name(state, p1)} {p1_status} | {get_player_name(state, p2)} {p2_status}\n"
                "👇 Pick below (stays hidden until both choose!):"
            )
        return text, kb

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
        if game_session.status in ("finished", "cancelled"):
            return GameActionResult(edit_message=False)

        order: list[int] = state.get("player_order", [])
        if action == "join" and game_session.status == "lobby":
            if user_id in order:
                return GameActionResult(
                    edit_message=False,
                    alert_text="خودت منتظر حریفی!" if lang == "fa" else "You're waiting for an opponent!",
                )
            invited_id = state.get("invited_id")
            if invited_id and user_id != int(invited_id):
                return GameActionResult(
                    edit_message=False,
                    alert_text="این دوئل برای شخص دیگری ارسال شده!" if lang == "fa" else "This duel is for someone else!",
                )
            add_player_to_state(state, user_id, display_name, username)
            state["scores"][str(user_id)] = 0
            game_session.status = "active"
            game_session.expires_at = utcnow() + timedelta(minutes=10)
            return GameActionResult(alert_text="دوئل شروع شد!" if lang == "fa" else "Duel started!")

        if game_session.status != "active":
            return GameActionResult(edit_message=False)

        if user_id not in order:
            return GameActionResult(
                edit_message=False,
                alert_text="شما عضو این دوئل نیستید!" if lang == "fa" else "You are not in this duel!",
            )

        if action == "pick" and param in _CHOICES:
            picks = state.setdefault("picks", {})
            if str(user_id) in picks:
                return GameActionResult(
                    edit_message=False,
                    alert_text="قبلاً تو این دست انتخاب کردی!" if lang == "fa" else "Already locked in for this round!",
                )
            picks[str(user_id)] = param
            p1, p2 = order[0], order[1]
            if str(p1) not in picks or str(p2) not in picks:
                return GameActionResult(
                    alert_text=f"انتخابت ({_EMOJI[param]}) ثبت شد! منتظر حریف..." if lang == "fa" else f"Locked {_EMOJI[param]}! Waiting for opponent..."
                )

            c1, c2 = picks[str(p1)], picks[str(p2)]
            n1, n2 = get_player_name(state, p1), get_player_name(state, p2)
            reveal = f"{n1}: {_EMOJI[c1]}  vs  {_EMOJI[c2]} :{n2}"
            if c1 == c2:
                state["last_summary"] = (
                    f"🤝 مساوی! ({reveal})" if lang == "fa" else f"🤝 Tie round! ({reveal})"
                )
            elif _BEATS[c1] == c2:
                state["scores"][str(p1)] += 1
                state["last_summary"] = (
                    f"⚡ {n1} این دست رو برد! ({reveal})"
                    if lang == "fa"
                    else f"⚡ {n1} wins the round! ({reveal})"
                )
            else:
                state["scores"][str(p2)] += 1
                state["last_summary"] = (
                    f"⚡ {n2} این دست رو برد! ({reveal})"
                    if lang == "fa"
                    else f"⚡ {n2} wins the round! ({reveal})"
                )

            state["picks"] = {}
            s1, s2 = state["scores"][str(p1)], state["scores"][str(p2)]
            if s1 >= 2 or s2 >= 2:
                winner_uid = p1 if s1 >= 2 else p2
                state["winner_uid"] = winner_uid
                game_session.status = "finished"
                award_game_winners(session, game_session, state, {winner_uid}, settings, coins_winner=70)
                return GameActionResult()

            state["round"] += 1
            return GameActionResult()

        return GameActionResult(edit_message=False)
