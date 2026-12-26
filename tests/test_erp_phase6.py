"""Automated verification suite for Phase 6: Administration (Modules I Finance, J PM POSHAN, K Office/Assets, M Library)."""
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
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost", "User-Agent: Phase6TestAgent/1.0"]
    for k, v in hdrs.items():
        lines.append(f"{k}: {v}")
    raw_req = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body_bytes

    sock = _InMemorySocket(raw_req)
    app.Handler(sock, ("127.0.0.1", 55006), _DummyServer())
    raw_resp = sock._wfile.getvalue()
    head_part, _, payload = raw_resp.partition(b"\r\n\r\n")
    status_line, _, header_block = head_part.decode("iso-8859-1").partition("\r\n")
    status_code = int(status_line.split(" ")[1])
    parsed_headers = dict(email.message_from_string(header_block).items())
    return status_code, parsed_headers, payload


class ErpPhase6AdminOpsSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="erp_p6_")
        cls.test_db = os.path.join(cls.tmpdir, "test_admin_ops.db")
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
            app.ensure_timings_schema(conn)
            app.sync_timings(conn)

            for uname, pw, role, fname in (
                ("_p6_prin", "Prin@2026", "principal", "P6 Principal"),
                ("_p6_off", "Off@2026", "office", "P6 Office Clerk"),
                ("_p6_pm", "Pm@2026", "pm_poshan", "P6 PM POSHAN Operator"),
                ("_p6_lib", "Lib@2026", "librarian", "P6 Librarian"),
                ("_p6_aud", "Audit@2026", "auditor", "P6 Auditor"),
                ("_p6_stu", "Stu@2026", "student", "P6 Student"),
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
        st, hdrs, body = invoke_http(
            "POST", "/api/login",
            {"username": username, "password": password, "role": role},
            {"X-Requested-With": "fetch"},
        )
        self.assertEqual(st, 200, f"Login failed for {username}: {body!r}")
        return (hdrs.get("Set-Cookie") or "").split(";")[0]

    def test_01_migration_008_and_default_pm_norms(self):
        with dbm.connect() as conn:
            mig = conn.execute(
                "SELECT 1 FROM schema_migrations WHERE version='008_erp_administration'"
            ).fetchone()
            self.assertIsNotNone(mig)
            tables = {
                r[0]
                for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            }
            for t in (
                "erp_finance_funds",
                "erp_finance_transactions",
                "erp_pm_norms",
                "erp_pm_daily_meals",
                "erp_pm_stock_ledger",
                "erp_office_records",
                "erp_school_assets",
                "erp_library_books",
                "erp_library_issues",
            ):
                self.assertIn(t, tables)
            norms_cnt = conn.execute("SELECT COUNT(*) FROM erp_pm_norms").fetchone()[0]
            self.assertEqual(norms_cnt, 5)
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])

        cookie = self._login("_p6_prin", "Prin@2026", "principal")
        st, _, raw = invoke_http("GET", "/api/erp/roadmap-status", headers={"Cookie": cookie})
        self.assertEqual(st, 200)
        data = json.loads(raw)
        self.assertGreaterEqual(data["current_phase"], 6)
        p5 = [p for p in data["phases"] if p["phase"] == 5][0]
        p6 = [p for p in data["phases"] if p["phase"] == 6][0]
        self.assertEqual(p5["status"], "DONE")
        self.assertIn(p6["status"], ("ACTIVE", "DONE"))

    def test_02_finance_funds_vouchers_registers_reversal_and_xlsx(self):
        cookie = self._login("_p6_off", "Off@2026", "office")
        hdrs = {"Cookie": cookie, "X-Requested-With": "fetch"}

        st, _, raw = invoke_http("POST", "/api/erp/finance/funds", {
            "fund_name": "Samagra Shiksha Composite Grant",
            "fund_code": "SS-2026-TST",
            "source_type": "SAMAGRA_SHIKSHA",
            "opening_balance": 5000,
            "allocated_budget": 50000,
        }, hdrs)
        self.assertEqual(st, 200, raw)
        fid = json.loads(raw)["fund"]["id"]

        st, _, raw = invoke_http("POST", "/api/erp/finance/transactions", {
            "fund_id": fid,
            "txn_type": "GRANT_IN",
            "ledger_book": "GRANT",
            "txn_date": "2026-08-05",
            "amount": 25000,
            "category": "Annual Composite Grant",
            "party_name": "SSA Sivasagar",
        }, hdrs)
        self.assertEqual(st, 200, raw)

        st, _, raw = invoke_http("POST", "/api/erp/finance/transactions", {
            "fund_id": fid,
            "txn_type": "PAYMENT",
            "ledger_book": "BANK",
            "txn_date": "2026-08-06",
            "amount": 4500,
            "category": "Lab Consumables",
            "party_name": "Brahmaputra Scientific",
        }, hdrs)
        self.assertEqual(st, 200, raw)
        pay_id = json.loads(raw)["transaction"]["id"]

        st, _, raw = invoke_http("GET", f"/api/erp/finance/overview?fund_id={fid}", headers={"Cookie": cookie})
        self.assertEqual(st, 200)
        ov = json.loads(raw)
        fund_row = [f for f in ov["funds"] if f["id"] == fid][0]
        self.assertEqual(fund_row["closing_balance"], 25500.0)

        # Reversal without reason must fail
        st_bad, _, _ = invoke_http("POST", f"/api/erp/finance/transactions/{pay_id}/reverse", {"reason": "   "}, hdrs)
        self.assertEqual(st_bad, 400)

        # Audited reversal restores fund balance without deleting original row
        st, _, raw = invoke_http(
            "POST",
            f"/api/erp/finance/transactions/{pay_id}/reverse",
            {"reason": "Duplicate bill entered twice"},
            hdrs,
        )
        self.assertEqual(st, 200, raw)
        rev_res = json.loads(raw)
        self.assertEqual(rev_res["reversal_voucher"]["txn_type"], "REVERSAL")

        st, _, raw = invoke_http("GET", f"/api/erp/finance/overview?fund_id={fid}", headers={"Cookie": cookie})
        ov2 = json.loads(raw)
        fund_row2 = [f for f in ov2["funds"] if f["id"] == fid][0]
        self.assertEqual(fund_row2["closing_balance"], 30000.0)
        orig_in_reg = [t for t in ov2["transactions"] if t["id"] == pay_id][0]
        self.assertEqual(orig_in_reg["status"], "REVERSED")

        with dbm.connect() as conn:
            aud = conn.execute(
                "SELECT reason FROM erp_audit_logs WHERE entity_type='finance_reversal' AND entity_id=?",
                (str(pay_id),),
            ).fetchone()
            self.assertIsNotNone(aud)
            self.assertIn("Duplicate bill", aud["reason"])

        st, hdr_x, raw_x = invoke_http("GET", "/api/erp/finance/export", headers={"Cookie": cookie})
        self.assertEqual(st, 200)
        self.assertIn("spreadsheetml", hdr_x.get("Content-Type", ""))
        zf = zipfile.ZipFile(BytesIO(raw_x))
        self.assertIn("xl/workbook.xml", zf.namelist())

    def test_03_erp009_pm_poshan_purchase_meal_consumption_and_stock_balance(self):
        cookie = self._login("_p6_pm", "Pm@2026", "pm_poshan")
        hdrs = {"Cookie": cookie, "X-Requested-With": "fetch"}

        for item_name, qty, cost in (("Rice", 100.0, 0.0), ("Dal / Pulses", 25.0, 120.0), ("Edible Oil", 10.0, 160.0)):
            st, _, raw = invoke_http("POST", "/api/erp/pm-poshan/purchases", {
                "item_name": item_name,
                "entry_type": "PURCHASE",
                "entry_date": "2026-08-01",
                "quantity": qty,
                "unit_cost": cost,
                "vendor_or_ref": "FCI / SMDC Supply",
            }, hdrs)
            self.assertEqual(st, 200, raw)

        # Log 200 meals under Upper Primary norms (150g rice, 30g dal, 7.5g oil) -> 30kg, 6kg, 1.5kg
        st, _, raw = invoke_http("POST", "/api/erp/pm-poshan/meals", {
            "meal_date": "2026-08-10",
            "grade_band": "UPPER_PRIMARY",
            "enrolled_present": 205,
            "meals_served": 200,
            "menu_items": "Rice, Masoor Dal, Seasonal Sabzi",
            "veg_cost": 450,
        }, hdrs)
        self.assertEqual(st, 200, raw)
        meal = json.loads(raw)["meal"]
        self.assertEqual(meal["rice_consumed_kg"], 30.0)
        self.assertEqual(meal["dal_consumed_kg"], 6.0)
        self.assertEqual(meal["oil_consumed_kg"], 1.5)

        st, _, raw = invoke_http("GET", "/api/erp/pm-poshan/balances", headers={"Cookie": cookie})
        self.assertEqual(st, 200)
        bals = {b["item_name"]: b["closing_balance"] for b in json.loads(raw)["balances"]}
        self.assertEqual(bals["Rice"], 70.0)
        self.assertEqual(bals["Dal / Pulses"], 19.0)
        self.assertEqual(bals["Edible Oil"], 8.5)

        # Updating same date must re-compute cleanly instead of double deducting
        st, _, raw = invoke_http("POST", "/api/erp/pm-poshan/meals", {
            "meal_date": "2026-08-10",
            "grade_band": "UPPER_PRIMARY",
            "enrolled_present": 102,
            "meals_served": 100,
        }, hdrs)
        self.assertEqual(st, 200, raw)
        st, _, raw = invoke_http("GET", "/api/erp/pm-poshan/balances", headers={"Cookie": cookie})
        bals2 = {b["item_name"]: b["closing_balance"] for b in json.loads(raw)["balances"]}
        self.assertEqual(bals2["Rice"], 85.0)

        st, hdr_x, raw_x = invoke_http("GET", "/api/erp/pm-poshan/export", headers={"Cookie": cookie})
        self.assertEqual(st, 200)
        zf = zipfile.ZipFile(BytesIO(raw_x))
        self.assertIn("xl/workbook.xml", zf.namelist())

    def test_04_office_inward_outward_smdc_assets_and_pdf(self):
        cookie = self._login("_p6_off", "Off@2026", "office")
        hdrs = {"Cookie": cookie, "X-Requested-With": "fetch"}

        st, _, raw = invoke_http("POST", "/api/erp/office/records", {
            "record_type": "SMDC_MINUTE",
            "record_date": "2026-08-12",
            "language": "BILINGUAL",
            "subject": "SMDC Annual Grant Utilization Review",
            "counterparty": "SMDC Committee, Sivasagar",
            "body_text": "Resolved to approve library rack & smart board maintenance.",
            "assamese_text": "বিদ্যালয় পৰিচালনা আৰু উন্নয়ন সমিতিৰ বাৰ্ষিক সভাৰ সিদ্ধান্ত।",
        }, hdrs)
        self.assertEqual(st, 200, raw)
        rid = json.loads(raw)["record"]["id"]

        st, _, raw = invoke_http("PUT", f"/api/erp/office/records/{rid}/status", {"resolution_status": "APPROVED"}, hdrs)
        self.assertEqual(st, 200, raw)
        self.assertEqual(json.loads(raw)["record"]["resolution_status"], "APPROVED")

        st, hdr_p, raw_p = invoke_http("GET", f"/api/erp/office/records/{rid}/pdf", headers={"Cookie": cookie})
        self.assertEqual(st, 200)
        self.assertEqual(hdr_p.get("Content-Type"), "application/pdf")
        self.assertTrue(raw_p.startswith(b"%PDF-1.4"))

        st, _, raw = invoke_http("POST", "/api/erp/office/assets", {
            "asset_code": "AST-ICT-01",
            "asset_name": "Interactive Smart Panel",
            "category": "ICT_LAB",
            "location": "Smart Classroom 1",
            "quantity": 2,
            "condition_status": "NEEDS_REPAIR",
            "maintenance_notes": "HDMI port calibration scheduled",
        }, hdrs)
        self.assertEqual(st, 200, raw)
        self.assertEqual(json.loads(raw)["asset"]["condition_status"], "NEEDS_REPAIR")

    def test_05_library_catalogue_issue_return_lost_and_xlsx(self):
        cookie = self._login("_p6_lib", "Lib@2026", "librarian")
        hdrs = {"Cookie": cookie, "X-Requested-With": "fetch"}

        st, _, raw = invoke_http("POST", "/api/erp/library/books", {
            "accession_no": "ACC-TST-01",
            "title": "Burhi Aair Sadhu",
            "author": "Lakshminath Bezbaroa",
            "category": "Assamese Literature",
            "language": "AS",
            "shelf_location": "Rack-A2",
            "copies_total": 2,
            "price": 180,
        }, hdrs)
        self.assertEqual(st, 200, raw)
        bid = json.loads(raw)["book"]["id"]

        st, _, raw = invoke_http("POST", "/api/erp/library/issues", {
            "book_id": bid,
            "borrower_type": "STUDENT",
            "borrower_name": "Ananya Baruah",
            "borrower_ref": "FGHS-2026-0001",
        }, hdrs)
        self.assertEqual(st, 200, raw)
        iss1 = json.loads(raw)["issue"]["id"]

        st, _, raw = invoke_http("POST", "/api/erp/library/issues", {
            "book_id": bid,
            "borrower_type": "TEACHER",
            "borrower_name": "Sunita Gogoi",
            "borrower_ref": "SG",
        }, hdrs)
        self.assertEqual(st, 200, raw)
        iss2 = json.loads(raw)["issue"]["id"]

        # 3rd copy issue must fail cleanly
        st_full, _, _ = invoke_http("POST", "/api/erp/library/issues", {
            "book_id": bid,
            "borrower_type": "STAFF",
            "borrower_name": "Office Helper",
        }, hdrs)
        self.assertEqual(st_full, 400)

        # Return 1st copy -> available becomes 1
        st, _, raw = invoke_http("POST", f"/api/erp/library/issues/{iss1}/return", {"status": "RETURNED"}, hdrs)
        self.assertEqual(st, 200, raw)

        # Mark 2nd copy LOST with fine -> available stays 1
        st, _, raw = invoke_http("POST", f"/api/erp/library/issues/{iss2}/return", {"status": "LOST", "fine_amount": 180}, hdrs)
        self.assertEqual(st, 200, raw)
        self.assertEqual(json.loads(raw)["issue"]["status"], "LOST")

        st, _, raw = invoke_http("GET", "/api/erp/library/books?search=ACC-TST-01", headers={"Cookie": cookie})
        self.assertEqual(st, 200)
        self.assertEqual(json.loads(raw)["items"][0]["copies_available"], 1)

        st, hdr_x, raw_x = invoke_http("GET", "/api/erp/library/export", headers={"Cookie": cookie})
        self.assertEqual(st, 200)
        zf = zipfile.ZipFile(BytesIO(raw_x))
        self.assertIn("xl/workbook.xml", zf.namelist())

    def test_06_role_isolation_pm_poshan_librarian_and_auditor(self):
        pm_cookie = self._login("_p6_pm", "Pm@2026", "pm_poshan")
        lib_cookie = self._login("_p6_lib", "Lib@2026", "librarian")
        aud_cookie = self._login("_p6_aud", "Audit@2026", "auditor")
        stu_cookie = self._login("_p6_stu", "Stu@2026", "student")

        # PM POSHAN isolated from Finance, Office, Library
        for ep in ("/api/erp/finance/overview", "/api/erp/office/records", "/api/erp/library/issues"):
            st, _, _ = invoke_http("GET", ep, headers={"Cookie": pm_cookie})
            self.assertEqual(st, 403, f"pm_poshan should be 403 on {ep}")

        # Librarian isolated from Finance, Office, PM POSHAN
        for ep in ("/api/erp/finance/overview", "/api/erp/office/records", "/api/erp/pm-poshan/dashboard"):
            st, _, _ = invoke_http("GET", ep, headers={"Cookie": lib_cookie})
            self.assertEqual(st, 403, f"librarian should be 403 on {ep}")

        # Auditor has read-only access on all 4 modules, 403 on writes
        for ep in ("/api/erp/finance/overview", "/api/erp/pm-poshan/dashboard", "/api/erp/office/records", "/api/erp/library/books", "/api/erp/library/issues"):
            st, _, _ = invoke_http("GET", ep, headers={"Cookie": aud_cookie})
            self.assertEqual(st, 200, f"auditor should read {ep}")
        for ep, payload in (
            ("/api/erp/finance/funds", {"fund_name": "Blocked"}),
            ("/api/erp/pm-poshan/meals", {"meals_served": 10}),
            ("/api/erp/office/records", {"subject": "Blocked"}),
            ("/api/erp/library/books", {"title": "Blocked"}),
        ):
            st, _, _ = invoke_http("POST", ep, payload, {"Cookie": aud_cookie, "X-Requested-With": "fetch"})
            self.assertEqual(st, 403, f"auditor must be 403 on POST {ep}")

        # Student can browse library catalogue only
        st, _, _ = invoke_http("GET", "/api/erp/library/books", headers={"Cookie": stu_cookie})
        self.assertEqual(st, 200)
        st, _, _ = invoke_http("GET", "/api/erp/library/issues", headers={"Cookie": stu_cookie})
        self.assertEqual(st, 403)

    def test_07_static_csp_and_ui_wiring(self):
        st, _, html_raw = invoke_http("GET", "/")
        self.assertEqual(st, 200)
        html_txt = html_raw.decode("utf-8")
        self.assertIn("/js/erp_admin_ops.js", html_txt)

        st_js, _, js_raw = invoke_http("GET", "/js/erp_admin_ops.js")
        self.assertEqual(st_js, 200)
        js_txt = js_raw.decode("utf-8")
        for fn in ("renderErpFinancePage", "renderErpPmPoshanPage", "renderErpOfficePage", "renderErpLibraryPage"):
            self.assertIn(fn, js_txt)
        for bad in ("onclick=", "onload=", "onerror=", "eval("):
            self.assertNotIn(bad, js_txt)

    def test_08_pm_poshan_complete_menus_attendance_lists_issue_bills_funds_and_reports(self):
        import base64
        pm_cookie = self._login("_p6_pm", "Pm@2026", "pm_poshan")
        aud_cookie = self._login("_p6_aud", "Audit@2026", "auditor")
        hdrs = {"Cookie": pm_cookie, "X-Requested-With": "fetch"}

        # 1. Approved weekly menus pre-seeded + custom save
        st, _, raw = invoke_http("GET", "/api/erp/pm-poshan/menus", headers={"Cookie": pm_cookie})
        self.assertEqual(st, 200)
        menus = json.loads(raw)["items"]
        self.assertGreaterEqual(len(menus), 6)
        st, _, raw = invoke_http("POST", "/api/erp/pm-poshan/menus", {
            "day_of_week": "SATURDAY",
            "menu_code": "SAT-SPECIAL",
            "menu_name": "Saturday Special Khichuri",
            "menu_items": "Khichuri, Papad, Boiled Egg",
            "grade_band": "UPPER_PRIMARY",
            "calories_kcal": 760,
            "protein_g": 24,
        }, hdrs)
        self.assertEqual(st, 200, raw)
        menu_id = json.loads(raw)["menu"]["id"]

        # 2. Eligible attendance lookup + norm requirement calculator
        st, _, raw = invoke_http("GET", "/api/erp/pm-poshan/eligible-attendance?meal_date=2026-08-15&grade_band=UPPER_PRIMARY", headers={"Cookie": pm_cookie})
        self.assertEqual(st, 200, raw)
        elig = json.loads(raw)
        self.assertIn("suggested_eligible_present", elig)

        st, _, raw = invoke_http("POST", "/api/erp/pm-poshan/calculate", {
            "meals_served": 200,
            "meal_days": 5,
            "grade_band": "UPPER_PRIMARY",
        }, hdrs)
        self.assertEqual(st, 200, raw)
        calc_items = {it["item_name"]: it for it in json.loads(raw)["items"]}
        self.assertEqual(calc_items["Rice"]["required_qty"], 150.0)
        self.assertEqual(calc_items["Dal / Pulses"]["required_qty"], 30.0)

        # 3. Purchase with vendor & bill details + upload supporting bill to private SHA-256 vault
        st, _, raw = invoke_http("POST", "/api/erp/pm-poshan/purchases", {
            "item_name": "Rice",
            "entry_type": "PURCHASE",
            "entry_date": "2026-08-12",
            "quantity": 60.0,
            "unit_cost": 40.0,
            "vendor_name": "FCI Depot Sivasagar",
            "bill_no": "FCI-INV-88",
            "bill_date": "2026-08-12",
        }, hdrs)
        self.assertEqual(st, 200, raw)
        ledger_id = json.loads(raw)["entry"]["id"]

        sample_pdf = base64.b64encode(b"%PDF-1.4\n1 0 obj <<>> endobj\ntrailer <<>>\n%%EOF\n").decode("ascii")
        st, _, raw = invoke_http("POST", f"/api/erp/pm-poshan/ledger/{ledger_id}/bills", {
            "filename": "fci_bill.pdf",
            "content_base64": f"data:application/pdf;base64,{sample_pdf}",
        }, hdrs)
        self.assertEqual(st, 200, raw)
        bill_id = json.loads(raw)["bill"]["id"]

        st, _, raw = invoke_http("GET", f"/api/erp/pm-poshan/ledger/{ledger_id}/bills", headers={"Cookie": pm_cookie})
        self.assertEqual(st, 200)
        self.assertEqual(len(json.loads(raw)["items"]), 1)

        st, hdr_b, raw_b = invoke_http("GET", f"/api/erp/pm-poshan/bills/{bill_id}", headers={"Cookie": pm_cookie})
        self.assertEqual(st, 200)
        self.assertTrue(raw_b.startswith(b"%PDF-1.4"))

        # 4. Stock ISSUE entry updates closing balance cleanly
        st, _, raw = invoke_http("POST", "/api/erp/pm-poshan/issues", {
            "item_name": "Rice",
            "entry_date": "2026-08-13",
            "quantity": 10.0,
            "issued_to": "MDM Kitchen Batch A",
        }, hdrs)
        self.assertEqual(st, 200, raw)
        self.assertEqual(json.loads(raw)["entry"]["entry_type"], "ISSUE")

        # 5. Log meal linked to approved menu + attendance verified
        st, _, raw = invoke_http("POST", "/api/erp/pm-poshan/meals", {
            "meal_date": "2026-08-15",
            "menu_id": menu_id,
            "grade_band": "UPPER_PRIMARY",
            "enrolled_present": 105,
            "meals_served": 100,
            "veg_cost": 320,
            "other_cost": 80,
            "attendance_verified": 1,
        }, hdrs)
        self.assertEqual(st, 200, raw)
        meal = json.loads(raw)["meal"]
        self.assertEqual(meal["menu_items"], "Khichuri, Papad, Boiled Egg")
        self.assertEqual(meal["attendance_verified"], 1)

        # 6. Market purchase list: generate -> verify -> receive item into stock
        st, _, raw = invoke_http("POST", "/api/erp/pm-poshan/purchase-lists", {
            "title": "Mid-August Market List",
            "list_date": "2026-08-16",
            "meal_days_planned": 5,
            "expected_students": 200,
            "grade_band": "UPPER_PRIMARY",
            "include_all_items": True,
        }, hdrs)
        self.assertEqual(st, 200, raw)
        plist = json.loads(raw)["purchase_list"]
        self.assertEqual(plist["status"], "DRAFT")
        first_item_id = plist["items"][0]["id"]

        st, _, raw = invoke_http("POST", f"/api/erp/pm-poshan/purchase-lists/{plist['id']}/verify", {}, hdrs)
        self.assertEqual(st, 200, raw)
        self.assertEqual(json.loads(raw)["purchase_list"]["status"], "VERIFIED")

        st, _, raw = invoke_http("POST", f"/api/erp/pm-poshan/purchase-lists/items/{first_item_id}/receive", {
            "quantity": 25.0,
            "unit_cost": 110.0,
            "vendor_name": "Sivasagar Agro",
            "bill_no": "AGRO-09",
        }, hdrs)
        self.assertEqual(st, 200, raw)
        self.assertEqual(json.loads(raw)["item"]["status"], "PURCHASED")

        # 7. PM POSHAN Fund Grant & Expenditure ledger
        st, _, raw = invoke_http("POST", "/api/erp/pm-poshan/funds", {
            "entry_date": "2026-08-05",
            "entry_direction": "IN",
            "fund_head": "GRANT_RECEIVED",
            "amount": 15000.0,
            "voucher_no": "PM-GR-01",
            "party_vendor": "Samagra Shiksha",
        }, hdrs)
        self.assertEqual(st, 200, raw)
        st, _, raw = invoke_http("POST", "/api/erp/pm-poshan/funds", {
            "entry_date": "2026-08-15",
            "entry_direction": "OUT",
            "fund_head": "CCH_HONORARIUM",
            "amount": 3000.0,
            "voucher_no": "PM-CCH-01",
            "party_vendor": "Cook-Cum-Helpers",
        }, hdrs)
        self.assertEqual(st, 200, raw)
        st, _, raw = invoke_http("GET", "/api/erp/pm-poshan/funds", headers={"Cookie": pm_cookie})
        self.assertEqual(st, 200)
        fsum = json.loads(raw)
        self.assertEqual(fsum["closing_fund_balance"], 12000.0)

        # 8. Monthly report JSON + 6-sheet XLSX + Monthly PDF Return + Auditor read-only check
        st, _, raw = invoke_http("GET", "/api/erp/pm-poshan/monthly-report?month=2026-08", headers={"Cookie": pm_cookie})
        self.assertEqual(st, 200, raw)
        mrep = json.loads(raw)
        self.assertGreaterEqual(mrep["selected_summary"]["meal_days"], 1)

        st, _, raw_x = invoke_http("GET", "/api/erp/pm-poshan/export?month=2026-08", headers={"Cookie": pm_cookie})
        self.assertEqual(st, 200)
        zf = zipfile.ZipFile(BytesIO(raw_x))
        wb_xml = zf.read("xl/workbook.xml").decode("utf-8")
        for sheet_name in ("Daily Meals", "Stock Balances", "Ingredient Norms", "Stock Ledger &amp; Bills", "Monthly Summary", "Fund &amp; Expenditure"):
            self.assertTrue(sheet_name in wb_xml or sheet_name.replace("&amp;", "&") in wb_xml, f"Missing sheet {sheet_name}")

        st, hdr_p, raw_p = invoke_http("GET", "/api/erp/pm-poshan/report/pdf?month=2026-08", headers={"Cookie": pm_cookie})
        self.assertEqual(st, 200)
        self.assertEqual(hdr_p.get("Content-Type"), "application/pdf")
        self.assertTrue(raw_p.startswith(b"%PDF-1.4"))

        # Auditor can view PDF/monthly report & verify read-only, blocked from creating bills/lists
        st, _, _ = invoke_http("GET", "/api/erp/pm-poshan/report/pdf?month=2026-08", headers={"Cookie": aud_cookie})
        self.assertEqual(st, 200)
        st, _, _ = invoke_http("POST", "/api/erp/pm-poshan/purchase-lists", {"title": "Blocked"}, {"Cookie": aud_cookie, "X-Requested-With": "fetch"})
        self.assertEqual(st, 403)


if __name__ == "__main__":
    unittest.main()
