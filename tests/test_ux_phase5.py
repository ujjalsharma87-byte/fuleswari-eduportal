"""Automated verification suite for UX Phase 5: Non-Breaking Timetable Workspace & Hub UX."""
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
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost", "User-Agent: UxPhase5TestAgent/1.0"]
    for k, v in hdrs.items():
        lines.append(f"{k}: {v}")
    raw_req = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body_bytes

    sock = _InMemorySocket(raw_req)
    app.Handler(sock, ("127.0.0.1", 55015), _DummyServer())
    raw_resp = sock._wfile.getvalue()
    head_part, _, payload = raw_resp.partition(b"\r\n\r\n")
    status_line, _, header_block = head_part.decode("iso-8859-1").partition("\r\n")
    status_code = int(status_line.split(" ")[1])
    parsed_headers = dict(email.message_from_string(header_block).items())
    return status_code, parsed_headers, payload


class UxPhase5TimetableSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="ux_p5_")
        cls.test_db = os.path.join(cls.tmpdir, "test_ux5.db")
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
            conn.execute("DELETE FROM users WHERE username='_ux5_prin'")
            conn.execute(
                "INSERT INTO users (username, password_hash, role, full_name, teacher_id, active, wing) VALUES ('_ux5_prin', ?, 'principal', 'UX5 Principal', NULL, 1, 'all')",
                (dbm.hash_password("Prin@2026"),),
            )
            conn.commit()

    @classmethod
    def tearDownClass(cls):
        dbm.DB_PATH = cls.orig_db_path
        db_health.BACKUP_DIR = cls.orig_bkp_dir
        gc.collect()
        shutil.rmtree(cls.tmpdir, ignore_errors=True)

    def _login_principal(self) -> str:
        st, hdrs, _ = invoke_http(
            "POST", "/api/login",
            {"username": "_ux5_prin", "password": "Prin@2026", "role": "principal"},
            {"X-Requested-With": "fetch"},
        )
        self.assertEqual(st, 200)
        return (hdrs.get("Set-Cookie") or "").split(";")[0]

    def test_01_css_timetable_ux_classes(self):
        st, _, css_raw = invoke_http("GET", "/css/style.css")
        self.assertEqual(st, 200)
        css = css_raw.decode("utf-8")
        for cls in (
            ".tt-sticky-bar",
            ".tt-mode-manual",
            ".tt-mode-auto",
            ".tt-mode-switch",
            ".tt-op-cards",
            ".tt-context-bar",
            ".tt-legend-bar",
            ".tt-pill-err",
            ".tt-pill-lock",
            ".tt-cell-conflict",
            ".tt-validation-panel",
        ):
            self.assertIn(cls, css)

    def test_02_main_timetable_workspace_ux_and_csp(self):
        st, _, js_raw = invoke_http("GET", "/js/app.js")
        self.assertEqual(st, 200)
        app_js = js_raw.decode("utf-8")
        for sym in (
            "explainValidationIssue",
            "buildSlotOverlays",
            "tt-sticky-bar",
            "tt-mode-manual",
            "tt-mode-auto",
            "Fill Empty Slots Only",
            "Optimise Existing (Keep Locks)",
            "Generate Fresh (Respect Locks)",
            "Preview Before Publishing",
            "Version History & Timetable Restore",
            "tt-plain-validation",
            "CLASH",
            "LOCKED",
            "CT-P1",
            "tt-sub-filter",
        ):
            self.assertIn(sym, app_js, f"Missing {sym} in static/js/app.js")
        for bad in ("onclick=", "onload=", "onerror=", "eval(", "javascript:"):
            self.assertNotIn(bad, app_js)

    def test_03_erp_timetable_hub_ux_and_csp(self):
        st, _, js_raw = invoke_http("GET", "/js/erp_timetable.js")
        self.assertEqual(st, 200)
        hub_js = js_raw.decode("utf-8")
        for sym in (
            "tt-op-cards",
            "Fill Empty Slots Only",
            "Optimise Existing (Keep Locks)",
            "Generate Fresh",
            "Impact Preview",
            "ett-open-workspace",
            "ett-unsched-search",
            "confirmBox",
            "paginateRows",
            "renderPager",
        ):
            self.assertIn(sym, hub_js, f"Missing {sym} in static/js/erp_timetable.js")
        for bad in ("onclick=", "onload=", "onerror=", "eval(", "javascript:"):
            self.assertNotIn(bad, hub_js)

    def test_04_timetable_engines_exports_and_qa_readiness_non_breaking(self):
        cookie = self._login_principal()
        for path in (
            "/api/timetable/validate",
            "/api/v2/overview",
            "/api/erp/timetable/health-bridge",
        ):
            st, _, raw = invoke_http("GET", path, headers={"Cookie": cookie})
            self.assertEqual(st, 200, f"GET {path} failed with {st}")
            self.assertTrue(json.loads(raw))

        st_x, _, xlsx_bytes = invoke_http("GET", "/api/export/all", headers={"Cookie": cookie})
        self.assertEqual(st_x, 200)
        self.assertGreater(len(xlsx_bytes), 500)

        st_p, _, pdf_bytes = invoke_http("GET", "/api/export/pdf/all", headers={"Cookie": cookie})
        self.assertEqual(st_p, 200)
        self.assertTrue(pdf_bytes.startswith(b"%PDF"))

        st_qa, _, qa_raw = invoke_http("GET", "/api/erp/qa/readiness", headers={"Cookie": cookie})
        self.assertEqual(st_qa, 200)
        qa = json.loads(qa_raw)
        self.assertTrue(qa["production_ready"])
        self.assertEqual(qa["csp_audit"]["violations"], [])


if __name__ == "__main__":
    unittest.main()
