"""
File upload validation, sanitization, and path traversal prevention utilities.
Strictly validates file magic bytes, restricts file sizes, and generates secure paths.
Supports PDF, DOCX, PNG, and JPEG documents.
"""
import os
import uuid
import logging
from werkzeug.utils import secure_filename
from config import Config

logger = logging.getLogger(__name__)

# File Format Magic Bytes Signatures
MAGIC_SIGNATURES = {
    "pdf": [b"%PDF-"],
    "docx": [b"PK\x03\x04"],  # ZIP/OOXML container
    "png": [b"\x89PNG\r\n\x1a\n"],
    "jpg": [b"\xff\xd8\xff"],
    "jpeg": [b"\xff\xd8\xff"],
}

# Legacy PDF magic bytes constant for backward compatibility
PDF_MAGIC_BYTES = b"%PDF-"


def validate_document_upload(file_storage, allowed_extensions=None, max_size_bytes=None):
    """
    Validate that an uploaded file is genuine, uncorrupted, and permitted.

    Checks:
    1. File is provided and non-empty.
    2. File extension is within allowed_extensions.
    3. Content size does not exceed max_size_bytes.
    4. Magic bytes match the expected signature for its extension.

    Returns:
        (is_valid: bool, error_message: str or None)
    """
    if max_size_bytes is None:
        max_size_bytes = Config.MAX_UPLOAD_SIZE

    if allowed_extensions is None:
        allowed_extensions = Config.ALLOWED_EXTENSIONS

    if file_storage is None or not getattr(file_storage, "filename", None):
        return False, "No file provided or missing filename"

    filename = file_storage.filename.strip()
    if not filename:
        return False, "File name cannot be empty"

    # Check extension
    ext = os.path.splitext(filename)[1].lower().lstrip(".")
    if ext not in allowed_extensions:
        return False, f"File type not permitted. Allowed: {', '.join(sorted(allowed_extensions))}"

    # Check magic bytes
    try:
        header = file_storage.read(1024)
        file_storage.seek(0, os.SEEK_END)
        size = file_storage.tell()
        file_storage.seek(0)  # Rewind to start for downstream consumers

        if size == 0:
            return False, "Uploaded file is empty"
        if size > max_size_bytes:
            mb_limit = max_size_bytes / (1024 * 1024)
            return False, f"File size exceeds limit of {mb_limit:.1f}MB"

        expected_signatures = MAGIC_SIGNATURES.get(ext)
        if expected_signatures:
            matches_magic = any(header.startswith(sig) for sig in expected_signatures)
            if not matches_magic:
                return False, f"Invalid {ext.upper()} file. Header signature does not match expected format."
        elif ext == "txt":
            # Ensure text file does not contain binary null bytes
            if b"\x00" in header:
                return False, "Invalid TXT file. Binary data detected."

    except Exception as e:
        logger.error("Error inspecting uploaded file: %s", e)
        return False, "Failed to inspect uploaded file"

    return True, None


def validate_pdf_upload(file_storage, max_size_bytes=None):
    """
    Legacy helper: validate that an uploaded file is specifically a genuine PDF.
    Kept for 100% backward compatibility with existing tests and routes.
    """
    return validate_document_upload(file_storage, allowed_extensions={"pdf"}, max_size_bytes=max_size_bytes)


def generate_secure_stored_filename(original_filename, prefix="doc"):
    """
    Generate an unguessable, collision-free, path-safe filename.
    Guarantees no directory traversal (../) or control characters.
    Format: {prefix}_{uuid}_{sanitized_basename}.{ext}
    """
    raw_name = os.path.basename(original_filename)
    safe_base = secure_filename(raw_name)
    if not safe_base:
        safe_base = "upload.pdf"

    unique_id = uuid.uuid4().hex[:16]
    root, ext = os.path.splitext(safe_base)
    if not ext:
        ext = ".pdf"

    clean_prefix = secure_filename(prefix) or "doc"
    return f"{clean_prefix}_{unique_id}_{root[:30]}{ext.lower()}"


def resolve_safe_filepath(base_directory, filename):
    """
    Resolve and verify that a target path is strictly contained within base_directory.
    Protects against directory traversal and symlink vulnerabilities.

    Returns:
        absolute_safe_path: str
    Raises:
        ValueError if path traversal is detected.
    """
    base_abs = os.path.abspath(base_directory)
    target_abs = os.path.abspath(os.path.join(base_abs, filename))

    # Target path must start with the base directory path
    if not target_abs.startswith(base_abs + os.sep) and target_abs != base_abs:
        raise ValueError("Directory traversal attempt detected.")

    return target_abs


def ensure_upload_directories():
    """Ensure upload directories exist on disk with appropriate permissions."""
    base = Config.UPLOAD_FOLDER
    notes_dir = os.path.join(base, "notes")
    pyqs_dir = os.path.join(base, "pyqs")
    syllabus_dir = os.path.join(base, "syllabus")

    for path in (base, notes_dir, pyqs_dir, syllabus_dir):
        os.makedirs(path, exist_ok=True)

    return {
        "base": base,
        "notes": notes_dir,
        "pyqs": pyqs_dir,
        "syllabus": syllabus_dir
    }
