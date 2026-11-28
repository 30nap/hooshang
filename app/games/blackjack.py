"""Blackjack 21 (solo or multiplayer table vs Hooshang Dealer) using virtual coins."""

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

DEFAULT_BJ_BET = 25
MIN_BJ_BET = 10
MAX_BJ_BET = 500
_RANKS = ("A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K")
_SUITS = ("♠️", "♥️", "♦️", "♣️")


def _new_deck() -> list[str]:
    deck = [f"{r}{s}" for r in _RANKS for s in _SUITS]
    random.shuffle(deck)
    return deck


def hand_value(cards: list[str]) -> int:
    """Compute optimal Blackjack total treating Aces as 11 or 1."""
    total = 0
    aces = 0
    for card in cards:
        rank = card[:-2] if len(card) >= 3 and card[-2:] in _SUITS else card[:-1]
        if rank == "A":
            total += 11
            aces += 1
        elif rank in ("K", "Q", "J"):
            total += 10
        else:
            total += int(rank)
    while total > 21 and aces > 0:
        total -= 10
        aces -= 1
    return total


class BlackjackGame(BaseGame):
    """1-5 player Blackjack 21 table against Hooshang Dealer."""

    game_type = "bj"
    title_fa = "🃏 بلک‌جک ۲۱"
    title_en = "🃏 Blackjack 21"
    min_players = 1
    max_players = 5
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
        bet = DEFAULT_BJ_BET
        clean_arg = to_ascii_digits(args).strip()
        if clean_arg:
            if not clean_arg.isdigit():
                raise ValueError(
                    f"مبلغ شرط بلک‌جک باید عددی بین {format_num(MIN_BJ_BET, lang)} تا {format_num(MAX_BJ_BET, lang)} سکه باشد."
                    if lang == "fa"
                    else f"Blackjack bet must be between {MIN_BJ_BET} and {MAX_BJ_BET} coins."
                )
            bet = max(MIN_BJ_BET, min(int(clean_arg), MAX_BJ_BET))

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
                f"سکه کافی نداری! موجودی تو: {format_num(bal, lang)} سکه (ورودی: {format_num(bet, lang)})"
                if lang == "fa"
                else f"Not enough coins! Balance: {bal}, bet: {bet}."
            )

        state: dict[str, Any] = {
            "players": {},
            "player_order": [],
            "bet": bet,
            "stakes": {str(creator_id): bet},
            "deck": [],
            "hands": {},
            "dealer": [],
            "turn_index": 0,
            "outcomes": {},
            "payouts": {},
            "rematch_args": str(bet),
        }
        add_player_to_state(state, creator_id, creator_name, creator_username)
        expires = utcnow() + timedelta(seconds=settings.game_lobby_timeout_seconds)
        return "lobby", state, expires

    def _deal_round(self, session: Session, game_session: GameSession, state: dict[str, Any], settings: Settings) -> None:
        deck = _new_deck()
        hands: dict[str, list[str]] = {}
        order: list[int] = state["player_order"]
        for uid in order:
            hands[str(uid)] = [deck.pop(), deck.pop()]
        dealer = [deck.pop(), deck.pop()]
        state["deck"] = deck
        state["hands"] = hands
        state["dealer"] = dealer
        state["turn_index"] = 0
        game_session.status = "active"
        game_session.expires_at = utcnow() + timedelta(minutes=15)
        self._advance_past_blackjacks(session, game_session, state, settings)

    def _advance_past_blackjacks(
        self,
        session: Session,
        game_session: GameSession,
        state: dict[str, Any],
        settings: Settings,
    ) -> None:
        order: list[int] = state["player_order"]
        while state["turn_index"] < len(order):
            uid = order[state["turn_index"]]
            cards = state["hands"][str(uid)]
            if hand_value(cards) >= 21:
                state["turn_index"] += 1
            else:
                break
        if state["turn_index"] >= len(order):
            self._finish_table(session, game_session, state, settings)

    def _finish_table(
        self,
        session: Session,
        game_session: GameSession,
        state: dict[str, Any],
        settings: Settings,
    ) -> None:
        deck: list[str] = state["deck"]
        dealer: list[str] = state["dealer"]
        # Dealer draws to 17 if at least one player didn't bust
        any_standing = any(hand_value(state["hands"][str(uid)]) <= 21 for uid in state["player_order"])
        while any_standing and hand_value(dealer) < 17 and deck:
            dealer.append(deck.pop())

        d_val = hand_value(dealer)
        d_bj = len(dealer) == 2 and d_val == 21
        stakes: dict[str, int] = state.get("stakes", {})
        outcomes: dict[str, str] = {}
        payouts: dict[str, int] = {}
        winners: set[int] = set()
        deltas: dict[int, int] = {}

        for uid in state["player_order"]:
            cards = state["hands"][str(uid)]
            p_val = hand_value(cards)
            p_bj = len(cards) == 2 and p_val == 21
            stake = int(stakes.get(str(uid), state["bet"]))

            if p_val > 21:
                outcomes[str(uid)] = "bust"
                payout = 0
            elif p_bj and not d_bj:
                outcomes[str(uid)] = "blackjack"
                payout = int(stake * 2.5)
                winners.add(uid)
            elif d_bj and not p_bj:
                outcomes[str(uid)] = "lose"
                payout = 0
            elif d_val > 21 or p_val > d_val:
                outcomes[str(uid)] = "win"
                payout = stake * 2
                winners.add(uid)
            elif p_val == d_val:
                outcomes[str(uid)] = "push"
                payout = stake
            else:
                outcomes[str(uid)] = "lose"
                payout = 0

            payouts[str(uid)] = payout
            deltas[uid] = payout

        state["outcomes"] = outcomes
        state["payouts"] = payouts
        game_session.status = "finished"
        award_game_winners(
            session,
            game_session,
            state,
            winners,
            settings,
            custom_coin_deltas=deltas,
            xp_winner=35,
            xp_participant=15,
        )

    def render(
        self,
        game_session: GameSession,
        state: dict[str, Any],
        lang: str,
    ) -> tuple[str, InlineKeyboardMarkup | None]:
        gid = game_session.id
        bet = int(state.get("bet", DEFAULT_BJ_BET))
        order: list[int] = state.get("player_order", [])

        if game_session.status == "lobby":
            mentions = [f"• {get_player_mention(state, uid)}" for uid in order]
            if lang == "fa":
                text = (
                    f"🃏 <b>میز بلک‌جک ۲۱</b> (ورودی: {format_num(bet, lang)} سکه 🪙)\n\n"
                    f"👥 بازیکنان روی میز ({format_num(len(order), lang)}/{format_num(self.max_players, lang)}):\n"
                    f"{chr(10).join(mentions)}\n\n"
                    "📌 بقیه هم می‌توانند به میز بپیوندند یا همین الان تکی مقابل دیلر شروع کن!"
                )
                kb = InlineKeyboardMarkup(
                    [
                        [
                            InlineKeyboardButton(f"🪑 نشستن ({format_num(bet, lang)} سکه)", callback_data=f"g:{gid}:join"),
                            InlineKeyboardButton("🚀 پخش کارت‌ها", callback_data=f"g:{gid}:start"),
                        ],
                        [InlineKeyboardButton("❌ لغو و برگشت سکه", callback_data=f"g:{gid}:cancel")],
                    ]
                )
            else:
                text = (
                    f"🃏 <b>Blackjack 21 Table</b> (Bet: {bet} coins 🪙)\n\n"
                    f"👥 Seated Players ({len(order)}/{self.max_players}):\n"
                    f"{chr(10).join(mentions)}\n\n"
                    "📌 Friends can join the table, or start solo against Hooshang Dealer!"
                )
                kb = InlineKeyboardMarkup(
                    [
                        [
                            InlineKeyboardButton(f"🪑 Join Table ({bet} coins)", callback_data=f"g:{gid}:join"),
                            InlineKeyboardButton("🚀 Deal Cards", callback_data=f"g:{gid}:start"),
                        ],
                        [InlineKeyboardButton("❌ Cancel & Refund", callback_data=f"g:{gid}:cancel")],
                    ]
                )
            return text, kb

        dealer: list[str] = state.get("dealer", [])
        hide_dealer = game_session.status == "active"
        if hide_dealer and len(dealer) >= 2:
            dealer_cards = f"{dealer[0]}  🂠"
            dealer_score = "?"
        else:
            dealer_cards = "  ".join(dealer)
            dealer_score = format_num(hand_value(dealer), lang)

        player_lines: list[str] = []
        turn_idx = int(state.get("turn_index", 0))
        outcomes: dict[str, str] = state.get("outcomes", {})
        payouts: dict[str, int] = state.get("payouts", {})

        for idx, uid in enumerate(order):
            cards = state.get("hands", {}).get(str(uid), [])
            val = hand_value(cards)
            cards_str = "  ".join(cards)
            pointer = "▶️ " if (game_session.status == "active" and idx == turn_idx) else "• "
            tag = ""
            if game_session.status == "finished":
                res = outcomes.get(str(uid), "lose")
                pay = int(payouts.get(str(uid), 0))
                if lang == "fa":
                    res_map = {
                        "blackjack": f"🌟 بلک‌جک! (+{format_num(pay, lang)} 🪙)",
                        "win": f"🏆 برد (+{format_num(pay, lang)} 🪙)",
                        "push": f"🤝 مساوی (برگشت {format_num(pay, lang)} 🪙)",
                        "bust": "💥 سوخت (بیش از ۲۱)",
                        "lose": "❌ باخت",
                    }
                else:
                    res_map = {
                        "blackjack": f"🌟 Blackjack! (+{pay} 🪙)",
                        "win": f"🏆 Win (+{pay} 🪙)",
                        "push": f"🤝 Push ({pay} 🪙 back)",
                        "bust": "💥 Bust (>21)",
                        "lose": "❌ Lost",
                    }
                tag = f" — {res_map.get(res, '')}"
            player_lines.append(
                f"{pointer}{get_player_mention(state, uid)}: <code>{cards_str}</code> "
                f"(<b>{format_num(val, lang)}</b>){tag}"
            )

        if game_session.status == "finished":
            header = "🃏 <b>نتیجه میز بلک‌جک ۲۱</b>" if lang == "fa" else "🃏 <b>Blackjack 21 Results</b>"
            dealer_lbl = "🤖 دیلر (هوشنگ)" if lang == "fa" else "🤖 Dealer (Hooshang)"
            text = (
                f"{header}\n\n"
                f"{dealer_lbl}: <code>{dealer_cards}</code> (<b>{dealer_score}</b>)\n\n"
                f"{chr(10).join(player_lines)}"
            )
            return text, rematch_keyboard(gid, lang)

        cur_uid = order[turn_idx]
        if lang == "fa":
            text = (
                f"🃏 <b>بلک‌جک ۲۱</b>\n\n"
                f"🤖 دیلر: <code>{dealer_cards}</code> (<b>{dealer_score}</b>)\n\n"
                f"{chr(10).join(player_lines)}\n\n"
                f"🎯 نوبت: {get_player_mention(state, cur_uid)}"
            )
            kb = InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton("🃏 کارت (Hit)", callback_data=f"g:{gid}:hit"),
                        InlineKeyboardButton("✋ کافیه (Stand)", callback_data=f"g:{gid}:stand"),
                        InlineKeyboardButton("⚡ دوبل", callback_data=f"g:{gid}:double"),
                    ],
                    [InlineKeyboardButton("❌ لغو میز", callback_data=f"g:{gid}:cancel")],
                ]
            )
        else:
            text = (
                f"🃏 <b>Blackjack 21</b>\n\n"
                f"🤖 Dealer: <code>{dealer_cards}</code> (<b>{dealer_score}</b>)\n\n"
                f"{chr(10).join(player_lines)}\n\n"
                f"🎯 Turn: {get_player_mention(state, cur_uid)}"
            )
            kb = InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton("🃏 Hit", callback_data=f"g:{gid}:hit"),
                        InlineKeyboardButton("✋ Stand", callback_data=f"g:{gid}:stand"),
                        InlineKeyboardButton("⚡ Double", callback_data=f"g:{gid}:double"),
                    ],
                    [InlineKeyboardButton("❌ Cancel", callback_data=f"g:{gid}:cancel")],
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
        if game_session.status in ("finished", "cancelled"):
            return GameActionResult(edit_message=False)

        order: list[int] = state.get("player_order", [])
        bet = int(state.get("bet", DEFAULT_BJ_BET))

        if game_session.status == "lobby":
            if action == "join":
                if user_id in order:
                    return GameActionResult(
                        edit_message=False,
                        alert_text="تو همین الان روی میز هستی!" if lang == "fa" else "You are already seated!",
                    )
                if len(order) >= self.max_players:
                    return GameActionResult(
                        edit_message=False,
                        alert_text="ظرفیت میز پر است!" if lang == "fa" else "Table is full!",
                    )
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
                            f"سکه کافی نداری! موجودی: {format_num(bal, lang)}"
                            if lang == "fa"
                            else f"Not enough coins! Balance: {bal}"
                        ),
                        show_alert=True,
                    )
                add_player_to_state(state, user_id, display_name, username)
                state.setdefault("stakes", {})[str(user_id)] = bet
                return GameActionResult(alert_text="به میز اضافه شدی ✅" if lang == "fa" else "Joined table ✅")

            if action == "start":
                if user_id != game_session.creator_id and not is_admin:
                    return GameActionResult(
                        edit_message=False,
                        alert_text="فقط سازنده یا ادمین می‌تواند بازی را شروع کند." if lang == "fa" else "Only creator or admin can deal.",
                    )
                self._deal_round(session, game_session, state, settings)
                return GameActionResult(alert_text="کارت‌ها پخش شد! 🃏" if lang == "fa" else "Cards dealt! 🃏")

            return GameActionResult(edit_message=False)

        turn_idx = int(state.get("turn_index", 0))
        if turn_idx >= len(order) or user_id != order[turn_idx]:
            return GameActionResult(
                edit_message=False,
                alert_text="الان نوبت تو نیست!" if lang == "fa" else "Not your turn!",
            )

        cards: list[str] = state["hands"][str(user_id)]
        deck: list[str] = state["deck"]

        if action == "hit":
            if deck:
                cards.append(deck.pop())
            val = hand_value(cards)
            if val >= 21:
                state["turn_index"] += 1
                self._advance_past_blackjacks(session, game_session, state, settings)
                return GameActionResult(
                    alert_text=(
                        "💥 سوختی!" if val > 21 else "✨ ۲۱ شدی!"
                    ) if lang == "fa" else ("💥 Bust!" if val > 21 else "✨ 21!")
                )
            return GameActionResult(alert_text=f"جمع دست: {format_num(val, lang)}" if lang == "fa" else f"Total: {val}")

        if action == "stand":
            state["turn_index"] += 1
            self._advance_past_blackjacks(session, game_session, state, settings)
            return GameActionResult(alert_text="نوبت ایست ثبت شد ✋" if lang == "fa" else "Standing ✋")

        if action == "double":
            if len(cards) != 2:
                return GameActionResult(
                    edit_message=False,
                    alert_text="دوبل فقط روی دست ۲ کارتی مجاز است!" if lang == "fa" else "Double is only allowed on your first 2 cards!",
                )
            extra = int(state["stakes"].get(str(user_id), bet))
            ok, bal = adjust_coins(
                session,
                game_session.chat_id,
                user_id,
                -extra,
                display_name=display_name,
                username=username,
                starter_coins=settings.starter_coins,
            )
            if not ok:
                return GameActionResult(
                    edit_message=False,
                    alert_text=(
                        f"برای دوبل سکه کافی نداری! موجودی: {format_num(bal, lang)}"
                        if lang == "fa"
                        else f"Not enough coins to double! Balance: {bal}"
                    ),
                    show_alert=True,
                )
            state["stakes"][str(user_id)] = extra * 2
            if deck:
                cards.append(deck.pop())
            state["turn_index"] += 1
            self._advance_past_blackjacks(session, game_session, state, settings)
            return GameActionResult(alert_text="دوبل انجام شد ⚡" if lang == "fa" else "Doubled down ⚡")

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
        stakes: dict[str, int] = state.get("stakes", {})
        for uid_str, amt in stakes.items():
            uid = int(uid_str)
            info = state.get("players", {}).get(uid_str, {})
            adjust_coins(
                session,
                game_session.chat_id,
                uid,
                int(amt),
                display_name=str(info.get("name") or "Player"),
                username=info.get("username"),
                starter_coins=settings.starter_coins,
            )
