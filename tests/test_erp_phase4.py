"""Automated verification suite for Phase 4: Attendance & Leave (Modules E, F & ERP-006)."""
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
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost", "User-Agent: Phase4TestAgent/1.0"]
    for k, v in hdrs.items():
        lines.append(f"{k}: {v}")
    raw_req = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body_bytes

    sock = _InMemorySocket(raw_req)
    app.Handler(sock, ("127.0.0.1", 55004), _DummyServer())
    raw_resp = sock._wfile.getvalue()
    head_part, _, payload = raw_resp.partition(b"\r\n\r\n")
    status_line, _, header_block = head_part.decode("iso-8859-1").partition("\r\n")
    status_code = int(status_line.split(" ")[1])
    parsed_headers = dict(email.message_from_string(header_block).items())
    return status_code, parsed_headers, payload


class ErpPhase4AttendanceSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="erp_p4_")
        cls.test_db = os.path.join(cls.tmpdir, "test_att.db")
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
            erp.ensure_attendance_schema(conn)
            app.ensure_timings_schema(conn)
            app.sync_timings(conn)

            # Pick a teacher with Monday timetable slots & section assignment
            tt_row = conn.execute(
                "SELECT tt.teacher_id, tt.section_id FROM timetable tt WHERE tt.day=0 ORDER BY tt.id LIMIT 1"
            ).fetchone()
            cls.assigned_tid = tt_row["teacher_id"]
            cls.sec1 = tt_row["section_id"]
            cls.sec2 = conn.execute(
                "SELECT id FROM sections WHERE id != ? AND id NOT IN (SELECT section_id FROM assignments WHERE teacher_id=?) AND COALESCE(class_teacher_id, -1) != ? LIMIT 1",
                (cls.sec1, cls.assigned_tid, cls.assigned_tid),
            ).fetchone()["id"]

            for uname, pw, role, fname, tid in (
                ("_p4_prin", "Prin@2026", "principal", "P4 Principal", None),
                ("_p4_off", "Office@2026", "office", "P4 Office", None),
                ("_p4_aud", "Audit@2026", "auditor", "P4 Auditor", None),
                ("_p4_tch", "Teach@2026", "teacher", "P4 Teacher", cls.assigned_tid),
            ):
                conn.execute("DELETE FROM users WHERE username=? OR (teacher_id IS NOT NULL AND teacher_id=?)", (uname, tid))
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
        st, hdrs, body = invoke_http(
            "POST", "/api/login",
            {"username": username, "password": password, "role": role},
            {"X-Requested-With": "fetch"},
        )
        self.assertEqual(st, 200, f"Login failed for {username}: {body!r}")
        return (hdrs.get("Set-Cookie") or "").split(";")[0]

    def test_01_migration_006_schema_and_sections(self):
        with dbm.connect() as conn:
            erp.ensure_attendance_schema(conn)
            erp.ensure_attendance_schema(conn)
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
            migs = {r[0] for r in conn.execute("SELECT version FROM schema_migrations").fetchall()}
            self.assertIn("006_erp_attendance_leave", migs)

        ck_tch = self._login("_p4_tch", "Teach@2026", "teacher")
        st, _, body = invoke_http("GET", "/api/erp/attendance/sections", headers={"Cookie": ck_tch})
        self.assertEqual(st, 200)
        sec_ids = {s["id"] for s in json.loads(body.decode("utf-8"))["sections"]}
        self.assertIn(self.sec1, sec_ids)
        self.assertNotIn(self.sec2, sec_ids)

    def test_02_erp006_daily_student_attendance_and_audited_corrections(self):
        ck_off = self._login("_p4_off", "Office@2026", "office")
        # Admit 2 students into sec1
        enrol_ids = []
        student_ids = []
        for idx, name in enumerate(("Barnali Das", "Kaveri Bora"), start=1):
            st_a, _, b_a = invoke_http(
                "POST", "/api/erp/students",
                {"full_name": name, "section_id": self.sec1, "roll_no": str(idx), "gender": "Female"},
                {"Cookie": ck_off, "X-Requested-With": "fetch"},
            )
            self.assertEqual(st_a, 200, b_a.decode("utf-8"))
            j = json.loads(b_a.decode("utf-8"))
            student_ids.append(j["profile"]["id"])
            enrol_ids.append(j["enrolments"][0]["id"])
        self.__class__.stu1_id = student_ids[0]
        self.__class__.enrol1_id = enrol_ids[0]
        self.__class__.enrol2_id = enrol_ids[1]

        # Mark daily attendance (student 1 PRESENT, student 2 ABSENT)
        st_m, _, b_m = invoke_http(
            "POST", "/api/erp/attendance/students/daily",
            {
                "section_id": self.sec1,
                "att_date": "2026-12-01",
                "records": [
                    {"enrolment_id": enrol_ids[0], "status": "PRESENT"},
                    {"enrolment_id": enrol_ids[1], "status": "ABSENT", "remarks": "Fever"},
                ],
            },
            {"Cookie": ck_off, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_m, 200, b_m.decode("utf-8"))
        jm = json.loads(b_m.decode("utf-8"))
        self.assertEqual(jm["inserted"], 2)
        self.assertEqual(jm["summary"]["PRESENT"], 1)
        self.assertEqual(jm["summary"]["ABSENT"], 1)

        # Changing marked status WITHOUT correction_reason must fail (400)
        st_bad, _, _ = invoke_http(
            "POST", "/api/erp/attendance/students/daily",
            {
                "section_id": self.sec1,
                "att_date": "2026-12-01",
                "records": [{"enrolment_id": enrol_ids[1], "status": "LATE"}],
            },
            {"Cookie": ck_off, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_bad, 400)

        # Changing marked status WITH correction_reason succeeds & logs correction
        st_corr, _, b_corr = invoke_http(
            "POST", "/api/erp/attendance/students/daily",
            {
                "section_id": self.sec1,
                "att_date": "2026-12-01",
                "records": [{"enrolment_id": enrol_ids[1], "status": "LATE"}],
                "correction_reason": "Arrived during period 2 with parent note",
            },
            {"Cookie": ck_off, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_corr, 200, b_corr.decode("utf-8"))
        self.assertEqual(json.loads(b_corr.decode("utf-8"))["corrections"], 1)

        st_cl, _, b_cl = invoke_http(
            "GET", f"/api/erp/attendance/students/corrections?section_id={self.sec1}&month=2026-12",
            headers={"Cookie": ck_off},
        )
        self.assertEqual(st_cl, 200)
        corrs = json.loads(b_cl.decode("utf-8"))["items"]
        self.assertTrue(any(c["old_status"] == "ABSENT" and c["new_status"] == "LATE" for c in corrs))

    def test_03_monthly_register_long_absence_alerts_and_history_after_promotion(self):
        ck_prin = self._login("_p4_prin", "Prin@2026", "principal")

        # Mark student 1 ABSENT on 3 consecutive dates (2026-12-02, 2026-12-03, 2026-12-04)
        for d in ("2026-12-02", "2026-12-03", "2026-12-04"):
            st, _, _ = invoke_http(
                "POST", "/api/erp/attendance/students/daily",
                {
                    "section_id": self.sec1,
                    "att_date": d,
                    "records": [
                        {"enrolment_id": self.enrol1_id, "status": "ABSENT"},
                        {"enrolment_id": self.enrol2_id, "status": "PRESENT"},
                    ],
                },
                {"Cookie": ck_prin, "X-Requested-With": "fetch"},
            )
            self.assertEqual(st, 200)

        # Promote student 1 to 2027-2028 -> historical Dec 2026 attendance MUST remain visible in monthly register
        st_s, _, b_s = invoke_http(
            "POST", "/api/academic-sessions",
            {"session_name": "2027-2028", "start_date": "2027-04-01", "end_date": "2028-03-31", "is_active": False},
            {"Cookie": ck_prin, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_s, 200)
        target_sess_id = json.loads(b_s.decode("utf-8"))["session"]["id"]

        st_p, _, _ = invoke_http(
            "POST", "/api/erp/students/promote",
            {"student_ids": [self.stu1_id], "target_session_id": target_sess_id, "target_section_id": self.sec2},
            {"Cookie": ck_prin, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_p, 200)

        # Attempting to mark NEW attendance on the PROMOTED enrolment must fail (400)
        st_nonact, _, _ = invoke_http(
            "POST", "/api/erp/attendance/students/daily",
            {
                "section_id": self.sec1,
                "att_date": "2026-12-05",
                "records": [{"enrolment_id": self.enrol1_id, "status": "PRESENT"}],
            },
            {"Cookie": ck_prin, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_nonact, 400)

        # Monthly register for Dec 2026 still preserves student 1's attendance & raises long-absence alert
        st_reg, _, b_reg = invoke_http(
            "GET", f"/api/erp/attendance/students/monthly?section_id={self.sec1}&month=2026-12",
            headers={"Cookie": ck_prin},
        )
        self.assertEqual(st_reg, 200)
        jreg = json.loads(b_reg.decode("utf-8"))
        stu1_row = next(s for s in jreg["students"] if s["student_id"] == self.stu1_id)
        self.assertEqual(stu1_row["enrolment_status"], "PROMOTED")
        self.assertEqual(stu1_row["max_consecutive_absences"], 3)
        self.assertTrue(stu1_row["long_absence_alert"])

    def test_04_teacher_rbac_scoping_and_auditor_readonly(self):
        ck_tch = self._login("_p4_tch", "Teach@2026", "teacher")
        ck_aud = self._login("_p4_aud", "Audit@2026", "auditor")

        # Teacher blocked from accessing unassigned sec2
        st_den, _, _ = invoke_http(
            "GET", f"/api/erp/attendance/students/daily?section_id={self.sec2}&date=2026-12-01",
            headers={"Cookie": ck_tch},
        )
        self.assertEqual(st_den, 403)

        # Teacher allowed to read assigned sec1
        st_ok, _, _ = invoke_http(
            "GET", f"/api/erp/attendance/students/daily?section_id={self.sec1}&date=2026-12-01",
            headers={"Cookie": ck_tch},
        )
        self.assertEqual(st_ok, 200)

        # Auditor can read monthly register, but cannot mark attendance or apply leave
        st_aud_r, _, _ = invoke_http(
            "GET", f"/api/erp/attendance/students/monthly?section_id={self.sec1}&month=2026-12",
            headers={"Cookie": ck_aud},
        )
        self.assertEqual(st_aud_r, 200)

        st_aud_w, _, _ = invoke_http(
            "POST", "/api/erp/attendance/staff/daily",
            {"att_date": "2026-12-07", "records": [{"staff_id": 1, "status": "PRESENT"}]},
            {"Cookie": ck_aud, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_aud_w, 403)

    def test_05_staff_attendance_leave_approval_and_substitute_alerts(self):
        ck_tch = self._login("_p4_tch", "Teach@2026", "teacher")
        ck_prin = self._login("_p4_prin", "Prin@2026", "principal")

        # Teacher applies for leave on Monday 2026-12-07
        st_app, _, b_app = invoke_http(
            "POST", "/api/erp/leaves",
            {"leave_type": "CASUAL", "start_date": "2026-12-07", "end_date": "2026-12-07", "reason": "Personal family work"},
            {"Cookie": ck_tch, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_app, 200, b_app.decode("utf-8"))
        leave_id = json.loads(b_app.decode("utf-8"))["leave"]["id"]

        # Teacher cannot self-approve leave (403)
        st_self, _, _ = invoke_http(
            "POST", f"/api/erp/leaves/{leave_id}/review",
            {"decision": "APPROVED"},
            {"Cookie": ck_tch, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_self, 403)

        # Principal approves leave -> triggers staff attendance ON_LEAVE + timetable substitute slots & notification
        st_rev, _, b_rev = invoke_http(
            "POST", f"/api/erp/leaves/{leave_id}/review",
            {"decision": "APPROVED", "review_note": "Approved"},
            {"Cookie": ck_prin, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_rev, 200, b_rev.decode("utf-8"))
        jrev = json.loads(b_rev.decode("utf-8"))
        self.assertEqual(jrev["leave"]["status"], "APPROVED")
        self.assertGreater(len(jrev["substitute_slots"]), 0)

        # Substitute-teacher requirement alerts show uncovered slots on 2026-12-07
        st_al, _, b_al = invoke_http(
            "GET", "/api/erp/attendance/substitute-alerts?date=2026-12-07",
            headers={"Cookie": ck_prin},
        )
        self.assertEqual(st_al, 200)
        jal = json.loads(b_al.decode("utf-8"))
        self.assertGreater(jal["uncovered_count"], 0)
        self.assertTrue(any(it["teacher_id"] == self.assigned_tid and not it["covered"] for it in jal["items"]))

    def test_06_attendance_xlsx_exports_and_static_csp(self):
        ck_aud = self._login("_p4_aud", "Audit@2026", "auditor")
        for path in (
            f"/api/erp/attendance/students/monthly/export?section_id={self.sec1}&month=2026-12",
            "/api/erp/attendance/staff/monthly/export?month=2026-12",
        ):
            st, _, body = invoke_http("GET", path, headers={"Cookie": ck_aud})
            self.assertEqual(st, 200, f"Export failed on {path}")
            with zipfile.ZipFile(BytesIO(body), "r") as zf:
                self.assertIn("xl/workbook.xml", zf.namelist())

        st_js, h_js, b_js = invoke_http("GET", "/js/erp_attendance.js")
        self.assertEqual(st_js, 200)
        self.assertGreater(len(b_js), 1000)
        self.assertIn("script-src 'self'", h_js.get("Content-Security-Policy") or "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
