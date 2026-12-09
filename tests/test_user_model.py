"""Tests for User and ActivityLog composition models."""

from datetime import date

import pytest

from ecotrack.models.electricity import ElectricityActivity
from ecotrack.models.food import FoodActivity
from ecotrack.models.transport import TransportActivity
from ecotrack.models.user import ActivityLog, User
from ecotrack.utils.exceptions import InvalidInputError


def test_user_blank_name_or_hostel_raises() -> None:
    """User validation rejects blank identity fields."""
    with pytest.raises(InvalidInputError):
        User(name="  ", hostel_or_city="Block A")
    with pytest.raises(InvalidInputError):
        User(name="Aryan", hostel_or_city="")


def test_activity_log_composition_and_shallow_copy() -> None:
    """ActivityLog owns activities and get_all protects the internal list."""
    user = User(user_id=7, name=" Aryan ", hostel_or_city=" Block C ")
    activity = TransportActivity("2026-12-09", "car", 12)

    user.activity_log.add(activity)
    copied = user.activity_log.get_all()
    copied.clear()

    assert len(user.activity_log) == 1
    assert user.activity_log.get_all()[0] is activity
    assert user.name == "Aryan"
    assert user.hostel_or_city == "Block C"


def test_activity_log_rejects_non_activity() -> None:
    """Encapsulation includes validating the type of every entry."""
    log = ActivityLog()
    with pytest.raises(InvalidInputError):
        log.add("not an activity")


def test_category_and_date_filtering() -> None:
    """ActivityLog filters by category and inclusive date range."""
    log = ActivityLog()
    transport = TransportActivity(date(2026, 12, 1), "car", 5)
    electricity = ElectricityActivity(date(2026, 12, 8), 3)
    food = FoodActivity(date(2026, 11, 20), "rice_meal", 1)
    for activity in (transport, electricity, food):
        log.add(activity)

    assert log.filter_by_category("transport") == [transport]
    assert log.filter_by_date_range(date(2026, 12, 1), date(2026, 12, 31)) == [transport, electricity]


def test_activity_log_iteration_and_length() -> None:
    """The log supports normal iteration and len()."""
    activity = ElectricityActivity("2026-12-09", 2)
    log = ActivityLog([activity])

    assert len(log) == 1
    assert list(log) == [activity]
