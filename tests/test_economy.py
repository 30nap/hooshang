"""Unit tests for per-group economy, daily streaks, transfers, shop perks, badges, migrations, and leaderboards."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import create_engine, inspect, text

from app.database import Database
from app.services.economy import (
    adjust_coins,
    claim_daily_reward,
    get_leaderboard,
    get_or_create_group_settings,
    get_or_create_profile,
    level_from_xp,
    purchase_shop_item,
    rank_title,
    record_game_outcome,
    reset_group_scores,
    transfer_coins,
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
        assert p_g1.daily_streak == 1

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
        assert p_g1.daily_streak == 2

        # Claim on day 3 with streak bonus enabled adds +30 bonus (2 streak bonus days * 15)
        claimed4, bal4, _ = claim_daily_reward(
            session,
            p_g1,
            reward_coins=100,
            streak_bonus_per_day=15,
            now=t0 + timedelta(hours=48),
        )
        assert claimed4 is True
        assert p_g1.daily_streak == 3
        assert bal4 == 530

        # Claim after >48h gap resets daily_streak to 1
        claimed5, _, _ = claim_daily_reward(
            session,
            p_g1,
            reward_coins=100,
            streak_bonus_per_day=15,
            now=t0 + timedelta(hours=110),
        )
        assert claimed5 is True
        assert p_g1.daily_streak == 1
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
        assert "first_win" in leaders[0].get_badges()

        assert leaders[1].user_id == 2
        assert leaders[1].win_streak == 1

        # Tabbed leaderboards work cleanly
        by_coins = get_leaderboard(session, -500, sort_by="coins")
        by_streak = get_leaderboard(session, -500, sort_by="streak")
        by_wins = get_leaderboard(session, -500, sort_by="wins")
        assert len(by_coins) == 2
        assert by_streak[0].user_id == 1
        assert by_wins[0].user_id == 1

        removed = reset_group_scores(session, -500)
        assert removed == 2
        assert get_leaderboard(session, -500) == []

        gs = get_or_create_group_settings(session, -500, title="Fun Group")
        assert gs.language == "fa"
        session.commit()


def test_transfer_coins_and_shop_perks(db: Database) -> None:
    with db.session() as session:
        st_self, _, _ = transfer_coins(
            session, -900,
            sender_id=1, sender_name="A", sender_username=None,
            receiver_id=1, receiver_name="A", receiver_username=None,
            amount=50,
        )
        assert st_self == "self"

        st_bad, _, _ = transfer_coins(
            session, -900,
            sender_id=1, sender_name="A", sender_username=None,
            receiver_id=2, receiver_name="B", receiver_username=None,
            amount=1,
        )
        assert st_bad == "invalid_amount"

        st_ins, _, _ = transfer_coins(
            session, -900,
            sender_id=1, sender_name="A", sender_username=None,
            receiver_id=2, receiver_name="B", receiver_username=None,
            amount=500, starter_coins=200,
        )
        assert st_ins == "insufficient"

        st_ok, s_bal, r_bal = transfer_coins(
            session, -900,
            sender_id=1, sender_name="A", sender_username=None,
            receiver_id=2, receiver_name="B", receiver_username=None,
            amount=80, starter_coins=200,
        )
        assert st_ok == "ok"
        assert s_bal == 120
        assert r_bal == 280

        # Shop: buy streak_shield (120 coins) for user 1 & test protection on loss
        p1 = get_or_create_profile(session, -900, 1, display_name="A")
        p1.win_streak = 3
        p1.best_streak = 3
        status, _ = purchase_shop_item(session, p1, "streak_shield")
        assert status == "purchased"
        assert p1.streak_shield is True
        assert p1.coins == 0

        # Buying again when already active returns already_has
        status_dup, _ = purchase_shop_item(session, p1, "streak_shield")
        assert status_dup == "already_has"

        # Loss consumes streak shield instead of resetting win_streak
        record_game_outcome(session, -900, participants=[(1, "A", None), (2, "B", None)], winner_ids={2})
        assert p1.streak_shield is False
        assert p1.win_streak == 3

        # User 2 buys a title and equips it, plus luck charm
        p2 = get_or_create_profile(session, -900, 2, display_name="B")
        st_title, _ = purchase_shop_item(session, p2, "title_strategist")
        assert st_title == "purchased"
        assert p2.equipped_title == "title_strategist"
        st_luck, _ = purchase_shop_item(session, p2, "luck_charm")
        assert st_luck == "purchased"
        assert p2.luck_reroll_tokens == 1
        assert rank_title(0, "en")
        assert rank_title(1200, "fa")
        session.commit()


def test_sqlite_legacy_schema_auto_migrates_new_columns(tmp_path: Path) -> None:
    db_file = tmp_path / "legacy.db"
    db_url = f"sqlite:///{db_file}"
    raw_engine = create_engine(db_url)
    with raw_engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE group_settings (
                    chat_id BIGINT PRIMARY KEY,
                    title VARCHAR(255) NOT NULL DEFAULT '',
                    language VARCHAR(8) NOT NULL DEFAULT 'fa',
                    games_enabled BOOLEAN NOT NULL DEFAULT 1,
                    fun_enabled BOOLEAN NOT NULL DEFAULT 1,
                    ai_enabled BOOLEAN NOT NULL DEFAULT 1,
                    created_at DATETIME NOT NULL,
                    updated_at DATETIME NOT NULL
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE player_profiles (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id BIGINT NOT NULL,
                    user_id BIGINT NOT NULL,
                    display_name VARCHAR(255) NOT NULL DEFAULT 'Player',
                    username VARCHAR(128),
                    coins INTEGER NOT NULL DEFAULT 200,
                    xp INTEGER NOT NULL DEFAULT 0,
                    games_played INTEGER NOT NULL DEFAULT 0,
                    games_won INTEGER NOT NULL DEFAULT 0,
                    win_streak INTEGER NOT NULL DEFAULT 0,
                    best_streak INTEGER NOT NULL DEFAULT 0,
                    last_daily_at DATETIME,
                    last_luck_date VARCHAR(16),
                    last_luck_value INTEGER,
                    created_at DATETIME NOT NULL,
                    updated_at DATETIME NOT NULL
                )
                """
            )
        )
    raw_engine.dispose()

    migrated = Database(db_url)
    migrated.init_db()
    inspector = inspect(migrated.engine)
    gs_cols = {c["name"] for c in inspector.get_columns("group_settings")}
    pp_cols = {c["name"] for c in inspector.get_columns("player_profiles")}
    assert "turn_timeout_seconds" in gs_cols
    assert {"daily_streak", "riddles_solved", "badges_json", "equipped_title", "streak_shield"} <= pp_cols
    migrated.close()
