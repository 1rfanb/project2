"""
Routes for Student Study Groups.
Provides endpoints for creating, joining, discovering, managing members,
announcements, and group discussions.
"""
import logging
from flask import Blueprint, request, jsonify, g
from middleware.auth import verify_request_authorization, extract_bearer_token, verify_auth_token
from services import group_service

logger = logging.getLogger(__name__)
groups_bp = Blueprint("groups_bp", __name__)


def _resolve_user_id(data=None):
    """Extract user_id from data, query params, or Bearer token."""
    if data and isinstance(data, dict) and data.get("user_id"):
        try:
            return int(data["user_id"])
        except (ValueError, TypeError):
            pass
    if request.args.get("user_id"):
        try:
            return int(request.args.get("user_id"))
        except (ValueError, TypeError):
            pass
    token = extract_bearer_token()
    if token:
        payload, err = verify_auth_token(token)
        if payload and payload.get("user_id"):
            return int(payload["user_id"])
    return None


def _format_response(ok, result, code):
    if not ok:
        if isinstance(result, dict):
            if "success" not in result:
                result["success"] = False
            return jsonify(result), code
        return jsonify({"message": str(result), "success": False}), code
    if isinstance(result, dict):
        if "success" not in result:
            result["success"] = True
        return jsonify(result), code
    return jsonify({"data": result, "success": True}), code


@groups_bp.route("/api/groups", methods=["POST"])
def create_group():
    """Create a new study group."""
    data = request.get_json(silent=True) or {}
    user_id = _resolve_user_id(data)
    name = data.get("name")
    description = data.get("description", "")
    subject_id = data.get("subject_id")
    
    # Support both privacy string and is_private boolean
    if "is_private" in data:
        privacy = "private" if data["is_private"] else "public"
    else:
        privacy = data.get("privacy", "public")
        
    max_members = data.get("max_members", 50)
    image_url = data.get("image_url")

    if not user_id:
        return jsonify({"message": "user_id is required", "success": False}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    ok, result, code = group_service.create_study_group(
        owner_id=int(user_id),
        name=name,
        description=description,
        subject_id=int(subject_id) if subject_id else None,
        privacy=privacy,
        max_members=int(max_members or 50),
        image_url=image_url
    )
    return _format_response(ok, result, code)


@groups_bp.route("/api/groups/my/<int:user_id>", methods=["GET"])
def get_user_groups(user_id):
    """Retrieve all study groups where user is a member."""
    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    ok, result, code = group_service.list_user_groups(user_id)
    return _format_response(ok, result, code)


@groups_bp.route("/api/groups/discover", methods=["GET"])
def discover_groups():
    """Discover public study groups."""
    user_id = _resolve_user_id()
    search = request.args.get("search") or request.args.get("q", "")
    if not user_id:
        return jsonify({"message": "user_id is required", "success": False}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    ok, result, code = group_service.discover_public_groups(user_id, search)
    return _format_response(ok, result, code)


@groups_bp.route("/api/groups/<int:group_id>", methods=["GET"])
def get_group(group_id):
    """Retrieve full group details."""
    user_id = _resolve_user_id()
    if not user_id:
        return jsonify({"message": "user_id is required", "success": False}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    ok, result, code = group_service.get_group_details(group_id, user_id)
    return _format_response(ok, result, code)


@groups_bp.route("/api/groups/join-code", methods=["POST"])
def join_by_code():
    """Join a study group via its invitation code."""
    data = request.get_json(silent=True) or {}
    user_id = _resolve_user_id(data)
    code = data.get("invitation_code") or data.get("invite_code")

    if not user_id or not code:
        return jsonify({"message": "user_id and invitation_code are required", "success": False}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    ok, result, res_code = group_service.join_group_by_code(int(user_id), code)
    return _format_response(ok, result, res_code)


@groups_bp.route("/api/groups/<int:group_id>/request-access", methods=["POST"])
def request_access(group_id):
    """Request membership for a private study group."""
    data = request.get_json(silent=True) or {}
    user_id = _resolve_user_id(data)

    if not user_id:
        return jsonify({"message": "user_id is required", "success": False}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    ok, result, code = group_service.request_access_to_group(int(user_id), group_id)
    return _format_response(ok, result, code)


@groups_bp.route("/api/groups/<int:group_id>/join-requests", methods=["GET"])
def get_join_requests(group_id):
    """List pending join requests (Owners & Moderators)."""
    user_id = _resolve_user_id()
    if not user_id:
        return jsonify({"message": "user_id is required", "success": False}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    ok, result, code = group_service.list_group_join_requests(group_id, user_id)
    return _format_response(ok, result, code)


@groups_bp.route("/api/groups/<int:group_id>/join-requests/<int:request_id>/resolve", methods=["POST"])
def resolve_request(group_id, request_id):
    """Approve or reject a join request."""
    data = request.get_json(silent=True) or {}
    user_id = _resolve_user_id(data)
    action = data.get("action")

    if not user_id or not action:
        return jsonify({"message": "user_id and action ('approve' or 'reject') are required", "success": False}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    ok, result, code = group_service.resolve_group_join_request(group_id, request_id, int(user_id), action)
    return _format_response(ok, result, code)


@groups_bp.route("/api/groups/<int:group_id>/members", methods=["GET"])
def get_members(group_id):
    """List members of a group."""
    user_id = _resolve_user_id()
    if not user_id:
        return jsonify({"message": "user_id is required", "success": False}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    ok, result, code = group_service.list_group_members(group_id, user_id)
    return _format_response(ok, result, code)


@groups_bp.route("/api/groups/<int:group_id>/members/<int:target_user_id>/role", methods=["PUT"])
def set_member_role(group_id, target_user_id):
    """Update a member's role (Owner only)."""
    data = request.get_json(silent=True) or {}
    actor_id = _resolve_user_id(data)
    new_role = data.get("role")

    if not actor_id or not new_role:
        return jsonify({"message": "user_id and role ('moderator' or 'member') are required", "success": False}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(actor_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    ok, result, code = group_service.update_member_role(group_id, target_user_id, new_role, int(actor_id))
    return _format_response(ok, result, code)


@groups_bp.route("/api/groups/<int:group_id>/members/<int:target_user_id>", methods=["DELETE"])
def remove_member(group_id, target_user_id):
    """Remove a member or leave group."""
    actor_id = _resolve_user_id()
    if not actor_id:
        return jsonify({"message": "user_id is required", "success": False}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(actor_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    ok, result, code = group_service.remove_group_member(group_id, target_user_id, actor_id)
    return _format_response(ok, result, code)


@groups_bp.route("/api/groups/<int:group_id>/announcements", methods=["POST"])
def post_announcement_route(group_id):
    """Post an announcement."""
    data = request.get_json(silent=True) or {}
    user_id = _resolve_user_id(data)
    title = data.get("title")
    content = data.get("content")

    if not user_id:
        return jsonify({"message": "user_id is required", "success": False}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    ok, result, code = group_service.post_announcement(group_id, int(user_id), title, content)
    return _format_response(ok, result, code)


@groups_bp.route("/api/groups/<int:group_id>/announcements", methods=["GET"])
def get_announcements_route(group_id):
    """Retrieve announcements."""
    user_id = _resolve_user_id()
    if not user_id:
        return jsonify({"message": "user_id is required", "success": False}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    ok, result, code = group_service.list_announcements(group_id, user_id)
    return _format_response(ok, result, code)


@groups_bp.route("/api/groups/<int:group_id>/discussions", methods=["POST"])
def send_message_route(group_id):
    """Send discussion message."""
    data = request.get_json(silent=True) or {}
    user_id = _resolve_user_id(data)
    message = data.get("message")

    if not user_id:
        return jsonify({"message": "user_id is required", "success": False}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    ok, result, code = group_service.post_discussion_message(group_id, int(user_id), message)
    return _format_response(ok, result, code)


@groups_bp.route("/api/groups/<int:group_id>/discussions", methods=["GET"])
def get_messages_route(group_id):
    """Retrieve discussion messages (supports optional ?after_id= for live polling)."""
    user_id = _resolve_user_id()
    limit = request.args.get("limit", 50, type=int)
    after_id = request.args.get("after_id", type=int)
    if not user_id:
        return jsonify({"message": "user_id is required", "success": False}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    ok, result, code = group_service.list_discussion_messages(group_id, user_id, limit, after_id=after_id)
    return _format_response(ok, result, code)


@groups_bp.route("/api/groups/<int:group_id>/chat/typing", methods=["POST"])
def chat_typing_route(group_id):
    """Broadcast live typing indicator for a group member."""
    data = request.get_json(silent=True) or {}
    user_id = _resolve_user_id(data)
    is_typing = bool(data.get("is_typing", True))
    if not user_id:
        return jsonify({"message": "user_id is required", "success": False}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    ok, result, code = group_service.set_chat_typing(group_id, int(user_id), is_typing)
    return _format_response(ok, result, code)


@groups_bp.route("/api/groups/<int:group_id>/activity", methods=["GET"])
def get_activity_route(group_id):
    """Retrieve group activity feed."""
    user_id = _resolve_user_id()
    limit = request.args.get("limit", 20, type=int)
    if not user_id:
        return jsonify({"message": "user_id is required", "success": False}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    ok, result, code = group_service.get_group_activity_feed(group_id, user_id, limit)
    return _format_response(ok, result, code)


@groups_bp.route("/api/groups/<int:group_id>/join", methods=["POST"])
def join_group_route(group_id):
    """Directly join an open/public study group."""
    data = request.get_json(silent=True) or {}
    user_id = _resolve_user_id(data)
    if not user_id:
        return jsonify({"message": "user_id is required", "success": False}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    ok, result, code = group_service.join_public_group(int(user_id), group_id)
    return _format_response(ok, result, code)


@groups_bp.route("/api/groups/<int:group_id>/leave", methods=["POST"])
def leave_group_route(group_id):
    """Leave a study group."""
    data = request.get_json(silent=True) or {}
    user_id = _resolve_user_id(data)
    if not user_id:
        return jsonify({"message": "user_id is required", "success": False}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    ok, result, code = group_service.leave_study_group(int(user_id), group_id)
    return _format_response(ok, result, code)


@groups_bp.route("/api/groups/<int:group_id>/exams", methods=["POST"])
def create_group_exam_route(group_id):
    """Schedule an exam for a study group."""
    data = request.get_json(silent=True) or {}
    user_id = _resolve_user_id(data)
    subject_name = data.get("subject_name")
    exam_date = data.get("exam_date")
    exam_time = data.get("exam_time")
    description = data.get("description", "")
    remind_days_before = data.get("remind_days_before", 1)

    if not user_id:
        return jsonify({"message": "user_id is required", "success": False}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    ok, result, code = group_service.create_group_exam(
        group_id=group_id,
        user_id=int(user_id),
        subject_name=subject_name,
        exam_date=exam_date,
        exam_time=exam_time,
        description=description,
        remind_days_before=int(remind_days_before or 1)
    )
    return _format_response(ok, result, code)


@groups_bp.route("/api/groups/<int:group_id>/exams", methods=["GET"])
def list_group_exams_route(group_id):
    """List scheduled exams for a study group."""
    user_id = _resolve_user_id()
    if not user_id:
        return jsonify({"message": "user_id is required", "success": False}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    ok, result, code = group_service.list_group_exams(group_id, user_id)
    return _format_response(ok, result, code)


@groups_bp.route("/api/groups/<int:group_id>/exams/<int:exam_id>", methods=["DELETE"])
def delete_group_exam_route(group_id, exam_id):
    """Delete a scheduled group exam."""
    user_id = _resolve_user_id()
    if not user_id:
        return jsonify({"message": "user_id is required", "success": False}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    ok, result, code = group_service.delete_group_exam(group_id, exam_id, user_id)
    return _format_response(ok, result, code)


@groups_bp.route("/api/groups/<int:group_id>/exams/<int:exam_id>/test-reminder", methods=["POST"])
def test_group_exam_reminder_route(group_id, exam_id):
    """Test group exam email reminder dispatch."""
    user_id = _resolve_user_id()
    if not user_id:
        return jsonify({"message": "user_id is required", "success": False}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    from services import reminder_service
    ok, result, code = reminder_service.trigger_group_exam_test_reminder(group_id, exam_id, user_id)
    return _format_response(ok, result, code)


# ============================================================
# Group Folders Routes
# ============================================================

@groups_bp.route("/api/groups/<int:group_id>/folders", methods=["GET"])
def list_folders_route(group_id):
    """Retrieve all folders for a group with file counts."""
    user_id = _resolve_user_id()
    if not user_id:
        return jsonify({"message": "user_id is required", "success": False}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    ok, result, code = group_service.list_group_folders(group_id, user_id)
    return _format_response(ok, result, code)


@groups_bp.route("/api/groups/<int:group_id>/folders", methods=["POST"])
def create_folder_route(group_id):
    """Create a new custom folder in a group."""
    data = request.get_json(silent=True) or {}
    user_id = _resolve_user_id(data)
    if not user_id:
        return jsonify({"message": "user_id is required", "success": False}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    name = data.get("name", "")
    description = data.get("description", "")
    icon = data.get("icon", "bi-folder")

    ok, result, code = group_service.create_custom_folder(
        group_id=group_id,
        user_id=user_id,
        name=name,
        description=description,
        icon=icon
    )
    return _format_response(ok, result, code)


@groups_bp.route("/api/groups/<int:group_id>/folders/<int:folder_id>", methods=["GET"])
def get_folder_route(group_id, folder_id):
    """Get details of a folder in a group."""
    user_id = _resolve_user_id()
    if not user_id:
        return jsonify({"message": "user_id is required", "success": False}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    ok, result, code = group_service.get_folder_details(group_id, folder_id, user_id)
    return _format_response(ok, result, code)


@groups_bp.route("/api/groups/<int:group_id>/folders/<int:folder_id>", methods=["PUT"])
def rename_folder_route(group_id, folder_id):
    """Rename or update a custom folder in a group."""
    data = request.get_json(silent=True) or {}
    user_id = _resolve_user_id(data)
    if not user_id:
        return jsonify({"message": "user_id is required", "success": False}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    new_name = data.get("name", "")
    description = data.get("description")

    ok, result, code = group_service.rename_folder(
        group_id=group_id,
        folder_id=folder_id,
        user_id=user_id,
        new_name=new_name,
        description=description
    )
    return _format_response(ok, result, code)


@groups_bp.route("/api/groups/<int:group_id>/folders/<int:folder_id>", methods=["DELETE"])
def delete_folder_route(group_id, folder_id):
    """Delete a custom folder from a group."""
    user_id = _resolve_user_id()
    if not user_id:
        return jsonify({"message": "user_id is required", "success": False}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    ok, result, code = group_service.delete_folder(group_id, folder_id, user_id)
    return _format_response(ok, result, code)
