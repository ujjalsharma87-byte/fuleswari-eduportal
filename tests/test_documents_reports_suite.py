"""Automated E2E verification suite for Documents & Reports Module (Letters, Notices, Gunotsav, UDISE+, MIS, SMDC & Versioned Archive)."""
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
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost", "User-Agent: DocsSuiteAgent/1.0"]
    for k, v in hdrs.items():
        lines.append(f"{k}: {v}")
    raw_req = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body_bytes

    sock = _InMemorySocket(raw_req)
    app.Handler(sock, ("127.0.0.1", 55028), _DummyServer())
    raw_resp = sock._wfile.getvalue()
    head_part, _, payload = raw_resp.partition(b"\r\n\r\n")
    status_line, _, header_block = head_part.decode("iso-8859-1").partition("\r\n")
    status_code = int(status_line.split(" ")[1])
    parsed_headers = dict(email.message_from_string(header_block).items())
    return status_code, parsed_headers, payload


class DocumentsReportsSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="erp_docs_v2_")
        cls.test_db = os.path.join(cls.tmpdir, "test_docs_v2.db")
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
            erp.ensure_gunotsav_comm_schema(conn)
            erp.ensure_documents_schema(conn)
            app.ensure_timings_schema(conn)
            app.sync_timings(conn)

            for uname, pw, role, fname in (
                ("_doc_prin", "Prin@2026", "principal", "Docs Principal"),
                ("_doc_off", "Off@2026", "office", "Docs Office Clerk"),
                ("_doc_tch", "Tch@2026", "teacher", "Docs Teacher"),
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

    def test_01_letters_notices_templates_docx_pdf_approval_and_rbac(self):
        off = self._login("_doc_off", "Off@2026", "office")
        prin = self._login("_doc_prin", "Prin@2026", "principal")
        tch = self._login("_doc_tch", "Tch@2026", "teacher")

        # 1. Office Role Selection handoff + Catalogs + Dashboard 11 KPIs
        st, _, raw = invoke_http("POST", "/api/erp/office-roles/select", {"role_code": "office", "target_route": "erp-documents"}, headers={"Cookie": off, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200, f"Role select failed: {raw!r}")

        st, _, raw = invoke_http("GET", "/api/erp/documents/catalogs", headers={"Cookie": off})
        self.assertEqual(st, 200)
        cats = json.loads(raw)
        self.assertEqual(len(cats["letter_categories"]), 13)
        self.assertEqual(len(cats["notice_categories"]), 12)
        self.assertEqual(len(cats["smdc_categories"]), 18)
        self.assertEqual(len(cats["archive_categories"]), 17)
        self.assertEqual(cats["reports"]["total_reports"], 62)

        st, _, raw = invoke_http("GET", "/api/erp/documents/dashboard", headers={"Cookie": off})
        self.assertEqual(st, 200)
        kpis = json.loads(raw)["kpis"]
        for k in ("total_documents", "official_letters", "notices", "gunotsav_documents", "udise_reports", "mis_reports", "smdc_documents", "archived_files", "draft_documents", "pending_approval", "published_documents"):
            self.assertIn(k, kpis)

        # 2. Official Letter creation + Unique Ref check + Workflow (Submit -> Principal Return -> Resubmit -> Approve -> Publish -> Archive)
        st, _, raw = invoke_http(
            "POST", "/api/erp/documents/letters",
            {
                "letter_category": "INSPECTOR_OF_SCHOOLS",
                "recipient_name": "Inspector of Schools",
                "recipient_office": "Sivasagar District Circle",
                "subject": "Submission of Science Lab Infrastructure Proposal",
                "body_text": "Please find attached the Science Laboratory equipment proposal for Fuleswari Girls HS School.",
                "workflow_stage": "DRAFT",
            },
            headers={"Cookie": off, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st, 200, f"Create letter failed: {raw!r}")
        ltr = json.loads(raw)["letter"]
        lid = ltr["id"]
        ref_no = ltr["ref_no"]
        self.assertTrue(ref_no.startswith("FGHS/"))

        # Duplicate ref number must be rejected 400
        st, _, _ = invoke_http("POST", "/api/erp/documents/letters", {"ref_no": ref_no, "subject": "Dup Ref Test"}, headers={"Cookie": off, "X-Requested-With": "fetch"})
        self.assertEqual(st, 400)

        # Office submits -> blocked from Approving (403); Return requires remarks (400)
        st, _, _ = invoke_http("POST", f"/api/erp/documents/letters/{lid}/action", {"action": "SUBMIT"}, headers={"Cookie": off, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200)
        st, _, _ = invoke_http("POST", f"/api/erp/documents/letters/{lid}/action", {"action": "APPROVE"}, headers={"Cookie": off, "X-Requested-With": "fetch"})
        self.assertEqual(st, 403)
        st, _, _ = invoke_http("POST", f"/api/erp/documents/letters/{lid}/action", {"action": "RETURN", "remarks": ""}, headers={"Cookie": prin, "X-Requested-With": "fetch"})
        self.assertEqual(st, 400)
        st, _, _ = invoke_http("POST", f"/api/erp/documents/letters/{lid}/action", {"action": "RETURN", "remarks": "Add financial estimate"}, headers={"Cookie": prin, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200)
        st, _, _ = invoke_http("PUT", f"/api/erp/documents/letters/{lid}", {"subject": "Submission of Science Lab Infrastructure Proposal (Revised)", "enclosures": "Estimate Annex I", "workflow_stage": "VERIFIED"}, headers={"Cookie": off, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200)
        st, _, _ = invoke_http("POST", f"/api/erp/documents/letters/{lid}/action", {"action": "APPROVE"}, headers={"Cookie": prin, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200)
        st, _, _ = invoke_http("POST", f"/api/erp/documents/letters/{lid}/action", {"action": "PUBLISH"}, headers={"Cookie": prin, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200)

        # Letterhead Preview, Multi-Page PDF & Valid DOCX
        st, _, raw = invoke_http("GET", f"/api/erp/documents/letters/{lid}/preview", headers={"Cookie": off})
        self.assertEqual(st, 200)
        self.assertIn("school", json.loads(raw))
        st, _, pdf_raw = invoke_http("GET", f"/api/erp/documents/letters/{lid}/pdf", headers={"Cookie": off})
        self.assertEqual(st, 200)
        self.assertTrue(pdf_raw.startswith(b"%PDF-1.4"))
        self.assertIn(b"Page 1 of", pdf_raw)
        st, _, docx_raw = invoke_http("GET", f"/api/erp/documents/letters/{lid}/docx", headers={"Cookie": off})
        self.assertEqual(st, 200)
        self.assertTrue(docx_raw.startswith(b"PK"))
        with zipfile.ZipFile(BytesIO(docx_raw), "r") as zf:
            self.assertIn("word/document.xml", zf.namelist())
            self.assertIn(b"Science Lab", zf.read("word/document.xml"))

        # Archive letter (Principal only)
        st, _, _ = invoke_http("POST", f"/api/erp/documents/letters/{lid}/action", {"action": "ARCHIVE"}, headers={"Cookie": prin, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200)

        # 3. Official Notice Generator (Draft invisible to Teacher -> Published visible & PDF downloadable)
        st, _, raw = invoke_http(
            "POST", "/api/erp/documents/notices",
            {"notice_type": "EXAMINATION", "audience": "TEACHERS", "title": "Draft Practical Exam Routine", "body_text": "Confidential schedule draft", "publish_status": "DRAFT"},
            headers={"Cookie": off, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st, 200)
        nid = json.loads(raw)["notice"]["id"]

        st, _, raw = invoke_http("GET", "/api/erp/documents/notices", headers={"Cookie": tch})
        self.assertFalse(any(n["id"] == nid for n in json.loads(raw)["items"]))

        st, _, _ = invoke_http("POST", f"/api/erp/documents/notices/{nid}/action", {"action": "PUBLISH"}, headers={"Cookie": off, "X-Requested-With": "fetch"})
        self.assertEqual(st, 403)
        st, _, _ = invoke_http("POST", f"/api/erp/documents/notices/{nid}/action", {"action": "PUBLISH"}, headers={"Cookie": prin, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200)
        st, _, raw = invoke_http("GET", "/api/erp/documents/notices", headers={"Cookie": tch})
        self.assertTrue(any(n["id"] == nid for n in json.loads(raw)["items"]))
        st, _, n_pdf = invoke_http("GET", f"/api/erp/documents/notices/{nid}/pdf", headers={"Cookie": tch})
        self.assertEqual(st, 200)
        self.assertTrue(n_pdf.startswith(b"%PDF-1.4"))

    def test_02_all_62_gunotsav_udise_mis_reports_approvals_and_exports(self):
        off = self._login("_doc_off", "Off@2026", "office")
        prin = self._login("_doc_prin", "Prin@2026", "principal")
        tch = self._login("_doc_tch", "Tch@2026", "teacher")

        st, _, raw = invoke_http("GET", "/api/erp/documents/catalogs", headers={"Cookie": off})
        reps = json.loads(raw)["reports"]
        all_reps = reps["gunotsav"] + reps["udise"] + reps["mis"]
        self.assertEqual(len(all_reps), 62)

        for item in all_reps:
            st, _, rbody = invoke_http("POST", "/api/erp/documents/reports/generate", {"report_type": item["key"]}, headers={"Cookie": off, "X-Requested-With": "fetch"})
            self.assertEqual(st, 200, f"Report {item['key']} failed: {rbody!r}")

        # Teacher must be blocked from restricted CWSN UDISE report (403)
        st, _, _ = invoke_http("POST", "/api/erp/documents/reports/generate", {"report_type": "udise_cwsn_info"}, headers={"Cookie": tch, "X-Requested-With": "fetch"})
        self.assertEqual(st, 403)

        # Save & Submit UDISE consolidated report -> Principal approves & finalises
        st, _, raw = invoke_http("POST", "/api/erp/documents/reports/submissions", {"report_type": "udise_consolidated_session", "submit_now": True}, headers={"Cookie": off, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200)
        sub_id = json.loads(raw)["submission"]["id"]
        st, _, _ = invoke_http("POST", f"/api/erp/documents/reports/submissions/{sub_id}/transition", {"action": "APPROVED"}, headers={"Cookie": off, "X-Requested-With": "fetch"})
        self.assertEqual(st, 403)
        st, _, _ = invoke_http("POST", f"/api/erp/documents/reports/submissions/{sub_id}/transition", {"action": "APPROVED"}, headers={"Cookie": prin, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200)
        st, _, raw = invoke_http("POST", f"/api/erp/documents/reports/submissions/{sub_id}/transition", {"action": "FINALISED"}, headers={"Cookie": prin, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200)
        self.assertEqual(json.loads(raw)["submission"]["status"], "FINALISED")

        # Multi-format Exports (XLSX, CSV, Portrait PDF, Landscape PDF)
        for fmt, ori, magic in (("xlsx", "portrait", b"PK"), ("csv", "portrait", b""), ("pdf", "portrait", b"%PDF-1.4"), ("pdf", "landscape", b"%PDF-1.4")):
            st, _, fb = invoke_http("GET", f"/api/erp/documents/reports/export?report_type=udise_consolidated_session&format={fmt}&orientation={ori}", headers={"Cookie": off})
            self.assertEqual(st, 200)
            if magic:
                self.assertTrue(fb.startswith(magic))
            if ori == "landscape" and fmt == "pdf":
                self.assertIn(b"842 612", fb)

    def test_03_smdc_governance_and_versioned_digital_archive_rbac(self):
        off = self._login("_doc_off", "Off@2026", "office")
        prin = self._login("_doc_prin", "Prin@2026", "principal")
        tch = self._login("_doc_tch", "Tch@2026", "teacher")

        # 1. SMDC Meeting + Attendance + Resolution + Principal Finalisation + PDF/XLSX ATR
        st, _, raw = invoke_http(
            "POST", "/api/erp/documents/smdc/meetings",
            {"doc_category": "SMDC Meeting Minutes", "meeting_title": "Annual Gunotsav & Infrastructure Grant SMDC", "chairperson_name": "Principal FGHS", "agenda_summary": "Review library & lab grant utilisation"},
            headers={"Cookie": off, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st, 200)
        mid = json.loads(raw)["meeting"]["id"]

        st, _, _ = invoke_http("POST", f"/api/erp/documents/smdc/meetings/{mid}/attendance", {"member_name": "Smt. Anjali Bora", "attendance_status": "PRESENT"}, headers={"Cookie": off, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200)
        st, _, raw = invoke_http("POST", f"/api/erp/documents/smdc/meetings/{mid}/resolutions", {"description": "Approve procurement of Chemistry balances", "responsible_person": "Science Coordinator", "target_date": "2026-10-15"}, headers={"Cookie": off, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200)
        rid = json.loads(raw)["resolution"]["id"]
        st, _, _ = invoke_http("PUT", f"/api/erp/documents/smdc/resolutions/{rid}", {"status": "COMPLETED", "action_taken_details": "Procured & entered in Asset Register"}, headers={"Cookie": off, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200)

        st, _, _ = invoke_http("POST", f"/api/erp/documents/smdc/meetings/{mid}/transition", {"action": "SUBMIT"}, headers={"Cookie": off, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200)
        st, _, _ = invoke_http("POST", f"/api/erp/documents/smdc/meetings/{mid}/transition", {"action": "APPROVED"}, headers={"Cookie": off, "X-Requested-With": "fetch"})
        self.assertEqual(st, 403)
        st, _, _ = invoke_http("POST", f"/api/erp/documents/smdc/meetings/{mid}/transition", {"action": "FINALISED"}, headers={"Cookie": prin, "X-Requested-With": "fetch"})
        self.assertEqual(st, 200)

        # Finalised SMDC minutes cannot be overwritten (400)
        st, _, _ = invoke_http("PUT", f"/api/erp/documents/smdc/meetings/{mid}", {"meeting_title": "Tampered Title"}, headers={"Cookie": off, "X-Requested-With": "fetch"})
        self.assertEqual(st, 400)

        st, _, m_pdf = invoke_http("GET", f"/api/erp/documents/smdc/meetings/{mid}/pdf", headers={"Cookie": off})
        self.assertEqual(st, 200)
        self.assertTrue(m_pdf.startswith(b"%PDF-1.4"))
        st, _, atr_pdf = invoke_http("GET", "/api/erp/documents/smdc/resolutions/export?format=pdf", headers={"Cookie": off})
        self.assertEqual(st, 200)
        self.assertTrue(atr_pdf.startswith(b"%PDF-1.4"))

        # 2. Digital Archive Upload + Non-Destructive Versioning + Confidential RBAC
        pdf_v1 = b"%PDF-1.4\n% Version 1 body\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF"
        pdf_v2 = b"%PDF-1.4\n% Version 2 revised body\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF"

        st, _, raw = invoke_http(
            "POST", "/api/erp/documents/archive",
            {"title": "Academic Calendar Policy", "category": "Circulars", "access_classification": "PUBLIC", "filename": "calendar_v1.pdf", "content_base64": base64.b64encode(pdf_v1).decode("ascii")},
            headers={"Cookie": off, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st, 200)
        pub_id = json.loads(raw)["item"]["id"]

        st, _, raw = invoke_http(
            "POST", f"/api/erp/documents/archive/{pub_id}/version",
            {"filename": "calendar_v2.pdf", "content_base64": base64.b64encode(pdf_v2).decode("ascii"), "revision_remarks": "Updated holiday list"},
            headers={"Cookie": off, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st, 200)
        det = json.loads(raw)
        self.assertEqual(det["item"]["current_version"], 2)
        self.assertEqual(len(det["versions"]), 2)

        # Previous version v1 and v2 both preserved & downloadable
        st, _, d1 = invoke_http("GET", f"/api/erp/documents/archive/{pub_id}/download?version=1", headers={"Cookie": tch})
        self.assertEqual(st, 200)
        self.assertEqual(d1, pdf_v1)
        st, _, d2 = invoke_http("GET", f"/api/erp/documents/archive/{pub_id}/download?version=2", headers={"Cookie": tch})
        self.assertEqual(st, 200)
        self.assertEqual(d2, pdf_v2)

        # Confidential upload hidden & blocked from Office/Teacher downloads (403)
        st, _, raw = invoke_http(
            "POST", "/api/erp/documents/archive",
            {"title": "Audit Inquiry Confidential File", "category": "Audit Records", "access_classification": "CONFIDENTIAL", "filename": "audit_secret.pdf", "content_base64": base64.b64encode(pdf_v1).decode("ascii")},
            headers={"Cookie": prin, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st, 200)
        conf_id = json.loads(raw)["item"]["id"]
        st, _, _ = invoke_http("GET", f"/api/erp/documents/archive/{conf_id}/download", headers={"Cookie": tch})
        self.assertEqual(st, 403)
        st, _, _ = invoke_http("GET", f"/api/erp/documents/archive/{conf_id}/download", headers={"Cookie": prin})
        self.assertEqual(st, 200)

        st, _, js_raw = invoke_http("GET", "/js/erp_documents_v2.js", headers={"Cookie": off})
        self.assertEqual(st, 200)
        self.assertIn(b"renderErpDocumentsPage", js_raw)


if __name__ == "__main__":
    unittest.main()
