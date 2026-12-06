"""Routes for Exam Readiness Prediction & Analytical Diagnostics."""
import logging
from flask import Blueprint, jsonify, g
from middleware.auth import require_auth
from services import readiness_service

logger = logging.getLogger(__name__)
readiness_bp = Blueprint("readiness_bp", __name__)


@readiness_bp.route("/api/readiness/<int:user_id>", methods=["GET"])
@require_auth
def get_overall_readiness(user_id):
    """Retrieve full exam readiness score, factor weights, and subject breakdown."""
    if g.current_user["user_id"] != user_id and g.current_user.get("role") != "admin":
        return jsonify({"message": "Access denied"}), 403

    try:
        data = readiness_service.compute_exam_readiness(user_id)
        return jsonify({"success": True, "data": data}), 200
    except Exception as e:
        logger.exception("Failed to calculate exam readiness")
        return jsonify({"message": "Failed to calculate readiness", "error": str(e)}), 500


@readiness_bp.route("/api/readiness/<int:user_id>/subject/<int:subject_id>", methods=["GET"])
@require_auth
def get_subject_readiness(user_id, subject_id):
    """Retrieve readiness diagnostic for a specific subject."""
    if g.current_user["user_id"] != user_id and g.current_user.get("role") != "admin":
        return jsonify({"message": "Access denied"}), 403

    try:
        data = readiness_service.compute_exam_readiness(user_id, subject_id=subject_id)
        return jsonify({"success": True, "data": data}), 200
    except Exception as e:
        logger.exception("Failed to calculate subject readiness")
        return jsonify({"message": "Failed to calculate subject readiness", "error": str(e)}), 500
