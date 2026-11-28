"""Application configuration loaded from environment variables."""

from __future__ import annotations

import hashlib
import os
from functools import lru_cache
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed settings for the Hooshang Group Game & Entertainment Telegram bot."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    telegram_bot_token: str

    webhook_url: str | None = None
    webhook_secret: str = ""

    database_url: str = "sqlite:///data/hooshang.db"

    tz: str = "Asia/Tehran"
    default_language: Literal["fa", "en"] = "fa"
    bot_username: str | None = None

    daily_reward_coins: int = Field(default=100, ge=10, le=10000)
    starter_coins: int = Field(default=200, ge=0, le=10000)
    game_turn_timeout_seconds: int = Field(default=90, ge=20, le=600)
    game_lobby_timeout_seconds: int = Field(default=300, ge=60, le=1800)

    gemini_api_key: str | None = None
    gemini_chat_model: str = "gemini-2.5-flash"

    proxy_url: str | None = None
    https_proxy: str | None = None
    http_proxy: str | None = None

    log_level: str = "INFO"

    @field_validator(
        "webhook_url",
        "bot_username",
        "gemini_api_key",
        "proxy_url",
        "https_proxy",
        "http_proxy",
        mode="before",
    )
    @classmethod
    def _empty_str_to_none(cls, value: str | None) -> str | None:
        if isinstance(value, str) and not value.strip():
            return None
        return value.strip() if isinstance(value, str) else value

    @field_validator("webhook_url")
    @classmethod
    def _normalize_webhook_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.rstrip("/")

    @field_validator("bot_username")
    @classmethod
    def _normalize_bot_username(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.lstrip("@")

    @field_validator("tz")
    @classmethod
    def _validate_tz(cls, value: str) -> str:
        clean = value.strip() or "Asia/Tehran"
        try:
            ZoneInfo(clean)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"Invalid IANA timezone: {clean}") from exc
        return clean

    @property
    def resolved_webhook_path_secret(self) -> str:
        """Return explicit webhook secret or a deterministic token-derived path secret."""
        clean = self.webhook_secret.strip()
        if clean:
            return clean
        return hashlib.sha256(self.telegram_bot_token.encode("utf-8")).hexdigest()[:24]

    @property
    def full_webhook_url(self) -> str | None:
        """Build full HTTPS webhook URL when WEBHOOK_URL is configured."""
        if not self.webhook_url:
            return None
        return f"{self.webhook_url}/webhook/{self.resolved_webhook_path_secret}"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()  # type: ignore[call-arg]


def apply_proxy_env(settings: Settings) -> None:
    """Propagate optional proxy settings into process env without overwriting platform proxies."""
    if settings.https_proxy:
        os.environ.setdefault("HTTPS_PROXY", settings.https_proxy)
        os.environ.setdefault("https_proxy", settings.https_proxy)
    if settings.http_proxy:
        os.environ.setdefault("HTTP_PROXY", settings.http_proxy)
        os.environ.setdefault("http_proxy", settings.http_proxy)
