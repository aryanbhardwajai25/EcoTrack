"""Waste activity model."""

from typing import Any

from ..utils.exceptions import InvalidInputError
from .activity import Activity


class WasteActivity(Activity):
    """A waste record measured in kilograms."""

    def __init__(
        self,
        activity_date: Any,
        waste_type: str,
        weight_kg: float | None = None,
        notes: str = "",
        user_id: str | int | None = None,
        quantity: float | None = None,
    ) -> None:
        """Initialize a waste activity."""
        resolved_quantity = weight_kg if weight_kg is not None else quantity
        if resolved_quantity is None:
            raise InvalidInputError("Waste weight in kg is required")
        super().__init__(activity_date, resolved_quantity, notes, user_id)
        if not isinstance(waste_type, str) or not waste_type.strip():
            raise InvalidInputError("Waste type must be a non-empty string")
        self._waste_type = waste_type.strip().lower()

    @property
    def waste_type(self) -> str:
        """Return the normalized waste type."""
        return self._waste_type

    @property
    def weight_kg(self) -> float:
        """Return the waste weight in kilograms."""
        return self.quantity

    @property
    def category(self) -> str:
        """Return the waste factor category."""
        return "waste"

    def calculate_emission(self, factors: Any) -> float:
        """Calculate waste emissions using the selected waste factor."""
        entry = factors.get_factor(self.category, self.waste_type)
        return self.weight_kg * self.factor_value(entry)

    def with_item(self, new_item: str) -> "WasteActivity":
        return WasteActivity(self.activity_date, new_item, self.quantity, self.notes, self.user_id)

    def to_dict(self) -> dict[str, Any]:
        """Serialize the waste-specific fields."""
        data = super().to_dict()
        data.update({"waste_type": self.waste_type, "weight_kg": self.weight_kg})
        return data
