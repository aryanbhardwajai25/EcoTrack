"""Base activity model for EcoTrack."""

from abc import ABC, abstractmethod
from datetime import date
from numbers import Real
from typing import Any

from ..utils.exceptions import InvalidInputError
from ..utils.validators import validate_date, validate_quantity


class Activity(ABC):
    """Abstract base for all sustainability activities.

    Encapsulation keeps the shared activity state private and exposes it through
    validated properties.
    """

    def __init__(
        self,
        activity_date: date | str,
        quantity: Real,
        notes: str = "",
        user_id: str | int | None = None,
    ) -> None:
        """Initialize common activity state."""
        self.activity_date = activity_date
        self.quantity = quantity
        self.notes = notes
        self.user_id = user_id

    @property
    def activity_date(self) -> date:
        """Return the validated activity date."""
        return self._activity_date

    @activity_date.setter
    def activity_date(self, value: object) -> None:
        """Set the activity date after validation."""
        self._activity_date = validate_date(value)

    @property
    def quantity(self) -> float:
        """Return the non-negative activity quantity."""
        return self._quantity

    @quantity.setter
    def quantity(self, value: object) -> None:
        """Set the quantity after validation."""
        self._quantity = validate_quantity(value)

    @property
    def notes(self) -> str:
        """Return activity notes."""
        return self._notes

    @notes.setter
    def notes(self, value: object) -> None:
        """Set notes; non-string values are rejected."""
        if value is None:
            value = ""
        if not isinstance(value, str):
            raise InvalidInputError("Notes must be a string")
        self._notes = value

    @property
    def user_id(self) -> str | int | None:
        """Return the optional user identifier."""
        return self._user_id

    @user_id.setter
    def user_id(self, value: str | int | None) -> None:
        """Set the optional user identifier."""
        self._user_id = value

    @property
    @abstractmethod
    def category(self) -> str:
        """Return the factor category for this activity."""

    @abstractmethod
    def calculate_emission(self, factors: Any) -> float:
        """Calculate emissions using an injected factors object."""

    def with_quantity(self, new_quantity: float) -> "Activity":
        """Return a validated copy of this activity with a new quantity."""
        data = self.to_dict()
        data["quantity"] = new_quantity
        data.pop("type", None)
        data.pop("distance_km", None)
        data.pop("units_kwh", None)
        data.pop("servings", None)
        data.pop("weight_kg", None)
        return type(self).from_dict(data)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Activity":
        """Rebuild an activity of this concrete class from a dictionary."""
        if not isinstance(data, dict):
            raise InvalidInputError("Activity data must be a dictionary")
        payload = dict(data)
        payload.pop("type", None)
        return cls(**payload)

    @staticmethod
    def factor_value(entry: Any) -> float:
        """Read a value from a factor entry or directly from a numeric fake."""
        if isinstance(entry, dict):
            value = entry.get("value")
        else:
            value = entry
        if isinstance(value, bool) or not isinstance(value, Real):
            raise InvalidInputError("Emission factor value must be a number")
        if value < 0:
            raise InvalidInputError("Emission factor value must be non-negative")
        return float(value)

    def to_dict(self) -> dict[str, Any]:
        """Serialize common activity fields to a dictionary."""
        return {
            "type": type(self).__name__,
            "activity_date": self.activity_date.isoformat(),
            "quantity": self.quantity,
            "notes": self.notes,
            "user_id": self.user_id,
        }

    def __repr__(self) -> str:
        """Return a concise debugging representation."""
        return (
            f"{type(self).__name__}(activity_date={self.activity_date!r}, "
            f"quantity={self.quantity}, notes={self.notes!r}, user_id={self.user_id!r})"
        )
