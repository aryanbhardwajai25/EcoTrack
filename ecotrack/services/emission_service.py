"""Emission calculation service using dependency-injected factor loading."""

from typing import Iterable

from ..models.activity import Activity
from ..utils.factor_loader import EmissionFactors


class EmissionService:
    """Calculate emissions without coupling models to factor storage or UI."""

    def __init__(self, factors: EmissionFactors) -> None:
        """Initialize the service with an emission-factor dependency."""
        self._factors = factors

    @property
    def factor_version(self) -> str:
        """Return the loaded factor configuration version."""
        version = getattr(self._factors, "version", None)
        return version if isinstance(version, str) else "unknown"

    def calculate_activity_emission(self, activity: Activity) -> float:
        """Calculate one activity emission polymorphically and round it."""
        return round(float(activity.calculate_emission(self._factors)), 4)

    def get_category_items(self, category: str) -> list[str]:
        """Expose configured factor items without leaking the loader."""
        return self._factors.get_category_items(category)

    def _factor_item(self, activity: Activity) -> str:
        """Resolve the factor item from serialized activity fields."""
        data = activity.to_dict()
        category = activity.category
        if category == "transport":
            return str(data["mode"])
        if category == "food":
            return str(data["food_item"])
        if category == "waste":
            return str(data["waste_type"])
        if category == "electricity":
            return "per_kWh"
        return ""

    def evaluate_activity(self, activity: Activity) -> dict:
        """Serialize one activity with emission and factor metadata."""
        data = activity.to_dict()
        item = self._factor_item(activity)
        entry = self._factors.get_factor(activity.category, item)

        is_verified_method = getattr(self._factors, "is_verified", None)
        if callable(is_verified_method):
            verified = bool(is_verified_method(activity.category, item))
        elif isinstance(entry, dict):
            verified = entry.get("verified") is True
        else:
            verified = False

        data.update(
            {
                "co2e_kg": self.calculate_activity_emission(activity),
                "factor_version": self.factor_version,
                "verified": verified,
            }
        )
        return data

    def calculate_total_emission(self, activities: Iterable[Activity]) -> float:
        """Sum emissions across any Activity iterable via polymorphism."""
        total = sum(self.calculate_activity_emission(activity) for activity in activities)
        return round(float(total), 4)

    def calculate_breakdown_by_category(self, activities: Iterable[Activity]) -> dict[str, float]:
        """Return rounded emission totals grouped by activity category."""
        breakdown: dict[str, float] = {}
        for activity in activities:
            category = activity.category
            breakdown.setdefault(category, 0.0)
            breakdown[category] += self.calculate_activity_emission(activity)
        return {category: round(total, 4) for category, total in breakdown.items()}
