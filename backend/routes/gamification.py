"""Routes for Gamification, Badges, Streaks & Leaderboards."""
import logging
from flask import Blueprint, request, jsonify, g
from middleware.auth import require_auth
from services import gamification_service

logger = logging.getLogger(__name__)
gamification_bp = Blueprint("gamification_bp", __name__)


@gamification_bp.route("/api/gamification/status/<int:user_id>", methods=["GET"])
@require_auth
def get_gamification_status(user_id):
    """Retrieve user points, streak, achievements, and points ledger."""
    if g.current_user["user_id"] != user_id and g.current_user.get("role") != "admin":
        return jsonify({"message": "Access denied"}), 403

    try:
        overview = gamification_service.get_user_gamification_overview(user_id)
        return jsonify({"success": True, "data": overview}), 200
    except Exception as e:
        logger.exception("Failed to retrieve gamification status")
        return jsonify({"message": "Failed to retrieve status", "error": str(e)}), 500


@gamification_bp.route("/api/gamification/leaderboard", methods=["GET"])
@require_auth
def get_leaderboard():
    """Retrieve global student leaderboard (weekly/monthly/all-time)."""
    period = request.args.get("period", "weekly")
    limit = int(request.args.get("limit", 20))

    try:
        ranks = gamification_service.get_leaderboard(period=period, limit=limit)
        return jsonify({"success": True, "leaderboard": ranks, "period": period}), 200
    except Exception as e:
        logger.exception("Failed to fetch leaderboard")
        return jsonify({"message": "Failed to fetch leaderboard", "error": str(e)}), 500
