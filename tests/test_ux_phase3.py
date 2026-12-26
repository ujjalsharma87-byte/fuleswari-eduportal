"""Automated verification suite for UX Phase 3: Collapsible Navigation & 6 Role-Specific Dashboards."""
import email
import gc
import json
import os
import shutil
import sys
import tempfile
import unittest
from io import BytesIO

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import app
import database as dbm
import db_health
import erp


class _InMemorySocket:
    def __init__(self, raw_request: bytes):
        self._rfile = BytesIO(raw_request)
        self._wfile = BytesIO()

    def makefile(self, mode: str, *args, **kwargs):
        return self._rfile if "r" in mode else self._wfile

    def sendall(self, data: bytes):
        self._wfile.write(data)

    def close(self):
        pass


class _DummyServer:
    server_name = "localhost"
    server_port = 8000


def invoke_http(method: str, path: str, body_dict: dict | None = None, headers: dict | None = None) -> tuple[int, dict, bytes]:
    hdrs = dict(headers or {})
    body_bytes = json.dumps(body_dict).encode("utf-8") if body_dict is not None else b""
    if body_dict is not None:
        hdrs.setdefault("Content-Type", "application/json")
        hdrs["Content-Length"] = str(len(body_bytes))
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost", "User-Agent: UxPhase3TestAgent/1.0"]
    for k, v in hdrs.items():
        lines.append(f"{k}: {v}")
    raw_req = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body_bytes

    sock = _InMemorySocket(raw_req)
    app.Handler(sock, ("127.0.0.1", 55011), _DummyServer())
    raw_resp = sock._wfile.getvalue()
    head_part, _, payload = raw_resp.partition(b"\r\n\r\n")
    status_line, _, header_block = head_part.decode("iso-8859-1").partition("\r\n")
    status_code = int(status_line.split(" ")[1])
    parsed_headers = dict(email.message_from_string(header_block).items())
    return status_code, parsed_headers, payload


class UxPhase3RoleDashboardsSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="ux_p3_")
        cls.test_db = os.path.join(cls.tmpdir, "test_ux3.db")
        cls.orig_db_path = dbm.DB_PATH
        cls.orig_bkp_dir = db_health.BACKUP_DIR

        if os.path.exists(cls.orig_db_path):
            shutil.copy2(cls.orig_db_path, cls.test_db)
        dbm.DB_PATH = cls.test_db
        db_health.BACKUP_DIR = os.path.join(cls.tmpdir, "backups")

        if not os.path.exists(cls.test_db):
            dbm.init_db(reset=True, seed_demo=True)

        with dbm.connect() as conn:
            db_health.ensure_migrations(conn)
            erp.ensure_portals_schema(conn)
            app.ensure_timings_schema(conn)
            app.sync_timings(conn)
            conn.execute("UPDATE erp_documents SET is_deleted=1")

            tid = conn.execute("SELECT id FROM teachers ORDER BY id LIMIT 1").fetchone()[0]
            for uname, pw, role, fname, r_tid in (
                ("_ux3_sa", "Sa@2026", "super_admin", "UX3 SuperAdmin", None),
                ("_ux3_prin", "Prin@2026", "principal", "UX3 Principal", None),
                ("_ux3_off", "Off@2026", "office", "UX3 Office", None),
                ("_ux3_acad", "Acad@2026", "academic", "UX3 Academic", None),
                ("_ux3_tch", "Tch@2026", "teacher", "UX3 Teacher", tid),
                ("_ux3_stu", "Stu@2026", "student", "UX3 Student", None),
                ("_ux3_par", "Par@2026", "parent", "UX3 Parent", None),
            ):
                conn.execute("DELETE FROM users WHERE username=? OR (teacher_id IS NOT NULL AND teacher_id=?)", (uname, r_tid))
                conn.execute(
                    "INSERT INTO users (username, password_hash, role, full_name, teacher_id, active, wing) VALUES (?, ?, ?, ?, ?, 1, 'all')",
                    (uname, dbm.hash_password(pw), role, fname, r_tid),
                )
            conn.commit()

    @classmethod
    def tearDownClass(cls):
        dbm.DB_PATH = cls.orig_db_path
        db_health.BACKUP_DIR = cls.orig_bkp_dir
        gc.collect()
        shutil.rmtree(cls.tmpdir, ignore_errors=True)

    def _login(self, username: str, password: str, role: str) -> str:
        st, hdrs, body = invoke_http(
            "POST", "/api/login",
            {"username": username, "password": password, "role": role},
            {"X-Requested-With": "fetch"},
        )
        self.assertEqual(st, 200, f"Login failed for {username}: {body!r}")
        return (hdrs.get("Set-Cookie") or "").split(";")[0]

    def test_01_dashboard_summary_role_scoping_and_rbac(self):
        sa = self._login("_ux3_sa", "Sa@2026", "super_admin")
        prin = self._login("_ux3_prin", "Prin@2026", "principal")
        off = self._login("_ux3_off", "Off@2026", "office")
        acad = self._login("_ux3_acad", "Acad@2026", "academic")

        st_sa, _, raw_sa = invoke_http("GET", "/api/erp/dashboard/summary", headers={"Cookie": sa})
        self.assertEqual(st_sa, 200, raw_sa)
        d_sa = json.loads(raw_sa)
        for k in ("system", "finance", "pm_poshan", "office", "gunotsav", "attendance", "exams"):
            self.assertIn(k, d_sa)

        st_pr, _, raw_pr = invoke_http("GET", "/api/erp/dashboard/summary", headers={"Cookie": prin})
        self.assertEqual(st_pr, 200)
        d_pr = json.loads(raw_pr)
        self.assertIn("pm_poshan", d_pr)
        self.assertIn("pending_leaves", d_pr)

        st_of, _, raw_of = invoke_http("GET", "/api/erp/dashboard/summary", headers={"Cookie": off})
        self.assertEqual(st_of, 200)
        d_of = json.loads(raw_of)
        self.assertIn("finance", d_of)
        self.assertIn("office", d_of)
        self.assertIn("portal_links", d_of)
        self.assertNotIn("system", d_of)
        self.assertNotIn("pm_poshan", d_of)

        st_ac, _, raw_ac = invoke_http("GET", "/api/erp/dashboard/summary", headers={"Cookie": acad})
        self.assertEqual(st_ac, 200)
        d_ac = json.loads(raw_ac)
        self.assertIn("exams", d_ac)
        self.assertIn("gunotsav", d_ac)
        self.assertNotIn("finance", d_ac)
        self.assertNotIn("system", d_ac)

        # Non-staff portal roles must use their own portal endpoints, 403 on staff summary
        for uname, pw, role in (("_ux3_tch", "Tch@2026", "teacher"), ("_ux3_stu", "Stu@2026", "student"), ("_ux3_par", "Par@2026", "parent")):
            ck = self._login(uname, pw, role)
            self.assertEqual(invoke_http("GET", "/api/erp/dashboard/summary", headers={"Cookie": ck})[0], 403)

    def test_02_role_dashboards_module_and_csp_clean(self):
        st, _, html_raw = invoke_http("GET", "/")
        self.assertEqual(st, 200)
        self.assertIn("/js/erp_dashboards.js", html_raw.decode("utf-8"))

        st_js, _, js_raw = invoke_http("GET", "/js/erp_dashboards.js")
        self.assertEqual(st_js, 200)
        txt = js_raw.decode("utf-8")
        self.assertIn("renderErpRoleDashboard", txt)
        self.assertIn("/api/erp/dashboard/summary", txt)
        for role in ("super_admin", "principal", "office"):
            self.assertIn(role, txt)
        for bad in ("onclick=", "onload=", "onerror=", "eval(", "javascript:"):
            self.assertNotIn(bad, txt)

    def test_03_collapsible_navigation_and_portal_quick_bars(self):
        app_js = invoke_http("GET", "/js/app.js")[2].decode("utf-8")
        for sym in ("sb-group-btn", "aria-expanded", "sb-filter", "renderErpRoleDashboard"):
            self.assertIn(sym, app_js)

        portals_js = invoke_http("GET", "/js/erp_portals.js")[2].decode("utf-8")
        for sym in ("portal-quick-bar", "#/erp-attendance", "#/erp-academics", "#/my-timetable"):
            self.assertIn(sym, portals_js)

    def test_04_readiness_audit_remains_production_ready(self):
        prin = self._login("_ux3_prin", "Prin@2026", "principal")
        st, _, raw = invoke_http("GET", "/api/erp/qa/readiness", headers={"Cookie": prin})
        self.assertEqual(st, 200)
        qa = json.loads(raw)
        self.assertTrue(qa["production_ready"])
        self.assertEqual(qa["csp_audit"]["violations"], [])


if __name__ == "__main__":
    unittest.main()
