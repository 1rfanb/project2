"""
Focus Mode & Productivity Timer Service.
Tracks deep-work Pomodoro sessions, integrates with Study Sessions history,
and automatically awards study points and updates consistency streaks.
"""
import logging
from datetime import date
from database.connection import get_cursor
from services.gamification_service import award_user_points

logger = logging.getLogger(__name__)


def log_focus_session(user_id, duration_minutes, subject_id=None, topic_id=None):
    """Log completed focus session and award study points."""
    duration_minutes = max(5, min(240, int(duration_minutes)))

    with get_cursor(dictionary=True) as (cursor, conn):
        cursor.execute("""
            INSERT INTO focus_sessions (user_id, subject_id, topic_id, duration_minutes, completed)
            VALUES (%s, %s, %s, %s, TRUE)
        """, (user_id, subject_id, topic_id, duration_minutes))
        session_id = cursor.lastrowid

        # Also mirror in study_sessions when a valid subject and topic exist (topic_id is NOT NULL in study_sessions)
        resolved_topic_id = topic_id
        if resolved_topic_id is None and subject_id is not None:
            cursor.execute("SELECT id FROM topics WHERE subject_id = %s ORDER BY id ASC LIMIT 1", (subject_id,))
            first_topic = cursor.fetchone()
            if first_topic:
                resolved_topic_id = first_topic["id"]

        if subject_id is not None and resolved_topic_id is not None:
            cursor.execute("""
                INSERT INTO study_sessions (user_id, subject_id, topic_id, session_date, planned_minutes, actual_minutes, status, notes)
                VALUES (%s, %s, %s, %s, %s, %s, 'completed', 'Completed in Focus Mode')
            """, (user_id, subject_id, resolved_topic_id, date.today(), duration_minutes, duration_minutes))

        # Check for 10-hour deep work badge
        cursor.execute("SELECT SUM(duration_minutes) AS total_mins FROM focus_sessions WHERE user_id = %s", (user_id,))
        total_mins = cursor.fetchone()["total_mins"] or 0
        if total_mins >= 600:
            cursor.execute("SELECT id FROM achievements WHERE code = 'focus_10_hours'")
            b = cursor.fetchone()
            if b:
                cursor.execute("INSERT IGNORE INTO user_achievements (user_id, achievement_id) VALUES (%s, %s)", (user_id, b["id"]))

        conn.commit()

    # Award gamification points (25 points for focus session)
    award_user_points(user_id, 25, "focus_session_completed", reference_id=session_id)

    return {
        "session_id": session_id,
        "duration_minutes": duration_minutes,
        "points_awarded": 25,
        "total_focus_minutes": total_mins
    }


def get_focus_stats(user_id):
    """Retrieve cumulative focus hours and today's sessions."""
    today = date.today()
    with get_cursor(dictionary=True) as (cursor, _):
        cursor.execute("""
            SELECT 
                COALESCE(SUM(duration_minutes), 0) AS total_focus_minutes,
                COALESCE(SUM(CASE WHEN DATE(created_at) = %s THEN duration_minutes ELSE 0 END), 0) AS today_focus_minutes,
                COUNT(*) AS total_sessions,
                COALESCE(SUM(CASE WHEN DATE(created_at) = %s THEN 1 ELSE 0 END), 0) AS today_sessions
            FROM focus_sessions
            WHERE user_id = %s
        """, (today, today, user_id))
        stats = cursor.fetchone() or {}

        # Recent sessions
        cursor.execute("""
            SELECT f.*, s.name AS subject_name, t.topic_name
            FROM focus_sessions f
            LEFT JOIN subjects s ON f.subject_id = s.id
            LEFT JOIN topics t ON f.topic_id = t.id
            WHERE f.user_id = %s
            ORDER BY f.created_at DESC
            LIMIT 10
        """, (user_id,))
        recent = cursor.fetchall()

    for r in recent:
        r["created_at"] = str(r["created_at"])

    return {
        "stats": {
            "total_focus_hours": round(float(stats.get("total_focus_minutes") or 0) / 60.0, 1),
            "today_focus_hours": round(float(stats.get("today_focus_minutes") or 0) / 60.0, 1),
            "today_focus_minutes": int(stats.get("today_focus_minutes") or 0),
            "total_sessions": int(stats.get("total_sessions") or 0),
            "today_sessions": int(stats.get("today_sessions") or 0)
        },
        "recent_sessions": recent
    }
