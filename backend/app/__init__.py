"""
FoodieAI – Flask Application Factory
Initialises extensions, registers blueprints, configures CORS & rate-limiting.
"""

import logging
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_cors import CORS
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

from .config import config

# ── Extension singletons (imported by other modules) ─────────────────────────
db = SQLAlchemy()
limiter = Limiter(key_func=get_remote_address, default_limits=["200 per minute"])


def create_app(env: str = "default") -> Flask:
    """
    Application factory.

    Args:
        env: One of 'development', 'production', 'testing', 'default'.

    Returns:
        Configured Flask application instance.
    """
    app = Flask(__name__)

    # ── Load configuration ────────────────────────────────────────────────────
    app.config.from_object(config[env])

    # ── Logging ───────────────────────────────────────────────────────────────
    logging.basicConfig(
        level=getattr(logging, app.config.get("LOG_LEVEL", "INFO")),
        format="%(asctime)s [%(levelname)s] %(name)s – %(message)s",
    )
    logger = logging.getLogger(__name__)
    logger.info("Starting FoodieAI backend in '%s' mode", env)

    # ── SQLAlchemy ────────────────────────────────────────────────────────────
    db.init_app(app)

    # ── CORS ──────────────────────────────────────────────────────────────────
    CORS(
        app,
        origins=app.config["CORS_ORIGINS"],
        supports_credentials=True,
        methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-Session-ID"],
    )

    # ── Rate Limiting ─────────────────────────────────────────────────────────
    limiter.init_app(app)

    # ── Blueprints ────────────────────────────────────────────────────────────
    from .routes.chat import chat_bp
    from .routes.foods import foods_bp
    from .routes.favorites import favorites_bp
    from .routes.history import history_bp
    from .routes.preferences import preferences_bp

    app.register_blueprint(chat_bp, url_prefix="/api")
    app.register_blueprint(foods_bp, url_prefix="/api")
    app.register_blueprint(favorites_bp, url_prefix="/api")
    app.register_blueprint(history_bp, url_prefix="/api")
    app.register_blueprint(preferences_bp, url_prefix="/api")

    # ── Database init ─────────────────────────────────────────────────────────
    with app.app_context():
        db.create_all()
        logger.info("Database tables created/verified.")

    # ── Health-check endpoint ─────────────────────────────────────────────────
    @app.route("/health")
    def health():
        return {"status": "ok", "service": "FoodieAI Backend"}, 200

    # ── Global error handlers ─────────────────────────────────────────────────
    @app.errorhandler(400)
    def bad_request(e):
        return {"error": "Bad request", "message": str(e)}, 400

    @app.errorhandler(401)
    def unauthorized(e):
        return {"error": "Unauthorized", "message": str(e)}, 401

    @app.errorhandler(404)
    def not_found(e):
        return {"error": "Not found", "message": str(e)}, 404

    @app.errorhandler(405)
    def method_not_allowed(e):
        return {"error": "Method not allowed", "message": str(e)}, 405

    @app.errorhandler(422)
    def unprocessable(e):
        return {"error": "Unprocessable entity", "message": str(e)}, 422

    @app.errorhandler(429)
    def rate_limit_exceeded(e):
        return {
            "error": "Rate limit exceeded",
            "message": "Too many requests. Please slow down.",
        }, 429

    @app.errorhandler(500)
    def internal_error(e):
        logger.error("Internal server error: %s", e)
        return {"error": "Internal server error", "message": "Something went wrong."}, 500

    return app
