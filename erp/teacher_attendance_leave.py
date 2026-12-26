"""Phase 2 of Teacher Login Portal: Personal Attendance Calendar/Exports, Leave Attachments & Student Attendance Monitoring."""

import calendar
import datetime
import io
import sqlite3

import admin_modules
from xlsx_writer import Workbook
from . import attendance as att
from . import documents_core as dc
from . import foundation as ef
from . import gunotsav_comm as gc
from . import teacher_portal_core as tpc


def _holiday_map(conn: sqlite3.Connection, prefix: str = "") -> dict[str, dict]:
    if not tpc._table_exists(conn, "erp_school_holidays"):
        return {}
    if prefix:
        rows = conn.execute(
            "SELECT holiday_date, title, category FROM erp_school_holidays WHERE holiday_date LIKE ? AND category IN ('HOLIDAY','VACATION')",
            (f"{prefix}%",),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT holiday_date, title, category FROM erp_school_holidays WHERE category IN ('HOLIDAY','VACATION')"
        ).fetchall()
    return {r["holiday_date"]: dict(r) for r in rows}


def get_teacher_personal_attendance(
    conn: sqlite3.Connection,
    user: dict,
    *,
    month: str | None = None,
    year: int | None = None,
) -> dict:
    """Return self-scoped monthly calendar, counts, Present %, and 12-month annual summary."""
    ctx = tpc._resolve_teacher_context(conn, user)
    sid = ctx["staff_id"]
    today = datetime.date.today()
    m_str = (month or today.strftime("%Y-%m")).strip()
    if not att.MONTH_RE.match(m_str):
        raise ValueError("month must be YYYY-MM.")
    yr = int(year or int(m_str[:4]))
    mo = int(m_str[5:7])
    days_in_month = calendar.monthrange(yr, mo)[1]

    hols = _holiday_map(conn, f"{yr:04d}-")
    rec_map = {}
    if sid:
        for r in conn.execute(
            "SELECT * FROM erp_staff_attendance WHERE staff_id=? AND att_date LIKE ? ORDER BY att_date",
            (sid, f"{m_str}-%"),
        ).fetchall():
            rec_map[r["att_date"]] = dict(r)

    cal_days = []
    counted_working = 0
    present_full = 0
    on_duty = 0
    half_day = 0
    on_leave = 0
    absent = 0
    holiday_days = 0
    calendar_working_days = 0

    for d in range(1, days_in_month + 1):
        dt = datetime.date(yr, mo, d)
        ds = dt.isoformat()
        is_sun = dt.weekday() == 6
        h_info = hols.get(ds)
        is_hol = bool(h_info)
        rec = rec_map.get(ds)
        st = (rec["status"] if rec else "")
        if is_sun or is_hol:
            holiday_days += 1
        elif dt <= today:
            calendar_working_days += 1

        # Count only valid non-holiday, non-Sunday marked working days (no double count)
        if not is_sun and not is_hol and st:
            counted_working += 1
            if st == "PRESENT":
                present_full += 1
            elif st == "ON_DUTY":
                on_duty += 1
            elif st == "HALF_DAY":
                half_day += 1
            elif st == "ON_LEAVE":
                on_leave += 1
            elif st == "ABSENT":
                absent += 1

        cal_days.append({
            "day": d,
            "date": ds,
            "weekday": dt.strftime("%a"),
            "is_sunday": is_sun,
            "holiday_title": h_info["title"] if h_info else "",
            "status": st or ("SUNDAY" if is_sun else ("HOLIDAY" if is_hol else "UNMARKED")),
            "remarks": (rec["remarks"] if rec else "") or "",
        })

    present_equiv = float(present_full + on_duty) + (0.5 * half_day)
    present_pct = round((present_equiv / counted_working) * 100.0, 1) if counted_working > 0 else 0.0

    # 12-month annual summary
    annual_months = []
    ann_counted = 0
    ann_pres_equiv = 0.0
    ann_leave = 0
    ann_absent = 0
    yr_recs = {}
    if sid:
        for r in conn.execute(
            "SELECT att_date, status FROM erp_staff_attendance WHERE staff_id=? AND att_date LIKE ?",
            (sid, f"{yr:04d}-%"),
        ).fetchall():
            yr_recs[r["att_date"]] = r["status"]

    for m in range(1, 13):
        mp = f"{yr:04d}-{m:02d}"
        mc, mp_eq, ml, ma = 0, 0.0, 0, 0
        for d in range(1, calendar.monthrange(yr, m)[1] + 1):
            dt = datetime.date(yr, m, d)
            ds = dt.isoformat()
            if dt.weekday() == 6 or ds in hols:
                continue
            st = yr_recs.get(ds)
            if not st:
                continue
            mc += 1
            if st in ("PRESENT", "ON_DUTY"):
                mp_eq += 1.0
            elif st == "HALF_DAY":
                mp_eq += 0.5
            elif st == "ON_LEAVE":
                ml += 1
            elif st == "ABSENT":
                ma += 1
        ann_counted += mc
        ann_pres_equiv += mp_eq
        ann_leave += ml
        ann_absent += ma
        annual_months.append({
            "month": mp,
            "month_label": datetime.date(yr, m, 1).strftime("%b %Y"),
            "counted_working_days": mc,
            "present_days": round(mp_eq, 1),
            "leave_days": ml,
            "absent_days": ma,
            "present_pct": round((mp_eq / mc) * 100.0, 1) if mc > 0 else 0.0,
        })

    return {
        "month": m_str,
        "year": yr,
        "teacher_name": (ctx["staff"] or {}).get("full_name") or ctx["teacher"]["name"],
        "employee_code": (ctx["staff"] or {}).get("employee_code") or "",
        "formula": "Present Percentage = (Present + On Duty + 0.5 x Half Day) / Counted Working Days x 100 (Sundays & Holidays excluded)",
        "counted_working_days": counted_working,
        "calendar_working_days": calendar_working_days,
        "present_count": round(present_equiv, 1),
        "present_days": present_full,
        "on_duty_days": on_duty,
        "half_days": half_day,
        "leave_days": on_leave,
        "absent_days": absent,
        "holiday_sundays": holiday_days,
        "present_pct": present_pct,
        "calendar": cal_days,
        "annual_summary": {
            "year": yr,
            "counted_working_days": ann_counted,
            "present_days": round(ann_pres_equiv, 1),
            "leave_days": ann_leave,
            "absent_days": ann_absent,
            "present_pct": round((ann_pres_equiv / ann_counted) * 100.0, 1) if ann_counted > 0 else 0.0,
            "months": annual_months,
        },
    }


def export_teacher_personal_attendance_xlsx(conn: sqlite3.Connection, user: dict, *, month: str | None = None) -> tuple[bytes, str]:
    data = get_teacher_personal_attendance(conn, user, month=month)
    wb = Workbook()
    ws = wb.add_sheet("Monthly Calendar")
    st_t = wb.style(bold=True, size=13, color="1E3A8A")
    st_h = wb.style(bold=True, color="FFFFFF", fill="1E3A8A", border=True, h="center")
    st_c = wb.style(border=True)
    ws.set(1, 1, f"FULESWARI GIRLS' HS SCHOOL, SIVASAGAR — PERSONAL ATTENDANCE ({data['month']})", st_t)
    ws.set(2, 1, f"Teacher: {data['teacher_name']} ({data['employee_code']}) | Present: {data['present_count']}/{data['counted_working_days']} ({data['present_pct']}%)", st_c)
    headers = ["Date", "Day", "Status", "Holiday / Event", "Remarks"]
    for ci, h in enumerate(headers, 1):
        ws.set(4, ci, h, st_h)
        ws.widths[ci] = 18
    for ri, row in enumerate(data["calendar"], 5):
        vals = [row["date"], row["weekday"], row["status"], row["holiday_title"], row["remarks"]]
        for ci, v in enumerate(vals, 1):
            ws.set(ri, ci, v, st_c)

    ws2 = wb.add_sheet("Annual Summary")
    for ci, h in enumerate(["Month", "Working Days", "Present Days", "Leave Days", "Absent Days", "Present %"], 1):
        ws2.set(1, ci, h, st_h)
        ws2.widths[ci] = 16
    for ri, m in enumerate(data["annual_summary"]["months"], 2):
        vals = [m["month_label"], m["counted_working_days"], m["present_days"], m["leave_days"], m["absent_days"], f"{m['present_pct']}%"]
        for ci, v in enumerate(vals, 1):
            ws2.set(ri, ci, v, st_c)
    return wb.to_bytes(), f"Teacher_Personal_Attendance_{data['month']}.xlsx"


def export_teacher_personal_attendance_pdf(conn: sqlite3.Connection, user: dict, *, month: str | None = None) -> tuple[bytes, str]:
    data = get_teacher_personal_attendance(conn, user, month=month)
    headers = ["Date", "Day", "Status", "Holiday", "Remarks"]
    rows = [[c["date"], c["weekday"], c["status"], c["holiday_title"] or "-", c["remarks"] or "-"] for c in data["calendar"]]
    sub = f"Teacher: {data['teacher_name']} | Month: {data['month']} | Present: {data['present_count']}/{data['counted_working_days']} ({data['present_pct']}%)"
    pdf = tpc.build_teacher_table_pdf(
        conn,
        title="TEACHER PERSONAL ATTENDANCE REPORT",
        subtitle=sub,
        headers=headers,
        rows=rows,
        portrait=True,
        footer_code="TR01",
    )
    return pdf, f"Teacher_Personal_Attendance_{data['month']}.pdf"


# --------------------------------------------------------------------------- Teacher Leave Workspace + Document
def get_teacher_leave_workspace(conn: sqlite3.Connection, user: dict) -> dict:
    ctx = tpc._resolve_teacher_context(conn, user)
    sid = ctx["staff_id"]
    ltypes = att.list_leave_types(conn, active_only=True)
    bals = att.list_leave_balances(conn, actor_user=user) if sid else {"items": []}
    leaves = att.list_leaves(conn, user=user, staff_id=sid) if sid else []
    return {
        "staff_id": sid,
        "leave_types": ltypes,
        "balances": bals.get("items") or [],
        "leaves": leaves,
    }


def upload_leave_supporting_doc(conn: sqlite3.Connection, filename: str, raw_bytes: bytes, mime_type: str, user: dict, *, ip: str = "") -> dict:
    ctx = tpc._resolve_teacher_context(conn, user)
    doc = gc._save_vault_file(
        conn,
        module_code="attendance",
        entity_type="staff_leave_support",
        entity_id=ctx["staff_id"] or ctx["teacher_id"],
        filename=filename,
        raw_bytes=raw_bytes,
        mime_type=mime_type,
        user=user,
        ip=ip,
    )
    conn.commit()
    return doc


def download_leave_supporting_doc(conn: sqlite3.Connection, doc_id: int, user: dict) -> tuple[dict, bytes]:
    tpc._resolve_teacher_context(conn, user)
    return gc._read_vault_file(conn, int(doc_id), "attendance")


# --------------------------------------------------------------------------- Teacher Student Attendance Enhancements
def save_teacher_student_attendance(conn: sqlite3.Connection, body: dict, user: dict, *, ip: str = "") -> dict:
    """Wrap existing attendance marking with working-day policy check and Draft/Submit lock protection."""
    tpc.ensure_teacher_portal_v2_schema(conn)
    b = body or {}
    att_date = att._parse_iso_date(str(b.get("att_date") or ""), "Attendance date")
    date_iso = att_date.isoformat()
    sec_id = int(b.get("section_id") or 0)
    att.check_teacher_section_access(conn, user, sec_id)

    allow_nw = bool(b.get("allow_non_working"))
    if not allow_nw:
        if att_date.weekday() == 6:
            raise ValueError(f"{date_iso} is a Sunday (weekly off). Student attendance cannot be submitted unless explicitly permitted.")
        hol = _holiday_map(conn, date_iso[:5]).get(date_iso)
        if hol:
            raise ValueError(f"{date_iso} is marked as '{hol['title']}' ({hol['category']}). Student attendance cannot be submitted.")

    mode = str(b.get("register_status") or "SUBMITTED").strip().upper()
    if mode not in ("DRAFT", "SUBMITTED"):
        raise ValueError("register_status must be DRAFT or SUBMITTED.")

    # Check if already submitted & locked
    if user.get("role") == "teacher":
        prev = conn.execute(
            "SELECT register_status FROM erp_student_attendance WHERE section_id=? AND att_date=? LIMIT 1",
            (sec_id, date_iso),
        ).fetchone()
        if prev and prev["register_status"] == "SUBMITTED" and not str(b.get("correction_reason") or "").strip():
            raise ValueError("Attendance for this date is already submitted. Enter a correction reason (3+ chars) to audit any status change.")

    res = att.save_student_daily_attendance(conn, b, user, ip=ip)
    conn.execute(
        "UPDATE erp_student_attendance SET register_status=? WHERE section_id=? AND att_date=?",
        (mode, sec_id, date_iso),
    )
    conn.commit()
    res["register_status"] = mode
    return res


def get_teacher_student_monitoring(
    conn: sqlite3.Connection,
    user: dict,
    *,
    section_id: int,
    month: str | None = None,
    threshold_pct: float = 75.0,
) -> dict:
    """Return monthly student attendance summary + configurable low-attendance alerts without subjective labels."""
    ctx = tpc._resolve_teacher_context(conn, user)
    sec_id = int(section_id)
    if sec_id not in ctx["assigned_section_ids"] and user.get("role") not in ("super_admin", "principal", "academic", "office"):
        raise PermissionError("Access denied: you are not assigned to this section.")
    m_str = (month or datetime.date.today().strftime("%Y-%m")).strip()
    rep = att.get_student_monthly_register(conn, section_id=sec_id, month=m_str, user=user)
    items = rep.get("students") or []
    thr = float(threshold_pct or 75.0)
    below = []
    for st in items:
        marked = int(st.get("days_marked") or 0)
        pres = int(st.get("present_days") or 0)
        abs_cnt = int(st.get("absent_days") or 0)
        pct = round((pres / marked) * 100.0, 1) if marked > 0 else 100.0
        st["attendance_pct"] = pct
        st["below_threshold"] = marked > 0 and pct < thr
        if st["below_threshold"]:
            below.append({
                "enrolment_id": st["enrolment_id"],
                "roll_no": st["roll_no"],
                "full_name": st["full_name"],
                "absent_days": abs_cnt,
                "days_marked": marked,
                "attendance_pct": pct,
                "indicator": f"Below {thr:.0f}% threshold",
            })
    return {**rep, "items": items, "threshold_pct": thr, "below_threshold_students": below}
