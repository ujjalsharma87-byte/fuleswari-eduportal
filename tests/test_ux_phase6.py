"""Automated verification suite for UX Phase 6: Responsive Design & WCAG 2.1 AA Accessibility."""
import email
import gc
import json
import os
import re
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
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost", "User-Agent: UxPhase6TestAgent/1.0"]
    for k, v in hdrs.items():
        lines.append(f"{k}: {v}")
    raw_req = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body_bytes

    sock = _InMemorySocket(raw_req)
    app.Handler(sock, ("127.0.0.1", 55016), _DummyServer())
    raw_resp = sock._wfile.getvalue()
    head_part, _, payload = raw_resp.partition(b"\r\n\r\n")
    status_line, _, header_block = head_part.decode("iso-8859-1").partition("\r\n")
    status_code = int(status_line.split(" ")[1])
    parsed_headers = dict(email.message_from_string(header_block).items())
    return status_code, parsed_headers, payload


class UxPhase6ResponsiveA11ySuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="ux_p6_")
        cls.test_db = os.path.join(cls.tmpdir, "test_ux6.db")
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
            conn.execute("DELETE FROM users WHERE username='_ux6_prin'")
            conn.execute(
                "INSERT INTO users (username, password_hash, role, full_name, teacher_id, active, wing) VALUES ('_ux6_prin', ?, 'principal', 'UX6 Principal', NULL, 1, 'all')",
                (dbm.hash_password("Prin@2026"),),
            )
            conn.commit()

    @classmethod
    def tearDownClass(cls):
        dbm.DB_PATH = cls.orig_db_path
        db_health.BACKUP_DIR = cls.orig_bkp_dir
        gc.collect()
        shutil.rmtree(cls.tmpdir, ignore_errors=True)

    def test_01_index_html_landmarks_skip_link_and_aria(self):
        st, _, raw = invoke_http("GET", "/")
        self.assertEqual(st, 200)
        html = raw.decode("utf-8")
        for sym in (
            'class="skip-link" href="#content"',
            'id="content" tabindex="-1"',
            'id="sidebar" aria-label="Primary navigation"',
            'id="sb-nav" aria-label="Portal modules"',
            'id="menu-btn" aria-label="Toggle navigation menu" aria-expanded="false" aria-controls="sidebar"',
            'id="avatar-btn" aria-haspopup="true" aria-expanded="false" aria-controls="user-dropdown"',
            'id="toasts" role="status" aria-live="polite" aria-atomic="true"',
        ):
            self.assertIn(sym, html, f"Missing landmark/ARIA attribute: {sym}")

    def test_02_css_responsive_overflow_touch_targets_and_focus(self):
        st, _, raw = invoke_http("GET", "/css/style.css")
        self.assertEqual(st, 200)
        css = raw.decode("utf-8")
        for sym in (
            ".skip-link",
            "overflow-x: clip;",
            "@media (max-width: 1024px)",
            "@media (max-width: 768px)",
            "@media (max-width: 640px)",
            "@media (max-width: 420px)",
            "min-height: 44px;",
            "min-height: 42px;",
            ".auth-lamp,\n  .lamp-beam {\n    display: none;\n  }",
            "outline: 2.5px solid var(--action, #2563EB);",
        ):
            self.assertIn(sym, css, f"Missing responsive/focus CSS rule: {sym}")
        self.assertIsNone(
            re.search(r"textarea:focus-visible\s*\{\s*outline:\s*none\s*;", css),
            "outline: none found inside :focus-visible block",
        )

    def test_03_auto_label_binding_aria_sync_and_timetable_kit_fixes(self):
        ui_kit = invoke_http("GET", "/js/erp_ui_kit.js")[2].decode("utf-8")
        app_js = invoke_http("GET", "/js/app.js")[2].decode("utf-8")
        tt_js = invoke_http("GET", "/js/erp_timetable.js")[2].decode("utf-8")

        for sym in ("bindAccessibleLabels", "MutationObserver", "aria-hidden"):
            self.assertIn(sym, ui_kit)
        for sym in ("bindAccessibleLabels(dlg)", "bindAccessibleLabels(page)", "setNavOpen", "setMenuOpen", "aria-expanded"):
            self.assertIn(sym, app_js)
        for sym in ("pg.items", "idPrefix: 'ett-unsched'", 'for="sub-date"', 'for="sub-sec"', 'for="sub-per"', 'for="sub-reason"'):
            self.assertIn(sym, tt_js)
        self.assertNotIn("pg.slice", tt_js)

        for label, txt in (("erp_ui_kit.js", ui_kit), ("app.js", app_js), ("erp_timetable.js", tt_js)):
            for bad in ("onclick=", "onload=", "onerror=", "eval(", "javascript:"):
                self.assertNotIn(bad, txt, f"CSP violation {bad} in {label}")

    def test_04_readiness_audit_stays_production_ready(self):
        st, hdrs, _ = invoke_http(
            "POST", "/api/login",
            {"username": "_ux6_prin", "password": "Prin@2026", "role": "principal"},
            {"X-Requested-With": "fetch"},
        )
        self.assertEqual(st, 200)
        cookie = (hdrs.get("Set-Cookie") or "").split(";")[0]
        st, _, raw = invoke_http("GET", "/api/erp/qa/readiness", headers={"Cookie": cookie})
        self.assertEqual(st, 200)
        qa = json.loads(raw)
        self.assertTrue(qa["production_ready"])
        self.assertEqual(qa["csp_audit"]["violations"], [])


if __name__ == "__main__":
    unittest.main()
