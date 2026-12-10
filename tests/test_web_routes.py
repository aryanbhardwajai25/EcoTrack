"""Flask route tests for the EcoTrack web shell."""

from datetime import date

import pytest

from ecotrack.web import create_app


@pytest.fixture
def app():
    """Create an isolated in-memory Flask application."""
    application = create_app(db_path=":memory:")
    application.config.update(TESTING=True)
    return application


@pytest.fixture
def client(app):
    """Provide a Flask test client."""
    return app.test_client()


def test_empty_database_redirects_to_profiles(client) -> None:
    """The root redirects to profile setup when no users exist."""
    response = client.get("/")
    assert response.status_code == 302
    assert "/profiles" in response.headers["Location"]


def test_invalid_summary_date_falls_back_to_today(client) -> None:
    """Malformed dates warn and use today's date for the daily summary."""
    client.post(
        "/profiles",
        data={"name": "Aryan", "hostel_or_city": "Block C"},
        follow_redirects=True,
    )

    response = client.get("/?date=not-a-date")

    assert response.status_code == 200
    assert b"Invalid date. Showing today's activity summary." in response.data
    assert f'value="{date.today().isoformat()}"'.encode() in response.data


def test_create_profile(client) -> None:
    """A profile POST creates and activates a user."""
    response = client.post(
        "/profiles",
        data={"name": "Aryan", "hostel_or_city": "Block C"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Aryan" in response.data


def test_invalid_profile_name_flashes_error(client) -> None:
    """Blank profile input is handled as a validation error."""
    response = client.post(
        "/profiles",
        data={"name": "   ", "hostel_or_city": "Block C"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Name must be a non-empty string" in response.data


def test_log_all_categories_and_view_index(client) -> None:
    """All four supported activity categories can be posted and viewed."""
    client.post(
        "/profiles",
        data={"name": "Aryan", "hostel_or_city": "Block C"},
        follow_redirects=True,
    )

    posts = [
        {
            "category": "transport",
            "activity_date": "2026-12-01",
            "mode": "car",
            "distance_km": "10",
            "notes": "Hostel commute",
        },
        {
            "category": "electricity",
            "activity_date": "2026-12-02",
            "units_kwh": "5",
            "notes": "Room usage",
        },
        {
            "category": "food",
            "activity_date": "2026-12-03",
            "food_item": "rice_meal",
            "servings": "2",
            "notes": "Lunch",
        },
        {
            "category": "waste",
            "activity_date": "2026-12-04",
            "waste_type": "plastic",
            "weight_kg": "3",
            "notes": "Recycling",
        },
    ]

    for form in posts:
        response = client.post("/log", data=form, follow_redirects=True)
        assert response.status_code == 200

    index = client.get("/")
    assert index.status_code == 200
    assert b"Logged activities" in index.data
    assert b"Hostel commute" in index.data
    assert b"Room usage" in index.data
    assert b"Lunch" in index.data
    assert b"Recycling" in index.data


def test_negative_distance_flashes_error(client) -> None:
    """Negative quantity input returns a flashed validation error."""
    client.post(
        "/profiles",
        data={"name": "Aryan", "hostel_or_city": "Block C"},
        follow_redirects=True,
    )

    response = client.post(
        "/log",
        data={
            "category": "transport",
            "activity_date": "2026-12-09",
            "mode": "car",
            "distance_km": "-10",
            "notes": "",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Quantity must be a non-negative number" in response.data


def test_batch_logging_saves_three_meals_and_transport(client) -> None:
    """Multiple food rows and a transport row are stored as one dated batch."""
    client.post(
        "/profiles",
        data={"name": "Aryan", "hostel_or_city": "Block C"},
        follow_redirects=True,
    )
    activity_date = "2026-12-10"
    response = client.post(
        "/log",
        data={
            "activity_date": activity_date,
            "category": ["food", "food", "food", "transport"],
            "item": ["rice_meal", "chicken", "egg", "car"],
            "quantity": ["1", "1", "2", "10"],
            "notes": ["Breakfast", "Lunch", "Snack", "Commute"],
        },
        follow_redirects=True,
    )

    records = client.application.extensions["activity_repository"].get_by_user(1)
    assert response.status_code == 200
    assert len(records) == 4
    assert {record["activity"].activity_date.isoformat() for record in records} == {activity_date}
    assert b"Logged 4 activities for 2026-12-10" in response.data
    assert b"Combined estimated CO2e: 5.6980 kg." in response.data


def test_batch_validation_is_atomic(client) -> None:
    """A bad later row prevents all earlier rows in that batch being saved."""
    client.post(
        "/profiles",
        data={"name": "Aryan", "hostel_or_city": "Block C"},
        follow_redirects=True,
    )

    response = client.post(
        "/log",
        data={
            "activity_date": "2026-12-10",
            "category": ["food", "transport"],
            "item": ["rice_meal", "car"],
            "quantity": ["1", "-1"],
            "notes": ["Breakfast", "Commute"],
        },
        follow_redirects=True,
    )

    records = client.application.extensions["activity_repository"].get_by_user(1)
    assert response.status_code == 200
    assert records == []
    assert b"Row 2: Quantity must be a non-negative number" in response.data


def test_index_shows_combined_selected_day_summary(client) -> None:
    """A selected day combines food and transport emissions in the summary."""
    client.post(
        "/profiles",
        data={"name": "Aryan", "hostel_or_city": "Block C"},
        follow_redirects=True,
    )
    client.post(
        "/log",
        data={
            "activity_date": "2026-12-10",
            "category": ["food", "transport"],
            "item": ["rice_meal", "car"],
            "quantity": ["2", "10"],
            "notes": ["Dinner", "Commute"],
        },
    )

    response = client.get("/?date=2026-12-10")
    assert response.status_code == 200
    assert b"Single-Day Combined Footprint" in response.data
    assert b"3.9280" in response.data
    assert b"Food: 2.2200 kg" in response.data
    assert b"Transport: 1.7080 kg" in response.data


def test_delete_activity(client) -> None:
    """Deleting an activity removes it from the index."""
    client.post(
        "/profiles",
        data={"name": "Aryan", "hostel_or_city": "Block C"},
        follow_redirects=True,
    )
    client.post(
        " /log".strip(),
        data={
            "category": "waste",
            "activity_date": "2026-12-09",
            "waste_type": "plastic",
            "weight_kg": "3",
            "notes": "Delete me",
        },
        follow_redirects=True,
    )

    extensions = client.application.extensions
    records = extensions["activity_repository"].get_by_user(1)
    assert len(records) == 1

    response = client.post(
        f"/activities/{records[0]['id']}/delete",
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"Delete me" not in response.data
