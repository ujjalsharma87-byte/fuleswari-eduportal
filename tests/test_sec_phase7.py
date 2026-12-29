"""Automated Verification Suite for Security Phase 7: Final Security Verification & Release Sign-Off Gate."""
import base64
import email
import gc
import glob
import json
import os
import shutil
import sqlite3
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
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost", "User-Agent: SecPhase7TestAgent/1.0"]
    for k, v in hdrs.items():
        lines.append(f"{k}: {v}")
    raw_req = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body_bytes

    sock = _InMemorySocket(raw_req)
    app.Handler(sock, ("127.0.0.1", 55077), _DummyServer())
    raw_resp = sock._wfile.getvalue()
    head_part, _, payload = raw_resp.partition(b"\r\n\r\n")
    status_line, _, header_block = head_part.decode("iso-8859-1").partition("\r\n")
    status_code = int(status_line.split(" ")[1])
    parsed_headers = dict(email.message_from_string(header_block).items())
    return status_code, parsed_headers, payload


class SecurityPhase7ReleaseGateSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="sec_p7_")
        cls.test_db = os.path.join(cls.tmpdir, "test_sec7.db")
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
            erp.ensure_auth_security_schema(conn)
            erp.ensure_portals_schema(conn)
            app.ensure_timings_schema(conn)
            app.sync_timings(conn)
            conn.execute("UPDATE erp_documents SET is_deleted=1")

            cls.sp1 = conn.execute(
                "INSERT INTO erp_student_profiles (student_uid, full_name, status) VALUES ('SEC7-STU-1', 'Sec7 Student', 'ACTIVE')"
            ).lastrowid

            for uname, pw, role, fname in (
                ("_sec7_prin", "Sec7Prin@2026", "principal", "Sec7 Principal"),
                ("_sec7_acad", "Sec7Acad@2026", "academic", "Sec7 Academic"),
                ("_sec7_off", "Sec7Off@2026", "office", "Sec7 Office"),
            ):
                conn.execute("DELETE FROM users WHERE username=?", (uname,))
                conn.execute(
                    "INSERT INTO users (username, password_hash, role, full_name, active, wing) VALUES (?, ?, ?, ?, 1, 'all')",
                    (uname, dbm.hash_password(pw), role, fname),
                )
            conn.commit()

    @classmethod
    def tearDownClass(cls):
        dbm.DB_PATH = cls.orig_db_path
        db_health.BACKUP_DIR = cls.orig_bkp_dir
        gc.collect()
        shutil.rmtree(cls.tmpdir, ignore_errors=True)

    def _login(self, username: str, password: str, role: str) -> str:
        st, hdrs, raw = invoke_http(
            "POST", "/api/login",
            {"username": username, "password": password, "role": role},
            {"X-Requested-With": "fetch"},
        )
        self.assertEqual(st, 200, raw)
        return (hdrs.get("Set-Cookie") or "").split(";")[0]

    def test_01_all_security_migrations_and_immutable_controls_active(self):
        ck_prin = self._login("_sec7_prin", "Sec7Prin@2026", "principal")
        st, _, raw = invoke_http("GET", "/api/erp/qa/readiness", headers={"Cookie": ck_prin})
        self.assertEqual(st, 200, raw)
        rep = json.loads(raw)

        self.assertTrue(rep["production_ready"], rep)
        self.assertEqual(rep["database"]["integrity_check"], "ok")
        self.assertEqual(rep["database"]["foreign_key_violations"], 0)
        self.assertEqual(rep["database"]["missing_required_migrations"], [])
        self.assertEqual(rep["rbac"]["roles_count"], 10)
        self.assertTrue(rep["security_controls"]["audit_immutability_triggers"])
        self.assertEqual(rep["csp_audit"]["violations"], [])
        self.assertIn("retention_policy", rep["backups"])

        with dbm.connect() as conn:
            applied = {r[0] for r in conn.execute("SELECT version FROM schema_migrations").fetchall()}
            for ver in ("011_sec_auth_hardening", "012_sec_rbac_enforcement", "013_sec_audit_immutability"):
                self.assertIn(ver, applied)

    def test_02_route_auth_whitelist_and_csrf_enforcement_across_all_routes(self):
        self.assertGreaterEqual(len(app.ROUTES), 260)
        public_routes = {(m, rx.pattern) for m, rx, _fn, roles, _perm in app.ROUTES if roles is None}
        expected_public = {
            ("POST", "^/api/login$"),
            ("POST", "^/api/register$"),
            ("GET", "^/api/registration/shiksha/status$"),
            ("POST", "^/api/registration/shiksha/lookup$"),
            ("POST", "^/api/registration/submit$"),
            ("POST", "^/api/registration/status$"),
            ("POST", "^/api/registration/correct$"),
            ("POST", "^/api/logout$"),
            ("POST", "^/api/password-reset/request$"),
            ("POST", "^/api/password-reset/verify$"),
            ("POST", "^/api/password-reset/confirm$"),
            ("GET", "^/api/settings/school$"),
            ("GET", "^/api/erp/i18n$"),
            ("GET", "^/api/health$"),
            ("GET", "^/api/legal/centre$"),
            ("GET", "^/api/legal/policy/([a-z0-9-]+)$"),
            ("POST", "^/api/legal/cookie-preferences$"),
            ("POST", "^/api/legal/grievance$"),
        }
        self.assertEqual(public_routes, expected_public)

        ck_prin = self._login("_sec7_prin", "Sec7Prin@2026", "principal")
        st_csrf, _, _ = invoke_http("POST", "/api/erp/backups/bundles", {"label": "no_csrf"}, {"Cookie": ck_prin})
        self.assertEqual(st_csrf, 403)

        # Verify timetable engines remain untouched and operational
        self.assertEqual(invoke_http("GET", "/api/timetable/validate", headers={"Cookie": ck_prin})[0], 200)
        self.assertEqual(invoke_http("GET", "/api/v2/overview", headers={"Cookie": ck_prin})[0], 200)

    def test_03_static_assets_csp_headers_and_zero_inline_handlers(self):
        static_dir = os.path.join(ROOT_DIR, "static")
        scan_files = [os.path.join(static_dir, "index.html")] + sorted(glob.glob(os.path.join(static_dir, "js", "*.js")))
        for fp in scan_files:
            with open(fp, encoding="utf-8") as f:
                txt = f.read()
            for pat in ("onclick=", "onload=", "onerror=", "eval(", "javascript:"):
                self.assertNotIn(pat, txt, f"Forbidden CSP pattern {pat} found in {fp}")
            self.assertNotIn("fonts.googleapis.com", txt)
            self.assertNotIn("fonts.gstatic.com", txt)
            if fp.endswith(".js"):
                for lineno, line in enumerate(txt.splitlines(), 1):
                    if "toast(" in line:
                        self.assertNotIn("<", line, f"Unexpected HTML in toast() at {fp}:{lineno}")
                        self.assertNotIn("esc(", line, f"Unexpected esc() in toast() at {fp}:{lineno}")

        for ep in ("/", "/api/health"):
            st, hdrs, _ = invoke_http("GET", ep)
            self.assertEqual(st, 200)
            csp = hdrs.get("Content-Security-Policy") or ""
            self.assertIn("script-src 'self'", csp)
            self.assertIn("object-src 'none'", csp)
            self.assertEqual(hdrs.get("X-Content-Type-Options"), "nosniff")
            self.assertEqual(hdrs.get("X-Frame-Options"), "DENY")
            self.assertEqual(hdrs.get("Referrer-Policy"), "same-origin")
            self.assertIn("camera=()", hdrs.get("Permissions-Policy") or "")

    def test_04_end_to_end_security_smoke_sec001_to_sec015(self):
        self.assertEqual(invoke_http("POST", "/api/register", {"username": "x"}, {"X-Requested-With": "fetch"})[0], 403)

        st_h, _, raw_h = invoke_http("GET", "/api/health")
        self.assertEqual(st_h, 200)
        self.assertEqual(set(json.loads(raw_h).keys()), {"status", "service", "database"})

        ck_acad = self._login("_sec7_acad", "Sec7Acad@2026", "academic")
        ck_off = self._login("_sec7_off", "Sec7Off@2026", "office")
        ck_prin = self._login("_sec7_prin", "Sec7Prin@2026", "principal")

        self.assertEqual(
            invoke_http("POST", "/api/database/clean", {"confirm_phrase": "CLEAN"}, {"Cookie": ck_acad, "X-Requested-With": "fetch"})[0],
            403,
        )
        self.assertEqual(
            invoke_http(
                "POST", f"/api/erp/students/{self.sp1}/documents",
                {"filename": "bad.pdf", "doc_type": "other", "content_base64": base64.b64encode(b"<html>bad</html>").decode("ascii")},
                {"Cookie": ck_off, "X-Requested-With": "fetch"},
            )[0],
            400,
        )
        st_br, _, raw_br = invoke_http("GET", "/api/erp/exams/class9-bridge", headers={"Cookie": ck_prin})
        self.assertEqual(st_br, 200)
        self.assertFalse(json.loads(raw_br)["sibling_probe_enabled"])

        with dbm.connect() as conn:
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute("DELETE FROM erp_audit_logs")

        enc = erp.encrypt_bytes(b"sec7-release-check", "ReleaseGateKey#2026")
        self.assertTrue(enc.startswith(b"FGEB1"))
        self.assertEqual(erp.decrypt_bytes(enc, "ReleaseGateKey#2026"), b"sec7-release-check")


if __name__ == "__main__":
    unittest.main(verbosity=2)
