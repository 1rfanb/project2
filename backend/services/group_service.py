"""
Group Service for Intelligent Exam Planner.
Manages student study groups, invitations, memberships, roles (Owner, Moderator, Member),
announcements, group discussions, and activity tracking with strict RBAC enforcement.
"""
import uuid
import time
import threading
import logging
from typing import Dict, Any, List, Optional, Tuple
from database.connection import get_cursor

logger = logging.getLogger(__name__)

# In-memory live chat presence & typing tracker:
# { group_id: { user_id: { "name": str, "last_seen": float, "typing_until": float } } }
_CHAT_PRESENCE_LOCK = threading.Lock()
_CHAT_PRESENCE: Dict[int, Dict[int, Dict[str, Any]]] = {}
_PRESENCE_TTL_SECONDS = 20.0

DEFAULT_GROUP_FOLDERS = [
    ("Notes", "Lecture notes, summary sheets, and class notes", "bi-journal-text"),
    ("Previous Year Questions (PYQs)", "University & board previous year question papers", "bi-file-earmark-text"),
    ("Model Question Papers", "Practice sample papers and mock tests", "bi-file-earmark-ruled"),
    ("Syllabus", "Official curriculum and syllabus breakdowns", "bi-list-columns-reverse"),
    ("Assignments", "Coursework assignments, homework, and problem sets", "bi-clipboard-check"),
    ("Study Materials", "Textbook chapters, reference books, and guides", "bi-book-half"),
    ("Important Questions", "High-yield topics and curated question banks", "bi-patch-question"),
    ("Other Resources", "General documents, cheat sheets, and references", "bi-folder-symlink"),
]


def generate_invitation_code() -> str:
    """Generate a clean, collision-free 8-character uppercase invitation code."""
    return uuid.uuid4().hex[:8].upper()


def get_user_group_role(group_id: int, user_id: int) -> Optional[str]:
    """Return active role of user in group ('owner', 'moderator', 'member') or None."""
    try:
        with get_cursor(dictionary=True) as (cursor, _):
            cursor.execute(
                "SELECT role FROM group_members WHERE group_id = %s AND user_id = %s AND status = 'active'",
                (group_id, user_id)
            )
            row = cursor.fetchone()
            return row["role"] if row else None
    except Exception as e:
        logger.error("Error checking group role: %s", e)
        return None


def log_group_activity(group_id: int, user_id: int, activity_type: str, description: str):
    """Record an audit trail event for group actions."""
    try:
        with get_cursor() as (cursor, conn):
            cursor.execute(
                """
                INSERT INTO group_activity (group_id, user_id, activity_type, description)
                VALUES (%s, %s, %s, %s)
                """,
                (group_id, user_id, activity_type, description)
            )
            conn.commit()
    except Exception as e:
        logger.warning("Failed to log group activity: %s", e)


def create_study_group(
    owner_id: int,
    name: str,
    description: str = "",
    subject_id: Optional[int] = None,
    privacy: str = "public",
    max_members: int = 50,
    image_url: Optional[str] = None
) -> Tuple[bool, Any, int]:
    """Create a new study group and assign creator as owner."""
    name = (name or "").strip()
    if not name or len(name) < 3:
        return False, "Group name must be at least 3 characters", 400

    privacy = "private" if privacy == "private" else "public"
    max_members = max(2, min(int(max_members or 50), 200))
    invitation_code = generate_invitation_code()

    try:
        with get_cursor(dictionary=True) as (cursor, conn):
            # Verify subject if provided
            if subject_id:
                cursor.execute("SELECT id FROM subjects WHERE id = %s", (subject_id,))
                if not cursor.fetchone():
                    subject_id = None

            # Insert study group
            cursor.execute(
                """
                INSERT INTO study_groups (name, description, subject_id, owner_id, invitation_code, privacy, max_members, image_url)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (name, description, subject_id, owner_id, invitation_code, privacy, max_members, image_url)
            )
            group_id = cursor.lastrowid

            # Add creator as Owner in group_members
            cursor.execute(
                """
                INSERT INTO group_members (group_id, user_id, role, status)
                VALUES (%s, %s, 'owner', 'active')
                """,
                (group_id, owner_id)
            )

            # Provision the 8 default folders for the new group
            for fname, fdesc, ficon in DEFAULT_GROUP_FOLDERS:
                cursor.execute(
                    """
                    INSERT INTO group_folders (group_id, name, description, icon, is_default, created_by)
                    VALUES (%s, %s, %s, %s, TRUE, %s)
                    """,
                    (group_id, fname, fdesc, ficon, owner_id)
                )

            conn.commit()

        log_group_activity(group_id, owner_id, "created_group", f"Created the study group '{name}'")

        group_payload = {
            "id": group_id,
            "group_id": group_id,
            "name": name,
            "description": description,
            "invitation_code": invitation_code,
            "invite_code": invitation_code,
            "privacy": privacy,
            "role": "owner"
        }
        return True, {
            "group": group_payload,
            **group_payload
        }, 201
    except Exception as e:
        logger.exception("Failed to create study group: %s", e)
        return False, f"Failed to create study group: {str(e)}", 500


def list_user_groups(user_id: int) -> Tuple[bool, Any, int]:
    """Retrieve all study groups where the user is an active member."""
    try:
        with get_cursor(dictionary=True) as (cursor, _):
            query = """
                SELECT 
                    g.id, g.name, g.description, g.invitation_code, g.privacy, g.max_members,
                    g.image_url, g.created_at,
                    s.name AS subject_name,
                    gm.role AS user_role, gm.joined_at,
                    u.name AS owner_name,
                    (SELECT COUNT(*) FROM group_members m WHERE m.group_id = g.id AND m.status = 'active') AS member_count,
                    (SELECT COUNT(*) FROM group_resources r WHERE r.group_id = g.id) AS resource_count
                FROM group_members gm
                JOIN study_groups g ON gm.group_id = g.id
                LEFT JOIN subjects s ON g.subject_id = s.id
                JOIN users u ON g.owner_id = u.id
                WHERE gm.user_id = %s AND gm.status = 'active'
                ORDER BY g.updated_at DESC
            """
            cursor.execute(query, (user_id,))
            groups = cursor.fetchall()

        for g in groups:
            if g.get("created_at"):
                g["created_at"] = g["created_at"].isoformat()
            if g.get("joined_at"):
                g["joined_at"] = g["joined_at"].isoformat()

        return True, {"groups": groups}, 200
    except Exception as e:
        logger.exception("Failed to list user groups: %s", e)
        return False, "Failed to retrieve user groups", 500


def discover_public_groups(user_id: int, search: str = "") -> Tuple[bool, Any, int]:
    """List public study groups available for discovery."""
    search_term = f"%{(search or '').strip()}%"
    try:
        with get_cursor(dictionary=True) as (cursor, _):
            query = """
                SELECT 
                    g.id, g.name, g.description, g.invitation_code, g.privacy, g.max_members,
                    g.image_url, g.created_at,
                    s.name AS subject_name,
                    u.name AS owner_name,
                    (SELECT COUNT(*) FROM group_members m WHERE m.group_id = g.id AND m.status = 'active') AS member_count,
                    (SELECT COUNT(*) FROM group_resources r WHERE r.group_id = g.id) AS resource_count,
                    (SELECT role FROM group_members m WHERE m.group_id = g.id AND m.user_id = %s AND m.status = 'active') AS user_role,
                    (SELECT status FROM group_join_requests jr WHERE jr.group_id = g.id AND jr.user_id = %s AND jr.status = 'pending' LIMIT 1) AS request_status
                FROM study_groups g
                LEFT JOIN subjects s ON g.subject_id = s.id
                JOIN users u ON g.owner_id = u.id
                WHERE g.privacy = 'public'
                  AND (g.name LIKE %s OR g.description LIKE %s OR s.name LIKE %s)
                ORDER BY member_count DESC, g.created_at DESC
                LIMIT 40
            """
            cursor.execute(query, (user_id, user_id, search_term, search_term, search_term))
            groups = cursor.fetchall()

        for g in groups:
            if g.get("created_at"):
                g["created_at"] = g["created_at"].isoformat()

        return True, {"groups": groups}, 200
    except Exception as e:
        logger.exception("Failed to discover public groups: %s", e)
        return False, "Failed to search public groups", 500


def get_group_details(group_id: int, user_id: int) -> Tuple[bool, Any, int]:
    """Retrieve full group details, verifying membership for private groups."""
    try:
        with get_cursor(dictionary=True) as (cursor, _):
            cursor.execute(
                """
                SELECT 
                    g.id, g.name, g.description, g.subject_id, g.owner_id, g.invitation_code,
                    g.privacy, g.max_members, g.image_url, g.created_at, g.updated_at,
                    s.name AS subject_name,
                    u.name AS owner_name, u.email AS owner_email,
                    (SELECT COUNT(*) FROM group_members m WHERE m.group_id = g.id AND m.status = 'active') AS member_count,
                    (SELECT COUNT(*) FROM group_resources r WHERE r.group_id = g.id) AS resource_count
                FROM study_groups g
                LEFT JOIN subjects s ON g.subject_id = s.id
                JOIN users u ON g.owner_id = u.id
                WHERE g.id = %s
                """,
                (group_id,)
            )
            group = cursor.fetchone()

            if not group:
                return False, "Study group not found", 404

            # Check user role
            cursor.execute(
                "SELECT role, status, joined_at FROM group_members WHERE group_id = %s AND user_id = %s",
                (group_id, user_id)
            )
            membership = cursor.fetchone()

            user_role = membership["role"] if membership and membership["status"] == "active" else None

            # Private group gatekeeping
            if group["privacy"] == "private" and not user_role:
                return False, "This study group is private. You must join or request access to view details.", 403

            # Format timestamps
            if group.get("created_at"):
                group["created_at"] = group["created_at"].isoformat()
            if group.get("updated_at"):
                group["updated_at"] = group["updated_at"].isoformat()

            group["user_role"] = user_role

        return True, {"group": group}, 200
    except Exception as e:
        logger.exception("Failed to fetch group details: %s", e)
        return False, "Failed to retrieve group details", 500


def join_group_by_code(user_id: int, invitation_code: str) -> Tuple[bool, Any, int]:
    """Join a study group directly using its unique invitation code."""
    code = (invitation_code or "").strip().upper()
    if not code:
        return False, "Invitation code is required", 400

    try:
        with get_cursor(dictionary=True) as (cursor, conn):
            cursor.execute("SELECT id, name, max_members, privacy FROM study_groups WHERE invitation_code = %s", (code,))
            group = cursor.fetchone()
            if not group:
                return False, "Invalid or unrecognized invitation code", 404

            group_id = group["id"]

            # Check existing membership
            cursor.execute("SELECT role, status FROM group_members WHERE group_id = %s AND user_id = %s", (group_id, user_id))
            existing = cursor.fetchone()
            if existing and existing["status"] == "active":
                return True, {"message": "You are already a member of this study group", "group_id": group_id}, 200

            # Check capacity
            cursor.execute("SELECT COUNT(*) AS count FROM group_members WHERE group_id = %s AND status = 'active'", (group_id,))
            current_count = cursor.fetchone()["count"]
            if current_count >= group["max_members"]:
                return False, "This study group has reached its maximum member capacity", 400

            if existing:
                cursor.execute(
                    "UPDATE group_members SET status = 'active', role = 'member', joined_at = CURRENT_TIMESTAMP WHERE group_id = %s AND user_id = %s",
                    (group_id, user_id)
                )
            else:
                cursor.execute(
                    "INSERT INTO group_members (group_id, user_id, role, status) VALUES (%s, %s, 'member', 'active')",
                    (group_id, user_id)
                )

            # Auto-resolve any pending join request
            cursor.execute(
                "UPDATE group_join_requests SET status = 'approved', resolved_at = CURRENT_TIMESTAMP WHERE group_id = %s AND user_id = %s AND status = 'pending'",
                (group_id, user_id)
            )

            conn.commit()

        log_group_activity(group_id, user_id, "joined", "Joined the study group via invitation code")

        return True, {
            "message": f"Successfully joined '{group['name']}'!",
            "group_id": group_id,
            "name": group["name"]
        }, 200
    except Exception as e:
        logger.exception("Failed to join group by code: %s", e)
        return False, "Failed to join study group", 500


def request_access_to_group(user_id: int, group_id: int) -> Tuple[bool, Any, int]:
    """Submit a join request for a private study group."""
    try:
        with get_cursor(dictionary=True) as (cursor, conn):
            cursor.execute("SELECT id, name, privacy, max_members FROM study_groups WHERE id = %s", (group_id,))
            group = cursor.fetchone()
            if not group:
                return False, "Study group not found", 404

            # Check if already active member
            cursor.execute("SELECT status FROM group_members WHERE group_id = %s AND user_id = %s", (group_id, user_id))
            m = cursor.fetchone()
            if m and m["status"] == "active":
                return True, {"message": "You are already an active member of this group"}, 200

            # If public, auto-join
            if group["privacy"] == "public":
                return join_group_by_code(user_id, group.get("invitation_code") or "")

            # Check existing pending request
            cursor.execute("SELECT id, status FROM group_join_requests WHERE group_id = %s AND user_id = %s", (group_id, user_id))
            req = cursor.fetchone()
            if req and req["status"] == "pending":
                return True, {"message": "Your join request is already pending approval by group leaders"}, 200

            cursor.execute(
                "INSERT INTO group_join_requests (group_id, user_id, status) VALUES (%s, %s, 'pending')",
                (group_id, user_id)
            )
            conn.commit()

        log_group_activity(group_id, user_id, "requested_access", "Requested to join the private group")

        return True, {"message": "Join request submitted. A group owner or moderator will review it."}, 201
    except Exception as e:
        logger.exception("Failed to submit join request: %s", e)
        return False, "Failed to submit join request", 500


def list_group_join_requests(group_id: int, reviewer_id: int) -> Tuple[bool, Any, int]:
    """List pending join requests for owners and moderators."""
    role = get_user_group_role(group_id, reviewer_id)
    if role not in ("owner", "moderator"):
        return False, "Unauthorized: Only owners and moderators can review join requests", 403

    try:
        with get_cursor(dictionary=True) as (cursor, _):
            query = """
                SELECT jr.id, jr.user_id, u.name, u.email, jr.created_at
                FROM group_join_requests jr
                JOIN users u ON jr.user_id = u.id
                WHERE jr.group_id = %s AND jr.status = 'pending'
                ORDER BY jr.created_at ASC
            """
            cursor.execute(query, (group_id,))
            requests = cursor.fetchall()

        for r in requests:
            if r.get("created_at"):
                r["created_at"] = r["created_at"].isoformat()

        return True, {"requests": requests}, 200
    except Exception as e:
        logger.exception("Failed to list join requests: %s", e)
        return False, "Failed to retrieve join requests", 500


def resolve_group_join_request(group_id: int, request_id: int, reviewer_id: int, action: str) -> Tuple[bool, Any, int]:
    """Approve or reject a join request."""
    role = get_user_group_role(group_id, reviewer_id)
    if role not in ("owner", "moderator"):
        return False, "Unauthorized: Only owners and moderators can resolve join requests", 403

    action = action.lower()
    if action not in ("approve", "reject"):
        return False, "Action must be 'approve' or 'reject'", 400

    try:
        with get_cursor(dictionary=True) as (cursor, conn):
            cursor.execute("SELECT id, user_id, status FROM group_join_requests WHERE id = %s AND group_id = %s", (request_id, group_id))
            req = cursor.fetchone()
            if not req:
                return False, "Join request not found", 404

            target_user_id = req["user_id"]
            new_status = "approved" if action == "approve" else "rejected"

            cursor.execute(
                "UPDATE group_join_requests SET status = %s, resolved_at = CURRENT_TIMESTAMP, resolved_by = %s WHERE id = %s",
                (new_status, reviewer_id, request_id)
            )

            if action == "approve":
                cursor.execute(
                    """
                    INSERT INTO group_members (group_id, user_id, role, status)
                    VALUES (%s, %s, 'member', 'active')
                    ON DUPLICATE KEY UPDATE status = 'active', role = 'member'
                    """,
                    (group_id, target_user_id)
                )

            conn.commit()

        log_group_activity(group_id, reviewer_id, "resolved_request", f"{action.capitalize()}d membership request for user #{target_user_id}")

        return True, {"message": f"Join request {action}d successfully"}, 200
    except Exception as e:
        logger.exception("Failed to resolve join request: %s", e)
        return False, "Failed to resolve join request", 500


def list_group_members(group_id: int, requester_id: int) -> Tuple[bool, Any, int]:
    """List members of a group with their roles."""
    role = get_user_group_role(group_id, requester_id)
    if not role:
        # Check if group is public
        with get_cursor(dictionary=True) as (cursor, _):
            cursor.execute("SELECT privacy FROM study_groups WHERE id = %s", (group_id,))
            g = cursor.fetchone()
            if not g or g["privacy"] != "public":
                return False, "Unauthorized access", 403

    try:
        with get_cursor(dictionary=True) as (cursor, _):
            query = """
                SELECT gm.id, gm.user_id, u.name, u.email, gm.role, gm.joined_at
                FROM group_members gm
                JOIN users u ON gm.user_id = u.id
                WHERE gm.group_id = %s AND gm.status = 'active'
                ORDER BY 
                    CASE gm.role 
                        WHEN 'owner' THEN 1 
                        WHEN 'moderator' THEN 2 
                        ELSE 3 
                    END,
                    gm.joined_at ASC
            """
            cursor.execute(query, (group_id,))
            members = cursor.fetchall()

        for m in members:
            if m.get("joined_at"):
                m["joined_at"] = m["joined_at"].isoformat()

        return True, {"members": members}, 200
    except Exception as e:
        logger.exception("Failed to list group members: %s", e)
        return False, "Failed to retrieve members", 500


def update_member_role(group_id: int, target_user_id: int, new_role: str, actor_id: int) -> Tuple[bool, Any, int]:
    """Change member role. Only the group Owner can promote to moderator or demote."""
    actor_role = get_user_group_role(group_id, actor_id)
    if actor_role != "owner":
        return False, "Unauthorized: Only the group owner can assign roles", 403

    if target_user_id == actor_id:
        return False, "Cannot modify your own owner role", 400

    if new_role not in ("moderator", "member"):
        return False, "Role must be 'moderator' or 'member'", 400

    try:
        with get_cursor() as (cursor, conn):
            cursor.execute(
                "UPDATE group_members SET role = %s WHERE group_id = %s AND user_id = %s AND status = 'active'",
                (new_role, group_id, target_user_id)
            )
            conn.commit()

        log_group_activity(group_id, actor_id, "role_change", f"Changed role of user #{target_user_id} to {new_role}")

        return True, {"message": f"Member role updated to {new_role}"}, 200
    except Exception as e:
        logger.exception("Failed to update member role: %s", e)
        return False, "Failed to update role", 500


def remove_group_member(group_id: int, target_user_id: int, actor_id: int) -> Tuple[bool, Any, int]:
    """Remove a member from the group or leave the group."""
    actor_role = get_user_group_role(group_id, actor_id)
    target_role = get_user_group_role(group_id, target_user_id)

    if not actor_role:
        return False, "Unauthorized: You are not a member of this group", 403

    # Self-leaving
    if target_user_id == actor_id:
        if actor_role == "owner":
            return False, "Owners cannot leave the group directly. Please transfer ownership or delete the group.", 400
    else:
        # Removing another user
        if actor_role not in ("owner", "moderator"):
            return False, "Unauthorized: Only owners and moderators can remove members", 403
        if target_role == "owner":
            return False, "Cannot remove the group owner", 403
        if actor_role == "moderator" and target_role == "moderator":
            return False, "Moderators cannot remove other moderators", 403

    try:
        with get_cursor() as (cursor, conn):
            cursor.execute(
                "DELETE FROM group_members WHERE group_id = %s AND user_id = %s",
                (group_id, target_user_id)
            )
            conn.commit()

        action_desc = "Left the group" if target_user_id == actor_id else f"Removed user #{target_user_id} from group"
        log_group_activity(group_id, actor_id, "member_left", action_desc)

        return True, {"message": "Member removed successfully"}, 200
    except Exception as e:
        logger.exception("Failed to remove member: %s", e)
        return False, "Failed to remove member", 500


def post_announcement(group_id: int, user_id: int, title: str, content: str) -> Tuple[bool, Any, int]:
    """Create a new group announcement (Owners & Moderators only)."""
    role = get_user_group_role(group_id, user_id)
    if role not in ("owner", "moderator"):
        return False, "Unauthorized: Only owners and moderators can post announcements", 403

    title = (title or "").strip()
    content = (content or "").strip()
    if not title or not content:
        return False, "Title and announcement content are required", 400

    try:
        with get_cursor() as (cursor, conn):
            cursor.execute(
                "INSERT INTO group_announcements (group_id, user_id, title, content) VALUES (%s, %s, %s, %s)",
                (group_id, user_id, title, content)
            )
            conn.commit()

        log_group_activity(group_id, user_id, "announcement", f"Posted announcement: '{title}'")

        return True, {"message": "Announcement posted successfully"}, 201
    except Exception as e:
        logger.exception("Failed to post announcement: %s", e)
        return False, "Failed to post announcement", 500


def list_announcements(group_id: int, user_id: int) -> Tuple[bool, Any, int]:
    """Retrieve announcements for active members."""
    role = get_user_group_role(group_id, user_id)
    if not role:
        return False, "Unauthorized", 403

    try:
        with get_cursor(dictionary=True) as (cursor, _):
            query = """
                SELECT ga.id, ga.title, ga.content, ga.created_at, u.name AS author_name, gm.role AS author_role
                FROM group_announcements ga
                JOIN users u ON ga.user_id = u.id
                LEFT JOIN group_members gm ON ga.group_id = gm.group_id AND ga.user_id = gm.user_id
                WHERE ga.group_id = %s
                ORDER BY ga.created_at DESC
                LIMIT 20
            """
            cursor.execute(query, (group_id,))
            announcements = cursor.fetchall()

        for a in announcements:
            if a.get("created_at"):
                a["created_at"] = a["created_at"].isoformat()

        return True, {"announcements": announcements}, 200
    except Exception as e:
        logger.exception("Failed to list announcements: %s", e)
        return False, "Failed to retrieve announcements", 500


def _touch_chat_presence(group_id: int, user_id: int, user_name: Optional[str] = None, is_typing: bool = False) -> List[Dict[str, Any]]:
    """Update live chat presence for user and return currently online members."""
    now = time.time()
    if not user_name:
        try:
            with get_cursor(dictionary=True) as (cursor, _):
                cursor.execute("SELECT name FROM users WHERE id = %s", (user_id,))
                row = cursor.fetchone()
                user_name = row["name"] if row else f"Member {user_id}"
        except Exception:
            user_name = f"Member {user_id}"

    with _CHAT_PRESENCE_LOCK:
        grp_map = _CHAT_PRESENCE.setdefault(int(group_id), {})
        prev = grp_map.get(int(user_id), {})
        typing_until = (now + 4.0) if is_typing else prev.get("typing_until", 0.0)
        grp_map[int(user_id)] = {
            "user_id": int(user_id),
            "name": user_name,
            "last_seen": now,
            "typing_until": typing_until,
        }
        # Prune stale members
        stale = [uid for uid, info in grp_map.items() if now - info["last_seen"] > _PRESENCE_TTL_SECONDS]
        for uid in stale:
            grp_map.pop(uid, None)
        return [
            {
                "user_id": info["user_id"],
                "name": info["name"],
                "typing": info["typing_until"] > now,
            }
            for info in grp_map.values()
        ]


def set_chat_typing(group_id: int, user_id: int, is_typing: bool = True) -> Tuple[bool, Any, int]:
    """Update typing status for a member in group live chat."""
    role = get_user_group_role(group_id, user_id)
    if not role:
        return False, "Unauthorized", 403
    online = _touch_chat_presence(group_id, user_id, is_typing=is_typing)
    return True, {"online_members": online, "online_count": len(online)}, 200


def post_discussion_message(group_id: int, user_id: int, message: str) -> Tuple[bool, Any, int]:
    """Post a message in group discussion live chat room."""
    role = get_user_group_role(group_id, user_id)
    if not role:
        return False, "Unauthorized: You must be an active member to post in discussions", 403

    msg = (message or "").strip()
    if not msg:
        return False, "Message content cannot be empty", 400

    try:
        with get_cursor(dictionary=True) as (cursor, conn):
            cursor.execute(
                "INSERT INTO group_discussions (group_id, user_id, message) VALUES (%s, %s, %s)",
                (group_id, user_id, msg)
            )
            new_id = cursor.lastrowid
            conn.commit()

            cursor.execute(
                """
                SELECT gd.id, gd.message, gd.created_at, gd.user_id, u.name AS sender_name, gm.role AS sender_role
                FROM group_discussions gd
                JOIN users u ON gd.user_id = u.id
                LEFT JOIN group_members gm ON gd.group_id = gm.group_id AND gd.user_id = gm.user_id
                WHERE gd.id = %s
                """,
                (new_id,),
            )
            created_msg = cursor.fetchone()

        if created_msg and created_msg.get("created_at"):
            created_msg["created_at"] = created_msg["created_at"].isoformat()

        _touch_chat_presence(group_id, user_id, user_name=(created_msg or {}).get("sender_name"), is_typing=False)

        return True, {"message": "Message sent", "chat_message": created_msg}, 201
    except Exception as e:
        logger.exception("Failed to post discussion message: %s", e)
        return False, "Failed to send message", 500


def list_discussion_messages(group_id: int, user_id: int, limit: int = 50, after_id: Optional[int] = None) -> Tuple[bool, Any, int]:
    """Retrieve discussion messages (supports incremental polling via after_id) and online presence."""
    role = get_user_group_role(group_id, user_id)
    if not role:
        return False, "Unauthorized", 403

    try:
        online = _touch_chat_presence(group_id, user_id)
        safe_limit = max(10, min(int(limit or 50), 100))
        with get_cursor(dictionary=True) as (cursor, _):
            if after_id is not None and int(after_id) > 0:
                query = """
                    SELECT gd.id, gd.message, gd.created_at, gd.user_id, u.name AS sender_name, gm.role AS sender_role
                    FROM group_discussions gd
                    JOIN users u ON gd.user_id = u.id
                    LEFT JOIN group_members gm ON gd.group_id = gm.group_id AND gd.user_id = gm.user_id
                    WHERE gd.group_id = %s AND gd.id > %s
                    ORDER BY gd.id ASC
                    LIMIT %s
                """
                cursor.execute(query, (group_id, int(after_id), safe_limit))
                messages = cursor.fetchall()
            else:
                query = """
                    SELECT gd.id, gd.message, gd.created_at, gd.user_id, u.name AS sender_name, gm.role AS sender_role
                    FROM group_discussions gd
                    JOIN users u ON gd.user_id = u.id
                    LEFT JOIN group_members gm ON gd.group_id = gm.group_id AND gd.user_id = gm.user_id
                    WHERE gd.group_id = %s
                    ORDER BY gd.id DESC
                    LIMIT %s
                """
                cursor.execute(query, (group_id, safe_limit))
                messages = list(reversed(cursor.fetchall()))

        for m in messages:
            if m.get("created_at"):
                m["created_at"] = m["created_at"].isoformat()

        return True, {
            "messages": messages,
            "online_members": online,
            "online_count": len(online),
        }, 200
    except Exception as e:
        logger.exception("Failed to list discussion messages: %s", e)
        return False, "Failed to retrieve messages", 500


def get_group_activity_feed(group_id: int, user_id: int, limit: int = 20) -> Tuple[bool, Any, int]:
    """Retrieve activity log feed for a group."""
    role = get_user_group_role(group_id, user_id)
    if not role:
        return False, "Unauthorized", 403

    try:
        with get_cursor(dictionary=True) as (cursor, _):
            query = """
                SELECT ga.id, ga.activity_type, ga.description, ga.created_at, u.name AS user_name
                FROM group_activity ga
                JOIN users u ON ga.user_id = u.id
                WHERE ga.group_id = %s
                ORDER BY ga.created_at DESC
                LIMIT %s
            """
            cursor.execute(query, (group_id, max(5, min(int(limit or 20), 50))))
            activities = cursor.fetchall()

        for a in activities:
            if a.get("created_at"):
                a["created_at"] = a["created_at"].isoformat()

        return True, {"activities": activities}, 200
    except Exception as e:
        logger.exception("Failed to fetch activity feed: %s", e)
        return False, "Failed to retrieve activities", 500


def join_public_group(user_id: int, group_id: int) -> Tuple[bool, Any, int]:
    """Join an open/public study group directly."""
    try:
        with get_cursor(dictionary=True) as (cursor, conn):
            cursor.execute("SELECT id, name, privacy, max_members FROM study_groups WHERE id = %s", (group_id,))
            group = cursor.fetchone()
            if not group:
                return False, "Study group not found", 404

            if group["privacy"] == "private":
                return False, "This is a private group. Please use an invitation code or request access.", 403

            cursor.execute("SELECT id, status FROM group_members WHERE group_id = %s AND user_id = %s", (group_id, user_id))
            existing = cursor.fetchone()
            if existing:
                if existing["status"] == "active":
                    return True, {"message": "You are already a member of this group", "group_id": group_id}, 200
                elif existing["status"] == "banned":
                    return False, "You have been banned from this group", 403
                else:
                    cursor.execute("UPDATE group_members SET status = 'active' WHERE id = %s", (existing["id"],))
                    conn.commit()
                    log_group_activity(group_id, user_id, "rejoined_group", "Rejoined the study group")
                    return True, {"message": "Rejoined group successfully", "group_id": group_id}, 200

            cursor.execute("SELECT COUNT(*) AS count FROM group_members WHERE group_id = %s AND status = 'active'", (group_id,))
            cnt = cursor.fetchone()["count"]
            if cnt >= group["max_members"]:
                return False, "This group has reached its maximum member capacity", 400

            cursor.execute(
                "INSERT INTO group_members (group_id, user_id, role, status) VALUES (%s, %s, 'member', 'active')",
                (group_id, user_id)
            )
            conn.commit()

        log_group_activity(group_id, user_id, "joined_group", "Joined the study group")
        return True, {"message": "Joined group successfully!", "group_id": group_id, "name": group["name"]}, 200
    except Exception as e:
        logger.exception("Failed to join public group: %s", e)
        return False, "Failed to join group", 500


def leave_study_group(user_id: int, group_id: int) -> Tuple[bool, Any, int]:
    """Leave a study group."""
    try:
        with get_cursor(dictionary=True) as (cursor, conn):
            cursor.execute("SELECT id, role, status FROM group_members WHERE group_id = %s AND user_id = %s", (group_id, user_id))
            m = cursor.fetchone()
            if not m or m["status"] != "active":
                return False, "You are not an active member of this group", 400

            if m["role"] == "owner":
                cursor.execute("SELECT COUNT(*) AS count FROM group_members WHERE group_id = %s AND user_id != %s AND status = 'active'", (group_id, user_id))
                other_members = cursor.fetchone()["count"]
                if other_members > 0:
                    return False, "Group owner cannot leave while other members remain. Please transfer ownership or delete the group.", 400

            cursor.execute("DELETE FROM group_members WHERE id = %s", (m["id"],))
            conn.commit()

        log_group_activity(group_id, user_id, "left_group", "Left the study group")
        return True, {"message": "You have left the study group"}, 200
    except Exception as e:
        logger.exception("Failed to leave study group: %s", e)
        return False, "Failed to leave group", 500


def create_group_exam(
    group_id: int,
    user_id: int,
    subject_name: str,
    exam_date: str,
    exam_time: Optional[str] = None,
    description: str = "",
    remind_days_before: int = 1
) -> Tuple[bool, Any, int]:
    """Schedule an upcoming exam for a study group."""
    role = get_user_group_role(group_id, user_id)
    if not role:
        return False, "Unauthorized: You must be a group member to schedule exams", 403

    subj = (subject_name or "").strip()
    if not subj:
        return False, "Subject name is required", 400

    if not exam_date:
        return False, "Exam date is required", 400

    remind_days = max(0, min(int(remind_days_before or 1), 30))

    try:
        with get_cursor() as (cursor, conn):
            cursor.execute(
                """
                INSERT INTO group_exams (group_id, created_by, subject_name, exam_date, exam_time, description, remind_days_before)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (group_id, user_id, subj, exam_date, exam_time if exam_time else None, description, remind_days)
            )
            exam_id = cursor.lastrowid
            conn.commit()

        log_group_activity(group_id, user_id, "scheduled_exam", f"Scheduled group exam: '{subj}' on {exam_date}")

        return True, {
            "message": "Group exam scheduled successfully!",
            "exam": {
                "id": exam_id,
                "group_id": group_id,
                "subject_name": subj,
                "exam_date": str(exam_date),
                "exam_time": str(exam_time) if exam_time else None,
                "description": description,
                "remind_days_before": remind_days
            }
        }, 201
    except Exception as e:
        logger.exception("Failed to schedule group exam: %s", e)
        return False, "Failed to schedule group exam", 500


def list_group_exams(group_id: int, user_id: int) -> Tuple[bool, Any, int]:
    """Retrieve all upcoming and past exams for a study group."""
    role = get_user_group_role(group_id, user_id)
    if not role:
        return False, "Unauthorized", 403

    try:
        with get_cursor(dictionary=True) as (cursor, _):
            query = """
                SELECT 
                    ge.id, ge.group_id, ge.created_by, ge.subject_name, 
                    ge.exam_date, ge.exam_time, ge.description, ge.remind_days_before, ge.created_at,
                    u.name AS creator_name,
                    DATEDIFF(ge.exam_date, CURRENT_DATE()) AS days_left
                FROM group_exams ge
                JOIN users u ON ge.created_by = u.id
                WHERE ge.group_id = %s
                ORDER BY ge.exam_date ASC
            """
            cursor.execute(query, (group_id,))
            exams = cursor.fetchall()

        for ex in exams:
            if ex.get("exam_date"):
                ex["exam_date"] = str(ex["exam_date"])
            if ex.get("exam_time"):
                ex["exam_time"] = str(ex["exam_time"])
            if ex.get("created_at"):
                ex["created_at"] = ex["created_at"].isoformat()

            days = ex.get("days_left")
            if days is not None:
                if days < 0:
                    ex["countdown_label"] = "Past Exam"
                    ex["is_urgent"] = False
                elif days == 0:
                    ex["countdown_label"] = "Exam Today!"
                    ex["is_urgent"] = True
                elif days == 1:
                    ex["countdown_label"] = "Tomorrow!"
                    ex["is_urgent"] = True
                else:
                    ex["countdown_label"] = f"In {days} days"
                    ex["is_urgent"] = (days <= 3)

        return True, {"exams": exams}, 200
    except Exception as e:
        logger.exception("Failed to list group exams: %s", e)
        return False, "Failed to retrieve group exams", 500


def delete_group_exam(group_id: int, exam_id: int, user_id: int) -> Tuple[bool, Any, int]:
    """Delete a scheduled group exam (Creator or Group Owner/Mod only)."""
    role = get_user_group_role(group_id, user_id)
    if not role:
        return False, "Unauthorized", 403

    try:
        with get_cursor(dictionary=True) as (cursor, conn):
            cursor.execute("SELECT created_by, subject_name FROM group_exams WHERE id = %s AND group_id = %s", (exam_id, group_id))
            ex = cursor.fetchone()
            if not ex:
                return False, "Exam not found", 404

            if ex["created_by"] != user_id and role not in ("owner", "moderator"):
                return False, "Permission denied: Only the creator or group moderators can delete this exam", 403

            cursor.execute("DELETE FROM group_exams WHERE id = %s", (exam_id,))
            conn.commit()

        log_group_activity(group_id, user_id, "deleted_exam", f"Removed group exam for '{ex['subject_name']}'")
        return True, {"message": "Group exam deleted successfully"}, 200
    except Exception as e:
        logger.exception("Failed to delete group exam: %s", e)
        return False, "Failed to delete exam", 500


# ============================================================
# Group Folders Management
# ============================================================

def list_group_folders(group_id: int, user_id: int) -> Tuple[bool, Any, int]:
    """Retrieve all folders for a group along with file counts and total sizes."""
    role = get_user_group_role(group_id, user_id)
    if not role:
        with get_cursor(dictionary=True) as (cursor, _):
            cursor.execute("SELECT privacy FROM study_groups WHERE id = %s", (group_id,))
            g = cursor.fetchone()
            if not g:
                return False, "Study group not found", 404
            if g["privacy"] == "private":
                return False, "Unauthorized: Access to this private group is restricted to members", 403

    try:
        with get_cursor(dictionary=True) as (cursor, conn):
            # Ensure default folders exist (self-healing for any group)
            cursor.execute("SELECT COUNT(*) AS cnt FROM group_folders WHERE group_id = %s", (group_id,))
            cnt_row = cursor.fetchone()
            if not cnt_row or cnt_row["cnt"] == 0:
                for fname, fdesc, ficon in DEFAULT_GROUP_FOLDERS:
                    cursor.execute(
                        """
                        INSERT INTO group_folders (group_id, name, description, icon, is_default, created_by)
                        VALUES (%s, %s, %s, %s, TRUE, %s)
                        """,
                        (group_id, fname, fdesc, ficon, user_id)
                    )
                conn.commit()

            query = """
                SELECT 
                    f.id, f.group_id, f.name, f.description, f.icon, f.is_default, f.created_by, f.created_at,
                    u.name AS creator_name,
                    COUNT(r.id) AS file_count,
                    COALESCE(SUM(r.file_size), 0) AS total_size_bytes
                FROM group_folders f
                LEFT JOIN users u ON f.created_by = u.id
                LEFT JOIN group_resources r ON f.id = r.folder_id
                WHERE f.group_id = %s
                GROUP BY f.id, f.group_id, f.name, f.description, f.icon, f.is_default, f.created_by, f.created_at, u.name
                ORDER BY f.is_default DESC, f.id ASC
            """
            cursor.execute(query, (group_id,))
            folders = cursor.fetchall()

        for f in folders:
            if f.get("created_at"):
                f["created_at"] = f["created_at"].isoformat()
            f["is_default"] = bool(f.get("is_default"))
            f["file_count"] = int(f.get("file_count") or 0)
            f["total_size_bytes"] = int(f.get("total_size_bytes") or 0)

        return True, {"folders": folders, "group_id": group_id}, 200
    except Exception as e:
        logger.exception("Failed to list group folders: %s", e)
        return False, "Failed to retrieve group folders", 500


def create_custom_folder(
    group_id: int,
    user_id: int,
    name: str,
    description: str = "",
    icon: str = "bi-folder"
) -> Tuple[bool, Any, int]:
    """Create a new custom folder inside a study group."""
    role = get_user_group_role(group_id, user_id)
    if not role:
        return False, "Unauthorized: Only active group members can create folders", 403

    name = (name or "").strip()
    if not name or len(name) < 2 or len(name) > 100:
        return False, "Folder name must be between 2 and 100 characters", 400

    icon = (icon or "bi-folder").strip()

    try:
        with get_cursor(dictionary=True) as (cursor, conn):
            cursor.execute(
                "SELECT id FROM group_folders WHERE group_id = %s AND LOWER(name) = LOWER(%s)",
                (group_id, name)
            )
            if cursor.fetchone():
                return False, f"A folder named '{name}' already exists in this group", 400

            cursor.execute(
                """
                INSERT INTO group_folders (group_id, name, description, icon, is_default, created_by)
                VALUES (%s, %s, %s, %s, FALSE, %s)
                """,
                (group_id, name, (description or "").strip(), icon, user_id)
            )
            folder_id = cursor.lastrowid
            conn.commit()

        log_group_activity(group_id, user_id, "created_folder", f"Created custom folder '{name}'")
        folder_payload = {
            "id": folder_id,
            "folder_id": folder_id,
            "group_id": group_id,
            "name": name,
            "description": (description or "").strip(),
            "icon": icon,
            "is_default": False,
            "file_count": 0,
            "total_size_bytes": 0
        }
        return True, {"message": "Folder created successfully", "folder": folder_payload, **folder_payload}, 201
    except Exception as e:
        logger.exception("Failed to create folder: %s", e)
        return False, "Failed to create folder", 500


def get_folder_details(group_id: int, folder_id: int, user_id: int) -> Tuple[bool, Any, int]:
    """Get details of a specific folder in a group."""
    role = get_user_group_role(group_id, user_id)
    if not role:
        with get_cursor(dictionary=True) as (cursor, _):
            cursor.execute("SELECT privacy FROM study_groups WHERE id = %s", (group_id,))
            g = cursor.fetchone()
            if not g:
                return False, "Study group not found", 404
            if g["privacy"] == "private":
                return False, "Unauthorized: Access restricted to group members", 403

    try:
        with get_cursor(dictionary=True) as (cursor, _):
            query = """
                SELECT 
                    f.id, f.group_id, f.name, f.description, f.icon, f.is_default, f.created_by, f.created_at,
                    u.name AS creator_name,
                    COUNT(r.id) AS file_count,
                    COALESCE(SUM(r.file_size), 0) AS total_size_bytes
                FROM group_folders f
                LEFT JOIN users u ON f.created_by = u.id
                LEFT JOIN group_resources r ON f.id = r.folder_id
                WHERE f.id = %s AND f.group_id = %s
                GROUP BY f.id, f.group_id, f.name, f.description, f.icon, f.is_default, f.created_by, f.created_at, u.name
            """
            cursor.execute(query, (folder_id, group_id))
            folder = cursor.fetchone()
            if not folder:
                return False, "Folder not found in this group", 404

            if folder.get("created_at"):
                folder["created_at"] = folder["created_at"].isoformat()
            folder["is_default"] = bool(folder.get("is_default"))
            folder["file_count"] = int(folder.get("file_count") or 0)
            folder["total_size_bytes"] = int(folder.get("total_size_bytes") or 0)

        return True, {"folder": folder, **folder}, 200
    except Exception as e:
        logger.exception("Failed to retrieve folder details: %s", e)
        return False, "Failed to retrieve folder details", 500


def rename_folder(
    group_id: int,
    folder_id: int,
    user_id: int,
    new_name: str,
    description: Optional[str] = None
) -> Tuple[bool, Any, int]:
    """Rename a custom folder and/or update its description."""
    role = get_user_group_role(group_id, user_id)
    if not role:
        return False, "Unauthorized", 403

    new_name = (new_name or "").strip()
    if not new_name or len(new_name) < 2 or len(new_name) > 100:
        return False, "Folder name must be between 2 and 100 characters", 400

    try:
        with get_cursor(dictionary=True) as (cursor, conn):
            cursor.execute(
                "SELECT id, name, is_default, created_by FROM group_folders WHERE id = %s AND group_id = %s",
                (folder_id, group_id)
            )
            folder = cursor.fetchone()
            if not folder:
                return False, "Folder not found in this group", 404

            if role not in ("owner", "moderator") and folder["created_by"] != user_id:
                return False, "Unauthorized: Only group leaders or folder creator can modify this folder", 403

            if folder["is_default"]:
                return False, "Default system folders cannot be renamed", 400

            cursor.execute(
                "SELECT id FROM group_folders WHERE group_id = %s AND LOWER(name) = LOWER(%s) AND id != %s",
                (group_id, new_name, folder_id)
            )
            if cursor.fetchone():
                return False, f"A folder named '{new_name}' already exists in this group", 400

            if description is not None:
                cursor.execute(
                    "UPDATE group_folders SET name = %s, description = %s WHERE id = %s",
                    (new_name, description.strip(), folder_id)
                )
            else:
                cursor.execute(
                    "UPDATE group_folders SET name = %s WHERE id = %s",
                    (new_name, folder_id)
                )
            conn.commit()

        log_group_activity(group_id, user_id, "renamed_folder", f"Renamed folder from '{folder['name']}' to '{new_name}'")
        return True, {"message": "Folder updated successfully", "folder_id": folder_id, "name": new_name}, 200
    except Exception as e:
        logger.exception("Failed to rename folder: %s", e)
        return False, "Failed to rename folder", 500


def delete_folder(
    group_id: int,
    folder_id: int,
    user_id: int
) -> Tuple[bool, Any, int]:
    """Delete a custom folder. Preserves files by safely moving them to 'Other Resources'."""
    role = get_user_group_role(group_id, user_id)
    if not role:
        return False, "Unauthorized", 403

    try:
        with get_cursor(dictionary=True) as (cursor, conn):
            cursor.execute(
                "SELECT id, name, is_default, created_by FROM group_folders WHERE id = %s AND group_id = %s",
                (folder_id, group_id)
            )
            folder = cursor.fetchone()
            if not folder:
                return False, "Folder not found in this group", 404

            if folder["is_default"]:
                return False, "Default group folders cannot be deleted", 400

            if role not in ("owner", "moderator") and folder["created_by"] != user_id:
                return False, "Unauthorized: Only group leaders or folder creator can delete this folder", 403

            # Move contained resources to 'Other Resources' default folder or fallback
            cursor.execute(
                "SELECT id FROM group_folders WHERE group_id = %s AND name = 'Other Resources' LIMIT 1",
                (group_id,)
            )
            fallback_folder = cursor.fetchone()
            if not fallback_folder:
                cursor.execute(
                    "SELECT id FROM group_folders WHERE group_id = %s AND is_default = TRUE LIMIT 1",
                    (group_id,)
                )
                fallback_folder = cursor.fetchone()

            fallback_id = fallback_folder["id"] if fallback_folder else None
            cursor.execute(
                "UPDATE group_resources SET folder_id = %s WHERE folder_id = %s",
                (fallback_id, folder_id)
            )

            cursor.execute("DELETE FROM group_folders WHERE id = %s", (folder_id,))
            conn.commit()

        log_group_activity(group_id, user_id, "deleted_folder", f"Deleted custom folder '{folder['name']}'")
        return True, {"message": f"Folder '{folder['name']}' deleted successfully"}, 200
    except Exception as e:
        logger.exception("Failed to delete folder: %s", e)
        return False, "Failed to delete folder", 500

