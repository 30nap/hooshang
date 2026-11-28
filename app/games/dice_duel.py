"""Virtual-coin multiplayer Dice Battle game engine."""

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
    get_player_mention,
    rematch_keyboard,
)
from app.models import GameSession
from app.services.economy import adjust_coins
from app.utils import format_num, to_ascii_digits, utcnow

DEFAULT_DICE_BET = 50
MIN_DICE_BET = 10
MAX_DICE_BET = 1000


class DiceDuelGame(BaseGame):
    """Multiplayer 2d6 pot game using virtual group coins."""

    game_type = "dice"
    title_fa = "🎲 دوئل تاس امتیازی"
    title_en = "🎲 Dice Battle"
    min_players = 2
    max_players = 8
    allow_private = False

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
        bet = DEFAULT_DICE_BET
        clean_arg = to_ascii_digits(args).strip()
        if clean_arg:
            if not clean_arg.isdigit():
                raise ValueError(
                    f"مبلغ شرط باید عددی بین {format_num(MIN_DICE_BET, lang)} تا {format_num(MAX_DICE_BET, lang)} سکه باشد؛ مثلاً: /dice 50"
                    if lang == "fa"
                    else f"Bet must be a number between {MIN_DICE_BET} and {MAX_DICE_BET}, e.g. /dice 50"
                )
            bet = max(MIN_DICE_BET, min(int(clean_arg), MAX_DICE_BET))

        ok, balance = adjust_coins(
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
                f"سکه کافی نداری! موجودی تو: {format_num(balance, lang)} سکه (ورودی: {format_num(bet, lang)})"
                if lang == "fa"
                else f"Not enough coins! Balance: {balance}, entry fee: {bet}."
            )

        d1, d2 = random.randint(1, 6), random.randint(1, 6)
        state: dict[str, Any] = {
            "players": {},
            "player_order": [],
            "bet": bet,
            "pot": bet,
            "rolls": {str(creator_id): [d1, d2]},
            "winner_ids": [],
            "payout_per_winner": 0,
            "rematch_args": str(bet),
        }
        add_player_to_state(state, creator_id, creator_name, creator_username)
        expires = utcnow() + timedelta(seconds=settings.game_lobby_timeout_seconds)
        return "active", state, expires

    def render(
        self,
        game_session: GameSession,
        state: dict[str, Any],
        lang: str,
    ) -> tuple[str, InlineKeyboardMarkup | None]:
        gid = game_session.id
        bet = int(state.get("bet", DEFAULT_DICE_BET))
        pot = int(state.get("pot", bet))
        rolls: dict[str, list[int]] = state.get("rolls", {})
        order: list[int] = state.get("player_order", [])

        roll_lines: list[str] = []
        for uid in order:
            d1, d2 = rolls[str(uid)]
            total = d1 + d2
            double_tag = (" ✨ جفت!" if lang == "fa" else " ✨ Doubles!") if d1 == d2 else ""
            roll_lines.append(
                f"• {get_player_mention(state, uid)}: 🎲 {format_num(d1, lang)} + {format_num(d2, lang)} = <b>{format_num(total, lang)}</b>{double_tag}"
            )

        if game_session.status == "finished":
            winners = [int(uid) for uid in state.get("winner_ids", [])]
            sep = "، " if lang == "fa" else ", "
            win_mentions = sep.join(get_player_mention(state, uid) for uid in winners) or "-"
            payout = int(state.get("payout_per_winner", pot))
            if lang == "fa":
                text = (
                    f"🎲 <b>نتیجه دوئل تاس!</b>\n\n"
                    f"{chr(10).join(roll_lines)}\n\n"
                    f"🏆 برنده: {win_mentions}\n"
                    f"🪙 جایزه هر برنده: <b>{format_num(payout, lang)} سکه</b>"
                )
            else:
                text = (
                    f"🎲 <b>Dice Battle Results!</b>\n\n"
                    f"{chr(10).join(roll_lines)}\n\n"
                    f"🏆 Winner(s): {win_mentions}\n"
                    f"🪙 Payout: <b>{payout} coins</b>"
                )
            return text, rematch_keyboard(gid, lang)

        if lang == "fa":
            text = (
                f"🎲 <b>دوئل تاس امتیازی</b> (ورودی: {format_num(bet, lang)} سکه 🪙)\n"
                f"💰 مجموع جایزه تا الان: <b>{format_num(pot, lang)} سکه</b>\n\n"
                f"{chr(10).join(roll_lines)}\n\n"
                "👇 هر کسی می‌خواهد شانسش را امتحان کند دکمه پرتاب را بزند (بعد از حضور ۲ نفر، سازنده می‌تواند برنده را اعلام کند):"
            )
            kb = InlineKeyboardMarkup(
                [
                    [InlineKeyboardButton(f"🎲 پرتاب تاس ({format_num(bet, lang)} سکه)", callback_data=f"g:{gid}:roll")],
                    [
                        InlineKeyboardButton("🏆 اعلام برنده", callback_data=f"g:{gid}:finish"),
                        InlineKeyboardButton("❌ لغو و برگشت سکه", callback_data=f"g:{gid}:cancel"),
                    ],
                ]
            )
        else:
            text = (
                f"🎲 <b>Dice Battle</b> (Entry: {bet} coins 🪙)\n"
                f"💰 Current Pot: <b>{pot} coins</b>\n\n"
                f"{chr(10).join(roll_lines)}\n\n"
                "👇 Tap Roll to join with your entry coins! Creator can settle once 2+ players roll:"
            )
            kb = InlineKeyboardMarkup(
                [
                    [InlineKeyboardButton(f"🎲 Join & Roll ({bet} coins)", callback_data=f"g:{gid}:roll")],
                    [
                        InlineKeyboardButton("🏆 Settle Winner", callback_data=f"g:{gid}:finish"),
                        InlineKeyboardButton("❌ Cancel & Refund", callback_data=f"g:{gid}:cancel"),
                    ],
                ]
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
        if game_session.status != "active":
            return GameActionResult(edit_message=False)

        order: list[int] = state.get("player_order", [])
        if action == "roll":
            if user_id in order:
                return GameActionResult(
                    edit_message=False,
                    alert_text="تو در این دوئل قبلاً تاس انداخته‌ای!" if lang == "fa" else "You already rolled in this battle!",
                )
            if len(order) >= self.max_players:
                return GameActionResult(
                    edit_message=False,
                    alert_text="ظرفیت این دور تکمیل شده است!" if lang == "fa" else "Battle is full!",
                )

            bet = int(state["bet"])
            ok, balance = adjust_coins(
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
                        f"سکه کافی نداری! موجودی: {format_num(balance, lang)} سکه"
                        if lang == "fa"
                        else f"Not enough coins! Balance: {balance}"
                    ),
                    show_alert=True,
                )

            d1, d2 = random.randint(1, 6), random.randint(1, 6)
            add_player_to_state(state, user_id, display_name, username)
            state["rolls"][str(user_id)] = [d1, d2]
            state["pot"] = int(state["pot"]) + bet

            if len(state["player_order"]) >= self.max_players:
                self._settle(session, game_session, state, settings)
                return GameActionResult(alert_text=f"🎲 {d1}+{d2}={d1 + d2}")

            return GameActionResult(
                alert_text=(
                    f"🎲 تاس تو: {format_num(d1, lang)} + {format_num(d2, lang)} = {format_num(d1 + d2, lang)}"
                    if lang == "fa"
                    else f"🎲 Rolled {d1} + {d2} = {d1 + d2}"
                )
            )

        if action == "finish":
            if user_id != game_session.creator_id and not is_admin:
                return GameActionResult(
                    edit_message=False,
                    alert_text="فقط سازنده یا ادمین می‌تواند بازی را ببندد." if lang == "fa" else "Only creator or admin can settle.",
                )
            if len(order) < self.min_players:
                return GameActionResult(
                    edit_message=False,
                    alert_text="حداقل ۲ نفر باید تاس انداخته باشند!" if lang == "fa" else "Need at least 2 players to settle!",
                    show_alert=True,
                )
            self._settle(session, game_session, state, settings)
            return GameActionResult()

        return GameActionResult(edit_message=False)

    def on_cancel(
        self,
        session: Session,
        game_session: GameSession,
        state: dict[str, Any],
        settings: Settings,
    ) -> None:
        if state.get("refunded") or state.get("rewards_granted"):
            return
        state["refunded"] = True
        bet = int(state.get("bet", DEFAULT_DICE_BET))
        for uid in state.get("player_order", []):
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

    @staticmethod
    def _settle(
        session: Session,
        game_session: GameSession,
        state: dict[str, Any],
        settings: Settings,
    ) -> None:
        rolls: dict[str, list[int]] = state["rolls"]
        totals = {int(uid): sum(dice) for uid, dice in rolls.items()}
        top_score = max(totals.values())
        top_players = [uid for uid, tot in totals.items() if tot == top_score]
        # Doubles win tie-breakers against non-doubles on equal total
        double_top = [uid for uid in top_players if rolls[str(uid)][0] == rolls[str(uid)][1]]
        winners = double_top if double_top else top_players

        pot = int(state["pot"])
        share, remainder = divmod(pot, len(winners))
        coin_deltas: dict[int, int] = {}
        for idx, uid in enumerate(winners):
            coin_deltas[uid] = share + (remainder if idx == 0 else 0)
        for uid in totals:
            coin_deltas.setdefault(uid, 0)

        state["winner_ids"] = winners
        state["payout_per_winner"] = share
        game_session.status = "finished"
        award_game_winners(
            session,
            game_session,
            state,
            set(winners),
            settings,
            custom_coin_deltas=coin_deltas,
            xp_winner=35,
            xp_participant=10,
        )
