"""Synchronous SQLAlchemy engine, SQLite WAL tuning, and session lifecycle."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, event, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from app.models import Base

_MIGRATION_COLUMNS: dict[str, tuple[tuple[str, str], ...]] = {
    "group_settings": (
        ("turn_timeout_seconds", "INTEGER NOT NULL DEFAULT 90"),
    ),
    "player_profiles": (
        ("daily_streak", "INTEGER NOT NULL DEFAULT 0"),
        ("riddles_solved", "INTEGER NOT NULL DEFAULT 0"),
        ("total_coins_won", "INTEGER NOT NULL DEFAULT 0"),
        ("badges_json", "TEXT NOT NULL DEFAULT '[]'"),
        ("equipped_title", "VARCHAR(64)"),
        ("luck_reroll_tokens", "INTEGER NOT NULL DEFAULT 0"),
        ("streak_shield", "BOOLEAN NOT NULL DEFAULT 0"),
    ),
}


def _prepare_sqlite_path(database_url: str) -> bool:
    """Create parent folder for file-backed SQLite URLs; return True if URL is SQLite."""
    url = make_url(database_url)
    if url.get_backend_name() != "sqlite":
        return False

    db_path = url.database or ""
    if db_path and db_path != ":memory:" and not db_path.startswith("file::memory:"):
        Path(db_path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
    return True


def _configure_sqlite_connection(dbapi_conn: Any, is_memory: bool) -> None:
    """Apply concurrency-safe SQLite pragmas for WSGI / multi-user group clicks."""
    cursor = dbapi_conn.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=5000")
        if not is_memory:
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
    finally:
        cursor.close()


class Database:
    """Encapsulates synchronous SQLAlchemy engine and session lifecycle."""

    def __init__(self, database_url: str, echo: bool = False) -> None:
        is_sqlite = _prepare_sqlite_path(database_url)
        connect_args: dict[str, Any] = {}
        if is_sqlite:
            connect_args = {"check_same_thread": False, "timeout": 15}

        self.engine: Engine = create_engine(
            database_url,
            echo=echo,
            pool_pre_ping=True,
            connect_args=connect_args,
        )

        if is_sqlite:
            db_name = make_url(database_url).database or ""
            is_memory = not db_name or db_name == ":memory:" or db_name.startswith("file::memory:")

            @event.listens_for(self.engine, "connect")
            def _on_sqlite_connect(dbapi_conn: Any, _connection_record: Any) -> None:
                _configure_sqlite_connection(dbapi_conn, is_memory=is_memory)

        self.session_factory: sessionmaker[Session] = sessionmaker(
            bind=self.engine,
            class_=Session,
            expire_on_commit=False,
        )

    def init_db(self) -> None:
        """Create all tables, indexes, and idempotently add missing columns to existing DBs."""
        Base.metadata.create_all(self.engine)
        inspector = inspect(self.engine)
        existing_tables = set(inspector.get_table_names())
        with self.engine.begin() as conn:
            for table_name, columns in _MIGRATION_COLUMNS.items():
                if table_name not in existing_tables:
                    continue
                existing_cols = {col["name"] for col in inspector.get_columns(table_name)}
                for col_name, col_ddl in columns:
                    if col_name not in existing_cols:
                        conn.execute(
                            text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_ddl}")
                        )

    @contextmanager
    def session(self) -> Iterator[Session]:
        """Yield a SQLAlchemy session with automatic rollback on unhandled errors."""
        with self.session_factory() as session:
            try:
                yield session
            except Exception:
                session.rollback()
                raise

    def close(self) -> None:
        """Dispose the underlying connection pool."""
        self.engine.dispose()
