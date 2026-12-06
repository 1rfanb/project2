"""
Resource Service for Intelligent Exam Planner.
Manages shared PDF notes, PYQs, assignments, study guides, secure downloads,
in-browser previews, likes, bookmarks, and comments with permission verification.
"""
import os
import uuid
import logging
from typing import Dict, Any, List, Optional, Tuple
from werkzeug.utils import secure_filename
from config import Config
from database.connection import get_cursor
from services.group_service import get_user_group_role, log_group_activity

logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {"pdf", "docx", "txt", "png", "jpg", "jpeg"}


def is_allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def get_mime_type(ext: str) -> str:
    ext = ext.lower()
    if ext == "pdf":
        return "application/pdf"
    elif ext == "docx":
        return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    elif ext == "txt":
        return "text/plain"
    elif ext in ("png", "jpg", "jpeg"):
        return f"image/{'jpeg' if ext in ('jpg', 'jpeg') else 'png'}"
    return "application/octet-stream"


def upload_group_resource(
    group_id: int,
    user_id: int,
    file_obj,
    title: str,
    description: str = "",
    resource_type: str = "notes",
    subject_name: str = "",
    module_unit: str = "",
    topic_name: str = "",
    folder_id: Optional[int] = None
) -> Tuple[bool, Any, int]:
    """Upload and secure a new learning resource in a study group."""
    role = get_user_group_role(group_id, user_id)
    if not role:
        return False, "Unauthorized: You must be a member of this study group to upload resources", 403

    title = (title or "").strip()
    if not title:
        return False, "Resource title is required", 400

    if not file_obj or not file_obj.filename:
        return False, "No file provided for upload", 400

    orig_filename = secure_filename(file_obj.filename)
    if not is_allowed_file(orig_filename):
        return False, "File format not supported. Please upload PDF, DOCX, TXT or images.", 400

    ext = orig_filename.rsplit(".", 1)[1].lower()
    mime_type = get_mime_type(ext)
    stored_filename = f"{uuid.uuid4().hex[:12]}_{orig_filename}"

    # Group directory
    group_folder = os.path.join(Config.GROUP_RESOURCES_FOLDER, str(group_id))
    os.makedirs(group_folder, exist_ok=True)
    destination_path = os.path.join(group_folder, stored_filename)

    try:
        file_obj.seek(0, os.SEEK_END)
        file_size = file_obj.tell()
        file_obj.seek(0)

        if file_size > Config.MAX_UPLOAD_SIZE:
            return False, f"File exceeds maximum upload size of {Config.MAX_UPLOAD_SIZE // (1024*1024)} MB", 400

        file_obj.save(destination_path)

        if resource_type not in ("notes", "pyq", "assignment", "guide", "reference"):
            resource_type = "notes"

        # Resolve target folder_id
        target_folder_id = None
        if folder_id is not None:
            try:
                target_folder_id = int(folder_id)
            except (ValueError, TypeError):
                target_folder_id = None

        with get_cursor(dictionary=True) as (cursor, conn):
            if target_folder_id:
                cursor.execute(
                    "SELECT id, name FROM group_folders WHERE id = %s AND group_id = %s",
                    (target_folder_id, group_id)
                )
                if not cursor.fetchone():
                    target_folder_id = None

            if not target_folder_id:
                # Auto-assign to matching default folder based on resource_type
                type_folder_map = {
                    "notes": "Notes",
                    "pyq": "Previous Year Questions (PYQs)",
                    "assignment": "Assignments",
                    "guide": "Study Materials",
                    "reference": "Study Materials"
                }
                folder_name = type_folder_map.get(resource_type, "Other Resources")
                cursor.execute(
                    "SELECT id FROM group_folders WHERE group_id = %s AND (name = %s OR name LIKE %s) LIMIT 1",
                    (group_id, folder_name, f"%{folder_name[:5]}%")
                )
                f_row = cursor.fetchone()
                if f_row:
                    target_folder_id = f_row["id"]
                else:
                    cursor.execute(
                        "SELECT id FROM group_folders WHERE group_id = %s ORDER BY is_default DESC, id ASC LIMIT 1",
                        (group_id,)
                    )
                    any_f = cursor.fetchone()
                    if any_f:
                        target_folder_id = any_f["id"]

            cursor.execute(
                """
                INSERT INTO group_resources 
                (group_id, folder_id, user_id, title, description, resource_type, subject_name, module_unit, topic_name, file_name, original_filename, file_size, mime_type)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (group_id, target_folder_id, user_id, title, description, resource_type, subject_name, module_unit, topic_name, stored_filename, orig_filename, file_size, mime_type)
            )
            resource_id = cursor.lastrowid
            conn.commit()

        log_group_activity(group_id, user_id, "uploaded_resource", f"Uploaded {resource_type.upper()}: '{title}'")

        resource_payload = {
            "id": resource_id,
            "resource_id": resource_id,
            "folder_id": target_folder_id,
            "title": title,
            "filename": orig_filename,
            "file_size": file_size,
            "resource_type": resource_type
        }
        return True, {
            "message": "Resource uploaded successfully!",
            "resource": resource_payload,
            **resource_payload
        }, 201
    except Exception as e:
        logger.exception("Resource upload failed: %s", e)
        if os.path.exists(destination_path):
            try:
                os.remove(destination_path)
            except Exception:
                pass
        return False, "Failed to upload resource", 500


def list_group_resources(
    group_id: int,
    user_id: int,
    resource_type: Optional[str] = None,
    subject: Optional[str] = None,
    search: str = "",
    sort_by: str = "newest",
    folder_id: Optional[int] = None
) -> Tuple[bool, Any, int]:
    """Retrieve shared resources for a group with like/bookmark status and folder details."""
    role = get_user_group_role(group_id, user_id)
    if not role:
        # Check if group is public
        with get_cursor(dictionary=True) as (cursor, _):
            cursor.execute("SELECT privacy FROM study_groups WHERE id = %s", (group_id,))
            g = cursor.fetchone()
            if not g or g["privacy"] != "public":
                return False, "Unauthorized", 403

    try:
        with get_cursor(dictionary=True) as (cursor, _):
            query = """
                SELECT 
                    r.id, r.group_id, r.folder_id, r.user_id, r.title, r.description, r.resource_type,
                    r.subject_name, r.module_unit, r.topic_name, r.original_filename,
                    r.file_size, r.mime_type, r.download_count, r.likes_count, r.created_at,
                    u.name AS uploader_name,
                    gf.name AS folder_name, gf.icon AS folder_icon,
                    (SELECT COUNT(*) FROM group_resource_comments c WHERE c.resource_id = r.id) AS comments_count,
                    EXISTS(SELECT 1 FROM group_resource_likes l WHERE l.resource_id = r.id AND l.user_id = %s) AS is_liked,
                    EXISTS(SELECT 1 FROM group_resource_bookmarks b WHERE b.resource_id = r.id AND b.user_id = %s) AS is_bookmarked
                FROM group_resources r
                JOIN users u ON r.user_id = u.id
                LEFT JOIN group_folders gf ON r.folder_id = gf.id
                WHERE r.group_id = %s
            """
            params = [user_id, user_id, group_id]

            if folder_id is not None:
                try:
                    f_id = int(folder_id)
                    query += " AND r.folder_id = %s"
                    params.append(f_id)
                except (ValueError, TypeError):
                    pass

            if resource_type and resource_type != "all":
                query += " AND r.resource_type = %s"
                params.append(resource_type)

            if subject and subject.strip():
                query += " AND r.subject_name LIKE %s"
                params.append(f"%{subject.strip()}%")

            if search and search.strip():
                query += " AND (r.title LIKE %s OR r.description LIKE %s OR r.topic_name LIKE %s)"
                term = f"%{search.strip()}%"
                params.extend([term, term, term])

            if sort_by in ("oldest", "date_asc"):
                query += " ORDER BY r.created_at ASC"
            elif sort_by in ("name", "name_asc", "title"):
                query += " ORDER BY r.title ASC"
            elif sort_by in ("name_desc", "title_desc"):
                query += " ORDER BY r.title DESC"
            elif sort_by in ("size", "size_desc"):
                query += " ORDER BY r.file_size DESC"
            elif sort_by in ("size_asc",):
                query += " ORDER BY r.file_size ASC"
            elif sort_by == "downloads":
                query += " ORDER BY r.download_count DESC, r.created_at DESC"
            elif sort_by == "likes":
                query += " ORDER BY r.likes_count DESC, r.created_at DESC"
            else:
                query += " ORDER BY r.created_at DESC"

            cursor.execute(query, tuple(params))
            resources = cursor.fetchall()

        for r in resources:
            if r.get("created_at"):
                r["created_at"] = r["created_at"].isoformat()
            r["is_liked"] = bool(r.get("is_liked"))
            r["is_bookmarked"] = bool(r.get("is_bookmarked"))

        return True, {"resources": resources}, 200
    except Exception as e:
        logger.exception("Failed to list group resources: %s", e)
        return False, "Failed to retrieve resources", 500


def get_resource_file_info(resource_id: int, user_id: int) -> Tuple[bool, Any, int]:
    """Retrieve verified file path and metadata for preview or download."""
    try:
        with get_cursor(dictionary=True) as (cursor, conn):
            cursor.execute(
                """
                SELECT r.id, r.group_id, r.file_name, r.original_filename, r.mime_type, r.download_count, g.privacy
                FROM group_resources r
                JOIN study_groups g ON r.group_id = g.id
                WHERE r.id = %s
                """,
                (resource_id,)
            )
            res = cursor.fetchone()
            if not res:
                return False, "Resource not found", 404

            role = get_user_group_role(res["group_id"], user_id)
            if not role and res["privacy"] == "private":
                return False, "Unauthorized: Access to this private resource is restricted to group members", 403

            group_folder = os.path.join(Config.GROUP_RESOURCES_FOLDER, str(res["group_id"]))
            file_path = os.path.join(group_folder, res["file_name"])

            if not os.path.exists(file_path):
                return False, "The requested file is no longer available on disk", 404

            # Increment download count
            cursor.execute("UPDATE group_resources SET download_count = download_count + 1 WHERE id = %s", (resource_id,))
            conn.commit()

        return True, {
            "file_path": file_path,
            "filename": res["original_filename"],
            "mime_type": res["mime_type"],
            "group_folder": group_folder,
            "stored_filename": res["file_name"]
        }, 200
    except Exception as e:
        logger.exception("Failed to resolve resource file: %s", e)
        return False, "Failed to retrieve resource file", 500


def toggle_resource_like(resource_id: int, user_id: int) -> Tuple[bool, Any, int]:
    """Toggle like on a resource."""
    try:
        with get_cursor(dictionary=True) as (cursor, conn):
            cursor.execute("SELECT group_id FROM group_resources WHERE id = %s", (resource_id,))
            res = cursor.fetchone()
            if not res:
                return False, "Resource not found", 404

            role = get_user_group_role(res["group_id"], user_id)
            if not role:
                return False, "Unauthorized", 403

            cursor.execute(
                "SELECT id FROM group_resource_likes WHERE resource_id = %s AND user_id = %s",
                (resource_id, user_id)
            )
            like = cursor.fetchone()

            if like:
                cursor.execute("DELETE FROM group_resource_likes WHERE id = %s", (like["id"],))
                cursor.execute("UPDATE group_resources SET likes_count = GREATEST(0, likes_count - 1) WHERE id = %s", (resource_id,))
                liked = False
            else:
                cursor.execute(
                    "INSERT INTO group_resource_likes (resource_id, user_id) VALUES (%s, %s)",
                    (resource_id, user_id)
                )
                cursor.execute("UPDATE group_resources SET likes_count = likes_count + 1 WHERE id = %s", (resource_id,))
                liked = True

            cursor.execute("SELECT likes_count FROM group_resources WHERE id = %s", (resource_id,))
            new_count = cursor.fetchone()["likes_count"]
            conn.commit()

        return True, {"liked": liked, "likes_count": new_count}, 200
    except Exception as e:
        logger.exception("Failed to toggle resource like: %s", e)
        return False, "Failed to toggle like", 500


def toggle_resource_bookmark(resource_id: int, user_id: int) -> Tuple[bool, Any, int]:
    """Toggle bookmark on a resource."""
    try:
        with get_cursor(dictionary=True) as (cursor, conn):
            cursor.execute("SELECT group_id FROM group_resources WHERE id = %s", (resource_id,))
            res = cursor.fetchone()
            if not res:
                return False, "Resource not found", 404

            cursor.execute(
                "SELECT id FROM group_resource_bookmarks WHERE resource_id = %s AND user_id = %s",
                (resource_id, user_id)
            )
            bm = cursor.fetchone()

            if bm:
                cursor.execute("DELETE FROM group_resource_bookmarks WHERE id = %s", (bm["id"],))
                bookmarked = False
            else:
                cursor.execute(
                    "INSERT INTO group_resource_bookmarks (resource_id, user_id) VALUES (%s, %s)",
                    (resource_id, user_id)
                )
                bookmarked = True

            conn.commit()

        return True, {"bookmarked": bookmarked}, 200
    except Exception as e:
        logger.exception("Failed to toggle bookmark: %s", e)
        return False, "Failed to toggle bookmark", 500


def list_user_bookmarks(user_id: int) -> Tuple[bool, Any, int]:
    """Retrieve all bookmarked resources for a user across study groups."""
    try:
        with get_cursor(dictionary=True) as (cursor, _):
            query = """
                SELECT 
                    r.id, r.group_id, r.title, r.description, r.resource_type,
                    r.subject_name, r.original_filename, r.file_size, r.download_count,
                    r.likes_count, r.created_at, g.name AS group_name, u.name AS uploader_name,
                    TRUE AS is_bookmarked
                FROM group_resource_bookmarks b
                JOIN group_resources r ON b.resource_id = r.id
                JOIN study_groups g ON r.group_id = g.id
                JOIN users u ON r.user_id = u.id
                WHERE b.user_id = %s
                ORDER BY b.created_at DESC
            """
            cursor.execute(query, (user_id,))
            bookmarks = cursor.fetchall()

        for b in bookmarks:
            if b.get("created_at"):
                b["created_at"] = b["created_at"].isoformat()

        return True, {"bookmarks": bookmarks}, 200
    except Exception as e:
        logger.exception("Failed to list user bookmarks: %s", e)
        return False, "Failed to retrieve bookmarks", 500


def add_resource_comment(resource_id: int, user_id: int, comment_text: str) -> Tuple[bool, Any, int]:
    """Post a comment on a resource."""
    text = (comment_text or "").strip()
    if not text:
        return False, "Comment text cannot be empty", 400

    try:
        with get_cursor(dictionary=True) as (cursor, conn):
            cursor.execute("SELECT group_id FROM group_resources WHERE id = %s", (resource_id,))
            res = cursor.fetchone()
            if not res:
                return False, "Resource not found", 404

            role = get_user_group_role(res["group_id"], user_id)
            if not role:
                return False, "Unauthorized", 403

            cursor.execute(
                "INSERT INTO group_resource_comments (resource_id, user_id, comment_text) VALUES (%s, %s, %s)",
                (resource_id, user_id, text)
            )
            comment_id = cursor.lastrowid
            conn.commit()

        return True, {"message": "Comment posted", "comment_id": comment_id}, 201
    except Exception as e:
        logger.exception("Failed to add comment: %s", e)
        return False, "Failed to post comment", 500


def list_resource_comments(resource_id: int, user_id: int) -> Tuple[bool, Any, int]:
    """Retrieve comments for a resource."""
    try:
        with get_cursor(dictionary=True) as (cursor, _):
            cursor.execute("SELECT group_id FROM group_resources WHERE id = %s", (resource_id,))
            res = cursor.fetchone()
            if not res:
                return False, "Resource not found", 404

            query = """
                SELECT c.id, c.comment_text, c.created_at, c.user_id, u.name AS author_name, gm.role AS author_role
                FROM group_resource_comments c
                JOIN users u ON c.user_id = u.id
                LEFT JOIN group_members gm ON gm.group_id = %s AND gm.user_id = c.user_id
                WHERE c.resource_id = %s
                ORDER BY c.created_at ASC
            """
            cursor.execute(query, (res["group_id"], resource_id))
            comments = cursor.fetchall()

        for c in comments:
            if c.get("created_at"):
                c["created_at"] = c["created_at"].isoformat()

        return True, {"comments": comments}, 200
    except Exception as e:
        logger.exception("Failed to list resource comments: %s", e)
        return False, "Failed to retrieve comments", 500


def delete_group_resource(resource_id: int, user_id: int) -> Tuple[bool, Any, int]:
    """Delete a resource. Permitted for uploader or group owners/moderators."""
    try:
        with get_cursor(dictionary=True) as (cursor, conn):
            cursor.execute(
                "SELECT id, group_id, user_id, file_name, title FROM group_resources WHERE id = %s",
                (resource_id,)
            )
            res = cursor.fetchone()
            if not res:
                return False, "Resource not found", 404

            role = get_user_group_role(res["group_id"], user_id)
            if res["user_id"] != user_id and role not in ("owner", "moderator"):
                return False, "Unauthorized: Only the uploader or group leaders can delete this resource", 403

            cursor.execute("DELETE FROM group_resources WHERE id = %s", (resource_id,))
            conn.commit()

        # Delete file from disk
        file_path = os.path.join(Config.GROUP_RESOURCES_FOLDER, str(res["group_id"]), res["file_name"])
        if os.path.exists(file_path):
            try:
                os.remove(file_path)
            except Exception as fe:
                logger.warning("Could not remove resource file from disk: %s", fe)

        log_group_activity(res["group_id"], user_id, "deleted_resource", f"Deleted resource '{res['title']}'")

        return True, {"message": "Resource deleted successfully"}, 200
    except Exception as e:
        logger.exception("Failed to delete resource: %s", e)
        return False, "Failed to delete resource", 500
