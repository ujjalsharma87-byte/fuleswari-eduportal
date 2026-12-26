"""PM POSHAN Module v2 (Stage 1): Migration 029, Config, 14-KPI Dashboard & Daily Meal/Attendance Workflow."""

import datetime
import json
import re
import sqlite3

import admin_modules
from xlsx_writer import Workbook
from . import admin_ops as ops
from . import documents_core as dc
from . import foundation as ef

STOCK_CATEGORIES = [
    ("RICE", "Rice (Food Grain)"),
    ("PULSES_DAL", "Pulses / Dal"),
    ("OIL", "Cooking Oil"),
    ("SALT", "Salt"),
    ("VEGETABLES", "Vegetables & Greens"),
    ("SPICES", "Spices & Condiments"),
    ("OTHER_INGREDIENT", "Other Approved Ingredients"),
    ("FUEL", "Fuel / LPG / Cooking Materials"),
    ("KITCHEN_CONSUMABLE", "Kitchen Consumables"),
]
VALID_STOCK_CATS = {c for c, _ in STOCK_CATEGORIES}

PM_FUND_CATEGORIES = [
    ("OPENING_FUND", "Opening Fund Balance", "IN"),
    ("GRANT_RECEIVED", "PM POSHAN Grant Received", "IN"),
    ("COOKING_COST", "Cooking Cost", "OUT"),
    ("CCH_HONORARIUM", "Cook-Cum-Helper Honorarium", "OUT"),
    ("TRANSPORTATION", "Food Grain Transportation", "OUT"),
    ("PURCHASE_EXPENSE", "Market / Ingredient Purchase", "OUT"),
    ("KITCHEN_UTENSIL", "Kitchen Devices & Utensils", "OUT"),
    ("MME_EXPENSE", "Management, Monitoring & Evaluation (MME)", "OUT"),
    ("REFUND", "Grant Refund / Surrender", "OUT"),
    ("OTHER_EXPENSE", "Other Approved Component", "OUT"),
]


def _today() -> str:
    return datetime.date.today().isoformat()


def _now_ts() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def _current_fy() -> str:
    t = datetime.date.today()
    y = t.year if t.month >= 4 else t.year - 1
    return f"{y}-{str(y + 1)[-2:]}"


def _ensure_col(conn: sqlite3.Connection, table: str, col: str, ddl: str) -> None:
    cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if col not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")


def _rebuild_fund_ledger_if_needed(conn: sqlite3.Connection) -> None:
    row = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='erp_pm_fund_ledger'").fetchone()
    if not row or not row[0]:
        return
    if "'TRANSPORTATION'" not in row[0]:
        conn.executescript("""
            CREATE TABLE erp_pm_fund_ledger__new (
                id INTEGER PRIMARY KEY,
                session_id INTEGER NOT NULL REFERENCES academic_sessions(id) ON DELETE CASCADE,
                entry_date TEXT NOT NULL,
                voucher_no TEXT NOT NULL,
                entry_direction TEXT NOT NULL CHECK (entry_direction IN ('IN','OUT')),
                fund_head TEXT NOT NULL CHECK (
                    fund_head IN (
                        'OPENING_FUND','GRANT_RECEIVED','COOKING_COST','PURCHASE_EXPENSE',
                        'CCH_HONORARIUM','TRANSPORTATION','KITCHEN_UTENSIL','MME_EXPENSE',
                        'REFUND','OTHER_EXPENSE'
                    )
                ),
                amount REAL NOT NULL CHECK (amount > 0),
                party_vendor TEXT DEFAULT '',
                bill_no TEXT DEFAULT '',
                remarks TEXT DEFAULT '',
                stock_ledger_id INTEGER REFERENCES erp_pm_stock_ledger(id) ON DELETE SET NULL,
                created_by TEXT DEFAULT '',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(session_id, voucher_no)
            );
            INSERT INTO erp_pm_fund_ledger__new
                (id, session_id, entry_date, voucher_no, entry_direction, fund_head, amount, party_vendor, bill_no, remarks, stock_ledger_id, created_by, created_at)
            SELECT id, session_id, entry_date, voucher_no, entry_direction, fund_head, amount, party_vendor, bill_no, remarks, stock_ledger_id, created_by, created_at
            FROM erp_pm_fund_ledger;
            DROP TABLE erp_pm_fund_ledger;
            ALTER TABLE erp_pm_fund_ledger__new RENAME TO erp_pm_fund_ledger;
        """)


def _rebuild_stock_ledger_if_needed(conn: sqlite3.Connection) -> None:
    row = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='erp_pm_stock_ledger'").fetchone()
    if not row or not row[0]:
        return
    if "'REVERSAL'" not in row[0]:
        conn.executescript("""
            CREATE TABLE erp_pm_stock_ledger__new2 (
                id INTEGER PRIMARY KEY,
                session_id INTEGER NOT NULL REFERENCES academic_sessions(id) ON DELETE CASCADE,
                entry_date TEXT NOT NULL,
                item_name TEXT NOT NULL,
                entry_type TEXT NOT NULL CHECK (entry_type IN ('OPENING','PURCHASE','ISSUE','CONSUMPTION','ADJUSTMENT','REVERSAL')),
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
            INSERT INTO erp_pm_stock_ledger__new2
                (id, session_id, entry_date, item_name, entry_type, qty_in, qty_out, unit, unit_cost, total_cost, vendor_or_ref, vendor_name, bill_no, bill_date, meal_id, remarks, entered_by, created_at)
            SELECT id, session_id, entry_date, item_name, entry_type, qty_in, qty_out, unit, unit_cost, total_cost, vendor_or_ref, vendor_name, bill_no, bill_date, meal_id, remarks, entered_by, created_at
            FROM erp_pm_stock_ledger;
            DROP TABLE erp_pm_stock_ledger;
            ALTER TABLE erp_pm_stock_ledger__new2 RENAME TO erp_pm_stock_ledger;
            CREATE INDEX IF NOT EXISTS idx_pm_stock_item ON erp_pm_stock_ledger(item_name, entry_date);
        """)


def ensure_pm_poshan_v2_schema(conn: sqlite3.Connection) -> None:
    """Apply idempotent migration 029_pm_poshan_v2 preserving all existing PM POSHAN data."""
    ops.ensure_admin_ops_schema(conn)
    if not conn.execute("SELECT 1 FROM schema_migrations WHERE version='029_pm_poshan_v2'").fetchone():
        fk_prev = conn.execute("PRAGMA foreign_keys").fetchone()[0]
        conn.execute("PRAGMA foreign_keys = 0")
        try:
            _rebuild_fund_ledger_if_needed(conn)
            _rebuild_stock_ledger_if_needed(conn)

            # Extend erp_pm_norms
            for c, d in (
                ("item_code", "TEXT DEFAULT ''"),
                ("stock_category", "TEXT DEFAULT 'OTHER_INGREDIENT'"),
                ("store_location", "TEXT DEFAULT 'MDM Main Store'"),
                ("item_type", "TEXT DEFAULT 'INGREDIENT'"),
            ):
                _ensure_col(conn, "erp_pm_norms", c, d)

            # Extend erp_pm_menus
            for c, d in (
                ("meal_category", "TEXT DEFAULT 'HOT_COOKED'"),
                ("ingredient_notes", "TEXT DEFAULT ''"),
                ("applicable_classes", "TEXT DEFAULT 'Class VI - VIII'"),
                ("effective_date", "TEXT DEFAULT ''"),
                ("session_id", "INTEGER"),
            ):
                _ensure_col(conn, "erp_pm_menus", c, d)

            # Extend erp_pm_daily_meals
            for c, d in (
                ("day_of_week", "TEXT DEFAULT ''"),
                ("total_enrolled", "INTEGER NOT NULL DEFAULT 0"),
                ("boys_present", "INTEGER NOT NULL DEFAULT 0"),
                ("girls_present", "INTEGER NOT NULL DEFAULT 0"),
                ("students_present", "INTEGER NOT NULL DEFAULT 0"),
                ("students_not_availed", "INTEGER NOT NULL DEFAULT 0"),
                ("meals_prepared", "INTEGER NOT NULL DEFAULT 0"),
                ("meal_type", "TEXT DEFAULT 'LUNCH'"),
                ("food_prepared", "TEXT DEFAULT ''"),
                ("cook_helper_details", "TEXT DEFAULT ''"),
                ("prep_start_time", "TEXT DEFAULT '09:30'"),
                ("serving_time", "TEXT DEFAULT '12:30'"),
                ("meal_quality", "TEXT DEFAULT 'GOOD'"),
                ("hygiene_status", "TEXT DEFAULT 'CLEAN'"),
                ("water_availability", "TEXT DEFAULT 'ADEQUATE'"),
                ("verification_status", "TEXT DEFAULT 'DRAFT'"),
                ("verified_by", "TEXT DEFAULT ''"),
                ("verified_at", "TEXT DEFAULT ''"),
                ("approved_by", "TEXT DEFAULT ''"),
                ("approved_at", "TEXT DEFAULT ''"),
                ("review_remarks", "TEXT DEFAULT ''"),
                ("shift_code", "TEXT DEFAULT 'MAIN'"),
            ):
                _ensure_col(conn, "erp_pm_daily_meals", c, d)

            # Extend erp_pm_stock_ledger
            for c, d in (
                ("voucher_no", "TEXT DEFAULT ''"),
                ("stock_category", "TEXT DEFAULT 'OTHER_INGREDIENT'"),
                ("challan_no", "TEXT DEFAULT ''"),
                ("delivery_ref", "TEXT DEFAULT ''"),
                ("store_location", "TEXT DEFAULT 'MDM Main Store'"),
                ("received_by", "TEXT DEFAULT ''"),
                ("verified_by", "TEXT DEFAULT ''"),
                ("issued_by", "TEXT DEFAULT ''"),
                ("authorised_by", "TEXT DEFAULT ''"),
                ("purpose", "TEXT DEFAULT ''"),
                ("meal_date", "TEXT DEFAULT ''"),
                ("tx_status", "TEXT DEFAULT 'CONFIRMED'"),
                ("reversed_entry_id", "INTEGER"),
            ):
                _ensure_col(conn, "erp_pm_stock_ledger", c, d)

            # Extend erp_pm_fund_ledger
            for c, d in (
                ("financial_year", "TEXT DEFAULT ''"),
                ("scheme_component", "TEXT DEFAULT 'Cooking Cost'"),
                ("sanction_order_no", "TEXT DEFAULT ''"),
                ("sanction_date", "TEXT DEFAULT ''"),
                ("payment_ref", "TEXT DEFAULT ''"),
                ("bank_ref", "TEXT DEFAULT ''"),
                ("bill_date", "TEXT DEFAULT ''"),
                ("supporting_doc_id", "INTEGER"),
                ("approval_status", "TEXT DEFAULT 'APPROVED'"),
                ("verified_by", "TEXT DEFAULT ''"),
                ("approved_by", "TEXT DEFAULT ''"),
                ("approved_at", "TEXT DEFAULT ''"),
                ("approval_remarks", "TEXT DEFAULT ''"),
            ):
                _ensure_col(conn, "erp_pm_fund_ledger", c, d)

            conn.executescript("""
                CREATE TABLE IF NOT EXISTS erp_pm_stock_adjustments (
                    id INTEGER PRIMARY KEY,
                    session_id INTEGER REFERENCES academic_sessions(id) ON DELETE CASCADE,
                    adj_date TEXT NOT NULL,
                    item_name TEXT NOT NULL,
                    adj_type TEXT NOT NULL CHECK (adj_type IN ('SHORTAGE','EXCESS','SPOILAGE','REVERSAL')),
                    qty_delta REAL NOT NULL,
                    unit TEXT DEFAULT 'kg',
                    ref_ledger_id INTEGER REFERENCES erp_pm_stock_ledger(id) ON DELETE SET NULL,
                    reason TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING','APPROVED','REJECTED')),
                    requested_by TEXT DEFAULT '',
                    approved_by TEXT DEFAULT '',
                    approval_remarks TEXT DEFAULT '',
                    approved_at TEXT DEFAULT '',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS erp_pm_foodgrain_allocations (
                    id INTEGER PRIMARY KEY,
                    session_id INTEGER REFERENCES academic_sessions(id) ON DELETE CASCADE,
                    financial_year TEXT NOT NULL,
                    allocation_period TEXT NOT NULL,
                    item_name TEXT NOT NULL DEFAULT 'Rice',
                    opening_balance_kg REAL NOT NULL DEFAULT 0,
                    allocated_qty_kg REAL NOT NULL DEFAULT 0,
                    received_qty_kg REAL NOT NULL DEFAULT 0,
                    distribution_agency TEXT DEFAULT 'FCI / State Civil Supplies',
                    challan_no TEXT DEFAULT '',
                    receipt_date TEXT DEFAULT '',
                    remarks TEXT DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('DRAFT','ACTIVE','CLOSED')),
                    entered_by TEXT DEFAULT '',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS erp_pm_cch_staff (
                    id INTEGER PRIMARY KEY,
                    staff_code TEXT NOT NULL UNIQUE,
                    full_name TEXT NOT NULL,
                    designation TEXT NOT NULL DEFAULT 'Cook-Cum-Helper',
                    phone TEXT DEFAULT '',
                    joining_date TEXT DEFAULT '',
                    monthly_honorarium REAL NOT NULL DEFAULT 1000,
                    is_active INTEGER NOT NULL DEFAULT 1,
                    remarks TEXT DEFAULT '',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS erp_pm_cch_attendance (
                    id INTEGER PRIMARY KEY,
                    cch_id INTEGER NOT NULL REFERENCES erp_pm_cch_staff(id) ON DELETE CASCADE,
                    month_key TEXT NOT NULL,
                    working_days INTEGER NOT NULL DEFAULT 0 CHECK (working_days >= 0),
                    days_present INTEGER NOT NULL DEFAULT 0 CHECK (days_present >= 0),
                    honorarium_due REAL NOT NULL DEFAULT 0,
                    honorarium_paid REAL NOT NULL DEFAULT 0,
                    payment_status TEXT NOT NULL DEFAULT 'PENDING' CHECK (payment_status IN ('PENDING','SUBMITTED','PAID')),
                    payment_ref TEXT DEFAULT '',
                    remarks TEXT DEFAULT '',
                    updated_by TEXT DEFAULT '',
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(cch_id, month_key)
                );

                CREATE TABLE IF NOT EXISTS erp_pm_stock_receipts (
                    id INTEGER PRIMARY KEY,
                    session_id INTEGER REFERENCES academic_sessions(id) ON DELETE CASCADE,
                    voucher_no TEXT NOT NULL UNIQUE,
                    receipt_date TEXT NOT NULL,
                    financial_year TEXT DEFAULT '',
                    stock_category TEXT NOT NULL DEFAULT 'OTHER_INGREDIENT',
                    item_name TEXT NOT NULL,
                    item_code TEXT DEFAULT '',
                    qty_received REAL NOT NULL CHECK (qty_received > 0),
                    unit TEXT NOT NULL DEFAULT 'kg',
                    unit_rate REAL NOT NULL DEFAULT 0 CHECK (unit_rate >= 0),
                    total_amount REAL NOT NULL DEFAULT 0 CHECK (total_amount >= 0),
                    challan_no TEXT DEFAULT '',
                    bill_no TEXT DEFAULT '',
                    bill_date TEXT DEFAULT '',
                    vendor_name TEXT DEFAULT '',
                    store_location TEXT DEFAULT 'MDM Main Store',
                    remarks TEXT DEFAULT '',
                    supporting_doc_id INTEGER,
                    status TEXT NOT NULL DEFAULT 'DRAFT' CHECK (status IN ('DRAFT','CONFIRMED','CANCELLED')),
                    ledger_id INTEGER REFERENCES erp_pm_stock_ledger(id) ON DELETE SET NULL,
                    entered_by TEXT DEFAULT '',
                    confirmed_by TEXT DEFAULT '',
                    confirmed_at TEXT DEFAULT '',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS erp_pm_config (
                    config_key TEXT PRIMARY KEY,
                    config_value TEXT NOT NULL DEFAULT '',
                    updated_by TEXT DEFAULT '',
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
            """)

            # Categorize default norms safely without altering gram norms
            cat_defaults = [
                ("Rice", "PM-GR-01", "RICE", "GRAIN"),
                ("Dal / Pulses", "PM-IG-02", "PULSES_DAL", "INGREDIENT"),
                ("Edible Oil", "PM-IG-03", "OIL", "INGREDIENT"),
                ("Vegetables & Condiments", "PM-IG-04", "VEGETABLES", "INGREDIENT"),
                ("Salt & Fuel/Gas", "PM-FL-05", "SALT", "INGREDIENT"),
            ]
            for iname, icode, scat, itp in cat_defaults:
                conn.execute(
                    "UPDATE erp_pm_norms SET item_code=?, stock_category=?, item_type=? WHERE item_name=? AND COALESCE(item_code,'')=''",
                    (icode, scat, itp, iname),
                )

            # Seed default configurable PM POSHAN settings
            cfg_defaults = [
                ("coverage_denominator", "PRESENT"),
                ("coverage_formula_label", "(Students Availed Meal / Students Present) x 100"),
                ("q1_months", "04,05,06"),
                ("q2_months", "07,08,09"),
                ("q3_months", "10,11,12"),
                ("q4_months", "01,02,03"),
                ("unusual_ratio_warn_pct", "105"),
            ]
            for ck, cv in cfg_defaults:
                conn.execute("INSERT OR IGNORE INTO erp_pm_config (config_key, config_value, updated_by) VALUES (?, ?, 'system')", (ck, cv))

            conn.execute("INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)", ("029_pm_poshan_v2",))
        finally:
            conn.execute(f"PRAGMA foreign_keys = {int(fk_prev)}")
        conn.commit()


def get_pm_config(conn: sqlite3.Connection) -> dict:
    ensure_pm_poshan_v2_schema(conn)
    out = {r["config_key"]: r["config_value"] for r in conn.execute("SELECT config_key, config_value FROM erp_pm_config").fetchall()}
    return out


def save_pm_config(conn: sqlite3.Connection, data: dict, user: dict, *, ip: str = "") -> dict:
    ensure_pm_poshan_v2_schema(conn)
    if user.get("role") not in ("super_admin", "principal"):
        raise PermissionError("Only Principal or Super Administrator can modify PM POSHAN reporting configuration.")
    b = data or {}
    allowed = ("coverage_denominator", "coverage_formula_label", "q1_months", "q2_months", "q3_months", "q4_months", "unusual_ratio_warn_pct")
    for k in allowed:
        if k in b and b[k] is not None:
            v = str(b[k]).strip()
            if k == "coverage_denominator" and v.upper() not in ("PRESENT", "ENROLLED"):
                raise ValueError("coverage_denominator must be PRESENT or ENROLLED.")
            conn.execute(
                "INSERT INTO erp_pm_config (config_key, config_value, updated_by, updated_at) VALUES (?,?,?,CURRENT_TIMESTAMP) ON CONFLICT(config_key) DO UPDATE SET config_value=excluded.config_value, updated_by=excluded.updated_by, updated_at=CURRENT_TIMESTAMP",
                (k, v.upper() if k == "coverage_denominator" else v, user.get("username", "")),
            )
    after = get_pm_config(conn)
    ef.log_audit(conn, user=user, module_code="pm_poshan", action="PM_CONFIG_UPDATE", entity_type="erp_pm_config", entity_id="pm_poshan", summary="Updated PM POSHAN coverage / quarter settings", after=after, ip=ip)
    conn.commit()
    return after


def compute_pm_coverage(availed: int, present: int, enrolled: int = 0, cfg: dict | None = None) -> dict:
    cfg = cfg or {}
    denom_mode = (cfg.get("coverage_denominator") or "PRESENT").upper()
    denom = present if denom_mode == "PRESENT" else enrolled
    pct = round((float(availed) / float(denom)) * 100.0, 2) if denom > 0 else 0.0
    formula_txt = f"({availed} / {denom} {denom_mode.title()}) x 100 = {pct}%" if denom > 0 else f"Denominator ({denom_mode.title()}) is 0 -> 0%"
    lbl = cfg.get("coverage_formula_label") or "(Students Availed Meal / Students Present) x 100"
    return {
        "numerator": int(availed),
        "denominator": int(denom),
        "denominator_type": denom_mode,
        "percentage": pct,
        "coverage_pct": pct,
        "formula_label": lbl,
        "definition": lbl,
        "computed_note": formula_txt,
    }


def _active_quarter(conn: sqlite3.Connection, cfg: dict, ref_date: str | None = None) -> tuple[str, list[str]]:
    m = (ref_date or _today())[5:7]
    for q in ("Q1", "Q2", "Q3", "Q4"):
        months = [x.strip() for x in (cfg.get(f"{q.lower()}_months") or "").split(",") if x.strip()]
        if m in months:
            return q, months
    return "Q3", ["10", "11", "12"]


# --------------------------------------------------------------------------- Dashboard (14 Live KPIs)
def get_pm_poshan_v2_dashboard(
    conn: sqlite3.Connection,
    *,
    session_id=None,
    financial_year: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    month: str | None = None,
) -> dict:
    ensure_pm_poshan_v2_schema(conn)
    base = ops.get_pm_dashboard(conn, session_id=session_id, date_from=date_from, date_to=date_to, month=month)
    sid = base["session_id"]
    cfg = get_pm_config(conn)
    fy = str(financial_year or _current_fy()).strip()

    enrolled = conn.execute(
        "SELECT COUNT(*) FROM erp_student_enrolments WHERE session_id=? AND enrolment_status='ACTIVE'",
        (sid,),
    ).fetchone()[0]

    today_s = _today()
    today_meal = conn.execute("SELECT * FROM erp_pm_daily_meals WHERE session_id=? AND meal_date=? ORDER BY id DESC LIMIT 1", (sid, today_s)).fetchone()
    latest_meal = today_meal or (base["meals"][0] if base["meals"] else None)

    present_today = int((today_meal["students_present"] or today_meal["enrolled_present"]) if today_meal else (latest_meal["students_present"] or latest_meal["enrolled_present"] if latest_meal else 0))
    availed_today = int(today_meal["meals_served"] if today_meal else (latest_meal["meals_served"] if latest_meal else 0))
    cov = compute_pm_coverage(availed_today, present_today, enrolled, cfg)

    # Food grain vs Cooking ingredient stock
    norm_types = {r["item_name"]: (r["item_type"] or ("GRAIN" if "rice" in r["item_name"].lower() else "INGREDIENT"), r["stock_category"] or "OTHER_INGREDIENT", r["item_code"] or "") for r in base["norms"]}
    grain_stock = 0.0
    ing_stock = 0.0
    for b in base["balances"]:
        itp, scat, icode = norm_types.get(b["item_name"], ("GRAIN" if "rice" in b["item_name"].lower() else "INGREDIENT", "OTHER_INGREDIENT", ""))
        b["item_type"] = itp
        b["stock_category"] = scat
        b["item_code"] = icode
        bal = float(b.get("closing_balance") or 0)
        if itp == "GRAIN":
            grain_stock += bal
        else:
            ing_stock += bal

    # Fund math respecting APPROVED expenditure
    f_rows = conn.execute("SELECT * FROM erp_pm_fund_ledger WHERE session_id=?", (sid,)).fetchall()
    open_f = sum(float(r["amount"]) for r in f_rows if r["fund_head"] == "OPENING_FUND" and (r["approval_status"] or "APPROVED") == "APPROVED")
    rec_f = sum(float(r["amount"]) for r in f_rows if r["entry_direction"] == "IN" and r["fund_head"] != "OPENING_FUND" and (r["approval_status"] or "APPROVED") == "APPROVED")
    exp_f = sum(float(r["amount"]) for r in f_rows if r["entry_direction"] == "OUT" and r["fund_head"] != "REFUND" and (r["approval_status"] or "APPROVED") == "APPROVED")
    ref_f = sum(float(r["amount"]) for r in f_rows if r["fund_head"] == "REFUND" and (r["approval_status"] or "APPROVED") == "APPROVED")
    avail_fund = round(open_f + rec_f - exp_f - ref_f, 2)

    pending_daily = conn.execute("SELECT COUNT(*) FROM erp_pm_daily_meals WHERE session_id=? AND COALESCE(verification_status,'DRAFT') IN ('DRAFT','SUBMITTED','RETURNED')", (sid,)).fetchone()[0]
    pending_adj = conn.execute("SELECT COUNT(*) FROM erp_pm_stock_adjustments WHERE status='PENDING'").fetchone()[0]
    pending_fund = conn.execute("SELECT COUNT(*) FROM erp_pm_fund_ledger WHERE session_id=? AND approval_status IN ('DRAFT','SUBMITTED')", (sid,)).fetchone()[0]

    sel_month = (month or today_s[:7])
    lk = conn.execute("SELECT status, is_locked FROM erp_pm_monthly_locks WHERE session_id=? AND month_key=?", (sid, sel_month)).fetchone()
    m_status = f"{lk['status']} ({'Locked' if lk['is_locked'] else 'Open'})" if lk else "DRAFT"

    q_name, q_months = _active_quarter(conn, cfg, today_s)
    q_locks = conn.execute("SELECT month_key, status FROM erp_pm_monthly_locks WHERE session_id=?", (sid,)).fetchall()
    q_lk_map = {r["month_key"][5:7]: r["status"] for r in q_locks}
    q_done = sum(1 for mm in q_months if q_lk_map.get(mm) == "APPROVED")
    q_status = f"{q_name}: {q_done}/{len(q_months)} Approved"

    recent_rcpts = [dict(r) for r in conn.execute("SELECT * FROM erp_pm_stock_ledger WHERE session_id=? AND entry_type IN ('OPENING','PURCHASE') ORDER BY id DESC LIMIT 6", (sid,)).fetchall()]
    recent_iss = [dict(r) for r in conn.execute("SELECT * FROM erp_pm_stock_ledger WHERE session_id=? AND entry_type IN ('ISSUE','CONSUMPTION') ORDER BY id DESC LIMIT 6", (sid,)).fetchall()]

    return {
        **base,
        "financial_year": fy,
        "config": cfg,
        "coverage": cov,
        "kpis": {
            "total_enrolled_students": int(enrolled),
            "students_present_today": int(present_today),
            "students_availed_today": int(availed_today),
            "total_meals_served": int(base["summary"]["total_meals"]),
            "daily_coverage_pct": cov["percentage"],
            "current_food_grain_stock": round(grain_stock, 2),
            "current_ingredient_stock": round(ing_stock, 2),
            "low_stock_items": int(base["summary"]["low_stock_items"]),
            "total_fund_received": round(open_f + rec_f, 2),
            "total_expenditure": round(exp_f, 2),
            "available_fund_balance": avail_fund,
            "pending_daily_entries": int(pending_daily),
            "pending_approvals": int(pending_daily + pending_adj + pending_fund),
            "monthly_report_status": m_status,
            "quarterly_report_status": q_status,
        },
        "recent_receipts": recent_rcpts,
        "recent_issues": recent_iss,
        "stock_categories": [{"code": c, "label": l} for c, l in STOCK_CATEGORIES],
        "fund_categories": [{"code": c, "label": l, "dir": d} for c, l, d in PM_FUND_CATEGORIES],
    }


# --------------------------------------------------------------------------- Activity 1: Daily Meal & Attendance v2
def list_pm_daily_entries_v2(
    conn: sqlite3.Connection,
    *,
    session_id=None,
    date_from: str | None = None,
    date_to: str | None = None,
    status: str | None = None,
) -> list[dict]:
    ensure_pm_poshan_v2_schema(conn)
    sid = ops._active_session_id(conn, session_id)
    where = ["session_id = ?"]
    args: list = [sid]
    if date_from:
        where.append("meal_date >= ?")
        args.append(date_from.strip())
    if date_to:
        where.append("meal_date <= ?")
        args.append(date_to.strip())
    if status:
        where.append("UPPER(COALESCE(verification_status,'DRAFT')) = ?")
        args.append(status.strip().upper())
    return [
        dict(r)
        for r in conn.execute(
            f"SELECT * FROM erp_pm_daily_meals WHERE {' AND '.join(where)} ORDER BY meal_date DESC, id DESC LIMIT 200",
            tuple(args),
        ).fetchall()
    ]


def save_pm_daily_entry_v2(conn: sqlite3.Connection, data: dict, user: dict, *, entry_id: int | None = None, ip: str = "") -> dict:
    """Save/edit daily meal & attendance record with duplicate, attendance/beneficiary bounds & lock enforcement."""
    ensure_pm_poshan_v2_schema(conn)
    b = data or {}
    mdate = ops._parse_iso_date_opt(b.get("meal_date"), "meal_date")
    if not mdate:
        raise ValueError("Meal Date (YYYY-MM-DD) is mandatory.")
    sid = ops._active_session_id(conn, b.get("session_id"))

    lk = conn.execute("SELECT is_locked, status FROM erp_pm_monthly_locks WHERE session_id=? AND month_key=?", (sid, mdate[:7])).fetchone()
    if lk and int(lk["is_locked"] or 0) == 1:
        raise ValueError(f"Month {mdate[:7]} is locked ({lk['status']}). Authorised unlock required before editing.")

    eid = int(entry_id) if entry_id else (int(b["id"]) if b.get("id") else None)
    existing = conn.execute("SELECT * FROM erp_pm_daily_meals WHERE id=?", (eid,)).fetchone() if eid else None
    if existing and (existing["verification_status"] or "DRAFT") in ("VERIFIED", "APPROVED"):
        if user.get("role") not in ("super_admin", "principal"):
            raise PermissionError(f"Entry for {existing['meal_date']} is {existing['verification_status']} and locked against edits.")

    # Duplicate check unless editing or explicit multi-shift
    classes_served = str(b.get("classes_served") or "Class VI - VIII").strip()
    shift_code = str(b.get("shift_code") or "MAIN").strip().upper()
    if not existing and not b.get("allow_update_existing"):
        dup = conn.execute(
            "SELECT id FROM erp_pm_daily_meals WHERE session_id=? AND meal_date=? AND LOWER(classes_served)=LOWER(?) AND UPPER(COALESCE(shift_code,'MAIN'))=?",
            (sid, mdate, classes_served, shift_code),
        ).fetchone()
        if dup:
            raise ValueError(f"A daily entry for {mdate} ({classes_served} / {shift_code}) already exists. Edit the existing record or enable a distinct shift.")

    boys_p = int(b.get("boys_present") or 0)
    girls_p = int(b.get("girls_present") or 0)
    st_present = int(b.get("students_present") if b.get("students_present") not in (None, "") else (boys_p + girls_p if (boys_p + girls_p) > 0 else b.get("enrolled_present") or 0))
    total_enr = int(b.get("total_enrolled") or 0)
    if not total_enr:
        total_enr = conn.execute("SELECT COUNT(*) FROM erp_student_enrolments WHERE session_id=? AND enrolment_status='ACTIVE'", (sid,)).fetchone()[0]
    meals_prep = int(b.get("meals_prepared") if b.get("meals_prepared") not in (None, "") else (b.get("meals_served") or 0))
    meals_srv = int(b.get("meals_served") or 0)

    if any(x < 0 for x in (boys_p, girls_p, st_present, total_enr, meals_prep, meals_srv)):
        raise ValueError("Attendance and meal quantities must be non-negative.")
    if total_enr > 0 and st_present > total_enr and not b.get("override_enrolment_cap"):
        raise ValueError(f"Student attendance ({st_present}) cannot exceed total enrolled students ({total_enr}).")
    if st_present > 0 and meals_srv > st_present:
        raise ValueError(f"Students availed meal ({meals_srv}) cannot exceed students present ({st_present}).")

    not_availed = max(0, st_present - meals_srv)
    # Delegate actual meal + norm stock ledger write cleanly if meal_date isn't colliding in legacy unique constraint
    row_dict = {
        **b,
        "session_id": sid,
        "meal_date": mdate,
        "classes_served": classes_served,
        "enrolled_present": st_present,
        "meals_served": meals_srv,
    }
    saved = ops.record_pm_daily_meal(conn, row_dict, user, ip=ip)
    mid = saved["id"]

    cfg = get_pm_config(conn)
    warn_pct = float(cfg.get("unusual_ratio_warn_pct") or 105)
    warnings = []
    if meals_prep > meals_srv * (warn_pct / 100.0) and meals_srv > 0:
        warnings.append(f"Prepared meals ({meals_prep}) noticeably exceed served meals ({meals_srv}).")

    dow = datetime.date.fromisoformat(mdate).strftime("%A").upper()
    vstat = "SUBMITTED" if b.get("submit_now") else (str(b.get("verification_status") or saved.get("verification_status") or "DRAFT").upper())
    if vstat not in ("DRAFT", "SUBMITTED"):
        vstat = "DRAFT"

    conn.execute(
        """UPDATE erp_pm_daily_meals SET
               day_of_week=?, total_enrolled=?, boys_present=?, girls_present=?, students_present=?,
               students_not_availed=?, meals_prepared=?, meal_type=?, food_prepared=?, cook_helper_details=?,
               prep_start_time=?, serving_time=?, meal_quality=?, hygiene_status=?, water_availability=?,
               verification_status=?, shift_code=?, updated_at=CURRENT_TIMESTAMP
           WHERE id=?""",
        (
            str(b.get("day_of_week") or dow).strip().upper(), total_enr, boys_p, girls_p, st_present,
            not_availed, meals_prep, str(b.get("meal_type") or "HOT_COOKED_LUNCH").strip(),
            str(b.get("food_prepared") or saved["menu_items"]).strip(),
            str(b.get("cook_helper_details") or f"{b.get('cook_cum_helpers_present') or saved['cook_cum_helpers_present']} Cook-Cum-Helpers").strip(),
            str(b.get("prep_start_time") or "09:30").strip(), str(b.get("serving_time") or "12:30").strip(),
            str(b.get("meal_quality") or "GOOD").strip().upper(),
            str(b.get("hygiene_status") or "CLEAN").strip().upper(),
            str(b.get("water_availability") or "ADEQUATE").strip().upper(),
            vstat, shift_code, mid,
        ),
    )
    conn.commit()
    out = dict(conn.execute("SELECT * FROM erp_pm_daily_meals WHERE id=?", (mid,)).fetchone())
    out["warnings"] = warnings
    return out


def transition_pm_daily_entry(conn: sqlite3.Connection, entry_id: int, action: str, remarks: str, user: dict, *, ip: str = "") -> dict:
    ensure_pm_poshan_v2_schema(conn)
    eid = int(entry_id)
    row = conn.execute("SELECT * FROM erp_pm_daily_meals WHERE id=?", (eid,)).fetchone()
    if not row:
        raise LookupError("Daily meal entry not found.")
    act = str(action or "").strip().upper()
    role = user.get("role", "")
    ts = _now_ts()
    uname = user.get("username", "")

    if act == "SUBMIT":
        if (row["verification_status"] or "DRAFT") not in ("DRAFT", "RETURNED"):
            raise ValueError("Only DRAFT or RETURNED entries can be submitted.")
        conn.execute("UPDATE erp_pm_daily_meals SET verification_status='SUBMITTED', review_remarks=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (remarks, eid))
    elif act == "VERIFY":
        if role not in ("super_admin", "principal", "office"):
            raise PermissionError("Only authorised Office Administration or Principal can verify daily meal entries.")
        conn.execute("UPDATE erp_pm_daily_meals SET verification_status='VERIFIED', verified_by=?, verified_at=?, review_remarks=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (uname, ts, remarks, eid))
    elif act in ("APPROVE", "RETURN"):
        if role not in ("super_admin", "principal"):
            raise PermissionError("Only Principal or Super Administrator can approve or return daily meal entries.")
        if act == "RETURN" and not remarks.strip():
            raise ValueError("Remarks are mandatory when returning a daily entry for correction.")
        new_st = "APPROVED" if act == "APPROVE" else "RETURNED"
        conn.execute(
            "UPDATE erp_pm_daily_meals SET verification_status=?, approved_by=?, approved_at=?, review_remarks=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (new_st, uname if act == "APPROVE" else row["approved_by"], ts if act == "APPROVE" else row["approved_at"], remarks, eid),
        )
    else:
        raise ValueError("action must be SUBMIT, VERIFY, APPROVE, or RETURN.")

    after = dict(conn.execute("SELECT * FROM erp_pm_daily_meals WHERE id=?", (eid,)).fetchone())
    ef.log_audit(conn, user=user, module_code="pm_poshan", action=f"PM_DAILY_{act}", entity_type="erp_pm_daily_meals", entity_id=str(eid), summary=f"Daily meal {row['meal_date']} -> {after['verification_status']}", reason=remarks, after=after, ip=ip)
    conn.commit()
    return after


def export_pm_daily_register_pdf(conn: sqlite3.Connection, *, session_id=None, date_from=None, date_to=None) -> tuple[bytes, str]:
    ensure_pm_poshan_v2_schema(conn)
    rows = list_pm_daily_entries_v2(conn, session_id=session_id, date_from=date_from, date_to=date_to)
    sch = admin_modules.get_school_profile(conn)
    lines: list[tuple[float, bool, str]] = [
        (13, True, sch.get("school_name", "FULESHWARI GIRLS HS SCHOOL")),
        (9.0, False, f"{sch.get('school_address', 'Sivasagar, Assam')} | UDISE: {sch.get('udise_code') or '—'}"),
        (11, True, "PM POSHAN DAILY MEAL & ATTENDANCE REGISTER"),
        (8.5, False, "-" * 108),
        (8.5, True, "Date       | Class         | Pres | Availed | Prep | Menu / Food Prepared         | Quality | Status"),
        (8.5, False, "-" * 108),
    ]
    for r in rows[:90]:
        pres = r["students_present"] or r["enrolled_present"]
        lines.append((8.0, False, f"{r['meal_date']} | {str(r['classes_served'])[:13].ljust(13)} | {str(pres).rjust(4)} | {str(r['meals_served']).rjust(7)} | {str(r['meals_prepared'] or r['meals_served']).rjust(4)} | {str(r['menu_items'])[:28].ljust(28)} | {str(r['meal_quality'] or 'GOOD')[:7].ljust(7)} | {str(r['verification_status'] or 'DRAFT')}"))
    lines.extend([(8.5, False, " "), (9.0, True, "MDM Nodal Teacher                           Verified By                           Principal Signature & Seal")])
    return dc.build_multipage_pdf(lines, portrait=False), f"FGHS_PM_Daily_Register_{_today()}.pdf"
