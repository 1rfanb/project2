"""Routes for Collaborative Shared Notes & Revision History."""
import logging
from flask import Blueprint, request, jsonify, g
from middleware.auth import require_auth
from services import shared_notes_service

logger = logging.getLogger(__name__)
shared_notes_bp = Blueprint("shared_notes_bp", __name__)


@shared_notes_bp.route("/api/shared-notes/list", methods=["GET"])
@require_auth
def list_notes():
    """Retrieve shared notes with optional filtering."""
    user_id = g.current_user["user_id"]
    subject_id = request.args.get("subject_id")
    group_id = request.args.get("group_id")
    search = request.args.get("search")

    try:
        notes = shared_notes_service.get_shared_notes(user_id, subject_id, group_id, search)
        return jsonify({"success": True, "notes": notes}), 200
    except Exception as e:
        logger.exception("Failed to retrieve shared notes")
        return jsonify({"message": "Failed to retrieve notes", "error": str(e)}), 500


@shared_notes_bp.route("/api/shared-notes", methods=["POST"])
@require_auth
def create_note():
    """Create a new shared note."""
    user_id = g.current_user["user_id"]
    data = request.get_json(silent=True) or {}

    subject_id = data.get("subject_id")
    title = data.get("title")
    content = data.get("content")
    group_id = data.get("group_id")
    tags = data.get("tags")
    is_public = data.get("is_public", False)

    if not subject_id or not title or not content:
        return jsonify({"message": "subject_id, title, and content are required"}), 400

    try:
        res, err = shared_notes_service.create_shared_note(
            user_id, subject_id, title, content, group_id, tags, is_public
        )
        if err:
            return jsonify({"message": err}), 400
        return jsonify({"success": True, "data": res}), 201
    except Exception as e:
        logger.exception("Failed to create shared note")
        return jsonify({"message": "Failed to create note", "error": str(e)}), 500


@shared_notes_bp.route("/api/shared-notes/<int:note_id>", methods=["GET"])
@require_auth
def get_note(note_id):
    """Retrieve a single shared note accessible to the current user."""
    user_id = g.current_user["user_id"]
    try:
        note = shared_notes_service.get_shared_note_by_id(user_id, note_id)
        if not note:
            return jsonify({"message": "Note not found or access denied"}), 404
        return jsonify({"success": True, "note": note}), 200
    except Exception as e:
        logger.exception("Failed to retrieve shared note")
        return jsonify({"message": "Failed to retrieve note", "error": str(e)}), 500


@shared_notes_bp.route("/api/shared-notes/<int:note_id>", methods=["PUT"])
@require_auth
def update_note(note_id):
    """Update note and save version snapshot."""
    user_id = g.current_user["user_id"]
    data = request.get_json(silent=True) or {}

    title = data.get("title")
    content = data.get("content")
    tags = data.get("tags")
    summary = data.get("change_summary", "Updated content")
    is_public = data.get("is_public")

    try:
        res, err = shared_notes_service.update_shared_note(
            user_id, note_id, title, content, tags, summary, is_public=is_public
        )
        if err:
            return jsonify({"message": err}), 400
        return jsonify(res), 200
    except Exception as e:
        logger.exception("Failed to update shared note")
        return jsonify({"message": "Failed to update note", "error": str(e)}), 500


@shared_notes_bp.route("/api/shared-notes/<int:note_id>", methods=["DELETE"])
@require_auth
def delete_note(note_id):
    """Delete a shared note owned by the user."""
    user_id = g.current_user["user_id"]
    try:
        res, err = shared_notes_service.delete_shared_note(user_id, note_id)
        if err:
            return jsonify({"message": err}), 404
        return jsonify(res), 200
    except Exception as e:
        logger.exception("Failed to delete shared note")
        return jsonify({"message": "Failed to delete note", "error": str(e)}), 500


@shared_notes_bp.route("/api/shared-notes/<int:note_id>/history", methods=["GET"])
@require_auth
def get_history(note_id):
    """Retrieve full chronological version history for a note."""
    user_id = g.current_user["user_id"]
    try:
        history = shared_notes_service.get_note_history(user_id, note_id)
        return jsonify({"success": True, "versions": history}), 200
    except Exception as e:
        logger.exception("Failed to get note history")
        return jsonify({"message": "Failed to get history", "error": str(e)}), 500
