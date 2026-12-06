"""
Academic Calendar Service.
Centralizes academic deadlines, exams, internal assessments, study sessions, and projects.
Supports CRUD operations, date-range filtering, and export to iCalendar (.ics) format.
"""
import logging
from datetime import datetime, timedelta
from database.connection import get_cursor

logger = logging.getLogger(__name__)

VALID_CATEGORIES = {
    "exam", "internal_assessment", "assignment", "study_session",
    "revision", "project", "group_session"
}


def _normalize_datetime_str(dt_val):
    if not dt_val:
        return None
    s = str(dt_val).strip().replace("T", " ")
    if len(s) == 16:
        s += ":00"
    return s


def _default_end_time(start_str, end_val=None):
    end_s = _normalize_datetime_str(end_val)
    if end_s:
        return end_s
    try:
        dt = datetime.strptime(start_str.split(".")[0], "%Y-%m-%d %H:%M:%S")
        return (dt + timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return start_str


def create_calendar_event(user_id, title, category, start_time, end_time=None, subject_id=None, description=None, color=None):
    """Create a new academic calendar event."""
    cat = category if category in VALID_CATEGORIES else "study_session"
    col = color or ("#EF4444" if cat == "exam" else ("#F59E0B" if cat == "assignment" else "#10B981"))
    st = _normalize_datetime_str(start_time)
    et = _default_end_time(st, end_time)

    with get_cursor(dictionary=True) as (cursor, conn):
        cursor.execute("""
            INSERT INTO calendar_events 
            (user_id, subject_id, title, description, category, start_time, end_time, color)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """, (user_id, subject_id, title.strip(), description, cat, st, et, col))
        event_id = cursor.lastrowid
        conn.commit()

    return {"id": event_id, "title": title.strip(), "category": cat, "start_time": st, "end_time": et}, None


def get_calendar_events(user_id, start_date=None, end_date=None):
    """Retrieve user calendar events with optional date filtering."""
    with get_cursor(dictionary=True) as (cursor, _):
        params = [user_id]
        date_filter = ""
        if start_date and end_date:
            date_filter = "AND DATE(e.start_time) >= %s AND DATE(e.start_time) <= %s"
            params.extend([start_date[:10], end_date[:10]])

        cursor.execute(f"""
            SELECT e.*, s.name AS subject_name
            FROM calendar_events e
            LEFT JOIN subjects s ON e.subject_id = s.id
            WHERE e.user_id = %s {date_filter}
            ORDER BY e.start_time ASC
        """, tuple(params))
        events = cursor.fetchall()

    for ev in events:
        ev["start_time"] = str(ev["start_time"])
        ev["end_time"] = str(ev["end_time"])

    return events


def update_calendar_event(user_id, event_id, title, category, start_time, end_time=None, subject_id=None, description=None, color=None):
    """Update an existing calendar event owned by the user."""
    cat = category if category in VALID_CATEGORIES else "study_session"
    col = color or ("#EF4444" if cat == "exam" else ("#F59E0B" if cat == "assignment" else "#10B981"))
    st = _normalize_datetime_str(start_time)
    et = _default_end_time(st, end_time)

    with get_cursor(dictionary=True) as (cursor, conn):
        cursor.execute("SELECT id FROM calendar_events WHERE id = %s AND user_id = %s", (event_id, user_id))
        if not cursor.fetchone():
            return None, "Event not found or unauthorized"
        cursor.execute("""
            UPDATE calendar_events
            SET subject_id = %s, title = %s, description = %s, category = %s,
                start_time = %s, end_time = %s, color = %s
            WHERE id = %s AND user_id = %s
        """, (subject_id, title.strip(), description, cat, st, et, col, event_id, user_id))
        conn.commit()

    return {"id": event_id, "title": title.strip(), "category": cat, "start_time": st, "end_time": et}, None


def delete_calendar_event(user_id, event_id):
    """Delete a calendar event."""
    with get_cursor(dictionary=True) as (cursor, conn):
        cursor.execute("DELETE FROM calendar_events WHERE id = %s AND user_id = %s", (event_id, user_id))
        if cursor.rowcount == 0:
            return None, "Event not found or unauthorized"
        conn.commit()
    return {"success": True, "message": "Event deleted"}, None


def export_calendar_to_ics(user_id):
    """Generate RFC 5545 iCalendar format text for Google Calendar / Apple Calendar import."""
    events = get_calendar_events(user_id)

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Intelligent Exam Planner//Academic Schedule//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH"
    ]

    for ev in events:
        try:
            st = datetime.strptime(str(ev["start_time"]).split(".")[0], "%Y-%m-%d %H:%M:%S")
            et = datetime.strptime(str(ev["end_time"]).split(".")[0], "%Y-%m-%d %H:%M:%S")
            dtstart = st.strftime("%Y%m%dT%H%M%SZ")
            dtend = et.strftime("%Y%m%dT%H%M%SZ")
        except Exception:
            continue

        lines.extend([
            "BEGIN:VEVENT",
            f"UID:event_{ev['id']}@intelligent-exam-planner",
            f"DTSTAMP:{datetime.utcnow().strftime('%Y%m%dT%H%M%SZ')}",
            f"DTSTART:{dtstart}",
            f"DTEND:{dtend}",
            f"SUMMARY:{ev['title']}",
            f"DESCRIPTION:{ev.get('description') or ''} [Category: {ev['category']}]",
            "END:VEVENT"
        ])

    lines.append("END:VCALENDAR")
    return "\r\n".join(lines)
