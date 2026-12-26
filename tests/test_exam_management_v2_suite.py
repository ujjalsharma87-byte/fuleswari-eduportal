"""Automated E2E verification suite for Complete Examination Management Module v2."""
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
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost", "User-Agent: ExamV2SuiteAgent/1.0"]
    for k, v in hdrs.items():
        lines.append(f"{k}: {v}")
    raw_req = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body_bytes

    sock = _InMemorySocket(raw_req)
    app.Handler(sock, ("127.0.0.1", 55222), _DummyServer())
    raw_resp = sock._wfile.getvalue()
    head_part, _, payload = raw_resp.partition(b"\r\n\r\n")
    status_line, _, header_block = head_part.decode("iso-8859-1").partition("\r\n")
    status_code = int(status_line.split(" ")[1])
    parsed_headers = dict(email.message_from_string(header_block).items())
    return status_code, parsed_headers, payload


class ExamManagementV2Suite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="erp_exv2_")
        cls.test_db = os.path.join(cls.tmpdir, "test_exv2.db")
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
            erp.ensure_pm_poshan_v2_schema(conn)
            erp.ensure_hs_results_schema(conn)
            erp.ensure_exam_mgmt_v2_schema(conn)
            app.ensure_timings_schema(conn)
            app.sync_timings(conn)

            # Ensure active enrolments exist for testing seating/marks/tabulation cleanly
            sid = conn.execute("SELECT id FROM academic_sessions WHERE is_active=1").fetchone()[0]
            sec = conn.execute("SELECT id, class_id FROM sections ORDER BY id LIMIT 1").fetchone()
            subs = conn.execute("SELECT id FROM subjects ORDER BY id LIMIT 2").fetchall()
            cls.sec_id = sec[0]
            cls.sub_ids = [r[0] for r in subs]
            cls.enrol_ids = []
            for idx in range(1, 4):
                uid = f"FGHS-EXV2-{idx:03d}"
                conn.execute(
                    "INSERT OR IGNORE INTO erp_student_profiles (student_uid, full_name, gender) VALUES (?,?,?)",
                    (uid, f"Exam Test Student {idx}", "Female"),
                )
                pid = conn.execute("SELECT id FROM erp_student_profiles WHERE student_uid=?", (uid,)).fetchone()[0]
                conn.execute(
                    "INSERT OR IGNORE INTO erp_student_enrolments (student_id, session_id, class_id, section_id, roll_no, enrolment_status) VALUES (?,?,?,?,?,'ACTIVE')",
                    (pid, sid, sec[1], sec[0], str(80 + idx)),
                )
                eid = conn.execute("SELECT id FROM erp_student_enrolments WHERE student_id=? AND session_id=?", (pid, sid)).fetchone()[0]
                cls.enrol_ids.append(eid)

            asg = conn.execute("SELECT teacher_id FROM assignments WHERE section_id=? AND subject_id=?", (sec[0], subs[0][0])).fetchone()
            t_for_user = asg[0] if asg else None
            if not t_for_user:
                t1 = conn.execute("SELECT id FROM teachers ORDER BY id LIMIT 1").fetchone()
                if t1 and subs:
                    t_for_user = t1[0]
                    conn.execute(
                        "INSERT INTO assignments (section_id, subject_id, teacher_id, periods_per_week) VALUES (?,?,?,5)",
                        (sec[0], subs[0][0], t_for_user),
                    )

            for uname, pw, role, fname, tid in (
                ("_ex_prin", "Prin@2026", "principal", "Exam Principal", None),
                ("_ex_acad", "Acad@2026", "academic", "Exam Coordinator", None),
                ("_ex_off", "Off@2026", "office", "Exam Office", None),
                ("_ex_tch", "Tch@2026", "teacher", "Exam Teacher", t_for_user),
                ("_ex_aud", "Aud@2026", "auditor", "Exam Auditor", None),
            ):
                conn.execute(
                    "DELETE FROM users WHERE username=? OR (teacher_id IS NOT NULL AND teacher_id=?)",
                    (uname, tid),
                )
                conn.execute(
                    "INSERT INTO users (username, password_hash, role, full_name, teacher_id, active, wing) VALUES (?, ?, ?, ?, ?, 1, 'all')",
                    (uname, dbm.hash_password(pw), role, fname, tid),
                )
            conn.commit()

    @classmethod
    def tearDownClass(cls):
        dbm.DB_PATH = cls.orig_db_path
        db_health.BACKUP_DIR = cls.orig_bkp_dir
        gc.collect()
        shutil.rmtree(cls.tmpdir, ignore_errors=True)

    def _login(self, username: str, password: str, role: str) -> str:
        st, hdrs, body = invoke_http("POST", "/api/login", {"username": username, "password": password, "role": role}, {"X-Requested-With": "fetch"})
        self.assertEqual(st, 200, f"Login failed for {username}: {body.decode('utf-8', 'ignore')}")
        return hdrs.get("Set-Cookie", "").split(";")[0]

    def _req(self, cookie: str, method: str, path: str, body: dict | None = None):
        st, rh, raw = invoke_http(method, path, body, {"Cookie": cookie, "X-Requested-With": "fetch"})
        parsed = None
        if raw and (rh.get("Content-Type", "").startswith("application/json") or raw.startswith(b"{")):
            try:
                parsed = json.loads(raw.decode("utf-8"))
            except Exception:
                parsed = None
        return st, rh, raw, parsed

    def test_01_exam_setup_routine_conflicts_and_publish(self):
        c_acad = self._login("_ex_acad", "Acad@2026", "academic")
        st, _, _, cat = self._req(c_acad, "GET", "/api/erp/exam-v2/catalogs")
        self.assertEqual(st, 200)
        self.assertGreaterEqual(len(cat["exam_types"]), 11)
        self.assertGreaterEqual(len(cat["reports"]), 28)

        # Create HS_FINAL_PREP exam
        st, _, _, ex_res = self._req(c_acad, "POST", "/api/erp/exam-v2/exams", {
            "exam_name": "HS Prep 2026 Test",
            "exam_type": "HS_FINAL_PREP",
            "start_date": "2026-10-10",
            "end_date": "2026-10-20",
        })
        self.assertEqual(st, 200, ex_res)
        self.__class__.exam_id = ex_res["exam"]["id"]

        # Schedule two subjects at the EXACT SAME date & time -> Conflict detected & Publish blocked!
        self._req(c_acad, "POST", f"/api/erp/exam-v2/exams/{self.exam_id}/routine-slot", {
            "section_id": self.sec_id, "subject_id": self.sub_ids[0],
            "exam_date": "2026-10-12", "start_time": "09:30", "end_time": "12:30", "room_no": "Room 101",
            "max_theory": 70, "max_practical": 30, "max_internal": 0, "pass_marks": 30,
        })
        self._req(c_acad, "POST", f"/api/erp/exam-v2/exams/{self.exam_id}/routine-slot", {
            "section_id": self.sec_id, "subject_id": self.sub_ids[1],
            "exam_date": "2026-10-12", "start_time": "09:30", "end_time": "12:30", "room_no": "Room 101",
            "max_theory": 80, "max_practical": 0, "max_internal": 20, "pass_marks": 30,
        })
        st, _, _, val = self._req(c_acad, "GET", f"/api/erp/exam-v2/exams/{self.exam_id}/routine/validate")
        self.assertEqual(st, 200)
        self.assertFalse(val["valid"])
        self.assertTrue(any(c["type"] == "CLASS_TIME_CLASH" for c in val["conflicts"]))

        st_pub_bad, _, _, _ = self._req(c_acad, "POST", f"/api/erp/exam-v2/exams/{self.exam_id}/routine/publish", {})
        self.assertEqual(st_pub_bad, 400)

        # Resolve clash -> Publish routine v1
        self._req(c_acad, "POST", f"/api/erp/exam-v2/exams/{self.exam_id}/routine-slot", {
            "section_id": self.sec_id, "subject_id": self.sub_ids[1],
            "exam_date": "2026-10-14", "start_time": "09:30", "end_time": "12:30", "room_no": "Room 102",
            "max_theory": 80, "max_practical": 0, "max_internal": 20, "pass_marks": 30,
        })
        st_pub, _, _, pub = self._req(c_acad, "POST", f"/api/erp/exam-v2/exams/{self.exam_id}/routine/publish", {"notes": "v1"})
        self.assertEqual(st_pub, 200)
        self.assertEqual(pub["version_no"], 1)

    def test_02_seat_plan_and_8_type_duties(self):
        c_off = self._login("_ex_off", "Off@2026", "office")
        eid = self.__class__.exam_id

        # Generate alternate-seat plan
        st, _, _, gs = self._req(c_off, "POST", f"/api/erp/exam-v2/exams/{eid}/seat-plan/generate", {
            "section_ids": [self.sec_id], "room_nos": ["Room 101", "Room 102"], "arrangement_mode": "ALTERNATE_SEAT",
        })
        self.assertEqual(st, 200, gs)
        self.assertTrue(gs["validation"]["valid"])
        self.assertEqual(gs["validation"]["unassigned_count"], 0)
        seat_id = gs["seating"][0]["id"]

        # Manual seat move
        st_mv, _, _, _ = self._req(c_off, "POST", f"/api/erp/exam-v2/seat-plan/{seat_id}", {"room_no": "Room 103", "seat_no": "Room 103-R1C1"})
        self.assertEqual(st_mv, 200)

        # Duty auto-allocate & manual 8-type role
        st_au, _, _, au = self._req(c_off, "POST", f"/api/erp/exam-v2/exams/{eid}/duties/auto-allocate", {})
        self.assertEqual(st_au, 200, au)

        # Control room duty at different time
        st, _, _, cat = self._req(c_off, "GET", "/api/erp/exam-v2/catalogs")
        t_id = cat["teachers"][0]["id"]
        st_d, _, _, dy = self._req(c_off, "POST", f"/api/erp/exam-v2/exams/{eid}/duties", {
            "teacher_id": t_id, "role_type": "CHIEF_INVIGILATOR", "duty_date": "2026-10-18",
            "start_time": "09:30", "end_time": "12:30", "room_no": "Room 101",
        })
        self.assertEqual(st_d, 200, dy)
        # Simultaneous duty clash MUST fail
        st_dc, _, _, _ = self._req(c_off, "POST", f"/api/erp/exam-v2/exams/{eid}/duties", {
            "teacher_id": t_id, "role_type": "CONTROL_ROOM", "duty_date": "2026-10-18",
            "start_time": "10:00", "end_time": "12:00", "room_no": "Room 102",
        })
        self.assertEqual(st_dc, 400)

    def test_03_marks_workflow_grace_tabulation_analytics_and_28_reports(self):
        c_tch = self._login("_ex_tch", "Tch@2026", "teacher")
        c_acad = self._login("_ex_acad", "Acad@2026", "academic")
        c_prin = self._login("_ex_prin", "Prin@2026", "principal")
        c_aud = self._login("_ex_aud", "Aud@2026", "auditor")
        eid = self.__class__.exam_id

        st, _, _, tab0 = self._req(c_acad, "GET", f"/api/erp/exam-v2/exams/{eid}/tabulation")
        self.assertEqual(st, 200)
        es_list = tab0["papers"]
        es1 = next(p["id"] for p in es_list if p["subject_id"] == self.sub_ids[0])
        es2 = next(p["id"] for p in es_list if p["subject_id"] == self.sub_ids[1])

        # Fetch section students from marks sheet
        st, _, _, ms1 = self._req(c_tch, "GET", f"/api/erp/exams/subjects/{es1}/marks")
        self.assertEqual(st, 200)
        enrols = [r["enrolment_id"] for r in ms1["items"]]

        # Enter marks for all active students on paper 1 (by Teacher) and paper 2 (by Coordinator)
        recs1 = [{"enrolment_id": enr, "status": "PRESENT", "theory_marks": 55 - i * 15, "practical_marks": 25 - i * 5, "internal_marks": 0} for i, enr in enumerate(enrols)]
        self.assertEqual(self._req(c_tch, "POST", f"/api/erp/exams/subjects/{es1}/marks", {"records": recs1})[0], 200)
        recs2 = [{"enrolment_id": enr, "status": "PRESENT", "theory_marks": 60 - i * 15, "practical_marks": 0, "internal_marks": 18} for i, enr in enumerate(enrols)]
        self.assertEqual(self._req(c_acad, "POST", f"/api/erp/exams/subjects/{es2}/marks", {"records": recs2})[0], 200)

        # Marks workflow: Teacher SUBMIT -> Coordinator VERIFY -> Principal APPROVE & LOCK
        self.assertEqual(self._req(c_tch, "POST", f"/api/erp/exam-v2/subjects/{es1}/transition", {"action": "SUBMIT"})[0], 200)
        self.assertEqual(self._req(c_acad, "POST", f"/api/erp/exam-v2/subjects/{es1}/transition", {"action": "VERIFY"})[0], 200)
        self.assertEqual(self._req(c_acad, "POST", f"/api/erp/exam-v2/subjects/{es1}/transition", {"action": "APPROVE"})[0], 403)
        self.assertEqual(self._req(c_prin, "POST", f"/api/erp/exam-v2/subjects/{es1}/transition", {"action": "APPROVE"})[0], 200)

        # Principal awards Grace Marks to a student + check Analytics
        st, _, _, ms_after = self._req(c_prin, "GET", f"/api/erp/exams/subjects/{es1}/marks")
        mid_target = ms_after["items"][0]["mark_id"]
        st_gr, _, _, _ = self._req(c_prin, "POST", f"/api/erp/exam-v2/marks/{mid_target}/grace", {"grace_marks": 2, "reason": "Board moderation rule"})
        self.assertEqual(st_gr, 200)

        # Tabulation & Statistical Analytics
        st_tb, _, _, tab = self._req(c_prin, "GET", f"/api/erp/exam-v2/exams/{eid}/tabulation")
        self.assertEqual(st_tb, 200)
        self.assertGreaterEqual(len(tab["tabulation"]), 3)
        st_an, _, _, an = self._req(c_prin, "GET", f"/api/erp/exam-v2/exams/{eid}/analytics")
        self.assertEqual(st_an, 200)
        self.assertIn("median_pct", an)

        # Bulk versioned Report Cards + Booklet PDF
        st_rc, _, _, rc_g = self._req(c_prin, "POST", f"/api/erp/exam-v2/exams/{eid}/report-cards/generate", {"teacher_remarks": "Good"})
        self.assertEqual(st_rc, 200)
        self.assertGreaterEqual(rc_g["generated"], 3)
        st_bp, _, raw_bp, _ = self._req(c_prin, "GET", f"/api/erp/exam-v2/exams/{eid}/report-cards/bulk-pdf")
        self.assertEqual(st_bp, 200)
        self.assertTrue(raw_bp.startswith(b"%PDF"))

        # Validate & Publish Results
        self.assertEqual(self._req(c_prin, "POST", f"/api/erp/exam-v2/exams/{eid}/results/transition", {"action": "PUBLISH"})[0], 200)

        # All 28 Examination Reports EXR01..EXR28 + PDF/XLSX/CSV export
        for i in range(1, 29):
            rc = f"EXR{i:02d}"
            stp, _, _, pk = self._req(c_aud, "GET", f"/api/erp/exam-v2/reports/{rc}?exam_id={eid}")
            self.assertEqual(stp, 200, f"Report {rc} failed: {pk}")

        for qs, sig in (("fmt=pdf&orientation=landscape", b"%PDF"), ("fmt=pdf&orientation=portrait", b"%PDF"), ("fmt=xlsx", b"PK")):
            ste, _, rawe, _ = self._req(c_aud, "GET", f"/api/erp/exam-v2/reports/EXR13/export?exam_id={eid}&{qs}")
            self.assertEqual(ste, 200)
            self.assertTrue(rawe.startswith(sig))

        # Auditor cannot mutate + CSP clean
        self.assertEqual(self._req(c_aud, "POST", "/api/erp/exam-v2/exams", {"exam_name": "Blocked"})[0], 403)
        with dbm.connect() as conn:
            rep = erp.get_deployment_readiness_report(conn)
            self.assertEqual(len(rep["csp_audit"]["violations"]), 0, rep["csp_audit"])


if __name__ == "__main__":
    unittest.main()
