"""Unit tests for entertainment services, optional AI, JSON data integrity, and i18n parity."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

from app.database import Database
from app.games.word_guess import _EN_ALPHA, _FA_ALPHA, _IGNORED_CHARS, _norm_char
from app.locales.en import EN_STRINGS
from app.locales.fa import FA_STRINGS
from app.services.data_loader import (
    load_hafez_fal,
    load_quiz_questions,
    load_riddles,
    load_spy_locations,
    load_truth_dare,
    load_words,
    load_would_you_rather,
)
from app.services.economy import get_or_create_profile
from app.services.entertainment import (
    check_riddle_guess,
    compute_ship,
    create_riddle_poll,
    create_wyr_poll,
    format_hafez_fortune,
    format_riddle_text,
    format_tod_circle_text,
    format_wyr_poll,
    get_daily_luck,
    pick_fun_award,
    pick_truth_or_dare,
    remove_poll_vote,
    upsert_poll_vote,
)
from app.services.optional_ai import OptionalAIClient


def test_hafez_tod_ship_and_award_formatting() -> None:
    fal_fa = format_hafez_fortune("fa", target_name="سینا")
    assert "فال حافظ" in fal_fa
    assert "سینا" in fal_fa

    fal_en = format_hafez_fortune("en")
    assert "Hafez" in fal_en

    truth = pick_truth_or_dare("truth", "fa", target_mention="<b>علی</b>")
    assert "حقیقت" in truth
    dare = pick_truth_or_dare("dare", "en", target_mention="<b>Bob</b>")
    assert "Dare" in dare

    ship1 = compute_ship("Ali", "Sara", "en", date_seed="2026-11-28")
    ship2 = compute_ship("Sara", "Ali", "en", date_seed="2026-11-28")
    assert "%" in ship1
    assert ship1.split("\n\n", maxsplit=1)[1] == ship2.split("\n\n", maxsplit=1)[1]

    award = pick_fun_award('<a href="tg://user?id=5">Reza</a>', "fa")
    assert "Reza" in award


def test_daily_luck_persists_per_tehran_day_and_reroll(db: Database) -> None:
    day1 = datetime(2026, 11, 28, 10, 0, tzinfo=UTC)
    day1_later = datetime(2026, 11, 28, 15, 0, tzinfo=UTC)
    with db.session() as session:
        prof = get_or_create_profile(session, -100, 7, display_name="Nima")
        msg1 = get_daily_luck(session, prof, "fa", now=day1)
        val1 = prof.last_luck_value
        msg2 = get_daily_luck(session, prof, "fa", now=day1_later)
        assert msg1 == msg2
        assert prof.last_luck_value == val1

        msg3 = get_daily_luck(session, prof, "fa", now=day1_later, force_reroll=True)
        assert prof.last_luck_value is not None
        assert "%" in msg3
        session.commit()


def test_wyr_poll_tod_circle_and_riddle_matching(db: Database) -> None:
    with db.session() as session:
        poll = create_wyr_poll(session, -200, "en")
        votes = upsert_poll_vote(session, poll.id, 1, "A", "A")
        votes = upsert_poll_vote(session, poll.id, 2, "B", "B")
        votes = upsert_poll_vote(session, poll.id, 2, "B", "A")  # user 2 switches vote
        rendered = format_wyr_poll(poll, votes, "en")
        assert "100% (2 votes)" in rendered
        assert "0% (0 votes)" in rendered

        votes_after_leave = remove_poll_vote(session, poll.id, 2)
        assert len(votes_after_leave) == 1
        tod_text = format_tod_circle_text(
            {"selected_uid": 1, "selected_name": "Alice", "last_prompt": None},
            votes_after_leave,
            "en",
        )
        assert "Alice" in tod_text

        riddle = create_riddle_poll(session, -200, "fa")
        payload = riddle.get_payload()
        assert check_riddle_guess(payload, payload["answer"]) is True
        assert check_riddle_guess(payload, "wrong random answer xyz") is False
        assert payload["question"] in format_riddle_text(riddle, "fa", show_hint=True)
        session.commit()


def test_optional_ai_client_offline_and_online_mock() -> None:
    offline = OptionalAIClient(api_key=None)
    assert offline.is_enabled is False
    roast = offline.generate_roast("Ali", "fa")
    assert "Ali" in roast
    compliment = offline.generate_compliment("Sara", "fa")
    assert "Sara" in compliment
    compliment_en = offline.generate_compliment("Sara", "en")
    assert "Sara" in compliment_en
    story = offline.generate_story_starter("space", "en")
    assert len(story) > 10

    online = OptionalAIClient(api_key="fake-key")
    mock_resp = MagicMock()
    mock_resp.raise_for_status = MagicMock()
    mock_resp.json.return_value = {
        "candidates": [{"content": {"parts": [{"text": "AI roast for Ali!"}]}}]
    }
    with patch("app.services.optional_ai.requests.post", return_value=mock_resp):
        assert online.generate_roast("Ali", "en") == "AI roast for Ali!"

    with patch("app.services.optional_ai.requests.post", side_effect=RuntimeError("timeout")):
        fallback = online.generate_roast("Ali", "en")
        assert "Ali" in fallback


def test_data_packs_and_i18n_parity() -> None:
    assert set(FA_STRINGS.keys()) == set(EN_STRINGS.keys())

    hafez = load_hafez_fal()
    assert len(hafez) >= 24
    for entry in hafez:
        assert entry["poem"] and entry["interpretation_fa"] and entry["interpretation_en"]

    quizzes = load_quiz_questions()
    assert len(quizzes) >= 50
    q_ids = [q["id"] for q in quizzes]
    assert len(q_ids) == len(set(q_ids))
    for q in quizzes:
        assert len(q["options_fa"]) == 4
        assert len(q["options_en"]) == 4
        assert 0 <= int(q["answer"]) < 4

    riddles = load_riddles()
    assert len(riddles) >= 25
    assert len({r["id"] for r in riddles}) == len(riddles)

    locs = load_spy_locations()
    assert len(locs) >= 25
    assert len({loc["id"] for loc in locs}) == len(locs)
    for loc in locs:
        assert len(loc["roles_fa"]) >= 6
        assert len(loc["roles_en"]) >= 6

    tod = load_truth_dare()
    assert len(tod["truth"]) >= 20
    assert len(tod["dare"]) >= 20

    wyr = load_would_you_rather()
    assert len(wyr) >= 25
    assert len({w["id"] for w in wyr}) == len(wyr)

    words = load_words()
    assert len(words["fa"]) >= 50
    assert len(words["en"]) >= 50
    for item in words["fa"]:
        chars = {_norm_char(c) for c in item["word"] if c not in _IGNORED_CHARS}
        assert chars <= set(_FA_ALPHA), f"Unknown FA char in {item['word']}: {chars - set(_FA_ALPHA)}"
    for item in words["en"]:
        chars = {_norm_char(c) for c in item["word"] if c not in _IGNORED_CHARS}
        assert chars <= set(_EN_ALPHA), f"Unknown EN char in {item['word']}: {chars - set(_EN_ALPHA)}"

    # Ensure known previously identified typos stay gone across app/
    app_root = Path(__file__).resolve().parent.parent / "app"
    bad_snippets = ("آنلاینِ", "ذخیره شدت", "از نو صفر شد", "غیرفعال شده اند")
    for path in app_root.rglob("*"):
        if path.is_file() and path.suffix in {".py", ".json"}:
            content = path.read_text(encoding="utf-8")
            for bad in bad_snippets:
                assert bad not in content, f"Found stale typo {bad!r} in {path}"
