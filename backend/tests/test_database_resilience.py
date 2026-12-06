"""
Automated tests for database connection pooling, auto-reconnect, and transaction rollback.
"""
import sys
import os
import unittest
import threading

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from database.connection import get_cursor, get_db_connection, get_pool_status


class TestDatabaseResilience(unittest.TestCase):
    def test_01_pool_status(self):
        # Trigger pool initialization
        conn = get_db_connection()
        conn.close()

        status = get_pool_status()
        self.assertTrue(status.get("initialized"))
        self.assertEqual(status.get("status"), "healthy")

    def test_02_transaction_auto_rollback(self):
        """Verify that an exception inside get_cursor automatically rolls back changes."""
        test_email = "rollback_test_user@example.com"

        # Ensure user does not exist
        with get_cursor(commit=True) as (cursor, conn):
            cursor.execute("DELETE FROM users WHERE email = %s", (test_email,))

        # Attempt insert followed by an intentional error inside the context manager
        try:
            with get_cursor(commit=True) as (cursor, conn):
                cursor.execute(
                    "INSERT INTO users (name, email, password) VALUES (%s, %s, %s)",
                    ("Rollback User", test_email, "hash123")
                )
                # Intentional error to trigger rollback
                raise RuntimeError("Simulated transaction failure")
        except RuntimeError:
            pass

        # Verify that the record was rolled back and is NOT present in the database
        with get_cursor(dictionary=True) as (cursor, conn):
            cursor.execute("SELECT id FROM users WHERE email = %s", (test_email,))
            user = cursor.fetchone()
            self.assertIsNone(user, "Transaction rollback failed: record still exists in database!")

    def test_03_concurrent_pool_usage(self):
        """Verify that multiple concurrent threads safely acquire and return connections."""
        num_threads = 10
        errors = []

        def worker():
            try:
                with get_cursor(dictionary=True) as (cursor, conn):
                    cursor.execute("SELECT 1 AS alive")
                    res = cursor.fetchone()
                    if not res or res.get("alive") != 1:
                        errors.append("Invalid query result")
            except Exception as e:
                errors.append(str(e))

        threads = [threading.Thread(target=worker) for _ in range(num_threads)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertEqual(len(errors), 0, f"Concurrent pool errors encountered: {errors}")


if __name__ == "__main__":
    unittest.main()
