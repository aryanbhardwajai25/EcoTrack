"""Integration tests for EcoTrack SQLite repositories."""

from datetime import date

import pytest

from ecotrack.models.electricity import ElectricityActivity
from ecotrack.models.food import FoodActivity
from ecotrack.models.transport import TransportActivity
from ecotrack.models.user import User
from ecotrack.models.waste import WasteActivity
from ecotrack.repositories.activity_repository import ActivityRepository
from ecotrack.repositories.database import DatabaseManager
from ecotrack.repositories.user_repository import UserRepository
from ecotrack.utils.exceptions import DatabaseError, InvalidInputError


@pytest.fixture
def db_manager() -> DatabaseManager:
    """Provide an isolated shared in-memory SQLite database."""
    return DatabaseManager(":memory:")


@pytest.fixture
def user(db_manager: DatabaseManager) -> User:
    """Create a persisted user for repository tests."""
    repository = UserRepository(db_manager)
    return repository.create(User(name="Aryan", hostel_or_city="Block C"))


def test_schema_and_foreign_key_enforcement(db_manager: DatabaseManager) -> None:
    """Schema exists and foreign keys reject an unknown activity owner."""
    with db_manager.get_connection() as connection:
        user_table = connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='users'"
        ).fetchone()
        activity_table = connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='activities'"
        ).fetchone()

    assert user_table is not None
    assert activity_table is not None

    with pytest.raises(DatabaseError):
        with db_manager.get_connection() as connection:
            connection.execute(
                """
                INSERT INTO activities
                    (user_id, category, activity_type, quantity, unit,
                     activity_date, notes, co2e_kg, factor_version, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (999, "transport", "car", 1.0, "km", "2026-12-09", "", 0.25, "test-v1", "2026-12-09T12:00:00"),
            )


def test_user_repository_crud(db_manager: DatabaseManager) -> None:
    """User repository creates, reads, updates, lists, and deletes users."""
    repository = UserRepository(db_manager)
    created = repository.create(User(name="Aryan", hostel_or_city="Block C"))

    assert created.user_id is not None
    assert repository.get_by_id(created.user_id).name == "Aryan"
    assert len(repository.get_all()) == 1

    created.name = "Aryan B."
    created.hostel_or_city = "Block D"
    assert repository.update(created) is True

    fetched = repository.get_by_id(created.user_id)
    assert fetched is not None
    assert fetched.name == "Aryan B."
    assert fetched.hostel_or_city == "Block D"
    assert repository.delete(created.user_id) is True
    assert repository.get_by_id(created.user_id) is None


def test_user_preferences_persist_and_legacy_schema_migrates(tmp_path) -> None:
    path = tmp_path / "legacy.db"
    import sqlite3
    connection = sqlite3.connect(path)
    connection.execute("CREATE TABLE users (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, hostel_or_city TEXT NOT NULL, created_at TEXT NOT NULL)")
    connection.execute("CREATE TABLE activities (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, category TEXT NOT NULL, activity_type TEXT NOT NULL, quantity REAL NOT NULL, unit TEXT NOT NULL, activity_date TEXT NOT NULL, notes TEXT, co2e_kg REAL NOT NULL, factor_version TEXT NOT NULL, created_at TEXT NOT NULL, FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE)")
    connection.execute("INSERT INTO users (name, hostel_or_city, created_at) VALUES ('Legacy', 'Block A', '2026-01-01T00:00:00')")
    connection.commit()
    connection.close()

    manager = DatabaseManager(path)
    repository = UserRepository(manager)
    legacy = repository.get_by_id(1)
    assert (legacy.diet_type, legacy.home_type) == ("mixed", "hostel")
    legacy.diet_type = "veg"
    legacy.home_type = "home"
    repository.update(legacy)
    reread = repository.get_by_id(1)
    assert (reread.diet_type, reread.home_type) == ("veg", "home")



def test_user_update_requires_id(db_manager: DatabaseManager) -> None:
    """Updating a detached User is rejected by domain validation."""
    repository = UserRepository(db_manager)
    with pytest.raises(InvalidInputError):
        repository.update(User(name="Aryan", hostel_or_city="Block C"))


def test_activity_repository_saves_all_subclasses(db_manager: DatabaseManager, user: User) -> None:
    """All concrete activities persist normalized type and unit fields."""
    activity_repository = ActivityRepository(db_manager)

    activities = [
        TransportActivity("2026-12-01", "car", 10, user_id=user.user_id),
        ElectricityActivity("2026-12-02", 5, user_id=user.user_id),
        FoodActivity("2026-12-03", "rice_meal", 2, user_id=user.user_id),
        WasteActivity("2026-12-04", "plastic", 3, user_id=user.user_id),
    ]

    ids = [activity_repository.add(activity, 1.25, "test-v1") for activity in activities]

    assert all(isinstance(activity_id, int) for activity_id in ids)

    with db_manager.get_connection() as connection:
        rows = connection.execute(
            "SELECT activity_type, unit, co2e_kg, factor_version FROM activities ORDER BY id"
        ).fetchall()

    assert [row["activity_type"] for row in rows] == ["car", "per_kwh", "rice_meal", "plastic"]
    assert [row["unit"] for row in rows] == ["km", "kWh", "serving", "kg"]
    assert all(row["co2e_kg"] == 1.25 for row in rows)
    assert all(row["factor_version"] == "test-v1" for row in rows)


def test_activity_filtering_and_polymorphic_reconstruction(db_manager: DatabaseManager, user: User) -> None:
    """Date/category filters work and concrete classes are reconstructed."""
    activity_repository = ActivityRepository(db_manager)
    activities = [
        TransportActivity("2026-12-01", "car", 10, user_id=user.user_id),
        ElectricityActivity("2026-12-08", 5, user_id=user.user_id),
        FoodActivity("2026-12-12", "rice_meal", 2, user_id=user.user_id),
    ]
    for activity in activities:
        activity_repository.add(activity, 2.0, "test-v1")

    filtered = activity_repository.get_by_user(
        user.user_id,
        start_date=date(2026, 12, 1),
        end_date=date(2026, 12, 8),
        category="electricity",
    )
    assert len(filtered) == 1
    assert isinstance(filtered[0]["activity"], ElectricityActivity)
    assert filtered[0]["co2e_kg"] == 2.0
    assert filtered[0]["factor_version"] == "test-v1"

    log = activity_repository.get_user_activity_log(user.user_id)
    reconstructed = log.get_all()
    assert len(reconstructed) == 3
    assert isinstance(reconstructed[0], FoodActivity)
    assert isinstance(reconstructed[1], ElectricityActivity)
    assert isinstance(reconstructed[2], TransportActivity)


def test_activity_delete(db_manager: DatabaseManager, user: User) -> None:
    """A single activity can be deleted by primary key."""
    activity_repository = ActivityRepository(db_manager)
    activity_id = activity_repository.add(
        WasteActivity("2026-12-09", "plastic", 3, user_id=user.user_id),
        4.0,
        "test-v1",
    )

    assert activity_repository.delete(activity_id) is True
    assert activity_repository.delete(activity_id) is False


def test_user_delete_cascades_activities(db_manager: DatabaseManager, user: User) -> None:
    """Deleting a user cascades to its associated activities."""
    activity_repository = ActivityRepository(db_manager)
    activity_repository.add(
        TransportActivity("2026-12-09", "car", 10, user_id=user.user_id),
        2.5,
        "test-v1",
    )

    user_repository = UserRepository(db_manager)
    assert user_repository.delete(user.user_id) is True
    assert activity_repository.get_by_user(user.user_id) == []


def test_activity_add_requires_user_id(db_manager: DatabaseManager) -> None:
    """Activities cannot be persisted before association with a user."""
    activity_repository = ActivityRepository(db_manager)
    activity = TransportActivity("2026-12-09", "car", 10)

    with pytest.raises(InvalidInputError):
        activity_repository.add(activity, 2.5, "test-v1")
