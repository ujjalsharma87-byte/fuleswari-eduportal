"""PM POSHAN Module v2 (Stage 3): 10 Official Registers, 14 Monthly & 10 Quarterly Reports, Validator & Exports."""

import csv
import datetime
import io
import sqlite3

from xlsx_writer import Workbook
import admin_modules
from . import admin_ops as ops
from . import documents_core as dc
from . import pm_poshan_core as core
from . import pm_poshan_stock_funds as sf

REGISTER_CATALOG = [
    ("REG01", "Daily Student Attendance & Meal Distribution Register", "Attendance, meals availed, coverage % & verification status."),
    ("REG02", "Daily Meal Preparation Register", "Daily menu, food prepared, prep/serving timings, hygiene & quality."),
    ("REG03", "Food Grain Stock Register", "Rice/grain receipts, issues, adjustments & running balance."),
    ("REG04", "Ingredient & Cooking Material Stock Register", "Dal, oil, vegetables, salt, spices & fuel ledger with balance."),
    ("REG05", "Food Grain Consumption & Variance Register", "Norm-based expected grain consumption vs actual recorded consumption."),
    ("REG06", "PM POSHAN Fund Receipt Register", "Opening balance, grant receipts, sanction orders & bank references."),
    ("REG07", "PM POSHAN Expenditure Register", "Cooking cost, CCH honorarium, transport, bills & approval status."),
    ("REG08", "Cook-Cum-Helper Attendance & Honorarium Register", "CCH roster, working days, days present, honorarium due & paid."),
    ("REG09", "Daily Meal Inspection & Monitoring Register", "Kitchen sanitation, tasting remarks, water availability & incidents."),
    ("REG10", "Monthly PM POSHAN Consolidated Register", "Month-wise feeding days, meals served, coverage, grain & fund rollup."),
]

MONTHLY_REPORTS = [
    ("M01", "Monthly PM POSHAN Executive Summary Report"),
    ("M02", "Monthly Meal Coverage & Beneficiary Report"),
    ("M03", "Monthly Food Grain Allocation, Receipt & Consumption Report"),
    ("M04", "Monthly Ingredient & Cooking Material Consumption Report"),
    ("M05", "Monthly Stock Closing Balance & Valuation Report"),
    ("M06", "Monthly Fund Receipt & Utilisation Statement"),
    ("M07", "Monthly Component-Wise Expenditure Breakdown"),
    ("M08", "Monthly Cook-Cum-Helper Attendance & Honorarium Statement"),
    ("M09", "Monthly Kitchen Hygiene & Inspection Compliance Report"),
    ("M10", "Monthly Class / Grade-Band Beneficiary Distribution"),
    ("M11", "Monthly Stock Receipt Vouchers & Vendor Register"),
    ("M12", "Monthly Low-Stock & Reorder Alert Report"),
    ("M13", "Monthly Grain Variance & Exception Audit Report"),
    ("M14", "Monthly Verification, Lock & Principal Clearance Status"),
]

QUARTERLY_REPORTS = [
    ("Q01", "Quarterly PM POSHAN Performance Summary"),
    ("Q02", "Quarterly Food Grain Utilisation & Closing Stock Report"),
    ("Q03", "Quarterly Ingredient & Market Purchase Report"),
    ("Q04", "Quarterly Fund Utilisation Certificate (UC) Statement"),
    ("Q05", "Quarterly Component-Wise Grant & Expenditure Statement"),
    ("Q06", "Quarterly Cook-Cum-Helper Honorarium Statement"),
    ("Q07", "Quarterly Meal Serving Days & Coverage Trend Report"),
    ("Q08", "Quarterly Stock Adjustments, Spoilage & Variance Report"),
    ("Q09", "Quarterly Kitchen Safety & Inspection Compliance Report"),
    ("Q10", "Quarterly Audit Readiness & Data Verification Pack"),
]


def _month_bounds(month_key: str) -> tuple[str, str]:
    mk = (month_key or core._today()[:7]).strip()[:7]
    try:
        y, m = int(mk[:4]), int(mk[5:7])
        d1 = datetime.date(y, m, 1)
        d2 = (datetime.date(y + (1 if m == 12 else 0), 1 if m == 12 else m + 1, 1) - datetime.timedelta(days=1))
        return d1.isoformat(), d2.isoformat()
    except Exception:
        return ops._month_bounds(core._today()[:7])


def get_quarter_bounds(conn: sqlite3.Connection, quarter_key: str = "Q1", financial_year: str = "") -> tuple[str, str, str]:
    cfg = core.get_pm_config(conn)
    fy = (financial_year or core._current_fy()).strip()
    try:
        start_yr = int(fy[:4])
    except Exception:
        start_yr = datetime.date.today().year
    q = str(quarter_key or "Q1").strip().upper()
    if q not in ("Q1", "Q2", "Q3", "Q4"):
        q = "Q1"

    fy_q = cfg.get("quarter_system", "FY_APRIL_MARCH")
    if fy_q == "CALENDAR_JAN_DEC":
        ranges = {
            "Q1": (f"{start_yr}-01-01", f"{start_yr}-03-31"),
            "Q2": (f"{start_yr}-04-01", f"{start_yr}-06-30"),
            "Q3": (f"{start_yr}-07-01", f"{start_yr}-09-30"),
            "Q4": (f"{start_yr}-10-01", f"{start_yr}-12-31"),
        }
    else:
        ranges = {
            "Q1": (f"{start_yr}-04-01", f"{start_yr}-06-30"),
            "Q2": (f"{start_yr}-07-01", f"{start_yr}-09-30"),
            "Q3": (f"{start_yr}-10-01", f"{start_yr}-12-31"),
            "Q4": (f"{start_yr + 1}-01-01", f"{start_yr + 1}-03-31"),
        }
    df, dt = ranges[q]
    return df, dt, f"{q} ({fy})"


def _months_in_range(date_from: str, date_to: str) -> list[str]:
    d1 = datetime.date.fromisoformat(date_from)
    d2 = datetime.date.fromisoformat(date_to)
    out = []
    cur = datetime.date(d1.year, d1.month, 1)
    while cur <= d2:
        out.append(cur.strftime("%Y-%m"))
        cur = datetime.date(cur.year + (1 if cur.month == 12 else 0), 1 if cur.month == 12 else cur.month + 1, 1)
    return out


# ---------------------------------------------------------------------------
# Pre-Generation Data Quality Validator
# ---------------------------------------------------------------------------

def validate_pm_poshan_period(
    conn: sqlite3.Connection,
    *,
    date_from: str = "",
    date_to: str = "",
    month_key: str = "",
    session_id: int | None = None,
) -> dict:
    core.ensure_pm_poshan_v2_schema(conn)
    sid = ops._active_session_id(conn, session_id)
    if month_key and (not date_from or not date_to):
        df, dt = _month_bounds(month_key)
    else:
        df, dt = ops._validate_date_range(date_from, date_to)
        if not df or not dt:
            df, dt = _month_bounds(core._today()[:7])

    checks: list[dict] = []

    meals = conn.execute(
        "SELECT * FROM erp_pm_daily_meals WHERE session_id=? AND meal_date BETWEEN ? AND ? ORDER BY meal_date",
        (sid, df, dt),
    ).fetchall()
    draft_meals = [r["meal_date"] for r in meals if (r["verification_status"] or "DRAFT") in ("DRAFT", "RETURNED")]
    unapproved_meals = [r["meal_date"] for r in meals if (r["verification_status"] or "DRAFT") not in ("APPROVED",)]

    checks.append({
        "code": "DAILY_ENTRIES_PRESENT",
        "severity": "WARNING" if not meals else "PASS",
        "message": f"{len(meals)} daily meal records found between {df} and {dt}." if meals else f"No daily meal entries found for {df} to {dt}.",
    })
    if draft_meals:
        checks.append({
            "code": "UNSUBMITTED_DAILY_ENTRIES",
            "severity": "WARNING",
            "message": f"{len(draft_meals)} daily entries are still DRAFT/RETURNED ({', '.join(draft_meals[:5])}).",
        })
    elif unapproved_meals:
        checks.append({
            "code": "PENDING_PRINCIPAL_APPROVAL",
            "severity": "INFO",
            "message": f"{len(unapproved_meals)} daily entries are awaiting final Principal approval.",
        })

    # Stock anomalies
    neg_items = [b["item_name"] for b in sf.get_pm_stock_balances_v2(conn) if float(b["closing_balance"]) < 0]
    checks.append({
        "code": "STOCK_BALANCE_CHECK",
        "severity": "ERROR" if neg_items else "PASS",
        "message": f"Negative stock balance detected on: {', '.join(neg_items)}." if neg_items else "All stock item balances are non-negative and ledger-consistent.",
    })

    draft_receipts = conn.execute(
        "SELECT COUNT(*) FROM erp_pm_stock_receipts WHERE status='DRAFT' AND receipt_date BETWEEN ? AND ?",
        (df, dt),
    ).fetchone()[0]
    if draft_receipts:
        checks.append({
            "code": "DRAFT_RECEIPTS",
            "severity": "WARNING",
            "message": f"{draft_receipts} stock receipt voucher(s) are still DRAFT and not yet posted to stock.",
        })

    pending_adj = conn.execute("SELECT COUNT(*) FROM erp_pm_stock_adjustments WHERE status='PENDING'").fetchone()[0]
    if pending_adj:
        checks.append({
            "code": "PENDING_STOCK_ADJUSTMENTS",
            "severity": "INFO",
            "message": f"{pending_adj} stock adjustment request(s) pending Principal approval.",
        })

    pending_fund = conn.execute(
        "SELECT COUNT(*) FROM erp_pm_fund_ledger WHERE session_id=? AND entry_date BETWEEN ? AND ? AND COALESCE(approval_status,'APPROVED') IN ('DRAFT','SUBMITTED','VERIFIED')",
        (sid, df, dt),
    ).fetchone()[0]
    if pending_fund:
        checks.append({
            "code": "UNAPPROVED_FUND_VOUCHERS",
            "severity": "WARNING",
            "message": f"{pending_fund} fund voucher(s) in range are pending approval and excluded from approved totals.",
        })

    fund_sum = sf.get_pm_fund_summary_v2(conn, session_id=sid)
    if fund_sum["available_balance"] < 0:
        checks.append({
            "code": "NEGATIVE_FUND_BALANCE",
            "severity": "ERROR",
            "message": f"PM POSHAN available fund balance is negative (Rs. {fund_sum['available_balance']:.2f}).",
        })

    errs = sum(1 for c in checks if c["severity"] == "ERROR")
    warns = sum(1 for c in checks if c["severity"] == "WARNING")
    return {
        "date_from": df,
        "date_to": dt,
        "ready": errs == 0,
        "error_count": errs,
        "warning_count": warns,
        "checks": checks,
    }


# ---------------------------------------------------------------------------
# 10 Official Digital Registers
# ---------------------------------------------------------------------------

def get_pm_register_catalog() -> list[dict]:
    return [{"code": c, "title": t, "description": d} for c, t, d in REGISTER_CATALOG]


def _build_pack(
    code: str,
    title: str,
    period_label: str,
    headers: list[str],
    rows: list[list],
    *,
    summary: dict | None = None,
    validation: dict | None = None,
    definition_note: str = "",
) -> dict:
    return {
        "code": code,
        "title": title,
        "period_label": period_label,
        "headers": headers,
        "rows": rows,
        "row_count": len(rows),
        "summary": summary or {},
        "validation": validation,
        "definition_note": definition_note,
        "generated_at": core._now_ts(),
    }


def generate_pm_register(
    conn: sqlite3.Connection,
    register_code: str,
    *,
    date_from: str = "",
    date_to: str = "",
    month_key: str = "",
    session_id: int | None = None,
) -> dict:
    core.ensure_pm_poshan_v2_schema(conn)
    sid = ops._active_session_id(conn, session_id)
    code = str(register_code or "REG01").strip().upper()
    if month_key and (not date_from or not date_to):
        df, dt = _month_bounds(month_key)
    else:
        df, dt = ops._validate_date_range(date_from, date_to)
        if not df or not dt:
            df, dt = _month_bounds(core._today()[:7])
    plabel = f"{df} to {dt}"
    val = validate_pm_poshan_period(conn, date_from=df, date_to=dt, session_id=sid)

    if code == "REG01":
        meals = conn.execute(
            "SELECT * FROM erp_pm_daily_meals WHERE session_id=? AND meal_date BETWEEN ? AND ? ORDER BY meal_date ASC",
            (sid, df, dt),
        ).fetchall()
        rows = []
        tot_p = 0
        tot_m = 0
        c_cfg = core.get_pm_config(conn)
        for r in meals:
            d = dict(r)
            sp = int(d.get("students_present") or d.get("enrolled_present") or 0)
            ms = int(d.get("meals_served") or 0)
            cov = core.compute_pm_coverage(ms, sp, int(d.get("total_enrolled") or 0), c_cfg)
            tot_p += sp
            tot_m += ms
            rows.append([
                d["meal_date"], d.get("day_of_week") or "", d["classes_served"],
                int(d.get("total_enrolled") or 0), int(d.get("boys_present") or 0), int(d.get("girls_present") or 0),
                sp, ms, max(0, sp - ms), f"{cov['coverage_pct']:.2f}%", d.get("verification_status") or "DRAFT",
            ])
        ov = core.compute_pm_coverage(tot_m, tot_p, 0, c_cfg)
        return _build_pack(
            "REG01", "Daily Student Attendance & Meal Distribution Register", plabel,
            ["Date", "Day", "Classes", "Enrolled", "Boys", "Girls", "Present", "Meals Availed", "Not Availed", "Coverage %", "Status"],
            rows,
            summary={"serving_days": len(rows), "total_present": tot_p, "total_meals_served": tot_m, "coverage_pct": ov["coverage_pct"]},
            validation=val,
            definition_note=ov["definition"],
        )

    if code == "REG02":
        meals = conn.execute(
            "SELECT * FROM erp_pm_daily_meals WHERE session_id=? AND meal_date BETWEEN ? AND ? ORDER BY meal_date ASC",
            (sid, df, dt),
        ).fetchall()
        rows = [
            [
                r["meal_date"], r["classes_served"], r["menu_items"], r["food_prepared"] or r["menu_items"],
                f"{r['prep_start_time'] or '09:30'} - {r['serving_time'] or '12:30'}",
                int(r["meals_prepared"] or r["meals_served"] or 0), int(r["meals_served"] or 0),
                r["cook_helper_details"] or f"{r['cook_cum_helpers_present']} CCH",
                r["meal_quality"] or "GOOD", r["hygiene_status"] or "CLEAN", r["water_availability"] or "ADEQUATE",
            ]
            for r in meals
        ]
        return _build_pack(
            "REG02", "Daily Meal Preparation Register", plabel,
            ["Date", "Classes", "Menu", "Food Prepared", "Timings", "Prepared", "Served", "Cook / Helper", "Quality", "Hygiene", "Water"],
            rows, validation=val,
        )

    if code == "REG03":
        led = sf.get_pm_item_ledger(conn, date_from=df, date_to=dt, stock_category="RICE")
        rows = [
            [
                e["entry_date"], e.get("voucher_no") or e.get("vendor_or_ref") or f"L-{e['id']}",
                e["entry_type"], e["item_name"], e.get("challan_no") or e.get("bill_no") or "-",
                f"{float(e['qty_in']):.3f}", f"{float(e['qty_out']):.3f}", f"{float(e['running_balance']):.3f}",
                e.get("tx_status") or "CONFIRMED", e.get("remarks") or "",
            ]
            for e in led["entries"]
        ]
        return _build_pack(
            "REG03", "Food Grain Stock Register", plabel,
            ["Date", "Voucher", "Type", "Item", "Challan/Bill", "Receipt (kg)", "Issue/Cons (kg)", "Balance (kg)", "Tx Status", "Remarks"],
            rows,
            summary={"opening_balance": led["opening_balance"], "receipts": led["receipts"], "issues_and_consumed": round(led["issues"] + led["consumption"], 3), "closing_balance": led["closing_balance"]},
            validation=val,
        )

    if code == "REG04":
        led = sf.get_pm_item_ledger(conn, date_from=df, date_to=dt)
        rows = [
            [
                e["entry_date"], e.get("voucher_no") or e.get("vendor_or_ref") or f"L-{e['id']}",
                e.get("stock_category") or "INGREDIENT", e["item_name"], e["entry_type"],
                f"{float(e['qty_in']):.3f}", f"{float(e['qty_out']):.3f}", e["unit"],
                f"Rs. {float(e.get('total_cost') or 0):.2f}", e.get("vendor_name") or "-",
            ]
            for e in led["entries"]
            if (e.get("stock_category") or "").upper() != "RICE" and e["item_name"].lower() != "rice"
        ]
        return _build_pack(
            "REG04", "Ingredient & Cooking Material Stock Register", plabel,
            ["Date", "Voucher", "Category", "Item", "Type", "Qty In", "Qty Out", "Unit", "Cost", "Vendor"],
            rows, validation=val,
        )

    if code == "REG05":
        gv = sf.get_pm_foodgrain_variance(conn, date_from=df, date_to=dt, session_id=sid)
        rows = [
            [
                r["meal_date"], r["classes_served"], r["meals_served"], r["norm_g_per_student"],
                f"{r['expected_kg']:.3f}", f"{r['actual_kg']:.3f}", f"{r['variance_kg']:+.3f}", r["variance_status"],
            ]
            for r in gv["daily_rows"]
        ]
        return _build_pack(
            "REG05", "Food Grain Consumption & Variance Register", plabel,
            ["Date", "Classes", "Meals Served", "Norm (g)", "Expected (kg)", "Actual (kg)", "Variance (kg)", "Status"],
            rows,
            summary={"total_expected_kg": gv["total_expected_kg"], "total_actual_kg": gv["total_actual_kg"], "total_variance_kg": gv["total_variance_kg"]},
            validation=val, definition_note=gv["note"],
        )

    if code == "REG06":
        entries = sf.list_pm_fund_entries_v2(conn, date_from=df, date_to=dt)
        rows = [
            [
                r["entry_date"], r["voucher_no"], r["fund_head"], r.get("scheme_component") or r["fund_head"],
                f"Rs. {float(r['amount']):.2f}", r.get("sanction_order_no") or "-",
                r.get("payment_ref") or r.get("bank_ref") or "-", r.get("approval_status") or "APPROVED",
            ]
            for r in entries if r["entry_direction"] == "IN"
        ]
        return _build_pack(
            "REG06", "PM POSHAN Fund Receipt Register", plabel,
            ["Date", "Voucher No", "Head", "Component", "Amount", "Sanction Order", "Bank/Ref", "Status"],
            rows, validation=val,
        )

    if code == "REG07":
        entries = sf.list_pm_fund_entries_v2(conn, date_from=df, date_to=dt)
        rows = [
            [
                r["entry_date"], r["voucher_no"], r["fund_head"], r.get("party_vendor") or "-",
                r.get("bill_no") or "-", f"Rs. {float(r['amount']):.2f}",
                r.get("approval_status") or "APPROVED", r.get("approved_by") or "-",
            ]
            for r in entries if r["entry_direction"] == "OUT"
        ]
        return _build_pack(
            "REG07", "PM POSHAN Expenditure Register", plabel,
            ["Date", "Voucher No", "Head", "Party / Vendor", "Bill No", "Amount", "Approval Status", "Approved By"],
            rows, validation=val,
        )

    if code == "REG08":
        mk = month_key or df[:7]
        att = sf.list_pm_cch_attendance(conn, month_key=mk)
        rows = [
            [
                r["staff_code"], r["full_name"], r["designation"], r["month_key"],
                r["working_days"], r["days_present"], f"Rs. {float(r['honorarium_due']):.2f}",
                f"Rs. {float(r['honorarium_paid']):.2f}", r["payment_status"], r["payment_ref"] or "-",
            ]
            for r in att
        ]
        return _build_pack(
            "REG08", "Cook-Cum-Helper Attendance & Honorarium Register", mk,
            ["Code", "Name", "Designation", "Month", "Working Days", "Days Present", "Due", "Paid", "Status", "Ref"],
            rows, validation=val,
        )

    if code == "REG09":
        logs = conn.execute(
            "SELECT * FROM erp_pm_kitchen_logs WHERE session_id=? AND log_date BETWEEN ? AND ? ORDER BY log_date ASC",
            (sid, df, dt),
        ).fetchall()
        rows = [
            [
                r["log_date"], r["meal_tasted_by"] or "-", "Yes" if r["kitchen_clean"] else "No",
                "Yes" if r["utensils_sanitized"] else "No", "OK" if r["drinking_water_ok"] else "Issue",
                r["cch_present_count"], r["incident_notes"] or "-", r["corrective_action"] or "-", r["status"],
            ]
            for r in logs
        ]
        return _build_pack(
            "REG09", "Daily Meal Inspection & Monitoring Register", plabel,
            ["Date", "Tasted By", "Kitchen Clean", "Utensils Sanitized", "Water", "CCH Present", "Incidents", "Action", "Status"],
            rows, validation=val,
        )

    if code == "REG10":
        months = _months_in_range(df, dt)
        c_cfg = core.get_pm_config(conn)
        rows = []
        for mk in months:
            m1, m2 = _month_bounds(mk)
            m_meals = conn.execute(
                """SELECT COUNT(*) AS meal_days,
                          COALESCE(SUM(COALESCE(NULLIF(students_present,0), enrolled_present)),0) AS sp,
                          COALESCE(SUM(meals_served),0) AS ms,
                          COALESCE(SUM(rice_consumed_kg),0) AS rc,
                          COALESCE(SUM(veg_cost + other_cost),0) AS mc
                   FROM erp_pm_daily_meals WHERE session_id=? AND meal_date BETWEEN ? AND ?""",
                (sid, m1, m2),
            ).fetchone()
            lk = conn.execute("SELECT status FROM erp_pm_monthly_locks WHERE session_id=? AND month_key=?", (sid, mk)).fetchone()
            cov = core.compute_pm_coverage(m_meals["ms"], m_meals["sp"], 0, c_cfg)
            rows.append([
                mk, int(m_meals["meal_days"] or 0), int(m_meals["sp"] or 0), int(m_meals["ms"] or 0),
                f"{cov['coverage_pct']:.2f}%", f"{float(m_meals['rc'] or 0):.3f}",
                f"Rs. {float(m_meals['mc'] or 0):.2f}", lk["status"] if lk else "OPEN",
            ])
        return _build_pack(
            "REG10", "Monthly PM POSHAN Consolidated Register", plabel,
            ["Month", "Feeding Days", "Students Present", "Meals Served", "Coverage %", "Rice Consumed (kg)", "Meal Cost", "Lock Status"],
            rows, validation=val,
        )

    raise ValueError(f"Unknown register code '{register_code}'.")


# ---------------------------------------------------------------------------
# 14 Monthly Reports & 10 Quarterly Reports
# ---------------------------------------------------------------------------

def get_pm_report_catalog() -> dict:
    return {
        "monthly": [{"code": c, "title": t} for c, t in MONTHLY_REPORTS],
        "quarterly": [{"code": c, "title": t} for c, t in QUARTERLY_REPORTS],
    }


def generate_pm_report(
    conn: sqlite3.Connection,
    report_code: str,
    *,
    month_key: str = "",
    quarter_key: str = "Q1",
    financial_year: str = "",
    date_from: str = "",
    date_to: str = "",
    session_id: int | None = None,
) -> dict:
    core.ensure_pm_poshan_v2_schema(conn)
    sid = ops._active_session_id(conn, session_id)
    code = str(report_code or "M01").strip().upper()
    fy = (financial_year or core._current_fy()).strip()

    is_q = code.startswith("Q")
    if is_q:
        df, dt, plabel = get_quarter_bounds(conn, quarter_key=quarter_key, financial_year=fy)
    else:
        mk = (month_key or core._today()[:7]).strip()[:7]
        df, dt = _month_bounds(mk)
        plabel = mk
    if date_from and date_to and not is_q and not month_key:
        df, dt = ops._validate_date_range(date_from, date_to)
        plabel = f"{df} to {dt}"

    val = validate_pm_poshan_period(conn, date_from=df, date_to=dt, month_key="" if is_q else plabel, session_id=sid)
    titles = dict(MONTHLY_REPORTS + QUARTERLY_REPORTS)
    if code not in titles:
        raise ValueError(f"Unknown PM POSHAN report code '{code}'.")
    title = titles[code]

    # Route specialized report codes directly to clean structured views
    if code in ("M01", "Q01"):
        meals = conn.execute(
            "SELECT COUNT(*) AS days, COALESCE(SUM(COALESCE(NULLIF(students_present,0), enrolled_present)),0) AS sp, COALESCE(SUM(meals_served),0) AS ms, COALESCE(SUM(rice_consumed_kg),0) AS rc, COALESCE(SUM(dal_consumed_kg),0) AS dc, COALESCE(SUM(oil_consumed_kg),0) AS oc, COALESCE(SUM(veg_cost + other_cost),0) AS mc FROM erp_pm_daily_meals WHERE session_id=? AND meal_date BETWEEN ? AND ?",
            (sid, df, dt),
        ).fetchone()
        cov = core.compute_pm_coverage(meals["ms"], meals["sp"], 0, core.get_pm_config(conn))
        fsum = sf.get_pm_fund_summary_v2(conn, session_id=sid)
        rice_bal = next((b["closing_balance"] for b in sf.get_pm_stock_balances_v2(conn) if b["item_name"].lower() == "rice"), 0.0)
        rows = [
            ["Reporting Period", plabel, f"{df} to {dt}"],
            ["Meal Serving Days", str(meals["days"]), "Actual recorded days"],
            ["Total Students Present (Cumulative)", str(meals["sp"]), "Sum of daily present"],
            ["Total Meals Served", str(meals["ms"]), f"Coverage: {cov['coverage_pct']:.2f}%"],
            ["Rice Consumed (kg)", f"{float(meals['rc'] or 0):.3f}", f"Current Closing Stock: {rice_bal:.3f} kg"],
            ["Dal / Oil Consumed (kg)", f"{float(meals['dc'] or 0):.3f} / {float(meals['oc'] or 0):.3f}", "Actual daily entry totals"],
            ["Recorded Meal Vegetable/Other Cost", f"Rs. {float(meals['mc'] or 0):.2f}", "From daily logs"],
            ["Total Fund Received (Opening + Grants)", f"Rs. {fsum['total_in']:.2f}", f"Approved Exp: Rs. {fsum['total_approved_expenditure']:.2f}"],
            ["Available Fund Balance", f"Rs. {fsum['available_balance']:.2f}", f"Pending Vouchers: Rs. {fsum['pending_expenditure']:.2f}"],
        ]
        return _build_pack(code, title, plabel, ["Metric", "Value", "Reference / Notes"], rows, summary=fsum, validation=val, definition_note=cov["definition"])

    if code in ("M02", "Q07"):
        return generate_pm_register(conn, "REG01", date_from=df, date_to=dt, session_id=sid) | {"code": code, "title": title, "period_label": plabel}

    if code in ("M03", "Q02"):
        r3 = generate_pm_register(conn, "REG03", date_from=df, date_to=dt, session_id=sid)
        gv = sf.get_pm_foodgrain_variance(conn, date_from=df, date_to=dt, session_id=sid)
        r3["code"] = code
        r3["title"] = title
        r3["period_label"] = plabel
        r3["summary"] = {**(r3.get("summary") or {}), "expected_kg": gv["total_expected_kg"], "actual_kg": gv["total_actual_kg"], "variance_kg": gv["total_variance_kg"]}
        return r3

    if code in ("M04", "Q03"):
        r4 = generate_pm_register(conn, "REG04", date_from=df, date_to=dt, session_id=sid)
        return r4 | {"code": code, "title": title, "period_label": plabel}

    if code == "M05":
        bals = sf.get_pm_stock_balances_v2(conn)
        rows = [
            [b["item_code"] or "-", b["item_name"], b["stock_category"], f"{b['opening']:.3f}", f"{b['receipts']:.3f}", f"{b['issued'] + b['consumed']:.3f}", f"{b['adjustments']:+.3f}", f"{b['closing_balance']:.3f}", b["unit"], "LOW" if b["low_stock"] else "OK"]
            for b in bals
        ]
        return _build_pack(code, title, plabel, ["Code", "Item", "Category", "Opening", "Receipts", "Issued/Used", "Adj", "Closing", "Unit", "Status"], rows, validation=val)

    if code in ("M06", "Q04"):
        fsum = sf.get_pm_fund_summary_v2(conn, session_id=sid)
        entries = sf.list_pm_fund_entries_v2(conn, date_from=df, date_to=dt)
        rows = [[e["entry_date"], e["voucher_no"], e["entry_direction"], e["fund_head"], e.get("party_vendor") or "-", f"Rs. {float(e['amount']):.2f}", e.get("approval_status") or "APPROVED"] for e in entries]
        return _build_pack(code, title, plabel, ["Date", "Voucher", "In/Out", "Head", "Party", "Amount", "Approval"], rows, summary=fsum, validation=val)

    if code in ("M07", "Q05"):
        entries = sf.list_pm_fund_entries_v2(conn, date_from=df, date_to=dt, approval_status="APPROVED")
        by_head: dict[str, list[float]] = {}
        for e in entries:
            h = e["fund_head"]
            by_head.setdefault(h, [0.0, 0.0, 0])
            idx = 0 if e["entry_direction"] == "IN" else 1
            by_head[h][idx] += float(e["amount"] or 0)
            by_head[h][2] += 1
        rows = [[h, v[2], f"Rs. {v[0]:.2f}", f"Rs. {v[1]:.2f}", f"Rs. {v[0] - v[1]:+.2f}"] for h, v in sorted(by_head.items())]
        return _build_pack(code, title, plabel, ["Component / Fund Head", "Vouchers", "Credits (IN)", "Debits (OUT)", "Net Impact"], rows, validation=val)

    if code in ("M08", "Q06"):
        months = _months_in_range(df, dt)
        rows = []
        for mk in months:
            for r in sf.list_pm_cch_attendance(conn, month_key=mk):
                rows.append([mk, r["staff_code"], r["full_name"], r["working_days"], r["days_present"], f"Rs. {float(r['honorarium_due']):.2f}", f"Rs. {float(r['honorarium_paid']):.2f}", r["payment_status"]])
        return _build_pack(code, title, plabel, ["Month", "Code", "Cook-Cum-Helper", "Working Days", "Present", "Due", "Paid", "Status"], rows, validation=val)

    if code in ("M09", "Q09"):
        return generate_pm_register(conn, "REG09", date_from=df, date_to=dt, session_id=sid) | {"code": code, "title": title, "period_label": plabel}

    if code == "M10":
        grp = conn.execute(
            """SELECT classes_served, COALESCE(grade_band,'UPPER_PRIMARY') AS gb,
                      COUNT(*) AS days, SUM(COALESCE(NULLIF(students_present,0), enrolled_present)) AS sp,
                      SUM(meals_served) AS ms
               FROM erp_pm_daily_meals WHERE session_id=? AND meal_date BETWEEN ? AND ?
               GROUP BY classes_served, grade_band ORDER BY classes_served""",
            (sid, df, dt),
        ).fetchall()
        rows = []
        c_cfg = core.get_pm_config(conn)
        for g in grp:
            cov = core.compute_pm_coverage(g["ms"], g["sp"], 0, c_cfg)
            rows.append([g["classes_served"], g["gb"], g["days"], g["sp"], g["ms"], f"{cov['coverage_pct']:.2f}%"])
        return _build_pack(code, title, plabel, ["Classes", "Grade Band", "Meal Days", "Students Present", "Meals Served", "Coverage %"], rows, validation=val)

    if code == "M11":
        recs = sf.list_pm_stock_receipts(conn, date_from=df, date_to=dt)
        rows = [[r["receipt_date"], r["voucher_no"], r["item_name"], f"{r['qty_received']} {r['unit']}", f"Rs. {float(r['total_amount']):.2f}", r["vendor_name"] or "-", r["challan_no"] or r["bill_no"] or "-", r["status"]] for r in recs]
        return _build_pack(code, title, plabel, ["Date", "Voucher", "Item", "Qty", "Amount", "Vendor", "Challan/Bill", "Status"], rows, validation=val)

    if code == "M12":
        bals = [b for b in sf.get_pm_stock_balances_v2(conn) if b["low_stock"]]
        rows = [[b["item_name"], b["stock_category"], f"{b['closing_balance']:.3f}", f"{b['reorder_level']:.3f}", b["unit"], b["store_location"]] for b in bals]
        return _build_pack(code, title, plabel, ["Item", "Category", "Current Stock", "Reorder Level", "Unit", "Store"], rows, validation=val)

    if code in ("M13", "Q08"):
        gv = sf.get_pm_foodgrain_variance(conn, date_from=df, date_to=dt, session_id=sid)
        adjs = conn.execute("SELECT * FROM erp_pm_stock_adjustments WHERE adj_date BETWEEN ? AND ? ORDER BY id DESC", (df, dt)).fetchall()
        rows = [[r["meal_date"], "GRAIN_VARIANCE", "Rice", f"{r['variance_kg']:+.3f} kg", r["variance_status"], f"Exp {r['expected_kg']} vs Act {r['actual_kg']}"] for r in gv["daily_rows"] if r["variance_status"] != "ON_NORM"]
        for a in adjs:
            rows.append([a["adj_date"], f"ADJ:{a['adj_type']}", a["item_name"], f"{float(a['qty_delta']):+.3f} {a['unit']}", a["status"], a["reason"]])
        return _build_pack(code, title, plabel, ["Date", "Exception Type", "Item", "Delta", "Status", "Detail / Reason"], rows, validation=val)

    if code in ("M14", "Q10"):
        months = _months_in_range(df, dt)
        rows = []
        for mk in months:
            d1, d2 = _month_bounds(mk)
            st = conn.execute("SELECT COALESCE(verification_status,'DRAFT') AS vs, COUNT(*) AS cnt FROM erp_pm_daily_meals WHERE session_id=? AND meal_date BETWEEN ? AND ? GROUP BY vs", (sid, d1, d2)).fetchall()
            lk = conn.execute("SELECT status, is_locked, approved_by FROM erp_pm_monthly_locks WHERE session_id=? AND month_key=?", (sid, mk)).fetchone()
            counts = ", ".join(f"{r['vs']}: {r['cnt']}" for r in st) or "No daily entries"
            rows.append([mk, counts, lk["status"] if lk else "OPEN", "Locked" if (lk and lk["is_locked"]) else "Unlocked", lk["approved_by"] if lk and lk["approved_by"] else "-"])
        return _build_pack(code, title, plabel, ["Month", "Daily Verification Counts", "Month Lock Status", "Lock State", "Approved By"], rows, validation=val)

    raise ValueError(f"Report {code} generator unavailable.")


# ---------------------------------------------------------------------------
# Letterhead PDF, Excel XLSX & CSV Exporters
# ---------------------------------------------------------------------------

def export_pm_tabular_csv(pack: dict) -> tuple[bytes, str]:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([pack.get("title", "PM POSHAN Report"), pack.get("period_label", "")])
    w.writerow(pack.get("headers") or [])
    for r in pack.get("rows") or []:
        w.writerow(r)
    fname = f"PM_POSHAN_{pack.get('code','REPORT')}_{core._today()}.csv"
    return buf.getvalue().encode("utf-8-sig"), fname


def export_pm_tabular_xlsx(pack: dict) -> tuple[bytes, str]:
    wb = Workbook()
    st_t = wb.style(bold=True, color="1E3A8A")
    st_h = wb.style(bold=True, color="FFFFFF", fill="1E3A8A", border=True, h="center")
    st_c = wb.style(border=True)
    ws = wb.add_sheet(str(pack.get("code") or "Report")[:30])
    ws.set(1, 1, f"Fuleswari Girls' HS School — {pack.get('title', 'PM POSHAN Report')}", st_t)
    ws.set(2, 1, f"Period: {pack.get('period_label', '')} | Generated: {pack.get('generated_at', '')}")
    r_idx = 3
    if pack.get("definition_note"):
        ws.set(r_idx, 1, str(pack["definition_note"]))
        r_idx += 1
    headers = pack.get("headers") or []
    for ci, h in enumerate(headers, start=1):
        ws.set(r_idx, ci, h, st_h)
        ws.widths[ci] = 18
    r_idx += 1
    for row in pack.get("rows") or []:
        for ci, val in enumerate(row, start=1):
            ws.set(r_idx, ci, val, st_c)
        r_idx += 1
    if pack.get("summary"):
        ws2 = wb.add_sheet("Summary")
        ws2.set(1, 1, "Summary Metric", st_h)
        ws2.set(1, 2, "Value", st_h)
        ws2.widths[1] = 28
        ws2.widths[2] = 24
        for si, (k, v) in enumerate(pack["summary"].items(), start=2):
            ws2.set(si, 1, str(k), st_c)
            ws2.set(si, 2, str(v), st_c)
    fname = f"PM_POSHAN_{pack.get('code','REPORT')}_{core._today()}.xlsx"
    return wb.to_bytes(), fname


def _fit_row(vals: list, col_w: int, max_line: int) -> str:
    cells = [str(v if v is not None else "")[: max(4, col_w - 1)].ljust(col_w) for v in vals]
    return (" ".join(cells))[:max_line]


def export_pm_tabular_pdf(conn: sqlite3.Connection, pack: dict, *, portrait: bool = False) -> tuple[bytes, str]:
    sch = admin_modules.get_school_profile(conn)
    sname = sch.get("school_name", "Fuleswari Girls' HS School")
    saddr = sch.get("school_address", "Sivasagar, Assam")
    udise = sch.get("udise_code", "")
    max_chars = 96 if portrait else 132
    headers = pack.get("headers") or []
    ncols = max(1, len(headers))
    col_w = max(8, (max_chars - ncols + 1) // ncols)

    lines: list[tuple[float, bool, str]] = [
        (13.0, True, sname),
        (9.0, False, f"{saddr}  |  UDISE: {udise}" if udise else saddr),
        (11.0, True, f"PM POSHAN (MDM) - {pack.get('title', 'Official Report')} [{pack.get('code', '')}]"),
        (9.0, False, f"Reporting Period: {pack.get('period_label', '')}   |   Rows: {pack.get('row_count', 0)}"),
    ]
    if pack.get("definition_note"):
        lines.append((8.0, False, str(pack["definition_note"])[:max_chars]))
    lines.append((8.0, False, "=" * max_chars))
    if headers:
        lines.append((8.0, True, _fit_row(headers, col_w, max_chars)))
        lines.append((8.0, False, "-" * max_chars))
    for r in pack.get("rows") or []:
        lines.append((8.0, False, _fit_row(list(r), col_w, max_chars)))
    if not pack.get("rows"):
        lines.append((9.0, False, "No records recorded for the selected period."))
    if pack.get("summary"):
        lines.append((8.0, False, "-" * max_chars))
        summary_str = " | ".join(f"{k}: {v}" for k, v in list(pack["summary"].items())[:5])
        lines.append((8.5, True, f"SUMMARY: {summary_str}"[:max_chars]))
    lines.extend([
        (8.0, False, "=" * max_chars),
        (8.5, False, ""),
        (8.5, True, "PM POSHAN In-Charge Signature" + (" " * max(10, max_chars - 58)) + "Principal / Head of Institution"),
    ])
    pdf = dc.build_multipage_pdf(lines, portrait=portrait, footer_left=f"PM POSHAN {pack.get('code','')} | {sname}")
    fname = f"PM_POSHAN_{pack.get('code','REPORT')}_{core._today()}.pdf"
    return pdf, fname
