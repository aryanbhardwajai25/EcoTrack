"""Shared validation helpers for activity models."""

from datetime import date, datetime
from numbers import Real

from .exceptions import InvalidInputError


def validate_quantity(value: object) -> float:
    """Validate and return a non-negative numeric quantity."""
    if isinstance(value, bool) or not isinstance(value, Real):
        raise InvalidInputError("Quantity must be a non-negative number")
    numeric_value = float(value)
    if numeric_value < 0:
        raise InvalidInputError("Quantity must be a non-negative number")
    return numeric_value


def validate_date(value: object) -> date:
    """Validate and return a date, accepting date objects or ISO strings."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value)
        except ValueError as exc:
            raise InvalidInputError("Activity date must be a valid ISO date") from exc
    raise InvalidInputError("Activity date must be a valid date")
