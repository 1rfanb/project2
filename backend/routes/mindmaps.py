"""Routes for Visual Mind Map Generator."""
import logging
from flask import Blueprint, request, jsonify, g
from middleware.auth import require_auth
from services import mindmap_service

logger = logging.getLogger(__name__)
mindmaps_bp = Blueprint("mindmaps_bp", __name__)


@mindmaps_bp.route("/api/mindmaps/subject/<int:subject_id>", methods=["GET"])
@require_auth
def get_mindmap(subject_id):
    """Generate interactive mind map tree for subject."""
    user_id = g.current_user["user_id"]
    try:
        tree, err = mindmap_service.generate_subject_mindmap(user_id, subject_id)
        if err:
            return jsonify({"message": err}), 404
        return jsonify({"success": True, "data": tree}), 200
    except Exception as e:
        logger.exception("Failed to generate mind map")
        return jsonify({"message": "Failed to generate mind map", "error": str(e)}), 500


@mindmaps_bp.route("/api/mindmaps/save", methods=["POST"])
@require_auth
def save_mindmap():
    """Save custom mind map node positions and annotations."""
    user_id = g.current_user["user_id"]
    data = request.get_json(silent=True) or {}

    subject_id = data.get("subject_id")
    title = data.get("title", "Custom Mind Map")
    layout_data = data.get("layout_data", {})

    if not subject_id:
        return jsonify({"message": "subject_id is required"}), 400

    try:
        res, err = mindmap_service.save_user_mindmap_layout(user_id, subject_id, title, layout_data)
        if err:
            return jsonify({"message": err}), 400
        return jsonify(res), 200
    except Exception as e:
        logger.exception("Failed to save mind map layout")
        return jsonify({"message": "Failed to save layout", "error": str(e)}), 500
