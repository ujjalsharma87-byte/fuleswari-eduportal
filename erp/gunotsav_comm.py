"""Modules L & N: Gunotsav Management & School Communication (Migration 009)."""

import datetime
import hashlib
import os
import re
import sqlite3
import uuid

import admin_modules
from xlsx_writer import Workbook
from . import admin_ops as ops
from . import foundation as ef
from . import upload_security as us

GUNOTSAV_DOMAINS = (
    "SCHOOL_PROFILE",
    "ACADEMIC_ASSESSMENT",
    "INFRASTRUCTURE_WASH",
    "HEALTH_WELLNESS",
    "LIFE_SKILLS_SPORTS",
    "BIODIVERSITY_GARDEN",
    "LIBRARY_TLM",
    "SMDC_COMMUNITY",
    "DOCUMENTATION",
)

DEFAULT_GUNOTSAV_ITEMS = [
    ("GUN-01", "SCHOOL_PROFILE", "School Profile, UDISE+ & General Enrollment Register", "UDISE+ / Enrollment Summary Register", 10),
    ("GUN-02", "SCHOOL_PROFILE", "Student & Staff Attendance Regularity Register", "Monthly Consolidated Attendance Register", 10),
    ("GUN-03", "ACADEMIC_ASSESSMENT", "Student Learning Outcomes & Remedial Intervention Plan", "Class-wise Diagnostic & Remedial Register", 10),
    ("GUN-04", "ACADEMIC_ASSESSMENT", "Examination Evaluation, Portfolios & Report Cards", "Exam Tabulation & Student Portfolio Checklist", 10),
    ("GUN-05", "INFRASTRUCTURE_WASH", "Clean Drinking Water, Handwashing & Separate Girls Toilets", "WASH Daily Hygiene & Maintenance Log", 10),
    ("GUN-06", "INFRASTRUCTURE_WASH", "Classroom Furniture, ICT Lab, Electricity & Safety Compliance", "Infrastructure & Safety Inspection Register", 10),
    ("GUN-07", "HEALTH_WELLNESS", "RBSK Health Check-up, WIFS, Deworming & First-Aid Kit", "Student Health & Wellness Record", 10),
    ("GUN-08", "LIFE_SKILLS_SPORTS", "Sports, Yoga, Cultural Clubs & Co-Scholastic Calendar", "Co-Scholastic & Sports Participation Register", 10),
    ("GUN-09", "BIODIVERSITY_GARDEN", "Kitchen Garden / Herbal Garden & Eco-Club Plantation Log", "School Eco-Club & Plantation Register", 10),
    ("GUN-10", "LIBRARY_TLM", "Active Library Reading Corner & Teaching-Learning Materials (TLM)", "TLM Inventory & Library Issue Summary", 10),
    ("GUN-11", "SMDC_COMMUNITY", "SMDC Meetings, Parents Engagement & Community Contribution", "SMDC Resolution & Parent-Teacher Meet Log", 10),
    ("GUN-12", "DOCUMENTATION", "Photographic Evidence, PM POSHAN & Statutory Registers Folder", "Gunotsav Verification Dossier Checklist", 10),
]

ALLOWED_VAULT_EXTS = {".pdf", ".png", ".jpg", ".jpeg", ".xlsx", ".csv", ".txt", ".docx"}
MAX_VAULT_BYTES = 5 * 1024 * 1024  # 5 MB

ANN_CATEGORIES = (
    "ANNOUNCEMENT",
    "EXAM_NOTICE",
    "TEACHER_CIRCULAR",
    "EVENT_REMINDER",
    "HOLIDAY_ALERT",
    "SMDC_NOTICE",
)
ANN_AUDIENCES = ("ALL", "STAFF", "TEACHERS", "STUDENTS", "PARENTS", "SECTION")


def _today() -> str:
    return datetime.date.today().isoformat()


def _pdf_escape(txt: str) -> str:
    safe = (txt or "").encode("ascii", "replace").decode("ascii")
    return safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _active_session(conn: sqlite3.Connection, session_id=None) -> dict:
    if session_id:
        row = conn.execute("SELECT * FROM academic_sessions WHERE id=?", (int(session_id),)).fetchone()
        if not row:
            raise ValueError("Academic session not found.")
        return dict(row)
    act = admin_modules.get_active_session(conn)
    if not act:
        raise ValueError("No active academic session configured.")
    return act


def ensure_gunotsav_comm_schema(conn: sqlite3.Connection) -> None:
    """Apply idempotent migration 009_erp_gunotsav_comm and seed default Gunotsav checklist."""
    ops.ensure_admin_ops_schema(conn)
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS erp_gunotsav_cycles (
            id INTEGER PRIMARY KEY,
            session_id INTEGER NOT NULL REFERENCES academic_sessions(id) ON DELETE CASCADE,
            cycle_name TEXT NOT NULL,
            assessment_year TEXT NOT NULL DEFAULT '2026-27',
            target_date TEXT DEFAULT '',
            self_eval_grade TEXT DEFAULT '',
            external_eval_grade TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'PREPARATION' CHECK (status IN ('PREPARATION','SUBMITTED','COMPLETED','ARCHIVED')),
            coordinator_name TEXT DEFAULT '',
            remarks TEXT DEFAULT '',
            created_by TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(session_id, cycle_name)
        );

        CREATE TABLE IF NOT EXISTS erp_gunotsav_items (
            id INTEGER PRIMARY KEY,
            cycle_id INTEGER NOT NULL REFERENCES erp_gunotsav_cycles(id) ON DELETE CASCADE,
            item_code TEXT NOT NULL,
            domain TEXT NOT NULL CHECK (
                domain IN (
                    'SCHOOL_PROFILE','ACADEMIC_ASSESSMENT','INFRASTRUCTURE_WASH',
                    'HEALTH_WELLNESS','LIFE_SKILLS_SPORTS','BIODIVERSITY_GARDEN',
                    'LIBRARY_TLM','SMDC_COMMUNITY','DOCUMENTATION'
                )
            ),
            title TEXT NOT NULL,
            register_template TEXT DEFAULT '',
            responsible_teacher_id INTEGER REFERENCES teachers(id) ON DELETE SET NULL,
            responsible_name TEXT DEFAULT '',
            preparation_date TEXT DEFAULT '',
            target_date TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'NOT_STARTED' CHECK (
                status IN ('NOT_STARTED','IN_PROGRESS','READY_FOR_VERIFY','VERIFIED')
            ),
            score_max REAL NOT NULL DEFAULT 10,
            score_obtained REAL NOT NULL DEFAULT 0,
            evidence_notes TEXT DEFAULT '',
            verified_by TEXT DEFAULT '',
            verified_at TEXT,
            updated_by TEXT DEFAULT '',
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(cycle_id, item_code)
        );

        CREATE TABLE IF NOT EXISTS erp_announcements (
            id INTEGER PRIMARY KEY,
            session_id INTEGER NOT NULL REFERENCES academic_sessions(id) ON DELETE CASCADE,
            category TEXT NOT NULL DEFAULT 'ANNOUNCEMENT' CHECK (
                category IN ('ANNOUNCEMENT','EXAM_NOTICE','TEACHER_CIRCULAR','EVENT_REMINDER','HOLIDAY_ALERT','SMDC_NOTICE')
            ),
            audience TEXT NOT NULL DEFAULT 'ALL' CHECK (
                audience IN ('ALL','STAFF','TEACHERS','STUDENTS','PARENTS','SECTION')
            ),
            target_section_id INTEGER REFERENCES sections(id) ON DELETE SET NULL,
            priority TEXT NOT NULL DEFAULT 'NORMAL' CHECK (priority IN ('NORMAL','IMPORTANT','URGENT')),
            language TEXT NOT NULL DEFAULT 'EN' CHECK (language IN ('EN','AS','BILINGUAL')),
            title TEXT NOT NULL,
            title_as TEXT DEFAULT '',
            body_text TEXT DEFAULT '',
            body_as TEXT DEFAULT '',
            event_date TEXT DEFAULT '',
            publish_status TEXT NOT NULL DEFAULT 'DRAFT' CHECK (publish_status IN ('DRAFT','PUBLISHED','ARCHIVED')),
            requires_ack INTEGER NOT NULL DEFAULT 1,
            published_by TEXT DEFAULT '',
            published_at TEXT,
            created_by TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS erp_announcement_reads (
            id INTEGER PRIMARY KEY,
            announcement_id INTEGER NOT NULL REFERENCES erp_announcements(id) ON DELETE CASCADE,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            read_at TEXT DEFAULT CURRENT_TIMESTAMP,
            acknowledged_at TEXT DEFAULT '',
            UNIQUE(announcement_id, user_id)
        );

        CREATE TABLE IF NOT EXISTS erp_comm_dispatch_log (
            id INTEGER PRIMARY KEY,
            announcement_id INTEGER NOT NULL REFERENCES erp_announcements(id) ON DELETE CASCADE,
            channel TEXT NOT NULL CHECK (channel IN ('PORTAL','SMS','EMAIL','WHATSAPP')),
            recipient_scope TEXT DEFAULT '',
            recipient_count INTEGER NOT NULL DEFAULT 0,
            privacy_redacted INTEGER NOT NULL DEFAULT 1,
            status TEXT NOT NULL DEFAULT 'SIMULATED' CHECK (status IN ('QUEUED','SIMULATED','SENT','BLOCKED_POLICY')),
            notes TEXT DEFAULT '',
            dispatched_by TEXT DEFAULT '',
            dispatched_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE INDEX IF NOT EXISTS idx_gun_items_cycle ON erp_gunotsav_items(cycle_id, domain, status);
        CREATE INDEX IF NOT EXISTS idx_ann_session_status ON erp_announcements(session_id, publish_status, audience);
        CREATE INDEX IF NOT EXISTS idx_ann_reads_user ON erp_announcement_reads(user_id, announcement_id);
    """)

    if conn.execute("SELECT COUNT(*) FROM erp_gunotsav_cycles").fetchone()[0] == 0:
        act = admin_modules.get_active_session(conn)
        if act:
            sess_name = act["session_name"]
            cur = conn.execute(
                """INSERT INTO erp_gunotsav_cycles
                   (session_id, cycle_name, assessment_year, target_date, status, coordinator_name, created_by)
                   VALUES (?, ?, ?, ?, 'PREPARATION', 'Gunotsav Nodal Teacher', 'system_seed')""",
                (act["id"], f"Gunotsav {sess_name}", sess_name, act.get("end_date", "")),
            )
            cid = cur.lastrowid
            _seed_cycle_items(conn, cid, actor="system_seed")

    conn.execute(
        "INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)",
        ("009_erp_gunotsav_comm",),
    )
    conn.commit()


def _seed_cycle_items(conn: sqlite3.Connection, cycle_id: int, actor: str = "") -> None:
    for code, domain, title, tpl, smax in DEFAULT_GUNOTSAV_ITEMS:
        conn.execute(
            """INSERT OR IGNORE INTO erp_gunotsav_items
               (cycle_id, item_code, domain, title, register_template, score_max, updated_by)
               VALUES (?,?,?,?,?,?,?)""",
            (cycle_id, code, domain, title, tpl, smax, actor),
        )


# --------------------------------------------------------------------------- Private Vault Helpers (Gunotsav & Comm)
def _save_vault_file(
    conn: sqlite3.Connection,
    *,
    module_code: str,
    entity_type: str,
    entity_id: int,
    filename: str,
    raw_bytes: bytes,
    mime_type: str,
    user: dict,
    ip: str = "",
) -> dict:
    if not raw_bytes or len(raw_bytes) > MAX_VAULT_BYTES:
        raise ValueError("File cannot be empty and must not exceed 5 MB.")
    orig_name, ext, canonical_mime = us.validate_file_signature(
        filename or "attachment.bin", raw_bytes, allowed_exts=ALLOWED_VAULT_EXTS
    )

    safe_mod = re.sub(r"[^a-z0-9_]+", "_", module_code.lower())
    rel_dir = os.path.join(safe_mod, str(int(entity_id)))
    rel_name = f"{uuid.uuid4().hex[:12]}_{re.sub(r'[^A-Za-z0-9._-]+', '_', orig_name)}"
    rel_path = os.path.join(rel_dir, rel_name)

    vdir = os.path.realpath(ef.vault_dir())
    dest = os.path.realpath(os.path.join(vdir, rel_path))
    if not dest.startswith(vdir + os.sep):
        raise ValueError("Invalid vault target path.")
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with open(dest, "wb") as f:
        f.write(raw_bytes)

    sha = hashlib.sha256(raw_bytes).hexdigest()
    cur = conn.execute(
        """INSERT INTO erp_documents
           (module_code, entity_type, entity_id, original_name, stored_rel_path, mime_type, size_bytes, sha256, uploaded_by)
           VALUES (?,?,?,?,?,?,?,?,?)""",
        (
            safe_mod,
            entity_type,
            str(int(entity_id)),
            orig_name,
            rel_path,
            canonical_mime,
            len(raw_bytes),
            sha,
            user.get("id"),
        ),
    )
    doc_id = cur.lastrowid
    row = dict(conn.execute("SELECT * FROM erp_documents WHERE id=?", (doc_id,)).fetchone())
    ef.log_audit(
        conn,
        user=user,
        module_code=safe_mod,
        action="create",
        entity_type="erp_documents",
        entity_id=str(doc_id),
        summary=f"Uploaded vault file '{orig_name}' ({len(raw_bytes)} bytes) for {entity_type} #{entity_id}",
        after={"doc_id": doc_id, "sha256": sha, "size_bytes": len(raw_bytes)},
        ip=ip,
    )
    conn.commit()
    return row


def _read_vault_file(conn: sqlite3.Connection, doc_id: int, expected_module: str) -> tuple[dict, bytes]:
    row = conn.execute(
        "SELECT * FROM erp_documents WHERE id=? AND module_code=? AND is_deleted=0",
        (int(doc_id), expected_module),
    ).fetchone()
    if not row:
        raise LookupError("Vault document not found.")
    vdir = os.path.realpath(ef.vault_dir())
    full = os.path.realpath(os.path.join(vdir, row["stored_rel_path"]))
    if not full.startswith(vdir + os.sep) or not os.path.isfile(full):
        raise LookupError("Stored document file is missing from vault.")
    with open(full, "rb") as f:
        return dict(row), f.read()


# --------------------------------------------------------------------------- Module L: Gunotsav Management
def get_gunotsav_dashboard(conn: sqlite3.Connection, *, cycle_id=None, domain=None, status=None) -> dict:
    ensure_gunotsav_comm_schema(conn)
    cycles = [
        dict(r)
        for r in conn.execute(
            """SELECT gc.*, s.session_name
               FROM erp_gunotsav_cycles gc
               JOIN academic_sessions s ON s.id = gc.session_id
               ORDER BY gc.id DESC"""
        ).fetchall()
    ]
    if not cycles:
        return {"cycles": [], "active_cycle": None, "summary": {}, "domain_summary": [], "items": [], "teachers": []}

    active_cycle = None
    if cycle_id:
        for c in cycles:
            if c["id"] == int(cycle_id):
                active_cycle = c
                break
        if not active_cycle:
            raise LookupError("Gunotsav cycle not found.")
    else:
        active_cycle = cycles[0]

    cid = active_cycle["id"]
    all_items = [
        dict(r)
        for r in conn.execute(
            """SELECT gi.*, t.name AS teacher_name
               FROM erp_gunotsav_items gi
               LEFT JOIN teachers t ON t.id = gi.responsible_teacher_id
               WHERE gi.cycle_id=?
               ORDER BY gi.item_code""",
            (cid,),
        ).fetchall()
    ]

    docs_by_item = {}
    for d in conn.execute(
        """SELECT id, entity_id, original_name, mime_type, size_bytes, uploaded_by, created_at AS uploaded_at
           FROM erp_documents
           WHERE module_code='gunotsav' AND entity_type='gunotsav_item' AND is_deleted=0
           ORDER BY id DESC"""
    ).fetchall():
        docs_by_item.setdefault(str(d["entity_id"]), []).append(dict(d))

    dom_stats = {d: {"domain": d, "total": 0, "verified": 0, "score_max": 0.0, "score_obtained": 0.0} for d in GUNOTSAV_DOMAINS}
    verified_cnt = ready_cnt = in_prog_cnt = 0
    score_max = score_obt = 0.0
    for it in all_items:
        it["documents"] = docs_by_item.get(str(it["id"]), [])
        if it["teacher_name"] and not it["responsible_name"]:
            it["responsible_name"] = it["teacher_name"]
        ds = dom_stats.setdefault(it["domain"], {"domain": it["domain"], "total": 0, "verified": 0, "score_max": 0.0, "score_obtained": 0.0})
        ds["total"] += 1
        ds["score_max"] += float(it["score_max"] or 0)
        ds["score_obtained"] += float(it["score_obtained"] or 0)
        score_max += float(it["score_max"] or 0)
        score_obt += float(it["score_obtained"] or 0)
        if it["status"] == "VERIFIED":
            ds["verified"] += 1
            verified_cnt += 1
        elif it["status"] == "READY_FOR_VERIFY":
            ready_cnt += 1
        elif it["status"] == "IN_PROGRESS":
            in_prog_cnt += 1

    filtered = [
        it for it in all_items
        if (not domain or it["domain"] == str(domain).upper())
        and (not status or it["status"] == str(status).upper())
    ]
    dom_list = [v for v in dom_stats.values() if v["total"] > 0]
    total_cnt = len(all_items)
    readiness_pct = round((verified_cnt / total_cnt) * 100.0, 1) if total_cnt else 0.0
    teachers = [dict(r) for r in conn.execute("SELECT id, name, department FROM teachers ORDER BY name").fetchall()]

    return {
        "cycles": cycles,
        "active_cycle": active_cycle,
        "summary": {
            "total_items": total_cnt,
            "verified_items": verified_cnt,
            "ready_for_verify": ready_cnt,
            "in_progress": in_prog_cnt,
            "not_started": max(0, total_cnt - verified_cnt - ready_cnt - in_prog_cnt),
            "readiness_pct": readiness_pct,
            "score_obtained": round(score_obt, 2),
            "score_max": round(score_max, 2),
        },
        "domain_summary": dom_list,
        "items": filtered,
        "teachers": teachers,
    }


def create_gunotsav_cycle(conn: sqlite3.Connection, data: dict, user: dict, *, ip: str = "") -> dict:
    ensure_gunotsav_comm_schema(conn)
    act = _active_session(conn, data.get("session_id"))
    cycle_name = str(data.get("cycle_name") or "").strip()
    if not cycle_name:
        raise ValueError("cycle_name is required.")
    cur = conn.execute(
        """INSERT INTO erp_gunotsav_cycles
           (session_id, cycle_name, assessment_year, target_date, coordinator_name, remarks, created_by)
           VALUES (?,?,?,?,?,?,?)""",
        (
            act["id"],
            cycle_name,
            str(data.get("assessment_year") or act["session_name"]).strip(),
            str(data.get("target_date") or "").strip(),
            str(data.get("coordinator_name") or "").strip(),
            str(data.get("remarks") or "").strip(),
            user.get("username", ""),
        ),
    )
    cid = cur.lastrowid
    if data.get("seed_defaults", True):
        _seed_cycle_items(conn, cid, actor=user.get("username", ""))
    row = dict(conn.execute("SELECT * FROM erp_gunotsav_cycles WHERE id=?", (cid,)).fetchone())
    ef.log_audit(
        conn,
        user=user,
        module_code="gunotsav",
        action="create",
        entity_type="gunotsav_cycle",
        entity_id=str(cid),
        summary=f"Created Gunotsav cycle '{cycle_name}'",
        after=row,
        ip=ip,
    )
    conn.commit()
    return row


def save_gunotsav_item(conn: sqlite3.Connection, data: dict, user: dict, *, ip: str = "") -> dict:
    ensure_gunotsav_comm_schema(conn)
    item_id = int(data["id"]) if data.get("id") else None
    domain = str(data.get("domain") or "DOCUMENTATION").upper()
    if domain not in GUNOTSAV_DOMAINS:
        raise ValueError("Invalid Gunotsav domain.")
    title = str(data.get("title") or "").strip()
    if not title:
        raise ValueError("Item title is required.")
    req_status = str(data.get("status") or "IN_PROGRESS").upper()
    if req_status not in ("NOT_STARTED", "IN_PROGRESS", "READY_FOR_VERIFY", "VERIFIED"):
        raise ValueError("Invalid Gunotsav item status.")

    if user.get("role") == "teacher" and req_status == "VERIFIED":
        raise PermissionError("Only Principal or Academic In-Charge can mark an item VERIFIED.")

    tid = int(data["responsible_teacher_id"]) if data.get("responsible_teacher_id") else None
    resp_name = str(data.get("responsible_name") or "").strip()
    if tid and not resp_name:
        trow = conn.execute("SELECT name FROM teachers WHERE id=?", (tid,)).fetchone()
        if trow:
            resp_name = trow["name"]

    if item_id:
        existing = conn.execute("SELECT * FROM erp_gunotsav_items WHERE id=?", (item_id,)).fetchone()
        if not existing:
            raise LookupError("Gunotsav checklist item not found.")
        before = dict(existing)
        conn.execute(
            """UPDATE erp_gunotsav_items
               SET domain=?, title=?, register_template=?, responsible_teacher_id=?, responsible_name=?,
                   preparation_date=?, target_date=?, status=?, evidence_notes=?, updated_by=?, updated_at=CURRENT_TIMESTAMP
               WHERE id=?""",
            (
                domain,
                title,
                str(data.get("register_template") or "").strip(),
                tid,
                resp_name,
                str(data.get("preparation_date") or existing["preparation_date"] or "").strip(),
                str(data.get("target_date") or existing["target_date"] or "").strip(),
                req_status,
                str(data.get("evidence_notes") or "").strip(),
                user.get("username", ""),
                item_id,
            ),
        )
        action = "edit"
    else:
        cid = int(data.get("cycle_id") or 0)
        if not cid:
            row_c = conn.execute("SELECT id FROM erp_gunotsav_cycles ORDER BY id DESC LIMIT 1").fetchone()
            if not row_c:
                raise ValueError("No Gunotsav cycle exists.")
            cid = row_c["id"]
        seq = conn.execute("SELECT COUNT(*) FROM erp_gunotsav_items WHERE cycle_id=?", (cid,)).fetchone()[0] + 1
        code = str(data.get("item_code") or f"GUN-{seq:02d}").strip().upper()
        before = None
        cur = conn.execute(
            """INSERT INTO erp_gunotsav_items
               (cycle_id, item_code, domain, title, register_template, responsible_teacher_id, responsible_name,
                preparation_date, target_date, status, score_max, evidence_notes, updated_by)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                cid,
                code,
                domain,
                title,
                str(data.get("register_template") or "").strip(),
                tid,
                resp_name,
                str(data.get("preparation_date") or _today()).strip(),
                str(data.get("target_date") or "").strip(),
                req_status,
                float(data.get("score_max") or 10),
                str(data.get("evidence_notes") or "").strip(),
                user.get("username", ""),
            ),
        )
        item_id = cur.lastrowid
        action = "create"

    row = dict(conn.execute("SELECT * FROM erp_gunotsav_items WHERE id=?", (item_id,)).fetchone())
    ef.log_audit(
        conn,
        user=user,
        module_code="gunotsav",
        action=action,
        entity_type="gunotsav_item",
        entity_id=str(item_id),
        summary=f"Saved Gunotsav item {row['item_code']} ({row['status']})",
        before=before,
        after=row,
        ip=ip,
    )
    conn.commit()
    return row


def verify_gunotsav_item(conn: sqlite3.Connection, item_id: int, data: dict, user: dict, *, ip: str = "") -> dict:
    ensure_gunotsav_comm_schema(conn)
    existing = conn.execute("SELECT * FROM erp_gunotsav_items WHERE id=?", (int(item_id),)).fetchone()
    if not existing:
        raise LookupError("Gunotsav checklist item not found.")
    before = dict(existing)
    new_status = str(data.get("status") or "VERIFIED").upper()
    if new_status not in ("VERIFIED", "IN_PROGRESS", "READY_FOR_VERIFY"):
        raise ValueError("Invalid verification status.")
    score_obt = float(data.get("score_obtained") if data.get("score_obtained") not in (None, "") else existing["score_max"])
    if score_obt < 0 or score_obt > float(existing["score_max"]):
        raise ValueError(f"score_obtained must be between 0 and {existing['score_max']}.")
    notes = str(data.get("evidence_notes") if data.get("evidence_notes") is not None else existing["evidence_notes"] or "").strip()
    verified_by = user.get("username", "") if new_status == "VERIFIED" else ""
    verified_at = datetime.datetime.now().isoformat(timespec="seconds") if new_status == "VERIFIED" else None
    conn.execute(
        """UPDATE erp_gunotsav_items
           SET status=?, score_obtained=?, evidence_notes=?, verified_by=?, verified_at=?,
               preparation_date=CASE WHEN preparation_date='' THEN ? ELSE preparation_date END,
               updated_by=?, updated_at=CURRENT_TIMESTAMP
           WHERE id=?""",
        (new_status, round(score_obt, 2), notes, verified_by, verified_at, _today(), user.get("username", ""), int(item_id)),
    )
    row = dict(conn.execute("SELECT * FROM erp_gunotsav_items WHERE id=?", (int(item_id),)).fetchone())
    ef.log_audit(
        conn,
        user=user,
        module_code="gunotsav",
        action="approve",
        entity_type="gunotsav_item",
        entity_id=str(item_id),
        summary=f"Verification {new_status} for {row['item_code']} (score {score_obt}/{row['score_max']})",
        before=before,
        after=row,
        ip=ip,
    )
    conn.commit()
    return row


def upload_gunotsav_document(conn: sqlite3.Connection, item_id: int, filename: str, raw_bytes: bytes, mime_type: str, user: dict, *, ip: str = "") -> dict:
    ensure_gunotsav_comm_schema(conn)
    row = conn.execute("SELECT id FROM erp_gunotsav_items WHERE id=?", (int(item_id),)).fetchone()
    if not row:
        raise LookupError("Gunotsav checklist item not found.")
    return _save_vault_file(
        conn,
        module_code="gunotsav",
        entity_type="gunotsav_item",
        entity_id=int(item_id),
        filename=filename,
        raw_bytes=raw_bytes,
        mime_type=mime_type,
        user=user,
        ip=ip,
    )


def download_gunotsav_document(conn: sqlite3.Connection, doc_id: int) -> tuple[dict, bytes]:
    ensure_gunotsav_comm_schema(conn)
    return _read_vault_file(conn, doc_id, "gunotsav")


def export_gunotsav_xlsx(conn: sqlite3.Connection, *, cycle_id=None) -> tuple[bytes, str]:
    dash = get_gunotsav_dashboard(conn, cycle_id=cycle_id)
    wb = Workbook()
    st_h = wb.style(bold=True, color="FFFFFF", fill="1E3A8A", border=True, h="center")
    st_c = wb.style(border=True)

    ws1 = wb.add_sheet("Domain Summary")
    for ci, h in enumerate(["Domain", "Total Items", "Verified", "Max Score", "Score Obtained"], start=1):
        ws1.set(1, ci, h, st_h)
        ws1.widths[ci] = 20
    for ri, d in enumerate(dash["domain_summary"], start=2):
        for ci, v in enumerate([d["domain"], d["total"], d["verified"], d["score_max"], d["score_obtained"]], start=1):
            ws1.set(ri, ci, v, st_c)

    ws2 = wb.add_sheet("Gunotsav Checklist")
    for ci, h in enumerate(["Code", "Domain", "Item Title", "Template", "Responsible", "Prep Date", "Status", "Score", "Verified By"], start=1):
        ws2.set(1, ci, h, st_h)
        ws2.widths[ci] = 18
    for ri, it in enumerate(dash["items"], start=2):
        for ci, v in enumerate(
            [it["item_code"], it["domain"], it["title"], it["register_template"], it["responsible_name"], it["preparation_date"], it["status"], f"{it['score_obtained']}/{it['score_max']}", it["verified_by"]],
            start=1,
        ):
            ws2.set(ri, ci, v, st_c)

    cname = re.sub(r"[^A-Za-z0-9_-]+", "_", (dash["active_cycle"] or {}).get("cycle_name", "Gunotsav"))
    return wb.to_bytes(), f"{cname}_Readiness.xlsx"


def export_gunotsav_pdf(conn: sqlite3.Connection, *, cycle_id=None) -> tuple[bytes, str]:
    dash = get_gunotsav_dashboard(conn, cycle_id=cycle_id)
    cyc = dash["active_cycle"] or {"cycle_name": "Gunotsav", "assessment_year": "2026-27", "status": "PREPARATION"}
    sm = dash["summary"]
    sch = admin_modules.get_school_profile(conn)
    lines = [
        (14, True, sch.get("school_name", "FULESHWARI GIRLS HS SCHOOL")),
        (9.5, False, f"{sch.get('school_address', 'Sivasagar, Assam')} | Gunotsav Quality Assurance Summary"),
        (11, True, f"Cycle: {cyc['cycle_name']} ({cyc['assessment_year']}) | Status: {cyc['status']}"),
        (10, True, f"Verified: {sm.get('verified_items', 0)}/{sm.get('total_items', 0)} ({sm.get('readiness_pct', 0)}%) | Score: {sm.get('score_obtained', 0)}/{sm.get('score_max', 0)}"),
        (10, False, "-" * 86),
        (9.5, True, f"{'Code':8s} {'Domain':20s} {'Status':16s} {'Score':8s} {'Title':30s}"),
        (10, False, "-" * 86),
    ]
    for it in dash["items"][:28]:
        lines.append((
            9, False,
            f"{it['item_code'][:7]:8s} {it['domain'][:19]:20s} {it['status'][:15]:16s} {it['score_obtained']:>3.0f}/{it['score_max']:<4.0f} {it['title'][:30]}",
        ))
    lines.extend([
        (10, False, "-" * 86),
        (9, False, f"Generated on {_today()} | Fuleswari EduPortal"),
    ])

    cmds = ["BT"]
    y = 785
    for fsize, bold, txt in lines:
        font = "/F2" if bold else "/F1"
        cmds.append(f"{font} {fsize} Tf 1 0 0 1 40 {y} Tm ({_pdf_escape(txt)}) Tj")
        y -= 20 if fsize >= 11 else 16
    cmds.append("ET")
    stream_bytes = "\n".join(cmds).encode("ascii")

    objs = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R /F2 6 0 R >> >> >> endobj\n",
        f"4 0 obj << /Length {len(stream_bytes)} >>\nstream\n".encode("ascii") + stream_bytes + b"\nendstream endobj\n",
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Courier >> endobj\n",
        b"6 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Courier-Bold >> endobj\n",
    ]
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
    cname = re.sub(r"[^A-Za-z0-9_-]+", "_", cyc["cycle_name"])
    return bytes(out), f"{cname}_Report.pdf"


# --------------------------------------------------------------------------- Module N: School Communication
def _user_can_view_announcement(conn: sqlite3.Connection, user: dict, ann: dict) -> bool:
    role = user.get("role", "")
    pub = ann["publish_status"]
    if role in ("super_admin", "principal", "academic", "office"):
        return True
    if pub != "PUBLISHED":
        return False
    if role == "auditor":
        return True

    aud = ann["audience"]
    if aud == "ALL":
        return True
    if aud == "STAFF":
        return role in ("teacher", "pm_poshan", "librarian")
    if aud == "TEACHERS":
        return role == "teacher"
    if aud == "STUDENTS":
        return role == "student"
    if aud == "PARENTS":
        return role == "parent"
    if aud == "SECTION":
        sec_id = ann.get("target_section_id")
        if not sec_id:
            return False
        if role == "teacher" and user.get("teacher_id"):
            return bool(
                conn.execute(
                    "SELECT 1 FROM assignments WHERE teacher_id=? AND section_id=? LIMIT 1",
                    (user["teacher_id"], int(sec_id)),
                ).fetchone()
            )
        if role == "student":
            has_sa = bool(
                conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='erp_student_accounts'").fetchone()
            )
            if has_sa:
                return bool(
                    conn.execute(
                        """SELECT 1 FROM erp_student_profiles sp
                           JOIN erp_student_enrolments e ON e.student_id = sp.id
                           LEFT JOIN erp_student_accounts sa ON sa.student_id = sp.id
                           WHERE (sa.user_id = ? OR sp.student_uid = ?) AND e.section_id = ? AND e.enrolment_status = 'ACTIVE'
                           LIMIT 1""",
                        (user.get("id"), user.get("username", ""), int(sec_id)),
                    ).fetchone()
                )
            return bool(
                conn.execute(
                    """SELECT 1 FROM erp_student_profiles sp
                       JOIN erp_student_enrolments e ON e.student_id = sp.id
                       WHERE sp.student_uid = ? AND e.section_id = ? AND e.enrolment_status = 'ACTIVE'
                       LIMIT 1""",
                    (user.get("username", ""), int(sec_id)),
                ).fetchone()
            )
        if role == "parent":
            return bool(
                conn.execute(
                    """SELECT 1 FROM erp_guardians g
                       JOIN erp_student_guardians sg ON sg.guardian_id = g.id
                       JOIN erp_student_enrolments e ON e.student_id = sg.student_id
                       WHERE g.user_id = ? AND sg.is_verified = 1 AND e.section_id = ? AND e.enrolment_status = 'ACTIVE'
                       LIMIT 1""",
                    (user.get("id"), int(sec_id)),
                ).fetchone()
            )
    return False


def list_announcements(conn: sqlite3.Connection, user: dict, *, category=None, include_drafts=False, section_id=None) -> list:
    ensure_gunotsav_comm_schema(conn)
    act = _active_session(conn)
    where = ["a.session_id = ?"]
    args = [act["id"]]
    if category:
        where.append("a.category = ?")
        args.append(str(category).upper())
    if section_id:
        where.append("a.target_section_id = ?")
        args.append(int(section_id))
    if not include_drafts or user.get("role") not in ("super_admin", "principal", "academic", "office"):
        where.append("a.publish_status = 'PUBLISHED'")

    rows = [
        dict(r)
        for r in conn.execute(
            f"""SELECT a.*,
                       CASE WHEN s.id IS NOT NULL THEN c.name || ' - ' || s.name ELSE '' END AS section_label
                FROM erp_announcements a
                LEFT JOIN sections s ON s.id = a.target_section_id
                LEFT JOIN classes c ON c.id = s.class_id
                WHERE {' AND '.join(where)}
                ORDER BY a.id DESC LIMIT 200""",
            tuple(args),
        ).fetchall()
    ]

    docs_by_ann = {}
    for d in conn.execute(
        """SELECT id, entity_id, original_name, mime_type, size_bytes, uploaded_by, created_at AS uploaded_at
           FROM erp_documents
           WHERE module_code='communication' AND entity_type='announcement' AND is_deleted=0
           ORDER BY id DESC"""
    ).fetchall():
        docs_by_ann.setdefault(str(d["entity_id"]), []).append(dict(d))

    uid = user.get("id")
    out = []
    for a in rows:
        if not _user_can_view_announcement(conn, user, a):
            continue
        read_row = conn.execute(
            "SELECT read_at, acknowledged_at FROM erp_announcement_reads WHERE announcement_id=? AND user_id=?",
            (a["id"], uid),
        ).fetchone()
        cnts = conn.execute(
            """SELECT COUNT(*) AS rcnt,
                      COALESCE(SUM(CASE WHEN acknowledged_at != '' THEN 1 ELSE 0 END), 0) AS acnt
               FROM erp_announcement_reads WHERE announcement_id=?""",
            (a["id"],),
        ).fetchone()
        dcnt = conn.execute("SELECT COUNT(*) FROM erp_comm_dispatch_log WHERE announcement_id=?", (a["id"],)).fetchone()[0]
        a["is_read"] = bool(read_row)
        a["is_acknowledged"] = bool(read_row and read_row["acknowledged_at"])
        a["read_count"] = int(cnts["rcnt"] or 0)
        a["ack_count"] = int(cnts["acnt"] or 0)
        a["dispatch_count"] = int(dcnt or 0)
        a["attachments"] = docs_by_ann.get(str(a["id"]), [])
        out.append(a)
    return out


def save_announcement(conn: sqlite3.Connection, data: dict, user: dict, *, ip: str = "") -> dict:
    ensure_gunotsav_comm_schema(conn)
    act = _active_session(conn, data.get("session_id"))
    title = str(data.get("title") or "").strip()
    if not title:
        raise ValueError("Announcement title is required.")
    category = str(data.get("category") or "ANNOUNCEMENT").upper()
    if category not in ANN_CATEGORIES:
        raise ValueError("Invalid announcement category.")
    audience = str(data.get("audience") or "ALL").upper()
    if audience not in ANN_AUDIENCES:
        raise ValueError("Invalid audience.")
    target_section_id = int(data["target_section_id"]) if data.get("target_section_id") else None
    if audience == "SECTION" and not target_section_id:
        raise ValueError("target_section_id is required when audience is SECTION.")
    priority = str(data.get("priority") or "NORMAL").upper()
    language = str(data.get("language") or "EN").upper()
    pub_status = str(data.get("publish_status") or "DRAFT").upper()
    if pub_status not in ("DRAFT", "PUBLISHED", "ARCHIVED"):
        raise ValueError("Invalid publish_status.")
    requires_ack = 1 if data.get("requires_ack", True) not in (False, 0, "0", "false") else 0

    pub_by = user.get("username", "") if pub_status == "PUBLISHED" else ""
    pub_at = datetime.datetime.now().isoformat(timespec="seconds") if pub_status == "PUBLISHED" else None

    ann_id = int(data["id"]) if data.get("id") else None
    if ann_id:
        existing = conn.execute("SELECT * FROM erp_announcements WHERE id=?", (ann_id,)).fetchone()
        if not existing:
            raise LookupError("Announcement not found.")
        before = dict(existing)
        conn.execute(
            """UPDATE erp_announcements
               SET category=?, audience=?, target_section_id=?, priority=?, language=?,
                   title=?, title_as=?, body_text=?, body_as=?, event_date=?,
                   publish_status=?, requires_ack=?,
                   published_by=CASE WHEN ?='PUBLISHED' AND published_by='' THEN ? ELSE published_by END,
                   published_at=CASE WHEN ?='PUBLISHED' AND published_at IS NULL THEN ? ELSE published_at END,
                   updated_at=CURRENT_TIMESTAMP
               WHERE id=?""",
            (
                category,
                audience,
                target_section_id,
                priority,
                language,
                title,
                str(data.get("title_as") or "").strip(),
                str(data.get("body_text") or "").strip(),
                str(data.get("body_as") or "").strip(),
                str(data.get("event_date") or "").strip(),
                pub_status,
                requires_ack,
                pub_status,
                pub_by,
                pub_status,
                pub_at,
                ann_id,
            ),
        )
        action = "edit"
    else:
        before = None
        cur = conn.execute(
            """INSERT INTO erp_announcements
               (session_id, category, audience, target_section_id, priority, language,
                title, title_as, body_text, body_as, event_date, publish_status, requires_ack,
                published_by, published_at, created_by)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                act["id"],
                category,
                audience,
                target_section_id,
                priority,
                language,
                title,
                str(data.get("title_as") or "").strip(),
                str(data.get("body_text") or "").strip(),
                str(data.get("body_as") or "").strip(),
                str(data.get("event_date") or "").strip(),
                pub_status,
                requires_ack,
                pub_by,
                pub_at,
                user.get("username", ""),
            ),
        )
        ann_id = cur.lastrowid
        action = "create"

    row = dict(conn.execute("SELECT * FROM erp_announcements WHERE id=?", (ann_id,)).fetchone())
    ef.log_audit(
        conn,
        user=user,
        module_code="communication",
        action=action,
        entity_type="announcement",
        entity_id=str(ann_id),
        summary=f"Saved {category} '{title}' [{audience} / {pub_status}]",
        before=before,
        after=row,
        ip=ip,
    )
    conn.commit()
    return row


def publish_announcement(conn: sqlite3.Connection, ann_id: int, user: dict, *, ip: str = "") -> dict:
    ensure_gunotsav_comm_schema(conn)
    existing = conn.execute("SELECT * FROM erp_announcements WHERE id=?", (int(ann_id),)).fetchone()
    if not existing:
        raise LookupError("Announcement not found.")
    before = dict(existing)
    conn.execute(
        """UPDATE erp_announcements
           SET publish_status='PUBLISHED', published_by=?, published_at=CURRENT_TIMESTAMP, updated_at=CURRENT_TIMESTAMP
           WHERE id=?""",
        (user.get("username", ""), int(ann_id)),
    )
    row = dict(conn.execute("SELECT * FROM erp_announcements WHERE id=?", (int(ann_id),)).fetchone())
    ef.log_audit(
        conn,
        user=user,
        module_code="communication",
        action="publish",
        entity_type="announcement",
        entity_id=str(ann_id),
        summary=f"Published announcement '{row['title']}'",
        before=before,
        after=row,
        ip=ip,
    )
    conn.commit()
    return row


def acknowledge_announcement(conn: sqlite3.Connection, ann_id: int, user: dict, *, acknowledge: bool = True, ip: str = "") -> dict:
    ensure_gunotsav_comm_schema(conn)
    ann = conn.execute("SELECT * FROM erp_announcements WHERE id=?", (int(ann_id),)).fetchone()
    if not ann:
        raise LookupError("Announcement not found.")
    ann_d = dict(ann)
    if not _user_can_view_announcement(conn, user, ann_d):
        raise PermissionError("You are not authorized to access or acknowledge this notice.")
    ack_ts = datetime.datetime.now().isoformat(timespec="seconds") if acknowledge else ""
    conn.execute(
        """INSERT INTO erp_announcement_reads (announcement_id, user_id, read_at, acknowledged_at)
           VALUES (?, ?, CURRENT_TIMESTAMP, ?)
           ON CONFLICT(announcement_id, user_id) DO UPDATE SET
             acknowledged_at = CASE WHEN excluded.acknowledged_at != '' THEN excluded.acknowledged_at ELSE erp_announcement_reads.acknowledged_at END""",
        (int(ann_id), user["id"], ack_ts),
    )
    conn.commit()
    return dict(
        conn.execute(
            "SELECT * FROM erp_announcement_reads WHERE announcement_id=? AND user_id=?",
            (int(ann_id), user["id"]),
        ).fetchone()
    )


def get_announcement_ack_report(conn: sqlite3.Connection, ann_id: int) -> dict:
    ensure_gunotsav_comm_schema(conn)
    ann = conn.execute("SELECT * FROM erp_announcements WHERE id=?", (int(ann_id),)).fetchone()
    if not ann:
        raise LookupError("Announcement not found.")
    reads = [
        dict(r)
        for r in conn.execute(
            """SELECT ar.user_id, u.username, u.full_name, u.role, ar.read_at, ar.acknowledged_at
               FROM erp_announcement_reads ar
               JOIN users u ON u.id = ar.user_id
               WHERE ar.announcement_id=?
               ORDER BY ar.read_at DESC""",
            (int(ann_id),),
        ).fetchall()
    ]
    dispatches = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM erp_comm_dispatch_log WHERE announcement_id=? ORDER BY id DESC",
            (int(ann_id),),
        ).fetchall()
    ]
    return {
        "announcement": dict(ann),
        "read_count": len(reads),
        "ack_count": sum(1 for r in reads if r["acknowledged_at"]),
        "reads": reads,
        "dispatches": dispatches,
    }


def upload_announcement_attachment(conn: sqlite3.Connection, ann_id: int, filename: str, raw_bytes: bytes, mime_type: str, user: dict, *, ip: str = "") -> dict:
    ensure_gunotsav_comm_schema(conn)
    if not conn.execute("SELECT id FROM erp_announcements WHERE id=?", (int(ann_id),)).fetchone():
        raise LookupError("Announcement not found.")
    return _save_vault_file(
        conn,
        module_code="communication",
        entity_type="announcement",
        entity_id=int(ann_id),
        filename=filename,
        raw_bytes=raw_bytes,
        mime_type=mime_type,
        user=user,
        ip=ip,
    )


def download_announcement_attachment(conn: sqlite3.Connection, doc_id: int, user: dict) -> tuple[dict, bytes]:
    ensure_gunotsav_comm_schema(conn)
    meta, raw = _read_vault_file(conn, doc_id, "communication")
    ann = conn.execute("SELECT * FROM erp_announcements WHERE id=?", (int(meta["entity_id"]),)).fetchone()
    if not ann or not _user_can_view_announcement(conn, user, dict(ann)):
        raise PermissionError("You are not authorized to download this announcement attachment.")
    return meta, raw


def dispatch_external_notification(conn: sqlite3.Connection, ann_id: int, data: dict, user: dict, *, ip: str = "") -> dict:
    ensure_gunotsav_comm_schema(conn)
    ann = conn.execute("SELECT * FROM erp_announcements WHERE id=?", (int(ann_id),)).fetchone()
    if not ann:
        raise LookupError("Announcement not found.")
    if ann["publish_status"] != "PUBLISHED":
        raise ValueError("Publish the announcement before dispatching external notifications.")
    if not data.get("privacy_confirmed"):
        raise ValueError("Privacy redaction confirmation (privacy_confirmed=true) is required before external dispatch.")
    channel = str(data.get("channel") or "SMS").upper()
    if channel not in ("PORTAL", "SMS", "EMAIL", "WHATSAPP"):
        raise ValueError("channel must be PORTAL, SMS, EMAIL, or WHATSAPP.")

    aud = ann["audience"]
    if aud == "ALL":
        rcnt = conn.execute("SELECT COUNT(*) FROM users WHERE active=1").fetchone()[0]
    elif aud == "STAFF":
        rcnt = conn.execute("SELECT COUNT(*) FROM users WHERE active=1 AND role IN ('super_admin','principal','academic','office','teacher','pm_poshan','librarian')").fetchone()[0]
    elif aud == "TEACHERS":
        rcnt = conn.execute("SELECT COUNT(*) FROM users WHERE active=1 AND role='teacher'").fetchone()[0]
    elif aud == "STUDENTS":
        rcnt = conn.execute("SELECT COUNT(*) FROM erp_student_profiles WHERE is_archived=0 AND status='ACTIVE'").fetchone()[0]
    elif aud == "PARENTS":
        rcnt = conn.execute("SELECT COUNT(*) FROM erp_guardians").fetchone()[0]
    else:
        rcnt = conn.execute("SELECT COUNT(*) FROM erp_student_enrolments WHERE section_id=? AND enrolment_status='ACTIVE'", (ann["target_section_id"],)).fetchone()[0]

    cur = conn.execute(
        """INSERT INTO erp_comm_dispatch_log
           (announcement_id, channel, recipient_scope, recipient_count, privacy_redacted, status, notes, dispatched_by)
           VALUES (?,?,?,?,1,'SIMULATED',?,?)""",
        (
            int(ann_id),
            channel,
            f"AUDIENCE:{aud}",
            int(rcnt),
            str(data.get("notes") or "Privacy-redacted batch queued without exposing PII to logs").strip(),
            user.get("username", ""),
        ),
    )
    did = cur.lastrowid
    row = dict(conn.execute("SELECT * FROM erp_comm_dispatch_log WHERE id=?", (did,)).fetchone())
    ef.log_audit(
        conn,
        user=user,
        module_code="communication",
        action="publish",
        entity_type="comm_dispatch",
        entity_id=str(did),
        summary=f"Dispatched privacy-redacted {channel} batch for announcement #{ann_id} ({rcnt} recipient(s))",
        after=row,
        ip=ip,
    )
    conn.commit()
    return row


def get_academic_calendar_feed(conn: sqlite3.Connection, user: dict, *, session_id=None) -> dict:
    ensure_gunotsav_comm_schema(conn)
    act = _active_session(conn, session_id)
    events = []
    for h in conn.execute(
        "SELECT id, holiday_date, title, title_as, category, notes FROM erp_school_holidays WHERE session_id=? ORDER BY holiday_date",
        (act["id"],),
    ).fetchall():
        events.append({
            "source": "HOLIDAY",
            "date": h["holiday_date"],
            "title": h["title"],
            "title_as": h["title_as"],
            "category": h["category"],
            "notes": h["notes"],
        })
    for ex in conn.execute(
        "SELECT id, exam_name, exam_type, start_date, end_date, status FROM erp_exams WHERE session_id=? AND start_date != '' ORDER BY start_date",
        (act["id"],),
    ).fetchall():
        events.append({
            "source": "EXAM",
            "date": ex["start_date"],
            "title": f"{ex['exam_name']} ({ex['exam_type']})",
            "title_as": "",
            "category": "EXAM",
            "notes": f"{ex['start_date']} to {ex['end_date'] or ex['start_date']} [{ex['status']}]",
        })
    for a in list_announcements(conn, user, include_drafts=False):
        if a.get("event_date"):
            events.append({
                "source": "COMMUNICATION",
                "date": a["event_date"],
                "title": a["title"],
                "title_as": a["title_as"],
                "category": a["category"],
                "notes": f"Audience: {a['audience']}",
            })
    events.sort(key=lambda x: (x["date"], x["source"], x["title"]))
    return {"session": act, "events": events}


# --------------------------------------------------------------------------- Stage A Module 8: UDISE+ / MIS & Digital Archive Center
def get_udise_mis_summary(conn: sqlite3.Connection, *, session_id=None) -> dict:
    ensure_gunotsav_comm_schema(conn)
    act = _active_session(conn, session_id)
    sid = act["id"]
    enrol_rows = conn.execute(
        """SELECT c.name AS class_name,
                  COUNT(*) AS total_students,
                  SUM(CASE WHEN LOWER(COALESCE(s.gender,'female')) LIKE 'female%' THEN 1 ELSE 0 END) AS girls,
                  SUM(CASE WHEN LOWER(COALESCE(s.gender,'')) LIKE 'male%' THEN 1 ELSE 0 END) AS boys,
                  SUM(CASE WHEN TRIM(COALESCE(s.category,'')) = '' THEN 1 ELSE 0 END) AS missing_category
           FROM erp_student_enrolments e
           JOIN erp_student_profiles s ON s.id = e.student_id
           JOIN classes c ON c.id = e.class_id
           WHERE e.session_id=? AND e.enrolment_status='ACTIVE'
           GROUP BY c.id, c.name
           ORDER BY c.id, c.name""",
        (sid,),
    ).fetchall()
    staff_rows = conn.execute(
        """SELECT COALESCE(NULLIF(TRIM(staff_category),''), 'TEACHING') AS staff_category,
                  COUNT(*) AS total_staff
           FROM erp_staff_profiles WHERE is_archived=0 AND service_status='ACTIVE'
           GROUP BY COALESCE(NULLIF(TRIM(staff_category),''), 'TEACHING')"""
    ).fetchall()
    sections_cnt = conn.execute("SELECT COUNT(*) FROM sections").fetchone()[0]
    books_cnt = conn.execute("SELECT COALESCE(SUM(copies_total),0) FROM erp_library_books WHERE status='ACTIVE'").fetchone()[0]
    assets_cnt = conn.execute("SELECT COALESCE(SUM(quantity),0) FROM erp_school_assets WHERE condition_status != 'CONDEMNED'").fetchone()[0]
    pm_row = conn.execute("SELECT COUNT(*) AS meal_days, COALESCE(SUM(meals_served),0) AS total_meals FROM erp_pm_daily_meals WHERE session_id=?", (sid,)).fetchone()
    gun = get_gunotsav_dashboard(conn)
    return {
        "session": act,
        "enrolment_by_class": [dict(r) for r in enrol_rows],
        "total_enrolment": sum(int(r["total_students"] or 0) for r in enrol_rows),
        "staff_summary": [dict(r) for r in staff_rows],
        "total_staff": sum(int(r["total_staff"] or 0) for r in staff_rows),
        "sections_count": int(sections_cnt or 0),
        "library_books": int(books_cnt or 0),
        "active_assets": int(assets_cnt or 0),
        "pm_poshan_days": int(pm_row["meal_days"] or 0),
        "pm_poshan_meals": int(pm_row["total_meals"] or 0),
        "gunotsav_readiness_pct": gun.get("summary", {}).get("readiness_pct", 0),
    }


def export_udise_mis_xlsx(conn: sqlite3.Connection, *, session_id=None) -> tuple[bytes, str]:
    mis = get_udise_mis_summary(conn, session_id=session_id)
    wb = Workbook()
    st_h = wb.style(bold=True, color="FFFFFF", fill="1E3A8A", border=True, h="center")
    st_c = wb.style(border=True)
    ws1 = wb.add_sheet("UDISE Enrolment")
    for ci, h in enumerate(["Class", "Total Enrolment", "Girls", "Boys", "Category Missing"], start=1):
        ws1.set(1, ci, h, st_h)
        ws1.widths[ci] = 18
    for ri, r in enumerate(mis["enrolment_by_class"], start=2):
        for ci, v in enumerate([r["class_name"], r["total_students"], r["girls"], r["boys"], r["missing_category"]], start=1):
            ws1.set(ri, ci, v, st_c)

    ws2 = wb.add_sheet("Institutional Summary")
    for ci, h in enumerate(["Metric", "Value"], start=1):
        ws2.set(1, ci, h, st_h)
        ws2.widths[ci] = 28
    rows2 = [
        ("Academic Session", mis["session"]["session_name"]),
        ("Total Active Enrolment", mis["total_enrolment"]),
        ("Total Active Staff", mis["total_staff"]),
        ("Active Sections / Classrooms", mis["sections_count"]),
        ("Library Book Copies", mis["library_books"]),
        ("Active School Asset Units", mis["active_assets"]),
        ("PM POSHAN Meal Days / Meals", f"{mis['pm_poshan_days']} / {mis['pm_poshan_meals']}"),
        ("Gunotsav Readiness (%)", f"{mis['gunotsav_readiness_pct']}%"),
    ]
    for ri, (k, v) in enumerate(rows2, start=2):
        ws2.set(ri, 1, k, st_c)
        ws2.set(ri, 2, v, st_c)
    today_s = datetime.date.today().isoformat()
    return wb.to_bytes(), f"UDISE_MIS_Summary_{today_s}.xlsx"


def list_unified_archive(conn: sqlite3.Connection, user: dict, *, search=None, module_code=None) -> list:
    ensure_gunotsav_comm_schema(conn)
    role = user.get("role", "")
    perms = ef.get_user_permissions(conn, role)
    where = ["is_deleted = 0"]
    args = []
    if module_code:
        where.append("module_code = ?")
        args.append(str(module_code).strip().lower())
    if search:
        like = f"%{str(search).strip()}%"
        where.append("(original_name LIKE ? OR entity_type LIKE ? OR module_code LIKE ?)")
        args.extend([like, like, like])
    rows = conn.execute(
        f"""SELECT id, module_code, entity_type, entity_id, entity_type AS document_category, original_name,
                   mime_type, size_bytes, uploaded_by, created_at
            FROM erp_documents
            WHERE {' AND '.join(where)}
            ORDER BY id DESC LIMIT 150""",
        tuple(args),
    ).fetchall()
    out = []
    for r in rows:
        mc = r["module_code"] or "office"
        if role in ("super_admin", "principal", "auditor") or (perms.get(mc) and "view" in perms.get(mc, [])):
            out.append(dict(r))
    return out
