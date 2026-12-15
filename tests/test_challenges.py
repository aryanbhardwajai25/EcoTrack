from datetime import date, timedelta

from ecotrack.models.electricity import ElectricityActivity
from ecotrack.models.food import FoodActivity
from ecotrack.models.transport import TransportActivity
from ecotrack.models.waste import WasteActivity
from ecotrack.repositories.database import DatabaseManager
from ecotrack.repositories.user_repository import UserRepository
from ecotrack.models.user import User
from ecotrack.services.challenge_service import ChallengeService, LowElectricityWeek, NoCarWeek, VegDays, ZeroPlasticDays


def test_challenge_evaluators_compute_expected_progress():
    today = date.today()
    car = {"activity": TransportActivity(today, "car", 3), "co2e_kg": .5}
    bus = {"activity": TransportActivity(today, "bus", 3), "co2e_kg": .2}
    assert NoCarWeek({"key": "no_car_week"}).evaluate([bus]) == 1
    assert NoCarWeek({"key": "no_car_week"}).evaluate([car]) == 0
    assert LowElectricityWeek({"key": "low_electricity_week", "target_kg": 8}).evaluate([]) == 1
    elec = {"activity": ElectricityActivity(today, 2), "co2e_kg": 4}
    assert LowElectricityWeek({"key": "low_electricity_week", "target_kg": 8}).evaluate([elec]) == .5
    meals = [{"activity": FoodActivity(today - timedelta(days=i), "rice_meal", 1), "co2e_kg": 1} for i in range(3)]
    assert VegDays({"key": "veg_days", "target_days": 5}).evaluate(meals) == .6
    assert ZeroPlasticDays({"key": "zero_plastic_days", "target_days": 5}).evaluate([]) == min(1, (today.weekday() + 1) / 5)
    plastic = {"activity": WasteActivity(today, "plastic", 1), "co2e_kg": 1}
    assert ZeroPlasticDays({"key": "zero_plastic_days", "target_days": 5}).evaluate([plastic]) == min(1, (date.today().weekday()) / 5)


def test_challenge_progress_and_badge_persist_after_service_restart(tmp_path):
    db = tmp_path / "challenge.db"
    manager = DatabaseManager(db)
    user = UserRepository(manager).create(User(name="Test", hostel_or_city="Campus"))
    service = ChallengeService(manager)
    first = service.update(user.user_id, [], date.today())
    completed = next(c for c in first["challenges"] if c["key"] == "no_car_week")
    assert completed["completed"]
    restarted = ChallengeService(DatabaseManager(db)).update(user.user_id, [], date.today())
    persisted = next(c for c in restarted["challenges"] if c["key"] == "no_car_week")
    assert persisted["completed"] and persisted["completed_at"] == completed["completed_at"]
