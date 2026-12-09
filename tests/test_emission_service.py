"""Tests for the EmissionService business layer."""

import pytest

from ecotrack.models.activity import Activity
from ecotrack.models.electricity import ElectricityActivity
from ecotrack.models.food import FoodActivity
from ecotrack.models.transport import TransportActivity
from ecotrack.models.waste import WasteActivity
from ecotrack.services.emission_service import EmissionService
from ecotrack.utils.exceptions import FactorNotFoundError


class FakeFactors:
    """Non-zero fake factors with metadata for service tests."""

    version = "test-v1"

    def __init__(self) -> None:
        self.values = {
            ("transport", "car"): {"value": 0.25, "verified": False},
            ("electricity", "per_kWh"): {"value": 0.42, "verified": False},
            ("food", "rice_meal"): {"value": 1.75, "verified": False},
            ("waste", "plastic"): {"value": 2.5, "verified": False},
        }

    def get_factor(self, category: str, item: str) -> dict:
        """Return fake metadata or raise FactorNotFoundError."""
        try:
            return self.values[(category, item)]
        except KeyError as exc:
            raise FactorNotFoundError(f"Emission factor not found: {category}/{item}") from exc

    def is_verified(self, category: str, item: str) -> bool:
        """Return verification metadata for a fake factor."""
        return self.get_factor(category, item).get("verified") is True


@pytest.fixture
def fake_factors() -> FakeFactors:
    """Provide non-zero service factors."""
    return FakeFactors()


@pytest.fixture
def service(fake_factors: FakeFactors) -> EmissionService:
    """Provide an emission service with dependency injection."""
    return EmissionService(fake_factors)


def test_single_activity_calculation(service: EmissionService) -> None:
    """A transport activity uses its own polymorphic emission method."""
    activity = TransportActivity("2026-12-09", "car", 10)
    assert service.calculate_activity_emission(activity) == 2.5


def test_evaluate_activity_metadata(service: EmissionService) -> None:
    """Evaluation includes serialized fields and factor metadata."""
    activity = ElectricityActivity("2026-12-09", 5)
    result = service.evaluate_activity(activity)

    assert result["co2e_kg"] == 2.1
    assert result["factor_version"] == "test-v1"
    assert result["verified"] is False


def test_polymorphic_mixed_total(service: EmissionService) -> None:
    """Mixed activity types are handled through the shared method call."""
    activities: list[Activity] = [
        TransportActivity("2026-12-09", "car", 10),
        ElectricityActivity("2026-12-09", 5),
        FoodActivity("2026-12-09", "rice_meal", 2),
        WasteActivity("2026-12-09", "plastic", 3),
    ]

    assert service.calculate_total_emission(activities) == 15.6


def test_category_breakdown(service: EmissionService) -> None:
    """Emissions are grouped by each activity category."""
    activities: list[Activity] = [
        TransportActivity("2026-12-09", "car", 10),
        ElectricityActivity("2026-12-09", 5),
        TransportActivity("2026-12-09", "car", 4),
    ]

    assert service.calculate_breakdown_by_category(activities) == {
        "transport": 3.5,
        "electricity": 2.1,
    }


def test_missing_factor_propagates(service: EmissionService) -> None:
    """Missing factors propagate FactorNotFoundError without conversion."""
    activity = TransportActivity("2026-12-09", "bus", 10)
    with pytest.raises(FactorNotFoundError):
        service.calculate_activity_emission(activity)
