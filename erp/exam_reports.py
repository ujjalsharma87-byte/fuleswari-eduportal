"""Examination Management v2 (Stage 4): All 28 Official Exam Reports, Bulk Report Card Booklet & Exports."""

import csv
import io
import sqlite3

import admin_modules
from xlsx_writer import Workbook
from . import academics as acad
from . import admin_ops as ops
from . import documents_core as dc
from . import exam_logistics as logi
from . import exam_mgmt_core as core
from . import exam_results_analytics as era

EXAM_REPORT_CATALOG = [
    ("EXR01", "Examination Routine (Master)"),
    ("EXR02", "Class-wise Examination Schedule"),
    ("EXR03", "Subject-wise Examination Schedule"),
    ("EXR04", "Room-wise Seat Plan"),
    ("EXR05", "Student-wise Seat Plan"),
    ("EXR06", "Room Attendance Sheet"),
    ("EXR07", "Teacher Invigilation Duty Chart"),
    ("EXR08", "Teacher-wise Duty Order"),
    ("EXR09", "Room-wise Duty Chart"),
    ("EXR10", "Marks Entry Completion Report"),
    ("EXR11", "Marks Entry Pending Report"),
    ("EXR12", "Subject-wise Marks Register"),
    ("EXR13", "Class-wise Tabulation Sheet"),
    ("EXR14", "Student-wise Tabulation Sheet"),
    ("EXR15", "Consolidated Result Sheet"),
    ("EXR16", "Merit List"),
    ("EXR17", "Class-wise Result Summary"),
    ("EXR18", "Subject-wise Result Analysis"),
    ("EXR19", "Pass / Fail Report"),
    ("EXR20", "Grade Distribution Report"),
    ("EXR21", "Student Report Card Register"),
    ("EXR22", "Academic Performance Report"),
    ("EXR23", "Students Requiring Improvement Report"),
    ("EXR24", "Examination Discrepancy & Audit Report"),
    ("EXR25", "Result Approval Report"),
    ("EXR26", "Examination Attendance Report"),
    ("EXR27", "Practical Examination Report"),
    ("EXR28", "Annual Examination Consolidated Report"),
]


def get_exam_report_catalog() -> list[dict]:
    return [{"code": c, "title": t} for c, t in EXAM_REPORT_CATALOG]


def _pack(code: str, title: str, exam_name: str, headers: list[str], rows: list[list], *, note: str = "") -> dict:
    return {
        "code": code,
        "title": title,
        "exam_name": exam_name,
        "headers": headers,
        "rows": rows,
        "row_count": len(rows),
        "note": note,
        "generated_at": core._now_ts(),
    }


def generate_exam_report(
    conn: sqlite3.Connection,
    code: str,
    *,
    exam_id: int,
    section_id: int | None = None,
    subject_id: int | None = None,
    room_no: str = "",
) -> dict:
    core.ensure_exam_mgmt_v2_schema(conn)
    rc = str(code or "EXR01").strip().upper()
    titles = dict(EXAM_REPORT_CATALOG)
    if rc not in titles:
        raise ValueError(f"Unknown report code '{rc}'.")
    title = titles[rc]

    eid = int(exam_id)
    ex = conn.execute("SELECT ex.*, acs.session_name FROM erp_exams ex JOIN academic_sessions acs ON acs.id=ex.session_id WHERE ex.id=?", (eid,)).fetchone()
    if not ex:
        raise LookupError("Examination not found.")
    ename = f"{ex['exam_name']} ({ex['session_name']})"

    # Routine-based reports EXR01, EXR02, EXR03
    if rc in ("EXR01", "EXR02", "EXR03"):
        slots = acad.get_exam_logistics(conn, exam_id=eid)["routine"]
        if section_id:
            slots = [s for s in slots if int(s["section_id"]) == int(section_id)]
        if subject_id:
            slots = [s for s in slots if int(s["subject_id"]) == int(subject_id)]
        if rc == "EXR03":
            slots = sorted(slots, key=lambda s: (s["subject_name"], s.get("exam_date") or "9999"))
        rows = [[s.get("exam_date") or "TBD", s.get("start_time") or "-", s.get("end_time") or "-", s["section_label"], s["subject_name"], s.get("exam_mode") or "THEORY", s.get("room_no") or "-", s["max_total"], s["pass_marks"]] for s in slots]
        return _pack(rc, title, ename, ["Date", "Start", "End", "Class/Sec", "Subject", "Mode", "Room", "Max", "Pass"], rows)

    # Seat Plan reports EXR04, EXR05, EXR06
    if rc in ("EXR04", "EXR05", "EXR06"):
        seats = logi.list_seat_plan_v2(conn, eid, room_no=room_no)
        if rc == "EXR05":
            seats = sorted(seats, key=lambda s: (s["section_label"], int(s["roll_no"]) if str(s["roll_no"]).isdigit() else 9999))
        if rc == "EXR06":
            rows = [[s["room_no"], s["seat_no"], s["roll_no"], s["full_name"], s["section_label"], "_______", ""] for s in seats]
            return _pack(rc, title, ename, ["Room", "Seat No", "Roll No", "Student Name", "Class/Sec", "Student Signature", "Invigilator Initials"], rows)
        rows = [[s["room_no"], s["seat_no"], s.get("seat_date") or "-", s.get("exam_session") or "MORNING", s["section_label"], s["roll_no"], s["full_name"], s["student_uid"]] for s in seats]
        return _pack(rc, title, ename, ["Room", "Seat No", "Date", "Session", "Class/Sec", "Roll", "Student Name", "UID"], rows)

    # Duty reports EXR07, EXR08, EXR09
    if rc in ("EXR07", "EXR08", "EXR09"):
        duties = logi.list_duties_v2(conn, eid)
        if rc == "EXR08":
            duties = sorted(duties, key=lambda d: (d["teacher_name"], d["duty_date"], d["start_time"]))
        elif rc == "EXR09":
            duties = sorted(duties, key=lambda d: (d["room_no"], d["duty_date"], d["start_time"]))
        rows = [[d["duty_date"], d.get("exam_session") or "MORNING", f"{d['start_time']}-{d['end_time']}", d["room_no"], d["teacher_name"], d["role_type"], d.get("reporting_time") or "09:00", d.get("duty_status") or "ASSIGNED"] for d in duties]
        return _pack(rc, title, ename, ["Date", "Session", "Timing", "Room", "Teacher", "Duty Type", "Report Time", "Status"], rows)

    # Marks Completion & Pending EXR10, EXR11
    if rc in ("EXR10", "EXR11"):
        papers = conn.execute(
            """SELECT es.*, c.name || ' - ' || s.name AS section_label, sub.name AS subject_name,
                      (SELECT COUNT(*) FROM erp_exam_marks m WHERE m.exam_subject_id=es.id) AS entered_cnt,
                      (SELECT COUNT(*) FROM erp_student_enrolments e WHERE e.session_id=? AND e.section_id=es.section_id AND e.enrolment_status='ACTIVE') AS expected_cnt
               FROM erp_exam_subjects es
               JOIN sections s ON s.id=es.section_id JOIN classes c ON c.id=s.class_id JOIN subjects sub ON sub.id=es.subject_id
               WHERE es.exam_id=? ORDER BY c.id, s.name, sub.name""",
            (ex["session_id"], eid),
        ).fetchall()
        rows = []
        for p in papers:
            pct = round((p["entered_cnt"] / p["expected_cnt"]) * 100.0, 1) if p["expected_cnt"] else 0.0
            if rc == "EXR11" and p["entered_cnt"] >= p["expected_cnt"] and (p["submission_status"] or "DRAFT") in ("VERIFIED", "APPROVED", "LOCKED"):
                continue
            rows.append([p["section_label"], p["subject_name"], p["entered_cnt"], p["expected_cnt"], f"{pct}%", p["submission_status"] or "DRAFT", p["submitted_by"] or "-", p["verified_by"] or "-"])
        return _pack(rc, title, ename, ["Class/Sec", "Subject", "Entered", "Expected", "Completion", "Workflow", "Submitted By", "Verified By"], rows)

    # Audit & Approval reports EXR24, EXR25
    if rc == "EXR24":
        auds = acad.list_marks_audit_history(conn, exam_id=eid)
        rows = [[a["created_at"], a["student_uid"], a["full_name"], a["subject_name"], f"{a['old_total']} ({a['old_status']})", f"{a['new_total']} ({a['new_status']})", a["reason"], a["edited_by"]] for a in auds]
        return _pack(rc, title, ename, ["Date/Time", "UID", "Student", "Subject", "Old", "New", "Reason", "Edited By"], rows)

    if rc == "EXR25":
        val = era.validate_exam_results(conn, eid, section_id=section_id)
        rows = [
            ["Examination Status", ex["status"], ex["result_status"] or "PENDING"],
            ["Approved By", ex["approved_by"] or "-", ex["approved_at"] or "-"],
            ["Published By", ex["published_by"] or "-", ex["published_at"] or "-"],
            ["Validation Ready", "YES" if val["ready"] else "NO", f"{val['error_count']} errors, {val['warning_count']} warnings"],
        ]
        for err in val["errors"]:
            rows.append(["Validation Error", err["code"], err["message"]])
        return _pack(rc, title, ename, ["Field", "Value", "Details"], rows)

    # Practical Exam Report EXR27
    if rc == "EXR27":
        tab = era.compute_tabulation_v2(conn, eid, section_id=section_id, subject_id=subject_id)
        rows = []
        for t in tab["tabulation"]:
            for sc in t["subjects"]:
                if sc.get("practical_marks", 0) > 0 or any(p["max_practical"] > 0 and p["subject_name"] == sc["subject_name"] for p in tab["papers"]):
                    rows.append([t["section_label"], t["roll_no"], t["full_name"], sc["subject_name"], sc.get("theory_marks", 0), sc.get("practical_marks", 0), sc["total_marks"], sc["grade"]])
        return _pack(rc, title, ename, ["Class/Sec", "Roll", "Student Name", "Subject", "Theory", "Practical", "Total", "Grade"], rows)

    # Attendance report EXR26
    if rc == "EXR26":
        tab = era.compute_tabulation_v2(conn, eid, section_id=section_id, subject_id=subject_id)
        rows = []
        for t in tab["tabulation"]:
            pres = sum(1 for sc in t["subjects"] if sc["status"] == "PRESENT")
            ab = sum(1 for sc in t["subjects"] if sc["status"] == "ABSENT")
            exm = sum(1 for sc in t["subjects"] if sc["status"] == "EXEMPTED")
            rows.append([t["section_label"], t["roll_no"], t["full_name"], t["subjects_count"], pres, ab, exm, t["overall_result"]])
        return _pack(rc, title, ename, ["Class/Sec", "Roll", "Student Name", "Subjects", "Present", "Absent", "Exempted", "Result"], rows)

    # Remaining marks / tabulation / analytics / consolidated reports
    an = era.get_exam_analytics_v2(conn, eid, section_id=section_id, subject_id=subject_id)
    tab = era.compute_tabulation_v2(conn, eid, section_id=section_id, subject_id=subject_id)

    if rc in ("EXR12",):
        rows = []
        for t in tab["tabulation"]:
            for sc in t["subjects"]:
                rows.append([t["section_label"], sc["subject_name"], t["roll_no"], t["full_name"], sc.get("theory_marks", 0), sc.get("practical_marks", 0), sc.get("internal_marks", 0), sc["total_marks"], sc["max_total"], sc["grade"], "PASS" if sc["passed"] else sc["status"]])
        return _pack(rc, title, ename, ["Class/Sec", "Subject", "Roll", "Student Name", "Theory", "Prac", "Int", "Total", "Max", "Grade", "Status"], rows)

    if rc in ("EXR13", "EXR14", "EXR15", "EXR21", "EXR28"):
        rows = [[t["rank"] or "-", t["section_label"], t["roll_no"], t["student_uid"], t["full_name"], t["grand_total"], t["grand_max"], f"{t['percentage']}%", t["overall_grade"], t["division"], t["overall_result"]] for t in tab["tabulation"]]
        return _pack(rc, title, ename, ["Rank", "Class/Sec", "Roll", "UID", "Student Name", "Obtained", "Max", "Pct %", "Grade", "Division", "Result"], rows)

    if rc == "EXR16":
        top = sorted([t for t in tab["tabulation"] if t["overall_result"] == "PASS"], key=lambda x: (-x["percentage"], -x["grand_total"]))
        rows = [[t["rank"] or idx, t["section_label"], t["roll_no"], t["full_name"], t["grand_total"], f"{t['percentage']}%", t["overall_grade"], t["division"]] for idx, t in enumerate(top, start=1)]
        return _pack(rc, title, ename, ["Rank", "Class/Sec", "Roll", "Student Name", "Grand Total", "Pct %", "Grade", "Division"], rows)

    if rc in ("EXR17", "EXR22"):
        rows = [[s["section_label"], s["appeared"], s["passed"], s["appeared"] - s["passed"], f"{s['pass_pct']}%", f"{s['avg_pct']}%"] for s in an["section_comparison"]]
        return _pack(rc, title, ename, ["Class / Section", "Appeared", "Passed", "Failed", "Pass %", "Average %"], rows, note=an["calculation_note"])

    if rc == "EXR18":
        rows = [[s["section_label"], s["subject_name"], s["appeared"], s["passed"], f"{s['pass_pct']}%", s["mean"], s["median"], s["highest"], s["lowest"]] for s in an["subject_stats"]]
        return _pack(rc, title, ename, ["Section", "Subject", "Appeared", "Passed", "Pass %", "Mean", "Median", "Highest", "Lowest"], rows)

    if rc == "EXR19":
        rows = [[t["section_label"], t["roll_no"], t["full_name"], t["grand_total"], f"{t['percentage']}%", t["overall_result"], ", ".join(t["failed_subjects"]) or "-"] for t in tab["tabulation"]]
        return _pack(rc, title, ename, ["Class/Sec", "Roll", "Student", "Total", "Pct %", "Result", "Failed Subjects"], rows)

    if rc == "EXR20":
        tot = max(1, an["sample_size"])
        rows = [[g, c, f"{round(c * 100.0 / tot, 1)}%"] for g, c in sorted(an["grade_distribution"].items())]
        return _pack(rc, title, ename, ["Grade", "Students", "Share %"], rows)

    if rc == "EXR23":
        rows = [[t["section_label"], t["roll_no"], t["full_name"], f"{t['percentage']}%", t["overall_result"], ", ".join(t["failed_subjects"]) or "Low aggregate"] for t in an["needs_improvement"]]
        return _pack(rc, title, ename, ["Class/Sec", "Roll", "Student Name", "Pct %", "Result", "Area Needing Focus"], rows)

    raise ValueError(f"Unsupported report {rc}.")


# ---------------------------------------------------------------------------
# PDF, XLSX, CSV Exporters & Bulk Report Card Booklet PDF
# ---------------------------------------------------------------------------

def export_exam_report_csv(pack: dict) -> tuple[bytes, str]:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([pack["title"], pack["exam_name"]])
    w.writerow(pack["headers"])
    for r in pack["rows"]:
        w.writerow(r)
    return buf.getvalue().encode("utf-8-sig"), f"Exam_{pack['code']}.csv"


def export_exam_report_xlsx(pack: dict) -> tuple[bytes, str]:
    wb = Workbook()
    st_t = wb.style(bold=True, color="1E3A8A")
    st_h = wb.style(bold=True, color="FFFFFF", fill="1E3A8A", border=True, h="center")
    st_c = wb.style(border=True)
    ws = wb.add_sheet(pack["code"])
    ws.set(1, 1, f"Fuleswari Girls' HS School — {pack['title']}", st_t)
    ws.set(2, 1, f"Examination: {pack['exam_name']}")
    for ci, h in enumerate(pack["headers"], start=1):
        ws.set(4, ci, h, st_h)
        ws.widths[ci] = 17
    for ri, row in enumerate(pack["rows"], start=5):
        for ci, v in enumerate(row, start=1):
            ws.set(ri, ci, v, st_c)
    return wb.to_bytes(), f"FGHS_Exam_{pack['code']}.xlsx"


def export_exam_report_pdf(conn: sqlite3.Connection, pack: dict, *, portrait: bool = False) -> tuple[bytes, str]:
    sch = admin_modules.get_school_profile(conn)
    sname = sch.get("school_name", "FULESHWARI GIRLS' HS SCHOOL")
    saddr = sch.get("school_address", "SIVASAGAR, ASSAM")
    max_chars = 94 if portrait else 130
    headers = pack.get("headers") or []
    ncols = max(1, len(headers))
    col_w = max(8, (max_chars - ncols + 1) // ncols)

    def _fit(vals):
        return (" ".join(str(v if v is not None else "")[: max(4, col_w - 1)].ljust(col_w) for v in vals))[:max_chars]

    lines = [
        (13.0, True, sname),
        (9.0, False, saddr),
        (11.0, True, f"{pack['title']} [{pack['code']}]"),
        (9.0, False, f"Examination: {pack['exam_name']}   |   Records: {pack['row_count']}"),
        (8.0, False, "=" * max_chars),
        (8.0, True, _fit(headers)),
        (8.0, False, "-" * max_chars),
    ]
    for r in pack["rows"]:
        lines.append((8.0, False, _fit(r)))
    if not pack["rows"]:
        lines.append((9.0, False, "No records found for this report."))
    lines.extend([
        (8.0, False, "=" * max_chars),
        (8.5, False, ""),
        (8.5, True, "Examination Coordinator Signature" + (" " * max(8, max_chars - 64)) + "Principal / Head of Institution"),
    ])
    pdf = dc.build_multipage_pdf(lines, portrait=portrait, footer_left=f"{pack['code']} | {sname}")
    return pdf, f"FGHS_Exam_{pack['code']}.pdf"


def export_bulk_report_cards_pdf(conn: sqlite3.Connection, exam_id: int, *, section_id: int | None = None) -> tuple[bytes, str]:
    tab = era.compute_tabulation_v2(conn, int(exam_id), section_id=section_id)
    ex = tab["exam"]
    sch = admin_modules.get_school_profile(conn)
    sname = sch.get("school_name", "FULESHWARI GIRLS' HS SCHOOL")
    saddr = sch.get("school_address", "SIVASAGAR, ASSAM")
    saved_rc = {r["enrolment_id"]: r for r in era.list_report_cards(conn, int(exam_id), section_id=section_id)}

    lines: list[tuple[float, bool, str]] = []
    for idx, t in enumerate(tab["tabulation"], start=1):
        rc_meta = saved_rc.get(t["enrolment_id"], {})
        lines.extend([
            (13.0, True, sname),
            (8.5, False, f"{saddr} | Progress Report Card"),
            (10.5, True, f"Exam: {ex['exam_name']} ({ex['session_name']})"),
            (9.0, False, f"Student: {t['full_name']} | UID: {t['student_uid']} | Roll: {t['roll_no']} | {t['section_label']}"),
            (8.5, False, "-" * 92),
            (8.5, True, f"{'Subject':<28} {'Theory':>7} {'Prac':>6} {'Int':>6} {'Grace':>6} {'Total':>7} {'Max':>6} {'Grade':>6} {'Res'}"),
            (8.5, False, "-" * 92),
        ])
        for sc in t["subjects"]:
            lines.append((
                8.5, False,
                f"{sc['subject_name'][:27]:<28} {sc.get('theory_marks', 0):>7.1f} {sc.get('practical_marks', 0):>6.1f} {sc.get('internal_marks', 0):>6.1f} "
                f"{sc.get('grace_marks', 0):>6.1f} {sc['total_marks']:>7.1f} {sc['max_total']:>6.0f} {sc['grade']:>6} {'PASS' if sc['passed'] else sc['status']}",
            ))
        lines.extend([
            (8.5, False, "-" * 92),
            (9.5, True, f"Aggregate: {t['grand_total']} / {t['grand_max']}   |   {t['percentage']}%   |   Grade: {t['overall_grade']}   |   Rank: {t['rank'] or '-'}   |   Result: {t['overall_result']}"),
            (8.5, False, f"Teacher Remarks: {rc_meta.get('teacher_remarks') or '-'}   |   Principal Remarks: {rc_meta.get('principal_remarks') or '-'}"),
            (8.5, True, "Class Teacher Signature                              Principal / Head of Institution"),
            (8.5, False, "=" * 92),
            (8.5, False, " "),
        ])
    if not lines:
        lines.append((10.0, False, "No students or marks available for report cards."))
    pdf = dc.build_multipage_pdf(lines, portrait=True, footer_left=f"Report Cards - {ex['exam_name']}")
    return pdf, f"FGHS_ReportCards_Exam_{exam_id}.pdf"
