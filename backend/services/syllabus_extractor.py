"""
Multi-Format Syllabus & Document Text Extraction Engine.
Supports PDF, Scanned PDF (with OCR), DOCX, and Images (PNG/JPG).
Handles graceful fallback if external OCR dependencies are missing.
"""
import os
import io
import shutil
import logging
from config import Config

logger = logging.getLogger(__name__)

# Check Tesseract availability once at startup
_OCR_AVAILABLE = None


def is_ocr_available():
    """Check whether Tesseract OCR binary is reachable and functional."""
    global _OCR_AVAILABLE
    if _OCR_AVAILABLE is not None:
        return _OCR_AVAILABLE

    try:
        import pytesseract
        from PIL import Image

        if getattr(Config, "TESSERACT_CMD", None) and os.path.exists(Config.TESSERACT_CMD):
            pytesseract.pytesseract.tesseract_cmd = Config.TESSERACT_CMD

        # Verify command can be found or executed
        cmd = pytesseract.pytesseract.tesseract_cmd
        if shutil.which(cmd) or os.path.exists(cmd):
            # Test a minimal blank image
            test_img = Image.new("RGB", (30, 30), color="white")
            pytesseract.image_to_string(test_img)
            _OCR_AVAILABLE = True
            logger.info("Tesseract OCR is available and initialized successfully.")
            return True
    except Exception as e:
        logger.info("Tesseract OCR is not available on this host: %s", e)

    _OCR_AVAILABLE = False
    return False


def extract_text_from_pdf(file_path):
    """
    Extract readable text from a PDF file using PyMuPDF.
    Detects scanned pages (< 40 text characters) and applies OCR where available.
    Falls back to pypdf if PyMuPDF fails.
    Returns: (text: str, total_pages: int, error: str or None)
    """
    if not os.path.exists(file_path):
        return "", 0, "File does not exist"

    text_pages = []
    total_pages = 0
    ocr_enabled = is_ocr_available()

    # Primary: PyMuPDF
    try:
        import pymupdf
        doc = pymupdf.open(file_path)
        total_pages = len(doc)

        for page_idx in range(total_pages):
            page = doc[page_idx]
            page_text = page.get_text() or ""

            # Scanned page detection: little or no extracted text
            if len(page_text.strip()) < 40 and ocr_enabled:
                try:
                    from PIL import Image
                    import pytesseract

                    pix = page.get_pixmap(dpi=150)
                    img = Image.open(io.BytesIO(pix.tobytes("png")))
                    ocr_text = pytesseract.image_to_string(img)
                    if ocr_text.strip():
                        page_text = ocr_text
                        logger.info("Page %d of %s OCR-processed (%d chars extracted)", page_idx + 1, os.path.basename(file_path), len(ocr_text))
                except Exception as ocr_err:
                    logger.warning("OCR failed for page %d of %s: %s", page_idx + 1, file_path, ocr_err)

            text_pages.append(page_text)

        doc.close()
        full_text = "\n\n".join(text_pages).strip()
        if full_text:
            return full_text, total_pages, None
    except Exception as mupdf_err:
        logger.warning("PyMuPDF extraction failed for %s: %s. Trying pypdf fallback.", file_path, mupdf_err)

    # Secondary: pypdf fallback
    try:
        import pypdf
        reader = pypdf.PdfReader(file_path)
        total_pages = len(reader.pages)
        for page in reader.pages:
            page_text = page.extract_text() or ""
            text_pages.append(page_text)
        full_text = "\n\n".join(text_pages).strip()
        return full_text, total_pages, None
    except Exception as pypdf_err:
        logger.error("All PDF extraction methods failed for %s: %s", file_path, pypdf_err)
        return "", 0, f"Failed to extract text from PDF: {str(pypdf_err)}"


def extract_text_from_docx(file_path):
    """
    Extract readable text and table content from a Microsoft Word (.docx) document.
    Returns: (text: str, total_pages: int, error: str or None)
    """
    if not os.path.exists(file_path):
        return "", 0, "File does not exist"

    try:
        import docx
        doc = docx.Document(file_path)
        lines = []

        # Extract paragraphs
        for p in doc.paragraphs:
            text = p.text.strip()
            if text:
                lines.append(text)

        # Extract tables
        for table in doc.tables:
            for row in table.rows:
                row_cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if row_cells:
                    lines.append(" | ".join(row_cells))

        full_text = "\n\n".join(lines).strip()
        # Rough estimation of pages for docx (~350 words per page)
        word_count = len(full_text.split())
        est_pages = max(1, (word_count // 350) + 1)
        return full_text, est_pages, None

    except Exception as docx_err:
        logger.exception("DOCX extraction failed for %s", file_path)
        return "", 0, f"Failed to extract text from DOCX: {str(docx_err)}"


def extract_text_from_image(file_path):
    """
    Extract readable text from an image (PNG, JPG, JPEG) using OCR.
    Returns: (text: str, total_pages: int, error: str or None)
    """
    if not os.path.exists(file_path):
        return "", 0, "File does not exist"

    if not is_ocr_available():
        return (
            "",
            1,
            "OCR engine (Tesseract) is not configured or available on the server. "
            "Please upload a standard text PDF or DOCX file."
        )

    try:
        from PIL import Image
        import pytesseract

        img = Image.open(file_path)
        text = pytesseract.image_to_string(img)
        full_text = text.strip()
        return full_text, 1, None
    except Exception as img_err:
        logger.exception("Image OCR extraction failed for %s", file_path)
        return "", 1, f"Failed to extract text from image: {str(img_err)}"


def extract_text_from_txt(file_path):
    """
    Extract readable text from a plain text (.txt) file.
    Supports UTF-8 with fallback to Latin-1 encoding.
    Returns: (text: str, total_pages: int, error: str or None)
    """
    if not os.path.exists(file_path):
        return "", 0, "File does not exist"

    try:
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()
        except UnicodeDecodeError:
            with open(file_path, "r", encoding="latin-1", errors="replace") as f:
                content = f.read()

        full_text = content.strip()
        word_count = len(full_text.split())
        est_pages = max(1, (word_count // 350) + 1)
        return full_text, est_pages, None
    except Exception as e:
        logger.exception("TXT extraction failed for %s", file_path)
        return "", 0, f"Failed to extract text from TXT: {str(e)}"


def extract_document_text(file_path, file_extension=None):
    """
    Central dispatcher to extract text from any supported document format.
    Supports: pdf, docx, txt, png, jpg, jpeg.
    Returns: (text: str, total_pages: int, error: str or None)
    """
    if not file_extension:
        file_extension = os.path.splitext(file_path)[1].lower().lstrip(".")
    else:
        file_extension = file_extension.lower().lstrip(".")

    if file_extension == "pdf":
        return extract_text_from_pdf(file_path)
    elif file_extension == "docx":
        return extract_text_from_docx(file_path)
    elif file_extension == "txt":
        return extract_text_from_txt(file_path)
    elif file_extension in ("png", "jpg", "jpeg"):
        return extract_text_from_image(file_path)
    else:
        return "", 0, f"Unsupported file extension: .{file_extension}"
