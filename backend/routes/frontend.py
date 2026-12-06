"""
Frontend static and HTML page serving blueprint.
Serves frontend application files, HTML pages, stylesheets, and scripts from the frontend directory.
"""
import os
import mimetypes
import logging
from flask import Blueprint, send_from_directory, abort
from config import Config

logger = logging.getLogger(__name__)
frontend_bp = Blueprint("frontend_bp", __name__)

# Ensure standard MIME types are registered
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("text/html", ".html")
mimetypes.add_type("image/svg+xml", ".svg")
mimetypes.add_type("application/json", ".json")


@frontend_bp.route("/", methods=["GET"])
@frontend_bp.route("/index.html", methods=["GET"])
def serve_index():
    """Serve the frontend homepage (index.html)."""
    return send_from_directory(Config.FRONTEND_DIR, "index.html")


@frontend_bp.route("/<path:filename>", methods=["GET"])
def serve_frontend_file(filename):
    """
    Serve HTML pages and static assets (CSS, JS, images).
    Avoids intercepting API routes (which start with 'api/').
    """
    if filename.startswith("api/"):
        abort(404)

    frontend_dir = Config.FRONTEND_DIR
    target_path = os.path.abspath(os.path.join(frontend_dir, filename))

    # Path traversal protection
    if not target_path.startswith(frontend_dir + os.sep) and target_path != frontend_dir:
        abort(404)

    # 1. Exact file match (e.g., login.html, css/style.css, js/api.js)
    if os.path.isfile(target_path):
        return send_from_directory(frontend_dir, filename)

    # 2. Match without .html extension (e.g. /dashboard -> dashboard.html)
    html_target = target_path + ".html"
    if os.path.isfile(html_target):
        return send_from_directory(frontend_dir, filename + ".html")

    # File not found in frontend directory
    abort(404)
