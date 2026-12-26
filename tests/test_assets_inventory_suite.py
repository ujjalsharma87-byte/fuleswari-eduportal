"""Automated E2E verification suite for the Assets & Inventory Management Module."""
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
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost", "User-Agent: AssetsSuiteAgent/1.0"]
    for k, v in hdrs.items():
        lines.append(f"{k}: {v}")
    raw_req = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body_bytes

    sock = _InMemorySocket(raw_req)
    app.Handler(sock, ("127.0.0.1", 55027), _DummyServer())
    raw_resp = sock._wfile.getvalue()
    head_part, _, payload = raw_resp.partition(b"\r\n\r\n")
    status_line, _, header_block = head_part.decode("iso-8859-1").partition("\r\n")
    status_code = int(status_line.split(" ")[1])
    parsed_headers = dict(email.message_from_string(header_block).items())
    return status_code, parsed_headers, payload


class AssetsInventorySuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="erp_assets_v2_")
        cls.test_db = os.path.join(cls.tmpdir, "test_assets_v2.db")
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
            erp.ensure_assets_schema(conn)
            app.ensure_timings_schema(conn)
            app.sync_timings(conn)

            for uname, pw, role, fname in (
                ("_ast_prin", "Prin@2026", "principal", "Assets Principal"),
                ("_ast_off1", "Off@2026", "office", "Assets Office Clerk 1"),
                ("_ast_off2", "Off@2026", "office", "Assets Office Clerk 2"),
                ("_ast_tch", "Tch@2026", "teacher", "Assets Custodian Teacher"),
                ("_ast_stu", "Stu@2026", "student", "Assets Student"),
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
        self.assertEqual(st, 200, f"Login failed for {username}: {body!r}")
        return (hdrs.get("Set-Cookie") or "").split(";")[0]

    def test_01_asset_master_v2_specs_tag_serial_dup_docs_import_archive_and_rbac(self):
        off_cookie = self._login("_ast_off1", "Off@2026", "office")
        prin_cookie = self._login("_ast_prin", "Prin@2026", "principal")
        tch_cookie = self._login("_ast_tch", "Tch@2026", "teacher")

        # 1. RBAC: Teacher cannot query full /api/erp/assets or create assets
        st, _, _ = invoke_http("GET", "/api/erp/assets", headers={"Cookie": tch_cookie})
        self.assertEqual(st, 403)
        st, _, _ = invoke_http(
            "POST", "/api/erp/assets", {"asset_name": "Unauthorized Projector"},
            headers={"Cookie": tch_cookie, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st, 403)

        # 1b. Office role-selection handoff & Catalogs endpoint (categories, conditions, locations, funds)
        st, _, raw = invoke_http(
            "POST", "/api/erp/office-roles/select",
            {"role_code": "office", "target_route": "erp-assets"},
            headers={"Cookie": off_cookie, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st, 200, f"Office role selection failed: {raw!r}")
        st, _, raw = invoke_http("GET", "/api/erp/assets/catalogs", headers={"Cookie": off_cookie})
        self.assertEqual(st, 200, f"Catalogs failed: {raw!r}")
        cats_data = json.loads(raw)
        self.assertGreaterEqual(len(cats_data["categories"]), 6)
        self.assertGreaterEqual(len(cats_data["conditions"]), 6)
        self.assertGreaterEqual(len(cats_data["locations"]), 6)
        self.assertIn("funds", cats_data)

        # 2. Dashboard loads 12 KPIs, 5 chart series, Library integration
        st, _, raw = invoke_http("GET", "/api/erp/assets/dashboard", headers={"Cookie": off_cookie})
        self.assertEqual(st, 200)
        dash = json.loads(raw)
        for k in (
            "total_assets", "total_categories", "total_inventory_items", "total_stock_quantity",
            "total_acquisition_value", "available_stock", "issued_items", "low_stock_items",
            "damaged_assets", "missing_assets", "verification_pending", "maintenance_due",
            "library_summary", "charts",
        ):
            self.assertIn(k, dash)
        for ck in ("category", "room", "condition", "annual_acquisition", "stock_availability"):
            self.assertIn(ck, dash["charts"])

        # 3. Create rich 40+ field Asset Master v2 record
        payload = {
            "asset_code": "AST-9901",
            "asset_name": "Smart Interactive Flat Panel 75in",
            "category": "ICT_LAB",
            "subcategory": "Smart Classroom Display",
            "description": "75-inch 4K Interactive Touch Board",
            "asset_type": "FIXED_ASSET",
            "unit": "Nos",
            "quantity": 1,
            "serial_number": "SN-AST-991",
            "model_number": "IFP-75PRO",
            "manufacturer": "BenQ Corp",
            "brand": "BenQ",
            "building": "Academic Wing",
            "floor": "First Floor",
            "room_number": "Computer & ICT Laboratory",
            "location": "Computer & ICT Laboratory",
            "department": "Computer Science",
            "custodian_name": "Assets Custodian Teacher",
            "responsible_department": "Computer Science",
            "purchase_date": "2026-07-01",
            "receipt_date": "2026-07-03",
            "po_number": "PO-2026-77",
            "invoice_number": "INV-8821",
            "supplier_name": "Brahmaputra Tech Systems",
            "unit_cost": 145000,
            "purchase_value": 145000,
            "funding_source": "Samagra Shiksha ICT Grant",
            "grant_scheme_name": "ICT@School",
            "financial_year": "2026-27",
            "condition_status": "NEW",
            "warranty_start": "2026-07-03",
            "warranty_end": "2029-07-02",
            "maintenance_schedule": "Annual",
            "maintenance_notes": "Clean optical sensors quarterly",
        }
        st, _, raw = invoke_http("POST", "/api/erp/assets", payload, headers={"Cookie": off_cookie, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200, f"Create asset failed: {raw!r}")
        created = json.loads(raw)["asset"]
        self.assertEqual(created["asset_code"], "AST-9901")
        aid = created["id"]

        # 4. Duplicate Asset Tag and duplicate Serial Number must be rejected
        st, _, _ = invoke_http("POST", "/api/erp/assets", {**payload, "serial_number": "SN-DIFF"}, headers={"Cookie": off_cookie, "X-Requested-With": "fetch"})
        self.assertEqual(st, 400)
        st, _, _ = invoke_http("POST", "/api/erp/assets", {**payload, "asset_code": "AST-9902"}, headers={"Cookie": off_cookie, "X-Requested-With": "fetch"})
        self.assertEqual(st, 400)

        # 5. Printable Asset Tag & Maintenance log
        st, _, raw = invoke_http("GET", f"/api/erp/assets/{aid}/tag", headers={"Cookie": off_cookie})
        self.assertEqual(st, 200)
        tag = json.loads(raw)
        self.assertEqual(tag["asset_code"], "AST-9901")
        self.assertTrue(tag["tag_checksum"])

        # 6. Vault document upload (PDF invoice) & download
        pdf_bytes = b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF"
        st, _, raw = invoke_http(
            "POST", f"/api/erp/assets/{aid}/documents",
            {"filename": "smartboard_inv.pdf", "doc_category": "INVOICE", "content_base64": base64.b64encode(pdf_bytes).decode("ascii")},
            headers={"Cookie": off_cookie, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st, 200, f"Doc upload failed: {raw!r}")
        doc_id = json.loads(raw)["document"]["id"]
        st, hdrs, dl_bytes = invoke_http("GET", f"/api/erp/assets/documents/{doc_id}/download", headers={"Cookie": off_cookie})
        self.assertEqual(st, 200)
        self.assertTrue(dl_bytes.startswith(b"%PDF-1.4"))

        # 7. Bulk CSV Import preview + commit, plus template download
        st, _, tmpl = invoke_http("GET", "/api/erp/assets/template", headers={"Cookie": off_cookie})
        self.assertEqual(st, 200)
        self.assertGreater(len(tmpl), 200)
        csv_text = "Asset Code,Asset Name,Category,Asset Type,Quantity,Unit,Location / Room,Custodian,Purchase Date,Acquisition Cost,Condition,Serial Number,Supplier,Financial Year\nAST-9910,Physics Optical Bench,SCIENCE_LAB,NON_CONSUMABLE,4,Set,Integrated Science Laboratory,Science Dept,2026-07-05,32000,NEW,SN-LAB-10,Sivasagar Scientific,2026-27\n"
        csv_b64 = base64.b64encode(csv_text.encode("utf-8")).decode("ascii")
        st, _, raw = invoke_http("POST", "/api/erp/assets/import", {"filename": "lab_import.csv", "content_base64": csv_b64, "commit": False}, headers={"Cookie": off_cookie, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200)
        st, _, raw = invoke_http("POST", "/api/erp/assets/import", {"filename": "lab_import.csv", "content_base64": csv_b64, "commit": True}, headers={"Cookie": off_cookie, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200)

        # 8. Principal-only Archive & Restore
        st, _, _ = invoke_http("POST", f"/api/erp/assets/{aid}/archive", {"reason": "Office cannot archive"}, headers={"Cookie": off_cookie, "X-Requested-With": "fetch"})
        self.assertEqual(st, 403)
        st, _, raw = invoke_http("POST", f"/api/erp/assets/{aid}/archive", {"reason": "Testing archive"}, headers={"Cookie": prin_cookie, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200)
        self.assertEqual(json.loads(raw)["asset"]["is_archived"], 1)
        st, _, raw = invoke_http("POST", f"/api/erp/assets/{aid}/restore", {"reason": "Restored"}, headers={"Cookie": prin_cookie, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200)
        self.assertEqual(json.loads(raw)["asset"]["is_archived"], 0)

        # 9. Specialised Domains & Room Inventory + Teacher Self-Service
        st, _, raw = invoke_http("GET", "/api/erp/assets/specialised?domain=LIBRARY", headers={"Cookie": off_cookie})
        self.assertEqual(st, 200)
        self.assertIn("library_integration", json.loads(raw))
        st, _, raw = invoke_http("GET", "/api/erp/assets/my", headers={"Cookie": tch_cookie})
        self.assertEqual(st, 200)
        my_data = json.loads(raw)
        self.assertTrue(any(a["id"] == aid for a in my_data["assets"]))
        st, _, raw = invoke_http("POST", "/api/erp/assets/acknowledge", {"kind": "asset", "target_id": aid, "note": "Verified on wall"}, headers={"Cookie": tch_cookie, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200)

    def test_02_stock_receipt_issue_return_negative_lock_adjustments_ledger_and_alerts(self):
        off1 = self._login("_ast_off1", "Off@2026", "office")
        off2 = self._login("_ast_off2", "Off@2026", "office")
        prin = self._login("_ast_prin", "Prin@2026", "principal")
        tch = self._login("_ast_tch", "Tch@2026", "teacher")

        # 1. Create consumable inventory item with opening_balance = 10, min_stock_level = 6
        st, _, raw = invoke_http(
            "POST", "/api/erp/stock/items",
            {"item_code": "STK-TEST-1", "item_name": "Whiteboard Markers (Pack)", "category": "STATIONERY", "item_type": "CONSUMABLE", "unit": "Pack", "min_stock_level": 6, "opening_balance": 10, "unit_cost_ref": 120},
            headers={"Cookie": off1, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st, 200, f"Create item failed: {raw!r}")
        item_id = json.loads(raw)["item"]["id"]

        # 2. Receipt workflow: DRAFT -> SUBMITTED -> (off1 self-verify blocked 403) -> off2/prin VERIFIED
        st, _, raw = invoke_http(
            "POST", "/api/erp/stock/receipts",
            {"item_id": item_id, "qty_received": 5, "unit_cost": 120, "supplier_name": "Assam Stationery", "as_draft": True},
            headers={"Cookie": off1, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st, 200)
        rcpt_id = json.loads(raw)["receipt"]["id"]
        st, _, _ = invoke_http("POST", f"/api/erp/stock/receipts/{rcpt_id}/decision", {"decision": "SUBMIT"}, headers={"Cookie": off1, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200)
        st, _, _ = invoke_http("POST", f"/api/erp/stock/receipts/{rcpt_id}/decision", {"decision": "VERIFIED"}, headers={"Cookie": off1, "X-Requested-With": "fetch"})
        self.assertEqual(st, 403)
        st, _, _ = invoke_http("POST", f"/api/erp/stock/receipts/{rcpt_id}/decision", {"decision": "VERIFIED", "remarks": "Counted"}, headers={"Cookie": off2, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200)

        # Balance should now be 10 + 5 = 15. Negative issue (qty 99) must fail 400!
        st, _, _ = invoke_http(
            "POST", "/api/erp/stock/issues",
            {"item_id": item_id, "qty_issued": 99, "issued_to_name": "Dept A"},
            headers={"Cookie": off1, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st, 400)

        # 3. Direct returnable issue (11 packs -> balance 4, triggers LOW_STOCK alert!)
        st, _, raw = invoke_http(
            "POST", "/api/erp/stock/issues",
            {"item_id": item_id, "qty_issued": 11, "issued_to_name": "Exam Cell", "department_room": "Examination Control Room", "is_returnable": True, "purpose": "Unit Test Eval"},
            headers={"Cookie": off1, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st, 200)
        iss_id = json.loads(raw)["issue"]["id"]

        # Alerts must flag STK-TEST-1 as LOW_STOCK (4 <= 6)
        st, _, raw = invoke_http("GET", "/api/erp/stock/alerts", headers={"Cookie": off1})
        self.assertEqual(st, 200)
        alerts = json.loads(raw)
        self.assertTrue(any(x["id"] == item_id for x in alerts["low_stock"]))

        # Partial Return of 3 packs -> balance becomes 7; plus Print + PDF voucher
        st, _, raw = invoke_http("POST", f"/api/erp/stock/issues/{iss_id}/action", {"action": "RETURN", "return_qty": 3, "remarks": "Unused packs returned"}, headers={"Cookie": off1, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200)
        self.assertEqual(json.loads(raw)["issue"]["status"], "PARTIAL_RETURN")

        st, _, raw = invoke_http("GET", f"/api/erp/stock/voucher/issue/{iss_id}/print", headers={"Cookie": off1})
        self.assertEqual(st, 200)
        st, _, pdf_raw = invoke_http("GET", f"/api/erp/stock/voucher/issue/{iss_id}/pdf", headers={"Cookie": off1})
        self.assertEqual(st, 200)
        self.assertTrue(pdf_raw.startswith(b"%PDF-1.4"))

        # 4. Teacher raises stock request -> Office approves & issues 1 pack -> balance 6
        st, _, raw = invoke_http("POST", "/api/erp/stock/issues", {"item_id": item_id, "qty_issued": 1, "department_room": "Class IX", "purpose": "Classroom teaching"}, headers={"Cookie": tch, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200)
        req_id = json.loads(raw)["issue"]["id"]
        self.assertEqual(json.loads(raw)["issue"]["status"], "REQUESTED")
        st, _, raw = invoke_http("POST", f"/api/erp/stock/issues/{req_id}/action", {"action": "ISSUE"}, headers={"Cookie": off1, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200)
        self.assertEqual(json.loads(raw)["issue"]["status"], "ISSUED")

        # 5. Stock Adjustment (SHORTAGE -1): Office blocked from approving (403); Principal approves -> balance 5
        st, _, raw = invoke_http("POST", "/api/erp/stock/adjustments", {"item_id": item_id, "adj_type": "SHORTAGE", "qty_delta": 1, "reason": "One pack dried out"}, headers={"Cookie": off1, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200)
        adj_id = json.loads(raw)["adjustment"]["id"]
        st, _, _ = invoke_http("POST", f"/api/erp/stock/adjustments/{adj_id}/decision", {"decision": "APPROVED"}, headers={"Cookie": off2, "X-Requested-With": "fetch"})
        self.assertEqual(st, 403)
        st, _, _ = invoke_http("POST", f"/api/erp/stock/adjustments/{adj_id}/decision", {"decision": "APPROVED", "remarks": "Approved writeoff"}, headers={"Cookie": prin, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200)

        # Verify Ledger Chronological Formula: Closing == Opening + In + Returned - Out + Adj (10 + 5 + 3 - 11 - 1 - 1 == 5)
        st, _, raw = invoke_http("GET", f"/api/erp/stock/ledger?item_id={item_id}", headers={"Cookie": off1})
        self.assertEqual(st, 200)
        entries = sorted(json.loads(raw)["items"], key=lambda r: r["id"])
        self.assertEqual(len(entries), 6)
        for row in entries:
            expected_close = round(row["opening_balance"] + row["qty_in"] + row["qty_returned"] - row["qty_out"] + row["qty_adjusted"], 4)
            self.assertAlmostEqual(row["closing_balance"], expected_close, places=3)
        self.assertAlmostEqual(entries[-1]["closing_balance"], 5.0, places=3)

    def test_03_verification_cycles_non_mutating_discrepancy_and_36_reports(self):
        off1 = self._login("_ast_off1", "Off@2026", "office")
        prin = self._login("_ast_prin", "Prin@2026", "principal")

        # Create clean asset for verification testing
        st, _, raw = invoke_http(
            "POST", "/api/erp/assets",
            {"asset_code": "AST-VER-01", "asset_name": "Student Steel Almirah", "category": "FURNITURE", "quantity": 5, "location": "General Office Room", "room_number": "General Office Room", "condition_status": "GOOD", "purchase_value": 60000},
            headers={"Cookie": off1, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st, 200)
        aid = json.loads(raw)["asset"]["id"]

        # Create verification cycle & record SHORTAGE (found 4 instead of 5)
        st, _, raw = invoke_http(
            "POST", "/api/erp/assets/verification/cycles",
            {"title": "FY 2026-27 Audit", "financial_year": "2026-27", "team_members": "Office & Science Dept"},
            headers={"Cookie": off1, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st, 200)
        cid = json.loads(raw)["cycle"]["id"]

        st, _, raw = invoke_http(
            "POST", f"/api/erp/assets/verification/cycles/{cid}/record",
            {"asset_id": aid, "found_qty": 4, "verification_status": "SHORTAGE", "remarks": "One unit shifted/missing"},
            headers={"Cookie": off1, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st, 200)
        self.assertGreaterEqual(json.loads(raw)["discrepancies_created"], 1)

        # CRITICAL: Register quantity in erp_school_assets must NOT mutate before Principal approval!
        st, _, raw = invoke_http("GET", f"/api/erp/assets/{aid}", headers={"Cookie": off1})
        self.assertEqual(json.loads(raw)["asset"]["quantity"], 5)

        # Submit cycle -> FINALISE blocked while discrepancy OPEN (400)
        st, _, _ = invoke_http("POST", f"/api/erp/assets/verification/cycles/{cid}/transition", {"action": "SUBMIT"}, headers={"Cookie": off1, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200)
        st, _, _ = invoke_http("POST", f"/api/erp/assets/verification/cycles/{cid}/transition", {"action": "FINALISE"}, headers={"Cookie": prin, "X-Requested-With": "fetch"})
        self.assertEqual(st, 400)

        # Office cannot resolve discrepancy (403); Principal approves & applies -> qty updates to 4, then FINALISE succeeds
        st, _, raw = invoke_http("GET", f"/api/erp/assets/verification/cycles/{cid}", headers={"Cookie": prin})
        did = json.loads(raw)["discrepancies"][0]["id"]
        st, _, _ = invoke_http("POST", f"/api/erp/assets/verification/discrepancies/{did}/resolve", {"decision": "APPROVED"}, headers={"Cookie": off1, "X-Requested-With": "fetch"})
        self.assertEqual(st, 403)
        st, _, _ = invoke_http(
            "POST", f"/api/erp/assets/verification/discrepancies/{did}/resolve",
            {"decision": "APPROVED", "apply_to_register": True, "corrective_action": "Write-off 1 unit per committee"},
            headers={"Cookie": prin, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st, 200)
        st, _, raw = invoke_http("GET", f"/api/erp/assets/{aid}", headers={"Cookie": off1})
        self.assertEqual(json.loads(raw)["asset"]["quantity"], 4)

        st, _, raw = invoke_http("POST", f"/api/erp/assets/verification/cycles/{cid}/transition", {"action": "FINALISE", "remarks": "Audit signed off"}, headers={"Cookie": prin, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200)
        self.assertEqual(json.loads(raw)["cycle"]["status"], "FINALISED")

        # 36 Report Catalog + Generate All 36 + Exports (XLSX, CSV, PDF Portrait & Landscape) + JS serving check
        st, _, raw = invoke_http("GET", "/api/erp/assets/reports/catalog", headers={"Cookie": off1})
        self.assertEqual(st, 200)
        catalog = json.loads(raw)["catalog"]
        self.assertEqual(len(catalog), 36, f"Expected 36 asset/stock/verification reports, got {len(catalog)}")
        for item in catalog:
            st, _, rbody = invoke_http("POST", "/api/erp/assets/reports/generate", {"report_type": item["key"]}, headers={"Cookie": off1, "X-Requested-With": "fetch"})
            self.assertEqual(st, 200, f"Report {item['key']} failed: {rbody!r}")

        for fmt, orient, magic in (
            ("xlsx", "portrait", b"PK"),
            ("csv", "portrait", b""),
            ("pdf", "portrait", b"%PDF-1.4"),
            ("pdf", "landscape", b"%PDF-1.4"),
        ):
            st, _, fbytes = invoke_http("GET", f"/api/erp/assets/reports/export?report_type=asset_master&format={fmt}&orientation={orient}", headers={"Cookie": off1})
            self.assertEqual(st, 200)
            if magic:
                self.assertTrue(fbytes.startswith(magic), f"Bad magic for {fmt}/{orient}")
            else:
                self.assertIn("AST-VER-01", fbytes.decode("utf-8", errors="ignore"))

        st, _, js_bytes = invoke_http("GET", "/js/erp_assets_v2.js", headers={"Cookie": off1})
        self.assertEqual(st, 200)
        self.assertIn(b"renderErpAssetsPage", js_bytes)


if __name__ == "__main__":
    unittest.main()
