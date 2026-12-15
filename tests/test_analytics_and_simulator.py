"""Tests for analytics and what-if simulation services and web routes."""

from datetime import date
import re

import pytest

from ecotrack.models.electricity import ElectricityActivity
from ecotrack.models.food import FoodActivity
from ecotrack.models.transport import TransportActivity
from ecotrack.models.user import ActivityLog, User
from ecotrack.services.analytics_service import AnalyticsService
from ecotrack.services.emission_service import EmissionService
from ecotrack.services.simulator_service import CompositeScenario, Scenario, SimulatorService
from ecotrack.utils.exceptions import InvalidInputError
from ecotrack.web import create_app


def submit(client,url, data=None, **kwargs):
    page = client.get("/profiles")
    token = re.search(rb'name="csrf_token" value="([^"]+)"', page.data).group(1).decode()
    payload = dict(data or {})
    payload["csrf_token"] = token
    return client.post(url, data=payload, **kwargs)
class FakeFactors:
    """Non-zero factors with dynamic category item names."""

    version = "test-v1"

    def __init__(self) -> None:
        self.values = {
            ("transport", "car"): {"value": 0.25, "verified": False},
            ("transport", "bus"): {"value": 0.10, "verified": False},
            ("transport", "cycling"): {"value": 0.02, "verified": False},
            ("electricity", "per_kWh"): {"value": 0.40, "verified": False},
            ("food", "rice_meal"): {"value": 1.20, "verified": False},
            ("food", "mutton"): {"value": 3.00, "verified": False},
            ("waste", "plastic"): {"value": 2.00, "verified": False},
        }

    def get_category_items(self, category: str) -> list[str]:
        """Return item names available for presets and custom forms."""
        return [item for (factor_category, item) in self.values if factor_category == category]

    def get_factor(self, category: str, item: str) -> dict:
        """Return a fake factor entry."""
        key = (category, item)
        if key not in self.values:
            raise KeyError(key)
        return self.values[key]

    def is_verified(self, category: str, item: str) -> bool:
        """Return fake verification metadata."""
        return False


def make_records() -> list[dict]:
    """Build analytics records with repository-style metadata."""
    return [
        {
            "id": 1,
            "activity": TransportActivity(date(2026, 12, 8), "car", 10),
            "co2e_kg": 2.5,
            "factor_version": "test-v1",
            "created_at": "2026-12-08T10:00:00",
        },
        {
            "id": 2,
            "activity": ElectricityActivity(date(2026, 12, 9), 5),
            "co2e_kg": 2.0,
            "factor_version": "test-v1",
            "created_at": "2026-12-09T10:00:00",
        },
        {
            "id": 3,
            "activity": TransportActivity(date(2026, 12, 9), "bus", 20),
            "co2e_kg": 2.0,
            "factor_version": "test-v1",
            "created_at": "2026-12-09T11:00:00",
        },
    ]


def test_analytics_period_filter_and_invalid_period() -> None:
    """Analytics recognizes valid periods and rejects unknown windows."""
    analytics = AnalyticsService()
    records = make_records()

    assert len(analytics.filter_by_period(records, "daily", date(2026, 12, 9))) == 2
    assert len(analytics.filter_by_period(records, "weekly", date(2026, 12, 9))) == 3
    assert len(analytics.filter_by_period(records, "all", date(2026, 12, 9))) == 3
    with pytest.raises(InvalidInputError):
        analytics.filter_by_period(records, "yearly", date(2026, 12, 9))


def test_category_breakdown_trend_and_top_contributors() -> None:
    """Analytics returns sorted breakdown, zero-filled trend, and ranked contributors."""
    analytics = AnalyticsService()
    records = make_records()

    breakdown = analytics.category_breakdown(records)
    assert breakdown == {"transport": 4.5, "electricity": 2.0}

    trend = analytics.daily_trend(records, "weekly", date(2026, 12, 9))
    assert trend[-1] == {"date": "2026-12-09", "co2e_kg": 4.0}
    assert len(trend) == 7

    top = analytics.top_contributors(records)
    assert top[0]["category"] == "transport"
    assert top[0]["activity_type"] == "car"
    assert top[0]["count"] == 1
    assert top[0]["share_percent"] == 38.4615


def test_dashboard_summary() -> None:
    """Dashboard summary exposes KPIs and chart-ready lists."""
    analytics = AnalyticsService()
    summary = analytics.build_dashboard_summary(make_records(), "daily", date(2026, 12, 9))

    assert summary["period"] == "daily"
    assert summary["total_co2e_kg"] == 4.0
    assert summary["activity_count"] == 2
    assert summary["daily_average_kg"] == 4.0
    assert summary["top_category"] == "electricity"
    assert summary["daily_trend"] == [{"date": "2026-12-09", "co2e_kg": 4.0}]


def test_calendar_month_period_excludes_previous_month() -> None:
    analytics = AnalyticsService()
    records = make_records()
    records.append({"activity": TransportActivity(date(2026, 11, 30), "car", 1), "co2e_kg": 99.0})
    filtered = analytics.filter_by_period(records, "this_month", date(2026, 12, 9))
    assert len(filtered) == 3


def test_simulator_replacement_does_not_mutate_original() -> None:
    """Replacing a transport item changes only the deep-copied log."""
    emission = EmissionService(FakeFactors())
    simulator = SimulatorService(emission)
    log = ActivityLog([TransportActivity("2026-12-09", "car", 10)])

    result = simulator.simulate(log, Scenario("Bus commute", "transport", "replace_item", "car", "bus"))

    assert result.baseline_co2e_kg == 2.5
    assert result.simulated_co2e_kg == 1.0
    assert result.potential_savings_kg == 1.5
    assert log.get_all()[0].mode == "car"
    changed = log.get_all()[0].with_item("bus")
    assert changed.mode == "bus"
    assert log.get_all()[0].mode == "car"


def test_simulator_percent_reduction_and_presets() -> None:
    """Percent reduction scales cloned quantities and presets are practical."""
    emission = EmissionService(FakeFactors())
    simulator = SimulatorService(emission)
    log = ActivityLog([ElectricityActivity("2026-12-09", 10)])

    result = simulator.simulate(log, Scenario("Cut power", "electricity", "percent_reduction", reduction_percent=20))

    assert result.baseline_co2e_kg == 4.0
    assert result.simulated_co2e_kg == 3.2
    assert log.get_all()[0].quantity == 10.0
    assert len(simulator.get_preset_scenarios()) == 4


def test_simulator_baseline_uses_dashboard_stored_emissions() -> None:
    emission = EmissionService(FakeFactors())
    simulator = SimulatorService(emission)
    log = ActivityLog([ElectricityActivity("2026-12-09", 10)])
    records = [{"activity": log.get_all()[0], "co2e_kg": 7.25, "factor_version": "logged-v1"}]
    result = simulator.simulate(log, Scenario("Reduce", "electricity", "percent_reduction", reduction_percent=20), records)
    assert result.baseline_co2e_kg == 7.25
    assert result.factor_version == "logged-v1"


def test_simulate_many_combines_scenarios_without_mutating_log():
    emission = EmissionService(FakeFactors())
    simulator = SimulatorService(emission)
    log = ActivityLog([TransportActivity("2026-12-09", "car", 10), ElectricityActivity("2026-12-09", 10)])
    saved = [{"activity": a, "co2e_kg": emission.calculate_activity_emission(a), "factor_version": "v1"} for a in log]
    result = simulator.simulate_many(log, CompositeScenario("Combined", [Scenario("bus", "transport", "replace_item", "car", "bus"), Scenario("power", "electricity", "percent_reduction", reduction_percent=50)]), stored_records=saved)
    assert result.scenario_name == "Combined"
    assert result.baseline_co2e_kg == 6.5
    assert result.simulated_by_category == {"transport": 1.0, "electricity": 2.0}
    assert [a.quantity for a in log] == [10, 10]


def test_simulator_invalid_scenario() -> None:
    """Simulator rejects invalid action types and reduction ranges."""
    simulator = SimulatorService(EmissionService(FakeFactors()))
    log = ActivityLog()

    with pytest.raises(InvalidInputError):
        simulator.simulate(log, Scenario("Bad", "transport", "unknown_action"))
    with pytest.raises(InvalidInputError):
        simulator.simulate(log, Scenario("Too much", "electricity", "percent_reduction", reduction_percent=101))


@pytest.fixture
def web_app():
    """Create an isolated Flask app for dashboard and simulator routes."""
    import os
    os.environ["ECOTRACK_SECRET_KEY"] = "test-secret"
    app = create_app(db_path=":memory:")
    app.config.update(TESTING=True)
    app.secret_key = "test-secret"
    return app


def test_dashboard_route_requires_profile_or_renders(web_app) -> None:
    """Dashboard redirects without a profile and renders with a profile."""
    client = web_app.test_client()

    response = client.get("/dashboard", follow_redirects=True)
    assert response.status_code == 200
    assert b"Profiles" in response.data

    submit(client,"/profiles", data={"name": "Aryan", "hostel_or_city": "Block C"})
    response = client.get("/dashboard?period=weekly")
    assert response.status_code == 200
    assert b"Dashboard" in response.data


def test_simulator_route_initial_and_custom(web_app) -> None:
    """Simulator renders the first preset initially and accepts custom POST data."""
    client = web_app.test_client()
    submit(client,"/profiles", data={"name": "Aryan", "hostel_or_city": "Block C"})

    get_response = client.get("/simulator")
    assert get_response.status_code == 200
    assert b"Simulation Mode" in get_response.data

    post_response = submit(client,
        "/simulator",
        data={
            "name": "Cut waste",
            "category": "waste",
            "action_type": "percent_reduction",
            "reduction_percent": "30",
        },
        follow_redirects=True,
    )
    assert post_response.status_code == 200







