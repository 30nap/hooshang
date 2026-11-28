"""Unit and state-machine tests for all 6 multiplayer group game engines."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.config import Settings
from app.database import Database
from app.games import build_game_registry
from app.models import GameSession, PlayerProfile
from app.services.economy import get_or_create_profile


def _new_session(db: Database, settings: Settings, game_type: str, creator_id: int = 1, args: str = "") -> GameSession:
    registry = build_game_registry()
    engine = registry.get(game_type)
    assert engine is not None
    with db.session() as session:
        status, state, exp = engine.create_initial_state(
            session, -100, creator_id, f"U{creator_id}", None, "fa", settings, args=args
        )
        gs = GameSession(
            chat_id=-100,
            game_type=game_type,
            status=status,
            creator_id=creator_id,
            expires_at=exp,
        )
        gs.set_state(state)
        session.add(gs)
        session.commit()
        return gs


def test_tictactoe_win_and_timeout_forfeit(db: Database, settings: Settings) -> None:
    registry = build_game_registry()
    ttt = registry.get("ttt")
    assert ttt is not None
    gs = _new_session(db, settings, "ttt", creator_id=1)

    with db.session() as session:
        db_gs = session.get(GameSession, gs.id)
        assert db_gs is not None
        state = db_gs.get_state()
        # Player 2 joins
        ttt.handle_action(
            session, db_gs, state,
            user_id=2, display_name="U2", username=None, is_admin=False,
            action="join", param=None, lang="fa", settings=settings,
        )
        assert db_gs.status == "active"

        first = int(state["turn_uid"])
        second = 2 if first == 1 else 1
        # Force deterministic win for `first`: cells 0, 1, 2 while `second` plays 3, 4
        moves = [(first, 0), (second, 3), (first, 1), (second, 4), (first, 2)]
        for uid, cell in moves:
            res = ttt.handle_action(
                session, db_gs, state,
                user_id=uid, display_name=f"U{uid}", username=None, is_admin=False,
                action="move", param=str(cell), lang="fa", settings=settings,
            )
            assert res.edit_message is True
        assert db_gs.status == "finished"
        assert state["winner_uid"] == first
        db_gs.set_state(state)
        session.commit()

    # Check timeout forfeit path on a fresh match
    gs2 = _new_session(db, settings, "ttt", creator_id=10)
    with db.session() as session:
        db_gs2 = session.get(GameSession, gs2.id)
        assert db_gs2 is not None
        state2 = db_gs2.get_state()
        ttt.handle_action(
            session, db_gs2, state2,
            user_id=20, display_name="U20", username=None, is_admin=False,
            action="join", param=None, lang="fa", settings=settings,
        )
        waiting_player = 20 if int(state2["turn_uid"]) == 10 else 10
        # Before deadline passes -> rejected
        early = ttt.handle_action(
            session, db_gs2, state2,
            user_id=waiting_player, display_name="W", username=None, is_admin=False,
            action="timeout", param=None, lang="fa", settings=settings,
        )
        assert early.edit_message is False

        # Past deadline -> waiting player wins
        state2["turn_deadline"] = (datetime.now(UTC) - timedelta(seconds=5)).isoformat()
        late = ttt.handle_action(
            session, db_gs2, state2,
            user_id=waiting_player, display_name="W", username=None, is_admin=False,
            action="timeout", param=None, lang="fa", settings=settings,
        )
        assert late.edit_message is True
        assert db_gs2.status == "finished"
        assert state2["winner_uid"] == waiting_player
        session.commit()


def test_rps_hidden_picks_and_best_of_three(db: Database, settings: Settings) -> None:
    registry = build_game_registry()
    rps = registry.get("rps")
    assert rps is not None
    gs = _new_session(db, settings, "rps", creator_id=1)

    with db.session() as session:
        db_gs = session.get(GameSession, gs.id)
        assert db_gs is not None
        state = db_gs.get_state()
        rps.handle_action(
            session, db_gs, state,
            user_id=2, display_name="U2", username=None, is_admin=False,
            action="join", param=None, lang="en", settings=settings,
        )
        # Round 1: P1 rock beats P2 scissors
        r1 = rps.handle_action(
            session, db_gs, state,
            user_id=1, display_name="U1", username=None, is_admin=False,
            action="pick", param="rock", lang="en", settings=settings,
        )
        assert "1" not in (r1.alert_text or "")
        rendered_mid, _ = rps.render(db_gs, state, "en")
        assert "U1 ✅" in rendered_mid
        assert "U2 ⏳" in rendered_mid
        assert "rock" not in rendered_mid.lower()
        assert "scissors" not in rendered_mid.lower()

        rps.handle_action(
            session, db_gs, state,
            user_id=2, display_name="U2", username=None, is_admin=False,
            action="pick", param="scissors", lang="en", settings=settings,
        )
        assert state["scores"]["1"] == 1
        assert db_gs.status == "active"

        # Round 2: P1 paper beats P2 rock -> P1 wins 2-0
        rps.handle_action(
            session, db_gs, state,
            user_id=1, display_name="U1", username=None, is_admin=False,
            action="pick", param="paper", lang="en", settings=settings,
        )
        rps.handle_action(
            session, db_gs, state,
            user_id=2, display_name="U2", username=None, is_admin=False,
            action="pick", param="rock", lang="en", settings=settings,
        )
        assert db_gs.status == "finished"
        assert state["winner_uid"] == 1
        session.commit()


def test_spyfall_flow_role_popup_and_voting(db: Database, settings: Settings) -> None:
    registry = build_game_registry()
    spy = registry.get("spy")
    assert spy is not None
    gs = _new_session(db, settings, "spy", creator_id=1)

    with db.session() as session:
        db_gs = session.get(GameSession, gs.id)
        assert db_gs is not None
        state = db_gs.get_state()

        # Cannot start with < 3 players
        too_few = spy.handle_action(
            session, db_gs, state,
            user_id=1, display_name="U1", username=None, is_admin=False,
            action="start", param=None, lang="fa", settings=settings,
        )
        assert too_few.edit_message is False

        for uid in (2, 3, 4):
            spy.handle_action(
                session, db_gs, state,
                user_id=uid, display_name=f"U{uid}", username=None, is_admin=False,
                action="toggle", param=None, lang="fa", settings=settings,
            )
        spy.handle_action(
            session, db_gs, state,
            user_id=1, display_name="U1", username=None, is_admin=False,
            action="start", param=None, lang="fa", settings=settings,
        )
        assert db_gs.status == "active"
        assert len(state["spy_ids"]) == 1
        spy_uid = state["spy_ids"][0]
        citizen_uid = next(u for u in (1, 2, 3, 4) if u != spy_uid)

        # Private popup check
        spy_popup = spy.handle_action(
            session, db_gs, state,
            user_id=spy_uid, display_name="Spy", username=None, is_admin=False,
            action="role", param=None, lang="en", settings=settings,
        )
        assert spy_popup.show_alert is True
        assert "SPY" in (spy_popup.alert_text or "")

        cit_popup = spy.handle_action(
            session, db_gs, state,
            user_id=citizen_uid, display_name="Cit", username=None, is_admin=False,
            action="role", param=None, lang="en", settings=settings,
        )
        assert cit_popup.show_alert is True
        assert "Location:" in (cit_popup.alert_text or "")

        # Everyone votes out the spy
        spy.handle_action(
            session, db_gs, state,
            user_id=1, display_name="U1", username=None, is_admin=False,
            action="start_vote", param=None, lang="en", settings=settings,
        )
        for voter in (1, 2, 3, 4):
            spy.handle_action(
                session, db_gs, state,
                user_id=voter, display_name=f"U{voter}", username=None, is_admin=False,
                action="vote", param=str(spy_uid), lang="en", settings=settings,
            )
        assert db_gs.status == "finished"
        assert state["winner_side"] == "citizens"
        session.commit()


def test_quiz_race_open_join_and_podium(db: Database, settings: Settings) -> None:
    registry = build_game_registry()
    quiz = registry.get("quiz")
    assert quiz is not None
    gs = _new_session(db, settings, "quiz", creator_id=1)

    with db.session() as session:
        db_gs = session.get(GameSession, gs.id)
        assert db_gs is not None
        state = db_gs.get_state()
        quiz.handle_action(
            session, db_gs, state,
            user_id=1, display_name="U1", username=None, is_admin=False,
            action="start", param=None, lang="en", settings=settings,
        )
        assert db_gs.status == "active"

        for r in range(len(state["questions"])):
            ans = int(state["questions"][r]["answer"])
            # User 2 jumps in without joining lobby first and answers first -> 20 pts
            res2 = quiz.handle_action(
                session, db_gs, state,
                user_id=2, display_name="U2", username=None, is_admin=False,
                action="ans", param=str(ans), lang="en", settings=settings,
            )
            assert "+20" in (res2.alert_text or "")
            # User 1 answers second -> 12 pts
            res1 = quiz.handle_action(
                session, db_gs, state,
                user_id=1, display_name="U1", username=None, is_admin=False,
                action="ans", param=str(ans), lang="en", settings=settings,
            )
            assert "+12" in (res1.alert_text or "")
            # Advance
            quiz.handle_action(
                session, db_gs, state,
                user_id=1, display_name="U1", username=None, is_admin=False,
                action="next", param=None, lang="en", settings=settings,
            )

        assert db_gs.status == "finished"
        assert state["scores"]["2"] == 100
        assert state["scores"]["1"] == 60
        session.commit()


def test_word_guess_reply_solve_and_losses(db: Database, settings: Settings) -> None:
    registry = build_game_registry()
    word_game = registry.get("word")
    assert word_game is not None
    gs = _new_session(db, settings, "word", creator_id=1)

    with db.session() as session:
        db_gs = session.get(GameSession, gs.id)
        assert db_gs is not None
        state = db_gs.get_state()
        secret = state["word"]
        hint_res = word_game.handle_action(
            session, db_gs, state,
            user_id=2, display_name="U2", username=None, is_admin=False,
            action="hint", param=None, lang="fa", settings=settings,
        )
        assert hint_res.edit_message is True
        assert state["hint_shown"] is True

        solve_res = word_game.handle_reply(
            session, db_gs, state,
            user_id=2, display_name="U2", username=None,
            text=secret, lang="fa", settings=settings,
        )
        assert solve_res is not None
        assert db_gs.status == "finished"
        assert state["solved_by"] == 2
        session.commit()


def test_dice_battle_coins_pot_and_refund_on_cancel(db: Database, settings: Settings) -> None:
    registry = build_game_registry()
    dice = registry.get("dice")
    assert dice is not None

    # Bet exceeding starter coins (200) fails cleanly
    with pytest.raises(ValueError):
        _new_session(db, settings, "dice", creator_id=1, args="500")

    gs = _new_session(db, settings, "dice", creator_id=1, args="50")
    with db.session() as session:
        db_gs = session.get(GameSession, gs.id)
        assert db_gs is not None
        state = db_gs.get_state()
        p1 = get_or_create_profile(session, -100, 1, starter_coins=200)
        assert p1.coins == 150

        # P2 rolls 50 coins
        dice.handle_action(
            session, db_gs, state,
            user_id=2, display_name="U2", username=None, is_admin=False,
            action="roll", param=None, lang="en", settings=settings,
        )
        assert state["pot"] == 100

        # Cancel refunds both players to 200
        dice.on_cancel(session, db_gs, state, settings)
        session.commit()

        p1_after = session.query(PlayerProfile).filter_by(chat_id=-100, user_id=1).one()
        p2_after = session.query(PlayerProfile).filter_by(chat_id=-100, user_id=2).one()
        assert p1_after.coins == 200
        assert p2_after.coins == 200
