"""Verification suite for Legal Policy Centre, Consent Management, Cookie Controls, Retention & Risk Governance."""

import email
import gc
import json
import os
import re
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
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost", "User-Agent: ComplianceSuite/1.0"]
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


class CompliancePrivacyAccessibilitySuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="comp_p16_")
        cls.test_db = os.path.join(cls.tmpdir, "test_compliance.db")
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
            erp.ensure_compliance_schema(conn)
            app.ensure_timings_schema(conn)
            app.sync_timings(conn)

            for uname, pw, role, fname in (
                ("_comp_prin", "CompPrin@2026", "principal", "Compliance Principal"),
                ("_comp_stu", "CompStu@2026", "student", "Compliance Student"),
                ("_comp_tch", "CompTch@2026", "teacher", "Compliance Teacher"),
            ):
                conn.execute("DELETE FROM users WHERE username=?", (uname,))
                conn.execute(
                    "INSERT INTO users (username, password_hash, role, full_name, active, wing) VALUES (?, ?, ?, ?, 1, 'all')",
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
        st, hdrs, raw = invoke_http(
            "POST", "/api/login",
            {"username": username, "password": password, "role": role},
            {"X-Requested-With": "fetch"},
        )
        self.assertEqual(st, 200, raw)
        return (hdrs.get("Set-Cookie") or "").split(";")[0]

    def test_01_public_legal_centre_all_12_policies_and_no_fabricated_info(self):
        st, _, raw = invoke_http("GET", "/api/legal/centre")
        self.assertEqual(st, 200)
        data = json.loads(raw)
        policies = data["policies"]
        self.assertEqual(len(policies), 12)

        slugs = {p["slug"] for p in policies}
        for req_slug in (
            "privacy-policy",
            "terms-of-use",
            "cookie-policy",
            "refund-cancellation",
            "user-consent-policy",
            "data-collection-usage",
            "accessibility-statement",
            "copyright-ip",
            "third-party-services",
            "information-security",
            "disclaimer",
            "grievance-contact",
        ):
            self.assertIn(req_slug, slugs)

        for p in policies:
            self.assertIn(p["review_status"], ("DRAFT_PENDING_REVIEW", "UNDER_LEGAL_REVIEW", "APPROVED"))
            self.assertTrue(p["version"])
            self.assertTrue(p["change_history"])

        # Verify refund policy accurately reflects non-payment status
        st, _, r_raw = invoke_http("GET", "/api/legal/policy/refund-cancellation")
        self.assertEqual(st, 200)
        refund_doc = json.loads(r_raw)["policy"]
        combined_text = " ".join(s["body"] for s in refund_doc["sections"])
        self.assertIn("does not process online payments or paid subscriptions", combined_text)

        # Verify cookies, third-party embeds, assets & data inventory registers exist and stay accurate
        self.assertFalse(data["online_payments_active"])
        self.assertEqual(len(data["cookies_and_storage"]) >= 4, True)
        self.assertEqual([c["name"] for c in data["cookies_and_storage"] if c["essential"]], ["sid"])
        self.assertTrue(any("NOT USED" in t["status"] for t in data["third_party_services"]))
        self.assertTrue(any(a["path"] == "/logo.svg" for a in data["asset_register"]))

    def test_02_cookie_preferences_and_grievance_intake(self):
        st, _, raw = invoke_http(
            "POST",
            "/api/legal/cookie-preferences",
            {"visitor_key": "test_visitor_1234", "preferences_accepted": False, "external_embeds_accepted": False},
            {"X-Requested-With": "fetch"},
        )
        self.assertEqual(st, 200, raw)
        res = json.loads(raw)
        self.assertTrue(res["essential_accepted"])
        self.assertFalse(res["preferences_accepted"])
        self.assertFalse(res["analytics_accepted"])

        st, _, g_raw = invoke_http(
            "POST",
            "/api/legal/grievance",
            {
                "requester_name": "Parent Test",
                "contact_info": "parent.test@example.invalid",
                "category": "COPYRIGHT_REMOVAL",
                "asset_ref": "/img/sample.jpg",
                "details": "Request review and removal of uploaded sample image if unverified.",
            },
            {"X-Requested-With": "fetch"},
        )
        self.assertEqual(st, 200, g_raw)
        grv = json.loads(g_raw)["grievance"]
        self.assertTrue(grv["ticket_no"].startswith("GRV-"))
        self.assertEqual(grv["status"], "OPEN")

    def test_03_user_consent_and_guardian_consent_persistence_and_withdrawal(self):
        stu_cookie = self._login("_comp_stu", "CompStu@2026", "student")

        # Cannot record consent without explicit accepted=True
        st_bad, _, _ = invoke_http(
            "POST",
            "/api/erp/compliance/consents",
            {"accepted": False, "purpose_code": "OPTIONAL_UPDATES"},
            {"Cookie": stu_cookie, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_bad, 400)

        st_ok, _, raw = invoke_http(
            "POST",
            "/api/erp/compliance/consents",
            {
                "subject_type": "STUDENT_GUARDIAN",
                "purpose_code": "STUDENT_PORTAL_DATA_PROCESSING",
                "purpose_label": "Minor Student Digital & Portal Consent",
                "guardian_name": "Parent Guardian Name",
                "guardian_relation": "Mother",
                "accepted": True,
            },
            {"Cookie": stu_cookie, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_ok, 200, raw)
        cid = json.loads(raw)["consent"]["id"]

        # Teacher cannot withdraw student's consent
        tch_cookie = self._login("_comp_tch", "CompTch@2026", "teacher")
        st_forb, _, _ = invoke_http(
            "POST",
            f"/api/erp/compliance/consents/{cid}/withdraw",
            {"reason": "Unauthorized"},
            {"Cookie": tch_cookie, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_forb, 403)

        # Student/owner can withdraw own consent cleanly
        st_wd, _, wd_raw = invoke_http(
            "POST",
            f"/api/erp/compliance/consents/{cid}/withdraw",
            {"reason": "Guardian withdrew optional portal consent"},
            {"Cookie": stu_cookie, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_wd, 200, wd_raw)
        self.assertEqual(json.loads(wd_raw)["consent"]["accepted"], 0)
        self.assertTrue(json.loads(wd_raw)["consent"]["withdrawn_at"])

    def test_04_governance_rbac_matrix_risk_register_and_retention_hygiene(self):
        stu_cookie = self._login("_comp_stu", "CompStu@2026", "student")
        st_forb, _, _ = invoke_http("GET", "/api/erp/compliance/governance", headers={"Cookie": stu_cookie})
        self.assertEqual(st_forb, 403)

        prin_cookie = self._login("_comp_prin", "CompPrin@2026", "principal")
        st, _, raw = invoke_http("GET", "/api/erp/compliance/governance", headers={"Cookie": prin_cookie})
        self.assertEqual(st, 200, raw)
        gov = json.loads(raw)
        self.assertTrue(len(gov["legal_applicability_matrix"]) >= 6)
        self.assertTrue(len(gov["risk_register"]) >= 6)
        self.assertTrue(len(gov["retention_policies"]) >= 6)

        # Test configurable Grievance Officer contact & policy status review
        st_cfg, _, cfg_raw = invoke_http(
            "PUT",
            "/api/erp/compliance/grievance-contact",
            {"privacy_officer_name": "Principal (Officiating)", "grievance_email": "office@fghss.example.edu.in"},
            {"Cookie": prin_cookie, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_cfg, 200, cfg_raw)
        self.assertTrue(json.loads(cfg_raw)["config"]["configured_by_authority"])

        st_hyg, _, hyg_raw = invoke_http(
            "POST",
            "/api/erp/compliance/retention/run-cleanup",
            {"dry_run": True},
            {"Cookie": prin_cookie, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_hyg, 200, hyg_raw)
        self.assertTrue(json.loads(hyg_raw)["statutory_records_preserved"])

    def test_05_footer_consent_non_prechecked_and_csp_safety(self):
        html = invoke_http("GET", "/")[2].decode("utf-8")
        for sym in (
            'data-legal-open="privacy-policy"',
            'data-legal-open="terms-of-use"',
            'data-legal-open="cookie-policy"',
            'data-legal-open="refund-cancellation"',
            'data-legal-open="accessibility-statement"',
            'data-legal-open="copyright-ip"',
            'data-legal-open="grievance-contact"',
            'data-cookie-prefs="1"',
            'id="reg-f-priv-consent"',
            '/js/erp_legal.js',
        ):
            self.assertIn(sym, html, f"Missing footer/legal markup: {sym}")

        # Consent checkbox must NEVER be pre-checked in HTML
        self.assertIsNone(re.search(r'<input[^>]*id="reg-f-priv-consent"[^>]*checked', html))

        legal_js = invoke_http("GET", "/js/erp_legal.js")[2].decode("utf-8")
        for bad in ("onclick=", "onload=", "onerror=", "eval(", "javascript:"):
            self.assertNotIn(bad, legal_js, f"CSP violation {bad} in erp_legal.js")


if __name__ == "__main__":
    unittest.main()
