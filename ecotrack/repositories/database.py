"""SQLite database lifecycle and schema management."""

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from ..utils.exceptions import DatabaseError


class DatabaseManager:
    """Manage SQLite connections and the EcoTrack schema.

    File connections are opened per context. An in-memory database uses one
    shared connection so initialization remains visible across repositories.
    """

    def __init__(self, db_path: str | Path = "data/ecotrack.db") -> None:
        """Store the database path and initialize the schema."""
        self.db_path = str(db_path)
        self._memory_connection: sqlite3.Connection | None = None

        if self.db_path == ":memory:":
            self._memory_connection = sqlite3.connect(
                ":memory:", check_same_thread=False
            )
        else:
            path = Path(self.db_path)
            if path.parent != Path("."):
                path.parent.mkdir(parents=True, exist_ok=True)

        self.initialize_schema()

    @contextmanager
    def get_connection(self) -> Iterator[sqlite3.Connection]:
        """Yield a configured connection and translate SQLite failures."""
        if self.db_path == ":memory:":
            connection = self._memory_connection
            if connection is None:
                raise DatabaseError("Persistent in-memory SQLite connection is unavailable")
            should_close = False
        else:
            try:
                connection = sqlite3.connect(self.db_path)
            except sqlite3.Error as exc:
                raise DatabaseError(f"Unable to open database: {exc}") from exc
            should_close = True

        try:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON;")
            yield connection
            connection.commit()
        except sqlite3.Error as exc:
            if connection is not None:
                connection.rollback()
            raise DatabaseError(str(exc)) from exc
        except Exception:
            if connection is not None:
                connection.rollback()
            raise
        finally:
            if should_close:
                connection.close()

    def initialize_schema(self) -> None:
        """Create EcoTrack tables if they do not already exist."""
        try:
            with self.get_connection() as connection:
                connection.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS users (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        name TEXT NOT NULL,
                        hostel_or_city TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS activities (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        user_id INTEGER NOT NULL,
                        category TEXT NOT NULL,
                        activity_type TEXT NOT NULL,
                        quantity REAL NOT NULL,
                        unit TEXT NOT NULL,
                        activity_date TEXT NOT NULL,
                        notes TEXT,
                        co2e_kg REAL NOT NULL,
                        factor_version TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                    );
                    CREATE TABLE IF NOT EXISTS challenges_progress (
                        user_id INTEGER NOT NULL,
                        challenge_key TEXT NOT NULL,
                        week_start TEXT NOT NULL,
                        progress REAL NOT NULL DEFAULT 0,
                        completed_at TEXT,
                        PRIMARY KEY (user_id, challenge_key, week_start),
                        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                    );
                    """
                )
                columns = {row["name"] for row in connection.execute("PRAGMA table_info(users)")}
                for name, definition in (("diet_type", "TEXT NOT NULL DEFAULT 'mixed'"), ("home_type", "TEXT NOT NULL DEFAULT 'hostel'")):
                    if name not in columns:
                        connection.execute(f"ALTER TABLE users ADD COLUMN {name} {definition}")
        except sqlite3.Error as exc:
            raise DatabaseError(str(exc)) from exc
