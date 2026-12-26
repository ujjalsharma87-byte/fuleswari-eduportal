"""Documents & Reports (Stage 2): Gunotsav (15), UDISE+ (15) & Institutional MIS (32) Report Engine."""

import csv
import datetime
import io
import json
import sqlite3

from xlsx_writer import Workbook
from . import academics as acad
from . import admin_ops as ops
from . import documents_core as dc
from . import foundation as ef
from . import gunotsav_comm as gc

GUNOTSAV_REPORT_CATALOG = [
    {"key": "gun_school_profile", "title": "G01. School Profile (Gunotsav)", "suite": "GUNOTSAV", "domain": "SCHOOL_PROFILE"},
    {"key": "gun_general_records", "title": "G02. General School Records", "suite": "GUNOTSAV", "domain": "DOCUMENTATION"},
    {"key": "gun_student_assessment", "title": "G03. Student Assessment Records", "suite": "GUNOTSAV", "domain": "ACADEMIC_ASSESSMENT"},
    {"key": "gun_academic_records", "title": "G04. Academic & Timetable Records", "suite": "GUNOTSAV", "domain": "ACADEMIC_ASSESSMENT"},
    {"key": "gun_staff_records", "title": "G05. Teacher & Staff Records", "suite": "GUNOTSAV", "domain": "SCHOOL_PROFILE"},
    {"key": "gun_infrastructure", "title": "G06. Infrastructure & WASH Facilities", "suite": "GUNOTSAV", "domain": "INFRASTRUCTURE_WASH"},
    {"key": "gun_health_wellness", "title": "G07. Health & Wellness Activities", "suite": "GUNOTSAV", "domain": "HEALTH_WELLNESS"},
    {"key": "gun_life_skills", "title": "G08. Life Skills & Sports Activities", "suite": "GUNOTSAV", "domain": "LIFE_SKILLS_SPORTS"},
    {"key": "gun_smdc_records", "title": "G09. School Management Committee (SMDC) Records", "suite": "GUNOTSAV", "domain": "SMDC_COMMUNITY"},
    {"key": "gun_co_curricular", "title": "G10. Co-Curricular & Eco-Club Activities", "suite": "GUNOTSAV", "domain": "BIODIVERSITY_GARDEN"},
    {"key": "gun_learning_outcomes", "title": "G11. Learning Outcomes & Performance", "suite": "GUNOTSAV", "domain": "ACADEMIC_ASSESSMENT"},
    {"key": "gun_eval_reports", "title": "G12. Assessment & Evaluation Summary", "suite": "GUNOTSAV", "domain": "ACADEMIC_ASSESSMENT"},
    {"key": "gun_improvement_strategy", "title": "G13. School Improvement Strategy", "suite": "GUNOTSAV", "domain": "DOCUMENTATION"},
    {"key": "gun_supporting_docs", "title": "G14. Gunotsav Supporting Documents & Evidence", "suite": "GUNOTSAV", "domain": "DOCUMENTATION"},
    {"key": "gun_consolidated_annual", "title": "G15. Annual Gunotsav Consolidated Report", "suite": "GUNOTSAV", "domain": "ALL"},
]

UDISE_REPORT_CATALOG = [
    {"key": "udise_school_profile", "title": "U01. School Profile Report (UDISE+)", "suite": "UDISE"},
    {"key": "udise_student_enrolment", "title": "U02. Student Enrolment Report", "suite": "UDISE"},
    {"key": "udise_class_enrolment", "title": "U03. Class-Wise Enrolment", "suite": "UDISE"},
    {"key": "udise_gender_enrolment", "title": "U04. Gender-Wise Enrolment", "suite": "UDISE"},
    {"key": "udise_category_data", "title": "U05. Category-Wise Student Data (SC/ST/OBC/Gen)", "suite": "UDISE"},
    {"key": "udise_teacher_info", "title": "U06. Teacher Information Report", "suite": "UDISE"},
    {"key": "udise_staff_strength", "title": "U07. Total Staff Strength Report", "suite": "UDISE"},
    {"key": "udise_infrastructure", "title": "U08. Campus & Building Infrastructure", "suite": "UDISE"},
    {"key": "udise_classroom_info", "title": "U09. Classroom & Section Information", "suite": "UDISE"},
    {"key": "udise_facilities", "title": "U10. School Facilities Report", "suite": "UDISE"},
    {"key": "udise_ict_facilities", "title": "U11. ICT & Computer Facilities Report", "suite": "UDISE"},
    {"key": "udise_library_info", "title": "U12. Library Information Report", "suite": "UDISE"},
    {"key": "udise_wash_water", "title": "U13. Toilet, WASH & Drinking Water Facilities", "suite": "UDISE"},
    {"key": "udise_cwsn_info", "title": "U14. Disability / CWSN Authorised Report", "suite": "UDISE", "restricted": True},
    {"key": "udise_consolidated_session", "title": "U15. Academic Session Consolidated UDISE+", "suite": "UDISE"},
]

MIS_REPORT_CATALOG = [
    # Student MIS (6)
    {"key": "mis_stu_enrolment", "title": "M01. Student MIS — Total Enrolment", "suite": "MIS", "group": "Student MIS"},
    {"key": "mis_stu_class_strength", "title": "M02. Student MIS — Class-Wise Strength", "suite": "MIS", "group": "Student MIS"},
    {"key": "mis_stu_gender_strength", "title": "M03. Student MIS — Gender-Wise Strength", "suite": "MIS", "group": "Student MIS"},
    {"key": "mis_stu_attendance", "title": "M04. Student MIS — Attendance Summary", "suite": "MIS", "group": "Student MIS"},
    {"key": "mis_stu_adm_withdrawal", "title": "M05. Student MIS — Admission & Withdrawal (TC)", "suite": "MIS", "group": "Student MIS"},
    {"key": "mis_stu_performance", "title": "M06. Student MIS — Performance Summary", "suite": "MIS", "group": "Student MIS"},
    # Staff MIS (5)
    {"key": "mis_stf_strength", "title": "M07. Staff MIS — Total Staff Strength", "suite": "MIS", "group": "Staff MIS"},
    {"key": "mis_stf_designation", "title": "M08. Staff MIS — Designation-Wise Staff", "suite": "MIS", "group": "Staff MIS"},
    {"key": "mis_stf_subject_avail", "title": "M09. Staff MIS — Subject-Wise Teacher Availability", "suite": "MIS", "group": "Staff MIS"},
    {"key": "mis_stf_attendance", "title": "M10. Staff MIS — Staff Attendance", "suite": "MIS", "group": "Staff MIS"},
    {"key": "mis_stf_leave", "title": "M11. Staff MIS — Leave Summary", "suite": "MIS", "group": "Staff MIS"},
    # Academic MIS (6)
    {"key": "mis_acd_results", "title": "M12. Academic MIS — Examination Results", "suite": "MIS", "group": "Academic MIS"},
    {"key": "mis_acd_class_perf", "title": "M13. Academic MIS — Class-Wise Performance", "suite": "MIS", "group": "Academic MIS"},
    {"key": "mis_acd_subject_perf", "title": "M14. Academic MIS — Subject-Wise Performance", "suite": "MIS", "group": "Academic MIS"},
    {"key": "mis_acd_pass_pct", "title": "M15. Academic MIS — Pass Percentage", "suite": "MIS", "group": "Academic MIS"},
    {"key": "mis_acd_progress", "title": "M16. Academic MIS — Academic Progress", "suite": "MIS", "group": "Academic MIS"},
    {"key": "mis_acd_learning_outcomes", "title": "M17. Academic MIS — Learning Outcome Summary", "suite": "MIS", "group": "Academic MIS"},
    # Infrastructure MIS (6)
    {"key": "mis_inf_classrooms", "title": "M18. Infrastructure MIS — Classroom Availability", "suite": "MIS", "group": "Infrastructure MIS"},
    {"key": "mis_inf_furniture", "title": "M19. Infrastructure MIS — Furniture & Equipment", "suite": "MIS", "group": "Infrastructure MIS"},
    {"key": "mis_inf_library", "title": "M20. Infrastructure MIS — Library Resources", "suite": "MIS", "group": "Infrastructure MIS"},
    {"key": "mis_inf_labs", "title": "M21. Infrastructure MIS — Laboratory Facilities", "suite": "MIS", "group": "Infrastructure MIS"},
    {"key": "mis_inf_ict", "title": "M22. Infrastructure MIS — ICT Facilities", "suite": "MIS", "group": "Infrastructure MIS"},
    {"key": "mis_inf_building", "title": "M23. Infrastructure MIS — Campus Building Summary", "suite": "MIS", "group": "Infrastructure MIS"},
    # Finance MIS (5)
    {"key": "mis_fin_grants", "title": "M24. Finance MIS — Grant Summary", "suite": "MIS", "group": "Finance MIS"},
    {"key": "mis_fin_expenditure", "title": "M25. Finance MIS — Expenditure Summary", "suite": "MIS", "group": "Finance MIS"},
    {"key": "mis_fin_utilisation", "title": "M26. Finance MIS — Fund Utilisation", "suite": "MIS", "group": "Finance MIS"},
    {"key": "mis_fin_receipts_payments", "title": "M27. Finance MIS — Receipts & Payments", "suite": "MIS", "group": "Finance MIS"},
    {"key": "mis_fin_audit", "title": "M28. Finance MIS — Audit & Reversal Summary", "suite": "MIS", "group": "Finance MIS"},
    # PM POSHAN MIS (4)
    {"key": "mis_pm_meals", "title": "M29. PM POSHAN MIS — Meal Attendance / Beneficiaries", "suite": "MIS", "group": "PM POSHAN MIS"},
    {"key": "mis_pm_stock", "title": "M30. PM POSHAN MIS — Food Stock Summary", "suite": "MIS", "group": "PM POSHAN MIS"},
    {"key": "mis_pm_expenditure", "title": "M31. PM POSHAN MIS — Cooking Cost & Expenditure", "suite": "MIS", "group": "PM POSHAN MIS"},
    {"key": "mis_pm_monthly", "title": "M32. PM POSHAN MIS — Monthly Compliance & Bills", "suite": "MIS", "group": "PM POSHAN MIS"},
]

ALL_REPORT_CATALOG = GUNOTSAV_REPORT_CATALOG + UDISE_REPORT_CATALOG + MIS_REPORT_CATALOG


def _today() -> str:
    return datetime.date.today().isoformat()


def _date_where(col: str, f: dict) -> tuple[str, list]:
    clauses, args = [], []
    if f.get("from_date"):
        clauses.append(f"{col} >= ?")
        args.append(str(f["from_date"]).strip())
    if f.get("to_date"):
        clauses.append(f"{col} <= ?")
        args.append(str(f["to_date"]).strip())
    return (" AND " + " AND ".join(clauses)) if clauses else "", args


def get_report_catalogs() -> dict:
    return {
        "gunotsav": GUNOTSAV_REPORT_CATALOG,
        "udise": UDISE_REPORT_CATALOG,
        "mis": MIS_REPORT_CATALOG,
        "total_reports": len(ALL_REPORT_CATALOG),
    }


def _generate_gunotsav_report(conn: sqlite3.Connection, meta: dict, sess: dict, f: dict) -> dict:
    gun = gc.get_gunotsav_dashboard(conn)
    items = gun.get("items") or []
    dom = meta.get("domain") or "ALL"
    if dom != "ALL":
        sub = [it for it in items if it.get("domain") == dom]
    else:
        sub = items

    key = meta["key"]
    alerts = []
    if not sub:
        alerts.append({"severity": "INFO", "message": "No checklist items matched this domain.", "fix_route": "erp-gunotsav"})
    for it in sub:
        if it.get("doc_count", 0) == 0:
            alerts.append({"severity": "WARN", "message": f"Missing supporting document for {it['item_code']}: {it['title']}", "fix_route": "erp-gunotsav"})

    if key == "gun_school_profile":
        sch = dc.get_letterhead_config(conn)
        mis = gc.get_udise_mis_summary(conn, session_id=sess["id"])
        cols = ["Field", "Verified Value", "Data Source"]
        rows = [
            ["School Name", sch.get("school_name", ""), "Settings"],
            ["Assamese Name", sch.get("assamese_name", ""), "Verified School Header"],
            ["UDISE Code", sch.get("udise_code", "") or "Missing", "Settings"],
            ["Board Affiliation", sch.get("board_affiliation", ""), "Settings"],
            ["Address", sch.get("school_address", ""), "Settings"],
            ["Academic Session", sess["session_name"], "Academic Sessions"],
            ["Active Enrolment", mis["total_enrolment"], "Student Enrolments"],
            ["Active Staff", mis["total_staff"], "Staff Profiles"],
        ]
        comp = round(sum(1 for r in rows if r[1] not in ("", "Missing", None)) / len(rows) * 100.0, 1)
    elif key in ("gun_student_assessment", "gun_learning_outcomes", "gun_eval_reports"):
        prog = acad.get_academic_progress_report(conn, session_id=sess["id"])
        sums = prog.get("exam_summaries") or []
        cols = ["Exam Name", "Type", "Status", "Appeared", "Passed", "Pass %", "Avg %"]
        rows = [[e["exam_name"], e["exam_type"], e["status"], e.get("entries", 0), e.get("passed_entries", 0), e.get("pass_rate_pct", 0), e.get("average_pct", 0)] for e in sums]
        if not rows:
            alerts.append({"severity": "INFO", "message": "No exam marks recorded yet for this session.", "fix_route": "erp-academics"})
        comp = 100.0 if rows else 40.0
    elif key == "gun_staff_records":
        stf = conn.execute("SELECT employee_code, full_name, designation, staff_category, qualification, service_status FROM erp_staff_profiles WHERE is_archived=0 ORDER BY full_name").fetchall()
        cols = ["Employee Code", "Staff Name", "Designation", "Category", "Qualification", "Status"]
        rows = [[r["employee_code"], r["full_name"], r["designation"], r["staff_category"], r["qualification"] or "Missing", r["service_status"]] for r in stf]
        comp = round((sum(1 for r in rows if r[4] != "Missing") / max(1, len(rows))) * 100.0, 1) if rows else 0.0
    elif key == "gun_smdc_records":
        mtgs = conn.execute("SELECT meeting_no, doc_category, meeting_title, meeting_date, status FROM erp_smdc_meetings ORDER BY meeting_date DESC").fetchall()
        cols = ["Meeting No", "Category", "Title", "Date", "Workflow Status"]
        rows = [[r["meeting_no"], r["doc_category"], r["meeting_title"], r["meeting_date"], r["status"]] for r in mtgs]
        comp = 100.0 if rows else 25.0
    elif key == "gun_supporting_docs":
        docs = conn.execute("SELECT id, original_name, document_category, mime_type, size_bytes, uploaded_by, created_at FROM (SELECT id, original_name, entity_type AS document_category, mime_type, size_bytes, uploaded_by, created_at FROM erp_documents WHERE module_code='gunotsav' AND is_deleted=0) ORDER BY id DESC").fetchall()
        cols = ["Doc ID", "File Name", "Entity", "MIME", "Size (KB)", "Uploaded By", "Uploaded At"]
        rows = [[d["id"], d["original_name"], d["document_category"], d["mime_type"], max(1, round((d["size_bytes"] or 0) / 1024)), d["uploaded_by"], str(d["created_at"])[:10]] for d in docs]
        comp = 100.0 if rows else 20.0
    else:
        cols = ["Code", "Domain", "Evaluation Indicator", "Status", "Score", "Evidence Docs", "Verified By"]
        rows = [[it["item_code"], it["domain"], it["title"], it["status"], f"{it['score_obtained']}/{it['score_max']}", it.get("doc_count", 0), it.get("verified_by") or "—"] for it in sub]
        comp = round(sum(1 for it in sub if it["status"] == "VERIFIED") / max(1, len(sub)) * 100.0, 1) if sub else 0.0

    return {
        "source_module": "Gunotsav Quality Portal + Live ERP Registers",
        "completeness_pct": comp,
        "missing_alerts": alerts[:25],
        "disclaimer": "Generated directly from recorded Gunotsav checklist & live ERP tables. Unrecorded scores are never fabricated.",
        "columns": cols,
        "rows": rows,
        "summary_cards": [
            {"label": "Checklist Items", "value": len(sub)},
            {"label": "Completion %", "value": f"{comp}%"},
            {"label": "Evidence Alerts", "value": len(alerts)},
        ],
    }


def _generate_udise_report(conn: sqlite3.Connection, meta: dict, sess: dict, f: dict, user: dict) -> dict:
    key = meta["key"]
    if key == "udise_cwsn_info" and user.get("role") not in ("super_admin", "principal", "office", "auditor"):
        raise PermissionError("UDISE+ CWSN / Disability data is strictly restricted to Principal & authorised Administration.")

    sid = sess["id"]
    sch = dc.get_letterhead_config(conn)
    mis = gc.get_udise_mis_summary(conn, session_id=sid)
    alerts = []

    if not sch.get("udise_code"):
        alerts.append({"severity": "CRITICAL", "message": "School UDISE+ 11-digit Code is missing.", "fix_route": "school-setup"})

    enrols = conn.execute(
        """SELECT e.id, c.name AS class_name, sec.name AS section_name, sec.stream, s.full_name, s.gender, s.category, s.dob, s.medium, s.aadhaar_last4, s.remarks
           FROM erp_student_enrolments e
           JOIN erp_student_profiles s ON s.id = e.student_id
           JOIN classes c ON c.id = e.class_id
           JOIN sections sec ON sec.id = e.section_id
           WHERE e.session_id=? AND e.enrolment_status='ACTIVE'
           ORDER BY c.id, sec.name, s.full_name""",
        (sid,),
    ).fetchall()

    missing_cat = sum(1 for r in enrols if not (r["category"] or "").strip())
    missing_dob = sum(1 for r in enrols if not (r["dob"] or "").strip())
    if missing_cat:
        alerts.append({"severity": "WARN", "message": f"{missing_cat} active student(s) missing Social Category.", "fix_route": "students-import"})
    if missing_dob:
        alerts.append({"severity": "WARN", "message": f"{missing_dob} active student(s) missing Date of Birth.", "fix_route": "students-import"})

    staff = conn.execute("SELECT * FROM erp_staff_profiles WHERE is_archived=0 AND service_status='ACTIVE' ORDER BY full_name").fetchall()
    miss_qual = sum(1 for s in staff if not (s["qualification"] or "").strip())
    if miss_qual:
        alerts.append({"severity": "WARN", "message": f"{miss_qual} active staff member(s) missing Academic Qualification.", "fix_route": "erp-staff"})

    if key == "udise_school_profile":
        cols = ["UDISE+ Parameter", "Recorded School Data", "Completeness"]
        rows = [
            ["UDISE Code", sch.get("udise_code") or "MISSING", "OK" if sch.get("udise_code") else "ACTION NEEDED"],
            ["School Name", sch.get("school_name", ""), "OK"],
            ["Location", sch.get("school_address", ""), "OK" if sch.get("school_address") else "ACTION NEEDED"],
            ["Board Affiliation", sch.get("board_affiliation", ""), "OK"],
            ["Session", sess["session_name"], "OK"],
            ["Head of Institution", sch.get("principal_name", ""), "OK"],
        ]
        comp = round(sum(1 for r in rows if r[2] == "OK") / len(rows) * 100.0, 1)
    elif key in ("udise_student_enrolment", "udise_class_enrolment", "udise_gender_enrolment"):
        cols = ["Class", "Total Active", "Girls", "Boys", "Category Missing"]
        rows = [[r["class_name"], r["total_students"], r["girls"], r["boys"], r["missing_category"]] for r in mis["enrolment_by_class"]]
        comp = round((1 - (missing_cat / max(1, len(enrols)))) * 100.0, 1) if enrols else 0.0
    elif key == "udise_category_data":
        grp = {}
        for r in enrols:
            cn = r["class_name"]
            cval = (r["category"] or "UNSPECIFIED").upper()
            b = grp.setdefault(cn, {"GEN": 0, "OBC": 0, "SC": 0, "ST": 0, "OTHER": 0, "TOTAL": 0})
            if "SC" in cval:
                b["SC"] += 1
            elif "ST" in cval:
                b["ST"] += 1
            elif "OBC" in cval or "MOBC" in cval:
                b["OBC"] += 1
            elif "GEN" in cval:
                b["GEN"] += 1
            else:
                b["OTHER"] += 1
            b["TOTAL"] += 1
        cols = ["Class", "General", "OBC/MOBC", "SC", "ST", "Other/Missing", "Total"]
        rows = [[cn, v["GEN"], v["OBC"], v["SC"], v["ST"], v["OTHER"], v["TOTAL"]] for cn, v in grp.items()]
        comp = round((1 - (missing_cat / max(1, len(enrols)))) * 100.0, 1) if enrols else 0.0
    elif key in ("udise_teacher_info", "udise_staff_strength"):
        cols = ["Emp Code", "Full Name", "Category", "Designation", "Subject / Dept", "Qualification", "Appointment"]
        sub_s = [s for s in staff if (s["staff_category"] or "").upper() == "TEACHING"] if key == "udise_teacher_info" else staff
        rows = [[s["employee_code"], s["full_name"], s["staff_category"], s["designation"], s["specialization_subject"] or s["department"] or "—", s["qualification"] or "Missing", s["appointment_type"] or "Regular"] for s in sub_s]
        comp = round((sum(1 for r in rows if r[5] != "Missing") / max(1, len(rows))) * 100.0, 1) if rows else 0.0
    elif key == "udise_classroom_info":
        secs = conn.execute("SELECT c.name AS class_name, s.name AS section_name, s.stream, s.room, s.student_capacity FROM sections s JOIN classes c ON c.id=s.class_id ORDER BY c.id, s.name").fetchall()
        cols = ["Class", "Section", "Stream", "Room Name/No", "Seat Capacity"]
        rows = [[r["class_name"], r["section_name"], r["stream"] or "General", r["room"] or "Unassigned", r["student_capacity"] or 40] for r in secs]
        comp = round(sum(1 for r in rows if r[3] != "Unassigned") / max(1, len(rows)) * 100.0, 1) if rows else 0.0
    elif key in ("udise_infrastructure", "udise_facilities", "udise_wash_water"):
        locs = conn.execute("SELECT room_code, room_name, building, floor, room_type, department FROM erp_asset_locations WHERE is_active=1 ORDER BY room_name").fetchall()
        cols = ["Room Code", "Facility / Room", "Building", "Floor", "Type", "Department"]
        rows = [[l["room_code"], l["room_name"], l["building"], l["floor"], l["room_type"], l["department"]] for l in locs]
        comp = 100.0 if rows else 35.0
    elif key == "udise_ict_facilities":
        ict = conn.execute("SELECT asset_code, asset_name, quantity, brand, model_number, location, condition_status FROM erp_school_assets WHERE is_archived=0 AND UPPER(category) LIKE '%ICT%' ORDER BY asset_code").fetchall()
        cols = ["Asset Code", "ICT Equipment", "Qty", "Brand / Model", "Location", "Condition"]
        rows = [[a["asset_code"], a["asset_name"], a["quantity"], f"{a['brand'] or ''} {a['model_number'] or ''}".strip() or "—", a["location"], a["condition_status"]] for a in ict]
        comp = 100.0 if rows else 50.0
    elif key == "udise_library_info":
        bks = conn.execute("SELECT category, COUNT(*) AS titles, COALESCE(SUM(copies_total),0) AS total_copies, COALESCE(SUM(copies_available),0) AS avail FROM erp_library_books WHERE status='ACTIVE' GROUP BY category ORDER BY total_copies DESC").fetchall()
        cols = ["Book Category", "Titles", "Total Copies", "Available"]
        rows = [[b["category"] or "General", b["titles"], b["total_copies"], b["avail"]] for b in bks]
        comp = 100.0 if rows else 45.0
    elif key == "udise_cwsn_info":
        cwsn = [r for r in enrols if any(w in (r["remarks"] or "").lower() for w in ("cwsn", "disab", "special need", "divyang"))]
        cols = ["Class", "Section", "Student Name", "Category", "Authorised Notes"]
        rows = [[r["class_name"], r["section_name"], r["full_name"], r["category"] or "—", r["remarks"]] for r in cwsn]
        comp = 100.0
    else:  # consolidated session
        cols = ["UDISE+ Domain", "Live Verified Count", "Completeness Status"]
        rows = [
            ["Total Active Student Enrolment", mis["total_enrolment"], "Verified"],
            ["Active Teaching & Non-Teaching Staff", mis["total_staff"], "Verified"],
            ["Instructional Sections / Classrooms", mis["sections_count"], "Verified"],
            ["Library Book Copies", mis["library_books"], "Verified"],
            ["Active Campus Asset Units", mis["active_assets"], "Verified"],
            ["PM POSHAN Total Meals Served", mis["pm_poshan_meals"], "Verified"],
            ["Gunotsav Readiness (%)", f"{mis['gunotsav_readiness_pct']}%", "Tracked"],
        ]
        comp = round(100.0 - min(40.0, len(alerts) * 10.0), 1)

    return {
        "source_module": "UDISE+ Institutional Preparation Engine (Verified Live ERP)",
        "completeness_pct": comp,
        "missing_alerts": alerts[:25],
        "disclaimer": "LOCAL PREPARATION ONLY: EduPortal does not connect to or auto-submit data to the external Government UDISE+ portal. Verify completeness before authorised manual portal filing.",
        "columns": cols,
        "rows": rows,
        "summary_cards": [
            {"label": "Completeness", "value": f"{comp}%"},
            {"label": "Records", "value": len(rows)},
            {"label": "Missing Field Alerts", "value": len(alerts)},
        ],
    }


def _generate_mis_report(conn: sqlite3.Connection, meta: dict, sess: dict, f: dict) -> dict:
    key = meta["key"]
    sid = sess["id"]
    dw_att, da_att = _date_where("att_date", f)
    dw_txn, da_txn = _date_where("t.txn_date", f)
    dw_pm, da_pm = _date_where("meal_date", f)
    cls_f = f.get("class_id")

    if key in ("mis_stu_enrolment", "mis_stu_class_strength", "mis_stu_gender_strength"):
        mis = gc.get_udise_mis_summary(conn, session_id=sid)
        cols = ["Class", "Total Enrolment", "Girls", "Boys", "Category Missing"]
        rows = [[r["class_name"], r["total_students"], r["girls"], r["boys"], r["missing_category"]] for r in mis["enrolment_by_class"]]
    elif key == "mis_stu_attendance":
        cw = "AND sec.class_id=?" if cls_f else ""
        cargs = [int(cls_f)] if cls_f else []
        arows = conn.execute(
            f"""SELECT a.att_date, c.name AS class_name,
                       COUNT(*) AS marked,
                       SUM(CASE WHEN a.status='PRESENT' THEN 1 ELSE 0 END) AS present_cnt,
                       SUM(CASE WHEN a.status='ABSENT' THEN 1 ELSE 0 END) AS absent_cnt
                FROM erp_student_attendance a
                JOIN sections sec ON sec.id=a.section_id
                JOIN classes c ON c.id=sec.class_id
                WHERE a.session_id=? {cw} {dw_att}
                GROUP BY a.att_date, c.name ORDER BY a.att_date DESC LIMIT 200""",
            [sid] + cargs + da_att,
        ).fetchall()
        cols = ["Date", "Class", "Marked", "Present", "Absent", "Attendance %"]
        rows = [[r["att_date"], r["class_name"], r["marked"], r["present_cnt"], r["absent_cnt"], round(r["present_cnt"] / max(1, r["marked"]) * 100, 1)] for r in arows]
    elif key == "mis_stu_adm_withdrawal":
        srows = conn.execute(
            "SELECT student_uid, full_name, admission_class, admission_date, status, tc_number, tc_date FROM erp_student_profiles WHERE is_archived=0 ORDER BY id DESC LIMIT 300"
        ).fetchall()
        cols = ["Student UID", "Student Name", "Adm Class", "Adm Date", "Status", "TC Number", "TC Date"]
        rows = [[r["student_uid"], r["full_name"], r["admission_class"], r["admission_date"], r["status"], r["tc_number"] or "—", r["tc_date"] or "—"] for r in srows]
    elif key in ("mis_stu_performance", "mis_acd_results", "mis_acd_class_perf", "mis_acd_subject_perf", "mis_acd_pass_pct", "mis_acd_progress", "mis_acd_learning_outcomes"):
        prog = acad.get_academic_progress_report(conn, session_id=sid)
        if key == "mis_acd_subject_perf":
            sub_rows = conn.execute(
                """SELECT sub.name AS subject_name, COUNT(m.id) AS entries,
                          SUM(CASE WHEN m.passed=1 THEN 1 ELSE 0 END) AS passed_cnt,
                          ROUND(AVG(m.total_marks), 1) AS avg_marks
                   FROM erp_exam_marks m
                   JOIN erp_exam_subjects es ON es.id = m.exam_subject_id
                   JOIN erp_exams ex ON ex.id = es.exam_id
                   JOIN subjects sub ON sub.id = es.subject_id
                   WHERE ex.session_id=?
                   GROUP BY sub.id, sub.name ORDER BY avg_marks DESC""",
                (sid,),
            ).fetchall()
            cols = ["Subject", "Entries", "Passed", "Pass %", "Average Marks"]
            rows = [[r["subject_name"], r["entries"], r["passed_cnt"], round(r["passed_cnt"] / max(1, r["entries"]) * 100, 1), r["avg_marks"] or 0] for r in sub_rows]
        elif key == "mis_stu_performance":
            mrows = conn.execute(
                """SELECT sp.student_uid, sp.full_name, ex.exam_name, COUNT(m.id) AS subs, SUM(m.total_marks) AS total_scored,
                          SUM(CASE WHEN m.passed=1 THEN 1 ELSE 0 END) AS subs_passed
                   FROM erp_exam_marks m
                   JOIN erp_student_profiles sp ON sp.id=m.student_id
                   JOIN erp_exams ex ON ex.id=m.exam_id
                   WHERE ex.session_id=?
                   GROUP BY sp.id, ex.id ORDER BY total_scored DESC LIMIT 200""",
                (sid,),
            ).fetchall()
            cols = ["Student UID", "Student Name", "Exam", "Subjects", "Total Marks", "Passed Subjects"]
            rows = [[r["student_uid"], r["full_name"], r["exam_name"], r["subs"], r["total_scored"], r["subs_passed"]] for r in mrows]
        else:
            sums = prog.get("exam_summaries") or []
            cols = ["Exam Name", "Exam Type", "Status", "Subjects", "Result Entries", "Passed", "Pass %", "Avg %"]
            rows = [[e["exam_name"], e["exam_type"], e["status"], e.get("subjects_count", 0), e.get("entries", 0), e.get("passed_entries", 0), e.get("pass_rate_pct", 0), e.get("average_pct", 0)] for e in sums]
    elif key == "mis_stf_strength":
        stf = conn.execute("SELECT employee_code, full_name, staff_category, designation, department, service_status FROM erp_staff_profiles WHERE is_archived=0 ORDER BY staff_category, full_name").fetchall()
        cols = ["Emp Code", "Name", "Category", "Designation", "Department", "Status"]
        rows = [[r["employee_code"], r["full_name"], r["staff_category"], r["designation"], r["department"], r["service_status"]] for r in stf]
    elif key == "mis_stf_designation":
        drows = conn.execute("SELECT designation, staff_category, COUNT(*) AS cnt FROM erp_staff_profiles WHERE is_archived=0 GROUP BY designation, staff_category ORDER BY cnt DESC").fetchall()
        cols = ["Designation", "Staff Category", "Count"]
        rows = [[r["designation"] or "Teacher", r["staff_category"], r["cnt"]] for r in drows]
    elif key == "mis_stf_subject_avail":
        arows = conn.execute(
            """SELECT sub.name AS subject_name, COUNT(DISTINCT sa.teacher_id) AS teacher_count, SUM(sa.periods_per_week) AS total_periods
               FROM assignments sa JOIN subjects sub ON sub.id=sa.subject_id
               GROUP BY sub.id, sub.name ORDER BY total_periods DESC"""
        ).fetchall()
        cols = ["Subject", "Assigned Teachers", "Weekly Periods"]
        rows = [[r["subject_name"], r["teacher_count"], r["total_periods"] or 0] for r in arows]
    elif key == "mis_stf_attendance":
        sa = conn.execute(f"SELECT att_date, status, COUNT(*) AS cnt FROM erp_staff_attendance WHERE 1=1 {dw_att} GROUP BY att_date, status ORDER BY att_date DESC LIMIT 200", da_att).fetchall()
        cols = ["Date", "Attendance Status", "Staff Count"]
        rows = [[r["att_date"], r["status"], r["cnt"]] for r in sa]
    elif key == "mis_stf_leave":
        lrows = conn.execute("SELECT l.id, sp.full_name, l.leave_type, l.start_date, l.end_date, l.days_count, l.status FROM erp_staff_leaves l JOIN erp_staff_profiles sp ON sp.id=l.staff_id ORDER BY l.id DESC LIMIT 200").fetchall()
        cols = ["Leave ID", "Staff Name", "Type", "From", "To", "Days", "Status"]
        rows = [[r["id"], r["full_name"], r["leave_type"], r["start_date"], r["end_date"], r["days_count"], r["status"]] for r in lrows]
    elif key in ("mis_inf_classrooms", "mis_inf_building"):
        locs = conn.execute("SELECT room_code, room_name, building, floor, room_type, department FROM erp_asset_locations WHERE is_active=1 ORDER BY building, room_name").fetchall()
        cols = ["Room Code", "Room Name", "Building", "Floor", "Type", "Department"]
        rows = [[r["room_code"], r["room_name"], r["building"], r["floor"], r["room_type"], r["department"]] for r in locs]
    elif key in ("mis_inf_furniture", "mis_inf_labs", "mis_inf_ict"):
        cat_pat = {"mis_inf_furniture": "FURNITURE", "mis_inf_labs": "LAB", "mis_inf_ict": "ICT"}[key]
        ar = conn.execute("SELECT asset_code, asset_name, category, quantity, location, condition_status, purchase_value FROM erp_school_assets WHERE is_archived=0 AND UPPER(category) LIKE ? ORDER BY asset_code", (f"%{cat_pat}%",)).fetchall()
        cols = ["Asset Code", "Asset Name", "Category", "Qty", "Location", "Condition", "Value (Rs)"]
        rows = [[r["asset_code"], r["asset_name"], r["category"], r["quantity"], r["location"], r["condition_status"], round(float(r["purchase_value"] or 0), 2)] for r in ar]
    elif key == "mis_inf_library":
        bks = conn.execute("SELECT accession_no, title, author, category, shelf_location, copies_total, copies_available, status FROM erp_library_books ORDER BY title LIMIT 250").fetchall()
        cols = ["Accession No", "Title", "Author", "Category", "Shelf", "Total", "Available", "Status"]
        rows = [[r["accession_no"], r["title"], r["author"], r["category"], r["shelf_location"], r["copies_total"], r["copies_available"], r["status"]] for r in bks]
    elif key in ("mis_fin_grants", "mis_fin_utilisation"):
        funds = conn.execute("SELECT fund_code, fund_name, source_type, opening_balance, allocated_budget FROM erp_finance_funds WHERE session_id=? OR session_id IS NULL ORDER BY fund_name", (sid,)).fetchall()
        cols = ["Fund Code", "Fund Name", "Source", "Opening (Rs)", "Allocated Budget (Rs)", "Spent (Rs)"]
        rows = []
        for fd in funds:
            sp = conn.execute("SELECT COALESCE(SUM(t.amount),0) FROM erp_finance_transactions t JOIN erp_finance_funds ff ON ff.id=t.fund_id WHERE ff.fund_code=? AND t.txn_type='PAYMENT' AND t.status != 'REVERSED'", (fd["fund_code"],)).fetchone()[0]
            rows.append([fd["fund_code"], fd["fund_name"], fd["source_type"], round(float(fd["opening_balance"] or 0), 2), round(float(fd["allocated_budget"] or 0), 2), round(float(sp or 0), 2)])
    elif key in ("mis_fin_expenditure", "mis_fin_receipts_payments", "mis_fin_audit"):
        extra = "AND t.txn_type='PAYMENT'" if key == "mis_fin_expenditure" else ("AND (t.status='REVERSED' OR t.approval_status='PENDING')" if key == "mis_fin_audit" else "")
        txns = conn.execute(
            f"""SELECT t.voucher_no, t.txn_date, f.fund_name, t.txn_type, t.ledger_book, t.category, t.party_name, t.amount, t.status, t.approval_status
                FROM erp_finance_transactions t LEFT JOIN erp_finance_funds f ON f.id=t.fund_id
                WHERE (t.session_id=? OR t.session_id IS NULL) {extra} {dw_txn}
                ORDER BY t.txn_date DESC, t.id DESC LIMIT 250""",
            [sid] + da_txn,
        ).fetchall()
        cols = ["Voucher No", "Date", "Fund", "Type", "Book", "Category", "Party", "Amount (Rs)", "Status", "Approval"]
        rows = [[r["voucher_no"], r["txn_date"], r["fund_name"] or "General", r["txn_type"], r["ledger_book"], r["category"], r["party_name"], round(float(r["amount"] or 0), 2), r["status"], r["approval_status"]] for r in txns]
    elif key == "mis_pm_meals":
        mrows = conn.execute(f"SELECT meal_date, classes_served, enrolled_present, meals_served, menu_items, entered_by FROM erp_pm_daily_meals WHERE session_id=? {dw_pm} ORDER BY meal_date DESC LIMIT 200", [sid] + da_pm).fetchall()
        cols = ["Meal Date", "Classes", "Present", "Meals Served", "Menu", "Entered By"]
        rows = [[r["meal_date"], r["classes_served"], r["enrolled_present"], r["meals_served"], r["menu_items"], r["entered_by"]] for r in mrows]
    elif key == "mis_pm_stock":
        srows = conn.execute("SELECT entry_date, item_name, entry_type, qty_in, qty_out, unit, vendor_or_ref FROM erp_pm_stock_ledger WHERE session_id=? ORDER BY entry_date DESC, id DESC LIMIT 200", (sid,)).fetchall()
        cols = ["Date", "Food Item", "Entry Type", "Qty In", "Qty Out", "Unit", "Vendor / Ref"]
        rows = [[r["entry_date"], r["item_name"], r["entry_type"], r["qty_in"], r["qty_out"], r["unit"], r["vendor_or_ref"]] for r in srows]
    else:  # pm_expenditure / pm_monthly
        frows = conn.execute("SELECT entry_date, entry_direction, fund_head, amount, party_vendor, bill_no, remarks FROM erp_pm_fund_ledger WHERE session_id=? ORDER BY entry_date DESC, id DESC LIMIT 200", (sid,)).fetchall()
        cols = ["Date", "Direction", "Fund Head", "Amount (Rs)", "Party / Vendor", "Bill No", "Remarks"]
        rows = [[r["entry_date"], r["entry_direction"], r["fund_head"], round(float(r["amount"] or 0), 2), r["party_vendor"], r["bill_no"], r["remarks"]] for r in frows]

    return {
        "source_module": f"Fuleswari EduPortal Live {meta.get('group', 'MIS')} Registers",
        "completeness_pct": 100.0 if rows else 0.0,
        "missing_alerts": [],
        "disclaimer": "Calculated strictly from live connected school ERP records.",
        "columns": cols,
        "rows": rows,
        "summary_cards": [
            {"label": "Report Group", "value": meta.get("group", "MIS")},
            {"label": "Total Rows", "value": len(rows)},
            {"label": "Session", "value": sess["session_name"]},
        ],
    }


def generate_unified_report(conn: sqlite3.Connection, filters: dict | None = None, *, user: dict | None = None) -> dict:
    dc.ensure_documents_schema(conn)
    f = filters or {}
    rtype = str(f.get("report_type") or "udise_consolidated_session").strip().lower()
    meta = next((m for m in ALL_REPORT_CATALOG if m["key"] == rtype), None)
    if not meta:
        raise ValueError(f"Unknown report_type '{rtype}'.")

    sess = dc._active_session(conn, f.get("session_id"))
    suite = meta["suite"]
    if suite == "GUNOTSAV":
        payload = _generate_gunotsav_report(conn, meta, sess, f)
    elif suite == "UDISE":
        payload = _generate_udise_report(conn, meta, sess, f, user or {})
    else:
        payload = _generate_mis_report(conn, meta, sess, f)

    return {
        "report_type": rtype,
        "suite": suite,
        "title": meta["title"],
        "session_id": sess["id"],
        "session_name": sess["session_name"],
        "financial_year": str(f.get("financial_year") or dc._current_fy()),
        "generated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "prepared_by": (user or {}).get("full_name") or (user or {}).get("username") or "Office Administration",
        "total_rows": len(payload["rows"]),
        **payload,
    }


def export_unified_report_file(
    conn: sqlite3.Connection,
    filters: dict,
    *,
    fmt: str = "xlsx",
    orientation: str = "portrait",
    user: dict | None = None,
) -> tuple[bytes, str, str]:
    rep = generate_unified_report(conn, filters, user=user)
    f = str(fmt or "xlsx").strip().lower()
    sch = dc.get_letterhead_config(conn)
    base = f"FGHS_{rep['suite']}_{rep['report_type']}_{_today()}"

    if f == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow([sch.get("school_name", "FULESHWARI GIRLS HS SCHOOL"), sch.get("school_address", "Sivasagar, Assam"), f"UDISE: {sch.get('udise_code') or '—'}"])
        w.writerow([rep["title"], f"Session: {rep['session_name']}", f"FY: {rep['financial_year']}", f"Generated: {rep['generated_at']}", f"By: {rep['prepared_by']}"])
        w.writerow([])
        w.writerow(rep["columns"])
        for row in rep["rows"]:
            w.writerow(row)
        return buf.getvalue().encode("utf-8-sig"), f"{base}.csv", "text/csv; charset=utf-8"

    if f == "pdf":
        land = str(orientation).lower() == "landscape"
        max_cols = 10 if land else 7
        col_w = 13 if land else 12
        lines: list[tuple[float, bool, str]] = [
            (13, True, sch.get("school_name", "FULESHWARI GIRLS HS SCHOOL")),
            (9.0, False, f"{sch.get('school_address', 'Sivasagar, Assam')} | UDISE: {sch.get('udise_code') or '—'} | {rep['suite']} Report Center"),
            (11, True, f"{rep['title']}   |   Session: {rep['session_name']}   |   FY: {rep['financial_year']}"),
            (8.5, False, f"Source: {rep['source_module']}   |   Generated: {rep['generated_at']}   |   By: {rep['prepared_by']}"),
            (8.5, False, "-" * (112 if land else 86)),
            (8.5, True, " | ".join(str(c)[:col_w].ljust(col_w) for c in rep["columns"][:max_cols])),
            (8.5, False, "-" * (112 if land else 86)),
        ]
        for row in rep["rows"][:140]:
            lines.append((8.0, False, " | ".join(str(v)[:col_w].ljust(col_w) for v in row[:max_cols])))
        if rep["total_rows"] > 140:
            lines.append((8.0, False, f"... ({rep['total_rows'] - 140} more rows available in XLSX/CSV export) ..."))
        if rep.get("disclaimer"):
            lines.append((8.0, False, f"Note: {rep['disclaimer'][:105]}"))
        lines.extend([(8.5, False, " "), (9.0, True, "Verified By / Nodal Officer                          Signature of Principal & Seal")])
        return dc.build_multipage_pdf(lines, portrait=not land), f"{base}.pdf", "application/pdf"

    wb = Workbook()
    ws = wb.add_sheet("Report Data")
    st_t = wb.style(bold=True, size=12, color="1E3A8A")
    st_h = wb.style(bold=True, color="FFFFFF", fill="1E3A8A", border=True, h="center")
    st_c = wb.style(border=True)
    ws.set(1, 1, f"{sch.get('school_name', 'FULESHWARI GIRLS HS SCHOOL')} ({sch.get('school_address', 'Sivasagar, Assam')})", st_t)
    ws.set(2, 1, f"{rep['title']} | Session: {rep['session_name']} | FY: {rep['financial_year']} | By: {rep['prepared_by']} | {rep['generated_at']}")
    for ci, col in enumerate(rep["columns"], start=1):
        ws.set(4, ci, col, st_h)
        ws.widths[ci] = max(14, min(32, len(str(col)) + 6))
    for ri, row in enumerate(rep["rows"], start=5):
        for ci, val in enumerate(row, start=1):
            ws.set(ri, ci, val, st_c)
    if rep.get("missing_alerts"):
        ws2 = wb.add_sheet("Validation & Alerts")
        ws2.set(1, 1, "Severity", st_h)
        ws2.set(1, 2, "Missing / Validation Message", st_h)
        ws2.set(1, 3, "Source Route", st_h)
        ws2.widths[2] = 48
        for ri, al in enumerate(rep["missing_alerts"], start=2):
            ws2.set(ri, 1, al["severity"], st_c)
            ws2.set(ri, 2, al["message"], st_c)
            ws2.set(ri, 3, al.get("fix_route", ""), st_c)
    return wb.to_bytes(), f"{base}.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


# --------------------------------------------------------------------------- Formal Report Submissions & Principal Approval
def list_official_report_submissions(conn: sqlite3.Connection, *, report_suite: str | None = None) -> list[dict]:
    dc.ensure_documents_schema(conn)
    w = "WHERE report_suite=?" if report_suite else ""
    args = (str(report_suite).strip().upper(),) if report_suite else ()
    return [dict(r) for r in conn.execute(f"SELECT id, report_suite, category_key, category_title, session_id, financial_year, completeness_pct, status, review_remarks, prepared_by, approved_by, approved_at, updated_at FROM erp_official_report_submissions {w} ORDER BY id DESC LIMIT 120", args).fetchall()]


def save_official_report_submission(conn: sqlite3.Connection, data: dict, user: dict, *, ip: str = "") -> dict:
    dc.ensure_documents_schema(conn)
    b = data or {}
    rep = generate_unified_report(conn, b, user=user)
    if rep["suite"] not in ("GUNOTSAV", "UDISE", "MIS"):
        raise ValueError("Invalid report suite.")
    init_stat = "SUBMITTED" if b.get("submit_now") else "DRAFT"
    cur = conn.execute(
        """INSERT INTO erp_official_report_submissions
               (report_suite, category_key, category_title, session_id, financial_year, completeness_pct,
                missing_alerts_json, snapshot_json, notes, status, prepared_by)
           VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        (
            rep["suite"], rep["report_type"], rep["title"], rep["session_id"], rep["financial_year"],
            float(rep.get("completeness_pct") or 0), json.dumps(rep.get("missing_alerts") or []),
            json.dumps({"columns": rep["columns"], "rows": rep["rows"][:200]}),
            str(b.get("notes") or "").strip(), init_stat, user.get("username", ""),
        ),
    )
    rid = cur.lastrowid
    row = dict(conn.execute("SELECT * FROM erp_official_report_submissions WHERE id=?", (rid,)).fetchone())
    ef.log_audit(conn, user=user, module_code="communication", action="REPORT_SUBMISSION_SAVE", entity_type="erp_official_report_submissions", entity_id=str(rid), summary=f"Saved {rep['suite']} report '{rep['title']}' [{init_stat}]", ip=ip)
    conn.commit()
    return row


def transition_official_report_submission(conn: sqlite3.Connection, sub_id: int, action: str, remarks: str, user: dict, *, ip: str = "") -> dict:
    dc.ensure_documents_schema(conn)
    row = conn.execute("SELECT * FROM erp_official_report_submissions WHERE id=?", (int(sub_id),)).fetchone()
    if not row:
        raise LookupError("Official report submission not found.")
    act = str(action or "").strip().upper()
    is_prin = user.get("role") in ("super_admin", "principal")
    ts = dc._now_ts()
    uname = user.get("username", "")

    if act == "SUBMIT":
        conn.execute("UPDATE erp_official_report_submissions SET status='SUBMITTED', notes=COALESCE(NULLIF(?,''),notes), updated_at=CURRENT_TIMESTAMP WHERE id=?", (remarks, int(sub_id)))
    elif act in ("APPROVED", "RETURNED", "FINALISED", "ARCHIVED"):
        if not is_prin:
            raise PermissionError("Only Principal or Super Administrator can approve, return, finalise, or archive official report submissions.")
        if act == "RETURNED" and not remarks.strip():
            raise ValueError("Review remarks are mandatory when returning a report for correction.")
        conn.execute(
            "UPDATE erp_official_report_submissions SET status=?, review_remarks=?, approved_by=?, approved_at=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (act, remarks.strip(), uname if act in ("APPROVED", "FINALISED") else row["approved_by"], ts if act in ("APPROVED", "FINALISED") else row["approved_at"], int(sub_id)),
        )
    else:
        raise ValueError("Invalid action.")

    after = dict(conn.execute("SELECT * FROM erp_official_report_submissions WHERE id=?", (int(sub_id),)).fetchone())
    ef.log_audit(conn, user=user, module_code="communication", action=f"REPORT_SUB_{act}", entity_type="erp_official_report_submissions", entity_id=str(sub_id), summary=f"{row['report_suite']} #{sub_id} -> {act}", reason=remarks, ip=ip)
    conn.commit()
    return after
