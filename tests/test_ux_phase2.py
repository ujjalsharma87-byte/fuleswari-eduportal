"""Automated verification suite for UX Phase 2: P0 Modal/Toast/CSS Fixes & Institutional Design System."""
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
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost", "User-Agent: UxPhase2TestAgent/1.0"]
    for k, v in hdrs.items():
        lines.append(f"{k}: {v}")
    raw_req = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body_bytes

    sock = _InMemorySocket(raw_req)
    app.Handler(sock, ("127.0.0.1", 55010), _DummyServer())
    raw_resp = sock._wfile.getvalue()
    head_part, _, payload = raw_resp.partition(b"\r\n\r\n")
    status_line, _, header_block = head_part.decode("iso-8859-1").partition("\r\n")
    status_code = int(status_line.split(" ")[1])
    parsed_headers = dict(email.message_from_string(header_block).items())
    return status_code, parsed_headers, payload


class UxPhase2DesignContractSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="ux_p2_")
        cls.test_db = os.path.join(cls.tmpdir, "test_ux2.db")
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
            conn.execute("DELETE FROM users WHERE username='_ux2_prin'")
            conn.execute(
                "INSERT INTO users (username, password_hash, role, full_name, teacher_id, active, wing) VALUES ('_ux2_prin', ?, 'principal', 'UX2 Principal', NULL, 1, 'all')",
                (dbm.hash_password("Prin@2026"),),
            )
            conn.commit()

    @classmethod
    def tearDownClass(cls):
        dbm.DB_PATH = cls.orig_db_path
        db_health.BACKUP_DIR = cls.orig_bkp_dir
        gc.collect()
        shutil.rmtree(cls.tmpdir, ignore_errors=True)

    def test_01_design_system_tokens_and_component_classes(self):
        st, _, raw = invoke_http("GET", "/css/style.css")
        self.assertEqual(st, 200)
        css = raw.decode("utf-8")
        for tok in (
            "#12336B",
            "#2563EB",
            "#16A34A",
            "#F5F7FB",
            ".input",
            ".erp-empty",
            ".erp-loading",
            ".erp-alert",
            ".erp-kpi-grid",
            ".erp-pager",
            ".badge-ok",
            ".badge-warn",
            ":focus-visible",
        ):
            self.assertIn(tok, css, f"Missing CSS token/class: {tok}")

    def test_02_modal_accessibility_and_portal_bridge_exports(self):
        st, _, raw = invoke_http("GET", "/js/app.js")
        self.assertEqual(st, 200)
        js = raw.decode("utf-8")
        for sym in (
            'role="dialog"',
            'aria-modal="true"',
            'aria-labelledby="',
            "previousFocus",
            "closeModal",
            "renderEmpty",
            "renderLoading",
            "renderAlert",
            "renderPager",
        ):
            self.assertIn(sym, js, f"Missing PortalBridge/a11y symbol: {sym}")
        self.assertIn("· Fuleswari EduPortal", js)
        self.assertNotIn("· Timetable Manager", js)

    def test_03_zero_broken_modal_or_toast_contracts_in_erp_modules(self):
        for path in ("/js/erp_admin_ops.js", "/js/erp_gunotsav_comm.js", "/js/erp_portals.js"):
            st, _, raw = invoke_http("GET", path)
            self.assertEqual(st, 200)
            txt = raw.decode("utf-8")
            self.assertNotIn("modal(null)", txt, f"modal(null) found in {path}")
            self.assertNotIn(", 'ok')", txt, f"legacy ok toast found in {path}")
            self.assertNotIn(", 'err')", txt, f"legacy err toast found in {path}")
            self.assertIsNone(re.search(r"\bmodal\(\s*['\"`]", txt), f"positional modal found in {path}")
            self.assertIsNotNone(re.search(r"\bmodal\(\s*\{\s*title:", txt), f"expected canonical modal({{ title: ... }}) in {path}")
            for bad in ("onclick=", "onload=", "onerror=", "eval(", "javascript:"):
                self.assertNotIn(bad, txt, f"CSP violation {bad} in {path}")

    def test_04_readiness_audit_stays_production_ready(self):
        st, hdrs, _ = invoke_http(
            "POST", "/api/login",
            {"username": "_ux2_prin", "password": "Prin@2026", "role": "principal"},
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
