"""Automated verification suite for Phase 5: Academics & Examinations (Modules G, H & ERP-007/008/010)."""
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
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost", "User-Agent: Phase5TestAgent/1.0"]
    for k, v in hdrs.items():
        lines.append(f"{k}: {v}")
    raw_req = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body_bytes

    sock = _InMemorySocket(raw_req)
    app.Handler(sock, ("127.0.0.1", 55005), _DummyServer())
    raw_resp = sock._wfile.getvalue()
    head_part, _, payload = raw_resp.partition(b"\r\n\r\n")
    status_line, _, header_block = head_part.decode("iso-8859-1").partition("\r\n")
    status_code = int(status_line.split(" ")[1])
    parsed_headers = dict(email.message_from_string(header_block).items())
    return status_code, parsed_headers, payload


class ErpPhase5AcademicsSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="erp_p5_")
        cls.test_db = os.path.join(cls.tmpdir, "test_acad.db")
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
            erp.ensure_academics_schema(conn)
            app.ensure_timings_schema(conn)
            app.sync_timings(conn)
            from tests._ci_bootstrap import ensure_class9_secondary_demo
            ensure_class9_secondary_demo(conn)

            asg = conn.execute("SELECT teacher_id, section_id, subject_id FROM assignments ORDER BY id LIMIT 1").fetchone()
            cls.assigned_tid = asg["teacher_id"]
            cls.sec1 = asg["section_id"]
            cls.sub1 = asg["subject_id"]
            cls.other_asg = conn.execute(
                "SELECT section_id, subject_id FROM assignments WHERE teacher_id != ? LIMIT 1",
                (cls.assigned_tid,),
            ).fetchone()

            for uname, pw, role, fname, tid in (
                ("_p5_prin", "Prin@2026", "principal", "P5 Principal", None),
                ("_p5_acad", "Acad@2026", "academic", "P5 Academic", None),
                ("_p5_aud", "Audit@2026", "auditor", "P5 Auditor", None),
                ("_p5_tch", "Teach@2026", "teacher", "P5 Teacher", cls.assigned_tid),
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

    def test_01_migration_007_and_syllabus_homework_scoping(self):
        with dbm.connect() as conn:
            erp.ensure_academics_schema(conn)
            erp.ensure_academics_schema(conn)
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
            migs = {r[0] for r in conn.execute("SELECT version FROM schema_migrations").fetchall()}
            self.assertIn("007_erp_academics_exams", migs)

        ck_tch = self._login("_p5_tch", "Teach@2026", "teacher")

        # Teacher can save syllabus & homework for own assigned section+subject
        st_s, _, _ = invoke_http(
            "POST", "/api/erp/academics/syllabus",
            {"section_id": self.sec1, "subject_id": self.sub1, "unit_no": 1, "unit_title": "Unit 1 Basics", "planned_periods": 8, "completed_periods": 8, "status": "COMPLETED"},
            {"Cookie": ck_tch, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_s, 200)

        st_hw, _, _ = invoke_http(
            "POST", "/api/erp/academics/homework",
            {"section_id": self.sec1, "subject_id": self.sub1, "item_type": "PROJECT", "title": "Term Project", "max_marks": 20},
            {"Cookie": ck_tch, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_hw, 200)

        # Teacher blocked from unassigned section/subject
        st_den, _, _ = invoke_http(
            "POST", "/api/erp/academics/syllabus",
            {"section_id": self.other_asg["section_id"], "subject_id": self.other_asg["subject_id"], "unit_no": 1, "unit_title": "Forbidden"},
            {"Cookie": ck_tch, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_den, 403)

    def test_02_exam_setup_and_marks_validation(self):
        ck_acad = self._login("_p5_acad", "Acad@2026", "academic")

        # Admit 2 students into sec1
        enrols = []
        for rno, name in (("1", "Monalisa Bora"), ("2", "Rishita Hazarika")):
            st_a, _, b_a = invoke_http(
                "POST", "/api/erp/students",
                {"full_name": name, "section_id": self.sec1, "roll_no": rno, "gender": "Female"},
                {"Cookie": ck_acad, "X-Requested-With": "fetch"},
            )
            self.assertEqual(st_a, 200, b_a.decode("utf-8"))
            enrols.append(json.loads(b_a.decode("utf-8"))["enrolments"][0]["id"])
        self.__class__.e1, self.__class__.e2 = enrols

        # Create Exam & configure subject (80 theory + 20 internal = 100, pass = 30)
        st_ex, _, b_ex = invoke_http(
            "POST", "/api/erp/exams",
            {"exam_name": "Half Yearly 2026", "exam_type": "HALF_YEARLY"},
            {"Cookie": ck_acad, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_ex, 200)
        self.__class__.exam_id = json.loads(b_ex.decode("utf-8"))["exam"]["id"]

        st_cfg, _, b_cfg = invoke_http(
            "POST", f"/api/erp/exams/{self.exam_id}/subjects",
            {"section_id": self.sec1, "subject_id": self.sub1, "max_theory": 80, "max_practical": 0, "max_internal": 20, "pass_marks": 30},
            {"Cookie": ck_acad, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_cfg, 200)
        self.__class__.es_id = json.loads(b_cfg.decode("utf-8"))["exam_subject"]["id"]

        # Out-of-range marks must be rejected (400)
        st_bad, _, _ = invoke_http(
            "POST", f"/api/erp/exams/subjects/{self.es_id}/marks",
            {"records": [{"enrolment_id": self.e1, "theory_marks": 95, "internal_marks": 15, "status": "PRESENT"}]},
            {"Cookie": ck_acad, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_bad, 400)

    def test_03_erp007_bulk_marks_upload_validation_and_row_error_report(self):
        ck_tch = self._login("_p5_tch", "Teach@2026", "teacher")
        csv_data = (
            "Roll No,Theory,Internal,Status\n"
            "1,68,18,PRESENT\n"
            "2,95,10,PRESENT\n"
            "999,50,10,PRESENT\n"
        )
        b64 = base64.b64encode(csv_data.encode("utf-8")).decode("ascii")

        # Preview shows 1 valid and 2 row-level errors (out-of-range + unknown roll)
        st_p, _, b_p = invoke_http(
            "POST", f"/api/erp/exams/subjects/{self.es_id}/marks/bulk",
            {"filename": "marks.csv", "content_base64": b64, "commit": False},
            {"Cookie": ck_tch, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_p, 200, b_p.decode("utf-8"))
        jp = json.loads(b_p.decode("utf-8"))
        self.assertEqual(jp["valid_count"], 1)
        self.assertEqual(jp["error_count"], 2)

        # Commit saves valid row while reporting row errors
        st_c, _, b_c = invoke_http(
            "POST", f"/api/erp/exams/subjects/{self.es_id}/marks/bulk",
            {"filename": "marks.csv", "content_base64": b64, "commit": True},
            {"Cookie": ck_tch, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_c, 200)
        jc = json.loads(b_c.decode("utf-8"))
        self.assertEqual(jc["inserted"], 1)
        self.assertEqual(jc["error_count"], 2)

    def test_04_erp008_audited_mark_corrections_and_locked_exam_guard(self):
        ck_tch = self._login("_p5_tch", "Teach@2026", "teacher")
        ck_prin = self._login("_p5_prin", "Prin@2026", "principal")

        # Enter initial marks for student 2 (50 + 15 = 65)
        st_in, _, _ = invoke_http(
            "POST", f"/api/erp/exams/subjects/{self.es_id}/marks",
            {"records": [{"enrolment_id": self.e2, "theory_marks": 50, "internal_marks": 15, "status": "PRESENT"}]},
            {"Cookie": ck_tch, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_in, 200)

        # Silent overwrite WITHOUT correction_reason must fail (400)
        st_sil, _, _ = invoke_http(
            "POST", f"/api/erp/exams/subjects/{self.es_id}/marks",
            {"records": [{"enrolment_id": self.e2, "theory_marks": 55, "internal_marks": 15, "status": "PRESENT"}]},
            {"Cookie": ck_tch, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_sil, 400)

        # Correction WITH reason succeeds & records old/new/editor/reason in audit history
        st_cor, _, b_cor = invoke_http(
            "POST", f"/api/erp/exams/subjects/{self.es_id}/marks",
            {
                "records": [{"enrolment_id": self.e2, "theory_marks": 55, "internal_marks": 15, "status": "PRESENT"}],
                "correction_reason": "Question 4 totaling error fixed",
            },
            {"Cookie": ck_tch, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_cor, 200)
        self.assertEqual(json.loads(b_cor.decode("utf-8"))["corrected"], 1)

        st_ah, _, b_ah = invoke_http("GET", f"/api/erp/exams/{self.exam_id}/audit-history", headers={"Cookie": ck_prin})
        self.assertEqual(st_ah, 200)
        ah = json.loads(b_ah.decode("utf-8"))["items"]
        self.assertTrue(any(x["old_total"] == 65 and x["new_total"] == 70 and x["edited_by"] == "_p5_tch" for x in ah))

        # Publish exam -> teacher blocked (403) from editing published marks, principal allowed with reason
        st_pub, _, _ = invoke_http(
            "POST", f"/api/erp/exams/{self.exam_id}/status",
            {"status": "PUBLISHED"},
            {"Cookie": ck_prin, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_pub, 200)

        st_t_blk, _, _ = invoke_http(
            "POST", f"/api/erp/exams/subjects/{self.es_id}/marks",
            {"records": [{"enrolment_id": self.e2, "theory_marks": 60, "internal_marks": 15, "status": "PRESENT"}], "correction_reason": "Try"},
            {"Cookie": ck_tch, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_t_blk, 403)

    def test_05_erp010_report_card_pdf_marksheet_xlsx_and_analytics(self):
        ck_prin = self._login("_p5_prin", "Prin@2026", "principal")

        st_an, _, b_an = invoke_http("GET", f"/api/erp/exams/{self.exam_id}/analysis", headers={"Cookie": ck_prin})
        self.assertEqual(st_an, 200)
        jan = json.loads(b_an.decode("utf-8"))
        self.assertEqual(len(jan["tabulation"]), 2)
        self.assertEqual(jan["tabulation"][0]["enrolment_id"], self.e1)  # 86 > 70

        st_rc, _, b_rc = invoke_http("GET", f"/api/erp/exams/{self.exam_id}/report-card/{self.e1}", headers={"Cookie": ck_prin})
        self.assertEqual(st_rc, 200)
        jrc = json.loads(b_rc.decode("utf-8"))
        self.assertEqual(jrc["summary"]["grand_total"], 86)
        self.assertEqual(jrc["summary"]["overall_result"], "PASS")

        st_pdf, _, b_pdf = invoke_http("GET", f"/api/erp/exams/{self.exam_id}/report-card/{self.e1}/pdf", headers={"Cookie": ck_prin})
        self.assertEqual(st_pdf, 200)
        self.assertTrue(b_pdf.startswith(b"%PDF-1.4"))

        st_xl, _, b_xl = invoke_http("GET", f"/api/erp/exams/{self.exam_id}/export-xlsx", headers={"Cookie": ck_prin})
        self.assertEqual(st_xl, 200)
        with zipfile.ZipFile(BytesIO(b_xl), "r") as zf:
            self.assertIn("xl/workbook.xml", zf.namelist())

    def test_06_class9_bridge_auditor_readonly_and_static_csp(self):
        ck_aud = self._login("_p5_aud", "Audit@2026", "auditor")
        st_b, _, b_b = invoke_http("GET", "/api/erp/exams/class9-bridge", headers={"Cookie": ck_aud})
        self.assertEqual(st_b, 200)
        self.assertGreaterEqual(json.loads(b_b.decode("utf-8"))["integrated_class9_students"], 9)

        st_den, _, _ = invoke_http(
            "POST", "/api/erp/exams",
            {"exam_name": "Blocked Exam"},
            {"Cookie": ck_aud, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_den, 403)

        st_js, h_js, b_js = invoke_http("GET", "/js/erp_academics.js")
        self.assertEqual(st_js, 200)
        self.assertGreater(len(b_js), 1000)
        self.assertIn("script-src 'self'", h_js.get("Content-Security-Policy") or "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
