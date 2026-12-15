"""Food activity model."""

from typing import Any

from ..utils.exceptions import InvalidInputError
from .activity import Activity


class FoodActivity(Activity):
    """A food consumption record measured in servings."""

    def __init__(
        self,
        activity_date: Any,
        food_item: str,
        servings: float | None = None,
        notes: str = "",
        user_id: str | int | None = None,
        quantity: float | None = None,
    ) -> None:
        """Initialize a food activity."""
        resolved_quantity = servings if servings is not None else quantity
        if resolved_quantity is None:
            raise InvalidInputError("Number of servings is required")
        super().__init__(activity_date, resolved_quantity, notes, user_id)
        if not isinstance(food_item, str) or not food_item.strip():
            raise InvalidInputError("Food item must be a non-empty string")
        self._food_item = food_item.strip().lower()

    @property
    def food_item(self) -> str:
        """Return the normalized food item."""
        return self._food_item

    @property
    def servings(self) -> float:
        """Return the number of servings."""
        return self.quantity

    @property
    def category(self) -> str:
        """Return the food factor category."""
        return "food"

    def calculate_emission(self, factors: Any) -> float:
        """Calculate food emissions using the selected item factor."""
        entry = factors.get_factor(self.category, self.food_item)
        return self.servings * self.factor_value(entry)

    def with_item(self, new_item: str) -> "FoodActivity":
        return FoodActivity(self.activity_date, new_item, self.quantity, self.notes, self.user_id)

    def to_dict(self) -> dict[str, Any]:
        """Serialize the food-specific fields."""
        data = super().to_dict()
        data.update({"food_item": self.food_item, "servings": self.servings})
        return data
