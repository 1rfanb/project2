"""Authentication and User Profile routes for Intelligent Exam Planner."""
import logging
from flask import Blueprint, request, jsonify, g
from werkzeug.security import generate_password_hash, check_password_hash

from database.connection import get_cursor
from middleware.auth import (
    generate_auth_token,
    extract_bearer_token,
    revoke_token,
    require_auth
)
from middleware.rate_limiter import rate_limit
from utils.validators import is_valid_email, validate_password_strength
from config import Config

logger = logging.getLogger(__name__)
auth_bp = Blueprint("auth_bp", __name__)


def _auth_exception_response(default_message, err):
    """Return an actionable HTTP error response when auth fails due to DB issues."""
    err_text = str(err)
    lower = err_text.lower()
    if "access denied" in lower or "1045" in lower:
        return jsonify({
            "message": "Database authentication failed (Access denied). Update DB_PASSWORD in backend/.env to match your local MySQL password.",
            "error": err_text,
        }), 503
    if "unknown database" in lower or "1049" in lower:
        return jsonify({
            "message": "Database 'intelligent_exam_planner' does not exist. Create it and run backend/database/migrate_007.py.",
            "error": err_text,
        }), 503
    if "can't connect" in lower or "2003" in lower or "connection refused" in lower:
        return jsonify({
            "message": "Cannot connect to MySQL server. Ensure MySQL is running on localhost:3306.",
            "error": err_text,
        }), 503
    if "doesn't exist" in lower or "1146" in lower:
        return jsonify({
            "message": "Database tables are missing. Run backend schema migrations first.",
            "error": err_text,
        }), 503
    return jsonify({
        "message": default_message,
        "error": err_text,
    }), 500


@auth_bp.route("/api/register", methods=["POST"])
@rate_limit(max_requests=Config.RATE_LIMIT_LOGIN_MAX, window_seconds=Config.RATE_LIMIT_LOGIN_WINDOW)
def register():
    """Register a new user account with rate limiting and password validation."""
    data = request.get_json(silent=True) or {}

    first_name = str(data.get("first_name", "")).strip()
    last_name = str(data.get("last_name", "")).strip()
    username = str(data.get("username", "")).strip()
    name = data.get("name")
    if not name:
        if first_name or last_name:
            name = f"{first_name} {last_name}".strip()
        elif username:
            name = username

    email = data.get("email")
    password = data.get("password")
    role = data.get("role", "student")
    if role not in ("student", "moderator", "admin"):
        role = "student"

    if not name or not email or not password:
        return jsonify({
            "message": "All fields are required"
        }), 400

    clean_name = str(name).strip()
    clean_email = str(email).strip().lower()

    if not clean_name or not clean_email:
        return jsonify({
            "message": "All fields are required"
        }), 400

    if not is_valid_email(clean_email):
        return jsonify({
            "message": "Please enter a valid email address"
        }), 400

    is_valid_pwd, pwd_err = validate_password_strength(password, min_length=6)
    if not is_valid_pwd:
        return jsonify({
            "message": pwd_err
        }), 400

    hashed_password = generate_password_hash(password)

    try:
        with get_cursor(dictionary=True) as (cursor, connection):
            # Check duplicate email
            cursor.execute("SELECT id FROM users WHERE email = %s", (clean_email,))
            if cursor.fetchone():
                return jsonify({
                    "message": "An account with this email already exists"
                }), 409

            # If username provided, check duplicate username
            if username:
                cursor.execute("SELECT id FROM users WHERE username = %s", (username,))
                if cursor.fetchone():
                    return jsonify({
                        "message": "Username is already taken. Please choose another."
                    }), 409

            query = """
                INSERT INTO users (name, username, first_name, last_name, email, password, role)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
            """
            cursor.execute(query, (
                clean_name,
                username if username else None,
                first_name if first_name else None,
                last_name if last_name else None,
                clean_email,
                hashed_password,
                role
            ))
            new_user_id = cursor.lastrowid

            # Initialize gamification profile
            cursor.execute("""
                INSERT IGNORE INTO user_points (user_id, total_points, current_streak_days, longest_streak_days)
                VALUES (%s, 20, 1, 1)
            """, (new_user_id,))

            # Award welcome badge
            cursor.execute("SELECT id FROM achievements WHERE code = 'first_login'")
            badge = cursor.fetchone()
            if badge:
                cursor.execute("""
                    INSERT IGNORE INTO user_achievements (user_id, achievement_id)
                    VALUES (%s, %s)
                """, (new_user_id, badge["id"]))

            # Initialize default notification preferences
            cursor.execute("""
                INSERT IGNORE INTO notification_preferences 
                (user_id, email_enabled, remind_7_days, remind_3_days, remind_1_day, remind_exam_day)
                VALUES (%s, TRUE, TRUE, TRUE, TRUE, TRUE)
            """, (new_user_id,))

            connection.commit()

        token = generate_auth_token(new_user_id, clean_email, role)

        return jsonify({
            "message": "User registered successfully",
            "success": True,
            "token": token,
            "user": {
                "id": new_user_id,
                "name": clean_name,
                "username": username or clean_name,
                "first_name": first_name,
                "last_name": last_name,
                "email": clean_email,
                "role": role
            }
        }), 201

    except Exception as e:
        logger.exception("Registration failed")
        return _auth_exception_response("Registration failed", e)


@auth_bp.route("/api/login", methods=["POST"])
@rate_limit(max_requests=Config.RATE_LIMIT_LOGIN_MAX, window_seconds=Config.RATE_LIMIT_LOGIN_WINDOW)
def login():
    """Authenticate a user via email or username and return signed token and user profile."""
    data = request.get_json(silent=True) or {}

    identifier = data.get("email") or data.get("username") or data.get("identifier")
    password = data.get("password")

    if not identifier or not password:
        return jsonify({
            "message": "Email/Username and password are required"
        }), 400

    clean_id = str(identifier).strip()
    clean_id_lower = clean_id.lower()

    try:
        with get_cursor(dictionary=True) as (cursor, connection):
            query = """
                SELECT * FROM users 
                WHERE email = %s OR username = %s OR name = %s
            """
            cursor.execute(query, (clean_id_lower, clean_id, clean_id))
            user = cursor.fetchone()

        if not user or not check_password_hash(user["password"], password):
            return jsonify({
                "message": "Invalid email or password"
            }), 401

        role = user.get("role") or "student"
        token = generate_auth_token(user["id"], user["email"], role)

        return jsonify({
            "message": "Login successful",
            "success": True,
            "token": token,
            "user": {
                "id": user["id"],
                "name": user["name"],
                "username": user.get("username") or user["name"],
                "email": user["email"],
                "role": role,
                "avatar_url": user.get("avatar_url")
            }
        }), 200

    except Exception as e:
        logger.exception("Login failed")
        return _auth_exception_response("Login failed", e)


@auth_bp.route("/api/logout", methods=["POST"])
@require_auth
def logout():
    """Invalidate current auth token so it cannot be used again."""
    token = extract_bearer_token()
    user_id = g.current_user["user_id"]
    revoke_token(token, user_id)
    return jsonify({
        "message": "Logged out successfully",
        "success": True
    }), 200


@auth_bp.route("/api/refresh-token", methods=["POST"])
@require_auth
def refresh_token():
    """Exchange a valid current token for a freshly minted token with full expiration window."""
    user_id = g.current_user["user_id"]
    email = g.current_user["email"]
    role = g.current_user.get("role", "student")

    # Fetch latest role from DB
    try:
        with get_cursor(dictionary=True) as (cursor, _):
            cursor.execute("SELECT role FROM users WHERE id = %s", (user_id,))
            user = cursor.fetchone()
            if user and user.get("role"):
                role = user["role"]
    except Exception:
        pass

    new_token = generate_auth_token(user_id, email, role)
    return jsonify({
        "message": "Token refreshed successfully",
        "success": True,
        "token": new_token
    }), 200


@auth_bp.route("/api/profile", methods=["GET"])
@require_auth
def get_profile():
    """Retrieve full user profile, points, streak, and preferences."""
    user_id = g.current_user["user_id"]
    try:
        with get_cursor(dictionary=True) as (cursor, _):
            cursor.execute("""
                SELECT id, name, username, first_name, last_name, email, role,
                       avatar_url, daily_study_goal_minutes, leaderboard_visible, created_at
                FROM users WHERE id = %s
            """, (user_id,))
            user = cursor.fetchone()

            if not user:
                return jsonify({"message": "User not found"}), 404

            # Fetch gamification points
            cursor.execute("SELECT * FROM user_points WHERE user_id = %s", (user_id,))
            points = cursor.fetchone() or {
                "total_points": 0, "weekly_points": 0, "monthly_points": 0,
                "current_streak_days": 0, "longest_streak_days": 0
            }

            # Fetch badges
            cursor.execute("""
                SELECT a.code, a.title, a.description, a.icon, a.badge_tier, ua.unlocked_at
                FROM user_achievements ua
                JOIN achievements a ON ua.achievement_id = a.id
                WHERE ua.user_id = %s
                ORDER BY ua.unlocked_at DESC
            """, (user_id,))
            badges = cursor.fetchall()

        return jsonify({
            "success": True,
            "user": user,
            "gamification": points,
            "badges": badges
        }), 200

    except Exception as e:
        logger.exception("Failed to retrieve profile")
        return jsonify({"message": "Failed to retrieve profile", "error": str(e)}), 500


@auth_bp.route("/api/profile", methods=["PUT"])
@require_auth
def update_profile():
    """Update profile details (name, username, avatar, goal, leaderboard visibility)."""
    user_id = g.current_user["user_id"]
    data = request.get_json(silent=True) or {}

    name = data.get("name")
    first_name = data.get("first_name")
    last_name = data.get("last_name")
    username = data.get("username")
    avatar_url = data.get("avatar_url")
    daily_goal = data.get("daily_study_goal_minutes")
    leaderboard_visible = data.get("leaderboard_visible")

    try:
        with get_cursor(dictionary=True) as (cursor, conn):
            # Check username collision if changed
            if username:
                cursor.execute("SELECT id FROM users WHERE username = %s AND id != %s", (username, user_id))
                if cursor.fetchone():
                    return jsonify({"message": "Username is already taken"}), 409

            updates = []
            params = []
            if name is not None:
                updates.append("name = %s")
                params.append(str(name).strip())
            if first_name is not None:
                updates.append("first_name = %s")
                params.append(str(first_name).strip())
            if last_name is not None:
                updates.append("last_name = %s")
                params.append(str(last_name).strip())
            if username is not None:
                updates.append("username = %s")
                params.append(str(username).strip() or None)
            if avatar_url is not None:
                updates.append("avatar_url = %s")
                params.append(str(avatar_url).strip() or None)
            if daily_goal is not None:
                updates.append("daily_study_goal_minutes = %s")
                params.append(int(daily_goal))
            if leaderboard_visible is not None:
                updates.append("leaderboard_visible = %s")
                params.append(bool(leaderboard_visible))

            if updates:
                params.append(user_id)
                query = f"UPDATE users SET {', '.join(updates)} WHERE id = %s"
                cursor.execute(query, tuple(params))
                conn.commit()

            cursor.execute("""
                SELECT id, name, username, first_name, last_name, email, role,
                       avatar_url, daily_study_goal_minutes, leaderboard_visible
                FROM users WHERE id = %s
            """, (user_id,))
            updated_user = cursor.fetchone()

        return jsonify({
            "message": "Profile updated successfully",
            "success": True,
            "user": updated_user
        }), 200

    except Exception as e:
        logger.exception("Failed to update profile")
        return jsonify({"message": "Failed to update profile", "error": str(e)}), 500


@auth_bp.route("/api/change-password", methods=["POST"])
@require_auth
def change_password():
    """Change user password after verifying existing password."""
    user_id = g.current_user["user_id"]
    data = request.get_json(silent=True) or {}

    current_password = data.get("current_password")
    new_password = data.get("new_password")

    if not current_password or not new_password:
        return jsonify({"message": "Current and new password are required"}), 400

    is_valid_pwd, pwd_err = validate_password_strength(new_password, min_length=6)
    if not is_valid_pwd:
        return jsonify({"message": pwd_err}), 400

    try:
        with get_cursor(dictionary=True) as (cursor, conn):
            cursor.execute("SELECT password FROM users WHERE id = %s", (user_id,))
            user = cursor.fetchone()
            if not user or not check_password_hash(user["password"], current_password):
                return jsonify({"message": "Current password is incorrect"}), 400

            hashed = generate_password_hash(new_password)
            cursor.execute("UPDATE users SET password = %s WHERE id = %s", (hashed, user_id))
            conn.commit()

        return jsonify({
            "message": "Password changed successfully",
            "success": True
        }), 200

    except Exception as e:
        logger.exception("Failed to change password")
        return jsonify({"message": "Failed to change password", "error": str(e)}), 500


@auth_bp.route("/api/forgot-password", methods=["POST"])
@rate_limit(max_requests=5, window_seconds=60)
def forgot_password():
    """Request password reset link or instructions."""
    data = request.get_json(silent=True) or {}
    email = data.get("email", "").strip().lower()

    if not email:
        return jsonify({"message": "Email is required", "success": False}), 400

    try:
        with get_cursor(dictionary=True) as (cursor, _):
            cursor.execute("SELECT id, name, email FROM users WHERE email = %s", (email,))
            user = cursor.fetchone()

        if not user:
            return jsonify({
                "message": "If this email is registered, password reset instructions have been sent.",
                "success": True
            }), 200

        reset_token = generate_auth_token(user["id"], user["email"])
        
        try:
            from services.reminder_service import send_email_message
            subject = "Password Reset Request — Intelligent Exam Planner"
            text_body = f"Hello {user['name']},\n\nA password reset request was received for your account. Use token: {reset_token}"
            html_body = f"<p>Hello <strong>{user['name']}</strong>,</p><p>A password reset request was received for your Intelligent Exam Planner account.</p><p>Reset Token: <code>{reset_token}</code></p>"
            send_email_message(user["email"], subject, text_body, html_body)
        except Exception as mail_err:
            logger.warning("Could not send reset email: %s", mail_err)

        return jsonify({
            "message": "Password reset instructions have been sent to your email.",
            "success": True,
            "reset_token": reset_token
        }), 200

    except Exception as e:
        logger.exception("Forgot password request failed")
        return jsonify({"message": "Failed to process forgot password request", "error": str(e)}), 500


@auth_bp.route("/api/reset-password", methods=["POST"])
@rate_limit(max_requests=5, window_seconds=60)
def reset_password():
    """Reset user password using verified email and new password."""
    data = request.get_json(silent=True) or {}
    email = data.get("email", "").strip().lower()
    new_password = data.get("new_password") or data.get("password")

    if not email or not new_password:
        return jsonify({"message": "Email and new password are required", "success": False}), 400

    if len(new_password) < 6:
        return jsonify({"message": "Password must be at least 6 characters long", "success": False}), 400

    try:
        with get_cursor(dictionary=True) as (cursor, conn):
            cursor.execute("SELECT id, name FROM users WHERE email = %s", (email,))
            user = cursor.fetchone()

            if not user:
                return jsonify({"message": "User not found", "success": False}), 404

            hashed = generate_password_hash(new_password)
            cursor.execute("UPDATE users SET password = %s WHERE id = %s", (hashed, user["id"]))
            conn.commit()

        return jsonify({
            "message": "Password has been successfully reset! You can now log in.",
            "success": True
        }), 200

    except Exception as e:
        logger.exception("Password reset failed")
        return jsonify({"message": "Failed to reset password", "error": str(e)}), 500
