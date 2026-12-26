"""Automated verification suite for Phase 2: Master Data (Modules A, B, C & ERP-001..ERP-004)."""
import base64
import email
import gc
import json
import os
import shutil
import sys
import tempfile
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
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost", "User-Agent: Phase2TestAgent/1.0"]
    for k, v in hdrs.items():
        lines.append(f"{k}: {v}")
    raw_req = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body_bytes

    sock = _InMemorySocket(raw_req)
    app.Handler(sock, ("127.0.0.1", 55002), _DummyServer())
    raw_resp = sock._wfile.getvalue()
    head_part, _, payload = raw_resp.partition(b"\r\n\r\n")
    status_line, _, header_block = head_part.decode("iso-8859-1").partition("\r\n")
    status_code = int(status_line.split(" ")[1])
    parsed_headers = dict(email.message_from_string(header_block).items())
    return status_code, parsed_headers, payload


class ErpPhase2MasterSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="erp_p2_")
        cls.test_db = os.path.join(cls.tmpdir, "test_master.db")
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
            erp.ensure_master_schema(conn)
            app.ensure_timings_schema(conn)
            app.sync_timings(conn)

            for uname, pw, role, fname in (
                ("_p2_prin", "Prin@2026", "principal", "P2 Principal"),
                ("_p2_off", "Office@2026", "office", "P2 Office"),
                ("_p2_aud", "Audit@2026", "auditor", "P2 Auditor"),
            ):
                conn.execute(
                    """INSERT INTO users (username, password_hash, role, full_name, active, wing)
                       VALUES (?, ?, ?, ?, 1, 'all')
                       ON CONFLICT(username) DO UPDATE SET password_hash=excluded.password_hash, role=excluded.role, active=1""",
                    (uname, dbm.hash_password(pw), role, fname),
                )
            cls.sec1 = conn.execute("SELECT id, class_id FROM sections ORDER BY id LIMIT 1").fetchone()["id"]
            cls.sec2 = conn.execute("SELECT id, class_id FROM sections ORDER BY id LIMIT 1 OFFSET 2").fetchone()["id"]
            cls.sub1 = conn.execute("SELECT id FROM subjects ORDER BY id LIMIT 1").fetchone()["id"]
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

    def test_01_migration_004_and_teacher_backfill(self):
        with dbm.connect() as conn:
            erp.ensure_master_schema(conn)
            erp.ensure_master_schema(conn)
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
            migs = {r[0] for r in conn.execute("SELECT version FROM schema_migrations").fetchall()}
            self.assertIn("004_erp_master_data", migs)
            t_cnt = conn.execute("SELECT COUNT(*) FROM teachers").fetchone()[0]
            sp_cnt = conn.execute("SELECT COUNT(*) FROM erp_staff_profiles WHERE teacher_id IS NOT NULL").fetchone()[0]
            self.assertEqual(t_cnt, sp_cnt)

    def test_02_erp001_create_new_student_permanent_uid_and_enrolment(self):
        ck_off = self._login("_p2_off", "Office@2026", "office")
        st, _, body = invoke_http(
            "POST", "/api/erp/students",
            {
                "full_name": "Prarthana Kalita",
                "registration_no": "REG-P2-001",
                "dob": "2012-03-15",
                "section_id": self.sec1,
                "roll_no": "101",
                "gender": "Female",
                "guardian_name": "Bimal Kalita",
                "guardian_phone": "9864001122",
                "guardian_relation": "Father",
                "previous_school": "Sivasagar Town ME School",
                "doc_checklist": {"birth_certificate": True},
            },
            {"Cookie": ck_off, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st, 200, body.decode("utf-8"))
        j = json.loads(body.decode("utf-8"))
        self.assertRegex(j["profile"]["student_uid"], r"^FGHS-\d{4}-\d{4}$")
        self.assertEqual(len(j["enrolments"]), 1)
        self.assertEqual(j["enrolments"][0]["enrolment_status"], "ACTIVE")
        self.assertEqual(j["guardians"][0]["full_name"], "Bimal Kalita")

        # Duplicate registration_no must be rejected with 409
        st_dup, _, _ = invoke_http(
            "POST", "/api/erp/students",
            {
                "full_name": "Another Student",
                "registration_no": "REG-P2-001",
                "section_id": self.sec1,
                "roll_no": "102",
            },
            {"Cookie": ck_off, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_dup, 409)

    def test_03_erp002_import_duplicate_student_warning_and_resolution(self):
        ck_off = self._login("_p2_off", "Office@2026", "office")
        csv_text = (
            "Registration No,Roll No,Student Name,DOB,Gender,Guardian Name,Phone\n"
            "REG-P2-001,101,Prarthana Kalita,2012-03-15,Female,Bimal Kalita,9864001122\n"
            "REG-P2-002,102,Niharika Gogoi,2012-08-20,Female,Dipak Gogoi,9864002233\n"
            "REG-P2-003,102,Duplicate In File,2012-09-01,Female,Test,9864003344\n"
        )
        b64 = base64.b64encode(csv_text.encode("utf-8")).decode("ascii")

        # Preview mode detects 1 DB duplicate, 1 in-file duplicate, 1 valid
        st_p, _, b_p = invoke_http(
            "POST", "/api/erp/students/import",
            {"filename": "batch.csv", "content_base64": b64, "section_id": self.sec1, "commit": False},
            {"Cookie": ck_off, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_p, 200, b_p.decode("utf-8"))
        jp = json.loads(b_p.decode("utf-8"))
        self.assertFalse(jp["committed"])
        self.assertEqual(jp["valid_count"], 1)
        self.assertEqual(jp["duplicate_count"], 2)

        # Commit with duplicate_strategy='skip'
        st_c, _, b_c = invoke_http(
            "POST", "/api/erp/students/import",
            {"filename": "batch.csv", "content_base64": b64, "section_id": self.sec1, "commit": True, "duplicate_strategy": "skip"},
            {"Cookie": ck_off, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_c, 200, b_c.decode("utf-8"))
        jc = json.loads(b_c.decode("utf-8"))
        self.assertEqual(jc["imported"], 1)
        self.assertEqual(jc["skipped_duplicates"], 2)

    def test_04_erp003_promote_student_retains_previous_session_history(self):
        ck_prin = self._login("_p2_prin", "Prin@2026", "principal")

        # Create a target academic session (2027-2028)
        st_s, _, b_s = invoke_http(
            "POST", "/api/academic-sessions",
            {"session_name": "2027-2028", "start_date": "2027-04-01", "end_date": "2028-03-31", "is_active": False},
            {"Cookie": ck_prin, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_s, 200, b_s.decode("utf-8"))
        target_sess_id = json.loads(b_s.decode("utf-8"))["session"]["id"]

        # Find Prarthana Kalita's student_id
        st_l, _, b_l = invoke_http("GET", "/api/erp/students?q=Prarthana", headers={"Cookie": ck_prin})
        self.assertEqual(st_l, 200)
        stu_id = json.loads(b_l.decode("utf-8"))["items"][0]["student_id"]

        st_prm, _, b_prm = invoke_http(
            "POST", "/api/erp/students/promote",
            {
                "student_ids": [stu_id],
                "target_session_id": target_sess_id,
                "target_section_id": self.sec2,
                "remarks": "Promoted on annual evaluation",
            },
            {"Cookie": ck_prin, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_prm, 200, b_prm.decode("utf-8"))
        jprm = json.loads(b_prm.decode("utf-8"))
        self.assertEqual(jprm["promoted_count"], 1)

        # Verify full enrolment history has BOTH sessions (PROMOTED + ACTIVE)
        st_d, _, b_d = invoke_http("GET", f"/api/erp/students/{stu_id}", headers={"Cookie": ck_prin})
        self.assertEqual(st_d, 200)
        enrols = json.loads(b_d.decode("utf-8"))["enrolments"]
        self.assertEqual(len(enrols), 2)
        statuses = {e["enrolment_status"] for e in enrols}
        self.assertEqual(statuses, {"PROMOTED", "ACTIVE"})

    def test_05_student_tc_withdrawal_and_private_document_vault(self):
        ck_prin = self._login("_p2_prin", "Prin@2026", "principal")
        st_l, _, b_l = invoke_http("GET", "/api/erp/students?q=Niharika", headers={"Cookie": ck_prin})
        stu_id = json.loads(b_l.decode("utf-8"))["items"][0]["student_id"]

        # Upload a document into the private vault (not inside static/)
        pdf_bytes = b"%PDF-1.4\n1 0 obj <<>> endobj\ntrailer <<>>\n%%EOF\n"
        st_up, _, b_up = invoke_http(
            "POST", f"/api/erp/students/{stu_id}/documents",
            {
                "filename": "birth_cert.pdf",
                "doc_type": "birth_certificate",
                "content_base64": base64.b64encode(pdf_bytes).decode("ascii"),
            },
            {"Cookie": ck_prin, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_up, 200, b_up.decode("utf-8"))
        doc_id = json.loads(b_up.decode("utf-8"))["id"]

        # Download back from vault
        st_dl, h_dl, b_dl = invoke_http("GET", f"/api/erp/documents/{doc_id}/download", headers={"Cookie": ck_prin})
        self.assertEqual(st_dl, 200)
        self.assertEqual(b_dl, pdf_bytes)
        self.assertEqual(h_dl.get("Content-Type"), "application/pdf")

        # Issue TC
        st_tc, _, b_tc = invoke_http(
            "POST", f"/api/erp/students/{stu_id}/tc",
            {"action": "TRANSFERRED", "tc_reason": "Family relocation to Jorhat"},
            {"Cookie": ck_prin, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_tc, 200, b_tc.decode("utf-8"))
        jtc = json.loads(b_tc.decode("utf-8"))
        self.assertEqual(jtc["profile"]["status"], "TRANSFERRED")
        self.assertTrue(jtc["profile"]["tc_number"].startswith("TC-"))
        self.assertEqual(jtc["enrolments"][0]["enrolment_status"], "TRANSFERRED")

    def test_06_erp004_staff_profile_assignment_validation_and_timetable_impact(self):
        ck_prin = self._login("_p2_prin", "Prin@2026", "principal")

        # Create a new teaching staff member
        st_c, _, b_c = invoke_http(
            "POST", "/api/erp/staff",
            {
                "full_name": "Dipanjali Saikia",
                "staff_category": "TEACHING",
                "designation": "Post Graduate Teacher",
                "department": "Mathematics",
                "qualification": "M.Sc., B.Ed.",
                "max_weekly_periods": 24,
            },
            {"Cookie": ck_prin, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_c, 200, b_c.decode("utf-8"))
        staff_id = json.loads(b_c.decode("utf-8"))["profile"]["id"]

        # ERP-004: Validated teacher-to-subject assignment
        st_a, _, b_a = invoke_http(
            "POST", "/api/erp/staff/assign-subject",
            {
                "staff_id": staff_id,
                "subject_id": self.sub1,
                "section_id": self.sec1,
                "periods_per_week": 6,
                "replace_existing": True,
            },
            {"Cookie": ck_prin, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_a, 200, b_a.decode("utf-8"))
        ja = json.loads(b_a.decode("utf-8"))
        self.assertEqual(ja["total_weekly_load"], 6)

        # Record RETIREMENT event -> returns timetable impact & blocks further assignments
        st_ev, _, b_ev = invoke_http(
            "POST", f"/api/erp/staff/{staff_id}/service-event",
            {"event_type": "RETIREMENT", "remarks": "Superannuation"},
            {"Cookie": ck_prin, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_ev, 200, b_ev.decode("utf-8"))
        jev = json.loads(b_ev.decode("utf-8"))
        self.assertEqual(jev["profile"]["service_status"], "RETIRED")
        self.assertEqual(jev["timetable_impact"]["weekly_periods"], 6)

        st_blk, _, _ = invoke_http(
            "POST", "/api/erp/staff/assign-subject",
            {
                "staff_id": staff_id,
                "subject_id": self.sub1,
                "section_id": self.sec2,
                "periods_per_week": 5,
                "replace_existing": True,
            },
            {"Cookie": ck_prin, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_blk, 400)

    def test_07_school_holidays_exports_and_auditor_rbac(self):
        ck_prin = self._login("_p2_prin", "Prin@2026", "principal")
        ck_aud = self._login("_p2_aud", "Audit@2026", "auditor")

        st_h, _, b_h = invoke_http(
            "POST", "/api/erp/holidays",
            {"holiday_date": "2026-04-15", "title": "Bohag Bihu", "title_as": "ব'হাগ বিহু", "category": "HOLIDAY"},
            {"Cookie": ck_prin, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_h, 200, b_h.decode("utf-8"))

        # Auditor can read students, staff, holidays & exports, but cannot write
        for path in ("/api/erp/holidays", "/api/erp/students", "/api/erp/staff"):
            st_r, _, _ = invoke_http("GET", path, headers={"Cookie": ck_aud})
            self.assertEqual(st_r, 200, f"Auditor read failed on {path}")

        st_w, _, _ = invoke_http(
            "POST", "/api/erp/holidays",
            {"holiday_date": "2026-05-01", "title": "Blocked"},
            {"Cookie": ck_aud, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_w, 403)

        # Excel exports return valid .xlsx zip archives
        for exp_path in ("/api/erp/students/export", "/api/erp/staff/export", "/api/erp/students/template"):
            st_x, _, b_x = invoke_http("GET", exp_path, headers={"Cookie": ck_aud})
            self.assertEqual(st_x, 200, f"Export failed on {exp_path}")
            with zipfile.ZipFile(BytesIO(b_x), "r") as zf:
                self.assertIn("xl/workbook.xml", zf.namelist())

        # Static erp_master.js served with strict CSP
        st_js, h_js, b_js = invoke_http("GET", "/js/erp_master.js")
        self.assertEqual(st_js, 200)
        self.assertGreater(len(b_js), 1000)
        self.assertIn("script-src 'self'", h_js.get("Content-Security-Policy") or "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
