"""Modules E & F: Student Daily/Monthly Attendance, Audited Corrections, Staff Attendance & Leave Alerts."""

import datetime
import re
import sqlite3

import admin_modules
import scheduler
from xlsx_writer import Workbook
from . import foundation as ef
from . import timetable_bridge as tb

STUDENT_STATUSES = ("PRESENT", "ABSENT", "LATE", "ON_LEAVE", "EXCUSED")
STAFF_STATUSES = ("PRESENT", "ABSENT", "HALF_DAY", "ON_LEAVE", "ON_DUTY")
LEAVE_TYPES = ("CASUAL", "MEDICAL", "EARNED", "MATERNITY", "PATERNITY", "SPECIAL", "DUTY", "OTHER")
MONTH_RE = re.compile(r"^\d{4}-\d{2}$")


def ensure_attendance_schema(conn: sqlite3.Connection) -> None:
    """Apply idempotent migration 006_erp_attendance_leave without modifying existing tables."""
    tb.ensure_timetable_bridge_schema(conn)
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS erp_student_attendance (
            id INTEGER PRIMARY KEY,
            session_id INTEGER NOT NULL REFERENCES academic_sessions(id) ON DELETE CASCADE,
            section_id INTEGER NOT NULL REFERENCES sections(id) ON DELETE CASCADE,
            enrolment_id INTEGER NOT NULL REFERENCES erp_student_enrolments(id) ON DELETE CASCADE,
            student_id INTEGER NOT NULL REFERENCES erp_student_profiles(id) ON DELETE CASCADE,
            att_date TEXT NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('PRESENT','ABSENT','LATE','ON_LEAVE','EXCUSED')),
            remarks TEXT DEFAULT '',
            marked_by TEXT DEFAULT '',
            updated_by TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(enrolment_id, att_date)
        );

        CREATE INDEX IF NOT EXISTS idx_erp_stu_att_sec_date ON erp_student_attendance(section_id, att_date);
        CREATE INDEX IF NOT EXISTS idx_erp_stu_att_stu_date ON erp_student_attendance(student_id, att_date);

        CREATE TABLE IF NOT EXISTS erp_attendance_corrections (
            id INTEGER PRIMARY KEY,
            attendance_id INTEGER NOT NULL REFERENCES erp_student_attendance(id) ON DELETE CASCADE,
            enrolment_id INTEGER NOT NULL REFERENCES erp_student_enrolments(id) ON DELETE CASCADE,
            att_date TEXT NOT NULL,
            old_status TEXT NOT NULL,
            new_status TEXT NOT NULL,
            reason TEXT NOT NULL,
            corrected_by TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS erp_staff_attendance (
            id INTEGER PRIMARY KEY,
            staff_id INTEGER NOT NULL REFERENCES erp_staff_profiles(id) ON DELETE CASCADE,
            att_date TEXT NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('PRESENT','ABSENT','HALF_DAY','ON_LEAVE','ON_DUTY')),
            remarks TEXT DEFAULT '',
            marked_by TEXT DEFAULT '',
            updated_by TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(staff_id, att_date)
        );

        CREATE INDEX IF NOT EXISTS idx_erp_stf_att_date ON erp_staff_attendance(att_date);

        CREATE TABLE IF NOT EXISTS erp_staff_leaves (
            id INTEGER PRIMARY KEY,
            staff_id INTEGER NOT NULL REFERENCES erp_staff_profiles(id) ON DELETE CASCADE,
            leave_type TEXT NOT NULL CHECK (leave_type IN ('CASUAL','MEDICAL','EARNED','MATERNITY','DUTY','OTHER')),
            start_date TEXT NOT NULL,
            end_date TEXT NOT NULL,
            days_count INTEGER NOT NULL DEFAULT 1,
            reason TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING','APPROVED','REJECTED','CANCELLED')),
            applied_by TEXT DEFAULT '',
            reviewed_by TEXT DEFAULT '',
            review_note TEXT DEFAULT '',
            substitute_alert_count INTEGER NOT NULL DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            reviewed_at TEXT
        );

        CREATE INDEX IF NOT EXISTS idx_erp_leaves_status ON erp_staff_leaves(status, start_date);
    """)
    conn.execute(
        "INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)",
        ("006_erp_attendance_leave",),
    )
    conn.commit()


def _parse_iso_date(val: str, label: str = "Date") -> datetime.date:
    s = (val or "").strip()
    try:
        return datetime.date.fromisoformat(s)
    except ValueError:
        raise ValueError(f"{label} must be a valid YYYY-MM-DD date.")


def check_teacher_section_access(conn: sqlite3.Connection, user: dict | None, section_id: int) -> None:
    if not user or user.get("role") != "teacher":
        return
    tid = user.get("teacher_id")
    if not tid:
        raise PermissionError("Teacher account is not linked to a teacher record.")
    sec = conn.execute("SELECT class_teacher_id FROM sections WHERE id=?", (int(section_id),)).fetchone()
    if sec and sec["class_teacher_id"] == tid:
        return
    asg = conn.execute(
        "SELECT 1 FROM assignments WHERE teacher_id=? AND section_id=? LIMIT 1",
        (tid, int(section_id)),
    ).fetchone()
    if not asg:
        raise PermissionError("Access denied: you are not assigned to this class/section.")


def get_accessible_sections(conn: sqlite3.Connection, user: dict) -> dict:
    ensure_attendance_schema(conn)
    sessions = admin_modules.list_sessions(conn)
    active = admin_modules.get_active_session(conn)
    if user.get("role") == "teacher":
        tid = user.get("teacher_id") or -1
        secs = conn.execute(
            """SELECT DISTINCT s.id, s.class_id, s.name, c.name AS class_name,
                      c.name || ' - ' || s.name AS label, s.stream
               FROM sections s
               JOIN classes c ON c.id = s.class_id
               LEFT JOIN assignments a ON a.section_id = s.id AND a.teacher_id = ?
               WHERE s.class_teacher_id = ? OR a.id IS NOT NULL
               ORDER BY c.id, s.name""",
            (tid, tid),
        ).fetchall()
    else:
        secs = conn.execute(
            """SELECT s.id, s.class_id, s.name, c.name AS class_name,
                      c.name || ' - ' || s.name AS label, s.stream
               FROM sections s
               JOIN classes c ON c.id = s.class_id
               ORDER BY c.id, s.name"""
        ).fetchall()
    return {
        "sessions": sessions,
        "active_session": active,
        "sections": [dict(r) for r in secs],
    }


# --------------------------------------------------------------------------- Module E: Student Attendance
def get_student_daily_attendance(
    conn: sqlite3.Connection,
    *,
    section_id: int,
    att_date: str,
    session_id=None,
    user: dict | None = None,
) -> dict:
    ensure_attendance_schema(conn)
    dt = _parse_iso_date(att_date, "Attendance date")
    check_teacher_section_access(conn, user, section_id)

    if not session_id:
        act = admin_modules.get_active_session(conn)
        session_id = act["id"] if act else None
    else:
        session_id = int(session_id)

    sec = conn.execute(
        "SELECT s.id, c.name || ' - ' || s.name AS label FROM sections s JOIN classes c ON c.id=s.class_id WHERE s.id=?",
        (int(section_id),),
    ).fetchone()
    if not sec:
        raise LookupError("Section not found.")

    rows = conn.execute(
        """SELECT e.id AS enrolment_id, e.student_id, e.roll_no, e.enrolment_status,
                  p.student_uid, p.full_name, p.gender,
                  a.id AS attendance_id, a.status AS att_status, a.remarks,
                  a.marked_by, a.updated_by, a.updated_at,
                  (SELECT COUNT(*) FROM erp_attendance_corrections ac WHERE ac.attendance_id = a.id) AS correction_count
           FROM erp_student_enrolments e
           JOIN erp_student_profiles p ON p.id = e.student_id
           LEFT JOIN erp_student_attendance a ON a.enrolment_id = e.id AND a.att_date = ?
           WHERE e.session_id = ? AND e.section_id = ? AND e.enrolment_status = 'ACTIVE'
           ORDER BY CAST(e.roll_no AS INTEGER), e.roll_no, p.full_name""",
        (dt.isoformat(), session_id, int(section_id)),
    ).fetchall()

    items = [dict(r) for r in rows]
    counts = {st: 0 for st in STUDENT_STATUSES}
    unmarked = 0
    for it in items:
        st = it["att_status"]
        if st in counts:
            counts[st] += 1
        else:
            unmarked += 1

    return {
        "session_id": session_id,
        "section_id": int(section_id),
        "section_label": sec["label"],
        "att_date": dt.isoformat(),
        "items": items,
        "summary": {**counts, "unmarked": unmarked, "total": len(items)},
    }


def save_student_daily_attendance(conn: sqlite3.Connection, body: dict, actor_user: dict, ip: str = "") -> dict:
    """ERP-006: Mark/update enrolment-linked daily student attendance with audited corrections."""
    ensure_attendance_schema(conn)
    b = body or {}
    section_id = int(b.get("section_id") or 0)
    if not section_id:
        raise ValueError("Section is required.")
    dt = _parse_iso_date(str(b.get("att_date") or ""), "Attendance date")
    att_date = dt.isoformat()
    check_teacher_section_access(conn, actor_user, section_id)

    session_id = b.get("session_id")
    if not session_id:
        act = admin_modules.get_active_session(conn)
        session_id = act["id"] if act else None
    else:
        session_id = int(session_id)

    records = b.get("records") or []
    if not isinstance(records, list) or not records:
        raise ValueError("At least one student attendance record is required.")
    correction_reason = str(b.get("correction_reason") or "").strip()

    enrol_rows = {
        r["id"]: dict(r)
        for r in conn.execute(
            "SELECT id, student_id, session_id, section_id, enrolment_status FROM erp_student_enrolments WHERE session_id=? AND section_id=?",
            (session_id, section_id),
        ).fetchall()
    }

    inserted, updated, corrections = 0, 0, 0
    actor_name = actor_user["username"] if actor_user else "system"

    for rec in records:
        eid = int(rec.get("enrolment_id") or 0)
        st = str(rec.get("status") or "").strip().upper()
        remarks = str(rec.get("remarks") or "").strip()[:200]
        if st not in STUDENT_STATUSES:
            raise ValueError(f"Invalid attendance status '{st}'.")
        enrol = enrol_rows.get(eid)
        if not enrol:
            raise ValueError(f"Enrolment #{eid} does not belong to the selected session and section.")
        if enrol["enrolment_status"] != "ACTIVE":
            raise ValueError(f"Cannot mark attendance for non-active enrolment #{eid} ({enrol['enrolment_status']}).")

        existing = conn.execute(
            "SELECT * FROM erp_student_attendance WHERE enrolment_id=? AND att_date=?",
            (eid, att_date),
        ).fetchone()

        if existing:
            if existing["status"] != st:
                if len(correction_reason) < 3:
                    raise ValueError(
                        "A correction_reason (at least 3 characters) is required when changing an already marked attendance status."
                    )
                conn.execute(
                    """INSERT INTO erp_attendance_corrections
                       (attendance_id, enrolment_id, att_date, old_status, new_status, reason, corrected_by)
                       VALUES (?,?,?,?,?,?,?)""",
                    (existing["id"], eid, att_date, existing["status"], st, correction_reason, actor_name),
                )
                conn.execute(
                    """UPDATE erp_student_attendance
                       SET status=?, remarks=?, updated_by=?, updated_at=CURRENT_TIMESTAMP
                       WHERE id=?""",
                    (st, remarks, actor_name, existing["id"]),
                )
                ef.log_audit(
                    conn, user=actor_user, module_code="attendance", action="STUDENT_ATTENDANCE_CORRECTION",
                    entity_type="erp_student_attendance", entity_id=str(existing["id"]),
                    summary=f"Corrected enrolment #{eid} on {att_date}: {existing['status']} -> {st}",
                    before={"status": existing["status"]}, after={"status": st},
                    reason=correction_reason, ip=ip,
                )
                corrections += 1
                updated += 1
            elif remarks != (existing["remarks"] or ""):
                conn.execute(
                    "UPDATE erp_student_attendance SET remarks=?, updated_by=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                    (remarks, actor_name, existing["id"]),
                )
                updated += 1
        else:
            conn.execute(
                """INSERT INTO erp_student_attendance (
                       session_id, section_id, enrolment_id, student_id, att_date, status, remarks, marked_by, updated_by
                   ) VALUES (?,?,?,?,?,?,?,?,?)""",
                (session_id, section_id, eid, enrol["student_id"], att_date, st, remarks, actor_name, actor_name),
            )
            inserted += 1

    ef.log_audit(
        conn, user=actor_user, module_code="attendance", action="STUDENT_ATTENDANCE_MARK",
        entity_type="sections", entity_id=str(section_id),
        summary=f"Saved daily attendance for section #{section_id} on {att_date}: {inserted} new, {updated} updated ({corrections} corrected)",
        ip=ip,
    )
    res = get_student_daily_attendance(conn, section_id=section_id, att_date=att_date, session_id=session_id, user=actor_user)
    res["inserted"] = inserted
    res["updated"] = updated
    res["corrections"] = corrections
    return res


def get_student_monthly_register(
    conn: sqlite3.Connection,
    *,
    section_id: int,
    month: str,
    session_id=None,
    absence_threshold: int = 3,
    user: dict | None = None,
) -> dict:
    ensure_attendance_schema(conn)
    m_str = (month or "").strip()
    if not MONTH_RE.match(m_str):
        raise ValueError("Month must be in YYYY-MM format.")
    check_teacher_section_access(conn, user, section_id)

    if not session_id:
        act = admin_modules.get_active_session(conn)
        session_id = act["id"] if act else None
    else:
        session_id = int(session_id)

    sec = conn.execute(
        "SELECT s.id, c.name || ' - ' || s.name AS label FROM sections s JOIN classes c ON c.id=s.class_id WHERE s.id=?",
        (int(section_id),),
    ).fetchone()
    if not sec:
        raise LookupError("Section not found.")

    like_pat = f"{m_str}-%"
    # Preserve historical attendance even if enrolment was subsequently PROMOTED or TRANSFERRED
    enrolments = conn.execute(
        """SELECT DISTINCT e.id AS enrolment_id, e.student_id, e.roll_no, e.enrolment_status,
                  p.student_uid, p.full_name
           FROM erp_student_enrolments e
           JOIN erp_student_profiles p ON p.id = e.student_id
           LEFT JOIN erp_student_attendance a ON a.enrolment_id = e.id AND a.att_date LIKE ?
           WHERE e.session_id = ? AND e.section_id = ?
             AND (e.enrolment_status = 'ACTIVE' OR a.id IS NOT NULL)
           ORDER BY CAST(e.roll_no AS INTEGER), e.roll_no, p.full_name""",
        (like_pat, session_id, int(section_id)),
    ).fetchall()

    att_rows = conn.execute(
        """SELECT enrolment_id, att_date, status
           FROM erp_student_attendance
           WHERE session_id=? AND section_id=? AND att_date LIKE ?
           ORDER BY att_date ASC""",
        (session_id, int(section_id), like_pat),
    ).fetchall()

    dates = sorted({r["att_date"] for r in att_rows})
    att_map = {}
    for r in att_rows:
        att_map.setdefault(r["enrolment_id"], {})[r["att_date"]] = r["status"]

    students_out = []
    alerts = []
    thresh = max(1, int(absence_threshold or 3))

    for e in enrolments:
        by_date = att_map.get(e["enrolment_id"], {})
        days_marked = len(by_date)
        present_days = sum(1 for st in by_date.values() if st in ("PRESENT", "LATE"))
        absent_days = sum(1 for st in by_date.values() if st == "ABSENT")
        leave_excused = sum(1 for st in by_date.values() if st in ("ON_LEAVE", "EXCUSED"))
        pct = round(100.0 * present_days / days_marked, 1) if days_marked else 0.0

        # Calculate max consecutive ABSENT streak across recorded dates
        streak = 0
        max_streak = 0
        for d in dates:
            if by_date.get(d) == "ABSENT":
                streak += 1
                max_streak = max(max_streak, streak)
            elif d in by_date:
                streak = 0

        low_pct = days_marked >= 3 and pct < 75.0
        long_alert = max_streak >= thresh or low_pct
        rec = {
            "enrolment_id": e["enrolment_id"],
            "student_id": e["student_id"],
            "student_uid": e["student_uid"],
            "full_name": e["full_name"],
            "roll_no": e["roll_no"],
            "enrolment_status": e["enrolment_status"],
            "days_marked": days_marked,
            "present_days": present_days,
            "absent_days": absent_days,
            "leave_excused_days": leave_excused,
            "attendance_pct": pct,
            "max_consecutive_absences": max_streak,
            "long_absence_alert": long_alert,
            "by_date": by_date,
        }
        students_out.append(rec)
        if long_alert:
            alerts.append({
                "student_id": e["student_id"],
                "student_uid": e["student_uid"],
                "full_name": e["full_name"],
                "roll_no": e["roll_no"],
                "max_consecutive_absences": max_streak,
                "attendance_pct": pct,
                "reason": (
                    f"{max_streak} consecutive absence(s)" if max_streak >= thresh else f"Low attendance ({pct}%)"
                ),
            })

    avg_pct = round(sum(s["attendance_pct"] for s in students_out if s["days_marked"] > 0) / max(1, sum(1 for s in students_out if s["days_marked"] > 0)), 1)
    return {
        "session_id": session_id,
        "section_id": int(section_id),
        "section_label": sec["label"],
        "month": m_str,
        "dates": dates,
        "students": students_out,
        "alerts": alerts,
        "summary": {
            "total_students": len(students_out),
            "working_days_marked": len(dates),
            "average_attendance_pct": avg_pct,
            "alert_count": len(alerts),
        },
    }


def export_student_monthly_xlsx(conn: sqlite3.Connection, *, section_id: int, month: str, session_id=None) -> tuple[bytes, str]:
    reg = get_student_monthly_register(conn, section_id=section_id, month=month, session_id=session_id)
    wb = Workbook()
    ws = wb.add_sheet("Monthly Register")
    st_h = wb.style(bold=True, color="FFFFFF", fill="1E3A8A", border=True, h="center")
    st_c = wb.style(border=True)
    headers = ["Roll", "Student UID", "Student Name", "Status", "Days Marked", "Present", "Absent", "Leave/Excused", "Attendance %", "Max Absent Streak", "Alert"]
    for ci, h in enumerate(headers, start=1):
        ws.set(1, ci, h, st_h)
        ws.widths[ci] = 16
    for ri, s in enumerate(reg["students"], start=2):
        vals = [
            s["roll_no"], s["student_uid"], s["full_name"], s["enrolment_status"],
            s["days_marked"], s["present_days"], s["absent_days"], s["leave_excused_days"],
            s["attendance_pct"], s["max_consecutive_absences"], "ALERT" if s["long_absence_alert"] else "OK",
        ]
        for ci, v in enumerate(vals, start=1):
            ws.set(ri, ci, v, st_c)
    safe_sec = re.sub(r"[^A-Za-z0-9_-]+", "_", reg["section_label"])
    return wb.to_bytes(), f"Attendance_Register_{safe_sec}_{reg['month']}.xlsx"


def list_attendance_corrections(conn: sqlite3.Connection, *, section_id=None, month: str | None = None) -> list:
    ensure_attendance_schema(conn)
    where = ["1=1"]
    args = []
    if section_id:
        where.append("sa.section_id = ?")
        args.append(int(section_id))
    if month and MONTH_RE.match(month.strip()):
        where.append("ac.att_date LIKE ?")
        args.append(f"{month.strip()}-%")
    return [
        dict(r)
        for r in conn.execute(
            f"""SELECT ac.*, p.student_uid, p.full_name, e.roll_no,
                       c.name || ' - ' || s.name AS section_label
                FROM erp_attendance_corrections ac
                JOIN erp_student_attendance sa ON sa.id = ac.attendance_id
                JOIN erp_student_enrolments e ON e.id = ac.enrolment_id
                JOIN erp_student_profiles p ON p.id = e.student_id
                JOIN sections s ON s.id = sa.section_id
                JOIN classes c ON c.id = s.class_id
                WHERE {' AND '.join(where)}
                ORDER BY ac.id DESC LIMIT 200""",
            args,
        ).fetchall()
    ]


# --------------------------------------------------------------------------- Module F: Staff Attendance & Leave
def get_staff_daily_attendance(conn: sqlite3.Connection, *, att_date: str) -> dict:
    ensure_attendance_schema(conn)
    dt = _parse_iso_date(att_date, "Staff attendance date")
    ds = dt.isoformat()
    rows = conn.execute(
        """SELECT sp.id AS staff_id, sp.employee_code, sp.full_name, sp.staff_category,
                  sp.designation, sp.department, sp.service_status, sp.teacher_id,
                  sa.id AS attendance_id, sa.status AS att_status, sa.remarks, sa.updated_by,
                  (SELECT l.leave_type || ' (' || l.start_date || ' to ' || l.end_date || ')'
                   FROM erp_staff_leaves l
                   WHERE l.staff_id = sp.id AND l.status = 'APPROVED' AND ? BETWEEN l.start_date AND l.end_date
                   LIMIT 1) AS approved_leave_label
           FROM erp_staff_profiles sp
           LEFT JOIN erp_staff_attendance sa ON sa.staff_id = sp.id AND sa.att_date = ?
           WHERE sp.is_archived = 0 AND sp.service_status IN ('ACTIVE', 'ON_LEAVE')
           ORDER BY sp.staff_category, sp.full_name""",
        (ds, ds),
    ).fetchall()
    items = [dict(r) for r in rows]
    counts = {st: 0 for st in STAFF_STATUSES}
    unmarked = 0
    for it in items:
        st = it["att_status"]
        if st in counts:
            counts[st] += 1
        else:
            unmarked += 1
    return {"att_date": ds, "items": items, "summary": {**counts, "unmarked": unmarked, "total": len(items)}}


def save_staff_daily_attendance(conn: sqlite3.Connection, body: dict, actor_user: dict, ip: str = "") -> dict:
    ensure_attendance_schema(conn)
    b = body or {}
    dt = _parse_iso_date(str(b.get("att_date") or ""), "Staff attendance date")
    ds = dt.isoformat()
    records = b.get("records") or []
    if not isinstance(records, list) or not records:
        raise ValueError("At least one staff attendance record is required.")
    actor = actor_user["username"] if actor_user else "system"
    valid_staff = {r[0] for r in conn.execute("SELECT id FROM erp_staff_profiles WHERE is_archived=0").fetchall()}

    for rec in records:
        sid = int(rec.get("staff_id") or 0)
        st = str(rec.get("status") or "").strip().upper()
        remarks = str(rec.get("remarks") or "").strip()[:200]
        if sid not in valid_staff:
            raise LookupError(f"Staff profile #{sid} not found.")
        if st not in STAFF_STATUSES:
            raise ValueError(f"Invalid staff attendance status '{st}'.")
        conn.execute(
            """INSERT INTO erp_staff_attendance (staff_id, att_date, status, remarks, marked_by, updated_by)
               VALUES (?,?,?,?,?,?)
               ON CONFLICT(staff_id, att_date)
               DO UPDATE SET status=excluded.status, remarks=excluded.remarks, updated_by=excluded.updated_by, updated_at=CURRENT_TIMESTAMP""",
            (sid, ds, st, remarks, actor, actor),
        )

    ef.log_audit(
        conn, user=actor_user, module_code="attendance", action="STAFF_ATTENDANCE_MARK",
        entity_type="erp_staff_attendance", entity_id=ds,
        summary=f"Saved daily staff attendance for {len(records)} staff member(s) on {ds}", ip=ip,
    )
    return get_staff_daily_attendance(conn, att_date=ds)


def get_staff_monthly_report(conn: sqlite3.Connection, *, month: str) -> dict:
    ensure_attendance_schema(conn)
    m_str = (month or "").strip()
    if not MONTH_RE.match(m_str):
        raise ValueError("Month must be in YYYY-MM format.")
    like_pat = f"{m_str}-%"
    rows = conn.execute(
        """SELECT sp.id AS staff_id, sp.employee_code, sp.full_name, sp.staff_category, sp.department,
                  COUNT(sa.id) AS days_marked,
                  SUM(CASE WHEN sa.status IN ('PRESENT','ON_DUTY') THEN 1 ELSE 0 END) AS present_days,
                  SUM(CASE WHEN sa.status='HALF_DAY' THEN 1 ELSE 0 END) AS half_days,
                  SUM(CASE WHEN sa.status='ON_LEAVE' THEN 1 ELSE 0 END) AS leave_days,
                  SUM(CASE WHEN sa.status='ABSENT' THEN 1 ELSE 0 END) AS absent_days
           FROM erp_staff_profiles sp
           LEFT JOIN erp_staff_attendance sa ON sa.staff_id = sp.id AND sa.att_date LIKE ?
           WHERE sp.is_archived = 0
           GROUP BY sp.id
           ORDER BY sp.staff_category, sp.full_name""",
        (like_pat,),
    ).fetchall()
    return {"month": m_str, "items": [dict(r) for r in rows]}


def export_staff_attendance_xlsx(conn: sqlite3.Connection, *, month: str) -> tuple[bytes, str]:
    rep = get_staff_monthly_report(conn, month=month)
    wb = Workbook()
    ws = wb.add_sheet("Staff Attendance")
    st_h = wb.style(bold=True, color="FFFFFF", fill="1E3A8A", border=True, h="center")
    st_c = wb.style(border=True)
    headers = ["Emp Code", "Staff Name", "Category", "Department", "Days Marked", "Present", "Half Day", "On Leave", "Absent"]
    for ci, h in enumerate(headers, start=1):
        ws.set(1, ci, h, st_h)
        ws.widths[ci] = 17
    for ri, r in enumerate(rep["items"], start=2):
        vals = [
            r["employee_code"], r["full_name"], r["staff_category"], r["department"] or "",
            r["days_marked"], r["present_days"] or 0, r["half_days"] or 0, r["leave_days"] or 0, r["absent_days"] or 0,
        ]
        for ci, v in enumerate(vals, start=1):
            ws.set(ri, ci, v, st_c)
    return wb.to_bytes(), f"Staff_Attendance_{rep['month']}.xlsx"


def _count_leave_days(conn: sqlite3.Connection, start_d: datetime.date, end_d: datetime.date, *, exclude_holidays_weekends: bool = True, session_id: int | None = None) -> float:
    if not exclude_holidays_weekends:
        return float((end_d - start_d).days + 1)
    hol_set = set()
    for r in conn.execute(
        "SELECT holiday_date FROM erp_school_holidays WHERE (? IS NULL OR session_id=?) AND category IN ('HOLIDAY','VACATION')",
        (session_id, session_id),
    ).fetchall():
        hol_set.add(r["holiday_date"])
    cnt = 0
    cur = start_d
    while cur <= end_d:
        ds = cur.isoformat()
        if cur.weekday() != 6 and ds not in hol_set:
            cnt += 1
        cur += datetime.timedelta(days=1)
    return float(max(0, cnt))


def _resolve_actor_staff_row(conn: sqlite3.Connection, actor_user: dict | None):
    if not actor_user:
        return None
    uid = actor_user.get("id")
    tid = actor_user.get("teacher_id")
    sp = None
    if uid:
        sp = conn.execute("SELECT * FROM erp_staff_profiles WHERE user_id=? AND is_archived=0 LIMIT 1", (int(uid),)).fetchone()
    if not sp and tid:
        sp = conn.execute("SELECT * FROM erp_staff_profiles WHERE teacher_id=? AND is_archived=0 LIMIT 1", (int(tid),)).fetchone()
    return sp


def list_leave_types(conn: sqlite3.Connection, *, active_only: bool = False) -> list[dict]:
    ensure_attendance_schema(conn)
    w = "WHERE is_active=1" if active_only else ""
    return [dict(r) for r in conn.execute(f"SELECT * FROM erp_leave_types {w} ORDER BY sort_order, name").fetchall()]


def save_leave_type(conn: sqlite3.Connection, body: dict, actor_user: dict, ip: str = "") -> dict:
    ensure_attendance_schema(conn)
    if actor_user.get("role") not in ("super_admin", "principal"):
        raise PermissionError("Only Principal or Super Admin can configure leave categories.")
    b = body or {}
    code = re.sub(r"[^A-Z0-9_]", "_", str(b.get("code") or "").strip().upper())
    name = str(b.get("name") or "").strip()
    if not code or not name:
        raise ValueError("Leave type code and name are required.")
    desc = str(b.get("description") or "").strip()
    adays = float(b.get("annual_default_days") or 0)
    if adays < 0:
        raise ValueError("Annual default days cannot be negative.")
    exhol = 1 if b.get("exclude_holidays", True) else 0
    is_act = 1 if b.get("is_active", True) else 0
    conn.execute(
        """INSERT INTO erp_leave_types (code, name, description, annual_default_days, exclude_holidays, is_active)
           VALUES (?,?,?,?,?,?)
           ON CONFLICT(code) DO UPDATE SET name=excluded.name, description=excluded.description,
               annual_default_days=excluded.annual_default_days, exclude_holidays=excluded.exclude_holidays, is_active=excluded.is_active""",
        (code, name, desc, adays, exhol, is_act),
    )
    ef.log_audit(conn, user=actor_user, module_code="attendance", action="LEAVE_TYPE_SAVE", entity_type="erp_leave_types", entity_id=code, summary=f"Configured leave category {name} ({code})", ip=ip)
    conn.commit()
    return dict(conn.execute("SELECT * FROM erp_leave_types WHERE code=?", (code,)).fetchone())


def list_leave_balances(conn: sqlite3.Connection, *, actor_user: dict, staff_id: int | None = None, session_id: int | None = None) -> dict:
    ensure_attendance_schema(conn)
    if not session_id:
        act = admin_modules.get_active_session(conn)
        session_id = act["id"] if act else None
    if actor_user.get("role") == "teacher":
        sp = _resolve_actor_staff_row(conn, actor_user)
        staff_id = sp["id"] if sp else -1
    where = ["1=1"]
    args = []
    if session_id:
        where.append("b.session_id = ?")
        args.append(int(session_id))
    if staff_id:
        where.append("b.staff_id = ?")
        args.append(int(staff_id))
    items = [
        dict(r)
        for r in conn.execute(
            f"""SELECT b.*, sp.employee_code, sp.full_name, sp.designation,
                       COALESCE(lt.name, b.leave_code) AS leave_name,
                       (b.allocated_days + b.carried_forward - b.used_days) AS remaining_days
                FROM erp_staff_leave_balances b
                JOIN erp_staff_profiles sp ON sp.id = b.staff_id
                LEFT JOIN erp_leave_types lt ON UPPER(lt.code)=UPPER(b.leave_code)
                WHERE {' AND '.join(where)}
                ORDER BY sp.full_name, lt.sort_order, b.leave_code""",
            args,
        ).fetchall()
    ]
    return {"session_id": session_id, "items": items}


def set_leave_balance(conn: sqlite3.Connection, body: dict, actor_user: dict, ip: str = "") -> dict:
    ensure_attendance_schema(conn)
    if actor_user.get("role") not in ("super_admin", "principal"):
        raise PermissionError("Only Principal or Super Admin can verify/set leave balances.")
    b = body or {}
    staff_id = int(b.get("staff_id") or 0)
    sp = conn.execute("SELECT * FROM erp_staff_profiles WHERE id=?", (staff_id,)).fetchone()
    if not sp:
        raise LookupError("Staff profile not found.")
    session_id = int(b["session_id"]) if b.get("session_id") else (admin_modules.get_active_session(conn) or {}).get("id")
    if not session_id:
        raise ValueError("No active academic session configured.")
    lcode = str(b.get("leave_code") or "CASUAL").strip().upper()
    if not conn.execute("SELECT 1 FROM erp_leave_types WHERE UPPER(code)=?", (lcode,)).fetchone():
        raise ValueError("Invalid leave_code.")
    alloc = float(b.get("allocated_days") or 0)
    cf = float(b.get("carried_forward") or 0)
    if alloc < 0 or cf < 0:
        raise ValueError("Leave balance values cannot be negative.")
    ts = datetime.datetime.utcnow().isoformat(timespec="seconds")
    uname = actor_user.get("username", "")
    conn.execute(
        """INSERT INTO erp_staff_leave_balances
               (session_id, staff_id, leave_code, allocated_days, used_days, carried_forward, verified_by, verified_at, remarks)
           VALUES (?,?,?,?,0,?,?,?,?)
           ON CONFLICT(session_id, staff_id, leave_code) DO UPDATE SET
               allocated_days=excluded.allocated_days, carried_forward=excluded.carried_forward,
               verified_by=excluded.verified_by, verified_at=excluded.verified_at,
               remarks=excluded.remarks, updated_at=CURRENT_TIMESTAMP""",
        (session_id, staff_id, lcode, alloc, cf, uname, ts, str(b.get("remarks") or "").strip()),
    )
    ef.log_audit(conn, user=actor_user, module_code="attendance", action="LEAVE_BALANCE_SET", entity_type="erp_staff_leave_balances", entity_id=f"{staff_id}:{lcode}", summary=f"Set {lcode} balance for {sp['employee_code']}: alloc={alloc}, cf={cf}", ip=ip)
    conn.commit()
    return dict(conn.execute("SELECT *, (allocated_days + carried_forward - used_days) AS remaining_days FROM erp_staff_leave_balances WHERE session_id=? AND staff_id=? AND leave_code=?", (session_id, staff_id, lcode)).fetchone())


def list_leaves(conn: sqlite3.Connection, *, user: dict, status: str | None = None, staff_id: int | None = None, leave_type: str | None = None, session_id: int | None = None) -> list:
    ensure_attendance_schema(conn)
    where = ["1=1"]
    args = []
    if user.get("role") == "teacher":
        sp = _resolve_actor_staff_row(conn, user)
        where.append("l.staff_id = ?")
        args.append(sp["id"] if sp else -1)
    elif staff_id:
        where.append("l.staff_id = ?")
        args.append(int(staff_id))
    if status:
        where.append("l.status = ?")
        args.append(status.strip().upper())
    if leave_type:
        where.append("UPPER(l.leave_type) = ?")
        args.append(leave_type.strip().upper())
    if session_id:
        where.append("l.session_id = ?")
        args.append(int(session_id))

    return [
        dict(r)
        for r in conn.execute(
            f"""SELECT l.*, sp.employee_code, sp.full_name, sp.designation, sp.staff_category, sp.department, sp.teacher_id,
                       COALESCE(lt.name, l.leave_type) AS leave_type_name,
                       rsp.full_name AS reliever_name, rsp.employee_code AS reliever_code,
                       d.original_name AS supporting_doc_name
                FROM erp_staff_leaves l
                JOIN erp_staff_profiles sp ON sp.id = l.staff_id
                LEFT JOIN erp_leave_types lt ON UPPER(lt.code) = UPPER(l.leave_type)
                LEFT JOIN erp_staff_profiles rsp ON rsp.id = l.reliever_staff_id
                LEFT JOIN erp_documents d ON d.id = l.supporting_doc_id
                WHERE {' AND '.join(where)}
                ORDER BY CASE l.status WHEN 'PENDING' THEN 0 WHEN 'SUBMITTED' THEN 1 WHEN 'RETURNED' THEN 2 WHEN 'DRAFT' THEN 3 ELSE 4 END, l.id DESC
                LIMIT 300""",
            args,
        ).fetchall()
    ]


def get_leave_dashboard_summary(conn: sqlite3.Connection, *, user: dict) -> dict:
    ensure_attendance_schema(conn)
    leaves = list_leaves(conn, user=user)
    today = datetime.date.today().isoformat()
    counts = {
        "total": len(leaves),
        "draft": sum(1 for l in leaves if l["status"] == "DRAFT"),
        "pending": sum(1 for l in leaves if l["status"] in ("PENDING", "SUBMITTED")),
        "approved": sum(1 for l in leaves if l["status"] == "APPROVED"),
        "rejected": sum(1 for l in leaves if l["status"] == "REJECTED"),
        "returned": sum(1 for l in leaves if l["status"] == "RETURNED"),
        "cancelled": sum(1 for l in leaves if l["status"] == "CANCELLED"),
        "on_leave_today": sum(1 for l in leaves if l["status"] == "APPROVED" and l["start_date"] <= today <= l["end_date"]),
        "upcoming": sum(1 for l in leaves if l["status"] == "APPROVED" and l["start_date"] > today),
    }
    calendar_rows = [l for l in leaves if l["status"] == "APPROVED" and l["end_date"] >= today][:30]
    return {"counts": counts, "items": leaves, "calendar": calendar_rows, "types": list_leave_types(conn), "today": today}


def apply_leave(conn: sqlite3.Connection, body: dict, actor_user: dict, ip: str = "") -> dict:
    ensure_attendance_schema(conn)
    b = body or {}
    if actor_user.get("role") == "teacher":
        sp = _resolve_actor_staff_row(conn, actor_user)
        if not sp:
            raise LookupError("No staff profile linked to your teacher account.")
        staff_id = sp["id"]
    else:
        staff_id = int(b.get("staff_id") or 0)
        if not staff_id:
            sp = _resolve_actor_staff_row(conn, actor_user)
            if not sp:
                raise LookupError("Staff profile not found.")
            staff_id = sp["id"]
        else:
            sp = conn.execute("SELECT * FROM erp_staff_profiles WHERE id=?", (staff_id,)).fetchone()
            if not sp:
                raise LookupError("Staff profile not found.")

    ltype = str(b.get("leave_type") or "CASUAL").strip().upper()
    lt_row = conn.execute("SELECT * FROM erp_leave_types WHERE UPPER(code)=? AND is_active=1", (ltype,)).fetchone()
    if not lt_row and ltype not in LEAVE_TYPES:
        raise ValueError("Invalid or inactive leave type.")

    sd = _parse_iso_date(str(b.get("start_date") or ""), "Start date")
    ed = _parse_iso_date(str(b.get("end_date") or ""), "End date")
    if ed < sd:
        raise ValueError("End date cannot be earlier than start date.")
    reason = str(b.get("reason") or "").strip()
    if len(reason) < 3:
        raise ValueError("Leave reason (at least 3 characters) is required.")

    act = admin_modules.get_active_session(conn)
    session_id = int(b["session_id"]) if b.get("session_id") else (act["id"] if act else None)
    ex_hw = bool(b.get("exclude_holidays_weekends", lt_row["exclude_holidays"] if lt_row else True))
    calc_days = _count_leave_days(conn, sd, ed, exclude_holidays_weekends=ex_hw, session_id=session_id)
    if b.get("days_count") not in (None, ""):
        try:
            days_cnt = float(b["days_count"])
            if days_cnt <= 0:
                raise ValueError("Number of leave days must be positive.")
        except (TypeError, ValueError):
            raise ValueError("Number of leave days must be a positive number.")
    else:
        days_cnt = calc_days if calc_days > 0 else float((ed - sd).days + 1)

    init_status = "DRAFT" if (b.get("as_draft") or str(b.get("status") or "").strip().upper() == "DRAFT") else "PENDING"
    reliever_id = int(b["reliever_staff_id"]) if b.get("reliever_staff_id") else None
    sup_doc_id = int(b["supporting_doc_id"]) if b.get("supporting_doc_id") else None
    app_date = str(b.get("application_date") or datetime.date.today().isoformat()).strip()

    cur = conn.execute(
        """INSERT INTO erp_staff_leaves (
               session_id, staff_id, leave_type, start_date, end_date, days_count,
               exclude_holidays_weekends, application_date, reason, address_during_leave,
               contact_during_leave, reliever_staff_id, supporting_doc_id, remarks, status, applied_by
           ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            session_id, staff_id, ltype, sd.isoformat(), ed.isoformat(), days_cnt,
            1 if ex_hw else 0, app_date, reason,
            str(b.get("address_during_leave") or "").strip(),
            str(b.get("contact_during_leave") or "").strip(),
            reliever_id, sup_doc_id, str(b.get("remarks") or "").strip(),
            init_status, actor_user["username"],
        ),
    )
    lid = cur.lastrowid
    if init_status == "PENDING":
        conn.execute(
            """INSERT INTO erp_timetable_notifications (target_role, target_teacher_id, category, title, message, created_by)
               VALUES ('principal', NULL, 'STAFF_IMPACT', ?, ?, ?)""",
            (
                f"Leave Application Submitted: {sp['full_name']}",
                f"{ltype} leave ({sd.isoformat()} to {ed.isoformat()}, {days_cnt} day(s)) submitted by {actor_user['username']}.",
                actor_user["username"],
            ),
        )
    ef.log_audit(
        conn, user=actor_user, module_code="attendance", action="STAFF_LEAVE_APPLY",
        entity_type="erp_staff_leaves", entity_id=str(lid),
        summary=f"Leave {init_status} for {sp['full_name']} ({ltype}, {sd.isoformat()} to {ed.isoformat()}, {days_cnt}d)",
        reason=reason, ip=ip,
    )
    conn.commit()
    return dict(conn.execute("SELECT * FROM erp_staff_leaves WHERE id=?", (lid,)).fetchone())


def update_or_submit_leave(conn: sqlite3.Connection, leave_id: int, body: dict, actor_user: dict, ip: str = "") -> dict:
    ensure_attendance_schema(conn)
    lid = int(leave_id)
    lv = conn.execute("SELECT * FROM erp_staff_leaves WHERE id=?", (lid,)).fetchone()
    if not lv:
        raise LookupError("Leave application not found.")
    if actor_user.get("role") == "teacher":
        sp = _resolve_actor_staff_row(conn, actor_user)
        if not sp or sp["id"] != lv["staff_id"]:
            raise PermissionError("You can only modify your own leave application.")
    if lv["status"] not in ("DRAFT", "RETURNED", "PENDING"):
        raise ValueError(f"Cannot modify leave application in {lv['status']} status.")
    b = body or {}
    ltype = str(b.get("leave_type", lv["leave_type"]) or "").strip().upper()
    sd = _parse_iso_date(str(b.get("start_date", lv["start_date"]) or ""), "Start date")
    ed = _parse_iso_date(str(b.get("end_date", lv["end_date"]) or ""), "End date")
    if ed < sd:
        raise ValueError("End date cannot be earlier than start date.")
    reason = str(b.get("reason", lv["reason"]) or "").strip()
    if len(reason) < 3:
        raise ValueError("Reason is required.")
    ex_hw = bool(b.get("exclude_holidays_weekends", lv["exclude_holidays_weekends"]))
    days_cnt = float(b["days_count"]) if b.get("days_count") not in (None, "") else (_count_leave_days(conn, sd, ed, exclude_holidays_weekends=ex_hw, session_id=lv["session_id"]) or float((ed - sd).days + 1))
    submit_flag = bool(b.get("submit", True)) and not bool(b.get("as_draft"))
    new_stat = "PENDING" if submit_flag else ("DRAFT" if lv["status"] == "DRAFT" else lv["status"])
    conn.execute(
        """UPDATE erp_staff_leaves
           SET leave_type=?, start_date=?, end_date=?, days_count=?, exclude_holidays_weekends=?,
               reason=?, address_during_leave=?, contact_during_leave=?, reliever_staff_id=?,
               supporting_doc_id=?, remarks=?, status=?, returned_reason=''
           WHERE id=?""",
        (
            ltype, sd.isoformat(), ed.isoformat(), days_cnt, 1 if ex_hw else 0,
            reason,
            str(b.get("address_during_leave", lv["address_during_leave"]) or "").strip(),
            str(b.get("contact_during_leave", lv["contact_during_leave"]) or "").strip(),
            int(b["reliever_staff_id"]) if b.get("reliever_staff_id") else lv["reliever_staff_id"],
            int(b["supporting_doc_id"]) if b.get("supporting_doc_id") else lv["supporting_doc_id"],
            str(b.get("remarks", lv["remarks"]) or "").strip(),
            new_stat, lid,
        ),
    )
    ef.log_audit(conn, user=actor_user, module_code="attendance", action="STAFF_LEAVE_UPDATE", entity_type="erp_staff_leaves", entity_id=str(lid), summary=f"Updated/submitted leave #{lid} -> {new_stat}", ip=ip)
    conn.commit()
    return dict(conn.execute("SELECT * FROM erp_staff_leaves WHERE id=?", (lid,)).fetchone())


def cancel_leave(conn: sqlite3.Connection, leave_id: int, actor_user: dict, ip: str = "") -> dict:
    ensure_attendance_schema(conn)
    lid = int(leave_id)
    lv = conn.execute("SELECT * FROM erp_staff_leaves WHERE id=?", (lid,)).fetchone()
    if not lv:
        raise LookupError("Leave application not found.")
    is_priv = actor_user.get("role") in ("super_admin", "principal")
    if actor_user.get("role") == "teacher":
        sp = _resolve_actor_staff_row(conn, actor_user)
        if not sp or sp["id"] != lv["staff_id"]:
            raise PermissionError("You can only cancel your own leave application.")
    if lv["status"] == "CANCELLED":
        raise ValueError("Leave application is already cancelled.")
    if lv["status"] == "APPROVED" and not is_priv:
        raise PermissionError("Only Principal or Super Admin can cancel an already-approved leave.")

    if lv["status"] == "APPROVED" and lv["session_id"]:
        conn.execute(
            """UPDATE erp_staff_leave_balances
               SET used_days = MAX(0, used_days - ?), updated_at=CURRENT_TIMESTAMP
               WHERE session_id=? AND staff_id=? AND UPPER(leave_code)=UPPER(?)""",
            (float(lv["days_count"] or 0), lv["session_id"], lv["staff_id"], lv["leave_type"]),
        )

    conn.execute("UPDATE erp_staff_leaves SET status='CANCELLED', review_note=COALESCE(NULLIF(review_note,''),'Cancelled'), reviewed_at=CURRENT_TIMESTAMP WHERE id=?", (lid,))
    ef.log_audit(conn, user=actor_user, module_code="attendance", action="STAFF_LEAVE_CANCEL", entity_type="erp_staff_leaves", entity_id=str(lid), summary=f"Cancelled leave #{lid} (was {lv['status']})", ip=ip)
    conn.commit()
    return dict(conn.execute("SELECT * FROM erp_staff_leaves WHERE id=?", (lid,)).fetchone())


def _leave_substitute_slots(conn: sqlite3.Connection, teacher_id: int, start_d: datetime.date, end_d: datetime.date) -> list:
    slots = []
    for d in _date_range_weekdays(start_d, end_d):
        ds = d.isoformat()
        wd = d.weekday()
        tt_rows = conn.execute(
            """SELECT tt.section_id, tt.period, a.subject_id, sub.name AS subject_name,
                      c.name || ' - ' || s.name AS section_label,
                      (SELECT sub2.id FROM erp_timetable_substitutions sub2
                       WHERE sub2.sub_date=? AND sub2.section_id=tt.section_id AND sub2.period=tt.period
                         AND sub2.original_teacher_id=tt.teacher_id AND sub2.status='APPROVED'
                       LIMIT 1) AS substitution_id
               FROM timetable tt
               JOIN sections s ON s.id = tt.section_id
               JOIN classes c ON c.id = s.class_id
               JOIN assignments a ON a.id = tt.assignment_id
               JOIN subjects sub ON sub.id = a.subject_id
               WHERE tt.teacher_id = ? AND tt.day = ?
               ORDER BY tt.period""",
            (ds, teacher_id, wd),
        ).fetchall()
        for r in tt_rows:
            slots.append({
                "date": ds,
                "day_index": wd,
                "day_name": scheduler.DAY_NAMES[wd],
                "period": r["period"],
                "section_id": r["section_id"],
                "section_label": r["section_label"],
                "subject_id": r["subject_id"],
                "subject_name": r["subject_name"],
                "covered": bool(r["substitution_id"]),
                "substitution_id": r["substitution_id"],
            })
    return slots


def _date_range_weekdays(start_d: datetime.date, end_d: datetime.date) -> list[datetime.date]:
    days = []
    cur = start_d
    while cur <= end_d:
        if cur.weekday() != 6:
            days.append(cur)
        cur += datetime.timedelta(days=1)
    return days


def review_leave(conn: sqlite3.Connection, leave_id: int, body: dict, actor_user: dict, ip: str = "") -> dict:
    ensure_attendance_schema(conn)
    lid = int(leave_id)
    lv = conn.execute("SELECT * FROM erp_staff_leaves WHERE id=?", (lid,)).fetchone()
    if not lv:
        raise LookupError("Leave application not found.")
    if lv["status"] not in ("PENDING", "SUBMITTED"):
        raise ValueError(f"Leave application is already {lv['status']}.")

    # Block self-approval by any logged-in user mapped to the applicant staff record
    actor_sp = _resolve_actor_staff_row(conn, actor_user)
    if actor_sp and int(actor_sp["id"]) == int(lv["staff_id"]):
        raise PermissionError("Self-approval is not permitted: you cannot approve or reject your own leave application.")

    b = body or {}
    decision = str(b.get("decision") or "").strip().upper()
    if decision not in ("APPROVED", "REJECTED", "RETURNED"):
        raise ValueError("Decision must be 'APPROVED', 'REJECTED', or 'RETURNED'.")
    note = str(b.get("review_note") or b.get("remarks") or "").strip()
    if decision in ("REJECTED", "RETURNED") and len(note) < 3:
        note = note or f"{decision.title()} by {actor_user.get('username', 'authority')}"
    sp = conn.execute("SELECT * FROM erp_staff_profiles WHERE id=?", (lv["staff_id"],)).fetchone()

    sub_slots = []
    if decision == "APPROVED":
        sd = _parse_iso_date(lv["start_date"])
        ed = _parse_iso_date(lv["end_date"])
        for d in _date_range_weekdays(sd, ed):
            conn.execute(
                """INSERT INTO erp_staff_attendance (staff_id, att_date, status, remarks, marked_by, updated_by)
                   VALUES (?,?, 'ON_LEAVE', ?, ?, ?)
                   ON CONFLICT(staff_id, att_date)
                   DO UPDATE SET status='ON_LEAVE', remarks=excluded.remarks, updated_by=excluded.updated_by, updated_at=CURRENT_TIMESTAMP""",
                (lv["staff_id"], d.isoformat(), f"Approved {lv['leave_type']} leave", actor_user["username"], actor_user["username"]),
            )
        if sp and sp["teacher_id"]:
            sub_slots = _leave_substitute_slots(conn, sp["teacher_id"], sd, ed)
            if sub_slots:
                conn.execute(
                    """INSERT INTO erp_timetable_notifications (target_role, target_teacher_id, category, title, message, created_by)
                       VALUES ('academic', NULL, 'STAFF_IMPACT', ?, ?, ?)""",
                    (
                        f"Substitute Required: {sp['full_name']} ({lv['start_date']} to {lv['end_date']})",
                        f"{sp['full_name']} is on approved {lv['leave_type']} leave. {len(sub_slots)} scheduled period(s) require substitute coverage.",
                        actor_user["username"],
                    ),
                )
        # Adjust session leave balance ONLY on confirmed approval
        sess_id = lv["session_id"] or (admin_modules.get_active_session(conn) or {}).get("id")
        if sess_id:
            conn.execute(
                """INSERT INTO erp_staff_leave_balances (session_id, staff_id, leave_code, allocated_days, used_days, carried_forward)
                   VALUES (?, ?, ?, 0, ?, 0)
                   ON CONFLICT(session_id, staff_id, leave_code) DO UPDATE SET
                       used_days = used_days + excluded.used_days,
                       updated_at = CURRENT_TIMESTAMP""",
                (sess_id, lv["staff_id"], str(lv["leave_type"]).upper(), float(lv["days_count"] or 1)),
            )

    if sp:
        conn.execute(
            """INSERT INTO erp_timetable_notifications (target_role, target_teacher_id, category, title, message, created_by)
               VALUES (?, ?, 'STAFF_IMPACT', ?, ?, ?)""",
            (
                "teacher" if sp["teacher_id"] else "office",
                sp["teacher_id"],
                f"Leave {decision}: {lv['leave_type']} ({lv['start_date']} to {lv['end_date']})",
                f"Your {lv['leave_type']} leave application (#{lid}) was {decision}. {note}".strip(),
                actor_user["username"],
            ),
        )

    conn.execute(
        """UPDATE erp_staff_leaves
           SET status=?, reviewed_by=?, review_note=?, returned_reason=?, substitute_alert_count=?, reviewed_at=CURRENT_TIMESTAMP
           WHERE id=?""",
        (decision, actor_user["username"], note, note if decision == "RETURNED" else "", len(sub_slots), lid),
    )

    ef.log_audit(
        conn, user=actor_user, module_code="attendance", action="STAFF_LEAVE_REVIEW",
        entity_type="erp_staff_leaves", entity_id=str(lid),
        summary=f"{decision} leave #{lid} for {sp['full_name'] if sp else lv['staff_id']} ({len(sub_slots)} substitute slot(s))",
        reason=note, ip=ip,
    )
    conn.commit()
    updated = dict(conn.execute("SELECT * FROM erp_staff_leaves WHERE id=?", (lid,)).fetchone())
    return {"leave": updated, "substitute_slots": sub_slots}


def get_substitute_alerts(conn: sqlite3.Connection, *, target_date: str | None = None) -> dict:
    ensure_attendance_schema(conn)
    base_d = _parse_iso_date(target_date, "Target date") if target_date else datetime.date.today()
    ds = base_d.isoformat()
    if base_d.weekday() == 6:
        return {"date": ds, "items": [], "uncovered_count": 0}

    wd = base_d.weekday()
    # Find all teachers with APPROVED leave covering ds OR marked ABSENT/ON_LEAVE on ds
    absent_staff = conn.execute(
        """SELECT DISTINCT sp.id AS staff_id, sp.full_name, sp.employee_code, sp.teacher_id,
                  COALESCE(sa.status, 'ON_LEAVE') AS absence_source
           FROM erp_staff_profiles sp
           LEFT JOIN erp_staff_leaves l ON l.staff_id = sp.id AND l.status = 'APPROVED' AND ? BETWEEN l.start_date AND l.end_date
           LEFT JOIN erp_staff_attendance sa ON sa.staff_id = sp.id AND sa.att_date = ?
           WHERE sp.teacher_id IS NOT NULL
             AND (l.id IS NOT NULL OR sa.status IN ('ABSENT', 'ON_LEAVE'))""",
        (ds, ds),
    ).fetchall()

    alerts = []
    for st in absent_staff:
        tt_rows = conn.execute(
            """SELECT tt.section_id, tt.period, a.subject_id, sub.name AS subject_name,
                      c.name || ' - ' || s.name AS section_label,
                      sub2.id AS substitution_id, t2.name AS substitute_teacher_name
               FROM timetable tt
               JOIN sections s ON s.id = tt.section_id
               JOIN classes c ON c.id = s.class_id
               JOIN assignments a ON a.id = tt.assignment_id
               JOIN subjects sub ON sub.id = a.subject_id
               LEFT JOIN erp_timetable_substitutions sub2
                      ON sub2.sub_date = ? AND sub2.section_id = tt.section_id
                     AND sub2.period = tt.period AND sub2.original_teacher_id = tt.teacher_id
                     AND sub2.status = 'APPROVED'
               LEFT JOIN teachers t2 ON t2.id = sub2.substitute_teacher_id
               WHERE tt.teacher_id = ? AND tt.day = ?
               ORDER BY tt.period""",
            (ds, st["teacher_id"], wd),
        ).fetchall()
        for r in tt_rows:
            alerts.append({
                "date": ds,
                "day_index": wd,
                "staff_id": st["staff_id"],
                "teacher_id": st["teacher_id"],
                "teacher_name": st["full_name"],
                "employee_code": st["employee_code"],
                "absence_source": st["absence_source"],
                "section_id": r["section_id"],
                "section_label": r["section_label"],
                "period": r["period"],
                "subject_id": r["subject_id"],
                "subject_name": r["subject_name"],
                "covered": bool(r["substitution_id"]),
                "substitute_teacher_name": r["substitute_teacher_name"] or "",
            })

    uncovered = sum(1 for a in alerts if not a["covered"])
    return {"date": ds, "items": alerts, "total": len(alerts), "uncovered_count": uncovered}
