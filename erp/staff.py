"""Staff Management System: Master Records, Duty Assignments, Service Book, Self-Service & Formal Orders."""

import calendar
import datetime
import hashlib
import json
import os
import re
import sqlite3
import uuid

import admin_modules
from xlsx_writer import Workbook
from . import admin_ops as ops
from . import foundation as ef
from . import master_data as md
from . import upload_security as us

VALID_STAFF_CATS = ("TEACHING", "NON_TEACHING", "ADMINISTRATION", "SUPPORT")
VALID_EMP_TYPES = ("REGULAR", "CONTRACTUAL", "PART_TIME", "DEPUTATION")
VALID_APPT_TYPES = ("SUBSTANTIVE", "CONTRACTUAL", "ADHOC", "FIXED_PAY", "DEPUTATION", "PART_TIME", "HONORARY")
VALID_SERVICE_STATUSES = ("ACTIVE", "ON_LEAVE", "TRANSFERRED", "RETIRED", "RESIGNED")

SERVICE_EVENT_TYPES = (
    "JOINED", "INITIAL_APPOINTMENT", "JOINING_REPORT", "CONFIRMATION",
    "PROMOTION", "DESIGNATION_CHANGE", "PAY_REVISION", "INCREMENT",
    "TRANSFER", "DEPUTATION", "TRAINING", "LEAVE_ENTRY",
    "SUSPENSION", "REINSTATEMENT", "PAY_LEVEL_CHANGE",
    "RETIREMENT", "RESIGNATION", "STATUS_CHANGE", "CORRECTION",
)
LEGACY_DIRECT_SERVICE_EVENTS = ("PROMOTION", "DESIGNATION_CHANGE", "TRANSFER", "RETIREMENT", "RESIGNATION", "STATUS_CHANGE")

SELF_CORRECTION_FIELDS = {
    "full_name_as", "phone", "email", "blood_group",
    "present_address", "permanent_address", "district", "state", "pin_code",
    "emergency_contact", "qualification", "prof_qualification", "family_nominee_json",
}

SENSITIVE_STAFF_FIELDS = ("pan_no", "pran_no", "bank_account_no", "bank_ifsc")


def _mask_val(val: str | None, keep: int = 4) -> str:
    s = str(val or "").strip()
    if not s:
        return ""
    if len(s) <= keep:
        return "X" * len(s)
    return ("X" * max(4, len(s) - keep)) + s[-keep:]


def _has_exam_duties_tables(conn: sqlite3.Connection) -> bool:
    """Guard optional cross-module queries when academics schema has not been initialized."""
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name IN ('erp_exam_duties', 'erp_exams')"
    ).fetchall()
    return len(rows) == 2


def _is_masked_placeholder(val: str | None) -> bool:
    s = str(val or "").strip().upper()
    return bool(s) and (s.startswith("XXXX") or s.startswith("****"))


def _is_privileged_staff_viewer(actor_user: dict | None) -> bool:
    return bool(actor_user and actor_user.get("role") in ("super_admin", "principal"))


def _apply_staff_mask(row_dict: dict, *, allow_raw: bool = False) -> dict:
    d = dict(row_dict)
    d["pan_masked"] = _mask_val(d.get("pan_no"), 4)
    d["pran_masked"] = _mask_val(d.get("pran_no"), 4)
    d["bank_account_masked"] = _mask_val(d.get("bank_account_no"), 4)
    d["bank_ifsc_masked"] = _mask_val(d.get("bank_ifsc"), 4)
    d["sensitive_restricted"] = not allow_raw
    if not allow_raw:
        d["pan_no"] = d["pan_masked"]
        d["pran_no"] = d["pran_masked"]
        d["bank_account_no"] = d["bank_account_masked"]
        d["bank_ifsc"] = d["bank_ifsc_masked"]
    try:
        fam = json.loads(d.get("family_nominee_json") or "{}")
        if not isinstance(fam, dict):
            fam = {}
    except Exception:
        fam = {}
    d["family_nominee"] = fam if allow_raw else ({"nominee_name": fam.get("nominee_name", ""), "relation": fam.get("relation", "")} if fam else {})
    return d


def _calc_default_retirement(dob_iso: str, retire_age: int = 60) -> str:
    s = str(dob_iso or "").strip()
    if not s:
        return ""
    try:
        dob = datetime.date.fromisoformat(s)
        ry = dob.year + int(retire_age)
        last_day = calendar.monthrange(ry, dob.month)[1]
        return datetime.date(ry, dob.month, last_day).isoformat()
    except Exception:
        return ""


def _staff_completeness(row_dict: dict, verified_srv_count: int = 0) -> tuple[int, list[str]]:
    checks = [
        ("Date of Birth", bool(str(row_dict.get("date_of_birth") or "").strip())),
        ("Date of Joining", bool(str(row_dict.get("date_of_joining") or "").strip())),
        ("Designation", bool(str(row_dict.get("designation") or "").strip())),
        ("Qualification", bool(str(row_dict.get("qualification") or "").strip())),
        ("Mobile Number", bool(str(row_dict.get("phone") or "").strip())),
        ("Service Book No", bool(str(row_dict.get("service_book_no") or "").strip())),
        ("Retirement Date", bool(str(row_dict.get("date_of_retirement") or "").strip())),
        ("Verified Service Entry", int(verified_srv_count or 0) > 0),
    ]
    passed = sum(1 for _, ok in checks if ok)
    gaps = [lbl for lbl, ok in checks if not ok]
    return int(round((passed / len(checks)) * 100)), gaps


def _validate_staff_inputs(b: dict, *, creating: bool = False) -> None:
    email = str(b.get("email") or "").strip()
    if email and "@" not in email:
        raise ValueError("Please enter a valid email address.")
    pin = str(b.get("pin_code") or "").strip()
    if pin and not re.match(r"^\d{6}$", pin):
        raise ValueError("PIN code must be 6 digits.")
    if b.get("current_basic_pay") not in (None, ""):
        try:
            bp = float(b.get("current_basic_pay") or 0)
            if bp < 0:
                raise ValueError("Current basic pay cannot be negative.")
        except (TypeError, ValueError):
            raise ValueError("Current basic pay must be a valid number.")
    for df in ("date_of_birth", "date_of_joining", "date_of_appointment", "date_of_joining_school", "date_of_retirement"):
        dv = str(b.get(df) or "").strip()
        if dv:
            try:
                datetime.date.fromisoformat(dv)
            except ValueError:
                raise ValueError(f"{df.replace('_', ' ').title()} must be YYYY-MM-DD.")


def _next_employee_code(conn: sqlite3.Connection) -> str:
    seq = conn.execute("SELECT COUNT(*) FROM erp_staff_profiles").fetchone()[0] + 1
    while True:
        cand = f"EMP-{seq:04d}"
        if not conn.execute("SELECT 1 FROM erp_staff_profiles WHERE LOWER(employee_code)=LOWER(?)", (cand,)).fetchone():
            return cand
        seq += 1


def _resolve_actor_staff(conn: sqlite3.Connection, actor_user: dict | None) -> sqlite3.Row | None:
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


def _notify(conn: sqlite3.Connection, *, target_role: str, target_teacher_id=None, category: str = "STAFF_IMPACT", title: str, message: str, created_by: str = "") -> None:
    try:
        conn.execute(
            """INSERT INTO erp_timetable_notifications (target_role, target_teacher_id, category, title, message, created_by)
               VALUES (?,?,?,?,?,?)""",
            (target_role, target_teacher_id, category, title[:160], message[:500], created_by[:80]),
        )
    except Exception:
        pass


# --------------------------------------------------------------------------- Dashboard KPIs
def get_staff_dashboard(conn: sqlite3.Connection) -> dict:
    md.ensure_master_schema(conn)
    today = datetime.date.today().isoformat()
    six_mo = (datetime.date.today() + datetime.timedelta(days=183)).isoformat()

    base = conn.execute(
        """SELECT
               COUNT(*) AS total_staff,
               SUM(CASE WHEN staff_category='TEACHING' THEN 1 ELSE 0 END) AS teaching_staff,
               SUM(CASE WHEN staff_category IN ('NON_TEACHING','ADMINISTRATION','SUPPORT') THEN 1 ELSE 0 END) AS non_teaching_staff,
               SUM(CASE WHEN service_status='ACTIVE' THEN 1 ELSE 0 END) AS active_staff,
               SUM(CASE WHEN service_status='RETIRED' THEN 1 ELSE 0 END) AS retired_staff,
               SUM(CASE WHEN date_of_retirement != '' AND date_of_retirement >= ? AND date_of_retirement <= ? AND service_status='ACTIVE' THEN 1 ELSE 0 END) AS retiring_soon_6m
           FROM erp_staff_profiles WHERE is_archived=0""",
        (today, six_mo),
    ).fetchone()

    on_leave_today = conn.execute(
        """SELECT COUNT(DISTINCT sp.id)
           FROM erp_staff_profiles sp
           LEFT JOIN erp_staff_leaves l ON l.staff_id = sp.id AND l.status='APPROVED' AND ? BETWEEN l.start_date AND l.end_date
           LEFT JOIN erp_staff_attendance sa ON sa.staff_id = sp.id AND sa.att_date=?
           WHERE sp.is_archived=0 AND (l.id IS NOT NULL OR sa.status='ON_LEAVE')""",
        (today, today),
    ).fetchone()[0]

    pending_leaves = conn.execute(
        "SELECT COUNT(*) FROM erp_staff_leaves WHERE status IN ('PENDING','SUBMITTED')"
    ).fetchone()[0]

    upcoming_gen_duties = conn.execute(
        "SELECT COUNT(*) FROM erp_staff_duties WHERE end_date >= ? AND status IN ('ASSIGNED','IN_PROGRESS')",
        (today,),
    ).fetchone()[0]
    has_exam_tables = _has_exam_duties_tables(conn)
    upcoming_exam_duties = (
        conn.execute(
            "SELECT COUNT(*) FROM erp_exam_duties WHERE duty_date >= ?",
            (today,),
        ).fetchone()[0]
        if has_exam_tables
        else 0
    )

    service_pending_verify = conn.execute(
        "SELECT COUNT(*) FROM erp_staff_service_history WHERE verification_status IN ('DRAFT','SUBMITTED')"
    ).fetchone()[0]
    corrections_pending = conn.execute(
        "SELECT COUNT(*) FROM erp_staff_correction_requests WHERE status='PENDING'"
    ).fetchone()[0]
    leave_types_count = conn.execute("SELECT COUNT(*) FROM erp_leave_types WHERE is_active=1").fetchone()[0]
    duty_categories_count = conn.execute("SELECT COUNT(*) FROM erp_duty_categories WHERE is_active=1").fetchone()[0]
    exam_duty_count = conn.execute("SELECT COUNT(*) FROM erp_exam_duties").fetchone()[0] if has_exam_tables else 0
    total_duties = conn.execute("SELECT COUNT(*) FROM erp_staff_duties").fetchone()[0] + exam_duty_count
    total_docs = conn.execute("SELECT COUNT(*) FROM erp_documents WHERE module_code='staff' AND is_deleted=0").fetchone()[0]

    # Incomplete records calculation
    active_rows = conn.execute(
        """SELECT sp.*,
                  (SELECT COUNT(*) FROM erp_staff_service_history sh WHERE sh.staff_id=sp.id AND sh.verification_status='VERIFIED') AS verified_srv_cnt
           FROM erp_staff_profiles sp WHERE sp.is_archived=0 AND sp.service_status='ACTIVE'"""
    ).fetchall()
    incomplete_cnt = 0
    incomplete_list = []
    for r in active_rows:
        rd = dict(r)
        pct, gaps = _staff_completeness(rd, rd.get("verified_srv_cnt") or 0)
        if pct < 100:
            incomplete_cnt += 1
            if len(incomplete_list) < 10:
                incomplete_list.append({
                    "id": rd["id"],
                    "employee_code": rd["employee_code"],
                    "full_name": rd["full_name"],
                    "designation": rd["designation"],
                    "completeness_pct": pct,
                    "gaps": gaps,
                })

    retiring_list = [
        dict(r)
        for r in conn.execute(
            """SELECT id, employee_code, full_name, designation, date_of_retirement
               FROM erp_staff_profiles
               WHERE is_archived=0 AND service_status='ACTIVE' AND date_of_retirement != '' AND date_of_retirement >= ?
               ORDER BY date_of_retirement ASC LIMIT 8""",
            (today,),
        ).fetchall()
    ]

    return {
        "total_staff": int(base["total_staff"] or 0),
        "teaching_staff": int(base["teaching_staff"] or 0),
        "non_teaching_staff": int(base["non_teaching_staff"] or 0),
        "active_staff": int(base["active_staff"] or 0),
        "on_leave_today": int(on_leave_today or 0),
        "pending_leaves": int(pending_leaves or 0),
        "upcoming_duties": int(upcoming_gen_duties + upcoming_exam_duties),
        "retired_staff": int(base["retired_staff"] or 0),
        "incomplete_service_records": int(incomplete_cnt),
        "retiring_soon_6m": int(base["retiring_soon_6m"] or 0),
        "service_pending_verify": int(service_pending_verify or 0),
        "corrections_pending": int(corrections_pending or 0),
        "leave_types_count": int(leave_types_count or 0),
        "duty_categories_count": int(duty_categories_count or 0),
        "total_duties": int(total_duties or 0),
        "total_docs": int(total_docs or 0),
        "retiring_list": retiring_list,
        "incomplete_list": incomplete_list,
    }


# --------------------------------------------------------------------------- Activity 1: Staff Master Directory & Profile
def list_staff(
    conn: sqlite3.Connection,
    *,
    category: str | None = None,
    service_status: str | None = None,
    department: str | None = None,
    employment_type: str | None = None,
    q: str | None = None,
    include_archived: bool = False,
    incomplete_only: bool = False,
    sort_by: str = "default",
    sort_dir: str = "asc",
    page: int = 1,
    page_size: int = 100,
) -> dict:
    md.ensure_master_schema(conn)
    page = max(1, int(page or 1))
    page_size = max(1, min(250, int(page_size or 100)))

    where = ["1=1"] if include_archived else ["sp.is_archived = 0"]
    args = []
    if category:
        where.append("sp.staff_category = ?")
        args.append(category.strip().upper())
    if service_status:
        where.append("sp.service_status = ?")
        args.append(service_status.strip().upper())
    if department:
        where.append("sp.department = ?")
        args.append(department.strip())
    if employment_type:
        where.append("sp.employment_type = ?")
        args.append(employment_type.strip().upper())
    if q:
        pat = f"%{q.strip()}%"
        where.append("(sp.full_name LIKE ? OR sp.full_name_as LIKE ? OR sp.employee_code LIKE ? OR sp.designation LIKE ? OR sp.department LIKE ? OR sp.specialization_subject LIKE ? OR sp.phone LIKE ?)")
        args.extend([pat, pat, pat, pat, pat, pat, pat])

    wsql = " AND ".join(where)
    direction = "DESC" if str(sort_dir or "").lower() == "desc" else "ASC"
    order_map = {
        "name": f"sp.full_name {direction}",
        "code": f"sp.employee_code {direction}",
        "joining": f"COALESCE(NULLIF(sp.date_of_joining,''),'9999-99-99') {direction}, sp.full_name ASC",
        "retirement": f"COALESCE(NULLIF(sp.date_of_retirement,''),'9999-99-99') {direction}, sp.full_name ASC",
        "load": f"weekly_load {direction}, sp.full_name ASC",
    }
    order_sql = order_map.get(str(sort_by or "default").lower(), "sp.is_archived ASC, CASE sp.service_status WHEN 'ACTIVE' THEN 0 ELSE 1 END, sp.full_name ASC")

    rows = conn.execute(
        f"""SELECT sp.*,
                   u.username, u.role AS user_role,
                   (SELECT COUNT(*) FROM assignments a WHERE a.teacher_id = sp.teacher_id) AS assigned_subjects,
                   (SELECT COALESCE(SUM(periods_per_week), 0) FROM assignments a WHERE a.teacher_id = sp.teacher_id) AS weekly_load,
                   (SELECT COUNT(DISTINCT tt.day || '-' || tt.period) FROM timetable tt WHERE tt.teacher_id = sp.teacher_id) AS scheduled_periods,
                   (SELECT COUNT(*) FROM timetable tt WHERE tt.teacher_id = sp.teacher_id) AS coverage_periods,
                   (SELECT GROUP_CONCAT(c.name || ' - ' || s.name, ', ')
                    FROM sections s JOIN classes c ON c.id = s.class_id
                    WHERE s.class_teacher_id = sp.teacher_id OR s.id = sp.class_teacher_section_id) AS class_teacher_sections,
                   (SELECT COUNT(*) FROM erp_staff_service_history sh WHERE sh.staff_id = sp.id AND sh.verification_status='VERIFIED') AS verified_srv_cnt,
                   (SELECT COUNT(*) FROM erp_documents d WHERE d.module_code='staff' AND d.entity_id=CAST(sp.id AS TEXT) AND d.is_deleted=0) AS doc_count
            FROM erp_staff_profiles sp
            LEFT JOIN users u ON (u.id = sp.user_id OR (sp.user_id IS NULL AND u.teacher_id = sp.teacher_id))
            WHERE {wsql}
            ORDER BY {order_sql}""",
        args,
    ).fetchall()

    items_all = []
    for r in rows:
        d = _apply_staff_mask(dict(r), allow_raw=False)
        pct, gaps = _staff_completeness(d, d.get("verified_srv_cnt") or 0)
        d["completeness_pct"] = pct
        d["completeness_gaps"] = gaps
        if incomplete_only and pct >= 100:
            continue
        items_all.append(d)

    total = len(items_all)
    offset = (page - 1) * page_size
    return {"items": items_all[offset: offset + page_size], "total": total, "page": page, "page_size": page_size}


def get_teacher_timetable_impact(conn: sqlite3.Connection, staff_id: int) -> dict:
    md.ensure_master_schema(conn)
    sp = conn.execute("SELECT * FROM erp_staff_profiles WHERE id=?", (int(staff_id),)).fetchone()
    if not sp:
        raise LookupError("Staff profile not found.")
    tid = sp["teacher_id"]
    if not tid:
        return {
            "has_teacher_link": False,
            "teacher_id": None,
            "assignments_count": 0,
            "weekly_periods": 0,
            "scheduled_slots": 0,
            "class_teacher_sections": [],
            "impacted_sections": [],
        }

    assigns = conn.execute(
        """SELECT a.id, a.section_id, a.periods_per_week,
                  c.name || ' - ' || s.name AS section_label, sub.name AS subject_name,
                  (SELECT COUNT(*) FROM timetable tt WHERE tt.assignment_id = a.id) AS scheduled_count
           FROM assignments a
           JOIN sections s ON s.id = a.section_id
           JOIN classes c ON c.id = s.class_id
           JOIN subjects sub ON sub.id = a.subject_id
           WHERE a.teacher_id = ?
           ORDER BY c.id, s.name, sub.name""",
        (tid,),
    ).fetchall()
    ct_secs = [
        r["label"]
        for r in conn.execute(
            "SELECT c.name || ' - ' || s.name AS label FROM sections s JOIN classes c ON c.id=s.class_id WHERE s.class_teacher_id=?",
            (tid,),
        ).fetchall()
    ]
    return {
        "has_teacher_link": True,
        "teacher_id": tid,
        "assignments_count": len(assigns),
        "weekly_periods": sum(int(a["periods_per_week"]) for a in assigns),
        "scheduled_slots": sum(int(a["scheduled_count"]) for a in assigns),
        "class_teacher_sections": ct_secs,
        "impacted_sections": [dict(a) for a in assigns],
    }


def get_staff_detail(conn: sqlite3.Connection, staff_id: int, actor_user: dict | None = None) -> dict:
    md.ensure_master_schema(conn)
    sid = int(staff_id)
    sp = conn.execute(
        """SELECT sp.*, u.username, u.role AS user_role,
                  (SELECT c.name || ' - ' || s.name FROM sections s JOIN classes c ON c.id=s.class_id WHERE s.id=sp.class_teacher_section_id) AS class_teacher_section_label
           FROM erp_staff_profiles sp
           LEFT JOIN users u ON (u.id = sp.user_id OR (sp.user_id IS NULL AND u.teacher_id = sp.teacher_id))
           WHERE sp.id=?""",
        (sid,),
    ).fetchone()
    if not sp:
        raise LookupError("Staff profile not found.")

    allow_raw = _is_privileged_staff_viewer(actor_user)
    profile = _apply_staff_mask(dict(sp), allow_raw=allow_raw)

    history = [
        dict(r)
        for r in conn.execute(
            """SELECT sh.*, d.original_name AS supporting_doc_name
               FROM erp_staff_service_history sh
               LEFT JOIN erp_documents d ON d.id = sh.supporting_doc_id
               WHERE sh.staff_id=? ORDER BY sh.effective_date DESC, sh.id DESC""",
            (sid,),
        ).fetchall()
    ]
    verified_srv_cnt = sum(1 for h in history if h.get("verification_status") == "VERIFIED")
    pct, gaps = _staff_completeness(profile, verified_srv_cnt)
    profile["completeness_pct"] = pct
    profile["completeness_gaps"] = gaps

    impact = get_teacher_timetable_impact(conn, sid)

    leaves = [
        dict(r)
        for r in conn.execute(
            """SELECT l.*, lt.name AS leave_type_name
               FROM erp_staff_leaves l
               LEFT JOIN erp_leave_types lt ON UPPER(lt.code)=UPPER(l.leave_type)
               WHERE l.staff_id=? ORDER BY l.id DESC LIMIT 50""",
            (sid,),
        ).fetchall()
    ] if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='erp_staff_leaves'").fetchone() else []

    act = admin_modules.get_active_session(conn)
    act_sid = act["id"] if act else None
    balances = [
        dict(r)
        for r in conn.execute(
            """SELECT b.*, lt.name AS leave_type_name
               FROM erp_staff_leave_balances b
               LEFT JOIN erp_leave_types lt ON UPPER(lt.code)=UPPER(b.leave_code)
               WHERE b.staff_id=? AND (? IS NULL OR b.session_id=?)
               ORDER BY lt.sort_order, b.leave_code""",
            (sid, act_sid, act_sid),
        ).fetchall()
    ]

    gen_duties = [
        dict(r)
        for r in conn.execute(
            """SELECT d.*, COALESCE(dc.name, d.duty_category) AS category_label, 'STAFF_DUTY' AS source
               FROM erp_staff_duties d
               LEFT JOIN erp_duty_categories dc ON UPPER(dc.code)=UPPER(d.duty_category)
               WHERE d.staff_id=? ORDER BY d.start_date DESC, d.id DESC LIMIT 60""",
            (sid,),
        ).fetchall()
    ]
    exam_duties = []
    if sp["teacher_id"] and _has_exam_duties_tables(conn):
        exam_duties = [
            dict(r)
            for r in conn.execute(
                """SELECT ed.id, ex.exam_name AS title, ed.duty_date AS start_date, ed.duty_date AS end_date,
                          ed.start_time, ed.end_time, 'Room ' || ed.room_no AS venue, ed.role_type AS duty_category,
                          'EXAM_DUTY' AS source, 'ASSIGNED' AS status, ed.remarks
                   FROM erp_exam_duties ed
                   JOIN erp_exams ex ON ex.id = ed.exam_id
                   WHERE ed.teacher_id=? ORDER BY ed.duty_date DESC, ed.start_time ASC LIMIT 40""",
                (sp["teacher_id"],),
            ).fetchall()
        ]

    att_sum = {"days_marked": 0, "present": 0, "half_day": 0, "on_leave": 0, "absent": 0, "on_duty": 0}
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='erp_staff_attendance'").fetchone():
        ar = conn.execute(
            """SELECT COUNT(*) AS days_marked,
                      SUM(CASE WHEN status='PRESENT' THEN 1 ELSE 0 END) AS present,
                      SUM(CASE WHEN status='HALF_DAY' THEN 1 ELSE 0 END) AS half_day,
                      SUM(CASE WHEN status='ON_LEAVE' THEN 1 ELSE 0 END) AS on_leave,
                      SUM(CASE WHEN status='ABSENT' THEN 1 ELSE 0 END) AS absent,
                      SUM(CASE WHEN status='ON_DUTY' THEN 1 ELSE 0 END) AS on_duty
               FROM erp_staff_attendance WHERE staff_id=?""",
            (sid,),
        ).fetchone()
        if ar:
            att_sum = {k: int(ar[k] or 0) for k in att_sum}

    documents = [
        dict(r)
        for r in conn.execute(
            """SELECT id, entity_type AS document_category, original_name, mime_type, size_bytes, created_at
               FROM erp_documents WHERE module_code='staff' AND entity_id=? AND is_deleted=0 ORDER BY id DESC""",
            (str(sid),),
        ).fetchall()
    ]

    corrections = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM erp_staff_correction_requests WHERE staff_id=? ORDER BY id DESC LIMIT 20",
            (sid,),
        ).fetchall()
    ]

    audit_trail = [
        dict(r)
        for r in conn.execute(
            """SELECT id, actor_username, actor_role, action, summary, reason, created_at
               FROM erp_audit_logs
               WHERE entity_type='erp_staff_profiles' AND entity_id=?
               ORDER BY id DESC LIMIT 25""",
            (str(sid),),
        ).fetchall()
    ]

    return {
        "profile": profile,
        "service_history": history,
        "assignments": impact["impacted_sections"],
        "timetable_impact": impact,
        "leave_history": leaves,
        "leave_balances": balances,
        "duty_history": gen_duties + exam_duties,
        "attendance_summary": att_sum,
        "documents": documents,
        "correction_requests": corrections,
        "audit_trail": audit_trail,
    }


def create_staff_member(conn: sqlite3.Connection, body: dict, actor_user: dict, ip: str = "") -> dict:
    md.ensure_master_schema(conn)
    b = body or {}
    full_name = str(b.get("full_name") or "").strip()
    if not full_name or len(full_name) < 2 or len(full_name) > 100:
        raise ValueError("Staff full name is required (2–100 characters).")
    _validate_staff_inputs(b, creating=True)

    cat = str(b.get("staff_category") or "TEACHING").strip().upper()
    if cat not in VALID_STAFF_CATS:
        raise ValueError("Invalid staff category.")
    emp_type = str(b.get("employment_type") or "REGULAR").strip().upper()
    if emp_type not in VALID_EMP_TYPES:
        raise ValueError("Invalid employment type.")
    appt_type = str(b.get("appointment_type") or "SUBSTANTIVE").strip().upper()
    if appt_type not in VALID_APPT_TYPES:
        appt_type = "SUBSTANTIVE"

    emp_code = str(b.get("employee_code") or "").strip() or _next_employee_code(conn)
    if conn.execute("SELECT 1 FROM erp_staff_profiles WHERE LOWER(employee_code)=LOWER(?)", (emp_code,)).fetchone():
        raise ValueError(f"Employee code '{emp_code}' already exists.")

    dept = str(b.get("department") or "").strip()
    email = str(b.get("email") or "").strip()
    phone = str(b.get("phone") or "").strip()
    designation = str(b.get("designation") or ("Assistant Teacher" if cat == "TEACHING" else "Office Staff")).strip()
    max_wp = int(b.get("max_weekly_periods") or 30)
    if not 1 <= max_wp <= 48:
        raise ValueError("Max weekly periods must be between 1 and 48.")

    teacher_id = b.get("teacher_id")
    if cat == "TEACHING" and not teacher_id:
        tcur = conn.execute(
            "INSERT INTO teachers (name, email, phone, department) VALUES (?,?,?,?)",
            (full_name, email or None, phone or None, dept or None),
        )
        teacher_id = tcur.lastrowid
    elif teacher_id:
        teacher_id = int(teacher_id)

    dob = str(b.get("date_of_birth") or "").strip()
    doj = str(b.get("date_of_joining") or datetime.date.today().isoformat()).strip()
    dor = str(b.get("date_of_retirement") or "").strip() or _calc_default_retirement(dob)
    present_addr = str(b.get("present_address") or b.get("address") or "").strip()
    fam_json = b.get("family_nominee_json")
    if isinstance(b.get("family_nominee"), dict):
        fam_json = json.dumps(b["family_nominee"])
    elif not fam_json:
        fam_json = "{}"
    ct_sec = int(b["class_teacher_section_id"]) if b.get("class_teacher_section_id") else None
    basic_pay = float(b.get("current_basic_pay") or 0)

    cur = conn.execute(
        """INSERT INTO erp_staff_profiles (
               employee_code, teacher_id, full_name, full_name_as, staff_category, designation,
               department, qualification, prof_qualification, specialization_subject, employment_type,
               appointment_type, date_of_birth, date_of_appointment, date_of_joining, date_of_joining_school,
               date_of_retirement, blood_group, nationality, email, phone, address, present_address,
               permanent_address, district, state, pin_code, emergency_contact, max_weekly_periods,
               pay_scale_level, current_basic_pay, academic_role, class_teacher_section_id,
               additional_responsibilities, pan_no, pran_no, bank_account_no, bank_ifsc, bank_name,
               service_book_no, employee_file_no, family_nominee_json, service_status, notes, updated_by
           ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'ACTIVE',?,?)""",
        (
            emp_code, teacher_id, full_name, str(b.get("full_name_as") or "").strip(), cat, designation,
            dept, str(b.get("qualification") or "").strip(), str(b.get("prof_qualification") or "").strip(),
            str(b.get("specialization_subject") or "").strip(), emp_type, appt_type,
            dob, str(b.get("date_of_appointment") or "").strip(), doj,
            str(b.get("date_of_joining_school") or doj).strip(), dor,
            str(b.get("blood_group") or "").strip(), str(b.get("nationality") or "Indian").strip(),
            email, phone, present_addr, present_addr,
            str(b.get("permanent_address") or present_addr).strip(),
            str(b.get("district") or "").strip(), str(b.get("state") or "Assam").strip(),
            str(b.get("pin_code") or "").strip(), str(b.get("emergency_contact") or "").strip(),
            max_wp, str(b.get("pay_scale_level") or "").strip(), basic_pay,
            str(b.get("academic_role") or "").strip(), ct_sec,
            str(b.get("additional_responsibilities") or "").strip(),
            str(b.get("pan_no") or "").strip().upper(), str(b.get("pran_no") or "").strip(),
            str(b.get("bank_account_no") or "").strip(), str(b.get("bank_ifsc") or "").strip().upper(),
            str(b.get("bank_name") or "").strip(), str(b.get("service_book_no") or "").strip(),
            str(b.get("employee_file_no") or "").strip(), str(fam_json),
            str(b.get("notes") or "").strip(), actor_user["username"] if actor_user else "system",
        ),
    )
    staff_id = cur.lastrowid
    is_priv = _is_privileged_staff_viewer(actor_user)
    conn.execute(
        """INSERT INTO erp_staff_service_history (
               staff_id, event_type, effective_date, new_value, order_no, order_date,
               remarks, recorded_by, verification_status, verified_by, verified_at
           ) VALUES (?, 'JOINED', ?, ?, ?, ?, 'Initial staff record created', ?, ?, ?, ?)""",
        (
            staff_id, doj, designation,
            str(b.get("appointment_order_no") or "").strip(),
            str(b.get("date_of_appointment") or doj).strip(),
            actor_user["username"] if actor_user else "system",
            "VERIFIED" if is_priv else "SUBMITTED",
            (actor_user["username"] if is_priv and actor_user else ""),
            (datetime.datetime.utcnow().isoformat(timespec="seconds") if is_priv else ""),
        ),
    )
    ef.log_audit(
        conn, user=actor_user, module_code="staff", action="STAFF_CREATE",
        entity_type="erp_staff_profiles", entity_id=str(staff_id),
        summary=f"Created staff {full_name} ({emp_code}, {cat})",
        after={"employee_code": emp_code, "teacher_id": teacher_id, "designation": designation}, ip=ip,
    )
    conn.commit()
    return get_staff_detail(conn, staff_id, actor_user=actor_user)


def update_staff_member(conn: sqlite3.Connection, staff_id: int, body: dict, actor_user: dict, ip: str = "") -> dict:
    md.ensure_master_schema(conn)
    sid = int(staff_id)
    prev = conn.execute("SELECT * FROM erp_staff_profiles WHERE id=?", (sid,)).fetchone()
    if not prev:
        raise LookupError("Staff profile not found.")
    b = body or {}
    full_name = str(b.get("full_name", prev["full_name"]) or "").strip()
    if not full_name:
        raise ValueError("Staff full name cannot be empty.")
    _validate_staff_inputs(b, creating=False)

    cat = str(b.get("staff_category", prev["staff_category"]) or "TEACHING").strip().upper()
    if cat not in VALID_STAFF_CATS:
        raise ValueError("Invalid staff category.")
    emp_type = str(b.get("employment_type", prev["employment_type"]) or "REGULAR").strip().upper()
    if emp_type not in VALID_EMP_TYPES:
        raise ValueError("Invalid employment type.")
    appt_type = str(b.get("appointment_type", prev["appointment_type"]) or "SUBSTANTIVE").strip().upper()
    if appt_type not in VALID_APPT_TYPES:
        appt_type = prev["appointment_type"] or "SUBSTANTIVE"

    dept = str(b.get("department", prev["department"]) or "").strip()
    email = str(b.get("email", prev["email"]) or "").strip()
    phone = str(b.get("phone", prev["phone"]) or "").strip()
    max_wp = int(b.get("max_weekly_periods", prev["max_weekly_periods"]) or 30)
    if not 1 <= max_wp <= 48:
        raise ValueError("Max weekly periods must be between 1 and 48.")

    dob = str(b.get("date_of_birth", prev["date_of_birth"]) or "").strip()
    dor = str(b.get("date_of_retirement", prev["date_of_retirement"]) or "").strip()
    if not dor and dob:
        dor = _calc_default_retirement(dob)

    present_addr = str(b.get("present_address", b.get("address", prev["present_address"] or prev["address"])) or "").strip()
    fam_json = b.get("family_nominee_json", prev["family_nominee_json"] or "{}")
    if isinstance(b.get("family_nominee"), dict):
        fam_json = json.dumps(b["family_nominee"])

    # Preserve existing sensitive values if payload sends masked placeholder or empty from restricted view
    is_priv = _is_privileged_staff_viewer(actor_user)
    sens = {}
    for col in SENSITIVE_STAFF_FIELDS:
        incoming = b.get(col)
        if incoming is None:
            sens[col] = prev[col] or ""
        elif _is_masked_placeholder(str(incoming)) or (not is_priv and str(incoming).strip() == ""):
            sens[col] = prev[col] or ""
        else:
            val = str(incoming).strip()
            sens[col] = val.upper() if col in ("pan_no", "bank_ifsc") else val

    ct_sec = b.get("class_teacher_section_id", prev["class_teacher_section_id"])
    ct_sec = int(ct_sec) if ct_sec not in (None, "", "null") else None
    basic_pay = float(b.get("current_basic_pay", prev["current_basic_pay"] or 0) or 0)

    conn.execute(
        """UPDATE erp_staff_profiles SET
               full_name=?, full_name_as=?, staff_category=?, designation=?, department=?,
               qualification=?, prof_qualification=?, specialization_subject=?, employment_type=?, appointment_type=?,
               date_of_birth=?, date_of_appointment=?, date_of_joining=?, date_of_joining_school=?, date_of_retirement=?,
               blood_group=?, nationality=?, email=?, phone=?, address=?, present_address=?, permanent_address=?,
               district=?, state=?, pin_code=?, emergency_contact=?, max_weekly_periods=?,
               pay_scale_level=?, current_basic_pay=?, academic_role=?, class_teacher_section_id=?,
               additional_responsibilities=?, pan_no=?, pran_no=?, bank_account_no=?, bank_ifsc=?, bank_name=?,
               service_book_no=?, employee_file_no=?, family_nominee_json=?, notes=?, updated_by=?,
               updated_at=CURRENT_TIMESTAMP
           WHERE id=?""",
        (
            full_name,
            str(b.get("full_name_as", prev["full_name_as"]) or "").strip(),
            cat,
            str(b.get("designation", prev["designation"]) or "").strip(),
            dept,
            str(b.get("qualification", prev["qualification"]) or "").strip(),
            str(b.get("prof_qualification", prev["prof_qualification"]) or "").strip(),
            str(b.get("specialization_subject", prev["specialization_subject"]) or "").strip(),
            emp_type, appt_type, dob,
            str(b.get("date_of_appointment", prev["date_of_appointment"]) or "").strip(),
            str(b.get("date_of_joining", prev["date_of_joining"]) or "").strip(),
            str(b.get("date_of_joining_school", prev["date_of_joining_school"]) or "").strip(),
            dor,
            str(b.get("blood_group", prev["blood_group"]) or "").strip(),
            str(b.get("nationality", prev["nationality"] or "Indian") or "Indian").strip(),
            email, phone, present_addr, present_addr,
            str(b.get("permanent_address", prev["permanent_address"]) or "").strip(),
            str(b.get("district", prev["district"]) or "").strip(),
            str(b.get("state", prev["state"] or "Assam") or "Assam").strip(),
            str(b.get("pin_code", prev["pin_code"]) or "").strip(),
            str(b.get("emergency_contact", prev["emergency_contact"]) or "").strip(),
            max_wp,
            str(b.get("pay_scale_level", prev["pay_scale_level"]) or "").strip(),
            basic_pay,
            str(b.get("academic_role", prev["academic_role"]) or "").strip(),
            ct_sec,
            str(b.get("additional_responsibilities", prev["additional_responsibilities"]) or "").strip(),
            sens["pan_no"], sens["pran_no"], sens["bank_account_no"], sens["bank_ifsc"],
            str(b.get("bank_name", prev["bank_name"]) or "").strip(),
            str(b.get("service_book_no", prev["service_book_no"]) or "").strip(),
            str(b.get("employee_file_no", prev["employee_file_no"]) or "").strip(),
            str(fam_json),
            str(b.get("notes", prev["notes"]) or "").strip(),
            actor_user["username"] if actor_user else "system",
            sid,
        ),
    )

    if prev["teacher_id"]:
        conn.execute(
            "UPDATE teachers SET name=?, email=?, phone=?, department=? WHERE id=?",
            (full_name, email or None, phone or None, dept or None, prev["teacher_id"]),
        )
        from . import teacher_identity as ti
        ti.sync_linked_teacher_records(conn, teacher_id=prev["teacher_id"], official_name=full_name, user_id=prev["user_id"])
    elif prev["user_id"]:
        conn.execute("UPDATE users SET full_name=? WHERE id=?", (full_name, prev["user_id"]))

    ef.log_audit(
        conn, user=actor_user, module_code="staff", action="STAFF_UPDATE",
        entity_type="erp_staff_profiles", entity_id=str(sid),
        summary=f"Updated staff profile {full_name} ({prev['employee_code']})",
        before={"full_name": prev["full_name"], "designation": prev["designation"], "service_status": prev["service_status"]},
        after={"full_name": full_name, "designation": str(b.get("designation", prev["designation"]) or ""), "department": dept},
        ip=ip,
    )
    conn.commit()
    return get_staff_detail(conn, sid, actor_user=actor_user)


def archive_or_restore_staff(conn: sqlite3.Connection, staff_id: int, *, archive: bool, reason: str, actor_user: dict, ip: str = "") -> dict:
    md.ensure_master_schema(conn)
    if not _is_privileged_staff_viewer(actor_user):
        raise PermissionError("Only Principal or Super Admin can archive or restore staff records.")
    sid = int(staff_id)
    sp = conn.execute("SELECT * FROM erp_staff_profiles WHERE id=?", (sid,)).fetchone()
    if not sp:
        raise LookupError("Staff profile not found.")
    rsn = str(reason or "").strip()
    if archive and len(rsn) < 3:
        raise ValueError("Reason (at least 3 characters) is required to archive a staff record.")

    if archive:
        conn.execute(
            "UPDATE erp_staff_profiles SET is_archived=1, archived_by=?, archived_reason=?, updated_by=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (actor_user["username"], rsn, actor_user["username"], sid),
        )
        act_code = "STAFF_ARCHIVE"
        msg = f"Archived staff {sp['full_name']} ({sp['employee_code']})"
    else:
        conn.execute(
            "UPDATE erp_staff_profiles SET is_archived=0, archived_by='', archived_reason='', updated_by=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (actor_user["username"], sid),
        )
        act_code = "STAFF_RESTORE"
        msg = f"Restored staff {sp['full_name']} ({sp['employee_code']})"

    ef.log_audit(
        conn, user=actor_user, module_code="staff", action=act_code,
        entity_type="erp_staff_profiles", entity_id=str(sid),
        summary=msg, reason=rsn, ip=ip,
    )
    conn.commit()
    return get_staff_detail(conn, sid, actor_user=actor_user)


def upload_staff_photo(conn: sqlite3.Connection, staff_id: int, filename: str, raw: bytes, actor_user: dict, ip: str = "") -> dict:
    md.ensure_master_schema(conn)
    sid = int(staff_id)
    sp = conn.execute("SELECT * FROM erp_staff_profiles WHERE id=?", (sid,)).fetchone()
    if not sp:
        raise LookupError("Staff profile not found.")
    orig_name, ext, mime = us.validate_file_signature(filename, raw, allowed_exts={".png", ".jpg", ".jpeg"})
    sha = hashlib.sha256(raw).hexdigest()
    vroot = os.path.join(ef.vault_dir(), "staff", str(sid))
    os.makedirs(vroot, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}{ext}"
    full_path = os.path.join(vroot, stored_name)
    with open(full_path, "wb") as f:
        f.write(raw)
    rel_path = os.path.relpath(full_path, ef.vault_dir())
    cur = conn.execute(
        """INSERT INTO erp_documents (module_code, entity_type, entity_id, original_name, stored_rel_path, mime_type, size_bytes, sha256, uploaded_by)
           VALUES ('staff','PHOTO',?,?,?,?,?,?,?)""",
        (str(sid), orig_name, rel_path, mime, len(raw), sha, actor_user["id"] if actor_user else None),
    )
    doc_id = cur.lastrowid
    conn.execute("UPDATE erp_staff_profiles SET photo_doc_id=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (doc_id, sid))
    ef.log_audit(conn, user=actor_user, module_code="staff", action="STAFF_PHOTO_UPLOAD", entity_type="erp_documents", entity_id=str(doc_id), summary=f"Updated photo for {sp['employee_code']}", ip=ip)
    conn.commit()
    return {"doc_id": doc_id, "original_name": orig_name}


def build_staff_template_xlsx(conn: sqlite3.Connection) -> bytes:
    wb = Workbook()
    ws = wb.add_sheet("Staff Import Template")
    st_h = wb.style(bold=True, color="FFFFFF", fill="1E3A8A", border=True, h="center")
    st_c = wb.style(border=True)
    cols = [
        "Employee Code", "Full Name", "Category", "Designation", "Department",
        "Subject", "Qualification", "Employment Type", "DOB (YYYY-MM-DD)",
        "Joining Date (YYYY-MM-DD)", "Mobile", "Email", "Service Book No",
    ]
    for ci, h in enumerate(cols, start=1):
        ws.set(1, ci, h, st_h)
        ws.widths[ci] = 20
    sample = ["EMP-0901", "Nabanita Sharma", "TEACHING", "Subject Teacher", "Science", "Physics", "M.Sc., B.Ed.", "REGULAR", "1990-04-12", "2018-07-01", "9854001234", "nabanita@example.edu", "SB-2018-09"]
    for ci, v in enumerate(sample, start=1):
        ws.set(2, ci, v, st_c)
    return wb.to_bytes()


def import_staff_bulk(
    conn: sqlite3.Connection,
    raw_bytes: bytes,
    filename: str,
    *,
    commit: bool = False,
    duplicate_strategy: str = "skip",
    actor_user: dict | None = None,
    ip: str = "",
) -> dict:
    md.ensure_master_schema(conn)
    fn = (filename or "").lower()
    if fn.endswith(".xlsx"):
        table = admin_modules._read_xlsx_rows(raw_bytes)
    elif fn.endswith(".csv"):
        table = admin_modules._read_csv_rows(raw_bytes)
    else:
        raise ValueError("Unsupported format. Upload an .xlsx or .csv file.")
    if len(table) < 2:
        raise ValueError("File must include a header row and at least one staff record.")

    headers = [admin_modules._norm_header(h) for h in table[0]]
    aliases = {
        "employee_code": {"employee_code", "emp_code", "employee_id", "emp_id", "code"},
        "full_name": {"full_name", "staff_name", "name", "teacher_name"},
        "staff_category": {"category", "staff_category"},
        "designation": {"designation", "post"},
        "department": {"department", "dept"},
        "specialization_subject": {"subject", "specialization_subject"},
        "qualification": {"qualification", "qual"},
        "employment_type": {"employment_type", "emp_type", "type"},
        "date_of_birth": {"dob", "date_of_birth", "dob_yyyy_mm_dd"},
        "date_of_joining": {"joining_date", "date_of_joining", "joining_date_yyyy_mm_dd", "doj"},
        "phone": {"mobile", "phone", "phone_no", "mobile_no"},
        "email": {"email", "email_id"},
        "service_book_no": {"service_book_no", "sb_no"},
    }
    col_map = {}
    for idx, h in enumerate(headers):
        for target, keys in aliases.items():
            if h in keys and target not in col_map:
                col_map[target] = idx
    if "full_name" not in col_map:
        raise ValueError("Header row must contain 'Full Name' / 'Staff Name'.")

    existing_codes = {
        r["employee_code"].strip().lower(): r["id"]
        for r in conn.execute("SELECT id, employee_code FROM erp_staff_profiles").fetchall()
    }
    valid_rows, duplicate_rows, invalid_rows = [], [], []
    seen_codes = set()
    for rno, row in enumerate(table[1:], start=2):
        if not any(str(c or "").strip() for c in row):
            continue
        rec = {}
        for k, idx in col_map.items():
            rec[k] = str(row[idx] or "").strip() if idx < len(row) else ""
        if len(rec.get("full_name", "")) < 2:
            invalid_rows.append({"row": rno, "reason": "Full name missing or too short", "data": rec})
            continue
        cat = (rec.get("staff_category") or "TEACHING").upper()
        if cat not in VALID_STAFF_CATS:
            cat = "TEACHING"
        rec["staff_category"] = cat
        et = (rec.get("employment_type") or "REGULAR").upper()
        if et not in VALID_EMP_TYPES:
            et = "REGULAR"
        rec["employment_type"] = et
        code = rec.get("employee_code") or ""
        if code and code.lower() in seen_codes:
            duplicate_rows.append({"row": rno, "employee_code": code, "reason": "Duplicate in uploaded file", "data": rec})
            continue
        if code:
            seen_codes.add(code.lower())
        if code and code.lower() in existing_codes:
            duplicate_rows.append({"row": rno, "employee_code": code, "existing_id": existing_codes[code.lower()], "reason": "Employee ID already exists", "data": rec})
            continue
        valid_rows.append({"row": rno, "data": rec})

    summary = {"valid": len(valid_rows), "duplicates": len(duplicate_rows), "invalid": len(invalid_rows)}
    if not commit:
        return {"committed": False, "summary": summary, "valid_preview": valid_rows[:25], "duplicate_rows": duplicate_rows[:25], "invalid_rows": invalid_rows[:25]}

    inserted, updated = 0, 0
    for it in valid_rows:
        create_staff_member(conn, it["data"], actor_user or {"username": "import", "role": "office"}, ip=ip)
        inserted += 1
    if duplicate_strategy == "update":
        for d in duplicate_rows:
            if d.get("existing_id"):
                update_staff_member(conn, int(d["existing_id"]), d["data"], actor_user or {"username": "import", "role": "office"}, ip=ip)
                updated += 1
    ef.log_audit(conn, user=actor_user, module_code="staff", action="STAFF_BULK_IMPORT", entity_type="erp_staff_profiles", entity_id="bulk", summary=f"Staff import committed ({inserted} inserted, {updated} updated)", ip=ip)
    conn.commit()
    return {"committed": True, "summary": summary, "inserted": inserted, "updated": updated}


# --------------------------------------------------------------------------- Activity 4: Verifiable Service Book & Personal Corrections
def record_service_event(conn: sqlite3.Connection, staff_id: int, body: dict, actor_user: dict, ip: str = "") -> dict:
    """Backward-compatible immediate service event helper for Principal/Academic routes."""
    md.ensure_master_schema(conn)
    sid = int(staff_id)
    sp = conn.execute("SELECT * FROM erp_staff_profiles WHERE id=?", (sid,)).fetchone()
    if not sp:
        raise LookupError("Staff profile not found.")
    b = body or {}
    ev = str(b.get("event_type") or "").strip().upper()
    if ev not in SERVICE_EVENT_TYPES:
        raise ValueError("Invalid service event type.")
    eff_date = str(b.get("effective_date") or datetime.date.today().isoformat()).strip()
    new_val = str(b.get("new_value") or "").strip()
    remarks = str(b.get("remarks") or "").strip()

    old_val = sp["designation"] if ev in ("PROMOTION", "DESIGNATION_CHANGE") else sp["service_status"]
    new_status = sp["service_status"]
    new_desig = sp["designation"]
    if ev in ("PROMOTION", "DESIGNATION_CHANGE"):
        if not new_val:
            raise ValueError("New designation is required.")
        new_desig = new_val
    elif ev == "TRANSFER":
        new_status = "TRANSFERRED"
        new_val = new_val or "TRANSFERRED"
    elif ev == "RETIREMENT":
        new_status = "RETIRED"
        new_val = new_val or "RETIRED"
    elif ev == "RESIGNATION":
        new_status = "RESIGNED"
        new_val = new_val or "RESIGNED"
    elif ev == "STATUS_CHANGE":
        cand = (new_val or "ACTIVE").upper()
        if cand not in VALID_SERVICE_STATUSES:
            raise ValueError("Invalid target service status.")
        new_status = cand
        new_val = cand

    uname = actor_user["username"] if actor_user else "system"
    conn.execute(
        "UPDATE erp_staff_profiles SET designation=?, service_status=?, updated_by=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
        (new_desig, new_status, uname, sid),
    )
    conn.execute(
        """INSERT INTO erp_staff_service_history (
               staff_id, event_type, effective_date, old_value, new_value,
               order_no, order_date, supporting_doc_id, remarks, recorded_by,
               verification_status, verified_by, verified_at
           ) VALUES (?,?,?,?,?,?,?,?,?,?,'VERIFIED',?,?)""",
        (
            sid, ev, eff_date, old_val, new_val,
            str(b.get("order_no") or "").strip(), str(b.get("order_date") or "").strip(),
            int(b["supporting_doc_id"]) if b.get("supporting_doc_id") else None,
            remarks, uname, uname, datetime.datetime.utcnow().isoformat(timespec="seconds"),
        ),
    )
    ef.log_audit(
        conn, user=actor_user, module_code="staff", action="STAFF_SERVICE_EVENT",
        entity_type="erp_staff_profiles", entity_id=str(sid),
        summary=f"Recorded {ev} for {sp['full_name']} ({sp['employee_code']}): {old_val} -> {new_val}",
        before={"designation": sp["designation"], "service_status": sp["service_status"]},
        after={"designation": new_desig, "service_status": new_status},
        reason=remarks, ip=ip,
    )
    conn.commit()
    return get_staff_detail(conn, sid, actor_user=actor_user)


def list_service_book(conn: sqlite3.Connection, *, staff_id: int | None = None, verification_status: str | None = None, event_type: str | None = None) -> dict:
    md.ensure_master_schema(conn)
    where = ["sp.is_archived = 0"]
    args = []
    if staff_id:
        where.append("sh.staff_id = ?")
        args.append(int(staff_id))
    if verification_status:
        where.append("sh.verification_status = ?")
        args.append(verification_status.strip().upper())
    if event_type:
        where.append("sh.event_type = ?")
        args.append(event_type.strip().upper())
    items = [
        dict(r)
        for r in conn.execute(
            f"""SELECT sh.*, sp.employee_code, sp.full_name, sp.designation AS current_designation,
                       sp.service_book_no, d.original_name AS supporting_doc_name
                FROM erp_staff_service_history sh
                JOIN erp_staff_profiles sp ON sp.id = sh.staff_id
                LEFT JOIN erp_documents d ON d.id = sh.supporting_doc_id
                WHERE {' AND '.join(where)}
                ORDER BY sh.effective_date DESC, sh.id DESC LIMIT 200""",
            args,
        ).fetchall()
    ]
    return {"items": items}


def add_service_book_entry(conn: sqlite3.Connection, staff_id: int, body: dict, actor_user: dict, ip: str = "") -> dict:
    md.ensure_master_schema(conn)
    sid = int(staff_id)
    sp = conn.execute("SELECT * FROM erp_staff_profiles WHERE id=?", (sid,)).fetchone()
    if not sp:
        raise LookupError("Staff profile not found.")
    b = body or {}
    ev = str(b.get("event_type") or "").strip().upper()
    if ev not in SERVICE_EVENT_TYPES:
        raise ValueError("Invalid service book entry type.")
    eff_date = str(b.get("effective_date") or datetime.date.today().isoformat()).strip()
    try:
        datetime.date.fromisoformat(eff_date)
    except ValueError:
        raise ValueError("Effective date must be YYYY-MM-DD.")
    new_val = str(b.get("new_value") or "").strip()
    old_val = str(b.get("old_value") or "").strip() or (sp["designation"] if ev in ("PROMOTION", "DESIGNATION_CHANGE") else sp["pay_scale_level"] if "PAY" in ev else "")
    req_status = str(b.get("verification_status") or ("SUBMITTED" if b.get("submit_now", True) else "DRAFT")).strip().upper()
    if req_status not in ("DRAFT", "SUBMITTED"):
        req_status = "SUBMITTED"

    cur = conn.execute(
        """INSERT INTO erp_staff_service_history (
               staff_id, event_type, effective_date, old_value, new_value,
               order_no, order_date, supporting_doc_id, remarks, recorded_by, verification_status
           ) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        (
            sid, ev, eff_date, old_val, new_val,
            str(b.get("order_no") or "").strip(),
            str(b.get("order_date") or "").strip(),
            int(b["supporting_doc_id"]) if b.get("supporting_doc_id") else None,
            str(b.get("remarks") or "").strip(),
            actor_user["username"] if actor_user else "system",
            req_status,
        ),
    )
    eid = cur.lastrowid
    if req_status == "SUBMITTED":
        _notify(
            conn,
            target_role="principal",
            category="STAFF_IMPACT",
            title=f"Service Book Verification Needed: {sp['full_name']}",
            message=f"{ev} entry (Order: {b.get('order_no') or '—'}) submitted for Principal verification.",
            created_by=actor_user["username"] if actor_user else "",
        )
    ef.log_audit(conn, user=actor_user, module_code="staff", action="SERVICE_BOOK_CREATE", entity_type="erp_staff_service_history", entity_id=str(eid), summary=f"Created {req_status} service entry {ev} for {sp['employee_code']}", ip=ip)
    conn.commit()
    return dict(conn.execute("SELECT * FROM erp_staff_service_history WHERE id=?", (eid,)).fetchone())


def update_service_book_entry(conn: sqlite3.Connection, entry_id: int, body: dict, actor_user: dict, ip: str = "") -> dict:
    md.ensure_master_schema(conn)
    eid = int(entry_id)
    prev = conn.execute("SELECT * FROM erp_staff_service_history WHERE id=?", (eid,)).fetchone()
    if not prev:
        raise LookupError("Service book entry not found.")
    if prev["verification_status"] == "VERIFIED":
        raise ValueError("Verified service book entries cannot be overwritten. Submit a correction or new superseding entry.")
    b = body or {}
    ev = str(b.get("event_type", prev["event_type"]) or "").strip().upper()
    if ev not in SERVICE_EVENT_TYPES:
        raise ValueError("Invalid event type.")
    new_stat = str(b.get("verification_status", "SUBMITTED" if b.get("submit_now") else prev["verification_status"]) or "DRAFT").strip().upper()
    if new_stat not in ("DRAFT", "SUBMITTED"):
        new_stat = "DRAFT"
    conn.execute(
        """UPDATE erp_staff_service_history SET
               event_type=?, effective_date=?, old_value=?, new_value=?,
               order_no=?, order_date=?, supporting_doc_id=?, remarks=?, verification_status=?
           WHERE id=?""",
        (
            ev,
            str(b.get("effective_date", prev["effective_date"]) or prev["effective_date"]).strip(),
            str(b.get("old_value", prev["old_value"]) or "").strip(),
            str(b.get("new_value", prev["new_value"]) or "").strip(),
            str(b.get("order_no", prev["order_no"]) or "").strip(),
            str(b.get("order_date", prev["order_date"]) or "").strip(),
            int(b["supporting_doc_id"]) if b.get("supporting_doc_id") else prev["supporting_doc_id"],
            str(b.get("remarks", prev["remarks"]) or "").strip(),
            new_stat,
            eid,
        ),
    )
    ef.log_audit(conn, user=actor_user, module_code="staff", action="SERVICE_BOOK_EDIT", entity_type="erp_staff_service_history", entity_id=str(eid), summary=f"Updated draft/returned service entry #{eid}", before=dict(prev), ip=ip)
    conn.commit()
    return dict(conn.execute("SELECT * FROM erp_staff_service_history WHERE id=?", (eid,)).fetchone())


def verify_service_book_entry(conn: sqlite3.Connection, entry_id: int, body: dict, actor_user: dict, ip: str = "") -> dict:
    md.ensure_master_schema(conn)
    if not _is_privileged_staff_viewer(actor_user):
        raise PermissionError("Only Principal or Super Admin can verify or return service book entries.")
    eid = int(entry_id)
    row = conn.execute("SELECT * FROM erp_staff_service_history WHERE id=?", (eid,)).fetchone()
    if not row:
        raise LookupError("Service book entry not found.")
    if row["verification_status"] == "VERIFIED":
        raise ValueError("This service book entry is already verified.")

    b = body or {}
    decision = str(b.get("decision") or "").strip().upper()
    if decision not in ("VERIFIED", "RETURNED", "REJECTED"):
        raise ValueError("Decision must be VERIFIED, RETURNED, or REJECTED.")
    remarks = str(b.get("remarks") or "").strip()
    if decision in ("RETURNED", "REJECTED") and len(remarks) < 3:
        raise ValueError("Remarks (at least 3 characters) are required when returning or rejecting a service entry.")

    sp = conn.execute("SELECT * FROM erp_staff_profiles WHERE id=?", (row["staff_id"],)).fetchone()
    ts = datetime.datetime.utcnow().isoformat(timespec="seconds")
    uname = actor_user["username"]

    conn.execute(
        """UPDATE erp_staff_service_history
           SET verification_status=?, verified_by=?, verified_at=?, verification_remarks=?
           WHERE id=?""",
        (decision, uname, ts, remarks, eid),
    )

    if decision == "VERIFIED" and sp:
        ev = row["event_type"]
        nv = (row["new_value"] or "").strip()
        if ev in ("PROMOTION", "DESIGNATION_CHANGE") and nv:
            conn.execute("UPDATE erp_staff_profiles SET designation=?, updated_by=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (nv, uname, sp["id"]))
        elif ev in ("PAY_REVISION", "PAY_LEVEL_CHANGE", "INCREMENT") and nv:
            conn.execute("UPDATE erp_staff_profiles SET pay_scale_level=?, updated_by=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (nv, uname, sp["id"]))
        elif ev == "TRANSFER":
            conn.execute("UPDATE erp_staff_profiles SET service_status='TRANSFERRED', updated_by=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (uname, sp["id"]))
        elif ev == "RETIREMENT":
            conn.execute("UPDATE erp_staff_profiles SET service_status='RETIRED', updated_by=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (uname, sp["id"]))
        elif ev == "RESIGNATION":
            conn.execute("UPDATE erp_staff_profiles SET service_status='RESIGNED', updated_by=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (uname, sp["id"]))
        elif ev == "REINSTATEMENT":
            conn.execute("UPDATE erp_staff_profiles SET service_status='ACTIVE', updated_by=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (uname, sp["id"]))
        elif ev == "STATUS_CHANGE" and nv.upper() in VALID_SERVICE_STATUSES:
            conn.execute("UPDATE erp_staff_profiles SET service_status=?, updated_by=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (nv.upper(), uname, sp["id"]))

    if sp:
        _notify(
            conn,
            target_role="office",
            target_teacher_id=sp["teacher_id"],
            category="STAFF_IMPACT",
            title=f"Service Entry {decision}: {sp['full_name']}",
            message=f"{row['event_type']} (Effective {row['effective_date']}) marked {decision} by {uname}.",
            created_by=uname,
        )

    ef.log_audit(
        conn, user=actor_user, module_code="staff", action="SERVICE_BOOK_VERIFY",
        entity_type="erp_staff_service_history", entity_id=str(eid),
        summary=f"{decision} service entry #{eid} ({row['event_type']}) for staff #{row['staff_id']}",
        reason=remarks, ip=ip,
    )
    conn.commit()
    return dict(conn.execute("SELECT * FROM erp_staff_service_history WHERE id=?", (eid,)).fetchone())


def submit_personal_correction_request(conn: sqlite3.Connection, staff_id: int | None, body: dict, actor_user: dict, ip: str = "") -> dict:
    md.ensure_master_schema(conn)
    b = body or {}
    if actor_user.get("role") == "teacher":
        sp = _resolve_actor_staff(conn, actor_user)
        if not sp:
            raise LookupError("No staff profile is linked to your account.")
        sid = sp["id"]
    else:
        sid = int(staff_id or b.get("staff_id") or 0)
        sp = conn.execute("SELECT * FROM erp_staff_profiles WHERE id=?", (sid,)).fetchone()
        if not sp:
            raise LookupError("Staff profile not found.")

    raw_changes = b.get("changes") if isinstance(b.get("changes"), dict) else b
    clean_changes = {}
    prev_vals = {}
    for k, v in raw_changes.items():
        if k in SELF_CORRECTION_FIELDS and v is not None:
            new_s = json.dumps(v) if isinstance(v, dict) else str(v).strip()
            old_s = str(sp[k] or "").strip() if k in sp.keys() else ""
            if new_s != old_s:
                clean_changes[k] = new_s
                prev_vals[k] = old_s
    if not clean_changes:
        raise ValueError("Please specify at least one changed personal field.")
    _validate_staff_inputs(clean_changes)
    reason = str(b.get("reason") or "Personal detail update requested").strip()

    cur = conn.execute(
        """INSERT INTO erp_staff_correction_requests
               (staff_id, requested_by_user_id, requested_by, payload_json, previous_json, reason, status)
           VALUES (?,?,?,?,?,?,'PENDING')""",
        (sid, actor_user.get("id"), actor_user.get("username", ""), json.dumps(clean_changes), json.dumps(prev_vals), reason),
    )
    rid = cur.lastrowid
    _notify(
        conn,
        target_role="principal",
        category="STAFF_IMPACT",
        title=f"Personal Detail Correction Request: {sp['full_name']}",
        message=f"Updated fields: {', '.join(clean_changes.keys())}. Reason: {reason}",
        created_by=actor_user.get("username", ""),
    )
    ef.log_audit(conn, user=actor_user, module_code="staff", action="STAFF_CORRECTION_REQUEST", entity_type="erp_staff_correction_requests", entity_id=str(rid), summary=f"Correction request by {sp['employee_code']}", after=clean_changes, ip=ip)
    conn.commit()
    return dict(conn.execute("SELECT * FROM erp_staff_correction_requests WHERE id=?", (rid,)).fetchone())


def list_personal_correction_requests(conn: sqlite3.Connection, *, actor_user: dict, status: str | None = None, staff_id: int | None = None) -> dict:
    md.ensure_master_schema(conn)
    where = ["1=1"]
    args = []
    if actor_user.get("role") == "teacher":
        sp = _resolve_actor_staff(conn, actor_user)
        if not sp:
            return {"items": []}
        where.append("cr.staff_id = ?")
        args.append(sp["id"])
    elif staff_id:
        where.append("cr.staff_id = ?")
        args.append(int(staff_id))
    if status:
        where.append("cr.status = ?")
        args.append(status.strip().upper())

    rows = [
        dict(r)
        for r in conn.execute(
            f"""SELECT cr.*, sp.employee_code, sp.full_name, sp.designation
                FROM erp_staff_correction_requests cr
                JOIN erp_staff_profiles sp ON sp.id = cr.staff_id
                WHERE {' AND '.join(where)}
                ORDER BY CASE cr.status WHEN 'PENDING' THEN 0 ELSE 1 END, cr.id DESC LIMIT 100""",
            args,
        ).fetchall()
    ]
    return {"items": rows}


def review_personal_correction_request(conn: sqlite3.Connection, req_id: int, body: dict, actor_user: dict, ip: str = "") -> dict:
    md.ensure_master_schema(conn)
    if actor_user.get("role") not in ("super_admin", "principal", "office", "academic"):
        raise PermissionError("Only authorized administration can review personal detail corrections.")
    rid = int(req_id)
    cr = conn.execute("SELECT * FROM erp_staff_correction_requests WHERE id=?", (rid,)).fetchone()
    if not cr:
        raise LookupError("Correction request not found.")
    if cr["status"] != "PENDING":
        raise ValueError(f"Correction request is already {cr['status']}.")

    b = body or {}
    decision = str(b.get("decision") or "").strip().upper()
    if decision not in ("APPROVED", "REJECTED"):
        raise ValueError("Decision must be APPROVED or REJECTED.")
    remarks = str(b.get("remarks") or "").strip()
    sp = conn.execute("SELECT * FROM erp_staff_profiles WHERE id=?", (cr["staff_id"],)).fetchone()
    ts = datetime.datetime.utcnow().isoformat(timespec="seconds")
    uname = actor_user.get("username", "")

    if decision == "APPROVED" and sp:
        changes = json.loads(cr["payload_json"] or "{}")
        sets = []
        vals = []
        for k, v in changes.items():
            if k in SELF_CORRECTION_FIELDS:
                sets.append(f"{k}=?")
                vals.append(v)
        if "present_address" in changes:
            sets.append("address=?")
            vals.append(changes["present_address"])
        if sets:
            sets.extend(["updated_by=?", "updated_at=CURRENT_TIMESTAMP"])
            vals.extend([uname, sp["id"]])
            conn.execute(f"UPDATE erp_staff_profiles SET {', '.join(sets)} WHERE id=?", tuple(vals))
            if sp["teacher_id"] and ("phone" in changes or "email" in changes):
                new_em = changes.get("email", sp["email"]) or None
                new_ph = changes.get("phone", sp["phone"]) or None
                conn.execute("UPDATE teachers SET email=?, phone=? WHERE id=?", (new_em, new_ph, sp["teacher_id"]))

    conn.execute(
        "UPDATE erp_staff_correction_requests SET status=?, reviewed_by=?, review_remarks=?, reviewed_at=? WHERE id=?",
        (decision, uname, remarks, ts, rid),
    )
    if sp:
        _notify(
            conn,
            target_role="teacher" if sp["teacher_id"] else "office",
            target_teacher_id=sp["teacher_id"],
            category="STAFF_IMPACT",
            title=f"Profile Correction {decision}",
            message=f"Your personal detail correction request (#{rid}) was {decision} by {uname}.",
            created_by=uname,
        )
    ef.log_audit(conn, user=actor_user, module_code="staff", action="STAFF_CORRECTION_REVIEW", entity_type="erp_staff_correction_requests", entity_id=str(rid), summary=f"{decision} correction request #{rid}", before=json.loads(cr["previous_json"] or "{}"), after=json.loads(cr["payload_json"] or "{}"), reason=remarks, ip=ip)
    conn.commit()
    return dict(conn.execute("SELECT * FROM erp_staff_correction_requests WHERE id=?", (rid,)).fetchone())


def get_my_staff_overview(conn: sqlite3.Connection, actor_user: dict) -> dict:
    """Self-service endpoint for Teachers/Staff to view ONLY their own profile, leaves, duties & service book."""
    md.ensure_master_schema(conn)
    sp = _resolve_actor_staff(conn, actor_user)
    if not sp:
        raise LookupError("No staff profile is linked to your account yet. Ask Principal/Office to link your Employee Code.")
    detail = get_staff_detail(conn, sp["id"], actor_user={"role": actor_user.get("role"), "id": actor_user.get("id")})
    leave_types = [dict(r) for r in conn.execute("SELECT * FROM erp_leave_types WHERE is_active=1 ORDER BY sort_order, name").fetchall()]
    return {**detail, "leave_types": leave_types}


# --------------------------------------------------------------------------- Subject Assignment (Preserved)
def assign_teacher_to_subject(conn: sqlite3.Connection, body: dict, actor_user: dict, ip: str = "") -> dict:
    md.ensure_master_schema(conn)
    b = body or {}
    staff_id = b.get("staff_id")
    teacher_id = b.get("teacher_id")
    subject_id = b.get("subject_id")
    section_id = b.get("section_id")
    ppw = int(b.get("periods_per_week") or 5)
    replace_existing = bool(b.get("replace_existing"))

    if not subject_id or not section_id:
        raise ValueError("Subject and Section are required.")
    if not 1 <= ppw <= 48:
        raise ValueError("Periods per week must be between 1 and 48.")

    sp = None
    if staff_id:
        sp = conn.execute("SELECT * FROM erp_staff_profiles WHERE id=?", (int(staff_id),)).fetchone()
        if not sp:
            raise LookupError("Staff profile not found.")
        teacher_id = sp["teacher_id"]
    elif teacher_id:
        teacher_id = int(teacher_id)
        sp = conn.execute("SELECT * FROM erp_staff_profiles WHERE teacher_id=?", (teacher_id,)).fetchone()
    else:
        raise ValueError("Staff member or teacher is required.")

    if not teacher_id:
        raise ValueError("Selected staff member is not linked to a teaching record.")
    if sp and sp["service_status"] != "ACTIVE":
        raise ValueError(f"Cannot assign subject: staff member '{sp['full_name']}' status is {sp['service_status']}.")

    sub = conn.execute("SELECT id, name, code FROM subjects WHERE id=?", (int(subject_id),)).fetchone()
    sec = conn.execute(
        "SELECT s.id, c.name || ' - ' || s.name AS label FROM sections s JOIN classes c ON c.id=s.class_id WHERE s.id=?",
        (int(section_id),),
    ).fetchone()
    if not sub:
        raise LookupError("Subject not found.")
    if not sec:
        raise LookupError("Section not found.")

    existing = conn.execute(
        "SELECT a.*, t.name AS teacher_name FROM assignments a JOIN teachers t ON t.id=a.teacher_id WHERE a.subject_id=? AND a.section_id=?",
        (sub["id"], sec["id"]),
    ).fetchone()
    if existing and existing["teacher_id"] != teacher_id and not replace_existing:
        raise ValueError(
            f"'{sub['name']}' in {sec['label']} is already assigned to {existing['teacher_name']}. Enable replace_existing to reassign."
        )

    if existing:
        conn.execute(
            "UPDATE assignments SET teacher_id=?, periods_per_week=? WHERE id=?",
            (teacher_id, ppw, existing["id"]),
        )
        aid = existing["id"]
    else:
        cur = conn.execute(
            "INSERT INTO assignments (teacher_id, subject_id, section_id, periods_per_week) VALUES (?,?,?,?)",
            (teacher_id, sub["id"], sec["id"], ppw),
        )
        aid = cur.lastrowid

    total_load = conn.execute(
        "SELECT COALESCE(SUM(periods_per_week), 0) FROM assignments WHERE teacher_id=?",
        (teacher_id,),
    ).fetchone()[0]
    max_wp = sp["max_weekly_periods"] if sp else 30
    overload_warning = f"Weekly load ({total_load}) exceeds configured max ({max_wp})." if total_load > max_wp else ""

    ef.log_audit(
        conn, user=actor_user, module_code="staff", action="TEACHER_SUBJECT_ASSIGN",
        entity_type="assignments", entity_id=str(aid),
        summary=f"Assigned {sp['full_name'] if sp else teacher_id} to {sub['name']} in {sec['label']} ({ppw}/wk)",
        after={"assignment_id": aid, "teacher_id": teacher_id, "subject_id": sub["id"], "section_id": sec["id"], "periods_per_week": ppw},
        ip=ip,
    )
    conn.commit()
    return {
        "ok": True,
        "assignment_id": aid,
        "teacher_id": teacher_id,
        "subject_name": sub["name"],
        "section_label": sec["label"],
        "periods_per_week": ppw,
        "total_weekly_load": total_load,
        "max_weekly_periods": max_wp,
        "overload_warning": overload_warning,
    }


def export_staff_xlsx(conn: sqlite3.Connection) -> bytes:
    res = list_staff(conn, page=1, page_size=2000)
    wb = Workbook()
    ws = wb.add_sheet("Staff Directory")
    st_h = wb.style(bold=True, color="FFFFFF", fill="1E3A8A", border=True, h="center")
    st_c = wb.style(border=True)
    headers = [
        "Employee Code", "Full Name", "Category", "Designation", "Department",
        "Qualification", "Employment Type", "Service Status", "Email", "Phone",
        "Service Book No", "PAN (Masked)", "Assigned Subjects", "Weekly Load", "Scheduled Periods", "Class Teacher",
    ]
    for ci, h in enumerate(headers, start=1):
        ws.set(1, ci, h, st_h)
        ws.widths[ci] = 18
    for ri, s in enumerate(res["items"], start=2):
        vals = [
            s["employee_code"], s["full_name"], s["staff_category"], s["designation"] or "",
            s["department"] or "", s["qualification"] or "", s["employment_type"],
            s["service_status"], s["email"] or "", s["phone"] or "",
            s.get("service_book_no") or "", s.get("pan_masked") or "",
            s["assigned_subjects"] or 0, s["weekly_load"] or 0, s["scheduled_periods"] or 0,
            s["class_teacher_sections"] or "",
        ]
        for ci, v in enumerate(vals, start=1):
            ws.set(ri, ci, v, st_c)
    return wb.to_bytes()


# --------------------------------------------------------------------------- Activity 3: Duty Categories, Conflict-Aware Duties & Orders
def list_duty_categories(conn: sqlite3.Connection) -> list[dict]:
    md.ensure_master_schema(conn)
    return [
        dict(r)
        for r in conn.execute("SELECT * FROM erp_duty_categories ORDER BY sort_order, name").fetchall()
    ]


def save_duty_category(conn: sqlite3.Connection, body: dict, actor_user: dict, ip: str = "") -> dict:
    md.ensure_master_schema(conn)
    b = body or {}
    code = re.sub(r"[^A-Z0-9_]", "_", str(b.get("code") or "").strip().upper())
    name = str(b.get("name") or "").strip()
    if not code or not name:
        raise ValueError("Duty category code and name are required.")
    desc = str(b.get("description") or "").strip()
    is_ex = 1 if b.get("is_exam_related") else 0
    is_act = 1 if b.get("is_active", True) else 0
    conn.execute(
        """INSERT INTO erp_duty_categories (code, name, description, is_exam_related, is_active)
           VALUES (?,?,?,?,?)
           ON CONFLICT(code) DO UPDATE SET name=excluded.name, description=excluded.description,
               is_exam_related=excluded.is_exam_related, is_active=excluded.is_active""",
        (code, name, desc, is_ex, is_act),
    )
    ef.log_audit(conn, user=actor_user, module_code="staff", action="DUTY_CATEGORY_SAVE", entity_type="erp_duty_categories", entity_id=code, summary=f"Saved duty category {name} ({code})", ip=ip)
    conn.commit()
    return dict(conn.execute("SELECT * FROM erp_duty_categories WHERE code=?", (code,)).fetchone())


def _times_overlap(s1: str, e1: str, s2: str, e2: str) -> bool:
    st1 = (s1 or "09:00")[:5]
    et1 = (e1 or "15:00")[:5]
    st2 = (s2 or "09:00")[:5]
    et2 = (e2 or "15:00")[:5]
    return st1 < et2 and st2 < et1


def list_staff_duties(
    conn: sqlite3.Connection,
    *,
    staff_id: int | None = None,
    category: str | None = None,
    status: str | None = None,
    from_date: str | None = None,
    to_date: str | None = None,
) -> dict:
    md.ensure_master_schema(conn)
    where = ["1=1"]
    args = []
    if staff_id:
        where.append("d.staff_id = ?")
        args.append(int(staff_id))
    if category:
        where.append("UPPER(d.duty_category) = ?")
        args.append(category.strip().upper())
    if status:
        where.append("d.status = ?")
        args.append(status.strip().upper())
    if from_date:
        where.append("d.end_date >= ?")
        args.append(from_date.strip())
    if to_date:
        where.append("d.start_date <= ?")
        args.append(to_date.strip())

    duties = [
        dict(r)
        for r in conn.execute(
            f"""SELECT d.*, sp.full_name, sp.employee_code, sp.designation,
                       COALESCE(dc.name, d.duty_category) AS category_label
                FROM erp_staff_duties d
                JOIN erp_staff_profiles sp ON sp.id = d.staff_id
                LEFT JOIN erp_duty_categories dc ON UPPER(dc.code)=UPPER(d.duty_category)
                WHERE {' AND '.join(where)}
                ORDER BY d.start_date DESC, d.start_time ASC, d.id DESC LIMIT 300""",
            tuple(args),
        ).fetchall()
    ]

    ex_where = ["1=1"]
    ex_args = []
    if staff_id:
        sp = conn.execute("SELECT teacher_id FROM erp_staff_profiles WHERE id=?", (int(staff_id),)).fetchone()
        ex_where.append("ed.teacher_id = ?")
        ex_args.append(sp["teacher_id"] if sp and sp["teacher_id"] else -1)
    if from_date:
        ex_where.append("ed.duty_date >= ?")
        ex_args.append(from_date.strip())
    if to_date:
        ex_where.append("ed.duty_date <= ?")
        ex_args.append(to_date.strip())
    exam_duties = (
        [
            dict(r)
            for r in conn.execute(
                f"""SELECT ed.*, ex.exam_name, t.name AS full_name, sp.id AS staff_id, sp.employee_code, sp.designation
                    FROM erp_exam_duties ed
                    JOIN erp_exams ex ON ex.id = ed.exam_id
                    JOIN teachers t ON t.id = ed.teacher_id
                    LEFT JOIN erp_staff_profiles sp ON sp.teacher_id = t.id
                    WHERE {' AND '.join(ex_where)}
                    ORDER BY ed.duty_date DESC, ed.start_time ASC LIMIT 200""",
                tuple(ex_args),
            ).fetchall()
        ]
        if _has_exam_duties_tables(conn)
        else []
    )

    milestones = [
        dict(r)
        for r in conn.execute(
            """SELECT id, employee_code, full_name, staff_category, designation, date_of_birth, date_of_joining, date_of_retirement, service_status
               FROM erp_staff_profiles WHERE is_archived=0
               ORDER BY COALESCE(NULLIF(date_of_retirement,''), '9999-99-99') ASC, full_name ASC"""
        ).fetchall()
    ]
    docs = [
        dict(r)
        for r in conn.execute(
            """SELECT d.id, d.entity_id, d.entity_type AS document_category, d.original_name, d.mime_type, d.size_bytes, d.created_at, sp.full_name, sp.employee_code
               FROM erp_documents d
               LEFT JOIN erp_staff_profiles sp ON CAST(sp.id AS TEXT) = d.entity_id
               WHERE d.module_code='staff' AND d.is_deleted=0
               ORDER BY d.id DESC LIMIT 120"""
        ).fetchall()
    ]
    return {
        "duties": duties,
        "exam_duties": exam_duties,
        "categories": list_duty_categories(conn),
        "milestones": milestones,
        "documents": docs,
    }


def _check_duty_conflicts(conn: sqlite3.Connection, sp: sqlite3.Row, sdate: str, edate: str, stime: str, etime: str, *, exclude_duty_id: int | None = None) -> list[str]:
    conflicts = []
    leave = conn.execute(
        "SELECT id, leave_type, start_date, end_date FROM erp_staff_leaves WHERE staff_id=? AND status='APPROVED' AND start_date <= ? AND end_date >= ?",
        (sp["id"], edate, sdate),
    ).fetchone()
    if leave:
        conflicts.append(f"Staff member has approved {leave['leave_type']} leave ({leave['start_date']} to {leave['end_date']})")

    other_duties = conn.execute(
        """SELECT id, title, start_date, end_date, start_time, end_time FROM erp_staff_duties
           WHERE staff_id=? AND status IN ('ASSIGNED','IN_PROGRESS') AND start_date <= ? AND end_date >= ?""",
        (sp["id"], edate, sdate),
    ).fetchall()
    for od in other_duties:
        if exclude_duty_id and od["id"] == exclude_duty_id:
            continue
        if _times_overlap(stime, etime, od["start_time"], od["end_time"]):
            conflicts.append(f"Overlaps existing duty '{od['title']}' ({od['start_date']} {od['start_time']}-{od['end_time']})")

    if sp["teacher_id"] and _has_exam_duties_tables(conn):
        ex_rows = conn.execute(
            """SELECT ed.id, ex.exam_name, ed.duty_date, ed.start_time, ed.end_time, ed.room_no
               FROM erp_exam_duties ed JOIN erp_exams ex ON ex.id=ed.exam_id
               WHERE ed.teacher_id=? AND ed.duty_date >= ? AND ed.duty_date <= ?""",
            (sp["teacher_id"], sdate, edate),
        ).fetchall()
        for exr in ex_rows:
            if _times_overlap(stime, etime, exr["start_time"], exr["end_time"]):
                conflicts.append(f"Overlaps exam invigilation '{exr['exam_name']}' Room {exr['room_no']} ({exr['duty_date']} {exr['start_time']}-{exr['end_time']})")
    return conflicts


def assign_staff_duty(conn: sqlite3.Connection, body: dict, actor_user: dict, ip: str = "") -> dict | list:
    md.ensure_master_schema(conn)
    b = body or {}
    raw_ids = b.get("staff_ids")
    if isinstance(raw_ids, list) and raw_ids:
        staff_ids = [int(x) for x in raw_ids if str(x).strip()]
    else:
        sid_single = int(b.get("staff_id") or 0)
        staff_ids = [sid_single] if sid_single else []
    if not staff_ids:
        raise ValueError("Please select at least one staff member.")

    cat = str(b.get("duty_category") or "EVENT").strip().upper()
    valid_cat = conn.execute("SELECT 1 FROM erp_duty_categories WHERE UPPER(code)=? AND is_active=1", (cat,)).fetchone()
    if not valid_cat and cat not in ("EXAM", "EVENT", "COMMITTEE", "ADMIN_DUTY", "DISCIPLINE"):
        raise ValueError("Invalid duty_category.")

    title = str(b.get("title") or "").strip()
    sdate = str(b.get("start_date") or "").strip()
    edate = str(b.get("end_date") or sdate).strip()
    stime = str(b.get("start_time") or "09:00").strip()[:5]
    etime = str(b.get("end_time") or "15:00").strip()[:5]
    if not title or not sdate:
        raise ValueError("Duty title and start_date are required.")
    if edate < sdate:
        raise ValueError("end_date cannot be earlier than start_date.")
    if etime <= stime:
        raise ValueError("end_time must be after start_time.")

    prio = str(b.get("priority") or "NORMAL").strip().upper()
    if prio not in ("LOW", "NORMAL", "HIGH", "URGENT"):
        prio = "NORMAL"
    override_reason = str(b.get("override_reason") or "").strip()
    can_override = actor_user and actor_user.get("role") in ("super_admin", "principal")

    act = md.admin_modules.get_active_session(conn)
    act_id = act["id"] if act else None
    order_no = str(b.get("order_no") or "").strip() or f"ORD-DUTY-{datetime.date.today().year}-{int(conn.execute('SELECT COUNT(*) FROM erp_staff_duties').fetchone()[0]) + 1:04d}"

    created_rows = []
    for sid in staff_ids:
        sp = conn.execute("SELECT * FROM erp_staff_profiles WHERE id=?", (sid,)).fetchone()
        if not sp:
            raise LookupError(f"Staff profile #{sid} not found.")
        conflicts = _check_duty_conflicts(conn, sp, sdate, edate, stime, etime)
        if conflicts:
            if not can_override or len(override_reason) < 3:
                raise ValueError(f"{sp['full_name']}: {conflicts[0]}. Conflict override requires Principal approval with a recorded reason.")

        cur = conn.execute(
            """INSERT INTO erp_staff_duties (
                   session_id, staff_id, duty_category, title, start_date, end_date, start_time, end_time,
                   venue, description, instructions, responsible_officer, priority, status, order_no,
                   override_reason, override_by, remarks, assigned_by
               ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,'ASSIGNED',?,?,?,?,?)""",
            (
                act_id, sid, cat, title, sdate, edate, stime, etime,
                str(b.get("venue") or "").strip(),
                str(b.get("description") or "").strip(),
                str(b.get("instructions") or "").strip(),
                str(b.get("responsible_officer") or "").strip(),
                prio, order_no,
                (override_reason if conflicts else ""),
                (actor_user.get("username", "") if conflicts else ""),
                str(b.get("remarks") or "").strip(),
                actor_user.get("username", "") if actor_user else "",
            ),
        )
        did = cur.lastrowid
        dcode = f"DUTY-{did:04d}"
        conn.execute("UPDATE erp_staff_duties SET duty_code=? WHERE id=?", (dcode, did))
        row = dict(conn.execute("SELECT * FROM erp_staff_duties WHERE id=?", (did,)).fetchone())
        created_rows.append(row)
        _notify(
            conn,
            target_role="teacher" if sp["teacher_id"] else "office",
            target_teacher_id=sp["teacher_id"],
            category="STAFF_IMPACT",
            title=f"Duty Assigned ({cat}): {title}",
            message=f"{sdate} ({stime}-{etime}) at {b.get('venue') or 'Campus'}. Order: {order_no}.",
            created_by=actor_user.get("username", "") if actor_user else "",
        )
        ef.log_audit(
            conn, user=actor_user, module_code="staff", action="DUTY_ASSIGN",
            entity_type="erp_staff_duties", entity_id=str(did),
            summary=f"Assigned {cat} duty '{title}' to {sp['employee_code']} ({order_no})",
            after=row, reason=override_reason if conflicts else "", ip=ip,
        )

    conn.commit()
    # Keep single dict return backward compatible when single staff_id sent without staff_ids list
    if len(created_rows) == 1 and not isinstance(raw_ids, list):
        return created_rows[0]
    return {"items": created_rows, "duty": created_rows[0], "order_no": order_no}


def update_staff_duty(conn: sqlite3.Connection, duty_id: int, body: dict, actor_user: dict, ip: str = "") -> dict:
    md.ensure_master_schema(conn)
    did = int(duty_id)
    prev = conn.execute("SELECT * FROM erp_staff_duties WHERE id=?", (did,)).fetchone()
    if not prev:
        raise LookupError("Duty assignment not found.")
    b = body or {}
    new_staff_id = int(b.get("staff_id") or prev["staff_id"])
    new_status = str(b.get("status") or prev["status"] or "ASSIGNED").strip().upper()
    if new_status not in ("ASSIGNED", "IN_PROGRESS", "COMPLETED", "CANCELLED"):
        raise ValueError("Invalid duty status.")
    sdate = str(b.get("start_date") or prev["start_date"]).strip()
    edate = str(b.get("end_date") or prev["end_date"]).strip()
    stime = str(b.get("start_time") or prev["start_time"] or "09:00").strip()[:5]
    etime = str(b.get("end_time") or prev["end_time"] or "15:00").strip()[:5]

    if new_staff_id != prev["staff_id"] and new_status != "CANCELLED":
        sp = conn.execute("SELECT * FROM erp_staff_profiles WHERE id=?", (new_staff_id,)).fetchone()
        if not sp:
            raise LookupError("Target staff member not found.")
        conflicts = _check_duty_conflicts(conn, sp, sdate, edate, stime, etime, exclude_duty_id=did)
        if conflicts:
            raise ValueError(f"Reassignment blocked: {conflicts[0]}")

    conn.execute(
        """UPDATE erp_staff_duties
           SET staff_id=?, status=?, start_date=?, end_date=?, start_time=?, end_time=?,
               venue=?, instructions=?, remarks=?
           WHERE id=?""",
        (
            new_staff_id, new_status, sdate, edate, stime, etime,
            str(b.get("venue", prev["venue"]) or "").strip(),
            str(b.get("instructions", prev["instructions"]) or "").strip(),
            str(b.get("remarks", prev["remarks"]) or "").strip(),
            did,
        ),
    )
    after = dict(conn.execute("SELECT * FROM erp_staff_duties WHERE id=?", (did,)).fetchone())
    ef.log_audit(conn, user=actor_user, module_code="staff", action="DUTY_UPDATE", entity_type="erp_staff_duties", entity_id=str(did), summary=f"Updated duty #{did} ({new_status})", before=dict(prev), after=after, ip=ip)
    conn.commit()
    return after


def get_duty_order_print_data(conn: sqlite3.Connection, *, duty_id: int | None = None, order_no: str | None = None) -> dict:
    md.ensure_master_schema(conn)
    if duty_id:
        base = conn.execute("SELECT * FROM erp_staff_duties WHERE id=?", (int(duty_id),)).fetchone()
        if not base:
            raise LookupError("Duty record not found.")
        target_order = base["order_no"] or base["duty_code"]
        rows = conn.execute(
            """SELECT d.*, sp.full_name, sp.employee_code, sp.designation, sp.department, COALESCE(dc.name, d.duty_category) AS category_label
               FROM erp_staff_duties d
               JOIN erp_staff_profiles sp ON sp.id = d.staff_id
               LEFT JOIN erp_duty_categories dc ON UPPER(dc.code)=UPPER(d.duty_category)
               WHERE (? != '' AND d.order_no = ?) OR d.id = ?
               ORDER BY sp.full_name""",
            (base["order_no"] or "", base["order_no"] or "", int(duty_id)),
        ).fetchall()
    elif order_no:
        target_order = str(order_no).strip()
        rows = conn.execute(
            """SELECT d.*, sp.full_name, sp.employee_code, sp.designation, sp.department, COALESCE(dc.name, d.duty_category) AS category_label
               FROM erp_staff_duties d
               JOIN erp_staff_profiles sp ON sp.id = d.staff_id
               LEFT JOIN erp_duty_categories dc ON UPPER(dc.code)=UPPER(d.duty_category)
               WHERE d.order_no = ? ORDER BY sp.full_name""",
            (target_order,),
        ).fetchall()
        if not rows:
            raise LookupError("No duties found for the requested order number.")
    else:
        raise ValueError("duty_id or order_no is required.")

    items = [dict(r) for r in rows]
    first = items[0]
    return {
        "order_no": target_order or first.get("duty_code") or f"ORD-DUTY-{first['id']}",
        "issue_date": datetime.date.today().isoformat(),
        "title": first["title"],
        "category_label": first["category_label"],
        "start_date": first["start_date"],
        "end_date": first["end_date"],
        "start_time": first.get("start_time") or "09:00",
        "end_time": first.get("end_time") or "15:00",
        "venue": first.get("venue") or "School Campus",
        "description": first.get("description") or "",
        "instructions": first.get("instructions") or "Staff are requested to report 15 minutes prior to schedule and comply with institutional instructions.",
        "responsible_officer": first.get("responsible_officer") or "Principal",
        "items": items,
        "school": {
            "name_en": "FULESHWARI GIRLS' HIGHER SECONDARY SCHOOL",
            "name_as": "ফুলেশ্বৰী ছোৱালী উচ্চতৰ মাধ্যমিক বিদ্যালয়",
            "location": "Sivasagar, Assam — PIN 785640",
        },
    }


def export_duty_order_pdf(conn: sqlite3.Connection, *, duty_id: int | None = None, order_no: str | None = None) -> tuple[bytes, str]:
    data = get_duty_order_print_data(conn, duty_id=duty_id, order_no=order_no)
    lines = [
        (13, True, data["school"]["name_en"]),
        (10, False, data["school"]["location"]),
        (11, True, f"OFFICE DUTY ORDER No: {data['order_no']}   |   Date: {data['issue_date']}"),
        (9.5, False, "-" * 90),
        (10, True, f"Subject: Official Duty Assignment - {data['title']} ({data['category_label']})"),
        (9.5, False, f"Schedule: {data['start_date']} to {data['end_date']}  |  Time: {data['start_time']} - {data['end_time']}  |  Venue: {data['venue']}"),
        (9.5, False, f"Instructions: {data['instructions']}"),
        (9.5, False, " "),
        (9.5, True, "Emp Code   | Name                              | Designation           | Remarks"),
    ]
    for it in data["items"]:
        lines.append((
            9.0, False,
            f"{str(it['employee_code'])[:10]:<10} | {str(it['full_name'])[:32]:<32} | {str(it.get('designation') or '')[:20]:<20} | {str(it.get('remarks') or '')[:18]}",
        ))
    lines.extend([
        (9.5, False, " "),
        (9.5, False, f"Supervising / Responsible Officer: {data['responsible_officer']}"),
        (9.5, False, " "),
        (9.5, True, "Signature of Principal / Authorised Officer                    [Official School Seal]"),
    ])
    fname = f"Duty_Order_{re.sub(r'[^A-Za-z0-9_-]', '_', data['order_no'])}.pdf"
    return ops._build_pdf_bytes(lines), fname


def upload_staff_document(conn: sqlite3.Connection, staff_id: int, filename: str, raw: bytes, mime_type: str, doc_type: str, actor_user: dict, ip: str = "") -> dict:
    md.ensure_master_schema(conn)
    sp = conn.execute("SELECT * FROM erp_staff_profiles WHERE id=?", (int(staff_id),)).fetchone()
    if not sp:
        raise LookupError("Staff profile not found.")
    orig_name, ext, mime = us.validate_file_signature(filename, raw, allowed_exts={".pdf", ".png", ".jpg", ".jpeg", ".docx", ".xlsx"})
    sha = hashlib.sha256(raw).hexdigest()
    vroot = os.path.join(ef.vault_dir(), "staff", str(staff_id))
    os.makedirs(vroot, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}{ext}"
    full_path = os.path.join(vroot, stored_name)
    with open(full_path, "wb") as f:
        f.write(raw)
    rel_path = os.path.relpath(full_path, ef.vault_dir())
    cur = conn.execute(
        """INSERT INTO erp_documents (module_code, entity_type, entity_id, original_name, stored_rel_path, mime_type, size_bytes, sha256, uploaded_by)
           VALUES ('staff',?,?,?,?,?,?,?,?)""",
        (str(doc_type or "SERVICE_DOC").upper(), str(staff_id), orig_name, rel_path, mime, len(raw), sha, actor_user["id"] if actor_user else None),
    )
    doc_id = cur.lastrowid
    ef.log_audit(conn, user=actor_user, module_code="staff", action="DOCUMENT_UPLOAD", entity_type="erp_documents", entity_id=str(doc_id), summary=f"Uploaded staff document '{orig_name}' ({doc_type}) for {sp['employee_code']}", ip=ip)
    conn.commit()
    return {"id": doc_id, "original_name": orig_name, "document_category": str(doc_type or "SERVICE_DOC").upper(), "size_bytes": len(raw)}
