"""Unit tests for per-group economy, XP, daily rewards, and leaderboards."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.database import Database
from app.services.economy import (
    adjust_coins,
    claim_daily_reward,
    get_leaderboard,
    get_or_create_group_settings,
    get_or_create_profile,
    level_from_xp,
    record_game_outcome,
    reset_group_scores,
)


def test_group_isolated_profiles_and_daily_cooldown(db: Database) -> None:
    t0 = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)
    with db.session() as session:
        p_g1 = get_or_create_profile(session, -1001, 42, display_name="Ali", starter_coins=200)
        p_g2 = get_or_create_profile(session, -1002, 42, display_name="Ali", starter_coins=200)
        assert p_g1.id != p_g2.id

        claimed, bal, wait = claim_daily_reward(session, p_g1, reward_coins=100, now=t0)
        assert claimed is True
        assert bal == 300
        assert wait is None
        assert p_g2.coins == 200

        # Second claim 2 hours later must be blocked with ~22h remaining
        claimed2, bal2, wait2 = claim_daily_reward(
            session, p_g1, reward_coins=100, now=t0 + timedelta(hours=2)
        )
        assert claimed2 is False
        assert bal2 == 300
        assert wait2 == timedelta(hours=22)

        # Claim after 24 hours succeeds
        claimed3, bal3, _ = claim_daily_reward(
            session, p_g1, reward_coins=100, now=t0 + timedelta(hours=24)
        )
        assert claimed3 is True
        assert bal3 == 400
        session.commit()


def test_adjust_coins_prevents_negative_balance(db: Database) -> None:
    with db.session() as session:
        ok, bal = adjust_coins(session, -100, 1, -250, display_name="Sara", starter_coins=200)
        assert ok is False
        assert bal == 200

        ok2, bal2 = adjust_coins(session, -100, 1, -150, display_name="Sara", starter_coins=200)
        assert ok2 is True
        assert bal2 == 50
        session.commit()


def test_record_game_outcome_streaks_leaderboard_and_reset(db: Database) -> None:
    with db.session() as session:
        participants = [(1, "Ali", "ali"), (2, "Mina", "mina")]
        record_game_outcome(session, -500, participants=participants, winner_ids={1})
        record_game_outcome(session, -500, participants=participants, winner_ids={1})
        record_game_outcome(session, -500, participants=participants, winner_ids={2})

        leaders = get_leaderboard(session, -500, limit=10)
        assert len(leaders) == 2
        assert leaders[0].user_id == 1
        assert leaders[0].games_won == 2
        assert leaders[0].win_streak == 0  # lost 3rd game
        assert leaders[0].best_streak == 2
        assert leaders[0].xp == 35 + 35 + 15
        assert level_from_xp(leaders[0].xp) == 1

        assert leaders[1].user_id == 2
        assert leaders[1].win_streak == 1

        removed = reset_group_scores(session, -500)
        assert removed == 2
        assert get_leaderboard(session, -500) == []

        gs = get_or_create_group_settings(session, -500, title="Fun Group")
        assert gs.language == "fa"
        session.commit()
