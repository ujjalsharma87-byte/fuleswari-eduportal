"""Examination Management v2 (Stage 1): Schema 031, Dashboard KPIs, Exam Setup & Routine Conflict Engine."""

import datetime
import json
import sqlite3

import admin_modules
from . import academics as acad
from . import admin_ops as ops
from . import foundation as ef

EXAM_TYPES = [
    ("UNIT_TEST", "Unit Test"),
    ("FIRST_UNIT", "First Unit Examination"),
    ("SECOND_UNIT", "Second Unit Examination"),
    ("HALF_YEARLY", "Half-Yearly Examination"),
    ("ANNUAL", "Annual Examination"),
    ("PRE_BOARD", "Pre-Board Examination"),
    ("HSLC_PREP", "HSLC Preparation Examination"),
    ("HS_FINAL_PREP", "HS Final Preparation Examination"),
    ("PRACTICAL", "Practical Examination"),
    ("INTERNAL", "Internal Assessment"),
    ("OTHER", "Other Examination"),
]
VALID_EXAM_TYPES = {k for k, _ in EXAM_TYPES}

DUTY_TYPES = [
    ("INVIGILATOR", "Invigilator"),
    ("CHIEF_INVIGILATOR", "Chief Invigilator"),
    ("EXAM_SUPERINTENDENT", "Examination Superintendent"),
    ("ASST_SUPERINTENDENT", "Assistant Superintendent"),
    ("ROOM_SUPERVISOR", "Room Supervisor"),
    ("PRACTICAL_EXAMINER", "Practical Examiner"),
    ("RELIEF_INVIGILATOR", "Relief Invigilator"),
    ("CONTROL_ROOM", "Examination Control Room Duty"),
    ("SUPERVISOR", "Supervisor"),
    ("RELIEF", "Relief"),
]
VALID_DUTY_TYPES = {k for k, _ in DUTY_TYPES}

SEATING_MODES = [
    ("CLASS_WISE", "Class-wise Seating"),
    ("SECTION_WISE", "Section-wise Seating"),
    ("ROLL_ASC", "Roll-Number Ascending"),
    ("MIXED_CLASS", "Mixed-Class Alternate Seating"),
    ("ALTERNATE_SEAT", "Alternate Seat Spacing"),
]


def _today() -> str:
    return datetime.date.today().isoformat()


def _now_ts() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def _ensure_col(conn: sqlite3.Connection, table: str, col: str, ddl: str) -> None:
    cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if col not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")


def _rebuild_exams_table_if_needed(conn: sqlite3.Connection) -> None:
    row = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='erp_exams'").fetchone()
    if row and row[0] and "'HSLC_PREP'" not in row[0]:
        conn.executescript("""
            CREATE TABLE erp_exams__new (
                id INTEGER PRIMARY KEY,
                session_id INTEGER NOT NULL REFERENCES academic_sessions(id) ON DELETE CASCADE,
                exam_name TEXT NOT NULL,
                exam_type TEXT NOT NULL DEFAULT 'UNIT_TEST' CHECK (
                    exam_type IN (
                        'UNIT_TEST','FIRST_UNIT','SECOND_UNIT','HALF_YEARLY','ANNUAL',
                        'PRE_BOARD','HSLC_PREP','HS_FINAL_PREP','PRACTICAL','INTERNAL','OTHER'
                    )
                ),
                start_date TEXT DEFAULT '',
                end_date TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('DRAFT','ACTIVE','LOCKED','PUBLISHED','ARCHIVED')),
                grading_scale_json TEXT NOT NULL DEFAULT '[]',
                created_by TEXT DEFAULT '',
                published_by TEXT DEFAULT '',
                published_at TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(session_id, exam_name)
            );
            INSERT INTO erp_exams__new
                (id, session_id, exam_name, exam_type, start_date, end_date, status, grading_scale_json, created_by, published_by, published_at, created_at)
            SELECT id, session_id, exam_name, exam_type, start_date, end_date, status, grading_scale_json, created_by, published_by, published_at, created_at
            FROM erp_exams;
            DROP TABLE erp_exams;
            ALTER TABLE erp_exams__new RENAME TO erp_exams;
        """)


def _rebuild_duties_table_if_needed(conn: sqlite3.Connection) -> None:
    row = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='erp_exam_duties'").fetchone()
    if row and row[0] and "'CHIEF_INVIGILATOR'" not in row[0]:
        conn.executescript("""
            CREATE TABLE erp_exam_duties__new (
                id INTEGER PRIMARY KEY,
                exam_id INTEGER NOT NULL REFERENCES erp_exams(id) ON DELETE CASCADE,
                duty_date TEXT NOT NULL,
                start_time TEXT NOT NULL DEFAULT '09:30',
                end_time TEXT NOT NULL DEFAULT '12:30',
                room_no TEXT NOT NULL,
                teacher_id INTEGER NOT NULL REFERENCES teachers(id) ON DELETE CASCADE,
                role_type TEXT NOT NULL DEFAULT 'INVIGILATOR' CHECK (
                    role_type IN (
                        'INVIGILATOR','CHIEF_INVIGILATOR','EXAM_SUPERINTENDENT','ASST_SUPERINTENDENT',
                        'ROOM_SUPERVISOR','PRACTICAL_EXAMINER','RELIEF_INVIGILATOR','CONTROL_ROOM',
                        'SUPERVISOR','RELIEF'
                    )
                ),
                remarks TEXT DEFAULT '',
                assigned_by TEXT DEFAULT '',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(exam_id, duty_date, start_time, teacher_id)
            );
            INSERT INTO erp_exam_duties__new
                (id, exam_id, duty_date, start_time, end_time, room_no, teacher_id, role_type, remarks, assigned_by, created_at)
            SELECT id, exam_id, duty_date, start_time, end_time, room_no, teacher_id, role_type, remarks, assigned_by, created_at
            FROM erp_exam_duties;
            DROP TABLE erp_exam_duties;
            ALTER TABLE erp_exam_duties__new RENAME TO erp_exam_duties;
        """)


def ensure_exam_mgmt_v2_schema(conn: sqlite3.Connection) -> None:
    """Apply idempotent migration 031_exam_management_v2 preserving all existing exam & marks records."""
    acad.ensure_academics_schema(conn)
    if not conn.execute("SELECT 1 FROM schema_migrations WHERE version='031_exam_management_v2'").fetchone():
        fk_prev = conn.execute("PRAGMA foreign_keys").fetchone()[0]
        conn.execute("PRAGMA foreign_keys = 0")
        try:
            _rebuild_exams_table_if_needed(conn)
            _rebuild_duties_table_if_needed(conn)

            for col, ddl in (
                ("exam_code", "TEXT DEFAULT ''"),
                ("class_id", "INTEGER"),
                ("section_id", "INTEGER"),
                ("stream_name", "TEXT DEFAULT ''"),
                ("coordinator_id", "INTEGER"),
                ("remarks", "TEXT DEFAULT ''"),
                ("routine_status", "TEXT DEFAULT 'DRAFT'"),
                ("result_status", "TEXT DEFAULT 'PENDING'"),
                ("approved_by", "TEXT DEFAULT ''"),
                ("approved_at", "TEXT DEFAULT ''"),
            ):
                _ensure_col(conn, "erp_exams", col, ddl)

            for col, ddl in (
                ("subject_code", "TEXT DEFAULT ''"),
                ("exam_mode", "TEXT DEFAULT 'THEORY'"),
                ("duration_mins", "INTEGER NOT NULL DEFAULT 180"),
                ("instructions", "TEXT DEFAULT ''"),
                ("submission_status", "TEXT DEFAULT 'DRAFT'"),
                ("submitted_by", "TEXT DEFAULT ''"),
                ("submitted_at", "TEXT DEFAULT ''"),
                ("approved_by", "TEXT DEFAULT ''"),
                ("approved_at", "TEXT DEFAULT ''"),
                ("exam_session", "TEXT DEFAULT 'MORNING'"),
            ):
                _ensure_col(conn, "erp_exam_subjects", col, ddl)

            for col, ddl in (
                ("grace_marks", "REAL NOT NULL DEFAULT 0"),
                ("teacher_remarks", "TEXT DEFAULT ''"),
                ("approval_status", "TEXT DEFAULT 'PENDING'"),
            ):
                _ensure_col(conn, "erp_exam_marks", col, ddl)

            for col, ddl in (
                ("seat_date", "TEXT DEFAULT ''"),
                ("exam_session", "TEXT DEFAULT 'MORNING'"),
                ("row_no", "INTEGER NOT NULL DEFAULT 0"),
                ("col_no", "INTEGER NOT NULL DEFAULT 0"),
                ("arrangement_mode", "TEXT DEFAULT 'SECTION_WISE'"),
                ("version_no", "INTEGER NOT NULL DEFAULT 1"),
            ):
                _ensure_col(conn, "erp_exam_seating", col, ddl)

            for col, ddl in (
                ("exam_session", "TEXT DEFAULT 'MORNING'"),
                ("designation", "TEXT DEFAULT ''"),
                ("reporting_time", "TEXT DEFAULT '09:00'"),
                ("duty_status", "TEXT DEFAULT 'ASSIGNED'"),
            ):
                _ensure_col(conn, "erp_exam_duties", col, ddl)

            conn.executescript("""
                CREATE TABLE IF NOT EXISTS erp_exam_rooms (
                    id INTEGER PRIMARY KEY,
                    room_no TEXT NOT NULL UNIQUE,
                    room_name TEXT NOT NULL,
                    rows_count INTEGER NOT NULL DEFAULT 5 CHECK (rows_count > 0),
                    cols_count INTEGER NOT NULL DEFAULT 6 CHECK (cols_count > 0),
                    bench_capacity INTEGER NOT NULL DEFAULT 1 CHECK (bench_capacity BETWEEN 1 AND 3),
                    total_capacity INTEGER NOT NULL DEFAULT 30 CHECK (total_capacity > 0),
                    is_active INTEGER NOT NULL DEFAULT 1,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS erp_exam_routine_versions (
                    id INTEGER PRIMARY KEY,
                    exam_id INTEGER NOT NULL REFERENCES erp_exams(id) ON DELETE CASCADE,
                    version_no INTEGER NOT NULL DEFAULT 1,
                    snapshot_json TEXT NOT NULL DEFAULT '[]',
                    notes TEXT DEFAULT '',
                    published_by TEXT DEFAULT '',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS erp_exam_seating_versions (
                    id INTEGER PRIMARY KEY,
                    exam_id INTEGER NOT NULL REFERENCES erp_exams(id) ON DELETE CASCADE,
                    version_no INTEGER NOT NULL DEFAULT 1,
                    arrangement_mode TEXT DEFAULT 'SECTION_WISE',
                    summary_json TEXT NOT NULL DEFAULT '{}',
                    created_by TEXT DEFAULT '',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS erp_exam_rules (
                    rule_scope TEXT PRIMARY KEY,
                    pass_pct REAL NOT NULL DEFAULT 30.0,
                    separate_theory_practical INTEGER NOT NULL DEFAULT 0,
                    grace_max_marks REAL NOT NULL DEFAULT 5.0,
                    rank_enabled INTEGER NOT NULL DEFAULT 1,
                    absent_as_zero INTEGER NOT NULL DEFAULT 0,
                    avoid_own_subject_invigilation INTEGER NOT NULL DEFAULT 1,
                    max_duties_per_teacher INTEGER NOT NULL DEFAULT 6,
                    grading_scale_json TEXT NOT NULL DEFAULT '[]',
                    updated_by TEXT DEFAULT '',
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS erp_exam_report_cards (
                    id INTEGER PRIMARY KEY,
                    exam_id INTEGER NOT NULL REFERENCES erp_exams(id) ON DELETE CASCADE,
                    enrolment_id INTEGER NOT NULL REFERENCES erp_student_enrolments(id) ON DELETE CASCADE,
                    version_no INTEGER NOT NULL DEFAULT 1,
                    grand_total REAL NOT NULL DEFAULT 0,
                    grand_max REAL NOT NULL DEFAULT 0,
                    percentage REAL NOT NULL DEFAULT 0,
                    grade TEXT DEFAULT '',
                    rank_no INTEGER,
                    overall_result TEXT DEFAULT 'PASS',
                    teacher_remarks TEXT DEFAULT '',
                    principal_remarks TEXT DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'DRAFT' CHECK (status IN ('DRAFT','VERIFIED','APPROVED','PUBLISHED','ARCHIVED')),
                    generated_by TEXT DEFAULT '',
                    published_by TEXT DEFAULT '',
                    published_at TEXT DEFAULT '',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(exam_id, enrolment_id, version_no)
                );
            """)

            # Seed default rooms if empty
            if conn.execute("SELECT COUNT(*) FROM erp_exam_rooms").fetchone()[0] == 0:
                for idx in range(1, 9):
                    rno = f"Room {100 + idx}"
                    conn.execute(
                        "INSERT INTO erp_exam_rooms (room_no, room_name, rows_count, cols_count, bench_capacity, total_capacity) VALUES (?,?,5,6,1,30)",
                        (rno, f"Examination Hall {idx}"),
                    )

            conn.execute(
                """INSERT OR IGNORE INTO erp_exam_rules
                   (rule_scope, pass_pct, separate_theory_practical, grace_max_marks, rank_enabled, absent_as_zero,
                    avoid_own_subject_invigilation, max_duties_per_teacher, grading_scale_json, updated_by)
                   VALUES ('DEFAULT', 30.0, 0, 5.0, 1, 0, 1, 6, ?, 'system')""",
                (json.dumps(acad.DEFAULT_GRADING_SCALE),),
            )
            conn.execute("UPDATE erp_exams SET exam_code = 'EX-' || printf('%04d', id) WHERE COALESCE(exam_code,'')=''")
            conn.execute("INSERT OR IGNORE INTO schema_migrations (version) VALUES ('031_exam_management_v2')")
            conn.commit()
        finally:
            conn.execute(f"PRAGMA foreign_keys = {fk_prev}")


# ---------------------------------------------------------------------------
# Rules & Rooms Configuration
# ---------------------------------------------------------------------------

def get_exam_rules(conn: sqlite3.Connection, *, exam_id: int | None = None) -> dict:
    ensure_exam_mgmt_v2_schema(conn)
    scope = f"EXAM_{int(exam_id)}" if exam_id else "DEFAULT"
    row = conn.execute("SELECT * FROM erp_exam_rules WHERE rule_scope=?", (scope,)).fetchone()
    if not row and scope != "DEFAULT":
        row = conn.execute("SELECT * FROM erp_exam_rules WHERE rule_scope='DEFAULT'").fetchone()
    d = dict(row) if row else {
        "rule_scope": scope, "pass_pct": 30.0, "separate_theory_practical": 0,
        "grace_max_marks": 5.0, "rank_enabled": 1, "absent_as_zero": 0,
        "avoid_own_subject_invigilation": 1, "max_duties_per_teacher": 6,
        "grading_scale_json": json.dumps(acad.DEFAULT_GRADING_SCALE),
    }
    try:
        d["grading_scale"] = json.loads(d.get("grading_scale_json") or "[]") or acad.DEFAULT_GRADING_SCALE
    except Exception:
        d["grading_scale"] = acad.DEFAULT_GRADING_SCALE
    return d


def save_exam_rules(conn: sqlite3.Connection, body: dict, user: dict, *, ip: str = "") -> dict:
    ensure_exam_mgmt_v2_schema(conn)
    if user.get("role") not in ("principal", "super_admin"):
        raise PermissionError("Only Principal or Super Administrator can update examination result rules.")
    b = body or {}
    eid = int(b["exam_id"]) if b.get("exam_id") else None
    scope = f"EXAM_{eid}" if eid else "DEFAULT"
    pass_pct = float(b.get("pass_pct") if b.get("pass_pct") is not None else 30.0)
    grace_max = float(b.get("grace_max_marks") if b.get("grace_max_marks") is not None else 5.0)
    max_duties = int(b.get("max_duties_per_teacher") if b.get("max_duties_per_teacher") is not None else 6)
    if not (0 <= pass_pct <= 100) or grace_max < 0 or max_duties < 1:
        raise ValueError("Invalid rule bounds (pass_pct 0-100, grace >= 0, max_duties >= 1).")
    scale = b.get("grading_scale") or acad.DEFAULT_GRADING_SCALE
    conn.execute(
        """INSERT INTO erp_exam_rules
           (rule_scope, pass_pct, separate_theory_practical, grace_max_marks, rank_enabled, absent_as_zero,
            avoid_own_subject_invigilation, max_duties_per_teacher, grading_scale_json, updated_by, updated_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,CURRENT_TIMESTAMP)
           ON CONFLICT(rule_scope) DO UPDATE SET
               pass_pct=excluded.pass_pct, separate_theory_practical=excluded.separate_theory_practical,
               grace_max_marks=excluded.grace_max_marks, rank_enabled=excluded.rank_enabled,
               absent_as_zero=excluded.absent_as_zero, avoid_own_subject_invigilation=excluded.avoid_own_subject_invigilation,
               max_duties_per_teacher=excluded.max_duties_per_teacher, grading_scale_json=excluded.grading_scale_json,
               updated_by=excluded.updated_by, updated_at=CURRENT_TIMESTAMP""",
        (
            scope, pass_pct, 1 if b.get("separate_theory_practical") else 0, grace_max,
            1 if b.get("rank_enabled", True) else 0, 1 if b.get("absent_as_zero") else 0,
            1 if b.get("avoid_own_subject_invigilation", True) else 0, max_duties,
            json.dumps(scale), user.get("username", ""),
        ),
    )
    ef.log_audit(conn, user=user, module_code="exams", action="EXAM_RULES_SAVE", entity_type="erp_exam_rules", entity_id=scope, summary=f"Updated exam rules ({scope})", ip=ip)
    conn.commit()
    return get_exam_rules(conn, exam_id=eid)


def list_exam_rooms(conn: sqlite3.Connection) -> list[dict]:
    ensure_exam_mgmt_v2_schema(conn)
    return [dict(r) for r in conn.execute("SELECT * FROM erp_exam_rooms WHERE is_active=1 ORDER BY room_no").fetchall()]


def save_exam_room(conn: sqlite3.Connection, body: dict, user: dict) -> dict:
    ensure_exam_mgmt_v2_schema(conn)
    if user.get("role") not in ("principal", "super_admin", "academic", "office"):
        raise PermissionError("Insufficient permissions to manage examination rooms.")
    b = body or {}
    rno = str(b.get("room_no") or "").strip()
    if not rno:
        raise ValueError("Room number is required.")
    rname = str(b.get("room_name") or rno).strip()
    rows_c = int(b.get("rows_count") or 5)
    cols_c = int(b.get("cols_count") or 6)
    bench = int(b.get("bench_capacity") or 1)
    cap = int(b.get("total_capacity") or (rows_c * cols_c * bench))
    if rows_c < 1 or cols_c < 1 or bench < 1 or cap < 1:
        raise ValueError("Room dimensions and capacity must be positive integers.")
    conn.execute(
        """INSERT INTO erp_exam_rooms (room_no, room_name, rows_count, cols_count, bench_capacity, total_capacity, is_active, updated_at)
           VALUES (?,?,?,?,?,?,1,CURRENT_TIMESTAMP)
           ON CONFLICT(room_no) DO UPDATE SET
               room_name=excluded.room_name, rows_count=excluded.rows_count, cols_count=excluded.cols_count,
               bench_capacity=excluded.bench_capacity, total_capacity=excluded.total_capacity, is_active=1, updated_at=CURRENT_TIMESTAMP""",
        (rno, rname, rows_c, cols_c, bench, cap),
    )
    conn.commit()
    return dict(conn.execute("SELECT * FROM erp_exam_rooms WHERE room_no=?", (rno,)).fetchone())


# ---------------------------------------------------------------------------
# Examination Dashboard (11 Live KPIs + Queues)
# ---------------------------------------------------------------------------

def get_exam_v2_dashboard(
    conn: sqlite3.Connection,
    *,
    session_id: int | None = None,
    class_id: int | None = None,
    section_id: int | None = None,
    exam_type: str = "",
) -> dict:
    ensure_exam_mgmt_v2_schema(conn)
    sid = ops._active_session_id(conn, session_id)
    today = _today()

    sql = """
        SELECT ex.*, acs.session_name, COALESCE(c.name,'') AS class_name, COALESCE(t.name,'') AS coordinator_name
        FROM erp_exams ex
        JOIN academic_sessions acs ON acs.id = ex.session_id
        LEFT JOIN classes c ON c.id = ex.class_id
        LEFT JOIN teachers t ON t.id = ex.coordinator_id
        WHERE ex.session_id=?
    """
    params: list = [sid]
    if class_id:
        sql += " AND (ex.class_id=? OR EXISTS (SELECT 1 FROM erp_exam_subjects es JOIN sections s ON s.id=es.section_id WHERE es.exam_id=ex.id AND s.class_id=?))"
        params.extend([int(class_id), int(class_id)])
    if section_id:
        sql += " AND (ex.section_id=? OR EXISTS (SELECT 1 FROM erp_exam_subjects es WHERE es.exam_id=ex.id AND es.section_id=?))"
        params.extend([int(section_id), int(section_id)])
    if exam_type:
        sql += " AND UPPER(ex.exam_type)=?"
        params.append(exam_type.strip().upper())
    sql += " ORDER BY ex.id DESC"
    exams = [dict(r) for r in conn.execute(sql, params).fetchall()]

    upcoming, ongoing, completed = [], [], []
    awaiting_app = published_cnt = 0
    for ex in exams:
        sd = ex.get("start_date") or ""
        ed = ex.get("end_date") or sd
        st = (ex.get("status") or "ACTIVE").upper()
        if st == "PUBLISHED":
            published_cnt += 1
        elif st in ("LOCKED",) or (ex.get("result_status") or "").upper() in ("VALIDATED", "APPROVED"):
            awaiting_app += 1

        if st == "PUBLISHED" or (ed and ed < today):
            completed.append(ex)
        elif sd and sd > today:
            upcoming.append(ex)
        else:
            ongoing.append(ex)

    enrol_sql = "SELECT COUNT(*) FROM erp_student_enrolments WHERE session_id=? AND enrolment_status='ACTIVE'"
    enrol_p: list = [sid]
    if section_id:
        enrol_sql += " AND section_id=?"
        enrol_p.append(int(section_id))
    elif class_id:
        enrol_sql += " AND class_id=?"
        enrol_p.append(int(class_id))
    registered_students = conn.execute(enrol_sql, enrol_p).fetchone()[0]

    es_rows = conn.execute(
        """SELECT es.id, es.exam_id, ex.exam_name, es.section_id, c.name || ' - ' || s.name AS section_label,
                  sub.name AS subject_name, COALESCE(es.submission_status,'DRAFT') AS submission_status,
                  (SELECT COUNT(*) FROM erp_exam_marks m WHERE m.exam_subject_id=es.id) AS entered_count,
                  (SELECT COUNT(*) FROM erp_student_enrolments e WHERE e.session_id=ex.session_id AND e.section_id=es.section_id AND e.enrolment_status='ACTIVE') AS expected_count
           FROM erp_exam_subjects es
           JOIN erp_exams ex ON ex.id=es.exam_id
           JOIN sections s ON s.id=es.section_id
           JOIN classes c ON c.id=s.class_id
           JOIN subjects sub ON sub.id=es.subject_id
           WHERE ex.session_id=?
           ORDER BY ex.id DESC, c.id, sub.name""",
        (sid,),
    ).fetchall()

    total_papers = len(es_rows)
    completed_papers = sum(1 for r in es_rows if (r["entered_count"] or 0) > 0 and (r["entered_count"] >= (r["expected_count"] or 1)))
    pending_list = [dict(r) for r in es_rows if (r["submission_status"] or "DRAFT") in ("DRAFT", "SUBMITTED")][:20]
    completion_pct = round((completed_papers / total_papers) * 100.0, 1) if total_papers else 0.0

    # Aggregate class-wise & subject-wise pass stats across all entered marks in active session
    subj_perf = [
        dict(r)
        for r in conn.execute(
            """SELECT sub.name AS subject_name, COUNT(m.id) AS appeared,
                      SUM(CASE WHEN m.passed=1 THEN 1 ELSE 0 END) AS passed_cnt,
                      ROUND(AVG(m.total_marks), 2) AS avg_marks
               FROM erp_exam_marks m
               JOIN erp_exam_subjects es ON es.id=m.exam_subject_id
               JOIN erp_exams ex ON ex.id=es.exam_id
               JOIN subjects sub ON sub.id=es.subject_id
               WHERE ex.session_id=? AND m.status='PRESENT'
               GROUP BY sub.id, sub.name
               ORDER BY avg_marks DESC LIMIT 12""",
            (sid,),
        ).fetchall()
    ]
    cls_perf = [
        dict(r)
        for r in conn.execute(
            """SELECT c.name AS class_name, COUNT(m.id) AS entries,
                      SUM(CASE WHEN m.passed=1 THEN 1 ELSE 0 END) AS passed_cnt
               FROM erp_exam_marks m
               JOIN erp_exam_subjects es ON es.id=m.exam_subject_id
               JOIN erp_exams ex ON ex.id=es.exam_id
               JOIN sections s ON s.id=es.section_id
               JOIN classes c ON c.id=s.class_id
               WHERE ex.session_id=? AND m.status='PRESENT'
               GROUP BY c.id, c.name
               ORDER BY c.id""",
            (sid,),
        ).fetchall()
    ]
    tot_entries = sum(r["entries"] or 0 for r in cls_perf)
    tot_pass = sum(r["passed_cnt"] or 0 for r in cls_perf)
    overall_pass_pct = round((tot_pass / tot_entries) * 100.0, 1) if tot_entries else 0.0

    return {
        "session_id": sid,
        "kpis": {
            "total_examinations": len(exams),
            "upcoming_examinations": len(upcoming),
            "ongoing_examinations": len(ongoing),
            "completed_examinations": len(completed),
            "total_students_registered": int(registered_students),
            "marks_entry_completion_pct": completion_pct,
            "pending_marks_entry": len(pending_list),
            "results_awaiting_approval": int(awaiting_app),
            "results_published": int(published_cnt),
            "subject_performance_count": len(subj_perf),
            "class_pass_percentage": overall_pass_pct,
        },
        "exams": exams,
        "upcoming": upcoming[:8],
        "ongoing": ongoing[:8],
        "completed": completed[:8],
        "pending_marks": pending_list,
        "subject_performance": subj_perf,
        "class_performance": [
            {**c, "pass_pct": round((c["passed_cnt"] / c["entries"]) * 100.0, 1) if c["entries"] else 0.0}
            for c in cls_perf
        ],
    }


# ---------------------------------------------------------------------------
# Activity 1: Exam Setup, Routine Builder, 6-Check Conflict Validator & Versions
# ---------------------------------------------------------------------------

def save_exam_v2(conn: sqlite3.Connection, body: dict, user: dict, *, exam_id: int | None = None, ip: str = "") -> dict:
    ensure_exam_mgmt_v2_schema(conn)
    if user.get("role") not in ("super_admin", "principal", "academic"):
        raise PermissionError("Only Principal or Academic In-Charge can create or modify examinations.")
    b = body or {}
    name = str(b.get("exam_name") or "").strip()
    if not name or len(name) > 120:
        raise ValueError("Examination Name is required (max 120 characters).")
    etype = str(b.get("exam_type") or "UNIT_TEST").strip().upper()
    if etype not in VALID_EXAM_TYPES:
        raise ValueError("Invalid examination type.")
    sid = ops._active_session_id(conn, b.get("session_id"))
    sd = ops._parse_iso_date_opt(b.get("start_date"), "start_date") or ""
    ed = ops._parse_iso_date_opt(b.get("end_date"), "end_date") or ""
    if sd and ed and sd > ed:
        raise ValueError("Examination Start Date cannot be after End Date.")

    class_id = int(b["class_id"]) if b.get("class_id") else None
    section_id = int(b["section_id"]) if b.get("section_id") else None
    coord_id = int(b["coordinator_id"]) if b.get("coordinator_id") else None
    stream_name = str(b.get("stream_name") or "").strip()
    remarks = str(b.get("remarks") or "").strip()
    status = str(b.get("status") or "ACTIVE").strip().upper()
    if status not in ("DRAFT", "ACTIVE", "LOCKED", "PUBLISHED", "ARCHIVED"):
        status = "ACTIVE"
    scale = b.get("grading_scale") or acad.DEFAULT_GRADING_SCALE

    eid = int(exam_id) if exam_id else (int(b["id"]) if b.get("id") else None)
    if eid:
        if not conn.execute("SELECT 1 FROM erp_exams WHERE id=?", (eid,)).fetchone():
            raise LookupError("Examination not found.")
        conn.execute(
            """UPDATE erp_exams SET
                   exam_name=?, exam_type=?, start_date=?, end_date=?, status=?,
                   class_id=?, section_id=?, stream_name=?, coordinator_id=?, remarks=?, grading_scale_json=?
               WHERE id=?""",
            (name, etype, sd, ed, status, class_id, section_id, stream_name, coord_id, remarks, json.dumps(scale), eid),
        )
    else:
        cur = conn.execute(
            """INSERT INTO erp_exams
               (session_id, exam_name, exam_type, start_date, end_date, status, grading_scale_json,
                class_id, section_id, stream_name, coordinator_id, remarks, created_by)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (sid, name, etype, sd, ed, status, json.dumps(scale), class_id, section_id, stream_name, coord_id, remarks, user.get("username", "")),
        )
        eid = cur.lastrowid
        ecode = str(b.get("exam_code") or f"EX-{sid}-{eid:03d}").strip()
        conn.execute("UPDATE erp_exams SET exam_code=? WHERE id=?", (ecode, eid))

    ef.log_audit(conn, user=user, module_code="exams", action="EXAM_SAVE_V2", entity_type="erp_exams", entity_id=str(eid), summary=f"Saved exam '{name}' ({etype})", ip=ip)
    conn.commit()
    return dict(conn.execute("SELECT * FROM erp_exams WHERE id=?", (eid,)).fetchone())


def save_routine_slot_v2(conn: sqlite3.Connection, exam_id: int, body: dict, user: dict, *, ip: str = "") -> dict:
    ensure_exam_mgmt_v2_schema(conn)
    if user.get("role") not in ("super_admin", "principal", "academic", "office"):
        raise PermissionError("Insufficient permissions to manage examination routines.")
    eid = int(exam_id)
    ex = conn.execute("SELECT * FROM erp_exams WHERE id=?", (eid,)).fetchone()
    if not ex:
        raise LookupError("Examination not found.")
    b = body or {}
    section_id = int(b.get("section_id") or 0)
    subject_id = int(b.get("subject_id") or 0)
    if not section_id or not subject_id:
        raise ValueError("section_id and subject_id are required.")

    max_th = float(b.get("max_theory") if b.get("max_theory") is not None else 80)
    max_pr = float(b.get("max_practical") if b.get("max_practical") is not None else 0)
    max_in = float(b.get("max_internal") if b.get("max_internal") is not None else 20)
    max_tot = round(max_th + max_pr + max_in, 2)
    pass_m = float(b.get("pass_marks") if b.get("pass_marks") is not None else round(max_tot * 0.3, 1))
    if max_tot <= 0 or pass_m < 0 or pass_m > max_tot:
        raise ValueError("Invalid maximum or passing marks.")

    edate = ops._parse_iso_date_opt(b.get("exam_date"), "exam_date") or ""
    stime = str(b.get("start_time") or "09:30").strip()
    etime = str(b.get("end_time") or "12:30").strip()
    room = str(b.get("room_no") or "").strip()
    sub_code = str(b.get("subject_code") or "").strip()
    mode = str(b.get("exam_mode") or "THEORY").strip().upper()
    if mode not in ("THEORY", "PRACTICAL", "BOTH", "INTERNAL"):
        mode = "THEORY"
    dur = int(b.get("duration_mins") or 180)
    esess = str(b.get("exam_session") or ("AFTERNOON" if stime >= "13:00" else "MORNING")).strip().upper()

    conn.execute(
        """INSERT INTO erp_exam_subjects
           (exam_id, section_id, subject_id, exam_date, max_theory, max_practical, max_internal, max_total, pass_marks,
            start_time, end_time, room_no, subject_code, exam_mode, duration_mins, instructions, exam_session)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(exam_id, section_id, subject_id) DO UPDATE SET
               exam_date=excluded.exam_date, max_theory=excluded.max_theory, max_practical=excluded.max_practical,
               max_internal=excluded.max_internal, max_total=excluded.max_total, pass_marks=excluded.pass_marks,
               start_time=excluded.start_time, end_time=excluded.end_time, room_no=excluded.room_no,
               subject_code=excluded.subject_code, exam_mode=excluded.exam_mode, duration_mins=excluded.duration_mins,
               instructions=excluded.instructions, exam_session=excluded.exam_session""",
        (
            eid, section_id, subject_id, edate, max_th, max_pr, max_in, max_tot, pass_m,
            stime, etime, room, sub_code, mode, dur, str(b.get("instructions") or "").strip(), esess,
        ),
    )
    row = dict(
        conn.execute(
            """SELECT es.*, c.name || ' - ' || s.name AS section_label, sub.name AS subject_name
               FROM erp_exam_subjects es
               JOIN sections s ON s.id=es.section_id JOIN classes c ON c.id=s.class_id JOIN subjects sub ON sub.id=es.subject_id
               WHERE es.exam_id=? AND es.section_id=? AND es.subject_id=?""",
            (eid, section_id, subject_id),
        ).fetchone()
    )
    ef.log_audit(conn, user=user, module_code="exams", action="ROUTINE_SLOT_SAVE", entity_type="erp_exam_subjects", entity_id=str(row["id"]), summary=f"Scheduled {row['subject_name']} ({row['section_label']}) {edate} {stime}", ip=ip)
    conn.commit()
    return row


def delete_routine_slot_v2(conn: sqlite3.Connection, es_id: int, user: dict) -> dict:
    ensure_exam_mgmt_v2_schema(conn)
    if user.get("role") not in ("super_admin", "principal", "academic"):
        raise PermissionError("Only Principal or Academic In-Charge can remove routine papers.")
    row = conn.execute("SELECT * FROM erp_exam_subjects WHERE id=?", (int(es_id),)).fetchone()
    if not row:
        raise LookupError("Routine slot not found.")
    mcnt = conn.execute("SELECT COUNT(*) FROM erp_exam_marks WHERE exam_subject_id=?", (int(es_id),)).fetchone()[0]
    if mcnt > 0:
        raise ValueError("Cannot delete a subject slot that already has entered marks.")
    conn.execute("DELETE FROM erp_exam_subjects WHERE id=?", (int(es_id),))
    conn.commit()
    return {"deleted_id": int(es_id)}


def _times_overlap(s1: str, e1: str, s2: str, e2: str) -> bool:
    return (s1 < e2) and (s2 < e1)


def validate_exam_routine(conn: sqlite3.Connection, exam_id: int) -> dict:
    """Detect all 6 routine conflicts cleanly without mutating records."""
    ensure_exam_mgmt_v2_schema(conn)
    eid = int(exam_id)
    ex = conn.execute("SELECT * FROM erp_exams WHERE id=?", (eid,)).fetchone()
    if not ex:
        raise LookupError("Examination not found.")

    slots = [
        dict(r)
        for r in conn.execute(
            """SELECT es.*, c.name || ' - ' || s.name AS section_label, sub.name AS subject_name
               FROM erp_exam_subjects es
               JOIN sections s ON s.id=es.section_id JOIN classes c ON c.id=s.class_id JOIN subjects sub ON sub.id=es.subject_id
               WHERE es.exam_id=?
               ORDER BY es.exam_date, es.start_time""",
            (eid,),
        ).fetchall()
    ]
    rooms = {r["room_no"].lower(): dict(r) for r in conn.execute("SELECT * FROM erp_exam_rooms").fetchall()}
    duties = [dict(r) for r in conn.execute("SELECT d.*, t.name AS teacher_name FROM erp_exam_duties d JOIN teachers t ON t.id=d.teacher_id WHERE d.exam_id=?", (eid,)).fetchall()]

    conflicts: list[dict] = []
    warnings: list[dict] = []

    sd = ex["start_date"] or ""
    ed = ex["end_date"] or ""
    seen_rooms: dict[tuple[str, str], list[dict]] = {}
    seen_secs: dict[tuple[int, str], list[dict]] = {}

    for sl in slots:
        dt = sl.get("exam_date") or ""
        if not dt:
            warnings.append({"type": "MISSING_DATE", "slot_id": sl["id"], "message": f"{sl['section_label']} - {sl['subject_name']} has no exam date assigned."})
            continue
        if (sd and dt < sd) or (ed and dt > ed):
            conflicts.append({"type": "OUTSIDE_EXAM_WINDOW", "slot_id": sl["id"], "message": f"{sl['section_label']} {sl['subject_name']} on {dt} falls outside exam window ({sd} to {ed})."})

        seen_secs.setdefault((sl["section_id"], dt), []).append(sl)
        rno = (sl.get("room_no") or "").strip()
        if rno:
            seen_rooms.setdefault((rno.lower(), dt), []).append(sl)
            rm = rooms.get(rno.lower())
            if rm:
                enr_cnt = conn.execute("SELECT COUNT(*) FROM erp_student_enrolments WHERE session_id=? AND section_id=? AND enrolment_status='ACTIVE'", (ex["session_id"], sl["section_id"])).fetchone()[0]
                if enr_cnt > int(rm["total_capacity"]):
                    conflicts.append({"type": "ROOM_CAPACITY_EXCEEDED", "slot_id": sl["id"], "message": f"Room {rno} capacity ({rm['total_capacity']}) exceeded by {sl['section_label']} ({enr_cnt} students)."})

    for (sec_id, dt), group in seen_secs.items():
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                a, b = group[i], group[j]
                if _times_overlap(a["start_time"], a["end_time"], b["start_time"], b["end_time"]):
                    conflicts.append({"type": "CLASS_TIME_CLASH", "slot_id": a["id"], "message": f"{a['section_label']} scheduled simultaneously on {dt}: {a['subject_name']} & {b['subject_name']}."})

    for (rlow, dt), group in seen_rooms.items():
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                a, b = group[i], group[j]
                if a["section_id"] != b["section_id"] and _times_overlap(a["start_time"], a["end_time"], b["start_time"], b["end_time"]):
                    warnings.append({"type": "ROOM_SHARED_OR_CLASH", "slot_id": a["id"], "message": f"Room {a['room_no']} has both {a['section_label']} and {b['section_label']} on {dt} ({a['start_time']})."})

    # Teacher duty double booking check
    for i in range(len(duties)):
        for j in range(i + 1, len(duties)):
            d1, d2 = duties[i], duties[j]
            if d1["teacher_id"] == d2["teacher_id"] and d1["duty_date"] == d2["duty_date"] and _times_overlap(d1["start_time"], d1["end_time"], d2["start_time"], d2["end_time"]):
                conflicts.append({"type": "TEACHER_DUTY_CLASH", "duty_id": d1["id"], "message": f"{d1['teacher_name']} has overlapping duties on {d1['duty_date']} ({d1['room_no']} vs {d2['room_no']})."})

    return {
        "exam_id": eid,
        "valid": len(conflicts) == 0,
        "conflict_count": len(conflicts),
        "warning_count": len(warnings),
        "conflicts": conflicts,
        "warnings": warnings,
        "slots_count": len(slots),
    }


def publish_exam_routine(conn: sqlite3.Connection, exam_id: int, body: dict, user: dict, *, ip: str = "") -> dict:
    ensure_exam_mgmt_v2_schema(conn)
    if user.get("role") not in ("super_admin", "principal", "academic"):
        raise PermissionError("Only Principal or Academic In-Charge can validate or publish exam routines.")
    eid = int(exam_id)
    ex = conn.execute("SELECT * FROM erp_exams WHERE id=?", (eid,)).fetchone()
    if not ex:
        raise LookupError("Examination not found.")

    val = validate_exam_routine(conn, eid)
    if not val["valid"]:
        raise ValueError(f"Cannot publish routine with {val['conflict_count']} unresolved conflict(s): {val['conflicts'][0]['message']}")
    if val["slots_count"] == 0:
        raise ValueError("Cannot publish an empty routine. Add subject exam dates first.")

    slots = acad.get_exam_logistics(conn, exam_id=eid)["routine"]
    cur_v = conn.execute("SELECT COALESCE(MAX(version_no), 0) FROM erp_exam_routine_versions WHERE exam_id=?", (eid,)).fetchone()[0] + 1
    notes = str((body or {}).get("notes") or "Published Examination Routine").strip()
    conn.execute(
        "INSERT INTO erp_exam_routine_versions (exam_id, version_no, snapshot_json, notes, published_by) VALUES (?,?,?,?,?)",
        (eid, cur_v, json.dumps(slots), notes, user.get("username", "")),
    )
    conn.execute("UPDATE erp_exams SET routine_status='PUBLISHED' WHERE id=?", (eid,))
    ef.log_audit(conn, user=user, module_code="exams", action="ROUTINE_PUBLISH", entity_type="erp_exams", entity_id=str(eid), summary=f"Published exam routine v{cur_v} ({len(slots)} papers)", ip=ip)
    conn.commit()
    return {"exam_id": eid, "version_no": cur_v, "validation": val, "slots_count": len(slots)}


def list_routine_versions(conn: sqlite3.Connection, exam_id: int) -> list[dict]:
    ensure_exam_mgmt_v2_schema(conn)
    return [
        dict(r)
        for r in conn.execute(
            "SELECT id, exam_id, version_no, notes, published_by, created_at FROM erp_exam_routine_versions WHERE exam_id=? ORDER BY version_no DESC",
            (int(exam_id),),
        ).fetchall()
    ]
