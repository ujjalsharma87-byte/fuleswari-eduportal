"""Automated verification suite for Phase 1: Security Hardening & ERP Foundation."""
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
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost", "User-Agent: Phase1TestAgent/1.0"]
    for k, v in hdrs.items():
        lines.append(f"{k}: {v}")
    raw_req = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body_bytes

    sock = _InMemorySocket(raw_req)
    app.Handler(sock, ("127.0.0.1", 55001), _DummyServer())
    raw_resp = sock._wfile.getvalue()
    head_part, _, payload = raw_resp.partition(b"\r\n\r\n")
    status_line, _, header_block = head_part.decode("iso-8859-1").partition("\r\n")
    status_code = int(status_line.split(" ")[1])
    parsed_headers = dict(email.message_from_string(header_block).items())
    return status_code, parsed_headers, payload


class ErpPhase1SecuritySuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="erp_p1_")
        cls.test_db = os.path.join(cls.tmpdir, "test_erp.db")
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
            erp.ensure_erp_foundation(conn)
            app.ensure_timings_schema(conn)
            app.sync_timings(conn)

            # Seed principal, super_admin, auditor, and office users for tests
            for uname, pw, role, fname in (
                ("_p1_super", "Super@2026", "super_admin", "Test Super Admin"),
                ("_p1_prin", "Prin@2026", "principal", "Test Principal"),
                ("_p1_aud", "Audit@2026", "auditor", "Test Auditor"),
                ("_p1_off", "Office@2026", "office", "Test Office"),
            ):
                conn.execute(
                    """INSERT INTO users (username, password_hash, role, full_name, active, wing)
                       VALUES (?, ?, ?, ?, 1, 'all')
                       ON CONFLICT(username) DO UPDATE SET password_hash=excluded.password_hash, role=excluded.role, active=1""",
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
        st, hdrs, body = invoke_http(
            "POST", "/api/login",
            {"username": username, "password": password, "role": role},
            {"X-Requested-With": "fetch"},
        )
        self.assertEqual(st, 200, f"Login failed for {username}: {body!r}")
        cookie = (hdrs.get("Set-Cookie") or "").split(";")[0]
        self.assertTrue(cookie.startswith("sid="))
        return cookie

    def test_01_migration_003_idempotent_and_10_roles_seeded(self):
        with dbm.connect() as conn:
            erp.ensure_erp_foundation(conn)
            erp.ensure_erp_foundation(conn)  # idempotent second run
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
            migs = {r[0] for r in conn.execute("SELECT version FROM schema_migrations").fetchall()}
            self.assertIn("003_erp_foundation", migs)
            roles = {r[0] for r in conn.execute("SELECT role_code FROM erp_roles").fetchall()}
            self.assertEqual(
                roles,
                {"super_admin", "principal", "academic", "office", "teacher", "pm_poshan", "librarian", "student", "parent", "auditor"},
            )

    def test_02_public_register_disabled_and_logged(self):
        st, _, body = invoke_http(
            "POST", "/api/register",
            {"role": "principal", "full_name": "Attacker", "username": "attacker1", "password": "Password@1"},
            {"X-Requested-With": "fetch"},
        )
        self.assertEqual(st, 403, f"Expected 403 on public register, got {st}: {body!r}")

        with dbm.connect() as conn:
            row = conn.execute(
                "SELECT * FROM erp_audit_logs WHERE action='ACCESS_DENIED' AND entity_id='POST /api/register' ORDER BY id DESC LIMIT 1"
            ).fetchone()
            self.assertIsNotNone(row)
            self.assertEqual(row["status"], "DENIED")

    def test_03_password_reset_no_otp_leak_and_admin_flow(self):
        # Unknown user returns uniform 200 without enumeration or OTP
        st_unk, _, b_unk = invoke_http(
            "POST", "/api/password-reset/request",
            {"identifier": "nonexistent_user_xyz"},
            {"X-Requested-With": "fetch"},
        )
        self.assertEqual(st_unk, 200)
        j_unk = json.loads(b_unk.decode("utf-8"))
        self.assertNotIn("demo_otp", j_unk)

        # Known user also never leaks demo_otp or full_name
        st_kn, _, b_kn = invoke_http(
            "POST", "/api/password-reset/request",
            {"identifier": "_p1_off"},
            {"X-Requested-With": "fetch"},
        )
        self.assertEqual(st_kn, 200)
        j_kn = json.loads(b_kn.decode("utf-8"))
        self.assertNotIn("demo_otp", j_kn)
        self.assertNotIn("full_name", j_kn)
        self.assertEqual(j_kn["message"], j_unk["message"])

        # Sign in as Office first to verify old session is revoked after password reset
        ck_off_old = self._login("_p1_off", "Office@2026", "office")
        ck_prin = self._login("_p1_prin", "Prin@2026", "principal")

        with dbm.connect() as conn:
            off_id = conn.execute("SELECT id FROM users WHERE username='_p1_off'").fetchone()[0]

        st_iss, _, b_iss = invoke_http(
            "POST", f"/api/erp/security/users/{off_id}/reset-code", {},
            {"Cookie": ck_prin, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_iss, 200, b_iss.decode("utf-8"))
        otp_code = json.loads(b_iss.decode("utf-8"))["otp_code"]
        self.assertRegex(otp_code, r"^\d{6}$")

        # Verify OTP & confirm new password
        st_ver, _, b_ver = invoke_http(
            "POST", "/api/password-reset/verify",
            {"identifier": "_p1_off", "otp": otp_code},
            {"X-Requested-With": "fetch"},
        )
        self.assertEqual(st_ver, 200, b_ver.decode("utf-8"))
        reset_token = json.loads(b_ver.decode("utf-8"))["reset_token"]

        st_cnf, _, b_cnf = invoke_http(
            "POST", "/api/password-reset/confirm",
            {"reset_token": reset_token, "new_password": "OfficeNew@2026", "confirm_password": "OfficeNew@2026"},
            {"X-Requested-With": "fetch"},
        )
        self.assertEqual(st_cnf, 200, b_cnf.decode("utf-8"))

        # Old office session must now be invalidated (401)
        st_old_me, _, _ = invoke_http("GET", "/api/me", headers={"Cookie": ck_off_old})
        self.assertEqual(st_old_me, 401)

        # New password works
        self._login("_p1_off", "OfficeNew@2026", "office")

    def test_04_erp015_unauthorized_request_denied_and_audited(self):
        ck_off = self._login("_p1_off", "OfficeNew@2026", "office")
        st, _, _ = invoke_http(
            "GET", "/api/erp/audit-logs", headers={"Cookie": ck_off}
        )
        self.assertEqual(st, 403)

        # Also test unauthenticated request -> 401 logged
        st_unauth, _, _ = invoke_http("GET", "/api/erp/sessions")
        self.assertEqual(st_unauth, 401)

        ck_aud = self._login("_p1_aud", "Audit@2026", "auditor")
        st_a, _, b_a = invoke_http(
            "GET", "/api/erp/audit-logs?status=DENIED", headers={"Cookie": ck_aud}
        )
        self.assertEqual(st_a, 200)
        items = json.loads(b_a.decode("utf-8"))["items"]
        self.assertTrue(any(it["entity_id"] == "GET /api/erp/audit-logs" and it["actor_username"] == "_p1_off" for it in items))

    def test_05_auditor_read_only_and_permissions_matrix(self):
        ck_aud = self._login("_p1_aud", "Audit@2026", "auditor")
        for path in ("/api/erp/permissions", "/api/erp/audit-logs", "/api/erp/login-history", "/api/erp/sessions", "/api/erp/backups"):
            st, _, _ = invoke_http("GET", path, headers={"Cookie": ck_aud})
            self.assertEqual(st, 200, f"Auditor read failed on {path}")

        # Auditor must be blocked from mutating permissions or creating backups
        st_mut, _, _ = invoke_http(
            "PUT", "/api/erp/permissions",
            {"role_code": "office", "module_code": "finance", "action": "approve", "allowed": True},
            {"Cookie": ck_aud, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_mut, 403)

        # Principal can update non-protected permission
        ck_prin = self._login("_p1_prin", "Prin@2026", "principal")
        st_p, _, _ = invoke_http(
            "PUT", "/api/erp/permissions",
            {"role_code": "office", "module_code": "communication", "action": "publish", "allowed": True},
            {"Cookie": ck_prin, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_p, 200)

        # Protected principal security edit cannot be revoked
        st_prot, _, _ = invoke_http(
            "PUT", "/api/erp/permissions",
            {"role_code": "principal", "module_code": "security", "action": "edit", "allowed": False},
            {"Cookie": ck_prin, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_prot, 400)

    def test_06_erp014_backup_verify_and_restore(self):
        ck_prin = self._login("_p1_prin", "Prin@2026", "principal")

        # 1. Create baseline backup
        st_b, _, b_b = invoke_http(
            "POST", "/api/system/backups", {"label": "erp014_before"},
            {"Cookie": ck_prin, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_b, 200)
        bkp_name = json.loads(b_b.decode("utf-8"))["filename"]

        # 2. Verify backup
        st_v, _, b_v = invoke_http(
            "POST", "/api/erp/backups/verify", {"filename": bkp_name},
            {"Cookie": ck_prin, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_v, 200)
        v_json = json.loads(b_v.decode("utf-8"))
        self.assertTrue(v_json["valid"])
        self.assertEqual(v_json["integrity_check"], "ok")
        self.assertEqual(v_json["foreign_key_violations"], 0)

        # 3. Mutate settings after backup
        st_s, _, _ = invoke_http(
            "PUT", "/api/settings/school", {"school_motto": "TEMP MUTATED MOTTO"},
            {"Cookie": ck_prin, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_s, 200)

        # 4. Restore without confirmation phrase must fail (400)
        st_bad, _, _ = invoke_http(
            "POST", "/api/erp/backups/restore",
            {"filename": bkp_name, "confirm_phrase": "WRONG", "reason": "Test restore"},
            {"Cookie": ck_prin, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_bad, 400)

        # 5. Restore with confirmation phrase succeeds & reverts motto
        st_rst, _, b_rst = invoke_http(
            "POST", "/api/erp/backups/restore",
            {"filename": bkp_name, "confirm_phrase": "RESTORE BACKUP", "reason": "ERP-014 restore test"},
            {"Cookie": ck_prin, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_rst, 200, b_rst.decode("utf-8"))
        rst_json = json.loads(b_rst.decode("utf-8"))
        self.assertTrue(rst_json["ok"])
        self.assertEqual(rst_json["integrity_check"], "ok")
        self.assertEqual(rst_json["foreign_key_violations"], 0)
        self.assertIn("pre_restore", rst_json["safety_backup"]["filename"])

        st_sch, _, b_sch = invoke_http("GET", "/api/settings/school")
        self.assertEqual(st_sch, 200)
        self.assertNotEqual(json.loads(b_sch.decode("utf-8"))["profile"]["school_motto"], "TEMP MUTATED MOTTO")

    def test_07_database_clean_requires_confirmation_and_backup(self):
        ck_prin = self._login("_p1_prin", "Prin@2026", "principal")
        st_fail, _, _ = invoke_http(
            "POST", "/api/database/clean", {},
            {"Cookie": ck_prin, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_fail, 400)

    def test_08_bilingual_i18n_and_static_csp(self):
        st_as, _, b_as = invoke_http("GET", "/api/erp/i18n?lang=as")
        self.assertEqual(st_as, 200)
        j_as = json.loads(b_as.decode("utf-8"))
        self.assertEqual(j_as["lang"], "as")
        self.assertIn("ফুলেশ্বৰী", j_as["strings"]["brand_title"])

        st_js, h_js, b_js = invoke_http("GET", "/js/erp_foundation.js")
        self.assertEqual(st_js, 200)
        self.assertGreater(len(b_js), 1000)
        self.assertIn("script-src 'self'", h_js.get("Content-Security-Policy") or "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
