"""Modules O, P & Q: Student Portal (ERP-011), Teacher Portal (ERP-013) & Parent Portal (ERP-012)."""

import sqlite3

import admin_modules
from . import academics as acad
from . import foundation as ef
from . import gunotsav_comm as gc


def ensure_portals_schema(conn: sqlite3.Connection) -> None:
    """Apply idempotent migration 010_erp_portals without altering existing tables."""
    gc.ensure_gunotsav_comm_schema(conn)
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS erp_student_accounts (
            id INTEGER PRIMARY KEY,
            user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
            student_id INTEGER NOT NULL UNIQUE REFERENCES erp_student_profiles(id) ON DELETE CASCADE,
            linked_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
            linked_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS erp_learning_materials (
            id INTEGER PRIMARY KEY,
            session_id INTEGER NOT NULL REFERENCES academic_sessions(id) ON DELETE CASCADE,
            section_id INTEGER NOT NULL REFERENCES sections(id) ON DELETE CASCADE,
            subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
            teacher_id INTEGER REFERENCES teachers(id) ON DELETE SET NULL,
            title TEXT NOT NULL,
            description TEXT DEFAULT '',
            material_type TEXT NOT NULL DEFAULT 'NOTES' CHECK (
                material_type IN ('NOTES','WORKSHEET','SYLLABUS_GUIDE','LAB_MANUAL','LINK')
            ),
            resource_url TEXT DEFAULT '',
            doc_id INTEGER REFERENCES erp_documents(id) ON DELETE SET NULL,
            published_by TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS erp_parent_teacher_messages (
            id INTEGER PRIMARY KEY,
            student_id INTEGER NOT NULL REFERENCES erp_student_profiles(id) ON DELETE CASCADE,
            guardian_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            teacher_id INTEGER NOT NULL REFERENCES teachers(id) ON DELETE CASCADE,
            sender_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            sender_role TEXT NOT NULL CHECK (sender_role IN ('parent','teacher','principal')),
            subject TEXT NOT NULL,
            message_text TEXT NOT NULL,
            is_read INTEGER NOT NULL DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE INDEX IF NOT EXISTS idx_mat_sec_sub ON erp_learning_materials(section_id, subject_id);
        CREATE INDEX IF NOT EXISTS idx_ptm_lookup ON erp_parent_teacher_messages(student_id, guardian_user_id, teacher_id);
    """)
    conn.execute(
        "INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)",
        ("010_erp_portals",),
    )
    conn.commit()


# --------------------------------------------------------------------------- Admin Account Linking
def list_portal_links(conn: sqlite3.Connection) -> dict:
    ensure_portals_schema(conn)
    stu_links = [
        dict(r)
        for r in conn.execute(
            """SELECT sa.id, sa.user_id, sa.student_id, sa.linked_at,
                      u.username, u.full_name AS user_full_name,
                      sp.student_uid, sp.full_name AS student_name
               FROM erp_student_accounts sa
               JOIN users u ON u.id = sa.user_id
               JOIN erp_student_profiles sp ON sp.id = sa.student_id
               ORDER BY sp.full_name"""
        ).fetchall()
    ]
    par_links = [
        dict(r)
        for r in conn.execute(
            """SELECT sg.id, g.user_id, g.id AS guardian_id, sg.student_id, sg.relation, sg.is_primary, sg.is_verified,
                      u.username, u.full_name AS parent_name,
                      sp.student_uid, sp.full_name AS student_name
               FROM erp_student_guardians sg
               JOIN erp_guardians g ON g.id = sg.guardian_id
               JOIN erp_student_profiles sp ON sp.id = sg.student_id
               LEFT JOIN users u ON u.id = g.user_id
               ORDER BY sp.full_name"""
        ).fetchall()
    ]
    stu_users = [
        dict(r)
        for r in conn.execute(
            "SELECT id, username, full_name FROM users WHERE role='student' AND active=1 ORDER BY full_name"
        ).fetchall()
    ]
    par_users = [
        dict(r)
        for r in conn.execute(
            "SELECT id, username, full_name FROM users WHERE role='parent' AND active=1 ORDER BY full_name"
        ).fetchall()
    ]
    students = [
        dict(r)
        for r in conn.execute(
            "SELECT id, student_uid, full_name FROM erp_student_profiles WHERE is_archived=0 AND status='ACTIVE' ORDER BY full_name"
        ).fetchall()
    ]
    return {
        "student_links": stu_links,
        "parent_links": par_links,
        "student_users": stu_users,
        "parent_users": par_users,
        "students": students,
    }


def link_student_account(conn: sqlite3.Connection, data: dict, user: dict, *, ip: str = "") -> dict:
    ensure_portals_schema(conn)
    uid = int(data.get("user_id") or 0)
    if data.get("unlink"):
        conn.execute("DELETE FROM erp_student_accounts WHERE user_id=?", (uid,))
        ef.log_audit(
            conn,
            user=user,
            module_code="portals",
            action="edit",
            entity_type="student_account_link",
            entity_id=str(uid),
            summary=f"Unlinked student user #{uid}",
            ip=ip,
        )
        conn.commit()
        return {"unlinked": True, "user_id": uid}

    sid = int(data.get("student_id") or 0)
    u = conn.execute("SELECT id, role, username FROM users WHERE id=?", (uid,)).fetchone()
    if not u or u["role"] != "student":
        raise ValueError("Target user must exist with role 'student'.")
    sp = conn.execute("SELECT id, student_uid, full_name FROM erp_student_profiles WHERE id=?", (sid,)).fetchone()
    if not sp:
        raise ValueError("Student profile not found.")

    conn.execute("DELETE FROM erp_student_accounts WHERE user_id=? OR student_id=?", (uid, sid))
    conn.execute(
        "INSERT INTO erp_student_accounts (user_id, student_id, linked_by) VALUES (?,?,?)",
        (uid, sid, user.get("id")),
    )
    row = dict(conn.execute("SELECT * FROM erp_student_accounts WHERE user_id=?", (uid,)).fetchone())
    ef.log_audit(
        conn,
        user=user,
        module_code="portals",
        action="edit",
        entity_type="student_account_link",
        entity_id=str(row["id"]),
        summary=f"Linked student account @{u['username']} to {sp['student_uid']} ({sp['full_name']})",
        after=row,
        ip=ip,
    )
    conn.commit()
    return row


def link_parent_child(conn: sqlite3.Connection, data: dict, user: dict, *, ip: str = "") -> dict:
    ensure_portals_schema(conn)
    uid = int(data.get("user_id") or 0)
    sid = int(data.get("student_id") or 0)
    u = conn.execute("SELECT id, role, username, full_name FROM users WHERE id=?", (uid,)).fetchone()
    if not u or u["role"] != "parent":
        raise ValueError("Target user must exist with role 'parent'.")
    sp = conn.execute("SELECT id, student_uid, full_name FROM erp_student_profiles WHERE id=?", (sid,)).fetchone()
    if not sp:
        raise ValueError("Student profile not found.")

    relation = str(data.get("relation") or "Guardian").strip()
    is_verified = 1 if data.get("is_verified", True) not in (False, 0, "0", "false") else 0
    is_primary = 1 if data.get("is_primary", True) not in (False, 0, "0", "false") else 0

    g = conn.execute("SELECT id FROM erp_guardians WHERE user_id=?", (uid,)).fetchone()
    if g:
        gid = g["id"]
    else:
        cur = conn.execute(
            "INSERT INTO erp_guardians (full_name, relation, user_id) VALUES (?,?,?)",
            (u["full_name"], relation, uid),
        )
        gid = cur.lastrowid

    conn.execute(
        """INSERT INTO erp_student_guardians (student_id, guardian_id, relation, is_primary, is_verified)
           VALUES (?,?,?,?,?)
           ON CONFLICT(student_id, guardian_id) DO UPDATE SET
             relation=excluded.relation, is_primary=excluded.is_primary, is_verified=excluded.is_verified""",
        (sid, gid, relation, is_primary, is_verified),
    )
    row = dict(
        conn.execute(
            "SELECT * FROM erp_student_guardians WHERE student_id=? AND guardian_id=?",
            (sid, gid),
        ).fetchone()
    )
    ef.log_audit(
        conn,
        user=user,
        module_code="portals",
        action="edit",
        entity_type="parent_child_link",
        entity_id=str(row["id"]),
        summary=f"Linked parent @{u['username']} to {sp['student_uid']} ({relation}, verified={is_verified})",
        after=row,
        ip=ip,
    )
    conn.commit()
    return row


# --------------------------------------------------------------------------- Shared Scoped Bundle
def _section_timetable(conn: sqlite3.Connection, section_id: int | None) -> list:
    if not section_id:
        return []
    from . import timetable_approval as ta
    off = ta.get_official_published_timetable(conn, section_id=int(section_id))
    return [
        {
            "day": it["day"],
            "period": it["period"],
            "subject_name": it["subject_name"],
            "subject_code": it["subject_code"],
            "teacher_name": it["teacher_name"],
            "room": it["room"],
        }
        for it in off["items"]
    ]


def _student_portal_bundle(conn: sqlite3.Connection, student_id: int, user: dict) -> dict:
    prof = conn.execute(
        """SELECT id, student_uid, registration_no, full_name, gender, admission_date, admission_class, status
           FROM erp_student_profiles WHERE id=?""",
        (int(student_id),),
    ).fetchone()
    if not prof:
        raise LookupError("Student profile not found.")

    act = admin_modules.get_active_session(conn)
    act_sid = act["id"] if act else None
    enrol = conn.execute(
        """SELECT e.*, s.name AS section_name, c.name AS class_name,
                  c.name || ' - ' || s.name AS section_label, sess.session_name
           FROM erp_student_enrolments e
           JOIN sections s ON s.id = e.section_id
           JOIN classes c ON c.id = e.class_id
           JOIN academic_sessions sess ON sess.id = e.session_id
           WHERE e.student_id=? AND e.enrolment_status='ACTIVE'
           ORDER BY (e.session_id = ?) DESC, e.id DESC LIMIT 1""",
        (int(student_id), act_sid or 0),
    ).fetchone()
    enrol_d = dict(enrol) if enrol else None
    sec_id = enrol_d["section_id"] if enrol_d else None
    enrol_id = enrol_d["id"] if enrol_d else None
    sess_id = enrol_d["session_id"] if enrol_d else act_sid

    timetable = _section_timetable(conn, sec_id)

    att_rows = [
        dict(r)
        for r in conn.execute(
            """SELECT att_date, status, remarks
               FROM erp_student_attendance
               WHERE student_id=? AND (? IS NULL OR session_id=?)
               ORDER BY att_date DESC LIMIT 45""",
            (int(student_id), sess_id, sess_id),
        ).fetchall()
    ]
    att_agg = conn.execute(
        """SELECT COUNT(*) AS marked,
                  COALESCE(SUM(CASE WHEN status IN ('PRESENT','LATE') THEN 1 ELSE 0 END), 0) AS present,
                  COALESCE(SUM(CASE WHEN status='ABSENT' THEN 1 ELSE 0 END), 0) AS absent
           FROM erp_student_attendance
           WHERE student_id=? AND (? IS NULL OR session_id=?)""",
        (int(student_id), sess_id, sess_id),
    ).fetchone()
    marked = int(att_agg["marked"] or 0)
    present = int(att_agg["present"] or 0)
    att_summary = {
        "marked_days": marked,
        "present_days": present,
        "absent_days": int(att_agg["absent"] or 0),
        "attendance_pct": round(100.0 * present / marked, 1) if marked else 0.0,
    }

    exam_schedule = []
    if sec_id:
        exam_schedule = [
            dict(r)
            for r in conn.execute(
                """SELECT ex.id AS exam_id, ex.exam_name, ex.exam_type, ex.start_date, ex.status AS exam_status,
                          es.exam_date, es.max_total, es.pass_marks, sub.name AS subject_name
                   FROM erp_exam_subjects es
                   JOIN erp_exams ex ON ex.id = es.exam_id
                   JOIN subjects sub ON sub.id = es.subject_id
                   WHERE es.section_id=? AND ex.status != 'DRAFT'
                   ORDER BY es.exam_date, sub.name""",
                (sec_id,),
            ).fetchall()
        ]

    published_results = []
    if enrol_id:
        for ex in conn.execute(
            """SELECT DISTINCT ex.id, ex.exam_name, ex.exam_type, ex.published_at
               FROM erp_exams ex
               JOIN erp_exam_marks m ON m.exam_id = ex.id
               WHERE m.enrolment_id=? AND ex.status='PUBLISHED'
               ORDER BY ex.id DESC""",
            (enrol_id,),
        ).fetchall():
            marks = [
                dict(m)
                for m in conn.execute(
                    """SELECT sub.name AS subject_name, m.theory_marks, m.practical_marks,
                              m.internal_marks, m.total_marks, es.max_total, m.grade, m.passed, m.status
                       FROM erp_exam_marks m
                       JOIN erp_exam_subjects es ON es.id = m.exam_subject_id
                       JOIN subjects sub ON sub.id = es.subject_id
                       WHERE m.exam_id=? AND m.enrolment_id=?
                       ORDER BY sub.name""",
                    (ex["id"], enrol_id),
                ).fetchall()
            ]
            gtot = round(sum(float(x["total_marks"] or 0) for x in marks), 2)
            gmax = round(sum(float(x["max_total"] or 0) for x in marks), 2)
            published_results.append({
                "exam_id": ex["id"],
                "exam_name": ex["exam_name"],
                "exam_type": ex["exam_type"],
                "published_at": ex["published_at"],
                "grand_total": gtot,
                "grand_max": gmax,
                "percentage": round(100.0 * gtot / gmax, 2) if gmax else 0.0,
                "subjects": marks,
            })

    homework = []
    materials = []
    if sec_id:
        homework = [
            dict(r)
            for r in conn.execute(
                """SELECT hw.id, hw.item_type, hw.title, hw.instructions, hw.assigned_date, hw.due_date, hw.max_marks,
                          sub.name AS subject_name, t.name AS teacher_name
                   FROM erp_homework_items hw
                   JOIN subjects sub ON sub.id = hw.subject_id
                   LEFT JOIN teachers t ON t.id = hw.teacher_id
                   WHERE hw.section_id=? AND hw.status='ACTIVE'
                   ORDER BY hw.assigned_date DESC LIMIT 30""",
                (sec_id,),
            ).fetchall()
        ]
        materials = [
            dict(r)
            for r in conn.execute(
                """SELECT lm.id, lm.title, lm.description, lm.material_type, lm.resource_url, lm.doc_id,
                          lm.created_at, sub.name AS subject_name, t.name AS teacher_name,
                          d.original_name AS file_name
                   FROM erp_learning_materials lm
                   JOIN subjects sub ON sub.id = lm.subject_id
                   LEFT JOIN teachers t ON t.id = lm.teacher_id
                   LEFT JOIN erp_documents d ON d.id = lm.doc_id
                   WHERE lm.section_id=?
                   ORDER BY lm.id DESC LIMIT 40""",
                (sec_id,),
            ).fetchall()
        ]

    library_loans = [
        dict(r)
        for r in conn.execute(
            """SELECT i.id, b.accession_no, b.title, i.issue_date, i.due_date, i.return_date, i.status
               FROM erp_library_issues i
               JOIN erp_library_books b ON b.id = i.book_id
               WHERE i.student_id=?
               ORDER BY i.id DESC LIMIT 20""",
            (int(student_id),),
        ).fetchall()
    ]

    announcements = gc.list_announcements(conn, user, include_drafts=False)
    return {
        "student": dict(prof),
        "enrolment": enrol_d,
        "timetable": timetable,
        "attendance_summary": att_summary,
        "attendance_recent": att_rows,
        "exam_schedule": exam_schedule,
        "published_results": published_results,
        "homework": homework,
        "materials": materials,
        "library_loans": library_loans,
        "announcements": announcements,
    }


# --------------------------------------------------------------------------- Module O: Student Portal (ERP-011)
def get_student_portal_overview(conn: sqlite3.Connection, user: dict) -> dict:
    ensure_portals_schema(conn)
    link = conn.execute("SELECT student_id FROM erp_student_accounts WHERE user_id=?", (user["id"],)).fetchone()
    if not link:
        return {
            "linked": False,
            "message": "Your student account is not yet linked to an active student profile. Please contact the School Office.",
        }
    return {"linked": True, **_student_portal_bundle(conn, link["student_id"], user)}


def export_student_own_report_card_pdf(conn: sqlite3.Connection, user: dict, exam_id: int) -> tuple[bytes, str]:
    ensure_portals_schema(conn)
    link = conn.execute("SELECT student_id FROM erp_student_accounts WHERE user_id=?", (user["id"],)).fetchone()
    if not link:
        raise PermissionError("Student account is not linked to a student profile.")
    ex = conn.execute("SELECT id, session_id, status FROM erp_exams WHERE id=?", (int(exam_id),)).fetchone()
    if not ex:
        raise LookupError("Exam not found.")
    if ex["status"] != "PUBLISHED":
        raise PermissionError("Results are not published yet.")
    enrol = conn.execute(
        "SELECT id FROM erp_student_enrolments WHERE student_id=? AND session_id=?",
        (link["student_id"], ex["session_id"]),
    ).fetchone()
    if not enrol:
        raise LookupError("No enrolment found for you in this exam's session.")
    return acad.export_report_card_pdf(conn, exam_id=int(exam_id), enrolment_id=enrol["id"])


# --------------------------------------------------------------------------- Module Q: Parent Portal (ERP-012)
def get_verified_children(conn: sqlite3.Connection, parent_user_id: int) -> list:
    return [
        dict(r)
        for r in conn.execute(
            """SELECT sp.id AS student_id, sp.student_uid, sp.full_name, sg.relation, sg.is_primary,
                      e.section_id, c.name || ' - ' || s.name AS section_label, e.roll_no
               FROM erp_guardians g
               JOIN erp_student_guardians sg ON sg.guardian_id = g.id
               JOIN erp_student_profiles sp ON sp.id = sg.student_id
               LEFT JOIN erp_student_enrolments e ON e.student_id = sp.id AND e.enrolment_status='ACTIVE'
               LEFT JOIN sections s ON s.id = e.section_id
               LEFT JOIN classes c ON c.id = s.class_id
               WHERE g.user_id=? AND sg.is_verified=1
               ORDER BY sg.is_primary DESC, sp.full_name""",
            (int(parent_user_id),),
        ).fetchall()
    ]


def get_parent_portal_overview(conn: sqlite3.Connection, user: dict, *, student_id=None) -> dict:
    ensure_portals_schema(conn)
    children = get_verified_children(conn, user["id"])
    child_ids = {c["student_id"] for c in children}
    if student_id is not None and int(student_id) not in child_ids:
        raise PermissionError("Access denied: you are not a verified guardian for the requested student.")
    if not children:
        return {
            "linked": False,
            "children": [],
            "message": "No verified child profiles are linked to your parent account yet.",
        }

    sel_id = int(student_id) if student_id is not None else children[0]["student_id"]
    bundle = _student_portal_bundle(conn, sel_id, user)
    sec_id = (bundle.get("enrolment") or {}).get("section_id")
    section_teachers = []
    if sec_id:
        section_teachers = [
            dict(r)
            for r in conn.execute(
                """SELECT DISTINCT t.id AS teacher_id, t.name AS teacher_name, sub.name AS subject_name
                   FROM assignments a
                   JOIN teachers t ON t.id = a.teacher_id
                   JOIN subjects sub ON sub.id = a.subject_id
                   WHERE a.section_id=?
                   ORDER BY t.name""",
                (sec_id,),
            ).fetchall()
        ]
    messages = [
        dict(r)
        for r in conn.execute(
            """SELECT m.*, t.name AS teacher_name
               FROM erp_parent_teacher_messages m
               JOIN teachers t ON t.id = m.teacher_id
               WHERE m.guardian_user_id=? AND m.student_id=?
               ORDER BY m.id DESC LIMIT 50""",
            (user["id"], sel_id),
        ).fetchall()
    ]
    return {
        "linked": True,
        "children": children,
        "selected_student_id": sel_id,
        "section_teachers": section_teachers,
        "messages": messages,
        **bundle,
    }


def export_parent_child_report_card_pdf(conn: sqlite3.Connection, user: dict, student_id: int, exam_id: int) -> tuple[bytes, str]:
    ensure_portals_schema(conn)
    child_ids = {c["student_id"] for c in get_verified_children(conn, user["id"])}
    if int(student_id) not in child_ids:
        raise PermissionError("Access denied: you are not a verified guardian for this child.")
    ex = conn.execute("SELECT id, session_id, status FROM erp_exams WHERE id=?", (int(exam_id),)).fetchone()
    if not ex:
        raise LookupError("Exam not found.")
    if ex["status"] != "PUBLISHED":
        raise PermissionError("Results are not published yet.")
    enrol = conn.execute(
        "SELECT id FROM erp_student_enrolments WHERE student_id=? AND session_id=?",
        (int(student_id), ex["session_id"]),
    ).fetchone()
    if not enrol:
        raise LookupError("No enrolment found for child in this exam's session.")
    return acad.export_report_card_pdf(conn, exam_id=int(exam_id), enrolment_id=enrol["id"])


# --------------------------------------------------------------------------- Module P: Teacher Portal (ERP-013)
def get_teacher_portal_overview(conn: sqlite3.Connection, user: dict) -> dict:
    ensure_portals_schema(conn)
    tid = user.get("teacher_id")
    if not tid:
        raise PermissionError("Teacher account is not linked to a teacher profile.")
    teacher = conn.execute("SELECT * FROM teachers WHERE id=?", (tid,)).fetchone()
    staff = conn.execute("SELECT * FROM erp_staff_profiles WHERE teacher_id=?", (tid,)).fetchone()
    assignments = [
        dict(r)
        for r in conn.execute(
            """SELECT a.id, a.section_id, a.subject_id, a.periods_per_week,
                      c.name || ' - ' || s.name AS section_label,
                      sub.name AS subject_name, sub.code AS subject_code
               FROM assignments a
               JOIN sections s ON s.id = a.section_id
               JOIN classes c ON c.id = s.class_id
               JOIN subjects sub ON sub.id = a.subject_id
               WHERE a.teacher_id=?
               ORDER BY c.id, s.name, sub.name""",
            (tid,),
        ).fetchall()
    ]
    from . import timetable_approval as ta
    off_tt = ta.get_official_published_timetable(conn, teacher_id=tid)
    timetable = [
        {
            "day": it["day"],
            "period": it["period"],
            "section_id": it["section_id"],
            "section_label": it["section_label"],
            "subject_name": it["subject_name"],
            "room": it["room"],
        }
        for it in off_tt["items"]
    ]
    substitutions = [
        dict(r)
        for r in conn.execute(
            """SELECT sub_date, period, reason, status, section_id
               FROM erp_timetable_substitutions
               WHERE substitute_teacher_id=? OR original_teacher_id=?
               ORDER BY sub_date DESC LIMIT 20""",
            (tid, tid),
        ).fetchall()
    ]
    sec_ids = sorted({a["section_id"] for a in assignments})
    homework = []
    materials = []
    if sec_ids:
        ph = ",".join("?" * len(sec_ids))
        homework = [
            dict(r)
            for r in conn.execute(
                f"""SELECT hw.id, hw.title, hw.item_type, hw.due_date, sub.name AS subject_name,
                           c.name || ' - ' || s.name AS section_label
                    FROM erp_homework_items hw
                    JOIN subjects sub ON sub.id = hw.subject_id
                    JOIN sections s ON s.id = hw.section_id
                    JOIN classes c ON c.id = s.class_id
                    WHERE hw.section_id IN ({ph})
                    ORDER BY hw.id DESC LIMIT 25""",
                tuple(sec_ids),
            ).fetchall()
        ]
        materials = [
            dict(r)
            for r in conn.execute(
                f"""SELECT lm.*, sub.name AS subject_name, c.name || ' - ' || s.name AS section_label,
                           d.original_name AS file_name
                    FROM erp_learning_materials lm
                    JOIN subjects sub ON sub.id = lm.subject_id
                    JOIN sections s ON s.id = lm.section_id
                    JOIN classes c ON c.id = s.class_id
                    LEFT JOIN erp_documents d ON d.id = lm.doc_id
                    WHERE lm.section_id IN ({ph})
                    ORDER BY lm.id DESC LIMIT 25""",
                tuple(sec_ids),
            ).fetchall()
        ]
    leaves = []
    if staff:
        leaves = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM erp_staff_leaves WHERE staff_id=? ORDER BY id DESC LIMIT 20",
                (staff["id"],),
            ).fetchall()
        ]
    messages = [
        dict(r)
        for r in conn.execute(
            """SELECT m.*, sp.full_name AS student_name, sp.student_uid, u.full_name AS parent_name
               FROM erp_parent_teacher_messages m
               JOIN erp_student_profiles sp ON sp.id = m.student_id
               JOIN users u ON u.id = m.guardian_user_id
               WHERE m.teacher_id=?
               ORDER BY m.id DESC LIMIT 50""",
            (tid,),
        ).fetchall()
    ]
    announcements = gc.list_announcements(conn, user, include_drafts=False)
    return {
        "teacher": dict(teacher) if teacher else {},
        "staff_profile": dict(staff) if staff else {},
        "assignments": assignments,
        "timetable": timetable,
        "substitutions": substitutions,
        "homework": homework,
        "materials": materials,
        "leaves": leaves,
        "messages": messages,
        "announcements": announcements,
    }


def get_teacher_section_report(conn: sqlite3.Connection, user: dict, section_id: int) -> dict:
    """ERP-013: Return student attendance & marks report strictly for teacher's assigned section & subjects."""
    ensure_portals_schema(conn)
    tid = user.get("teacher_id")
    if not tid:
        raise PermissionError("Teacher profile not linked.")
    asgs = conn.execute(
        """SELECT a.subject_id, sub.name AS subject_name
           FROM assignments a JOIN subjects sub ON sub.id = a.subject_id
           WHERE a.teacher_id=? AND a.section_id=?""",
        (tid, int(section_id)),
    ).fetchall()
    if not asgs:
        raise PermissionError("Access denied: you are not assigned to this section.")
    sub_ids = [r["subject_id"] for r in asgs]
    ph = ",".join("?" * len(sub_ids))

    act = admin_modules.get_active_session(conn)
    sess_id = act["id"] if act else 0
    students = []
    for st in conn.execute(
        """SELECT e.id AS enrolment_id, e.roll_no, sp.id AS student_id, sp.student_uid, sp.full_name
           FROM erp_student_enrolments e
           JOIN erp_student_profiles sp ON sp.id = e.student_id
           WHERE e.section_id=? AND e.session_id=? AND e.enrolment_status='ACTIVE'
           ORDER BY CAST(e.roll_no AS INTEGER), e.roll_no""",
        (int(section_id), sess_id),
    ).fetchall():
        att = conn.execute(
            """SELECT COUNT(*) AS marked,
                      COALESCE(SUM(CASE WHEN status IN ('PRESENT','LATE') THEN 1 ELSE 0 END), 0) AS present
               FROM erp_student_attendance WHERE enrolment_id=?""",
            (st["enrolment_id"],),
        ).fetchone()
        marks = [
            dict(m)
            for m in conn.execute(
                f"""SELECT ex.exam_name, sub.name AS subject_name, m.total_marks, es.max_total, m.grade
                    FROM erp_exam_marks m
                    JOIN erp_exam_subjects es ON es.id = m.exam_subject_id
                    JOIN erp_exams ex ON ex.id = m.exam_id
                    JOIN subjects sub ON sub.id = es.subject_id
                    WHERE m.enrolment_id=? AND es.subject_id IN ({ph})""",
                (st["enrolment_id"], *sub_ids),
            ).fetchall()
        ]
        marked = int(att["marked"] or 0)
        present = int(att["present"] or 0)
        students.append({
            **dict(st),
            "attendance_marked": marked,
            "attendance_present": present,
            "attendance_pct": round(100.0 * present / marked, 1) if marked else 0.0,
            "assigned_subject_marks": marks,
        })
    return {
        "section_id": int(section_id),
        "assigned_subjects": [dict(r) for r in asgs],
        "students": students,
    }


# --------------------------------------------------------------------------- Materials & Messaging
def create_learning_material(conn: sqlite3.Connection, data: dict, user: dict, *, file_payload=None, ip: str = "") -> dict:
    ensure_portals_schema(conn)
    section_id = int(data.get("section_id") or 0)
    subject_id = int(data.get("subject_id") or 0)
    title = str(data.get("title") or "").strip()
    if not section_id or not subject_id or not title:
        raise ValueError("section_id, subject_id, and title are required.")

    tid = user.get("teacher_id")
    if user.get("role") == "teacher":
        ok = conn.execute(
            "SELECT 1 FROM assignments WHERE teacher_id=? AND section_id=? AND subject_id=? LIMIT 1",
            (tid or -1, section_id, subject_id),
        ).fetchone()
        if not ok:
            raise PermissionError("Access denied: you are not assigned to teach this subject in this section.")

    act = admin_modules.get_active_session(conn)
    if not act:
        raise ValueError("No active academic session.")

    mat_type = str(data.get("material_type") or "NOTES").upper()
    cur = conn.execute(
        """INSERT INTO erp_learning_materials
           (session_id, section_id, subject_id, teacher_id, title, description, material_type, resource_url, published_by)
           VALUES (?,?,?,?,?,?,?,?,?)""",
        (
            act["id"],
            section_id,
            subject_id,
            tid,
            title,
            str(data.get("description") or "").strip(),
            mat_type,
            str(data.get("resource_url") or "").strip(),
            user.get("username", ""),
        ),
    )
    mid = cur.lastrowid
    if file_payload:
        fname, raw_bytes, mime = file_payload
        doc = gc._save_vault_file(
            conn,
            module_code="portals",
            entity_type="learning_material",
            entity_id=mid,
            filename=fname,
            raw_bytes=raw_bytes,
            mime_type=mime,
            user=user,
            ip=ip,
        )
        conn.execute("UPDATE erp_learning_materials SET doc_id=? WHERE id=?", (doc["id"], mid))

    row = dict(conn.execute("SELECT * FROM erp_learning_materials WHERE id=?", (mid,)).fetchone())
    ef.log_audit(
        conn,
        user=user,
        module_code="portals",
        action="create",
        entity_type="learning_material",
        entity_id=str(mid),
        summary=f"Published learning material '{title}' for section #{section_id}",
        after=row,
        ip=ip,
    )
    conn.commit()
    return row


def download_learning_material(conn: sqlite3.Connection, material_id: int, user: dict) -> tuple[dict, bytes]:
    ensure_portals_schema(conn)
    mat = conn.execute("SELECT * FROM erp_learning_materials WHERE id=?", (int(material_id),)).fetchone()
    if not mat or not mat["doc_id"]:
        raise LookupError("Learning material file not found.")

    role = user.get("role", "")
    sec_id = mat["section_id"]
    if role in ("super_admin", "principal", "academic", "office", "auditor"):
        allowed = True
    elif role == "teacher":
        allowed = bool(
            conn.execute(
                "SELECT 1 FROM assignments WHERE teacher_id=? AND section_id=? LIMIT 1",
                (user.get("teacher_id") or -1, sec_id),
            ).fetchone()
        )
    elif role == "student":
        allowed = bool(
            conn.execute(
                """SELECT 1 FROM erp_student_accounts sa
                   JOIN erp_student_enrolments e ON e.student_id = sa.student_id
                   WHERE sa.user_id=? AND e.section_id=? AND e.enrolment_status='ACTIVE' LIMIT 1""",
                (user["id"], sec_id),
            ).fetchone()
        )
    elif role == "parent":
        allowed = bool(
            conn.execute(
                """SELECT 1 FROM erp_guardians g
                   JOIN erp_student_guardians sg ON sg.guardian_id = g.id
                   JOIN erp_student_enrolments e ON e.student_id = sg.student_id
                   WHERE g.user_id=? AND sg.is_verified=1 AND e.section_id=? AND e.enrolment_status='ACTIVE' LIMIT 1""",
                (user["id"], sec_id),
            ).fetchone()
        )
    else:
        allowed = False

    if not allowed:
        raise PermissionError("You are not authorized to download this section's learning material.")
    return gc._read_vault_file(conn, mat["doc_id"], "portals")


def send_parent_teacher_message(conn: sqlite3.Connection, data: dict, user: dict, *, ip: str = "") -> dict:
    ensure_portals_schema(conn)
    student_id = int(data.get("student_id") or 0)
    subject = str(data.get("subject") or "").strip()
    message_text = str(data.get("message_text") or "").strip()
    if not student_id or not subject or not message_text:
        raise ValueError("student_id, subject, and message_text are required.")

    enrol = conn.execute(
        "SELECT section_id FROM erp_student_enrolments WHERE student_id=? AND enrolment_status='ACTIVE' ORDER BY id DESC LIMIT 1",
        (student_id,),
    ).fetchone()
    if not enrol:
        raise ValueError("Student does not have an active section enrolment.")
    sec_id = enrol["section_id"]

    role = user.get("role")
    if role == "parent":
        if student_id not in {c["student_id"] for c in get_verified_children(conn, user["id"])}:
            raise PermissionError("Access denied: you can only message teachers for your verified child.")
        teacher_id = int(data.get("teacher_id") or 0)
        teaches = conn.execute(
            "SELECT 1 FROM assignments WHERE teacher_id=? AND section_id=? LIMIT 1",
            (teacher_id, sec_id),
        ).fetchone()
        if not teaches:
            raise PermissionError("Access denied: selected teacher does not teach this child's section.")
        guardian_uid = user["id"]
    elif role == "teacher":
        teacher_id = user.get("teacher_id") or -1
        teaches = conn.execute(
            "SELECT 1 FROM assignments WHERE teacher_id=? AND section_id=? LIMIT 1",
            (teacher_id, sec_id),
        ).fetchone()
        if not teaches:
            raise PermissionError("Access denied: you do not teach this student's section.")
        guardian_uid = int(data.get("guardian_user_id") or 0)
        ok_par = conn.execute(
            """SELECT 1 FROM erp_guardians g
               JOIN erp_student_guardians sg ON sg.guardian_id = g.id
               WHERE g.user_id=? AND sg.student_id=? AND sg.is_verified=1 LIMIT 1""",
            (guardian_uid, student_id),
        ).fetchone()
        if not ok_par:
            raise PermissionError("Target user is not a verified guardian for this student.")
    else:
        raise PermissionError("Only verified parents and assigned teachers can exchange portal messages.")

    cur = conn.execute(
        """INSERT INTO erp_parent_teacher_messages
           (student_id, guardian_user_id, teacher_id, sender_user_id, sender_role, subject, message_text)
           VALUES (?,?,?,?,?,?,?)""",
        (student_id, guardian_uid, teacher_id, user["id"], role, subject, message_text),
    )
    mid = cur.lastrowid
    row = dict(conn.execute("SELECT * FROM erp_parent_teacher_messages WHERE id=?", (mid,)).fetchone())
    ef.log_audit(
        conn,
        user=user,
        module_code="portals",
        action="create",
        entity_type="parent_teacher_message",
        entity_id=str(mid),
        summary=f"{role} sent message on student #{student_id}: {subject}",
        ip=ip,
    )
    conn.commit()
    return row
