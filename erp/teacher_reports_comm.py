"""Phase 4 of Teacher Login Portal: Timetable & 4-Category Duties, 10 Scoped Reports & Unified Notification Hub."""

import csv
import datetime
import io
import sqlite3

import admin_modules
from xlsx_writer import Workbook
from . import academics as acad
from . import attendance as att
from . import documents_core as dc
from . import gunotsav_comm as gc
from . import staff as stf
from . import teacher_academics_exams as tae
from . import teacher_attendance_leave as tal
from . import teacher_portal_core as tpc

DAYS_LABEL = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday")

TEACHER_REPORT_CATALOG = [
    ("TR01", "Personal Attendance Report", "Personal"),
    ("TR02", "Leave History & Balance Report", "Personal"),
    ("TR03", "Lesson Plan Report", "Academic"),
    ("TR04", "Syllabus Completion Report", "Academic"),
    ("TR05", "Classroom Activity Report", "Academic"),
    ("TR06", "Student Attendance Report", "Academic"),
    ("TR07", "Subject-wise Marks Report", "Examination"),
    ("TR08", "Invigilation, Assembly & Event Duties Report", "Duties"),
    ("TR09", "Substitution Duty Report", "Duties"),
    ("TR10", "Class Teacher Consolidated Progress Report", "Class Teacher"),
]


def get_teacher_report_catalog(ctx: dict | None = None) -> list[dict]:
    is_ct = bool(ctx and ctx.get("is_class_teacher")) if ctx else True
    out = []
    for code, title, grp in TEACHER_REPORT_CATALOG:
        if code == "TR10" and not is_ct:
            continue
        out.append({"code": code, "title": title, "group": grp})
    return out


# --------------------------------------------------------------------------- Timetable & 4-Category Duties
def get_teacher_timetable_and_duties(conn: sqlite3.Connection, user: dict) -> dict:
    ctx = tpc._resolve_teacher_context(conn, user)
    tid = ctx["teacher_id"]
    sid = ctx["staff_id"]
    from . import timetable_approval as ta
    off_tt = ta.get_official_published_timetable(conn, teacher_id=tid)
    timings = tpc._load_timings_map(conn)

    slots = []
    for it in off_tt.get("items") or []:
        pno = int(it.get("period") or 0)
        tm = timings.get(pno, {"start": "", "end": ""})
        slots.append({
            "day": int(it.get("day") or 0),
            "day_name": DAYS_LABEL[int(it["day"])] if 0 <= int(it.get("day", -1)) < 6 else "",
            "period": pno,
            "start_time": tm.get("start", ""),
            "end_time": tm.get("end", ""),
            "section_id": it.get("section_id"),
            "section_label": it.get("section_label", ""),
            "subject_name": it.get("subject_name", ""),
            "room": it.get("room", ""),
        })
    slots.sort(key=lambda x: (x["day"], x["period"]))

    invigilation = [
        dict(r)
        for r in conn.execute(
            """SELECT ed.*, ex.exam_name, ex.exam_type
               FROM erp_exam_duties ed
               JOIN erp_exams ex ON ex.id = ed.exam_id
               WHERE ed.teacher_id=?
               ORDER BY ed.duty_date DESC, ed.start_time ASC""",
            (tid,),
        ).fetchall()
    ]

    assembly = []
    event_duties = []
    if sid:
        for r in conn.execute(
            "SELECT *, title AS duty_title, venue AS location_or_room FROM erp_staff_duties WHERE staff_id=? ORDER BY start_date DESC, id DESC",
            (sid,),
        ).fetchall():
            d = dict(r)
            cat_up = str(d.get("duty_category") or "").upper()
            title_up = str(d.get("duty_title") or "").upper()
            if "ASSEMBLY" in cat_up or "ASSEMBLY" in title_up:
                assembly.append(d)
            else:
                event_duties.append(d)

    substitutions = [
        dict(r)
        for r in conn.execute(
            """SELECT ts.*, c.name || ' - ' || s.name AS section_label,
                      COALESCE(ot.name, 'Teacher') AS absent_teacher_name,
                      COALESCE(st.name, 'Teacher') AS substitute_teacher_name,
                      COALESCE(sub.name, '') AS subject_name
               FROM erp_timetable_substitutions ts
               LEFT JOIN sections s ON s.id = ts.section_id
               LEFT JOIN classes c ON c.id = s.class_id
               LEFT JOIN teachers ot ON ot.id = ts.original_teacher_id
               LEFT JOIN teachers st ON st.id = ts.substitute_teacher_id
               LEFT JOIN subjects sub ON sub.id = ts.subject_id
               WHERE ts.substitute_teacher_id=? OR ts.original_teacher_id=?
               ORDER BY ts.sub_date DESC, ts.period ASC LIMIT 60""",
            (tid, tid),
        ).fetchall()
    ]

    return {
        "teacher_name": (ctx["staff"] or {}).get("full_name") or ctx["teacher"]["name"],
        "timings": timings,
        "slots": slots,
        "invigilation_duties": invigilation,
        "assembly_duties": assembly,
        "substitution_duties": substitutions,
        "event_duties": event_duties,
        "read_only_notice": "Official duty assignments are controlled by Principal / Examination Administration.",
    }


def export_teacher_timetable_pdf(conn: sqlite3.Connection, user: dict) -> tuple[bytes, str]:
    data = get_teacher_timetable_and_duties(conn, user)
    headers = ["Day", "Period", "Time", "Class & Section", "Subject", "Room"]
    rows = [
        [
            s["day_name"],
            f"P{s['period']}",
            f"{s['start_time']} - {s['end_time']}" if s["start_time"] else "-",
            s["section_label"],
            s["subject_name"],
            s["room"] or "-",
        ]
        for s in data["slots"]
    ]
    pdf = tpc.build_teacher_table_pdf(
        conn,
        title="TEACHER WEEKLY TEACHING TIMETABLE",
        subtitle=f"Teacher: {data['teacher_name']} | Total Periods: {len(rows)}",
        headers=headers,
        rows=rows,
        portrait=False,
        footer_code="TT",
    )
    return pdf, "Teacher_Weekly_Timetable.pdf"


# --------------------------------------------------------------------------- Scoped 10-Report Engine
def generate_teacher_report(
    conn: sqlite3.Connection,
    user: dict,
    code: str,
    *,
    session_id: int | None = None,
    section_id: int | None = None,
    subject_id: int | None = None,
    month: str | None = None,
    date_from: str = "",
    date_to: str = "",
    q: str = "",
    sort_by: int = 0,
    sort_dir: str = "asc",
    page: int = 1,
    page_size: int = 100,
) -> dict:
    ctx = tpc._resolve_teacher_context(conn, user)
    rc = str(code or "TR01").strip().upper()
    titles = {c: t for c, t, _ in TEACHER_REPORT_CATALOG}
    if rc not in titles:
        raise ValueError(f"Unknown teacher report code '{rc}'.")
    tname = (ctx["staff"] or {}).get("full_name") or ctx["teacher"]["name"]
    act = admin_modules.get_active_session(conn)
    sess_name = act["session_name"] if act else "Current Session"
    if session_id:
        sr = conn.execute("SELECT session_name FROM academic_sessions WHERE id=?", (int(session_id),)).fetchone()
        if sr:
            sess_name = sr["session_name"]

    headers: list[str] = []
    rows: list[list] = []
    totals = ""

    if rc == "TR01":
        att_d = tal.get_teacher_personal_attendance(conn, user, month=month)
        headers = ["Date", "Day", "Status", "Holiday", "Remarks"]
        rows = [[c["date"], c["weekday"], c["status"], c["holiday_title"] or "-", c["remarks"] or "-"] for c in att_d["calendar"]]
        totals = f"Working Days: {att_d['counted_working_days']} | Present: {att_d['present_count']} ({att_d['present_pct']}%)"

    elif rc == "TR02":
        lw = tal.get_teacher_leave_workspace(conn, user)
        headers = ["Leave Type", "Applied On", "Start", "End", "Days", "Status", "Reason", "Review Note"]
        for l in lw["leaves"]:
            rows.append([
                l.get("leave_type", ""), l.get("application_date", "") or str(l.get("created_at", ""))[:10],
                l.get("start_date", ""), l.get("end_date", ""), l.get("days_count", 0),
                l.get("status", ""), l.get("reason", ""), l.get("review_note", "") or l.get("returned_reason", "") or "-",
            ])
        totals = f"Total Leave Applications: {len(rows)}"

    elif rc == "TR03":
        lps = tae.list_lesson_plans(conn, user, section_id=section_id, subject_id=subject_id)
        headers = ["Section", "Subject", "Chapter", "Topic", "Planned", "Completed", "Status"]
        for l in lps:
            rows.append([l["section_label"], l["subject_name"], l["chapter"], l["topic"], l["planned_date"] or "-", l["completion_date"] or "-", l["status"]])
        totals = f"Total Lesson Plans: {len(rows)}"

    elif rc == "TR04":
        sp = tae.get_teacher_syllabus_progress(conn, user, section_id=section_id, subject_id=subject_id)
        headers = ["Section", "Subject", "Total Topics", "Completed", "Pending", "Completion %", "Planned/Completed Periods"]
        for g in sp["summary"]:
            rows.append([g["section_label"], g["subject_name"], g["total_topics"], g["completed_topics"], g["pending_topics"], f"{g['completion_pct']}%", f"{g['completed_periods']}/{g['planned_periods']}"])
        totals = f"Subject Allocations Tracked: {len(rows)}"

    elif rc == "TR05":
        cas = tae.list_classroom_activities(conn, user, section_id=section_id)
        headers = ["Date", "Section", "Subject", "Title", "Participation", "Outcome"]
        for c in cas:
            rows.append([c["activity_date"], c["section_label"], c["subject_name"], c["title"], c["student_participation"] or "-", c["learning_outcome"] or "-"])
        totals = f"Total Classroom Activities: {len(rows)}"

    elif rc == "TR06":
        sec = int(section_id or (ctx["assigned_sections"][0]["section_id"] if ctx["assigned_sections"] else 0))
        if not sec:
            headers = ["Roll", "Student UID", "Name", "Marked", "Present", "Absent", "Attendance %"]
        else:
            mon = tal.get_teacher_student_monitoring(conn, user, section_id=sec, month=month)
            headers = ["Roll", "Student UID", "Name", "Marked Days", "Present Days", "Absent Days", "Attendance %"]
            for s in mon["items"]:
                rows.append([s["roll_no"], s["student_uid"], s["full_name"], s["days_marked"] or 0, s["present_days"] or 0, s["absent_days"] or 0, f"{s['attendance_pct']}%"])
        totals = f"Students Listed: {len(rows)}"

    elif rc == "TR07":
        ex_ws = tae.get_teacher_exam_workspace(conn, user)
        headers = ["Section", "Subject", "Roll", "Student", "Obtained", "Max", "Grade", "Result"]
        for r in ex_ws.get("tabulation") or []:
            if section_id and r.get("section_id") != int(section_id):
                continue
            for sb in r.get("subjects") or []:
                if subject_id and sb.get("subject_id") != int(subject_id):
                    continue
                rows.append([r["section_label"], sb["subject_name"], r["roll_no"], r["full_name"], sb["total_marks"], sb["max_total"], sb["grade"], "PASS" if sb.get("passed") else "FAIL"])
        totals = f"Mark Rows: {len(rows)}"

    elif rc == "TR08":
        td = get_teacher_timetable_and_duties(conn, user)
        headers = ["Duty Category", "Date", "Time / Period", "Role / Title", "Location", "Status"]
        for d in td["invigilation_duties"]:
            rows.append(["EXAM INVIGILATION", d["duty_date"], f"{d['start_time']}-{d['end_time']}", f"{d['role_type']} ({d['exam_name']})", d["room_no"], d.get("duty_status", "ASSIGNED")])
        for d in td["assembly_duties"]:
            rows.append(["ASSEMBLY", d["start_date"], "Morning Assembly", d["duty_title"], d.get("location_or_room") or "Campus", d["status"]])
        for d in td["event_duties"]:
            rows.append(["EVENT / COMMITTEE", d["start_date"], d.get("end_date") or d["start_date"], d["duty_title"], d.get("location_or_room") or "Campus", d["status"]])
        totals = f"Total Duties: {len(rows)}"

    elif rc == "TR09":
        td = get_teacher_timetable_and_duties(conn, user)
        headers = ["Date", "Period", "Section", "Subject", "Absent Teacher", "Substitute Teacher", "Status", "Reason"]
        for s in td["substitution_duties"]:
            rows.append([s["sub_date"], f"P{s['period']}", s.get("section_label") or "-", s.get("subject_name") or "-", s.get("absent_teacher_name"), s.get("substitute_teacher_name"), s.get("status"), s.get("reason") or "-"])
        totals = f"Total Substitution Entries: {len(rows)}"

    elif rc == "TR10":
        if not ctx["is_class_teacher"]:
            raise PermissionError("Access denied: Class Teacher Consolidated Report is restricted to designated Class Teachers.")
        ct_sec = int(section_id or ctx["class_teacher_sections"][0]["section_id"])
        if ct_sec not in ctx["class_teacher_section_ids"]:
            raise PermissionError("Access denied: you are not Class Teacher of the selected section.")
        pw = tae.get_student_progress_workspace(conn, user, section_id=ct_sec)
        headers = ["Roll", "Student UID", "Name", "Recorded Exams", "Latest Progress", "Teacher Remarks"]
        for st in pw["students"]:
            lat_note = st["progress_notes"][0] if st["progress_notes"] else {}
            rows.append([st["roll_no"], st["student_uid"], st["full_name"], len(st["marks"]), lat_note.get("learning_progress") or "-", lat_note.get("teacher_remarks") or "-"])
        totals = f"Class Students: {len(rows)}"

    # Date filter if date_from / date_to given and column 0 looks like YYYY-MM-DD
    if date_from or date_to:
        df_s, dt_s = date_from.strip(), date_to.strip()
        filtered = []
        for row in rows:
            d_val = ""
            for cell in row[:3]:
                cs = str(cell)
                if len(cs) == 10 and cs[4:5] == "-" and cs[7:8] == "-":
                    d_val = cs
                    break
            if d_val:
                if df_s and d_val < df_s:
                    continue
                if dt_s and d_val > dt_s:
                    continue
            filtered.append(row)
        rows = filtered

    # Text search filter
    if q.strip():
        ql = q.strip().lower()
        rows = [r for r in rows if any(ql in str(c).lower() for c in r)]

    # Sort
    if rows and 0 <= int(sort_by) < len(headers):
        rows.sort(key=lambda r: str(r[int(sort_by)] or "").lower(), reverse=(str(sort_dir).lower() == "desc"))

    total_rows = len(rows)
    ps = max(1, min(500, int(page_size or 100)))
    pg = max(1, int(page or 1))
    start_i = (pg - 1) * ps
    paged_rows = rows[start_i : start_i + ps]

    return {
        "code": rc,
        "title": titles[rc],
        "school_name": "Fuleswari Girls' HS School, Sivasagar, Assam",
        "academic_session": sess_name,
        "teacher_name": tname,
        "generated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "headers": headers,
        "rows": paged_rows,
        "all_rows": rows,
        "total_rows": total_rows,
        "page": pg,
        "page_size": ps,
        "totals": totals,
    }


def export_teacher_report(conn: sqlite3.Connection, pack: dict, *, fmt: str = "pdf", portrait: bool = False) -> tuple[bytes, str]:
    rows = pack.get("all_rows") or pack.get("rows") or []
    headers = pack["headers"]
    rc = pack["code"]
    sub = f"Teacher: {pack['teacher_name']} | Session: {pack['academic_session']} | Date: {pack['generated_at'][:10]} | {pack['totals']}"
    if fmt == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow([pack["school_name"], pack["title"], sub])
        w.writerow(headers)
        w.writerows(rows)
        return buf.getvalue().encode("utf-8-sig"), f"Teacher_{rc}.csv"
    if fmt == "xlsx":
        wb = Workbook()
        ws = wb.add_sheet(rc)
        st_t = wb.style(bold=True, size=12, color="1E3A8A")
        st_h = wb.style(bold=True, color="FFFFFF", fill="1E3A8A", border=True, h="center")
        st_c = wb.style(border=True)
        ws.set(1, 1, f"{pack['school_name']} — {pack['title']}", st_t)
        ws.set(2, 1, sub, st_c)
        for ci, h in enumerate(headers, 1):
            ws.set(4, ci, h, st_h)
            ws.widths[ci] = 19
        for ri, row in enumerate(rows, 5):
            for ci, v in enumerate(row, 1):
                ws.set(ri, ci, v, st_c)
        return wb.to_bytes(), f"Teacher_{rc}.xlsx"
    pdf = tpc.build_teacher_table_pdf(
        conn,
        title=pack["title"].upper(),
        subtitle=sub,
        headers=headers,
        rows=rows,
        portrait=portrait,
        footer_code=rc,
    )
    return pdf, f"Teacher_{rc}.pdf"


# --------------------------------------------------------------------------- Notices & Unified Notification Hub
def get_teacher_notifications_and_notices(conn: sqlite3.Connection, user: dict, *, notice_type: str = "", q: str = "") -> dict:
    ctx = tpc._resolve_teacher_context(conn, user)
    prefs = tpc.get_teacher_preferences(conn, user)
    read_keys = {
        r["notif_key"]
        for r in conn.execute("SELECT notif_key FROM erp_teacher_notifications_read WHERE user_id=?", (ctx["user"]["id"],)).fetchall()
    }

    notices = gc.list_announcements(conn, user, include_drafts=False)
    nt_l = notice_type.strip().upper()
    ql = q.strip().lower()
    if nt_l:
        notices = [n for n in notices if nt_l in str(n.get("category") or "").upper() or nt_l in str(n.get("title") or "").upper()]
    if ql:
        notices = [n for n in notices if ql in str(n.get("title") or "").lower() or ql in str(n.get("body_text") or "").lower()]

    alerts = []
    # 1. System / Timetable / Leave / Correction notifications from erp_timetable_notifications
    for r in conn.execute(
        """SELECT id, category, title, message, is_read, created_at, created_by
           FROM erp_timetable_notifications
           WHERE (target_teacher_id=? OR (target_teacher_id IS NULL AND target_role IN ('teacher','all')))
           ORDER BY id DESC LIMIT 40""",
        (ctx["teacher_id"],),
    ).fetchall():
        nkey = f"tt:{r['id']}"
        cat = str(r["category"] or "GENERAL").upper()
        alerts.append({
            "notif_key": nkey,
            "source": "SYSTEM",
            "category": cat,
            "title": r["title"],
            "message": r["message"],
            "created_at": r["created_at"],
            "is_read": bool(r["is_read"] or nkey in read_keys),
            "raw_id": r["id"],
        })

    # 2. Returned or reviewed Leave alerts
    if ctx["staff_id"] and prefs.get("notify_leaves", 1):
        for lv in conn.execute(
            """SELECT id, leave_type, start_date, end_date, status, review_note, returned_reason, created_at
               FROM erp_staff_leaves
               WHERE staff_id=? AND status IN ('APPROVED','REJECTED','RETURNED')
               ORDER BY id DESC LIMIT 10""",
            (ctx["staff_id"],),
        ).fetchall():
            nkey = f"leave:{lv['id']}:{lv['status']}"
            alerts.append({
                "notif_key": nkey,
                "source": "LEAVE",
                "category": "LEAVE_RETURNED" if lv["status"] == "RETURNED" else "LEAVE_STATUS",
                "title": f"Leave {lv['status']}: {lv['leave_type']} ({lv['start_date']} to {lv['end_date']})",
                "message": lv["returned_reason"] or lv["review_note"] or f"Status updated to {lv['status']}",
                "created_at": lv["created_at"],
                "is_read": nkey in read_keys,
            })

    # 3. Returned or Pending Marks deadlines
    if prefs.get("notify_marks", 1):
        for es in conn.execute(
            """SELECT es.id, es.submission_status, es.instructions, es.exam_date, ex.exam_name,
                      sub.name AS subject_name, c.name || ' - ' || s.name AS section_label
               FROM erp_exam_subjects es
               JOIN erp_exams ex ON ex.id = es.exam_id
               JOIN assignments a ON a.section_id = es.section_id AND a.subject_id = es.subject_id
               JOIN subjects sub ON sub.id = es.subject_id
               JOIN sections s ON s.id = es.section_id
               JOIN classes c ON c.id = s.class_id
               WHERE a.teacher_id=? AND ex.status='ACTIVE' AND COALESCE(es.submission_status,'DRAFT') IN ('DRAFT','RETURNED')
               LIMIT 10""",
            (ctx["teacher_id"],),
        ).fetchall():
            st = es["submission_status"] or "DRAFT"
            nkey = f"marks:{es['id']}:{st}"
            alerts.append({
                "notif_key": nkey,
                "source": "EXAMS",
                "category": "MARKS_RETURNED" if st == "RETURNED" else "MARKS_DEADLINE",
                "title": f"{'Marks Returned for Correction' if st == 'RETURNED' else 'Marks Submission Pending'}: {es['subject_name']} ({es['section_label']})",
                "message": es["instructions"] or f"Exam: {es['exam_name']}",
                "created_at": es["exam_date"] or "",
                "is_read": nkey in read_keys,
            })

    # 4. Notice alerts if enabled
    if prefs.get("notify_notices", 1):
        for n in notices[:10]:
            nkey = f"notice:{n['id']}"
            if not n.get("is_acknowledged"):
                alerts.append({
                    "notif_key": nkey,
                    "source": "NOTICE",
                    "category": n.get("category") or "GENERAL",
                    "title": f"Notice: {n.get('title')}",
                    "message": str(n.get("body_text") or "")[:160],
                    "created_at": n.get("published_at") or n.get("created_at") or "",
                    "is_read": nkey in read_keys,
                })

    unread_alerts = sum(1 for a in alerts if not a["is_read"])
    unread_notices = sum(1 for n in notices if not n.get("is_acknowledged"))
    return {
        "notices": notices,
        "notifications": alerts,
        "unread_notices_count": unread_notices,
        "unread_notifications_count": unread_alerts,
    }


def mark_teacher_notification_read(conn: sqlite3.Connection, user: dict, notif_key: str) -> dict:
    ctx = tpc._resolve_teacher_context(conn, user)
    nk = str(notif_key or "").strip()
    if not nk:
        raise ValueError("notif_key is required.")
    conn.execute(
        "INSERT OR IGNORE INTO erp_teacher_notifications_read (user_id, notif_key) VALUES (?,?)",
        (ctx["user"]["id"], nk),
    )
    if nk.startswith("tt:"):
        try:
            nid = int(nk.split(":", 1)[1])
            conn.execute("UPDATE erp_timetable_notifications SET is_read=1 WHERE id=?", (nid,))
        except Exception:
            pass
    conn.commit()
    return {"notif_key": nk, "is_read": True}
