"""Modules G & H: Syllabus, Homework, Examinations, Bulk Marks Upload (ERP-007), Audited Corrections (ERP-008) & Reports (ERP-010)."""

import datetime
import json
import os
import re
import sqlite3

import admin_modules
from xlsx_writer import Workbook
from . import attendance as att
from . import foundation as ef

DEFAULT_GRADING_SCALE = [
    {"min_pct": 90, "grade": "A1"},
    {"min_pct": 80, "grade": "A2"},
    {"min_pct": 70, "grade": "B1"},
    {"min_pct": 60, "grade": "B2"},
    {"min_pct": 50, "grade": "C1"},
    {"min_pct": 40, "grade": "C2"},
    {"min_pct": 30, "grade": "D"},
    {"min_pct": 0, "grade": "F"},
]


def ensure_academics_schema(conn: sqlite3.Connection) -> None:
    """Apply idempotent migration 007_erp_academics_exams without altering existing Class IX tables."""
    att.ensure_attendance_schema(conn)
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS erp_syllabus_plans (
            id INTEGER PRIMARY KEY,
            session_id INTEGER NOT NULL REFERENCES academic_sessions(id) ON DELETE CASCADE,
            section_id INTEGER NOT NULL REFERENCES sections(id) ON DELETE CASCADE,
            subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
            teacher_id INTEGER REFERENCES teachers(id) ON DELETE SET NULL,
            unit_no INTEGER NOT NULL DEFAULT 1,
            unit_title TEXT NOT NULL,
            planned_periods INTEGER NOT NULL DEFAULT 6 CHECK (planned_periods BETWEEN 1 AND 120),
            completed_periods INTEGER NOT NULL DEFAULT 0 CHECK (completed_periods >= 0),
            planned_date TEXT DEFAULT '',
            completed_date TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING','IN_PROGRESS','COMPLETED','REVISION')),
            remarks TEXT DEFAULT '',
            updated_by TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(session_id, section_id, subject_id, unit_no)
        );

        CREATE TABLE IF NOT EXISTS erp_homework_items (
            id INTEGER PRIMARY KEY,
            session_id INTEGER NOT NULL REFERENCES academic_sessions(id) ON DELETE CASCADE,
            section_id INTEGER NOT NULL REFERENCES sections(id) ON DELETE CASCADE,
            subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
            teacher_id INTEGER REFERENCES teachers(id) ON DELETE SET NULL,
            item_type TEXT NOT NULL DEFAULT 'HOMEWORK' CHECK (item_type IN ('HOMEWORK','ASSIGNMENT','PROJECT','PRACTICAL')),
            title TEXT NOT NULL,
            instructions TEXT DEFAULT '',
            assigned_date TEXT NOT NULL,
            due_date TEXT DEFAULT '',
            max_marks REAL NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','CLOSED')),
            created_by TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS erp_exams (
            id INTEGER PRIMARY KEY,
            session_id INTEGER NOT NULL REFERENCES academic_sessions(id) ON DELETE CASCADE,
            exam_name TEXT NOT NULL,
            exam_type TEXT NOT NULL DEFAULT 'UNIT_TEST' CHECK (exam_type IN ('UNIT_TEST','HALF_YEARLY','ANNUAL','PRE_BOARD','PRACTICAL','INTERNAL')),
            start_date TEXT DEFAULT '',
            end_date TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('DRAFT','ACTIVE','LOCKED','PUBLISHED')),
            grading_scale_json TEXT NOT NULL DEFAULT '[]',
            created_by TEXT DEFAULT '',
            published_by TEXT DEFAULT '',
            published_at TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(session_id, exam_name)
        );

        CREATE TABLE IF NOT EXISTS erp_exam_subjects (
            id INTEGER PRIMARY KEY,
            exam_id INTEGER NOT NULL REFERENCES erp_exams(id) ON DELETE CASCADE,
            section_id INTEGER NOT NULL REFERENCES sections(id) ON DELETE CASCADE,
            subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
            exam_date TEXT DEFAULT '',
            max_theory REAL NOT NULL DEFAULT 80,
            max_practical REAL NOT NULL DEFAULT 0,
            max_internal REAL NOT NULL DEFAULT 20,
            max_total REAL NOT NULL DEFAULT 100,
            pass_marks REAL NOT NULL DEFAULT 30,
            UNIQUE(exam_id, section_id, subject_id)
        );

        CREATE TABLE IF NOT EXISTS erp_exam_marks (
            id INTEGER PRIMARY KEY,
            exam_id INTEGER NOT NULL REFERENCES erp_exams(id) ON DELETE CASCADE,
            exam_subject_id INTEGER NOT NULL REFERENCES erp_exam_subjects(id) ON DELETE CASCADE,
            enrolment_id INTEGER NOT NULL REFERENCES erp_student_enrolments(id) ON DELETE CASCADE,
            student_id INTEGER NOT NULL REFERENCES erp_student_profiles(id) ON DELETE CASCADE,
            theory_marks REAL NOT NULL DEFAULT 0,
            practical_marks REAL NOT NULL DEFAULT 0,
            internal_marks REAL NOT NULL DEFAULT 0,
            total_marks REAL NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'PRESENT' CHECK (status IN ('PRESENT','ABSENT','EXEMPTED')),
            grade TEXT DEFAULT '',
            passed INTEGER NOT NULL DEFAULT 0,
            remarks TEXT DEFAULT '',
            entered_by TEXT DEFAULT '',
            updated_by TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(exam_subject_id, enrolment_id)
        );

        CREATE INDEX IF NOT EXISTS idx_erp_marks_exam_enrol ON erp_exam_marks(exam_id, enrolment_id);

        CREATE TABLE IF NOT EXISTS erp_marks_audit_history (
            id INTEGER PRIMARY KEY,
            mark_id INTEGER NOT NULL REFERENCES erp_exam_marks(id) ON DELETE CASCADE,
            exam_id INTEGER NOT NULL REFERENCES erp_exams(id) ON DELETE CASCADE,
            exam_subject_id INTEGER NOT NULL REFERENCES erp_exam_subjects(id) ON DELETE CASCADE,
            enrolment_id INTEGER NOT NULL REFERENCES erp_student_enrolments(id) ON DELETE CASCADE,
            old_theory REAL,
            old_practical REAL,
            old_internal REAL,
            old_total REAL,
            old_status TEXT,
            new_theory REAL,
            new_practical REAL,
            new_internal REAL,
            new_total REAL,
            new_status TEXT,
            reason TEXT NOT NULL,
            edited_by TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
    """)
    conn.execute(
        "INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)",
        ("007_erp_academics_exams",),
    )

    if not conn.execute("SELECT 1 FROM schema_migrations WHERE version='020_exam_logistics_and_verify'").fetchone():
        es_cols = {r[1] for r in conn.execute("PRAGMA table_info(erp_exam_subjects)").fetchall()}
        for col, cdef in (
            ("start_time", "TEXT DEFAULT '09:30'"),
            ("end_time", "TEXT DEFAULT '12:30'"),
            ("room_no", "TEXT DEFAULT ''"),
            ("verified_by", "TEXT DEFAULT ''"),
            ("verified_at", "TEXT DEFAULT ''"),
        ):
            if col not in es_cols:
                conn.execute(f"ALTER TABLE erp_exam_subjects ADD COLUMN {col} {cdef}")

        conn.executescript("""
            CREATE TABLE IF NOT EXISTS erp_exam_seating (
                id INTEGER PRIMARY KEY,
                exam_id INTEGER NOT NULL REFERENCES erp_exams(id) ON DELETE CASCADE,
                exam_subject_id INTEGER REFERENCES erp_exam_subjects(id) ON DELETE CASCADE,
                enrolment_id INTEGER NOT NULL REFERENCES erp_student_enrolments(id) ON DELETE CASCADE,
                room_no TEXT NOT NULL,
                seat_no TEXT NOT NULL,
                assigned_by TEXT DEFAULT '',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(exam_id, room_no, seat_no)
            );

            CREATE TABLE IF NOT EXISTS erp_exam_duties (
                id INTEGER PRIMARY KEY,
                exam_id INTEGER NOT NULL REFERENCES erp_exams(id) ON DELETE CASCADE,
                duty_date TEXT NOT NULL,
                start_time TEXT NOT NULL DEFAULT '09:30',
                end_time TEXT NOT NULL DEFAULT '12:30',
                room_no TEXT NOT NULL,
                teacher_id INTEGER NOT NULL REFERENCES teachers(id) ON DELETE CASCADE,
                role_type TEXT NOT NULL DEFAULT 'INVIGILATOR' CHECK (role_type IN ('INVIGILATOR','SUPERVISOR','RELIEF')),
                remarks TEXT DEFAULT '',
                assigned_by TEXT DEFAULT '',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(exam_id, duty_date, start_time, teacher_id)
            );
        """)
        conn.execute(
            "INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)",
            ("020_exam_logistics_and_verify",),
        )
    conn.commit()


def _check_teacher_subject_scope(conn: sqlite3.Connection, user: dict | None, section_id: int, subject_id: int) -> None:
    if not user or user.get("role") != "teacher":
        return
    tid = user.get("teacher_id")
    if not tid:
        raise PermissionError("Teacher account is not linked to a teacher record.")
    ok = conn.execute(
        "SELECT 1 FROM assignments WHERE teacher_id=? AND section_id=? AND subject_id=? LIMIT 1",
        (tid, int(section_id), int(subject_id)),
    ).fetchone()
    if not ok:
        raise PermissionError("Access denied: you are not assigned to teach this subject in this section.")


def _teacher_assigned_section_ids(conn: sqlite3.Connection, user: dict | None) -> set[int]:
    if not user or user.get("role") != "teacher":
        return set()
    tid = int(user.get("teacher_id") or -1)
    rows_a = conn.execute("SELECT DISTINCT section_id FROM assignments WHERE teacher_id=?", (tid,)).fetchall()
    rows_c = conn.execute("SELECT DISTINCT id FROM sections WHERE class_teacher_id=?", (tid,)).fetchall()
    return {int(r[0]) for r in rows_a} | {int(r[0]) for r in rows_c}


def get_academics_meta(conn: sqlite3.Connection, user: dict) -> dict:
    ensure_academics_schema(conn)
    base = att.get_accessible_sections(conn, user)
    if user.get("role") == "teacher":
        tid = user.get("teacher_id") or -1
        subs = [
            dict(r)
            for r in conn.execute(
                """SELECT DISTINCT sub.id, sub.name, sub.code, sub.subject_type
                   FROM assignments a JOIN subjects sub ON sub.id = a.subject_id
                   WHERE a.teacher_id = ?
                   ORDER BY sub.name""",
                (tid,),
            ).fetchall()
        ]
        asgs = [
            dict(r)
            for r in conn.execute(
                """SELECT a.section_id, a.subject_id, c.name || ' - ' || s.name AS section_label, sub.name AS subject_name
                   FROM assignments a
                   JOIN sections s ON s.id = a.section_id
                   JOIN classes c ON c.id = s.class_id
                   JOIN subjects sub ON sub.id = a.subject_id
                   WHERE a.teacher_id = ?""",
                (tid,),
            ).fetchall()
        ]
    else:
        subs = [dict(r) for r in conn.execute("SELECT id, name, code, subject_type FROM subjects ORDER BY name").fetchall()]
        asgs = []
    return {**base, "subjects": subs, "assignments": asgs}


# --------------------------------------------------------------------------- Module G: Syllabus & Homework
def list_syllabus(conn: sqlite3.Connection, *, session_id=None, section_id=None, subject_id=None, user: dict | None = None) -> list:
    ensure_academics_schema(conn)
    if not session_id:
        act = admin_modules.get_active_session(conn)
        session_id = act["id"] if act else None
    where = ["sp.session_id = ?"]
    args = [int(session_id)]
    if section_id:
        where.append("sp.section_id = ?")
        args.append(int(section_id))
    if subject_id:
        where.append("sp.subject_id = ?")
        args.append(int(subject_id))
    if user and user.get("role") == "teacher":
        tid = user.get("teacher_id") or -1
        where.append("EXISTS (SELECT 1 FROM assignments a WHERE a.teacher_id=? AND a.section_id=sp.section_id AND a.subject_id=sp.subject_id)")
        args.append(tid)

    return [
        dict(r)
        for r in conn.execute(
            f"""SELECT sp.*, c.name || ' - ' || s.name AS section_label,
                       sub.name AS subject_name, sub.code AS subject_code,
                       COALESCE(t.name, '') AS teacher_name
                FROM erp_syllabus_plans sp
                JOIN sections s ON s.id = sp.section_id
                JOIN classes c ON c.id = s.class_id
                JOIN subjects sub ON sub.id = sp.subject_id
                LEFT JOIN teachers t ON t.id = sp.teacher_id
                WHERE {' AND '.join(where)}
                ORDER BY c.id, s.name, sub.name, sp.unit_no""",
            args,
        ).fetchall()
    ]


def save_syllabus_unit(conn: sqlite3.Connection, body: dict, actor_user: dict, ip: str = "") -> dict:
    ensure_academics_schema(conn)
    b = body or {}
    section_id = int(b.get("section_id") or 0)
    subject_id = int(b.get("subject_id") or 0)
    unit_no = int(b.get("unit_no") or 1)
    unit_title = str(b.get("unit_title") or "").strip()
    planned = int(b.get("planned_periods") or 6)
    completed = int(b.get("completed_periods") or 0)
    status = str(b.get("status") or "PENDING").strip().upper()

    if not section_id or not subject_id:
        raise ValueError("Section and subject are required.")
    if not unit_title or len(unit_title) > 160:
        raise ValueError("Unit title is required (max 160 characters).")
    if not 1 <= planned <= 120:
        raise ValueError("Planned periods must be between 1 and 120.")
    if completed < 0:
        raise ValueError("Completed periods cannot be negative.")
    if status not in ("PENDING", "IN_PROGRESS", "COMPLETED", "REVISION"):
        raise ValueError("Invalid syllabus status.")

    _check_teacher_subject_scope(conn, actor_user, section_id, subject_id)

    session_id = b.get("session_id")
    if not session_id:
        act = admin_modules.get_active_session(conn)
        session_id = act["id"] if act else None
    else:
        session_id = int(session_id)

    asg = conn.execute(
        "SELECT teacher_id FROM assignments WHERE section_id=? AND subject_id=?",
        (section_id, subject_id),
    ).fetchone()
    teacher_id = int(b["teacher_id"]) if b.get("teacher_id") else (asg["teacher_id"] if asg else actor_user.get("teacher_id"))

    conn.execute(
        """INSERT INTO erp_syllabus_plans (
               session_id, section_id, subject_id, teacher_id, unit_no, unit_title,
               planned_periods, completed_periods, planned_date, completed_date, status, remarks, updated_by
           ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(session_id, section_id, subject_id, unit_no)
           DO UPDATE SET
               unit_title=excluded.unit_title,
               planned_periods=excluded.planned_periods,
               completed_periods=excluded.completed_periods,
               planned_date=excluded.planned_date,
               completed_date=excluded.completed_date,
               status=excluded.status,
               remarks=excluded.remarks,
               updated_by=excluded.updated_by,
               updated_at=CURRENT_TIMESTAMP""",
        (
            session_id, section_id, subject_id, teacher_id, unit_no, unit_title,
            planned, completed, str(b.get("planned_date") or "").strip(),
            str(b.get("completed_date") or "").strip(), status,
            str(b.get("remarks") or "").strip(), actor_user["username"],
        ),
    )
    row = dict(
        conn.execute(
            "SELECT * FROM erp_syllabus_plans WHERE session_id=? AND section_id=? AND subject_id=? AND unit_no=?",
            (session_id, section_id, subject_id, unit_no),
        ).fetchone()
    )
    ef.log_audit(
        conn, user=actor_user, module_code="academics", action="SYLLABUS_SAVE",
        entity_type="erp_syllabus_plans", entity_id=str(row["id"]),
        summary=f"Saved syllabus unit {unit_no} ({unit_title}) [{status}]", ip=ip,
    )
    return row


def get_academic_progress_report(conn: sqlite3.Connection, *, session_id=None) -> dict:
    ensure_academics_schema(conn)
    if not session_id:
        act = admin_modules.get_active_session(conn)
        session_id = act["id"] if act else None
    else:
        session_id = int(session_id)

    by_subject = [
        dict(r)
        for r in conn.execute(
            """SELECT c.name || ' - ' || s.name AS section_label, sub.name AS subject_name,
                      COUNT(*) AS total_units,
                      SUM(CASE WHEN sp.status IN ('COMPLETED','REVISION') THEN 1 ELSE 0 END) AS completed_units,
                      SUM(sp.planned_periods) AS planned_periods,
                      SUM(sp.completed_periods) AS completed_periods
               FROM erp_syllabus_plans sp
               JOIN sections s ON s.id = sp.section_id
               JOIN classes c ON c.id = s.class_id
               JOIN subjects sub ON sub.id = sp.subject_id
               WHERE sp.session_id = ?
               GROUP BY sp.section_id, sp.subject_id
               ORDER BY c.id, s.name, sub.name""",
            (session_id,),
        ).fetchall()
    ]
    for r in by_subject:
        r["completion_pct"] = round(100.0 * (r["completed_units"] or 0) / max(1, r["total_units"]), 1)

    by_teacher = [
        dict(r)
        for r in conn.execute(
            """SELECT COALESCE(t.name, 'Unassigned') AS teacher_name,
                      COUNT(*) AS total_units,
                      SUM(CASE WHEN sp.status IN ('COMPLETED','REVISION') THEN 1 ELSE 0 END) AS completed_units,
                      SUM(CASE WHEN sp.status IN ('PENDING','IN_PROGRESS') THEN 1 ELSE 0 END) AS pending_units
               FROM erp_syllabus_plans sp
               LEFT JOIN teachers t ON t.id = sp.teacher_id
               WHERE sp.session_id = ?
               GROUP BY sp.teacher_id
               ORDER BY teacher_name""",
            (session_id,),
        ).fetchall()
    ]
    for r in by_teacher:
        r["completion_pct"] = round(100.0 * (r["completed_units"] or 0) / max(1, r["total_units"]), 1)

    return {"session_id": session_id, "by_subject": by_subject, "by_teacher": by_teacher}


def list_homework(conn: sqlite3.Connection, *, session_id=None, section_id=None, subject_id=None, user: dict | None = None) -> list:
    ensure_academics_schema(conn)
    if not session_id:
        act = admin_modules.get_active_session(conn)
        session_id = act["id"] if act else None
    where = ["h.session_id = ?"]
    args = [int(session_id)]
    if section_id:
        where.append("h.section_id = ?")
        args.append(int(section_id))
    if subject_id:
        where.append("h.subject_id = ?")
        args.append(int(subject_id))
    if user and user.get("role") == "teacher":
        tid = user.get("teacher_id") or -1
        where.append("EXISTS (SELECT 1 FROM assignments a WHERE a.teacher_id=? AND a.section_id=h.section_id AND a.subject_id=h.subject_id)")
        args.append(tid)

    return [
        dict(r)
        for r in conn.execute(
            f"""SELECT h.*, c.name || ' - ' || s.name AS section_label,
                       sub.name AS subject_name, COALESCE(t.name, '') AS teacher_name
                FROM erp_homework_items h
                JOIN sections s ON s.id = h.section_id
                JOIN classes c ON c.id = s.class_id
                JOIN subjects sub ON sub.id = h.subject_id
                LEFT JOIN teachers t ON t.id = h.teacher_id
                WHERE {' AND '.join(where)}
                ORDER BY h.assigned_date DESC, h.id DESC LIMIT 100""",
            args,
        ).fetchall()
    ]


def create_homework(conn: sqlite3.Connection, body: dict, actor_user: dict, ip: str = "") -> dict:
    ensure_academics_schema(conn)
    b = body or {}
    section_id = int(b.get("section_id") or 0)
    subject_id = int(b.get("subject_id") or 0)
    itype = str(b.get("item_type") or "HOMEWORK").strip().upper()
    title = str(b.get("title") or "").strip()
    adate = str(b.get("assigned_date") or datetime.date.today().isoformat()).strip()
    ddate = str(b.get("due_date") or "").strip()
    max_m = float(b.get("max_marks") or 0)

    if not section_id or not subject_id:
        raise ValueError("Section and subject are required.")
    if itype not in ("HOMEWORK", "ASSIGNMENT", "PROJECT", "PRACTICAL"):
        raise ValueError("Invalid homework item type.")
    if not title or len(title) > 160:
        raise ValueError("Title is required (max 160 characters).")
    _check_teacher_subject_scope(conn, actor_user, section_id, subject_id)

    session_id = b.get("session_id")
    if not session_id:
        act = admin_modules.get_active_session(conn)
        session_id = act["id"] if act else None
    else:
        session_id = int(session_id)

    asg = conn.execute("SELECT teacher_id FROM assignments WHERE section_id=? AND subject_id=?", (section_id, subject_id)).fetchone()
    tid = asg["teacher_id"] if asg else actor_user.get("teacher_id")
    cur = conn.execute(
        """INSERT INTO erp_homework_items (
               session_id, section_id, subject_id, teacher_id, item_type,
               title, instructions, assigned_date, due_date, max_marks, status, created_by
           ) VALUES (?,?,?,?,?,?,?,?,?,?,'ACTIVE',?)""",
        (session_id, section_id, subject_id, tid, itype, title, str(b.get("instructions") or "").strip(), adate, ddate, max_m, actor_user["username"]),
    )
    row = dict(conn.execute("SELECT * FROM erp_homework_items WHERE id=?", (cur.lastrowid,)).fetchone())
    ef.log_audit(
        conn, user=actor_user, module_code="academics", action="HOMEWORK_CREATE",
        entity_type="erp_homework_items", entity_id=str(row["id"]),
        summary=f"Posted {itype}: {title}", ip=ip,
    )
    return row


# --------------------------------------------------------------------------- Module H: Exams & Results
def list_exams(conn: sqlite3.Connection, *, session_id=None) -> list:
    ensure_academics_schema(conn)
    if not session_id:
        act = admin_modules.get_active_session(conn)
        session_id = act["id"] if act else None
    exams = [
        dict(r)
        for r in conn.execute(
            """SELECT ex.*, acs.session_name
               FROM erp_exams ex
               JOIN academic_sessions acs ON acs.id = ex.session_id
               WHERE (? IS NULL OR ex.session_id = ?)
               ORDER BY ex.id DESC""",
            (session_id, session_id),
        ).fetchall()
    ]
    for ex in exams:
        ex["subjects"] = [
            dict(sr)
            for sr in conn.execute(
                """SELECT es.*, c.name || ' - ' || s.name AS section_label,
                          sub.name AS subject_name, sub.code AS subject_code
                   FROM erp_exam_subjects es
                   JOIN sections s ON s.id = es.section_id
                   JOIN classes c ON c.id = s.class_id
                   JOIN subjects sub ON sub.id = es.subject_id
                   WHERE es.exam_id = ?
                   ORDER BY c.id, s.name, sub.name""",
                (ex["id"],),
            ).fetchall()
        ]
    return exams


def create_exam(conn: sqlite3.Connection, body: dict, actor_user: dict, ip: str = "") -> dict:
    ensure_academics_schema(conn)
    b = body or {}
    name = str(b.get("exam_name") or "").strip()
    etype = str(b.get("exam_type") or "UNIT_TEST").strip().upper()
    if not name or len(name) > 120:
        raise ValueError("Exam name is required (max 120 characters).")
    if etype not in ("UNIT_TEST", "HALF_YEARLY", "ANNUAL", "PRE_BOARD", "PRACTICAL", "INTERNAL"):
        raise ValueError("Invalid exam type.")

    session_id = b.get("session_id")
    if not session_id:
        act = admin_modules.get_active_session(conn)
        session_id = act["id"] if act else None
    else:
        session_id = int(session_id)

    scale = b.get("grading_scale") or DEFAULT_GRADING_SCALE
    cur = conn.execute(
        """INSERT INTO erp_exams (session_id, exam_name, exam_type, start_date, end_date, status, grading_scale_json, created_by)
           VALUES (?,?,?,?,?,'ACTIVE',?,?)""",
        (session_id, name, etype, str(b.get("start_date") or "").strip(), str(b.get("end_date") or "").strip(), json.dumps(scale), actor_user["username"]),
    )
    row = dict(conn.execute("SELECT * FROM erp_exams WHERE id=?", (cur.lastrowid,)).fetchone())
    ef.log_audit(
        conn, user=actor_user, module_code="exams", action="EXAM_CREATE",
        entity_type="erp_exams", entity_id=str(row["id"]),
        summary=f"Created exam '{name}' ({etype})", ip=ip,
    )
    return row


def configure_exam_subject(conn: sqlite3.Connection, exam_id: int, body: dict, actor_user: dict, ip: str = "") -> dict:
    ensure_academics_schema(conn)
    eid = int(exam_id)
    ex = conn.execute("SELECT * FROM erp_exams WHERE id=?", (eid,)).fetchone()
    if not ex:
        raise LookupError("Exam not found.")
    b = body or {}
    section_id = int(b.get("section_id") or 0)
    subject_id = int(b.get("subject_id") or 0)
    if not section_id or not subject_id:
        raise ValueError("Section and subject are required.")

    max_th = float(b.get("max_theory") if b.get("max_theory") is not None else 80)
    max_pr = float(b.get("max_practical") if b.get("max_practical") is not None else 0)
    max_in = float(b.get("max_internal") if b.get("max_internal") is not None else 20)
    max_tot = round(max_th + max_pr + max_in, 2)
    pass_m = float(b.get("pass_marks") if b.get("pass_marks") is not None else 30)
    if max_th < 0 or max_pr < 0 or max_in < 0 or max_tot <= 0:
        raise ValueError("Maximum marks must be positive.")
    if pass_m < 0 or pass_m > max_tot:
        raise ValueError("Pass marks must be between 0 and max total marks.")

    conn.execute(
        """INSERT INTO erp_exam_subjects (exam_id, section_id, subject_id, exam_date, max_theory, max_practical, max_internal, max_total, pass_marks)
           VALUES (?,?,?,?,?,?,?,?,?)
           ON CONFLICT(exam_id, section_id, subject_id)
           DO UPDATE SET exam_date=excluded.exam_date, max_theory=excluded.max_theory,
                         max_practical=excluded.max_practical, max_internal=excluded.max_internal,
                         max_total=excluded.max_total, pass_marks=excluded.pass_marks""",
        (eid, section_id, subject_id, str(b.get("exam_date") or "").strip(), max_th, max_pr, max_in, max_tot, pass_m),
    )
    row = dict(
        conn.execute(
            """SELECT es.*, c.name || ' - ' || s.name AS section_label, sub.name AS subject_name
               FROM erp_exam_subjects es
               JOIN sections s ON s.id = es.section_id
               JOIN classes c ON c.id = s.class_id
               JOIN subjects sub ON sub.id = es.subject_id
               WHERE es.exam_id=? AND es.section_id=? AND es.subject_id=?""",
            (eid, section_id, subject_id),
        ).fetchone()
    )
    ef.log_audit(
        conn, user=actor_user, module_code="exams", action="EXAM_SUBJECT_CONFIG",
        entity_type="erp_exam_subjects", entity_id=str(row["id"]),
        summary=f"Configured {row['subject_name']} ({row['section_label']}) max={max_tot}, pass={pass_m}", ip=ip,
    )
    return row


def transition_exam_status(conn: sqlite3.Connection, exam_id: int, status: str, actor_user: dict, ip: str = "") -> dict:
    ensure_academics_schema(conn)
    eid = int(exam_id)
    ex = conn.execute("SELECT * FROM erp_exams WHERE id=?", (eid,)).fetchone()
    if not ex:
        raise LookupError("Exam not found.")
    st = (status or "").strip().upper()
    if st not in ("DRAFT", "ACTIVE", "LOCKED", "PUBLISHED"):
        raise ValueError("Status must be DRAFT, ACTIVE, LOCKED, or PUBLISHED.")
    if st == "PUBLISHED":
        conn.execute(
            "UPDATE erp_exams SET status='PUBLISHED', published_by=?, published_at=CURRENT_TIMESTAMP WHERE id=?",
            (actor_user["username"], eid),
        )
    else:
        conn.execute("UPDATE erp_exams SET status=? WHERE id=?", (st, eid))
    ef.log_audit(
        conn, user=actor_user, module_code="exams", action="EXAM_STATUS_CHANGE",
        entity_type="erp_exams", entity_id=str(eid),
        summary=f"Changed exam '{ex['exam_name']}' status {ex['status']} -> {st}",
        before={"status": ex["status"]}, after={"status": st}, ip=ip,
    )
    return dict(conn.execute("SELECT * FROM erp_exams WHERE id=?", (eid,)).fetchone())


def _compute_grade(pct: float, scale: list) -> str:
    bands = sorted(scale or DEFAULT_GRADING_SCALE, key=lambda x: -float(x.get("min_pct", 0)))
    for b in bands:
        if pct >= float(b.get("min_pct", 0)):
            return str(b.get("grade") or "D")
    return "F"


def get_marks_sheet(conn: sqlite3.Connection, *, exam_subject_id: int, user: dict | None = None) -> dict:
    ensure_academics_schema(conn)
    es = conn.execute(
        """SELECT es.*, ex.exam_name, ex.exam_type, ex.status AS exam_status, ex.session_id,
                  c.name || ' - ' || s.name AS section_label, sub.name AS subject_name, sub.code AS subject_code
           FROM erp_exam_subjects es
           JOIN erp_exams ex ON ex.id = es.exam_id
           JOIN sections s ON s.id = es.section_id
           JOIN classes c ON c.id = s.class_id
           JOIN subjects sub ON sub.id = es.subject_id
           WHERE es.id=?""",
        (int(exam_subject_id),),
    ).fetchone()
    if not es:
        raise LookupError("Exam subject configuration not found.")
    _check_teacher_subject_scope(conn, user, es["section_id"], es["subject_id"])

    rows = conn.execute(
        """SELECT e.id AS enrolment_id, e.student_id, e.roll_no, p.student_uid, p.full_name,
                  m.id AS mark_id, m.theory_marks, m.practical_marks, m.internal_marks,
                  m.total_marks, m.status AS mark_status, m.grade, m.passed, m.remarks,
                  m.entered_by, m.updated_by, m.updated_at,
                  (SELECT COUNT(*) FROM erp_marks_audit_history ah WHERE ah.mark_id = m.id) AS audit_count
           FROM erp_student_enrolments e
           JOIN erp_student_profiles p ON p.id = e.student_id
           LEFT JOIN erp_exam_marks m ON m.exam_subject_id = ? AND m.enrolment_id = e.id
           WHERE e.session_id = ? AND e.section_id = ?
             AND (e.enrolment_status = 'ACTIVE' OR m.id IS NOT NULL)
           ORDER BY CAST(e.roll_no AS INTEGER), e.roll_no, p.full_name""",
        (es["id"], es["session_id"], es["section_id"]),
    ).fetchall()
    return {"exam_subject": dict(es), "items": [dict(r) for r in rows]}


def save_marks_batch(conn: sqlite3.Connection, body: dict, actor_user: dict, ip: str = "") -> dict:
    """ERP-008: Save marks with range checks & mandatory audited corrections (never silent overwrite)."""
    ensure_academics_schema(conn)
    b = body or {}
    es_id = int(b.get("exam_subject_id") or 0)
    es = conn.execute(
        """SELECT es.*, ex.status AS exam_status, ex.session_id, ex.grading_scale_json, ex.exam_name
           FROM erp_exam_subjects es
           JOIN erp_exams ex ON ex.id = es.exam_id
           WHERE es.id=?""",
        (es_id,),
    ).fetchone()
    if not es:
        raise LookupError("Exam subject configuration not found.")

    _check_teacher_subject_scope(conn, actor_user, es["section_id"], es["subject_id"])
    if es["exam_status"] in ("LOCKED", "PUBLISHED") and actor_user.get("role") not in ("super_admin", "principal"):
        raise PermissionError(f"Exam is {es['exam_status']}. Only Principal or Super Administrator can modify marks.")

    records = b.get("records") or []
    if not isinstance(records, list) or not records:
        raise ValueError("At least one student mark record is required.")
    correction_reason = str(b.get("correction_reason") or "").strip()

    try:
        scale = json.loads(es["grading_scale_json"] or "[]") or DEFAULT_GRADING_SCALE
    except Exception:
        scale = DEFAULT_GRADING_SCALE

    valid_enrols = {
        r["id"]: dict(r)
        for r in conn.execute(
            "SELECT id, student_id FROM erp_student_enrolments WHERE session_id=? AND section_id=?",
            (es["session_id"], es["section_id"]),
        ).fetchall()
    }

    inserted, corrected, unchanged = 0, 0, 0
    actor = actor_user["username"]

    for rec in records:
        eid = int(rec.get("enrolment_id") or 0)
        enrol = valid_enrols.get(eid)
        if not enrol:
            raise ValueError(f"Enrolment #{eid} does not belong to this exam section & session.")

        st = str(rec.get("status") or "PRESENT").strip().upper()
        if st not in ("PRESENT", "ABSENT", "EXEMPTED"):
            raise ValueError(f"Invalid mark status '{st}'.")

        th = float(rec.get("theory_marks") or 0)
        pr = float(rec.get("practical_marks") or 0)
        in_m = float(rec.get("internal_marks") or 0)
        remarks = str(rec.get("remarks") or "").strip()[:200]

        if st in ("ABSENT", "EXEMPTED"):
            th, pr, in_m, tot = 0.0, 0.0, 0.0, 0.0
            grade = "AB" if st == "ABSENT" else "EX"
            passed = 1 if st == "EXEMPTED" else 0
        else:
            if th < 0 or pr < 0 or in_m < 0:
                raise ValueError("Marks cannot be negative.")
            if th > es["max_theory"]:
                raise ValueError(f"Theory marks ({th}) exceed max ({es['max_theory']}).")
            if pr > es["max_practical"]:
                raise ValueError(f"Practical marks ({pr}) exceed max ({es['max_practical']}).")
            if in_m > es["max_internal"]:
                raise ValueError(f"Internal marks ({in_m}) exceed max ({es['max_internal']}).")
            tot = round(th + pr + in_m, 2)
            pct = (100.0 * tot / es["max_total"]) if es["max_total"] > 0 else 0.0
            grade = _compute_grade(pct, scale)
            passed = 1 if tot >= es["pass_marks"] else 0

        existing = conn.execute(
            "SELECT * FROM erp_exam_marks WHERE exam_subject_id=? AND enrolment_id=?",
            (es_id, eid),
        ).fetchone()

        if existing:
            changed = (
                abs(float(existing["theory_marks"]) - th) > 1e-6
                or abs(float(existing["practical_marks"]) - pr) > 1e-6
                or abs(float(existing["internal_marks"]) - in_m) > 1e-6
                or existing["status"] != st
            )
            if changed:
                if len(correction_reason) < 3:
                    raise ValueError(
                        "A correction_reason (at least 3 characters) is required when modifying existing marks."
                    )
                conn.execute(
                    """INSERT INTO erp_marks_audit_history (
                           mark_id, exam_id, exam_subject_id, enrolment_id,
                           old_theory, old_practical, old_internal, old_total, old_status,
                           new_theory, new_practical, new_internal, new_total, new_status,
                           reason, edited_by
                       ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        existing["id"], es["exam_id"], es_id, eid,
                        existing["theory_marks"], existing["practical_marks"], existing["internal_marks"], existing["total_marks"], existing["status"],
                        th, pr, in_m, tot, st,
                        correction_reason, actor,
                    ),
                )
                conn.execute(
                    """UPDATE erp_exam_marks
                       SET theory_marks=?, practical_marks=?, internal_marks=?, total_marks=?,
                           status=?, grade=?, passed=?, remarks=?, updated_by=?, updated_at=CURRENT_TIMESTAMP
                       WHERE id=?""",
                    (th, pr, in_m, tot, st, grade, passed, remarks, actor, existing["id"]),
                )
                ef.log_audit(
                    conn, user=actor_user, module_code="exams", action="EXAM_MARKS_CORRECTION",
                    entity_type="erp_exam_marks", entity_id=str(existing["id"]),
                    summary=f"Corrected marks for enrolment #{eid} (total {existing['total_marks']} -> {tot})",
                    before={"theory": existing["theory_marks"], "practical": existing["practical_marks"], "internal": existing["internal_marks"], "total": existing["total_marks"], "status": existing["status"]},
                    after={"theory": th, "practical": pr, "internal": in_m, "total": tot, "status": st},
                    reason=correction_reason, ip=ip,
                )
                corrected += 1
            else:
                unchanged += 1
        else:
            conn.execute(
                """INSERT INTO erp_exam_marks (
                       exam_id, exam_subject_id, enrolment_id, student_id,
                       theory_marks, practical_marks, internal_marks, total_marks,
                       status, grade, passed, remarks, entered_by, updated_by
                   ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (es["exam_id"], es_id, eid, enrol["student_id"], th, pr, in_m, tot, st, grade, passed, remarks, actor, actor),
            )
            inserted += 1

    if inserted > 0:
        ef.log_audit(
            conn, user=actor_user, module_code="exams", action="EXAM_MARKS_ENTRY",
            entity_type="erp_exam_subjects", entity_id=str(es_id),
            summary=f"Entered marks for {inserted} student(s) in exam '{es['exam_name']}'", ip=ip,
        )

    res = get_marks_sheet(conn, exam_subject_id=es_id, user=actor_user)
    res["inserted"] = inserted
    res["corrected"] = corrected
    res["unchanged"] = unchanged
    return res


def bulk_upload_marks(
    conn: sqlite3.Connection,
    raw_bytes: bytes,
    filename: str,
    *,
    exam_subject_id: int,
    commit: bool = False,
    correction_reason: str = "",
    actor_user: dict,
    ip: str = "",
) -> dict:
    """ERP-007: Bulk Excel/CSV marks upload with strict validation & row-level error report."""
    ensure_academics_schema(conn)
    es = conn.execute(
        """SELECT es.*, ex.status AS exam_status, ex.session_id
           FROM erp_exam_subjects es JOIN erp_exams ex ON ex.id = es.exam_id WHERE es.id=?""",
        (int(exam_subject_id),),
    ).fetchone()
    if not es:
        raise LookupError("Exam subject configuration not found.")
    _check_teacher_subject_scope(conn, actor_user, es["section_id"], es["subject_id"])

    fn = (filename or "").lower()
    if fn.endswith(".xlsx"):
        table = admin_modules._read_xlsx_rows(raw_bytes)
    elif fn.endswith(".csv"):
        table = admin_modules._read_csv_rows(raw_bytes)
    else:
        raise ValueError("Unsupported file format. Please upload an .xlsx or .csv file.")
    if len(table) < 2:
        raise ValueError("File must include a header row and at least one student marks row.")

    headers = [admin_modules._norm_header(h) for h in table[0]]
    aliases = {
        "roll_no": {"roll_no", "roll", "roll_number", "rollno"},
        "student_uid": {"student_uid", "uid"},
        "theory": {"theory", "theory_marks", "marks", "written"},
        "practical": {"practical", "practical_marks", "prac"},
        "internal": {"internal", "internal_marks", "ia"},
        "status": {"status", "att_status"},
        "remarks": {"remarks", "note"},
    }
    col_map = {}
    for idx, h in enumerate(headers):
        for target, keys in aliases.items():
            if h in keys and target not in col_map:
                col_map[target] = idx

    if "roll_no" not in col_map and "student_uid" not in col_map:
        raise ValueError("Header must include 'Roll No' or 'Student UID'.")
    if "theory" not in col_map:
        raise ValueError("Header must include 'Theory' (or 'Marks') column.")

    by_roll = {}
    by_uid = {}
    for r in conn.execute(
        """SELECT e.id AS enrolment_id, e.roll_no, p.student_uid, p.full_name
           FROM erp_student_enrolments e JOIN erp_student_profiles p ON p.id=e.student_id
           WHERE e.session_id=? AND e.section_id=? AND e.enrolment_status='ACTIVE'""",
        (es["session_id"], es["section_id"]),
    ).fetchall():
        by_roll[str(r["roll_no"]).strip().lower()] = dict(r)
        by_uid[str(r["student_uid"]).strip().lower()] = dict(r)

    seen_enrols = set()
    valid_rows, error_rows = [], []

    for r_idx, row in enumerate(table[1:], start=2):
        def val(k):
            i = col_map.get(k)
            return row[i].strip() if i is not None and i < len(row) else ""

        roll = val("roll_no")
        if roll.endswith(".0") and roll[:-2].isdigit():
            roll = roll[:-2]
        uid = val("student_uid")
        stu = by_uid.get(uid.lower()) if uid else by_roll.get(roll.lower())
        if not stu:
            error_rows.append({"row": r_idx, "roll_no": roll or uid, "reason": "Student not found in active section enrolment"})
            continue
        if stu["enrolment_id"] in seen_enrols:
            error_rows.append({"row": r_idx, "roll_no": stu["roll_no"], "reason": "Duplicate student row in uploaded file"})
            continue
        seen_enrols.add(stu["enrolment_id"])

        st = (val("status") or "PRESENT").upper()
        if st not in ("PRESENT", "ABSENT", "EXEMPTED"):
            error_rows.append({"row": r_idx, "roll_no": stu["roll_no"], "reason": f"Invalid status '{st}'"})
            continue

        if st in ("ABSENT", "EXEMPTED"):
            th, pr, in_m = 0.0, 0.0, 0.0
        else:
            try:
                th = float(val("theory") or 0)
                pr = float(val("practical") or 0) if "practical" in col_map and val("practical") != "" else 0.0
                in_m = float(val("internal") or 0) if "internal" in col_map and val("internal") != "" else 0.0
            except ValueError:
                error_rows.append({"row": r_idx, "roll_no": stu["roll_no"], "reason": "Non-numeric marks value"})
                continue
            if th < 0 or pr < 0 or in_m < 0:
                error_rows.append({"row": r_idx, "roll_no": stu["roll_no"], "reason": "Negative marks not allowed"})
                continue
            if th > es["max_theory"] or pr > es["max_practical"] or in_m > es["max_internal"]:
                error_rows.append({
                    "row": r_idx,
                    "roll_no": stu["roll_no"],
                    "reason": f"Marks out of range (max T:{es['max_theory']} P:{es['max_practical']} I:{es['max_internal']})",
                })
                continue

        valid_rows.append({
            "row": r_idx,
            "enrolment_id": stu["enrolment_id"],
            "roll_no": stu["roll_no"],
            "full_name": stu["full_name"],
            "theory_marks": th,
            "practical_marks": pr,
            "internal_marks": in_m,
            "status": st,
            "remarks": val("remarks"),
        })

    save_res = {}
    if commit and valid_rows:
        save_res = save_marks_batch(
            conn,
            {
                "exam_subject_id": int(exam_subject_id),
                "records": valid_rows,
                "correction_reason": correction_reason,
            },
            actor_user,
            ip=ip,
        )
        ef.log_audit(
            conn, user=actor_user, module_code="exams", action="EXAM_MARKS_BULK_UPLOAD",
            entity_type="erp_exam_subjects", entity_id=str(exam_subject_id),
            summary=f"Bulk marks upload ({filename}): {len(valid_rows)} valid, {len(error_rows)} errors", ip=ip,
        )

    return {
        "committed": commit,
        "exam_subject_id": int(exam_subject_id),
        "total_rows": len(table) - 1,
        "valid_count": len(valid_rows),
        "error_count": len(error_rows),
        "inserted": save_res.get("inserted", 0),
        "corrected": save_res.get("corrected", 0),
        "valid_rows": valid_rows[:200],
        "error_rows": error_rows,
    }


def list_marks_audit_history(conn: sqlite3.Connection, *, exam_id: int) -> list:
    ensure_academics_schema(conn)
    return [
        dict(r)
        for r in conn.execute(
            """SELECT ah.*, p.student_uid, p.full_name, e.roll_no,
                      sub.name AS subject_name, c.name || ' - ' || s.name AS section_label
               FROM erp_marks_audit_history ah
               JOIN erp_exam_subjects es ON es.id = ah.exam_subject_id
               JOIN subjects sub ON sub.id = es.subject_id
               JOIN sections s ON s.id = es.section_id
               JOIN classes c ON c.id = s.class_id
               JOIN erp_student_enrolments e ON e.id = ah.enrolment_id
               JOIN erp_student_profiles p ON p.id = e.student_id
               WHERE ah.exam_id = ?
               ORDER BY ah.id DESC LIMIT 200""",
            (int(exam_id),),
        ).fetchall()
    ]


def _summarize_student_marks(rows: list[dict]) -> dict:
    """Shared marks & grade calculation (excludes EXEMPTED subjects from grand_max)."""
    grand_total = round(sum(float(r.get("total_marks") or 0) for r in rows if r.get("status") != "EXEMPTED"), 2)
    grand_max = round(sum(float(r.get("max_total") or 0) for r in rows if r.get("status") != "EXEMPTED"), 2)
    pct = round(100.0 * grand_total / grand_max, 2) if grand_max else 0.0
    overall = "PASS" if (rows and all(int(r.get("passed") or 0) == 1 for r in rows)) else "FAIL"
    return {
        "grand_total": grand_total,
        "grand_max": grand_max,
        "percentage": pct,
        "overall_result": overall,
        "overall_grade": _compute_grade(pct, DEFAULT_GRADING_SCALE) if overall == "PASS" else "F",
    }


def get_exam_analysis(conn: sqlite3.Connection, *, exam_id: int, section_id=None, user: dict | None = None) -> dict:
    ensure_academics_schema(conn)
    ex = conn.execute("SELECT * FROM erp_exams WHERE id=?", (int(exam_id),)).fetchone()
    if not ex:
        raise LookupError("Exam not found.")

    sec_filter = ""
    args = [int(exam_id)]
    if user and user.get("role") == "teacher":
        allowed = sorted(_teacher_assigned_section_ids(conn, user))
        if section_id is not None:
            if int(section_id) not in allowed:
                raise PermissionError("Access denied: you are not assigned to this class/section.")
            sec_filter = "AND es.section_id = ?"
            args.append(int(section_id))
        elif not allowed:
            return {"exam": dict(ex), "subject_stats": [], "tabulation": []}
        else:
            marks = ",".join("?" * len(allowed))
            sec_filter = f"AND es.section_id IN ({marks})"
            args.extend(allowed)
    elif section_id:
        sec_filter = "AND es.section_id = ?"
        args.append(int(section_id))

    subject_stats = [
        dict(r)
        for r in conn.execute(
            f"""SELECT es.id AS exam_subject_id, c.name || ' - ' || s.name AS section_label,
                       sub.name AS subject_name, es.max_total, es.pass_marks,
                       COUNT(m.id) AS total_entries,
                       SUM(CASE WHEN m.status='PRESENT' THEN 1 ELSE 0 END) AS appeared,
                       SUM(CASE WHEN m.passed=1 AND m.status='PRESENT' THEN 1 ELSE 0 END) AS passed_count,
                       ROUND(AVG(CASE WHEN m.status='PRESENT' THEN m.total_marks END), 1) AS avg_marks,
                       MAX(CASE WHEN m.status='PRESENT' THEN m.total_marks END) AS highest_marks
                FROM erp_exam_subjects es
                JOIN sections s ON s.id = es.section_id
                JOIN classes c ON c.id = s.class_id
                JOIN subjects sub ON sub.id = es.subject_id
                LEFT JOIN erp_exam_marks m ON m.exam_subject_id = es.id
                WHERE es.exam_id = ? {sec_filter}
                GROUP BY es.id
                ORDER BY c.id, s.name, sub.name""",
            args,
        ).fetchall()
    ]
    for st in subject_stats:
        app_c = st["appeared"] or 0
        st["pass_pct"] = round(100.0 * (st["passed_count"] or 0) / app_c, 1) if app_c else 0.0

    # Student tabulation
    tab_rows = conn.execute(
        f"""SELECT e.id AS enrolment_id, e.roll_no, p.student_uid, p.full_name,
                   c.name || ' - ' || s.name AS section_label,
                   COUNT(m.id) AS subjects_count,
                   SUM(CASE WHEN m.status = 'EXEMPTED' THEN 0 ELSE m.total_marks END) AS grand_total,
                   SUM(CASE WHEN m.status = 'EXEMPTED' THEN 0 ELSE es.max_total END) AS grand_max,
                   MIN(m.passed) AS all_passed
            FROM erp_exam_marks m
            JOIN erp_exam_subjects es ON es.id = m.exam_subject_id
            JOIN erp_student_enrolments e ON e.id = m.enrolment_id
            JOIN erp_student_profiles p ON p.id = e.student_id
            JOIN sections s ON s.id = e.section_id
            JOIN classes c ON c.id = s.class_id
            WHERE es.exam_id = ? {sec_filter}
            GROUP BY e.id
            ORDER BY grand_total DESC, CAST(e.roll_no AS INTEGER)""",
        args,
    ).fetchall()

    tabulation = []
    for idx, r in enumerate(tab_rows, start=1):
        d = dict(r)
        gm = d["grand_max"] or 0
        d["percentage"] = round(100.0 * (d["grand_total"] or 0) / gm, 2) if gm else 0.0
        d["overall_result"] = "PASS" if d["all_passed"] else "FAIL"
        d["rank"] = idx
        tabulation.append(d)

    return {"exam": dict(ex), "subject_stats": subject_stats, "tabulation": tabulation}


def get_student_report_card(conn: sqlite3.Connection, *, exam_id: int, enrolment_id: int, user: dict | None = None) -> dict:
    ensure_academics_schema(conn)
    ex = conn.execute(
        """SELECT ex.*, acs.session_name
           FROM erp_exams ex JOIN academic_sessions acs ON acs.id = ex.session_id
           WHERE ex.id=?""",
        (int(exam_id),),
    ).fetchone()
    if not ex:
        raise LookupError("Exam not found.")

    enrol = conn.execute(
        """SELECT e.*, p.student_uid, p.full_name, p.dob, p.gender,
                  c.name AS class_name, s.name AS section_name, c.name || ' - ' || s.name AS section_label
           FROM erp_student_enrolments e
           JOIN erp_student_profiles p ON p.id = e.student_id
           JOIN sections s ON s.id = e.section_id
           JOIN classes c ON c.id = s.class_id
           WHERE e.id=?""",
        (int(enrolment_id),),
    ).fetchone()
    if not enrol:
        raise LookupError("Student enrolment not found.")
    if user and user.get("role") == "teacher":
        allowed = _teacher_assigned_section_ids(conn, user)
        if int(enrol["section_id"]) not in allowed:
            raise PermissionError("Access denied: you can only view report cards for your assigned classes/sections.")

    subjects = [
        dict(r)
        for r in conn.execute(
            """SELECT sub.name AS subject_name, sub.code AS subject_code,
                      es.max_theory, es.max_practical, es.max_internal, es.max_total, es.pass_marks,
                      m.theory_marks, m.practical_marks, m.internal_marks, m.total_marks,
                      m.status AS mark_status, m.grade, m.passed
               FROM erp_exam_marks m
               JOIN erp_exam_subjects es ON es.id = m.exam_subject_id
               JOIN subjects sub ON sub.id = es.subject_id
               WHERE m.exam_id=? AND m.enrolment_id=?
               ORDER BY sub.name""",
            (int(exam_id), int(enrolment_id)),
        ).fetchall()
    ]

    summary_calc = _summarize_student_marks(
        [
            {
                "total_marks": s["total_marks"],
                "max_total": s["max_total"],
                "status": s["mark_status"],
                "passed": s["passed"],
            }
            for s in subjects
        ]
    )
    school = admin_modules.get_school_profile(conn)

    att_row = conn.execute(
        """SELECT COUNT(*) AS marked,
                  SUM(CASE WHEN status IN ('PRESENT','LATE') THEN 1 ELSE 0 END) AS present
           FROM erp_student_attendance WHERE enrolment_id=?""",
        (int(enrolment_id),),
    ).fetchone()

    return {
        "school": school,
        "exam": dict(ex),
        "student": dict(enrol),
        "subjects": subjects,
        "summary": {
            "grand_total": summary_calc["grand_total"],
            "grand_max": summary_calc["grand_max"],
            "percentage": summary_calc["percentage"],
            "overall_result": summary_calc["overall_result"],
            "overall_grade": summary_calc["overall_grade"],
            "attendance_present": (att_row["present"] or 0) if att_row else 0,
            "attendance_marked": (att_row["marked"] or 0) if att_row else 0,
        },
    }


def _pdf_escape(txt: str) -> str:
    ascii_txt = str(txt or "").encode("ascii", "replace").decode("ascii")
    return ascii_txt.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def export_report_card_pdf(conn: sqlite3.Connection, *, exam_id: int, enrolment_id: int) -> tuple[bytes, str]:
    """ERP-010: Generate clean dependency-free %PDF-1.4 student report card."""
    rc = get_student_report_card(conn, exam_id=exam_id, enrolment_id=enrolment_id)
    sch = rc["school"]
    st = rc["student"]
    ex = rc["exam"]
    sm = rc["summary"]

    lines = [
        (15, True, sch.get("school_name", "FULESHWARI GIRLS HS SCHOOL")),
        (10, False, f"{sch.get('school_address', 'Sivasagar, Assam')} | Official Examination Report Card"),
        (11, True, f"Exam: {ex['exam_name']} ({ex['session_name']})"),
        (10, False, f"Student: {st['full_name']}   UID: {st['student_uid']}   Roll: {st['roll_no']}   Class: {st['section_label']}"),
        (10, False, "-" * 86),
        (10, True, f"{'Subject':28s} {'Theory':>7s} {'Prac':>6s} {'Int':>6s} {'Total':>8s} {'Max':>6s} {'Grade':>6s} {'Res':>6s}"),
        (10, False, "-" * 86),
    ]
    for s in rc["subjects"]:
        res_txt = "PASS" if s["passed"] else "FAIL"
        lines.append((
            9.5, False,
            f"{str(s['subject_name'])[:27]:28s} {s['theory_marks']:7.1f} {s['practical_marks']:6.1f} {s['internal_marks']:6.1f} "
            f"{s['total_marks']:8.1f} {s['max_total']:6.0f} {str(s['grade']):>6s} {res_txt:>6s}",
        ))
    lines.extend([
        (10, False, "-" * 86),
        (11, True, f"Grand Total: {sm['grand_total']} / {sm['grand_max']}   Percentage: {sm['percentage']}%   Result: {sm['overall_result']} (Grade {sm['overall_grade']})"),
        (9.5, False, f"Attendance: {sm['attendance_present']} / {sm['attendance_marked']} day(s)"),
        (9, False, f"Generated on {datetime.date.today().isoformat()} | Fuleswari EduPortal"),
    ])

    stream_cmds = ["BT"]
    y = 785
    for fsize, bold, text in lines:
        font = "/F2" if bold else "/F1"
        stream_cmds.append(f"{font} {fsize} Tf 1 0 0 1 42 {y} Tm ({_pdf_escape(text)}) Tj")
        y -= 20 if fsize >= 11 else 16
    stream_cmds.append("ET")
    stream_bytes = "\n".join(stream_cmds).encode("ascii")

    objs = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R /F2 6 0 R >> >> >> endobj\n",
        f"4 0 obj << /Length {len(stream_bytes)} >>\nstream\n".encode("ascii") + stream_bytes + b"\nendstream endobj\n",
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Courier >> endobj\n",
        b"6 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Courier-Bold >> endobj\n",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for o in objs:
        offsets.append(len(out))
        out.extend(o)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii"))

    safe_uid = re.sub(r"[^A-Za-z0-9_-]+", "_", st["student_uid"])
    return bytes(out), f"ReportCard_{safe_uid}.pdf"


def export_exam_marksheet_xlsx(conn: sqlite3.Connection, *, exam_id: int, section_id=None) -> tuple[bytes, str]:
    """ERP-010: Multi-sheet Excel mark sheet & subject analysis."""
    analysis = get_exam_analysis(conn, exam_id=exam_id, section_id=section_id)
    wb = Workbook()
    st_h = wb.style(bold=True, color="FFFFFF", fill="1E3A8A", border=True, h="center")
    st_c = wb.style(border=True)

    ws1 = wb.add_sheet("Tabulation Sheet")
    h1 = ["Rank", "Student UID", "Roll No", "Student Name", "Class & Section", "Subjects", "Grand Total", "Max Total", "Percentage %", "Result"]
    for ci, h in enumerate(h1, start=1):
        ws1.set(1, ci, h, st_h)
        ws1.widths[ci] = 16
    for ri, t in enumerate(analysis["tabulation"], start=2):
        vals = [t["rank"], t["student_uid"], t["roll_no"], t["full_name"], t["section_label"], t["subjects_count"], t["grand_total"], t["grand_max"], t["percentage"], t["overall_result"]]
        for ci, v in enumerate(vals, start=1):
            ws1.set(ri, ci, v, st_c)

    ws2 = wb.add_sheet("Subject Analysis")
    h2 = ["Section", "Subject", "Max Marks", "Pass Marks", "Appeared", "Passed", "Pass %", "Average", "Highest"]
    for ci, h in enumerate(h2, start=1):
        ws2.set(1, ci, h, st_h)
        ws2.widths[ci] = 16
    for ri, s in enumerate(analysis["subject_stats"], start=2):
        vals = [s["section_label"], s["subject_name"], s["max_total"], s["pass_marks"], s["appeared"] or 0, s["passed_count"] or 0, s["pass_pct"], s["avg_marks"] or 0, s["highest_marks"] or 0]
        for ci, v in enumerate(vals, start=1):
            ws2.set(ri, ci, v, st_c)

    safe_name = re.sub(r"[^A-Za-z0-9_-]+", "_", analysis["exam"]["exam_name"])
    return wb.to_bytes(), f"Marksheet_{safe_name}.xlsx"


def get_class9_bridge_summary(conn: sqlite3.Connection) -> dict:
    ensure_academics_schema(conn)
    import class9_engine

    class9_engine.ensure_ix_schema(conn)
    ix_students = conn.execute("SELECT COUNT(*) FROM ix_students").fetchone()[0]
    ix_marks = conn.execute("SELECT COUNT(*) FROM ix_student_marks").fetchone()[0]
    allow_probe = os.environ.get("ERP_ALLOW_SIBLING_PROBE", "").strip() == "1"
    sibling_present = False
    if allow_probe:
        sibling_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "vidyaledger-asseb", "vidyaledger.db"))
        sibling_present = os.path.isfile(sibling_path)
    return {
        "integrated_class9_students": ix_students,
        "integrated_class9_subject_marks": ix_marks,
        "sibling_probe_enabled": allow_probe,
        "vidyaledger_sibling_detected": sibling_present,
        "note": "Existing Class IX ASSEB Division-I ledger (class9_engine.py) is active and preserved.",
    }


# --------------------------------------------------------------------------- Stage C: Exam Routine, Seating, Duties & Verify
def get_exam_logistics(conn: sqlite3.Connection, *, exam_id: int) -> dict:
    ensure_academics_schema(conn)
    ex = conn.execute("SELECT * FROM erp_exams WHERE id=?", (int(exam_id),)).fetchone()
    if not ex:
        raise LookupError("Examination not found.")
    routine = [
        dict(r)
        for r in conn.execute(
            """SELECT es.*, c.name || ' - ' || s.name AS section_label, sub.name AS subject_name
               FROM erp_exam_subjects es
               JOIN sections s ON s.id = es.section_id
               JOIN classes c ON c.id = s.class_id
               JOIN subjects sub ON sub.id = es.subject_id
               WHERE es.exam_id=?
               ORDER BY COALESCE(NULLIF(es.exam_date,''), '9999-99-99'), es.start_time, c.id, sub.name""",
            (int(exam_id),),
        ).fetchall()
    ]
    seating = [
        dict(r)
        for r in conn.execute(
            """SELECT sp.*, st.full_name, st.student_uid, e.roll_no, c.name || ' - ' || sec.name AS section_label
               FROM erp_exam_seating sp
               JOIN erp_student_enrolments e ON e.id = sp.enrolment_id
               JOIN erp_student_profiles st ON st.id = e.student_id
               JOIN sections sec ON sec.id = e.section_id
               JOIN classes c ON c.id = sec.class_id
               WHERE sp.exam_id=?
               ORDER BY sp.room_no, sp.seat_no""",
            (int(exam_id),),
        ).fetchall()
    ]
    duties = [
        dict(r)
        for r in conn.execute(
            """SELECT d.*, t.name AS teacher_name, COALESCE(t.department, '') AS short_name
               FROM erp_exam_duties d
               JOIN teachers t ON t.id = d.teacher_id
               WHERE d.exam_id=?
               ORDER BY d.duty_date, d.start_time, d.room_no""",
            (int(exam_id),),
        ).fetchall()
    ]
    return {"exam": dict(ex), "routine": routine, "seating": seating, "duties": duties}


def update_exam_routine_slot(conn: sqlite3.Connection, es_id: int, data: dict, user: dict, *, ip: str = "") -> dict:
    ensure_academics_schema(conn)
    row = conn.execute("SELECT * FROM erp_exam_subjects WHERE id=?", (int(es_id),)).fetchone()
    if not row:
        raise LookupError("Exam subject not found.")
    edate = str(data.get("exam_date") or "").strip()
    stime = str(data.get("start_time") or "09:30").strip()
    etime = str(data.get("end_time") or "12:30").strip()
    room = str(data.get("room_no") or "").strip()
    if not edate:
        raise ValueError("exam_date is required.")
    if room:
        clash = conn.execute(
            "SELECT id FROM erp_exam_subjects WHERE exam_id=? AND exam_date=? AND start_time=? AND LOWER(room_no)=LOWER(?) AND id != ?",
            (row["exam_id"], edate, stime, room, int(es_id)),
        ).fetchone()
        if clash and not data.get("override_reason"):
            raise ValueError(f"Room {room} already scheduled on {edate} at {stime}. Supply override_reason if intentionally combined.")
    conn.execute(
        "UPDATE erp_exam_subjects SET exam_date=?, start_time=?, end_time=?, room_no=? WHERE id=?",
        (edate, stime, etime, room, int(es_id)),
    )
    after = dict(conn.execute("SELECT * FROM erp_exam_subjects WHERE id=?", (int(es_id),)).fetchone())
    ef.log_audit(conn, user=user, module_code="exams", action="edit", entity_type="erp_exam_subjects", entity_id=str(es_id), summary=f"Scheduled exam paper #{es_id} on {edate} ({stime}-{etime}, Room {room or 'TBD'})", before=dict(row), after=after, ip=ip)
    conn.commit()
    return after


def verify_exam_subject_marks(conn: sqlite3.Connection, es_id: int, user: dict, *, ip: str = "") -> dict:
    ensure_academics_schema(conn)
    row = conn.execute("SELECT * FROM erp_exam_subjects WHERE id=?", (int(es_id),)).fetchone()
    if not row:
        raise LookupError("Exam subject not found.")
    cnt = conn.execute("SELECT COUNT(*) FROM erp_exam_marks WHERE exam_subject_id=?", (int(es_id),)).fetchone()[0]
    if cnt == 0:
        raise ValueError("Cannot verify: no marks entered yet for this subject.")
    ts = datetime.datetime.utcnow().isoformat(timespec="seconds")
    conn.execute("UPDATE erp_exam_subjects SET verified_by=?, verified_at=? WHERE id=?", (user.get("username", ""), ts, int(es_id)))
    after = dict(conn.execute("SELECT * FROM erp_exam_subjects WHERE id=?", (int(es_id),)).fetchone())
    ef.log_audit(conn, user=user, module_code="exams", action="approve", entity_type="erp_exam_subjects", entity_id=str(es_id), summary=f"Verified marks for exam subject #{es_id} ({cnt} entries)", before=dict(row), after=after, ip=ip)
    conn.commit()
    return after


def generate_exam_seating(conn: sqlite3.Connection, exam_id: int, data: dict, user: dict, *, ip: str = "") -> list:
    ensure_academics_schema(conn)
    ex = conn.execute("SELECT * FROM erp_exams WHERE id=?", (int(exam_id),)).fetchone()
    if not ex:
        raise LookupError("Examination not found.")
    sec_id = int(data.get("section_id") or 0)
    room_no = str(data.get("room_no") or "").strip()
    cap = int(data.get("room_capacity") or 30)
    if not sec_id or not room_no or cap < 1:
        raise ValueError("section_id, room_no, and positive room_capacity are required.")
    rosters = conn.execute(
        """SELECT e.id AS enrolment_id, e.roll_no
           FROM erp_student_enrolments e
           WHERE e.session_id=? AND e.section_id=? AND e.enrolment_status='ACTIVE'
           ORDER BY CAST(e.roll_no AS INTEGER), e.roll_no""",
        (ex["session_id"], sec_id),
    ).fetchall()
    if not rosters:
        raise ValueError("No active enrolled students found in selected section.")
    existing_in_room = conn.execute("SELECT COUNT(*) FROM erp_exam_seating WHERE exam_id=? AND LOWER(room_no)=LOWER(?)", (int(exam_id), room_no)).fetchone()[0]
    if existing_in_room + len(rosters) > cap:
        raise ValueError(f"Room {room_no} capacity ({cap}) insufficient for {existing_in_room + len(rosters)} students.")
    conn.execute(
        """DELETE FROM erp_exam_seating WHERE exam_id=? AND enrolment_id IN (SELECT id FROM erp_student_enrolments WHERE session_id=? AND section_id=?)""",
        (int(exam_id), ex["session_id"], sec_id),
    )
    existing_in_room = conn.execute("SELECT COUNT(*) FROM erp_exam_seating WHERE exam_id=? AND LOWER(room_no)=LOWER(?)", (int(exam_id), room_no)).fetchone()[0]
    for idx, r in enumerate(rosters, start=existing_in_room + 1):
        seat_code = f"{room_no}-{idx:02d}"
        conn.execute(
            "INSERT INTO erp_exam_seating (exam_id, enrolment_id, room_no, seat_no, assigned_by) VALUES (?,?,?,?,?)",
            (int(exam_id), r["enrolment_id"], room_no, seat_code, user.get("username", "")),
        )
    ef.log_audit(conn, user=user, module_code="exams", action="create", entity_type="erp_exam_seating", entity_id=str(exam_id), summary=f"Assigned {len(rosters)} seat(s) in Room {room_no} for exam #{exam_id}", ip=ip)
    conn.commit()
    return get_exam_logistics(conn, exam_id=int(exam_id))["seating"]


def assign_exam_duty(conn: sqlite3.Connection, exam_id: int, data: dict, user: dict, *, ip: str = "") -> dict:
    ensure_academics_schema(conn)
    ex = conn.execute("SELECT * FROM erp_exams WHERE id=?", (int(exam_id),)).fetchone()
    if not ex:
        raise LookupError("Examination not found.")
    tid = int(data.get("teacher_id") or 0)
    duty_date = str(data.get("duty_date") or "").strip()
    stime = str(data.get("start_time") or "09:30").strip()
    etime = str(data.get("end_time") or "12:30").strip()
    room_no = str(data.get("room_no") or "").strip()
    rtype = str(data.get("role_type") or "INVIGILATOR").strip().upper()
    if not tid or not duty_date or not room_no:
        raise ValueError("teacher_id, duty_date, and room_no are required.")
    if rtype not in ("INVIGILATOR", "SUPERVISOR", "RELIEF"):
        raise ValueError("Invalid role_type.")
    on_leave = conn.execute(
        """SELECT l.id FROM erp_staff_leaves l
           JOIN erp_staff_profiles sp ON sp.id = l.staff_id
           WHERE sp.teacher_id=? AND l.status='APPROVED' AND l.start_date <= ? AND l.end_date >= ?""",
        (tid, duty_date, duty_date),
    ).fetchone()
    if on_leave:
        raise ValueError("Teacher has an approved leave on this duty_date.")
    dup = conn.execute(
        "SELECT id, room_no FROM erp_exam_duties WHERE exam_id=? AND duty_date=? AND start_time=? AND teacher_id=?",
        (int(exam_id), duty_date, stime, tid),
    ).fetchone()
    if dup:
        raise ValueError(f"Teacher already assigned to Room {dup['room_no']} at {stime} on {duty_date}.")
    cur = conn.execute(
        """INSERT INTO erp_exam_duties (exam_id, duty_date, start_time, end_time, room_no, teacher_id, role_type, remarks, assigned_by)
           VALUES (?,?,?,?,?,?,?,?,?)""",
        (int(exam_id), duty_date, stime, etime, room_no, tid, rtype, str(data.get("remarks") or "").strip(), user.get("username", "")),
    )
    row = dict(conn.execute("SELECT * FROM erp_exam_duties WHERE id=?", (cur.lastrowid,)).fetchone())
    ef.log_audit(conn, user=user, module_code="exams", action="create", entity_type="erp_exam_duties", entity_id=str(row["id"]), summary=f"Assigned {rtype} duty (teacher #{tid}) Room {room_no} on {duty_date}", after=row, ip=ip)
    conn.commit()
    return row
