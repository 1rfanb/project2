"""Routes for Topic Dependency Mapping."""
import logging
from flask import Blueprint, request, jsonify, g
from middleware.auth import require_auth
from services import dependency_service

logger = logging.getLogger(__name__)
dependencies_bp = Blueprint("dependencies_bp", __name__)


@dependencies_bp.route("/api/dependencies/subject/<int:subject_id>", methods=["GET"])
@require_auth
def get_dependencies(subject_id):
    """Retrieve full dependency graph, circular dependency check, and topological learning order."""
    user_id = g.current_user["user_id"]
    try:
        data, err = dependency_service.get_subject_dependency_graph(user_id, subject_id)
        if err:
            return jsonify({"message": err}), 404
        return jsonify({"success": True, "data": data}), 200
    except Exception as e:
        logger.exception("Failed to get dependencies")
        return jsonify({"message": "Failed to get dependencies", "error": str(e)}), 500


@dependencies_bp.route("/api/dependencies", methods=["POST"])
@require_auth
def add_dependency():
    """Add a prerequisite link between topics."""
    user_id = g.current_user["user_id"]
    data = request.get_json(silent=True) or {}

    subject_id = data.get("subject_id")
    topic_id = data.get("topic_id")
    prereq_id = data.get("prerequisite_topic_id")
    dep_type = data.get("dependency_type", "required")

    if not subject_id or not topic_id or not prereq_id:
        return jsonify({"message": "subject_id, topic_id, and prerequisite_topic_id are required"}), 400

    try:
        res, err = dependency_service.add_topic_dependency(user_id, subject_id, topic_id, prereq_id, dep_type)
        if err:
            return jsonify({"message": err}), 400
        return jsonify({"success": True, "data": res}), 201
    except Exception as e:
        logger.exception("Failed to add dependency")
        return jsonify({"message": "Failed to add dependency", "error": str(e)}), 500


@dependencies_bp.route("/api/dependencies/<int:dependency_id>", methods=["DELETE"])
@require_auth
def remove_dependency(dependency_id):
    """Remove a topic prerequisite link."""
    user_id = g.current_user["user_id"]
    try:
        res, err = dependency_service.remove_topic_dependency(user_id, dependency_id)
        if err:
            return jsonify({"message": err}), 404
        return jsonify(res), 200
    except Exception as e:
        logger.exception("Failed to remove dependency")
        return jsonify({"message": "Failed to remove dependency", "error": str(e)}), 500


@dependencies_bp.route("/api/dependencies/suggest/<int:subject_id>", methods=["POST"])
@require_auth
def suggest_dependencies(subject_id):
    """Generate intelligent curriculum dependency suggestions."""
    user_id = g.current_user["user_id"]
    try:
        res, err = dependency_service.generate_suggested_dependencies(user_id, subject_id)
        if err:
            return jsonify({"message": err}), 400
        return jsonify({"success": True, "data": res}), 200
    except Exception as e:
        logger.exception("Failed to generate suggested dependencies")
        return jsonify({"message": "Failed to generate suggestions", "error": str(e)}), 500
