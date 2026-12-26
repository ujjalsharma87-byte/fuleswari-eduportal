"""Assets & Inventory Management (Part A): Schema 027, Asset Master, Specialised Inventories, Maintenance & Analytics."""

import datetime
import hashlib
import json
import os
import re
import sqlite3
import uuid

import admin_modules
from xlsx_writer import Workbook
from . import admin_ops as ops
from . import foundation as ef
from . import upload_security as us

VALID_ASSET_TYPES = ("FIXED_ASSET", "CONSUMABLE", "NON_CONSUMABLE")


def _today() -> str:
    return datetime.date.today().isoformat()


def _act_session_id(conn: sqlite3.Connection, session_id=None) -> int | None:
    if session_id:
        return int(session_id)
    act = admin_modules.get_active_session(conn)
    return int(act["id"]) if act else None


def _current_fy() -> str:
    t = datetime.date.today()
    y = t.year if t.month >= 4 else t.year - 1
    return f"{y}-{str((y + 1) % 100).zfill(2)}"


def _resolve_staff_for_user(conn: sqlite3.Connection, user: dict | None):
    if not user:
        return None
    uid = user.get("id")
    tid = user.get("teacher_id")
    sp = None
    if uid:
        sp = conn.execute("SELECT * FROM erp_staff_profiles WHERE user_id=? AND is_archived=0 LIMIT 1", (int(uid),)).fetchone()
    if not sp and tid:
        sp = conn.execute("SELECT * FROM erp_staff_profiles WHERE teacher_id=? AND is_archived=0 LIMIT 1", (int(tid),)).fetchone()
    return sp


def ensure_assets_schema(conn: sqlite3.Connection) -> None:
    """Apply idempotent migration 027_assets_inventory_v2 cleanly preserving all existing records."""
    ops.ensure_admin_ops_schema(conn)
    if not conn.execute("SELECT 1 FROM schema_migrations WHERE version='027_assets_inventory_v2'").fetchone():
        fk_prev = conn.execute("PRAGMA foreign_keys").fetchone()[0]
        conn.execute("PRAGMA foreign_keys = OFF")
        try:
            # 1. Upgrade erp_school_assets preserving all existing rows & IDs while lifting rigid category/condition CHECKs
            acols = {r[1] for r in conn.execute("PRAGMA table_info(erp_school_assets)").fetchall()}
            asql_row = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='erp_school_assets'").fetchone()
            asql = asql_row[0] if asql_row and asql_row[0] else ""
            if "serial_number" not in acols or "CHECK" in asql:
                conn.executescript("""
                    CREATE TABLE erp_school_assets__new (
                        id INTEGER PRIMARY KEY,
                        asset_code TEXT NOT NULL UNIQUE COLLATE NOCASE,
                        asset_name TEXT NOT NULL,
                        category TEXT NOT NULL DEFAULT 'FURNITURE',
                        subcategory TEXT DEFAULT '',
                        description TEXT DEFAULT '',
                        asset_type TEXT NOT NULL DEFAULT 'FIXED_ASSET' CHECK (asset_type IN ('FIXED_ASSET','CONSUMABLE','NON_CONSUMABLE')),
                        unit TEXT DEFAULT 'Nos',
                        serial_number TEXT DEFAULT '',
                        model_number TEXT DEFAULT '',
                        manufacturer TEXT DEFAULT '',
                        brand TEXT DEFAULT '',
                        location TEXT DEFAULT '',
                        building TEXT DEFAULT 'Main Block',
                        floor TEXT DEFAULT 'Ground Floor',
                        room_number TEXT DEFAULT '',
                        department TEXT DEFAULT '',
                        custodian_staff_id INTEGER REFERENCES erp_staff_profiles(id) ON DELETE SET NULL,
                        custodian_name TEXT DEFAULT '',
                        responsible_department TEXT DEFAULT '',
                        quantity INTEGER NOT NULL DEFAULT 1 CHECK (quantity >= 0),
                        purchase_date TEXT DEFAULT '',
                        receipt_date TEXT DEFAULT '',
                        po_number TEXT DEFAULT '',
                        invoice_number TEXT DEFAULT '',
                        supplier_name TEXT DEFAULT '',
                        unit_cost REAL NOT NULL DEFAULT 0,
                        purchase_value REAL NOT NULL DEFAULT 0,
                        funding_source TEXT DEFAULT 'School Fund',
                        grant_scheme_name TEXT DEFAULT '',
                        fund_id INTEGER REFERENCES erp_finance_funds(id) ON DELETE SET NULL,
                        financial_year TEXT DEFAULT '',
                        donation_details TEXT DEFAULT '',
                        condition_status TEXT NOT NULL DEFAULT 'GOOD',
                        warranty_start TEXT DEFAULT '',
                        warranty_end TEXT DEFAULT '',
                        maintenance_schedule TEXT DEFAULT '',
                        maintenance_notes TEXT DEFAULT '',
                        last_inspected_date TEXT DEFAULT '',
                        photo_doc_id INTEGER REFERENCES erp_documents(id) ON DELETE SET NULL,
                        is_archived INTEGER NOT NULL DEFAULT 0,
                        archived_by TEXT DEFAULT '',
                        archived_reason TEXT DEFAULT '',
                        created_by TEXT DEFAULT '',
                        updated_by TEXT DEFAULT '',
                        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                        updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                    );
                    INSERT INTO erp_school_assets__new
                        (id, asset_code, asset_name, category, location, room_number, quantity,
                         purchase_date, purchase_value, condition_status, maintenance_notes, last_inspected_date,
                         updated_by, updated_at)
                    SELECT id, asset_code, asset_name, category, COALESCE(location,''), COALESCE(location,''),
                           COALESCE(quantity, 1), COALESCE(purchase_date,''), COALESCE(purchase_value, 0),
                           COALESCE(condition_status,'GOOD'), COALESCE(maintenance_notes,''), COALESCE(last_inspected_date,''),
                           COALESCE(updated_by,''), COALESCE(updated_at, CURRENT_TIMESTAMP)
                    FROM erp_school_assets;
                    DROP TABLE erp_school_assets;
                    ALTER TABLE erp_school_assets__new RENAME TO erp_school_assets;
                    CREATE INDEX IF NOT EXISTS idx_ast_cat_cond ON erp_school_assets(category, condition_status, is_archived);
                    CREATE INDEX IF NOT EXISTS idx_ast_room ON erp_school_assets(room_number, location);
                    CREATE INDEX IF NOT EXISTS idx_ast_serial ON erp_school_assets(serial_number);
                """)

            # 2. Upgrade erp_asset_movements non-destructively (add custodian_staff_id, approved_at, return_date, remarks)
            mcols = {r[1] for r in conn.execute("PRAGMA table_info(erp_asset_movements)").fetchall()}
            for cname, cdef in (
                ("custodian_staff_id", "INTEGER REFERENCES erp_staff_profiles(id) ON DELETE SET NULL"),
                ("approved_at", "TEXT DEFAULT ''"),
                ("return_date", "TEXT DEFAULT ''"),
                ("maintenance_vendor", "TEXT DEFAULT ''"),
                ("maintenance_cost", "REAL DEFAULT 0"),
                ("remarks", "TEXT DEFAULT ''"),
            ):
                if cname not in mcols:
                    conn.execute(f"ALTER TABLE erp_asset_movements ADD COLUMN {cname} {cdef}")

            # 3. Upgrade erp_asset_stocktaking non-destructively for verification cycles & discrepancies
            stcols = {r[1] for r in conn.execute("PRAGMA table_info(erp_asset_stocktaking)").fetchall()}
            for cname, cdef in (
                ("cycle_id", "INTEGER"),
                ("recorded_location", "TEXT DEFAULT ''"),
                ("actual_location", "TEXT DEFAULT ''"),
                ("recorded_condition", "TEXT DEFAULT ''"),
                ("actual_condition", "TEXT DEFAULT ''"),
                ("verification_status", "TEXT DEFAULT 'VERIFIED'"),
                ("photo_doc_id", "INTEGER REFERENCES erp_documents(id) ON DELETE SET NULL"),
            ):
                if cname not in stcols:
                    conn.execute(f"ALTER TABLE erp_asset_stocktaking ADD COLUMN {cname} {cdef}")

            # 4. Create new supporting tables
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS erp_asset_categories (
                    id INTEGER PRIMARY KEY,
                    code TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    name TEXT NOT NULL,
                    asset_domain TEXT NOT NULL DEFAULT 'GENERAL',
                    description TEXT DEFAULT '',
                    is_active INTEGER NOT NULL DEFAULT 1,
                    sort_order INTEGER NOT NULL DEFAULT 10
                );

                CREATE TABLE IF NOT EXISTS erp_asset_conditions (
                    id INTEGER PRIMARY KEY,
                    code TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    name TEXT NOT NULL,
                    severity TEXT NOT NULL DEFAULT 'OK',
                    is_active INTEGER NOT NULL DEFAULT 1,
                    sort_order INTEGER NOT NULL DEFAULT 10
                );

                CREATE TABLE IF NOT EXISTS erp_asset_locations (
                    id INTEGER PRIMARY KEY,
                    room_code TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    room_name TEXT NOT NULL,
                    building TEXT DEFAULT 'Main Block',
                    floor TEXT DEFAULT 'Ground Floor',
                    room_type TEXT DEFAULT 'ROOM',
                    department TEXT DEFAULT '',
                    incharge_staff_id INTEGER REFERENCES erp_staff_profiles(id) ON DELETE SET NULL,
                    incharge_name TEXT DEFAULT '',
                    is_active INTEGER NOT NULL DEFAULT 1
                );

                CREATE TABLE IF NOT EXISTS erp_asset_maintenance (
                    id INTEGER PRIMARY KEY,
                    asset_id INTEGER NOT NULL REFERENCES erp_school_assets(id) ON DELETE CASCADE,
                    session_id INTEGER REFERENCES academic_sessions(id) ON DELETE SET NULL,
                    schedule_date TEXT NOT NULL,
                    completed_date TEXT DEFAULT '',
                    maintenance_type TEXT NOT NULL DEFAULT 'REPAIR' CHECK (maintenance_type IN ('PREVENTIVE','REPAIR','CALIBRATION','SAFETY_CHECK')),
                    vendor_name TEXT DEFAULT '',
                    cost REAL NOT NULL DEFAULT 0,
                    invoice_no TEXT DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'SCHEDULED' CHECK (status IN ('SCHEDULED','IN_PROGRESS','COMPLETED','CANCELLED')),
                    notes TEXT DEFAULT '',
                    logged_by TEXT DEFAULT '',
                    verified_by TEXT DEFAULT '',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS erp_inventory_items (
                    id INTEGER PRIMARY KEY,
                    item_code TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    item_name TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'STATIONERY',
                    item_type TEXT NOT NULL DEFAULT 'CONSUMABLE' CHECK (item_type IN ('CONSUMABLE','NON_CONSUMABLE')),
                    unit TEXT NOT NULL DEFAULT 'Nos',
                    min_stock_level REAL NOT NULL DEFAULT 5,
                    current_balance REAL NOT NULL DEFAULT 0 CHECK (current_balance >= 0),
                    store_location TEXT DEFAULT 'Central Store Room',
                    expiry_date TEXT DEFAULT '',
                    unit_cost_ref REAL NOT NULL DEFAULT 0,
                    remarks TEXT DEFAULT '',
                    is_active INTEGER NOT NULL DEFAULT 1,
                    created_by TEXT DEFAULT '',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS erp_stock_receipts (
                    id INTEGER PRIMARY KEY,
                    receipt_no TEXT NOT NULL UNIQUE,
                    session_id INTEGER REFERENCES academic_sessions(id) ON DELETE SET NULL,
                    receipt_date TEXT NOT NULL,
                    item_id INTEGER NOT NULL REFERENCES erp_inventory_items(id) ON DELETE CASCADE,
                    qty_received REAL NOT NULL CHECK (qty_received > 0),
                    unit_cost REAL NOT NULL DEFAULT 0,
                    total_cost REAL NOT NULL DEFAULT 0,
                    supplier_name TEXT DEFAULT '',
                    invoice_no TEXT DEFAULT '',
                    po_number TEXT DEFAULT '',
                    fund_source TEXT DEFAULT '',
                    fund_id INTEGER REFERENCES erp_finance_funds(id) ON DELETE SET NULL,
                    store_location TEXT DEFAULT 'Central Store Room',
                    doc_id INTEGER REFERENCES erp_documents(id) ON DELETE SET NULL,
                    remarks TEXT DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'DRAFT' CHECK (status IN ('DRAFT','SUBMITTED','VERIFIED','REJECTED')),
                    received_by TEXT DEFAULT '',
                    verified_by TEXT DEFAULT '',
                    verified_at TEXT DEFAULT '',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS erp_stock_issues (
                    id INTEGER PRIMARY KEY,
                    voucher_no TEXT NOT NULL UNIQUE,
                    session_id INTEGER REFERENCES academic_sessions(id) ON DELETE SET NULL,
                    issue_date TEXT NOT NULL,
                    item_id INTEGER NOT NULL REFERENCES erp_inventory_items(id) ON DELETE CASCADE,
                    qty_issued REAL NOT NULL CHECK (qty_issued > 0),
                    returned_qty REAL NOT NULL DEFAULT 0,
                    issued_to_name TEXT NOT NULL,
                    custodian_staff_id INTEGER REFERENCES erp_staff_profiles(id) ON DELETE SET NULL,
                    designation TEXT DEFAULT '',
                    department_room TEXT DEFAULT '',
                    purpose TEXT DEFAULT '',
                    is_returnable INTEGER NOT NULL DEFAULT 0,
                    due_return_date TEXT DEFAULT '',
                    acknowledgement_note TEXT DEFAULT '',
                    doc_id INTEGER REFERENCES erp_documents(id) ON DELETE SET NULL,
                    status TEXT NOT NULL DEFAULT 'ISSUED' CHECK (status IN ('REQUESTED','ISSUED','PARTIAL_RETURN','RETURNED','REJECTED')),
                    requested_by TEXT DEFAULT '',
                    issued_by TEXT DEFAULT '',
                    authorised_by TEXT DEFAULT '',
                    last_return_date TEXT DEFAULT '',
                    remarks TEXT DEFAULT '',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS erp_stock_adjustments (
                    id INTEGER PRIMARY KEY,
                    session_id INTEGER REFERENCES academic_sessions(id) ON DELETE SET NULL,
                    adj_date TEXT NOT NULL,
                    item_id INTEGER NOT NULL REFERENCES erp_inventory_items(id) ON DELETE CASCADE,
                    adj_type TEXT NOT NULL CHECK (adj_type IN ('SHORTAGE','EXCESS','DAMAGED','EXPIRED','CORRECTION')),
                    qty_delta REAL NOT NULL,
                    reason TEXT NOT NULL,
                    doc_id INTEGER REFERENCES erp_documents(id) ON DELETE SET NULL,
                    status TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING','APPROVED','REJECTED')),
                    requested_by TEXT DEFAULT '',
                    approved_by TEXT DEFAULT '',
                    approval_remarks TEXT DEFAULT '',
                    approved_at TEXT DEFAULT '',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS erp_stock_ledger (
                    id INTEGER PRIMARY KEY,
                    session_id INTEGER REFERENCES academic_sessions(id) ON DELETE SET NULL,
                    tx_date TEXT NOT NULL,
                    item_id INTEGER NOT NULL REFERENCES erp_inventory_items(id) ON DELETE CASCADE,
                    voucher_no TEXT NOT NULL,
                    tx_type TEXT NOT NULL CHECK (tx_type IN ('OPENING','RECEIPT','ISSUE','RETURN','ADJUSTMENT')),
                    tx_ref_id INTEGER,
                    opening_balance REAL NOT NULL DEFAULT 0,
                    qty_in REAL NOT NULL DEFAULT 0,
                    qty_out REAL NOT NULL DEFAULT 0,
                    qty_returned REAL NOT NULL DEFAULT 0,
                    qty_adjusted REAL NOT NULL DEFAULT 0,
                    closing_balance REAL NOT NULL DEFAULT 0,
                    unit TEXT DEFAULT 'Nos',
                    location TEXT DEFAULT '',
                    entered_by TEXT DEFAULT '',
                    remarks TEXT DEFAULT '',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
                CREATE INDEX IF NOT EXISTS idx_stk_ledger_item ON erp_stock_ledger(item_id, tx_date, id);

                CREATE TABLE IF NOT EXISTS erp_stocktaking_cycles (
                    id INTEGER PRIMARY KEY,
                    cycle_code TEXT NOT NULL UNIQUE,
                    financial_year TEXT NOT NULL,
                    session_id INTEGER REFERENCES academic_sessions(id) ON DELETE SET NULL,
                    title TEXT NOT NULL,
                    category_scope TEXT DEFAULT '',
                    room_scope TEXT DEFAULT '',
                    verification_date TEXT NOT NULL,
                    team_members TEXT DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'DRAFT' CHECK (
                        status IN ('DRAFT','IN_PROGRESS','SUBMITTED','REVIEWED','FINALISED','ARCHIVED')
                    ),
                    summary_notes TEXT DEFAULT '',
                    created_by TEXT DEFAULT '',
                    submitted_at TEXT DEFAULT '',
                    reviewed_by TEXT DEFAULT '',
                    finalised_by TEXT DEFAULT '',
                    finalised_at TEXT DEFAULT '',
                    archived_at TEXT DEFAULT '',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS erp_asset_discrepancies (
                    id INTEGER PRIMARY KEY,
                    cycle_id INTEGER REFERENCES erp_stocktaking_cycles(id) ON DELETE CASCADE,
                    stocktaking_id INTEGER REFERENCES erp_asset_stocktaking(id) ON DELETE CASCADE,
                    asset_id INTEGER NOT NULL REFERENCES erp_school_assets(id) ON DELETE CASCADE,
                    discrepancy_type TEXT NOT NULL,
                    expected_value TEXT DEFAULT '',
                    found_value TEXT DEFAULT '',
                    explanation TEXT DEFAULT '',
                    corrective_action TEXT DEFAULT '',
                    apply_to_register_json TEXT DEFAULT '{}',
                    responsible_person TEXT DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN','IN_REVIEW','APPROVED','RESOLVED','DISMISSED')),
                    approved_by TEXT DEFAULT '',
                    resolution_date TEXT DEFAULT '',
                    remarks TEXT DEFAULT '',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS erp_asset_report_configs (
                    id INTEGER PRIMARY KEY,
                    preset_name TEXT NOT NULL UNIQUE,
                    report_type TEXT NOT NULL,
                    filters_json TEXT DEFAULT '{}',
                    columns_json TEXT DEFAULT '[]',
                    created_by TEXT DEFAULT '',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
            """)

            seed_cats = [
                ("FURNITURE", "Furniture & Fixtures", "FURNITURE", "Student desks, benches, chairs, tables, almirahs, cabinets", 10),
                ("ICT_LAB", "ICT & Computer Equipment", "ICT", "Desktops, laptops, printers, projectors, smart boards, networking, UPS", 20),
                ("SCIENCE_LAB", "Science & Subject Lab Equipment", "LAB", "Physics, Chemistry, Biology, Maths & Vocational apparatus", 30),
                ("LIBRARY_FIXTURE", "Library Equipment & Furniture", "LIBRARY", "Bookshelves, reading tables, chairs, library computers", 40),
                ("SPORTS", "Sports & Physical Education", "SPORTS", "Sports equipment, games kits & PE infrastructure", 50),
                ("OFFICE_EQUIP", "Office Automation & Machines", "GENERAL", "Copiers, biometric devices, PA system, fans, AC, water purifiers", 60),
                ("UTILITY", "Electrical, Plumbing & Campus Utility", "GENERAL", "Generators, solar, inverter, CCTV, fire safety", 70),
                ("OTHER", "Other Institutional Assets", "GENERAL", "Miscellaneous non-consumable school assets", 80),
            ]
            for c, n, dom, d, so in seed_cats:
                conn.execute(
                    "INSERT OR IGNORE INTO erp_asset_categories (code, name, asset_domain, description, is_active, sort_order) VALUES (?,?,?,?,1,?)",
                    (c, n, dom, d, so),
                )

            seed_conds = [
                ("NEW", "New", "OK", 10),
                ("GOOD", "Good", "OK", 20),
                ("FAIR", "Fair / Serviceable", "OK", 30),
                ("NEEDS_REPAIR", "Needs Repair", "WARN", 40),
                ("UNDER_REPAIR", "Under Repair", "WARN", 50),
                ("DAMAGED", "Damaged", "CRITICAL", 60),
                ("UNSERVICEABLE", "Unserviceable", "CRITICAL", 70),
                ("MISSING", "Missing", "CRITICAL", 80),
                ("CONDEMNED", "Condemned", "CRITICAL", 90),
                ("DISPOSED", "Disposed", "CRITICAL", 100),
            ]
            for c, n, sev, so in seed_conds:
                conn.execute(
                    "INSERT OR IGNORE INTO erp_asset_conditions (code, name, severity, is_active, sort_order) VALUES (?,?,?,1,?)",
                    (c, n, sev, so),
                )

            seed_locs = [
                ("RM-PRIN", "Principal's Office", "Admin Block", "Ground Floor", "ADMIN", "Administration"),
                ("RM-OFF", "General Office Room", "Admin Block", "Ground Floor", "OFFICE", "Office"),
                ("RM-STF", "Teachers' Staff Room", "Main Block", "Ground Floor", "STAFF", "Academic"),
                ("RM-CLS-6A", "Classroom VI - A", "Academic Wing", "Ground Floor", "CLASSROOM", "Secondary"),
                ("RM-COMP", "Computer & ICT Laboratory", "Academic Wing", "First Floor", "LAB", "Computer Science"),
                ("RM-SCI", "Integrated Science Laboratory", "Science Wing", "First Floor", "LAB", "Science"),
                ("RM-LIB", "School Library Hall", "Main Block", "First Floor", "LIBRARY", "Library"),
                ("RM-VOC", "Vocational & Craft Room", "East Wing", "Ground Floor", "LAB", "Vocational"),
                ("RM-EXAM", "Examination Control Room", "Admin Block", "First Floor", "EXAM", "Examination"),
                ("RM-STORE", "Central Store Room", "Admin Block", "Ground Floor", "STORE", "Inventory"),
            ]
            for rc, rn, bld, flr, rt, dep in seed_locs:
                conn.execute(
                    "INSERT OR IGNORE INTO erp_asset_locations (room_code, room_name, building, floor, room_type, department) VALUES (?,?,?,?,?,?)",
                    (rc, rn, bld, flr, rt, dep),
                )

            conn.execute("INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)", ("027_assets_inventory_v2",))
        finally:
            conn.execute(f"PRAGMA foreign_keys = {int(fk_prev)}")
        conn.commit()


# --------------------------------------------------------------------------- Catalogs & Config
def list_asset_catalogs(conn: sqlite3.Connection) -> dict:
    ensure_assets_schema(conn)
    cats = [dict(r) for r in conn.execute("SELECT * FROM erp_asset_categories ORDER BY sort_order, name").fetchall()]
    conds = [dict(r) for r in conn.execute("SELECT * FROM erp_asset_conditions ORDER BY sort_order, name").fetchall()]
    locs = [dict(r) for r in conn.execute("SELECT * FROM erp_asset_locations ORDER BY room_name").fetchall()]
    staff = [dict(r) for r in conn.execute("SELECT id, employee_code, full_name, designation, department FROM erp_staff_profiles WHERE is_archived=0 ORDER BY full_name").fetchall()]
    funds = [dict(r) for r in conn.execute("SELECT id, fund_code, fund_name, source_type AS fund_type FROM erp_finance_funds ORDER BY fund_name").fetchall()]
    return {"categories": cats, "conditions": conds, "locations": locs, "staff": staff, "funds": funds}


def save_asset_catalog_entry(conn: sqlite3.Connection, kind: str, body: dict, user: dict, *, ip: str = "") -> dict:
    ensure_assets_schema(conn)
    if user.get("role") not in ("super_admin", "principal", "office"):
        raise PermissionError("Insufficient permissions to update asset configuration.")
    b = body or {}
    k = str(kind or "").strip().lower()
    if k == "category":
        code = re.sub(r"[^A-Z0-9_]", "_", str(b.get("code") or "").strip().upper())
        name = str(b.get("name") or "").strip()
        if not code or not name:
            raise ValueError("Category code and name are required.")
        dom = str(b.get("asset_domain") or "GENERAL").strip().upper()
        conn.execute(
            """INSERT INTO erp_asset_categories (code, name, asset_domain, description, is_active)
               VALUES (?,?,?,?,1)
               ON CONFLICT(code) DO UPDATE SET name=excluded.name, asset_domain=excluded.asset_domain, description=excluded.description""",
            (code, name, dom, str(b.get("description") or "").strip()),
        )
        row = dict(conn.execute("SELECT * FROM erp_asset_categories WHERE code=?", (code,)).fetchone())
    elif k == "condition":
        code = re.sub(r"[^A-Z0-9_]", "_", str(b.get("code") or "").strip().upper())
        name = str(b.get("name") or "").strip()
        if not code or not name:
            raise ValueError("Condition code and name are required.")
        sev = str(b.get("severity") or "OK").strip().upper()
        if sev not in ("OK", "WARN", "CRITICAL"):
            sev = "OK"
        conn.execute(
            "INSERT INTO erp_asset_conditions (code, name, severity, is_active) VALUES (?,?,?,1) ON CONFLICT(code) DO UPDATE SET name=excluded.name, severity=excluded.severity",
            (code, name, sev),
        )
        row = dict(conn.execute("SELECT * FROM erp_asset_conditions WHERE code=?", (code,)).fetchone())
    elif k == "location":
        rc = re.sub(r"[^A-Z0-9_-]", "-", str(b.get("room_code") or "").strip().upper())
        rn = str(b.get("room_name") or "").strip()
        if not rc or not rn:
            raise ValueError("Room code and room name are required.")
        conn.execute(
            """INSERT INTO erp_asset_locations (room_code, room_name, building, floor, room_type, department, incharge_staff_id, incharge_name)
               VALUES (?,?,?,?,?,?,?,?)
               ON CONFLICT(room_code) DO UPDATE SET room_name=excluded.room_name, building=excluded.building, floor=excluded.floor,
                   room_type=excluded.room_type, department=excluded.department, incharge_staff_id=excluded.incharge_staff_id, incharge_name=excluded.incharge_name""",
            (
                rc, rn, str(b.get("building") or "Main Block").strip(), str(b.get("floor") or "Ground Floor").strip(),
                str(b.get("room_type") or "ROOM").strip().upper(), str(b.get("department") or "").strip(),
                int(b["incharge_staff_id"]) if b.get("incharge_staff_id") else None, str(b.get("incharge_name") or "").strip(),
            ),
        )
        row = dict(conn.execute("SELECT * FROM erp_asset_locations WHERE room_code=?", (rc,)).fetchone())
    else:
        raise ValueError("kind must be category, condition, or location.")
    ef.log_audit(conn, user=user, module_code="office", action="ASSET_CATALOG_SAVE", entity_type=f"erp_asset_{k}", entity_id=str(row["id"]), summary=f"Configured asset {k}", after=row, ip=ip)
    conn.commit()
    return row


# --------------------------------------------------------------------------- Dashboard & Charts (Part 2)
def get_assets_dashboard(conn: sqlite3.Connection) -> dict:
    ensure_assets_schema(conn)
    base = conn.execute(
        """SELECT
               COUNT(*) AS total_assets,
               COUNT(DISTINCT category) AS total_categories,
               COALESCE(SUM(purchase_value), 0) AS total_acquisition_value,
               COALESCE(SUM(quantity), 0) AS total_asset_units,
               SUM(CASE WHEN condition_status IN ('DAMAGED','NEEDS_REPAIR','UNDER_REPAIR','UNSERVICEABLE') THEN 1 ELSE 0 END) AS damaged_assets,
               SUM(CASE WHEN condition_status='MISSING' THEN 1 ELSE 0 END) AS missing_assets
           FROM erp_school_assets WHERE is_archived=0"""
    ).fetchone()

    inv = conn.execute(
        """SELECT
               COUNT(*) AS total_items,
               COALESCE(SUM(current_balance), 0) AS total_stock_qty,
               SUM(CASE WHEN current_balance > 0 THEN 1 ELSE 0 END) AS in_stock_items,
               SUM(CASE WHEN current_balance <= min_stock_level THEN 1 ELSE 0 END) AS low_stock_items,
               SUM(CASE WHEN current_balance <= 0 THEN 1 ELSE 0 END) AS out_of_stock_items
           FROM erp_inventory_items WHERE is_active=1"""
    ).fetchone()

    issued_units = conn.execute(
        """SELECT COALESCE(SUM(qty_issued - returned_qty), 0) FROM erp_stock_issues
           WHERE status IN ('ISSUED','PARTIAL_RETURN')"""
    ).fetchone()[0]
    issued_asset_units = conn.execute(
        "SELECT COALESCE(SUM(CASE WHEN movement_type='ISSUE' THEN qty WHEN movement_type='RETURN' THEN -qty ELSE 0 END), 0) FROM erp_asset_movements WHERE status='ACTIVE'"
    ).fetchone()[0]

    today = _today()
    maint_due = conn.execute(
        "SELECT COUNT(*) FROM erp_asset_maintenance WHERE status IN ('SCHEDULED','IN_PROGRESS') AND schedule_date <= ?",
        (today,),
    ).fetchone()[0]

    # Verification pending = active assets not verified inside any FINALISED/ARCHIVED cycle or never inspected
    ver_done_ids = {
        r[0] for r in conn.execute("SELECT DISTINCT asset_id FROM erp_asset_stocktaking WHERE verification_status='VERIFIED'").fetchall()
    }
    ver_pending = max(0, int(base["total_assets"] or 0) - len(ver_done_ids))

    pending_receipts = conn.execute("SELECT COUNT(*) FROM erp_stock_receipts WHERE status IN ('DRAFT','SUBMITTED')").fetchone()[0]
    pending_issues = conn.execute("SELECT COUNT(*) FROM erp_stock_issues WHERE status='REQUESTED'").fetchone()[0]
    pending_adj = conn.execute("SELECT COUNT(*) FROM erp_stock_adjustments WHERE status='PENDING'").fetchone()[0]
    pending_disposals = conn.execute("SELECT COUNT(*) FROM erp_asset_movements WHERE status='PROPOSED'").fetchone()[0]
    open_disc = conn.execute("SELECT COUNT(*) FROM erp_asset_discrepancies WHERE status IN ('OPEN','IN_REVIEW')").fetchone()[0]

    # Graphical charts
    cat_chart = [
        dict(r) for r in conn.execute(
            "SELECT category AS label, COUNT(*) AS count, COALESCE(SUM(quantity),0) AS units, COALESCE(SUM(purchase_value),0) AS value FROM erp_school_assets WHERE is_archived=0 GROUP BY category ORDER BY count DESC"
        ).fetchall()
    ]
    room_chart = [
        dict(r) for r in conn.execute(
            "SELECT COALESCE(NULLIF(room_number,''), NULLIF(location,''), 'General Campus') AS label, COUNT(*) AS count, COALESCE(SUM(quantity),0) AS units FROM erp_school_assets WHERE is_archived=0 GROUP BY label ORDER BY count DESC LIMIT 10"
        ).fetchall()
    ]
    cond_chart = [
        dict(r) for r in conn.execute(
            "SELECT condition_status AS label, COUNT(*) AS count FROM erp_school_assets WHERE is_archived=0 GROUP BY condition_status ORDER BY count DESC"
        ).fetchall()
    ]
    fy_chart = [
        dict(r) for r in conn.execute(
            "SELECT COALESCE(NULLIF(financial_year,''), substr(NULLIF(purchase_date,''),1,4), 'Legacy') AS label, COUNT(*) AS count, COALESCE(SUM(purchase_value),0) AS value FROM erp_school_assets WHERE is_archived=0 GROUP BY label ORDER BY label ASC"
        ).fetchall()
    ]
    stock_chart = [
        {"label": "Healthy Stock", "count": max(0, int(inv["total_items"] or 0) - int(inv["low_stock_items"] or 0))},
        {"label": "Low Stock Alert", "count": max(0, int(inv["low_stock_items"] or 0) - int(inv["out_of_stock_items"] or 0))},
        {"label": "Out of Stock", "count": int(inv["out_of_stock_items"] or 0)},
    ]

    lib = conn.execute(
        "SELECT COUNT(*) AS book_titles, COALESCE(SUM(copies_total),0) AS book_copies, COALESCE(SUM(copies_available),0) AS books_available FROM erp_library_books WHERE status='ACTIVE'"
    ).fetchone()

    return {
        "total_assets": int(base["total_assets"] or 0),
        "total_categories": int(base["total_categories"] or 0),
        "total_inventory_items": int(inv["total_items"] or 0),
        "total_stock_quantity": round(float(inv["total_stock_qty"] or 0), 2),
        "total_acquisition_value": round(float(base["total_acquisition_value"] or 0), 2),
        "available_stock": round(float(inv["total_stock_qty"] or 0), 2),
        "issued_items": round(float(issued_units or 0) + float(issued_asset_units or 0), 2),
        "low_stock_items": int(inv["low_stock_items"] or 0),
        "out_of_stock_items": int(inv["out_of_stock_items"] or 0),
        "damaged_assets": int(base["damaged_assets"] or 0),
        "missing_assets": int(base["missing_assets"] or 0),
        "verification_pending": int(ver_pending),
        "maintenance_due": int(maint_due or 0),
        "pending_receipts": int(pending_receipts or 0),
        "pending_issues": int(pending_issues or 0),
        "pending_adjustments": int(pending_adj or 0),
        "pending_disposals": int(pending_disposals or 0),
        "open_discrepancies": int(open_disc or 0),
        "library_summary": dict(lib) if lib else {"book_titles": 0, "book_copies": 0, "books_available": 0},
        "charts": {
            "category": cat_chart,
            "room": room_chart,
            "condition": cond_chart,
            "annual_acquisition": fy_chart,
            "stock_availability": stock_chart,
        },
    }


# --------------------------------------------------------------------------- Activity 1: Asset Master v2, Tagging, Docs & Import
def list_assets_v2(
    conn: sqlite3.Connection,
    *,
    category: str | None = None,
    asset_type: str | None = None,
    condition_status: str | None = None,
    location: str | None = None,
    custodian: str | None = None,
    financial_year: str | None = None,
    q: str | None = None,
    include_archived: bool = False,
    sort_by: str = "asset_code",
    sort_dir: str = "asc",
    page: int = 1,
    page_size: int = 100,
    actor_user: dict | None = None,
) -> dict:
    ensure_assets_schema(conn)
    page = max(1, int(page or 1))
    page_size = max(1, min(500, int(page_size or 100)))
    where = ["1=1"] if include_archived else ["a.is_archived = 0"]
    args = []

    if actor_user and actor_user.get("role") == "teacher":
        sp = _resolve_staff_for_user(conn, actor_user)
        tname = (actor_user.get("full_name") or "").strip()
        tid_staff = sp["id"] if sp else -1
        dept = (sp["department"] or "").strip() if sp else ""
        cond_parts = ["a.custodian_staff_id = ?"]
        cond_args = [tid_staff]
        if tname:
            cond_parts.append("LOWER(a.custodian_name) LIKE ?")
            cond_args.append(f"%{tname.lower()}%")
        if dept:
            cond_parts.append("LOWER(a.department) LIKE ?")
            cond_args.append(f"%{dept.lower()}%")
        where.append(f"({' OR '.join(cond_parts)})")
        args.extend(cond_args)

    if category:
        where.append("UPPER(a.category) = ?")
        args.append(category.strip().upper())
    if asset_type:
        where.append("UPPER(a.asset_type) = ?")
        args.append(asset_type.strip().upper())
    if condition_status:
        where.append("UPPER(a.condition_status) = ?")
        args.append(condition_status.strip().upper())
    if location:
        lp = f"%{location.strip()}%"
        where.append("(a.location LIKE ? OR a.room_number LIKE ? OR a.building LIKE ?)")
        args.extend([lp, lp, lp])
    if custodian:
        where.append("(a.custodian_name LIKE ? OR sp.full_name LIKE ?)")
        args.extend([f"%{custodian.strip()}%", f"%{custodian.strip()}%"])
    if financial_year:
        where.append("a.financial_year = ?")
        args.append(financial_year.strip())
    if q:
        pat = f"%{q.strip()}%"
        where.append("(a.asset_code LIKE ? OR a.asset_name LIKE ? OR a.serial_number LIKE ? OR a.brand LIKE ? OR a.location LIKE ? OR a.room_number LIKE ? OR a.custodian_name LIKE ? OR a.supplier_name LIKE ?)")
        args.extend([pat] * 8)

    direction = "DESC" if str(sort_dir or "").lower() == "desc" else "ASC"
    sort_map = {
        "asset_code": f"a.asset_code {direction}",
        "asset_name": f"a.asset_name {direction}",
        "purchase_date": f"COALESCE(NULLIF(a.purchase_date,''),'0000-00-00') {direction}",
        "purchase_value": f"a.purchase_value {direction}",
        "quantity": f"a.quantity {direction}",
        "condition_status": f"a.condition_status {direction}",
    }
    order_sql = sort_map.get(str(sort_by or "asset_code").lower(), f"a.asset_code {direction}")
    wsql = " AND ".join(where)

    total = conn.execute(
        f"SELECT COUNT(*) FROM erp_school_assets a LEFT JOIN erp_staff_profiles sp ON sp.id=a.custodian_staff_id WHERE {wsql}",
        args,
    ).fetchone()[0]
    offset = (page - 1) * page_size
    rows = conn.execute(
        f"""SELECT a.*,
                   COALESCE(NULLIF(a.custodian_name,''), sp.full_name, '') AS resolved_custodian,
                   COALESCE(ac.name, a.category) AS category_label,
                   (SELECT COUNT(*) FROM erp_documents d WHERE d.module_code='assets' AND d.entity_id=CAST(a.id AS TEXT) AND d.is_deleted=0) AS doc_count,
                   (SELECT COUNT(*) FROM erp_asset_maintenance m WHERE m.asset_id=a.id) AS maint_count
            FROM erp_school_assets a
            LEFT JOIN erp_staff_profiles sp ON sp.id = a.custodian_staff_id
            LEFT JOIN erp_asset_categories ac ON UPPER(ac.code) = UPPER(a.category)
            WHERE {wsql}
            ORDER BY {order_sql}
            LIMIT ? OFFSET ?""",
        args + [page_size, offset],
    ).fetchall()

    return {"items": [dict(r) for r in rows], "total": int(total), "page": page, "page_size": page_size}


def get_asset_detail(conn: sqlite3.Connection, asset_id: int) -> dict:
    ensure_assets_schema(conn)
    aid = int(asset_id)
    row = conn.execute(
        """SELECT a.*, sp.employee_code AS custodian_emp_code, sp.full_name AS custodian_staff_name,
                  COALESCE(ac.name, a.category) AS category_label, f.fund_name
           FROM erp_school_assets a
           LEFT JOIN erp_staff_profiles sp ON sp.id = a.custodian_staff_id
           LEFT JOIN erp_asset_categories ac ON UPPER(ac.code) = UPPER(a.category)
           LEFT JOIN erp_finance_funds f ON f.id = a.fund_id
           WHERE a.id=?""",
        (aid,),
    ).fetchone()
    if not row:
        raise LookupError("Asset not found.")

    movements = [
        dict(r) for r in conn.execute(
            "SELECT * FROM erp_asset_movements WHERE asset_id=? ORDER BY movement_date DESC, id DESC", (aid,)
        ).fetchall()
    ]
    verifications = [
        dict(r) for r in conn.execute(
            """SELECT s.*, c.cycle_code, c.financial_year, c.title AS cycle_title
               FROM erp_asset_stocktaking s
               LEFT JOIN erp_stocktaking_cycles c ON c.id = s.cycle_id
               WHERE s.asset_id=? ORDER BY s.audit_date DESC, s.id DESC""",
            (aid,),
        ).fetchall()
    ]
    maintenance = [
        dict(r) for r in conn.execute(
            "SELECT * FROM erp_asset_maintenance WHERE asset_id=? ORDER BY schedule_date DESC, id DESC", (aid,)
        ).fetchall()
    ]
    documents = [
        dict(r) for r in conn.execute(
            "SELECT id, entity_type AS doc_category, original_name, mime_type, size_bytes, created_at FROM erp_documents WHERE module_code='assets' AND entity_id=? AND is_deleted=0 ORDER BY id DESC",
            (str(aid),),
        ).fetchall()
    ]
    audits = [
        dict(r) for r in conn.execute(
            "SELECT actor_username, actor_role, action, summary, reason, created_at FROM erp_audit_logs WHERE entity_type IN ('school_asset','erp_school_assets') AND entity_id=? ORDER BY id DESC LIMIT 30",
            (str(aid),),
        ).fetchall()
    ]
    return {
        "asset": dict(row),
        "movements": movements,
        "verifications": verifications,
        "maintenance": maintenance,
        "documents": documents,
        "audit_trail": audits,
    }


def save_asset_v2(conn: sqlite3.Connection, data: dict, user: dict, *, asset_id: int | None = None, ip: str = "") -> dict:
    ensure_assets_schema(conn)
    b = data or {}
    asset_name = str(b.get("asset_name") or "").strip()
    if not asset_name or len(asset_name) < 2:
        raise ValueError("Asset Name is required (at least 2 characters).")

    qty = int(b.get("quantity") if b.get("quantity") not in (None, "") else 1)
    if qty < 0:
        raise ValueError("Quantity cannot be negative.")
    unit_cost = float(b.get("unit_cost") or 0)
    total_cost = float(b.get("purchase_value") or b.get("acquisition_cost") or (unit_cost * qty) or 0)
    if unit_cost < 0 or total_cost < 0:
        raise ValueError("Asset cost cannot be negative.")

    atype = str(b.get("asset_type") or "FIXED_ASSET").strip().upper()
    if atype not in VALID_ASSET_TYPES:
        raise ValueError("asset_type must be FIXED_ASSET, CONSUMABLE, or NON_CONSUMABLE.")

    cat = str(b.get("category") or "FURNITURE").strip().upper()
    cond = str(b.get("condition_status") or "GOOD").strip().upper()
    serial = str(b.get("serial_number") or "").strip()
    cust_sid = int(b["custodian_staff_id"]) if b.get("custodian_staff_id") else None
    cust_name = str(b.get("custodian_name") or "").strip()
    if cust_sid and not cust_name:
        sp = conn.execute("SELECT full_name FROM erp_staff_profiles WHERE id=?", (cust_sid,)).fetchone()
        if sp:
            cust_name = sp["full_name"]

    aid = int(asset_id) if asset_id else (int(b["id"]) if b.get("id") else None)
    existing = conn.execute("SELECT * FROM erp_school_assets WHERE id=?", (aid,)).fetchone() if aid else None
    asset_code = str(b.get("asset_code") or (existing["asset_code"] if existing else "")).strip().upper()
    if not asset_code:
        seq = conn.execute("SELECT COUNT(*) FROM erp_school_assets").fetchone()[0] + 1
        while True:
            cand = f"AST-{seq:04d}"
            if not conn.execute("SELECT 1 FROM erp_school_assets WHERE LOWER(asset_code)=LOWER(?)", (cand,)).fetchone():
                asset_code = cand
                break
            seq += 1

    # Duplicate tag / serial checks
    dup_code = conn.execute(
        "SELECT id FROM erp_school_assets WHERE LOWER(asset_code)=LOWER(?) AND (? IS NULL OR id != ?)",
        (asset_code, existing["id"] if existing else None, existing["id"] if existing else -1),
    ).fetchone()
    if dup_code:
        raise ValueError(f"Asset Tag '{asset_code}' is already registered.")
    if serial:
        dup_ser = conn.execute(
            "SELECT asset_code FROM erp_school_assets WHERE LOWER(serial_number)=LOWER(?) AND (? IS NULL OR id != ?)",
            (serial, existing["id"] if existing else None, existing["id"] if existing else -1),
        ).fetchone()
        if dup_ser:
            raise ValueError(f"Serial Number '{serial}' is already assigned to asset '{dup_ser['asset_code']}'.")

    room_no = str(b.get("room_number") or b.get("location") or "").strip()
    loc = str(b.get("location") or room_no).strip()
    pdate = str(b.get("purchase_date") or (existing["purchase_date"] if existing else _today())).strip()
    fy = str(b.get("financial_year") or (existing["financial_year"] if existing else _current_fy())).strip()
    fund_id = int(b["fund_id"]) if b.get("fund_id") else (existing["fund_id"] if existing else None)
    uname = user.get("username", "")

    if existing:
        conn.execute(
            """UPDATE erp_school_assets SET
                   asset_code=?, asset_name=?, category=?, subcategory=?, description=?, asset_type=?, unit=?,
                   serial_number=?, model_number=?, manufacturer=?, brand=?,
                   location=?, building=?, floor=?, room_number=?, department=?, custodian_staff_id=?, custodian_name=?, responsible_department=?,
                   quantity=?, purchase_date=?, receipt_date=?, po_number=?, invoice_number=?, supplier_name=?,
                   unit_cost=?, purchase_value=?, funding_source=?, grant_scheme_name=?, fund_id=?, financial_year=?, donation_details=?,
                   condition_status=?, warranty_start=?, warranty_end=?, maintenance_schedule=?, maintenance_notes=?, last_inspected_date=?,
                   updated_by=?, updated_at=CURRENT_TIMESTAMP
               WHERE id=?""",
            (
                asset_code, asset_name, cat, str(b.get("subcategory", existing["subcategory"]) or "").strip(),
                str(b.get("description", existing["description"]) or "").strip(), atype,
                str(b.get("unit", existing["unit"] or "Nos") or "Nos").strip(),
                serial, str(b.get("model_number", existing["model_number"]) or "").strip(),
                str(b.get("manufacturer", existing["manufacturer"]) or "").strip(),
                str(b.get("brand", existing["brand"]) or "").strip(),
                loc, str(b.get("building", existing["building"]) or "").strip(),
                str(b.get("floor", existing["floor"]) or "").strip(), room_no,
                str(b.get("department", existing["department"]) or "").strip(), cust_sid, cust_name,
                str(b.get("responsible_department", existing["responsible_department"]) or "").strip(),
                qty, pdate, str(b.get("receipt_date", existing["receipt_date"]) or "").strip(),
                str(b.get("po_number", existing["po_number"]) or "").strip(),
                str(b.get("invoice_number", existing["invoice_number"]) or "").strip(),
                str(b.get("supplier_name", existing["supplier_name"]) or "").strip(),
                unit_cost, total_cost,
                str(b.get("funding_source", existing["funding_source"]) or "").strip(),
                str(b.get("grant_scheme_name", existing["grant_scheme_name"]) or "").strip(),
                fund_id, fy, str(b.get("donation_details", existing["donation_details"]) or "").strip(),
                cond, str(b.get("warranty_start", existing["warranty_start"]) or "").strip(),
                str(b.get("warranty_end", existing["warranty_end"]) or "").strip(),
                str(b.get("maintenance_schedule", existing["maintenance_schedule"]) or "").strip(),
                str(b.get("maintenance_notes", existing["maintenance_notes"]) or "").strip(),
                str(b.get("last_inspected_date", existing["last_inspected_date"] or _today()) or _today()).strip(),
                uname, existing["id"],
            ),
        )
        out_id = existing["id"]
    else:
        cur = conn.execute(
            """INSERT INTO erp_school_assets (
                   asset_code, asset_name, category, subcategory, description, asset_type, unit,
                   serial_number, model_number, manufacturer, brand,
                   location, building, floor, room_number, department, custodian_staff_id, custodian_name, responsible_department,
                   quantity, purchase_date, receipt_date, po_number, invoice_number, supplier_name,
                   unit_cost, purchase_value, funding_source, grant_scheme_name, fund_id, financial_year, donation_details,
                   condition_status, warranty_start, warranty_end, maintenance_schedule, maintenance_notes, last_inspected_date,
                   created_by, updated_by
               ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                asset_code, asset_name, cat, str(b.get("subcategory") or "").strip(),
                str(b.get("description") or "").strip(), atype, str(b.get("unit") or "Nos").strip(),
                serial, str(b.get("model_number") or "").strip(), str(b.get("manufacturer") or "").strip(),
                str(b.get("brand") or "").strip(), loc, str(b.get("building") or "Main Block").strip(),
                str(b.get("floor") or "Ground Floor").strip(), room_no, str(b.get("department") or "").strip(),
                cust_sid, cust_name, str(b.get("responsible_department") or "").strip(),
                qty, pdate, str(b.get("receipt_date") or pdate).strip(),
                str(b.get("po_number") or "").strip(), str(b.get("invoice_number") or "").strip(),
                str(b.get("supplier_name") or "").strip(), unit_cost, total_cost,
                str(b.get("funding_source") or "School Fund").strip(), str(b.get("grant_scheme_name") or "").strip(),
                fund_id, fy, str(b.get("donation_details") or "").strip(),
                cond, str(b.get("warranty_start") or "").strip(), str(b.get("warranty_end") or "").strip(),
                str(b.get("maintenance_schedule") or "").strip(), str(b.get("maintenance_notes") or "").strip(),
                str(b.get("last_inspected_date") or _today()).strip(), uname, uname,
            ),
        )
        out_id = cur.lastrowid

    row = dict(conn.execute("SELECT * FROM erp_school_assets WHERE id=?", (out_id,)).fetchone())
    ef.log_audit(
        conn, user=user, module_code="office",
        action="ASSET_UPDATE" if existing else "ASSET_CREATE",
        entity_type="school_asset", entity_id=str(out_id),
        summary=f"{'Updated' if existing else 'Registered'} asset {asset_code} ({asset_name}) Qty={qty} [{cond}]",
        before=dict(existing) if existing else None, after=row, ip=ip,
    )
    conn.commit()
    return row


def archive_or_restore_asset(conn: sqlite3.Connection, asset_id: int, *, archive: bool, reason: str, user: dict, ip: str = "") -> dict:
    ensure_assets_schema(conn)
    if user.get("role") not in ("super_admin", "principal"):
        raise PermissionError("Only Principal or Super Administrator can archive or restore asset records.")
    aid = int(asset_id)
    prev = conn.execute("SELECT * FROM erp_school_assets WHERE id=?", (aid,)).fetchone()
    if not prev:
        raise LookupError("Asset not found.")
    rsn = str(reason or "").strip()
    if archive and len(rsn) < 3:
        raise ValueError("Reason (at least 3 characters) is required to archive an asset.")
    uname = user.get("username", "")
    if archive:
        conn.execute("UPDATE erp_school_assets SET is_archived=1, archived_by=?, archived_reason=?, updated_by=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (uname, rsn, uname, aid))
    else:
        conn.execute("UPDATE erp_school_assets SET is_archived=0, archived_by='', archived_reason='', updated_by=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (uname, aid))
    after = dict(conn.execute("SELECT * FROM erp_school_assets WHERE id=?", (aid,)).fetchone())
    ef.log_audit(conn, user=user, module_code="office", action="ASSET_ARCHIVE" if archive else "ASSET_RESTORE", entity_type="school_asset", entity_id=str(aid), summary=f"{'Archived' if archive else 'Restored'} asset {prev['asset_code']}", reason=rsn, before=dict(prev), after=after, ip=ip)
    conn.commit()
    return after


def upload_asset_document(conn: sqlite3.Connection, asset_id: int, filename: str, raw: bytes, doc_cat: str, user: dict, *, ip: str = "") -> dict:
    ensure_assets_schema(conn)
    aid = int(asset_id)
    asset = conn.execute("SELECT * FROM erp_school_assets WHERE id=?", (aid,)).fetchone()
    if not asset:
        raise LookupError("Asset not found.")
    dcat = str(doc_cat or "INVOICE").strip().upper()
    allowed = {".png", ".jpg", ".jpeg"} if dcat == "PHOTO" else {".pdf", ".png", ".jpg", ".jpeg", ".docx", ".xlsx"}
    orig_name, ext, mime = us.validate_file_signature(filename, raw, allowed_exts=allowed)
    sha = hashlib.sha256(raw).hexdigest()
    vroot = os.path.join(ef.vault_dir(), "assets", str(aid))
    os.makedirs(vroot, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}{ext}"
    full_path = os.path.join(vroot, stored_name)
    with open(full_path, "wb") as f:
        f.write(raw)
    rel_path = os.path.relpath(full_path, ef.vault_dir())
    cur = conn.execute(
        """INSERT INTO erp_documents (module_code, entity_type, entity_id, original_name, stored_rel_path, mime_type, size_bytes, sha256, uploaded_by)
           VALUES ('assets',?,?,?,?,?,?,?,?)""",
        (dcat, str(aid), orig_name, rel_path, mime, len(raw), sha, user["id"] if user else None),
    )
    doc_id = cur.lastrowid
    if dcat == "PHOTO":
        conn.execute("UPDATE erp_school_assets SET photo_doc_id=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (doc_id, aid))
    ef.log_audit(conn, user=user, module_code="office", action="ASSET_DOC_UPLOAD", entity_type="erp_documents", entity_id=str(doc_id), summary=f"Uploaded {dcat} '{orig_name}' for asset {asset['asset_code']}", ip=ip)
    conn.commit()
    return {"id": doc_id, "original_name": orig_name, "doc_category": dcat, "size_bytes": len(raw)}


def record_asset_maintenance(conn: sqlite3.Connection, body: dict, user: dict, *, ip: str = "") -> dict:
    ensure_assets_schema(conn)
    b = body or {}
    aid = int(b.get("asset_id") or 0)
    asset = conn.execute("SELECT * FROM erp_school_assets WHERE id=?", (aid,)).fetchone()
    if not asset:
        raise LookupError("Asset not found.")
    mtype = str(b.get("maintenance_type") or "REPAIR").strip().upper()
    if mtype not in ("PREVENTIVE", "REPAIR", "CALIBRATION", "SAFETY_CHECK"):
        raise ValueError("Invalid maintenance_type.")
    st = str(b.get("status") or "SCHEDULED").strip().upper()
    if st not in ("SCHEDULED", "IN_PROGRESS", "COMPLETED", "CANCELLED"):
        raise ValueError("Invalid maintenance status.")
    sid = _act_session_id(conn, b.get("session_id"))
    cost = float(b.get("cost") or 0)
    if cost < 0:
        raise ValueError("Maintenance cost cannot be negative.")
    cur = conn.execute(
        """INSERT INTO erp_asset_maintenance (asset_id, session_id, schedule_date, completed_date, maintenance_type, vendor_name, cost, invoice_no, status, notes, logged_by, verified_by)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            aid, sid, str(b.get("schedule_date") or _today()).strip(),
            str(b.get("completed_date") or (_today() if st == "COMPLETED" else "")).strip(),
            mtype, str(b.get("vendor_name") or "").strip(), cost,
            str(b.get("invoice_no") or "").strip(), st, str(b.get("notes") or "").strip(),
            user.get("username", ""), (user.get("username", "") if st == "COMPLETED" else ""),
        ),
    )
    if st in ("SCHEDULED", "IN_PROGRESS"):
        conn.execute("UPDATE erp_school_assets SET condition_status='UNDER_REPAIR', maintenance_notes=?, updated_by=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (str(b.get("notes") or asset["maintenance_notes"]).strip(), user.get("username", ""), aid))
    elif st == "COMPLETED":
        conn.execute("UPDATE erp_school_assets SET condition_status='GOOD', last_inspected_date=?, updated_by=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (_today(), user.get("username", ""), aid))
    row = dict(conn.execute("SELECT * FROM erp_asset_maintenance WHERE id=?", (cur.lastrowid,)).fetchone())
    ef.log_audit(conn, user=user, module_code="office", action="ASSET_MAINTENANCE", entity_type="erp_asset_maintenance", entity_id=str(row["id"]), summary=f"{mtype} ({st}) for {asset['asset_code']} Rs {cost}", after=row, ip=ip)
    conn.commit()
    return row


def get_asset_tag_print_data(conn: sqlite3.Connection, asset_id: int) -> dict:
    ensure_assets_schema(conn)
    det = get_asset_detail(conn, asset_id)
    a = det["asset"]
    return {
        "asset_id": a["id"],
        "asset_code": a["asset_code"],
        "asset_name": a["asset_name"],
        "category": a["category_label"],
        "location": f"{a.get('building') or ''} {a.get('room_number') or a.get('location') or ''}".strip(),
        "purchase_date": a.get("purchase_date") or "",
        "custodian": a.get("custodian_staff_name") or a.get("custodian_name") or "Office Store",
        "serial_number": a.get("serial_number") or "N/A",
        "school_name": "FULESHWARI GIRLS' HS SCHOOL, SIVASAGAR",
        "tag_checksum": hashlib.sha1(f"FGHS|{a['id']}|{a['asset_code']}".encode("utf-8")).hexdigest()[:10].upper(),
    }


def build_asset_template_xlsx(conn: sqlite3.Connection) -> bytes:
    wb = Workbook()
    ws = wb.add_sheet("Assets Import Template")
    st_h = wb.style(bold=True, color="FFFFFF", fill="1E3A8A", border=True, h="center")
    st_c = wb.style(border=True)
    cols = ["Asset Code", "Asset Name", "Category", "Asset Type", "Quantity", "Unit", "Location / Room", "Custodian", "Purchase Date (YYYY-MM-DD)", "Acquisition Cost", "Condition", "Serial Number", "Supplier", "Financial Year"]
    for ci, h in enumerate(cols, start=1):
        ws.set(1, ci, h, st_h)
        ws.widths[ci] = 18
    sample = ["AST-9001", "Dual Student Desk-Bench Set", "FURNITURE", "FIXED_ASSET", 20, "Set", "Classroom VI - A", "Office Store", "2026-06-15", 85000, "NEW", "", "Assam Timber Works", "2026-27"]
    for ci, v in enumerate(sample, start=1):
        ws.set(2, ci, v, st_c)
    return wb.to_bytes()


def import_assets_bulk(conn: sqlite3.Connection, raw_bytes: bytes, filename: str, *, commit: bool = False, duplicate_strategy: str = "skip", user: dict | None = None, ip: str = "") -> dict:
    ensure_assets_schema(conn)
    fn = (filename or "").lower()
    if fn.endswith(".xlsx"):
        table = admin_modules._read_xlsx_rows(raw_bytes)
    elif fn.endswith(".csv"):
        table = admin_modules._read_csv_rows(raw_bytes)
    else:
        raise ValueError("Unsupported file format. Please upload .xlsx or .csv.")
    if len(table) < 2:
        raise ValueError("Spreadsheet must contain a header row and at least one asset row.")

    headers = [admin_modules._norm_header(h) for h in table[0]]
    aliases = {
        "asset_code": {"asset_code", "asset_tag", "tag", "code"},
        "asset_name": {"asset_name", "name", "item_name"},
        "category": {"category", "asset_category"},
        "asset_type": {"asset_type", "type"},
        "quantity": {"quantity", "qty"},
        "unit": {"unit", "uom"},
        "location": {"location", "room", "location_room", "room_number"},
        "custodian_name": {"custodian", "custodian_name"},
        "purchase_date": {"purchase_date", "purchase_date_yyyy_mm_dd", "date"},
        "purchase_value": {"acquisition_cost", "cost", "purchase_value", "total_cost", "value"},
        "condition_status": {"condition", "condition_status"},
        "serial_number": {"serial_number", "serial_no", "serial"},
        "supplier_name": {"supplier", "supplier_name"},
        "financial_year": {"financial_year", "fy"},
    }
    cmap = {}
    for idx, h in enumerate(headers):
        for target, keys in aliases.items():
            if h in keys and target not in cmap:
                cmap[target] = idx
    if "asset_name" not in cmap:
        raise ValueError("Missing required column 'Asset Name'.")

    existing_codes = {r["asset_code"].strip().lower(): r["id"] for r in conn.execute("SELECT id, asset_code FROM erp_school_assets").fetchall()}
    valid_rows, duplicate_rows, invalid_rows = [], [], []
    seen = set()
    for rno, row in enumerate(table[1:], start=2):
        if not any(str(c or "").strip() for c in row):
            continue
        rec = {k: (str(row[idx] or "").strip() if idx < len(row) else "") for k, idx in cmap.items()}
        if len(rec.get("asset_name", "")) < 2:
            invalid_rows.append({"row": rno, "reason": "Asset Name missing", "data": rec})
            continue
        code = rec.get("asset_code", "").upper()
        if code and code.lower() in seen:
            duplicate_rows.append({"row": rno, "asset_code": code, "reason": "Duplicate tag in file", "data": rec})
            continue
        if code:
            seen.add(code.lower())
        if code and code.lower() in existing_codes:
            duplicate_rows.append({"row": rno, "asset_code": code, "existing_id": existing_codes[code.lower()], "reason": "Asset tag already exists", "data": rec})
            continue
        valid_rows.append({"row": rno, "data": rec})

    summary = {"valid": len(valid_rows), "duplicates": len(duplicate_rows), "invalid": len(invalid_rows)}
    if not commit:
        return {"committed": False, "summary": summary, "valid_preview": valid_rows[:25], "duplicate_rows": duplicate_rows[:25], "invalid_rows": invalid_rows[:25]}

    ins, upd = 0, 0
    actor = user or {"username": "import", "role": "office"}
    for v in valid_rows:
        save_asset_v2(conn, v["data"], actor, ip=ip)
        ins += 1
    if duplicate_strategy == "update":
        for d in duplicate_rows:
            if d.get("existing_id"):
                save_asset_v2(conn, d["data"], actor, asset_id=int(d["existing_id"]), ip=ip)
                upd += 1
    ef.log_audit(conn, user=actor, module_code="office", action="ASSET_BULK_IMPORT", entity_type="school_asset", entity_id="bulk", summary=f"Asset bulk import ({ins} inserted, {upd} updated)", ip=ip)
    conn.commit()
    return {"committed": True, "summary": summary, "inserted": ins, "updated": upd}


# --------------------------------------------------------------------------- Activity 3: Specialised Inventories & Room-Wise Inventory
def get_specialised_inventory(conn: sqlite3.Connection, *, domain: str = "ALL", room: str | None = None) -> dict:
    ensure_assets_schema(conn)
    dom = str(domain or "ALL").strip().upper()
    domain_cats = {
        "FURNITURE": ("FURNITURE",),
        "ICT": ("ICT_LAB", "ICT"),
        "LAB": ("SCIENCE_LAB", "MATH_LAB", "VOCATIONAL_LAB", "LAB"),
        "LIBRARY": ("LIBRARY_FIXTURE", "LIBRARY"),
        "SPORTS": ("SPORTS",),
    }
    where = ["a.is_archived = 0"]
    args = []
    if dom in domain_cats:
        cats = domain_cats[dom]
        ph = ",".join("?" for _ in cats)
        where.append(f"UPPER(a.category) IN ({ph})")
        args.extend(cats)
    if room:
        rp = f"%{room.strip()}%"
        where.append("(a.room_number LIKE ? OR a.location LIKE ?)")
        args.extend([rp, rp])

    items = [
        dict(r)
        for r in conn.execute(
            f"""SELECT a.*, COALESCE(NULLIF(a.custodian_name,''), sp.full_name, '') AS resolved_custodian,
                       COALESCE(ac.name, a.category) AS category_label
                FROM erp_school_assets a
                LEFT JOIN erp_staff_profiles sp ON sp.id=a.custodian_staff_id
                LEFT JOIN erp_asset_categories ac ON UPPER(ac.code)=UPPER(a.category)
                WHERE {' AND '.join(where)}
                ORDER BY a.room_number, a.asset_code""",
            args,
        ).fetchall()
    ]

    # Room-wise grouping + Stock items issued to rooms
    rooms_map = {}
    for loc in conn.execute("SELECT * FROM erp_asset_locations WHERE is_active=1 ORDER BY room_name").fetchall():
        rk = loc["room_name"]
        rooms_map[rk] = {
            "room_code": loc["room_code"],
            "room_name": rk,
            "building": loc["building"],
            "floor": loc["floor"],
            "room_type": loc["room_type"],
            "department": loc["department"],
            "incharge": loc["incharge_name"],
            "assets": [],
            "total_units": 0,
            "total_value": 0.0,
        }
    for it in items:
        rk = (it.get("room_number") or it.get("location") or "General Campus").strip() or "General Campus"
        grp = rooms_map.setdefault(rk, {
            "room_code": "",
            "room_name": rk,
            "building": it.get("building") or "",
            "floor": it.get("floor") or "",
            "room_type": "CUSTOM",
            "department": it.get("department") or "",
            "incharge": it.get("resolved_custodian") or "",
            "assets": [],
            "total_units": 0,
            "total_value": 0.0,
        })
        grp["assets"].append(it)
        grp["total_units"] += int(it.get("quantity") or 0)
        grp["total_value"] += float(it.get("purchase_value") or 0)

    lib_integration = None
    if dom in ("LIBRARY", "ALL"):
        lib = conn.execute(
            """SELECT COUNT(*) AS book_titles,
                      COALESCE(SUM(copies_total),0) AS copies_total,
                      COALESCE(SUM(copies_available),0) AS copies_available,
                      COALESCE(SUM(price * copies_total),0) AS catalog_value
               FROM erp_library_books WHERE status='ACTIVE'"""
        ).fetchone()
        issued_books = conn.execute("SELECT COUNT(*) FROM erp_library_issues WHERE status='ISSUED'").fetchone()[0]
        lib_integration = {**(dict(lib) if lib else {}), "books_currently_issued": int(issued_books or 0)}

    return {
        "domain": dom,
        "items": items,
        "rooms": list(rooms_map.values()),
        "library_integration": lib_integration,
    }


def get_teacher_assigned_assets_and_requests(conn: sqlite3.Connection, user: dict) -> dict:
    """Scoped self-service view for Teachers: room/custodian assets & stock issue requests."""
    ensure_assets_schema(conn)
    assets_res = list_assets_v2(conn, actor_user=user, page=1, page_size=200)
    sp = _resolve_staff_for_user(conn, user)
    uname = user.get("username", "")
    sid = sp["id"] if sp else -1
    issues = [
        dict(r)
        for r in conn.execute(
            """SELECT si.*, ii.item_code, ii.item_name, ii.unit
               FROM erp_stock_issues si
               JOIN erp_inventory_items ii ON ii.id = si.item_id
               WHERE si.requested_by=? OR si.custodian_staff_id=?
               ORDER BY si.id DESC LIMIT 60""",
            (uname, sid),
        ).fetchall()
    ]
    avail_items = [
        dict(r) for r in conn.execute("SELECT id, item_code, item_name, category, unit, current_balance FROM erp_inventory_items WHERE is_active=1 AND current_balance > 0 ORDER BY item_name").fetchall()
    ]
    return {"assets": assets_res["items"], "issue_requests": issues, "available_items": avail_items}


def acknowledge_assigned_item(conn: sqlite3.Connection, *, kind: str, target_id: int, note: str, user: dict, ip: str = "") -> dict:
    ensure_assets_schema(conn)
    tid = int(target_id)
    uname = user.get("username", "")
    txt = str(note or "Acknowledged receipt in good condition").strip()
    if kind == "issue":
        row = conn.execute("SELECT * FROM erp_stock_issues WHERE id=?", (tid,)).fetchone()
        if not row:
            raise LookupError("Stock issue voucher not found.")
        conn.execute("UPDATE erp_stock_issues SET acknowledgement_note=? WHERE id=?", (f"{txt} [{uname} on {_today()}]", tid))
        ef.log_audit(conn, user=user, module_code="office", action="STOCK_ISSUE_ACK", entity_type="erp_stock_issues", entity_id=str(tid), summary=f"Acknowledged voucher {row['voucher_no']}", ip=ip)
        conn.commit()
        return dict(conn.execute("SELECT * FROM erp_stock_issues WHERE id=?", (tid,)).fetchone())
    else:
        asset = conn.execute("SELECT * FROM erp_school_assets WHERE id=?", (tid,)).fetchone()
        if not asset:
            raise LookupError("Asset not found.")
        ef.log_audit(conn, user=user, module_code="office", action="ASSET_ACK", entity_type="school_asset", entity_id=str(tid), summary=f"Custodian {uname} acknowledged asset {asset['asset_code']}", reason=txt, ip=ip)
        conn.commit()
        return {"ok": True, "asset_code": asset["asset_code"], "acknowledged_by": uname, "note": txt}
