"""Automated Verification Suite for Security Phase 6: Automated Backup CLI, Retention Pruning & Encrypted Export."""
import email
import gc
import io
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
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
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost", "User-Agent: SecPhase6TestAgent/1.0"]
    for k, v in hdrs.items():
        lines.append(f"{k}: {v}")
    raw_req = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body_bytes

    sock = _InMemorySocket(raw_req)
    app.Handler(sock, ("127.0.0.1", 55066), _DummyServer())
    raw_resp = sock._wfile.getvalue()
    head_part, _, payload = raw_resp.partition(b"\r\n\r\n")
    status_line, _, header_block = head_part.decode("iso-8859-1").partition("\r\n")
    status_code = int(status_line.split(" ")[1])
    parsed_headers = dict(email.message_from_string(header_block).items())
    return status_code, parsed_headers, payload


class SecurityPhase6BackupScheduleCryptoSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="sec_p6_")
        cls.test_db = os.path.join(cls.tmpdir, "test_sec6.db")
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
                ("_sec6_sa", "Sec6Sa@2026!", "super_admin", "Sec6 SuperAdmin"),
                ("_sec6_aud", "Sec6Aud@2026", "auditor", "Sec6 Auditor"),
                ("_sec6_tch", "Sec6Tch@2026", "teacher", "Sec6 Teacher"),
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

    def test_01_sec010_encrypted_backup_envelope_roundtrip_and_tamper_detection(self):
        plain = b"PK\x03\x04SimulatedZipArchivePayloadWithPII_Fuleswari_EduPortal"
        passphrase = "StrongSchoolVaultKey#2026"

        with self.assertRaises(ValueError):
            erp.encrypt_bytes(plain, "shortpw")

        enc = erp.encrypt_bytes(plain, passphrase)
        self.assertTrue(enc.startswith(b"FGEB1"))
        self.assertNotIn(b"PK\x03\x04", enc)
        self.assertNotIn(b"Fuleswari_EduPortal", enc)
        self.assertEqual(erp.decrypt_bytes(enc, passphrase), plain)

        with self.assertRaises(ValueError):
            erp.decrypt_bytes(enc, "WrongPassphrase#2026")

        tampered = bytearray(enc)
        tampered[45] ^= 0x01
        with self.assertRaises(ValueError):
            erp.decrypt_bytes(bytes(tampered), passphrase)

    def test_02_sec010_api_encrypted_bundle_export_and_audit_redaction(self):
        ck_sa = self._login("_sec6_sa", "Sec6Sa@2026!", "super_admin")
        ck_aud = self._login("_sec6_aud", "Sec6Aud@2026", "auditor")
        ck_tch = self._login("_sec6_tch", "Sec6Tch@2026", "teacher")

        sa_h = {"Cookie": ck_sa, "X-Requested-With": "fetch"}
        aud_h = {"Cookie": ck_aud, "X-Requested-With": "fetch"}
        tch_h = {"Cookie": ck_tch, "X-Requested-With": "fetch"}

        st_b, _, raw_b = invoke_http("POST", "/api/erp/backups/bundles", {"label": "sec6_api"}, sa_h)
        self.assertEqual(st_b, 200, raw_b)
        bname = json.loads(raw_b)["bundle"]["filename"]

        # RBAC: auditor & teacher cannot export encrypted bundle
        secret_pw = "ExportOffsitePassphrase#2026"
        self.assertEqual(invoke_http("POST", "/api/erp/backups/bundles/export-encrypted", {"filename": bname, "passphrase": secret_pw}, aud_h)[0], 403)
        self.assertEqual(invoke_http("POST", "/api/erp/backups/bundles/export-encrypted", {"filename": bname, "passphrase": secret_pw}, tch_h)[0], 403)

        # Short passphrase -> 400
        self.assertEqual(invoke_http("POST", "/api/erp/backups/bundles/export-encrypted", {"filename": bname, "passphrase": "too_short"}, sa_h)[0], 400)

        # Super Admin export -> 200 valid FGEB1
        st_e, hdr_e, enc_bytes = invoke_http("POST", "/api/erp/backups/bundles/export-encrypted", {
            "filename": bname, "passphrase": secret_pw,
        }, sa_h)
        self.assertEqual(st_e, 200)
        self.assertTrue(enc_bytes.startswith(b"FGEB1"))
        self.assertIn(f"{bname}.enc", hdr_e.get("Content-Disposition") or "")

        plain_zip = erp.decrypt_bytes(enc_bytes, secret_pw)
        with zipfile.ZipFile(io.BytesIO(plain_zip), "r") as zf:
            names = zf.namelist()
            self.assertIn("manifest.json", names)
            self.assertIn("school.db", names)

        # Verify audit log recorded event WITHOUT passphrase leakage
        with dbm.connect() as conn:
            aud = conn.execute(
                "SELECT action, entity_id, summary, before_json, after_json FROM erp_audit_logs WHERE action='BACKUP_ENCRYPTED_EXPORT' ORDER BY id DESC LIMIT 1"
            ).fetchone()
            self.assertIsNotNone(aud)
            self.assertEqual(aud["entity_id"], bname)
            combined = f"{aud['summary']} {aud['before_json']} {aud['after_json']}"
            self.assertNotIn(secret_pw, combined)

    def test_03_sec010_bundle_and_snapshot_retention_pruning(self):
        orig_bundle_ret = os.environ.get("ERP_BUNDLE_RETENTION")
        orig_snap_ret = os.environ.get("ERP_BACKUP_RETENTION")
        try:
            os.environ["ERP_BUNDLE_RETENTION"] = "3"
            os.environ["ERP_BACKUP_RETENTION"] = "12"
            self.assertEqual(db_health.get_backup_retention(), 12)

            created = []
            with dbm.connect() as conn:
                for idx in range(4):
                    res = erp.create_full_recovery_bundle(conn, label=f"ret_{idx}", user=None, ip="test")
                    created.append(res["filename"])
                    time.sleep(0.015)

            zips = sorted(f for f in os.listdir(db_health.BACKUP_DIR) if f.endswith(".zip"))
            self.assertEqual(len(zips), 3)
            self.assertNotIn(created[0], zips)
            for kept in created[1:]:
                self.assertIn(kept, zips)
        finally:
            if orig_bundle_ret is None:
                os.environ.pop("ERP_BUNDLE_RETENTION", None)
            else:
                os.environ["ERP_BUNDLE_RETENTION"] = orig_bundle_ret
            if orig_snap_ret is None:
                os.environ.pop("ERP_BACKUP_RETENTION", None)
            else:
                os.environ["ERP_BACKUP_RETENTION"] = orig_snap_ret

    def test_04_sec010_nightly_backup_cli_verified_and_offsite_encrypted(self):
        offsite_dir = os.path.join(self.tmpdir, "offsite")
        restored_zip = os.path.join(self.tmpdir, "restored_from_cli.zip")
        extract_dir = os.path.join(self.tmpdir, "cli_extract")
        cli_pass = "CliOffsitePassphrase#2026"
        env = dict(os.environ)
        env["TT_DB"] = self.test_db
        env["ERP_BACKUP_PASSPHRASE"] = cli_pass

        script_path = os.path.join(ROOT_DIR, "scripts", "nightly_backup.py")
        proc = subprocess.run(
            [sys.executable, script_path, "--label", "nightly_ci", "--keep", "5", "--encrypt-out", offsite_dir],
            cwd=ROOT_DIR,
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn(cli_pass, proc.stdout)
        self.assertNotIn(cli_pass, proc.stderr)

        out = json.loads(proc.stdout.strip())
        self.assertTrue(out["ok"])
        self.assertTrue(out["verified"])
        self.assertTrue(out["encrypted_offsite"]["mac_verified"])
        enc_file = out["encrypted_offsite"]["path"]
        self.assertTrue(os.path.isfile(enc_file))

        # Test emergency --decrypt CLI recovery and SQLite integrity
        proc_dec = subprocess.run(
            [sys.executable, script_path, "--decrypt", enc_file, "--out", restored_zip],
            cwd=ROOT_DIR,
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(proc_dec.returncode, 0, proc_dec.stderr)
        self.assertTrue(os.path.isfile(restored_zip))

        with zipfile.ZipFile(restored_zip, "r") as zf:
            os.makedirs(extract_dir, exist_ok=True)
            ext_db = zf.extract("school.db", extract_dir)
            rconn = sqlite3.connect(ext_db)
            try:
                self.assertEqual(rconn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            finally:
                rconn.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
