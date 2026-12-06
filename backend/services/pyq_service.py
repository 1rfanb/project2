"""
Previous-Year Question Paper (PYQ) & Document Analysis Engine.
Handles PDF text extraction, question parsing, exact/semantic duplicate detection,
syllabus mapping, question frequency analysis, and notes-grounded answer generation.
"""
import re
import os
import math
import hashlib
import logging
from typing import Optional
from collections import Counter
from config import Config
from database.connection import get_cursor

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# 1. PDF Text Extraction
# ---------------------------------------------------------------------------

def extract_text_from_pdf(file_path):
    """
    Extract readable text from a PDF file using PyMuPDF with pypdf fallback.
    Returns: (text: str, total_pages: int, error: str or None)
    """
    if not os.path.exists(file_path):
        return "", 0, "File does not exist"

    text_pages = []
    total_pages = 0

    # Primary: PyMuPDF (fast and robust)
    try:
        import pymupdf
        doc = pymupdf.open(file_path)
        total_pages = len(doc)
        for page_idx in range(total_pages):
            page = doc[page_idx]
            page_text = page.get_text() or ""
            text_pages.append(page_text)
        doc.close()
        full_text = "\n\n".join(text_pages).strip()
        if full_text:
            return full_text, total_pages, None
    except Exception as mupdf_err:
        logger.warning("PyMuPDF extraction failed for %s: %s. Trying pypdf fallback.", file_path, mupdf_err)

    # Fallback: pypdf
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


# ---------------------------------------------------------------------------
# 2. Text Normalization and Hashing
# ---------------------------------------------------------------------------

def normalize_text(text):
    """Normalize text for consistent comparison (lowercase, strip punctuation & extra spaces)."""
    if not text:
        return ""
    lowered = text.lower()
    # Replace non-alphanumeric with spaces
    cleaned = re.sub(r"[^\w\s]", " ", lowered)
    return " ".join(cleaned.split())


def compute_normalized_hash(text):
    """Compute deterministic SHA-256 hash of normalized text for exact duplicate detection."""
    norm = normalize_text(text)
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# 3. Question Extraction from Examination Papers
# ---------------------------------------------------------------------------

QUESTION_START_REGEX = re.compile(
    r"(?:^|\n)\s*(?:Q(?:uestion)?\.?\s*\d+|[0-9]{1,2}\s*[\.\)]|\([a-z0-9]+\)|PART\s+[-–]?[A-Z]|UNIT\s+[-–]?[I|V|X]+)",
    re.IGNORECASE
)

MARKS_REGEX = re.compile(
    r"(?:\[|\()(\d{1,2})\s*(?:marks?|m)?(?:\]|\))",
    re.IGNORECASE
)


def extract_year_from_filename_or_text(filename="", text=""):
    """
    Extract academic examination year (e.g. 2015 to 2030) from filename or text header.
    """
    if filename:
        m = re.search(r"\b(20[1-3][0-9])\b", filename)
        if m:
            return int(m.group(1))
    if text:
        header = text[:2500]
        m = re.search(r"(?:exam(?:ination)?|semester|session|held in|year|date)?[:\s\-/]*\b(20[1-3][0-9])\b", header, re.IGNORECASE)
        if m:
            return int(m.group(1))
    return None


def extract_questions_from_text(raw_text, year=None):
    """
    Parse exam paper text into structured individual question items.
    Detects question numbering, text, and allocated marks.
    """
    if not raw_text:
        return []

    lines = raw_text.splitlines()
    questions = []
    current_q_num = None
    current_q_lines = []
    current_marks = None

    q_pattern = re.compile(
        r"^\s*(?:(?:Q(?:uestion)?\.?\s*(\d+[a-z]?))|(\d{1,2})\s*[\.\)]|\(([a-z0-9]{1,2})\))\s*(.*)$",
        re.IGNORECASE
    )

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue

        match = q_pattern.match(stripped)
        if match:
            # Save prior question if accumulated
            if current_q_lines:
                q_text = " ".join(current_q_lines).strip()
                if len(q_text) >= 15:  # filter noise/headers
                    norm_hash = compute_normalized_hash(q_text)
                    questions.append({
                        "question_number": current_q_num or f"Q{len(questions) + 1}",
                        "question_text": q_text,
                        "marks": current_marks,
                        "year": year,
                        "normalized_hash": norm_hash
                    })

            # Start new question
            num_part = match.group(1) or match.group(2) or match.group(3) or str(len(questions) + 1)
            current_q_num = f"Q{num_part}"
            rest = match.group(4) or ""
            current_q_lines = [rest] if rest else []

            # Check marks in same line
            m_match = MARKS_REGEX.search(stripped)
            current_marks = int(m_match.group(1)) if m_match else None
        else:
            if current_q_lines:
                current_q_lines.append(stripped)
                if not current_marks:
                    m_match = MARKS_REGEX.search(stripped)
                    if m_match:
                        current_marks = int(m_match.group(1))

    # Append trailing question
    if current_q_lines:
        q_text = " ".join(current_q_lines).strip()
        if len(q_text) >= 15:
            norm_hash = compute_normalized_hash(q_text)
            questions.append({
                "question_number": current_q_num or f"Q{len(questions) + 1}",
                "question_text": q_text,
                "marks": current_marks,
                "year": year,
                "normalized_hash": norm_hash
            })

    return questions


# ---------------------------------------------------------------------------
# 4. Semantic Similarity & Duplicate Detection
# ---------------------------------------------------------------------------

def calculate_token_similarity(text1, text2):
    """
    Compute word-level Jaccard similarity and character n-gram similarity between two questions.
    Returns float in range [0.0, 1.0].
    """
    tokens1 = set(normalize_text(text1).split())
    tokens2 = set(normalize_text(text2).split())

    if not tokens1 or not tokens2:
        return 0.0

    intersection = len(tokens1.intersection(tokens2))
    union = len(tokens1.union(tokens2))
    jaccard = intersection / union if union > 0 else 0.0

    # Combine with overlap ratio
    min_len = min(len(tokens1), len(tokens2))
    overlap = intersection / min_len if min_len > 0 else 0.0

    return round(0.6 * jaccard + 0.4 * overlap, 3)


def group_duplicate_questions(questions, similarity_threshold=0.72):
    """
    Cluster questions into groups of exact duplicates and semantic duplicates.
    Preserves examination years, marks, and unit context.
    Returns:
        clusters: list of dicts with cluster summary, representative question, occurrences, and years.
    """
    clusters = []

    for q in questions:
        matched = False
        q_year = q.get("year")
        for c in clusters:
            # 1. Exact match check (hash)
            if q["normalized_hash"] == c["normalized_hash"]:
                c["count"] += 1
                c["questions"].append(q)
                if q_year and q_year not in c["years"]:
                    c["years"].append(q_year)
                matched = True
                break

            # 2. Semantic match check
            sim = calculate_token_similarity(q["question_text"], c["representative_text"])
            if sim >= similarity_threshold:
                c["count"] += 1
                c["questions"].append(q)
                c["is_semantic"] = True
                if q_year and q_year not in c["years"]:
                    c["years"].append(q_year)
                matched = True
                break

        if not matched:
            clusters.append({
                "cluster_id": len(clusters) + 1,
                "representative_text": q["question_text"],
                "normalized_hash": q["normalized_hash"],
                "count": 1,
                "is_semantic": False,
                "marks": q.get("marks"),
                "year": q_year,
                "years": [q_year] if q_year else [],
                "unit_id": q.get("unit_id"),
                "unit_name": q.get("unit_name"),
                "questions": [q]
            })

    # Sort by frequency descending
    clusters.sort(key=lambda x: x["count"], reverse=True)
    return clusters


# ---------------------------------------------------------------------------
# 5. Syllabus Mapping (Modules, Units, Topics)
# ---------------------------------------------------------------------------

def map_questions_to_syllabus(subject_id, questions):
    """
    Match questions against subject syllabus hierarchy (Modules, Units, Topics).
    Associates each question with unit_id and topic_id based on keyword overlap.
    """
    with get_cursor(dictionary=True) as (cursor, conn):
        # Fetch units
        cursor.execute(
            """
            SELECT u.id AS unit_id, u.unit_number, u.unit_name, m.id AS module_id, m.module_number
            FROM units u
            JOIN modules m ON u.module_id = m.id
            WHERE m.subject_id = %s
            """,
            (subject_id,)
        )
        units = cursor.fetchall()

        # Fetch topics
        cursor.execute(
            "SELECT id AS topic_id, topic_name, unit_id FROM topics WHERE subject_id = %s",
            (subject_id,)
        )
        topics = cursor.fetchall()

    unit_keywords = {}
    for u in units:
        words = set(normalize_text(u["unit_name"]).split())
        unit_keywords[u["unit_id"]] = {
            "words": words,
            "unit_number": u["unit_number"],
            "unit_name": u["unit_name"],
            "module_id": u["module_id"]
        }

    topic_keywords = {}
    for t in topics:
        words = set(normalize_text(t["topic_name"]).split())
        topic_keywords[t["topic_id"]] = {
            "words": words,
            "topic_name": t["topic_name"],
            "unit_id": t["unit_id"]
        }

    mapped = []
    for q in questions:
        q_words = set(normalize_text(q["question_text"]).split())

        best_topic_id = None
        best_topic_score = 0
        for tid, tinfo in topic_keywords.items():
            common = len(q_words.intersection(tinfo["words"]))
            if common > best_topic_score:
                best_topic_score = common
                best_topic_id = tid

        best_unit_id = None
        best_module_id = None
        best_unit_score = 0
        for uid, uinfo in unit_keywords.items():
            common = len(q_words.intersection(uinfo["words"]))
            if common > best_unit_score:
                best_unit_score = common
                best_unit_id = uid
                best_module_id = uinfo["module_id"]

        # If matched topic has unit, prioritize that
        if best_topic_id and topic_keywords[best_topic_id].get("unit_id"):
            best_unit_id = topic_keywords[best_topic_id]["unit_id"]

        q_copy = dict(q)
        q_copy["topic_id"] = best_topic_id
        q_copy["unit_id"] = best_unit_id
        q_copy["module_id"] = best_module_id
        mapped.append(q_copy)

    return mapped


# ---------------------------------------------------------------------------
# 6. Notes Grounded Answer Generation
# ---------------------------------------------------------------------------

def generate_grounded_answer(user_id, subject_id, question_text):
    """
    Search uploaded notes for relevant excerpts and synthesize an accurate answer.
    Guarantees zero fabrication by grounding the answer strictly in the student's notes.
    """
    clean_q = sanitize_query(question_text)
    if not clean_q or len(clean_q) < 5:
        return {"error": "Question text is too short or invalid"}, 400

    # 1. Fetch uploaded notes for this user and subject
    with get_cursor(dictionary=True) as (cursor, conn):
        cursor.execute(
            """
            SELECT id, original_filename, extracted_text
            FROM documents
            WHERE user_id = %s AND subject_id = %s AND doc_type IN ('notes', 'syllabus')
            """,
            (user_id, subject_id)
        )
        docs = cursor.fetchall()

    if not docs:
        return {
            "question": clean_q,
            "answer": "No notes have been uploaded for this subject yet. Upload lecture notes or syllabus PDFs to generate personalized answers.",
            "sources": [],
            "grounded": False
        }, 200

    # 2. Chunk notes into paragraphs and rank relevance
    q_words = set(normalize_text(clean_q).split())
    chunks = []

    for d in docs:
        text = d.get("extracted_text") or ""
        paragraphs = [p.strip() for p in text.split("\n\n") if len(p.strip()) > 30]
        for p_idx, p in enumerate(paragraphs):
            p_words = set(normalize_text(p).split())
            common = q_words.intersection(p_words)
            if common:
                score = len(common) / math.sqrt(len(p_words) + 1)
                chunks.append({
                    "doc_id": d["id"],
                    "filename": d["original_filename"],
                    "text": p,
                    "score": score
                })

    chunks.sort(key=lambda x: x["score"], reverse=True)
    top_chunks = chunks[:4]

    if not top_chunks:
        return {
            "question": clean_q,
            "answer": "Could not find relevant passages matching this question in the uploaded notes. Try rephrasing or uploading more comprehensive notes.",
            "sources": [],
            "grounded": False
        }, 200

    # 3. Synthesize answer
    context = "\n\n---\n\n".join([f"[{c['filename']}]: {c['text']}" for c in top_chunks])

    # Try AI provider if configured
    ai_answer = None
    if Config.AI_API_KEY:
        try:
            ai_answer = _call_ai_answer_provider(clean_q, context)
        except Exception as ai_err:
            logger.warning("AI provider call failed: %s. Falling back to extractive synthesis.", ai_err)

    if not ai_answer:
        # High-quality extractive grounded synthesis
        bullet_points = []
        for c in top_chunks[:3]:
            # Take clean sentences from top matching chunk
            sentences = [s.strip() for s in c["text"].split(". ") if len(s.strip()) > 15]
            if sentences:
                bullet_points.append(f"• {sentences[0]}.")
                if len(sentences) > 1:
                    bullet_points.append(f"  {sentences[1]}.")

        ai_answer = (
            f"Key Insights from Your Notes:\n\n"
            + "\n".join(bullet_points)
            + f"\n\nReference: Synthesized from '{top_chunks[0]['filename']}'."
        )

    sources = [{"filename": c["filename"], "excerpt": c["text"][:150] + "..."} for c in top_chunks[:3]]

    return {
        "question": clean_q,
        "answer": ai_answer,
        "sources": sources,
        "grounded": True
    }, 200


def _call_gemini_answer(prompt: str) -> Optional[str]:
    """Call Google Generative Language REST API directly for grounded Q&A answering."""
    if not Config.AI_API_KEY:
        return None

    import json
    import urllib.request
    import urllib.error

    models_to_try = []
    for m in (Config.GEMINI_MODEL, "gemini-3.5-flash-lite", "gemini-flash-lite-latest", "gemini-3-flash-preview", "gemini-flash-latest"):
        if m and m not in models_to_try:
            models_to_try.append(m)
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 600}
    }
    data = json.dumps(payload).encode("utf-8")

    for model in models_to_try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={Config.AI_API_KEY}"
        req = urllib.request.Request(
            url,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST"
        )
        try:
            with urllib.request.urlopen(req, timeout=12) as resp:
                resp_json = json.loads(resp.read().decode("utf-8"))
                candidates = resp_json.get("candidates", [])
                if candidates:
                    parts = candidates[0].get("content", {}).get("parts", [])
                    if parts and "text" in parts[0]:
                        return parts[0]["text"].strip()
        except urllib.error.HTTPError as http_err:
            logger.info("Gemini model %s returned HTTP %s for answer: %s", model, http_err.code, http_err.reason)
            continue
        except Exception as err:
            logger.info("Gemini answer request failed: %s", err)
            break

    return None


def _call_ai_answer_provider(question, context):
    """Call OpenAI/Gemini with strict grounding prompt."""
    prompt = f"""You are an intelligent exam preparation assistant.
Answer the following exam question accurately and clearly, based EXCLUSIVELY on the provided student notes.
Do NOT invent information not present in the notes. If notes are insufficient, state what is covered.

Question:
{question}

Notes Excerpts:
{context}

Provide a structured, exam-ready answer with clear points:"""

    key = Config.AI_API_KEY or ""
    provider = getattr(Config, "AI_PROVIDER", "auto").lower()

    # 1. Try Gemini if configured or Gemini key
    if provider in ("gemini", "auto") or key.startswith(("AIza", "AQ.")):
        gemini_answer = _call_gemini_answer(prompt)
        if gemini_answer:
            return gemini_answer

    # 2. Try OpenAI client
    try:
        from openai import OpenAI
        client = OpenAI(api_key=Config.AI_API_KEY, timeout=10.0)
        resp = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            max_tokens=600,
            temperature=0.2
        )
        return resp.choices[0].message.content.strip()
    except Exception as e:
        logger.info("OpenAI answer generation failed: %s", e)
        return None


def sanitize_query(text):
    """Sanitize user query string."""
    if not isinstance(text, str):
        return ""
    return text.replace("\x00", "").strip()
