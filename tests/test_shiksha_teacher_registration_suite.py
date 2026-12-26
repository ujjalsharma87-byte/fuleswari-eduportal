"""Acceptance tests for Teacher Registration Form Scrollbar & Shiksha Portal Integration Interface."""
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


def invoke_http(method: str, path: str, body_dict: dict | None = None, headers: dict | None = None, ip: str = "127.0.0.1"):
    hdrs = dict(headers or {})
    body_bytes = json.dumps(body_dict).encode("utf-8") if body_dict is not None else b""
    if body_dict is not None:
        hdrs.setdefault("Content-Type", "application/json")
        hdrs["Content-Length"] = str(len(body_bytes))
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost", "User-Agent: ShikshaRegTest/1.0"]
    for k, v in hdrs.items():
        lines.append(f"{k}: {v}")
    raw_req = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body_bytes
    sock = _InMemorySocket(raw_req)
    app.Handler(sock, (ip, 55119), _DummyServer())
    raw_resp = sock._wfile.getvalue()
    head_part, _, payload = raw_resp.partition(b"\r\n\r\n")
    status_line, _, header_block = head_part.decode("iso-8859-1").partition("\r\n")
    status_code = int(status_line.split(" ")[1])
    parsed_headers = dict(email.message_from_string(header_block).items())
    return status_code, parsed_headers, payload


class _AuthorizedTestShikshaProvider(erp.ShikshaPortalProvider):
    """Test-only authorized provider stub exercising the real ShikshaPortalProvider contract."""

    provider_name = "Authorised Test Shiksha Connector"

    def __init__(self, records: dict[str, dict]):
        self._records = records

    def is_configured(self) -> bool:
        return True

    def missing_requirements(self) -> list[str]:
        return []

    def lookup_teacher(self, query: dict[str, str], *, school_context: dict[str, str]) -> dict:
        key = str(query.get("full_name") or "").strip().lower()
        if key not in self._records:
            raise erp.ShikshaIntegrationError(404, "No teacher found in Shiksha Portal.", code="TEACHER_NOT_FOUND")
        rec = dict(self._records[key])
        if query.get("mobile") and rec.get("mobile") and query["mobile"] != rec["mobile"]:
            raise erp.ShikshaIntegrationError(404, "Mobile number did not match Shiksha record.", code="TEACHER_NOT_FOUND")
        return {
            "employee_id": rec["employee_id"],
            "official_name": rec["official_name"],
            "designation": rec["designation"],
            "school_posting": school_context.get("school_name") or "Fuleswari Girls HS School, Sivasagar, Assam",
            "employment_status": rec.get("employment_status", "REGULAR"),
        }


class TeacherRegistrationShikshaAndScrollSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="erp_shk_")
        cls.test_db = os.path.join(cls.tmpdir, "test_shk.db")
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

            # Seed an unlinked teacher + staff profile for fallback & verified tests
            conn.execute("INSERT INTO teachers (name, email, phone, department) VALUES ('SHIKSHA VERIFIED TEACHER ONE', 'shk1@fghss.edu.in', '9864088001', 'Science')")
            t1 = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            conn.execute(
                """INSERT INTO erp_staff_profiles
                   (employee_code, teacher_id, full_name, staff_category, designation, department, specialization_subject, service_status, is_archived)
                   VALUES ('EMP-SHK-001', ?, 'SHIKSHA VERIFIED TEACHER ONE', 'TEACHING', 'Subject Teacher', 'Science', 'Chemistry', 'ACTIVE', 0)""",
                (t1,),
            )

            conn.execute("INSERT INTO teachers (name, email, phone, department) VALUES ('FALLBACK VERIFIED TEACHER TWO', 'fbk2@fghss.edu.in', '9864088002', 'Arts')")
            t2 = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            conn.execute(
                """INSERT INTO erp_staff_profiles
                   (employee_code, teacher_id, full_name, staff_category, designation, department, specialization_subject, service_status, is_archived)
                   VALUES ('EMP-FBK-002', ?, 'FALLBACK VERIFIED TEACHER TWO', 'TEACHING', 'Assistant Teacher', 'Arts', 'History', 'ACTIVE', 0)""",
                (t2,),
            )

            conn.execute("DELETE FROM users WHERE username='_shk_prin'")
            conn.execute(
                "INSERT INTO users (username, password_hash, role, full_name, teacher_id, active, wing, email) VALUES (?, ?, 'principal', 'Shiksha Principal', NULL, 1, 'all', 'shkprin@fghss.edu.in')",
                ("_shk_prin", dbm.hash_password("Prin@2026")),
            )
            conn.commit()

    @classmethod
    def tearDownClass(cls):
        erp.set_shiksha_provider(None)
        dbm.DB_PATH = cls.orig_db_path
        db_health.BACKUP_DIR = cls.orig_bkp_dir
        gc.collect()
        shutil.rmtree(cls.tmpdir, ignore_errors=True)

    def tearDown(self):
        erp.set_shiksha_provider(None)

    def _login(self, username: str, password: str, role: str) -> tuple[int, str | None, dict]:
        st, hdrs, raw = invoke_http(
            "POST", "/api/login", {"username": username, "password": password, "role": role}, {"X-Requested-With": "fetch"}
        )
        cookie = hdrs["Set-Cookie"].split(";", 1)[0] if st == 200 and "Set-Cookie" in hdrs else None
        return st, cookie, json.loads(raw)

    def test_01_scrollbar_markup_css_and_readonly_field(self):
        st_h, _, raw_h = invoke_http("GET", "/")
        self.assertEqual(st_h, 200)
        html = raw_h.decode("utf-8")
        self.assertIn('class="teacher-registration-container"', html)
        self.assertIn('id="reg-scroll-container"', html)
        self.assertIn('class="reg-form teacher-registration-form"', html)
        self.assertIn('id="reg-f-employee-id" name="employee_id" class="input" readonly', html)
        self.assertIn('id="reg-shiksha-fetch-btn"', html)
        self.assertIn('id="reg-submit-btn"', html)
        self.assertIn('id="reg-cancel-btn"', html)

        st_c, _, raw_c = invoke_http("GET", "/css/style.css")
        self.assertEqual(st_c, 200)
        css = raw_c.decode("utf-8")
        self.assertIn(".teacher-registration-container", css)
        self.assertIn("overflow-y: auto;", css)
        self.assertIn("overflow-x: hidden;", css)
        self.assertIn("scrollbar-width: thin;", css)
        self.assertIn(".teacher-registration-form", css)

        st_j, _, raw_j = invoke_http("GET", "/js/erp_registration.js")
        self.assertEqual(st_j, 200)
        js = raw_j.decode("utf-8")
        for bad in ("onclick=", "onload=", "onerror=", "eval(", "javascript:"):
            self.assertNotIn(bad, js)

    def test_02_unconfigured_shiksha_does_not_fabricate_and_supports_admin_fallback(self):
        # 1. Status cleanly reports NOT_CONFIGURED without secrets
        st_s, _, raw_s = invoke_http("GET", "/api/registration/shiksha/status")
        self.assertEqual(st_s, 200)
        status_data = json.loads(raw_s)
        self.assertFalse(status_data["connected"])
        self.assertEqual(status_data["status"], "NOT_CONFIGURED")
        self.assertEqual(status_data["mode"], "ADMIN_VERIFICATION_FALLBACK")
        self.assertGreater(len(status_data["missing_requirements"]), 0)
        self.assertNotIn("token", json.dumps(status_data).lower())

        # 2. Password submission to lookup is rejected
        st_pw, _, _ = invoke_http(
            "POST",
            "/api/registration/shiksha/lookup",
            {"full_name": "Someone", "shiksha_password": "secret"},
            {"X-Requested-With": "fetch"},
            ip="10.2.1.1",
        )
        self.assertEqual(st_pw, 400)

        # 3. Lookup fails honestly with 503 when not configured and does not invent Employee ID
        st_lk, _, raw_lk = invoke_http(
            "POST",
            "/api/registration/shiksha/lookup",
            {"full_name": "Fallback Verified Teacher Two", "mobile": "9864088002"},
            {"X-Requested-With": "fetch"},
            ip="10.2.1.1",
        )
        self.assertEqual(st_lk, 503, raw_lk)
        lk_data = json.loads(raw_lk)
        self.assertEqual(lk_data["code"], "INTEGRATION_NOT_CONFIGURED")
        self.assertNotIn("employee_id", lk_data)

        # 4. Spoofing client verification flags is blocked (403)
        st_sp, _, _ = invoke_http(
            "POST",
            "/api/registration/submit",
            {
                "full_name": "Spoof Attempt",
                "mobile": "9864088099",
                "email": "spoof@fghss.edu.in",
                "employee_id": "EMP-FBK-002",
                "designation": "Teacher",
                "department_subject": "History",
                "requested_role": "teacher",
                "employee_verified": True,
                "username": "spoof.tch",
                "password": "Pass@2026",
                "confirm_password": "Pass@2026",
                "declaration_accepted": True,
            },
            {"X-Requested-With": "fetch"},
            ip="10.2.1.1",
        )
        self.assertEqual(st_sp, 403)

        # 5. Teacher submits under ADMIN_FALLBACK with blank read-only Employee ID
        st_fb1, _, raw_fb1 = invoke_http(
            "POST",
            "/api/registration/submit",
            {
                "full_name": "FALLBACK VERIFIED TEACHER TWO",
                "mobile": "9864088002",
                "email": "fallback2@fghss.edu.in",
                "employee_id": "",
                "verification_mode": "ADMIN_FALLBACK",
                "designation": "Assistant Teacher",
                "department_subject": "History",
                "requested_role": "teacher",
                "username": "fallback.tch2",
                "password": "TeachReg@2026",
                "confirm_password": "TeachReg@2026",
                "declaration_accepted": True,
            },
            {"X-Requested-With": "fetch"},
            ip="10.2.1.1",
        )
        self.assertEqual(st_fb1, 200, raw_fb1)
        req1_id = json.loads(raw_fb1)["request_id"]

        # Second fallback submission should not falsely collide on empty employee_id
        st_fb2, _, raw_fb2 = invoke_http(
            "POST",
            "/api/registration/submit",
            {
                "full_name": "Second Pending Applicant",
                "mobile": "9864088003",
                "email": "fallback3@fghss.edu.in",
                "employee_id": "",
                "verification_mode": "ADMIN_FALLBACK",
                "designation": "Assistant Teacher",
                "department_subject": "English",
                "requested_role": "teacher",
                "username": "fallback.tch3",
                "password": "TeachReg@2026",
                "confirm_password": "TeachReg@2026",
                "declaration_accepted": True,
            },
            {"X-Requested-With": "fetch"},
            ip="10.2.1.1",
        )
        self.assertEqual(st_fb2, 200, raw_fb2)

        _, prin_ck, _ = self._login("_shk_prin", "Prin@2026", "principal")
        _, _, raw_ls = invoke_http("GET", "/api/erp/registrations?role=teacher", headers={"Cookie": prin_ck})
        items = json.loads(raw_ls)["items"]
        row = next(x for x in items if x["request_id"] == req1_id)
        self.assertEqual(row["employee_verified"], 0)
        self.assertEqual(row["employee_verification_status"], "PENDING_ADMIN_VERIFICATION")
        self.assertEqual(row["employee_verification_source"], "NONE")

        # Approving without assigning active Employee ID is blocked (400)
        st_no_emp, _, _ = invoke_http(
            "POST",
            f"/api/erp/registrations/{row['id']}/approve",
            {"verify_employee_id": True},
            {"Cookie": prin_ck, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_no_emp, 400)

        # Staff candidates endpoint lists EMP-FBK-002 unlinked
        st_cand, _, raw_cand = invoke_http("GET", "/api/erp/registrations/staff-candidates", headers={"Cookie": prin_ck})
        self.assertEqual(st_cand, 200)
        cands = json.loads(raw_cand)["items"]
        self.assertTrue(any(c["employee_code"] == "EMP-FBK-002" and not c["linked_user_id"] for c in cands))

        # Principal verifies and assigns EMP-FBK-002 -> activates account & links staff profile
        st_ap, _, raw_ap = invoke_http(
            "POST",
            f"/api/erp/registrations/{row['id']}/approve",
            {"verify_employee_id": True, "assign_employee_id": "EMP-FBK-002", "admin_notes": "Verified from school service register"},
            {"Cookie": prin_ck, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_ap, 200, raw_ap)
        ap_req = json.loads(raw_ap)["request"]
        self.assertEqual(ap_req["employee_id"], "EMP-FBK-002")
        self.assertEqual(ap_req["employee_verification_source"], "ADMIN_VERIFIED")

        # Login succeeds with canonical teacher name
        st_tl, _, d_tl = self._login("fallback.tch2", "TeachReg@2026", "teacher")
        self.assertEqual(st_tl, 200)
        self.assertEqual(d_tl["user"]["full_name"], "FALLBACK VERIFIED TEACHER TWO")

    def test_03_authorized_shiksha_provider_retrieval_tamper_protection_and_dup_guard(self):
        erp.set_shiksha_provider(
            _AuthorizedTestShikshaProvider(
                {
                    "shiksha verified teacher one": {
                        "employee_id": "EMP-SHK-001",
                        "official_name": "SHIKSHA VERIFIED TEACHER ONE",
                        "designation": "Subject Teacher (Chemistry)",
                        "mobile": "9864088001",
                        "employment_status": "REGULAR",
                    }
                }
            )
        )

        st_s, _, raw_s = invoke_http("GET", "/api/registration/shiksha/status")
        self.assertEqual(st_s, 200)
        self.assertTrue(json.loads(raw_s)["connected"])

        # Lookup retrieves verified Employee ID & server-signed token
        st_lk, _, raw_lk = invoke_http(
            "POST",
            "/api/registration/shiksha/lookup",
            {"full_name": "Shiksha Verified Teacher One", "mobile": "9864088001"},
            {"X-Requested-With": "fetch"},
            ip="10.2.1.2",
        )
        self.assertEqual(st_lk, 200, raw_lk)
        lk = json.loads(raw_lk)
        self.assertEqual(lk["employee_id"], "EMP-SHK-001")
        self.assertEqual(lk["official_name"], "SHIKSHA VERIFIED TEACHER ONE")
        self.assertTrue(bool(lk["verification_token"]))

        # Attempt to tamper Employee ID after verification -> blocked (403)
        st_tamp, _, _ = invoke_http(
            "POST",
            "/api/registration/submit",
            {
                "full_name": "SHIKSHA VERIFIED TEACHER ONE",
                "mobile": "9864088001",
                "email": "shk1@fghss.edu.in",
                "employee_id": "EMP-FAKE-999",
                "shiksha_verification_token": lk["verification_token"],
                "designation": "Subject Teacher (Chemistry)",
                "department_subject": "Chemistry",
                "requested_role": "teacher",
                "username": "shiksha.tch1",
                "password": "TeachReg@2026",
                "confirm_password": "TeachReg@2026",
                "declaration_accepted": True,
            },
            {"X-Requested-With": "fetch"},
            ip="10.2.1.2",
        )
        self.assertEqual(st_tamp, 403)

        # Name mismatch against Shiksha verified record -> blocked (409)
        st_nm, _, _ = invoke_http(
            "POST",
            "/api/registration/submit",
            {
                "full_name": "Different Person Name",
                "mobile": "9864088001",
                "email": "shk1@fghss.edu.in",
                "employee_id": "EMP-SHK-001",
                "shiksha_verification_token": lk["verification_token"],
                "designation": "Subject Teacher (Chemistry)",
                "department_subject": "Chemistry",
                "requested_role": "teacher",
                "username": "shiksha.tch1",
                "password": "TeachReg@2026",
                "confirm_password": "TeachReg@2026",
                "declaration_accepted": True,
            },
            {"X-Requested-With": "fetch"},
            ip="10.2.1.2",
        )
        self.assertEqual(st_nm, 409)

        # Valid submission with matching official name & token succeeds -> SHIKSHA_VERIFIED
        st_ok, _, raw_ok = invoke_http(
            "POST",
            "/api/registration/submit",
            {
                "full_name": "SHIKSHA VERIFIED TEACHER ONE",
                "mobile": "9864088001",
                "email": "shk1@fghss.edu.in",
                "employee_id": "EMP-SHK-001",
                "shiksha_verification_token": lk["verification_token"],
                "designation": "Subject Teacher (Chemistry)",
                "department_subject": "Chemistry",
                "requested_role": "teacher",
                "username": "shiksha.tch1",
                "password": "TeachReg@2026",
                "confirm_password": "TeachReg@2026",
                "declaration_accepted": True,
            },
            {"X-Requested-With": "fetch"},
            ip="10.2.1.2",
        )
        self.assertEqual(st_ok, 200, raw_ok)

        # Token replay is rejected (CONSUMED -> 403)
        st_rep, _, _ = invoke_http(
            "POST",
            "/api/registration/submit",
            {
                "full_name": "SHIKSHA VERIFIED TEACHER ONE",
                "mobile": "9864088098",
                "email": "shk1_dup@fghss.edu.in",
                "employee_id": "EMP-SHK-001",
                "shiksha_verification_token": lk["verification_token"],
                "designation": "Subject Teacher (Chemistry)",
                "department_subject": "Chemistry",
                "requested_role": "teacher",
                "username": "shiksha.tch1.rep",
                "password": "TeachReg@2026",
                "confirm_password": "TeachReg@2026",
                "declaration_accepted": True,
            },
            {"X-Requested-With": "fetch"},
            ip="10.2.1.2",
        )
        self.assertEqual(st_rep, 403)

        # Fresh lookup for same EMP-SHK-001 cannot create duplicate registration (409)
        _, _, raw_lk2 = invoke_http(
            "POST",
            "/api/registration/shiksha/lookup",
            {"full_name": "Shiksha Verified Teacher One", "mobile": "9864088001"},
            {"X-Requested-With": "fetch"},
            ip="10.2.1.2",
        )
        tok2 = json.loads(raw_lk2)["verification_token"]
        st_dup, _, _ = invoke_http(
            "POST",
            "/api/registration/submit",
            {
                "full_name": "SHIKSHA VERIFIED TEACHER ONE",
                "mobile": "9864088097",
                "email": "shk1_dup2@fghss.edu.in",
                "employee_id": "EMP-SHK-001",
                "shiksha_verification_token": tok2,
                "designation": "Subject Teacher (Chemistry)",
                "department_subject": "Chemistry",
                "requested_role": "teacher",
                "username": "shiksha.tch1.dup",
                "password": "TeachReg@2026",
                "confirm_password": "TeachReg@2026",
                "declaration_accepted": True,
            },
            {"X-Requested-With": "fetch"},
            ip="10.2.1.2",
        )
        self.assertEqual(st_dup, 409)


if __name__ == "__main__":
    unittest.main()
