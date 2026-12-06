"""
Global Universal Search Service.
Searches across Subjects, Syllabus Topics, Documents, PYQs, Flashcards, and Study Groups.
Enforces strict user ownership and privacy boundaries.
"""
import logging
from database.connection import get_cursor

logger = logging.getLogger(__name__)


def execute_global_search(user_id, query_str, filter_type=None, limit=25):
    """
    Search all student entities.
    filter_type: 'all', 'subjects', 'topics', 'documents', 'pyqs', 'flashcards', 'groups'
    """
    clean_q = query_str.strip()
    if not clean_q or len(clean_q) < 2:
        return {"results": [], "total_count": 0}

    like_pat = f"%{clean_q}%"
    results = []

    with get_cursor(dictionary=True) as (cursor, _):
        # 1. Subjects
        if filter_type in (None, "all", "subjects"):
            cursor.execute("""
                SELECT id, name AS title, difficulty, 'subject' AS category, '/subjects.html' AS link
                FROM subjects
                WHERE user_id = %s AND name LIKE %s
                LIMIT 5
            """, (user_id, like_pat))
            for r in cursor.fetchall():
                results.append({
                    "id": r["id"],
                    "title": r["title"],
                    "category": "Subject",
                    "subtitle": f"Difficulty: {r['difficulty']}/5",
                    "link": f"/subjects.html?id={r['id']}"
                })

        # 2. Topics
        if filter_type in (None, "all", "topics"):
            cursor.execute("""
                SELECT t.id, t.topic_name AS title, t.status, s.name AS subject_name, 'topic' AS category
                FROM topics t
                JOIN subjects s ON t.subject_id = s.id
                WHERE s.user_id = %s AND t.topic_name LIKE %s
                LIMIT 8
            """, (user_id, like_pat))
            for r in cursor.fetchall():
                results.append({
                    "id": r["id"],
                    "title": r["title"],
                    "category": "Topic",
                    "subtitle": f"{r['subject_name']} ({r['status'].title()})",
                    "link": f"/ai-assistant.html?mode=analyze_syllabus"
                })

        # 3. Documents
        if filter_type in (None, "all", "documents"):
            cursor.execute("""
                SELECT d.id, d.original_filename AS title, d.doc_type, s.name AS subject_name
                FROM documents d
                JOIN subjects s ON d.subject_id = s.id
                WHERE d.user_id = %s AND (d.original_filename LIKE %s OR d.extracted_text LIKE %s)
                LIMIT 5
            """, (user_id, like_pat, like_pat))
            for r in cursor.fetchall():
                results.append({
                    "id": r["id"],
                    "title": r["title"],
                    "category": "Document",
                    "subtitle": f"{r['doc_type'].upper()} — {r['subject_name']}",
                    "link": f"/ai-assistant.html?mode=summarize_notes"
                })

        # 4. PYQ Questions
        if filter_type in (None, "all", "pyqs"):
            cursor.execute("""
                SELECT q.id, q.question_text AS title, q.year, q.marks, s.name AS subject_name
                FROM pyq_questions q
                JOIN subjects s ON q.subject_id = s.id
                WHERE s.user_id = %s AND q.question_text LIKE %s
                LIMIT 6
            """, (user_id, like_pat))
            for r in cursor.fetchall():
                q_snippet = r["title"][:80] + ("..." if len(r["title"]) > 80 else "")
                results.append({
                    "id": r["id"],
                    "title": q_snippet,
                    "category": "PYQ",
                    "subtitle": f"{r['subject_name']} ({r['year'] or 'Exam'}, {r['marks'] or 5} Marks)",
                    "link": f"/ai-assistant.html?mode=exam_prep"
                })

        # 5. Flashcards
        if filter_type in (None, "all", "flashcards"):
            cursor.execute("""
                SELECT fs.id, fs.title, s.name AS subject_name
                FROM flashcard_sets fs
                JOIN subjects s ON fs.subject_id = s.id
                WHERE fs.user_id = %s AND fs.title LIKE %s
                LIMIT 5
            """, (user_id, like_pat))
            for r in cursor.fetchall():
                results.append({
                    "id": r["id"],
                    "title": r["title"],
                    "category": "Flashcards",
                    "subtitle": f"Collection in {r['subject_name']}",
                    "link": f"/flashcards.html?set_id={r['id']}"
                })

        # 6. Study Groups
        if filter_type in (None, "all", "groups"):
            cursor.execute("""
                SELECT g.id, g.name AS title, g.invitation_code, g.privacy
                FROM study_groups g
                LEFT JOIN group_members gm ON gm.group_id = g.id AND gm.user_id = %s
                WHERE (g.privacy = 'public' OR gm.id IS NOT NULL) AND g.name LIKE %s
                LIMIT 5
            """, (user_id, like_pat))
            for r in cursor.fetchall():
                results.append({
                    "id": r["id"],
                    "title": r["title"],
                    "category": "Study Group",
                    "subtitle": f"Code: {r['invitation_code']} ({r['privacy'].title()})",
                    "link": f"/group-detail.html?id={r['id']}"
                })

    return {
        "query": clean_q,
        "total_count": len(results),
        "results": results[:limit]
    }
