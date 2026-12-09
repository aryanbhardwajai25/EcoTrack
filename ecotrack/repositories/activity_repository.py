"""SQLite repository for activity persistence."""

import sqlite3
from datetime import date, datetime

from ..models.activity import Activity
from ..models.electricity import ElectricityActivity
from ..models.food import FoodActivity
from ..models.transport import TransportActivity
from ..models.user import ActivityLog
from ..models.waste import WasteActivity
from ..utils.exceptions import InvalidInputError
from .database import DatabaseManager


class ActivityRepository:
    """Persist concrete activity subclasses through a polymorphic repository API."""

    def __init__(self, db_manager: DatabaseManager) -> None:
        """Initialize the repository with a database manager."""
        self.db_manager = db_manager

    def add(self, activity: Activity, co2e_kg: float, factor_version: str) -> int:
        """Insert an activity, mapping concrete fields to normalized columns."""
        if activity.user_id is None:
            raise InvalidInputError("Activity user_id is required")

        category = activity.category.lower()
        if isinstance(activity, TransportActivity):
            activity_type = activity.mode
            unit = "km"
        elif isinstance(activity, ElectricityActivity):
            activity_type = "per_kwh"
            unit = "kWh"
        elif isinstance(activity, FoodActivity):
            activity_type = activity.food_item
            unit = "serving"
        elif isinstance(activity, WasteActivity):
            activity_type = activity.waste_type
            unit = "kg"
        else:
            raise InvalidInputError("Unsupported Activity subclass")

        with self.db_manager.get_connection() as connection:
            cursor = connection.execute(
                """
                INSERT INTO activities
                    (user_id, category, activity_type, quantity, unit,
                     activity_date, notes, co2e_kg, factor_version, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    activity.user_id,
                    category,
                    activity_type,
                    activity.quantity,
                    unit,
                    activity.activity_date.isoformat(),
                    activity.notes,
                    float(co2e_kg),
                    factor_version,
                    datetime.now().isoformat(),
                ),
            )
        return int(cursor.lastrowid)

    def _row_to_activity(self, row: sqlite3.Row) -> Activity:
        """Reconstruct the exact concrete subclass from a database row."""
        common = {
            "activity_date": row["activity_date"],
            "notes": row["notes"] or "",
            "user_id": int(row["user_id"]),
        }
        quantity = float(row["quantity"])

        if row["category"] == "transport":
            return TransportActivity(mode=row["activity_type"], distance_km=quantity, **common)
        if row["category"] == "electricity":
            return ElectricityActivity(units_kwh=quantity, **common)
        if row["category"] == "food":
            return FoodActivity(food_item=row["activity_type"], servings=quantity, **common)
        if row["category"] == "waste":
            return WasteActivity(waste_type=row["activity_type"], weight_kg=quantity, **common)
        raise InvalidInputError(f"Unknown activity category: {row['category']}")

    def get_by_user(
        self,
        user_id: int,
        start_date: date | None = None,
        end_date: date | None = None,
        category: str | None = None,
    ) -> list[dict]:
        """Fetch activity records with optional date and category filters."""
        clauses = ["user_id = ?"]
        parameters: list[object] = [user_id]

        if start_date is not None:
            clauses.append("activity_date >= ?")
            parameters.append(start_date.isoformat())
        if end_date is not None:
            clauses.append("activity_date <= ?")
            parameters.append(end_date.isoformat())
        if category is not None:
            clauses.append("category = ?")
            parameters.append(category.strip().lower())

        query = (
            "SELECT * FROM activities WHERE " + " AND ".join(clauses)
            + " ORDER BY activity_date DESC, id DESC"
        )
        with self.db_manager.get_connection() as connection:
            rows = connection.execute(query, parameters).fetchall()

        return [
            {
                "id": int(row["id"]),
                "activity": self._row_to_activity(row),
                "co2e_kg": float(row["co2e_kg"]),
                "factor_version": row["factor_version"],
                "created_at": row["created_at"],
            }
            for row in rows
        ]

    def get_user_activity_log(self, user_id: int) -> ActivityLog:
        """Fetch and compose a user's reconstructed ActivityLog."""
        log = ActivityLog()
        for record in self.get_by_user(user_id):
            log.add(record["activity"])
        return log

    def delete(self, activity_id: int) -> bool:
        """Delete one activity row by primary key."""
        with self.db_manager.get_connection() as connection:
            cursor = connection.execute("DELETE FROM activities WHERE id = ?", (activity_id,))
        return cursor.rowcount > 0
