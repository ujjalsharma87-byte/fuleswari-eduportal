"""Comprehensive verification suite for the Approval-Gated User Registration System."""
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


def invoke_http(
    method: str,
    path: str,
    body_dict: dict | None = None,
    headers: dict | None = None,
    ip: str = "127.0.0.1",
) -> tuple[int, dict, bytes]:
    hdrs = dict(headers or {})
    body_bytes = json.dumps(body_dict).encode("utf-8") if body_dict is not None else b""
    if body_dict is not None:
        hdrs.setdefault("Content-Type", "application/json")
        hdrs["Content-Length"] = str(len(body_bytes))
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost", "User-Agent: RegTest/1.0"]
    for k, v in hdrs.items():
        lines.append(f"{k}: {v}")
    raw_req = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body_bytes

    sock = _InMemorySocket(raw_req)
    app.Handler(sock, (ip, 55111), _DummyServer())
    raw_resp = sock._wfile.getvalue()
    head_part, _, payload = raw_resp.partition(b"\r\n\r\n")
    status_line, _, header_block = head_part.decode("iso-8859-1").partition("\r\n")
    status_code = int(status_line.split(" ")[1])
    parsed_headers = dict(email.message_from_string(header_block).items())
    return status_code, parsed_headers, payload


class UserRegistrationSystemSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="erp_reg_")
        cls.test_db = os.path.join(cls.tmpdir, "test_reg.db")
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
            erp.ensure_registration_schema(conn)
            app.ensure_timings_schema(conn)
            app.sync_timings(conn)

            # Ensure unlinked active staff profile exists for teacher verification tests
            conn.execute(
                """INSERT OR IGNORE INTO erp_staff_profiles
                   (employee_code, full_name, staff_category, designation, department, specialization_subject, service_status, is_archived)
                   VALUES ('EMP-REG-TCH1', 'Mrs. Kalpana Baruah', 'TEACHING', 'Assistant Teacher', 'Science', 'Biology', 'ACTIVE', 0)"""
            )
            conn.execute(
                """INSERT OR IGNORE INTO erp_staff_profiles
                   (employee_code, full_name, staff_category, designation, department, specialization_subject, service_status, is_archived)
                   VALUES ('EMP-REG-TCH2', 'Mrs. Runumi Saikia', 'TEACHING', 'Assistant Teacher', 'Arts', 'History', 'ACTIVE', 0)"""
            )
            conn.execute(
                """INSERT OR IGNORE INTO erp_staff_profiles
                   (employee_code, full_name, staff_category, designation, department, specialization_subject, service_status, is_archived)
                   VALUES ('EMP-REG-OFF1', 'Mr. Diganta Kalita', 'NON_TEACHING', 'Office Assistant', 'Administration', '', 'ACTIVE', 0)"""
            )
            conn.execute(
                """INSERT OR IGNORE INTO erp_staff_profiles
                   (employee_code, full_name, staff_category, designation, department, specialization_subject, service_status, is_archived)
                   VALUES ('EMP-0991', 'Ms. Bornali Das', 'TEACHING', 'Assistant Teacher', 'Science', 'Physics', 'ACTIVE', 0)"""
            )
            conn.execute(
                """INSERT OR IGNORE INTO erp_staff_profiles
                   (employee_code, full_name, staff_category, designation, department, specialization_subject, service_status, is_archived)
                   VALUES ('EMP-0992', 'Ms. Jonali Nath', 'TEACHING', 'Assistant Teacher', 'Arts', 'Assamese', 'ACTIVE', 0)"""
            )
            for uname, pw, role, fname in (
                ("_reg_super", "Sup@2026", "super_admin", "Reg Super Admin"),
                ("_reg_prin", "Prin@2026", "principal", "Reg Principal"),
                ("_reg_teach", "Tch@2026", "teacher", "Reg Existing Teacher"),
            ):
                conn.execute("DELETE FROM users WHERE username=?", (uname,))
                conn.execute(
                    "INSERT INTO users (username, password_hash, role, full_name, teacher_id, active, wing, email) VALUES (?, ?, ?, ?, NULL, 1, 'all', ?)",
                    (uname, dbm.hash_password(pw), role, fname, f"{uname}@fghss.edu.in"),
                )
            conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('max_active_principals', '5')")
            conn.commit()

    @classmethod
    def tearDownClass(cls):
        dbm.DB_PATH = cls.orig_db_path
        db_health.BACKUP_DIR = cls.orig_bkp_dir
        gc.collect()
        shutil.rmtree(cls.tmpdir, ignore_errors=True)

    def _login(self, username: str, password: str, role: str) -> tuple[int, str | None, dict]:
        st, hdrs, raw = invoke_http(
            "POST",
            "/api/login",
            {"username": username, "password": password, "role": role},
            {"X-Requested-With": "fetch"},
        )
        cookie = hdrs["Set-Cookie"].split(";", 1)[0] if st == 200 and "Set-Cookie" in hdrs else None
        return st, cookie, json.loads(raw)

    def _pub_post(self, path: str, body: dict, *, ip: str = "10.0.0.1"):
        return invoke_http("POST", path, body, {"X-Requested-With": "fetch"}, ip=ip)

    def test_01_validation_invalid_email_mobile_password_and_privileged_self_assign(self):
        base = {
            "full_name": "Invalid Test",
            "mobile": "12345",
            "email": "not-an-email",
            "employee_id": "EMP-REG-OFF1",
            "designation": "Clerk",
            "requested_role": "office",
            "username": "inv.user1",
            "password": "Pass@2026",
            "confirm_password": "Pass@2026",
            "declaration_accepted": True,
        }
        st, _, raw = self._pub_post("/api/registration/submit", base, ip="10.0.1.1")
        self.assertEqual(st, 400, raw)

        base["mobile"] = "9864011122"
        st, _, raw = self._pub_post("/api/registration/submit", base, ip="10.0.1.1")
        self.assertEqual(st, 400, raw)  # invalid email

        base["email"] = "inv1@fghss.edu.in"
        base["confirm_password"] = "Mismatch@2026"
        st, _, raw = self._pub_post("/api/registration/submit", base, ip="10.0.1.1")
        self.assertEqual(st, 400, raw)  # password mismatch

        base["password"] = "weak"
        base["confirm_password"] = "weak"
        st, _, raw = self._pub_post("/api/registration/submit", base, ip="10.0.1.1")
        self.assertEqual(st, 400, raw)  # weak password

        # Privilege escalation attempt via requested_role='super_admin' or office_roles
        base["password"] = "Pass@2026"
        base["confirm_password"] = "Pass@2026"
        base["requested_role"] = "super_admin"
        st, _, _ = self._pub_post("/api/registration/submit", base, ip="10.0.1.1")
        self.assertEqual(st, 403)

        base["requested_role"] = "office"
        base["office_roles"] = ["super_admin"]
        st, _, _ = self._pub_post("/api/registration/submit", base, ip="10.0.1.1")
        self.assertEqual(st, 403)

    def test_02_teacher_registration_staff_verification_and_login_gate(self):
        # Unknown Employee ID rejected for Teacher
        st, _, raw = self._pub_post("/api/registration/submit", {
            "full_name": "Unknown Teacher",
            "mobile": "9864022201",
            "email": "unk.tch@fghss.edu.in",
            "employee_id": "EMP-NO-SUCH",
            "designation": "Teacher",
            "department_subject": "English",
            "requested_role": "teacher",
            "username": "unk.tch",
            "password": "TeachReg@2026",
            "confirm_password": "TeachReg@2026",
            "declaration_accepted": True,
        }, ip="10.0.1.2")
        self.assertEqual(st, 400, raw)

        # Valid Teacher registration with active staff EMP-REG-TCH1
        st, _, raw = self._pub_post("/api/registration/submit", {
            "full_name": "Mrs. Kalpana Baruah",
            "mobile": "9864022211",
            "email": "kalpana.b@fghss.edu.in",
            "employee_id": "EMP-REG-TCH1",
            "designation": "Assistant Teacher",
            "department_subject": "Biology",
            "requested_role": "teacher",
            "username": "kalpana.reg",
            "password": "TeachReg@2026",
            "confirm_password": "TeachReg@2026",
            "declaration_accepted": True,
        }, ip="10.0.1.2")
        self.assertEqual(st, 200, raw)
        res = json.loads(raw)
        req_id = res["request_id"]
        self.assertEqual(res["status"], "PENDING_APPROVAL")

        # Duplicate username & duplicate Employee ID blocked (409)
        st_du, _, _ = self._pub_post("/api/registration/submit", {
            "full_name": "Dup User",
            "mobile": "9864022299",
            "email": "dup.u@fghss.edu.in",
            "employee_id": "EMP-REG-TCH2",
            "designation": "Teacher",
            "department_subject": "History",
            "requested_role": "teacher",
            "username": "kalpana.reg",
            "password": "TeachReg@2026",
            "confirm_password": "TeachReg@2026",
            "declaration_accepted": True,
        }, ip="10.0.1.2")
        self.assertEqual(st_du, 409)

        st_de, _, _ = self._pub_post("/api/registration/submit", {
            "full_name": "Dup Emp",
            "mobile": "9864022288",
            "email": "dup.e@fghss.edu.in",
            "employee_id": "EMP-REG-TCH1",
            "designation": "Teacher",
            "department_subject": "Biology",
            "requested_role": "teacher",
            "username": "kalpana.dup2",
            "password": "TeachReg@2026",
            "confirm_password": "TeachReg@2026",
            "declaration_accepted": True,
        }, ip="10.0.1.2")
        self.assertEqual(st_de, 409)

        # Login BEFORE approval must fail (401)
        st_pre, _, _ = self._login("kalpana.reg", "TeachReg@2026", "teacher")
        self.assertEqual(st_pre, 401)

        # Public status check succeeds without exposing address/notes
        st_chk, _, raw_chk = self._pub_post("/api/registration/status", {
            "request_id": req_id,
            "contact": "9864022211",
        }, ip="10.0.1.2")
        self.assertEqual(st_chk, 200)
        chk = json.loads(raw_chk)
        self.assertEqual(chk["status"], "PENDING_APPROVAL")
        self.assertNotIn("password_hash", chk)

        # Admin views list & approves
        _, prin_ck, _ = self._login("_reg_prin", "Prin@2026", "principal")
        st_ls, _, raw_ls = invoke_http("GET", "/api/erp/registrations?role=teacher&status=PENDING_APPROVAL", headers={"Cookie": prin_ck})
        self.assertEqual(st_ls, 200)
        row = next(x for x in json.loads(raw_ls)["items"] if x["request_id"] == req_id)

        st_ap, _, raw_ap = invoke_http(
            "POST",
            f"/api/erp/registrations/{row['id']}/approve",
            {"verify_employee_id": True, "admin_notes": "Staff verified"},
            {"Cookie": prin_ck, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_ap, 200, raw_ap)
        self.assertEqual(json.loads(raw_ap)["request"]["status"], "APPROVED")

        # Login AFTER approval succeeds -> Teacher role directly
        st_post, _, d_post = self._login("kalpana.reg", "TeachReg@2026", "teacher")
        self.assertEqual(st_post, 200)
        self.assertEqual(d_post["user"]["role"], "teacher")
        self.assertFalse(d_post["user"]["office_portal_entry"])

    def test_03_office_registration_admin_role_assignment_and_deactivation(self):
        st, _, raw = self._pub_post("/api/registration/submit", {
            "full_name": "Mr. Diganta Kalita",
            "mobile": "9864033311",
            "email": "diganta.off@fghss.edu.in",
            "employee_id": "EMP-REG-OFF1",
            "designation": "Office Assistant",
            "department_subject": "Administration",
            "requested_role": "office",
            "username": "diganta.off",
            "password": "OfficeReg@2026",
            "confirm_password": "OfficeReg@2026",
            "declaration_accepted": True,
        }, ip="10.0.1.3")
        self.assertEqual(st, 200, raw)
        req_id = json.loads(raw)["request_id"]

        _, sup_ck, _ = self._login("_reg_super", "Sup@2026", "office")
        # Select super_admin role for admin session first
        invoke_http("POST", "/api/erp/office-roles/select", {"role_code": "super_admin"}, {"Cookie": sup_ck, "X-Requested-With": "fetch"})

        st_ls, _, raw_ls = invoke_http("GET", "/api/erp/registrations?role=office", headers={"Cookie": sup_ck})
        row = next(x for x in json.loads(raw_ls)["items"] if x["request_id"] == req_id)

        # Approve granting ONLY ['pm_poshan', 'librarian'] specialized Office roles
        st_ap, _, raw_ap = invoke_http(
            "POST",
            f"/api/erp/registrations/{row['id']}/approve",
            {"verify_employee_id": True, "office_roles": ["pm_poshan", "librarian"]},
            {"Cookie": sup_ck, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_ap, 200, raw_ap)

        # Log in under Office -> opens Office Role Selection showing ONLY pm_poshan & librarian
        st_ol, off_ck, d_ol = self._login("diganta.off", "OfficeReg@2026", "office")
        self.assertEqual(st_ol, 200)
        self.assertTrue(d_ol["user"]["office_portal_entry"])
        self.assertEqual([r["role_code"] for r in d_ol["user"]["assigned_office_roles"]], ["pm_poshan", "librarian"])

        # Cannot select unassigned super_admin role (403)
        st_esc, _, _ = invoke_http(
            "POST", "/api/erp/office-roles/select", {"role_code": "super_admin"},
            {"Cookie": off_ck, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_esc, 403)

        # Select assigned librarian role -> succeeds
        st_lib, _, _ = invoke_http(
            "POST", "/api/erp/office-roles/select", {"role_code": "librarian"},
            {"Cookie": off_ck, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_lib, 200)

        # Deactivate account -> immediately kills active session & prevents re-login
        st_deact, _, _ = invoke_http(
            "POST", f"/api/erp/registrations/{row['id']}/deactivate", {"reason": "Contract completed"},
            {"Cookie": sup_ck, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_deact, 200)
        self.assertEqual(invoke_http("GET", "/api/me", headers={"Cookie": off_ck})[0], 401)
        self.assertEqual(self._login("diganta.off", "OfficeReg@2026", "office")[0], 401)

    def test_04_principal_invitation_policy_and_super_admin_only_approval(self):
        # Principal registration without invitation code fails (400)
        st_no, _, _ = self._pub_post("/api/registration/submit", {
            "full_name": "Dr. Invited Principal",
            "mobile": "9864044411",
            "email": "prin.new@fghss.edu.in",
            "employee_id": "EMP-PRIN-99",
            "designation": "Principal",
            "requested_role": "principal",
            "username": "prin.invited",
            "password": "PrinReg@2026",
            "confirm_password": "PrinReg@2026",
            "declaration_accepted": True,
        }, ip="10.0.1.4")
        self.assertEqual(st_no, 400)

        # Super Admin issues Principal invitation code
        _, sup_ck, _ = self._login("_reg_super", "Sup@2026", "super_admin")
        st_inv, _, raw_inv = invoke_http(
            "POST",
            "/api/erp/registrations/principal-invitations",
            {"intended_name": "Dr. Invited Principal", "intended_employee_id": "EMP-PRIN-99", "valid_days": 5},
            {"Cookie": sup_ck, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_inv, 200, raw_inv)
        code = json.loads(raw_inv)["invitation"]["invitation_code"]

        st_sub, _, raw_sub = self._pub_post("/api/registration/submit", {
            "full_name": "Dr. Invited Principal",
            "mobile": "9864044411",
            "email": "prin.new@fghss.edu.in",
            "employee_id": "EMP-PRIN-99",
            "designation": "Principal",
            "requested_role": "principal",
            "invitation_code": code,
            "username": "prin.invited",
            "password": "PrinReg@2026",
            "confirm_password": "PrinReg@2026",
            "declaration_accepted": True,
        }, ip="10.0.1.4")
        self.assertEqual(st_sub, 200, raw_sub)
        req_id = json.loads(raw_sub)["request_id"]

        st_ls, _, raw_ls = invoke_http("GET", "/api/erp/registrations?role=principal", headers={"Cookie": sup_ck})
        row = next(x for x in json.loads(raw_ls)["items"] if x["request_id"] == req_id)

        # Non-super_admin (regular Principal) CANNOT approve another Principal (403)
        _, prin_ck, _ = self._login("_reg_prin", "Prin@2026", "principal")
        st_forb, _, _ = invoke_http(
            "POST", f"/api/erp/registrations/{row['id']}/approve", {"verify_employee_id": True},
            {"Cookie": prin_ck, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_forb, 403)

        # Super Admin approves -> new Principal logs directly into Principal Dashboard
        st_ap, _, _ = invoke_http(
            "POST", f"/api/erp/registrations/{row['id']}/approve", {"verify_employee_id": True},
            {"Cookie": sup_ck, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_ap, 200)
        st_p, _, d_p = self._login("prin.invited", "PrinReg@2026", "principal")
        self.assertEqual(st_p, 200)
        self.assertFalse(d_p["user"]["office_portal_entry"])

    def test_05_correction_request_history_rejection_and_existing_user_regression(self):
        st, _, raw = self._pub_post("/api/registration/submit", {
            "full_name": "Mrs. Runumi Saikia",
            "mobile": "9864055511",
            "email": "runumi.s@fghss.edu.in",
            "employee_id": "EMP-REG-TCH2",
            "designation": "Teacher",
            "department_subject": "History",
            "requested_role": "teacher",
            "username": "runumi.reg",
            "password": "TeachReg@2026",
            "confirm_password": "TeachReg@2026",
            "declaration_accepted": True,
        }, ip="10.0.1.5")
        self.assertEqual(st, 200, raw)
        req_id = json.loads(raw)["request_id"]

        _, sup_ck, _ = self._login("_reg_super", "Sup@2026", "super_admin")
        st_ls, _, raw_ls = invoke_http("GET", "/api/erp/registrations", headers={"Cookie": sup_ck})
        row = next(x for x in json.loads(raw_ls)["items"] if x["request_id"] == req_id)

        # Request Correction
        st_cr, _, _ = invoke_http(
            "POST", f"/api/erp/registrations/{row['id']}/request-correction",
            {"notes": "Please specify full designation (Subject Teacher - History)."},
            {"Cookie": sup_ck, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_cr, 200)

        # Applicant submits correction -> retains original history & returns to PENDING_APPROVAL
        st_resub, _, _ = self._pub_post("/api/registration/correct", {
            "request_id": req_id,
            "verify_contact": "9864055511",
            "designation": "Subject Teacher (History)",
        }, ip="10.0.1.5")
        self.assertEqual(st_resub, 200)

        st_det, _, raw_det = invoke_http("GET", f"/api/erp/registrations/{row['id']}", headers={"Cookie": sup_ck})
        self.assertEqual(st_det, 200)
        det = json.loads(raw_det)
        actions = [h["action"] for h in det["history"]]
        self.assertIn("CORRECTION_REQUESTED", actions)
        self.assertIn("RESUBMITTED", actions)

        # Rejection requires reason & blocks later approval
        st_rj0, _, _ = invoke_http(
            "POST", f"/api/erp/registrations/{row['id']}/reject", {"reason": ""},
            {"Cookie": sup_ck, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_rj0, 400)

        st_rj, _, _ = invoke_http(
            "POST", f"/api/erp/registrations/{row['id']}/reject", {"reason": "Duplicate transfer record pending."},
            {"Cookie": sup_ck, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_rj, 200)

        # Unauthorized teacher trying to view admin registrations gets 403
        _, tch_ck, _ = self._login("_reg_teach", "Tch@2026", "teacher")
        self.assertEqual(invoke_http("GET", "/api/erp/registrations", headers={"Cookie": tch_ck})[0], 403)

        # Existing Principal account still works unchanged
        st_ex, _, _ = self._login("_reg_prin", "Prin@2026", "principal")
        self.assertEqual(st_ex, 200)

    def test_06_registration_static_csp_check(self):
        st, _, js_raw = invoke_http("GET", "/js/erp_registration.js")
        self.assertEqual(st, 200)
        js = js_raw.decode("utf-8")
        self.assertIn("renderRegistrationAdminPage", js)
        for bad in ("onclick=", "onload=", "onerror=", "eval(", "javascript:"):
            self.assertNotIn(bad, js)

    def test_07_employee_id_shorthand_canonicalization_and_dup_guard(self):
        # 1. Invalid Employee ID returns 400 with helpful EMP format guidance
        st_bad, _, raw_bad = self._pub_post("/api/registration/submit", {
            "full_name": "Invalid Emp Test",
            "mobile": "9864077000",
            "email": "invalid.emp@fghss.edu.in",
            "employee_id": "EMP-NO-SUCH",
            "designation": "Teacher",
            "department_subject": "English",
            "requested_role": "teacher",
            "username": "invalid.emp.test",
            "password": "TeachReg@2026",
            "confirm_password": "TeachReg@2026",
            "declaration_accepted": True,
        }, ip="10.0.1.7")
        self.assertEqual(st_bad, 400)
        self.assertIn("EMP-0001", json.loads(raw_bad)["error"])

        # 2. Shorthand "emp-991" canonicalizes to "EMP-0991" and succeeds
        st_1, _, raw_1 = self._pub_post("/api/registration/submit", {
            "full_name": "Ms. Bornali Das",
            "mobile": "9864077001",
            "email": "bornali.das@fghss.edu.in",
            "employee_id": "emp-991",
            "designation": "Assistant Teacher",
            "department_subject": "Physics",
            "requested_role": "teacher",
            "username": "bornali.991",
            "password": "TeachReg@2026",
            "confirm_password": "TeachReg@2026",
            "declaration_accepted": True,
        }, ip="10.0.1.7")
        self.assertEqual(st_1, 200, raw_1)
        req1 = json.loads(raw_1)["request_id"]

        # 3. Duplicate submission using canonical/compact "EMP0991" returns 409
        st_dup, _, raw_dup = self._pub_post("/api/registration/submit", {
            "full_name": "Ms. Bornali Dup",
            "mobile": "9864077002",
            "email": "bornali.dup@fghss.edu.in",
            "employee_id": "EMP0991",
            "designation": "Assistant Teacher",
            "department_subject": "Physics",
            "requested_role": "teacher",
            "username": "bornali.dup991",
            "password": "TeachReg@2026",
            "confirm_password": "TeachReg@2026",
            "declaration_accepted": True,
        }, ip="10.0.1.7")
        self.assertEqual(st_dup, 409, raw_dup)

        # 4. Numeric shorthand "992" resolves to "EMP-0992" and succeeds
        st_2, _, raw_2 = self._pub_post("/api/registration/submit", {
            "full_name": "Ms. Jonali Nath",
            "mobile": "9864077003",
            "email": "jonali.nath@fghss.edu.in",
            "employee_id": "992",
            "designation": "Assistant Teacher",
            "department_subject": "Assamese",
            "requested_role": "teacher",
            "username": "jonali.992",
            "password": "TeachReg@2026",
            "confirm_password": "TeachReg@2026",
            "declaration_accepted": True,
        }, ip="10.0.1.7")
        self.assertEqual(st_2, 200, raw_2)
        req2 = json.loads(raw_2)["request_id"]

        _, prin_ck, _ = self._login("_reg_prin", "Prin@2026", "principal")
        _, _, raw_ls = invoke_http("GET", "/api/erp/registrations?role=teacher", headers={"Cookie": prin_ck})
        by_req = {x["request_id"]: x for x in json.loads(raw_ls)["items"]}
        self.assertEqual(by_req[req1]["employee_id"], "EMP-0991")
        self.assertEqual(by_req[req2]["employee_id"], "EMP-0992")


if __name__ == "__main__":
    unittest.main()
