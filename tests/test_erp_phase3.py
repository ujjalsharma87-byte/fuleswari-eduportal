"""Automated verification suite for Phase 3: Timetable Integration (Module D & ERP-005)."""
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
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost", "User-Agent: Phase3TestAgent/1.0"]
    for k, v in hdrs.items():
        lines.append(f"{k}: {v}")
    raw_req = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8") + body_bytes

    sock = _InMemorySocket(raw_req)
    app.Handler(sock, ("127.0.0.1", 55003), _DummyServer())
    raw_resp = sock._wfile.getvalue()
    head_part, _, payload = raw_resp.partition(b"\r\n\r\n")
    status_line, _, header_block = head_part.decode("iso-8859-1").partition("\r\n")
    status_code = int(status_line.split(" ")[1])
    parsed_headers = dict(email.message_from_string(header_block).items())
    return status_code, parsed_headers, payload


class ErpPhase3TimetableSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="erp_p3_")
        cls.test_db = os.path.join(cls.tmpdir, "test_tt.db")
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
            erp.ensure_timetable_bridge_schema(conn)
            app.ensure_timings_schema(conn)
            app.sync_timings(conn)

            for uname, pw, role, fname in (
                ("_p3_prin", "Prin@2026", "principal", "P3 Principal"),
                ("_p3_acad", "Acad@2026", "academic", "P3 Academic"),
                ("_p3_aud", "Audit@2026", "auditor", "P3 Auditor"),
            ):
                conn.execute(
                    """INSERT INTO users (username, password_hash, role, full_name, active, wing)
                       VALUES (?, ?, ?, ?, 1, 'all')
                       ON CONFLICT(username) DO UPDATE SET password_hash=excluded.password_hash, role=excluded.role, active=1""",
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

    def test_01_migration_005_and_health_bridge(self):
        with dbm.connect() as conn:
            erp.ensure_timetable_bridge_schema(conn)
            erp.ensure_timetable_bridge_schema(conn)
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
            migs = {r[0] for r in conn.execute("SELECT version FROM schema_migrations").fetchall()}
            self.assertIn("005_erp_timetable_integration", migs)

        ck_acad = self._login("_p3_acad", "Acad@2026", "academic")
        st, _, body = invoke_http("GET", "/api/erp/timetable/health-bridge", headers={"Cookie": ck_acad})
        self.assertEqual(st, 200, body.decode("utf-8"))
        j = json.loads(body.decode("utf-8"))
        self.assertIn("hard_valid", j)
        self.assertIn("summary", j)

    def test_02_erp005_controlled_generate_fresh_optimize_and_fill_empty(self):
        ck_acad = self._login("_p3_acad", "Acad@2026", "academic")

        # 1. Generate Fresh
        st_f, _, b_f = invoke_http(
            "POST", "/api/erp/timetable/generate-controlled",
            {"mode": "fresh"},
            {"Cookie": ck_acad, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_f, 200, b_f.decode("utf-8"))
        jf = json.loads(b_f.decode("utf-8"))
        self.assertEqual(jf["mode"], "fresh")
        self.assertEqual(jf["hard_conflicts"], [])
        self.assertIn("pre_tt_fresh", jf["safety_backup"]["filename"])

        # 2. Optimize Existing
        st_o, _, b_o = invoke_http(
            "POST", "/api/erp/timetable/generate-controlled",
            {"mode": "optimize"},
            {"Cookie": ck_acad, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_o, 200, b_o.decode("utf-8"))
        jo = json.loads(b_o.decode("utf-8"))
        self.assertEqual(jo["mode"], "optimize")
        self.assertEqual(jo["hard_conflicts"], [])

        # 3. Delete 2 slots from one section & verify Fill Empty Slots restores them without modifying others
        with dbm.connect() as conn:
            sample = conn.execute("SELECT id, section_id FROM timetable ORDER BY id LIMIT 2").fetchall()
            target_sid = sample[0]["section_id"]
            other_before = conn.execute(
                "SELECT section_id, day, period, assignment_id FROM timetable WHERE section_id != ? ORDER BY id",
                (target_sid,),
            ).fetchall()
            other_before_set = [(r[0], r[1], r[2], r[3]) for r in other_before]
            for r in sample:
                conn.execute("DELETE FROM timetable WHERE id=?", (r["id"],))
            conn.commit()

        st_e, _, b_e = invoke_http(
            "POST", "/api/erp/timetable/generate-controlled",
            {"mode": "fill_empty", "section_ids": [target_sid]},
            {"Cookie": ck_acad, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_e, 200, b_e.decode("utf-8"))
        je = json.loads(b_e.decode("utf-8"))
        self.assertEqual(je["mode"], "fill_empty")
        self.assertGreaterEqual(je["added_slots"], 1)
        self.assertEqual(je["hard_conflicts"], [])

        with dbm.connect() as conn:
            other_after = conn.execute(
                "SELECT section_id, day, period, assignment_id FROM timetable WHERE section_id != ? ORDER BY id",
                (target_sid,),
            ).fetchall()
            self.assertEqual(other_before_set, [(r[0], r[1], r[2], r[3]) for r in other_after])

    def test_03_inactive_staff_impact_alert_and_substitute_filtering(self):
        ck_prin = self._login("_p3_prin", "Prin@2026", "principal")
        with dbm.connect() as conn:
            row = conn.execute(
                """SELECT sp.id AS staff_id, sp.teacher_id, tt.section_id, tt.day, tt.period
                   FROM erp_staff_profiles sp
                   JOIN timetable tt ON tt.teacher_id = sp.teacher_id
                   WHERE sp.service_status = 'ACTIVE'
                   LIMIT 1"""
            ).fetchone()
            self.assertIsNotNone(row)
            staff_id, tid, sid, day, per = row["staff_id"], row["teacher_id"], row["section_id"], row["day"], row["period"]

        # Mark teacher as ON_LEAVE via Phase 2 staff service event
        st_ev, _, _ = invoke_http(
            "POST", f"/api/erp/staff/{staff_id}/service-event",
            {"event_type": "STATUS_CHANGE", "new_value": "ON_LEAVE", "remarks": "Medical leave"},
            {"Cookie": ck_prin, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_ev, 200)

        # Health bridge flags inactive staff impact
        st_hb, _, b_hb = invoke_http("GET", "/api/erp/timetable/health-bridge", headers={"Cookie": ck_prin})
        self.assertEqual(st_hb, 200)
        alerts = json.loads(b_hb.decode("utf-8"))["inactive_staff_alerts"]
        self.assertTrue(any(a["staff_id"] == staff_id for a in alerts))

        # Substitute recommendations exclude ON_LEAVE teacher
        st_rec, _, b_rec = invoke_http(
            "GET",
            f"/api/erp/timetable/substitutes/recommend?section_id={sid}&day_index={day}&period={per}",
            headers={"Cookie": ck_prin},
        )
        self.assertEqual(st_rec, 200)
        cand_ids = {c["teacher_id"] for c in json.loads(b_rec.decode("utf-8"))["candidates"]}
        self.assertNotIn(tid, cand_ids)

        # Restore teacher to ACTIVE for subsequent tests
        st_res, _, _ = invoke_http(
            "POST", f"/api/erp/staff/{staff_id}/service-event",
            {"event_type": "STATUS_CHANGE", "new_value": "ACTIVE", "remarks": "Returned"},
            {"Cookie": ck_prin, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_res, 200)

    def test_04_substitute_allocation_conflict_guard_and_notifications(self):
        ck_acad = self._login("_p3_acad", "Acad@2026", "academic")
        # Pick a Monday (2026-12-07 is Monday -> weekday 0) slot
        with dbm.connect() as conn:
            slot = conn.execute(
                "SELECT section_id, day, period, teacher_id FROM timetable WHERE day=0 ORDER BY id LIMIT 1"
            ).fetchone()
            self.assertIsNotNone(slot)
            sid, day, per, orig_tid = slot["section_id"], slot["day"], slot["period"], slot["teacher_id"]

            busy_other = conn.execute(
                "SELECT teacher_id FROM timetable WHERE day=? AND period=? AND teacher_id != ? LIMIT 1",
                (day, per, orig_tid),
            ).fetchone()

        st_rec, _, b_rec = invoke_http(
            "GET",
            f"/api/erp/timetable/substitutes/recommend?section_id={sid}&day_index={day}&period={per}&sub_date=2026-12-07",
            headers={"Cookie": ck_acad},
        )
        self.assertEqual(st_rec, 200)
        cands = json.loads(b_rec.decode("utf-8"))["candidates"]
        self.assertGreater(len(cands), 0)
        sub_tid = cands[0]["teacher_id"]

        # Conflict guard: assigning a busy teacher fails with 400
        if busy_other:
            st_bad, _, _ = invoke_http(
                "POST", "/api/erp/timetable/substitutions",
                {
                    "sub_date": "2026-12-07",
                    "day_index": day,
                    "period": per,
                    "section_id": sid,
                    "original_teacher_id": orig_tid,
                    "substitute_teacher_id": busy_other["teacher_id"],
                    "reason": "Conflict check",
                },
                {"Cookie": ck_acad, "X-Requested-With": "fetch"},
            )
            self.assertEqual(st_bad, 400)

        # Valid allocation succeeds & generates notifications + unified schedule overlay
        st_ok, _, b_ok = invoke_http(
            "POST", "/api/erp/timetable/substitutions",
            {
                "sub_date": "2026-12-07",
                "day_index": day,
                "period": per,
                "section_id": sid,
                "original_teacher_id": orig_tid,
                "substitute_teacher_id": sub_tid,
                "reason": "Official duty",
            },
            {"Cookie": ck_acad, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_ok, 200, b_ok.decode("utf-8"))

        st_u, _, b_u = invoke_http(
            "GET", f"/api/erp/timetable/unified?section_id={sid}&day={day}&sub_date=2026-12-07",
            headers={"Cookie": ck_acad},
        )
        self.assertEqual(st_u, 200)
        items_u = json.loads(b_u.decode("utf-8"))["items"]
        self.assertTrue(any(it["period"] == per and it["is_substituted"] and it["substitute_teacher_id"] == sub_tid for it in items_u))

        st_n, _, b_n = invoke_http("GET", "/api/erp/timetable/notifications", headers={"Cookie": ck_acad})
        self.assertEqual(st_n, 200)
        self.assertTrue(any(n["category"] == "SUBSTITUTION" for n in json.loads(b_n.decode("utf-8"))["items"]))

    def test_05_room_stream_subject_reports_and_xlsx_exports(self):
        ck_aud = self._login("_p3_aud", "Audit@2026", "auditor")
        for rtype in ("room", "stream", "subject"):
            st, _, body = invoke_http("GET", f"/api/erp/timetable/reports?type={rtype}", headers={"Cookie": ck_aud})
            self.assertEqual(st, 200, f"Report {rtype} failed")
            j = json.loads(body.decode("utf-8"))
            self.assertEqual(j["report_type"], rtype)
            self.assertGreater(len(j["items"]), 0)

            st_x, _, b_x = invoke_http("GET", f"/api/erp/timetable/reports/export?type={rtype}", headers={"Cookie": ck_aud})
            self.assertEqual(st_x, 200)
            with zipfile.ZipFile(BytesIO(b_x), "r") as zf:
                self.assertIn("xl/workbook.xml", zf.namelist())

    def test_06_auditor_readonly_and_static_csp(self):
        ck_aud = self._login("_p3_aud", "Audit@2026", "auditor")
        st_den, _, _ = invoke_http(
            "POST", "/api/erp/timetable/generate-controlled",
            {"mode": "optimize"},
            {"Cookie": ck_aud, "X-Requested-With": "fetch"},
        )
        self.assertEqual(st_den, 403)

        st_js, h_js, b_js = invoke_http("GET", "/js/erp_timetable.js")
        self.assertEqual(st_js, 200)
        self.assertGreater(len(b_js), 1000)
        self.assertIn("script-src 'self'", h_js.get("Content-Security-Policy") or "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
