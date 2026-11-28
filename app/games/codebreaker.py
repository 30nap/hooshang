"""4-digit Codebreaker (Bulls & Cows / فکر بکر) deduction game via replies."""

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
from app.utils import esc, format_num, to_ascii_digits, utcnow

MAX_CODE_ATTEMPTS = 10


def evaluate_bulls_cows(secret: str, guess: str) -> tuple[int, int]:
    """Return (bulls, cows) for two 4-digit strings."""
    bulls = sum(1 for a, b in zip(secret, guess, strict=True) if a == b)
    cows = sum(1 for ch in guess if ch in secret) - bulls
    return bulls, cows


class CodebreakerGame(BaseGame):
    """4-digit unique-number Codebreaker played by replying to the bot message."""

    game_type = "code"
    title_fa = "🔢 رمزگشایی ۴ رقمی (فکر بکر)"
    title_en = "🔢 4-Digit Codebreaker"
    min_players = 1
    max_players = 20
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
        secret = "".join(random.sample("0123456789", k=4))
        state: dict[str, Any] = {
            "players": {},
            "player_order": [],
            "secret": secret,
            "attempts": [],
            "revealed_index": None,
            "solved_by": None,
            "reward_coins": 0,
        }
        add_player_to_state(state, creator_id, creator_name, creator_username)
        expires = utcnow() + timedelta(minutes=20)
        return "active", state, expires

    def render(
        self,
        game_session: GameSession,
        state: dict[str, Any],
        lang: str,
    ) -> tuple[str, InlineKeyboardMarkup | None]:
        gid = game_session.id
        attempts: list[dict[str, Any]] = state.get("attempts", [])
        secret = str(state["secret"])
        rev_idx = state.get("revealed_index")

        hist_lines: list[str] = []
        for idx, att in enumerate(attempts, start=1):
            code = att["code"]
            bulls = att["bulls"]
            cows = att["cows"]
            who = esc(att["by"])
            if lang == "fa":
                hist_lines.append(
                    f"{format_num(idx, lang)}. <code>{code}</code> → 🐂 {format_num(bulls, lang)}  🐄 {format_num(cows, lang)} ({who})"
                )
            else:
                hist_lines.append(
                    f"{idx}. <code>{code}</code> → 🐂 {bulls}  🐄 {cows} ({who})"
                )

        if game_session.status == "finished":
            solved_by = state.get("solved_by")
            reward = int(state.get("reward_coins", 0))
            if solved_by:
                win_mention = get_player_mention(state, int(solved_by))
                if lang == "fa":
                    text = (
                        f"🔢 <b>رمز شکسته شد! 🎉</b>\n\n"
                        f"🔐 کد مخفی: <code>{secret}</code>\n"
                        f"🏆 برنده: {win_mention} (+{format_num(reward, lang)} سکه 🪙 در {format_num(len(attempts), lang)} حرکت)\n\n"
                        f"{chr(10).join(hist_lines)}"
                    )
                else:
                    text = (
                        f"🔢 <b>Code Cracked! 🎉</b>\n\n"
                        f"🔐 Secret Code: <code>{secret}</code>\n"
                        f"🏆 Solved by: {win_mention} (+{reward} coins 🪙 in {len(attempts)} tries)\n\n"
                        f"{chr(10).join(hist_lines)}"
                    )
            else:
                if lang == "fa":
                    text = (
                        f"🔢 <b>فرصت‌ها تمام شد! 🔒</b>\n\n"
                        f"🔐 کد مخفی این بود: <code>{secret}</code>\n\n"
                        f"{chr(10).join(hist_lines)}"
                    )
                else:
                    text = (
                        f"🔢 <b>Out of Attempts! 🔒</b>\n\n"
                        f"🔐 The secret code was: <code>{secret}</code>\n\n"
                        f"{chr(10).join(hist_lines)}"
                    )
            return text, rematch_keyboard(gid, lang)

        hint_line = ""
        if rev_idx is not None:
            pos = int(rev_idx) + 1
            digit = secret[int(rev_idx)]
            hint_line = (
                f"\n💡 <b>راهنمایی:</b> رقم <b>{format_num(pos, lang)}</b> برابر است با <code>{digit}</code>"
                if lang == "fa"
                else f"\n💡 <b>Hint:</b> Digit #{pos} is <code>{digit}</code>"
            )

        hist_block = (
            "\n".join(hist_lines)
            if hist_lines
            else ("<i>هنوز حدسی زده نشده است.</i>" if lang == "fa" else "<i>No guesses yet.</i>")
        )
        left = max(0, MAX_CODE_ATTEMPTS - len(attempts))

        if lang == "fa":
            text = (
                f"🔢 <b>رمزگشایی ۴ رقمی (فکر بکر)</b>\n"
                f"🎯 یک کد ۴ رقمی با ارقام <b>متفاوت</b> (۰ تا ۹) پنهان شده است.\n"
                f"🐂 جای درست و رقم درست | 🐄 رقم درست ولی جای اشتباه\n"
                f"⏳ فرصت باقی‌مانده: <b>{format_num(left, lang)}</b> از {format_num(MAX_CODE_ATTEMPTS, lang)}\n\n"
                f"{hist_block}{hint_line}\n\n"
                "👇 یک عدد ۴ رقمی بدون رقم تکراری را روی همین پیام ریپلای کن (مثلاً <code>4821</code>)!"
            )
            kb = InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton("💡 راهنمایی ۱ رقم", callback_data=f"g:{gid}:hint"),
                        InlineKeyboardButton("❌ لغو", callback_data=f"g:{gid}:cancel"),
                    ]
                ]
            )
        else:
            text = (
                f"🔢 <b>4-Digit Codebreaker</b>\n"
                f"🎯 Guess the secret 4-digit code with <b>unique digits</b> (0–9).\n"
                f"🐂 Exact digit & spot | 🐄 Right digit, wrong spot\n"
                f"⏳ Attempts left: <b>{left}</b> / {MAX_CODE_ATTEMPTS}\n\n"
                f"{hist_block}{hint_line}\n\n"
                "👇 Reply to this message with 4 unique digits (e.g. <code>4821</code>)!"
            )
            kb = InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton("💡 Reveal 1 Digit", callback_data=f"g:{gid}:hint"),
                        InlineKeyboardButton("❌ Cancel", callback_data=f"g:{gid}:cancel"),
                    ]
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

        if action == "hint":
            if state.get("revealed_index") is not None:
                pos = int(state["revealed_index"]) + 1
                digit = str(state["secret"])[int(state["revealed_index"])]
                return GameActionResult(
                    edit_message=False,
                    alert_text=f"رقم {format_num(pos, lang)}: {digit}" if lang == "fa" else f"Digit #{pos}: {digit}",
                    show_alert=True,
                )
            if len(state.get("attempts", [])) < 2:
                return GameActionResult(
                    edit_message=False,
                    alert_text="اول حداقل ۲ بار حدس بزن تا راهنمایی باز شود!" if lang == "fa" else "Make at least 2 guesses before unlocking the hint!",
                    show_alert=True,
                )
            state["revealed_index"] = random.randint(0, 3)
            return GameActionResult(alert_text="یک رقم لو رفت! 💡" if lang == "fa" else "1 digit revealed! 💡")

        return GameActionResult(edit_message=False)

    def handle_reply(
        self,
        session: Session,
        game_session: GameSession,
        state: dict[str, Any],
        *,
        user_id: int,
        display_name: str,
        username: str | None,
        text: str,
        lang: str,
        settings: Settings,
    ) -> GameActionResult | None:
        if game_session.status != "active":
            return None
        clean = to_ascii_digits(text).strip().replace(" ", "")
        if not clean.isdigit():
            return None

        if len(clean) != 4 or len(set(clean)) != 4:
            return GameActionResult(
                edit_message=False,
                announce_text=(
                    "⚠️ لطفاً یک عدد <b>۴ رقمی با ارقام غیرتکراری</b> بفرست (مثلاً <code>4821</code>)."
                    if lang == "fa"
                    else "⚠️ Please enter <b>4 unique digits</b> (for example <code>4821</code>)."
                ),
            )

        add_player_to_state(state, user_id, display_name, username)
        secret = str(state["secret"])
        bulls, cows = evaluate_bulls_cows(secret, clean)
        attempts = state.setdefault("attempts", [])
        attempts.append(
            {
                "code": clean,
                "bulls": bulls,
                "cows": cows,
                "by": display_name[:20],
            }
        )

        if bulls == 4:
            reward = max(40, 100 - (len(attempts) - 1) * 6)
            state["solved_by"] = user_id
            state["reward_coins"] = reward
            game_session.status = "finished"
            award_game_winners(
                session,
                game_session,
                state,
                {user_id},
                settings,
                coins_winner=reward,
                xp_winner=45,
            )
            return GameActionResult(
                edit_message=True,
                announce_text=(
                    f"🎉 <b>{esc(display_name)}</b> رمز <code>{secret}</code> را در {format_num(len(attempts), lang)} حرکت پیدا کرد! (+{format_num(reward, lang)} سکه 🪙)"
                    if lang == "fa"
                    else f"🎉 <b>{esc(display_name)}</b> cracked code <code>{secret}</code> in {len(attempts)} tries! (+{reward} coins 🪙)"
                ),
            )

        if len(attempts) >= MAX_CODE_ATTEMPTS:
            game_session.status = "finished"
            award_game_winners(session, game_session, state, set(), settings, coins_participant=10)
            return GameActionResult(
                edit_message=True,
                announce_text=(
                    f"🔒 فرصت‌ها تمام شد! رمز مخفی <code>{secret}</code> بود."
                    if lang == "fa"
                    else f"🔒 Out of attempts! The secret code was <code>{secret}</code>."
                ),
            )

        return GameActionResult(edit_message=True)
