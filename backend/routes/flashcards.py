"""Routes for Automatic Flashcard Generator & Spaced Repetition."""
import logging
from flask import Blueprint, request, jsonify, g
from middleware.auth import require_auth
from services import flashcard_service

logger = logging.getLogger(__name__)
flashcards_bp = Blueprint("flashcards_bp", __name__)


@flashcards_bp.route("/api/flashcards/sets/<int:user_id>", methods=["GET"])
@require_auth
def list_sets(user_id):
    """Retrieve all flashcard collections for user."""
    if g.current_user["user_id"] != user_id and g.current_user.get("role") != "admin":
        return jsonify({"message": "Access denied"}), 403

    try:
        sets = flashcard_service.get_flashcard_sets_by_user(user_id)
        return jsonify({"success": True, "sets": sets}), 200
    except Exception as e:
        logger.exception("Failed to list flashcard sets")
        return jsonify({"message": "Failed to list sets", "error": str(e)}), 500


@flashcards_bp.route("/api/flashcards/sets", methods=["POST"])
@require_auth
def create_set():
    """Create a new flashcard collection."""
    user_id = g.current_user["user_id"]
    data = request.get_json(silent=True) or {}

    subject_id = data.get("subject_id")
    title = data.get("title")
    desc = data.get("description")

    if not subject_id or not title:
        return jsonify({"message": "subject_id and title are required"}), 400

    try:
        res, err = flashcard_service.create_flashcard_set(user_id, subject_id, title, desc)
        if err:
            return jsonify({"message": err}), 400
        return jsonify({"success": True, "data": res}), 201
    except Exception as e:
        logger.exception("Failed to create flashcard set")
        return jsonify({"message": "Failed to create set", "error": str(e)}), 500


@flashcards_bp.route("/api/flashcards/sets/<int:set_id>/generate", methods=["POST"])
@require_auth
def auto_generate_cards(set_id):
    """Auto-generate cards from syllabus topics and PYQs."""
    user_id = g.current_user["user_id"]
    try:
        res, err = flashcard_service.auto_generate_flashcards_for_set(user_id, set_id)
        if err:
            return jsonify({"message": err}), 400
        return jsonify({"success": True, "data": res}), 200
    except Exception as e:
        logger.exception("Failed to auto-generate flashcards")
        return jsonify({"message": "Failed to generate flashcards", "error": str(e)}), 500


@flashcards_bp.route("/api/flashcards/sets/<int:set_id>/cards", methods=["GET"])
@require_auth
def get_cards(set_id):
    """Get all cards in set, optionally filtered by due_only."""
    user_id = g.current_user["user_id"]
    due_only = request.args.get("due_only", "false").lower() == "true"
    try:
        res, err = flashcard_service.get_cards_in_set(user_id, set_id, due_only=due_only)
        if err:
            return jsonify({"message": err}), 404
        return jsonify({"success": True, "data": res}), 200
    except Exception as e:
        logger.exception("Failed to get cards")
        return jsonify({"message": "Failed to get cards", "error": str(e)}), 500


@flashcards_bp.route("/api/flashcards/cards", methods=["POST"])
@require_auth
def add_card():
    """Add a custom flashcard."""
    user_id = g.current_user["user_id"]
    data = request.get_json(silent=True) or {}

    set_id = data.get("set_id")
    question = data.get("question")
    answer = data.get("answer")
    diff = data.get("difficulty", "medium")
    topic_id = data.get("topic_id")

    if not set_id or not question or not answer:
        return jsonify({"message": "set_id, question, and answer are required"}), 400

    try:
        res, err = flashcard_service.add_single_card(user_id, set_id, question, answer, diff, topic_id)
        if err:
            return jsonify({"message": err}), 400
        return jsonify({"success": True, "data": res}), 201
    except Exception as e:
        logger.exception("Failed to add card")
        return jsonify({"message": "Failed to add card", "error": str(e)}), 500


@flashcards_bp.route("/api/flashcards/cards/<int:card_id>/review", methods=["POST"])
@require_auth
def review_card(card_id):
    """Submit spaced repetition review rating for card."""
    user_id = g.current_user["user_id"]
    data = request.get_json(silent=True) or {}
    rating = data.get("rating")

    if not rating:
        return jsonify({"message": "rating is required (easy, medium, hard, forgotten)"}), 400

    try:
        res, err = flashcard_service.review_flashcard_sm2(user_id, card_id, rating)
        if err:
            return jsonify({"message": err}), 400
        return jsonify({"success": True, "data": res}), 200
    except Exception as e:
        logger.exception("Failed to record card review")
        return jsonify({"message": "Failed to record review", "error": str(e)}), 500
