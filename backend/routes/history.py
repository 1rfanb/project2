"""Study plan history routes for Intelligent Exam Planner."""
import json
import math
import logging
from flask import Blueprint, request, jsonify

from database.connection import get_cursor
from middleware.auth import verify_request_authorization

logger = logging.getLogger(__name__)
history_bp = Blueprint("history_bp", __name__)


@history_bp.route("/api/study-plan-history/<int:user_id>", methods=["GET"])
def get_study_plan_history(user_id):
    """
    Retrieve study plan history records for a user.
    Supports optional pagination via ?page=1&limit=20 while preserving existing full response when omitted.
    """
    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err}), auth_code

    page_param = request.args.get("page")
    limit_param = request.args.get("limit")

    try:
        with get_cursor(dictionary=True) as (cursor, connection):
            # Check pagination
            if page_param is not None:
                try:
                    page = max(1, int(page_param))
                    limit = max(1, min(100, int(limit_param or 20)))
                except (ValueError, TypeError):
                    return jsonify({"message": "Invalid page or limit parameters"}), 400

                cursor.execute(
                    "SELECT COUNT(1) AS cnt FROM study_plan_history WHERE user_id = %s",
                    (user_id,)
                )
                total_cnt = cursor.fetchone()["cnt"]
                offset = (page - 1) * limit

                cursor.execute(
                    """
                    SELECT
                        history_id,
                        user_id,
                        plan_date,
                        daily_study_limit_minutes,
                        total_study_minutes,
                        total_break_minutes,
                        total_schedule_minutes,
                        plan_data,
                        created_at
                    FROM study_plan_history
                    WHERE user_id = %s
                    ORDER BY created_at DESC
                    LIMIT %s OFFSET %s
                    """,
                    (user_id, limit, offset)
                )
                history_records = cursor.fetchall()
            else:
                cursor.execute(
                    """
                    SELECT
                        history_id,
                        user_id,
                        plan_date,
                        daily_study_limit_minutes,
                        total_study_minutes,
                        total_break_minutes,
                        total_schedule_minutes,
                        plan_data,
                        created_at
                    FROM study_plan_history
                    WHERE user_id = %s
                    ORDER BY created_at DESC
                    """,
                    (user_id,)
                )
                history_records = cursor.fetchall()
                total_cnt = len(history_records)

        for record in history_records:
            if record.get("plan_data") is not None:
                if isinstance(record["plan_data"], str):
                    try:
                        record["plan_data"] = json.loads(record["plan_data"])
                    except Exception:
                        pass

            if record.get("plan_date") is not None:
                record["plan_date"] = record["plan_date"].isoformat()

            if record.get("created_at") is not None:
                record["created_at"] = record["created_at"].isoformat()

        response = {
            "user_id": user_id,
            "total_records": total_cnt,
            "history": history_records
        }

        if page_param is not None:
            response["page"] = page
            response["limit"] = limit
            response["total_pages"] = math.ceil(total_cnt / limit) if total_cnt > 0 else 0

        return jsonify(response), 200

    except Exception:
        logger.exception("Failed to retrieve study plan history")
        return jsonify({
            "message": "Failed to retrieve study plan history"
        }), 500


@history_bp.route(
    "/api/study-plan-history/details/<int:history_id>",
    methods=["GET"]
)
def get_study_plan_history_details(history_id):
    """Retrieve details for a single study plan history item with user authorization."""
    try:
        user_id_value = request.args.get("user_id")

        if user_id_value is None:
            return jsonify({
                "message": "user_id is required"
            }), 400

        try:
            user_id = int(user_id_value)
        except (ValueError, TypeError):
            return jsonify({
                "message": "user_id must be a positive integer"
            }), 400

        if user_id <= 0:
            return jsonify({
                "message": "user_id must be a positive integer"
            }), 400

        auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
        if not auth_ok:
            return jsonify({"message": auth_err}), auth_code

        with get_cursor(dictionary=True) as (cursor, connection):
            cursor.execute(
                """
                SELECT
                    history_id,
                    user_id,
                    plan_date,
                    daily_study_limit_minutes,
                    total_study_minutes,
                    total_break_minutes,
                    total_schedule_minutes,
                    plan_data,
                    created_at
                FROM study_plan_history
                WHERE history_id = %s AND user_id = %s
                """,
                (history_id, user_id)
            )
            record = cursor.fetchone()

        if record is None:
            return jsonify({
                "message": "Study plan history not found"
            }), 404

        if isinstance(record["plan_data"], str):
            try:
                record["plan_data"] = json.loads(record["plan_data"])
            except Exception:
                pass

        if record["plan_date"] is not None:
            record["plan_date"] = record["plan_date"].isoformat()

        if record["created_at"] is not None:
            record["created_at"] = record["created_at"].isoformat()

        return jsonify(record), 200

    except Exception:
        logger.exception("Failed to retrieve study plan history details")
        return jsonify({
            "message": "Failed to retrieve study plan details"
        }), 500
