"""Documents & Reports (Stage 3): SMDC / Council Governance & Versioned Digital Archive Vault."""

import base64
import datetime
import re
import sqlite3

from xlsx_writer import Workbook
from . import admin_ops as ops
from . import documents_core as dc
from . import foundation as ef
from . import gunotsav_comm as gc
from . import students as stu
from . import upload_security as us

ALLOWED_ARCHIVE_EXTS = {".pdf", ".docx", ".xlsx", ".csv", ".png", ".jpg", ".jpeg", ".txt"}


def _today() -> str:
    return datetime.date.today().isoformat()


def _now_ts() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


# --------------------------------------------------------------------------- Activity 3: SMDC / Council Meetings & Resolutions
def _next_meeting_no(conn: sqlite3.Connection, mdate: str) -> str:
    yr = (mdate or _today())[:4]
    seq = conn.execute("SELECT COUNT(*) FROM erp_smdc_meetings").fetchone()[0] + 1
    while True:
        cand = f"FGHS/SMDC/{yr}/{seq:03d}"
        if not conn.execute("SELECT 1 FROM erp_smdc_meetings WHERE LOWER(meeting_no)=LOWER(?)", (cand,)).fetchone():
            return cand
        seq += 1


def list_smdc_meetings(conn: sqlite3.Connection, *, doc_category: str | None = None, status: str | None = None, q: str | None = None) -> list[dict]:
    dc.ensure_documents_schema(conn)
    where = ["1=1"]
    args: list = []
    if doc_category:
        where.append("m.doc_category = ?")
        args.append(doc_category.strip())
    if status:
        where.append("UPPER(m.status) = ?")
        args.append(status.strip().upper())
    if q:
        pat = f"%{q.strip()}%"
        where.append("(m.meeting_no LIKE ? OR m.meeting_title LIKE ? OR m.chairperson_name LIKE ? OR m.agenda_summary LIKE ?)")
        args.extend([pat] * 4)

    return [
        dict(r)
        for r in conn.execute(
            f"""SELECT m.*,
                       (SELECT COUNT(*) FROM erp_smdc_members_attendance a WHERE a.meeting_id=m.id AND a.attendance_status='PRESENT') AS present_count,
                       (SELECT COUNT(*) FROM erp_smdc_members_attendance a WHERE a.meeting_id=m.id) AS total_members,
                       (SELECT COUNT(*) FROM erp_smdc_resolutions r WHERE r.meeting_id=m.id) AS resolution_count,
                       (SELECT COUNT(*) FROM erp_smdc_resolutions r WHERE r.meeting_id=m.id AND r.status='OPEN') AS open_resolutions
                FROM erp_smdc_meetings m
                WHERE {' AND '.join(where)}
                ORDER BY m.meeting_date DESC, m.id DESC LIMIT 150""",
            tuple(args),
        ).fetchall()
    ]


def get_smdc_meeting_detail(conn: sqlite3.Connection, meeting_id: int) -> dict:
    dc.ensure_documents_schema(conn)
    mid = int(meeting_id)
    mtg = conn.execute("SELECT * FROM erp_smdc_meetings WHERE id=?", (mid,)).fetchone()
    if not mtg:
        raise LookupError("SMDC / Committee meeting record not found.")
    attendance = [dict(r) for r in conn.execute("SELECT * FROM erp_smdc_members_attendance WHERE meeting_id=? ORDER BY id", (mid,)).fetchall()]
    resolutions = [dict(r) for r in conn.execute("SELECT * FROM erp_smdc_resolutions WHERE meeting_id=? ORDER BY id", (mid,)).fetchall()]
    return {"meeting": dict(mtg), "attendance": attendance, "resolutions": resolutions}


def save_smdc_meeting(conn: sqlite3.Connection, data: dict, user: dict, *, meeting_id: int | None = None, ip: str = "") -> dict:
    dc.ensure_documents_schema(conn)
    b = data or {}
    mid = int(meeting_id) if meeting_id else (int(b["id"]) if b.get("id") else None)
    existing = conn.execute("SELECT * FROM erp_smdc_meetings WHERE id=?", (mid,)).fetchone() if mid else None
    if existing and existing["status"] in ("FINALISED", "ARCHIVED"):
        raise ValueError(f"SMDC record {existing['meeting_no']} is {existing['status']} and cannot be overwritten.")

    title = str(b.get("meeting_title") or "").strip()
    if not title or len(title) < 3:
        raise ValueError("Meeting / Document Title is required.")
    mdate = str(b.get("meeting_date") or (existing["meeting_date"] if existing else _today())).strip()
    mno = str(b.get("meeting_no") or (existing["meeting_no"] if existing else "")).strip().upper() or _next_meeting_no(conn, mdate)
    dup = conn.execute(
        "SELECT id FROM erp_smdc_meetings WHERE LOWER(meeting_no)=LOWER(?) AND (? IS NULL OR id != ?)",
        (mno, existing["id"] if existing else None, existing["id"] if existing else -1),
    ).fetchone()
    if dup:
        raise ValueError(f"Meeting / Document Number '{mno}' already exists.")

    sid = dc._active_session(conn, b.get("session_id"))["id"]
    fy = str(b.get("financial_year") or (existing["financial_year"] if existing else dc._current_fy())).strip()
    dcat = str(b.get("doc_category") or (existing["doc_category"] if existing else "SMDC Meeting Minutes")).strip()

    vals = (
        sid, fy, mno, dcat, title, mdate,
        str(b.get("meeting_time") or "11:00 AM").strip(),
        str(b.get("venue") or "School Conference Hall").strip(),
        str(b.get("chairperson_name") or "").strip(),
        str(b.get("chairperson_designation") or "Chairperson / Principal").strip(),
        str(b.get("agenda_summary") or "").strip(),
        str(b.get("discussion_details") or "").strip(),
        str(b.get("next_meeting_date") or "").strip(),
    )
    if existing:
        conn.execute(
            """UPDATE erp_smdc_meetings SET
                   session_id=?, financial_year=?, meeting_no=?, doc_category=?, meeting_title=?, meeting_date=?,
                   meeting_time=?, venue=?, chairperson_name=?, chairperson_designation=?, agenda_summary=?,
                   discussion_details=?, next_meeting_date=?, updated_at=CURRENT_TIMESTAMP
               WHERE id=?""",
            vals + (existing["id"],),
        )
        out_id = existing["id"]
        act = "SMDC_MEETING_UPDATE"
    else:
        cur = conn.execute(
            """INSERT INTO erp_smdc_meetings (
                   session_id, financial_year, meeting_no, doc_category, meeting_title, meeting_date,
                   meeting_time, venue, chairperson_name, chairperson_designation, agenda_summary,
                   discussion_details, next_meeting_date, status, created_by
               ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,'DRAFT',?)""",
            vals + (user.get("username", ""),),
        )
        out_id = cur.lastrowid
        act = "SMDC_MEETING_CREATE"

    # Optional inline attendance/resolutions if provided on save
    for att in b.get("members") or []:
        if str(att.get("member_name") or "").strip():
            conn.execute(
                "INSERT INTO erp_smdc_members_attendance (meeting_id, member_name, role_designation, member_category, contact_phone, attendance_status, remarks) VALUES (?,?,?,?,?,?,?)",
                (out_id, str(att["member_name"]).strip(), str(att.get("role_designation") or "Member").strip(),
                 str(att.get("member_category") or "MEMBER").strip(), str(att.get("contact_phone") or "").strip(),
                 str(att.get("attendance_status") or "PRESENT").strip().upper(), str(att.get("remarks") or "").strip()),
            )
    for idx, res in enumerate(b.get("resolutions") or [], start=1):
        if str(res.get("description") or "").strip():
            rno = str(res.get("resolution_no") or f"{mno}-R{idx:02d}").strip()
            conn.execute(
                """INSERT INTO erp_smdc_resolutions (meeting_id, resolution_no, resolution_date, description, responsible_person, assigned_department, target_date, status, updated_by)
                   VALUES (?,?,?,?,?,?,?,'OPEN',?)""",
                (out_id, rno, mdate, str(res["description"]).strip(), str(res.get("responsible_person") or "").strip(),
                 str(res.get("assigned_department") or "").strip(), str(res.get("target_date") or "").strip(), user.get("username", "")),
            )

    row = dict(conn.execute("SELECT * FROM erp_smdc_meetings WHERE id=?", (out_id,)).fetchone())
    ef.log_audit(conn, user=user, module_code="office", action=act, entity_type="erp_smdc_meetings", entity_id=str(out_id), summary=f"Saved SMDC meeting {mno}: {title}", after=row, ip=ip)
    conn.commit()
    return get_smdc_meeting_detail(conn, out_id)


def add_smdc_attendance(conn: sqlite3.Connection, meeting_id: int, data: dict, user: dict, *, ip: str = "") -> dict:
    dc.ensure_documents_schema(conn)
    mid = int(meeting_id)
    if not conn.execute("SELECT 1 FROM erp_smdc_meetings WHERE id=?", (mid,)).fetchone():
        raise LookupError("Meeting not found.")
    b = data or {}
    mname = str(b.get("member_name") or "").strip()
    if not mname:
        raise ValueError("Member Name is required.")
    astat = str(b.get("attendance_status") or "PRESENT").strip().upper()
    if astat not in ("PRESENT", "ABSENT", "EXCUSED"):
        raise ValueError("attendance_status must be PRESENT, ABSENT, or EXCUSED.")
    cur = conn.execute(
        "INSERT INTO erp_smdc_members_attendance (meeting_id, member_name, role_designation, member_category, contact_phone, attendance_status, remarks) VALUES (?,?,?,?,?,?,?)",
        (mid, mname, str(b.get("role_designation") or "SMDC Member").strip(), str(b.get("member_category") or "COMMUNITY").strip(),
         str(b.get("contact_phone") or "").strip(), astat, str(b.get("remarks") or "").strip()),
    )
    row = dict(conn.execute("SELECT * FROM erp_smdc_members_attendance WHERE id=?", (cur.lastrowid,)).fetchone())
    ef.log_audit(conn, user=user, module_code="office", action="SMDC_ATTENDANCE", entity_type="erp_smdc_members_attendance", entity_id=str(row["id"]), summary=f"SMDC meeting #{mid}: {mname} -> {astat}", ip=ip)
    conn.commit()
    return row


def list_smdc_resolutions(conn: sqlite3.Connection, *, status: str | None = None, meeting_id: int | None = None) -> list[dict]:
    dc.ensure_documents_schema(conn)
    where = ["1=1"]
    args: list = []
    if status:
        where.append("UPPER(r.status) = ?")
        args.append(status.strip().upper())
    if meeting_id:
        where.append("r.meeting_id = ?")
        args.append(int(meeting_id))
    return [
        dict(r)
        for r in conn.execute(
            f"""SELECT r.*, m.meeting_no, m.meeting_title, m.meeting_date
                FROM erp_smdc_resolutions r
                JOIN erp_smdc_meetings m ON m.id = r.meeting_id
                WHERE {' AND '.join(where)}
                ORDER BY r.resolution_date DESC, r.id DESC LIMIT 250""",
            tuple(args),
        ).fetchall()
    ]


def save_smdc_resolution(conn: sqlite3.Connection, meeting_id: int, data: dict, user: dict, *, res_id: int | None = None, ip: str = "") -> dict:
    dc.ensure_documents_schema(conn)
    mid = int(meeting_id)
    mtg = conn.execute("SELECT * FROM erp_smdc_meetings WHERE id=?", (mid,)).fetchone()
    if not mtg:
        raise LookupError("SMDC meeting not found.")
    b = data or {}
    if res_id:
        cur_r = conn.execute("SELECT * FROM erp_smdc_resolutions WHERE id=?", (int(res_id),)).fetchone()
        if not cur_r:
            raise LookupError("Resolution not found.")
        st = str(b.get("status") or cur_r["status"]).strip().upper()
        if st not in ("OPEN", "IN_PROGRESS", "COMPLETED", "DEFERRED", "CANCELLED"):
            raise ValueError("Invalid resolution status.")
        conn.execute(
            """UPDATE erp_smdc_resolutions SET
                   status=?, action_taken_details=?, responsible_person=?, assigned_department=?, target_date=?,
                   updated_by=?, updated_at=CURRENT_TIMESTAMP
               WHERE id=?""",
            (
                st,
                str(b.get("action_taken_details", cur_r["action_taken_details"]) or "").strip(),
                str(b.get("responsible_person", cur_r["responsible_person"]) or "").strip(),
                str(b.get("assigned_department", cur_r["assigned_department"]) or "").strip(),
                str(b.get("target_date", cur_r["target_date"]) or "").strip(),
                user.get("username", ""),
                int(res_id),
            ),
        )
        out_id = int(res_id)
        act_name = "SMDC_RESOLUTION_UPDATE"
    else:
        desc = str(b.get("description") or "").strip()
        if not desc:
            raise ValueError("Resolution description is required.")
        cnt = conn.execute("SELECT COUNT(*) FROM erp_smdc_resolutions WHERE meeting_id=?", (mid,)).fetchone()[0] + 1
        rno = str(b.get("resolution_no") or f"{mtg['meeting_no']}-RES-{cnt:02d}").strip()
        cur = conn.execute(
            """INSERT INTO erp_smdc_resolutions (meeting_id, resolution_no, resolution_date, description, responsible_person, assigned_department, target_date, status, action_taken_details, updated_by)
               VALUES (?,?,?,?,?,?,?,'OPEN',?,?)""",
            (
                mid, rno, str(b.get("resolution_date") or mtg["meeting_date"]).strip(), desc,
                str(b.get("responsible_person") or "").strip(), str(b.get("assigned_department") or "").strip(),
                str(b.get("target_date") or "").strip(), str(b.get("action_taken_details") or "").strip(),
                user.get("username", ""),
            ),
        )
        out_id = cur.lastrowid
        act_name = "SMDC_RESOLUTION_ADD"

    row = dict(conn.execute("SELECT * FROM erp_smdc_resolutions WHERE id=?", (out_id,)).fetchone())
    ef.log_audit(conn, user=user, module_code="office", action=act_name, entity_type="erp_smdc_resolutions", entity_id=str(out_id), summary=f"Resolution {row['resolution_no']} -> {row['status']}", after=row, ip=ip)
    conn.commit()
    return row


def transition_smdc_meeting(conn: sqlite3.Connection, meeting_id: int, action: str, remarks: str, user: dict, *, ip: str = "") -> dict:
    dc.ensure_documents_schema(conn)
    mid = int(meeting_id)
    mtg = conn.execute("SELECT * FROM erp_smdc_meetings WHERE id=?", (mid,)).fetchone()
    if not mtg:
        raise LookupError("SMDC meeting record not found.")
    act = str(action or "").strip().upper()
    is_prin = user.get("role") in ("super_admin", "principal")
    ts = _now_ts()
    uname = user.get("username", "")

    if act == "SUBMIT":
        if mtg["status"] not in ("DRAFT", "RETURNED"):
            raise ValueError("Only DRAFT or RETURNED meeting minutes can be submitted.")
        conn.execute("UPDATE erp_smdc_meetings SET status='SUBMITTED', review_remarks=COALESCE(NULLIF(?,''),review_remarks), updated_at=CURRENT_TIMESTAMP WHERE id=?", (remarks, mid))
    elif act in ("APPROVED", "RETURNED", "FINALISED", "ARCHIVED"):
        if not is_prin:
            raise PermissionError("Only Principal or Authorised Chairperson can approve, return, finalise, or archive SMDC minutes.")
        if act == "RETURNED" and not remarks.strip():
            raise ValueError("Remarks are required when returning SMDC minutes for correction.")
        if act == "FINALISED" and mtg["status"] not in ("SUBMITTED", "APPROVED"):
            raise ValueError("Meeting minutes must be submitted/approved before finalising.")
        app_by = uname if act in ("APPROVED", "FINALISED") else mtg["approved_by"]
        app_at = ts if act in ("APPROVED", "FINALISED") else mtg["approved_at"]
        fin_at = ts if act == "FINALISED" else mtg["finalised_at"]
        arc_at = ts if act == "ARCHIVED" else mtg["archived_at"]
        conn.execute(
            """UPDATE erp_smdc_meetings SET
                   status=?, review_remarks=COALESCE(NULLIF(?,''),review_remarks),
                   approved_by=?, approved_at=?, finalised_at=?, archived_at=?, updated_at=CURRENT_TIMESTAMP
               WHERE id=?""",
            (act, remarks.strip(), app_by, app_at, fin_at, arc_at, mid),
        )
    else:
        raise ValueError("action must be SUBMIT, APPROVED, RETURNED, FINALISED, or ARCHIVED.")

    after = dict(conn.execute("SELECT * FROM erp_smdc_meetings WHERE id=?", (mid,)).fetchone())
    ef.log_audit(conn, user=user, module_code="office", action=f"SMDC_{act}", entity_type="erp_smdc_meetings", entity_id=str(mid), summary=f"SMDC {mtg['meeting_no']} -> {act}", reason=remarks, after=after, ip=ip)
    conn.commit()
    return get_smdc_meeting_detail(conn, mid)


def export_smdc_meeting_pdf(conn: sqlite3.Connection, meeting_id: int) -> tuple[bytes, str]:
    det = get_smdc_meeting_detail(conn, meeting_id)
    m = det["meeting"]
    sch = dc.get_letterhead_config(conn)
    lines: list[tuple[float, bool, str]] = [
        (13, True, sch.get("school_name", "FULESHWARI GIRLS HS SCHOOL")),
        (9.5, False, f"{sch.get('school_address', 'Sivasagar, Assam')} | School Management & Development Committee (SMDC)"),
        (11, True, f"{m['doc_category'].upper()} — {m['meeting_no']}"),
        (9.5, False, "-" * 86),
        (10.0, True, f"Title: {m['meeting_title'][:76]}"),
        (10.0, False, f"Date: {m['meeting_date']}  |  Time: {m['meeting_time']}  |  Venue: {m['venue']}  |  Status: {m['status']}"),
        (10.0, False, f"Chairperson: {m['chairperson_name'] or sch.get('principal_name', 'Principal')} ({m['chairperson_designation']})"),
        (9.5, False, "-" * 86),
        (10.0, True, "1. Members Attendance:"),
    ]
    if det["attendance"]:
        for a in det["attendance"]:
            lines.append((9.5, False, f"  - {a['member_name']} ({a['role_designation']}) : {a['attendance_status']}"))
    else:
        lines.append((9.5, False, "  (No attendance rows recorded)"))

    lines.append((10.0, True, "2. Agenda & Discussions:"))
    for txt in ((m.get("agenda_summary") or "") + "\n" + (m.get("discussion_details") or "")).splitlines() or ["(Recorded offline)"]:
        for i in range(0, max(1, len(txt)), 82):
            lines.append((9.5, False, f"  {txt[i:i+82]}"))

    lines.append((10.0, True, "3. Resolutions & Action Responsibilities:"))
    if det["resolutions"]:
        for r in det["resolutions"]:
            lines.append((9.5, True, f"  [{r['resolution_no']}] ({r['status']}) Resp: {r['responsible_person'] or 'Office'} | Target: {r['target_date'] or '—'}"))
            for i in range(0, max(1, len(r["description"])), 78):
                lines.append((9.5, False, f"     {r['description'][i:i+78]}"))
            if r.get("action_taken_details"):
                lines.append((9.0, False, f"     Action Taken: {r['action_taken_details'][:70]}"))
    else:
        lines.append((9.5, False, "  (No resolutions recorded)"))

    lines.extend([
        (9.5, False, " "),
        (9.5, False, "-" * 86),
        (10.0, True, f"Approved By: {m['approved_by'] or 'Pending Approval'}        Chairperson / Principal Signature & Seal"),
    ])
    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", m["meeting_no"])
    return dc.build_multipage_pdf(lines, portrait=True), f"FGHS_SMDC_{safe}.pdf"


def export_smdc_resolutions_file(conn: sqlite3.Connection, *, fmt: str = "pdf") -> tuple[bytes, str, str]:
    rows = list_smdc_resolutions(conn)
    sch = dc.get_letterhead_config(conn)
    f = str(fmt or "pdf").strip().lower()
    if f == "xlsx":
        wb = Workbook()
        ws = wb.add_sheet("SMDC Resolutions ATR")
        st_h = wb.style(bold=True, color="FFFFFF", fill="1E3A8A", border=True, h="center")
        st_c = wb.style(border=True)
        ws.set(1, 1, f"{sch.get('school_name', 'FULESHWARI GIRLS HS SCHOOL')} — SMDC Resolution & Action Taken Register")
        headers = ["Resolution ID", "Date", "Meeting No", "Description", "Responsible Person", "Department", "Target Date", "Status", "Action Taken"]
        for ci, h in enumerate(headers, start=1):
            ws.set(3, ci, h, st_h)
            ws.widths[ci] = 20
        for ri, r in enumerate(rows, start=4):
            vals = [r["resolution_no"], r["resolution_date"], r["meeting_no"], r["description"], r["responsible_person"], r["assigned_department"], r["target_date"], r["status"], r["action_taken_details"]]
            for ci, v in enumerate(vals, start=1):
                ws.set(ri, ci, v, st_c)
        return wb.to_bytes(), f"FGHS_SMDC_Action_Taken_{_today()}.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

    lines: list[tuple[float, bool, str]] = [
        (13, True, sch.get("school_name", "FULESHWARI GIRLS HS SCHOOL")),
        (11, True, "SMDC RESOLUTION & ACTION TAKEN REPORT (ATR)"),
        (9.0, False, "-" * 108),
        (9.0, True, "Resolution ID      | Date       | Responsible       | Target     | Status      | Description / Action"),
        (9.0, False, "-" * 108),
    ]
    for r in rows[:100]:
        lines.append((8.5, False, f"{r['resolution_no'][:18].ljust(18)} | {r['resolution_date'][:10]} | {(r['responsible_person'] or '—')[:17].ljust(17)} | {(r['target_date'] or '—')[:10]} | {r['status'][:11].ljust(11)} | {r['description'][:36]}"))
    return dc.build_multipage_pdf(lines, portrait=False), f"FGHS_SMDC_Action_Taken_{_today()}.pdf", "application/pdf"


# --------------------------------------------------------------------------- Activity 4: Versioned Digital Archive
def _next_archive_uid(conn: sqlite3.Connection) -> str:
    yr = datetime.date.today().year
    seq = conn.execute("SELECT COUNT(*) FROM erp_digital_archive_items").fetchone()[0] + 1
    while True:
        cand = f"DOC-{yr}-{seq:04d}"
        if not conn.execute("SELECT 1 FROM erp_digital_archive_items WHERE archive_uid=?", (cand,)).fetchone():
            return cand
        seq += 1


def list_digital_archive(
    conn: sqlite3.Connection,
    user: dict,
    *,
    category: str | None = None,
    financial_year: str | None = None,
    status: str | None = None,
    q: str | None = None,
) -> list[dict]:
    dc.ensure_documents_schema(conn)
    role = user.get("role", "")
    is_privileged = role in ("super_admin", "principal", "auditor")
    is_staff_admin = role in ("super_admin", "principal", "office", "academic", "auditor")

    where = ["1=1"]
    args: list = []
    if not is_privileged:
        where.append("a.access_classification != 'CONFIDENTIAL'")
    if not is_staff_admin:
        where.append("a.access_classification = 'PUBLIC'")
    if category:
        where.append("a.category = ?")
        args.append(category.strip())
    if financial_year:
        where.append("a.financial_year = ?")
        args.append(financial_year.strip())
    if status:
        where.append("UPPER(a.status) = ?")
        args.append(status.strip().upper())
    if q:
        pat = f"%{q.strip()}%"
        where.append("(a.archive_uid LIKE ? OR a.title LIKE ? OR a.ref_no LIKE ? OR a.keywords LIKE ? OR a.category LIKE ? OR a.department LIKE ?)")
        args.extend([pat] * 6)

    return [
        dict(r)
        for r in conn.execute(
            f"""SELECT a.*, d.original_name, d.mime_type, d.size_bytes
                FROM erp_digital_archive_items a
                LEFT JOIN erp_documents d ON d.id = a.current_doc_id
                WHERE {' AND '.join(where)}
                ORDER BY a.id DESC LIMIT 200""",
            tuple(args),
        ).fetchall()
    ]


def get_digital_archive_detail(conn: sqlite3.Connection, archive_id: int, user: dict) -> dict:
    dc.ensure_documents_schema(conn)
    row = conn.execute("SELECT * FROM erp_digital_archive_items WHERE id=?", (int(archive_id),)).fetchone()
    if not row:
        raise LookupError("Digital archive item not found.")
    if row["access_classification"] == "CONFIDENTIAL" and user.get("role") not in ("super_admin", "principal", "auditor"):
        raise PermissionError("Confidential archive document access is restricted to Principal / Authorised Auditors.")
    if row["access_classification"] == "INTERNAL" and user.get("role") not in ("super_admin", "principal", "academic", "office", "auditor"):
        raise PermissionError("Internal school office document access denied.")
    versions = [dict(v) for v in conn.execute("SELECT * FROM erp_digital_archive_versions WHERE archive_id=? ORDER BY version_no DESC", (int(archive_id),)).fetchall()]
    return {"item": dict(row), "versions": versions}


def create_digital_archive_item(conn: sqlite3.Connection, data: dict, filename: str, raw_bytes: bytes, user: dict, *, ip: str = "") -> dict:
    dc.ensure_documents_schema(conn)
    b = data or {}
    title = str(b.get("title") or filename or "").strip()
    if not title or len(title) < 2:
        raise ValueError("Document Title is required.")
    fn, ext, mime = us.validate_file_signature(filename or "doc.pdf", raw_bytes, allowed_exts=ALLOWED_ARCHIVE_EXTS)

    cat = str(b.get("category") or "Other Official Documents").strip()
    acls = str(b.get("access_classification") or "INTERNAL").strip().upper()
    if acls not in ("PUBLIC", "INTERNAL", "CONFIDENTIAL"):
        acls = "INTERNAL"
    stat = str(b.get("status") or "ACTIVE").strip().upper()
    if stat not in ("DRAFT", "APPROVED", "ACTIVE", "ARCHIVED", "OBSOLETE"):
        stat = "ACTIVE"

    uid = _next_archive_uid(conn)
    sid = dc._active_session(conn, b.get("session_id"))["id"]
    ddate = str(b.get("doc_date") or _today()).strip()
    fy = str(b.get("financial_year") or dc._current_fy()).strip()

    cur = conn.execute(
        """INSERT INTO erp_digital_archive_items (
               archive_uid, title, category, doc_type, ref_no, doc_date, session_id, financial_year,
               department, keywords, description, access_classification, retention_category, status,
               current_version, uploaded_by
           ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?)""",
        (
            uid, title, cat, ext.lstrip(".").upper() or "FILE",
            str(b.get("ref_no") or "").strip(), ddate, sid, fy,
            str(b.get("department") or "Office Administration").strip(),
            str(b.get("keywords") or "").strip(), str(b.get("description") or "").strip(),
            acls, str(b.get("retention_category") or "PERMANENT").strip().upper(), stat,
            user.get("username", ""),
        ),
    )
    aid = cur.lastrowid
    doc_meta = ops._store_vault_attachment(
        conn, module_code="archive", entity_type="archive_item", entity_id=str(aid),
        subdir="archive", filename=fn,
        content_base64=base64.b64encode(raw_bytes).decode("ascii"),
        allowed_exts=ALLOWED_ARCHIVE_EXTS, max_bytes=gc.MAX_VAULT_BYTES,
        audit_action="ARCHIVE_FILE_STORE", audit_summary_prefix=f"Archived {uid} v1",
        user=user, ip=ip,
    )
    conn.execute("UPDATE erp_digital_archive_items SET current_doc_id=? WHERE id=?", (doc_meta["id"], aid))
    conn.execute(
        """INSERT INTO erp_digital_archive_versions (archive_id, version_no, vault_doc_id, file_name, file_size, revision_date, revised_by, revision_remarks)
           VALUES (?,1,?,?,?,?,?,?)""",
        (aid, doc_meta["id"], fn, len(raw_bytes), ddate, user.get("username", ""), str(b.get("revision_remarks") or "Initial upload").strip()),
    )
    ef.log_audit(conn, user=user, module_code="communication", action="ARCHIVE_UPLOAD", entity_type="erp_digital_archive_items", entity_id=str(aid), summary=f"Archived {uid} '{title}' [{cat}/{acls}]", ip=ip)
    conn.commit()
    return get_digital_archive_detail(conn, aid, user)


def check_in_archive_version(conn: sqlite3.Connection, archive_id: int, filename: str, raw_bytes: bytes, remarks: str, user: dict, *, ip: str = "") -> dict:
    """Create new version WITHOUT overwriting or deleting prior versions in vault."""
    dc.ensure_documents_schema(conn)
    aid = int(archive_id)
    row = conn.execute("SELECT * FROM erp_digital_archive_items WHERE id=?", (aid,)).fetchone()
    if not row:
        raise LookupError("Digital archive item not found.")
    if row["status"] == "OBSOLETE":
        raise ValueError("Cannot add versions to an OBSOLETE archive record.")
    fn, ext, mime = us.validate_file_signature(filename or "revision.pdf", raw_bytes, allowed_exts=ALLOWED_ARCHIVE_EXTS)
    new_ver = int(row["current_version"] or 1) + 1

    doc_meta = ops._store_vault_attachment(
        conn, module_code="archive", entity_type="archive_item", entity_id=str(aid),
        subdir="archive", filename=fn,
        content_base64=base64.b64encode(raw_bytes).decode("ascii"),
        allowed_exts=ALLOWED_ARCHIVE_EXTS, max_bytes=gc.MAX_VAULT_BYTES,
        audit_action="ARCHIVE_FILE_STORE", audit_summary_prefix=f"Archived {row['archive_uid']} v{new_ver}",
        user=user, ip=ip,
    )
    conn.execute(
        """INSERT INTO erp_digital_archive_versions (archive_id, version_no, vault_doc_id, file_name, file_size, revision_date, revised_by, revision_remarks)
           VALUES (?,?,?,?,?,?,?,?)""",
        (aid, new_ver, doc_meta["id"], fn, len(raw_bytes), _today(), user.get("username", ""), str(remarks or f"Revision v{new_ver}").strip()),
    )
    conn.execute(
        "UPDATE erp_digital_archive_items SET current_version=?, current_doc_id=?, doc_type=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
        (new_ver, doc_meta["id"], ext.lstrip(".").upper() or row["doc_type"], aid),
    )
    ef.log_audit(conn, user=user, module_code="communication", action="ARCHIVE_NEW_VERSION", entity_type="erp_digital_archive_items", entity_id=str(aid), summary=f"Checked in v{new_ver} for {row['archive_uid']} ({fn})", reason=remarks, ip=ip)
    conn.commit()
    return get_digital_archive_detail(conn, aid, user)


def transition_archive_status(conn: sqlite3.Connection, archive_id: int, new_status: str, remarks: str, user: dict, *, ip: str = "") -> dict:
    dc.ensure_documents_schema(conn)
    aid = int(archive_id)
    row = conn.execute("SELECT * FROM erp_digital_archive_items WHERE id=?", (aid,)).fetchone()
    if not row:
        raise LookupError("Digital archive item not found.")
    st = str(new_status or "").strip().upper()
    if st not in ("ACTIVE", "ARCHIVED", "OBSOLETE"):
        raise ValueError("status must be ACTIVE, ARCHIVED, or OBSOLETE.")
    if st in ("ARCHIVED", "OBSOLETE") and user.get("role") not in ("super_admin", "principal"):
        raise PermissionError("Only Principal or Super Administrator can archive or mark official documents obsolete.")
    conn.execute("UPDATE erp_digital_archive_items SET status=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (st, aid))
    ef.log_audit(conn, user=user, module_code="communication", action="ARCHIVE_STATUS", entity_type="erp_digital_archive_items", entity_id=str(aid), summary=f"{row['archive_uid']} status -> {st}", reason=remarks, ip=ip)
    conn.commit()
    return get_digital_archive_detail(conn, aid, user)


def download_digital_archive_version(conn: sqlite3.Connection, archive_id: int, user: dict, *, version_no: int | None = None, ip: str = "") -> tuple[bytes, str, str]:
    det = get_digital_archive_detail(conn, archive_id, user)
    item = det["item"]
    doc_id = item["current_doc_id"]
    if version_no:
        v = next((x for x in det["versions"] if x["version_no"] == int(version_no)), None)
        if not v:
            raise LookupError(f"Version v{version_no} not found.")
        doc_id = v["vault_doc_id"]
    raw, fname, mime = stu.read_vault_document(conn, int(doc_id), expected_module="archive", actor_user=user, ip=ip)
    conn.execute("UPDATE erp_digital_archive_items SET download_count = download_count + 1 WHERE id=?", (int(archive_id),))
    conn.commit()
    return raw, fname, mime
