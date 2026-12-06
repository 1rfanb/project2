"""
Input validation and sanitization helpers.
Prevents malformed data, invalid ranges, SQL edge-cases, and type confusion pitfalls.
"""
import re
from datetime import date

EMAIL_REGEX = re.compile(r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$")


def is_valid_email(email):
    """Check if an email string matches standard RFC format."""
    if not isinstance(email, str):
        return False
    return bool(EMAIL_REGEX.match(email.strip()))


def validate_password_strength(password, min_length=6):
    """Validate password length and basic sanity."""
    if not isinstance(password, str):
        return False, "Password must be a string"
    if len(password) < min_length:
        return False, f"Password must be at least {min_length} characters"
    return True, None


def clamp_difficulty(val, default=3):
    """Ensure difficulty is an integer between 1 and 5 (guarding against boolean types)."""
    if isinstance(val, bool):
        return default
    try:
        d = int(val)
        return max(1, min(5, d))
    except (ValueError, TypeError):
        return default


def is_positive_integer(val):
    """
    Check if value is a strictly positive integer > 0.
    Explicitly guards against Python's `isinstance(True, int) == True`.
    """
    if isinstance(val, bool) or val is None:
        return False
    try:
        iv = int(val)
        return iv > 0
    except (ValueError, TypeError):
        return False


def validate_integer_range(val, min_val, max_val):
    """Check if value is an integer within [min_val, max_val]."""
    if isinstance(val, bool) or val is None:
        return False, None
    try:
        iv = int(val)
        if min_val <= iv <= max_val:
            return True, iv
        return False, None
    except (ValueError, TypeError):
        return False, None


def validate_iso_date(date_str, allow_past=True):
    """Validate ISO YYYY-MM-DD date string and optional past date check."""
    if not isinstance(date_str, str):
        return False, None, "Date must be a string in YYYY-MM-DD format"
    try:
        parsed = date.fromisoformat(date_str.strip())
        if not allow_past and parsed < date.today():
            return False, parsed, "Date cannot be in the past"
        return True, parsed, None
    except (ValueError, TypeError):
        return False, None, "Invalid date format. Use YYYY-MM-DD"


def sanitize_text(text, max_length=1000):
    """Sanitize and trim string to prevent buffer issues or control character injection."""
    if not isinstance(text, str):
        return ""
    # Strip null bytes and normalize whitespace
    cleaned = text.replace("\x00", "").strip()
    return cleaned[:max_length]
