"""Automated Reconciliation & Gap-Closure Verification Suite (Outcomes 4, 9 & 10)."""
import base64
import email
import gc
import json
import os
import shutil
import subprocess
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
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost", "User-Agent: OutcomeReconcileTest/1.0"]
    for k, v in hdrs.items():
        lines.append(f"{k}: {v}")
    raw_req = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body_bytes

    sock = _InMemorySocket(raw_req)
    app.Handler(sock, ("127.0.0.1", 55088), _DummyServer())
    raw_resp = sock._wfile.getvalue()
    head_part, _, payload = raw_resp.partition(b"\r\n\r\n")
    status_line, _, header_block = head_part.decode("iso-8859-1").partition("\r\n")
    status_code = int(status_line.split(" ")[1])
    parsed_headers = dict(email.message_from_string(header_block).items())
    return status_code, parsed_headers, payload


class ExpectedOutcomesReconciliationSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="out_rec_")
        cls.test_db = os.path.join(cls.tmpdir, "test_reconcile.db")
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
            erp.ensure_auth_security_schema(conn)
            erp.ensure_portals_schema(conn)
            app.ensure_timings_schema(conn)
            app.sync_timings(conn)
            conn.execute("UPDATE erp_documents SET is_deleted=1")

            asg = conn.execute("SELECT teacher_id, section_id, subject_id FROM assignments ORDER BY id LIMIT 1").fetchone()
            cls.tid1, cls.sec1, cls.sub1 = asg["teacher_id"], asg["section_id"], asg["subject_id"]
            sub2_row = conn.execute("SELECT id FROM subjects WHERE id != ? ORDER BY id LIMIT 1", (cls.sub1,)).fetchone()
            cls.sub2 = sub2_row["id"] if sub2_row else cls.sub1

            for uname, pw, role, fname, r_tid in (
                ("_rec_prin", "RecPrin@2026", "principal", "Reconcile Principal", None),
                ("_rec_off", "RecOff@2026", "office", "Reconcile Office", None),
                ("_rec_acad", "RecAcad@2026", "academic", "Reconcile Academic", None),
                ("_rec_tch", "RecTch@2026", "teacher", "Reconcile Teacher", cls.tid1),
                ("_rec_pm", "RecPm@2026!", "pm_poshan", "Reconcile PM", None),
                ("_rec_lib", "RecLib@2026", "librarian", "Reconcile Librarian", None),
                ("_rec_aud", "RecAud@2026", "auditor", "Reconcile Auditor", None),
            ):
                conn.execute(
                    "DELETE FROM users WHERE username=? OR (teacher_id IS NOT NULL AND teacher_id=?)",
                    (uname, r_tid),
                )
                conn.execute(
                    "INSERT INTO users (username, password_hash, role, full_name, teacher_id, active, wing) VALUES (?, ?, ?, ?, ?, 1, 'all')",
                    (uname, dbm.hash_password(pw), role, fname, r_tid),
                )
            conn.commit()

        # Admit 2 test students in sec1 via Office API
        ck_off = cls._login_static("_rec_off", "RecOff@2026", "office")
        off_h = {"Cookie": ck_off, "X-Requested-With": "fetch"}
        cls.stu_ids = []
        cls.enrol_ids = []
        for idx, nm in enumerate(("Reconcile Student A", "Reconcile Student B"), start=1):
            st, _, raw = invoke_http(
                "POST", "/api/erp/students",
                {"full_name": nm, "section_id": cls.sec1, "roll_no": f"8{idx}", "gender": "Female"},
                off_h,
            )
            assert st == 200, raw
            j = json.loads(raw)
            cls.stu_ids.append(j["profile"]["id"])
            cls.enrol_ids.append(j["enrolments"][0]["id"])

    @classmethod
    def tearDownClass(cls):
        dbm.DB_PATH = cls.orig_db_path
        db_health.BACKUP_DIR = cls.orig_bkp_dir
        gc.collect()
        shutil.rmtree(cls.tmpdir, ignore_errors=True)

    @classmethod
    def _login_static(cls, username: str, password: str, role: str) -> str:
        st, hdrs, raw = invoke_http(
            "POST", "/api/login",
            {"username": username, "password": password, "role": role},
            {"X-Requested-With": "fetch"},
        )
        assert st == 200, raw
        return (hdrs.get("Set-Cookie") or "").split(";")[0]

    def _login(self, username: str, password: str, role: str) -> str:
        return self._login_static(username, password, role)

    def test_01_outcome4_office_templates_and_vault_attachments(self):
        ck_off = self._login("_rec_off", "RecOff@2026", "office")
        ck_tch = self._login("_rec_tch", "RecTch@2026", "teacher")
        ck_aud = self._login("_rec_aud", "RecAud@2026", "auditor")
        off_h = {"Cookie": ck_off, "X-Requested-With": "fetch"}

        st_t, _, raw_t = invoke_http("GET", "/api/erp/office/templates", headers={"Cookie": ck_off})
        self.assertEqual(st_t, 200, raw_t)
        tpls = json.loads(raw_t)["items"]
        self.assertGreaterEqual(len(tpls), 6)
        chosen = next(t for t in tpls if t["id"] == "office_order_duty")

        st_r, _, raw_r = invoke_http("POST", "/api/erp/office/records", {
            "record_type": chosen["record_type"],
            "record_date": "2026-12-10",
            "language": chosen["language"],
            "subject": chosen["subject"],
            "counterparty": chosen["counterparty"],
            "body_text": chosen["body_text"],
            "assamese_text": chosen["assamese_text"],
        }, off_h)
        self.assertEqual(st_r, 200, raw_r)
        rec_id = json.loads(raw_r)["record"]["id"]

        # Spoofed HTML disguised as PDF rejected (400); teacher/auditor rejected (403)
        bad_b64 = base64.b64encode(b"<html>bad</html>").decode("ascii")
        self.assertEqual(invoke_http("POST", f"/api/erp/office/records/{rec_id}/attachments", {
            "filename": "fake.pdf", "content_base64": bad_b64,
        }, off_h)[0], 400)
        self.assertEqual(invoke_http("POST", f"/api/erp/office/records/{rec_id}/attachments", {
            "filename": "x.pdf", "content_base64": bad_b64,
        }, {"Cookie": ck_tch, "X-Requested-With": "fetch"})[0], 403)
        self.assertEqual(invoke_http("POST", f"/api/erp/office/records/{rec_id}/attachments", {
            "filename": "x.pdf", "content_base64": bad_b64,
        }, {"Cookie": ck_aud, "X-Requested-With": "fetch"})[0], 403)

        # Valid PDF attachment uploads, increments attachment_count, and downloads with audit log
        pdf_bytes = b"%PDF-1.4\n%Office Attachment\n%%EOF\n"
        st_u, _, raw_u = invoke_http("POST", f"/api/erp/office/records/{rec_id}/attachments", {
            "filename": "duty_order_signed.pdf",
            "content_base64": base64.b64encode(pdf_bytes).decode("ascii"),
        }, off_h)
        self.assertEqual(st_u, 200, raw_u)
        doc_id = json.loads(raw_u)["attachment"]["id"]

        recs = json.loads(invoke_http("GET", "/api/erp/office/records", headers={"Cookie": ck_off})[2])["items"]
        target_rec = next(r for r in recs if r["id"] == rec_id)
        self.assertEqual(target_rec["attachment_count"], 1)

        atts = json.loads(invoke_http("GET", f"/api/erp/office/records/{rec_id}/attachments", headers={"Cookie": ck_aud})[2])["items"]
        self.assertEqual(len(atts), 1)
        self.assertEqual(atts[0]["mime_type"], "application/pdf")

        st_d, hdr_d, raw_d = invoke_http("GET", f"/api/erp/office/attachments/{doc_id}", headers={"Cookie": ck_aud})
        self.assertEqual(st_d, 200)
        self.assertEqual(hdr_d.get("Content-Type"), "application/pdf")
        self.assertEqual(raw_d, pdf_bytes)

        # Cross-module isolation: student doc cannot be downloaded via office endpoint
        st_su, _, raw_su = invoke_http("POST", f"/api/erp/students/{self.stu_ids[0]}/documents", {
            "filename": "stu_doc.pdf", "doc_type": "other", "content_base64": base64.b64encode(pdf_bytes).decode("ascii"),
        }, off_h)
        self.assertEqual(st_su, 200, raw_su)
        stu_doc_id = json.loads(raw_su)["id"]
        self.assertEqual(invoke_http("GET", f"/api/erp/office/attachments/{stu_doc_id}", headers={"Cookie": ck_off})[0], 404)

    def test_02_outcome9_attendance_register_reconciliation(self):
        ck_tch = self._login("_rec_tch", "RecTch@2026", "teacher")
        tch_h = {"Cookie": ck_tch, "X-Requested-With": "fetch"}
        e1, e2 = self.enrol_ids
        days_data = [
            ("2026-11-02", "PRESENT", "ABSENT"),
            ("2026-11-03", "LATE", "ON_LEAVE"),
            ("2026-11-04", "PRESENT", "EXCUSED"),
        ]
        for dt, st1, st2 in days_data:
            st, _, raw = invoke_http("POST", "/api/erp/attendance/students/daily", {
                "section_id": self.sec1,
                "att_date": dt,
                "records": [
                    {"enrolment_id": e1, "status": st1},
                    {"enrolment_id": e2, "status": st2},
                ],
            }, tch_h)
            self.assertEqual(st, 200, raw)

        st_m, _, raw_m = invoke_http(
            "GET", f"/api/erp/attendance/students/monthly?section_id={self.sec1}&month=2026-11",
            headers={"Cookie": ck_tch},
        )
        self.assertEqual(st_m, 200, raw_m)
        rep = json.loads(raw_m)

        with dbm.connect() as conn:
            for eid in (e1, e2):
                rows = conn.execute(
                    "SELECT status FROM erp_student_attendance WHERE enrolment_id=? AND att_date LIKE '2026-11-%'",
                    (eid,),
                ).fetchall()
                raw_statuses = [r["status"] for r in rows]
                exp_present = sum(1 for s in raw_statuses if s in ("PRESENT", "LATE"))
                exp_absent = sum(1 for s in raw_statuses if s == "ABSENT")
                exp_leave = sum(1 for s in raw_statuses if s in ("ON_LEAVE", "EXCUSED"))
                rep_stu = next(s for s in rep["students"] if s["enrolment_id"] == eid)
                self.assertEqual(rep_stu["days_marked"], len(rows))
                self.assertEqual(rep_stu["present_days"], exp_present)
                self.assertEqual(rep_stu["absent_days"], exp_absent)
                self.assertEqual(rep_stu["leave_excused_days"], exp_leave)
                exp_pct = round(exp_present * 100.0 / len(rows), 1)
                self.assertEqual(rep_stu["attendance_pct"], exp_pct)

    def test_03_outcome9_exam_tabulation_and_report_card_reconciliation(self):
        ck_prin = self._login("_rec_prin", "RecPrin@2026", "principal")
        ck_tch = self._login("_rec_tch", "RecTch@2026", "teacher")
        prin_h = {"Cookie": ck_prin, "X-Requested-With": "fetch"}
        e1, e2 = self.enrol_ids

        ex = json.loads(invoke_http("POST", "/api/erp/exams", {"exam_name": "Reconcile Term Exam", "exam_type": "UNIT_TEST"}, prin_h)[2])["exam"]
        ex_id = ex["id"]
        es1 = json.loads(invoke_http("POST", f"/api/erp/exams/{ex_id}/subjects", {
            "section_id": self.sec1, "subject_id": self.sub1, "max_theory": 80, "max_practical": 0, "max_internal": 20, "pass_marks": 30,
        }, prin_h)[2])["exam_subject"]["id"]
        es2 = json.loads(invoke_http("POST", f"/api/erp/exams/{ex_id}/subjects", {
            "section_id": self.sec1, "subject_id": self.sub2, "max_theory": 80, "max_practical": 0, "max_internal": 20, "pass_marks": 30,
        }, prin_h)[2])["exam_subject"]["id"]

        # Student 1 passes both (90 + 75 = 165/200); Student 2 passes sub1 (60) and is ABSENT in sub2 (0 -> FAIL)
        self.assertEqual(invoke_http("POST", f"/api/erp/exams/subjects/{es1}/marks", {
            "records": [
                {"enrolment_id": e1, "theory_marks": 72, "internal_marks": 18, "status": "PRESENT"},
                {"enrolment_id": e2, "theory_marks": 48, "internal_marks": 12, "status": "PRESENT"},
            ],
        }, prin_h)[0], 200)
        self.assertEqual(invoke_http("POST", f"/api/erp/exams/subjects/{es2}/marks", {
            "records": [
                {"enrolment_id": e1, "theory_marks": 60, "internal_marks": 15, "status": "PRESENT"},
                {"enrolment_id": e2, "theory_marks": 0, "internal_marks": 0, "status": "ABSENT"},
            ],
        }, prin_h)[0], 200)

        st_an, _, raw_an = invoke_http("GET", f"/api/erp/exams/{ex_id}/analysis", headers={"Cookie": ck_prin})
        self.assertEqual(st_an, 200, raw_an)
        an = json.loads(raw_an)

        with dbm.connect() as conn:
            for eid in (e1, e2):
                mrows = conn.execute(
                    """SELECT m.total_marks, m.passed, m.status, es.max_total
                       FROM erp_exam_marks m
                       JOIN erp_exam_subjects es ON es.id = m.exam_subject_id
                       WHERE m.exam_id=? AND m.enrolment_id=?""",
                    (ex_id, eid),
                ).fetchall()
                exp_tot = round(sum(float(r["total_marks"]) for r in mrows), 2)
                exp_max = round(sum(float(r["max_total"]) for r in mrows), 2)
                exp_pct = round(exp_tot * 100.0 / exp_max, 2)
                exp_res = "PASS" if all(int(r["passed"]) == 1 and r["status"] == "PRESENT" for r in mrows) else "FAIL"

                tab_row = next(t for t in an["tabulation"] if t["enrolment_id"] == eid)
                self.assertEqual(tab_row["grand_total"], exp_tot)
                self.assertEqual(tab_row["grand_max"], exp_max)
                self.assertEqual(tab_row["percentage"], exp_pct)
                self.assertEqual(tab_row["overall_result"], exp_res)

                rc = json.loads(invoke_http("GET", f"/api/erp/exams/{ex_id}/report-card/{eid}", headers={"Cookie": ck_tch})[2])
                self.assertEqual(rc["summary"]["grand_total"], exp_tot)
                self.assertEqual(rc["summary"]["percentage"], exp_pct)
                self.assertEqual(rc["summary"]["overall_result"], exp_res)

    def test_04_outcome9_finance_pm_poshan_library_gunotsav_reconciliation(self):
        ck_off = self._login("_rec_off", "RecOff@2026", "office")
        ck_pm = self._login("_rec_pm", "RecPm@2026!", "pm_poshan")
        ck_lib = self._login("_rec_lib", "RecLib@2026", "librarian")
        ck_prin = self._login("_rec_prin", "RecPrin@2026", "principal")

        off_h = {"Cookie": ck_off, "X-Requested-With": "fetch"}
        pm_h = {"Cookie": ck_pm, "X-Requested-With": "fetch"}
        lib_h = {"Cookie": ck_lib, "X-Requested-With": "fetch"}
        prin_h = {"Cookie": ck_prin, "X-Requested-With": "fetch"}

        # 1) Finance balance reconciliation: opening 1000 + GRANT_IN 15000 - PAYMENT 4000 (+ REVERSAL +4000) = 16000
        fid = json.loads(invoke_http("POST", "/api/erp/finance/funds", {
            "fund_name": "Reconcile Fund", "fund_code": "REC-F-1", "source_type": "SCHOOL_FUND", "opening_balance": 1000,
        }, off_h)[2])["fund"]["id"]
        invoke_http("POST", "/api/erp/finance/transactions", {
            "fund_id": fid, "txn_type": "GRANT_IN", "ledger_book": "GRANT", "txn_date": "2026-11-05", "amount": 15000, "category": "Grant",
        }, off_h)
        pay_id = json.loads(invoke_http("POST", "/api/erp/finance/transactions", {
            "fund_id": fid, "txn_type": "PAYMENT", "ledger_book": "BANK", "txn_date": "2026-11-06", "amount": 4000, "category": "Supplies",
        }, off_h)[2])["transaction"]["id"]
        invoke_http("POST", f"/api/erp/finance/transactions/{pay_id}/reverse", {"reason": "Entry cancelled"}, off_h)
        fin_ov = json.loads(invoke_http("GET", f"/api/erp/finance/overview?fund_id={fid}", headers={"Cookie": ck_off})[2])
        fin_row = next(f for f in fin_ov["funds"] if f["id"] == fid)
        with dbm.connect() as conn:
            txs = conn.execute("SELECT txn_type, amount FROM erp_finance_transactions WHERE fund_id=?", (fid,)).fetchall()
            inflow = sum(float(t["amount"]) for t in txs if t["txn_type"] in ("GRANT_IN", "RECEIPT", "REVERSAL"))
            outflow = sum(float(t["amount"]) for t in txs if t["txn_type"] == "PAYMENT")
            self.assertEqual(fin_row["closing_balance"], round(1000.0 + inflow - outflow, 2))

        # 2) PM POSHAN stock reconciliation
        invoke_http("POST", "/api/erp/pm-poshan/purchases", {
            "item_name": "Rice", "entry_type": "PURCHASE", "entry_date": "2026-11-01", "quantity": 120.0, "unit_cost": 0,
        }, pm_h)
        invoke_http("POST", "/api/erp/pm-poshan/meals", {
            "meal_date": "2026-11-05", "grade_band": "UPPER_PRIMARY", "enrolled_present": 100, "meals_served": 100,
        }, pm_h)
        pm_dash = json.loads(invoke_http("GET", "/api/erp/pm-poshan/dashboard", headers={"Cookie": ck_pm})[2])
        pm_bals = {b["item_name"]: b["closing_balance"] for b in json.loads(invoke_http("GET", "/api/erp/pm-poshan/balances", headers={"Cookie": ck_pm})[2])["balances"]}
        with dbm.connect() as conn:
            meals_tot = conn.execute("SELECT COALESCE(SUM(meals_served),0) FROM erp_pm_daily_meals").fetchone()[0]
            rice_in = conn.execute("SELECT COALESCE(SUM(qty_in),0) FROM erp_pm_stock_ledger WHERE item_name='Rice'").fetchone()[0]
            rice_out = conn.execute("SELECT COALESCE(SUM(qty_out),0) FROM erp_pm_stock_ledger WHERE item_name='Rice'").fetchone()[0]
            self.assertEqual(pm_dash["summary"]["total_meals"], meals_tot)
            self.assertEqual(pm_bals["Rice"], round(float(rice_in) - float(rice_out), 3))

        # 3) Library stock reconciliation
        bid = json.loads(invoke_http("POST", "/api/erp/library/books", {
            "accession_no": "REC-BK-1", "title": "Reconcile Book", "copies_total": 4,
        }, lib_h)[2])["book"]["id"]
        iss1 = json.loads(invoke_http("POST", "/api/erp/library/issues", {"book_id": bid, "borrower_type": "STUDENT", "borrower_name": "Stu A"}, lib_h)[2])["issue"]["id"]
        invoke_http("POST", "/api/erp/library/issues", {"book_id": bid, "borrower_type": "STUDENT", "borrower_name": "Stu B"}, lib_h)
        invoke_http("POST", f"/api/erp/library/issues/{iss1}/return", {"status": "RETURNED"}, lib_h)
        bk_row = json.loads(invoke_http("GET", "/api/erp/library/books?search=REC-BK-1", headers={"Cookie": ck_lib})[2])["items"][0]
        with dbm.connect() as conn:
            open_cnt = conn.execute("SELECT COUNT(*) FROM erp_library_issues WHERE book_id=? AND status='ISSUED'", (bid,)).fetchone()[0]
            self.assertEqual(bk_row["copies_available"], bk_row["copies_total"] - open_cnt)

        # 4) Gunotsav score reconciliation
        g_items = json.loads(invoke_http("GET", "/api/erp/gunotsav/dashboard", headers={"Cookie": ck_prin})[2])["items"]
        invoke_http("POST", f"/api/erp/gunotsav/items/{g_items[0]['id']}/verify", {"status": "VERIFIED", "score_obtained": 8.5}, prin_h)
        invoke_http("POST", f"/api/erp/gunotsav/items/{g_items[1]['id']}/verify", {"status": "VERIFIED", "score_obtained": 9.0}, prin_h)
        g_dash = json.loads(invoke_http("GET", "/api/erp/gunotsav/dashboard", headers={"Cookie": ck_prin})[2])
        with dbm.connect() as conn:
            raw_sum = conn.execute("SELECT COALESCE(SUM(score_obtained),0) FROM erp_gunotsav_items WHERE cycle_id=?", (g_dash["active_cycle"]["id"],)).fetchone()[0]
            self.assertEqual(g_dash["summary"]["score_obtained"], round(float(raw_sum), 2))

    def test_05_outcome10_demo_sandbox_seeder_refuses_live_db_and_populates_temp_demo(self):
        script_path = os.path.join(ROOT_DIR, "scripts", "seed_demo_sandbox.py")
        live_path = os.path.join(ROOT_DIR, "data", "school.db")

        # Must refuse live DB target cleanly
        proc_bad = subprocess.run(
            [sys.executable, script_path, "--out", live_path, "--force"],
            cwd=ROOT_DIR, capture_output=True, text=True, timeout=30,
        )
        self.assertNotEqual(proc_bad.returncode, 0)

        # Must succeed on isolated temp path
        demo_target = os.path.join(self.tmpdir, "demo_box", "demo_school.db")
        proc_ok = subprocess.run(
            [sys.executable, script_path, "--out", demo_target, "--force"],
            cwd=ROOT_DIR, capture_output=True, text=True, timeout=45,
        )
        self.assertEqual(proc_ok.returncode, 0, proc_ok.stderr)
        res = json.loads(proc_ok.stdout.strip())
        self.assertTrue(res["ok"])
        self.assertEqual(res["integrity_check"], "ok")
        self.assertEqual(res["foreign_key_violations"], 0)
        self.assertTrue(res["production_ready"])
        self.assertEqual(res["roles_seeded"], 10)

    def test_06_outcome2_exempted_subject_excluded_from_grand_max_consistently(self):
        ck_prin = self._login("_rec_prin", "RecPrin@2026", "principal")
        prin_h = {"Cookie": ck_prin, "X-Requested-With": "fetch"}
        e1 = self.enrol_ids[0]

        ex = json.loads(invoke_http("POST", "/api/erp/exams", {"exam_name": "Exempt Check Exam", "exam_type": "UNIT_TEST"}, prin_h)[2])["exam"]
        ex_id = ex["id"]
        es1 = json.loads(invoke_http("POST", f"/api/erp/exams/{ex_id}/subjects", {
            "section_id": self.sec1, "subject_id": self.sub1, "max_theory": 80, "max_practical": 0, "max_internal": 20, "pass_marks": 30,
        }, prin_h)[2])["exam_subject"]["id"]
        es2 = json.loads(invoke_http("POST", f"/api/erp/exams/{ex_id}/subjects", {
            "section_id": self.sec1, "subject_id": self.sub2, "max_theory": 80, "max_practical": 0, "max_internal": 20, "pass_marks": 30,
        }, prin_h)[2])["exam_subject"]["id"]

        self.assertEqual(invoke_http("POST", f"/api/erp/exams/subjects/{es1}/marks", {
            "records": [{"enrolment_id": e1, "theory_marks": 64, "internal_marks": 16, "status": "PRESENT"}],
        }, prin_h)[0], 200)
        self.assertEqual(invoke_http("POST", f"/api/erp/exams/subjects/{es2}/marks", {
            "records": [{"enrolment_id": e1, "theory_marks": 0, "internal_marks": 0, "status": "EXEMPTED"}],
        }, prin_h)[0], 200)

        an = json.loads(invoke_http("GET", f"/api/erp/exams/{ex_id}/analysis", headers={"Cookie": ck_prin})[2])
        tab = next(t for t in an["tabulation"] if t["enrolment_id"] == e1)
        rc = json.loads(invoke_http("GET", f"/api/erp/exams/{ex_id}/report-card/{e1}", headers={"Cookie": ck_prin})[2])

        for summary in (tab, rc["summary"]):
            self.assertEqual(summary["grand_total"], 80.0)
            self.assertEqual(summary["grand_max"], 100.0)
            self.assertEqual(summary["percentage"], 80.0)
            self.assertEqual(summary["overall_result"], "PASS")

    def test_07_outcome4_office_xlsx_export_and_duplicate_ref_no_blocked(self):
        ck_off = self._login("_rec_off", "RecOff@2026", "office")
        ck_tch = self._login("_rec_tch", "RecTch@2026", "teacher")
        off_h = {"Cookie": ck_off, "X-Requested-With": "fetch"}

        st1, _, _ = invoke_http("POST", "/api/erp/office/records", {
            "record_type": "NOTICE", "record_date": "2026-12-11", "ref_no": "FGHS-DUP-REF-1",
            "language": "EN", "subject": "Unique Ref Notice",
        }, off_h)
        self.assertEqual(st1, 200)
        st_dup, _, _ = invoke_http("POST", "/api/erp/office/records", {
            "record_type": "NOTICE", "record_date": "2026-12-11", "ref_no": "FGHS-DUP-REF-1",
            "language": "EN", "subject": "Duplicate Ref Notice",
        }, off_h)
        self.assertEqual(st_dup, 409)

        self.assertEqual(invoke_http("GET", "/api/erp/office/records/export", headers={"Cookie": ck_tch})[0], 403)
        st_x, hdr_x, raw_x = invoke_http("GET", "/api/erp/office/records/export?date_from=2026-12-01&date_to=2026-12-31", headers={"Cookie": ck_off})
        self.assertEqual(st_x, 200)
        self.assertIn("spreadsheetml", hdr_x.get("Content-Type") or "")
        with zipfile.ZipFile(BytesIO(raw_x), "r") as zf:
            self.assertIn("xl/workbook.xml", zf.namelist())

    def test_08_outcome9_date_range_filters_across_finance_pm_office_and_audit(self):
        ck_off = self._login("_rec_off", "RecOff@2026", "office")
        ck_pm = self._login("_rec_pm", "RecPm@2026!", "pm_poshan")
        ck_aud = self._login("_rec_aud", "RecAud@2026", "auditor")
        off_h = {"Cookie": ck_off, "X-Requested-With": "fetch"}
        pm_h = {"Cookie": ck_pm, "X-Requested-With": "fetch"}

        fid = json.loads(invoke_http("POST", "/api/erp/finance/funds", {
            "fund_name": "Date Filter Fund", "fund_code": "DF-2026", "source_type": "SCHOOL_FUND",
        }, off_h)[2])["fund"]["id"]
        invoke_http("POST", "/api/erp/finance/transactions", {
            "fund_id": fid, "txn_type": "GRANT_IN", "txn_date": "2026-09-10", "amount": 5000, "category": "Sept Grant",
        }, off_h)
        invoke_http("POST", "/api/erp/finance/transactions", {
            "fund_id": fid, "txn_type": "PAYMENT", "txn_date": "2026-10-15", "amount": 1200, "category": "Oct Expense",
        }, off_h)
        fin_oct = json.loads(invoke_http("GET", f"/api/erp/finance/overview?fund_id={fid}&date_from=2026-10-01&date_to=2026-10-31", headers={"Cookie": ck_off})[2])
        self.assertEqual(len(fin_oct["transactions"]), 1)
        self.assertEqual(fin_oct["transactions"][0]["txn_date"], "2026-10-15")

        invoke_http("POST", "/api/erp/pm-poshan/meals", {
            "meal_date": "2026-10-05", "grade_band": "UPPER_PRIMARY", "enrolled_present": 100, "meals_served": 100,
        }, pm_h)
        pm_f = json.loads(invoke_http("GET", "/api/erp/pm-poshan/dashboard?date_from=2026-10-01&date_to=2026-10-31", headers={"Cookie": ck_pm})[2])
        self.assertTrue(all("2026-10-01" <= m["meal_date"] <= "2026-10-31" for m in pm_f["meals"]))

        # Invalid or inverted dates rejected cleanly with 400
        for bad_ep, ck in (
            ("/api/erp/finance/overview?date_from=bad-date", ck_off),
            ("/api/erp/pm-poshan/dashboard?date_from=2026-12-10&date_to=2026-12-01", ck_pm),
            ("/api/erp/office/records?date_from=2026-99-99", ck_off),
            ("/api/erp/audit-logs?date_from=invalid", ck_aud),
        ):
            self.assertEqual(invoke_http("GET", bad_ep, headers={"Cookie": ck})[0], 400)

        st_aud, _, raw_aud = invoke_http("GET", "/api/erp/audit-logs?date_from=2020-01-01&date_to=2099-12-31", headers={"Cookie": ck_aud})
        self.assertEqual(st_aud, 200)
        self.assertGreater(json.loads(raw_aud)["total"], 0)

    def test_09_outcome10_documentation_and_presentation_deliverables_exist(self):
        for fn in ("README.md", "USER_GUIDE.md", "DEMO_SCRIPT.md", "DEMO_PRESENTATION.md", "DEPLOYMENT_RUNBOOK.md"):
            fp = os.path.join(ROOT_DIR, fn)
            self.assertTrue(os.path.isfile(fp), f"Missing deliverable {fn}")
            with open(fp, encoding="utf-8") as f:
                txt = f.read()
            self.assertNotIn("Green Valley", txt)
            self.assertIn("Fuleswari", txt)


if __name__ == "__main__":
    unittest.main(verbosity=2)
