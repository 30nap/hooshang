"""Multiplayer Trivia / Quiz Race engine with categories, round choices, and answer streaks."""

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
    rematch_keyboard,
    remove_player_from_state,
)
from app.i18n import pick_lang
from app.models import GameSession
from app.services.data_loader import load_quiz_questions
from app.utils import esc, format_num, utcnow

_NUM_EMOJIS = ("1️⃣", "2️⃣", "3️⃣", "4️⃣")
QUESTIONS_PER_MATCH = 5
ROUND_OPTIONS = (5, 8, 10)
NEXT_UNLOCK_SECONDS = 15

_CATEGORY_ORDER = ("all", "science", "geo", "tech", "history", "sports", "cinema", "general")
_CATEGORY_LABELS: dict[str, tuple[str, str]] = {
    "all": ("🎲 همه موضوعات", "🎲 All Topics"),
    "science": ("🔬 علم و دانش", "🔬 Science"),
    "geo": ("🌍 جغرافیا", "🌍 Geography"),
    "tech": ("💻 فناوری", "💻 Tech"),
    "history": ("🏛 تاریخ", "🏛 History"),
    "sports": ("⚽ ورزش", "⚽ Sports"),
    "cinema": ("🎬 سینما", "🎬 Cinema"),
    "general": ("📚 عمومی و ادبیات", "📚 General"),
}


class QuizGame(BaseGame):
    """Multi-round group or solo trivia race with categories and streak tracking."""

    game_type = "quiz"
    title_fa = "🧠 مسابقه اطلاعات عمومی"
    title_en = "🧠 Trivia Race"
    min_players = 1
    max_players = 30
    allow_private = True

    @staticmethod
    def _pick_questions(category: str, count: int) -> list[dict[str, Any]]:
        all_q = load_quiz_questions()
        pool = [q for q in all_q if q.get("category") == category] if category != "all" else list(all_q)
        if not pool:
            pool = list(all_q)
        return random.sample(pool, k=min(count, len(pool)))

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
        category = "all"
        round_count = QUESTIONS_PER_MATCH
        for tok in args.strip().lower().split():
            if tok in _CATEGORY_LABELS:
                category = tok
            elif tok.isdigit() and int(tok) in ROUND_OPTIONS:
                round_count = int(tok)

        chosen = self._pick_questions(category, round_count)
        state: dict[str, Any] = {
            "players": {},
            "player_order": [],
            "scores": {},
            "streaks": {},
            "category": category,
            "round_count": len(chosen),
            "questions": chosen,
            "current_index": 0,
            "answered": {},
            "first_correct_uid": None,
            "unlock_next_at": None,
            "last_answer_reveal": None,
            "rematch_args": f"{category} {len(chosen)}" if category != "all" else "",
        }
        add_player_to_state(state, creator_id, creator_name, creator_username)
        state["scores"][str(creator_id)] = 0
        expires = utcnow() + timedelta(seconds=settings.game_lobby_timeout_seconds)
        return "lobby", state, expires

    @staticmethod
    def _cat_label(cat: str, lang: str) -> str:
        pair = _CATEGORY_LABELS.get(cat, _CATEGORY_LABELS["all"])
        return pair[0] if lang == "fa" else pair[1]

    def render(
        self,
        game_session: GameSession,
        state: dict[str, Any],
        lang: str,
    ) -> tuple[str, InlineKeyboardMarkup | None]:
        gid = game_session.id
        order: list[int] = state.get("player_order", [])
        category = str(state.get("category", "all"))
        round_count = int(state.get("round_count", len(state.get("questions", []))))

        if game_session.status == "lobby":
            mentions = [f"• {get_player_mention(state, uid)}" for uid in order]
            cat_str = self._cat_label(category, lang)
            if lang == "fa":
                text = (
                    f"🧠 <b>لابی مسابقه اطلاعات عمومی</b>\n"
                    f"📚 موضوع: <b>{cat_str}</b> | ❓ تعداد سوال: <b>{format_num(round_count, lang)}</b>\n\n"
                    f"👥 شرکت‌کنندگان ({format_num(len(order), lang)}):\n"
                    f"{chr(10).join(mentions)}\n\n"
                    "💡 بقیه اعضا حتی بعد از شروع مسابقه هم می‌توانند مستقیم روی گزینه‌ها بزنند و وارد جدول شوند!"
                )
                kb = InlineKeyboardMarkup(
                    [
                        [
                            InlineKeyboardButton("✅ عضویت / خروج", callback_data=f"g:{gid}:toggle"),
                            InlineKeyboardButton("🚀 شروع مسابقه", callback_data=f"g:{gid}:start"),
                        ],
                        [
                            InlineKeyboardButton(f"📚 موضوع: {cat_str}", callback_data=f"g:{gid}:cat"),
                            InlineKeyboardButton(f"🔢 {format_num(round_count, lang)} سوال", callback_data=f"g:{gid}:rounds"),
                        ],
                        [InlineKeyboardButton("❌ لغو", callback_data=f"g:{gid}:cancel")],
                    ]
                )
            else:
                text = (
                    f"🧠 <b>Multiplayer Trivia Lobby</b>\n"
                    f"📚 Topic: <b>{cat_str}</b> | ❓ Questions: <b>{round_count}</b>\n\n"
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
                        [
                            InlineKeyboardButton(f"📚 Topic: {cat_str}", callback_data=f"g:{gid}:cat"),
                            InlineKeyboardButton(f"🔢 {round_count} Qs", callback_data=f"g:{gid}:rounds"),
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
            medals = ("🥇", "🥈", "🥉")
            lines = [
                f"{medals[idx] if idx < 3 else str(idx + 1) + '.'} {get_player_mention(state, uid)} — <b>{format_num(pts, lang)}</b>"
                for idx, (uid, pts) in enumerate(sorted_board[:10])
            ]
            last_rev = f"\n{state['last_answer_reveal']}\n" if state.get("last_answer_reveal") else ""
            if lang == "fa":
                text = (
                    f"🧠 <b>پایان مسابقه اطلاعات عمومی!</b>{last_rev}\n"
                    "🏆 <b>جدول نهایی امتیازات:</b>\n"
                    f"{chr(10).join(lines) if lines else 'بدون امتیاز'}\n\n"
                    "🪙 سکه و XP برنده‌ها در پروفایل ثبت شد!"
                )
            else:
                text = (
                    f"🧠 <b>Trivia Race Complete!</b>{last_rev}\n"
                    "🏆 <b>Final Scoreboard:</b>\n"
                    f"{chr(10).join(lines) if lines else 'No scores'}\n\n"
                    "🪙 Coins and XP awarded to top scorers!"
                )
            return text, rematch_keyboard(gid, lang)

        q_list = state.get("questions", [])
        idx = int(state.get("current_index", 0))
        q = q_list[idx]
        q_cat = self._cat_label(str(q.get("category", "general")), lang)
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
        sep = "، " if lang == "fa" else ", "
        top_preview = sep.join(
            f"{get_player_name(state, uid)}: {format_num(pts, lang)}"
            for uid, pts in sorted_board[:3]
        )

        if lang == "fa":
            text = (
                f"{last_rev}"
                f"🧠 <b>سوال {format_num(idx + 1, lang)} از {format_num(len(q_list), lang)}</b> | {q_cat}\n\n"
                f"❓ <b>{q_text}</b>\n\n"
                f"{chr(10).join(opt_lines)}\n\n"
                f"📊 پاسخ‌دهندگان این سوال: {format_num(len(answered), lang)} نفر\n"
                f"🏅 پیشتازها: {esc(top_preview) or '—'}"
            )
        else:
            text = (
                f"{last_rev}"
                f"🧠 <b>Question {idx + 1} of {len(q_list)}</b> | {q_cat}\n\n"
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

        if game_session.status == "lobby":
            if action == "cat":
                if user_id != game_session.creator_id and not is_admin:
                    return GameActionResult(
                        edit_message=False,
                        alert_text="فقط سازنده موضوع مسابقه را تغییر می‌دهد." if lang == "fa" else "Only creator can switch topic.",
                    )
                cur = str(state.get("category", "all"))
                next_idx = (_CATEGORY_ORDER.index(cur) + 1) % len(_CATEGORY_ORDER) if cur in _CATEGORY_ORDER else 0
                new_cat = _CATEGORY_ORDER[next_idx]
                state["category"] = new_cat
                chosen = self._pick_questions(new_cat, int(state.get("round_count", QUESTIONS_PER_MATCH)))
                state["questions"] = chosen
                state["round_count"] = len(chosen)
                return GameActionResult(alert_text=self._cat_label(new_cat, lang))

            if action == "rounds":
                if user_id != game_session.creator_id and not is_admin:
                    return GameActionResult(
                        edit_message=False,
                        alert_text="فقط سازنده تعداد سوالات را تغییر می‌دهد." if lang == "fa" else "Only creator can switch round count.",
                    )
                cur_r = int(state.get("round_count", QUESTIONS_PER_MATCH))
                next_r = ROUND_OPTIONS[(ROUND_OPTIONS.index(cur_r) + 1) % len(ROUND_OPTIONS)] if cur_r in ROUND_OPTIONS else ROUND_OPTIONS[0]
                chosen = self._pick_questions(str(state.get("category", "all")), next_r)
                state["questions"] = chosen
                state["round_count"] = len(chosen)
                return GameActionResult(
                    alert_text=f"{format_num(len(chosen), lang)} سوال انتخاب شد" if lang == "fa" else f"Set to {len(chosen)} questions"
                )

            if action == "toggle":
                order: list[int] = state.get("player_order", [])
                if user_id in order:
                    if len(order) == 1 and user_id == game_session.creator_id:
                        return GameActionResult(
                            edit_message=False,
                            alert_text="حداقل خودت در لابی بمان یا مسابقه را لغو کن." if lang == "fa" else "Cancel the lobby instead of leaving alone.",
                        )
                    remove_player_from_state(state, user_id)
                    state.get("scores", {}).pop(str(user_id), None)
                    return GameActionResult(alert_text="از لابی خارج شدی" if lang == "fa" else "Left lobby")

                if len(order) >= self.max_players:
                    return GameActionResult(edit_message=False, alert_text="ظرفیت لابی پر است!" if lang == "fa" else "Lobby full!")
                add_player_to_state(state, user_id, display_name, username)
                state.setdefault("scores", {}).setdefault(str(user_id), 0)
                return GameActionResult(alert_text="وارد مسابقه شدی ✅" if lang == "fa" else "Joined ✅")

            if action == "start":
                if user_id != game_session.creator_id and not is_admin:
                    return GameActionResult(
                        edit_message=False,
                        alert_text="فقط سازنده یا ادمین می‌تواند مسابقه را شروع کند." if lang == "fa" else "Only creator or admin can start.",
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
            streaks = state.setdefault("streaks", {})
            answered = state.setdefault("answered", {})
            if str(user_id) in answered:
                return GameActionResult(
                    edit_message=False,
                    alert_text="در این سوال قبلاً پاسخ داده‌ای!" if lang == "fa" else "You already answered this question!",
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
                streaks[str(user_id)] = int(streaks.get(str(user_id), 0)) + 1
                streak = streaks[str(user_id)]
                streak_tag = ""
                if streak >= 2:
                    streak_tag = f" | 🔥 {format_num(streak, lang)}x" if lang == "fa" else f" | 🔥 {streak}x streak"
                toast = (
                    f"✅ آفرین! +{format_num(pts, lang)} امتیاز{streak_tag}"
                    if lang == "fa"
                    else f"✅ Correct! +{pts} pts{streak_tag}"
                )
            else:
                streaks[str(user_id)] = 0
                toast = "❌ پاسخ اشتباه بود!" if lang == "fa" else "❌ Wrong answer!"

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
                    alert_text="فعلاً سازنده می‌تواند سوال بعدی را بزند (یا ۱۵ ثانیه صبر کن)." if lang == "fa" else "Only creator can advance right away (or wait 15s).",
                )
            if not state.get("answered") and user_id != game_session.creator_id and not is_admin:
                return GameActionResult(
                    edit_message=False,
                    alert_text="هنوز کسی پاسخ نداده است!" if lang == "fa" else "Nobody answered yet!",
                )

            q_list = state["questions"]
            cur_q = q_list[state["current_index"]]
            options = list(pick_lang(cur_q, lang, prefix="options") or [])
            correct_text = options[int(cur_q["answer"])]
            first_uid = state.get("first_correct_uid")
            if first_uid:
                fast_name = esc(get_player_name(state, int(first_uid)))
                fast_tag = f" | ⚡ {fast_name}"
            else:
                fast_tag = ""
            state["last_answer_reveal"] = (
                f"✅ جواب سوال قبل: <b>{esc(correct_text)}</b>{fast_tag}"
                if lang == "fa"
                else f"✅ Previous Answer: <b>{esc(correct_text)}</b>{fast_tag}"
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
