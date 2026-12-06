"""
Automated Integration Tests for Study Groups, Resource Library, and Notification Reminders.
"""
import sys
import os
import io
import unittest
import json

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import app
from middleware.auth import generate_auth_token
from middleware.rate_limiter import reset_rate_limiter
from database.connection import get_db_connection


class TestStudyGroupsAndReminders(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = app.test_client()
        reset_rate_limiter()

        # Connect to DB and ensure we have test users
        conn = get_db_connection()
        cur = conn.cursor(dictionary=True)

        # Create or fetch test student 1
        cur.execute("SELECT id, email FROM users WHERE email = %s", ("test_owner@example.com",))
        user1 = cur.fetchone()
        if not user1:
            cur.execute(
                "INSERT INTO users (name, email, password) VALUES (%s, %s, %s)",
                ("TestOwner", "test_owner@example.com", "hash12345")
            )
            conn.commit()
            cls.user1_id = cur.lastrowid
        else:
            cls.user1_id = user1["id"]

        # Create or fetch test student 2
        cur.execute("SELECT id, email FROM users WHERE email = %s", ("test_peer@example.com",))
        user2 = cur.fetchone()
        if not user2:
            cur.execute(
                "INSERT INTO users (name, email, password) VALUES (%s, %s, %s)",
                ("TestPeer", "test_peer@example.com", "hash12345")
            )
            conn.commit()
            cls.user2_id = cur.lastrowid
        else:
            cls.user2_id = user2["id"]

        cur.close()
        conn.close()

        cls.user1_token = generate_auth_token(cls.user1_id, "test_owner@example.com")
        cls.user2_token = generate_auth_token(cls.user2_id, "test_peer@example.com")

        cls.auth_headers_1 = {
            "Authorization": f"Bearer {cls.user1_token}",
            "Content-Type": "application/json"
        }
        cls.auth_headers_2 = {
            "Authorization": f"Bearer {cls.user2_token}",
            "Content-Type": "application/json"
        }

    def setUp(self):
        reset_rate_limiter()

    def test_01_create_public_and_private_groups(self):
        # 1. Create public group
        res1 = self.client.post("/api/groups", json={
            "name": "DSA Masterminds",
            "description": "Daily LeetCode & DSA discussion group",
            "is_private": False,
            "max_members": 25,
            "subject_id": None
        }, headers=self.auth_headers_1)

        self.assertEqual(res1.status_code, 201)
        data1 = res1.get_json()
        self.assertTrue(data1["success"])
        self.assertIn("group", data1)
        TestStudyGroupsAndReminders.public_group_id = data1["group"]["id"]
        TestStudyGroupsAndReminders.invite_code = data1["group"]["invite_code"]
        self.assertEqual(len(TestStudyGroupsAndReminders.invite_code), 8)

        # 2. Create private group
        res2 = self.client.post("/api/groups", json={
            "name": "OS Private Club",
            "description": "Invite-only operating systems exam team",
            "is_private": True,
            "max_members": 10
        }, headers=self.auth_headers_1)

        self.assertEqual(res2.status_code, 201)
        data2 = res2.get_json()
        self.assertTrue(data2["success"])
        TestStudyGroupsAndReminders.private_group_id = data2["group"]["id"]

    def test_02_get_user_and_discover_groups(self):
        # My groups for user 1
        res = self.client.get(f"/api/groups/my/{self.user1_id}", headers=self.auth_headers_1)
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data["success"])
        self.assertGreaterEqual(len(data["groups"]), 2)

        # Discover public groups
        d_res = self.client.get("/api/groups/discover?search=DSA", headers=self.auth_headers_2)
        self.assertEqual(d_res.status_code, 200)
        d_data = d_res.get_json()
        self.assertTrue(d_data["success"])
        self.assertGreaterEqual(len(d_data["groups"]), 1)

    def test_03_join_by_invite_code(self):
        res = self.client.post("/api/groups/join-code", json={
            "invite_code": self.invite_code
        }, headers=self.auth_headers_2)

        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(data["group_id"], self.public_group_id)

    def test_04_request_and_resolve_private_group_access(self):
        # User 2 requests access to private group
        req_res = self.client.post(
            f"/api/groups/{self.private_group_id}/request-access",
            json={"message": "Please let me in, I have lecture notes!"},
            headers=self.auth_headers_2
        )
        self.assertEqual(req_res.status_code, 201)
        req_data = req_res.get_json()
        self.assertTrue(req_data["success"])

        # User 1 views pending join requests
        list_res = self.client.get(
            f"/api/groups/{self.private_group_id}/join-requests",
            headers=self.auth_headers_1
        )
        self.assertEqual(list_res.status_code, 200)
        requests = list_res.get_json()["requests"]
        self.assertGreaterEqual(len(requests), 1)
        request_id = requests[0]["id"]

        # User 1 approves request
        approve_res = self.client.post(
            f"/api/groups/{self.private_group_id}/join-requests/{request_id}/resolve",
            json={"action": "approve"},
            headers=self.auth_headers_1
        )
        self.assertEqual(approve_res.status_code, 200)
        self.assertTrue(approve_res.get_json()["success"])

    def test_05_group_members_and_role_management(self):
        # Fetch members
        m_res = self.client.get(f"/api/groups/{self.public_group_id}/members", headers=self.auth_headers_1)
        self.assertEqual(m_res.status_code, 200)
        members = m_res.get_json()["members"]
        self.assertGreaterEqual(len(members), 2)

        # Owner promotes User 2 to moderator
        role_res = self.client.put(
            f"/api/groups/{self.public_group_id}/members/{self.user2_id}/role",
            json={"role": "moderator"},
            headers=self.auth_headers_1
        )
        self.assertEqual(role_res.status_code, 200)
        self.assertTrue(role_res.get_json()["success"])

    def test_06_announcements_and_discussions(self):
        # Post announcement
        ann_res = self.client.post(
            f"/api/groups/{self.public_group_id}/announcements",
            json={"title": "Midterm Review Session", "content": "Live Zoom review tonight at 8 PM.", "is_pinned": True},
            headers=self.auth_headers_1
        )
        self.assertEqual(ann_res.status_code, 201)

        # Get announcements
        get_ann = self.client.get(f"/api/groups/{self.public_group_id}/announcements", headers=self.auth_headers_2)
        self.assertEqual(get_ann.status_code, 200)
        self.assertGreaterEqual(len(get_ann.get_json()["announcements"]), 1)

        # Send discussion message
        msg_res = self.client.post(
            f"/api/groups/{self.public_group_id}/discussions",
            json={"message": "Hey team, what chapters are covered on Quiz 2?"},
            headers=self.auth_headers_2
        )
        self.assertEqual(msg_res.status_code, 201)

        # Fetch discussions
        get_msgs = self.client.get(f"/api/groups/{self.public_group_id}/discussions", headers=self.auth_headers_1)
        self.assertEqual(get_msgs.status_code, 200)
        self.assertGreaterEqual(len(get_msgs.get_json()["messages"]), 1)

    def test_07_resource_upload_download_and_social(self):
        # Upload a resource file
        test_file_data = b"%PDF-1.4 Mock exam notes and solutions test content"
        file_obj = (io.BytesIO(test_file_data), "mock_solutions.pdf")

        upload_headers = {
            "Authorization": f"Bearer {self.user1_token}"
        }
        res = self.client.post(
            f"/api/groups/{self.public_group_id}/resources/upload",
            data={
                "title": "Module 3 Past Solutions",
                "description": "Complete step-by-step proofs for graph traversal",
                "resource_type": "notes",
                "file": file_obj
            },
            content_type="multipart/form-data",
            headers=upload_headers
        )
        self.assertEqual(res.status_code, 201)
        res_data = res.get_json()
        self.assertTrue(res_data["success"])
        resource_id = res_data["resource"]["id"]

        # List resources
        list_res = self.client.get(f"/api/groups/{self.public_group_id}/resources", headers=self.auth_headers_2)
        self.assertEqual(list_res.status_code, 200)
        resources = list_res.get_json()["resources"]
        self.assertGreaterEqual(len(resources), 1)

        # Download resource
        dl_res = self.client.get(f"/api/resources/{resource_id}/download", headers=self.auth_headers_2)
        self.assertEqual(dl_res.status_code, 200)
        self.assertEqual(dl_res.data, test_file_data)

        # Like resource
        like_res = self.client.post(f"/api/resources/{resource_id}/like", headers=self.auth_headers_2)
        self.assertEqual(like_res.status_code, 200)
        self.assertTrue(like_res.get_json()["liked"])

        # Bookmark resource
        bm_res = self.client.post(f"/api/resources/{resource_id}/bookmark", headers=self.auth_headers_2)
        self.assertEqual(bm_res.status_code, 200)
        self.assertTrue(bm_res.get_json()["bookmarked"])

        # Add comment
        comment_res = self.client.post(
            f"/api/resources/{resource_id}/comments",
            json={"content": "Super helpful proofs, thanks a ton!"},
            headers=self.auth_headers_2
        )
        self.assertEqual(comment_res.status_code, 201)

        # Get comments
        get_comments = self.client.get(f"/api/resources/{resource_id}/comments", headers=self.auth_headers_1)
        self.assertEqual(get_comments.status_code, 200)
        self.assertGreaterEqual(len(get_comments.get_json()["comments"]), 1)

    def test_08_notifications_and_email_scheduler(self):
        # 1. Get preferences
        get_pref = self.client.get(f"/api/notifications/preferences/{self.user1_id}", headers=self.auth_headers_1)
        self.assertEqual(get_pref.status_code, 200)

        # 2. Update preferences
        upd_pref = self.client.post("/api/notifications/preferences", json={
            "email_enabled": True,
            "remind_7_days": True,
            "remind_3_days": True,
            "remind_1_day": True,
            "remind_exam_day": True,
            "preferred_send_hour": 7
        }, headers=self.auth_headers_1)
        self.assertEqual(upd_pref.status_code, 200)
        self.assertTrue(upd_pref.get_json()["success"])

        # 3. Send test email
        test_email = self.client.post("/api/notifications/test-email", headers=self.auth_headers_1)
        self.assertEqual(test_email.status_code, 200)
        self.assertTrue(test_email.get_json()["success"])

        # 4. Sweep trigger
        sweep_res = self.client.post("/api/notifications/sweep", headers=self.auth_headers_1)
        self.assertEqual(sweep_res.status_code, 200)
        self.assertTrue(sweep_res.get_json()["success"])

    def test_09_auth_login_with_username_and_email(self):
        import time
        unique_suffix = int(time.time())
        username = f"gamer_student_{unique_suffix}"
        email = f"gamer_{unique_suffix}@example.com"
        password = "SecurePassword123!"

        # Register with first_name, last_name, username, email, password
        reg_res = self.client.post("/api/register", json={
            "first_name": "Gamer",
            "last_name": "Student",
            "username": username,
            "email": email,
            "password": password
        })
        self.assertEqual(reg_res.status_code, 201)
        reg_data = reg_res.get_json()
        self.assertTrue(reg_data["success"])
        self.assertIn("user", reg_data)
        self.assertEqual(reg_data["user"]["username"], username)

        # Login with username
        login_u_res = self.client.post("/api/login", json={
            "username": username,
            "password": password
        })
        self.assertEqual(login_u_res.status_code, 200)
        login_u_data = login_u_res.get_json()
        self.assertTrue(login_u_data["success"])
        self.assertIn("token", login_u_data)

        # Login with email
        login_e_res = self.client.post("/api/login", json={
            "email": email,
            "password": password
        })
        self.assertEqual(login_e_res.status_code, 200)
        login_e_data = login_e_res.get_json()
        self.assertTrue(login_e_data["success"])
        self.assertIn("token", login_e_data)

    def test_10_public_group_direct_join_and_leave(self):
        # 1. User 1 creates a new public squad
        res = self.client.post("/api/groups", json={
            "name": "Discrete Math Sprint",
            "description": "Exam preparation sprint group",
            "is_private": False,
            "max_members": 15
        }, headers=self.auth_headers_1)
        self.assertEqual(res.status_code, 201)
        group_id = res.get_json()["group"]["id"]

        # 2. User 2 directly joins via POST /api/groups/<group_id>/join
        join_res = self.client.post(f"/api/groups/{group_id}/join", json={
            "user_id": self.user2_id
        }, headers=self.auth_headers_2)
        self.assertEqual(join_res.status_code, 200)
        self.assertTrue(join_res.get_json()["success"])

        # 3. Verify User 2 is active member
        members_res = self.client.get(f"/api/groups/{group_id}/members", headers=self.auth_headers_1)
        self.assertEqual(members_res.status_code, 200)
        member_ids = [m["user_id"] for m in members_res.get_json()["members"]]
        self.assertIn(self.user2_id, member_ids)

        # 4. User 2 leaves the group via POST /api/groups/<group_id>/leave
        leave_res = self.client.post(f"/api/groups/{group_id}/leave", json={
            "user_id": self.user2_id
        }, headers=self.auth_headers_2)
        self.assertEqual(leave_res.status_code, 200)
        self.assertTrue(leave_res.get_json()["success"])

        # 5. Verify User 2 is no longer active member
        members_res2 = self.client.get(f"/api/groups/{group_id}/members", headers=self.auth_headers_1)
        self.assertEqual(members_res2.status_code, 200)
        member_ids2 = [m["user_id"] for m in members_res2.get_json()["members"]]
        self.assertNotIn(self.user2_id, member_ids2)

    def test_11_group_exams_and_reminders(self):
        # 1. Schedule a group exam
        from datetime import date, timedelta
        exam_date = (date.today() + timedelta(days=2)).isoformat()

        exam_res = self.client.post(f"/api/groups/{self.public_group_id}/exams", json={
            "user_id": self.user1_id,
            "subject_name": "Data Structures Midterm",
            "exam_date": exam_date,
            "exam_time": "10:00:00",
            "remind_days_before": 1,
            "description": "Covers Trees, Heaps, and Graphs"
        }, headers=self.auth_headers_1)
        self.assertEqual(exam_res.status_code, 201)
        exam_data = exam_res.get_json()
        self.assertTrue(exam_data["success"])
        exam_id = exam_data["exam"]["id"]

        # 2. List group exams
        list_res = self.client.get(
            f"/api/groups/{self.public_group_id}/exams?user_id={self.user1_id}",
            headers=self.auth_headers_1
        )
        self.assertEqual(list_res.status_code, 200)
        exams = list_res.get_json()["exams"]
        self.assertGreaterEqual(len(exams), 1)
        target = next((e for e in exams if e["id"] == exam_id), None)
        self.assertIsNotNone(target)
        self.assertEqual(target["subject_name"], "Data Structures Midterm")
        self.assertIn("countdown_label", target)

        # 3. Test reminder trigger
        test_rem_res = self.client.post(
            f"/api/groups/{self.public_group_id}/exams/{exam_id}/test-reminder",
            json={"user_id": self.user1_id},
            headers=self.auth_headers_1
        )
        self.assertEqual(test_rem_res.status_code, 200)
        rem_data = test_rem_res.get_json()
        self.assertTrue(rem_data["success"])
        self.assertGreaterEqual(rem_data.get("sent_count", 0), 1)

        # 4. Delete group exam
        del_res = self.client.delete(
            f"/api/groups/{self.public_group_id}/exams/{exam_id}?user_id={self.user1_id}",
            headers=self.auth_headers_1
        )
        self.assertEqual(del_res.status_code, 200)
        self.assertTrue(del_res.get_json()["success"])


if __name__ == "__main__":
    unittest.main()
