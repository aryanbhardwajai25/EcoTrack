"""Pure what-if simulator operating on deep-copied activity logs."""

import copy
from dataclasses import dataclass

from ..models.activity import Activity
from ..models.electricity import ElectricityActivity
from ..models.food import FoodActivity
from ..models.transport import TransportActivity
from ..models.user import ActivityLog
from ..models.waste import WasteActivity
from ..utils.exceptions import InvalidInputError
from .emission_service import EmissionService


@dataclass
class Scenario:
    """Describe one lifestyle what-if transformation."""

    name: str
    category: str
    action_type: str
    from_item: str | None = None
    to_item: str | None = None
    reduction_percent: float = 0.0


@dataclass
class SimulationResult:
    """Hold baseline and simulated emissions for one scenario."""

    scenario_name: str
    baseline_co2e_kg: float
    simulated_co2e_kg: float
    potential_savings_kg: float
    savings_percent: float
    baseline_by_category: dict[str, float]
    simulated_by_category: dict[str, float]


class SimulatorService:
    """Compare scenarios without touching the database or original activities."""

    _VALID_CATEGORIES = {"transport", "electricity", "food", "waste"}
    _VALID_ACTIONS = {"replace_item", "percent_reduction"}

    def __init__(self, emission_service: EmissionService) -> None:
        """Store only the emission service dependency."""
        self._emission_service = emission_service

    def validate_scenario(self, scenario: Scenario) -> None:
        """Validate scenario category, action, and reduction range."""
        if scenario.category not in self._VALID_CATEGORIES:
            raise InvalidInputError("Unknown scenario category")
        if scenario.action_type not in self._VALID_ACTIONS:
            raise InvalidInputError("Unknown scenario action_type")
        if not 0.0 <= float(scenario.reduction_percent) <= 100.0:
            raise InvalidInputError("reduction_percent must be between 0 and 100")
        if scenario.action_type == "replace_item" and not scenario.to_item:
            raise InvalidInputError("to_item is required for replace_item scenarios")

    def get_preset_scenarios(self) -> list[Scenario]:
        """Return four practical hostel-student presets using configured keys."""
        factors = getattr(self._emission_service, "_factors", None)

        transport_items = factors.get_category_items("transport") if factors and hasattr(factors, "get_category_items") else ["bike", "bus", "car", "cycling", "train", "walking"]
        food_items = factors.get_category_items("food") if factors and hasattr(factors, "get_category_items") else ["rice_meal", "dairy", "chicken", "egg", "mutton"]
        waste_items = factors.get_category_items("waste") if factors and hasattr(factors, "get_category_items") else ["plastic", "paper", "food_waste", "e_waste"]

        car_to = "bus" if "bus" in transport_items else ("cycling" if "cycling" in transport_items else (transport_items[0] if transport_items else "bus"))
        vegetarian_to = "rice_meal" if "rice_meal" in food_items else (food_items[0] if food_items else "rice_meal")
        waste_item = "plastic" if "plastic" in waste_items else (waste_items[0] if waste_items else "plastic")

        return [
            Scenario("Bus instead of car", "transport", "replace_item", "car", car_to),
            Scenario("Cut electricity use", "electricity", "percent_reduction", reduction_percent=20.0),
            Scenario("Swap meat for rice meals", "food", "replace_item", "mutton", vegetarian_to),
            Scenario("Reduce waste", "waste", "percent_reduction", from_item=waste_item, reduction_percent=30.0),
        ]

    @staticmethod
    def _matches_item(activity: Activity, category: str, from_item: str | None) -> bool:
        """Match a category and optional wildcard item."""
        if activity.category != category:
            return False
        if from_item is None:
            return True
        if isinstance(activity, TransportActivity):
            return activity.mode == from_item
        if isinstance(activity, FoodActivity):
            return activity.food_item == from_item
        if isinstance(activity, WasteActivity):
            return activity.waste_type == from_item
        return True

    def _apply_scenario(self, activity_log: ActivityLog, scenario: Scenario) -> ActivityLog:
        """Transform matching cloned activities according to the scenario."""
        transformed = copy.deepcopy(activity_log)
        for activity in transformed:
            if not self._matches_item(activity, scenario.category, scenario.from_item):
                continue

            if scenario.action_type == "replace_item":
                if isinstance(activity, TransportActivity):
                    activity._mode = scenario.to_item
                elif isinstance(activity, FoodActivity):
                    activity._food_item = scenario.to_item
                elif isinstance(activity, WasteActivity):
                    activity._waste_type = scenario.to_item
            elif scenario.action_type == "percent_reduction":
                activity.quantity = activity.quantity * (1.0 - scenario.reduction_percent / 100.0)
        return transformed

    def _total_and_categories(self, activity_log: ActivityLog) -> tuple[float, dict[str, float]]:
        """Calculate total and category emissions for an activity log."""
        totals: dict[str, float] = {}
        total = 0.0
        for activity in activity_log:
            emission = self._emission_service.calculate_activity_emission(activity)
            total += emission
            totals[activity.category] = round(totals.get(activity.category, 0.0) + emission, 4)
        return round(total, 4), {key: round(value, 4) for key, value in totals.items()}

    def simulate(self, activity_log: ActivityLog, scenario: Scenario) -> SimulationResult:
        """Deep-copy, transform, and compare a scenario against the baseline."""
        self.validate_scenario(scenario)
        baseline, baseline_categories = self._total_and_categories(activity_log)
        transformed = self._apply_scenario(activity_log, scenario)
        simulated, simulated_categories = self._total_and_categories(transformed)

        potential_savings = round(baseline - simulated, 4)
        savings_percent = round((potential_savings / baseline * 100.0) if baseline != 0 else 0.0, 4)
        return SimulationResult(
            scenario_name=scenario.name,
            baseline_co2e_kg=baseline,
            simulated_co2e_kg=simulated,
            potential_savings_kg=potential_savings,
            savings_percent=savings_percent,
            baseline_by_category=baseline_categories,
            simulated_by_category=simulated_categories,
        )
