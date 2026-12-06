"""
Intelligent Exam Planner - Application Entry Point
Modularized, production-hardened Flask application with connection pooling,
security headers, structured blueprint routes, rate limiting, and centralized error handling.
"""
import logging
from flask import Flask
from flask_cors import CORS

from config import Config
from routes import register_blueprints
from middleware.error_handlers import register_error_handlers
from utils.logger import setup_logging
from utils.file_security import ensure_upload_directories

logger = logging.getLogger("exam_planner")


def create_app(config_class=Config):
    """Application factory for Intelligent Exam Planner."""
    app = Flask(__name__)
    app.config.from_object(config_class)

    # Initialize centralized rotating logging & request ID tracking
    setup_logging(app)

    # Ensure upload folders exist
    ensure_upload_directories()

    # Enable hardened CORS
    CORS(
        app,
        origins=config_class.CORS_ORIGINS,
        supports_credentials=True,
        methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-Requested-With", "X-Request-ID"]
    )

    # Security headers middleware
    @app.after_request
    def set_security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), camera=(), microphone=(self)"
        return response

    # Register centralized error handlers
    register_error_handlers(app)

    # Register all modular blueprints
    register_blueprints(app)

    # Ensure group resources upload directory exists
    import os
    os.makedirs(config_class.GROUP_RESOURCES_FOLDER, exist_ok=True)

    # Start background exam reminder scheduler (daemon thread)
    try:
        from services.reminder_service import start_reminder_scheduler
        start_reminder_scheduler()
    except Exception as sched_err:
        logger.warning("Could not start exam reminder scheduler: %s", sched_err)

    logger.info("Intelligent Exam Planner initialized successfully in production-ready mode.")
    return app


# Root application instance for WSGI servers / direct runner
app = create_app()

if __name__ == "__main__":
    app.run(
        host=Config.FLASK_HOST,
        port=Config.PORT,
        debug=Config.DEBUG
    )
