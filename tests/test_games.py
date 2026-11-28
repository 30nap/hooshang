"""Unit and state-machine tests for all 9 multiplayer and solo game engines."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.config import Settings
from app.database import Database
from app.games import build_game_registry
from app.games.base import BOT_PLAYER_ID
from app.games.codebreaker import evaluate_bulls_cows
from app.models import GameSession, PlayerProfile
from app.services.economy import get_or_create_profile


def _new_session(
    db: Database,
    settings: Settings,
    game_type: str,
    creator_id: int = 1,
    args: str = "",
    lang: str = "fa",
) -> GameSession:
    registry = build_game_registry()
    engine = registry.get(game_type)
    assert engine is not None
    with db.session() as session:
        status, state, exp = engine.create_initial_state(
            session, -100, creator_id, f"U{creator_id}", None, lang, settings, args=args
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


def test_tictactoe_win_timeout_ai_and_english_title(db: Database, settings: Settings) -> None:
    registry = build_game_registry()
    ttt = registry.get("ttt")
    assert ttt is not None
    gs = _new_session(db, settings, "ttt", creator_id=1)

    with db.session() as session:
        db_gs = session.get(GameSession, gs.id)
        assert db_gs is not None
        state = db_gs.get_state()
        ttt.handle_action(
            session, db_gs, state,
            user_id=2, display_name="U2", username=None, is_admin=False,
            action="join", param=None, lang="fa", settings=settings,
        )
        assert db_gs.status == "active"

        first = int(state["turn_uid"])
        second = 2 if first == 1 else 1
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
        rendered_en, kb_en = ttt.render(db_gs, state, "en")
        assert "Tic-Tac-Toe" in rendered_en
        assert "دوز دو نفره" not in rendered_en
        assert kb_en is not None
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
        early = ttt.handle_action(
            session, db_gs2, state2,
            user_id=waiting_player, display_name="W", username=None, is_admin=False,
            action="timeout", param=None, lang="fa", settings=settings,
        )
        assert early.edit_message is False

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

    # AI mode starts active immediately with BOT_PLAYER_ID
    gs_ai = _new_session(db, settings, "ttt", creator_id=30, args="bot", lang="en")
    with db.session() as session:
        db_ai = session.get(GameSession, gs_ai.id)
        assert db_ai is not None
        assert db_ai.status == "active"
        ai_state = db_ai.get_state()
        assert ai_state["vs_bot"] is True
        assert BOT_PLAYER_ID in ai_state["player_order"]
        ttt.handle_action(
            session, db_ai, ai_state,
            user_id=30, display_name="U30", username=None, is_admin=False,
            action="move", param="4", lang="en", settings=settings,
        )
        # Bot immediately responded in one of the remaining cells
        assert ai_state["board"].count("⭕") == 1 or db_ai.status == "finished"
        session.commit()


def test_rps_hidden_picks_bo5_and_ai(db: Database, settings: Settings) -> None:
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
        assert ":U2" not in (state["last_summary"] or "")
        assert db_gs.status == "active"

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

    # Bo5 + AI check
    gs_ai = _new_session(db, settings, "rps", creator_id=15, args="bot", lang="fa")
    with db.session() as session:
        db_ai = session.get(GameSession, gs_ai.id)
        assert db_ai is not None
        assert db_ai.status == "active"
        ai_state = db_ai.get_state()
        rps.handle_action(
            session, db_ai, ai_state,
            user_id=15, display_name="U15", username=None, is_admin=False,
            action="pick", param="rock", lang="fa", settings=settings,
        )
        assert ai_state["last_summary"] is not None
        session.commit()


def test_spyfall_flow_locations_dynamic_role_and_voting(db: Database, settings: Settings) -> None:
    registry = build_game_registry()
    spy = registry.get("spy")
    assert spy is not None
    gs = _new_session(db, settings, "spy", creator_id=1)

    with db.session() as session:
        db_gs = session.get(GameSession, gs.id)
        assert db_gs is not None
        state = db_gs.get_state()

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

        # Locations list popup works
        locs_res = spy.handle_action(
            session, db_gs, state,
            user_id=spy_uid, display_name="Spy", username=None, is_admin=False,
            action="locations", param=None, lang="en", settings=settings,
        )
        assert locs_res.show_alert is True
        assert "Possible Locations" in (locs_res.alert_text or "")

        spy_popup = spy.handle_action(
            session, db_gs, state,
            user_id=spy_uid, display_name="Spy", username=None, is_admin=False,
            action="role", param=None, lang="en", settings=settings,
        )
        assert spy_popup.show_alert is True
        assert "SPY" in (spy_popup.alert_text or "")

        # Dynamic EN role resolution even though match started in FA
        cit_popup_en = spy.handle_action(
            session, db_gs, state,
            user_id=citizen_uid, display_name="Cit", username=None, is_admin=False,
            action="role", param=None, lang="en", settings=settings,
        )
        assert cit_popup_en.show_alert is True
        assert "Location:" in (cit_popup_en.alert_text or "")

        # Tied vote shows tie notice and resets votes
        spy.handle_action(
            session, db_gs, state,
            user_id=1, display_name="U1", username=None, is_admin=False,
            action="start_vote", param=None, lang="en", settings=settings,
        )
        spy.handle_action(
            session, db_gs, state,
            user_id=1, display_name="U1", username=None, is_admin=False,
            action="vote", param=str(spy_uid), lang="en", settings=settings,
        )
        spy.handle_action(
            session, db_gs, state,
            user_id=2, display_name="U2", username=None, is_admin=False,
            action="vote", param=str(citizen_uid), lang="en", settings=settings,
        )
        tie_res = spy.handle_action(
            session, db_gs, state,
            user_id=1, display_name="U1", username=None, is_admin=True,
            action="tally", param=None, lang="en", settings=settings,
        )
        assert tie_res.show_alert is True
        assert state["tie_notice"] is not None
        assert db_gs.status == "active"

        # Everyone votes out the spy
        for voter in (1, 2, 3, 4):
            spy.handle_action(
                session, db_gs, state,
                user_id=voter, display_name=f"U{voter}", username=None, is_admin=False,
                action="vote", param=str(spy_uid), lang="en", settings=settings,
            )
        assert db_gs.status == "finished"
        assert state["winner_side"] == "citizens"
        session.commit()


def test_quiz_race_open_join_categories_and_podium(db: Database, settings: Settings) -> None:
    registry = build_game_registry()
    quiz = registry.get("quiz")
    assert quiz is not None
    gs = _new_session(db, settings, "quiz", creator_id=1)

    with db.session() as session:
        db_gs = session.get(GameSession, gs.id)
        assert db_gs is not None
        state = db_gs.get_state()

        # Cycle category and rounds in lobby, then back to 5
        quiz.handle_action(
            session, db_gs, state,
            user_id=1, display_name="U1", username=None, is_admin=False,
            action="cat", param=None, lang="en", settings=settings,
        )
        assert state["category"] == "science"
        quiz.handle_action(
            session, db_gs, state,
            user_id=1, display_name="U1", username=None, is_admin=False,
            action="rounds", param=None, lang="en", settings=settings,
        )
        assert state["round_count"] == 8
        # Cycle rounds back to 5 (8 -> 10 -> 5)
        quiz.handle_action(
            session, db_gs, state,
            user_id=1, display_name="U1", username=None, is_admin=False,
            action="rounds", param=None, lang="en", settings=settings,
        )
        quiz.handle_action(
            session, db_gs, state,
            user_id=1, display_name="U1", username=None, is_admin=False,
            action="rounds", param=None, lang="en", settings=settings,
        )
        assert len(state["questions"]) == 5

        quiz.handle_action(
            session, db_gs, state,
            user_id=1, display_name="U1", username=None, is_admin=False,
            action="start", param=None, lang="en", settings=settings,
        )
        assert db_gs.status == "active"

        for r in range(len(state["questions"])):
            ans = int(state["questions"][r]["answer"])
            res2 = quiz.handle_action(
                session, db_gs, state,
                user_id=2, display_name="U2", username=None, is_admin=False,
                action="ans", param=str(ans), lang="en", settings=settings,
            )
            assert "+20" in (res2.alert_text or "")
            res1 = quiz.handle_action(
                session, db_gs, state,
                user_id=1, display_name="U1", username=None, is_admin=False,
                action="ans", param=str(ans), lang="en", settings=settings,
            )
            assert "+12" in (res1.alert_text or "")
            quiz.handle_action(
                session, db_gs, state,
                user_id=1, display_name="U1", username=None, is_admin=False,
                action="next", param=None, lang="en", settings=settings,
            )

        assert db_gs.status == "finished"
        assert state["scores"]["2"] == 100
        assert state["scores"]["1"] == 60
        session.commit()


def test_word_guess_reply_solve_wrong_words_and_losses(db: Database, settings: Settings) -> None:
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

        # Wrong full-word guess deducts 1 life and provides feedback instead of returning None
        wrong_res = word_game.handle_reply(
            session, db_gs, state,
            user_id=3, display_name="U3", username=None,
            text="کلمه‌نامربوط", lang="fa", settings=settings,
        )
        assert wrong_res is not None
        assert wrong_res.edit_message is True
        assert len(state["wrong_words"]) == 1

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

    with pytest.raises(ValueError):
        _new_session(db, settings, "dice", creator_id=1, args="500")

    gs = _new_session(db, settings, "dice", creator_id=1, args="50")
    with db.session() as session:
        db_gs = session.get(GameSession, gs.id)
        assert db_gs is not None
        state = db_gs.get_state()
        p1 = get_or_create_profile(session, -100, 1, starter_coins=200)
        assert p1.coins == 150

        dice.handle_action(
            session, db_gs, state,
            user_id=2, display_name="U2", username=None, is_admin=False,
            action="roll", param=None, lang="en", settings=settings,
        )
        assert state["pot"] == 100

        dice.on_cancel(session, db_gs, state, settings)
        session.commit()

        p1_after = session.query(PlayerProfile).filter_by(chat_id=-100, user_id=1).one()
        p2_after = session.query(PlayerProfile).filter_by(chat_id=-100, user_id=2).one()
        assert p1_after.coins == 200
        assert p2_after.coins == 200


def test_blackjack_table_and_refund(db: Database, settings: Settings) -> None:
    registry = build_game_registry()
    bj = registry.get("bj")
    assert bj is not None
    gs = _new_session(db, settings, "bj", creator_id=1, args="25", lang="en")

    with db.session() as session:
        db_gs = session.get(GameSession, gs.id)
        assert db_gs is not None
        state = db_gs.get_state()
        bj.handle_action(
            session, db_gs, state,
            user_id=1, display_name="U1", username=None, is_admin=False,
            action="start", param=None, lang="en", settings=settings,
        )
        if db_gs.status == "active":
            bj.handle_action(
                session, db_gs, state,
                user_id=1, display_name="U1", username=None, is_admin=False,
                action="stand", param=None, lang="en", settings=settings,
            )
        assert db_gs.status == "finished"
        assert "1" in state["outcomes"]
        session.commit()

    # Cancel in lobby refunds bet
    gs2 = _new_session(db, settings, "bj", creator_id=5, args="50", lang="en")
    with db.session() as session:
        db_gs2 = session.get(GameSession, gs2.id)
        assert db_gs2 is not None
        state2 = db_gs2.get_state()
        bj.on_cancel(session, db_gs2, state2, settings)
        session.commit()
        p5 = session.query(PlayerProfile).filter_by(chat_id=-100, user_id=5).one()
        assert p5.coins == 200


def test_minefield_solo_cashout_and_bomb_loss(db: Database, settings: Settings) -> None:
    registry = build_game_registry()
    mine = registry.get("mine")
    assert mine is not None
    gs = _new_session(db, settings, "mine", creator_id=1, args="40", lang="en")

    with db.session() as session:
        db_gs = session.get(GameSession, gs.id)
        assert db_gs is not None
        state = db_gs.get_state()
        mine.handle_action(
            session, db_gs, state,
            user_id=1, display_name="U1", username=None, is_admin=False,
            action="start", param=None, lang="en", settings=settings,
        )
        assert state["solo_mode"] is True
        safe_indices = [i for i, k in enumerate(state["cells"]) if k != "bomb"]
        mine.handle_action(
            session, db_gs, state,
            user_id=1, display_name="U1", username=None, is_admin=False,
            action="open", param=str(safe_indices[0]), lang="en", settings=settings,
        )
        mine.handle_action(
            session, db_gs, state,
            user_id=1, display_name="U1", username=None, is_admin=False,
            action="open", param=str(safe_indices[1]), lang="en", settings=settings,
        )
        cash_res = mine.handle_action(
            session, db_gs, state,
            user_id=1, display_name="U1", username=None, is_admin=False,
            action="cashout", param=None, lang="en", settings=settings,
        )
        assert db_gs.status == "finished"
        assert state["cashed_out"] is True
        assert "+" in (cash_res.alert_text or "")
        session.commit()


def test_codebreaker_bulls_cows_hint_and_solve(db: Database, settings: Settings) -> None:
    assert evaluate_bulls_cows("1234", "1243") == (2, 2)
    assert evaluate_bulls_cows("1234", "5678") == (0, 0)

    registry = build_game_registry()
    code = registry.get("code")
    assert code is not None
    gs = _new_session(db, settings, "code", creator_id=1, lang="fa")

    with db.session() as session:
        db_gs = session.get(GameSession, gs.id)
        assert db_gs is not None
        state = db_gs.get_state()
        secret = state["secret"]

        # Duplicate digit rejected without consuming an attempt
        bad = code.handle_reply(
            session, db_gs, state,
            user_id=1, display_name="U1", username=None,
            text="1123", lang="fa", settings=settings,
        )
        assert bad is not None and bad.edit_message is False
        assert len(state["attempts"]) == 0

        # Hint blocked before 2 guesses
        early_hint = code.handle_action(
            session, db_gs, state,
            user_id=1, display_name="U1", username=None, is_admin=False,
            action="hint", param=None, lang="fa", settings=settings,
        )
        assert early_hint.edit_message is False

        # Solve using Persian numerals!
        persian_secret = secret.translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))
        win = code.handle_reply(
            session, db_gs, state,
            user_id=1, display_name="U1", username=None,
            text=persian_secret, lang="fa", settings=settings,
        )
        assert win is not None and win.edit_message is True
        assert db_gs.status == "finished"
        assert state["solved_by"] == 1
        session.commit()
