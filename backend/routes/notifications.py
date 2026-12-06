"""
Routes for Notification Preferences and Exam Reminders.
Provides endpoints for configuring email reminder intervals,
triggering manual test emails, and reviewing delivery logs.
"""
import logging
from flask import Blueprint, request, jsonify
from middleware.auth import verify_request_authorization, extract_bearer_token, verify_auth_token, require_auth
from services import reminder_service

logger = logging.getLogger(__name__)
notifications_bp = Blueprint("notifications_bp", __name__)


def _resolve_user_id(data=None):
    """Extract user_id from data, query params, or Bearer token."""
    if data and isinstance(data, dict) and data.get("user_id"):
        try:
            return int(data["user_id"])
        except (ValueError, TypeError):
            pass
    if request.args.get("user_id"):
        try:
            return int(request.args.get("user_id"))
        except (ValueError, TypeError):
            pass
    token = extract_bearer_token()
    if token:
        payload, err = verify_auth_token(token)
        if payload and payload.get("user_id"):
            return int(payload["user_id"])
    return None


def _format_response(ok, result, code):
    if not ok:
        if isinstance(result, dict):
            if "success" not in result:
                result["success"] = False
            return jsonify(result), code
        return jsonify({"message": str(result), "success": False}), code
    if isinstance(result, dict):
        if "success" not in result:
            result["success"] = True
        return jsonify(result), code
    return jsonify({"data": result, "success": True}), code


@notifications_bp.route("/api/notifications/preferences/<int:user_id>", methods=["GET"])
def get_preferences(user_id):
    """Retrieve student notification preferences."""
    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    prefs = reminder_service.get_user_notification_preferences(user_id)
    return jsonify({"preferences": prefs, "success": True}), 200


@notifications_bp.route("/api/notifications/preferences", methods=["POST"])
def update_preferences():
    """Update student notification preferences."""
    data = request.get_json(silent=True) or {}
    user_id = _resolve_user_id(data)

    if not user_id:
        return jsonify({"message": "user_id is required", "success": False}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    email_enabled = bool(data.get("email_enabled", True))
    remind_7_days = bool(data.get("remind_7_days", True))
    remind_3_days = bool(data.get("remind_3_days", True))
    remind_1_day = bool(data.get("remind_1_day", True))
    remind_exam_day = bool(data.get("remind_exam_day", True))
    notification_email = data.get("notification_email")
    preferred_send_hour = data.get("preferred_send_hour", 8)

    ok, result, code = reminder_service.update_user_notification_preferences(
        user_id=int(user_id),
        email_enabled=email_enabled,
        remind_7_days=remind_7_days,
        remind_3_days=remind_3_days,
        remind_1_day=remind_1_day,
        remind_exam_day=remind_exam_day,
        preferred_send_hour=int(preferred_send_hour or 8),
        notification_email=str(notification_email).strip().lower() if notification_email else None
    )
    return _format_response(ok, result, code)


@notifications_bp.route("/api/notifications/test-email", methods=["POST"])
def send_test_email():
    """Send an immediate test email to verify configuration."""
    data = request.get_json(silent=True) or {}
    user_id = _resolve_user_id(data)

    if not user_id:
        return jsonify({"message": "user_id is required", "success": False}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    ok, result, code = reminder_service.trigger_manual_test_email(int(user_id))
    return _format_response(ok, result, code)


@notifications_bp.route("/api/notifications/logs/<int:user_id>", methods=["GET"])
def get_logs(user_id):
    """Retrieve delivered reminder history for a user."""
    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    ok, result, code = reminder_service.get_user_reminder_logs(user_id)
    return _format_response(ok, result, code)


@notifications_bp.route("/api/notifications/sweep", methods=["POST"])
@require_auth
def trigger_sweep():
    """Trigger manual reminder sweep (for testing or admin invocation)."""
    count = reminder_service.process_scheduled_exam_reminders()
    return jsonify({"message": "Sweep completed", "reminders_sent": count, "success": True}), 200
