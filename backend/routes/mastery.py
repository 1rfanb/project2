"""Routes for Personal Learning Intelligence & Topic Mastery."""
import logging
from flask import Blueprint, request, jsonify, g
from middleware.auth import verify_request_authorization, require_auth
from services import mastery_service

logger = logging.getLogger(__name__)
mastery_bp = Blueprint("mastery_bp", __name__)


@mastery_bp.route("/api/mastery/<int:user_id>", methods=["GET"])
def get_mastery_summary(user_id):
    """Retrieve student topic mastery summary and breakdown."""
    auth_ok, err, code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": err}), code

    try:
        summary = mastery_service.get_user_mastery_summary(user_id)
        return jsonify({"success": True, "data": summary}), 200
    except Exception as e:
        logger.exception("Failed to get mastery summary for user %s", user_id)
        return jsonify({"message": "Failed to retrieve mastery summary", "error": str(e)}), 500


@mastery_bp.route("/api/mastery/<int:user_id>/subject/<int:subject_id>", methods=["GET"])
def get_subject_mastery(user_id, subject_id):
    """Retrieve topic mastery breakdown for a specific subject."""
    auth_ok, err, code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": err}), code

    try:
        topics = mastery_service.get_subject_mastery(user_id, subject_id)
        return jsonify({"success": True, "topics": topics}), 200
    except Exception as e:
        logger.exception("Failed to get subject mastery for user %s", user_id)
        return jsonify({"message": "Failed to retrieve subject mastery", "error": str(e)}), 500


@mastery_bp.route("/api/mastery/update", methods=["POST"])
@require_auth
def update_mastery():
    """Allow student to manually adjust their understanding and confidence level."""
    user_id = g.current_user["user_id"]
    data = request.get_json(silent=True) or {}

    topic_id = data.get("topic_id")
    understanding_score = data.get("understanding_score")
    confidence_level = data.get("confidence_level")

    if not topic_id:
        return jsonify({"message": "topic_id is required"}), 400

    try:
        result, err = mastery_service.update_student_understanding(
            user_id, topic_id, understanding_score, confidence_level
        )
        if err:
            return jsonify({"message": err}), 400

        return jsonify({
            "message": "Topic mastery updated successfully",
            "success": True,
            "data": result
        }), 200
    except Exception as e:
        logger.exception("Failed to update mastery")
        return jsonify({"message": "Failed to update mastery", "error": str(e)}), 500


@mastery_bp.route("/api/mastery/recommendations/<int:user_id>", methods=["GET"])
def get_recommendations(user_id):
    """Retrieve personalized learning recommendations based on mastery and weak topics."""
    auth_ok, err, code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": err}), code

    try:
        limit = int(request.args.get("limit", 5))
        recs = mastery_service.get_weak_topics_and_recommendations(user_id, limit=limit)
        return jsonify({"success": True, "recommendations": recs}), 200
    except Exception as e:
        logger.exception("Failed to get mastery recommendations")
        return jsonify({"message": "Failed to get recommendations", "error": str(e)}), 500
