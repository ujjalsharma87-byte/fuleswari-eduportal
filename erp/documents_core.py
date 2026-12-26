"""Documents & Reports Core (Stages 1 & 2): Migration 028, Dashboard, Templates, Official Letters, Notices, Multi-Page PDF & DOCX."""

import datetime
import io
import json
import re
import sqlite3
import zipfile
from xml.sax.saxutils import escape as xml_escape

import admin_modules
from . import admin_ops as ops
from . import foundation as ef
from . import gunotsav_comm as gc

# 13 Official Letter Categories (prompt specification)
LETTER_CATEGORIES = [
    ("INSPECTOR_OF_SCHOOLS", "Letter to Inspector of Schools"),
    ("DIRECTOR_OF_EDUCATION", "Letter to Director of Education"),
    ("DISTRICT_ADMINISTRATION", "Letter to District Administration"),
    ("ASSEB_AHSEC", "Letter to ASSEB / AHSEC"),
    ("SSA_SAMAGRA_SHIKSHA", "Letter to SSA / Samagra Shiksha"),
    ("DDMA", "Letter to DDMA"),
    ("GOVT_DEPARTMENTS", "Letter to Government Departments"),
    ("CSR_FUNDING", "CSR / Funding Proposal Letters"),
    ("AUDIT_CORRESPONDENCE", "Audit Correspondence"),
    ("PM_POSHAN_CORRESPONDENCE", "PM POSHAN Correspondence"),
    ("STAFF_OFFICIAL", "Staff Official Letters"),
    ("STUDENT_RELATED", "Student-Related Letters"),
    ("GENERAL_OFFICE", "General Office Correspondence"),
]
VALID_LETTER_CAT_CODES = {c for c, _ in LETTER_CATEGORIES}

# 12 Notice Categories mapped cleanly onto erp_announcements.category
NOTICE_CATEGORIES = [
    ("GENERAL", "General Notice", "ANNOUNCEMENT"),
    ("EXAMINATION", "Examination Notice", "EXAM_NOTICE"),
    ("HOLIDAY", "Holiday Notice", "HOLIDAY_ALERT"),
    ("ADMISSION", "Admission Notice", "ANNOUNCEMENT"),
    ("STAFF", "Staff Notice", "TEACHER_CIRCULAR"),
    ("STUDENT", "Student Notice", "ANNOUNCEMENT"),
    ("PARENT", "Parent Notice", "ANNOUNCEMENT"),
    ("MEETING", "Meeting Notice", "SMDC_NOTICE"),
    ("GUNOTSAV", "Gunotsav Notice", "EVENT_REMINDER"),
    ("SCHOOL_EVENT", "School Event Notice", "EVENT_REMINDER"),
    ("ELECTION", "Election Notice", "ANNOUNCEMENT"),
    ("EMERGENCY", "Emergency Notice", "HOLIDAY_ALERT"),
]
NOTICE_CAT_MAP = {c: (lbl, ann_cat) for c, lbl, ann_cat in NOTICE_CATEGORIES}

ARCHIVE_CATEGORIES = [
    "Official Letters",
    "Notices",
    "Gunotsav Records",
    "UDISE+ Records",
    "MIS Reports",
    "SMDC Documents",
    "Audit Records",
    "Financial Documents",
    "Student Records",
    "Staff Records",
    "Examination Records",
    "PM POSHAN Records",
    "Government Orders",
    "Circulars",
    "Inspection Reports",
    "School Development Documents",
    "Other Official Documents",
]

SMDC_CATEGORIES = [
    "SMDC Meeting Notice",
    "SMDC Meeting Agenda",
    "SMDC Meeting Proceedings",
    "SMDC Meeting Minutes",
    "SMDC Attendance Register",
    "Committee Formation Order",
    "Committee Member List",
    "Resolution Register",
    "Action Taken Report",
    "School Development Plan",
    "Annual School Development Report",
    "Fund Utilisation Report",
    "Purchase Committee Proceedings",
    "Inspection Committee Reports",
    "Parent-Teacher Meeting Documents",
    "Mega PTM Documents",
    "Event Committee Documents",
    "Other School Committee Documents",
]


def _today() -> str:
    return datetime.date.today().isoformat()


def _now_ts() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def _ensure_col(conn: sqlite3.Connection, table: str, col: str, ddl: str) -> None:
    cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if col not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")


def _current_fy() -> str:
    t = datetime.date.today()
    y = t.year if t.month >= 4 else t.year - 1
    return f"{y}-{str(y + 1)[-2:]}"


def _active_session(conn: sqlite3.Connection, session_id=None) -> dict:
    if session_id:
        row = conn.execute("SELECT * FROM academic_sessions WHERE id=?", (int(session_id),)).fetchone()
        if row:
            return dict(row)
    act = admin_modules.get_active_session(conn)
    if act:
        return dict(act)
    row = conn.execute("SELECT * FROM academic_sessions ORDER BY id DESC LIMIT 1").fetchone()
    if row:
        return dict(row)
    return {"id": 1, "session_name": f"{datetime.date.today().year}-{str(datetime.date.today().year + 1)[-2:]}"}


# --------------------------------------------------------------------------- PDF & OOXML (.docx) Generators
def _pdf_esc(txt: str) -> str:
    safe = (txt or "").encode("ascii", "replace").decode("ascii")
    return safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build_multipage_pdf(
    lines: list[tuple[float, bool, str]],
    *,
    portrait: bool = True,
    footer_left: str = "Fuleswari Girls' HS School, Sivasagar, Assam",
) -> bytes:
    """Render a clean multi-page %PDF-1.4 document with page numbers and letterhead support."""
    w, h = (612, 842) if portrait else (842, 612)
    y_top = h - 48
    y_bottom = 52

    pages: list[list[tuple[float, bool, int, str]]] = [[]]
    y = y_top
    for fsize, bold, txt in lines:
        step = 18 if fsize >= 11.5 else (14 if fsize >= 9.5 else 12)
        if y - step < y_bottom:
            pages.append([])
            y = y_top
        pages[-1].append((fsize, bold, y, txt))
        y -= step

    total_pages = max(1, len(pages))
    objs: list[bytes] = [
        b"",  # 1 Catalog placeholder
        b"",  # 2 Pages placeholder
        b"3 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Courier >> endobj\n",
        b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Courier-Bold >> endobj\n",
    ]
    page_obj_ids = []
    next_id = 5
    for idx, p_lines in enumerate(pages, start=1):
        page_id = next_id
        cont_id = next_id + 1
        next_id += 2
        page_obj_ids.append(page_id)

        cmds = ["BT"]
        for fsize, bold, yy, txt in p_lines:
            font = "/F2" if bold else "/F1"
            cmds.append(f"{font} {fsize} Tf 1 0 0 1 38 {yy} Tm ({_pdf_esc(txt)}) Tj")
        # Footer + page number
        cmds.append(f"/F1 8 Tf 1 0 0 1 38 28 Tm ({_pdf_esc(footer_left)}) Tj")
        cmds.append(f"/F2 8 Tf 1 0 0 1 {w - 92} 28 Tm ({_pdf_esc(f'Page {idx} of {total_pages}')}) Tj")
        cmds.append("ET")
        stream_bytes = "\n".join(cmds).encode("ascii")

        objs.append(
            f"{page_id} 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 {w} {h}] "
            f"/Contents {cont_id} 0 R /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> >> endobj\n".encode("ascii")
        )
        objs.append(
            f"{cont_id} 0 obj << /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream endobj\n"
        )

    kids = " ".join(f"{pid} 0 R" for pid in page_obj_ids)
    objs[0] = b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
    objs[1] = f"2 0 obj << /Type /Pages /Kids [{kids}] /Count {len(page_obj_ids)} >> endobj\n".encode("ascii")

    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for o in objs:
        offsets.append(len(out))
        out.extend(o)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii"))
    return bytes(out)


def build_docx_bytes(
    *,
    doc_title: str,
    letterhead_lines: list[str],
    meta_lines: list[str],
    paragraphs: list[str],
    footer_lines: list[str],
) -> bytes:
    """Create a standards-compliant OOXML (.docx) document using Python stdlib only."""
    def _p(text: str, *, bold: bool = False, size_half_pt: int = 22, center: bool = False) -> str:
        jc = '<w:jc w:val="center"/>' if center else ""
        b_tag = "<w:b/>" if bold else ""
        rpr = f'<w:rPr>{b_tag}<w:sz w:val="{size_half_pt}"/><w:szCs w:val="{size_half_pt}"/></w:rPr>'
        ppr = f"<w:pPr>{jc}<w:spacing w:after=\"120\"/></w:pPr>"
        return f'<w:p>{ppr}<w:r>{rpr}<w:t xml:space="preserve">{xml_escape(text or "")}</w:t></w:r></w:p>'

    body_parts = []
    for idx, lh in enumerate(letterhead_lines):
        body_parts.append(_p(lh, bold=(idx == 0), size_half_pt=(28 if idx == 0 else 20), center=True))
    body_parts.append(_p(doc_title, bold=True, size_half_pt=24, center=True))
    body_parts.append(_p("-" * 72, size_half_pt=18, center=True))
    for m in meta_lines:
        body_parts.append(_p(m, bold=False, size_half_pt=20))
    body_parts.append(_p(""))
    for para in paragraphs:
        for line in str(para or "").splitlines() or [""]:
            body_parts.append(_p(line, size_half_pt=22))
    body_parts.append(_p(""))
    for fl in footer_lines:
        body_parts.append(_p(fl, bold=True, size_half_pt=20))

    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f'<w:body>{"".join(body_parts)}<w:sectPr><w:pgSz w:w="11906" w:h="16838"/></w:sectPr></w:body>'
        '</w:document>'
    ).encode("utf-8")

    content_types = (
        b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        b'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        b'<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        b'<Default Extension="xml" ContentType="application/xml"/>'
        b'<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        b'</Types>'
    )
    rels = (
        b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        b'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        b'<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        b'</Relationships>'
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("word/document.xml", doc_xml)
    return buf.getvalue()


# --------------------------------------------------------------------------- Migration 028
def ensure_documents_schema(conn: sqlite3.Connection) -> None:
    """Apply idempotent migration 028_documents_reports_v2 preserving all existing rows."""
    ops.ensure_admin_ops_schema(conn)
    gc.ensure_gunotsav_comm_schema(conn)

    if not conn.execute("SELECT 1 FROM schema_migrations WHERE version='028_documents_reports_v2'").fetchone():
        # Extend existing erp_office_records cleanly
        for col, ddl in (
            ("letter_category", "TEXT DEFAULT 'GENERAL_OFFICE'"),
            ("recipient_name", "TEXT DEFAULT ''"),
            ("recipient_designation", "TEXT DEFAULT ''"),
            ("recipient_office", "TEXT DEFAULT ''"),
            ("recipient_address", "TEXT DEFAULT ''"),
            ("salutation", "TEXT DEFAULT 'Sir/Madam,'"),
            ("reference_note", "TEXT DEFAULT ''"),
            ("enclosures", "TEXT DEFAULT ''"),
            ("copy_to", "TEXT DEFAULT ''"),
            ("signatory_name", "TEXT DEFAULT ''"),
            ("signatory_designation", "TEXT DEFAULT 'Principal'"),
            ("financial_year", "TEXT DEFAULT ''"),
            ("department", "TEXT DEFAULT 'Office Administration'"),
            ("deadline_date", "TEXT DEFAULT ''"),
            ("archived_at", "TEXT DEFAULT ''"),
            ("archive_item_id", "INTEGER"),
        ):
            _ensure_col(conn, "erp_office_records", col, ddl)

        # Extend existing erp_announcements cleanly for formal Notice Generator
        for col, ddl in (
            ("notice_no", "TEXT DEFAULT ''"),
            ("notice_type", "TEXT DEFAULT 'GENERAL'"),
            ("applicable_classes", "TEXT DEFAULT ''"),
            ("event_time", "TEXT DEFAULT ''"),
            ("venue", "TEXT DEFAULT ''"),
            ("issuing_authority", "TEXT DEFAULT 'Principal'"),
            ("scheduled_publish_at", "TEXT DEFAULT ''"),
        ):
            _ensure_col(conn, "erp_announcements", col, ddl)

        conn.executescript("""
            CREATE TABLE IF NOT EXISTS erp_document_templates (
                id INTEGER PRIMARY KEY,
                template_code TEXT NOT NULL UNIQUE,
                template_name TEXT NOT NULL,
                doc_kind TEXT NOT NULL CHECK (doc_kind IN ('LETTER','NOTICE','SMDC','REPORT')),
                category_code TEXT NOT NULL,
                language TEXT NOT NULL DEFAULT 'EN' CHECK (language IN ('EN','AS','BILINGUAL')),
                default_subject TEXT DEFAULT '',
                default_salutation TEXT DEFAULT 'Sir/Madam,',
                default_body TEXT DEFAULT '',
                default_assamese TEXT DEFAULT '',
                usage_count INTEGER NOT NULL DEFAULT 0,
                is_system INTEGER NOT NULL DEFAULT 1,
                created_by TEXT DEFAULT '',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS erp_smdc_meetings (
                id INTEGER PRIMARY KEY,
                session_id INTEGER REFERENCES academic_sessions(id) ON DELETE SET NULL,
                financial_year TEXT DEFAULT '',
                meeting_no TEXT NOT NULL UNIQUE,
                doc_category TEXT NOT NULL DEFAULT 'SMDC Meeting Minutes',
                meeting_title TEXT NOT NULL,
                meeting_date TEXT NOT NULL,
                meeting_time TEXT DEFAULT '11:00 AM',
                venue TEXT DEFAULT 'School Conference Hall',
                chairperson_name TEXT DEFAULT '',
                chairperson_designation TEXT DEFAULT 'Chairperson / Principal',
                agenda_summary TEXT DEFAULT '',
                discussion_details TEXT DEFAULT '',
                next_meeting_date TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT 'DRAFT' CHECK (
                    status IN ('DRAFT','SUBMITTED','RETURNED','APPROVED','FINALISED','ARCHIVED')
                ),
                review_remarks TEXT DEFAULT '',
                created_by TEXT DEFAULT '',
                approved_by TEXT DEFAULT '',
                approved_at TEXT DEFAULT '',
                finalised_at TEXT DEFAULT '',
                archived_at TEXT DEFAULT '',
                office_record_id INTEGER REFERENCES erp_office_records(id) ON DELETE SET NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS erp_smdc_members_attendance (
                id INTEGER PRIMARY KEY,
                meeting_id INTEGER NOT NULL REFERENCES erp_smdc_meetings(id) ON DELETE CASCADE,
                member_name TEXT NOT NULL,
                role_designation TEXT DEFAULT 'Member',
                member_category TEXT DEFAULT 'PARENT_COMMUNITY',
                contact_phone TEXT DEFAULT '',
                attendance_status TEXT NOT NULL DEFAULT 'PRESENT' CHECK (attendance_status IN ('PRESENT','ABSENT','EXCUSED')),
                remarks TEXT DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS erp_smdc_resolutions (
                id INTEGER PRIMARY KEY,
                meeting_id INTEGER NOT NULL REFERENCES erp_smdc_meetings(id) ON DELETE CASCADE,
                resolution_no TEXT NOT NULL,
                resolution_date TEXT NOT NULL,
                description TEXT NOT NULL,
                responsible_person TEXT DEFAULT '',
                assigned_department TEXT DEFAULT '',
                target_date TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN','IN_PROGRESS','COMPLETED','DEFERRED','CANCELLED')),
                action_taken_details TEXT DEFAULT '',
                supporting_doc_id INTEGER REFERENCES erp_documents(id) ON DELETE SET NULL,
                updated_by TEXT DEFAULT '',
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS erp_digital_archive_items (
                id INTEGER PRIMARY KEY,
                archive_uid TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'Other Official Documents',
                doc_type TEXT NOT NULL DEFAULT 'PDF',
                ref_no TEXT DEFAULT '',
                doc_date TEXT NOT NULL,
                session_id INTEGER REFERENCES academic_sessions(id) ON DELETE SET NULL,
                financial_year TEXT DEFAULT '',
                department TEXT DEFAULT 'Office Administration',
                keywords TEXT DEFAULT '',
                description TEXT DEFAULT '',
                access_classification TEXT NOT NULL DEFAULT 'INTERNAL' CHECK (
                    access_classification IN ('PUBLIC','INTERNAL','CONFIDENTIAL')
                ),
                retention_category TEXT DEFAULT 'PERMANENT',
                status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('DRAFT','APPROVED','ACTIVE','ARCHIVED','OBSOLETE')),
                current_version INTEGER NOT NULL DEFAULT 1,
                current_doc_id INTEGER REFERENCES erp_documents(id) ON DELETE SET NULL,
                source_entity_type TEXT DEFAULT '',
                source_entity_id TEXT DEFAULT '',
                download_count INTEGER NOT NULL DEFAULT 0,
                uploaded_by TEXT DEFAULT '',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS erp_digital_archive_versions (
                id INTEGER PRIMARY KEY,
                archive_id INTEGER NOT NULL REFERENCES erp_digital_archive_items(id) ON DELETE CASCADE,
                version_no INTEGER NOT NULL,
                vault_doc_id INTEGER REFERENCES erp_documents(id) ON DELETE SET NULL,
                file_name TEXT DEFAULT '',
                file_size INTEGER NOT NULL DEFAULT 0,
                revision_date TEXT NOT NULL,
                revised_by TEXT DEFAULT '',
                revision_remarks TEXT DEFAULT '',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(archive_id, version_no)
            );

            CREATE TABLE IF NOT EXISTS erp_official_report_submissions (
                id INTEGER PRIMARY KEY,
                report_suite TEXT NOT NULL CHECK (report_suite IN ('GUNOTSAV','UDISE','MIS')),
                category_key TEXT NOT NULL,
                category_title TEXT NOT NULL,
                session_id INTEGER REFERENCES academic_sessions(id) ON DELETE SET NULL,
                financial_year TEXT DEFAULT '',
                completeness_pct REAL NOT NULL DEFAULT 0,
                missing_alerts_json TEXT DEFAULT '[]',
                snapshot_json TEXT DEFAULT '{}',
                notes TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT 'DRAFT' CHECK (status IN ('DRAFT','SUBMITTED','RETURNED','APPROVED','FINALISED','ARCHIVED')),
                review_remarks TEXT DEFAULT '',
                prepared_by TEXT DEFAULT '',
                approved_by TEXT DEFAULT '',
                approved_at TEXT DEFAULT '',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE INDEX IF NOT EXISTS idx_doc_arch_cat ON erp_digital_archive_items(category, status, access_classification);
            CREATE INDEX IF NOT EXISTS idx_smdc_res_status ON erp_smdc_resolutions(meeting_id, status);
        """)

        seed_tpls = [
            ("LTR_INSPECTOR_SCHOOLS", "Submission / Proposal to Inspector of Schools", "LETTER", "INSPECTOR_OF_SCHOOLS", "EN",
             "Submission of Academic / Infrastructure Proposal for Fuleswari Girls' HS School", "Sir/Madam,",
             "With reference to the subject cited above, I have the honour to forward herewith the necessary school particulars from Fuleswari Girls' Higher Secondary School, Sivasagar for your kind perusal and necessary action.", "", 1),
            ("LTR_ASSEB_AHSEC", "Official Correspondence to ASSEB / AHSEC", "LETTER", "ASSEB_AHSEC", "EN",
             "Examination Registration / Practical Centre Particulars (HSLC / HS)", "Respected Sir/Madam,",
             "Kindly find enclosed the verified candidate and practical examination particulars of Fuleswari Girls' HS School, Sivasagar for the current academic session.", "", 1),
            ("LTR_SSA_SAMAGRA", "Letter to SSA / Samagra Shiksha Sivasagar", "LETTER", "SSA_SAMAGRA_SHIKSHA", "EN",
             "Utilisation & Physical Progress under Samagra Shiksha Abhiyan", "Sir/Madam,",
             "I am submitting herewith the physical and financial progress report of grants utilised at Fuleswari Girls' HS School, Sivasagar.", "", 1),
            ("LTR_PM_POSHAN", "PM POSHAN Mid-Day Meal Compliance Letter", "LETTER", "PM_POSHAN_CORRESPONDENCE", "EN",
             "Monthly PM POSHAN Consumption & Beneficiary Certificate", "Sir/Madam,",
             "Enclosed please find the verified monthly PM POSHAN food-grain consumption and daily beneficiary summary of Fuleswari Girls' HS School, Sivasagar.", "", 1),
            ("LTR_STAFF_OFFICIAL", "Official Communication to Teaching / Non-Teaching Staff", "LETTER", "STAFF_OFFICIAL", "EN",
             "Assignment of Academic / Administrative / Examination Responsibilities", "Dear Sir/Madam,",
             "You are hereby requested to undertake the assigned institutional responsibility diligently in accordance with school academic guidelines.", "", 1),
            ("NTC_EXAM_GEN", "Formal Examination Schedule Notice", "NOTICE", "EXAMINATION", "BILINGUAL",
             "Notification Regarding School Examination Schedule & Instructions", "",
             "All students of Classes VI to XII are hereby informed that the upcoming school examination routine has been published on the EduPortal Notice Board. Regular attendance and ID card compliance are mandatory.",
             "ষষ্ঠৰ পৰা দ্বাদশ শ্ৰেণীৰ সকলো ছাত্ৰীক জনোৱা যায় যে আগন্তুক বিদ্যালয় পৰীক্ষাৰ সময়সূচী প্ৰকাশ কৰা হৈছে।", 1),
            ("NTC_HOLIDAY_AS", "Bilingual School Holiday & Reopening Notice", "NOTICE", "HOLIDAY", "BILINGUAL",
             "Notice: Scheduled School Holiday & Reopening Date", "",
             "It is notified for all students, teachers, staff and guardians that the school shall remain closed on the date specified below and resume normal classes on the next working day.",
             "সকলো ছাত্ৰী, শিক্ষক-কৰ্মচাৰী আৰু অভিভাৱকক জনোৱা যায় যে নিৰ্ধাৰিত তাৰিখত বিদ্যালয় বন্ধ থাকিব।", 1),
            ("NTC_GUNOTSAV_PREP", "Gunotsav Assessment Preparation Circular", "NOTICE", "GUNOTSAV", "BILINGUAL",
             "Preparation & Document Readiness Notice for Gunotsav", "",
             "All Nodal Teachers, Class Teachers and Department In-Charges are requested to keep updated classroom, library, WASH and assessment records ready for Gunotsav inspection.",
             "গুণোৎসৱৰ বাবে সকলো ন'ডেল শিক্ষক আৰু শ্ৰেণী শিক্ষকে নথিপত্ৰসমূহ সাজু ৰাখিবলৈ অনুৰোধ জনোৱা হ'ল।", 1),
            ("NTC_SMDC_MTG", "SMDC Committee Meeting Notice", "NOTICE", "MEETING", "EN",
             "Notice for School Management & Development Committee (SMDC) Meeting", "",
             "All Honourable Members of the School Management & Development Committee (SMDC) are cordially invited to attend the scheduled meeting at the School Conference Hall.", "", 1),
        ]
        for tc, tn, dk, cc, lang, subj, sal, bdy, bas, sys_f in seed_tpls:
            conn.execute(
                """INSERT OR IGNORE INTO erp_document_templates
                   (template_code, template_name, doc_kind, category_code, language, default_subject, default_salutation, default_body, default_assamese, is_system, created_by)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (tc, tn, dk, cc, lang, subj, sal, bdy, bas, sys_f, "system"),
            )

        conn.execute("INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)", ("028_documents_reports_v2",))
        conn.commit()


def get_letterhead_config(conn: sqlite3.Connection) -> dict:
    ensure_documents_schema(conn)
    prof = admin_modules.get_school_profile(conn)
    prof.setdefault("assamese_name", "ফুলেশ্বৰী উচ্চতৰ মাধ্যমিক বালিকা বিদ্যালয়")
    prof.setdefault("established_year", "1915")
    return prof


def save_letterhead_config(conn: sqlite3.Connection, body: dict, user: dict, *, ip: str = "") -> dict:
    ensure_documents_schema(conn)
    if user.get("role") not in ("super_admin", "principal"):
        raise PermissionError("Only Principal or Super Administrator can update verified school letterhead settings.")
    updated = admin_modules.update_school_profile(conn, body or {})
    ef.log_audit(conn, user=user, module_code="communication", action="LETTERHEAD_UPDATE", entity_type="settings", entity_id="school_profile", summary="Updated official school letterhead configuration", after=updated, ip=ip)
    conn.commit()
    return updated


# --------------------------------------------------------------------------- Dashboard & Catalogs
def list_document_templates(conn: sqlite3.Connection, *, doc_kind: str | None = None) -> list[dict]:
    ensure_documents_schema(conn)
    w = "WHERE doc_kind=?" if doc_kind else ""
    args = (str(doc_kind).strip().upper(),) if doc_kind else ()
    return [dict(r) for r in conn.execute(f"SELECT * FROM erp_document_templates {w} ORDER BY usage_count DESC, is_system DESC, template_name", args).fetchall()]


def save_document_template(conn: sqlite3.Connection, data: dict, user: dict, *, ip: str = "") -> dict:
    ensure_documents_schema(conn)
    b = data or {}
    tname = str(b.get("template_name") or "").strip()
    dk = str(b.get("doc_kind") or "LETTER").strip().upper()
    cc = str(b.get("category_code") or "GENERAL_OFFICE").strip().upper()
    if not tname:
        raise ValueError("Template name is required.")
    if dk not in ("LETTER", "NOTICE", "SMDC", "REPORT"):
        raise ValueError("doc_kind must be LETTER, NOTICE, SMDC, or REPORT.")
    code = re.sub(r"[^A-Z0-9_]", "_", str(b.get("template_code") or tname[:28]).strip().upper())
    lang = str(b.get("language") or "EN").strip().upper()
    conn.execute(
        """INSERT INTO erp_document_templates
               (template_code, template_name, doc_kind, category_code, language, default_subject, default_salutation, default_body, default_assamese, is_system, created_by)
           VALUES (?,?,?,?,?,?,?,?,?,0,?)
           ON CONFLICT(template_code) DO UPDATE SET
               template_name=excluded.template_name, category_code=excluded.category_code,
               language=excluded.language, default_subject=excluded.default_subject,
               default_salutation=excluded.default_salutation, default_body=excluded.default_body,
               default_assamese=excluded.default_assamese""",
        (code, tname, dk, cc, lang if lang in ("EN", "AS", "BILINGUAL") else "EN",
         str(b.get("default_subject") or "").strip(), str(b.get("default_salutation") or "Sir/Madam,").strip(),
         str(b.get("default_body") or "").strip(), str(b.get("default_assamese") or "").strip(), user.get("username", "")),
    )
    row = dict(conn.execute("SELECT * FROM erp_document_templates WHERE template_code=?", (code,)).fetchone())
    ef.log_audit(conn, user=user, module_code="communication", action="DOC_TEMPLATE_SAVE", entity_type="erp_document_templates", entity_id=str(row["id"]), summary=f"Saved document template '{tname}'", after=row, ip=ip)
    conn.commit()
    return row


def get_documents_dashboard(conn: sqlite3.Connection, user: dict) -> dict:
    ensure_documents_schema(conn)
    act = _active_session(conn)
    sid = act["id"]
    role = user.get("role", "")
    allow_conf = role in ("super_admin", "principal", "auditor")

    letters_cnt = conn.execute("SELECT COUNT(*) FROM erp_office_records WHERE session_id=? AND record_type IN ('OFFICIAL_LETTER','OFFICE_ORDER','INWARD_MAIL','OUTWARD_MAIL')", (sid,)).fetchone()[0]
    notices_cnt = conn.execute("SELECT COUNT(*) FROM erp_announcements WHERE session_id=?", (sid,)).fetchone()[0]
    gun_subs = conn.execute("SELECT COUNT(*) FROM erp_official_report_submissions WHERE report_suite='GUNOTSAV'").fetchone()[0]
    gun_items = conn.execute("SELECT COUNT(*) FROM erp_gunotsav_items WHERE status != 'NOT_STARTED'").fetchone()[0]
    udise_cnt = conn.execute("SELECT COUNT(*) FROM erp_official_report_submissions WHERE report_suite='UDISE'").fetchone()[0]
    mis_cnt = conn.execute("SELECT COUNT(*) FROM erp_official_report_submissions WHERE report_suite='MIS'").fetchone()[0]
    smdc_cnt = conn.execute("SELECT COUNT(*) FROM erp_smdc_meetings").fetchone()[0] + conn.execute("SELECT COUNT(*) FROM erp_office_records WHERE session_id=? AND record_type='SMDC_MINUTE'", (sid,)).fetchone()[0]
    arch_cnt = conn.execute("SELECT COUNT(*) FROM erp_digital_archive_items WHERE status IN ('ACTIVE','ARCHIVED','APPROVED')").fetchone()[0]

    # Workflow summary counts
    draft_cnt = (
        conn.execute("SELECT COUNT(*) FROM erp_office_records WHERE session_id=? AND COALESCE(workflow_stage,'DRAFT') IN ('DRAFT','RETURNED')", (sid,)).fetchone()[0]
        + conn.execute("SELECT COUNT(*) FROM erp_announcements WHERE session_id=? AND publish_status='DRAFT'", (sid,)).fetchone()[0]
        + conn.execute("SELECT COUNT(*) FROM erp_smdc_meetings WHERE status IN ('DRAFT','RETURNED')").fetchone()[0]
    )
    pending_cnt = (
        conn.execute("SELECT COUNT(*) FROM erp_office_records WHERE session_id=? AND workflow_stage='VERIFIED'", (sid,)).fetchone()[0]
        + conn.execute("SELECT COUNT(*) FROM erp_smdc_meetings WHERE status='SUBMITTED'").fetchone()[0]
        + conn.execute("SELECT COUNT(*) FROM erp_official_report_submissions WHERE status='SUBMITTED'").fetchone()[0]
    )
    pub_cnt = (
        conn.execute("SELECT COUNT(*) FROM erp_office_records WHERE session_id=? AND workflow_stage IN ('APPROVED','ISSUED')", (sid,)).fetchone()[0]
        + conn.execute("SELECT COUNT(*) FROM erp_announcements WHERE session_id=? AND publish_status='PUBLISHED'", (sid,)).fetchone()[0]
        + conn.execute("SELECT COUNT(*) FROM erp_smdc_meetings WHERE status IN ('APPROVED','FINALISED')").fetchone()[0]
    )
    total_docs = int(letters_cnt + notices_cnt + gun_subs + udise_cnt + smdc_cnt + arch_cnt)

    recent_letters = [
        dict(r) for r in conn.execute(
            "SELECT id, ref_no, record_type, letter_category, record_date, subject, counterparty, COALESCE(workflow_stage,'DRAFT') AS workflow_stage, created_by, updated_at FROM erp_office_records WHERE session_id=? ORDER BY id DESC LIMIT 8",
            (sid,),
        ).fetchall()
    ]
    recent_updated = [
        dict(r) for r in conn.execute(
            "SELECT id, archive_uid, title, category, doc_type, doc_date, status, current_version, access_classification, uploaded_by, updated_at FROM erp_digital_archive_items WHERE (?=1 OR access_classification != 'CONFIDENTIAL') ORDER BY updated_at DESC, id DESC LIMIT 8",
            (1 if allow_conf else 0,),
        ).fetchall()
    ]
    pending_list = []
    for r in conn.execute("SELECT id, ref_no, subject, record_date, created_by FROM erp_office_records WHERE session_id=? AND workflow_stage='VERIFIED' ORDER BY id DESC LIMIT 6", (sid,)).fetchall():
        pending_list.append({"kind": "LETTER", "id": r["id"], "ref": r["ref_no"], "title": r["subject"], "date": r["record_date"], "by": r["created_by"]})
    for m in conn.execute("SELECT id, meeting_no, meeting_title, meeting_date, created_by FROM erp_smdc_meetings WHERE status='SUBMITTED' ORDER BY id DESC LIMIT 6").fetchall():
        pending_list.append({"kind": "SMDC", "id": m["id"], "ref": m["meeting_no"], "title": m["meeting_title"], "date": m["meeting_date"], "by": m["created_by"]})
    for rep in conn.execute("SELECT id, report_suite, category_title, updated_at, prepared_by FROM erp_official_report_submissions WHERE status='SUBMITTED' ORDER BY id DESC LIMIT 6").fetchall():
        pending_list.append({"kind": rep["report_suite"], "id": rep["id"], "ref": rep["report_suite"], "title": rep["category_title"], "date": str(rep["updated_at"])[:10], "by": rep["prepared_by"]})

    pub_notices = gc.list_announcements(conn, user, include_drafts=False)[:6]
    deadlines = [
        dict(r) for r in conn.execute(
            "SELECT 'LETTER' AS source, ref_no AS ref, subject AS title, deadline_date AS due_date FROM erp_office_records WHERE deadline_date != '' AND deadline_date >= ? ORDER BY deadline_date LIMIT 6",
            (_today(),),
        ).fetchall()
    ] + [
        dict(r) for r in conn.execute(
            "SELECT 'SMDC_RESOLUTION' AS source, resolution_no AS ref, description AS title, target_date AS due_date FROM erp_smdc_resolutions WHERE status IN ('OPEN','IN_PROGRESS') AND target_date != '' ORDER BY target_date LIMIT 6"
        ).fetchall()
    ]

    return {
        "session": act,
        "letterhead": get_letterhead_config(conn),
        "kpis": {
            "total_documents": total_docs,
            "official_letters": int(letters_cnt),
            "notices": int(notices_cnt),
            "gunotsav_documents": int(gun_subs) if gun_subs else int(gun_items),
            "udise_reports": int(udise_cnt),
            "mis_reports": int(mis_cnt),
            "smdc_documents": int(smdc_cnt),
            "archived_files": int(arch_cnt),
            "draft_documents": int(draft_cnt),
            "pending_approval": int(pending_cnt),
            "published_documents": int(pub_cnt),
        },
        "recent_created": recent_letters,
        "recent_updated": recent_updated,
        "pending_approvals": pending_list,
        "published_notices": pub_notices,
        "frequent_templates": list_document_templates(conn)[:6],
        "upcoming_deadlines": sorted(deadlines, key=lambda x: x["due_date"])[:8],
    }


# --------------------------------------------------------------------------- Activity 1A: Official Letters (13 Categories)
def _generate_letter_ref(conn: sqlite3.Connection, record_type: str, record_date: str) -> str:
    yr = (record_date or _today())[:4]
    code_map = {
        "OFFICIAL_LETTER": "LTR",
        "OFFICE_ORDER": "ORD",
        "INWARD_MAIL": "INW",
        "OUTWARD_MAIL": "OUT",
        "SMDC_MINUTE": "SMDC",
        "NOTICE": "NTC",
    }
    pfx = code_map.get(record_type, "LTR")
    seq = conn.execute("SELECT COUNT(*) FROM erp_office_records").fetchone()[0] + 1
    while True:
        cand = f"FGHS/{pfx}/{yr}/{seq:03d}"
        if not conn.execute("SELECT 1 FROM erp_office_records WHERE LOWER(ref_no)=LOWER(?)", (cand,)).fetchone():
            return cand
        seq += 1


def list_official_letters(
    conn: sqlite3.Connection,
    *,
    session_id=None,
    letter_category=None,
    record_type=None,
    workflow_stage=None,
    financial_year=None,
    department=None,
    q=None,
    include_archived: bool = False,
) -> list[dict]:
    ensure_documents_schema(conn)
    sid = _active_session(conn, session_id)["id"]
    where = ["session_id = ?"]
    args: list = [sid]
    if not include_archived:
        where.append("COALESCE(archived_at,'') = ''")
    if record_type:
        where.append("record_type = ?")
        args.append(str(record_type).strip().upper())
    else:
        where.append("record_type IN ('OFFICIAL_LETTER','OFFICE_ORDER','INWARD_MAIL','OUTWARD_MAIL')")
    if letter_category:
        where.append("UPPER(COALESCE(letter_category,'')) = ?")
        args.append(str(letter_category).strip().upper())
    if workflow_stage:
        where.append("UPPER(COALESCE(workflow_stage,'DRAFT')) = ?")
        args.append(str(workflow_stage).strip().upper())
    if financial_year:
        where.append("financial_year = ?")
        args.append(str(financial_year).strip())
    if department:
        where.append("LOWER(COALESCE(department,'')) LIKE ?")
        args.append(f"%{str(department).strip().lower()}%")
    if q:
        pat = f"%{str(q).strip()}%"
        where.append("(ref_no LIKE ? OR subject LIKE ? OR counterparty LIKE ? OR recipient_name LIKE ? OR recipient_office LIKE ? OR created_by LIKE ?)")
        args.extend([pat] * 6)

    rows = [
        dict(r) for r in conn.execute(
            f"SELECT * FROM erp_office_records WHERE {' AND '.join(where)} ORDER BY record_date DESC, id DESC LIMIT 250",
            tuple(args),
        ).fetchall()
    ]
    atts = {
        str(r["entity_id"]): int(r["cnt"])
        for r in conn.execute("SELECT entity_id, COUNT(*) AS cnt FROM erp_documents WHERE module_code='office' AND entity_type='office_record' AND is_deleted=0 GROUP BY entity_id").fetchall()
    }
    for row in rows:
        row["attachment_count"] = atts.get(str(row["id"]), 0)
        row["workflow_stage"] = row.get("workflow_stage") or "DRAFT"
    return rows


def save_official_letter(conn: sqlite3.Connection, data: dict, user: dict, *, letter_id: int | None = None, ip: str = "") -> dict:
    ensure_documents_schema(conn)
    b = data or {}
    lid = int(letter_id) if letter_id else (int(b["id"]) if b.get("id") else None)
    existing = conn.execute("SELECT * FROM erp_office_records WHERE id=?", (lid,)).fetchone() if lid else None
    if existing and (existing["workflow_stage"] or "DRAFT") in ("APPROVED", "ISSUED") and existing["archived_at"]:
        raise ValueError("Archived official letters cannot be edited.")

    subj = str(b.get("subject") or "").strip()
    if not subj or len(subj) < 3:
        raise ValueError("Letter Subject is required (at least 3 characters).")
    rtype = str(b.get("record_type") or (existing["record_type"] if existing else "OFFICIAL_LETTER")).strip().upper()
    if rtype not in ("OFFICIAL_LETTER", "OFFICE_ORDER", "INWARD_MAIL", "OUTWARD_MAIL", "SMDC_MINUTE", "NOTICE"):
        raise ValueError("Invalid record_type.")
    lcat = str(b.get("letter_category") or (existing["letter_category"] if existing else "GENERAL_OFFICE")).strip().upper()
    if lcat not in VALID_LETTER_CAT_CODES:
        lcat = "GENERAL_OFFICE"

    rdate = str(b.get("record_date") or (existing["record_date"] if existing else _today())).strip()
    lang = str(b.get("language") or (existing["language"] if existing else "EN")).strip().upper()
    if lang not in ("EN", "AS", "BILINGUAL"):
        lang = "EN"
    sid = _active_session(conn, b.get("session_id"))["id"]
    fy = str(b.get("financial_year") or (existing["financial_year"] if existing else _current_fy())).strip()

    ref_no = str(b.get("ref_no") or (existing["ref_no"] if existing else "")).strip().upper()
    if not ref_no:
        ref_no = _generate_letter_ref(conn, rtype, rdate)
    dup = conn.execute(
        "SELECT id FROM erp_office_records WHERE LOWER(ref_no)=LOWER(?) AND (? IS NULL OR id != ?)",
        (ref_no, existing["id"] if existing else None, existing["id"] if existing else -1),
    ).fetchone()
    if dup:
        raise ValueError(f"Letter Reference Number '{ref_no}' already exists.")

    rec_name = str(b.get("recipient_name") or "").strip()
    rec_off = str(b.get("recipient_office") or "").strip()
    cparty = str(b.get("counterparty") or "").strip() or (f"{rec_name} ({rec_off})".strip(" ()") if (rec_name or rec_off) else "Internal Office")
    stage = str(b.get("workflow_stage") or (existing["workflow_stage"] if existing else "DRAFT")).strip().upper()
    if stage not in ("DRAFT", "VERIFIED"):
        stage = existing["workflow_stage"] if existing else "DRAFT"

    vals = (
        sid, rtype, ref_no, rdate, lang, subj, cparty,
        str(b.get("body_text") or "").strip(), str(b.get("assamese_text") or "").strip(),
        lcat, rec_name, str(b.get("recipient_designation") or "").strip(),
        rec_off, str(b.get("recipient_address") or "").strip(),
        str(b.get("salutation") or "Sir/Madam,").strip(),
        str(b.get("reference_note") or "").strip(), str(b.get("enclosures") or "").strip(),
        str(b.get("copy_to") or "").strip(),
        str(b.get("signatory_name") or "").strip(),
        str(b.get("signatory_designation") or "Principal").strip(),
        fy, str(b.get("department") or "Office Administration").strip(),
        str(b.get("deadline_date") or "").strip(), stage,
    )
    if existing:
        conn.execute(
            """UPDATE erp_office_records SET
                   session_id=?, record_type=?, ref_no=?, record_date=?, language=?, subject=?, counterparty=?,
                   body_text=?, assamese_text=?, letter_category=?, recipient_name=?, recipient_designation=?,
                   recipient_office=?, recipient_address=?, salutation=?, reference_note=?, enclosures=?, copy_to=?,
                   signatory_name=?, signatory_designation=?, financial_year=?, department=?, deadline_date=?, workflow_stage=?,
                   updated_at=CURRENT_TIMESTAMP
               WHERE id=?""",
            vals + (existing["id"],),
        )
        out_id = existing["id"]
        act_name = "LETTER_UPDATE"
    else:
        cur = conn.execute(
            """INSERT INTO erp_office_records (
                   session_id, record_type, ref_no, record_date, language, subject, counterparty,
                   body_text, assamese_text, letter_category, recipient_name, recipient_designation,
                   recipient_office, recipient_address, salutation, reference_note, enclosures, copy_to,
                   signatory_name, signatory_designation, financial_year, department, deadline_date, workflow_stage,
                   resolution_status, created_by
               ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'OPEN',?)""",
            vals + (user.get("username", ""),),
        )
        out_id = cur.lastrowid
        act_name = "LETTER_CREATE"
        if b.get("template_code"):
            conn.execute("UPDATE erp_document_templates SET usage_count = usage_count + 1 WHERE template_code=?", (str(b["template_code"]).strip(),))

    row = dict(conn.execute("SELECT * FROM erp_office_records WHERE id=?", (out_id,)).fetchone())
    ef.log_audit(conn, user=user, module_code="office", action=act_name, entity_type="office_record", entity_id=str(out_id), summary=f"Saved letter {ref_no} [{stage}]: {subj}", after=row, ip=ip)
    conn.commit()
    return row


def transition_letter_action(conn: sqlite3.Connection, letter_id: int, action: str, remarks: str, user: dict, *, ip: str = "") -> dict:
    ensure_documents_schema(conn)
    act = str(action or "").strip().upper()
    row = conn.execute("SELECT * FROM erp_office_records WHERE id=?", (int(letter_id),)).fetchone()
    if not row:
        raise LookupError("Official letter record not found.")

    if act == "ARCHIVE":
        if user.get("role") not in ("super_admin", "principal"):
            raise PermissionError("Only Principal or Super Administrator can archive official letters.")
        ts = _now_ts()
        conn.execute("UPDATE erp_office_records SET archived_at=?, resolution_status='FILED', updated_at=CURRENT_TIMESTAMP WHERE id=?", (ts, int(letter_id)))
        after = dict(conn.execute("SELECT * FROM erp_office_records WHERE id=?", (int(letter_id),)).fetchone())
        ef.log_audit(conn, user=user, module_code="office", action="LETTER_ARCHIVE", entity_type="office_record", entity_id=str(letter_id), summary=f"Archived letter {row['ref_no']}", reason=remarks, after=after, ip=ip)
        conn.commit()
        return after

    stage_map = {"SUBMIT": "VERIFIED", "APPROVE": "APPROVED", "RETURN": "RETURNED", "PUBLISH": "ISSUED", "FINALISE": "ISSUED"}
    stage = stage_map.get(act, act)
    return ops.transition_office_record_workflow(conn, int(letter_id), {"workflow_stage": stage, "remarks": remarks}, user, ip=ip)


def get_official_letter_preview(conn: sqlite3.Connection, letter_id: int) -> dict:
    ensure_documents_schema(conn)
    rec = conn.execute("SELECT * FROM erp_office_records WHERE id=?", (int(letter_id),)).fetchone()
    if not rec:
        raise LookupError("Official letter not found.")
    rec = dict(rec)
    sch = get_letterhead_config(conn)
    cat_label = dict(LETTER_CATEGORIES).get(rec.get("letter_category") or "GENERAL_OFFICE", "General Office Correspondence")
    atts = [dict(r) for r in conn.execute("SELECT id, original_name, mime_type, size_bytes, uploaded_by, created_at FROM erp_documents WHERE module_code='office' AND entity_type='office_record' AND entity_id=? AND is_deleted=0", (str(letter_id),)).fetchall()]
    return {"letter": rec, "category_label": cat_label, "school": sch, "attachments": atts}


def _letter_doc_parts(conn: sqlite3.Connection, letter_id: int) -> tuple[dict, dict, list[str], list[str], list[str], list[str]]:
    prev = get_official_letter_preview(conn, letter_id)
    r = prev["letter"]
    sch = prev["school"]
    lh = [
        f"OFFICE OF THE PRINCIPAL :: {sch.get('school_name', 'FULESHWARI GIRLS HS SCHOOL')}",
        f"{sch.get('assamese_name', '')} | Est. {sch.get('established_year', '1915')}",
        f"{sch.get('school_address', 'Sivasagar, Assam')} | UDISE: {sch.get('udise_code') or '—'} | {sch.get('board_affiliation') or ''}",
        f"Phone: {sch.get('school_phone') or 'Office Record'} | Email: {sch.get('school_email') or 'Office Record'}",
    ]
    meta = [
        f"Ref No: {r['ref_no']}    |    Date: {r['record_date']}    |    Session/FY: {r.get('financial_year') or 'Current'}",
        f"Category: {prev['category_label']}    |    Workflow Status: {r.get('workflow_stage') or 'DRAFT'}",
        f"To: {r.get('recipient_name') or r.get('counterparty') or 'The Concerned Authority'}",
    ]
    if r.get("recipient_designation"):
        meta.append(f"Designation: {r['recipient_designation']}")
    if r.get("recipient_office"):
        meta.append(f"Office: {r['recipient_office']}")
    if r.get("recipient_address"):
        meta.append(f"Address: {r['recipient_address']}")
    if r.get("reference_note"):
        meta.append(f"Reference: {r['reference_note']}")
    meta.append(f"Subject: {r['subject']}")

    paras = [r.get("salutation") or "Sir/Madam,", ""]
    paras.extend((r.get("body_text") or "(No letter text)").splitlines())
    if r.get("assamese_text"):
        paras.extend(["", "[Assamese Version]:", r["assamese_text"]])
    if r.get("enclosures"):
        paras.extend(["", f"Enclosures: {r['enclosures']}"])
    if r.get("copy_to"):
        paras.extend(["", f"Copy To: {r['copy_to']}"])

    footer = [
        f"Signatory: {r.get('signatory_name') or sch.get('principal_name') or 'Principal'} ({r.get('signatory_designation') or 'Principal'})",
        f"{sch.get('school_name', 'Fuleswari Girls HS School')}, {sch.get('school_address', 'Sivasagar, Assam')}",
    ]
    return r, sch, lh, meta, paras, footer


def export_official_letter_pdf(conn: sqlite3.Connection, letter_id: int) -> tuple[bytes, str]:
    r, _sch, lh, meta, paras, footer = _letter_doc_parts(conn, letter_id)
    lines: list[tuple[float, bool, str]] = [
        (13, True, lh[0][:74]),
        (9.5, False, lh[2][:86]),
        (9.0, False, lh[3][:86]),
        (9.5, False, "-" * 86),
    ]
    for m in meta:
        lines.append((10.0, m.startswith("Subject:"), m[:84]))
    lines.append((9.5, False, "-" * 86))
    for p in paras:
        for i in range(0, max(1, len(p)), 82):
            lines.append((10.0, False, p[i : i + 82]))
    lines.append((9.5, False, " "))
    lines.append((9.5, False, "-" * 86))
    for f in footer:
        lines.append((10.0, True, f[:84]))
    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", r["ref_no"])
    return build_multipage_pdf(lines, portrait=True), f"FGHS_Letter_{safe}.pdf"


def export_official_letter_docx(conn: sqlite3.Connection, letter_id: int) -> tuple[bytes, str]:
    r, _sch, lh, meta, paras, footer = _letter_doc_parts(conn, letter_id)
    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", r["ref_no"])
    raw = build_docx_bytes(
        doc_title=f"OFFICIAL LETTER ({r['ref_no']})",
        letterhead_lines=lh,
        meta_lines=meta,
        paragraphs=paras,
        footer_lines=footer,
    )
    return raw, f"FGHS_Letter_{safe}.docx"


# --------------------------------------------------------------------------- Activity 1B: Official Notices (12 Categories)
def _generate_notice_no(conn: sqlite3.Connection, ndate: str) -> str:
    yr = (ndate or _today())[:4]
    seq = conn.execute("SELECT COUNT(*) FROM erp_announcements").fetchone()[0] + 1
    while True:
        cand = f"FGHS/NTC/{yr}/{seq:03d}"
        if not conn.execute("SELECT 1 FROM erp_announcements WHERE LOWER(COALESCE(notice_no,''))=LOWER(?)", (cand,)).fetchone():
            return cand
        seq += 1


def list_official_notices(
    conn: sqlite3.Connection,
    user: dict,
    *,
    notice_type: str | None = None,
    publish_status: str | None = None,
    q: str | None = None,
) -> list[dict]:
    ensure_documents_schema(conn)
    role = user.get("role", "")
    is_admin = role in ("super_admin", "principal", "academic", "office", "auditor")
    rows = gc.list_announcements(conn, user, include_drafts=is_admin)
    out = []
    for r in rows:
        nt = (r.get("notice_type") or r.get("category") or "GENERAL").upper()
        if notice_type and nt != notice_type.strip().upper():
            continue
        if publish_status and (r.get("publish_status") or "").upper() != publish_status.strip().upper():
            continue
        if q:
            ql = q.strip().lower()
            blob = f"{r.get('notice_no','')} {r.get('title','')} {r.get('title_as','')} {r.get('body_text','')} {r.get('venue','')}".lower()
            if ql not in blob:
                continue
        out.append(r)
    return out


def save_official_notice(conn: sqlite3.Connection, data: dict, user: dict, *, notice_id: int | None = None, ip: str = "") -> dict:
    ensure_documents_schema(conn)
    b = dict(data or {})
    nt = str(b.get("notice_type") or "GENERAL").strip().upper()
    if nt not in NOTICE_CAT_MAP:
        nt = "GENERAL"
    _, ann_cat = NOTICE_CAT_MAP[nt]
    b["category"] = ann_cat
    if notice_id and not b.get("id"):
        b["id"] = int(notice_id)

    # Delegate creation/validation to existing Communication engine (no duplicate logic!)
    saved = gc.save_announcement(conn, b, user, ip=ip)
    nid = saved["id"]
    ndate = b.get("event_date") or str(saved.get("created_at") or _today())[:10]
    nno = str(b.get("notice_no") or saved.get("notice_no") or "").strip().upper() or _generate_notice_no(conn, ndate)

    conn.execute(
        """UPDATE erp_announcements SET
               notice_no=?, notice_type=?, applicable_classes=?, event_time=?, venue=?,
               issuing_authority=?, scheduled_publish_at=?, updated_at=CURRENT_TIMESTAMP
           WHERE id=?""",
        (
            nno, nt, str(b.get("applicable_classes") or "").strip(),
            str(b.get("event_time") or "").strip(), str(b.get("venue") or "").strip(),
            str(b.get("issuing_authority") or "Principal").strip(),
            str(b.get("scheduled_publish_at") or "").strip(), nid,
        ),
    )
    if b.get("template_code"):
        conn.execute("UPDATE erp_document_templates SET usage_count = usage_count + 1 WHERE template_code=?", (str(b["template_code"]).strip(),))
    conn.commit()
    return dict(conn.execute("SELECT * FROM erp_announcements WHERE id=?", (nid,)).fetchone())


def transition_notice_action(conn: sqlite3.Connection, notice_id: int, action: str, user: dict, *, ip: str = "") -> dict:
    ensure_documents_schema(conn)
    act = str(action or "").strip().upper()
    if act == "PUBLISH":
        if user.get("role") not in ("super_admin", "principal", "academic"):
            raise PermissionError("Only Principal, Academic In-Charge, or Super Administrator can publish notices to the portal board.")
        return gc.publish_announcement(conn, int(notice_id), user, ip=ip)
    row = conn.execute("SELECT * FROM erp_announcements WHERE id=?", (int(notice_id),)).fetchone()
    if not row:
        raise LookupError("Notice not found.")
    if act == "ARCHIVE":
        if user.get("role") not in ("super_admin", "principal", "office"):
            raise PermissionError("Insufficient permissions to archive notices.")
        conn.execute("UPDATE erp_announcements SET publish_status='ARCHIVED', updated_at=CURRENT_TIMESTAMP WHERE id=?", (int(notice_id),))
        after = dict(conn.execute("SELECT * FROM erp_announcements WHERE id=?", (int(notice_id),)).fetchone())
        ef.log_audit(conn, user=user, module_code="communication", action="NOTICE_ARCHIVE", entity_type="announcement", entity_id=str(notice_id), summary=f"Archived notice '{after['title']}'", after=after, ip=ip)
        conn.commit()
        return after
    raise ValueError("action must be PUBLISH or ARCHIVE.")


def export_official_notice_pdf(conn: sqlite3.Connection, notice_id: int, user: dict) -> tuple[bytes, str]:
    ensure_documents_schema(conn)
    n = conn.execute("SELECT * FROM erp_announcements WHERE id=?", (int(notice_id),)).fetchone()
    if not n:
        raise LookupError("Notice not found.")
    nd = dict(n)
    if not gc._user_can_view_announcement(conn, user, nd):
        raise PermissionError("You are not authorised to export this notice.")
    sch = get_letterhead_config(conn)
    nt_label = NOTICE_CAT_MAP.get((nd.get("notice_type") or "GENERAL").upper(), ("Official Notice", "ANNOUNCEMENT"))[0]
    lines: list[tuple[float, bool, str]] = [
        (13, True, f"{sch.get('school_name', 'FULESHWARI GIRLS HS SCHOOL')}"),
        (9.5, False, f"{sch.get('school_address', 'Sivasagar, Assam')} | UDISE: {sch.get('udise_code') or '—'}"),
        (11, True, f"OFFICIAL NOTICE ({nt_label.upper()})"),
        (9.5, False, "-" * 86),
        (10.0, True, f"Notice No: {nd.get('notice_no') or f'NTC-{notice_id}'}   |   Date: {str(nd.get('published_at') or nd.get('created_at') or _today())[:10]}   |   Status: {nd['publish_status']}"),
        (10.0, False, f"Audience: {nd['audience']}   |   Classes: {nd.get('applicable_classes') or 'All Applicable'}   |   Priority: {nd['priority']}"),
    ]
    if nd.get("event_date") or nd.get("venue"):
        lines.append((10.0, False, f"Event Date/Time: {nd.get('event_date') or '—'} {nd.get('event_time') or ''}   |   Venue: {nd.get('venue') or 'School Campus'}"))
    lines.append((10.5, True, f"Title: {nd['title'][:78]}"))
    lines.append((9.5, False, "-" * 86))
    for p in (nd.get("body_text") or "").splitlines() or [nd["title"]]:
        for i in range(0, max(1, len(p)), 82):
            lines.append((10.0, False, p[i : i + 82]))
    if nd.get("title_as") or nd.get("body_as"):
        lines.append((9.0, False, "[Bilingual Assamese Notice text stored in EduPortal UTF-8 Notice Board]"))
    lines.extend([
        (9.5, False, " "),
        (9.5, False, "-" * 86),
        (10.0, True, f"Issuing Authority: {nd.get('issuing_authority') or 'Principal'}, {sch.get('school_name', 'Fuleswari Girls HS School')}"),
    ])
    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", nd.get("notice_no") or f"NTC_{notice_id}")
    return build_multipage_pdf(lines, portrait=True), f"FGHS_Notice_{safe}.pdf"


def export_official_notice_docx(conn: sqlite3.Connection, notice_id: int, user: dict) -> tuple[bytes, str]:
    ensure_documents_schema(conn)
    n = conn.execute("SELECT * FROM erp_announcements WHERE id=?", (int(notice_id),)).fetchone()
    if not n:
        raise LookupError("Notice not found.")
    nd = dict(n)
    if not gc._user_can_view_announcement(conn, user, nd):
        raise PermissionError("You are not authorised to export this notice.")
    sch = get_letterhead_config(conn)
    nt_label = NOTICE_CAT_MAP.get((nd.get("notice_type") or "GENERAL").upper(), ("Official Notice", "ANNOUNCEMENT"))[0]
    lh = [
        sch.get("school_name", "FULESHWARI GIRLS HS SCHOOL"),
        f"{sch.get('assamese_name', '')} | {sch.get('school_address', 'Sivasagar, Assam')}",
        f"UDISE: {sch.get('udise_code') or '—'} | {sch.get('board_affiliation') or ''}",
    ]
    meta = [
        f"Notice No: {nd.get('notice_no') or f'NTC-{notice_id}'}   |   Category: {nt_label}",
        f"Audience: {nd['audience']}   |   Classes: {nd.get('applicable_classes') or 'All'}   |   Status: {nd['publish_status']}",
        f"Event: {nd.get('event_date') or '—'} {nd.get('event_time') or ''}   |   Venue: {nd.get('venue') or 'School Campus'}",
        f"Subject: {nd['title']}",
    ]
    paras = (nd.get("body_text") or "").splitlines()
    if nd.get("title_as") or nd.get("body_as"):
        paras.extend(["", nd.get("title_as") or "", nd.get("body_as") or ""])
    footer = [f"Issuing Authority: {nd.get('issuing_authority') or 'Principal'}"]
    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", nd.get("notice_no") or f"NTC_{notice_id}")
    return build_docx_bytes(doc_title="OFFICIAL SCHOOL NOTICE", letterhead_lines=lh, meta_lines=meta, paragraphs=paras, footer_lines=footer), f"FGHS_Notice_{safe}.docx"
