"""Database hardening, non-destructive schema migrations, and safe SQLite backup/diagnostics."""
import datetime
import os
import sqlite3

import database as dbm


BACKUP_DIR = os.path.join(os.path.dirname(dbm.DB_PATH), "backups")


MIGRATIONS = [
    (
        "001_subjects_structured_metadata",
        """
        -- Handled dynamically via column checks for SQLite compatibility
        SELECT 1;
        """,
    ),
]


def _column_names(conn: sqlite3.Connection, table: str) -> set:
    return {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def ensure_migrations(conn: sqlite3.Connection) -> list:
    """Apply non-destructive schema migrations and backfill structured subject metadata."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version TEXT PRIMARY KEY,
            applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    applied = {r[0] for r in conn.execute("SELECT version FROM schema_migrations").fetchall()}
    newly_applied = []

    # Migration 001: Structured scheduling metadata on subjects (replaces fragile name-only guessing)
    sub_cols = _column_names(conn, "subjects")
    altered = False
    if "slot_window" not in sub_cols:
        conn.execute("ALTER TABLE subjects ADD COLUMN slot_window TEXT NOT NULL DEFAULT 'ANY'")
        altered = True
    if "block_length" not in sub_cols:
        conn.execute("ALTER TABLE subjects ADD COLUMN block_length INTEGER NOT NULL DEFAULT 1")
        altered = True
    if "required_room_type" not in sub_cols:
        conn.execute("ALTER TABLE subjects ADD COLUMN required_room_type TEXT NOT NULL DEFAULT 'CLASSROOM'")
        altered = True
    if "asseb_weekly_quota" not in sub_cols:
        conn.execute("ALTER TABLE subjects ADD COLUMN asseb_weekly_quota INTEGER NOT NULL DEFAULT 0")
        altered = True

    if "001_subjects_structured_metadata" not in applied or altered:
        _backfill_subject_metadata(conn)
        conn.execute(
            "INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)",
            ("001_subjects_structured_metadata",),
        )
        newly_applied.append("001_subjects_structured_metadata")

    # Migration 002: Fix EVS & co-scholastic ASSEB weekly quotas (preventing "SCIENCE" substring false-positive)
    if "002_fix_evs_and_coscholastic_quotas" not in applied:
        _reconcile_asseb_quotas(conn)
        conn.execute(
            "INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)",
            ("002_fix_evs_and_coscholastic_quotas",),
        )
        newly_applied.append("002_fix_evs_and_coscholastic_quotas")

    conn.commit()
    return newly_applied


def _classify_subject_metadata(name: str, subject_type: str) -> tuple[str, int, str, int]:
    """Return (slot_window, block_length, required_room_type, asseb_weekly_quota) per ASSEB 2026-27 rules."""
    name_u = (name or "").upper().strip()
    stype_l = (subject_type or "Core").strip().lower()

    is_evs = stype_l in ("evs", "evs / project", "project", "environmental studies") or "ENVIRONMENTAL" in name_u or name_u == "EVS"
    is_lab = any(k in name_u for k in ("PRACTICAL", "LAB", "LABORATORY"))
    is_coscholastic = any(
        k in name_u
        for k in ("WORK EXPERIENCE", "GAMES", "SPORTS", "PHYSICAL", "LITERARY", "CULTURAL", "SCOUTS", "GUIDES", "MORAL", "YOGA")
    )

    if is_evs:
        slot_window = "P4_PLUS_ONLY"
        quota = 1
    elif stype_l in ("optional", "elective"):
        slot_window = "OPTIONAL_P4_P6"
        quota = 4
    elif stype_l == "grammar" or "GRAMMAR" in name_u or ("HINDI" in name_u and stype_l not in ("optional", "elective")):
        slot_window = "P4_PLUS_ONLY"
        quota = 2 if "GRAMMAR" in name_u else 4
    elif is_lab and "SCIENCE" in name_u:
        slot_window = "P4_PLUS_ONLY"
        quota = 2
    elif is_coscholastic:
        slot_window = "ANY"
        quota = 1
    elif any(k in name_u for k in ("MATH", "SCIENCE", "ENGLISH", "PHYSICS", "CHEMISTRY", "BIOLOGY")) and "SOCIAL" not in name_u:
        slot_window = "FIRST_HALF_PREF"
        quota = 7 if "ENGLISH" in name_u else 6
    else:
        slot_window = "ANY"
        quota = 6

    block_len = 2 if is_lab else 1
    room_type = (
        "SCIENCE_LAB"
        if is_lab
        else ("COMPUTER_LAB" if "COMPUTER" in name_u else ("PLAYGROUND" if "PHYSICAL" in name_u or "SPORTS" in name_u or "GAMES" in name_u else "CLASSROOM"))
    )
    return slot_window, block_len, room_type, quota


def _backfill_subject_metadata(conn: sqlite3.Connection) -> None:
    """Populate structured slot_window, block_length, room_type & ASSEB quota safely."""
    rows = conn.execute("SELECT id, name, subject_type FROM subjects").fetchall()
    for r in rows:
        sid = r["id"]
        slot_window, block_len, room_type, quota = _classify_subject_metadata(r["name"], r["subject_type"])
        conn.execute(
            """
            UPDATE subjects
               SET slot_window = CASE WHEN slot_window = 'ANY' OR slot_window IS NULL THEN ? ELSE slot_window END,
                   block_length = CASE WHEN block_length IS NULL OR block_length < 1 THEN ? ELSE block_length END,
                   required_room_type = CASE WHEN required_room_type = 'CLASSROOM' OR required_room_type IS NULL THEN ? ELSE required_room_type END,
                   asseb_weekly_quota = CASE WHEN asseb_weekly_quota = 0 OR asseb_weekly_quota IS NULL THEN ? ELSE asseb_weekly_quota END
             WHERE id = ?
            """,
            (slot_window, block_len, room_type, quota, sid),
        )


def _reconcile_asseb_quotas(conn: sqlite3.Connection) -> None:
    """Correct previously misclassified EVS, Science Practical, and Co-scholastic subject quotas."""
    rows = conn.execute("SELECT id, name, subject_type FROM subjects").fetchall()
    for r in rows:
        name_u = (r["name"] or "").upper().strip()
        stype_l = (r["subject_type"] or "Core").strip().lower()
        is_evs = stype_l in ("evs", "evs / project", "project", "environmental studies") or "ENVIRONMENTAL" in name_u or name_u == "EVS"
        is_cosch = any(
            k in name_u
            for k in ("WORK EXPERIENCE", "GAMES", "SPORTS", "PHYSICAL", "LITERARY", "CULTURAL", "SCOUTS", "GUIDES", "MORAL", "YOGA")
        )
        is_sci_prac = "SCIENCE" in name_u and any(k in name_u for k in ("PRACTICAL", "LAB", "LABORATORY"))
        if is_evs or is_cosch or is_sci_prac:
            slot_window, block_len, room_type, quota = _classify_subject_metadata(r["name"], r["subject_type"])
            conn.execute(
                """
                UPDATE subjects
                   SET slot_window = ?, block_length = ?, required_room_type = ?, asseb_weekly_quota = ?
                 WHERE id = ?
                """,
                (slot_window, block_len, room_type, quota, r["id"]),
            )


def get_backup_retention(default: int = 20) -> int:
    raw = os.environ.get("ERP_BACKUP_RETENTION", "").strip()
    if raw:
        try:
            return max(3, min(365, int(raw)))
        except ValueError:
            pass
    return default


def create_backup(label: str = "manual") -> dict:
    """Create a consistent online SQLite backup (or report managed PITR snapshot metadata on Postgres)."""
    if dbm.is_postgres():
        return {
            "filename": f"supabase_managed_pitr_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}",
            "size_bytes": 0,
            "size_kb": 0.0,
            "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
            "backend": "postgres",
            "note": "Managed PostgreSQL backups/PITR active on Supabase.",
        }
    os.makedirs(BACKUP_DIR, exist_ok=True)
    safe_label = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in (label or "backup"))[:32]
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    fname = f"school_{ts}_{safe_label}.db"
    dest_path = os.path.join(BACKUP_DIR, fname)

    src = sqlite3.connect(dbm.DB_PATH, timeout=15)
    dst = sqlite3.connect(dest_path, timeout=15)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()

    # Keep most recent backups per configurable retention policy so disk usage stays bounded
    all_files = sorted(
        (f for f in os.listdir(BACKUP_DIR) if f.endswith(".db")),
        reverse=True,
    )
    for stale in all_files[get_backup_retention(20):]:
        try:
            os.remove(os.path.join(BACKUP_DIR, stale))
        except OSError:
            pass

    size_bytes = os.path.getsize(dest_path)
    return {
        "filename": fname,
        "size_bytes": size_bytes,
        "size_kb": round(size_bytes / 1024, 1),
        "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
    }


def list_backups() -> list:
    if not os.path.isdir(BACKUP_DIR):
        return []
    out = []
    for fname in sorted(os.listdir(BACKUP_DIR), reverse=True):
        if not fname.endswith(".db"):
            continue
        fpath = os.path.join(BACKUP_DIR, fname)
        try:
            st = os.stat(fpath)
        except OSError:
            continue
        out.append(
            {
                "filename": fname,
                "size_bytes": st.st_size,
                "size_kb": round(st.st_size / 1024, 1),
                "created_at": datetime.datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
            }
        )
    return out


def get_system_diagnostics(conn: sqlite3.Connection) -> dict:
    """Comprehensive engineering health snapshot of the database & timetable integrity."""
    is_pg = dbm.is_postgres(conn)
    if is_pg:
        journal_mode = "postgres-mvcc"
        fk_enabled = True
        fk_violations = 0
        quick_check = "ok"
        try:
            db_bytes = conn.execute("SELECT pg_database_size(current_database())").fetchone()[0]
            db_size_kb = round(float(db_bytes or 0) / 1024, 1)
        except Exception:
            db_size_kb = 0.0
    else:
        journal_mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
        fk_enabled = bool(conn.execute("PRAGMA foreign_keys").fetchone()[0])
        fk_violations = len(conn.execute("PRAGMA foreign_key_check").fetchall())
        quick_check = conn.execute("PRAGMA quick_check").fetchone()[0]
        db_size_kb = round(os.path.getsize(dbm.DB_PATH) / 1024, 1) if os.path.exists(dbm.DB_PATH) else 0.0

    migrations = [
        {"version": r["version"], "applied_at": r["applied_at"]}
        for r in conn.execute("SELECT version, applied_at FROM schema_migrations ORDER BY version").fetchall()
    ]
    counts = {}
    for tbl in ("users", "teachers", "classes", "sections", "subjects", "assignments", "timetable"):
        counts[tbl] = conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]

    backups = list_backups()

    today = datetime.date.today()
    deadline = datetime.date(2026, 12, 31)
    days_to_deadline = (deadline - today).days

    return {
        "healthy": quick_check == "ok" and fk_violations == 0 and fk_enabled,
        "backend": "postgres" if is_pg else "sqlite",
        "journal_mode": journal_mode,
        "foreign_keys_enabled": fk_enabled,
        "foreign_key_violations": fk_violations,
        "integrity_check": quick_check,
        "db_size_kb": db_size_kb,
        "counts": counts,
        "migrations": migrations,
        "backups_count": len(backups),
        "latest_backup": backups[0] if backups else None,
        "backups": backups[:8],
        "deadline": "2026-12-31",
        "days_to_deadline": days_to_deadline,
    }
