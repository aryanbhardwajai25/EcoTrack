from datetime import date, timedelta

from ecotrack.models.electricity import ElectricityActivity
from ecotrack.models.food import FoodActivity
from ecotrack.models.transport import TransportActivity
from ecotrack.models.user import ActivityLog
from ecotrack.models.waste import WasteActivity
from ecotrack.services.eco_score_service import EcoScoreService
from ecotrack.services.emission_service import EmissionService
from ecotrack.services.recommendation_service import (
    HighElectricityRule, HighTransportRule, MeatHeavyRule, RecommendationService, WasteRule,
)
from ecotrack.services.simulator_service import SimulatorService


class Factors:
    version = "test"
    values = {("transport", "car"): .2, ("transport", "bus"): .1,
              ("electricity", "per_kWh"): .4, ("food", "mutton"): 3,
              ("food", "rice_meal"): 1, ("waste", "plastic"): 2}
    def get_factor(self, category, item): return {"value": self.values[(category, item)]}
    def get_category_items(self, category): return [i for c, i in self.values if c == category]


def test_eco_score_no_data_and_one_day_edge_cases():
    service = EcoScoreService()
    empty = service.calculate([])
    assert empty.score == 100 and empty.grade == "A" and empty.trend_vs_last_week is None
    activity = ElectricityActivity(date.today(), 5)
    one_day = service.calculate([{"activity": activity, "co2e_kg": 4.0}])
    assert 0 <= one_day.score <= 100
    assert one_day.breakdown == {"electricity": 4.0}
    assert one_day.trend_vs_last_week is None


def test_eco_score_trend_compares_previous_calendar_week():
    today = date.today()
    records = [{"activity": ElectricityActivity(today - timedelta(days=7), 1), "co2e_kg": 7.0},
               {"activity": ElectricityActivity(today, 1), "co2e_kg": 14.0}]
    assert EcoScoreService().calculate(records, today).trend_vs_last_week == 1.0


def test_recommendation_rules_are_polymorphic_and_ranked_by_simulator_savings():
    rules = [HighTransportRule(), HighElectricityRule(), MeatHeavyRule(), WasteRule()]
    summary = {"category_breakdown": {"transport": 2, "electricity": 2, "food": 3, "waste": 1}}
    assert all(rule.applies(summary) and rule.message() and rule.scenario() for rule in rules)
    service = RecommendationService(SimulatorService(EmissionService(Factors())), rules)
    activities = [TransportActivity(date.today(), "car", 10), ElectricityActivity(date.today(), 10), FoodActivity(date.today(), "mutton", 1), WasteActivity(date.today(), "plastic", 1)]
    records = [{"activity": a, "co2e_kg": a.calculate_emission(Factors()), "factor_version": "test"} for a in activities]
    result = service.recommend(summary, ActivityLog(activities), records)
    assert len(result) == 3
    assert result == sorted(result, key=lambda x: x["estimated_saving_kg"], reverse=True)
    assert all(row["estimated_saving_kg"] >= 0 for row in result)
