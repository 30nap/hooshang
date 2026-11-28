"""Cached loaders for curated offline game and entertainment JSON data packs."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def _load_json(filename: str) -> Any:
    path = DATA_DIR / filename
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


@lru_cache(maxsize=1)
def load_spy_locations() -> list[dict[str, Any]]:
    """Return Spyfall locations and role lists."""
    return list(_load_json("spy_locations.json"))


@lru_cache(maxsize=1)
def load_quiz_questions() -> list[dict[str, Any]]:
    """Return curated bilingual trivia questions."""
    return list(_load_json("quiz_questions.json"))


@lru_cache(maxsize=1)
def load_truth_dare() -> dict[str, list[dict[str, str]]]:
    """Return truth and dare prompt lists."""
    return dict(_load_json("truth_dare.json"))


@lru_cache(maxsize=1)
def load_would_you_rather() -> list[dict[str, str]]:
    """Return Would You Rather dilemmas."""
    return list(_load_json("would_you_rather.json"))


@lru_cache(maxsize=1)
def load_hafez_fal() -> list[dict[str, str]]:
    """Return authentic Hafez verses and interpretations."""
    return list(_load_json("hafez_fal.json"))


@lru_cache(maxsize=1)
def load_riddles() -> list[dict[str, Any]]:
    """Return group riddles with hints and accepted answers."""
    return list(_load_json("riddles.json"))


@lru_cache(maxsize=1)
def load_words() -> dict[str, list[dict[str, str]]]:
    """Return word-guess packs keyed by language ('fa' / 'en')."""
    return dict(_load_json("words.json"))
