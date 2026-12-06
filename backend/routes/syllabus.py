"""
AI Syllabus Processing and Staging API Routes.
Enables students to analyze syllabus documents, review and edit extracted
units and topics, and confirm them into the database curriculum.
"""
import json
import logging
from flask import Blueprint, request, jsonify

from config import Config
from database.connection import get_cursor
from middleware.auth import verify_request_authorization
from middleware.rate_limiter import rate_limit
from services.syllabus_extractor import extract_document_text
from services.ai_syllabus_service import (
    parse_and_structure_syllabus,
    SyllabusExtractionResult,
    UnitItem,
    TopicItem,
)
from utils.file_security import ensure_upload_directories, resolve_safe_filepath

logger = logging.getLogger(__name__)
syllabus_bp = Blueprint("syllabus_bp", __name__)


# ---------------------------------------------------------------------------
# 1. Trigger AI Syllabus Analysis
# ---------------------------------------------------------------------------

@syllabus_bp.route("/api/syllabus/analyze/<int:document_id>", methods=["POST"])
@rate_limit(max_requests=Config.RATE_LIMIT_AI_MAX, window_seconds=Config.RATE_LIMIT_AI_WINDOW)
def analyze_syllabus(document_id):
    """
    Extract and structure syllabus units and topics from an uploaded document.
    Saves the extracted structure to the syllabus_analyses staging table.
    """
    body = request.get_json(silent=True) or {}
    user_id_val = body.get("user_id") or request.args.get("user_id")

    # If user_id is provided, verify authorization
    if user_id_val:
        try:
            user_id = int(user_id_val)
            auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
            if not auth_ok:
                return jsonify({"message": auth_err}), auth_code
        except (ValueError, TypeError):
            return jsonify({"message": "user_id must be an integer"}), 400
    else:
        user_id = None

    try:
        with get_cursor(dictionary=True) as (cursor, conn):
            cursor.execute(
                """
                SELECT d.id, d.user_id, d.subject_id, d.doc_type, d.filename,
                       d.original_filename, d.extracted_text, d.total_pages,
                       s.name AS subject_name
                FROM documents d
                JOIN subjects s ON d.subject_id = s.id
                WHERE d.id = %s
                """,
                (document_id,)
            )
            doc = cursor.fetchone()

        if not doc:
            return jsonify({"message": "Document not found"}), 404

        # If user_id wasn't in body, verify using the document's user_id
        if user_id is None:
            user_id = doc["user_id"]
            auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
            if not auth_ok:
                return jsonify({"message": auth_err}), auth_code
        elif doc["user_id"] != user_id:
            return jsonify({"message": "Document does not belong to this user"}), 403

        raw_text = (doc.get("extracted_text") or "").strip()

        # If extracted_text is missing or empty, attempt on-disk re-extraction
        if not raw_text:
            dirs = ensure_upload_directories()
            sub_dir = dirs["syllabus"] if doc["doc_type"] == "syllabus" else dirs["notes"]
            try:
                target_path = resolve_safe_filepath(sub_dir, doc["filename"])
                re_extracted, total_pages, err = extract_document_text(target_path)
                if re_extracted:
                    raw_text = re_extracted
                    with get_cursor(dictionary=True) as (cursor, conn):
                        cursor.execute(
                            "UPDATE documents SET extracted_text = %s, total_pages = %s WHERE id = %s",
                            (raw_text, total_pages, document_id)
                        )
                        conn.commit()
            except Exception as read_err:
                logger.warning("Could not re-extract file for document %d: %s", document_id, read_err)

        if not raw_text:
            return jsonify({
                "message": "The document contains no readable text. Ensure the file has syllabus content."
            }), 400

        # Run AI / Heuristic Extraction
        subject_name = doc.get("subject_name") or "Subject Syllabus"
        structured_result = parse_and_structure_syllabus(raw_text, subject_name=subject_name)
        extracted_dict = structured_result.model_dump()
        if "units" in extracted_dict and "modules" not in extracted_dict:
            extracted_dict["modules"] = extracted_dict["units"]

        # Save to syllabus_analyses staging table
        with get_cursor(dictionary=True) as (cursor, conn):
            # Check if analysis record already exists for this document
            cursor.execute(
                "SELECT id FROM syllabus_analyses WHERE document_id = %s AND user_id = %s",
                (document_id, user_id)
            )
            existing = cursor.fetchone()

            json_payload = json.dumps(extracted_dict)
            if existing:
                analysis_id = existing["id"]
                cursor.execute(
                    """
                    UPDATE syllabus_analyses
                    SET status = 'analyzed',
                        raw_text = %s,
                        extracted_data = %s
                    WHERE id = %s
                    """,
                    (raw_text[:20000], json_payload, analysis_id)
                )
            else:
                cursor.execute(
                    """
                    INSERT INTO syllabus_analyses
                        (document_id, user_id, subject_id, status, raw_text, extracted_data)
                    VALUES (%s, %s, %s, 'analyzed', %s, %s)
                    """,
                    (document_id, user_id, doc["subject_id"], raw_text[:20000], json_payload)
                )
                analysis_id = cursor.lastrowid
            conn.commit()

        total_units = len(extracted_dict.get("units", []))
        total_topics = sum(len(u.get("topics", [])) for u in extracted_dict.get("units", []))

        return jsonify({
            "message": "Syllabus analyzed successfully",
            "analysis_id": analysis_id,
            "document_id": document_id,
            "subject_id": doc["subject_id"],
            "subject_name": subject_name,
            "status": "analyzed",
            "total_units": total_units,
            "total_topics": total_topics,
            "data": extracted_dict
        }), 200

    except Exception:
        logger.exception("Failed to analyze syllabus")
        return jsonify({"message": "Failed to analyze syllabus"}), 500


# ---------------------------------------------------------------------------
# 2. Get Staged Syllabus Analysis
# ---------------------------------------------------------------------------

@syllabus_bp.route("/api/syllabus/analysis/<int:document_id>", methods=["GET"])
def get_syllabus_analysis(document_id):
    """
    Retrieve staged syllabus analysis for student review and inspection.
    """
    user_id_val = request.args.get("user_id")
    if not user_id_val:
        return jsonify({"message": "user_id is required"}), 400

    try:
        user_id = int(user_id_val)
    except (ValueError, TypeError):
        return jsonify({"message": "user_id must be an integer"}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err}), auth_code

    try:
        with get_cursor(dictionary=True) as (cursor, conn):
            cursor.execute(
                """
                SELECT sa.id AS analysis_id, sa.document_id, sa.user_id, sa.subject_id,
                       sa.status, sa.extracted_data, sa.created_at, sa.updated_at,
                       d.original_filename, s.name AS subject_name
                FROM syllabus_analyses sa
                JOIN documents d ON sa.document_id = d.id
                JOIN subjects s ON sa.subject_id = s.id
                WHERE sa.document_id = %s AND sa.user_id = %s
                ORDER BY sa.id DESC LIMIT 1
                """,
                (document_id, user_id)
            )
            analysis = cursor.fetchone()

        if not analysis:
            return jsonify({
                "message": "No syllabus analysis found for this document. Run POST /api/syllabus/analyze first."
            }), 404

        extracted_data = analysis.get("extracted_data")
        if isinstance(extracted_data, str):
            extracted_data = json.loads(extracted_data)

        return jsonify({
            "analysis_id": analysis["analysis_id"],
            "document_id": analysis["document_id"],
            "user_id": analysis["user_id"],
            "subject_id": analysis["subject_id"],
            "subject_name": analysis["subject_name"],
            "original_filename": analysis["original_filename"],
            "status": analysis["status"],
            "extracted_data": extracted_data,
            "created_at": analysis["created_at"].isoformat() if analysis.get("created_at") else None,
            "updated_at": analysis["updated_at"].isoformat() if analysis.get("updated_at") else None,
        }), 200

    except Exception:
        logger.exception("Failed to retrieve syllabus analysis")
        return jsonify({"message": "Failed to retrieve syllabus analysis"}), 500


# ---------------------------------------------------------------------------
# 3. Update Staged Syllabus Analysis (Student Edits)
# ---------------------------------------------------------------------------

@syllabus_bp.route("/api/syllabus/analysis/<int:document_id>", methods=["PUT"])
def update_syllabus_analysis(document_id):
    """
    Allow the student to edit, add, delete, or reorder units and topics
    in the staged syllabus analysis before confirming into the curriculum.
    """
    body = request.get_json(silent=True) or {}
    user_id_val = body.get("user_id")

    if not user_id_val:
        return jsonify({"message": "user_id is required"}), 400

    try:
        user_id = int(user_id_val)
    except (ValueError, TypeError):
        return jsonify({"message": "user_id must be an integer"}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err}), auth_code

    units_payload = body.get("units")
    if not isinstance(units_payload, list):
        return jsonify({"message": "'units' must be a list of unit objects"}), 400

    # Validate payload structure using Pydantic
    try:
        subject_name = body.get("subject_name") or "Subject Syllabus"
        validated_result = SyllabusExtractionResult(
            subject_name=subject_name,
            units=[UnitItem(**u) for u in units_payload]
        )
    except Exception as val_err:
        return jsonify({"message": f"Invalid syllabus schema: {str(val_err)}"}), 400

    validated_dict = validated_result.model_dump()

    try:
        with get_cursor(dictionary=True) as (cursor, conn):
            cursor.execute(
                "SELECT id FROM syllabus_analyses WHERE document_id = %s AND user_id = %s",
                (document_id, user_id)
            )
            analysis = cursor.fetchone()
            if not analysis:
                return jsonify({"message": "Syllabus analysis not found for this document"}), 404

            json_payload = json.dumps(validated_dict)
            cursor.execute(
                """
                UPDATE syllabus_analyses
                SET extracted_data = %s,
                    status = 'analyzed'
                WHERE id = %s
                """,
                (json_payload, analysis["id"])
            )
            conn.commit()

        return jsonify({
            "message": "Syllabus analysis updated successfully",
            "document_id": document_id,
            "data": validated_dict
        }), 200

    except Exception:
        logger.exception("Failed to update syllabus analysis")
        return jsonify({"message": "Failed to update syllabus analysis"}), 500


# ---------------------------------------------------------------------------
# 4. Confirm Staged Syllabus Analysis into Permanent Curriculum
# ---------------------------------------------------------------------------

@syllabus_bp.route("/api/syllabus/confirm/<int:document_id>", methods=["POST"])
def confirm_syllabus(document_id):
    """
    Student approves the syllabus.
    Synchronizes staged units and topics into MySQL modules, units, and topics tables.
    Prevents duplicate topic creation and makes topics immediately available to planners.
    """
    body = request.get_json(silent=True) or {}
    user_id_val = body.get("user_id") or request.args.get("user_id")

    if not user_id_val:
        return jsonify({"message": "user_id is required"}), 400

    try:
        user_id = int(user_id_val)
    except (ValueError, TypeError):
        return jsonify({"message": "user_id must be an integer"}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err}), auth_code

    try:
        with get_cursor(dictionary=True) as (cursor, conn):
            cursor.execute(
                """
                SELECT sa.id AS analysis_id, sa.document_id, sa.subject_id, sa.status, sa.extracted_data
                FROM syllabus_analyses sa
                WHERE sa.document_id = %s AND sa.user_id = %s
                """,
                (document_id, user_id)
            )
            analysis = cursor.fetchone()

            if not analysis:
                return jsonify({"message": "Syllabus analysis record not found"}), 404

            subject_id = analysis["subject_id"]
            extracted_data = analysis["extracted_data"]
            if isinstance(extracted_data, str):
                extracted_data = json.loads(extracted_data)

            units = extracted_data.get("units", [])
            if not units:
                return jsonify({"message": "No units found in staged syllabus to confirm"}), 400

            created_modules_count = 0
            created_units_count = 0
            created_topics_count = 0
            skipped_topics_count = 0

            # Atomic database transaction
            for u_idx, u in enumerate(units):
                unit_number = int(u.get("unit_number") or (u_idx + 1))
                unit_name = str(u.get("unit_name") or f"Unit {unit_number}").strip()

                # 1. Ensure Module exists for this subject
                cursor.execute(
                    "SELECT id FROM modules WHERE subject_id = %s AND module_number = %s",
                    (subject_id, unit_number)
                )
                mod_row = cursor.fetchone()
                if mod_row:
                    module_id = mod_row["id"]
                else:
                    cursor.execute(
                        "INSERT INTO modules (subject_id, module_number, module_name) VALUES (%s, %s, %s)",
                        (subject_id, unit_number, f"Module {unit_number}: {unit_name}")
                    )
                    module_id = cursor.lastrowid
                    created_modules_count += 1

                # 2. Ensure Unit exists under this Module
                cursor.execute(
                    "SELECT id FROM units WHERE module_id = %s AND unit_number = %s",
                    (module_id, unit_number)
                )
                unit_row = cursor.fetchone()
                if unit_row:
                    unit_id = unit_row["id"]
                else:
                    cursor.execute(
                        "INSERT INTO units (module_id, unit_number, unit_name) VALUES (%s, %s, %s)",
                        (module_id, unit_number, unit_name)
                    )
                    unit_id = cursor.lastrowid
                    created_units_count += 1

                # 3. Insert Topics under this Unit and Subject
                topics = u.get("topics", [])
                for t in topics:
                    topic_name = str(t.get("topic_name") or "").strip()
                    if not topic_name:
                        continue

                    difficulty = int(t.get("difficulty") or 3)
                    if difficulty < 1 or difficulty > 5:
                        difficulty = 3

                    # Check for duplicate topic in this subject
                    cursor.execute(
                        "SELECT id, unit_id FROM topics WHERE subject_id = %s AND LOWER(topic_name) = %s",
                        (subject_id, topic_name.lower())
                    )
                    existing_topic = cursor.fetchone()

                    if existing_topic:
                        # If topic exists without a unit assigned, assign it to this unit
                        if not existing_topic.get("unit_id"):
                            cursor.execute(
                                "UPDATE topics SET unit_id = %s WHERE id = %s",
                                (unit_id, existing_topic["id"])
                            )
                        skipped_topics_count += 1
                    else:
                        cursor.execute(
                            """
                            INSERT INTO topics
                                (subject_id, topic_name, difficulty, status, unit_id, confidence_level)
                            VALUES (%s, %s, %s, 'pending', %s, 3)
                            """,
                            (subject_id, topic_name, difficulty, unit_id)
                        )
                        created_topics_count += 1

            # Update status to approved
            cursor.execute(
                "UPDATE syllabus_analyses SET status = 'approved' WHERE id = %s",
                (analysis["analysis_id"],)
            )
            conn.commit()

        return jsonify({
            "message": "Syllabus successfully approved and synchronized into curriculum",
            "document_id": document_id,
            "subject_id": subject_id,
            "status": "approved",
            "modules_created": created_modules_count,
            "units_created": created_units_count,
            "topics_created": created_topics_count,
            "topics_skipped_duplicates": skipped_topics_count
        }), 200

    except Exception:
        logger.exception("Failed to confirm syllabus")
        return jsonify({"message": "Failed to confirm syllabus"}), 500


# ---------------------------------------------------------------------------
# 5. List Pending Syllabus Analyses for User
# ---------------------------------------------------------------------------

@syllabus_bp.route("/api/syllabus/pending/<int:user_id>", methods=["GET"])
def list_pending_syllabus_analyses(user_id):
    """List all staged syllabus analyses for a user that are pending or analyzed."""
    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err}), auth_code

    try:
        with get_cursor(dictionary=True) as (cursor, conn):
            cursor.execute(
                """
                SELECT sa.id AS analysis_id, sa.document_id, sa.subject_id, sa.status,
                       sa.created_at, sa.updated_at, d.original_filename, s.name AS subject_name
                FROM syllabus_analyses sa
                JOIN documents d ON sa.document_id = d.id
                JOIN subjects s ON sa.subject_id = s.id
                WHERE sa.user_id = %s
                ORDER BY sa.created_at DESC
                """,
                (user_id,)
            )
            rows = cursor.fetchall()

        for r in rows:
            if r.get("created_at"):
                r["created_at"] = r["created_at"].isoformat()
            if r.get("updated_at"):
                r["updated_at"] = r["updated_at"].isoformat()

        return jsonify({
            "user_id": user_id,
            "total_analyses": len(rows),
            "analyses": rows
        }), 200

    except Exception:
        logger.exception("Failed to list pending syllabus analyses")
        return jsonify({"message": "Failed to list pending syllabus analyses"}), 500
