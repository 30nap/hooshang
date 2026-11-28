"""Multiplayer Trivia / Quiz Race engine for Telegram groups."""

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
    remove_player_from_state,
)
from app.i18n import pick_lang
from app.models import GameSession
from app.services.data_loader import load_quiz_questions
from app.utils import esc, format_num, utcnow

_NUM_EMOJIS = ("1️⃣", "2️⃣", "3️⃣", "4️⃣")
QUESTIONS_PER_MATCH = 5
NEXT_UNLOCK_SECONDS = 15


class QuizGame(BaseGame):
    """Multi-round group trivia race where anyone can jump in and earn points."""

    game_type = "quiz"
    title_fa = "🧠 مسابقه اطلاعات عمومی"
    title_en = "🧠 Trivia Race"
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
        questions = load_quiz_questions()
        chosen = random.sample(questions, k=min(QUESTIONS_PER_MATCH, len(questions)))
        state: dict[str, Any] = {
            "players": {},
            "player_order": [],
            "scores": {},
            "questions": chosen,
            "current_index": 0,
            "answered": {},
            "first_correct_uid": None,
            "unlock_next_at": None,
            "last_answer_reveal": None,
        }
        add_player_to_state(state, creator_id, creator_name, creator_username)
        state["scores"][str(creator_id)] = 0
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

        if game_session.status == "lobby":
            mentions = [f"• {get_player_mention(state, uid)}" for uid in order]
            if lang == "fa":
                text = (
                    "🧠 <b>لابی مسابقه اطلاعات عمومی (۵ سوال)</b>\n\n"
                    f"👥 شرکت‌کنندگان ({format_num(len(order), lang)}):\n"
                    f"{chr(10).join(mentions)}\n\n"
                    "💡 بقیه بچه‌های گروه هم موقع شروع مسابقه مستقیم می‌تونن گزینه بزنن و وارد جدول بشن!"
                )
                kb = InlineKeyboardMarkup(
                    [
                        [
                            InlineKeyboardButton("✅ عضویت / خروج", callback_data=f"g:{gid}:toggle"),
                            InlineKeyboardButton("🚀 شروع مسابقه", callback_data=f"g:{gid}:start"),
                        ],
                        [InlineKeyboardButton("❌ لغو", callback_data=f"g:{gid}:cancel")],
                    ]
                )
            else:
                text = (
                    "🧠 <b>Multiplayer Trivia Lobby (5 Questions)</b>\n\n"
                    f"👥 Players ({len(order)}):\n"
                    f"{chr(10).join(mentions)}\n\n"
                    "💡 Any group member can also jump in once the first question goes live!"
                )
                kb = InlineKeyboardMarkup(
                    [
                        [
                            InlineKeyboardButton("✅ Join / Leave", callback_data=f"g:{gid}:toggle"),
                            InlineKeyboardButton("🚀 Start Quiz", callback_data=f"g:{gid}:start"),
                        ],
                        [InlineKeyboardButton("❌ Cancel", callback_data=f"g:{gid}:cancel")],
                    ]
                )
            return text, kb

        scores: dict[str, int] = state.get("scores", {})
        sorted_board = sorted(
            ((int(uid), int(pts)) for uid, pts in scores.items()),
            key=lambda item: item[1],
            reverse=True,
        )

        if game_session.status == "finished":
            lines = [
                f"{idx + 1}. {get_player_mention(state, uid)} — <b>{format_num(pts, lang)}</b>"
                for idx, (uid, pts) in enumerate(sorted_board[:10])
            ]
            last_rev = f"\n{state['last_answer_reveal']}\n" if state.get("last_answer_reveal") else ""
            if lang == "fa":
                text = (
                    f"🧠 <b>پایان مسابقه اطلاعات عمومی!</b>{last_rev}\n"
                    "🏆 <b>جدول نهایی امتیازات:</b>\n"
                    f"{chr(10).join(lines) if lines else 'بدون امتیاز'}\n\n"
                    "🪙 سکه و XP برنده‌ها ثبت شد!"
                )
            else:
                text = (
                    f"🧠 <b>Trivia Race Complete!</b>{last_rev}\n"
                    "🏆 <b>Final Scoreboard:</b>\n"
                    f"{chr(10).join(lines) if lines else 'No scores'}\n\n"
                    "🪙 Coins and XP awarded to top scorers!"
                )
            return text, None

        q_list = state.get("questions", [])
        idx = int(state.get("current_index", 0))
        q = q_list[idx]
        q_text = esc(pick_lang(q, lang, prefix="question"))
        options = list(pick_lang(q, lang, prefix="options") or [])
        answered = state.get("answered", {})

        rows: list[list[InlineKeyboardButton]] = []
        opt_lines: list[str] = []
        for opt_idx, opt_label in enumerate(options):
            emoji = _NUM_EMOJIS[opt_idx]
            opt_lines.append(f"{emoji} {esc(opt_label)}")
            rows.append(
                [
                    InlineKeyboardButton(
                        f"{emoji} {opt_label}",
                        callback_data=f"g:{gid}:ans:{opt_idx}",
                    )
                ]
            )

        rows.append(
            [
                InlineKeyboardButton(
                    "⏭ سوال بعدی / نتیجه" if lang == "fa" else "⏭ Next / Results",
                    callback_data=f"g:{gid}:next",
                ),
                InlineKeyboardButton(
                    "❌ لغو" if lang == "fa" else "❌ Cancel",
                    callback_data=f"g:{gid}:cancel",
                ),
            ]
        )

        last_rev = f"{state['last_answer_reveal']}\n\n" if state.get("last_answer_reveal") else ""
        top_preview = ", ".join(
            f"{get_player_name(state, uid)}: {format_num(pts, lang)}"
            for uid, pts in sorted_board[:3]
        )

        if lang == "fa":
            text = (
                f"{last_rev}"
                f"🧠 <b>سوال {format_num(idx + 1, lang)} از {format_num(len(q_list), lang)}</b>\n\n"
                f"❓ <b>{q_text}</b>\n\n"
                f"{chr(10).join(opt_lines)}\n\n"
                f"📊 پاسخ‌دهندگان این سوال: {format_num(len(answered), lang)} نفر\n"
                f"🏅 پیشتازها: {esc(top_preview) or '—'}"
            )
        else:
            text = (
                f"{last_rev}"
                f"🧠 <b>Question {idx + 1} of {len(q_list)}</b>\n\n"
                f"❓ <b>{q_text}</b>\n\n"
                f"{chr(10).join(opt_lines)}\n\n"
                f"📊 Answered this round: {len(answered)}\n"
                f"🏅 Leaders: {esc(top_preview) or '—'}"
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
        if game_session.status in ("finished", "cancelled"):
            return GameActionResult(edit_message=False)

        if action == "toggle" and game_session.status == "lobby":
            order: list[int] = state.get("player_order", [])
            if user_id in order:
                if len(order) == 1 and user_id == game_session.creator_id:
                    return GameActionResult(
                        edit_message=False,
                        alert_text="حداقل خودت تو لابی بمون یا بازی رو لغو کن." if lang == "fa" else "Cancel the lobby instead of leaving alone.",
                    )
                remove_player_from_state(state, user_id)
                state.get("scores", {}).pop(str(user_id), None)
                return GameActionResult(alert_text="خارج شدی" if lang == "fa" else "Left lobby")

            if len(order) >= self.max_players:
                return GameActionResult(edit_message=False, alert_text="لابی پره!" if lang == "fa" else "Lobby full!")
            add_player_to_state(state, user_id, display_name, username)
            state.setdefault("scores", {}).setdefault(str(user_id), 0)
            return GameActionResult(alert_text="وارد شدی ✅" if lang == "fa" else "Joined ✅")

        if action == "start" and game_session.status == "lobby":
            if user_id != game_session.creator_id and not is_admin:
                return GameActionResult(
                    edit_message=False,
                    alert_text="فقط سازنده یا ادمین شروع می‌کنه." if lang == "fa" else "Only creator or admin can start.",
                )
            game_session.status = "active"
            state["current_index"] = 0
            state["answered"] = {}
            state["first_correct_uid"] = None
            state["unlock_next_at"] = deadline_iso(NEXT_UNLOCK_SECONDS)
            game_session.expires_at = utcnow() + timedelta(minutes=20)
            return GameActionResult(alert_text="مسابقه شروع شد!" if lang == "fa" else "Quiz started!")

        if game_session.status != "active":
            return GameActionResult(edit_message=False)

        if action == "ans" and param is not None:
            try:
                picked = int(param)
            except ValueError:
                return GameActionResult(edit_message=False)

            add_player_to_state(state, user_id, display_name, username)
            scores = state.setdefault("scores", {})
            scores.setdefault(str(user_id), 0)
            answered = state.setdefault("answered", {})
            if str(user_id) in answered:
                return GameActionResult(
                    edit_message=False,
                    alert_text="تو این سوال قبلاً جواب دادی!" if lang == "fa" else "You already answered this question!",
                )

            answered[str(user_id)] = picked
            q = state["questions"][state["current_index"]]
            correct_idx = int(q["answer"])
            if picked == correct_idx:
                if state.get("first_correct_uid") is None:
                    state["first_correct_uid"] = user_id
                    pts = 20
                else:
                    pts = 12
                scores[str(user_id)] += pts
                toast = (
                    f"✅ آفرین! +{format_num(pts, lang)} امتیاز"
                    if lang == "fa"
                    else f"✅ Correct! +{pts} pts"
                )
            else:
                toast = "❌ اشتباه بود!" if lang == "fa" else "❌ Wrong answer!"

            return GameActionResult(alert_text=toast)

        if action == "next":
            can_advance = (
                user_id == game_session.creator_id
                or is_admin
                or is_deadline_passed(state.get("unlock_next_at"))
            )
            if not can_advance:
                return GameActionResult(
                    edit_message=False,
                    alert_text="فعلاً سازنده می‌تونه سوال بعدی رو بزنه (یا ۱۵ ثانیه صبر کن)." if lang == "fa" else "Only creator can advance right away (or wait 15s).",
                )
            if not state.get("answered") and user_id != game_session.creator_id and not is_admin:
                return GameActionResult(
                    edit_message=False,
                    alert_text="هنوز کسی جواب نداده!" if lang == "fa" else "Nobody answered yet!",
                )

            q_list = state["questions"]
            cur_q = q_list[state["current_index"]]
            options = list(pick_lang(cur_q, lang, prefix="options") or [])
            correct_text = options[int(cur_q["answer"])]
            state["last_answer_reveal"] = (
                f"✅ جواب سوال قبل: <b>{esc(correct_text)}</b>"
                if lang == "fa"
                else f"✅ Previous Answer: <b>{esc(correct_text)}</b>"
            )

            next_idx = state["current_index"] + 1
            if next_idx >= len(q_list):
                game_session.status = "finished"
                scores_int = {int(k): int(v) for k, v in state.get("scores", {}).items()}
                top_score = max(scores_int.values(), default=0)
                winners = {uid for uid, pts in scores_int.items() if pts == top_score and top_score > 0}
                award_game_winners(
                    session,
                    game_session,
                    state,
                    winners,
                    settings,
                    xp_winner=45,
                    coins_winner=90,
                    coins_participant=20,
                )
                return GameActionResult()

            state["current_index"] = next_idx
            state["answered"] = {}
            state["first_correct_uid"] = None
            state["unlock_next_at"] = deadline_iso(NEXT_UNLOCK_SECONDS)
            return GameActionResult()

        return GameActionResult(edit_message=False)
