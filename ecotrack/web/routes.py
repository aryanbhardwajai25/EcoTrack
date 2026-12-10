"""Thin Flask controllers for EcoTrack profiles and activity logging."""

from datetime import date

from flask import Blueprint, flash, redirect, render_template, request, session, url_for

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
    requested_date = request.args.get("date")
    selected_date = date.today()
    if "date" in request.args:
        try:
            parsed_date = date.fromisoformat(requested_date)
            if parsed_date.isoformat() != requested_date:
                raise ValueError
            selected_date = parsed_date
        except ValueError:
            flash("Invalid date. Showing today's activity summary.", "warning")

    daily_summary = extensions["analytics_service"].build_dashboard_summary(
        records,
        period="daily",
        reference_date=selected_date,
    )
    return render_template(
        "index.html",
        activity_records=records,
        activity_count=len(records),
        total_emissions=total,
        selected_date=selected_date.isoformat(),
        daily_summary=daily_summary,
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
    units = {
        "transport": "km",
        "electricity": "kWh",
        "food": "serving",
        "waste": "kg",
    }
    factor_metadata = {}
    for category, unit in units.items():
        factor_metadata[category] = [
            {
                "item": item,
                "unit": factors.get_factor_metadata(category, item).get("unit", unit),
                "quantity_unit": unit,
                "value": float(factors.get_factor_metadata(category, item)["value"]),
            }
            for item in factors.get_category_items(category)
        ]

    if request.method == "POST":
        categories = request.form.getlist("category")
        items = request.form.getlist("item")
        quantities = request.form.getlist("quantity")
        notes_list = request.form.getlist("notes")
        activity_date = request.form.get("activity_date", "")
        activities = []

        for index, raw_category in enumerate(categories):
            row_number = index + 1
            try:
                category = raw_category.strip().lower()
                item = items[index] if index < len(items) else ""
                quantity_text = quantities[index] if index < len(quantities) else ""
                notes = notes_list[index] if index < len(notes_list) else ""

                # Accept the previous single-entry form while the page uses the
                # shared category/item/quantity field names.
                if len(categories) == 1 and not item and not quantity_text:
                    legacy_fields = {
                        "transport": ("mode", "distance_km"),
                        "electricity": ("", "units_kwh"),
                        "food": ("food_item", "servings"),
                        "waste": ("waste_type", "weight_kg"),
                    }
                    if category in legacy_fields:
                        legacy_item, legacy_quantity = legacy_fields[category]
                        item = request.form.get(legacy_item, "") if legacy_item else ""
                        quantity_text = request.form.get(legacy_quantity, "")

                quantity = float(quantity_text)
                if category == "transport":
                    activity = TransportActivity(
                        activity_date=activity_date,
                        mode=item,
                        distance_km=quantity,
                        notes=notes,
                        user_id=active_user.user_id,
                    )
                elif category == "electricity":
                    activity = ElectricityActivity(
                        activity_date=activity_date,
                        units_kwh=quantity,
                        notes=notes,
                        user_id=active_user.user_id,
                    )
                elif category == "food":
                    activity = FoodActivity(
                        activity_date=activity_date,
                        food_item=item,
                        servings=quantity,
                        notes=notes,
                        user_id=active_user.user_id,
                    )
                elif category == "waste":
                    activity = WasteActivity(
                        activity_date=activity_date,
                        waste_type=item,
                        weight_kg=quantity,
                        notes=notes,
                        user_id=active_user.user_id,
                    )
                else:
                    raise EcoTrackError("Please select a valid activity category.")
                activities.append(activity)
            except (ValueError, EcoTrackError) as exc:
                flash(f"Row {row_number}: {exc}", "error")
                break
        else:
            if not activities:
                flash("Add at least one activity before saving.", "error")
            else:
                emission_service = extensions["emission_service"]
                emissions = []
                for index, activity in enumerate(activities):
                    try:
                        emissions.append(
                            emission_service.calculate_activity_emission(activity)
                        )
                    except (ValueError, EcoTrackError) as exc:
                        flash(f"Row {index + 1}: {exc}", "error")
                        break
                else:
                    repository = extensions["activity_repository"]
                    for activity, co2e_kg in zip(activities, emissions):
                        repository.add(
                            activity,
                            co2e_kg,
                            emission_service.factor_version,
                        )
                    combined_emissions = sum(emissions)
                    flash(
                        f"Logged {len(activities)} activities for {activity_date}. "
                        f"Combined estimated CO2e: {combined_emissions:.4f} kg.",
                        "success",
                    )
                    return redirect(url_for("web.index", date=activity_date))

    return render_template(
        "log_activity.html",
        factor_metadata=factor_metadata,
        selected_activity_date=request.args.get("date") or date.today().isoformat(),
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
