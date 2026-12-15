"""Polymorphic lifestyle recommendations ranked by SimulatorService savings."""

from abc import ABC, abstractmethod

from ..models.user import ActivityLog
from .simulator_service import Scenario, SimulatorService


class Recommendation(ABC):
    category: str

    @abstractmethod
    def applies(self, summary: dict) -> bool:
        """Return whether the current summary merits this recommendation."""

    @abstractmethod
    def message(self) -> str:
        """Return user-facing recommendation copy."""

    @abstractmethod
    def scenario(self) -> Scenario:
        """Return the what-if change used to quantify savings."""


class HighTransportRule(Recommendation):
    category = "transport"
    def applies(self, summary: dict) -> bool: return summary.get("category_breakdown", {}).get("transport", 0) > 0
    def message(self) -> str: return "Try taking the bus instead of driving for car trips."
    def scenario(self) -> Scenario: return Scenario("Bus for car trips", "transport", "replace_item", "car", "bus")


class HighElectricityRule(Recommendation):
    category = "electricity"
    def applies(self, summary: dict) -> bool: return summary.get("category_breakdown", {}).get("electricity", 0) > 0
    def message(self) -> str: return "Reduce electricity use by 20% where practical."
    def scenario(self) -> Scenario: return Scenario("Reduce electricity", "electricity", "percent_reduction", reduction_percent=20)


class MeatHeavyRule(Recommendation):
    category = "food"
    def applies(self, summary: dict) -> bool: return summary.get("category_breakdown", {}).get("food", 0) > 0
    def message(self) -> str: return "Swap a meat meal for a vegetarian meal."
    def scenario(self) -> Scenario: return Scenario("Swap mutton for rice meal", "food", "replace_item", "mutton", "rice_meal")


class WasteRule(Recommendation):
    category = "waste"
    def applies(self, summary: dict) -> bool: return summary.get("category_breakdown", {}).get("waste", 0) > 0
    def message(self) -> str: return "Reduce the amount of waste you send for disposal."
    def scenario(self) -> Scenario: return Scenario("Reduce waste by 30%", "waste", "percent_reduction", reduction_percent=30)


class RecommendationService:
    def __init__(self, simulator: SimulatorService, rules: list[Recommendation] | None = None):
        self.simulator = simulator
        self.rules = rules or [HighTransportRule(), HighElectricityRule(), MeatHeavyRule(), WasteRule()]

    def recommend(self, summary: dict, activity_log: ActivityLog, records: list[dict]) -> list[dict]:
        recommendations = []
        for rule in self.rules:
            if not rule.applies(summary):
                continue
            result = self.simulator.simulate(activity_log, rule.scenario(), records)
            recommendations.append({"category": rule.category, "message": rule.message(), "estimated_saving_kg": max(0.0, result.potential_savings_kg)})
        return sorted(recommendations, key=lambda item: item["estimated_saving_kg"], reverse=True)[:3]
