"""
AI Study Assistant Service — 10-Capability Academic Chatbot Engine.

Capabilities:
1. explain_concept  — Explain difficult topics in simple language with examples
2. study_schedule   — Suggest study schedules based on upcoming exams & available time
3. summarize_notes  — Turn uploaded or pasted study materials into concise summaries
4. solve_doubts     — Answer questions across programming, mathematics, science & more
5. analyze_syllabus — Understand syllabus topics and identify what needs attention
6. track_progress   — Explain completed topics and suggest what to study next
7. study_strategies — Revision techniques, time-management & exam preparation advice
8. programming      — Explain code, debug errors, and provide programming examples
9. exam_prep        — Generate practice questions and explain exam / PYQ concepts
10. group_assist    — Help students understand shared notes and group resources

Also preserves backwards-compatible modes: beginner, detailed, quick_revision, practice.
"""
import json
import logging
import re
import urllib.request
from datetime import date
from database.connection import get_cursor
from config import Config

logger = logging.getLogger(__name__)

MODE_SYSTEM_INSTRUCTIONS = {
    "explain_concept": (
        "Explain the concept in clear, simple language using an intuitive analogy, "
        "step-by-step breakdown, and concrete real-world or numeric examples."
    ),
    "beginner": (
        "Explain in simple, friendly beginner language with everyday analogies and examples."
    ),
    "detailed": (
        "Provide a thorough, structured academic explanation with mechanics, formulas, and applications."
    ),
    "study_schedule": (
        "Act as an academic planner. Using the student's upcoming exams, pending topics, and "
        "available time, create a realistic day-by-day or time-blocked study schedule with breaks."
    ),
    "summarize_notes": (
        "Turn the provided/uploaded study material or notes into a crisp, high-yield summary "
        "with key concepts, definitions, formulas, and bullet-point takeaways."
    ),
    "solve_doubts": (
        "Solve the student's academic doubt step by step across programming, mathematics, science, "
        "or engineering. Show reasoning, formulas/derivations, and final verified answer."
    ),
    "analyze_syllabus": (
        "Analyze the student's syllabus topics, difficulty ratings, and confidence levels. "
        "Highlight high-risk topics, blind spots, and logical study order."
    ),
    "track_progress": (
        "Review the student's completed vs. pending topics, study streak, and focus time. "
        "Summarize progress clearly and recommend the top 3 next topics to study."
    ),
    "study_strategies": (
        "Provide actionable revision strategies (active recall, spaced repetition, Pomodoro, "
        "Feynman technique), time-management plans, and exam-day advice."
    ),
    "programming": (
        "Act as a senior programming tutor. Explain code clearly, identify bugs and edge cases, "
        "provide clean working code examples in fenced markdown blocks, and explain time/space complexity."
    ),
    "exam_prep": (
        "Act as an exam coach. Generate realistic exam-style practice questions (MCQs and short/long "
        "answers) with detailed explanations and high-yield PYQ/exam-writing tips."
    ),
    "group_assist": (
        "Help the student understand shared study group notes and collaborative resources. "
        "Clarify key points from the shared materials and suggest discussion takeaways for their squad."
    ),
    "quick_revision": (
        "Provide a rapid, bulleted cheat-sheet with definitions, formulas, and exam traps."
    ),
    "practice": (
        "Provide interactive practice questions with step-by-step solutions."
    ),
}


def find_grounded_excerpts(user_id, query_text, subject_id=None, limit=3):
    """
    Search extracted text from user's uploaded documents (notes, PYQs, syllabus)
    to find relevant excerpts for grounding the assistant response.
    """
    words = [w.lower() for w in query_text.split() if len(w) > 3][:6]
    if not words:
        words = [query_text.lower()[:20]]

    with get_cursor(dictionary=True) as (cursor, _):
        params = [user_id]
        subj_filter = ""
        if subject_id:
            subj_filter = "AND subject_id = %s"
            params.append(subject_id)

        query = f"""
            SELECT id, original_filename, extracted_text
            FROM documents
            WHERE user_id = %s {subj_filter} AND extracted_text IS NOT NULL
            ORDER BY id DESC
            LIMIT 10
        """
        cursor.execute(query, tuple(params))
        docs = cursor.fetchall()

    matches = []
    for doc in docs:
        text = doc["extracted_text"] or ""
        text_lower = text.lower()

        best_pos = -1
        max_hits = 0
        for w in words:
            pos = text_lower.find(w)
            if pos != -1:
                window = text_lower[max(0, pos - 200):min(len(text_lower), pos + 400)]
                hits = sum(1 for word in words if word in window)
                if hits > max_hits:
                    max_hits = hits
                    best_pos = pos

        if best_pos != -1:
            snippet_start = max(0, best_pos - 100)
            snippet_end = min(len(text), best_pos + 350)
            snippet = text[snippet_start:snippet_end].replace("\n", " ").strip()
            if snippet_start > 0:
                snippet = "..." + snippet
            if snippet_end < len(text):
                snippet = snippet + "..."

            matches.append({
                "doc_id": doc["id"],
                "filename": doc["original_filename"],
                "snippet": snippet,
            })
            if len(matches) >= limit:
                break

    return matches


def gather_student_context(user_id, subject_id=None, group_id=None):
    """Gather real-time academic telemetry from MySQL to ground AI answers."""
    ctx = {
        "subjects": [],
        "exams": [],
        "topics": [],
        "completed_count": 0,
        "pending_count": 0,
        "weak_topics": [],
        "streak_days": 0,
        "total_points": 0,
        "focus_minutes": 0,
        "shared_notes": [],
        "group_resources": [],
    }

    with get_cursor(dictionary=True) as (cursor, _):
        # 1. Subjects
        if subject_id:
            cursor.execute(
                "SELECT id, name, difficulty FROM subjects WHERE user_id = %s AND id = %s",
                (user_id, subject_id),
            )
        else:
            cursor.execute(
                "SELECT id, name, difficulty FROM subjects WHERE user_id = %s ORDER BY difficulty DESC, id DESC LIMIT 12",
                (user_id,),
            )
        ctx["subjects"] = cursor.fetchall()

        # 2. Upcoming Exams
        subj_filter = "AND e.subject_id = %s" if subject_id else ""
        exam_params = [user_id, subject_id] if subject_id else [user_id]
        cursor.execute(
            f"""
            SELECT e.id, e.exam_date, e.exam_type, s.name AS subject_name, s.difficulty
            FROM exams e
            JOIN subjects s ON e.subject_id = s.id
            WHERE e.user_id = %s AND e.exam_date >= CURDATE() {subj_filter}
            ORDER BY e.exam_date ASC
            LIMIT 8
            """,
            tuple(exam_params),
        )
        today = date.today()
        exams = cursor.fetchall()
        for ex in exams:
            d = ex.get("exam_date")
            ex["days_left"] = (d - today).days if d else None
        ctx["exams"] = exams

        # 3. Topics & Progress
        topic_params = [user_id, subject_id] if subject_id else [user_id]
        cursor.execute(
            f"""
            SELECT t.id, t.topic_name, t.status, t.difficulty, t.confidence_level, s.name AS subject_name
            FROM topics t
            JOIN subjects s ON t.subject_id = s.id
            WHERE s.user_id = %s {("AND s.id = %s" if subject_id else "")}
            ORDER BY t.status ASC, t.confidence_level ASC, t.difficulty DESC
            LIMIT 40
            """,
            tuple(topic_params),
        )
        topics = cursor.fetchall()
        ctx["topics"] = topics
        ctx["completed_count"] = sum(1 for t in topics if t.get("status") == "completed")
        ctx["pending_count"] = sum(1 for t in topics if t.get("status") != "completed")
        ctx["weak_topics"] = [
            t for t in topics
            if t.get("status") != "completed" and (int(t.get("confidence_level") or 3) <= 2 or int(t.get("difficulty") or 3) >= 4)
        ][:6]

        # 4. Gamification & Focus stats
        cursor.execute(
            "SELECT total_points, current_streak_days FROM user_points WHERE user_id = %s",
            (user_id,),
        )
        pts = cursor.fetchone()
        if pts:
            ctx["total_points"] = int(pts.get("total_points") or 0)
            ctx["streak_days"] = int(pts.get("current_streak_days") or 0)

        cursor.execute(
            "SELECT COALESCE(SUM(duration_minutes), 0) AS mins FROM focus_sessions WHERE user_id = %s",
            (user_id,),
        )
        foc = cursor.fetchone()
        if foc:
            ctx["focus_minutes"] = int(foc.get("mins") or 0)

        # 5. Accessible Shared Notes & Group Resources
        cursor.execute(
            """
            SELECT id, title, content, tags
            FROM shared_notes
            WHERE user_id = %s OR is_public = 1
            ORDER BY updated_at DESC
            LIMIT 5
            """,
            (user_id,),
        )
        ctx["shared_notes"] = cursor.fetchall()

        grp_filter = "AND gr.group_id = %s" if group_id else ""
        grp_params = [user_id, group_id] if group_id else [user_id]
        cursor.execute(
            f"""
            SELECT gr.id, gr.title, gr.resource_type, gr.subject_name, gr.description, sg.name AS group_name
            FROM group_resources gr
            JOIN study_groups sg ON gr.group_id = sg.id
            JOIN group_members gm ON gm.group_id = sg.id AND gm.user_id = %s
            WHERE 1=1 {grp_filter}
            ORDER BY gr.created_at DESC
            LIMIT 6
            """,
            tuple(grp_params),
        )
        ctx["group_resources"] = cursor.fetchall()

    return ctx


def call_gemini_api(prompt):
    """Attempt call to Gemini API if key is configured."""
    api_key = Config.GEMINI_API_KEY or Config.AI_API_KEY
    if not api_key:
        return None

    candidates_models = []
    for m in (Config.GEMINI_MODEL, "gemini-3.5-flash-lite", "gemini-flash-lite-latest", "gemini-3-flash-preview", "gemini-flash-latest"):
        if m and m not in candidates_models:
            candidates_models.append(m)

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.45, "maxOutputTokens": 1400},
    }
    data = json.dumps(payload).encode("utf-8")

    for model in candidates_models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=12) as resp:
                res_json = json.loads(resp.read().decode("utf-8"))
                candidates = res_json.get("candidates", [])
                if candidates:
                    parts = candidates[0].get("content", {}).get("parts", [])
                    if parts and parts[0].get("text"):
                        return parts[0].get("text")
        except Exception as e:
            logger.warning("Gemini model %s call failed: %s", model, e)
            continue

    logger.warning("All configured Gemini models failed. Using deterministic fallback.")
    return None


def _clean_topic_phrase(query_text):
    cleaned = re.sub(
        r"^(explain|what is|how does|summarize|debug|solve|create|analyze|help me with)\s+",
        "",
        query_text.strip().rstrip("?"),
        flags=re.IGNORECASE,
    ).strip()
    return (cleaned or query_text.strip() or "Core Study Topic")[:90]


def _summarize_text_blocks(raw_text):
    """Extract clean sentence highlights and keywords from uploaded/pasted study text."""
    text = (raw_text or "").strip()
    if not text:
        return [], []
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in re.split(r"[\n.!?]+", text) if len(ln.strip()) > 24]
    highlights = lines[:6]
    words = re.findall(r"\b[A-Za-z][A-Za-z0-9_-]{4,}\b", text)
    stop = {"about", "their", "there", "which", "these", "those", "where", "while", "using", "between", "through", "should", "would", "could"}
    freq = {}
    for w in words:
        lw = w.lower()
        if lw not in stop:
            freq[lw] = freq.get(lw, 0) + 1
    top_terms = [k.title() for k, _ in sorted(freq.items(), key=lambda kv: -kv[1])[:8]]
    return highlights, top_terms


def generate_deterministic_response(user_query, mode, excerpts, student_ctx=None, attachment_text=None, attachment_name=None):
    """
    Rich deterministic fallback generator covering all 10 AI Chatbot capabilities
    grounded in live student DB context, uploaded materials, and shared group notes.
    """
    ctx = student_ctx or {}
    topic_clean = _clean_topic_phrase(user_query)
    citations_text = ""
    if excerpts:
        citations_text = "\n\n**Grounded References from Your Notes:**\n" + "\n".join(
            [f"- *{e['filename']}*: \"{e['snippet']}\"" for e in excerpts]
        )

    exams = ctx.get("exams") or []
    subjects = ctx.get("subjects") or []
    topics = ctx.get("topics") or []
    weak_topics = ctx.get("weak_topics") or []
    completed = ctx.get("completed_count", 0)
    pending = ctx.get("pending_count", 0)
    total_topics = completed + pending
    shared_notes = ctx.get("shared_notes") or []
    group_resources = ctx.get("group_resources") or []

    if mode in ("explain_concept", "beginner"):
        return f"""### 💡 Simple Concept Breakdown: {topic_clean}

Think of **{topic_clean}** using an everyday mental model:
- **Core Idea (Plain English):** At its heart, *{topic_clean}* is a structured rule or mechanism that turns messy inputs into predictable, reliable results.
- **Simple Analogy:** Imagine an airport air-traffic controller: instead of letting planes land in random order, clear rules sequence every arrival safely without collisions.

**Step-by-Step Example:**
1. **Input / State:** Identify what information or constraints you start with.
2. **Core Mechanism:** Apply the governing rule of **{topic_clean}** one step at a time.
3. **Result / Benefit:** Verify that edge cases hold and output stays consistent.

**Quick Check:** Can you explain *{topic_clean}* in one sentence without technical jargon? Try asking me for a practice question next!{citations_text}"""

    if mode == "study_schedule":
        # Extract hours from query if mentioned, default 3h/day
        hrs_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:hr|hrs|hour|hours)", user_query, re.IGNORECASE)
        hours_per_day = float(hrs_match.group(1)) if hrs_match else 3.0
        blocks = max(1, int(round((hours_per_day * 60) / 60)))

        exam_lines = []
        if exams:
            for ex in exams[:4]:
                dl = ex.get("days_left")
                when = f"in **{dl} day(s)**" if dl is not None else f"on {ex.get('exam_date')}"
                exam_lines.append(f"- **{ex.get('subject_name')}** ({ex.get('exam_type', 'Exam')}) — {when}")
        else:
            exam_lines.append("- *No upcoming exams saved yet — add exams in **My Exams** to auto-prioritize countdowns!*")

        focus_topics = [t.get("topic_name") for t in weak_topics[:3]] or [t.get("topic_name") for t in topics if t.get("status") != "completed"][:3]
        if not focus_topics:
            focus_topics = [topic_clean, "Core Concepts & Derivations", "Timed Practice & Revision"]

        schedule_rows = []
        for idx in range(min(blocks, 5)):
            t_name = focus_topics[idx % len(focus_topics)]
            schedule_rows.append(f"{idx + 1}. **Block {idx + 1} (50m study + 10m break):** Deep focus on *{t_name}* + 10-min active recall summary")

        return f"""### 🗓️ Personalized Study Schedule ({hours_per_day:g} hrs/day)

**Upcoming Exam Priorities:**
{chr(10).join(exam_lines)}

**Recommended Daily Time-Blocks:**
{chr(10).join(schedule_rows)}

**Smart Balancing Rule:**
- Spend **60%** of time on urgent/low-confidence topics, **25%** on active practice questions, and **15%** on spaced repetition review before sleep.{citations_text}"""

    if mode in ("summarize_notes", "quick_revision"):
        source_text = attachment_text or ""
        source_label = attachment_name or "Your Notes"
        if not source_text and excerpts:
            source_text = " ".join(e["snippet"] for e in excerpts)
            source_label = excerpts[0]["filename"]
        elif not source_text and shared_notes:
            source_text = shared_notes[0].get("content") or ""
            source_label = shared_notes[0].get("title") or "Shared Note"
        elif not source_text and len(user_query) > 80:
            source_text = user_query
            source_label = "Pasted Study Material"

        highlights, keywords = _summarize_text_blocks(source_text)
        if highlights:
            bullets = "\n".join(f"- {h}." for h in highlights)
            kw_line = ", ".join(f"`{k}`" for k in keywords) if keywords else "Core Concepts"
            return f"""### 📝 Concise Notes Summary — *{source_label}*

**Key Concepts & Terms:** {kw_line}

**High-Yield Takeaways:**
{bullets}

**30-Second Recall Checklist:**
- Review each bullet above and test yourself without looking.
- Want flashcards or practice questions generated from this summary? Switch to **Exam Prep** mode!{citations_text}"""
        return f"""### 📝 Notes Summarizer Ready

Attach a **PDF, DOCX, TXT, or image** using the paperclip button below—or paste your lecture notes directly into the chat box—and I will condense it into structured takeaways, key definitions, and revision bullets.{citations_text}"""

    if mode == "solve_doubts":
        return f"""### 🧠 Step-by-Step Academic Solution: {topic_clean}

Let's break your question down systematically:

1. **Identify Given Information & Goal:**
   Clarify the inputs, boundary conditions, and what target value or proof is required for *{topic_clean}*.
2. **Select the Governing Principle / Formula:**
   - **Mathematics / Physics:** State the core identity, conservation law, or theorem before substituting values.
   - **Computer Science / Logic:** Trace state invariants, base cases, and transition steps.
3. **Worked Walkthrough:**
   - Isolate one variable or sub-problem at a time.
   - Verify units, edge cases (e.g., `n = 0`, negative inputs, boundary limits), and sign conventions.
4. **Sanity Check:**
   Plug the final result back into the original constraint to confirm consistency.

*Tip: Paste the exact equation, problem statement, or error output and I'll walk through the specific numbers or steps.*{citations_text}"""

    if mode == "analyze_syllabus":
        if topics:
            high_risk = [f"- **{t['topic_name']}** (*{t['subject_name']}* — Difficulty {t['difficulty']}/5, Confidence {t['confidence_level']}/5)" for t in weak_topics[:5]]
            pending_list = [f"- {t['topic_name']} ({t['subject_name']})" for t in topics if t.get("status") != "completed"][:5]
            return f"""### 🔍 Syllabus & Topic Attention Analysis

**Curriculum Snapshot:**
- **Subjects Tracked:** {len(subjects)}
- **Topics Overview:** {completed} completed / {total_topics} total ({pending} remaining)

**⚠️ Topics Needing Immediate Attention:**
{chr(10).join(high_risk) if high_risk else "- No low-confidence high-difficulty bottlenecks detected right now."}

**📌 Recommended Next Focus Queue:**
{chr(10).join(pending_list) if pending_list else "- All tracked topics are marked completed! Focus on timed mock tests."}

**Actionable Recommendation:** Tackle the hardest low-confidence topics first in 50-minute focus blocks, then validate mastery with a Mock Test.{citations_text}"""
        return f"""### 🔍 Syllabus Analysis

You don't have topics logged under your subjects yet. Add subjects in **My Subjects** or paste your syllabus outline here, and I'll break down dependencies, difficulty weights, and priority areas!{citations_text}"""

    if mode == "track_progress":
        pct = round((completed / total_topics) * 100, 1) if total_topics > 0 else 0
        next_up = [t for t in topics if t.get("status") != "completed"][:3]
        next_lines = "\n".join(
            f"{i + 1}. **{t['topic_name']}** (*{t['subject_name']}* — Difficulty {t['difficulty']}/5, Confidence {t['confidence_level']}/5)"
            for i, t in enumerate(next_up)
        ) or "- Add new topics or generate a Mock Test to benchmark your readiness!"
        return f"""### 📈 Your Live Study Progress Report

- **Topic Completion:** **{completed} / {total_topics}** topics completed (**{pct}%**)
- **Current Study Streak:** 🔥 **{ctx.get('streak_days', 0)} day(s)**
- **Total Focus Time Logged:** ⏳ **{ctx.get('focus_minutes', 0)} mins**
- **Gamification XP:** ⭐ **{ctx.get('total_points', 0)} XP**

**🎯 Suggested What to Study Next:**
{next_lines}

Keep your streak alive with a 25-minute or 50-minute session in **Focus Mode**!{citations_text}"""

    if mode == "study_strategies":
        nearest = exams[0] if exams else None
        urgent_note = (
            f"Since **{nearest['subject_name']}** is in **{nearest['days_left']} day(s)**, shift 70% of your time to active problem solving and mock testing."
            if nearest and nearest.get("days_left") is not None
            else "Keep a steady rhythm of 50-minute deep work blocks paired with 10-minute breaks."
        )
        return f"""### 🚀 High-Yield Study & Revision Strategies

{urgent_note}

**1. Active Recall + Spaced Repetition (SM-2):**
- Don't re-read passively—close your notes and write or speak everything you remember, then check gaps.
- Review tricky concepts at **Day 1 → Day 3 → Day 7** intervals in **Spaced Flashcards**.

**2. The 50/10 Deep Focus Protocol:**
- Study one single topic for **50 minutes** (phone out of reach), then take a **10-minute** screen-free reset.

**3. Feynman Simplification Check:**
- Explain the topic as if teaching a classmate; wherever you hesitate, mark that exact sub-step for targeted review.

**4. Exam-Hall Time Boxing:**
- Allocate minutes per question proportional to marks, answer confident questions first, and reserve 10 minutes to verify edge cases.{citations_text}"""

    if mode == "programming":
        return f"""### 💻 Programming & Debugging Assistant: {topic_clean}

Here is a structured debugging & code walkthrough checklist for **{topic_clean}**:

1. **Reproduce & Isolate:** Pinpoint the exact input, line number, or stack trace where expected vs. actual behavior diverges.
2. **Check Common Pitfalls:**
   - Off-by-one loop bounds (`< n` vs `<= n`)
   - Unhandled `null` / `None` / empty collection cases
   - Mutable default arguments or unintended reference aliasing
   - Async race conditions or missing `await` / error handling

**Clean Example Pattern (Python):**
```python
def safe_process(items):
    \"\"\"Handle empty inputs and validate edge cases cleanly.\"\"\"
    if not items:
        return []
    return [item for item in items if item is not None]
```

*Paste your code snippet and exact error message here, and I will explain every line, fix the bug, and analyze time/space complexity.*{citations_text}"""

    if mode in ("exam_prep", "practice"):
        return f"""### 🎯 Exam Preparation & Practice Questions: {topic_clean}

**Practice Question 1 (Conceptual — 5 Marks):**
*Define **{topic_clean}** and explain its primary workflow with a labeled diagram or example.*
- **Key Marking Points:** Clear formal definition (2m), step-by-step mechanism (2m), concrete application/example (1m).

**Practice Question 2 (Multiple Choice):**
Which factor most directly governs correctness and efficiency in **{topic_clean}**?
- **A)** Ignoring boundary constraints
- **B)** Systematic state validation and structured execution *(Correct)*
- **C)** Random unindexed traversal
- **D)** Skipping base-case checks
- **Explanation:** Structured validation ensures predictable complexity and prevents edge-case failures under exam conditions.

**Exam-Writing Tip:** Lead with a crisp 2-line definition, sketch a block flow, and highlight complexity or formula trade-offs.{citations_text}"""

    if mode == "group_assist":
        note_items = [f"- **Shared Note:** *{n['title']}* ({n.get('tags') or 'General'})" for n in shared_notes[:3]]
        res_items = [f"- **Group Resource ({r.get('group_name')}):** *{r['title']}* [{r.get('resource_type', 'notes').upper()}]" for r in group_resources[:4]]
        combined = "\n".join(res_items + note_items) or "- *No shared group notes found yet. Join a Study Group or upload resources to discuss them here!*"
        return f"""### 👥 Academic Group Assistance

**Accessible Shared Notes & Group Resources:**
{combined}

**How We Can Use These Together:**
1. Ask me to **summarize** any shared group note or highlight exam-worthy formulas from it.
2. Ask clarifying questions about tough sections in a teammate's upload.
3. Generate **group quiz questions** to test everyone in your Study Group's live chat!{citations_text}"""

    # Default detailed fallback
    return f"""### 📚 Detailed Academic Breakdown: {topic_clean}

1. **Core Framework:** *{topic_clean}* defines how foundational principles, inputs, and constraints interact systematically.
2. **Key Mechanics:** Initialization → State transformation → Validation of boundary conditions.
3. **Practical Applications:** Commonly tested across university problem sets, system design questions, and conceptual comparisons.{citations_text}"""


def chat_with_assistant(
    user_id,
    message,
    mode="explain_concept",
    conversation_id=None,
    subject_id=None,
    group_id=None,
    attachment_text=None,
    attachment_name=None,
):
    """
    Main 10-capability Assistant chat entrypoint.
    """
    clean_msg = str(message).strip()
    valid_modes = set(MODE_SYSTEM_INSTRUCTIONS.keys())
    if mode not in valid_modes:
        mode = "explain_concept"

    excerpts = find_grounded_excerpts(user_id, clean_msg, subject_id=subject_id)
    student_ctx = gather_student_context(user_id, subject_id=subject_id, group_id=group_id)

    # Build rich prompt with live student context
    mode_instruction = MODE_SYSTEM_INSTRUCTIONS.get(mode, MODE_SYSTEM_INSTRUCTIONS["explain_concept"])
    context_summary = {
        "subjects": [f"{s['name']} (diff {s['difficulty']}/5)" for s in student_ctx["subjects"][:6]],
        "upcoming_exams": [
            f"{e['subject_name']} in {e['days_left']}d ({e['exam_date']})"
            for e in student_ctx["exams"][:5]
        ],
        "progress": f"{student_ctx['completed_count']}/{student_ctx['completed_count'] + student_ctx['pending_count']} topics done",
        "weak_topics": [t["topic_name"] for t in student_ctx["weak_topics"][:5]],
        "streak_days": student_ctx["streak_days"],
        "focus_minutes": student_ctx["focus_minutes"],
        "group_resources": [f"{r['title']} ({r['group_name']})" for r in student_ctx["group_resources"][:4]],
    }

    prompt_parts = [
        "You are an expert AI academic study assistant inside Intelligent Exam Planner.",
        f"Active Capability Mode: {mode}. Instruction: {mode_instruction}",
        f"Student Live Context (JSON): {json.dumps(context_summary)}",
    ]
    if attachment_text:
        prompt_parts.append(
            f"Uploaded Study Material ({attachment_name or 'attachment'}):\n{attachment_text[:5500]}"
        )
    if excerpts:
        notes_ctx = "\n".join([f"[{e['filename']}]: {e['snippet']}" for e in excerpts])
        prompt_parts.append(f"Grounded Excerpts from Student Notes:\n{notes_ctx}")
    prompt_parts.append(f"Student Request:\n{clean_msg}")

    prompt = "\n\n".join(prompt_parts)

    ai_reply = call_gemini_api(prompt)
    is_fallback = False
    if not ai_reply:
        ai_reply = generate_deterministic_response(
            clean_msg,
            mode,
            excerpts,
            student_ctx=student_ctx,
            attachment_text=attachment_text,
            attachment_name=attachment_name,
        )
        is_fallback = True

    # Persist conversation
    with get_cursor(dictionary=True) as (cursor, conn):
        if not conversation_id:
            title = clean_msg[:60] if len(clean_msg) > 60 else clean_msg
            cursor.execute(
                """
                INSERT INTO ai_conversations (user_id, subject_id, title)
                VALUES (%s, %s, %s)
                """,
                (user_id, subject_id, title),
            )
            conversation_id = cursor.lastrowid

        # Insert user message
        cursor.execute(
            """
            INSERT INTO ai_messages (conversation_id, role, mode, content)
            VALUES (%s, 'user', %s, %s)
            """,
            (conversation_id, mode, clean_msg),
        )

        # Insert assistant message with citations JSON
        all_citations = list(excerpts)
        if attachment_name and attachment_text:
            all_citations.insert(0, {
                "doc_id": None,
                "filename": attachment_name,
                "snippet": attachment_text[:220].replace("\n", " ").strip() + ("..." if len(attachment_text) > 220 else ""),
            })
        citations_json = json.dumps(all_citations) if all_citations else None
        cursor.execute(
            """
            INSERT INTO ai_messages (conversation_id, role, mode, content, citations)
            VALUES (%s, 'assistant', %s, %s, %s)
            """,
            (conversation_id, mode, ai_reply, citations_json),
        )

        conn.commit()

    return {
        "conversation_id": conversation_id,
        "mode": mode,
        "reply": ai_reply,
        "citations": all_citations,
        "source": "fallback" if is_fallback else "gemini",
        "is_fallback": is_fallback,
    }


def get_user_conversations(user_id):
    """Fetch user's past AI assistant conversations."""
    with get_cursor(dictionary=True) as (cursor, _):
        cursor.execute(
            """
            SELECT c.id, c.title, c.subject_id, s.name AS subject_name, c.created_at, c.updated_at,
                (SELECT COUNT(*) FROM ai_messages m WHERE m.conversation_id = c.id) AS message_count
            FROM ai_conversations c
            LEFT JOIN subjects s ON c.subject_id = s.id
            WHERE c.user_id = %s
            ORDER BY c.updated_at DESC
            """,
            (user_id,),
        )
        return cursor.fetchall()


def get_conversation_messages(conversation_id, user_id):
    """Fetch full message thread for a conversation."""
    with get_cursor(dictionary=True) as (cursor, _):
        cursor.execute(
            "SELECT id FROM ai_conversations WHERE id = %s AND user_id = %s",
            (conversation_id, user_id),
        )
        conv = cursor.fetchone()
        if not conv:
            return None, "Conversation not found or unauthorized"

        cursor.execute(
            """
            SELECT id, role, mode, content, citations, created_at
            FROM ai_messages
            WHERE conversation_id = %s
            ORDER BY id ASC
            """,
            (conversation_id,),
        )
        messages = cursor.fetchall()

    for m in messages:
        if m["citations"] and isinstance(m["citations"], str):
            try:
                m["citations"] = json.loads(m["citations"])
            except Exception:
                pass

    return messages, None


def get_assistant_context_options(user_id):
    """Return user's subjects and study groups for AI Chatbot context selectors."""
    with get_cursor(dictionary=True) as (cursor, _):
        cursor.execute(
            "SELECT id, name, difficulty FROM subjects WHERE user_id = %s ORDER BY name ASC",
            (user_id,),
        )
        subjects = cursor.fetchall()

        cursor.execute(
            """
            SELECT sg.id, sg.name
            FROM study_groups sg
            JOIN group_members gm ON gm.group_id = sg.id
            WHERE gm.user_id = %s
            ORDER BY sg.name ASC
            """,
            (user_id,),
        )
        groups = cursor.fetchall()

    return {"subjects": subjects, "groups": groups}
