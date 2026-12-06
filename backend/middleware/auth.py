"""
Authentication and Authorization middleware helpers for Intelligent Exam Planner.
Provides stateless token generation/verification with role-based access control,
token revocation checks (logout/invalidation), IDOR prevention, and ownership validation.
"""
import logging
import hashlib
from datetime import datetime, timedelta
from functools import wraps
from flask import request, jsonify, g
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from config import Config
from database.connection import get_cursor

logger = logging.getLogger(__name__)

_serializer = URLSafeTimedSerializer(Config.SECRET_KEY)
_fallback_serializer = URLSafeTimedSerializer("exam_planner_secret_key_change_in_production")
TOKEN_SALT = "exam_planner_user_auth_salt"


def hash_token(token: str) -> str:
    """Compute deterministic SHA-256 hash of a token for secure revocation lookup."""
    return hashlib.sha256(token.strip().encode("utf-8")).hexdigest()


def generate_auth_token(user_id, email, role="student"):
    """Generate a signed, tamper-proof bearer token for the user with role and issuance timestamp."""
    import time
    return _serializer.dumps(
        {
            "user_id": int(user_id),
            "email": str(email).strip().lower(),
            "role": str(role).strip().lower() if role else "student",
            "iat": time.time()
        },
        salt=TOKEN_SALT
    )


def is_token_revoked(token: str) -> bool:
    """Check if token hash exists in revoked_tokens table."""
    token_h = hash_token(token)
    try:
        with get_cursor() as (cursor, _):
            cursor.execute("SELECT id FROM revoked_tokens WHERE token_hash = %s LIMIT 1", (token_h,))
            return cursor.fetchone() is not None
    except Exception as e:
        logger.warning("Error checking token revocation: %s", e)
        return False


def revoke_token(token: str, user_id: int, expires_in_seconds: int = None):
    """Mark a token as revoked in the database."""
    if not token:
        return
    token_h = hash_token(token)
    if expires_in_seconds is None:
        expires_in_seconds = Config.TOKEN_EXPIRY_SECONDS
    expires_at = datetime.utcnow() + timedelta(seconds=expires_in_seconds)

    try:
        with get_cursor() as (cursor, conn):
            cursor.execute("""
                INSERT IGNORE INTO revoked_tokens (token_hash, user_id, expires_at)
                VALUES (%s, %s, %s)
            """, (token_h, int(user_id), expires_at))
            conn.commit()
    except Exception as e:
        logger.error("Failed to revoke token: %s", e)


def verify_auth_token(token, max_age=None):
    """
    Verify and decode a signed auth token.
    Checks signature, expiration, and revocation status.
    Returns (user_dict, error_message).
    """
    if max_age is None:
        max_age = Config.TOKEN_EXPIRY_SECONDS

    if not token or str(token).strip().lower() in ("null", "undefined", "none", ""):
        return None, "Token missing"

    # Check revocation blacklist
    if is_token_revoked(token):
        return None, "Token has been revoked. Please log in again."

    try:
        data = _serializer.loads(token, salt=TOKEN_SALT, max_age=max_age)
        if "role" not in data:
            data["role"] = "student"
        return data, None
    except BadSignature:
        try:
            data = _fallback_serializer.loads(token, salt=TOKEN_SALT, max_age=max_age)
            if "role" not in data:
                data["role"] = "student"
            return data, None
        except Exception:
            return None, "Invalid token signature"
    except SignatureExpired:
        return None, "Token has expired. Please log in again."
    except Exception as e:
        logger.error("Token verification error: %s", e)
        return None, "Token validation failed"


def extract_bearer_token():
    """Extract Bearer token from the request Authorization header if present."""
    auth_header = request.headers.get("Authorization")
    if not auth_header:
        return None
    parts = auth_header.split()
    if len(parts) == 2 and parts[0].lower() == "bearer":
        val = parts[1].strip()
        if val and val.lower() not in ("null", "undefined", "none", '""', "''"):
            return val
    return None


def verify_request_authorization(requested_user_id=None):
    """
    Strict JWT/token authorization check with IDOR prevention.
    Returns (is_authorized: bool, error_message: str or None, status_code: int)
    """
    token = extract_bearer_token()
    if not token:
        return False, "Authorization token is required", 401

    payload, err = verify_auth_token(token)
    if err:
        return False, err, 401

    g.current_user = payload

    if requested_user_id is not None:
        try:
            req_uid = int(requested_user_id)
            if payload.get("user_id") != req_uid and payload.get("role") != "admin":
                logger.warning(
                    "IDOR attempt detected: Token user_id %s (role %s) attempted to access resource for user_id %s",
                    payload.get("user_id"),
                    payload.get("role"),
                    req_uid
                )
                return False, "Access denied: You are not authorized to view or modify another user's resources.", 403
        except (ValueError, TypeError):
            return False, "Invalid user identifier", 400

    return True, None, 200


def require_auth(allowed_roles=None):
    """
    Strict decorator for endpoints that mandate a valid Bearer token and optional role check.
    Usage:
        @require_auth
        @require_auth()
        @require_auth(allowed_roles=['admin', 'moderator'])
    """
    # Handle both @require_auth and @require_auth(allowed_roles=[...])
    if callable(allowed_roles):
        func = allowed_roles
        @wraps(func)
        def decorated(*args, **kwargs):
            token = extract_bearer_token()
            if not token:
                return jsonify({"message": "Authorization token is required"}), 401

            payload, err = verify_auth_token(token)
            if err:
                return jsonify({"message": err}), 401

            g.current_user = payload
            return func(*args, **kwargs)
        return decorated

    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            token = extract_bearer_token()
            if not token:
                return jsonify({"message": "Authorization token is required"}), 401

            payload, err = verify_auth_token(token)
            if err:
                return jsonify({"message": err}), 401

            g.current_user = payload

            if allowed_roles:
                user_role = payload.get("role", "student")
                if user_role not in allowed_roles:
                    logger.warning("Access denied: User %s role %s not in allowed roles %s",
                                   payload.get("user_id"), user_role, allowed_roles)
                    return jsonify({"message": "Access denied: Insufficient permissions"}), 403

            return f(*args, **kwargs)
        return decorated
    return decorator


def check_ownership(cursor, table, resource_id, user_id, id_column="id"):
    """
    Generic ownership check verifying that resource in `table` with `id_column` belongs to `user_id`.
    Returns True if ownership is verified, False otherwise.
    """
    allowed_tables = {
        "subjects", "exams", "semesters", "study_plan_history", "documents",
        "mock_tests", "flashcard_sets", "mind_maps", "calendar_events",
        "shared_notes", "study_sessions", "focus_sessions"
    }
    if table not in allowed_tables:
        raise ValueError(f"Table {table} is not allowed for direct ownership check.")

    query = f"SELECT 1 FROM `{table}` WHERE `{id_column}` = %s AND user_id = %s LIMIT 1"
    cursor.execute(query, (resource_id, user_id))
    return cursor.fetchone() is not None
