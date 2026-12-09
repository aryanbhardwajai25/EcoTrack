"""Flask application factory for EcoTrack's web shell."""

from flask import Flask, session

from ..repositories.activity_repository import ActivityRepository
from ..repositories.database import DatabaseManager
from ..repositories.user_repository import UserRepository
from ..services.analytics_service import AnalyticsService
from ..services.emission_service import EmissionService
from ..services.simulator_service import SimulatorService
from ..utils.factor_loader import EmissionFactors


def create_app(
    db_path: str = "data/ecotrack.db",
    factors_path: str = "config/emission_factors.json",
) -> Flask:
    """Create and configure the Flask application and repository dependencies."""
    app = Flask(__name__)
    app.secret_key = "ecotrack-dev-secret"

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
        return {
            "active_user": active_user,
            "all_users": all_users,
            "factor_version": factors.version,
            "unverified_placeholders_active": not verified_categories,
        }

    from .routes import web_routes

    app.register_blueprint(web_routes)
    return app
