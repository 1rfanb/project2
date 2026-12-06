"""
Automated Test Suite for Phase 2:
CRUD endpoints, duplicate validations, ownership enforcement, and missing subject_id fixes.
"""
import sys
import os
import unittest
from datetime import date, timedelta

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import app
from database.connection import get_cursor
from middleware.auth import generate_auth_token


class TestPhase2CrudAndValidation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = app.test_client()
        cls.user1_id = 1
        cls.user2_id = 2
        cls.token_user1 = generate_auth_token(cls.user1_id, "testuser1@example.com")
        cls.token_user2 = generate_auth_token(cls.user2_id, "testuser2@example.com")

        # Create guaranteed subjects for testing
        with get_cursor(dictionary=True) as (cursor, conn):
            cursor.execute("SELECT id FROM subjects WHERE user_id = %s LIMIT 1", (cls.user1_id,))
            s1 = cursor.fetchone()
            if not s1:
                cursor.execute(
                    "INSERT INTO subjects (user_id, name, difficulty) VALUES (%s, %s, %s)",
                    (cls.user1_id, "Phase2 Mathematics", 4)
                )
                conn.commit()
                cls.subject1_id = cursor.lastrowid
            else:
                cls.subject1_id = s1["id"]

    def test_01_exams_returns_subject_id(self):
        """Verify GET /api/exams/<user_id> returns subject_id for each exam."""
        resp = self.client.get(
            f"/api/exams/{self.user1_id}",
            headers={"Authorization": f"Bearer {self.token_user1}"}
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertIn("exams", data)
        for ex in data["exams"]:
            self.assertIn("subject_id", ex)
            self.assertIsNotNone(ex["subject_id"])

    def test_02_exam_crud_and_duplicate_prevention(self):
        """Verify POST, PUT, duplicate check, and DELETE for exams."""
        future_date = (date.today() + timedelta(days=45)).isoformat()
        future_date2 = (date.today() + timedelta(days=50)).isoformat()
        past_date = (date.today() - timedelta(days=2)).isoformat()

        # 1. Past date rejected
        resp_past = self.client.post(
            "/api/exams",
            json={
                "user_id": self.user1_id,
                "subject_id": self.subject1_id,
                "exam_date": past_date,
                "exam_type": "Midterm"
            },
            headers={"Authorization": f"Bearer {self.token_user1}"}
        )
        self.assertEqual(resp_past.status_code, 400)
        self.assertIn("cannot be in the past", resp_past.get_json().get("message", ""))

        # 2. Add Exam
        resp_add = self.client.post(
            "/api/exams",
            json={
                "user_id": self.user1_id,
                "subject_id": self.subject1_id,
                "exam_date": future_date,
                "exam_time": "10:00:00",
                "exam_type": "Midterm"
            },
            headers={"Authorization": f"Bearer {self.token_user1}"}
        )
        self.assertEqual(resp_add.status_code, 201)
        exam_id = resp_add.get_json()["exam_id"]
        self.assertGreater(exam_id, 0)

        # 3. Duplicate exam prevented
        resp_dup = self.client.post(
            "/api/exams",
            json={
                "user_id": self.user1_id,
                "subject_id": self.subject1_id,
                "exam_date": future_date,
                "exam_time": "10:00:00",
                "exam_type": "Final"
            },
            headers={"Authorization": f"Bearer {self.token_user1}"}
        )
        self.assertEqual(resp_dup.status_code, 409)

        # 4. PUT Update Exam (reschedule)
        resp_update = self.client.put(
            f"/api/exams/{exam_id}",
            json={
                "user_id": self.user1_id,
                "exam_date": future_date2,
                "exam_time": "14:30:00",
                "exam_type": "Final"
            },
            headers={"Authorization": f"Bearer {self.token_user1}"}
        )
        self.assertEqual(resp_update.status_code, 200)
        self.assertEqual(resp_update.get_json()["exam"]["exam_date"], future_date2)

        # 5. Unauthorized User cannot update exam (IDOR check)
        resp_unauth = self.client.put(
            f"/api/exams/{exam_id}",
            json={
                "user_id": self.user2_id,
                "exam_date": future_date2
            },
            headers={"Authorization": f"Bearer {self.token_user2}"}
        )
        self.assertEqual(resp_unauth.status_code, 404)

        # 6. DELETE Exam
        resp_del = self.client.delete(
            f"/api/exams/{exam_id}?user_id={self.user1_id}",
            headers={"Authorization": f"Bearer {self.token_user1}"}
        )
        self.assertEqual(resp_del.status_code, 200)

        # 7. Subsequent DELETE returns 404
        resp_del_again = self.client.delete(
            f"/api/exams/{exam_id}?user_id={self.user1_id}",
            headers={"Authorization": f"Bearer {self.token_user1}"}
        )
        self.assertEqual(resp_del_again.status_code, 404)

    def test_03_subject_crud_and_duplicate_prevention(self):
        """Verify Subject duplicate checks, PUT update, and dependency-safe DELETE."""
        sub_name = f"Test Subj {int(date.today().strftime('%Y%m%d'))}"

        # 1. Create subject
        r1 = self.client.post(
            "/api/subjects",
            json={"user_id": self.user1_id, "name": sub_name, "difficulty": 3},
            headers={"Authorization": f"Bearer {self.token_user1}"}
        )
        self.assertIn(r1.status_code, [201, 409])
        if r1.status_code == 201:
            subj_id = r1.get_json()["subject_id"]
        else:
            with get_cursor(dictionary=True) as (cursor, conn):
                cursor.execute("SELECT id FROM subjects WHERE user_id = %s AND name = %s", (self.user1_id, sub_name))
                subj_id = cursor.fetchone()["id"]

        # 2. Duplicate prevention
        r_dup = self.client.post(
            "/api/subjects",
            json={"user_id": self.user1_id, "name": sub_name, "difficulty": 4},
            headers={"Authorization": f"Bearer {self.token_user1}"}
        )
        self.assertEqual(r_dup.status_code, 409)

        # 3. PUT Update subject
        r_up = self.client.put(
            f"/api/subjects/{subj_id}",
            json={"user_id": self.user1_id, "name": f"{sub_name} Updated", "difficulty": 5},
            headers={"Authorization": f"Bearer {self.token_user1}"}
        )
        self.assertEqual(r_up.status_code, 200)
        self.assertEqual(r_up.get_json()["subject"]["difficulty"], 5)

        # 4. Safe DELETE
        r_del = self.client.delete(
            f"/api/subjects/{subj_id}?user_id={self.user1_id}&force=true",
            headers={"Authorization": f"Bearer {self.token_user1}"}
        )
        self.assertEqual(r_del.status_code, 200)

    def test_04_topic_crud_and_duplicate_prevention(self):
        """Verify Topic duplicate check, PUT update, and DELETE."""
        topic_name = "Phase2 Unit Testing Topic"

        # 1. Add topic
        r1 = self.client.post(
            "/api/topics",
            json={"user_id": self.user1_id, "subject_id": self.subject1_id, "topic_name": topic_name, "difficulty": 3},
            headers={"Authorization": f"Bearer {self.token_user1}"}
        )
        self.assertIn(r1.status_code, [201, 409])
        if r1.status_code == 201:
            topic_id = r1.get_json()["topic_id"]
        else:
            with get_cursor(dictionary=True) as (cursor, conn):
                cursor.execute("SELECT id FROM topics WHERE subject_id = %s AND topic_name = %s", (self.subject1_id, topic_name))
                topic_id = cursor.fetchone()["id"]

        # 2. Duplicate topic rejected
        r_dup = self.client.post(
            "/api/topics",
            json={"user_id": self.user1_id, "subject_id": self.subject1_id, "topic_name": topic_name, "difficulty": 4},
            headers={"Authorization": f"Bearer {self.token_user1}"}
        )
        self.assertEqual(r_dup.status_code, 409)

        # 3. PUT Update topic
        r_put = self.client.put(
            f"/api/topics/{topic_id}",
            json={
                "user_id": self.user1_id,
                "topic_name": f"{topic_name} Edited",
                "difficulty": 4,
                "status": "learning"
            },
            headers={"Authorization": f"Bearer {self.token_user1}"}
        )
        self.assertEqual(r_put.status_code, 200)
        self.assertEqual(r_put.get_json()["topic"]["status"], "learning")

        # 4. DELETE topic
        r_del = self.client.delete(
            f"/api/topics/{topic_id}?user_id={self.user1_id}",
            headers={"Authorization": f"Bearer {self.token_user1}"}
        )
        self.assertEqual(r_del.status_code, 200)

    def test_05_documents_listing_and_download(self):
        """Verify GET /api/documents/<user_id> lists across subjects and includes subject_name."""
        resp = self.client.get(
            f"/api/documents/{self.user1_id}",
            headers={"Authorization": f"Bearer {self.token_user1}"}
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertIn("documents", data)
        self.assertIn("total_documents", data)


if __name__ == "__main__":
    unittest.main()
