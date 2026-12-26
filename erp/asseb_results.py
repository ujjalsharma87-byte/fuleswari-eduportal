"""ASSEB Result Preparation Engine (Class XI Arts/Science/Commerce & Class IX-X Integrated).

Integrated natively from VidyaLedger ASSEB into Fuleswari EduPortal's Examination module.
"""

import datetime
import json
import os
import sqlite3

from . import academics as acad
from . import admin_ops as ops
from . import foundation as ef

SPECIAL_STATUSES = {"PRESENT", "ABSENT", "EXEMPT", "WITHHELD", "INCOMPLETE", "NA"}

DEFAULT_WEIGHTAGE = {"ut": 20, "hy": 30, "annual": 50, "pass_pct": 30}

CHECKLIST_20 = [
    "Student names and roll numbers imported/verified from official records.",
    "Class, stream and section verified.",
    "No duplicate roll numbers or admission numbers.",
    "Subject maximum marks checked (Theory / Practical / IA).",
    "Theory / OMR marks verified.",
    "Practical / Internal Assessment (IA) marks verified.",
    "Subject component pass criteria applied accurately.",
    "Subject totals verified.",
    "Grand totals checked across all enrolled subjects.",
    "Percentage calculation checked.",
    "Unit Test I and Unit Test II marks verified.",
    "Half-Yearly marks verified.",
    "Annual Examination marks verified.",
    "Weighted / Aggregate promotion result calculated properly.",
    "Absent / Exempt / Withheld flags identified cleanly.",
    "Result sheet checked by subject teachers.",
    "Verified by Examination Committee.",
    "Approved by Principal (Head of Institution).",
    "Tabulation Register (TR) and Marksheets archived.",
    "Final records verified before publishing.",
]

# Stream-aligned ASSEB Class XI subject templates + Secondary Class IX template
DEFAULT_CLASS_CONFIGS = [
    {
        "class_code": "XI-ARTS",
        "class_label": "Class XI — Arts Stream",
        "stream_name": "Arts",
        "class_level": 11,
        "sections": ["A", "B"],
        "weightage": {"ut": 20, "hy": 30, "annual": 50, "pass_pct": 30},
        "subjects": [
            {"key": "eng", "name": "English", "type": "core", "utMax": 50, "theoryMax": 80, "mcqMax": 40, "descMax": 40, "iaMax": 20, "theoryPass": 24, "iaPass": 6, "mcqPass": 0, "descPass": 0, "totalPassPct": 30},
            {"key": "mil", "name": "Assamese / Alt. English (MIL)", "type": "mil", "utMax": 50, "theoryMax": 80, "mcqMax": 40, "descMax": 40, "iaMax": 20, "theoryPass": 24, "iaPass": 6, "mcqPass": 0, "descPass": 0, "totalPassPct": 30},
            {"key": "polsc", "name": "Political Science", "type": "elective", "utMax": 50, "theoryMax": 80, "mcqMax": 40, "descMax": 40, "iaMax": 20, "theoryPass": 24, "iaPass": 6, "mcqPass": 0, "descPass": 0, "totalPassPct": 30},
            {"key": "edu", "name": "Education", "type": "elective", "utMax": 50, "theoryMax": 80, "mcqMax": 40, "descMax": 40, "iaMax": 20, "theoryPass": 24, "iaPass": 6, "mcqPass": 0, "descPass": 0, "totalPassPct": 30},
            {"key": "econ", "name": "Economics", "type": "elective", "utMax": 50, "theoryMax": 80, "mcqMax": 40, "descMax": 40, "iaMax": 20, "theoryPass": 24, "iaPass": 6, "mcqPass": 0, "descPass": 0, "totalPassPct": 30},
            {"key": "hist", "name": "History / Optional Elective", "type": "elective", "utMax": 50, "theoryMax": 80, "mcqMax": 40, "descMax": 40, "iaMax": 20, "theoryPass": 24, "iaPass": 6, "mcqPass": 0, "descPass": 0, "totalPassPct": 30},
        ],
    },
    {
        "class_code": "XI-SCI",
        "class_label": "Class XI — Science Stream",
        "stream_name": "Science",
        "class_level": 11,
        "sections": ["A"],
        "weightage": {"ut": 20, "hy": 30, "annual": 50, "pass_pct": 30},
        "subjects": [
            {"key": "eng", "name": "English", "type": "core", "utMax": 50, "theoryMax": 80, "mcqMax": 40, "descMax": 40, "iaMax": 20, "theoryPass": 24, "iaPass": 6, "mcqPass": 0, "descPass": 0, "totalPassPct": 30},
            {"key": "mil", "name": "Assamese / Alt. English (MIL)", "type": "mil", "utMax": 50, "theoryMax": 80, "mcqMax": 40, "descMax": 40, "iaMax": 20, "theoryPass": 24, "iaPass": 6, "mcqPass": 0, "descPass": 0, "totalPassPct": 30},
            {"key": "phys", "name": "Physics", "type": "core", "utMax": 50, "theoryMax": 70, "mcqMax": 35, "descMax": 35, "iaMax": 30, "iaLabel": "Practical", "theoryPass": 21, "iaPass": 9, "mcqPass": 0, "descPass": 0, "totalPassPct": 30},
            {"key": "chem", "name": "Chemistry", "type": "core", "utMax": 50, "theoryMax": 70, "mcqMax": 35, "descMax": 35, "iaMax": 30, "iaLabel": "Practical", "theoryPass": 21, "iaPass": 9, "mcqPass": 0, "descPass": 0, "totalPassPct": 30},
            {"key": "math", "name": "Mathematics", "type": "elective", "utMax": 50, "theoryMax": 80, "mcqMax": 40, "descMax": 40, "iaMax": 20, "theoryPass": 24, "iaPass": 6, "mcqPass": 0, "descPass": 0, "totalPassPct": 30},
            {"key": "bio", "name": "Biology / Computer Science", "type": "elective", "utMax": 50, "theoryMax": 70, "mcqMax": 35, "descMax": 35, "iaMax": 30, "iaLabel": "Practical", "theoryPass": 21, "iaPass": 9, "mcqPass": 0, "descPass": 0, "totalPassPct": 30},
        ],
    },
    {
        "class_code": "XI-COM",
        "class_label": "Class XI — Commerce Stream",
        "stream_name": "Commerce",
        "class_level": 11,
        "sections": ["A"],
        "weightage": {"ut": 20, "hy": 30, "annual": 50, "pass_pct": 30},
        "subjects": [
            {"key": "eng", "name": "English", "type": "core", "utMax": 50, "theoryMax": 80, "mcqMax": 40, "descMax": 40, "iaMax": 20, "theoryPass": 24, "iaPass": 6, "mcqPass": 0, "descPass": 0, "totalPassPct": 30},
            {"key": "mil", "name": "Assamese / Alt. English (MIL)", "type": "mil", "utMax": 50, "theoryMax": 80, "mcqMax": 40, "descMax": 40, "iaMax": 20, "theoryPass": 24, "iaPass": 6, "mcqPass": 0, "descPass": 0, "totalPassPct": 30},
            {"key": "acct", "name": "Accountancy", "type": "core", "utMax": 50, "theoryMax": 80, "mcqMax": 40, "descMax": 40, "iaMax": 20, "theoryPass": 24, "iaPass": 6, "mcqPass": 0, "descPass": 0, "totalPassPct": 30},
            {"key": "bst", "name": "Business Studies", "type": "core", "utMax": 50, "theoryMax": 80, "mcqMax": 40, "descMax": 40, "iaMax": 20, "theoryPass": 24, "iaPass": 6, "mcqPass": 0, "descPass": 0, "totalPassPct": 30},
            {"key": "fin", "name": "Finance / Banking", "type": "elective", "utMax": 50, "theoryMax": 80, "mcqMax": 40, "descMax": 40, "iaMax": 20, "theoryPass": 24, "iaPass": 6, "mcqPass": 0, "descPass": 0, "totalPassPct": 30},
            {"key": "econ", "name": "Economics / CMST", "type": "elective", "utMax": 50, "theoryMax": 80, "mcqMax": 40, "descMax": 40, "iaMax": 20, "theoryPass": 24, "iaPass": 6, "mcqPass": 0, "descPass": 0, "totalPassPct": 30},
        ],
    },
    {
        "class_code": "IX",
        "class_label": "Class IX (ASSEB Div-I)",
        "stream_name": "General",
        "class_level": 9,
        "sections": ["A", "B", "C"],
        "weightage": {"ut": 20, "hy": 30, "annual": 50, "pass_pct": 30},
        "subjects": [
            {"key": "eng", "name": "English", "type": "core", "utMax": 50, "theoryMax": 90, "mcqMax": 45, "descMax": 45, "iaMax": 10, "theoryPass": 27, "iaPass": 3, "mcqPass": 13.5, "descPass": 13.5, "totalPassPct": 30},
            {"key": "math", "name": "General Mathematics", "type": "core", "utMax": 50, "theoryMax": 90, "mcqMax": 45, "descMax": 45, "iaMax": 10, "theoryPass": 27, "iaPass": 3, "mcqPass": 13.5, "descPass": 13.5, "totalPassPct": 30},
            {"key": "sci", "name": "General Science", "type": "core", "utMax": 50, "theoryMax": 90, "mcqMax": 45, "descMax": 45, "iaMax": 10, "theoryPass": 27, "iaPass": 3, "mcqPass": 13.5, "descPass": 13.5, "totalPassPct": 30},
            {"key": "ssci", "name": "Social Science", "type": "core", "utMax": 50, "theoryMax": 90, "mcqMax": 45, "descMax": 45, "iaMax": 10, "theoryPass": 27, "iaPass": 3, "mcqPass": 13.5, "descPass": 13.5, "totalPassPct": 30},
            {"key": "asm", "name": "Assamese (MIL)", "type": "mil", "utMax": 50, "theoryMax": 100, "mcqMax": 50, "descMax": 50, "iaMax": 0, "theoryPass": 30, "iaPass": 0, "mcqPass": 15, "descPass": 15, "totalPassPct": 30},
            {"key": "elec", "name": "Elective Subject", "type": "elective", "utMax": 50, "theoryMax": 90, "mcqMax": 45, "descMax": 45, "iaMax": 10, "theoryPass": 27, "iaPass": 3, "mcqPass": 13.5, "descPass": 13.5, "totalPassPct": 30},
        ],
    },
]

DEFAULT_HS_ELECTIVES = [
    ("Political Science", "POLSC", "Arts"),
    ("Education", "EDU", "Arts"),
    ("Economics", "ECON", "Arts"),
    ("History", "HIST", "Arts"),
    ("Sociology", "SOC", "Arts"),
    ("Logic & Philosophy", "PHIL", "Arts"),
    ("Geography", "GEO", "Arts"),
    ("Advance Assamese", "ADV-ASM", "Arts"),
    ("Physics", "PHYS", "Science"),
    ("Chemistry", "CHEM", "Science"),
    ("Mathematics", "MATH", "Science"),
    ("Biology", "BIO", "Science"),
    ("Computer Science", "CS", "Science"),
    ("Accountancy", "ACCT", "Commerce"),
    ("Business Studies", "BST", "Commerce"),
    ("Finance", "FIN", "Commerce"),
]


def _now_ts() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def _round2(n) -> float:
    return round(float(n or 0), 2)


def ensure_hs_results_schema(conn: sqlite3.Connection) -> None:
    """Apply idempotent migration 030_asseb_results inside school DB without disturbing existing tables."""
    acad.ensure_academics_schema(conn)
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS erp_asseb_classes (
            id INTEGER PRIMARY KEY,
            session_id INTEGER NOT NULL REFERENCES academic_sessions(id) ON DELETE CASCADE,
            class_code TEXT NOT NULL,
            class_label TEXT NOT NULL,
            stream_name TEXT DEFAULT 'Arts',
            class_level INTEGER NOT NULL DEFAULT 11,
            sections_json TEXT NOT NULL DEFAULT '["A"]',
            subjects_json TEXT NOT NULL DEFAULT '[]',
            weightage_json TEXT NOT NULL DEFAULT '{"ut":20,"hy":30,"annual":50,"pass_pct":30}',
            is_active INTEGER NOT NULL DEFAULT 1,
            updated_by TEXT DEFAULT '',
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(session_id, class_code)
        );

        CREATE TABLE IF NOT EXISTS erp_asseb_electives (
            id INTEGER PRIMARY KEY,
            elective_name TEXT NOT NULL UNIQUE,
            elective_code TEXT DEFAULT '',
            stream_name TEXT DEFAULT 'All',
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS erp_asseb_students (
            id INTEGER PRIMARY KEY,
            session_id INTEGER NOT NULL REFERENCES academic_sessions(id) ON DELETE CASCADE,
            class_code TEXT NOT NULL,
            section_code TEXT NOT NULL DEFAULT 'A',
            roll_no INTEGER NOT NULL,
            admission_no TEXT DEFAULT '',
            registration_no TEXT DEFAULT '',
            student_name TEXT NOT NULL,
            dob TEXT DEFAULT '',
            gender TEXT DEFAULT 'Female',
            guardian_name TEXT DEFAULT '',
            contact_phone TEXT DEFAULT '',
            elective_subject TEXT DEFAULT '',
            subjects_map_json TEXT NOT NULL DEFAULT '{}',
            status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','WITHHELD','ABSENT','TRANSFERRED','WITHDRAWN')),
            source_ref TEXT DEFAULT '',
            created_by TEXT DEFAULT '',
            updated_by TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(session_id, class_code, section_code, roll_no)
        );

        CREATE TABLE IF NOT EXISTS erp_asseb_marks (
            id INTEGER PRIMARY KEY,
            student_id INTEGER NOT NULL REFERENCES erp_asseb_students(id) ON DELETE CASCADE,
            session_id INTEGER NOT NULL REFERENCES academic_sessions(id) ON DELETE CASCADE,
            exam_code TEXT NOT NULL CHECK (exam_code IN ('ut1','hy','ut2','annual')),
            subject_key TEXT NOT NULL,
            ut_mark REAL NOT NULL DEFAULT 0,
            mcq_mark REAL NOT NULL DEFAULT 0,
            desc_mark REAL NOT NULL DEFAULT 0,
            ia_mark REAL NOT NULL DEFAULT 0,
            att_status TEXT NOT NULL DEFAULT 'PRESENT' CHECK (att_status IN ('PRESENT','ABSENT','EXEMPT','WITHHELD','INCOMPLETE','NA')),
            updated_by TEXT DEFAULT '',
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(student_id, exam_code, subject_key)
        );

        CREATE TABLE IF NOT EXISTS erp_asseb_marks_audit (
            id INTEGER PRIMARY KEY,
            student_id INTEGER NOT NULL REFERENCES erp_asseb_students(id) ON DELETE CASCADE,
            session_id INTEGER NOT NULL REFERENCES academic_sessions(id) ON DELETE CASCADE,
            exam_code TEXT NOT NULL,
            subject_key TEXT NOT NULL,
            old_values_json TEXT DEFAULT '{}',
            new_values_json TEXT DEFAULT '{}',
            reason TEXT DEFAULT '',
            edited_by TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS erp_asseb_result_cycles (
            id INTEGER PRIMARY KEY,
            session_id INTEGER NOT NULL REFERENCES academic_sessions(id) ON DELETE CASCADE,
            class_code TEXT NOT NULL,
            workflow_status TEXT NOT NULL DEFAULT 'DRAFT' CHECK (workflow_status IN ('DRAFT','VERIFIED','APPROVED','PUBLISHED')),
            results_locked INTEGER NOT NULL DEFAULT 0,
            checklist_json TEXT NOT NULL DEFAULT '[]',
            verified_by TEXT DEFAULT '',
            approved_by TEXT DEFAULT '',
            published_by TEXT DEFAULT '',
            published_at TEXT DEFAULT '',
            remarks TEXT DEFAULT '',
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(session_id, class_code)
        );
    """)

    if not conn.execute("SELECT 1 FROM schema_migrations WHERE version='030_asseb_results'").fetchone():
        sid = ops._active_session_id(conn)
        for cfg in DEFAULT_CLASS_CONFIGS:
            conn.execute(
                """INSERT OR IGNORE INTO erp_asseb_classes
                   (session_id, class_code, class_label, stream_name, class_level, sections_json, subjects_json, weightage_json, updated_by)
                   VALUES (?,?,?,?,?,?,?,?,'system')""",
                (
                    sid, cfg["class_code"], cfg["class_label"], cfg["stream_name"], cfg["class_level"],
                    json.dumps(cfg["sections"]), json.dumps(cfg["subjects"]), json.dumps(cfg["weightage"]),
                ),
            )
            conn.execute(
                """INSERT OR IGNORE INTO erp_asseb_result_cycles (session_id, class_code, checklist_json)
                   VALUES (?,?,?)""",
                (sid, cfg["class_code"], json.dumps([False] * len(CHECKLIST_20))),
            )
        for nm, cd, strm in DEFAULT_HS_ELECTIVES:
            conn.execute(
                "INSERT OR IGNORE INTO erp_asseb_electives (elective_name, elective_code, stream_name) VALUES (?,?,?)",
                (nm, cd, strm),
            )
        conn.execute("INSERT OR IGNORE INTO schema_migrations (version) VALUES ('030_asseb_results')")
        conn.commit()


def _ensure_session_classes(conn: sqlite3.Connection, sid: int) -> None:
    cnt = conn.execute("SELECT COUNT(*) FROM erp_asseb_classes WHERE session_id=?", (sid,)).fetchone()[0]
    if cnt == 0:
        for cfg in DEFAULT_CLASS_CONFIGS:
            conn.execute(
                """INSERT OR IGNORE INTO erp_asseb_classes
                   (session_id, class_code, class_label, stream_name, class_level, sections_json, subjects_json, weightage_json, updated_by)
                   VALUES (?,?,?,?,?,?,?,?,'system')""",
                (
                    sid, cfg["class_code"], cfg["class_label"], cfg["stream_name"], cfg["class_level"],
                    json.dumps(cfg["sections"]), json.dumps(cfg["subjects"]), json.dumps(cfg["weightage"]),
                ),
            )
            conn.execute(
                "INSERT OR IGNORE INTO erp_asseb_result_cycles (session_id, class_code, checklist_json) VALUES (?,?,?)",
                (sid, cfg["class_code"], json.dumps([False] * len(CHECKLIST_20))),
            )
        conn.commit()


# ---------------------------------------------------------------------------
# Pure-Python Result Calculation Engine (exact port of VLEngine + Class XI rules)
# ---------------------------------------------------------------------------

def calc_grade(pct: float, passed: bool = True) -> str:
    p = float(pct or 0)
    if (not passed) or p < 30:
        return "E"
    if p >= 90:
        return "A1"
    if p >= 80:
        return "A2"
    if p >= 70:
        return "B1"
    if p >= 60:
        return "B2"
    if p >= 50:
        return "C1"
    if p >= 40:
        return "C2"
    return "D"


def eval_subject_major(entry: dict | None, sub: dict, att_status: str = "PRESENT") -> dict:
    att = str(att_status or "PRESENT").upper()
    t_max = float(sub.get("theoryMax") or 0)
    ia_max = float(sub.get("iaMax") or 0)
    max_tot = t_max + ia_max

    if att in ("EXEMPT", "NA"):
        return {
            "mcq": 0.0, "desc": 0.0, "ia": 0.0, "theoryTotal": 0.0, "total": 0.0, "maxTotal": 0.0,
            "passed": True, "exempt": True, "absent": False, "withheld": False,
            "attendanceStatus": att, "grade": "NA" if att == "NA" else "EX", "reasons": [att],
        }
    if att == "ABSENT":
        return {
            "mcq": 0.0, "desc": 0.0, "ia": 0.0, "theoryTotal": 0.0, "total": 0.0, "maxTotal": max_tot,
            "passed": False, "exempt": False, "absent": True, "withheld": False,
            "attendanceStatus": "ABSENT", "grade": "AB", "reasons": ["ABSENT"],
        }
    if att in ("WITHHELD", "INCOMPLETE"):
        return {
            "mcq": 0.0, "desc": 0.0, "ia": 0.0, "theoryTotal": 0.0, "total": 0.0, "maxTotal": max_tot,
            "passed": False, "exempt": False, "absent": False, "withheld": True,
            "attendanceStatus": att, "grade": "WH" if att == "WITHHELD" else "INC", "reasons": [att],
        }

    e = entry or {}
    mcq = float(e.get("mcq") or 0)
    desc = float(e.get("desc") or 0)
    ia = float(e.get("ia") or 0)
    theory_tot = _round2(mcq + desc)
    total = _round2(theory_tot + ia)

    t_pass = float(sub.get("theoryPass") or 0)
    ia_pass = float(sub.get("iaPass") or 0)
    mcq_pass = float(sub.get("mcqPass") or 0)
    desc_pass = float(sub.get("descPass") or 0)
    tot_pass_pct = float(sub.get("totalPassPct") or 30)

    pass_theory = theory_tot >= t_pass
    pass_ia = True if ia_max == 0 else (ia >= ia_pass)
    pass_mcq = True if mcq_pass <= 0 else (mcq >= mcq_pass)
    pass_desc = True if desc_pass <= 0 else (desc >= desc_pass)
    pass_total = total >= (max_tot * (tot_pass_pct / 100.0))

    ia_label = sub.get("iaLabel") or "IA"
    reasons = []
    if not pass_mcq:
        reasons.append(f"MCQ<{mcq_pass}")
    if not pass_desc:
        reasons.append(f"Desc<{desc_pass}")
    if not pass_theory:
        reasons.append(f"Theory<{t_pass}")
    if not pass_ia:
        reasons.append(f"{ia_label}<{ia_pass}")
    if not pass_total:
        reasons.append(f"Total<{tot_pass_pct}%")

    sub_passed = pass_theory and pass_ia and pass_mcq and pass_desc and pass_total
    sub_pct = _round2((total / max_tot) * 100.0) if max_tot > 0 else 0.0
    return {
        "mcq": mcq, "desc": desc, "ia": ia, "theoryTotal": theory_tot, "total": total, "maxTotal": max_tot,
        "passed": sub_passed, "exempt": False, "absent": False, "withheld": False,
        "attendanceStatus": "PRESENT", "grade": calc_grade(sub_pct, sub_passed), "reasons": reasons,
    }


def calc_unit_test(marks_map: dict, status_map: dict, subjects: list[dict]) -> dict:
    tot = 0.0
    max_tot = 0.0
    absent_subs = []
    exempt_subs = []
    withheld_subs = []
    for sub in subjects:
        k = sub["key"]
        att = str(status_map.get(k) or "PRESENT").upper()
        ut_max = float(sub.get("utMax") or 50)
        if att in ("EXEMPT", "NA"):
            exempt_subs.append(sub["name"])
            continue
        if att == "ABSENT":
            absent_subs.append(sub["name"])
            max_tot += ut_max
            continue
        if att in ("WITHHELD", "INCOMPLETE"):
            withheld_subs.append(sub["name"])
            max_tot += ut_max
            continue
        tot += float(marks_map.get(k) or 0)
        max_tot += ut_max
    pct = _round2((tot / max_tot) * 100.0) if max_tot > 0 else 0.0
    return {
        "total": _round2(tot), "maxTotal": max_tot, "pct": pct,
        "absentSubjects": absent_subs, "exemptSubjects": exempt_subs, "withheldSubjects": withheld_subs,
    }


def calc_major_exam(marks_map: dict, status_map: dict, subjects: list[dict]) -> dict:
    grand = 0.0
    max_tot = 0.0
    sub_res = {}
    failed = []
    for sub in subjects:
        k = sub["key"]
        att = status_map.get(k) or "PRESENT"
        res = eval_subject_major(marks_map.get(k), sub, att)
        sub_res[k] = res
        if not res["exempt"]:
            grand += res["total"]
            max_tot += res["maxTotal"]
        if not res["passed"]:
            failed.append(f"{sub['name']} ({', '.join(res['reasons'])})")
    pct = _round2((grand / max_tot) * 100.0) if max_tot > 0 else 0.0
    return {
        "subjects": sub_res, "grandTotal": _round2(grand), "maxTotal": max_tot,
        "pct": pct, "failedSubjects": failed, "allPassed": len(failed) == 0,
    }


def calc_student_promotion(student: dict, subjects: list[dict], weightage: dict | None = None) -> dict:
    w = {**DEFAULT_WEIGHTAGE, **(weightage or {})}
    marks = student.get("marks") or {}
    statuses = student.get("exam_status") or {}

    ut1 = calc_unit_test(marks.get("ut1") or {}, statuses.get("ut1") or {}, subjects)
    ut2 = calc_unit_test(marks.get("ut2") or {}, statuses.get("ut2") or {}, subjects)
    hy = calc_major_exam(marks.get("hy") or {}, statuses.get("hy") or {}, subjects)
    annual = calc_major_exam(marks.get("annual") or {}, statuses.get("annual") or {}, subjects)

    # Active unit test denominator handles UT1-only or UT1+UT2 schools smoothly
    ut_avg_pct = _round2((ut1["pct"] + ut2["pct"]) / 2.0)
    ut_w = _round2(ut_avg_pct * (float(w.get("ut", 20)) / 100.0))
    hy_w = _round2(hy["pct"] * (float(w.get("hy", 30)) / 100.0))
    ann_w = _round2(annual["pct"] * (float(w.get("annual", 50)) / 100.0))
    final_pct = _round2(ut_w + hy_w + ann_w)
    pass_pct = float(w.get("pass_pct", 30))

    has_withheld = bool(
        ut1["withheldSubjects"] or ut2["withheldSubjects"]
        or any(r["withheld"] for r in hy["subjects"].values())
        or any(r["withheld"] for r in annual["subjects"].values())
    )
    st_stat = str(student.get("status") or "ACTIVE").upper()
    if st_stat in ("WITHHELD", "ABSENT") or has_withheld:
        res_status = "WITHHELD"
    elif (not annual["allPassed"]) or final_pct < pass_pct:
        res_status = "COMPARTMENT"
    else:
        res_status = "PROMOTED"

    grade = "WH" if res_status == "WITHHELD" else calc_grade(final_pct, res_status == "PROMOTED")
    division = "-"
    if res_status == "PROMOTED":
        division = "1st Div" if final_pct >= 60 else ("2nd Div" if final_pct >= 45 else "3rd Div")

    return {
        "ut1": ut1, "ut2": ut2, "hy": hy, "annual": annual,
        "utAvgPct": ut_avg_pct, "utWeighted": ut_w, "hyWeighted": hy_w, "annWeighted": ann_w,
        "finalPct": final_pct, "grade": grade, "division": division, "status": res_status,
        "weightage": w,
    }


# ---------------------------------------------------------------------------
# Class Config, Students, Marks, Workflow & Analytics Services
# ---------------------------------------------------------------------------

def get_asseb_overview(conn: sqlite3.Connection, *, session_id=None, class_code: str = "XI-ARTS") -> dict:
    ensure_hs_results_schema(conn)
    sid = ops._active_session_id(conn, session_id)
    _ensure_session_classes(conn, sid)

    classes = []
    for r in conn.execute("SELECT * FROM erp_asseb_classes WHERE session_id=? AND is_active=1 ORDER BY class_level DESC, id ASC", (sid,)).fetchall():
        d = dict(r)
        d["sections"] = json.loads(d["sections_json"] or '["A"]')
        d["subjects"] = json.loads(d["subjects_json"] or "[]")
        d["weightage"] = json.loads(d["weightage_json"] or "{}")
        classes.append(d)

    cc = str(class_code or (classes[0]["class_code"] if classes else "XI-ARTS")).strip()
    active_cls = next((c for c in classes if c["class_code"] == cc), classes[0] if classes else None)
    cc = active_cls["class_code"] if active_cls else cc

    electives = [dict(r) for r in conn.execute("SELECT * FROM erp_asseb_electives WHERE is_active=1 ORDER BY elective_name").fetchall()]
    cycle_row = conn.execute("SELECT * FROM erp_asseb_result_cycles WHERE session_id=? AND class_code=?", (sid, cc)).fetchone()
    if cycle_row:
        cycle = dict(cycle_row)
        cycle["checklist"] = json.loads(cycle["checklist_json"] or "[]")
    else:
        cycle = {"session_id": sid, "class_code": cc, "workflow_status": "DRAFT", "results_locked": 0, "checklist": [False] * len(CHECKLIST_20)}

    students = list_asseb_students_with_marks(conn, session_id=sid, class_code=cc)
    subjects = active_cls["subjects"] if active_cls else []
    weightage = active_cls["weightage"] if active_cls else DEFAULT_WEIGHTAGE

    promoted = comp = withheld = 0
    pct_sum = 0.0
    evaluated = []
    for s in students:
        res = calc_student_promotion(s, subjects, weightage)
        s_out = {**s, "evaluation": res}
        evaluated.append(s_out)
        if res["status"] == "PROMOTED":
            promoted += 1
        elif res["status"] == "COMPARTMENT":
            comp += 1
        else:
            withheld += 1
        pct_sum += res["finalPct"]

    eligible_cnt = len(students)
    return {
        "session_id": sid,
        "class_code": cc,
        "active_class": active_cls,
        "classes": classes,
        "electives": electives,
        "checklist_labels": CHECKLIST_20,
        "cycle": cycle,
        "students": evaluated,
        "kpis": {
            "total_students": eligible_cnt,
            "promoted": promoted,
            "compartment": comp,
            "withheld": withheld,
            "pass_rate_pct": _round2((promoted / eligible_cnt) * 100.0) if eligible_cnt else 0.0,
            "average_pct": _round2(pct_sum / eligible_cnt) if eligible_cnt else 0.0,
            "checklist_done": sum(1 for x in cycle["checklist"] if x),
            "checklist_total": len(CHECKLIST_20),
        },
    }


def save_asseb_class_config(conn: sqlite3.Connection, body: dict, user: dict, *, ip: str = "") -> dict:
    ensure_hs_results_schema(conn)
    if user.get("role") not in ("principal", "super_admin", "academic"):
        raise PermissionError("Only Principal or Academic In-Charge can modify ASSEB Class & Pass Rules.")
    b = body or {}
    sid = ops._active_session_id(conn, b.get("session_id"))
    cc = str(b.get("class_code") or "").strip().upper()
    if not cc:
        raise ValueError("class_code is required.")
    lbl = str(b.get("class_label") or cc).strip()
    strm = str(b.get("stream_name") or "Arts").strip()
    lvl = int(b.get("class_level") or 11)
    secs = b.get("sections") or ["A"]
    if isinstance(secs, str):
        secs = [x.strip().upper() for x in secs.split(",") if x.strip()]
    subs = b.get("subjects")
    if isinstance(subs, str):
        subs = json.loads(subs)
    w = b.get("weightage") or DEFAULT_WEIGHTAGE
    if isinstance(w, str):
        w = json.loads(w)
    if round(float(w.get("ut", 0)) + float(w.get("hy", 0)) + float(w.get("annual", 0)), 2) not in (100.0, 0.0):
        raise ValueError("Weightage (UT + Half-Yearly + Annual) must total 100%.")

    existing = conn.execute("SELECT subjects_json FROM erp_asseb_classes WHERE session_id=? AND class_code=?", (sid, cc)).fetchone()
    subs_json = json.dumps(subs if subs is not None else (json.loads(existing["subjects_json"]) if existing else DEFAULT_CLASS_CONFIGS[0]["subjects"]))

    conn.execute(
        """INSERT INTO erp_asseb_classes (session_id, class_code, class_label, stream_name, class_level, sections_json, subjects_json, weightage_json, updated_by, updated_at)
           VALUES (?,?,?,?,?,?,?,?,?,CURRENT_TIMESTAMP)
           ON CONFLICT(session_id, class_code) DO UPDATE SET
               class_label=excluded.class_label, stream_name=excluded.stream_name, class_level=excluded.class_level,
               sections_json=excluded.sections_json, subjects_json=excluded.subjects_json, weightage_json=excluded.weightage_json,
               updated_by=excluded.updated_by, updated_at=CURRENT_TIMESTAMP""",
        (sid, cc, lbl, strm, lvl, json.dumps(secs), subs_json, json.dumps(w), user.get("username", "")),
    )
    conn.execute(
        "INSERT OR IGNORE INTO erp_asseb_result_cycles (session_id, class_code, checklist_json) VALUES (?,?,?)",
        (sid, cc, json.dumps([False] * len(CHECKLIST_20))),
    )
    ef.log_audit(conn, user=user, module_code="exams", action="ASSEB_CLASS_CONFIG", entity_type="erp_asseb_classes", entity_id=cc, summary=f"Updated ASSEB config {lbl}", ip=ip)
    conn.commit()
    row = dict(conn.execute("SELECT * FROM erp_asseb_classes WHERE session_id=? AND class_code=?", (sid, cc)).fetchone())
    row["sections"] = json.loads(row["sections_json"])
    row["subjects"] = json.loads(row["subjects_json"])
    row["weightage"] = json.loads(row["weightage_json"])
    return row


def list_asseb_students_with_marks(conn: sqlite3.Connection, *, session_id: int, class_code: str, section_code: str = "") -> list[dict]:
    sql = "SELECT * FROM erp_asseb_students WHERE session_id=? AND class_code=?"
    params: list = [session_id, class_code]
    if section_code and section_code.upper() != "ALL":
        sql += " AND UPPER(section_code)=?"
        params.append(section_code.strip().upper())
    sql += " ORDER BY section_code ASC, roll_no ASC, id ASC"
    rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    if not rows:
        return []
    m_rows = conn.execute(
        "SELECT * FROM erp_asseb_marks WHERE session_id=? AND student_id IN (" + ",".join("?" for _ in rows) + ")",
        [session_id, *(r["id"] for r in rows)],
    ).fetchall()
    by_stu: dict[int, dict] = {}
    for mr in m_rows:
        st_id = mr["student_id"]
        ec = mr["exam_code"]
        sk = mr["subject_key"]
        slot = by_stu.setdefault(st_id, {"marks": {"ut1": {}, "ut2": {}, "hy": {}, "annual": {}}, "exam_status": {"ut1": {}, "ut2": {}, "hy": {}, "annual": {}}})
        if ec in ("ut1", "ut2"):
            slot["marks"][ec][sk] = float(mr["ut_mark"] or 0)
        else:
            slot["marks"][ec][sk] = {"mcq": float(mr["mcq_mark"] or 0), "desc": float(mr["desc_mark"] or 0), "ia": float(mr["ia_mark"] or 0)}
        slot["exam_status"][ec][sk] = mr["att_status"] or "PRESENT"

    for r in rows:
        m = by_stu.get(r["id"], {"marks": {"ut1": {}, "ut2": {}, "hy": {}, "annual": {}}, "exam_status": {"ut1": {}, "ut2": {}, "hy": {}, "annual": {}}})
        r["marks"] = m["marks"]
        r["exam_status"] = m["exam_status"]
        r["subjects_map"] = json.loads(r.get("subjects_map_json") or "{}")
    return rows


def save_asseb_student(conn: sqlite3.Connection, body: dict, user: dict, *, student_id: int | None = None, ip: str = "") -> dict:
    ensure_hs_results_schema(conn)
    b = body or {}
    sid = ops._active_session_id(conn, b.get("session_id"))
    cc = str(b.get("class_code") or "XI-ARTS").strip().upper()
    sec = str(b.get("section_code") or "A").strip().upper()
    name = str(b.get("student_name") or "").strip()
    if not name:
        raise ValueError("Student Name is required.")
    roll = int(b.get("roll_no") or 0)
    if roll <= 0:
        raise ValueError("Roll Number must be a positive integer.")
    stat = str(b.get("status") or "ACTIVE").strip().upper()
    if stat not in ("ACTIVE", "WITHHELD", "ABSENT", "TRANSFERRED", "WITHDRAWN"):
        stat = "ACTIVE"

    cyc = conn.execute("SELECT results_locked FROM erp_asseb_result_cycles WHERE session_id=? AND class_code=?", (sid, cc)).fetchone()
    if cyc and int(cyc["results_locked"] or 0) == 1 and user.get("role") not in ("principal", "super_admin"):
        raise PermissionError(f"Results for {cc} are locked. Principal unlock required.")

    stid = int(student_id) if student_id else (int(b["id"]) if b.get("id") else None)
    if stid:
        existing = conn.execute("SELECT * FROM erp_asseb_students WHERE id=?", (stid,)).fetchone()
        if not existing:
            raise LookupError("Student record not found.")
        conn.execute(
            """UPDATE erp_asseb_students SET
                   class_code=?, section_code=?, roll_no=?, admission_no=?, registration_no=?,
                   student_name=?, dob=?, gender=?, guardian_name=?, contact_phone=?,
                   elective_subject=?, status=?, updated_by=?, updated_at=CURRENT_TIMESTAMP
               WHERE id=?""",
            (
                cc, sec, roll, str(b.get("admission_no") or "").strip(), str(b.get("registration_no") or "").strip(),
                name, str(b.get("dob") or "").strip(), str(b.get("gender") or "Female").strip(),
                str(b.get("guardian_name") or "").strip(), str(b.get("contact_phone") or "").strip(),
                str(b.get("elective_subject") or "").strip(), stat, user.get("username", ""), stid,
            ),
        )
    else:
        dup = conn.execute(
            "SELECT id FROM erp_asseb_students WHERE session_id=? AND class_code=? AND section_code=? AND roll_no=?",
            (sid, cc, sec, roll),
        ).fetchone()
        if dup:
            raise ValueError(f"Roll No. {roll} already exists in {cc} Section {sec}.")
        cur = conn.execute(
            """INSERT INTO erp_asseb_students
               (session_id, class_code, section_code, roll_no, admission_no, registration_no,
                student_name, dob, gender, guardian_name, contact_phone, elective_subject, status, created_by, updated_by)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                sid, cc, sec, roll, str(b.get("admission_no") or "").strip(), str(b.get("registration_no") or "").strip(),
                name, str(b.get("dob") or "").strip(), str(b.get("gender") or "Female").strip(),
                str(b.get("guardian_name") or "").strip(), str(b.get("contact_phone") or "").strip(),
                str(b.get("elective_subject") or "").strip(), stat, user.get("username", ""), user.get("username", ""),
            ),
        )
        stid = cur.lastrowid

    ef.log_audit(conn, user=user, module_code="exams", action="ASSEB_STUDENT_SAVE", entity_type="erp_asseb_students", entity_id=str(stid), summary=f"Saved ASSEB student {name} ({cc}-{sec} Roll {roll})", ip=ip)
    conn.commit()
    return dict(conn.execute("SELECT * FROM erp_asseb_students WHERE id=?", (stid,)).fetchone())


def save_asseb_marks_batch(conn: sqlite3.Connection, body: dict, user: dict, *, ip: str = "") -> dict:
    ensure_hs_results_schema(conn)
    b = body or {}
    sid = ops._active_session_id(conn, b.get("session_id"))
    cc = str(b.get("class_code") or "XI-ARTS").strip().upper()
    ec = str(b.get("exam_code") or "").strip().lower()
    if ec not in ("ut1", "hy", "ut2", "annual"):
        raise ValueError("exam_code must be ut1, hy, ut2, or annual.")

    cyc = conn.execute("SELECT results_locked FROM erp_asseb_result_cycles WHERE session_id=? AND class_code=?", (sid, cc)).fetchone()
    if cyc and int(cyc["results_locked"] or 0) == 1 and user.get("role") not in ("principal", "super_admin"):
        raise PermissionError(f"Results for {cc} are locked. Principal unlock required before saving marks.")

    cls_row = conn.execute("SELECT subjects_json FROM erp_asseb_classes WHERE session_id=? AND class_code=?", (sid, cc)).fetchone()
    sub_map = {s["key"]: s for s in json.loads(cls_row["subjects_json"])} if cls_row else {}
    entries = b.get("entries") or []
    reason = str(b.get("reason") or "Marks entry/update").strip()
    uname = user.get("username", "")
    saved = 0

    for item in entries:
        stid = int(item.get("student_id") or 0)
        sk = str(item.get("subject_key") or "").strip()
        if not stid or not sk:
            continue
        sub = sub_map.get(sk, {})
        att = str(item.get("att_status") or "PRESENT").strip().upper()
        if att not in SPECIAL_STATUSES:
            att = "PRESENT"

        ut_m = float(item.get("ut_mark") or 0)
        mcq_m = float(item.get("mcq_mark") or 0)
        desc_m = float(item.get("desc_mark") or 0)
        ia_m = float(item.get("ia_mark") or 0)

        if any(x < 0 for x in (ut_m, mcq_m, desc_m, ia_m)):
            raise ValueError("Marks cannot be negative.")
        if ec in ("ut1", "ut2"):
            ut_max = float(sub.get("utMax") or 50)
            if ut_m > ut_max + 1e-6:
                raise ValueError(f"{sub.get('name', sk)} UT mark ({ut_m}) exceeds max ({ut_max}).")
        else:
            t_max = float(sub.get("theoryMax") or 100)
            ia_max = float(sub.get("iaMax") or 0)
            if mcq_m + desc_m > t_max + 1e-6:
                raise ValueError(f"{sub.get('name', sk)} Theory ({mcq_m}+{desc_m}) exceeds max ({t_max}).")
            if ia_m > ia_max + 1e-6:
                raise ValueError(f"{sub.get('name', sk)} Practical/IA ({ia_m}) exceeds max ({ia_max}).")

        prev = conn.execute(
            "SELECT ut_mark, mcq_mark, desc_mark, ia_mark, att_status FROM erp_asseb_marks WHERE student_id=? AND exam_code=? AND subject_key=?",
            (stid, ec, sk),
        ).fetchone()
        new_d = {"ut_mark": ut_m, "mcq_mark": mcq_m, "desc_mark": desc_m, "ia_mark": ia_m, "att_status": att}
        if prev:
            old_d = dict(prev)
            if old_d != new_d:
                conn.execute(
                    """INSERT INTO erp_asseb_marks_audit (student_id, session_id, exam_code, subject_key, old_values_json, new_values_json, reason, edited_by)
                       VALUES (?,?,?,?,?,?,?,?)""",
                    (stid, sid, ec, sk, json.dumps(old_d), json.dumps(new_d), reason, uname),
                )
        conn.execute(
            """INSERT INTO erp_asseb_marks (student_id, session_id, exam_code, subject_key, ut_mark, mcq_mark, desc_mark, ia_mark, att_status, updated_by, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,CURRENT_TIMESTAMP)
               ON CONFLICT(student_id, exam_code, subject_key) DO UPDATE SET
                   ut_mark=excluded.ut_mark, mcq_mark=excluded.mcq_mark, desc_mark=excluded.desc_mark,
                   ia_mark=excluded.ia_mark, att_status=excluded.att_status, updated_by=excluded.updated_by, updated_at=CURRENT_TIMESTAMP""",
            (stid, sid, ec, sk, ut_m, mcq_m, desc_m, ia_m, att, uname),
        )
        saved += 1

    ef.log_audit(conn, user=user, module_code="exams", action="ASSEB_MARKS_SAVE", entity_type="erp_asseb_marks", entity_id=f"{cc}:{ec}", summary=f"Saved {saved} marks cells for {cc} ({ec})", reason=reason, ip=ip)
    conn.commit()
    return {"saved": saved, "exam_code": ec, "class_code": cc}


def list_asseb_marks_audit(conn: sqlite3.Connection, *, session_id=None, limit: int = 100) -> list[dict]:
    ensure_hs_results_schema(conn)
    sid = ops._active_session_id(conn, session_id)
    rows = conn.execute(
        """SELECT a.*, s.student_name, s.roll_no, s.class_code, s.section_code
           FROM erp_asseb_marks_audit a
           JOIN erp_asseb_students s ON s.id = a.student_id
           WHERE a.session_id=? ORDER BY a.id DESC LIMIT ?""",
        (sid, max(1, min(int(limit or 100), 300))),
    ).fetchall()
    return [dict(r) for r in rows]


def update_asseb_cycle_workflow(conn: sqlite3.Connection, body: dict, user: dict, *, ip: str = "") -> dict:
    ensure_hs_results_schema(conn)
    b = body or {}
    sid = ops._active_session_id(conn, b.get("session_id"))
    cc = str(b.get("class_code") or "XI-ARTS").strip().upper()
    role = user.get("role", "")
    uname = user.get("username", "")

    conn.execute("INSERT OR IGNORE INTO erp_asseb_result_cycles (session_id, class_code, checklist_json) VALUES (?,?,?)", (sid, cc, json.dumps([False] * len(CHECKLIST_20))))
    row = conn.execute("SELECT * FROM erp_asseb_result_cycles WHERE session_id=? AND class_code=?", (sid, cc)).fetchone()
    checklist = b.get("checklist")
    if checklist is not None:
        conn.execute("UPDATE erp_asseb_result_cycles SET checklist_json=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (json.dumps([bool(x) for x in checklist]), row["id"]))

    act = str(b.get("action") or "").strip().upper()
    if act == "VERIFY":
        if role not in ("principal", "super_admin", "academic", "office"):
            raise PermissionError("Insufficient permissions to verify result checklist.")
        conn.execute("UPDATE erp_asseb_result_cycles SET workflow_status='VERIFIED', verified_by=?, remarks=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (uname, str(b.get("remarks") or "").strip(), row["id"]))
    elif act == "APPROVE":
        if role not in ("principal", "super_admin"):
            raise PermissionError("Only Principal or Administrator can approve and lock ASSEB results.")
        conn.execute("UPDATE erp_asseb_result_cycles SET workflow_status='APPROVED', results_locked=1, approved_by=?, remarks=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (uname, str(b.get("remarks") or "").strip(), row["id"]))
    elif act == "PUBLISH":
        if role not in ("principal", "super_admin"):
            raise PermissionError("Only Principal or Administrator can publish ASSEB results.")
        conn.execute("UPDATE erp_asseb_result_cycles SET workflow_status='PUBLISHED', results_locked=1, published_by=?, published_at=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (uname, _now_ts(), row["id"]))
    elif act == "UNLOCK":
        if role not in ("principal", "super_admin"):
            raise PermissionError("Only Principal or Administrator can unlock published results.")
        conn.execute("UPDATE erp_asseb_result_cycles SET workflow_status='DRAFT', results_locked=0, remarks=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (str(b.get("remarks") or "Unlocked by Principal").strip(), row["id"]))

    if act:
        ef.log_audit(conn, user=user, module_code="exams", action=f"ASSEB_CYCLE_{act}", entity_type="erp_asseb_result_cycles", entity_id=cc, summary=f"{act} ASSEB results for {cc}", ip=ip)
    conn.commit()
    out = dict(conn.execute("SELECT * FROM erp_asseb_result_cycles WHERE id=?", (row["id"],)).fetchone())
    out["checklist"] = json.loads(out["checklist_json"] or "[]")
    return out


def sync_from_vidyaledger_db(conn: sqlite3.Connection, user: dict, *, source_db_path: str = "", ip: str = "") -> dict:
    """Import existing student enrolments and exam marks cleanly from local VidyaLedger DB if present."""
    ensure_hs_results_schema(conn)
    if user.get("role") not in ("principal", "super_admin", "academic"):
        raise PermissionError("Only Principal or Academic In-Charge can sync records from VidyaLedger DB.")
    default_path = os.path.abspath(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "..", "vidyaledger-asseb", "vidyaledger.db"))
    src_path = source_db_path or default_path
    if not os.path.isfile(src_path):
        raise LookupError("VidyaLedger source database not found on disk.")

    sid = ops._active_session_id(conn)
    _ensure_session_classes(conn, sid)

    src = sqlite3.connect(src_path)
    src.row_factory = sqlite3.Row
    imported_students = 0
    imported_marks = 0
    try:
        rows = src.execute("""
            SELECT s.student_id AS src_id, s.admission_number, s.registration_number, s.student_name,
                   s.dob, s.gender, s.guardian_info, s.contact_info, s.student_status,
                   e.class_id, e.section_id, e.roll_number, e.elective_subject_id
            FROM enrolments e
            JOIN students s ON s.student_id = e.student_id
            ORDER BY e.class_id, e.section_id, e.roll_number
        """).fetchall()

        id_map: dict[str, int] = {}
        for r in rows:
            cls_raw = str(r["class_id"] or "Class IX").upper()
            cc = "XI-ARTS" if "XI" in cls_raw else "IX"
            sec = str(r["section_id"] or "A").strip().upper()
            roll = int(r["roll_number"] or 0)
            if roll <= 0:
                continue
            stat = str(r["student_status"] or "ACTIVE").upper()
            if stat not in ("ACTIVE", "WITHHELD", "ABSENT", "TRANSFERRED", "WITHDRAWN"):
                stat = "ACTIVE"
            ex = conn.execute("SELECT id FROM erp_asseb_students WHERE session_id=? AND class_code=? AND section_code=? AND roll_no=?", (sid, cc, sec, roll)).fetchone()
            if ex:
                dst_id = ex["id"]
            else:
                cur = conn.execute(
                    """INSERT INTO erp_asseb_students
                       (session_id, class_code, section_code, roll_no, admission_no, registration_no,
                        student_name, dob, gender, guardian_name, contact_phone, elective_subject, status, source_ref, created_by, updated_by)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        sid, cc, sec, roll, r["admission_number"] or "", r["registration_number"] or "",
                        r["student_name"], r["dob"] or "", r["gender"] or "", r["guardian_info"] or "",
                        r["contact_info"] or "", r["elective_subject_id"] or "", stat, f"vidyaledger:{r['src_id']}",
                        user.get("username", ""), user.get("username", ""),
                    ),
                )
                dst_id = cur.lastrowid
                imported_students += 1
            id_map[r["src_id"]] = dst_id

        mrows = src.execute("SELECT * FROM exam_marks").fetchall()
        for m in mrows:
            dst_id = id_map.get(m["student_id"])
            ec = str(m["exam_id"] or "").lower()
            if not dst_id or ec not in ("ut1", "hy", "ut2", "annual"):
                continue
            att = str(m["attendance_status"] or "PRESENT").upper() if "attendance_status" in m.keys() else "PRESENT"
            if att not in SPECIAL_STATUSES:
                att = "PRESENT"
            conn.execute(
                """INSERT OR IGNORE INTO erp_asseb_marks
                   (student_id, session_id, exam_code, subject_key, ut_mark, mcq_mark, desc_mark, ia_mark, att_status, updated_by)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (dst_id, sid, ec, m["subject_key"], float(m["ut_mark"] or 0), float(m["mcq_mark"] or 0), float(m["desc_mark"] or 0), float(m["ia_mark"] or 0), att, user.get("username", "")),
            )
            imported_marks += conn.total_changes
    finally:
        src.close()

    ef.log_audit(conn, user=user, module_code="exams", action="ASSEB_VL_SYNC", entity_type="erp_asseb_students", entity_id="vidyaledger", summary=f"Synced {imported_students} students and marks from VidyaLedger DB", ip=ip)
    conn.commit()
    return {"imported_students": imported_students, "imported_marks_ops": imported_marks}
