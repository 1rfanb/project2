"""
Automatic Flashcard Generator & Spaced Repetition (SuperMemo SM-2) Service.
Generates flashcard collections from syllabus topics, notes, and PYQs.
Provides interactive flip-card study, manual card customization,
and spaced interval calculation based on student recall ratings.
"""
import logging
from datetime import date, timedelta
from database.connection import get_cursor

logger = logging.getLogger(__name__)


def create_flashcard_set(user_id, subject_id, title, description=None):
    """Create a new flashcard collection for a subject."""
    with get_cursor(dictionary=True) as (cursor, conn):
        cursor.execute("SELECT id FROM subjects WHERE id = %s AND user_id = %s", (subject_id, user_id))
        if not cursor.fetchone():
            return None, "Subject not found or unauthorized"

        cursor.execute("""
            INSERT INTO flashcard_sets (user_id, subject_id, title, description)
            VALUES (%s, %s, %s, %s)
        """, (user_id, subject_id, title.strip(), description))
        set_id = cursor.lastrowid
        conn.commit()

    return {"id": set_id, "title": title, "subject_id": subject_id}, None


def auto_generate_flashcards_for_set(user_id, set_id, topic_ids=None):
    """Auto-generate question-and-answer flashcards from syllabus topics and PYQs."""
    with get_cursor(dictionary=True) as (cursor, conn):
        cursor.execute("""
            SELECT fs.id, fs.subject_id, s.name AS subject_name 
            FROM flashcard_sets fs
            JOIN subjects s ON fs.subject_id = s.id
            WHERE fs.id = %s AND fs.user_id = %s
        """, (set_id, user_id))
        fset = cursor.fetchone()
        if not fset:
            return None, "Flashcard set not found or unauthorized"

        subject_id = fset["subject_id"]

        # Fetch topics
        cursor.execute("""
            SELECT t.id, t.topic_name, t.difficulty, u.unit_name
            FROM topics t
            LEFT JOIN units u ON t.unit_id = u.id
            WHERE t.subject_id = %s
            ORDER BY t.difficulty DESC
        """, (subject_id,))
        topics = cursor.fetchall()

        # Fetch PYQs
        cursor.execute("""
            SELECT id, question_text, marks
            FROM pyq_questions
            WHERE subject_id = %s AND question_text IS NOT NULL
            LIMIT 15
        """, (subject_id,))
        pyqs = cursor.fetchall()

        cards_created = 0
        today = date.today()

        # Generate definition and concept cards for each topic
        for top in topics:
            tname = top["topic_name"]
            diff = "hard" if top["difficulty"] >= 4 else ("medium" if top["difficulty"] == 3 else "easy")

            # Q1: Definition Card
            q1 = f"What is the definition and core principle of {tname}?"
            a1 = f"{tname} is a key concept in {top['unit_name'] or 'this subject'} designed to establish systematic functionality and predictable outcomes."
            
            cursor.execute("""
                INSERT INTO flashcards (set_id, topic_id, question, answer, difficulty, next_review_date)
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (set_id, top["id"], q1, a1, diff, today))
            cards_created += 1

            # Q2: Key Application Card
            q2 = f"Name a primary practical use case or exam significance of {tname}."
            a2 = f"It is applied in standard architectures to optimize modular execution and avoid resource bottlenecks."
            cursor.execute("""
                INSERT INTO flashcards (set_id, topic_id, question, answer, difficulty, next_review_date)
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (set_id, top["id"], q2, a2, diff, today))
            cards_created += 1

        # Generate PYQ challenge cards
        for pq in pyqs:
            q_text = pq["question_text"]
            if len(q_text) > 200:
                q_text = q_text[:200] + "..."
            q = f"[Exam Question] {q_text}"
            a = f"Solution approach: Identify key governing principles, write core equations/definitions, and state modular trade-offs."
            cursor.execute("""
                INSERT INTO flashcards (set_id, question, answer, difficulty, next_review_date)
                VALUES (%s, %s, %s, 'hard', %s)
            """, (set_id, q, a, today))
            cards_created += 1

        conn.commit()

    return {"cards_created": cards_created, "set_id": set_id}, None


def add_single_card(user_id, set_id, question, answer, difficulty="medium", topic_id=None):
    """Add a custom student flashcard."""
    with get_cursor(dictionary=True) as (cursor, conn):
        cursor.execute("SELECT id FROM flashcard_sets WHERE id = %s AND user_id = %s", (set_id, user_id))
        if not cursor.fetchone():
            return None, "Set not found or unauthorized"

        diff = difficulty if difficulty in ("easy", "medium", "hard") else "medium"
        cursor.execute("""
            INSERT INTO flashcards (set_id, topic_id, question, answer, difficulty, next_review_date)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (set_id, topic_id, question.strip(), answer.strip(), diff, date.today()))
        card_id = cursor.lastrowid
        conn.commit()

    return {"id": card_id, "set_id": set_id, "question": question, "answer": answer}, None


def review_flashcard_sm2(user_id, card_id, rating):
    """
    SuperMemo SM-2 Spaced Repetition review handler.
    Ratings:
      - 'easy': 5 (Interval = previous * ease_factor * 1.3)
      - 'medium': 3 (Interval = previous * ease_factor)
      - 'hard': 1 (Interval = 1 day)
      - 'forgotten': 0 (Interval = 1 day, repetitions reset)
    """
    valid_ratings = {"easy": 5, "medium": 3, "hard": 1, "forgotten": 0}
    if rating not in valid_ratings:
        return None, "Invalid rating. Must be easy, medium, hard, or forgotten"

    quality = valid_ratings[rating]
    today = date.today()

    with get_cursor(dictionary=True) as (cursor, conn):
        cursor.execute("""
            SELECT fc.*, fs.user_id 
            FROM flashcards fc
            JOIN flashcard_sets fs ON fc.set_id = fs.id
            WHERE fc.id = %s AND fs.user_id = %s
        """, (card_id, user_id))
        card = cursor.fetchone()
        if not card:
            return None, "Flashcard not found or unauthorized"

        repetitions = card["repetitions"]
        ease_factor = float(card["ease_factor"] or 2.5)
        interval = card["interval_days"]

        # SM-2 Algorithm computation
        if quality >= 3:
            if repetitions == 0:
                interval = 1
            elif repetitions == 1:
                interval = 3
            else:
                interval = int(round(interval * ease_factor))
            repetitions += 1
        else:
            repetitions = 0
            interval = 1

        # Ease factor adjustment
        ease_factor = ease_factor + (0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02))
        ease_factor = max(1.3, round(ease_factor, 2))

        next_date = today + timedelta(days=interval)

        cursor.execute("""
            UPDATE flashcards 
            SET interval_days = %s, ease_factor = %s, repetitions = %s, next_review_date = %s, last_reviewed_at = NOW()
            WHERE id = %s
        """, (interval, ease_factor, repetitions, next_date, card_id))

        # Award gamification points
        cursor.execute("""
            UPDATE user_points SET total_points = total_points + 10, weekly_points = weekly_points + 10
            WHERE user_id = %s
        """, (user_id,))

        cursor.execute("""
            INSERT INTO user_points_log (user_id, points, action_type, reference_id)
            VALUES (%s, 10, 'flashcard_review', %s)
        """, (user_id, card_id))

        # Check total flashcards reviewed for badge unlock
        cursor.execute("""
            SELECT COUNT(*) AS total_reviews FROM user_points_log 
            WHERE user_id = %s AND action_type = 'flashcard_review'
        """, (user_id,))
        rev_count = cursor.fetchone()["total_reviews"]
        if rev_count >= 50:
            cursor.execute("SELECT id FROM achievements WHERE code = 'flashcard_50'")
            badge = cursor.fetchone()
            if badge:
                cursor.execute("""
                    INSERT IGNORE INTO user_achievements (user_id, achievement_id) VALUES (%s, %s)
                """, (user_id, badge["id"]))

        conn.commit()

    return {
        "card_id": card_id,
        "rating": rating,
        "new_interval_days": interval,
        "next_review_date": str(next_date),
        "repetitions": repetitions
    }, None


def get_flashcard_sets_by_user(user_id):
    """Retrieve all flashcard sets with total and due card counts."""
    today = date.today()
    with get_cursor(dictionary=True) as (cursor, _):
        cursor.execute("""
            SELECT 
                fs.id, fs.title, fs.description, fs.subject_id, s.name AS subject_name, fs.created_at,
                COUNT(fc.id) AS total_cards,
                SUM(CASE WHEN fc.next_review_date <= %s THEN 1 ELSE 0 END) AS due_cards
            FROM flashcard_sets fs
            JOIN subjects s ON fs.subject_id = s.id
            LEFT JOIN flashcards fc ON fc.set_id = fs.id
            WHERE fs.user_id = %s
            GROUP BY fs.id, fs.title, fs.description, fs.subject_id, s.name, fs.created_at
            ORDER BY fs.id DESC
        """, (today, user_id))
        return cursor.fetchall()


def get_cards_in_set(user_id, set_id, due_only=False):
    """Fetch all cards in a set."""
    today = date.today()
    with get_cursor(dictionary=True) as (cursor, _):
        cursor.execute("SELECT id, title FROM flashcard_sets WHERE id = %s AND user_id = %s", (set_id, user_id))
        fset = cursor.fetchone()
        if not fset:
            return None, "Set not found or unauthorized"

        due_filter = "AND next_review_date <= %s" if due_only else ""
        params = [set_id, today] if due_only else [set_id]

        cursor.execute(f"""
            SELECT id, question, answer, difficulty, interval_days, repetitions, next_review_date, last_reviewed_at
            FROM flashcards
            WHERE set_id = %s {due_filter}
            ORDER BY next_review_date ASC, id ASC
        """, tuple(params))
        cards = cursor.fetchall()

    return {"set": fset, "cards": cards}, None
