"""Flask application factory for EcoTrack's web shell."""

import os
import secrets

from flask import Flask, abort, g, request, session

from ..repositories.activity_repository import ActivityRepository
from ..repositories.database import DatabaseManager
from ..repositories.user_repository import UserRepository
from ..services.analytics_service import AnalyticsService
from ..services.emission_service import EmissionService
from ..services.simulator_service import SimulatorService
from ..services.eco_score_service import EcoScoreService
from ..services.recommendation_service import RecommendationService
from ..services.challenge_service import ChallengeService
from ..utils.factor_loader import EmissionFactors


def create_app(
    db_path: str = "data/ecotrack.db",
    factors_path: str = "config/emission_factors.json",
) -> Flask:
    """Create and configure the Flask application and repository dependencies."""
    app = Flask(__name__)
    secret_key = os.environ.get("ECOTRACK_SECRET_KEY")
    debug_mode = os.environ.get("FLASK_DEBUG", "").strip().lower() in {"1", "true", "yes", "on"}
    if not secret_key and debug_mode:
        secret_key = "ecotrack-dev-secret"
    if not secret_key:
        raise RuntimeError("ECOTRACK_SECRET_KEY must be set unless FLASK_DEBUG is enabled")
    app.secret_key = secret_key

    @app.before_request
    def protect_post_requests():
        if request.method == "POST":
            expected = session.get("csrf_token")
            json_body = request.get_json(silent=True)
            supplied = request.form.get("csrf_token", "")
            supplied = request.headers.get("X-CSRF-Token", supplied)
            if not supplied and isinstance(json_body, dict):
                supplied = json_body.get("csrf_token", "")
            if not expected or not secrets.compare_digest(expected, supplied):
                abort(403)

    @app.before_request
    def ensure_csrf_token():
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_urlsafe(32)

    @app.context_processor
    def inject_csrf_token():
        return {"csrf_token": session["csrf_token"]}

    db_manager = DatabaseManager(db_path)
    app.extensions["db_manager"] = db_manager
    app.extensions["user_repository"] = UserRepository(db_manager)
    app.extensions["activity_repository"] = ActivityRepository(db_manager)
    app.extensions["emission_factors"] = EmissionFactors(factors_path)
    app.extensions["emission_service"] = EmissionService(
        app.extensions["emission_factors"]
    )
    app.extensions["analytics_service"] = AnalyticsService()
    app.extensions["simulator_service"] = SimulatorService(
        app.extensions["emission_service"]
    )
    app.extensions["eco_score_service"] = EcoScoreService()
    app.extensions["recommendation_service"] = RecommendationService(app.extensions["simulator_service"])
    app.extensions["challenge_service"] = ChallengeService(db_manager)

    @app.context_processor
    def inject_layout_context() -> dict:
        """Expose active profile and factor status to every template."""
        user_repository = app.extensions["user_repository"]
        factors = app.extensions["emission_factors"]
        all_users = user_repository.get_all()
        active_user = None
        user_id = session.get("user_id")
        if user_id is not None:
            active_user = user_repository.get_by_id(int(user_id))
        verified_categories = [
            factor_item
            for category in ("transport", "electricity", "food", "waste")
            for factor_item in factors.get_category_items(category)
            if factors.is_verified(category, factor_item)
        ]
        eco_score = None
        if active_user is not None:
            records = app.extensions["activity_repository"].get_by_user(active_user.user_id)
            score = app.extensions["eco_score_service"].calculate(records)
            eco_score = score.score
        return {
            "active_user": active_user,
            "all_users": all_users,
            "factor_version": factors.version,
            "unverified_placeholders_active": not verified_categories,
            "eco_score": eco_score,
        }

    from .routes import web_routes
    from .api import api_routes

    app.register_blueprint(web_routes)
    app.register_blueprint(api_routes)
    return app
