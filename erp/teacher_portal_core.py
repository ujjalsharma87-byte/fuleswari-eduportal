"""Phase 1 of Teacher Login Portal: Migration 032, Server-Verified Identity, Dashboard, Profile & Settings."""

import datetime
import json
import sqlite3

import admin_modules
from . import academics as acad
from . import documents_core as dc
from . import foundation as ef
from . import gunotsav_comm as gc
from . import staff as stf
from . import students as stu

ALLOWED_PERSONAL_PROFILE_FIELDS = {
    "full_name_as",
    "phone",
    "email",
    "blood_group",
    "present_address",
    "permanent_address",
    "district",
    "state",
    "pin_code",
    "emergency_contact",
    "qualification",
    "prof_qualification",
}

FORBIDDEN_OFFICIAL_FIELDS = (
    "designation",
    "employee_code",
    "role",
    "permissions",
    "date_of_joining",
    "date_of_appointment",
    "service_status",
    "staff_category",
    "teacher_id",
    "user_id",
)


def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    return bool(conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone())


def _table_cols(conn: sqlite3.Connection, table: str) -> set[str]:
    if not _table_exists(conn, table):
        return set()
    return {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def ensure_teacher_portal_v2_schema(conn: sqlite3.Connection) -> None:
    """Apply idempotent migration 032_teacher_portal_v2 without altering existing data."""
    from . import portals as pt
    from . import exam_mgmt_core as emc
    pt.ensure_portals_schema(conn)
    stf.md.ensure_master_schema(conn)
    emc.ensure_exam_mgmt_v2_schema(conn)

    if _table_exists(conn, "erp_student_attendance"):
        cols = _table_cols(conn, "erp_student_attendance")
        if "register_status" not in cols:
            conn.execute(
                "ALTER TABLE erp_student_attendance ADD COLUMN register_status TEXT NOT NULL DEFAULT 'SUBMITTED'"
            )

    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS erp_lesson_plans (
            id INTEGER PRIMARY KEY,
            session_id INTEGER NOT NULL REFERENCES academic_sessions(id) ON DELETE CASCADE,
            section_id INTEGER NOT NULL REFERENCES sections(id) ON DELETE CASCADE,
            subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
            teacher_id INTEGER NOT NULL REFERENCES teachers(id) ON DELETE CASCADE,
            chapter TEXT NOT NULL,
            topic TEXT NOT NULL,
            learning_objectives TEXT DEFAULT '',
            methodology TEXT DEFAULT '',
            tlm_materials TEXT DEFAULT '',
            classroom_activities TEXT DEFAULT '',
            assessment_method TEXT DEFAULT '',
            planned_date TEXT DEFAULT '',
            completion_date TEXT DEFAULT '',
            teacher_remarks TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'DRAFT' CHECK (
                status IN ('DRAFT','SUBMITTED','REVIEWED','RETURNED','APPROVED')
            ),
            reviewer_remarks TEXT DEFAULT '',
            reviewed_by TEXT DEFAULT '',
            reviewed_at TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE INDEX IF NOT EXISTS idx_lp_teacher_sec ON erp_lesson_plans(teacher_id, section_id, subject_id);

        CREATE TABLE IF NOT EXISTS erp_classroom_activities (
            id INTEGER PRIMARY KEY,
            session_id INTEGER NOT NULL REFERENCES academic_sessions(id) ON DELETE CASCADE,
            section_id INTEGER NOT NULL REFERENCES sections(id) ON DELETE CASCADE,
            subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
            teacher_id INTEGER NOT NULL REFERENCES teachers(id) ON DELETE CASCADE,
            title TEXT NOT NULL,
            activity_date TEXT NOT NULL,
            description TEXT DEFAULT '',
            student_participation TEXT DEFAULT '',
            learning_outcome TEXT DEFAULT '',
            doc_id INTEGER REFERENCES erp_documents(id) ON DELETE SET NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE INDEX IF NOT EXISTS idx_ca_teacher ON erp_classroom_activities(teacher_id, activity_date);

        CREATE TABLE IF NOT EXISTS erp_student_progress_notes (
            id INTEGER PRIMARY KEY,
            session_id INTEGER NOT NULL REFERENCES academic_sessions(id) ON DELETE CASCADE,
            enrolment_id INTEGER NOT NULL REFERENCES erp_student_enrolments(id) ON DELETE CASCADE,
            section_id INTEGER NOT NULL REFERENCES sections(id) ON DELETE CASCADE,
            subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
            teacher_id INTEGER NOT NULL REFERENCES teachers(id) ON DELETE CASCADE,
            assessment_summary TEXT DEFAULT '',
            learning_progress TEXT NOT NULL DEFAULT 'SATISFACTORY' CHECK (
                learning_progress IN ('EXCELLENT','GOOD','SATISFACTORY','NEEDS_IMPROVEMENT')
            ),
            teacher_remarks TEXT DEFAULT '',
            improvement_notes TEXT DEFAULT '',
            updated_by TEXT DEFAULT '',
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(session_id, enrolment_id, subject_id, teacher_id)
        );

        CREATE TABLE IF NOT EXISTS erp_teacher_preferences (
            user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            notify_notices INTEGER NOT NULL DEFAULT 1,
            notify_leaves INTEGER NOT NULL DEFAULT 1,
            notify_marks INTEGER NOT NULL DEFAULT 1,
            notify_duties INTEGER NOT NULL DEFAULT 1,
            notify_lesson_plans INTEGER NOT NULL DEFAULT 1,
            language_pref TEXT NOT NULL DEFAULT 'en' CHECK (language_pref IN ('en','as')),
            theme_pref TEXT NOT NULL DEFAULT 'system' CHECK (theme_pref IN ('system','light','dark')),
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS erp_teacher_notifications_read (
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            notif_key TEXT NOT NULL,
            read_at TEXT DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (user_id, notif_key)
        );
        """
    )
    conn.execute(
        "INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)",
        ("032_teacher_portal_v2",),
    )
    conn.commit()


def _resolve_teacher_context(conn: sqlite3.Connection, user: dict | None) -> dict:
    """Resolve authenticated user's immutable teacher, staff, class-teacher & assignment context."""
    ensure_teacher_portal_v2_schema(conn)
    if not user or not user.get("id"):
        raise PermissionError("Authentication required.")
    u = conn.execute(
        "SELECT id, username, full_name, role, teacher_id, active FROM users WHERE id=?",
        (int(user["id"]),),
    ).fetchone()
    if not u or not u["active"]:
        raise PermissionError("Your account is deactivated or unavailable.")

    role = str(u["role"] or "")
    tid = u["teacher_id"]
    sp = None
    if tid:
        sp = conn.execute(
            "SELECT * FROM erp_staff_profiles WHERE teacher_id=? AND is_archived=0 LIMIT 1",
            (int(tid),),
        ).fetchone()
    if not sp:
        sp = conn.execute(
            "SELECT * FROM erp_staff_profiles WHERE user_id=? AND is_archived=0 LIMIT 1",
            (int(u["id"]),),
        ).fetchone()
        if sp and sp["teacher_id"] and not tid:
            tid = sp["teacher_id"]

    if not tid:
        raise PermissionError("Teacher account is not linked to an active teacher profile.")

    teacher = conn.execute("SELECT * FROM teachers WHERE id=?", (int(tid),)).fetchone()
    if not teacher:
        raise PermissionError("Linked teacher record was not found.")

    ct_secs = [
        dict(r)
        for r in conn.execute(
            """SELECT s.id AS section_id, s.name AS section_name, c.id AS class_id,
                      c.name AS class_name, c.name || ' - ' || s.name AS section_label
               FROM sections s JOIN classes c ON c.id = s.class_id
               WHERE s.class_teacher_id=? ORDER BY c.id, s.name""",
            (int(tid),),
        ).fetchall()
    ]

    asgs = [
        dict(r)
        for r in conn.execute(
            """SELECT a.id, a.section_id, a.subject_id, a.periods_per_week,
                      c.id AS class_id, c.name AS class_name, s.name AS section_name,
                      c.name || ' - ' || s.name AS section_label,
                      sub.name AS subject_name, sub.code AS subject_code
               FROM assignments a
               JOIN sections s ON s.id = a.section_id
               JOIN classes c ON c.id = s.class_id
               JOIN subjects sub ON sub.id = a.subject_id
               WHERE a.teacher_id=?
               ORDER BY c.id, s.name, sub.name""",
            (int(tid),),
        ).fetchall()
    ]

    # Merge sections where user is Class Teacher even if they have 0 subject lines there
    sec_map = {a["section_id"]: {"section_id": a["section_id"], "section_label": a["section_label"], "class_name": a["class_name"]} for a in asgs}
    for c in ct_secs:
        sec_map.setdefault(c["section_id"], {"section_id": c["section_id"], "section_label": c["section_label"], "class_name": c["class_name"]})

    is_acad_ic = role == "academic" or (
        sp is not None and "academic" in str(sp["additional_duty"] if "additional_duty" in sp.keys() else "").lower()
    ) or ("academic" in str(teacher["department"] or "").lower())

    return {
        "user": dict(u),
        "teacher_id": int(tid),
        "teacher": dict(teacher),
        "staff_id": int(sp["id"]) if sp else None,
        "staff": stf._apply_staff_mask(dict(sp), allow_raw=False) if sp else None,
        "class_teacher_sections": ct_secs,
        "is_class_teacher": bool(ct_secs),
        "is_academic_incharge": bool(is_acad_ic),
        "assignments": asgs,
        "assigned_sections": list(sec_map.values()),
        "assigned_section_ids": set(sec_map.keys()),
        "assigned_subject_pairs": {(a["section_id"], a["subject_id"]) for a in asgs},
        "class_teacher_section_ids": {c["section_id"] for c in ct_secs},
    }


def build_teacher_table_pdf(
    conn: sqlite3.Connection,
    *,
    title: str,
    subtitle: str,
    headers: list[str],
    rows: list[list],
    portrait: bool = False,
    footer_code: str = "TEACHER",
) -> bytes:
    """Shared Fuleswari Girls' HS School letterhead multi-page PDF table generator for Teacher Portal reports."""
    sch = admin_modules.get_school_profile(conn)
    sname = sch.get("school_name", "FULESHWARI GIRLS' HS SCHOOL")
    saddr = sch.get("school_address", "SIVASAGAR, ASSAM")
    max_chars = 88 if portrait else 128
    ncols = max(1, len(headers))
    col_w = max(8, (max_chars - ncols + 1) // ncols)

    def _fit(vals):
        return (" ".join(str(v if v is not None else "")[: max(4, col_w - 1)].ljust(col_w) for v in vals))[:max_chars]

    lines = [
        (13.0, True, sname),
        (9.0, False, saddr),
        (11.0, True, title),
        (8.5, False, subtitle[:max_chars]),
        (8.0, False, "=" * max_chars),
        (8.0, True, _fit(headers)),
        (8.0, False, "-" * max_chars),
    ]
    for r in rows:
        lines.append((8.0, False, _fit(r)))
    if not rows:
        lines.append((9.0, False, "No records found for the selected filter criteria."))
    lines.extend([
        (8.0, False, "=" * max_chars),
        (8.5, False, ""),
        (8.5, True, "Teacher Signature" + (" " * max(8, max_chars - 46)) + "Principal / Head of Institution"),
    ])
    return dc.build_multipage_pdf(lines, portrait=portrait, footer_left=f"{footer_code} | {sname}")


def _load_timings_map(conn: sqlite3.Connection) -> dict[int, dict]:
    row = conn.execute("SELECT value FROM settings WHERE key='timings_json'").fetchone()
    out = {}
    if row and row["value"]:
        try:
            data = json.loads(row["value"])
            for p in data.get("periods") or []:
                no = int(p.get("no") or 0)
                if no:
                    out[no] = {"start": str(p.get("start") or ""), "end": str(p.get("end") or "")}
        except Exception:
            pass
    return out


def _period_time_status(now_hm: str, start: str, end: str) -> str:
    if not start or not end:
        return "SCHEDULED"
    if now_hm < start:
        return "UPCOMING"
    if start <= now_hm <= end:
        return "ONGOING"
    return "COMPLETED"


def get_teacher_dashboard_v2(conn: sqlite3.Connection, user: dict) -> dict:
    """Return personalized Teacher Portal dashboard with 8 live KPIs, today's schedule, duties, tasks & notices."""
    ctx = _resolve_teacher_context(conn, user)
    tid = ctx["teacher_id"]
    sid = ctx["staff_id"]
    act = admin_modules.get_active_session(conn)
    act_sid = act["id"] if act else None
    today = datetime.date.today()
    today_iso = today.isoformat()
    cur_month = today_iso[:7]
    dow = today.weekday()  # Mon=0..Sat=5, Sun=6
    now_hm = datetime.datetime.now().strftime("%H:%M")

    # 1. Published timetable -> today's classes
    from . import timetable_approval as ta
    off_tt = ta.get_official_published_timetable(conn, teacher_id=tid)
    timings = _load_timings_map(conn)
    today_classes = []
    if dow < 6:
        for it in off_tt.get("items") or []:
            if int(it.get("day", -1)) == dow:
                pno = int(it.get("period") or 0)
                tm = timings.get(pno, {"start": "", "end": ""})
                today_classes.append({
                    "period": pno,
                    "section_id": it.get("section_id"),
                    "section_label": it.get("section_label", ""),
                    "subject_name": it.get("subject_name", ""),
                    "room": it.get("room", ""),
                    "start_time": tm.get("start", ""),
                    "end_time": tm.get("end", ""),
                    "status": _period_time_status(now_hm, tm.get("start", ""), tm.get("end", "")),
                })
        today_classes.sort(key=lambda x: x["period"])

    # 2. Personal attendance summary for current month
    from . import teacher_attendance_leave as tal
    att_res = tal.get_teacher_personal_attendance(conn, user, month=cur_month) if sid else {"present_pct": 0.0, "present_count": 0, "counted_working_days": 0}

    # 3. Leave balance total
    leave_balance_days = 0.0
    if sid and act_sid:
        bal = conn.execute(
            "SELECT COALESCE(SUM(allocated_days + carried_forward - used_days), 0) AS rem FROM erp_staff_leave_balances WHERE staff_id=? AND session_id=?",
            (sid, act_sid),
        ).fetchone()
        leave_balance_days = round(float(bal["rem"] or 0), 1) if bal else 0.0

    # 4. Pending Academic Tasks
    pending_tasks = []
    sec_ids = sorted(ctx["assigned_section_ids"])
    if sec_ids and act_sid and dow < 6:
        for sc in ctx["assigned_sections"]:
            cnt_row = conn.execute(
                "SELECT COUNT(*) AS c FROM erp_student_attendance WHERE session_id=? AND section_id=? AND att_date=?",
                (act_sid, sc["section_id"], today_iso),
            ).fetchone()
            enr_cnt = conn.execute(
                "SELECT COUNT(*) AS c FROM erp_student_enrolments WHERE session_id=? AND section_id=? AND enrolment_status='ACTIVE'",
                (act_sid, sc["section_id"]),
            ).fetchone()
            if (enr_cnt["c"] or 0) > 0 and (cnt_row["c"] or 0) == 0:
                pending_tasks.append({
                    "type": "ATTENDANCE",
                    "priority": "HIGH",
                    "title": f"Student Attendance Not Marked: {sc['section_label']}",
                    "detail": f"{enr_cnt['c']} active student(s) pending for {today_iso}",
                    "target_tab": "stu_attendance",
                    "section_id": sc["section_id"],
                })

    # Pending / Returned exam marks papers assigned to teacher
    pair_list = ctx["assignments"]
    seen_papers = set()
    for a in pair_list:
        for es in conn.execute(
            """SELECT es.id, es.submission_status, ex.exam_name, ex.status AS exam_status, ex.id AS exam_id
               FROM erp_exam_subjects es
               JOIN erp_exams ex ON ex.id = es.exam_id
               WHERE es.section_id=? AND es.subject_id=? AND ex.status IN ('ACTIVE','DRAFT')""",
            (a["section_id"], a["subject_id"]),
        ).fetchall():
            if es["id"] in seen_papers:
                continue
            seen_papers.add(es["id"])
            st_sub = str(es["submission_status"] or "DRAFT").upper()
            if st_sub in ("DRAFT", "RETURNED"):
                pending_tasks.append({
                    "type": "MARKS_RETURNED" if st_sub == "RETURNED" else "MARKS_PENDING",
                    "priority": "HIGH" if st_sub == "RETURNED" else "MEDIUM",
                    "title": f"{'Returned' if st_sub == 'RETURNED' else 'Pending'} Marks: {a['subject_name']} ({a['section_label']})",
                    "detail": f"Examination: {es['exam_name']} · Status: {st_sub}",
                    "target_tab": "exams",
                    "exam_id": es["exam_id"],
                })

    # Pending / Returned lesson plans
    for lp in conn.execute(
        """SELECT lp.id, lp.chapter, lp.topic, lp.status, lp.reviewer_remarks,
                  c.name || ' - ' || s.name AS section_label, sub.name AS subject_name
           FROM erp_lesson_plans lp
           JOIN sections s ON s.id = lp.section_id
           JOIN classes c ON c.id = s.class_id
           JOIN subjects sub ON sub.id = lp.subject_id
           WHERE lp.teacher_id=? AND lp.status IN ('DRAFT','RETURNED')
           ORDER BY CASE lp.status WHEN 'RETURNED' THEN 0 ELSE 1 END, lp.id DESC LIMIT 10""",
        (tid,),
    ).fetchall():
        pending_tasks.append({
            "type": "LESSON_PLAN",
            "priority": "HIGH" if lp["status"] == "RETURNED" else "LOW",
            "title": f"Lesson Plan ({lp['status']}): {lp['topic']}",
            "detail": f"{lp['section_label']} · {lp['subject_name']}" + (f" · Note: {lp['reviewer_remarks']}" if lp["reviewer_remarks"] else ""),
            "target_tab": "academics",
        })

    # Pending syllabus units
    for sy in conn.execute(
        """SELECT sp.id, sp.unit_title, sp.status, c.name || ' - ' || s.name AS section_label, sub.name AS subject_name
           FROM erp_syllabus_plans sp
           JOIN sections s ON s.id = sp.section_id
           JOIN classes c ON c.id = s.class_id
           JOIN subjects sub ON sub.id = sp.subject_id
           WHERE sp.teacher_id=? AND sp.status IN ('PENDING','IN_PROGRESS')
           ORDER BY sp.planned_date ASC LIMIT 8""",
        (tid,),
    ).fetchall():
        pending_tasks.append({
            "type": "SYLLABUS",
            "priority": "LOW",
            "title": f"Syllabus Update ({sy['status']}): {sy['unit_title']}",
            "detail": f"{sy['section_label']} · {sy['subject_name']}",
            "target_tab": "academics",
        })

    # 5. Upcoming Duties (Exam Invigilation + Staff Duties + Substitutions)
    upcoming_duties = []
    for ed in conn.execute(
        """SELECT ed.id, ed.duty_date, ed.start_time, ed.end_time, ed.room_no, ed.role_type,
                  ed.duty_status, ex.exam_name
           FROM erp_exam_duties ed
           JOIN erp_exams ex ON ex.id = ed.exam_id
           WHERE ed.teacher_id=? AND ed.duty_date >= ? AND COALESCE(ed.duty_status,'ASSIGNED') != 'EXCUSED'
           ORDER BY ed.duty_date ASC, ed.start_time ASC LIMIT 12""",
        (tid, today_iso),
    ).fetchall():
        upcoming_duties.append({
            "category": "EXAM_INVIGILATION",
            "duty_date": ed["duty_date"],
            "time_window": f"{ed['start_time']} - {ed['end_time']}",
            "title": f"{ed['role_type'].replace('_', ' ').title()} — {ed['exam_name']}",
            "location": ed["room_no"],
            "status": ed["duty_status"] or "ASSIGNED",
        })

    if sid:
        for sd in conn.execute(
            """SELECT id, title AS duty_title, duty_category, start_date, end_date, venue AS location_or_room, status
               FROM erp_staff_duties
               WHERE staff_id=? AND COALESCE(end_date, start_date) >= ? AND status IN ('ASSIGNED','IN_PROGRESS')
               ORDER BY start_date ASC LIMIT 12""",
            (sid, today_iso),
        ).fetchall():
            cat = "ASSEMBLY" if "ASSEMBLY" in str(sd["duty_category"] or "").upper() or "ASSEMBLY" in str(sd["duty_title"] or "").upper() else "SCHOOL_EVENT"
            upcoming_duties.append({
                "category": cat,
                "duty_date": sd["start_date"],
                "time_window": f"Till {sd['end_date']}" if sd["end_date"] and sd["end_date"] != sd["start_date"] else "Full Day",
                "title": sd["duty_title"],
                "location": sd["location_or_room"] or "School Campus",
                "status": sd["status"],
            })

    for sb in conn.execute(
        """SELECT ts.sub_date, ts.period, ts.reason, ts.status,
                  c.name || ' - ' || s.name AS section_label,
                  COALESCE(ot.name, 'Teacher') AS original_teacher_name
           FROM erp_timetable_substitutions ts
           LEFT JOIN sections s ON s.id = ts.section_id
           LEFT JOIN classes c ON c.id = s.class_id
           LEFT JOIN teachers ot ON ot.id = ts.original_teacher_id
           WHERE ts.substitute_teacher_id=? AND ts.sub_date >= ? AND COALESCE(ts.status,'ASSIGNED') != 'CANCELLED'
           ORDER BY ts.sub_date ASC, ts.period ASC LIMIT 10""",
        (tid, today_iso),
    ).fetchall():
        upcoming_duties.append({
            "category": "SUBSTITUTION",
            "duty_date": sb["sub_date"],
            "time_window": f"Period {sb['period']}",
            "title": f"Substitution in {sb['section_label']} (for {sb['original_teacher_name']})",
            "location": sb["section_label"] or "",
            "status": sb["status"],
        })

    # 6. Notices & Unread count
    notices = gc.list_announcements(conn, user, include_drafts=False)
    unread_notices = [n for n in notices if not n.get("is_acknowledged")]

    # 7. Academic Overview + Syllabus completion percentage
    syl_rows = conn.execute(
        """SELECT COUNT(*) AS total_units,
                  COALESCE(SUM(CASE WHEN status='COMPLETED' THEN 1 ELSE 0 END), 0) AS completed_units,
                  COALESCE(SUM(planned_periods), 0) AS planned_periods,
                  COALESCE(SUM(completed_periods), 0) AS completed_periods
           FROM erp_syllabus_plans WHERE teacher_id=? AND (? IS NULL OR session_id=?)""",
        (tid, act_sid, act_sid),
    ).fetchone()
    tot_units = int(syl_rows["total_units"] or 0)
    comp_units = int(syl_rows["completed_units"] or 0)
    syl_pct = round(100.0 * comp_units / tot_units, 1) if tot_units else 0.0

    # Upcoming exam schedule for assigned subjects
    upcoming_exams = []
    if ctx["assignments"]:
        for ex in conn.execute(
            """SELECT DISTINCT ex.id, ex.exam_name, ex.exam_type, ex.start_date, ex.end_date, ex.status
               FROM erp_exams ex
               JOIN erp_exam_subjects es ON es.exam_id = ex.id
               JOIN assignments a ON a.section_id = es.section_id AND a.subject_id = es.subject_id
               WHERE a.teacher_id=? AND (? IS NULL OR ex.session_id=?)
               ORDER BY ex.start_date DESC LIMIT 6""",
            (tid, act_sid, act_sid),
        ).fetchall():
            upcoming_exams.append(dict(ex))

    unique_subjects = sorted({a["subject_id"] for a in ctx["assignments"]})
    kpis = {
        "my_classes": len(ctx["assigned_sections"]),
        "my_subjects": len(unique_subjects),
        "today_classes": len(today_classes),
        "my_attendance_pct": att_res.get("present_pct", 0.0),
        "my_leave_balance": leave_balance_days,
        "pending_tasks": len(pending_tasks),
        "upcoming_duties": len(upcoming_duties),
        "unread_notices": len(unread_notices),
    }

    return {
        "school_name": "Fuleswari Girls' HS School, Sivasagar",
        "active_session": act,
        "today_date": today_iso,
        "identity": {
            "user_id": ctx["user"]["id"],
            "username": ctx["user"]["username"],
            "role": ctx["user"]["role"],
            "teacher_id": tid,
            "staff_id": sid,
            "full_name": ctx["teacher"]["name"] or (ctx["staff"] or {}).get("full_name") or "",
            "official_teacher_name": ctx["teacher"]["name"] or "",
            "employee_code": (ctx["staff"] or {}).get("employee_code") or "",
            "designation": (ctx["staff"] or {}).get("designation") or "Assistant Teacher",
            "department": (ctx["staff"] or {}).get("department") or ctx["teacher"].get("department") or "",
            "subject": (ctx["staff"] or {}).get("specialization_subject") or "",
            "photo_doc_id": (ctx["staff"] or {}).get("photo_doc_id"),
            "is_class_teacher": ctx["is_class_teacher"],
            "class_teacher_sections": ctx["class_teacher_sections"],
            "is_academic_incharge": ctx["is_academic_incharge"],
        },
        "kpis": kpis,
        "today_timetable": today_classes,
        "upcoming_duties": upcoming_duties[:12],
        "pending_tasks": pending_tasks[:15],
        "recent_notices": notices[:8],
        "academic_overview": {
            "assigned_sections": ctx["assigned_sections"],
            "assignments": ctx["assignments"],
            "syllabus_total_units": tot_units,
            "syllabus_completed_units": comp_units,
            "syllabus_completion_pct": syl_pct,
            "upcoming_exams": upcoming_exams,
        },
    }


def get_teacher_profile_v2(conn: sqlite3.Connection, user: dict) -> dict:
    ctx = _resolve_teacher_context(conn, user)
    sp = ctx["staff"] or {}
    tc = ctx["teacher"]
    corr = stf.list_personal_correction_requests(conn, actor_user=user).get("items", [])
    return {
        "user": {
            "id": ctx["user"]["id"],
            "username": ctx["user"]["username"],
            "role": ctx["user"]["role"],
            "active": ctx["user"]["active"],
        },
        "profile": {
            "teacher_id": ctx["teacher_id"],
            "staff_id": ctx["staff_id"],
            "username": ctx["user"]["username"],
            "full_name": tc.get("name") or sp.get("full_name") or "",
            "full_name_as": sp.get("full_name_as") or "",
            "employee_code": sp.get("employee_code") or "",
            "designation": sp.get("designation") or "Teacher",
            "department": sp.get("department") or tc.get("department") or "",
            "specialization_subject": sp.get("specialization_subject") or "",
            "date_of_joining": sp.get("date_of_joining") or "",
            "date_of_birth": sp.get("date_of_birth") or "",
            "phone": sp.get("phone") or tc.get("phone") or "",
            "email": sp.get("email") or tc.get("email") or "",
            "blood_group": sp.get("blood_group") or "",
            "present_address": sp.get("present_address") or sp.get("address") or "",
            "permanent_address": sp.get("permanent_address") or "",
            "district": sp.get("district") or "",
            "state": sp.get("state") or "",
            "pin_code": sp.get("pin_code") or "",
            "emergency_contact": sp.get("emergency_contact") or "",
            "qualification": sp.get("qualification") or tc.get("qualification") or "",
            "prof_qualification": sp.get("prof_qualification") or "",
            "photo_doc_id": sp.get("photo_doc_id"),
            "service_status": sp.get("service_status") or "ACTIVE",
            "is_class_teacher": ctx["is_class_teacher"],
            "class_teacher_sections": ctx["class_teacher_sections"],
            "is_academic_incharge": ctx["is_academic_incharge"],
        },
        "assignments": ctx["assignments"],
        "correction_requests": corr,
    }


def update_teacher_permitted_profile(conn: sqlite3.Connection, body: dict, user: dict, *, ip: str = "") -> dict:
    """Allow teacher to update ONLY whitelisted personal details (official fields strictly rejected)."""
    ctx = _resolve_teacher_context(conn, user)
    b = body or {}
    for bad in FORBIDDEN_OFFICIAL_FIELDS:
        if bad in b and b[bad] not in (None, ""):
            raise PermissionError(f"Field '{bad}' is controlled by school administration and cannot be modified by teachers.")

    updates = {}
    for k in ALLOWED_PERSONAL_PROFILE_FIELDS:
        if k in b and b[k] is not None:
            updates[k] = str(b[k]).strip()
    if not updates:
        raise ValueError("Please provide at least one permitted personal detail to update.")
    stf._validate_staff_inputs(updates)

    uname = ctx["user"]["username"]
    if ctx["staff_id"]:
        sets = [f"{k}=?" for k in updates]
        vals = list(updates.values())
        if "present_address" in updates:
            sets.append("address=?")
            vals.append(updates["present_address"])
        sets.extend(["updated_by=?", "updated_at=CURRENT_TIMESTAMP"])
        vals.extend([uname, ctx["staff_id"]])
        conn.execute(f"UPDATE erp_staff_profiles SET {', '.join(sets)} WHERE id=?", tuple(vals))

    t_sets, t_vals = [], []
    if "phone" in updates:
        t_sets.append("phone=?")
        t_vals.append(updates["phone"] or None)
    if "email" in updates:
        t_sets.append("email=?")
        t_vals.append(updates["email"] or None)
    if t_sets:
        t_vals.append(ctx["teacher_id"])
        conn.execute(f"UPDATE teachers SET {', '.join(t_sets)} WHERE id=?", tuple(t_vals))

    ef.log_audit(
        conn,
        user=user,
        module_code="portals",
        action="TEACHER_PROFILE_SELF_UPDATE",
        entity_type="teachers",
        entity_id=str(ctx["teacher_id"]),
        summary=f"Teacher updated personal fields: {', '.join(sorted(updates.keys()))}",
        after=updates,
        ip=ip,
    )
    conn.commit()
    return get_teacher_profile_v2(conn, user)


def upload_teacher_own_photo(conn: sqlite3.Connection, filename: str, raw: bytes, user: dict, *, ip: str = "") -> dict:
    ctx = _resolve_teacher_context(conn, user)
    if not ctx["staff_id"]:
        raise LookupError("No staff profile is linked to your teacher account.")
    return stf.upload_staff_photo(conn, ctx["staff_id"], filename, raw, user, ip=ip)


def get_teacher_own_photo(conn: sqlite3.Connection, user: dict) -> tuple[dict, bytes]:
    ctx = _resolve_teacher_context(conn, user)
    doc_id = (ctx["staff"] or {}).get("photo_doc_id")
    if not doc_id:
        raise LookupError("No profile photo uploaded.")
    raw, fname, mime = stu.read_vault_document(conn, int(doc_id), expected_module="staff", actor_user=user)
    return {"original_name": fname, "mime_type": mime}, raw


def get_teacher_preferences(conn: sqlite3.Connection, user: dict) -> dict:
    ctx = _resolve_teacher_context(conn, user)
    row = conn.execute("SELECT * FROM erp_teacher_preferences WHERE user_id=?", (ctx["user"]["id"],)).fetchone()
    if not row:
        return {
            "user_id": ctx["user"]["id"],
            "notify_notices": 1,
            "notify_leaves": 1,
            "notify_marks": 1,
            "notify_duties": 1,
            "notify_lesson_plans": 1,
            "language_pref": "en",
            "theme_pref": "system",
        }
    return dict(row)


def save_teacher_preferences(conn: sqlite3.Connection, body: dict, user: dict, *, ip: str = "") -> dict:
    ctx = _resolve_teacher_context(conn, user)
    b = body or {}
    lang = str(b.get("language_pref") or "en").strip().lower()
    if lang not in ("en", "as"):
        raise ValueError("language_pref must be 'en' or 'as'.")
    theme = str(b.get("theme_pref") or "system").strip().lower()
    if theme not in ("system", "light", "dark"):
        raise ValueError("theme_pref must be 'system', 'light', or 'dark'.")

    vals = (
        ctx["user"]["id"],
        1 if b.get("notify_notices", True) else 0,
        1 if b.get("notify_leaves", True) else 0,
        1 if b.get("notify_marks", True) else 0,
        1 if b.get("notify_duties", True) else 0,
        1 if b.get("notify_lesson_plans", True) else 0,
        lang,
        theme,
    )
    conn.execute(
        """INSERT INTO erp_teacher_preferences
           (user_id, notify_notices, notify_leaves, notify_marks, notify_duties, notify_lesson_plans, language_pref, theme_pref)
           VALUES (?,?,?,?,?,?,?,?)
           ON CONFLICT(user_id) DO UPDATE SET
             notify_notices=excluded.notify_notices,
             notify_leaves=excluded.notify_leaves,
             notify_marks=excluded.notify_marks,
             notify_duties=excluded.notify_duties,
             notify_lesson_plans=excluded.notify_lesson_plans,
             language_pref=excluded.language_pref,
             theme_pref=excluded.theme_pref,
             updated_at=CURRENT_TIMESTAMP""",
        vals,
    )
    ef.log_audit(
        conn, user=user, module_code="portals", action="TEACHER_PREFS_UPDATE",
        entity_type="erp_teacher_preferences", entity_id=str(ctx["user"]["id"]),
        summary=f"Updated teacher preferences (lang={lang}, theme={theme})", ip=ip,
    )
    conn.commit()
    return get_teacher_preferences(conn, user)
