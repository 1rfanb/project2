"""
Personal Learning Intelligence & Topic Mastery Service.
Classifies student topic understanding into:
- not_started
- learning
- needs_improvement
- revising
- mastered
Ensures mastered status requires verified performance (mock test / quiz accuracy >= 80% or high confidence + revision).
"""
import logging
from database.connection import get_cursor

logger = logging.getLogger(__name__)


def compute_mastery_status(understanding_score, quiz_accuracy, mock_attempts, revision_count, is_completed):
    """
    Compute mastery classification deterministically based on verified student performance.
    Guarantees that a topic is never classified as 'mastered' simply from ticking complete.
    """
    if mock_attempts > 0 and quiz_accuracy < 60.0:
        return "needs_improvement"

    if revision_count >= 2 and quiz_accuracy >= 80.0:
        return "mastered"

    if is_completed and understanding_score >= 4 and (quiz_accuracy >= 75.0 or revision_count >= 1):
        return "mastered"

    if revision_count >= 1:
        return "revising"

    if is_completed or understanding_score >= 3 or mock_attempts > 0:
        return "learning"

    return "not_started"


def get_user_mastery_summary(user_id):
    """Retrieve overall mastery statistics across all enrolled subjects."""
    with get_cursor(dictionary=True) as (cursor, _):
        # Fetch all topics linked to user's subjects
        cursor.execute("""
            SELECT 
                t.id AS topic_id,
                t.topic_name,
                t.difficulty,
                t.status AS topic_status,
                t.confidence_level,
                s.id AS subject_id,
                s.name AS subject_name,
                COALESCE(tm.mastery_status, 'not_started') AS mastery_status,
                COALESCE(tm.understanding_score, t.confidence_level, 1) AS understanding_score,
                COALESCE(tm.quiz_accuracy, 0.00) AS quiz_accuracy,
                COALESCE(tm.mock_test_attempts, 0) AS mock_test_attempts,
                COALESCE(tm.revision_count, 0) AS revision_count,
                COALESCE(tm.total_time_spent_minutes, 0) AS total_time_spent_minutes,
                COALESCE(tm.repeated_mistakes_count, 0) AS repeated_mistakes_count
            FROM subjects s
            JOIN topics t ON t.subject_id = s.id
            LEFT JOIN topic_mastery tm ON tm.topic_id = t.id AND tm.user_id = %s
            WHERE s.user_id = %s
            ORDER BY s.name, t.topic_name
        """, (user_id, user_id))
        topics = cursor.fetchall()

    counts = {
        "not_started": 0,
        "learning": 0,
        "needs_improvement": 0,
        "revising": 0,
        "mastered": 0
    }
    total_time = 0
    total_quizzes = 0

    for t in topics:
        # Re-verify mastery status dynamically
        computed = compute_mastery_status(
            t["understanding_score"],
            float(t["quiz_accuracy"]),
            t["mock_test_attempts"],
            t["revision_count"],
            t["topic_status"] == "completed"
        )
        t["mastery_status"] = computed
        counts[computed] = counts.get(computed, 0) + 1
        total_time += t["total_time_spent_minutes"]
        total_quizzes += t["mock_test_attempts"]

    total_topics = len(topics)
    mastery_percentage = round((counts["mastered"] / total_topics * 100), 1) if total_topics > 0 else 0.0

    return {
        "total_topics": total_topics,
        "counts": counts,
        "mastery_percentage": mastery_percentage,
        "total_study_minutes": total_time,
        "total_quizzes": total_quizzes,
        "topics": topics
    }


def get_subject_mastery(user_id, subject_id):
    """Retrieve detailed mastery for a specific subject."""
    with get_cursor(dictionary=True) as (cursor, _):
        cursor.execute("""
            SELECT 
                t.id AS topic_id,
                t.topic_name,
                t.difficulty,
                t.status AS topic_status,
                t.confidence_level,
                u.id AS unit_id,
                u.unit_name,
                m.id AS module_id,
                m.module_name,
                COALESCE(tm.mastery_status, 'not_started') AS mastery_status,
                COALESCE(tm.understanding_score, t.confidence_level, 1) AS understanding_score,
                COALESCE(tm.quiz_accuracy, 0.00) AS quiz_accuracy,
                COALESCE(tm.mock_test_attempts, 0) AS mock_test_attempts,
                COALESCE(tm.revision_count, 0) AS revision_count,
                COALESCE(tm.total_time_spent_minutes, 0) AS total_time_spent_minutes
            FROM topics t
            LEFT JOIN units u ON t.unit_id = u.id
            LEFT JOIN modules m ON u.module_id = m.id
            LEFT JOIN topic_mastery tm ON tm.topic_id = t.id AND tm.user_id = %s
            WHERE t.subject_id = %s
            ORDER BY m.module_number, u.unit_number, t.topic_number, t.topic_name
        """, (user_id, subject_id))
        topics = cursor.fetchall()

    for t in topics:
        t["mastery_status"] = compute_mastery_status(
            t["understanding_score"],
            float(t["quiz_accuracy"]),
            t["mock_test_attempts"],
            t["revision_count"],
            t["topic_status"] == "completed"
        )

    return topics


def update_student_understanding(user_id, topic_id, understanding_score=None, confidence_level=None):
    """Allow students to manually adjust their understanding and confidence."""
    with get_cursor(dictionary=True) as (cursor, conn):
        # Verify topic ownership
        cursor.execute("""
            SELECT t.id, t.status, s.user_id 
            FROM topics t
            JOIN subjects s ON t.subject_id = s.id
            WHERE t.id = %s
        """, (topic_id,))
        topic = cursor.fetchone()
        if not topic or topic["user_id"] != user_id:
            return None, "Topic not found or unauthorized"

        # Update topics table confidence_level if provided
        if confidence_level is not None:
            cl = max(1, min(5, int(confidence_level)))
            cursor.execute("UPDATE topics SET confidence_level = %s WHERE id = %s", (cl, topic_id))

        # Update or create topic_mastery
        cursor.execute("SELECT * FROM topic_mastery WHERE user_id = %s AND topic_id = %s", (user_id, topic_id))
        existing = cursor.fetchone()

        score = max(1, min(5, int(understanding_score))) if understanding_score is not None else (
            existing["understanding_score"] if existing else 1
        )

        mock_attempts = existing["mock_test_attempts"] if existing else 0
        quiz_acc = float(existing["quiz_accuracy"]) if existing else 0.0
        rev_count = existing["revision_count"] if existing else 0

        status = compute_mastery_status(score, quiz_acc, mock_attempts, rev_count, topic["status"] == "completed")

        if existing:
            cursor.execute("""
                UPDATE topic_mastery 
                SET understanding_score = %s, mastery_status = %s
                WHERE id = %s
            """, (score, status, existing["id"]))
        else:
            cursor.execute("""
                INSERT INTO topic_mastery (user_id, topic_id, understanding_score, mastery_status)
                VALUES (%s, %s, %s, %s)
            """, (user_id, topic_id, score, status))

        conn.commit()

        return {
            "topic_id": topic_id,
            "understanding_score": score,
            "mastery_status": status
        }, None


def get_weak_topics_and_recommendations(user_id, limit=5):
    """
    Identify weak topics (needs_improvement or low confidence/score)
    and recommend specific learning activities (Flashcard review, Focus study session, Mock quiz).
    """
    with get_cursor(dictionary=True) as (cursor, _):
        cursor.execute("""
            SELECT 
                t.id AS topic_id,
                t.topic_name,
                t.difficulty,
                t.status AS topic_status,
                t.confidence_level,
                s.id AS subject_id,
                s.name AS subject_name,
                COALESCE(tm.understanding_score, t.confidence_level, 1) AS score,
                COALESCE(tm.quiz_accuracy, 0.0) AS quiz_acc,
                COALESCE(tm.mock_test_attempts, 0) AS attempts,
                COALESCE(tm.revision_count, 0) AS rev_count
            FROM subjects s
            JOIN topics t ON t.subject_id = s.id
            LEFT JOIN topic_mastery tm ON tm.topic_id = t.id AND tm.user_id = %s
            WHERE s.user_id = %s
            ORDER BY 
                CASE 
                    WHEN COALESCE(tm.quiz_accuracy, 0) < 60 AND COALESCE(tm.mock_test_attempts, 0) > 0 THEN 1
                    WHEN COALESCE(tm.understanding_score, t.confidence_level, 1) <= 2 THEN 2
                    WHEN t.difficulty >= 4 AND t.status != 'completed' THEN 3
                    ELSE 4
                END ASC,
                t.difficulty DESC
            LIMIT %s
        """, (user_id, user_id, limit))
        weak_topics = cursor.fetchall()

    recommendations = []
    for item in weak_topics:
        action = "Study concept in Focus Mode"
        reason = f"Difficulty {item['difficulty']}/5 with low confidence ({item['score']}/5)"
        if item["attempts"] > 0 and item["quiz_acc"] < 60.0:
            action = "Practice with flashcards & AI Study Assistant"
            reason = f"Mock quiz accuracy is {item['quiz_acc']}%. Review key definitions."
        elif item["rev_count"] == 0 and item["topic_status"] == "completed":
            action = "Schedule Spaced Revision"
            reason = "Completed but not yet revised. Reinforce memory before forgetting curve sets in."

        recommendations.append({
            "topic_id": item["topic_id"],
            "topic_name": item["topic_name"],
            "subject_id": item["subject_id"],
            "subject_name": item["subject_name"],
            "difficulty": item["difficulty"],
            "current_score": item["score"],
            "recommended_action": action,
            "explanation": reason
        })

    return recommendations
