"""Subjects routes for Intelligent Exam Planner."""
import os
import logging
from flask import Blueprint, request, jsonify, g

from database.connection import get_cursor
from middleware.auth import verify_request_authorization, extract_bearer_token, verify_auth_token, require_auth
from utils.file_security import resolve_safe_filepath, ensure_upload_directories

logger = logging.getLogger(__name__)
subjects_bp = Blueprint("subjects_bp", __name__)


@subjects_bp.route("/api/subjects", methods=["POST"])
@require_auth
def add_subject():
    """Add a new subject for a user with duplicate name prevention."""
    data = request.get_json(silent=True) or {}

    user_id = data.get("user_id") if data.get("user_id") is not None else g.current_user["user_id"]
    name = data.get("name")
    diff_raw = data.get("difficulty", 3)
    if isinstance(diff_raw, str):
        diff_str = diff_raw.strip().lower()
        diff_map = {"easy": 1, "low": 2, "medium": 3, "moderate": 3, "hard": 4, "very hard": 5}
        difficulty = diff_map.get(diff_str, diff_raw)
    else:
        difficulty = diff_raw

    if not user_id or not name:
        return jsonify({
            "message": "User ID and subject name are required"
        }), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err}), auth_code

    try:
        user_id = int(user_id)
        clean_name = str(name).strip()
        difficulty = int(difficulty)
    except (ValueError, TypeError):
        return jsonify({"message": "Invalid user_id or difficulty"}), 400

    if not clean_name:
        return jsonify({"message": "Subject name cannot be empty"}), 400

    if difficulty < 1 or difficulty > 5:
        return jsonify({"message": "Difficulty must be between 1 and 5"}), 400

    try:
        with get_cursor(dictionary=True) as (cursor, connection):
            # Duplicate prevention (case-insensitive)
            cursor.execute(
                "SELECT id FROM subjects WHERE user_id = %s AND LOWER(name) = %s",
                (user_id, clean_name.lower())
            )
            if cursor.fetchone():
                return jsonify({
                    "message": f"A subject with the name '{clean_name}' already exists"
                }), 409

            query = """
                INSERT INTO subjects (user_id, name, difficulty)
                VALUES (%s, %s, %s)
            """
            cursor.execute(query, (user_id, clean_name, difficulty))
            connection.commit()
            subject_id = cursor.lastrowid

        return jsonify({
            "message": "Subject added successfully",
            "subject_id": subject_id,
            "name": clean_name,
            "difficulty": difficulty,
            "subject": {
                "id": subject_id,
                "name": clean_name,
                "difficulty": difficulty,
                "user_id": user_id
            }
        }), 201

    except Exception as e:
        logger.exception("Failed to add subject")
        return jsonify({
            "message": "Failed to add subject",
            "error": str(e)
        }), 500


@subjects_bp.route("/api/subjects", methods=["GET"])
@require_auth
def get_subjects_query():
    """Retrieve all subjects for a user via query parameter (?user_id=) or Bearer token."""
    user_id = request.args.get("user_id")
    token = extract_bearer_token()
    if not user_id and token:
        payload, _ = verify_auth_token(token)
        if payload and "user_id" in payload:
            user_id = payload["user_id"]

    if not user_id:
        return jsonify({"message": "user_id query parameter or Bearer token is required"}), 400

    try:
        user_id = int(user_id)
    except (ValueError, TypeError):
        return jsonify({"message": "Invalid user ID"}), 400

    return get_subjects(user_id)


@subjects_bp.route("/api/subjects/<int:user_id>", methods=["GET"])
def get_subjects(user_id):
    """Retrieve all subjects for a user."""
    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err}), auth_code

    try:
        with get_cursor(dictionary=True) as (cursor, connection):
            query = """
                SELECT id, name, difficulty, semester_id, created_at
                FROM subjects
                WHERE user_id = %s
                ORDER BY id DESC
            """
            cursor.execute(query, (user_id,))
            subjects = cursor.fetchall()

        for s in subjects:
            if s.get("created_at") is not None:
                s["created_at"] = s["created_at"].isoformat()

        return jsonify({
            "subjects": subjects
        }), 200

    except Exception as e:
        logger.exception("Failed to fetch subjects")
        return jsonify({
            "message": "Failed to fetch subjects",
            "error": str(e)
        }), 500


@subjects_bp.route("/api/subjects/<int:subject_id>", methods=["PUT"])
@require_auth
def update_subject(subject_id):
    """Update subject name or difficulty level."""
    data = request.get_json(silent=True) or {}
    user_id = data.get("user_id") if data.get("user_id") is not None else g.current_user["user_id"]

    if not user_id:
        return jsonify({"message": "user_id is required"}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err}), auth_code

    try:
        user_id = int(user_id)
    except (ValueError, TypeError):
        return jsonify({"message": "user_id must be a valid integer"}), 400

    try:
        with get_cursor(dictionary=True) as (cursor, connection):
            # Check subject exists and belongs to this user
            cursor.execute(
                "SELECT id, name, difficulty FROM subjects WHERE id = %s AND user_id = %s",
                (subject_id, user_id)
            )
            subject = cursor.fetchone()
            if not subject:
                return jsonify({"message": "Subject not found or access denied"}), 404

            new_name = str(data.get("name", subject["name"])).strip()
            new_difficulty = int(data.get("difficulty", subject["difficulty"]))

            if not new_name:
                return jsonify({"message": "Subject name cannot be empty"}), 400

            if new_difficulty < 1 or new_difficulty > 5:
                return jsonify({"message": "Difficulty must be between 1 and 5"}), 400

            # Check duplicate name if renamed
            if new_name.lower() != subject["name"].lower():
                cursor.execute(
                    "SELECT id FROM subjects WHERE user_id = %s AND LOWER(name) = %s AND id != %s",
                    (user_id, new_name.lower(), subject_id)
                )
                if cursor.fetchone():
                    return jsonify({
                        "message": f"A subject with the name '{new_name}' already exists"
                    }), 409

            cursor.execute(
                "UPDATE subjects SET name = %s, difficulty = %s WHERE id = %s AND user_id = %s",
                (new_name, new_difficulty, subject_id, user_id)
            )
            connection.commit()

        return jsonify({
            "message": "Subject updated successfully",
            "subject": {
                "id": subject_id,
                "name": new_name,
                "difficulty": new_difficulty
            }
        }), 200

    except Exception:
        logger.exception("Failed to update subject")
        return jsonify({"message": "Failed to update subject"}), 500


@subjects_bp.route("/api/subjects/<int:subject_id>", methods=["DELETE"])
@require_auth
def delete_subject(subject_id):
    """
    Delete a subject.
    Protects against accidental deletion if subject contains topics, exams, or documents
    unless force=true is passed.
    """
    user_id_val = request.args.get("user_id")
    force_val = str(request.args.get("force", "")).lower() in ("1", "true", "yes")

    if not user_id_val:
        body = request.get_json(silent=True) or {}
        user_id_val = body.get("user_id")
        if not force_val:
            force_val = bool(body.get("force"))

    if not user_id_val:
        user_id_val = g.current_user["user_id"]

    try:
        user_id = int(user_id_val)
    except (ValueError, TypeError):
        return jsonify({"message": "user_id must be a valid integer"}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err}), auth_code

    try:
        with get_cursor(dictionary=True) as (cursor, connection):
            cursor.execute(
                "SELECT id, name FROM subjects WHERE id = %s AND user_id = %s",
                (subject_id, user_id)
            )
            subject = cursor.fetchone()
            if not subject:
                return jsonify({"message": "Subject not found or access denied"}), 404

            # Inspect related dependencies
            cursor.execute("SELECT COUNT(1) AS cnt FROM topics WHERE subject_id = %s", (subject_id,))
            topic_count = cursor.fetchone()["cnt"]

            cursor.execute("SELECT COUNT(1) AS cnt FROM exams WHERE subject_id = %s", (subject_id,))
            exam_count = cursor.fetchone()["cnt"]

            cursor.execute("SELECT id, filename, doc_type FROM documents WHERE subject_id = %s", (subject_id,))
            docs = cursor.fetchall()
            doc_count = len(docs)

            if (topic_count > 0 or exam_count > 0 or doc_count > 0) and not force_val:
                return jsonify({
                    "message": f"Subject '{subject['name']}' has {topic_count} topics, {exam_count} exams, and {doc_count} documents. Pass force=true to confirm permanent deletion.",
                    "has_dependencies": True,
                    "topic_count": topic_count,
                    "exam_count": exam_count,
                    "doc_count": doc_count
                }), 409

            # Delete subject (cascades via foreign keys)
            cursor.execute("DELETE FROM subjects WHERE id = %s AND user_id = %s", (subject_id, user_id))
            connection.commit()

        # Clean up physical document files if any
        dirs = ensure_upload_directories()
        for d in docs:
            sub_dir = dirs["pyqs"] if d["doc_type"] == "pyq" else dirs["notes"]
            try:
                target_path = resolve_safe_filepath(sub_dir, d["filename"])
                if os.path.exists(target_path):
                    os.remove(target_path)
            except Exception as file_del_err:
                logger.warning("Failed to clean up physical file %s: %s", d["filename"], file_del_err)

        return jsonify({
            "message": "Subject and all associated materials deleted successfully",
            "subject_id": subject_id
        }), 200

    except Exception:
        logger.exception("Failed to delete subject")
        return jsonify({"message": "Failed to delete subject"}), 500


@subjects_bp.route("/api/subjects/<int:subject_id>/semester", methods=["PUT"])
@require_auth
def assign_subject_to_semester(subject_id):
    """Assign or remove a subject to/from a semester."""
    data = request.get_json(silent=True) or {}

    if not data or data.get("user_id") is None:
        return jsonify({"message": "user_id is required"}), 400

    try:
        user_id = int(data["user_id"])
        semester_id = data.get("semester_id")

        auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
        if not auth_ok:
            return jsonify({"message": auth_err}), auth_code

        with get_cursor(dictionary=True) as (cursor, connection):
            # Check that the subject belongs to this user
            cursor.execute(
                "SELECT id FROM subjects WHERE id = %s AND user_id = %s",
                (subject_id, user_id)
            )

            subject = cursor.fetchone()
            if subject is None:
                return jsonify({"message": "Subject not found for this user"}), 404

            # Allow removing a semester assignment with null
            if semester_id is not None:
                semester_id = int(semester_id)

                cursor.execute(
                    "SELECT id FROM semesters WHERE id = %s AND user_id = %s",
                    (semester_id, user_id)
                )

                if cursor.fetchone() is None:
                    return jsonify({"message": "Semester not found for this user"}), 404

            cursor.execute(
                "UPDATE subjects SET semester_id = %s WHERE id = %s AND user_id = %s",
                (semester_id, subject_id, user_id)
            )
            connection.commit()

        return jsonify({
            "message": "Subject semester updated successfully",
            "subject_id": subject_id,
            "semester_id": semester_id,
            "user_id": user_id
        }), 200

    except Exception:
        logger.exception("Failed to assign subject to semester")
        return jsonify({"message": "Failed to assign subject to semester"}), 500
