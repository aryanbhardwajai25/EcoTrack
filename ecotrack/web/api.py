"""JSON API for the interactive EcoTrack frontend."""

from datetime import date

from flask import Blueprint, current_app, jsonify, request, session

from ..models.activity_factory import ActivityFactory
from ..utils.exceptions import EcoTrackError
from ..services.simulator_service import Scenario

api_routes = Blueprint("api", __name__, url_prefix="/api")


def _active_user():
    user_id = session.get("user_id")
    return current_app.extensions["user_repository"].get_by_id(int(user_id)) if user_id is not None else None


def _error(message: str, status: int):
    return jsonify({"error": message}), status


@api_routes.get("/me")
def me():
    user = _active_user()
    if user is None:
        return _error("No active user", 401)
    return jsonify({"user_id": user.user_id, "name": user.name, "hostel_or_city": user.hostel_or_city, "diet_type": user.diet_type, "home_type": user.home_type})


@api_routes.get("/factors")
def factors():
    loader = current_app.extensions["emission_factors"]
    categories = {}
    for category in ("transport", "electricity", "food", "waste"):
        items = []
        for item in loader.get_category_items(category):
            metadata = loader.get_factor_metadata(category, item)
            items.append({"item": item, "unit": metadata.get("unit"), "value": float(metadata["value"]), "verified": metadata.get("verified") is True, **({"diet_type": metadata["diet_type"]} if metadata.get("diet_type") else {})})
        categories[category] = items
    return jsonify({"factor_version": loader.version, "categories": categories})


@api_routes.post("/preview")
def preview():
    if _active_user() is None:
        return _error("No active user", 401)
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return _error("Request body must be a JSON object", 400)
    try:
        if not all(key in payload for key in ("category", "quantity")):
            return _error("category and quantity are required", 400)
        activity = ActivityFactory.create(payload.get("category"), payload.get("item"), payload.get("quantity"), date.today(), user_id=session["user_id"])
        service = current_app.extensions["emission_service"]
        details = service.evaluate_activity(activity)
        return jsonify({"co2e_kg": details["co2e_kg"], "factor_version": details["factor_version"], "verified": details["verified"]})
    except (EcoTrackError, TypeError, ValueError, KeyError) as exc:
        return _error(str(exc), 400)


@api_routes.get("/activities")
def activities():
    user = _active_user()
    if user is None:
        return _error("No active user", 401)
    repository = current_app.extensions["activity_repository"]
    records = repository.get_by_user(user.user_id, category=request.args.get("category"))
    period = request.args.get("period")
    if period:
        try:
            records = current_app.extensions["analytics_service"].filter_by_period(records, period)
        except EcoTrackError as exc:
            return _error(str(exc), 400)
    output = []
    for record in records:
        activity = record["activity"]
        output.append({"id": record["id"], "category": activity.category, "item": ActivityFactory.item_for(activity), "quantity": activity.quantity, "activity_date": activity.activity_date.isoformat(), "notes": activity.notes, "co2e_kg": record["co2e_kg"], "factor_version": record["factor_version"]})
    return jsonify({"activities": output})


@api_routes.post("/activities")
def create_activities():
    user = _active_user()
    if user is None:
        return _error("No active user", 401)
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not isinstance(payload.get("items"), list) or not payload["items"]:
        return _error("activity_date and a non-empty items list are required", 400)
    built = []
    for index, row in enumerate(payload["items"], start=1):
        try:
            if not isinstance(row, dict):
                raise ValueError("row must be an object")
            built.append(ActivityFactory.create(row.get("category"), row.get("item"), row.get("quantity"), payload.get("activity_date"), row.get("notes", ""), user.user_id))
        except (EcoTrackError, TypeError, ValueError) as exc:
            return _error(f"Row {index}: {exc}", 400)
    service = current_app.extensions["emission_service"]
    emissions = []
    for index, activity in enumerate(built, start=1):
        try:
            emissions.append(service.calculate_activity_emission(activity))
        except (EcoTrackError, TypeError, ValueError, KeyError) as exc:
            return _error(f"Row {index}: {exc}", 400)
    repository = current_app.extensions["activity_repository"]
    ids = [repository.add(activity, value, service.factor_version) for activity, value in zip(built, emissions)]
    current_app.extensions["challenge_service"].update(user.user_id, repository.get_by_user(user.user_id))
    return jsonify({"created": len(ids), "ids": ids}), 201


@api_routes.delete("/activities/<int:activity_id>")
def delete_activity(activity_id: int):
    user = _active_user()
    if user is None:
        return _error("No active user", 401)
    repository = current_app.extensions["activity_repository"]
    if not any(record["id"] == activity_id for record in repository.get_by_user(user.user_id)):
        return _error("Activity not found", 404)
    repository.delete(activity_id)
    return jsonify({"deleted": True})


@api_routes.get("/dashboard")
def dashboard():
    user = _active_user()
    if user is None:
        return _error("No active user", 401)
    records = current_app.extensions["activity_repository"].get_by_user(user.user_id)
    period = request.args.get("period", "weekly")
    try:
        summary = current_app.extensions["analytics_service"].build_dashboard_summary(records, period)
    except EcoTrackError as exc:
        return _error(str(exc), 400)
    return jsonify(summary)


@api_routes.get("/eco-score")
def eco_score():
    user = _active_user()
    if user is None:
        return _error("No active user", 401)
    records = current_app.extensions["activity_repository"].get_by_user(user.user_id)
    score = current_app.extensions["eco_score_service"].calculate(records)
    return jsonify({"score": score.score, "grade": score.grade, "trend_vs_last_week": score.trend_vs_last_week, "breakdown": score.breakdown})


@api_routes.get("/recommendations")
def recommendations():
    user = _active_user()
    if user is None:
        return _error("No active user", 401)
    records = current_app.extensions["activity_repository"].get_by_user(user.user_id)
    analytics = current_app.extensions["analytics_service"]
    summary = analytics.build_dashboard_summary(records, "weekly")
    from ..models.user import ActivityLog
    log = ActivityLog([record["activity"] for record in records])
    recommendations = current_app.extensions["recommendation_service"].recommend(summary, log, records)
    return jsonify({"recommendations": recommendations})


@api_routes.get("/challenges")
def challenges():
    user = _active_user()
    if user is None:
        return _error("No active user", 401)
    records = current_app.extensions["activity_repository"].get_by_user(user.user_id)
    return jsonify(current_app.extensions["challenge_service"].update(user.user_id, records))


@api_routes.get("/presets")
def presets():
    items = current_app.extensions["simulator_service"].get_preset_scenarios()
    return jsonify({"presets": [scenario.__dict__ for scenario in items]})


@api_routes.post("/simulate")
def simulate():
    user = _active_user()
    if user is None:
        return _error("No active user", 401)
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return _error("Request body must be a JSON object", 400)
    service = current_app.extensions["simulator_service"]
    options = service.get_preset_scenarios()
    try:
        if isinstance(payload.get("scenarios"), list):
            combined = True
            scenarios = [Scenario(name=str(row.get("name", "Change")), category=row.get("category", ""), action_type=row.get("action_type", ""), from_item=row.get("from_item"), to_item=row.get("to_item"), reduction_percent=float(row.get("reduction_percent", 0))) for row in payload["scenarios"]]
            scenario_name = str(payload.get("name", "Combined changes"))
        elif any(key in payload for key in ("electricity_reduction", "transport_to", "waste_reduction", "swap_meat")):
            combined = True
            scenarios = []
            if float(payload.get("electricity_reduction", 0)) > 0:
                scenarios.append(Scenario("Reduce electricity", "electricity", "percent_reduction", reduction_percent=float(payload["electricity_reduction"])))
            if payload.get("transport_to") in {"bus", "cycling"}:
                scenarios.append(Scenario("Change commute", "transport", "replace_item", "car", payload["transport_to"]))
            if float(payload.get("waste_reduction", 0)) > 0:
                scenarios.append(Scenario("Reduce waste", "waste", "percent_reduction", reduction_percent=float(payload["waste_reduction"])))
            if payload.get("swap_meat"):
                scenarios.append(Scenario("Choose a vegetarian meal", "food", "replace_item", "mutton", "rice_meal"))
            scenario_name = "Your combined changes"
        elif "preset_index" in payload:
            combined = False
            index = int(payload["preset_index"])
            if not 0 <= index < len(options):
                return _error("Invalid preset_index", 400)
            scenario = options[index]
        else:
            combined = False
            scenario = Scenario(name=str(payload.get("name", "Custom scenario")), category=payload.get("category", ""), action_type=payload.get("action_type", ""), from_item=payload.get("from_item"), to_item=payload.get("to_item"), reduction_percent=float(payload.get("reduction_percent", 0)))
        records = current_app.extensions["activity_repository"].get_by_user(user.user_id)
        from ..models.user import ActivityLog
        log = ActivityLog([record["activity"] for record in records])
        result = service.simulate_many(log, scenarios, scenario_name, records) if combined else service.simulate(log, scenario, records)
        return jsonify({"scenario_name": result.scenario_name, "baseline_co2e_kg": result.baseline_co2e_kg, "simulated_co2e_kg": result.simulated_co2e_kg, "potential_savings_kg": result.potential_savings_kg, "savings_percent": result.savings_percent, "baseline_by_category": result.baseline_by_category, "simulated_by_category": result.simulated_by_category, "factor_version": result.factor_version})
    except (EcoTrackError, TypeError, ValueError) as exc:
        return _error(str(exc), 400)
