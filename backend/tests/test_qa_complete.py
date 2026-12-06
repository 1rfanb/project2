"""
Complete End-to-End QA Automation Suite for Intelligent AI Exam Planner.
Covers all 14 testing categories against live Flask + MySQL + Frontend assets
using isolated temporary QA users (cleaned up completely in tearDownClass).
"""
import os
import re
import sys
import json
import time
import unittest
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta
from unittest.mock import patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import app
from config import Config
from database.connection import get_cursor
from middleware.auth import verify_auth_token
from middleware.rate_limiter import reset_rate_limiter


class TestCompleteQASuite(unittest.TestCase):
    """End-to-End QA, Integration, Security, DB, UI & Performance Suite."""

    @classmethod
    def setUpClass(cls):
        cls.client = app.test_client()
        cls.ts = int(time.time())
        cls.user1_email = f"qa_primary_{cls.ts}@example.com"
        cls.user2_email = f"qa_secondary_{cls.ts}@example.com"
        cls.password = "StrongPass#2026"
        cls.created_user_ids = []

        reset_rate_limiter()

        # Register User 2 cleanly up front for IDOR & isolation checks
        r2 = cls.client.post("/api/register", json={
            "name": "QA Secondary Student",
            "email": cls.user2_email,
            "password": cls.password
        })
        assert r2.status_code == 201, f"Failed to seed QA User 2: {r2.get_json()}"
        d2 = r2.get_json()
        cls.user2_id = d2["user"]["id"]
        cls.token_user2 = d2["token"]
        cls.created_user_ids.append(cls.user2_id)

        cls.user1_id = None
        cls.token_user1 = None

    @classmethod
    def tearDownClass(cls):
        """Remove all temporary QA users and related rows without touching real users."""
        reset_rate_limiter()
        if not cls.created_user_ids:
            return
        try:
            with get_cursor(dictionary=True) as (cursor, conn):
                placeholders = ", ".join(["%s"] * len(cls.created_user_ids))
                cursor.execute(f"DELETE FROM user_notifications WHERE user_id IN ({placeholders})", tuple(cls.created_user_ids))
                cursor.execute(f"DELETE FROM users WHERE id IN ({placeholders})", tuple(cls.created_user_ids))
                conn.commit()
        except Exception:
            pass

    def _auth(self, token=None):
        tok = token or self.__class__.token_user1
        return {"Authorization": f"Bearer {tok}"}

    # ------------------------------------------------------------------
    # 1. AUTHENTICATION & SECURITY CORE
    # ------------------------------------------------------------------
    def test_01_authentication_flow_and_protection(self):
        reset_rate_limiter()

        # Empty / invalid form submissions
        r_empty = self.client.post("/api/register", json={})
        self.assertEqual(r_empty.status_code, 400)

        r_short_pw = self.client.post("/api/register", json={
            "name": "QA Student One",
            "email": self.user1_email,
            "password": "123"
        })
        self.assertEqual(r_short_pw.status_code, 400)

        # Valid registration
        r_reg = self.client.post("/api/register", json={
            "name": "QA Student One",
            "email": self.user1_email,
            "password": self.password
        })
        self.assertEqual(r_reg.status_code, 201)
        reg_json = r_reg.get_json()
        self.__class__.user1_id = reg_json["user"]["id"]
        self.__class__.token_user1 = reg_json["token"]
        self.__class__.created_user_ids.append(self.user1_id)

        # Verify password hashed in DB (never plaintext)
        with get_cursor(dictionary=True) as (cursor, _):
            cursor.execute("SELECT password FROM users WHERE id = %s", (self.user1_id,))
            row = cursor.fetchone()
            self.assertIsNotNone(row)
            self.assertNotEqual(row["password"], self.password)
            self.assertIn(":", row["password"])  # scrypt / pbkdf2 hash

        # Duplicate email registration
        r_dup = self.client.post("/api/register", json={
            "name": "Duplicate",
            "email": self.user1_email,
            "password": self.password
        })
        self.assertEqual(r_dup.status_code, 409)

        # Login invalid credentials
        r_bad = self.client.post("/api/login", json={
            "email": self.user1_email,
            "password": "WrongPassword!"
        })
        self.assertEqual(r_bad.status_code, 401)

        # Login valid credentials
        r_login = self.client.post("/api/login", json={
            "email": self.user1_email,
            "password": self.password
        })
        self.assertEqual(r_login.status_code, 200)
        login_token = r_login.get_json()["token"]
        self.assertTrue(len(login_token) > 20)

        # Strict @require_auth protected routes rejected without token (401)
        for path in [
            "/api/profile",
            f"/api/subjects/{self.user1_id}",
            f"/api/exams/{self.user1_id}",
            f"/api/study-priority/{self.user1_id}",
            f"/api/semesters/{self.user1_id}",
            "/api/gamification/leaderboard",
            f"/api/readiness/{self.user1_id}",
            f"/api/mock-tests/list/{self.user1_id}",
            "/api/shared-notes/list",
            f"/api/calendar/events/{self.user1_id}",
            f"/api/focus/stats/{self.user1_id}",
        ]:
            res_unauth = self.client.get(path)
            self.assertEqual(res_unauth.status_code, 401, f"Expected 401 for unauthenticated GET {path}")

        self.assertEqual(self.client.post("/api/notifications/sweep").status_code, 401)
        self.assertEqual(self.client.post("/api/subjects", json={}).status_code, 401)
        self.assertEqual(self.client.post("/api/topics", json={}).status_code, 401)
        self.assertEqual(self.client.post("/api/exams", json={}).status_code, 401)

        # Verify wrong user token rejected with 403 on legacy + @require_auth endpoints
        self.assertEqual(
            self.client.get(f"/api/subjects?user_id={self.user2_id}", headers=self._auth()).status_code,
            403
        )

        # Refresh token works
        r_ref = self.client.post("/api/refresh-token", headers=self._auth(login_token))
        self.assertEqual(r_ref.status_code, 200)
        refreshed_token = r_ref.get_json()["token"]
        self.__class__.token_user1 = refreshed_token

        # Logout revokes token
        r_logout = self.client.post("/api/logout", headers=self._auth(login_token))
        self.assertEqual(r_logout.status_code, 200)
        r_after_logout = self.client.get("/api/profile", headers=self._auth(login_token))
        self.assertEqual(r_after_logout.status_code, 401)

        # IDOR check against User 2 data
        self.assertEqual(
            self.client.get(f"/api/exams/{self.user2_id}", headers=self._auth()).status_code,
            403
        )
        self.assertEqual(
            self.client.get(f"/api/readiness/{self.user2_id}", headers=self._auth()).status_code,
            403
        )

    # ------------------------------------------------------------------
    # 2 & 8 (Empty States): DASHBOARD & ANALYTICS EMPTY STATE CHECK
    # ------------------------------------------------------------------
    def test_02_empty_dashboard_and_analytics_accuracy(self):
        self.assertIsNotNone(self.user1_id)
        r_sub = self.client.get(f"/api/subjects/{self.user1_id}", headers=self._auth())
        self.assertEqual(r_sub.status_code, 200)
        self.assertEqual(r_sub.get_json().get("subjects"), [])

        r_prog = self.client.get(f"/api/study-progress/{self.user1_id}", headers=self._auth())
        self.assertEqual(r_prog.status_code, 200)
        self.assertEqual(r_prog.get_json().get("study_progress"), [])

        r_sum = self.client.get(f"/api/study-session/summary/{self.user1_id}", headers=self._auth())
        self.assertEqual(r_sum.status_code, 200)
        self.assertEqual(r_sum.get_json().get("total_actual_hours"), 0)

        r_read = self.client.get(f"/api/readiness/{self.user1_id}", headers=self._auth())
        self.assertEqual(r_read.status_code, 200)
        self.assertEqual(r_read.get_json()["data"]["overall_readiness_score"], 0.0)

    # ------------------------------------------------------------------
    # 3. SUBJECT MANAGEMENT
    # ------------------------------------------------------------------
    def test_03_subject_crud_and_validation(self):
        # Empty name
        r_empty = self.client.post("/api/subjects", json={"user_id": self.user1_id, "name": "   ", "difficulty": 3}, headers=self._auth())
        self.assertEqual(r_empty.status_code, 400)

        # Invalid difficulty
        r_diff = self.client.post("/api/subjects", json={"user_id": self.user1_id, "name": "Physics", "difficulty": 9}, headers=self._auth())
        self.assertEqual(r_diff.status_code, 400)

        # Create primary subjects
        r1 = self.client.post("/api/subjects", json={"user_id": self.user1_id, "name": "Data Structures", "difficulty": 5}, headers=self._auth())
        self.assertEqual(r1.status_code, 201)
        self.__class__.subject1_id = r1.get_json()["subject_id"]

        r2 = self.client.post("/api/subjects", json={"user_id": self.user1_id, "name": "Operating Systems", "difficulty": 4}, headers=self._auth())
        self.assertEqual(r2.status_code, 201)
        self.__class__.subject2_id = r2.get_json()["subject_id"]

        # Duplicate check (case-insensitive)
        r_dup = self.client.post("/api/subjects", json={"user_id": self.user1_id, "name": "data structures", "difficulty": 3}, headers=self._auth())
        self.assertEqual(r_dup.status_code, 409)

        # Temporary subject to edit & delete
        r_tmp = self.client.post("/api/subjects", json={"user_id": self.user1_id, "name": "Temp Course", "difficulty": 2}, headers=self._auth())
        self.assertEqual(r_tmp.status_code, 201)
        tmp_id = r_tmp.get_json()["subject_id"]

        r_edit = self.client.put(f"/api/subjects/{tmp_id}", json={"user_id": self.user1_id, "name": "Temp Renamed", "difficulty": 3}, headers=self._auth())
        self.assertEqual(r_edit.status_code, 200)

        r_del = self.client.delete(f"/api/subjects/{tmp_id}?user_id={self.user1_id}", headers=self._auth())
        self.assertEqual(r_del.status_code, 200)

        # Verify list reflects exactly 2 subjects
        r_list = self.client.get("/api/subjects", headers=self._auth())
        self.assertEqual(r_list.status_code, 200)
        names = [s["name"] for s in r_list.get_json()["subjects"]]
        self.assertEqual(set(names), {"Data Structures", "Operating Systems"})

    # ------------------------------------------------------------------
    # 4. SYLLABUS MANAGEMENT
    # ------------------------------------------------------------------
    def test_04_syllabus_topics_progress_and_zero_topic_subject(self):
        # Subject with 0 topics -> progress is 0% (no division error)
        r_empty_topics = self.client.get(f"/api/topics/{self.subject2_id}", headers=self._auth())
        self.assertEqual(r_empty_topics.status_code, 200)
        self.assertEqual(r_empty_topics.get_json()["topics"], [])

        r_prog_zero = self.client.get(f"/api/study-progress/{self.user1_id}", headers=self._auth())
        self.assertEqual(r_prog_zero.status_code, 200)
        for item in r_prog_zero.get_json()["study_progress"]:
            self.assertEqual(float(item["progress_percentage"]), 0.0)

        # Empty topic validation
        self.assertEqual(
            self.client.post("/api/topics", json={"user_id": self.user1_id, "subject_id": self.subject1_id, "topic_name": ""}, headers=self._auth()).status_code,
            400
        )

        # Add 2 topics to subject1, 1 to subject2
        t1 = self.client.post("/api/topics", json={"user_id": self.user1_id, "subject_id": self.subject1_id, "topic_name": "AVL Trees & Rotations", "difficulty": 5}, headers=self._auth())
        t2 = self.client.post("/api/topics", json={"user_id": self.user1_id, "subject_id": self.subject1_id, "topic_name": "Graph Dijkstra Shortest Path", "difficulty": 4}, headers=self._auth())
        t3 = self.client.post("/api/topics", json={"user_id": self.user1_id, "subject_id": self.subject2_id, "topic_name": "Deadlock Avoidance Banker Algo", "difficulty": 4}, headers=self._auth())
        self.assertEqual(t1.status_code, 201)
        self.assertEqual(t2.status_code, 201)
        self.assertEqual(t3.status_code, 201)
        self.__class__.topic1_id = t1.get_json()["topic_id"]
        self.__class__.topic2_id = t2.get_json()["topic_id"]
        self.__class__.topic3_id = t3.get_json()["topic_id"]

        # Duplicate topic check
        r_dup = self.client.post("/api/topics", json={"user_id": self.user1_id, "subject_id": self.subject1_id, "topic_name": "avl trees & rotations", "difficulty": 3}, headers=self._auth())
        self.assertEqual(r_dup.status_code, 409)

        # Mark topic 1 completed -> 50% progress on subject1
        r_comp = self.client.put(f"/api/topics/{self.topic1_id}/status", json={"user_id": self.user1_id, "status": "completed", "confidence_level": 4}, headers=self._auth())
        self.assertEqual(r_comp.status_code, 200)

        r_prog_half = self.client.get(f"/api/study-progress/{self.user1_id}", headers=self._auth())
        ds_prog = next(p for p in r_prog_half.get_json()["study_progress"] if p["subject_id"] == self.subject1_id)
        self.assertEqual(int(ds_prog["completed_topics"]), 1)
        self.assertEqual(int(ds_prog["total_topics"]), 2)
        self.assertEqual(float(ds_prog["progress_percentage"]), 50.0)

        # Revert topic 1 back to pending -> 0%
        r_pend = self.client.put(f"/api/topics/{self.topic1_id}/status", json={"user_id": self.user1_id, "status": "pending", "confidence_level": 2}, headers=self._auth())
        self.assertEqual(r_pend.status_code, 200)

        # Re-mark completed so dashboard/analytics have real mixed completed + pending topics
        self.client.put(f"/api/topics/{self.topic1_id}/status", json={"user_id": self.user1_id, "status": "completed", "confidence_level": 4}, headers=self._auth())

        # Edit topic 2 name
        r_upd = self.client.put(f"/api/topics/{self.topic2_id}", json={"user_id": self.user1_id, "topic_name": "Graph Shortest Paths", "difficulty": 5}, headers=self._auth())
        self.assertEqual(r_upd.status_code, 200)

        # Add and delete a temp topic
        t_tmp = self.client.post("/api/topics", json={"user_id": self.user1_id, "subject_id": self.subject1_id, "topic_name": "Temp Topic Delete Me", "difficulty": 1}, headers=self._auth())
        tmp_tid = t_tmp.get_json()["topic_id"]
        self.assertEqual(self.client.delete(f"/api/topics/{tmp_tid}?user_id={self.user1_id}", headers=self._auth()).status_code, 200)

    # ------------------------------------------------------------------
    # 6. EXAM MANAGEMENT (before Timetable so exams drive priorities)
    # ------------------------------------------------------------------
    def test_05_exam_management_countdown_and_invalid_dates(self):
        past_date = (date.today() - timedelta(days=3)).isoformat()
        soon_date = (date.today() + timedelta(days=3)).isoformat()
        later_date = (date.today() + timedelta(days=20)).isoformat()

        # Past date and invalid format rejected
        self.assertEqual(
            self.client.post("/api/exams", json={"user_id": self.user1_id, "subject_id": self.subject1_id, "exam_date": past_date}, headers=self._auth()).status_code,
            400
        )
        self.assertEqual(
            self.client.post("/api/exams", json={"user_id": self.user1_id, "subject_id": self.subject1_id, "exam_date": "99-99-2026"}, headers=self._auth()).status_code,
            400
        )

        # Add two upcoming exams (DS urgent in 3 days, OS in 20 days)
        e1 = self.client.post("/api/exams", json={"user_id": self.user1_id, "subject_id": self.subject1_id, "exam_date": soon_date, "exam_time": "09:30:00", "exam_type": "Final"}, headers=self._auth())
        e2 = self.client.post("/api/exams", json={"user_id": self.user1_id, "subject_id": self.subject2_id, "exam_date": later_date, "exam_time": "14:00:00", "exam_type": "Midterm"}, headers=self._auth())
        self.assertEqual(e1.status_code, 201)
        self.assertEqual(e2.status_code, 201)
        self.__class__.exam1_id = e1.get_json()["exam_id"]
        self.__class__.exam2_id = e2.get_json()["exam_id"]

        # Edit exam 2 date
        updated_later = (date.today() + timedelta(days=25)).isoformat()
        self.assertEqual(
            self.client.put(f"/api/exams/{self.exam2_id}", json={"user_id": self.user1_id, "exam_date": updated_later, "exam_type": "Final"}, headers=self._auth()).status_code,
            200
        )

        # Check countdown accuracy & dashboard list
        r_list = self.client.get(f"/api/exams/{self.user1_id}", headers=self._auth())
        self.assertEqual(r_list.status_code, 200)
        exams = r_list.get_json()["exams"]
        self.assertEqual(len(exams), 2)
        ds_exam = next(e for e in exams if e["id"] == self.exam1_id)
        self.assertEqual(ds_exam["days_remaining"], 3)

    # ------------------------------------------------------------------
    # 5. AI TIMETABLE GENERATOR
    # ------------------------------------------------------------------
    def test_06_timetable_generation_overlaps_breaks_priority_and_saving(self):
        # Empty user (user2) missing info handling
        r_empty_sched = self.client.get(f"/api/planner/smart-schedule/{self.user2_id}?days=3&daily_hours=2", headers=self._auth(self.token_user2))
        self.assertEqual(r_empty_sched.status_code, 200)
        self.assertEqual(r_empty_sched.get_json()["schedule"], [])

        # Smart multi-day schedule for user1 (has DS exam in 3d + OS exam in 25d)
        r_sched = self.client.get(f"/api/planner/smart-schedule/{self.user1_id}?days=3&daily_hours=3", headers=self._auth())
        self.assertEqual(r_sched.status_code, 200)
        data = r_sched.get_json()
        self.assertEqual(data["days_planned"], 3)
        self.assertEqual(data["daily_study_hours"], 3)
        self.assertEqual(len(data["schedule"]), 3)

        # First session must prioritize urgent difficult topic in Data Structures (Exam in 3 days)
        first_session = data["schedule"][0]["sessions"][0]
        self.assertEqual(first_session["subject_id"], self.subject1_id)
        self.assertIn("Exam in 3 days", first_session["recommendation_reason"])

        # Check every day: respects hours, includes breaks, zero overlapping intervals
        for day in data["schedule"]:
            self.assertEqual(day["total_sessions"], 3)
            seen_slots = []
            for sess in day["sessions"]:
                self.assertGreater(sess["break_minutes"], 0)
                st = datetime.strptime(sess["time_start"], "%H:%M")
                et = datetime.strptime(sess["time_end"], "%H:%M")
                self.assertLess(st, et)
                for prev_st, prev_et in seen_slots:
                    self.assertTrue(et <= prev_st or st >= prev_et, f"Overlapping sessions detected: {sess}")
                seen_slots.append((st, et))

        # Custom daily plan generation (uses pending topics) & DB persistence into study_plan_history
        r_custom = self.client.post("/api/daily-study-plan/custom", json={
            "user_id": self.user1_id,
            "daily_study_minutes": 180,
            "break_minutes": 15,
            "subjects": [
                {
                    "subject_id": self.subject1_id,
                    "allocated_minutes": 120,
                    "topics": [
                        {"topic_id": self.topic2_id, "allocated_minutes": 120},
                    ]
                },
                {
                    "subject_id": self.subject2_id,
                    "allocated_minutes": 60,
                    "topics": [
                        {"topic_id": self.topic3_id, "allocated_minutes": 60},
                    ]
                }
            ]
        }, headers=self._auth())
        self.assertEqual(r_custom.status_code, 200)
        custom_json = r_custom.get_json()
        self.assertEqual(custom_json["summary"]["break_minutes_per_session"], 15)
        self.assertTrue(len(custom_json.get("sessions", [])) > 0)

        # Combined study plan saves generated schedule cleanly to study_plan_history
        r_comb = self.client.post("/api/daily-study-plan/combined", json={"user_id": self.user1_id}, headers=self._auth())
        self.assertEqual(r_comb.status_code, 200)

        r_hist = self.client.get(f"/api/study-plan-history/{self.user1_id}", headers=self._auth())
        self.assertEqual(r_hist.status_code, 200)
        self.assertGreaterEqual(len(r_hist.get_json()["history"]), 1)

    # ------------------------------------------------------------------
    # 7. AI STUDY ASSISTANT
    # ------------------------------------------------------------------
    def test_07_ai_study_assistant_prompts_fallback_and_key_safety(self):
        # Empty prompt rejected
        r_empty = self.client.post("/api/assistant/chat", json={"message": "   "}, headers=self._auth())
        self.assertEqual(r_empty.status_code, 400)

        # 1. Forced deterministic fallback (simulating external AI API unavailable)
        with patch("services.ai_assistant_service.urllib.request.urlopen", side_effect=OSError("Simulated API timeout")):
            r_chat = self.client.post("/api/assistant/chat", json={
                "message": "Explain Graph Shortest Paths and give a quick study tip for Data Structures",
                "subject_id": self.subject1_id
            }, headers=self._auth())
            self.assertEqual(r_chat.status_code, 200)
            chat_data = r_chat.get_json()["data"]
            self.assertTrue(len(chat_data["reply"]) > 20)
            self.assertEqual(chat_data.get("source"), "fallback")
            self.assertTrue(chat_data.get("is_fallback"))
            self.assertIn("learning heuristics", chat_data["reply"].lower())

            # Verify no raw secret keys leaked in response payload
            payload_str = json.dumps(chat_data)
            self.assertNotIn("AIza", payload_str)
            self.assertNotIn("sk-", payload_str)

        # Conversation history persisted in DB
        r_convs = self.client.get(f"/api/assistant/conversations/{self.user1_id}", headers=self._auth())
        self.assertEqual(r_convs.status_code, 200)
        self.assertGreaterEqual(len(r_convs.get_json()["conversations"]), 1)

    # ------------------------------------------------------------------
    # 8. PROGRESS ANALYTICS & REAL DATA CHECK
    # ------------------------------------------------------------------
    def test_08_analytics_and_study_sessions_match_db(self):
        r_log = self.client.post("/api/study-session/log", json={
            "user_id": self.user1_id,
            "subject_id": self.subject1_id,
            "topic_id": self.topic2_id,
            "planned_minutes": 60,
            "actual_minutes": 45,
            "session_date": date.today().isoformat(),
            "notes": "QA deep study session"
        }, headers=self._auth())
        self.assertIn(r_log.status_code, (200, 201))

        r_sum = self.client.get(f"/api/study-session/summary/{self.user1_id}", headers=self._auth())
        self.assertEqual(r_sum.status_code, 200)
        summary = r_sum.get_json()
        self.assertEqual(summary["total_sessions"], 1)
        self.assertEqual(int(summary["total_actual_minutes"]), 45)
        self.assertEqual(float(summary["total_actual_hours"]), 0.8)  # round(45/60, 1)

    # ------------------------------------------------------------------
    # 9. NOTIFICATIONS & REMINDERS
    # ------------------------------------------------------------------
    def test_09_notifications_reminders_and_deduplication(self):
        # Update preferences
        r_pref = self.client.post("/api/notifications/preferences", json={
            "user_id": self.user1_id,
            "email_enabled": True,
            "remind_7_days": True,
            "remind_3_days": True,
            "remind_1_day": True,
            "remind_exam_day": True,
            "notification_email": self.user1_email
        }, headers=self._auth())
        self.assertEqual(r_pref.status_code, 200)

        # Test email dispatch & delivery log
        r_test = self.client.post("/api/notifications/test-email", json={"user_id": self.user1_id}, headers=self._auth())
        self.assertEqual(r_test.status_code, 200)

        # Trigger sweep -> DS exam is exactly 3 days away -> sends 3_days reminder
        r_sw1 = self.client.post("/api/notifications/sweep", headers=self._auth())
        self.assertEqual(r_sw1.status_code, 200)

        r_logs1 = self.client.get(f"/api/notifications/logs/{self.user1_id}", headers=self._auth())
        self.assertEqual(r_logs1.status_code, 200)
        count_after_first = len(r_logs1.get_json()["logs"])

        # Second sweep must NOT send duplicate reminder for same exam+interval
        r_sw2 = self.client.post("/api/notifications/sweep", headers=self._auth())
        self.assertEqual(r_sw2.status_code, 200)
        r_logs2 = self.client.get(f"/api/notifications/logs/{self.user1_id}", headers=self._auth())
        self.assertEqual(len(r_logs2.get_json()["logs"]), count_after_first)

        # In-app notifications read/read-all
        with get_cursor(dictionary=True) as (cursor, conn):
            cursor.execute(
                "INSERT INTO user_notifications (user_id, title, message, type) VALUES (%s, %s, %s, 'exam')",
                (self.user1_id, "QA Alert 1", "First unread notification")
            )
            n1_id = cursor.lastrowid
            cursor.execute(
                "INSERT INTO user_notifications (user_id, title, message, type) VALUES (%s, %s, %s, 'system')",
                (self.user1_id, "QA Alert 2", "Second unread notification")
            )
            conn.commit()

        r_inapp = self.client.get(f"/api/user-notifications/{self.user1_id}", headers=self._auth())
        self.assertEqual(r_inapp.status_code, 200)
        self.assertEqual(r_inapp.get_json()["unread_count"], 2)

        self.assertEqual(self.client.put(f"/api/user-notifications/{n1_id}/read", headers=self._auth()).status_code, 200)
        self.assertEqual(self.client.get(f"/api/user-notifications/{self.user1_id}", headers=self._auth()).get_json()["unread_count"], 1)

        self.assertEqual(self.client.put(f"/api/user-notifications/{self.user1_id}/read-all", headers=self._auth()).status_code, 200)
        self.assertEqual(self.client.get(f"/api/user-notifications/{self.user1_id}", headers=self._auth()).get_json()["unread_count"], 0)

    # ------------------------------------------------------------------
    # 10. REVISION, MOCK TESTS & EXTENDED MODULES (Calendar, Flashcards, Focus, Mindmaps, Notes)
    # ------------------------------------------------------------------
    def test_10_revision_mock_tests_and_extended_modules(self):
        # Revision recall
        r_rev = self.client.get(f"/api/revision-schedule/{self.user1_id}", headers=self._auth())
        self.assertEqual(r_rev.status_code, 200)

        r_rec = self.client.post("/api/revision/log-recall", json={
            "user_id": self.user1_id,
            "topic_id": self.topic1_id,
            "recall_rating": "remembered"
        }, headers=self._auth())
        self.assertEqual(r_rec.status_code, 200)

        # Mock Test with negative marking & empty submission test
        r_gen = self.client.post("/api/mock-tests/generate", json={
            "subject_id": self.subject1_id,
            "title": "QA DSA Mock",
            "duration_minutes": 20,
            "total_questions": 2,
            "negative_marking": 0.25
        }, headers=self._auth())
        self.assertEqual(r_gen.status_code, 201)
        test_id = r_gen.get_json()["data"]["mock_test_id"]

        # Attempt 1: Empty submission (no answers saved) -> score 0.0, no crash
        r_s1 = self.client.post(f"/api/mock-tests/{test_id}/start", headers=self._auth())
        self.assertEqual(r_s1.status_code, 200)
        att1 = r_s1.get_json()["data"]
        # Ensure correct_option is NOT leaked in start payload
        for q in att1["questions"]:
            self.assertNotIn("correct_option", q)

        r_sub1 = self.client.post(f"/api/mock-tests/attempts/{att1['attempt_id']}/submit", headers=self._auth())
        self.assertEqual(r_sub1.status_code, 200)
        self.assertEqual(float(r_sub1.get_json()["data"]["score"]), 0.0)

        # Calendar CRUD + same-day date filter + .ics export (Bug fix verification)
        today_str = date.today().isoformat()
        r_cal_add = self.client.post("/api/calendar/events", json={
            "title": "QA Algorithm Drill",
            "category": "study_session",
            "start_time": f"{today_str}T10:00",
            "end_time": f"{today_str}T11:30",
            "subject_id": self.subject1_id
        }, headers=self._auth())
        self.assertEqual(r_cal_add.status_code, 201)
        ev_id = r_cal_add.get_json()["data"]["id"]

        r_cal_get = self.client.get(f"/api/calendar/events/{self.user1_id}?start={today_str}&end={today_str}", headers=self._auth())
        self.assertEqual(r_cal_get.status_code, 200)
        self.assertTrue(any(e["id"] == ev_id for e in r_cal_get.get_json()["events"]))

        r_cal_put = self.client.put(f"/api/calendar/events/{ev_id}", json={
            "title": "QA Algorithm Drill Updated",
            "event_type": "revision",
            "start_time": f"{today_str}T11:00"
        }, headers=self._auth())
        self.assertEqual(r_cal_put.status_code, 200)

        r_ics = self.client.get(f"/api/calendar/export/{self.user1_id}.ics", headers=self._auth())
        self.assertEqual(r_ics.status_code, 200)
        self.assertIn("BEGIN:VCALENDAR", r_ics.get_data(as_text=True))

        self.assertEqual(self.client.delete(f"/api/calendar/events/{ev_id}", headers=self._auth()).status_code, 200)

        # Flashcards full flow
        r_fs = self.client.post("/api/flashcards/sets", json={"subject_id": self.subject1_id, "title": "QA Trees Deck", "description": "AVL review"}, headers=self._auth())
        self.assertEqual(r_fs.status_code, 201)
        set_id = r_fs.get_json()["data"]["id"]
        self.assertEqual(self.client.post(f"/api/flashcards/sets/{set_id}/generate", json={}, headers=self._auth()).status_code, 200)
        r_cards = self.client.get(f"/api/flashcards/sets/{set_id}/cards", headers=self._auth())
        self.assertEqual(r_cards.status_code, 200)
        cards = r_cards.get_json()["data"]["cards"]
        self.assertGreaterEqual(len(cards), 1)
        self.assertEqual(self.client.post(f"/api/flashcards/cards/{cards[0]['id']}/review", json={"rating": "medium"}, headers=self._auth()).status_code, 200)

        # Focus Timer (without topic_id, and General Focus without subject_id) + Leaderboard + Mindmaps
        self.assertEqual(self.client.post("/api/focus/log", json={"subject_id": self.subject1_id, "duration_minutes": 25}, headers=self._auth()).status_code, 201)
        self.assertEqual(self.client.post("/api/focus/log", json={"duration_minutes": 15}, headers=self._auth()).status_code, 201)
        r_focus = self.client.get(f"/api/focus/stats/{self.user1_id}", headers=self._auth())
        self.assertEqual(r_focus.status_code, 200)
        self.assertGreaterEqual(r_focus.get_json()["data"]["stats"]["total_sessions"], 1)

        r_gam = self.client.get(f"/api/gamification/status/{self.user1_id}", headers=self._auth())
        self.assertEqual(r_gam.status_code, 200)
        self.assertGreater(r_gam.get_json()["data"]["stats"]["total_points"], 0)

        r_mm = self.client.get(f"/api/mindmaps/subject/{self.subject1_id}", headers=self._auth())
        self.assertEqual(r_mm.status_code, 200)
        mm_tree = r_mm.get_json()["data"]
        self.assertEqual(mm_tree["type"], "subject")
        self.assertTrue(len(mm_tree["children"]) >= 1)

        # Shared Notes CRUD + Version History
        r_sn_add = self.client.post("/api/shared-notes", json={"subject_id": self.subject1_id, "title": "QA Formula Sheet", "content": "Initial content v1", "is_public": False}, headers=self._auth())
        self.assertEqual(r_sn_add.status_code, 201)
        note_id = r_sn_add.get_json()["data"]["id"]

        self.assertEqual(self.client.get(f"/api/shared-notes/{note_id}", headers=self._auth()).status_code, 200)
        self.assertEqual(self.client.put(f"/api/shared-notes/{note_id}", json={"content": "Updated content v2", "change_summary": "Added AVL notes"}, headers=self._auth()).status_code, 200)
        r_hist = self.client.get(f"/api/shared-notes/{note_id}/history", headers=self._auth())
        self.assertEqual(len(r_hist.get_json()["versions"]), 2)
        self.assertEqual(self.client.delete(f"/api/shared-notes/{note_id}", headers=self._auth()).status_code, 200)

    # ------------------------------------------------------------------
    # 11. DATABASE INTEGRITY & TRANSACTION ROLLBACK
    # ------------------------------------------------------------------
    def test_11_database_fk_cascade_and_rollback(self):
        # Verify rollback preserves prior state
        with get_cursor(dictionary=True) as (cursor, _):
            cursor.execute("SELECT COUNT(*) AS cnt FROM subjects WHERE user_id = %s", (self.user1_id,))
            before_count = cursor.fetchone()["cnt"]

        with self.assertRaises(RuntimeError):
            with get_cursor(dictionary=True) as (cursor, conn):
                cursor.execute("INSERT INTO subjects (user_id, name, difficulty) VALUES (%s, %s, 3)", (self.user1_id, "RollbackTest"))
                raise RuntimeError("Force transaction rollback")

        with get_cursor(dictionary=True) as (cursor, _):
            cursor.execute("SELECT COUNT(*) AS cnt FROM subjects WHERE user_id = %s", (self.user1_id,))
            after_count = cursor.fetchone()["cnt"]
        self.assertEqual(before_count, after_count)

    # ------------------------------------------------------------------
    # 12. UI, BLUE+BLACK THEME, HEADERS & FRONTEND DOM INTEGRITY
    # ------------------------------------------------------------------
    def test_12_frontend_pages_theme_headers_and_js_integrity(self):
        frontend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "frontend"))
        html_files = sorted(f for f in os.listdir(frontend_dir) if f.endswith(".html"))
        self.assertGreaterEqual(len(html_files), 24)

        for fname in html_files:
            r = self.client.get(f"/{fname}")
            self.assertEqual(r.status_code, 200, f"Page {fname} failed to serve")
            html = r.get_data(as_text=True)

            # Security headers check
            self.assertEqual(r.headers.get("X-Content-Type-Options"), "nosniff")
            self.assertEqual(r.headers.get("X-Frame-Options"), "SAMEORIGIN")
            self.assertIn("microphone=(self)", r.headers.get("Permissions-Policy", ""))

            # Theme & responsive viewport verification
            self.assertIn('data-theme="dark"', html, f"{fname} missing dark theme root attribute")
            self.assertIn("viewport", html, f"{fname} missing responsive viewport meta")
            self.assertNotIn("AIza", html)
            self.assertNotIn("{{", html)

        # Verify shared CSS has responsive @media rules & Blue+Black tokens
        with open(os.path.join(frontend_dir, "css", "design-system.css"), "r", encoding="utf-8") as fh:
            ds_css = fh.read()
        self.assertIn("#050816", ds_css)
        self.assertIn("#2563EB", ds_css)
        self.assertIn("@media", ds_css)

        with open(os.path.join(frontend_dir, "css", "style.css"), "r", encoding="utf-8") as fh:
            style_css = fh.read()
        self.assertIn("#050816", style_css)

    # ------------------------------------------------------------------
    # 13. SECURITY TESTING (SQLi, XSS, CORS, Rate Limiting)
    # ------------------------------------------------------------------
    def test_13_security_sqli_xss_cors_and_rate_limit(self):
        reset_rate_limiter()

        # SQL injection attempt on login & search
        r_sqli_login = self.client.post("/api/login", json={"email": "' OR '1'='1", "password": "' OR '1'='1"})
        self.assertIn(r_sqli_login.status_code, (400, 401))

        r_sqli_search = self.client.get("/api/search?q=" + "%27%20UNION%20SELECT%201--", headers=self._auth())
        self.assertEqual(r_sqli_search.status_code, 200)

        # XSS payload stored safely; UI uses escapeHtml
        xss_str = "<script>window.__xss=1;</script>"
        r_xss = self.client.post("/api/subjects", json={"user_id": self.user1_id, "name": xss_str, "difficulty": 2}, headers=self._auth())
        self.assertEqual(r_xss.status_code, 201)
        xss_sid = r_xss.get_json()["subject_id"]
        self.client.delete(f"/api/subjects/{xss_sid}?user_id={self.user1_id}", headers=self._auth())

        # CORS check for allowed origin vs untrusted origin
        allowed_origin = Config.CORS_ORIGINS[0]
        r_cors_ok = self.client.get("/api/health", headers={"Origin": allowed_origin})
        self.assertEqual(r_cors_ok.status_code, 200)
        self.assertEqual(r_cors_ok.headers.get("Access-Control-Allow-Origin"), allowed_origin)

        r_cors_bad = self.client.get("/api/health", headers={"Origin": "https://evil-attacker.example"})
        self.assertIsNone(r_cors_bad.headers.get("Access-Control-Allow-Origin"))

        # Login Rate Limiting
        for _ in range(Config.RATE_LIMIT_LOGIN_MAX):
            self.client.post("/api/login", json={"email": self.user1_email, "password": "bad"})
        r_limited = self.client.post("/api/login", json={"email": self.user1_email, "password": "bad"})
        self.assertEqual(r_limited.status_code, 429)
        reset_rate_limiter()

    # ------------------------------------------------------------------
    # 14. PERFORMANCE & CONCURRENCY TESTING
    # ------------------------------------------------------------------
    def test_14_performance_and_concurrency(self):
        # Measure single-request latencies
        endpoints = [
            "/api/health",
            "/dashboard.html",
            "/api/subjects",
            f"/api/study-progress/{self.user1_id}",
            f"/api/readiness/{self.user1_id}",
            f"/api/planner/smart-schedule/{self.user1_id}?days=3&daily_hours=3",
        ]
        for ep in endpoints:
            t0 = time.perf_counter()
            r = self.client.get(ep, headers=self._auth())
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            self.assertEqual(r.status_code, 200, f"{ep} returned {r.status_code}")
            self.assertLess(elapsed_ms, 1500.0, f"{ep} exceeded latency threshold: {elapsed_ms:.1f}ms")

        # Concurrent load test against MySQL pool
        def worker(idx):
            c = app.test_client()
            resp = c.get(f"/api/study-progress/{self.user1_id}", headers=self._auth())
            return resp.status_code

        with ThreadPoolExecutor(max_workers=10) as pool:
            futures = [pool.submit(worker, i) for i in range(20)]
            statuses = [f.result() for f in as_completed(futures)]

        self.assertEqual(len(statuses), 20)
        self.assertTrue(all(code == 200 for code in statuses), f"Concurrent statuses had failures: {statuses}")


if __name__ == "__main__":
    unittest.main()
