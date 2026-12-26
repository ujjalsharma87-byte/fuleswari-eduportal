"""End-to-end verification suite for the Enhanced Student Records Module (Activities 1-5 & Security)."""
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
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost", "User-Agent: StudentRecordsTest/1.0"]
    for k, v in hdrs.items():
        lines.append(f"{k}: {v}")
    raw_req = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body_bytes

    sock = _InMemorySocket(raw_req)
    app.Handler(sock, ("127.0.0.1", 55091), _DummyServer())
    raw_resp = sock._wfile.getvalue()
    head_part, _, payload = raw_resp.partition(b"\r\n\r\n")
    status_line, _, header_block = head_part.decode("iso-8859-1").partition("\r\n")
    status_code = int(status_line.split(" ")[1])
    parsed_headers = dict(email.message_from_string(header_block).items())
    return status_code, parsed_headers, payload


class StudentRecordsModuleSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="stu_v2_")
        cls.test_db = os.path.join(cls.tmpdir, "test_stu_v2.db")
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
            erp.ensure_academics_schema(conn)
            erp.ensure_attendance_schema(conn)
            app.ensure_timings_schema(conn)
            app.sync_timings(conn)

            for uname, pw, role, fname in (
                ("_sr_prin", "Prin@2026", "principal", "SR Principal"),
                ("_sr_off", "Off@2026", "office", "SR Office Clerk"),
                ("_sr_aud", "Audit@2026", "auditor", "SR Auditor"),
                ("_sr_tchr", "Tchr@2026", "teacher", "SR Teacher"),
                ("_sr_pm", "Pm@2026", "pm_poshan", "SR PM POSHAN"),
            ):
                conn.execute("DELETE FROM users WHERE username=?", (uname,))
                conn.execute(
                    "INSERT INTO users (username, password_hash, role, full_name, teacher_id, active, wing) VALUES (?, ?, ?, ?, NULL, 1, 'all')",
                    (uname, dbm.hash_password(pw), role, fname),
                )
            erp.set_user_specialized_roles(
                conn,
                int(conn.execute("SELECT id FROM users WHERE username='_sr_off'").fetchone()["id"]),
                ["office"],
                {"username": "_sr_prin", "role": "principal"},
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
            "POST",
            "/api/login",
            {"username": username, "password": password, "role": role},
            {"X-Requested-With": "fetch"},
        )
        self.assertEqual(st, 200, f"Login failed for {username}: {body!r}")
        return (hdrs.get("Set-Cookie") or "").split(";")[0]

    def _hdr(self, cookie: str) -> dict:
        return {"Cookie": cookie, "X-Requested-With": "fetch"}

    def test_01_master_data_validation_masking_and_archive(self):
        off_ck = self._login("_sr_off", "Off@2026", "office")
        prin_ck = self._login("_sr_prin", "Prin@2026", "principal")
        aud_ck = self._login("_sr_aud", "Audit@2026", "auditor")
        tchr_ck = self._login("_sr_tchr", "Tchr@2026", "teacher")
        pm_ck = self._login("_sr_pm", "Pm@2026", "pm_poshan")
        invoke_http("POST", "/api/erp/office-roles/select", {"role_code": "office", "target_route": "students-import"}, self._hdr(off_ck))

        # Restricted roles cannot query /api/erp/students directly
        self.assertEqual(invoke_http("GET", "/api/erp/students", headers={"Cookie": tchr_ck})[0], 403)
        self.assertEqual(invoke_http("GET", "/api/erp/students", headers={"Cookie": pm_ck})[0], 403)

        with dbm.connect() as conn:
            sid = conn.execute("SELECT id FROM academic_sessions WHERE is_active=1 ORDER BY id DESC LIMIT 1").fetchone()["id"]
            sec = conn.execute("SELECT id FROM sections ORDER BY id LIMIT 1").fetchone()

        # Validation failures
        bad_cases = [
            {"full_name": "Bad DOB", "section_id": sec["id"], "roll_no": "901", "dob": "2099-05-01"},
            {"full_name": "Bad Phone", "section_id": sec["id"], "roll_no": "902", "guardian_phone": "12345"},
            {"full_name": "Bad PIN", "section_id": sec["id"], "roll_no": "903", "pin_code": "7856"},
            {"full_name": "Bad Aadhaar", "section_id": sec["id"], "roll_no": "904", "aadhaar_number": "123456"},
        ]
        for bc in bad_cases:
            st_bad, _, _ = invoke_http("POST", "/api/erp/students", bc, self._hdr(off_ck))
            self.assertEqual(st_bad, 400, f"Expected 400 for {bc}")

        # Valid Draft registration with Assamese name & masked Aadhaar/APAAR
        st, _, raw = invoke_http(
            "POST",
            "/api/erp/students",
            {
                "full_name": "Kasturi Hazarika",
                "full_name_as": "কস্তুৰী হাজৰিকা",
                "dob": "2012-03-14",
                "gender": "Female",
                "registration_no": "ADM-SR-001",
                "aadhaar_number": "123456789012",
                "apaar_id": "APAAR998877",
                "samagra_id": "SAM665544",
                "father_name": "Pranjal Hazarika",
                "mother_name": "Binita Hazarika",
                "guardian_phone": "9864012345",
                "district": "Sivasagar",
                "pin_code": "785640",
                "section_id": sec["id"],
                "session_id": sid,
                "roll_no": "701",
                "record_state": "DRAFT",
            },
            self._hdr(off_ck),
        )
        self.assertEqual(st, 200, raw)
        stu_obj = json.loads(raw)["profile"]
        stu_id = stu_obj["id"]
        self.assertEqual(stu_obj["aadhaar_last4"], "9012")
        self.assertEqual(stu_obj["aadhaar_masked"], "XXXX-XXXX-9012")
        self.assertEqual(stu_obj["record_state"], "DRAFT")

        # Duplicate admission number -> 409
        st_dup, _, _ = invoke_http(
            "POST",
            "/api/erp/students",
            {"full_name": "Dup Student", "registration_no": "ADM-SR-001", "section_id": sec["id"], "roll_no": "702"},
            self._hdr(off_ck),
        )
        self.assertEqual(st_dup, 409)

        # Sensitive IDs masked in list & for auditor
        st_l, _, raw_l = invoke_http("GET", "/api/erp/students?q=Kasturi", headers={"Cookie": off_ck})
        self.assertEqual(st_l, 200)
        row_l = json.loads(raw_l)["items"][0]
        self.assertEqual(row_l["aadhaar_masked"], "XXXX-XXXX-9012")
        self.assertTrue(row_l["apaar_id"].startswith("*"))

        st_aud, _, raw_aud = invoke_http("GET", f"/api/erp/students/{stu_id}", headers={"Cookie": aud_ck})
        self.assertEqual(st_aud, 200)
        self.assertTrue(json.loads(raw_aud)["profile"]["aadhaar_restricted"])
        self.assertTrue(json.loads(raw_aud)["profile"]["apaar_id"].startswith("*"))

        # Bulk update permitted fields
        st_bu, _, raw_bu = invoke_http(
            "POST",
            "/api/erp/students/bulk-update",
            {"student_ids": [stu_id], "category": "OBC", "medium": "English", "record_state": "CONFIRMED"},
            self._hdr(off_ck),
        )
        self.assertEqual(st_bu, 200, raw_bu)
        self.assertEqual(json.loads(raw_bu)["updated_count"], 1)

        # Principal-only Soft Archive & Restore
        self.assertEqual(invoke_http("POST", f"/api/erp/students/{stu_id}/archive", {"reason": "Test"}, self._hdr(off_ck))[0], 403)
        self.assertEqual(invoke_http("POST", f"/api/erp/students/{stu_id}/archive", {"reason": ""}, self._hdr(prin_ck))[0], 400)
        self.assertEqual(invoke_http("POST", f"/api/erp/students/{stu_id}/archive", {"reason": "Duplicate test cleanup"}, self._hdr(prin_ck))[0], 200)
        self.assertEqual(invoke_http("POST", f"/api/erp/students/{stu_id}/restore", {"reason": "Restore verified record"}, self._hdr(prin_ck))[0], 200)

        # Dashboard live metrics & static JS header
        st_d, _, raw_d = invoke_http("GET", "/api/erp/students/dashboard", headers={"Cookie": off_ck})
        self.assertEqual(st_d, 200, raw_d)
        dash = json.loads(raw_d)
        self.assertEqual(len(dash["activity_cards"]), 5)
        self.assertGreaterEqual(dash["kpis"]["total_students"], 1)
        st_js, hdr_js, _ = invoke_http("GET", "/js/erp_students_v2.js")
        self.assertEqual(st_js, 200)
        self.assertIn("script-src 'self'", hdr_js.get("Content-Security-Policy") or "")

    def test_02_enrolment_capacity_archived_guard_and_certificates(self):
        off_ck = self._login("_sr_off", "Off@2026", "office")
        prin_ck = self._login("_sr_prin", "Prin@2026", "principal")
        invoke_http("POST", "/api/erp/office-roles/select", {"role_code": "office", "target_route": "students-import"}, self._hdr(off_ck))

        with dbm.connect() as conn:
            sid = conn.execute("SELECT id FROM academic_sessions WHERE is_active=1 ORDER BY id DESC LIMIT 1").fetchone()["id"]
            secs = conn.execute("SELECT id FROM sections ORDER BY id LIMIT 2").fetchall()
            sec1_id, sec2_id = secs[0]["id"], secs[1]["id"]

        # Create 2 students in sec1
        s_ids = []
        for idx, nm in enumerate(("Pahi Baruah", "Junali Bora"), start=1):
            st, _, raw = invoke_http(
                "POST",
                "/api/erp/students",
                {"full_name": nm, "section_id": sec1_id, "session_id": sid, "roll_no": f"80{idx}"},
                self._hdr(off_ck),
            )
            self.assertEqual(st, 200, raw)
            s_ids.append(json.loads(raw)["profile"]["id"])

        # Section capacity enforcement during transfer
        self.assertEqual(invoke_http("POST", f"/api/erp/sections/{sec2_id}/capacity", {"student_capacity": 1}, self._hdr(off_ck))[0], 200)
        self.assertEqual(invoke_http("POST", f"/api/erp/students/{s_ids[0]}/transfer-section", {"target_section_id": sec2_id}, self._hdr(off_ck))[0], 200)
        # Second transfer exceeds capacity=1 -> 400
        self.assertEqual(invoke_http("POST", f"/api/erp/students/{s_ids[1]}/transfer-section", {"target_section_id": sec2_id}, self._hdr(off_ck))[0], 400)
        self.assertEqual(invoke_http("POST", f"/api/erp/sections/{sec2_id}/capacity", {"student_capacity": 60}, self._hdr(off_ck))[0], 200)

        # Archived session promotion guard + Detain outcome + Preview
        st_ns, _, raw_ns = invoke_http(
            "POST",
            "/api/academic-sessions",
            {"session_name": "2024-2025 Archived Test", "start_date": "2024-04-01", "end_date": "2025-03-31"},
            self._hdr(prin_ck),
        )
        self.assertEqual(st_ns, 200, raw_ns)
        arch_sess_id = json.loads(raw_ns)["session"]["id"]
        self.assertEqual(invoke_http("POST", f"/api/academic-sessions/{arch_sess_id}/archive", {}, self._hdr(prin_ck))[0], 200)
        self.assertEqual(
            invoke_http("POST", "/api/erp/students/promote", {"student_ids": [s_ids[0]], "target_session_id": arch_sess_id, "target_section_id": sec2_id}, self._hdr(prin_ck))[0],
            400,
        )

        # Create future session -> preview -> Detained outcome
        st_fs, _, raw_fs = invoke_http(
            "POST",
            "/api/academic-sessions",
            {"session_name": "2027-2028 Next", "start_date": "2027-04-01", "end_date": "2028-03-31"},
            self._hdr(prin_ck),
        )
        self.assertEqual(st_fs, 200, raw_fs)
        fut_sess_id = json.loads(raw_fs)["session"]["id"]
        st_pv, _, raw_pv = invoke_http(
            "POST",
            "/api/erp/students/promote/preview",
            {"student_ids": [s_ids[0]], "source_session_id": sid, "target_session_id": fut_sess_id, "target_section_id": sec2_id},
            self._hdr(prin_ck),
        )
        self.assertEqual(st_pv, 200, raw_pv)
        self.assertEqual(json.loads(raw_pv)["eligible_count"], 1)
        st_dt, _, raw_dt = invoke_http(
            "POST",
            "/api/erp/students/promote",
            {"student_ids": [s_ids[0]], "source_session_id": sid, "target_session_id": fut_sess_id, "target_section_id": sec2_id, "outcome": "DETAINED", "remarks": "Attendance shortage"},
            self._hdr(prin_ck),
        )
        self.assertEqual(st_dt, 200, raw_dt)
        self.assertEqual(json.loads(raw_dt)["promoted_count"], 1)

        # Principal-only seal upload + Multi-step TC Approval Workflow
        png_1x1 = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=")
        self.assertEqual(
            invoke_http("POST", "/api/erp/certificates/authority-asset", {"asset_kind": "SEAL", "filename": "seal.png", "content_base64": base64.b64encode(png_1x1).decode("ascii")}, self._hdr(off_ck))[0],
            403,
        )
        st_as, _, raw_as = invoke_http(
            "POST",
            "/api/erp/certificates/authority-asset",
            {"asset_kind": "SEAL", "filename": "seal.png", "content_base64": base64.b64encode(png_1x1).decode("ascii")},
            self._hdr(prin_ck),
        )
        self.assertEqual(st_as, 200, raw_as)

        st_ap, _, raw_ap = invoke_http(
            "POST",
            f"/api/erp/students/{s_ids[1]}/certificates/apply",
            {"cert_type": "TC", "reason": "Parent transferred to Jorhat", "language": "BILINGUAL"},
            self._hdr(off_ck),
        )
        self.assertEqual(st_ap, 200, raw_ap)
        req_id = json.loads(raw_ap)["request"]["id"]

        # Issue / PDF blocked until Principal APPROVED
        self.assertEqual(invoke_http("POST", f"/api/erp/certificates/{req_id}/transition", {"action": "ISSUE"}, self._hdr(off_ck))[0], 400)
        self.assertEqual(invoke_http("GET", f"/api/erp/certificates/{req_id}/pdf", headers={"Cookie": off_ck})[0], 400)
        self.assertEqual(invoke_http("POST", f"/api/erp/certificates/{req_id}/transition", {"action": "APPROVE"}, self._hdr(off_ck))[0], 403)

        self.assertEqual(invoke_http("POST", f"/api/erp/certificates/{req_id}/transition", {"action": "VERIFY"}, self._hdr(off_ck))[0], 200)
        self.assertEqual(invoke_http("POST", f"/api/erp/certificates/{req_id}/transition", {"action": "APPROVE"}, self._hdr(prin_ck))[0], 200)
        st_iss, _, raw_iss = invoke_http("POST", f"/api/erp/certificates/{req_id}/transition", {"action": "ISSUE"}, self._hdr(off_ck))
        self.assertEqual(st_iss, 200, raw_iss)
        iss_obj = json.loads(raw_iss)["request"]
        self.assertTrue(iss_obj["serial_no"].startswith("TC-"))
        self.assertTrue(iss_obj["verification_code"].startswith("FGHS-VER-"))
        self.assertIsNotNone(iss_obj["seal_doc_id"])

        # Duplicate TC application blocked
        self.assertEqual(
            invoke_http("POST", f"/api/erp/students/{s_ids[1]}/certificates/apply", {"cert_type": "TC", "reason": "Duplicate"}, self._hdr(off_ck))[0],
            400,
        )

        # Print data + PDF download succeed
        st_pd, _, raw_pd = invoke_http("GET", f"/api/erp/certificates/{req_id}/print-data", headers={"Cookie": off_ck})
        self.assertEqual(st_pd, 200, raw_pd)
        self.assertIn("ফুলেশ্বৰী", json.loads(raw_pd)["school"]["name_as"])
        st_pdf, _, raw_pdf = invoke_http("GET", f"/api/erp/certificates/{req_id}/pdf", headers={"Cookie": off_ck})
        self.assertEqual(st_pdf, 200)
        self.assertTrue(raw_pdf.startswith(b"%PDF-1.4"))

    def test_03_attendance_integration_and_all_24_reports(self):
        off_ck = self._login("_sr_off", "Off@2026", "office")
        prin_ck = self._login("_sr_prin", "Prin@2026", "principal")
        aud_ck = self._login("_sr_aud", "Audit@2026", "auditor")
        invoke_http("POST", "/api/erp/office-roles/select", {"role_code": "office", "target_route": "students-import"}, self._hdr(off_ck))

        # Ensure auditor remains read-only on exams (migration 025)
        st_aud_ex = invoke_http("POST", "/api/erp/exams", {"exam_name": "Forbidden", "exam_type": "UNIT_TEST"}, self._hdr(aud_ck))[0]
        self.assertEqual(st_aud_ex, 403)

        with dbm.connect() as conn:
            sid = conn.execute("SELECT id FROM academic_sessions WHERE is_active=1 ORDER BY id DESC LIMIT 1").fetchone()["id"]
            sec = conn.execute("SELECT id FROM sections ORDER BY id LIMIT 1").fetchone()

        st, _, raw = invoke_http(
            "POST",
            "/api/erp/students",
            {"full_name": "Maina Das", "section_id": sec["id"], "session_id": sid, "roll_no": "911"},
            self._hdr(off_ck),
        )
        self.assertEqual(st, 200, raw)
        det = json.loads(raw)
        stu_id = det["profile"]["id"]
        enrol_id = det["enrolments"][0]["id"]

        # Mark 2 days absent -> verify <75% alert & attendance dashboard & student PDF
        for d in ("2026-09-01", "2026-09-02"):
            st_a, _, raw_a = invoke_http(
                "POST",
                "/api/erp/attendance/students/daily",
                {"section_id": sec["id"], "att_date": d, "records": [{"enrolment_id": enrol_id, "status": "ABSENT", "remarks": "Fever"}]},
                self._hdr(prin_ck),
            )
            self.assertEqual(st_a, 200, raw_a)

        st_ad, _, raw_ad = invoke_http("GET", "/api/erp/students/attendance-dashboard", headers={"Cookie": off_ck})
        self.assertEqual(st_ad, 200, raw_ad)
        self.assertTrue(any(l["student_id"] == stu_id for l in json.loads(raw_ad)["low_attendance"]))

        st_apdf, _, raw_apdf = invoke_http("GET", f"/api/erp/students/{stu_id}/attendance-pdf", headers={"Cookie": off_ck})
        self.assertEqual(st_apdf, 200)
        self.assertTrue(raw_apdf.startswith(b"%PDF-1.4"))

        # Verify all 24 report catalog keys generate cleanly + XLSX/CSV/PDF exports
        st_cat, _, raw_cat = invoke_http("GET", "/api/erp/students/reports/catalog", headers={"Cookie": off_ck})
        self.assertEqual(st_cat, 200, raw_cat)
        catalog = json.loads(raw_cat)["catalog"]
        self.assertEqual(len(catalog), 24)

        for item in catalog:
            st_g, _, raw_g = invoke_http(
                "POST",
                "/api/erp/students/reports/generate",
                {"report_type": item["key"]},
                self._hdr(off_ck),
            )
            self.assertEqual(st_g, 200, f"Report {item['key']} failed: {raw_g!r}")
            jg = json.loads(raw_g)
            self.assertIn("columns", jg)
            self.assertIn("rows", jg)

        for fmt, magic in (("xlsx", b"PK"), ("csv", b"\xef\xbb\xbf"), ("pdf", b"%PDF-1.4")):
            st_ex, _, raw_ex = invoke_http(
                "GET",
                f"/api/erp/students/reports/export?report_type=custom_report&format={fmt}&columns=student_uid,full_name,aadhaar_masked",
                headers={"Cookie": off_ck},
            )
            self.assertEqual(st_ex, 200)
            self.assertTrue(raw_ex.startswith(magic), f"Bad export header for {fmt}")


if __name__ == "__main__":
    unittest.main()
