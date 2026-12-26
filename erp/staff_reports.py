"""Activity 5: Comprehensive 24-Preset + Custom Staff Reports Center (JSON, XLSX, CSV, PDF)."""

import csv
import datetime
import io
import sqlite3

import admin_modules
from xlsx_writer import Workbook
from . import admin_ops as ops
from . import staff as stf


STAFF_REPORT_CATALOG = [
    {"key": "master_register", "title": "1. Staff Master Register", "category": "Directory", "desc": "Complete institutional staff register with masked IDs"},
    {"key": "teaching_register", "title": "2. Teaching Staff Register", "category": "Directory", "desc": "All Teaching staff with subjects, qualifications & weekly loads"},
    {"key": "non_teaching_register", "title": "3. Non-Teaching Staff Register", "category": "Directory", "desc": "Office, Administration & Support staff roster"},
    {"key": "staff_strength", "title": "4. Staff Strength Report", "category": "Analytics", "desc": "Category-wise strength summary (Regular/Contractual & Status)"},
    {"key": "designation_wise", "title": "5. Designation-wise Staff Report", "category": "Analytics", "desc": "Count & breakdown grouped by official designation"},
    {"key": "subject_wise", "title": "6. Subject-wise Teacher Report", "category": "Academic", "desc": "Teachers mapped by subject specialization and timetable load"},
    {"key": "personal_profile_report", "title": "7. Staff Personal Profile Report", "category": "Directory", "desc": "DOB, Blood Group, District, Address & Emergency Contacts"},
    {"key": "leave_register", "title": "8. Staff Leave Register", "category": "Leave", "desc": "Approved & active leave records with reliever & alert counts"},
    {"key": "leave_status_report", "title": "9. Leave Application Status Report", "category": "Leave", "desc": "Pending, Returned, Approved, Rejected & Draft leave status"},
    {"key": "leave_history", "title": "10. Staff Leave History", "category": "Leave", "desc": "Staff-wise cumulative leave days taken & session balances"},
    {"key": "duty_register", "title": "11. Staff Duty Register", "category": "Duties", "desc": "All official administrative, event & committee duties"},
    {"key": "exam_duty_report", "title": "12. Examination Duty Report", "category": "Duties", "desc": "Examination invigilation, room & supervision duty chart"},
    {"key": "event_duty_report", "title": "13. Event Duty Report", "category": "Duties", "desc": "Gunotsav, Union Election, Assembly, Admission & Event duties"},
    {"key": "service_book_summary", "title": "14. Staff Service Book Summary", "category": "Service Book", "desc": "Service book numbers, verification status & total entries"},
    {"key": "appointment_history", "title": "15. Appointment History Report", "category": "Service Book", "desc": "Initial appointments, order numbers, dates & joining records"},
    {"key": "promotion_history", "title": "16. Promotion History Report", "category": "Service Book", "desc": "Verified promotions & designation upgrades"},
    {"key": "transfer_history", "title": "17. Transfer History Report", "category": "Service Book", "desc": "Staff transfer & deputation chronological log"},
    {"key": "training_report", "title": "18. Training Report", "category": "Service Book", "desc": "SCERT, Samagra Shiksha & professional training entries"},
    {"key": "retirement_due", "title": "19. Retirement Due Report", "category": "Compliance", "desc": "Upcoming superannuation schedule & retirement dates"},
    {"key": "active_inactive_staff", "title": "20. Active / Inactive Staff Report", "category": "Compliance", "desc": "Active vs On Leave, Transferred, Retired & Resigned staff"},
    {"key": "document_verification", "title": "21. Staff Document Verification Report", "category": "Compliance", "desc": "Uploaded certificates, orders, photos & pending service verifications"},
    {"key": "record_completion", "title": "22. Staff Record Completion Report", "category": "Compliance", "desc": "Completeness score & missing mandatory service fields"},
    {"key": "workload_duty_summary", "title": "23. Staff-wise Workload & Duty Summary", "category": "Analytics", "desc": "Weekly timetable load, scheduled periods, leave & duty totals"},
    {"key": "custom_report", "title": "24. Custom Staff Report", "category": "Custom", "desc": "Choose custom staff columns and multi-criteria filters"},
]

STAFF_CUSTOM_COLUMNS = [
    ("employee_code", "Emp Code"),
    ("full_name", "Staff Name"),
    ("full_name_as", "Name (Assamese)"),
    ("staff_category", "Category"),
    ("designation", "Designation"),
    ("department", "Department"),
    ("specialization_subject", "Subject"),
    ("qualification", "Qualification"),
    ("prof_qualification", "Prof. Qualification"),
    ("employment_type", "Employment Type"),
    ("appointment_type", "Appointment Type"),
    ("service_status", "Status"),
    ("date_of_birth", "DOB"),
    ("date_of_joining", "Joining Date"),
    ("date_of_retirement", "Retirement Date"),
    ("phone", "Mobile"),
    ("email", "Email"),
    ("district", "District"),
    ("service_book_no", "Service Book No"),
    ("pay_scale_level", "Pay Level"),
    ("pan_masked", "PAN (Masked)"),
    ("bank_account_masked", "Bank A/C (Masked)"),
    ("weekly_load", "Weekly Load"),
    ("scheduled_periods", "Scheduled Periods"),
    ("completeness_pct", "Completion %"),
]


def _filter_staff_rows(conn: sqlite3.Connection, f: dict) -> list[dict]:
    res = stf.list_staff(
        conn,
        category=f.get("staff_category") or None,
        service_status=f.get("service_status") or None,
        employment_type=f.get("employment_type") or None,
        q=f.get("q") or None,
        include_archived=bool(f.get("include_archived")),
        page=1,
        page_size=2500,
    )
    rows = res["items"]
    desig = str(f.get("designation") or "").strip().lower()
    subj = str(f.get("subject") or "").strip().lower()
    if desig:
        rows = [r for r in rows if desig in (r.get("designation") or "").lower()]
    if subj:
        rows = [r for r in rows if subj in (r.get("specialization_subject") or "").lower() or subj in (r.get("department") or "").lower()]
    return rows


def generate_staff_report(conn: sqlite3.Connection, filters: dict | None = None, *, actor_user: dict | None = None) -> dict:
    stf.md.ensure_master_schema(conn)
    f = filters or {}
    rtype = str(f.get("report_type") or "master_register").strip().lower()
    meta = next((m for m in STAFF_REPORT_CATALOG if m["key"] == rtype), None)
    if not meta:
        raise ValueError(f"Unknown report_type '{rtype}'.")

    act = admin_modules.get_active_session(conn)
    sess_id = int(f["session_id"]) if f.get("session_id") else (act["id"] if act else None)
    sess_name = ""
    if sess_id:
        srow = conn.execute("SELECT session_name FROM academic_sessions WHERE id=?", (sess_id,)).fetchone()
        sess_name = srow["session_name"] if srow else ""

    staff_rows = _filter_staff_rows(conn, f)
    staff_ids_set = {r["id"] for r in staff_rows}
    q_txt = str(f.get("q") or "").strip().lower()
    ltype_f = str(f.get("leave_type") or "").strip().upper()
    lstat_f = str(f.get("leave_status") or "").strip().upper()
    dcat_f = str(f.get("duty_category") or "").strip().upper()
    ddate_f = str(f.get("duty_date") or "").strip()
    sentry_f = str(f.get("service_entry_type") or "").strip().upper()

    columns: list[str] = []
    rows: list[list] = []

    if rtype == "teaching_register":
        columns = ["Emp Code", "Teacher Name", "Designation", "Department", "Subject", "Qualification", "Weekly Load", "Scheduled", "Class Teacher", "Status"]
        rows = [
            [r["employee_code"], r["full_name"], r["designation"] or "—", r["department"] or "—", r.get("specialization_subject") or "—", r.get("qualification") or "—", r.get("weekly_load") or 0, r.get("scheduled_periods") or 0, r.get("class_teacher_sections") or "—", r["service_status"]]
            for r in staff_rows if r["staff_category"] == "TEACHING"
        ]

    elif rtype == "non_teaching_register":
        columns = ["Emp Code", "Staff Name", "Category", "Designation", "Department", "Emp Type", "Joining Date", "Mobile", "Service Book No", "Status"]
        rows = [
            [r["employee_code"], r["full_name"], r["staff_category"], r["designation"] or "—", r["department"] or "—", r["employment_type"], r.get("date_of_joining") or "—", r.get("phone") or "—", r.get("service_book_no") or "—", r["service_status"]]
            for r in staff_rows if r["staff_category"] != "TEACHING"
        ]

    elif rtype == "staff_strength":
        columns = ["Staff Category", "Total", "Regular", "Contractual / Other", "Active", "On Leave", "Retired / Inactive"]
        buckets = {}
        for r in staff_rows:
            k = r["staff_category"]
            b = buckets.setdefault(k, {"tot": 0, "reg": 0, "oth": 0, "act": 0, "onl": 0, "ina": 0})
            b["tot"] += 1
            if r["employment_type"] == "REGULAR":
                b["reg"] += 1
            else:
                b["oth"] += 1
            if r["service_status"] == "ACTIVE":
                b["act"] += 1
            elif r["service_status"] == "ON_LEAVE":
                b["onl"] += 1
            else:
                b["ina"] += 1
        rows = [[k, v["tot"], v["reg"], v["oth"], v["act"], v["onl"], v["ina"]] for k, v in sorted(buckets.items())]

    elif rtype == "designation_wise":
        columns = ["Designation", "Total Staff", "Teaching", "Non-Teaching / Admin", "Active Count"]
        buckets = {}
        for r in staff_rows:
            k = (r.get("designation") or "Unassigned").strip() or "Unassigned"
            b = buckets.setdefault(k, {"tot": 0, "t": 0, "nt": 0, "act": 0})
            b["tot"] += 1
            if r["staff_category"] == "TEACHING":
                b["t"] += 1
            else:
                b["nt"] += 1
            if r["service_status"] == "ACTIVE":
                b["act"] += 1
        rows = [[k, v["tot"], v["t"], v["nt"], v["act"]] for k, v in sorted(buckets.items())]

    elif rtype == "subject_wise":
        columns = ["Department / Subject", "Emp Code", "Teacher Name", "Designation", "Assigned Subjects", "Weekly Load", "Status"]
        rows = [
            [r.get("specialization_subject") or r.get("department") or "General", r["employee_code"], r["full_name"], r["designation"] or "—", r.get("assigned_subjects") or 0, r.get("weekly_load") or 0, r["service_status"]]
            for r in staff_rows if r["staff_category"] == "TEACHING"
        ]

    elif rtype == "personal_profile_report":
        columns = ["Emp Code", "Staff Name", "Name (Assamese)", "DOB", "Blood Group", "Mobile", "District & State", "Address", "Emergency Contact"]
        rows = [
            [r["employee_code"], r["full_name"], r.get("full_name_as") or "—", r.get("date_of_birth") or "—", r.get("blood_group") or "—", r.get("phone") or "—", f"{r.get('district') or 'Sivasagar'}, {r.get('state') or 'Assam'}", r.get("present_address") or r.get("address") or "—", r.get("emergency_contact") or "—"]
            for r in staff_rows
        ]

    elif rtype in ("leave_register", "leave_status_report"):
        lrows = conn.execute(
            """SELECT l.*, sp.employee_code, sp.full_name, sp.designation, COALESCE(lt.name, l.leave_type) AS lt_name, rsp.full_name AS reliever_name
               FROM erp_staff_leaves l
               JOIN erp_staff_profiles sp ON sp.id = l.staff_id
               LEFT JOIN erp_leave_types lt ON UPPER(lt.code)=UPPER(l.leave_type)
               LEFT JOIN erp_staff_profiles rsp ON rsp.id = l.reliever_staff_id
               ORDER BY l.id DESC LIMIT 400"""
        ).fetchall()
        columns = ["Leave #", "Emp Code", "Staff Name", "Leave Type", "From Date", "To Date", "Days", "Status", "Reliever", "Reviewed By"]
        for lr in lrows:
            if staff_ids_set and lr["staff_id"] not in staff_ids_set:
                continue
            if rtype == "leave_register" and lr["status"] != "APPROVED":
                continue
            if ltype_f and str(lr["leave_type"]).upper() != ltype_f:
                continue
            if lstat_f and str(lr["status"]).upper() != lstat_f:
                continue
            rows.append([lr["id"], lr["employee_code"], lr["full_name"], lr["lt_name"], lr["start_date"], lr["end_date"], lr["days_count"], lr["status"], lr["reliever_name"] or "—", lr["reviewed_by"] or "—"])

    elif rtype == "leave_history":
        columns = ["Emp Code", "Staff Name", "Designation", "Total Apps", "Approved Days", "Pending Apps", "Rejected / Returned"]
        lmap = {}
        for lr in conn.execute("SELECT staff_id, status, days_count FROM erp_staff_leaves").fetchall():
            b = lmap.setdefault(lr["staff_id"], {"tot": 0, "app_d": 0.0, "pen": 0, "rej": 0})
            b["tot"] += 1
            if lr["status"] == "APPROVED":
                b["app_d"] += float(lr["days_count"] or 0)
            elif lr["status"] in ("PENDING", "SUBMITTED"):
                b["pen"] += 1
            elif lr["status"] in ("REJECTED", "RETURNED"):
                b["rej"] += 1
        for r in staff_rows:
            b = lmap.get(r["id"], {"tot": 0, "app_d": 0.0, "pen": 0, "rej": 0})
            rows.append([r["employee_code"], r["full_name"], r["designation"] or "—", b["tot"], b["app_d"], b["pen"], b["rej"]])

    elif rtype in ("duty_register", "event_duty_report"):
        drows = conn.execute(
            """SELECT d.*, sp.employee_code, sp.full_name, sp.designation, COALESCE(dc.name, d.duty_category) AS cat_name
               FROM erp_staff_duties d
               JOIN erp_staff_profiles sp ON sp.id = d.staff_id
               LEFT JOIN erp_duty_categories dc ON UPPER(dc.code)=UPPER(d.duty_category)
               ORDER BY d.start_date DESC, d.id DESC LIMIT 400"""
        ).fetchall()
        columns = ["Duty Code", "Order No", "Emp Code", "Staff Name", "Category", "Title", "Dates", "Time", "Venue", "Status"]
        for dr in drows:
            if staff_ids_set and dr["staff_id"] not in staff_ids_set:
                continue
            if rtype == "event_duty_report" and str(dr["duty_category"]).upper() in ("EXAM", "INVIGILATION", "CENTRE_SUPERINTENDENT", "EXAM_ROOM_DUTY"):
                continue
            if dcat_f and str(dr["duty_category"]).upper() != dcat_f:
                continue
            if ddate_f and not (dr["start_date"] <= ddate_f <= dr["end_date"]):
                continue
            rows.append([dr["duty_code"] or f"DUTY-{dr['id']}", dr["order_no"] or "—", dr["employee_code"], dr["full_name"], dr["cat_name"], dr["title"], f"{dr['start_date']} to {dr['end_date']}", f"{dr['start_time']}-{dr['end_time']}", dr["venue"] or "—", dr["status"]])

    elif rtype == "exam_duty_report":
        edrows = conn.execute(
            """SELECT ed.*, ex.exam_name, t.name AS full_name, sp.id AS staff_id, sp.employee_code
               FROM erp_exam_duties ed
               JOIN erp_exams ex ON ex.id = ed.exam_id
               JOIN teachers t ON t.id = ed.teacher_id
               LEFT JOIN erp_staff_profiles sp ON sp.teacher_id = t.id
               ORDER BY ed.duty_date DESC, ed.start_time ASC LIMIT 400"""
        ).fetchall()
        gdrows = conn.execute(
            """SELECT d.*, sp.employee_code, sp.full_name, dc.name AS cat_name
               FROM erp_staff_duties d
               JOIN erp_staff_profiles sp ON sp.id = d.staff_id
               LEFT JOIN erp_duty_categories dc ON UPPER(dc.code)=UPPER(d.duty_category)
               WHERE UPPER(d.duty_category) IN ('EXAM','INVIGILATION','CENTRE_SUPERINTENDENT','EXAM_ROOM_DUTY')
               ORDER BY d.start_date DESC"""
        ).fetchall()
        columns = ["Source", "Exam / Duty Title", "Role", "Emp Code", "Staff Name", "Date", "Shift / Time", "Room / Venue"]
        for ed in edrows:
            if ddate_f and ed["duty_date"] != ddate_f:
                continue
            if q_txt and q_txt not in (ed["full_name"] or "").lower() and q_txt not in (ed["exam_name"] or "").lower():
                continue
            rows.append(["EXAM_MODULE", ed["exam_name"], ed["role_type"], ed["employee_code"] or "—", ed["full_name"], ed["duty_date"], f"{ed['start_time']}-{ed['end_time']}", f"Room {ed['room_no']}"])
        for gd in gdrows:
            if ddate_f and not (gd["start_date"] <= ddate_f <= gd["end_date"]):
                continue
            rows.append(["STAFF_DUTY", gd["title"], gd["cat_name"] or gd["duty_category"], gd["employee_code"], gd["full_name"], gd["start_date"], f"{gd['start_time']}-{gd['end_time']}", gd["venue"] or "—"])

    elif rtype in ("service_book_summary", "appointment_history", "promotion_history", "transfer_history", "training_report"):
        ev_filter_map = {
            "appointment_history": ("JOINED", "INITIAL_APPOINTMENT", "JOINING_REPORT", "CONFIRMATION"),
            "promotion_history": ("PROMOTION", "DESIGNATION_CHANGE"),
            "transfer_history": ("TRANSFER", "DEPUTATION"),
            "training_report": ("TRAINING",),
        }
        if rtype == "service_book_summary":
            columns = ["Emp Code", "Staff Name", "Service Book No", "File No", "Total Entries", "Verified Entries", "Pending Verify", "Status"]
            smap = {}
            for sr in conn.execute("SELECT staff_id, verification_status FROM erp_staff_service_history").fetchall():
                b = smap.setdefault(sr["staff_id"], {"tot": 0, "ver": 0, "pen": 0})
                b["tot"] += 1
                if sr["verification_status"] == "VERIFIED":
                    b["ver"] += 1
                elif sr["verification_status"] in ("DRAFT", "SUBMITTED"):
                    b["pen"] += 1
            for r in staff_rows:
                b = smap.get(r["id"], {"tot": 0, "ver": 0, "pen": 0})
                rows.append([r["employee_code"], r["full_name"], r.get("service_book_no") or "Pending", r.get("employee_file_no") or "—", b["tot"], b["ver"], b["pen"], r["service_status"]])
        else:
            allowed_evs = ev_filter_map[rtype]
            srows = conn.execute(
                """SELECT sh.*, sp.employee_code, sp.full_name, sp.designation
                   FROM erp_staff_service_history sh
                   JOIN erp_staff_profiles sp ON sp.id = sh.staff_id
                   ORDER BY sh.effective_date DESC, sh.id DESC LIMIT 400"""
            ).fetchall()
            columns = ["Emp Code", "Staff Name", "Event Type", "Effective Date", "Order No", "Previous Value", "New Value", "Verification", "Verified By"]
            for sr in srows:
                if sr["event_type"] not in allowed_evs:
                    continue
                if sentry_f and sr["event_type"] != sentry_f:
                    continue
                if staff_ids_set and sr["staff_id"] not in staff_ids_set:
                    continue
                rows.append([sr["employee_code"], sr["full_name"], sr["event_type"], sr["effective_date"], sr["order_no"] or "—", sr["old_value"] or "—", sr["new_value"] or "—", sr["verification_status"], sr["verified_by"] or "—"])

    elif rtype == "retirement_due":
        columns = ["Emp Code", "Staff Name", "Designation", "DOB", "Joining Date", "Retirement Date", "Service Status"]
        sorted_r = sorted(staff_rows, key=lambda x: (x.get("date_of_retirement") or "9999-99-99", x["full_name"]))
        rows = [[r["employee_code"], r["full_name"], r["designation"] or "—", r.get("date_of_birth") or "—", r.get("date_of_joining") or "—", r.get("date_of_retirement") or "Not Set", r["service_status"]] for r in sorted_r]

    elif rtype == "active_inactive_staff":
        columns = ["Emp Code", "Staff Name", "Category", "Designation", "Service Status", "Archived?", "Remarks / Reason"]
        rows = [[r["employee_code"], r["full_name"], r["staff_category"], r["designation"] or "—", r["service_status"], "Yes" if r["is_archived"] else "No", r.get("archived_reason") or r.get("notes") or "—"] for r in staff_rows]

    elif rtype == "document_verification":
        columns = ["Emp Code", "Staff Name", "Vault Documents", "Verified Service Entries", "Service Book No", "PAN (Masked)"]
        rows = [[r["employee_code"], r["full_name"], r.get("doc_count") or 0, r.get("verified_srv_cnt") or 0, r.get("service_book_no") or "Missing", r.get("pan_masked") or "Missing"] for r in staff_rows]

    elif rtype == "record_completion":
        columns = ["Emp Code", "Staff Name", "Designation", "Completion %", "Missing Fields / Verification Gaps"]
        rows = [[r["employee_code"], r["full_name"], r["designation"] or "—", f"{r['completeness_pct']}%", ", ".join(r.get("completeness_gaps") or []) or "Complete"] for r in staff_rows]

    elif rtype == "workload_duty_summary":
        d_cnt = {}
        for r in conn.execute("SELECT staff_id, COUNT(*) AS cnt FROM erp_staff_duties WHERE status != 'CANCELLED' GROUP BY staff_id").fetchall():
            d_cnt[r["staff_id"]] = int(r["cnt"] or 0)
        l_cnt = {}
        for r in conn.execute("SELECT staff_id, COALESCE(SUM(days_count),0) AS days FROM erp_staff_leaves WHERE status='APPROVED' GROUP BY staff_id").fetchall():
            l_cnt[r["staff_id"]] = float(r["days"] or 0)
        columns = ["Emp Code", "Staff Name", "Category", "Assigned Subjects", "Weekly Load", "Max Load", "Scheduled Periods", "Duties Assigned", "Approved Leave Days"]
        rows = [[r["employee_code"], r["full_name"], r["staff_category"], r.get("assigned_subjects") or 0, r.get("weekly_load") or 0, r.get("max_weekly_periods") or 30, r.get("scheduled_periods") or 0, d_cnt.get(r["id"], 0), l_cnt.get(r["id"], 0)] for r in staff_rows]

    elif rtype == "custom_report":
        req_cols = f.get("columns") or ["employee_code", "full_name", "staff_category", "designation", "department", "phone", "service_status"]
        cmap = dict(STAFF_CUSTOM_COLUMNS)
        valid_keys = [k for k in req_cols if k in cmap] or ["employee_code", "full_name", "designation", "service_status"]
        columns = [cmap[k] for k in valid_keys]
        rows = [[r.get(k) if r.get(k) not in (None, "") else "—" for k in valid_keys] for r in staff_rows]

    else:
        # master_register
        columns = ["Emp Code", "Staff Name", "Assamese Name", "Category", "Designation", "Department", "Qualification", "Emp Type", "Joining Date", "Retirement Date", "PAN (Masked)", "Bank (Masked)", "Mobile", "Status"]
        rows = [
            [r["employee_code"], r["full_name"], r.get("full_name_as") or "—", r["staff_category"], r["designation"] or "—", r["department"] or "—", r.get("qualification") or "—", r["employment_type"], r.get("date_of_joining") or "—", r.get("date_of_retirement") or "—", r.get("pan_masked") or "—", r.get("bank_account_masked") or "—", r.get("phone") or "—", r["service_status"]]
            for r in staff_rows
        ]

    return {
        "report_type": rtype,
        "title": meta["title"],
        "category": meta["category"],
        "session_name": sess_name or "All Sessions",
        "generated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "prepared_by": (actor_user or {}).get("full_name") or (actor_user or {}).get("username") or "Office Administration",
        "total_rows": len(rows),
        "columns": columns,
        "rows": rows,
    }


def export_staff_report_file(conn: sqlite3.Connection, filters: dict, fmt: str = "xlsx", actor_user: dict | None = None) -> tuple[bytes, str, str]:
    rep = generate_staff_report(conn, filters, actor_user=actor_user)
    f = str(fmt or "xlsx").strip().lower()
    base_name = f"FGHS_Staff_{rep['report_type']}_{datetime.date.today().isoformat()}"

    if f == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["FULESHWARI GIRLS' HIGHER SECONDARY SCHOOL, SIVASAGAR"])
        writer.writerow([rep["title"], f"Session: {rep['session_name']}", f"Generated: {rep['generated_at']}", f"Prepared By: {rep['prepared_by']}"])
        writer.writerow([])
        writer.writerow(rep["columns"])
        for row in rep["rows"]:
            writer.writerow(row)
        return buf.getvalue().encode("utf-8-sig"), f"{base_name}.csv", "text/csv; charset=utf-8"

    if f == "pdf":
        lines = [
            (13, True, "FULESHWARI GIRLS' HIGHER SECONDARY SCHOOL, SIVASAGAR"),
            (11, True, f"{rep['title']}   |   Session: {rep['session_name']}"),
            (8.5, False, f"Generated: {rep['generated_at']}   |   Records: {rep['total_rows']}   |   Prepared By: {rep['prepared_by']}"),
            (8.5, False, "-" * 96),
            (8.5, True, " | ".join(str(c)[:16] for c in rep["columns"][:8])),
        ]
        for row in rep["rows"][:60]:
            lines.append((8.0, False, " | ".join(str(v)[:16] for v in row[:8])))
        if rep["total_rows"] > 60:
            lines.append((8.0, False, f"... ({rep['total_rows'] - 60} more records available in XLSX/CSV export) ..."))
        return ops._build_pdf_bytes(lines), f"{base_name}.pdf", "application/pdf"

    wb = Workbook()
    ws = wb.add_sheet("Staff Report")
    st_t = wb.style(bold=True, size=12, color="1E3A8A")
    st_h = wb.style(bold=True, color="FFFFFF", fill="1E3A8A", border=True, h="center")
    st_c = wb.style(border=True)
    ws.set(1, 1, "FULESHWARI GIRLS' HIGHER SECONDARY SCHOOL, SIVASAGAR", st_t)
    ws.set(2, 1, f"{rep['title']} | Session: {rep['session_name']} | Generated: {rep['generated_at']} | Prepared By: {rep['prepared_by']}")
    for ci, col in enumerate(rep["columns"], start=1):
        ws.set(4, ci, col, st_h)
        ws.widths[ci] = 18
    for ri, row in enumerate(rep["rows"], start=5):
        for ci, val in enumerate(row, start=1):
            ws.set(ri, ci, val, st_c)
    return wb.to_bytes(), f"{base_name}.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
