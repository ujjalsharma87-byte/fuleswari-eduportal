"""Principal-Gated Timetable Approval, Clearance, Publishing & Version Control Workflow."""

import json
import sqlite3

import admin_modules
import scheduler
import v2_engine
from . import foundation as ef
from . import timetable_bridge as tb


class TimetableApprovalError(Exception):
    def __init__(self, status: int, message: str, code: str = ""):
        super().__init__(message)
        self.status = status
        self.message = message
        self.code = code


ALL_STATES = (
    "DRAFT",
    "VALIDATED",
    "SUBMITTED_FOR_APPROVAL",
    "UNDER_PRINCIPAL_REVIEW",
    "APPROVED",
    "PUBLISHED",
    "REJECTED",
    "RETURNED_FOR_CORRECTION",
    "SUPERSEDED",
    "WITHDRAWN",
    "ARCHIVED",
)

EDITABLE_STATES = ("DRAFT", "VALIDATED", "REJECTED", "RETURNED_FOR_CORRECTION")
REVIEWABLE_STATES = ("SUBMITTED_FOR_APPROVAL", "UNDER_PRINCIPAL_REVIEW")
NOTIF_CATEGORIES = (
    "TIMETABLE_CHANGE",
    "SUBSTITUTION",
    "STAFF_IMPACT",
    "PUBLISHED",
    "APPROVAL_SUBMITTED",
    "APPROVAL_APPROVED",
    "APPROVAL_REJECTED",
    "APPROVAL_RETURNED",
    "APPROVAL_WITHDRAWN",
)

STATE_LABELS = {
    "DRAFT": "Draft",
    "VALIDATED": "Validated",
    "SUBMITTED_FOR_APPROVAL": "Submitted for Approval",
    "UNDER_PRINCIPAL_REVIEW": "Under Principal Review",
    "APPROVED": "Approved",
    "PUBLISHED": "Published",
    "REJECTED": "Rejected",
    "RETURNED_FOR_CORRECTION": "Returned for Correction",
    "SUPERSEDED": "Superseded",
    "WITHDRAWN": "Withdrawn",
    "ARCHIVED": "Archived",
}


def _one(conn: sqlite3.Connection, sql: str, args=()) -> dict | None:
    r = conn.execute(sql, args).fetchone()
    return dict(r) if r else None


def _rows(conn: sqlite3.Connection, sql: str, args=()) -> list[dict]:
    return [dict(r) for r in conn.execute(sql, args).fetchall()]


def _require_principal(conn: sqlite3.Connection, actor: dict | None, action_label: str, entity_id: str, ip: str = "") -> None:
    if (actor or {}).get("role") == "principal":
        return
    ef.log_audit(
        conn,
        user=actor,
        module_code="timetable",
        action="ACCESS_DENIED",
        entity_type="v2_versions",
        entity_id=str(entity_id),
        summary=f"Blocked unauthorized timetable '{action_label}' attempt by {(actor or {}).get('username', 'anonymous')} ({(actor or {}).get('role', 'none')})",
        status="DENIED",
        ip=ip,
    )
    raise TimetableApprovalError(
        403,
        "Exclusive Principal authority required. Only the Principal can review, approve, reject, return, publish, freeze, unfreeze, or withdraw official timetables.",
        "PRINCIPAL_ONLY",
    )


def _ensure_v2_versions_migration(conn: sqlite3.Connection) -> None:
    ddl_row = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='v2_versions'").fetchone()
    ddl = (ddl_row[0] if ddl_row else "") or ""
    if "'SUBMITTED_FOR_APPROVAL'" in ddl and "published_by" in ddl:
        return

    if conn.in_transaction:
        conn.commit()
    conn.execute("PRAGMA foreign_keys = OFF")
    try:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(v2_versions)").fetchall()}
        conn.execute("""
            CREATE TABLE v2_versions_new (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                session TEXT NOT NULL DEFAULT '2026-27',
                session_id INTEGER REFERENCES academic_sessions(id) ON DELETE SET NULL,
                wing TEXT NOT NULL DEFAULT 'secondary',
                class_scope TEXT NOT NULL DEFAULT 'All Classes',
                section_scope TEXT NOT NULL DEFAULT 'All Sections',
                stream_scope TEXT NOT NULL DEFAULT '',
                mode TEXT NOT NULL DEFAULT 'AUTO' CHECK (mode IN ('AUTO', 'MANUAL')),
                state TEXT NOT NULL DEFAULT 'DRAFT' CHECK (state IN (
                    'DRAFT','VALIDATED','SUBMITTED_FOR_APPROVAL','UNDER_PRINCIPAL_REVIEW',
                    'APPROVED','PUBLISHED','REJECTED','RETURNED_FOR_CORRECTION',
                    'SUPERSEDED','WITHDRAWN','ARCHIVED'
                )),
                parent_version_id INTEGER REFERENCES v2_versions_new(id),
                seed INTEGER NOT NULL DEFAULT 42,
                time_limit INTEGER NOT NULL DEFAULT 10,
                grid_hash TEXT NOT NULL DEFAULT '',
                created_by TEXT,
                submitted_by_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                submitted_by TEXT DEFAULT '',
                submitted_at TEXT DEFAULT '',
                reviewed_by_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                reviewed_by TEXT DEFAULT '',
                reviewed_at TEXT DEFAULT '',
                approved_by_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                approved_by TEXT,
                approved_at TEXT DEFAULT '',
                published_by_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                published_by TEXT DEFAULT '',
                published_at TEXT DEFAULT '',
                rejection_remarks TEXT DEFAULT '',
                validation_summary_json TEXT NOT NULL DEFAULT '{}',
                grid_snapshot_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        def _col(name: str, default_sql: str) -> str:
            return name if name in cols else default_sql

        conn.execute(f"""
            INSERT INTO v2_versions_new (
                id, name, session, session_id, wing, class_scope, section_scope, stream_scope,
                mode, state, parent_version_id, seed, time_limit, grid_hash,
                created_by, submitted_by, submitted_at, reviewed_by, reviewed_at,
                approved_by, approved_at, published_by, published_at,
                rejection_remarks, validation_summary_json, grid_snapshot_json,
                created_at, updated_at
            )
            SELECT
                id,
                {_col('name', "'Timetable Version'")},
                {_col('session', "'2026-27'")},
                {_col('session_id', 'NULL')},
                {_col('wing', "'secondary'")},
                {_col('class_scope', "'All Classes'")},
                {_col('section_scope', "'All Sections'")},
                {_col('stream_scope', "''")},
                COALESCE({_col('mode', "'AUTO'")}, 'AUTO'),
                COALESCE({_col('state', "'DRAFT'")}, 'DRAFT'),
                {_col('parent_version_id', 'NULL')},
                COALESCE({_col('seed', '42')}, 42),
                COALESCE({_col('time_limit', '10')}, 10),
                COALESCE({_col('grid_hash', "''")}, ''),
                {_col('created_by', "'system'")},
                {_col('submitted_by', "''")},
                {_col('submitted_at', "''")},
                {_col('reviewed_by', "''")},
                {_col('reviewed_at', "''")},
                {_col('approved_by', 'NULL')},
                {_col('approved_at', "''")},
                {_col('published_by', "''")},
                {_col('published_at', "''")},
                {_col('rejection_remarks', "''")},
                COALESCE({_col('validation_summary_json', "'{}'")}, '{{}}'),
                COALESCE({_col('grid_snapshot_json', "'[]'")}, '[]'),
                {_col('created_at', 'CURRENT_TIMESTAMP')},
                {_col('updated_at', 'CURRENT_TIMESTAMP')}
            FROM v2_versions
        """)
        conn.execute("DROP TABLE v2_versions")
        conn.execute("ALTER TABLE v2_versions_new RENAME TO v2_versions")
        conn.commit()
    except Exception:
        if conn.in_transaction:
            conn.rollback()
        raise
    finally:
        conn.execute("PRAGMA foreign_keys = ON")

    fk_v = conn.execute("PRAGMA foreign_key_check").fetchall()
    if fk_v:
        raise RuntimeError(f"Foreign key check failed after v2_versions migration: {fk_v}")


def _ensure_notifications_migration(conn: sqlite3.Connection) -> None:
    ddl_row = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='erp_timetable_notifications'").fetchone()
    ddl = (ddl_row[0] if ddl_row else "") or ""
    if "'APPROVAL_SUBMITTED'" in ddl:
        return
    if conn.in_transaction:
        conn.commit()
    conn.execute("PRAGMA foreign_keys = OFF")
    try:
        conn.execute("""
            CREATE TABLE erp_timetable_notifications_new (
                id INTEGER PRIMARY KEY,
                target_role TEXT NOT NULL DEFAULT 'teacher',
                target_teacher_id INTEGER REFERENCES teachers(id) ON DELETE CASCADE,
                section_id INTEGER REFERENCES sections(id) ON DELETE CASCADE,
                category TEXT NOT NULL DEFAULT 'TIMETABLE_CHANGE' CHECK (category IN (
                    'TIMETABLE_CHANGE','SUBSTITUTION','STAFF_IMPACT','PUBLISHED',
                    'APPROVAL_SUBMITTED','APPROVAL_APPROVED','APPROVAL_REJECTED','APPROVAL_RETURNED','APPROVAL_WITHDRAWN'
                )),
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                is_read INTEGER NOT NULL DEFAULT 0,
                created_by TEXT DEFAULT '',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            INSERT INTO erp_timetable_notifications_new
                (id, target_role, target_teacher_id, section_id, category, title, message, is_read, created_by, created_at)
            SELECT id, target_role, target_teacher_id, section_id, category, title, message, is_read, created_by, created_at
            FROM erp_timetable_notifications
        """)
        conn.execute("DROP TABLE erp_timetable_notifications")
        conn.execute("ALTER TABLE erp_timetable_notifications_new RENAME TO erp_timetable_notifications")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_erp_tt_notif_t ON erp_timetable_notifications(target_teacher_id, is_read, id DESC)")
        conn.commit()
    except Exception:
        if conn.in_transaction:
            conn.rollback()
        raise
    finally:
        conn.execute("PRAGMA foreign_keys = ON")


def ensure_timetable_approval_schema(conn: sqlite3.Connection) -> None:
    """Apply idempotent migration 017_timetable_approval_workflow without losing existing timetable data."""
    v2_engine.ensure_v2_schema(conn)
    tb.ensure_timetable_bridge_schema(conn)
    ef.ensure_erp_foundation(conn)

    already_migrated = bool(
        conn.execute("SELECT 1 FROM schema_migrations WHERE version='017_timetable_approval_workflow'").fetchone()
    )

    _ensure_v2_versions_migration(conn)
    _ensure_notifications_migration(conn)

    conn.executescript("""
        CREATE TABLE IF NOT EXISTS erp_timetable_approval_history (
            id INTEGER PRIMARY KEY,
            version_id INTEGER NOT NULL REFERENCES v2_versions(id) ON DELETE CASCADE,
            from_state TEXT NOT NULL DEFAULT '',
            to_state TEXT NOT NULL,
            action TEXT NOT NULL,
            actor_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            actor_username TEXT NOT NULL DEFAULT '',
            actor_role TEXT NOT NULL DEFAULT '',
            remarks TEXT NOT NULL DEFAULT '',
            validation_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE INDEX IF NOT EXISTS idx_tt_app_hist_ver ON erp_timetable_approval_history(version_id, id DESC);

        CREATE TABLE IF NOT EXISTS erp_timetable_published_slots (
            id INTEGER PRIMARY KEY,
            version_id INTEGER NOT NULL REFERENCES v2_versions(id) ON DELETE CASCADE,
            session_id INTEGER REFERENCES academic_sessions(id) ON DELETE SET NULL,
            section_id INTEGER NOT NULL REFERENCES sections(id) ON DELETE CASCADE,
            day INTEGER NOT NULL CHECK (day BETWEEN 0 AND 5),
            period INTEGER NOT NULL CHECK (period BETWEEN 1 AND 8),
            subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
            teacher_id INTEGER NOT NULL REFERENCES teachers(id) ON DELETE CASCADE,
            room_label TEXT NOT NULL DEFAULT '',
            published_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE INDEX IF NOT EXISTS idx_tt_pub_sec ON erp_timetable_published_slots(section_id, day, period);
        CREATE INDEX IF NOT EXISTS idx_tt_pub_tch ON erp_timetable_published_slots(teacher_id, day, period);
    """)

    if not already_migrated:
        # Remove academic approve/publish privilege on timetable so Principal is exclusive final approver
        conn.execute(
            "DELETE FROM erp_role_permissions WHERE role_code='academic' AND module_code='timetable' AND action IN ('approve','publish')"
        )
        # Ensure active session id attached and any existing PUBLISHED v2 version backfilled into official published table
        act = admin_modules.get_active_session(conn)
        act_sid = act["id"] if act else None
        if act_sid:
            conn.execute("UPDATE v2_versions SET session_id=COALESCE(session_id, ?)", (act_sid,))

        pub_vers = _rows(conn, "SELECT * FROM v2_versions WHERE state='PUBLISHED' ORDER BY id DESC")
        pub_count = conn.execute("SELECT COUNT(*) FROM erp_timetable_published_slots").fetchone()[0]
        if pub_vers:
            latest_pub = pub_vers[0]
            # Backfill timestamps/users for previously published versions
            for pv in pub_vers:
                approver = (pv.get("approved_by") or "principal").strip()
                conn.execute(
                    """UPDATE v2_versions
                       SET approved_at=COALESCE(NULLIF(approved_at,''), updated_at, CURRENT_TIMESTAMP),
                           published_by=COALESCE(NULLIF(published_by,''), ?),
                           published_at=COALESCE(NULLIF(published_at,''), updated_at, CURRENT_TIMESTAMP),
                           submitted_by=COALESCE(NULLIF(submitted_by,''), created_by, 'academic'),
                           submitted_at=COALESCE(NULLIF(submitted_at,''), created_at, CURRENT_TIMESTAMP)
                       WHERE id=?""",
                    (approver, pv["id"]),
                )
            # Mark older pre-existing PUBLISHED rows as SUPERSEDED if multiple exist
            for older in pub_vers[1:]:
                conn.execute("UPDATE v2_versions SET state='SUPERSEDED' WHERE id=?", (older["id"],))
            if pub_count == 0:
                cells = _rows(
                    conn,
                    """SELECT section_id, day, period, subject_id, teacher_id, COALESCE(room_label, '') AS room_label
                       FROM v2_cells WHERE version_id=? AND subject_id IS NOT NULL AND teacher_id IS NOT NULL""",
                    (latest_pub["id"],),
                )
                if not cells:
                    cells = _rows(
                        conn,
                        """SELECT tt.section_id, tt.day, tt.period, a.subject_id, tt.teacher_id, COALESCE(s.room, '') AS room_label
                           FROM timetable tt
                           JOIN assignments a ON a.id = tt.assignment_id
                           JOIN sections s ON s.id = tt.section_id""",
                    )
                for c in cells:
                    conn.execute(
                        """INSERT INTO erp_timetable_published_slots
                           (version_id, session_id, section_id, day, period, subject_id, teacher_id, room_label, published_at)
                           VALUES (?,?,?,?,?,?,?,?,COALESCE(NULLIF(?,''), CURRENT_TIMESTAMP))""",
                        (
                            latest_pub["id"],
                            latest_pub.get("session_id") or act_sid,
                            c["section_id"],
                            c["day"],
                            c["period"],
                            c["subject_id"],
                            c["teacher_id"],
                            c.get("room_label") or "",
                            latest_pub.get("updated_at") or "",
                        ),
                    )
                conn.execute(
                    """INSERT INTO erp_timetable_approval_history
                       (version_id, from_state, to_state, action, actor_username, actor_role, remarks)
                       VALUES (?, 'APPROVED', 'PUBLISHED', 'BACKFILL_PUBLISHED', ?, 'principal', 'Existing published timetable preserved during workflow upgrade')""",
                    (latest_pub["id"], latest_pub.get("approved_by") or "principal"),
                )

        conn.execute(
            "INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)",
            ("017_timetable_approval_workflow",),
        )

    # Migration 018: Principal Timetable Freeze / Unfreeze governance columns on v2_versions
    v2_cols = {r[1] for r in conn.execute("PRAGMA table_info(v2_versions)").fetchall()}
    freeze_cols = (
        ("is_frozen", "INTEGER NOT NULL DEFAULT 0"),
        ("frozen_by", "TEXT NOT NULL DEFAULT ''"),
        ("frozen_at", "TEXT NOT NULL DEFAULT ''"),
        ("freeze_reason", "TEXT NOT NULL DEFAULT ''"),
        ("unfrozen_by", "TEXT NOT NULL DEFAULT ''"),
        ("unfrozen_at", "TEXT NOT NULL DEFAULT ''"),
        ("unfreeze_reason", "TEXT NOT NULL DEFAULT ''"),
    )
    for cname, cdef in freeze_cols:
        if cname not in v2_cols:
            conn.execute(f"ALTER TABLE v2_versions ADD COLUMN {cname} {cdef}")

    if not conn.execute("SELECT 1 FROM schema_migrations WHERE version='018_timetable_freeze'").fetchone():
        conn.execute(
            "INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)",
            ("018_timetable_freeze",),
        )
    conn.commit()


def _log_history(
    conn: sqlite3.Connection,
    version_id: int,
    *,
    from_state: str,
    to_state: str,
    action: str,
    actor: dict,
    remarks: str = "",
    validation: dict | None = None,
) -> None:
    conn.execute(
        """INSERT INTO erp_timetable_approval_history
           (version_id, from_state, to_state, action, actor_user_id, actor_username, actor_role, remarks, validation_json)
           VALUES (?,?,?,?,?,?,?,?,?)""",
        (
            int(version_id),
            from_state,
            to_state,
            action,
            actor.get("id"),
            actor.get("username", ""),
            actor.get("role", ""),
            remarks.strip(),
            json.dumps(validation or {}, default=str)[:4000],
        ),
    )


def _notify(
    conn: sqlite3.Connection,
    *,
    target_role: str,
    category: str,
    title: str,
    message: str,
    actor: dict,
    target_teacher_id: int | None = None,
) -> None:
    conn.execute(
        """INSERT INTO erp_timetable_notifications
           (target_role, target_teacher_id, section_id, category, title, message, is_read, created_by)
           VALUES (?, ?, NULL, ?, ?, ?, 0, ?)""",
        (target_role, target_teacher_id, category, title, message, actor.get("username", "system")),
    )


def _version_cells(conn: sqlite3.Connection, version_id: int) -> list[dict]:
    return _rows(
        conn,
        """SELECT c.*, s.name AS section_name, COALESCE(s.stream, '') AS stream,
                  COALESCE(NULLIF(c.room_label, ''), s.room, '') AS effective_room,
                  cl.id AS class_id, cl.name AS class_name, COALESCE(cl.wing, 'secondary') AS wing,
                  s.class_teacher_id,
                  sub.name AS subject_name, sub.code AS subject_code, sub.subject_type, sub.color AS subject_color,
                  t.name AS teacher_name
           FROM v2_cells c
           JOIN sections s ON s.id = c.section_id
           JOIN classes cl ON cl.id = s.class_id
           LEFT JOIN subjects sub ON sub.id = c.subject_id
           LEFT JOIN teachers t ON t.id = c.teacher_id
           WHERE c.version_id = ?
           ORDER BY c.day, c.period, cl.id, s.name, c.group_code""",
        (int(version_id),),
    )


def _scope_summary(conn: sqlite3.Connection, version_id: int, wing: str = "secondary") -> dict:
    sec_rows = _rows(
        conn,
        """SELECT DISTINCT c.name AS class_name, c.name || ' - ' || s.name AS section_label, COALESCE(s.stream, '') AS stream
           FROM v2_cells c_cell
           JOIN sections s ON s.id = c_cell.section_id
           JOIN classes c ON c.id = s.class_id
           WHERE c_cell.version_id = ? AND c_cell.subject_id IS NOT NULL
           ORDER BY c.id, s.name""",
        (int(version_id),),
    )
    if not sec_rows:
        sec_rows = _rows(
            conn,
            """SELECT c.name AS class_name, c.name || ' - ' || s.name AS section_label, COALESCE(s.stream, '') AS stream
               FROM sections s JOIN classes c ON c.id = s.class_id
               WHERE (? = 'all' OR COALESCE(c.wing, 'secondary') = ?)
               ORDER BY c.id, s.name""",
            (wing or "secondary", wing or "secondary"),
        )
    classes = list(dict.fromkeys(r["class_name"] for r in sec_rows))
    sections = list(dict.fromkeys(r["section_label"] for r in sec_rows))
    streams = list(dict.fromkeys(r["stream"] for r in sec_rows if r["stream"]))
    return {
        "class_scope": f"{classes[0]}–{classes[-1]} ({len(classes)})" if len(classes) > 1 else (classes[0] if classes else "All Classes"),
        "section_scope": f"{len(sections)} Section(s)" if len(sections) > 2 else (", ".join(sections) if sections else "All Sections"),
        "stream_scope": ", ".join(streams) if streams else ("General / Secondary" if (wing or "secondary") == "secondary" else ""),
    }


def validate_version_for_approval(conn: sqlite3.Connection, version_id: int) -> dict:
    """Validate version against existing school timetable rules without inventing new rules."""
    ensure_timetable_approval_schema(conn)
    ver = _one(conn, "SELECT * FROM v2_versions WHERE id=?", (int(version_id),))
    if not ver:
        raise TimetableApprovalError(404, "Timetable version not found.")

    v2_val = v2_engine.validate_v2_grid(conn, int(version_id))
    cells = [c for c in _version_cells(conn, int(version_id)) if c.get("subject_id") and c.get("teacher_id")]

    teacher_conflicts = []
    room_conflicts = []
    class_section_conflicts = []
    rule_violations = []
    warnings = []
    info_messages = []

    resolutions = {
        "H1": "Resolve duplicate subject placement in the same section period via Manual Edit.",
        "H3": "Reassign one of the overlapping periods to a free slot or another qualified teacher.",
        "H4": "Move one class to an available room or another period.",
        "R-CT-1": "Assign the designated Class Teacher to Period 1 of every working day.",
        "P4-RULE": "Shift Optional / Hindi / Grammar subjects to Period 4 or later.",
        "H6": "Spread repeated periods of this subject across different days of the week.",
        "UNAVAIL": "Move this slot to a period when the teacher is marked available.",
        "INACTIVE-STAFF": "Reassign this subject to an active faculty member before Principal submission.",
        "EXCESS": "Remove extra scheduled periods or adjust weekly subject quota in Assignments.",
    }

    # Group non-optional slots per section+day+period to detect section double-booking
    sec_core_slots: dict[tuple, list[dict]] = {}
    asg_placed: dict[tuple[int, int, int], int] = {}
    combined_pairs: dict[tuple[int, int, int], set[int]] = {}

    unavail_set = {
        (int(r["teacher_id"]), int(r["day"]), int(r["period"]))
        for r in _rows(conn, "SELECT teacher_id, day, period FROM v2_teacher_unavailability")
    }
    inactive_staff = {}
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='erp_staff_profiles'").fetchone():
        inactive_staff = {
            int(r["teacher_id"]): dict(r)
            for r in _rows(
                conn,
                "SELECT teacher_id, full_name, service_status FROM erp_staff_profiles WHERE teacher_id IS NOT NULL AND service_status != 'ACTIVE'",
            )
        }
    inactive_hits: dict[int, int] = {}

    for c in cells:
        sec_lbl = f"{c['class_name']} - {c['section_name']}"
        is_opt = scheduler.is_optional_subject(c.get("subject_type") or "Core", c.get("subject_name") or "")
        key = (c["section_id"], c["day"], c["period"])
        if not is_opt:
            sec_core_slots.setdefault(key, []).append(c)
        else:
            combined_pairs.setdefault((c["teacher_id"], c["day"], c["period"]), set()).add(c["section_id"])
        ak = (c["section_id"], c["subject_id"], c["teacher_id"])
        asg_placed[ak] = asg_placed.get(ak, 0) + 1

        dname = v2_engine.DAYS[c["day"]] if 0 <= c["day"] < len(v2_engine.DAYS) else str(c["day"])
        if (c["teacher_id"], c["day"], c["period"]) in unavail_set:
            rule_violations.append({
                "severity": "CRITICAL",
                "rule_id": "UNAVAIL",
                "message": f"Teacher unavailability violation: {c.get('teacher_name')} is marked unavailable on {dname} P{c['period']} ({sec_lbl}).",
                "resolution": resolutions["UNAVAIL"],
            })
        if c["teacher_id"] in inactive_staff:
            inactive_hits[c["teacher_id"]] = inactive_hits.get(c["teacher_id"], 0) + 1

    for tid, cnt in inactive_hits.items():
        st_rec = inactive_staff[tid]
        rule_violations.append({
            "severity": "CRITICAL",
            "rule_id": "INACTIVE-STAFF",
            "message": f"Inactive staff assignment: {st_rec['full_name']} ({st_rec['service_status']}) is scheduled for {cnt} period(s).",
            "resolution": resolutions["INACTIVE-STAFF"],
        })

    for (sid, d, p), slot_list in sec_core_slots.items():
        if len(slot_list) > 1:
            names = ", ".join(x.get("subject_name") or "Subject" for x in slot_list)
            lbl = f"{slot_list[0]['class_name']} - {slot_list[0]['section_name']}"
            class_section_conflicts.append({
                "severity": "CRITICAL",
                "rule_id": "H1",
                "message": f"Class/Section overlap on {v2_engine.DAYS[d]} P{p} in {lbl}: {names}.",
                "resolution": resolutions["H1"],
            })

    for iss in v2_val.get("issues", []):
        item = dict(iss)
        rid = item.get("rule_id", "")
        item.setdefault("resolution", resolutions.get(rid, "Adjust period placement or assignment in Manual mode."))
        if item.get("severity") == "CRITICAL":
            if rid == "H3":
                teacher_conflicts.append(item)
            elif rid == "H4":
                room_conflicts.append(item)
            else:
                rule_violations.append(item)
        else:
            warnings.append(item)

    # Check missing and excess periods against configured assignments for this version's wing
    wing = ver.get("wing") or "secondary"
    asg_rows = _rows(
        conn,
        """SELECT a.id, a.section_id, a.subject_id, a.teacher_id, a.periods_per_week,
                  c.name || ' - ' || s.name AS section_label,
                  sub.name AS subject_name, t.name AS teacher_name
           FROM assignments a
           JOIN sections s ON s.id = a.section_id
           JOIN classes c ON c.id = s.class_id
           JOIN subjects sub ON sub.id = a.subject_id
           JOIN teachers t ON t.id = a.teacher_id
           WHERE (? = 'all' OR COALESCE(c.wing, 'secondary') = ?)
           ORDER BY c.id, s.name, sub.name""",
        (wing, wing),
    )
    missing_periods = []
    missing_total = 0
    excess_periods = []
    excess_total = 0
    for a in asg_rows:
        placed = asg_placed.get((a["section_id"], a["subject_id"], a["teacher_id"]), 0)
        req_p = int(a["periods_per_week"] or 0)
        if placed < req_p:
            diff = req_p - placed
            missing_total += diff
            missing_periods.append({
                "assignment_id": a["id"],
                "section_label": a["section_label"],
                "subject_name": a["subject_name"],
                "teacher_name": a["teacher_name"],
                "required": req_p,
                "placed": placed,
                "missing": diff,
            })
        elif req_p > 0 and placed > req_p:
            extra = placed - req_p
            excess_total += extra
            excess_periods.append({
                "assignment_id": a["id"],
                "section_label": a["section_label"],
                "subject_name": a["subject_name"],
                "teacher_name": a["teacher_name"],
                "required": req_p,
                "placed": placed,
                "excess": extra,
            })
            warnings.append({
                "severity": "WARNING",
                "rule_id": "EXCESS",
                "message": f"Excess periods: {a['section_label']} · {a['subject_name']} ({a['teacher_name']}) has {placed}/{req_p} periods (+{extra} extra).",
                "resolution": resolutions["EXCESS"],
            })

    comb_group_cnt = sum(1 for secs in combined_pairs.values() if len(secs) > 1)
    if comb_group_cnt:
        info_messages.append({
            "severity": "INFO",
            "rule_id": "COMBINED-OK",
            "message": f"{comb_group_cnt} legitimate simultaneous combined optional group slot(s) validated without false conflict flags.",
        })

    critical_count = len(teacher_conflicts) + len(room_conflicts) + len(class_section_conflicts) + len(rule_violations)
    valid = critical_count == 0 and len(cells) > 0

    return {
        "valid": valid,
        "placed_slots": len(cells),
        "critical_count": critical_count,
        "warning_count": len(warnings),
        "missing_periods_count": missing_total,
        "excess_periods_count": excess_total,
        "empty_slots": v2_val.get("empty_slots", 0),
        "teacher_conflicts": teacher_conflicts,
        "room_conflicts": room_conflicts,
        "class_section_conflicts": class_section_conflicts,
        "rule_violations": rule_violations,
        "warnings": warnings,
        "info_messages": info_messages,
        "missing_periods": missing_periods,
        "excess_periods": excess_periods,
        "status_label": "No Timetable Slots" if len(cells) == 0 else ("Passed" if valid else f"{critical_count} Critical Conflict(s)"),
    }


def _enrich_version(conn: sqlite3.Connection, row: dict, *, include_live_validation: bool = False) -> dict:
    d = dict(row)
    d.pop("grid_snapshot_json", None)
    d["state_label"] = STATE_LABELS.get(d.get("state", ""), d.get("state", ""))
    try:
        d["validation_summary"] = json.loads(d.get("validation_summary_json") or "{}")
    except Exception:
        d["validation_summary"] = {}
    d.pop("validation_summary_json", None)
    if d.get("session_id"):
        srow = _one(conn, "SELECT session_name FROM academic_sessions WHERE id=?", (d["session_id"],))
        if srow:
            d["session_name"] = srow["session_name"]
    d.setdefault("session_name", d.get("session") or "2026-27")
    d["slots_count"] = conn.execute(
        "SELECT COUNT(*) FROM v2_cells WHERE version_id=? AND subject_id IS NOT NULL AND teacher_id IS NOT NULL",
        (d["id"],),
    ).fetchone()[0]
    if include_live_validation or not d["validation_summary"]:
        d["validation_summary"] = validate_version_for_approval(conn, d["id"])
    return d


def list_approval_versions(conn: sqlite3.Connection, *, status_filter: str | None = None, session_id: int | None = None) -> dict:
    ensure_timetable_approval_schema(conn)
    where = ["1=1"]
    args: list = []
    sf = str(status_filter or "").strip().upper()
    if sf and sf != "ALL":
        if sf == "PENDING_REVIEW":
            where.append("v.state IN ('SUBMITTED_FOR_APPROVAL', 'UNDER_PRINCIPAL_REVIEW')")
        elif sf == "NEEDS_REVISION":
            where.append("v.state IN ('REJECTED', 'RETURNED_FOR_CORRECTION')")
        elif sf in ALL_STATES:
            where.append("v.state = ?")
            args.append(sf)
    if session_id:
        where.append("v.session_id = ?")
        args.append(int(session_id))

    rows = _rows(
        conn,
        f"""SELECT v.* FROM v2_versions v
            WHERE {' AND '.join(where)}
            ORDER BY CASE v.state
                WHEN 'SUBMITTED_FOR_APPROVAL' THEN 0
                WHEN 'UNDER_PRINCIPAL_REVIEW' THEN 1
                WHEN 'APPROVED' THEN 2
                WHEN 'PUBLISHED' THEN 3
                WHEN 'VALIDATED' THEN 4
                WHEN 'RETURNED_FOR_CORRECTION' THEN 5
                WHEN 'REJECTED' THEN 6
                WHEN 'DRAFT' THEN 7
                ELSE 8 END, v.id DESC""",
        args,
    )
    items = [_enrich_version(conn, r) for r in rows]
    pending_count = conn.execute(
        "SELECT COUNT(*) FROM v2_versions WHERE state IN ('SUBMITTED_FOR_APPROVAL', 'UNDER_PRINCIPAL_REVIEW')"
    ).fetchone()[0]
    pub_row = _one(conn, "SELECT * FROM v2_versions WHERE state='PUBLISHED' ORDER BY id DESC LIMIT 1")
    sess_rows = _rows(
        conn,
        """SELECT DISTINCT COALESCE(s.session_name, NULLIF(v.session, ''), '2026-27') AS sname
           FROM v2_versions v
           LEFT JOIN academic_sessions s ON s.id = v.session_id""",
    )
    sessions = sorted({r["sname"] for r in sess_rows if r.get("sname")})
    act = admin_modules.get_active_session(conn)
    if act and act.get("session_name") and act["session_name"] not in sessions:
        sessions.append(act["session_name"])
        sessions.sort()
    wing_rows = _rows(conn, "SELECT DISTINCT LOWER(COALESCE(NULLIF(wing, ''), 'secondary')) AS w FROM v2_versions")
    wings = sorted({r["w"] for r in wing_rows if r.get("w")}) or ["secondary"]
    return {
        "items": items,
        "pending_count": int(pending_count or 0),
        "published_version": _enrich_version(conn, pub_row) if pub_row else None,
        "freeze_status": get_freeze_status(conn),
        "sessions": sessions,
        "wings": wings,
        "total": len(items),
    }


def _compute_version_workload(conn: sqlite3.Connection, cells: list[dict]) -> tuple[list[dict], dict]:
    """Compute distinct actual weekly periods vs section coverage periods for a version's cells."""
    limits_by_tid: dict[int, int] = {}
    has_sp = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='erp_staff_profiles'").fetchone()
    if has_sp:
        for sp in _rows(
            conn,
            "SELECT teacher_id, COALESCE(max_weekly_periods, 30) AS max_weekly_periods FROM erp_staff_profiles WHERE teacher_id IS NOT NULL",
        ):
            val = int(sp["max_weekly_periods"] or 30)
            limits_by_tid[int(sp["teacher_id"])] = val if val > 0 else 30

    t_meta = {
        int(r["id"]): {
            "name": r["name"],
            "department": r["department"] or "",
            "max_per_week": limits_by_tid.get(int(r["id"]), 30),
        }
        for r in _rows(conn, "SELECT id, name, COALESCE(department, '') AS department FROM teachers")
    }
    grouped: dict[int, dict] = {}
    for c in cells:
        tid = c.get("teacher_id")
        if not tid or not c.get("subject_id"):
            continue
        rec = grouped.setdefault(
            int(tid),
            {
                "slots": set(),
                "coverage": 0,
                "daily": {d: set() for d in range(6)},
                "fallback_name": c.get("teacher_name") or f"Teacher #{tid}",
            },
        )
        d = int(c["day"])
        p = int(c["period"])
        rec["slots"].add((d, p))
        rec["coverage"] += 1
        if 0 <= d < 6:
            rec["daily"][d].add(p)

    rows: list[dict] = []
    for tid, rec in grouped.items():
        meta = t_meta.get(tid, {})
        actual = len(rec["slots"])
        coverage = rec["coverage"]
        combined = max(0, coverage - actual)
        daily_counts = [len(rec["daily"][d]) for d in range(6)]
        max_daily = max(daily_counts) if daily_counts else 0
        limit = meta.get("max_per_week", 30)
        if actual > limit:
            status = "OVERLOADED"
        elif actual >= max(1, limit - 2):
            status = "HIGH"
        else:
            status = "BALANCED"
        rows.append({
            "teacher_id": tid,
            "teacher_name": meta.get("name") or rec["fallback_name"],
            "department": meta.get("department", ""),
            "actual_weekly_periods": actual,
            "section_coverage_periods": coverage,
            "combined_periods": combined,
            "daily_counts": daily_counts,
            "max_daily": max_daily,
            "max_per_week": limit,
            "status": status,
        })

    rows.sort(key=lambda r: (-r["actual_weekly_periods"], r["teacher_name"]))
    counts = [r["actual_weekly_periods"] for r in rows]
    stats = {
        "teacher_count": len(rows),
        "min_periods": min(counts) if counts else 0,
        "avg_periods": round(sum(counts) / len(counts), 1) if counts else 0.0,
        "max_periods": max(counts) if counts else 0,
        "overloaded_count": sum(1 for r in rows if r["status"] == "OVERLOADED"),
        "combined_teachers_count": sum(1 for r in rows if r["combined_periods"] > 0),
    }
    return rows, stats


def get_version_detail(conn: sqlite3.Connection, version_id: int) -> dict:
    ensure_timetable_approval_schema(conn)
    ver = _one(conn, "SELECT * FROM v2_versions WHERE id=?", (int(version_id),))
    if not ver:
        raise TimetableApprovalError(404, "Timetable version not found.")

    validation = validate_version_for_approval(conn, int(version_id))
    cells = [c for c in _version_cells(conn, int(version_id)) if c.get("subject_id") and c.get("teacher_id")]

    by_section: dict[int, dict] = {}
    by_teacher: dict[int, dict] = {}
    for c in cells:
        sec_id = c["section_id"]
        if sec_id not in by_section:
            by_section[sec_id] = {
                "section_id": sec_id,
                "class_id": c["class_id"],
                "class_name": c["class_name"],
                "section_name": c["section_name"],
                "section_label": f"{c['class_name']} - {c['section_name']}",
                "stream": c.get("stream") or "",
                "room": c.get("effective_room") or "",
                "slots": [],
            }
        by_section[sec_id]["slots"].append({
            "day": c["day"],
            "day_name": v2_engine.DAYS[c["day"]] if 0 <= c["day"] < len(v2_engine.DAYS) else str(c["day"]),
            "period": c["period"],
            "subject_id": c["subject_id"],
            "subject_name": c.get("subject_name") or "",
            "subject_code": c.get("subject_code") or "",
            "subject_type": c.get("subject_type") or "Core",
            "subject_color": c.get("subject_color") or "#6366f1",
            "teacher_id": c["teacher_id"],
            "teacher_name": c.get("teacher_name") or "",
            "room_label": c.get("effective_room") or "",
        })

        tid = c["teacher_id"]
        if tid not in by_teacher:
            by_teacher[tid] = {
                "teacher_id": tid,
                "teacher_name": c.get("teacher_name") or "",
                "slots": [],
            }
        by_teacher[tid]["slots"].append({
            "day": c["day"],
            "day_name": v2_engine.DAYS[c["day"]] if 0 <= c["day"] < len(v2_engine.DAYS) else str(c["day"]),
            "period": c["period"],
            "section_id": sec_id,
            "section_label": f"{c['class_name']} - {c['section_name']}",
            "subject_name": c.get("subject_name") or "",
            "subject_code": c.get("subject_code") or "",
            "room_label": c.get("effective_room") or "",
        })

    history = _rows(
        conn,
        "SELECT * FROM erp_timetable_approval_history WHERE version_id=? ORDER BY id DESC",
        (int(version_id),),
    )

    workload_summary, workload_stats = _compute_version_workload(conn, cells)

    return {
        "version": _enrich_version(conn, ver, include_live_validation=True),
        "validation": validation,
        "workload_summary": workload_summary,
        "workload_stats": workload_stats,
        "class_section_view": sorted(by_section.values(), key=lambda x: (x["class_id"], x["section_name"])),
        "teacher_view": sorted(by_teacher.values(), key=lambda x: x["teacher_name"]),
        "history": history,
    }


def compare_versions(conn: sqlite3.Connection, base_version_id: int, target_version_id: int) -> dict:
    """Compare two timetable versions slot-by-slot and compute per-teacher workload deltas."""
    ensure_timetable_approval_schema(conn)
    base_ver = _one(conn, "SELECT * FROM v2_versions WHERE id=?", (int(base_version_id),))
    if not base_ver:
        raise TimetableApprovalError(404, f"Base timetable version #{base_version_id} not found.")
    target_ver = _one(conn, "SELECT * FROM v2_versions WHERE id=?", (int(target_version_id),))
    if not target_ver:
        raise TimetableApprovalError(404, f"Target timetable version #{target_version_id} not found.")

    base_cells = [c for c in _version_cells(conn, int(base_version_id)) if c.get("subject_id") and c.get("teacher_id")]
    target_cells = [c for c in _version_cells(conn, int(target_version_id)) if c.get("subject_id") and c.get("teacher_id")]

    sec_meta: dict[int, tuple[int, str]] = {}

    def _group(cells_list: list[dict]) -> dict[tuple[int, int, int], list[dict]]:
        mp: dict[tuple[int, int, int], list[dict]] = {}
        for c in cells_list:
            sid = int(c["section_id"])
            sec_meta[sid] = (int(c.get("class_id") or 0), f"{c['class_name']} - {c['section_name']}")
            key = (sid, int(c["day"]), int(c["period"]))
            mp.setdefault(key, []).append({
                "subject_id": int(c["subject_id"]),
                "subject_name": c.get("subject_name") or "",
                "subject_code": c.get("subject_code") or "",
                "teacher_id": int(c["teacher_id"]),
                "teacher_name": c.get("teacher_name") or "",
                "room_label": c.get("effective_room") or "",
            })
        for key in mp:
            mp[key].sort(key=lambda e: (e["subject_id"], e["teacher_id"], e["room_label"]))
        return mp

    def _sig(entries: list[dict]) -> list[tuple]:
        return [(e["subject_id"], e["teacher_id"], e["room_label"]) for e in entries]

    base_map = _group(base_cells)
    target_map = _group(target_cells)
    all_keys = sorted(
        set(base_map.keys()) | set(target_map.keys()),
        key=lambda k: (sec_meta.get(k[0], (0, ""))[0], sec_meta.get(k[0], (0, ""))[1], k[1], k[2]),
    )

    added = removed = changed = unchanged = 0
    diffs: list[dict] = []
    for k in all_keys:
        b_entries = base_map.get(k, [])
        t_entries = target_map.get(k, [])
        if b_entries and t_entries:
            if _sig(b_entries) == _sig(t_entries):
                unchanged += 1
                continue
            change_type = "CHANGED"
            changed += 1
        elif t_entries:
            change_type = "ADDED"
            added += 1
        else:
            change_type = "REMOVED"
            removed += 1
        sid, day, period = k
        _, sec_lbl = sec_meta.get(sid, (0, f"Section #{sid}"))
        day_name = v2_engine.DAYS[day] if 0 <= day < len(v2_engine.DAYS) else str(day)
        diffs.append({
            "change": change_type,
            "section_id": sid,
            "section_label": sec_lbl,
            "day": day,
            "day_name": day_name,
            "period": period,
            "before": b_entries,
            "after": t_entries,
        })

    base_wl, _ = _compute_version_workload(conn, base_cells)
    target_wl, _ = _compute_version_workload(conn, target_cells)
    base_wl_map = {r["teacher_id"]: r for r in base_wl}
    target_wl_map = {r["teacher_id"]: r for r in target_wl}
    teacher_deltas: list[dict] = []
    for tid in set(base_wl_map.keys()) | set(target_wl_map.keys()):
        b_row = base_wl_map.get(tid)
        t_row = target_wl_map.get(tid)
        before_p = b_row["actual_weekly_periods"] if b_row else 0
        after_p = t_row["actual_weekly_periods"] if t_row else 0
        before_cov = b_row["section_coverage_periods"] if b_row else 0
        after_cov = t_row["section_coverage_periods"] if t_row else 0
        if before_p != after_p or before_cov != after_cov:
            ref = t_row or b_row
            teacher_deltas.append({
                "teacher_id": tid,
                "teacher_name": ref["teacher_name"],
                "department": ref.get("department", ""),
                "before_periods": before_p,
                "after_periods": after_p,
                "delta": after_p - before_p,
                "before_coverage": before_cov,
                "after_coverage": after_cov,
            })
    teacher_deltas.sort(key=lambda r: (-abs(r["delta"]), r["teacher_name"]))

    return {
        "base_version": _enrich_version(conn, base_ver),
        "target_version": _enrich_version(conn, target_ver),
        "summary": {
            "added": added,
            "removed": removed,
            "changed": changed,
            "unchanged": unchanged,
            "total_diffs": added + removed + changed,
            "base_slots": len(base_cells),
            "target_slots": len(target_cells),
            "teachers_impacted": len(teacher_deltas),
        },
        "diffs": diffs,
        "teacher_deltas": teacher_deltas,
    }


def _copy_live_secondary_to_version(conn: sqlite3.Connection, version_id: int, wing: str = "secondary") -> str:
    conn.execute("DELETE FROM v2_cells WHERE version_id=?", (int(version_id),))
    sec_rows = _rows(
        conn,
        """SELECT tt.section_id, tt.day, tt.period, a.subject_id, tt.teacher_id,
                  COALESCE(s.room, '') AS room_label,
                  CASE WHEN tt.period = 1 AND s.class_teacher_id = tt.teacher_id THEN 1 ELSE 0 END AS is_p1
           FROM timetable tt
           JOIN assignments a ON a.id = tt.assignment_id
           JOIN sections s ON s.id = tt.section_id
           JOIN classes c ON c.id = s.class_id
           WHERE (? = 'all' OR COALESCE(c.wing, 'secondary') = ?)""",
        (wing, wing),
    )
    for r in sec_rows:
        conn.execute(
            """INSERT OR IGNORE INTO v2_cells
               (version_id, section_id, group_code, day, period, subject_id, teacher_id, room_label, is_p1_locked)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (int(version_id), r["section_id"], "ALL", r["day"], r["period"], r["subject_id"], r["teacher_id"], r["room_label"], r["is_p1"]),
        )
    cells = _rows(conn, "SELECT * FROM v2_cells WHERE version_id=?", (int(version_id),))
    return v2_engine.compute_grid_hash(cells)


def create_draft_revision(conn: sqlite3.Connection, data: dict, actor: dict, *, ip: str = "") -> dict:
    """Create a fresh DRAFT revision from an existing version or the working timetable without altering published versions."""
    ensure_timetable_approval_schema(conn)
    if (actor or {}).get("role") not in ("principal", "academic"):
        raise TimetableApprovalError(403, "Only Academic In-Charge or Principal can create timetable draft revisions.")

    b = data or {}
    src_id = b.get("source_version_id")
    use_working = b.get("from_working", True)
    act = admin_modules.get_active_session(conn)
    act_sid = act["id"] if act else None
    sess_label = (act.get("session_name") if act else None) or "2026-27"

    src_ver = None
    if src_id:
        src_ver = _one(conn, "SELECT * FROM v2_versions WHERE id=?", (int(src_id),))
        if not src_ver:
            raise TimetableApprovalError(404, "Source timetable version not found.")

    cnt = conn.execute("SELECT COUNT(*) FROM v2_versions").fetchone()[0] + 1
    wing = (b.get("wing") or (src_ver["wing"] if src_ver else "secondary") or "secondary").strip().lower()
    name = str(b.get("name") or f"Timetable {sess_label} · R{cnt}").strip()[:100]
    mode = (src_ver["mode"] if src_ver else "MANUAL")
    cur = conn.execute(
        """INSERT INTO v2_versions
           (name, session, session_id, wing, mode, state, parent_version_id, seed, time_limit, created_by)
           VALUES (?,?,?,?,?,'DRAFT',?,?,?,?)""",
        (name, sess_label, act_sid, wing, mode, src_ver["id"] if src_ver else None, 42, 10, actor["username"]),
    )
    new_id = cur.lastrowid

    if src_ver and not use_working:
        for c in _rows(conn, "SELECT * FROM v2_cells WHERE version_id=?", (src_ver["id"],)):
            conn.execute(
                """INSERT INTO v2_cells
                   (version_id, section_id, group_code, day, period, subject_id, teacher_id, room_label, is_p1_locked, is_locked, origin)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (new_id, c["section_id"], c["group_code"], c["day"], c["period"], c["subject_id"], c["teacher_id"],
                 c["room_label"], c["is_p1_locked"], c.get("is_locked") or 0, c.get("origin") or "AUTO"),
            )
        gh = v2_engine.compute_grid_hash(_rows(conn, "SELECT * FROM v2_cells WHERE version_id=?", (new_id,)))
    else:
        gh = _copy_live_secondary_to_version(conn, new_id, wing=wing)

    scope = _scope_summary(conn, new_id, wing=wing)
    val = validate_version_for_approval(conn, new_id)
    conn.execute(
        """UPDATE v2_versions
           SET grid_hash=?, class_scope=?, section_scope=?, stream_scope=?,
               validation_summary_json=?, updated_at=CURRENT_TIMESTAMP
           WHERE id=?""",
        (gh, scope["class_scope"], scope["section_scope"], scope["stream_scope"], json.dumps(val), new_id),
    )
    _log_history(
        conn,
        new_id,
        from_state="",
        to_state="DRAFT",
        action="CREATE_REVISION",
        actor=actor,
        remarks=str(b.get("remarks") or "Created new draft timetable revision"),
        validation=val,
    )
    ef.log_audit(
        conn,
        user=actor,
        module_code="timetable",
        action="TIMETABLE_DRAFT_CREATED",
        entity_type="v2_versions",
        entity_id=str(new_id),
        summary=f"Created draft timetable '{name}' (#{new_id})",
        after={"version_id": new_id, "state": "DRAFT", "parent_version_id": src_ver["id"] if src_ver else None},
        ip=ip,
    )
    return {"version": _enrich_version(conn, _one(conn, "SELECT * FROM v2_versions WHERE id=?", (new_id,)))}


def sync_draft_from_live_timetable(conn: sqlite3.Connection, version_id: int, actor: dict, *, ip: str = "") -> dict:
    ensure_timetable_approval_schema(conn)
    if (actor or {}).get("role") not in ("principal", "academic"):
        raise TimetableApprovalError(403, "Only Academic In-Charge or Principal can sync working timetable slots into a draft.")
    ver = _one(conn, "SELECT * FROM v2_versions WHERE id=?", (int(version_id),))
    if not ver:
        raise TimetableApprovalError(404, "Timetable version not found.")
    if ver["state"] not in EDITABLE_STATES:
        raise TimetableApprovalError(
            409,
            f"Cannot modify version in '{STATE_LABELS.get(ver['state'], ver['state'])}' state. Create a new Draft Revision instead.",
            "VERSION_LOCKED",
        )
    gh = _copy_live_secondary_to_version(conn, int(version_id), wing=ver.get("wing") or "secondary")
    scope = _scope_summary(conn, int(version_id), wing=ver.get("wing") or "secondary")
    val = validate_version_for_approval(conn, int(version_id))
    prev_state = ver["state"]
    conn.execute(
        """UPDATE v2_versions
           SET state='DRAFT', grid_hash=?, class_scope=?, section_scope=?, stream_scope=?,
               validation_summary_json=?, updated_at=CURRENT_TIMESTAMP
           WHERE id=?""",
        (gh, scope["class_scope"], scope["section_scope"], scope["stream_scope"], json.dumps(val), int(version_id)),
    )
    _log_history(
        conn,
        int(version_id),
        from_state=prev_state,
        to_state="DRAFT",
        action="SYNC_WORKING_GRID",
        actor=actor,
        remarks="Synchronized working timetable periods into draft",
        validation=val,
    )
    ef.log_audit(
        conn,
        user=actor,
        module_code="timetable",
        action="TIMETABLE_DRAFT_SYNCED",
        entity_type="v2_versions",
        entity_id=str(version_id),
        summary=f"Synchronized working timetable into version #{version_id}",
        ip=ip,
    )
    return {"version": _enrich_version(conn, _one(conn, "SELECT * FROM v2_versions WHERE id=?", (int(version_id),))), "validation": val}


def validate_version(conn: sqlite3.Connection, version_id: int, actor: dict, *, ip: str = "") -> dict:
    ensure_timetable_approval_schema(conn)
    if (actor or {}).get("role") not in ("principal", "academic"):
        raise TimetableApprovalError(403, "Only Academic In-Charge or Principal can validate timetable versions.")
    ver = _one(conn, "SELECT * FROM v2_versions WHERE id=?", (int(version_id),))
    if not ver:
        raise TimetableApprovalError(404, "Timetable version not found.")
    if ver["state"] not in EDITABLE_STATES:
        raise TimetableApprovalError(409, f"Version in state '{ver['state']}' cannot be re-validated.", "INVALID_STATE")

    cells = _rows(conn, "SELECT * FROM v2_cells WHERE version_id=?", (int(version_id),))
    gh = v2_engine.compute_grid_hash(cells)
    scope = _scope_summary(conn, int(version_id), wing=ver.get("wing") or "secondary")
    val = validate_version_for_approval(conn, int(version_id))
    prev_state = ver["state"]
    next_state = "VALIDATED" if val["valid"] else "DRAFT"
    conn.execute(
        """UPDATE v2_versions
           SET state=?, grid_hash=?, class_scope=?, section_scope=?, stream_scope=?,
               validation_summary_json=?, updated_at=CURRENT_TIMESTAMP
           WHERE id=?""",
        (next_state, gh, scope["class_scope"], scope["section_scope"], scope["stream_scope"], json.dumps(val), int(version_id)),
    )
    _log_history(
        conn,
        int(version_id),
        from_state=prev_state,
        to_state=next_state,
        action="VALIDATE",
        actor=actor,
        remarks="Validation passed" if val["valid"] else f"Validation failed ({val['critical_count']} critical issue(s))",
        validation=val,
    )
    ef.log_audit(
        conn,
        user=actor,
        module_code="timetable",
        action="TIMETABLE_VALIDATED",
        entity_type="v2_versions",
        entity_id=str(version_id),
        summary=f"Validated timetable #{version_id}: valid={val['valid']} (critical={val['critical_count']})",
        ip=ip,
    )
    return {
        "ok": val["valid"],
        "validation": val,
        "version": _enrich_version(conn, _one(conn, "SELECT * FROM v2_versions WHERE id=?", (int(version_id),))),
    }


def submit_for_approval(conn: sqlite3.Connection, version_id: int, data: dict, actor: dict, *, ip: str = "") -> dict:
    ensure_timetable_approval_schema(conn)
    if (actor or {}).get("role") not in ("principal", "academic"):
        ef.log_audit(
            conn, user=actor, module_code="timetable", action="ACCESS_DENIED",
            entity_type="v2_versions", entity_id=str(version_id), status="DENIED",
            summary=f"Blocked timetable submission by unauthorized role '{(actor or {}).get('role')}'",
            ip=ip,
        )
        raise TimetableApprovalError(403, "Only Academic In-Charge or Principal can submit a timetable for approval.")

    ver = _one(conn, "SELECT * FROM v2_versions WHERE id=?", (int(version_id),))
    if not ver:
        raise TimetableApprovalError(404, "Timetable version not found.")
    if ver["state"] not in EDITABLE_STATES:
        raise TimetableApprovalError(
            409,
            f"Only Draft, Validated, Rejected, or Returned timetables can be submitted (current: {STATE_LABELS.get(ver['state'], ver['state'])}).",
            "INVALID_STATE",
        )

    cells = _rows(conn, "SELECT * FROM v2_cells WHERE version_id=?", (int(version_id),))
    val = validate_version_for_approval(conn, int(version_id))
    if val["placed_slots"] == 0:
        raise TimetableApprovalError(409, "Cannot submit an empty timetable. Generate or place timetable periods first.", "EMPTY_TIMETABLE")
    if not val["valid"]:
        raise TimetableApprovalError(
            409,
            f"Cannot submit for approval: {val['critical_count']} critical scheduling conflict(s) detected. Resolve conflicts first.",
            "CRITICAL_CONFLICTS",
        )

    gh = v2_engine.compute_grid_hash(cells)
    scope = _scope_summary(conn, int(version_id), wing=ver.get("wing") or "secondary")
    remarks = str((data or {}).get("remarks") or "").strip()[:500]
    prev_state = ver["state"]

    conn.execute(
        """UPDATE v2_versions
           SET state='SUBMITTED_FOR_APPROVAL', grid_hash=?, class_scope=?, section_scope=?, stream_scope=?,
               submitted_by_user_id=?, submitted_by=?, submitted_at=CURRENT_TIMESTAMP,
               rejection_remarks='', validation_summary_json=?, grid_snapshot_json=?,
               updated_at=CURRENT_TIMESTAMP
           WHERE id=?""",
        (
            gh, scope["class_scope"], scope["section_scope"], scope["stream_scope"],
            actor.get("id"), actor["username"],
            json.dumps(val), json.dumps(cells, default=str),
            int(version_id),
        ),
    )
    was_returned = bool(
        prev_state in ("REJECTED", "RETURNED_FOR_CORRECTION")
        or conn.execute(
            "SELECT 1 FROM erp_timetable_approval_history WHERE version_id=? AND action IN ('REJECT','RETURN') LIMIT 1",
            (int(version_id),),
        ).fetchone()
    )
    _log_history(
        conn,
        int(version_id),
        from_state=prev_state,
        to_state="SUBMITTED_FOR_APPROVAL",
        action="RESUBMIT" if was_returned else "SUBMIT",
        actor=actor,
        remarks=remarks or "Submitted to Principal for clearance and approval",
        validation=val,
    )
    _notify(
        conn,
        target_role="principal",
        category="APPROVAL_SUBMITTED",
        title=f"Timetable Submitted for Approval: {ver['name']}",
        message=f"{actor.get('full_name') or actor['username']} submitted '{ver['name']}' ({scope['section_scope']}) for Principal review and approval.",
        actor=actor,
    )
    ef.log_audit(
        conn,
        user=actor,
        module_code="timetable",
        action="TIMETABLE_SUBMITTED",
        entity_type="v2_versions",
        entity_id=str(version_id),
        summary=f"{actor['username']} submitted timetable '{ver['name']}' for Principal approval",
        after={"state": "SUBMITTED_FOR_APPROVAL", "grid_hash": gh, "warnings": val["warning_count"]},
        reason=remarks,
        ip=ip,
    )
    return {"ok": True, "version": _enrich_version(conn, _one(conn, "SELECT * FROM v2_versions WHERE id=?", (int(version_id),))), "validation": val}


def revise_rejected_version(conn: sqlite3.Connection, version_id: int, actor: dict, *, ip: str = "") -> dict:
    ensure_timetable_approval_schema(conn)
    if (actor or {}).get("role") not in ("principal", "academic"):
        raise TimetableApprovalError(403, "Only Academic In-Charge or Principal can revise a returned or rejected timetable.")
    ver = _one(conn, "SELECT * FROM v2_versions WHERE id=?", (int(version_id),))
    if not ver:
        raise TimetableApprovalError(404, "Timetable version not found.")
    if ver["state"] not in ("REJECTED", "RETURNED_FOR_CORRECTION"):
        raise TimetableApprovalError(409, "Only Rejected or Returned timetables can be reopened for revision.", "INVALID_STATE")
    prev_state = ver["state"]
    conn.execute("UPDATE v2_versions SET state='DRAFT', updated_at=CURRENT_TIMESTAMP WHERE id=?", (int(version_id),))
    _log_history(
        conn,
        int(version_id),
        from_state=prev_state,
        to_state="DRAFT",
        action="REOPEN_FOR_REVISION",
        actor=actor,
        remarks="Reopened as Draft for correction and re-validation",
    )
    ef.log_audit(
        conn,
        user=actor,
        module_code="timetable",
        action="TIMETABLE_REVISED",
        entity_type="v2_versions",
        entity_id=str(version_id),
        summary=f"{actor['username']} reopened timetable '{ver['name']}' from {prev_state} to DRAFT",
        ip=ip,
    )
    return {"ok": True, "version": _enrich_version(conn, _one(conn, "SELECT * FROM v2_versions WHERE id=?", (int(version_id),)))}


def start_principal_review(conn: sqlite3.Connection, version_id: int, actor: dict, *, ip: str = "") -> dict:
    ensure_timetable_approval_schema(conn)
    _require_principal(conn, actor, "start_review", str(version_id), ip=ip)
    ver = _one(conn, "SELECT * FROM v2_versions WHERE id=?", (int(version_id),))
    if not ver:
        raise TimetableApprovalError(404, "Timetable version not found.")
    if ver["state"] != "SUBMITTED_FOR_APPROVAL":
        raise TimetableApprovalError(409, f"Version must be Submitted for Approval to start Principal review (current: {ver['state']}).", "INVALID_STATE")
    conn.execute(
        """UPDATE v2_versions
           SET state='UNDER_PRINCIPAL_REVIEW', reviewed_by_user_id=?, reviewed_by=?, reviewed_at=CURRENT_TIMESTAMP,
               updated_at=CURRENT_TIMESTAMP
           WHERE id=?""",
        (actor.get("id"), actor["username"], int(version_id)),
    )
    _log_history(
        conn,
        int(version_id),
        from_state="SUBMITTED_FOR_APPROVAL",
        to_state="UNDER_PRINCIPAL_REVIEW",
        action="START_REVIEW",
        actor=actor,
        remarks="Principal opened submission for review",
    )
    ef.log_audit(
        conn,
        user=actor,
        module_code="timetable",
        action="TIMETABLE_REVIEW_STARTED",
        entity_type="v2_versions",
        entity_id=str(version_id),
        summary=f"Principal {actor['username']} started review of '{ver['name']}'",
        ip=ip,
    )
    return {"ok": True, "version": _enrich_version(conn, _one(conn, "SELECT * FROM v2_versions WHERE id=?", (int(version_id),)))}


def approve_version(conn: sqlite3.Connection, version_id: int, data: dict, actor: dict, *, ip: str = "", auto_publish: bool = False) -> dict:
    ensure_timetable_approval_schema(conn)
    _require_principal(conn, actor, "approve", str(version_id), ip=ip)

    ver = _one(conn, "SELECT * FROM v2_versions WHERE id=?", (int(version_id),))
    if not ver:
        raise TimetableApprovalError(404, "Timetable version not found.")
    if ver["state"] not in REVIEWABLE_STATES:
        raise TimetableApprovalError(
            409,
            f"Only Submitted or Under Review timetables can be approved (current: {STATE_LABELS.get(ver['state'], ver['state'])}).",
            "INVALID_STATE",
        )

    # Verify version has not mutated since submission
    live_cells = _rows(conn, "SELECT * FROM v2_cells WHERE version_id=?", (int(version_id),))
    current_hash = v2_engine.compute_grid_hash(live_cells)
    if ver.get("grid_hash") and ver["grid_hash"] != current_hash:
        raise TimetableApprovalError(409, "Submitted timetable data changed after submission. Academic In-Charge must re-validate and resubmit.", "OUTDATED_VERSION")

    val = validate_version_for_approval(conn, int(version_id))
    if val["placed_slots"] == 0:
        raise TimetableApprovalError(409, "Cannot approve an empty timetable.", "EMPTY_TIMETABLE")
    if not val["valid"]:
        raise TimetableApprovalError(
            409,
            f"Approval blocked: {val['critical_count']} critical scheduling conflict(s) found.",
            "CRITICAL_CONFLICTS",
        )

    remarks = str((data or {}).get("remarks") or "").strip()[:500]
    prev_state = ver["state"]
    conn.execute(
        """UPDATE v2_versions
           SET state='APPROVED', approved_by_user_id=?, approved_by=?, approved_at=CURRENT_TIMESTAMP,
               reviewed_by_user_id=COALESCE(reviewed_by_user_id, ?),
               reviewed_by=COALESCE(NULLIF(reviewed_by,''), ?),
               reviewed_at=COALESCE(NULLIF(reviewed_at,''), CURRENT_TIMESTAMP),
               validation_summary_json=?, updated_at=CURRENT_TIMESTAMP
           WHERE id=?""",
        (actor.get("id"), actor["username"], actor.get("id"), actor["username"], json.dumps(val), int(version_id)),
    )
    _log_history(
        conn,
        int(version_id),
        from_state=prev_state,
        to_state="APPROVED",
        action="APPROVE",
        actor=actor,
        remarks=remarks or "Approved and cleared by Principal",
        validation=val,
    )
    _notify(
        conn,
        target_role="academic",
        category="APPROVAL_APPROVED",
        title=f"Timetable Approved: {ver['name']}",
        message=f"Principal {actor.get('full_name') or actor['username']} approved timetable '{ver['name']}'.",
        actor=actor,
    )
    ef.log_audit(
        conn,
        user=actor,
        module_code="timetable",
        action="TIMETABLE_APPROVED",
        entity_type="v2_versions",
        entity_id=str(version_id),
        summary=f"Principal {actor['username']} approved timetable '{ver['name']}'",
        after={"state": "APPROVED", "grid_hash": current_hash},
        reason=remarks,
        ip=ip,
    )

    if auto_publish:
        return publish_version(conn, int(version_id), data, actor, ip=ip)
    return {"ok": True, "version": _enrich_version(conn, _one(conn, "SELECT * FROM v2_versions WHERE id=?", (int(version_id),))), "validation": val}


def publish_version(conn: sqlite3.Connection, version_id: int, data: dict, actor: dict, *, ip: str = "") -> dict:
    ensure_timetable_approval_schema(conn)
    _require_principal(conn, actor, "publish", str(version_id), ip=ip)

    ver = _one(conn, "SELECT * FROM v2_versions WHERE id=?", (int(version_id),))
    if not ver:
        raise TimetableApprovalError(404, "Timetable version not found.")
    if ver["state"] != "APPROVED":
        raise TimetableApprovalError(
            409,
            f"Only Principal-approved timetables can be published (current: {STATE_LABELS.get(ver['state'], ver['state'])}).",
            "APPROVAL_REQUIRED",
        )

    live_cells = _rows(conn, "SELECT * FROM v2_cells WHERE version_id=?", (int(version_id),))
    current_hash = v2_engine.compute_grid_hash(live_cells)
    if ver.get("grid_hash") and ver["grid_hash"] != current_hash:
        raise TimetableApprovalError(409, "Timetable grid hash mismatch; version requires fresh validation and approval.", "OUTDATED_VERSION")

    val = validate_version_for_approval(conn, int(version_id))
    if val["placed_slots"] == 0 or not val["valid"]:
        raise TimetableApprovalError(409, "Cannot publish timetable with critical conflicts or no slots.", "CRITICAL_CONFLICTS")

    # Supersede previously published versions for the same wing
    wing = ver.get("wing") or "secondary"
    prev_pubs = _rows(conn, "SELECT * FROM v2_versions WHERE state='PUBLISHED' AND COALESCE(wing,'secondary')=? AND id!=?", (wing, int(version_id)))
    for pp in prev_pubs:
        conn.execute("UPDATE v2_versions SET state='SUPERSEDED', is_frozen=0, updated_at=CURRENT_TIMESTAMP WHERE id=?", (pp["id"],))
        _log_history(
            conn,
            pp["id"],
            from_state="PUBLISHED",
            to_state="SUPERSEDED",
            action="SUPERSEDE",
            actor=actor,
            remarks=f"Superseded by official timetable version '{ver['name']}' (#{version_id})",
        )
        ef.log_audit(
            conn,
            user=actor,
            module_code="timetable",
            action="TIMETABLE_SUPERSEDED",
            entity_type="v2_versions",
            entity_id=str(pp["id"]),
            summary=f"Timetable '{pp['name']}' superseded by '{ver['name']}'",
            ip=ip,
        )

    remarks = str((data or {}).get("remarks") or "").strip()[:500]
    conn.execute(
        """UPDATE v2_versions
           SET state='PUBLISHED', published_by_user_id=?, published_by=?, published_at=CURRENT_TIMESTAMP,
               is_frozen=1, frozen_by=?, frozen_at=CURRENT_TIMESTAMP,
               freeze_reason='Automatically frozen upon Principal publication',
               updated_at=CURRENT_TIMESTAMP
           WHERE id=?""",
        (actor.get("id"), actor["username"], actor["username"], int(version_id)),
    )

    # Atomically publish official slots and synchronize Secondary working timetable
    conn.execute("DELETE FROM erp_timetable_published_slots")
    act = admin_modules.get_active_session(conn)
    act_sid = ver.get("session_id") or (act["id"] if act else None)
    valid_cells = [c for c in _version_cells(conn, int(version_id)) if c.get("subject_id") and c.get("teacher_id")]
    for c in valid_cells:
        conn.execute(
            """INSERT INTO erp_timetable_published_slots
               (version_id, session_id, section_id, day, period, subject_id, teacher_id, room_label, published_at)
               VALUES (?,?,?,?,?,?,?,?,CURRENT_TIMESTAMP)""",
            (int(version_id), act_sid, c["section_id"], c["day"], c["period"], c["subject_id"], c["teacher_id"], c.get("effective_room") or ""),
        )

    # Sync live timetable table with published slots for consistency across exports/views
    if wing == "secondary":
        conn.execute(
            """DELETE FROM timetable WHERE section_id IN (
                   SELECT s.id FROM sections s JOIN classes c ON c.id=s.class_id WHERE COALESCE(c.wing,'secondary')='secondary'
               )"""
        )
        for c in valid_cells:
            asg = _one(conn, "SELECT id FROM assignments WHERE section_id=? AND subject_id=? AND teacher_id=? LIMIT 1",
                       (c["section_id"], c["subject_id"], c["teacher_id"]))
            if not asg:
                asg = _one(conn, "SELECT id FROM assignments WHERE section_id=? AND subject_id=? LIMIT 1",
                           (c["section_id"], c["subject_id"]))
            if asg:
                conn.execute(
                    "INSERT OR REPLACE INTO timetable (section_id, day, period, assignment_id, teacher_id) VALUES (?,?,?,?,?)",
                    (c["section_id"], c["day"], c["period"], asg["id"], c["teacher_id"]),
                )

    _log_history(
        conn,
        int(version_id),
        from_state="APPROVED",
        to_state="PUBLISHED",
        action="PUBLISH",
        actor=actor,
        remarks=remarks or "Officially published by Principal",
        validation=val,
    )
    _notify(
        conn,
        target_role="teacher",
        category="PUBLISHED",
        title=f"Official School Timetable Published: {ver['name']}",
        message=f"Principal {actor.get('full_name') or actor['username']} has published '{ver['name']}'. Check My Weekly Timetable / Teacher Portal for your schedule.",
        actor=actor,
    )
    _notify(
        conn,
        target_role="academic",
        category="PUBLISHED",
        title=f"Official Timetable Published: {ver['name']}",
        message=f"'{ver['name']}' is now officially published and live across portals.",
        actor=actor,
    )
    _notify(
        conn,
        target_role="office",
        category="PUBLISHED",
        title=f"Official Timetable Published: {ver['name']}",
        message=f"Official timetable '{ver['name']}' is published and available for Office printing and PDF/Excel export.",
        actor=actor,
    )
    ef.log_audit(
        conn,
        user=actor,
        module_code="timetable",
        action="TIMETABLE_PUBLISHED",
        entity_type="v2_versions",
        entity_id=str(version_id),
        summary=f"Principal {actor['username']} officially published timetable '{ver['name']}' ({len(valid_cells)} slot(s))",
        after={"state": "PUBLISHED", "slots_published": len(valid_cells), "grid_hash": current_hash},
        reason=remarks,
        ip=ip,
    )
    return {"ok": True, "version": _enrich_version(conn, _one(conn, "SELECT * FROM v2_versions WHERE id=?", (int(version_id),))), "slots_published": len(valid_cells)}


def reject_or_return_version(conn: sqlite3.Connection, version_id: int, action: str, remarks: str, actor: dict, *, ip: str = "") -> dict:
    ensure_timetable_approval_schema(conn)
    act = str(action or "").upper().strip()
    if act not in ("REJECT", "RETURN"):
        raise TimetableApprovalError(400, "Invalid rejection action (must be REJECT or RETURN).")
    _require_principal(conn, actor, act.lower(), str(version_id), ip=ip)

    ver = _one(conn, "SELECT * FROM v2_versions WHERE id=?", (int(version_id),))
    if not ver:
        raise TimetableApprovalError(404, "Timetable version not found.")
    if ver["state"] not in REVIEWABLE_STATES:
        raise TimetableApprovalError(409, f"Only Submitted or Under Review timetables can be rejected or returned (current: {ver['state']}).", "INVALID_STATE")

    clean_remarks = str(remarks or "").strip()
    if len(clean_remarks) < 5:
        raise TimetableApprovalError(400, "Mandatory Principal remarks (at least 5 characters) are required when rejecting or returning a timetable.")

    to_state = "REJECTED" if act == "REJECT" else "RETURNED_FOR_CORRECTION"
    prev_state = ver["state"]
    conn.execute(
        """UPDATE v2_versions
           SET state=?, rejection_remarks=?, reviewed_by_user_id=?, reviewed_by=?, reviewed_at=CURRENT_TIMESTAMP,
               updated_at=CURRENT_TIMESTAMP
           WHERE id=?""",
        (to_state, clean_remarks[:800], actor.get("id"), actor["username"], int(version_id)),
    )
    _log_history(
        conn,
        int(version_id),
        from_state=prev_state,
        to_state=to_state,
        action=act,
        actor=actor,
        remarks=clean_remarks,
    )
    _notify(
        conn,
        target_role="academic",
        category="APPROVAL_REJECTED" if act == "REJECT" else "APPROVAL_RETURNED",
        title=f"Timetable {'Rejected' if act == 'REJECT' else 'Returned for Correction'}: {ver['name']}",
        message=f"Principal remarks: {clean_remarks}",
        actor=actor,
    )
    ef.log_audit(
        conn,
        user=actor,
        module_code="timetable",
        action="TIMETABLE_REJECTED" if act == "REJECT" else "TIMETABLE_RETURNED",
        entity_type="v2_versions",
        entity_id=str(version_id),
        summary=f"Principal {actor['username']} {to_state.lower()} '{ver['name']}'",
        after={"state": to_state},
        reason=clean_remarks,
        ip=ip,
    )
    return {"ok": True, "version": _enrich_version(conn, _one(conn, "SELECT * FROM v2_versions WHERE id=?", (int(version_id),)))}


def withdraw_published_version(conn: sqlite3.Connection, version_id: int, reason: str, actor: dict, *, ip: str = "") -> dict:
    ensure_timetable_approval_schema(conn)
    _require_principal(conn, actor, "withdraw", str(version_id), ip=ip)

    ver = _one(conn, "SELECT * FROM v2_versions WHERE id=?", (int(version_id),))
    if not ver:
        raise TimetableApprovalError(404, "Timetable version not found.")
    if ver["state"] != "PUBLISHED":
        raise TimetableApprovalError(409, "Only an officially Published timetable can be withdrawn.", "INVALID_STATE")
    clean_reason = str(reason or "").strip()
    if len(clean_reason) < 5:
        raise TimetableApprovalError(400, "A withdrawal reason (at least 5 characters) is required.")

    conn.execute(
        """UPDATE v2_versions
           SET state='WITHDRAWN', is_frozen=0, rejection_remarks=?, updated_at=CURRENT_TIMESTAMP
           WHERE id=?""",
        (clean_reason[:800], int(version_id)),
    )
    conn.execute("DELETE FROM erp_timetable_published_slots WHERE version_id=?", (int(version_id),))
    _log_history(
        conn,
        int(version_id),
        from_state="PUBLISHED",
        to_state="WITHDRAWN",
        action="WITHDRAW",
        actor=actor,
        remarks=clean_reason,
    )
    _notify(
        conn,
        target_role="academic",
        category="APPROVAL_WITHDRAWN",
        title=f"Published Timetable Withdrawn: {ver['name']}",
        message=f"Principal {actor['username']} withdrew '{ver['name']}': {clean_reason}",
        actor=actor,
    )
    _notify(
        conn,
        target_role="teacher",
        category="APPROVAL_WITHDRAWN",
        title=f"Timetable Withdrawn: {ver['name']}",
        message=f"The previously published timetable '{ver['name']}' has been withdrawn pending revision.",
        actor=actor,
    )
    ef.log_audit(
        conn,
        user=actor,
        module_code="timetable",
        action="TIMETABLE_WITHDRAWN",
        entity_type="v2_versions",
        entity_id=str(version_id),
        summary=f"Principal {actor['username']} withdrew published timetable '{ver['name']}'",
        reason=clean_reason,
        ip=ip,
    )
    return {"ok": True, "version": _enrich_version(conn, _one(conn, "SELECT * FROM v2_versions WHERE id=?", (int(version_id),)))}


def get_official_published_timetable(
    conn: sqlite3.Connection,
    *,
    user: dict | None = None,
    section_id: int | None = None,
    teacher_id: int | None = None,
) -> dict:
    """Return strictly the Principal-approved & published official timetable slots."""
    ensure_timetable_approval_schema(conn)
    pub = _one(conn, "SELECT * FROM v2_versions WHERE state='PUBLISHED' ORDER BY id DESC LIMIT 1")
    if not pub:
        return {
            "published": False,
            "version": None,
            "items": [],
            "message": "No official timetable has been approved and published by the Principal yet.",
        }

    where = ["ps.version_id = ?"]
    args: list = [pub["id"]]

    role = (user or {}).get("role")
    if role == "teacher" and (user or {}).get("teacher_id"):
        teacher_id = int(user["teacher_id"])
    if teacher_id is not None:
        where.append("ps.teacher_id = ?")
        args.append(int(teacher_id))
    if section_id is not None:
        where.append("ps.section_id = ?")
        args.append(int(section_id))

    items = _rows(
        conn,
        f"""SELECT ps.day, ps.period, ps.section_id, ps.subject_id, ps.teacher_id,
                   COALESCE(NULLIF(ps.room_label, ''), s.room, '') AS room,
                   s.name AS section_name, COALESCE(s.stream, '') AS stream,
                   c.name AS class_name, c.wing,
                   c.name || ' - ' || s.name AS section_label,
                   sub.name AS subject_name, sub.code AS subject_code, sub.color AS subject_color, sub.subject_type,
                   t.name AS teacher_name
            FROM erp_timetable_published_slots ps
            JOIN sections s ON s.id = ps.section_id
            JOIN classes c ON c.id = s.class_id
            JOIN subjects sub ON sub.id = ps.subject_id
            JOIN teachers t ON t.id = ps.teacher_id
            WHERE {' AND '.join(where)}
            ORDER BY ps.day, ps.period, c.id, s.name""",
        args,
    )
    for it in items:
        it["day_name"] = v2_engine.DAYS[it["day"]] if 0 <= it["day"] < len(v2_engine.DAYS) else str(it["day"])

    return {
        "published": True,
        "version": _enrich_version(conn, pub),
        "items": items,
        "message": "",
    }


def get_freeze_status(conn: sqlite3.Connection, wing: str = "secondary") -> dict:
    """Return current freeze/lock status for the active official published timetable."""
    ensure_timetable_approval_schema(conn)
    w = (wing or "secondary").strip().lower()
    if w == "all":
        pub = _one(conn, "SELECT * FROM v2_versions WHERE state='PUBLISHED' ORDER BY id DESC LIMIT 1")
    else:
        pub = _one(
            conn,
            "SELECT * FROM v2_versions WHERE state='PUBLISHED' AND COALESCE(wing,'secondary')=? ORDER BY id DESC LIMIT 1",
            (w,),
        )
    if not pub:
        return {
            "has_published": False,
            "is_frozen": False,
            "version_id": None,
            "version_name": "",
            "frozen_by": "",
            "frozen_at": "",
            "freeze_reason": "",
            "unfrozen_by": "",
            "unfrozen_at": "",
            "unfreeze_reason": "",
        }
    return {
        "has_published": True,
        "is_frozen": bool(pub.get("is_frozen")),
        "version_id": pub["id"],
        "version_name": pub.get("name") or f"Version {pub['id']}",
        "frozen_by": pub.get("frozen_by") or "",
        "frozen_at": pub.get("frozen_at") or "",
        "freeze_reason": pub.get("freeze_reason") or "",
        "unfrozen_by": pub.get("unfrozen_by") or "",
        "unfrozen_at": pub.get("unfrozen_at") or "",
        "unfreeze_reason": pub.get("unfreeze_reason") or "",
    }


def assert_master_timetable_not_frozen(conn: sqlite3.Connection, wing: str = "secondary") -> None:
    """Block unauthorized direct working-timetable edits when an official timetable is frozen by Principal."""
    fs = get_freeze_status(conn, wing=wing)
    if fs["is_frozen"]:
        by = fs["frozen_by"] or "Principal"
        raise TimetableApprovalError(
            409,
            f"Official timetable '{fs['version_name']}' is frozen by {by}. Create a new Draft Revision or request the Principal to unfreeze before editing.",
            "TIMETABLE_FROZEN",
        )


def freeze_published_version(conn: sqlite3.Connection, version_id: int, reason: str, actor: dict, *, ip: str = "") -> dict:
    """Principal-only action to freeze/lock an officially published timetable."""
    ensure_timetable_approval_schema(conn)
    _require_principal(conn, actor, "freeze", str(version_id), ip=ip)
    ver = _one(conn, "SELECT * FROM v2_versions WHERE id=?", (int(version_id),))
    if not ver:
        raise TimetableApprovalError(404, "Timetable version not found.")
    if ver["state"] != "PUBLISHED":
        raise TimetableApprovalError(409, "Only an officially Published timetable can be frozen.", "INVALID_STATE")
    clean_reason = str(reason or "").strip()[:400] or "Frozen by Principal"
    conn.execute(
        """UPDATE v2_versions
           SET is_frozen=1, frozen_by=?, frozen_at=CURRENT_TIMESTAMP, freeze_reason=?,
               updated_at=CURRENT_TIMESTAMP
           WHERE id=?""",
        (actor["username"], clean_reason, int(version_id)),
    )
    _log_history(
        conn,
        int(version_id),
        from_state="PUBLISHED",
        to_state="PUBLISHED",
        action="FREEZE",
        actor=actor,
        remarks=clean_reason,
    )
    _notify(
        conn,
        target_role="academic",
        category="TIMETABLE_CHANGE",
        title=f"Official Timetable Frozen: {ver['name']}",
        message=f"Principal {actor['username']} froze '{ver['name']}': {clean_reason}. Further edits require a new Draft Revision.",
        actor=actor,
    )
    ef.log_audit(
        conn,
        user=actor,
        module_code="timetable",
        action="TIMETABLE_FROZEN",
        entity_type="v2_versions",
        entity_id=str(version_id),
        summary=f"Principal {actor['username']} froze published timetable '{ver['name']}'",
        after={"is_frozen": 1, "freeze_reason": clean_reason},
        reason=clean_reason,
        ip=ip,
    )
    return {"ok": True, "version": _enrich_version(conn, _one(conn, "SELECT * FROM v2_versions WHERE id=?", (int(version_id),))), "freeze_status": get_freeze_status(conn)}


def unfreeze_published_version(conn: sqlite3.Connection, version_id: int, reason: str, actor: dict, *, ip: str = "") -> dict:
    """Principal-only action to unfreeze a published timetable with mandatory audit reason."""
    ensure_timetable_approval_schema(conn)
    _require_principal(conn, actor, "unfreeze", str(version_id), ip=ip)
    ver = _one(conn, "SELECT * FROM v2_versions WHERE id=?", (int(version_id),))
    if not ver:
        raise TimetableApprovalError(404, "Timetable version not found.")
    if ver["state"] != "PUBLISHED":
        raise TimetableApprovalError(409, "Only an officially Published timetable can be unfrozen.", "INVALID_STATE")
    clean_reason = str(reason or "").strip()
    if len(clean_reason) < 5:
        raise TimetableApprovalError(400, "A mandatory reason (at least 5 characters) is required to unfreeze the official timetable.")
    conn.execute(
        """UPDATE v2_versions
           SET is_frozen=0, unfrozen_by=?, unfrozen_at=CURRENT_TIMESTAMP, unfreeze_reason=?,
               updated_at=CURRENT_TIMESTAMP
           WHERE id=?""",
        (actor["username"], clean_reason[:400], int(version_id)),
    )
    _log_history(
        conn,
        int(version_id),
        from_state="PUBLISHED",
        to_state="PUBLISHED",
        action="UNFREEZE",
        actor=actor,
        remarks=clean_reason,
    )
    _notify(
        conn,
        target_role="academic",
        category="TIMETABLE_CHANGE",
        title=f"Official Timetable Unfrozen: {ver['name']}",
        message=f"Principal {actor['username']} unfroze '{ver['name']}': {clean_reason}",
        actor=actor,
    )
    ef.log_audit(
        conn,
        user=actor,
        module_code="timetable",
        action="TIMETABLE_UNFROZEN",
        entity_type="v2_versions",
        entity_id=str(version_id),
        summary=f"Principal {actor['username']} unfroze published timetable '{ver['name']}'",
        after={"is_frozen": 0, "unfreeze_reason": clean_reason},
        reason=clean_reason,
        ip=ip,
    )
    return {"ok": True, "version": _enrich_version(conn, _one(conn, "SELECT * FROM v2_versions WHERE id=?", (int(version_id),))), "freeze_status": get_freeze_status(conn)}


def compute_live_teacher_workloads(
    conn: sqlite3.Connection,
    *,
    section_id: int | None = None,
    periods_per_day: int = 8,
    sat_periods: int = 4,
) -> list[dict]:
    """Single canonical workload engine reconciling actual teaching periods, section coverage, combined classes, practical/double periods, and configured duties."""
    days_list = list(getattr(scheduler, "DAY_NAMES", ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]))
    cap = 5 * int(periods_per_day) + int(sat_periods)

    limits_by_tid: dict[int, int] = {}
    has_sp = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='erp_staff_profiles'").fetchone()
    if has_sp:
        for sp in _rows(
            conn,
            "SELECT teacher_id, COALESCE(max_weekly_periods, 30) AS max_weekly_periods FROM erp_staff_profiles WHERE teacher_id IS NOT NULL",
        ):
            val = int(sp["max_weekly_periods"] or 30)
            limits_by_tid[int(sp["teacher_id"])] = val if val > 0 else 30

    ct_duties: dict[int, list[str]] = {}
    for sec_ct in _rows(
        conn,
        """SELECT s.class_teacher_id, c.name || ' - ' || s.name AS section_label
           FROM sections s JOIN classes c ON c.id = s.class_id
           WHERE s.class_teacher_id IS NOT NULL
           ORDER BY c.id, s.name""",
    ):
        ct_duties.setdefault(int(sec_ct["class_teacher_id"]), []).append(f"Class Teacher: {sec_ct['section_label']}")

    teachers = _rows(
        conn,
        """SELECT t.id, t.name, t.department,
                  (SELECT COALESCE(SUM(periods_per_week), 0) FROM assignments a WHERE a.teacher_id = t.id) AS assigned_classes
           FROM teachers t
           ORDER BY t.name""",
    )
    all_cells = _rows(
        conn,
        """SELECT tt.teacher_id, tt.section_id, tt.day, tt.period,
                  a.subject_id, sub.name AS subject, COALESCE(sub.subject_type, 'Core') AS subject_type,
                  sub.color, COALESCE(c.wing, 'secondary') AS wing, c.name || ' - ' || s.name AS section_label
           FROM timetable tt
           JOIN assignments a ON a.id = tt.assignment_id
           JOIN subjects sub ON sub.id = a.subject_id
           JOIN sections s ON s.id = tt.section_id
           JOIN classes c ON c.id = s.class_id
           ORDER BY tt.day, tt.period, c.id, s.name""",
    )

    by_teacher: dict[int, list[dict]] = {}
    for cell in all_cells:
        by_teacher.setdefault(int(cell["teacher_id"]), []).append(cell)

    sid = int(section_id) if section_id is not None and str(section_id).isdigit() else None
    out: list[dict] = []
    for t in teachers:
        tid = int(t["id"])
        t_cells = by_teacher.get(tid, [])
        daily_sets = [set() for _ in range(len(days_list))]
        sec_map: dict[tuple, int] = {}
        sec_classes = 0
        secondary_slots: set[tuple[int, int]] = set()
        hs_slots: set[tuple[int, int]] = set()
        practical_slots: set[tuple[int, int]] = set()
        seen_slots: dict[tuple[int, int], list[dict]] = {}
        by_sec_sub_day: dict[tuple[int, int, int], list[int]] = {}

        for c in t_cells:
            d = int(c["day"])
            p = int(c["period"])
            slot_key = (d, p)
            if sid is not None and int(c["section_id"]) == sid:
                sec_classes += 1
            b_key = (c["section_label"], c["subject"], c["color"])
            sec_map[b_key] = sec_map.get(b_key, 0) + 1
            seen_slots.setdefault(slot_key, []).append(c)
            if 0 <= d < len(days_list):
                daily_sets[d].add(p)
            if (c.get("wing") or "secondary") == "hs":
                hs_slots.add(slot_key)
            else:
                secondary_slots.add(slot_key)
            if scheduler._PRACTICAL_RE.search(c["subject"] or "") or "practical" in str(c.get("subject_type") or "").lower():
                practical_slots.add(slot_key)
            by_sec_sub_day.setdefault((int(c["section_id"]), int(c["subject_id"]), d), []).append(p)

        actual = len(seen_slots)
        coverage = len(t_cells)
        combined = max(0, coverage - actual)
        combined_details = []
        for (d, p), slist in sorted(seen_slots.items()):
            if len(slist) > 1:
                secs = list(dict.fromkeys(x["section_label"] for x in slist))
                sub_names = " / ".join(dict.fromkeys(x["subject"] for x in slist))
                dname = days_list[d] if 0 <= d < len(days_list) else str(d)
                combined_details.append({
                    "day": d,
                    "day_name": dname,
                    "period": p,
                    "subject": sub_names,
                    "sections": secs,
                    "label": f"{dname[:3]} P{p}: {sub_names} ({' + '.join(secs)})",
                })

        double_periods = 0
        for periods_on_day in by_sec_sub_day.values():
            ps = sorted(set(periods_on_day))
            for idx in range(len(ps) - 1):
                if ps[idx + 1] == ps[idx] + 1:
                    double_periods += 1

        daily_counts = [len(s) for s in daily_sets]
        duties = ct_duties.get(tid, [])
        max_wp = limits_by_tid.get(tid, 30)
        explanation = (
            f"Teaches {actual} actual period(s)/week covering {coverage} section-periods (+{combined} simultaneous combined period(s) counted once)."
            if combined > 0
            else ""
        )
        breakdown = [
            {"section_label": k[0], "subject": k[1], "color": k[2], "classes": cnt}
            for k, cnt in sorted(sec_map.items(), key=lambda x: (x[0][0], x[0][1]))
        ]
        out.append({
            "id": tid,
            "name": t["name"],
            "department": t["department"] or "—",
            "assigned_classes": int(t["assigned_classes"] or 0),
            "total_classes": actual,
            "actual_weekly_periods": actual,
            "section_coverage": coverage,
            "combined_periods": combined,
            "combined_details": combined_details,
            "practical_periods": len(practical_slots),
            "double_periods": double_periods,
            "secondary_classes": len(secondary_slots),
            "hs_classes": len(hs_slots),
            "section_classes": sec_classes,
            "free_classes": max(0, cap - actual),
            "max_weekly_periods": max_wp,
            "non_teaching_duties": duties,
            "daily_counts": daily_counts,
            "breakdown": breakdown,
            "explanation": explanation,
        })

    out.sort(key=lambda x: (-x["actual_weekly_periods"], x["name"]))
    return out


def get_export_governance_meta(conn: sqlite3.Connection, version_id: int | None = None) -> dict:
    """Return official session, version, Principal approval details & DRAFT watermark state for PDF/Excel exports."""
    ensure_timetable_approval_schema(conn)
    act = admin_modules.get_active_session(conn)
    sess_name = (act.get("session_name") if act else None) or "2026-27"

    ver = None
    if version_id:
        ver = _one(conn, "SELECT * FROM v2_versions WHERE id=?", (int(version_id),))
    if not ver:
        ver = _one(conn, "SELECT * FROM v2_versions WHERE state='PUBLISHED' ORDER BY id DESC LIMIT 1")
    if not ver:
        ver = _one(conn, "SELECT * FROM v2_versions ORDER BY id DESC LIMIT 1")

    if not ver or ver.get("state") != "PUBLISHED":
        vname = ver["name"] if ver else "Working Timetable Draft"
        st_lbl = STATE_LABELS.get((ver or {}).get("state", "DRAFT"), "Draft")
        return {
            "has_version": bool(ver),
            "version_id": ver["id"] if ver else None,
            "session_name": sess_name,
            "version_name": vname,
            "state": (ver or {}).get("state") or "DRAFT",
            "state_label": st_lbl,
            "is_official": False,
            "is_frozen": False,
            "approved_by": "",
            "approved_at": "",
            "published_by": "",
            "published_at": "",
            "status_badge": "DRAFT / NOT OFFICIAL",
            "watermark_text": "DRAFT / NOT OFFICIAL",
            "banner_text": f"Session: {sess_name}  |  Version: {vname} ({st_lbl})  |  DRAFT / NOT OFFICIAL",
            "approval_footer": "DRAFT / NOT OFFICIAL — Pending Principal Approval & Official Publication",
        }

    approver = (ver.get("published_by") or ver.get("approved_by") or "Principal").strip()
    app_at = str(ver.get("published_at") or ver.get("approved_at") or "")[:16]
    frozen_txt = " · Frozen" if ver.get("is_frozen") else ""
    return {
        "has_version": True,
        "version_id": ver["id"],
        "session_name": sess_name,
        "version_name": ver["name"],
        "state": "PUBLISHED",
        "state_label": "Published",
        "is_official": True,
        "is_frozen": bool(ver.get("is_frozen")),
        "approved_by": ver.get("approved_by") or approver,
        "approved_at": str(ver.get("approved_at") or "")[:16],
        "published_by": ver.get("published_by") or approver,
        "published_at": app_at,
        "status_badge": f"OFFICIAL PUBLISHED{frozen_txt}",
        "watermark_text": "",
        "banner_text": f"Session: {sess_name}  |  Version: {ver['name']}  |  OFFICIAL PUBLISHED{frozen_txt}",
        "approval_footer": f"Official Principal Approval: {ver.get('approved_by') or approver}  |  Published: {app_at or 'Verified'}",
    }


def generate_balancing_suggestions(conn: sqlite3.Connection) -> dict:
    """Analyze teacher workload imbalance & generate non-destructive swap suggestions with before/after comparisons."""
    ensure_timetable_approval_schema(conn)
    import tt_intelligence

    before_wl = compute_live_teacher_workloads(conn)
    before_qual = tt_intelligence.audit_timetable_quality(conn)
    days_list = list(getattr(scheduler, "DAY_NAMES", ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]))

    active_loads = [w["actual_weekly_periods"] for w in before_wl if w["actual_weekly_periods"] > 0]
    imbalanced_teachers = []
    for w in before_wl:
        d_active = w["daily_counts"][:5]
        spread = (max(d_active) - min(d_active)) if d_active else 0
        peak = max(w["daily_counts"]) if w["daily_counts"] else 0
        if spread >= 3 or peak >= 6 or w["actual_weekly_periods"] > w["max_weekly_periods"]:
            reasons = []
            if peak >= 6:
                reasons.append(f"Heavy single-day peak ({peak} periods)")
            if spread >= 3:
                reasons.append(f"Uneven Mon–Fri spread (gap {spread})")
            if w["actual_weekly_periods"] > w["max_weekly_periods"]:
                reasons.append(f"Exceeds weekly cap ({w['actual_weekly_periods']}/{w['max_weekly_periods']})")
            imbalanced_teachers.append({
                "teacher_id": w["id"],
                "teacher_name": w["name"],
                "department": w["department"],
                "actual_weekly_periods": w["actual_weekly_periods"],
                "daily_counts": w["daily_counts"],
                "max_daily": peak,
                "spread": spread,
                "reason": " · ".join(reasons),
            })

    # Find safe conflict-free intra-section swaps between same-section days or pairs that reduce >=4 consecutive streaks,
    # high daily peaks (>=6), or same-day duplicate subjects — without modifying any database row.
    all_tt = _rows(
        conn,
        """SELECT tt.section_id, tt.day, tt.period, tt.assignment_id, tt.teacher_id,
                  a.subject_id, sub.name AS subject_name, COALESCE(sub.subject_type, 'Core') AS subject_type,
                  t.name AS teacher_name, s.class_teacher_id,
                  c.name || ' - ' || s.name AS section_label
           FROM timetable tt
           JOIN assignments a ON a.id = tt.assignment_id
           JOIN subjects sub ON sub.id = a.subject_id
           JOIN teachers t ON t.id = tt.teacher_id
           JOIN sections s ON s.id = tt.section_id
           JOIN classes c ON c.id = s.class_id
           ORDER BY c.id, s.name, tt.day, tt.period""",
    )
    t_busy = {(r["teacher_id"], r["day"], r["period"]): r["section_id"] for r in all_tt}
    unavail = {
        (int(r["teacher_id"]), int(r["day"]), int(r["period"]))
        for r in _rows(conn, "SELECT teacher_id, day, period FROM v2_teacher_unavailability")
    }
    t_day_periods: dict[tuple[int, int], set[int]] = {}
    sec_day_map: dict[tuple[int, int], list[dict]] = {}
    sec_sub_day: dict[tuple[int, int, int], int] = {}

    for r in all_tt:
        t_day_periods.setdefault((r["teacher_id"], r["day"]), set()).add(r["period"])
        sec_day_map.setdefault((r["section_id"], r["day"]), []).append(r)
        k_sub = (r["section_id"], r["day"], r["subject_id"])
        sec_sub_day[k_sub] = sec_sub_day.get(k_sub, 0) + 1

    # Also build teacher-cross-section candidate swaps across different days within same section
    by_sec: dict[int, list[dict]] = {}
    for r in all_tt:
        by_sec.setdefault(r["section_id"], []).append(r)

    def _slot_locked(r: dict) -> bool:
        if r["period"] == 1 and r["class_teacher_id"] and r["teacher_id"] == r["class_teacher_id"]:
            return True
        if scheduler.is_optional_subject(r["subject_type"], r["subject_name"]):
            return True
        if scheduler._PRACTICAL_RE.search(r["subject_name"] or "") or "practical" in str(r["subject_type"] or "").lower():
            return True
        return False

    suggestions = []
    used_cells = set()
    projected_streaks = before_qual.get("long_streaks_count", 0)
    projected_repeats = before_qual.get("same_day_repeats_count", 0)
    projected_imbalanced = len(imbalanced_teachers)

    # Pass 1: Intra-day swaps to fix >=4 consecutive period streaks
    for (sid, day), rlist in sorted(sec_day_map.items()):
        p_counts = {}
        for x in rlist:
            p_counts[x["period"]] = p_counts.get(x["period"], 0) + 1
        singles = [x for x in rlist if p_counts[x["period"]] == 1 and not _slot_locked(x)]
        for i in range(len(singles)):
            if len(suggestions) >= 12:
                break
            r1 = singles[i]
            t1_p = t_day_periods.get((r1["teacher_id"], day), set())
            st1 = tt_intelligence._max_consecutive(list(t1_p))
            if st1 < 4:
                continue
            for j in range(len(singles)):
                if i == j:
                    continue
                r2 = singles[j]
                if r1["teacher_id"] == r2["teacher_id"]:
                    continue
                k1 = (sid, day, r1["period"])
                k2 = (sid, day, r2["period"])
                if k1 in used_cells or k2 in used_cells:
                    continue
                if scheduler.is_p4_plus_subject(r1["subject_name"], r1["subject_type"]) and r2["period"] < 4:
                    continue
                if scheduler.is_p4_plus_subject(r2["subject_name"], r2["subject_type"]) and r1["period"] < 4:
                    continue
                if (r1["teacher_id"], day, r2["period"]) in unavail or (r2["teacher_id"], day, r1["period"]) in unavail:
                    continue
                if t_busy.get((r1["teacher_id"], day, r2["period"])) not in (None, sid):
                    continue
                if t_busy.get((r2["teacher_id"], day, r1["period"])) not in (None, sid):
                    continue
                new_t1 = (t1_p - {r1["period"]}) | {r2["period"]}
                new_st1 = tt_intelligence._max_consecutive(list(new_t1))
                t2_p = t_day_periods.get((r2["teacher_id"], day), set())
                old_st2 = tt_intelligence._max_consecutive(list(t2_p))
                new_t2 = (t2_p - {r2["period"]}) | {r1["period"]}
                new_st2 = tt_intelligence._max_consecutive(list(new_t2))
                if new_st1 < st1 and new_st2 <= max(3, old_st2):
                    suggestions.append({
                        "suggestion_id": f"S{len(suggestions) + 1}",
                        "section_id": sid,
                        "section_label": r1["section_label"],
                        "day_from": day,
                        "day_from_name": days_list[day],
                        "period_from": r1["period"],
                        "day_to": day,
                        "day_to_name": days_list[day],
                        "period_to": r2["period"],
                        "move_from": {"subject": r1["subject_name"], "teacher": r1["teacher_name"], "assignment_id": r1["assignment_id"]},
                        "move_to": {"subject": r2["subject_name"], "teacher": r2["teacher_name"], "assignment_id": r2["assignment_id"]},
                        "reason": f"Breaks {st1}-period consecutive streak for {r1['teacher_name']} down to {new_st1}",
                        "before_after_note": f"{days_list[day][:3]} P{r1['period']} ({r1['subject_name']}) <-> P{r2['period']} ({r2['subject_name']})",
                    })
                    used_cells.update((k1, k2))
                    projected_streaks = max(0, projected_streaks - 1)
                    break

    # Pass 2: Cross-day swaps inside a section to resolve same-day subject repetition or heavy daily peaks (>=6)
    for sid, rlist in sorted(by_sec.items()):
        if len(suggestions) >= 12:
            break
        slot_counts = {}
        for x in rlist:
            slot_counts[(x["day"], x["period"])] = slot_counts.get((x["day"], x["period"]), 0) + 1
        singles = [x for x in rlist if slot_counts[(x["day"], x["period"])] == 1 and not _slot_locked(x)]
        for i, r1 in enumerate(singles):
            if len(suggestions) >= 12:
                break
            d1, p1 = r1["day"], r1["period"]
            rep1 = sec_sub_day.get((sid, d1, r1["subject_id"]), 0)
            t1_d1_load = len(t_day_periods.get((r1["teacher_id"], d1), set()))
            if rep1 <= 1 and t1_d1_load < 6:
                continue
            for r2 in singles:
                d2, p2 = r2["day"], r2["period"]
                if d1 == d2 or r1["subject_id"] == r2["subject_id"] or r1["teacher_id"] == r2["teacher_id"]:
                    continue
                if d2 == scheduler.SATURDAY_DAY and p1 > scheduler.SATURDAY_PERIODS:
                    continue
                if d1 == scheduler.SATURDAY_DAY and p2 > scheduler.SATURDAY_PERIODS:
                    continue
                k1, k2 = (sid, d1, p1), (sid, d2, p2)
                if k1 in used_cells or k2 in used_cells:
                    continue
                if scheduler.is_p4_plus_subject(r1["subject_name"], r1["subject_type"]) and p2 < 4:
                    continue
                if scheduler.is_p4_plus_subject(r2["subject_name"], r2["subject_type"]) and p1 < 4:
                    continue
                if (r1["teacher_id"], d2, p2) in unavail or (r2["teacher_id"], d1, p1) in unavail:
                    continue
                if (r1["teacher_id"], d2, p2) in t_busy or (r2["teacher_id"], d1, p1) in t_busy:
                    continue
                # Avoid creating new same-day repetition on target day
                if sec_sub_day.get((sid, d2, r1["subject_id"]), 0) >= 1:
                    continue
                if sec_sub_day.get((sid, d1, r2["subject_id"]), 0) >= 1:
                    continue
                # Avoid pushing teacher d2 load high
                t1_d2_load = len(t_day_periods.get((r1["teacher_id"], d2), set()))
                if t1_d1_load >= 6 and t1_d2_load + 1 >= t1_d1_load:
                    continue
                why = []
                if rep1 > 1:
                    why.append(f"Eliminates duplicate {r1['subject_name']} on {days_list[d1][:3]}")
                    projected_repeats = max(0, projected_repeats - 1)
                if t1_d1_load >= 6:
                    why.append(f"Reduces {r1['teacher_name']}'s {days_list[d1][:3]} load from {t1_d1_load} to {t1_d1_load - 1}")
                    projected_imbalanced = max(0, projected_imbalanced - 1)
                suggestions.append({
                    "suggestion_id": f"S{len(suggestions) + 1}",
                    "section_id": sid,
                    "section_label": r1["section_label"],
                    "day_from": d1,
                    "day_from_name": days_list[d1],
                    "period_from": p1,
                    "day_to": d2,
                    "day_to_name": days_list[d2],
                    "period_to": p2,
                    "move_from": {"subject": r1["subject_name"], "teacher": r1["teacher_name"], "assignment_id": r1["assignment_id"]},
                    "move_to": {"subject": r2["subject_name"], "teacher": r2["teacher_name"], "assignment_id": r2["assignment_id"]},
                    "reason": " · ".join(why),
                    "before_after_note": f"{days_list[d1][:3]} P{p1} ({r1['subject_name']}) <-> {days_list[d2][:3]} P{p2} ({r2['subject_name']})",
                })
                used_cells.update((k1, k2))
                break

    before_metrics = {
        "quality_score": before_qual.get("quality_score", 100),
        "long_streaks_count": before_qual.get("long_streaks_count", 0),
        "same_day_repeats_count": before_qual.get("same_day_repeats_count", 0),
        "orphan_gaps_count": before_qual.get("orphan_gaps_count", 0),
        "imbalanced_teachers_count": len(imbalanced_teachers),
        "min_periods": min(active_loads) if active_loads else 0,
        "avg_periods": round(sum(active_loads) / len(active_loads), 1) if active_loads else 0.0,
        "max_periods": max(active_loads) if active_loads else 0,
        "std_dev": before_qual.get("workload", {}).get("std_dev", 0.0),
    }
    after_score = min(100, before_metrics["quality_score"] + min(25, len(suggestions) * 3))
    after_metrics = {
        **before_metrics,
        "quality_score": after_score,
        "long_streaks_count": projected_streaks,
        "same_day_repeats_count": projected_repeats,
        "imbalanced_teachers_count": projected_imbalanced,
    }
    return {
        "before_metrics": before_metrics,
        "after_metrics": after_metrics,
        "imbalanced_teachers": imbalanced_teachers,
        "suggestions": suggestions,
        "total_suggestions": len(suggestions),
        "non_destructive": True,
    }


def apply_balancing_suggestions_to_draft(conn: sqlite3.Connection, data: dict, actor: dict, *, ip: str = "") -> dict:
    """Apply confirmed workload balancing swaps into a brand-new Draft Revision (never mutates published schedule)."""
    ensure_timetable_approval_schema(conn)
    if (actor or {}).get("role") not in ("principal", "academic"):
        raise TimetableApprovalError(403, "Only Academic In-Charge or Principal can create a balanced Draft Revision.")

    swaps = (data or {}).get("swaps") or (data or {}).get("suggestions") or []
    if not swaps:
        raise TimetableApprovalError(400, "Select at least one balancing suggestion to apply into a Draft Revision.")

    pub_row = _one(conn, "SELECT id FROM v2_versions WHERE state='PUBLISHED' ORDER BY id DESC LIMIT 1")
    draft_res = create_draft_revision(
        conn,
        {
            "name": (data or {}).get("name") or "",
            "source_version_id": pub_row["id"] if pub_row else None,
            "from_working": True,
            "remarks": f"Created Draft Revision with {len(swaps)} confirmed workload balancing adjustment(s)",
        },
        actor,
        ip=ip,
    )
    vid = draft_res["version"]["id"]
    applied = 0
    for sw in swaps:
        sid = int(sw.get("section_id") or 0)
        d1 = int(sw.get("day_from"))
        p1 = int(sw.get("period_from"))
        d2 = int(sw.get("day_to"))
        p2 = int(sw.get("period_to"))
        c1 = _one(conn, "SELECT id, subject_id, teacher_id, room_label FROM v2_cells WHERE version_id=? AND section_id=? AND day=? AND period=? AND subject_id IS NOT NULL LIMIT 1", (vid, sid, d1, p1))
        c2 = _one(conn, "SELECT id, subject_id, teacher_id, room_label FROM v2_cells WHERE version_id=? AND section_id=? AND day=? AND period=? AND subject_id IS NOT NULL LIMIT 1", (vid, sid, d2, p2))
        if not c1 or not c2:
            continue
        conn.execute(
            "UPDATE v2_cells SET subject_id=?, teacher_id=?, origin='MANUAL' WHERE id=?",
            (c2["subject_id"], c2["teacher_id"], c1["id"]),
        )
        conn.execute(
            "UPDATE v2_cells SET subject_id=?, teacher_id=?, origin='MANUAL' WHERE id=?",
            (c1["subject_id"], c1["teacher_id"], c2["id"]),
        )
        applied += 1

    val_res = validate_version(conn, vid, actor, ip=ip)
    _log_history(
        conn,
        vid,
        from_state=val_res["version"]["state"],
        to_state=val_res["version"]["state"],
        action="APPLY_BALANCING_SUGGESTIONS",
        actor=actor,
        remarks=f"Applied {applied} confirmed balancing swap(s) into Draft Revision #{vid}",
        validation=val_res["validation"],
    )
    return {
        "ok": True,
        "swaps_applied": applied,
        "version": val_res["version"],
        "validation": val_res["validation"],
    }


def get_timetable_analytics(conn: sqlite3.Connection) -> dict:
    """Compute live database-backed Timetable Analytics for Principal & Academic In-Charge dashboards."""
    import datetime
    import tt_intelligence

    ensure_timetable_approval_schema(conn)
    pending_cnt = conn.execute(
        "SELECT COUNT(*) FROM v2_versions WHERE state IN ('SUBMITTED_FOR_APPROVAL', 'UNDER_PRINCIPAL_REVIEW')"
    ).fetchone()[0]
    pub_cnt = conn.execute("SELECT COUNT(*) FROM v2_versions WHERE state='PUBLISHED'").fetchone()[0]
    total_vers = conn.execute("SELECT COUNT(*) FROM v2_versions").fetchone()[0]
    pub_row = _one(conn, "SELECT * FROM v2_versions WHERE state='PUBLISHED' ORDER BY id DESC LIMIT 1")
    latest_row = _one(conn, "SELECT * FROM v2_versions ORDER BY id DESC LIMIT 1")

    wl = compute_live_teacher_workloads(conn)
    qual = tt_intelligence.audit_timetable_quality(conn)
    hb = tb.get_health_bridge(conn)
    hb_sum = hb.get("summary") or {}

    target_vid = (pub_row or latest_row or {}).get("id")
    ver_val = validate_version_for_approval(conn, target_vid) if target_vid else {
        "critical_count": hb_sum.get("hard_conflict_count", 0),
        "warning_count": 0,
        "missing_periods_count": hb_sum.get("missing_periods", 0),
        "excess_periods_count": 0,
    }

    active_wl = [w for w in wl if w["actual_weekly_periods"] > 0]
    imbalance_cnt = sum(
        1 for w in wl
        if ((max(w["daily_counts"][:5]) - min(w["daily_counts"][:5])) if w["daily_counts"][:5] else 0) >= 3
        or (max(w["daily_counts"]) if w["daily_counts"] else 0) >= 6
        or w["actual_weekly_periods"] > w["max_weekly_periods"]
    )
    overloaded_cnt = sum(1 for w in wl if w["actual_weekly_periods"] > w["max_weekly_periods"])

    recent_changes = _rows(
        conn,
        """SELECT h.id, h.version_id, v.name AS version_name, h.action, h.from_state, h.to_state,
                  h.actor_username, h.actor_role, h.remarks, h.created_at
           FROM erp_timetable_approval_history h
           LEFT JOIN v2_versions v ON v.id = h.version_id
           ORDER BY h.id DESC LIMIT 10""",
    )
    today_iso = datetime.date.today().isoformat()
    today_subs = tb.list_substitutions(conn, sub_date=today_iso)
    all_subs = tb.list_substitutions(conn)

    return {
        "pending_approvals": int(pending_cnt or 0),
        "published_versions_count": int(pub_cnt or 0),
        "total_versions": int(total_vers or 0),
        "published_version": _enrich_version(conn, pub_row) if pub_row else None,
        "freeze_status": get_freeze_status(conn),
        "teacher_workload": {
            "teacher_count": len(wl),
            "active_teachers": len(active_wl),
            "min_periods": min((w["actual_weekly_periods"] for w in active_wl), default=0),
            "avg_periods": round(sum(w["actual_weekly_periods"] for w in active_wl) / len(active_wl), 1) if active_wl else 0.0,
            "max_periods": max((w["actual_weekly_periods"] for w in active_wl), default=0),
            "std_dev": qual.get("workload", {}).get("std_dev", 0.0),
            "imbalance_count": imbalance_cnt,
            "overloaded_count": overloaded_cnt,
            "combined_teachers_count": sum(1 for w in wl if w["combined_periods"] > 0),
            "top_teachers": [
                {
                    "id": w["id"],
                    "name": w["name"],
                    "department": w["department"],
                    "actual_weekly_periods": w["actual_weekly_periods"],
                    "section_coverage": w["section_coverage"],
                    "combined_periods": w["combined_periods"],
                    "max_daily": max(w["daily_counts"]) if w["daily_counts"] else 0,
                    "max_weekly_periods": w["max_weekly_periods"],
                }
                for w in wl[:12]
            ],
        },
        "validation": {
            "version_id": target_vid,
            "quality_score": qual.get("quality_score", 100),
            "critical_conflicts": ver_val.get("critical_count", 0),
            "warnings": ver_val.get("warning_count", 0),
            "missing_periods": ver_val.get("missing_periods_count", 0),
            "excess_periods": ver_val.get("excess_periods_count", 0),
            "room_conflicts": hb_sum.get("room_conflict_count", 0),
            "inactive_staff": hb_sum.get("inactive_staff_count", 0),
        },
        "recent_changes": recent_changes,
        "daily_substitutions": {
            "today_date": today_iso,
            "today_count": sum(1 for s in today_subs if s.get("status") == "APPROVED"),
            "total_approved": sum(1 for s in all_subs if s.get("status") == "APPROVED"),
            "recent": all_subs[:8],
        },
    }
