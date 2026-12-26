"""Automated verification suite for Phase 8: Student, Teacher & Parent Portals (Modules O, P, Q & ERP-011/012/013)."""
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
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost", "User-Agent: Phase8TestAgent/1.0"]
    for k, v in hdrs.items():
        lines.append(f"{k}: {v}")
    raw_req = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body_bytes

    sock = _InMemorySocket(raw_req)
    app.Handler(sock, ("127.0.0.1", 55008), _DummyServer())
    raw_resp = sock._wfile.getvalue()
    head_part, _, payload = raw_resp.partition(b"\r\n\r\n")
    status_line, _, header_block = head_part.decode("iso-8859-1").partition("\r\n")
    status_code = int(status_line.split(" ")[1])
    parsed_headers = dict(email.message_from_string(header_block).items())
    return status_code, parsed_headers, payload


class ErpPhase8PortalsSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="erp_p8_")
        cls.test_db = os.path.join(cls.tmpdir, "test_portals.db")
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
            erp.ensure_portals_schema(conn)
            app.ensure_timings_schema(conn)
            app.sync_timings(conn)

            asg = conn.execute("SELECT teacher_id, section_id, subject_id FROM assignments ORDER BY id LIMIT 1").fetchone()
            cls.tid1 = asg["teacher_id"]
            cls.sec1 = asg["section_id"]
            cls.sub1 = asg["subject_id"]

            other_asg = conn.execute(
                """SELECT a.teacher_id, a.section_id, a.subject_id
                   FROM assignments a
                   WHERE a.section_id != ?
                     AND a.section_id NOT IN (SELECT section_id FROM assignments WHERE teacher_id=?)
                     AND a.section_id NOT IN (SELECT id FROM sections WHERE class_teacher_id=?)
                   LIMIT 1""",
                (cls.sec1, cls.tid1, cls.tid1),
            ).fetchone()
            cls.tid2 = other_asg["teacher_id"]
            cls.sec2 = other_asg["section_id"]
            cls.sub2 = other_asg["subject_id"]

            sess_id = conn.execute("SELECT id FROM academic_sessions WHERE is_active=1 LIMIT 1").fetchone()[0]
            cls.sess_id = sess_id
            sec1_info = conn.execute("SELECT class_id FROM sections WHERE id=?", (cls.sec1,)).fetchone()
            sec2_info = conn.execute("SELECT class_id FROM sections WHERE id=?", (cls.sec2,)).fetchone()

            def _make_student(uid, name, sec_id, cls_id, roll):
                cur = conn.execute(
                    "INSERT INTO erp_student_profiles (student_uid, full_name, status) VALUES (?, ?, 'ACTIVE')",
                    (uid, name),
                )
                sid = cur.lastrowid
                ecur = conn.execute(
                    """INSERT INTO erp_student_enrolments
                       (student_id, session_id, class_id, section_id, roll_no, enrolment_status)
                       VALUES (?,?,?,?,?,'ACTIVE')""",
                    (sid, sess_id, cls_id, sec_id, roll),
                )
                return sid, ecur.lastrowid

            cls.sp1, cls.enrol1 = _make_student("P8-STU-001", "P8 Child One", cls.sec1, sec1_info["class_id"], "801")
            cls.sp2, cls.enrol2 = _make_student("P8-STU-002", "P8 Child Two", cls.sec2, sec2_info["class_id"], "802")
            cls.sp3, cls.enrol3 = _make_student("P8-STU-003", "P8 Other Child", cls.sec2, sec2_info["class_id"], "803")

            # Add one attendance record for sp1
            conn.execute(
                """INSERT INTO erp_student_attendance
                   (session_id, section_id, enrolment_id, student_id, att_date, status, marked_by)
                   VALUES (?,?,?,?,'2026-09-01','PRESENT','p8_seed')""",
                (sess_id, cls.sec1, cls.enrol1, cls.sp1),
            )

            # Published exam + Unpublished ACTIVE exam for sp1 and sp2
            ex_pub_id = conn.execute(
                "INSERT INTO erp_exams (session_id, exam_name, exam_type, start_date, status, created_by) VALUES (?, 'P8 Mid-Term', 'HALF_YEARLY', '2026-09-10', 'PUBLISHED', 'prin')",
                (sess_id,),
            ).lastrowid
            ex_unpub_id = conn.execute(
                "INSERT INTO erp_exams (session_id, exam_name, exam_type, start_date, status, created_by) VALUES (?, 'P8 Draft Annual', 'ANNUAL', '2026-11-15', 'ACTIVE', 'prin')",
                (sess_id,),
            ).lastrowid
            cls.ex_pub_id = ex_pub_id
            cls.ex_unpub_id = ex_unpub_id

            es_pub1 = conn.execute(
                "INSERT INTO erp_exam_subjects (exam_id, section_id, subject_id, max_theory, max_internal, max_total, pass_marks) VALUES (?,?,?,80,20,100,30)",
                (ex_pub_id, cls.sec1, cls.sub1),
            ).lastrowid
            es_pub2 = conn.execute(
                "INSERT INTO erp_exam_subjects (exam_id, section_id, subject_id, max_theory, max_internal, max_total, pass_marks) VALUES (?,?,?,80,20,100,30)",
                (ex_pub_id, cls.sec2, cls.sub2),
            ).lastrowid
            es_unpub1 = conn.execute(
                "INSERT INTO erp_exam_subjects (exam_id, section_id, subject_id, max_theory, max_internal, max_total, pass_marks) VALUES (?,?,?,80,20,100,30)",
                (ex_unpub_id, cls.sec1, cls.sub1),
            ).lastrowid

            conn.execute(
                "INSERT INTO erp_exam_marks (exam_id, exam_subject_id, enrolment_id, student_id, theory_marks, internal_marks, total_marks, status, grade, passed) VALUES (?,?,?,?,72,18,90,'PRESENT','A1',1)",
                (ex_pub_id, es_pub1, cls.enrol1, cls.sp1),
            )
            conn.execute(
                "INSERT INTO erp_exam_marks (exam_id, exam_subject_id, enrolment_id, student_id, theory_marks, internal_marks, total_marks, status, grade, passed) VALUES (?,?,?,?,65,15,80,'PRESENT','A2',1)",
                (ex_pub_id, es_pub2, cls.enrol2, cls.sp2),
            )
            conn.execute(
                "INSERT INTO erp_exam_marks (exam_id, exam_subject_id, enrolment_id, student_id, theory_marks, internal_marks, total_marks, status, grade, passed) VALUES (?,?,?,?,50,10,60,'PRESENT','B2',1)",
                (ex_unpub_id, es_unpub1, cls.enrol1, cls.sp1),
            )

            cls.uids = {}
            for uname, pw, role, fname, tid in (
                ("_p8_prin", "Prin@2026", "principal", "P8 Principal", None),
                ("_p8_off", "Off@2026", "office", "P8 Office", None),
                ("_p8_aud", "Audit@2026", "auditor", "P8 Auditor", None),
                ("_p8_tch1", "Tch1@2026", "teacher", "P8 Teacher 1", cls.tid1),
                ("_p8_stu1", "Stu1@2026", "student", "P8 Student User 1", None),
                ("_p8_stu_unlinked", "StuU@2026", "student", "P8 Unlinked Student", None),
                ("_p8_par", "Par@2026", "parent", "P8 Parent User", None),
            ):
                conn.execute("DELETE FROM users WHERE username=? OR (teacher_id IS NOT NULL AND teacher_id=?)", (uname, tid))
                cur = conn.execute(
                    "INSERT INTO users (username, password_hash, role, full_name, teacher_id, active, wing) VALUES (?, ?, ?, ?, ?, 1, 'all')",
                    (uname, dbm.hash_password(pw), role, fname, tid),
                )
                cls.uids[uname] = cur.lastrowid

            # Unverified guardian link for sp3 to verify ERP-012 unverified block
            g_id = conn.execute(
                "INSERT INTO erp_guardians (full_name, relation, user_id) VALUES ('P8 Parent User', 'Mother', ?)",
                (cls.uids["_p8_par"],),
            ).lastrowid
            conn.execute(
                "INSERT INTO erp_student_guardians (student_id, guardian_id, relation, is_primary, is_verified) VALUES (?, ?, 'Aunt', 0, 0)",
                (cls.sp3, g_id),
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

    def test_01_migration_010_and_account_linking(self):
        with dbm.connect() as conn:
            mig = conn.execute("SELECT 1 FROM schema_migrations WHERE version='010_erp_portals'").fetchone()
            self.assertIsNotNone(mig)
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            for t in ("erp_student_accounts", "erp_learning_materials", "erp_parent_teacher_messages"):
                self.assertIn(t, tables)
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])

        off_cookie = self._login("_p8_off", "Off@2026", "office")
        aud_cookie = self._login("_p8_aud", "Audit@2026", "auditor")
        hdrs = {"Cookie": off_cookie, "X-Requested-With": "fetch"}

        st, _, raw = invoke_http("GET", "/api/erp/roadmap-status", headers={"Cookie": off_cookie})
        data = json.loads(raw)
        self.assertGreaterEqual(data["current_phase"], 8)
        self.assertEqual([p for p in data["phases"] if p["phase"] == 7][0]["status"], "DONE")
        self.assertIn([p for p in data["phases"] if p["phase"] == 8][0]["status"], ("ACTIVE", "DONE"))

        # Link _p8_stu1 -> sp1, and _p8_par -> sp1 & sp2 (verified)
        st, _, raw = invoke_http("POST", "/api/erp/portals/link-student", {
            "user_id": self.uids["_p8_stu1"],
            "student_id": self.sp1,
        }, hdrs)
        self.assertEqual(st, 200, raw)

        for sid in (self.sp1, self.sp2):
            st, _, raw = invoke_http("POST", "/api/erp/portals/link-parent", {
                "user_id": self.uids["_p8_par"],
                "student_id": sid,
                "relation": "Mother",
                "is_verified": True,
            }, hdrs)
            self.assertEqual(st, 200, raw)

        st, _, raw = invoke_http("GET", "/api/erp/portals/links", headers={"Cookie": aud_cookie})
        self.assertEqual(st, 200)
        links = json.loads(raw)
        self.assertEqual(len(links["student_links"]), 1)

        # Auditor cannot write links
        st_aud, _, _ = invoke_http("POST", "/api/erp/portals/link-student", {
            "user_id": self.uids["_p8_stu_unlinked"],
            "student_id": self.sp3,
        }, {"Cookie": aud_cookie, "X-Requested-With": "fetch"})
        self.assertEqual(st_aud, 403)

    def test_02_erp011_student_portal_isolation_and_unpublished_exam_guard(self):
        unlinked_cookie = self._login("_p8_stu_unlinked", "StuU@2026", "student")
        st, _, raw = invoke_http("GET", "/api/erp/portal/student/overview", headers={"Cookie": unlinked_cookie})
        self.assertEqual(st, 200)
        self.assertFalse(json.loads(raw)["linked"])

        stu_cookie = self._login("_p8_stu1", "Stu1@2026", "student")
        st, _, raw = invoke_http("GET", "/api/erp/portal/student/overview", headers={"Cookie": stu_cookie})
        self.assertEqual(st, 200, raw)
        ov = json.loads(raw)
        self.assertTrue(ov["linked"])
        self.assertEqual(ov["student"]["id"], self.sp1)
        self.assertEqual(ov["attendance_summary"]["present_days"], 1)
        pub_ids = [r["exam_id"] for r in ov["published_results"]]
        self.assertIn(self.ex_pub_id, pub_ids)
        self.assertNotIn(self.ex_unpub_id, pub_ids)

        # Unpublished PDF blocked (403); Published PDF succeeds (%PDF-1.4)
        st_unpub, _, _ = invoke_http("GET", f"/api/erp/portal/student/report-card/{self.ex_unpub_id}/pdf", headers={"Cookie": stu_cookie})
        self.assertEqual(st_unpub, 403)

        st_pub, hdr_p, raw_p = invoke_http("GET", f"/api/erp/portal/student/report-card/{self.ex_pub_id}/pdf", headers={"Cookie": stu_cookie})
        self.assertEqual(st_pub, 200)
        self.assertEqual(hdr_p.get("Content-Type"), "application/pdf")
        self.assertTrue(raw_p.startswith(b"%PDF-1.4"))

        # Student cannot open Parent or Teacher portal
        self.assertEqual(invoke_http("GET", "/api/erp/portal/parent/overview", headers={"Cookie": stu_cookie})[0], 403)
        self.assertEqual(invoke_http("GET", "/api/erp/portal/teacher/overview", headers={"Cookie": stu_cookie})[0], 403)

    def test_03_erp012_parent_portal_multi_child_and_unverified_isolation(self):
        par_cookie = self._login("_p8_par", "Par@2026", "parent")

        # Child 1 overview
        st, _, raw = invoke_http("GET", "/api/erp/portal/parent/overview", headers={"Cookie": par_cookie})
        self.assertEqual(st, 200, raw)
        ov1 = json.loads(raw)
        self.assertTrue(ov1["linked"])
        self.assertEqual(len(ov1["children"]), 2)

        # Switch to verified Child 2
        st, _, raw = invoke_http("GET", f"/api/erp/portal/parent/overview?student_id={self.sp2}", headers={"Cookie": par_cookie})
        self.assertEqual(st, 200, raw)
        ov2 = json.loads(raw)
        self.assertEqual(ov2["student"]["id"], self.sp2)

        # Unverified child sp3 MUST be denied (403) on both overview and PDF report card
        self.assertEqual(invoke_http("GET", f"/api/erp/portal/parent/overview?student_id={self.sp3}", headers={"Cookie": par_cookie})[0], 403)
        self.assertEqual(invoke_http("GET", f"/api/erp/portal/parent/child/{self.sp3}/report-card/{self.ex_pub_id}/pdf", headers={"Cookie": par_cookie})[0], 403)

        # Verified child sp1 PDF report card works for published exam only
        self.assertEqual(invoke_http("GET", f"/api/erp/portal/parent/child/{self.sp1}/report-card/{self.ex_unpub_id}/pdf", headers={"Cookie": par_cookie})[0], 403)
        st, _, raw_p = invoke_http("GET", f"/api/erp/portal/parent/child/{self.sp1}/report-card/{self.ex_pub_id}/pdf", headers={"Cookie": par_cookie})
        self.assertEqual(st, 200)
        self.assertTrue(raw_p.startswith(b"%PDF-1.4"))

    def test_04_erp013_teacher_portal_assigned_section_scoping(self):
        tch_cookie = self._login("_p8_tch1", "Tch1@2026", "teacher")

        st, _, raw = invoke_http("GET", "/api/erp/portal/teacher/overview", headers={"Cookie": tch_cookie})
        self.assertEqual(st, 200, raw)
        ov = json.loads(raw)
        self.assertGreaterEqual(len(ov["assignments"]), 1)

        # Assigned section report succeeds and includes sp1
        st, _, raw = invoke_http("GET", f"/api/erp/portal/teacher/section/{self.sec1}/report", headers={"Cookie": tch_cookie})
        self.assertEqual(st, 200, raw)
        rpt = json.loads(raw)
        self.assertIn("P8-STU-001", [s["student_uid"] for s in rpt["students"]])

        # Unassigned section sec2 must return 403
        st_forb, _, _ = invoke_http("GET", f"/api/erp/portal/teacher/section/{self.sec2}/report", headers={"Cookie": tch_cookie})
        self.assertEqual(st_forb, 403)

    def test_05_learning_materials_vault_upload_and_scoped_download(self):
        tch_cookie = self._login("_p8_tch1", "Tch1@2026", "teacher")
        stu1_cookie = self._login("_p8_stu1", "Stu1@2026", "student")
        unlinked_cookie = self._login("_p8_stu_unlinked", "StuU@2026", "student")
        par_cookie = self._login("_p8_par", "Par@2026", "parent")

        # Cannot publish to unassigned section sec2
        st_bad, _, _ = invoke_http("POST", "/api/erp/portal/materials", {
            "section_id": self.sec2,
            "subject_id": self.sub2,
            "title": "Blocked Material",
        }, {"Cookie": tch_cookie, "X-Requested-With": "fetch"})
        self.assertEqual(st_bad, 403)

        pdf_bytes = b"%PDF-1.4\n%Study notes sample\n%%EOF\n"
        st, _, raw = invoke_http("POST", "/api/erp/portal/materials", {
            "section_id": self.sec1,
            "subject_id": self.sub1,
            "material_type": "NOTES",
            "title": "Chapter 1 Study Notes",
            "filename": "ch1_notes.pdf",
            "mime_type": "application/pdf",
            "content_base64": base64.b64encode(pdf_bytes).decode("ascii"),
        }, {"Cookie": tch_cookie, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200, raw)
        mid = json.loads(raw)["material"]["id"]

        # Section student & parent download OK; unlinked/outside student gets 403
        st_s, _, raw_s = invoke_http("GET", f"/api/erp/portal/materials/{mid}/download", headers={"Cookie": stu1_cookie})
        self.assertEqual(st_s, 200)
        self.assertEqual(raw_s, pdf_bytes)

        st_p, _, _ = invoke_http("GET", f"/api/erp/portal/materials/{mid}/download", headers={"Cookie": par_cookie})
        self.assertEqual(st_p, 200)

        st_u, _, _ = invoke_http("GET", f"/api/erp/portal/materials/{mid}/download", headers={"Cookie": unlinked_cookie})
        self.assertEqual(st_u, 403)

    def test_06_parent_teacher_messaging_relationship_rbac(self):
        par_cookie = self._login("_p8_par", "Par@2026", "parent")
        tch_cookie = self._login("_p8_tch1", "Tch1@2026", "teacher")

        # Parent cannot message about unverified child sp3
        st_bad, _, _ = invoke_http("POST", "/api/erp/portal/messages", {
            "student_id": self.sp3,
            "teacher_id": self.tid1,
            "subject": "Blocked query",
            "message_text": "Should fail",
        }, {"Cookie": par_cookie, "X-Requested-With": "fetch"})
        self.assertEqual(st_bad, 403)

        # Parent messages verified child sp1's assigned teacher tid1
        st, _, raw = invoke_http("POST", "/api/erp/portal/messages", {
            "student_id": self.sp1,
            "teacher_id": self.tid1,
            "subject": "Homework Clarification",
            "message_text": "Kindly share Unit 2 lab date.",
        }, {"Cookie": par_cookie, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200, raw)

        # Teacher sees & replies
        ov_t = json.loads(invoke_http("GET", "/api/erp/portal/teacher/overview", headers={"Cookie": tch_cookie})[2])
        self.assertTrue(any(m["subject"] == "Homework Clarification" for m in ov_t["messages"]))

        st_r, _, raw_r = invoke_http("POST", "/api/erp/portal/messages", {
            "student_id": self.sp1,
            "guardian_user_id": self.uids["_p8_par"],
            "subject": "Re: Homework Clarification",
            "message_text": "Lab will be held on Friday Period 4.",
        }, {"Cookie": tch_cookie, "X-Requested-With": "fetch"})
        self.assertEqual(st_r, 200, raw_r)

    def test_07_static_csp_and_ui_wiring(self):
        st, _, html_raw = invoke_http("GET", "/")
        self.assertEqual(st, 200)
        self.assertIn("/js/erp_portals.js", html_raw.decode("utf-8"))

        st_js, _, js_raw = invoke_http("GET", "/js/erp_portals.js")
        self.assertEqual(st_js, 200)
        js_txt = js_raw.decode("utf-8")
        for fn in ("renderStudentPortalPage", "renderTeacherPortalPage", "renderParentPortalPage", "renderPortalAccessAdminPage"):
            self.assertIn(fn, js_txt)
        for bad in ("onclick=", "onload=", "onerror=", "eval("):
            self.assertNotIn(bad, js_txt)


if __name__ == "__main__":
    unittest.main()
