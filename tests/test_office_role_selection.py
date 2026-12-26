"""Automated verification suite for Post-Login Specialized Office Role Selection workflow."""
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
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost", "User-Agent: OfficeRoleTest/1.0"]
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


class OfficeRoleSelectionSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="erp_office_roles_")
        cls.test_db = os.path.join(cls.tmpdir, "test_office_roles.db")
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
            erp.ensure_erp_foundation(conn)
            app.ensure_timings_schema(conn)
            app.sync_timings(conn)

            cls.user_ids = {}
            for uname, pw, role, fname in (
                ("_or_prin", "Prin@2026", "principal", "OR Principal"),
                ("_or_acad", "Acad@2026", "academic", "OR Academic"),
                ("_or_teach", "Teach@2026", "teacher", "OR Teacher"),
                ("_or_single_off", "Off@2026", "office", "OR Single Office"),
                ("_or_single_pm", "Pm@2026", "pm_poshan", "OR Single PM POSHAN"),
                ("_or_multi_off", "Multi@2026", "office", "OR Multi Role Office"),
                ("_or_zero_off", "Zero@2026", "office", "OR Zero Role Office"),
                ("_or_super", "Sup@2026", "super_admin", "OR Super Admin"),
            ):
                conn.execute("DELETE FROM users WHERE username=?", (uname,))
                cur = conn.execute(
                    "INSERT INTO users (username, password_hash, role, full_name, teacher_id, active, wing) VALUES (?, ?, ?, ?, NULL, 1, 'all')",
                    (uname, dbm.hash_password(pw), role, fname),
                )
                cls.user_ids[uname] = cur.lastrowid

            actor = {"id": cls.user_ids["_or_super"], "username": "_or_super", "role": "super_admin"}
            erp.set_user_specialized_roles(conn, cls.user_ids["_or_multi_off"], ["office", "pm_poshan", "librarian"], actor)
            erp.set_user_specialized_roles(conn, cls.user_ids["_or_zero_off"], [], actor)
            conn.commit()

    @classmethod
    def tearDownClass(cls):
        dbm.DB_PATH = cls.orig_db_path
        db_health.BACKUP_DIR = cls.orig_bkp_dir
        gc.collect()
        shutil.rmtree(cls.tmpdir, ignore_errors=True)

    def _login(self, username: str, password: str, role: str) -> tuple[str, dict]:
        st, hdrs, raw = invoke_http(
            "POST",
            "/api/login",
            {"username": username, "password": password, "role": role},
            {"X-Requested-With": "fetch"},
        )
        self.assertEqual(st, 200, f"Login failed for {username}: {raw!r}")
        cookie = hdrs["Set-Cookie"].split(";", 1)[0]
        return cookie, json.loads(raw)["user"]

    def test_01_primary_roles_route_directly_and_cannot_open_office_role_page(self):
        for uname, pw, role in (
            ("_or_prin", "Prin@2026", "principal"),
            ("_or_acad", "Acad@2026", "academic"),
            ("_or_teach", "Teach@2026", "teacher"),
        ):
            cookie, user = self._login(uname, pw, role)
            self.assertEqual(user["role"], role)
            self.assertFalse(user["office_portal_entry"])

            st, _, raw = invoke_http("GET", "/api/erp/office-roles", headers={"Cookie": cookie})
            self.assertEqual(st, 403, f"{role} should be blocked from /api/erp/office-roles: {raw!r}")

            st_sel, _, _ = invoke_http(
                "POST",
                "/api/erp/office-roles/select",
                {"role_code": "pm_poshan"},
                {"Cookie": cookie, "X-Requested-With": "fetch"},
            )
            self.assertEqual(st_sel, 403)

    def test_02_office_single_role_returns_only_assigned_role_and_isolates_others(self):
        cookie, user = self._login("_or_single_pm", "Pm@2026", "office")
        self.assertTrue(user["office_portal_entry"])
        self.assertEqual([r["role_code"] for r in user["assigned_office_roles"]], ["pm_poshan"])

        st, _, raw = invoke_http("GET", "/api/erp/office-roles", headers={"Cookie": cookie})
        self.assertEqual(st, 200)
        roles = json.loads(raw)["roles"]
        self.assertEqual([r["role_code"] for r in roles], ["pm_poshan"])
        self.assertEqual(roles[0]["role_label"], "PM POSHAN")

        # Unauthorized role escalation attempt -> 403 + DENIED audit log
        st_bad, _, _ = invoke_http(
            "POST",
            "/api/erp/office-roles/select",
            {"role_code": "super_admin"},
            {"Cookie": cookie, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_bad, 403)

        # Valid selection -> opens erp-pm-poshan, blocks unauthorized finance endpoint
        st_ok, _, raw_ok = invoke_http(
            "POST",
            "/api/erp/office-roles/select",
            {"role_code": "pm_poshan"},
            {"Cookie": cookie, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_ok, 200, raw_ok)
        sel_data = json.loads(raw_ok)
        self.assertEqual(sel_data["target_route"], "erp-pm-poshan")
        self.assertEqual(sel_data["user"]["role"], "pm_poshan")

        st_pm, _, _ = invoke_http("GET", "/api/erp/pm-poshan/dashboard", headers={"Cookie": cookie})
        self.assertEqual(st_pm, 200)
        st_fin, _, _ = invoke_http("GET", "/api/erp/finance/overview", headers={"Cookie": cookie})
        self.assertEqual(st_fin, 403)

    def test_03_office_multiple_roles_selection_and_backend_permission_switching(self):
        cookie, user = self._login("_or_multi_off", "Multi@2026", "office")
        self.assertTrue(user["office_portal_entry"])
        codes = [r["role_code"] for r in user["assigned_office_roles"]]
        self.assertEqual(codes, ["office", "pm_poshan", "librarian"])

        # Select librarian -> library permitted, finance denied
        st, _, raw = invoke_http(
            "POST",
            "/api/erp/office-roles/select",
            {"role_code": "librarian"},
            {"Cookie": cookie, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st, 200, raw)
        self.assertEqual(json.loads(raw)["target_route"], "erp-library")

        st_lib, _, _ = invoke_http("GET", "/api/erp/library/books", headers={"Cookie": cookie})
        self.assertEqual(st_lib, 200)
        st_fin, _, _ = invoke_http("GET", "/api/erp/finance/overview", headers={"Cookie": cookie})
        self.assertEqual(st_fin, 403)

        # Cannot select unassigned role even if user has multiple others
        st_esc, _, _ = invoke_http(
            "POST",
            "/api/erp/office-roles/select",
            {"role_code": "super_admin"},
            {"Cookie": cookie, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_esc, 403)

        # Switch back cleanly via /clear -> office_portal_entry true again in /api/me
        st_clr, _, _ = invoke_http("POST", "/api/erp/office-roles/clear", {}, {"Cookie": cookie, "X-Requested-With": "fetch"})
        self.assertEqual(st_clr, 200)
        st_me, _, raw_me = invoke_http("GET", "/api/me", headers={"Cookie": cookie})
        self.assertEqual(st_me, 200)
        self.assertTrue(json.loads(raw_me)["user"]["office_portal_entry"])

    def test_04_office_zero_assigned_roles_blocked_with_warning_state(self):
        cookie, user = self._login("_or_zero_off", "Zero@2026", "office")
        self.assertTrue(user["office_portal_entry"])
        self.assertEqual(user["assigned_office_roles"], [])

        st, _, raw = invoke_http("GET", "/api/erp/office-roles", headers={"Cookie": cookie})
        self.assertEqual(st, 200)
        self.assertEqual(json.loads(raw)["roles"], [])

        st_sel, _, _ = invoke_http(
            "POST",
            "/api/erp/office-roles/select",
            {"role_code": "office"},
            {"Cookie": cookie, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_sel, 403)

        st_dash, _, _ = invoke_http("GET", "/api/erp/finance/overview", headers={"Cookie": cookie})
        self.assertEqual(st_dash, 403)

    def test_05_logout_terminates_session_and_invalid_credentials_rejected(self):
        st_bad, _, _ = invoke_http(
            "POST",
            "/api/login",
            {"username": "_or_single_off", "password": "WrongPassword!9", "role": "office"},
            {"X-Requested-With": "fetch"},
        )
        self.assertEqual(st_bad, 401)

        # Principal cannot log in via Office portal tab
        st_mis, _, _ = invoke_http(
            "POST",
            "/api/login",
            {"username": "_or_prin", "password": "Prin@2026", "role": "office"},
            {"X-Requested-With": "fetch"},
        )
        self.assertEqual(st_mis, 403)

        cookie, _ = self._login("_or_single_off", "Off@2026", "office")
        st_out, _, _ = invoke_http("POST", "/api/logout", {}, {"Cookie": cookie, "X-Requested-With": "fetch"})
        self.assertEqual(st_out, 200)

        st_me, _, _ = invoke_http("GET", "/api/me", headers={"Cookie": cookie})
        self.assertEqual(st_me, 401)
        st_or, _, _ = invoke_http("GET", "/api/erp/office-roles", headers={"Cookie": cookie})
        self.assertEqual(st_or, 401)

    def test_06_login_html_has_no_specialized_dropdown_and_includes_office_role_view(self):
        st, _, html_raw = invoke_http("GET", "/")
        self.assertEqual(st, 200)
        html = html_raw.decode("utf-8")
        self.assertNotIn("role-extra-select", html)
        self.assertNotIn("role-extra-wrap", html)
        import re
        plain_text = re.sub(r"<[^>]+>", "", html)
        self.assertIn('id="office-role-view"', html)
        self.assertIn("Welcome to Office Administration", plain_text)
        self.assertIn("Select your administrative role to continue.", plain_text)
        self.assertIn('id="orv-speech-bubble"', html)
        self.assertIn('id="orv-motion-btn"', html)
        self.assertIn("orv-trust-strip", html)
        self.assertIn("No administrative roles have been assigned to your account. Please contact the system administrator.", html)

        st_js, _, js_raw = invoke_http("GET", "/js/app.js")
        self.assertEqual(st_js, 200)
        js = js_raw.decode("utf-8")
        self.assertNotIn("role-extra-select", js)
        self.assertIn("showOfficeRoleSelection", js)
        self.assertIn("topbar-office-roles-btn", html)
        self.assertIn("openEditOfficeRolesModal", js)
        for bad in ("onclick=", "onload=", "onerror=", "eval("):
            self.assertNotIn(bad, js)

    def test_07_preselection_isolation_and_immediate_revocation(self):
        # _or_single_off has base_role='office'; assign ONLY ['pm_poshan'] (removing 'office')
        sup_cookie, _ = self._login("_or_super", "Sup@2026", "office")
        st_adm_sel, _, _ = invoke_http(
            "POST",
            "/api/erp/office-roles/select",
            {"role_code": "super_admin"},
            {"Cookie": sup_cookie, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_adm_sel, 200)

        off_uid = self.user_ids["_or_single_off"]
        try:
            st_put, _, raw_put = invoke_http(
                "PUT",
                f"/api/erp/users/{off_uid}/office-roles",
                {"role_codes": ["pm_poshan"]},
                {"Cookie": sup_cookie, "X-Requested-With": "fetch"},
            )
            self.assertEqual(st_put, 200, raw_put)
            self.assertEqual([r["role_code"] for r in json.loads(raw_put)["assigned_office_roles"]], ["pm_poshan"])

            off_cookie, off_user = self._login("_or_single_off", "Off@2026", "office")
            self.assertTrue(off_user["office_portal_entry"])
            self.assertEqual(off_user["permissions"], {})

            # Before selecting a role, Office user cannot access finance OR pm_poshan endpoints
            st_pre_fin, _, _ = invoke_http("GET", "/api/erp/finance/overview", headers={"Cookie": off_cookie})
            self.assertEqual(st_pre_fin, 403)
            st_pre_pm, _, _ = invoke_http("GET", "/api/erp/pm-poshan/dashboard", headers={"Cookie": off_cookie})
            self.assertEqual(st_pre_pm, 403)

            # Selecting assigned role unlocks PM POSHAN
            st_sel, _, _ = invoke_http(
                "POST",
                "/api/erp/office-roles/select",
                {"role_code": "pm_poshan"},
                {"Cookie": off_cookie, "X-Requested-With": "fetch"},
            )
            self.assertEqual(st_sel, 200)
            st_pm, _, _ = invoke_http("GET", "/api/erp/pm-poshan/dashboard", headers={"Cookie": off_cookie})
            self.assertEqual(st_pm, 200)

            # Admin immediately switches user's assigned roles to ['librarian'] -> active PM POSHAN session is revoked immediately
            st_upd, _, _ = invoke_http(
                "PUT",
                f"/api/erp/users/{off_uid}/office-roles",
                {"role_codes": ["librarian"]},
                {"Cookie": sup_cookie, "X-Requested-With": "fetch"},
            )
            self.assertEqual(st_upd, 200)

            st_pm_after, _, _ = invoke_http("GET", "/api/erp/pm-poshan/dashboard", headers={"Cookie": off_cookie})
            self.assertEqual(st_pm_after, 403)
            st_me_after, _, raw_me_after = invoke_http("GET", "/api/me", headers={"Cookie": off_cookie})
            self.assertEqual(st_me_after, 200)
            me_data = json.loads(raw_me_after)["user"]
            self.assertTrue(me_data["office_portal_entry"])
            self.assertEqual([r["role_code"] for r in me_data["assigned_office_roles"]], ["librarian"])
        finally:
            invoke_http(
                "PUT",
                f"/api/erp/users/{off_uid}/office-roles",
                {"role_codes": ["office"]},
                {"Cookie": sup_cookie, "X-Requested-With": "fetch"},
            )

    def test_08_admin_user_office_roles_api_and_superadmin_guard(self):
        prin_cookie, _ = self._login("_or_prin", "Prin@2026", "principal")
        sup_cookie, _ = self._login("_or_super", "Sup@2026", "office")
        invoke_http(
            "POST",
            "/api/erp/office-roles/select",
            {"role_code": "super_admin"},
            {"Cookie": sup_cookie, "X-Requested-With": "fetch"},
        )

        st_list, _, raw_list = invoke_http("GET", "/api/users", headers={"Cookie": prin_cookie})
        self.assertEqual(st_list, 200)
        users_items = json.loads(raw_list)["items"]
        multi_row = next(u for u in users_items if u["username"] == "_or_multi_off")
        self.assertEqual([r["role_code"] for r in multi_row["assigned_office_roles"]], ["office", "pm_poshan", "librarian"])

        # Principal can update Office roles (office + pm_poshan + librarian + auditor)
        off_uid = self.user_ids["_or_single_off"]
        st_p_ok, _, raw_p_ok = invoke_http(
            "PUT",
            f"/api/erp/users/{off_uid}/office-roles",
            {"role_codes": ["office", "pm_poshan", "librarian"]},
            {"Cookie": prin_cookie, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_p_ok, 200, raw_p_ok)

        # Principal cannot assign super_admin
        st_p_esc, _, _ = invoke_http(
            "PUT",
            f"/api/erp/users/{off_uid}/office-roles",
            {"role_codes": ["office", "super_admin"]},
            {"Cookie": prin_cookie, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_p_esc, 403)

        # Super Admin can revoke all roles cleanly and restore ['office']
        st_clr, _, raw_clr = invoke_http(
            "PUT",
            f"/api/erp/users/{off_uid}/office-roles",
            {"role_codes": []},
            {"Cookie": sup_cookie, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_clr, 200)
        self.assertEqual(json.loads(raw_clr)["assigned_office_roles"], [])
        invoke_http(
            "PUT",
            f"/api/erp/users/{off_uid}/office-roles",
            {"role_codes": ["office"]},
            {"Cookie": sup_cookie, "X-Requested-With": "fetch"},
        )

    def test_09_office_role_selection_route_mapping_and_multi_role_isolation(self):
        # /office/role-selection must serve SPA HTML with no-store static headers
        st_html, hdrs_html, raw_html = invoke_http("GET", "/office/role-selection")
        self.assertEqual(st_html, 200)
        self.assertIn("no-store", hdrs_html.get("Cache-Control", ""))
        self.assertIn('id="office-role-view"', raw_html.decode("utf-8"))

        # Multi-role Office user is blocked from dashboard APIs until selecting an explicit role
        cookie, login_user = self._login("_or_multi_off", "Multi@2026", "office")
        self.assertTrue(login_user["office_portal_entry"])
        self.assertEqual(login_user["permissions"], {})

        st_pre_fin, _, _ = invoke_http("GET", "/api/erp/finance/overview", headers={"Cookie": cookie})
        self.assertEqual(st_pre_fin, 403)
        st_pre_lib, _, _ = invoke_http("GET", "/api/erp/library/books", headers={"Cookie": cookie})
        self.assertEqual(st_pre_lib, 403)

        # GET /api/erp/office-roles preserves user.office_portal_entry & includes dashboard_url + permitted_modules
        st_or, _, raw_or = invoke_http("GET", "/api/erp/office-roles", headers={"Cookie": cookie})
        self.assertEqual(st_or, 200)
        or_data = json.loads(raw_or)
        self.assertTrue(or_data["user"]["office_portal_entry"])
        self.assertEqual(len(or_data["user"]["assigned_office_roles"]), 3)
        for r in or_data["roles"]:
            self.assertEqual(r["dashboard_url"], f"/#/{r['target_route']}")
            self.assertGreaterEqual(len(r["permitted_modules"]), 1)

        # Verify every role in OFFICE_PORTAL_ROLES maps to a defined route and permitted modules
        for rc in erp.OFFICE_PORTAL_ROLES:
            icon, target = erp.foundation.OFFICE_ROLE_UI_META[rc]
            self.assertTrue(bool(icon) and bool(target))

        # Selecting 'office' unlocks Finance (and returns dashboard_url), selecting 'librarian' unlocks Library
        st_sel_off, _, raw_sel_off = invoke_http(
            "POST",
            "/api/erp/office-roles/select",
            {"role_code": "office"},
            {"Cookie": cookie, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_sel_off, 200)
        self.assertEqual(json.loads(raw_sel_off)["dashboard_url"], "/#/dashboard")
        self.assertEqual(invoke_http("GET", "/api/erp/finance/overview", headers={"Cookie": cookie})[0], 200)
        self.assertEqual(invoke_http("GET", "/api/erp/library/books", headers={"Cookie": cookie})[0], 403)

    def test_10_pm_poshan_role_icon_description_and_persistence_across_relogin(self):
        # Verify PM POSHAN definition matches requested title, description, meal icon & dashboard route
        with dbm.connect() as conn:
            erp.ensure_erp_foundation(conn)
            pm_row = conn.execute(
                "SELECT role_code, role_label, description FROM erp_roles WHERE role_code='pm_poshan'"
            ).fetchone()
            self.assertIsNotNone(pm_row)
            self.assertEqual(pm_row["role_label"], "PM POSHAN")
            self.assertEqual(
                pm_row["description"],
                "PM POSHAN meal management, daily meal records, beneficiary records, stock registers, fund records and reports.",
            )
            self.assertEqual(erp.foundation.OFFICE_ROLE_UI_META["pm_poshan"], ("meal", "erp-pm-poshan"))

        # Default starter 'office' account gets both Office Staff and PM POSHAN on clean seeded databases
        with dbm.connect() as conn:
            conn.execute("DELETE FROM users WHERE username='_or_seeded_office'")
            uid = conn.execute(
                "INSERT INTO users (username, password_hash, role, full_name, active, wing) VALUES ('office', ?, 'office', 'Starter Office', 1, 'all') "
                "ON CONFLICT(username) DO UPDATE SET role='office'",
                (dbm.hash_password("OffSeed@2026"),),
            ).lastrowid
            row = conn.execute("SELECT id, role FROM users WHERE LOWER(username)='office'").fetchone()
            conn.execute("DELETE FROM schema_migrations WHERE version='016_pm_poshan_office_roles'")
            conn.execute("DELETE FROM erp_user_specialized_roles WHERE user_id=?", (row["id"],))
            conn.commit()
            erp.ensure_erp_foundation(conn)
            assigned_seed = erp.get_user_assigned_office_roles(conn, row["id"], "office")
            seed_codes = [r["role_code"] for r in assigned_seed]
            self.assertIn("office", seed_codes)
            self.assertIn("pm_poshan", seed_codes)

        # Assign PM POSHAN to _or_single_off -> persists across logout and re-login & opens PM POSHAN dashboard
        prin_cookie, _ = self._login("_or_prin", "Prin@2026", "principal")
        off_uid = self.user_ids["_or_single_off"]
        try:
            st_set, _, raw_set = invoke_http(
                "PUT",
                f"/api/erp/users/{off_uid}/office-roles",
                {"role_codes": ["office", "pm_poshan"]},
                {"Cookie": prin_cookie, "X-Requested-With": "fetch"},
            )
            self.assertEqual(st_set, 200, raw_set)

            c1, u1 = self._login("_or_single_off", "Off@2026", "office")
            self.assertEqual([r["role_code"] for r in u1["assigned_office_roles"]], ["office", "pm_poshan"])
            invoke_http("POST", "/api/logout", {}, {"Cookie": c1, "X-Requested-With": "fetch"})

            # Re-login verifies persistence in DB
            c2, u2 = self._login("_or_single_off", "Off@2026", "office")
            self.assertEqual([r["role_code"] for r in u2["assigned_office_roles"]], ["office", "pm_poshan"])

            # Selecting PM POSHAN authorizes and routes to /#/erp-pm-poshan
            st_sel, _, raw_sel = invoke_http(
                "POST",
                "/api/erp/office-roles/select",
                {"role_code": "pm_poshan"},
                {"Cookie": c2, "X-Requested-With": "fetch"},
            )
            self.assertEqual(st_sel, 200, raw_sel)
            sel_data = json.loads(raw_sel)
            self.assertEqual(sel_data["target_route"], "erp-pm-poshan")
            self.assertEqual(sel_data["dashboard_url"], "/#/erp-pm-poshan")
            self.assertEqual(invoke_http("GET", "/api/erp/pm-poshan/dashboard", headers={"Cookie": c2})[0], 200)
        finally:
            invoke_http(
                "PUT",
                f"/api/erp/users/{off_uid}/office-roles",
                {"role_codes": ["office"]},
                {"Cookie": prin_cookie, "X-Requested-With": "fetch"},
            )

    def test_11_eight_office_modules_route_override_rbac_and_notifications(self):
        # Verify GET /api/erp/office-roles includes notifications/unread_count and target_route RBAC enforcement
        cookie, user = self._login("_or_multi_off", "Multi@2026", "office")
        st_or, _, raw_or = invoke_http("GET", "/api/erp/office-roles", headers={"Cookie": cookie})
        self.assertEqual(st_or, 200, raw_or)
        or_data = json.loads(raw_or)
        self.assertIn("notifications", or_data)
        self.assertIn("unread_count", or_data)

        # Office role can directly target permitted module routes (e.g. erp-finance, erp-academics, erp-staff, students-import, erp-comm)
        for route in ("dashboard", "erp-academics", "students-import", "erp-staff", "erp-finance", "erp-office", "erp-comm"):
            st_ok, _, raw_ok = invoke_http(
                "POST",
                "/api/erp/office-roles/select",
                {"role_code": "office", "target_route": route},
                {"Cookie": cookie, "X-Requested-With": "fetch"},
            )
            self.assertEqual(st_ok, 200, f"{route} failed: {raw_ok}")
            self.assertEqual(json.loads(raw_ok)["target_route"], route)
            invoke_http("POST", "/api/erp/office-roles/clear", {}, {"Cookie": cookie, "X-Requested-With": "fetch"})

        # Unauthorized target_route override must be blocked with 403 (pm_poshan cannot open erp-finance)
        st_blk, _, _ = invoke_http(
            "POST",
            "/api/erp/office-roles/select",
            {"role_code": "pm_poshan", "target_route": "erp-finance"},
            {"Cookie": cookie, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_blk, 403)
        st_unk, _, _ = invoke_http(
            "POST",
            "/api/erp/office-roles/select",
            {"role_code": "office", "target_route": "nonexistent-route"},
            {"Cookie": cookie, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_unk, 403)

    def test_12_office_and_principal_pm_poshan_access_and_unauthorised_blocked(self):
        # 1. Office user with ONLY 'office' role (e.g. production UJJAL877) must unlock PM POSHAN card & APIs
        with dbm.connect() as conn:
            conn.execute("DELETE FROM users WHERE username='_or_only_off'")
            uid = conn.execute(
                "INSERT INTO users (username, password_hash, role, full_name, active, wing) VALUES ('_or_only_off', ?, 'office', 'Only Office Staff', 1, 'all')",
                (dbm.hash_password("Only@2026"),),
            ).lastrowid
            sup = dict(conn.execute("SELECT * FROM users WHERE username='_or_prin'").fetchone())
            erp.set_user_specialized_roles(conn, uid, ["office"], sup, ip="test")

        try:
            c_off, u_off = self._login("_or_only_off", "Only@2026", "office")
            self.assertEqual([r["role_code"] for r in u_off["assigned_office_roles"]], ["office"])
            self.assertIn("pm_poshan", u_off["assigned_office_roles"][0]["permitted_modules"])

            st_sel, _, raw_sel = invoke_http(
                "POST",
                "/api/erp/office-roles/select",
                {"role_code": "office", "target_route": "erp-pm-poshan"},
                {"Cookie": c_off, "X-Requested-With": "fetch"},
            )
            self.assertEqual(st_sel, 200, raw_sel)
            self.assertEqual(json.loads(raw_sel)["target_route"], "erp-pm-poshan")
            self.assertEqual(invoke_http("GET", "/api/erp/pm-poshan/dashboard", headers={"Cookie": c_off})[0], 200)
            self.assertEqual(invoke_http("GET", "/api/erp/pm-poshan/balances", headers={"Cookie": c_off})[0], 200)

            # 2. Principal can access PM POSHAN directly
            c_prin, _ = self._login("_or_prin", "Prin@2026", "principal")
            self.assertEqual(invoke_http("GET", "/api/erp/pm-poshan/dashboard", headers={"Cookie": c_prin})[0], 200)

            # 3. Unauthorised roles (teacher, academic, librarian) stay blocked with 403
            c_acad, _ = self._login("_or_acad", "Acad@2026", "academic")
            self.assertEqual(invoke_http("GET", "/api/erp/pm-poshan/dashboard", headers={"Cookie": c_acad})[0], 403)
            c_tch, _ = self._login("_or_teach", "Teach@2026", "teacher")
            self.assertEqual(invoke_http("GET", "/api/erp/pm-poshan/dashboard", headers={"Cookie": c_tch})[0], 403)
        finally:
            with dbm.connect() as conn:
                conn.execute("DELETE FROM users WHERE username='_or_only_off'")


if __name__ == "__main__":
    unittest.main()
