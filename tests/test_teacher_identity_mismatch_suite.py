"""Acceptance suite for Canonical Teacher Login Name <-> Timetable Name Synchronization."""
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
    hdrs.setdefault("X-Requested-With", "fetch")
    body_bytes = json.dumps(body_dict).encode("utf-8") if body_dict is not None else b""
    if body_dict is not None:
        hdrs.setdefault("Content-Type", "application/json")
        hdrs["Content-Length"] = str(len(body_bytes))
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost", "User-Agent: TeacherIdentitySuite/1.0"]
    for k, v in hdrs.items():
        lines.append(f"{k}: {v}")
    raw_req = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body_bytes
    sock = _InMemorySocket(raw_req)
    app.Handler(sock, ("127.0.0.1", 55224), _DummyServer())
    raw_resp = sock._wfile.getvalue()
    head_part, _, payload = raw_resp.partition(b"\r\n\r\n")
    status_line, _, header_block = head_part.decode("iso-8859-1").partition("\r\n")
    status_code = int(status_line.split(" ")[1])
    parsed_headers = dict(email.message_from_string(header_block).items())
    return status_code, parsed_headers, payload


class TeacherIdentityMismatchSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="erp_tid_")
        cls.test_db = os.path.join(cls.tmpdir, "test_tid.db")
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
            erp.ensure_teacher_portal_v2_schema(conn)
            app.ensure_timings_schema(conn)
            app.sync_timings(conn)
            import v2_engine
            v2_engine.ensure_v2_schema(conn)
            erp.ensure_timetable_approval_schema(conn)

            # Seed 2 teachers with deliberate mismatched users.full_name vs teachers.name
            conn.execute("INSERT OR IGNORE INTO teachers (id, name, department) VALUES (9201, 'JAYASHREE HAZARIKA DUTTA', 'Science'), (9202, 'ANKANA BARUAH', 'Arts'), (9203, 'SAGARIKA BURAGOHAIN', 'Arts')")
            sec1 = conn.execute("SELECT id, class_id FROM sections ORDER BY id LIMIT 1").fetchone()
            sub_rows = conn.execute("SELECT id FROM subjects ORDER BY id LIMIT 2").fetchall()
            cls.sec1_id = sec1["id"]
            cls.sub1_id = sub_rows[0]["id"]
            cls.sub2_id = sub_rows[1]["id"]

            conn.execute("DELETE FROM assignments WHERE (section_id=? AND subject_id IN (?,?)) OR teacher_id IN (9201,9202)", (cls.sec1_id, cls.sub1_id, cls.sub2_id))
            conn.execute("INSERT INTO assignments (section_id, subject_id, teacher_id, periods_per_week) VALUES (?,?,9201,5), (?,?,9202,5)", (cls.sec1_id, cls.sub1_id, cls.sec1_id, cls.sub2_id))
            asg1 = conn.execute("SELECT id FROM assignments WHERE teacher_id=9201 AND section_id=? LIMIT 1", (cls.sec1_id,)).fetchone()[0]
            conn.execute("DELETE FROM timetable WHERE section_id=? AND day=0 AND period=1", (cls.sec1_id,))
            conn.execute("INSERT INTO timetable (section_id, day, period, assignment_id, teacher_id) VALUES (?, 0, 1, ?, 9201)", (cls.sec1_id, asg1))
            act_sid = conn.execute("SELECT id FROM academic_sessions WHERE is_active=1").fetchone()[0]
            pub_v = conn.execute("SELECT id FROM v2_versions WHERE state='PUBLISHED' LIMIT 1").fetchone()
            if pub_v:
                conn.execute("DELETE FROM erp_timetable_published_slots WHERE section_id=? AND day=0 AND period=1", (cls.sec1_id,))
                conn.execute(
                    "INSERT INTO erp_timetable_published_slots (version_id, session_id, section_id, day, period, subject_id, teacher_id, room_label) VALUES (?,?,?,?,?,?,?,?)",
                    (pub_v[0], act_sid, cls.sec1_id, 0, 1, cls.sub1_id, 9201, "R-101"),
                )

            ph = dbm.hash_password("TeacherPass@2026")
            conn.execute("DELETE FROM users WHERE username IN ('wrong_nick_user','beta_tch','prin_tid')")
            conn.execute(
                "INSERT INTO users (username, password_hash, role, full_name, teacher_id, active) VALUES ('wrong_nick_user', ?, 'teacher', 'Different Login Alias', 9201, 1), ('beta_tch', ?, 'teacher', 'ANKANA BARUAH', 9202, 1)",
                (ph, ph),
            )
            conn.execute(
                "INSERT INTO users (username, password_hash, role, full_name, teacher_id, active) VALUES ('prin_tid', ?, 'principal', 'Principal Identity QA', NULL, 1)",
                (ph,),
            )
            conn.execute(
                "INSERT OR IGNORE INTO erp_staff_profiles (employee_code, full_name, staff_category, designation, teacher_id, service_status) VALUES ('EMP-9201', 'JAYASHREE HAZARIKA DUTTA', 'TEACHING', 'Assistant Teacher', 9201, 'ACTIVE'), ('EMP-9202', 'ANKANA BARUAH', 'TEACHING', 'Assistant Teacher', 9202, 'ACTIVE')"
            )
            conn.commit()

    @classmethod
    def tearDownClass(cls):
        dbm.DB_PATH = cls.orig_db_path
        db_health.BACKUP_DIR = cls.orig_bkp_dir
        gc.collect()
        shutil.rmtree(cls.tmpdir, ignore_errors=True)

    def _login(self, username: str, password: str, role: str) -> tuple[dict, dict]:
        st, hdrs, raw = invoke_http("POST", "/api/login", {"username": username, "password": password, "role": role})
        self.assertEqual(st, 200, raw)
        cookie = hdrs.get("Set-Cookie", "").split(";")[0]
        return {"Cookie": cookie}, json.loads(raw)["user"]

    def test_canonical_identity_sync_and_audit(self):
        # 1. Login with non-matching username & stale users.full_name -> canonical teachers.name MUST override full_name immediately
        ha, ua = self._login("wrong_nick_user", "TeacherPass@2026", "teacher")
        self.assertEqual(ua["username"], "wrong_nick_user")
        self.assertEqual(ua["full_name"], "JAYASHREE HAZARIKA DUTTA")
        self.assertEqual(ua["official_teacher_name"], "JAYASHREE HAZARIKA DUTTA")
        self.assertTrue(ua["name_mismatch_detected"])

        # 2. /api/me returns canonical official name consistently
        st, _, raw_me = invoke_http("GET", "/api/me", headers=ha)
        self.assertEqual(st, 200)
        self.assertEqual(json.loads(raw_me)["user"]["full_name"], "JAYASHREE HAZARIKA DUTTA")

        # 3. Dashboard, Profile, Timetable & Class Timetable all display the exact same official teacher name
        st, _, raw_dash = invoke_http("GET", "/api/erp/portal/teacher/v2/dashboard", headers=ha)
        self.assertEqual(st, 200)
        self.assertEqual(json.loads(raw_dash)["identity"]["full_name"], "JAYASHREE HAZARIKA DUTTA")

        st, _, raw_prof = invoke_http("GET", "/api/erp/portal/teacher/v2/profile", headers=ha)
        self.assertEqual(st, 200)
        self.assertEqual(json.loads(raw_prof)["profile"]["full_name"], "JAYASHREE HAZARIKA DUTTA")
        self.assertEqual(json.loads(raw_prof)["profile"]["username"], "wrong_nick_user")

        st, _, raw_tt = invoke_http("GET", "/api/erp/portal/teacher/v2/timetable-duties", headers=ha)
        self.assertEqual(st, 200)
        self.assertEqual(json.loads(raw_tt)["teacher_name"], "JAYASHREE HAZARIKA DUTTA")

        # 4. Admin Class Timetable & Teacher Timetable show same canonical teacher name
        hp, _ = self._login("prin_tid", "TeacherPass@2026", "principal")
        st, _, raw_sec = invoke_http("GET", f"/api/timetable/section/{self.sec1_id}", headers=hp)
        self.assertEqual(st, 200, raw_sec)
        cells = json.loads(raw_sec)["cells"]
        t1_cells = [c for c in cells if c.get("teacher_id") == 9201]
        self.assertTrue(len(t1_cells) >= 1)
        self.assertEqual(t1_cells[0].get("teacher") or t1_cells[0].get("teacher_name"), "JAYASHREE HAZARIKA DUTTA")

        st, _, raw_tgrid = invoke_http("GET", "/api/timetable/teacher/9201", headers=hp)
        self.assertEqual(st, 200, raw_tgrid)
        self.assertEqual(json.loads(raw_tgrid)["teacher"]["name"], "JAYASHREE HAZARIKA DUTTA")

        # 5. Another teacher account does not see teacher 9201's data
        hb, ub = self._login("beta_tch", "TeacherPass@2026", "teacher")
        self.assertEqual(ub["full_name"], "ANKANA BARUAH")
        st, _, raw_b = invoke_http("GET", "/api/erp/portal/teacher/v2/dashboard", headers=hb)
        self.assertEqual(st, 200)
        self.assertEqual(json.loads(raw_b)["identity"]["teacher_id"], 9202)

        # 6. Teacher cannot alter designation/teacher_id via self profile
        st, _, _ = invoke_http("PUT", "/api/erp/portal/teacher/v2/profile", {"teacher_id": 9202}, headers=ha)
        self.assertEqual(st, 403)

        # 7. Admin Identity Audit detects the raw DB mismatch and safely synchronizes without deleting accounts
        st, _, raw_aud = invoke_http("GET", "/api/erp/teachers/identity-audit", headers=hp)
        self.assertEqual(st, 200, raw_aud)
        aud = json.loads(raw_aud)
        self.assertTrue(any(i["username"] == "wrong_nick_user" and i["code"] == "TEACHER_NAME_MISMATCH" for i in aud["issues"]))

        st, _, raw_fix = invoke_http("POST", "/api/erp/teachers/identity-fix", {"action": "SYNC_USER_FROM_TEACHER", "user_id": ua["id"]}, headers=hp)
        self.assertEqual(st, 200, raw_fix)
        # Mismatch issue for wrong_nick_user is now resolved in DB
        ha2, ua2 = self._login("wrong_nick_user", "TeacherPass@2026", "teacher")
        self.assertFalse(ua2["name_mismatch_detected"])

        # 8. Registration identity mismatch safeguard blocks mismatched Employee ID claim unless confirmed
        reg_pay = {
            "full_name": "Wrong Person Name",
            "mobile": "9864999911",
            "email": "wp@fghss.edu.in",
            "employee_id": "EMP-9202",
            "designation": "Teacher",
            "department_subject": "Arts",
            "requested_role": "teacher",
            "username": "wp_reg_test",
            "password": "TeachReg@2026",
            "confirm_password": "TeachReg@2026",
            "declaration_accepted": True,
        }
        # 8. /api/users creation with arbitrary full_name automatically stores canonical teachers.name
        st, _, raw_u3 = invoke_http("POST", "/api/users", {
            "username": "new_tch_sync", "full_name": "Typed Wrong Alias", "role": "teacher",
            "teacher_id": 9203, "password": "School@2026", "active": True
        }, headers=hp)
        self.assertEqual(st, 200, raw_u3)
        with dbm.connect() as conn:
            u_new = conn.execute("SELECT full_name FROM users WHERE username='new_tch_sync'").fetchone()
            self.assertEqual(u_new["full_name"], "SAGARIKA BURAGOHAIN")
            conn.execute("DELETE FROM users WHERE username='new_tch_sync'")
            conn.commit()


if __name__ == "__main__":
    unittest.main()
