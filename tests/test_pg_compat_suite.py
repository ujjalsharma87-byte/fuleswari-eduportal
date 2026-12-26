"""Unit & compatibility tests for the SQLite-to-Supabase Postgres dual-backend layer."""
from __future__ import annotations

import datetime
import decimal
import json
import os
import sqlite3
import sys
import unittest

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import app as portal_app
import database as dbm
from erp import pg_compat


class _FakeInfo:
    def __init__(self, status: int = 0) -> None:
        self.transaction_status = status


class _FakeDiag:
    def __init__(self, constraint_name: str = "", message_detail: str = "") -> None:
        self.constraint_name = constraint_name
        self.message_detail = message_detail


class _FakeUniqueViolation(Exception):
    sqlstate = "23505"

    def __init__(self, msg: str, constraint_name: str = "") -> None:
        super().__init__(msg)
        self.diag = _FakeDiag(constraint_name=constraint_name)


class _FakeRawCursor:
    def __init__(self, conn: _FakeRawConnection) -> None:
        self.conn = conn
        self.description = None
        self.rowcount = 0
        self._queue: list[tuple] = []

    def execute(self, sql: str, params=None) -> None:
        self.conn.executed.append((sql, params))
        if self.conn.next_error is not None:
            err = self.conn.next_error
            self.conn.next_error = None
            raise err
        if not sql.lstrip().upper().startswith("SET LOCAL"):
            self.conn.info.transaction_status = 2
        if callable(self.conn.responder):
            desc, rows, rc = self.conn.responder(sql, params)
            self.description = desc
            self._queue = list(rows)
            self.rowcount = rc
            return
        self.description = None
        self._queue = []
        self.rowcount = 1

    def fetchone(self):
        return self._queue.pop(0) if self._queue else None

    def fetchall(self):
        out = list(self._queue)
        self._queue = []
        return out

    def close(self) -> None:
        pass


class _FakeRawConnection:
    def __init__(self, responder=None) -> None:
        self.info = _FakeInfo(0)
        self.executed: list[tuple[str, object]] = []
        self.commits = 0
        self.rollbacks = 0
        self.closed = False
        self.responder = responder
        self.next_error: Exception | None = None

    def cursor(self) -> _FakeRawCursor:
        return _FakeRawCursor(self)

    def commit(self) -> None:
        self.commits += 1
        self.info.transaction_status = 0

    def rollback(self) -> None:
        self.rollbacks += 1
        self.info.transaction_status = 0

    def close(self) -> None:
        self.closed = True


class _FakePool:
    def __init__(self) -> None:
        self.returned: list[_FakeRawConnection] = []

    def putconn(self, raw) -> None:
        self.returned.append(raw)


class PgCompatTranslatorTests(unittest.TestCase):
    def test_qmark_escaping_preserves_quotes_and_like_percent(self) -> None:
        t = pg_compat.translate_sql(
            "SELECT * FROM users WHERE username LIKE '%' || ? || '%' AND note != '?'",
            ("ujjal",),
        )
        self.assertEqual(t.kind, "SQL")
        self.assertEqual(t.params, ("ujjal",))
        self.assertEqual(
            t.sql,
            "SELECT * FROM users WHERE username LIKE '%%' || %s || '%%' AND note != '?'",
        )

    def test_named_params_preserve_postgres_casts(self) -> None:
        t = pg_compat.translate_sql(
            "SELECT * FROM logs WHERE created_at >= :since::timestamptz AND actor = :actor",
            {"since": "2026-12-01", "actor": "ujjal"},
        )
        self.assertEqual(t.kind, "SQL")
        self.assertTrue(t.used_named_params)
        self.assertIn("%(since)s::timestamptz", t.sql)
        self.assertIn("%(actor)s", t.sql)

    def test_insert_or_ignore_and_replace_translations(self) -> None:
        ins_ign = pg_compat.translate_sql(
            "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
            ("k1", "v1"),
        )
        self.assertEqual(
            ins_ign.sql,
            "INSERT INTO settings (key, value) VALUES (%s, %s) ON CONFLICT DO NOTHING",
        )
        self.assertIsNone(ins_ign.returning_pk)

        ins_rep = pg_compat.translate_sql(
            "INSERT OR REPLACE INTO v2_teacher_unavailability (teacher_id, day, period, reason) VALUES (?,?,?,?)",
            (5, 1, 2, "Leave"),
        )
        self.assertEqual(
            ins_rep.sql,
            "INSERT INTO v2_teacher_unavailability (teacher_id, day, period, reason) VALUES (%s,%s,%s,%s) "
            "ON CONFLICT (teacher_id, day, period) DO UPDATE SET reason = EXCLUDED.reason RETURNING id",
        )
        self.assertEqual(ins_rep.returning_pk, "id")

    def test_sqlite_functions_and_group_concat(self) -> None:
        t = pg_compat.translate_sql(
            "SELECT COUNT(*), GROUP_CONCAT(DISTINCT c.name || ' - ' || s.name), "
            "GROUP_CONCAT(u.username, ' | ') "
            "FROM sessions WHERE expires_at > strftime('%s','now') AND d = date('now') AND lbl = 'date(''now'')'"
        )
        self.assertIn("string_agg(DISTINCT (c.name || ' - ' || s.name)::text, ',')", t.sql)
        self.assertIn("string_agg((u.username)::text, ' | ')", t.sql)
        self.assertIn("FLOOR(EXTRACT(EPOCH FROM NOW()))::bigint", t.sql)
        self.assertIn("CURRENT_DATE::text", t.sql)
        self.assertIn("'date(''now'')'", t.sql)

    def test_sqlite_master_and_pragma_classification(self) -> None:
        p1 = pg_compat.translate_sql("PRAGMA table_info(subjects)")
        self.assertEqual(p1.kind, "PRAGMA_TABLE_INFO")
        self.assertEqual(p1.target_table, "subjects")

        p2 = pg_compat.translate_sql("SELECT sql FROM sqlite_master WHERE type='table' AND name='users'")
        self.assertEqual(p2.kind, "SQLITE_MASTER_SQL")
        self.assertEqual(p2.target_table, "users")

        p3 = pg_compat.translate_sql("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", ("erp_staff_profiles",))
        self.assertEqual(p3.kind, "SQL")
        self.assertIn("information_schema.tables", p3.sql)
        self.assertIn("table_name = %s", p3.sql)

    def test_lastrowid_pk_mapping(self) -> None:
        t_std = pg_compat.translate_sql("INSERT INTO classes (name) VALUES (?)", ("Class XI",))
        self.assertEqual(t_std.returning_pk, "id")
        self.assertTrue(t_std.sql.endswith("RETURNING id"))

        t_custom = pg_compat.translate_sql(
            "INSERT INTO hs_section_meta (section_id, room_no) VALUES (?, ?)",
            (1, "101"),
        )
        self.assertEqual(t_custom.returning_pk, "section_id")
        self.assertTrue(t_custom.sql.endswith("RETURNING section_id"))


class PgCompatRuntimeTests(unittest.TestCase):
    def test_pg_row_matches_sqlite_row_ergonomics(self) -> None:
        row = pg_compat.PgRow(
            ["id", "username", "created_at", "dob", "score"],
            [
                4,
                "ujjal",
                datetime.datetime(2026, 12, 25, 10, 30, 0, tzinfo=datetime.timezone.utc),
                datetime.date(1987, 7, 30),
                decimal.Decimal("98.5"),
            ],
        )
        self.assertEqual(row[0], 4)
        self.assertEqual(row["ID"], 4)
        self.assertEqual(row["username"], "ujjal")
        self.assertEqual(row["created_at"], "2026-12-25 10:30:00")
        self.assertEqual(row["dob"], "1987-07-30")
        self.assertEqual(row["score"], 98.5)
        d = dict(row)
        self.assertEqual(d["username"], "ujjal")
        self.assertEqual(len(row), 5)
        uid, uname, _, _, _ = row
        self.assertEqual((uid, uname), (4, "ujjal"))

    def test_pool_kwargs_enforce_supavisor_transaction_mode(self) -> None:
        cfg = pg_compat.build_pool_kwargs(
            "postgres://postgres.bkeduaywjxkirnocckpc:secret@aws-0-eu-central-1.pooler.supabase.com:6543/postgres"
        )
        self.assertTrue(cfg["conninfo"].startswith("postgresql://"))
        self.assertIn("sslmode=require", cfg["conninfo"])
        self.assertIsNone(cfg["kwargs"]["prepare_threshold"])
        self.assertFalse(cfg["kwargs"]["autocommit"])
        self.assertIn("statement_timeout=", cfg["kwargs"]["options"])
        self.assertGreaterEqual(cfg["max_size"], cfg["min_size"])

    def test_bind_rls_context_issues_local_role_and_exact_gucs(self) -> None:
        raw = _FakeRawConnection()
        pool = _FakePool()
        conn = pg_compat.PgCompatConnection(raw, pool=pool)
        dbm.bind_rls_context(
            conn,
            {
                "id": 6,
                "role": "pm_poshan",
                "base_role": "office",
                "selected_office_role": "pm_poshan",
                "teacher_id": None,
            },
        )
        self.assertEqual(raw.executed[0][0], "SET LOCAL ROLE eduportal_app")
        self.assertIn("app.office_roles", raw.executed[1][0])
        self.assertEqual(raw.executed[1][1], ("6", "pm_poshan", "", "", "office,pm_poshan"))

        conn.close()
        self.assertEqual(raw.rollbacks, 1)
        self.assertIn(raw, pool.returned)

    def test_lastrowid_returning_and_integrity_error_wrapping(self) -> None:
        def responder(sql, params):
            if "RETURNING id" in sql:
                return ([("id",)], [(42,)], 1)
            return None, [], 1

        raw = _FakeRawConnection(responder=responder)
        conn = pg_compat.PgCompatConnection(raw)
        cur = conn.execute("INSERT INTO classes (name, description) VALUES (?, ?)", ("Class X", "Secondary"))
        self.assertEqual(cur.lastrowid, 42)
        self.assertEqual(conn.total_changes, 1)

        raw.next_error = _FakeUniqueViolation(
            'duplicate key value violates unique constraint "users_username_key"',
            constraint_name="users_username_key",
        )
        with self.assertRaises(sqlite3.IntegrityError) as ctx:
            conn.execute("INSERT INTO users (username, password_hash, role, full_name) VALUES (?,?,?,?)", ("ujjal", "h", "principal", "Ujjal"))
        self.assertEqual(portal_app.friendly_integrity(ctx.exception), "That username is already taken.")

    def test_sqlite_backend_remains_active_without_database_url(self) -> None:
        prev = os.environ.pop("DATABASE_URL", None)
        try:
            self.assertFalse(dbm.is_postgres())
        finally:
            if prev is not None:
                os.environ["DATABASE_URL"] = prev

    def test_round_two_args_rewritten_for_postgres(self) -> None:
        t = pg_compat.translate_sql(
            "SELECT ROUND(AVG(m.total_marks), 2) AS avg_marks, "
            "ROUND(SUM(COALESCE(qty_in, 0) - COALESCE(qty_out, 0)), 2) AS closing_qty "
            "FROM erp_exam_marks"
        )
        self.assertIn("ROUND((AVG(m.total_marks))::numeric, 2)", t.sql)
        self.assertIn("ROUND((SUM(COALESCE(qty_in, 0) - COALESCE(qty_out, 0)))::numeric, 2)", t.sql)

    def test_postgres_backup_restore_guards_raise_clean_value_error(self) -> None:
        from erp import deployment_qa, foundation

        raw = _FakeRawConnection()
        conn = pg_compat.PgCompatConnection(raw)
        with self.assertRaises(ValueError):
            foundation.restore_backup(conn, "school_dummy.db", {"id": 1}, "test restore")
        with self.assertRaises(ValueError):
            deployment_qa.restore_full_recovery_bundle(conn, "full_dummy.zip", {"id": 1}, "test restore")

    def test_class9_export_without_ix_sections_raises_value_error(self) -> None:
        import class9_engine

        c = sqlite3.connect(":memory:")
        c.row_factory = sqlite3.Row
        c.executescript(dbm.SCHEMA)
        portal_app.ensure_timings_schema(c)
        with self.assertRaises(ValueError):
            class9_engine.export_ix_workbook(c, 1)
        c.close()

    def test_migration_manifest_and_chunks_integrity(self) -> None:
        manifest_path = os.path.join(ROOT_DIR, "migrations", "postgres", "data_batches", "manifest.json")
        if not os.path.isfile(manifest_path):
            self.skipTest("gitignored migrations/postgres/data_batches/manifest.json is absent on clean checkout")
        with open(manifest_path, "r", encoding="utf-8") as fh:
            manifest = json.load(fh)
        self.assertEqual(manifest["non_empty_tables"], 55)
        self.assertEqual(manifest["total_rows"], 4201)
        self.assertEqual(len(manifest["batch_files"]), 16)
        self.assertEqual(sum(manifest["table_counts"].values()), 4201)


if __name__ == "__main__":
    unittest.main()
