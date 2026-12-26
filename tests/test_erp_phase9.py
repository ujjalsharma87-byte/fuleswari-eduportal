"""Automated verification suite for Phase 9: Security QA, Full DB+Vault Disaster Recovery (ERP-014/015) & Deployment Readiness."""
import email
import gc
import hashlib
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
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost", "User-Agent: Phase9QAAgent/1.0"]
    for k, v in hdrs.items():
        lines.append(f"{k}: {v}")
    raw_req = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body_bytes

    sock = _InMemorySocket(raw_req)
    app.Handler(sock, ("127.0.0.1", 55009), _DummyServer())
    raw_resp = sock._wfile.getvalue()
    head_part, _, payload = raw_resp.partition(b"\r\n\r\n")
    status_line, _, header_block = head_part.decode("iso-8859-1").partition("\r\n")
    status_code = int(status_line.split(" ")[1])
    parsed_headers = dict(email.message_from_string(header_block).items())
    return status_code, parsed_headers, payload


class ErpPhase9QaDeploymentSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="erp_p9_")
        cls.test_db = os.path.join(cls.tmpdir, "test_qa.db")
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

            # Seed clean vault & DB state inside tmpdir (drop inherited vault doc rows that live only in production vault)
            conn.execute("UPDATE erp_documents SET is_deleted=1")
            os.makedirs(os.path.join(erp.foundation.vault_dir(), "qa"), exist_ok=True)
            vfile = os.path.join(erp.foundation.vault_dir(), "qa", "sample_doc.txt")
            sample_bytes = b"Fuleswari EduPortal Vault Recovery Payload"
            with open(vfile, "wb") as f:
                f.write(sample_bytes)
            sha = hashlib.sha256(sample_bytes).hexdigest()

            for uname, pw, role, fname in (
                ("_p9_prin", "Prin@2026", "principal", "P9 Principal"),
                ("_p9_aud", "Audit@2026", "auditor", "P9 Auditor"),
                ("_p9_pm", "Pm@2026", "pm_poshan", "P9 PM POSHAN"),
                ("_p9_lib", "Lib@2026", "librarian", "P9 Librarian"),
                ("_p9_stu", "Stu@2026", "student", "P9 Student"),
            ):
                conn.execute("DELETE FROM users WHERE username=?", (uname,))
                conn.execute(
                    "INSERT INTO users (username, password_hash, role, full_name, teacher_id, active, wing) VALUES (?, ?, ?, ?, NULL, 1, 'all')",
                    (uname, dbm.hash_password(pw), role, fname),
                )
            prin_id = conn.execute("SELECT id FROM users WHERE username='_p9_prin'").fetchone()[0]
            conn.execute(
                """INSERT INTO erp_documents (module_code, entity_type, entity_id, original_name, stored_rel_path, mime_type, size_bytes, sha256, uploaded_by)
                   VALUES ('qa', 'qa_check', '1', 'sample_doc.txt', ?, 'text/plain', ?, ?, ?)""",
                (os.path.join("qa", "sample_doc.txt"), len(sample_bytes), sha, prin_id),
            )
            conn.commit()
            cls.vfile_path = vfile
            cls.vfile_bytes = sample_bytes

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

    def test_01_public_health_endpoint_and_security_headers(self):
        st, hdrs, raw = invoke_http("GET", "/api/health")
        self.assertEqual(st, 200)
        data = json.loads(raw)
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["database"], "ok")
        self.assertEqual(hdrs.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(hdrs.get("X-Frame-Options"), "DENY")
        self.assertEqual(hdrs.get("Referrer-Policy"), "same-origin")
        self.assertIn("camera=()", hdrs.get("Permissions-Policy", ""))
        self.assertIn("script-src 'self'", hdrs.get("Content-Security-Policy", ""))

        # Proxy HTTPS header enables HSTS
        st2, hdrs2, _ = invoke_http("GET", "/api/health", headers={"X-Forwarded-Proto": "https"})
        self.assertEqual(st2, 200)
        self.assertIn("max-age=", hdrs2.get("Strict-Transport-Security", ""))

    def test_02_erp014_full_recovery_bundle_db_and_vault_documents(self):
        prin_cookie = self._login("_p9_prin", "Prin@2026", "principal")
        hdrs = {"Cookie": prin_cookie, "X-Requested-With": "fetch"}

        # Set a marker school setting, then snapshot full DB + Vault bundle
        with dbm.connect() as conn:
            conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('qa_marker', 'ORIGINAL_STATE')")
            conn.commit()

        st, _, raw = invoke_http("POST", "/api/erp/backups/bundles", {"label": "qa_dr_test"}, hdrs)
        self.assertEqual(st, 200, raw)
        bndl = json.loads(raw)["bundle"]
        self.assertGreaterEqual(bndl["vault_file_count"], 1)

        st, _, raw = invoke_http("POST", "/api/erp/backups/bundles/verify", {"filename": bndl["filename"]}, hdrs)
        self.assertEqual(st, 200, raw)
        ver = json.loads(raw)
        self.assertTrue(ver["valid"])
        self.assertTrue(ver["db_sha256_match"])
        self.assertGreaterEqual(ver["vault_files_verified"], 1)

        # Simulate disaster: corrupt setting + delete vault file from disk
        with dbm.connect() as conn:
            conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('qa_marker', 'CORRUPTED_STATE')")
            conn.commit()
        os.remove(self.vfile_path)
        self.assertFalse(os.path.exists(self.vfile_path))

        # Guard: confirm_restore required
        st_bad, _, _ = invoke_http("POST", "/api/erp/backups/bundles/restore", {
            "filename": bndl["filename"],
            "reason": "Disaster test",
        }, hdrs)
        self.assertEqual(st_bad, 400)

        # Restore full DB + Vault bundle
        st, _, raw = invoke_http("POST", "/api/erp/backups/bundles/restore", {
            "filename": bndl["filename"],
            "confirm_restore": True,
            "reason": "Phase 9 ERP-014 disaster recovery drill",
        }, hdrs)
        self.assertEqual(st, 200, raw)
        rst = json.loads(raw)
        self.assertEqual(rst["post_integrity"], "ok")
        self.assertEqual(rst["post_fk_violations"], 0)
        self.assertGreaterEqual(rst["vault_files_restored"], 1)

        # Verify both DB record and disk vault file recovered identically
        with dbm.connect() as conn:
            val = conn.execute("SELECT value FROM settings WHERE key='qa_marker'").fetchone()[0]
            self.assertEqual(val, "ORIGINAL_STATE")
        self.assertTrue(os.path.isfile(self.vfile_path))
        with open(self.vfile_path, "rb") as f:
            self.assertEqual(f.read(), self.vfile_bytes)

    def test_03_deployment_readiness_audit_and_all_10_migrations(self):
        prin_cookie = self._login("_p9_prin", "Prin@2026", "principal")
        st, _, raw = invoke_http("GET", "/api/erp/qa/readiness", headers={"Cookie": prin_cookie})
        self.assertEqual(st, 200, raw)
        qa = json.loads(raw)
        self.assertTrue(qa["production_ready"], qa)
        self.assertEqual(qa["database"]["integrity_check"], "ok")
        self.assertEqual(qa["database"]["foreign_key_violations"], 0)
        self.assertEqual(qa["database"]["missing_required_migrations"], [])
        self.assertEqual(qa["rbac"]["roles_count"], 10)
        self.assertEqual(qa["csp_audit"]["violations"], [])
        self.assertEqual(qa["vault_audit"]["missing_or_corrupt"], [])

    def test_04_global_static_csp_and_no_inline_handlers_audit(self):
        st, _, js_raw = invoke_http("GET", "/js/erp_foundation.js")
        self.assertEqual(st, 200)
        js_txt = js_raw.decode("utf-8")
        self.assertIn("renderQaReadinessTab", js_txt)
        self.assertIn("/api/erp/qa/readiness", js_txt)
        for bad in ("onclick=", "onload=", "onerror=", "eval("):
            self.assertNotIn(bad, js_txt)

    def test_05_erp015_cross_role_matrix_and_unauth_audit_trail(self):
        pm_cookie = self._login("_p9_pm", "Pm@2026", "pm_poshan")
        lib_cookie = self._login("_p9_lib", "Lib@2026", "librarian")
        stu_cookie = self._login("_p9_stu", "Stu@2026", "student")

        with dbm.connect() as conn:
            before_denied = conn.execute("SELECT COUNT(*) FROM erp_audit_logs WHERE status='DENIED'").fetchone()[0]

        self.assertEqual(invoke_http("GET", "/api/erp/qa/readiness", headers={"Cookie": pm_cookie})[0], 403)
        self.assertEqual(invoke_http("GET", "/api/erp/backups/bundles", headers={"Cookie": lib_cookie})[0], 403)
        self.assertEqual(invoke_http("GET", "/api/erp/audit-logs", headers={"Cookie": stu_cookie})[0], 403)

        with dbm.connect() as conn:
            after_denied = conn.execute("SELECT COUNT(*) FROM erp_audit_logs WHERE status='DENIED'").fetchone()[0]
            self.assertGreaterEqual(after_denied, before_denied + 3)

    def test_06_roadmap_all_phases_complete_and_auditor_readonly(self):
        aud_cookie = self._login("_p9_aud", "Audit@2026", "auditor")
        st, _, raw = invoke_http("GET", "/api/erp/roadmap-status", headers={"Cookie": aud_cookie})
        self.assertEqual(st, 200)
        data = json.loads(raw)
        self.assertEqual(data["current_phase"], 9)
        self.assertTrue(all(p["status"] == "DONE" for p in data["phases"]))

        self.assertEqual(invoke_http("GET", "/api/erp/qa/readiness", headers={"Cookie": aud_cookie})[0], 200)
        self.assertEqual(invoke_http("GET", "/api/erp/backups/bundles", headers={"Cookie": aud_cookie})[0], 200)
        self.assertEqual(
            invoke_http("POST", "/api/erp/backups/bundles", {"label": "blocked"}, {"Cookie": aud_cookie, "X-Requested-With": "fetch"})[0],
            403,
        )

    def test_07_deployment_runbook_exists_and_complete(self):
        rb_path = os.path.join(ROOT_DIR, "DEPLOYMENT_RUNBOOK.md")
        self.assertTrue(os.path.isfile(rb_path))
        with open(rb_path, "r", encoding="utf-8") as f:
            txt = f.read()
        for key in ("/api/health", "ERP-014", "TT_DB", "unittest"):
            self.assertIn(key, txt)


if __name__ == "__main__":
    unittest.main()
