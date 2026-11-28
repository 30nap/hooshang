"""Cooperative / competitive group Word Guess (Hangman-style) game engine."""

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
    get_player_name,
)
from app.models import GameSession
from app.services.data_loader import load_words
from app.utils import esc, format_num, utcnow

_FA_ALPHA = list("ابپتثجچحخدذرزژسشصضطظعغفقکگلمنوهیآ")
_EN_ALPHA = list("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
_IGNORED_CHARS = frozenset({" ", "‌", "-"})
MAX_WRONG_ATTEMPTS = 6


def _norm_char(ch: str) -> str:
    return ch.strip().upper().replace("ي", "ی").replace("ك", "ک")


def _norm_word(word: str) -> str:
    return "".join(_norm_char(c) for c in word if c not in _IGNORED_CHARS)


class WordGuessGame(BaseGame):
    """Group word puzzle supporting both inline letter bank and direct reply guesses."""

    game_type = "word"
    title_fa = "🔤 حدس کلمه گروهی"
    title_en = "🔤 Group Word Guess"
    min_players = 1
    max_players = 30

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
        pack = load_words().get(lang) or load_words()["fa"]
        entry = random.choice(pack)
        secret = str(entry["word"]).strip()
        unique_letters = list(dict.fromkeys(_norm_char(c) for c in secret if c not in _IGNORED_CHARS))
        alpha = _FA_ALPHA if lang == "fa" else _EN_ALPHA
        decoys = [c for c in alpha if c not in unique_letters]
        bank_size = max(20, len(unique_letters))
        needed_decoys = max(0, bank_size - len(unique_letters))
        bank = unique_letters + random.sample(decoys, k=min(needed_decoys, len(decoys)))
        random.shuffle(bank)

        state: dict[str, Any] = {
            "players": {},
            "player_order": [],
            "scores": {},
            "word": secret,
            "category": str(entry.get("category") or ""),
            "hint": str(entry.get("hint") or ""),
            "hint_shown": False,
            "letter_bank": bank,
            "guessed_letters": [],
            "wrong_letters": [],
            "solved_by": None,
        }
        add_player_to_state(state, creator_id, creator_name, creator_username)
        expires = utcnow() + timedelta(minutes=20)
        return "active", state, expires

    @staticmethod
    def _masked_word(word: str, guessed: set[str]) -> str:
        tokens: list[str] = []
        for ch in word:
            if ch in _IGNORED_CHARS:
                tokens.append(" / " if ch == " " else "‌")
            elif _norm_char(ch) in guessed:
                tokens.append(ch)
            else:
                tokens.append("＿")
        return " ".join(tokens) if all(len(t) == 1 for t in tokens) else "".join(
            f"{t} " if t not in (" / ", "‌") else t for t in tokens
        ).strip()

    def render(
        self,
        game_session: GameSession,
        state: dict[str, Any],
        lang: str,
    ) -> tuple[str, InlineKeyboardMarkup | None]:
        gid = game_session.id
        secret = str(state["word"])
        guessed = set(state.get("guessed_letters", []))
        wrong = list(state.get("wrong_letters", []))
        lives_left = max(0, MAX_WRONG_ATTEMPTS - len(wrong))
        hearts = "❤️" * lives_left + "🖤" * (MAX_WRONG_ATTEMPTS - lives_left)
        cat = esc(state.get("category", ""))

        if game_session.status == "finished":
            solved_by = state.get("solved_by")
            if solved_by:
                winner_mention = get_player_mention(state, int(solved_by))
                if lang == "fa":
                    text = (
                        f"🔤 <b>کلمه حدس زده شد! 🎉</b>\n\n"
                        f"✨ کلمه مخفی: <b>{esc(secret)}</b>\n"
                        f"🏆 برنده نهایی: {winner_mention} (+۷۰ سکه 🪙)"
                    )
                else:
                    text = (
                        f"🔤 <b>Word Solved! 🎉</b>\n\n"
                        f"✨ Secret Word: <b>{esc(secret)}</b>\n"
                        f"🏆 Solved by: {winner_mention} (+70 coins 🪙)"
                    )
            else:
                if lang == "fa":
                    text = (
                        f"🔤 <b>جان‌ها تموم شد! 💀</b>\n\n"
                        f"✨ کلمه مخفی این بود: <b>{esc(secret)}</b>\n"
                        "دفعه بعدی حواستون بیشتر باشه 😄"
                    )
                else:
                    text = (
                        f"🔤 <b>Out of Lives! 💀</b>\n\n"
                        f"✨ The secret word was: <b>{esc(secret)}</b>\n"
                        "Better luck next round 😄"
                    )
            return text, None

        masked = self._masked_word(secret, guessed)
        remaining = [ch for ch in state.get("letter_bank", []) if ch not in guessed]
        rows: list[list[InlineKeyboardButton]] = []
        for idx in range(0, len(remaining), 5):
            rows.append(
                [
                    InlineKeyboardButton(ch, callback_data=f"g:{gid}:letter:{ch}")
                    for ch in remaining[idx : idx + 5]
                ]
            )
        rows.append(
            [
                InlineKeyboardButton(
                    "💡 راهنمایی" if lang == "fa" else "💡 Hint",
                    callback_data=f"g:{gid}:hint",
                ),
                InlineKeyboardButton(
                    "❌ لغو" if lang == "fa" else "❌ Cancel",
                    callback_data=f"g:{gid}:cancel",
                ),
            ]
        )

        wrong_str = "، ".join(wrong) if wrong else ("نداریم" if lang == "fa" else "None")
        hint_line = f"\n💡 <b>{'راهنمایی' if lang == 'fa' else 'Hint'}:</b> {esc(state['hint'])}" if state.get("hint_shown") else ""

        if lang == "fa":
            text = (
                f"🔤 <b>حدس کلمه گروهی</b> | موضوع: <b>{cat}</b>\n\n"
                f"<code>{esc(masked)}</code>\n\n"
                f"{hearts} ({format_num(lives_left, lang)}/{format_num(MAX_WRONG_ATTEMPTS, lang)})\n"
                f"❌ اشتباهات: {esc(wrong_str)}{hint_line}\n\n"
                "👇 یک حرف بزن یا کل کلمه رو روی همین پیام ریپلای کن!"
            )
        else:
            text = (
                f"🔤 <b>Group Word Guess</b> | Category: <b>{cat}</b>\n\n"
                f"<code>{esc(masked)}</code>\n\n"
                f"{hearts} ({lives_left}/{MAX_WRONG_ATTEMPTS})\n"
                f"❌ Wrong letters: {esc(wrong_str)}{hint_line}\n\n"
                "👇 Tap a letter below or reply to this message with the full word!"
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
        if game_session.status != "active":
            return GameActionResult(edit_message=False)

        if action == "hint":
            if state.get("hint_shown"):
                return GameActionResult(
                    edit_message=False,
                    alert_text=str(state.get("hint") or ""),
                    show_alert=True,
                )
            state["hint_shown"] = True
            return GameActionResult(alert_text="راهنمایی نمایش داده شد 💡" if lang == "fa" else "Hint revealed 💡")

        if action == "letter" and param:
            letter = _norm_char(param)
            if not letter or letter not in state.get("letter_bank", []):
                return GameActionResult(edit_message=False)

            guessed = state.setdefault("guessed_letters", [])
            if letter in guessed:
                return GameActionResult(
                    edit_message=False,
                    alert_text="این حرف قبلاً انتخاب شده!" if lang == "fa" else "Letter already guessed!",
                )

            add_player_to_state(state, user_id, display_name, username)
            guessed.append(letter)
            secret_chars = {_norm_char(c) for c in state["word"] if c not in _IGNORED_CHARS}

            if letter in secret_chars:
                scores = state.setdefault("scores", {})
                scores[str(user_id)] = scores.get(str(user_id), 0) + 1
                if secret_chars.issubset(set(guessed)):
                    state["solved_by"] = user_id
                    game_session.status = "finished"
                    award_game_winners(session, game_session, state, {user_id}, settings, coins_winner=70)
                    return GameActionResult(alert_text="آفرین! آخرین حرف رو زدی 🎉" if lang == "fa" else "Solved it! 🎉")
                return GameActionResult(alert_text=f"✅ حرف «{letter}» درسته!" if lang == "fa" else f"✅ '{letter}' is in the word!")

            wrong = state.setdefault("wrong_letters", [])
            wrong.append(letter)
            if len(wrong) >= MAX_WRONG_ATTEMPTS:
                game_session.status = "finished"
                award_game_winners(session, game_session, state, set(), settings, coins_participant=10)
                return GameActionResult(alert_text="💀 جان‌ها تمام شد!" if lang == "fa" else "💀 Out of lives!")

            return GameActionResult(alert_text=f"❌ حرف «{letter}» نبود!" if lang == "fa" else f"❌ No '{letter}'!")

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
        guess = _norm_word(text)
        target = _norm_word(str(state["word"]))
        if not guess:
            return None

        add_player_to_state(state, user_id, display_name, username)
        if guess == target:
            state["solved_by"] = user_id
            game_session.status = "finished"
            award_game_winners(session, game_session, state, {user_id}, settings, coins_winner=70)
            return GameActionResult(
                edit_message=True,
                announce_text=(
                    f"🎉 <b>{esc(get_player_name(state, user_id))}</b> کلمه «<b>{esc(state['word'])}</b>» رو درست حدس زد!"
                    if lang == "fa"
                    else f"🎉 <b>{esc(get_player_name(state, user_id))}</b> guessed '<b>{esc(state['word'])}</b>'!"
                ),
            )

        # Single-letter reply acts like letter button if it's in bank
        if len(guess) == 1 and guess in state.get("letter_bank", []) and guess not in state.get("guessed_letters", []):
            return self.handle_action(
                session,
                game_session,
                state,
                user_id=user_id,
                display_name=display_name,
                username=username,
                is_admin=False,
                action="letter",
                param=guess,
                lang=lang,
                settings=settings,
            )

        return None
