"""Module D: Timetable Integration Bridge — Unified Read Facade, Master Alerts, Reports, Substitutions & Controlled Generation."""

import datetime
import sqlite3

import admin_modules
import db_health
import scheduler
import tt_intelligence
from xlsx_writer import Workbook
from . import foundation as ef
from . import master_data as md


def ensure_timetable_bridge_schema(conn: sqlite3.Connection) -> None:
    """Apply idempotent migration 005_erp_timetable_integration without altering existing solver tables."""
    md.ensure_master_schema(conn)
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS erp_timetable_substitutions (
            id INTEGER PRIMARY KEY,
            session_id INTEGER REFERENCES academic_sessions(id) ON DELETE SET NULL,
            sub_date TEXT NOT NULL,
            day_index INTEGER NOT NULL CHECK (day_index BETWEEN 0 AND 5),
            period INTEGER NOT NULL CHECK (period BETWEEN 1 AND 8),
            section_id INTEGER NOT NULL REFERENCES sections(id) ON DELETE CASCADE,
            subject_id INTEGER REFERENCES subjects(id) ON DELETE SET NULL,
            original_teacher_id INTEGER NOT NULL REFERENCES teachers(id) ON DELETE CASCADE,
            substitute_teacher_id INTEGER NOT NULL REFERENCES teachers(id) ON DELETE CASCADE,
            reason TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'APPROVED' CHECK (status IN ('APPROVED','CANCELLED')),
            approved_by TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE INDEX IF NOT EXISTS idx_erp_sub_date_t ON erp_timetable_substitutions(sub_date, period, substitute_teacher_id);
        CREATE INDEX IF NOT EXISTS idx_erp_sub_date_sec ON erp_timetable_substitutions(sub_date, section_id);

        CREATE TABLE IF NOT EXISTS erp_timetable_notifications (
            id INTEGER PRIMARY KEY,
            target_role TEXT NOT NULL DEFAULT 'teacher',
            target_teacher_id INTEGER REFERENCES teachers(id) ON DELETE CASCADE,
            section_id INTEGER REFERENCES sections(id) ON DELETE CASCADE,
            category TEXT NOT NULL DEFAULT 'TIMETABLE_CHANGE' CHECK (category IN ('TIMETABLE_CHANGE','SUBSTITUTION','STAFF_IMPACT','PUBLISHED')),
            title TEXT NOT NULL,
            message TEXT NOT NULL,
            is_read INTEGER NOT NULL DEFAULT 0,
            created_by TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE INDEX IF NOT EXISTS idx_erp_tt_notif_t ON erp_timetable_notifications(target_teacher_id, is_read, id DESC);
    """)
    conn.execute(
        "INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)",
        ("005_erp_timetable_integration",),
    )
    conn.commit()


# --------------------------------------------------------------------------- Unified Read Facade
def get_unified_schedule(
    conn: sqlite3.Connection,
    *,
    section_id=None,
    teacher_id=None,
    subject_id=None,
    room: str | None = None,
    stream: str | None = None,
    day: int | None = None,
    sub_date: str | None = None,
) -> dict:
    ensure_timetable_bridge_schema(conn)
    where = ["1=1"]
    args = []
    if section_id is not None:
        where.append("tt.section_id = ?")
        args.append(int(section_id))
    if teacher_id is not None:
        where.append("tt.teacher_id = ?")
        args.append(int(teacher_id))
    if subject_id is not None:
        where.append("a.subject_id = ?")
        args.append(int(subject_id))
    if room:
        where.append("LOWER(COALESCE(s.room, '')) = LOWER(?)")
        args.append(room.strip())
    if stream:
        where.append("LOWER(COALESCE(s.stream, '')) = LOWER(?)")
        args.append(stream.strip())
    if day is not None:
        where.append("tt.day = ?")
        args.append(int(day))

    rows = conn.execute(
        f"""SELECT tt.id, tt.section_id, tt.day, tt.period, tt.assignment_id, tt.teacher_id,
                   c.id AS class_id, c.name AS class_name, COALESCE(c.wing, 'secondary') AS wing,
                   s.name AS section_name, c.name || ' - ' || s.name AS section_label,
                   COALESCE(s.stream, '') AS stream, COALESCE(s.room, '') AS room,
                   sub.id AS subject_id, sub.name AS subject_name, sub.code AS subject_code,
                   sub.subject_type, sub.color AS subject_color,
                   t.name AS teacher_name,
                   COALESCE(sp.employee_code, '') AS employee_code,
                   COALESCE(sp.service_status, 'ACTIVE') AS staff_service_status
            FROM timetable tt
            JOIN sections s ON s.id = tt.section_id
            JOIN classes c ON c.id = s.class_id
            JOIN assignments a ON a.id = tt.assignment_id
            JOIN subjects sub ON sub.id = a.subject_id
            JOIN teachers t ON t.id = tt.teacher_id
            LEFT JOIN erp_staff_profiles sp ON sp.teacher_id = t.id
            WHERE {' AND '.join(where)}
            ORDER BY tt.day ASC, tt.period ASC, c.id ASC, s.name ASC""",
        args,
    ).fetchall()

    items = [dict(r) for r in rows]
    sub_map = {}
    if sub_date:
        for sr in conn.execute(
            """SELECT sub.*, t2.name AS substitute_teacher_name
               FROM erp_timetable_substitutions sub
               JOIN teachers t2 ON t2.id = sub.substitute_teacher_id
               WHERE sub.sub_date = ? AND sub.status = 'APPROVED'""",
            (sub_date.strip(),),
        ).fetchall():
            sub_map[(sr["section_id"], sr["period"], sr["original_teacher_id"])] = dict(sr)

    for it in items:
        it["day_name"] = scheduler.DAY_NAMES[it["day"]] if 0 <= it["day"] < len(scheduler.DAY_NAMES) else str(it["day"])
        ov = sub_map.get((it["section_id"], it["period"], it["teacher_id"]))
        if ov:
            it["is_substituted"] = True
            it["substitute_teacher_id"] = ov["substitute_teacher_id"]
            it["substitute_teacher_name"] = ov["substitute_teacher_name"]
            it["substitution_reason"] = ov["reason"]
        else:
            it["is_substituted"] = False
            it["substitute_teacher_id"] = None
            it["substitute_teacher_name"] = None
            it["substitution_reason"] = ""

    return {"items": items, "total": len(items), "sub_date": sub_date or ""}


# --------------------------------------------------------------------------- Health & Master Bridge
def get_health_bridge(conn: sqlite3.Connection) -> dict:
    ensure_timetable_bridge_schema(conn)
    val = scheduler.validate_timetable(conn)

    hard_conflicts = (
        val.get("teacher_conflicts", [])
        + val.get("section_overlaps", [])
        + val.get("saturday_violations", [])
        + val.get("p4_violations", [])
        + val.get("optional_period_violations", [])
        + val.get("teacher_subject_mismatches", [])
        + val.get("grammar_optional_mix_violations", [])
    )

    inactive_staff_alerts = [
        dict(r)
        for r in conn.execute(
            """SELECT sp.id AS staff_id, sp.employee_code, sp.full_name, sp.service_status,
                      sp.teacher_id,
                      COUNT(DISTINCT a.id) AS assignment_count,
                      COALESCE(SUM(a.periods_per_week), 0) AS assigned_periods,
                      (SELECT COUNT(*) FROM timetable tt WHERE tt.teacher_id = sp.teacher_id) AS live_slots
               FROM erp_staff_profiles sp
               JOIN assignments a ON a.teacher_id = sp.teacher_id
               WHERE sp.service_status != 'ACTIVE'
               GROUP BY sp.id
               HAVING assignment_count > 0 OR live_slots > 0
               ORDER BY live_slots DESC, sp.full_name"""
        ).fetchall()
    ]

    room_conflicts = [
        dict(r)
        for r in conn.execute(
            """SELECT TRIM(s.room) AS room_name, tt.day, tt.period,
                      COUNT(DISTINCT tt.section_id) AS section_count,
                      GROUP_CONCAT(DISTINCT c.name || ' - ' || s.name) AS sections
               FROM timetable tt
               JOIN sections s ON s.id = tt.section_id
               JOIN classes c ON c.id = s.class_id
               WHERE TRIM(COALESCE(s.room, '')) != ''
               GROUP BY LOWER(TRIM(s.room)), tt.day, tt.period
               HAVING section_count > 1"""
        ).fetchall()
    ]
    for rc in room_conflicts:
        rc["day_name"] = scheduler.DAY_NAMES[rc["day"]] if 0 <= rc["day"] < len(scheduler.DAY_NAMES) else str(rc["day"])

    unscheduled_assignments = [
        dict(r)
        for r in conn.execute(
            """SELECT a.id AS assignment_id, c.name || ' - ' || s.name AS section_label,
                      sub.name AS subject_name, t.name AS teacher_name,
                      a.periods_per_week,
                      (SELECT COUNT(*) FROM timetable tt WHERE tt.assignment_id = a.id) AS scheduled_count
               FROM assignments a
               JOIN sections s ON s.id = a.section_id
               JOIN classes c ON c.id = s.class_id
               JOIN subjects sub ON sub.id = a.subject_id
               JOIN teachers t ON t.id = a.teacher_id
               WHERE scheduled_count < a.periods_per_week
               ORDER BY c.id, s.name, sub.name"""
        ).fetchall()
    ]

    total_required = conn.execute("SELECT COALESCE(SUM(periods_per_week), 0) FROM assignments").fetchone()[0]
    total_scheduled = conn.execute("SELECT COUNT(*) FROM timetable").fetchone()[0]
    missing_total = sum(max(0, u["periods_per_week"] - u["scheduled_count"]) for u in unscheduled_assignments)

    return {
        "hard_valid": len(hard_conflicts) == 0,
        "hard_conflicts": hard_conflicts,
        "consecutive_same_subject": val.get("consecutive_same_subject", []),
        "inactive_staff_alerts": inactive_staff_alerts,
        "room_conflicts": room_conflicts,
        "unscheduled_assignments": unscheduled_assignments,
        "summary": {
            "total_required": total_required,
            "total_scheduled": total_scheduled,
            "missing_periods": missing_total,
            "hard_conflict_count": len(hard_conflicts),
            "inactive_staff_count": len(inactive_staff_alerts),
            "room_conflict_count": len(room_conflicts),
            "first_half_pct": val.get("first_half_stats", {}).get("percentage", 100.0),
        },
    }


# --------------------------------------------------------------------------- Room, Stream & Subject Reports
def get_timetable_reports(conn: sqlite3.Connection, report_type: str = "room") -> dict:
    ensure_timetable_bridge_schema(conn)
    rtype = (report_type or "room").strip().lower()
    if rtype not in ("room", "stream", "subject"):
        raise ValueError("Report type must be 'room', 'stream', or 'subject'.")

    if rtype == "room":
        clash_rooms = {
            r[0].lower()
            for r in conn.execute(
                """SELECT TRIM(s.room)
                   FROM timetable tt JOIN sections s ON s.id=tt.section_id
                   WHERE TRIM(COALESCE(s.room,'')) != ''
                   GROUP BY LOWER(TRIM(s.room)), tt.day, tt.period
                   HAVING COUNT(DISTINCT tt.section_id) > 1"""
            ).fetchall()
        }
        rows = [
            dict(r)
            for r in conn.execute(
                """SELECT COALESCE(NULLIF(TRIM(s.room), ''), 'Unassigned Room') AS room_name,
                          COUNT(DISTINCT s.id) AS section_count,
                          GROUP_CONCAT(DISTINCT c.name || ' - ' || s.name) AS sections,
                          COUNT(tt.id) AS scheduled_periods
                   FROM sections s
                   JOIN classes c ON c.id = s.class_id
                   LEFT JOIN timetable tt ON tt.section_id = s.id
                   GROUP BY room_name
                   ORDER BY room_name"""
            ).fetchall()
        ]
        for r in rows:
            r["has_clash"] = r["room_name"].lower() in clash_rooms
        return {"report_type": "room", "items": rows}

    if rtype == "stream":
        rows = [
            dict(r)
            for r in conn.execute(
                """SELECT COALESCE(NULLIF(TRIM(s.stream), ''), 'General / Secondary') AS stream_name,
                          COUNT(DISTINCT s.id) AS section_count,
                          GROUP_CONCAT(DISTINCT c.name || ' - ' || s.name) AS sections,
                          (SELECT COALESCE(SUM(a2.periods_per_week), 0)
                           FROM assignments a2 JOIN sections s2 ON s2.id=a2.section_id
                           WHERE COALESCE(NULLIF(TRIM(s2.stream), ''), 'General / Secondary') = COALESCE(NULLIF(TRIM(s.stream), ''), 'General / Secondary')) AS required_periods,
                          (SELECT COUNT(tt2.id)
                           FROM timetable tt2 JOIN sections s2 ON s2.id=tt2.section_id
                           WHERE COALESCE(NULLIF(TRIM(s2.stream), ''), 'General / Secondary') = COALESCE(NULLIF(TRIM(s.stream), ''), 'General / Secondary')) AS scheduled_periods
                   FROM sections s
                   JOIN classes c ON c.id = s.class_id
                   GROUP BY stream_name
                   ORDER BY stream_name"""
            ).fetchall()
        ]
        for r in rows:
            req_p = r["required_periods"] or 0
            r["completion_pct"] = round(100.0 * (r["scheduled_periods"] or 0) / req_p, 1) if req_p else 100.0
        return {"report_type": "stream", "items": rows}

    rows = [
        dict(r)
        for r in conn.execute(
            """SELECT sub.id AS subject_id, sub.name AS subject_name, sub.code, sub.subject_type,
                      COUNT(DISTINCT a.section_id) AS section_count,
                      COUNT(DISTINCT a.teacher_id) AS teacher_count,
                      COALESCE(SUM(a.periods_per_week), 0) AS required_periods,
                      (SELECT COUNT(tt.id) FROM timetable tt JOIN assignments a2 ON a2.id=tt.assignment_id WHERE a2.subject_id=sub.id) AS scheduled_periods
               FROM subjects sub
               LEFT JOIN assignments a ON a.subject_id = sub.id
               GROUP BY sub.id
               ORDER BY sub.name"""
        ).fetchall()
    ]
    for r in rows:
        req_p = r["required_periods"] or 0
        r["completion_pct"] = round(100.0 * (r["scheduled_periods"] or 0) / req_p, 1) if req_p else 100.0
    return {"report_type": "subject", "items": rows}


def export_timetable_report_xlsx(conn: sqlite3.Connection, report_type: str = "room") -> tuple[bytes, str]:
    rep = get_timetable_reports(conn, report_type)
    rtype = rep["report_type"]
    wb = Workbook()
    ws = wb.add_sheet(f"{rtype.title()} Report")
    st_h = wb.style(bold=True, color="FFFFFF", fill="1E3A8A", border=True, h="center")
    st_c = wb.style(border=True)

    if rtype == "room":
        headers = ["Room", "Sections Count", "Assigned Sections", "Scheduled Periods", "Clash Status"]
        rows = [[r["room_name"], r["section_count"], r["sections"] or "", r["scheduled_periods"], "CLASH" if r["has_clash"] else "OK"] for r in rep["items"]]
    elif rtype == "stream":
        headers = ["Stream", "Sections Count", "Sections", "Required Periods", "Scheduled Periods", "Completion %"]
        rows = [[r["stream_name"], r["section_count"], r["sections"] or "", r["required_periods"], r["scheduled_periods"], r["completion_pct"]] for r in rep["items"]]
    else:
        headers = ["Subject", "Code", "Type", "Sections", "Teachers", "Required Periods", "Scheduled Periods", "Completion %"]
        rows = [[r["subject_name"], r["code"], r["subject_type"], r["section_count"], r["teacher_count"], r["required_periods"], r["scheduled_periods"], r["completion_pct"]] for r in rep["items"]]

    for ci, h in enumerate(headers, start=1):
        ws.set(1, ci, h, st_h)
        ws.widths[ci] = 20
    for ri, vals in enumerate(rows, start=2):
        for ci, v in enumerate(vals, start=1):
            ws.set(ri, ci, v, st_c)

    return wb.to_bytes(), f"Fuleswari_Timetable_{rtype.title()}_Report.xlsx"


# --------------------------------------------------------------------------- Substitutions & Notifications
def _parse_sub_date(sub_date: str, day_index=None) -> tuple[str, int]:
    ds = (sub_date or "").strip()
    try:
        dt = datetime.date.fromisoformat(ds)
    except ValueError:
        raise ValueError("Valid sub_date (YYYY-MM-DD) is required.")
    wd = dt.weekday()
    if day_index is not None:
        di = int(day_index)
        if not 0 <= di <= 5:
            raise ValueError("day_index must be between 0 (Monday) and 5 (Saturday).")
        return ds, di
    if wd == 6:
        raise ValueError("Selected date is a Sunday (no regular school periods).")
    return ds, wd


def recommend_erp_substitutes(conn: sqlite3.Connection, *, section_id: int, day_index: int, period: int, sub_date: str | None = None) -> list:
    ensure_timetable_bridge_schema(conn)
    base = tt_intelligence.recommend_substitutes(conn, int(section_id), int(day_index), int(period))
    inactive_tids = {
        r[0]
        for r in conn.execute("SELECT teacher_id FROM erp_staff_profiles WHERE teacher_id IS NOT NULL AND service_status != 'ACTIVE'").fetchall()
    }
    unavail_tids = {
        r[0]
        for r in conn.execute("SELECT teacher_id FROM v2_teacher_unavailability WHERE day=? AND period=?", (int(day_index), int(period))).fetchall()
    }
    sub_busy_tids = set()
    if sub_date:
        sub_busy_tids = {
            r[0]
            for r in conn.execute(
                "SELECT substitute_teacher_id FROM erp_timetable_substitutions WHERE sub_date=? AND period=? AND status='APPROVED'",
                (sub_date.strip(), int(period)),
            ).fetchall()
        }
    return [c for c in base if c["teacher_id"] not in inactive_tids and c["teacher_id"] not in unavail_tids and c["teacher_id"] not in sub_busy_tids]


def list_substitutions(conn: sqlite3.Connection, sub_date: str | None = None) -> list:
    ensure_timetable_bridge_schema(conn)
    where = "WHERE sub.sub_date = ?" if sub_date else ""
    args = (sub_date.strip(),) if sub_date else ()
    return [
        dict(r)
        for r in conn.execute(
            f"""SELECT sub.*, c.name || ' - ' || s.name AS section_label,
                       COALESCE(subj.name, '') AS subject_name,
                       t1.name AS original_teacher_name,
                       t2.name AS substitute_teacher_name
                FROM erp_timetable_substitutions sub
                JOIN sections s ON s.id = sub.section_id
                JOIN classes c ON c.id = s.class_id
                LEFT JOIN subjects subj ON subj.id = sub.subject_id
                JOIN teachers t1 ON t1.id = sub.original_teacher_id
                JOIN teachers t2 ON t2.id = sub.substitute_teacher_id
                {where}
                ORDER BY sub.sub_date DESC, sub.period ASC, sub.id DESC
                LIMIT 100""",
            args,
        ).fetchall()
    ]


def allocate_substitute(conn: sqlite3.Connection, body: dict, actor_user: dict, ip: str = "") -> dict:
    ensure_timetable_bridge_schema(conn)
    b = body or {}
    sub_date, day_index = _parse_sub_date(b.get("sub_date"), b.get("day_index"))
    period = int(b.get("period") or 0)
    section_id = int(b.get("section_id") or 0)
    orig_tid = int(b.get("original_teacher_id") or 0)
    sub_tid = int(b.get("substitute_teacher_id") or 0)
    subject_id = int(b["subject_id"]) if b.get("subject_id") else None
    reason = str(b.get("reason") or "Teacher absence substitution").strip()

    if not 1 <= period <= 8:
        raise ValueError("Period must be between 1 and 8.")
    if not section_id or not orig_tid or not sub_tid:
        raise ValueError("Section, original teacher, and substitute teacher are required.")
    if orig_tid == sub_tid:
        raise ValueError("Substitute teacher cannot be the same as the original teacher.")

    sec = conn.execute(
        "SELECT s.id, c.name || ' - ' || s.name AS label FROM sections s JOIN classes c ON c.id=s.class_id WHERE s.id=?",
        (section_id,),
    ).fetchone()
    if not sec:
        raise LookupError("Section not found.")

    sub_prof = conn.execute("SELECT * FROM erp_staff_profiles WHERE teacher_id=?", (sub_tid,)).fetchone()
    if sub_prof and sub_prof["service_status"] != "ACTIVE":
        raise ValueError(f"Substitute teacher '{sub_prof['full_name']}' is not ACTIVE ({sub_prof['service_status']}).")

    sub_teacher = conn.execute("SELECT id, name FROM teachers WHERE id=?", (sub_tid,)).fetchone()
    orig_teacher = conn.execute("SELECT id, name FROM teachers WHERE id=?", (orig_tid,)).fetchone()
    if not sub_teacher or not orig_teacher:
        raise LookupError("Teacher record not found.")

    # Conflict check 1: substitute scheduled in regular timetable at (day_index, period)
    tt_busy = conn.execute(
        """SELECT c.name || ' - ' || s.name AS label
           FROM timetable tt JOIN sections s ON s.id=tt.section_id JOIN classes c ON c.id=s.class_id
           WHERE tt.teacher_id=? AND tt.day=? AND tt.period=? LIMIT 1""",
        (sub_tid, day_index, period),
    ).fetchone()
    if tt_busy:
        raise ValueError(f"{sub_teacher['name']} already teaches {tt_busy['label']} on {scheduler.DAY_NAMES[day_index]} Period {period}.")

    # Conflict check 2: substitute already assigned another substitution on (sub_date, period)
    sub_busy = conn.execute(
        "SELECT id FROM erp_timetable_substitutions WHERE sub_date=? AND period=? AND substitute_teacher_id=? AND status='APPROVED'",
        (sub_date, period, sub_tid),
    ).fetchone()
    if sub_busy:
        raise ValueError(f"{sub_teacher['name']} already has an approved substitution on {sub_date} Period {period}.")

    # Conflict check 3: teacher unavailability matrix (if table exists)
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='v2_teacher_unavailability'").fetchone():
        unav = conn.execute(
            "SELECT reason FROM v2_teacher_unavailability WHERE teacher_id=? AND day=? AND period=? LIMIT 1",
            (sub_tid, day_index, period),
        ).fetchone()
        if unav:
            why = f" ({unav['reason']})" if unav["reason"] else ""
            raise ValueError(
                f"{sub_teacher['name']} is marked unavailable on {scheduler.DAY_NAMES[day_index]} Period {period}{why}."
            )

    if subject_id is None:
        row_sub = conn.execute(
            """SELECT a.subject_id FROM timetable tt JOIN assignments a ON a.id=tt.assignment_id
               WHERE tt.section_id=? AND tt.day=? AND tt.period=? AND tt.teacher_id=? LIMIT 1""",
            (section_id, day_index, period, orig_tid),
        ).fetchone()
        if row_sub:
            subject_id = row_sub["subject_id"]

    act = admin_modules.get_active_session(conn)
    sess_id = act["id"] if act else None
    cur = conn.execute(
        """INSERT INTO erp_timetable_substitutions (
               session_id, sub_date, day_index, period, section_id, subject_id,
               original_teacher_id, substitute_teacher_id, reason, status, approved_by
           ) VALUES (?,?,?,?,?,?,?,?,?,'APPROVED',?)""",
        (sess_id, sub_date, day_index, period, section_id, subject_id, orig_tid, sub_tid, reason, actor_user["username"]),
    )
    sub_id = cur.lastrowid

    # Notify substitute and original teacher
    conn.execute(
        """INSERT INTO erp_timetable_notifications (target_role, target_teacher_id, section_id, category, title, message, created_by)
           VALUES ('teacher', ?, ?, 'SUBSTITUTION', ?, ?, ?)""",
        (
            sub_tid, section_id,
            f"Substitution Assigned: {sec['label']} ({sub_date} P{period})",
            f"You have been assigned to cover {sec['label']} on {sub_date} (Period {period}) for {orig_teacher['name']}. Reason: {reason}",
            actor_user["username"],
        ),
    )
    conn.execute(
        """INSERT INTO erp_timetable_notifications (target_role, target_teacher_id, section_id, category, title, message, created_by)
           VALUES ('teacher', ?, ?, 'SUBSTITUTION', ?, ?, ?)""",
        (
            orig_tid, section_id,
            f"Substitute Arranged: {sec['label']} ({sub_date} P{period})",
            f"{sub_teacher['name']} will cover your {sec['label']} class on {sub_date} (Period {period}).",
            actor_user["username"],
        ),
    )

    ef.log_audit(
        conn, user=actor_user, module_code="timetable", action="TIMETABLE_SUBSTITUTION",
        entity_type="erp_timetable_substitutions", entity_id=str(sub_id),
        summary=f"Allocated {sub_teacher['name']} for {orig_teacher['name']} in {sec['label']} ({sub_date} P{period})",
        reason=reason, ip=ip,
    )
    return list_substitutions(conn, sub_date=sub_date)[0]


def cancel_substitute(conn: sqlite3.Connection, sub_id: int, actor_user: dict, ip: str = "") -> dict:
    ensure_timetable_bridge_schema(conn)
    row = conn.execute("SELECT * FROM erp_timetable_substitutions WHERE id=?", (int(sub_id),)).fetchone()
    if not row:
        raise LookupError("Substitution record not found.")
    conn.execute("UPDATE erp_timetable_substitutions SET status='CANCELLED' WHERE id=?", (int(sub_id),))
    ef.log_audit(
        conn, user=actor_user, module_code="timetable", action="TIMETABLE_SUBSTITUTION_CANCEL",
        entity_type="erp_timetable_substitutions", entity_id=str(sub_id),
        summary=f"Cancelled substitution #{sub_id} ({row['sub_date']} P{row['period']})", ip=ip,
    )
    return {"ok": True, "id": int(sub_id), "status": "CANCELLED"}


def list_notifications(conn: sqlite3.Connection, user: dict) -> list:
    ensure_timetable_bridge_schema(conn)
    role = (user or {}).get("role") or ""
    if role == "teacher" and user.get("teacher_id"):
        rows = conn.execute(
            """SELECT n.*, COALESCE(c.name || ' - ' || s.name, '') AS section_label
               FROM erp_timetable_notifications n
               LEFT JOIN sections s ON s.id = n.section_id
               LEFT JOIN classes c ON c.id = s.class_id
               WHERE n.target_role IN ('teacher', 'all')
                 AND (n.target_teacher_id = ? OR n.target_teacher_id IS NULL)
               ORDER BY n.id DESC LIMIT 50""",
            (user["teacher_id"],),
        ).fetchall()
    elif role == "academic":
        rows = conn.execute(
            """SELECT n.*, COALESCE(c.name || ' - ' || s.name, '') AS section_label,
                      COALESCE(t.name, '') AS teacher_name
               FROM erp_timetable_notifications n
               LEFT JOIN sections s ON s.id = n.section_id
               LEFT JOIN classes c ON c.id = s.class_id
               LEFT JOIN teachers t ON t.id = n.target_teacher_id
               WHERE n.target_role IN ('academic', 'all', 'teacher')
               ORDER BY n.id DESC LIMIT 50"""
        ).fetchall()
    elif role == "office":
        rows = conn.execute(
            """SELECT n.*, COALESCE(c.name || ' - ' || s.name, '') AS section_label,
                      COALESCE(t.name, '') AS teacher_name
               FROM erp_timetable_notifications n
               LEFT JOIN sections s ON s.id = n.section_id
               LEFT JOIN classes c ON c.id = s.class_id
               LEFT JOIN teachers t ON t.id = n.target_teacher_id
               WHERE n.target_role IN ('office', 'all')
               ORDER BY n.id DESC LIMIT 50"""
        ).fetchall()
    else:
        rows = conn.execute(
            """SELECT n.*, COALESCE(c.name || ' - ' || s.name, '') AS section_label,
                      COALESCE(t.name, '') AS teacher_name
               FROM erp_timetable_notifications n
               LEFT JOIN sections s ON s.id = n.section_id
               LEFT JOIN classes c ON c.id = s.class_id
               LEFT JOIN teachers t ON t.id = n.target_teacher_id
               ORDER BY n.id DESC LIMIT 50"""
        ).fetchall()
    return [dict(r) for r in rows]


def mark_notification_read(conn: sqlite3.Connection, nid: int, user: dict) -> dict:
    ensure_timetable_bridge_schema(conn)
    row = conn.execute("SELECT * FROM erp_timetable_notifications WHERE id=?", (int(nid),)).fetchone()
    if not row:
        raise LookupError("Notification not found.")
    if user["role"] == "teacher" and row["target_teacher_id"] not in (None, user.get("teacher_id")):
        raise PermissionError("Cannot modify another teacher's notification.")
    conn.execute("UPDATE erp_timetable_notifications SET is_read=1 WHERE id=?", (int(nid),))
    return {"ok": True}


# --------------------------------------------------------------------------- ERP-005 Controlled Operations
def _fill_empty_slots(conn: sqlite3.Connection, section_ids: list[int] | None = None) -> dict:
    """Fill only empty unscheduled assignment periods without altering any existing timetable rows."""
    sec_filter = ""
    args = []
    if section_ids:
        marks = ",".join("?" * len(section_ids))
        sec_filter = f"WHERE a.section_id IN ({marks})"
        args = [int(s) for s in section_ids]

    asgs = [
        dict(r)
        for r in conn.execute(
            f"""SELECT a.id, a.teacher_id, a.subject_id, a.section_id, a.periods_per_week,
                       sub.name AS subject_name, sub.subject_type,
                       c.name || ' - ' || s.name AS section_label,
                       COALESCE(sp.service_status, 'ACTIVE') AS service_status
                FROM assignments a
                JOIN subjects sub ON sub.id = a.subject_id
                JOIN sections s ON s.id = a.section_id
                JOIN classes c ON c.id = s.class_id
                LEFT JOIN erp_staff_profiles sp ON sp.teacher_id = a.teacher_id
                {sec_filter}
                ORDER BY a.section_id, a.id""",
            args,
        ).fetchall()
    ]

    existing_rows = conn.execute("SELECT section_id, day, period, assignment_id, teacher_id FROM timetable").fetchall()
    teacher_busy = {(r["teacher_id"], r["day"], r["period"]) for r in existing_rows}
    for ur in conn.execute("SELECT teacher_id, day, period FROM v2_teacher_unavailability").fetchall():
        teacher_busy.add((ur["teacher_id"], ur["day"], ur["period"]))

    sec_slots = {}  # (section_id, day, period) -> list of (assignment_id, is_optional, subject_id)
    asg_counts = {}
    sec_day_subject = {}  # (section_id, day, subject_id) -> count

    asg_meta = {a["id"]: a for a in asgs}
    all_asg_meta = {
        r["id"]: dict(r)
        for r in conn.execute(
            "SELECT a.id, a.subject_id, sub.name AS subject_name, sub.subject_type FROM assignments a JOIN subjects sub ON sub.id=a.subject_id"
        ).fetchall()
    }
    for r in existing_rows:
        m = all_asg_meta.get(r["assignment_id"], {})
        is_opt = scheduler.is_optional_subject(m.get("subject_type", "Core"), m.get("subject_name", ""))
        sec_slots.setdefault((r["section_id"], r["day"], r["period"]), []).append((r["assignment_id"], is_opt, m.get("subject_id")))
        asg_counts[r["assignment_id"]] = asg_counts.get(r["assignment_id"], 0) + 1
        sec_day_subject[(r["section_id"], r["day"], m.get("subject_id"))] = sec_day_subject.get((r["section_id"], r["day"], m.get("subject_id")), 0) + 1

    # Prioritize optional & P4+ first
    def _sort_key(a):
        is_opt = scheduler.is_optional_subject(a["subject_type"], a["subject_name"])
        is_p4 = scheduler.is_p4_plus_subject(a["subject_name"], a["subject_type"])
        return (0 if is_opt else 1 if is_p4 else 2, a["section_id"], a["id"])

    placed_rows = []
    unscheduled_work = []

    for a in sorted(asgs, key=_sort_key):
        need = int(a["periods_per_week"]) - int(asg_counts.get(a["id"], 0))
        if need <= 0:
            continue
        if a["service_status"] != "ACTIVE":
            unscheduled_work.append({
                "assignment_id": a["id"],
                "section": a["section_label"],
                "subject": a["subject_name"],
                "remaining": need,
                "reason": f"Teacher status is {a['service_status']}",
            })
            continue

        is_opt = scheduler.is_optional_subject(a["subject_type"], a["subject_name"])
        is_p4 = scheduler.is_p4_plus_subject(a["subject_name"], a["subject_type"])

        for _ in range(need):
            days_order = sorted(range(6), key=lambda d: (sec_day_subject.get((a["section_id"], d, a["subject_id"]), 0), d))
            placed = False
            for d in days_order:
                max_p = 4 if d == 5 else 8
                p_range = [p for p in (4, 5, 6) if p <= max_p] if is_opt else [p for p in range(4 if is_p4 else 1, max_p + 1)]
                for p in p_range:
                    if (a["teacher_id"], d, p) in teacher_busy:
                        continue
                    cur_slot = sec_slots.get((a["section_id"], d, p), [])
                    if is_opt:
                        if any(not x[1] for x in cur_slot):
                            continue
                        if any(x[0] == a["id"] for x in cur_slot):
                            continue
                    else:
                        if cur_slot:
                            continue
                    # Avoid consecutive same-subject in the same section
                    prev_slot = sec_slots.get((a["section_id"], d, p - 1), [])
                    next_slot = sec_slots.get((a["section_id"], d, p + 1), [])
                    if any(x[2] == a["subject_id"] for x in prev_slot + next_slot):
                        continue

                    row_tuple = (a["section_id"], d, p, a["id"], a["teacher_id"])
                    placed_rows.append(row_tuple)
                    teacher_busy.add((a["teacher_id"], d, p))
                    sec_slots.setdefault((a["section_id"], d, p), []).append((a["id"], is_opt, a["subject_id"]))
                    sec_day_subject[(a["section_id"], d, a["subject_id"])] = sec_day_subject.get((a["section_id"], d, a["subject_id"]), 0) + 1
                    asg_counts[a["id"]] = asg_counts.get(a["id"], 0) + 1
                    placed = True
                    break
                if placed:
                    break
            if not placed:
                rem_now = int(a["periods_per_week"]) - int(asg_counts.get(a["id"], 0))
                if rem_now > 0:
                    unscheduled_work.append({
                        "assignment_id": a["id"],
                        "section": a["section_label"],
                        "subject": a["subject_name"],
                        "remaining": rem_now,
                        "reason": "No conflict-free slot available without altering existing schedule",
                    })
                break

    if placed_rows:
        conn.executemany(
            "INSERT INTO timetable (section_id, day, period, assignment_id, teacher_id) VALUES (?,?,?,?,?)",
            placed_rows,
        )
    validation = scheduler.validate_timetable(conn)
    return {
        "mode": "fill_empty",
        "added_slots": len(placed_rows),
        "unscheduled_work": unscheduled_work,
        "valid": validation["valid"],
        "validation": validation,
    }


def run_controlled_generation(conn: sqlite3.Connection, body: dict, actor_user: dict, ip: str = "") -> dict:
    """ERP-005: Distinct Generate Fresh, Optimize Existing, and Fill Empty Slots operations."""
    ensure_timetable_bridge_schema(conn)
    b = body or {}
    mode = str(b.get("mode") or "").strip().lower()
    if mode not in ("fresh", "optimize", "fill_empty"):
        raise ValueError("Operation mode must be 'fresh', 'optimize', or 'fill_empty'.")

    section_ids = [int(s) for s in (b.get("section_ids") or [])] or None
    if mode == "fresh" and not section_ids:
        section_ids = [
            r[0]
            for r in conn.execute(
                "SELECT s.id FROM sections s JOIN classes c ON c.id=s.class_id WHERE COALESCE(c.wing,'secondary')='secondary' ORDER BY s.id"
            ).fetchall()
        ]

    safety_backup = db_health.create_backup(f"pre_tt_{mode}")

    if mode == "fresh":
        gen_res = scheduler.generate(conn, section_ids)
        result = {
            "mode": "fresh",
            "placed": gen_res["placed"],
            "unplaced": gen_res["unplaced"],
            "consecutive_violations": gen_res.get("consecutive_violations", 0),
            "valid": gen_res["validation"]["valid"],
            "unscheduled_work": gen_res["validation"].get("missing_periods", []),
            "hard_conflicts": (
                gen_res["validation"].get("teacher_conflicts", [])
                + gen_res["validation"].get("section_overlaps", [])
            ),
            "safety_backup": safety_backup,
        }
    elif mode == "optimize":
        opt = tt_intelligence.optimize_soft_quality(conn)
        val = scheduler.validate_timetable(conn)
        result = {
            "mode": "optimize",
            "optimized": opt["optimized"],
            "swaps_applied": opt["swaps_applied"],
            "before_score": opt["before"]["quality_score"],
            "after_score": opt["after"]["quality_score"],
            "valid": val["valid"],
            "hard_conflicts": val.get("teacher_conflicts", []) + val.get("section_overlaps", []),
            "unscheduled_work": val.get("missing_periods", []),
            "safety_backup": safety_backup,
        }
    else:
        fill = _fill_empty_slots(conn, section_ids=section_ids)
        result = {
            "mode": "fill_empty",
            "added_slots": fill["added_slots"],
            "valid": fill["valid"],
            "hard_conflicts": (
                fill["validation"].get("teacher_conflicts", [])
                + fill["validation"].get("section_overlaps", [])
            ),
            "unscheduled_work": fill["unscheduled_work"],
            "safety_backup": safety_backup,
        }

    conn.execute(
        """INSERT INTO erp_timetable_notifications (target_role, target_teacher_id, category, title, message, created_by)
           VALUES ('all', NULL, 'TIMETABLE_CHANGE', ?, ?, ?)""",
        (
            f"Timetable Updated ({mode.replace('_', ' ').title()})",
            f"Controlled timetable operation '{mode}' completed by {actor_user['username']} (valid={result['valid']}).",
            actor_user["username"],
        ),
    )
    ef.log_audit(
        conn, user=actor_user, module_code="timetable", action="TIMETABLE_CONTROLLED_OP",
        entity_type="timetable", entity_id=mode,
        summary=f"Controlled timetable '{mode}' (valid={result['valid']}, backup={safety_backup['filename']})",
        after={k: v for k, v in result.items() if k != "safety_backup"},
        ip=ip,
    )
    return result


def get_daily_substitution_report(conn: sqlite3.Connection, sub_date: str | None = None) -> dict:
    """Summarize daily substitution allocations without altering the master timetable."""
    ensure_timetable_bridge_schema(conn)
    target_date = (sub_date or "").strip() or datetime.date.today().isoformat()
    _parse_sub_date(target_date, None)
    all_rows = list_substitutions(conn, sub_date=target_date)
    approved = [r for r in all_rows if r.get("status") == "APPROVED"]
    cancelled = [r for r in all_rows if r.get("status") != "APPROVED"]
    absent_ids = {r["original_teacher_id"] for r in approved}
    cover_ids = {r["substitute_teacher_id"] for r in approved}
    sch_row = conn.execute("SELECT value FROM settings WHERE key='school_name'").fetchone()
    act_sess = admin_modules.get_active_session(conn)
    return {
        "sub_date": target_date,
        "school_name": (sch_row["value"] if sch_row and sch_row["value"] else "Fuleswari Girls HS School"),
        "academic_session": (act_sess.get("session_name") if act_sess else "Current Session"),
        "total_records": len(all_rows),
        "approved_count": len(approved),
        "cancelled_count": len(cancelled),
        "absent_teachers_count": len(absent_ids),
        "covering_teachers_count": len(cover_ids),
        "items": all_rows,
        "master_timetable_preserved": True,
    }


def export_substitutions_report_xlsx(conn: sqlite3.Connection, sub_date: str | None = None) -> bytes:
    """Build a styled Excel workbook for the Daily Substitution Report."""
    rep = get_daily_substitution_report(conn, sub_date=sub_date)
    wb = Workbook()
    ws = wb.add_sheet("Daily Substitutions")
    st_title = wb.style(bold=True, size=14, color="312E81", h="left")
    st_sub = wb.style(italic=True, size=10, color="475569", h="left")
    st_head = wb.style(bold=True, color="FFFFFF", fill="4F46E5", border=True, h="center", wrap=True)
    st_cell = wb.style(size=10, border=True, h="left", wrap=True)
    st_num = wb.style(size=10, border=True, h="center")

    ws.merge(1, 1, 1, 8)
    ws.set(1, 1, f"{rep['school_name']} — Daily Substitution Report ({rep['sub_date']})", st_title)
    ws.merge(2, 1, 2, 8)
    ws.set(
        2,
        1,
        f"Academic Session: {rep['academic_session']}   |   Active Substitutions: {rep['approved_count']}   |   Absent Teachers: {rep['absent_teachers_count']}   |   Master Timetable Preserved",
        st_sub,
    )
    headers = ["Date", "Period", "Class & Section", "Subject", "Absent Teacher", "Substitute Teacher", "Reason", "Approved By / Status"]
    for idx, h in enumerate(headers, start=1):
        ws.set(4, idx, h, st_head)
    ws.heights[1] = 26
    ws.heights[4] = 28

    for r_idx, row in enumerate(rep["items"], start=5):
        ws.set(r_idx, 1, row.get("sub_date") or "", st_num)
        ws.set(r_idx, 2, f"P{row.get('period')}", st_num)
        ws.set(r_idx, 3, row.get("section_label") or "", st_cell)
        ws.set(r_idx, 4, row.get("subject_name") or "-", st_cell)
        ws.set(r_idx, 5, row.get("original_teacher_name") or "", st_cell)
        ws.set(r_idx, 6, row.get("substitute_teacher_name") or "", st_cell)
        ws.set(r_idx, 7, row.get("reason") or "-", st_cell)
        ws.set(r_idx, 8, f"{row.get('approved_by') or '-'} ({row.get('status')})", st_num)

    if not rep["items"]:
        ws.merge(5, 1, 5, 8)
        ws.set(5, 1, f"No substitutions recorded for {rep['sub_date']}. Master timetable remains unchanged.", st_sub)

    for col, w in enumerate((13, 9, 18, 22, 24, 24, 28, 22), start=1):
        ws.widths[col] = w
    return wb.to_bytes()
