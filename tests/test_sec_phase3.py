"""Automated Verification Suite for Security Phase 3: Server-Side RBAC & Record Ownership."""
import base64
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
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost", "User-Agent: SecPhase3TestAgent/1.0"]
    for k, v in hdrs.items():
        lines.append(f"{k}: {v}")
    raw_req = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body_bytes

    sock = _InMemorySocket(raw_req)
    app.Handler(sock, ("127.0.0.1", 55033), _DummyServer())
    raw_resp = sock._wfile.getvalue()
    head_part, _, payload = raw_resp.partition(b"\r\n\r\n")
    status_line, _, header_block = head_part.decode("iso-8859-1").partition("\r\n")
    status_code = int(status_line.split(" ")[1])
    parsed_headers = dict(email.message_from_string(header_block).items())
    return status_code, parsed_headers, payload


class SecurityPhase3RbacOwnershipSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="sec_p3_")
        cls.test_db = os.path.join(cls.tmpdir, "test_sec3.db")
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

            asg1 = conn.execute("SELECT teacher_id, section_id, subject_id FROM assignments ORDER BY id LIMIT 1").fetchone()
            cls.tid1, cls.sec1, cls.sub1 = asg1["teacher_id"], asg1["section_id"], asg1["subject_id"]
            other = conn.execute(
                """SELECT a.section_id, a.subject_id
                   FROM assignments a
                   WHERE a.section_id != ?
                     AND a.section_id NOT IN (SELECT section_id FROM assignments WHERE teacher_id=?)
                     AND a.section_id NOT IN (SELECT id FROM sections WHERE class_teacher_id=?)
                   LIMIT 1""",
                (cls.sec1, cls.tid1, cls.tid1),
            ).fetchone()
            cls.sec2, cls.sub2 = other["section_id"], other["subject_id"]

            sess_id = conn.execute("SELECT id FROM academic_sessions WHERE is_active=1 LIMIT 1").fetchone()[0]
            c1 = conn.execute("SELECT class_id FROM sections WHERE id=?", (cls.sec1,)).fetchone()["class_id"]
            c2 = conn.execute("SELECT class_id FROM sections WHERE id=?", (cls.sec2,)).fetchone()["class_id"]

            cls.sp1 = conn.execute(
                "INSERT INTO erp_student_profiles (student_uid, full_name, status) VALUES ('SEC3-STU-1', 'Sec3 Student 1', 'ACTIVE')"
            ).lastrowid
            cls.sp2 = conn.execute(
                "INSERT INTO erp_student_profiles (student_uid, full_name, status) VALUES ('SEC3-STU-2', 'Sec3 Student 2', 'ACTIVE')"
            ).lastrowid
            cls.enrol1 = conn.execute(
                "INSERT INTO erp_student_enrolments (student_id, session_id, class_id, section_id, roll_no, enrolment_status) VALUES (?,?,?,?, '301', 'ACTIVE')",
                (cls.sp1, sess_id, c1, cls.sec1),
            ).lastrowid
            cls.enrol2 = conn.execute(
                "INSERT INTO erp_student_enrolments (student_id, session_id, class_id, section_id, roll_no, enrolment_status) VALUES (?,?,?,?, '302', 'ACTIVE')",
                (cls.sp2, sess_id, c2, cls.sec2),
            ).lastrowid

            cls.ex_id = conn.execute(
                "INSERT INTO erp_exams (session_id, exam_name, exam_type, start_date, status, created_by) VALUES (?, 'Sec3 Scope Exam', 'UNIT_TEST', '2026-10-01', 'ACTIVE', '_sec3_prin')",
                (sess_id,),
            ).lastrowid
            es1 = conn.execute(
                "INSERT INTO erp_exam_subjects (exam_id, section_id, subject_id, max_theory, max_internal, max_total, pass_marks) VALUES (?,?,?,80,20,100,30)",
                (cls.ex_id, cls.sec1, cls.sub1),
            ).lastrowid
            es2 = conn.execute(
                "INSERT INTO erp_exam_subjects (exam_id, section_id, subject_id, max_theory, max_internal, max_total, pass_marks) VALUES (?,?,?,80,20,100,30)",
                (cls.ex_id, cls.sec2, cls.sub2),
            ).lastrowid
            conn.execute(
                "INSERT INTO erp_exam_marks (exam_id, exam_subject_id, enrolment_id, student_id, theory_marks, internal_marks, total_marks, status, grade, passed) VALUES (?,?,?,?,65,15,80,'PRESENT','A2',1)",
                (cls.ex_id, es1, cls.enrol1, cls.sp1),
            )
            conn.execute(
                "INSERT INTO erp_exam_marks (exam_id, exam_subject_id, enrolment_id, student_id, theory_marks, internal_marks, total_marks, status, grade, passed) VALUES (?,?,?,?,55,15,70,'PRESENT','B1',1)",
                (cls.ex_id, es2, cls.enrol2, cls.sp2),
            )

            for uname, pw, role, fname, r_tid in (
                ("_sec3_sa", "Sec3Sa@2026", "super_admin", "Sec3 SuperAdmin", None),
                ("_sec3_prin", "Sec3Prin@2026", "principal", "Sec3 Principal", None),
                ("_sec3_acad", "Sec3Acad@2026", "academic", "Sec3 Academic", None),
                ("_sec3_off", "Sec3Off@2026", "office", "Sec3 Office", None),
                ("_sec3_tch", "Sec3Tch@2026", "teacher", "Sec3 Teacher", cls.tid1),
            ):
                conn.execute(
                    "DELETE FROM users WHERE username=? OR (teacher_id IS NOT NULL AND teacher_id=?)",
                    (uname, r_tid),
                )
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

    def _login(self, username: str, password: str, role: str) -> str:
        st, hdrs, raw = invoke_http(
            "POST", "/api/login",
            {"username": username, "password": password, "role": role},
            {"X-Requested-With": "fetch"},
        )
        self.assertEqual(st, 200, raw)
        return (hdrs.get("Set-Cookie") or "").split(";")[0]

    def test_01_sec001_teacher_scoped_exam_analysis_and_report_cards(self):
        ck_t = self._login("_sec3_tch", "Sec3Tch@2026", "teacher")

        # Assigned section report card -> 200
        self.assertEqual(invoke_http("GET", f"/api/erp/exams/{self.ex_id}/report-card/{self.enrol1}", headers={"Cookie": ck_t})[0], 200)
        # Unassigned section report card -> 403 IDOR blocked
        self.assertEqual(invoke_http("GET", f"/api/erp/exams/{self.ex_id}/report-card/{self.enrol2}", headers={"Cookie": ck_t})[0], 403)
        # Unassigned section analysis filter -> 403
        self.assertEqual(invoke_http("GET", f"/api/erp/exams/{self.ex_id}/analysis?section_id={self.sec2}", headers={"Cookie": ck_t})[0], 403)

        # Unfiltered analysis contains ONLY teacher's assigned section students, never SEC3-STU-2
        st, _, raw = invoke_http("GET", f"/api/erp/exams/{self.ex_id}/analysis", headers={"Cookie": ck_t})
        self.assertEqual(st, 200, raw)
        uids = {r["student_uid"] for r in json.loads(raw)["tabulation"]}
        self.assertIn("SEC3-STU-1", uids)
        self.assertNotIn("SEC3-STU-2", uids)

    def test_02_sec002_dynamic_role_permissions_matrix_enforced(self):
        ck_sa = self._login("_sec3_sa", "Sec3Sa@2026", "super_admin")
        ck_off = self._login("_sec3_off", "Sec3Off@2026", "office")
        sa_hdrs = {"Cookie": ck_sa, "X-Requested-With": "fetch"}
        off_hdrs = {"Cookie": ck_off, "X-Requested-With": "fetch"}

        # Disable office:finance:create in DB permissions matrix
        st_p, _, raw_p = invoke_http("PUT", "/api/erp/permissions", {
            "role_code": "office", "module_code": "finance", "action": "create", "allowed": False,
        }, sa_hdrs)
        self.assertEqual(st_p, 200, raw_p)

        # Read overview stays allowed (200), but create fund must now be blocked (403)
        self.assertEqual(invoke_http("GET", "/api/erp/finance/overview", headers={"Cookie": ck_off})[0], 200)
        st_blk, _, raw_blk = invoke_http("POST", "/api/erp/finance/funds", {
            "fund_name": "Blocked Fund", "fund_code": "BLK-01", "source_type": "SCHOOL_FUND",
        }, off_hdrs)
        self.assertEqual(st_blk, 403)
        self.assertIn("finance:create", json.loads(raw_blk)["error"])

        # Re-enable permission and confirm create succeeds again
        self.assertEqual(invoke_http("PUT", "/api/erp/permissions", {
            "role_code": "office", "module_code": "finance", "action": "create", "allowed": True,
        }, sa_hdrs)[0], 200)
        self.assertEqual(invoke_http("POST", "/api/erp/finance/funds", {
            "fund_name": "Allowed Fund", "fund_code": "ALW-01", "source_type": "SCHOOL_FUND",
        }, off_hdrs)[0], 200)

    def test_03_sec003_vault_document_module_isolation_and_download_audit(self):
        ck_off = self._login("_sec3_off", "Sec3Off@2026", "office")
        ck_prin = self._login("_sec3_prin", "Sec3Prin@2026", "principal")
        off_hdrs = {"Cookie": ck_off, "X-Requested-With": "fetch"}
        prin_hdrs = {"Cookie": ck_prin, "X-Requested-With": "fetch"}

        pdf = b"%PDF-1.4\n%Sec3 test document\n%%EOF\n"
        b64 = base64.b64encode(pdf).decode("ascii")

        st_s, _, raw_s = invoke_http("POST", f"/api/erp/students/{self.sp1}/documents", {
            "filename": "sec3_id.pdf", "doc_type": "birth_certificate", "content_base64": b64,
        }, off_hdrs)
        self.assertEqual(st_s, 200, raw_s)
        stu_doc_id = json.loads(raw_s)["id"]

        gun_item_id = json.loads(invoke_http("GET", "/api/erp/gunotsav/dashboard", headers={"Cookie": ck_prin})[2])["items"][0]["id"]
        st_g, _, raw_g = invoke_http("POST", f"/api/erp/gunotsav/items/{gun_item_id}/documents", {
            "filename": "sec3_gun.pdf", "mime_type": "application/pdf", "content_base64": b64,
        }, prin_hdrs)
        self.assertEqual(st_g, 200, raw_g)
        gun_doc_id = json.loads(raw_g)["document"]["id"]

        # Student endpoint serves student doc (200) & audits download, but rejects Gunotsav doc ID (404)
        st_dl, _, raw_dl = invoke_http("GET", f"/api/erp/documents/{stu_doc_id}/download", headers={"Cookie": ck_off})
        self.assertEqual(st_dl, 200)
        self.assertEqual(raw_dl, pdf)
        self.assertEqual(invoke_http("GET", f"/api/erp/documents/{gun_doc_id}/download", headers={"Cookie": ck_off})[0], 404)

        with dbm.connect() as conn:
            aud = conn.execute(
                "SELECT action, entity_id FROM erp_audit_logs WHERE action='DOCUMENT_DOWNLOAD' AND entity_id=? ORDER BY id DESC LIMIT 1",
                (str(stu_doc_id),),
            ).fetchone()
            self.assertIsNotNone(aud)

    def test_04_sec009_sec015_database_clean_and_docusign_scope(self):
        ck_acad = self._login("_sec3_acad", "Sec3Acad@2026", "academic")
        ck_off = self._login("_sec3_off", "Sec3Off@2026", "office")
        ck_prin = self._login("_sec3_prin", "Sec3Prin@2026", "principal")

        # Academic must be blocked from database clean and DocuSign
        self.assertEqual(invoke_http("POST", "/api/database/clean", {}, {"Cookie": ck_acad, "X-Requested-With": "fetch"})[0], 403)
        self.assertEqual(invoke_http("GET", "/api/docusign/envelopes", headers={"Cookie": ck_acad})[0], 403)
        self.assertEqual(invoke_http("POST", "/api/docusign/envelopes", {
            "recipient_name": "Principal", "recipient_email": "p@school.in",
        }, {"Cookie": ck_acad, "X-Requested-With": "fetch"})[0], 403)

        # Office retains permitted DocuSign access; Principal reaches clean confirmation check (400 not 403)
        self.assertEqual(invoke_http("GET", "/api/docusign/envelopes", headers={"Cookie": ck_off})[0], 200)
        self.assertEqual(invoke_http("POST", "/api/database/clean", {}, {"Cookie": ck_prin, "X-Requested-With": "fetch"})[0], 400)

    def test_05_migration_012_and_readiness_stays_production_ready(self):
        ck_prin = self._login("_sec3_prin", "Sec3Prin@2026", "principal")
        st, _, raw = invoke_http("GET", "/api/erp/qa/readiness", headers={"Cookie": ck_prin})
        self.assertEqual(st, 200)
        qa = json.loads(raw)
        self.assertTrue(qa["production_ready"])
        self.assertEqual(qa["csp_audit"]["violations"], [])
        with dbm.connect() as conn:
            self.assertIsNotNone(
                conn.execute("SELECT 1 FROM schema_migrations WHERE version='012_sec_rbac_enforcement'").fetchone()
            )


if __name__ == "__main__":
    unittest.main()
