"""
Collaborative Shared Notes & Revision History Service.
Allows students to create and edit structured notes with tag filtering,
study group association, and full historical version tracking (note_versions).
"""
import logging
from database.connection import get_cursor

logger = logging.getLogger(__name__)


def create_shared_note(user_id, subject_id, title, content, group_id=None, tags=None, is_public=False):
    """Create a new shared note and initialize version 1."""
    with get_cursor(dictionary=True) as (cursor, conn):
        cursor.execute("SELECT id FROM subjects WHERE id = %s AND user_id = %s", (subject_id, user_id))
        if not cursor.fetchone():
            return None, "Subject not found or unauthorized"

        cursor.execute("""
            INSERT INTO shared_notes (group_id, user_id, subject_id, title, content, tags, is_public)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """, (group_id, user_id, subject_id, title.strip(), content.strip(), tags, bool(is_public)))
        note_id = cursor.lastrowid

        # Insert initial version
        cursor.execute("""
            INSERT INTO note_versions (note_id, edited_by, content, change_summary)
            VALUES (%s, %s, %s, 'Initial creation')
        """, (note_id, user_id, content.strip()))

        conn.commit()

    return {"id": note_id, "title": title, "subject_id": subject_id}, None


def update_shared_note(user_id, note_id, title=None, content=None, tags=None, change_summary="Updated content", is_public=None):
    """Update note and save prior state to version history."""
    with get_cursor(dictionary=True) as (cursor, conn):
        cursor.execute("SELECT * FROM shared_notes WHERE id = %s", (note_id,))
        note = cursor.fetchone()
        if not note:
            return None, "Note not found"

        # Permission check: creator or group admin
        if note["user_id"] != user_id:
            return None, "Unauthorized to edit this note"

        updates = []
        params = []
        if title:
            updates.append("title = %s")
            params.append(title.strip())
        if content:
            updates.append("content = %s")
            params.append(content.strip())
        if tags is not None:
            updates.append("tags = %s")
            params.append(tags)
        if is_public is not None:
            updates.append("is_public = %s")
            params.append(bool(is_public))

        if updates:
            params.append(note_id)
            cursor.execute(f"UPDATE shared_notes SET {', '.join(updates)} WHERE id = %s", tuple(params))

        if content and content.strip() != note["content"]:
            # Record version snapshot
            cursor.execute("""
                INSERT INTO note_versions (note_id, edited_by, content, change_summary)
                VALUES (%s, %s, %s, %s)
            """, (note_id, user_id, content.strip(), change_summary or "Content edit"))

        conn.commit()

    return {"success": True, "note_id": note_id, "message": "Note updated and version recorded"}, None


def get_shared_note_by_id(user_id, note_id):
    """Retrieve a single shared note if owned by the user or marked public."""
    with get_cursor(dictionary=True) as (cursor, _):
        cursor.execute("""
            SELECT n.*, s.name AS subject_name, u.name AS author_name,
                   (SELECT COUNT(*) FROM note_versions v WHERE v.note_id = n.id) AS version_count
            FROM shared_notes n
            LEFT JOIN subjects s ON n.subject_id = s.id
            JOIN users u ON n.user_id = u.id
            WHERE n.id = %s AND (n.user_id = %s OR n.is_public = TRUE)
        """, (note_id, user_id))
        return cursor.fetchone()


def delete_shared_note(user_id, note_id):
    """Delete a shared note owned by the user."""
    with get_cursor(dictionary=True) as (cursor, conn):
        cursor.execute("DELETE FROM shared_notes WHERE id = %s AND user_id = %s", (note_id, user_id))
        if cursor.rowcount == 0:
            return None, "Note not found or unauthorized"
        conn.commit()
    return {"success": True, "message": "Note deleted"}, None


def get_shared_notes(user_id, subject_id=None, group_id=None, search=None):
    """Retrieve shared notes accessible to user."""
    with get_cursor(dictionary=True) as (cursor, _):
        params = [user_id]
        where_clauses = ["(n.user_id = %s OR n.is_public = TRUE)"]

        if subject_id:
            where_clauses.append("n.subject_id = %s")
            params.append(subject_id)
        if group_id:
            where_clauses.append("n.group_id = %s")
            params.append(group_id)
        if search:
            where_clauses.append("(n.title LIKE %s OR n.content LIKE %s OR n.tags LIKE %s)")
            kw = f"%{search}%"
            params.extend([kw, kw, kw])

        query = f"""
            SELECT n.*, s.name AS subject_name, u.name AS author_name,
                   (SELECT COUNT(*) FROM note_versions v WHERE v.note_id = n.id) AS version_count
            FROM shared_notes n
            JOIN subjects s ON n.subject_id = s.id
            JOIN users u ON n.user_id = u.id
            WHERE {' AND '.join(where_clauses)}
            ORDER BY n.updated_at DESC
        """
        cursor.execute(query, tuple(params))
        return cursor.fetchall()


def get_note_history(user_id, note_id):
    """Retrieve all chronological versions of a note."""
    with get_cursor(dictionary=True) as (cursor, _):
        cursor.execute("""
            SELECT v.id, v.note_id, v.edited_by, v.content, v.change_summary, v.created_at, u.name AS editor_name
            FROM note_versions v
            JOIN users u ON v.edited_by = u.id
            WHERE v.note_id = %s
            ORDER BY v.id DESC
        """, (note_id,))
        return cursor.fetchall()
