"""Automated Role-Based Usability & Final Regression Suite for UX Phase 7."""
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
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost", "User-Agent: UxPhase7TestAgent/1.0"]
    for k, v in hdrs.items():
        lines.append(f"{k}: {v}")
    raw_req = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body_bytes

    sock = _InMemorySocket(raw_req)
    app.Handler(sock, ("127.0.0.1", 55017), _DummyServer())
    raw_resp = sock._wfile.getvalue()
    head_part, _, payload = raw_resp.partition(b"\r\n\r\n")
    status_line, _, header_block = head_part.decode("iso-8859-1").partition("\r\n")
    status_code = int(status_line.split(" ")[1])
    parsed_headers = dict(email.message_from_string(header_block).items())
    return status_code, parsed_headers, payload


class UxPhase7UsabilityAndRegressionSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="ux_p7_")
        cls.test_db = os.path.join(cls.tmpdir, "test_ux7.db")
        cls.orig_db_path = dbm.DB_PATH
        cls.orig_bkp_dir = db_health.BACKUP_DIR
        cls.orig_vault_dir = getattr(erp, "VAULT_DIR", None)

        if os.path.exists(cls.orig_db_path):
            shutil.copy2(cls.orig_db_path, cls.test_db)
        dbm.DB_PATH = cls.test_db
        db_health.BACKUP_DIR = os.path.join(cls.tmpdir, "backups")
        if cls.orig_vault_dir is not None:
            erp.VAULT_DIR = os.path.join(cls.tmpdir, "vault")

        if not os.path.exists(cls.test_db):
            dbm.init_db(reset=True, seed_demo=True)

        with dbm.connect() as conn:
            db_health.ensure_migrations(conn)
            erp.ensure_portals_schema(conn)
            app.ensure_timings_schema(conn)
            app.sync_timings(conn)
            conn.execute("UPDATE erp_documents SET is_deleted=1")

            asg = conn.execute("SELECT teacher_id, section_id, subject_id FROM assignments ORDER BY id LIMIT 1").fetchone()
            cls.tid1 = asg["teacher_id"]
            cls.sec1 = asg["section_id"]
            cls.sub1 = asg["subject_id"]
            sess_id = conn.execute("SELECT id FROM academic_sessions WHERE is_active=1 LIMIT 1").fetchone()[0]
            cls.sess_id = sess_id
            sec1_info = conn.execute("SELECT class_id FROM sections WHERE id=?", (cls.sec1,)).fetchone()
            cls.cls1 = sec1_info["class_id"]

            # Seed one linked student + enrolment + published exam marks for Student & Parent usability tests
            cls.sp1 = conn.execute(
                "INSERT INTO erp_student_profiles (student_uid, full_name, status) VALUES ('UX7-STU-001', 'UX7 Ananya', 'ACTIVE')"
            ).lastrowid
            cls.enrol1 = conn.execute(
                "INSERT INTO erp_student_enrolments (student_id, session_id, class_id, section_id, roll_no, enrolment_status) VALUES (?,?,?,?, '701', 'ACTIVE')",
                (cls.sp1, sess_id, cls.cls1, cls.sec1),
            ).lastrowid
            ex_id = conn.execute(
                "INSERT INTO erp_exams (session_id, exam_name, exam_type, start_date, status, created_by) VALUES (?, 'UX7 Term Exam', 'HALF_YEARLY', '2026-09-12', 'PUBLISHED', '_ux7_prin')",
                (sess_id,),
            ).lastrowid
            es_id = conn.execute(
                "INSERT INTO erp_exam_subjects (exam_id, section_id, subject_id, max_theory, max_internal, max_total, pass_marks) VALUES (?,?,?,80,20,100,30)",
                (ex_id, cls.sec1, cls.sub1),
            ).lastrowid
            conn.execute(
                "INSERT INTO erp_exam_marks (exam_id, exam_subject_id, enrolment_id, student_id, theory_marks, internal_marks, total_marks, status, grade, passed) VALUES (?,?,?,?,70,18,88,'PRESENT','A2',1)",
                (ex_id, es_id, cls.enrol1, cls.sp1),
            )
            cls.ex_id = ex_id

            cls.uids = {}
            for uname, pw, role, fname, r_tid in (
                ("_ux7_sa", "Sa@2026", "super_admin", "UX7 Super Admin", None),
                ("_ux7_prin", "Prin@2026", "principal", "UX7 Principal", None),
                ("_ux7_off", "Off@2026", "office", "UX7 Office Admin", None),
                ("_ux7_tch", "Tch@2026", "teacher", "UX7 Teacher", cls.tid1),
                ("_ux7_stu", "Stu@2026", "student", "UX7 Student", None),
                ("_ux7_par", "Par@2026", "parent", "UX7 Parent", None),
            ):
                conn.execute(
                    "DELETE FROM users WHERE username=? OR (teacher_id IS NOT NULL AND teacher_id=?)",
                    (uname, r_tid),
                )
                cur = conn.execute(
                    "INSERT INTO users (username, password_hash, role, full_name, teacher_id, active, wing) VALUES (?, ?, ?, ?, ?, 1, 'all')",
                    (uname, dbm.hash_password(pw), role, fname, r_tid),
                )
                cls.uids[uname] = cur.lastrowid

            conn.execute(
                "INSERT INTO erp_student_accounts (user_id, student_id, linked_by) VALUES (?, ?, ?)",
                (cls.uids["_ux7_stu"], cls.sp1, cls.uids["_ux7_off"]),
            )
            g_id = conn.execute(
                "INSERT INTO erp_guardians (full_name, relation, user_id) VALUES ('UX7 Parent', 'Mother', ?)",
                (cls.uids["_ux7_par"],),
            ).lastrowid
            conn.execute(
                "INSERT INTO erp_student_guardians (student_id, guardian_id, relation, is_primary, is_verified) VALUES (?, ?, 'Mother', 1, 1)",
                (cls.sp1, g_id),
            )
            conn.commit()

    @classmethod
    def tearDownClass(cls):
        dbm.DB_PATH = cls.orig_db_path
        db_health.BACKUP_DIR = cls.orig_bkp_dir
        if cls.orig_vault_dir is not None:
            erp.VAULT_DIR = cls.orig_vault_dir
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

    def test_01_super_admin_system_health_audit_and_recovery_journey(self):
        ck = self._login("_ux7_sa", "Sa@2026", "super_admin")
        hdrs = {"Cookie": ck, "X-Requested-With": "fetch"}

        st, _, raw = invoke_http("GET", "/api/erp/dashboard/summary", headers={"Cookie": ck})
        self.assertEqual(st, 200)
        self.assertIn("system", json.loads(raw))

        st, _, raw = invoke_http("GET", "/api/erp/qa/readiness", headers={"Cookie": ck})
        self.assertEqual(st, 200)
        qa = json.loads(raw)
        self.assertTrue(qa["production_ready"])
        self.assertEqual(qa["csp_audit"]["violations"], [])

        self.assertEqual(invoke_http("GET", "/api/erp/permissions", headers={"Cookie": ck})[0], 200)
        self.assertEqual(invoke_http("GET", "/api/erp/audit-logs", headers={"Cookie": ck})[0], 200)

        st, _, raw = invoke_http("POST", "/api/erp/backups/bundles", {"label": "ux7_sa_check"}, hdrs)
        self.assertEqual(st, 200, raw)
        fname = json.loads(raw)["bundle"]["filename"]

        st_v, _, raw_v = invoke_http("POST", "/api/erp/backups/bundles/verify", {"filename": fname}, hdrs)
        self.assertEqual(st_v, 200, raw_v)
        self.assertTrue(json.loads(raw_v)["valid"])

    def test_02_principal_dashboard_timetable_and_circular_journey(self):
        ck = self._login("_ux7_prin", "Prin@2026", "principal")
        hdrs = {"Cookie": ck, "X-Requested-With": "fetch"}

        self.assertEqual(invoke_http("GET", "/api/erp/dashboard/summary", headers={"Cookie": ck})[0], 200)
        self.assertEqual(invoke_http("GET", "/api/timetable/validate", headers={"Cookie": ck})[0], 200)
        self.assertEqual(invoke_http("GET", "/api/v2/overview", headers={"Cookie": ck})[0], 200)
        self.assertEqual(invoke_http("GET", "/api/erp/timetable/health-bridge", headers={"Cookie": ck})[0], 200)

        st, _, raw = invoke_http("POST", "/api/erp/comm/announcements", {
            "category": "TEACHER_CIRCULAR",
            "audience": "ALL",
            "publish_status": "PUBLISHED",
            "title": "UX7 Parent-Teacher Meet",
            "title_as": "অভিভাৱক-শিক্ষক সভা",
            "body": "Saturday morning review meeting.",
        }, hdrs)
        self.assertEqual(st, 200, raw)
        self.assertEqual(json.loads(raw)["announcement"]["publish_status"], "PUBLISHED")

        st_x, _, x_bytes = invoke_http("GET", "/api/export/all", headers={"Cookie": ck})
        self.assertEqual(st_x, 200)
        self.assertGreater(len(x_bytes), 500)
        st_p, _, p_bytes = invoke_http("GET", "/api/export/pdf/all", headers={"Cookie": ck})
        self.assertEqual(st_p, 200)
        self.assertTrue(p_bytes.startswith(b"%PDF"))

    def test_03_office_admin_admission_finance_and_library_journey(self):
        ck = self._login("_ux7_off", "Off@2026", "office")
        hdrs = {"Cookie": ck, "X-Requested-With": "fetch"}

        self.assertEqual(invoke_http("GET", "/api/erp/dashboard/summary", headers={"Cookie": ck})[0], 200)

        st, _, raw = invoke_http("POST", "/api/erp/students", {
            "full_name": "UX7 Gitashree Das",
            "registration_no": "REG-UX7-01",
            "dob": "2012-07-10",
            "section_id": self.sec1,
            "roll_no": "799",
            "gender": "Female",
            "guardian_name": "Nabin Das",
            "guardian_phone": "9864112233",
            "guardian_relation": "Father",
        }, hdrs)
        self.assertEqual(st, 200, raw)
        stu_uid = json.loads(raw)["profile"]["student_uid"]

        st_s, _, raw_s = invoke_http("GET", f"/api/erp/students?q={stu_uid}", headers={"Cookie": ck})
        self.assertEqual(st_s, 200)
        self.assertTrue(any(r["student_uid"] == stu_uid for r in json.loads(raw_s)["items"]))

        st_f, _, raw_f = invoke_http("POST", "/api/erp/finance/funds", {
            "fund_name": "UX7 General Fund",
            "fund_code": "UX7-GF-01",
            "source_type": "SCHOOL_FUND",
            "opening_balance": 2000,
            "allocated_budget": 10000,
        }, hdrs)
        self.assertEqual(st_f, 200, raw_f)
        fid = json.loads(raw_f)["fund"]["id"]

        st_t, _, raw_t = invoke_http("POST", "/api/erp/finance/transactions", {
            "fund_id": fid,
            "txn_type": "GRANT_IN",
            "amount": 1500,
            "txn_date": "2026-09-15",
            "party_name": "Directorate of Secondary Education",
            "purpose": "Stationery & Lab Grant",
        }, hdrs)
        self.assertEqual(st_t, 200, raw_t)

        st_o, _, raw_o = invoke_http("POST", "/api/erp/office/records", {
            "record_type": "SMDC_MINUTE",
            "record_date": "2026-09-15",
            "language": "BILINGUAL",
            "subject": "UX7 Office Verification Record",
            "counterparty": "SMDC Committee",
            "body_text": "Verified admission and grant register.",
        }, hdrs)
        self.assertEqual(st_o, 200, raw_o)

    def test_04_teacher_scoped_portal_attendance_and_exams_journey(self):
        ck = self._login("_ux7_tch", "Tch@2026", "teacher")

        # Staff-only executive summary must reject teacher with 403
        self.assertEqual(invoke_http("GET", "/api/erp/dashboard/summary", headers={"Cookie": ck})[0], 403)

        st_ov, _, raw_ov = invoke_http("GET", "/api/erp/portal/teacher/overview", headers={"Cookie": ck})
        self.assertEqual(st_ov, 200, raw_ov)
        ov = json.loads(raw_ov)
        self.assertIn("assignments", ov)
        self.assertIn("timetable", ov)
        self.assertGreaterEqual(len(ov["assignments"]), 1)
        sec_for_tch = ov["assignments"][0]["section_id"]

        st_sec, _, _ = invoke_http("GET", f"/api/erp/portal/teacher/section/{sec_for_tch}/report", headers={"Cookie": ck})
        self.assertEqual(st_sec, 200)

        st_att, _, _ = invoke_http("GET", f"/api/erp/attendance/students/daily?section_id={self.sec1}&date=2026-09-01", headers={"Cookie": ck})
        self.assertEqual(st_att, 200)

        st_ex, _, _ = invoke_http("GET", "/api/erp/exams", headers={"Cookie": ck})
        self.assertEqual(st_ex, 200)

    def test_05_student_and_parent_portal_isolation_and_read_journey(self):
        stu_ck = self._login("_ux7_stu", "Stu@2026", "student")
        par_ck = self._login("_ux7_par", "Par@2026", "parent")

        # Student journey: timetable, attendance, results, notices; blocked from finance/admin
        self.assertEqual(invoke_http("GET", "/api/erp/dashboard/summary", headers={"Cookie": stu_ck})[0], 403)
        self.assertEqual(invoke_http("GET", "/api/erp/finance/overview", headers={"Cookie": stu_ck})[0], 403)
        st_s, _, raw_s = invoke_http("GET", "/api/erp/portal/student/overview", headers={"Cookie": stu_ck})
        self.assertEqual(st_s, 200, raw_s)
        s_ov = json.loads(raw_s)
        self.assertTrue(s_ov.get("linked"))
        self.assertIn("timetable", s_ov)
        self.assertIn("published_results", s_ov)

        # Parent journey: verified child overview, report card PDF, parent-teacher message
        self.assertEqual(invoke_http("GET", "/api/erp/dashboard/summary", headers={"Cookie": par_ck})[0], 403)
        st_p, _, raw_p = invoke_http("GET", f"/api/erp/portal/parent/overview?student_id={self.sp1}", headers={"Cookie": par_ck})
        self.assertEqual(st_p, 200, raw_p)
        p_ov = json.loads(raw_p)
        self.assertTrue(p_ov.get("linked"))

        st_pdf, _, pdf_bytes = invoke_http("GET", f"/api/erp/portal/parent/child/{self.sp1}/report-card/{self.ex_id}/pdf", headers={"Cookie": par_ck})
        self.assertEqual(st_pdf, 200)
        self.assertTrue(pdf_bytes.startswith(b"%PDF"))

        st_msg, _, raw_msg = invoke_http("POST", "/api/erp/portal/messages", {
            "student_id": self.sp1,
            "teacher_id": self.tid1,
            "subject": "Attendance Clarification",
            "message_text": "Kindly confirm Friday homework schedule.",
        }, {"Cookie": par_ck, "X-Requested-With": "fetch"})
        self.assertEqual(st_msg, 200, raw_msg)

    def test_06_all_static_assets_served_and_zero_csp_violations(self):
        st, _, raw = invoke_http("GET", "/")
        self.assertEqual(st, 200)
        html = raw.decode("utf-8")
        assets = re.findall(r'<script\s+src="([^"]+)"', html) + re.findall(r'<link\s+rel="stylesheet"\s+href="([^"]+)"', html)
        self.assertGreaterEqual(len(assets), 12)
        for path in assets:
            if path.startswith("http"):
                continue
            st_a, _, raw_a = invoke_http("GET", path)
            self.assertEqual(st_a, 200, f"Static asset {path} returned {st_a}")
            txt = raw_a.decode("utf-8")
            self.assertGreater(len(txt.strip()), 20)
            if path.endswith(".js"):
                for bad in ("onclick=", "onload=", "onerror=", "eval(", "javascript:"):
                    self.assertNotIn(bad, txt, f"CSP violation {bad} in {path}")


if __name__ == "__main__":
    unittest.main()
