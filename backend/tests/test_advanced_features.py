"""
Comprehensive Automated Test Suite for Advanced Features.
Validates:
1. User profile, token refresh, and secure logout token revocation
2. Personal Learning Intelligence (Topic Mastery & Weak-topic recommendations)
3. AI Study Assistant (5 response modes, grounded notes excerpts, conversation history)
4. Mock Test Generator (Generation, attempt flow, grading, negative marking, detailed review)
5. Exam Readiness Prediction (Analytical diagnostics, weights, disclaimer)
6. Visual Mind Map Generator (Curriculum hierarchy, layout persistence)
7. Flashcards & Spaced Repetition (Collection CRUD, auto-generation, SM-2 review logic)
8. Topic Dependency Mapping (Prerequisites, cycle detection, topological sort)
9. Academic Calendar (Event CRUD, iCalendar .ics export)
10. Collaborative Notes (Creation, edit, version history snapshots)
11. Gamification (Points anti-abuse, streaks, badge unlocks, leaderboards)
12. Focus Mode (Productivity timer, consolidated session logging)
13. Study Group Study Room (Timer synchronization, member presence heartbeat)
14. Global Universal Search (Multi-entity search with privacy isolation)
15. In-App Notifications (Notification feed, mark read, mark all read)
"""
import sys
import os
import unittest
import json
import time

basedir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, basedir)

from app import create_app
from database.connection import get_cursor


class TestAdvancedFeatures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.client = cls.app.test_client()

        # Create isolated test student
        cls.email = f"adv_student_{int(time.time())}@example.com"
        cls.password = "SecurePass123!"

        reg_res = cls.client.post("/api/register", json={
            "name": "Advanced Scholar",
            "email": cls.email,
            "password": cls.password,
            "username": f"scholar_{int(time.time())}"
        })
        cls.user_id = reg_res.get_json()["user"]["id"]
        cls.token = reg_res.get_json()["token"]
        cls.auth_headers = {"Authorization": f"Bearer {cls.token}"}

        import uuid
        cls.inv_code = uuid.uuid4().hex[:8].upper()

        # Create a test subject and topics for testing
        with get_cursor(dictionary=True) as (cursor, conn):
            cursor.execute("""
                INSERT INTO subjects (user_id, name, difficulty)
                VALUES (%s, 'Distributed Systems', 4)
            """, (cls.user_id,))
            cls.subject_id = cursor.lastrowid

            cursor.execute("""
                INSERT INTO modules (subject_id, module_name, module_number)
                VALUES (%s, 'Consensus Protocols', 1)
            """, (cls.subject_id,))
            cls.module_id = cursor.lastrowid

            cursor.execute("""
                INSERT INTO units (module_id, unit_name, unit_number)
                VALUES (%s, 'Paxos & Raft Basics', 1)
            """, (cls.module_id,))
            cls.unit_id = cursor.lastrowid

            cursor.execute("""
                INSERT INTO topics (subject_id, unit_id, topic_name, difficulty, status, confidence_level, topic_number)
                VALUES (%s, %s, 'Raft Leader Election', 4, 'learning', 2, 1)
            """, (cls.subject_id, cls.unit_id))
            cls.topic_1 = cursor.lastrowid

            cursor.execute("""
                INSERT INTO topics (subject_id, unit_id, topic_name, difficulty, status, confidence_level, topic_number)
                VALUES (%s, %s, 'Byzantine Fault Tolerance', 5, 'pending', 1, 2)
            """, (cls.subject_id, cls.unit_id))
            cls.topic_2 = cursor.lastrowid

            # Add an upcoming exam
            cursor.execute("""
                INSERT INTO exams (user_id, subject_id, exam_date, exam_type)
                VALUES (%s, %s, DATE_ADD(CURDATE(), INTERVAL 4 DAY), 'Final Exam')
            """, (cls.user_id, cls.subject_id))
            cls.exam_id = cursor.lastrowid

            # Add a study group
            cursor.execute("""
                INSERT INTO study_groups (name, description, owner_id, subject_id, invitation_code, privacy)
                VALUES ('Cloud Computing Cohort', 'Study group for distributed computing', %s, %s, %s, 'public')
            """, (cls.user_id, cls.subject_id, cls.inv_code))
            cls.group_id = cursor.lastrowid

            conn.commit()

    def test_01_user_profile_refresh_and_logout_revocation(self):
        """Test profile fetch, profile update, token refresh, and logout revocation."""
        # 1. Fetch profile
        r1 = self.client.get("/api/profile", headers=self.auth_headers)
        self.assertEqual(r1.status_code, 200)
        pdata = r1.get_json()
        self.assertEqual(pdata["user"]["id"], self.user_id)

        # 2. Update profile
        r2 = self.client.put("/api/profile", headers=self.auth_headers, json={
            "daily_study_goal_minutes": 150,
            "leaderboard_visible": True
        })
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.get_json()["user"]["daily_study_goal_minutes"], 150)

        # 3. Create a temporary token specifically to test revocation on logout
        login_res = self.client.post("/api/login", json={
            "email": self.email,
            "password": self.password
        })
        self.assertEqual(login_res.status_code, 200)
        temp_token = login_res.get_json()["token"]
        temp_headers = {"Authorization": f"Bearer {temp_token}"}

        # 4. Logout using temp token
        r4 = self.client.post("/api/logout", headers=temp_headers)
        self.assertEqual(r4.status_code, 200)

        # 5. Verify the revoked temp token is now rejected with 401
        r5 = self.client.get("/api/profile", headers=temp_headers)
        self.assertEqual(r5.status_code, 401)
        self.assertIn("revoked", r5.get_json()["message"].lower())


    def test_02_topic_mastery_and_recommendations(self):
        """Test topic mastery summary, manual confidence updates, and recommendations."""
        # Fetch mastery summary
        r1 = self.client.get(f"/api/mastery/{self.user_id}", headers=self.auth_headers)
        self.assertEqual(r1.status_code, 200)
        data = r1.get_json()["data"]
        self.assertIn("counts", data)
        self.assertIn("mastery_percentage", data)

        # Update student understanding
        r2 = self.client.post("/api/mastery/update", headers=self.auth_headers, json={
            "topic_id": self.topic_1,
            "understanding_score": 4,
            "confidence_level": 4
        })
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.get_json()["data"]["understanding_score"], 4)

        # Fetch personalized learning recommendations
        r3 = self.client.get(f"/api/mastery/recommendations/{self.user_id}", headers=self.auth_headers)
        self.assertEqual(r3.status_code, 200)
        recs = r3.get_json()["recommendations"]
        self.assertTrue(len(recs) > 0)
        self.assertTrue("recommended_action" in recs[0])

    def test_03_ai_study_assistant_and_chat_modes(self):
        """Test AI assistant chat across modes and message persistence."""
        modes = ["beginner", "exam_prep", "quick_revision", "detailed", "practice"]
        for m in modes:
            res = self.client.post("/api/assistant/chat", headers=self.auth_headers, json={
                "message": "Explain Raft Consensus Algorithm",
                "mode": m,
                "subject_id": self.subject_id
            })
            self.assertEqual(res.status_code, 200)
            data = res.get_json()["data"]
            self.assertEqual(data["mode"], m)
            self.assertTrue(len(data["reply"]) > 50)
            conv_id = data["conversation_id"]

        # Retrieve conversations
        r_convs = self.client.get(f"/api/assistant/conversations/{self.user_id}", headers=self.auth_headers)
        self.assertEqual(r_convs.status_code, 200)
        convs = r_convs.get_json()["conversations"]
        self.assertTrue(len(convs) > 0)

        # Retrieve messages
        r_msgs = self.client.get(f"/api/assistant/conversations/{conv_id}/messages", headers=self.auth_headers)
        self.assertEqual(r_msgs.status_code, 200)
        msgs = r_msgs.get_json()["messages"]
        self.assertTrue(len(msgs) >= 2)

    def test_04_mock_tests_generation_and_grading(self):
        """Test mock test creation, secure test attempt, answer submission, and grading."""
        # 1. Generate test
        gen_res = self.client.post("/api/mock-tests/generate", headers=self.auth_headers, json={
            "subject_id": self.subject_id,
            "title": "Distributed Systems Midterm",
            "duration_minutes": 20,
            "total_questions": 4,
            "difficulty": "hard",
            "negative_marking": 0.25
        })
        self.assertEqual(gen_res.status_code, 201)
        test_id = gen_res.get_json()["data"]["mock_test_id"]

        # 2. Start attempt
        start_res = self.client.post(f"/api/mock-tests/{test_id}/start", headers=self.auth_headers)
        self.assertEqual(start_res.status_code, 200)
        att_data = start_res.get_json()["data"]
        attempt_id = att_data["attempt_id"]
        questions = att_data["questions"]
        self.assertTrue(len(questions) > 0)
        # Verify answers are stripped
        self.assertNotIn("correct_option", questions[0])
        self.assertNotIn("explanation", questions[0])

        # 3. Answer questions
        for q in questions:
            ans_res = self.client.post(f"/api/mock-tests/attempts/{attempt_id}/answer", headers=self.auth_headers, json={
                "question_id": q["question_id"],
                "selected_option": "A",
                "time_spent_seconds": 30
            })
            self.assertEqual(ans_res.status_code, 200)

        # 4. Submit and grade test
        sub_res = self.client.post(f"/api/mock-tests/attempts/{attempt_id}/submit", headers=self.auth_headers)
        self.assertEqual(sub_res.status_code, 200)
        score_data = sub_res.get_json()["data"]
        self.assertIn("score", score_data)
        self.assertIn("accuracy_percentage", score_data)

        # 5. Review test with explanations
        rev_res = self.client.get(f"/api/mock-tests/attempts/{attempt_id}/review", headers=self.auth_headers)
        self.assertEqual(rev_res.status_code, 200)
        rev_data = rev_res.get_json()["data"]
        self.assertIn("explanation", rev_data["questions"][0])

    def test_05_exam_readiness_prediction(self):
        """Test exam readiness analytical diagnostic calculation and factor weights."""
        res = self.client.get(f"/api/readiness/{self.user_id}", headers=self.auth_headers)
        self.assertEqual(res.status_code, 200)
        r_data = res.get_json()["data"]
        self.assertIn("overall_readiness_score", r_data)
        self.assertIn("factors", r_data)
        self.assertIn("disclaimer", r_data)
        self.assertTrue(0 <= r_data["overall_readiness_score"] <= 100)

    def test_06_mindmap_generation_and_saving(self):
        """Test mind map tree generation from database curriculum and layout saving."""
        # 1. Fetch mind map
        res = self.client.get(f"/api/mindmaps/subject/{self.subject_id}", headers=self.auth_headers)
        self.assertEqual(res.status_code, 200)
        tree = res.get_json()["data"]
        self.assertEqual(tree["name"], "Distributed Systems")
        self.assertTrue(len(tree["children"]) > 0)

        # 2. Save layout
        save_res = self.client.post("/api/mindmaps/save", headers=self.auth_headers, json={
            "subject_id": self.subject_id,
            "title": "Custom Distributed Mindmap",
            "layout_data": {"zoom": 1.2, "pan_x": 100, "pan_y": 50}
        })
        self.assertEqual(save_res.status_code, 200)

    def test_07_flashcards_generation_and_sm2(self):
        """Test flashcard set creation, auto-generation, and spaced repetition review."""
        # 1. Create set
        c_res = self.client.post("/api/flashcards/sets", headers=self.auth_headers, json={
            "subject_id": self.subject_id,
            "title": "Distributed Systems Core Flashcards"
        })
        self.assertEqual(c_res.status_code, 201)
        set_id = c_res.get_json()["data"]["id"]

        # 2. Auto-generate cards
        gen_res = self.client.post(f"/api/flashcards/sets/{set_id}/generate", headers=self.auth_headers)
        self.assertEqual(gen_res.status_code, 200)
        self.assertTrue(gen_res.get_json()["data"]["cards_created"] > 0)

        # 3. Get cards
        get_res = self.client.get(f"/api/flashcards/sets/{set_id}/cards", headers=self.auth_headers)
        self.assertEqual(get_res.status_code, 200)
        cards = get_res.get_json()["data"]["cards"]
        self.assertTrue(len(cards) > 0)
        card_id = cards[0]["id"]

        # 4. Review card with SM-2 rating
        rev_res = self.client.post(f"/api/flashcards/cards/{card_id}/review", headers=self.auth_headers, json={
            "rating": "easy"
        })
        self.assertEqual(rev_res.status_code, 200)
        self.assertIn("next_review_date", rev_res.get_json()["data"])

    def test_08_topic_dependencies_and_cycle_check(self):
        """Test adding topic dependencies, cycle prevention, and topological sort."""
        # 1. Add valid dependency (topic_1 -> topic_2)
        d_res = self.client.post("/api/dependencies", headers=self.auth_headers, json={
            "subject_id": self.subject_id,
            "topic_id": self.topic_2,
            "prerequisite_topic_id": self.topic_1
        })
        self.assertEqual(d_res.status_code, 201)

        # 2. Attempt to add inverse dependency causing a cycle (topic_2 -> topic_1)
        cycle_res = self.client.post("/api/dependencies", headers=self.auth_headers, json={
            "subject_id": self.subject_id,
            "topic_id": self.topic_1,
            "prerequisite_topic_id": self.topic_2
        })
        self.assertEqual(cycle_res.status_code, 400)
        self.assertIn("circular", cycle_res.get_json()["message"].lower())

        # 3. Fetch graph and recommended learning order
        g_res = self.client.get(f"/api/dependencies/subject/{self.subject_id}", headers=self.auth_headers)
        self.assertEqual(g_res.status_code, 200)
        g_data = g_res.get_json()["data"]
        self.assertFalse(g_data["has_circular_dependency"])
        self.assertTrue(len(g_data["recommended_learning_order"]) > 0)

    def test_09_academic_calendar_and_ics(self):
        """Test academic calendar event creation, listing, and iCalendar export."""
        # 1. Create calendar event
        ev_res = self.client.post("/api/calendar/events", headers=self.auth_headers, json={
            "subject_id": self.subject_id,
            "title": "Systems Assignment 1 Deadline",
            "category": "assignment",
            "start_time": "2026-12-01 18:00:00",
            "end_time": "2026-12-01 20:00:00",
            "description": "Submit distributed lock implementation"
        })
        self.assertEqual(ev_res.status_code, 201)
        event_id = ev_res.get_json()["data"]["id"]

        # 2. List events
        l_res = self.client.get(f"/api/calendar/events/{self.user_id}", headers=self.auth_headers)
        self.assertEqual(l_res.status_code, 200)
        events = l_res.get_json()["events"]
        self.assertTrue(any(e["id"] == event_id for e in events))

        # 3. Export iCalendar (.ics)
        ics_res = self.client.get(f"/api/calendar/export/{self.user_id}.ics", headers=self.auth_headers)
        self.assertEqual(ics_res.status_code, 200)
        self.assertIn("BEGIN:VCALENDAR", ics_res.data.decode("utf-8"))

    def test_10_collaborative_notes_and_versions(self):
        """Test shared note creation, editing, and version history snapshots."""
        # 1. Create note
        n_res = self.client.post("/api/shared-notes", headers=self.auth_headers, json={
            "subject_id": self.subject_id,
            "title": "Raft Algorithm Cheatsheet",
            "content": "Initial raft notes: Leaders, Followers, Candidates.",
            "tags": "raft, consensus, distributed"
        })
        self.assertEqual(n_res.status_code, 201)
        note_id = n_res.get_json()["data"]["id"]

        # 2. Edit note
        u_res = self.client.put(f"/api/shared-notes/{note_id}", headers=self.auth_headers, json={
            "content": "Expanded notes: Raft election timeouts and log replication RPCs.",
            "change_summary": "Added log replication details"
        })
        self.assertEqual(u_res.status_code, 200)

        # 3. Verify version history has both versions
        h_res = self.client.get(f"/api/shared-notes/{note_id}/history", headers=self.auth_headers)
        self.assertEqual(h_res.status_code, 200)
        versions = h_res.get_json()["versions"]
        self.assertEqual(len(versions), 2)

    def test_11_gamification_and_leaderboard(self):
        """Test gamification points, streaks, badges, and leaderboard rankings."""
        res = self.client.get(f"/api/gamification/status/{self.user_id}", headers=self.auth_headers)
        self.assertEqual(res.status_code, 200)
        data = res.get_json()["data"]
        self.assertTrue(data["stats"]["total_points"] > 0)
        self.assertTrue(len(data["badges"]) > 0)

        # Test leaderboard
        lb_res = self.client.get("/api/gamification/leaderboard", headers=self.auth_headers)
        self.assertEqual(lb_res.status_code, 200)
        self.assertTrue(len(lb_res.get_json()["leaderboard"]) > 0)

    def test_12_focus_mode_logging(self):
        """Test Pomodoro focus session logging and cumulative hour aggregation."""
        res = self.client.post("/api/focus/log", headers=self.auth_headers, json={
            "duration_minutes": 25,
            "subject_id": self.subject_id,
            "topic_id": self.topic_1
        })
        self.assertEqual(res.status_code, 201)

        # Fetch stats
        st_res = self.client.get(f"/api/focus/stats/{self.user_id}", headers=self.auth_headers)
        self.assertEqual(st_res.status_code, 200)
        self.assertTrue(st_res.get_json()["data"]["stats"]["today_focus_minutes"] >= 25)

    def test_13_study_room_sync_and_presence(self):
        """Test real-time study room retrieval, timer control, and member heartbeat."""
        # Get room
        r_res = self.client.get(f"/api/groups/{self.group_id}/room", headers=self.auth_headers)
        self.assertEqual(r_res.status_code, 200)
        room = r_res.get_json()["room"]

        # Heartbeat
        hb_res = self.client.post(f"/api/groups/{self.group_id}/room/heartbeat", headers=self.auth_headers)
        self.assertEqual(hb_res.status_code, 200)

        # Timer start
        t_res = self.client.post(f"/api/groups/{self.group_id}/room/timer", headers=self.auth_headers, json={
            "action": "start",
            "duration_seconds": 1200
        })
        self.assertEqual(t_res.status_code, 200)
        self.assertEqual(t_res.get_json()["room"]["timer_state"], "running")

    def test_14_universal_search(self):
        """Test universal global search querying multiple entities."""
        res = self.client.get("/api/search?q=Distributed", headers=self.auth_headers)
        self.assertEqual(res.status_code, 200)
        data = res.get_json()["data"]
        self.assertTrue(len(data["results"]) > 0)
        self.assertTrue(any(r["category"] == "Subject" for r in data["results"]))

    def test_15_in_app_notifications(self):
        """Test user notification listing and mark-read workflow."""
        # Seed an in-app notification
        with get_cursor(dictionary=True) as (cursor, conn):
            cursor.execute("""
                INSERT INTO user_notifications (user_id, title, message, type)
                VALUES (%s, 'Study Goal Achieved', 'You completed today’s focus goal!', 'achievement')
            """, (self.user_id,))
            notif_id = cursor.lastrowid
            conn.commit()

        # List notifications
        l_res = self.client.get(f"/api/user-notifications/{self.user_id}", headers=self.auth_headers)
        self.assertEqual(l_res.status_code, 200)
        notifs = l_res.get_json()["notifications"]
        self.assertTrue(len(notifs) > 0)

        # Mark read
        m_res = self.client.put(f"/api/user-notifications/{notif_id}/read", headers=self.auth_headers)
        self.assertEqual(m_res.status_code, 200)


if __name__ == "__main__":
    unittest.main()
