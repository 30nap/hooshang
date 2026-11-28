"""Base game protocol, shared state helpers, and game action types."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session
from telebot.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.config import Settings
from app.models import GameSession, GroupSettings
from app.services.economy import record_game_outcome
from app.utils import ensure_utc, esc, user_mention, utcnow

BOT_PLAYER_ID = -1


@dataclass(slots=True)
class GameActionResult:
    """Outcome of processing a game callback or reply interaction."""

    edit_message: bool = True
    alert_text: str | None = None
    show_alert: bool = False
    announce_text: str | None = None


def add_player_to_state(
    state: dict[str, Any],
    user_id: int,
    display_name: str,
    username: str | None = None,
) -> bool:
    """Add or update a player inside state['players'] and state['player_order'].

    Returns True if the player was newly added.
    """
    players = state.setdefault("players", {})
    order = state.setdefault("player_order", [])
    uid_key = str(user_id)
    is_new = uid_key not in players
    players[uid_key] = {
        "name": (display_name or "Player")[:80],
        "username": username,
    }
    if user_id not in order:
        order.append(user_id)
    return is_new


def remove_player_from_state(state: dict[str, Any], user_id: int) -> bool:
    """Remove a player from lobby state; returns True if removed."""
    players = state.get("players", {})
    order = state.get("player_order", [])
    uid_key = str(user_id)
    removed = uid_key in players
    players.pop(uid_key, None)
    if user_id in order:
        order.remove(user_id)
    return removed


def get_player_name(state: dict[str, Any], user_id: int) -> str:
    """Look up stored display name for user_id."""
    info = state.get("players", {}).get(str(user_id), {})
    return str(info.get("name") or f"Player {user_id}")


def get_player_mention(state: dict[str, Any], user_id: int) -> str:
    """Format stored player as an HTML Telegram mention (or bot label when user_id <= 0)."""
    name = get_player_name(state, user_id)
    if int(user_id) <= 0:
        return f"🤖 <b>{esc(name)}</b>"
    return user_mention(user_id, name)


def get_participants(state: dict[str, Any]) -> list[tuple[int, str, str | None]]:
    """Return list of (user_id, display_name, username) tuples in join order."""
    players = state.get("players", {})
    result: list[tuple[int, str, str | None]] = []
    for uid in state.get("player_order", []):
        info = players.get(str(uid), {})
        result.append((int(uid), str(info.get("name") or "Player"), info.get("username")))
    return result


def get_turn_timeout(session: Session, chat_id: int, settings: Settings) -> int:
    """Resolve group-configured turn timeout or fall back to global default."""
    gs = session.get(GroupSettings, chat_id)
    if gs is not None and getattr(gs, "turn_timeout_seconds", None):
        return max(20, min(int(gs.turn_timeout_seconds), 600))
    return settings.game_turn_timeout_seconds


def rematch_keyboard(game_id: int, lang: str) -> InlineKeyboardMarkup:
    """Build a single-button rematch markup for finished games."""
    label = "🔄 بازی مجدد" if lang == "fa" else "🔄 Play Again"
    return InlineKeyboardMarkup([[InlineKeyboardButton(label, callback_data=f"g:{game_id}:rematch")]])


def award_game_winners(
    session: Session,
    game_session: GameSession,
    state: dict[str, Any],
    winner_ids: set[int],
    settings: Settings,
    *,
    custom_coin_deltas: dict[int, int] | None = None,
    xp_winner: int = 35,
    xp_participant: int = 15,
    coins_winner: int = 60,
    coins_participant: int = 15,
) -> None:
    """Idempotently record match stats, XP, and coins for all human participants."""
    if state.get("rewards_granted"):
        return
    state["rewards_granted"] = True
    participants = get_participants(state)
    if not participants:
        return
    record_game_outcome(
        session,
        game_session.chat_id,
        participants=participants,
        winner_ids=winner_ids,
        custom_coin_deltas=custom_coin_deltas,
        xp_winner=xp_winner,
        xp_participant=xp_participant,
        coins_winner=coins_winner,
        coins_participant=coins_participant,
        starter_coins=settings.starter_coins,
    )


def deadline_iso(seconds: int, now: datetime | None = None) -> str:
    """Return ISO timestamp N seconds from now in UTC."""
    return ((ensure_utc(now) or utcnow()) + timedelta(seconds=seconds)).isoformat()


def is_deadline_passed(iso_str: str | None, now: datetime | None = None) -> bool:
    """Return True if an ISO timestamp has elapsed."""
    if not iso_str:
        return False
    dt = ensure_utc(datetime.fromisoformat(iso_str))
    assert dt is not None
    return (ensure_utc(now) or utcnow()) >= dt


class BaseGame(ABC):
    """Abstract interface implemented by every multiplayer or solo game engine."""

    game_type: str
    title_fa: str
    title_en: str
    min_players: int
    max_players: int
    allow_private: bool = True

    def title(self, lang: str) -> str:
        """Return localized display title for this game."""
        return self.title_fa if lang == "fa" else self.title_en

    @abstractmethod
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
        """Validate setup and return (initial_status, state_dict, expires_at)."""

    @abstractmethod
    def render(self, game_session: GameSession, state: dict[str, Any], lang: str) -> tuple[str, InlineKeyboardMarkup | None]:
        """Render the current message HTML text and inline keyboard."""

    @abstractmethod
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
        """Process an inline button click (`g:<id>:<action>[:<param>]`)."""

    def handle_reply(
        self,
        session: Session,
        game_session: GameSession,
        state: dict[str, Any],
        *,
        user_id: int,
        display_name: str,
        username: str | None,
        text: str,
        lang: str,
        settings: Settings,
    ) -> GameActionResult | None:
        """Optional hook for games that accept text replies to the game message."""
        return None

    def on_cancel(
        self,
        session: Session,
        game_session: GameSession,
        state: dict[str, Any],
        settings: Settings,
    ) -> None:
        """Optional cleanup hook called when a game is cancelled before finishing."""
        return
