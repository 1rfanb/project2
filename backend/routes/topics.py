"""Topics routes for Intelligent Exam Planner."""
import logging
from flask import Blueprint, request, jsonify, g

from database.connection import get_cursor
from middleware.auth import verify_request_authorization, extract_bearer_token, verify_auth_token, require_auth

logger = logging.getLogger(__name__)
topics_bp = Blueprint("topics_bp", __name__)


@topics_bp.route("/api/topics", methods=["POST"])
@require_auth
def add_topic():
    """Add a new topic to a subject with duplicate topic prevention."""
    data = request.get_json(silent=True) or {}

    subject_id = data.get("subject_id")
    topic_name = data.get("topic_name")
    difficulty = data.get("difficulty", 3)
    user_id = data.get("user_id") if data.get("user_id") is not None else g.current_user["user_id"]

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err}), auth_code

    if not subject_id or not topic_name:
        return jsonify({
            "message": "Subject ID and topic name are required"
        }), 400

    try:
        subject_id = int(subject_id)
        clean_name = str(topic_name).strip()
        difficulty = int(difficulty)
    except (ValueError, TypeError):
        return jsonify({"message": "Invalid subject_id or difficulty"}), 400

    if not clean_name:
        return jsonify({"message": "Topic name cannot be empty"}), 400

    if difficulty < 1 or difficulty > 5:
        return jsonify({"message": "Difficulty must be between 1 and 5"}), 400

    try:
        with get_cursor(dictionary=True) as (cursor, connection):
            # Check subject exists
            cursor.execute("SELECT id, user_id FROM subjects WHERE id = %s", (subject_id,))
            subject = cursor.fetchone()
            if not subject:
                return jsonify({"message": "Subject not found"}), 404

            if user_id and subject["user_id"] != int(user_id):
                return jsonify({"message": "Subject does not belong to this user"}), 403

            # Check duplicate topic in this subject
            cursor.execute(
                "SELECT id FROM topics WHERE subject_id = %s AND LOWER(topic_name) = %s",
                (subject_id, clean_name.lower())
            )
            if cursor.fetchone():
                return jsonify({
                    "message": f"A topic with the name '{clean_name}' already exists in this subject"
                }), 409

            query = """
                INSERT INTO topics (subject_id, topic_name, difficulty)
                VALUES (%s, %s, %s)
            """
            cursor.execute(query, (subject_id, clean_name, difficulty))
            connection.commit()
            topic_id = cursor.lastrowid

        return jsonify({
            "message": "Topic added successfully",
            "topic_id": topic_id,
            "subject_id": subject_id,
            "topic_name": clean_name,
            "difficulty": difficulty
        }), 201

    except Exception as e:
        logger.exception("Failed to add topic")
        return jsonify({
            "message": "Failed to add topic",
            "error": str(e)
        }), 500


@topics_bp.route("/api/topics/<int:subject_id>", methods=["GET"])
@require_auth
def get_topics(subject_id):
    """Retrieve all topics for a subject owned by the authenticated user."""
    try:
        with get_cursor(dictionary=True) as (cursor, connection):
            cursor.execute("SELECT id, user_id FROM subjects WHERE id = %s", (subject_id,))
            subj = cursor.fetchone()
            if not subj:
                return jsonify({"message": "Subject not found"}), 404
            if subj["user_id"] != g.current_user["user_id"] and g.current_user.get("role") != "admin":
                return jsonify({"message": "Access denied: Subject does not belong to this user"}), 403

            query = """
                SELECT id, subject_id, topic_name, difficulty, status, unit_id, confidence_level, created_at
                FROM topics
                WHERE subject_id = %s
                ORDER BY id ASC
            """
            cursor.execute(query, (subject_id,))
            topics = cursor.fetchall()

        for t in topics:
            if t.get("created_at") is not None:
                t["created_at"] = t["created_at"].isoformat()

        return jsonify({
            "topics": topics
        }), 200

    except Exception as e:
        logger.exception("Failed to fetch topics")
        return jsonify({
            "message": "Failed to fetch topics",
            "error": str(e)
        }), 500


@topics_bp.route("/api/topics/<int:topic_id>", methods=["PUT"])
@require_auth
def update_topic(topic_id):
    """Update topic name, difficulty, confidence, or unit assignment."""
    data = request.get_json(silent=True) or {}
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
            # Verify ownership through subject
            cursor.execute(
                """
                SELECT t.id, t.subject_id, t.topic_name, t.difficulty, t.status, t.unit_id, t.confidence_level
                FROM topics t
                JOIN subjects s ON t.subject_id = s.id
                WHERE t.id = %s AND s.user_id = %s
                """,
                (topic_id, user_id)
            )
            topic = cursor.fetchone()
            if not topic:
                return jsonify({"message": "Topic not found for this user"}), 404

            new_name = str(data.get("topic_name", topic["topic_name"])).strip()
            new_difficulty = int(data.get("difficulty", topic["difficulty"]))
            new_status = data.get("status", topic["status"])
            new_unit_id = data.get("unit_id", topic["unit_id"])
            new_confidence = data.get("confidence_level", topic["confidence_level"])

            if not new_name:
                return jsonify({"message": "Topic name cannot be empty"}), 400

            if new_difficulty < 1 or new_difficulty > 5:
                return jsonify({"message": "Difficulty must be between 1 and 5"}), 400

            if new_status not in ["pending", "learning", "completed"]:
                return jsonify({"message": "Status must be pending, learning, or completed"}), 400

            # Check duplicate name in same subject if renamed
            if new_name.lower() != topic["topic_name"].lower():
                cursor.execute(
                    "SELECT id FROM topics WHERE subject_id = %s AND LOWER(topic_name) = %s AND id != %s",
                    (topic["subject_id"], new_name.lower(), topic_id)
                )
                if cursor.fetchone():
                    return jsonify({
                        "message": f"A topic with the name '{new_name}' already exists in this subject"
                    }), 409

            cursor.execute(
                """
                UPDATE topics
                SET topic_name = %s, difficulty = %s, status = %s, unit_id = %s, confidence_level = %s
                WHERE id = %s
                """,
                (new_name, new_difficulty, new_status, new_unit_id, new_confidence, topic_id)
            )
            connection.commit()

        return jsonify({
            "message": "Topic updated successfully",
            "topic": {
                "id": topic_id,
                "subject_id": topic["subject_id"],
                "topic_name": new_name,
                "difficulty": new_difficulty,
                "status": new_status,
                "unit_id": new_unit_id,
                "confidence_level": new_confidence
            }
        }), 200

    except Exception:
        logger.exception("Failed to update topic")
        return jsonify({"message": "Failed to update topic"}), 500


@topics_bp.route("/api/topics/<int:topic_id>", methods=["DELETE"])
@require_auth
def delete_topic(topic_id):
    """Delete a topic from a subject."""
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
                """
                SELECT t.id
                FROM topics t
                JOIN subjects s ON t.subject_id = s.id
                WHERE t.id = %s AND s.user_id = %s
                """,
                (topic_id, user_id)
            )
            if not cursor.fetchone():
                return jsonify({"message": "Topic not found for this user"}), 404

            cursor.execute("DELETE FROM topics WHERE id = %s", (topic_id,))
            connection.commit()

        return jsonify({
            "message": "Topic deleted successfully",
            "topic_id": topic_id
        }), 200

    except Exception:
        logger.exception("Failed to delete topic")
        return jsonify({"message": "Failed to delete topic"}), 500


def _resolve_topic_user_id(data=None):
    if data and isinstance(data, dict) and data.get("user_id"):
        try:
            return int(data["user_id"])
        except (ValueError, TypeError):
            pass
    if request.args.get("user_id"):
        try:
            return int(request.args.get("user_id"))
        except (ValueError, TypeError):
            pass
    token = extract_bearer_token()
    if token:
        payload, err = verify_auth_token(token)
        if payload and payload.get("user_id"):
            return int(payload["user_id"])
    return None


@topics_bp.route("/api/topics/<int:topic_id>/status", methods=["PUT"])
@require_auth
def update_topic_status(topic_id):
    """Update topic completion status and optional confidence level."""
    data = request.get_json(silent=True)

    if not data:
        return jsonify({"message": "JSON body is required"}), 400

    user_id = _resolve_topic_user_id(data)
    status = data.get("status")
    confidence_level = data.get("confidence_level")

    if status is None:
        return jsonify({"message": "status is required"}), 400

    if status not in ["pending", "learning", "completed"]:
        return jsonify({"message": "Status must be pending, learning, or completed"}), 400

    CONF_MAP = {"low": 1, "medium": 3, "high": 5, "very low": 1, "very high": 5}
    if confidence_level is not None:
        if isinstance(confidence_level, str) and confidence_level.lower() in CONF_MAP:
            confidence_level = CONF_MAP[confidence_level.lower()]
        else:
            try:
                confidence_level = int(confidence_level)
            except (ValueError, TypeError):
                return jsonify({"message": "confidence_level must be an integer from 1 to 5"}), 400

        if confidence_level < 1 or confidence_level > 5:
            return jsonify({"message": "confidence_level must be between 1 and 5"}), 400

    try:
        with get_cursor(dictionary=True) as (cursor, connection):
            if not user_id:
                cursor.execute("SELECT s.user_id FROM topics t JOIN subjects s ON t.subject_id = s.id WHERE t.id = %s", (topic_id,))
                row = cursor.fetchone()
                if not row:
                    return jsonify({"message": "Topic not found"}), 404
                user_id = row["user_id"]

            auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
            if not auth_ok:
                return jsonify({"message": auth_err}), auth_code

            cursor.execute(
                """
                SELECT t.id
                FROM topics t
                JOIN subjects s ON t.subject_id = s.id
                WHERE t.id = %s AND s.user_id = %s
                """,
                (topic_id, user_id)
            )

            if cursor.fetchone() is None:
                return jsonify({"message": "Topic not found for this user"}), 404

            if confidence_level is not None:
                cursor.execute(
                    """
                    UPDATE topics
                    SET status = %s,
                        confidence_level = %s
                    WHERE id = %s
                    """,
                    (status, confidence_level, topic_id)
                )
            else:
                cursor.execute(
                    """
                    UPDATE topics
                    SET status = %s
                    WHERE id = %s
                    """,
                    (status, topic_id)
                )
            connection.commit()

        return jsonify({
            "message": "Topic status updated successfully",
            "topic_id": topic_id,
            "status": status,
            "confidence_level": confidence_level,
            "user_id": user_id
        }), 200

    except Exception:
        logger.exception("Failed to update topic status")
        return jsonify({"message": "Failed to update topic status"}), 500


@topics_bp.route("/api/topics/<int:topic_id>/unit", methods=["PUT"])
@require_auth
def assign_topic_to_unit(topic_id):
    """Assign or unassign a topic to/from a unit."""
    data = request.get_json(silent=True)

    if not data or data.get("user_id") is None:
        return jsonify({"message": "user_id is required"}), 400

    try:
        user_id = int(data["user_id"])
        unit_id = data.get("unit_id")

        auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
        if not auth_ok:
            return jsonify({"message": auth_err}), auth_code

        with get_cursor(dictionary=True) as (cursor, connection):
            # Check whether the topic belongs to this user
            cursor.execute(
                """
                SELECT t.id
                FROM topics t
                JOIN subjects s ON t.subject_id = s.id
                WHERE t.id = %s AND s.user_id = %s
                """,
                (topic_id, user_id)
            )

            if cursor.fetchone() is None:
                return jsonify({"message": "Topic not found for this user"}), 404

            # Allow removing a topic from its unit using null
            if unit_id is not None:
                unit_id = int(unit_id)

                cursor.execute(
                    """
                    SELECT u.id
                    FROM units u
                    JOIN modules m ON u.module_id = m.id
                    JOIN subjects s ON m.subject_id = s.id
                    WHERE u.id = %s AND s.user_id = %s
                    """,
                    (unit_id, user_id)
                )

                if cursor.fetchone() is None:
                    return jsonify({"message": "Unit not found for this user"}), 404

            cursor.execute(
                """
                UPDATE topics
                SET unit_id = %s
                WHERE id = %s
                """,
                (unit_id, topic_id)
            )
            connection.commit()

        return jsonify({
            "message": "Topic unit updated successfully",
            "topic_id": topic_id,
            "unit_id": unit_id,
            "user_id": user_id
        }), 200

    except Exception:
        logger.exception("Failed to assign topic to unit")
        return jsonify({"message": "Failed to assign topic to unit"}), 500


@topics_bp.route("/api/topics/<int:topic_id>/confidence", methods=["PUT"])
@require_auth
def update_topic_confidence(topic_id):
    """Update confidence level for a specific topic."""
    try:
        data = request.get_json(silent=True) or {}

        if not isinstance(data, dict):
            return jsonify({"message": "Valid JSON request body is required"}), 400

        user_id = data.get("user_id") or _resolve_topic_user_id(data)
        confidence = data.get("confidence_level")

        if confidence is None:
            return jsonify({"message": "confidence_level is required"}), 400

        CONF_MAP = {"low": 1, "medium": 3, "high": 5, "very low": 1, "very high": 5}
        if isinstance(confidence, str) and confidence.lower() in CONF_MAP:
            confidence = CONF_MAP[confidence.lower()]
        else:
            try:
                confidence = int(confidence)
            except (ValueError, TypeError):
                return jsonify({"message": "Confidence level must be an integer from 1 to 5"}), 400

        if confidence < 1 or confidence > 5:
            return jsonify({"message": "Confidence level must be between 1 and 5"}), 400

        with get_cursor(dictionary=True) as (cursor, connection):
            if not user_id:
                cursor.execute("SELECT s.user_id FROM topics t JOIN subjects s ON s.id = t.subject_id WHERE t.id = %s", (topic_id,))
                row = cursor.fetchone()
                if not row:
                    return jsonify({"message": "Topic not found"}), 404
                user_id = row["user_id"]

            auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
            if not auth_ok:
                return jsonify({"message": auth_err}), auth_code

            check_query = """
                SELECT t.id
                FROM topics t
                JOIN subjects s ON s.id = t.subject_id
                WHERE t.id = %s
                  AND s.user_id = %s
            """
            cursor.execute(check_query, (topic_id, user_id))
            topic = cursor.fetchone()

            if topic is None:
                return jsonify({"message": "Topic not found for this user"}), 404

            update_query = """
                UPDATE topics
                SET confidence_level = %s
                WHERE id = %s
            """
            cursor.execute(update_query, (confidence, topic_id))
            connection.commit()

        return jsonify({
            "message": "Confidence level updated successfully",
            "topic_id": topic_id,
            "confidence_level": confidence
        }), 200

    except Exception:
        logger.exception("Confidence update failed")
        return jsonify({"message": "Failed to update confidence level"}), 500
