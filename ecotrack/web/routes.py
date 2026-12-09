"""Thin Flask controllers for EcoTrack profiles and activity logging."""

from flask import Blueprint, flash, redirect, render_template, request, session

from ..models.electricity import ElectricityActivity
from ..models.food import FoodActivity
from ..models.transport import TransportActivity
from ..models.user import User
from ..models.waste import WasteActivity
from ..services.simulator_service import Scenario
from ..utils.exceptions import EcoTrackError

web_routes = Blueprint("web", __name__)


def _extensions():
    """Return application repositories and services from app extensions."""
    from flask import current_app

    return current_app.extensions


def _active_user():
    """Resolve the active user, or return None if no valid session profile exists."""
    user_id = session.get("user_id")
    if user_id is None:
        return None
    return _extensions()["user_repository"].get_by_id(int(user_id))


@web_routes.route("/", methods=["GET"])
def index():
    """Display the active user's logged activity summary."""
    extensions = _extensions()
    user_repository = extensions["user_repository"]
    users = user_repository.get_all()
    if not users:
        return redirect("/profiles")

    active_user = _active_user()
    if active_user is None:
        active_user = users[0]
        session["user_id"] = active_user.user_id

    records = extensions["activity_repository"].get_by_user(active_user.user_id)
    activities = [record["activity"] for record in records]
    total = extensions["emission_service"].calculate_total_emission(activities)
    return render_template(
        "index.html",
        activity_records=records,
        activity_count=len(records),
        total_emissions=total,
    )


@web_routes.route("/profiles", methods=["GET", "POST"])
def profiles():
    """List profiles and create a new profile."""
    extensions = _extensions()
    user_repository = extensions["user_repository"]

    if request.method == "POST":
        try:
            user = User(
                name=request.form.get("name", ""),
                hostel_or_city=request.form.get("hostel_or_city", ""),
            )
            user_repository.create(user)
            session["user_id"] = user.user_id
            flash("Profile created successfully.", "success")
            return redirect("/")
        except EcoTrackError as exc:
            flash(str(exc), "error")

    return render_template("profiles.html", profiles=user_repository.get_all())


@web_routes.route("/profiles/select/<int:user_id>", methods=["POST"])
def select_profile(user_id: int):
    """Switch the active user profile."""
    user = _extensions()["user_repository"].get_by_id(user_id)
    if user is None:
        flash("Profile not found.", "error")
        return redirect("/profiles")
    session["user_id"] = user.user_id
    flash(f"Switched to {user.name}.", "success")
    return redirect("/")


@web_routes.route("/profiles/<int:user_id>/delete", methods=["POST"])
def delete_profile(user_id: int):
    """Delete a profile and clear the session if it was active."""
    deleted = _extensions()["user_repository"].delete(user_id)
    if session.get("user_id") == user_id:
        session.pop("user_id", None)
    if deleted:
        flash("Profile deleted.", "success")
    else:
        flash("Profile not found.", "error")
    return redirect("/profiles")


@web_routes.route("/log", methods=["GET", "POST"])
def log_activity():
    """Display and process the activity logging form."""
    extensions = _extensions()
    active_user = _active_user()
    if active_user is None:
        flash("Create or select a profile before logging activity.", "error")
        return redirect("/profiles")

    factors = extensions["emission_factors"]
    factor_options = {
        "transport": factors.get_category_items("transport"),
        "food": factors.get_category_items("food"),
        "waste": factors.get_category_items("waste"),
    }

    if request.method == "POST":
        try:
            category = request.form.get("category", "").strip().lower()
            activity_date = request.form.get("activity_date", "")
            notes = request.form.get("notes", "")

            if category == "transport":
                activity = TransportActivity(
                    activity_date=activity_date,
                    mode=request.form.get("mode", ""),
                    distance_km=float(request.form.get("distance_km", "")),
                    notes=notes,
                    user_id=active_user.user_id,
                )
            elif category == "electricity":
                activity = ElectricityActivity(
                    activity_date=activity_date,
                    units_kwh=float(request.form.get("units_kwh", "")),
                    notes=notes,
                    user_id=active_user.user_id,
                )
            elif category == "food":
                activity = FoodActivity(
                    activity_date=activity_date,
                    food_item=request.form.get("food_item", ""),
                    servings=float(request.form.get("servings", "")),
                    notes=notes,
                    user_id=active_user.user_id,
                )
            elif category == "waste":
                activity = WasteActivity(
                    activity_date=activity_date,
                    waste_type=request.form.get("waste_type", ""),
                    weight_kg=float(request.form.get("weight_kg", "")),
                    notes=notes,
                    user_id=active_user.user_id,
                )
            else:
                raise EcoTrackError("Please select a valid activity category.")

            emission_service = extensions["emission_service"]
            co2e_kg = emission_service.calculate_activity_emission(activity)
            extensions["activity_repository"].add(
                activity,
                co2e_kg,
                emission_service.factor_version,
            )
            flash(f"Activity logged. Estimated CO2e: {co2e_kg:.4f} kg.", "success")
            return redirect("/")
        except (ValueError, EcoTrackError) as exc:
            flash(str(exc), "error")

    return render_template(
        "log_activity.html",
        factor_options=factor_options,
    )


@web_routes.route("/activities/<int:activity_id>/delete", methods=["POST"])
def delete_activity(activity_id: int):
    """Delete one activity and return to the summary."""
    deleted = _extensions()["activity_repository"].delete(activity_id)
    if deleted:
        flash("Activity deleted.", "success")
    else:
        flash("Activity not found.", "error")
    return redirect("/")


@web_routes.route("/dashboard", methods=["GET"])
def dashboard():
    """Render period-filtered analytics for the active profile."""
    active_user = _active_user()
    if active_user is None:
        flash("Create or select a profile before viewing analytics.", "error")
        return redirect("/profiles")

    extensions = _extensions()
    period = request.args.get("period", "weekly").strip().lower()
    try:
        records = extensions["activity_repository"].get_by_user(active_user.user_id)
        summary = extensions["analytics_service"].build_dashboard_summary(records, period)
    except EcoTrackError as exc:
        flash(str(exc), "error")
        period = "weekly"
        summary = extensions["analytics_service"].build_dashboard_summary(records, period)

    return render_template("dashboard.html", summary=summary, period=period)


@web_routes.route("/simulator", methods=["GET", "POST"])
def simulator():
    """Run presets or custom what-if scenarios on an isolated copy."""
    active_user = _active_user()
    if active_user is None:
        flash("Create or select a profile before opening the simulator.", "error")
        return redirect("/profiles")

    extensions = _extensions()
    simulator_service = extensions["simulator_service"]
    factors = extensions["emission_factors"]
    activity_log = extensions["activity_repository"].get_user_activity_log(active_user.user_id)
    presets = simulator_service.get_preset_scenarios()
    factor_options = {
        category: factors.get_category_items(category)
        for category in ("transport", "electricity", "food", "waste")
    }

    result = None
    if request.method == "POST":
        try:
            if request.form.get("preset_index"):
                preset_index = int(request.form["preset_index"])
                if preset_index < 0 or preset_index >= len(presets):
                    raise EcoTrackError("Please select a valid preset scenario.")
                scenario = presets[preset_index]
            else:
                category = request.form.get("category", "").strip().lower()
                action_type = request.form.get("action_type", "").strip().lower()
                reduction_text = request.form.get("reduction_percent", "0")
                scenario = Scenario(
                    name=request.form.get("name", "Custom scenario").strip() or "Custom scenario",
                    category=category,
                    action_type=action_type,
                    from_item=request.form.get("from_item") or None,
                    to_item=request.form.get("to_item") or None,
                    reduction_percent=float(reduction_text),
                )
            result = simulator_service.simulate(activity_log, scenario)
        except (ValueError, EcoTrackError) as exc:
            flash(str(exc), "error")
    else:
        if presets:
            result = simulator_service.simulate(activity_log, presets[0])

    return render_template(
        "simulator.html",
        result=result,
        presets=presets,
        factor_options=factor_options,
    )
