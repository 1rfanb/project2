"""
Centralized logging configuration with file rotation, request ID tracking,
and sensitive data redaction.
"""
import os
import re
import time
import uuid
import logging
from logging.handlers import RotatingFileHandler
from flask import g, request, has_request_context
from config import Config

SENSITIVE_PATTERNS = [
    (re.compile(r"('password'|\"password\"|password)\s*[:=]\s*['\"][^'\"]+['\"]", re.IGNORECASE), r"\1: '***REDACTED***'"),
    (re.compile(r"Bearer\s+[a-zA-Z0-9_\-\.]+", re.IGNORECASE), "Bearer ***REDACTED***"),
    (re.compile(r"('token'|\"token\"|token)\s*[:=]\s*['\"][^'\"]+['\"]", re.IGNORECASE), r"\1: '***REDACTED***'"),
]


class SensitiveDataFilter(logging.Filter):
    """Filter that masks passwords, bearer tokens, and secrets from all log output."""

    def filter(self, record):
        if isinstance(record.msg, str):
            for pattern, replacement in SENSITIVE_PATTERNS:
                record.msg = pattern.sub(replacement, record.msg)
        return True


class RequestContextFilter(logging.Filter):
    """Injects current request_id into log records."""

    def filter(self, record):
        if has_request_context():
            record.request_id = getattr(g, "request_id", "-")
        else:
            record.request_id = "-"
        return True


def setup_logging(app):
    """Configure centralized rotating logging and request tracking middleware."""
    log_dir = Config.LOG_DIR
    os.makedirs(log_dir, exist_ok=True)
    log_file = os.path.join(log_dir, "app.log")

    log_level = getattr(logging, Config.LOG_LEVEL.upper(), logging.INFO)
    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] [%(name)s] [req:%(request_id)s]: %(message)s"
    )

    # Rotating file handler (10MB per file, max 5 backup files)
    file_handler = RotatingFileHandler(
        log_file,
        maxBytes=10 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8"
    )
    file_handler.setLevel(log_level)
    file_handler.setFormatter(formatter)
    file_handler.addFilter(RequestContextFilter())
    file_handler.addFilter(SensitiveDataFilter())

    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setLevel(log_level)
    console_handler.setFormatter(formatter)
    console_handler.addFilter(RequestContextFilter())
    console_handler.addFilter(SensitiveDataFilter())

    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)

    # Avoid duplicate handlers on re-init
    if not any(isinstance(h, RotatingFileHandler) for h in root_logger.handlers):
        root_logger.addHandler(file_handler)
    if not any(isinstance(h, logging.StreamHandler) and not isinstance(h, RotatingFileHandler) for h in root_logger.handlers):
        root_logger.addHandler(console_handler)

    # Middleware: Request ID and performance logging
    @app.before_request
    def before_request_logger():
        g.request_start_time = time.time()
        # Accept external request ID if forwarded, otherwise generate
        g.request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]

    @app.after_request
    def after_request_logger(response):
        duration_ms = round((time.time() - getattr(g, "request_start_time", time.time())) * 1000, 2)
        req_id = getattr(g, "request_id", "-")
        response.headers["X-Request-ID"] = req_id

        # Skip spamming logs for static health probes
        if request.path != "/api/health":
            app.logger.info(
                "%s %s -> %s (%s ms)",
                request.method,
                request.path,
                response.status_code,
                duration_ms
            )
        return response
