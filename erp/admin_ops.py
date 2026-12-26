"""Modules I, J, K, M: Finance & Accounts, PM POSHAN, School Office & Assets, and Library Management."""

import datetime
import hashlib
import os
import re
import sqlite3
import uuid

import admin_modules
from xlsx_writer import Workbook
from . import academics as acad
from . import foundation as ef
from . import upload_security as us

DEFAULT_PM_NORMS = [
    ("Rice", "kg", 100.0, 150.0, 150.0, 50.0),
    ("Dal / Pulses", "kg", 20.0, 30.0, 30.0, 15.0),
    ("Edible Oil", "kg", 5.0, 7.5, 7.5, 5.0),
    ("Vegetables & Condiments", "kg", 50.0, 75.0, 75.0, 10.0),
    ("Salt & Fuel/Gas", "unit", 2.0, 3.0, 3.0, 5.0),
]

DEFAULT_PM_MENUS = [
    ("MONDAY", "MON-DAL-VEG", "Rice, Masoor Dal & Seasonal Vegetables", "Rice, Masoor Dal, Mixed Seasonal Vegetables", "UPPER_PRIMARY", 700, 20.0),
    ("TUESDAY", "TUE-DAL-SOYA", "Rice, Dal & Soyabean Curry", "Rice, Moong/Masoor Dal, Potato-Soyabean Curry", "UPPER_PRIMARY", 720, 22.0),
    ("WEDNESDAY", "WED-KHICHURI-EGG", "Vegetable Khichuri & Egg / Paneer", "Vegetable Khichuri, Boiled Egg / Paneer Sabzi", "UPPER_PRIMARY", 750, 24.0),
    ("THURSDAY", "THU-MOONG-SAAG", "Rice, Moong Dal & Leafy Greens", "Rice, Moong Dal, Green Leafy Sabzi", "UPPER_PRIMARY", 700, 20.0),
    ("FRIDAY", "FRI-CHANA-VEG", "Rice, Chana Dal & Potato-Peas Curry", "Rice, Chana Dal, Mix Veg Curry", "UPPER_PRIMARY", 710, 21.0),
    ("SATURDAY", "SAT-PULAO-SPROUT", "Vegetable Pulao / Khichuri & Egg / Sprouts", "Vegetable Pulao, Sprouts & Boiled Egg", "UPPER_PRIMARY", 740, 23.0),
]

ALLOWED_PM_BILL_EXTS = {".pdf", ".png", ".jpg", ".jpeg", ".xlsx", ".csv", ".txt", ".docx"}
MAX_PM_BILL_BYTES = 5 * 1024 * 1024


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, ddl: str) -> None:
    cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")


def _ensure_pm_stock_ledger_issue_support(conn: sqlite3.Connection) -> None:
    row = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='erp_pm_stock_ledger'").fetchone()
    if not row or not row[0]:
        return
    if "'ISSUE'" not in row[0]:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(erp_pm_stock_ledger)").fetchall()}
        vendor_expr = "COALESCE(vendor_name, '')" if "vendor_name" in cols else "''"
        bill_no_expr = "COALESCE(bill_no, '')" if "bill_no" in cols else "''"
        bill_date_expr = "COALESCE(bill_date, '')" if "bill_date" in cols else "''"
        conn.executescript(f"""
            CREATE TABLE erp_pm_stock_ledger__new (
                id INTEGER PRIMARY KEY,
                session_id INTEGER NOT NULL REFERENCES academic_sessions(id) ON DELETE CASCADE,
                entry_date TEXT NOT NULL,
                item_name TEXT NOT NULL,
                entry_type TEXT NOT NULL CHECK (entry_type IN ('OPENING','PURCHASE','ISSUE','CONSUMPTION','ADJUSTMENT')),
                qty_in REAL NOT NULL DEFAULT 0 CHECK (qty_in >= 0),
                qty_out REAL NOT NULL DEFAULT 0 CHECK (qty_out >= 0),
                unit TEXT NOT NULL DEFAULT 'kg',
                unit_cost REAL NOT NULL DEFAULT 0,
                total_cost REAL NOT NULL DEFAULT 0,
                vendor_or_ref TEXT DEFAULT '',
                vendor_name TEXT DEFAULT '',
                bill_no TEXT DEFAULT '',
                bill_date TEXT DEFAULT '',
                meal_id INTEGER REFERENCES erp_pm_daily_meals(id) ON DELETE SET NULL,
                remarks TEXT DEFAULT '',
                entered_by TEXT DEFAULT '',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            INSERT INTO erp_pm_stock_ledger__new
                (id, session_id, entry_date, item_name, entry_type, qty_in, qty_out, unit, unit_cost, total_cost,
                 vendor_or_ref, vendor_name, bill_no, bill_date, meal_id, remarks, entered_by, created_at)
            SELECT id, session_id, entry_date, item_name, entry_type, qty_in, qty_out, unit, unit_cost, total_cost,
                   COALESCE(vendor_or_ref, ''), {vendor_expr}, {bill_no_expr}, {bill_date_expr}, meal_id,
                   COALESCE(remarks, ''), COALESCE(entered_by, ''), created_at
            FROM erp_pm_stock_ledger;
            DROP TABLE erp_pm_stock_ledger;
            ALTER TABLE erp_pm_stock_ledger__new RENAME TO erp_pm_stock_ledger;
            CREATE INDEX IF NOT EXISTS idx_pm_stock_item ON erp_pm_stock_ledger(item_name, entry_date);
        """)
    else:
        _ensure_column(conn, "erp_pm_stock_ledger", "vendor_name", "TEXT DEFAULT ''")
        _ensure_column(conn, "erp_pm_stock_ledger", "bill_no", "TEXT DEFAULT ''")
        _ensure_column(conn, "erp_pm_stock_ledger", "bill_date", "TEXT DEFAULT ''")


def _today() -> str:
    return datetime.date.today().isoformat()


def _parse_iso_date_opt(val, label: str) -> str | None:
    s = str(val or "").strip()
    if not s:
        return None
    try:
        return datetime.date.fromisoformat(s).isoformat()
    except ValueError as exc:
        raise ValueError(f"{label} must be in YYYY-MM-DD format.") from exc


def _validate_date_range(date_from=None, date_to=None) -> tuple[str | None, str | None]:
    df = _parse_iso_date_opt(date_from, "date_from")
    dt = _parse_iso_date_opt(date_to, "date_to")
    if df and dt and df > dt:
        raise ValueError("date_from cannot be after date_to.")
    return df, dt


def _pdf_escape(txt: str) -> str:
    safe = (txt or "").encode("ascii", "replace").decode("ascii")
    return safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _build_pdf_bytes(lines: list[tuple[float, bool, str]], *, y_start: int = 785, max_lines: int = 44) -> bytes:
    """Build a lightweight %PDF-1.4 single-page report from (font_size, is_bold, text) lines."""
    cmds = ["BT"]
    y = y_start
    for fsize, bold, txt in lines[:max_lines]:
        if y < 38:
            break
        font = "/F2" if bold else "/F1"
        cmds.append(f"{font} {fsize} Tf 1 0 0 1 42 {y} Tm ({_pdf_escape(txt)}) Tj")
        y -= 18 if fsize >= 11 else 14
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
    return bytes(out)


def _store_vault_attachment(
    conn: sqlite3.Connection,
    *,
    module_code: str,
    entity_type: str,
    entity_id: str,
    subdir: str,
    filename: str,
    content_base64: str,
    allowed_exts: set,
    max_bytes: int,
    audit_action: str,
    audit_summary_prefix: str,
    user: dict,
    ip: str = "",
) -> dict:
    """Validate signature, store bytes in private SHA-256 vault, record erp_documents and log audit."""
    raw = us.decode_base64_upload(content_base64, max_bytes=max_bytes)
    orig_name, _ext, canonical_mime = us.validate_file_signature(filename, raw, allowed_exts=allowed_exts)
    safe_tail = re.sub(r"[^A-Za-z0-9._-]+", "_", orig_name)[:64]
    rel_path = os.path.join(subdir, str(entity_id), f"{uuid.uuid4().hex[:12]}_{safe_tail}").replace("\\", "/")
    vdir = os.path.realpath(ef.vault_dir())
    dest = os.path.realpath(os.path.join(vdir, rel_path))
    if not dest.startswith(vdir + os.sep):
        raise ValueError("Invalid vault target path.")
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with open(dest, "wb") as f:
        f.write(raw)
    sha = hashlib.sha256(raw).hexdigest()
    cur = conn.execute(
        """INSERT INTO erp_documents
           (module_code, entity_type, entity_id, original_name, stored_rel_path, mime_type, size_bytes, sha256, uploaded_by)
           VALUES (?,?,?,?,?,?,?,?,?)""",
        (module_code, entity_type, str(entity_id), orig_name, rel_path, canonical_mime, len(raw), sha, user.get("id") if user else None),
    )
    doc_id = cur.lastrowid
    row = dict(
        conn.execute(
            "SELECT id, entity_id, original_name, mime_type, size_bytes, sha256, uploaded_by, created_at FROM erp_documents WHERE id=?",
            (doc_id,),
        ).fetchone()
    )
    ef.log_audit(
        conn,
        user=user,
        module_code=module_code,
        action=audit_action,
        entity_type="erp_documents",
        entity_id=str(doc_id),
        summary=f"{audit_summary_prefix} '{orig_name}'",
        after={"entity_type": entity_type, "entity_id": str(entity_id), "sha256": sha, "size_bytes": len(raw)},
        ip=ip,
    )
    conn.commit()
    return row


def _read_vault_attachment(
    conn: sqlite3.Connection,
    *,
    doc_id: int,
    module_code: str,
    label: str,
    user: dict,
    ip: str = "",
) -> tuple[bytes, str, str]:
    """Read verified attachment from private SHA-256 vault for the given module and log access."""
    row = conn.execute(
        "SELECT * FROM erp_documents WHERE id=? AND module_code=? AND is_deleted=0",
        (int(doc_id), module_code),
    ).fetchone()
    if not row:
        raise LookupError(f"{label} not found.")
    vdir = os.path.realpath(ef.vault_dir())
    full = os.path.realpath(os.path.join(vdir, row["stored_rel_path"]))
    if not full.startswith(vdir + os.sep) or not os.path.isfile(full):
        raise LookupError(f"Stored {label.lower()} file is missing from vault.")
    with open(full, "rb") as f:
        data = f.read()
    ef.log_audit(
        conn,
        user=user,
        module_code=module_code,
        action="DOCUMENT_DOWNLOAD",
        entity_type="erp_documents",
        entity_id=str(doc_id),
        summary=f"Downloaded {label.lower()} '{row['original_name']}'",
        ip=ip,
    )
    conn.commit()
    return data, row["original_name"], row["mime_type"]


def _active_session_id(conn: sqlite3.Connection, session_id=None) -> int:
    if session_id:
        row = conn.execute("SELECT id FROM academic_sessions WHERE id=?", (int(session_id),)).fetchone()
        if not row:
            raise ValueError("Academic session not found.")
        return int(row[0])
    act = admin_modules.get_active_session(conn)
    if not act:
        raise ValueError("No active academic session configured.")
    return int(act["id"])


def ensure_admin_ops_schema(conn: sqlite3.Connection) -> None:
    """Apply idempotent migration 008_erp_administration and seed default PM POSHAN norms."""
    acad.ensure_academics_schema(conn)
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS erp_finance_funds (
            id INTEGER PRIMARY KEY,
            session_id INTEGER NOT NULL REFERENCES academic_sessions(id) ON DELETE CASCADE,
            fund_name TEXT NOT NULL,
            fund_code TEXT NOT NULL,
            source_type TEXT NOT NULL DEFAULT 'SCHOOL_FUND' CHECK (
                source_type IN ('GOVERNMENT_GRANT','PM_POSHAN','SAMAGRA_SHIKSHA','SCHOOL_FUND','SMDC','DONATION','FEE','OTHER')
            ),
            opening_balance REAL NOT NULL DEFAULT 0,
            allocated_budget REAL NOT NULL DEFAULT 0,
            remarks TEXT DEFAULT '',
            is_active INTEGER NOT NULL DEFAULT 1,
            created_by TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(session_id, fund_code)
        );

        CREATE TABLE IF NOT EXISTS erp_finance_transactions (
            id INTEGER PRIMARY KEY,
            session_id INTEGER NOT NULL REFERENCES academic_sessions(id) ON DELETE CASCADE,
            fund_id INTEGER NOT NULL REFERENCES erp_finance_funds(id) ON DELETE RESTRICT,
            voucher_no TEXT NOT NULL,
            txn_date TEXT NOT NULL,
            txn_type TEXT NOT NULL CHECK (txn_type IN ('RECEIPT','PAYMENT','GRANT_IN','TRANSFER_IN','TRANSFER_OUT','REVERSAL')),
            ledger_book TEXT NOT NULL DEFAULT 'BANK' CHECK (ledger_book IN ('CASH','BANK','GRANT')),
            category TEXT NOT NULL DEFAULT 'General',
            party_name TEXT DEFAULT '',
            amount REAL NOT NULL CHECK (amount > 0),
            payment_mode TEXT NOT NULL DEFAULT 'BANK_TRANSFER' CHECK (payment_mode IN ('CASH','BANK_TRANSFER','PFMS','CHEQUE','UPI','OTHER')),
            reference_no TEXT DEFAULT '',
            narration TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'POSTED' CHECK (status IN ('POSTED','REVERSED')),
            reversed_txn_id INTEGER REFERENCES erp_finance_transactions(id) ON DELETE SET NULL,
            reversal_reason TEXT DEFAULT '',
            created_by TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(session_id, voucher_no)
        );

        CREATE TABLE IF NOT EXISTS erp_pm_norms (
            id INTEGER PRIMARY KEY,
            item_name TEXT NOT NULL UNIQUE COLLATE NOCASE,
            unit TEXT NOT NULL DEFAULT 'kg' CHECK (unit IN ('kg','g','litre','unit','packet')),
            primary_per_student_g REAL NOT NULL DEFAULT 0,
            upper_primary_per_student_g REAL NOT NULL DEFAULT 0,
            secondary_per_student_g REAL NOT NULL DEFAULT 0,
            reorder_level REAL NOT NULL DEFAULT 10,
            is_active INTEGER NOT NULL DEFAULT 1,
            updated_by TEXT DEFAULT '',
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS erp_pm_daily_meals (
            id INTEGER PRIMARY KEY,
            session_id INTEGER NOT NULL REFERENCES academic_sessions(id) ON DELETE CASCADE,
            meal_date TEXT NOT NULL UNIQUE,
            classes_served TEXT DEFAULT 'Class VI - VIII',
            enrolled_present INTEGER NOT NULL DEFAULT 0 CHECK (enrolled_present >= 0),
            meals_served INTEGER NOT NULL DEFAULT 0 CHECK (meals_served >= 0),
            menu_items TEXT NOT NULL DEFAULT 'Rice, Dal & Seasonal Vegetables',
            cook_cum_helpers_present INTEGER NOT NULL DEFAULT 2 CHECK (cook_cum_helpers_present >= 0),
            rice_consumed_kg REAL NOT NULL DEFAULT 0,
            dal_consumed_kg REAL NOT NULL DEFAULT 0,
            oil_consumed_kg REAL NOT NULL DEFAULT 0,
            veg_cost REAL NOT NULL DEFAULT 0,
            other_cost REAL NOT NULL DEFAULT 0,
            remarks TEXT DEFAULT '',
            entered_by TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS erp_pm_stock_ledger (
            id INTEGER PRIMARY KEY,
            session_id INTEGER NOT NULL REFERENCES academic_sessions(id) ON DELETE CASCADE,
            entry_date TEXT NOT NULL,
            item_name TEXT NOT NULL,
            entry_type TEXT NOT NULL CHECK (entry_type IN ('OPENING','PURCHASE','CONSUMPTION','ADJUSTMENT')),
            qty_in REAL NOT NULL DEFAULT 0 CHECK (qty_in >= 0),
            qty_out REAL NOT NULL DEFAULT 0 CHECK (qty_out >= 0),
            unit TEXT NOT NULL DEFAULT 'kg',
            unit_cost REAL NOT NULL DEFAULT 0,
            total_cost REAL NOT NULL DEFAULT 0,
            vendor_or_ref TEXT DEFAULT '',
            meal_id INTEGER REFERENCES erp_pm_daily_meals(id) ON DELETE SET NULL,
            remarks TEXT DEFAULT '',
            entered_by TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS erp_office_records (
            id INTEGER PRIMARY KEY,
            session_id INTEGER NOT NULL REFERENCES academic_sessions(id) ON DELETE CASCADE,
            record_type TEXT NOT NULL CHECK (record_type IN ('OFFICIAL_LETTER','OFFICE_ORDER','INWARD_MAIL','OUTWARD_MAIL','SMDC_MINUTE','NOTICE')),
            ref_no TEXT NOT NULL UNIQUE,
            record_date TEXT NOT NULL,
            language TEXT NOT NULL DEFAULT 'EN' CHECK (language IN ('EN','AS','BILINGUAL')),
            subject TEXT NOT NULL,
            counterparty TEXT DEFAULT '',
            body_text TEXT DEFAULT '',
            assamese_text TEXT DEFAULT '',
            resolution_status TEXT NOT NULL DEFAULT 'OPEN' CHECK (resolution_status IN ('OPEN','ACTION_TAKEN','FILED','APPROVED')),
            created_by TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS erp_school_assets (
            id INTEGER PRIMARY KEY,
            asset_code TEXT NOT NULL UNIQUE,
            asset_name TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT 'FURNITURE' CHECK (
                category IN ('FURNITURE','ICT_LAB','SCIENCE_LAB','SPORTS','LIBRARY_FIXTURE','UTILITY','OTHER')
            ),
            location TEXT DEFAULT '',
            quantity INTEGER NOT NULL DEFAULT 1 CHECK (quantity >= 0),
            purchase_date TEXT DEFAULT '',
            purchase_value REAL NOT NULL DEFAULT 0,
            condition_status TEXT NOT NULL DEFAULT 'GOOD' CHECK (condition_status IN ('GOOD','NEEDS_REPAIR','DAMAGED','CONDEMNED')),
            maintenance_notes TEXT DEFAULT '',
            last_inspected_date TEXT DEFAULT '',
            updated_by TEXT DEFAULT '',
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS erp_library_books (
            id INTEGER PRIMARY KEY,
            accession_no TEXT NOT NULL UNIQUE,
            isbn TEXT DEFAULT '',
            title TEXT NOT NULL,
            author TEXT DEFAULT '',
            publisher TEXT DEFAULT '',
            category TEXT DEFAULT 'General',
            language TEXT NOT NULL DEFAULT 'EN' CHECK (language IN ('EN','AS','HI','BILINGUAL','OTHER')),
            shelf_location TEXT DEFAULT '',
            copies_total INTEGER NOT NULL DEFAULT 1 CHECK (copies_total >= 1),
            copies_available INTEGER NOT NULL DEFAULT 1 CHECK (copies_available >= 0),
            price REAL NOT NULL DEFAULT 0,
            added_date TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','ARCHIVED')),
            created_by TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS erp_library_issues (
            id INTEGER PRIMARY KEY,
            book_id INTEGER NOT NULL REFERENCES erp_library_books(id) ON DELETE CASCADE,
            borrower_type TEXT NOT NULL CHECK (borrower_type IN ('STUDENT','TEACHER','STAFF')),
            student_id INTEGER REFERENCES erp_student_profiles(id) ON DELETE SET NULL,
            teacher_id INTEGER REFERENCES teachers(id) ON DELETE SET NULL,
            borrower_name TEXT NOT NULL,
            borrower_ref TEXT DEFAULT '',
            issue_date TEXT NOT NULL,
            due_date TEXT NOT NULL,
            return_date TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'ISSUED' CHECK (status IN ('ISSUED','RETURNED','LOST','DAMAGED')),
            fine_amount REAL NOT NULL DEFAULT 0,
            remarks TEXT DEFAULT '',
            issued_by TEXT DEFAULT '',
            returned_by TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE INDEX IF NOT EXISTS idx_fin_txn_session ON erp_finance_transactions(session_id, fund_id, txn_date);
        CREATE INDEX IF NOT EXISTS idx_pm_stock_item ON erp_pm_stock_ledger(item_name, entry_date);
        CREATE INDEX IF NOT EXISTS idx_office_rec_type ON erp_office_records(session_id, record_type, record_date);
        CREATE INDEX IF NOT EXISTS idx_lib_issue_status ON erp_library_issues(status, due_date);

        CREATE TABLE IF NOT EXISTS erp_pm_menus (
            id INTEGER PRIMARY KEY,
            day_of_week TEXT NOT NULL CHECK (day_of_week IN ('MONDAY','TUESDAY','WEDNESDAY','THURSDAY','FRIDAY','SATURDAY','ANY')),
            menu_code TEXT NOT NULL UNIQUE,
            menu_name TEXT NOT NULL,
            menu_items TEXT NOT NULL,
            grade_band TEXT NOT NULL DEFAULT 'UPPER_PRIMARY' CHECK (grade_band IN ('PRIMARY','UPPER_PRIMARY','SECONDARY')),
            calories_kcal INTEGER NOT NULL DEFAULT 700,
            protein_g REAL NOT NULL DEFAULT 20.0,
            is_active INTEGER NOT NULL DEFAULT 1,
            updated_by TEXT DEFAULT '',
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS erp_pm_purchase_lists (
            id INTEGER PRIMARY KEY,
            session_id INTEGER NOT NULL REFERENCES academic_sessions(id) ON DELETE CASCADE,
            list_date TEXT NOT NULL,
            title TEXT NOT NULL,
            meal_days_planned INTEGER NOT NULL DEFAULT 5 CHECK (meal_days_planned >= 1),
            expected_students INTEGER NOT NULL DEFAULT 100 CHECK (expected_students >= 1),
            grade_band TEXT NOT NULL DEFAULT 'UPPER_PRIMARY' CHECK (grade_band IN ('PRIMARY','UPPER_PRIMARY','SECONDARY')),
            estimated_cost REAL NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'DRAFT' CHECK (status IN ('DRAFT','VERIFIED','PURCHASED')),
            verified_by TEXT DEFAULT '',
            verified_at TEXT DEFAULT '',
            notes TEXT DEFAULT '',
            created_by TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS erp_pm_purchase_list_items (
            id INTEGER PRIMARY KEY,
            list_id INTEGER NOT NULL REFERENCES erp_pm_purchase_lists(id) ON DELETE CASCADE,
            item_name TEXT NOT NULL,
            unit TEXT NOT NULL DEFAULT 'kg',
            required_qty REAL NOT NULL DEFAULT 0,
            current_stock REAL NOT NULL DEFAULT 0,
            shortfall_qty REAL NOT NULL DEFAULT 0,
            est_unit_cost REAL NOT NULL DEFAULT 0,
            est_total_cost REAL NOT NULL DEFAULT 0,
            preferred_vendor TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING','PURCHASED')),
            stock_ledger_id INTEGER DEFAULT NULL
        );

        CREATE TABLE IF NOT EXISTS erp_pm_fund_ledger (
            id INTEGER PRIMARY KEY,
            session_id INTEGER NOT NULL REFERENCES academic_sessions(id) ON DELETE CASCADE,
            entry_date TEXT NOT NULL,
            voucher_no TEXT NOT NULL,
            entry_direction TEXT NOT NULL CHECK (entry_direction IN ('IN','OUT')),
            fund_head TEXT NOT NULL CHECK (fund_head IN ('GRANT_RECEIVED','OPENING_FUND','COOKING_COST','PURCHASE_EXPENSE','CCH_HONORARIUM','KITCHEN_UTENSIL','MME_EXPENSE','OTHER_EXPENSE')),
            amount REAL NOT NULL CHECK (amount > 0),
            party_vendor TEXT DEFAULT '',
            bill_no TEXT DEFAULT '',
            remarks TEXT DEFAULT '',
            stock_ledger_id INTEGER DEFAULT NULL,
            created_by TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(session_id, voucher_no)
        );
    """)
    _ensure_pm_stock_ledger_issue_support(conn)
    _ensure_column(conn, "erp_pm_daily_meals", "grade_band", "TEXT DEFAULT 'UPPER_PRIMARY'")
    _ensure_column(conn, "erp_pm_daily_meals", "menu_id", "INTEGER DEFAULT NULL")
    _ensure_column(conn, "erp_pm_daily_meals", "veg_consumed_kg", "REAL NOT NULL DEFAULT 0")
    _ensure_column(conn, "erp_pm_daily_meals", "salt_units_consumed", "REAL NOT NULL DEFAULT 0")
    _ensure_column(conn, "erp_pm_daily_meals", "attendance_verified", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(conn, "erp_pm_daily_meals", "eligible_from_attendance", "INTEGER DEFAULT NULL")

    if conn.execute("SELECT COUNT(*) FROM erp_pm_norms").fetchone()[0] == 0:
        for item_name, unit, p_g, up_g, sec_g, reorder in DEFAULT_PM_NORMS:
            conn.execute(
                """INSERT INTO erp_pm_norms
                   (item_name, unit, primary_per_student_g, upper_primary_per_student_g, secondary_per_student_g, reorder_level, updated_by)
                   VALUES (?,?,?,?,?,?,?)""",
                (item_name, unit, p_g, up_g, sec_g, reorder, "system_seed"),
            )
    if conn.execute("SELECT COUNT(*) FROM erp_pm_menus").fetchone()[0] == 0:
        for day, code, name, items, band, kcal, prot in DEFAULT_PM_MENUS:
            conn.execute(
                """INSERT INTO erp_pm_menus
                   (day_of_week, menu_code, menu_name, menu_items, grade_band, calories_kcal, protein_g, updated_by)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (day, code, name, items, band, kcal, prot, "system_seed"),
            )
    conn.execute(
        "INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)",
        ("008_erp_administration",),
    )
    conn.execute(
        "INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)",
        ("014_pm_poshan_complete",),
    )

    if not conn.execute("SELECT 1 FROM schema_migrations WHERE version='018_office_assets_docs_v2'").fetchone():
        off_cols = {r[1] for r in conn.execute("PRAGMA table_info(erp_office_records)").fetchall()}
        for col, cdef in (
            ("workflow_stage", "TEXT NOT NULL DEFAULT 'DRAFT'"),
            ("workflow_remarks", "TEXT DEFAULT ''"),
            ("verified_by", "TEXT DEFAULT ''"),
            ("verified_at", "TEXT DEFAULT ''"),
        ):
            if col not in off_cols:
                conn.execute(f"ALTER TABLE erp_office_records ADD COLUMN {col} {cdef}")

        conn.executescript("""
            CREATE TABLE IF NOT EXISTS erp_office_visitors (
                id INTEGER PRIMARY KEY,
                session_id INTEGER NOT NULL REFERENCES academic_sessions(id) ON DELETE CASCADE,
                visit_date TEXT NOT NULL,
                visitor_name TEXT NOT NULL,
                contact_phone TEXT DEFAULT '',
                organization TEXT DEFAULT '',
                purpose TEXT NOT NULL,
                person_to_meet TEXT DEFAULT '',
                id_proof_ref TEXT DEFAULT '',
                time_in TEXT DEFAULT '',
                time_out TEXT DEFAULT '',
                badge_no TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT 'CHECKED_IN' CHECK (status IN ('CHECKED_IN','CHECKED_OUT')),
                remarks TEXT DEFAULT '',
                logged_by TEXT DEFAULT '',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS erp_asset_movements (
                id INTEGER PRIMARY KEY,
                session_id INTEGER NOT NULL REFERENCES academic_sessions(id) ON DELETE CASCADE,
                asset_id INTEGER NOT NULL REFERENCES erp_school_assets(id) ON DELETE CASCADE,
                movement_date TEXT NOT NULL,
                movement_type TEXT NOT NULL CHECK (movement_type IN ('ISSUE','RETURN','TRANSFER','MAINTENANCE','DISPOSAL_PROPOSAL')),
                qty INTEGER NOT NULL DEFAULT 1 CHECK (qty >= 0),
                from_location TEXT DEFAULT '',
                to_location TEXT DEFAULT '',
                custodian_name TEXT DEFAULT '',
                reason TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','PROPOSED','APPROVED','REJECTED','COMPLETED')),
                approved_by TEXT DEFAULT '',
                entered_by TEXT DEFAULT '',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS erp_asset_stocktaking (
                id INTEGER PRIMARY KEY,
                session_id INTEGER NOT NULL REFERENCES academic_sessions(id) ON DELETE CASCADE,
                audit_date TEXT NOT NULL,
                asset_id INTEGER NOT NULL REFERENCES erp_school_assets(id) ON DELETE CASCADE,
                recorded_qty INTEGER NOT NULL DEFAULT 0,
                found_qty INTEGER NOT NULL DEFAULT 0 CHECK (found_qty >= 0),
                discrepancy INTEGER NOT NULL DEFAULT 0,
                remarks TEXT DEFAULT '',
                verified_by TEXT DEFAULT '',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
        """)
        conn.execute(
            "INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)",
            ("018_office_assets_docs_v2",),
        )

    if not conn.execute("SELECT 1 FROM schema_migrations WHERE version='019_pm_kitchen_and_period_lock'").fetchone():
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS erp_pm_kitchen_logs (
                id INTEGER PRIMARY KEY,
                session_id INTEGER NOT NULL REFERENCES academic_sessions(id) ON DELETE CASCADE,
                log_date TEXT NOT NULL,
                kitchen_clean INTEGER NOT NULL DEFAULT 1,
                utensils_sanitized INTEGER NOT NULL DEFAULT 1,
                drinking_water_ok INTEGER NOT NULL DEFAULT 1,
                meal_tasted_by TEXT DEFAULT '',
                cch_names TEXT DEFAULT '',
                cch_present_count INTEGER NOT NULL DEFAULT 0,
                incident_notes TEXT DEFAULT '',
                corrective_action TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT 'CLOSED' CHECK (status IN ('OPEN','CLOSED')),
                entered_by TEXT DEFAULT '',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS erp_pm_monthly_locks (
                id INTEGER PRIMARY KEY,
                session_id INTEGER NOT NULL REFERENCES academic_sessions(id) ON DELETE CASCADE,
                month_key TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'DRAFT' CHECK (status IN ('DRAFT','SUBMITTED','APPROVED','RETURNED')),
                submitted_by TEXT DEFAULT '',
                submitted_at TEXT DEFAULT '',
                approved_by TEXT DEFAULT '',
                approved_at TEXT DEFAULT '',
                remarks TEXT DEFAULT '',
                is_locked INTEGER NOT NULL DEFAULT 0,
                UNIQUE(session_id, month_key)
            );
        """)
        conn.execute(
            "INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)",
            ("019_pm_kitchen_and_period_lock",),
        )
    if not conn.execute("SELECT 1 FROM schema_migrations WHERE version='022_finance_budget_uc_lock'").fetchone():
        fcols = {r[1] for r in conn.execute("PRAGMA table_info(erp_finance_transactions)").fetchall()}
        if "approval_status" not in fcols:
            conn.execute("ALTER TABLE erp_finance_transactions ADD COLUMN approval_status TEXT NOT NULL DEFAULT 'PENDING_APPROVAL'")
        if "approved_by" not in fcols:
            conn.execute("ALTER TABLE erp_finance_transactions ADD COLUMN approved_by TEXT DEFAULT ''")
        if "approved_at" not in fcols:
            conn.execute("ALTER TABLE erp_finance_transactions ADD COLUMN approved_at TEXT DEFAULT ''")
        if "approval_remarks" not in fcols:
            conn.execute("ALTER TABLE erp_finance_transactions ADD COLUMN approval_remarks TEXT DEFAULT ''")
        if "bill_doc_id" not in fcols:
            conn.execute("ALTER TABLE erp_finance_transactions ADD COLUMN bill_doc_id INTEGER")
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS erp_finance_period_locks (
                id INTEGER PRIMARY KEY,
                session_id INTEGER NOT NULL REFERENCES academic_sessions(id) ON DELETE CASCADE,
                period_key TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN','SUBMITTED','APPROVED','RETURNED','LOCKED')),
                is_locked INTEGER NOT NULL DEFAULT 0,
                submitted_by TEXT DEFAULT '',
                submitted_at TEXT DEFAULT '',
                approved_by TEXT DEFAULT '',
                approved_at TEXT DEFAULT '',
                remarks TEXT DEFAULT '',
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(session_id, period_key)
            );
        """)
        conn.execute(
            "INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)",
            ("022_finance_budget_uc_lock",),
        )
    conn.commit()


# --------------------------------------------------------------------------- Module I: Finance & Accounts
def list_finance_overview(
    conn: sqlite3.Connection,
    *,
    session_id=None,
    ledger_book=None,
    fund_id=None,
    date_from=None,
    date_to=None,
) -> dict:
    ensure_admin_ops_schema(conn)
    df, dt = _validate_date_range(date_from, date_to)
    sid = _active_session_id(conn, session_id)
    funds = []
    total_open = total_rec = total_pay = 0.0
    for row in conn.execute(
        "SELECT * FROM erp_finance_funds WHERE session_id=? ORDER BY fund_name",
        (sid,),
    ).fetchall():
        f = dict(row)
        agg = conn.execute(
            """SELECT
                 COALESCE(SUM(CASE WHEN status='POSTED' AND txn_type IN ('RECEIPT','GRANT_IN','TRANSFER_IN') THEN amount ELSE 0 END), 0) AS receipts,
                 COALESCE(SUM(CASE WHEN status='POSTED' AND txn_type IN ('PAYMENT','TRANSFER_OUT') THEN amount ELSE 0 END), 0) AS payments
               FROM erp_finance_transactions WHERE fund_id=?""",
            (f["id"],),
        ).fetchone()
        rec = round(float(agg["receipts"] or 0), 2)
        pay = round(float(agg["payments"] or 0), 2)
        opening = round(float(f["opening_balance"] or 0), 2)
        budget = round(float(f["allocated_budget"] or 0), 2)
        bal = round(opening + rec - pay, 2)
        f["receipts"] = rec
        f["payments"] = pay
        f["closing_balance"] = bal
        f["utilization_pct"] = round((pay / budget) * 100.0, 1) if budget > 0 else 0.0
        f["budget_remaining"] = round(budget - pay, 2)
        funds.append(f)
        total_open += opening
        total_rec += rec
        total_pay += pay

    books = {}
    for bk in ("CASH", "BANK", "GRANT"):
        row = conn.execute(
            """SELECT
                 COALESCE(SUM(CASE WHEN status='POSTED' AND txn_type IN ('RECEIPT','GRANT_IN','TRANSFER_IN') THEN amount ELSE 0 END), 0) AS rec,
                 COALESCE(SUM(CASE WHEN status='POSTED' AND txn_type IN ('PAYMENT','TRANSFER_OUT') THEN amount ELSE 0 END), 0) AS pay
               FROM erp_finance_transactions WHERE session_id=? AND ledger_book=?""",
            (sid, bk),
        ).fetchone()
        books[bk] = round(float(row["rec"] or 0) - float(row["pay"] or 0), 2)

    where = ["t.session_id = ?"]
    args = [sid]
    if ledger_book:
        where.append("t.ledger_book = ?")
        args.append(str(ledger_book).upper())
    if fund_id:
        where.append("t.fund_id = ?")
        args.append(int(fund_id))
    if df:
        where.append("t.txn_date >= ?")
        args.append(df)
    if dt:
        where.append("t.txn_date <= ?")
        args.append(dt)
    txns = [
        dict(r)
        for r in conn.execute(
            f"""SELECT t.*, f.fund_name, f.fund_code, d.original_name AS bill_doc_name
                FROM erp_finance_transactions t
                JOIN erp_finance_funds f ON f.id = t.fund_id
                LEFT JOIN erp_documents d ON d.id = t.bill_doc_id AND d.is_deleted = 0
                WHERE {' AND '.join(where)}
                ORDER BY t.txn_date DESC, t.id DESC
                LIMIT 200""",
            tuple(args),
        ).fetchall()
    ]
    locks = list_finance_period_locks(conn, session_id=sid)
    return {
        "session_id": sid,
        "filters": {"date_from": df, "date_to": dt},
        "summary": {
            "funds_count": len(funds),
            "total_opening": round(total_open, 2),
            "total_receipts": round(total_rec, 2),
            "total_payments": round(total_pay, 2),
            "total_balance": round(total_open + total_rec - total_pay, 2),
            "cash_net": books["CASH"],
            "bank_net": books["BANK"],
            "grant_net": books["GRANT"],
        },
        "funds": funds,
        "transactions": txns,
        "period_locks": locks,
    }


def create_fund(conn: sqlite3.Connection, data: dict, user: dict, *, ip: str = "") -> dict:
    ensure_admin_ops_schema(conn)
    sid = _active_session_id(conn, data.get("session_id"))
    fund_name = str(data.get("fund_name") or "").strip()
    if not fund_name:
        raise ValueError("fund_name is required.")
    fund_code = str(data.get("fund_code") or "").strip().upper()
    if not fund_code:
        slug = re.sub(r"[^A-Z0-9]+", "", fund_name.upper())[:6] or "FUND"
        seq = conn.execute("SELECT COUNT(*) FROM erp_finance_funds WHERE session_id=?", (sid,)).fetchone()[0] + 1
        fund_code = f"{slug}-{seq:02d}"
    source_type = str(data.get("source_type") or "SCHOOL_FUND").upper()
    opening_balance = float(data.get("opening_balance") or 0)
    allocated_budget = float(data.get("allocated_budget") or 0)
    if opening_balance < 0 or allocated_budget < 0:
        raise ValueError("Opening balance and budget cannot be negative.")
    cur = conn.execute(
        """INSERT INTO erp_finance_funds
           (session_id, fund_name, fund_code, source_type, opening_balance, allocated_budget, remarks, created_by)
           VALUES (?,?,?,?,?,?,?,?)""",
        (
            sid,
            fund_name,
            fund_code,
            source_type,
            round(opening_balance, 2),
            round(allocated_budget, 2),
            str(data.get("remarks") or "").strip(),
            user.get("username", ""),
        ),
    )
    fid = cur.lastrowid
    row = dict(conn.execute("SELECT * FROM erp_finance_funds WHERE id=?", (fid,)).fetchone())
    ef.log_audit(
        conn,
        user=user,
        module_code="finance",
        action="create",
        entity_type="finance_fund",
        entity_id=str(fid),
        summary=f"Created fund {fund_code} ({fund_name}) with opening Rs {opening_balance:.2f}",
        after=row,
        ip=ip,
    )
    conn.commit()
    return row


def record_transaction(conn: sqlite3.Connection, data: dict, user: dict, *, ip: str = "") -> dict:
    ensure_admin_ops_schema(conn)
    sid = _active_session_id(conn, data.get("session_id"))
    fund_id = int(data.get("fund_id") or 0)
    fund = conn.execute("SELECT * FROM erp_finance_funds WHERE id=? AND session_id=?", (fund_id, sid)).fetchone()
    if not fund:
        raise ValueError("Selected fund does not exist in this session.")
    txn_type = str(data.get("txn_type") or "RECEIPT").upper()
    if txn_type not in ("RECEIPT", "PAYMENT", "GRANT_IN", "TRANSFER_IN", "TRANSFER_OUT"):
        raise ValueError("Invalid transaction type.")
    ledger_book = str(data.get("ledger_book") or ("GRANT" if txn_type == "GRANT_IN" else "BANK")).upper()
    if ledger_book not in ("CASH", "BANK", "GRANT"):
        raise ValueError("ledger_book must be CASH, BANK, or GRANT.")
    amount = float(data.get("amount") or 0)
    if amount <= 0:
        raise ValueError("Transaction amount must be greater than zero.")
    txn_date = str(data.get("txn_date") or _today()).strip()
    if len(txn_date) < 7 or not PM_MONTH_RE.match(txn_date[:7]):
        raise ValueError("txn_date must be a valid YYYY-MM-DD date.")
    _assert_finance_period_open(conn, sid, txn_date[:7])
    voucher_no = str(data.get("voucher_no") or "").strip().upper()
    if not voucher_no:
        seq = conn.execute("SELECT COUNT(*) FROM erp_finance_transactions WHERE session_id=?", (sid,)).fetchone()[0] + 1
        prefix = "REC" if txn_type in ("RECEIPT", "GRANT_IN", "TRANSFER_IN") else "PAY"
        voucher_no = f"{prefix}-{txn_date[:4]}-{seq:04d}"
    payment_mode = str(data.get("payment_mode") or ("CASH" if ledger_book == "CASH" else "BANK_TRANSFER")).upper()
    cur = conn.execute(
        """INSERT INTO erp_finance_transactions
           (session_id, fund_id, voucher_no, txn_date, txn_type, ledger_book, category, party_name,
            amount, payment_mode, reference_no, narration, status, created_by)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,'POSTED',?)""",
        (
            sid,
            fund_id,
            voucher_no,
            txn_date,
            txn_type,
            ledger_book,
            str(data.get("category") or "General").strip(),
            str(data.get("party_name") or "").strip(),
            round(amount, 2),
            payment_mode,
            str(data.get("reference_no") or "").strip(),
            str(data.get("narration") or "").strip(),
            user.get("username", ""),
        ),
    )
    tid = cur.lastrowid
    row = dict(conn.execute("SELECT * FROM erp_finance_transactions WHERE id=?", (tid,)).fetchone())
    ef.log_audit(
        conn,
        user=user,
        module_code="finance",
        action="create",
        entity_type="finance_transaction",
        entity_id=str(tid),
        summary=f"{txn_type} voucher {voucher_no} for Rs {amount:.2f} in {fund['fund_code']}",
        after=row,
        ip=ip,
    )
    conn.commit()
    return row


def reverse_transaction(conn: sqlite3.Connection, txn_id: int, reason: str, user: dict, *, ip: str = "") -> dict:
    """Never delete finance entries; mark POSTED entry REVERSED and record an audited counter-voucher."""
    ensure_admin_ops_schema(conn)
    clean_reason = str(reason or "").strip()
    if not clean_reason:
        raise ValueError("A written reason is required to reverse a financial voucher.")
    orig = conn.execute("SELECT * FROM erp_finance_transactions WHERE id=?", (int(txn_id),)).fetchone()
    if not orig:
        raise ValueError("Financial voucher not found.")
    if orig["status"] == "REVERSED" or orig["txn_type"] == "REVERSAL":
        raise ValueError("This voucher has already been reversed.")
    _assert_finance_period_open(conn, int(orig["session_id"]), str(orig["txn_date"])[:7])

    orig_dict = dict(orig)
    conn.execute(
        "UPDATE erp_finance_transactions SET status='REVERSED', reversal_reason=? WHERE id=?",
        (clean_reason, orig["id"]),
    )
    seq = conn.execute(
        "SELECT COUNT(*) FROM erp_finance_transactions WHERE session_id=?",
        (orig["session_id"],),
    ).fetchone()[0] + 1
    rev_voucher = f"REV-{_today()[:4]}-{seq:04d}"
    cur = conn.execute(
        """INSERT INTO erp_finance_transactions
           (session_id, fund_id, voucher_no, txn_date, txn_type, ledger_book, category, party_name,
            amount, payment_mode, reference_no, narration, status, reversed_txn_id, reversal_reason, created_by)
           VALUES (?,?,?,?,'REVERSAL',?,?,?,?,?,?,?,'POSTED',?,?,?)""",
        (
            orig["session_id"],
            orig["fund_id"],
            rev_voucher,
            _today(),
            orig["ledger_book"],
            f"Reversal ({orig['category']})",
            orig["party_name"],
            orig["amount"],
            orig["payment_mode"],
            orig["voucher_no"],
            f"Reversal of {orig['voucher_no']}: {clean_reason}",
            orig["id"],
            clean_reason,
            user.get("username", ""),
        ),
    )
    rev_id = cur.lastrowid
    rev_row = dict(conn.execute("SELECT * FROM erp_finance_transactions WHERE id=?", (rev_id,)).fetchone())
    ef.log_audit(
        conn,
        user=user,
        module_code="finance",
        action="edit",
        entity_type="finance_reversal",
        entity_id=str(orig["id"]),
        summary=f"Reversed voucher {orig['voucher_no']} (Rs {orig['amount']:.2f}) via {rev_voucher}",
        before=orig_dict,
        after=rev_row,
        reason=clean_reason,
        ip=ip,
    )
    conn.commit()
    return {"reversed_voucher": orig["voucher_no"], "reversal_voucher": rev_row}


def export_finance_xlsx(conn: sqlite3.Connection, *, session_id=None) -> tuple[bytes, str]:
    ov = list_finance_overview(conn, session_id=session_id)
    wb = Workbook()
    st_h = wb.style(bold=True, color="FFFFFF", fill="1E3A8A", border=True, h="center")
    st_c = wb.style(border=True)

    ws1 = wb.add_sheet("Fund Summary")
    h1 = ["Code", "Fund Name", "Source Type", "Opening Balance", "Receipts", "Payments", "Closing Balance", "Allocated Budget"]
    for ci, h in enumerate(h1, start=1):
        ws1.set(1, ci, h, st_h)
        ws1.widths[ci] = 18
    for ri, f in enumerate(ov["funds"], start=2):
        for ci, v in enumerate(
            [f["fund_code"], f["fund_name"], f["source_type"], f["opening_balance"], f["receipts"], f["payments"], f["closing_balance"], f["allocated_budget"]],
            start=1,
        ):
            ws1.set(ri, ci, v, st_c)

    ws2 = wb.add_sheet("Cash Bank & Grant Register")
    h2 = ["Voucher No", "Date", "Fund", "Book", "Type", "Category", "Party", "Amount", "Mode", "Status", "Narration / Reason"]
    for ci, h in enumerate(h2, start=1):
        ws2.set(1, ci, h, st_h)
        ws2.widths[ci] = 17
    for ri, t in enumerate(ov["transactions"], start=2):
        note = t["reversal_reason"] if t["reversal_reason"] else t["narration"]
        for ci, v in enumerate(
            [t["voucher_no"], t["txn_date"], t["fund_name"], t["ledger_book"], t["txn_type"], t["category"], t["party_name"], t["amount"], t["payment_mode"], t["status"], note],
            start=1,
        ):
            ws2.set(ri, ci, v, st_c)
    return wb.to_bytes(), f"Finance_Registers_Session_{ov['session_id']}.xlsx"


def _assert_finance_period_open(conn: sqlite3.Connection, session_id: int, period_key: str) -> None:
    lock = conn.execute(
        "SELECT status, is_locked FROM erp_finance_period_locks WHERE session_id=? AND period_key=?",
        (int(session_id), str(period_key)),
    ).fetchone()
    if lock and (lock["is_locked"] or lock["status"] in ("APPROVED", "LOCKED")):
        raise ValueError(
            f"Financial period {period_key} is locked ({lock['status']}). Principal unlock is required before posting or reversing vouchers."
        )


def list_finance_period_locks(conn: sqlite3.Connection, *, session_id=None) -> list:
    ensure_admin_ops_schema(conn)
    sid = _active_session_id(conn, session_id)
    return [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM erp_finance_period_locks WHERE session_id=? ORDER BY period_key DESC",
            (sid,),
        ).fetchall()
    ]


def update_fund_budget(conn: sqlite3.Connection, fund_id: int, data: dict, user: dict, *, ip: str = "") -> dict:
    ensure_admin_ops_schema(conn)
    row = conn.execute("SELECT * FROM erp_finance_funds WHERE id=?", (int(fund_id),)).fetchone()
    if not row:
        raise LookupError("Fund not found.")
    before = dict(row)
    try:
        budget = float(data.get("allocated_budget") if data.get("allocated_budget") is not None else before["allocated_budget"])
    except (TypeError, ValueError):
        raise ValueError("allocated_budget must be a valid number.")
    if budget < 0:
        raise ValueError("Allocated budget cannot be negative.")
    remarks = str(data.get("remarks") if data.get("remarks") is not None else before.get("remarks") or "").strip()
    conn.execute(
        "UPDATE erp_finance_funds SET allocated_budget=?, remarks=? WHERE id=?",
        (round(budget, 2), remarks, int(fund_id)),
    )
    after = dict(conn.execute("SELECT * FROM erp_finance_funds WHERE id=?", (int(fund_id),)).fetchone())
    ef.log_audit(
        conn,
        user=user,
        module_code="finance",
        action="edit",
        entity_type="finance_fund",
        entity_id=str(fund_id),
        summary=f"Updated allocated budget for {before['fund_code']} from Rs {float(before['allocated_budget']):.2f} to Rs {budget:.2f}",
        before=before,
        after=after,
        ip=ip,
    )
    conn.commit()
    return after


def attach_voucher_bill(
    conn: sqlite3.Connection,
    txn_id: int,
    filename: str,
    raw: bytes,
    mime_type: str,
    user: dict,
    *,
    ip: str = "",
) -> dict:
    import hashlib
    import os
    import uuid
    from . import upload_security as us

    ensure_admin_ops_schema(conn)
    txn = conn.execute("SELECT * FROM erp_finance_transactions WHERE id=?", (int(txn_id),)).fetchone()
    if not txn:
        raise LookupError("Financial voucher not found.")
    orig_name, ext, mime = us.validate_file_signature(
        filename, raw, allowed_exts={".pdf", ".png", ".jpg", ".jpeg", ".xlsx", ".docx"}
    )
    sha = hashlib.sha256(raw).hexdigest()
    vroot = os.path.join(ef.vault_dir(), "finance", str(txn_id))
    os.makedirs(vroot, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}{ext}"
    full_path = os.path.join(vroot, stored_name)
    with open(full_path, "wb") as f:
        f.write(raw)
    rel_path = os.path.relpath(full_path, ef.vault_dir())
    cur = conn.execute(
        """INSERT INTO erp_documents
           (module_code, entity_type, entity_id, original_name,
            stored_rel_path, mime_type, size_bytes, sha256, uploaded_by)
           VALUES ('finance','VOUCHER_BILL',?,?,?,?,?,?,?)""",
        (str(txn_id), orig_name, rel_path, mime, len(raw), sha, user.get("id") if user else None),
    )
    doc_id = cur.lastrowid
    conn.execute("UPDATE erp_finance_transactions SET bill_doc_id=? WHERE id=?", (doc_id, int(txn_id)))
    ef.log_audit(
        conn,
        user=user,
        module_code="finance",
        action="DOCUMENT_UPLOAD",
        entity_type="finance_transaction",
        entity_id=str(txn_id),
        summary=f"Attached bill '{orig_name}' to voucher {txn['voucher_no']}",
        ip=ip,
    )
    conn.commit()
    return {"doc_id": doc_id, "original_name": orig_name, "size_bytes": len(raw), "voucher_no": txn["voucher_no"]}


def read_finance_bill(conn: sqlite3.Connection, doc_id: int, user: dict, *, ip: str = "") -> tuple[bytes, str, str]:
    from . import students as stu
    return stu.read_vault_document(conn, int(doc_id), expected_module="finance", actor_user=user, ip=ip)


def approve_finance_voucher(conn: sqlite3.Connection, txn_id: int, data: dict, user: dict, *, ip: str = "") -> dict:
    ensure_admin_ops_schema(conn)
    role = (user or {}).get("role", "").lower()
    if role not in ("super_admin", "principal"):
        raise PermissionError("Only Principal or Super Admin can approve or return financial vouchers.")
    txn = conn.execute("SELECT * FROM erp_finance_transactions WHERE id=?", (int(txn_id),)).fetchone()
    if not txn:
        raise LookupError("Financial voucher not found.")
    before = dict(txn)
    if before["status"] == "REVERSED":
        raise ValueError("Cannot approve or return a reversed voucher.")
    decision = str((data or {}).get("decision") or "APPROVED").strip().upper()
    if decision not in ("APPROVED", "RETURNED"):
        raise ValueError("decision must be APPROVED or RETURNED.")
    remarks = str((data or {}).get("remarks") or "").strip()
    if decision == "RETURNED" and len(remarks) < 3:
        raise ValueError("Remarks are mandatory when returning a voucher for clarification.")
    now_iso = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    conn.execute(
        """UPDATE erp_finance_transactions
           SET approval_status=?, approved_by=?, approved_at=?, approval_remarks=?
           WHERE id=?""",
        (decision, user.get("username", ""), now_iso, remarks, int(txn_id)),
    )
    after = dict(conn.execute("SELECT * FROM erp_finance_transactions WHERE id=?", (int(txn_id),)).fetchone())
    ef.log_audit(
        conn,
        user=user,
        module_code="finance",
        action="edit",
        entity_type="finance_voucher_approval",
        entity_id=str(txn_id),
        summary=f"Voucher {before['voucher_no']} marked {decision} by {user.get('username','')}",
        before=before,
        after=after,
        reason=remarks,
        ip=ip,
    )
    conn.commit()
    return after


def transition_finance_period_lock(conn: sqlite3.Connection, data: dict, user: dict, *, ip: str = "") -> dict:
    ensure_admin_ops_schema(conn)
    sid = _active_session_id(conn, (data or {}).get("session_id"))
    period_key = str((data or {}).get("period_key") or "").strip()
    if not PM_MONTH_RE.match(period_key):
        raise ValueError("period_key must be in YYYY-MM format.")
    action = str((data or {}).get("action") or "SUBMIT").strip().upper()
    if action not in ("SUBMIT", "APPROVE", "RETURN", "UNLOCK"):
        raise ValueError("action must be SUBMIT, APPROVE, RETURN, or UNLOCK.")
    role = (user or {}).get("role", "").lower()
    remarks = str((data or {}).get("remarks") or "").strip()
    now_iso = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")

    if action in ("APPROVE", "RETURN", "UNLOCK") and role not in ("super_admin", "principal"):
        raise PermissionError("Only Principal or Super Admin can lock, return, or unlock financial periods.")
    if action in ("RETURN", "UNLOCK") and len(remarks) < 5:
        raise ValueError("Mandatory remarks (minimum 5 characters) are required to return or unlock a period.")

    cur_row = conn.execute(
        "SELECT * FROM erp_finance_period_locks WHERE session_id=? AND period_key=?",
        (sid, period_key),
    ).fetchone()
    if not cur_row:
        conn.execute(
            "INSERT INTO erp_finance_period_locks (session_id, period_key, status, is_locked) VALUES (?,?,'OPEN',0)",
            (sid, period_key),
        )
        cur_row = conn.execute(
            "SELECT * FROM erp_finance_period_locks WHERE session_id=? AND period_key=?",
            (sid, period_key),
        ).fetchone()
    before = dict(cur_row)

    if action == "SUBMIT":
        if before["is_locked"]:
            raise ValueError(f"Period {period_key} is already locked.")
        conn.execute(
            "UPDATE erp_finance_period_locks SET status='SUBMITTED', submitted_by=?, submitted_at=?, remarks=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (user.get("username", ""), now_iso, remarks, before["id"]),
        )
    elif action == "APPROVE":
        conn.execute(
            "UPDATE erp_finance_period_locks SET status='LOCKED', is_locked=1, approved_by=?, approved_at=?, remarks=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (user.get("username", ""), now_iso, remarks, before["id"]),
        )
    elif action == "RETURN":
        conn.execute(
            "UPDATE erp_finance_period_locks SET status='RETURNED', is_locked=0, approved_by=?, approved_at=?, remarks=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (user.get("username", ""), now_iso, remarks, before["id"]),
        )
    elif action == "UNLOCK":
        conn.execute(
            "UPDATE erp_finance_period_locks SET status='OPEN', is_locked=0, approved_by=?, approved_at=?, remarks=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (user.get("username", ""), now_iso, remarks, before["id"]),
        )

    after = dict(conn.execute("SELECT * FROM erp_finance_period_locks WHERE id=?", (before["id"],)).fetchone())
    ef.log_audit(
        conn,
        user=user,
        module_code="finance",
        action="edit",
        entity_type="finance_period_lock",
        entity_id=str(before["id"]),
        summary=f"Financial period {period_key}: {action} -> {after['status']}",
        before=before,
        after=after,
        reason=remarks,
        ip=ip,
    )
    conn.commit()
    return after


def get_finance_uc_summary(conn: sqlite3.Connection, *, session_id=None, date_from=None, date_to=None) -> dict:
    ensure_admin_ops_schema(conn)
    df, dt = _validate_date_range(date_from, date_to)
    sid = _active_session_id(conn, session_id)
    funds = conn.execute("SELECT * FROM erp_finance_funds WHERE session_id=? ORDER BY fund_name", (sid,)).fetchall()
    rows = []
    tot_open = tot_rec = tot_pay = tot_budget = 0.0
    for f in funds:
        fd = dict(f)
        where = ["fund_id=?", "status='POSTED'"]
        args = [fd["id"]]
        if df:
            where.append("txn_date >= ?")
            args.append(df)
        if dt:
            where.append("txn_date <= ?")
            args.append(dt)
        agg = conn.execute(
            f"""SELECT
                  COALESCE(SUM(CASE WHEN txn_type IN ('RECEIPT','GRANT_IN','TRANSFER_IN') THEN amount ELSE 0 END), 0) AS rec,
                  COALESCE(SUM(CASE WHEN txn_type IN ('PAYMENT','TRANSFER_OUT') THEN amount ELSE 0 END), 0) AS pay,
                  COUNT(*) AS vch_total,
                  SUM(CASE WHEN approval_status='APPROVED' THEN 1 ELSE 0 END) AS vch_approved
                FROM erp_finance_transactions WHERE {' AND '.join(where)}""",
            tuple(args),
        ).fetchone()
        opening = round(float(fd["opening_balance"] or 0), 2)
        budget = round(float(fd["allocated_budget"] or 0), 2)
        rec = round(float(agg["rec"] or 0), 2)
        pay = round(float(agg["pay"] or 0), 2)
        closing = round(opening + rec - pay, 2)
        avail = opening + rec
        util_pct = round((pay / budget) * 100.0, 1) if budget > 0 else (round((pay / avail) * 100.0, 1) if avail > 0 else 0.0)
        rows.append(
            {
                "fund_id": fd["id"],
                "fund_code": fd["fund_code"],
                "fund_name": fd["fund_name"],
                "source_type": fd["source_type"],
                "opening_balance": opening,
                "allocated_budget": budget,
                "grants_receipts": rec,
                "expenditure": pay,
                "closing_balance": closing,
                "utilization_pct": util_pct,
                "vouchers_count": int(agg["vch_total"] or 0),
                "approved_vouchers": int(agg["vch_approved"] or 0),
            }
        )
        tot_open += opening
        tot_budget += budget
        tot_rec += rec
        tot_pay += pay
    return {
        "session_id": sid,
        "filters": {"date_from": df, "date_to": dt},
        "is_official": False,
        "banner": "DRAFT FOR REVIEW — Unaudited Utilization Certificate Summary; requires Principal verification before signing.",
        "rows": rows,
        "totals": {
            "opening_balance": round(tot_open, 2),
            "allocated_budget": round(tot_budget, 2),
            "grants_receipts": round(tot_rec, 2),
            "expenditure": round(tot_pay, 2),
            "closing_balance": round(tot_open + tot_rec - tot_pay, 2),
        },
    }


def export_finance_uc_pdf(conn: sqlite3.Connection, *, session_id=None, date_from=None, date_to=None) -> tuple[bytes, str]:
    uc = get_finance_uc_summary(conn, session_id=session_id, date_from=date_from, date_to=date_to)
    lines = [
        (13, True, "FULESHWARI GIRLS' HIGHER SECONDARY SCHOOL, SIVASAGAR"),
        (11, True, "UTILISATION CERTIFICATE (UC) DRAFT SUMMARY"),
        (9, True, uc["banner"]),
        (9, False, f"Session ID: {uc['session_id']} | Range: {uc['filters']['date_from'] or 'All'} to {uc['filters']['date_to'] or 'All'}"),
        (9, False, "-" * 86),
        (9, True, "Code     Fund Head                      Receipts     Expend.      Closing     Util%"),
    ]
    for r in uc["rows"]:
        lines.append(
            (
                9,
                False,
                f"{str(r['fund_code'])[:8]:8} {str(r['fund_name'])[:28]:28} {r['grants_receipts']:10.2f} {r['expenditure']:11.2f} {r['closing_balance']:11.2f} {r['utilization_pct']:6.1f}%",
            )
        )
    tot = uc["totals"]
    lines.extend(
        [
            (9, False, "-" * 86),
            (
                10,
                True,
                f"TOTAL: Open Rs {tot['opening_balance']:.2f} | Rec Rs {tot['grants_receipts']:.2f} | Exp Rs {tot['expenditure']:.2f} | Bal Rs {tot['closing_balance']:.2f}",
            ),
            (8, False, "Generated as DRAFT FOR REVIEW from Fuleswari EduPortal. Requires physical/Principal attestation."),
        ]
    )
    return _build_pdf_bytes(lines), f"Finance_UC_Draft_Session_{uc['session_id']}.pdf"


# --------------------------------------------------------------------------- Module J: PM POSHAN (ERP-009 Complete)
PM_MONTH_RE = re.compile(r"^\d{4}-\d{2}$")
PM_WEEKDAYS = ("MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "ANY")
PM_FUND_HEADS = (
    "GRANT_RECEIVED",
    "OPENING_FUND",
    "COOKING_COST",
    "PURCHASE_EXPENSE",
    "CCH_HONORARIUM",
    "KITCHEN_UTENSIL",
    "MME_EXPENSE",
    "OTHER_EXPENSE",
)


def _classify_class_band(class_name: str, wing: str = "") -> str:
    txt = f" {class_name or ''} ".upper()
    if any(tok in txt for tok in (" VI ", " VII ", " VIII ", " 6 ", " 7 ", " 8 ")):
        return "UPPER_PRIMARY"
    if any(tok in txt for tok in (" IX ", " X ", " XI ", " XII ", " 9 ", " 10 ", " 11 ", " 12 ")):
        return "SECONDARY"
    if "PRIMARY" in (wing or "").upper() or any(tok in txt for tok in (" I ", " II ", " III ", " IV ", " V ", " 1 ", " 2 ", " 3 ", " 4 ", " 5 ")):
        return "PRIMARY"
    return "UPPER_PRIMARY"


def get_pm_stock_balances(conn: sqlite3.Connection) -> list:
    ensure_admin_ops_schema(conn)
    norms = {r["item_name"]: dict(r) for r in conn.execute("SELECT * FROM erp_pm_norms ORDER BY item_name").fetchall()}
    rows = conn.execute(
        """SELECT item_name, MAX(unit) AS unit,
                  COALESCE(SUM(qty_in), 0) AS total_in,
                  COALESCE(SUM(qty_out), 0) AS total_out,
                  COALESCE(SUM(CASE WHEN entry_type='ISSUE' THEN qty_out ELSE 0 END), 0) AS total_issued,
                  COALESCE(SUM(CASE WHEN entry_type='CONSUMPTION' THEN qty_out ELSE 0 END), 0) AS total_consumed,
                  COALESCE(SUM(CASE WHEN entry_type='PURCHASE' THEN total_cost ELSE 0 END), 0) AS purchase_cost
           FROM erp_pm_stock_ledger
           GROUP BY item_name
           ORDER BY item_name"""
    ).fetchall()
    by_name = {r["item_name"]: dict(r) for r in rows}
    all_names = sorted(set(norms.keys()) | set(by_name.keys()))
    out = []
    for name in all_names:
        norm = norms.get(name, {})
        st = by_name.get(name, {})
        qty_in = round(float(st.get("total_in") or 0), 3)
        qty_out = round(float(st.get("total_out") or 0), 3)
        bal = round(qty_in - qty_out, 3)
        reorder = float(norm.get("reorder_level") or 0)
        out.append({
            "item_name": name,
            "unit": st.get("unit") or norm.get("unit") or "kg",
            "total_in": qty_in,
            "total_out": qty_out,
            "total_issued": round(float(st.get("total_issued") or 0), 3),
            "total_consumed": round(float(st.get("total_consumed") or 0), 3),
            "closing_balance": bal,
            "reorder_level": reorder,
            "low_stock": bal <= reorder,
            "purchase_cost": round(float(st.get("purchase_cost") or 0), 2),
        })
    return out


def list_pm_menus(conn: sqlite3.Connection, *, active_only: bool = True) -> list[dict]:
    ensure_admin_ops_schema(conn)
    sql = "SELECT * FROM erp_pm_menus"
    if active_only:
        sql += " WHERE is_active=1"
    sql += " ORDER BY CASE day_of_week WHEN 'MONDAY' THEN 1 WHEN 'TUESDAY' THEN 2 WHEN 'WEDNESDAY' THEN 3 WHEN 'THURSDAY' THEN 4 WHEN 'FRIDAY' THEN 5 WHEN 'SATURDAY' THEN 6 ELSE 7 END, id"
    return [dict(r) for r in conn.execute(sql).fetchall()]


def save_pm_menu(conn: sqlite3.Connection, data: dict, user: dict, *, ip: str = "") -> dict:
    ensure_admin_ops_schema(conn)
    day_of_week = str(data.get("day_of_week") or "ANY").strip().upper()
    if day_of_week not in PM_WEEKDAYS:
        raise ValueError("day_of_week must be MONDAY..SATURDAY or ANY.")
    menu_name = str(data.get("menu_name") or "").strip()
    menu_items = str(data.get("menu_items") or "").strip()
    if not menu_name or not menu_items:
        raise ValueError("menu_name and menu_items are required.")
    grade_band = str(data.get("grade_band") or "UPPER_PRIMARY").strip().upper()
    if grade_band not in ("PRIMARY", "UPPER_PRIMARY", "SECONDARY"):
        raise ValueError("Invalid grade_band.")
    menu_code = str(data.get("menu_code") or f"{day_of_week[:3]}-{re.sub(r'[^A-Z0-9]+', '-', menu_name.upper())[:18]}").strip("-")
    kcal = int(data.get("calories_kcal") or 700)
    prot = float(data.get("protein_g") or 20.0)
    is_active = 1 if data.get("is_active", 1) in (1, True, "1", "true") else 0
    menu_id = data.get("id")
    if menu_id:
        existing = conn.execute("SELECT * FROM erp_pm_menus WHERE id=?", (int(menu_id),)).fetchone()
        if not existing:
            raise LookupError("PM POSHAN menu not found.")
        conn.execute(
            """UPDATE erp_pm_menus
               SET day_of_week=?, menu_code=?, menu_name=?, menu_items=?, grade_band=?, calories_kcal=?, protein_g=?, is_active=?, updated_by=?, updated_at=CURRENT_TIMESTAMP
               WHERE id=?""",
            (day_of_week, menu_code, menu_name, menu_items, grade_band, kcal, prot, is_active, user.get("username", ""), int(menu_id)),
        )
        mid = int(menu_id)
    else:
        existing = conn.execute("SELECT * FROM erp_pm_menus WHERE menu_code=?", (menu_code,)).fetchone()
        if existing:
            conn.execute(
                """UPDATE erp_pm_menus
                   SET day_of_week=?, menu_name=?, menu_items=?, grade_band=?, calories_kcal=?, protein_g=?, is_active=?, updated_by=?, updated_at=CURRENT_TIMESTAMP
                   WHERE id=?""",
                (day_of_week, menu_name, menu_items, grade_band, kcal, prot, is_active, user.get("username", ""), existing["id"]),
            )
            mid = existing["id"]
        else:
            cur = conn.execute(
                """INSERT INTO erp_pm_menus
                   (day_of_week, menu_code, menu_name, menu_items, grade_band, calories_kcal, protein_g, is_active, updated_by)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (day_of_week, menu_code, menu_name, menu_items, grade_band, kcal, prot, is_active, user.get("username", "")),
            )
            mid = cur.lastrowid
    row = dict(conn.execute("SELECT * FROM erp_pm_menus WHERE id=?", (mid,)).fetchone())
    ef.log_audit(
        conn,
        user=user,
        module_code="pm_poshan",
        action="edit" if existing else "create",
        entity_type="pm_menu",
        entity_id=str(mid),
        summary=f"Saved PM POSHAN approved menu {menu_code} ({day_of_week})",
        after=row,
        ip=ip,
    )
    conn.commit()
    return row


def get_pm_eligible_attendance(
    conn: sqlite3.Connection,
    *,
    meal_date: str | None = None,
    grade_band: str = "UPPER_PRIMARY",
    session_id=None,
) -> dict:
    """Compute eligible enrolled and attendance-present counts for PM POSHAN from central student registers."""
    ensure_admin_ops_schema(conn)
    mdate = _parse_iso_date_opt(meal_date, "meal_date") or _today()
    band = str(grade_band or "UPPER_PRIMARY").strip().upper()
    if band not in ("PRIMARY", "UPPER_PRIMARY", "SECONDARY", "ALL"):
        raise ValueError("grade_band must be PRIMARY, UPPER_PRIMARY, SECONDARY, or ALL.")
    sid = _active_session_id(conn, session_id)

    enrol_rows = conn.execute(
        """SELECT e.id AS enrolment_id, e.class_id, c.name AS class_name, c.wing,
                  a.status AS att_status
           FROM erp_student_enrolments e
           JOIN classes c ON c.id = e.class_id
           LEFT JOIN erp_student_attendance a
             ON a.enrolment_id = e.id AND a.att_date = ?
           WHERE e.session_id = ? AND e.enrolment_status = 'ACTIVE'""",
        (mdate, sid),
    ).fetchall()

    by_class: dict[str, dict] = {}
    enrolled_total = 0
    marked_total = 0
    present_total = 0
    for r in enrol_rows:
        cband = _classify_class_band(r["class_name"], r["wing"])
        if band != "ALL" and cband != band:
            continue
        cname = r["class_name"]
        bucket = by_class.setdefault(cname, {"class_name": cname, "grade_band": cband, "enrolled": 0, "marked": 0, "present": 0})
        bucket["enrolled"] += 1
        enrolled_total += 1
        st = (r["att_status"] or "").upper()
        if st:
            bucket["marked"] += 1
            marked_total += 1
        if st in ("PRESENT", "LATE"):
            bucket["present"] += 1
            present_total += 1

    suggested = present_total if marked_total > 0 else enrolled_total
    return {
        "session_id": sid,
        "meal_date": mdate,
        "grade_band": band,
        "enrolled_count": enrolled_total,
        "attendance_marked_count": marked_total,
        "attendance_present_count": present_total,
        "suggested_eligible_present": suggested,
        "classes": sorted(by_class.values(), key=lambda x: x["class_name"]),
    }


def calculate_pm_requirements(
    conn: sqlite3.Connection,
    *,
    meals_served: int,
    grade_band: str = "UPPER_PRIMARY",
    meal_days: int = 1,
) -> dict:
    """Calculate ingredient quantities required for N students x meal_days against live closing balances."""
    ensure_admin_ops_schema(conn)
    count = int(meals_served or 0)
    days = int(meal_days or 1)
    if count < 0 or days < 1:
        raise ValueError("meals_served must be >= 0 and meal_days >= 1.")
    band = str(grade_band or "UPPER_PRIMARY").strip().upper()
    col = {
        "PRIMARY": "primary_per_student_g",
        "UPPER_PRIMARY": "upper_primary_per_student_g",
        "SECONDARY": "secondary_per_student_g",
    }.get(band, "upper_primary_per_student_g")

    norms = [dict(r) for r in conn.execute("SELECT * FROM erp_pm_norms WHERE is_active=1 ORDER BY id").fetchall()]
    bals = {b["item_name"]: b for b in get_pm_stock_balances(conn)}
    items = []
    for n in norms:
        per_stu_g = float(n.get(col) or 0)
        unit = str(n.get("unit") or "kg").lower()
        divisor = 1.0 if unit == "g" else 1000.0
        req_qty = round((per_stu_g * count * days) / divisor, 3) if unit in ("kg", "litre", "g") else round((per_stu_g * count * days) / 100.0, 3)
        b = bals.get(n["item_name"], {})
        cur_stock = round(float(b.get("closing_balance") or 0), 3)
        shortfall = round(max(0.0, req_qty - cur_stock), 3)
        items.append({
            "item_name": n["item_name"],
            "unit": unit,
            "per_student_g": per_stu_g,
            "required_qty": req_qty,
            "current_stock": cur_stock,
            "shortfall_qty": shortfall,
            "reorder_level": round(float(n.get("reorder_level") or 0), 2),
        })
    return {
        "grade_band": band,
        "meals_served": count,
        "meal_days": days,
        "total_student_meals": count * days,
        "items": items,
    }


def get_pm_fund_summary(
    conn: sqlite3.Connection,
    *,
    session_id=None,
    date_from=None,
    date_to=None,
) -> dict:
    """Summarize PM POSHAN grants received, cooking/purchase/CCH expenditures, and linked Finance PM_POSHAN funds."""
    ensure_admin_ops_schema(conn)
    df, dt = _validate_date_range(date_from, date_to)
    sid = _active_session_id(conn, session_id)
    where = ["session_id = ?"]
    args: list = [sid]
    if df:
        where.append("entry_date >= ?")
        args.append(df)
    if dt:
        where.append("entry_date <= ?")
        args.append(dt)

    entries = [
        dict(r)
        for r in conn.execute(
            f"SELECT * FROM erp_pm_fund_ledger WHERE {' AND '.join(where)} ORDER BY entry_date DESC, id DESC LIMIT 120",
            tuple(args),
        ).fetchall()
    ]
    all_totals = conn.execute(
        """SELECT
             COALESCE(SUM(CASE WHEN entry_direction='IN' THEN amount ELSE 0 END), 0) AS total_in,
             COALESCE(SUM(CASE WHEN entry_direction='OUT' THEN amount ELSE 0 END), 0) AS total_out,
             COALESCE(SUM(CASE WHEN fund_head='COOKING_COST' THEN amount ELSE 0 END), 0) AS cooking_cost,
             COALESCE(SUM(CASE WHEN fund_head='CCH_HONORARIUM' THEN amount ELSE 0 END), 0) AS cch_honorarium,
             COALESCE(SUM(CASE WHEN fund_head='PURCHASE_EXPENSE' THEN amount ELSE 0 END), 0) AS purchase_expense
           FROM erp_pm_fund_ledger WHERE session_id=?""",
        (sid,),
    ).fetchone()

    linked_funds = [
        dict(r)
        for r in conn.execute(
            """SELECT f.id, f.fund_code, f.fund_name, f.opening_balance, f.allocated_budget,
                      COALESCE(SUM(CASE WHEN t.status='POSTED' AND t.txn_type IN ('RECEIPT','GRANT_IN','TRANSFER_IN') THEN t.amount ELSE 0 END), 0) AS receipts,
                      COALESCE(SUM(CASE WHEN t.status='POSTED' AND t.txn_type IN ('PAYMENT','TRANSFER_OUT') THEN t.amount ELSE 0 END), 0) AS payments
               FROM erp_finance_funds f
               LEFT JOIN erp_finance_transactions t ON t.fund_id = f.id
               WHERE f.session_id=? AND f.source_type='PM_POSHAN'
               GROUP BY f.id
               ORDER BY f.id""",
            (sid,),
        ).fetchall()
    ]
    for lf in linked_funds:
        lf["closing_balance"] = round(float(lf["opening_balance"]) + float(lf["receipts"]) - float(lf["payments"]), 2)

    fin_pm_in = sum(float(lf["opening_balance"]) + float(lf["receipts"]) for lf in linked_funds)
    fin_pm_out = sum(float(lf["payments"]) for lf in linked_funds)

    pm_in = round(float(all_totals["total_in"] or 0), 2)
    pm_out = round(float(all_totals["total_out"] or 0), 2)
    daily_meal_cost_row = conn.execute(
        "SELECT COALESCE(SUM(veg_cost + other_cost), 0) AS c FROM erp_pm_daily_meals WHERE session_id=?",
        (sid,),
    ).fetchone()
    daily_meal_cost = round(float(daily_meal_cost_row["c"] or 0), 2)

    return {
        "session_id": sid,
        "total_grants_in": pm_in,
        "total_expenditure_out": pm_out,
        "closing_fund_balance": round(pm_in - pm_out, 2),
        "cooking_cost_logged": round(float(all_totals["cooking_cost"] or 0), 2),
        "cch_honorarium_logged": round(float(all_totals["cch_honorarium"] or 0), 2),
        "purchase_expense_logged": round(float(all_totals["purchase_expense"] or 0), 2),
        "daily_meal_veg_other_cost": daily_meal_cost,
        "linked_finance_funds": linked_funds,
        "combined_available_balance": round((pm_in - pm_out) + (fin_pm_in - fin_pm_out), 2),
        "entries": entries,
    }


def record_pm_fund_entry(conn: sqlite3.Connection, data: dict, user: dict, *, ip: str = "") -> dict:
    """Record a PM POSHAN grant receipt or expenditure voucher in erp_pm_fund_ledger."""
    ensure_admin_ops_schema(conn)
    sid = _active_session_id(conn, data.get("session_id"))
    fund_head = str(data.get("fund_head") or "COOKING_COST").strip().upper()
    if fund_head not in PM_FUND_HEADS:
        raise ValueError(f"fund_head must be one of {', '.join(PM_FUND_HEADS)}.")
    direction = str(data.get("entry_direction") or ("IN" if fund_head in ("GRANT_RECEIVED", "OPENING_FUND") else "OUT")).strip().upper()
    if direction not in ("IN", "OUT"):
        raise ValueError("entry_direction must be IN or OUT.")
    amount = float(data.get("amount") or 0)
    if amount <= 0:
        raise ValueError("Amount must be positive.")
    entry_date = _parse_iso_date_opt(data.get("entry_date"), "entry_date") or _today()
    voucher_no = str(data.get("voucher_no") or "").strip()
    if not voucher_no:
        seq = conn.execute("SELECT COUNT(*) FROM erp_pm_fund_ledger WHERE session_id=?", (sid,)).fetchone()[0] + 1
        voucher_no = f"PMF/{entry_date[:4]}/{seq:04d}"
    if conn.execute("SELECT 1 FROM erp_pm_fund_ledger WHERE session_id=? AND voucher_no=?", (sid, voucher_no)).fetchone():
        raise ValueError(f"Voucher number '{voucher_no}' already exists in this session.")

    cur = conn.execute(
        """INSERT INTO erp_pm_fund_ledger
           (session_id, entry_date, voucher_no, entry_direction, fund_head, amount, party_vendor, bill_no, remarks, stock_ledger_id, created_by)
           VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        (
            sid,
            entry_date,
            voucher_no,
            direction,
            fund_head,
            round(amount, 2),
            str(data.get("party_vendor") or "").strip(),
            str(data.get("bill_no") or "").strip(),
            str(data.get("remarks") or "").strip(),
            int(data["stock_ledger_id"]) if data.get("stock_ledger_id") else None,
            user.get("username", ""),
        ),
    )
    fid = cur.lastrowid
    row = dict(conn.execute("SELECT * FROM erp_pm_fund_ledger WHERE id=?", (fid,)).fetchone())
    ef.log_audit(
        conn,
        user=user,
        module_code="pm_poshan",
        action="create",
        entity_type="pm_fund_entry",
        entity_id=str(fid),
        summary=f"PM POSHAN fund {direction} ({fund_head}) Rs {amount:.2f} [{voucher_no}]",
        after=row,
        ip=ip,
    )
    conn.commit()
    return row


def list_pm_purchase_lists(conn: sqlite3.Connection, *, session_id=None) -> list[dict]:
    ensure_admin_ops_schema(conn)
    sid = _active_session_id(conn, session_id)
    lists = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM erp_pm_purchase_lists WHERE session_id=? ORDER BY id DESC LIMIT 40",
            (sid,),
        ).fetchall()
    ]
    for pl in lists:
        pl["items"] = [
            dict(it)
            for it in conn.execute(
                "SELECT * FROM erp_pm_purchase_list_items WHERE list_id=? ORDER BY id",
                (pl["id"],),
            ).fetchall()
        ]
    return lists


def generate_pm_purchase_list(conn: sqlite3.Connection, data: dict, user: dict, *, ip: str = "") -> dict:
    """Create a market purchase list calculated from PM POSHAN norms minus live closing stock."""
    ensure_admin_ops_schema(conn)
    sid = _active_session_id(conn, data.get("session_id"))
    days = int(data.get("meal_days_planned") or 5)
    students = int(data.get("expected_students") or 120)
    if days < 1 or students < 1:
        raise ValueError("meal_days_planned and expected_students must be positive.")
    band = str(data.get("grade_band") or "UPPER_PRIMARY").strip().upper()
    list_date = _parse_iso_date_opt(data.get("list_date"), "list_date") or _today()
    title = str(data.get("title") or f"Market Purchase Plan ({days} days x {students} students)").strip()

    calc = calculate_pm_requirements(conn, meals_served=students, grade_band=band, meal_days=days)
    custom_items = data.get("items")
    cost_overrides = {
        str(c.get("item_name")): (float(c.get("est_unit_cost") or 0), str(c.get("preferred_vendor") or "").strip())
        for c in (custom_items or [])
        if c.get("item_name")
    }

    est_total = 0.0
    prepared_items = []
    for it in calc["items"]:
        u_cost, p_vendor = cost_overrides.get(it["item_name"], (0.0, ""))
        qty_to_buy = it["shortfall_qty"] if data.get("shortfall_only", True) else it["required_qty"]
        if data.get("include_all_items") or qty_to_buy > 0 or it["shortfall_qty"] > 0:
            line_cost = round(qty_to_buy * u_cost, 2)
            est_total += line_cost
            prepared_items.append((it, qty_to_buy, u_cost, line_cost, p_vendor))

    if not prepared_items:
        for it in calc["items"]:
            u_cost, p_vendor = cost_overrides.get(it["item_name"], (0.0, ""))
            line_cost = round(it["required_qty"] * u_cost, 2)
            est_total += line_cost
            prepared_items.append((it, it["required_qty"], u_cost, line_cost, p_vendor))

    cur = conn.execute(
        """INSERT INTO erp_pm_purchase_lists
           (session_id, list_date, title, meal_days_planned, expected_students, grade_band, estimated_cost, status, notes, created_by)
           VALUES (?,?,?,?,?,?,?,'DRAFT',?,?)""",
        (sid, list_date, title, days, students, band, round(est_total, 2), str(data.get("notes") or "").strip(), user.get("username", "")),
    )
    list_id = cur.lastrowid
    for it, _qbuy, u_cost, line_cost, p_vendor in prepared_items:
        conn.execute(
            """INSERT INTO erp_pm_purchase_list_items
               (list_id, item_name, unit, required_qty, current_stock, shortfall_qty, est_unit_cost, est_total_cost, preferred_vendor, status)
               VALUES (?,?,?,?,?,?,?,?,?,'PENDING')""",
            (list_id, it["item_name"], it["unit"], it["required_qty"], it["current_stock"], it["shortfall_qty"], u_cost, line_cost, p_vendor),
        )
    out = list_pm_purchase_lists(conn, session_id=sid)
    created = next(x for x in out if x["id"] == list_id)
    ef.log_audit(
        conn,
        user=user,
        module_code="pm_poshan",
        action="create",
        entity_type="pm_purchase_list",
        entity_id=str(list_id),
        summary=f"Generated market purchase list #{list_id}: {title}",
        after=created,
        ip=ip,
    )
    conn.commit()
    return created


def verify_pm_purchase_list(conn: sqlite3.Connection, list_id: int, user: dict, *, ip: str = "") -> dict:
    ensure_admin_ops_schema(conn)
    lid = int(list_id)
    row = conn.execute("SELECT * FROM erp_pm_purchase_lists WHERE id=?", (lid,)).fetchone()
    if not row:
        raise LookupError("Purchase list not found.")
    conn.execute(
        "UPDATE erp_pm_purchase_lists SET status='VERIFIED', verified_by=?, verified_at=CURRENT_TIMESTAMP WHERE id=?",
        (user.get("username", ""), lid),
    )
    updated = dict(conn.execute("SELECT * FROM erp_pm_purchase_lists WHERE id=?", (lid,)).fetchone())
    updated["items"] = [dict(r) for r in conn.execute("SELECT * FROM erp_pm_purchase_list_items WHERE list_id=? ORDER BY id", (lid,)).fetchall()]
    ef.log_audit(
        conn,
        user=user,
        module_code="pm_poshan",
        action="approve",
        entity_type="pm_purchase_list",
        entity_id=str(lid),
        summary=f"Verified PM POSHAN purchase list #{lid}",
        after=updated,
        ip=ip,
    )
    conn.commit()
    return updated


def receive_pm_purchase_list_item(conn: sqlite3.Connection, item_id: int, data: dict, user: dict, *, ip: str = "") -> dict:
    """Convert a planned market purchase list item into an actual stock receipt entry."""
    ensure_admin_ops_schema(conn)
    iid = int(item_id)
    it = conn.execute("SELECT * FROM erp_pm_purchase_list_items WHERE id=?", (iid,)).fetchone()
    if not it:
        raise LookupError("Purchase list item not found.")
    if it["status"] == "PURCHASED" and it["stock_ledger_id"]:
        raise ValueError("Item is already marked purchased in stock ledger.")
    plist = conn.execute("SELECT * FROM erp_pm_purchase_lists WHERE id=?", (it["list_id"],)).fetchone()
    qty = float(data.get("quantity") or (it["shortfall_qty"] if float(it["shortfall_qty"] or 0) > 0 else it["required_qty"]))
    if qty <= 0:
        raise ValueError("Purchase quantity must be positive.")
    unit_cost = float(data.get("unit_cost") if data.get("unit_cost") not in (None, "") else it["est_unit_cost"] or 0)
    entry = record_pm_purchase(
        conn,
        {
            "session_id": plist["session_id"],
            "item_name": it["item_name"],
            "entry_type": "PURCHASE",
            "entry_date": data.get("entry_date") or _today(),
            "quantity": qty,
            "unit": it["unit"],
            "unit_cost": unit_cost,
            "vendor_name": data.get("vendor_name") or it["preferred_vendor"],
            "vendor_or_ref": data.get("vendor_or_ref") or it["preferred_vendor"] or f"PLIST-{plist['id']}",
            "bill_no": data.get("bill_no") or "",
            "bill_date": data.get("bill_date") or "",
            "remarks": data.get("remarks") or f"Received from Purchase List #{plist['id']}",
        },
        user,
        ip=ip,
    )
    conn.execute(
        "UPDATE erp_pm_purchase_list_items SET status='PURCHASED', stock_ledger_id=? WHERE id=?",
        (entry["id"], iid),
    )
    pending = conn.execute(
        "SELECT COUNT(*) FROM erp_pm_purchase_list_items WHERE list_id=? AND status!='PURCHASED'",
        (plist["id"],),
    ).fetchone()[0]
    if pending == 0:
        conn.execute("UPDATE erp_pm_purchase_lists SET status='PURCHASED' WHERE id=?", (plist["id"],))
    conn.commit()
    return {
        "stock_entry": entry,
        "item": dict(conn.execute("SELECT * FROM erp_pm_purchase_list_items WHERE id=?", (iid,)).fetchone()),
    }


def _attach_ledger_bill_counts(conn: sqlite3.Connection, ledger_rows: list[dict]) -> list[dict]:
    if not ledger_rows:
        return ledger_rows
    ids = [str(r["id"]) for r in ledger_rows]
    ph = ",".join("?" for _ in ids)
    counts = {
        r["entity_id"]: int(r["cnt"])
        for r in conn.execute(
            f"""SELECT entity_id, COUNT(*) AS cnt FROM erp_documents
                WHERE module_code='pm_poshan' AND entity_type='pm_stock_entry' AND is_deleted=0
                  AND entity_id IN ({ph})
                GROUP BY entity_id""",
            tuple(ids),
        ).fetchall()
    }
    for r in ledger_rows:
        r["bill_count"] = counts.get(str(r["id"]), 0)
    return ledger_rows


def list_pm_stock_bills(conn: sqlite3.Connection, ledger_id: int) -> list[dict]:
    ensure_admin_ops_schema(conn)
    lid = int(ledger_id)
    if not conn.execute("SELECT 1 FROM erp_pm_stock_ledger WHERE id=?", (lid,)).fetchone():
        raise LookupError("PM POSHAN stock ledger entry not found.")
    return [
        dict(r)
        for r in conn.execute(
            """SELECT id, entity_id, original_name, mime_type, size_bytes, sha256, uploaded_by, created_at
               FROM erp_documents
               WHERE module_code='pm_poshan' AND entity_type='pm_stock_entry' AND entity_id=? AND is_deleted=0
               ORDER BY id DESC""",
            (str(lid),),
        ).fetchall()
    ]


def upload_pm_stock_bill(
    conn: sqlite3.Connection,
    ledger_id: int,
    *,
    filename: str,
    content_base64: str,
    user: dict,
    ip: str = "",
) -> dict:
    ensure_admin_ops_schema(conn)
    lid = int(ledger_id)
    rec = conn.execute("SELECT id, item_name, entry_type FROM erp_pm_stock_ledger WHERE id=?", (lid,)).fetchone()
    if not rec:
        raise LookupError("PM POSHAN stock ledger entry not found.")
    return _store_vault_attachment(
        conn,
        module_code="pm_poshan",
        entity_type="pm_stock_entry",
        entity_id=str(lid),
        subdir="pm_poshan",
        filename=filename,
        content_base64=content_base64,
        allowed_exts=ALLOWED_PM_BILL_EXTS,
        max_bytes=MAX_PM_BILL_BYTES,
        audit_action="PM_BILL_UPLOAD",
        audit_summary_prefix=f"Uploaded PM POSHAN bill for {rec['item_name']} ({rec['entry_type']})",
        user=user,
        ip=ip,
    )


def download_pm_stock_bill(
    conn: sqlite3.Connection, doc_id: int, user: dict, *, ip: str = ""
) -> tuple[bytes, str, str]:
    ensure_admin_ops_schema(conn)
    return _read_vault_attachment(
        conn,
        doc_id=int(doc_id),
        module_code="pm_poshan",
        label="PM POSHAN supporting bill",
        user=user,
        ip=ip,
    )


def get_pm_monthly_report(conn: sqlite3.Connection, *, month: str | None = None, session_id=None) -> dict:
    """Return monthly aggregation of PM POSHAN meals served, ingredients consumed, and expenditure."""
    ensure_admin_ops_schema(conn)
    sid = _active_session_id(conn, session_id)
    m_str = str(month or "").strip()
    if m_str and not PM_MONTH_RE.match(m_str):
        raise ValueError("month must be in YYYY-MM format.")

    rows = [
        dict(r)
        for r in conn.execute(
            """SELECT substr(meal_date, 1, 7) AS month,
                      COUNT(*) AS meal_days,
                      COALESCE(SUM(enrolled_present), 0) AS total_enrolled_present,
                      COALESCE(SUM(meals_served), 0) AS total_meals,
                      COALESCE(SUM(rice_consumed_kg), 0) AS total_rice_kg,
                      COALESCE(SUM(dal_consumed_kg), 0) AS total_dal_kg,
                      COALESCE(SUM(oil_consumed_kg), 0) AS total_oil_kg,
                      COALESCE(SUM(veg_cost + other_cost), 0) AS total_cooking_cost
               FROM erp_pm_daily_meals
               WHERE session_id = ?
               GROUP BY substr(meal_date, 1, 7)
               ORDER BY month DESC""",
            (sid,),
        ).fetchall()
    ]
    purchase_by_month = {
        r["month"]: round(float(r["total_cost"] or 0), 2)
        for r in conn.execute(
            """SELECT substr(entry_date, 1, 7) AS month,
                      COALESCE(SUM(CASE WHEN entry_type='PURCHASE' THEN total_cost ELSE 0 END), 0) AS total_cost
               FROM erp_pm_stock_ledger
               WHERE session_id = ?
               GROUP BY substr(entry_date, 1, 7)""",
            (sid,),
        ).fetchall()
    }
    for r in rows:
        r["total_rice_kg"] = round(float(r["total_rice_kg"] or 0), 3)
        r["total_dal_kg"] = round(float(r["total_dal_kg"] or 0), 3)
        r["total_oil_kg"] = round(float(r["total_oil_kg"] or 0), 3)
        r["total_cooking_cost"] = round(float(r["total_cooking_cost"] or 0), 2)
        r["purchase_expenditure"] = purchase_by_month.get(r["month"], 0.0)
        r["avg_meals_per_day"] = round(float(r["total_meals"] or 0) / max(1, int(r["meal_days"] or 1)), 1)

    selected = m_str or (rows[0]["month"] if rows else _today()[:7])
    selected_row = next((r for r in rows if r["month"] == selected), None) or {
        "month": selected,
        "meal_days": 0,
        "total_enrolled_present": 0,
        "total_meals": 0,
        "total_rice_kg": 0.0,
        "total_dal_kg": 0.0,
        "total_oil_kg": 0.0,
        "total_cooking_cost": 0.0,
        "purchase_expenditure": purchase_by_month.get(selected, 0.0),
        "avg_meals_per_day": 0.0,
    }
    daily_rows = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM erp_pm_daily_meals WHERE session_id=? AND substr(meal_date, 1, 7)=? ORDER BY meal_date ASC",
            (sid, selected),
        ).fetchall()
    ]
    return {
        "session_id": sid,
        "selected_month": selected,
        "selected_summary": selected_row,
        "months": rows,
        "daily_rows": daily_rows,
    }


def get_pm_dashboard(conn: sqlite3.Connection, *, session_id=None, date_from=None, date_to=None, month=None) -> dict:
    ensure_admin_ops_schema(conn)
    df, dt = _validate_date_range(date_from, date_to)
    m_str = str(month or "").strip() or None
    if m_str and not PM_MONTH_RE.match(m_str):
        raise ValueError("month must be in YYYY-MM format.")
    sid = _active_session_id(conn, session_id)
    norms = [dict(r) for r in conn.execute("SELECT * FROM erp_pm_norms ORDER BY id").fetchall()]
    balances = get_pm_stock_balances(conn)
    menus = list_pm_menus(conn)

    m_where = ["session_id = ?"]
    m_args: list = [sid]
    l_where = ["session_id = ?"]
    l_args: list = [sid]
    if m_str:
        m_where.append("substr(meal_date, 1, 7) = ?")
        m_args.append(m_str)
        l_where.append("substr(entry_date, 1, 7) = ?")
        l_args.append(m_str)
    if df:
        m_where.append("meal_date >= ?")
        m_args.append(df)
        l_where.append("entry_date >= ?")
        l_args.append(df)
    if dt:
        m_where.append("meal_date <= ?")
        m_args.append(dt)
        l_where.append("entry_date <= ?")
        l_args.append(dt)

    meals = [
        dict(r)
        for r in conn.execute(
            f"SELECT * FROM erp_pm_daily_meals WHERE {' AND '.join(m_where)} ORDER BY meal_date DESC LIMIT 120",
            tuple(m_args),
        ).fetchall()
    ]
    ledger = _attach_ledger_bill_counts(
        conn,
        [
            dict(r)
            for r in conn.execute(
                f"SELECT * FROM erp_pm_stock_ledger WHERE {' AND '.join(l_where)} ORDER BY entry_date DESC, id DESC LIMIT 150",
                tuple(l_args),
            ).fetchall()
        ],
    )
    agg = conn.execute(
        f"""SELECT COUNT(*) AS meal_days,
                   COALESCE(SUM(meals_served), 0) AS total_meals,
                   COALESCE(SUM(rice_consumed_kg), 0) AS total_rice_kg,
                   COALESCE(SUM(dal_consumed_kg), 0) AS total_dal_kg,
                   COALESCE(SUM(oil_consumed_kg), 0) AS total_oil_kg,
                   COALESCE(SUM(veg_cost + other_cost), 0) AS total_daily_cost
            FROM erp_pm_daily_meals WHERE {' AND '.join(m_where)}""",
        tuple(m_args),
    ).fetchone()
    fund_summary = get_pm_fund_summary(conn, session_id=sid, date_from=df, date_to=dt)
    monthly_report = get_pm_monthly_report(conn, month=m_str, session_id=sid)
    purchase_lists = list_pm_purchase_lists(conn, session_id=sid)

    return {
        "session_id": sid,
        "filters": {"date_from": df, "date_to": dt, "month": m_str},
        "summary": {
            "meal_days": int(agg["meal_days"] or 0),
            "total_meals": int(agg["total_meals"] or 0),
            "total_rice_kg": round(float(agg["total_rice_kg"] or 0), 3),
            "total_dal_kg": round(float(agg["total_dal_kg"] or 0), 3),
            "total_oil_kg": round(float(agg["total_oil_kg"] or 0), 3),
            "total_daily_cost": round(float(agg["total_daily_cost"] or 0), 2),
            "low_stock_items": sum(1 for b in balances if b["low_stock"]),
            "fund_balance": fund_summary["closing_fund_balance"],
            "total_grants_in": fund_summary["total_grants_in"],
            "total_expenditure_out": fund_summary["total_expenditure_out"],
        },
        "norms": norms,
        "menus": menus,
        "balances": balances,
        "meals": meals,
        "ledger": ledger,
        "purchase_lists": purchase_lists,
        "fund_summary": fund_summary,
        "monthly_report": monthly_report,
    }


def save_pm_norm(conn: sqlite3.Connection, data: dict, user: dict, *, ip: str = "") -> dict:
    ensure_admin_ops_schema(conn)
    item_name = str(data.get("item_name") or "").strip()
    if not item_name:
        raise ValueError("item_name is required.")
    unit = str(data.get("unit") or "kg").lower()
    p_g = float(data.get("primary_per_student_g") or 0)
    up_g = float(data.get("upper_primary_per_student_g") or 0)
    sec_g = float(data.get("secondary_per_student_g") or 0)
    reorder = float(data.get("reorder_level") or 10)
    existing = conn.execute("SELECT * FROM erp_pm_norms WHERE item_name=?", (item_name,)).fetchone()
    if existing:
        conn.execute(
            """UPDATE erp_pm_norms
               SET unit=?, primary_per_student_g=?, upper_primary_per_student_g=?, secondary_per_student_g=?,
                   reorder_level=?, updated_by=?, updated_at=CURRENT_TIMESTAMP
               WHERE id=?""",
            (unit, p_g, up_g, sec_g, reorder, user.get("username", ""), existing["id"]),
        )
        nid = existing["id"]
    else:
        cur = conn.execute(
            """INSERT INTO erp_pm_norms
               (item_name, unit, primary_per_student_g, upper_primary_per_student_g, secondary_per_student_g, reorder_level, updated_by)
               VALUES (?,?,?,?,?,?,?)""",
            (item_name, unit, p_g, up_g, sec_g, reorder, user.get("username", "")),
        )
        nid = cur.lastrowid
    row = dict(conn.execute("SELECT * FROM erp_pm_norms WHERE id=?", (nid,)).fetchone())
    ef.log_audit(
        conn,
        user=user,
        module_code="pm_poshan",
        action="edit" if existing else "create",
        entity_type="pm_norm",
        entity_id=str(nid),
        summary=f"Saved PM POSHAN norm for {item_name}",
        after=row,
        ip=ip,
    )
    conn.commit()
    return row


def record_pm_purchase(conn: sqlite3.Connection, data: dict, user: dict, *, ip: str = "") -> dict:
    ensure_admin_ops_schema(conn)
    sid = _active_session_id(conn, data.get("session_id"))
    item_name = str(data.get("item_name") or "").strip()
    if not item_name:
        raise ValueError("item_name is required.")
    entry_type = str(data.get("entry_type") or "PURCHASE").upper()
    if entry_type not in ("OPENING", "PURCHASE", "ADJUSTMENT"):
        raise ValueError("entry_type must be OPENING, PURCHASE, or ADJUSTMENT.")
    qty = float(data.get("quantity") or 0)
    if qty <= 0:
        raise ValueError("Quantity must be positive.")
    norm = conn.execute("SELECT unit FROM erp_pm_norms WHERE item_name=?", (item_name,)).fetchone()
    unit = str(data.get("unit") or (norm["unit"] if norm else "kg")).lower()
    unit_cost = float(data.get("unit_cost") or 0)
    total_cost = float(data.get("total_cost") or round(qty * unit_cost, 2))
    entry_date = _parse_iso_date_opt(data.get("entry_date"), "entry_date") or _today()
    vendor_name = str(data.get("vendor_name") or data.get("vendor_or_ref") or "").strip()
    bill_no = str(data.get("bill_no") or "").strip()
    bill_date = _parse_iso_date_opt(data.get("bill_date"), "bill_date") or ""
    vendor_ref = str(data.get("vendor_or_ref") or (f"{vendor_name} ({bill_no})" if bill_no else vendor_name)).strip()

    cur = conn.execute(
        """INSERT INTO erp_pm_stock_ledger
           (session_id, entry_date, item_name, entry_type, qty_in, qty_out, unit, unit_cost, total_cost, vendor_or_ref, vendor_name, bill_no, bill_date, remarks, entered_by)
           VALUES (?,?,?,?,?,0,?,?,?,?,?,?,?,?,?)""",
        (
            sid,
            entry_date,
            item_name,
            entry_type,
            round(qty, 3),
            unit,
            round(unit_cost, 2),
            round(total_cost, 2),
            vendor_ref,
            vendor_name,
            bill_no,
            bill_date,
            str(data.get("remarks") or "").strip(),
            user.get("username", ""),
        ),
    )
    lid = cur.lastrowid
    row = dict(conn.execute("SELECT * FROM erp_pm_stock_ledger WHERE id=?", (lid,)).fetchone())
    ef.log_audit(
        conn,
        user=user,
        module_code="pm_poshan",
        action="create",
        entity_type="pm_stock_entry",
        entity_id=str(lid),
        summary=f"{entry_type} {qty} {unit} of {item_name}",
        after=row,
        ip=ip,
    )
    conn.commit()
    return row


def record_pm_stock_issue(conn: sqlite3.Connection, data: dict, user: dict, *, ip: str = "") -> dict:
    """Record a manual kitchen/store stock issue entry (entry_type='ISSUE', deducting qty_out)."""
    ensure_admin_ops_schema(conn)
    sid = _active_session_id(conn, data.get("session_id"))
    item_name = str(data.get("item_name") or "").strip()
    if not item_name:
        raise ValueError("item_name is required.")
    qty = float(data.get("quantity") or 0)
    if qty <= 0:
        raise ValueError("Quantity must be positive.")
    norm = conn.execute("SELECT unit FROM erp_pm_norms WHERE item_name=?", (item_name,)).fetchone()
    unit = str(data.get("unit") or (norm["unit"] if norm else "kg")).lower()
    entry_date = _parse_iso_date_opt(data.get("entry_date"), "entry_date") or _today()
    issued_to = str(data.get("issued_to") or data.get("vendor_or_ref") or "Kitchen Indent").strip()
    cur = conn.execute(
        """INSERT INTO erp_pm_stock_ledger
           (session_id, entry_date, item_name, entry_type, qty_in, qty_out, unit, unit_cost, total_cost, vendor_or_ref, vendor_name, remarks, entered_by)
           VALUES (?,?,?,'ISSUE',0,?,?,0,0,?,?,?,?)""",
        (
            sid,
            entry_date,
            item_name,
            round(qty, 3),
            unit,
            issued_to,
            issued_to,
            str(data.get("remarks") or "").strip(),
            user.get("username", ""),
        ),
    )
    lid = cur.lastrowid
    row = dict(conn.execute("SELECT * FROM erp_pm_stock_ledger WHERE id=?", (lid,)).fetchone())
    ef.log_audit(
        conn,
        user=user,
        module_code="pm_poshan",
        action="create",
        entity_type="pm_stock_entry",
        entity_id=str(lid),
        summary=f"ISSUE {qty} {unit} of {item_name} -> {issued_to}",
        after=row,
        ip=ip,
    )
    conn.commit()
    return row


def _norm_kg(conn: sqlite3.Connection, item_name: str, meals_served: int, grade_band: str = "UPPER_PRIMARY") -> float:
    row = conn.execute("SELECT * FROM erp_pm_norms WHERE item_name=?", (item_name,)).fetchone()
    if not row:
        return 0.0
    col = {
        "PRIMARY": "primary_per_student_g",
        "UPPER_PRIMARY": "upper_primary_per_student_g",
        "SECONDARY": "secondary_per_student_g",
    }.get(grade_band.upper(), "upper_primary_per_student_g")
    grams = float(row[col] or 0)
    unit = str(row["unit"] or "kg").lower()
    divisor = 1000.0 if unit in ("kg", "litre") else 100.0 if unit == "unit" else 1.0
    return round((grams * meals_served) / divisor, 3)


def record_pm_daily_meal(conn: sqlite3.Connection, data: dict, user: dict, *, ip: str = "") -> dict:
    """ERP-009: Daily meal count entry, approved menu selection, norm-based consumption & stock ledger sync."""
    ensure_admin_ops_schema(conn)
    sid = _active_session_id(conn, data.get("session_id"))
    meal_date = _parse_iso_date_opt(data.get("meal_date"), "meal_date") or _today()
    lk = conn.execute(
        "SELECT is_locked, status FROM erp_pm_monthly_locks WHERE session_id=? AND month_key=?",
        (sid, meal_date[:7]),
    ).fetchone()
    if lk and int(lk["is_locked"] or 0) == 1:
        raise ValueError(f"PM POSHAN records for {meal_date[:7]} are locked ({lk['status']}). Authorised unlock required before editing.")
    meals_served = int(data.get("meals_served") or 0)
    if meals_served < 0:
        raise ValueError("meals_served cannot be negative.")
    enrolled_present = int(data.get("enrolled_present") if data.get("enrolled_present") is not None else meals_served)
    grade_band = str(data.get("grade_band") or "UPPER_PRIMARY").strip().upper()

    menu_id = int(data["menu_id"]) if data.get("menu_id") not in (None, "") else None
    menu_items = str(data.get("menu_items") or "").strip()
    if menu_id and not menu_items:
        mrow = conn.execute("SELECT menu_items, grade_band FROM erp_pm_menus WHERE id=?", (menu_id,)).fetchone()
        if mrow:
            menu_items = mrow["menu_items"]
            if not data.get("grade_band"):
                grade_band = mrow["grade_band"]
    if not menu_items:
        menu_items = "Rice, Dal & Seasonal Vegetables"

    rice_kg = float(data["rice_consumed_kg"]) if data.get("rice_consumed_kg") not in (None, "") else _norm_kg(conn, "Rice", meals_served, grade_band)
    dal_kg = float(data["dal_consumed_kg"]) if data.get("dal_consumed_kg") not in (None, "") else _norm_kg(conn, "Dal / Pulses", meals_served, grade_band)
    oil_kg = float(data["oil_consumed_kg"]) if data.get("oil_consumed_kg") not in (None, "") else _norm_kg(conn, "Edible Oil", meals_served, grade_band)
    veg_kg = float(data["veg_consumed_kg"]) if data.get("veg_consumed_kg") not in (None, "") else _norm_kg(conn, "Vegetables & Condiments", meals_served, grade_band)
    salt_units = float(data["salt_units_consumed"]) if data.get("salt_units_consumed") not in (None, "") else _norm_kg(conn, "Salt & Fuel/Gas", meals_served, grade_band)
    veg_cost = float(data.get("veg_cost") or 0)
    other_cost = float(data.get("other_cost") or 0)
    att_verified = 1 if data.get("attendance_verified") in (1, True, "1", "true") else 0
    elig_att = data.get("eligible_from_attendance")
    elig_val = int(elig_att) if elig_att not in (None, "") else None
    if elig_val is None:
        elig_info = get_pm_eligible_attendance(conn, meal_date=meal_date, grade_band=grade_band, session_id=sid)
        elig_val = elig_info["suggested_eligible_present"]

    existing = conn.execute("SELECT * FROM erp_pm_daily_meals WHERE meal_date=?", (meal_date,)).fetchone()
    if existing:
        meal_id = existing["id"]
        conn.execute(
            """UPDATE erp_pm_daily_meals
               SET session_id=?, classes_served=?, enrolled_present=?, meals_served=?, menu_items=?,
                   cook_cum_helpers_present=?, rice_consumed_kg=?, dal_consumed_kg=?, oil_consumed_kg=?,
                   veg_consumed_kg=?, salt_units_consumed=?, veg_cost=?, other_cost=?, grade_band=?,
                   menu_id=?, attendance_verified=?, eligible_from_attendance=?,
                   remarks=?, entered_by=?, updated_at=CURRENT_TIMESTAMP
               WHERE id=?""",
            (
                sid,
                str(data.get("classes_served") or "Class VI - VIII").strip(),
                enrolled_present,
                meals_served,
                menu_items,
                int(data.get("cook_cum_helpers_present") or 2),
                round(rice_kg, 3),
                round(dal_kg, 3),
                round(oil_kg, 3),
                round(veg_kg, 3),
                round(salt_units, 3),
                round(veg_cost, 2),
                round(other_cost, 2),
                grade_band,
                menu_id,
                att_verified,
                elig_val,
                str(data.get("remarks") or "").strip(),
                user.get("username", ""),
                meal_id,
            ),
        )
        conn.execute("DELETE FROM erp_pm_stock_ledger WHERE meal_id=?", (meal_id,))
    else:
        cur = conn.execute(
            """INSERT INTO erp_pm_daily_meals
               (session_id, meal_date, classes_served, enrolled_present, meals_served, menu_items,
                cook_cum_helpers_present, rice_consumed_kg, dal_consumed_kg, oil_consumed_kg,
                veg_consumed_kg, salt_units_consumed, veg_cost, other_cost, grade_band,
                menu_id, attendance_verified, eligible_from_attendance, remarks, entered_by)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                sid,
                meal_date,
                str(data.get("classes_served") or "Class VI - VIII").strip(),
                enrolled_present,
                meals_served,
                menu_items,
                int(data.get("cook_cum_helpers_present") or 2),
                round(rice_kg, 3),
                round(dal_kg, 3),
                round(oil_kg, 3),
                round(veg_kg, 3),
                round(salt_units, 3),
                round(veg_cost, 2),
                round(other_cost, 2),
                grade_band,
                menu_id,
                att_verified,
                elig_val,
                str(data.get("remarks") or "").strip(),
                user.get("username", ""),
            ),
        )
        meal_id = cur.lastrowid

    deductions = [("Rice", rice_kg, "kg"), ("Dal / Pulses", dal_kg, "kg"), ("Edible Oil", oil_kg, "kg")]
    if data.get("deduct_aux_stock") in (1, True, "1", "true"):
        deductions.extend([("Vegetables & Condiments", veg_kg, "kg"), ("Salt & Fuel/Gas", salt_units, "unit")])
    for item_name, qty_used, unit_lbl in deductions:
        if qty_used > 0:
            conn.execute(
                """INSERT INTO erp_pm_stock_ledger
                   (session_id, entry_date, item_name, entry_type, qty_in, qty_out, unit, vendor_or_ref, meal_id, remarks, entered_by)
                   VALUES (?,?,?,'CONSUMPTION',0,?,?,?,?,?,?)""",
                (sid, meal_date, item_name, round(qty_used, 3), unit_lbl, f"MEAL-{meal_date}", meal_id, f"{meals_served} meals served", user.get("username", "")),
            )

    row = dict(conn.execute("SELECT * FROM erp_pm_daily_meals WHERE id=?", (meal_id,)).fetchone())
    ef.log_audit(
        conn,
        user=user,
        module_code="pm_poshan",
        action="edit" if existing else "create",
        entity_type="pm_daily_meal",
        entity_id=str(meal_id),
        summary=f"PM POSHAN meal {meal_date}: {meals_served} served (Rice {rice_kg} kg, Dal {dal_kg} kg, Oil {oil_kg} kg)",
        after=row,
        ip=ip,
    )
    conn.commit()
    return row


def export_pm_poshan_xlsx(
    conn: sqlite3.Connection,
    *,
    session_id=None,
    date_from=None,
    date_to=None,
    month=None,
) -> tuple[bytes, str]:
    dash = get_pm_dashboard(conn, session_id=session_id, date_from=date_from, date_to=date_to, month=month)
    wb = Workbook()
    st_h = wb.style(bold=True, color="FFFFFF", fill="1E3A8A", border=True, h="center")
    st_c = wb.style(border=True)

    ws1 = wb.add_sheet("Daily Meals")
    for ci, h in enumerate(["Meal Date", "Classes", "Enrolled Present", "Meals Served", "Menu", "Rice (kg)", "Dal (kg)", "Oil (kg)", "Veg/Other Cost"], start=1):
        ws1.set(1, ci, h, st_h)
        ws1.widths[ci] = 16
    for ri, m in enumerate(dash["meals"], start=2):
        for ci, v in enumerate(
            [m["meal_date"], m["classes_served"], m["enrolled_present"], m["meals_served"], m["menu_items"], m["rice_consumed_kg"], m["dal_consumed_kg"], m["oil_consumed_kg"], round(float(m["veg_cost"]) + float(m["other_cost"]), 2)],
            start=1,
        ):
            ws1.set(ri, ci, v, st_c)

    ws2 = wb.add_sheet("Stock Balances")
    for ci, h in enumerate(["Item", "Unit", "Total In", "Total Out", "Closing Balance", "Reorder Level", "Low Stock", "Purchase Cost"], start=1):
        ws2.set(1, ci, h, st_h)
        ws2.widths[ci] = 16
    for ri, b in enumerate(dash["balances"], start=2):
        for ci, v in enumerate(
            [b["item_name"], b["unit"], b["total_in"], b["total_out"], b["closing_balance"], b["reorder_level"], "YES" if b["low_stock"] else "NO", b["purchase_cost"]],
            start=1,
        ):
            ws2.set(ri, ci, v, st_c)

    ws3 = wb.add_sheet("Ingredient Norms")
    for ci, h in enumerate(["Item", "Unit", "Primary (g)", "Upper Primary (g)", "Secondary (g)", "Reorder Level"], start=1):
        ws3.set(1, ci, h, st_h)
        ws3.widths[ci] = 18
    for ri, n in enumerate(dash["norms"], start=2):
        for ci, v in enumerate(
            [n["item_name"], n["unit"], n["primary_per_student_g"], n["upper_primary_per_student_g"], n["secondary_per_student_g"], n["reorder_level"]],
            start=1,
        ):
            ws3.set(ri, ci, v, st_c)

    ws4 = wb.add_sheet("Stock Ledger & Bills")
    for ci, h in enumerate(["Date", "Type", "Item", "Qty In", "Qty Out", "Unit", "Total Cost", "Vendor / Ref", "Bill No", "Bills"], start=1):
        ws4.set(1, ci, h, st_h)
        ws4.widths[ci] = 15
    for ri, lg in enumerate(dash["ledger"], start=2):
        for ci, v in enumerate(
            [lg["entry_date"], lg["entry_type"], lg["item_name"], lg["qty_in"], lg["qty_out"], lg["unit"], lg["total_cost"], lg.get("vendor_name") or lg.get("vendor_or_ref"), lg.get("bill_no") or "", lg.get("bill_count", 0)],
            start=1,
        ):
            ws4.set(ri, ci, v, st_c)

    ws5 = wb.add_sheet("Monthly Summary")
    for ci, h in enumerate(["Month", "Meal Days", "Meals Served", "Avg Meals/Day", "Rice (kg)", "Dal (kg)", "Oil (kg)", "Cooking Cost", "Purchase Exp."], start=1):
        ws5.set(1, ci, h, st_h)
        ws5.widths[ci] = 15
    for ri, mr in enumerate(dash["monthly_report"]["months"], start=2):
        for ci, v in enumerate(
            [mr["month"], mr["meal_days"], mr["total_meals"], mr["avg_meals_per_day"], mr["total_rice_kg"], mr["total_dal_kg"], mr["total_oil_kg"], mr["total_cooking_cost"], mr["purchase_expenditure"]],
            start=1,
        ):
            ws5.set(ri, ci, v, st_c)

    ws6 = wb.add_sheet("Fund & Expenditure")
    for ci, h in enumerate(["Date", "Voucher No", "Direction", "Head", "Amount", "Party / Vendor", "Bill No", "Remarks"], start=1):
        ws6.set(1, ci, h, st_h)
        ws6.widths[ci] = 16
    for ri, fe in enumerate(dash["fund_summary"]["entries"], start=2):
        for ci, v in enumerate(
            [fe["entry_date"], fe["voucher_no"], fe["entry_direction"], fe["fund_head"], fe["amount"], fe["party_vendor"], fe["bill_no"], fe["remarks"]],
            start=1,
        ):
            ws6.set(ri, ci, v, st_c)

    return wb.to_bytes(), f"PM_POSHAN_Register_Session_{dash['session_id']}.xlsx"


def export_pm_poshan_pdf(conn: sqlite3.Connection, *, session_id=None, month: str | None = None) -> tuple[bytes, str]:
    """Generate a statutory PM POSHAN Monthly Return & Stock Register PDF."""
    rep = get_pm_monthly_report(conn, month=month, session_id=session_id)
    dash = get_pm_dashboard(conn, session_id=rep["session_id"], month=rep["selected_month"])
    sch = admin_modules.get_school_profile(conn)
    ms = rep["selected_summary"]
    fs = dash["fund_summary"]
    lines: list[tuple[float, bool, str]] = [
        (13, True, sch.get("school_name", "FULESHWARI GIRLS HS SCHOOL")),
        (9.5, False, f"{sch.get('school_address', 'Sivasagar, Assam')} | PM POSHAN Monthly Return"),
        (10, False, "-" * 84),
        (11, True, f"PM POSHAN Monthly Register | Month: {rep['selected_month']} | Session #{rep['session_id']}"),
        (9.5, False, f"Meal Days: {ms['meal_days']} | Meals Served: {ms['total_meals']} (Avg {ms['avg_meals_per_day']}/day)"),
        (9.5, False, f"Consumed: Rice {ms['total_rice_kg']} kg | Dal {ms['total_dal_kg']} kg | Oil {ms['total_oil_kg']} kg"),
        (9.5, False, f"Cooking/Veg Cost: Rs {ms['total_cooking_cost']:.2f} | Stock Purchases: Rs {ms['purchase_expenditure']:.2f}"),
        (9.5, False, f"Fund In: Rs {fs['total_grants_in']:.2f} | Out: Rs {fs['total_expenditure_out']:.2f} | Closing Bal: Rs {fs['closing_fund_balance']:.2f}"),
        (10, False, "-" * 84),
        (10, True, "STOCK BALANCE SUMMARY:"),
    ]
    for b in dash["balances"]:
        st = "LOW" if b["low_stock"] else "OK"
        lines.append((9, False, f"  {b['item_name'][:24]:24s} In:{b['total_in']:7.2f} Out:{b['total_out']:7.2f} Bal:{b['closing_balance']:7.2f} {b['unit']:5s} [{st}]"))
    lines.append((10, False, "-" * 84))
    lines.append((10, True, "DAILY MEAL LOG (Selected Month):"))
    if rep["daily_rows"]:
        for m in rep["daily_rows"][:14]:
            lines.append((8.5, False, f"  {m['meal_date']} | Served:{int(m['meals_served']):4d}/{int(m['enrolled_present']):4d} | R:{m['rice_consumed_kg']:5.1f} D:{m['dal_consumed_kg']:4.1f} | {str(m['menu_items'])[:26]}"))
    else:
        lines.append((9, False, "  (No daily meals logged for selected month.)"))
    lines.append((10, False, "-" * 84))
    lines.append((9.5, True, "MDM In-Charge Sign: ___________________   Principal Sign: ___________________"))
    pdf_bytes = _build_pdf_bytes(lines, max_lines=46)
    safe_m = re.sub(r"[^0-9-]+", "", rep["selected_month"])
    return pdf_bytes, f"PM_POSHAN_Monthly_Return_{safe_m}.pdf"


# --------------------------------------------------------------------------- Module K: School Office & Assets
ALLOWED_OFFICE_ATTACH_EXTS = {".pdf", ".png", ".jpg", ".jpeg", ".xlsx", ".csv", ".txt", ".docx"}
MAX_OFFICE_ATTACH_BYTES = 5 * 1024 * 1024

OFFICE_RECORD_TEMPLATES = [
    {
        "id": "official_letter_inspector",
        "name": "Official Letter — Inspector of Schools, Sivasagar",
        "record_type": "OFFICIAL_LETTER",
        "language": "EN",
        "subject": "Submission of Monthly Academic & Attendance Report",
        "counterparty": "Inspector of Schools, Sivasagar District Circle",
        "body_text": (
            "Madam / Sir,\nWith reference to the subject cited above, I have the honour to submit the "
            "monthly academic, student attendance, and staff position report of Fuleswari Girls' Higher "
            "Secondary School, Sivasagar for your kind perusal and necessary action."
        ),
        "assamese_text": "",
    },
    {
        "id": "office_order_duty",
        "name": "Office Order — Examination Invigilation / Supervision Duty",
        "record_type": "OFFICE_ORDER",
        "language": "BILINGUAL",
        "subject": "Office Order: Examination Invigilation Duty Roster",
        "counterparty": "Teaching & Office Staff, FGHS",
        "body_text": (
            "In the interest of smooth conduct of the upcoming school examination, all assigned faculty "
            "members are hereby directed to report 30 minutes prior to commencement at the Examination Cell."
        ),
        "assamese_text": "আগন্তুক বিদ্যালয় পৰীক্ষা সুচাৰুৰূপে পৰিচালনাৰ বাবে সকলো দায়িত্বপ্ৰাপ্ত শিক্ষক-শিক্ষয়িত্ৰীক সময়মতে উপস্থিত থাকিবলৈ নিৰ্দেশ দিয়া হ'ল।",
    },
    {
        "id": "notice_holiday",
        "name": "Bilingual Notice — School Holiday / Closure Alert",
        "record_type": "NOTICE",
        "language": "BILINGUAL",
        "subject": "Notice: School Holiday & Academic Resumption Schedule",
        "counterparty": "All Students, Parents & Staff",
        "body_text": (
            "It is hereby notified for information of all students, parents, and staff that Fuleswari Girls' "
            "HS School will remain closed on the notified date. Regular classes will resume on the next working day."
        ),
        "assamese_text": "বিদ্যালয়ৰ সকলো ছাত্ৰী, অভিভাৱক আৰু কৰ্মচাৰীক জনোৱা যায় যে নিৰ্ধাৰিত তাৰিখত বিদ্যালয় বন্ধ থাকিব।",
    },
    {
        "id": "smdc_meeting_minutes",
        "name": "SMDC Meeting Minutes — Academic & Infrastructure Review",
        "record_type": "SMDC_MINUTE",
        "language": "EN",
        "subject": "Proceedings of School Management & Development Committee (SMDC) Meeting",
        "counterparty": "SMDC Members, Fuleswari Girls' HS School",
        "body_text": (
            "Agenda: 1) Confirmation of previous minutes; 2) Review of attendance, Gunotsav readiness & "
            "PM POSHAN utilisation; 3) Approval of library & WASH maintenance expenditure."
        ),
        "assamese_text": "",
    },
    {
        "id": "outward_tc_verification",
        "name": "Outward Letter — Transfer Certificate & Record Verification",
        "record_type": "OUTWARD_MAIL",
        "language": "EN",
        "subject": "Verification of Transfer Certificate & Admission Register Extract",
        "counterparty": "Receiving Institution / Parent",
        "body_text": (
            "This is to certify that the Transfer Certificate details enclosed herewith have been verified "
            "against the permanent Admission Register of Fuleswari Girls' HS School, Sivasagar."
        ),
        "assamese_text": "",
    },
    {
        "id": "inward_dept_circular",
        "name": "Inward Register — Education Department / ASSEB Directive",
        "record_type": "INWARD_MAIL",
        "language": "EN",
        "subject": "Receipt of Departmental / ASSEB Academic Circular",
        "counterparty": "Directorate of Secondary Education / ASSEB",
        "body_text": (
            "Received departmental circular for institutional compliance. Forwarded to Principal and "
            "Academic In-Charge for scheduling and follow-up action."
        ),
        "assamese_text": "",
    },
]


def list_office_templates() -> list[dict]:
    """Return reusable office letter, order, notice, inward/outward, and SMDC templates."""
    return [dict(tpl) for tpl in OFFICE_RECORD_TEMPLATES]


def list_office_records(
    conn: sqlite3.Connection,
    *,
    session_id=None,
    record_type=None,
    search=None,
    date_from=None,
    date_to=None,
) -> list:
    ensure_admin_ops_schema(conn)
    df, dt = _validate_date_range(date_from, date_to)
    sid = _active_session_id(conn, session_id)
    where = ["session_id = ?"]
    args = [sid]
    if record_type:
        where.append("record_type = ?")
        args.append(str(record_type).upper())
    if df:
        where.append("record_date >= ?")
        args.append(df)
    if dt:
        where.append("record_date <= ?")
        args.append(dt)
    if search:
        where.append("(ref_no LIKE ? OR subject LIKE ? OR counterparty LIKE ? OR body_text LIKE ?)")
        pat = f"%{search.strip()}%"
        args.extend([pat, pat, pat, pat])
    rows = [
        dict(r)
        for r in conn.execute(
            f"SELECT * FROM erp_office_records WHERE {' AND '.join(where)} ORDER BY record_date DESC, id DESC LIMIT 200",
            tuple(args),
        ).fetchall()
    ]
    att_counts = {
        str(r["entity_id"]): int(r["cnt"])
        for r in conn.execute(
            """SELECT entity_id, COUNT(*) AS cnt
               FROM erp_documents
               WHERE module_code='office' AND entity_type='office_record' AND is_deleted=0
               GROUP BY entity_id"""
        ).fetchall()
    }
    for row in rows:
        row["attachment_count"] = att_counts.get(str(row["id"]), 0)
    return rows


def create_office_record(conn: sqlite3.Connection, data: dict, user: dict, *, ip: str = "") -> dict:
    ensure_admin_ops_schema(conn)
    sid = _active_session_id(conn, data.get("session_id"))
    record_type = str(data.get("record_type") or "OFFICIAL_LETTER").upper()
    if record_type not in ("OFFICIAL_LETTER", "OFFICE_ORDER", "INWARD_MAIL", "OUTWARD_MAIL", "SMDC_MINUTE", "NOTICE"):
        raise ValueError("Invalid record_type.")
    subject = str(data.get("subject") or "").strip()
    if not subject:
        raise ValueError("subject is required.")
    record_date = str(data.get("record_date") or _today()).strip()
    language = str(data.get("language") or "EN").upper()
    if language not in ("EN", "AS", "BILINGUAL"):
        raise ValueError("language must be EN, AS, or BILINGUAL.")
    ref_no = str(data.get("ref_no") or "").strip().upper()
    if not ref_no:
        code_map = {
            "OFFICIAL_LETTER": "LTR",
            "OFFICE_ORDER": "ORD",
            "INWARD_MAIL": "INW",
            "OUTWARD_MAIL": "OUT",
            "SMDC_MINUTE": "SMDC",
            "NOTICE": "NTC",
        }
        seq = conn.execute("SELECT COUNT(*) FROM erp_office_records").fetchone()[0] + 1
        ref_no = f"FGHS/{code_map[record_type]}/{record_date[:4]}/{seq:03d}"
    cur = conn.execute(
        """INSERT INTO erp_office_records
           (session_id, record_type, ref_no, record_date, language, subject, counterparty, body_text, assamese_text, resolution_status, created_by)
           VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        (
            sid,
            record_type,
            ref_no,
            record_date,
            language,
            subject,
            str(data.get("counterparty") or "").strip(),
            str(data.get("body_text") or "").strip(),
            str(data.get("assamese_text") or "").strip(),
            str(data.get("resolution_status") or "OPEN").upper(),
            user.get("username", ""),
        ),
    )
    rid = cur.lastrowid
    row = dict(conn.execute("SELECT * FROM erp_office_records WHERE id=?", (rid,)).fetchone())
    ef.log_audit(
        conn,
        user=user,
        module_code="office",
        action="create",
        entity_type="office_record",
        entity_id=str(rid),
        summary=f"Created {record_type} {ref_no}: {subject}",
        after=row,
        ip=ip,
    )
    conn.commit()
    return row


def update_office_record_status(conn: sqlite3.Connection, record_id: int, data: dict, user: dict, *, ip: str = "") -> dict:
    ensure_admin_ops_schema(conn)
    row = conn.execute("SELECT * FROM erp_office_records WHERE id=?", (int(record_id),)).fetchone()
    if not row:
        raise ValueError("Office record not found.")
    new_status = str(data.get("resolution_status") or row["resolution_status"]).upper()
    if new_status not in ("OPEN", "ACTION_TAKEN", "FILED", "APPROVED"):
        raise ValueError("Invalid resolution_status.")
    conn.execute(
        "UPDATE erp_office_records SET resolution_status=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
        (new_status, int(record_id)),
    )
    updated = dict(conn.execute("SELECT * FROM erp_office_records WHERE id=?", (int(record_id),)).fetchone())
    ef.log_audit(
        conn,
        user=user,
        module_code="office",
        action="edit",
        entity_type="office_record",
        entity_id=str(record_id),
        summary=f"Updated {updated['ref_no']} status -> {new_status}",
        before=dict(row),
        after=updated,
        ip=ip,
    )
    conn.commit()
    return updated


def export_office_record_pdf(conn: sqlite3.Connection, record_id: int) -> tuple[bytes, str]:
    ensure_admin_ops_schema(conn)
    rec = conn.execute("SELECT * FROM erp_office_records WHERE id=?", (int(record_id),)).fetchone()
    if not rec:
        raise ValueError("Office record not found.")
    rec = dict(rec)
    sch = admin_modules.get_school_profile(conn)
    lines = [
        (14, True, sch.get("school_name", "FULESHWARI GIRLS HS SCHOOL")),
        (9.5, False, f"{sch.get('school_address', 'Sivasagar, Assam')} | Office Administration"),
        (10, False, "-" * 84),
        (11, True, f"{rec['record_type'].replace('_', ' ')} | Ref: {rec['ref_no']} | Date: {rec['record_date']}"),
        (10, False, f"Language: {rec['language']} | Counterparty / Office: {rec['counterparty'] or 'Internal'} | Status: {rec['resolution_status']}"),
        (10.5, True, f"Subject: {rec['subject'][:72]}"),
        (10, False, "-" * 84),
    ]
    body = (rec["body_text"] or "").strip() or "(See attached register / Assamese draft)"
    for para in body.splitlines():
        for i in range(0, max(1, len(para)), 82):
            lines.append((10, False, para[i : i + 82]))
    if rec.get("assamese_text"):
        lines.append((9.5, False, f"[Assamese Text Included: {len(rec['assamese_text'])} chars Unicode UTF-8 stored in EduPortal]"))
    lines.extend([
        (10, False, "-" * 84),
        (9.5, True, f"Issued / Recorded By: {rec['created_by'] or 'Office'} | Principal Signature: ___________________"),
    ])

    safe_ref = re.sub(r"[^A-Za-z0-9_-]+", "_", rec["ref_no"])
    return _build_pdf_bytes(lines, max_lines=38), f"Office_{safe_ref}.pdf"


def export_office_records_xlsx(
    conn: sqlite3.Connection,
    *,
    session_id=None,
    record_type=None,
    search=None,
    date_from=None,
    date_to=None,
) -> tuple[bytes, str]:
    """Export filtered School Office correspondence & SMDC registers as an Excel workbook."""
    rows = list_office_records(
        conn,
        session_id=session_id,
        record_type=record_type,
        search=search,
        date_from=date_from,
        date_to=date_to,
    )
    wb = Workbook()
    st_h = wb.style(bold=True, color="FFFFFF", fill="1E3A8A", border=True, h="center")
    st_c = wb.style(border=True)
    ws = wb.add_sheet("Office Register")
    headers = ["Ref No", "Type", "Date", "Language", "Subject", "Counterparty", "Status", "Attachments", "Created By"]
    for ci, h in enumerate(headers, start=1):
        ws.set(1, ci, h, st_h)
        ws.widths[ci] = 18 if ci not in (5, 6) else 30
    for ri, r in enumerate(rows, start=2):
        vals = [
            r["ref_no"],
            r["record_type"],
            r["record_date"],
            r["language"],
            r["subject"],
            r["counterparty"],
            r["resolution_status"],
            r.get("attachment_count", 0),
            r.get("created_by", ""),
        ]
        for ci, v in enumerate(vals, start=1):
            ws.set(ri, ci, v, st_c)
    return wb.to_bytes(), "Office_Correspondence_Register.xlsx"


def list_office_attachments(conn: sqlite3.Connection, record_id: int) -> list[dict]:
    """List non-deleted vault attachments belonging to an office record."""
    ensure_admin_ops_schema(conn)
    rid = int(record_id)
    if not conn.execute("SELECT 1 FROM erp_office_records WHERE id=?", (rid,)).fetchone():
        raise LookupError("Office record not found.")
    return [
        dict(r)
        for r in conn.execute(
            """SELECT id, entity_id, original_name, mime_type, size_bytes, sha256, uploaded_by, created_at
               FROM erp_documents
               WHERE module_code='office' AND entity_type='office_record' AND entity_id=? AND is_deleted=0
               ORDER BY id DESC""",
            (str(rid),),
        ).fetchall()
    ]


def upload_office_attachment(
    conn: sqlite3.Connection,
    record_id: int,
    *,
    filename: str,
    content_base64: str,
    user: dict,
    ip: str = "",
) -> dict:
    """Validate and save an office correspondence/order attachment in the private SHA-256 vault."""
    ensure_admin_ops_schema(conn)
    rid = int(record_id)
    rec = conn.execute("SELECT id, ref_no FROM erp_office_records WHERE id=?", (rid,)).fetchone()
    if not rec:
        raise LookupError("Office record not found.")
    return _store_vault_attachment(
        conn,
        module_code="office",
        entity_type="office_record",
        entity_id=str(rid),
        subdir="office",
        filename=filename,
        content_base64=content_base64,
        allowed_exts=ALLOWED_OFFICE_ATTACH_EXTS,
        max_bytes=MAX_OFFICE_ATTACH_BYTES,
        audit_action="OFFICE_ATTACHMENT_UPLOAD",
        audit_summary_prefix=f"Uploaded office attachment for {rec['ref_no']}",
        user=user,
        ip=ip,
    )


def download_office_attachment(
    conn: sqlite3.Connection, doc_id: int, user: dict, *, ip: str = ""
) -> tuple[bytes, str, str]:
    """Read an office attachment strictly from the office vault module and log audited access."""
    ensure_admin_ops_schema(conn)
    return _read_vault_attachment(
        conn,
        doc_id=int(doc_id),
        module_code="office",
        label="Office attachment",
        user=user,
        ip=ip,
    )


def list_assets(conn: sqlite3.Connection, *, category=None) -> list:
    ensure_admin_ops_schema(conn)
    if category:
        return [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM erp_school_assets WHERE category=? ORDER BY asset_code",
                (str(category).upper(),),
            ).fetchall()
        ]
    return [dict(r) for r in conn.execute("SELECT * FROM erp_school_assets ORDER BY asset_code").fetchall()]


def save_asset(conn: sqlite3.Connection, data: dict, user: dict, *, ip: str = "") -> dict:
    ensure_admin_ops_schema(conn)
    asset_name = str(data.get("asset_name") or "").strip()
    if not asset_name:
        raise ValueError("asset_name is required.")
    asset_code = str(data.get("asset_code") or "").strip().upper()
    if not asset_code:
        seq = conn.execute("SELECT COUNT(*) FROM erp_school_assets").fetchone()[0] + 1
        asset_code = f"AST-{seq:04d}"
    category = str(data.get("category") or "FURNITURE").upper()
    qty = int(data.get("quantity") if data.get("quantity") is not None else 1)
    if qty < 0:
        raise ValueError("quantity cannot be negative.")
    cond = str(data.get("condition_status") or "GOOD").upper()
    existing = conn.execute("SELECT * FROM erp_school_assets WHERE asset_code=?", (asset_code,)).fetchone()
    if existing:
        conn.execute(
            """UPDATE erp_school_assets
               SET asset_name=?, category=?, location=?, quantity=?, purchase_date=?, purchase_value=?,
                   condition_status=?, maintenance_notes=?, last_inspected_date=?, updated_by=?, updated_at=CURRENT_TIMESTAMP
               WHERE id=?""",
            (
                asset_name,
                category,
                str(data.get("location") or "").strip(),
                qty,
                str(data.get("purchase_date") or "").strip(),
                float(data.get("purchase_value") or 0),
                cond,
                str(data.get("maintenance_notes") or "").strip(),
                str(data.get("last_inspected_date") or _today()).strip(),
                user.get("username", ""),
                existing["id"],
            ),
        )
        aid = existing["id"]
    else:
        cur = conn.execute(
            """INSERT INTO erp_school_assets
               (asset_code, asset_name, category, location, quantity, purchase_date, purchase_value,
                condition_status, maintenance_notes, last_inspected_date, updated_by)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (
                asset_code,
                asset_name,
                category,
                str(data.get("location") or "").strip(),
                qty,
                str(data.get("purchase_date") or _today()).strip(),
                float(data.get("purchase_value") or 0),
                cond,
                str(data.get("maintenance_notes") or "").strip(),
                str(data.get("last_inspected_date") or _today()).strip(),
                user.get("username", ""),
            ),
        )
        aid = cur.lastrowid
    row = dict(conn.execute("SELECT * FROM erp_school_assets WHERE id=?", (aid,)).fetchone())
    ef.log_audit(
        conn,
        user=user,
        module_code="office",
        action="edit" if existing else "create",
        entity_type="school_asset",
        entity_id=str(aid),
        summary=f"Saved asset {asset_code} ({asset_name}) [{cond}]",
        after=row,
        ip=ip,
    )
    conn.commit()
    return row


# --------------------------------------------------------------------------- Module M: Library Management
def list_books(conn: sqlite3.Connection, *, search=None, category=None, language=None) -> list:
    ensure_admin_ops_schema(conn)
    where = ["status='ACTIVE'"]
    args = []
    if category:
        where.append("category = ?")
        args.append(str(category).strip())
    if language:
        where.append("language = ?")
        args.append(str(language).upper())
    if search:
        where.append("(accession_no LIKE ? OR title LIKE ? OR author LIKE ? OR isbn LIKE ?)")
        pat = f"%{search.strip()}%"
        args.extend([pat, pat, pat, pat])
    return [
        dict(r)
        for r in conn.execute(
            f"SELECT * FROM erp_library_books WHERE {' AND '.join(where)} ORDER BY accession_no",
            tuple(args),
        ).fetchall()
    ]


def add_or_update_book(conn: sqlite3.Connection, data: dict, user: dict, *, ip: str = "") -> dict:
    ensure_admin_ops_schema(conn)
    title = str(data.get("title") or "").strip()
    if not title:
        raise ValueError("Book title is required.")
    accession_no = str(data.get("accession_no") or "").strip().upper()
    if not accession_no:
        seq = conn.execute("SELECT COUNT(*) FROM erp_library_books").fetchone()[0] + 1
        accession_no = f"ACC-{seq:05d}"
    copies_total = int(data.get("copies_total") or 1)
    if copies_total < 1:
        raise ValueError("copies_total must be at least 1.")
    language = str(data.get("language") or "EN").upper()
    existing = conn.execute("SELECT * FROM erp_library_books WHERE accession_no=?", (accession_no,)).fetchone()
    if existing:
        issued_out = conn.execute(
            "SELECT COUNT(*) FROM erp_library_issues WHERE book_id=? AND status='ISSUED'",
            (existing["id"],),
        ).fetchone()[0]
        copies_available = max(0, copies_total - issued_out)
        conn.execute(
            """UPDATE erp_library_books
               SET isbn=?, title=?, author=?, publisher=?, category=?, language=?, shelf_location=?,
                   copies_total=?, copies_available=?, price=?
               WHERE id=?""",
            (
                str(data.get("isbn") or "").strip(),
                title,
                str(data.get("author") or "").strip(),
                str(data.get("publisher") or "").strip(),
                str(data.get("category") or "General").strip(),
                language,
                str(data.get("shelf_location") or "").strip(),
                copies_total,
                copies_available,
                float(data.get("price") or 0),
                existing["id"],
            ),
        )
        bid = existing["id"]
    else:
        cur = conn.execute(
            """INSERT INTO erp_library_books
               (accession_no, isbn, title, author, publisher, category, language, shelf_location,
                copies_total, copies_available, price, added_date, created_by)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                accession_no,
                str(data.get("isbn") or "").strip(),
                title,
                str(data.get("author") or "").strip(),
                str(data.get("publisher") or "").strip(),
                str(data.get("category") or "General").strip(),
                language,
                str(data.get("shelf_location") or "").strip(),
                copies_total,
                copies_total,
                float(data.get("price") or 0),
                str(data.get("added_date") or _today()).strip(),
                user.get("username", ""),
            ),
        )
        bid = cur.lastrowid
    row = dict(conn.execute("SELECT * FROM erp_library_books WHERE id=?", (bid,)).fetchone())
    ef.log_audit(
        conn,
        user=user,
        module_code="library",
        action="edit" if existing else "create",
        entity_type="library_book",
        entity_id=str(bid),
        summary=f"Catalogued {accession_no}: {title} ({copies_total} copy/copies)",
        after=row,
        ip=ip,
    )
    conn.commit()
    return row


def list_issues(conn: sqlite3.Connection, *, status=None, search=None) -> list:
    ensure_admin_ops_schema(conn)
    where = ["1=1"]
    args = []
    if status:
        where.append("i.status = ?")
        args.append(str(status).upper())
    if search:
        where.append("(b.accession_no LIKE ? OR b.title LIKE ? OR i.borrower_name LIKE ? OR i.borrower_ref LIKE ?)")
        pat = f"%{search.strip()}%"
        args.extend([pat, pat, pat, pat])
    return [
        dict(r)
        for r in conn.execute(
            f"""SELECT i.*, b.accession_no, b.title AS book_title, b.author AS book_author
                FROM erp_library_issues i
                JOIN erp_library_books b ON b.id = i.book_id
                WHERE {' AND '.join(where)}
                ORDER BY i.id DESC LIMIT 200""",
            tuple(args),
        ).fetchall()
    ]


def issue_book(conn: sqlite3.Connection, data: dict, user: dict, *, ip: str = "") -> dict:
    ensure_admin_ops_schema(conn)
    book_id = int(data.get("book_id") or 0)
    book = conn.execute("SELECT * FROM erp_library_books WHERE id=? AND status='ACTIVE'", (book_id,)).fetchone()
    if not book:
        raise ValueError("Book not found.")
    if int(book["copies_available"]) <= 0:
        raise ValueError("No copies currently available for issue.")

    borrower_type = str(data.get("borrower_type") or "STUDENT").upper()
    if borrower_type not in ("STUDENT", "TEACHER", "STAFF"):
        raise ValueError("borrower_type must be STUDENT, TEACHER, or STAFF.")
    student_id = int(data["student_id"]) if data.get("student_id") else None
    teacher_id = int(data["teacher_id"]) if data.get("teacher_id") else None
    borrower_name = str(data.get("borrower_name") or "").strip()
    borrower_ref = str(data.get("borrower_ref") or "").strip()

    if borrower_type == "STUDENT" and not student_id and borrower_ref:
        st = conn.execute("SELECT id, full_name, student_uid FROM erp_student_profiles WHERE student_uid=?", (borrower_ref,)).fetchone()
        if st:
            student_id = st["id"]
            borrower_name = borrower_name or st["full_name"]
    elif borrower_type == "STUDENT" and student_id and not borrower_name:
        st = conn.execute("SELECT full_name, student_uid FROM erp_student_profiles WHERE id=?", (student_id,)).fetchone()
        if st:
            borrower_name = st["full_name"]
            borrower_ref = borrower_ref or st["student_uid"]
    elif borrower_type == "TEACHER" and teacher_id and not borrower_name:
        tc = conn.execute("SELECT name, code FROM teachers WHERE id=?", (teacher_id,)).fetchone()
        if tc:
            borrower_name = tc["name"]
            borrower_ref = borrower_ref or tc["code"]

    if not borrower_name:
        raise ValueError("borrower_name is required.")
    issue_date = str(data.get("issue_date") or _today()).strip()
    due_date = str(data.get("due_date") or (datetime.date.today() + datetime.timedelta(days=14)).isoformat()).strip()

    conn.execute(
        "UPDATE erp_library_books SET copies_available = copies_available - 1 WHERE id=?",
        (book_id,),
    )
    cur = conn.execute(
        """INSERT INTO erp_library_issues
           (book_id, borrower_type, student_id, teacher_id, borrower_name, borrower_ref,
            issue_date, due_date, status, remarks, issued_by)
           VALUES (?,?,?,?,?,?,?,?,'ISSUED',?,?)""",
        (
            book_id,
            borrower_type,
            student_id,
            teacher_id,
            borrower_name,
            borrower_ref,
            issue_date,
            due_date,
            str(data.get("remarks") or "").strip(),
            user.get("username", ""),
        ),
    )
    iid = cur.lastrowid
    row = dict(conn.execute("SELECT * FROM erp_library_issues WHERE id=?", (iid,)).fetchone())
    ef.log_audit(
        conn,
        user=user,
        module_code="library",
        action="create",
        entity_type="library_issue",
        entity_id=str(iid),
        summary=f"Issued {book['accession_no']} ({book['title']}) to {borrower_name}",
        after=row,
        ip=ip,
    )
    conn.commit()
    return row


def return_book(conn: sqlite3.Connection, issue_id: int, data: dict, user: dict, *, ip: str = "") -> dict:
    ensure_admin_ops_schema(conn)
    iss = conn.execute("SELECT * FROM erp_library_issues WHERE id=?", (int(issue_id),)).fetchone()
    if not iss:
        raise ValueError("Circulation record not found.")
    if iss["status"] != "ISSUED":
        raise ValueError("This circulation record is already closed.")
    ret_status = str(data.get("status") or "RETURNED").upper()
    if ret_status not in ("RETURNED", "LOST", "DAMAGED"):
        raise ValueError("Return status must be RETURNED, LOST, or DAMAGED.")
    return_date = str(data.get("return_date") or _today()).strip()
    fine_amount = float(data.get("fine_amount") or 0)
    remarks = str(data.get("remarks") or iss["remarks"] or "").strip()

    conn.execute(
        """UPDATE erp_library_issues
           SET status=?, return_date=?, fine_amount=?, remarks=?, returned_by=?
           WHERE id=?""",
        (ret_status, return_date, round(fine_amount, 2), remarks, user.get("username", ""), iss["id"]),
    )
    if ret_status == "RETURNED":
        conn.execute(
            "UPDATE erp_library_books SET copies_available = MIN(copies_total, copies_available + 1) WHERE id=?",
            (iss["book_id"],),
        )
    row = dict(conn.execute("SELECT * FROM erp_library_issues WHERE id=?", (iss["id"],)).fetchone())
    ef.log_audit(
        conn,
        user=user,
        module_code="library",
        action="edit",
        entity_type="library_return",
        entity_id=str(iss["id"]),
        summary=f"Marked book issue #{iss['id']} as {ret_status}",
        before=dict(iss),
        after=row,
        ip=ip,
    )
    conn.commit()
    return row


def export_library_xlsx(conn: sqlite3.Connection) -> tuple[bytes, str]:
    books = list_books(conn)
    issues = list_issues(conn)
    wb = Workbook()
    st_h = wb.style(bold=True, color="FFFFFF", fill="1E3A8A", border=True, h="center")
    st_c = wb.style(border=True)

    ws1 = wb.add_sheet("Book Catalogue")
    for ci, h in enumerate(["Accession No", "ISBN", "Title", "Author", "Category", "Language", "Shelf", "Total", "Available", "Price"], start=1):
        ws1.set(1, ci, h, st_h)
        ws1.widths[ci] = 16
    for ri, b in enumerate(books, start=2):
        for ci, v in enumerate(
            [b["accession_no"], b["isbn"], b["title"], b["author"], b["category"], b["language"], b["shelf_location"], b["copies_total"], b["copies_available"], b["price"]],
            start=1,
        ):
            ws1.set(ri, ci, v, st_c)

    ws2 = wb.add_sheet("Circulation Register")
    for ci, h in enumerate(["Issue ID", "Accession No", "Book Title", "Borrower Type", "Borrower Name", "Ref", "Issue Date", "Due Date", "Return Date", "Status", "Fine"], start=1):
        ws2.set(1, ci, h, st_h)
        ws2.widths[ci] = 16
    for ri, i in enumerate(issues, start=2):
        for ci, v in enumerate(
            [i["id"], i["accession_no"], i["book_title"], i["borrower_type"], i["borrower_name"], i["borrower_ref"], i["issue_date"], i["due_date"], i["return_date"], i["status"], i["fine_amount"]],
            start=1,
        ):
            ws2.set(ri, ci, v, st_c)
    return wb.to_bytes(), f"Library_Register_{_today()}.xlsx"


# --------------------------------------------------------------------------- Stage A: Visitors, Office Workflow & Assets Lifecycle
def transition_office_record_workflow(conn: sqlite3.Connection, record_id: int, data: dict, user: dict, *, ip: str = "") -> dict:
    ensure_admin_ops_schema(conn)
    row = conn.execute("SELECT * FROM erp_office_records WHERE id=?", (int(record_id),)).fetchone()
    if not row:
        raise LookupError("Office record not found.")
    before = dict(row)
    stage = str(data.get("workflow_stage") or "").strip().upper()
    remarks = str(data.get("remarks") or "").strip()
    if stage not in ("DRAFT", "VERIFIED", "APPROVED", "RETURNED", "ISSUED"):
        raise ValueError("Invalid workflow_stage.")
    if stage in ("APPROVED", "RETURNED", "ISSUED") and user.get("role") not in ("super_admin", "principal"):
        raise PermissionError("Only Principal or Super Administrator can approve, return, or officially issue correspondence.")
    if stage == "RETURNED" and not remarks:
        raise ValueError("Remarks are mandatory when returning correspondence for correction.")

    res_status = row["resolution_status"]
    if stage in ("APPROVED", "ISSUED"):
        res_status = "APPROVED"
    elif stage == "RETURNED":
        res_status = "OPEN"

    verified_by = row["verified_by"] or ""
    verified_at = row["verified_at"] or ""
    if stage in ("VERIFIED", "APPROVED", "ISSUED"):
        verified_by = user.get("username", "")
        verified_at = datetime.datetime.utcnow().isoformat(timespec="seconds")

    conn.execute(
        """UPDATE erp_office_records
           SET workflow_stage=?, workflow_remarks=?, resolution_status=?, verified_by=?, verified_at=?, updated_at=CURRENT_TIMESTAMP
           WHERE id=?""",
        (stage, remarks, res_status, verified_by, verified_at, int(record_id)),
    )
    after = dict(conn.execute("SELECT * FROM erp_office_records WHERE id=?", (int(record_id),)).fetchone())
    ef.log_audit(
        conn,
        user=user,
        module_code="office",
        action="approve" if stage in ("APPROVED", "ISSUED") else "edit",
        entity_type="erp_office_records",
        entity_id=str(record_id),
        summary=f"Correspondence {row['ref_no']} stage -> {stage}",
        before=before,
        after=after,
        ip=ip,
    )
    conn.commit()
    return after


def list_visitors(conn: sqlite3.Connection, *, session_id=None, status=None, search=None) -> list:
    ensure_admin_ops_schema(conn)
    sid = _active_session_id(conn, session_id)
    where = ["session_id = ?"]
    args = [sid]
    if status:
        where.append("status = ?")
        args.append(str(status).upper())
    if search:
        like = f"%{str(search).strip()}%"
        where.append("(visitor_name LIKE ? OR organization LIKE ? OR purpose LIKE ? OR person_to_meet LIKE ?)")
        args.extend([like, like, like, like])
    return [
        dict(r)
        for r in conn.execute(
            f"SELECT * FROM erp_office_visitors WHERE {' AND '.join(where)} ORDER BY visit_date DESC, id DESC",
            tuple(args),
        ).fetchall()
    ]


def log_visitor(conn: sqlite3.Connection, data: dict, user: dict, *, ip: str = "") -> dict:
    ensure_admin_ops_schema(conn)
    sid = _active_session_id(conn, data.get("session_id"))
    vname = str(data.get("visitor_name") or "").strip()
    purpose = str(data.get("purpose") or "").strip()
    if not vname or not purpose:
        raise ValueError("Visitor name and purpose are required.")
    visit_date = str(data.get("visit_date") or _today()).strip()
    time_in = str(data.get("time_in") or datetime.datetime.now().strftime("%H:%M")).strip()
    cur = conn.execute(
        """INSERT INTO erp_office_visitors
           (session_id, visit_date, visitor_name, contact_phone, organization, purpose, person_to_meet, id_proof_ref, time_in, badge_no, status, remarks, logged_by)
           VALUES (?,?,?,?,?,?,?,?,?,?,'CHECKED_IN',?,?)""",
        (
            sid,
            visit_date,
            vname,
            str(data.get("contact_phone") or "").strip(),
            str(data.get("organization") or "").strip(),
            purpose,
            str(data.get("person_to_meet") or "").strip(),
            str(data.get("id_proof_ref") or "").strip(),
            time_in,
            str(data.get("badge_no") or "").strip(),
            str(data.get("remarks") or "").strip(),
            user.get("username", ""),
        ),
    )
    row = dict(conn.execute("SELECT * FROM erp_office_visitors WHERE id=?", (cur.lastrowid,)).fetchone())
    ef.log_audit(conn, user=user, module_code="office", action="create", entity_type="erp_office_visitors", entity_id=str(row["id"]), summary=f"Checked in visitor {vname}", after=row, ip=ip)
    conn.commit()
    return row


def checkout_visitor(conn: sqlite3.Connection, visitor_id: int, user: dict, *, ip: str = "") -> dict:
    ensure_admin_ops_schema(conn)
    row = conn.execute("SELECT * FROM erp_office_visitors WHERE id=?", (int(visitor_id),)).fetchone()
    if not row:
        raise LookupError("Visitor record not found.")
    t_out = datetime.datetime.now().strftime("%H:%M")
    conn.execute("UPDATE erp_office_visitors SET status='CHECKED_OUT', time_out=? WHERE id=?", (t_out, int(visitor_id)))
    after = dict(conn.execute("SELECT * FROM erp_office_visitors WHERE id=?", (int(visitor_id),)).fetchone())
    ef.log_audit(conn, user=user, module_code="office", action="edit", entity_type="erp_office_visitors", entity_id=str(visitor_id), summary=f"Checked out visitor {row['visitor_name']}", before=dict(row), after=after, ip=ip)
    conn.commit()
    return after


def list_asset_movements(conn: sqlite3.Connection, *, session_id=None, asset_id=None) -> list:
    ensure_admin_ops_schema(conn)
    sid = _active_session_id(conn, session_id)
    where = ["m.session_id = ?"]
    args = [sid]
    if asset_id:
        where.append("m.asset_id = ?")
        args.append(int(asset_id))
    return [
        dict(r)
        for r in conn.execute(
            f"""SELECT m.*, a.asset_code, a.asset_name, a.category
                FROM erp_asset_movements m
                JOIN erp_school_assets a ON a.id = m.asset_id
                WHERE {' AND '.join(where)}
                ORDER BY m.movement_date DESC, m.id DESC""",
            tuple(args),
        ).fetchall()
    ]


def record_asset_movement(conn: sqlite3.Connection, data: dict, user: dict, *, ip: str = "") -> dict:
    ensure_admin_ops_schema(conn)
    sid = _active_session_id(conn, data.get("session_id"))
    aid = int(data.get("asset_id") or 0)
    asset = conn.execute("SELECT * FROM erp_school_assets WHERE id=?", (aid,)).fetchone()
    if not asset:
        raise LookupError("Asset not found.")
    mtype = str(data.get("movement_type") or "ISSUE").strip().upper()
    if mtype not in ("ISSUE", "RETURN", "TRANSFER", "MAINTENANCE", "DISPOSAL_PROPOSAL"):
        raise ValueError("Invalid movement_type.")
    qty = int(data.get("qty") if data.get("qty") not in (None, "") else 1)
    if qty <= 0:
        raise ValueError("Quantity must be greater than zero.")
    reason = str(data.get("reason") or "").strip()
    if mtype == "DISPOSAL_PROPOSAL" and not reason:
        raise ValueError("Reason is required for disposal proposal.")

    if mtype in ("ISSUE", "DISPOSAL_PROPOSAL") and qty > int(asset["quantity"] or 0):
        raise ValueError(f"Requested qty ({qty}) exceeds available asset quantity ({asset['quantity']}).")

    if mtype == "ISSUE":
        issued_out = conn.execute(
            "SELECT COALESCE(SUM(CASE WHEN movement_type='ISSUE' THEN qty WHEN movement_type='RETURN' THEN -qty ELSE 0 END), 0) FROM erp_asset_movements WHERE asset_id=? AND status='ACTIVE'",
            (aid,),
        ).fetchone()[0]
        if int(issued_out or 0) + qty > int(asset["quantity"] or 0):
            raise ValueError("Insufficient unissued balance for this asset.")

    st = "PROPOSED" if mtype == "DISPOSAL_PROPOSAL" else ("COMPLETED" if mtype == "RETURN" else "ACTIVE")
    cur = conn.execute(
        """INSERT INTO erp_asset_movements
           (session_id, asset_id, movement_date, movement_type, qty, from_location, to_location, custodian_name, reason, status, entered_by)
           VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        (
            sid,
            aid,
            str(data.get("movement_date") or _today()).strip(),
            mtype,
            qty,
            str(data.get("from_location") or asset["location"] or "").strip(),
            str(data.get("to_location") or "").strip(),
            str(data.get("custodian_name") or "").strip(),
            reason,
            st,
            user.get("username", ""),
        ),
    )
    if mtype == "TRANSFER" and data.get("to_location"):
        conn.execute("UPDATE erp_school_assets SET location=?, updated_by=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (str(data["to_location"]).strip(), user.get("username", ""), aid))
    if mtype == "MAINTENANCE":
        conn.execute("UPDATE erp_school_assets SET condition_status='NEEDS_REPAIR', maintenance_notes=?, last_inspected_date=?, updated_by=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (reason or asset["maintenance_notes"], _today(), user.get("username", ""), aid))

    row = dict(conn.execute("SELECT * FROM erp_asset_movements WHERE id=?", (cur.lastrowid,)).fetchone())
    ef.log_audit(conn, user=user, module_code="office", action="create", entity_type="erp_asset_movements", entity_id=str(row["id"]), summary=f"Asset {asset['asset_code']} {mtype} qty={qty}", after=row, ip=ip)
    conn.commit()
    return row


def approve_asset_disposal(conn: sqlite3.Connection, movement_id: int, decision: str, remarks: str, user: dict, *, ip: str = "") -> dict:
    ensure_admin_ops_schema(conn)
    if user.get("role") not in ("super_admin", "principal"):
        raise PermissionError("Only Principal or Super Administrator can approve asset disposal.")
    row = conn.execute("SELECT * FROM erp_asset_movements WHERE id=?", (int(movement_id),)).fetchone()
    if not row or row["movement_type"] != "DISPOSAL_PROPOSAL":
        raise LookupError("Disposal proposal not found.")
    if row["status"] != "PROPOSED":
        raise ValueError("This proposal has already been processed.")
    dec = str(decision or "").strip().upper()
    if dec not in ("APPROVED", "REJECTED"):
        raise ValueError("decision must be APPROVED or REJECTED.")
    asset = conn.execute("SELECT * FROM erp_school_assets WHERE id=?", (row["asset_id"],)).fetchone()
    if dec == "APPROVED" and asset:
        new_qty = max(0, int(asset["quantity"] or 0) - int(row["qty"] or 0))
        new_cond = "CONDEMNED" if new_qty == 0 else asset["condition_status"]
        conn.execute("UPDATE erp_school_assets SET quantity=?, condition_status=?, updated_by=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (new_qty, new_cond, user.get("username", ""), asset["id"]))

    conn.execute(
        "UPDATE erp_asset_movements SET status=?, reason=?, approved_by=? WHERE id=?",
        (dec, f"{row['reason']} | {remarks}".strip(" |"), user.get("username", ""), int(movement_id)),
    )
    after = dict(conn.execute("SELECT * FROM erp_asset_movements WHERE id=?", (int(movement_id),)).fetchone())
    ef.log_audit(conn, user=user, module_code="office", action="approve", entity_type="erp_asset_movements", entity_id=str(movement_id), summary=f"Asset disposal #{movement_id} -> {dec}", before=dict(row), after=after, ip=ip)
    conn.commit()
    return after


def list_asset_stocktaking(conn: sqlite3.Connection, *, session_id=None) -> list:
    ensure_admin_ops_schema(conn)
    sid = _active_session_id(conn, session_id)
    return [
        dict(r)
        for r in conn.execute(
            """SELECT s.*, a.asset_code, a.asset_name, a.location
               FROM erp_asset_stocktaking s
               JOIN erp_school_assets a ON a.id = s.asset_id
               WHERE s.session_id=?
               ORDER BY s.audit_date DESC, s.id DESC""",
            (sid,),
        ).fetchall()
    ]


def record_asset_stocktaking(conn: sqlite3.Connection, data: dict, user: dict, *, ip: str = "") -> dict:
    ensure_admin_ops_schema(conn)
    sid = _active_session_id(conn, data.get("session_id"))
    aid = int(data.get("asset_id") or 0)
    asset = conn.execute("SELECT * FROM erp_school_assets WHERE id=?", (aid,)).fetchone()
    if not asset:
        raise LookupError("Asset not found.")
    rec_qty = int(asset["quantity"] or 0)
    found_qty = int(data.get("found_qty") if data.get("found_qty") not in (None, "") else rec_qty)
    if found_qty < 0:
        raise ValueError("found_qty cannot be negative.")
    disc = found_qty - rec_qty
    cur = conn.execute(
        """INSERT INTO erp_asset_stocktaking (session_id, audit_date, asset_id, recorded_qty, found_qty, discrepancy, remarks, verified_by)
           VALUES (?,?,?,?,?,?,?,?)""",
        (sid, str(data.get("audit_date") or _today()).strip(), aid, rec_qty, found_qty, disc, str(data.get("remarks") or "").strip(), user.get("username", "")),
    )
    conn.execute("UPDATE erp_school_assets SET last_inspected_date=?, updated_by=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (str(data.get("audit_date") or _today()).strip(), user.get("username", ""), aid))
    row = dict(conn.execute("SELECT * FROM erp_asset_stocktaking WHERE id=?", (cur.lastrowid,)).fetchone())
    ef.log_audit(conn, user=user, module_code="office", action="create", entity_type="erp_asset_stocktaking", entity_id=str(row["id"]), summary=f"Physical verification {asset['asset_code']}: found {found_qty} vs {rec_qty}", after=row, ip=ip)
    conn.commit()
    return row


def export_assets_xlsx(conn: sqlite3.Connection, *, session_id=None) -> tuple[bytes, str]:
    ensure_admin_ops_schema(conn)
    assets = list_assets(conn)
    moves = list_asset_movements(conn, session_id=session_id)
    audits = list_asset_stocktaking(conn, session_id=session_id)
    wb = Workbook()
    st_h = wb.style(bold=True, color="FFFFFF", fill="1E3A8A", border=True, h="center")
    st_c = wb.style(border=True)

    ws1 = wb.add_sheet("Asset Master")
    for ci, h in enumerate(["Code", "Asset Name", "Category", "Location", "Qty", "Condition", "Purchase Date", "Value (Rs)", "Last Inspected"], start=1):
        ws1.set(1, ci, h, st_h)
        ws1.widths[ci] = 17
    for ri, a in enumerate(assets, start=2):
        for ci, v in enumerate([a["asset_code"], a["asset_name"], a["category"], a["location"], a["quantity"], a["condition_status"], a["purchase_date"], a["purchase_value"], a["last_inspected_date"]], start=1):
            ws1.set(ri, ci, v, st_c)

    ws2 = wb.add_sheet("Movements & Disposal")
    for ci, h in enumerate(["Date", "Code", "Asset", "Type", "Qty", "From", "To", "Custodian", "Status", "Approved By", "Reason"], start=1):
        ws2.set(1, ci, h, st_h)
        ws2.widths[ci] = 16
    for ri, m in enumerate(moves, start=2):
        for ci, v in enumerate([m["movement_date"], m["asset_code"], m["asset_name"], m["movement_type"], m["qty"], m["from_location"], m["to_location"], m["custodian_name"], m["status"], m["approved_by"], m["reason"]], start=1):
            ws2.set(ri, ci, v, st_c)

    ws3 = wb.add_sheet("Physical Stocktaking")
    for ci, h in enumerate(["Audit Date", "Code", "Asset", "Location", "Recorded Qty", "Found Qty", "Discrepancy", "Verified By", "Remarks"], start=1):
        ws3.set(1, ci, h, st_h)
        ws3.widths[ci] = 16
    for ri, s in enumerate(audits, start=2):
        for ci, v in enumerate([s["audit_date"], s["asset_code"], s["asset_name"], s["location"], s["recorded_qty"], s["found_qty"], s["discrepancy"], s["verified_by"], s["remarks"]], start=1):
            ws3.set(ri, ci, v, st_c)
    return wb.to_bytes(), f"Assets_Inventory_Register_{_today()}.xlsx"


# --------------------------------------------------------------------------- Stage B: PM POSHAN Kitchen Hygiene & Monthly Lock
def list_pm_kitchen_logs(conn: sqlite3.Connection, *, session_id=None) -> list:
    ensure_admin_ops_schema(conn)
    sid = _active_session_id(conn, session_id)
    return [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM erp_pm_kitchen_logs WHERE session_id=? ORDER BY log_date DESC, id DESC",
            (sid,),
        ).fetchall()
    ]


def save_pm_kitchen_log(conn: sqlite3.Connection, data: dict, user: dict, *, ip: str = "") -> dict:
    ensure_admin_ops_schema(conn)
    sid = _active_session_id(conn, data.get("session_id"))
    if data.get("close_id"):
        lid = int(data["close_id"])
        row = conn.execute("SELECT * FROM erp_pm_kitchen_logs WHERE id=?", (lid,)).fetchone()
        if not row:
            raise LookupError("Kitchen inspection log not found.")
        act_note = str(data.get("corrective_action") or "").strip()
        if not act_note:
            raise ValueError("corrective_action is required to close an incident.")
        conn.execute("UPDATE erp_pm_kitchen_logs SET corrective_action=?, status='CLOSED' WHERE id=?", (act_note, lid))
        after = dict(conn.execute("SELECT * FROM erp_pm_kitchen_logs WHERE id=?", (lid,)).fetchone())
        ef.log_audit(conn, user=user, module_code="pm_poshan", action="edit", entity_type="erp_pm_kitchen_logs", entity_id=str(lid), summary=f"Closed PM POSHAN kitchen incident #{lid}", before=dict(row), after=after, ip=ip)
        conn.commit()
        return after

    log_date = _parse_iso_date_opt(data.get("log_date"), "log_date") or _today()
    inc = str(data.get("incident_notes") or "").strip()
    corr = str(data.get("corrective_action") or "").strip()
    st = "OPEN" if (inc and not corr) else "CLOSED"
    cur = conn.execute(
        """INSERT INTO erp_pm_kitchen_logs
           (session_id, log_date, kitchen_clean, utensils_sanitized, drinking_water_ok, meal_tasted_by, cch_names, cch_present_count, incident_notes, corrective_action, status, entered_by)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            sid,
            log_date,
            1 if data.get("kitchen_clean", 1) in (1, True, "1", "true") else 0,
            1 if data.get("utensils_sanitized", 1) in (1, True, "1", "true") else 0,
            1 if data.get("drinking_water_ok", 1) in (1, True, "1", "true") else 0,
            str(data.get("meal_tasted_by") or "").strip(),
            str(data.get("cch_names") or "").strip(),
            int(data.get("cch_present_count") or 0),
            inc,
            corr,
            st,
            user.get("username", ""),
        ),
    )
    row = dict(conn.execute("SELECT * FROM erp_pm_kitchen_logs WHERE id=?", (cur.lastrowid,)).fetchone())
    ef.log_audit(conn, user=user, module_code="pm_poshan", action="create", entity_type="erp_pm_kitchen_logs", entity_id=str(row["id"]), summary=f"Logged PM POSHAN kitchen inspection for {log_date}", after=row, ip=ip)
    conn.commit()
    return row


def list_pm_month_locks(conn: sqlite3.Connection, *, session_id=None) -> list:
    ensure_admin_ops_schema(conn)
    sid = _active_session_id(conn, session_id)
    return [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM erp_pm_monthly_locks WHERE session_id=? ORDER BY month_key DESC",
            (sid,),
        ).fetchall()
    ]


def transition_pm_month_lock(conn: sqlite3.Connection, data: dict, user: dict, *, ip: str = "") -> dict:
    ensure_admin_ops_schema(conn)
    sid = _active_session_id(conn, data.get("session_id"))
    month_key = str(data.get("month_key") or _today()[:7]).strip()
    if len(month_key) != 7 or month_key[4] != "-":
        raise ValueError("month_key must be YYYY-MM.")
    action = str(data.get("action") or "SUBMIT").strip().upper()
    if action not in ("SUBMIT", "APPROVE", "RETURN", "UNLOCK"):
        raise ValueError("action must be SUBMIT, APPROVE, RETURN, or UNLOCK.")
    if action in ("APPROVE", "RETURN", "UNLOCK") and user.get("role") not in ("super_admin", "principal"):
        raise PermissionError("Only Principal or Super Administrator can approve, return, or unlock monthly PM POSHAN returns.")
    remarks = str(data.get("remarks") or "").strip()
    if action in ("RETURN", "UNLOCK") and not remarks:
        raise ValueError("Remarks/reason are mandatory when returning or unlocking a monthly PM POSHAN period.")

    now_ts = datetime.datetime.utcnow().isoformat(timespec="seconds")
    uname = user.get("username", "")
    existing = conn.execute("SELECT * FROM erp_pm_monthly_locks WHERE session_id=? AND month_key=?", (sid, month_key)).fetchone()
    if not existing:
        conn.execute("INSERT INTO erp_pm_monthly_locks (session_id, month_key, status) VALUES (?,?, 'DRAFT')", (sid, month_key))

    if action == "SUBMIT":
        conn.execute("UPDATE erp_pm_monthly_locks SET status='SUBMITTED', submitted_by=?, submitted_at=?, remarks=? WHERE session_id=? AND month_key=?", (uname, now_ts, remarks, sid, month_key))
    elif action == "APPROVE":
        conn.execute("UPDATE erp_pm_monthly_locks SET status='APPROVED', approved_by=?, approved_at=?, remarks=?, is_locked=1 WHERE session_id=? AND month_key=?", (uname, now_ts, remarks, sid, month_key))
    elif action == "RETURN":
        conn.execute("UPDATE erp_pm_monthly_locks SET status='RETURNED', remarks=?, is_locked=0 WHERE session_id=? AND month_key=?", (remarks, sid, month_key))
    elif action == "UNLOCK":
        conn.execute("UPDATE erp_pm_monthly_locks SET status='DRAFT', remarks=?, is_locked=0 WHERE session_id=? AND month_key=?", (f"Unlocked by {uname}: {remarks}", sid, month_key))

    row = dict(conn.execute("SELECT * FROM erp_pm_monthly_locks WHERE session_id=? AND month_key=?", (sid, month_key)).fetchone())
    ef.log_audit(conn, user=user, module_code="pm_poshan", action="approve" if action == "APPROVE" else "edit", entity_type="erp_pm_monthly_locks", entity_id=month_key, summary=f"PM POSHAN month {month_key} -> {row['status']} (locked={row['is_locked']})", before=dict(existing) if existing else None, after=row, ip=ip)
    conn.commit()
    return row
