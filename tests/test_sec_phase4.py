"""Automated Verification Suite for Security Phase 4: Upload Magic-Byte Validation, DOM XSS & Offline CSP."""
import base64
import email
import gc
import glob
import io
import json
import os
import re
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
from xlsx_writer import Workbook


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
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost", "User-Agent: SecPhase4TestAgent/1.0"]
    for k, v in hdrs.items():
        lines.append(f"{k}: {v}")
    raw_req = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body_bytes

    sock = _InMemorySocket(raw_req)
    app.Handler(sock, ("127.0.0.1", 55044), _DummyServer())
    raw_resp = sock._wfile.getvalue()
    head_part, _, payload = raw_resp.partition(b"\r\n\r\n")
    status_line, _, header_block = head_part.decode("iso-8859-1").partition("\r\n")
    status_code = int(status_line.split(" ")[1])
    parsed_headers = dict(email.message_from_string(header_block).items())
    return status_code, parsed_headers, payload


class SecurityPhase4UploadXssCspSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="sec_p4_")
        cls.test_db = os.path.join(cls.tmpdir, "test_sec4.db")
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
            sess_row = conn.execute("SELECT id FROM academic_sessions WHERE is_active=1 LIMIT 1").fetchone()
            cls.sess_id = sess_row[0]
            c1 = conn.execute("SELECT class_id FROM sections WHERE id=?", (cls.sec1,)).fetchone()["class_id"]

            cls.sp1 = conn.execute(
                "INSERT INTO erp_student_profiles (student_uid, full_name, status) VALUES ('SEC4-STU-1', 'Sec4 Student', 'ACTIVE')"
            ).lastrowid
            cls.enrol1 = conn.execute(
                "INSERT INTO erp_student_enrolments (student_id, session_id, class_id, section_id, roll_no, enrolment_status) VALUES (?,?,?,?, '401', 'ACTIVE')",
                (cls.sp1, cls.sess_id, c1, cls.sec1),
            ).lastrowid
            cls.ex_id = conn.execute(
                "INSERT INTO erp_exams (session_id, exam_name, exam_type, start_date, status, created_by) VALUES (?, 'Sec4 Upload Exam', 'UNIT_TEST', '2026-10-10', 'ACTIVE', '_sec4_prin')",
                (cls.sess_id,),
            ).lastrowid
            cls.es1 = conn.execute(
                "INSERT INTO erp_exam_subjects (exam_id, section_id, subject_id, max_theory, max_internal, max_total, pass_marks) VALUES (?,?,?,80,20,100,30)",
                (cls.ex_id, cls.sec1, cls.sub1),
            ).lastrowid
            cls.ann_id = conn.execute(
                "INSERT INTO erp_announcements (session_id, category, audience, priority, language, title, body_text, publish_status, created_by) VALUES (?, 'ANNOUNCEMENT', 'ALL', 'NORMAL', 'EN', 'Sec4 Notice', 'Notice body', 'PUBLISHED', '_sec4_prin')",
                (cls.sess_id,),
            ).lastrowid
            cls.gun_item_id = conn.execute("SELECT id FROM erp_gunotsav_items ORDER BY id LIMIT 1").fetchone()[0]

            for uname, pw, role, fname, r_tid in (
                ("_sec4_prin", "Sec4Prin@2026", "principal", "Sec4 Principal", None),
                ("_sec4_off", "Sec4Off@2026", "office", "Sec4 Office", None),
                ("_sec4_tch", "Sec4Tch@2026", "teacher", "Sec4 Teacher", cls.tid1),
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

    def test_01_sec007_spoofed_magic_bytes_rejected_across_vault_endpoints(self):
        ck_off = self._login("_sec4_off", "Sec4Off@2026", "office")
        ck_prin = self._login("_sec4_prin", "Sec4Prin@2026", "principal")
        ck_tch = self._login("_sec4_tch", "Sec4Tch@2026", "teacher")
        off_h = {"Cookie": ck_off, "X-Requested-With": "fetch"}
        prin_h = {"Cookie": ck_prin, "X-Requested-With": "fetch"}
        tch_h = {"Cookie": ck_tch, "X-Requested-With": "fetch"}

        html_b64 = base64.b64encode(b"<html><script>alert(1)</script></html>").decode("ascii")
        mz_b64 = base64.b64encode(b"MZ\x90\x00\x03\x00\x00\x00").decode("ascii")
        valid_pdf = b"%PDF-1.4\n%Valid Sec4 PDF\n%%EOF\n"
        pdf_b64 = base64.b64encode(valid_pdf).decode("ascii")
        valid_png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
        png_b64 = base64.b64encode(valid_png).decode("ascii")

        # Spoofed magic bytes rejected with 400 on student vault, Gunotsav docs, announcements & portal materials
        for ext in (".pdf", ".png", ".jpg", ".webp"):
            st, _, _ = invoke_http("POST", f"/api/erp/students/{self.sp1}/documents", {
                "filename": f"fake{ext}", "doc_type": "other", "content_base64": html_b64,
            }, off_h)
            self.assertEqual(st, 400, f"Student doc should reject spoofed {ext}")

        self.assertEqual(invoke_http("POST", f"/api/erp/gunotsav/items/{self.gun_item_id}/documents", {
            "filename": "fake.pdf", "mime_type": "application/pdf", "content_base64": html_b64,
        }, prin_h)[0], 400)
        self.assertEqual(invoke_http("POST", f"/api/erp/comm/announcements/{self.ann_id}/attachments", {
            "filename": "fake.docx", "mime_type": "application/octet-stream", "content_base64": html_b64,
        }, prin_h)[0], 400)
        self.assertEqual(invoke_http("POST", "/api/erp/portal/materials", {
            "section_id": self.sec1, "subject_id": self.sub1, "material_type": "NOTES",
            "title": "Spoofed PE as txt", "filename": "payload.txt", "mime_type": "text/html",
            "content_base64": mz_b64,
        }, tch_h)[0], 400)

        # Valid magic bytes succeed & canonical MIME overrides spoofed client MIME
        st_stu, _, raw_stu = invoke_http("POST", f"/api/erp/students/{self.sp1}/documents", {
            "filename": "photo.png", "doc_type": "passport_photo", "content_base64": png_b64,
        }, off_h)
        self.assertEqual(st_stu, 200, raw_stu)
        self.assertEqual(json.loads(raw_stu)["mime_type"], "image/png")

        st_gun, _, raw_gun = invoke_http("POST", f"/api/erp/gunotsav/items/{self.gun_item_id}/documents", {
            "filename": "evidence.pdf", "mime_type": "text/html", "content_base64": pdf_b64,
        }, prin_h)
        self.assertEqual(st_gun, 200, raw_gun)
        gun_doc = json.loads(raw_gun)["document"]
        self.assertEqual(gun_doc["mime_type"], "application/pdf")
        st_dl, hdr_dl, body_dl = invoke_http("GET", f"/api/erp/gunotsav/documents/{gun_doc['id']}", headers={"Cookie": ck_prin})
        self.assertEqual(st_dl, 200)
        self.assertEqual(hdr_dl.get("Content-Type"), "application/pdf")
        self.assertEqual(body_dl, valid_pdf)

        txt_b64 = base64.b64encode(b"Safe announcement text notes\n").decode("ascii")
        st_ann, _, raw_ann = invoke_http("POST", f"/api/erp/comm/announcements/{self.ann_id}/attachments", {
            "filename": "notes.txt", "mime_type": "text/html", "content_base64": txt_b64,
        }, prin_h)
        self.assertEqual(st_ann, 200, raw_ann)
        self.assertEqual(json.loads(raw_ann)["attachment"]["mime_type"], "text/plain; charset=utf-8")

    def test_02_sec007_bulk_import_strict_base64_and_signature_validation(self):
        ck_off = self._login("_sec4_off", "Sec4Off@2026", "office")
        ck_prin = self._login("_sec4_prin", "Sec4Prin@2026", "principal")
        ck_tch = self._login("_sec4_tch", "Sec4Tch@2026", "teacher")
        off_h = {"Cookie": ck_off, "X-Requested-With": "fetch"}
        prin_h = {"Cookie": ck_prin, "X-Requested-With": "fetch"}
        tch_h = {"Cookie": ck_tch, "X-Requested-With": "fetch"}

        png_b64 = base64.b64encode(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR").decode("ascii")
        txt_b64 = base64.b64encode(b"not,a,real,xlsx\n1,2,3,4\n").decode("ascii")

        for ep, hdrs, extra in (
            ("/api/erp/students/import", off_h, {"section_id": self.sec1, "commit": False}),
            (f"/api/erp/exams/subjects/{self.es1}/marks/bulk", tch_h, {"commit": False}),
            ("/api/students/import", prin_h, {"section_id": self.sec1, "commit": False}),
        ):
            self.assertEqual(invoke_http("POST", ep, {"filename": "ok.csv", "content_base64": "!!!not-base64!!!", **extra}, hdrs)[0], 400)
            self.assertEqual(invoke_http("POST", ep, {"filename": "spoof.csv", "content_base64": png_b64, **extra}, hdrs)[0], 400)
            self.assertEqual(invoke_http("POST", ep, {"filename": "spoof.xlsx", "content_base64": txt_b64, **extra}, hdrs)[0], 400)

        # Valid CSV & valid XLSX succeed on bulk imports
        stu_csv = "Registration No,Roll No,Student Name,DOB,Gender,Guardian Name,Phone\nREG-S4-1,499,Test Student,2012-05-01,Female,Guardian,9864099999\n"
        self.assertEqual(invoke_http("POST", "/api/erp/students/import", {
            "filename": "students.csv", "content_base64": base64.b64encode(stu_csv.encode("utf-8")).decode("ascii"),
            "section_id": self.sec1, "commit": False,
        }, off_h)[0], 200)

        wb = Workbook()
        ws = wb.add_sheet("Marks")
        ws.set(1, 1, "Roll No")
        ws.set(1, 2, "Theory")
        ws.set(2, 1, "401")
        ws.set(2, 2, 70)
        xlsx_b64 = base64.b64encode(wb.to_bytes()).decode("ascii")
        self.assertEqual(invoke_http("POST", f"/api/erp/exams/subjects/{self.es1}/marks/bulk", {
            "filename": "marks.xlsx", "content_base64": xlsx_b64, "commit": False,
        }, tch_h)[0], 200)

    def test_03_sec007_oversized_upload_and_zip_bomb_protection(self):
        oversized = base64.b64encode(b"A" * (5 * 1024 * 1024 + 10)).decode("ascii")
        with self.assertRaises(ValueError):
            erp.decode_base64_upload(oversized)

        bad_zip_buf = io.BytesIO()
        with zipfile.ZipFile(bad_zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("../evil.xml", "<x/>")
        with self.assertRaises(ValueError):
            erp.validate_file_signature("traversal.xlsx", bad_zip_buf.getvalue(), allowed_exts={".xlsx"})

        missing_ct_buf = io.BytesIO()
        with zipfile.ZipFile(missing_ct_buf, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("hello.txt", "just a normal zip, not docx")
        with self.assertRaises(ValueError):
            erp.validate_file_signature("not_a_doc.docx", missing_ct_buf.getvalue(), allowed_exts={".docx"})

    def test_04_sec008_toast_dom_xss_hardening_and_zero_csp_violations(self):
        app_js = os.path.join(ROOT_DIR, "static", "js", "app.js")
        with open(app_js, encoding="utf-8") as f:
            js_txt = f.read()
        m = re.search(r"function toast\([^)]*\)\s*\{(.*?)\n\s*\}", js_txt, re.DOTALL)
        self.assertIsNotNone(m, "toast() definition not found in app.js")
        toast_body = m.group(1)
        self.assertIn("textContent", toast_body)
        self.assertNotIn("${msg}", toast_body)

        for path in sorted(glob.glob(os.path.join(ROOT_DIR, "static", "js", "*.js"))):
            with open(path, encoding="utf-8") as f:
                for lineno, line in enumerate(f, 1):
                    if "toast(" in line:
                        self.assertNotIn("<", line, f"Unexpected HTML tag in {path}:{lineno}")
                        self.assertNotIn("esc(", line, f"Redundant esc() in {path}:{lineno}")

        ck_prin = self._login("_sec4_prin", "Sec4Prin@2026", "principal")
        st, _, raw = invoke_http("GET", "/api/erp/qa/readiness", headers={"Cookie": ck_prin})
        self.assertEqual(st, 200, raw)
        rep = json.loads(raw)
        self.assertTrue(rep["production_ready"], rep)
        self.assertEqual(len(rep["csp_audit"]["violations"]), 0)

    def test_05_sec013_offline_csp_headers_and_content_disposition_sanitization(self):
        st, hdrs, raw = invoke_http("GET", "/")
        self.assertEqual(st, 200)
        html_txt = raw.decode("utf-8")
        self.assertNotIn("fonts.googleapis.com", html_txt)
        self.assertNotIn("fonts.gstatic.com", html_txt)

        csp = hdrs.get("Content-Security-Policy") or ""
        self.assertIn("script-src 'self'", csp)
        self.assertIn("object-src 'none'", csp)
        self.assertIn("font-src 'self' data:", csp)
        self.assertNotIn("fonts.googleapis.com", csp)
        self.assertNotIn("fonts.gstatic.com", csp)

        cleaned = erp.sanitize_download_filename('../../report\r\nX-Injected: "bad"\\1.pdf')
        self.assertNotIn("\r", cleaned)
        self.assertNotIn("\n", cleaned)
        self.assertNotIn('"', cleaned)
        self.assertNotIn("..", cleaned)


if __name__ == "__main__":
    unittest.main(verbosity=2)
