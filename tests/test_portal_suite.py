"""Comprehensive automated verification suite for School Timetable & Class IX Preparation Portal."""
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
import class9_engine
import database as dbm
import db_health
import tt_intelligence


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
    """Execute a full HTTP request through app.Handler in-memory without opening OS network sockets."""
    hdrs = dict(headers or {})
    body_bytes = json.dumps(body_dict).encode("utf-8") if body_dict is not None else b""
    if body_dict is not None:
        hdrs.setdefault("Content-Type", "application/json")
        hdrs["Content-Length"] = str(len(body_bytes))
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost"]
    for k, v in hdrs.items():
        lines.append(f"{k}: {v}")
    raw_req = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body_bytes

    sock = _InMemorySocket(raw_req)
    app.Handler(sock, ("127.0.0.1", 55000), _DummyServer())
    raw_resp = sock._wfile.getvalue()
    head_part, _, payload = raw_resp.partition(b"\r\n\r\n")
    status_line, _, header_block = head_part.decode("iso-8859-1").partition("\r\n")
    status_code = int(status_line.split(" ")[1])
    parsed_headers = dict(email.message_from_string(header_block).items())
    return status_code, parsed_headers, payload


class PortalEngineeringSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="tt_suite_")
        cls.test_db = os.path.join(cls.tmpdir, "test_school.db")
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
            app.ensure_timings_schema(conn)
            app.sync_timings(conn)
            from tests._ci_bootstrap import ensure_class9_secondary_demo
            ensure_class9_secondary_demo(conn)
            class9_engine.ensure_ix_schema(conn)

            pw_hash = dbm.hash_password("TestPrin@2026")
            conn.execute(
                """
                INSERT INTO users (username, password_hash, role, full_name, active)
                VALUES ('_ci_principal', ?, 'principal', 'CI Test Principal', 1)
                ON CONFLICT(username) DO UPDATE SET password_hash=excluded.password_hash, active=1
                """,
                (pw_hash,),
            )
            conn.commit()

    @classmethod
    def tearDownClass(cls):
        dbm.DB_PATH = cls.orig_db_path
        db_health.BACKUP_DIR = cls.orig_bkp_dir
        gc.collect()
        shutil.rmtree(cls.tmpdir, ignore_errors=True)

    def test_01_database_hardening_and_migrations(self):
        with dbm.connect() as conn:
            diag = db_health.get_system_diagnostics(conn)
            self.assertTrue(diag["healthy"])
            self.assertTrue(diag["foreign_keys_enabled"])
            self.assertEqual(diag["foreign_key_violations"], 0)
            self.assertEqual(diag["integrity_check"], "ok")

            cols = {r[1] for r in conn.execute("PRAGMA table_info(subjects)").fetchall()}
            for expected in ("slot_window", "block_length", "required_room_type", "asseb_weekly_quota"):
                self.assertIn(expected, cols)

            # Verify Migration 002 fixed EVS weekly quota to 1 (not 6 via SCIENCE substring match)
            migs = {r[0] for r in conn.execute("SELECT version FROM schema_migrations").fetchall()}
            self.assertIn("002_fix_evs_and_coscholastic_quotas", migs)
            evs_row = conn.execute(
                "SELECT slot_window, asseb_weekly_quota FROM subjects WHERE UPPER(name) LIKE '%ENVIRONMENTAL%' LIMIT 1"
            ).fetchone()
            if evs_row:
                self.assertEqual(evs_row["asseb_weekly_quota"], 1)
                self.assertEqual(evs_row["slot_window"], "P4_PLUS_ONLY")

        bkp = db_health.create_backup("ci_test")
        self.assertTrue(bkp["filename"].endswith(".db"))
        self.assertGreater(bkp["size_bytes"], 1024)

    def test_02_class9_workspace_and_pacing_engine(self):
        with dbm.connect() as conn:
            ws = class9_engine.get_workspace(conn, remaining_weeks=10)
            self.assertTrue(ws["has_ix"])
            self.assertGreaterEqual(len(ws["sections"]), 1)
            pacing = ws["pacing"]
            self.assertGreater(len(pacing["subjects"]), 0)
            self.assertGreaterEqual(pacing["overall_core_completion_pct"], 0.0)
            self.assertLessEqual(pacing["overall_core_completion_pct"], 100.0)

            first_chap = pacing["subjects"][0]["chapters"][0]
            updated = class9_engine.update_chapter_progress(
                conn, first_chap["id"], "REVISION_DONE", first_chap["est_periods"], "Revise OMR definitions.", "ci"
            )
            self.assertEqual(updated["status"], "REVISION_DONE")
            self.assertEqual(updated["completed_periods"], first_chap["est_periods"])

    def test_03_unit_test_auto_scheduler_clash_free(self):
        with dbm.connect() as conn:
            ix_sec = class9_engine.get_ix_sections(conn)[0]
            uts = class9_engine.generate_unit_test_schedule(conn, ix_sec["id"], "UT-2", "2026-12-07")
            self.assertGreater(len(uts), 0)
            for ut in uts:
                if ut["day_index"] == 5:
                    self.assertIn("Periods 3 & 4", ut["period_slot"])
                    periods = (3, 4)
                else:
                    self.assertIn("Periods 5 & 6", ut["period_slot"])
                    periods = (5, 6)
                if ut["invigilator_id"]:
                    clash = conn.execute(
                        "SELECT 1 FROM timetable WHERE teacher_id=? AND day=? AND period IN (?,?) AND section_id!=?",
                        (ut["invigilator_id"], ut["day_index"], periods[0], periods[1], ix_sec["id"]),
                    ).fetchone()
                    self.assertIsNone(clash, "Invigilator must not be double-booked in another section!")

    def test_04_asseb_20_30_50_and_27_plus_3_pass_guard(self):
        with dbm.connect() as conn:
            ix_sec = class9_engine.get_ix_sections(conn)[0]
            res = class9_engine.save_student_with_marks(
                conn,
                ix_sec["id"],
                {
                    "roll_no": 99,
                    "student_name": "Edge Case Student",
                    "elective_name": "GEOGRAPHY",
                    "status": "ACTIVE",
                    "marks": {
                        "asm": {"ut1": 40, "ut2": 40, "hy_mcq": 35, "hy_desc": 35, "hy_ia": 0, "an_mcq": 35, "an_desc": 35, "an_ia": 0},
                        "eng": {"ut1": 45, "ut2": 45, "hy_mcq": 40, "hy_desc": 40, "hy_ia": 10, "an_mcq": 13, "an_desc": 12, "an_ia": 10},
                        "math": {"ut1": 40, "ut2": 40, "hy_mcq": 35, "hy_desc": 35, "hy_ia": 9, "an_mcq": 35, "an_desc": 35, "an_ia": 9},
                        "sci": {"ut1": 40, "ut2": 40, "hy_mcq": 35, "hy_desc": 35, "hy_ia": 9, "an_mcq": 35, "an_desc": 35, "an_ia": 9},
                        "ssci": {"ut1": 40, "ut2": 40, "hy_mcq": 35, "hy_desc": 35, "hy_ia": 9, "an_mcq": 35, "an_desc": 35, "an_ia": 9},
                        "elec": {"ut1": 40, "ut2": 40, "hy_mcq": 35, "hy_desc": 35, "hy_ia": 9, "an_mcq": 35, "an_desc": 35, "an_ia": 9},
                    },
                },
            )
            ledger = class9_engine.evaluate_asseb_ledger(conn, ix_sec["id"])
            st = next(s for s in ledger["students"] if s["id"] == res["student_id"])
            self.assertFalse(st["subjects"]["eng"]["theory_ok"])
            self.assertFalse(st["subjects"]["eng"]["passed"])
            self.assertEqual(st["result"], "NEEDS_REMEDIAL")

    def test_05_timetable_quality_and_safe_optimizer(self):
        with dbm.connect() as conn:
            q1 = tt_intelligence.audit_timetable_quality(conn)
            self.assertIn("quality_score", q1)
            opt = tt_intelligence.optimize_soft_quality(conn)
            self.assertGreaterEqual(opt["after"]["quality_score"], opt["before"]["quality_score"])
            if q1["hard_valid"]:
                self.assertTrue(opt["after"]["hard_valid"])

            subs = tt_intelligence.recommend_substitutes(conn, 1, 0, 1)
            busy = {
                r[0]
                for r in conn.execute("SELECT teacher_id FROM timetable WHERE day=0 AND period=1").fetchall()
            }
            for cand in subs:
                self.assertNotIn(cand["teacher_id"], busy)

    def test_06_xlsx_5_sheet_export_validity(self):
        with dbm.connect() as conn:
            ix_sec = class9_engine.get_ix_sections(conn)[0]
            raw_bytes, fname = class9_engine.export_ix_workbook(conn, ix_sec["id"], remaining_weeks=10)
            self.assertTrue(fname.endswith(".xlsx"))
            with zipfile.ZipFile(BytesIO(raw_bytes), "r") as zf:
                names = zf.namelist()
                for i in range(1, 6):
                    self.assertIn(f"xl/worksheets/sheet{i}.xml", names)

    def test_07_http_security_csrf_auth_and_endpoints(self):
        # 1. POST without CSRF header must be blocked (403)
        st1, _, _ = invoke_http("POST", "/api/login", {"username": "_ci_principal", "password": "x"})
        self.assertEqual(st1, 403)

        # 2. Unauthenticated API call must return 401
        st2, _, _ = invoke_http("GET", "/api/class9/workspace")
        self.assertEqual(st2, 401)

        # 3. Valid login with CSRF header returns session cookie
        st3, h3, _ = invoke_http(
            "POST",
            "/api/login",
            {"username": "_ci_principal", "password": "TestPrin@2026", "role": "principal"},
            {"X-Requested-With": "fetch"},
        )
        self.assertEqual(st3, 200)
        sid_cookie = (h3.get("Set-Cookie") or "").split(";")[0]
        self.assertTrue(sid_cookie.startswith("sid="))

        # 4. Authenticated endpoints return 200 & valid JSON
        for path in ("/api/class9/workspace", "/api/timetable/quality-audit", "/api/system/diagnostics"):
            st_code, _, body = invoke_http("GET", path, headers={"Cookie": sid_cookie})
            self.assertEqual(st_code, 200, f"Failed on {path}: {body!r}")
            parsed = json.loads(body.decode("utf-8"))
            self.assertIsInstance(parsed, dict)

        # 5. Static Class IX UI assets served with strict CSP header
        for asset in ("/js/class9_prep.js", "/css/class9_prep.css"):
            st_a, ha, ba = invoke_http("GET", asset)
            self.assertEqual(st_a, 200)
            self.assertGreater(len(ba), 500)
            self.assertIn("script-src 'self'", ha.get("Content-Security-Policy") or "")

    def test_08_class9_teacher_rbac_section_and_subject_scoping(self):
        with dbm.connect() as conn:
            ix_sec = class9_engine.get_ix_sections(conn)[0]
            sid = ix_sec["id"]
            # Pick a core teacher assigned to this Class IX section (e.g., MATH or ENGLISH)
            assigned_row = conn.execute(
                """
                SELECT a.teacher_id, sub.name AS subject_name, sub.subject_type
                  FROM assignments a
                  JOIN subjects sub ON sub.id = a.subject_id
                 WHERE a.section_id = ? AND LOWER(sub.subject_type) = 'core'
                 LIMIT 1
                """,
                (sid,),
            ).fetchone()
            self.assertIsNotNone(assigned_row)
            assigned_tid = assigned_row["teacher_id"]
            assigned_key = class9_engine.map_subject_to_eval_key(
                assigned_row["subject_name"], assigned_row["subject_type"]
            )
            self.assertIsNotNone(assigned_key)

            # Create or find a teacher NOT assigned to this Class IX section
            unassigned_row = conn.execute(
                """
                SELECT id FROM teachers
                 WHERE id NOT IN (SELECT teacher_id FROM assignments WHERE section_id = ?)
                 LIMIT 1
                """,
                (sid,),
            ).fetchone()
            if unassigned_row:
                unassigned_tid = unassigned_row["id"]
            else:
                cur = conn.execute("INSERT INTO teachers (name, department) VALUES ('CI Unassigned Teacher', 'Arts')")
                unassigned_tid = cur.lastrowid

            pw_hash = dbm.hash_password("TeachCI@2026")
            conn.execute("DELETE FROM users WHERE username IN ('_ci_tch_ix', '_ci_tch_other') OR teacher_id IN (?, ?)", (assigned_tid, unassigned_tid))
            conn.execute(
                "INSERT INTO users (username, password_hash, role, full_name, teacher_id, active) VALUES ('_ci_tch_ix', ?, 'teacher', 'CI IX Teacher', ?, 1)",
                (pw_hash, assigned_tid),
            )
            conn.execute(
                "INSERT INTO users (username, password_hash, role, full_name, teacher_id, active) VALUES ('_ci_tch_other', ?, 'teacher', 'CI Other Teacher', ?, 1)",
                (pw_hash, unassigned_tid),
            )
            target_student = conn.execute("SELECT * FROM ix_students WHERE section_id=? ORDER BY roll_no LIMIT 1", (sid,)).fetchone()
            self.assertIsNotNone(target_student)
            conn.commit()

        # Login as unassigned teacher -> blocked from editing marks in this Class IX section
        st_l1, h_l1, _ = invoke_http(
            "POST", "/api/login",
            {"username": "_ci_tch_other", "password": "TeachCI@2026", "role": "teacher"},
            {"X-Requested-With": "fetch"},
        )
        self.assertEqual(st_l1, 200)
        ck_other = (h_l1.get("Set-Cookie") or "").split(";")[0]

        st_unauth_sec, _, _ = invoke_http(
            "POST", "/api/class9/students",
            {
                "id": target_student["id"],
                "section_id": sid,
                "marks": {assigned_key: {"ut1": 44, "ut2": 44, "hy_mcq": 38, "hy_desc": 38, "hy_ia": 9, "an_mcq": 39, "an_desc": 39, "an_ia": 9}},
            },
            {"Cookie": ck_other, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_unauth_sec, 403)

        # Login as assigned teacher
        st_l2, h_l2, _ = invoke_http(
            "POST", "/api/login",
            {"username": "_ci_tch_ix", "password": "TeachCI@2026", "role": "teacher"},
            {"X-Requested-With": "fetch"},
        )
        self.assertEqual(st_l2, 200)
        ck_ix = (h_l2.get("Set-Cookie") or "").split(";")[0]

        # 1) Assigned teacher CANNOT add a brand-new student (roster management restricted to staff)
        st_add, _, _ = invoke_http(
            "POST", "/api/class9/students",
            {"section_id": sid, "roll_no": 155, "student_name": "Unauthorized Roster Add", "marks": {}},
            {"Cookie": ck_ix, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_add, 403)

        # 2) Assigned teacher CANNOT mutate an unassigned subject key
        with dbm.connect() as conn:
            scope = class9_engine.get_teacher_section_scope(conn, sid, assigned_tid)
        forbidden_key = next(k for k in ("asm", "eng", "math", "sci", "ssci") if k not in scope["eval_keys"])
        st_cross_sub, _, _ = invoke_http(
            "POST", "/api/class9/students",
            {
                "id": target_student["id"],
                "section_id": sid,
                "marks": {forbidden_key: {"ut1": 1, "ut2": 2, "hy_mcq": 3, "hy_desc": 4, "hy_ia": 0, "an_mcq": 5, "an_desc": 6, "an_ia": 0}},
            },
            {"Cookie": ck_ix, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_cross_sub, 403)

        # 3) Assigned teacher CAN update marks for their own assigned subject key
        ia_val = 0 if assigned_key == "asm" else 9
        st_ok, _, _ = invoke_http(
            "POST", "/api/class9/students",
            {
                "id": target_student["id"],
                "section_id": sid,
                "roll_no": target_student["roll_no"],
                "student_name": target_student["student_name"],
                "elective_name": target_student["elective_name"],
                "status": target_student["status"],
                "marks": {assigned_key: {"ut1": 46, "ut2": 47, "hy_mcq": 40, "hy_desc": 39, "hy_ia": ia_val, "an_mcq": 41, "an_desc": 40, "an_ia": ia_val}},
            },
            {"Cookie": ck_ix, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_ok, 200)

    def test_09_phase_a_context_navigation_and_modal_bridge(self):
        # Ensure an Academic In-Charge user exists for TT_EDITORS manual slot validation
        with dbm.connect() as conn:
            pw_hash = dbm.hash_password("TestAcad@2026")
            conn.execute(
                """
                INSERT INTO users (username, password_hash, role, full_name, active, wing)
                VALUES ('_ci_academic', ?, 'academic', 'CI Academic In-Charge', 1, 'all')
                ON CONFLICT(username) DO UPDATE SET password_hash=excluded.password_hash, active=1, wing='all'
                """,
                (pw_hash,),
            )
            sample_sec = conn.execute(
                """
                SELECT s.id, a.id AS assignment_id
                  FROM sections s
                  JOIN classes c ON c.id = s.class_id
                  JOIN assignments a ON a.section_id = s.id
                 WHERE COALESCE(c.wing, 'secondary') = 'secondary'
                 LIMIT 1
                """
            ).fetchone()
            self.assertIsNotNone(sample_sec)
            conn.commit()

        st_l, h_l, _ = invoke_http(
            "POST",
            "/api/login",
            {"username": "_ci_academic", "password": "TestAcad@2026", "role": "academic"},
            {"X-Requested-With": "fetch"},
        )
        self.assertEqual(st_l, 200)
        ck_acad = (h_l.get("Set-Cookie") or "").split(";")[0]

        # 1) UX01 Operational context metadata in /api/meta and /api/stats
        st_m, _, b_m = invoke_http("GET", "/api/meta", headers={"Cookie": ck_acad})
        self.assertEqual(st_m, 200)
        meta_json = json.loads(b_m.decode("utf-8"))
        self.assertIn("active_session", meta_json)
        self.assertIn("session_name", meta_json["active_session"])
        self.assertIn("timetable_status", meta_json)
        for key in ("state", "version_name", "critical_issues", "warnings_count"):
            self.assertIn(key, meta_json["timetable_status"])
        self.assertIn("approvals", meta_json)
        self.assertIn("pending", meta_json["approvals"])

        st_s, _, b_s = invoke_http("GET", "/api/stats", headers={"Cookie": ck_acad})
        self.assertEqual(st_s, 200)
        stats_json = json.loads(b_s.decode("utf-8"))
        for key in ("active_session", "timetable_status", "approvals", "unscheduled", "incomplete_sections"):
            self.assertIn(key, stats_json)

        # 2) Static UI verification: context bar, breadcrumb, openModal/closeModal bridge, sidebar IA, institutional branding
        st_idx, _, b_idx = invoke_http("GET", "/index.html")
        self.assertEqual(st_idx, 200)
        idx_html = b_idx.decode("utf-8")
        self.assertIn('id="tb-context-bar"', idx_html)
        self.assertIn('id="page-breadcrumb"', idx_html)
        self.assertNotIn("Green Valley", idx_html)

        st_js, _, b_js = invoke_http("GET", "/js/app.js")
        self.assertEqual(st_js, 200)
        app_js = b_js.decode("utf-8")
        self.assertIn("function openModal(", app_js)
        self.assertIn("function closeModal(", app_js)
        self.assertIn("function syncContextBar(", app_js)
        self.assertIn("Validation & Versions", app_js)
        self.assertNotIn("Green Valley", app_js)

        st_css, _, b_css = invoke_http("GET", "/css/style.css")
        self.assertEqual(st_css, 200)
        style_css = b_css.decode("utf-8")
        self.assertIn(".tb-context-bar", style_css)
        self.assertIn(".dash-status-strip", style_css)

        # 3) UX15 Core workflow regressions: validation, manual slot check, V2 version overview, and Excel/PDF exports
        st_val, _, b_val = invoke_http("GET", "/api/timetable/validate", headers={"Cookie": ck_acad})
        self.assertEqual(st_val, 200)
        val_json = json.loads(b_val.decode("utf-8"))
        self.assertIn("valid", val_json)

        st_slot, _, b_slot = invoke_http(
            "POST",
            "/api/timetable/validate-slot",
            {
                "section_id": sample_sec["id"],
                "day": 0,
                "period": 1,
                "assignment_id": sample_sec["assignment_id"],
            },
            {"Cookie": ck_acad, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_slot, 200)
        slot_json = json.loads(b_slot.decode("utf-8"))
        self.assertIn("valid", slot_json)
        self.assertIn("conflicts", slot_json)

        st_v2, _, b_v2 = invoke_http("GET", "/api/v2/overview", headers={"Cookie": ck_acad})
        self.assertEqual(st_v2, 200)
        v2_json = json.loads(b_v2.decode("utf-8"))
        self.assertIn("versions", v2_json)
        self.assertIn("rules", v2_json)

        st_xl, _, b_xl = invoke_http("GET", "/api/export/all", headers={"Cookie": ck_acad})
        self.assertEqual(st_xl, 200)
        with zipfile.ZipFile(BytesIO(b_xl), "r") as zf:
            self.assertIn("xl/workbook.xml", zf.namelist())

        st_pdf, _, b_pdf = invoke_http("GET", f"/api/export/pdf/section/{sample_sec['id']}", headers={"Cookie": ck_acad})
        self.assertEqual(st_pdf, 200)
        self.assertTrue(b_pdf.startswith(b"%PDF-1.4"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
