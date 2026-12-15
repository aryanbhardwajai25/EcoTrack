"""SQLite repository for User persistence."""

from datetime import datetime

from ..models.user import User
from ..utils.exceptions import InvalidInputError
from .database import DatabaseManager


class UserRepository:
    """Keep persistence operations separate from the UI and domain model."""

    def __init__(self, db_manager: DatabaseManager) -> None:
        """Initialize the repository with a database manager."""
        self.db_manager = db_manager

    def create(self, user: User) -> User:
        """Insert a user and assign the generated primary key."""
        with self.db_manager.get_connection() as connection:
            cursor = connection.execute(
                "INSERT INTO users (name, hostel_or_city, created_at, diet_type, home_type) VALUES (?, ?, ?, ?, ?)",
                (user.name, user.hostel_or_city, user.created_at.isoformat(), user.diet_type, user.home_type),
            )
            user.user_id = int(cursor.lastrowid)
        return user

    def get_by_id(self, user_id: int) -> User | None:
        """Retrieve one user by primary key."""
        with self.db_manager.get_connection() as connection:
            row = connection.execute(
                "SELECT id, name, hostel_or_city, created_at, diet_type, home_type FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
        if row is None:
            return None
        return self._row_to_user(row)

    def get_all(self) -> list[User]:
        """Retrieve all users ordered by primary key."""
        with self.db_manager.get_connection() as connection:
            rows = connection.execute(
                "SELECT id, name, hostel_or_city, created_at, diet_type, home_type FROM users ORDER BY id"
            ).fetchall()
        return [self._row_to_user(row) for row in rows]

    def update(self, user: User) -> bool:
        """Update mutable user fields for the user's primary key."""
        if user.user_id is None:
            raise InvalidInputError("A persisted user_id is required for update")
        with self.db_manager.get_connection() as connection:
            cursor = connection.execute(
                "UPDATE users SET name = ?, hostel_or_city = ?, diet_type = ?, home_type = ? WHERE id = ?",
                (user.name, user.hostel_or_city, user.diet_type, user.home_type, user.user_id),
            )
        return cursor.rowcount > 0

    def delete(self, user_id: int) -> bool:
        """Delete a user and rely on the foreign-key cascade for activities."""
        with self.db_manager.get_connection() as connection:
            cursor = connection.execute("DELETE FROM users WHERE id = ?", (user_id,))
        return cursor.rowcount > 0

    @staticmethod
    def _row_to_user(row: object) -> User:
        """Reconstruct a User domain object from a database row."""
        return User(
            user_id=int(row["id"]),
            name=row["name"],
            hostel_or_city=row["hostel_or_city"],
            created_at=row["created_at"],
            diet_type=row["diet_type"],
            home_type=row["home_type"],
        )
