"""
Study Planner Service.
Business logic for study priorities, daily study plans, custom duration allocations,
topic recommendations, and history persistence.
"""
import json
import logging
from datetime import date, timedelta
from database.connection import get_cursor

logger = logging.getLogger(__name__)


def get_study_priority_overview(user_id):
    """Calculate basic topic progress overview for user's subjects."""
    query = """
        SELECT
            s.id AS subject_id,
            s.name AS subject_name,
            s.difficulty,
            COUNT(t.id) AS total_topics,
            COALESCE(SUM(CASE WHEN t.status = 'completed' THEN 1 ELSE 0 END), 0) AS completed_topics,
            COALESCE(SUM(CASE WHEN t.status != 'completed' THEN 1 ELSE 0 END), 0) AS remaining_topics
        FROM subjects s
        LEFT JOIN topics t ON s.id = t.subject_id
        WHERE s.user_id = %s
        GROUP BY s.id, s.name, s.difficulty
    """
    with get_cursor(dictionary=True) as (cursor, conn):
        cursor.execute(query, (user_id,))
        subjects = cursor.fetchall()

    for subject in subjects:
        total = int(subject["total_topics"])
        completed = int(subject["completed_topics"])
        subject["progress_percentage"] = round((completed / total) * 100, 2) if total > 0 else 0

    return {"subjects": subjects}, 200


def compute_study_priorities(user_id):
    """
    Calculate intelligent priority scores for all subjects.
    Formula: (urgency_points * 2) + difficulty + min(remaining_topics, 5)
    """
    query = """
        SELECT
            s.id AS subject_id,
            s.name AS subject_name,
            s.difficulty,
            t.total_topics,
            t.completed_topics,
            e.exam_date
        FROM subjects s
        LEFT JOIN (
            SELECT
                subject_id,
                COUNT(*) AS total_topics,
                SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) AS completed_topics
            FROM topics
            GROUP BY subject_id
        ) t ON s.id = t.subject_id
        LEFT JOIN (
            SELECT
                subject_id,
                MIN(exam_date) AS exam_date
            FROM exams
            WHERE user_id = %s
            GROUP BY subject_id
        ) e ON s.id = e.subject_id
        WHERE s.user_id = %s
    """
    with get_cursor(dictionary=True) as (cursor, conn):
        cursor.execute(query, (user_id, user_id))
        subjects = cursor.fetchall()

    today = date.today()
    results = []

    for subject in subjects:
        total = int(subject["total_topics"] or 0)
        completed = int(subject["completed_topics"] or 0)
        remaining = total - completed
        difficulty = int(subject["difficulty"])
        exam_date = subject["exam_date"]

        days_remaining = (exam_date - today).days if exam_date is not None else None

        if days_remaining is None or days_remaining < 0:
            urgency_points = 0
        elif days_remaining <= 1:
            urgency_points = 10
        elif days_remaining <= 3:
            urgency_points = 8
        elif days_remaining <= 7:
            urgency_points = 6
        elif days_remaining <= 14:
            urgency_points = 4
        elif days_remaining <= 30:
            urgency_points = 2
        else:
            urgency_points = 1

        priority_score = (urgency_points * 2) + difficulty + min(remaining, 5)

        if priority_score >= 15:
            priority = "High"
        elif priority_score >= 8:
            priority = "Medium"
        else:
            priority = "Low"

        results.append({
            "subject_id": subject["subject_id"],
            "subject_name": subject["subject_name"],
            "difficulty": difficulty,
            "total_topics": total,
            "completed_topics": completed,
            "remaining_topics": remaining,
            "days_remaining": days_remaining,
            "urgency_points": urgency_points,
            "priority_score": priority_score,
            "priority": priority,
        })

    results.sort(key=lambda item: item["priority_score"], reverse=True)
    return {"study_priorities": results}, 200


def get_study_progress_service(user_id):
    """Retrieve detailed subject-by-subject topic completion progress."""
    query = """
        SELECT
            s.id AS subject_id,
            s.name AS subject_name,
            COUNT(t.id) AS total_topics,
            COALESCE(SUM(CASE WHEN t.status = 'completed' THEN 1 ELSE 0 END), 0) AS completed_topics,
            COALESCE(SUM(CASE WHEN t.status = 'learning' THEN 1 ELSE 0 END), 0) AS learning_topics,
            COALESCE(SUM(CASE WHEN t.status = 'pending' THEN 1 ELSE 0 END), 0) AS pending_topics
        FROM subjects s
        LEFT JOIN topics t ON s.id = t.subject_id
        WHERE s.user_id = %s
        GROUP BY s.id, s.name
        ORDER BY s.id ASC
    """
    with get_cursor(dictionary=True) as (cursor, conn):
        cursor.execute(query, (user_id,))
        progress_data = cursor.fetchall()

    for item in progress_data:
        total = int(item["total_topics"])
        completed = int(item["completed_topics"])
        item["progress_percentage"] = round((completed / total) * 100, 2) if total > 0 else 0

    return {"user_id": user_id, "study_progress": progress_data}, 200


def get_daily_study_plan_service(user_id):
    """Generate default 180-minute automatic daily study plan with up to 50-minute sessions."""
    study_minutes = 180
    break_minutes = 10
    session_length = 50
    today = date.today()

    query = """
        SELECT
            s.id AS subject_id,
            s.name AS subject_name,
            s.difficulty,
            (SELECT COUNT(*) FROM topics t WHERE t.subject_id = s.id) AS total_topics,
            (SELECT COUNT(*) FROM topics t WHERE t.subject_id = s.id AND t.status = 'completed') AS completed_topics,
            (SELECT MIN(e.exam_date) FROM exams e WHERE e.subject_id = s.id AND e.user_id = s.user_id AND e.exam_date >= %s) AS next_exam_date
        FROM subjects s
        WHERE s.user_id = %s
    """
    with get_cursor(dictionary=True) as (cursor, conn):
        cursor.execute(query, (today, user_id))
        subjects = cursor.fetchall()

        plan = []
        for subject in subjects:
            subject_id = int(subject["subject_id"])
            total = int(subject["total_topics"] or 0)
            completed = int(subject["completed_topics"] or 0)
            difficulty = int(subject["difficulty"] or 3)
            remaining = total - completed

            if remaining <= 0:
                continue

            topic_query = """
                SELECT id, topic_name, difficulty
                FROM topics
                WHERE subject_id = %s AND status = 'pending'
                ORDER BY difficulty DESC, id ASC
            """
            cursor.execute(topic_query, (subject_id,))
            pending_topics = cursor.fetchall()
            if not pending_topics:
                continue

            exam_date = subject["next_exam_date"]
            days_remaining = (exam_date - today).days if exam_date is not None else None
            urgency = 0

            if days_remaining is not None:
                if days_remaining <= 1:
                    urgency = 10
                elif days_remaining <= 3:
                    urgency = 8
                elif days_remaining <= 7:
                    urgency = 6
                elif days_remaining <= 14:
                    urgency = 4
                elif days_remaining <= 30:
                    urgency = 2
                else:
                    urgency = 1

            score = (urgency * 2) + difficulty + min(remaining, 5)

            if score >= 15:
                priority = "High"
            elif score >= 8:
                priority = "Medium"
            else:
                priority = "Low"

            reasons = []
            if days_remaining is None:
                reasons.append("No upcoming exam scheduled")
            elif days_remaining <= 1:
                reasons.append("Exam is today or tomorrow")
            elif days_remaining <= 7:
                reasons.append("Exam is approaching soon")
            elif days_remaining <= 30:
                reasons.append("Exam is within 30 days")
            else:
                reasons.append("Exam is more than 30 days away")

            reasons.append(f"{remaining} unfinished topic(s)")
            if difficulty >= 4:
                reasons.append("High subject difficulty")

            plan.append({
                "subject_id": subject_id,
                "subject_name": subject["subject_name"],
                "difficulty": difficulty,
                "total_topics": total,
                "completed_topics": completed,
                "remaining_topics": remaining,
                "next_exam_date": exam_date.isoformat() if exam_date else None,
                "days_remaining": days_remaining,
                "urgency_points": urgency,
                "priority_score": score,
                "priority": priority,
                "recommendation": "; ".join(reasons),
                "_pending_topics": pending_topics,
            })

    plan.sort(key=lambda item: item["priority_score"], reverse=True)

    if plan:
        total_score = sum(item["priority_score"] for item in plan)
        allocations = [
            int(item["priority_score"] / total_score * study_minutes)
            for item in plan
        ]
        allocations[0] += study_minutes - sum(allocations)

        for index, item in enumerate(plan):
            item["allocated_study_minutes"] = allocations[index]
            remaining_minutes = allocations[index]
            sessions = []
            session_number = 0
            topics = item["_pending_topics"]

            while remaining_minutes > 0:
                minutes = min(session_length, remaining_minutes)
                topic = topics[session_number % len(topics)]
                sessions.append({
                    "session_number": session_number + 1,
                    "topic_id": int(topic["id"]),
                    "topic_name": topic["topic_name"],
                    "topic_difficulty": int(topic["difficulty"] or 3),
                    "study_minutes": minutes,
                    "break_after_minutes": break_minutes if remaining_minutes > minutes else 0,
                })
                remaining_minutes -= minutes
                session_number += 1

            item["sessions"] = sessions

    total_sessions = sum(len(item.get("sessions", [])) for item in plan)
    total_allocated = sum(item.get("allocated_study_minutes", 0) for item in plan)
    total_breaks = sum(
        session["break_after_minutes"]
        for item in plan
        for session in item.get("sessions", [])
    )

    for item in plan:
        item.pop("_pending_topics", None)

    return {
        "user_id": user_id,
        "daily_study_plan": plan,
        "summary": {
            "available_study_minutes": study_minutes,
            "total_allocated_study_minutes": total_allocated,
            "break_minutes_per_session": break_minutes,
            "session_length_minutes": session_length,
            "total_sessions": total_sessions,
            "total_break_minutes": total_breaks,
            "total_schedule_minutes": total_allocated + total_breaks,
            "subjects_recommended": len(plan),
        },
    }, 200


def build_custom_daily_plan_service(data):
    """
    Build custom daily plan with user-configured minutes, breaks, and topic allocations.
    Returns (response_dict, status_code).
    """
    if not isinstance(data, dict):
        return {"message": "Please send valid JSON data"}, 400

    user_id = data.get("user_id")
    daily_minutes = data.get("daily_study_minutes", 180)
    break_minutes = data.get("break_minutes", 10)
    subjects = data.get("subjects")

    if not isinstance(user_id, int) or isinstance(user_id, bool) or user_id <= 0:
        return {"message": "Valid user_id is required"}, 400

    if not isinstance(daily_minutes, int) or isinstance(daily_minutes, bool) or not 1 <= daily_minutes <= 1440:
        return {"message": "daily_study_minutes must be between 1 and 1440"}, 400

    if not isinstance(break_minutes, int) or isinstance(break_minutes, bool) or not 0 <= break_minutes <= 60:
        return {"message": "break_minutes must be between 0 and 60"}, 400

    if not isinstance(subjects, list) or not subjects:
        # Auto-populate subjects and topics from user's active/pending curriculum if available
        with get_cursor(dictionary=True) as (cursor, conn):
            cursor.execute(
                """
                SELECT s.id AS subject_id, s.name, t.id AS topic_id, t.topic_name
                FROM subjects s
                JOIN topics t ON s.id = t.subject_id
                WHERE s.user_id = %s AND t.status IN ('pending', 'learning')
                ORDER BY s.id ASC, t.id ASC
                LIMIT 5
                """,
                (user_id,)
            )
            rows = cursor.fetchall()
            if rows:
                by_subj = {}
                for r in rows:
                    by_subj.setdefault(r["subject_id"], []).append(r["topic_id"])

                per_subj_minutes = daily_minutes // len(by_subj)
                subjects = []
                for sid, tids in by_subj.items():
                    per_topic = max(15, per_subj_minutes // len(tids))
                    subj_total = per_topic * len(tids)
                    subjects.append({
                        "subject_id": sid,
                        "allocated_minutes": subj_total,
                        "topics": [{"topic_id": tid, "allocated_minutes": per_topic} for tid in tids]
                    })

    if not isinstance(subjects, list) or not subjects:
        return {"message": "Provide at least one subject allocation or add topics to your subjects first"}, 400

    with get_cursor(dictionary=True) as (cursor, conn):
        plan = []
        seen_subject_ids = set()
        total_allocated = 0

        for subject_input in subjects:
            if not isinstance(subject_input, dict):
                return {"message": "Each subject allocation must be an object"}, 400

            subject_id = subject_input.get("subject_id")
            subject_minutes = subject_input.get("allocated_minutes")
            topic_inputs = subject_input.get("topics")

            if not isinstance(subject_id, int) or isinstance(subject_id, bool) or subject_id <= 0:
                return {"message": "Each subject needs a valid subject_id"}, 400

            if subject_id in seen_subject_ids:
                return {"message": "Duplicate subject_id is not allowed"}, 400

            seen_subject_ids.add(subject_id)

            if not isinstance(subject_minutes, int) or isinstance(subject_minutes, bool) or subject_minutes <= 0:
                return {"message": "Subject allocated_minutes must be positive"}, 400

            if not isinstance(topic_inputs, list) or not topic_inputs:
                return {"message": "Each subject needs topic allocations"}, 400

            total_allocated += subject_minutes
            if total_allocated > daily_minutes:
                return {"message": "Subject allocations exceed the daily study limit"}, 400

            cursor.execute(
                "SELECT id, name, difficulty FROM subjects WHERE id = %s AND user_id = %s",
                (subject_id, user_id),
            )
            subject_row = cursor.fetchone()
            if not subject_row:
                return {"message": "Subject not found or does not belong to this user"}, 404

            topic_ids = set()
            topic_plan = []
            topic_total = 0

            for topic_input in topic_inputs:
                if not isinstance(topic_input, dict):
                    return {"message": "Each topic allocation must be an object"}, 400

                topic_id = topic_input.get("topic_id")
                topic_minutes = topic_input.get("allocated_minutes")

                if not isinstance(topic_id, int) or isinstance(topic_id, bool) or topic_id <= 0:
                    return {"message": "Each topic needs a valid topic_id"}, 400

                if topic_id in topic_ids:
                    return {"message": "Duplicate topic_id within a subject"}, 400
                topic_ids.add(topic_id)

                if not isinstance(topic_minutes, int) or isinstance(topic_minutes, bool) or topic_minutes <= 0:
                    return {"message": "Topic allocated_minutes must be positive"}, 400

                cursor.execute(
                    """
                    SELECT id, topic_name, difficulty, confidence_level
                    FROM topics
                    WHERE id = %s AND subject_id = %s AND status = 'pending'
                    """,
                    (topic_id, subject_id),
                )
                topic_row = cursor.fetchone()
                if not topic_row:
                    return {
                        "message": "Topic not found in this subject, or topic is already completed",
                        "topic_id": topic_id,
                    }, 400

                confidence = topic_row["confidence_level"]
                if confidence is None:
                    confidence_label = "Unknown"
                    study_suggestion = "Rate your confidence to personalize study time"
                elif confidence <= 2:
                    confidence_label = "Low"
                    study_suggestion = "Prioritize revision and additional practice"
                elif confidence == 3:
                    confidence_label = "Moderate"
                    study_suggestion = "Use balanced study and practice time"
                else:
                    confidence_label = "High"
                    study_suggestion = "Focus on a quick review and practice questions"

                topic_total += topic_minutes
                topic_plan.append({
                    "topic_id": int(topic_row["id"]),
                    "topic_name": topic_row["topic_name"],
                    "topic_difficulty": int(topic_row["difficulty"] or 3),
                    "confidence_level": confidence,
                    "confidence_label": confidence_label,
                    "study_suggestion": study_suggestion,
                    "allocated_study_minutes": topic_minutes,
                })

            if topic_total != subject_minutes:
                return {
                    "message": "Topic allocations must equal subject allocation",
                    "subject_id": subject_id,
                    "subject_minutes": subject_minutes,
                    "topic_minutes_total": topic_total,
                }, 400

            plan.append({
                "subject_id": int(subject_row["id"]),
                "subject_name": subject_row["name"],
                "difficulty": int(subject_row["difficulty"] or 3),
                "allocated_study_minutes": subject_minutes,
                "topics": topic_plan,
            })

    sessions = []
    for subject in plan:
        for topic in subject["topics"]:
            remaining = topic["allocated_study_minutes"]
            while remaining > 0:
                session_minutes = min(50, remaining)
                sessions.append({
                    "session_number": len(sessions) + 1,
                    "subject_id": subject["subject_id"],
                    "subject_name": subject["subject_name"],
                    "topic_id": topic["topic_id"],
                    "topic_name": topic["topic_name"],
                    "study_minutes": session_minutes,
                    "break_after_minutes": 0,
                })
                remaining -= session_minutes

    for index in range(len(sessions) - 1):
        sessions[index]["break_after_minutes"] = break_minutes

    total_breaks = sum(session["break_after_minutes"] for session in sessions)

    return {
        "user_id": user_id,
        "daily_study_plan": plan,
        "sessions": sessions,
        "summary": {
            "daily_study_limit_minutes": daily_minutes,
            "total_allocated_study_minutes": total_allocated,
            "unallocated_study_minutes": daily_minutes - total_allocated,
            "break_minutes_per_session": break_minutes,
            "total_sessions": len(sessions),
            "total_break_minutes": total_breaks,
            "total_schedule_minutes": total_allocated + total_breaks,
        },
    }, 200


def get_study_recommendations_service(user_id):
    """
    Generate confidence-aware study recommendations.
    Returns (response_dict, status_code).
    """
    query = """
        SELECT
            s.id AS subject_id,
            s.name AS subject_name,
            s.difficulty,
            COALESCE(tp.total_topics, 0) AS total_topics,
            COALESCE(tp.completed_topics, 0) AS completed_topics,
            COALESCE(tp.pending_topics, 0) AS pending_topics,
            COALESCE(tp.learning_topics, 0) AS learning_topics,
            COALESCE(tp.low_confidence_topics, 0) AS low_confidence_topics,
            tp.average_confidence,
            ep.next_exam_date
        FROM subjects s
        LEFT JOIN (
            SELECT
                t.subject_id,
                COUNT(*) AS total_topics,
                SUM(CASE WHEN t.status = 'completed' THEN 1 ELSE 0 END) AS completed_topics,
                SUM(CASE WHEN t.status = 'pending' THEN 1 ELSE 0 END) AS pending_topics,
                SUM(CASE WHEN t.status = 'learning' THEN 1 ELSE 0 END) AS learning_topics,
                SUM(CASE WHEN t.status != 'completed' AND t.confidence_level IS NOT NULL AND t.confidence_level <= 2 THEN 1 ELSE 0 END) AS low_confidence_topics,
                AVG(CASE WHEN t.status != 'completed' AND t.confidence_level IS NOT NULL THEN t.confidence_level ELSE NULL END) AS average_confidence
            FROM topics t
            GROUP BY t.subject_id
        ) tp ON tp.subject_id = s.id
        LEFT JOIN (
            SELECT
                e.subject_id,
                e.user_id,
                MIN(e.exam_date) AS next_exam_date
            FROM exams e
            WHERE e.exam_date >= CURDATE()
            GROUP BY e.subject_id, e.user_id
        ) ep ON ep.subject_id = s.id AND ep.user_id = s.user_id
        WHERE s.user_id = %s
    """
    with get_cursor(dictionary=True) as (cursor, conn):
        cursor.execute(query, (user_id,))
        subjects = cursor.fetchall()

    recommendations = []
    today = date.today()

    for subject in subjects:
        difficulty = int(subject["difficulty"] or 3)
        total = int(subject["total_topics"] or 0)
        completed = int(subject["completed_topics"] or 0)
        pending = int(subject["pending_topics"] or 0)
        learning = int(subject["learning_topics"] or 0)
        low_confidence = int(subject["low_confidence_topics"] or 0)
        average_confidence = subject["average_confidence"]
        if average_confidence is not None:
            average_confidence = round(float(average_confidence), 2)

        exam_date = subject["next_exam_date"]
        days_to_exam = (exam_date - today).days if exam_date is not None else None
        urgency_points = 0

        if days_to_exam is not None:
            if days_to_exam <= 1:
                urgency_points = 10
            elif days_to_exam <= 3:
                urgency_points = 8
            elif days_to_exam <= 7:
                urgency_points = 6
            elif days_to_exam <= 14:
                urgency_points = 4
            elif days_to_exam <= 30:
                urgency_points = 2
            else:
                urgency_points = 1

        if total == 0:
            priority_score = 0
            priority = "Not Ready"
        elif completed == total:
            priority_score = 0
            priority = "Completed"
        else:
            priority_score = (urgency_points * 2) + difficulty + min(pending + learning, 5)
            priority_score += low_confidence * 2
            if average_confidence is not None:
                if average_confidence <= 2:
                    priority_score += 3
                elif average_confidence <= 3:
                    priority_score += 1

            if priority_score >= 15:
                priority = "High"
            elif priority_score >= 8:
                priority = "Medium"
            else:
                priority = "Low"

        reasons = []
        if days_to_exam is not None:
            if days_to_exam == 0:
                reasons.append("The exam is today")
            elif days_to_exam == 1:
                reasons.append("The exam is tomorrow")
            else:
                reasons.append(f"The exam is in {days_to_exam} days")
        else:
            reasons.append("No upcoming exam scheduled")

        if total == 0:
            reasons.append("No topics added yet")
        else:
            if pending > 0:
                topic_word = "topic" if pending == 1 else "topics"
                verb = "is" if pending == 1 else "are"
                reasons.append(f"{pending} {topic_word} {verb} pending")
            if learning > 0:
                topic_word = "topic" if learning == 1 else "topics"
                verb = "is" if learning == 1 else "are"
                reasons.append(f"{learning} {topic_word} {verb} currently being learned")
            if completed > 0:
                topic_word = "topic" if completed == 1 else "topics"
                verb = "is" if completed == 1 else "are"
                reasons.append(f"{completed} {topic_word} {verb} completed")

        if low_confidence > 0:
            topic_word = "topic" if low_confidence == 1 else "topics"
            verb = "has" if low_confidence == 1 else "have"
            need_word = "needs" if low_confidence == 1 else "need"
            reasons.append(f"{low_confidence} unfinished {topic_word} {verb} low confidence and {need_word} extra practice")

        if average_confidence is not None:
            reasons.append(f"Average confidence in unfinished topics is {average_confidence}/5")

        if difficulty >= 4:
            reasons.append("This subject has high difficulty")

        if priority == "Not Ready":
            reasons.append("Add topics to this subject before planning study sessions")
        elif priority == "Completed":
            reasons.append("All currently listed topics are completed")
        elif low_confidence > 0:
            reasons.append("Prioritize low-confidence topics for revision and practice")
        elif priority == "High":
            reasons.append("High priority: focus on this subject soon")
        elif priority == "Medium":
            reasons.append("Medium priority: schedule regular study and revision")
        else:
            reasons.append("Low priority: continue studying according to your plan")

        progress = round((completed / total) * 100, 2) if total > 0 else 0

        recommendations.append({
            "subject_id": int(subject["subject_id"]),
            "subject_name": subject["subject_name"],
            "difficulty": difficulty,
            "total_topics": total,
            "completed_topics": completed,
            "pending_topics": pending,
            "learning_topics": learning,
            "low_confidence_topics": low_confidence,
            "average_confidence": average_confidence,
            "progress_percentage": progress,
            "next_exam_date": exam_date.isoformat() if exam_date else None,
            "days_to_exam": days_to_exam,
            "urgency_points": urgency_points,
            "priority_score": priority_score,
            "priority": priority,
            "recommendation_reasons": reasons,
        })

    recommendations.sort(key=lambda item: item["priority_score"], reverse=True)
    return {"user_id": user_id, "recommendations": recommendations}, 200


def get_combined_daily_study_plan_service(data):
    """
    Generate combined daily study plan with recommendations and warnings.
    Saves to study_plan_history table and returns plan details.
    Calls business logic directly without internal test_client()!
    """
    if not isinstance(data, dict):
        return {"message": "Please send valid JSON data"}, 400

    user_id = data.get("user_id")
    if not isinstance(user_id, int) or isinstance(user_id, bool) or user_id <= 0:
        return {"message": "Valid user_id is required"}, 400

    # 1. Call custom plan service directly in Python
    plan_data, plan_status = build_custom_daily_plan_service(data)
    if plan_status != 200:
        return plan_data, plan_status

    # 2. Call recommendations service directly in Python
    rec_data, rec_status = get_study_recommendations_service(user_id)
    if rec_status != 200:
        return rec_data, rec_status

    # 3. Identify subjects that received study time
    allocated_subject_ids = {
        subject["subject_id"]
        for subject in plan_data.get("daily_study_plan", [])
        if isinstance(subject, dict) and subject.get("subject_id") is not None
    }

    # 4. Generate warnings
    warnings = []
    for recommendation in rec_data.get("recommendations", []):
        subject_id = recommendation.get("subject_id")
        subject_name = recommendation.get("subject_name")
        priority = recommendation.get("priority")

        if priority == "Not Ready":
            warnings.append({
                "subject_id": subject_id,
                "subject_name": subject_name,
                "priority": priority,
                "warning": "No topics have been added to this subject. Add topics before creating a study plan.",
            })
        elif priority in ["High", "Medium"] and subject_id not in allocated_subject_ids:
            warnings.append({
                "subject_id": subject_id,
                "subject_name": subject_name,
                "priority": priority,
                "warning": "This subject is recommended for study, but no study time has been allocated to it.",
            })

    summary = plan_data.get("summary", {})
    complete_plan = {
        "daily_study_plan": plan_data.get("daily_study_plan", []),
        "sessions": plan_data.get("sessions", []),
        "summary": summary,
        "recommendations": rec_data.get("recommendations", []),
        "warnings": warnings,
    }

    # 5. Save the complete plan in MySQL
    insert_sql = """
        INSERT INTO study_plan_history (
            user_id,
            plan_date,
            daily_study_limit_minutes,
            total_study_minutes,
            total_break_minutes,
            total_schedule_minutes,
            plan_data
        )
        VALUES (%s, CURDATE(), %s, %s, %s, %s, %s)
    """
    with get_cursor(dictionary=False, commit=True) as (cursor, conn):
        cursor.execute(
            insert_sql,
            (
                user_id,
                summary.get("daily_study_limit_minutes", 180),
                summary.get("total_allocated_study_minutes", 0),
                summary.get("total_break_minutes", 0),
                summary.get("total_schedule_minutes", 0),
                json.dumps(complete_plan),
            ),
        )
        history_id = cursor.lastrowid

    return {
        "message": "Daily study plan generated and saved successfully",
        "history_id": history_id,
        "user_id": user_id,
        "daily_study_plan": complete_plan["daily_study_plan"],
        "sessions": complete_plan["sessions"],
        "summary": summary,
        "recommendations": complete_plan["recommendations"],
        "warnings": warnings,
    }, 200


def get_topic_recommendations_service(user_id, subject_id):
    """Calculate ranked topic recommendations for a subject based on sequence, difficulty, and confidence."""
    query = """
        SELECT
            t.id AS topic_id,
            t.topic_name,
            t.topic_number,
            t.difficulty,
            t.status,
            t.confidence_level,
            u.unit_number,
            u.unit_name,
            m.module_number,
            s.user_id AS user_id,
            (
                SELECT MIN(e.exam_date)
                FROM exams e
                WHERE e.subject_id = s.id AND e.user_id = s.user_id AND e.exam_date >= CURDATE()
            ) AS next_exam_date
        FROM topics t
        JOIN subjects s ON s.id = t.subject_id
        LEFT JOIN units u ON u.id = t.unit_id
        LEFT JOIN modules m ON m.id = u.module_id
        WHERE t.subject_id = %s AND s.user_id = %s AND t.status != 'completed'
        ORDER BY
            m.module_number IS NULL, m.module_number,
            u.unit_number IS NULL, u.unit_number,
            t.topic_number IS NULL, t.topic_number,
            t.id
    """
    first_topic_query = """
        SELECT m.module_number, u.unit_number
        FROM topics t
        JOIN subjects s ON s.id = t.subject_id
        LEFT JOIN units u ON u.id = t.unit_id
        LEFT JOIN modules m ON m.id = u.module_id
        WHERE t.subject_id = %s AND s.user_id = %s AND t.status != 'completed'
        ORDER BY
            m.module_number IS NULL, m.module_number,
            u.unit_number IS NULL, u.unit_number,
            t.topic_number IS NULL, t.topic_number,
            t.id
        LIMIT 1
    """

    with get_cursor(dictionary=True) as (cursor, conn):
        cursor.execute(query, (subject_id, user_id))
        topics = cursor.fetchall()

        cursor.execute(first_topic_query, (subject_id, user_id))
        first_topic = cursor.fetchone()

    recommendations = []
    for topic in topics:
        difficulty = int(topic["difficulty"] or 3)
        status = topic["status"]
        confidence = topic["confidence_level"]
        score = 0
        reasons = []

        if status == "learning":
            score += 2
            reasons.append("Continue practicing this topic because you are currently learning it")
        elif status == "pending":
            score += 1
            reasons.append("This topic has not been started yet")

        if confidence is not None:
            confidence = int(confidence)
            if confidence <= 2:
                score += 4
                reasons.append("Low confidence: prioritize revision and practice questions")
            elif confidence == 3:
                score += 2
                reasons.append("Moderate confidence: practice more to strengthen understanding")
            else:
                score -= 2
                reasons.append("High confidence: lower revision priority; a quick review may be sufficient")
        else:
            reasons.append("Confidence is unknown. Rate your confidence from 1 to 5 to personalize this recommendation")

        if difficulty >= 5:
            score += 4
            reasons.append("Very high difficulty: prioritize focused study and additional practice")
        elif difficulty == 4:
            score += 3
            reasons.append("High difficulty: spend extra time understanding this topic")
        elif difficulty == 3:
            score += 2
            reasons.append("Moderate difficulty: practice to strengthen understanding")
        else:
            reasons.append("This topic has relatively low difficulty")

        days_to_exam = None
        urgency_points = 0
        exam_date = topic["next_exam_date"]

        if exam_date is not None:
            days_to_exam = (exam_date - date.today()).days
            if days_to_exam <= 1:
                urgency_points = 8
            elif days_to_exam <= 3:
                urgency_points = 7
            elif days_to_exam <= 7:
                urgency_points = 6
            elif days_to_exam <= 14:
                urgency_points = 4
            elif days_to_exam <= 30:
                urgency_points = 3
            elif days_to_exam <= 60:
                urgency_points = 2
            else:
                urgency_points = 1

            score += urgency_points
            reasons.append(f"Exam is in {days_to_exam} days; prioritize preparation accordingly")
        else:
            reasons.append("No upcoming exam is scheduled for this subject")

        module_number = topic["module_number"]
        unit_number = topic["unit_number"]
        if (
            first_topic is not None
            and module_number is not None
            and unit_number is not None
            and first_topic["module_number"] is not None
            and first_topic["unit_number"] is not None
        ):
            if module_number == first_topic["module_number"] and unit_number == first_topic["unit_number"]:
                score += 2
                reasons.append("Syllabus order: this topic belongs to the earliest unfinished module and unit")
        else:
            reasons.append("Syllabus order unavailable because module or unit information is missing")

        if score >= 10:
            priority = "High"
        elif score >= 6:
            priority = "Medium"
        else:
            priority = "Low"

        recommendations.append({
            "topic_id": int(topic["topic_id"]),
            "topic_name": topic["topic_name"],
            "module_number": module_number,
            "unit_number": unit_number,
            "unit_name": topic["unit_name"],
            "topic_number": topic["topic_number"],
            "difficulty": difficulty,
            "status": status,
            "confidence_level": confidence,
            "next_exam_date": exam_date.isoformat() if exam_date is not None else None,
            "days_to_exam": days_to_exam,
            "urgency_points": urgency_points,
            "recommendation_score": score,
            "priority": priority,
            "recommendation_reasons": reasons,
        })

    recommendations.sort(
        key=lambda item: (
            -item["recommendation_score"],
            item["module_number"] if item["module_number"] is not None else 999999,
            item["unit_number"] if item["unit_number"] is not None else 999999,
            item["topic_number"] if item["topic_number"] is not None else 999999,
            item["topic_id"],
        )
    )

    return {
        "user_id": user_id,
        "subject_id": subject_id,
        "total_recommendations": len(recommendations),
        "recommendations": recommendations,
    }, 200


def get_next_topic_service(user_id, subject_id):
    """Retrieve the single next recommended topic for a subject by syllabus order."""
    query = """
        SELECT
            t.id AS topic_id,
            t.topic_name,
            t.difficulty,
            t.status,
            t.confidence_level,
            m.module_number,
            u.unit_number,
            (
                SELECT MIN(e.exam_date)
                FROM exams e
                WHERE e.subject_id = s.id AND e.user_id = s.user_id AND e.exam_date >= CURDATE()
            ) AS next_exam_date
        FROM topics t
        JOIN subjects s ON s.id = t.subject_id
        LEFT JOIN units u ON u.id = t.unit_id
        LEFT JOIN modules m ON m.id = u.module_id
        WHERE t.subject_id = %s AND s.user_id = %s AND t.status != 'completed'
        ORDER BY
            CASE WHEN m.module_number IS NULL THEN 1 ELSE 0 END,
            m.module_number ASC,
            CASE WHEN u.unit_number IS NULL THEN 1 ELSE 0 END,
            u.unit_number ASC,
            CASE WHEN t.topic_number IS NULL THEN 1 ELSE 0 END,
            t.topic_number ASC,
            t.id ASC
        LIMIT 1
    """
    with get_cursor(dictionary=True) as (cursor, conn):
        cursor.execute(query, (subject_id, user_id))
        topic = cursor.fetchone()

    if topic is None:
        return {"message": "No unfinished topics found"}, 404

    exam_date = topic["next_exam_date"]
    days_to_exam = (exam_date - date.today()).days if exam_date is not None else None

    return {
        "subject_id": subject_id,
        "next_topic": {
            "topic_id": topic["topic_id"],
            "topic_name": topic["topic_name"],
            "difficulty": topic["difficulty"],
            "status": topic["status"],
            "confidence_level": topic["confidence_level"],
            "next_exam_date": topic["next_exam_date"].isoformat() if topic["next_exam_date"] is not None else None,
            "days_to_exam": days_to_exam,
            "reason": "Recommended based on syllabus order: module, unit, and topic",
        },
    }, 200


def get_weekly_study_plan_service(user_id):
    """
    Generate a realistic, balanced 7-day weekly study plan.
    Distributes daily study load (default 120-180 mins) across priority subjects,
    incorporates weak topic revision, prevents overlapping sessions, and explains prioritization.
    """
    from datetime import timedelta

    today = date.today()

    # 1. Fetch subjects, exam proximity, and topic distributions
    query = """
        SELECT
            s.id AS subject_id,
            s.name AS subject_name,
            s.difficulty,
            COUNT(t.id) AS total_topics,
            COALESCE(SUM(CASE WHEN t.status = 'completed' THEN 1 ELSE 0 END), 0) AS completed_topics,
            COALESCE(SUM(CASE WHEN t.status != 'completed' THEN 1 ELSE 0 END), 0) AS remaining_topics,
            (SELECT MIN(e.exam_date) FROM exams e WHERE e.subject_id = s.id AND e.user_id = s.user_id AND e.exam_date >= %s) AS next_exam_date
        FROM subjects s
        LEFT JOIN topics t ON s.id = t.subject_id
        WHERE s.user_id = %s
        GROUP BY s.id, s.name, s.difficulty
        HAVING remaining_topics > 0
    """
    with get_cursor(dictionary=True) as (cursor, conn):
        cursor.execute(query, (today, user_id))
        subjects = cursor.fetchall()

        if not subjects:
            return {
                "user_id": user_id,
                "weekly_plan": [],
                "message": "All topics completed or no pending topics found."
            }, 200

        # Score subjects for weekly distribution
        scored_subjects = []
        for s in subjects:
            exam_date = s["next_exam_date"]
            days_left = (exam_date - today).days if exam_date else None
            urgency = 10 if (days_left is not None and days_left <= 3) else (6 if (days_left is not None and days_left <= 7) else (3 if days_left else 1))
            weight = (urgency * 2) + int(s["difficulty"] or 3) + min(int(s["remaining_topics"]), 5)

            # Fetch pending topics for this subject
            cursor.execute(
                """
                SELECT id AS topic_id, topic_name, difficulty, confidence_level
                FROM topics
                WHERE subject_id = %s AND status != 'completed'
                ORDER BY
                    CASE WHEN confidence_level IS NOT NULL AND confidence_level <= 2 THEN 0 ELSE 1 END,
                    difficulty DESC, id ASC
                LIMIT 15
                """,
                (s["subject_id"],)
            )
            p_topics = cursor.fetchall()

            scored_subjects.append({
                "subject_id": s["subject_id"],
                "subject_name": s["subject_name"],
                "difficulty": s["difficulty"],
                "days_left": days_left,
                "weight": weight,
                "topics": p_topics
            })

    scored_subjects.sort(key=lambda x: x["weight"], reverse=True)

    # 2. Build 7-day schedule
    weekly_schedule = []
    daily_limit_minutes = 150  # 2.5 hours total (realistic study load)
    topic_pointers = {s["subject_id"]: 0 for s in scored_subjects}

    day_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

    for day_offset in range(7):
        target_date = today + timedelta(days=day_offset)
        day_name = day_names[target_date.weekday()]

        # Pick top 2 subjects for this day in round-robin priority
        selected_for_day = []
        if len(scored_subjects) == 1:
            selected_for_day = [scored_subjects[0]]
        else:
            idx1 = (day_offset * 2) % len(scored_subjects)
            idx2 = (day_offset * 2 + 1) % len(scored_subjects)
            selected_for_day = [scored_subjects[idx1], scored_subjects[idx2]]

        sessions = []
        minutes_per_subject = daily_limit_minutes // len(selected_for_day)

        for subj in selected_for_day:
            t_list = subj["topics"]
            if not t_list:
                continue

            ptr = topic_pointers[subj["subject_id"]]
            topic = t_list[ptr % len(t_list)]
            topic_pointers[subj["subject_id"]] += 1

            sessions.append({
                "subject_id": subj["subject_id"],
                "subject_name": subj["subject_name"],
                "topic_id": topic["topic_id"],
                "topic_name": topic["topic_name"],
                "study_minutes": min(50, minutes_per_subject),
                "break_minutes": 10,
                "is_weak_topic": bool(topic.get("confidence_level") and topic["confidence_level"] <= 2),
                "reason": (
                    f"Exam in {subj['days_left']} days" if subj["days_left"] is not None and subj["days_left"] <= 7
                    else ("Targeting low confidence topic" if topic.get("confidence_level") and topic["confidence_level"] <= 2
                          else f"Subject difficulty {subj['difficulty']}/5 in regular rotation")
                )
            })

        total_day_study = sum(s["study_minutes"] for s in sessions)
        total_day_break = sum(s["break_minutes"] for s in sessions)

        weekly_schedule.append({
            "day_number": day_offset + 1,
            "date": target_date.isoformat(),
            "day_name": day_name,
            "planned_study_minutes": total_day_study,
            "planned_break_minutes": total_day_break,
            "sessions": sessions
        })

    return {
        "user_id": user_id,
        "daily_limit_minutes": daily_limit_minutes,
        "weekly_plan": weekly_schedule
    }, 200


def get_weak_topics_service(user_id):
    """
    Identify weak and critical learning topics across all enrolled subjects.
    Criteria:
    - Confidence level <= 2 (rated low)
    - OR Difficulty >= 4 with pending status
    - Includes PYQ frequency boost where available.
    """
    query = """
        SELECT
            t.id AS topic_id,
            t.topic_name,
            t.difficulty,
            t.status,
            t.confidence_level,
            s.id AS subject_id,
            s.name AS subject_name,
            (SELECT COUNT(*) FROM pyq_questions pq WHERE pq.subject_id = s.id AND pq.question_text LIKE CONCAT('%', t.topic_name COLLATE utf8mb4_unicode_ci, '%')) AS pyq_appearances
        FROM topics t
        JOIN subjects s ON t.subject_id = s.id
        WHERE s.user_id = %s
          AND (
            (t.confidence_level IS NOT NULL AND t.confidence_level <= 2)
            OR (t.difficulty >= 4 AND t.status != 'completed')
          )
        ORDER BY
            CASE WHEN t.confidence_level IS NOT NULL AND t.confidence_level <= 2 THEN 0 ELSE 1 END,
            pyq_appearances DESC,
            t.difficulty DESC,
            t.id ASC
    """
    with get_cursor(dictionary=True) as (cursor, conn):
        cursor.execute(query, (user_id,))
        weak_topics = cursor.fetchall()

    for item in weak_topics:
        reasons = []
        if item.get("confidence_level") and item["confidence_level"] <= 2:
            reasons.append(f"Low student confidence ({item['confidence_level']}/5)")
        if item.get("difficulty") and item["difficulty"] >= 4:
            reasons.append(f"High topic difficulty ({item['difficulty']}/5)")
        if item.get("pyq_appearances", 0) > 0:
            reasons.append(f"Appeared in {item['pyq_appearances']} past exam question(s)")

        item["weakness_reason"] = "; ".join(reasons) or "Needs practice"
        item["recommended_action"] = "Schedule 50m deep review session with practice questions"

    return {
        "user_id": user_id,
        "total_weak_topics": len(weak_topics),
        "weak_topics": weak_topics
    }, 200


def get_revision_schedule_service(user_id):
    """
    Spaced repetition revision schedule.
    Identifies topics due for review:
    - Interval 1: 3 days after completion
    - Interval 2: 7 days after completion
    - Interval 3: 14 days after completion
    - Low confidence topics (< 3)
    """
    query = """
        SELECT
            t.id AS topic_id,
            t.topic_name,
            t.difficulty,
            t.status,
            t.confidence_level,
            t.created_at,
            s.id AS subject_id,
            s.name AS subject_name,
            DATEDIFF(CURDATE(), DATE(t.created_at)) AS days_since_added
        FROM topics t
        JOIN subjects s ON t.subject_id = s.id
        WHERE s.user_id = %s
        ORDER BY
            CASE WHEN t.status = 'completed' THEN 0 ELSE 1 END,
            days_since_added DESC
    """
    with get_cursor(dictionary=True) as (cursor, conn):
        cursor.execute(query, (user_id,))
        rows = cursor.fetchall()

    due_today = []
    due_this_week = []
    recently_reviewed = []

    for r in rows:
        days = r.get("days_since_added") or 0
        conf = r.get("confidence_level") or 3
        status = r.get("status")

        if status == 'completed':
            if days >= 7 or conf <= 2:
                r["revision_stage"] = "Stage 2 Spaced Repetition (7+ Days)"
                due_today.append(r)
            elif days >= 3:
                r["revision_stage"] = "Stage 1 Quick Review (3 Days)"
                due_this_week.append(r)
            else:
                r["revision_stage"] = "Freshly Mastered"
                recently_reviewed.append(r)
        elif conf <= 2:
            r["revision_stage"] = "Low Confidence Priority Review"
            due_today.append(r)

    return {
        "user_id": user_id,
        "due_today": due_today,
        "due_this_week": due_this_week,
        "total_revisions_due": len(due_today) + len(due_this_week)
    }, 200


def log_study_session_service(data):
    """
    Log an executed study session to track planned vs actual study time.
    Updates topic completion and confidence if specified.
    """
    if not isinstance(data, dict):
        return {"message": "Invalid JSON payload"}, 400

    user_id = data.get("user_id")
    subject_id = data.get("subject_id")
    topic_id = data.get("topic_id")
    topic_name = data.get("topic")

    raw_duration = data.get("duration_minutes") or data.get("duration")
    planned_minutes = data.get("planned_minutes") or raw_duration or 50
    actual_minutes = data.get("actual_minutes") or raw_duration or 50
    status = data.get("status", "completed")
    notes = data.get("notes", "")
    session_date = data.get("session_date") or data.get("date")

    if not user_id:
        return {"message": "user_id is required"}, 400

    try:
        user_id = int(user_id)
        topic_id = int(topic_id) if topic_id else None
        subject_id = int(subject_id) if subject_id else None
        planned_minutes = int(planned_minutes)
        actual_minutes = int(actual_minutes)
    except (ValueError, TypeError):
        return {"message": "user_id, topic_id/subject_id, and minutes must be integers"}, 400

    if status not in ("planned", "in_progress", "completed", "missed"):
        status = "completed"

    with get_cursor(dictionary=True) as (cursor, conn):
        # Fallback 1: If no subject_id and no topic_id, find or create default subject
        if not subject_id and not topic_id:
            cursor.execute("SELECT id FROM subjects WHERE user_id = %s ORDER BY id ASC LIMIT 1", (user_id,))
            s_row = cursor.fetchone()
            if s_row:
                subject_id = s_row["id"]
            else:
                cursor.execute(
                    "INSERT INTO subjects (user_id, name, difficulty) VALUES (%s, %s, %s)",
                    (user_id, "General Studies", "medium")
                )
                subject_id = cursor.lastrowid

        # Fallback 2: If topic_id is provided, verify topic ownership and resolve subject_id
        if topic_id:
            cursor.execute(
                """
                SELECT t.id, t.subject_id, t.topic_name
                FROM topics t
                JOIN subjects s ON t.subject_id = s.id
                WHERE t.id = %s AND s.user_id = %s
                """,
                (topic_id, user_id)
            )
            t_row = cursor.fetchone()
            if not t_row:
                return {"message": "Topic not found or unauthorized"}, 404
            subject_id = t_row["subject_id"]
        else:
            # Verify subject ownership
            cursor.execute(
                "SELECT id FROM subjects WHERE id = %s AND user_id = %s",
                (subject_id, user_id)
            )
            s_row = cursor.fetchone()
            if not s_row:
                return {"message": "Subject not found or unauthorized"}, 404

            # Resolve or create topic for the subject
            t_name_clean = str(topic_name).strip() if topic_name else "General Review"
            cursor.execute(
                "SELECT id FROM topics WHERE subject_id = %s AND topic_name = %s LIMIT 1",
                (subject_id, t_name_clean)
            )
            existing_t = cursor.fetchone()
            if existing_t:
                topic_id = existing_t["id"]
            else:
                cursor.execute(
                    "INSERT INTO topics (subject_id, topic_name, status, confidence_level) VALUES (%s, %s, %s, 'medium')",
                    (subject_id, t_name_clean, status)
                )
                topic_id = cursor.lastrowid

        # Insert study session with resolved session_date
        if session_date:
            cursor.execute(
                """
                INSERT INTO study_sessions
                    (user_id, subject_id, topic_id, session_date, planned_minutes, actual_minutes, status, notes)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (user_id, subject_id, topic_id, session_date, planned_minutes, actual_minutes, status, notes)
            )
        else:
            cursor.execute(
                """
                INSERT INTO study_sessions
                    (user_id, subject_id, topic_id, session_date, planned_minutes, actual_minutes, status, notes)
                VALUES (%s, %s, %s, CURDATE(), %s, %s, %s, %s)
                """,
                (user_id, subject_id, topic_id, planned_minutes, actual_minutes, status, notes)
            )
        session_id = cursor.lastrowid

        # If completed and actual study >= 25 mins, update topic status if topic_id is provided
        if topic_id and status == "completed" and actual_minutes >= 25:
            cursor.execute(
                "UPDATE topics SET status = 'completed' WHERE id = %s",
                (topic_id,)
            )

        conn.commit()

    return {
        "message": "Study session logged successfully",
        "session_id": session_id,
        "topic_id": topic_id,
        "subject_id": subject_id,
        "planned_minutes": planned_minutes,
        "actual_minutes": actual_minutes,
        "status": status
    }, 201


def get_study_session_summary_service(user_id):
    """
    Get aggregated statistics: planned vs actual study time, completion rates, and streak.
    """
    query = """
        SELECT
            COALESCE(SUM(planned_minutes), 0) AS total_planned_minutes,
            COALESCE(SUM(actual_minutes), 0) AS total_actual_minutes,
            COUNT(*) AS total_sessions,
            COALESCE(SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END), 0) AS completed_sessions,
            COALESCE(SUM(CASE WHEN status = 'missed' THEN 1 ELSE 0 END), 0) AS missed_sessions
        FROM study_sessions
        WHERE user_id = %s
    """
    with get_cursor(dictionary=True) as (cursor, conn):
        cursor.execute(query, (user_id,))
        summary = cursor.fetchone() or {}

        # Calculate streak: consecutive days with at least 1 completed session
        cursor.execute(
            """
            SELECT DISTINCT session_date
            FROM study_sessions
            WHERE user_id = %s AND status = 'completed'
            ORDER BY session_date DESC
            """,
            (user_id,)
        )
        dates = [row["session_date"] for row in cursor.fetchall()]

    streak = 0
    check_date = date.today()
    for d in dates:
        if d == check_date:
            streak += 1
            check_date = check_date - timedelta(days=1)
        elif d == (check_date - timedelta(days=1)):
            streak += 1
            check_date = d - timedelta(days=1)
        else:
            break

    total_planned = int(summary.get("total_planned_minutes", 0))
    total_actual = int(summary.get("total_actual_minutes", 0))
    efficiency_pct = round((total_actual / total_planned) * 100, 1) if total_planned > 0 else 0

    return {
        "user_id": user_id,
        "total_sessions": int(summary.get("total_sessions", 0)),
        "total_planned_minutes": total_planned,
        "total_actual_minutes": total_actual,
        "total_planned_hours": round(total_planned / 60, 1),
        "total_actual_hours": round(total_actual / 60, 1),
        "adherence_percentage": efficiency_pct,
        "completed_sessions": int(summary.get("completed_sessions", 0)),
        "missed_sessions": int(summary.get("missed_sessions", 0)),
        "study_streak_days": streak
    }, 200


def generate_smart_multi_day_schedule(user_id, days=7, daily_study_hours=3):
    """
    Generate an intelligent, non-overlapping multi-day study schedule.
    Considers:
      - Upcoming exam dates and days remaining
      - Subject & topic difficulty
      - Confidence levels & topic mastery
      - Overlap prevention (assigned 50-minute blocks with 10-minute breaks)
      - Clear explainable recommendation reasons for every topic
    """
    days = max(1, min(14, int(days)))
    daily_hours = max(1, min(12, int(daily_study_hours)))
    daily_minutes = daily_hours * 60
    sessions_per_day = daily_minutes // 60  # 50 min study + 10 min break

    today = date.today()

    with get_cursor(dictionary=True) as (cursor, _):
        # 1. Fetch exams
        cursor.execute("""
            SELECT subject_id, MIN(exam_date) AS next_exam
            FROM exams
            WHERE user_id = %s AND exam_date >= %s
            GROUP BY subject_id
        """, (user_id, today))
        exam_map = {r["subject_id"]: r["next_exam"] for r in cursor.fetchall()}

        # 2. Fetch all topics with mastery and subject info
        cursor.execute("""
            SELECT 
                t.id AS topic_id,
                t.topic_name,
                t.difficulty AS topic_difficulty,
                t.status AS topic_status,
                COALESCE(t.confidence_level, 2) AS confidence_level,
                s.id AS subject_id,
                s.name AS subject_name,
                s.difficulty AS subject_difficulty,
                COALESCE(tm.understanding_score, t.confidence_level, 2) AS understanding_score,
                COALESCE(tm.mastery_status, 'not_started') AS mastery_status,
                COALESCE(tm.revision_count, 0) AS revision_count
            FROM subjects s
            JOIN topics t ON t.subject_id = s.id
            LEFT JOIN topic_mastery tm ON tm.topic_id = t.id AND tm.user_id = %s
            WHERE s.user_id = %s
        """, (user_id, user_id))
        all_topics = cursor.fetchall()

    if not all_topics:
        return {
            "user_id": user_id,
            "days_planned": days,
            "daily_study_hours": daily_hours,
            "schedule": [],
            "message": "No topics found. Please add subjects and topics first."
        }, 200

    # Score each topic for intelligent priority ranking
    scored_topics = []
    for t in all_topics:
        subject_id = t["subject_id"]
        next_exam = exam_map.get(subject_id)

        urgency_score = 1
        exam_reason = "No upcoming exam recorded"
        if next_exam:
            days_to_exam = (next_exam - today).days
            if days_to_exam <= 2:
                urgency_score = 10
                exam_reason = f"CRITICAL: Exam in {days_to_exam} days"
            elif days_to_exam <= 5:
                urgency_score = 7
                exam_reason = f"High: Exam in {days_to_exam} days"
            elif days_to_exam <= 14:
                urgency_score = 4
                exam_reason = f"Upcoming: Exam in {days_to_exam} days"
            else:
                urgency_score = 2
                exam_reason = f"Exam scheduled in {days_to_exam} days"

        # Weakness factor (lower confidence = higher priority)
        confidence = t["understanding_score"]
        weakness_factor = (6 - confidence) * 2

        # Status factor
        status_factor = 3 if t["topic_status"] != "completed" else 1

        total_weight = (urgency_score * 3) + weakness_factor + (t["topic_difficulty"] * 2) + status_factor

        reason = f"{exam_reason} | Difficulty: {t['topic_difficulty']}/5 | Student Confidence: {confidence}/5"
        if t["revision_count"] == 0 and t["topic_status"] == "completed":
            reason += " | Initial revision due"

        scored_topics.append({
            **t,
            "weight": total_weight,
            "recommendation_reason": reason,
            "exam_date": str(next_exam) if next_exam else None
        })

    # Sort descending by priority weight
    scored_topics.sort(key=lambda x: x["weight"], reverse=True)

    # Distribute topics across days
    schedule = []
    topic_idx = 0
    total_available_topics = len(scored_topics)

    start_hours = [9, 10, 11, 14, 15, 16, 17, 19, 20, 21]

    for day_offset in range(days):
        current_date = today + timedelta(days=day_offset)
        day_sessions = []

        for slot in range(sessions_per_day):
            target_topic = scored_topics[topic_idx % total_available_topics]
            topic_idx += 1

            hour = start_hours[slot % len(start_hours)]
            time_start = f"{hour:02d}:00"
            time_end = f"{hour:02d}:50"

            day_sessions.append({
                "session_number": slot + 1,
                "time_start": time_start,
                "time_end": time_end,
                "duration_minutes": 50,
                "break_minutes": 10,
                "subject_id": target_topic["subject_id"],
                "subject_name": target_topic["subject_name"],
                "topic_id": target_topic["topic_id"],
                "topic_name": target_topic["topic_name"],
                "topic_difficulty": target_topic["topic_difficulty"],
                "confidence_level": target_topic["confidence_level"],
                "recommendation_reason": target_topic["recommendation_reason"],
                "exam_date": target_topic["exam_date"],
                "status": "planned"
            })

        schedule.append({
            "date": str(current_date),
            "day_name": current_date.strftime("%A"),
            "total_planned_minutes": len(day_sessions) * 50,
            "total_sessions": len(day_sessions),
            "sessions": day_sessions
        })

    return {
        "user_id": user_id,
        "days_planned": days,
        "daily_study_hours": daily_hours,
        "total_sessions": days * sessions_per_day,
        "schedule": schedule
    }, 200


def reschedule_missed_sessions(user_id):
    """
    Find unfinished or missed study sessions from past days and reschedule them to today.
    """
    today = date.today()
    with get_cursor(dictionary=True) as (cursor, conn):
        cursor.execute("""
            SELECT id, subject_id, topic_id, planned_minutes, session_date
            FROM study_sessions
            WHERE user_id = %s AND session_date < %s AND status IN ('planned', 'missed')
            ORDER BY session_date ASC
            LIMIT 5
        """, (user_id, today))
        missed = cursor.fetchall()

        rescheduled_count = 0
        for item in missed:
            cursor.execute("""
                UPDATE study_sessions 
                SET session_date = %s, status = 'planned', notes = CONCAT(COALESCE(notes, ''), ' [Rescheduled from ', session_date, ']')
                WHERE id = %s
            """, (today, item["id"]))
            rescheduled_count += 1

        conn.commit()

    return {
        "success": True,
        "rescheduled_count": rescheduled_count,
        "message": f"Successfully rescheduled {rescheduled_count} missed study sessions to today."
    }, 200


def log_revision_recall_feedback(user_id, topic_id, recall_rating):
    """
    Log student recall rating ('remembered', 'partially_remembered', 'forgotten').
    Updates topic mastery and calculates next spaced repetition revision date.
    """
    rating = str(recall_rating).strip().lower()
    if rating not in ("remembered", "partially_remembered", "forgotten"):
        return {"message": "Invalid recall rating. Choose remembered, partially_remembered, or forgotten."}, 400

    today = date.today()
    if rating == "forgotten":
        interval_days = 1
        score_adj = -1
    elif rating == "partially_remembered":
        interval_days = 3
        score_adj = 0
    else:  # remembered
        interval_days = 7
        score_adj = 1

    next_revision_date = today + timedelta(days=interval_days)

    with get_cursor(dictionary=True) as (cursor, conn):
        # Fetch current topic info
        cursor.execute("SELECT id, subject_id FROM topics WHERE id = %s", (topic_id,))
        topic = cursor.fetchone()
        if not topic:
            return {"message": "Topic not found"}, 404

        # Update topic_mastery
        cursor.execute("SELECT * FROM topic_mastery WHERE user_id = %s AND topic_id = %s", (user_id, topic_id))
        existing = cursor.fetchone()

        if existing:
            current_score = existing["understanding_score"] or 2
            new_score = max(1, min(5, current_score + score_adj))
            new_rev_count = (existing["revision_count"] or 0) + 1
            new_status = "mastered" if (rating == "remembered" and new_rev_count >= 2) else "revising"

            cursor.execute("""
                UPDATE topic_mastery 
                SET understanding_score = %s, revision_count = %s, mastery_status = %s
                WHERE id = %s
            """, (new_score, new_rev_count, new_status, existing["id"]))
        else:
            new_score = max(1, min(5, 3 + score_adj))
            cursor.execute("""
                INSERT INTO topic_mastery (user_id, topic_id, understanding_score, revision_count, mastery_status)
                VALUES (%s, %s, %s, 1, 'revising')
            """, (user_id, topic_id, new_score))

        # Award gamification points for active recall
        cursor.execute("""
            UPDATE user_points SET total_points = total_points + 15, weekly_points = weekly_points + 15
            WHERE user_id = %s
        """, (user_id,))

        cursor.execute("""
            INSERT INTO user_points_log (user_id, points, action_type, reference_id)
            VALUES (%s, 15, 'revision_recall', %s)
        """, (user_id, topic_id))

        conn.commit()

    return {
        "success": True,
        "topic_id": topic_id,
        "recall_rating": rating,
        "next_revision_date": str(next_revision_date),
        "interval_days": interval_days,
        "message": f"Recall logged! Next revision scheduled in {interval_days} day(s)."
    }, 200

