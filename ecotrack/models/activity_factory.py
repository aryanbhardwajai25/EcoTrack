"""Factory for constructing validated activity subclasses from form/API data."""

from datetime import date

from .activity import Activity
from .electricity import ElectricityActivity
from .food import FoodActivity
from .transport import TransportActivity
from .waste import WasteActivity
from ..utils.exceptions import InvalidInputError


class ActivityFactory:
    """Central category mapping and constructor for user supplied activity data."""

    _CLASSES = {
        "transport": TransportActivity,
        "electricity": ElectricityActivity,
        "food": FoodActivity,
        "waste": WasteActivity,
    }
    _ITEM_FIELDS = {"transport": "mode", "food": "food_item", "waste": "waste_type"}
    _QUANTITY_FIELDS = {"transport": "distance_km", "electricity": "units_kwh", "food": "servings", "waste": "weight_kg"}

    @staticmethod
    def item_for(activity: Activity) -> str:
        return getattr(activity, "mode", None) or getattr(activity, "food_item", None) or getattr(activity, "waste_type", None) or "per_kWh"

    @classmethod
    def create(cls, category: str, item: str | None, quantity: object, activity_date: date | str, notes: str = "", user_id: int | str | None = None) -> Activity:
        """Build an activity from its category and normalized field values."""
        category = category.strip().lower() if isinstance(category, str) else ""
        activity_class = cls._CLASSES.get(category)
        if activity_class is None:
            raise InvalidInputError("Unknown activity category")
        try:
            amount = float(quantity)
        except (TypeError, ValueError) as exc:
            raise InvalidInputError("Quantity must be a number") from exc
        kwargs = {cls._QUANTITY_FIELDS[category]: amount, "activity_date": activity_date, "notes": notes, "user_id": user_id}
        if category in cls._ITEM_FIELDS:
            kwargs[cls._ITEM_FIELDS[category]] = item
        return activity_class(**kwargs)
