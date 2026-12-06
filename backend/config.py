"""
Centralized Application Configuration for Intelligent Exam Planner.
Loads environment variables safely with robust defaults and validation.
"""
import os
from dotenv import load_dotenv

basedir = os.path.abspath(os.path.dirname(__file__))
load_dotenv(os.path.join(basedir, ".env"))
load_dotenv()  # fallback to root if present


class Config:
    """Base application settings."""
    # Database settings
    DB_HOST = os.getenv("DB_HOST", "localhost")
    DB_PORT = int(os.getenv("DB_PORT", "3306"))
    DB_USER = os.getenv("DB_USER")
    DB_PASSWORD = os.getenv("DB_PASSWORD")
    DB_NAME = os.getenv("DB_NAME", "intelligent_exam_planner")
    DB_POOL_NAME = os.getenv("DB_POOL_NAME", "exam_planner_pool")
    DB_POOL_SIZE = int(os.getenv("DB_POOL_SIZE", "10"))

    # Flask settings
    FLASK_HOST = os.getenv("FLASK_HOST", "127.0.0.1")
    PORT = int(os.getenv("PORT", "5000"))
    DEBUG = os.getenv("FLASK_DEBUG", "false").lower() in ("1", "true", "yes")
    MAX_CONTENT_LENGTH = int(os.getenv("MAX_CONTENT_LENGTH", str(50 * 1024 * 1024)))
    SECRET_KEY = os.getenv("SECRET_KEY", "exam_planner_secret_key_change_in_production")
    TOKEN_EXPIRY_SECONDS = int(os.getenv("TOKEN_EXPIRY_SECONDS", str(86400 * 7)))

    # Frontend settings
    FRONTEND_DIR = os.path.abspath(os.getenv("FRONTEND_DIR", os.path.join(basedir, "..", "frontend")))

    # Uploads settings
    UPLOAD_FOLDER = os.path.abspath(os.getenv("UPLOAD_FOLDER", os.path.join(basedir, "uploads")))
    GROUP_RESOURCES_FOLDER = os.path.abspath(os.getenv("GROUP_RESOURCES_FOLDER", os.path.join(basedir, "uploads", "group_resources")))
    ALLOWED_EXTENSIONS = {"pdf", "docx", "txt", "png", "jpg", "jpeg"}
    MAX_UPLOAD_SIZE = int(os.getenv("MAX_UPLOAD_SIZE", str(50 * 1024 * 1024)))
    TESSERACT_CMD = os.getenv("TESSERACT_CMD")

    # SMTP & Email Notifications
    SMTP_SERVER = os.getenv("SMTP_SERVER", "")
    SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USERNAME = os.getenv("SMTP_USERNAME", "")
    SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
    SMTP_USE_TLS = os.getenv("SMTP_USE_TLS", "true").lower() in ("1", "true", "yes")
    SMTP_FROM_EMAIL = os.getenv("SMTP_FROM_EMAIL", "reminders@intelligentexamplanner.com")
    REMINDER_CHECK_INTERVAL_SECONDS = int(os.getenv("REMINDER_CHECK_INTERVAL_SECONDS", "3600"))

    # Rate limiting settings
    RATE_LIMIT_ENABLED = os.getenv("RATE_LIMIT_ENABLED", "true").lower() in ("1", "true", "yes")
    RATE_LIMIT_LOGIN_MAX = int(os.getenv("RATE_LIMIT_LOGIN_MAX", "10"))
    RATE_LIMIT_LOGIN_WINDOW = int(os.getenv("RATE_LIMIT_LOGIN_WINDOW", "60"))
    RATE_LIMIT_AI_MAX = int(os.getenv("RATE_LIMIT_AI_MAX", "30"))
    RATE_LIMIT_AI_WINDOW = int(os.getenv("RATE_LIMIT_AI_WINDOW", "60"))

    # AI & Analysis settings
    AI_API_KEY = os.getenv("AI_API_KEY") or os.getenv("GEMINI_API_KEY") or os.getenv("OPENAI_API_KEY")
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY") or AI_API_KEY
    GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
    AI_PROVIDER = os.getenv("AI_PROVIDER", "auto")

    # Cache settings
    CACHE_DEFAULT_TIMEOUT = int(os.getenv("CACHE_DEFAULT_TIMEOUT", "60"))

    # Logging settings
    LOG_DIR = os.path.abspath(os.getenv("LOG_DIR", os.path.join(basedir, "logs")))
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")

    # CORS settings
    CORS_ORIGINS = [
        origin.strip()
        for origin in os.getenv(
            "CORS_ORIGINS",
            "http://127.0.0.1:5500,http://localhost:5500,http://127.0.0.1:3000,http://localhost:3000,http://127.0.0.1:5000,http://localhost:5000",
        ).split(",")
        if origin.strip()
    ]


    @classmethod
    def validate(cls):
        """Ensure critical database credentials are present."""
        required = ("DB_HOST", "DB_USER", "DB_PASSWORD", "DB_NAME")
        missing = [key for key in required if getattr(cls, key) is None]
        if missing:
            raise RuntimeError(
                f"Missing required database environment variables: {', '.join(missing)}. "
                "Ensure your local .env is configured."
            )
