"""Routes for Academic Calendar and iCal Export."""
import logging
from flask import Blueprint, request, jsonify, g, Response
from middleware.auth import require_auth
from services import calendar_service

logger = logging.getLogger(__name__)
calendar_bp = Blueprint("calendar_bp", __name__)


@calendar_bp.route("/api/calendar/events/<int:user_id>", methods=["GET"])
@require_auth
def list_events(user_id):
    """Retrieve user calendar events."""
    if g.current_user["user_id"] != user_id and g.current_user.get("role") != "admin":
        return jsonify({"message": "Access denied"}), 403

    start_date = request.args.get("start")
    end_date = request.args.get("end")

    try:
        events = calendar_service.get_calendar_events(user_id, start_date, end_date)
        return jsonify({"success": True, "events": events}), 200
    except Exception as e:
        logger.exception("Failed to retrieve calendar events")
        return jsonify({"message": "Failed to retrieve events", "error": str(e)}), 500


@calendar_bp.route("/api/calendar/events", methods=["POST"])
@require_auth
def create_event():
    """Create a new academic calendar event."""
    user_id = g.current_user["user_id"]
    data = request.get_json(silent=True) or {}

    title = data.get("title")
    category = data.get("category") or data.get("event_type") or "study_session"
    start_time = data.get("start_time")
    end_time = data.get("end_time")
    subject_id = data.get("subject_id")
    desc = data.get("description")
    color = data.get("color")

    if not title or not str(title).strip() or not start_time:
        return jsonify({"message": "title and start_time are required"}), 400

    try:
        res, err = calendar_service.create_calendar_event(
            user_id=user_id,
            title=title,
            category=category,
            start_time=start_time,
            end_time=end_time,
            subject_id=subject_id,
            description=desc,
            color=color
        )
        if err:
            return jsonify({"message": err}), 400
        return jsonify({"success": True, "data": res}), 201
    except Exception as e:
        logger.exception("Failed to create calendar event")
        return jsonify({"message": "Failed to create event", "error": str(e)}), 500


@calendar_bp.route("/api/calendar/events/<int:event_id>", methods=["PUT"])
@require_auth
def update_event(event_id):
    """Update an existing academic calendar event."""
    user_id = g.current_user["user_id"]
    data = request.get_json(silent=True) or {}

    title = data.get("title")
    category = data.get("category") or data.get("event_type") or "study_session"
    start_time = data.get("start_time")
    end_time = data.get("end_time")
    subject_id = data.get("subject_id")
    desc = data.get("description")
    color = data.get("color")

    if not title or not str(title).strip() or not start_time:
        return jsonify({"message": "title and start_time are required"}), 400

    try:
        res, err = calendar_service.update_calendar_event(
            user_id=user_id,
            event_id=event_id,
            title=title,
            category=category,
            start_time=start_time,
            end_time=end_time,
            subject_id=subject_id,
            description=desc,
            color=color
        )
        if err:
            return jsonify({"message": err}), 404
        return jsonify({"success": True, "data": res}), 200
    except Exception as e:
        logger.exception("Failed to update calendar event")
        return jsonify({"message": "Failed to update event", "error": str(e)}), 500


@calendar_bp.route("/api/calendar/events/<int:event_id>", methods=["DELETE"])
@require_auth
def delete_event(event_id):
    """Delete a calendar event."""
    user_id = g.current_user["user_id"]
    try:
        res, err = calendar_service.delete_calendar_event(user_id, event_id)
        if err:
            return jsonify({"message": err}), 404
        return jsonify(res), 200
    except Exception as e:
        logger.exception("Failed to delete calendar event")
        return jsonify({"message": "Failed to delete event", "error": str(e)}), 500


@calendar_bp.route("/api/calendar/export/<int:user_id>.ics", methods=["GET"])
@require_auth
def export_ics(user_id):
    """Export academic calendar in RFC 5545 iCalendar (.ics) format."""
    if g.current_user["user_id"] != user_id and g.current_user.get("role") != "admin":
        return jsonify({"message": "Access denied"}), 403

    try:
        ics_text = calendar_service.export_calendar_to_ics(user_id)
        return Response(
            ics_text,
            mimetype="text/calendar",
            headers={"Content-Disposition": f"attachment; filename=academic_calendar_{user_id}.ics"}
        )
    except Exception as e:
        logger.exception("Failed to export iCalendar")
        return jsonify({"message": "Failed to export calendar", "error": str(e)}), 500
