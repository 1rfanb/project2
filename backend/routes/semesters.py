"""Semester routes for Intelligent Exam Planner."""
import logging
from flask import Blueprint, request, jsonify, g

from database.connection import get_cursor
from middleware.auth import require_auth
from services.semester_service import (
    get_semester_overview_service,
    create_automatic_semester_study_plan_service,
)

logger = logging.getLogger(__name__)
semesters_bp = Blueprint("semesters_bp", __name__)


@semesters_bp.route("/api/semesters", methods=["POST"])
@require_auth
def create_semester():
    """Create a new academic semester for a user."""
    data = request.get_json(silent=True)

    if not data:
        return jsonify({"message": "JSON body is required"}), 400

    user_id = data.get("user_id") if data.get("user_id") is not None else g.current_user["user_id"]
    semester_number = data.get("semester_number")
    academic_year = data.get("academic_year")

    if semester_number is None:
        return jsonify({
            "message": "user_id and semester_number are required"
        }), 400

    try:
        semester_number = int(semester_number)
        user_id = int(user_id)
    except (ValueError, TypeError):
        return jsonify({"message": "user_id and semester_number must be valid integers"}), 400

    if user_id != g.current_user["user_id"] and g.current_user.get("role") != "admin":
        return jsonify({"message": "Access denied: Cannot create semester for another user"}), 403

    try:
        if semester_number < 1 or semester_number > 8:
            return jsonify({
                "message": "semester_number must be between 1 and 8"
            }), 400

        with get_cursor() as (cursor, connection):
            cursor.execute(
                "SELECT id FROM users WHERE id = %s",
                (user_id,)
            )

            if cursor.fetchone() is None:
                return jsonify({"message": "User not found"}), 404

            cursor.execute(
                """
                SELECT id FROM semesters
                WHERE user_id = %s
                  AND semester_number = %s
                  AND academic_year <=> %s
                """,
                (user_id, semester_number, academic_year)
            )

            if cursor.fetchone():
                return jsonify({
                    "message": "This semester already exists"
                }), 409

            cursor.execute(
                """
                INSERT INTO semesters
                    (user_id, semester_number, academic_year)
                VALUES (%s, %s, %s)
                """,
                (user_id, semester_number, academic_year)
            )

            semester_id = cursor.lastrowid
            connection.commit()

        return jsonify({
            "message": "Semester created successfully",
            "semester_id": semester_id,
            "user_id": user_id,
            "semester_number": semester_number,
            "academic_year": academic_year
        }), 201

    except Exception:
        logger.exception("Failed to create semester")
        return jsonify({
            "message": "Failed to create semester"
        }), 500


@semesters_bp.route("/api/semesters/<int:user_id>", methods=["GET"])
@require_auth
def get_semesters(user_id):
    """Retrieve all semesters belonging to a user."""
    if user_id != g.current_user["user_id"] and g.current_user.get("role") != "admin":
        return jsonify({"message": "Access denied"}), 403
    try:
        with get_cursor(dictionary=True) as (cursor, connection):
            cursor.execute(
                """
                SELECT
                    id AS semester_id,
                    semester_number,
                    academic_year,
                    created_at
                FROM semesters
                WHERE user_id = %s
                ORDER BY semester_number ASC
                """,
                (user_id,)
            )
            semesters = cursor.fetchall()

        for semester in semesters:
            if semester["created_at"] is not None:
                semester["created_at"] = semester["created_at"].isoformat()

        return jsonify({
            "user_id": user_id,
            "total_semesters": len(semesters),
            "semesters": semesters
        }), 200

    except Exception:
        logger.exception("Failed to retrieve semesters")
        return jsonify({
            "message": "Failed to retrieve semesters"
        }), 500


@semesters_bp.route(
    "/api/semester-overview/<int:user_id>/<int:semester_id>",
    methods=["GET"]
)
@require_auth
def get_semester_overview(user_id, semester_id):
    """Retrieve comprehensive semester overview with progress and exams."""
    if user_id != g.current_user["user_id"] and g.current_user.get("role") != "admin":
        return jsonify({"message": "Access denied"}), 403
    try:
        result, status_code = get_semester_overview_service(user_id, semester_id)
        return jsonify(result), status_code
    except Exception:
        logger.exception("Failed to retrieve semester overview")
        return jsonify({
            "message": "Failed to retrieve semester overview"
        }), 500


@semesters_bp.route("/api/semester-study-plan/auto", methods=["POST"])
@require_auth
def create_automatic_semester_study_plan():
    """Generate an automated weighted study plan across all semester subjects."""
    try:
        data = request.get_json(silent=True)
        if isinstance(data, dict) and data.get("user_id") is not None:
            try:
                req_uid = int(data["user_id"])
            except (ValueError, TypeError):
                req_uid = None
            if req_uid is not None and req_uid != g.current_user["user_id"] and g.current_user.get("role") != "admin":
                return jsonify({"message": "Access denied"}), 403
        result, status_code = create_automatic_semester_study_plan_service(data)
        return jsonify(result), status_code
    except Exception:
        logger.exception("Automatic semester study plan failed")
        return jsonify({
            "error": "Failed to generate study plan"
        }), 500
