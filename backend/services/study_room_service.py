"""
Study Group Real-Time Study Room & Member Presence Service.
Manages synchronized group Pomodoro study timers, active topic focus,
and live member presence heartbeat detection.
"""
import time
import logging
from datetime import datetime, timedelta
from database.connection import get_cursor

logger = logging.getLogger(__name__)


def get_or_create_room(group_id):
    """Retrieve or create study room for a group."""
    with get_cursor(dictionary=True) as (cursor, conn):
        cursor.execute("SELECT * FROM group_study_rooms WHERE group_id = %s", (group_id,))
        room = cursor.fetchone()
        if not room:
            cursor.execute("""
                INSERT INTO group_study_rooms (group_id, timer_state, timer_duration_seconds, timer_remaining_seconds)
                VALUES (%s, 'stopped', 1500, 1500)
            """, (group_id,))
            cursor.execute("SELECT * FROM group_study_rooms WHERE group_id = %s", (group_id,))
            room = cursor.fetchone()
            conn.commit()

        # Compute dynamic remaining seconds if timer is running
        if room["timer_state"] == "running" and room["timer_started_at"]:
            elapsed = int((datetime.now() - room["timer_started_at"]).total_seconds())
            remaining = max(0, room["timer_duration_seconds"] - elapsed)
            if remaining == 0:
                cursor.execute("""
                    UPDATE group_study_rooms SET timer_state = 'stopped', timer_remaining_seconds = timer_duration_seconds
                    WHERE id = %s
                """, (room["id"],))
                conn.commit()
                room["timer_state"] = "stopped"
                room["timer_remaining_seconds"] = room["timer_duration_seconds"]
            else:
                room["timer_remaining_seconds"] = remaining

        # Fetch active members (heartbeat within 45 seconds)
        cutoff = datetime.now() - timedelta(seconds=45)
        cursor.execute("""
            SELECT u.id, u.name, u.avatar_url, m.last_heartbeat
            FROM group_room_members m
            JOIN users u ON m.user_id = u.id
            WHERE m.room_id = %s AND m.last_heartbeat >= %s
            ORDER BY u.name ASC
        """, (room["id"], cutoff))
        active_members = cursor.fetchall()

    for m in active_members:
        m["last_heartbeat"] = str(m["last_heartbeat"])

    room["active_members"] = active_members
    room["active_member_count"] = len(active_members)
    return room


def update_room_timer(group_id, action, duration_seconds=1500, topic_id=None):
    """
    Control group study timer:
    action: 'start', 'pause', 'reset'
    """
    with get_cursor(dictionary=True) as (cursor, conn):
        room = get_or_create_room(group_id)

        if action == "start":
            dur = max(60, int(duration_seconds))
            cursor.execute("""
                UPDATE group_study_rooms 
                SET timer_state = 'running', timer_duration_seconds = %s, timer_remaining_seconds = %s,
                    timer_started_at = NOW(), active_topic_id = %s
                WHERE group_id = %s
            """, (dur, dur, topic_id, group_id))
        elif action == "pause":
            cursor.execute("""
                UPDATE group_study_rooms 
                SET timer_state = 'paused', timer_remaining_seconds = %s
                WHERE group_id = %s
            """, (room["timer_remaining_seconds"], group_id))
        elif action == "reset":
            cursor.execute("""
                UPDATE group_study_rooms 
                SET timer_state = 'stopped', timer_remaining_seconds = timer_duration_seconds, timer_started_at = NULL
                WHERE group_id = %s
            """, (group_id,))

        conn.commit()

    return get_or_create_room(group_id)


def record_member_heartbeat(group_id, user_id):
    """Update active member presence timestamp."""
    with get_cursor(dictionary=True) as (cursor, conn):
        room = get_or_create_room(group_id)
        cursor.execute("""
            INSERT INTO group_room_members (room_id, user_id, last_heartbeat)
            VALUES (%s, %s, NOW())
            ON DUPLICATE KEY UPDATE last_heartbeat = NOW()
        """, (room["id"], user_id))
        conn.commit()
    return {"success": True, "user_id": user_id, "room_id": room["id"]}
