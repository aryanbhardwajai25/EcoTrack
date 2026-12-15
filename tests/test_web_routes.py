"""Flask route tests for the EcoTrack web shell."""

from datetime import date

import pytest
import re

from ecotrack.web import create_app


@pytest.fixture
def app():
    """Create an isolated in-memory Flask application."""
    import os
    os.environ["ECOTRACK_SECRET_KEY"] = "test-secret"
    application = create_app(db_path=":memory:")
    application.config.update(TESTING=True)
    application.secret_key = "test-secret"
    return application


@pytest.fixture
def client(app):
    """Provide a Flask test client."""
    return app.test_client()


def submit(client,url, data=None, **kwargs):
    page = client.get("/profiles")
    token = re.search(rb'name="csrf_token" value="([^"]+)"', page.data).group(1).decode()
    payload = dict(data or {})
    payload["csrf_token"] = token
    return client.post(url, data=payload, **kwargs)


def test_empty_database_redirects_to_profiles(client) -> None:
    """The root redirects to profile setup when no users exist."""
    response = client.get("/")
    assert response.status_code == 302
    assert "/profiles" in response.headers["Location"]


def test_invalid_summary_date_falls_back_to_today(client) -> None:
    """Malformed dates warn and use today's date for the daily summary."""
    submit(client,
        "/profiles",
        data={"name": "Aryan", "hostel_or_city": "Block C"},
        follow_redirects=True,
    )

    response = client.get("/?date=not-a-date")

    assert response.status_code == 200
    assert f'value="{date.today().isoformat()}"'.encode() in response.data


def test_create_profile(client) -> None:
    """A profile POST creates and activates a user."""
    response = submit(client,
        "/profiles",
        data={"name": "Aryan", "hostel_or_city": "Block C"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Aryan" in response.data


def test_profile_edit_saves_preferences(client) -> None:
    submit(client, "/profiles", data={"name": "Aryan", "hostel_or_city": "Block C"})
    page = client.get("/profiles/1/edit")
    assert page.status_code == 200
    response = submit(client, "/profiles/1/edit", data={"name": "Aryan S", "hostel_or_city": "Block D", "diet_type": "veg", "home_type": "home"})
    user = client.application.extensions["user_repository"].get_by_id(1)
    assert response.status_code == 302
    assert (user.name, user.hostel_or_city, user.diet_type, user.home_type) == ("Aryan S", "Block D", "veg", "home")


def test_invalid_profile_name_flashes_error(client) -> None:
    """Blank profile input is handled as a validation error."""
    response = submit(client,
        "/profiles",
        data={"name": "   ", "hostel_or_city": "Block C"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Please check the details and try again." in response.data


def test_log_all_categories_and_view_index(client) -> None:
    """All four supported activity categories can be posted and viewed."""
    submit(client,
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
        response = submit(client,"/log", data=form, follow_redirects=True)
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
    submit(client,
        "/profiles",
        data={"name": "Aryan", "hostel_or_city": "Block C"},
        follow_redirects=True,
    )

    response = submit(client,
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
    assert b"Activity 1 needs attention" in response.data


def test_batch_logging_saves_three_meals_and_transport(client) -> None:
    """Multiple food rows and a transport row are stored as one dated batch."""
    submit(client,
        "/profiles",
        data={"name": "Aryan", "hostel_or_city": "Block C"},
        follow_redirects=True,
    )
    activity_date = "2026-12-10"
    response = submit(client,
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
    submit(client,
        "/profiles",
        data={"name": "Aryan", "hostel_or_city": "Block C"},
        follow_redirects=True,
    )

    response = submit(client,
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
    assert b"Activity 2 needs attention" in response.data


def test_index_shows_combined_selected_day_summary(client) -> None:
    """A selected day combines food and transport emissions in the summary."""
    submit(client,
        "/profiles",
        data={"name": "Aryan", "hostel_or_city": "Block C"},
        follow_redirects=True,
    )
    submit(client,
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
    submit(client,
        "/profiles",
        data={"name": "Aryan", "hostel_or_city": "Block C"},
        follow_redirects=True,
    )
    submit(client,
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

    response = submit(client,
        f"/activities/{records[0]['id']}/delete",
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"Delete me" not in response.data


def test_post_without_csrf_token_is_rejected(client) -> None:
    assert client.post("/profiles", data={"name": "Aryan", "hostel_or_city": "Block C"}).status_code == 403


def test_user_cannot_delete_another_profiles_data(client) -> None:
    submit(client,"/profiles", data={"name": "A", "hostel_or_city": "Block A"})
    submit(client,"/log", data={"category": "waste", "activity_date": "2026-12-09", "waste_type": "plastic", "weight_kg": "3"})
    submit(client,"/profiles", data={"name": "B", "hostel_or_city": "Block B"})
    ext = client.application.extensions
    record = ext["activity_repository"].get_by_user(1)[0]

    assert submit(client,f"/activities/{record['id']}/delete").status_code == 403
    assert submit(client,"/profiles/1/delete").status_code == 403
    assert len(ext["activity_repository"].get_by_user(1)) == 1
    assert ext["user_repository"].get_by_id(1) is not None


def test_api_factors_and_me(client):
    assert client.get("/api/me").status_code == 401
    submit(client, "/profiles", data={"name": "API User", "hostel_or_city": "Block A"})
    me = client.get("/api/me")
    assert me.status_code == 200 and me.json["name"] == "API User"
    factors = client.get("/api/factors")
    assert factors.status_code == 200
    assert "transport" in factors.json["categories"]
    assert {"item", "unit", "value", "verified"} <= set(factors.json["categories"]["transport"][0])


def test_api_preview_validates_and_does_not_persist(client):
    submit(client, "/profiles", data={"name": "API User", "hostel_or_city": "Block A"})
    import re
    token = re.search(rb'name="csrf_token" value="([^"]+)"', client.get("/profiles").data).group(1).decode()
    before = client.application.extensions["activity_repository"].get_by_user(1)
    response = client.post("/api/preview", json={"category": "transport", "item": "car", "quantity": 10, "csrf_token": token})
    assert response.status_code == 200
    assert response.json["co2e_kg"] > 0
    assert "factor_version" in response.json and "verified" in response.json
    assert client.application.extensions["activity_repository"].get_by_user(1) == before
    bad = client.post("/api/preview", json={"category": "electricity", "quantity": -1, "csrf_token": token})
    assert bad.status_code == 400 and "error" in bad.json


def test_api_activities_filters_and_invalid_period(client):
    submit(client, "/profiles", data={"name": "API User", "hostel_or_city": "Block A"})
    submit(client, "/log", data={"category": "transport", "activity_date": date.today().isoformat(), "mode": "car", "distance_km": "5"})
    response = client.get("/api/activities?period=daily&category=transport")
    assert response.status_code == 200 and len(response.json["activities"]) == 1
    assert "co2e_kg" in response.json["activities"][0]
    assert client.get("/api/activities?period=yearly").status_code == 400


def test_api_batch_delete_dashboard_presets_and_simulate(client):
    submit(client, "/profiles", data={"name": "API User", "hostel_or_city": "Block A"})
    import re
    token = re.search(rb'name="csrf_token" value="([^"]+)"', client.get("/profiles").data).group(1).decode()
    headers = {"X-CSRF-Token": token}
    created = client.post("/api/activities", headers=headers, json={"activity_date": date.today().isoformat(), "items": [{"category": "transport", "item": "car", "quantity": 8}]})
    assert created.status_code == 201
    baseline_rows = client.application.extensions["activity_repository"].get_by_user(1)
    invalid = client.post("/api/activities", headers=headers, json={"activity_date": date.today().isoformat(), "items": [{"category": "food", "item": "rice_meal", "quantity": 1}, {"category": "unknown", "quantity": 2}]})
    assert invalid.status_code == 400 and "Row 2" in invalid.json["error"]
    assert len(client.application.extensions["activity_repository"].get_by_user(1)) == len(baseline_rows)
    assert client.get("/api/dashboard?period=daily").status_code == 200
    presets = client.get("/api/presets")
    assert presets.status_code == 200 and presets.json["presets"]
    simulated = client.post("/api/simulate", headers=headers, json={"preset_index": 0})
    assert simulated.status_code == 200 and "baseline_by_category" in simulated.json
    assert [row["id"] for row in client.application.extensions["activity_repository"].get_by_user(1)] == [row["id"] for row in baseline_rows]
    activity_id = created.json["ids"][0]
    assert client.delete(f"/api/activities/{activity_id}", headers=headers).status_code == 200


def test_api_delete_activity_refuses_other_profile(client):
    submit(client, "/profiles", data={"name": "First", "hostel_or_city": "Block A"})
    import re
    token = re.search(rb'name="csrf_token" value="([^"]+)"', client.get("/profiles").data).group(1).decode()
    response = client.post("/api/activities", headers={"X-CSRF-Token": token}, json={"activity_date": date.today().isoformat(), "items": [{"category": "food", "item": "rice_meal", "quantity": 1}]})
    activity_id = response.json["ids"][0]
    submit(client, "/profiles", data={"name": "Second", "hostel_or_city": "Block B"})
    denied = client.delete(f"/api/activities/{activity_id}", headers={"X-CSRF-Token": token})
    assert denied.status_code == 404


def test_transport_scene_loads_for_active_user(client):
    assert client.get("/log/transport").status_code in (302, 303)
    submit(client, "/profiles", data={"name": "Trip User", "hostel_or_city": "Block A"})
    response = client.get("/log/transport")
    assert response.status_code == 200
    assert b"road-scene" in response.data
    assert b"/static/js/scenes/transport.js" in response.data


def test_electricity_scene_loads_configured_appliances(client):
    submit(client, "/profiles", data={"name": "Room User", "hostel_or_city": "Block A"})
    response = client.get("/log/electricity")
    assert response.status_code == 200
    assert b"Fan" in response.data and b"Air conditioner" in response.data
    assert b"/static/js/scenes/electricity.js" in response.data


def test_food_scene_uses_api_backed_meal_builder(client):
    submit(client, "/profiles", data={"name": "Meal User", "hostel_or_city": "Block A"})
    response = client.get("/log/food")
    assert response.status_code == 200
    assert b"meal-plate" in response.data
    assert b"/static/js/scenes/food.js" in response.data
    factors = client.get("/api/factors").json["categories"]["food"]
    assert {"veg", "non-veg"} <= {item["diet_type"] for item in factors}


def test_waste_scene_loads_presets_and_clear_real_data_notice(client):
    submit(client, "/profiles", data={"name": "Waste User", "hostel_or_city": "Block A"})
    response = client.get("/log/waste")
    assert response.status_code == 200
    assert b"not just a game" in response.data
    assert b"waste.js" in response.data
    assert b"Plastic bottle" in response.data


def test_daily_log_hub_shows_date_and_scene_cards(client):
    submit(client, "/profiles", data={"name": "Hub User", "hostel_or_city": "Block A"})
    response = client.get("/log")
    assert response.status_code == 200
    assert b"Today so far" in response.data
    assert all(name in response.data for name in (b"Transport", b"Electricity", b"Food", b"Waste"))
    assert client.get("/log/quick").status_code == 200


def test_dashboard_shell_loads_api_period_tabs_and_accessibility(client):
    submit(client, "/profiles", data={"name": "Dash User", "hostel_or_city": "Block A"})
    response = client.get("/dashboard?period=weekly")
    assert response.status_code == 200
    assert b"/api/dashboard?period=" in response.data
    assert b"aria-label=\"Doughnut chart" in response.data
    assert b"This month" in response.data
    assert client.get("/api/dashboard?period=all").json["activity_count"] == 0


def test_simulator_combined_api_preserves_saved_records(client):
    submit(client, "/profiles", data={"name": "Sim User", "hostel_or_city": "Block A"})
    submit(client, "/log", data={"category": ["transport", "electricity"], "item": ["car", ""], "quantity": ["10", "10"], "activity_date": date.today().isoformat()})
    before = client.application.extensions["activity_repository"].get_by_user(1)
    import re
    token = re.search(rb'<meta name="csrf-token" content="([^"]+)"', client.get("/simulator").data).group(1).decode()
    response = client.post("/api/simulate", headers={"X-CSRF-Token": token}, json={"electricity_reduction": 25, "transport_to": "bus", "waste_reduction": 20, "swap_meat": True})
    assert response.status_code == 200
    assert response.json["potential_savings_kg"] > 0
    assert "transport" in response.json["simulated_by_category"]
    after = client.application.extensions["activity_repository"].get_by_user(1)
    assert [(r["id"], r["co2e_kg"]) for r in before] == [(r["id"], r["co2e_kg"]) for r in after]


def test_eco_score_and_recommendations_api(client):
    assert client.get("/api/eco-score").status_code == 401
    submit(client, "/profiles", data={"name": "Eco User", "hostel_or_city": "Block A"})
    score = client.get("/api/eco-score")
    assert score.status_code == 200 and {"score", "grade", "trend_vs_last_week", "breakdown"} <= set(score.json)
    assert score.json["score"] == 100
    empty_recs = client.get("/api/recommendations")
    assert empty_recs.status_code == 200 and empty_recs.json["recommendations"] == []
    submit(client, "/log", data={"category":"transport", "activity_date":date.today().isoformat(), "mode":"car", "distance_km":"10"})
    recs = client.get("/api/recommendations")
    assert recs.status_code == 200 and recs.json["recommendations"]
    assert "estimated_saving_kg" in recs.json["recommendations"][0]




