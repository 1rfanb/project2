"""Routes for AI Study Assistant (10-Capability Academic Chatbot)."""
import os
import logging
from flask import Blueprint, request, jsonify, g
from middleware.auth import require_auth
from services import ai_assistant_service
from services.syllabus_extractor import extract_document_text
from utils.file_security import (
    validate_document_upload,
    ensure_upload_directories,
    generate_secure_stored_filename,
    resolve_safe_filepath,
)
from config import Config

logger = logging.getLogger(__name__)
ai_assistant_bp = Blueprint("ai_assistant_bp", __name__)


@ai_assistant_bp.route("/api/assistant/chat", methods=["POST"])
@require_auth
def assistant_chat():
    """Send question to AI Study Assistant with selected capability mode and context."""
    user_id = g.current_user["user_id"]
    data = request.get_json(silent=True) or {}

    message = data.get("message", "").strip()
    mode = data.get("mode", "explain_concept")
    conversation_id = data.get("conversation_id")
    subject_id = data.get("subject_id")
    group_id = data.get("group_id")
    attachment_text = data.get("attachment_text")
    attachment_name = data.get("attachment_name")

    if not message:
        return jsonify({"message": "message is required"}), 400

    try:
        res = ai_assistant_service.chat_with_assistant(
            user_id=user_id,
            message=message,
            mode=mode,
            conversation_id=conversation_id,
            subject_id=subject_id,
            group_id=group_id,
            attachment_text=attachment_text,
            attachment_name=attachment_name,
        )
        return jsonify({"success": True, "data": res}), 200
    except Exception as e:
        logger.exception("AI Assistant chat failed")
        return jsonify({"message": "AI Assistant failed to respond", "error": str(e)}), 500


@ai_assistant_bp.route("/api/assistant/upload-material", methods=["POST"])
@require_auth
def upload_material_for_chat():
    """Extract text from uploaded study notes (PDF, DOCX, TXT, Image) for AI summarization & Q&A."""
    if "file" not in request.files:
        return jsonify({"message": "No file provided"}), 400

    uploaded_file = request.files["file"]
    is_valid, err = validate_document_upload(
        uploaded_file,
        allowed_extensions=Config.ALLOWED_EXTENSIONS,
        max_size_bytes=Config.MAX_UPLOAD_SIZE,
    )
    if not is_valid:
        return jsonify({"message": err}), 400

    dirs = ensure_upload_directories()
    orig_name = uploaded_file.filename
    safe_name = generate_secure_stored_filename(orig_name, prefix="ai_note")
    safe_path = resolve_safe_filepath(dirs["notes"], safe_name)

    try:
        uploaded_file.save(safe_path)
        ext = os.path.splitext(orig_name)[1].lower().lstrip(".")
        extracted_text, total_pages, ext_err = extract_document_text(safe_path, ext)
        if not extracted_text:
            return jsonify({
                "message": ext_err or "Could not extract readable text from this file."
            }), 422

        return jsonify({
            "success": True,
            "filename": orig_name,
            "total_pages": total_pages,
            "char_count": len(extracted_text),
            "extracted_text": extracted_text[:15000],
            "preview": extracted_text[:280].replace("\n", " ").strip(),
        }), 200
    except Exception as e:
        logger.exception("Failed to process uploaded study material")
        return jsonify({"message": "Failed to extract text from file", "error": str(e)}), 500
    finally:
        # Clean up temporary file unless needed
        try:
            if os.path.exists(safe_path):
                os.remove(safe_path)
        except Exception:
            pass


@ai_assistant_bp.route("/api/assistant/context-options", methods=["GET"])
@require_auth
def context_options():
    """Return subjects and study groups accessible to the logged-in user."""
    user_id = g.current_user["user_id"]
    try:
        data = ai_assistant_service.get_assistant_context_options(user_id)
        return jsonify({"success": True, **data}), 200
    except Exception as e:
        logger.exception("Failed to load assistant context options")
        return jsonify({"message": "Failed to load context options", "error": str(e)}), 500


@ai_assistant_bp.route("/api/assistant/conversations/<int:user_id>", methods=["GET"])
@require_auth
def list_conversations(user_id):
    """List student's past chat sessions."""
    if g.current_user["user_id"] != user_id and g.current_user.get("role") != "admin":
        return jsonify({"message": "Access denied"}), 403

    try:
        convs = ai_assistant_service.get_user_conversations(user_id)
        return jsonify({"success": True, "conversations": convs}), 200
    except Exception as e:
        logger.exception("Failed to retrieve conversations")
        return jsonify({"message": "Failed to retrieve conversations", "error": str(e)}), 500


@ai_assistant_bp.route("/api/assistant/conversations/<int:conversation_id>/messages", methods=["GET"])
@require_auth
def get_messages(conversation_id):
    """Retrieve full message history for a conversation."""
    user_id = g.current_user["user_id"]
    try:
        messages, err = ai_assistant_service.get_conversation_messages(conversation_id, user_id)
        if err:
            return jsonify({"message": err}), 404
        return jsonify({"success": True, "messages": messages}), 200
    except Exception as e:
        logger.exception("Failed to retrieve messages")
        return jsonify({"message": "Failed to retrieve messages", "error": str(e)}), 500
