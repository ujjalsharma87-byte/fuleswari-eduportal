"""Automated E2E test suite for Class XI & ASSEB Result Preparation inside Examination module."""
import base64
import email
import gc
import io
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
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost", "User-Agent: AssebSuiteAgent/1.0"]
    for k, v in hdrs.items():
        lines.append(f"{k}: {v}")
    raw_req = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body_bytes

    sock = _InMemorySocket(raw_req)
    app.Handler(sock, ("127.0.0.1", 55111), _DummyServer())
    raw_resp = sock._wfile.getvalue()
    head_part, _, payload = raw_resp.partition(b"\r\n\r\n")
    status_line, _, header_block = head_part.decode("iso-8859-1").partition("\r\n")
    status_code = int(status_line.split(" ")[1])
    parsed_headers = dict(email.message_from_string(header_block).items())
    return status_code, parsed_headers, payload


class AssebClassXISuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="erp_asseb_")
        cls.test_db = os.path.join(cls.tmpdir, "test_asseb.db")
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
            erp.ensure_pm_poshan_v2_schema(conn)
            erp.ensure_hs_results_schema(conn)
            app.ensure_timings_schema(conn)
            app.sync_timings(conn)

            for uname, pw, role, fname in (
                ("_as_prin", "Prin@2026", "principal", "AS Principal"),
                ("_as_off", "Off@2026", "office", "AS Exam Clerk"),
                ("_as_tch", "Tch@2026", "teacher", "AS Teacher"),
                ("_as_aud", "Aud@2026", "auditor", "AS Auditor"),
            ):
                conn.execute("DELETE FROM users WHERE username=?", (uname,))
                conn.execute(
                    "INSERT INTO users (username, password_hash, role, full_name, teacher_id, active, wing) VALUES (?, ?, ?, ?, NULL, 1, 'all')",
                    (uname, dbm.hash_password(pw), role, fname),
                )
            conn.commit()

    @classmethod
    def tearDownClass(cls):
        dbm.DB_PATH = cls.orig_db_path
        db_health.BACKUP_DIR = cls.orig_bkp_dir
        gc.collect()
        shutil.rmtree(cls.tmpdir, ignore_errors=True)

    def _login(self, username: str, password: str, role: str) -> str:
        st, hdrs, body = invoke_http("POST", "/api/login", {"username": username, "password": password, "role": role}, {"X-Requested-With": "fetch"})
        self.assertEqual(st, 200, f"Login failed for {username}: {body.decode('utf-8', 'ignore')}")
        return hdrs.get("Set-Cookie", "").split(";")[0]

    def _req(self, cookie: str, method: str, path: str, body: dict | None = None):
        st, rh, raw = invoke_http(method, path, body, {"Cookie": cookie, "X-Requested-With": "fetch"})
        parsed = None
        if raw and (rh.get("Content-Type", "").startswith("application/json") or raw.startswith(b"{")):
            try:
                parsed = json.loads(raw.decode("utf-8"))
            except Exception:
                parsed = None
        return st, rh, raw, parsed

    def test_01_streams_rules_and_csv_student_import(self):
        c_off = self._login("_as_off", "Off@2026", "office")
        st, _, _, ov = self._req(c_off, "GET", "/api/erp/asseb/overview?class_code=XI-SCI")
        self.assertEqual(st, 200)
        codes = {c["class_code"] for c in ov["classes"]}
        self.assertTrue({"XI-ARTS", "XI-SCI", "XI-COM", "IX"}.issubset(codes))

        # Student .xlsx template download
        st_t, _, raw_t, _ = self._req(c_off, "GET", "/api/erp/asseb/students/template?class_code=XI-SCI")
        self.assertEqual(st_t, 200)
        self.assertTrue(raw_t.startswith(b"PK"))

        # Import Class XI Science students via CSV
        csv_txt = (
            "Admission No.,Roll No.,Student Name,Section,Elective Subject\n"
            "ADM-XI-01,1,Ananya Kalita,A,Biology\n"
            "ADM-XI-02,2,Rimjhim Das,A,Mathematics\n"
            "ADM-XI-03,3,Prerna Hazarika,A,Biology\n"
        )
        b64 = base64.b64encode(csv_txt.encode("utf-8")).decode("ascii")
        st_i, _, _, imp = self._req(c_off, "POST", "/api/erp/asseb/students/import", {
            "class_code": "XI-SCI", "filename": "xi_sci.csv", "content_base64": b64,
        })
        self.assertEqual(st_i, 200)
        self.assertEqual(imp["imported"], 3)

    def test_02_practical_and_weighted_promotion_marks_and_exports(self):
        c_tch = self._login("_as_tch", "Tch@2026", "teacher")
        c_prin = self._login("_as_prin", "Prin@2026", "principal")

        st, _, _, ov = self._req(c_tch, "GET", "/api/erp/asseb/overview?class_code=XI-SCI")
        studs = {s["roll_no"]: s["id"] for s in ov["students"]}
        subs = [s["key"] for s in ov["active_class"]["subjects"]]

        # Roll 1: Passes every Theory & Practical comfortably -> PROMOTED 1st Div
        # Roll 2: Passes Theory cleanly, FAILS Physics Practical (5 < 9) -> COMPARTMENT
        # Roll 3: WITHHELD cell -> WITHHELD
        for ec in ("ut1", "ut2"):
            entries = []
            for rno, score in ((1, 42), (2, 35), (3, 30)):
                for sk in subs:
                    entries.append({
                        "student_id": studs[rno], "subject_key": sk, "ut_mark": score,
                        "att_status": "WITHHELD" if (rno == 3 and sk == "phys") else "PRESENT",
                    })
            st_s, _, _, _ = self._req(c_tch, "POST", "/api/erp/asseb/marks/batch", {"class_code": "XI-SCI", "exam_code": ec, "entries": entries})
            self.assertEqual(st_s, 200)

        for ec in ("hy", "annual"):
            entries = []
            for rno in (1, 2, 3):
                for s in ov["active_class"]["subjects"]:
                    sk = s["key"]
                    ia_max = s.get("iaMax", 20)
                    mcq = 30
                    desc = 30
                    ia = 5 if (rno == 2 and sk == "phys" and ec == "annual") else min(ia_max, 25 if ia_max == 30 else 16)
                    entries.append({
                        "student_id": studs[rno], "subject_key": sk,
                        "mcq_mark": mcq, "desc_mark": desc, "ia_mark": ia,
                        "att_status": "PRESENT",
                    })
            st_s, _, _, _ = self._req(c_tch, "POST", "/api/erp/asseb/marks/batch", {"class_code": "XI-SCI", "exam_code": ec, "entries": entries})
            self.assertEqual(st_s, 200)

        # Edit Roll 1 Annual English to check audit history log
        st_ed, _, _, _ = self._req(c_tch, "POST", "/api/erp/asseb/marks/batch", {
            "class_code": "XI-SCI", "exam_code": "annual", "reason": "Re-totaling correction",
            "entries": [{"student_id": studs[1], "subject_key": "eng", "mcq_mark": 35, "desc_mark": 35, "ia_mark": 18, "att_status": "PRESENT"}],
        })
        self.assertEqual(st_ed, 200)

        st, _, _, ov2 = self._req(c_tch, "GET", "/api/erp/asseb/overview?class_code=XI-SCI")
        by_roll = {s["roll_no"]: s["evaluation"] for s in ov2["students"]}
        self.assertEqual(by_roll[1]["status"], "PROMOTED")
        self.assertEqual(by_roll[1]["division"], "1st Div")
        self.assertEqual(by_roll[2]["status"], "COMPARTMENT")
        self.assertEqual(by_roll[3]["status"], "WITHHELD")

        # Audit trail contains modification
        st_a, _, _, aud = self._req(c_tch, "GET", "/api/erp/asseb/marks/audit")
        self.assertEqual(st_a, 200)
        self.assertGreaterEqual(len(aud["items"]), 1)

        # Marks Template .xlsx + Master 7-sheet .xlsx + Tabulation PDF + SERC Marksheet PDF
        for ep, sig in (
            ("/api/erp/asseb/marks/template?class_code=XI-SCI&exam_code=annual&section_code=A", b"PK"),
            ("/api/erp/asseb/export/workbook?class_code=XI-SCI", b"PK"),
            ("/api/erp/asseb/export/tabulation-pdf?class_code=XI-SCI", b"%PDF"),
            (f"/api/erp/asseb/marksheet/{studs[1]}/pdf", b"%PDF"),
        ):
            stp, _, rawp, _ = self._req(c_tch, "GET", ep)
            self.assertEqual(stp, 200, f"Endpoint {ep} failed")
            self.assertTrue(rawp.startswith(sig), f"Bad magic bytes on {ep}")

        # Result lock & Principal publish
        st_forb, _, _, _ = self._req(c_tch, "POST", "/api/erp/asseb/cycle/workflow", {"class_code": "XI-SCI", "action": "APPROVE"})
        self.assertEqual(st_forb, 403)
        st_app, _, _, cyc = self._req(c_prin, "POST", "/api/erp/asseb/cycle/workflow", {"class_code": "XI-SCI", "action": "APPROVE", "checklist": [True] * 20})
        self.assertEqual(st_app, 200)
        self.assertEqual(cyc["cycle"]["results_locked"], 1)

        # Teacher blocked from modifying marks after Principal Lock
        st_lk, _, _, _ = self._req(c_tch, "POST", "/api/erp/asseb/marks/batch", {
            "class_code": "XI-SCI", "exam_code": "ut1",
            "entries": [{"student_id": studs[1], "subject_key": "eng", "ut_mark": 48}],
        })
        self.assertEqual(st_lk, 403)

    def test_03_auditor_readonly_and_csp_clean(self):
        c_aud = self._login("_as_aud", "Aud@2026", "auditor")
        st_r, _, _, _ = self._req(c_aud, "GET", "/api/erp/asseb/overview?class_code=XI-ARTS")
        self.assertEqual(st_r, 200)
        st_w, _, _, _ = self._req(c_aud, "POST", "/api/erp/asseb/students", {"class_code": "XI-ARTS", "roll_no": 99, "student_name": "Blocked"})
        self.assertEqual(st_w, 403)

        with dbm.connect() as conn:
            rep = erp.get_deployment_readiness_report(conn)
            self.assertEqual(len(rep["csp_audit"]["violations"]), 0, rep["csp_audit"])


if __name__ == "__main__":
    unittest.main()
