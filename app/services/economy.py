"""Per-group player economy, XP levels, daily streaks, badges, shop perks, transfers, and leaderboards."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import GroupSettings, PlayerProfile
from app.utils import ensure_utc, utcnow

DAILY_COOLDOWN = timedelta(hours=24)
DAILY_STREAK_GRACE = timedelta(hours=48)
DAILY_STREAK_BONUS_PER_DAY = 15
DAILY_STREAK_BONUS_CAP_DAYS = 6

MIN_TRANSFER_AMOUNT = 5
MAX_TRANSFER_AMOUNT = 5000


@dataclass(frozen=True, slots=True)
class ShopItem:
    """Purchasable item or perk in a group's virtual coin shop."""

    key: str
    price: int
    kind: Literal["perk", "title"]
    name_fa: str
    name_en: str
    desc_fa: str
    desc_en: str


SHOP_ITEMS: tuple[ShopItem, ...] = (
    ShopItem(
        key="streak_shield",
        price=120,
        kind="perk",
        name_fa="🛡 سپر محافظ رکورد",
        name_en="🛡 Streak Shield",
        desc_fa="یک باخت، رکورد برد متوالی تو رو صفر نمی‌کنه!",
        desc_en="Protects your win streak once when you lose a match!",
    ),
    ShopItem(
        key="luck_charm",
        price=75,
        kind="perk",
        name_fa="🔮 مهره شانس اضافه",
        name_en="🔮 Luck Reroll Charm",
        desc_fa="یک بار شانس امروزت رو در /luck دوباره بسنج!",
        desc_en="Grants 1 reroll token to re-roll your daily /luck score!",
    ),
    ShopItem(
        key="title_strategist",
        price=180,
        kind="title",
        name_fa="🧠 لقب «مغز متفکر»",
        name_en="🧠 Title: Mastermind",
        desc_fa="لقب اختصاصی روی پروفایل تو در گروه",
        desc_en="Custom badge title displayed on your group profile",
    ),
    ShopItem(
        key="title_phantom",
        price=220,
        kind="title",
        name_fa="🕵️ لقب «سایه مرموز»",
        name_en="🕵️ Title: Phantom Spy",
        desc_fa="لقب اختصاصی ویژه حرفه‌ای‌های بازی جاسوس",
        desc_en="Signature title for undercover Spyfall pros",
    ),
    ShopItem(
        key="title_royalty",
        price=350,
        kind="title",
        name_fa="👑 لقب «سلطان گروه»",
        name_en="👑 Title: Group Royalty",
        desc_fa="لقب طلایی برای برترین‌های جدول",
        desc_en="Golden crown title for true group legends",
    ),
)

SHOP_ITEM_MAP: dict[str, ShopItem] = {item.key: item for item in SHOP_ITEMS}

BADGE_LABELS: dict[str, tuple[str, str]] = {
    "first_win": ("🥇 اولین پیروزی", "🥇 First Victory"),
    "streak_3": ("🔥 ۳ برد پیاپی", "🔥 3-Win Streak"),
    "streak_5": ("⚡ ۵ برد پیاپی", "⚡ 5-Win Streak"),
    "veteran_10": ("🎮 ۱۰ بازی کامل", "🎮 10 Matches Played"),
    "rich_1000": ("💰 کلکسیونر ۱۰۰۰ سکه", "💰 1,000+ Coin Hoarder"),
    "riddle_3": ("🧩 معماشناس حرفه‌ای", "🧩 Riddle Solver"),
    "daily_5": ("📅 وفادار ۵ روزه", "📅 5-Day Daily Streak"),
    "title_strategist": ("🧠 مغز متفکر", "🧠 Mastermind"),
    "title_phantom": ("🕵️ سایه مرموز", "🕵️ Phantom Spy"),
    "title_royalty": ("👑 سلطان گروه", "👑 Group Royalty"),
}

_RANK_TIERS: tuple[tuple[int, str, str], ...] = (
    (12, "👑 افسانه‌ای", "👑 Legend"),
    (8, "⚔️ استاد بازی", "⚔️ Grandmaster"),
    (5, "🎯 استراتژیست", "🎯 Tactician"),
    (3, "⚡ چالش‌گر", "⚡ Challenger"),
    (1, "🌱 تازه‌کار", "🌱 Rookie"),
)


def level_from_xp(xp: int) -> int:
    """Compute player level from XP (100 XP per level)."""
    return 1 + max(0, xp) // 100


def xp_progress(xp: int) -> tuple[int, int]:
    """Return (current_level_xp, xp_needed_per_level)."""
    clean = max(0, xp)
    return clean % 100, 100


def rank_title(xp: int, lang: str = "fa") -> str:
    """Return localized rank title based on player level."""
    lvl = level_from_xp(xp)
    for min_lvl, label_fa, label_en in _RANK_TIERS:
        if lvl >= min_lvl:
            return label_fa if lang == "fa" else label_en
    return _RANK_TIERS[-1][1] if lang == "fa" else _RANK_TIERS[-1][2]


def format_badge_label(badge_key: str, lang: str = "fa") -> str:
    """Return human-readable label for an achievement or shop title key."""
    pair = BADGE_LABELS.get(badge_key)
    if pair is None:
        return badge_key
    return pair[0] if lang == "fa" else pair[1]


def evaluate_badges(profile: PlayerProfile) -> list[str]:
    """Unlock milestone badges earned by current stats and return newly unlocked keys."""
    newly_unlocked: list[str] = []
    checks = (
        ("first_win", profile.games_won >= 1),
        ("streak_3", profile.best_streak >= 3),
        ("streak_5", profile.best_streak >= 5),
        ("veteran_10", profile.games_played >= 10),
        ("rich_1000", profile.coins >= 1000),
        ("riddle_3", profile.riddles_solved >= 3),
        ("daily_5", profile.daily_streak >= 5),
    )
    for key, condition in checks:
        if condition and profile.add_badge(key):
            newly_unlocked.append(key)
    return newly_unlocked


def get_or_create_group_settings(
    session: Session,
    chat_id: int,
    *,
    title: str = "",
    default_language: str = "fa",
) -> GroupSettings:
    """Fetch existing GroupSettings row or create one with defaults."""
    settings_row = session.get(GroupSettings, chat_id)
    if settings_row is None:
        settings_row = GroupSettings(
            chat_id=chat_id,
            title=title[:255],
            language=default_language if default_language in ("fa", "en") else "fa",
        )
        session.add(settings_row)
        session.flush()
    elif title and settings_row.title != title[:255]:
        settings_row.title = title[:255]
    return settings_row


def get_or_create_profile(
    session: Session,
    chat_id: int,
    user_id: int,
    *,
    display_name: str = "Player",
    username: str | None = None,
    starter_coins: int = 200,
) -> PlayerProfile:
    """Fetch or create a player's per-group profile, refreshing name/username."""
    stmt = select(PlayerProfile).where(
        PlayerProfile.chat_id == chat_id,
        PlayerProfile.user_id == user_id,
    )
    profile = session.execute(stmt).scalar_one_or_none()
    clean_name = (display_name or "Player")[:255]
    clean_user = username[:128] if username else None

    if profile is None:
        profile = PlayerProfile(
            chat_id=chat_id,
            user_id=user_id,
            display_name=clean_name,
            username=clean_user,
            coins=starter_coins,
        )
        session.add(profile)
        session.flush()
    else:
        if clean_name and profile.display_name != clean_name:
            profile.display_name = clean_name
        if clean_user != profile.username:
            profile.username = clean_user
    return profile


def claim_daily_reward(
    session: Session,
    profile: PlayerProfile,
    *,
    reward_coins: int = 100,
    streak_bonus_per_day: int = 0,
    now: datetime | None = None,
) -> tuple[bool, int, timedelta | None]:
    """Attempt to claim the 24-hour daily coin reward.

    Returns (claimed, new_balance, remaining_wait_if_already_claimed).
    """
    current = ensure_utc(now) or utcnow()
    last_claim = ensure_utc(profile.last_daily_at)
    if last_claim is not None:
        elapsed = current - last_claim
        if elapsed < DAILY_COOLDOWN:
            return False, profile.coins, DAILY_COOLDOWN - elapsed
        if elapsed <= DAILY_STREAK_GRACE:
            profile.daily_streak = (profile.daily_streak or 0) + 1
        else:
            profile.daily_streak = 1
    else:
        profile.daily_streak = 1

    bonus_days = min(max(0, profile.daily_streak - 1), DAILY_STREAK_BONUS_CAP_DAYS)
    total_coins = reward_coins + bonus_days * max(0, streak_bonus_per_day)

    profile.coins += total_coins
    profile.total_coins_won += total_coins
    profile.xp += 10 + bonus_days * 2
    profile.last_daily_at = current
    evaluate_badges(profile)
    session.flush()
    return True, profile.coins, None


def adjust_coins(
    session: Session,
    chat_id: int,
    user_id: int,
    delta: int,
    *,
    display_name: str = "Player",
    username: str | None = None,
    starter_coins: int = 200,
) -> tuple[bool, int]:
    """Safely add or deduct coins; fails atomically if deduction would go negative."""
    profile = get_or_create_profile(
        session,
        chat_id,
        user_id,
        display_name=display_name,
        username=username,
        starter_coins=starter_coins,
    )
    if profile.coins + delta < 0:
        return False, profile.coins
    profile.coins += delta
    if delta > 0:
        profile.total_coins_won += delta
    evaluate_badges(profile)
    session.flush()
    return True, profile.coins


def transfer_coins(
    session: Session,
    chat_id: int,
    *,
    sender_id: int,
    sender_name: str,
    sender_username: str | None,
    receiver_id: int,
    receiver_name: str,
    receiver_username: str | None,
    amount: int,
    starter_coins: int = 200,
) -> tuple[str, int, int]:
    """Transfer coins between two members in the same group.

    Returns (status_code, sender_balance, receiver_balance).
    status_code is one of: 'ok', 'self', 'invalid_amount', 'insufficient'.
    """
    if sender_id == receiver_id:
        sender = get_or_create_profile(
            session,
            chat_id,
            sender_id,
            display_name=sender_name,
            username=sender_username,
            starter_coins=starter_coins,
        )
        return "self", sender.coins, sender.coins

    if amount < MIN_TRANSFER_AMOUNT or amount > MAX_TRANSFER_AMOUNT:
        sender = get_or_create_profile(
            session,
            chat_id,
            sender_id,
            display_name=sender_name,
            username=sender_username,
            starter_coins=starter_coins,
        )
        return "invalid_amount", sender.coins, 0

    sender = get_or_create_profile(
        session,
        chat_id,
        sender_id,
        display_name=sender_name,
        username=sender_username,
        starter_coins=starter_coins,
    )
    receiver = get_or_create_profile(
        session,
        chat_id,
        receiver_id,
        display_name=receiver_name,
        username=receiver_username,
        starter_coins=starter_coins,
    )
    if sender.coins < amount:
        return "insufficient", sender.coins, receiver.coins

    sender.coins -= amount
    receiver.coins += amount
    evaluate_badges(receiver)
    session.flush()
    return "ok", sender.coins, receiver.coins


def purchase_shop_item(
    session: Session,
    profile: PlayerProfile,
    item_key: str,
) -> tuple[str, ShopItem | None]:
    """Purchase or equip a shop item using virtual coins.

    Returns (status, item) where status is one of:
    'unknown', 'already_has', 'equipped', 'insufficient', 'purchased'.
    """
    item = SHOP_ITEM_MAP.get(item_key)
    if item is None:
        return "unknown", None

    if item.kind == "title":
        owned = item.key in profile.get_badges()
        if owned:
            profile.equipped_title = item.key
            session.flush()
            return "equipped", item
        if profile.coins < item.price:
            return "insufficient", item
        profile.coins -= item.price
        profile.add_badge(item.key)
        profile.equipped_title = item.key
        session.flush()
        return "purchased", item

    if item.key == "streak_shield":
        if profile.streak_shield:
            return "already_has", item
        if profile.coins < item.price:
            return "insufficient", item
        profile.coins -= item.price
        profile.streak_shield = True
        session.flush()
        return "purchased", item

    if item.key == "luck_charm":
        if profile.coins < item.price:
            return "insufficient", item
        profile.coins -= item.price
        profile.luck_reroll_tokens += 1
        session.flush()
        return "purchased", item

    return "unknown", None


def record_riddle_solve(
    session: Session,
    chat_id: int,
    user_id: int,
    *,
    display_name: str,
    username: str | None,
    coins_prize: int = 30,
    xp_prize: int = 15,
    starter_coins: int = 200,
) -> PlayerProfile:
    """Award coins, XP, and riddle-solve credit to the solver."""
    profile = get_or_create_profile(
        session,
        chat_id,
        user_id,
        display_name=display_name,
        username=username,
        starter_coins=starter_coins,
    )
    profile.coins += coins_prize
    profile.total_coins_won += coins_prize
    profile.xp += xp_prize
    profile.riddles_solved += 1
    evaluate_badges(profile)
    session.flush()
    return profile


def record_game_outcome(
    session: Session,
    chat_id: int,
    *,
    participants: list[tuple[int, str, str | None]],
    winner_ids: set[int],
    custom_coin_deltas: dict[int, int] | None = None,
    xp_winner: int = 35,
    xp_participant: int = 15,
    coins_winner: int = 60,
    coins_participant: int = 15,
    starter_coins: int = 200,
) -> None:
    """Update played/won/streak/XP/coins/badges for every participant after a game ends."""
    seen: set[int] = set()
    for user_id, display_name, username in participants:
        if user_id <= 0 or user_id in seen:
            continue
        seen.add(user_id)

        profile = get_or_create_profile(
            session,
            chat_id,
            user_id,
            display_name=display_name,
            username=username,
            starter_coins=starter_coins,
        )
        is_winner = user_id in winner_ids
        profile.games_played += 1
        if is_winner:
            profile.games_won += 1
            profile.win_streak += 1
            profile.best_streak = max(profile.best_streak, profile.win_streak)
            profile.xp += xp_winner
            coin_delta = (
                custom_coin_deltas[user_id]
                if custom_coin_deltas and user_id in custom_coin_deltas
                else coins_winner
            )
        else:
            if winner_ids:
                # Only reset win_streak on an actual defeat (not a pure draw/coop loss without winners)
                if profile.streak_shield and profile.win_streak > 0:
                    profile.streak_shield = False
                else:
                    profile.win_streak = 0
            profile.xp += xp_participant
            coin_delta = (
                custom_coin_deltas[user_id]
                if custom_coin_deltas and user_id in custom_coin_deltas
                else coins_participant
            )

        profile.coins = max(0, profile.coins + coin_delta)
        if coin_delta > 0:
            profile.total_coins_won += coin_delta
        evaluate_badges(profile)

    session.flush()


def get_leaderboard(
    session: Session,
    chat_id: int,
    *,
    sort_by: Literal["xp", "coins", "streak", "wins"] = "xp",
    limit: int = 10,
) -> list[PlayerProfile]:
    """Return top players in a group sorted by XP, coins, best streak, or total wins."""
    if sort_by == "coins":
        order_cols = (PlayerProfile.coins.desc(), PlayerProfile.xp.desc())
    elif sort_by == "streak":
        order_cols = (PlayerProfile.best_streak.desc(), PlayerProfile.games_won.desc(), PlayerProfile.xp.desc())
    elif sort_by == "wins":
        order_cols = (PlayerProfile.games_won.desc(), PlayerProfile.xp.desc(), PlayerProfile.coins.desc())
    else:
        order_cols = (PlayerProfile.xp.desc(), PlayerProfile.games_won.desc(), PlayerProfile.coins.desc())

    stmt = (
        select(PlayerProfile)
        .where(PlayerProfile.chat_id == chat_id)
        .order_by(*order_cols)
        .limit(max(1, min(limit, 25)))
    )
    return list(session.execute(stmt).scalars().all())


def reset_group_scores(session: Session, chat_id: int) -> int:
    """Delete all player profiles in a group and return removed count."""
    result = session.execute(delete(PlayerProfile).where(PlayerProfile.chat_id == chat_id))
    session.flush()
    return int(result.rowcount or 0)
