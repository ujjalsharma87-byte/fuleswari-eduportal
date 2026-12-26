"""Tests for Fuleswari EduPortal Google Antigravity SDK Assistant integration."""

import json
import os
import shutil
import sys
import tempfile
import unittest

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import app
import database as dbm
import db_health
import eduportal_agent
import erp
from tests.test_ux_phase7 import invoke_http


class AssistantAgentSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="edu_agent_")
        cls.test_db = os.path.join(cls.tmpdir, "test_agent.db")
        cls.orig_db_path = dbm.DB_PATH
        cls.orig_bkp_dir = db_health.BACKUP_DIR
        cls.orig_vault_dir = getattr(erp, "VAULT_DIR", None)

        if os.path.exists(cls.orig_db_path):
            shutil.copy2(cls.orig_db_path, cls.test_db)
        dbm.DB_PATH = cls.test_db
        db_health.BACKUP_DIR = os.path.join(cls.tmpdir, "backups")
        if cls.orig_vault_dir is not None:
            erp.VAULT_DIR = os.path.join(cls.tmpdir, "vault")

        if not os.path.exists(cls.test_db):
            dbm.init_db(reset=True, seed_demo=True)

        with dbm.connect() as conn:
            db_health.ensure_migrations(conn)
            erp.ensure_portals_schema(conn)
            app.ensure_timings_schema(conn)
            app.sync_timings(conn)
            p_hash = dbm.hash_password("AgentTest@123")
            conn.execute(
                "INSERT OR IGNORE INTO users (username, password_hash, role, full_name, active) "
                "VALUES ('_agent_prin', ?, 'principal', 'Agent Test Principal', 1)",
                (dbm.hash_password("AgentPrin@123"),),
            )
            conn.execute(
                "INSERT OR IGNORE INTO users (username, password_hash, role, full_name, active) "
                "VALUES ('_agent_stu', ?, 'student', 'Agent Test Student', 1)",
                (p_hash,),
            )
            conn.commit()

    @classmethod
    def tearDownClass(cls):
        dbm.DB_PATH = cls.orig_db_path
        db_health.BACKUP_DIR = cls.orig_bkp_dir
        if cls.orig_vault_dir is not None:
            erp.VAULT_DIR = cls.orig_vault_dir
        shutil.rmtree(cls.tmpdir, ignore_errors=True)

    def _login(self, username: str, password: str, role: str) -> str:
        code, hdrs, _ = invoke_http(
            "POST",
            "/api/login",
            {"username": username, "password": password, "role": role},
            {"X-Requested-With": "fetch"},
        )
        self.assertEqual(code, 200, f"Login failed for {username}: {code}")
        cookie = hdrs.get("Set-Cookie", "")
        self.assertIn("sid=", cookie)
        return cookie.split(";")[0]

    def test_01_status_endpoint_and_unauthenticated_guard(self):
        code, _, _ = invoke_http("GET", "/api/erp/assistant/status")
        self.assertEqual(code, 401)

        cookie = self._login("_agent_prin", "AgentPrin@123", "principal")
        code, _, body = invoke_http(
            "GET",
            "/api/erp/assistant/status",
            headers={"Cookie": cookie, "X-Requested-With": "fetch"},
        )
        self.assertEqual(code, 200)
        data = json.loads(body)
        self.assertEqual(data["role"], "principal")
        self.assertIn("get_school_overview", data["available_tools"])
        self.assertIn("get_timetable_analytics_and_workload", data["available_tools"])
        self.assertIn("get_attendance_and_pm_poshan_summary", data["available_tools"])
        self.assertTrue(data["setup_guide_url"].startswith("https://"))

    def test_02_student_role_restricted_tools_and_read_only_snapshot(self):
        cookie = self._login("_agent_stu", "AgentTest@123", "student")
        code, _, body = invoke_http(
            "GET",
            "/api/erp/assistant/status",
            headers={"Cookie": cookie, "X-Requested-With": "fetch"},
        )
        self.assertEqual(code, 200)
        data = json.loads(body)
        self.assertEqual(data["role"], "student")
        self.assertNotIn("get_timetable_analytics_and_workload", data["available_tools"])
        self.assertNotIn("get_attendance_and_pm_poshan_summary", data["available_tools"])

        # Direct tool invocation stays read-only and blocks privileged endpoints
        tools, _ = eduportal_agent.build_erp_tools(self.test_db, "student")
        self.assertEqual(
            {fn.__name__ for fn in tools},
            {"get_school_overview", "get_recent_school_notices", "get_erp_workflow_help"},
        )

    def test_03_ask_endpoint_validates_input_returns_live_snapshot_and_audits(self):
        cookie = self._login("_agent_prin", "AgentPrin@123", "principal")
        code, _, _ = invoke_http(
            "POST",
            "/api/erp/assistant/ask",
            {"question": ""},
            {"Cookie": cookie, "X-Requested-With": "fetch"},
        )
        self.assertEqual(code, 400)

        code, _, body = invoke_http(
            "POST",
            "/api/erp/assistant/ask",
            {"question": "Give me a quick overview of timetable and attendance today."},
            {"Cookie": cookie, "X-Requested-With": "fetch"},
        )
        self.assertEqual(code, 200)
        res = json.loads(body)
        self.assertTrue(res["ok"])
        self.assertIn("Live ERP Snapshot", res["reply"])
        self.assertIn("get_school_overview", res["tools_used"])

        with dbm.connect() as conn:
            row = conn.execute(
                "SELECT action, entity_type FROM erp_audit_logs WHERE action='ASSISTANT_QUERY' ORDER BY id DESC LIMIT 1"
            ).fetchone()
            self.assertIsNotNone(row)
            self.assertEqual(row["entity_type"], "assistant")

    def test_04_static_csp_remains_clean(self):
        with dbm.connect() as conn:
            rep = erp.get_deployment_readiness_report(conn)
        self.assertEqual(rep["csp_audit"]["violations"], [])
        self.assertTrue(rep["production_ready"])


if __name__ == "__main__":
    unittest.main()
