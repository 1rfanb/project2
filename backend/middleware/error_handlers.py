"""
Centralized error handlers for Flask application.
Prevents leakage of raw database errors, table names, and stack traces to clients.
"""
import logging
from flask import jsonify
from werkzeug.exceptions import HTTPException

logger = logging.getLogger(__name__)


def register_error_handlers(app):
    """Register application-wide error handlers on the Flask app."""

    @app.errorhandler(400)
    def handle_bad_request(e):
        return jsonify({"message": getattr(e, "description", "Bad request")}), 400

    @app.errorhandler(404)
    def handle_not_found(e):
        return jsonify({"message": "The requested resource was not found"}), 404

    @app.errorhandler(405)
    def handle_method_not_allowed(e):
        return jsonify({"message": "HTTP method not allowed for this endpoint"}), 405

    @app.errorhandler(500)
    def handle_internal_error(e):
        logger.exception("Internal server error: %s", e)
        return jsonify({"message": "An internal server error occurred"}), 500

    @app.errorhandler(Exception)
    def handle_unhandled_exception(e):
        if isinstance(e, HTTPException):
            return jsonify({"message": e.description}), e.code
        logger.exception("Unhandled application exception: %s", e)
        return jsonify({"message": "An unexpected error occurred"}), 500

