"""Routes for In-App User Notifications Center."""
import logging
from flask import Blueprint, request, jsonify, g
from database.connection import get_cursor
from middleware.auth import require_auth

logger = logging.getLogger(__name__)
user_notifications_bp = Blueprint("user_notifications_bp", __name__)


@user_notifications_bp.route("/api/user-notifications/<int:user_id>", methods=["GET"])
@require_auth
def get_notifications(user_id):
    """Retrieve user in-app notifications."""
    if g.current_user["user_id"] != user_id and g.current_user.get("role") != "admin":
        return jsonify({"message": "Access denied"}), 403

    unread_only = request.args.get("unread_only", "false").lower() == "true"
    limit = int(request.args.get("limit", 20))

    try:
        with get_cursor(dictionary=True) as (cursor, _):
            where_unread = "AND is_read = FALSE" if unread_only else ""
            cursor.execute(f"""
                SELECT id, title, message, type, link_url, is_read, created_at
                FROM user_notifications
                WHERE user_id = %s {where_unread}
                ORDER BY is_read ASC, id DESC
                LIMIT %s
            """, (user_id, limit))
            notifications = cursor.fetchall()

            cursor.execute("SELECT COUNT(*) AS unread_count FROM user_notifications WHERE user_id = %s AND is_read = FALSE", (user_id,))
            unread_count = cursor.fetchone()["unread_count"]

        for n in notifications:
            n["created_at"] = str(n["created_at"])

        return jsonify({
            "success": True,
            "unread_count": unread_count,
            "notifications": notifications
        }), 200

    except Exception as e:
        logger.exception("Failed to retrieve notifications")
        return jsonify({"message": "Failed to retrieve notifications", "error": str(e)}), 500


@user_notifications_bp.route("/api/user-notifications/<int:notif_id>/read", methods=["PUT"])
@require_auth
def mark_read(notif_id):
    """Mark an individual notification as read."""
    user_id = g.current_user["user_id"]
    try:
        with get_cursor(dictionary=True) as (cursor, conn):
            cursor.execute("""
                UPDATE user_notifications SET is_read = TRUE 
                WHERE id = %s AND user_id = %s
            """, (notif_id, user_id))
            conn.commit()
        return jsonify({"success": True, "message": "Notification marked as read"}), 200
    except Exception as e:
        logger.exception("Failed to mark notification as read")
        return jsonify({"message": "Failed to update notification", "error": str(e)}), 500


@user_notifications_bp.route("/api/user-notifications/<int:user_id>/read-all", methods=["PUT"])
@require_auth
def mark_all_read(user_id):
    """Mark all unread notifications as read."""
    if g.current_user["user_id"] != user_id and g.current_user.get("role") != "admin":
        return jsonify({"message": "Access denied"}), 403

    try:
        with get_cursor(dictionary=True) as (cursor, conn):
            cursor.execute("UPDATE user_notifications SET is_read = TRUE WHERE user_id = %s", (user_id,))
            conn.commit()
        return jsonify({"success": True, "message": "All notifications marked as read"}), 200
    except Exception as e:
        logger.exception("Failed to mark all notifications as read")
        return jsonify({"message": "Failed to update notifications", "error": str(e)}), 500
