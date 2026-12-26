"""Phase 3 of Teacher Login Portal: Lesson Plans, Classroom Activities, Student Progress & Scoped Exam Marks."""

import sqlite3

import admin_modules
from xlsx_writer import Workbook
from . import academics as acad
from . import documents_core as dc
from . import exam_mgmt_core as ex_core
from . import exam_results_analytics as era
from . import foundation as ef
from . import gunotsav_comm as gc
from . import teacher_portal_core as tpc


def _check_pair_scope(ctx: dict, section_id: int, subject_id: int) -> None:
    if ctx["user"]["role"] in ("super_admin", "principal", "academic"):
        return
    if (int(section_id), int(subject_id)) not in ctx["assigned_subject_pairs"]:
        raise PermissionError("Access denied: you are not assigned to teach this subject in the selected section.")


# --------------------------------------------------------------------------- Lesson Plans
def list_lesson_plans(
    conn: sqlite3.Connection,
    user: dict,
    *,
    section_id: int | None = None,
    subject_id: int | None = None,
    status: str = "",
) -> list[dict]:
    tpc.ensure_teacher_portal_v2_schema(conn)
    role = user.get("role", "")
    where = ["1=1"]
    args = []
    if role == "teacher":
        ctx = tpc._resolve_teacher_context(conn, user)
        where.append("lp.teacher_id=?")
        args.append(ctx["teacher_id"])
    if section_id:
        where.append("lp.section_id=?")
        args.append(int(section_id))
    if subject_id:
        where.append("lp.subject_id=?")
        args.append(int(subject_id))
    if status:
        where.append("UPPER(lp.status)=?")
        args.append(status.strip().upper())

    rows = conn.execute(
        f"""SELECT lp.*, t.name AS teacher_name, sub.name AS subject_name, sub.code AS subject_code,
                   c.name || ' - ' || s.name AS section_label, acs.session_name
            FROM erp_lesson_plans lp
            JOIN teachers t ON t.id = lp.teacher_id
            JOIN sections s ON s.id = lp.section_id
            JOIN classes c ON c.id = s.class_id
            JOIN subjects sub ON sub.id = lp.subject_id
            JOIN academic_sessions acs ON acs.id = lp.session_id
            WHERE {' AND '.join(where)}
            ORDER BY lp.updated_at DESC, lp.id DESC LIMIT 200""",
        tuple(args),
    ).fetchall()
    return [dict(r) for r in rows]


def save_lesson_plan(conn: sqlite3.Connection, body: dict, user: dict, *, ip: str = "") -> dict:
    ctx = tpc._resolve_teacher_context(conn, user)
    b = body or {}
    lp_id = int(b.get("id") or 0)
    sec_id = int(b.get("section_id") or 0)
    sub_id = int(b.get("subject_id") or 0)
    chapter = str(b.get("chapter") or "").strip()
    topic = str(b.get("topic") or "").strip()
    if not sec_id or not sub_id or not chapter or not topic:
        raise ValueError("section_id, subject_id, chapter, and topic are required.")
    _check_pair_scope(ctx, sec_id, sub_id)

    act = admin_modules.get_active_session(conn)
    sess_id = int(b.get("session_id") or (act["id"] if act else 0))
    if not sess_id:
        raise ValueError("Active academic session not found.")

    fields = (
        sess_id,
        sec_id,
        sub_id,
        ctx["teacher_id"],
        chapter,
        topic,
        str(b.get("learning_objectives") or "").strip(),
        str(b.get("methodology") or "").strip(),
        str(b.get("tlm_materials") or "").strip(),
        str(b.get("classroom_activities") or "").strip(),
        str(b.get("assessment_method") or "").strip(),
        str(b.get("planned_date") or "").strip(),
        str(b.get("completion_date") or "").strip(),
        str(b.get("teacher_remarks") or "").strip(),
    )

    if lp_id:
        cur = conn.execute("SELECT * FROM erp_lesson_plans WHERE id=?", (lp_id,)).fetchone()
        if not cur:
            raise LookupError("Lesson plan not found.")
        if cur["teacher_id"] != ctx["teacher_id"] and user.get("role") not in ("super_admin", "principal"):
            raise PermissionError("You can only edit your own lesson plans.")
        if cur["status"] in ("APPROVED",) and user.get("role") == "teacher":
            raise PermissionError("Approved lesson plans cannot be edited without reviewer return.")
        conn.execute(
            """UPDATE erp_lesson_plans
               SET session_id=?, section_id=?, subject_id=?, teacher_id=?, chapter=?, topic=?,
                   learning_objectives=?, methodology=?, tlm_materials=?, classroom_activities=?,
                   assessment_method=?, planned_date=?, completion_date=?, teacher_remarks=?,
                   updated_at=CURRENT_TIMESTAMP
               WHERE id=?""",
            (*fields, lp_id),
        )
    else:
        cur = conn.execute(
            """INSERT INTO erp_lesson_plans (
                   session_id, section_id, subject_id, teacher_id, chapter, topic,
                   learning_objectives, methodology, tlm_materials, classroom_activities,
                   assessment_method, planned_date, completion_date, teacher_remarks, status
               ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,'DRAFT')""",
            fields,
        )
        lp_id = cur.lastrowid

    row = dict(conn.execute("SELECT * FROM erp_lesson_plans WHERE id=?", (lp_id,)).fetchone())
    ef.log_audit(
        conn, user=user, module_code="academics", action="LESSON_PLAN_SAVE",
        entity_type="erp_lesson_plans", entity_id=str(lp_id),
        summary=f"Saved lesson plan '{chapter} — {topic}'", after=row, ip=ip,
    )
    conn.commit()
    return row


def transition_lesson_plan(conn: sqlite3.Connection, lp_id: int, body: dict, user: dict, *, ip: str = "") -> dict:
    tpc.ensure_teacher_portal_v2_schema(conn)
    lp = conn.execute("SELECT * FROM erp_lesson_plans WHERE id=?", (int(lp_id),)).fetchone()
    if not lp:
        raise LookupError("Lesson plan not found.")
    b = body or {}
    act = str(b.get("action") or "").strip().upper()
    remarks = str(b.get("remarks") or b.get("reviewer_remarks") or "").strip()
    role = user.get("role", "")

    if act == "SUBMIT":
        if role == "teacher" and lp["teacher_id"] != user.get("teacher_id"):
            raise PermissionError("You can only submit your own lesson plan.")
        if lp["status"] not in ("DRAFT", "RETURNED"):
            raise ValueError(f"Only DRAFT or RETURNED lesson plans can be submitted (currently {lp['status']}).")
        conn.execute(
            "UPDATE erp_lesson_plans SET status='SUBMITTED', updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (int(lp_id),),
        )
        conn.execute(
            """INSERT INTO erp_timetable_notifications (target_role, category, title, message, created_by)
               VALUES ('academic', 'APPROVAL_SUBMITTED', ?, ?, ?)""",
            (f"Lesson Plan Submitted: {lp['topic']}", f"Chapter '{lp['chapter']}' submitted for review.", user.get("username", "")),
        )
    elif act in ("REVIEW", "RETURN", "APPROVE"):
        if role not in ("super_admin", "principal", "academic"):
            raise PermissionError("Only Principal or Academic In-Charge can review, return, or approve lesson plans.")
        if act == "RETURN" and len(remarks) < 3:
            raise ValueError("Remarks are required when returning a lesson plan for correction.")
        new_st = {"REVIEW": "REVIEWED", "RETURN": "RETURNED", "APPROVE": "APPROVED"}[act]
        conn.execute(
            """UPDATE erp_lesson_plans
               SET status=?, reviewer_remarks=?, reviewed_by=?, reviewed_at=CURRENT_TIMESTAMP, updated_at=CURRENT_TIMESTAMP
               WHERE id=?""",
            (new_st, remarks, user.get("username", ""), int(lp_id)),
        )
        notif_cat = "APPROVAL_RETURNED" if act == "RETURN" else ("APPROVAL_APPROVED" if act == "APPROVE" else "STAFF_IMPACT")
        conn.execute(
            """INSERT INTO erp_timetable_notifications (target_role, target_teacher_id, category, title, message, created_by)
               VALUES ('teacher', ?, ?, ?, ?, ?)""",
            (lp["teacher_id"], notif_cat, f"Lesson Plan {new_st}: {lp['topic']}", remarks or f"Your lesson plan was marked {new_st}.", user.get("username", "")),
        )
    else:
        raise ValueError("action must be SUBMIT, REVIEW, RETURN, or APPROVE.")

    row = dict(conn.execute("SELECT * FROM erp_lesson_plans WHERE id=?", (int(lp_id),)).fetchone())
    ef.log_audit(
        conn, user=user, module_code="academics", action=f"LESSON_PLAN_{act}",
        entity_type="erp_lesson_plans", entity_id=str(lp_id),
        summary=f"Lesson plan #{lp_id} -> {row['status']}", reason=remarks, ip=ip,
    )
    conn.commit()
    return row


def export_lesson_plan_report(conn: sqlite3.Connection, user: dict, *, fmt: str = "pdf") -> tuple[bytes, str]:
    rows = list_lesson_plans(conn, user)
    headers = ["Class & Section", "Subject", "Chapter", "Topic", "Planned Date", "Status", "Remarks"]
    data_rows = [[r["section_label"], r["subject_name"], r["chapter"], r["topic"], r["planned_date"] or "-", r["status"], r["reviewer_remarks"] or r["teacher_remarks"] or "-"] for r in rows]
    if fmt == "xlsx":
        wb = Workbook()
        ws = wb.add_sheet("Lesson Plans")
        st_h = wb.style(bold=True, color="FFFFFF", fill="1E3A8A", border=True, h="center")
        st_c = wb.style(border=True)
        for ci, h in enumerate(headers, 1):
            ws.set(1, ci, h, st_h)
            ws.widths[ci] = 20
        for ri, row in enumerate(data_rows, 2):
            for ci, v in enumerate(row, 1):
                ws.set(ri, ci, v, st_c)
        return wb.to_bytes(), "Teacher_Lesson_Plans_Report.xlsx"
    pdf = tpc.build_teacher_table_pdf(
        conn,
        title="TEACHER LESSON PLANS REPORT",
        subtitle=f"Total Plans: {len(rows)}",
        headers=headers,
        rows=data_rows,
        portrait=False,
        footer_code="TR03",
    )
    return pdf, "Teacher_Lesson_Plans_Report.pdf"


# --------------------------------------------------------------------------- Classroom Activities
def list_classroom_activities(conn: sqlite3.Connection, user: dict, *, section_id: int | None = None) -> list[dict]:
    ctx = tpc._resolve_teacher_context(conn, user)
    where = ["ca.teacher_id=?"]
    args = [ctx["teacher_id"]]
    if section_id:
        where.append("ca.section_id=?")
        args.append(int(section_id))
    rows = conn.execute(
        f"""SELECT ca.*, c.name || ' - ' || s.name AS section_label, sub.name AS subject_name,
                   d.original_name AS attachment_name
            FROM erp_classroom_activities ca
            JOIN sections s ON s.id = ca.section_id
            JOIN classes c ON c.id = s.class_id
            JOIN subjects sub ON sub.id = ca.subject_id
            LEFT JOIN erp_documents d ON d.id = ca.doc_id
            WHERE {' AND '.join(where)}
            ORDER BY ca.activity_date DESC, ca.id DESC LIMIT 150""",
        tuple(args),
    ).fetchall()
    return [dict(r) for r in rows]


def save_classroom_activity(conn: sqlite3.Connection, body: dict, user: dict, *, file_payload=None, ip: str = "") -> dict:
    ctx = tpc._resolve_teacher_context(conn, user)
    b = body or {}
    sec_id = int(b.get("section_id") or 0)
    sub_id = int(b.get("subject_id") or 0)
    title = str(b.get("title") or "").strip()
    act_date = str(b.get("activity_date") or "").strip()
    if not sec_id or not sub_id or not title or not act_date:
        raise ValueError("section_id, subject_id, title, and activity_date are required.")
    _check_pair_scope(ctx, sec_id, sub_id)

    act = admin_modules.get_active_session(conn)
    sess_id = int(b.get("session_id") or (act["id"] if act else 0))
    if not sess_id:
        raise ValueError("Active academic session not found.")

    cur = conn.execute(
        """INSERT INTO erp_classroom_activities (
               session_id, section_id, subject_id, teacher_id, title, activity_date,
               description, student_participation, learning_outcome
           ) VALUES (?,?,?,?,?,?,?,?,?)""",
        (
            sess_id, sec_id, sub_id, ctx["teacher_id"], title, act_date,
            str(b.get("description") or "").strip(),
            str(b.get("student_participation") or "").strip(),
            str(b.get("learning_outcome") or "").strip(),
        ),
    )
    aid = cur.lastrowid
    if file_payload:
        fname, raw, mime = file_payload
        doc = gc._save_vault_file(
            conn, module_code="academics", entity_type="classroom_activity",
            entity_id=aid, filename=fname, raw_bytes=raw, mime_type=mime, user=user, ip=ip,
        )
        conn.execute("UPDATE erp_classroom_activities SET doc_id=? WHERE id=?", (doc["id"], aid))

    row = dict(conn.execute("SELECT * FROM erp_classroom_activities WHERE id=?", (aid,)).fetchone())
    ef.log_audit(
        conn, user=user, module_code="academics", action="CLASSROOM_ACTIVITY_CREATE",
        entity_type="erp_classroom_activities", entity_id=str(aid),
        summary=f"Recorded classroom activity '{title}' on {act_date}", ip=ip,
    )
    conn.commit()
    return row


def download_classroom_activity_doc(conn: sqlite3.Connection, activity_id: int, user: dict) -> tuple[dict, bytes]:
    ctx = tpc._resolve_teacher_context(conn, user)
    row = conn.execute("SELECT * FROM erp_classroom_activities WHERE id=?", (int(activity_id),)).fetchone()
    if not row or not row["doc_id"]:
        raise LookupError("Activity attachment not found.")
    if user.get("role") == "teacher" and row["teacher_id"] != ctx["teacher_id"] and row["section_id"] not in ctx["class_teacher_section_ids"]:
        raise PermissionError("Access denied to this activity attachment.")
    return gc._read_vault_file(conn, row["doc_id"], "academics")


# --------------------------------------------------------------------------- Syllabus Progress Summary
def get_teacher_syllabus_progress(conn: sqlite3.Connection, user: dict, *, section_id: int | None = None, subject_id: int | None = None) -> dict:
    ctx = tpc._resolve_teacher_context(conn, user)
    units = acad.list_syllabus(conn, section_id=section_id, subject_id=subject_id, user=user)
    grouped = {}
    for u in units:
        k = (u["section_id"], u["subject_id"])
        g = grouped.setdefault(k, {
            "section_id": u["section_id"],
            "section_label": u["section_label"],
            "subject_id": u["subject_id"],
            "subject_name": u["subject_name"],
            "total_topics": 0,
            "completed_topics": 0,
            "pending_topics": 0,
            "planned_periods": 0,
            "completed_periods": 0,
        })
        g["total_topics"] += 1
        if str(u["status"]).upper() == "COMPLETED":
            g["completed_topics"] += 1
        else:
            g["pending_topics"] += 1
        g["planned_periods"] += int(u.get("planned_periods") or 0)
        g["completed_periods"] += int(u.get("completed_periods") or 0)
    summary = []
    for g in grouped.values():
        g["completion_pct"] = round(100.0 * g["completed_topics"] / g["total_topics"], 1) if g["total_topics"] else 0.0
        summary.append(g)
    return {"units": units, "summary": summary, "assignments": ctx["assignments"]}


# --------------------------------------------------------------------------- Student Academic Progress
def get_student_progress_workspace(conn: sqlite3.Connection, user: dict, *, section_id: int | None = None, subject_id: int | None = None) -> dict:
    ctx = tpc._resolve_teacher_context(conn, user)
    sec_id = int(section_id or (ctx["assigned_sections"][0]["section_id"] if ctx["assigned_sections"] else 0))
    if not sec_id:
        return {"students": [], "notes": [], "is_class_teacher_for_section": False}
    if sec_id not in ctx["assigned_section_ids"] and user.get("role") not in ("super_admin", "principal", "academic"):
        raise PermissionError("Access denied: you are not assigned to this section.")

    is_ct_sec = sec_id in ctx["class_teacher_section_ids"]
    allowed_subs = [a["subject_id"] for a in ctx["assignments"] if a["section_id"] == sec_id]
    if subject_id and not is_ct_sec and int(subject_id) not in allowed_subs and user.get("role") == "teacher":
        raise PermissionError("Access denied: you do not teach this subject in this section.")

    act = admin_modules.get_active_session(conn)
    sess_id = act["id"] if act else 0
    sub_filter = ""
    sub_args = []
    if subject_id:
        sub_filter = " AND es.subject_id=?"
        sub_args.append(int(subject_id))
    elif not is_ct_sec and allowed_subs:
        ph = ",".join("?" * len(allowed_subs))
        sub_filter = f" AND es.subject_id IN ({ph})"
        sub_args.extend(allowed_subs)

    students = []
    for st in conn.execute(
        """SELECT e.id AS enrolment_id, e.roll_no, sp.id AS student_id, sp.student_uid, sp.full_name
           FROM erp_student_enrolments e
           JOIN erp_student_profiles sp ON sp.id = e.student_id
           WHERE e.session_id=? AND e.section_id=? AND e.enrolment_status='ACTIVE'
           ORDER BY CAST(e.roll_no AS INTEGER), e.roll_no""",
        (sess_id, sec_id),
    ).fetchall():
        marks = conn.execute(
            f"""SELECT ex.exam_name, sub.name AS subject_name, sub.id AS subject_id,
                       m.total_marks, es.max_total, m.grade, m.passed
                FROM erp_exam_marks m
                JOIN erp_exam_subjects es ON es.id = m.exam_subject_id
                JOIN erp_exams ex ON ex.id = m.exam_id
                JOIN subjects sub ON sub.id = es.subject_id
                WHERE m.enrolment_id=? {sub_filter}
                ORDER BY ex.id DESC LIMIT 20""",
            (st["enrolment_id"], *sub_args),
        ).fetchall()
        notes = conn.execute(
            """SELECT n.*, sub.name AS subject_name
               FROM erp_student_progress_notes n
               JOIN subjects sub ON sub.id = n.subject_id
               WHERE n.session_id=? AND n.enrolment_id=? AND (n.teacher_id=? OR ?=1)
               ORDER BY n.updated_at DESC""",
            (sess_id, st["enrolment_id"], ctx["teacher_id"], 1 if is_ct_sec else 0),
        ).fetchall()
        students.append({
            **dict(st),
            "marks": [dict(m) for m in marks],
            "progress_notes": [dict(n) for n in notes],
        })

    return {
        "section_id": sec_id,
        "is_class_teacher_for_section": is_ct_sec,
        "students": students,
    }


def save_student_progress_note(conn: sqlite3.Connection, body: dict, user: dict, *, ip: str = "") -> dict:
    ctx = tpc._resolve_teacher_context(conn, user)
    b = body or {}
    eid = int(b.get("enrolment_id") or 0)
    sec_id = int(b.get("section_id") or 0)
    sub_id = int(b.get("subject_id") or 0)
    prog = str(b.get("learning_progress") or "SATISFACTORY").strip().upper()
    if not eid or not sec_id or not sub_id:
        raise ValueError("enrolment_id, section_id, and subject_id are required.")
    if prog not in ("EXCELLENT", "GOOD", "SATISFACTORY", "NEEDS_IMPROVEMENT"):
        raise ValueError("Invalid learning_progress value.")

    is_ct = sec_id in ctx["class_teacher_section_ids"]
    if not is_ct:
        _check_pair_scope(ctx, sec_id, sub_id)

    act = admin_modules.get_active_session(conn)
    sess_id = act["id"] if act else 0
    enr = conn.execute(
        "SELECT id FROM erp_student_enrolments WHERE id=? AND section_id=? AND session_id=?",
        (eid, sec_id, sess_id),
    ).fetchone()
    if not enr:
        raise LookupError("Student enrolment not found in selected section/session.")

    conn.execute(
        """INSERT INTO erp_student_progress_notes (
               session_id, enrolment_id, section_id, subject_id, teacher_id,
               assessment_summary, learning_progress, teacher_remarks, improvement_notes, updated_by
           ) VALUES (?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(session_id, enrolment_id, subject_id, teacher_id) DO UPDATE SET
             assessment_summary=excluded.assessment_summary,
             learning_progress=excluded.learning_progress,
             teacher_remarks=excluded.teacher_remarks,
             improvement_notes=excluded.improvement_notes,
             updated_by=excluded.updated_by,
             updated_at=CURRENT_TIMESTAMP""",
        (
            sess_id, eid, sec_id, sub_id, ctx["teacher_id"],
            str(b.get("assessment_summary") or "").strip(),
            prog,
            str(b.get("teacher_remarks") or "").strip(),
            str(b.get("improvement_notes") or "").strip(),
            ctx["user"]["username"],
        ),
    )
    row = dict(
        conn.execute(
            "SELECT * FROM erp_student_progress_notes WHERE session_id=? AND enrolment_id=? AND subject_id=? AND teacher_id=?",
            (sess_id, eid, sub_id, ctx["teacher_id"]),
        ).fetchone()
    )
    ef.log_audit(
        conn, user=user, module_code="academics", action="STUDENT_PROGRESS_NOTE_SAVE",
        entity_type="erp_student_progress_notes", entity_id=str(row["id"]),
        summary=f"Saved progress note for enrolment #{eid} ({prog})", ip=ip,
    )
    conn.commit()
    return row


# --------------------------------------------------------------------------- Scoped Teacher Examination & Marks
def get_teacher_exam_workspace(conn: sqlite3.Connection, user: dict, *, exam_id: int | None = None) -> dict:
    """Return routine, assigned exam papers, authorized tabulation & result analytics strictly scoped to teacher's subjects."""
    ctx = tpc._resolve_teacher_context(conn, user)
    ex_core.ensure_exam_mgmt_v2_schema(conn)
    act = admin_modules.get_active_session(conn)
    sess_id = act["id"] if act else None

    exams = [
        dict(r)
        for r in conn.execute(
            """SELECT DISTINCT ex.id, ex.exam_name, ex.exam_type, ex.start_date, ex.end_date, ex.status, ex.result_status
               FROM erp_exams ex
               JOIN erp_exam_subjects es ON es.exam_id = ex.id
               JOIN assignments a ON a.section_id = es.section_id AND a.subject_id = es.subject_id
               WHERE a.teacher_id=? AND (? IS NULL OR ex.session_id=?)
               ORDER BY ex.id DESC""",
            (ctx["teacher_id"], sess_id, sess_id),
        ).fetchall()
    ]

    if not exams:
        return {"exams": [], "selected_exam_id": None, "papers": [], "tabulation": [], "analytics": {}}

    sel_eid = int(exam_id or exams[0]["id"])
    pairs = ctx["assigned_subject_pairs"]

    papers = []
    for p in conn.execute(
        """SELECT es.*, c.name || ' - ' || s.name AS section_label,
                  sub.name AS subject_name, sub.code AS subject_code
           FROM erp_exam_subjects es
           JOIN sections s ON s.id = es.section_id
           JOIN classes c ON c.id = s.class_id
           JOIN subjects sub ON sub.id = es.subject_id
           WHERE es.exam_id=?
           ORDER BY es.exam_date, es.start_time, c.id, s.name, sub.name""",
        (sel_eid,),
    ).fetchall():
        if (p["section_id"], p["subject_id"]) in pairs or p["section_id"] in ctx["class_teacher_section_ids"]:
            pd = dict(p)
            pd["can_edit_marks"] = (p["section_id"], p["subject_id"]) in pairs
            papers.append(pd)

    # Filter tabulation & analytics strictly to teacher's assigned sections/subjects
    tab_rows = []
    if papers:
        tab = era.compute_tabulation_v2(conn, sel_eid)
        allowed_sec = ctx["assigned_section_ids"]
        tab_rows = [r for r in (tab.get("tabulation") or []) if r.get("section_id") in allowed_sec]
        for r in tab_rows:
            if r.get("section_id") not in ctx["class_teacher_section_ids"]:
                r["subjects"] = [s for s in (r.get("subjects") or []) if (r["section_id"], s.get("subject_id")) in pairs]

    analytics = era.get_exam_analytics_v2(conn, sel_eid) if papers else {}
    if analytics and analytics.get("subject_stats"):
        analytics["subject_stats"] = [
            s for s in analytics["subject_stats"]
            if (s.get("section_id"), s.get("subject_id")) in pairs or s.get("section_id") in ctx["class_teacher_section_ids"]
        ]

    return {
        "exams": exams,
        "selected_exam_id": sel_eid,
        "papers": papers,
        "tabulation": tab_rows,
        "analytics": analytics,
    }


def save_teacher_subject_marks(conn: sqlite3.Connection, body: dict, user: dict, *, ip: str = "") -> dict:
    """Save subject marks for teacher after verifying assignment ownership and non-locked submission/exam status."""
    ctx = tpc._resolve_teacher_context(conn, user)
    ex_core.ensure_exam_mgmt_v2_schema(conn)
    b = body or {}
    es_id = int(b.get("exam_subject_id") or 0)
    es = conn.execute(
        """SELECT es.*, ex.status AS exam_status
           FROM erp_exam_subjects es JOIN erp_exams ex ON ex.id = es.exam_id
           WHERE es.id=?""",
        (es_id,),
    ).fetchone()
    if not es:
        raise LookupError("Examination paper not found.")
    _check_pair_scope(ctx, es["section_id"], es["subject_id"])
    sub_st = str(es["submission_status"] if "submission_status" in es.keys() else "DRAFT").upper()
    if sub_st in ("APPROVED", "LOCKED") or str(es["exam_status"]).upper() in ("LOCKED", "PUBLISHED"):
        raise PermissionError(f"Marks are locked (paper={sub_st}, exam={es['exam_status']}). Modification requires Coordinator/Principal unlock or return.")
    return acad.save_marks_batch(conn, b, user, ip=ip)
