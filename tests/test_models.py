"""Tests for the EcoTrack core activity models."""

import pytest

from ecotrack.models.activity import Activity
from ecotrack.models.electricity import ElectricityActivity
from ecotrack.models.food import FoodActivity
from ecotrack.models.transport import TransportActivity
from ecotrack.models.waste import WasteActivity
from ecotrack.utils.exceptions import FactorNotFoundError, InvalidInputError


class FakeFactors:
    """Small in-memory factors fixture for deterministic unit tests."""

    def __init__(self) -> None:
        self.values = {
            ("transport", "car"): 0.2,
            ("electricity", "per_kWh"): 0.4,
            ("food", "rice_meal"): 1.5,
            ("waste", "plastic"): 2.0,
        }

    def get_factor(self, category: str, item: str) -> float:
        """Return a fake factor or raise the application-level missing error."""
        try:
            return self.values[(category, item)]
        except KeyError as exc:
            raise FactorNotFoundError(f"Emission factor not found: {category}/{item}") from exc


@pytest.fixture
def fake_factors() -> FakeFactors:
    """Provide fake factors to every model test."""
    return FakeFactors()


def test_activity_is_abstract() -> None:
    """The abstraction cannot be instantiated directly."""
    with pytest.raises(TypeError):
        Activity("2026-12-09", 1)


@pytest.mark.parametrize(
    ("activity", "expected"),
    [
        (TransportActivity("2026-12-09", "car", 10), 2.0),
        (ElectricityActivity("2026-12-09", 5), 2.0),
        (FoodActivity("2026-12-09", "rice_meal", 2), 3.0),
        (WasteActivity("2026-12-09", "plastic", 3), 6.0),
    ],
)
def test_valid_calculation_for_each_subclass(fake_factors: FakeFactors, activity: Activity, expected: float) -> None:
    """Each concrete subclass calculates emissions through its own implementation."""
    assert activity.calculate_emission(fake_factors) == expected


@pytest.mark.parametrize(
    "activity_factory",
    [
        lambda: TransportActivity("2026-12-09", "car", -1),
        lambda: ElectricityActivity("2026-12-09", -1),
        lambda: FoodActivity("2026-12-09", "rice_meal", -1),
        lambda: WasteActivity("2026-12-09", "plastic", -1),
    ],
)
def test_negative_quantity_raises(activity_factory: object) -> None:
    """No concrete activity may accept a negative quantity."""
    with pytest.raises(InvalidInputError):
        activity_factory()


def test_electricity_missing_quantity_raises_invalid_input() -> None:
    with pytest.raises(InvalidInputError, match="Electricity units in kWh are required"):
        ElectricityActivity("2026-12-09")


def test_missing_factor_raises(fake_factors: FakeFactors) -> None:
    """Calculations expose a missing factor through FactorNotFoundError."""
    activity = TransportActivity("2026-12-09", "bus", 10)
    with pytest.raises(FactorNotFoundError):
        activity.calculate_emission(fake_factors)


def test_mixed_activities_sum_through_polymorphism(fake_factors: FakeFactors) -> None:
    """A list of different activities is handled by the shared calculate_emission call."""
    activities: list[Activity] = [
        TransportActivity("2026-12-09", "car", 10),
        ElectricityActivity("2026-12-09", 5),
        FoodActivity("2026-12-09", "rice_meal", 2),
        WasteActivity("2026-12-09", "plastic", 3),
    ]

    total = sum(activity.calculate_emission(fake_factors) for activity in activities)

    assert total == 13.0
