"""Automated Verification Suite for Security Phase 2: Sessions, Throttling, Trusted Proxy, Password Policy & TOTP MFA."""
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


def invoke_http(
    method: str,
    path: str,
    body_dict: dict | None = None,
    headers: dict | None = None,
    remote_ip: str = "127.0.0.1",
) -> tuple[int, dict, bytes]:
    hdrs = dict(headers or {})
    body_bytes = json.dumps(body_dict).encode("utf-8") if body_dict is not None else b""
    if body_dict is not None:
        hdrs.setdefault("Content-Type", "application/json")
        hdrs["Content-Length"] = str(len(body_bytes))
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost", "User-Agent: SecPhase2TestAgent/1.0"]
    for k, v in hdrs.items():
        lines.append(f"{k}: {v}")
    raw_req = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body_bytes

    sock = _InMemorySocket(raw_req)
    app.Handler(sock, (remote_ip, 55022), _DummyServer())
    raw_resp = sock._wfile.getvalue()
    head_part, _, payload = raw_resp.partition(b"\r\n\r\n")
    status_line, _, header_block = head_part.decode("iso-8859-1").partition("\r\n")
    status_code = int(status_line.split(" ")[1])
    parsed_headers = dict(email.message_from_string(header_block).items())
    return status_code, parsed_headers, payload


class SecurityPhase2AuthHardeningSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="sec_p2_")
        cls.test_db = os.path.join(cls.tmpdir, "test_sec2.db")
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
            app.ensure_timings_schema(conn)
            app.sync_timings(conn)
            conn.execute("UPDATE erp_documents SET is_deleted=1")

            cls.tch_id = conn.execute(
                "INSERT INTO teachers (name, department) VALUES ('Sec2 Test Teacher', 'Science')"
            ).lastrowid
            for uname, pw, role, fname, r_tid in (
                ("_sec2_sa", "Sec2Sa@2026", "super_admin", "Sec2 SuperAdmin", None),
                ("_sec2_prin", "Sec2Prin@2026", "principal", "Sec2 Principal", None),
                ("_sec2_off", "Sec2Off@2026", "office", "Sec2 Office", None),
                ("_sec2_tch", "Sec2Tch@2026", "teacher", "Sec2 Test Teacher", cls.tch_id),
            ):
                conn.execute("DELETE FROM users WHERE username=?", (uname,))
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

    def _login(self, username: str, password: str, role: str, totp_code: str = "", remote_ip: str = "127.0.0.1", extra_hdrs: dict | None = None):
        hdrs = {"X-Requested-With": "fetch"}
        if extra_hdrs:
            hdrs.update(extra_hdrs)
        body = {"username": username, "password": password, "role": role}
        if totp_code:
            body["totp_code"] = totp_code
        st, resp_hdrs, raw = invoke_http("POST", "/api/login", body, hdrs, remote_ip=remote_ip)
        cookie = (resp_hdrs.get("Set-Cookie") or "").split(";")[0]
        return st, resp_hdrs, cookie, json.loads(raw)

    def test_01_migration_011_and_password_policy_minimum_8(self):
        with dbm.connect() as conn:
            mig = conn.execute("SELECT 1 FROM schema_migrations WHERE version='011_sec_auth_hardening'").fetchone()
            self.assertIsNotNone(mig)
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            self.assertIn("erp_login_throttles", tables)
            self.assertIn("erp_user_mfa", tables)

        st, _, ck_sa, _ = self._login("_sec2_sa", "Sec2Sa@2026", "super_admin")
        self.assertEqual(st, 200)
        hdrs = {"Cookie": ck_sa, "X-Requested-With": "fetch"}

        # 7-char strong password must be rejected under >= 8 policy (SEC-006)
        st_short, _, raw_short = invoke_http("POST", "/api/users", {
            "username": "_sec2_short_u",
            "full_name": "Short PW User",
            "role": "office",
            "password": "Abc@123",
            "active": True,
        }, hdrs)
        self.assertEqual(st_short, 400)
        self.assertIn("at least 8 characters", json.loads(raw_short)["error"])

        # 8-char strong password succeeds
        st_ok, _, raw_ok = invoke_http("POST", "/api/users", {
            "username": "_sec2_valid8_u",
            "full_name": "Valid 8PW User",
            "role": "office",
            "password": "Abcd@123",
            "active": True,
        }, hdrs)
        self.assertEqual(st_ok, 200, raw_ok)

    def test_02_sec004_password_change_revokes_other_sessions_and_rotates(self):
        st1, _, ck1, _ = self._login("_sec2_off", "Sec2Off@2026", "office")
        st2, _, ck2, _ = self._login("_sec2_off", "Sec2Off@2026", "office")
        self.assertEqual(st1, 200)
        self.assertEqual(st2, 200)
        self.assertNotEqual(ck1, ck2)

        st_chg, chg_hdrs, raw_chg = invoke_http("POST", "/api/me/password", {
            "current": "Sec2Off@2026",
            "new": "Sec2OffNew@2026",
        }, {"Cookie": ck1, "X-Requested-With": "fetch"})
        self.assertEqual(st_chg, 200, raw_chg)
        rotated_ck = (chg_hdrs.get("Set-Cookie") or "").split(";")[0]
        self.assertTrue(rotated_ck.startswith("sid="))
        self.assertNotEqual(rotated_ck, ck1)

        # Previous session 2 and previous cookie 1 are immediately revoked
        self.assertEqual(invoke_http("GET", "/api/me", headers={"Cookie": ck2})[0], 401)
        self.assertEqual(invoke_http("GET", "/api/me", headers={"Cookie": ck1})[0], 401)

        # New rotated session stays valid
        self.assertEqual(invoke_http("GET", "/api/me", headers={"Cookie": rotated_ck})[0], 200)

        with dbm.connect() as conn:
            aud = conn.execute(
                "SELECT action FROM erp_audit_logs WHERE action='PASSWORD_CHANGED' ORDER BY id DESC LIMIT 1"
            ).fetchone()
            self.assertIsNotNone(aud)

    def test_03_sec011_teacher_credential_update_revokes_sessions(self):
        st_t, _, ck_t, _ = self._login("_sec2_tch", "Sec2Tch@2026", "teacher")
        self.assertEqual(st_t, 200)
        self.assertEqual(invoke_http("GET", "/api/me", headers={"Cookie": ck_t})[0], 200)

        _, _, ck_sa, _ = self._login("_sec2_sa", "Sec2Sa@2026", "super_admin")
        st_u, _, raw_u = invoke_http("PUT", f"/api/teachers/{self.tch_id}", {
            "name": "Sec2 Test Teacher",
            "username": "_sec2_tch",
            "password": "Sec2TchNew@2026",
        }, {"Cookie": ck_sa, "X-Requested-With": "fetch"})
        self.assertEqual(st_u, 200, raw_u)

        # Teacher's old session must now be invalid (401) and audit logged
        self.assertEqual(invoke_http("GET", "/api/me", headers={"Cookie": ck_t})[0], 401)
        st_new, _, _, _ = self._login("_sec2_tch", "Sec2TchNew@2026", "teacher")
        self.assertEqual(st_new, 200)

    def test_04_sec005_persistent_account_throttle_trusted_proxy_and_generic_role_error(self):
        # Untrusted peer spoofing X-Forwarded-Proto must NOT trigger HSTS or ; Secure cookie
        st_spoof, hdrs_spoof, _, _ = self._login(
            "_sec2_prin", "Sec2Prin@2026", "principal",
            remote_ip="203.0.113.9",
            extra_hdrs={"X-Forwarded-Proto": "https", "X-Forwarded-For": "1.2.3.4"},
        )
        self.assertEqual(st_spoof, 200)
        self.assertIsNone(hdrs_spoof.get("Strict-Transport-Security"))
        self.assertNotIn("; Secure", hdrs_spoof.get("Set-Cookie", ""))

        # Trusted proxy (127.0.0.1) DOES trigger HSTS and ; Secure cookie
        st_tr, hdrs_tr, _, _ = self._login(
            "_sec2_prin", "Sec2Prin@2026", "principal",
            remote_ip="127.0.0.1",
            extra_hdrs={"X-Forwarded-Proto": "https"},
        )
        self.assertEqual(st_tr, 200)
        self.assertIn("max-age=", hdrs_tr.get("Strict-Transport-Security", ""))
        self.assertIn("; Secure", hdrs_tr.get("Set-Cookie", ""))

        # Wrong role selection must NOT disclose the actual user role
        st_role, _, _, data_role = self._login("_sec2_prin", "Sec2Prin@2026", "office")
        self.assertEqual(st_role, 403)
        self.assertNotIn("Principal", data_role["error"])

        # Per-account progressive throttling on User A does NOT lock out User B on same IP
        for _ in range(5):
            st_f, _, _, _ = self._login("_sec2_valid8_u", "Wrong@Pass1", "office", remote_ip="198.51.100.10")
            self.assertEqual(st_f, 401)

        st_429, _, _, data_429 = self._login("_sec2_valid8_u", "Abcd@123", "office", remote_ip="198.51.100.10")
        self.assertEqual(st_429, 429)
        self.assertGreater(data_429.get("retry_after", 0), 0)

        # User B from same client IP can still sign in cleanly
        st_b, _, _, _ = self._login("_sec2_prin", "Sec2Prin@2026", "principal", remote_ip="198.51.100.10")
        self.assertEqual(st_b, 200)

    def test_05_sec006_privileged_totp_mfa_lifecycle_replay_and_recovery(self):
        _, _, ck_sa, _ = self._login("_sec2_sa", "Sec2Sa@2026", "super_admin")
        hdrs = {"Cookie": ck_sa, "X-Requested-With": "fetch"}

        # Begin enrollment
        st_s, _, raw_s = invoke_http("POST", "/api/erp/security/mfa/setup", {}, hdrs)
        self.assertEqual(st_s, 200, raw_s)
        secret = json.loads(raw_s)["secret"]

        # Confirm enrollment with current TOTP
        code1 = erp.totp_code(secret)
        st_v, _, raw_v = invoke_http("POST", "/api/erp/security/mfa/verify", {"code": code1}, hdrs)
        self.assertEqual(st_v, 200, raw_v)
        rec_codes = json.loads(raw_v)["recovery_codes"]
        self.assertEqual(len(rec_codes), 6)

        # Office role cannot access ADMIN MFA setup
        _, _, ck_off, _ = self._login("_sec2_off", "Sec2OffNew@2026", "office")
        self.assertEqual(
            invoke_http("POST", "/api/erp/security/mfa/setup", {}, {"Cookie": ck_off, "X-Requested-With": "fetch"})[0],
            403,
        )

        # Password-only login now prompts for 2FA (mfa_required: True)
        st_mfa, _, _, d_mfa = self._login("_sec2_sa", "Sec2Sa@2026", "super_admin")
        self.assertEqual(st_mfa, 401)
        self.assertTrue(d_mfa.get("mfa_required"))

        # Replaying the exact same enrollment step code fails (anti-replay)
        st_rep, _, _, _ = self._login("_sec2_sa", "Sec2Sa@2026", "super_admin", totp_code=code1)
        self.assertEqual(st_rep, 401)

        # Single-use recovery code logs in cleanly, and cannot be reused
        st_rc1, _, ck_sa2, _ = self._login("_sec2_sa", "Sec2Sa@2026", "super_admin", totp_code=rec_codes[0])
        self.assertEqual(st_rc1, 200)
        st_rc_dup, _, _, _ = self._login("_sec2_sa", "Sec2Sa@2026", "super_admin", totp_code=rec_codes[0])
        self.assertEqual(st_rc_dup, 401)

        # Disable MFA requires current password & leaves other sessions revoked
        st_dis_bad, _, _ = invoke_http(
            "POST", "/api/erp/security/mfa/disable", {"current_password": "Wrong!"},
            {"Cookie": ck_sa2, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_dis_bad, 400)

        st_dis_ok, _, _ = invoke_http(
            "POST", "/api/erp/security/mfa/disable", {"current_password": "Sec2Sa@2026"},
            {"Cookie": ck_sa2, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_dis_ok, 200)
        self.assertEqual(invoke_http("GET", "/api/me", headers={"Cookie": ck_sa})[0], 401)

        # Normal password-only login works again
        self.assertEqual(self._login("_sec2_sa", "Sec2Sa@2026", "super_admin")[0], 200)

    def test_06_mfa_ui_csp_and_readiness_audit(self):
        app_js = invoke_http("GET", "/js/app.js")[2].decode("utf-8")
        sec_js = invoke_http("GET", "/js/erp_foundation.js")[2].decode("utf-8")
        self.assertIn("mfa_required", app_js)
        self.assertIn("/api/erp/security/mfa/setup", sec_js)
        for txt in (app_js, sec_js):
            for bad in ("onclick=", "onload=", "onerror=", "eval(", "javascript:"):
                self.assertNotIn(bad, txt)

        _, _, ck_sa, _ = self._login("_sec2_sa", "Sec2Sa@2026", "super_admin")
        st, _, raw = invoke_http("GET", "/api/erp/qa/readiness", headers={"Cookie": ck_sa})
        self.assertEqual(st, 200)
        qa = json.loads(raw)
        self.assertTrue(qa["production_ready"])
        self.assertEqual(qa["csp_audit"]["violations"], [])


if __name__ == "__main__":
    unittest.main()
