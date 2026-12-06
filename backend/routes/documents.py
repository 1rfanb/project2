"""
Documents and Previous-Year Questions (PYQ) API Routes.
Provides secure PDF upload, question extraction, duplicate analysis, and grounded answers.
"""
import os
import json
import logging
from flask import Blueprint, request, jsonify, send_from_directory

from config import Config
from database.connection import get_cursor
from middleware.auth import verify_request_authorization, check_ownership
from middleware.rate_limiter import rate_limit
from utils.file_security import (
    validate_document_upload,
    validate_pdf_upload,
    generate_secure_stored_filename,
    resolve_safe_filepath,
    ensure_upload_directories,
)
from services.syllabus_extractor import extract_document_text
from services.ai_syllabus_service import parse_and_structure_syllabus
from services.pyq_service import (
    extract_text_from_pdf,
    extract_year_from_filename_or_text,
    extract_questions_from_text,
    group_duplicate_questions,
    map_questions_to_syllabus,
    generate_grounded_answer,
    compute_normalized_hash,
)

logger = logging.getLogger(__name__)
documents_bp = Blueprint("documents_bp", __name__)


@documents_bp.route("/api/documents/upload", methods=["POST"])
def upload_document():
    """
    Securely upload a PDF document (notes, pyq, or syllabus).
    Processes PDF text and auto-extracts questions for PYQ documents.
    """
    user_id_val = request.form.get("user_id")
    subject_id_val = request.form.get("subject_id")
    doc_type = (request.form.get("doc_type") or request.form.get("document_type") or "notes").strip().lower()

    if not user_id_val or not subject_id_val:
        return jsonify({"message": "user_id and subject_id are required"}), 400

    try:
        user_id = int(user_id_val)
        subject_id = int(subject_id_val)
    except (ValueError, TypeError):
        return jsonify({"message": "user_id and subject_id must be valid integers"}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err}), auth_code

    if doc_type not in ("notes", "pyq", "syllabus"):
        return jsonify({"message": "doc_type must be 'notes', 'pyq', or 'syllabus'"}), 400

    if "file" not in request.files:
        return jsonify({"message": "No file part in the request"}), 400

    uploaded_file = request.files["file"]
    allowed_exts = Config.ALLOWED_EXTENSIONS if doc_type == "syllabus" else (Config.ALLOWED_EXTENSIONS - {"txt"})
    is_valid, err = validate_document_upload(uploaded_file, allowed_extensions=allowed_exts, max_size_bytes=Config.MAX_UPLOAD_SIZE)
    if not is_valid:
        return jsonify({"message": err}), 400

    # Ensure upload directories
    dirs = ensure_upload_directories()
    sub_dir = dirs["pyqs"] if doc_type == "pyq" else (dirs["syllabus"] if doc_type == "syllabus" else dirs["notes"])

    # Ownership check and subject name retrieval
    with get_cursor(dictionary=True) as (cursor, conn):
        cursor.execute("SELECT id, name FROM subjects WHERE id = %s AND user_id = %s", (subject_id, user_id))
        subject = cursor.fetchone()
        if not subject:
            return jsonify({"message": "Subject not found or does not belong to this user"}), 404

    # Generate secure path
    orig_name = uploaded_file.filename
    safe_stored_name = generate_secure_stored_filename(orig_name, prefix=doc_type)
    safe_target_path = resolve_safe_filepath(sub_dir, safe_stored_name)

    try:
        uploaded_file.save(safe_target_path)
        file_size = os.path.getsize(safe_target_path)

        # Extract text across multi-format files
        ext = os.path.splitext(orig_name)[1].lower().lstrip(".")
        extracted_text, total_pages, ext_err = extract_document_text(safe_target_path, ext)
        if ext_err:
            logger.warning("Document text extraction issue for %s: %s", safe_stored_name, ext_err)

        # Save to database
        with get_cursor(dictionary=True) as (cursor, conn):
            cursor.execute(
                """
                INSERT INTO documents
                    (user_id, subject_id, doc_type, filename, original_filename, file_size, extracted_text, total_pages)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (user_id, subject_id, doc_type, safe_stored_name, orig_name, file_size, extracted_text, total_pages)
            )
            doc_id = cursor.lastrowid
            conn.commit()

        questions_count = 0
        detected_year = None
        if doc_type == "pyq" and extracted_text:
            detected_year = extract_year_from_filename_or_text(orig_name, extracted_text)
            extracted_qs = extract_questions_from_text(extracted_text, year=detected_year)
            mapped_qs = map_questions_to_syllabus(subject_id, extracted_qs)

            with get_cursor(dictionary=True) as (cursor, conn):
                for q in mapped_qs:
                    cursor.execute(
                        """
                        INSERT INTO pyq_questions
                            (document_id, subject_id, unit_id, module_id, question_number, question_text, normalized_hash, marks, year)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            doc_id,
                            subject_id,
                            q.get("unit_id"),
                            q.get("module_id"),
                            q.get("question_number"),
                            q.get("question_text"),
                            q.get("normalized_hash"),
                            q.get("marks"),
                            q.get("year")
                        )
                    )
                conn.commit()
            questions_count = len(mapped_qs)

        # Auto-stage analysis for syllabus uploads
        analysis_id = None
        if doc_type == "syllabus" and extracted_text:
            try:
                subject_name = subject.get("name") or "Subject Syllabus"
                structured = parse_and_structure_syllabus(extracted_text, subject_name=subject_name)
                extracted_dict = structured.model_dump()
                if "units" in extracted_dict and "modules" not in extracted_dict:
                    extracted_dict["modules"] = extracted_dict["units"]
                with get_cursor(dictionary=True) as (cursor, conn):
                    cursor.execute(
                        """
                        INSERT INTO syllabus_analyses
                            (document_id, user_id, subject_id, status, raw_text, extracted_data)
                        VALUES (%s, %s, %s, 'analyzed', %s, %s)
                        """,
                        (doc_id, user_id, subject_id, extracted_text[:20000], json.dumps(extracted_dict))
                    )
                    analysis_id = cursor.lastrowid
                    conn.commit()
            except Exception as sa_err:
                logger.warning("Auto-staging syllabus analysis failed: %s", sa_err)

        resp_data = {
            "message": "Document uploaded and processed successfully",
            "document_id": doc_id,
            "filename": orig_name,
            "doc_type": doc_type,
            "total_pages": total_pages,
            "file_size": file_size,
            "questions_extracted": questions_count
        }
        if analysis_id:
            resp_data["analysis_id"] = analysis_id
            resp_data["syllabus_status"] = "analyzed"

        return jsonify(resp_data), 201

    except Exception as e:
        logger.exception("Failed to process document upload")
        if os.path.exists(safe_target_path):
            try:
                os.remove(safe_target_path)
            except Exception:
                pass
        return jsonify({"message": "Failed to process document upload", "error": str(e)}), 500


@documents_bp.route("/api/documents/<int:user_id>", methods=["GET"])
@documents_bp.route("/api/documents/<int:user_id>/<int:subject_id>", methods=["GET"])
def get_documents_by_subject(user_id, subject_id=None):
    """List uploaded documents for a user, optionally filtered by subject_id."""
    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err}), auth_code

    try:
        with get_cursor(dictionary=True) as (cursor, conn):
            if subject_id is not None and subject_id > 0:
                query = """
                    SELECT
                        d.id AS document_id,
                        d.user_id,
                        d.subject_id,
                        s.name AS subject_name,
                        d.doc_type,
                        d.original_filename,
                        d.file_size,
                        d.total_pages,
                        d.created_at,
                        COUNT(q.id) AS extracted_questions_count
                    FROM documents d
                    JOIN subjects s ON d.subject_id = s.id
                    LEFT JOIN pyq_questions q ON q.document_id = d.id
                    WHERE d.user_id = %s AND d.subject_id = %s
                    GROUP BY d.id, s.name
                    ORDER BY d.created_at DESC
                """
                cursor.execute(query, (user_id, subject_id))
            else:
                query = """
                    SELECT
                        d.id AS document_id,
                        d.user_id,
                        d.subject_id,
                        s.name AS subject_name,
                        d.doc_type,
                        d.original_filename,
                        d.file_size,
                        d.total_pages,
                        d.created_at,
                        COUNT(q.id) AS extracted_questions_count
                    FROM documents d
                    JOIN subjects s ON d.subject_id = s.id
                    LEFT JOIN pyq_questions q ON q.document_id = d.id
                    WHERE d.user_id = %s
                    GROUP BY d.id, s.name
                    ORDER BY d.created_at DESC
                """
                cursor.execute(query, (user_id,))
            docs = cursor.fetchall()

        for d in docs:
            if d.get("created_at"):
                d["created_at"] = d["created_at"].isoformat()

        return jsonify({
            "subject_id": subject_id,
            "total_documents": len(docs),
            "documents": docs
        }), 200

    except Exception:
        logger.exception("Failed to fetch documents")
        return jsonify({"message": "Failed to fetch documents"}), 500


@documents_bp.route("/api/documents/download/<int:document_id>", methods=["GET"])
def download_document(document_id):
    """Securely download an uploaded document."""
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
                "SELECT filename, original_filename, doc_type FROM documents WHERE id = %s AND user_id = %s",
                (document_id, user_id)
            )
            doc = cursor.fetchone()

        if not doc:
            return jsonify({"message": "Document not found or access denied"}), 404

        dirs = ensure_upload_directories()
        sub_dir = dirs["pyqs"] if doc["doc_type"] == "pyq" else (dirs["syllabus"] if doc["doc_type"] == "syllabus" else dirs["notes"])

        return send_from_directory(
            sub_dir,
            doc["filename"],
            as_attachment=True,
            download_name=doc["original_filename"]
        )

    except Exception:
        logger.exception("Failed to download document")
        return jsonify({"message": "Failed to download document"}), 500


@documents_bp.route("/api/documents/details/<int:document_id>", methods=["GET"])
def get_document_details(document_id):
    """Retrieve metadata and text snippet for a specific document."""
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
                SELECT
                    id AS document_id,
                    user_id,
                    subject_id,
                    doc_type,
                    original_filename,
                    file_size,
                    total_pages,
                    LEFT(extracted_text, 1500) AS text_preview,
                    created_at
                FROM documents
                WHERE id = %s AND user_id = %s
                """,
                (document_id, user_id)
            )
            doc = cursor.fetchone()

        if not doc:
            return jsonify({"message": "Document not found or access denied"}), 404

        if doc.get("created_at"):
            doc["created_at"] = doc["created_at"].isoformat()

        return jsonify(doc), 200

    except Exception:
        logger.exception("Failed to retrieve document details")
        return jsonify({"message": "Failed to retrieve document details"}), 500


@documents_bp.route("/api/documents/<int:document_id>", methods=["DELETE"])
def delete_document(document_id):
    """Delete an uploaded document and its physical file."""
    user_id_val = request.args.get("user_id")
    if not user_id_val:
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

    try:
        with get_cursor(dictionary=True) as (cursor, conn):
            cursor.execute(
                "SELECT filename, doc_type FROM documents WHERE id = %s AND user_id = %s",
                (document_id, user_id)
            )
            doc = cursor.fetchone()

            if not doc:
                return jsonify({"message": "Document not found"}), 404

            # Delete DB record (cascades to pyq_questions)
            cursor.execute("DELETE FROM documents WHERE id = %s", (document_id,))
            conn.commit()

        # Delete physical file
        dirs = ensure_upload_directories()
        sub_dir = dirs["pyqs"] if doc["doc_type"] == "pyq" else (dirs["syllabus"] if doc["doc_type"] == "syllabus" else dirs["notes"])
        try:
            target_path = resolve_safe_filepath(sub_dir, doc["filename"])
            if os.path.exists(target_path):
                os.remove(target_path)
        except Exception as file_del_err:
            logger.warning("Could not delete physical file: %s", file_del_err)

        return jsonify({"message": "Document deleted successfully", "document_id": document_id}), 200

    except Exception:
        logger.exception("Failed to delete document")
        return jsonify({"message": "Failed to delete document"}), 500


@documents_bp.route("/api/pyq/analysis/<int:user_id>/<int:subject_id>", methods=["GET"])
def get_pyq_analysis(user_id, subject_id):
    """
    Analyze all PYQs for a subject:
    - Total questions and frequency clusters
    - Exact & semantic duplicate question groups
    - Multi-year trend distribution
    - Unit-wise and module-wise question distribution
    - High-frequency topics vs. zero-coverage unexamined topics
    - Educational disclaimer on predictive accuracy
    """
    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err}), auth_code

    try:
        with get_cursor(dictionary=True) as (cursor, conn):
            # Fetch total uploaded PYQ papers count
            cursor.execute(
                "SELECT COUNT(*) AS total_papers FROM documents WHERE subject_id = %s AND doc_type = 'pyq'",
                (subject_id,)
            )
            p_row = cursor.fetchone()
            total_papers = p_row["total_papers"] if p_row else 0

            # Fetch all questions extracted for this subject
            cursor.execute(
                """
                SELECT
                    q.id,
                    q.question_number,
                    q.question_text,
                    q.normalized_hash,
                    q.marks,
                    q.year,
                    q.unit_id,
                    u.unit_number,
                    u.unit_name,
                    q.module_id,
                    m.module_number,
                    m.module_name
                FROM pyq_questions q
                LEFT JOIN units u ON q.unit_id = u.id
                LEFT JOIN modules m ON q.module_id = m.id
                WHERE q.subject_id = %s
                ORDER BY q.id ASC
                """,
                (subject_id,)
            )
            questions = cursor.fetchall()

            # Fetch subject topics and student confidence
            cursor.execute(
                """
                SELECT id, topic_name, status, confidence_level, difficulty
                FROM topics
                WHERE subject_id = %s
                ORDER BY id ASC
                """,
                (subject_id,)
            )
            topics = cursor.fetchall()

        if not questions:
            return jsonify({
                "subject_id": subject_id,
                "total_papers": total_papers,
                "total_questions": 0,
                "unique_questions": 0,
                "duplicate_clusters": [],
                "yearly_distribution": [],
                "unit_distribution": [],
                "module_distribution": [],
                "important_topics": [],
                "zero_coverage_topics": [
                    {
                        "topic_id": t["id"],
                        "topic_name": t["topic_name"],
                        "difficulty": t.get("difficulty") or 3,
                        "confidence_level": t.get("confidence_level") or 1,
                        "status": t["status"]
                    }
                    for t in topics[:15]
                ],
                "study_recommendations": [
                    "Upload previous-year question papers (PYQs) to reveal recurring exam questions and unit distributions."
                ],
                "disclaimer": "Educational Notice: Historical question frequency highlights high-yield revision topics based on past exams, but does not guarantee future question appearances. Comprehensive syllabus preparation is strongly recommended."
            }), 200

        # Cluster duplicates (exact and semantic)
        clusters = group_duplicate_questions(questions, similarity_threshold=0.72)

        # Multi-year distribution
        year_counts = {}
        for q in questions:
            y = q.get("year")
            y_key = str(y) if y else "Unspecified"
            year_counts[y_key] = year_counts.get(y_key, 0) + 1

        yearly_distribution = [
            {"year": k, "question_count": v}
            for k, v in sorted(
                year_counts.items(),
                key=lambda x: (0 if x[0] == "Unspecified" else int(x[0])),
                reverse=True
            )
        ]

        # Unit and Module distribution
        unit_counts = {}
        unit_marks = {}
        module_counts = {}
        for q in questions:
            uname = q.get("unit_name") or "Unassigned Unit"
            unit_counts[uname] = unit_counts.get(uname, 0) + 1
            if q.get("marks"):
                unit_marks[uname] = unit_marks.get(uname, 0) + q["marks"]

            mname = q.get("module_name") or "General"
            module_counts[mname] = module_counts.get(mname, 0) + 1

        unit_distribution = [
            {
                "unit_name": k,
                "question_count": v,
                "total_marks": unit_marks.get(k, 0),
                "percentage": round((v / len(questions)) * 100, 1)
            }
            for k, v in sorted(unit_counts.items(), key=lambda x: x[1], reverse=True)
        ]

        module_distribution = [
            {
                "module_name": k,
                "question_count": v,
                "percentage": round((v / len(questions)) * 100, 1)
            }
            for k, v in sorted(module_counts.items(), key=lambda x: x[1], reverse=True)
        ]

        # Topic frequency & coverage identification
        important_topics = []
        zero_coverage_topics = []
        topic_frequency = {}
        for c in clusters:
            rep_text = c["representative_text"].lower()
            for t in topics:
                tname = t["topic_name"].lower()
                if tname in rep_text or any(w in rep_text for w in tname.split() if len(w) > 3):
                    topic_frequency[t["id"]] = topic_frequency.get(t["id"], 0) + c["count"]

        recommendations = []
        for t in topics:
            freq = topic_frequency.get(t["id"], 0)
            conf = t.get("confidence_level") or 1
            if freq >= 2:
                important_topics.append({
                    "topic_id": t["id"],
                    "topic_name": t["topic_name"],
                    "appearance_count": freq,
                    "confidence_level": conf,
                    "difficulty": t.get("difficulty") or 3,
                    "status": t["status"]
                })
                if conf <= 2:
                    recommendations.append(
                        f"CRITICAL: '{t['topic_name']}' appeared {freq} times in PYQs but your confidence is Low ({conf}/5). Prioritize this topic!"
                    )
            elif freq == 0:
                zero_coverage_topics.append({
                    "topic_id": t["id"],
                    "topic_name": t["topic_name"],
                    "difficulty": t.get("difficulty") or 3,
                    "confidence_level": conf,
                    "status": t["status"]
                })

        if not recommendations:
            recommendations.append("All high-frequency exam topics have moderate to high confidence ratings. Keep practicing PYQs.")

        important_topics.sort(key=lambda x: x["appearance_count"], reverse=True)

        return jsonify({
            "subject_id": subject_id,
            "total_papers": total_papers,
            "total_questions": len(questions),
            "unique_questions": len(clusters),
            "duplicate_clusters": clusters[:15],
            "yearly_distribution": yearly_distribution,
            "unit_distribution": unit_distribution,
            "module_distribution": module_distribution,
            "important_topics": important_topics[:15],
            "zero_coverage_topics": zero_coverage_topics[:15],
            "study_recommendations": recommendations,
            "disclaimer": "Educational Notice: Historical question frequency analysis is derived from uploaded past examination papers. Past frequency highlights high-yield revision topics, but does not guarantee future question appearances. Comprehensive syllabus coverage is strongly recommended."
        }), 200

    except Exception:
        logger.exception("Failed to generate PYQ analysis")
        return jsonify({"message": "Failed to generate PYQ analysis"}), 500


@documents_bp.route("/api/pyq/answer", methods=["POST"])
@rate_limit(max_requests=Config.RATE_LIMIT_AI_MAX, window_seconds=Config.RATE_LIMIT_AI_WINDOW)
def get_notes_grounded_answer():
    """
    Generate an answer grounded strictly in the student's uploaded notes.
    Prevents hallucination by citing verified notes excerpts.
    """
    data = request.get_json(silent=True) or {}
    user_id = data.get("user_id")
    subject_id = data.get("subject_id")
    question_text = data.get("question_text")

    if not user_id or not subject_id or not question_text:
        return jsonify({"message": "user_id, subject_id, and question_text are required"}), 400

    try:
        user_id = int(user_id)
        subject_id = int(subject_id)
    except (ValueError, TypeError):
        return jsonify({"message": "user_id and subject_id must be integers"}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err}), auth_code

    res, code = generate_grounded_answer(user_id, subject_id, question_text)
    return jsonify(res), code
