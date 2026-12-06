"""
End-to-End User Journey Verification Test Suite
Tests the complete 13-step user workflow across Frontend APIs, Backend Services, and MySQL Database.
"""
import sys
import os
import io
import time
import unittest
import json

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import app
from database.connection import get_db_connection
from middleware.rate_limiter import reset_rate_limiter


class TestE2EUserJourney(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = app.test_client()
        reset_rate_limiter()
        cls.ts = int(time.time())

        # Test users credentials
        cls.user1_email = f"student_alpha_{cls.ts}@example.com"
        cls.user1_username = f"gamer_alpha_{cls.ts}"
        cls.user1_password = "SecurePassword123!"

        cls.user2_email = f"student_beta_{cls.ts}@example.com"
        cls.user2_username = f"gamer_beta_{cls.ts}"
        cls.user2_password = "SecurePassword123!"

    def setUp(self):
        reset_rate_limiter()

    def test_complete_13_step_journey(self):
        # =====================================================================
        # Step 1: Register Account 1
        # =====================================================================
        reg_res = self.client.post("/api/register", json={
            "first_name": "Alpha",
            "last_name": "Student",
            "username": self.user1_username,
            "email": self.user1_email,
            "password": self.user1_password
        })
        self.assertEqual(reg_res.status_code, 201)
        reg_data = reg_res.get_json()
        self.assertTrue(reg_data["success"])
        user1_id = reg_data["user"]["id"]
        self.assertIsNotNone(user1_id)

        # Database Check: Verify user exists in MySQL
        conn = get_db_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT id, email, username FROM users WHERE id = %s", (user1_id,))
        db_user1 = cur.fetchone()
        self.assertIsNotNone(db_user1)
        self.assertEqual(db_user1["email"], self.user1_email)
        cur.close()
        conn.close()

        # =====================================================================
        # Step 2: Log in Account 1 using Username
        # =====================================================================
        login_res = self.client.post("/api/login", json={
            "username": self.user1_username,
            "password": self.user1_password
        })
        self.assertEqual(login_res.status_code, 200)
        login_data = login_res.get_json()
        self.assertTrue(login_data["success"])
        token1 = login_data["token"]
        self.assertIsNotNone(token1)

        auth_headers_1 = {
            "Authorization": f"Bearer {token1}",
            "Content-Type": "application/json"
        }

        # Create Subject for Account 1 to attach materials and syllabus
        subj_res = self.client.post("/api/subjects", json={
            "user_id": user1_id,
            "name": f"Quantum Computing {self.ts}",
            "difficulty": "hard"
        }, headers=auth_headers_1)
        self.assertEqual(subj_res.status_code, 201)
        subject_id = subj_res.get_json()["subject"]["id"]

        # =====================================================================
        # Step 3: Create a Study Group
        # =====================================================================
        group_res = self.client.post("/api/groups", json={
            "name": f"Quantum Research Squad {self.ts}",
            "description": "Collaborative quantum mechanics & computing study team",
            "is_private": False,
            "max_members": 20,
            "subject_id": subject_id
        }, headers=auth_headers_1)
        self.assertEqual(group_res.status_code, 201)
        group_data = group_res.get_json()
        self.assertTrue(group_data["success"])
        group_id = group_data["group"]["id"]
        invite_code = group_data["group"]["invite_code"]
        self.assertEqual(len(invite_code), 8)

        # Database Check: Verify group and membership in MySQL
        conn = get_db_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT id, name, owner_id FROM study_groups WHERE id = %s", (group_id,))
        db_group = cur.fetchone()
        self.assertIsNotNone(db_group)
        self.assertEqual(db_group["owner_id"], user1_id)
        cur.close()
        conn.close()

        # =====================================================================
        # Step 4: Register Account 2 and Join Group
        # =====================================================================
        reg2_res = self.client.post("/api/register", json={
            "first_name": "Beta",
            "last_name": "Scholar",
            "username": self.user2_username,
            "email": self.user2_email,
            "password": self.user2_password
        })
        self.assertEqual(reg2_res.status_code, 201)
        user2_id = reg2_res.get_json()["user"]["id"]

        login2_res = self.client.post("/api/login", json={
            "email": self.user2_email,
            "password": self.user2_password
        })
        self.assertEqual(login2_res.status_code, 200)
        token2 = login2_res.get_json()["token"]
        auth_headers_2 = {
            "Authorization": f"Bearer {token2}",
            "Content-Type": "application/json"
        }

        # Join via direct join API
        join_res = self.client.post(f"/api/groups/{group_id}/join", json={
            "user_id": user2_id
        }, headers=auth_headers_2)
        self.assertEqual(join_res.status_code, 200)

        # Database Check: Verify both members active in MySQL
        conn = get_db_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT user_id, role, status FROM group_members WHERE group_id = %s AND status = 'active'", (group_id,))
        active_members = {m["user_id"]: m["role"] for m in cur.fetchall()}
        self.assertIn(user1_id, active_members)
        self.assertIn(user2_id, active_members)
        self.assertEqual(active_members[user1_id], "owner")
        self.assertEqual(active_members[user2_id], "member")
        cur.close()
        conn.close()

        # =====================================================================
        # Step 5: Upload Notes and PYQs to Study Group
        # =====================================================================
        # Upload Notes
        notes_content = b"%PDF-1.4 Quantum Gates and Superposition Notes"
        notes_upload = self.client.post(
            f"/api/groups/{group_id}/resources/upload",
            data={
                "title": "Quantum Gates Handbook",
                "description": "Essential notes on Hadamard and CNOT gates",
                "resource_type": "notes",
                "subject_name": "Quantum Computing",
                "file": (io.BytesIO(notes_content), "quantum_gates.pdf")
            },
            content_type="multipart/form-data",
            headers={"Authorization": f"Bearer {token1}"}
        )
        self.assertEqual(notes_upload.status_code, 201)
        notes_resource_id = notes_upload.get_json()["resource"]["id"]

        # Upload PYQ
        pyq_content = b"%PDF-1.4 2025 Midterm Exam Previous Year Paper"
        pyq_upload = self.client.post(
            f"/api/groups/{group_id}/resources/upload",
            data={
                "title": "2025 Midterm PYQ",
                "description": "Past exam question paper with marking scheme",
                "resource_type": "pyq",
                "subject_name": "Quantum Computing",
                "file": (io.BytesIO(pyq_content), "pyq_2025.pdf")
            },
            content_type="multipart/form-data",
            headers={"Authorization": f"Bearer {token1}"}
        )
        self.assertEqual(pyq_upload.status_code, 201)
        pyq_resource_id = pyq_upload.get_json()["resource"]["id"]

        # =====================================================================
        # Step 6: Verify Account 2 can Access, Download, Like & Comment
        # =====================================================================
        # Fetch resources as Account 2
        res_list = self.client.get(
            f"/api/groups/{group_id}/resources?user_id={user2_id}",
            headers=auth_headers_2
        )
        self.assertEqual(res_list.status_code, 200)
        resources = res_list.get_json()["resources"]
        self.assertEqual(len(resources), 2)

        # Download notes as Account 2
        dl_res = self.client.get(
            f"/api/resources/{notes_resource_id}/download?user_id={user2_id}",
            headers=auth_headers_2
        )
        self.assertEqual(dl_res.status_code, 200)
        self.assertEqual(dl_res.data, notes_content)

        # Like resource as Account 2
        like_res = self.client.post(
            f"/api/resources/{notes_resource_id}/like",
            json={"user_id": user2_id},
            headers=auth_headers_2
        )
        self.assertEqual(like_res.status_code, 200)
        self.assertTrue(like_res.get_json()["liked"])

        # Comment on resource as Account 2
        comment_res = self.client.post(
            f"/api/resources/{notes_resource_id}/comments",
            json={"user_id": user2_id, "comment_text": "Remarkable summary of quantum gates!"},
            headers=auth_headers_2
        )
        self.assertEqual(comment_res.status_code, 201)

        # =====================================================================
        # Step 7: Upload Syllabus PDF
        # =====================================================================
        syllabus_text = (
            "COURSE SYLLABUS: Quantum Computing 101\n\n"
            "MODULE 1: Fundamentals of Quantum Information\n"
            "Unit 1.1: Qubits and Superposition\n"
            "Topics: Quantum state vectors, Dirac notation, Bloch sphere representation.\n"
            "Unit 1.2: Quantum Measurement Postulates\n"
            "Topics: Projective measurements, Born rule, state collapse.\n\n"
            "MODULE 2: Quantum Algorithms\n"
            "Unit 2.1: Deutsch-Jozsa Algorithm\n"
            "Topics: Oracle models, quantum parallelism, global phase.\n"
            "Unit 2.2: Grover Search\n"
            "Topics: Amplitude amplification, diffusion operator, quadratic speedup.\n"
        )
        syl_upload = self.client.post(
            "/api/documents/upload",
            data={
                "user_id": str(user1_id),
                "subject_id": str(subject_id),
                "document_type": "syllabus",
                "file": (io.BytesIO(syllabus_text.encode("utf-8")), "quantum_syllabus.txt")
            },
            content_type="multipart/form-data",
            headers={"Authorization": f"Bearer {token1}"}
        )
        self.assertIn(syl_upload.status_code, (200, 201))
        syl_doc_id = syl_upload.get_json()["document_id"]

        # =====================================================================
        # Step 8: Verify Automatic Topic Detection & Confirm
        # =====================================================================
        analysis_res = self.client.get(
            f"/api/syllabus/analysis/{syl_doc_id}?user_id={user1_id}",
            headers=auth_headers_1
        )
        self.assertEqual(analysis_res.status_code, 200)
        analysis_data = analysis_res.get_json()
        self.assertIn("extracted_data", analysis_data)
        extracted = analysis_data["extracted_data"]
        modules_or_units = extracted.get("modules") or extracted.get("units", [])
        self.assertGreaterEqual(len(modules_or_units), 1)

        # Confirm and persist topics into MySQL
        confirm_res = self.client.post(
            f"/api/syllabus/confirm/{syl_doc_id}",
            json={"user_id": user1_id, "subject_id": subject_id},
            headers=auth_headers_1
        )
        self.assertEqual(confirm_res.status_code, 200)

        # Database Check: Verify topics created under subject in MySQL
        conn = get_db_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT id, topic_name, status, confidence_level FROM topics WHERE subject_id = %s", (subject_id,))
        db_topics = cur.fetchall()
        self.assertGreaterEqual(len(db_topics), 1)
        test_topic_id = db_topics[0]["id"]
        cur.close()
        conn.close()

        # =====================================================================
        # Step 9: Update Topic Progress and Confidence
        # =====================================================================
        stat_res = self.client.put(
            f"/api/topics/{test_topic_id}/status",
            json={"status": "completed"},
            headers=auth_headers_1
        )
        self.assertEqual(stat_res.status_code, 200)

        conf_res = self.client.put(
            f"/api/topics/{test_topic_id}/confidence",
            json={"confidence_level": "high"},
            headers=auth_headers_1
        )
        self.assertEqual(conf_res.status_code, 200)

        # Database Check: Verify updated topic in MySQL
        conn = get_db_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT status, confidence_level FROM topics WHERE id = %s", (test_topic_id,))
        topic_updated = cur.fetchone()
        self.assertEqual(topic_updated["status"], "completed")
        self.assertIn(topic_updated["confidence_level"], (5, "high"))
        cur.close()
        conn.close()

        # =====================================================================
        # Step 10: Add Upcoming Exam & Group Exam
        # =====================================================================
        from datetime import date, timedelta
        exam_date_str = (date.today() + timedelta(days=5)).isoformat()

        # Personal Exam
        exam_res = self.client.post("/api/exams", json={
            "user_id": user1_id,
            "subject_id": subject_id,
            "exam_date": exam_date_str,
            "exam_type": "final",
            "weightage": 50
        }, headers=auth_headers_1)
        self.assertEqual(exam_res.status_code, 201)
        exam_id = exam_res.get_json()["exam"]["id"]

        # Group Exam
        grp_exam_res = self.client.post(f"/api/groups/{group_id}/exams", json={
            "user_id": user1_id,
            "subject_name": f"Quantum Computing {self.ts}",
            "exam_date": exam_date_str,
            "exam_time": "14:00:00",
            "remind_days_before": 1,
            "description": "Comprehensive Finals across all Modules"
        }, headers=auth_headers_1)
        self.assertEqual(grp_exam_res.status_code, 201)
        group_exam_id = grp_exam_res.get_json()["exam"]["id"]

        # =====================================================================
        # Step 11: Verify Notification Preferences & Scheduling
        # =====================================================================
        pref_res = self.client.post("/api/notifications/preferences", json={
            "email_enabled": True,
            "remind_7_days": True,
            "remind_3_days": True,
            "remind_1_day": True,
            "remind_exam_day": True,
            "preferred_send_hour": 8
        }, headers=auth_headers_1)
        self.assertEqual(pref_res.status_code, 200)

        # Test Email Dispatch
        test_email_res = self.client.post("/api/notifications/test-email", headers=auth_headers_1)
        self.assertEqual(test_email_res.status_code, 200)
        self.assertTrue(test_email_res.get_json()["success"])

        # Trigger group exam test reminder
        grp_rem_res = self.client.post(
            f"/api/groups/{group_id}/exams/{group_exam_id}/test-reminder",
            json={"user_id": user1_id},
            headers=auth_headers_1
        )
        self.assertEqual(grp_rem_res.status_code, 200)
        self.assertTrue(grp_rem_res.get_json()["success"])

        # Log a Study Session
        session_res = self.client.post("/api/study-session/log", json={
            "user_id": user1_id,
            "subject_id": subject_id,
            "topic_id": test_topic_id,
            "actual_minutes": 45,
            "planned_minutes": 45,
            "status": "completed",
            "notes": "Reviewed quantum circuits thoroughly"
        }, headers=auth_headers_1)
        self.assertEqual(session_res.status_code, 201)

        # =====================================================================
        # Step 12: Forgot Password & Reset Password Workflow
        # =====================================================================
        forgot_res = self.client.post("/api/forgot-password", json={
            "email": self.user1_email
        })
        self.assertEqual(forgot_res.status_code, 200)
        self.assertTrue(forgot_res.get_json()["success"])

        new_pass = "BrandNewPassword456!"
        reset_res = self.client.post("/api/reset-password", json={
            "email": self.user1_email,
            "new_password": new_pass
        })
        self.assertEqual(reset_res.status_code, 200)
        self.assertTrue(reset_res.get_json()["success"])

        # =====================================================================
        # Step 13: Re-login with New Password & Verify All Saved Data Persists
        # =====================================================================
        # Old password should now fail
        bad_login = self.client.post("/api/login", json={
            "email": self.user1_email,
            "password": self.user1_password
        })
        self.assertEqual(bad_login.status_code, 401)

        # New password succeeds
        good_login = self.client.post("/api/login", json={
            "email": self.user1_email,
            "password": new_pass
        })
        self.assertEqual(good_login.status_code, 200)
        new_token = good_login.get_json()["token"]
        new_headers = {"Authorization": f"Bearer {new_token}"}

        # Verify Subjects persist
        verify_subj = self.client.get(f"/api/subjects/{user1_id}", headers=new_headers)
        self.assertEqual(verify_subj.status_code, 200)
        subjs = verify_subj.get_json()["subjects"]
        self.assertTrue(any(s["id"] == subject_id for s in subjs))

        # Verify Topics persist
        verify_topics = self.client.get(f"/api/topics/{subject_id}", headers=new_headers)
        self.assertEqual(verify_topics.status_code, 200)
        topics = verify_topics.get_json()["topics"]
        self.assertGreaterEqual(len(topics), 1)

        # Verify Study Group persists
        verify_groups = self.client.get(f"/api/groups/my/{user1_id}", headers=new_headers)
        self.assertEqual(verify_groups.status_code, 200)
        groups = verify_groups.get_json()["groups"]
        self.assertTrue(any(g["id"] == group_id for g in groups))

        # Verify Exams persist
        verify_exams = self.client.get(f"/api/exams/{user1_id}", headers=new_headers)
        self.assertEqual(verify_exams.status_code, 200)
        exams = verify_exams.get_json()["exams"]
        self.assertTrue(any(e["id"] == exam_id for e in exams))

        # Verify Study Session Summary persists
        verify_summary = self.client.get(f"/api/study-session/summary/{user1_id}", headers=new_headers)
        self.assertEqual(verify_summary.status_code, 200)
        summary = verify_summary.get_json()
        self.assertGreaterEqual(summary.get("total_sessions", 0), 1)


if __name__ == "__main__":
    unittest.main()
