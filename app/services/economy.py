"""Per-group player economy, XP levels, daily bonuses, and leaderboards."""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import GroupSettings, PlayerProfile
from app.utils import ensure_utc, utcnow

DAILY_COOLDOWN = timedelta(hours=24)


def level_from_xp(xp: int) -> int:
    """Compute player level from XP (100 XP per level)."""
    return 1 + max(0, xp) // 100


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

    profile.coins += reward_coins
    profile.xp += 10
    profile.last_daily_at = current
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
    session.flush()
    return True, profile.coins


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
    """Update played/won/streak/XP/coins for every participant after a game ends."""
    seen: set[int] = set()
    for user_id, display_name, username in participants:
        if user_id in seen:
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
            profile.win_streak = 0
            profile.xp += xp_participant
            coin_delta = (
                custom_coin_deltas[user_id]
                if custom_coin_deltas and user_id in custom_coin_deltas
                else coins_participant
            )

        profile.coins = max(0, profile.coins + coin_delta)

    session.flush()


def get_leaderboard(session: Session, chat_id: int, *, limit: int = 10) -> list[PlayerProfile]:
    """Return top players in a group ordered by XP, wins, and coins."""
    stmt = (
        select(PlayerProfile)
        .where(PlayerProfile.chat_id == chat_id)
        .order_by(
            PlayerProfile.xp.desc(),
            PlayerProfile.games_won.desc(),
            PlayerProfile.coins.desc(),
        )
        .limit(max(1, min(limit, 25)))
    )
    return list(session.execute(stmt).scalars().all())


def reset_group_scores(session: Session, chat_id: int) -> int:
    """Delete all player profiles in a group and return removed count."""
    result = session.execute(delete(PlayerProfile).where(PlayerProfile.chat_id == chat_id))
    session.flush()
    return int(result.rowcount or 0)
