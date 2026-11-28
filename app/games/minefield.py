"""4x4 Minefield Treasure & Bomb risk-reward game engine (solo push-your-luck or multiplayer survival)."""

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
    remove_player_from_state,
)
from app.models import GameSession
from app.services.economy import adjust_coins
from app.utils import format_num, to_ascii_digits, utcnow

MIN_MINE_BET = 10
MAX_MINE_BET = 500
BOMB_COUNT = 3
GRID_SIZE = 16


class MinefieldGame(BaseGame):
    """4x4 inline Minefield: uncover gems & golden crown, dodge hidden bombs."""

    game_type = "mine"
    title_fa = "💣 میدان مین و گنج"
    title_en = "💣 Minefield Treasure"
    min_players = 1
    max_players = 6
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
        bet = 0
        clean_arg = to_ascii_digits(args).strip()
        if clean_arg:
            if not clean_arg.isdigit():
                raise ValueError(
                    f"مبلغ شرط میدان مین باید عددی بین {format_num(MIN_MINE_BET, lang)} تا {format_num(MAX_MINE_BET, lang)} باشد (یا بدون شرط بزن /mine)."
                    if lang == "fa"
                    else f"Bet must be between {MIN_MINE_BET} and {MAX_MINE_BET} coins (or omit for free play)."
                )
            bet = max(MIN_MINE_BET, min(int(clean_arg), MAX_MINE_BET))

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
                    f"سکه کافی نداری! موجودی: {format_num(bal, lang)} سکه"
                    if lang == "fa"
                    else f"Not enough coins! Balance: {bal}"
                )

        cells = ["bomb"] * BOMB_COUNT + ["crown"] + ["gem"] * (GRID_SIZE - BOMB_COUNT - 1)
        random.shuffle(cells)

        state: dict[str, Any] = {
            "players": {},
            "player_order": [],
            "bet": bet,
            "pot": bet,
            "cells": cells,
            "revealed": [False] * GRID_SIZE,
            "alive": [creator_id],
            "gems": {str(creator_id): 0},
            "turn_uid": creator_id,
            "solo_mode": False,
            "winner_ids": [],
            "cashed_out": False,
            "rematch_args": str(bet) if bet > 0 else "",
        }
        add_player_to_state(state, creator_id, creator_name, creator_username)
        expires = utcnow() + timedelta(seconds=settings.game_lobby_timeout_seconds)
        return "lobby", state, expires

    def _next_alive_turn(self, state: dict[str, Any], current_uid: int) -> int | None:
        alive: list[int] = state.get("alive", [])
        if not alive:
            return None
        order: list[int] = state.get("player_order", [])
        if current_uid not in order:
            return alive[0]
        start = order.index(current_uid)
        for step in range(1, len(order) + 1):
            candidate = order[(start + step) % len(order)]
            if candidate in alive:
                return candidate
        return alive[0]

    def _solo_payout(self, bet: int, gems: int) -> int:
        if bet > 0:
            return round(bet * (1.0 + gems * 0.25))
        return min(90, 20 + gems * 8)

    def render(
        self,
        game_session: GameSession,
        state: dict[str, Any],
        lang: str,
    ) -> tuple[str, InlineKeyboardMarkup | None]:
        gid = game_session.id
        order: list[int] = state.get("player_order", [])
        bet = int(state.get("bet", 0))
        pot = int(state.get("pot", 0))

        if game_session.status == "lobby":
            mentions = [f"• {get_player_mention(state, uid)}" for uid in order]
            bet_fa = f" (شرط: {format_num(bet, lang)} سکه 🪙)" if bet > 0 else " (رایگان)"
            bet_en = f" (Bet: {bet} coins 🪙)" if bet > 0 else " (Free Play)"
            if lang == "fa":
                text = (
                    f"💣 <b>لابی میدان مین ۴×۴</b>{bet_fa}\n"
                    f"💎 ۱۲ جواهر | 👑 ۱ تاج دوبل | 💣 {format_num(BOMB_COUNT, lang)} بمب پنهان\n\n"
                    f"👥 بازیکنان ({format_num(len(order), lang)}/{format_num(self.max_players, lang)}):\n"
                    f"{chr(10).join(mentions)}\n\n"
                    "📌 بقیه می‌توانند بپیوندند یا همین الان تکی وارد میدان شو!"
                )
                kb = InlineKeyboardMarkup(
                    [
                        [
                            InlineKeyboardButton("✅ عضویت / خروج", callback_data=f"g:{gid}:toggle"),
                            InlineKeyboardButton("🚀 شروع بازی", callback_data=f"g:{gid}:start"),
                        ],
                        [InlineKeyboardButton("❌ لغو", callback_data=f"g:{gid}:cancel")],
                    ]
                )
            else:
                text = (
                    f"💣 <b>4×4 Minefield Lobby</b>{bet_en}\n"
                    f"💎 12 Gems | 👑 1 Golden Crown | 💣 {BOMB_COUNT} Hidden Bombs\n\n"
                    f"👥 Players ({len(order)}/{self.max_players}):\n"
                    f"{chr(10).join(mentions)}\n\n"
                    "📌 Join the survival battle or start solo push-your-luck!"
                )
                kb = InlineKeyboardMarkup(
                    [
                        [
                            InlineKeyboardButton("✅ Join / Leave", callback_data=f"g:{gid}:toggle"),
                            InlineKeyboardButton("🚀 Start Game", callback_data=f"g:{gid}:start"),
                        ],
                        [InlineKeyboardButton("❌ Cancel", callback_data=f"g:{gid}:cancel")],
                    ]
                )
            return text, kb

        cells: list[str] = state["cells"]
        revealed: list[bool] = state["revealed"]
        is_finished = game_session.status == "finished"

        rows: list[list[InlineKeyboardButton]] = []
        for r in range(4):
            row: list[InlineKeyboardButton] = []
            for c in range(4):
                idx = r * 4 + c
                if revealed[idx] or is_finished:
                    kind = cells[idx]
                    icon = "💣" if kind == "bomb" else ("👑" if kind == "crown" else "💎")
                else:
                    icon = "🟦"
                cb = f"g:{gid}:open:{idx}" if not is_finished else f"g:{gid}:noop"
                row.append(InlineKeyboardButton(icon, callback_data=cb))
            rows.append(row)

        gems_map: dict[str, int] = state.get("gems", {})
        alive_set = set(state.get("alive", []))
        status_lines = []
        for uid in order:
            g_cnt = int(gems_map.get(str(uid), 0))
            mark = "🟢" if uid in alive_set else "💥"
            status_lines.append(f"{mark} {get_player_mention(state, uid)}: 💎 {format_num(g_cnt, lang)}")

        if is_finished:
            winners = [int(u) for u in state.get("winner_ids", [])]
            sep = "، " if lang == "fa" else ", "
            win_str = sep.join(get_player_mention(state, u) for u in winners)
            if state.get("solo_mode"):
                uid = order[0]
                g_cnt = int(gems_map.get(str(uid), 0))
                if state.get("cashed_out"):
                    payout = self._solo_payout(bet, g_cnt)
                    res_line = (
                        f"💰 <b>برداشت موفق!</b> +{format_num(payout, lang)} سکه 🪙"
                        if lang == "fa"
                        else f"💰 <b>Cashed Out!</b> +{payout} coins 🪙"
                    )
                else:
                    res_line = (
                        "💥 <b>روی بمب رفتی و منفجر شد!</b>"
                        if lang == "fa"
                        else "💥 <b>Boom! You hit a hidden bomb!</b>"
                    )
            else:
                if winners:
                    res_line = (
                        f"🏆 <b>برنده نهایی: {win_str}</b>"
                        if lang == "fa"
                        else f"🏆 <b>Winner: {win_str}</b>"
                    )
                else:
                    res_line = "💥 همه حذف شدند!" if lang == "fa" else "💥 Everyone hit a bomb!"

            rows.append(
                [
                    InlineKeyboardButton(
                        "🔄 بازی مجدد" if lang == "fa" else "🔄 Play Again",
                        callback_data=f"g:{gid}:rematch",
                    )
                ]
            )
            title = self.title(lang)
            text = f"<b>{title}</b>\n\n{chr(10).join(status_lines)}\n\n{res_line}"
            return text, InlineKeyboardMarkup(rows)

        turn_uid = int(state["turn_uid"])
        if state.get("solo_mode"):
            g_cnt = int(gems_map.get(str(turn_uid), 0))
            cur_pay = self._solo_payout(bet, g_cnt)
            ctrl: list[InlineKeyboardButton] = []
            if g_cnt >= 2:
                cash_lbl = (
                    f"💰 برداشت ({format_num(cur_pay, lang)} 🪙)"
                    if lang == "fa"
                    else f"💰 Cash Out ({cur_pay} 🪙)"
                )
                ctrl.append(InlineKeyboardButton(cash_lbl, callback_data=f"g:{gid}:cashout"))
            ctrl.append(InlineKeyboardButton("❌ لغو" if lang == "fa" else "❌ Cancel", callback_data=f"g:{gid}:cancel"))
            rows.append(ctrl)
            text = (
                f"💣 <b>میدان مین (تک‌نفره)</b>\n"
                f"💎 امتیاز فعلی: <b>{format_num(g_cnt, lang)}</b> | 💰 پاداش فعلی: <b>{format_num(cur_pay, lang)} سکه</b>\n\n"
                "👇 یک خانه را باز کن یا بعد از ۲ امتیاز پاداشت را برداشت کن!"
                if lang == "fa"
                else f"💣 <b>Minefield (Solo)</b>\n"
                f"💎 Score: <b>{g_cnt}</b> | 💰 Current Payout: <b>{cur_pay} coins</b>\n\n"
                "👇 Open a safe tile or Cash Out after 2+ gems!"
            )
            return text, InlineKeyboardMarkup(rows)

        rows.append([InlineKeyboardButton("❌ لغو" if lang == "fa" else "❌ Cancel", callback_data=f"g:{gid}:cancel")])
        pot_tag = f" | 💰 جایزه: {format_num(pot, lang)} 🪙" if bet > 0 else ""
        pot_tag_en = f" | 💰 Pot: {pot} 🪙" if bet > 0 else ""
        if lang == "fa":
            text = (
                f"💣 <b>میدان مین گروهی</b>{pot_tag}\n\n"
                f"{chr(10).join(status_lines)}\n\n"
                f"🎯 نوبت: {get_player_mention(state, turn_uid)}"
            )
        else:
            text = (
                f"💣 <b>Multiplayer Minefield</b>{pot_tag_en}\n\n"
                f"{chr(10).join(status_lines)}\n\n"
                f"🎯 Turn: {get_player_mention(state, turn_uid)}"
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
        bet = int(state.get("bet", 0))

        if game_session.status == "lobby":
            if action == "toggle":
                if user_id in order:
                    if len(order) == 1 and user_id == game_session.creator_id:
                        return GameActionResult(
                            edit_message=False,
                            alert_text="برای خروج از لابی خالی از لغو استفاده کن." if lang == "fa" else "Cancel the lobby instead.",
                        )
                    remove_player_from_state(state, user_id)
                    if user_id in state["alive"]:
                        state["alive"].remove(user_id)
                    state["gems"].pop(str(user_id), None)
                    if bet > 0:
                        adjust_coins(session, game_session.chat_id, user_id, bet, display_name=display_name, username=username, starter_coins=settings.starter_coins)
                        state["pot"] = max(0, int(state.get("pot", 0)) - bet)
                    if user_id == game_session.creator_id and state["player_order"]:
                        game_session.creator_id = state["player_order"][0]
                    return GameActionResult(alert_text="خارج شدی" if lang == "fa" else "Left lobby")

                if len(order) >= self.max_players:
                    return GameActionResult(edit_message=False, alert_text="ظرفیت پر است!" if lang == "fa" else "Lobby full!")
                if bet > 0:
                    ok, bal = adjust_coins(session, game_session.chat_id, user_id, -bet, display_name=display_name, username=username, starter_coins=settings.starter_coins)
                    if not ok:
                        return GameActionResult(
                            edit_message=False,
                            alert_text=f"سکه کافی نداری! موجودی: {format_num(bal, lang)}" if lang == "fa" else f"Not enough coins! Balance: {bal}",
                            show_alert=True,
                        )
                    state["pot"] = int(state.get("pot", 0)) + bet
                add_player_to_state(state, user_id, display_name, username)
                state["alive"].append(user_id)
                state["gems"][str(user_id)] = 0
                return GameActionResult(alert_text="به بازی پیوستی ✅" if lang == "fa" else "Joined ✅")

            if action == "start":
                if user_id != game_session.creator_id and not is_admin:
                    return GameActionResult(
                        edit_message=False,
                        alert_text="فقط سازنده یا ادمین می‌تواند بازی را شروع کند." if lang == "fa" else "Only creator or admin can start.",
                    )
                state["solo_mode"] = len(order) == 1
                state["turn_uid"] = order[0]
                game_session.status = "active"
                game_session.expires_at = utcnow() + timedelta(minutes=15)
                return GameActionResult(alert_text="میدان مین شروع شد! 💣" if lang == "fa" else "Minefield started! 💣")

            return GameActionResult(edit_message=False)

        if user_id != int(state["turn_uid"]):
            return GameActionResult(
                edit_message=False,
                alert_text="الان نوبت تو نیست!" if lang == "fa" else "Not your turn!",
            )

        if action == "cashout" and state.get("solo_mode"):
            gems = int(state["gems"].get(str(user_id), 0))
            if gems < 2:
                return GameActionResult(
                    edit_message=False,
                    alert_text="حداقل ۲ خانه امن باز کن!" if lang == "fa" else "Open at least 2 safe tiles first!",
                )
            payout = self._solo_payout(bet, gems)
            state["cashed_out"] = True
            state["winner_ids"] = [user_id]
            game_session.status = "finished"
            award_game_winners(
                session,
                game_session,
                state,
                {user_id},
                settings,
                custom_coin_deltas={user_id: payout},
                xp_winner=35,
            )
            return GameActionResult(alert_text=f"💰 +{format_num(payout, lang)} سکه!" if lang == "fa" else f"💰 +{payout} coins!")

        if action == "open" and param is not None:
            try:
                idx = int(param)
            except ValueError:
                return GameActionResult(edit_message=False)
            revealed: list[bool] = state["revealed"]
            if not (0 <= idx < GRID_SIZE) or revealed[idx]:
                return GameActionResult(
                    edit_message=False,
                    alert_text="این خانه قبلاً باز شده است!" if lang == "fa" else "Tile already opened!",
                )

            revealed[idx] = True
            kind = state["cells"][idx]
            if kind == "bomb":
                if user_id in state["alive"]:
                    state["alive"].remove(user_id)
                if state.get("solo_mode"):
                    state["winner_ids"] = []
                    game_session.status = "finished"
                    award_game_winners(
                        session,
                        game_session,
                        state,
                        set(),
                        settings,
                        custom_coin_deltas={user_id: 0} if bet > 0 else None,
                        coins_participant=5,
                        xp_participant=10,
                    )
                    return GameActionResult(alert_text="💥 بوم! به بمب خوردی!" if lang == "fa" else "💥 Boom! You hit a bomb!")

                if len(state["alive"]) <= 1:
                    survivors = list(state["alive"])
                    state["winner_ids"] = survivors
                    game_session.status = "finished"
                    pot = int(state.get("pot", 0))
                    if bet > 0 and survivors:
                        deltas = {u: (pot if u in survivors else 0) for u in order}
                        award_game_winners(session, game_session, state, set(survivors), settings, custom_coin_deltas=deltas, xp_winner=45)
                    else:
                        award_game_winners(session, game_session, state, set(survivors), settings, coins_winner=75)
                    return GameActionResult(alert_text="💥 بوم! بازی تمام شد!" if lang == "fa" else "💥 Boom! Game over!")

                state["turn_uid"] = self._next_alive_turn(state, user_id)
                return GameActionResult(alert_text="💥 به بمب خوردی و حذف شدی!" if lang == "fa" else "💥 Hit a bomb! Eliminated!")

            gain = 2 if kind == "crown" else 1
            state["gems"][str(user_id)] = int(state["gems"].get(str(user_id), 0)) + gain

            # Check if all safe tiles are uncovered
            safe_remaining = any(
                not revealed[i] and state["cells"][i] != "bomb"
                for i in range(GRID_SIZE)
            )
            if not safe_remaining:
                if state.get("solo_mode"):
                    payout = self._solo_payout(bet, int(state["gems"][str(user_id)]))
                    state["cashed_out"] = True
                    state["winner_ids"] = [user_id]
                    game_session.status = "finished"
                    award_game_winners(session, game_session, state, {user_id}, settings, custom_coin_deltas={user_id: payout}, xp_winner=50)
                else:
                    alive = list(state["alive"])
                    top_gems = max(int(state["gems"].get(str(u), 0)) for u in alive)
                    winners = [u for u in alive if int(state["gems"].get(str(u), 0)) == top_gems]
                    state["winner_ids"] = winners
                    game_session.status = "finished"
                    pot = int(state.get("pot", 0))
                    if bet > 0:
                        share = pot // len(winners)
                        deltas = {u: (share if u in winners else 0) for u in order}
                        award_game_winners(session, game_session, state, set(winners), settings, custom_coin_deltas=deltas, xp_winner=50)
                    else:
                        award_game_winners(session, game_session, state, set(winners), settings, coins_winner=80)
                return GameActionResult(alert_text="🎉 همه گنج‌ها پیدا شد!" if lang == "fa" else "🎉 All safe tiles cleared!")

            if not state.get("solo_mode"):
                state["turn_uid"] = self._next_alive_turn(state, user_id)

            msg = (
                "👑 تاج طلایی! (+۲ امتیاز)" if kind == "crown" else "💎 جواهر! (+۱ امتیاز)"
            ) if lang == "fa" else ("👑 Golden Crown! (+2)" if kind == "crown" else "💎 Gem! (+1)")
            return GameActionResult(alert_text=msg)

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
