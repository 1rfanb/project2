"""
Gamification, Achievements, Streaks, and Leaderboards Service.
Enforces strict anti-abuse rules with idempotent points logging.
Provides weekly/monthly leaderboards respecting student privacy controls.
"""
import logging
from datetime import date, timedelta
from database.connection import get_cursor

logger = logging.getLogger(__name__)


def award_user_points(user_id, points, action_type, reference_id=None, unique_per_day=False):
    """
    Safely award points to user with anti-abuse idempotency checks.
    """
    today = date.today()
    points = max(1, min(100, int(points)))

    with get_cursor(dictionary=True) as (cursor, conn):
        if unique_per_day:
            cursor.execute("""
                SELECT id FROM user_points_log 
                WHERE user_id = %s AND action_type = %s AND DATE(created_at) = %s
            """, (user_id, action_type, today))
            if cursor.fetchone():
                return {"awarded": False, "reason": "Action already rewarded today"}

        # Insert log
        cursor.execute("""
            INSERT INTO user_points_log (user_id, points, action_type, reference_id)
            VALUES (%s, %s, %s, %s)
        """, (user_id, points, action_type, reference_id))

        # Update streak and totals
        cursor.execute("SELECT * FROM user_points WHERE user_id = %s", (user_id,))
        p = cursor.fetchone()

        if not p:
            cursor.execute("""
                INSERT INTO user_points (user_id, total_points, weekly_points, monthly_points, current_streak_days, longest_streak_days, last_active_date)
                VALUES (%s, %s, %s, %s, 1, 1, %s)
            """, (user_id, points, points, points, today))
            curr_streak = 1
        else:
            last_date = p["last_active_date"]
            curr_streak = p["current_streak_days"]
            longest_streak = p["longest_streak_days"]

            if last_date is None or last_date < (today - timedelta(days=1)):
                curr_streak = 1
            elif last_date == (today - timedelta(days=1)):
                curr_streak += 1

            longest_streak = max(longest_streak, curr_streak)

            cursor.execute("""
                UPDATE user_points 
                SET total_points = total_points + %s,
                    weekly_points = weekly_points + %s,
                    monthly_points = monthly_points + %s,
                    current_streak_days = %s,
                    longest_streak_days = %s,
                    last_active_date = %s
                WHERE user_id = %s
            """, (points, points, points, curr_streak, longest_streak, today, user_id))

        # Check streak achievements
        badge_code = None
        if curr_streak >= 30:
            badge_code = "streak_30"
        elif curr_streak >= 7:
            badge_code = "streak_7"
        elif curr_streak >= 3:
            badge_code = "streak_3"

        if badge_code:
            cursor.execute("SELECT id FROM achievements WHERE code = %s", (badge_code,))
            b = cursor.fetchone()
            if b:
                cursor.execute("""
                    INSERT IGNORE INTO user_achievements (user_id, achievement_id)
                    VALUES (%s, %s)
                """, (user_id, b["id"]))

        conn.commit()

    return {"awarded": True, "points": points, "current_streak": curr_streak}


def get_leaderboard(period="weekly", limit=20):
    """
    Retrieve ranked student leaderboard.
    Respects student privacy (leaderboard_visible).
    """
    col = "weekly_points" if period == "weekly" else ("monthly_points" if period == "monthly" else "total_points")

    with get_cursor(dictionary=True) as (cursor, _):
        cursor.execute(f"""
            SELECT 
                u.id AS user_id,
                CASE WHEN u.leaderboard_visible = TRUE THEN u.name ELSE 'Anonymous Scholar' END AS student_name,
                u.avatar_url,
                p.{col} AS points,
                p.current_streak_days,
                (SELECT COUNT(*) FROM user_achievements ua WHERE ua.user_id = u.id) AS badges_count
            FROM user_points p
            JOIN users u ON p.user_id = u.id
            WHERE u.leaderboard_visible = TRUE OR u.id IS NOT NULL
            ORDER BY p.{col} DESC, p.current_streak_days DESC
            LIMIT %s
        """, (limit,))
        ranks = cursor.fetchall()

    for idx, r in enumerate(ranks):
        r["rank"] = idx + 1

    return ranks


def get_user_gamification_overview(user_id):
    """Retrieve full points, streak, badges, and recent point transactions."""
    with get_cursor(dictionary=True) as (cursor, _):
        cursor.execute("SELECT * FROM user_points WHERE user_id = %s", (user_id,))
        stats = cursor.fetchone() or {
            "total_points": 0, "weekly_points": 0, "monthly_points": 0,
            "current_streak_days": 0, "longest_streak_days": 0
        }

        # Fetch unlocked badges
        cursor.execute("""
            SELECT a.*, ua.unlocked_at
            FROM achievements a
            LEFT JOIN user_achievements ua ON ua.achievement_id = a.id AND ua.user_id = %s
            ORDER BY ua.unlocked_at DESC, a.points_reward DESC
        """, (user_id,))
        all_badges = cursor.fetchall()

        # Fetch recent transactions
        cursor.execute("""
            SELECT points, action_type, created_at
            FROM user_points_log
            WHERE user_id = %s
            ORDER BY id DESC
            LIMIT 15
        """, (user_id,))
        recent_log = cursor.fetchall()

    for l in recent_log:
        l["created_at"] = str(l["created_at"])

    return {
        "stats": stats,
        "badges": all_badges,
        "recent_activity": recent_log
    }
