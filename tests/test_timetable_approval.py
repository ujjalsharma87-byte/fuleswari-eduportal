"""Automated Verification Suite for Principal Timetable Approval, Clearance & Publishing Workflow."""
import email
import gc
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
import zipfile
import zlib
from io import BytesIO

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import app
import database as dbm
import db_health
import erp
import v2_engine
from erp import timetable_approval as ta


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
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost", "User-Agent: TimetableApprovalTest/1.0"]
    for k, v in hdrs.items():
        lines.append(f"{k}: {v}")
    raw_req = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body_bytes

    sock = _InMemorySocket(raw_req)
    app.Handler(sock, ("127.0.0.1", 55201), _DummyServer())
    raw_resp = sock._wfile.getvalue()
    head_part, _, payload = raw_resp.partition(b"\r\n\r\n")
    status_line, _, header_block = head_part.decode("iso-8859-1").partition("\r\n")
    status_code = int(status_line.split(" ")[1])
    parsed_headers = dict(email.message_from_string(header_block).items())
    return status_code, parsed_headers, payload


class TimetableApprovalWorkflowSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="erp_tt_approval_")
        cls.test_db = os.path.join(cls.tmpdir, "test_tt_approval.db")
        cls.orig_db_path = dbm.DB_PATH
        cls.orig_bkp_dir = db_health.BACKUP_DIR

        dbm.DB_PATH = cls.test_db
        db_health.BACKUP_DIR = os.path.join(cls.tmpdir, "backups")
        dbm.init_db(reset=True, seed_demo=True)

        with dbm.connect() as conn:
            db_health.ensure_migrations(conn)
            app.ensure_timings_schema(conn)
            app.sync_timings(conn)
            erp.ensure_timetable_approval_schema(conn)

            # Seed clean secondary Class IX - A & IX - B with Class Teachers matching P1 rule
            cls_id = conn.execute("INSERT INTO classes (name, wing) VALUES ('Class IX', 'secondary')").lastrowid
            t1 = conn.execute("INSERT INTO teachers (name, department) VALUES ('Ms. Anita Das', 'Mathematics')").lastrowid
            t2 = conn.execute("INSERT INTO teachers (name, department) VALUES ('Ms. Binita Ray', 'English')").lastrowid
            s1 = conn.execute("INSERT INTO sections (class_id, name, room, class_teacher_id) VALUES (?, 'A', 'R-101', ?)", (cls_id, t1)).lastrowid
            s2 = conn.execute("INSERT INTO sections (class_id, name, room, class_teacher_id) VALUES (?, 'B', 'R-102', ?)", (cls_id, t2)).lastrowid
            sub1 = conn.execute("INSERT INTO subjects (name, code, color, subject_type) VALUES ('Mathematics TA', 'TA-MATH', '#4f46e5', 'Core')").lastrowid
            sub2 = conn.execute("INSERT INTO subjects (name, code, color, subject_type) VALUES ('English TA', 'TA-ENG', '#0ea5e9', 'Core')").lastrowid
            a1 = conn.execute("INSERT INTO assignments (section_id, subject_id, teacher_id, periods_per_week) VALUES (?, ?, ?, 2)", (s1, sub1, t1)).lastrowid
            a2 = conn.execute("INSERT INTO assignments (section_id, subject_id, teacher_id, periods_per_week) VALUES (?, ?, ?, 2)", (s2, sub2, t2)).lastrowid

            # Valid working timetable rows (both P1 with designated Class Teachers)
            conn.execute("INSERT INTO timetable (section_id, day, period, assignment_id, teacher_id) VALUES (?, 0, 1, ?, ?)", (s1, a1, t1))
            conn.execute("INSERT INTO timetable (section_id, day, period, assignment_id, teacher_id) VALUES (?, 1, 2, ?, ?)", (s1, a1, t1))
            conn.execute("INSERT INTO timetable (section_id, day, period, assignment_id, teacher_id) VALUES (?, 0, 1, ?, ?)", (s2, a2, t2))
            conn.execute("INSERT INTO timetable (section_id, day, period, assignment_id, teacher_id) VALUES (?, 1, 2, ?, ?)", (s2, a2, t2))

            cls.t1_id = t1
            cls.t2_id = t2
            cls.s1_id = s1
            cls.s2_id = s2
            cls.sub1_id = sub1
            cls.sub2_id = sub2

            # Seed a clean HS stream/generation row to verify HS approval RBAC lock too
            import hs_engine
            hs_engine.ensure_hs_schema(conn)
            st_row = conn.execute("SELECT id FROM hs_streams ORDER BY id LIMIT 1").fetchone()
            st_id = st_row[0] if st_row else 1
            cls.hs_gen_id = conn.execute(
                "INSERT INTO hs_generations (session_id, stream_id, generation_number, status, solver_status, configuration_snapshot_json, validation_report_json, mode, created_by) VALUES (1, ?, 1, 'DRAFT', 'OPTIMAL', '{}', '{}', 'AUTO', '_ta_acad')",
                (st_id,),
            ).lastrowid

            for uname, pw, role, fname, tid in (
                ("_ta_prin", "Prin@2026", "principal", "TA Principal", None),
                ("_ta_acad", "Acad@2026", "academic", "TA Academic In-Charge", None),
                ("_ta_off", "Off@2026", "office", "TA Office Admin", None),
                ("_ta_sup", "Sup@2026", "super_admin", "TA Super Admin", None),
                ("_ta_tch", "Tch@2026", "teacher", "Ms. Anita Das", t1),
            ):
                conn.execute("DELETE FROM users WHERE username=?", (uname,))
                conn.execute(
                    "INSERT INTO users (username, password_hash, role, full_name, teacher_id, active, wing, email) VALUES (?, ?, ?, ?, ?, 1, 'all', ?)",
                    (uname, dbm.hash_password(pw), role, fname, tid, f"{uname}@fghss.edu.in"),
                )
            # Wipe pre-seeded unapproved working draft slots so we start clean with no PUBLISHED timetable
            conn.execute("DELETE FROM erp_timetable_published_slots")
            conn.execute("UPDATE v2_versions SET state='DRAFT', approved_by=NULL, published_by='', published_at='' WHERE state='PUBLISHED'")
            conn.commit()

    @classmethod
    def tearDownClass(cls):
        dbm.DB_PATH = cls.orig_db_path
        db_health.BACKUP_DIR = cls.orig_bkp_dir
        gc.collect()
        shutil.rmtree(cls.tmpdir, ignore_errors=True)

    def _login(self, username: str, password: str, role: str) -> str:
        st, hdrs, raw = invoke_http(
            "POST",
            "/api/login",
            {"username": username, "password": password, "role": role},
            {"X-Requested-With": "fetch"},
        )
        self.assertEqual(st, 200, f"Login failed for {username}: {raw!r}")
        return hdrs["Set-Cookie"].split(";", 1)[0]

    def test_01_complete_workflow_isolation_permissions_and_revision_cycle(self):
        acad_ck = self._login("_ta_acad", "Acad@2026", "academic")
        prin_ck = self._login("_ta_prin", "Prin@2026", "principal")
        off_ck = self._login("_ta_off", "Off@2026", "office")
        sup_ck = self._login("_ta_sup", "Sup@2026", "super_admin")
        tch_ck = self._login("_ta_tch", "Tch@2026", "teacher")

        # [Scenario 8] Before publication, official timetable is NOT visible to teacher/office
        st_off0, _, raw_off0 = invoke_http("GET", "/api/erp/timetable/official", headers={"Cookie": tch_ck})
        self.assertEqual(st_off0, 200)
        d_off0 = json.loads(raw_off0)
        self.assertFalse(d_off0["published"])
        self.assertEqual(d_off0["items"], [])

        st_my0, _, raw_my0 = invoke_http("GET", "/api/my/dashboard", headers={"Cookie": tch_ck})
        self.assertEqual(st_my0, 200)
        self.assertEqual(json.loads(raw_my0)["cells"], [])
        self.assertFalse(json.loads(raw_my0)["official_timetable"])

        # [Scenario 1] Academic In-Charge creates Draft revision -> validates -> submits to Principal
        st_dr, _, raw_dr = invoke_http(
            "POST",
            "/api/erp/timetable/approvals/draft-revision",
            {"name": "Term 1 Routine R1", "from_working": True},
            {"Cookie": acad_ck, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_dr, 200, raw_dr)
        vid = json.loads(raw_dr)["version"]["id"]

        st_val, _, raw_val = invoke_http(
            "POST",
            f"/api/erp/timetable/approvals/{vid}/validate",
            {},
            {"Cookie": acad_ck, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_val, 200, raw_val)
        self.assertTrue(json.loads(raw_val)["ok"])
        self.assertEqual(json.loads(raw_val)["version"]["state"], "VALIDATED")

        # Attempt spoofed user_id / actor on submit — server uses authenticated Academic user
        st_sub, _, raw_sub = invoke_http(
            "POST",
            f"/api/erp/timetable/approvals/{vid}/submit",
            {"remarks": "Ready for Principal review", "user_id": 1, "submitted_by": "spoofed_user"},
            {"Cookie": acad_ck, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_sub, 200, raw_sub)
        sub_v = json.loads(raw_sub)["version"]
        self.assertEqual(sub_v["state"], "SUBMITTED_FOR_APPROVAL")
        self.assertEqual(sub_v["submitted_by"], "_ta_acad")

        # Principal receives submission notification
        _, _, raw_pn = invoke_http("GET", "/api/erp/timetable/notifications", headers={"Cookie": prin_ck})
        pn_titles = [n["title"] for n in json.loads(raw_pn)["items"]]
        self.assertTrue(any("Submitted for Approval" in t for t in pn_titles), pn_titles)

        # Still unapproved (SUBMITTED_FOR_APPROVAL) -> teacher still sees NO official timetable
        self.assertFalse(json.loads(invoke_http("GET", "/api/erp/timetable/official", headers={"Cookie": tch_ck})[2])["published"])

        # [Scenarios 2, 6, 7, 10] Unauthorized direct API approval/publish attempts MUST be blocked (403)
        for ck, who in ((acad_ck, "academic"), (off_ck, "office"), (tch_ck, "teacher"), (sup_ck, "super_admin")):
            for ep in (
                f"/api/erp/timetable/approvals/{vid}/start-review",
                f"/api/erp/timetable/approvals/{vid}/approve",
                f"/api/erp/timetable/approvals/{vid}/approve-and-publish",
                f"/api/erp/timetable/approvals/{vid}/publish",
                f"/api/erp/timetable/approvals/{vid}/reject",
                f"/api/erp/timetable/approvals/{vid}/return",
            ):
                st_b, _, _ = invoke_http("POST", ep, {"remarks": "Bypass"}, {"Cookie": ck, "X-Requested-With": "fetch"})
                self.assertEqual(st_b, 403, f"Expected 403 for {who} on {ep}, got {st_b}")

            # Also verify HS timetable endpoint blocks non-Principal APPROVE / PUBLISH
            for act in ("APPROVE", "PUBLISH"):
                st_hs, _, _ = invoke_http(
                    "POST",
                    f"/api/hs/generations/{self.hs_gen_id}/transition",
                    {"action": act},
                    {"Cookie": ck, "X-Requested-With": "fetch"},
                )
                self.assertEqual(st_hs, 403, f"HS {act} should be 403 for {who}")

        # [Scenario 4] Principal starts review, tries empty remark rejection (400), then rejects with valid remarks (200)
        st_sr, _, _ = invoke_http(
            "POST", f"/api/erp/timetable/approvals/{vid}/start-review", {}, {"Cookie": prin_ck, "X-Requested-With": "fetch"}
        )
        self.assertEqual(st_sr, 200)

        st_rj0, _, _ = invoke_http(
            "POST", f"/api/erp/timetable/approvals/{vid}/reject", {"remarks": "no"}, {"Cookie": prin_ck, "X-Requested-With": "fetch"}
        )
        self.assertEqual(st_rj0, 400)

        st_rj, _, raw_rj = invoke_http(
            "POST",
            f"/api/erp/timetable/approvals/{vid}/reject",
            {"remarks": "Adjust Tuesday afternoon slot allocation"},
            {"Cookie": prin_ck, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_rj, 200, raw_rj)
        self.assertEqual(json.loads(raw_rj)["version"]["state"], "REJECTED")
        self.assertIn("Tuesday afternoon", json.loads(raw_rj)["version"]["rejection_remarks"])

        # Academic In-Charge receives rejection notification
        _, _, raw_an = invoke_http("GET", "/api/erp/timetable/notifications", headers={"Cookie": acad_ck})
        self.assertTrue(any("Rejected" in n["title"] for n in json.loads(raw_an)["items"]))

        # [Scenario 5] Academic In-Charge revises rejected timetable -> validates -> resubmits
        st_rev, _, raw_rev = invoke_http(
            "POST", f"/api/erp/timetable/approvals/{vid}/revise", {}, {"Cookie": acad_ck, "X-Requested-With": "fetch"}
        )
        self.assertEqual(st_rev, 200)
        self.assertEqual(json.loads(raw_rev)["version"]["state"], "DRAFT")

        self.assertEqual(
            invoke_http("POST", f"/api/erp/timetable/approvals/{vid}/submit", {"remarks": "Adjusted per Principal feedback"}, {"Cookie": acad_ck, "X-Requested-With": "fetch"})[0],
            200,
        )

        # [Scenario 3 & 9] Principal approves and publishes -> official timetable visible to authorised users
        st_ap, _, raw_ap = invoke_http(
            "POST",
            f"/api/erp/timetable/approvals/{vid}/approve",
            {"remarks": "Cleared cleanly"},
            {"Cookie": prin_ck, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_ap, 200, raw_ap)
        self.assertEqual(json.loads(raw_ap)["version"]["state"], "APPROVED")
        self.assertEqual(json.loads(raw_ap)["version"]["approved_by"], "_ta_prin")

        st_pub, _, raw_pub = invoke_http(
            "POST",
            f"/api/erp/timetable/approvals/{vid}/publish",
            {},
            {"Cookie": prin_ck, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_pub, 200, raw_pub)
        self.assertEqual(json.loads(raw_pub)["version"]["state"], "PUBLISHED")
        self.assertEqual(json.loads(raw_pub)["version"]["published_by"], "_ta_prin")

        # Teacher now sees ONLY their own published periods (t1: 2 slots) and receives publication notification
        st_my1, _, raw_my1 = invoke_http("GET", "/api/my/dashboard", headers={"Cookie": tch_ck})
        self.assertEqual(st_my1, 200)
        my1 = json.loads(raw_my1)
        self.assertTrue(my1["official_timetable"])
        self.assertEqual(len(my1["cells"]), 2)

        st_off_t, _, raw_off_t = invoke_http("GET", "/api/erp/timetable/official", headers={"Cookie": tch_ck})
        self.assertEqual(st_off_t, 200)
        self.assertEqual(len(json.loads(raw_off_t)["items"]), 2)  # strictly teacher t1's 2 periods, not t2's 2 periods

        st_off_o, _, raw_off_o = invoke_http("GET", "/api/erp/timetable/official", headers={"Cookie": off_ck})
        self.assertEqual(st_off_o, 200)
        self.assertEqual(len(json.loads(raw_off_o)["items"]), 4)  # Office sees all 4 official slots

        _, _, raw_tn = invoke_http("GET", "/api/erp/timetable/notifications", headers={"Cookie": tch_ck})
        self.assertTrue(any("Official School Timetable Published" in n["title"] for n in json.loads(raw_tn)["items"]))

        # [Scenario 11] Approval history & immutable central audit logs record transitions
        _, _, raw_det = invoke_http("GET", f"/api/erp/timetable/approvals/{vid}", headers={"Cookie": prin_ck})
        det = json.loads(raw_det)
        actions = [h["action"] for h in det["history"]]
        for expected in ("CREATE_REVISION", "VALIDATE", "SUBMIT", "START_REVIEW", "REJECT", "REOPEN_FOR_REVISION", "RESUBMIT", "APPROVE", "PUBLISH"):
            self.assertIn(expected, actions, f"Missing history action {expected}: {actions}")

        with dbm.connect() as conn:
            aud_rows = conn.execute(
                "SELECT action, actor_username, status FROM erp_audit_logs WHERE module_code IN ('timetable', 'security') ORDER BY id DESC"
            ).fetchall()
            aud_pairs = {(r["action"], r["actor_username"], r["status"]) for r in aud_rows}
            self.assertIn(("TIMETABLE_SUBMITTED", "_ta_acad", "SUCCESS"), aud_pairs)
            self.assertIn(("TIMETABLE_APPROVED", "_ta_prin", "SUCCESS"), aud_pairs)
            self.assertIn(("TIMETABLE_PUBLISHED", "_ta_prin", "SUCCESS"), aud_pairs)
            self.assertIn(("ACCESS_DENIED", "_ta_acad", "DENIED"), aud_pairs)
            self.assertIn(("ACCESS_DENIED", "_ta_off", "DENIED"), aud_pairs)

        # [Scenario 12] Revising a published timetable creates a new Draft requiring fresh approval; old stays PUBLISHED until new is published
        st_rev2, _, raw_rev2 = invoke_http(
            "POST",
            "/api/erp/timetable/approvals/draft-revision",
            {"name": "Term 1 Revision R2", "source_version_id": vid, "from_working": False},
            {"Cookie": acad_ck, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_rev2, 200)
        vid2 = json.loads(raw_rev2)["version"]["id"]
        self.assertNotEqual(vid2, vid)
        self.assertEqual(json.loads(raw_rev2)["version"]["state"], "DRAFT")

        # Cannot publish R2 directly without Principal approval after submission (409)
        self.assertEqual(
            invoke_http("POST", f"/api/erp/timetable/approvals/{vid2}/publish", {}, {"Cookie": prin_ck, "X-Requested-With": "fetch"})[0],
            409,
        )
        # Old version vid STILL PUBLISHED while R2 is submitted
        self.assertEqual(
            invoke_http("POST", f"/api/erp/timetable/approvals/{vid2}/submit", {}, {"Cookie": acad_ck, "X-Requested-With": "fetch"})[0],
            200,
        )
        self.assertEqual(
            json.loads(invoke_http("GET", f"/api/erp/timetable/approvals/{vid}", headers={"Cookie": prin_ck})[2])["version"]["state"],
            "PUBLISHED",
        )
        # Principal approves & publishes R2 -> R1 automatically becomes SUPERSEDED
        self.assertEqual(
            invoke_http("POST", f"/api/erp/timetable/approvals/{vid2}/approve-and-publish", {}, {"Cookie": prin_ck, "X-Requested-With": "fetch"})[0],
            200,
        )
        self.assertEqual(
            json.loads(invoke_http("GET", f"/api/erp/timetable/approvals/{vid}", headers={"Cookie": prin_ck})[2])["version"]["state"],
            "SUPERSEDED",
        )
        self.assertEqual(
            json.loads(invoke_http("GET", f"/api/erp/timetable/approvals/{vid2}", headers={"Cookie": prin_ck})[2])["version"]["state"],
            "PUBLISHED",
        )

    def test_02_critical_conflicts_block_submission_and_approval(self):
        acad_ck = self._login("_ta_acad", "Acad@2026", "academic")
        prin_ck = self._login("_ta_prin", "Prin@2026", "principal")

        with dbm.connect() as conn:
            # Create a draft version with a teacher double-booking clash on (t1, day=2, period=3) across s1 & s2
            vid_bad = conn.execute(
                "INSERT INTO v2_versions (name, session, wing, mode, state, created_by) VALUES ('Conflict Test Draft', '2026-27', 'secondary', 'MANUAL', 'DRAFT', '_ta_acad')"
            ).lastrowid
            conn.execute(
                "INSERT INTO v2_cells (version_id, section_id, group_code, day, period, subject_id, teacher_id, room_label) VALUES (?, ?, 'ALL', 2, 3, ?, ?, 'R-101')",
                (vid_bad, self.s1_id, self.sub1_id, self.t1_id),
            )
            conn.execute(
                "INSERT INTO v2_cells (version_id, section_id, group_code, day, period, subject_id, teacher_id, room_label) VALUES (?, ?, 'ALL', 2, 3, ?, ?, 'R-102')",
                (vid_bad, self.s2_id, self.sub2_id, self.t1_id),
            )
            conn.commit()

        st_s, _, raw_s = invoke_http(
            "POST", f"/api/erp/timetable/approvals/{vid_bad}/submit", {}, {"Cookie": acad_ck, "X-Requested-With": "fetch"}
        )
        self.assertEqual(st_s, 409, raw_s)
        self.assertEqual(json.loads(raw_s)["code"], "CRITICAL_CONFLICTS")

        # Even if tampered into SUBMITTED_FOR_APPROVAL, Principal approve endpoint must block critical conflicts (409)
        with dbm.connect() as conn:
            conn.execute("UPDATE v2_versions SET state='SUBMITTED_FOR_APPROVAL' WHERE id=?", (vid_bad,))
            conn.commit()
        st_ap, _, raw_ap = invoke_http(
            "POST", f"/api/erp/timetable/approvals/{vid_bad}/approve", {}, {"Cookie": prin_ck, "X-Requested-With": "fetch"}
        )
        self.assertEqual(st_ap, 409, raw_ap)

    def test_03_static_csp_check(self):
        st, _, raw = invoke_http("GET", "/js/erp_timetable_approval.js")
        self.assertEqual(st, 200)
        js = raw.decode("utf-8")
        self.assertIn("renderErpTimetableApprovalPage", js)
        self.assertIn("tta-approve-btn", js)
        self.assertIn("tta-search-input", js)
        self.assertIn("tta-compare-btn", js)
        self.assertIn("tta-rev-tab", js)
        for bad in ("onclick=", "onload=", "onerror=", "eval(", "javascript:"):
            self.assertNotIn(bad, js)

        st_a, _, raw_a = invoke_http("GET", "/js/app.js")
        self.assertEqual(st_a, 200)
        app_js = raw_a.decode("utf-8")
        self.assertNotIn("id: 'docusign'", app_js)
        self.assertIn("id: 'erp-timetable-approval'", app_js)
        self.assertIn("refreshMeta", app_js)
        self.assertIn("openMoveSwapModal", app_js)
        self.assertIn("dayListHTML", app_js)
        self.assertIn("tt-mobile-view-toggle", app_js)
        for bad in ("onclick=", "onload=", "onerror=", "eval(", "javascript:"):
            self.assertNotIn(bad, app_js)

    def test_04_meta_stats_dashboard_sync_and_v2_transition_enforcement(self):
        acad_ck = self._login("_ta_acad", "Acad@2026", "academic")
        prin_ck = self._login("_ta_prin", "Prin@2026", "principal")

        # Create clean Draft Revision via /api/v2/versions/<id>/transition revision action and sync working timetable
        st_rev, _, raw_rev = invoke_http(
            "POST",
            "/api/v2/versions/1/transition",
            {"action": "revision"},
            {"Cookie": acad_ck, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_rev, 200, raw_rev)
        vid = json.loads(raw_rev)["version"]["id"]
        self.assertEqual(
            invoke_http("POST", f"/api/erp/timetable/approvals/{vid}/sync-working", {}, {"Cookie": acad_ck, "X-Requested-With": "fetch"})[0],
            200,
        )

        # Academic cannot publish directly via v2 transition (403)
        st_p403, _, _ = invoke_http(
            "POST",
            f"/api/v2/versions/{vid}/transition",
            {"action": "publish"},
            {"Cookie": acad_ck, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_p403, 403)

        # Principal cannot publish an unsubmitted DRAFT via v2 transition (409)
        st_p409, _, _ = invoke_http(
            "POST",
            f"/api/v2/versions/{vid}/transition",
            {"action": "publish"},
            {"Cookie": prin_ck, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_p409, 409)

        # Academic submits -> /api/meta, /api/stats, and /api/erp/dashboard/summary reflect SUBMITTED_FOR_APPROVAL
        self.assertEqual(
            invoke_http("POST", f"/api/erp/timetable/approvals/{vid}/submit", {}, {"Cookie": acad_ck, "X-Requested-With": "fetch"})[0],
            200,
        )
        meta_sub = json.loads(invoke_http("GET", "/api/meta", headers={"Cookie": prin_ck})[2])
        self.assertEqual(meta_sub["timetable_status"]["state"], "SUBMITTED_FOR_APPROVAL")
        self.assertGreaterEqual(meta_sub["approvals"]["pending"], 1)

        prin_sum = json.loads(invoke_http("GET", "/api/erp/dashboard/summary", headers={"Cookie": prin_ck})[2])
        self.assertGreaterEqual(prin_sum["timetable_approval"]["pending_review"], 1)
        self.assertEqual(prin_sum["timetable_approval"]["latest_version"]["state"], "SUBMITTED_FOR_APPROVAL")

        # Principal approves -> synchronized as APPROVED across /api/stats and Academic dashboard summary
        st_app, _, raw_app = invoke_http(
            "POST", f"/api/erp/timetable/approvals/{vid}/approve", {"remarks": "Approved for release"}, {"Cookie": prin_ck, "X-Requested-With": "fetch"}
        )
        self.assertEqual(st_app, 200, raw_app)
        app_ver = json.loads(raw_app)["version"]
        self.assertEqual(app_ver["state"], "APPROVED")
        self.assertEqual(app_ver["approved_by"], "_ta_prin")
        self.assertTrue(bool(app_ver["approved_at"]))

        stats_app = json.loads(invoke_http("GET", "/api/stats", headers={"Cookie": acad_ck})[2])
        self.assertEqual(stats_app["timetable_status"]["state"], "APPROVED")
        self.assertEqual(stats_app["timetable_status"]["approved_by"], "_ta_prin")
        self.assertGreaterEqual(stats_app["approvals"]["approved"], 1)

        acad_sum = json.loads(invoke_http("GET", "/api/erp/dashboard/summary", headers={"Cookie": acad_ck})[2])
        self.assertEqual(acad_sum["timetable_approval"]["latest_version"]["state"], "APPROVED")
        self.assertEqual(acad_sum["timetable_approval"]["latest_version"]["approved_by"], "_ta_prin")

        # Principal publishes Approved version via /api/v2/versions/<id>/transition action='publish' -> routes through erp.timetable_approval
        st_pub, _, raw_pub = invoke_http(
            "POST",
            f"/api/v2/versions/{vid}/transition",
            {"action": "publish"},
            {"Cookie": prin_ck, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_pub, 200, raw_pub)
        meta_pub = json.loads(invoke_http("GET", "/api/meta", headers={"Cookie": acad_ck})[2])
        self.assertEqual(meta_pub["timetable_status"]["state"], "PUBLISHED")
        self.assertEqual(meta_pub["timetable_status"]["published_by"], "_ta_prin")
        with dbm.connect() as conn:
            pub_slots = conn.execute("SELECT COUNT(*) FROM erp_timetable_published_slots WHERE version_id=?", (vid,)).fetchone()[0]
            self.assertGreater(pub_slots, 0)

    def test_05_timetable_freeze_and_unfreeze_enforcement(self):
        acad_ck = self._login("_ta_acad", "Acad@2026", "academic")
        prin_ck = self._login("_ta_prin", "Prin@2026", "principal")
        off_ck = self._login("_ta_off", "Off@2026", "office")

        # Create, validate, submit, approve & publish a fresh revision (auto-freezes on publish)
        st_rev, _, raw_rev = invoke_http(
            "POST",
            "/api/erp/timetable/approvals/draft-revision",
            {"name": "Freeze Cycle Draft", "from_working": True},
            {"Cookie": acad_ck, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_rev, 200, raw_rev)
        vid = json.loads(raw_rev)["version"]["id"]
        self.assertEqual(
            invoke_http("POST", f"/api/erp/timetable/approvals/{vid}/submit", {}, {"Cookie": acad_ck, "X-Requested-With": "fetch"})[0],
            200,
        )
        st_pub, _, raw_pub = invoke_http(
            "POST", f"/api/erp/timetable/approvals/{vid}/approve-and-publish", {}, {"Cookie": prin_ck, "X-Requested-With": "fetch"}
        )
        self.assertEqual(st_pub, 200, raw_pub)
        self.assertTrue(bool(json.loads(raw_pub)["version"]["is_frozen"]))

        fs = json.loads(invoke_http("GET", "/api/erp/timetable/freeze-status", headers={"Cookie": acad_ck})[2])
        self.assertTrue(fs["is_frozen"])
        self.assertEqual(fs["version_id"], vid)
        self.assertEqual(fs["frozen_by"], "_ta_prin")

        # While frozen, legacy /api/timetable/slot, /generate, and generate-controlled are blocked (409)
        st_slot, _, raw_slot = invoke_http(
            "PUT",
            "/api/timetable/slot",
            {"section_id": self.s1_id, "day": 0, "period": 3, "subject_id": self.sub1_id, "teacher_id": self.t1_id},
            {"Cookie": acad_ck, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_slot, 409, raw_slot)
        self.assertEqual(json.loads(raw_slot)["code"], "TIMETABLE_FROZEN")

        st_gen, _, _ = invoke_http(
            "POST",
            "/api/erp/timetable/generate-controlled",
            {"mode": "fill_empty"},
            {"Cookie": acad_ck, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_gen, 409)

        # Non-Principals blocked from freeze/unfreeze (403)
        for ck in (acad_ck, off_ck):
            self.assertEqual(
                invoke_http("POST", f"/api/erp/timetable/approvals/{vid}/unfreeze", {"reason": "Attempt bypass"}, {"Cookie": ck, "X-Requested-With": "fetch"})[0],
                403,
            )
            self.assertEqual(
                invoke_http("POST", f"/api/erp/timetable/approvals/{vid}/freeze", {"reason": "Attempt bypass"}, {"Cookie": ck, "X-Requested-With": "fetch"})[0],
                403,
            )

        # Unfreeze requires reason >= 5 chars (400 if short)
        self.assertEqual(
            invoke_http("POST", f"/api/erp/timetable/approvals/{vid}/unfreeze", {"reason": "no"}, {"Cookie": prin_ck, "X-Requested-With": "fetch"})[0],
            400,
        )

        # Principal unfreezes with valid reason -> editing allowed, UNFREEZE history logged
        st_uf, _, raw_uf = invoke_http(
            "POST",
            f"/api/erp/timetable/approvals/{vid}/unfreeze",
            {"reason": "Approved emergency period swap adjustment"},
            {"Cookie": prin_ck, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_uf, 200, raw_uf)
        self.assertFalse(bool(json.loads(raw_uf)["version"]["is_frozen"]))

        st_slot_ok, _, raw_slot_ok = invoke_http(
            "PUT",
            "/api/timetable/slot",
            {"section_id": self.s1_id, "day": 0, "period": 3, "subject_id": self.sub1_id, "teacher_id": self.t1_id},
            {"Cookie": acad_ck, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_slot_ok, 200, raw_slot_ok)

        # Principal re-freezes -> edits blocked again, while creating a new Draft Revision stays permitted
        st_fr, _, raw_fr = invoke_http(
            "POST",
            f"/api/erp/timetable/approvals/{vid}/freeze",
            {"reason": "Schedule locked after adjustment"},
            {"Cookie": prin_ck, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_fr, 200, raw_fr)
        self.assertTrue(bool(json.loads(raw_fr)["version"]["is_frozen"]))
        self.assertEqual(
            invoke_http(
                "PUT",
                "/api/timetable/slot",
                {"section_id": self.s1_id, "day": 0, "period": 3, "subject_id": self.sub1_id, "teacher_id": self.t1_id},
                {"Cookie": acad_ck, "X-Requested-With": "fetch"},
            )[0],
            409,
        )
        self.assertEqual(
            invoke_http(
                "POST",
                "/api/erp/timetable/approvals/draft-revision",
                {"name": "Post-Freeze Next Draft", "source_version_id": vid, "from_working": False},
                {"Cookie": acad_ck, "X-Requested-With": "fetch"},
            )[0],
            200,
        )

        det = json.loads(invoke_http("GET", f"/api/erp/timetable/approvals/{vid}", headers={"Cookie": prin_ck})[2])
        actions = [h["action"] for h in det["history"]]
        self.assertIn("UNFREEZE", actions)
        self.assertIn("FREEZE", actions)

    def test_06_version_detail_workload_and_version_comparison(self):
        acad_ck = self._login("_ta_acad", "Acad@2026", "academic")
        prin_ck = self._login("_ta_prin", "Prin@2026", "principal")

        # List approvals returns sessions and wings metadata
        st_ls, _, raw_ls = invoke_http("GET", "/api/erp/timetable/approvals", headers={"Cookie": prin_ck})
        self.assertEqual(st_ls, 200)
        ls = json.loads(raw_ls)
        self.assertIn("sessions", ls)
        self.assertIn("wings", ls)
        self.assertIsInstance(ls["sessions"], list)
        self.assertIn("secondary", ls["wings"])

        with dbm.connect() as conn:
            v1 = conn.execute(
                "INSERT INTO v2_versions (name, session, wing, mode, state, created_by) VALUES ('Compare Base V1', '2026-27', 'secondary', 'MANUAL', 'DRAFT', '_ta_acad')"
            ).lastrowid
            # t1 teaches s1 and s2 simultaneously on day=3, period=4 -> 1 actual period, 2 section coverage, 1 combined
            conn.execute(
                "INSERT INTO v2_cells (version_id, section_id, group_code, day, period, subject_id, teacher_id, room_label) VALUES (?, ?, 'OPT1', 3, 4, ?, ?, 'R-101')",
                (v1, self.s1_id, self.sub1_id, self.t1_id),
            )
            conn.execute(
                "INSERT INTO v2_cells (version_id, section_id, group_code, day, period, subject_id, teacher_id, room_label) VALUES (?, ?, 'OPT1', 3, 4, ?, ?, 'R-101')",
                (v1, self.s2_id, self.sub1_id, self.t1_id),
            )
            # t2 teaches s2 on day=2, period=5 (will be removed in V2) and s1 on day=4, period=1 (will be changed in V2)
            conn.execute(
                "INSERT INTO v2_cells (version_id, section_id, group_code, day, period, subject_id, teacher_id, room_label) VALUES (?, ?, 'ALL', 2, 5, ?, ?, 'R-102')",
                (v1, self.s2_id, self.sub2_id, self.t2_id),
            )
            conn.execute(
                "INSERT INTO v2_cells (version_id, section_id, group_code, day, period, subject_id, teacher_id, room_label) VALUES (?, ?, 'ALL', 4, 1, ?, ?, 'R-101')",
                (v1, self.s1_id, self.sub2_id, self.t2_id),
            )

            v2 = conn.execute(
                "INSERT INTO v2_versions (name, session, wing, mode, state, parent_version_id, created_by) VALUES ('Compare Target V2', '2026-27', 'secondary', 'MANUAL', 'DRAFT', ?, '_ta_acad')",
                (v1,),
            ).lastrowid
            # Identical combined slot for t1 on day=3, period=4
            conn.execute(
                "INSERT INTO v2_cells (version_id, section_id, group_code, day, period, subject_id, teacher_id, room_label) VALUES (?, ?, 'OPT1', 3, 4, ?, ?, 'R-101')",
                (v2, self.s1_id, self.sub1_id, self.t1_id),
            )
            conn.execute(
                "INSERT INTO v2_cells (version_id, section_id, group_code, day, period, subject_id, teacher_id, room_label) VALUES (?, ?, 'OPT1', 3, 4, ?, ?, 'R-101')",
                (v2, self.s2_id, self.sub1_id, self.t1_id),
            )
            # CHANGED slot on (s1, day=4, period=1): switched teacher from t2 to t1 and subject sub2 to sub1
            conn.execute(
                "INSERT INTO v2_cells (version_id, section_id, group_code, day, period, subject_id, teacher_id, room_label) VALUES (?, ?, 'ALL', 4, 1, ?, ?, 'R-101')",
                (v2, self.s1_id, self.sub1_id, self.t1_id),
            )
            # ADDED slot on (s1, day=5, period=2) for t1 -> t1 actual increases from 1 to 3
            conn.execute(
                "INSERT INTO v2_cells (version_id, section_id, group_code, day, period, subject_id, teacher_id, room_label) VALUES (?, ?, 'ALL', 5, 2, ?, ?, 'R-101')",
                (v2, self.s1_id, self.sub1_id, self.t1_id),
            )
            conn.commit()

        # Verify workload_summary and workload_stats in version detail
        st_d1, _, raw_d1 = invoke_http("GET", f"/api/erp/timetable/approvals/{v1}", headers={"Cookie": prin_ck})
        self.assertEqual(st_d1, 200, raw_d1)
        d1 = json.loads(raw_d1)
        self.assertIn("workload_summary", d1)
        self.assertIn("workload_stats", d1)
        wl_by_tid = {w["teacher_id"]: w for w in d1["workload_summary"]}
        self.assertEqual(wl_by_tid[self.t1_id]["actual_weekly_periods"], 1)
        self.assertEqual(wl_by_tid[self.t1_id]["section_coverage_periods"], 2)
        self.assertEqual(wl_by_tid[self.t1_id]["combined_periods"], 1)
        self.assertEqual(d1["workload_stats"]["combined_teachers_count"], 1)

        # Verify side-by-side comparison endpoint
        st_cmp, _, raw_cmp = invoke_http("GET", f"/api/erp/timetable/approvals/{v1}/compare/{v2}", headers={"Cookie": acad_ck})
        self.assertEqual(st_cmp, 200, raw_cmp)
        cmp_data = json.loads(raw_cmp)
        s = cmp_data["summary"]
        self.assertEqual(s["added"], 1)
        self.assertEqual(s["removed"], 1)
        self.assertEqual(s["changed"], 1)
        self.assertEqual(s["unchanged"], 2)
        self.assertEqual(s["total_diffs"], 3)
        self.assertEqual(s["teachers_impacted"], 2)

        changes = {d["change"]: d for d in cmp_data["diffs"]}
        self.assertIn("ADDED", changes)
        self.assertIn("REMOVED", changes)
        self.assertIn("CHANGED", changes)

        deltas = {td["teacher_id"]: td for td in cmp_data["teacher_deltas"]}
        self.assertEqual(deltas[self.t1_id]["before_periods"], 1)
        self.assertEqual(deltas[self.t1_id]["after_periods"], 3)
        self.assertEqual(deltas[self.t1_id]["delta"], 2)
        self.assertEqual(deltas[self.t2_id]["before_periods"], 2)
        self.assertEqual(deltas[self.t2_id]["after_periods"], 0)
        self.assertEqual(deltas[self.t2_id]["delta"], -2)

        # Non-existent comparison returns 404
        st_404, _, _ = invoke_http("GET", f"/api/erp/timetable/approvals/{v1}/compare/999999", headers={"Cookie": prin_ck})
        self.assertEqual(st_404, 404)

    def test_07_unified_teacher_workload_reconciliation_and_stage4_checks(self):
        prin_ck = self._login("_ta_prin", "Prin@2026", "principal")

        with dbm.connect() as conn:
            t_comb = conn.execute(
                "INSERT INTO teachers (name, department) VALUES ('Mr. Combined Prac', 'Science')"
            ).lastrowid
            sub_opt = conn.execute(
                "INSERT INTO subjects (name, code, color, subject_type) VALUES ('Hindi Stage4', 'S4-HIN', '#7c3aed', 'Optional')"
            ).lastrowid
            sub_prac = conn.execute(
                "INSERT INTO subjects (name, code, color, subject_type) VALUES ('Science Practical Stage4', 'S4-PRAC', '#0ea5e9', 'Practical')"
            ).lastrowid
            a_o1 = conn.execute(
                "INSERT INTO assignments (section_id, subject_id, teacher_id, periods_per_week) VALUES (?, ?, ?, 1)",
                (self.s1_id, sub_opt, t_comb),
            ).lastrowid
            a_o2 = conn.execute(
                "INSERT INTO assignments (section_id, subject_id, teacher_id, periods_per_week) VALUES (?, ?, ?, 1)",
                (self.s2_id, sub_opt, t_comb),
            ).lastrowid
            a_pr = conn.execute(
                "INSERT INTO assignments (section_id, subject_id, teacher_id, periods_per_week) VALUES (?, ?, ?, 2)",
                (self.s1_id, sub_prac, t_comb),
            ).lastrowid

            # Simultaneous combined lesson across s1 & s2 on Tuesday (day=1) Period 4 -> 1 actual, 2 coverage, +1 combined
            conn.execute("INSERT INTO timetable (section_id, day, period, assignment_id, teacher_id) VALUES (?, 1, 4, ?, ?)", (self.s1_id, a_o1, t_comb))
            conn.execute("INSERT INTO timetable (section_id, day, period, assignment_id, teacher_id) VALUES (?, 1, 4, ?, ?)", (self.s2_id, a_o2, t_comb))
            # Double practical period on Thursday (day=3) Periods 5 & 6 in s1 -> 2 actual, 2 practical, 1 double pair
            conn.execute("INSERT INTO timetable (section_id, day, period, assignment_id, teacher_id) VALUES (?, 3, 5, ?, ?)", (self.s1_id, a_pr, t_comb))
            conn.execute("INSERT INTO timetable (section_id, day, period, assignment_id, teacher_id) VALUES (?, 3, 6, ?, ?)", (self.s1_id, a_pr, t_comb))
            conn.commit()

        # 1. /api/timetable/teacher-counts
        st_tc, _, raw_tc = invoke_http("GET", "/api/timetable/teacher-counts", headers={"Cookie": prin_ck})
        self.assertEqual(st_tc, 200, raw_tc)
        tc_map = {t["id"]: t for t in json.loads(raw_tc)["teachers"]}
        row_c = tc_map[t_comb]
        self.assertEqual(row_c["actual_weekly_periods"], 3)
        self.assertEqual(row_c["total_classes"], 3)
        self.assertEqual(row_c["section_coverage"], 4)
        self.assertEqual(row_c["combined_periods"], 1)
        self.assertEqual(row_c["practical_periods"], 2)
        self.assertEqual(row_c["double_periods"], 1)
        self.assertEqual(row_c["daily_counts"][1], 1)
        self.assertEqual(row_c["daily_counts"][3], 2)
        self.assertEqual(len(row_c["combined_details"]), 1)
        self.assertTrue(any("Class Teacher" in d for d in tc_map[self.t1_id]["non_teaching_duties"]))

        # 2. /api/teachers
        st_tr, _, raw_tr = invoke_http("GET", "/api/teachers", headers={"Cookie": prin_ck})
        self.assertEqual(st_tr, 200, raw_tr)
        tr_map = {t["id"]: t for t in json.loads(raw_tr)["items"]}
        self.assertEqual(tr_map[t_comb]["scheduled"], 3)
        self.assertEqual(tr_map[t_comb]["actual_weekly_periods"], 3)
        self.assertEqual(tr_map[t_comb]["section_coverage"], 4)
        self.assertEqual(tr_map[t_comb]["combined_periods"], 1)

        # 3. /api/stats
        st_st, _, raw_st = invoke_http("GET", "/api/stats", headers={"Cookie": prin_ck})
        self.assertEqual(st_st, 200, raw_st)
        wl_map = {w["id"]: w for w in json.loads(raw_st)["workloads"]}
        self.assertEqual(wl_map[t_comb]["periods"], 3)
        self.assertEqual(wl_map[t_comb]["actual_weekly_periods"], 3)
        self.assertEqual(wl_map[t_comb]["section_coverage"], 4)
        self.assertEqual(wl_map[t_comb]["combined_periods"], 1)

        # 4. /api/timetable/section/<s1> and /api/timetable/teacher/<t_comb>
        st_sg, _, raw_sg = invoke_http("GET", f"/api/timetable/section/{self.s1_id}", headers={"Cookie": prin_ck})
        self.assertEqual(st_sg, 200, raw_sg)
        sg = json.loads(raw_sg)
        comb_cells = [c for c in sg["cells"] if c["teacher_id"] == t_comb and c["day"] == 1 and c["period"] == 4]
        self.assertEqual(len(comb_cells), 1)
        self.assertTrue(comb_cells[0]["is_combined"])
        self.assertEqual(sg["teacher_daily"][str(t_comb)][1], 1)

        st_tg, _, raw_tg = invoke_http("GET", f"/api/timetable/teacher/{t_comb}", headers={"Cookie": prin_ck})
        self.assertEqual(st_tg, 200, raw_tg)
        tg = json.loads(raw_tg)
        self.assertEqual(tg["actual_weekly_periods"], 3)
        self.assertEqual(tg["section_coverage"], 4)
        self.assertEqual(tg["combined_periods"], 1)

        # 5. Master Excel export succeeds with reconciled teacher workload sheet
        st_ex, _, raw_ex = invoke_http("GET", "/api/export/all", headers={"Cookie": prin_ck})
        self.assertEqual(st_ex, 200)
        self.assertGreater(len(raw_ex), 1000)

    def test_08_stage5_exports_validation_balancing_substitutions_and_analytics(self):
        """Stage 5: Print/Export Governance, Smart Validation, Non-Destructive Balancing, Substitutions Report & Live Analytics."""
        def _pdf_text(pdf_bytes: bytes) -> str:
            parts = []
            for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", pdf_bytes, re.DOTALL):
                try:
                    parts.append(zlib.decompress(m.group(1)).decode("latin-1", errors="ignore"))
                except Exception:
                    parts.append(m.group(1).decode("latin-1", errors="ignore"))
            return "\n".join(parts)

        def _xlsx_text(xlsx_bytes: bytes) -> str:
            with zipfile.ZipFile(BytesIO(xlsx_bytes), "r") as zf:
                return "\n".join(
                    zf.read(n).decode("utf-8", errors="ignore")
                    for n in zf.namelist()
                    if n.endswith(".xml")
                )

        acad_ck = self._login("_ta_acad", "Acad@2026", "academic")
        prin_ck = self._login("_ta_prin", "Prin@2026", "principal")

        # 1. Reset active timetable & prior published versions so Stage 5 start state is deterministic
        with dbm.connect() as conn:
            a1 = conn.execute("SELECT id FROM assignments WHERE section_id=? AND teacher_id=? LIMIT 1", (self.s1_id, self.t1_id)).fetchone()[0]
            a2 = conn.execute("SELECT id FROM assignments WHERE section_id=? AND teacher_id=? LIMIT 1", (self.s2_id, self.t2_id)).fetchone()[0]
            conn.execute("UPDATE assignments SET periods_per_week=5 WHERE id=?", (a1,))
            conn.execute("UPDATE assignments SET periods_per_week=4 WHERE id=?", (a2,))
            conn.execute("DELETE FROM timetable")
            conn.execute("DELETE FROM v2_teacher_unavailability")
            conn.execute("DELETE FROM erp_timetable_substitutions")
            conn.execute("UPDATE v2_versions SET state='ARCHIVED', is_frozen=0 WHERE state IN ('PUBLISHED','APPROVED','SUBMITTED_FOR_APPROVAL','UNDER_PRINCIPAL_REVIEW')")
            conn.execute("INSERT INTO timetable (section_id, day, period, assignment_id, teacher_id) VALUES (?, 0, 1, ?, ?)", (self.s1_id, a1, self.t1_id))
            conn.execute("INSERT INTO timetable (section_id, day, period, assignment_id, teacher_id) VALUES (?, 0, 2, ?, ?)", (self.s1_id, a1, self.t1_id))
            conn.execute("INSERT INTO timetable (section_id, day, period, assignment_id, teacher_id) VALUES (?, 0, 3, ?, ?)", (self.s1_id, a1, self.t1_id))
            conn.execute("INSERT INTO timetable (section_id, day, period, assignment_id, teacher_id) VALUES (?, 0, 4, ?, ?)", (self.s1_id, a1, self.t1_id))
            conn.execute("INSERT INTO timetable (section_id, day, period, assignment_id, teacher_id) VALUES (?, 1, 2, ?, ?)", (self.s1_id, a1, self.t1_id))
            a_s1_t2 = conn.execute("INSERT INTO assignments (section_id, subject_id, teacher_id, periods_per_week) VALUES (?, ?, ?, 1)", (self.s1_id, self.sub2_id, self.t2_id)).lastrowid
            conn.execute("INSERT INTO timetable (section_id, day, period, assignment_id, teacher_id) VALUES (?, 0, 5, ?, ?)", (self.s1_id, a_s1_t2, self.t2_id))
            conn.execute("INSERT INTO timetable (section_id, day, period, assignment_id, teacher_id) VALUES (?, 2, 1, ?, ?)", (self.s2_id, a2, self.t2_id))
            conn.execute("INSERT INTO timetable (section_id, day, period, assignment_id, teacher_id) VALUES (?, 2, 2, ?, ?)", (self.s2_id, a2, self.t2_id))
            conn.execute("INSERT INTO timetable (section_id, day, period, assignment_id, teacher_id) VALUES (?, 2, 3, ?, ?)", (self.s2_id, a2, self.t2_id))
            conn.execute("INSERT INTO timetable (section_id, day, period, assignment_id, teacher_id) VALUES (?, 2, 4, ?, ?)", (self.s2_id, a2, self.t2_id))
            conn.commit()

        st_dr0, _, raw_dr0 = invoke_http(
            "POST",
            "/api/erp/timetable/approvals/draft-revision",
            {"name": "Stage 5 Governance Draft", "from_working": True},
            {"Cookie": acad_ck, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_dr0, 200, raw_dr0)
        v2_id = json.loads(raw_dr0)["version"]["id"]

        # 2. Unapproved export governance check (DRAFT / NOT OFFICIAL)
        st_g0, _, raw_g0 = invoke_http("GET", "/api/export/governance", headers={"Cookie": prin_ck})
        self.assertEqual(st_g0, 200)
        g0 = json.loads(raw_g0)
        self.assertFalse(g0["is_official"])
        self.assertIn("DRAFT / NOT OFFICIAL", g0["watermark_text"])

        st_p0, _, raw_p0 = invoke_http("GET", f"/api/export/pdf/section/{self.s1_id}", headers={"Cookie": prin_ck})
        self.assertEqual(st_p0, 200)
        self.assertIn("DRAFT / NOT OFFICIAL", _pdf_text(raw_p0))

        st_x0, _, raw_x0 = invoke_http("GET", "/api/export/all", headers={"Cookie": prin_ck})
        self.assertEqual(st_x0, 200)
        self.assertIn("DRAFT / NOT OFFICIAL", _xlsx_text(raw_x0))

        # 3. Publish Stage 5 version & confirm OFFICIAL PUBLISHED stamp + Principal identity on PDF & Excel
        st_sub, _, raw_sub = invoke_http(
            "POST",
            f"/api/erp/timetable/approvals/{v2_id}/submit",
            {"force": True, "remarks": "Stage 5 verification submission"},
            {"Cookie": acad_ck, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_sub, 200, raw_sub)
        st_pub, _, raw_pub = invoke_http(
            "POST",
            f"/api/erp/timetable/approvals/{v2_id}/approve-and-publish",
            {"remarks": "Approved Stage 5 Official", "force": True},
            {"Cookie": prin_ck, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_pub, 200, raw_pub)

        st_g1, _, raw_g1 = invoke_http("GET", "/api/export/governance", headers={"Cookie": prin_ck})
        self.assertEqual(st_g1, 200)
        g1 = json.loads(raw_g1)
        self.assertTrue(g1["is_official"])
        self.assertEqual(g1["approved_by"], "_ta_prin")

        st_p1, _, raw_p1 = invoke_http("GET", f"/api/export/pdf/section/{self.s1_id}", headers={"Cookie": prin_ck})
        self.assertEqual(st_p1, 200)
        ptxt1 = _pdf_text(raw_p1)
        self.assertIn("OFFICIAL PUBLISHED", ptxt1)
        self.assertIn("_ta_prin", ptxt1)

        st_pd1, _, raw_pd1 = invoke_http("GET", "/api/export/pdf/day/0", headers={"Cookie": prin_ck})
        self.assertEqual(st_pd1, 200)
        self.assertIn("OFFICIAL PUBLISHED", _pdf_text(raw_pd1))

        st_x1, _, raw_x1 = invoke_http("GET", "/api/export/all", headers={"Cookie": prin_ck})
        self.assertEqual(st_x1, 200)
        xtxt1 = _xlsx_text(raw_x1)
        self.assertIn("OFFICIAL PUBLISHED", xtxt1)
        self.assertIn("_ta_prin", xtxt1)

        # 4. Smart Validation: EXCESS + UNAVAIL + INACTIVE-STAFF + resolution + no false combined warning
        with dbm.connect() as conn:
            conn.execute("INSERT INTO v2_teacher_unavailability (teacher_id, day, period, reason) VALUES (?, 1, 2, 'Medical duty')", (self.t1_id,))
            conn.execute("INSERT INTO timetable (section_id, day, period, assignment_id, teacher_id) VALUES (?, 3, 5, ?, ?)", (self.s1_id, a1, self.t1_id))  # creates 6 scheduled vs 5 required -> EXCESS
            # Create an extra test draft including UNAVAIL + EXCESS + INACTIVE staff + legitimate combined optional
            t_inact = conn.execute("INSERT INTO teachers (name, department) VALUES ('Inactive Doc', 'Arts')").lastrowid
            sub_opt = conn.execute("INSERT INTO subjects (name, code, color, subject_type) VALUES ('Elective Sanskrit S5', 'S5-OPT', '#7c3aed', 'Optional')").lastrowid
            sub_el = conn.execute("INSERT INTO subjects (name, code, color, subject_type) VALUES ('Elective Logic S5', 'S5-LOG', '#ec4899', 'Optional')").lastrowid
            a_opt1 = conn.execute("INSERT INTO assignments (section_id, subject_id, teacher_id, periods_per_week) VALUES (?, ?, ?, 1)", (self.s1_id, sub_opt, self.t2_id)).lastrowid
            a_el1 = conn.execute("INSERT INTO assignments (section_id, subject_id, teacher_id, periods_per_week) VALUES (?, ?, ?, 1)", (self.s1_id, sub_el, t_inact)).lastrowid
            conn.execute("INSERT INTO erp_staff_profiles (teacher_id, employee_code, full_name, service_status) VALUES (?, 'EMP-INACT-S5', 'Inactive Doc', 'RETIRED')", (t_inact,))
            a_opt2 = conn.execute("INSERT INTO assignments (section_id, subject_id, teacher_id, periods_per_week) VALUES (?, ?, ?, 1)", (self.s2_id, sub_opt, self.t2_id)).lastrowid
            # Simultaneous combined optional block for t2 across s1 & s2 on Friday (day=4) P3 + inactive staff on P4 -> NO false conflict!
            conn.execute("INSERT INTO timetable (section_id, day, period, assignment_id, teacher_id) VALUES (?, 4, 3, ?, ?)", (self.s1_id, a_opt1, self.t2_id))
            conn.execute("INSERT INTO timetable (section_id, day, period, assignment_id, teacher_id) VALUES (?, 4, 3, ?, ?)", (self.s2_id, a_opt2, self.t2_id))
            conn.execute("INSERT INTO timetable (section_id, day, period, assignment_id, teacher_id) VALUES (?, 4, 4, ?, ?)", (self.s1_id, a_el1, t_inact))
            conn.commit()

        st_dr_v, _, raw_dr_v = invoke_http(
            "POST",
            "/api/erp/timetable/approvals/draft-revision",
            {"name": "Smart Val Draft", "from_working": True},
            {"Cookie": acad_ck, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_dr_v, 200, raw_dr_v)
        dv_id = json.loads(raw_dr_v)["version"]["id"]
        with dbm.connect() as conn:
            val_rep = ta.validate_version_for_approval(conn, dv_id)
            conn.commit()

        codes = [e["rule_id"] for e in val_rep["rule_violations"]]
        warn_codes = [w["rule_id"] for w in val_rep["warnings"]]
        self.assertIn("UNAVAIL", codes)
        self.assertIn("INACTIVE-STAFF", codes)
        self.assertIn("EXCESS", warn_codes)
        self.assertFalse(any(e.get("day") == 4 and e.get("period") == 3 for e in val_rep["class_section_conflicts"]))
        self.assertFalse(any(e.get("day") == 4 and e.get("period") == 3 for e in val_rep["teacher_conflicts"]))
        self.assertTrue(any(m.get("rule_id") == "COMBINED-OK" and "combined optional" in m["message"].lower() for m in val_rep["info_messages"]))
        self.assertTrue(all("resolution" in e for e in val_rep["rule_violations"]))

        # Clear unavailability/inactive noise & revert active timetable before balancing test
        with dbm.connect() as conn:
            conn.execute("DELETE FROM v2_teacher_unavailability WHERE teacher_id=?", (self.t1_id,))
            conn.execute("DELETE FROM timetable WHERE assignment_id IN (?, ?, ?) OR (day=3 AND period=5 AND section_id=?)", (a_opt1, a_opt2, a_el1, self.s1_id))
            conn.commit()

        # 5. Non-destructive Workload Balancing: READ does not change published version; APPLY creates a new DRAFT only
        st_bal, _, raw_bal = invoke_http("GET", "/api/erp/timetable/balancing-suggestions", headers={"Cookie": acad_ck})
        self.assertEqual(st_bal, 200, raw_bal)
        bal = json.loads(raw_bal)
        self.assertTrue(bal["non_destructive"])
        self.assertGreater(len(bal["suggestions"]), 0)  # t1 has Mon P1..P4 (streak=4)
        self.assertGreaterEqual(bal["before_metrics"]["long_streaks_count"], 1)
        self.assertLess(bal["after_metrics"]["long_streaks_count"], bal["before_metrics"]["long_streaks_count"])

        # Published version cell count before & after applying balancing must remain untouched
        with dbm.connect() as conn:
            pub_cells_before = conn.execute("SELECT day, period, section_id, subject_id, teacher_id FROM v2_cells WHERE version_id=? ORDER BY section_id, day, period", (v2_id,)).fetchall()
            pub_snapshot_before = [tuple(r) for r in pub_cells_before]

        st_ap_bal, _, raw_ap_bal = invoke_http(
            "POST",
            "/api/erp/timetable/balancing-suggestions/apply",
            {"swaps": bal["suggestions"][:1]},
            {"Cookie": acad_ck, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_ap_bal, 200, raw_ap_bal)
        ap_bal = json.loads(raw_ap_bal)
        self.assertIn(ap_bal["version"]["state"], ("DRAFT", "VALIDATED"))
        self.assertNotEqual(ap_bal["version"]["state"], "PUBLISHED")
        self.assertEqual(ap_bal["swaps_applied"], 1)
        self.assertNotEqual(ap_bal["version"]["id"], v2_id)

        with dbm.connect() as conn:
            pub_cells_after = conn.execute("SELECT day, period, section_id, subject_id, teacher_id FROM v2_cells WHERE version_id=? ORDER BY section_id, day, period", (v2_id,)).fetchall()
            self.assertEqual([tuple(r) for r in pub_cells_after], pub_snapshot_before)

        # 6. Daily Substitution Report & Unavailability Enforcement (without touching master timetable)
        # Next Monday date (day_index=0)
        sub_date = "2026-12-21"  # Monday
        with dbm.connect() as conn:
            # Snapshot master timetable before substitution
            master_before = [tuple(r) for r in conn.execute("SELECT section_id, day, period, assignment_id, teacher_id FROM timetable ORDER BY section_id, day, period").fetchall()]
            # Mark t2 unavailable on Monday P1 -> allocating t2 must fail!
            conn.execute("INSERT INTO v2_teacher_unavailability (teacher_id, day, period, reason) VALUES (?, 0, 1, 'Exam Invigilation')", (self.t2_id,))
            conn.commit()

        st_unav, _, raw_unav = invoke_http(
            "POST",
            "/api/erp/timetable/substitutions",
            {"sub_date": sub_date, "period": 1, "section_id": self.s1_id, "original_teacher_id": self.t1_id, "substitute_teacher_id": self.t2_id},
            {"Cookie": acad_ck, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_unav, 400, raw_unav)
        self.assertIn(b"unavailable", raw_unav.lower())

        with dbm.connect() as conn:
            conn.execute("DELETE FROM v2_teacher_unavailability WHERE teacher_id=?", (self.t2_id,))
            conn.commit()

        st_sub_ok, _, raw_sub_ok = invoke_http(
            "POST",
            "/api/erp/timetable/substitutions",
            {"sub_date": sub_date, "period": 1, "section_id": self.s1_id, "original_teacher_id": self.t1_id, "substitute_teacher_id": self.t2_id, "reason": "Casual Leave"},
            {"Cookie": acad_ck, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_sub_ok, 200, raw_sub_ok)

        with dbm.connect() as conn:
            master_after = [tuple(r) for r in conn.execute("SELECT section_id, day, period, assignment_id, teacher_id FROM timetable ORDER BY section_id, day, period").fetchall()]
            self.assertEqual(master_before, master_after)

        st_rep, _, raw_rep = invoke_http("GET", f"/api/erp/timetable/substitutions/report?sub_date={sub_date}", headers={"Cookie": prin_ck})
        self.assertEqual(st_rep, 200, raw_rep)
        rep = json.loads(raw_rep)
        self.assertEqual(rep["approved_count"], 1)
        self.assertTrue(rep["master_timetable_preserved"])

        st_rep_x, _, raw_rep_x = invoke_http("GET", f"/api/erp/timetable/substitutions/report/export?sub_date={sub_date}", headers={"Cookie": prin_ck})
        self.assertEqual(st_rep_x, 200)
        self.assertIn("Casual Leave", _xlsx_text(raw_rep_x))

        # 7. Live SQLite Analytics Dashboard endpoint
        st_an, _, raw_an = invoke_http("GET", "/api/erp/timetable/analytics", headers={"Cookie": prin_ck})
        self.assertEqual(st_an, 200, raw_an)
        an = json.loads(raw_an)
        for key in ("pending_approvals", "published_versions_count", "freeze_status", "teacher_workload", "validation", "recent_changes", "daily_substitutions"):
            self.assertIn(key, an)
        self.assertGreaterEqual(an["published_versions_count"], 1)
        self.assertGreaterEqual(an["daily_substitutions"]["total_approved"], 1)


if __name__ == "__main__":
    unittest.main()
