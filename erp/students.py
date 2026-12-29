"""Module B: Permanent Student Profiles, Guardians, Session Enrolments, Promotions, TC & Private Vault."""

import base64
import datetime
import hashlib
import json
import os
import re
import sqlite3
import uuid

import admin_modules
from xlsx_writer import Workbook
from . import foundation as ef
from . import master_data as md
from . import upload_security as us


DEFAULT_DOC_CHECKLIST = {
    "birth_certificate": False,
    "previous_tc": False,
    "aadhaar_copy": False,
    "passport_photo": False,
    "bank_passbook": False,
    "caste_certificate": False,
}

ALLOWED_DOC_EXTS = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}

MAX_DOC_BYTES = 5 * 1024 * 1024  # 5 MB


class DuplicateStudentError(Exception):
    def __init__(self, message: str, duplicates: list):
        super().__init__(message)
        self.message = message
        self.duplicates = duplicates


def _next_student_uid(conn: sqlite3.Connection) -> str:
    year = datetime.date.today().year
    prefix = f"FGHS-{year}-"
    row = conn.execute(
        "SELECT MAX(CAST(substr(student_uid, ?) AS INTEGER)) FROM erp_student_profiles WHERE student_uid LIKE ?",
        (len(prefix) + 1, prefix + "%"),
    ).fetchone()
    seq = int(row[0] or 0) + 1
    while True:
        cand = f"{prefix}{seq:04d}"
        if not conn.execute("SELECT 1 FROM erp_student_profiles WHERE student_uid=?", (cand,)).fetchone():
            return cand
        seq += 1


def _next_tc_number(conn: sqlite3.Connection) -> str:
    year = datetime.date.today().year
    prefix = f"TC-{year}-"
    row = conn.execute(
        "SELECT MAX(CAST(substr(tc_number, ?) AS INTEGER)) FROM erp_student_profiles WHERE tc_number LIKE ?",
        (len(prefix) + 1, prefix + "%"),
    ).fetchone()
    seq = int(row[0] or 0) + 1
    while True:
        cand = f"{prefix}{seq:04d}"
        if not conn.execute("SELECT 1 FROM erp_student_profiles WHERE tc_number=?", (cand,)).fetchone():
            return cand
        seq += 1


def _norm_checklist(raw) -> dict:
    out = dict(DEFAULT_DOC_CHECKLIST)
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except Exception:
            raw = {}
    if isinstance(raw, dict):
        for k in out:
            if k in raw:
                out[k] = bool(raw[k])
    return out


def detect_duplicates(
    conn: sqlite3.Connection,
    *,
    full_name: str,
    dob: str = "",
    registration_no: str = "",
    guardian_phone: str = "",
    session_id=None,
    section_id=None,
    roll_no: str = "",
    exclude_student_id=None,
) -> list:
    md.ensure_master_schema(conn)
    hits = []
    seen_ids = set()
    ex_id = int(exclude_student_id) if exclude_student_id else -1

    reg = (registration_no or "").strip()
    if reg:
        r = conn.execute(
            "SELECT id, student_uid, full_name, registration_no FROM erp_student_profiles WHERE LOWER(registration_no)=LOWER(?) AND id != ?",
            (reg, ex_id),
        ).fetchone()
        if r:
            hits.append({
                "type": "REGISTRATION_NO",
                "severity": "HARD",
                "student_id": r["id"],
                "student_uid": r["student_uid"],
                "full_name": r["full_name"],
                "message": f"Registration No '{reg}' already belongs to {r['full_name']} ({r['student_uid']}).",
            })
            seen_ids.add(r["id"])

    rno = (roll_no or "").strip()
    if session_id and section_id and rno:
        r = conn.execute(
            """SELECT e.student_id, p.student_uid, p.full_name
               FROM erp_student_enrolments e
               JOIN erp_student_profiles p ON p.id = e.student_id
               WHERE e.session_id=? AND e.section_id=? AND LOWER(e.roll_no)=LOWER(?) AND e.student_id != ?""",
            (int(session_id), int(section_id), rno, ex_id),
        ).fetchone()
        if r:
            hits.append({
                "type": "ROLL_CONFLICT",
                "severity": "HARD",
                "student_id": r["student_id"],
                "student_uid": r["student_uid"],
                "full_name": r["full_name"],
                "message": f"Roll No '{rno}' in this class/section & session is already assigned to {r['full_name']} ({r['student_uid']}).",
            })
            seen_ids.add(r["student_id"])

    fname = (full_name or "").strip()
    dob_c = (dob or "").strip()
    gphone = (guardian_phone or "").strip()
    if fname and dob_c:
        for r in conn.execute(
            "SELECT id, student_uid, full_name, dob FROM erp_student_profiles WHERE LOWER(full_name)=LOWER(?) AND dob=? AND id != ?",
            (fname, dob_c, ex_id),
        ).fetchall():
            if r["id"] not in seen_ids:
                hits.append({
                    "type": "NAME_AND_DOB",
                    "severity": "PROBABLE",
                    "student_id": r["id"],
                    "student_uid": r["student_uid"],
                    "full_name": r["full_name"],
                    "message": f"Probable duplicate: {r['full_name']} ({r['student_uid']}) has the same name and DOB ({dob_c}).",
                })
                seen_ids.add(r["id"])

    if fname and gphone and len(gphone) >= 6:
        for r in conn.execute(
            """SELECT p.id, p.student_uid, p.full_name, g.phone
               FROM erp_student_profiles p
               JOIN erp_student_guardians sg ON sg.student_id = p.id
               JOIN erp_guardians g ON g.id = sg.guardian_id
               WHERE LOWER(p.full_name)=LOWER(?) AND g.phone=? AND p.id != ?""",
            (fname, gphone, ex_id),
        ).fetchall():
            if r["id"] not in seen_ids:
                hits.append({
                    "type": "NAME_AND_PHONE",
                    "severity": "PROBABLE",
                    "student_id": r["id"],
                    "student_uid": r["student_uid"],
                    "full_name": r["full_name"],
                    "message": f"Probable duplicate: {r['full_name']} ({r['student_uid']}) shares guardian phone {gphone}.",
                })
                seen_ids.add(r["id"])

    return hits


def _table_exists(conn: sqlite3.Connection, table_name: str) -> bool:
    return bool(
        conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table_name,)).fetchone()
    )


def _mask_sensitive_student_fields(
    row: dict,
    actor_user: dict | None = None,
    *,
    include_full_if_privileged: bool = False,
) -> dict:
    """Mask Aadhaar, APAAR & Samagra IDs in ordinary views and for non-privileged roles."""
    out = dict(row)
    role = str((actor_user or {}).get("role") or "").lower()
    can_view_sensitive = bool(include_full_if_privileged and role in ("super_admin", "principal", "office"))

    a4 = re.sub(r"\D+", "", str(out.get("aadhaar_last4") or ""))[-4:]
    out["aadhaar_last4"] = a4
    out["aadhaar_masked"] = f"XXXX-XXXX-{a4}" if a4 else ""

    apaar = str(out.get("apaar_id") or "").strip()
    out["apaar_masked"] = (f"{'*' * max(4, len(apaar) - 4)}{apaar[-4:]}" if len(apaar) >= 4 else ("****" if apaar else ""))

    samagra = str(out.get("samagra_id") or "").strip()
    out["samagra_masked"] = (f"{'*' * max(4, len(samagra) - 4)}{samagra[-4:]}" if len(samagra) >= 4 else ("****" if samagra else ""))

    if not can_view_sensitive:
        out["apaar_id"] = out["apaar_masked"]
        out["samagra_id"] = out["samagra_masked"]
        out["aadhaar_restricted"] = bool(role not in ("super_admin", "principal", "office"))
    else:
        out["aadhaar_restricted"] = False
    return out


def _validate_student_fields(b: dict, *, is_update: bool = False) -> dict:
    """Validate optional/mandatory student profile fields and normalize masked identifiers."""
    cleaned = {}
    dob = str(b.get("dob") or "").strip() if "dob" in b else ""
    if dob:
        try:
            d_obj = datetime.date.fromisoformat(dob)
        except ValueError:
            raise ValueError("Date of Birth must be a valid YYYY-MM-DD date.")
        if d_obj > datetime.date.today() or d_obj.year < 1990:
            raise ValueError("Date of Birth is out of realistic school age bounds.")
        cleaned["dob"] = dob

    for pf in ("phone", "guardian_phone", "emergency_contact"):
        if pf in b and str(b.get(pf) or "").strip():
            digits = re.sub(r"\D+", "", str(b.get(pf)))
            if len(digits) < 10 or len(digits) > 15:
                raise ValueError(f"{pf.replace('_', ' ').title()} must contain 10 to 15 digits.")
            cleaned[pf] = str(b.get(pf)).strip()

    if "pin_code" in b and str(b.get("pin_code") or "").strip():
        pin = str(b.get("pin_code")).strip()
        if not re.match(r"^\d{6}$", pin):
            raise ValueError("PIN Code must be a 6-digit number.")
        cleaned["pin_code"] = pin

    if "email" in b and str(b.get("email") or "").strip():
        em = str(b.get("email")).strip()
        if "@" not in em or "." not in em.split("@")[-1]:
            raise ValueError("Email address format is invalid.")
        cleaned["email"] = em

    raw_aadhaar = b.get("aadhaar_number") if "aadhaar_number" in b else b.get("aadhaar_last4")
    if raw_aadhaar is not None and str(raw_aadhaar).strip():
        digits = re.sub(r"\D+", "", str(raw_aadhaar))
        if len(digits) not in (4, 12):
            raise ValueError("Aadhaar must be 4 last digits or a valid 12-digit number (only last 4 digits are retained).")
        cleaned["aadhaar_last4"] = digits[-4:]
    elif "aadhaar_last4" in b or "aadhaar_number" in b:
        cleaned["aadhaar_last4"] = ""

    if "apaar_id" in b:
        ap = str(b.get("apaar_id") or "").strip()
        if ap and (len(ap) > 24 or not re.match(r"^[A-Za-z0-9-]+$", ap)):
            raise ValueError("APAAR ID may contain only alphanumeric characters or hyphens (max 24).")
        cleaned["apaar_id"] = ap

    if "record_state" in b:
        rs = str(b.get("record_state") or "CONFIRMED").strip().upper()
        if rs not in ("DRAFT", "PENDING", "CONFIRMED", "REJECTED"):
            raise ValueError("record_state must be DRAFT, PENDING, CONFIRMED, or REJECTED.")
        cleaned["record_state"] = rs

    if "admission_date" in b and str(b.get("admission_date") or "").strip():
        ad = str(b.get("admission_date")).strip()
        try:
            datetime.date.fromisoformat(ad)
        except ValueError:
            raise ValueError("Date of Admission must be a valid YYYY-MM-DD date.")
        cleaned["admission_date"] = ad

    return cleaned


def _build_list_where(
    session_id,
    class_id=None,
    section_id=None,
    status=None,
    q=None,
    *,
    include_archived: bool = False,
    record_state: str | None = None,
    gender: str | None = None,
    stream: str | None = None,
):
    where = ["1=1"]
    args = []
    if not include_archived:
        where.append("COALESCE(p.is_archived, 0) = 0")
    if session_id:
        where.append("e.session_id = ?")
        args.append(int(session_id))
    if class_id:
        where.append("e.class_id = ?")
        args.append(int(class_id))
    if section_id:
        where.append("e.section_id = ?")
        args.append(int(section_id))
    if status:
        where.append("e.enrolment_status = ?")
        args.append(str(status).strip().upper())
    if record_state:
        where.append("COALESCE(p.record_state, 'CONFIRMED') = ?")
        args.append(str(record_state).strip().upper())
    if gender:
        g_norm = str(gender).strip().lower()
        if g_norm in ("f", "female"):
            where.append("LOWER(p.gender) IN ('f', 'female')")
        elif g_norm in ("m", "male"):
            where.append("LOWER(p.gender) IN ('m', 'male')")
        else:
            where.append("LOWER(p.gender) NOT IN ('f', 'female', 'm', 'male')")
    if stream:
        where.append("LOWER(COALESCE(e.stream, '')) = LOWER(?)")
        args.append(str(stream).strip())
    if q:
        pat = f"%{str(q).strip()}%"
        where.append(
            "(p.full_name LIKE ? OR COALESCE(p.full_name_as,'') LIKE ? OR p.student_uid LIKE ? "
            "OR COALESCE(p.registration_no,'') LIKE ? OR e.roll_no LIKE ? OR COALESCE(p.phone,'') LIKE ?)"
        )
        args.extend([pat, pat, pat, pat, pat, pat])
    return " AND ".join(where), args


def list_students(
    conn: sqlite3.Connection,
    *,
    session_id=None,
    class_id=None,
    section_id=None,
    status=None,
    q=None,
    page: int = 1,
    page_size: int = 50,
    sort_by: str | None = None,
    sort_dir: str | None = None,
    include_archived: bool = False,
    record_state: str | None = None,
    gender: str | None = None,
    stream: str | None = None,
    actor_user: dict | None = None,
) -> dict:
    md.ensure_master_schema(conn)
    if not session_id:
        act = admin_modules.get_active_session(conn)
        session_id = act["id"] if act else None

    page = max(1, int(page or 1))
    page_size = max(1, min(200, int(page_size or 50)))
    where_sql, args = _build_list_where(
        session_id,
        class_id,
        section_id,
        status,
        q,
        include_archived=bool(include_archived),
        record_state=record_state,
        gender=gender,
        stream=stream,
    )

    s_dir = "DESC" if str(sort_dir or "").upper() == "DESC" else "ASC"
    sort_map = {
        "name": f"p.full_name {s_dir}, p.id {s_dir}",
        "uid": f"p.student_uid {s_dir}",
        "admission_date": f"COALESCE(NULLIF(p.admission_date,''), p.created_at) {s_dir}, p.id DESC",
        "status": f"e.enrolment_status {s_dir}, c.id ASC, CAST(e.roll_no AS INTEGER) ASC",
        "roll": f"c.id ASC, s.name ASC, CAST(e.roll_no AS INTEGER) {s_dir}, e.roll_no {s_dir}",
    }
    order_sql = sort_map.get(str(sort_by or "roll").lower(), sort_map["roll"])

    base_from = """
        FROM erp_student_enrolments e
        JOIN erp_student_profiles p ON p.id = e.student_id
        JOIN sections s ON s.id = e.section_id
        JOIN classes c ON c.id = e.class_id
        JOIN academic_sessions acs ON acs.id = e.session_id
    """
    total = conn.execute(f"SELECT COUNT(*) {base_from} WHERE {where_sql}", args).fetchone()[0]
    offset = (page - 1) * page_size
    items = [
        _mask_sensitive_student_fields(dict(r), actor_user, include_full_if_privileged=False)
        for r in conn.execute(
            f"""SELECT p.id AS student_id, p.student_uid, p.registration_no, p.full_name, p.full_name_as, p.dob,
                       p.gender, p.category, p.medium, p.phone, p.email, p.status AS profile_status,
                       p.record_state, p.is_archived, p.admission_date, p.aadhaar_last4, p.apaar_id, p.samagra_id,
                       p.tc_number, p.photo_doc_id, p.doc_checklist_json,
                       e.id AS enrolment_id, e.session_id, acs.session_name,
                       e.class_id, c.name AS class_name, e.section_id, s.name AS section_name,
                       c.name || ' - ' || s.name AS section_label,
                       e.roll_no, e.stream, e.elective_subjects, e.enrolment_status,
                       (SELECT g.full_name FROM erp_student_guardians sg JOIN erp_guardians g ON g.id=sg.guardian_id
                        WHERE sg.student_id=p.id ORDER BY sg.is_primary DESC, sg.id ASC LIMIT 1) AS guardian_name,
                       (SELECT g.phone FROM erp_student_guardians sg JOIN erp_guardians g ON g.id=sg.guardian_id
                        WHERE sg.student_id=p.id ORDER BY sg.is_primary DESC, sg.id ASC LIMIT 1) AS guardian_phone
                {base_from}
                WHERE {where_sql}
                ORDER BY {order_sql}
                LIMIT ? OFFSET ?""",
            args + [page_size, offset],
        ).fetchall()
    ]

    sum_row = conn.execute(
        f"""SELECT COUNT(*) AS total,
                   SUM(CASE WHEN LOWER(p.gender) IN ('f','female') THEN 1 ELSE 0 END) AS female_count,
                   SUM(CASE WHEN LOWER(p.gender) IN ('m','male') THEN 1 ELSE 0 END) AS male_count,
                   SUM(CASE WHEN e.enrolment_status='ACTIVE' THEN 1 ELSE 0 END) AS active_count,
                   SUM(CASE WHEN e.enrolment_status='PROMOTED' THEN 1 ELSE 0 END) AS promoted_count,
                   SUM(CASE WHEN e.enrolment_status IN ('TRANSFERRED','WITHDRAWN') THEN 1 ELSE 0 END) AS exit_count
            {base_from} WHERE {where_sql}""",
        args,
    ).fetchone()

    return {
        "session_id": session_id,
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "summary": dict(sum_row) if sum_row else {},
    }


def get_student_detail(conn: sqlite3.Connection, student_id: int, *, actor_user: dict | None = None) -> dict:
    md.ensure_master_schema(conn)
    prof = conn.execute("SELECT * FROM erp_student_profiles WHERE id=?", (int(student_id),)).fetchone()
    if not prof:
        raise LookupError("Student profile not found.")
    prof_dict = _mask_sensitive_student_fields(dict(prof), actor_user, include_full_if_privileged=True)
    prof_dict["doc_checklist"] = _norm_checklist(prof_dict.get("doc_checklist_json"))

    guardians = [
        dict(r)
        for r in conn.execute(
            """SELECT g.*, sg.relation AS link_relation, sg.is_primary, sg.is_verified
               FROM erp_student_guardians sg
               JOIN erp_guardians g ON g.id = sg.guardian_id
               WHERE sg.student_id=?
               ORDER BY sg.is_primary DESC, sg.id ASC""",
            (int(student_id),),
        ).fetchall()
    ]

    enrolments = [
        dict(r)
        for r in conn.execute(
            """SELECT e.*, acs.session_name, acs.is_active AS session_is_active,
                      c.name AS class_name, s.name AS section_name,
                      c.name || ' - ' || s.name AS section_label
               FROM erp_student_enrolments e
               JOIN academic_sessions acs ON acs.id = e.session_id
               JOIN classes c ON c.id = e.class_id
               JOIN sections s ON s.id = e.section_id
               WHERE e.student_id=?
               ORDER BY acs.start_date DESC, e.id DESC""",
            (int(student_id),),
        ).fetchall()
    ]

    documents = [
        dict(r)
        for r in conn.execute(
            """SELECT id, module_code, entity_type, entity_id, original_name, mime_type, size_bytes, sha256, created_at
               FROM erp_documents
               WHERE entity_type='student' AND entity_id=? AND is_deleted=0
               ORDER BY id DESC""",
            (str(int(student_id)),),
        ).fetchall()
    ]

    attendance_summary = {"total_days": 0, "present": 0, "absent": 0, "late": 0, "on_leave": 0, "pct": None, "recent": [], "corrections": []}
    if _table_exists(conn, "erp_student_attendance"):
        agg = conn.execute(
            """SELECT COUNT(*) AS total_days,
                      SUM(CASE WHEN status='PRESENT' THEN 1 ELSE 0 END) AS present,
                      SUM(CASE WHEN status='ABSENT' THEN 1 ELSE 0 END) AS absent,
                      SUM(CASE WHEN status='LATE' THEN 1 ELSE 0 END) AS late,
                      SUM(CASE WHEN status IN ('ON_LEAVE','EXCUSED') THEN 1 ELSE 0 END) AS on_leave
               FROM erp_student_attendance WHERE student_id=?""",
            (int(student_id),),
        ).fetchone()
        tot_d = int(agg["total_days"] or 0)
        pres = int(agg["present"] or 0) + int(agg["late"] or 0)
        attendance_summary = {
            "total_days": tot_d,
            "present": int(agg["present"] or 0),
            "absent": int(agg["absent"] or 0),
            "late": int(agg["late"] or 0),
            "on_leave": int(agg["on_leave"] or 0),
            "pct": round((pres / tot_d) * 100.0, 1) if tot_d else None,
            "recent": [
                dict(r)
                for r in conn.execute(
                    "SELECT att_date, status, remarks, marked_by FROM erp_student_attendance WHERE student_id=? ORDER BY att_date DESC LIMIT 20",
                    (int(student_id),),
                ).fetchall()
            ],
            "corrections": [
                dict(r)
                for r in conn.execute(
                    """SELECT c.att_date, c.old_status, c.new_status, c.reason, c.corrected_by, c.created_at
                       FROM erp_attendance_corrections c
                       JOIN erp_student_enrolments e ON e.id = c.enrolment_id
                       WHERE e.student_id=? ORDER BY c.id DESC LIMIT 15""",
                    (int(student_id),),
                ).fetchall()
            ] if _table_exists(conn, "erp_attendance_corrections") else [],
        }

    exam_results = []
    if _table_exists(conn, "erp_exam_marks") and _table_exists(conn, "erp_exams"):
        exam_results = [
            dict(r)
            for r in conn.execute(
                """SELECT ex.exam_name, ex.exam_type, ex.status AS exam_status, sub.name AS subject_name,
                          m.theory_marks, m.practical_marks, m.internal_marks, m.total_marks,
                          es.max_total, m.grade, m.passed, m.status AS mark_status
                   FROM erp_exam_marks m
                   JOIN erp_exams ex ON ex.id = m.exam_id
                   JOIN erp_exam_subjects es ON es.id = m.exam_subject_id
                   JOIN subjects sub ON sub.id = es.subject_id
                   WHERE m.student_id=?
                   ORDER BY ex.id DESC, sub.name ASC""",
                (int(student_id),),
            ).fetchall()
        ]

    certificates = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM erp_certificate_requests WHERE student_id=? ORDER BY id DESC",
            (int(student_id),),
        ).fetchall()
    ]

    timeline = []
    if _table_exists(conn, "erp_audit_logs"):
        timeline = [
            dict(r)
            for r in conn.execute(
                """SELECT created_at, action, actor_username, summary, reason
                   FROM erp_audit_logs
                   WHERE module_code='students' AND entity_id=?
                   ORDER BY id DESC LIMIT 25""",
                (str(int(student_id)),),
            ).fetchall()
        ]

    return {
        "profile": prof_dict,
        "guardians": guardians,
        "enrolments": enrolments,
        "documents": documents,
        "attendance_summary": attendance_summary,
        "exam_results": exam_results,
        "certificates": certificates,
        "timeline": timeline,
    }


def _upsert_primary_guardian(conn: sqlite3.Connection, student_id: int, body: dict) -> None:
    gname = str(body.get("guardian_name") or "").strip()
    gphone = str(body.get("guardian_phone") or body.get("phone") or "").strip()
    grel = str(body.get("guardian_relation") or "Guardian").strip() or "Guardian"
    gocc = str(body.get("guardian_occupation") or "").strip()
    gaddr = str(body.get("address") or "").strip()
    if not gname:
        return
    link = conn.execute(
        "SELECT guardian_id FROM erp_student_guardians WHERE student_id=? ORDER BY is_primary DESC, id ASC LIMIT 1",
        (student_id,),
    ).fetchone()
    if link:
        conn.execute(
            "UPDATE erp_guardians SET full_name=?, relation=?, phone=?, occupation=?, address=? WHERE id=?",
            (gname, grel, gphone, gocc, gaddr, link["guardian_id"]),
        )
        conn.execute(
            "UPDATE erp_student_guardians SET relation=? WHERE student_id=? AND guardian_id=?",
            (grel, student_id, link["guardian_id"]),
        )
    else:
        gcur = conn.execute(
            "INSERT INTO erp_guardians (full_name, relation, phone, occupation, address) VALUES (?,?,?,?,?)",
            (gname, grel, gphone, gocc, gaddr),
        )
        conn.execute(
            "INSERT INTO erp_student_guardians (student_id, guardian_id, relation, is_primary, is_verified) VALUES (?,?,?,1,0)",
            (student_id, gcur.lastrowid, grel),
        )


def create_student_admission(conn: sqlite3.Connection, body: dict, actor_user: dict, ip: str = "") -> dict:
    """ERP-001: Create permanent student profile + initial academic-session enrolment."""
    md.ensure_master_schema(conn)
    b = body or {}
    full_name = str(b.get("full_name") or "").strip()
    roll_no = str(b.get("roll_no") or "").strip()
    section_id = b.get("section_id")
    session_id = b.get("session_id")
    reg_no = str(b.get("registration_no") or "").strip() or None
    dob = str(b.get("dob") or "").strip()
    gender = str(b.get("gender") or "Female").strip() or "Female"
    gphone = str(b.get("guardian_phone") or b.get("phone") or "").strip()

    if not full_name or len(full_name) < 2 or len(full_name) > 120:
        raise ValueError("Student full name is required (2–120 characters).")
    if not section_id:
        raise ValueError("Class & Section is required.")
    if not roll_no or len(roll_no) > 24:
        raise ValueError("Roll number is required (max 24 characters).")

    if not session_id:
        act = admin_modules.get_active_session(conn)
        if not act:
            raise ValueError("No active academic session configured.")
        session_id = act["id"]
    else:
        session_id = int(session_id)

    sec = conn.execute(
        "SELECT s.id, s.class_id, s.stream, c.name AS class_name FROM sections s JOIN classes c ON c.id=s.class_id WHERE s.id=?",
        (int(section_id),),
    ).fetchone()
    if not sec:
        raise LookupError("Selected section does not exist.")

    dups = detect_duplicates(
        conn,
        full_name=full_name,
        dob=dob,
        registration_no=reg_no or "",
        guardian_phone=gphone,
        session_id=session_id,
        section_id=sec["id"],
        roll_no=roll_no,
    )
    hard = [d for d in dups if d["severity"] == "HARD"]
    if hard:
        raise DuplicateStudentError(hard[0]["message"], dups)
    if dups and not b.get("allow_probable_duplicate"):
        raise DuplicateStudentError(dups[0]["message"], dups)

    cleaned = _validate_student_fields(b)
    uid = _next_student_uid(conn)
    checklist = json.dumps(_norm_checklist(b.get("doc_checklist")))
    adm_date = cleaned.get("admission_date") or str(b.get("admission_date") or datetime.date.today().isoformat()).strip()
    rec_state = cleaned.get("record_state", "CONFIRMED")

    pcur = conn.execute(
        """INSERT INTO erp_student_profiles (
               student_uid, registration_no, full_name, full_name_as, dob, gender, blood_group,
               category, religion, nationality, mother_tongue, aadhaar_last4, apaar_id, samagra_id,
               phone, emergency_contact, email, address, permanent_address, village_town,
               post_office, police_station, district, state, pin_code,
               father_name, father_occupation, mother_name, mother_occupation,
               previous_school, previous_class, previous_adm_no,
               admission_date, admission_class, medium, remarks, record_state,
               doc_checklist_json, status, created_by, updated_by
           ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?, 'ACTIVE', ?,?)""",
        (
            uid,
            reg_no,
            full_name,
            str(b.get("full_name_as") or "").strip(),
            cleaned.get("dob", dob),
            gender,
            str(b.get("blood_group") or "").strip(),
            str(b.get("category") or "").strip(),
            str(b.get("religion") or "").strip(),
            str(b.get("nationality") or "Indian").strip(),
            str(b.get("mother_tongue") or "").strip(),
            cleaned.get("aadhaar_last4", str(b.get("aadhaar_last4") or "").strip()[:4]),
            cleaned.get("apaar_id", str(b.get("apaar_id") or "").strip()),
            str(b.get("samagra_id") or "").strip()[:24],
            cleaned.get("phone", str(b.get("phone") or gphone).strip()),
            cleaned.get("emergency_contact", str(b.get("emergency_contact") or "").strip()),
            cleaned.get("email", str(b.get("email") or "").strip()),
            str(b.get("address") or "").strip(),
            str(b.get("permanent_address") or "").strip(),
            str(b.get("village_town") or "").strip(),
            str(b.get("post_office") or "").strip(),
            str(b.get("police_station") or "").strip(),
            str(b.get("district") or "").strip(),
            str(b.get("state") or "Assam").strip(),
            cleaned.get("pin_code", str(b.get("pin_code") or "").strip()),
            str(b.get("father_name") or "").strip(),
            str(b.get("father_occupation") or "").strip(),
            str(b.get("mother_name") or "").strip(),
            str(b.get("mother_occupation") or "").strip(),
            str(b.get("previous_school") or "").strip(),
            str(b.get("previous_class") or "").strip(),
            str(b.get("previous_adm_no") or "").strip(),
            adm_date,
            str(b.get("admission_class") or sec["class_name"]).strip(),
            str(b.get("medium") or "Assamese").strip(),
            str(b.get("remarks") or "").strip(),
            rec_state,
            checklist,
            actor_user["id"] if actor_user else None,
            actor_user["id"] if actor_user else None,
        ),
    )
    student_id = pcur.lastrowid
    _upsert_primary_guardian(conn, student_id, b)
    if b.get("guardian_consent_accepted") in (True, 1, "1", "true", "on"):
        from . import compliance as comp
        g_name = str(b.get("guardian_consent_name") or b.get("guardian_name") or b.get("father_name") or "Parent/Guardian").strip()
        g_rel = str(b.get("guardian_consent_relation") or b.get("guardian_relation") or "Guardian").strip()
        comp.record_consent(
            conn,
            subject_type="STUDENT_GUARDIAN",
            subject_ref=uid,
            student_id=student_id,
            guardian_name=g_name,
            guardian_relation=g_rel,
            purpose_code="STUDENT_PORTAL_DATA_PROCESSING",
            purpose_label="Parent/Guardian Consent for Minor Student Academic & Portal Records",
            consent_text=str(b.get("guardian_consent_text") or "As Parent/Guardian, I have read the Privacy Policy and authorise school administration and optional digital portal processing for this student."),
            accepted=True,
            actor_user=actor_user,
            ip=ip,
        )

    conn.execute(
        """INSERT INTO erp_student_enrolments (
               student_id, session_id, class_id, section_id, roll_no, stream,
               elective_subjects, enrolment_status, remarks
           ) VALUES (?,?,?,?,?,?,?, 'ACTIVE', ?)""",
        (
            student_id,
            session_id,
            sec["class_id"],
            sec["id"],
            roll_no,
            str(b.get("stream") or sec["stream"] or "").strip(),
            str(b.get("elective_subjects") or "").strip(),
            str(b.get("remarks") or "Initial admission").strip(),
        ),
    )

    detail = get_student_detail(conn, student_id, actor_user=actor_user)
    ef.log_audit(
        conn, user=actor_user, module_code="students", action="STUDENT_ADMISSION",
        entity_type="erp_student_profiles", entity_id=str(student_id),
        summary=f"Admitted {full_name} ({uid}) into {sec['class_name']} Roll {roll_no} [{rec_state}]",
        after={"student_uid": uid, "section_id": sec["id"], "roll_no": roll_no, "record_state": rec_state},
        ip=ip,
    )
    return detail


def update_student_profile(conn: sqlite3.Connection, student_id: int, body: dict, actor_user: dict, ip: str = "") -> dict:
    md.ensure_master_schema(conn)
    sid = int(student_id)
    prev_raw = conn.execute("SELECT * FROM erp_student_profiles WHERE id=?", (sid,)).fetchone()
    if not prev_raw:
        raise LookupError("Student profile not found.")
    prev = dict(prev_raw)
    before = get_student_detail(conn, sid, actor_user=actor_user)
    b = body or {}
    cleaned = _validate_student_fields(b, is_update=True)

    full_name = str(b.get("full_name") or prev["full_name"]).strip()
    if not full_name:
        raise ValueError("Student full name cannot be empty.")
    reg_no = b.get("registration_no", prev["registration_no"])
    reg_no = str(reg_no).strip() or None if reg_no is not None else None
    dob = cleaned.get("dob", str(b.get("dob", prev["dob"]) or "").strip())

    dups = detect_duplicates(
        conn, full_name=full_name, dob=dob, registration_no=reg_no or "", exclude_student_id=sid,
    )
    hard = [d for d in dups if d["severity"] == "HARD"]
    if hard:
        raise DuplicateStudentError(hard[0]["message"], dups)

    checklist = _norm_checklist(b["doc_checklist"]) if "doc_checklist" in b else before["profile"]["doc_checklist"]
    rec_state = cleaned.get("record_state", str(b.get("record_state", prev.get("record_state") or "CONFIRMED")).strip().upper())
    conn.execute(
        """UPDATE erp_student_profiles SET
               registration_no=?, full_name=?, full_name_as=?, dob=?, gender=?, blood_group=?,
               category=?, religion=?, nationality=?, mother_tongue=?, aadhaar_last4=?, apaar_id=?, samagra_id=?,
               phone=?, emergency_contact=?, email=?, address=?, permanent_address=?, village_town=?,
               post_office=?, police_station=?, district=?, state=?, pin_code=?,
               father_name=?, father_occupation=?, mother_name=?, mother_occupation=?,
               previous_school=?, previous_class=?, previous_adm_no=?,
               admission_date=?, medium=?, remarks=?, record_state=?, rejection_reason=?,
               doc_checklist_json=?, updated_by=?, updated_at=CURRENT_TIMESTAMP
           WHERE id=?""",
        (
            reg_no,
            full_name,
            str(b.get("full_name_as", prev.get("full_name_as") or "")).strip(),
            dob,
            str(b.get("gender", prev["gender"]) or "Female").strip(),
            str(b.get("blood_group", prev["blood_group"]) or "").strip(),
            str(b.get("category", prev["category"]) or "").strip(),
            str(b.get("religion", prev["religion"]) or "").strip(),
            str(b.get("nationality", prev.get("nationality") or "Indian")).strip(),
            str(b.get("mother_tongue", prev.get("mother_tongue") or "")).strip(),
            cleaned.get("aadhaar_last4", prev.get("aadhaar_last4") or ""),
            cleaned.get("apaar_id", prev.get("apaar_id") or ""),
            str(b.get("samagra_id", prev.get("samagra_id") or "")).strip()[:24],
            cleaned.get("phone", str(b.get("phone", prev["phone"]) or "").strip()),
            cleaned.get("emergency_contact", str(b.get("emergency_contact", prev.get("emergency_contact") or "")).strip()),
            cleaned.get("email", str(b.get("email", prev["email"]) or "").strip()),
            str(b.get("address", prev["address"]) or "").strip(),
            str(b.get("permanent_address", prev.get("permanent_address") or "")).strip(),
            str(b.get("village_town", prev.get("village_town") or "")).strip(),
            str(b.get("post_office", prev.get("post_office") or "")).strip(),
            str(b.get("police_station", prev.get("police_station") or "")).strip(),
            str(b.get("district", prev.get("district") or "")).strip(),
            str(b.get("state", prev.get("state") or "Assam")).strip(),
            cleaned.get("pin_code", str(b.get("pin_code", prev.get("pin_code") or "")).strip()),
            str(b.get("father_name", prev.get("father_name") or "")).strip(),
            str(b.get("father_occupation", prev.get("father_occupation") or "")).strip(),
            str(b.get("mother_name", prev.get("mother_name") or "")).strip(),
            str(b.get("mother_occupation", prev.get("mother_occupation") or "")).strip(),
            str(b.get("previous_school", prev["previous_school"]) or "").strip(),
            str(b.get("previous_class", prev.get("previous_class") or "")).strip(),
            str(b.get("previous_adm_no", prev.get("previous_adm_no") or "")).strip(),
            cleaned.get("admission_date", str(b.get("admission_date", prev.get("admission_date") or "")).strip()),
            str(b.get("medium", prev.get("medium") or "Assamese")).strip(),
            str(b.get("remarks", prev.get("remarks") or "")).strip(),
            rec_state,
            str(b.get("rejection_reason", prev.get("rejection_reason") or "")).strip(),
            json.dumps(checklist),
            actor_user["id"] if actor_user else None,
            sid,
        ),
    )
    if "guardian_name" in b or "guardian_phone" in b:
        _upsert_primary_guardian(conn, sid, b)

    # Optionally update current active enrolment metadata
    if any(k in b for k in ("section_id", "roll_no", "elective_subjects", "stream")):
        act_enrol = conn.execute(
            "SELECT * FROM erp_student_enrolments WHERE student_id=? AND enrolment_status='ACTIVE' ORDER BY id DESC LIMIT 1",
            (sid,),
        ).fetchone()
        if act_enrol:
            sess_row = conn.execute("SELECT status FROM academic_sessions WHERE id=?", (act_enrol["session_id"],)).fetchone()
            if sess_row and sess_row["status"] == "ARCHIVED":
                raise ValueError("Cannot modify enrolment in an archived academic session.")
            new_sec_id = int(b.get("section_id") or act_enrol["section_id"])
            sec = conn.execute("SELECT id, class_id FROM sections WHERE id=?", (new_sec_id,)).fetchone()
            if not sec:
                raise LookupError("Target section not found.")
            new_roll = str(b.get("roll_no") or act_enrol["roll_no"]).strip()
            conflict = conn.execute(
                "SELECT student_id FROM erp_student_enrolments WHERE session_id=? AND section_id=? AND LOWER(roll_no)=LOWER(?) AND id != ?",
                (act_enrol["session_id"], new_sec_id, new_roll, act_enrol["id"]),
            ).fetchone()
            if conflict:
                raise DuplicateStudentError(f"Roll No '{new_roll}' is already assigned in that section.", [])
            conn.execute(
                """UPDATE erp_student_enrolments
                   SET class_id=?, section_id=?, roll_no=?, stream=?, elective_subjects=?, updated_at=CURRENT_TIMESTAMP
                   WHERE id=?""",
                (
                    sec["class_id"],
                    new_sec_id,
                    new_roll,
                    str(b.get("stream", act_enrol["stream"]) or "").strip(),
                    str(b.get("elective_subjects", act_enrol["elective_subjects"]) or "").strip(),
                    act_enrol["id"],
                ),
            )

    after = get_student_detail(conn, sid, actor_user=actor_user)
    if b.get("guardian_consent_accepted") in (True, 1, "1", "true", "on"):
        from . import compliance as comp
        g_name = str(b.get("guardian_consent_name") or b.get("guardian_name") or "Parent/Guardian").strip()
        g_rel = str(b.get("guardian_consent_relation") or b.get("guardian_relation") or "Guardian").strip()
        comp.record_consent(
            conn,
            subject_type="STUDENT_GUARDIAN",
            subject_ref=after["profile"]["student_uid"],
            student_id=sid,
            guardian_name=g_name,
            guardian_relation=g_rel,
            purpose_code="STUDENT_PORTAL_DATA_PROCESSING",
            purpose_label="Parent/Guardian Consent for Minor Student Academic & Portal Records",
            consent_text=str(b.get("guardian_consent_text") or "As Parent/Guardian, I have read the Privacy Policy and authorise school administration and optional digital portal processing for this student."),
            accepted=True,
            actor_user=actor_user,
            ip=ip,
        )
    ef.log_audit(
        conn, user=actor_user, module_code="students", action="STUDENT_UPDATE",
        entity_type="erp_student_profiles", entity_id=str(sid),
        summary=f"Updated student {after['profile']['full_name']} ({after['profile']['student_uid']})",
        before={"full_name": before["profile"]["full_name"], "registration_no": before["profile"]["registration_no"]},
        after={"full_name": after["profile"]["full_name"], "registration_no": after["profile"]["registration_no"]},
        ip=ip,
    )
    return after


def promote_students(conn: sqlite3.Connection, body: dict, actor_user: dict, ip: str = "") -> dict:
    """ERP-003: Promote students to target session/section while preserving all previous session history."""
    md.ensure_master_schema(conn)
    b = body or {}
    student_ids = [int(x) for x in (b.get("student_ids") or [])]
    if not student_ids:
        raise ValueError("Please select at least one student to promote.")
    target_session_id = b.get("target_session_id")
    target_section_id = b.get("target_section_id")
    if not target_session_id or not target_section_id:
        raise ValueError("Target academic session and target class/section are required.")
    target_session_id = int(target_session_id)
    target_section_id = int(target_section_id)
    source_session_id = int(b["source_session_id"]) if b.get("source_session_id") else None
    roll_no_map = b.get("roll_no_map") or {}
    remarks = str(b.get("remarks") or "Promoted to next academic session").strip()

    tsess = conn.execute("SELECT * FROM academic_sessions WHERE id=?", (target_session_id,)).fetchone()
    if not tsess:
        raise LookupError("Target academic session not found.")
    if tsess["status"] == "ARCHIVED":
        raise ValueError("Cannot promote or enrol students into an archived academic session.")
    outcome = str(b.get("outcome") or "PROMOTED").strip().upper()
    if outcome not in ("PROMOTED", "DETAINED"):
        raise ValueError("outcome must be PROMOTED or DETAINED.")
    if outcome == "DETAINED" and "detain" not in remarks.lower() and "repeat" not in remarks.lower():
        remarks = f"Detained / Repeat: {remarks}".strip()
    src_new_status = "COMPLETED" if outcome == "DETAINED" else "PROMOTED"
    tsec = conn.execute(
        "SELECT s.id, s.class_id, s.stream, c.name AS class_name, s.name AS section_name FROM sections s JOIN classes c ON c.id=s.class_id WHERE s.id=?",
        (target_section_id,),
    ).fetchone()
    if not tsec:
        raise LookupError("Target section not found.")

    used_rolls = {
        str(r[0]).strip().lower()
        for r in conn.execute(
            "SELECT roll_no FROM erp_student_enrolments WHERE session_id=? AND section_id=?",
            (target_session_id, target_section_id),
        ).fetchall()
    }
    numeric_rolls = [int(r) for r in used_rolls if r.isdigit()]
    next_roll = (max(numeric_rolls) + 1) if numeric_rolls else 1

    promoted = []
    skipped = []
    for sid in student_ids:
        if source_session_id:
            src = conn.execute(
                "SELECT * FROM erp_student_enrolments WHERE student_id=? AND session_id=?",
                (sid, source_session_id),
            ).fetchone()
        else:
            src = conn.execute(
                "SELECT * FROM erp_student_enrolments WHERE student_id=? AND enrolment_status='ACTIVE' ORDER BY id DESC LIMIT 1",
                (sid,),
            ).fetchone()
        if not src:
            skipped.append({"student_id": sid, "reason": "No eligible active enrolment found"})
            continue
        if src["session_id"] == target_session_id:
            skipped.append({"student_id": sid, "reason": "Source and target session cannot be the same"})
            continue
        already = conn.execute(
            "SELECT id FROM erp_student_enrolments WHERE student_id=? AND session_id=?",
            (sid, target_session_id),
        ).fetchone()
        if already:
            skipped.append({"student_id": sid, "reason": "Student already enrolled in target session"})
            continue

        assigned_roll = str(roll_no_map.get(str(sid)) or "").strip()
        if not assigned_roll:
            while str(next_roll) in used_rolls:
                next_roll += 1
            assigned_roll = str(next_roll)
            next_roll += 1
        elif assigned_roll.lower() in used_rolls:
            raise DuplicateStudentError(f"Roll No '{assigned_roll}' is already used in target section.", [])
        used_rolls.add(assigned_roll.lower())

        conn.execute(
            "UPDATE erp_student_enrolments SET enrolment_status=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (src_new_status, src["id"]),
        )
        cur = conn.execute(
            """INSERT INTO erp_student_enrolments (
                   student_id, session_id, class_id, section_id, roll_no, stream,
                   elective_subjects, enrolment_status, promoted_from_enrolment_id, remarks
               ) VALUES (?,?,?,?,?,?,?, 'ACTIVE', ?, ?)""",
            (
                sid,
                target_session_id,
                tsec["class_id"],
                target_section_id,
                assigned_roll,
                tsec["stream"] or src["stream"] or "",
                src["elective_subjects"] or "",
                src["id"],
                remarks,
            ),
        )
        promoted.append({
            "student_id": sid,
            "previous_enrolment_id": src["id"],
            "new_enrolment_id": cur.lastrowid,
            "roll_no": assigned_roll,
        })

    ef.log_audit(
        conn, user=actor_user, module_code="students", action="STUDENT_PROMOTE",
        entity_type="erp_student_enrolments", entity_id=f"session:{target_session_id}",
        summary=f"Promoted {len(promoted)} student(s) to {tsess['session_name']} ({tsec['class_name']} - {tsec['section_name']})",
        after={"promoted": promoted, "skipped": skipped},
        reason=remarks, ip=ip,
    )
    return {
        "ok": True,
        "promoted_count": len(promoted),
        "skipped_count": len(skipped),
        "promoted": promoted,
        "skipped": skipped,
    }


def issue_tc_or_withdraw(conn: sqlite3.Connection, student_id: int, body: dict, actor_user: dict, ip: str = "") -> dict:
    md.ensure_master_schema(conn)
    sid = int(student_id)
    prof = conn.execute("SELECT * FROM erp_student_profiles WHERE id=?", (sid,)).fetchone()
    if not prof:
        raise LookupError("Student profile not found.")
    if prof["tc_number"] and prof["status"] in ("TRANSFERRED", "WITHDRAWN"):
        raise ValueError(f"Certificate already issued ({prof['tc_number']}). Duplicate TC prevented.")
    b = body or {}
    action = str(b.get("action") or "TRANSFERRED").strip().upper()
    if action not in ("TRANSFERRED", "WITHDRAWN"):
        raise ValueError("Action must be 'TRANSFERRED' or 'WITHDRAWN'.")
    tc_date = str(b.get("tc_date") or datetime.date.today().isoformat()).strip()
    tc_reason = str(b.get("tc_reason") or "").strip()
    if len(tc_reason) < 3:
        raise ValueError("Reason for transfer/withdrawal (at least 3 characters) is required.")
    tc_number = str(b.get("tc_number") or "").strip() or _next_tc_number(conn)

    conn.execute(
        """UPDATE erp_student_profiles
           SET status=?, tc_number=?, tc_date=?, tc_reason=?, updated_at=CURRENT_TIMESTAMP
           WHERE id=?""",
        (action, tc_number, tc_date, tc_reason, sid),
    )
    conn.execute(
        """UPDATE erp_student_enrolments
           SET enrolment_status=?, remarks=?, updated_at=CURRENT_TIMESTAMP
           WHERE student_id=? AND enrolment_status='ACTIVE'""",
        (action, f"{action} ({tc_number}): {tc_reason}", sid),
    )
    ef.log_audit(
        conn, user=actor_user, module_code="students", action="STUDENT_TC_ISSUED",
        entity_type="erp_student_profiles", entity_id=str(sid),
        summary=f"Issued {action} ({tc_number}) for {prof['full_name']} ({prof['student_uid']})",
        before={"status": prof["status"]},
        after={"status": action, "tc_number": tc_number, "tc_date": tc_date},
        reason=tc_reason, ip=ip,
    )
    return get_student_detail(conn, sid)


# --------------------------------------------------------------------------- ERP-002 Bulk Student Excel/CSV Import
def import_students_bulk(
    conn: sqlite3.Connection,
    raw_bytes: bytes,
    filename: str,
    *,
    session_id=None,
    default_section_id=None,
    commit: bool = False,
    duplicate_strategy: str = "skip",
    actor_user=None,
    ip: str = "",
) -> dict:
    md.ensure_master_schema(conn)
    if not session_id:
        act = admin_modules.get_active_session(conn)
        session_id = act["id"] if act else None
    else:
        session_id = int(session_id)

    fn = (filename or "").lower()
    if fn.endswith(".xlsx"):
        table = admin_modules._read_xlsx_rows(raw_bytes)
    elif fn.endswith(".csv"):
        table = admin_modules._read_csv_rows(raw_bytes)
    else:
        raise ValueError("Unsupported file format. Please upload an .xlsx or .csv file.")

    if len(table) < 2:
        raise ValueError("Spreadsheet must contain a header row and at least one student row.")

    headers = [admin_modules._norm_header(h) for h in table[0]]
    aliases = {
        "registration_no": {"registration_no", "reg_no", "regno", "admission_no", "adm_no"},
        "roll_no": {"roll_no", "roll", "roll_number", "rollno"},
        "student_name": {"student_name", "name", "name_of_student", "full_name"},
        "class_name": {"class", "class_name", "cls"},
        "section_name": {"section", "section_name", "sec"},
        "dob": {"dob", "date_of_birth", "birth_date"},
        "gender": {"gender", "sex"},
        "category": {"category", "caste"},
        "guardian_name": {"guardian", "guardian_name", "father_name", "parent_name"},
        "relation": {"relation", "guardian_relation"},
        "phone": {"phone", "mobile", "mobile_no", "contact", "guardian_phone"},
        "email": {"email", "email_id"},
        "address": {"address"},
        "previous_school": {"previous_school", "prev_school"},
        "elective_name": {"elective", "elective_name", "elective_subjects", "optional", "stream"},
    }
    col_map = {}
    for idx, h in enumerate(headers):
        for target, keys in aliases.items():
            if h in keys and target not in col_map:
                col_map[target] = idx

    if "student_name" not in col_map or "roll_no" not in col_map:
        raise ValueError("Missing required columns: 'Roll No' and 'Student Name' must be present in the header row.")

    sec_lookup = {}
    sec_by_id = {}
    for r in conn.execute(
        "SELECT s.id, s.class_id, s.name AS sname, s.stream, cl.name AS cname FROM sections s JOIN classes cl ON cl.id=s.class_id"
    ).fetchall():
        sec_lookup[(r["cname"].strip().lower(), r["sname"].strip().lower())] = dict(r)
        sec_by_id[r["id"]] = dict(r)

    seen_file_rolls = set()
    seen_file_regs = set()
    valid_rows, duplicate_rows, invalid_rows = [], [], []

    for r_idx, row in enumerate(table[1:], start=2):
        def val(key):
            i = col_map.get(key)
            return row[i].strip() if i is not None and i < len(row) else ""

        roll = val("roll_no")
        if roll.endswith(".0") and roll[:-2].isdigit():
            roll = roll[:-2]
        name = val("student_name")
        cname = val("class_name")
        sname = val("section_name")
        reg_no = val("registration_no")
        dob = val("dob")
        phone = val("phone")

        sec_obj = None
        if cname and sname:
            sec_obj = sec_lookup.get((cname.lower(), sname.lower()))
        elif default_section_id:
            sec_obj = sec_by_id.get(int(default_section_id))

        if not roll or not name:
            invalid_rows.append({"row": r_idx, "roll_no": roll, "student_name": name, "reason": "Missing Roll No or Student Name"})
            continue
        if not sec_obj:
            invalid_rows.append({"row": r_idx, "roll_no": roll, "student_name": name, "reason": f"Unknown Class/Section ({cname} - {sname})"})
            continue

        file_roll_key = (sec_obj["id"], roll.lower())
        if file_roll_key in seen_file_rolls:
            duplicate_rows.append({
                "row": r_idx, "roll_no": roll, "student_name": name,
                "registration_no": reg_no, "source": "IN_FILE",
                "reason": "Duplicate Roll No in uploaded file",
            })
            continue
        seen_file_rolls.add(file_roll_key)

        if reg_no:
            if reg_no.lower() in seen_file_regs:
                duplicate_rows.append({
                    "row": r_idx, "roll_no": roll, "student_name": name,
                    "registration_no": reg_no, "source": "IN_FILE",
                    "reason": f"Duplicate Registration No '{reg_no}' in uploaded file",
                })
                continue
            seen_file_regs.add(reg_no.lower())

        db_dups = detect_duplicates(
            conn,
            full_name=name,
            dob=dob,
            registration_no=reg_no,
            guardian_phone=phone,
            session_id=session_id,
            section_id=sec_obj["id"],
            roll_no=roll,
        )

        rec = {
            "row": r_idx,
            "session_id": session_id,
            "section_id": sec_obj["id"],
            "class_id": sec_obj["class_id"],
            "section_label": f"{sec_obj['cname']} - {sec_obj['sname']}",
            "registration_no": reg_no,
            "roll_no": roll,
            "full_name": name,
            "dob": dob,
            "gender": val("gender") or "Female",
            "category": val("category"),
            "guardian_name": val("guardian_name"),
            "guardian_relation": val("relation") or "Guardian",
            "guardian_phone": phone,
            "email": val("email"),
            "address": val("address"),
            "previous_school": val("previous_school"),
            "elective_subjects": val("elective_name"),
            "stream": sec_obj.get("stream") or "",
        }
        if db_dups:
            duplicate_rows.append({
                **rec,
                "source": "DATABASE",
                "matched_student_id": db_dups[0]["student_id"],
                "matched_student_uid": db_dups[0]["student_uid"],
                "reason": db_dups[0]["message"],
            })
        else:
            valid_rows.append(rec)

    imported, updated, skipped_duplicates = 0, 0, 0
    strategy = (duplicate_strategy or "skip").strip().lower()
    if commit:
        for rec in valid_rows:
            create_student_admission(conn, rec, actor_user, ip=ip)
            imported += 1
        for drec in duplicate_rows:
            if drec.get("source") == "DATABASE" and strategy == "update" and drec.get("matched_student_id"):
                update_student_profile(conn, drec["matched_student_id"], drec, actor_user, ip=ip)
                updated += 1
            else:
                skipped_duplicates += 1
        ef.log_audit(
            conn, user=actor_user, module_code="students", action="STUDENT_BULK_IMPORT",
            entity_type="erp_student_profiles", entity_id=f"session:{session_id}",
            summary=f"Bulk import ({filename}): {imported} imported, {updated} updated, {skipped_duplicates} skipped",
            after={"imported": imported, "updated": updated, "skipped_duplicates": skipped_duplicates, "invalid": len(invalid_rows)},
            ip=ip,
        )

    return {
        "committed": commit,
        "session_id": session_id,
        "duplicate_strategy": strategy,
        "total_rows": len(table) - 1,
        "valid_count": len(valid_rows),
        "duplicate_count": len(duplicate_rows),
        "invalid_count": len(invalid_rows),
        "imported": imported,
        "updated": updated,
        "skipped_duplicates": skipped_duplicates,
        "valid_rows": valid_rows[:200],
        "duplicate_rows": duplicate_rows[:200],
        "invalid_rows": invalid_rows[:200],
    }


def build_erp_student_template_xlsx(conn: sqlite3.Connection) -> bytes:
    wb = Workbook()
    ws = wb.add_sheet("Students")
    st_h = wb.style(bold=True, color="FFFFFF", fill="1E3A8A", border=True, h="center")
    st_c = wb.style(border=True)
    cols = [
        "Registration No", "Roll No", "Student Name", "Class", "Section",
        "DOB", "Gender", "Category", "Guardian Name", "Relation",
        "Phone", "Email", "Address", "Previous School", "Elective",
    ]
    for ci, h in enumerate(cols, start=1):
        ws.set(1, ci, h, st_h)
        ws.widths[ci] = 18
    sec = conn.execute(
        "SELECT cl.name AS cname, s.name AS sname FROM sections s JOIN classes cl ON cl.id=s.class_id ORDER BY cl.id, s.name LIMIT 1"
    ).fetchone()
    cname = sec["cname"] if sec else "Class IX"
    sname = sec["sname"] if sec else "A"
    sample = [
        "REG-2026-001", "1", "Ankita Boruah", cname, sname,
        "2011-05-14", "Female", "General", "Ramesh Boruah", "Father",
        "9876543210", "ankita@school.edu.in", "Sivasagar", "Town Girls ME School", "Geography",
    ]
    for ci, v in enumerate(sample, start=1):
        ws.set(2, ci, v, st_c)
    return wb.to_bytes()


def export_students_xlsx(conn: sqlite3.Connection, session_id=None, section_id=None) -> bytes:
    res = list_students(conn, session_id=session_id, section_id=section_id, page=1, page_size=2000)
    wb = Workbook()
    ws = wb.add_sheet("Students")
    st_h = wb.style(bold=True, color="FFFFFF", fill="1E3A8A", border=True, h="center")
    st_c = wb.style(border=True)
    headers = [
        "Student UID", "Registration No", "Session", "Class & Section", "Roll No",
        "Student Name", "DOB", "Gender", "Category", "Guardian", "Guardian Phone",
        "Enrolment Status", "Electives",
    ]
    for ci, h in enumerate(headers, start=1):
        ws.set(1, ci, h, st_h)
        ws.widths[ci] = 18
    for ri, s in enumerate(res["items"], start=2):
        vals = [
            s["student_uid"], s["registration_no"] or "", s["session_name"], s["section_label"], s["roll_no"],
            s["full_name"], s["dob"] or "", s["gender"], s["category"] or "", s["guardian_name"] or "",
            s["guardian_phone"] or "", s["enrolment_status"], s["elective_subjects"] or "",
        ]
        for ci, v in enumerate(vals, start=1):
            ws.set(ri, ci, v, st_c)
    return wb.to_bytes()


# --------------------------------------------------------------------------- Private Document Vault
def upload_student_document(
    conn: sqlite3.Connection,
    student_id: int,
    *,
    filename: str,
    content_base64: str,
    doc_type: str = "other",
    actor_user: dict,
    ip: str = "",
) -> dict:
    md.ensure_master_schema(conn)
    sid = int(student_id)
    prof = conn.execute("SELECT * FROM erp_student_profiles WHERE id=?", (sid,)).fetchone()
    if not prof:
        raise LookupError("Student profile not found.")

    raw = us.decode_base64_upload(content_base64, max_bytes=MAX_DOC_BYTES)
    orig_name, ext, mime = us.validate_file_signature(filename, raw, allowed_exts=ALLOWED_DOC_EXTS)

    safe_tail = re.sub(r"[^A-Za-z0-9._-]+", "_", orig_name)[:64]
    rel_path = os.path.join("students", f"{sid}_{uuid.uuid4().hex[:12]}_{safe_tail}").replace("\\", "/")
    vdir = os.path.realpath(ef.vault_dir())
    dest = os.path.realpath(os.path.join(vdir, rel_path))
    if not dest.startswith(vdir + os.sep):
        raise ValueError("Invalid vault target path.")
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with open(dest, "wb") as f:
        f.write(raw)

    sha = hashlib.sha256(raw).hexdigest()
    cur = conn.execute(
        """INSERT INTO erp_documents (
               module_code, entity_type, entity_id, original_name, stored_rel_path,
               mime_type, size_bytes, sha256, uploaded_by
           ) VALUES ('students', 'student', ?, ?, ?, ?, ?, ?, ?)""",
        (str(sid), orig_name, rel_path, mime, len(raw), sha, actor_user["id"] if actor_user else None),
    )
    doc_id = cur.lastrowid

    checklist = _norm_checklist(prof["doc_checklist_json"])
    if doc_type in checklist:
        checklist[doc_type] = True
    if doc_type == "passport_photo":
        conn.execute(
            "UPDATE erp_student_profiles SET photo_doc_id=?, doc_checklist_json=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (doc_id, json.dumps(checklist), sid),
        )
    elif doc_type in checklist:
        conn.execute(
            "UPDATE erp_student_profiles SET doc_checklist_json=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (json.dumps(checklist), sid),
        )

    ef.log_audit(
        conn, user=actor_user, module_code="students", action="DOCUMENT_UPLOAD",
        entity_type="erp_documents", entity_id=str(doc_id),
        summary=f"Uploaded {doc_type} document '{orig_name}' for {prof['student_uid']}",
        after={"doc_id": doc_id, "sha256": sha, "size_bytes": len(raw)}, ip=ip,
    )
    return {
        "id": doc_id,
        "original_name": orig_name,
        "mime_type": mime,
        "size_bytes": len(raw),
        "sha256": sha,
        "doc_type": doc_type,
    }


def read_vault_document(
    conn: sqlite3.Connection,
    doc_id: int,
    *,
    expected_module: str | None = None,
    actor_user: dict | None = None,
    ip: str = "",
) -> tuple[bytes, str, str]:
    md.ensure_master_schema(conn)
    if expected_module:
        row = conn.execute(
            "SELECT * FROM erp_documents WHERE id=? AND is_deleted=0 AND module_code=?",
            (int(doc_id), str(expected_module)),
        ).fetchone()
    else:
        row = conn.execute("SELECT * FROM erp_documents WHERE id=? AND is_deleted=0", (int(doc_id),)).fetchone()
    if not row:
        raise LookupError("Document not found.")
    vdir = os.path.realpath(ef.vault_dir())
    full = os.path.realpath(os.path.join(vdir, row["stored_rel_path"]))
    if not full.startswith(vdir + os.sep) or not os.path.isfile(full):
        raise LookupError("Stored document file is missing from vault.")
    with open(full, "rb") as f:
        data = f.read()
    if actor_user:
        ef.log_audit(
            conn,
            user=actor_user,
            module_code=row["module_code"],
            action="DOCUMENT_DOWNLOAD",
            entity_type="erp_documents",
            entity_id=str(doc_id),
            summary=f"Downloaded vault document '{row['original_name']}' ({row['module_code']})",
            ip=ip,
        )
    return data, row["original_name"], row["mime_type"]


def list_tc_register(conn: sqlite3.Connection, *, search: str | None = None) -> list:
    md.ensure_master_schema(conn)
    where = ["(COALESCE(p.tc_number,'') != '' OR p.status IN ('TRANSFERRED','WITHDRAWN','ALUMNI'))"]
    args = []
    if search:
        like = f"%{str(search).strip()}%"
        where.append("(p.full_name LIKE ? OR p.student_uid LIKE ? OR p.tc_number LIKE ?)")
        args.extend([like, like, like])
    return [
        dict(r)
        for r in conn.execute(
            f"""SELECT p.*,
                       (SELECT c.name || ' - ' || s.name FROM erp_student_enrolments e JOIN classes c ON c.id=e.class_id JOIN sections s ON s.id=e.section_id WHERE e.student_id=p.id ORDER BY e.id DESC LIMIT 1) AS last_class
                FROM erp_student_profiles p
                WHERE {' AND '.join(where)}
                ORDER BY COALESCE(NULLIF(p.tc_date,''), p.updated_at) DESC, p.id DESC""",
            tuple(args),
        ).fetchall()
    ]


def export_student_certificate_pdf(conn: sqlite3.Connection, student_id: int, cert_type: str = "TC") -> tuple[bytes, str]:
    from . import admin_ops as ops
    detail = get_student_detail(conn, int(student_id))
    st = detail["profile"]
    ctype = str(cert_type or "TC").strip().upper()
    if ctype == "TC" and not st.get("tc_number") and st.get("status") not in ("TRANSFERRED", "WITHDRAWN"):
        raise ValueError("Transfer Certificate cannot be printed before authorised TC issuance.")
    enr = (detail.get("enrolments") or [{}])[0]
    g = (detail.get("guardians") or [{}])[0]
    title = "CHARACTER & BONAFIDE CERTIFICATE" if ctype == "CHARACTER" else "SCHOOL TRANSFER CERTIFICATE"
    lines = [
        (14, True, "FULESHWARI GIRLS' HIGHER SECONDARY SCHOOL, SIVASAGAR"),
        (12, True, title),
        (10, False, "------------------------------------------------------------------"),
        (10, True, f"Student UID: {st.get('student_uid','')}   |   TC No: {st.get('tc_number') or 'ACTIVE / BONAFIDE'}"),
        (10, False, f"Student Name: {st.get('full_name','')}"),
        (10, False, f"Guardian: {g.get('guardian_name','—')} ({g.get('relation','')})"),
        (10, False, f"Date of Birth: {st.get('dob') or 'Not recorded'}   |   Gender: {st.get('gender','Female')}"),
        (10, False, f"Class / Section: {enr.get('section_label','—')}   |   Roll No: {enr.get('roll_no','—')}"),
        (10, False, f"Session: {enr.get('session_name','—')}   |   Status: {st.get('status','')}"),
        (10, False, f"Issue / TC Date: {st.get('tc_date') or datetime.date.today().isoformat()}"),
        (10, False, f"Remarks / Reason: {st.get('tc_reason') or 'Good moral character and regular institutional conduct.'}"),
        (10, False, "------------------------------------------------------------------"),
        (9.5, False, "Verified by: Office Administration         Approved / Signatory: Principal"),
    ]
    safe_uid = re.sub(r"[^A-Za-z0-9_-]+", "_", st.get("student_uid") or str(student_id))
    return ops._build_pdf_bytes(lines), f"{ctype}_{safe_uid}.pdf"


def archive_or_restore_student(
    conn: sqlite3.Connection,
    student_id: int,
    action: str,
    reason: str,
    actor_user: dict,
    *,
    ip: str = "",
) -> dict:
    """Principal/Super-Admin gated soft-archive and restore of student records (no silent deletion)."""
    md.ensure_master_schema(conn)
    role = (actor_user or {}).get("role", "").lower()
    if role not in ("super_admin", "principal"):
        raise PermissionError("Only Principal or Super Administrator may archive or restore student records.")
    sid = int(student_id)
    row = conn.execute("SELECT * FROM erp_student_profiles WHERE id=?", (sid,)).fetchone()
    if not row:
        raise LookupError("Student profile not found.")
    act = str(action or "ARCHIVE").strip().upper()
    clean_reason = str(reason or "").strip()
    if act not in ("ARCHIVE", "RESTORE"):
        raise ValueError("action must be ARCHIVE or RESTORE.")
    if act == "ARCHIVE" and len(clean_reason) < 3:
        raise ValueError("A written reason (minimum 3 characters) is required to archive a student.")

    before = dict(row)
    if act == "ARCHIVE":
        conn.execute(
            """UPDATE erp_student_profiles
               SET is_archived=1, archived_by=?, archived_reason=?, updated_by=?, updated_at=CURRENT_TIMESTAMP
               WHERE id=?""",
            (actor_user.get("username", ""), clean_reason, actor_user.get("id"), sid),
        )
    else:
        conn.execute(
            """UPDATE erp_student_profiles
               SET is_archived=0, archived_by='', archived_reason='', updated_by=?, updated_at=CURRENT_TIMESTAMP
               WHERE id=?""",
            (actor_user.get("id"), sid),
        )
    after = dict(conn.execute("SELECT * FROM erp_student_profiles WHERE id=?", (sid,)).fetchone())
    ef.log_audit(
        conn,
        user=actor_user,
        module_code="students",
        action=f"STUDENT_{act}",
        entity_type="erp_student_profiles",
        entity_id=str(sid),
        summary=f"{act} student {before['full_name']} ({before['student_uid']})",
        before={"is_archived": before.get("is_archived")},
        after={"is_archived": after.get("is_archived")},
        reason=clean_reason,
        ip=ip,
    )
    conn.commit()
    return _mask_sensitive_student_fields(after, actor_user, include_full_if_privileged=True)


def bulk_update_students(conn: sqlite3.Connection, body: dict, actor_user: dict, *, ip: str = "") -> dict:
    """Safely batch-update permitted fields (category, medium, stream, elective_subjects, record_state)."""
    md.ensure_master_schema(conn)
    b = body or {}
    ids = [int(x) for x in (b.get("student_ids") or []) if str(x).isdigit()]
    if not ids:
        raise ValueError("Select at least one student to update.")
    updates_prof = {}
    if b.get("category") is not None and str(b["category"]).strip():
        updates_prof["category"] = str(b["category"]).strip()
    if b.get("medium") is not None and str(b["medium"]).strip():
        updates_prof["medium"] = str(b["medium"]).strip()
    if b.get("record_state") is not None and str(b["record_state"]).strip():
        rs = str(b["record_state"]).strip().upper()
        if rs not in ("DRAFT", "PENDING", "CONFIRMED", "REJECTED"):
            raise ValueError("Invalid record_state.")
        updates_prof["record_state"] = rs

    updates_enr = {}
    if b.get("stream") is not None:
        updates_enr["stream"] = str(b["stream"]).strip()
    if b.get("elective_subjects") is not None:
        updates_enr["elective_subjects"] = str(b["elective_subjects"]).strip()

    if not updates_prof and not updates_enr:
        raise ValueError("Provide at least one permitted field (category, medium, stream, elective_subjects, record_state) to update.")

    updated = 0
    for sid in ids:
        exists = conn.execute("SELECT id FROM erp_student_profiles WHERE id=?", (sid,)).fetchone()
        if not exists:
            continue
        if updates_prof:
            sets = ", ".join(f"{k}=?" for k in updates_prof)
            conn.execute(
                f"UPDATE erp_student_profiles SET {sets}, updated_by=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                list(updates_prof.values()) + [actor_user.get("id") if actor_user else None, sid],
            )
        if updates_enr:
            sets = ", ".join(f"{k}=?" for k in updates_enr)
            conn.execute(
                f"UPDATE erp_student_enrolments SET {sets}, updated_at=CURRENT_TIMESTAMP WHERE student_id=? AND enrolment_status='ACTIVE'",
                list(updates_enr.values()) + [sid],
            )
        updated += 1

    ef.log_audit(
        conn,
        user=actor_user,
        module_code="students",
        action="STUDENT_BULK_UPDATE",
        entity_type="erp_student_profiles",
        entity_id=",".join(str(x) for x in ids[:10]),
        summary=f"Bulk-updated {updated} student record(s): {list(updates_prof.keys()) + list(updates_enr.keys())}",
        after={"profile": updates_prof, "enrolment": updates_enr},
        ip=ip,
    )
    conn.commit()
    return {"ok": True, "updated_count": updated}


def get_student_records_dashboard(conn: sqlite3.Connection, actor_user: dict | None = None, *, session_id=None) -> dict:
    """Real database-backed summary KPIs, 5 Activity card counts, class/section & attendance summary."""
    md.ensure_master_schema(conn)
    act_sess = admin_modules.get_active_session(conn)
    sid = int(session_id) if session_id else (act_sess["id"] if act_sess else None)

    prof_agg = conn.execute(
        """SELECT COUNT(*) AS total_non_archived,
                  SUM(CASE WHEN status='ACTIVE' THEN 1 ELSE 0 END) AS active_students,
                  SUM(CASE WHEN status='TRANSFERRED' THEN 1 ELSE 0 END) AS transferred_students,
                  SUM(CASE WHEN status='WITHDRAWN' THEN 1 ELSE 0 END) AS withdrawn_students,
                  SUM(CASE WHEN status='ALUMNI' THEN 1 ELSE 0 END) AS alumni_students,
                  SUM(CASE WHEN COALESCE(record_state,'CONFIRMED') IN ('DRAFT','PENDING') THEN 1 ELSE 0 END) AS pending_admissions,
                  SUM(CASE WHEN COALESCE(tc_number,'') != '' THEN 1 ELSE 0 END) AS tc_issued_count,
                  SUM(CASE WHEN LOWER(gender) IN ('f','female') THEN 1 ELSE 0 END) AS female_count,
                  SUM(CASE WHEN LOWER(gender) IN ('m','male') THEN 1 ELSE 0 END) AS male_count,
                  SUM(CASE WHEN LOWER(gender) NOT IN ('f','female','m','male') THEN 1 ELSE 0 END) AS other_gender_count
           FROM erp_student_profiles WHERE COALESCE(is_archived,0)=0"""
    ).fetchone()
    archived_cnt = conn.execute("SELECT COUNT(*) FROM erp_student_profiles WHERE COALESCE(is_archived,0)=1").fetchone()[0]

    pending_docs = 0
    for r in conn.execute("SELECT doc_checklist_json FROM erp_student_profiles WHERE COALESCE(is_archived,0)=0 AND status='ACTIVE'").fetchall():
        ck = _norm_checklist(r["doc_checklist_json"])
        if sum(1 for v in ck.values() if v) < 4:
            pending_docs += 1

    total_enrolled = 0
    class_wise = []
    section_wise = []
    if sid:
        total_enrolled = conn.execute(
            "SELECT COUNT(*) FROM erp_student_enrolments WHERE session_id=? AND enrolment_status='ACTIVE'",
            (sid,),
        ).fetchone()[0]
        class_wise = [
            dict(r)
            for r in conn.execute(
                """SELECT c.id AS class_id, c.name AS class_name,
                          COUNT(CASE WHEN e.enrolment_status='ACTIVE' THEN 1 END) AS enrolled_count,
                          SUM(CASE WHEN e.enrolment_status='ACTIVE' AND LOWER(p.gender) IN ('f','female') THEN 1 ELSE 0 END) AS female_count,
                          SUM(CASE WHEN e.enrolment_status='ACTIVE' AND LOWER(p.gender) IN ('m','male') THEN 1 ELSE 0 END) AS male_count
                   FROM classes c
                   LEFT JOIN erp_student_enrolments e ON e.class_id=c.id AND e.session_id=?
                   LEFT JOIN erp_student_profiles p ON p.id=e.student_id AND COALESCE(p.is_archived,0)=0
                   GROUP BY c.id, c.name
                   ORDER BY c.id ASC""",
                (sid,),
            ).fetchall()
        ]
        section_wise = [
            dict(r)
            for r in conn.execute(
                """SELECT s.id AS section_id, c.name || ' - ' || s.name AS section_label,
                          COALESCE(s.student_capacity, 60) AS student_capacity,
                          COALESCE(s.stream, '') AS stream,
                          COALESCE(t.name, '') AS class_teacher_name,
                          COUNT(CASE WHEN e.enrolment_status='ACTIVE' THEN 1 END) AS enrolled_count
                   FROM sections s
                   JOIN classes c ON c.id=s.class_id
                   LEFT JOIN teachers t ON t.id=s.class_teacher_id
                   LEFT JOIN erp_student_enrolments e ON e.section_id=s.id AND e.session_id=?
                   GROUP BY s.id, c.name, s.name, s.student_capacity, s.stream, t.name
                   ORDER BY c.id ASC, s.name ASC""",
                (sid,),
            ).fetchall()
        ]

    today_s = datetime.date.today().isoformat()
    att_today = {"date": today_s, "marked_total": 0, "present": 0, "absent": 0, "late": 0, "on_leave": 0, "pct": None}
    if _table_exists(conn, "erp_student_attendance"):
        latest = conn.execute("SELECT MAX(att_date) FROM erp_student_attendance").fetchone()[0]
        ref_date = latest or today_s
        arow = conn.execute(
            """SELECT COUNT(*) AS marked_total,
                      SUM(CASE WHEN status='PRESENT' THEN 1 ELSE 0 END) AS present,
                      SUM(CASE WHEN status='ABSENT' THEN 1 ELSE 0 END) AS absent,
                      SUM(CASE WHEN status='LATE' THEN 1 ELSE 0 END) AS late,
                      SUM(CASE WHEN status IN ('ON_LEAVE','EXCUSED') THEN 1 ELSE 0 END) AS on_leave
               FROM erp_student_attendance WHERE att_date=?""",
            (ref_date,),
        ).fetchone()
        mtot = int(arow["marked_total"] or 0)
        att_today = {
            "date": ref_date,
            "marked_total": mtot,
            "present": int(arow["present"] or 0),
            "absent": int(arow["absent"] or 0),
            "late": int(arow["late"] or 0),
            "on_leave": int(arow["on_leave"] or 0),
            "pct": round(((int(arow["present"] or 0) + int(arow["late"] or 0)) / mtot) * 100.0, 1) if mtot else None,
        }

    cert_pending = conn.execute(
        "SELECT COUNT(*) FROM erp_certificate_requests WHERE status IN ('SUBMITTED','VERIFIED','PENDING_APPROVAL','APPROVED')"
    ).fetchone()[0]
    cert_issued = conn.execute(
        "SELECT COUNT(*) FROM erp_certificate_requests WHERE status='ISSUED'"
    ).fetchone()[0]

    recent = [
        _mask_sensitive_student_fields(dict(r), actor_user, include_full_if_privileged=False)
        for r in conn.execute(
            """SELECT p.id AS student_id, p.student_uid, p.full_name, p.gender, p.status, p.record_state,
                      p.admission_date, p.created_at, p.aadhaar_last4,
                      COALESCE((SELECT c.name || ' - ' || s.name FROM erp_student_enrolments e
                                JOIN classes c ON c.id=e.class_id JOIN sections s ON s.id=e.section_id
                                WHERE e.student_id=p.id ORDER BY e.id DESC LIMIT 1), '') AS section_label
               FROM erp_student_profiles p
               WHERE COALESCE(p.is_archived,0)=0
               ORDER BY p.id DESC LIMIT 6"""
        ).fetchall()
    ]

    pa = dict(prof_agg) if prof_agg else {}
    total_non_arch = int(pa.get("total_non_archived") or 0)
    return {
        "session_id": sid,
        "active_session": act_sess,
        "kpis": {
            "total_students": total_non_arch,
            "total_enrolled": int(total_enrolled),
            "active_students": int(pa.get("active_students") or 0),
            "transferred_students": int(pa.get("transferred_students") or 0),
            "withdrawn_students": int(pa.get("withdrawn_students") or 0),
            "pending_admissions": int(pa.get("pending_admissions") or 0),
            "archived_students": int(archived_cnt),
            "pending_documents": pending_docs,
            "tc_issued": int(pa.get("tc_issued_count") or 0),
            "certificates_pending": int(cert_pending),
            "certificates_issued": int(cert_issued) + int(pa.get("tc_issued_count") or 0),
            "gender_counts": {
                "Female": int(pa.get("female_count") or 0),
                "Male": int(pa.get("male_count") or 0),
                "Other": int(pa.get("other_gender_count") or 0),
            },
        },
        "class_wise": class_wise,
        "section_wise": section_wise,
        "attendance_summary": att_today,
        "recent_students": recent,
        "activity_cards": [
            {"id": "master", "title": "Maintain Student Master Data", "count": total_non_arch, "badge": f"{pending_docs} docs pending" if pending_docs else "Updated"},
            {"id": "enrolment", "title": "Enrolment & Section Management", "count": int(total_enrolled), "badge": f"{len(section_wise)} sections"},
            {"id": "certificates", "title": "TC & Character Certificate", "count": int(cert_pending) + int(cert_issued) + int(pa.get("tc_issued_count") or 0), "badge": f"{cert_pending} awaiting approval" if cert_pending else "Verified"},
            {"id": "attendance", "title": "Attendance & Student Profile", "count": att_today["marked_total"], "badge": f"{att_today['pct']}%" if att_today["pct"] is not None else "No marks yet"},
            {"id": "reports", "title": "Generate Student Reports", "count": 24, "badge": "Excel · CSV · PDF"},
        ],
    }


def set_section_capacity(conn: sqlite3.Connection, section_id: int, capacity: int, actor_user: dict, *, ip: str = "") -> dict:
    md.ensure_master_schema(conn)
    sec_id = int(section_id)
    cap = int(capacity)
    if cap < 1 or cap > 250:
        raise ValueError("Section student_capacity must be between 1 and 250.")
    row = conn.execute("SELECT id, class_id, name, student_capacity FROM sections WHERE id=?", (sec_id,)).fetchone()
    if not row:
        raise LookupError("Section not found.")
    before = dict(row)
    conn.execute("UPDATE sections SET student_capacity=? WHERE id=?", (cap, sec_id))
    after = dict(conn.execute("SELECT s.*, c.name AS class_name FROM sections s JOIN classes c ON c.id=s.class_id WHERE s.id=?", (sec_id,)).fetchone())
    ef.log_audit(conn, user=actor_user, module_code="students", action="SECTION_CAPACITY", entity_type="sections", entity_id=str(sec_id), summary=f"Updated {after['class_name']} - {after['name']} capacity to {cap}", before=before, after=after, ip=ip)
    conn.commit()
    return after


def transfer_student_section(conn: sqlite3.Connection, student_id: int, body: dict, actor_user: dict, *, ip: str = "") -> dict:
    """Reassign an active student's section & roll number within the current non-archived session."""
    md.ensure_master_schema(conn)
    sid = int(student_id)
    b = body or {}
    tsec_id = int(b.get("target_section_id") or 0)
    if not tsec_id:
        raise ValueError("target_section_id is required.")
    sess_id = int(b["session_id"]) if b.get("session_id") else None
    if not sess_id:
        act = admin_modules.get_active_session(conn)
        if not act:
            raise ValueError("No active academic session configured.")
        sess_id = act["id"]
    sess_row = conn.execute("SELECT * FROM academic_sessions WHERE id=?", (sess_id,)).fetchone()
    if not sess_row:
        raise LookupError("Academic session not found.")
    if sess_row["status"] == "ARCHIVED":
        raise ValueError("Cannot transfer sections inside an archived session.")

    enr = conn.execute(
        "SELECT * FROM erp_student_enrolments WHERE student_id=? AND session_id=?",
        (sid, sess_id),
    ).fetchone()
    if not enr:
        raise LookupError("Active session enrolment not found for this student.")

    tsec = conn.execute(
        "SELECT s.*, c.name AS class_name FROM sections s JOIN classes c ON c.id=s.class_id WHERE s.id=?",
        (tsec_id,),
    ).fetchone()
    if not tsec:
        raise LookupError("Target section not found.")

    cur_cnt = conn.execute(
        "SELECT COUNT(*) FROM erp_student_enrolments WHERE session_id=? AND section_id=? AND enrolment_status='ACTIVE' AND student_id != ?",
        (sess_id, tsec_id, sid),
    ).fetchone()[0]
    cap = int(tsec["student_capacity"] or 60)
    if cur_cnt >= cap and not b.get("override_capacity"):
        raise ValueError(f"Section {tsec['class_name']} - {tsec['name']} is at configured capacity ({cur_cnt}/{cap}).")

    used_rolls = {
        str(r[0]).strip().lower()
        for r in conn.execute(
            "SELECT roll_no FROM erp_student_enrolments WHERE session_id=? AND section_id=? AND student_id != ?",
            (sess_id, tsec_id, sid),
        ).fetchall()
    }
    new_roll = str(b.get("roll_no") or "").strip()
    if not new_roll:
        num = [int(r) for r in used_rolls if r.isdigit()]
        cand = (max(num) + 1) if num else 1
        while str(cand) in used_rolls:
            cand += 1
        new_roll = str(cand)
    elif new_roll.lower() in used_rolls:
        raise DuplicateStudentError(f"Roll No '{new_roll}' already exists in {tsec['class_name']} - {tsec['name']}.", [])

    reason = str(b.get("reason") or "Section reassignment").strip()
    conn.execute(
        """UPDATE erp_student_enrolments
           SET class_id=?, section_id=?, roll_no=?, stream=?, remarks=?, updated_at=CURRENT_TIMESTAMP
           WHERE id=?""",
        (tsec["class_id"], tsec_id, new_roll, str(b.get("stream") or tsec["stream"] or enr["stream"] or "").strip(), reason, enr["id"]),
    )
    ef.log_audit(
        conn, user=actor_user, module_code="students", action="SECTION_TRANSFER",
        entity_type="erp_student_profiles", entity_id=str(sid),
        summary=f"Transferred student #{sid} to {tsec['class_name']} - {tsec['name']} (Roll {new_roll})",
        before={"section_id": enr["section_id"], "roll_no": enr["roll_no"]},
        after={"section_id": tsec_id, "roll_no": new_roll},
        reason=reason, ip=ip,
    )
    conn.commit()
    return get_student_detail(conn, sid, actor_user=actor_user)


def preview_promotion(conn: sqlite3.Connection, body: dict) -> dict:
    md.ensure_master_schema(conn)
    b = body or {}
    target_session_id = int(b.get("target_session_id") or 0)
    target_section_id = int(b.get("target_section_id") or 0)
    source_session_id = int(b["source_session_id"]) if b.get("source_session_id") else None
    student_ids = [int(x) for x in (b.get("student_ids") or []) if str(x).isdigit()]
    if not target_session_id or not target_section_id:
        raise ValueError("target_session_id and target_section_id are required.")
    tsess = conn.execute("SELECT * FROM academic_sessions WHERE id=?", (target_session_id,)).fetchone()
    if not tsess:
        raise LookupError("Target academic session not found.")
    tsec = conn.execute(
        "SELECT s.*, c.name AS class_name FROM sections s JOIN classes c ON c.id=s.class_id WHERE s.id=?",
        (target_section_id,),
    ).fetchone()
    if not tsec:
        raise LookupError("Target section not found.")
    if tsess["status"] == "ARCHIVED":
        raise ValueError("Target session is archived and read-only.")

    cur_enrolled = conn.execute(
        "SELECT COUNT(*) FROM erp_student_enrolments WHERE session_id=? AND section_id=?",
        (target_session_id, target_section_id),
    ).fetchone()[0]
    used_rolls = {
        str(r[0]).strip().lower()
        for r in conn.execute(
            "SELECT roll_no FROM erp_student_enrolments WHERE session_id=? AND section_id=?",
            (target_session_id, target_section_id),
        ).fetchall()
    }
    numeric = [int(r) for r in used_rolls if r.isdigit()]
    next_roll = (max(numeric) + 1) if numeric else 1

    preview = []
    for sid in student_ids:
        prof = conn.execute("SELECT student_uid, full_name FROM erp_student_profiles WHERE id=?", (sid,)).fetchone()
        if not prof:
            preview.append({"student_id": sid, "eligible": False, "reason": "Profile not found"})
            continue
        if source_session_id:
            src = conn.execute("SELECT * FROM erp_student_enrolments WHERE student_id=? AND session_id=?", (sid, source_session_id)).fetchone()
        else:
            src = conn.execute("SELECT * FROM erp_student_enrolments WHERE student_id=? AND enrolment_status='ACTIVE' ORDER BY id DESC LIMIT 1", (sid,)).fetchone()
        if not src:
            preview.append({"student_id": sid, "student_uid": prof["student_uid"], "full_name": prof["full_name"], "eligible": False, "reason": "No eligible enrolment"})
            continue
        if src["session_id"] == target_session_id:
            preview.append({"student_id": sid, "student_uid": prof["student_uid"], "full_name": prof["full_name"], "eligible": False, "reason": "Same session"})
            continue
        already = conn.execute("SELECT id FROM erp_student_enrolments WHERE student_id=? AND session_id=?", (sid, target_session_id)).fetchone()
        if already:
            preview.append({"student_id": sid, "student_uid": prof["student_uid"], "full_name": prof["full_name"], "eligible": False, "reason": "Already enrolled in target session"})
            continue
        while str(next_roll) in used_rolls:
            next_roll += 1
        assigned = str(next_roll)
        used_rolls.add(assigned)
        next_roll += 1
        preview.append({
            "student_id": sid,
            "student_uid": prof["student_uid"],
            "full_name": prof["full_name"],
            "eligible": True,
            "proposed_roll": assigned,
            "target_label": f"{tsec['class_name']} - {tsec['name']}",
        })
    cap = int(tsec["student_capacity"] or 60)
    elig_cnt = sum(1 for p in preview if p["eligible"])
    return {
        "target_session": dict(tsess),
        "target_section": f"{tsec['class_name']} - {tsec['name']}",
        "section_capacity": cap,
        "currently_enrolled": int(cur_enrolled),
        "eligible_count": elig_cnt,
        "capacity_warning": f"Target section capacity ({cur_enrolled + elig_cnt}/{cap}) would be exceeded." if (cur_enrolled + elig_cnt) > cap else "",
        "items": preview,
    }


def get_students_attendance_dashboard(conn: sqlite3.Connection, *, session_id=None, class_id=None, month: str | None = None) -> dict:
    """Activity 4 dashboard: real attendance metrics, class comparison, trend, absentees & low attendance <75%."""
    md.ensure_master_schema(conn)
    act = admin_modules.get_active_session(conn)
    sid = int(session_id) if session_id else (act["id"] if act else None)
    if not _table_exists(conn, "erp_student_attendance"):
        return {"session_id": sid, "latest_date": None, "summary": {}, "class_comparison": [], "daily_trend": [], "low_attendance": [], "absentees": []}

    latest_date = conn.execute(
        "SELECT MAX(att_date) FROM erp_student_attendance WHERE (? IS NULL OR session_id=?)",
        (sid, sid),
    ).fetchone()[0]

    where_m = ["1=1"]
    args_m = []
    if sid:
        where_m.append("a.session_id = ?")
        args_m.append(sid)
    if class_id:
        where_m.append("e.class_id = ?")
        args_m.append(int(class_id))
    if month:
        where_m.append("substr(a.att_date, 1, 7) = ?")
        args_m.append(str(month).strip()[:7])

    sum_row = conn.execute(
        f"""SELECT COUNT(*) AS marked_entries,
                   COUNT(DISTINCT a.att_date) AS working_days,
                   SUM(CASE WHEN a.status='PRESENT' THEN 1 ELSE 0 END) AS present_cnt,
                   SUM(CASE WHEN a.status='ABSENT' THEN 1 ELSE 0 END) AS absent_cnt,
                   SUM(CASE WHEN a.status='LATE' THEN 1 ELSE 0 END) AS late_cnt,
                   SUM(CASE WHEN a.status IN ('ON_LEAVE','EXCUSED') THEN 1 ELSE 0 END) AS leave_cnt
            FROM erp_student_attendance a
            JOIN erp_student_enrolments e ON e.id = a.enrolment_id
            WHERE {' AND '.join(where_m)}""",
        tuple(args_m),
    ).fetchone()
    tot_ent = int(sum_row["marked_entries"] or 0)
    pres_tot = int(sum_row["present_cnt"] or 0) + int(sum_row["late_cnt"] or 0)
    summary = {
        "working_days": int(sum_row["working_days"] or 0),
        "marked_entries": tot_ent,
        "present": int(sum_row["present_cnt"] or 0),
        "absent": int(sum_row["absent_cnt"] or 0),
        "late": int(sum_row["late_cnt"] or 0),
        "on_leave": int(sum_row["leave_cnt"] or 0),
        "overall_pct": round((pres_tot / tot_ent) * 100.0, 1) if tot_ent else None,
    }

    class_cmp = [
        dict(r)
        for r in conn.execute(
            f"""SELECT c.id AS class_id, c.name AS class_name,
                       COUNT(*) AS marked,
                       SUM(CASE WHEN a.status IN ('PRESENT','LATE') THEN 1 ELSE 0 END) AS present,
                       SUM(CASE WHEN a.status='ABSENT' THEN 1 ELSE 0 END) AS absent
                FROM erp_student_attendance a
                JOIN erp_student_enrolments e ON e.id=a.enrolment_id
                JOIN classes c ON c.id=e.class_id
                WHERE {' AND '.join(where_m)}
                GROUP BY c.id, c.name
                ORDER BY c.id ASC""",
            tuple(args_m),
        ).fetchall()
    ]
    for cc in class_cmp:
        cc["pct"] = round((cc["present"] / cc["marked"]) * 100.0, 1) if cc["marked"] else 0.0

    daily_trend = [
        dict(r)
        for r in conn.execute(
            f"""SELECT a.att_date,
                       COUNT(*) AS total,
                       SUM(CASE WHEN a.status IN ('PRESENT','LATE') THEN 1 ELSE 0 END) AS present,
                       SUM(CASE WHEN a.status='ABSENT' THEN 1 ELSE 0 END) AS absent
                FROM erp_student_attendance a
                JOIN erp_student_enrolments e ON e.id=a.enrolment_id
                WHERE {' AND '.join(where_m)}
                GROUP BY a.att_date
                ORDER BY a.att_date DESC LIMIT 14""",
            tuple(args_m),
        ).fetchall()
    ]

    low_att = []
    for r in conn.execute(
        f"""SELECT p.id AS student_id, p.student_uid, p.full_name,
                   c.name || ' - ' || s.name AS section_label, e.roll_no,
                   COUNT(*) AS total_days,
                   SUM(CASE WHEN a.status IN ('PRESENT','LATE') THEN 1 ELSE 0 END) AS present_days,
                   SUM(CASE WHEN a.status='ABSENT' THEN 1 ELSE 0 END) AS absent_days
            FROM erp_student_attendance a
            JOIN erp_student_enrolments e ON e.id=a.enrolment_id
            JOIN erp_student_profiles p ON p.id=e.student_id
            JOIN classes c ON c.id=e.class_id
            JOIN sections s ON s.id=e.section_id
            WHERE {' AND '.join(where_m)} AND e.enrolment_status='ACTIVE'
            GROUP BY p.id, p.student_uid, p.full_name, section_label, e.roll_no
            HAVING total_days >= 1 AND (CAST(present_days AS REAL) * 100.0 / total_days) < 75.0
            ORDER BY (CAST(present_days AS REAL) / total_days) ASC
            LIMIT 50""",
        tuple(args_m),
    ).fetchall():
        d = dict(r)
        d["pct"] = round((d["present_days"] / d["total_days"]) * 100.0, 1)
        low_att.append(d)

    absentees = []
    if latest_date:
        absentees = [
            dict(r)
            for r in conn.execute(
                """SELECT p.id AS student_id, p.student_uid, p.full_name,
                          c.name || ' - ' || s.name AS section_label, e.roll_no,
                          a.att_date, a.status, a.remarks
                   FROM erp_student_attendance a
                   JOIN erp_student_enrolments e ON e.id=a.enrolment_id
                   JOIN erp_student_profiles p ON p.id=e.student_id
                   JOIN classes c ON c.id=e.class_id
                   JOIN sections s ON s.id=e.section_id
                   WHERE a.att_date=? AND a.status IN ('ABSENT','ON_LEAVE')
                   ORDER BY c.id ASC, s.name ASC, CAST(e.roll_no AS INTEGER) ASC""",
                (latest_date,),
            ).fetchall()
        ]

    return {
        "session_id": sid,
        "latest_date": latest_date,
        "summary": summary,
        "class_comparison": class_cmp,
        "daily_trend": list(reversed(daily_trend)),
        "low_attendance": low_att,
        "absentees": absentees,
    }


def export_student_attendance_pdf(conn: sqlite3.Connection, student_id: int, *, actor_user: dict | None = None) -> tuple[bytes, str]:
    from . import admin_ops as ops
    detail = get_student_detail(conn, int(student_id), actor_user=actor_user)
    st = detail["profile"]
    enr = (detail.get("enrolments") or [{}])[0]
    att = detail.get("attendance_summary") or {}
    lines = [
        (13, True, "FULESHWARI GIRLS' HIGHER SECONDARY SCHOOL, SIVASAGAR"),
        (11, True, "STUDENT ATTENDANCE REPORT"),
        (9.5, False, f"Student ID: {st.get('student_uid','')} | Name: {st.get('full_name','')} | Class: {enr.get('section_label','—')} | Roll: {enr.get('roll_no','—')}"),
        (9.5, False, f"Session: {enr.get('session_name','—')} | Marked Days: {att.get('total_days',0)} | Present: {att.get('present',0)} | Absent: {att.get('absent',0)} | Leave: {att.get('on_leave',0)} | %: {att.get('pct') if att.get('pct') is not None else 'N/A'}"),
        (9, False, "-" * 86),
        (9, True, "Date         Status      Marked By         Remarks"),
    ]
    for r in (att.get("recent") or []):
        lines.append((8.5, False, f"{r['att_date']:12} {r['status']:11} {str(r.get('marked_by') or '—')[:16]:16} {str(r.get('remarks') or '')[:35]}"))
    if not att.get("recent"):
        lines.append((9, False, "No attendance entries recorded yet for this student."))
    safe_uid = re.sub(r"[^A-Za-z0-9_-]+", "_", st.get("student_uid") or str(student_id))
    return ops._build_pdf_bytes(lines), f"Attendance_{safe_uid}.pdf"


# --------------------------------------------------------------------------- Activity 3: TC & Character Certificate Workflow
def _next_cert_serial(conn: sqlite3.Connection, cert_type: str) -> str:
    year = datetime.date.today().year
    prefix = f"TC-{year}-" if cert_type == "TC" else f"CC-{year}-"
    seq = conn.execute("SELECT COUNT(*) FROM erp_certificate_requests WHERE cert_type=?", (cert_type,)).fetchone()[0] + 1
    while True:
        cand = f"{prefix}{seq:04d}"
        in_req = conn.execute("SELECT 1 FROM erp_certificate_requests WHERE serial_no=?", (cand,)).fetchone()
        in_prof = conn.execute("SELECT 1 FROM erp_student_profiles WHERE tc_number=?", (cand,)).fetchone() if cert_type == "TC" else None
        if not in_req and not in_prof:
            return cand
        seq += 1


def list_certificate_requests(conn: sqlite3.Connection, *, cert_type: str | None = None, status: str | None = None, search: str | None = None) -> dict:
    md.ensure_master_schema(conn)
    where = ["1=1"]
    args = []
    if cert_type:
        where.append("c.cert_type = ?")
        args.append(str(cert_type).strip().upper())
    if status:
        where.append("c.status = ?")
        args.append(str(status).strip().upper())
    if search:
        like = f"%{str(search).strip()}%"
        where.append("(p.full_name LIKE ? OR p.student_uid LIKE ? OR COALESCE(c.serial_no,'') LIKE ?)")
        args.extend([like, like, like])
    items = [
        dict(r)
        for r in conn.execute(
            f"""SELECT c.*, p.student_uid, p.registration_no, p.full_name, p.full_name_as,
                       p.dob, p.admission_date, p.status AS student_status, p.tc_number,
                       (SELECT g.full_name FROM erp_student_guardians sg JOIN erp_guardians g ON g.id=sg.guardian_id
                        WHERE sg.student_id=p.id ORDER BY sg.is_primary DESC, sg.id ASC LIMIT 1) AS guardian_name
                FROM erp_certificate_requests c
                JOIN erp_student_profiles p ON p.id=c.student_id
                WHERE {' AND '.join(where)}
                ORDER BY CASE c.status WHEN 'PENDING_APPROVAL' THEN 0 WHEN 'APPROVED' THEN 1 WHEN 'VERIFIED' THEN 2 WHEN 'SUBMITTED' THEN 3 ELSE 4 END, c.id DESC""",
            tuple(args),
        ).fetchall()
    ]
    assets = [
        dict(r)
        for r in conn.execute(
            """SELECT id, entity_id AS asset_kind, original_name, mime_type, created_at
               FROM erp_documents WHERE module_code='students' AND entity_type='cert_asset' AND is_deleted=0 ORDER BY id DESC LIMIT 10"""
        ).fetchall()
    ]
    return {"items": items, "authority_assets": assets}


def apply_certificate_request(conn: sqlite3.Connection, student_id: int, body: dict, actor_user: dict, *, ip: str = "") -> dict:
    md.ensure_master_schema(conn)
    sid = int(student_id)
    detail = get_student_detail(conn, sid, actor_user=actor_user)
    prof = detail["profile"]
    b = body or {}
    ctype = str(b.get("cert_type") or "TC").strip().upper()
    if ctype not in ("TC", "CHARACTER"):
        raise ValueError("cert_type must be TC or CHARACTER.")
    reason = str(b.get("reason") or "").strip()
    if len(reason) < 3:
        raise ValueError("Application reason (minimum 3 characters) is required.")

    if ctype == "TC":
        if prof.get("tc_number") and prof.get("status") in ("TRANSFERRED", "WITHDRAWN"):
            raise ValueError(f"TC already issued ({prof['tc_number']}). Duplicate TC prevented.")
        open_req = conn.execute(
            "SELECT id, status FROM erp_certificate_requests WHERE student_id=? AND cert_type='TC' AND status NOT IN ('REJECTED','CANCELLED')",
            (sid,),
        ).fetchone()
        if open_req:
            raise ValueError(f"An active TC application (#{open_req['id']}, {open_req['status']}) already exists for this student.")

    enr = (detail.get("enrolments") or [{}])[0]
    today_s = datetime.date.today().isoformat()
    lang = str(b.get("language") or "BILINGUAL").strip().upper()
    if lang not in ("EN", "AS", "BILINGUAL"):
        lang = "BILINGUAL"

    cur = conn.execute(
        """INSERT INTO erp_certificate_requests
           (student_id, session_id, cert_type, status, application_date, leaving_date, last_class,
            last_exam_passed, reason, conduct_remarks, fee_cleared, guardian_request_ref, language, requested_by, remarks)
           VALUES (?,?,?,'SUBMITTED',?,?,?,?,?,?,?,?,?,?,?)""",
        (
            sid,
            enr.get("session_id"),
            ctype,
            str(b.get("application_date") or today_s).strip(),
            str(b.get("leaving_date") or today_s).strip(),
            str(b.get("last_class") or enr.get("section_label") or prof.get("admission_class") or "").strip(),
            str(b.get("last_exam_passed") or "").strip(),
            reason,
            str(b.get("conduct_remarks") or "Good moral character and regular conduct.").strip(),
            1 if b.get("fee_cleared", True) else 0,
            str(b.get("guardian_request_ref") or "").strip(),
            lang,
            actor_user.get("username", ""),
            str(b.get("remarks") or "").strip(),
        ),
    )
    req_row = dict(conn.execute("SELECT * FROM erp_certificate_requests WHERE id=?", (cur.lastrowid,)).fetchone())
    ef.log_audit(conn, user=actor_user, module_code="students", action="CERT_APPLY", entity_type="erp_certificate_requests", entity_id=str(req_row["id"]), summary=f"Submitted {ctype} application for {prof['full_name']} ({prof['student_uid']})", after=req_row, ip=ip)
    conn.commit()
    return req_row


def transition_certificate_request(conn: sqlite3.Connection, req_id: int, body: dict, actor_user: dict, *, ip: str = "") -> dict:
    md.ensure_master_schema(conn)
    row = conn.execute("SELECT * FROM erp_certificate_requests WHERE id=?", (int(req_id),)).fetchone()
    if not row:
        raise LookupError("Certificate application not found.")
    before = dict(row)
    b = body or {}
    action = str(b.get("action") or "").strip().upper()
    role = (actor_user or {}).get("role", "").lower()
    now_iso = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    today_s = datetime.date.today().isoformat()
    remarks = str(b.get("remarks") or b.get("cancellation_reason") or "").strip()

    if action not in ("VERIFY", "SUBMIT_APPROVAL", "APPROVE", "REJECT", "ISSUE", "CANCEL"):
        raise ValueError("action must be VERIFY, SUBMIT_APPROVAL, APPROVE, REJECT, ISSUE, or CANCEL.")

    if action in ("APPROVE", "REJECT", "CANCEL") and role not in ("super_admin", "principal"):
        raise PermissionError("Only Principal or Super Administrator can approve, reject, or cancel certificates.")
    if action in ("REJECT", "CANCEL") and len(remarks) < 3:
        raise ValueError("Written reason (minimum 3 characters) is mandatory when rejecting or cancelling.")

    if action in ("VERIFY", "SUBMIT_APPROVAL"):
        if before["status"] in ("ISSUED", "CANCELLED", "REJECTED"):
            raise ValueError(f"Cannot {action.lower()} a {before['status']} request.")
        next_st = "PENDING_APPROVAL" if action == "SUBMIT_APPROVAL" else "VERIFIED"
        conn.execute(
            "UPDATE erp_certificate_requests SET status=?, verified_by=?, verified_at=?, remarks=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (next_st, actor_user.get("username", ""), now_iso, remarks or before.get("remarks") or "", int(req_id)),
        )
    elif action == "APPROVE":
        if before["status"] in ("ISSUED", "CANCELLED", "REJECTED"):
            raise ValueError(f"Request is already {before['status']}.")
        seal_id = conn.execute("SELECT id FROM erp_documents WHERE module_code='students' AND entity_type='cert_asset' AND entity_id='SEAL' AND is_deleted=0 ORDER BY id DESC LIMIT 1").fetchone()
        sig_id = conn.execute("SELECT id FROM erp_documents WHERE module_code='students' AND entity_type='cert_asset' AND entity_id='SIGNATURE' AND is_deleted=0 ORDER BY id DESC LIMIT 1").fetchone()
        conn.execute(
            """UPDATE erp_certificate_requests
               SET status='APPROVED', approved_by=?, approved_at=?, seal_doc_id=?, signature_doc_id=?, remarks=?, updated_at=CURRENT_TIMESTAMP
               WHERE id=?""",
            (actor_user.get("username", ""), now_iso, seal_id["id"] if seal_id else None, sig_id["id"] if sig_id else None, remarks or before.get("remarks") or "", int(req_id)),
        )
    elif action == "REJECT":
        if before["status"] == "ISSUED":
            raise ValueError("Issued certificates must be cancelled rather than rejected.")
        conn.execute(
            "UPDATE erp_certificate_requests SET status='REJECTED', approved_by=?, approved_at=?, remarks=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (actor_user.get("username", ""), now_iso, remarks, int(req_id)),
        )
    elif action == "CANCEL":
        conn.execute(
            "UPDATE erp_certificate_requests SET status='CANCELLED', cancellation_reason=?, approved_by=?, approved_at=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (remarks, actor_user.get("username", ""), now_iso, int(req_id)),
        )
    elif action == "ISSUE":
        if before["status"] != "APPROVED":
            raise ValueError("Certificate cannot be issued before Principal approval.")
        serial_no = _next_cert_serial(conn, before["cert_type"])
        ver_code = f"FGHS-VER-{uuid.uuid4().hex[:10].upper()}"
        iss_date = str(b.get("issue_date") or today_s).strip()
        conn.execute(
            """UPDATE erp_certificate_requests
               SET status='ISSUED', serial_no=?, verification_code=?, issue_date=?, issued_by=?, issued_at=?, updated_at=CURRENT_TIMESTAMP
               WHERE id=?""",
            (serial_no, ver_code, iss_date, actor_user.get("username", ""), now_iso, int(req_id)),
        )
        if before["cert_type"] == "TC":
            conn.execute(
                """UPDATE erp_student_profiles
                   SET status='TRANSFERRED', tc_number=?, tc_date=?, tc_reason=?, updated_by=?, updated_at=CURRENT_TIMESTAMP
                   WHERE id=?""",
                (serial_no, iss_date, before.get("reason") or "Transferred", actor_user.get("id"), before["student_id"]),
            )
            conn.execute(
                "UPDATE erp_student_enrolments SET enrolment_status='TRANSFERRED', updated_at=CURRENT_TIMESTAMP WHERE student_id=? AND enrolment_status='ACTIVE'",
                (before["student_id"],),
            )

    after = dict(conn.execute("SELECT * FROM erp_certificate_requests WHERE id=?", (int(req_id),)).fetchone())
    ef.log_audit(conn, user=actor_user, module_code="students", action=f"CERT_{action}", entity_type="erp_certificate_requests", entity_id=str(req_id), summary=f"Certificate #{req_id} ({before['cert_type']}): {before['status']} -> {after['status']}", before=before, after=after, reason=remarks, ip=ip)
    conn.commit()
    return after


def upload_cert_authority_asset(conn: sqlite3.Connection, asset_kind: str, filename: str, content_base64: str, actor_user: dict, *, ip: str = "") -> dict:
    role = (actor_user or {}).get("role", "").lower()
    if role not in ("super_admin", "principal"):
        raise PermissionError("Only Principal or Super Administrator can upload authorized institutional seal or signature assets.")
    kind = str(asset_kind or "").strip().upper()
    if kind not in ("SEAL", "SIGNATURE"):
        raise ValueError("asset_kind must be SEAL or SIGNATURE.")
    raw = us.decode_base64_upload(content_base64, max_bytes=2 * 1024 * 1024)
    orig_name, ext, mime = us.validate_file_signature(filename, raw, allowed_exts={".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"})
    sha = hashlib.sha256(raw).hexdigest()
    vroot = os.path.join(ef.vault_dir(), "cert_assets")
    os.makedirs(vroot, exist_ok=True)
    full_path = os.path.join(vroot, f"{kind.lower()}_{uuid.uuid4().hex[:10]}{ext}")
    with open(full_path, "wb") as f:
        f.write(raw)
    rel_path = os.path.relpath(full_path, ef.vault_dir()).replace("\\", "/")
    cur = conn.execute(
        """INSERT INTO erp_documents (module_code, entity_type, entity_id, original_name, stored_rel_path, mime_type, size_bytes, sha256, uploaded_by)
           VALUES ('students','cert_asset',?,?,?,?,?,?,?)""",
        (kind, orig_name, rel_path, mime, len(raw), sha, actor_user.get("id")),
    )
    doc_id = cur.lastrowid
    ef.log_audit(conn, user=actor_user, module_code="students", action="CERT_ASSET_UPLOAD", entity_type="erp_documents", entity_id=str(doc_id), summary=f"Uploaded authorized {kind} image '{orig_name}'", ip=ip)
    conn.commit()
    return {"id": doc_id, "asset_kind": kind, "original_name": orig_name}


def get_certificate_print_data(conn: sqlite3.Connection, req_id: int) -> dict:
    row = conn.execute("SELECT * FROM erp_certificate_requests WHERE id=?", (int(req_id),)).fetchone()
    if not row:
        raise LookupError("Certificate request not found.")
    req_d = dict(row)
    if req_d["status"] != "ISSUED":
        raise ValueError("Official certificate output is locked until Principal approves and marks the certificate ISSUED.")
    detail = get_student_detail(conn, req_d["student_id"])
    st = _mask_sensitive_student_fields(detail["profile"], {"role": "office"}, include_full_if_privileged=False)
    enr = (detail.get("enrolments") or [{}])[0]
    g = (detail.get("guardians") or [{}])[0]
    return {
        "certificate": req_d,
        "student": st,
        "guardian": g,
        "enrolment": enr,
        "school": {
            "name_en": "FULESHWARI GIRLS' HIGHER SECONDARY SCHOOL",
            "name_as": "ফুলেশ্বৰী ছোৱালী উচ্চতৰ মাধ্যমিক বিদ্যালয়",
            "location": "Sivasagar, Assam — PIN 785640",
        },
    }


def export_certificate_request_pdf(conn: sqlite3.Connection, req_id: int) -> tuple[bytes, str]:
    from . import admin_ops as ops
    pdata = get_certificate_print_data(conn, int(req_id))
    c = pdata["certificate"]
    st = pdata["student"]
    g = pdata["guardian"]
    title = "CHARACTER & BONAFIDE CERTIFICATE" if c["cert_type"] == "CHARACTER" else "OFFICIAL TRANSFER CERTIFICATE"
    lines = [
        (13.5, True, pdata["school"]["name_en"]),
        (10, False, pdata["school"]["location"]),
        (12, True, title),
        (9.5, False, "-" * 84),
        (10, True, f"Serial No: {c['serial_no']}    |    Verification Code: {c['verification_code']}"),
        (10, False, f"Student ID: {st['student_uid']}    |    Admission No: {st.get('registration_no') or '—'}"),
        (10, False, f"Student Name: {st['full_name']}"),
        (10, False, f"Father / Mother / Guardian: {st.get('father_name') or g.get('full_name') or '—'}"),
        (10, False, f"Date of Birth: {st.get('dob') or '—'}    |    Admission Date: {st.get('admission_date') or '—'}"),
        (10, False, f"Last Class Attended: {c.get('last_class') or '—'}    |    Last Exam: {c.get('last_exam_passed') or '—'}"),
        (10, False, f"Date of Leaving: {c.get('leaving_date') or '—'}    |    Fee Dues Cleared: {'Yes' if c.get('fee_cleared') else 'Pending'}"),
        (10, False, f"Conduct & Remarks: {c.get('conduct_remarks') or ''}"),
        (10, False, f"Reason: {c.get('reason') or ''}"),
        (9.5, False, "-" * 84),
        (9.5, False, f"Verified By: {c.get('verified_by') or 'Office'} | Approved By: {c.get('approved_by') or 'Principal'} | Issue Date: {c.get('issue_date')}"),
        (9, False, "Authorised Seal & Principal Signature (Digital Print Verified Copy)"),
    ]
    safe_sn = re.sub(r"[^A-Za-z0-9_-]+", "_", c["serial_no"] or str(req_id))
    return ops._build_pdf_bytes(lines), f"{c['cert_type']}_{safe_sn}.pdf"
