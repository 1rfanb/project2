"""
Comprehensive regression test suite for all endpoints in Intelligent Exam Planner.
Verifies status codes, headers, and payload structures.
"""
import sys
import os
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import app
from middleware.auth import generate_auth_token


class TestAllEndpointsRegression(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.token = generate_auth_token(1, "testuser1@example.com")
        self.headers = {"Authorization": f"Bearer {self.token}"}
        self.other_headers = {"Authorization": f"Bearer {generate_auth_token(2, 'testuser2@example.com')}"}

    def test_01_health_and_root(self):
        # GET / (Serves index.html frontend landing page)
        r1 = self.client.get("/")
        self.assertEqual(r1.status_code, 200)
        self.assertIn("Intelligent Exam Planner", r1.get_data(as_text=True))
        self.assertEqual(r1.headers.get("X-Content-Type-Options"), "nosniff")

        # GET /api/health
        r2 = self.client.get("/api/health")
        self.assertEqual(r2.status_code, 200)
        d2 = r2.get_json()
        self.assertEqual(d2.get("status"), "ok")
        self.assertEqual(d2.get("api"), "running")
        self.assertEqual(d2.get("database"), "connected")
        self.assertIn("pool", d2)
        self.assertIn("upload_storage", d2)

    def test_02_auth_endpoints(self):
        # POST /api/register (validation)
        r1 = self.client.post("/api/register", json={})
        self.assertEqual(r1.status_code, 400)

        # POST /api/login (validation)
        r2 = self.client.post("/api/login", json={})
        self.assertEqual(r2.status_code, 400)

    def test_03_subjects_endpoints(self):
        # Unauthenticated must return 401
        self.assertEqual(self.client.get("/api/subjects/1").status_code, 401)
        # Wrong user must return 403
        self.assertEqual(self.client.get("/api/subjects/1", headers=self.other_headers).status_code, 403)

        # POST /api/subjects
        r1 = self.client.post("/api/subjects", json={}, headers=self.headers)
        self.assertEqual(r1.status_code, 400)

        # GET /api/subjects/<user_id>
        r2 = self.client.get("/api/subjects/1", headers=self.headers)
        self.assertEqual(r2.status_code, 200)
        self.assertIn("subjects", r2.get_json())

        # PUT /api/subjects/<subject_id>/semester
        r3 = self.client.put("/api/subjects/999999/semester", json={}, headers=self.headers)
        self.assertEqual(r3.status_code, 400)

    def test_04_topics_endpoints(self):
        # Unauthenticated must return 401
        self.assertEqual(self.client.get("/api/topics/1").status_code, 401)

        # POST /api/topics
        r1 = self.client.post("/api/topics", json={}, headers=self.headers)
        self.assertEqual(r1.status_code, 400)

        # GET /api/topics/<subject_id> (200 if user 1 owns subject 1, 403/404 otherwise)
        r2 = self.client.get("/api/topics/1", headers=self.headers)
        self.assertIn(r2.status_code, [200, 403, 404])

        # PUT /api/topics/<id>/status
        r3 = self.client.put("/api/topics/999999/status", json={}, headers=self.headers)
        self.assertEqual(r3.status_code, 400)

        # PUT /api/topics/<id>/unit
        r4 = self.client.put("/api/topics/999999/unit", json={}, headers=self.headers)
        self.assertEqual(r4.status_code, 400)

        # PUT /api/topics/<id>/confidence
        r5 = self.client.put("/api/topics/999999/confidence", json={}, headers=self.headers)
        self.assertEqual(r5.status_code, 400)

    def test_05_exams_endpoints(self):
        # Unauthenticated must return 401
        self.assertEqual(self.client.get("/api/exams/1").status_code, 401)

        # POST /api/exams
        r1 = self.client.post("/api/exams", json={}, headers=self.headers)
        self.assertEqual(r1.status_code, 400)

        # GET /api/exams/<user_id>
        r2 = self.client.get("/api/exams/1", headers=self.headers)
        self.assertEqual(r2.status_code, 200)
        self.assertIn("exams", r2.get_json())

    def test_06_planner_endpoints(self):
        # Unauthenticated planner routes must return 401
        self.assertEqual(self.client.get("/api/study-priority/1").status_code, 401)
        # Wrong user must return 403
        self.assertEqual(self.client.get("/api/study-priority/1", headers=self.other_headers).status_code, 403)

        # GET /api/study-priority/<id>
        r1 = self.client.get("/api/study-priority/1", headers=self.headers)
        self.assertEqual(r1.status_code, 200)
        self.assertIn("subjects", r1.get_json())

        # GET /api/calculate_study_priority/<id>
        r2 = self.client.get("/api/calculate_study_priority/1", headers=self.headers)
        self.assertEqual(r2.status_code, 200)
        self.assertIn("study_priorities", r2.get_json())

        # GET /api/study-progress/<id>
        r3 = self.client.get("/api/study-progress/1", headers=self.headers)
        self.assertEqual(r3.status_code, 200)
        self.assertIn("study_progress", r3.get_json())

        # GET /api/daily-study-plan/<id>
        r4 = self.client.get("/api/daily-study-plan/1", headers=self.headers)
        self.assertEqual(r4.status_code, 200)
        self.assertIn("daily_study_plan", r4.get_json())

        # POST /api/daily-study-plan/custom
        r5 = self.client.post("/api/daily-study-plan/custom", json=None, headers=self.headers)
        self.assertEqual(r5.status_code, 400)

        # GET /api/study-recommendations/<id>
        r6 = self.client.get("/api/study-recommendations/1", headers=self.headers)
        self.assertEqual(r6.status_code, 200)
        self.assertIn("recommendations", r6.get_json())

        # POST /api/daily-study-plan/combined
        r7 = self.client.post("/api/daily-study-plan/combined", json=None, headers=self.headers)
        self.assertEqual(r7.status_code, 400)

        # GET /api/topic-recommendations/<user_id>/<subject_id>
        r8 = self.client.get("/api/topic-recommendations/1/1", headers=self.headers)
        self.assertIn(r8.status_code, [200, 404])

        # GET /api/next-topic/<user_id>/<subject_id>
        r9 = self.client.get("/api/next-topic/1/1", headers=self.headers)
        self.assertIn(r9.status_code, [200, 404])

    def test_07_semesters_endpoints(self):
        self.assertEqual(self.client.get("/api/semesters/1").status_code, 401)
        self.assertEqual(self.client.get("/api/semesters/1", headers=self.other_headers).status_code, 403)

        # POST /api/semesters
        r1 = self.client.post("/api/semesters", json={}, headers=self.headers)
        self.assertEqual(r1.status_code, 400)

        # GET /api/semesters/<id>
        r2 = self.client.get("/api/semesters/1", headers=self.headers)
        self.assertEqual(r2.status_code, 200)
        self.assertIn("semesters", r2.get_json())

        # GET /api/semester-overview/<user_id>/<semester_id>
        r3 = self.client.get("/api/semester-overview/1/999999", headers=self.headers)
        self.assertEqual(r3.status_code, 404)

        # POST /api/semester-study-plan/auto
        r4 = self.client.post("/api/semester-study-plan/auto", json=None, headers=self.headers)
        self.assertEqual(r4.status_code, 400)

    def test_08_hierarchy_endpoints(self):
        self.assertEqual(self.client.get("/api/modules/1").status_code, 401)

        # POST /api/modules
        r1 = self.client.post("/api/modules", json={}, headers=self.headers)
        self.assertEqual(r1.status_code, 400)

        # GET /api/modules/<id>
        r2 = self.client.get("/api/modules/1", headers=self.headers)
        self.assertIn(r2.status_code, [200, 403, 404])

        # POST /api/units
        r3 = self.client.post("/api/units", json={}, headers=self.headers)
        self.assertEqual(r3.status_code, 400)

        # GET /api/units/<id>
        r4 = self.client.get("/api/units/1", headers=self.headers)
        self.assertIn(r4.status_code, [200, 403, 404])

        # GET /api/units/<id>/topics
        r5 = self.client.get("/api/units/1/topics", headers=self.headers)
        self.assertIn(r5.status_code, [200, 403, 404])

    def test_09_history_endpoints_and_pagination(self):
        self.assertEqual(self.client.get("/api/study-plan-history/1").status_code, 401)

        # Regular (unpaginated)
        r1 = self.client.get("/api/study-plan-history/1", headers=self.headers)
        self.assertEqual(r1.status_code, 200)
        self.assertIn("history", r1.get_json())
        self.assertNotIn("page", r1.get_json())

        # Paginated (?page=1&limit=5)
        r2 = self.client.get("/api/study-plan-history/1?page=1&limit=5", headers=self.headers)
        self.assertEqual(r2.status_code, 200)
        d2 = r2.get_json()
        self.assertIn("history", d2)
        self.assertEqual(d2.get("page"), 1)
        self.assertEqual(d2.get("limit"), 5)
        self.assertIn("total_pages", d2)

        # Details
        r3 = self.client.get("/api/study-plan-history/details/999999?user_id=1", headers=self.headers)
        self.assertEqual(r3.status_code, 404)

    def test_10_documents_and_pyq_endpoints(self):
        self.assertEqual(self.client.get("/api/documents/1/1").status_code, 401)

        # Upload validation (no file)
        r1 = self.client.post("/api/documents/upload", data={"user_id": 1, "subject_id": 1}, headers=self.headers)
        self.assertEqual(r1.status_code, 400)

        # Listing
        r2 = self.client.get("/api/documents/1/1", headers=self.headers)
        self.assertEqual(r2.status_code, 200)
        self.assertIn("documents", r2.get_json())

        # PYQ analysis
        r3 = self.client.get("/api/pyq/analysis/1/1", headers=self.headers)
        self.assertEqual(r3.status_code, 200)
        d3 = r3.get_json()
        self.assertIn("total_questions", d3)
        self.assertIn("study_recommendations", d3)

        # Answer generation validation
        r4 = self.client.post("/api/pyq/answer", json={}, headers=self.headers)
        self.assertEqual(r4.status_code, 400)


if __name__ == "__main__":
    unittest.main()
