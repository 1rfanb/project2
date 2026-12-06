"""Routes for Automatic Mock Test Generator & Evaluation."""
import logging
from flask import Blueprint, request, jsonify, g
from middleware.auth import require_auth
from services import mock_test_service

logger = logging.getLogger(__name__)
mock_tests_bp = Blueprint("mock_tests_bp", __name__)


@mock_tests_bp.route("/api/mock-tests/generate", methods=["POST"])
@require_auth
def generate_test():
    """Generate a mock test from PYQs and curriculum topics."""
    user_id = g.current_user["user_id"]
    data = request.get_json(silent=True) or {}

    subject_id = data.get("subject_id")
    if not subject_id:
        return jsonify({"message": "subject_id is required"}), 400

    title = data.get("title")
    duration = data.get("duration_minutes", 30)
    questions = data.get("total_questions", 10)
    difficulty = data.get("difficulty", "mixed")
    negative_marking = data.get("negative_marking", 0.0)

    try:
        res, err = mock_test_service.generate_mock_test(
            user_id=user_id,
            subject_id=subject_id,
            title=title,
            duration_minutes=duration,
            total_questions=questions,
            difficulty=difficulty,
            negative_marking=negative_marking
        )
        if err:
            return jsonify({"message": err}), 400
        return jsonify({"success": True, "data": res}), 201
    except Exception as e:
        logger.exception("Failed to generate mock test")
        return jsonify({"message": "Failed to generate mock test", "error": str(e)}), 500


@mock_tests_bp.route("/api/mock-tests/list/<int:user_id>", methods=["GET"])
@require_auth
def list_mock_tests(user_id):
    """List mock tests for user."""
    if g.current_user["user_id"] != user_id and g.current_user.get("role") != "admin":
        return jsonify({"message": "Access denied"}), 403

    try:
        tests = mock_test_service.get_user_mock_tests_list(user_id)
        return jsonify({"success": True, "mock_tests": tests}), 200
    except Exception as e:
        logger.exception("Failed to list mock tests")
        return jsonify({"message": "Failed to list mock tests", "error": str(e)}), 500


@mock_tests_bp.route("/api/mock-tests/<int:test_id>/start", methods=["POST"])
@require_auth
def start_test(test_id):
    """Start mock exam attempt (answers stripped to prevent cheating)."""
    user_id = g.current_user["user_id"]
    try:
        res, err = mock_test_service.start_mock_test_attempt(user_id, test_id)
        if err:
            return jsonify({"message": err}), 404
        return jsonify({"success": True, "data": res}), 200
    except Exception as e:
        logger.exception("Failed to start mock test")
        return jsonify({"message": "Failed to start mock test", "error": str(e)}), 500


@mock_tests_bp.route("/api/mock-tests/attempts/<int:attempt_id>/answer", methods=["POST"])
@require_auth
def save_answer(attempt_id):
    """Save answer to question in active attempt."""
    user_id = g.current_user["user_id"]
    data = request.get_json(silent=True) or {}

    question_id = data.get("question_id")
    selected_option = data.get("selected_option")
    is_review = data.get("is_marked_for_review", False)
    time_spent = data.get("time_spent_seconds", 0)

    if not question_id:
        return jsonify({"message": "question_id is required"}), 400

    try:
        res, err = mock_test_service.save_test_answer(
            user_id=user_id,
            attempt_id=attempt_id,
            question_id=question_id,
            selected_option=selected_option,
            is_marked_for_review=is_review,
            time_spent=time_spent
        )
        if err:
            return jsonify({"message": err}), 400
        return jsonify({"success": True, "data": res}), 200
    except Exception as e:
        logger.exception("Failed to save answer")
        return jsonify({"message": "Failed to save answer", "error": str(e)}), 500


@mock_tests_bp.route("/api/mock-tests/attempts/<int:attempt_id>/submit", methods=["POST"])
@require_auth
def submit_test(attempt_id):
    """Grade attempt, calculate negative marking, and award points."""
    user_id = g.current_user["user_id"]
    try:
        res, err = mock_test_service.finalize_test_attempt(user_id, attempt_id)
        if err:
            return jsonify({"message": err}), 400
        return jsonify({"success": True, "data": res}), 200
    except Exception as e:
        logger.exception("Failed to submit test")
        return jsonify({"message": "Failed to submit test", "error": str(e)}), 500


@mock_tests_bp.route("/api/mock-tests/attempts/<int:attempt_id>/review", methods=["GET"])
@require_auth
def review_test(attempt_id):
    """View full attempt explanations and review."""
    user_id = g.current_user["user_id"]
    try:
        res, err = mock_test_service.get_attempt_detailed_review(user_id, attempt_id)
        if err:
            return jsonify({"message": err}), 404
        return jsonify({"success": True, "data": res}), 200
    except Exception as e:
        logger.exception("Failed to fetch test review")
        return jsonify({"message": "Failed to fetch test review", "error": str(e)}), 500
