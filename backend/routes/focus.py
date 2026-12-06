"""Routes for Focus Mode & Productivity Timer."""
import logging
from flask import Blueprint, request, jsonify, g
from middleware.auth import require_auth
from services import focus_service

logger = logging.getLogger(__name__)
focus_bp = Blueprint("focus_bp", __name__)


@focus_bp.route("/api/focus/log", methods=["POST"])
@require_auth
def log_session():
    """Log completed focus session and award study points."""
    user_id = g.current_user["user_id"]
    data = request.get_json(silent=True) or {}

    duration = data.get("duration_minutes", 25)
    subject_id = data.get("subject_id")
    topic_id = data.get("topic_id")

    try:
        res = focus_service.log_focus_session(user_id, duration, subject_id, topic_id)
        return jsonify({"success": True, "data": res}), 201
    except Exception as e:
        logger.exception("Failed to log focus session")
        return jsonify({"message": "Failed to log session", "error": str(e)}), 500


@focus_bp.route("/api/focus/stats/<int:user_id>", methods=["GET"])
@require_auth
def get_stats(user_id):
    """Retrieve user focus hours and history."""
    if g.current_user["user_id"] != user_id and g.current_user.get("role") != "admin":
        return jsonify({"message": "Access denied"}), 403

    try:
        stats = focus_service.get_focus_stats(user_id)
        return jsonify({"success": True, "data": stats}), 200
    except Exception as e:
        logger.exception("Failed to fetch focus stats")
        return jsonify({"message": "Failed to fetch stats", "error": str(e)}), 500
