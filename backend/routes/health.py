"""Health check and system diagnostics routes."""
import os
import logging
from datetime import datetime, timezone
from flask import Blueprint, jsonify

from config import Config
from database.connection import get_cursor, get_pool_status

logger = logging.getLogger(__name__)
health_bp = Blueprint("health_bp", __name__)


@health_bp.route("/api/health", methods=["GET"])
def health_check():
    """
    Comprehensive system health and diagnostics probe.
    Checks MySQL connectivity, connection pool status, and upload storage writeability.
    """
    db_connected = False
    pool_info = get_pool_status()
    db_error = None

    try:
        with get_cursor() as (cursor, conn):
            cursor.execute("SELECT 1")
            cursor.fetchone()
        db_connected = True
    except Exception as e:
        logger.error("Health check database probe failed: %s", e)
        db_error = str(e)

    # Check upload storage
    uploads_dir = Config.UPLOAD_FOLDER
    upload_writable = os.path.exists(uploads_dir) and os.access(uploads_dir, os.W_OK)

    payload = {
        "status": "ok" if db_connected else "degraded",
        "api": "running",
        "database": "connected" if db_connected else "disconnected",
        "pool": pool_info,
        "upload_storage": "writable" if upload_writable else "unavailable",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "version": "2.1.0-production"
    }

    if not db_connected:
        payload["error"] = "Database connection probe failed"
        return jsonify(payload), 503

    return jsonify(payload), 200
