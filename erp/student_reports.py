"""Activity 5: Comprehensive 24-Preset + Custom Student Reports Center (JSON, XLSX, CSV, PDF)."""

import csv
import datetime
import io
import json
import sqlite3

import admin_modules
from xlsx_writer import Workbook
from . import admin_ops as ops
from . import foundation as ef
from . import master_data as md
from . import students as stu


STUDENT_REPORT_CATALOG = [
    {"key": "master_register", "title": "1. Student Master Register", "category": "Master Data", "desc": "Complete master list with masked IDs, status & guardians"},
    {"key": "admission_register", "title": "2. Admission Register", "category": "Enrolment", "desc": "Chronological admission numbers, dates & previous schools"},
    {"key": "class_wise_register", "title": "3. Class-wise Student Register", "category": "Enrolment", "desc": "Class-wise strength, gender split & active count"},
    {"key": "section_wise_register", "title": "4. Section-wise Student Register", "category": "Enrolment", "desc": "Section rosters with class teacher & room capacity"},
    {"key": "student_strength", "title": "5. Student Strength Report", "category": "Analytics", "desc": "Class & section strength vs configured section capacity"},
    {"key": "gender_enrolment", "title": "6. Gender-wise Enrolment Report", "category": "Analytics", "desc": "Female / Male / Other breakdown across Classes VI-XII"},
    {"key": "admission_summary", "title": "7. Admission Summary", "category": "Enrolment", "desc": "Confirmed, Draft, Pending & Rejected admissions breakdown"},
    {"key": "student_profile_report", "title": "8. Student Profile Report", "category": "Master Data", "desc": "Detailed personal, address, parent & academic summary"},
    {"key": "attendance_register", "title": "9. Attendance Register", "category": "Attendance", "desc": "Student attendance totals, present, absent & leave counts"},
    {"key": "monthly_attendance", "title": "10. Monthly Attendance Report", "category": "Attendance", "desc": "Month-scoped working days, present & attendance %"},
    {"key": "annual_attendance", "title": "11. Annual Attendance Report", "category": "Attendance", "desc": "Session-wide cumulative attendance percentage"},
    {"key": "low_attendance", "title": "12. Low Attendance Report (<75%)", "category": "Attendance", "desc": "Students below configured 75% attendance threshold"},
    {"key": "promotion_report", "title": "13. Student Promotion Report", "category": "Enrolment", "desc": "Promoted, detained/repeated & session transition records"},
    {"key": "tc_register", "title": "14. TC Register", "category": "Certificates", "desc": "Issued Transfer Certificates with serial numbers & dates"},
    {"key": "character_cert_register", "title": "15. Character Certificate Register", "category": "Certificates", "desc": "Character & Bonafide certificates application/issue log"},
    {"key": "transfer_report", "title": "16. Student Transfer & Withdrawal Report", "category": "Certificates", "desc": "Transferred, withdrawn & alumni students with reasons"},
    {"key": "pending_documents", "title": "17. Student Document Pending Report", "category": "Compliance", "desc": "Missing birth certificate, photo, passbook or TC checklist"},
    {"key": "session_wise_report", "title": "18. Academic Session-wise Student Report", "category": "Analytics", "desc": "Multi-session enrolment & strength comparison"},
    {"key": "hs_stream_report", "title": "19. Class XI/XII Stream-wise Report", "category": "Enrolment", "desc": "Arts, Science & Commerce stream + elective subjects"},
    {"key": "roll_number_list", "title": "20. Roll Number List", "category": "Master Data", "desc": "Clean roll number call-sheet by class and section"},
    {"key": "guardian_contact_list", "title": "21. Parent / Guardian Contact List", "category": "Master Data", "desc": "Primary guardian, relationship, mobile & emergency phone"},
    {"key": "student_history_report", "title": "22. Student History Report", "category": "Analytics", "desc": "Multi-session progression per student UID"},
    {"key": "data_verification_report", "title": "23. Student Data Verification Report", "category": "Compliance", "desc": "Audit of blank DOB, address, guardian phone or checklist"},
    {"key": "custom_report", "title": "24. Custom Student Report", "category": "Custom", "desc": "Configurable columns and dynamic multi-criteria filters"},
]

CUSTOM_COLUMN_OPTIONS = [
    ("student_uid", "Student ID"),
    ("registration_no", "Admission No"),
    ("full_name", "Student Name"),
    ("full_name_as", "Name (Assamese)"),
    ("section_label", "Class & Section"),
    ("roll_no", "Roll No"),
    ("gender", "Gender"),
    ("dob", "DOB"),
    ("category", "Category"),
    ("medium", "Medium"),
    ("stream", "Stream"),
    ("elective_subjects", "Electives"),
    ("father_name", "Father's Name"),
    ("mother_name", "Mother's Name"),
    ("guardian_name", "Guardian"),
    ("guardian_phone", "Guardian Phone"),
    ("aadhaar_masked", "Aadhaar (Masked)"),
    ("apaar_masked", "APAAR (Masked)"),
    ("district", "District"),
    ("admission_date", "Admission Date"),
    ("enrolment_status", "Status"),
    ("tc_number", "TC No"),
]


def _filtered_enrolments(conn: sqlite3.Connection, filters: dict, actor_user: dict | None = None) -> tuple[int | None, str, list]:
    md.ensure_master_schema(conn)
    act = admin_modules.get_active_session(conn)
    sid = int(filters["session_id"]) if filters.get("session_id") else (act["id"] if act else None)
    sess_name = ""
    if sid:
        srow = conn.execute("SELECT session_name FROM academic_sessions WHERE id=?", (sid,)).fetchone()
        sess_name = srow["session_name"] if srow else f"Session {sid}"

    where = ["COALESCE(p.is_archived,0)=0"]
    args = []
    if sid and filters.get("report_type") not in ("session_wise_report", "student_history_report"):
        where.append("e.session_id = ?")
        args.append(sid)
    if filters.get("class_id"):
        where.append("e.class_id = ?")
        args.append(int(filters["class_id"]))
    if filters.get("section_id"):
        where.append("e.section_id = ?")
        args.append(int(filters["section_id"]))
    if filters.get("gender"):
        g = str(filters["gender"]).strip().lower()
        if g in ("f", "female"):
            where.append("LOWER(p.gender) IN ('f','female')")
        elif g in ("m", "male"):
            where.append("LOWER(p.gender) IN ('m','male')")
        else:
            where.append("LOWER(p.gender) NOT IN ('f','female','m','male')")
    if filters.get("status"):
        where.append("e.enrolment_status = ?")
        args.append(str(filters["status"]).strip().upper())
    if filters.get("record_state"):
        where.append("COALESCE(p.record_state,'CONFIRMED') = ?")
        args.append(str(filters["record_state"]).strip().upper())
    if filters.get("admission_from"):
        where.append("p.admission_date >= ?")
        args.append(str(filters["admission_from"]).strip())
    if filters.get("admission_to"):
        where.append("p.admission_date <= ?")
        args.append(str(filters["admission_to"]).strip())
    if filters.get("q"):
        like = f"%{str(filters['q']).strip()}%"
        where.append("(p.full_name LIKE ? OR p.student_uid LIKE ? OR COALESCE(p.registration_no,'') LIKE ? OR e.roll_no LIKE ?)")
        args.extend([like, like, like, like])

    rows = [
        stu._mask_sensitive_student_fields(dict(r), actor_user, include_full_if_privileged=False)
        for r in conn.execute(
            f"""SELECT p.*, e.id AS enrolment_id, e.session_id, acs.session_name,
                       e.class_id, c.name AS class_name, e.section_id, s.name AS section_name,
                       c.name || ' - ' || s.name AS section_label,
                       COALESCE(s.student_capacity, 60) AS student_capacity,
                       e.roll_no, e.stream, e.elective_subjects, e.enrolment_status, e.remarks AS enrolment_remarks,
                       (SELECT g.full_name FROM erp_student_guardians sg JOIN erp_guardians g ON g.id=sg.guardian_id
                        WHERE sg.student_id=p.id ORDER BY sg.is_primary DESC, sg.id ASC LIMIT 1) AS guardian_name,
                       (SELECT g.relation FROM erp_student_guardians sg JOIN erp_guardians g ON g.id=sg.guardian_id
                        WHERE sg.student_id=p.id ORDER BY sg.is_primary DESC, sg.id ASC LIMIT 1) AS guardian_relation,
                       (SELECT g.phone FROM erp_student_guardians sg JOIN erp_guardians g ON g.id=sg.guardian_id
                        WHERE sg.student_id=p.id ORDER BY sg.is_primary DESC, sg.id ASC LIMIT 1) AS guardian_phone
                FROM erp_student_enrolments e
                JOIN erp_student_profiles p ON p.id = e.student_id
                JOIN sections s ON s.id = e.section_id
                JOIN classes c ON c.id = e.class_id
                JOIN academic_sessions acs ON acs.id = e.session_id
                WHERE {' AND '.join(where)}
                ORDER BY acs.start_date DESC, c.id ASC, s.name ASC, CAST(e.roll_no AS INTEGER) ASC, e.roll_no ASC
                LIMIT 2000""",
            tuple(args),
        ).fetchall()
    ]
    return sid, sess_name, rows


def _attendance_stats_map(conn: sqlite3.Connection, sid: int | None, month: str | None = None) -> dict:
    if not stu._table_exists(conn, "erp_student_attendance"):
        return {}
    where = ["1=1"]
    args = []
    if sid:
        where.append("session_id = ?")
        args.append(sid)
    if month:
        where.append("substr(att_date, 1, 7) = ?")
        args.append(str(month).strip()[:7])
    out = {}
    for r in conn.execute(
        f"""SELECT student_id,
                   COUNT(*) AS total_days,
                   SUM(CASE WHEN status='PRESENT' THEN 1 ELSE 0 END) AS present_days,
                   SUM(CASE WHEN status='ABSENT' THEN 1 ELSE 0 END) AS absent_days,
                   SUM(CASE WHEN status IN ('LATE','ON_LEAVE','EXCUSED') THEN 1 ELSE 0 END) AS other_days
            FROM erp_student_attendance
            WHERE {' AND '.join(where)}
            GROUP BY student_id""",
        tuple(args),
    ).fetchall():
        td = int(r["total_days"] or 0)
        pd = int(r["present_days"] or 0)
        out[r["student_id"]] = {
            "total_days": td,
            "present_days": pd,
            "absent_days": int(r["absent_days"] or 0),
            "other_days": int(r["other_days"] or 0),
            "pct": round((pd / td) * 100.0, 1) if td else 0.0,
        }
    return out


def generate_student_report(conn: sqlite3.Connection, filters: dict, actor_user: dict | None = None) -> dict:
    rtype = str((filters or {}).get("report_type") or "master_register").strip()
    meta = next((r for r in STUDENT_REPORT_CATALOG if r["key"] == rtype), None)
    if not meta:
        raise ValueError(f"Unknown student report type '{rtype}'.")

    sid, sess_name, base_rows = _filtered_enrolments(conn, filters or {}, actor_user=actor_user)
    columns = []
    rows = []

    if rtype in ("class_wise_register", "gender_enrolment", "student_strength", "session_wise_report"):
        if rtype == "session_wise_report":
            columns = ["Session", "Total Enrolled", "Active", "Promoted", "Exited/TC", "Female", "Male"]
            agg = {}
            for r in base_rows:
                b = agg.setdefault(r["session_name"], {"tot": 0, "act": 0, "prm": 0, "ext": 0, "f": 0, "m": 0})
                b["tot"] += 1
                b["act"] += 1 if r["enrolment_status"] == "ACTIVE" else 0
                b["prm"] += 1 if r["enrolment_status"] == "PROMOTED" else 0
                b["ext"] += 1 if r["enrolment_status"] in ("TRANSFERRED", "WITHDRAWN") else 0
                gl = (r.get("gender") or "").lower()
                b["f"] += 1 if gl in ("f", "female") else 0
                b["m"] += 1 if gl in ("m", "male") else 0
            for k, v in agg.items():
                rows.append([k, v["tot"], v["act"], v["prm"], v["ext"], v["f"], v["m"]])
        elif rtype == "student_strength":
            columns = ["Class & Section", "Stream", "Capacity", "Enrolled", "Vacancy", "Female", "Male"]
            agg = {}
            for r in base_rows:
                if r["enrolment_status"] != "ACTIVE":
                    continue
                b = agg.setdefault(
                    r["section_label"],
                    {"stream": r.get("stream") or "General", "cap": int(r.get("student_capacity") or 60), "cnt": 0, "f": 0, "m": 0},
                )
                b["cnt"] += 1
                gl = (r.get("gender") or "").lower()
                b["f"] += 1 if gl in ("f", "female") else 0
                b["m"] += 1 if gl in ("m", "male") else 0
            for k, v in agg.items():
                rows.append([k, v["stream"], v["cap"], v["cnt"], max(0, v["cap"] - v["cnt"]), v["f"], v["m"]])
        else:
            columns = ["Class", "Total Enrolments", "Active", "Female", "Male", "Other"]
            agg = {}
            for r in base_rows:
                b = agg.setdefault(r["class_name"], {"tot": 0, "act": 0, "f": 0, "m": 0, "o": 0})
                b["tot"] += 1
                b["act"] += 1 if r["enrolment_status"] == "ACTIVE" else 0
                gl = (r.get("gender") or "").lower()
                if gl in ("f", "female"):
                    b["f"] += 1
                elif gl in ("m", "male"):
                    b["m"] += 1
                else:
                    b["o"] += 1
            for k, v in agg.items():
                rows.append([k, v["tot"], v["act"], v["f"], v["m"], v["o"]])

    elif rtype == "section_wise_register":
        columns = ["Class & Section", "Roll", "Student ID", "Name", "Gender", "Stream", "Status"]
        rows = [[r["section_label"], r["roll_no"], r["student_uid"], r["full_name"], r["gender"], r.get("stream") or "—", r["enrolment_status"]] for r in base_rows]

    elif rtype == "admission_register":
        columns = ["Admission No", "Student ID", "Admission Date", "Student Name", "Class & Section", "Previous School", "State", "Guardian Phone"]
        rows = [[r.get("registration_no") or "—", r["student_uid"], r.get("admission_date") or "—", r["full_name"], r["section_label"], r.get("previous_school") or "—", r.get("record_state") or "CONFIRMED", r.get("guardian_phone") or r.get("phone") or "—"] for r in base_rows]

    elif rtype == "admission_summary":
        columns = ["Admission State", "Student Count", "Active Profiles", "Transferred/Withdrawn"]
        agg = {}
        for r in base_rows:
            st = r.get("record_state") or "CONFIRMED"
            b = agg.setdefault(st, {"cnt": 0, "act": 0, "ext": 0})
            b["cnt"] += 1
            b["act"] += 1 if r["status"] == "ACTIVE" else 0
            b["ext"] += 1 if r["status"] in ("TRANSFERRED", "WITHDRAWN") else 0
        rows = [[k, v["cnt"], v["act"], v["ext"]] for k, v in agg.items()]

    elif rtype in ("attendance_register", "monthly_attendance", "annual_attendance", "low_attendance"):
        m_filter = filters.get("month") if rtype == "monthly_attendance" else None
        att_map = _attendance_stats_map(conn, sid if rtype != "annual_attendance" else None, m_filter)
        min_pct = float(filters.get("min_attendance_pct") or 75.0)
        columns = ["Student ID", "Class & Section", "Roll", "Student Name", "Marked Days", "Present", "Absent", "Attendance %"]
        for r in base_rows:
            if r["enrolment_status"] != "ACTIVE":
                continue
            st = att_map.get(r["id"], {"total_days": 0, "present_days": 0, "absent_days": 0, "pct": 0.0})
            if rtype == "low_attendance" and (st["total_days"] == 0 or st["pct"] >= min_pct):
                continue
            rows.append([r["student_uid"], r["section_label"], r["roll_no"], r["full_name"], st["total_days"], st["present_days"], st["absent_days"], f"{st['pct']:.1f}%"])

    elif rtype == "promotion_report":
        columns = ["Student ID", "Student Name", "Session", "Class & Section", "Roll No", "Status", "Remarks"]
        rows = [
            [r["student_uid"], r["full_name"], r["session_name"], r["section_label"], r["roll_no"], r["enrolment_status"], r.get("enrolment_remarks") or "—"]
            for r in base_rows if r["enrolment_status"] in ("PROMOTED", "COMPLETED") or "promot" in (r.get("enrolment_remarks") or "").lower() or "detain" in (r.get("enrolment_remarks") or "").lower()
        ]

    elif rtype in ("tc_register", "character_cert_register"):
        want_type = "TC" if rtype == "tc_register" else "CHARACTER"
        columns = ["Cert Type", "Serial No", "Status", "Student ID", "Student Name", "Last Class", "App Date", "Issue Date", "Reason / Remarks"]
        q_res = conn.execute(
            """SELECT c.*, p.student_uid, p.full_name
               FROM erp_certificate_requests c
               JOIN erp_student_profiles p ON p.id=c.student_id
               WHERE c.cert_type=?
               ORDER BY c.id DESC""",
            (want_type,),
        ).fetchall()
        rows = [[r["cert_type"], r["serial_no"] or "Pending", r["status"], r["student_uid"], r["full_name"], r["last_class"] or "—", r["application_date"] or "—", r["issue_date"] or "—", r["reason"] or "—"] for r in q_res]
        if want_type == "TC":
            seen_uids = {x[3] for x in rows}
            for legacy in stu.list_tc_register(conn):
                if legacy["student_uid"] not in seen_uids:
                    rows.append(["TC", legacy["tc_number"] or "—", "ISSUED", legacy["student_uid"], legacy["full_name"], legacy["last_class"] or "—", legacy["tc_date"] or "—", legacy["tc_date"] or "—", legacy["tc_reason"] or "—"])

    elif rtype == "transfer_report":
        columns = ["Student ID", "Student Name", "Status", "TC No", "TC Date", "Reason", "Last Class & Section"]
        rows = [[r["student_uid"], r["full_name"], r["status"], r.get("tc_number") or "—", r.get("tc_date") or "—", r.get("tc_reason") or "—", r["section_label"]] for r in base_rows if r["status"] in ("TRANSFERRED", "WITHDRAWN", "ALUMNI")]

    elif rtype == "pending_documents":
        columns = ["Student ID", "Name", "Class & Section", "Submitted Count", "Missing Checklist Items"]
        for r in base_rows:
            if r["status"] != "ACTIVE":
                continue
            ck = stu._norm_checklist(r.get("doc_checklist_json"))
            missing = [k.replace("_", " ").title() for k, ok in ck.items() if not ok]
            if missing:
                rows.append([r["student_uid"], r["full_name"], r["section_label"], f"{len(ck) - len(missing)}/{len(ck)}", ", ".join(missing)])

    elif rtype == "hs_stream_report":
        columns = ["Student ID", "Student Name", "Class & Section", "Roll No", "Stream", "Elective Subjects"]
        rows = [[r["student_uid"], r["full_name"], r["section_label"], r["roll_no"], r.get("stream") or "—", r.get("elective_subjects") or "—"] for r in base_rows if any(tok in r["class_name"].upper() for tok in ("XI", "11", "12")) or r.get("stream")]

    elif rtype == "roll_number_list":
        columns = ["Class & Section", "Roll No", "Student ID", "Student Name", "Medium", "Gender"]
        rows = [[r["section_label"], r["roll_no"], r["student_uid"], r["full_name"], r.get("medium") or "Assamese", r["gender"]] for r in base_rows if r["enrolment_status"] == "ACTIVE"]

    elif rtype == "guardian_contact_list":
        columns = ["Student ID", "Student Name", "Class & Section", "Guardian Name", "Relation", "Mobile", "Emergency Contact", "Address"]
        rows = [[r["student_uid"], r["full_name"], r["section_label"], r.get("guardian_name") or "—", r.get("guardian_relation") or "—", r.get("guardian_phone") or r.get("phone") or "—", r.get("emergency_contact") or "—", r.get("address") or r.get("village_town") or "—"] for r in base_rows]

    elif rtype == "student_history_report":
        columns = ["Student ID", "Student Name", "Session", "Class & Section", "Roll No", "Enrolment Status", "TC No"]
        rows = [[r["student_uid"], r["full_name"], r["session_name"], r["section_label"], r["roll_no"], r["enrolment_status"], r.get("tc_number") or "—"] for r in base_rows]

    elif rtype == "data_verification_report":
        columns = ["Student ID", "Student Name", "Class & Section", "Gaps Identified", "Record State"]
        for r in base_rows:
            gaps = []
            if not (r.get("dob") or "").strip():
                gaps.append("Missing DOB")
            if not (r.get("guardian_phone") or r.get("phone") or "").strip():
                gaps.append("Missing Contact")
            if not (r.get("address") or r.get("village_town") or "").strip():
                gaps.append("Missing Address")
            if not (r.get("category") or "").strip():
                gaps.append("Missing Category")
            if gaps:
                rows.append([r["student_uid"], r["full_name"], r["section_label"], ", ".join(gaps), r.get("record_state") or "CONFIRMED"])

    elif rtype == "custom_report":
        req_cols = filters.get("columns") or ["student_uid", "full_name", "section_label", "roll_no", "gender", "guardian_phone", "enrolment_status"]
        col_map = dict(CUSTOM_COLUMN_OPTIONS)
        valid_keys = [k for k in req_cols if k in col_map] or ["student_uid", "full_name", "section_label", "roll_no"]
        columns = [col_map[k] for k in valid_keys]
        rows = [[r.get(k) or "—" for k in valid_keys] for r in base_rows]

    else:
        # master_register, student_profile_report
        columns = ["Student ID", "Admission No", "Student Name", "Assamese Name", "Class & Section", "Roll No", "DOB", "Gender", "Category", "Aadhaar (Masked)", "Guardian", "Phone", "Status"]
        rows = [
            [r["student_uid"], r.get("registration_no") or "—", r["full_name"], r.get("full_name_as") or "—", r["section_label"], r["roll_no"], r.get("dob") or "—", r["gender"], r.get("category") or "—", r.get("aadhaar_masked") or "—", r.get("guardian_name") or "—", r.get("guardian_phone") or r.get("phone") or "—", r["enrolment_status"]]
            for r in base_rows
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


def export_student_report_file(conn: sqlite3.Connection, filters: dict, fmt: str = "xlsx", actor_user: dict | None = None) -> tuple[bytes, str, str]:
    rep = generate_student_report(conn, filters, actor_user=actor_user)
    f = str(fmt or "xlsx").strip().lower()
    base_name = f"FGHS_{rep['report_type']}_{datetime.date.today().isoformat()}"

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
            lines.append((8.0, False, f"... ({rep['total_rows'] - 60} more records in XLSX/CSV export) ..."))
        return ops._build_pdf_bytes(lines), f"{base_name}.pdf", "application/pdf"

    wb = Workbook()
    ws = wb.add_sheet("Report")
    st_t = wb.style(bold=True, size=12, color="1E3A8A")
    st_h = wb.style(bold=True, color="FFFFFF", fill="1E3A8A", border=True, h="center")
    st_c = wb.style(border=True)
    ws.set(1, 1, "FULESHWARI GIRLS' HIGHER SECONDARY SCHOOL, SIVASAGAR", st_t)
    ws.set(2, 1, f"{rep['title']} | Session: {rep['session_name']} | Generated: {rep['generated_at']} | By: {rep['prepared_by']}")
    for ci, col in enumerate(rep["columns"], start=1):
        ws.set(4, ci, col, st_h)
        ws.widths[ci] = 18
    for ri, row in enumerate(rep["rows"], start=5):
        for ci, val in enumerate(row, start=1):
            ws.set(ri, ci, val, st_c)
    return wb.to_bytes(), f"{base_name}.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
