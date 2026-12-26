"""End-to-end verification suite for the Staff Management Module (Activities 1-5, Self-Service, RBAC & 24 Reports)."""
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
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost", "User-Agent: StaffMgmtTest/1.0"]
    for k, v in hdrs.items():
        lines.append(f"{k}: {v}")
    raw_req = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body_bytes

    sock = _InMemorySocket(raw_req)
    app.Handler(sock, ("127.0.0.1", 55092), _DummyServer())
    raw_resp = sock._wfile.getvalue()
    head_part, _, payload = raw_resp.partition(b"\r\n\r\n")
    status_line, _, header_block = head_part.decode("iso-8859-1").partition("\r\n")
    status_code = int(status_line.split(" ")[1])
    parsed_headers = dict(email.message_from_string(header_block).items())
    return status_code, parsed_headers, payload


class StaffManagementSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="stf_v2_")
        cls.test_db = os.path.join(cls.tmpdir, "test_stf_v2.db")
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

            # Seed one teacher record linked to _sm_tchr
            conn.execute("INSERT INTO teachers (name, email, phone, department) VALUES ('SM Linked Teacher', 'smt@school.edu', '9864000011', 'Science')")
            cls.linked_tid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            erp.ensure_master_schema(conn)

            for uname, pw, role, fname, tid in (
                ("_sm_prin", "Prin@2026", "principal", "SM Principal", None),
                ("_sm_off", "Off@2026", "office", "SM Office Clerk", None),
                ("_sm_acad", "Acad@2026", "academic", "SM Academic", None),
                ("_sm_aud", "Audit@2026", "auditor", "SM Auditor", None),
                ("_sm_tchr", "Tchr@2026", "teacher", "SM Teacher", cls.linked_tid),
                ("_sm_pm", "Pm@2026", "pm_poshan", "SM PM POSHAN", None),
            ):
                conn.execute("DELETE FROM users WHERE username=?", (uname,))
                conn.execute(
                    "INSERT INTO users (username, password_hash, role, full_name, teacher_id, active, wing) VALUES (?, ?, ?, ?, ?, 1, 'all')",
                    (uname, dbm.hash_password(pw), role, fname, tid),
                )
            erp.set_user_specialized_roles(
                conn,
                int(conn.execute("SELECT id FROM users WHERE username='_sm_off'").fetchone()["id"]),
                ["office"],
                {"username": "_sm_prin", "role": "principal"},
            )
            cls.teacher_staff_id = int(
                conn.execute("SELECT id FROM erp_staff_profiles WHERE teacher_id=?", (cls.linked_tid,)).fetchone()["id"]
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

    def test_01_staff_master_masking_photo_import_archive_and_rbac(self):
        off_ck = self._login("_sm_off", "Off@2026", "office")
        prin_ck = self._login("_sm_prin", "Prin@2026", "principal")
        aud_ck = self._login("_sm_aud", "Audit@2026", "auditor")
        tch_ck = self._login("_sm_tchr", "Tchr@2026", "teacher")
        pm_ck = self._login("_sm_pm", "Pm@2026", "pm_poshan")
        invoke_http("POST", "/api/erp/office-roles/select", {"role_code": "office", "target_route": "erp-staff"}, self._hdr(off_ck))

        # RBAC: Teacher & PM POSHAN blocked from /api/erp/staff directory
        self.assertEqual(invoke_http("GET", "/api/erp/staff", headers={"Cookie": tch_ck})[0], 403)
        self.assertEqual(invoke_http("GET", "/api/erp/staff", headers={"Cookie": pm_ck})[0], 403)
        self.assertEqual(invoke_http("POST", "/api/erp/staff", {"full_name": "Denied"}, self._hdr(aud_ck))[0], 403)

        # Validation checks: bad email / bad PIN
        st_bad_pin, _, _ = invoke_http(
            "POST", "/api/erp/staff",
            {"full_name": "Bad Pin Staff", "pin_code": "123"},
            self._hdr(off_ck),
        )
        self.assertEqual(st_bad_pin, 400)

        # Create complete staff record with sensitive PAN/PRAN/Bank & DOB
        st_cr, _, raw_cr = invoke_http(
            "POST", "/api/erp/staff",
            {
                "employee_code": "SM-EMP-101",
                "full_name": "Purnima Gogoi",
                "full_name_as": "পূৰ্ণিমা গগৈ",
                "staff_category": "TEACHING",
                "designation": "Post Graduate Teacher",
                "department": "Assamese",
                "specialization_subject": "Assamese",
                "qualification": "M.A.",
                "prof_qualification": "B.Ed.",
                "date_of_birth": "1980-04-10",
                "date_of_joining": "2010-08-01",
                "pay_scale_level": "PB-3 / Grade IV",
                "current_basic_pay": 42500,
                "service_book_no": "SB-FGHS-101",
                "pan_no": "ABCDE1234F",
                "pran_no": "110099887766",
                "bank_account_no": "302211445566",
                "bank_ifsc": "SBIN0000181",
                "bank_name": "SBI Sivasagar",
                "pin_code": "785640",
                "phone": "9854001122",
                "email": "purnima@school.edu",
            },
            self._hdr(off_ck),
        )
        self.assertEqual(st_cr, 200, raw_cr.decode("utf-8"))
        created = json.loads(raw_cr)["profile"]
        sid = created["id"]
        # Age-60 Assam default retirement auto-calculated
        self.assertEqual(created["date_of_retirement"], "2040-04-30")
        # Sensitive masked for Office & List, unmasked for Principal
        self.assertEqual(created["bank_account_no"], "XXXXXXXX5566")
        self.assertTrue(created["sensitive_restricted"])

        st_det_prin, _, raw_dp = invoke_http("GET", f"/api/erp/staff/{sid}", headers={"Cookie": prin_ck})
        self.assertEqual(st_det_prin, 200)
        dp = json.loads(raw_dp)["profile"]
        self.assertFalse(dp["sensitive_restricted"])
        self.assertEqual(dp["pan_no"], "ABCDE1234F")
        self.assertEqual(dp["bank_account_no"], "302211445566")

        # Auditor list view strictly scrubbed
        st_aud_l, _, raw_al = invoke_http("GET", "/api/erp/staff?q=Purnima", headers={"Cookie": aud_ck})
        self.assertEqual(st_aud_l, 200)
        row_a = json.loads(raw_al)["items"][0]
        self.assertEqual(row_a["pan_no"], "XXXXXX234F")
        self.assertEqual(row_a["bank_account_no"], "XXXXXXXX5566")

        # Photo upload (1x1 PNG)
        png_1x1 = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+ip1sAAAAASUVORK5CYII=")
        st_ph, _, raw_ph = invoke_http(
            "POST", f"/api/erp/staff/{sid}/photo",
            {"filename": "staff_purnima.png", "content_base64": base64.b64encode(png_1x1).decode("ascii")},
            self._hdr(off_ck),
        )
        self.assertEqual(st_ph, 200, raw_ph.decode("utf-8"))
        self.assertTrue(json.loads(raw_ph)["doc_id"] > 0)

        # Staff Template XLSX + Bulk CSV Import (dry run + commit)
        st_tpl, _, raw_tpl = invoke_http("GET", "/api/erp/staff/template", headers={"Cookie": off_ck})
        self.assertEqual(st_tpl, 200)
        with zipfile.ZipFile(BytesIO(raw_tpl), "r") as zf:
            self.assertIn("xl/workbook.xml", zf.namelist())

        csv_txt = "Employee Code,Full Name,Category,Designation,Department,Joining Date,Mobile\nSM-IMP-01,Madhuri Saikia,NON_TEACHING,UDA,Office,2020-02-01,9954001199\n"
        csv_b64 = base64.b64encode(csv_txt.encode("utf-8")).decode("ascii")
        st_imp_prev, _, raw_iprev = invoke_http(
            "POST", "/api/erp/staff/import",
            {"filename": "staff_batch.csv", "content_base64": csv_b64, "commit": False},
            self._hdr(off_ck),
        )
        self.assertEqual(st_imp_prev, 200)
        self.assertEqual(json.loads(raw_iprev)["summary"]["valid"], 1)

        st_imp_go, _, raw_igo = invoke_http(
            "POST", "/api/erp/staff/import",
            {"filename": "staff_batch.csv", "content_base64": csv_b64, "commit": True},
            self._hdr(off_ck),
        )
        self.assertEqual(st_imp_go, 200)
        self.assertEqual(json.loads(raw_igo)["inserted"], 1)

        # Archive blocked for Office (403); allowed for Principal -> Restore
        self.assertEqual(invoke_http("POST", f"/api/erp/staff/{sid}/archive", {"reason": "Retired"}, self._hdr(off_ck))[0], 403)
        st_ar, _, raw_ar = invoke_http("POST", f"/api/erp/staff/{sid}/archive", {"reason": "Transferred out"}, self._hdr(prin_ck))
        self.assertEqual(st_ar, 200)
        self.assertEqual(json.loads(raw_ar)["profile"]["is_archived"], 1)
        st_rs, _, raw_rs = invoke_http("POST", f"/api/erp/staff/{sid}/restore", {"reason": "Rejoined"}, self._hdr(prin_ck))
        self.assertEqual(st_rs, 200)
        self.assertEqual(json.loads(raw_rs)["profile"]["is_archived"], 0)

        # Live dashboard KPIs
        st_dsh, _, raw_dsh = invoke_http("GET", "/api/erp/staff/dashboard", headers={"Cookie": off_ck})
        self.assertEqual(st_dsh, 200)
        dsh = json.loads(raw_dsh)
        for k in ("total_staff", "teaching_staff", "non_teaching_staff", "active_staff", "on_leave_today", "pending_leaves", "upcoming_duties", "retired_staff", "incomplete_service_records"):
            self.assertIn(k, dsh)

    def test_02_leave_config_balances_self_approval_block_and_workflow(self):
        prin_ck = self._login("_sm_prin", "Prin@2026", "principal")
        acad_ck = self._login("_sm_acad", "Acad@2026", "academic")
        tch_ck = self._login("_sm_tchr", "Tchr@2026", "teacher")

        # Principal configures new leave type & allocates balance
        st_lt, _, raw_lt = invoke_http(
            "POST", "/api/erp/leaves/types",
            {"code": "CHILD_CARE", "name": "Child Care Leave", "annual_default_days": 0, "exclude_holidays": False},
            self._hdr(prin_ck),
        )
        self.assertEqual(st_lt, 200, raw_lt.decode("utf-8"))

        st_bal, _, raw_bal = invoke_http(
            "POST", "/api/erp/leaves/balances",
            {"staff_id": self.teacher_staff_id, "leave_code": "CASUAL", "allocated_days": 12, "carried_forward": 0, "remarks": "Verified"},
            self._hdr(prin_ck),
        )
        self.assertEqual(st_bal, 200, raw_bal.decode("utf-8"))

        # Teacher saves draft -> submits -> Academic returns -> Teacher edits & resubmits -> Principal approves
        st_dr, _, raw_dr = invoke_http(
            "POST", "/api/erp/leaves",
            {"leave_type": "CASUAL", "start_date": "2026-12-14", "end_date": "2026-12-15", "reason": "Draft checkup", "as_draft": True},
            self._hdr(tch_ck),
        )
        self.assertEqual(st_dr, 200, raw_dr.decode("utf-8"))
        lid = json.loads(raw_dr)["leave"]["id"]
        self.assertEqual(json.loads(raw_dr)["leave"]["status"], "DRAFT")

        # Submit draft -> PENDING
        st_sub, _, raw_sub = invoke_http("PUT", f"/api/erp/leaves/{lid}", {"submit": True}, self._hdr(tch_ck))
        self.assertEqual(st_sub, 200)
        self.assertEqual(json.loads(raw_sub)["leave"]["status"], "PENDING")

        # Academic returns for correction
        st_ret, _, raw_ret = invoke_http(
            "POST", f"/api/erp/leaves/{lid}/review",
            {"decision": "RETURNED", "review_note": "Specify exact reliever"},
            self._hdr(acad_ck),
        )
        self.assertEqual(st_ret, 200)
        self.assertEqual(json.loads(raw_ret)["leave"]["status"], "RETURNED")

        # Teacher edits & resubmits
        st_re, _, raw_re = invoke_http(
            "PUT", f"/api/erp/leaves/{lid}",
            {"reason": "Family ceremony with substitute arranged", "submit": True},
            self._hdr(tch_ck),
        )
        self.assertEqual(st_re, 200)
        self.assertEqual(json.loads(raw_re)["leave"]["status"], "PENDING")

        # Balance BEFORE approval must still be 0 used
        st_b0, _, raw_b0 = invoke_http("GET", "/api/erp/leaves/balances", headers={"Cookie": tch_ck})
        self.assertEqual(st_b0, 200)
        self.assertEqual(json.loads(raw_b0)["items"][0]["used_days"], 0)

        # Principal approves -> used_days increases by days_count (2)
        st_app, _, raw_app = invoke_http(
            "POST", f"/api/erp/leaves/{lid}/review",
            {"decision": "APPROVED", "review_note": "Sanctioned"},
            self._hdr(prin_ck),
        )
        self.assertEqual(st_app, 200, raw_app.decode("utf-8"))
        self.assertEqual(json.loads(raw_app)["leave"]["status"], "APPROVED")

        st_b1, _, raw_b1 = invoke_http("GET", "/api/erp/leaves/balances", headers={"Cookie": tch_ck})
        b1 = json.loads(raw_b1)["items"][0]
        self.assertEqual(b1["used_days"], 2.0)
        self.assertEqual(b1["remaining_days"], 10.0)

        # Self-approval test: link Principal user to a staff profile, apply leave, confirm self-approve is 403
        with dbm.connect() as conn:
            puid = int(conn.execute("SELECT id FROM users WHERE username='_sm_prin'").fetchone()["id"])
            res_p = erp.staff.create_staff_member(conn, {"employee_code": "SM-PRIN-01", "full_name": "SM Principal", "staff_category": "ADMINISTRATION"}, {"username": "sys", "role": "super_admin"})
            prin_stf_id = res_p["profile"]["id"]
            conn.execute("UPDATE erp_staff_profiles SET user_id=? WHERE id=?", (puid, prin_stf_id))
            conn.commit()
        st_plv, _, raw_plv = invoke_http(
            "POST", "/api/erp/leaves",
            {"staff_id": prin_stf_id, "leave_type": "CASUAL", "start_date": "2026-12-22", "end_date": "2026-12-22", "reason": "Official camp"},
            self._hdr(prin_ck),
        )
        self.assertEqual(st_plv, 200)
        self_lid = json.loads(raw_plv)["leave"]["id"]
        self.assertEqual(
            invoke_http("POST", f"/api/erp/leaves/{self_lid}/review", {"decision": "APPROVED"}, self._hdr(prin_ck))[0],
            403,
        )

    def test_03_duties_conflicts_override_and_order_pdf(self):
        off_ck = self._login("_sm_off", "Off@2026", "office")
        prin_ck = self._login("_sm_prin", "Prin@2026", "principal")
        invoke_http("POST", "/api/erp/office-roles/select", {"role_code": "office", "target_route": "erp-staff"}, self._hdr(off_ck))

        st_cats, _, raw_cats = invoke_http("GET", "/api/erp/staff/duty-categories", headers={"Cookie": off_ck})
        self.assertEqual(st_cats, 200)
        cats = json.loads(raw_cats)["items"]
        self.assertGreaterEqual(len(cats), 14)

        # Assign Gunotsav duty to Teacher
        st_d1, _, raw_d1 = invoke_http(
            "POST", "/api/erp/staff/duties",
            {
                "staff_ids": [self.teacher_staff_id],
                "duty_category": "GUNOTSAV",
                "title": "Gunotsav External Assessment Desk",
                "start_date": "2026-12-28",
                "end_date": "2026-12-28",
                "start_time": "09:00",
                "end_time": "13:00",
                "venue": "Main Hall",
                "priority": "HIGH",
            },
            self._hdr(off_ck),
        )
        self.assertEqual(st_d1, 200, raw_d1.decode("utf-8"))
        duty_id = json.loads(raw_d1)["duty"]["id"]

        # Overlapping time slot on same date rejected cleanly for Office (400)
        st_ov, _, _ = invoke_http(
            "POST", "/api/erp/staff/duties",
            {
                "staff_id": self.teacher_staff_id,
                "duty_category": "INVIGILATION",
                "title": "Conflicting Invigilation",
                "start_date": "2026-12-28",
                "end_date": "2026-12-28",
                "start_time": "11:00",
                "end_time": "14:00",
                "venue": "Room 3",
            },
            self._hdr(off_ck),
        )
        self.assertEqual(st_ov, 400)

        # Leave overlap blocked (2026-12-14 is approved leave from test_02), Principal can override WITH reason
        st_lv_blk, _, _ = invoke_http(
            "POST", "/api/erp/staff/duties",
            {"staff_id": self.teacher_staff_id, "duty_category": "EMERGENCY", "title": "Urgent Duty", "start_date": "2026-12-14", "end_date": "2026-12-14"},
            self._hdr(off_ck),
        )
        self.assertEqual(st_lv_blk, 400)

        st_ovr, _, raw_ovr = invoke_http(
            "POST", "/api/erp/staff/duties",
            {
                "staff_id": self.teacher_staff_id,
                "duty_category": "EMERGENCY",
                "title": "Urgent District Verification",
                "start_date": "2026-12-14",
                "end_date": "2026-12-14",
                "override_reason": "Board emergency directive approved by Principal",
            },
            self._hdr(prin_ck),
        )
        self.assertEqual(st_ovr, 200, raw_ovr.decode("utf-8"))
        self.assertIn("Board emergency directive", json.loads(raw_ovr)["duty"]["override_reason"])

        # Formal A4 Duty Order Print JSON + PDF export
        st_op, _, raw_op = invoke_http("GET", f"/api/erp/staff/duties/order-print?duty_id={duty_id}", headers={"Cookie": off_ck})
        self.assertEqual(st_op, 200)
        op = json.loads(raw_op)
        self.assertTrue(op["order_no"].startswith("ORD-DUTY-"))
        self.assertIn("FULESHWARI", op["school"]["name_en"])

        st_pdf, _, raw_pdf = invoke_http("GET", f"/api/erp/staff/duties/order-pdf?duty_id={duty_id}", headers={"Cookie": off_ck})
        self.assertEqual(st_pdf, 200)
        self.assertTrue(raw_pdf.startswith(b"%PDF-1.4"))

    def test_04_service_book_immutability_self_correction_and_24_reports(self):
        off_ck = self._login("_sm_off", "Off@2026", "office")
        prin_ck = self._login("_sm_prin", "Prin@2026", "principal")
        tch_ck = self._login("_sm_tchr", "Tchr@2026", "teacher")
        invoke_http("POST", "/api/erp/office-roles/select", {"role_code": "office", "target_route": "erp-staff"}, self._hdr(off_ck))

        # Office adds SUBMITTED service book entry (PROMOTION)
        st_sb, _, raw_sb = invoke_http(
            "POST", f"/api/erp/staff/{self.teacher_staff_id}/service-book",
            {
                "event_type": "PROMOTION",
                "effective_date": "2026-06-01",
                "old_value": "Assistant Teacher",
                "new_value": "Senior Graduate Teacher",
                "order_no": "DSE/ORD/2026/88",
                "submit_now": True,
            },
            self._hdr(off_ck),
        )
        self.assertEqual(st_sb, 200, raw_sb.decode("utf-8"))
        eid = json.loads(raw_sb)["entry"]["id"]

        # Office cannot verify (403)
        self.assertEqual(
            invoke_http("POST", f"/api/erp/staff/service-book/{eid}/verify", {"decision": "VERIFIED"}, self._hdr(off_ck))[0],
            403,
        )
        # Principal verifies -> updates staff designation + locks entry
        st_ver, _, raw_ver = invoke_http(
            "POST", f"/api/erp/staff/service-book/{eid}/verify",
            {"decision": "VERIFIED", "remarks": "Checked original DSE order"},
            self._hdr(prin_ck),
        )
        self.assertEqual(st_ver, 200, raw_ver.decode("utf-8"))
        self.assertEqual(json.loads(raw_ver)["entry"]["verification_status"], "VERIFIED")

        # Verified entry is immutable (400)
        st_mut = invoke_http(
            "PUT", f"/api/erp/staff/service-book/{eid}",
            {"new_value": "Tampered"},
            self._hdr(prin_ck),
        )[0]
        self.assertEqual(st_mut, 400)

        # Teacher Self-Service /api/erp/staff/me + Correction Request -> Principal Approve
        st_me, _, raw_me = invoke_http("GET", "/api/erp/staff/me", headers={"Cookie": tch_ck})
        self.assertEqual(st_me, 200, raw_me.decode("utf-8"))
        me_prof = json.loads(raw_me)["profile"]
        self.assertEqual(me_prof["designation"], "Senior Graduate Teacher")
        self.assertTrue(me_prof["sensitive_restricted"])

        st_cr, _, raw_cr = invoke_http(
            "POST", "/api/erp/staff/me/correction-request",
            {"phone": "9999888877", "present_address": "Station Chariali, Sivasagar", "reason": "New residence"},
            self._hdr(tch_ck),
        )
        self.assertEqual(st_cr, 200, raw_cr.decode("utf-8"))
        cid = json.loads(raw_cr)["request"]["id"]

        st_ap_c, _, raw_apc = invoke_http(
            "POST", f"/api/erp/staff/correction-requests/{cid}/review",
            {"decision": "APPROVED", "remarks": "Verified address proof"},
            self._hdr(prin_ck),
        )
        self.assertEqual(st_ap_c, 200)
        self.assertEqual(json.loads(raw_apc)["request"]["status"], "APPROVED")

        # 24 Reports Center: test all 24 report generators + XLSX/CSV/PDF export + CSP JS serve
        st_cat, _, raw_cat = invoke_http("GET", "/api/erp/staff/reports/catalog", headers={"Cookie": off_ck})
        self.assertEqual(st_cat, 200)
        cat = json.loads(raw_cat)["catalog"]
        self.assertEqual(len(cat), 24)
        for item in cat:
            st_r, _, raw_r = invoke_http(
                "POST", "/api/erp/staff/reports/generate",
                {"report_type": item["key"]},
                self._hdr(off_ck),
            )
            self.assertEqual(st_r, 200, f"Staff report {item['key']} failed: {raw_r!r}")

        for fmt in ("xlsx", "csv", "pdf"):
            st_ex, _, raw_ex = invoke_http(
                "GET",
                f"/api/erp/staff/reports/export?report_type=custom_report&format={fmt}&columns=employee_code,full_name,pan_masked,bank_account_masked",
                headers={"Cookie": off_ck},
            )
            self.assertEqual(st_ex, 200)
            if fmt == "pdf":
                self.assertTrue(raw_ex.startswith(b"%PDF-1.4"))
            elif fmt == "xlsx":
                with zipfile.ZipFile(BytesIO(raw_ex), "r") as zf:
                    self.assertIn("xl/workbook.xml", zf.namelist())
            else:
                self.assertIn("Emp Code", raw_ex.decode("utf-8-sig"))

        st_js, hdr_js, raw_js = invoke_http("GET", "/js/erp_staff_v2.js")
        self.assertEqual(st_js, 200)
        self.assertIn("script-src 'self'", hdr_js.get("Content-Security-Policy") or "")
        self.assertGreater(len(raw_js), 10000)


if __name__ == "__main__":
    unittest.main()
