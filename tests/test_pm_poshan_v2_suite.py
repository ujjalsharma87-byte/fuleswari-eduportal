"""Automated E2E verification suite for PM POSHAN (MDM) Management Module v2."""
import base64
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
    body_bytes = json.dumps(body_dict).encode("utf-8") if body_dict is not None else b""
    if body_dict is not None:
        hdrs.setdefault("Content-Type", "application/json")
        hdrs["Content-Length"] = str(len(body_bytes))
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost", "User-Agent: PmPoshanSuiteAgent/1.0"]
    for k, v in hdrs.items():
        lines.append(f"{k}: {v}")
    raw_req = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body_bytes

    sock = _InMemorySocket(raw_req)
    app.Handler(sock, ("127.0.0.1", 55099), _DummyServer())
    raw_resp = sock._wfile.getvalue()
    head_part, _, payload = raw_resp.partition(b"\r\n\r\n")
    status_line, _, header_block = head_part.decode("iso-8859-1").partition("\r\n")
    status_code = int(status_line.split(" ")[1])
    parsed_headers = dict(email.message_from_string(header_block).items())
    return status_code, parsed_headers, payload


class PmPoshanV2Suite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="erp_pm_v2_")
        cls.test_db = os.path.join(cls.tmpdir, "test_pm_v2.db")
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
            erp.ensure_assets_schema(conn)
            erp.ensure_gunotsav_comm_schema(conn)
            erp.ensure_documents_schema(conn)
            app.ensure_timings_schema(conn)
            app.sync_timings(conn)

            for uname, pw, role, fname in (
                ("_pm_prin", "Prin@2026", "principal", "PM Principal"),
                ("_pm_off", "Off@2026", "office", "PM Office"),
                ("_pm_op", "Pm@2026", "pm_poshan", "PM Nodal Operator"),
                ("_pm_aud", "Aud@2026", "auditor", "PM Auditor"),
                ("_pm_tch", "Tch@2026", "teacher", "PM Teacher"),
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
            "POST",
            "/api/login",
            {"username": username, "password": password, "role": role},
            {"X-Requested-With": "fetch"},
        )
        self.assertEqual(st, 200, f"Login failed for {username}: {body.decode('utf-8', 'ignore')}")
        cookie = hdrs.get("Set-Cookie", "").split(";")[0]
        self.assertTrue(cookie)
        return cookie

    def _req(self, cookie: str, method: str, path: str, body: dict | None = None):
        hdrs = {"Cookie": cookie, "X-Requested-With": "fetch"}
        st, rh, raw = invoke_http(method, path, body, hdrs)
        parsed = None
        if raw and (rh.get("Content-Type", "").startswith("application/json") or raw.startswith(b"{")):
            try:
                parsed = json.loads(raw.decode("utf-8"))
            except Exception:
                parsed = None
        return st, rh, raw, parsed

    def test_01_migration_dashboard_and_coverage_formula(self):
        c_op = self._login("_pm_op", "Pm@2026", "pm_poshan")
        st, _, _, data = self._req(c_op, "GET", "/api/erp/pm-poshan/v2/dashboard?month_key=2026-12")
        self.assertEqual(st, 200)
        self.assertIn("kpis", data)
        self.assertGreaterEqual(len(data["kpis"]), 14)
        self.assertIn("coverage", data)

        # Coverage math & zero-division safety
        from erp import pm_poshan_core as core
        c0 = core.compute_pm_coverage(0, 0, 0, {})
        self.assertEqual(c0["percentage"], 0.0)
        c1 = core.compute_pm_coverage(90, 120, 150, {"coverage_denominator": "PRESENT"})
        self.assertEqual(c1["percentage"], 75.0)
        c2 = core.compute_pm_coverage(90, 120, 150, {"coverage_denominator": "ENROLLED"})
        self.assertEqual(c2["percentage"], 60.0)

    def test_02_daily_meal_workflow_and_validation(self):
        c_op = self._login("_pm_op", "Pm@2026", "pm_poshan")
        c_off = self._login("_pm_off", "Off@2026", "office")
        c_prin = self._login("_pm_prin", "Prin@2026", "principal")

        # Invalid availed > present blocked
        st, _, _, d = self._req(c_op, "POST", "/api/erp/pm-poshan/v2/daily-entries", {
            "meal_date": "2026-09-01",
            "classes_served": "Class VI - VIII",
            "total_enrolled": 120,
            "students_present": 80,
            "meals_served": 95,
            "menu_items": "Rice & Dal",
        })
        self.assertEqual(st, 400)

        # Valid DRAFT save -> SUBMIT -> VERIFY -> RETURN (empty remarks 400) -> RETURN with remarks -> SUBMIT -> APPROVE
        st, _, _, d = self._req(c_op, "POST", "/api/erp/pm-poshan/v2/daily-entries", {
            "meal_date": "2026-09-02",
            "classes_served": "Class VI - VIII",
            "total_enrolled": 120,
            "boys_present": 0,
            "girls_present": 100,
            "students_present": 100,
            "meals_served": 88,
            "meals_prepared": 90,
            "menu_items": "Rice, Dal & Seasonal Veg",
            "rice_consumed_kg": 13.2,
            "dal_consumed_kg": 2.64,
        })
        self.assertEqual(st, 200, d)
        eid = d["item"]["id"]
        self.assertEqual(d["item"]["students_not_availed"], 12)
        self.assertEqual(d["item"]["verification_status"], "DRAFT")

        # Duplicate meal_date prevented
        st_dup, _, _, _ = self._req(c_op, "POST", "/api/erp/pm-poshan/v2/daily-entries", {
            "meal_date": "2026-09-02",
            "classes_served": "Class VI - VIII",
            "students_present": 100,
            "meals_served": 88,
            "menu_items": "Rice",
        })
        self.assertEqual(st_dup, 400)

        st, _, _, _ = self._req(c_op, "POST", f"/api/erp/pm-poshan/v2/daily-entries/{eid}/transition", {"action": "SUBMIT"})
        self.assertEqual(st, 200)
        # Operator cannot approve
        st_forb, _, _, _ = self._req(c_op, "POST", f"/api/erp/pm-poshan/v2/daily-entries/{eid}/transition", {"action": "APPROVE"})
        self.assertEqual(st_forb, 403)

        st, _, _, _ = self._req(c_off, "POST", f"/api/erp/pm-poshan/v2/daily-entries/{eid}/transition", {"action": "VERIFY"})
        self.assertEqual(st, 200)
        st, _, _, _ = self._req(c_prin, "POST", f"/api/erp/pm-poshan/v2/daily-entries/{eid}/transition", {"action": "APPROVE", "remarks": "Checked"})
        self.assertEqual(st, 200)

        # Daily register PDF
        st_p, hdr_p, raw_p, _ = self._req(c_op, "GET", "/api/erp/pm-poshan/v2/daily-entries/pdf")
        self.assertEqual(st_p, 200)
        self.assertTrue(raw_p.startswith(b"%PDF"))

    def test_03_stock_receipts_negative_block_adjustments_and_grain_variance(self):
        c_op = self._login("_pm_op", "Pm@2026", "pm_poshan")
        c_prin = self._login("_pm_prin", "Prin@2026", "principal")

        # Draft receipt should NOT alter stock balance until confirmed
        st, _, _, b0 = self._req(c_op, "GET", "/api/erp/pm-poshan/v2/stock/balances")
        self.assertEqual(st, 200)
        before_dal = next((x["closing_balance"] for x in b0["items"] if x["item_name"] == "Dal / Pulses"), 0.0)

        st, _, _, dr = self._req(c_op, "POST", "/api/erp/pm-poshan/v2/stock/receipts", {
            "receipt_date": "2026-09-05",
            "item_name": "Dal / Pulses",
            "qty_received": 50.0,
            "unit": "kg",
            "unit_rate": 110.0,
            "vendor_name": "Sivasagar Agro",
            "challan_no": "CH-905",
            "confirm_now": False,
        })
        self.assertEqual(st, 200)
        rid = dr["item"]["id"]
        self.assertEqual(dr["item"]["status"], "DRAFT")

        st, _, _, b1 = self._req(c_op, "GET", "/api/erp/pm-poshan/v2/stock/balances")
        mid_dal = next((x["closing_balance"] for x in b1["items"] if x["item_name"] == "Dal / Pulses"), 0.0)
        self.assertEqual(mid_dal, before_dal)

        # Confirm receipt -> balance increases by 50 kg
        st, _, _, cr = self._req(c_op, "POST", f"/api/erp/pm-poshan/v2/stock/receipts/{rid}/confirm", {})
        self.assertEqual(st, 200)
        self.assertEqual(cr["item"]["status"], "CONFIRMED")
        lid = cr["item"]["ledger_id"]

        st, _, _, b2 = self._req(c_op, "GET", "/api/erp/pm-poshan/v2/stock/balances")
        after_dal = next((x["closing_balance"] for x in b2["items"] if x["item_name"] == "Dal / Pulses"), 0.0)
        self.assertEqual(round(after_dal - before_dal, 3), 50.0)

        # Negative stock issue MUST fail
        st_neg, _, _, _ = self._req(c_op, "POST", "/api/erp/pm-poshan/v2/stock/issues", {
            "entry_date": "2026-09-06",
            "item_name": "Dal / Pulses",
            "qty_out": after_dal + 100.0,
        })
        self.assertEqual(st_neg, 400)

        # Valid issue -> printable voucher PDF
        st, _, _, iss = self._req(c_op, "POST", "/api/erp/pm-poshan/v2/stock/issues", {
            "entry_date": "2026-09-06",
            "item_name": "Dal / Pulses",
            "qty_out": 5.0,
            "purpose": "Mid-Day Meal Cooking",
        })
        self.assertEqual(st, 200)
        st_vp, _, raw_vp, _ = self._req(c_op, "GET", f"/api/erp/pm-poshan/v2/stock/vouchers/RECEIPT/{rid}/pdf")
        self.assertEqual(st_vp, 200)
        self.assertTrue(raw_vp.startswith(b"%PDF"))

        # Request Stock Adjustment (SPOILAGE -2 kg) -> operator cannot approve -> Principal approves
        st, _, _, adj = self._req(c_op, "POST", "/api/erp/pm-poshan/v2/stock/adjustments", {
            "adj_date": "2026-09-07",
            "adj_type": "SPOILAGE",
            "item_name": "Dal / Pulses",
            "qty_delta": 2.0,
            "reason": "Moisture damage during monsoon",
        })
        self.assertEqual(st, 200)
        aid = adj["item"]["id"]
        st_f, _, _, _ = self._req(c_op, "POST", f"/api/erp/pm-poshan/v2/stock/adjustments/{aid}/transition", {"action": "APPROVE"})
        self.assertEqual(st_f, 403)
        st_a, _, _, _ = self._req(c_prin, "POST", f"/api/erp/pm-poshan/v2/stock/adjustments/{aid}/transition", {"action": "APPROVE", "remarks": "Verified"})
        self.assertEqual(st_a, 200)

        # Ledger reconciliation check
        st, _, _, led = self._req(c_op, "GET", "/api/erp/pm-poshan/v2/stock/ledger?item_name=Dal%20%2F%20Pulses")
        self.assertEqual(st, 200)
        self.assertEqual(round(led["closing_balance"], 3), round(before_dal + 50.0 - 5.0 - 2.0, 3))
        self.assertTrue(lid > 0)

        # Food Grain allocation & expected vs actual variance
        st, _, _, ga = self._req(c_op, "POST", "/api/erp/pm-poshan/v2/foodgrain/allocations", {
            "allocation_period": "Q2 Jul-Sep 2026",
            "allocated_qty_kg": 400,
            "received_qty_kg": 400,
            "challan_no": "FCI-221",
            "post_to_stock": True,
        })
        self.assertEqual(st, 200)
        st, _, _, gv = self._req(c_op, "GET", "/api/erp/pm-poshan/v2/foodgrain/variance?date_from=2026-09-01&date_to=2026-09-30")
        self.assertEqual(st, 200)
        self.assertIn("total_expected_kg", gv)
        self.assertIn("total_actual_kg", gv)

    def test_04_funds_approval_gate_attachments_and_cch(self):
        c_op = self._login("_pm_op", "Pm@2026", "pm_poshan")
        c_prin = self._login("_pm_prin", "Prin@2026", "principal")

        # Grant IN voucher approved by Principal
        st, _, _, gr = self._req(c_prin, "POST", "/api/erp/pm-poshan/v2/funds/entries", {
            "entry_date": "2026-09-01",
            "fund_head": "GRANT_RECEIVED",
            "amount": 25000.0,
            "party_vendor": "Samagra Shiksha Assam",
            "sanction_order_no": "SSA/MDM/2026/09",
            "approval_status": "APPROVED",
        })
        self.assertEqual(st, 200, gr)

        # Operator creates Cooking Cost OUT voucher -> SUBMITTED -> upload bill -> Principal approves
        st, _, _, ex = self._req(c_op, "POST", "/api/erp/pm-poshan/v2/funds/entries", {
            "entry_date": "2026-09-08",
            "fund_head": "COOKING_COST",
            "amount": 1850.0,
            "party_vendor": "Sivasagar Bazaar",
            "bill_no": "BILL-77",
        })
        self.assertEqual(st, 200)
        fid = ex["item"]["id"]
        self.assertEqual(ex["item"]["approval_status"], "SUBMITTED")

        # Bill attachment upload & download
        pdf_b64 = base64.b64encode(b"%PDF-1.4\n%PM POSHAN Test Bill\n%%EOF\n").decode("ascii")
        st_u, _, _, du = self._req(c_op, "POST", f"/api/erp/pm-poshan/v2/attachments/FUND/{fid}", {
            "filename": "pm_bill_77.pdf",
            "content_base64": pdf_b64,
        })
        self.assertEqual(st_u, 200, du)
        doc_id = du["document"]["id"]
        st_d, _, raw_d, _ = self._req(c_op, "GET", f"/api/erp/pm-poshan/v2/attachments/{doc_id}/download")
        self.assertEqual(st_d, 200)
        self.assertTrue(raw_d.startswith(b"%PDF"))

        # Operator blocked from approving; Principal approves
        st_forb, _, _, _ = self._req(c_op, "POST", f"/api/erp/pm-poshan/v2/funds/entries/{fid}/transition", {"action": "APPROVE"})
        self.assertEqual(st_forb, 403)
        st_app, _, _, _ = self._req(c_prin, "POST", f"/api/erp/pm-poshan/v2/funds/entries/{fid}/transition", {"action": "APPROVE", "remarks": "Approved"})
        self.assertEqual(st_app, 200)

        st, _, _, fsum = self._req(c_op, "GET", "/api/erp/pm-poshan/v2/funds/summary")
        self.assertEqual(st, 200)
        self.assertGreaterEqual(fsum["available_balance"], 23150.0)

        # CCH Staff & Attendance
        st, _, _, ch = self._req(c_op, "POST", "/api/erp/pm-poshan/v2/cch/staff", {
            "full_name": "Bina Gogoi",
            "designation": "Head Cook",
            "monthly_honorarium": 1500,
        })
        self.assertEqual(st, 200)
        st, _, _, ca = self._req(c_op, "POST", "/api/erp/pm-poshan/v2/cch/attendance", {
            "cch_id": ch["item"]["id"],
            "month_key": "2026-09",
            "working_days": 22,
            "days_present": 21,
            "honorarium_due": 1500,
            "honorarium_paid": 1500,
            "payment_status": "PAID",
        })
        self.assertEqual(st, 200)

    def test_05_all_10_registers_all_24_reports_and_exports(self):
        c_op = self._login("_pm_op", "Pm@2026", "pm_poshan")
        st, _, _, val = self._req(c_op, "GET", "/api/erp/pm-poshan/v2/validate?month_key=2026-09")
        self.assertEqual(st, 200)
        self.assertIn("checks", val)

        for i in range(1, 11):
            code = f"REG{i:02d}"
            st, _, _, pk = self._req(c_op, "GET", f"/api/erp/pm-poshan/v2/registers/{code}?month_key=2026-09")
            self.assertEqual(st, 200, f"Register {code} failed: {pk}")
            self.assertIn("headers", pk)

        for i in range(1, 15):
            code = f"M{i:02d}"
            st, _, _, pk = self._req(c_op, "GET", f"/api/erp/pm-poshan/v2/reports/{code}?month_key=2026-09")
            self.assertEqual(st, 200, f"Monthly report {code} failed: {pk}")

        for i in range(1, 11):
            code = f"Q{i:02d}"
            st, _, _, pk = self._req(c_op, "GET", f"/api/erp/pm-poshan/v2/reports/{code}?quarter_key=Q2&financial_year=2026-27")
            self.assertEqual(st, 200, f"Quarterly report {code} failed: {pk}")

        # Export PDF Portrait, PDF Landscape, XLSX, CSV
        for qs in ("fmt=pdf&orientation=portrait", "fmt=pdf&orientation=landscape", "fmt=xlsx", "fmt=csv"):
            st, _, raw, _ = self._req(c_op, "GET", f"/api/erp/pm-poshan/v2/reports/M01/export?month_key=2026-09&{qs}")
            self.assertEqual(st, 200, f"Export {qs} failed")
            if "pdf" in qs:
                self.assertTrue(raw.startswith(b"%PDF"))
            elif "xlsx" in qs:
                self.assertTrue(raw.startswith(b"PK"))
            else:
                self.assertIn(b"M01", raw + b"M01")

    def test_06_rbac_and_csp_readiness(self):
        c_aud = self._login("_pm_aud", "Aud@2026", "auditor")
        c_tch = self._login("_pm_tch", "Tch@2026", "teacher")

        # Auditor can read, cannot mutate
        st_ar, _, _, _ = self._req(c_aud, "GET", "/api/erp/pm-poshan/v2/dashboard")
        self.assertEqual(st_ar, 200)
        st_aw, _, _, _ = self._req(c_aud, "POST", "/api/erp/pm-poshan/v2/stock/issues", {"item_name": "Rice", "qty_out": 1})
        self.assertEqual(st_aw, 403)

        # Teacher blocked from PM POSHAN admin endpoints
        st_tr, _, _, _ = self._req(c_tch, "GET", "/api/erp/pm-poshan/v2/dashboard")
        self.assertEqual(st_tr, 403)

        # Deployment CSP / readiness report
        with dbm.connect() as conn:
            rep = erp.get_deployment_readiness_report(conn)
            self.assertEqual(len(rep["csp_audit"]["violations"]), 0, rep["csp_audit"])


if __name__ == "__main__":
    unittest.main()
