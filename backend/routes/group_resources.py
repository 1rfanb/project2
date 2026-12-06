"""
Routes for Shared Notes, PYQ, and Resource Library.
Provides secure upload, verified downloading, in-browser previews,
comments, likes, and bookmarking.
"""
import os
import logging
from flask import Blueprint, request, jsonify, send_file, send_from_directory
from middleware.auth import verify_request_authorization, extract_bearer_token, verify_auth_token
from services import resource_service

logger = logging.getLogger(__name__)
resources_bp = Blueprint("resources_bp", __name__)


def _resolve_user_id(data=None):
    """Extract user_id from data, query params, or Bearer token."""
    if data and isinstance(data, dict) and data.get("user_id"):
        try:
            return int(data["user_id"])
        except (ValueError, TypeError):
            pass
    if request.form.get("user_id"):
        try:
            return int(request.form.get("user_id"))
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


@resources_bp.route("/api/groups/<int:group_id>/resources/upload", methods=["POST"])
def upload_resource_route(group_id):
    """Upload a learning resource (PDF, DOCX, TXT) to a study group."""
    user_id = _resolve_user_id()
    if not user_id:
        return jsonify({"message": "user_id form field is required", "success": False}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    if "file" not in request.files:
        return jsonify({"message": "File is required in upload", "success": False}), 400

    file_obj = request.files["file"]
    title = request.form.get("title", "")
    description = request.form.get("description", "")
    resource_type = request.form.get("resource_type", "notes")
    subject_name = request.form.get("subject_name", "")
    module_unit = request.form.get("module_unit", "")
    topic_name = request.form.get("topic_name", "")
    folder_id = request.form.get("folder_id")

    ok, result, code = resource_service.upload_group_resource(
        group_id=group_id,
        user_id=int(user_id),
        file_obj=file_obj,
        title=title,
        description=description,
        resource_type=resource_type,
        subject_name=subject_name,
        module_unit=module_unit,
        topic_name=topic_name,
        folder_id=int(folder_id) if folder_id else None
    )
    return _format_response(ok, result, code)


@resources_bp.route("/api/groups/<int:group_id>/folders/<int:folder_id>/upload", methods=["POST"])
def upload_folder_resource_route(group_id, folder_id):
    """Direct route to upload a file into a specific group folder."""
    user_id = _resolve_user_id()
    if not user_id:
        return jsonify({"message": "user_id form field is required", "success": False}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    if "file" not in request.files:
        return jsonify({"message": "File is required in upload", "success": False}), 400

    file_obj = request.files["file"]
    title = request.form.get("title", "") or file_obj.filename
    description = request.form.get("description", "")
    resource_type = request.form.get("resource_type", "notes")
    subject_name = request.form.get("subject_name", "")
    module_unit = request.form.get("module_unit", "")
    topic_name = request.form.get("topic_name", "")

    ok, result, code = resource_service.upload_group_resource(
        group_id=group_id,
        user_id=int(user_id),
        file_obj=file_obj,
        title=title,
        description=description,
        resource_type=resource_type,
        subject_name=subject_name,
        module_unit=module_unit,
        topic_name=topic_name,
        folder_id=int(folder_id)
    )
    return _format_response(ok, result, code)


@resources_bp.route("/api/groups/<int:group_id>/resources", methods=["GET"])
def list_resources_route(group_id):
    """List and search resources in a study group."""
    user_id = _resolve_user_id()
    if not user_id:
        return jsonify({"message": "user_id query parameter is required", "success": False}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    resource_type = request.args.get("type")
    subject = request.args.get("subject")
    search = request.args.get("search") or request.args.get("q", "")
    sort_by = request.args.get("sort", "newest")
    folder_id = request.args.get("folder_id")

    ok, result, code = resource_service.list_group_resources(
        group_id=group_id,
        user_id=user_id,
        resource_type=resource_type,
        subject=subject,
        search=search,
        sort_by=sort_by,
        folder_id=int(folder_id) if folder_id else None
    )
    return _format_response(ok, result, code)


@resources_bp.route("/api/resources/<int:resource_id>/download", methods=["GET"])
def download_resource_route(resource_id):
    """Securely download a resource file with ownership and membership check."""
    user_id = _resolve_user_id()
    if not user_id:
        return jsonify({"message": "user_id query parameter is required", "success": False}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    ok, info, code = resource_service.get_resource_file_info(resource_id, user_id)
    if not ok:
        return jsonify({"message": info, "success": False}), code

    return send_from_directory(
        info["group_folder"],
        info["stored_filename"],
        as_attachment=True,
        download_name=info["filename"]
    )


@resources_bp.route("/api/resources/<int:resource_id>/preview", methods=["GET"])
def preview_resource_route(resource_id):
    """Stream an inline preview for supported PDFs and images."""
    user_id = _resolve_user_id()
    if not user_id:
        return jsonify({"message": "user_id query parameter is required", "success": False}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    ok, info, code = resource_service.get_resource_file_info(resource_id, user_id)
    if not ok:
        return jsonify({"message": info, "success": False}), code

    return send_file(
        info["file_path"],
        mimetype=info["mime_type"],
        as_attachment=False,
        download_name=info["filename"]
    )


@resources_bp.route("/api/resources/<int:resource_id>/like", methods=["POST"])
def toggle_like_route(resource_id):
    """Toggle like on a resource."""
    data = request.get_json(silent=True) or {}
    user_id = _resolve_user_id(data)
    if not user_id:
        return jsonify({"message": "user_id is required", "success": False}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    ok, result, code = resource_service.toggle_resource_like(resource_id, int(user_id))
    return _format_response(ok, result, code)


@resources_bp.route("/api/resources/<int:resource_id>/bookmark", methods=["POST"])
def toggle_bookmark_route(resource_id):
    """Toggle bookmark on a resource."""
    data = request.get_json(silent=True) or {}
    user_id = _resolve_user_id(data)
    if not user_id:
        return jsonify({"message": "user_id is required", "success": False}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    ok, result, code = resource_service.toggle_resource_bookmark(resource_id, int(user_id))
    return _format_response(ok, result, code)


@resources_bp.route("/api/resources/bookmarks/<int:user_id>", methods=["GET"])
def get_user_bookmarks_route(user_id):
    """Retrieve all bookmarked resources for a user."""
    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    ok, result, code = resource_service.list_user_bookmarks(user_id)
    return _format_response(ok, result, code)


@resources_bp.route("/api/resources/<int:resource_id>/comments", methods=["POST"])
def add_comment_route(resource_id):
    """Post a comment on a resource."""
    data = request.get_json(silent=True) or {}
    user_id = _resolve_user_id(data)
    comment_text = data.get("comment_text") or data.get("content")

    if not user_id or not comment_text:
        return jsonify({"message": "user_id and comment_text are required", "success": False}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    ok, result, code = resource_service.add_resource_comment(resource_id, int(user_id), comment_text)
    return _format_response(ok, result, code)


@resources_bp.route("/api/resources/<int:resource_id>/comments", methods=["GET"])
def get_comments_route(resource_id):
    """List comments for a resource."""
    user_id = _resolve_user_id()
    if not user_id:
        return jsonify({"message": "user_id query parameter is required", "success": False}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    ok, result, code = resource_service.list_resource_comments(resource_id, user_id)
    return _format_response(ok, result, code)


@resources_bp.route("/api/resources/<int:resource_id>", methods=["DELETE"])
@resources_bp.route("/api/groups/<int:group_id>/resources/<int:resource_id>", methods=["DELETE"])
@resources_bp.route("/api/groups/resources/<int:resource_id>", methods=["DELETE"])
def delete_resource_route(resource_id, group_id=None):
    """Delete a resource. Permitted for the uploader or group owner/moderator."""
    user_id = _resolve_user_id()
    if not user_id:
        return jsonify({"message": "user_id query parameter is required", "success": False}), 400

    auth_ok, auth_err, auth_code = verify_request_authorization(user_id)
    if not auth_ok:
        return jsonify({"message": auth_err, "success": False}), auth_code

    ok, result, code = resource_service.delete_group_resource(resource_id, user_id)
    return _format_response(ok, result, code)
