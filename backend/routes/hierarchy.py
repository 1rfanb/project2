"""Hierarchy routes (Modules and Units) for Intelligent Exam Planner."""
import logging
from flask import Blueprint, request, jsonify, g

from database.connection import get_cursor
from middleware.auth import require_auth

logger = logging.getLogger(__name__)
hierarchy_bp = Blueprint("hierarchy_bp", __name__)


def _authorize_subject(cursor, subject_id):
    cursor.execute("SELECT id, user_id FROM subjects WHERE id = %s", (subject_id,))
    row = cursor.fetchone()
    if row is None:
        return jsonify({"message": "Subject not found"}), 404
    if row["user_id"] != g.current_user["user_id"] and g.current_user.get("role") != "admin":
        return jsonify({"message": "Access denied: Subject does not belong to this user"}), 403
    return None


def _authorize_module(cursor, module_id):
    cursor.execute(
        "SELECT m.id, s.user_id FROM modules m JOIN subjects s ON m.subject_id = s.id WHERE m.id = %s",
        (module_id,)
    )
    row = cursor.fetchone()
    if row is None:
        return jsonify({"message": "Module not found"}), 404
    if row["user_id"] != g.current_user["user_id"] and g.current_user.get("role") != "admin":
        return jsonify({"message": "Access denied: Module does not belong to this user"}), 403
    return None


def _authorize_unit(cursor, unit_id):
    cursor.execute(
        """
        SELECT u.id, s.user_id
        FROM units u
        JOIN modules m ON u.module_id = m.id
        JOIN subjects s ON m.subject_id = s.id
        WHERE u.id = %s
        """,
        (unit_id,)
    )
    row = cursor.fetchone()
    if row is None:
        return jsonify({"message": "Unit not found"}), 404
    if row["user_id"] != g.current_user["user_id"] and g.current_user.get("role") != "admin":
        return jsonify({"message": "Access denied: Unit does not belong to this user"}), 403
    return None


@hierarchy_bp.route("/api/modules", methods=["POST"])
@require_auth
def create_module():
    """Create a new module under a subject."""
    data = request.get_json(silent=True)

    if not data:
        return jsonify({"message": "JSON body is required"}), 400

    required_fields = ["subject_id", "module_number", "module_name"]
    for field in required_fields:
        if data.get(field) is None:
            return jsonify({
                "message": f"{field} is required"
            }), 400

    try:
        subject_id = int(data["subject_id"])
        module_number = int(data["module_number"])
        module_name = data["module_name"].strip()

        if module_number < 1 or not module_name:
            return jsonify({
                "message": "Valid module number and name are required"
            }), 400

        with get_cursor(dictionary=True) as (cursor, connection):
            err = _authorize_subject(cursor, subject_id)
            if err:
                return err

            cursor.execute(
                """
                INSERT INTO modules
                    (subject_id, module_number, module_name)
                VALUES (%s, %s, %s)
                """,
                (subject_id, module_number, module_name)
            )
            connection.commit()
            module_id = cursor.lastrowid

        return jsonify({
            "message": "Module created successfully",
            "module_id": module_id,
            "subject_id": subject_id,
            "module_number": module_number,
            "module_name": module_name
        }), 201

    except Exception:
        logger.exception("Failed to create module")
        return jsonify({
            "message": "Failed to create module. Check server logs."
        }), 500


@hierarchy_bp.route("/api/modules/<int:subject_id>", methods=["GET"])
@require_auth
def get_modules(subject_id):
    """Retrieve all modules for a given subject."""
    try:
        with get_cursor(dictionary=True) as (cursor, connection):
            err = _authorize_subject(cursor, subject_id)
            if err:
                return err
            cursor.execute(
                """
                SELECT
                    id AS module_id,
                    subject_id,
                    module_number,
                    module_name,
                    created_at
                FROM modules
                WHERE subject_id = %s
                ORDER BY module_number ASC
                """,
                (subject_id,)
            )
            modules = cursor.fetchall()

        for module in modules:
            if module.get("created_at"):
                module["created_at"] = module["created_at"].isoformat()

        return jsonify({
            "subject_id": subject_id,
            "total_modules": len(modules),
            "modules": modules
        }), 200

    except Exception:
        logger.exception("Failed to retrieve modules")
        return jsonify({
            "message": "Failed to retrieve modules"
        }), 500


@hierarchy_bp.route("/api/units", methods=["POST"])
@require_auth
def create_unit():
    """Create a new unit under a module."""
    data = request.get_json(silent=True)

    if not data:
        return jsonify({
            "message": "JSON body is required"
        }), 400

    required_fields = ["module_id", "unit_number", "unit_name"]
    for field in required_fields:
        if data.get(field) is None:
            return jsonify({
                "message": f"{field} is required"
            }), 400

    try:
        module_id = int(data["module_id"])
        unit_number = int(data["unit_number"])
        unit_name = data["unit_name"].strip()

        if module_id < 1 or unit_number < 1 or not unit_name:
            return jsonify({
                "message": "Valid module ID, unit number, and unit name are required"
            }), 400

        with get_cursor(dictionary=True) as (cursor, connection):
            err = _authorize_module(cursor, module_id)
            if err:
                return err

            cursor.execute(
                """
                INSERT INTO units
                    (module_id, unit_number, unit_name)
                VALUES (%s, %s, %s)
                """,
                (module_id, unit_number, unit_name)
            )
            connection.commit()
            unit_id = cursor.lastrowid

        return jsonify({
            "message": "Unit created successfully",
            "unit_id": unit_id,
            "module_id": module_id,
            "unit_number": unit_number,
            "unit_name": unit_name
        }), 201

    except Exception:
        logger.exception("Failed to create unit")
        return jsonify({
            "message": "Failed to create unit. Check server logs."
        }), 500


@hierarchy_bp.route("/api/units/<int:module_id>", methods=["GET"])
@require_auth
def get_units(module_id):
    """Retrieve all units for a given module."""
    try:
        with get_cursor(dictionary=True) as (cursor, connection):
            err = _authorize_module(cursor, module_id)
            if err:
                return err
            cursor.execute(
                """
                SELECT
                    id AS unit_id,
                    module_id,
                    unit_number,
                    unit_name,
                    created_at
                FROM units
                WHERE module_id = %s
                ORDER BY unit_number ASC
                """,
                (module_id,)
            )
            units = cursor.fetchall()

        for unit in units:
            if unit.get("created_at"):
                unit["created_at"] = unit["created_at"].isoformat()

        return jsonify({
            "module_id": module_id,
            "total_units": len(units),
            "units": units
        }), 200

    except Exception:
        logger.exception("Failed to retrieve units")
        return jsonify({
            "message": "Failed to retrieve units"
        }), 500


@hierarchy_bp.route("/api/units/<int:unit_id>/topics", methods=["GET"])
@require_auth
def get_topics_by_unit(unit_id):
    """Retrieve all topics assigned to a specific unit."""
    try:
        with get_cursor(dictionary=True) as (cursor, connection):
            err = _authorize_unit(cursor, unit_id)
            if err:
                return err
            cursor.execute(
                """
                SELECT
                    t.id AS topic_id,
                    t.subject_id,
                    t.unit_id,
                    t.topic_name,
                    t.difficulty,
                    t.status,
                    t.confidence_level,
                    t.created_at
                FROM topics t
                JOIN units u ON t.unit_id = u.id
                JOIN modules m ON u.module_id = m.id
                WHERE u.id = %s
                ORDER BY t.id ASC
                """,
                (unit_id,)
            )
            topics = cursor.fetchall()

        for topic in topics:
            if topic.get("created_at"):
                topic["created_at"] = topic["created_at"].isoformat()

        return jsonify({
            "unit_id": unit_id,
            "total_topics": len(topics),
            "topics": topics
        }), 200

    except Exception:
        logger.exception("Failed to retrieve unit topics")
        return jsonify({
            "message": "Failed to retrieve topics"
        }), 500


@hierarchy_bp.route("/api/hierarchy/overview/<int:subject_id>", methods=["GET"])
@require_auth
def get_hierarchy_overview(subject_id):
    """
    Retrieve full hierarchical curriculum tree for a subject:
    Subject -> Modules -> Units -> Topics, plus unassigned topics.
    """
    try:
        with get_cursor(dictionary=True) as (cursor, connection):
            err = _authorize_subject(cursor, subject_id)
            if err:
                return err
            # 1. Fetch modules
            cursor.execute(
                """
                SELECT id AS module_id, module_number, module_name
                FROM modules
                WHERE subject_id = %s
                ORDER BY module_number ASC, id ASC
                """,
                (subject_id,)
            )
            modules = cursor.fetchall()

            # 2. Fetch units for these modules
            module_ids = [m["module_id"] for m in modules]
            units_by_module = {}
            if module_ids:
                format_strings = ",".join(["%s"] * len(module_ids))
                cursor.execute(
                    f"""
                    SELECT id AS unit_id, module_id, unit_number, unit_name
                    FROM units
                    WHERE module_id IN ({format_strings})
                    ORDER BY unit_number ASC, id ASC
                    """,
                    tuple(module_ids)
                )
                for u in cursor.fetchall():
                    units_by_module.setdefault(u["module_id"], []).append(u)

            # 3. Fetch all topics for the subject
            cursor.execute(
                """
                SELECT id AS topic_id, topic_name, difficulty, status, confidence_level, unit_id, created_at
                FROM topics
                WHERE subject_id = %s
                ORDER BY id ASC
                """,
                (subject_id,)
            )
            all_topics = cursor.fetchall()

        topics_by_unit = {}
        unassigned_topics = []
        for t in all_topics:
            if t.get("created_at"):
                t["created_at"] = t["created_at"].isoformat()
            if t.get("unit_id"):
                topics_by_unit.setdefault(t["unit_id"], []).append(t)
            else:
                unassigned_topics.append(t)

        # Assemble tree
        tree = []
        for m in modules:
            mod_copy = dict(m)
            mod_units = units_by_module.get(m["module_id"], [])
            unit_list = []
            for u in mod_units:
                u_copy = dict(u)
                u_copy["topics"] = topics_by_unit.get(u["unit_id"], [])
                unit_list.append(u_copy)
            mod_copy["units"] = unit_list
            tree.append(mod_copy)

        return jsonify({
            "subject_id": subject_id,
            "modules": tree,
            "unassigned_topics": unassigned_topics,
            "total_topics": len(all_topics)
        }), 200

    except Exception:
        logger.exception("Failed to retrieve hierarchy overview")
        return jsonify({"message": "Failed to retrieve hierarchy overview"}), 500
