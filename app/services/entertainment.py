"""Group entertainment engines: Hafez fortune, daily luck, Truth/Dare, WYR polls, riddles, ship & awards."""

from __future__ import annotations

import hashlib
import random
from datetime import datetime
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.i18n import normalize_lang, pick_lang
from app.models import GroupPoll, GroupPollVote, PlayerProfile
from app.services.data_loader import (
    load_hafez_fal,
    load_riddles,
    load_truth_dare,
    load_would_you_rather,
)
from app.utils import esc, format_num, progress_bar, tehran_date_str, user_mention

_LUCK_TIERS_FA = (
    (85, "🌟 عالی و درخشان! امروز ستاره‌ت خیلی روشنه — وقت حرکت‌های بزرگه!"),
    (65, "🍀 خیلی خوب! احتمال اتفاق‌های خوش‌یمن و برد تو بازی‌ها بالاست."),
    (40, "🌤 متعادل و آروم؛ با کمی هوشمندی روزت عالی پیش می‌ره."),
    (0, "🌧 یکم احتیاط کن! امروز جای ریسک الکی نیست، یه چای بریز و آروم پیش برو ☕"),
)
_LUCK_TIERS_EN = (
    (85, "🌟 Shining bright! Today is your lucky streak — go for bold moves!"),
    (65, "🍀 Pretty lucky! Good vibes and game wins are leaning your way."),
    (40, "🌤 Steady and balanced; play smart and things will flow nicely."),
    (0, "🌧 Slightly tricky stars today — skip risky bets and grab a coffee ☕"),
)

_AWARDS_FA = (
    "🏆 سلطان بی‌خوابی گروه",
    "⚡ سریع‌ترین دکمه‌زن کهکشان",
    "🧠 مغز متفکر مخفی",
    "🎭 استاد حاشیه و خنده",
    "🔥 بمب انرژی امروز",
    "🕵️ مشکوک‌ترین عضو هفته",
    "☕ قهرمان چای و گپ",
    "🌟 ستاره بی‌چون‌وچرای جمع",
)
_AWARDS_EN = (
    "🏆 Champion of Midnight Chats",
    "⚡ Fastest Button Tapper Alive",
    "🧠 Secret Mastermind",
    "🎭 Official Comedy Director",
    "🔥 Pure Energy MVP",
    "🕵️ Most Suspicious Member",
    "☕ Chief Coffee & Banter Officer",
    "🌟 Undisputed Group Star",
)


def _normalize_guess(text: str) -> str:
    cleaned = " ".join(text.strip().lower().split())
    for ch in ("‌", "\u200c", ".", "!", "؟", "?", "،", ","):
        cleaned = cleaned.replace(ch, " ")
    cleaned = " ".join(cleaned.split())
    # Normalize common Arabic/Persian letter variants
    return cleaned.replace("ي", "ی").replace("ك", "ک")


def format_hafez_fortune(lang: str, target_name: str | None = None) -> str:
    """Pick a random Hafez ghazal and return an HTML-formatted fortune card."""
    clean_lang = normalize_lang(lang)
    fal = random.choice(load_hafez_fal())
    poem = esc(fal["poem"])
    interp = esc(pick_lang(fal, clean_lang, prefix="interpretation"))
    mood = esc(pick_lang(fal, clean_lang, prefix="mood"))

    if clean_lang == "fa":
        header = f"🔮 <b>فال حافظ برای {esc(target_name)}</b>" if target_name else "🔮 <b>فال حافظ</b>"
        return (
            f"{header}\n\n"
            f"📜 <i>{poem}</i>\n\n"
            f"✨ <b>تفسیر:</b> {interp}\n"
            f"🌈 <b>حال‌وهوا:</b> {mood}"
        )

    header = (
        f"🔮 <b>Hafez Fortune for {esc(target_name)}</b>"
        if target_name
        else "🔮 <b>Hafez Poem & Fortune</b>"
    )
    return (
        f"{header}\n\n"
        f"📜 <i>{poem}</i>\n\n"
        f"✨ <b>Interpretation:</b> {interp}\n"
        f"🌈 <b>Mood:</b> {mood}"
    )


def get_daily_luck(
    session: Session,
    profile: PlayerProfile,
    lang: str,
    *,
    now: datetime | None = None,
) -> str:
    """Compute or return today's cached luck score in Tehran TZ."""
    clean_lang = normalize_lang(lang)
    today = tehran_date_str(now)
    if profile.last_luck_date != today or profile.last_luck_value is None:
        profile.last_luck_date = today
        profile.last_luck_value = random.randint(5, 100)
        session.flush()

    luck = profile.last_luck_value
    tiers = _LUCK_TIERS_FA if clean_lang == "fa" else _LUCK_TIERS_EN
    verdict = next(msg for threshold, msg in tiers if luck >= threshold)
    bar = progress_bar(luck / 100.0)
    mention = user_mention(profile.user_id, profile.display_name)
    pct = format_num(luck, clean_lang)

    if clean_lang == "fa":
        return f"🍀 <b>شانس امروز {mention}: {pct}%</b>\n{bar}\n\n{verdict}"
    return f"🍀 <b>Today's Luck for {mention}: {pct}%</b>\n{bar}\n\n{verdict}"


def pick_truth_or_dare(
    kind: Literal["truth", "dare"],
    lang: str,
    *,
    target_mention: str | None = None,
) -> str:
    """Pick a random Truth or Dare prompt and format it cleanly."""
    clean_lang = normalize_lang(lang)
    pack = load_truth_dare()
    prompt = esc(pick_lang(random.choice(pack[kind]), clean_lang))

    if clean_lang == "fa":
        label = "💬 حقیقت" if kind == "truth" else "🔥 جرات"
        who = f" برای {target_mention}" if target_mention else ""
        return f"🎭 <b>{label}{who}:</b>\n\n{prompt}"

    label = "💬 Truth" if kind == "truth" else "🔥 Dare"
    who = f" for {target_mention}" if target_mention else ""
    return f"🎭 <b>{label}{who}:</b>\n\n{prompt}"


def format_tod_circle_text(
    payload: dict[str, Any],
    votes: list[GroupPollVote],
    lang: str,
) -> str:
    """Format interactive Spin-the-Bottle / Truth-or-Dare circle message."""
    clean_lang = normalize_lang(lang)
    players = [
        f"• {user_mention(v.user_id, v.display_name)}"
        for v in votes
        if v.choice == "join"
    ]
    current_prompt = payload.get("last_prompt")

    if clean_lang == "fa":
        lines = [
            "🍾 <b>حلقه جرات و حقیقت</b>",
            "",
            f"👥 اعضای حلقه ({format_num(len(players), clean_lang)}):",
            "\n".join(players) if players else "هنوز کسی وارد نشده — دکمه «🙋 منم هستم» رو بزن!",
        ]
        if current_prompt:
            lines.extend(["", current_prompt])
        return "\n".join(lines)

    lines = [
        "🍾 <b>Truth or Dare Circle</b>",
        "",
        f"👥 Players in Circle ({len(players)}):",
        "\n".join(players) if players else "Nobody joined yet — tap '🙋 Join Circle'!",
    ]
    if current_prompt:
        lines.extend(["", current_prompt])
    return "\n".join(lines)


def create_wyr_poll(session: Session, chat_id: int, lang: str) -> GroupPoll:
    """Create and persist a Would You Rather poll in the database."""
    clean_lang = normalize_lang(lang)
    item = random.choice(load_would_you_rather())
    payload = {
        "a": pick_lang(item, clean_lang, prefix="a"),
        "b": pick_lang(item, clean_lang, prefix="b"),
    }
    poll = GroupPoll(
        chat_id=chat_id,
        poll_type="wyr",
        question_key=item["id"],
    )
    poll.set_payload(payload)
    session.add(poll)
    session.flush()
    return poll


def format_wyr_poll(poll: GroupPoll, votes: list[GroupPollVote], lang: str) -> str:
    """Render live vote counts and progress bars for a Would You Rather poll."""
    clean_lang = normalize_lang(lang)
    payload = poll.get_payload()
    opt_a = esc(payload.get("a", "A"))
    opt_b = esc(payload.get("b", "B"))
    count_a = sum(1 for v in votes if v.choice == "A")
    count_b = sum(1 for v in votes if v.choice == "B")
    total = count_a + count_b

    pct_a = round((count_a / total) * 100) if total else 0
    pct_b = round((count_b / total) * 100) if total else 0
    bar_a = progress_bar(count_a / total if total else 0.0)
    bar_b = progress_bar(count_b / total if total else 0.0)

    if clean_lang == "fa":
        return (
            "⚖️ <b>ترجیح می‌دی کدوم رو انتخاب کنی؟</b>\n\n"
            f"🅰️ <b>{opt_a}</b>\n"
            f"{bar_a} {format_num(pct_a, clean_lang)}% ({format_num(count_a, clean_lang)} رای)\n\n"
            f"🅱️ <b>{opt_b}</b>\n"
            f"{bar_b} {format_num(pct_b, clean_lang)}% ({format_num(count_b, clean_lang)} رای)\n\n"
            f"👥 مجموع آرا: {format_num(total, clean_lang)}"
        )

    return (
        "⚖️ <b>Would You Rather...</b>\n\n"
        f"🅰️ <b>{opt_a}</b>\n"
        f"{bar_a} {pct_a}% ({count_a} votes)\n\n"
        f"🅱️ <b>{opt_b}</b>\n"
        f"{bar_b} {pct_b}% ({count_b} votes)\n\n"
        f"👥 Total votes: {total}"
    )


def create_riddle_poll(session: Session, chat_id: int, lang: str) -> GroupPoll:
    """Create and persist a riddle challenge in the database."""
    clean_lang = normalize_lang(lang)
    riddle = random.choice(load_riddles())
    answer = str(pick_lang(riddle, clean_lang, prefix="answer"))
    aliases = [str(a) for a in (pick_lang(riddle, clean_lang, prefix="aliases") or [])]
    payload = {
        "question": pick_lang(riddle, clean_lang, prefix="question"),
        "hint": pick_lang(riddle, clean_lang, prefix="hint"),
        "answer": answer,
        "accepted": [answer, *aliases],
        "solved_by": None,
        "revealed": False,
    }
    poll = GroupPoll(
        chat_id=chat_id,
        poll_type="riddle",
        question_key=riddle["id"],
    )
    poll.set_payload(payload)
    session.add(poll)
    session.flush()
    return poll


def format_riddle_text(poll: GroupPoll, lang: str, *, show_hint: bool = False) -> str:
    """Render a riddle card cleanly in FA or EN."""
    clean_lang = normalize_lang(lang)
    payload = poll.get_payload()
    q_text = esc(payload.get("question", ""))
    hint = esc(payload.get("hint", ""))
    answer = esc(payload.get("answer", ""))
    solved_by = payload.get("solved_by")
    revealed = bool(payload.get("revealed"))

    if clean_lang == "fa":
        lines = [
            "🧩 <b>چیستان و معمای گروهی</b>",
            "",
            f"❓ {q_text}",
            "",
            "💬 برای جواب دادن روی همین پیام ریپلای کن! (جایزه اولین جواب درست: +۳۰ سکه 🪙)",
        ]
        if show_hint and hint:
            lines.extend(["", f"💡 <b>راهنمایی:</b> {hint}"])
        if solved_by:
            lines.extend(["", f"🎉 <b>حل شد توسط {esc(solved_by)}!</b> جواب: <b>{answer}</b>"])
        elif revealed:
            lines.extend(["", f"👀 <b>جواب معما:</b> {answer}"])
        return "\n".join(lines)

    lines = [
        "🧩 <b>Group Riddle Challenge</b>",
        "",
        f"❓ {q_text}",
        "",
        "💬 Reply directly to this message with your answer! (First solver wins +30 coins 🪙)",
    ]
    if show_hint and hint:
        lines.extend(["", f"💡 <b>Hint:</b> {hint}"])
    if solved_by:
        lines.extend(["", f"🎉 <b>Solved by {esc(solved_by)}!</b> Answer: <b>{answer}</b>"])
    elif revealed:
        lines.extend(["", f"👀 <b>Answer:</b> {answer}"])
    return "\n".join(lines)


def check_riddle_guess(payload: dict[str, Any], guess_text: str) -> bool:
    """Return True if a reply matches the riddle's answer or accepted aliases."""
    normalized_guess = _normalize_guess(guess_text)
    if not normalized_guess:
        return False
    accepted = {_normalize_guess(str(ans)) for ans in payload.get("accepted", [])}
    return normalized_guess in accepted


def upsert_poll_vote(
    session: Session,
    poll_id: int,
    user_id: int,
    display_name: str,
    choice: str,
) -> list[GroupPollVote]:
    """Insert or update a user's vote on a poll and return all current votes."""
    existing = session.execute(
        select(GroupPollVote).where(
            GroupPollVote.poll_id == poll_id,
            GroupPollVote.user_id == user_id,
        )
    ).scalar_one_or_none()
    if existing is None:
        session.add(
            GroupPollVote(
                poll_id=poll_id,
                user_id=user_id,
                display_name=display_name[:255],
                choice=choice,
            )
        )
    else:
        existing.display_name = display_name[:255]
        existing.choice = choice
    session.flush()
    return list(
        session.execute(select(GroupPollVote).where(GroupPollVote.poll_id == poll_id))
        .scalars()
        .all()
    )


def compute_ship(name_a: str, name_b: str, lang: str, *, date_seed: str | None = None) -> str:
    """Compute a playful deterministic daily compatibility score between two names."""
    clean_lang = normalize_lang(lang)
    seed_day = date_seed or tehran_date_str()
    pair = sorted([name_a.strip().lower(), name_b.strip().lower()])
    digest = hashlib.sha256(f"{seed_day}:{pair[0]}:{pair[1]}".encode()).hexdigest()
    score = int(digest[:8], 16) % 101
    bar = progress_bar(score / 100.0)

    if clean_lang == "fa":
        if score >= 85:
            verdict = "💍 زوج افسانه‌ای! این دوتا مکمل همدیگه‌ان!"
        elif score >= 60:
            verdict = "✨ رفاقت و تفاهم عالی! کلی خاطره خوب با هم می‌سازین."
        elif score >= 35:
            verdict = "🤝 بد نیست، ولی سر پیتزا احتمالاً بحثتون می‌شه!"
        else:
            verdict = "⚡ ترکیب پر از کل‌کل و هیجان! اصلاً کسل‌کننده نیست!"
        return (
            f"💘 <b>سنجش تفاهم</b>\n"
            f"🔹 {esc(name_a)}  ❤️  {esc(name_b)}\n\n"
            f"📊 نتیجه: <b>{format_num(score, clean_lang)}%</b>\n"
            f"{bar}\n\n"
            f"{verdict}"
        )

    if score >= 85:
        verdict = "💍 Legendary match! Unstoppable duo energy!"
    elif score >= 60:
        verdict = "✨ Great chemistry! Guaranteed good vibes together."
    elif score >= 35:
        verdict = "🤝 Solid duo, though you might argue over pizza toppings!"
    else:
        verdict = "⚡ Pure chaotic rivals-to-allies energy — never boring!"
    return (
        f"💘 <b>Compatibility Meter</b>\n"
        f"🔹 {esc(name_a)}  ❤️  {esc(name_b)}\n\n"
        f"📊 Match: <b>{score}%</b>\n"
        f"{bar}\n\n"
        f"{verdict}"
    )


def pick_fun_award(target_mention_html: str, lang: str) -> str:
    """Award a playful random group title to a member."""
    clean_lang = normalize_lang(lang)
    title = random.choice(_AWARDS_FA if clean_lang == "fa" else _AWARDS_EN)
    if clean_lang == "fa":
        return f"🎖 <b>لقب ویژه امروز</b>\n\n{target_mention_html}\nرسماً لقب <b>«{esc(title)}»</b> رو دریافت کرد! 👏"
    return f"🎖 <b>Special Group Award</b>\n\n{target_mention_html}\nhas officially earned: <b>{esc(title)}</b>! 👏"
