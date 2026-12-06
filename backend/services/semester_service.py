"""
Semester Planner Service.
Business logic for semester curriculum progress overview and automatic semester study plan generation.
"""
import json
import logging
from datetime import date
from database.connection import get_cursor

logger = logging.getLogger(__name__)


def get_semester_overview_service(user_id, semester_id):
    """Retrieve curriculum overview, progress percentages, and upcoming exams for a semester."""
    if user_id <= 0 or semester_id <= 0:
        return {"message": "user_id and semester_id must be positive"}, 400

    with get_cursor(dictionary=True) as (cursor, conn):
        cursor.execute(
            "SELECT id, semester_number, academic_year FROM semesters WHERE id = %s AND user_id = %s",
            (semester_id, user_id),
        )
        semester = cursor.fetchone()

        if semester is None:
            return {"message": "Semester not found for this user"}, 404

        cursor.execute(
            """
            SELECT
                s.id AS subject_id,
                s.name AS subject_name,
                s.difficulty,
                COUNT(t.id) AS total_topics,
                COALESCE(SUM(CASE WHEN t.status = 'completed' THEN 1 ELSE 0 END), 0) AS completed_topics,
                COALESCE(SUM(CASE WHEN t.status = 'learning' THEN 1 ELSE 0 END), 0) AS learning_topics,
                COALESCE(SUM(CASE WHEN t.status = 'pending' THEN 1 ELSE 0 END), 0) AS pending_topics
            FROM subjects s
            LEFT JOIN topics t ON t.subject_id = s.id
            WHERE s.user_id = %s AND s.semester_id = %s
            GROUP BY s.id, s.name, s.difficulty
            ORDER BY s.name ASC, s.id ASC
            """,
            (user_id, semester_id),
        )
        subjects = cursor.fetchall()

        subject_ids = []
        for subject in subjects:
            subject_ids.append(subject["subject_id"])
            total = int(subject["total_topics"])
            completed = int(subject["completed_topics"])
            subject["completion_percentage"] = round((completed / total) * 100, 2) if total > 0 else 0.0
            subject["total_topics"] = total
            subject["completed_topics"] = completed
            subject["learning_topics"] = int(subject["learning_topics"])
            subject["pending_topics"] = int(subject["pending_topics"])
            subject["upcoming_exams"] = []

        if subject_ids:
            placeholders = ", ".join(["%s"] * len(subject_ids))
            query = f"""
                SELECT id AS exam_id, subject_id, exam_date, exam_time, exam_type
                FROM exams
                WHERE user_id = %s AND subject_id IN ({placeholders}) AND exam_date >= CURDATE()
                ORDER BY exam_date ASC, exam_time ASC
            """
            cursor.execute(query, (user_id, *subject_ids))
            exams = cursor.fetchall()

            subjects_by_id = {subject["subject_id"]: subject for subject in subjects}
            for exam in exams:
                exam["exam_date"] = exam["exam_date"].isoformat()
                if exam["exam_time"] is not None:
                    exam["exam_time"] = str(exam["exam_time"])
                subjects_by_id[exam["subject_id"]]["upcoming_exams"].append(exam)

    total_topics = sum(subject["total_topics"] for subject in subjects)
    completed_topics = sum(subject["completed_topics"] for subject in subjects)
    overall_percentage = round((completed_topics / total_topics) * 100, 2) if total_topics > 0 else 0.0

    return {
        "message": "Semester overview retrieved successfully",
        "user_id": user_id,
        "semester": {
            "semester_id": semester["id"],
            "semester_number": semester["semester_number"],
            "academic_year": semester["academic_year"],
        },
        "summary": {
            "total_subjects": len(subjects),
            "total_topics": total_topics,
            "completed_topics": completed_topics,
            "completion_percentage": overall_percentage,
        },
        "subjects": subjects,
    }, 200


def create_automatic_semester_study_plan_service(data):
    """
    Generate automatic semester study plan with topic weights, subject allocations,
    session timetables, and history persistence.
    """
    if not isinstance(data, dict):
        return {"error": "Request body must be a JSON object"}, 400

    user_id = data.get("user_id")
    semester_id = data.get("semester_id")
    daily_study_minutes = data.get("daily_study_minutes", 180)
    break_minutes = data.get("break_minutes", 10)

    if not isinstance(user_id, int) or isinstance(user_id, bool) or user_id <= 0:
        return {"error": "user_id must be a positive integer"}, 400

    if not isinstance(semester_id, int) or isinstance(semester_id, bool) or semester_id <= 0:
        return {"error": "semester_id must be a positive integer"}, 400

    if not isinstance(daily_study_minutes, int) or isinstance(daily_study_minutes, bool) or not 1 <= daily_study_minutes <= 1440:
        return {"error": "daily_study_minutes must be between 1 and 1440"}, 400

    if not isinstance(break_minutes, int) or isinstance(break_minutes, bool) or not 0 <= break_minutes <= 60:
        return {"error": "break_minutes must be between 0 and 60"}, 400

    with get_cursor(dictionary=True) as (cursor, conn):
        cursor.execute(
            "SELECT id, semester_number, academic_year FROM semesters WHERE id = %s AND user_id = %s",
            (semester_id, user_id),
        )
        semester = cursor.fetchone()
        if not semester:
            return {"error": "Semester not found or does not belong to this user"}, 404

        cursor.execute(
            """
            SELECT
                t.id AS topic_id,
                t.topic_name,
                t.subject_id,
                s.name AS subject_name,
                s.difficulty AS subject_difficulty,
                t.difficulty,
                t.status,
                t.confidence_level,
                t.topic_number,
                u.unit_number,
                m.module_number
            FROM topics t
            JOIN subjects s ON s.id = t.subject_id
            LEFT JOIN units u ON u.id = t.unit_id
            LEFT JOIN modules m ON m.id = u.module_id
            WHERE s.semester_id = %s AND s.user_id = %s AND t.status != 'completed'
            ORDER BY
                s.id,
                (m.module_number IS NULL), m.module_number,
                (u.unit_number IS NULL), u.unit_number,
                (t.topic_number IS NULL), t.topic_number,
                t.id
            """,
            (semester_id, user_id),
        )
        topics = cursor.fetchall()

        if not topics:
            return {
                "message": "No unfinished topics available in this semester",
                "user_id": user_id,
                "semester_id": semester_id,
                "daily_study_minutes": daily_study_minutes,
                "daily_study_plan": [],
                "sessions": [],
                "subject_summary": [],
                "summary": {
                    "total_allocated_minutes": 0,
                    "unallocated_study_minutes": daily_study_minutes,
                    "total_sessions": 0,
                    "total_break_minutes": 0,
                    "total_schedule_minutes": 0,
                },
            }, 200

        cursor.execute(
            """
            SELECT e.subject_id, MIN(e.exam_date) AS next_exam_date
            FROM exams e
            JOIN subjects s ON s.id = e.subject_id
            WHERE e.user_id = %s AND s.user_id = %s AND s.semester_id = %s AND e.exam_date >= CURDATE()
            GROUP BY e.subject_id
            """,
            (user_id, user_id, semester_id),
        )
        exam_rows = cursor.fetchall()
        days_to_exam = {}
        for exam in exam_rows:
            exam_date = exam["next_exam_date"]
            if exam_date:
                if hasattr(exam_date, "date"):
                    exam_date = exam_date.date()
                days_to_exam[exam["subject_id"]] = (exam_date - date.today()).days

        # Topic weights
        topic_weights = []
        subject_topic_indexes = {}
        for index, topic in enumerate(topics):
            subj_id = topic["subject_id"]
            subject_topic_indexes.setdefault(subj_id, []).append(index)

            diff = max(1, min(int(topic.get("difficulty") or 3), 5))
            conf = topic.get("confidence_level")
            stat = topic.get("status")

            weight = 1.0 + (diff * 0.30)
            if conf is None:
                weight *= 1.15
            elif conf <= 2:
                weight *= 1.50
            elif conf == 3:
                weight *= 1.25
            else:
                weight *= 0.90

            if stat == "learning":
                weight *= 1.15

            if len(subject_topic_indexes[subj_id]) == 1:
                weight *= 1.25

            topic_weights.append(weight)

        # Subject weights
        subject_weights = {}
        for subj_id, indexes in subject_topic_indexes.items():
            avg_topic_weight = sum(topic_weights[i] for i in indexes) / len(indexes)
            days = days_to_exam.get(subj_id)
            urgency_multiplier = 1.00
            if days is not None:
                if days <= 3:
                    urgency_multiplier = 2.50
                elif days <= 7:
                    urgency_multiplier = 2.00
                elif days <= 14:
                    urgency_multiplier = 1.70
                elif days <= 30:
                    urgency_multiplier = 1.40
                elif days <= 60:
                    urgency_multiplier = 1.15

            subject_weights[subj_id] = avg_topic_weight * urgency_multiplier

        # Proportional allocation
        total_subject_weight = sum(subject_weights.values())
        exact_subject_allocations = {
            subj_id: (weight / total_subject_weight) * daily_study_minutes
            for subj_id, weight in subject_weights.items()
        }
        subject_allocations = {
            subj_id: int(minutes)
            for subj_id, minutes in exact_subject_allocations.items()
        }

        remaining_minutes = daily_study_minutes - sum(subject_allocations.values())
        subject_remainders = sorted(
            subject_allocations.keys(),
            key=lambda sid: exact_subject_allocations[sid] - subject_allocations[sid],
            reverse=True,
        )
        for sid in subject_remainders[:remaining_minutes]:
            subject_allocations[sid] += 1

        # Topic allocations
        allocated_minutes = [0] * len(topics)
        for subj_id, indexes in subject_topic_indexes.items():
            mins_for_subj = subject_allocations[subj_id]
            subj_weight_total = sum(topic_weights[i] for i in indexes)
            exact_topic_allocations = {
                i: (topic_weights[i] / subj_weight_total) * mins_for_subj
                for i in indexes
            }
            for i in indexes:
                allocated_minutes[i] = int(exact_topic_allocations[i])

            topic_rem = mins_for_subj - sum(allocated_minutes[i] for i in indexes)
            topic_remainders = sorted(
                indexes,
                key=lambda i: exact_topic_allocations[i] - allocated_minutes[i],
                reverse=True,
            )
            for i in topic_remainders[:topic_rem]:
                allocated_minutes[i] += 1

        # Build daily study plan
        daily_study_plan = []
        for index, topic in enumerate(topics):
            topic_subject_id = topic["subject_id"]
            confidence = topic.get("confidence_level")
            if confidence is None:
                confidence_label = "Unknown"
                suggestion = "Rate confidence from 1 to 5 to personalize recommendations"
            elif confidence <= 2:
                confidence_label = "Low"
                suggestion = "High priority: focus on revision and core concepts"
            elif confidence == 3:
                confidence_label = "Moderate"
                suggestion = "Medium priority: practice problems and key formulas"
            else:
                confidence_label = "High"
                suggestion = "Quick review: solve selected advanced questions"

            daily_study_plan.append({
                "topic_id": topic["topic_id"],
                "topic_name": topic["topic_name"],
                "subject_id": topic_subject_id,
                "subject_name": topic["subject_name"],
                "difficulty": topic.get("difficulty"),
                "status": topic.get("status"),
                "confidence_level": confidence,
                "confidence_label": confidence_label,
                "module_number": topic.get("module_number"),
                "unit_number": topic.get("unit_number"),
                "topic_number": topic.get("topic_number"),
                "weight": round(topic_weights[index], 2),
                "subject_weight": round(subject_weights[topic_subject_id], 2),
                "days_to_exam": days_to_exam.get(topic_subject_id),
                "allocated_study_minutes": allocated_minutes[index],
                "study_suggestion": suggestion,
            })

        # Sessions up to 50 min
        sessions = []
        session_number = 1
        max_session_minutes = 50

        for topic_plan in daily_study_plan:
            minutes_left = topic_plan["allocated_study_minutes"]
            if minutes_left <= 0:
                continue

            session_count = (minutes_left + max_session_minutes - 1) // max_session_minutes
            base_session_minutes = minutes_left // session_count
            extra_minutes = minutes_left % session_count

            topic_sessions = [
                base_session_minutes + (1 if i < extra_minutes else 0)
                for i in range(session_count)
            ]

            for s_minutes in topic_sessions:
                sessions.append({
                    "session_number": session_number,
                    "topic_id": topic_plan["topic_id"],
                    "topic_name": topic_plan["topic_name"],
                    "subject_id": topic_plan["subject_id"],
                    "subject_name": topic_plan["subject_name"],
                    "study_minutes": s_minutes,
                    "break_after_minutes": 0,
                })
                session_number += 1

        for idx in range(len(sessions) - 1):
            sessions[idx]["break_after_minutes"] = break_minutes

        # Subject summary
        subject_summary = []
        for subj_id, indexes in subject_topic_indexes.items():
            subject_topics = [daily_study_plan[i] for i in indexes]
            subject_summary.append({
                "subject_id": subj_id,
                "subject_name": topics[indexes[0]]["subject_name"],
                "days_to_exam": days_to_exam.get(subj_id),
                "subject_weight": round(subject_weights[subj_id], 2),
                "allocated_study_minutes": sum(item["allocated_study_minutes"] for item in subject_topics),
                "unfinished_topics": len(subject_topics),
            })

        total_allocated_minutes = sum(allocated_minutes)
        unallocated_study_minutes = daily_study_minutes - total_allocated_minutes
        total_break_minutes = sum(session["break_after_minutes"] for session in sessions)
        total_schedule_minutes = total_allocated_minutes + total_break_minutes

        summary = {
            "daily_study_limit_minutes": daily_study_minutes,
            "total_allocated_minutes": total_allocated_minutes,
            "unallocated_study_minutes": unallocated_study_minutes,
            "total_sessions": len(sessions),
            "total_break_minutes": total_break_minutes,
            "total_schedule_minutes": total_schedule_minutes,
        }

        plan_data = {
            "semester_id": semester_id,
            "semester_number": semester["semester_number"],
            "academic_year": semester["academic_year"],
            "daily_study_plan": daily_study_plan,
            "sessions": sessions,
            "subject_summary": subject_summary,
            "summary": summary,
        }

        # Save to history with automatic transaction commit
        cursor.execute(
            """
            INSERT INTO study_plan_history (
                user_id,
                plan_date,
                daily_study_limit_minutes,
                total_study_minutes,
                total_break_minutes,
                total_schedule_minutes,
                plan_data
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (
                user_id,
                date.today(),
                daily_study_minutes,
                total_allocated_minutes,
                total_break_minutes,
                total_schedule_minutes,
                json.dumps(plan_data, default=str),
            ),
        )
        history_id = cursor.lastrowid
        conn.commit()

    return {
        "message": "Automatic semester study plan generated successfully",
        "history_id": history_id,
        "user_id": user_id,
        "semester_id": semester_id,
        "semester_number": semester["semester_number"],
        "academic_year": semester["academic_year"],
        "daily_study_minutes": daily_study_minutes,
        "break_minutes_per_session": break_minutes,
        "daily_study_plan": daily_study_plan,
        "sessions": sessions,
        "subject_summary": subject_summary,
        "summary": summary,
    }, 200
