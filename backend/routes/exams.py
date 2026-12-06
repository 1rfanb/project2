"""Exams routes for Intelligent Exam Planner."""
import logging
from datetime import date
from flask import Blueprint, request, jsonify

from database.connection import get_cursor
from middleware.auth import verify_request_authorization, require_auth

logger = logging.getLogger(__name__)
exams_bp = Blueprint("exams_bp", __name__)


@exams_bp.route("/api/exams", methods=["POST"])
@require_auth
def add_exam():
    """Add a new upcoming exam for a user and subject."""
    data = request.get_json(silent=True)

    if not data:
        return jsonify({
            "message": "Please send valid JSON data"
        }), 400

    user_id = data.get("user_id")
    subject_id = data.get("subject_id")
    exam_date = data.get("exam_date")
    exam_time = data.get("exam_time")
    exam_type = data.get("exam_type", "Final")

    if not user_id or not subject_id or not exam_date:
        return jsonify({
            "message": "User ID, subject ID, and exam date are required"
        }), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err}), auth_code

    try:
        user_id = int(user_id)
        subject_id = int(subject_id)
    except (ValueError, TypeError):
        return jsonify({"message": "User ID and Subject ID must be valid integers"}), 400

    try:
        parsed_exam_date = date.fromisoformat(exam_date)
    except (ValueError, TypeError):
        return jsonify({
            "message": "Invalid exam date. Use YYYY-MM-DD format"
        }), 400

    if parsed_exam_date < date.today():
        return jsonify({
            "message": "Exam date cannot be in the past"
        }), 400

    try:
        with get_cursor(dictionary=True) as (cursor, connection):
            # Check whether the subject belongs to this user
            check_query = """
                SELECT id
                FROM subjects
                WHERE id = %s AND user_id = %s
            """
            cursor.execute(check_query, (subject_id, user_id))
            subject = cursor.fetchone()

            if subject is None:
                return jsonify({
                    "message": "Subject not found or does not belong to this user"
                }), 403

            # Check for duplicate exams for same subject on same date and time
            duplicate_query = """
                SELECT id
                FROM exams
                WHERE user_id = %s
                  AND subject_id = %s
                  AND exam_date = %s
                  AND exam_time <=> %s
            """
            cursor.execute(
                duplicate_query,
                (user_id, subject_id, exam_date, exam_time)
            )
            existing_exam = cursor.fetchone()

            if existing_exam:
                return jsonify({
                    "message": "An exam already exists for this subject at the same date and time"
                }), 409

            # Insert the exam
            insert_query = """
                INSERT INTO exams
                (user_id, subject_id, exam_date, exam_time, exam_type)
                VALUES (%s, %s, %s, %s, %s)
            """
            cursor.execute(
                insert_query,
                (user_id, subject_id, exam_date, exam_time, exam_type)
            )
            connection.commit()
            exam_id = cursor.lastrowid

        exam_payload = {
            "id": exam_id,
            "exam_id": exam_id,
            "subject_id": subject_id,
            "exam_date": exam_date,
            "exam_time": exam_time,
            "exam_type": exam_type,
            "user_id": user_id
        }
        return jsonify({
            "message": "Exam added successfully",
            "exam_id": exam_id,
            "subject_id": subject_id,
            "exam_date": exam_date,
            "exam_time": exam_time,
            "exam_type": exam_type,
            "exam": exam_payload
        }), 201

    except Exception:
        logger.exception("Failed to add exam")
        return jsonify({
            "message": "Failed to add exam"
        }), 500


@exams_bp.route("/api/exams/<int:user_id>", methods=["GET"])
def get_exams(user_id):
    """Retrieve all exams for a specific user, including subject_id."""
    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err}), auth_code

    try:
        with get_cursor(dictionary=True) as (cursor, connection):
            query = """
                SELECT
                    exams.id,
                    exams.subject_id,
                    subjects.name AS subject_name,
                    exams.exam_date,
                    exams.exam_time,
                    exams.exam_type
                FROM exams
                JOIN subjects
                    ON exams.subject_id = subjects.id
                WHERE exams.user_id = %s
                ORDER BY exams.exam_date ASC
            """
            cursor.execute(query, (user_id,))
            exams = cursor.fetchall()

        today = date.today()
        for exam in exams:
            exam_date = exam["exam_date"]

            if exam_date is not None:
                exam["days_remaining"] = (exam_date - today).days
                exam["exam_date"] = exam_date.isoformat()
            else:
                exam["days_remaining"] = None

            if exam["exam_time"] is not None:
                exam["exam_time"] = str(exam["exam_time"])

        return jsonify({
            "exams": exams
        }), 200

    except Exception as e:
        logger.exception("Failed to fetch exams")
        return jsonify({
            "message": "Failed to fetch exams",
            "error": str(e)
        }), 500


@exams_bp.route("/api/exams/<int:exam_id>", methods=["PUT"])
def update_exam(exam_id):
    """Update or reschedule an existing exam."""
    data = request.get_json(silent=True)
    if not data:
        return jsonify({"message": "Please send valid JSON data"}), 400

    user_id = data.get("user_id")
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
            # Check exam exists and belongs to this user
            cursor.execute(
                "SELECT id, subject_id, exam_date, exam_time, exam_type FROM exams WHERE id = %s AND user_id = %s",
                (exam_id, user_id)
            )
            exam = cursor.fetchone()
            if not exam:
                return jsonify({"message": "Exam not found or access denied"}), 404

            # Resolve updated values
            new_subject_id = data.get("subject_id", exam["subject_id"])
            new_exam_date = data.get("exam_date", str(exam["exam_date"]))
            new_exam_time = data.get("exam_time", str(exam["exam_time"]) if exam["exam_time"] else None)
            new_exam_type = data.get("exam_type", exam["exam_type"])

            # Validate subject ownership if changing subject
            if int(new_subject_id) != exam["subject_id"]:
                cursor.execute(
                    "SELECT id FROM subjects WHERE id = %s AND user_id = %s",
                    (new_subject_id, user_id)
                )
                if not cursor.fetchone():
                    return jsonify({"message": "Target subject not found or does not belong to this user"}), 403

            # Validate exam_date
            try:
                parsed_exam_date = date.fromisoformat(str(new_exam_date))
            except (ValueError, TypeError):
                return jsonify({"message": "Invalid exam date. Use YYYY-MM-DD format"}), 400

            if parsed_exam_date < date.today():
                return jsonify({"message": "Exam date cannot be in the past"}), 400

            # Duplicate check (excluding current exam)
            cursor.execute(
                """
                SELECT id FROM exams
                WHERE user_id = %s AND subject_id = %s AND exam_date = %s AND exam_time <=> %s AND id != %s
                """,
                (user_id, new_subject_id, new_exam_date, new_exam_time, exam_id)
            )
            if cursor.fetchone():
                return jsonify({
                    "message": "An exam already exists for this subject at the same date and time"
                }), 409

            # Update the exam record
            update_query = """
                UPDATE exams
                SET subject_id = %s, exam_date = %s, exam_time = %s, exam_type = %s
                WHERE id = %s AND user_id = %s
            """
            cursor.execute(
                update_query,
                (new_subject_id, new_exam_date, new_exam_time, new_exam_type, exam_id, user_id)
            )
            connection.commit()

        today = date.today()
        days_remaining = (parsed_exam_date - today).days

        return jsonify({
            "message": "Exam updated successfully",
            "exam": {
                "id": exam_id,
                "subject_id": int(new_subject_id),
                "exam_date": str(new_exam_date),
                "exam_time": str(new_exam_time) if new_exam_time else None,
                "exam_type": new_exam_type,
                "days_remaining": days_remaining
            }
        }), 200

    except Exception:
        logger.exception("Failed to update exam")
        return jsonify({"message": "Failed to update exam"}), 500


@exams_bp.route("/api/exams/<int:exam_id>", methods=["DELETE"])
def delete_exam(exam_id):
    """Delete an upcoming exam."""
    user_id_val = request.args.get("user_id")
    if not user_id_val:
        body = request.get_json(silent=True) or {}
        user_id_val = body.get("user_id")

    if not user_id_val:
        return jsonify({"message": "user_id is required"}), 400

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
                "SELECT id FROM exams WHERE id = %s AND user_id = %s",
                (exam_id, user_id)
            )
            if not cursor.fetchone():
                return jsonify({"message": "Exam not found or access denied"}), 404

            cursor.execute(
                "DELETE FROM exams WHERE id = %s AND user_id = %s",
                (exam_id, user_id)
            )
            connection.commit()

        return jsonify({
            "message": "Exam deleted successfully",
            "exam_id": exam_id
        }), 200

    except Exception:
        logger.exception("Failed to delete exam")
        return jsonify({"message": "Failed to delete exam"}), 500
