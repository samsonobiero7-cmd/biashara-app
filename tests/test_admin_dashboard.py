from datetime import datetime, timezone
import unittest
from unittest.mock import MagicMock, patch

from streamlit.testing.v1 import AppTest

import operations


class _DummyCursor:
    def __init__(self, fetchone_results=None, fetchall_results=None):
        self._fetchone_results = list(fetchone_results or [])
        self._fetchall_results = list(fetchall_results or [])
        self.executed = []

    def execute(self, query, params=None):
        self.executed.append((query, params))

    def fetchone(self):
        return self._fetchone_results.pop(0) if self._fetchone_results else None

    def fetchall(self):
        return self._fetchall_results.pop(0) if self._fetchall_results else []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class _DummyTransaction:
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class _DummyConnection:
    def __init__(self, cursor):
        self._cursor = cursor
        self.closed = False

    def cursor(self):
        return self._cursor

    def transaction(self):
        return _DummyTransaction()

    def close(self):
        self.closed = True


class AdminOperationsTests(unittest.TestCase):
    def test_set_user_account_status_blocks_self_suspension(self):
        with self.assertRaises(ValueError):
            operations.admin_set_user_account_status(
                "admin@example.com", "admin@example.com", "suspended"
            )

    def test_set_user_account_status_blocks_support_suspending_super_admin(self):
        cursor = _DummyCursor(
            fetchone_results=[
                {"role": "platform_support"},
                {"role": "super_admin"},
            ]
        )
        conn = _DummyConnection(cursor)
        with patch.object(operations, "get_db_connection", return_value=conn):
            with self.assertRaises(PermissionError):
                operations.admin_set_user_account_status(
                    "support@example.com", "boss@example.com", "suspended"
                )
        self.assertTrue(conn.closed)

    def test_upsert_administrator_requires_super_admin(self):
        cursor = _DummyCursor(fetchone_results=[{"role": "platform_support"}])
        conn = _DummyConnection(cursor)
        with patch.object(operations, "get_db_connection", return_value=conn):
            with self.assertRaises(PermissionError):
                operations.admin_upsert_administrator(
                    "support@example.com", "new@example.com", "platform_analyst"
                )

    def test_upsert_administrator_blocks_self_demotion(self):
        with self.assertRaises(ValueError):
            operations.admin_upsert_administrator(
                "boss@example.com", "boss@example.com", "platform_support", "active"
            )

    def test_update_business_subscription_writes_subscription_and_audit_log(self):
        cursor = _DummyCursor(
            fetchone_results=[
                {"role": "super_admin"},
                {"business_name": "Kiosk Bora", "owner_email": "shop@example.com"},
            ]
        )
        conn = _DummyConnection(cursor)
        with patch.object(operations, "get_db_connection", return_value=conn):
            operations.admin_update_business_subscription(
                "boss@example.com",
                42,
                "standard",
                "active",
                notes="Paid via M-Pesa",
            )
        queries = "\n".join(q for q, _ in cursor.executed)
        self.assertIn("INSERT INTO subscriptions", queries)
        self.assertIn("INSERT INTO admin_activity_logs", queries)
        self.assertTrue(conn.closed)


class AdminDashboardAppTests(unittest.TestCase):
    def _auth_secrets(self):
        return {
            "auth": {
                "redirect_uri": "https://example.com/oauth2callback",
                "cookie_secret": "test-cookie-secret",
                "client_id": "test-client-id",
                "client_secret": "test-client-secret",
                "server_metadata_url": "https://accounts.google.com/.well-known/openid-configuration",
            }
        }

    def test_non_admin_does_not_see_admin_nav_option(self):
        cursor = _DummyCursor(fetchall_results=[[]])
        conn = _DummyConnection(cursor)
        with (
            patch("setup_biashara.create_biashara_database"),
            patch("operations.get_db_connection", return_value=conn),
            patch("operations.record_user_login", return_value={"account_status": "active"}),
            patch("operations.get_admin_role", return_value=None),
            patch("operations.get_user_account_status", return_value="active"),
        ):
            at = AppTest.from_file("../app.py", default_timeout=15)
            at.secrets.update(self._auth_secrets())
            at.user = {
                "is_logged_in": True,
                "email": "owner@example.com",
                "email_verified": True,
                "name": "Amina",
            }
            at.run()

        self.assertFalse(at.exception)
        nav_radio = at.sidebar.radio(key="biashara_page")
        self.assertNotIn("🛡️  Admin dashboard", nav_radio.options)

    def test_suspended_user_sees_block_error_and_stops(self):
        with (
            patch("setup_biashara.create_biashara_database"),
            patch("operations.record_user_login", return_value={"account_status": "suspended"}),
            patch("operations.get_admin_role", return_value=None),
            patch("operations.get_user_account_status", return_value="suspended"),
        ):
            at = AppTest.from_file("../app.py", default_timeout=15)
            at.secrets.update(self._auth_secrets())
            at.user = {
                "is_logged_in": True,
                "email": "blocked@example.com",
                "email_verified": True,
                "name": "Blocked User",
            }
            at.run()

        self.assertFalse(at.exception)
        self.assertTrue(at.error)
        self.assertIn("suspended", at.error[0].value.lower())

    def test_super_admin_can_open_admin_dashboard_and_switch_sections(self):
        now = datetime(2026, 12, 11, 8, 0, tzinfo=timezone.utc)
        summary = {
            "total_users": 3,
            "active_users_7d": 2,
            "suspended_users": 1,
            "total_businesses": 2,
            "suspended_businesses": 0,
            "total_sales_count": 15,
            "total_sales_revenue": 12500.0,
            "daily_sales_14d": [
                {"sale_day": now.date(), "transactions": 5, "revenue": 4500.0}
            ],
        }
        users = [
            {
                "owner_email": "samsonobiero7@gmail.com",
                "display_name": "Samson",
                "account_status": "active",
                "first_login_at": now,
                "last_login_at": now,
                "login_count": 4,
                "last_login_source": "streamlit",
                "business_count": 0,
                "business_names": "",
                "admin_role": "super_admin",
                "admin_status": "active",
            },
            {
                "owner_email": "shop@example.com",
                "display_name": "Wanjiku",
                "account_status": "active",
                "first_login_at": now,
                "last_login_at": now,
                "login_count": 9,
                "last_login_source": "pwa",
                "business_count": 1,
                "business_names": "Wanjiku Mart",
                "admin_role": None,
                "admin_status": None,
            },
        ]
        businesses = [
            {
                "business_id": 10,
                "business_name": "Wanjiku Mart",
                "business_type": "Grocery",
                "owner_email": "shop@example.com",
                "created_at": now,
                "owner_display_name": "Wanjiku",
                "owner_account_status": "active",
                "owner_last_login_at": now,
                "owner_login_count": 9,
                "plan_type": "standard",
                "subscription_status": "active",
                "subscription_end_date": None,
                "products_count": 24,
                "sales_count": 15,
                "total_revenue": 12500.0,
                "last_sale_at": now,
            }
        ]
        admins = [
            {
                "admin_id": 1,
                "owner_email": "samsonobiero7@gmail.com",
                "role": "super_admin",
                "status": "active",
                "created_at": now,
            }
        ]
        logs = [
            {
                "log_id": 1,
                "admin_email": "samsonobiero7@gmail.com",
                "action_type": "update_subscription",
                "affected_entity_type": "business",
                "affected_entity_id": "10",
                "details": {"plan_type": "standard", "status": "active"},
                "created_at": now,
            }
        ]

        cursor = _DummyCursor(fetchall_results=[[], [], [], []])
        conn = _DummyConnection(cursor)
        with (
            patch("setup_biashara.create_biashara_database"),
            patch("operations.get_db_connection", return_value=conn),
            patch("operations.record_user_login", return_value={"account_status": "active"}),
            patch("operations.get_admin_role", return_value="super_admin"),
            patch("operations.get_user_account_status", return_value="active"),
            patch("operations.get_admin_platform_summary", return_value=summary),
            patch("operations.get_admin_users_overview", return_value=users),
            patch("operations.get_admin_businesses_overview", return_value=businesses),
            patch("operations.get_admin_list", return_value=admins),
            patch("operations.get_admin_activity_logs", return_value=logs),
        ):
            at = AppTest.from_file("../app.py", default_timeout=15)
            at.secrets.update(self._auth_secrets())
            at.user = {
                "is_logged_in": True,
                "email": "samsonobiero7@gmail.com",
                "email_verified": True,
                "name": "Samson",
            }
            at.run()
            self.assertFalse(at.exception)

            nav_radio = at.sidebar.radio(key="biashara_page")
            self.assertIn("🛡️  Admin dashboard", nav_radio.options)
            nav_radio.set_value("🛡️  Admin dashboard").run()
            self.assertFalse(at.exception)
            self.assertTrue(len(at.metric) >= 4)
            self.assertEqual(len(at.dataframe[0].value), 2)

            # Switch to businesses section
            at.get_by_key("admin_active_section").set_value("businesses").run()
            self.assertFalse(at.exception)
            self.assertEqual(len(at.dataframe[0].value), 1)

            # Switch to admin team section
            at.get_by_key("admin_active_section").set_value("admins").run()
            self.assertFalse(at.exception)
            self.assertEqual(len(at.dataframe[0].value), 1)

            # Switch to activity logs section
            at.get_by_key("admin_active_section").set_value("logs").run()
            self.assertFalse(at.exception)
            self.assertEqual(len(at.dataframe[0].value), 1)


if __name__ == "__main__":
    unittest.main()
