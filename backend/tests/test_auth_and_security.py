"""
Automated Security, Authentication, IDOR, and Rate Limiting Tests.
"""
import sys
import os
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import app
from middleware.auth import generate_auth_token, verify_auth_token
from middleware.rate_limiter import reset_rate_limiter
from config import Config


class TestAuthAndSecurity(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        reset_rate_limiter()

    def test_01_token_generation_and_tampering(self):
        token = generate_auth_token(1, "student@example.com")
        self.assertIsInstance(token, str)
        self.assertTrue(len(token) > 20)

        # Valid verification
        payload, err = verify_auth_token(token)
        self.assertIsNone(err)
        self.assertEqual(payload["user_id"], 1)
        self.assertEqual(payload["email"], "student@example.com")

        # Tampered token
        tampered = token[:-4] + "abcd"
        t_payload, t_err = verify_auth_token(tampered)
        self.assertIsNone(t_payload)
        self.assertIn("Invalid token", t_err)

    def test_02_register_validations(self):
        # Missing fields
        r1 = self.client.post("/api/register", json={})
        self.assertEqual(r1.status_code, 400)

        # Invalid email format
        r2 = self.client.post("/api/register", json={
            "name": "Test User",
            "email": "not-an-email",
            "password": "Password123"
        })
        self.assertEqual(r2.status_code, 400)
        self.assertIn("valid email", r2.get_json()["message"].lower())

        # Weak password (< 6 chars)
        r3 = self.client.post("/api/register", json={
            "name": "Test User",
            "email": "valid@example.com",
            "password": "123"
        })
        self.assertEqual(r3.status_code, 400)
        self.assertIn("at least 6", r3.get_json()["message"].lower())

    def test_03_login_validations_and_security(self):
        # Missing credentials
        r1 = self.client.post("/api/login", json={})
        self.assertEqual(r1.status_code, 400)

        # Wrong credentials
        r2 = self.client.post("/api/login", json={
            "email": "nonexistent_9999@example.com",
            "password": "wrongpassword"
        })
        self.assertEqual(r2.status_code, 401)
        self.assertEqual(r2.get_json()["message"], "Invalid email or password")

    def test_04_idor_prevention_with_token(self):
        # User 1 has a valid token
        user1_token = generate_auth_token(1, "user1@example.com")

        # User 1 tries to access User 2's resources
        headers = {"Authorization": f"Bearer {user1_token}"}
        resp = self.client.get("/api/study-plan-history/2", headers=headers)

        # Should be blocked with 403 Forbidden due to IDOR check
        self.assertEqual(resp.status_code, 403)
        self.assertIn("Access denied", resp.get_json()["message"])

        # User 1 accessing User 1's resources succeeds
        valid_resp = self.client.get("/api/study-plan-history/1", headers=headers)
        self.assertEqual(valid_resp.status_code, 200)

    def test_05_rate_limiting(self):
        # Temporarily enable rate limiter with a small limit for testing
        reset_rate_limiter()
        old_val = Config.RATE_LIMIT_ENABLED
        Config.RATE_LIMIT_ENABLED = True
        try:
            # Send requests exceeding the 10-per-minute login limit
            statuses = []
            for _ in range(12):
                res = self.client.post("/api/login", json={})
                statuses.append(res.status_code)

            # At least the later requests must be rate-limited (429)
            self.assertIn(429, statuses)
        finally:
            Config.RATE_LIMIT_ENABLED = old_val
            reset_rate_limiter()

    def test_06_security_headers_present(self):
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(resp.headers.get("X-Frame-Options"), "SAMEORIGIN")
        self.assertEqual(resp.headers.get("X-XSS-Protection"), "1; mode=block")
        self.assertIn("X-Request-ID", resp.headers)


if __name__ == "__main__":
    unittest.main()
