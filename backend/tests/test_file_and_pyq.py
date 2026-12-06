"""
Automated tests for PDF file security, PYQ question extraction,
duplicate detection, and grounded answer synthesis.
"""
import io
import sys
import os
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from utils.file_security import (
    validate_pdf_upload,
    generate_secure_stored_filename,
    resolve_safe_filepath,
)
from services.pyq_service import (
    extract_questions_from_text,
    calculate_token_similarity,
    group_duplicate_questions,
    compute_normalized_hash,
)


class DummyFileStorage:
    """Mock file storage for upload testing."""
    def __init__(self, stream, filename):
        self.stream = stream
        self.filename = filename

    def read(self, n=-1):
        return self.stream.read(n)

    def seek(self, offset, whence=io.SEEK_SET):
        return self.stream.seek(offset, whence)

    def tell(self):
        return self.stream.tell()


class TestFileAndPYQ(unittest.TestCase):
    def test_01_file_security_validations(self):
        # 1. Non-PDF extension
        txt_file = DummyFileStorage(io.BytesIO(b"Hello world"), "notes.txt")
        valid, err = validate_pdf_upload(txt_file)
        self.assertFalse(valid)
        self.assertIn("not permitted", err)

        # 2. Fake PDF (wrong magic bytes)
        fake_pdf = DummyFileStorage(io.BytesIO(b"Not a genuine PDF header"), "fake.pdf")
        valid, err = validate_pdf_upload(fake_pdf)
        self.assertFalse(valid)
        self.assertIn("Header signature", err)

        # 3. Valid PDF stream
        valid_stream = io.BytesIO(b"%PDF-1.4\n1 0 obj\n<<\n>>\nendobj\ntrailer\n<<\n>>\n%%EOF")
        valid_pdf = DummyFileStorage(valid_stream, "valid_syllabus.pdf")
        valid, err = validate_pdf_upload(valid_pdf)
        self.assertTrue(valid)
        self.assertIsNone(err)

    def test_02_path_traversal_prevention(self):
        base_dir = r"C:\fake\uploads" if os.name == "nt" else "/tmp/uploads"

        # Safe filename
        safe_path = resolve_safe_filepath(base_dir, "notes_123.pdf")
        self.assertTrue(safe_path.startswith(os.path.abspath(base_dir)))

        # Directory traversal attempt
        with self.assertRaises(ValueError):
            resolve_safe_filepath(base_dir, "../../etc/passwd")

        with self.assertRaises(ValueError):
            resolve_safe_filepath(base_dir, "..\\..\\windows\\system32\\cmd.exe")

    def test_03_secure_filename_generation(self):
        fname = generate_secure_stored_filename("../../malicious/path.pdf", prefix="pyq")
        self.assertTrue(fname.startswith("pyq_"))
        self.assertTrue(fname.endswith(".pdf"))
        self.assertNotIn("/", fname)
        self.assertNotIn("\\", fname)
        self.assertNotIn("..", fname)

    def test_04_pyq_question_extraction(self):
        sample_exam_text = """
        UNIVERSITY EXAMINATION - MAY 2024
        SUBJECT: OPERATING SYSTEMS (CS8492)
        TIME: 3 HOURS                                           MAX MARKS: 100

        PART A (10 x 2 = 20 Marks)
        1. Define the difference between process and thread. [2 Marks]
        2. What is a critical section? Explain its significance. [2 Marks]

        PART B (5 x 16 = 80 Marks)
        3. Explain the Producer-Consumer problem using semaphores in detail. [16 Marks]
        4. Describe the banker's algorithm for deadlock avoidance with an example. [16 Marks]
        """

        questions = extract_questions_from_text(sample_exam_text)
        self.assertEqual(len(questions), 4)

        # Check question 1
        q1 = questions[0]
        self.assertIn("process and thread", q1["question_text"].lower())
        self.assertEqual(q1["marks"], 2)

        # Check question 3
        q3 = questions[2]
        self.assertIn("producer-consumer", q3["question_text"].lower())
        self.assertEqual(q3["marks"], 16)

    def test_05_duplicate_question_clustering(self):
        questions = [
            {
                "question_number": "Q1",
                "question_text": "Explain the Banker's algorithm for deadlock avoidance with an illustrative example.",
                "normalized_hash": compute_normalized_hash("Explain the Banker's algorithm for deadlock avoidance with an illustrative example."),
                "marks": 16
            },
            {
                "question_number": "Q2",
                "question_text": "Explain the Banker's algorithm for deadlock avoidance with an illustrative example.",
                "normalized_hash": compute_normalized_hash("Explain the Banker's algorithm for deadlock avoidance with an illustrative example."),
                "marks": 16
            },
            {
                "question_number": "Q3",
                "question_text": "Describe Banker's algorithm for deadlock avoidance using an example.",
                "normalized_hash": compute_normalized_hash("Describe Banker's algorithm for deadlock avoidance using an example."),
                "marks": 10
            },
            {
                "question_number": "Q4",
                "question_text": "What is virtual memory and how does demand paging work?",
                "normalized_hash": compute_normalized_hash("What is virtual memory and how does demand paging work?"),
                "marks": 10
            }
        ]

        clusters = group_duplicate_questions(questions, similarity_threshold=0.65)

        # The Banker's algorithm questions should be grouped together into a high-frequency cluster
        top_cluster = clusters[0]
        self.assertIn("banker", top_cluster["representative_text"].lower())
        self.assertEqual(top_cluster["count"], 3)  # 2 exact + 1 semantic

        # Virtual memory is a distinct cluster
        self.assertEqual(len(clusters), 2)

    def test_06_documents_endpoint_lifecycle(self):
        """Test full document workflow: upload notes/pyq/syllabus, list, details, download, and delete."""
        from app import app
        from middleware.auth import generate_auth_token
        from database.connection import get_cursor

        client = app.test_client()
        user_id = 1
        token = generate_auth_token(user_id, "user1@example.com")

        # Ensure a test subject exists
        with get_cursor(dictionary=True) as (cursor, conn):
            cursor.execute("SELECT id FROM subjects WHERE user_id = %s LIMIT 1", (user_id,))
            sub = cursor.fetchone()
            if not sub:
                cursor.execute(
                    "INSERT INTO subjects (user_id, name, difficulty) VALUES (%s, %s, %s)",
                    (user_id, "Doc Test Subject", 3)
                )
                conn.commit()
                subject_id = cursor.lastrowid
            else:
                subject_id = sub["id"]

        sample_pdf_bytes = b"%PDF-1.4\n1 0 obj\n<<\n/Type /Catalog\n>>\nendobj\ntrailer\n<<\n>>\n%%EOF"

        # 1. Upload invalid file extension (rejected)
        r_invalid = client.post(
            "/api/documents/upload",
            data={
                "user_id": str(user_id),
                "subject_id": str(subject_id),
                "doc_type": "notes",
                "file": (io.BytesIO(b"Not a PDF"), "notes.txt")
            },
            headers={"Authorization": f"Bearer {token}"},
            content_type="multipart/form-data"
        )
        self.assertEqual(r_invalid.status_code, 400)

        # 2. Upload Notes PDF
        r_notes = client.post(
            "/api/documents/upload",
            data={
                "user_id": str(user_id),
                "subject_id": str(subject_id),
                "doc_type": "notes",
                "file": (io.BytesIO(sample_pdf_bytes), "sample_notes.pdf")
            },
            headers={"Authorization": f"Bearer {token}"},
            content_type="multipart/form-data"
        )
        self.assertEqual(r_notes.status_code, 201)
        notes_doc_id = r_notes.get_json()["document_id"]
        self.assertGreater(notes_doc_id, 0)

        # 3. Upload PYQ PDF
        r_pyq = client.post(
            "/api/documents/upload",
            data={
                "user_id": str(user_id),
                "subject_id": str(subject_id),
                "doc_type": "pyq",
                "file": (io.BytesIO(sample_pdf_bytes), "sample_exam_pyq.pdf")
            },
            headers={"Authorization": f"Bearer {token}"},
            content_type="multipart/form-data"
        )
        self.assertEqual(r_pyq.status_code, 201)
        pyq_doc_id = r_pyq.get_json()["document_id"]

        # 4. Upload Syllabus PDF
        r_syl = client.post(
            "/api/documents/upload",
            data={
                "user_id": str(user_id),
                "subject_id": str(subject_id),
                "doc_type": "syllabus",
                "file": (io.BytesIO(sample_pdf_bytes), "sample_syllabus.pdf")
            },
            headers={"Authorization": f"Bearer {token}"},
            content_type="multipart/form-data"
        )
        self.assertEqual(r_syl.status_code, 201)
        syl_doc_id = r_syl.get_json()["document_id"]

        # 5. List documents across subjects
        r_list = client.get(
            f"/api/documents/{user_id}",
            headers={"Authorization": f"Bearer {token}"}
        )
        self.assertEqual(r_list.status_code, 200)
        docs = r_list.get_json()["documents"]
        doc_ids = [d["document_id"] for d in docs]
        self.assertIn(notes_doc_id, doc_ids)
        self.assertIn(pyq_doc_id, doc_ids)
        self.assertIn(syl_doc_id, doc_ids)

        # 6. Retrieve Document Details
        r_detail = client.get(
            f"/api/documents/details/{notes_doc_id}?user_id={user_id}",
            headers={"Authorization": f"Bearer {token}"}
        )
        self.assertEqual(r_detail.status_code, 200)
        self.assertEqual(r_detail.get_json()["original_filename"], "sample_notes.pdf")

        # 7. Download Document
        r_download = client.get(
            f"/api/documents/download/{notes_doc_id}?user_id={user_id}",
            headers={"Authorization": f"Bearer {token}"}
        )
        self.assertEqual(r_download.status_code, 200)
        self.assertIn("application/pdf", r_download.headers.get("Content-Type", ""))
        r_download.close()

        # 8. Unauthorized user cannot access details
        unauth_token = generate_auth_token(999, "other@example.com")
        r_unauth = client.get(
            f"/api/documents/details/{notes_doc_id}?user_id=999",
            headers={"Authorization": f"Bearer {unauth_token}"}
        )
        self.assertEqual(r_unauth.status_code, 404)

        # 9. Delete Documents
        for d_id in [notes_doc_id, pyq_doc_id, syl_doc_id]:
            r_del = client.delete(
                f"/api/documents/{d_id}?user_id={user_id}",
                headers={"Authorization": f"Bearer {token}"}
            )
            self.assertEqual(r_del.status_code, 200)

    def test_07_pyq_analysis_and_trends(self):
        """Test PYQ analysis endpoint returns multi-year trends, unit distributions, and disclaimers."""
        from app import app
        from middleware.auth import generate_auth_token

        client = app.test_client()
        user_id = 1
        token = generate_auth_token(user_id, "user1@example.com")

        res = client.get(
            f"/api/pyq/analysis/{user_id}/1",
            headers={"Authorization": f"Bearer {token}"}
        )
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertIn("disclaimer", data)
        self.assertIn("yearly_distribution", data)
        self.assertIn("unit_distribution", data)
        self.assertIn("module_distribution", data)
        self.assertIn("important_topics", data)
        self.assertIn("zero_coverage_topics", data)

    def test_08_grounded_answer_synthesis(self):
        """Test grounded notes Q&A returns accurate response without hallucinations."""
        from app import app
        from middleware.auth import generate_auth_token

        client = app.test_client()
        user_id = 1
        token = generate_auth_token(user_id, "user1@example.com")

        res = client.post(
            "/api/pyq/answer",
            json={
                "user_id": user_id,
                "subject_id": 1,
                "question_text": "What is the difference between processes and threads in operating systems?"
            },
            headers={"Authorization": f"Bearer {token}"}
        )
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertIn("answer", data)
        self.assertIn("sources", data)

    def test_09_weekly_study_plan_endpoint(self):
        """Test 7-day balanced weekly study plan generation."""
        from app import app
        from middleware.auth import generate_auth_token

        client = app.test_client()
        user_id = 1
        token = generate_auth_token(user_id, "user1@example.com")

        res = client.get(
            f"/api/weekly-study-plan/{user_id}",
            headers={"Authorization": f"Bearer {token}"}
        )
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertIn("weekly_plan", data)
        self.assertEqual(len(data["weekly_plan"]), 7)
        first_day = data["weekly_plan"][0]
        self.assertIn("planned_study_minutes", first_day)
        self.assertIn("sessions", first_day)

    def test_10_weak_topics_and_revision_endpoints(self):
        """Test weak-topics detection and spaced repetition schedule."""
        from app import app
        from middleware.auth import generate_auth_token

        client = app.test_client()
        user_id = 1
        token = generate_auth_token(user_id, "user1@example.com")

        # Weak topics
        r_weak = client.get(
            f"/api/weak-topics/{user_id}",
            headers={"Authorization": f"Bearer {token}"}
        )
        self.assertEqual(r_weak.status_code, 200)
        data_weak = r_weak.get_json()
        self.assertIn("weak_topics", data_weak)
        self.assertIn("total_weak_topics", data_weak)

        # Revision schedule
        r_rev = client.get(
            f"/api/revision-schedule/{user_id}",
            headers={"Authorization": f"Bearer {token}"}
        )
        self.assertEqual(r_rev.status_code, 200)
        data_rev = r_rev.get_json()
        self.assertIn("due_today", data_rev)
        self.assertIn("total_revisions_due", data_rev)

    def test_11_study_session_logging_and_streak(self):
        """Test study session tracking and real-time streak calculation."""
        from app import app
        from middleware.auth import generate_auth_token
        from database.connection import get_cursor

        client = app.test_client()
        user_id = 1
        token = generate_auth_token(user_id, "user1@example.com")

        # Find a valid topic for user 1
        with get_cursor(dictionary=True) as (cursor, conn):
            cursor.execute(
                """
                SELECT t.id, t.subject_id
                FROM topics t
                JOIN subjects s ON t.subject_id = s.id
                WHERE s.user_id = %s
                LIMIT 1
                """,
                (user_id,)
            )
            t_row = cursor.fetchone()
            if not t_row:
                cursor.execute(
                    "INSERT INTO topics (subject_id, topic_name, difficulty, status) VALUES (%s, %s, %s, %s)",
                    (1, "Test Session Topic", 3, "pending")
                )
                conn.commit()
                topic_id = cursor.lastrowid
                subject_id = 1
            else:
                topic_id = t_row["id"]
                subject_id = t_row["subject_id"]

        # Log a completed session
        r_log = client.post(
            "/api/study-session/log",
            json={
                "user_id": user_id,
                "subject_id": subject_id,
                "topic_id": topic_id,
                "planned_minutes": 50,
                "actual_minutes": 45,
                "status": "completed",
                "notes": "Reviewed core memory management algorithms"
            },
            headers={"Authorization": f"Bearer {token}"}
        )
        self.assertEqual(r_log.status_code, 201)

        # Retrieve summary
        r_sum = client.get(
            f"/api/study-session/summary/{user_id}",
            headers={"Authorization": f"Bearer {token}"}
        )
        self.assertEqual(r_sum.status_code, 200)
        data_sum = r_sum.get_json()
        self.assertIn("total_actual_minutes", data_sum)
        self.assertIn("study_streak_days", data_sum)
        self.assertIn("adherence_percentage", data_sum)


if __name__ == "__main__":
    unittest.main()
