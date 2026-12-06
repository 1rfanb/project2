"""Routes for Global Universal Search."""
import logging
from flask import Blueprint, request, jsonify, g
from middleware.auth import require_auth
from services import search_service

logger = logging.getLogger(__name__)
search_bp = Blueprint("search_bp", __name__)


@search_bp.route("/api/search", methods=["GET"])
@require_auth
def universal_search():
    """Universal search across subjects, topics, documents, PYQs, flashcards, and groups."""
    user_id = g.current_user["user_id"]
    query = request.args.get("q", "").strip()
    filter_type = request.args.get("type", "all")
    limit = int(request.args.get("limit", 25))

    try:
        data = search_service.execute_global_search(user_id, query, filter_type=filter_type, limit=limit)
        return jsonify({"success": True, "data": data}), 200
    except Exception as e:
        logger.exception("Global search failed")
        return jsonify({"message": "Search failed", "error": str(e)}), 500
