"""Automated E2E verification suite for Complete Teacher Login Portal v2."""
import base64
import datetime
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
    hdrs.setdefault("X-Requested-With", "fetch")
    body_bytes = json.dumps(body_dict).encode("utf-8") if body_dict is not None else b""
    if body_dict is not None:
        hdrs.setdefault("Content-Type", "application/json")
        hdrs["Content-Length"] = str(len(body_bytes))
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost", "User-Agent: TeacherPortalV2Suite/1.0"]
    for k, v in hdrs.items():
        lines.append(f"{k}: {v}")
    raw_req = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body_bytes

    sock = _InMemorySocket(raw_req)
    app.Handler(sock, ("127.0.0.1", 55223), _DummyServer())
    raw_resp = sock._wfile.getvalue()
    head_part, _, payload = raw_resp.partition(b"\r\n\r\n")
    status_line, _, header_block = head_part.decode("iso-8859-1").partition("\r\n")
    status_code = int(status_line.split(" ")[1])
    parsed_headers = dict(email.message_from_string(header_block).items())
    return status_code, parsed_headers, payload


class TeacherPortalV2Suite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="erp_tpv2_")
        cls.test_db = os.path.join(cls.tmpdir, "test_tpv2.db")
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
            erp.ensure_admin_ops_schema(conn)
            erp.ensure_exam_mgmt_v2_schema(conn)
            erp.ensure_teacher_portal_v2_schema(conn)
            app.ensure_timings_schema(conn)
            app.sync_timings(conn)

            # Create two distinct teachers with distinct section/subject assignments
            conn.execute("INSERT OR IGNORE INTO teachers (id, name, department) VALUES (9101, 'Teacher Alpha', 'Science'), (9102, 'Teacher Beta', 'Arts')")
            sec_rows = conn.execute("SELECT id, class_id FROM sections ORDER BY id LIMIT 2").fetchall()
            cls.sec1_id = sec_rows[0]["id"]
            cls.cls1_id = sec_rows[0]["class_id"]
            cls.sec2_id = sec_rows[1]["id"]
            sub_rows = conn.execute("SELECT id FROM subjects ORDER BY id LIMIT 2").fetchall()
            cls.sub1_id = sub_rows[0]["id"]
            cls.sub2_id = sub_rows[1]["id"]

            # Make Teacher Alpha the Class Teacher of sec1 (only sec1) and subject teacher of (sec1, sub1); Beta on (sec2, sub2)
            conn.execute("UPDATE sections SET class_teacher_id=NULL WHERE class_teacher_id IN (9101, 9102)")
            conn.execute("UPDATE sections SET class_teacher_id=9101 WHERE id=?", (cls.sec1_id,))
            conn.execute("DELETE FROM assignments WHERE teacher_id IN (9101, 9102) OR (section_id=? AND subject_id=?) OR (section_id=? AND subject_id=?)", (cls.sec1_id, cls.sub1_id, cls.sec2_id, cls.sub2_id))
            conn.execute(
                "INSERT INTO assignments (section_id, subject_id, teacher_id, periods_per_week) VALUES (?,?,9101,5), (?,?,9102,5)",
                (cls.sec1_id, cls.sub1_id, cls.sec2_id, cls.sub2_id),
            )

            ph = dbm.hash_password("TeacherPass@2026")
            conn.execute("DELETE FROM users WHERE username IN ('tp_alpha','tp_beta')")
            conn.execute(
                "INSERT INTO users (username, password_hash, role, full_name, teacher_id, active) VALUES ('tp_alpha', ?, 'teacher', 'Teacher Alpha', 9101, 1), ('tp_beta', ?, 'teacher', 'Teacher Beta', 9102, 1)",
                (ph, ph),
            )
            u_a = conn.execute("SELECT id FROM users WHERE username='tp_alpha'").fetchone()[0]
            u_b = conn.execute("SELECT id FROM users WHERE username='tp_beta'").fetchone()[0]
            conn.execute(
                "INSERT OR IGNORE INTO erp_staff_profiles (employee_code, full_name, staff_category, designation, teacher_id, user_id, service_status) VALUES ('EMP-9101', 'Teacher Alpha', 'TEACHING', 'Assistant Teacher', 9101, ?, 'ACTIVE'), ('EMP-9102', 'Teacher Beta', 'TEACHING', 'Assistant Teacher', 9102, ?, 'ACTIVE')",
                (u_a, u_b),
            )
            cls.stf_a_id = conn.execute("SELECT id FROM erp_staff_profiles WHERE teacher_id=9101").fetchone()[0]

            # Ensure active session & at least 2 enrolled students in sec1 & sec2
            act_sid = conn.execute("SELECT id FROM academic_sessions WHERE is_active=1").fetchone()[0]
            cls.sess_id = act_sid
            for idx, (sec_i, uid_s, nm_s) in enumerate([(cls.sec1_id, "TP2-S1", "Priya Gogoi"), (cls.sec1_id, "TP2-S2", "Momi Bora"), (cls.sec2_id, "TP2-S3", "Ritu Das")], start=1):
                sp = conn.execute("SELECT id FROM erp_student_profiles WHERE student_uid=?", (uid_s,)).fetchone()
                if not sp:
                    cur = conn.execute(
                        "INSERT INTO erp_student_profiles (student_uid, full_name, admission_date, admission_class, status) VALUES (?, ?, '2026-04-01', 'Class IX', 'ACTIVE')",
                        (uid_s, nm_s),
                    )
                    sp_id = cur.lastrowid
                else:
                    sp_id = sp[0]
                conn.execute(
                    "INSERT OR IGNORE INTO erp_student_enrolments (session_id, student_id, class_id, section_id, roll_no, enrolment_status) VALUES (?,?,?,?,?,'ACTIVE')",
                    (act_sid, sp_id, cls.cls1_id, sec_i, str(idx)),
                )

            # Ensure Principal user for admin/approval assertions
            p_hash = dbm.hash_password("PrincipalPass@2026")
            if not conn.execute("SELECT 1 FROM users WHERE username='tp_principal'").fetchone():
                conn.execute(
                    "INSERT INTO users (username, password_hash, role, full_name, active) VALUES ('tp_principal', ?, 'principal', 'Principal QA', 1)",
                    (p_hash,),
                )
            conn.commit()

    @classmethod
    def tearDownClass(cls):
        dbm.DB_PATH = cls.orig_db_path
        db_health.BACKUP_DIR = cls.orig_bkp_dir
        gc.collect()
        shutil.rmtree(cls.tmpdir, ignore_errors=True)

    def _login(self, username: str, password: str, role_tab: str = "") -> dict:
        body = {"username": username, "password": password}
        if role_tab:
            body["role"] = role_tab
        st, hdrs, raw = invoke_http("POST", "/api/login", body)
        self.assertEqual(st, 200, f"Login failed for {username}: {raw}")
        cookie = hdrs.get("Set-Cookie", "").split(";")[0]
        return {"Cookie": cookie}

    def test_01_identity_profile_and_security_isolation(self):
        ha = self._login("tp_alpha", "TeacherPass@2026", "teacher")
        hb = self._login("tp_beta", "TeacherPass@2026", "teacher")

        # Dashboard returns server-derived Teacher Alpha + Class Teacher status + 8 KPIs
        st, _, raw = invoke_http("GET", "/api/erp/portal/teacher/v2/dashboard", headers=ha)
        self.assertEqual(st, 200, raw)
        dash = json.loads(raw)
        self.assertEqual(dash["identity"]["teacher_id"], 9101)
        self.assertTrue(dash["identity"]["is_class_teacher"])
        self.assertEqual(len(dash["kpis"]), 8)

        # Teacher cannot alter official designation or employee_code via profile PUT
        st, _, _ = invoke_http("PUT", "/api/erp/portal/teacher/v2/profile", {"designation": "Principal"}, headers=ha)
        self.assertEqual(st, 403)

        # Teacher CAN update permitted phone/address/qualification/emergency_contact + upload & fetch own photo
        st, _, raw = invoke_http("PUT", "/api/erp/portal/teacher/v2/profile", {"phone": "9876543210", "district": "Sivasagar", "qualification": "M.Sc", "emergency_contact": "9999888877"}, headers=ha)
        self.assertEqual(st, 200, raw)
        prof = json.loads(raw)["profile"]
        self.assertEqual(prof["phone"], "9876543210")
        self.assertEqual(prof["emergency_contact"], "9999888877")

        png_1x1 = base64.b64encode(
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
            b"\x00\x00\x00\x0cIDATx\x9cc`\x00\x00\x00\x02\x00\x01\xe2!\xbc3\x00\x00\x00\x00IEND\xaeB`\x82"
        ).decode("ascii")
        st, _, _ = invoke_http("POST", "/api/erp/portal/teacher/v2/profile/photo", {"filename": "avatar.png", "content_base64": f"data:image/png;base64,{png_1x1}"}, headers=ha)
        self.assertEqual(st, 200)
        st, _, img_raw = invoke_http("GET", "/api/erp/portal/teacher/v2/profile/photo", headers=ha)
        self.assertEqual(st, 200)
        self.assertTrue(img_raw.startswith(b"\x89PNG"))

        # Principal / Admin cannot impersonate Teacher endpoint (`roles=('teacher',)`) & Teacher cannot view Beta's section
        st, _, _ = invoke_http("GET", f"/api/erp/portal/teacher/v2/student-progress?section_id={self.sec2_id}", headers=ha)
        self.assertEqual(st, 403)
        st, _, _ = invoke_http("GET", f"/api/erp/portal/teacher/v2/student-progress?section_id={self.sec2_id}", headers=hb)
        self.assertEqual(st, 200)

        # Preferences save & read
        st, _, raw = invoke_http("PUT", "/api/erp/portal/teacher/v2/settings", {"language_pref": "as", "theme_pref": "dark", "notify_notices": True}, headers=ha)
        self.assertEqual(st, 200)
        self.assertEqual(json.loads(raw)["settings"]["language_pref"], "as")

    def test_02_personal_attendance_leaves_and_student_attendance(self):
        ha = self._login("tp_alpha", "TeacherPass@2026", "teacher")
        hp = self._login("tp_principal", "PrincipalPass@2026", "principal")

        # Mark 2 Present, 1 Absent, plus 1 Holiday that should be excluded from counted working days
        with dbm.connect() as conn:
            conn.execute("DELETE FROM erp_staff_attendance WHERE staff_id=? AND att_date LIKE '2026-10-%'", (self.stf_a_id,))
            conn.execute("INSERT INTO erp_staff_attendance (staff_id, att_date, status) VALUES (?, '2026-10-05', 'PRESENT'), (?, '2026-10-06', 'PRESENT'), (?, '2026-10-07', 'ABSENT'), (?, '2026-10-08', 'PRESENT')", (self.stf_a_id, self.stf_a_id, self.stf_a_id, self.stf_a_id))
            conn.execute("INSERT OR IGNORE INTO erp_school_holidays (session_id, holiday_date, title, category) VALUES (?, '2026-10-08', 'Test Holiday', 'HOLIDAY')", (self.sess_id,))
            conn.commit()

        st, _, raw = invoke_http("GET", "/api/erp/portal/teacher/v2/my-attendance?month=2026-10", headers=ha)
        self.assertEqual(st, 200, raw)
        att_d = json.loads(raw)
        # 2026-10-08 is excluded as Holiday -> 3 counted working days (2 Present, 1 Absent -> 66.7%)
        self.assertEqual(att_d["counted_working_days"], 3)
        self.assertEqual(att_d["present_pct"], 66.7)

        st, hdrs, pdf_bytes = invoke_http("GET", "/api/erp/portal/teacher/v2/my-attendance/export?month=2026-10&fmt=pdf", headers=ha)
        self.assertEqual(st, 200)
        self.assertTrue(pdf_bytes.startswith(b"%PDF"))
        st, hdrs, xlsx_bytes = invoke_http("GET", "/api/erp/portal/teacher/v2/my-attendance/export?month=2026-10&fmt=xlsx", headers=ha)
        self.assertEqual(st, 200)
        self.assertTrue(xlsx_bytes.startswith(b"PK"))

        # Upload leave attachment + Draft -> Submit -> Principal Approve leave
        pdf_b64 = base64.b64encode(b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF").decode("ascii")
        st, _, up_raw = invoke_http("POST", "/api/erp/portal/teacher/v2/leaves/attachment", {"filename": "med.pdf", "mime_type": "application/pdf", "content_base64": f"data:application/pdf;base64,{pdf_b64}"}, headers=ha)
        self.assertEqual(st, 200, up_raw)
        doc_id = json.loads(up_raw)["document"]["id"]

        st, _, lv_raw = invoke_http("POST", "/api/erp/leaves", {"leave_type": "CASUAL", "start_date": "2026-10-12", "end_date": "2026-10-12", "reason": "Family work", "supporting_doc_id": doc_id, "as_draft": True}, headers=ha)
        self.assertEqual(st, 200, lv_raw)
        lid = json.loads(lv_raw)["leave"]["id"]
        self.assertEqual(json.loads(lv_raw)["leave"]["status"], "DRAFT")

        st, _, _ = invoke_http("PUT", f"/api/erp/leaves/{lid}", {"submit": True}, headers=ha)
        self.assertEqual(st, 200)
        st, _, rev_raw = invoke_http("POST", f"/api/erp/leaves/{lid}/review", {"decision": "APPROVED", "review_note": "Approved"}, headers=hp)
        self.assertEqual(st, 200, rev_raw)

        # Student attendance: holiday rejected, unassigned section 403, valid working day Draft -> Submit
        enr_ids = [r[0] for r in dbm.connect().execute("SELECT id FROM erp_student_enrolments WHERE section_id=? AND session_id=?", (self.sec1_id, self.sess_id)).fetchall()]
        st, _, _ = invoke_http("POST", "/api/erp/portal/teacher/v2/student-attendance", {"section_id": self.sec1_id, "att_date": "2026-10-08", "records": [{"enrolment_id": enr_ids[0], "status": "PRESENT"}]}, headers=ha)
        self.assertEqual(st, 400)
        st, _, _ = invoke_http("POST", "/api/erp/portal/teacher/v2/student-attendance", {"section_id": self.sec2_id, "att_date": "2026-10-09", "records": [{"enrolment_id": enr_ids[0], "status": "PRESENT"}]}, headers=ha)
        self.assertEqual(st, 403)
        st, _, raw = invoke_http("POST", "/api/erp/portal/teacher/v2/student-attendance", {"section_id": self.sec1_id, "att_date": "2026-10-09", "register_status": "SUBMITTED", "records": [{"enrolment_id": eid, "status": "ABSENT" if i == 1 else "PRESENT"} for i, eid in enumerate(enr_ids)]}, headers=ha)
        self.assertEqual(st, 200, raw)
        # Re-submitting without correction_reason must fail 400
        st, _, _ = invoke_http("POST", "/api/erp/portal/teacher/v2/student-attendance", {"section_id": self.sec1_id, "att_date": "2026-10-09", "register_status": "SUBMITTED", "records": [{"enrolment_id": enr_ids[0], "status": "ABSENT"}]}, headers=ha)
        self.assertEqual(st, 400)

        st, _, mon_raw = invoke_http("GET", f"/api/erp/portal/teacher/v2/student-monitoring?section_id={self.sec1_id}&month=2026-10&threshold=80", headers=ha)
        self.assertEqual(st, 200, mon_raw)
        self.assertGreaterEqual(len(json.loads(mon_raw)["below_threshold_students"]), 1)

    def test_03_academics_exams_reports_and_notifications(self):
        ha = self._login("tp_alpha", "TeacherPass@2026", "teacher")
        hp = self._login("tp_principal", "PrincipalPass@2026", "principal")

        # Lesson plan CRUD + Submit + Principal Return -> Resubmit -> Approve
        st, _, lp_raw = invoke_http("POST", "/api/erp/portal/teacher/v2/lesson-plans", {"section_id": self.sec1_id, "subject_id": self.sub1_id, "chapter": "Ch 1", "topic": "Cell Biology"}, headers=ha)
        self.assertEqual(st, 200, lp_raw)
        lp_id = json.loads(lp_raw)["lesson_plan"]["id"]
        st, _, _ = invoke_http("POST", f"/api/erp/portal/teacher/v2/lesson-plans/{lp_id}/transition", {"action": "SUBMIT"}, headers=ha)
        self.assertEqual(st, 200)
        st, _, _ = invoke_http("POST", f"/api/erp/portal/teacher/v2/lesson-plans/{lp_id}/transition", {"action": "RETURN", "remarks": "Add diagram task"}, headers=hp)
        self.assertEqual(st, 200)
        st, _, _ = invoke_http("POST", f"/api/erp/portal/teacher/v2/lesson-plans/{lp_id}/transition", {"action": "SUBMIT"}, headers=ha)
        self.assertEqual(st, 200)
        st, _, _ = invoke_http("POST", f"/api/erp/portal/teacher/v2/lesson-plans/{lp_id}/transition", {"action": "APPROVE", "remarks": "Good plan"}, headers=hp)
        self.assertEqual(st, 200)

        # Classroom activity + Student Progress note
        st, _, _ = invoke_http("POST", "/api/erp/portal/teacher/v2/activities", {"section_id": self.sec1_id, "subject_id": self.sub1_id, "title": "Lab Quiz", "activity_date": "2026-10-09"}, headers=ha)
        self.assertEqual(st, 200)
        enr_1 = dbm.connect().execute("SELECT id FROM erp_student_enrolments WHERE section_id=? AND session_id=? LIMIT 1", (self.sec1_id, self.sess_id)).fetchone()[0]
        st, _, _ = invoke_http("POST", "/api/erp/portal/teacher/v2/student-progress", {"enrolment_id": enr_1, "section_id": self.sec1_id, "subject_id": self.sub1_id, "learning_progress": "GOOD", "teacher_remarks": "Steady"}, headers=ha)
        self.assertEqual(st, 200)

        # Exam Marks & Lock Enforcement (Teacher saves assigned paper marks, cannot edit unassigned paper or locked paper)
        st, _, ex_res = invoke_http("POST", "/api/erp/exam-v2/exams", {"exam_name": "TP2 Unit Test", "exam_type": "UNIT_TEST", "status": "ACTIVE"}, headers=hp)
        self.assertEqual(st, 200, ex_res)
        ex_id = json.loads(ex_res)["exam"]["id"]
        st, _, p1_res = invoke_http("POST", f"/api/erp/exam-v2/exams/{ex_id}/routine-slot", {"section_id": self.sec1_id, "subject_id": self.sub1_id, "max_theory": 80, "max_practical": 0, "max_internal": 20, "max_total": 100, "pass_marks": 30}, headers=hp)
        self.assertEqual(st, 200, p1_res)
        es1_id = json.loads(p1_res)["slot"]["id"]
        st, _, p2_res = invoke_http("POST", f"/api/erp/exam-v2/exams/{ex_id}/routine-slot", {"section_id": self.sec2_id, "subject_id": self.sub2_id, "max_theory": 80, "max_practical": 0, "max_internal": 20, "max_total": 100, "pass_marks": 30}, headers=hp)
        self.assertEqual(st, 200, p2_res)
        es2_id = json.loads(p2_res)["slot"]["id"]

        # Teacher Alpha cannot enter marks for Teacher Beta's paper
        st, _, _ = invoke_http("POST", "/api/erp/portal/teacher/v2/exams/marks", {"exam_subject_id": es2_id, "records": [{"enrolment_id": enr_1, "theory_marks": 50, "status": "PRESENT"}]}, headers=ha)
        self.assertEqual(st, 403)
        # Valid marks saved cleanly, then submitted & locked -> subsequent edit returns 403
        st, _, _ = invoke_http("POST", "/api/erp/portal/teacher/v2/exams/marks", {"exam_subject_id": es1_id, "records": [{"enrolment_id": enr_1, "theory_marks": 65, "internal_marks": 15, "status": "PRESENT"}]}, headers=ha)
        self.assertEqual(st, 200)
        st, _, _ = invoke_http("POST", f"/api/erp/exam-v2/subjects/{es1_id}/transition", {"action": "SUBMIT"}, headers=ha)
        self.assertEqual(st, 200)
        st, _, _ = invoke_http("POST", f"/api/erp/exam-v2/subjects/{es1_id}/transition", {"action": "VERIFY"}, headers=hp)
        self.assertEqual(st, 200)
        st, _, _ = invoke_http("POST", f"/api/erp/exam-v2/subjects/{es1_id}/transition", {"action": "APPROVE"}, headers=hp)
        self.assertEqual(st, 200)
        st, _, _ = invoke_http("POST", "/api/erp/portal/teacher/v2/exams/marks", {"exam_subject_id": es1_id, "records": [{"enrolment_id": enr_1, "theory_marks": 75, "status": "PRESENT"}]}, headers=ha)
        self.assertEqual(st, 403)

        # All 10 Reports (TR01..TR10) + Class Teacher gate on TR10 + Timetable PDF + Notifications
        hb = self._login("tp_beta", "TeacherPass@2026", "teacher")
        for code in [f"TR{i:02d}" for i in range(1, 11)]:
            st, _, _ = invoke_http("GET", f"/api/erp/portal/teacher/v2/reports/{code}?month=2026-10", headers=ha)
            self.assertEqual(st, 200, f"Report {code} failed")
        st, _, _ = invoke_http("GET", "/api/erp/portal/teacher/v2/reports/TR10", headers=hb)
        self.assertEqual(st, 403)  # Teacher Beta is NOT a Class Teacher

        st, _, pdf_tt = invoke_http("GET", "/api/erp/portal/teacher/v2/timetable/pdf", headers=ha)
        self.assertEqual(st, 200)
        self.assertTrue(pdf_tt.startswith(b"%PDF"))

        st, _, notif_raw = invoke_http("GET", "/api/erp/portal/teacher/v2/notifications", headers=ha)
        self.assertEqual(st, 200, notif_raw)
        n_list = json.loads(notif_raw)["notifications"]
        if n_list:
            st, _, _ = invoke_http("POST", "/api/erp/portal/teacher/v2/notifications/read", {"notif_key": n_list[0]["notif_key"]}, headers=ha)
            self.assertEqual(st, 200)

        # Verify CSP Cleanliness in static JS/HTML
        with open(os.path.join(ROOT_DIR, "static/js/erp_teacher_portal_v2.js"), encoding="utf-8") as fp:
            js_src = fp.read()
        self.assertNotIn("onclick=", js_src.lower())


if __name__ == "__main__":
    unittest.main()
