"""Automated end-to-end verification for Office 8-Module Functional Workflows (Stages A-E)."""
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
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost", "User-Agent: Office8ModTest/1.0"]
    for k, v in hdrs.items():
        lines.append(f"{k}: {v}")
    raw_req = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body_bytes

    sock = _InMemorySocket(raw_req)
    app.Handler(sock, ("127.0.0.1", 55098), _DummyServer())
    raw_resp = sock._wfile.getvalue()
    head_part, _, payload = raw_resp.partition(b"\r\n\r\n")
    status_line, _, header_block = head_part.decode("iso-8859-1").partition("\r\n")
    status_code = int(status_line.split(" ")[1])
    parsed_headers = dict(email.message_from_string(header_block).items())
    return status_code, parsed_headers, payload


class Office8ModulesWorkflowSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="office_8mod_")
        cls.test_db = os.path.join(cls.tmpdir, "test_office_8mod.db")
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
            erp.ensure_admin_ops_schema(conn)
            erp.ensure_gunotsav_comm_schema(conn)
            app.ensure_timings_schema(conn)
            app.sync_timings(conn)

            for uname, pw, role, fname in (
                ("_m8_prin", "Prin@2026", "principal", "M8 Principal"),
                ("_m8_off", "Off@2026", "office", "M8 Office Clerk"),
                ("_m8_acad", "Acad@2026", "academic", "M8 Academic Incharge"),
                ("_m8_tchr", "Tchr@2026", "teacher", "M8 Teacher"),
            ):
                conn.execute("DELETE FROM users WHERE username=?", (uname,))
                conn.execute(
                    "INSERT INTO users (username, password_hash, role, full_name, teacher_id, active, wing) VALUES (?, ?, ?, ?, NULL, 1, 'all')",
                    (uname, dbm.hash_password(pw), role, fname),
                )
            erp.set_user_specialized_roles(
                conn,
                int(conn.execute("SELECT id FROM users WHERE username='_m8_off'").fetchone()["id"]),
                ["office", "pm_poshan"],
                {"username": "_m8_prin", "role": "principal"},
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

    def test_stage_a_office_visitors_assets_and_reports(self):
        off_ck = self._login("_m8_off", "Off@2026", "office")
        prin_ck = self._login("_m8_prin", "Prin@2026", "principal")

        # Deep-link query strings on role-select must authorize cleanly
        st, _, raw = invoke_http(
            "POST",
            "/api/erp/office-roles/select",
            {"role_code": "office", "target_route": "erp-office?tab=assets"},
            self._hdr(off_ck),
        )
        self.assertEqual(st, 200, raw)
        self.assertEqual(json.loads(raw)["target_route"], "erp-office?tab=assets")

        st, _, raw = invoke_http(
            "POST",
            "/api/erp/office-roles/select",
            {"role_code": "office", "target_route": "erp-comm?tab=reports"},
            self._hdr(off_ck),
        )
        self.assertEqual(st, 200, raw)

        # Visitor Log check-in & check-out
        st, _, raw = invoke_http(
            "POST",
            "/api/erp/office/visitors",
            {"visitor_name": "Bhaben Kalita", "purpose": "BEEO Inspection", "organization": "SSA Sivasagar"},
            self._hdr(off_ck),
        )
        self.assertEqual(st, 200, raw)
        vis_id = json.loads(raw)["visitor"]["id"]
        st, _, raw = invoke_http("POST", f"/api/erp/office/visitors/{vis_id}/checkout", {}, self._hdr(off_ck))
        self.assertEqual(st, 200, raw)
        self.assertEqual(json.loads(raw)["visitor"]["status"], "CHECKED_OUT")

        # Correspondence workflow RBAC
        st, _, raw = invoke_http(
            "POST",
            "/api/erp/office/records",
            {"record_type": "OFFICIAL_LETTER", "subject": "UDISE+ Data Certification Letter", "language": "BILINGUAL"},
            self._hdr(off_ck),
        )
        self.assertEqual(st, 200, raw)
        rec_id = json.loads(raw)["record"]["id"]
        st, _, _ = invoke_http("POST", f"/api/erp/office/records/{rec_id}/workflow", {"workflow_stage": "VERIFIED"}, self._hdr(off_ck))
        self.assertEqual(st, 200)
        st, _, _ = invoke_http("POST", f"/api/erp/office/records/{rec_id}/workflow", {"workflow_stage": "APPROVED"}, self._hdr(off_ck))
        self.assertEqual(st, 403)
        st, _, _ = invoke_http("POST", f"/api/erp/office/records/{rec_id}/workflow", {"workflow_stage": "RETURNED", "remarks": ""}, self._hdr(prin_ck))
        self.assertEqual(st, 400)
        st, _, raw = invoke_http(
            "POST",
            f"/api/erp/office/records/{rec_id}/workflow",
            {"workflow_stage": "APPROVED", "remarks": "Cleared by Principal"},
            self._hdr(prin_ck),
        )
        self.assertEqual(st, 200, raw)
        self.assertEqual(json.loads(raw)["record"]["workflow_stage"], "APPROVED")

        # Assets movements, negative-balance guard, disposal approval, stocktaking, export
        st, _, raw = invoke_http(
            "POST",
            "/api/erp/office/assets",
            {"asset_name": "Smart Projector BenQ", "category": "ICT_LAB", "quantity": 5, "unit_value": 42000, "location": "Store Room"},
            self._hdr(off_ck),
        )
        self.assertEqual(st, 200, raw)
        ast_id = json.loads(raw)["asset"]["id"]
        st, _, _ = invoke_http("POST", "/api/erp/office/assets/movements", {"asset_id": ast_id, "movement_type": "ISSUE", "qty": 6}, self._hdr(off_ck))
        self.assertEqual(st, 400)
        st, _, _ = invoke_http("POST", "/api/erp/office/assets/movements", {"asset_id": ast_id, "movement_type": "ISSUE", "qty": 2, "to_location": "Class X-A", "custodian_name": "R. Bora"}, self._hdr(off_ck))
        self.assertEqual(st, 200)
        st, _, raw = invoke_http("POST", "/api/erp/office/assets/movements", {"asset_id": ast_id, "movement_type": "DISPOSAL_PROPOSAL", "qty": 1, "reason": "Lamp burnt beyond repair"}, self._hdr(off_ck))
        self.assertEqual(st, 200, raw)
        mov_id = json.loads(raw)["movement"]["id"]
        st, _, _ = invoke_http("POST", f"/api/erp/office/assets/movements/{mov_id}/decision", {"decision": "APPROVED"}, self._hdr(off_ck))
        self.assertEqual(st, 403)
        st, _, raw = invoke_http("POST", f"/api/erp/office/assets/movements/{mov_id}/decision", {"decision": "APPROVED", "remarks": "Auction cleared"}, self._hdr(prin_ck))
        self.assertEqual(st, 200, raw)
        self.assertEqual(json.loads(raw)["movement"]["status"], "APPROVED")

        st, _, raw = invoke_http("POST", "/api/erp/office/assets/stocktaking", {"asset_id": ast_id, "found_qty": 2, "verified_by": "Committee"}, self._hdr(off_ck))
        self.assertEqual(st, 200, raw)
        st, hdr_x, raw_x = invoke_http("GET", "/api/erp/office/assets/export", headers={"Cookie": off_ck})
        self.assertEqual(st, 200)
        self.assertIn("spreadsheetml", hdr_x.get("Content-Type", ""))
        self.assertTrue(raw_x.startswith(b"PK"))

        # Reports Hub UDISE+ MIS & Unified Archive
        st, _, raw = invoke_http("GET", "/api/erp/reports/udise-mis", headers={"Cookie": off_ck})
        self.assertEqual(st, 200, raw)
        self.assertIn("total_enrolment", json.loads(raw))
        st, _, raw = invoke_http("GET", "/api/erp/reports/archive", headers={"Cookie": off_ck})
        self.assertEqual(st, 200, raw)

    def test_stage_b_pm_poshan_kitchen_and_period_lock(self):
        off_ck = self._login("_m8_off", "Off@2026", "office")
        prin_ck = self._login("_m8_prin", "Prin@2026", "principal")
        invoke_http("POST", "/api/erp/office-roles/select", {"role_code": "pm_poshan", "target_route": "erp-pm-poshan"}, self._hdr(off_ck))

        # Kitchen inspection incident -> close
        st, _, raw = invoke_http(
            "POST",
            "/api/erp/pm-poshan/kitchen",
            {"log_date": "2026-09-04", "kitchen_clean": 1, "utensils_sanitized": 1, "drinking_water_ok": 1, "meal_tasted_by": "B. Das", "incident_notes": "LPG regulator loose"},
            self._hdr(off_ck),
        )
        self.assertEqual(st, 200, raw)
        kid = json.loads(raw)["log"]["id"]
        self.assertEqual(json.loads(raw)["log"]["status"], "OPEN")
        st, _, raw = invoke_http(
            "POST",
            "/api/erp/pm-poshan/kitchen",
            {"close_id": kid, "corrective_action": "Replaced LPG regulator"},
            self._hdr(off_ck),
        )
        self.assertEqual(st, 200, raw)
        self.assertEqual(json.loads(raw)["log"]["status"], "CLOSED")

        # Monthly Period Lock workflow & guard against locked-month meal edits
        st, _, _ = invoke_http("POST", "/api/erp/pm-poshan/month-lock", {"month_key": "2026-09", "action": "SUBMIT"}, self._hdr(off_ck))
        self.assertEqual(st, 200)
        st, _, _ = invoke_http("POST", "/api/erp/pm-poshan/month-lock", {"month_key": "2026-09", "action": "APPROVE"}, self._hdr(off_ck))
        self.assertEqual(st, 403)
        st, _, raw = invoke_http("POST", "/api/erp/pm-poshan/month-lock", {"month_key": "2026-09", "action": "APPROVE", "remarks": "Verified September register"}, self._hdr(prin_ck))
        self.assertEqual(st, 200, raw)
        self.assertEqual(json.loads(raw)["lock"]["status"], "APPROVED")
        self.assertEqual(json.loads(raw)["lock"]["is_locked"], 1)

        # Meal entry in locked month must fail with 400
        st, _, _ = invoke_http(
            "POST",
            "/api/erp/pm-poshan/meals",
            {"meal_date": "2026-09-10", "class_band": "UPPER_PRIMARY", "eligible_students": 40, "meals_served": 35, "menu_served": "Rice & Dal"},
            self._hdr(off_ck),
        )
        self.assertEqual(st, 400)

        # Principal unlock -> meal succeeds
        st, _, _ = invoke_http("POST", "/api/erp/pm-poshan/month-lock", {"month_key": "2026-09", "action": "UNLOCK", "remarks": "Need one correction"}, self._hdr(prin_ck))
        self.assertEqual(st, 200)
        st, _, _ = invoke_http(
            "POST",
            "/api/erp/pm-poshan/meals",
            {"meal_date": "2026-09-10", "class_band": "UPPER_PRIMARY", "eligible_students": 40, "meals_served": 35, "menu_served": "Rice & Dal"},
            self._hdr(off_ck),
        )
        self.assertEqual(st, 200)

    def test_stage_c_exam_logistics_and_verify(self):
        off_ck = self._login("_m8_off", "Off@2026", "office")
        prin_ck = self._login("_m8_prin", "Prin@2026", "principal")
        acad_ck = self._login("_m8_acad", "Acad@2026", "academic")
        invoke_http("POST", "/api/erp/office-roles/select", {"role_code": "office", "target_route": "erp-academics"}, self._hdr(off_ck))
        st_meta, _, _ = invoke_http("GET", "/api/erp/academics/meta", headers={"Cookie": off_ck})
        self.assertEqual(st_meta, 200)

        with dbm.connect() as conn:
            sid = conn.execute("SELECT id FROM academic_sessions WHERE is_active=1 ORDER BY id DESC LIMIT 1").fetchone()["id"]
            secs = conn.execute("SELECT id, name FROM sections LIMIT 2").fetchall()
            subs = conn.execute("SELECT id, name FROM subjects LIMIT 2").fetchall()
            tchr = conn.execute("SELECT id, name FROM teachers LIMIT 1").fetchone()
            cls_id = conn.execute("SELECT class_id FROM sections WHERE id=?", (secs[0]["id"],)).fetchone()["class_id"]
            # Create or fetch staff profile for approved leave clash test
            stf = conn.execute("SELECT id FROM erp_staff_profiles WHERE teacher_id=?", (tchr["id"],)).fetchone()
            if not stf:
                conn.execute(
                    "INSERT INTO erp_staff_profiles (teacher_id, employee_code, full_name, staff_category, service_status) VALUES (?, ?, ?, 'TEACHING', 'ACTIVE')",
                    (tchr["id"], f"EMP-M8-{tchr['id']}", tchr["name"]),
                )
                stf_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            else:
                stf_id = stf["id"]
            conn.execute(
                "INSERT INTO erp_staff_leaves (staff_id, leave_type, start_date, end_date, days_count, reason, status) VALUES (?, 'CASUAL', '2026-10-20', '2026-10-21', 2, 'Family work', 'APPROVED')",
                (stf_id,),
            )
            conn.commit()

        # Create exam + 2 subjects via Academic
        st, _, raw = invoke_http(
            "POST",
            "/api/erp/exams",
            {"exam_name": "M8 Unit Test", "exam_type": "UNIT_TEST", "class_id": cls_id},
            self._hdr(acad_ck),
        )
        self.assertEqual(st, 200, raw)
        exam_id = json.loads(raw)["exam"]["id"]
        for srow in subs[:2]:
            st_s, _, raw_s = invoke_http(
                "POST",
                f"/api/erp/exams/{exam_id}/subjects",
                {"section_id": secs[0]["id"], "subject_id": srow["id"], "max_theory": 50, "max_practical": 0, "max_internal": 0},
                self._hdr(acad_ck),
            )
            self.assertEqual(st_s, 200, raw_s)
        st, _, raw = invoke_http("GET", f"/api/erp/exams/{exam_id}/logistics", headers={"Cookie": off_ck})
        self.assertEqual(st, 200, raw)
        es_list = json.loads(raw)["routine"]
        self.assertGreaterEqual(len(es_list), 2)

        # Routine slot room clash guard
        st, _, _ = invoke_http(
            "POST",
            f"/api/erp/exams/subjects/{es_list[0]['id']}/schedule",
            {"exam_date": "2026-10-19", "start_time": "09:30", "end_time": "12:00", "room_no": "Hall-1"},
            self._hdr(off_ck),
        )
        self.assertEqual(st, 200)
        st, _, _ = invoke_http(
            "POST",
            f"/api/erp/exams/subjects/{es_list[1]['id']}/schedule",
            {"exam_date": "2026-10-19", "start_time": "09:30", "end_time": "12:00", "room_no": "Hall-1"},
            self._hdr(off_ck),
        )
        self.assertEqual(st, 400)

        # Invigilation leave clash guard
        st, _, _ = invoke_http(
            "POST",
            f"/api/erp/exams/{exam_id}/duties",
            {"teacher_id": tchr["id"], "duty_date": "2026-10-20", "start_time": "09:30", "end_time": "12:00", "room_no": "Hall-1"},
            self._hdr(off_ck),
        )
        self.assertEqual(st, 400)
        st, _, _ = invoke_http(
            "POST",
            f"/api/erp/exams/{exam_id}/duties",
            {"teacher_id": tchr["id"], "duty_date": "2026-10-19", "start_time": "09:30", "end_time": "12:00", "room_no": "Hall-1"},
            self._hdr(off_ck),
        )
        self.assertEqual(st, 200)

        # Admit a student for seating & marks verification test
        st_stu, _, raw_stu = invoke_http(
            "POST",
            "/api/erp/students",
            {"full_name": "Exam Candidate M8", "gender": "F", "section_id": secs[0]["id"], "session_id": sid, "roll_no": "12", "guardian_name": "Guardian M8"},
            self._hdr(off_ck),
        )
        self.assertEqual(st_stu, 200, raw_stu)
        enrol_id = json.loads(raw_stu)["enrolments"][0]["id"]

        # Room seating generation
        st, _, raw = invoke_http(
            "POST",
            f"/api/erp/exams/{exam_id}/seating",
            {"section_id": secs[0]["id"], "room_no": "Hall-1", "room_capacity": 20},
            self._hdr(off_ck),
        )
        self.assertEqual(st, 200, raw)
        self.assertGreaterEqual(len(json.loads(raw)["seating"]), 1)

        # Marks verification RBAC (Office 403 -> Principal 400 before marks -> 200 after marks)
        st, _, _ = invoke_http("POST", f"/api/erp/exams/subjects/{es_list[0]['id']}/verify", {}, self._hdr(off_ck))
        self.assertEqual(st, 403)
        st, _, _ = invoke_http("POST", f"/api/erp/exams/subjects/{es_list[0]['id']}/verify", {}, self._hdr(prin_ck))
        self.assertEqual(st, 400)
        st_mk, _, raw_mk = invoke_http(
            "POST",
            f"/api/erp/exams/subjects/{es_list[0]['id']}/marks",
            {"records": [{"enrolment_id": enrol_id, "theory_marks": 41, "internal_marks": 0, "status": "PRESENT"}]},
            self._hdr(acad_ck),
        )
        self.assertEqual(st_mk, 200, raw_mk)
        st, _, raw = invoke_http("POST", f"/api/erp/exams/subjects/{es_list[0]['id']}/verify", {}, self._hdr(prin_ck))
        self.assertEqual(st, 200, raw)
        self.assertEqual(json.loads(raw)["exam_subject"]["verified_by"], "_m8_prin")

    def test_stage_d_student_tc_and_staff_duties_vault(self):
        off_ck = self._login("_m8_off", "Off@2026", "office")
        prin_ck = self._login("_m8_prin", "Prin@2026", "principal")
        invoke_http("POST", "/api/erp/office-roles/select", {"role_code": "office", "target_route": "students-import"}, self._hdr(off_ck))

        with dbm.connect() as conn:
            sid = conn.execute("SELECT id FROM academic_sessions WHERE is_active=1 ORDER BY id DESC LIMIT 1").fetchone()["id"]
            sec = conn.execute("SELECT id FROM sections LIMIT 1").fetchone()

        # Admit student -> Character PDF OK -> TC PDF blocked before TC -> Issue TC -> Duplicate TC blocked -> TC PDF OK
        st, _, raw = invoke_http(
            "POST",
            "/api/erp/students",
            {"full_name": "Niharika Gogoi", "gender": "F", "section_id": sec["id"], "session_id": sid, "roll_no": "99", "guardian_name": "P. Gogoi"},
            self._hdr(off_ck),
        )
        self.assertEqual(st, 200, raw)
        stu_id = json.loads(raw)["profile"]["id"]

        st, _, pdf_char = invoke_http("GET", f"/api/erp/students/{stu_id}/certificate-pdf?type=CHARACTER", headers={"Cookie": off_ck})
        self.assertEqual(st, 200)
        self.assertTrue(pdf_char.startswith(b"%PDF-1.4"))

        st, _, _ = invoke_http("GET", f"/api/erp/students/{stu_id}/certificate-pdf?type=TC", headers={"Cookie": off_ck})
        self.assertEqual(st, 400)

        st, _, raw = invoke_http("POST", f"/api/erp/students/{stu_id}/tc", {"action": "TRANSFERRED", "tc_reason": "Parent Transfer"}, self._hdr(prin_ck))
        self.assertEqual(st, 200, raw)
        tc_no = json.loads(raw)["profile"]["tc_number"]
        self.assertTrue(tc_no)

        # Duplicate TC blocked
        st, _, _ = invoke_http("POST", f"/api/erp/students/{stu_id}/tc", {"action": "TRANSFERRED", "tc_reason": "Retry"}, self._hdr(prin_ck))
        self.assertEqual(st, 400)

        st, _, raw = invoke_http("GET", f"/api/erp/students/tc-register?search={tc_no}", headers={"Cookie": off_ck})
        self.assertEqual(st, 200, raw)
        self.assertEqual(len(json.loads(raw)["items"]), 1)

        st, _, pdf_tc = invoke_http("GET", f"/api/erp/students/{stu_id}/certificate-pdf?type=TC", headers={"Cookie": off_ck})
        self.assertEqual(st, 200)
        self.assertTrue(pdf_tc.startswith(b"%PDF-1.4"))

        # Staff duties & service vault upload/download
        st, _, raw = invoke_http(
            "POST",
            "/api/erp/staff",
            {"full_name": "Dipika Saikia", "employee_code": "M8-STF-01", "staff_category": "TEACHING", "designation": "Assistant Teacher", "date_of_birth": "1982-04-10", "date_of_retirement": "2042-04-30"},
            self._hdr(off_ck),
        )
        self.assertEqual(st, 200, raw)
        stf_id = json.loads(raw)["profile"]["id"]

        st, _, raw = invoke_http(
            "POST",
            "/api/erp/staff/duties",
            {"staff_id": stf_id, "duty_category": "COMMITTEE", "title": "Admission Desk", "start_date": "2026-08-12", "end_date": "2026-08-14", "venue": "Office Hall"},
            self._hdr(off_ck),
        )
        self.assertEqual(st, 200, raw)

        fake_pdf = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF"
        st, _, raw = invoke_http(
            "POST",
            f"/api/erp/staff/{stf_id}/documents",
            {"filename": "service_order.pdf", "mime_type": "application/pdf", "doc_type": "SERVICE_DOC", "content_base64": base64.b64encode(fake_pdf).decode("ascii")},
            self._hdr(off_ck),
        )
        self.assertEqual(st, 200, raw)
        doc_id = json.loads(raw)["document"]["id"]

        st, _, raw = invoke_http("GET", "/api/erp/staff/duties", headers={"Cookie": off_ck})
        self.assertEqual(st, 200, raw)
        ddata = json.loads(raw)
        self.assertTrue(any(d["title"] == "Admission Desk" for d in ddata["duties"]))
        self.assertTrue(any(m["employee_code"] == "M8-STF-01" for m in ddata["milestones"]))

        st, _, dl_bytes = invoke_http("GET", f"/api/erp/staff/documents/{doc_id}/download", headers={"Cookie": off_ck})
        self.assertEqual(st, 200)
        self.assertEqual(dl_bytes, fake_pdf)

    def test_stage_e_finance_budget_bills_uc_and_period_lock(self):
        off_ck = self._login("_m8_off", "Off@2026", "office")
        prin_ck = self._login("_m8_prin", "Prin@2026", "principal")
        tchr_ck = self._login("_m8_tchr", "Tchr@2026", "teacher")
        invoke_http("POST", "/api/erp/office-roles/select", {"role_code": "office", "target_route": "erp-finance"}, self._hdr(off_ck))

        # Teacher blocked from Finance
        st, _, _ = invoke_http("GET", "/api/erp/finance/overview", headers={"Cookie": tchr_ck})
        self.assertEqual(st, 403)

        # Create Fund + revise budget
        st, _, raw = invoke_http(
            "POST",
            "/api/erp/finance/funds",
            {"fund_name": "Samagra M8 Grant", "fund_code": "SAM-M8", "source_type": "SAMAGRA_SHIKSHA", "opening_balance": 20000, "allocated_budget": 10000},
            self._hdr(off_ck),
        )
        self.assertEqual(st, 200, raw)
        fund_id = json.loads(raw)["fund"]["id"]

        st, _, raw = invoke_http(
            "POST",
            f"/api/erp/finance/funds/{fund_id}/budget",
            {"allocated_budget": 25000, "remarks": "Q2 supplementary ceiling"},
            self._hdr(off_ck),
        )
        self.assertEqual(st, 200, raw)
        self.assertEqual(json.loads(raw)["fund"]["allocated_budget"], 25000.0)

        # Post voucher + attach bill + Principal approval
        st, _, raw = invoke_http(
            "POST",
            "/api/erp/finance/transactions",
            {"fund_id": fund_id, "txn_type": "PAYMENT", "ledger_book": "BANK", "txn_date": "2026-10-08", "amount": 5000, "category": "Lab Equipment", "party_name": "Assam Science Traders"},
            self._hdr(off_ck),
        )
        self.assertEqual(st, 200, raw)
        txn_id = json.loads(raw)["transaction"]["id"]

        bill_pdf = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF"
        st, _, raw = invoke_http(
            "POST",
            f"/api/erp/finance/transactions/{txn_id}/bill",
            {"filename": "lab_invoice.pdf", "mime_type": "application/pdf", "content_base64": base64.b64encode(bill_pdf).decode("ascii")},
            self._hdr(off_ck),
        )
        self.assertEqual(st, 200, raw)
        bill_doc_id = json.loads(raw)["attachment"]["doc_id"]

        st, _, dl_bill = invoke_http("GET", f"/api/erp/finance/bills/{bill_doc_id}/download", headers={"Cookie": off_ck})
        self.assertEqual(st, 200)
        self.assertEqual(dl_bill, bill_pdf)

        # Voucher approval RBAC (Office 403 -> Principal 200)
        st, _, _ = invoke_http("POST", f"/api/erp/finance/transactions/{txn_id}/approve", {"decision": "APPROVED"}, self._hdr(off_ck))
        self.assertEqual(st, 403)
        st, _, raw = invoke_http("POST", f"/api/erp/finance/transactions/{txn_id}/approve", {"decision": "APPROVED", "remarks": "Checked bill"}, self._hdr(prin_ck))
        self.assertEqual(st, 200, raw)
        self.assertEqual(json.loads(raw)["transaction"]["approval_status"], "APPROVED")

        # Financial Period Lock + blocked posting
        st, _, _ = invoke_http("POST", "/api/erp/finance/period-lock", {"period_key": "2026-10", "action": "SUBMIT"}, self._hdr(off_ck))
        self.assertEqual(st, 200)
        st, _, _ = invoke_http("POST", "/api/erp/finance/period-lock", {"period_key": "2026-10", "action": "APPROVE"}, self._hdr(off_ck))
        self.assertEqual(st, 403)
        st, _, raw = invoke_http("POST", "/api/erp/finance/period-lock", {"period_key": "2026-10", "action": "APPROVE", "remarks": "Oct closed"}, self._hdr(prin_ck))
        self.assertEqual(st, 200, raw)
        self.assertEqual(json.loads(raw)["period_lock"]["status"], "LOCKED")

        st, _, _ = invoke_http(
            "POST",
            "/api/erp/finance/transactions",
            {"fund_id": fund_id, "txn_type": "PAYMENT", "ledger_book": "BANK", "txn_date": "2026-10-15", "amount": 500, "category": "Stationery"},
            self._hdr(off_ck),
        )
        self.assertEqual(st, 400)

        # UC Draft Summary & PDF
        st, _, raw = invoke_http("GET", "/api/erp/finance/uc-summary", headers={"Cookie": off_ck})
        self.assertEqual(st, 200, raw)
        uc = json.loads(raw)
        self.assertFalse(uc["is_official"])
        self.assertIn("DRAFT FOR REVIEW", uc["banner"])
        sam_row = next(r for r in uc["rows"] if r["fund_code"] == "SAM-M8")
        self.assertEqual(sam_row["expenditure"], 5000.0)
        self.assertEqual(sam_row["utilization_pct"], 20.0)

        st, hdr_uc, uc_pdf = invoke_http("GET", "/api/erp/finance/uc-summary/pdf", headers={"Cookie": off_ck})
        self.assertEqual(st, 200)
        self.assertEqual(hdr_uc.get("Content-Type"), "application/pdf")
        self.assertTrue(uc_pdf.startswith(b"%PDF-1.4"))


if __name__ == "__main__":
    unittest.main()
