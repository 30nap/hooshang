"""Two-player Best-of-3/5 Rock-Paper-Scissors hidden-pick duel engine with optional wager & AI."""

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
    get_player_mention,
    get_player_name,
)
from app.models import GameSession
from app.services.economy import adjust_coins
from app.utils import esc, format_num, to_ascii_digits, utcnow

_CHOICES = ("rock", "paper", "scissors")
_BEATS = {"rock": "scissors", "scissors": "paper", "paper": "rock"}
_EMOJI = {"rock": "🪨", "paper": "📄", "scissors": "✂️"}
_LABEL_FA = {"rock": "🪨 سنگ", "paper": "📄 کاغذ", "scissors": "✂️ قیچی"}
_LABEL_EN = {"rock": "🪨 Rock", "paper": "📄 Paper", "scissors": "✂️ Scissors"}
MIN_RPS_BET = 10
MAX_RPS_BET = 500


class RpsGame(BaseGame):
    """Best-of-3 or Best-of-5 hidden-selection Rock-Paper-Scissors duel."""

    game_type = "rps"
    title_fa = "🪨📄✂️ سنگ-کاغذ-قیچی"
    title_en = "🪨📄✂️ Rock-Paper-Scissors"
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
        best_of = 3
        bet = 0
        rematch_args = args.strip()

        for token in to_ascii_digits(args).strip().split():
            low = token.lower()
            if low in ("bot", "ai", "ربات", "هوشنگ"):
                vs_bot = True
            elif low in ("bo5", "5"):
                best_of = 5
            elif low in ("bo3", "3"):
                best_of = 3
            elif low.isdigit():
                val = int(low)
                if val > 10000 and val != creator_id:
                    invited_id = val
                elif val >= MIN_RPS_BET:
                    bet = max(MIN_RPS_BET, min(val, MAX_RPS_BET))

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
                    f"سکه کافی نداری! موجودی تو: {format_num(bal, lang)} سکه (شرط: {format_num(bet, lang)})"
                    if lang == "fa"
                    else f"Not enough coins! Balance: {bal}, bet: {bet}."
                )

        state: dict[str, Any] = {
            "players": {},
            "player_order": [],
            "invited_id": invited_id,
            "vs_bot": vs_bot,
            "best_of": best_of,
            "target_wins": (best_of // 2) + 1,
            "bet": bet,
            "pot": bet,
            "scores": {str(creator_id): 0},
            "picks": {},
            "round": 1,
            "history": [],
            "last_summary": None,
            "winner_uid": None,
            "rematch_args": "bot" if vs_bot else rematch_args,
        }
        add_player_to_state(state, creator_id, creator_name, creator_username)
        if vs_bot:
            self._start_vs_bot(state, lang)
            return "active", state, utcnow() + timedelta(minutes=10)

        expires = utcnow() + timedelta(seconds=settings.game_lobby_timeout_seconds)
        return "lobby", state, expires

    @staticmethod
    def _start_vs_bot(state: dict[str, Any], lang: str) -> None:
        bot_name = "هوشنگ" if lang == "fa" else "Hooshang"
        add_player_to_state(state, BOT_PLAYER_ID, bot_name, None)
        state["scores"][str(BOT_PLAYER_ID)] = 0
        state["vs_bot"] = True

    def render(
        self,
        game_session: GameSession,
        state: dict[str, Any],
        lang: str,
    ) -> tuple[str, InlineKeyboardMarkup | None]:
        gid = game_session.id
        order: list[int] = state.get("player_order", [])
        creator_mention = get_player_mention(state, order[0]) if order else "-"
        best_of = int(state.get("best_of", 3))
        bet = int(state.get("bet", 0))

        if game_session.status == "lobby":
            bet_fa = f"\n🪙 شرط ورودی: <b>{format_num(bet, lang)} سکه</b>" if bet else ""
            bet_en = f"\n🪙 Entry Wager: <b>{bet} coins</b>" if bet else ""
            if lang == "fa":
                text = (
                    f"🪨📄✂️ <b>دوئل سنگ-کاغذ-قیچی ({format_num(best_of, lang)} دستی)</b>\n\n"
                    f"👤 چالش‌گر: {creator_mention}{bet_fa}\n"
                    "⏳ منتظر حریف برای قبول دوئل..."
                )
                rows = [
                    [
                        InlineKeyboardButton("⚔️ قبول دوئل", callback_data=f"g:{gid}:join"),
                        InlineKeyboardButton(
                            f"🎯 حالت: {format_num(best_of, lang)} دستی",
                            callback_data=f"g:{gid}:mode",
                        ),
                    ],
                ]
                ctrl = []
                if bet == 0 and not state.get("invited_id"):
                    ctrl.append(InlineKeyboardButton("🤖 بازی با هوشنگ", callback_data=f"g:{gid}:vs_bot"))
                ctrl.append(InlineKeyboardButton("❌ لغو", callback_data=f"g:{gid}:cancel"))
                rows.append(ctrl)
            else:
                text = (
                    f"🪨📄✂️ <b>Rock-Paper-Scissors Duel (Best of {best_of})</b>\n\n"
                    f"👤 Challenger: {creator_mention}{bet_en}\n"
                    "⏳ Waiting for an opponent..."
                )
                rows = [
                    [
                        InlineKeyboardButton("⚔️ Accept Duel", callback_data=f"g:{gid}:join"),
                        InlineKeyboardButton(
                            f"🎯 Mode: Best of {best_of}",
                            callback_data=f"g:{gid}:mode",
                        ),
                    ],
                ]
                ctrl = []
                if bet == 0 and not state.get("invited_id"):
                    ctrl.append(InlineKeyboardButton("🤖 Play vs Hooshang", callback_data=f"g:{gid}:vs_bot"))
                ctrl.append(InlineKeyboardButton("❌ Cancel", callback_data=f"g:{gid}:cancel"))
                rows.append(ctrl)
            return text, InlineKeyboardMarkup(rows)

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
        pot = int(state.get("pot", 0))

        if game_session.status == "finished":
            winner_uid = int(state["winner_uid"])
            w_mention = get_player_mention(state, winner_uid)
            rematch_kb = InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton(
                            "🔄 بازی مجدد" if lang == "fa" else "🔄 Rematch",
                            callback_data=f"g:{gid}:rematch",
                        )
                    ]
                ]
            )
            if winner_uid == BOT_PLAYER_ID:
                msg = (
                    f"🪨📄✂️ <b>پایان دوئل!</b>\n{score_line}{last_block}\n\n"
                    "🤖 <b>هوشنگ این دوئل را برد!</b> دوباره امتحان کن 😉"
                    if lang == "fa"
                    else f"🪨📄✂️ <b>Duel Finished!</b>\n{score_line}{last_block}\n\n"
                    "🤖 <b>Hooshang wins this duel!</b> Try a rematch 😉"
                )
                return msg, rematch_kb

            reward = pot if bet > 0 else (40 if state.get("vs_bot") else 70)
            if lang == "fa":
                text = (
                    f"🪨📄✂️ <b>پایان دوئل!</b>\n{score_line}{last_block}\n\n"
                    f"🏆 <b>برنده نهایی: {w_mention}</b> (+{format_num(reward, lang)} سکه 🪙)"
                )
            else:
                text = (
                    f"🪨📄✂️ <b>Duel Finished!</b>\n{score_line}{last_block}\n\n"
                    f"🏆 <b>Match Winner: {w_mention}</b> (+{reward} coins 🪙)"
                )
            return text, rematch_kb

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
            bet_hdr = f" | 💰 جایزه: {format_num(pot, lang)} سکه" if bet > 0 else ""
            text = (
                f"🪨📄✂️ <b>دوئل سنگ-کاغذ-قیچی — دست {format_num(state.get('round', 1), lang)}</b>{bet_hdr}\n"
                f"{score_line}{last_block}\n\n"
                f"وضعیت انتخاب مخفی: {esc(get_player_name(state, p1))} {p1_status} | {esc(get_player_name(state, p2))} {p2_status}\n"
                "👇 انتخابت را بزن (تا زمانی که هر دو انتخاب نکنید، دست رو نمی‌شود!):"
            )
        else:
            bet_hdr = f" | 💰 Pot: {pot} coins" if bet > 0 else ""
            text = (
                f"🪨📄✂️ <b>RPS Duel — Round {state.get('round', 1)}</b>{bet_hdr}\n"
                f"{score_line}{last_block}\n\n"
                f"Hidden picks: {esc(get_player_name(state, p1))} {p1_status} | {esc(get_player_name(state, p2))} {p2_status}\n"
                "👇 Pick below (stays hidden until both players lock in!):"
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
        if action == "mode" and game_session.status == "lobby":
            if user_id != game_session.creator_id and not is_admin:
                return GameActionResult(
                    edit_message=False,
                    alert_text="فقط سازنده می‌تواند تعداد دست‌ها را تغییر دهد." if lang == "fa" else "Only the creator can change match mode.",
                )
            new_bo = 5 if int(state.get("best_of", 3)) == 3 else 3
            state["best_of"] = new_bo
            state["target_wins"] = (new_bo // 2) + 1
            return GameActionResult(
                alert_text=f"حالت روی {format_num(new_bo, lang)} دستی تنظیم شد" if lang == "fa" else f"Switched to Best of {new_bo}"
            )

        if action == "vs_bot" and game_session.status == "lobby":
            if user_id != game_session.creator_id and not is_admin:
                return GameActionResult(
                    edit_message=False,
                    alert_text="فقط سازنده می‌تواند بازی مقابل هوشنگ را شروع کند." if lang == "fa" else "Only creator can switch to vs AI.",
                )
            if int(state.get("bet", 0)) > 0:
                return GameActionResult(
                    edit_message=False,
                    alert_text="بازی با هوشنگ بدون شرط سکه است!" if lang == "fa" else "AI matches cannot use coin bets!",
                )
            self._start_vs_bot(state, lang)
            state["rematch_args"] = "bot"
            game_session.status = "active"
            game_session.expires_at = utcnow() + timedelta(minutes=10)
            return GameActionResult(alert_text="دوئل با هوشنگ شروع شد! 🤖" if lang == "fa" else "Duel vs Hooshang started! 🤖")

        if action == "join" and game_session.status == "lobby":
            if user_id in order:
                return GameActionResult(
                    edit_message=False,
                    alert_text="خودت منتظر حریف هستی!" if lang == "fa" else "You're waiting for an opponent!",
                )
            invited_id = state.get("invited_id")
            if invited_id and user_id != int(invited_id):
                return GameActionResult(
                    edit_message=False,
                    alert_text="این دوئل اختصاصی برای فرد دیگری فرستاده شده است!" if lang == "fa" else "This duel was sent to someone else!",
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
                            f"سکه کافی نداری! موجودی: {format_num(bal, lang)}"
                            if lang == "fa"
                            else f"Not enough coins! Balance: {bal}"
                        ),
                        show_alert=True,
                    )
                state["pot"] = int(state.get("pot", 0)) + bet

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
                    alert_text="قبلاً در این دست انتخابت را ثبت کرده‌ای!" if lang == "fa" else "Already locked in for this round!",
                )
            picks[str(user_id)] = param
            p1, p2 = order[0], order[1]

            if state.get("vs_bot") and str(BOT_PLAYER_ID) not in picks:
                picks[str(BOT_PLAYER_ID)] = random.choice(_CHOICES)

            if str(p1) not in picks or str(p2) not in picks:
                return GameActionResult(
                    alert_text=f"انتخابت ({_EMOJI[param]}) ثبت شد! منتظر حریف..." if lang == "fa" else f"Locked {_EMOJI[param]}! Waiting for opponent..."
                )

            c1, c2 = picks[str(p1)], picks[str(p2)]
            n1, n2 = esc(get_player_name(state, p1)), esc(get_player_name(state, p2))
            reveal = f"{n1} {_EMOJI[c1]}  ⚔️  {_EMOJI[c2]} {n2}"
            if c1 == c2:
                state["last_summary"] = (
                    f"🤝 مساوی! ({reveal})" if lang == "fa" else f"🤝 Tie round! ({reveal})"
                )
            elif _BEATS[c1] == c2:
                state["scores"][str(p1)] += 1
                state["last_summary"] = (
                    f"⚡ {n1} این دست را برد! ({reveal})"
                    if lang == "fa"
                    else f"⚡ {n1} wins the round! ({reveal})"
                )
            else:
                state["scores"][str(p2)] += 1
                state["last_summary"] = (
                    f"⚡ {n2} این دست را برد! ({reveal})"
                    if lang == "fa"
                    else f"⚡ {n2} wins the round! ({reveal})"
                )

            state["picks"] = {}
            target_wins = int(state.get("target_wins", 2))
            s1, s2 = state["scores"][str(p1)], state["scores"][str(p2)]
            if s1 >= target_wins or s2 >= target_wins:
                winner_uid = p1 if s1 >= target_wins else p2
                state["winner_uid"] = winner_uid
                game_session.status = "finished"
                bet = int(state.get("bet", 0))
                pot = int(state.get("pot", 0))
                if bet > 0:
                    deltas = {uid: (pot if uid == winner_uid else 0) for uid in order if uid > 0}
                    award_game_winners(
                        session,
                        game_session,
                        state,
                        {winner_uid},
                        settings,
                        custom_coin_deltas=deltas,
                    )
                else:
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
                return GameActionResult()

            state["round"] += 1
            return GameActionResult()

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
