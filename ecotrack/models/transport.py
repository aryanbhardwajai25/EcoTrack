"""Transport activity model."""

from typing import Any

from ..utils.exceptions import InvalidInputError
from .activity import Activity


class TransportActivity(Activity):
    """A trip and its transport mode; inherits shared activity behavior."""

    def __init__(
        self,
        activity_date: Any,
        mode: str,
        distance_km: float | None = None,
        notes: str = "",
        user_id: str | int | None = None,
        quantity: float | None = None,
    ) -> None:
        """Initialize a transport activity."""
        resolved_quantity = distance_km if distance_km is not None else quantity
        if resolved_quantity is None:
            raise InvalidInputError("Distance in km is required")
        super().__init__(activity_date, resolved_quantity, notes, user_id)
        if not isinstance(mode, str) or not mode.strip():
            raise InvalidInputError("Transport mode must be a non-empty string")
        self._mode = mode.strip().lower()

    @property
    def mode(self) -> str:
        """Return the transport mode."""
        return self._mode

    @property
    def distance_km(self) -> float:
        """Return the distance as the base quantity."""
        return self.quantity

    @property
    def category(self) -> str:
        """Return the transport factor category."""
        return "transport"

    def calculate_emission(self, factors: Any) -> float:
        """Calculate emissions polymorphically from the transport factor."""
        entry = factors.get_factor(self.category, self.mode)
        return self.distance_km * self.factor_value(entry)

    def with_item(self, new_item: str) -> "TransportActivity":
        return TransportActivity(self.activity_date, new_item, self.quantity, self.notes, self.user_id)

    def to_dict(self) -> dict[str, Any]:
        """Serialize the transport-specific fields."""
        data = super().to_dict()
        data.update({"mode": self.mode, "distance_km": self.distance_km})
        return data
