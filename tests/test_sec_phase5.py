"""Automated Verification Suite for Security Phase 5: Audit Immutability, Hygiene & Incident SOP."""
import email
import gc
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
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost", "User-Agent: SecPhase5TestAgent/1.0"]
    for k, v in hdrs.items():
        lines.append(f"{k}: {v}")
    raw_req = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body_bytes

    sock = _InMemorySocket(raw_req)
    app.Handler(sock, ("127.0.0.1", 55055), _DummyServer())
    raw_resp = sock._wfile.getvalue()
    head_part, _, payload = raw_resp.partition(b"\r\n\r\n")
    status_line, _, header_block = head_part.decode("iso-8859-1").partition("\r\n")
    status_code = int(status_line.split(" ")[1])
    parsed_headers = dict(email.message_from_string(header_block).items())
    return status_code, parsed_headers, payload


class SecurityPhase5AuditImmutabilitySuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="sec_p5_")
        cls.test_db = os.path.join(cls.tmpdir, "test_sec5.db")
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

            for uname, pw, role, fname in (
                ("_sec5_prin", "Sec5Prin@2026", "principal", "Sec5 Principal"),
                ("_sec5_aud", "Sec5Aud@2026", "auditor", "Sec5 Auditor"),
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

    def test_01_sec012_audit_and_login_logs_immutable_against_update_and_delete(self):
        with dbm.connect() as conn:
            mig = conn.execute("SELECT 1 FROM schema_migrations WHERE version='013_sec_audit_immutability'").fetchone()
            self.assertIsNotNone(mig)

            uid = conn.execute(
                "INSERT INTO users (username, password_hash, role, full_name, active, wing) VALUES ('_sec5_tmp', ?, 'office', 'Temp User', 1, 'all')",
                (dbm.hash_password("TempUser@2026"),),
            ).lastrowid
            tmp_user = dict(conn.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone())
            erp.log_audit(
                conn, user=tmp_user, module_code="security", action="SEC5_TEST",
                entity_type="test", entity_id="1", summary="Immutable log entry", ip="127.0.0.1",
            )
            aud_id = conn.execute("SELECT id FROM erp_audit_logs WHERE action='SEC5_TEST' ORDER BY id DESC LIMIT 1").fetchone()[0]
            erp.log_login_event(
                conn, user_id=uid, username="_sec5_tmp", role="office",
                event_type="LOGIN_SUCCESS", ip="127.0.0.1", user_agent="Sec5Test", detail="Initial login",
            )
            log_id = conn.execute("SELECT id FROM erp_login_history WHERE username='_sec5_tmp' ORDER BY id DESC LIMIT 1").fetchone()[0]
            conn.commit()

            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute("UPDATE erp_audit_logs SET summary='tampered' WHERE id=?", (aud_id,))
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute("DELETE FROM erp_audit_logs WHERE id=?", (aud_id,))
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute("UPDATE erp_login_history SET detail='tampered' WHERE id=?", (log_id,))
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute("DELETE FROM erp_login_history WHERE id=?", (log_id,))

            # Deleting the user still preserves logs with ON DELETE SET NULL
            conn.execute("DELETE FROM users WHERE id=?", (uid,))
            conn.commit()
            aud_row = conn.execute("SELECT actor_user_id, summary FROM erp_audit_logs WHERE id=?", (aud_id,)).fetchone()
            log_row = conn.execute("SELECT user_id, detail FROM erp_login_history WHERE id=?", (log_id,)).fetchone()
            self.assertIsNone(aud_row["actor_user_id"])
            self.assertEqual(aud_row["summary"], "Immutable log entry")
            self.assertIsNone(log_row["user_id"])
            self.assertEqual(log_row["detail"], "Initial login")

    def test_02_sec014_sibling_probe_disabled_by_default_and_env_gated(self):
        ck_aud = self._login("_sec5_aud", "Sec5Aud@2026", "auditor")
        orig = os.environ.pop("ERP_ALLOW_SIBLING_PROBE", None)
        try:
            st, _, raw = invoke_http("GET", "/api/erp/exams/class9-bridge", headers={"Cookie": ck_aud})
            self.assertEqual(st, 200, raw)
            body = json.loads(raw)
            self.assertFalse(body["sibling_probe_enabled"])
            self.assertFalse(body["vidyaledger_sibling_detected"])

            os.environ["ERP_ALLOW_SIBLING_PROBE"] = "1"
            st2, _, raw2 = invoke_http("GET", "/api/erp/exams/class9-bridge", headers={"Cookie": ck_aud})
            self.assertEqual(st2, 200, raw2)
            body2 = json.loads(raw2)
            self.assertTrue(body2["sibling_probe_enabled"])
        finally:
            if orig is None:
                os.environ.pop("ERP_ALLOW_SIBLING_PROBE", None)
            else:
                os.environ["ERP_ALLOW_SIBLING_PROBE"] = orig

    def test_03_sec014_gitignore_requirements_and_incident_response_runbook(self):
        gitignore_p = os.path.join(ROOT_DIR, ".gitignore")
        req_p = os.path.join(ROOT_DIR, "requirements.txt")
        runbook_p = os.path.join(ROOT_DIR, "DEPLOYMENT_RUNBOOK.md")
        self.assertTrue(os.path.isfile(gitignore_p))
        self.assertTrue(os.path.isfile(req_p))
        self.assertTrue(os.path.isfile(runbook_p))

        with open(gitignore_p, encoding="utf-8") as f:
            gi = f.read()
        for pat in ("data/", "*.db", ".env", "__pycache__/"):
            self.assertIn(pat, gi)

        with open(runbook_p, encoding="utf-8") as f:
            rb = f.read()
        for tok in ("TRUSTED_PROXIES", "ERP_ALLOW_SIBLING_PROBE", "013_sec_audit_immutability", "Incident Response"):
            self.assertIn(tok, rb)

    def test_04_readiness_reports_audit_immutability_and_production_ready(self):
        ck_prin = self._login("_sec5_prin", "Sec5Prin@2026", "principal")
        st, _, raw = invoke_http("GET", "/api/erp/qa/readiness", headers={"Cookie": ck_prin})
        self.assertEqual(st, 200, raw)
        rep = json.loads(raw)
        self.assertTrue(rep["production_ready"], rep)
        self.assertTrue(rep["security_controls"]["audit_immutability_triggers"])
        self.assertEqual(len(rep["csp_audit"]["violations"]), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
