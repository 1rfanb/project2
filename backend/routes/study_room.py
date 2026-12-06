"""Routes for Study Group Real-Time Study Room & Presence."""
import logging
from flask import Blueprint, request, jsonify, g
from middleware.auth import require_auth
from services import study_room_service

logger = logging.getLogger(__name__)
study_room_bp = Blueprint("study_room_bp", __name__)


@study_room_bp.route("/api/groups/<int:group_id>/room", methods=["GET"])
@require_auth
def get_room(group_id):
    """Retrieve study room state, live timer, and active member list."""
    try:
        room = study_room_service.get_or_create_room(group_id)
        return jsonify({"success": True, "room": room}), 200
    except Exception as e:
        logger.exception("Failed to get study room")
        return jsonify({"message": "Failed to get study room", "error": str(e)}), 500


@study_room_bp.route("/api/groups/<int:group_id>/room/timer", methods=["POST"])
@require_auth
def control_timer(group_id):
    """Control room timer (start, pause, reset)."""
    data = request.get_json(silent=True) or {}
    action = data.get("action", "start")
    duration = data.get("duration_seconds", 1500)
    topic_id = data.get("topic_id")

    try:
        room = study_room_service.update_room_timer(group_id, action, duration, topic_id)
        return jsonify({"success": True, "room": room}), 200
    except Exception as e:
        logger.exception("Failed to update room timer")
        return jsonify({"message": "Failed to update timer", "error": str(e)}), 500


@study_room_bp.route("/api/groups/<int:group_id>/room/heartbeat", methods=["POST"])
@require_auth
def heartbeat(group_id):
    """Record member presence in study room."""
    user_id = g.current_user["user_id"]
    try:
        res = study_room_service.record_member_heartbeat(group_id, user_id)
        return jsonify({"success": True, "data": res}), 200
    except Exception as e:
        logger.exception("Heartbeat error")
        return jsonify({"message": "Heartbeat failed", "error": str(e)}), 500
