"""PostgreSQL + Supabase Supavisor Transaction-Mode Compatibility Layer.

Provides a lightweight, drop-in SQLite DB-API facade over ``psycopg_pool.ConnectionPool``
configured for Supabase Transaction Mode (port 6543, ``prepare_threshold=None``),
automatic SQL dialect translation, case-insensitive ``PgRow`` access matching
``sqlite3.Row``, ``lastrowid`` emulation via ``RETURNING``, and transaction-local
Row-Level Security (RLS) context binding via ``SET LOCAL ROLE eduportal_app`` and
``set_config('app.*', ..., true)``.
"""
from __future__ import annotations

import datetime
import decimal
import os
import re
import sqlite3
import threading
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

try:
    import psycopg
    from psycopg_pool import ConnectionPool
except ImportError:  # pragma: no cover - optional when running SQLite-only locally
    psycopg = None
    ConnectionPool = None


# --------------------------------------------------------------------------- exceptions (inherit sqlite3.* so existing catches keep working)

class PgErrorMixin:
    """Attach Postgres SQLSTATE / diagnostic fields onto sqlite3-compatible exceptions."""

    def __init__(self, message: str, *, pgcode: str = "", constraint_name: str = "", detail: str = "") -> None:
        super().__init__(message)
        self.pgcode = pgcode or ""
        self.constraint_name = constraint_name or ""
        self.detail = detail or ""


class PgIntegrityError(PgErrorMixin, sqlite3.IntegrityError):
    """Postgres integrity constraint violation compatible with ``sqlite3.IntegrityError``."""


class PgOperationalError(PgErrorMixin, sqlite3.OperationalError):
    """Postgres operational error compatible with ``sqlite3.OperationalError``."""


class PgDatabaseError(PgErrorMixin, sqlite3.DatabaseError):
    """Postgres database error compatible with ``sqlite3.DatabaseError``."""


def wrap_pg_error(exc: Exception) -> Exception:
    """Convert a psycopg error (or compatible mock) into a sqlite3-compatible exception."""
    if isinstance(exc, sqlite3.Error):
        return exc
    pgcode = str(getattr(exc, "sqlstate", "") or getattr(exc, "pgcode", "") or "")
    diag = getattr(exc, "diag", None)
    cname = str(getattr(diag, "constraint_name", "") or "") if diag else ""
    detail = str(getattr(diag, "message_detail", "") or "") if diag else ""
    cls_name = exc.__class__.__name__
    msg = str(exc)
    if pgcode.startswith("23") or "IntegrityError" in cls_name or "UniqueViolation" in cls_name or "ForeignKeyViolation" in cls_name or "CheckViolation" in cls_name:
        return PgIntegrityError(msg, pgcode=pgcode, constraint_name=cname, detail=detail)
    if pgcode.startswith(("08", "40", "53", "57", "42")) or "OperationalError" in cls_name or "InsufficientPrivilege" in cls_name:
        return PgOperationalError(msg, pgcode=pgcode, constraint_name=cname, detail=detail)
    return PgDatabaseError(msg, pgcode=pgcode, constraint_name=cname, detail=detail)


# --------------------------------------------------------------------------- row normalization & sqlite3.Row compatibility

def normalize_pg_value(val: Any) -> Any:
    """Convert Postgres native types into SQLite-compatible Python primitives."""
    if isinstance(val, datetime.datetime):
        if val.tzinfo is not None:
            val = val.astimezone(datetime.timezone.utc).replace(tzinfo=None)
        return val.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(val, datetime.date):
        return val.strftime("%Y-%m-%d")
    if isinstance(val, decimal.Decimal):
        return float(val)
    return val


class PgRow:
    """Hybrid sequence/mapping row compatible with ``sqlite3.Row`` (``row[0]``, ``row['col']``, ``dict(row)``)."""

    __slots__ = ("_columns", "_values", "_index")

    def __init__(self, columns: tuple[str, ...] | list[str], values: tuple[Any, ...] | list[Any]) -> None:
        self._columns = tuple(columns)
        self._values = tuple(normalize_pg_value(v) for v in values)
        self._index = {col.lower(): i for i, col in enumerate(self._columns)}

    def keys(self) -> list[str]:
        return list(self._columns)

    def __len__(self) -> int:
        return len(self._values)

    def __iter__(self):
        return iter(self._values)

    def __getitem__(self, item: int | slice | str) -> Any:
        if isinstance(item, (int, slice)):
            return self._values[item]
        if isinstance(item, str):
            idx = self._index.get(item.lower())
            if idx is None:
                raise KeyError(item)
            return self._values[idx]
        raise TypeError(f"indices must be integers, slices or strings, not {type(item).__name__}")

    def __contains__(self, value: Any) -> bool:
        return value in self._values

    def __repr__(self) -> str:
        pairs = ", ".join(f"{k}={v!r}" for k, v in zip(self._columns, self._values))
        return f"<PgRow {pairs}>"

    def __eq__(self, other: object) -> bool:
        if isinstance(other, PgRow):
            return self._values == other._values
        if isinstance(other, tuple):
            return self._values == other
        return NotImplemented


# --------------------------------------------------------------------------- table metadata for INSERT OR REPLACE & lastrowid

NON_ID_PK_TABLES: dict[str, str | None] = {
    "settings": None,
    "sessions": None,
    "schema_migrations": None,
    "erp_pm_config": None,
    "erp_reg_rate_limits": None,
    "erp_login_throttles": None,
    "erp_exam_rules": None,
    "erp_teacher_preferences": "user_id",
    "erp_user_mfa": "user_id",
    "hs_section_meta": "section_id",
    "hs_teacher_profiles": "teacher_id",
    "ix_committee_checklist": "item_no",
}

UPSERT_CONFLICT_KEYS: dict[str, tuple[str, ...]] = {
    "settings": ("key",),
    "sessions": ("token_hash",),
    "schema_migrations": ("version",),
    "erp_pm_config": ("key",),
    "erp_reg_rate_limits": ("rate_key",),
    "erp_login_throttles": ("throttle_key",),
    "erp_teacher_preferences": ("user_id",),
    "erp_user_mfa": ("user_id",),
    "hs_section_meta": ("section_id",),
    "hs_teacher_profiles": ("teacher_id",),
    "ix_committee_checklist": ("item_no",),
    "v2_teacher_unavailability": ("teacher_id", "day", "period"),
    "timetable": ("section_id", "day", "period", "assignment_id"),
    "erp_pm_monthly_locks": ("year_month",),
    "erp_pm_norms": ("stage_code",),
    "erp_pm_menus": ("weekday_index",),
}


def get_identity_pk(table_name: str) -> str | None:
    """Return the integer PK column name for RETURNING emulation, or None if non-serial."""
    clean = table_name.split(".")[-1].strip('"').lower()
    if clean in NON_ID_PK_TABLES:
        return NON_ID_PK_TABLES[clean]
    if clean:
        return "id"
    return None


# --------------------------------------------------------------------------- SQL lexer & dialect translator

@dataclass
class TranslatedSQL:
    sql: str
    params: Any
    kind: str = "SQL"  # SQL | PRAGMA_SCALAR | PRAGMA_TABLE_INFO | PRAGMA_FK_LIST | PRAGMA_EMPTY | SQLITE_MASTER_SQL | NOOP
    target_table: str = ""
    pragma_name: str = ""
    pragma_value: Any = None
    returning_pk: str | None = None
    used_named_params: bool = False


_STRFTIME_FMT_MAP = {
    "%Y": "YYYY",
    "%m": "MM",
    "%d": "DD",
    "%H": "HH24",
    "%M": "MI",
    "%S": "SS",
}


def _scan_protected_spans(sql: str) -> list[tuple[int, int, str]]:
    """Return sorted spans (start, end, kind) for '...', \"...\", --..., /*...*/."""
    spans: list[tuple[int, int, str]] = []
    n = len(sql)
    i = 0
    while i < n:
        ch = sql[i]
        if ch == "'":
            start = i
            i += 1
            while i < n:
                if sql[i] == "'":
                    if i + 1 < n and sql[i + 1] == "'":
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
            spans.append((start, i, "STR"))
        elif ch == '"':
            start = i
            i += 1
            while i < n:
                if sql[i] == '"':
                    if i + 1 < n and sql[i + 1] == '"':
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
            spans.append((start, i, "IDENT"))
        elif ch == "-" and i + 1 < n and sql[i + 1] == "-":
            start = i
            nl = sql.find("\n", i + 2)
            i = n if nl == -1 else nl + 1
            spans.append((start, i, "COMMENT"))
        elif ch == "/" and i + 1 < n and sql[i + 1] == "*":
            start = i
            end = sql.find("*/", i + 2)
            i = n if end == -1 else end + 2
            spans.append((start, i, "COMMENT"))
        else:
            i += 1
    return spans


def _map_outside_protected(sql: str, fn) -> str:
    """Apply ``fn(chunk)`` only to SQL segments outside string literals, quoted identifiers, and comments."""
    spans = _scan_protected_spans(sql)
    if not spans:
        return fn(sql)
    out: list[str] = []
    pos = 0
    for s, e, _ in spans:
        if s > pos:
            out.append(fn(sql[pos:s]))
        out.append(sql[s:e])
        pos = e
    if pos < len(sql):
        out.append(fn(sql[pos:]))
    return "".join(out)


def _rewrite_group_concat(sql: str) -> str:
    """Translate SQLite ``GROUP_CONCAT([DISTINCT ]expr[, sep])`` to Postgres ``string_agg``."""
    pattern = re.compile(r"\bGROUP_CONCAT\s*\(", re.IGNORECASE)
    out = sql
    search_start = 0
    while True:
        m = pattern.search(out, search_start)
        if not m:
            break
        # Skip if inside single/double quote before match
        in_sq = False
        in_dq = False
        i = 0
        while i < m.start():
            c = out[i]
            if c == "'" and not in_dq:
                if i + 1 < m.start() and out[i + 1] == "'":
                    i += 2
                    continue
                in_sq = not in_sq
            elif c == '"' and not in_sq:
                if i + 1 < m.start() and out[i + 1] == '"':
                    i += 2
                    continue
                in_dq = not in_dq
            i += 1
        if in_sq or in_dq:
            search_start = m.end()
            continue

        # Parse balanced arguments inside GROUP_CONCAT(...)
        arg_start = m.end()
        depth = 1
        j = arg_start
        sq = False
        dq = False
        top_comma = -1
        while j < len(out) and depth > 0:
            c = out[j]
            if c == "'" and not dq:
                if j + 1 < len(out) and out[j + 1] == "'":
                    j += 2
                    continue
                sq = not sq
            elif c == '"' and not sq:
                if j + 1 < len(out) and out[j + 1] == '"':
                    j += 2
                    continue
                dq = not dq
            elif not sq and not dq:
                if c == "(":
                    depth += 1
                elif c == ")":
                    depth -= 1
                    if depth == 0:
                        break
                elif c == "," and depth == 1 and top_comma == -1:
                    top_comma = j
            j += 1
        if depth != 0:
            break

        if top_comma != -1:
            expr = out[arg_start:top_comma].strip()
            sep = out[top_comma + 1 : j].strip()
        else:
            expr = out[arg_start:j].strip()
            sep = "','"

        distinct_prefix = ""
        m_dist = re.match(r"^DISTINCT\s+(.+)$", expr, re.IGNORECASE | re.DOTALL)
        if m_dist:
            distinct_prefix = "DISTINCT "
            expr = m_dist.group(1).strip()

        replacement = f"string_agg({distinct_prefix}({expr})::text, {sep})"
        out = out[: m.start()] + replacement + out[j + 1 :]
        search_start = m.start() + len(replacement)
    return out


def _rewrite_round_two_args(sql: str) -> str:
    """Translate 2-argument SQLite ``ROUND(expr, digits)`` to Postgres ``ROUND((expr)::numeric, digits)``."""
    pattern = re.compile(r"\bROUND\s*\(", re.IGNORECASE)
    out = sql
    search_start = 0
    while True:
        m = pattern.search(out, search_start)
        if not m:
            break
        spans = _scan_protected_spans(out)
        if _pos_is_protected(spans, m.start()):
            search_start = m.end()
            continue
        arg_start = m.end()
        depth = 1
        j = arg_start
        sq = False
        dq = False
        top_comma = -1
        while j < len(out) and depth > 0:
            c = out[j]
            if c == "'" and not dq:
                if j + 1 < len(out) and out[j + 1] == "'":
                    j += 2
                    continue
                sq = not sq
            elif c == '"' and not sq:
                if j + 1 < len(out) and out[j + 1] == '"':
                    j += 2
                    continue
                dq = not dq
            elif not sq and not dq:
                if c == "(":
                    depth += 1
                elif c == ")":
                    depth -= 1
                    if depth == 0:
                        break
                elif c == "," and depth == 1 and top_comma == -1:
                    top_comma = j
            j += 1
        if depth != 0 or top_comma == -1:
            search_start = m.end()
            continue
        expr = out[arg_start:top_comma].strip()
        digits = out[top_comma + 1 : j].strip()
        if "::numeric" in expr.lower():
            search_start = j + 1
            continue
        replacement = f"ROUND(({expr})::numeric, {digits})"
        out = out[: m.start()] + replacement + out[j + 1 :]
        search_start = m.start() + len(replacement)
    return out


def _pos_is_protected(spans: list[tuple[int, int, str]], pos: int) -> bool:
    for s, e, _ in spans:
        if s <= pos < e:
            return True
        if s > pos:
            break
    return False


def _rewrite_strftime(sql: str) -> str:
    """Translate SQLite ``strftime('%s','now')`` and ``strftime(fmt, expr)`` to Postgres."""
    spans = _scan_protected_spans(sql)

    def _repl_epoch(m: re.Match[str]) -> str:
        if _pos_is_protected(spans, m.start()):
            return m.group(0)
        return "FLOOR(EXTRACT(EPOCH FROM NOW()))::bigint"

    sql = re.sub(
        r"\bstrftime\s*\(\s*'%s'\s*,\s*'now'\s*\)",
        _repl_epoch,
        sql,
        flags=re.IGNORECASE,
    )
    spans = _scan_protected_spans(sql)
    pattern = re.compile(r"\bstrftime\s*\(\s*'([^']*)'\s*,\s*([^)]+)\)", re.IGNORECASE)

    def _repl(m: re.Match[str]) -> str:
        if _pos_is_protected(spans, m.start()):
            return m.group(0)
        fmt = m.group(1)
        expr = m.group(2).strip()
        if fmt == "%s":
            src = "NOW()" if expr.lower() == "'now'" else f"({expr})::timestamptz"
            return f"FLOOR(EXTRACT(EPOCH FROM {src}))::bigint"
        pg_fmt = fmt
        for k, v in _STRFTIME_FMT_MAP.items():
            pg_fmt = pg_fmt.replace(k, v)
        src = "NOW()" if expr.lower() == "'now'" else f"({expr})::timestamptz"
        return f"to_char({src}, '{pg_fmt}')"

    return pattern.sub(_repl, sql)


def _rewrite_date_now(sql: str) -> str:
    """Translate SQLite ``date('now')`` and ``datetime('now')`` outside quoted literals."""
    spans = _scan_protected_spans(sql)

    def _repl_date(m: re.Match[str]) -> str:
        if _pos_is_protected(spans, m.start()):
            return m.group(0)
        return "CURRENT_DATE::text"

    sql = re.sub(r"\bdate\s*\(\s*'now'\s*\)", _repl_date, sql, flags=re.IGNORECASE)
    spans = _scan_protected_spans(sql)

    def _repl_dt(m: re.Match[str]) -> str:
        if _pos_is_protected(spans, m.start()):
            return m.group(0)
        return "to_char(NOW() AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS')"

    return re.sub(r"\bdatetime\s*\(\s*'now'\s*\)", _repl_dt, sql, flags=re.IGNORECASE)


def _rewrite_sqlite_master_query(sql: str) -> TranslatedSQL | None:
    """Rewrite ``sqlite_master`` metadata checks to Postgres catalog equivalents."""
    m_sql_lit = re.match(
        r"^\s*SELECT\s+sql\s+FROM\s+sqlite_master\s+WHERE\s+type\s*=\s*'table'\s+AND\s+name\s*=\s*'([A-Za-z_][A-Za-z0-9_]*)'\s*;?\s*$",
        sql,
        re.IGNORECASE,
    )
    if m_sql_lit:
        return TranslatedSQL(sql="", params=(), kind="SQLITE_MASTER_SQL", target_table=m_sql_lit.group(1))

    m_sql_param = re.match(
        r"^\s*SELECT\s+sql\s+FROM\s+sqlite_master\s+WHERE\s+type\s*=\s*'table'\s+AND\s+name\s*=\s*\?\s*;?\s*$",
        sql,
        re.IGNORECASE,
    )
    if m_sql_param:
        return TranslatedSQL(sql="", params=(), kind="SQLITE_MASTER_SQL", target_table="__FROM_PARAM__")

    if not re.search(r"\bsqlite_(?:master|schema)\b", sql, re.IGNORECASE):
        return None

    # Trigger existence query
    if re.search(r"type\s*=\s*'trigger'", sql, re.IGNORECASE):
        rewritten = re.sub(
            r"SELECT\s+name\s+FROM\s+sqlite_(?:master|schema)\s+WHERE\s+type\s*=\s*'trigger'\s+AND\s+",
            "SELECT t.tgname AS name FROM pg_trigger t "
            "JOIN pg_class c ON c.oid = t.tgrelid "
            "JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = 'public' AND NOT t.tgisinternal AND ",
            sql,
            flags=re.IGNORECASE,
        )
        rewritten = re.sub(r"\bname\b", "t.tgname", rewritten)
        return TranslatedSQL(sql=rewritten, params=(), kind="SQL")

    # Table / view existence & listing queries -> information_schema.tables
    rewritten = re.sub(r"\bFROM\s+sqlite_(?:master|schema)\b", "FROM information_schema.tables", sql, flags=re.IGNORECASE)
    rewritten = re.sub(r"^\s*SELECT\s+1\s+FROM\s+", "SELECT 1 AS exists_flag FROM ", rewritten, flags=re.IGNORECASE)
    rewritten = re.sub(r"^\s*SELECT\s+name\s+FROM\s+", "SELECT table_name AS name FROM ", rewritten, flags=re.IGNORECASE)
    rewritten = re.sub(
        r"\btype\s+IN\s*\(\s*'table'\s*,\s*'view'\s*\)",
        "table_schema = 'public' AND table_type IN ('BASE TABLE', 'VIEW')",
        rewritten,
        flags=re.IGNORECASE,
    )
    rewritten = re.sub(
        r"\btype\s*=\s*'table'",
        "table_schema = 'public' AND table_type = 'BASE TABLE'",
        rewritten,
        flags=re.IGNORECASE,
    )
    rewritten = re.sub(r"\bname\s*=\s*", "table_name = ", rewritten, flags=re.IGNORECASE)
    return TranslatedSQL(sql=rewritten, params=(), kind="SQL")


def _rewrite_insert_or_replace(sql: str) -> str:
    """Convert ``INSERT OR REPLACE INTO tbl (cols...) VALUES ...`` into Postgres ``ON CONFLICT``."""
    m = re.match(
        r"^\s*INSERT\s+OR\s+REPLACE\s+INTO\s+([A-Za-z_][A-Za-z0-9_\.]*)\s*\(([^)]+)\)\s*(VALUES[\s\S]+)$",
        sql.strip().rstrip(";"),
        re.IGNORECASE,
    )
    if not m:
        return sql
    raw_table = m.group(1)
    clean_table = raw_table.split(".")[-1].strip('"').lower()
    cols_raw = [c.strip() for c in m.group(2).split(",")]
    cols_clean = [c.strip('"').lower() for c in cols_raw]
    rest = m.group(3)

    conflict_cols = UPSERT_CONFLICT_KEYS.get(clean_table, ("id",))
    conflict_set = set(conflict_cols)
    conflict_clause = ", ".join(conflict_cols)
    update_cols = [c for c in cols_clean if c not in conflict_set]
    if update_cols:
        assignments = ", ".join(f"{c} = EXCLUDED.{c}" for c in update_cols)
        on_conflict = f"ON CONFLICT ({conflict_clause}) DO UPDATE SET {assignments}"
    else:
        on_conflict = f"ON CONFLICT ({conflict_clause}) DO NOTHING"
    return f"INSERT INTO {raw_table} ({', '.join(cols_raw)}) {rest} {on_conflict}"


def _rewrite_ddl_if_needed(sql: str) -> str:
    """Adapt SQLite DDL idioms if CREATE TABLE / INDEX / ALTER TABLE executes against Postgres."""
    stripped = sql.lstrip().upper()
    if not (stripped.startswith("CREATE ") or stripped.startswith("ALTER ")):
        return sql
    out = re.sub(
        r"\bINTEGER\s+PRIMARY\s+KEY(?:\s+AUTOINCREMENT)?\b",
        "bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY",
        sql,
        flags=re.IGNORECASE,
    )
    out = re.sub(r"\bAUTOINCREMENT\b", "", out, flags=re.IGNORECASE)
    out = re.sub(
        r"\bTEXT\s+([^,\n]*?)\s+COLLATE\s+NOCASE\b",
        r"extensions.citext \1",
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(r"\bCOLLATE\s+NOCASE\b", "", out, flags=re.IGNORECASE)
    out = re.sub(r"\bREAL\b", "double precision", out, flags=re.IGNORECASE)
    return out


def _convert_placeholders(sql: str, params: Any) -> tuple[str, Any, bool]:
    """Convert SQLite ``?`` and ``:name`` placeholders to psycopg ``%s`` / ``%(name)s`` safely."""
    is_mapping = isinstance(params, Mapping)
    has_qmark = False
    has_named = False
    spans = _scan_protected_spans(sql)

    # First check whether placeholders exist outside protected spans
    outside_chunks: list[tuple[int, int]] = []
    pos = 0
    for s, e, _ in spans:
        if s > pos:
            outside_chunks.append((pos, s))
        pos = e
    if pos < len(sql):
        outside_chunks.append((pos, len(sql)))

    for s, e in outside_chunks:
        seg = sql[s:e]
        if "?" in seg:
            has_qmark = True
        if is_mapping and re.search(r"(?<!:):([A-Za-z_][A-Za-z0-9_]*)", seg):
            has_named = True

    if not has_qmark and not has_named:
        return sql, params, False

    # Escape literal '%' everywhere BEFORE introducing '%s' / '%(name)s'
    out: list[str] = []
    pos = 0
    span_idx = 0
    n_spans = len(spans)

    def _transform_outside(seg: str) -> str:
        s_seg = seg.replace("%", "%%")
        if has_qmark:
            s_seg = s_seg.replace("?", "%s")
        if has_named:
            s_seg = re.sub(r"(?<!:):([A-Za-z_][A-Za-z0-9_]*)", r"%(\1)s", s_seg)
        return s_seg

    while pos < len(sql):
        if span_idx < n_spans and spans[span_idx][0] == pos:
            s, e, kind = spans[span_idx]
            literal = sql[s:e]
            out.append(literal.replace("%", "%%"))
            pos = e
            span_idx += 1
        elif span_idx < n_spans:
            s = spans[span_idx][0]
            out.append(_transform_outside(sql[pos:s]))
            pos = s
        else:
            out.append(_transform_outside(sql[pos:]))
            break

    return "".join(out), (dict(params) if is_mapping else params), has_named


def translate_sql(sql: str, params: Any = ()) -> TranslatedSQL:
    """Translate a SQLite statement and parameters into Postgres-compatible SQL."""
    raw = sql.strip()
    if not raw:
        return TranslatedSQL(sql="", params=params, kind="NOOP")

    # 1. Handle PRAGMA commands cleanly
    if re.match(r"^PRAGMA\b", raw, re.IGNORECASE):
        m_ti = re.match(r"^PRAGMA\s+table_info\s*\(\s*['\"]?([A-Za-z_][A-Za-z0-9_]*)['\"]?\s*\)\s*;?$", raw, re.IGNORECASE)
        if m_ti:
            return TranslatedSQL(sql="", params=(), kind="PRAGMA_TABLE_INFO", target_table=m_ti.group(1).lower())
        m_fk = re.match(r"^PRAGMA\s+foreign_key_list\s*\(\s*['\"]?([A-Za-z_][A-Za-z0-9_]*)['\"]?\s*\)\s*;?$", raw, re.IGNORECASE)
        if m_fk:
            return TranslatedSQL(sql="", params=(), kind="PRAGMA_FK_LIST", target_table=m_fk.group(1).lower())
        if re.match(r"^PRAGMA\s+foreign_key_check\b", raw, re.IGNORECASE):
            return TranslatedSQL(sql="", params=(), kind="PRAGMA_EMPTY")
        if re.match(r"^PRAGMA\s+foreign_keys\s*;?$", raw, re.IGNORECASE):
            return TranslatedSQL(sql="", params=(), kind="PRAGMA_SCALAR", pragma_name="foreign_keys", pragma_value=1)
        if re.match(r"^PRAGMA\s+journal_mode\s*(?:=\s*WAL\s*)?;?$", raw, re.IGNORECASE):
            return TranslatedSQL(sql="", params=(), kind="PRAGMA_SCALAR", pragma_name="journal_mode", pragma_value="wal")
        if re.match(r"^PRAGMA\s+quick_check\s*;?$", raw, re.IGNORECASE):
            return TranslatedSQL(sql="", params=(), kind="PRAGMA_SCALAR", pragma_name="quick_check", pragma_value="ok")
        return TranslatedSQL(sql="", params=(), kind="NOOP")

    # 2. Rewrite sqlite_master lookups
    sm = _rewrite_sqlite_master_query(raw)
    if sm is not None:
        if sm.kind == "SQLITE_MASTER_SQL":
            if sm.target_table == "__FROM_PARAM__" and params:
                sm.target_table = str(params[0]).lower()
            return sm
        raw = sm.sql

    # 3. Strip trailing semicolon & rewrite INSERT OR IGNORE / REPLACE
    no_semi = raw.rstrip()
    if no_semi.endswith(";"):
        no_semi = no_semi[:-1].rstrip()

    add_on_conflict_nothing = False
    if re.match(r"^\s*INSERT\s+OR\s+IGNORE\s+INTO\b", no_semi, re.IGNORECASE):
        no_semi = re.sub(r"^\s*INSERT\s+OR\s+IGNORE\s+INTO\b", "INSERT INTO", no_semi, count=1, flags=re.IGNORECASE)
        add_on_conflict_nothing = True
    elif re.match(r"^\s*INSERT\s+OR\s+REPLACE\s+INTO\b", no_semi, re.IGNORECASE):
        no_semi = _rewrite_insert_or_replace(no_semi)

    # 4. SQLite SQL functions -> Postgres equivalents
    no_semi = _rewrite_strftime(no_semi)
    no_semi = _rewrite_date_now(no_semi)
    no_semi = _rewrite_group_concat(no_semi)
    no_semi = _rewrite_round_two_args(no_semi)
    no_semi = _map_outside_protected(
        no_semi,
        lambda s: re.sub(
            r"\bRANDOM\s*\(\s*\)",
            "random()",
            re.sub(
                r"\bCOLLATE\s+NOCASE\b",
                "",
                re.sub(r"\bIFNULL\s*\(", "COALESCE(", s, flags=re.IGNORECASE),
                flags=re.IGNORECASE,
            ),
            flags=re.IGNORECASE,
        ),
    )
    no_semi = _rewrite_ddl_if_needed(no_semi)

    if add_on_conflict_nothing and not re.search(r"\bON\s+CONFLICT\b", no_semi, re.IGNORECASE):
        no_semi = f"{no_semi} ON CONFLICT DO NOTHING"

    # 5. Emulate lastrowid via RETURNING <pk> on INSERT without explicit RETURNING
    returning_pk: str | None = None
    m_ins = re.match(r"^\s*INSERT\s+INTO\s+([A-Za-z_][A-Za-z0-9_\.]*)\b", no_semi, re.IGNORECASE)
    if m_ins and not re.search(r"\bRETURNING\b", no_semi, re.IGNORECASE):
        pk_col = get_identity_pk(m_ins.group(1))
        if pk_col:
            returning_pk = pk_col
            no_semi = f"{no_semi} RETURNING {pk_col}"

    # 6. Convert ? and :name placeholders
    pg_sql, pg_params, used_named = _convert_placeholders(no_semi, params)
    return TranslatedSQL(
        sql=pg_sql,
        params=pg_params,
        kind="SQL",
        returning_pk=returning_pk,
        used_named_params=used_named,
    )


def split_sql_script(script: str) -> list[str]:
    """Split a multi-statement SQL script cleanly, respecting quotes and comments."""
    spans = _scan_protected_spans(script)
    stmts: list[str] = []
    start = 0
    span_idx = 0
    n_spans = len(spans)
    i = 0
    n = len(script)
    while i < n:
        if span_idx < n_spans and spans[span_idx][0] == i:
            i = spans[span_idx][1]
            span_idx += 1
            continue
        if script[i] == ";":
            chunk = script[start:i].strip()
            if chunk:
                stmts.append(chunk)
            start = i + 1
        i += 1
    tail = script[start:].strip()
    if tail:
        stmts.append(tail)
    return stmts


# --------------------------------------------------------------------------- Connection Pool (Supavisor :6543 safe)

_POOL_LOCK = threading.Lock()
_POOL: Any = None
_POOL_DSN: str = ""


def normalize_pg_dsn(dsn: str) -> str:
    """Normalize ``DATABASE_URL`` (adding ``sslmode=require`` for Supabase hosts if omitted)."""
    clean = (dsn or "").strip()
    if clean.startswith("postgres://"):
        clean = "postgresql://" + clean[len("postgres://"):]
    if clean and "supabase" in clean.lower() and "sslmode=" not in clean.lower():
        sep = "&" if "?" in clean else "?"
        clean = f"{clean}{sep}sslmode=require"
    return clean


def build_pool_kwargs(dsn: str | None = None) -> dict[str, Any]:
    """Return bounded ConnectionPool parameters aligned with Supavisor Transaction Mode."""
    raw_dsn = normalize_pg_dsn(dsn or os.environ.get("DATABASE_URL", ""))
    stmt_timeout_ms = int(os.environ.get("PG_STATEMENT_TIMEOUT_MS", "30000"))
    return {
        "conninfo": raw_dsn,
        "min_size": int(os.environ.get("PG_POOL_MIN", "2")),
        "max_size": int(os.environ.get("PG_POOL_MAX", "12")),
        "max_lifetime": int(os.environ.get("PG_POOL_MAX_LIFETIME", "1800")),
        "max_idle": int(os.environ.get("PG_POOL_MAX_IDLE", "300")),
        "timeout": float(os.environ.get("PG_POOL_TIMEOUT", "10.0")),
        "kwargs": {
            "prepare_threshold": None,
            "autocommit": False,
            "options": f"-c statement_timeout={stmt_timeout_ms}",
        },
    }


def get_pg_pool(dsn: str | None = None):
    """Lazily create and return the singleton ``psycopg_pool.ConnectionPool``."""
    global _POOL, _POOL_DSN
    cfg = build_pool_kwargs(dsn)
    target_dsn = cfg["conninfo"]
    if not target_dsn:
        raise PgOperationalError("DATABASE_URL is not configured for Postgres connection pool.")
    if ConnectionPool is None:
        raise PgOperationalError("psycopg[binary] and psycopg-pool are required when DATABASE_URL is set.")
    with _POOL_LOCK:
        if _POOL is None or _POOL_DSN != target_dsn:
            if _POOL is not None:
                try:
                    _POOL.close()
                except Exception:
                    pass
            _POOL = ConnectionPool(
                cfg["conninfo"],
                min_size=cfg["min_size"],
                max_size=cfg["max_size"],
                max_lifetime=cfg["max_lifetime"],
                max_idle=cfg["max_idle"],
                timeout=cfg["timeout"],
                kwargs=cfg["kwargs"],
                open=True,
            )
            _POOL_DSN = target_dsn
        return _POOL


def close_pg_pool() -> None:
    """Close the active Postgres connection pool cleanly (used on shutdown or tests)."""
    global _POOL, _POOL_DSN
    with _POOL_LOCK:
        if _POOL is not None:
            try:
                _POOL.close()
            finally:
                _POOL = None
                _POOL_DSN = ""


# --------------------------------------------------------------------------- RLS Context Binding

def build_rls_claims(user: Mapping[str, Any] | None) -> dict[str, str]:
    """Compute transaction-local GUC values matching ``supabase/migrations`` ``private.ctx_*`` helpers."""
    if not user:
        return {
            "app.current_user_id": "",
            "app.current_role": "anon",
            "app.current_teacher_id": "",
            "app.current_student_id": "",
            "app.office_roles": "",
        }
    uid = str(user.get("id") or "")
    role = str(user.get("role") or "anon").strip().lower() or "anon"
    teacher_id = str(user.get("teacher_id") or "")
    student_id = str(user.get("student_id") or "")
    office_parts: list[str] = []
    for key in ("base_role", "selected_office_role"):
        val = str(user.get(key) or "").strip().lower()
        if val and val not in office_parts:
            office_parts.append(val)
    raw_assigned = user.get("assigned_office_roles") or user.get("office_roles") or []
    if isinstance(raw_assigned, (list, tuple, set)):
        for item in raw_assigned:
            code = str(item.get("role_code") if isinstance(item, Mapping) else item or "").strip().lower()
            if code and code not in office_parts:
                office_parts.append(code)
    return {
        "app.current_user_id": uid,
        "app.current_role": role,
        "app.current_teacher_id": teacher_id,
        "app.current_student_id": student_id,
        "app.office_roles": ",".join(office_parts),
    }


def bind_rls_context(conn: Any, user: Mapping[str, Any] | None) -> None:
    """Enforce ``SET LOCAL ROLE eduportal_app`` and transaction-local RLS GUCs on Postgres connections."""
    if not getattr(conn, "is_postgres", False):
        return
    claims = build_rls_claims(user)
    raw_cur = conn.raw_connection.cursor()
    try:
        raw_cur.execute("SET LOCAL ROLE eduportal_app")
        raw_cur.execute(
            "SELECT "
            "set_config('app.current_user_id', %s, true), "
            "set_config('app.current_role', %s, true), "
            "set_config('app.current_teacher_id', %s, true), "
            "set_config('app.current_student_id', %s, true), "
            "set_config('app.office_roles', %s, true)",
            (
                claims["app.current_user_id"],
                claims["app.current_role"],
                claims["app.current_teacher_id"],
                claims["app.current_student_id"],
                claims["app.office_roles"],
            ),
        )
    except Exception as exc:
        raise wrap_pg_error(exc) from exc
    finally:
        raw_cur.close()


# --------------------------------------------------------------------------- DB-API Cursor & Connection Facades

class PgCompatCursor:
    """Cursor wrapper providing ``sqlite3.Cursor`` ergonomics over psycopg3."""

    def __init__(self, conn: PgCompatConnection) -> None:
        self._conn = conn
        self._rows: list[PgRow] | None = None
        self._pos = 0
        self._columns: list[str] = []
        self.lastrowid: int = 0
        self.rowcount: int = -1
        self.description: Any = None

    def _run_special(self, tsql: TranslatedSQL) -> PgCompatCursor:
        if tsql.kind == "NOOP":
            self._rows = []
            self._pos = 0
            self.rowcount = 0
            return self
        if tsql.kind == "PRAGMA_EMPTY":
            self._rows = []
            self._pos = 0
            self.rowcount = 0
            return self
        if tsql.kind == "PRAGMA_SCALAR":
            self._columns = [tsql.pragma_name]
            self._rows = [PgRow(self._columns, [tsql.pragma_value])]
            self._pos = 0
            self.rowcount = 1
            return self
        if tsql.kind == "PRAGMA_TABLE_INFO":
            self._rows = self._conn._fetch_table_info(tsql.target_table)
            self._pos = 0
            self._columns = ["cid", "name", "type", "notnull", "dflt_value", "pk"]
            self.rowcount = len(self._rows)
            return self
        if tsql.kind == "PRAGMA_FK_LIST":
            self._rows = self._conn._fetch_fk_list(tsql.target_table)
            self._pos = 0
            self._columns = ["id", "seq", "table", "from", "to", "on_update", "on_delete", "match"]
            self.rowcount = len(self._rows)
            return self
        if tsql.kind == "SQLITE_MASTER_SQL":
            ddl = self._conn._fetch_synthetic_table_ddl(tsql.target_table)
            self._columns = ["sql"]
            self._rows = [PgRow(self._columns, [ddl])] if ddl is not None else []
            self._pos = 0
            self.rowcount = len(self._rows)
            return self
        return self

    def execute(self, sql: str, parameters: Any = ()) -> PgCompatCursor:
        tsql = translate_sql(sql, parameters)
        if tsql.kind != "SQL":
            return self._run_special(tsql)

        self._rows = None
        self._pos = 0
        self.lastrowid = 0
        raw_cur = self._conn.raw_connection.cursor()
        try:
            has_params = bool(tsql.params) or isinstance(tsql.params, Mapping) and len(tsql.params) > 0
            if "%(" in tsql.sql or "%s" in tsql.sql:
                raw_cur.execute(tsql.sql, tsql.params)
            elif has_params and isinstance(tsql.params, (tuple, list)) and len(tsql.params) > 0:
                raw_cur.execute(tsql.sql, tsql.params)
            else:
                raw_cur.execute(tsql.sql)

            self.rowcount = raw_cur.rowcount if raw_cur.rowcount is not None else -1
            if self.rowcount > 0 and not tsql.sql.lstrip().upper().startswith("SELECT"):
                self._conn._total_changes += self.rowcount
            self.description = raw_cur.description

            if tsql.returning_pk is not None:
                ret_row = raw_cur.fetchone()
                self.lastrowid = int(ret_row[0]) if ret_row and ret_row[0] is not None else 0
                self._columns = []
                self._rows = []
            elif raw_cur.description:
                self._columns = [getattr(d, "name", d[0]) for d in raw_cur.description]
                fetched = raw_cur.fetchall()
                self._rows = [PgRow(self._columns, r) for r in fetched]
            else:
                self._columns = []
                self._rows = []
            return self
        except Exception as exc:
            raise wrap_pg_error(exc) from exc
        finally:
            raw_cur.close()

    def executemany(self, sql: str, seq_of_params: Any) -> PgCompatCursor:
        for params in seq_of_params:
            self.execute(sql, params)
        return self

    def executescript(self, script: str) -> PgCompatCursor:
        for stmt in split_sql_script(script):
            self.execute(stmt)
        return self

    def fetchone(self) -> PgRow | None:
        if self._rows is None or self._pos >= len(self._rows):
            return None
        row = self._rows[self._pos]
        self._pos += 1
        return row

    def fetchmany(self, size: int = 1) -> list[PgRow]:
        if self._rows is None or self._pos >= len(self._rows):
            return []
        end = min(len(self._rows), self._pos + max(0, int(size)))
        out = self._rows[self._pos : end]
        self._pos = end
        return out

    def fetchall(self) -> list[PgRow]:
        if self._rows is None or self._pos >= len(self._rows):
            return []
        out = self._rows[self._pos :]
        self._pos = len(self._rows)
        return out

    def close(self) -> None:
        self._rows = None
        self._pos = 0

    def __iter__(self):
        return iter(self.fetchall())


class PgCompatConnection:
    """Connection wrapper matching ``sqlite3.Connection`` API over a pooled psycopg3 connection."""

    is_postgres = True

    def __init__(self, raw_conn: Any, pool: Any = None) -> None:
        self._raw = raw_conn
        self._pool = pool
        self._closed = False
        self._total_changes = 0
        self.row_factory: Any = PgRow

    @property
    def raw_connection(self) -> Any:
        return self._raw

    @property
    def total_changes(self) -> int:
        return self._total_changes

    @property
    def in_transaction(self) -> bool:
        info = getattr(self._raw, "info", None)
        if info is None:
            return False
        # psycopg TransactionStatus: 0 = IDLE, 1 = ACTIVE, 2 = INTRANS, 3 = INERROR
        status = getattr(info, "transaction_status", 0)
        try:
            return int(status) != 0
        except (TypeError, ValueError):
            return bool(status)

    def cursor(self) -> PgCompatCursor:
        return PgCompatCursor(self)

    def execute(self, sql: str, parameters: Any = ()) -> PgCompatCursor:
        return self.cursor().execute(sql, parameters)

    def executemany(self, sql: str, seq_of_params: Any) -> PgCompatCursor:
        return self.cursor().executemany(sql, seq_of_params)

    def executescript(self, script: str) -> PgCompatCursor:
        return self.cursor().executescript(script)

    def commit(self) -> None:
        try:
            self._raw.commit()
        except Exception as exc:
            raise wrap_pg_error(exc) from exc

    def rollback(self) -> None:
        try:
            self._raw.rollback()
        except Exception as exc:
            raise wrap_pg_error(exc) from exc

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            if self.in_transaction:
                self._raw.rollback()
        except Exception:
            pass
        if self._pool is not None:
            self._pool.putconn(self._raw)
        else:
            self._raw.close()

    def __enter__(self) -> PgCompatConnection:
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        if exc_type is None:
            self.commit()
        else:
            self.rollback()

    def _fetch_table_info(self, table_name: str) -> list[PgRow]:
        raw_cur = self._raw.cursor()
        try:
            raw_cur.execute(
                """
                SELECT
                    (c.ordinal_position - 1)::bigint AS cid,
                    c.column_name AS name,
                    CASE
                        WHEN c.data_type IN ('bigint', 'integer', 'smallint') THEN 'INTEGER'
                        WHEN c.data_type IN ('double precision', 'real', 'numeric') THEN 'REAL'
                        ELSE 'TEXT'
                    END AS type,
                    CASE WHEN c.is_nullable = 'NO' THEN 1 ELSE 0 END AS notnull,
                    c.column_default AS dflt_value,
                    CASE WHEN pk_cols.attname IS NOT NULL THEN 1 ELSE 0 END AS pk
                FROM information_schema.columns c
                LEFT JOIN (
                    SELECT a.attname
                    FROM pg_index i
                    JOIN pg_class tbl ON tbl.oid = i.indrelid
                    JOIN pg_namespace ns ON ns.oid = tbl.relnamespace
                    JOIN pg_attribute a ON a.attrelid = tbl.oid AND a.attnum = ANY(i.indkey)
                    WHERE ns.nspname = 'public' AND tbl.relname = %s AND i.indisprimary
                ) pk_cols ON pk_cols.attname = c.column_name
                WHERE c.table_schema = 'public' AND c.table_name = %s
                ORDER BY c.ordinal_position
                """,
                (table_name, table_name),
            )
            cols = ["cid", "name", "type", "notnull", "dflt_value", "pk"]
            return [PgRow(cols, r) for r in raw_cur.fetchall()]
        finally:
            raw_cur.close()

    def _fetch_fk_list(self, table_name: str) -> list[PgRow]:
        raw_cur = self._raw.cursor()
        try:
            raw_cur.execute(
                """
                SELECT
                    0 AS id,
                    0 AS seq,
                    confrel.relname AS "table",
                    fa.attname AS "from",
                    ta.attname AS "to",
                    CASE con.confupdtype WHEN 'c' THEN 'CASCADE' WHEN 'n' THEN 'SET NULL' ELSE 'NO ACTION' END AS on_update,
                    CASE con.confdeltype WHEN 'c' THEN 'CASCADE' WHEN 'n' THEN 'SET NULL' ELSE 'NO ACTION' END AS on_delete,
                    'NONE' AS match
                FROM pg_constraint con
                JOIN pg_class rel ON rel.oid = con.conrelid
                JOIN pg_namespace ns ON ns.oid = rel.relnamespace
                JOIN pg_class confrel ON confrel.oid = con.confrelid
                JOIN pg_attribute fa ON fa.attrelid = rel.oid AND fa.attnum = con.conkey[1]
                JOIN pg_attribute ta ON ta.attrelid = confrel.oid AND ta.attnum = con.confkey[1]
                WHERE ns.nspname = 'public' AND rel.relname = %s AND con.contype = 'f'
                ORDER BY con.oid
                """,
                (table_name,),
            )
            cols = ["id", "seq", "table", "from", "to", "on_update", "on_delete", "match"]
            return [PgRow(cols, r) for r in raw_cur.fetchall()]
        finally:
            raw_cur.close()

    def _fetch_synthetic_table_ddl(self, table_name: str) -> str | None:
        raw_cur = self._raw.cursor()
        try:
            raw_cur.execute(
                """
                SELECT column_name
                FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = %s
                ORDER BY ordinal_position
                """,
                (table_name,),
            )
            col_rows = raw_cur.fetchall()
            if not col_rows:
                return None
            raw_cur.execute(
                """
                SELECT pg_get_constraintdef(con.oid)
                FROM pg_constraint con
                JOIN pg_class rel ON rel.oid = con.conrelid
                JOIN pg_namespace ns ON ns.oid = rel.relnamespace
                WHERE ns.nspname = 'public' AND rel.relname = %s AND con.contype IN ('c', 'u', 'p')
                ORDER BY con.oid
                """,
                (table_name,),
            )
            defs = [str(r[0]).replace('"day"', "day").replace('"period"', "period") for r in raw_cur.fetchall()]
            col_defs = ", ".join(str(r[0]) for r in col_rows)
            con_defs = (", " + ", ".join(defs)) if defs else ""
            return f"CREATE TABLE {table_name} ({col_defs}{con_defs})"
        finally:
            raw_cur.close()


def connect(dsn: str | None = None) -> PgCompatConnection:
    """Borrow a pooled Postgres connection configured for Supavisor Transaction Mode."""
    pool = get_pg_pool(dsn)
    raw_conn = pool.getconn()
    try:
        if getattr(raw_conn.info, "transaction_status", 0) != 0:
            raw_conn.rollback()
    except Exception:
        pass
    return PgCompatConnection(raw_conn, pool=pool)
