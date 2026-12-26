"""Automated verification suite for Phase 7: Gunotsav & School Communication (Modules L & N)."""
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
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost", "User-Agent: Phase7TestAgent/1.0"]
    for k, v in hdrs.items():
        lines.append(f"{k}: {v}")
    raw_req = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body_bytes

    sock = _InMemorySocket(raw_req)
    app.Handler(sock, ("127.0.0.1", 55007), _DummyServer())
    raw_resp = sock._wfile.getvalue()
    head_part, _, payload = raw_resp.partition(b"\r\n\r\n")
    status_line, _, header_block = head_part.decode("iso-8859-1").partition("\r\n")
    status_code = int(status_line.split(" ")[1])
    parsed_headers = dict(email.message_from_string(header_block).items())
    return status_code, parsed_headers, payload


class ErpPhase7GunotsavCommSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="erp_p7_")
        cls.test_db = os.path.join(cls.tmpdir, "test_gunotsav_comm.db")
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
            erp.ensure_gunotsav_comm_schema(conn)
            app.ensure_timings_schema(conn)
            app.sync_timings(conn)

            asg = conn.execute("SELECT teacher_id, section_id FROM assignments ORDER BY id LIMIT 1").fetchone()
            cls.tid1 = asg["teacher_id"]
            cls.sec1 = asg["section_id"]
            other = conn.execute(
                """SELECT DISTINCT teacher_id FROM assignments
                   WHERE teacher_id != ?
                     AND teacher_id NOT IN (SELECT teacher_id FROM assignments WHERE section_id=?)
                   LIMIT 1""",
                (cls.tid1, cls.sec1),
            ).fetchone()
            cls.tid2 = other["teacher_id"] if other else None

            # Ensure an active student enrolled in sec1 for SECTION audience check
            stu_row = conn.execute(
                """SELECT sp.student_uid, e.section_id
                   FROM erp_student_profiles sp
                   JOIN erp_student_enrolments e ON e.student_id = sp.id
                   WHERE e.section_id=? AND e.enrolment_status='ACTIVE' LIMIT 1""",
                (cls.sec1,),
            ).fetchone()
            if stu_row:
                cls.stu_uid = stu_row["student_uid"]
            else:
                sec_info = conn.execute("SELECT class_id FROM sections WHERE id=?", (cls.sec1,)).fetchone()
                sess_id = conn.execute("SELECT id FROM academic_sessions WHERE is_active=1 LIMIT 1").fetchone()[0]
                cls.stu_uid = "FGHS-P7-STU-001"
                cur = conn.execute(
                    "INSERT OR IGNORE INTO erp_student_profiles (student_uid, full_name, status) VALUES (?, 'P7 Section Student', 'ACTIVE')",
                    (cls.stu_uid,),
                )
                sp_id = cur.lastrowid or conn.execute("SELECT id FROM erp_student_profiles WHERE student_uid=?", (cls.stu_uid,)).fetchone()[0]
                conn.execute(
                    """INSERT OR IGNORE INTO erp_student_enrolments
                       (student_id, session_id, class_id, section_id, roll_no, enrolment_status)
                       VALUES (?,?,?,?,'99','ACTIVE')""",
                    (sp_id, sess_id, sec_info["class_id"], cls.sec1),
                )

            users_to_seed = [
                ("_p7_prin", "Prin@2026", "principal", "P7 Principal", None),
                ("_p7_aud", "Audit@2026", "auditor", "P7 Auditor", None),
                ("_p7_par", "Par@2026", "parent", "P7 Parent", None),
                ("_p7_tch1", "Tch1@2026", "teacher", "P7 Teacher 1", cls.tid1),
                (cls.stu_uid, "Stu@2026", "student", "P7 Student", None),
            ]
            if cls.tid2:
                users_to_seed.append(("_p7_tch2", "Tch2@2026", "teacher", "P7 Teacher 2", cls.tid2))

            for uname, pw, role, fname, tid in users_to_seed:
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

    def test_01_migration_009_and_default_gunotsav_cycle_seeded(self):
        with dbm.connect() as conn:
            mig = conn.execute("SELECT 1 FROM schema_migrations WHERE version='009_erp_gunotsav_comm'").fetchone()
            self.assertIsNotNone(mig)
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            for t in (
                "erp_gunotsav_cycles",
                "erp_gunotsav_items",
                "erp_announcements",
                "erp_announcement_reads",
                "erp_comm_dispatch_log",
            ):
                self.assertIn(t, tables)
            cyc_cnt = conn.execute("SELECT COUNT(*) FROM erp_gunotsav_cycles").fetchone()[0]
            item_cnt = conn.execute("SELECT COUNT(*) FROM erp_gunotsav_items").fetchone()[0]
            self.assertGreaterEqual(cyc_cnt, 1)
            self.assertGreaterEqual(item_cnt, 12)
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])

        cookie = self._login("_p7_prin", "Prin@2026", "principal")
        st, _, raw = invoke_http("GET", "/api/erp/roadmap-status", headers={"Cookie": cookie})
        self.assertEqual(st, 200)
        data = json.loads(raw)
        self.assertGreaterEqual(data["current_phase"], 7)
        p6 = [p for p in data["phases"] if p["phase"] == 6][0]
        p7 = [p for p in data["phases"] if p["phase"] == 7][0]
        self.assertEqual(p6["status"], "DONE")
        self.assertIn(p7["status"], ("ACTIVE", "DONE"))

    def test_02_gunotsav_checklist_workflow_verification_vault_and_exports(self):
        tch_cookie = self._login("_p7_tch1", "Tch1@2026", "teacher")
        prin_cookie = self._login("_p7_prin", "Prin@2026", "principal")

        st, _, raw = invoke_http("GET", "/api/erp/gunotsav/dashboard", headers={"Cookie": tch_cookie})
        self.assertEqual(st, 200)
        dash = json.loads(raw)
        item0 = dash["items"][0]

        # Teacher can update prep status to READY_FOR_VERIFY
        st, _, raw = invoke_http("POST", "/api/erp/gunotsav/items", {
            "id": item0["id"],
            "domain": item0["domain"],
            "title": item0["title"],
            "status": "READY_FOR_VERIFY",
            "evidence_notes": "All registers signed and indexed.",
        }, {"Cookie": tch_cookie, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200, raw)
        self.assertEqual(json.loads(raw)["item"]["status"], "READY_FOR_VERIFY")

        # Teacher cannot self-verify directly
        st_forbidden, _, _ = invoke_http("POST", "/api/erp/gunotsav/items", {
            "id": item0["id"],
            "domain": item0["domain"],
            "title": item0["title"],
            "status": "VERIFIED",
        }, {"Cookie": tch_cookie, "X-Requested-With": "fetch"})
        self.assertEqual(st_forbidden, 403)

        # Upload PDF evidence to private vault
        sample_pdf = b"%PDF-1.4\n1 0 obj <<>> endobj\ntrailer <<>>\n%%EOF\n"
        st, _, raw = invoke_http("POST", f"/api/erp/gunotsav/items/{item0['id']}/documents", {
            "filename": "gunotsav_register_scan.pdf",
            "mime_type": "application/pdf",
            "content_base64": base64.b64encode(sample_pdf).decode("ascii"),
        }, {"Cookie": tch_cookie, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200, raw)
        doc_id = json.loads(raw)["document"]["id"]

        # Principal verifies & scores the item
        st, _, raw = invoke_http("POST", f"/api/erp/gunotsav/items/{item0['id']}/verify", {
            "status": "VERIFIED",
            "score_obtained": 9.5,
            "evidence_notes": "Verified by Principal.",
        }, {"Cookie": prin_cookie, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200, raw)
        self.assertEqual(json.loads(raw)["item"]["status"], "VERIFIED")

        # Download evidence from vault & XLSX/PDF reports
        st, hdr_d, raw_d = invoke_http("GET", f"/api/erp/gunotsav/documents/{doc_id}", headers={"Cookie": tch_cookie})
        self.assertEqual(st, 200)
        self.assertEqual(raw_d, sample_pdf)
        self.assertEqual(hdr_d.get("Content-Type"), "application/pdf")

        st, hdr_x, raw_x = invoke_http("GET", "/api/erp/gunotsav/export-xlsx", headers={"Cookie": prin_cookie})
        self.assertEqual(st, 200)
        self.assertIn("spreadsheetml", hdr_x.get("Content-Type", ""))
        self.assertIn("xl/workbook.xml", zipfile.ZipFile(BytesIO(raw_x)).namelist())

        st, hdr_p, raw_p = invoke_http("GET", "/api/erp/gunotsav/export-pdf", headers={"Cookie": prin_cookie})
        self.assertEqual(st, 200)
        self.assertEqual(hdr_p.get("Content-Type"), "application/pdf")
        self.assertTrue(raw_p.startswith(b"%PDF-1.4"))

    def test_03_comm_announcements_audience_filtering_and_bilingual(self):
        prin_cookie = self._login("_p7_prin", "Prin@2026", "principal")
        tch1_cookie = self._login("_p7_tch1", "Tch1@2026", "teacher")
        stu_cookie = self._login(self.stu_uid, "Stu@2026", "student")
        par_cookie = self._login("_p7_par", "Par@2026", "parent")

        # Create TEACHERS draft -> invisible until published
        st, _, raw = invoke_http("POST", "/api/erp/comm/announcements", {
            "category": "TEACHER_CIRCULAR",
            "audience": "TEACHERS",
            "publish_status": "DRAFT",
            "title": "Staff Meeting Agenda",
            "body_text": "All faculty assemble at 2:30 PM.",
        }, {"Cookie": prin_cookie, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200, raw)
        tch_ann_id = json.loads(raw)["announcement"]["id"]

        st, _, raw = invoke_http("GET", "/api/erp/comm/announcements", headers={"Cookie": tch1_cookie})
        self.assertNotIn(tch_ann_id, [a["id"] for a in json.loads(raw)["items"]])

        # Publish -> visible to Teacher, hidden from Student
        st, _, _ = invoke_http("POST", f"/api/erp/comm/announcements/{tch_ann_id}/publish", {}, {"Cookie": prin_cookie, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200)

        st, _, raw = invoke_http("GET", "/api/erp/comm/announcements", headers={"Cookie": tch1_cookie})
        self.assertIn(tch_ann_id, [a["id"] for a in json.loads(raw)["items"]])
        st, _, raw = invoke_http("GET", "/api/erp/comm/announcements", headers={"Cookie": stu_cookie})
        self.assertNotIn(tch_ann_id, [a["id"] for a in json.loads(raw)["items"]])

        # Create bilingual SECTION announcement
        st, _, raw = invoke_http("POST", "/api/erp/comm/announcements", {
            "category": "EXAM_NOTICE",
            "audience": "SECTION",
            "target_section_id": self.sec1,
            "language": "BILINGUAL",
            "priority": "IMPORTANT",
            "publish_status": "PUBLISHED",
            "event_date": "2026-09-15",
            "title": "Section Science Practical Schedule",
            "title_as": "বিজ্ঞান ব্যৱহাৰিক পৰীক্ষাৰ সময়সূচী",
            "body_text": "Bring lab notebooks.",
            "body_as": "পৰীক্ষাগাৰৰ বহী লগত আনিব।",
        }, {"Cookie": prin_cookie, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200, raw)
        sec_ann_id = json.loads(raw)["announcement"]["id"]

        # Assigned teacher & enrolled student see it; unrelated teacher & parent do not
        st, _, raw = invoke_http("GET", "/api/erp/comm/announcements", headers={"Cookie": tch1_cookie})
        self.assertIn(sec_ann_id, [a["id"] for a in json.loads(raw)["items"]])
        st, _, raw = invoke_http("GET", "/api/erp/comm/announcements", headers={"Cookie": stu_cookie})
        self.assertIn(sec_ann_id, [a["id"] for a in json.loads(raw)["items"]])
        st, _, raw = invoke_http("GET", "/api/erp/comm/announcements", headers={"Cookie": par_cookie})
        self.assertNotIn(sec_ann_id, [a["id"] for a in json.loads(raw)["items"]])
        if self.tid2:
            tch2_cookie = self._login("_p7_tch2", "Tch2@2026", "teacher")
            st, _, raw = invoke_http("GET", "/api/erp/comm/announcements", headers={"Cookie": tch2_cookie})
            self.assertNotIn(sec_ann_id, [a["id"] for a in json.loads(raw)["items"]])

    def test_04_comm_read_acknowledgement_and_ack_report(self):
        prin_cookie = self._login("_p7_prin", "Prin@2026", "principal")
        tch1_cookie = self._login("_p7_tch1", "Tch1@2026", "teacher")
        stu_cookie = self._login(self.stu_uid, "Stu@2026", "student")

        st, _, raw = invoke_http("POST", "/api/erp/comm/announcements", {
            "category": "TEACHER_CIRCULAR",
            "audience": "TEACHERS",
            "publish_status": "PUBLISHED",
            "title": "Board Invigilation Duty List",
        }, {"Cookie": prin_cookie, "X-Requested-With": "fetch"})
        ann_id = json.loads(raw)["announcement"]["id"]

        # Student cannot acknowledge a TEACHERS-only circular
        st_bad, _, _ = invoke_http("POST", f"/api/erp/comm/announcements/{ann_id}/ack", {}, {"Cookie": stu_cookie, "X-Requested-With": "fetch"})
        self.assertEqual(st_bad, 403)

        # Teacher acknowledges cleanly
        st, _, raw = invoke_http("POST", f"/api/erp/comm/announcements/{ann_id}/ack", {"acknowledge": True}, {"Cookie": tch1_cookie, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200, raw)
        self.assertTrue(json.loads(raw)["receipt"]["acknowledged_at"])

        # Principal inspects receipts
        st, _, raw = invoke_http("GET", f"/api/erp/comm/announcements/{ann_id}/acks", headers={"Cookie": prin_cookie})
        self.assertEqual(st, 200, raw)
        rpt = json.loads(raw)
        self.assertEqual(rpt["ack_count"], 1)
        self.assertEqual(rpt["reads"][0]["username"], "_p7_tch1")

    def test_05_comm_attachments_and_privacy_controlled_dispatch(self):
        prin_cookie = self._login("_p7_prin", "Prin@2026", "principal")
        tch1_cookie = self._login("_p7_tch1", "Tch1@2026", "teacher")
        stu_cookie = self._login(self.stu_uid, "Stu@2026", "student")

        st, _, raw = invoke_http("POST", "/api/erp/comm/announcements", {
            "category": "TEACHER_CIRCULAR",
            "audience": "TEACHERS",
            "publish_status": "PUBLISHED",
            "title": "Evaluation Guidelines PDF",
        }, {"Cookie": prin_cookie, "X-Requested-With": "fetch"})
        ann_id = json.loads(raw)["announcement"]["id"]

        txt_bytes = b"Confidential Teachers Circular Body"
        st, _, raw = invoke_http("POST", f"/api/erp/comm/announcements/{ann_id}/attachments", {
            "filename": "circular.txt",
            "mime_type": "text/plain",
            "content_base64": base64.b64encode(txt_bytes).decode("ascii"),
        }, {"Cookie": prin_cookie, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200, raw)
        doc_id = json.loads(raw)["attachment"]["id"]

        # Permitted teacher downloads attachment; unauthorized student gets 403
        st, _, raw_dl = invoke_http("GET", f"/api/erp/comm/attachments/{doc_id}", headers={"Cookie": tch1_cookie})
        self.assertEqual(st, 200)
        self.assertEqual(raw_dl, txt_bytes)

        st_forb, _, _ = invoke_http("GET", f"/api/erp/comm/attachments/{doc_id}", headers={"Cookie": stu_cookie})
        self.assertEqual(st_forb, 403)

        # Privacy confirmation mandatory before dispatch; teacher forbidden
        st_tch, _, _ = invoke_http("POST", f"/api/erp/comm/announcements/{ann_id}/dispatch", {
            "channel": "SMS",
            "privacy_confirmed": True,
        }, {"Cookie": tch1_cookie, "X-Requested-With": "fetch"})
        self.assertEqual(st_tch, 403)

        st_nopriv, _, _ = invoke_http("POST", f"/api/erp/comm/announcements/{ann_id}/dispatch", {
            "channel": "SMS",
            "privacy_confirmed": False,
        }, {"Cookie": prin_cookie, "X-Requested-With": "fetch"})
        self.assertEqual(st_nopriv, 400)

        st, _, raw = invoke_http("POST", f"/api/erp/comm/announcements/{ann_id}/dispatch", {
            "channel": "WHATSAPP",
            "privacy_confirmed": True,
        }, {"Cookie": prin_cookie, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200, raw)
        disp = json.loads(raw)["dispatch"]
        self.assertEqual(disp["privacy_redacted"], 1)
        self.assertEqual(disp["status"], "SIMULATED")

    def test_06_unified_academic_calendar_and_auditor_readonly(self):
        prin_cookie = self._login("_p7_prin", "Prin@2026", "principal")
        aud_cookie = self._login("_p7_aud", "Audit@2026", "auditor")

        invoke_http("POST", "/api/erp/comm/announcements", {
            "category": "EVENT_REMINDER",
            "audience": "ALL",
            "publish_status": "PUBLISHED",
            "event_date": "2026-10-05",
            "title": "Annual Science Exhibition",
        }, {"Cookie": prin_cookie, "X-Requested-With": "fetch"})

        st, _, raw = invoke_http("GET", "/api/erp/comm/calendar", headers={"Cookie": aud_cookie})
        self.assertEqual(st, 200)
        events = json.loads(raw)["events"]
        self.assertTrue(any(e["source"] == "COMMUNICATION" and e["title"] == "Annual Science Exhibition" for e in events))

        # Auditor read-only verification
        st, _, _ = invoke_http("GET", "/api/erp/gunotsav/dashboard", headers={"Cookie": aud_cookie})
        self.assertEqual(st, 200)
        for ep, body in (
            ("/api/erp/gunotsav/items", {"title": "Blocked"}),
            ("/api/erp/comm/announcements", {"title": "Blocked"}),
        ):
            st, _, _ = invoke_http("POST", ep, body, {"Cookie": aud_cookie, "X-Requested-With": "fetch"})
            self.assertEqual(st, 403)

    def test_07_static_csp_and_ui_wiring(self):
        st, _, html_raw = invoke_http("GET", "/")
        self.assertEqual(st, 200)
        self.assertIn("/js/erp_gunotsav_comm.js", html_raw.decode("utf-8"))

        st_js, _, js_raw = invoke_http("GET", "/js/erp_gunotsav_comm.js")
        self.assertEqual(st_js, 200)
        js_txt = js_raw.decode("utf-8")
        for fn in ("renderErpGunotsavPage", "renderErpCommunicationPage"):
            self.assertIn(fn, js_txt)
        for bad in ("onclick=", "onload=", "onerror=", "eval("):
            self.assertNotIn(bad, js_txt)


if __name__ == "__main__":
    unittest.main()
