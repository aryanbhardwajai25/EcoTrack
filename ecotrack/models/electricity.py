"""Electricity activity model."""

from typing import Any

from ..utils.exceptions import InvalidInputError
from .activity import Activity


class ElectricityActivity(Activity):
    """An electricity usage record in kilowatt-hours."""

    def __init__(
        self,
        activity_date: Any,
        units_kwh: float | None = None,
        notes: str = "",
        user_id: str | int | None = None,
        quantity: float | None = None,
    ) -> None:
        """Initialize an electricity activity."""
        resolved_quantity = units_kwh if units_kwh is not None else quantity
        if resolved_quantity is None:
            raise InvalidInputError("Electricity units in kWh are required")
        super().__init__(activity_date, resolved_quantity, notes, user_id)

    @property
    def units_kwh(self) -> float:
        """Return the usage quantity."""
        return self.quantity

    @property
    def category(self) -> str:
        """Return the electricity factor category."""
        return "electricity"

    def calculate_emission(self, factors: Any) -> float:
        """Calculate electricity emissions using the per-kWh factor."""
        entry = factors.get_factor(self.category, "per_kWh")
        return self.units_kwh * self.factor_value(entry)

    def to_dict(self) -> dict[str, Any]:
        """Serialize the electricity-specific fields."""
        data = super().to_dict()
        data.update({"units_kwh": self.units_kwh})
        return data
