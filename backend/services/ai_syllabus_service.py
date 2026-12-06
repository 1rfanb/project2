"""
AI Syllabus Extraction and Structuring Engine.
Uses LLMs (OpenAI/Gemini) when configured, with a robust deterministic
fallback parser that extracts Units, Topics, Subtopics, Difficulty (1-5),
and Estimated Study Durations, validated via Pydantic.
"""
import re
import json
import logging
from typing import List, Optional
from pydantic import BaseModel, Field, ValidationError

from config import Config

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# 1. Pydantic Schemas for Syllabus Extraction
# ---------------------------------------------------------------------------

class TopicItem(BaseModel):
    topic_name: str
    subtopics: List[str] = Field(default_factory=list)
    difficulty: int = Field(default=3, ge=1, le=5)
    estimated_duration: int = Field(default=60, ge=15, le=360)
    important_concepts: List[str] = Field(default_factory=list)
    learning_objectives: List[str] = Field(default_factory=list)


class UnitItem(BaseModel):
    unit_number: int = Field(default=1, ge=1)
    unit_name: str
    topics: List[TopicItem] = Field(default_factory=list)


class SyllabusExtractionResult(BaseModel):
    subject_name: Optional[str] = "Syllabus"
    units: List[UnitItem] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 2. Heuristic Difficulty and Duration Estimators
# ---------------------------------------------------------------------------

HARD_KEYWORDS = {
    "advanced", "complex", "optimization", "architecture", "algorithm",
    "algorithms", "concurrency", "distributed", "security", "cryptography",
    "calculus", "differential", "compiler", "deep learning", "neural",
    "asynchronous", "dynamic programming", "graph", "tree", "memory management"
}

EASY_KEYWORDS = {
    "introduction", "basics", "fundamental", "fundamentals", "overview",
    "syntax", "history", "environment", "prerequisites", "definitions",
    "concept", "concepts", "simple", "elementary"
}


def estimate_topic_difficulty(topic_name: str, subtopics: List[str]) -> int:
    """Estimate difficulty from 1 (easiest) to 5 (most difficult) based on keywords."""
    combined_words = set(re.findall(r"\w+", f"{topic_name} {' '.join(subtopics)}".lower()))

    hard_matches = len(combined_words.intersection(HARD_KEYWORDS))
    easy_matches = len(combined_words.intersection(EASY_KEYWORDS))

    if hard_matches >= 2:
        return 5
    elif hard_matches == 1:
        return 4
    elif easy_matches >= 2:
        return 1
    elif easy_matches == 1:
        return 2
    return 3


def estimate_topic_duration(difficulty: int, subtopics_count: int) -> int:
    """Estimate study duration in minutes (between 30 and 180)."""
    base_minutes = 30 + (difficulty * 15)  # 45 to 105 mins base
    added_for_subtopics = min(60, subtopics_count * 15)
    return min(180, base_minutes + added_for_subtopics)


# ---------------------------------------------------------------------------
# 3. Deterministic Rule-Based Fallback Parser
# ---------------------------------------------------------------------------

UNIT_REGEX = re.compile(
    r"(?:^|\n)\s*(?:UNIT|MODULE|CHAPTER|PART)\s*[-–:]?\s*([0-9IVXLCDM]+)[\.\s:–-]+([^\n]+)",
    re.IGNORECASE
)

BULLET_REGEX = re.compile(
    r"^\s*(?:[0-9]{1,2}[\.\)]|[a-zA-Z][\.\)]|[\*\-•–]|(?:Topic\s*\d+[:\.\s]))\s*(.*)$"
)


def _roman_to_int(roman_str: str) -> int:
    """Convert Roman numeral or string digits to integer."""
    clean = roman_str.strip().upper()
    if clean.isdigit():
        return int(clean)
    roman_map = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
    val = 0
    prev = 0
    for ch in reversed(clean):
        curr = roman_map.get(ch, 0)
        if curr >= prev:
            val += curr
        else:
            val -= curr
        prev = curr
    return val if val > 0 else 1


def fallback_parse_syllabus(raw_text: str, subject_name: str = "Subject Syllabus") -> SyllabusExtractionResult:
    """
    Deterministically segment raw text into Units, Topics, Subtopics,
    Difficulty, and Estimated Study Duration.
    Guarantees valid, non-empty, and deduplicated structured syllabus output.
    """
    if not raw_text or not raw_text.strip():
        return SyllabusExtractionResult(
            subject_name=subject_name,
            units=[
                UnitItem(
                    unit_number=1,
                    unit_name="General Curriculum",
                    topics=[
                        TopicItem(
                            topic_name="Core Topics",
                            subtopics=["General Overview"],
                            difficulty=3,
                            estimated_duration=60,
                            important_concepts=["Core Concepts"],
                            learning_objectives=["Understand subject syllabus"]
                        )
                    ]
                )
            ]
        )

    # 1. Look for Unit / Module headers
    unit_matches = list(UNIT_REGEX.finditer(raw_text))
    units_data = []

    if unit_matches:
        for idx, match in enumerate(unit_matches):
            raw_num = match.group(1).strip()
            unit_num = _roman_to_int(raw_num) or (idx + 1)
            unit_name = match.group(2).strip().strip(":-–. ") or f"Unit {unit_num}"

            start_pos = match.end()
            end_pos = unit_matches[idx + 1].start() if idx + 1 < len(unit_matches) else len(raw_text)
            section_text = raw_text[start_pos:end_pos].strip()

            topics = _extract_topics_from_section(section_text)
            if not topics:
                # If no bullet points found, treat the unit name as topic
                topics = [
                    TopicItem(
                        topic_name=unit_name,
                        subtopics=[],
                        difficulty=3,
                        estimated_duration=60,
                        important_concepts=[unit_name],
                        learning_objectives=[f"Understand {unit_name}"]
                    )
                ]

            units_data.append(UnitItem(
                unit_number=unit_num,
                unit_name=unit_name,
                topics=topics
            ))
    else:
        # No explicit Unit headers; treat as a single structured syllabus unit
        topics = _extract_topics_from_section(raw_text)
        if not topics:
            # Fallback to line chunks
            lines = [l.strip() for l in raw_text.splitlines() if len(l.strip()) > 3 and not l.strip().isdigit()]
            for line in lines[:15]:
                topics.append(
                    TopicItem(
                        topic_name=line[:80],
                        subtopics=[],
                        difficulty=estimate_topic_difficulty(line, []),
                        estimated_duration=60,
                        important_concepts=[line[:50]],
                        learning_objectives=[f"Master {line[:50]}"]
                    )
                )

        if not topics:
            topics = [
                TopicItem(
                    topic_name="Core Concepts",
                    subtopics=["Fundamentals"],
                    difficulty=3,
                    estimated_duration=60,
                    important_concepts=["Core Principles"],
                    learning_objectives=["Understand primary curriculum"]
                )
            ]

        units_data.append(UnitItem(
            unit_number=1,
            unit_name="Module 1: Comprehensive Syllabus",
            topics=topics
        ))

    return SyllabusExtractionResult(
        subject_name=subject_name,
        units=units_data
    )


def _extract_topics_from_section(text: str) -> List[TopicItem]:
    """Parse a unit section text into structured TopicItem list."""
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    topics: List[TopicItem] = []
    seen_topic_names = set()

    for line in lines:
        # Ignore noisy header lines
        if any(h in line.lower() for h in ["syllabus", "page ", "credit", "hours", "total marks", "course outcome"]):
            continue

        match = BULLET_REGEX.match(line)
        cleaned_line = match.group(1).strip() if match else line.strip()

        if len(cleaned_line) < 3 or len(cleaned_line) > 180:
            continue

        # Check if line contains colon or dash separating topic and subtopics
        topic_name = cleaned_line
        subtopics = []

        for sep in [":", " - ", " – "]:
            if sep in cleaned_line:
                parts = cleaned_line.split(sep, 1)
                if len(parts[0].strip()) >= 3 and len(parts[1].strip()) >= 3:
                    topic_name = parts[0].strip()
                    raw_sub = parts[1].strip()
                    subtopics = [
                        s.strip()
                        for s in re.split(r"[,;/]+", raw_sub)
                        if len(s.strip()) >= 2
                    ]
                break

        # If subtopics were not found by separator, check comma separation for longer lines
        if not subtopics and len(cleaned_line) > 50 and "," in cleaned_line:
            parts = [s.strip() for s in cleaned_line.split(",") if len(s.strip()) >= 2]
            if len(parts) >= 2:
                topic_name = parts[0]
                subtopics = parts[1:]

        norm_name = topic_name.lower()
        if norm_name in seen_topic_names:
            continue
        seen_topic_names.add(norm_name)

        diff = estimate_topic_difficulty(topic_name, subtopics)
        dur = estimate_topic_duration(diff, len(subtopics))

        # Important concepts: subtopics or key nouns
        important = subtopics[:4] if subtopics else [topic_name]
        objectives = [f"Understand and apply concepts of {topic_name}"]

        topics.append(TopicItem(
            topic_name=topic_name,
            subtopics=subtopics,
            difficulty=diff,
            estimated_duration=dur,
            important_concepts=important,
            learning_objectives=objectives
        ))

    return topics


# ---------------------------------------------------------------------------
# 4. LLM-Powered Semantic Analysis Pipeline
# ---------------------------------------------------------------------------

def _call_gemini_api(prompt: str, json_mode: bool = True) -> Optional[str]:
    """Call Google Generative Language REST API directly without extra dependencies."""
    if not Config.AI_API_KEY:
        return None

    import json
    import urllib.request
    import urllib.error

    models_to_try = []
    for m in (Config.GEMINI_MODEL, "gemini-3.5-flash-lite", "gemini-flash-lite-latest", "gemini-3-flash-preview", "gemini-flash-latest"):
        if m and m not in models_to_try:
            models_to_try.append(m)
    generation_config = {
        "temperature": 0.1,
        "maxOutputTokens": 2500,
    }
    if json_mode:
        generation_config["responseMimeType"] = "application/json"

    payload = {
        "contents": [
            {
                "parts": [{"text": prompt}]
            }
        ],
        "generationConfig": generation_config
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
            with urllib.request.urlopen(req, timeout=15) as resp:
                resp_json = json.loads(resp.read().decode("utf-8"))
                candidates = resp_json.get("candidates", [])
                if candidates:
                    parts = candidates[0].get("content", {}).get("parts", [])
                    if parts and "text" in parts[0]:
                        return parts[0]["text"].strip()
        except urllib.error.HTTPError as http_err:
            logger.info("Gemini model %s returned HTTP %s: %s", model, http_err.code, http_err.reason)
            continue
        except Exception as err:
            logger.info("Gemini syllabus request failed: %s", err)
            break

    return None


def _call_llm_for_syllabus(raw_text: str, subject_name: str) -> Optional[str]:
    """Call external LLM (Gemini / OpenAI) with structured output instructions."""
    if not Config.AI_API_KEY:
        return None

    # Truncate text to avoid token overflows (max ~18,000 characters)
    truncated_text = raw_text[:18000]

    system_prompt = (
        "You are an expert curriculum and syllabus extraction engine. "
        "Analyze the provided syllabus text and return a strictly valid JSON document. "
        "Do NOT wrap with markdown fences or other text. Return ONLY the JSON object.\n"
        "Schema:\n"
        "{\n"
        f'  "subject_name": "{subject_name}",\n'
        '  "units": [\n'
        "    {\n"
        '      "unit_number": 1,\n'
        '      "unit_name": "Unit Title",\n'
        '      "topics": [\n'
        "        {\n"
        '          "topic_name": "Topic Name",\n'
        '          "subtopics": ["Subtopic 1", "Subtopic 2"],\n'
        '          "difficulty": 3,\n'
        '          "estimated_duration": 60,\n'
        '          "important_concepts": ["Concept 1"],\n'
        '          "learning_objectives": ["Objective 1"]\n'
        "        }\n"
        "      ]\n"
        "    }\n"
        "  ]\n"
        "}"
    )

    user_prompt = f"{system_prompt}\n\nSubject: {subject_name}\n\nSyllabus Content:\n{truncated_text}"

    # Determine provider priority based on Config or key prefix
    key = Config.AI_API_KEY or ""
    provider = getattr(Config, "AI_PROVIDER", "auto").lower()

    # 1. If Gemini or auto with Gemini key (starts with AIza or AQ.)
    if provider in ("gemini", "auto") or key.startswith(("AIza", "AQ.")):
        gemini_result = _call_gemini_api(user_prompt, json_mode=True)
        if gemini_result:
            return gemini_result

    # 2. Try OpenAI client
    try:
        from openai import OpenAI
        client = OpenAI(api_key=Config.AI_API_KEY, timeout=20.0)
        completion = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"Subject: {subject_name}\n\nSyllabus Content:\n{truncated_text}"}
            ],
            response_format={"type": "json_object"},
            temperature=0.1,
            max_tokens=2500
        )
        content = completion.choices[0].message.content.strip()
        if content:
            return content
    except Exception as openai_err:
        logger.info("OpenAI syllabus analysis unavailable: %s", openai_err)

    return None


def parse_and_structure_syllabus(raw_text: str, subject_name: str = "Subject Syllabus") -> SyllabusExtractionResult:
    """
    Main entry point: Parse raw syllabus text into structured SyllabusExtractionResult.
    Tries LLM semantic structuring first when configured; safely falls back to
    deterministic NLP rule parser if LLM fails or is unconfigured.
    Guarantees validation through Pydantic.
    """
    # 1. Attempt LLM extraction if API key configured
    if Config.AI_API_KEY:
        try:
            llm_json_str = _call_llm_for_syllabus(raw_text, subject_name)
            if llm_json_str:
                clean_json_str = llm_json_str.strip()
                if clean_json_str.startswith("```"):
                    clean_json_str = re.sub(r"^```(?:json)?|```$", "", clean_json_str, flags=re.MULTILINE).strip()

                parsed_model = SyllabusExtractionResult.model_validate_json(clean_json_str)
                # Ensure at least 1 unit and 1 topic were extracted
                if parsed_model.units and any(u.topics for u in parsed_model.units):
                    logger.info("Successfully extracted structured syllabus using LLM for '%s'", subject_name)
                    return parsed_model
        except (ValidationError, Exception) as llm_err:
            logger.warning("LLM syllabus parsing failed or produced invalid schema: %s. Using deterministic fallback.", llm_err)

    # 2. Deterministic Rule-Based Fallback
    logger.info("Running deterministic rule-based syllabus parser for '%s'", subject_name)
    return fallback_parse_syllabus(raw_text, subject_name)
