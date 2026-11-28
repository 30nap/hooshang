"""Spyfall ('جاسوس کیه؟') multiplayer party game engine."""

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
    rematch_keyboard,
    remove_player_from_state,
)
from app.models import GameSession
from app.services.data_loader import load_spy_locations
from app.utils import ensure_utc, esc, format_num, utcnow


class SpyGame(BaseGame):
    """3-10 player Spyfall deduction game with private role popups and location reference."""

    game_type = "spy"
    title_fa = "🕵️ بازی جاسوس"
    title_en = "🕵️ Spyfall"
    min_players = 3
    max_players = 10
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
        state: dict[str, Any] = {
            "phase": "lobby",
            "lang_hint": lang,
            "players": {},
            "player_order": [],
            "spy_ids": [],
            "location_id": None,
            "roles": {},
            "role_indices": {},
            "guess_options": [],
            "votes": {},
            "tie_notice": None,
            "started_at": None,
            "result_reason": None,
            "winner_side": None,
        }
        add_player_to_state(state, creator_id, creator_name, creator_username)
        expires = utcnow() + timedelta(seconds=settings.game_lobby_timeout_seconds)
        return "lobby", state, expires

    @staticmethod
    def _location_map() -> dict[str, dict[str, Any]]:
        return {loc["id"]: loc for loc in load_spy_locations()}

    def _elapsed_label(self, state: dict[str, Any], lang: str) -> str:
        started_raw = state.get("started_at")
        if not started_raw:
            return ""
        started = ensure_utc(datetime.fromisoformat(started_raw))
        if started is None:
            return ""
        mins = max(0, int((utcnow() - started).total_seconds() // 60))
        if lang == "fa":
            return f"⏱ زمان گذشته: <b>{format_num(mins, lang)} دقیقه</b>"
        return f"⏱ Elapsed: <b>{mins}m</b>"

    def render(
        self,
        game_session: GameSession,
        state: dict[str, Any],
        lang: str,
    ) -> tuple[str, InlineKeyboardMarkup | None]:
        gid = game_session.id
        order: list[int] = state.get("player_order", [])
        mentions = [f"• {get_player_mention(state, uid)}" for uid in order]
        phase = state.get("phase", "lobby")

        if game_session.status == "lobby":
            if lang == "fa":
                text = (
                    "🕵️ <b>لابی بازی جاسوس (Spyfall)</b>\n\n"
                    f"👥 بازیکنان ({format_num(len(order), lang)} از {format_num(self.max_players, lang)}):\n"
                    f"{chr(10).join(mentions)}\n\n"
                    "📌 حداقل ۳ نفر برای شروع لازم است. وقتی همه آماده بودند، سازنده بازی را شروع کند!"
                )
                kb = InlineKeyboardMarkup(
                    [
                        [
                            InlineKeyboardButton("✅ عضویت / خروج", callback_data=f"g:{gid}:toggle"),
                            InlineKeyboardButton("🚀 شروع بازی", callback_data=f"g:{gid}:start"),
                        ],
                        [InlineKeyboardButton("❌ لغو بازی", callback_data=f"g:{gid}:cancel")],
                    ]
                )
            else:
                text = (
                    "🕵️ <b>Spyfall Lobby</b>\n\n"
                    f"👥 Players ({len(order)}/{self.max_players}):\n"
                    f"{chr(10).join(mentions)}\n\n"
                    "📌 Minimum 3 players required. Creator can start once everyone joins!"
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

        loc_map = self._location_map()
        loc = loc_map.get(str(state.get("location_id") or ""), {})
        loc_name = esc(loc.get(lang) or loc.get("fa") or "?")

        if game_session.status == "finished":
            spy_ids = set(state.get("spy_ids", []))
            sep = "، " if lang == "fa" else ", "
            spy_mentions = sep.join(get_player_mention(state, uid) for uid in spy_ids) or "-"
            reason = esc(state.get("result_reason") or "")
            winner_side = state.get("winner_side")

            if lang == "fa":
                headline = (
                    "🎉 <b>شهروندان برنده شدند!</b>"
                    if winner_side == "citizens"
                    else "🕵️ <b>جاسوس برنده شد!</b>"
                )
                spy_label = "جاسوس" if len(spy_ids) == 1 else "جاسوس‌ها"
                text = (
                    f"{headline}\n\n"
                    f"📝 {reason}\n"
                    f"📍 مکان مخفی: <b>{loc_name}</b>\n"
                    f"🕵️ {spy_label}: {spy_mentions}\n\n"
                    "🪙 جوایز سکه و XP ثبت شد!"
                )
            else:
                headline = (
                    "🎉 <b>Citizens Win!</b>"
                    if winner_side == "citizens"
                    else "🕵️ <b>Spies Win!</b>"
                )
                spy_label = "Spy" if len(spy_ids) == 1 else "Spies"
                text = (
                    f"{headline}\n\n"
                    f"📝 {reason}\n"
                    f"📍 Secret Location: <b>{loc_name}</b>\n"
                    f"🕵️ {spy_label}: {spy_mentions}\n\n"
                    "🪙 Coins and XP awarded!"
                )
            return text, rematch_keyboard(gid, lang)

        if phase == "spy_guess":
            options = [loc_map[lid] for lid in state.get("guess_options", []) if lid in loc_map]
            rows: list[list[InlineKeyboardButton]] = []
            for idx in range(0, len(options), 2):
                row = [
                    InlineKeyboardButton(
                        str(opt.get(lang) or opt.get("fa")),
                        callback_data=f"g:{gid}:spy_guess:{opt['id']}",
                    )
                    for opt in options[idx : idx + 2]
                ]
                rows.append(row)
            back_lbl = "🔙 بازگشت به بحث" if lang == "fa" else "🔙 Back to Discussion"
            rows.append([InlineKeyboardButton(back_lbl, callback_data=f"g:{gid}:back_discuss")])
            text = (
                "🎯 <b>لحظه حساس! جاسوس در حال حدس زدن مکان مخفی است...</b>\n(فقط جاسوس می‌تواند یکی از مکان‌های زیر را انتخاب کند)"
                if lang == "fa"
                else "🎯 <b>Spy's Final Guess!</b>\n(Only the Spy can pick the secret location below)"
            )
            return text, InlineKeyboardMarkup(rows)

        if phase == "voting":
            votes: dict[str, int] = state.get("votes", {})
            tally: dict[int, int] = {}
            for target_uid in votes.values():
                tally[int(target_uid)] = tally.get(int(target_uid), 0) + 1

            rows = []
            for uid in order:
                cnt = tally.get(uid, 0)
                badge = f" ({format_num(cnt, lang)})" if cnt else ""
                rows.append(
                    [
                        InlineKeyboardButton(
                            f"🗳 {get_player_name(state, uid)}{badge}",
                            callback_data=f"g:{gid}:vote:{uid}",
                        )
                    ]
                )
            tie_note = f"\n\n⚖️ {esc(state['tie_notice'])}" if state.get("tie_notice") else ""
            if lang == "fa":
                rows.append(
                    [
                        InlineKeyboardButton("📊 شمارش آرا", callback_data=f"g:{gid}:tally"),
                        InlineKeyboardButton("🔙 برگشت به بحث", callback_data=f"g:{gid}:back_discuss"),
                    ]
                )
                text = (
                    "🗳 <b>رأی‌گیری بازی جاسوس</b>\n\n"
                    f"به کسی که مشکوک است جاسوس باشد رأی بده ({format_num(len(votes), lang)}/{format_num(len(order), lang)} رأی ثبت شده).\n"
                    "⚠️ اگر فرد اشتباه حذف شود، جاسوس فوراً برنده می‌شود!"
                    f"{tie_note}"
                )
            else:
                rows.append(
                    [
                        InlineKeyboardButton("📊 Tally Votes", callback_data=f"g:{gid}:tally"),
                        InlineKeyboardButton("🔙 Back", callback_data=f"g:{gid}:back_discuss"),
                    ]
                )
                text = (
                    "🗳 <b>Spyfall Voting</b>\n\n"
                    f"Vote for who you suspect is the Spy ({len(votes)}/{len(order)} voted).\n"
                    "⚠️ Voting out an innocent player gives the Spy an instant win!"
                    f"{tie_note}"
                )
            return text, InlineKeyboardMarkup(rows)

        # Default active phase: discussion
        spy_count = len(state.get("spy_ids", []))
        elapsed = self._elapsed_label(state, lang)
        elapsed_line = f" | {elapsed}" if elapsed else ""
        if lang == "fa":
            text = (
                "🕵️ <b>بازی جاسوس شروع شد!</b>\n\n"
                f"👥 بازیکنان ({format_num(len(order), lang)} نفر | {format_num(spy_count, lang)} جاسوس){elapsed_line}:\n"
                f"{chr(10).join(mentions)}\n\n"
                "1️⃣ دکمه <b>«👁 نمایش نقش من»</b> را بزن (فقط خودت می‌بینی!).\n"
                "2️⃣ به نوبت از هم سؤال‌های زیرکانه بپرسید تا جاسوس لو برود.\n"
                "3️⃣ هر وقت آماده بودید رأی‌گیری را شروع کنید (یا جاسوس مکان را حدس بزند)."
            )
            kb = InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton("👁 نمایش نقش من", callback_data=f"g:{gid}:role"),
                        InlineKeyboardButton("📍 مکان‌های احتمالی", callback_data=f"g:{gid}:locations"),
                    ],
                    [
                        InlineKeyboardButton("🗳 شروع رأی‌گیری", callback_data=f"g:{gid}:start_vote"),
                        InlineKeyboardButton("🎯 حدس مکان (جاسوس)", callback_data=f"g:{gid}:spy_guess_menu"),
                    ],
                    [InlineKeyboardButton("❌ لغو بازی", callback_data=f"g:{gid}:cancel")],
                ]
            )
        else:
            spy_word = "Spy" if spy_count == 1 else "Spies"
            text = (
                "🕵️ <b>Spyfall Started!</b>\n\n"
                f"👥 Players ({len(order)} | {spy_count} {spy_word}){elapsed_line}:\n"
                f"{chr(10).join(mentions)}\n\n"
                "1️⃣ Tap <b>'👁 Show My Role'</b> (visible only to you!).\n"
                "2️⃣ Ask clever questions in chat to expose the Spy.\n"
                "3️⃣ Start voting when ready — or the Spy can risk guessing the location!"
            )
            kb = InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton("👁 Show My Role", callback_data=f"g:{gid}:role"),
                        InlineKeyboardButton("📍 Locations List", callback_data=f"g:{gid}:locations"),
                    ],
                    [
                        InlineKeyboardButton("🗳 Start Vote", callback_data=f"g:{gid}:start_vote"),
                        InlineKeyboardButton("🎯 Guess Location (Spy)", callback_data=f"g:{gid}:spy_guess_menu"),
                    ],
                    [InlineKeyboardButton("❌ Cancel Game", callback_data=f"g:{gid}:cancel")],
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
            return GameActionResult(
                edit_message=False,
                alert_text="این بازی تمام شده است." if lang == "fa" else "This game has ended.",
            )

        order: list[int] = state.get("player_order", [])
        if action == "toggle" and game_session.status == "lobby":
            if user_id in order:
                if len(order) == 1 and user_id == game_session.creator_id:
                    return GameActionResult(
                        edit_message=False,
                        alert_text=(
                            "سازنده نمی‌تواند از لابی خالی خارج شود؛ به جای آن بازی را لغو کن."
                            if lang == "fa"
                            else "Creator cannot leave while alone; cancel the lobby instead."
                        ),
                    )
                remove_player_from_state(state, user_id)
                if user_id == game_session.creator_id and state["player_order"]:
                    game_session.creator_id = state["player_order"][0]
                return GameActionResult(alert_text="از بازی خارج شدی" if lang == "fa" else "Left lobby")

            if len(order) >= self.max_players:
                return GameActionResult(
                    edit_message=False,
                    alert_text="ظرفیت بازی تکمیل شده است!" if lang == "fa" else "Lobby is full!",
                )
            add_player_to_state(state, user_id, display_name, username)
            return GameActionResult(alert_text="به بازی پیوستی ✅" if lang == "fa" else "Joined ✅")

        if action == "start" and game_session.status == "lobby":
            if user_id != game_session.creator_id and not is_admin:
                return GameActionResult(
                    edit_message=False,
                    alert_text="فقط سازنده یا ادمین می‌تواند بازی را شروع کند." if lang == "fa" else "Only creator or admin can start.",
                )
            if len(order) < self.min_players:
                return GameActionResult(
                    edit_message=False,
                    alert_text=(
                        f"حداقل {format_num(self.min_players, lang)} بازیکن لازم است!"
                        if lang == "fa"
                        else f"Need at least {self.min_players} players!"
                    ),
                    show_alert=True,
                )
            self._assign_roles(state)
            game_session.status = "active"
            game_session.expires_at = utcnow() + timedelta(minutes=25)
            return GameActionResult(alert_text="بازی شروع شد 🕵️" if lang == "fa" else "Game started 🕵️")

        if action == "locations" and game_session.status == "active":
            loc_map = self._location_map()
            names = [
                str(loc_map[lid].get(lang) or loc_map[lid].get("fa"))
                for lid in state.get("guess_options", [])
                if lid in loc_map
            ]
            sep = "، " if lang == "fa" else ", "
            title = "📍 مکان‌های احتمالی این دور:\n" if lang == "fa" else "📍 Possible Locations:\n"
            return GameActionResult(edit_message=False, alert_text=f"{title}{sep.join(names)}", show_alert=True)

        if action == "role" and game_session.status == "active":
            if str(user_id) not in state.get("players", {}):
                return GameActionResult(
                    edit_message=False,
                    alert_text="تو عضو این بازی نیستی!" if lang == "fa" else "You are not in this match!",
                    show_alert=True,
                )
            if user_id in state.get("spy_ids", []):
                msg = (
                    "🤫 تو «جاسوس» هستی!\nسعی کن لو نروی و مکان مخفی را پیدا کنی."
                    if lang == "fa"
                    else "🤫 You are the SPY!\nBlend in and figure out the secret location."
                )
            else:
                loc = self._location_map().get(str(state.get("location_id") or ""), {})
                loc_name = loc.get(lang) or loc.get("fa") or "?"
                role_indices = state.get("role_indices", {})
                if str(user_id) in role_indices:
                    pool_key = "roles_fa" if lang == "fa" else "roles_en"
                    pool = loc.get(pool_key) or loc.get("roles_fa") or []
                    ridx = int(role_indices[str(user_id)])
                    role_name = pool[ridx % len(pool)] if pool else ("شهروند" if lang == "fa" else "Citizen")
                else:
                    fallback = "شهروند" if lang == "fa" else "Citizen"
                    role_name = state.get("roles", {}).get(str(user_id), fallback)
                msg = (
                    f"📍 مکان: {loc_name}\n🎭 نقش تو: {role_name}"
                    if lang == "fa"
                    else f"📍 Location: {loc_name}\n🎭 Your Role: {role_name}"
                )
            return GameActionResult(edit_message=False, alert_text=msg, show_alert=True)

        if game_session.status != "active":
            return GameActionResult(edit_message=False)

        if str(user_id) not in state.get("players", {}) and not is_admin:
            return GameActionResult(
                edit_message=False,
                alert_text="فقط بازیکنان داخل بازی دسترسی دارند!" if lang == "fa" else "Only active players can do that!",
            )

        if action == "start_vote":
            state["phase"] = "voting"
            state["votes"] = {}
            state["tie_notice"] = None
            return GameActionResult(alert_text="رأی‌گیری شروع شد 🗳" if lang == "fa" else "Voting started 🗳")

        if action == "back_discuss":
            state["phase"] = "discuss"
            state["votes"] = {}
            state["tie_notice"] = None
            return GameActionResult()

        if action == "spy_guess_menu":
            if user_id not in state.get("spy_ids", []):
                return GameActionResult(
                    edit_message=False,
                    alert_text="فقط جاسوس اجازه حدس زدن مکان را دارد 🕵️" if lang == "fa" else "Only the Spy can guess the location!",
                    show_alert=True,
                )
            state["phase"] = "spy_guess"
            return GameActionResult()

        if action == "spy_guess" and param:
            if user_id not in state.get("spy_ids", []):
                return GameActionResult(
                    edit_message=False,
                    alert_text="این دکمه مخصوص جاسوس است!" if lang == "fa" else "Only the Spy can pick!",
                    show_alert=True,
                )
            loc_map = self._location_map()
            picked_name = str(loc_map.get(param, {}).get(lang) or param)
            spy_ids = set(state.get("spy_ids", []))
            citizens = {uid for uid in order if uid not in spy_ids}
            if param == state.get("location_id"):
                state["winner_side"] = "spies"
                state["result_reason"] = (
                    f"جاسوس مکان «{picked_name}» را درست حدس زد!"
                    if lang == "fa"
                    else f"The Spy correctly guessed '{picked_name}'!"
                )
                winners = spy_ids
            else:
                state["winner_side"] = "citizens"
                state["result_reason"] = (
                    f"جاسوس مکان «{picked_name}» را اشتباه حدس زد!"
                    if lang == "fa"
                    else f"The Spy guessed the wrong location ('{picked_name}')!"
                )
                winners = citizens

            game_session.status = "finished"
            award_game_winners(
                session,
                game_session,
                state,
                winners,
                settings,
                xp_winner=45,
                coins_winner=80,
            )
            return GameActionResult()

        if action == "vote" and param and state.get("phase") == "voting":
            try:
                target_uid = int(param)
            except ValueError:
                return GameActionResult(edit_message=False)
            if target_uid not in order:
                return GameActionResult(edit_message=False)
            votes = state.setdefault("votes", {})
            votes[str(user_id)] = target_uid
            state["tie_notice"] = None
            if len(votes) >= len(order):
                resolved = self._resolve_votes(session, game_session, state, lang, settings)
                if not resolved:
                    return GameActionResult(
                        alert_text="آرا مساوی شد! دوباره رأی بدهید." if lang == "fa" else "Vote tied! Vote again.",
                        show_alert=True,
                    )
                return GameActionResult(alert_text="رأی‌گیری کامل شد!" if lang == "fa" else "All votes in!")
            return GameActionResult(
                alert_text=(
                    f"رأی تو به {get_player_name(state, target_uid)} ثبت شد"
                    if lang == "fa"
                    else f"Voted for {get_player_name(state, target_uid)}"
                )
            )

        if action == "tally" and state.get("phase") == "voting":
            if user_id != game_session.creator_id and not is_admin:
                return GameActionResult(
                    edit_message=False,
                    alert_text="فقط سازنده یا ادمین می‌تواند آرا را بشمارد." if lang == "fa" else "Only creator or admin can tally early.",
                )
            if not state.get("votes"):
                return GameActionResult(
                    edit_message=False,
                    alert_text="هنوز رأیی ثبت نشده است!" if lang == "fa" else "No votes cast yet!",
                )
            resolved = self._resolve_votes(session, game_session, state, lang, settings)
            if not resolved:
                return GameActionResult(
                    alert_text="آرا مساوی شد! دوباره رأی بدهید." if lang == "fa" else "Vote tied! Vote again.",
                    show_alert=True,
                )
            return GameActionResult()

        return GameActionResult(edit_message=False)

    @staticmethod
    def _assign_roles(state: dict[str, Any]) -> None:
        locations = load_spy_locations()
        chosen = random.choice(locations)
        order: list[int] = state["player_order"]
        num_spies = 2 if len(order) >= 7 else 1
        spy_ids = random.sample(order, k=num_spies)

        roles_fa = list(chosen.get("roles_fa") or [])
        roles_en = list(chosen.get("roles_en") or [])
        pool_len = max(len(roles_fa), len(roles_en), 1)
        indices = list(range(pool_len))
        random.shuffle(indices)

        role_pool = roles_fa if state.get("lang_hint", "fa") == "fa" else roles_en
        if not role_pool:
            role_pool = roles_fa or ["شهروند"]

        assigned: dict[str, str] = {}
        assigned_idx: dict[str, int] = {}
        idx = 0
        for uid in order:
            if uid in spy_ids:
                continue
            chosen_idx = indices[idx % len(indices)]
            assigned_idx[str(uid)] = chosen_idx
            assigned[str(uid)] = role_pool[chosen_idx % len(role_pool)]
            idx += 1

        decoys = [loc["id"] for loc in locations if loc["id"] != chosen["id"]]
        guess_options = [chosen["id"], *random.sample(decoys, k=min(7, len(decoys)))]
        random.shuffle(guess_options)

        state["phase"] = "discuss"
        state["started_at"] = utcnow().isoformat()
        state["spy_ids"] = spy_ids
        state["location_id"] = chosen["id"]
        state["roles"] = assigned
        state["role_indices"] = assigned_idx
        state["guess_options"] = guess_options

    @staticmethod
    def _resolve_votes(
        session: Session,
        game_session: GameSession,
        state: dict[str, Any],
        lang: str,
        settings: Settings,
    ) -> bool:
        votes: dict[str, int] = state.get("votes", {})
        counts: dict[int, int] = {}
        for target in votes.values():
            uid = int(target)
            counts[uid] = counts.get(uid, 0) + 1
        if not counts:
            return False

        max_votes = max(counts.values())
        top_suspects = [uid for uid, cnt in counts.items() if cnt == max_votes]
        if len(top_suspects) > 1:
            sep = " و " if lang == "fa" else " & "
            tied_names = sep.join(get_player_name(state, uid) for uid in top_suspects)
            state["tie_notice"] = (
                f"آرا بین {tied_names} مساوی شد! رأی‌گیری از نو باز شد."
                if lang == "fa"
                else f"Vote tied between {tied_names}! Please vote again."
            )
            state["votes"] = {}
            return False

        accused = top_suspects[0]
        accused_name = get_player_name(state, accused)
        spy_ids = set(state.get("spy_ids", []))
        order: list[int] = state.get("player_order", [])
        citizens = {uid for uid in order if uid not in spy_ids}

        if accused in spy_ids:
            state["winner_side"] = "citizens"
            state["result_reason"] = (
                f"بازیکنان با رأی اکثریت «{accused_name}» (جاسوس) را شناسایی کردند!"
                if lang == "fa"
                else f"The group caught {accused_name}, who was the Spy!"
            )
            winners = citizens
        else:
            state["winner_side"] = "spies"
            state["result_reason"] = (
                f"بازیکنان به اشتباه «{accused_name}» را متهم کردند!"
                if lang == "fa"
                else f"The group wrongly accused innocent {accused_name}!"
            )
            winners = spy_ids

        game_session.status = "finished"
        award_game_winners(
            session,
            game_session,
            state,
            winners,
            settings,
            xp_winner=45,
            coins_winner=80,
        )
        return True
