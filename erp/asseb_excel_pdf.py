"""Pure-Python Excel (.xlsx/.csv) Templates, Batch Parsers & Letterhead PDFs for ASSEB Class XI Results."""

import base64
import csv
import io
import json
import sqlite3
import xml.etree.ElementTree as ET
import zipfile
from xml.sax.saxutils import escape

import admin_modules
from xlsx_writer import Workbook
from . import admin_ops as ops
from . import asseb_results as res
from . import documents_core as dc

SPECIAL_CODES = {
    "AB": "ABSENT", "ABSENT": "ABSENT",
    "EX": "EXEMPT", "EXEMPT": "EXEMPT", "EXEMPTED": "EXEMPT",
    "WH": "WITHHELD", "WITHHELD": "WITHHELD",
    "INC": "INCOMPLETE", "INCOMPLETE": "INCOMPLETE",
    "NA": "NA", "N/A": "NA",
}


def _col_letter(idx_1based: int) -> str:
    out = ""
    n = idx_1based
    while n > 0:
        n, r = divmod(n - 1, 26)
        out = chr(65 + r) + out
    return out


def _col_index(cell_ref: str) -> int:
    col = "".join(ch for ch in cell_ref if ch.isalpha()).upper()
    idx = 0
    for ch in col:
        idx = idx * 26 + (ord(ch) - 64)
    return idx


def _parse_xlsx_or_csv_rows(content_bytes: bytes, filename: str) -> list[list[str]]:
    ext = (filename or "").rsplit(".", 1)[-1].lower()
    if ext == "csv" or (not content_bytes.startswith(b"PK")):
        text = content_bytes.decode("utf-8-sig", errors="replace")
        return [list(r) for r in csv.reader(io.StringIO(text))]

    with zipfile.ZipFile(io.BytesIO(content_bytes)) as zf:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in root.findall("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}si"):
                txt = "".join(t.text or "" for t in si.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t"))
                shared.append(txt)

        sheet_name = next((n for n in ("xl/worksheets/sheet1.xml",) if n in zf.namelist()), None)
        if not sheet_name:
            sheet_name = sorted(n for n in zf.namelist() if n.startswith("xl/worksheets/sheet") and n.endswith(".xml"))[0]
        sroot = ET.fromstring(zf.read(sheet_name))
        ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
        rows_out: list[list[str]] = []
        for row_el in sroot.findall(f".//{ns}sheetData/{ns}row"):
            row_vals: list[str] = []
            for c_el in row_el.findall(f"{ns}c"):
                ref = c_el.get("r") or ""
                cidx = _col_index(ref) if ref else (len(row_vals) + 1)
                while len(row_vals) < cidx - 1:
                    row_vals.append("")
                ctype = c_el.get("t") or ""
                val = ""
                if ctype == "inlineStr":
                    val = "".join(t.text or "" for t in c_el.iter(f"{ns}t"))
                elif ctype == "s":
                    v_el = c_el.find(f"{ns}v")
                    if v_el is not None and v_el.text is not None:
                        sidx = int(v_el.text)
                        val = shared[sidx] if 0 <= sidx < len(shared) else ""
                else:
                    v_el = c_el.find(f"{ns}v")
                    if v_el is not None and v_el.text is not None:
                        val = v_el.text
                row_vals.append(str(val).strip())
            rows_out.append(row_vals)
        return rows_out


# ---------------------------------------------------------------------------
# Student Import Template & Batch Importer
# ---------------------------------------------------------------------------

def build_student_import_template_xlsx(conn: sqlite3.Connection, *, session_id=None, class_code: str = "XI-ARTS") -> tuple[bytes, str]:
    ov = res.get_asseb_overview(conn, session_id=session_id, class_code=class_code)
    cls = ov["active_class"] or {"class_code": class_code, "class_label": class_code, "sections": ["A"]}
    wb = Workbook()
    st_h = wb.style(bold=True, color="FFFFFF", fill="1E3A8A", border=True, h="center")
    st_c = wb.style(border=True)
    ws = wb.add_sheet("Student Import")
    headers = ["Admission No.", "Registration No.", "Roll No.", "Student Name", "Section", "Elective Subject", "DOB (YYYY-MM-DD)", "Gender", "Guardian Name", "Contact Phone", "Status"]
    for ci, h in enumerate(headers, start=1):
        ws.set(1, ci, h, st_h)
        ws.widths[ci] = 18

    sec = (cls.get("sections") or ["A"])[0]
    samples = [
        ["ADM-2026-1101", "REG-XI-2026-01", 1, "Ananya Kalita", sec, "Political Science", "2010-03-14", "Female", "Pradip Kalita", "9864011122", "ACTIVE"],
        ["ADM-2026-1102", "REG-XI-2026-02", 2, "Pritirekha Borah", sec, "Economics", "2010-06-21", "Female", "Dipak Borah", "9864011123", "ACTIVE"],
    ]
    for ri, r in enumerate(samples, start=2):
        for ci, v in enumerate(r, start=1):
            ws.set(ri, ci, v, st_c)

    ws2 = wb.add_sheet("Instructions")
    ws2.set(1, 1, f"ASSEB Student Import Template — {cls.get('class_label', class_code)}", st_h)
    ws2.set(2, 1, "Required columns: Roll No., Student Name, Section. Optional: Admission No., Registration No., Elective Subject, DOB, Gender, Guardian, Phone, Status.")
    ws2.widths[1] = 86
    return wb.to_bytes(), f"ASSEB_{class_code}_Student_Template.xlsx"


def parse_and_import_students(conn: sqlite3.Connection, body: dict, user: dict, *, ip: str = "") -> dict:
    res.ensure_hs_results_schema(conn)
    b = body or {}
    sid = ops._active_session_id(conn, b.get("session_id"))
    cc = str(b.get("class_code") or "XI-ARTS").strip().upper()
    mode = str(b.get("mode") or "MERGE").strip().upper()
    fname = str(b.get("filename") or "students.xlsx")
    raw_b64 = str(b.get("content_base64") or "")
    if "," in raw_b64:
        raw_b64 = raw_b64.split(",", 1)[1]
    content = base64.b64decode(raw_b64)
    rows = _parse_xlsx_or_csv_rows(content, fname)
    if len(rows) < 2:
        raise ValueError("Uploaded file contains no student data rows.")

    hdr = [str(c or "").strip().lower() for c in rows[0]]
    def _idx(*kws):
        for i, h in enumerate(hdr):
            if any(k in h for k in kws):
                return i
        return -1

    i_adm = _idx("admission")
    i_reg = _idx("registration")
    i_roll = _idx("roll")
    i_name = _idx("student name", "name")
    i_sec = _idx("section")
    i_elec = _idx("elective")
    i_dob = _idx("dob", "birth")
    i_gen = _idx("gender")
    i_grd = _idx("guardian")
    i_ph = _idx("phone", "contact", "mobile")
    i_st = _idx("status")

    if i_roll < 0 or i_name < 0:
        raise ValueError("Required columns 'Roll No.' and 'Student Name' not found in header.")

    if mode == "REPLACE_ALL":
        conn.execute("DELETE FROM erp_asseb_students WHERE session_id=? AND class_code=?", (sid, cc))

    imported = 0
    errors = []
    for rno, r in enumerate(rows[1:], start=2):
        if not any(str(x).strip() for x in r):
            continue
        def _val(ix):
            return str(r[ix]).strip() if (0 <= ix < len(r)) else ""
        nm = _val(i_name)
        if not nm:
            errors.append(f"Row {rno}: Missing Student Name.")
            continue
        try:
            roll = int(float(_val(i_roll)))
        except Exception:
            errors.append(f"Row {rno}: Invalid Roll No. '{_val(i_roll)}'.")
            continue
        sec = (_val(i_sec) or "A").upper()
        try:
            res.save_asseb_student(conn, {
                "session_id": sid,
                "class_code": cc,
                "section_code": sec,
                "roll_no": roll,
                "admission_no": _val(i_adm),
                "registration_no": _val(i_reg),
                "student_name": nm,
                "elective_subject": _val(i_elec),
                "dob": _val(i_dob),
                "gender": _val(i_gen) or "Female",
                "guardian_name": _val(i_grd),
                "contact_phone": _val(i_ph),
                "status": (_val(i_st) or "ACTIVE").upper(),
            }, user, ip=ip)
            imported += 1
        except Exception as exc:
            errors.append(f"Row {rno}: {exc}")

    return {"imported": imported, "errors": errors[:20], "error_count": len(errors)}


# ---------------------------------------------------------------------------
# Dynamic Exam Marks Template (.xlsx with Formulas) & Batch Marks Parser
# ---------------------------------------------------------------------------

def build_marks_template_xlsx(conn: sqlite3.Connection, *, session_id=None, class_code: str = "XI-ARTS", exam_code: str = "annual", section_code: str = "A") -> tuple[bytes, str]:
    ov = res.get_asseb_overview(conn, session_id=session_id, class_code=class_code)
    cls = ov["active_class"]
    subjects = cls["subjects"]
    ec = str(exam_code or "annual").strip().lower()
    sec = str(section_code or "A").strip().upper()
    students = [s for s in ov["students"] if s["section_code"].upper() == sec or sec == "ALL"]

    wb = Workbook()
    st_h = wb.style(bold=True, color="FFFFFF", fill="1E3A8A", border=True, h="center")
    st_h2 = wb.style(bold=True, color="0F172A", fill="DBEAFE", border=True, h="center")
    st_c = wb.style(border=True)
    ws = wb.add_sheet("Marks Entry")

    if ec in ("ut1", "ut2"):
        headers = ["Student ID", "Roll No.", "Student Name", "Section", *[f"{s['name']} ({s.get('utMax', 50)})" for s in subjects]]
        for ci, h in enumerate(headers, start=1):
            ws.set(1, ci, h, st_h)
            ws.widths[ci] = 16 if ci > 4 else 18
        for ri, st in enumerate(students, start=2):
            ws.set(ri, 1, st["id"], st_c)
            ws.set(ri, 2, st["roll_no"], st_c)
            ws.set(ri, 3, st["student_name"], st_c)
            ws.set(ri, 4, st["section_code"], st_c)
            for si, sub in enumerate(subjects, start=5):
                cur_val = (st["marks"].get(ec) or {}).get(sub["key"])
                att = (st["exam_status"].get(ec) or {}).get(sub["key"], "PRESENT")
                ws.set(ri, si, att[:2] if att in ("ABSENT", "EXEMPT", "WITHHELD") else (cur_val if cur_val is not None else ""), st_c)
    else:
        # 2-row grouped headers: MCQ | Desc | Practical/IA | Total
        ws.set(1, 1, "Student ID", st_h)
        ws.set(1, 2, "Roll No.", st_h)
        ws.set(1, 3, "Student Name", st_h)
        ws.set(1, 4, "Section", st_h)
        ws.set(2, 1, "", st_h2); ws.set(2, 2, "", st_h2); ws.set(2, 3, "", st_h2); ws.set(2, 4, "", st_h2)
        col = 5
        for sub in subjects:
            ws.set(1, col, sub["name"], st_h)
            ws.set(2, col, f"MCQ ({sub.get('mcqMax', 0)})", st_h2)
            ws.set(2, col + 1, f"Desc ({sub.get('descMax', 0)})", st_h2)
            ws.set(2, col + 2, f"{sub.get('iaLabel', 'IA/Prac')} ({sub.get('iaMax', 0)})", st_h2)
            ws.set(2, col + 3, "Total", st_h2)
            for k in range(4):
                ws.widths[col + k] = 12
            col += 4
        ws.set(1, col, "Grand Total", st_h)
        ws.set(2, col, "", st_h2)
        for ri, st in enumerate(students, start=3):
            ws.set(ri, 1, st["id"], st_c)
            ws.set(ri, 2, st["roll_no"], st_c)
            ws.set(ri, 3, st["student_name"], st_c)
            ws.set(ri, 4, st["section_code"], st_c)
            c = 5
            tot_cols = []
            for sub in subjects:
                m = (st["marks"].get(ec) or {}).get(sub["key"]) or {}
                ws.set(ri, c, m.get("mcq", ""), st_c)
                ws.set(ri, c + 1, m.get("desc", ""), st_c)
                ws.set(ri, c + 2, m.get("ia", ""), st_c)
                t_val = round(float(m.get("mcq") or 0) + float(m.get("desc") or 0) + float(m.get("ia") or 0), 2) if m else 0
                ws.set(ri, c + 3, t_val, st_c)
                tot_cols.append(_col_letter(c + 3) + str(ri))
                c += 4
            gtot = round(sum(float(((st["marks"].get(ec) or {}).get(s["key"]) or {}).get("mcq") or 0) + float(((st["marks"].get(ec) or {}).get(s["key"]) or {}).get("desc") or 0) + float(((st["marks"].get(ec) or {}).get(s["key"]) or {}).get("ia") or 0) for s in subjects), 2)
            ws.set(ri, c, gtot, st_c)

    ws_meta = wb.add_sheet("Subject Settings")
    ws_meta.set(1, 1, "Subject Key", st_h)
    ws_meta.set(1, 2, "Subject Name", st_h)
    ws_meta.set(1, 3, "Theory Max", st_h)
    ws_meta.set(1, 4, "Practical/IA Max", st_h)
    for ri, s in enumerate(subjects, start=2):
        ws_meta.set(ri, 1, s["key"], st_c)
        ws_meta.set(ri, 2, s["name"], st_c)
        ws_meta.set(ri, 3, s.get("theoryMax", 80), st_c)
        ws_meta.set(ri, 4, s.get("iaMax", 20), st_c)

    return wb.to_bytes(), f"ASSEB_{class_code}_{ec.upper()}_{sec}_Marks_Template.xlsx"


def parse_and_import_marks(conn: sqlite3.Connection, body: dict, user: dict, *, ip: str = "") -> dict:
    res.ensure_hs_results_schema(conn)
    b = body or {}
    sid = ops._active_session_id(conn, b.get("session_id"))
    cc = str(b.get("class_code") or "XI-ARTS").strip().upper()
    ec = str(b.get("exam_code") or "annual").strip().lower()
    ov = res.get_asseb_overview(conn, session_id=sid, class_code=cc)
    subjects = ov["active_class"]["subjects"]
    by_roll = {(s["section_code"].upper(), int(s["roll_no"])): s for s in ov["students"]}
    by_id = {int(s["id"]): s for s in ov["students"]}

    raw_b64 = str(b.get("content_base64") or "")
    if "," in raw_b64:
        raw_b64 = raw_b64.split(",", 1)[1]
    rows = _parse_xlsx_or_csv_rows(base64.b64decode(raw_b64), str(b.get("filename") or "marks.xlsx"))
    if len(rows) < 2:
        raise ValueError("Marks workbook contains no rows.")

    entries = []
    start_row = 2 if ec not in ("ut1", "ut2") else 1
    for r in rows[start_row:]:
        if not any(str(x).strip() for x in r):
            continue
        stu = None
        if r[0].isdigit() and int(r[0]) in by_id:
            stu = by_id[int(r[0])]
        else:
            try:
                sec_val = str(r[3] or "A").strip().upper() if len(r) > 3 else "A"
                roll_val = int(float(r[1])) if len(r) > 1 and r[1] else int(float(r[0]))
                stu = by_roll.get((sec_val, roll_val)) or by_roll.get(("A", roll_val))
            except Exception:
                stu = None
        if not stu:
            continue

        if ec in ("ut1", "ut2"):
            for idx, sub in enumerate(subjects):
                c = 4 + idx
                if c >= len(r) or str(r[c]).strip() == "":
                    continue
                raw = str(r[c]).strip().upper()
                if raw in SPECIAL_CODES:
                    entries.append({"student_id": stu["id"], "subject_key": sub["key"], "att_status": SPECIAL_CODES[raw], "ut_mark": 0})
                else:
                    entries.append({"student_id": stu["id"], "subject_key": sub["key"], "att_status": "PRESENT", "ut_mark": float(raw)})
        else:
            c = 4
            for sub in subjects:
                if c + 2 >= len(r):
                    break
                raw_mcq = str(r[c]).strip()
                raw_desc = str(r[c + 1]).strip()
                raw_ia = str(r[c + 2]).strip()
                c += 4
                if raw_mcq == "" and raw_desc == "" and raw_ia == "":
                    continue
                up_first = (raw_mcq or raw_desc or raw_ia).upper()
                if up_first in SPECIAL_CODES:
                    entries.append({"student_id": stu["id"], "subject_key": sub["key"], "att_status": SPECIAL_CODES[up_first], "mcq_mark": 0, "desc_mark": 0, "ia_mark": 0})
                else:
                    entries.append({
                        "student_id": stu["id"], "subject_key": sub["key"], "att_status": "PRESENT",
                        "mcq_mark": float(raw_mcq or 0), "desc_mark": float(raw_desc or 0), "ia_mark": float(raw_ia or 0),
                    })

    if not entries:
        raise ValueError("No valid mark cells found matching active students in uploaded file.")
    return res.save_asseb_marks_batch(conn, {"session_id": sid, "class_code": cc, "exam_code": ec, "entries": entries, "reason": f"Excel/CSV Import ({b.get('filename', 'file')})"}, user, ip=ip)


# ---------------------------------------------------------------------------
# Multi-Sheet ASSEB Promotion Workbook (.xlsx) & Official PDFs
# ---------------------------------------------------------------------------

def export_master_asseb_workbook(conn: sqlite3.Connection, *, session_id=None, class_code: str = "XI-ARTS") -> tuple[bytes, str]:
    ov = res.get_asseb_overview(conn, session_id=session_id, class_code=class_code)
    cls = ov["active_class"]
    subjects = cls["subjects"]
    w = cls["weightage"]
    students = ov["students"]
    sch = admin_modules.get_school_profile(conn)

    wb = Workbook()
    st_t = wb.style(bold=True, color="1E3A8A")
    st_h = wb.style(bold=True, color="FFFFFF", fill="1E3A8A", border=True, h="center")
    st_c = wb.style(border=True)

    ws0 = wb.add_sheet("Read Me")
    ws0.set(1, 1, f"{sch.get('school_name', 'Fuleswari Girls HS School')} — ASSEB Promotion Workbook", st_t)
    ws0.set(2, 1, f"Class / Stream: {cls['class_label']} ({class_code})")
    ws0.set(3, 1, f"Weightage: UT Avg {w.get('ut', 20)}% + Half-Yearly {w.get('hy', 30)}% + Annual {w.get('annual', 50)}% | Min Pass: {w.get('pass_pct', 30)}%")
    ws0.widths[1] = 72

    ws1 = wb.add_sheet("Student Master")
    for ci, h in enumerate(["Admission No", "Registration No", "Roll No", "Student Name", "Section", "Elective", "Status"], start=1):
        ws1.set(1, ci, h, st_h)
        ws1.widths[ci] = 18
    for ri, s in enumerate(students, start=2):
        for ci, v in enumerate([s["admission_no"], s["registration_no"], s["roll_no"], s["student_name"], s["section_code"], s["elective_subject"], s["status"]], start=1):
            ws1.set(ri, ci, v, st_c)

    for ec, title in (("ut1", "Unit Test I"), ("ut2", "Unit Test II")):
        ws = wb.add_sheet(title)
        hdrs = ["Roll No", "Student Name", "Section", *[s["name"] for s in subjects], "Total", "Max", "%"]
        for ci, h in enumerate(hdrs, start=1):
            ws.set(1, ci, h, st_h)
        for ri, st in enumerate(students, start=2):
            ev = st["evaluation"][ec]
            vals = [st["roll_no"], st["student_name"], st["section_code"], *[(st["marks"].get(ec) or {}).get(s["key"], 0) for s in subjects], ev["total"], ev["maxTotal"], ev["pct"]]
            for ci, v in enumerate(vals, start=1):
                ws.set(ri, ci, v, st_c)

    for ec, title in (("hy", "Half-Yearly"), ("annual", "Annual")):
        ws = wb.add_sheet(title)
        hdrs = ["Roll No", "Student Name", "Section"]
        for s in subjects:
            hdrs.extend([f"{s['name']} Theory", f"{s['name']} Prac/IA", f"{s['name']} Total"])
        hdrs.extend(["Grand Total", "Max", "%", "Pass Status"])
        for ci, h in enumerate(hdrs, start=1):
            ws.set(1, ci, h, st_h)
        for ri, st in enumerate(students, start=2):
            ev = st["evaluation"][ec]
            vals = [st["roll_no"], st["student_name"], st["section_code"]]
            for s in subjects:
                sr = ev["subjects"].get(s["key"], {})
                vals.extend([sr.get("theoryTotal", 0), sr.get("ia", 0), sr.get("total", 0)])
            vals.extend([ev["grandTotal"], ev["maxTotal"], ev["pct"], "PASS" if ev["allPassed"] else "FAIL"])
            for ci, v in enumerate(vals, start=1):
                ws.set(ri, ci, v, st_c)

    ws_p = wb.add_sheet("Promotion Calculation")
    p_hdr = ["Roll No", "Student Name", "Section", "UT1 %", "UT2 %", "UT Avg %", "HY %", "Annual %", "Weighted Final %", "Grade", "Division", "Result Status", "Remarks"]
    for ci, h in enumerate(p_hdr, start=1):
        ws_p.set(1, ci, h, st_h)
        ws_p.widths[ci] = 15
    for ri, st in enumerate(students, start=2):
        ev = st["evaluation"]
        rem = "All Subjects Passed" if ev["annual"]["allPassed"] else "; ".join(ev["annual"]["failedSubjects"])
        vals = [st["roll_no"], st["student_name"], st["section_code"], ev["ut1"]["pct"], ev["ut2"]["pct"], ev["utAvgPct"], ev["hy"]["pct"], ev["annual"]["pct"], ev["finalPct"], ev["grade"], ev["division"], ev["status"], rem]
        for ci, v in enumerate(vals, start=1):
            ws_p.set(ri, ci, v, st_c)

    return wb.to_bytes(), f"FGHS_ASSEB_{class_code}_Promotion_Workbook.xlsx"


def export_tabulation_pdf(conn: sqlite3.Connection, *, session_id=None, class_code: str = "XI-ARTS") -> tuple[bytes, str]:
    ov = res.get_asseb_overview(conn, session_id=session_id, class_code=class_code)
    cls = ov["active_class"]
    kp = ov["kpis"]
    sch = admin_modules.get_school_profile(conn)
    sname = sch.get("school_name", "Fuleswari Girls' HS School")
    saddr = sch.get("school_address", "Sivasagar, Assam")
    lines = [
        (13.0, True, sname),
        (9.0, False, saddr),
        (11.0, True, f"ASSEB TABULATION REGISTER (TR) - {cls['class_label']}"),
        (8.5, False, f"Total: {kp['total_students']}  |  Promoted: {kp['promoted']}  |  Compartment: {kp['compartment']}  |  Withheld: {kp['withheld']}  |  Pass Rate: {kp['pass_rate_pct']}%"),
        (8.0, False, "=" * 126),
        (8.0, True, f"{'Sec':<4} {'Roll':>4} {'Student Name':<26} {'UT1%':>6} {'UT2%':>6} {'HY%':>6} {'Ann%':>6} {'Final%':>7} {'Gr':>3} {'Status':<12} {'Subject Remarks'}"),
        (8.0, False, "-" * 126),
    ]
    for st in ov["students"]:
        ev = st["evaluation"]
        rem = "All Clear" if ev["annual"]["allPassed"] else "; ".join(ev["annual"]["failedSubjects"])
        lines.append((
            8.0, False,
            f"{st['section_code']:<4} {st['roll_no']:>4} {st['student_name'][:25]:<26} "
            f"{ev['ut1']['pct']:>6.1f} {ev['ut2']['pct']:>6.1f} {ev['hy']['pct']:>6.1f} {ev['annual']['pct']:>6.1f} "
            f"{ev['finalPct']:>7.2f} {ev['grade']:>3} {ev['status']:<12} {rem[:34]}",
        ))
    if not ov["students"]:
        lines.append((9.0, False, "No students enrolled in this class/stream yet."))
    lines.extend([
        (8.0, False, "=" * 126),
        (8.5, False, ""),
        (8.5, True, "Tabulator Signature                    Examination Controller                    Principal / Head of Institution"),
    ])
    pdf = dc.build_multipage_pdf(lines, portrait=False, footer_left=f"ASSEB Tabulation {class_code} | {sname}")
    return pdf, f"FGHS_ASSEB_{class_code}_Tabulation_Register.pdf"


def export_marksheet_pdf(conn: sqlite3.Connection, student_id: int) -> tuple[bytes, str]:
    res.ensure_hs_results_schema(conn)
    st_row = conn.execute("SELECT * FROM erp_asseb_students WHERE id=?", (int(student_id),)).fetchone()
    if not st_row:
        raise LookupError("Student record not found.")
    ov = res.get_asseb_overview(conn, session_id=st_row["session_id"], class_code=st_row["class_code"])
    st = next((x for x in ov["students"] if int(x["id"]) == int(student_id)), None)
    if not st:
        raise LookupError("Evaluated student record not found.")
    cls = ov["active_class"]
    subjects = cls["subjects"]
    ev = st["evaluation"]
    sch = admin_modules.get_school_profile(conn)
    sname = sch.get("school_name", "Fuleswari Girls' HS School")
    saddr = sch.get("school_address", "Sivasagar, Assam")

    lines = [
        (13.5, True, sname),
        (9.0, False, saddr),
        (11.5, True, f"ACADEMIC PROGRESS REPORT & MARKSHEET ({cls['class_label']})"),
        (8.5, False, "=" * 92),
        (9.5, True, f"Student Name : {st['student_name']}        Roll No: {st['roll_no']} (Sec {st['section_code']})"),
        (9.0, False, f"Admission No : {st['admission_no'] or '-'}   Reg No: {st['registration_no'] or '-'}   Elective: {st['elective_subject'] or '-'}"),
        (8.5, False, "-" * 92),
        (8.5, True, f"{'Subject':<28} {'UT1':>5} {'UT2':>5} {'HY(Th+Pr=Tot)':>15} {'Ann(Th+Pr=Tot)':>16} {'Gr':>4} {'Pass'}"),
        (8.5, False, "-" * 92),
    ]
    for sub in subjects:
        k = sub["key"]
        u1 = (st["marks"].get("ut1") or {}).get(k, 0)
        u2 = (st["marks"].get("ut2") or {}).get(k, 0)
        hy_s = ev["hy"]["subjects"].get(k, {})
        an_s = ev["annual"]["subjects"].get(k, {})
        hy_str = f"{hy_s.get('theoryTotal', 0):.0f}+{hy_s.get('ia', 0):.0f}={hy_s.get('total', 0):.0f}"
        an_str = f"{an_s.get('theoryTotal', 0):.0f}+{an_s.get('ia', 0):.0f}={an_s.get('total', 0):.0f}"
        lines.append((
            8.5, False,
            f"{sub['name'][:27]:<28} {float(u1):>5.1f} {float(u2):>5.1f} {hy_str:>15} {an_str:>16} {an_s.get('grade', '-'):>4} {'PASS' if an_s.get('passed') else 'FAIL'}",
        ))
    lines.extend([
        (8.5, False, "-" * 92),
        (9.5, True, f"UT Avg: {ev['utAvgPct']}% ({ev['utWeighted']}) | HY: {ev['hy']['pct']}% ({ev['hyWeighted']}) | Annual: {ev['annual']['pct']}% ({ev['annWeighted']})"),
        (10.5, True, f"AGGREGATE WEIGHTED RESULT: {ev['finalPct']}%   |   GRADE: {ev['grade']}   |   STATUS: {ev['status']}"),
        (8.5, False, "=" * 92),
        (8.5, False, ""),
        (8.5, True, "Class Teacher Signature                              Principal / Head of Institution Signature"),
    ])
    pdf = dc.build_multipage_pdf(lines, portrait=True, footer_left=f"SERC Marksheet - {st['student_name']}")
    return pdf, f"Marksheet_{st['class_code']}_Roll_{st['roll_no']}.pdf"
