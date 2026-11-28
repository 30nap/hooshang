"""SQLAlchemy ORM models for group settings, player profiles, multiplayer games, and polls."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    """Return current timezone-aware UTC datetime."""
    return datetime.now(UTC)


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


class GroupSettings(Base):
    """Per-group feature toggles and localization preferences."""

    __tablename__ = "group_settings"

    chat_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    language: Mapped[str] = mapped_column(String(8), nullable=False, default="fa")
    games_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    fun_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    ai_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    turn_timeout_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=90)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
        onupdate=utcnow,
    )


class PlayerProfile(Base):
    """Per-group player economy, XP, perks, badges, and game statistics."""

    __tablename__ = "player_profiles"
    __table_args__ = (
        UniqueConstraint("chat_id", "user_id", name="uq_player_chat_user"),
        Index("ix_player_profiles_chat_xp", "chat_id", "xp"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False, default="Player")
    username: Mapped[str | None] = mapped_column(String(128), nullable=True)
    coins: Mapped[int] = mapped_column(Integer, nullable=False, default=200)
    xp: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    games_played: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    games_won: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    win_streak: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    best_streak: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    daily_streak: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    riddles_solved: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_coins_won: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    badges_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    equipped_title: Mapped[str | None] = mapped_column(String(64), nullable=True)
    luck_reroll_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    streak_shield: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_daily_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_luck_date: Mapped[str | None] = mapped_column(String(16), nullable=True)
    last_luck_value: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
        onupdate=utcnow,
    )

    def get_badges(self) -> list[str]:
        """Deserialize unlocked badge/item keys safely."""
        if not self.badges_json:
            return []
        loaded = json.loads(self.badges_json)
        return [str(x) for x in loaded] if isinstance(loaded, list) else []

    def set_badges(self, badges: list[str]) -> None:
        """Persist unique ordered badge/item keys."""
        unique = list(dict.fromkeys(str(b) for b in badges if b))
        self.badges_json = json.dumps(unique, ensure_ascii=False)

    def add_badge(self, badge_key: str) -> bool:
        """Add a badge key if not yet unlocked; return True when newly added."""
        badges = self.get_badges()
        if badge_key in badges:
            return False
        badges.append(badge_key)
        self.set_badges(badges)
        return True


class GameSession(Base):
    """Persistent state machine for an active or completed group multiplayer game."""

    __tablename__ = "game_sessions"
    __table_args__ = (Index("ix_game_sessions_chat_status", "chat_id", "status"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    message_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    game_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="lobby", index=True)
    creator_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    state_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
        onupdate=utcnow,
    )

    def get_state(self) -> dict[str, Any]:
        """Deserialize JSON match state safely."""
        if not self.state_json:
            return {}
        loaded = json.loads(self.state_json)
        return loaded if isinstance(loaded, dict) else {}

    def set_state(self, state: dict[str, Any]) -> None:
        """Serialize match state and bump optimistic version."""
        self.state_json = json.dumps(state, ensure_ascii=False)
        self.version = (self.version or 0) + 1


class GroupPoll(Base):
    """Interactive group entertainment item (Would You Rather, Truth/Dare circle, Riddles)."""

    __tablename__ = "group_polls"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    message_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    poll_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    question_key: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    payload_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    is_closed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utcnow,
    )

    votes: Mapped[list[GroupPollVote]] = relationship(
        back_populates="poll",
        cascade="all, delete-orphan",
    )

    def get_payload(self) -> dict[str, Any]:
        """Deserialize JSON poll payload safely."""
        if not self.payload_json:
            return {}
        loaded = json.loads(self.payload_json)
        return loaded if isinstance(loaded, dict) else {}

    def set_payload(self, payload: dict[str, Any]) -> None:
        """Serialize JSON poll payload."""
        self.payload_json = json.dumps(payload, ensure_ascii=False)


class GroupPollVote(Base):
    """Individual user vote/participation record on a GroupPoll."""

    __tablename__ = "group_poll_votes"
    __table_args__ = (UniqueConstraint("poll_id", "user_id", name="uq_poll_user_vote"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    poll_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("group_polls.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    choice: Mapped[str] = mapped_column(String(64), nullable=False)

    poll: Mapped[GroupPoll] = relationship(back_populates="votes")
