"""Weekly polymorphic challenges and persisted completion progress."""

from abc import ABC, abstractmethod
from datetime import date, datetime, timedelta
import json
from pathlib import Path


class Challenge(ABC):
    def __init__(self, definition: dict):
        self.definition = definition
        self.key = definition["key"]

    @abstractmethod
    def evaluate(self, records: list[dict]) -> float:
        """Return completion progress in the inclusive range 0..1."""


class NoCarWeek(Challenge):
    def evaluate(self, records: list[dict]) -> float:
        return 0.0 if any(r["activity"].category == "transport" and r["activity"].mode == "car" for r in records) else 1.0


class LowElectricityWeek(Challenge):
    def evaluate(self, records: list[dict]) -> float:
        total = sum(float(r["co2e_kg"]) for r in records if r["activity"].category == "electricity")
        target = max(float(self.definition.get("target_kg", 1)), .0001)
        return max(0.0, min(1.0, 1.0 - total / target)) if total else 1.0


class VegDays(Challenge):
    def evaluate(self, records: list[dict]) -> float:
        from ..models.food import FoodActivity
        days = {r["activity"].activity_date for r in records if isinstance(r["activity"], FoodActivity) and r["activity"].food_item in {"rice_meal", "dairy"}}
        target = max(1, int(self.definition.get("target_days", 5)))
        return min(1.0, len(days) / target)


class ZeroPlasticDays(Challenge):
    def evaluate(self, records: list[dict]) -> float:
        target = max(1, int(self.definition.get("target_days", 5)))
        today = date.today()
        start = today - timedelta(days=today.weekday())
        week_days = {start + timedelta(days=i) for i in range((today - start).days + 1)}
        plastic_days = {r["activity"].activity_date for r in records if r["activity"].category == "waste" and r["activity"].waste_type == "plastic"}
        return min(1.0, max(0, len(week_days - plastic_days)) / target)


_CHALLENGE_CLASSES = {"no_car_week": NoCarWeek, "low_electricity_week": LowElectricityWeek, "veg_days": VegDays, "zero_plastic_days": ZeroPlasticDays}


class ChallengeService:
    def __init__(self, db_manager, config_path: str | Path | None = None):
        self.db_manager = db_manager
        path = Path(config_path) if config_path else Path(__file__).resolve().parents[2] / "config" / "challenges.json"
        self.config = json.loads(path.read_text(encoding="utf-8"))

    @staticmethod
    def week_start(reference: date | None = None) -> date:
        current = reference or date.today()
        return current - timedelta(days=current.weekday())

    def update(self, user_id: int, records: list[dict], reference: date | None = None) -> dict:
        today = reference or date.today()
        start = self.week_start(today)
        week_records = [r for r in records if start <= r["activity"].activity_date <= today]
        progress_rows = []
        with self.db_manager.get_connection() as connection:
            for definition in self.config["challenges"]:
                cls = _CHALLENGE_CLASSES[definition["type"]]
                progress = max(0.0, min(1.0, float(cls(definition).evaluate(week_records))))
                existing = connection.execute("SELECT completed_at FROM challenges_progress WHERE user_id=? AND challenge_key=? AND week_start=?", (user_id, definition["key"], start.isoformat())).fetchone()
                completed_at = existing["completed_at"] if existing else None
                if progress >= 1 and completed_at is None:
                    completed_at = datetime.now().isoformat()
                connection.execute("INSERT INTO challenges_progress(user_id,challenge_key,week_start,progress,completed_at) VALUES(?,?,?,?,?) ON CONFLICT(user_id,challenge_key,week_start) DO UPDATE SET progress=excluded.progress, completed_at=COALESCE(challenges_progress.completed_at,excluded.completed_at)", (user_id, definition["key"], start.isoformat(), progress, completed_at))
                progress_rows.append({**definition, "progress": progress, "completed": completed_at is not None, "completed_at": completed_at})
        with self.db_manager.get_connection() as connection:
            rows = connection.execute("SELECT week_start, MAX(completed_at IS NOT NULL) AS done FROM challenges_progress WHERE user_id=? GROUP BY week_start ORDER BY week_start DESC", (user_id,)).fetchall()
        streak = 0
        expected = start
        for row in rows:
            week = date.fromisoformat(row["week_start"])
            if week != expected or not row["done"]: break
            streak += 1
            expected -= timedelta(days=7)
        return {"week_start": start.isoformat(), "streak": streak, "challenges": progress_rows}
