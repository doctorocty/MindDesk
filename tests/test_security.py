import os
import sys
from pathlib import Path
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ.setdefault("SECRET_KEY", "test-only-secret-key-that-is-long-enough")
os.environ.setdefault("RATELIMIT_STORAGE_URI", "memory://")
os.environ.setdefault("ENVIRONMENT", "test")

import database

# Keep the test suite independent from a live PostgreSQL instance.
with patch.object(database, "initialize_database", return_value=None):
    import app as minddesk


class SecurityTests(unittest.TestCase):
    def setUp(self):
        minddesk.app.config.update(TESTING=True, WTF_CSRF_ENABLED=True)
        self.client = minddesk.app.test_client()

    def test_post_without_csrf_token_is_rejected(self):
        response = self.client.post(
            "/login",
            data={"email": "person@example.com", "password": "WrongPassword1!"}
        )
        self.assertEqual(response.status_code, 400)

    def test_login_form_contains_csrf_token(self):
        response = self.client.get("/login")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'name="csrf_token"', response.data)

    def test_security_headers_are_present(self):
        response = self.client.get("/login")
        self.assertEqual(response.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(response.headers.get("X-Frame-Options"), "DENY")
        self.assertEqual(
            response.headers.get("Referrer-Policy"),
            "strict-origin-when-cross-origin"
        )

    def test_login_uses_generic_failure_message(self):
        minddesk.app.config.update(WTF_CSRF_ENABLED=False)
        with patch.object(minddesk, "get_user_by_email", return_value=None):
            response = self.client.post(
                "/login",
                data={"email": "unknown@example.com", "password": "wrong"}
            )
        self.assertEqual(response.status_code, 302)
        with self.client.session_transaction() as session:
            messages = session.get("_flashes", [])
        self.assertTrue(any("Invalid email or password." in message for _, message in messages))

    def test_logout_requires_post(self):
        response = self.client.get("/logout")
        self.assertEqual(response.status_code, 405)


if __name__ == "__main__":
    unittest.main()
