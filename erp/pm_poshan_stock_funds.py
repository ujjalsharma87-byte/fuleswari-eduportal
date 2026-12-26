"""PM POSHAN Module v2 (Stage 2): Stock Receipts/Issues/Adjustments, Food Grain, Funds & CCH."""

import datetime
import sqlite3

import admin_modules
from . import admin_ops as ops
from . import documents_core as dc
from . import foundation as ef
from . import pm_poshan_core as core

BILL_ALLOWED_EXTS = ops.ALLOWED_PM_BILL_EXTS
BILL_MAX_BYTES = 5 * 1024 * 1024


def _ensure_unlocked(conn: sqlite3.Connection, session_id: int, date_str: str) -> None:
    if not date_str:
        return
    lk = conn.execute(
        "SELECT is_locked, status FROM erp_pm_monthly_locks WHERE session_id=? AND month_key=?",
        (session_id, str(date_str)[:7]),
    ).fetchone()
    if lk and int(lk["is_locked"] or 0) == 1:
        raise ValueError(f"Month {str(date_str)[:7]} is locked ({lk['status']}). Principal unlock is required.")


def _next_voucher_no(conn: sqlite3.Connection, prefix: str, table: str, date_str: str) -> str:
    yr = (date_str or core._today())[:4]
    pat = f"{prefix}-{yr}-%"
    row = conn.execute(
        f"SELECT voucher_no FROM {table} WHERE voucher_no LIKE ? ORDER BY id DESC LIMIT 1",
        (pat,),
    ).fetchone()
    seq = 1
    if row and row[0]:
        try:
            seq = int(str(row[0]).rsplit("-", 1)[-1]) + 1
        except (ValueError, IndexError):
            seq = 1
    return f"{prefix}-{yr}-{seq:04d}"


def _norm_info(conn: sqlite3.Connection, item_name: str) -> dict:
    row = conn.execute("SELECT * FROM erp_pm_norms WHERE LOWER(item_name)=LOWER(?)", (item_name.strip(),)).fetchone()
    return dict(row) if row else {}


# ---------------------------------------------------------------------------
# Stock Balances & Chronological Ledger
# ---------------------------------------------------------------------------

def get_pm_stock_balances_v2(
    conn: sqlite3.Connection,
    *,
    category: str = "",
    store_location: str = "",
    low_stock_only: bool = False,
) -> list[dict]:
    core.ensure_pm_poshan_v2_schema(conn)
    norms = {
        r["item_name"]: dict(r)
        for r in conn.execute("SELECT * FROM erp_pm_norms ORDER BY item_name").fetchall()
    }
    sql = """
        SELECT item_name,
               MAX(unit) AS unit,
               MAX(COALESCE(stock_category,'')) AS stock_category,
               MAX(COALESCE(store_location,'MDM Main Store')) AS store_location,
               COALESCE(SUM(CASE WHEN entry_type='OPENING' THEN qty_in ELSE 0 END), 0) AS total_opening,
               COALESCE(SUM(CASE WHEN entry_type='PURCHASE' THEN qty_in ELSE 0 END), 0) AS total_receipts,
               COALESCE(SUM(CASE WHEN entry_type='ISSUE' THEN qty_out ELSE 0 END), 0) AS total_issued,
               COALESCE(SUM(CASE WHEN entry_type='CONSUMPTION' THEN qty_out ELSE 0 END), 0) AS total_consumed,
               COALESCE(SUM(CASE WHEN entry_type IN ('ADJUSTMENT','REVERSAL') THEN (qty_in - qty_out) ELSE 0 END), 0) AS net_adjustment,
               COALESCE(SUM(qty_in), 0) AS total_in,
               COALESCE(SUM(qty_out), 0) AS total_out,
               COALESCE(SUM(CASE WHEN entry_type='PURCHASE' THEN total_cost ELSE 0 END), 0) AS purchase_cost
        FROM erp_pm_stock_ledger
        WHERE COALESCE(tx_status,'CONFIRMED') != 'DRAFT'
    """
    params: list = []
    if store_location:
        sql += " AND LOWER(COALESCE(store_location,'MDM Main Store'))=LOWER(?)"
        params.append(store_location.strip())
    sql += " GROUP BY item_name ORDER BY item_name"
    rows = {r["item_name"]: dict(r) for r in conn.execute(sql, params).fetchall()}

    all_names = sorted(set(norms.keys()) | set(rows.keys()))
    out: list[dict] = []
    for name in all_names:
        norm = norms.get(name, {})
        st = rows.get(name, {})
        cat = (st.get("stock_category") or norm.get("stock_category") or "OTHER_INGREDIENT").upper()
        loc = st.get("store_location") or norm.get("store_location") or "MDM Main Store"
        if category and cat != category.strip().upper():
            continue
        if store_location and loc.lower() != store_location.strip().lower():
            continue
        opening = round(float(st.get("total_opening") or 0), 3)
        receipts = round(float(st.get("total_receipts") or 0), 3)
        issued = round(float(st.get("total_issued") or 0), 3)
        consumed = round(float(st.get("total_consumed") or 0), 3)
        adj = round(float(st.get("net_adjustment") or 0), 3)
        closing = round(opening + receipts - issued - consumed + adj, 3)
        reorder = float(norm.get("reorder_level") or 0)
        is_low = closing <= reorder
        if low_stock_only and not is_low:
            continue
        out.append({
            "item_name": name,
            "item_code": norm.get("item_code") or "",
            "item_type": norm.get("item_type") or ("GRAIN" if cat == "RICE" else "INGREDIENT"),
            "stock_category": cat,
            "store_location": loc,
            "unit": st.get("unit") or norm.get("unit") or "kg",
            "opening": opening,
            "receipts": receipts,
            "issued": issued,
            "consumed": consumed,
            "adjustments": adj,
            "total_in": round(float(st.get("total_in") or 0), 3),
            "total_out": round(float(st.get("total_out") or 0), 3),
            "closing_balance": closing,
            "reorder_level": reorder,
            "low_stock": is_low,
            "purchase_cost": round(float(st.get("purchase_cost") or 0), 2),
        })
    return out


def _item_available_balance(conn: sqlite3.Connection, item_name: str) -> float:
    row = conn.execute(
        """SELECT COALESCE(SUM(qty_in) - SUM(qty_out), 0) AS bal
           FROM erp_pm_stock_ledger
           WHERE LOWER(item_name)=LOWER(?) AND COALESCE(tx_status,'CONFIRMED') != 'DRAFT'""",
        (item_name.strip(),),
    ).fetchone()
    return round(float(row["bal"] if row else 0), 3)


def get_pm_item_ledger(
    conn: sqlite3.Connection,
    *,
    item_name: str = "",
    date_from: str = "",
    date_to: str = "",
    stock_category: str = "",
    entry_type: str = "",
) -> dict:
    core.ensure_pm_poshan_v2_schema(conn)
    df, dt = ops._validate_date_range(date_from, date_to)

    # Compute opening before date_from
    op_sql = """
        SELECT COALESCE(SUM(qty_in) - SUM(qty_out), 0) AS op
        FROM erp_pm_stock_ledger
        WHERE COALESCE(tx_status,'CONFIRMED') != 'DRAFT'
    """
    op_params: list = []
    if item_name:
        op_sql += " AND LOWER(item_name)=LOWER(?)"
        op_params.append(item_name.strip())
    if stock_category:
        op_sql += " AND UPPER(COALESCE(stock_category,''))=?"
        op_params.append(stock_category.strip().upper())
    opening_bal = 0.0
    if df:
        opening_bal = round(float(conn.execute(op_sql + " AND entry_date < ?", [*op_params, df]).fetchone()["op"] or 0), 3)

    sql = """
        SELECT * FROM erp_pm_stock_ledger
        WHERE COALESCE(tx_status,'CONFIRMED') != 'DRAFT'
    """
    params: list = []
    if item_name:
        sql += " AND LOWER(item_name)=LOWER(?)"
        params.append(item_name.strip())
    if stock_category:
        sql += " AND UPPER(COALESCE(stock_category,''))=?"
        params.append(stock_category.strip().upper())
    if entry_type:
        sql += " AND UPPER(entry_type)=?"
        params.append(entry_type.strip().upper())
    if df:
        sql += " AND entry_date >= ?"
        params.append(df)
    if dt:
        sql += " AND entry_date <= ?"
        params.append(dt)
    sql += " ORDER BY entry_date ASC, id ASC"
    raw_rows = [dict(r) for r in conn.execute(sql, params).fetchall()]

    running = opening_bal
    total_in = 0.0
    total_out = 0.0
    total_receipts = 0.0
    total_issues = 0.0
    total_consumption = 0.0
    total_adjustments = 0.0
    items_out = []
    for r in raw_rows:
        qin = round(float(r.get("qty_in") or 0), 3)
        qout = round(float(r.get("qty_out") or 0), 3)
        running = round(running + qin - qout, 3)
        total_in = round(total_in + qin, 3)
        total_out = round(total_out + qout, 3)
        et = (r.get("entry_type") or "").upper()
        if et == "PURCHASE":
            total_receipts = round(total_receipts + qin, 3)
        elif et == "ISSUE":
            total_issues = round(total_issues + qout, 3)
        elif et == "CONSUMPTION":
            total_consumption = round(total_consumption + qout, 3)
        elif et in ("ADJUSTMENT", "REVERSAL"):
            total_adjustments = round(total_adjustments + qin - qout, 3)
        r["running_balance"] = running
        items_out.append(r)

    return {
        "item_name": item_name or "ALL",
        "date_from": df,
        "date_to": dt,
        "opening_balance": opening_bal,
        "receipts": total_receipts,
        "issues": total_issues,
        "consumption": total_consumption,
        "adjustments": total_adjustments,
        "total_in": total_in,
        "total_out": total_out,
        "closing_balance": running,
        "entries": items_out,
    }


# ---------------------------------------------------------------------------
# Stock Receipts (DRAFT -> CONFIRMED) & Issue Vouchers
# ---------------------------------------------------------------------------

def list_pm_stock_receipts(
    conn: sqlite3.Connection,
    *,
    status: str = "",
    stock_category: str = "",
    date_from: str = "",
    date_to: str = "",
    limit: int = 100,
) -> list[dict]:
    core.ensure_pm_poshan_v2_schema(conn)
    df, dt = ops._validate_date_range(date_from, date_to)
    sql = "SELECT * FROM erp_pm_stock_receipts WHERE 1=1"
    params: list = []
    if status:
        sql += " AND status=?"
        params.append(status.strip().upper())
    if stock_category:
        sql += " AND UPPER(stock_category)=?"
        params.append(stock_category.strip().upper())
    if df:
        sql += " AND receipt_date >= ?"
        params.append(df)
    if dt:
        sql += " AND receipt_date <= ?"
        params.append(dt)
    sql += " ORDER BY receipt_date DESC, id DESC LIMIT ?"
    params.append(max(1, min(int(limit or 100), 500)))
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def save_pm_stock_receipt(conn: sqlite3.Connection, body: dict, user: dict, *, receipt_id: int | None = None, ip: str = "") -> dict:
    core.ensure_pm_poshan_v2_schema(conn)
    b = body or {}
    rdate = ops._parse_iso_date_opt(b.get("receipt_date") or b.get("entry_date"), "receipt_date") or core._today()
    sid = ops._active_session_id(conn, b.get("session_id"))
    _ensure_unlocked(conn, sid, rdate)

    item_name = str(b.get("item_name") or "").strip()
    if not item_name:
        raise ValueError("Item Name is required.")
    qty = float(b.get("qty_received") or b.get("qty_in") or 0)
    if qty <= 0:
        raise ValueError("Quantity received must be greater than zero.")
    unit_rate = float(b.get("unit_rate") or b.get("unit_cost") or 0)
    if unit_rate < 0:
        raise ValueError("Unit rate cannot be negative.")
    total_amt = round(float(b.get("total_amount")) if b.get("total_amount") not in (None, "") else (qty * unit_rate), 2)
    if total_amt < 0:
        raise ValueError("Total amount cannot be negative.")

    norm = _norm_info(conn, item_name)
    scat = str(b.get("stock_category") or norm.get("stock_category") or ("RICE" if item_name.lower() == "rice" else "OTHER_INGREDIENT")).strip().upper()
    if scat not in core.VALID_STOCK_CATS:
        scat = "OTHER_INGREDIENT"
    unit = str(b.get("unit") or norm.get("unit") or "kg").strip()
    icode = str(b.get("item_code") or norm.get("item_code") or "").strip()
    fy = str(b.get("financial_year") or core._current_fy()).strip()
    loc = str(b.get("store_location") or norm.get("store_location") or "MDM Main Store").strip()

    rid = int(receipt_id) if receipt_id else (int(b["id"]) if b.get("id") else None)
    if rid:
        existing = conn.execute("SELECT * FROM erp_pm_stock_receipts WHERE id=?", (rid,)).fetchone()
        if not existing:
            raise LookupError("Stock receipt not found.")
        if existing["status"] != "DRAFT":
            raise ValueError(f"Only DRAFT receipts can be edited (current status: {existing['status']}).")
        vno = str(b.get("voucher_no") or existing["voucher_no"]).strip()
        conn.execute(
            """UPDATE erp_pm_stock_receipts SET
                   receipt_date=?, financial_year=?, stock_category=?, item_name=?, item_code=?,
                   qty_received=?, unit=?, unit_rate=?, total_amount=?, challan_no=?, bill_no=?,
                   bill_date=?, vendor_name=?, store_location=?, remarks=?, voucher_no=?
               WHERE id=?""",
            (
                rdate, fy, scat, item_name, icode, qty, unit, unit_rate, total_amt,
                str(b.get("challan_no") or "").strip(), str(b.get("bill_no") or "").strip(),
                ops._parse_iso_date_opt(b.get("bill_date"), "bill_date") or "", str(b.get("vendor_name") or "").strip(),
                loc, str(b.get("remarks") or "").strip(), vno, rid,
            ),
        )
    else:
        vno = str(b.get("voucher_no") or "").strip() or _next_voucher_no(conn, "PMR", "erp_pm_stock_receipts", rdate)
        dup = conn.execute("SELECT id FROM erp_pm_stock_receipts WHERE voucher_no=?", (vno,)).fetchone()
        if dup:
            raise ValueError(f"Receipt voucher number '{vno}' already exists.")
        cur = conn.execute(
            """INSERT INTO erp_pm_stock_receipts
               (session_id, voucher_no, receipt_date, financial_year, stock_category, item_name, item_code,
                qty_received, unit, unit_rate, total_amount, challan_no, bill_no, bill_date, vendor_name,
                store_location, remarks, status, entered_by)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'DRAFT',?)""",
            (
                sid, vno, rdate, fy, scat, item_name, icode, qty, unit, unit_rate, total_amt,
                str(b.get("challan_no") or "").strip(), str(b.get("bill_no") or "").strip(),
                ops._parse_iso_date_opt(b.get("bill_date"), "bill_date") or "", str(b.get("vendor_name") or "").strip(),
                loc, str(b.get("remarks") or "").strip(), user.get("username", ""),
            ),
        )
        rid = cur.lastrowid

    conn.commit()
    if b.get("confirm_now"):
        return confirm_pm_stock_receipt(conn, rid, user, ip=ip)
    return dict(conn.execute("SELECT * FROM erp_pm_stock_receipts WHERE id=?", (rid,)).fetchone())


def confirm_pm_stock_receipt(conn: sqlite3.Connection, receipt_id: int, user: dict, *, ip: str = "") -> dict:
    core.ensure_pm_poshan_v2_schema(conn)
    rec = conn.execute("SELECT * FROM erp_pm_stock_receipts WHERE id=?", (int(receipt_id),)).fetchone()
    if not rec:
        raise LookupError("Stock receipt not found.")
    if rec["status"] != "DRAFT":
        raise ValueError(f"Receipt {rec['voucher_no']} is already {rec['status']}.")
    _ensure_unlocked(conn, rec["session_id"], rec["receipt_date"])

    ts = core._now_ts()
    uname = user.get("username", "")
    cur = conn.execute(
        """INSERT INTO erp_pm_stock_ledger
           (session_id, entry_date, item_name, entry_type, qty_in, qty_out, unit, unit_cost, total_cost,
            vendor_or_ref, vendor_name, bill_no, bill_date, remarks, entered_by,
            voucher_no, stock_category, challan_no, store_location, received_by, verified_by, tx_status)
           VALUES (?,?,?,'PURCHASE',?,0,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'CONFIRMED')""",
        (
            rec["session_id"], rec["receipt_date"], rec["item_name"],
            float(rec["qty_received"]), rec["unit"], float(rec["unit_rate"]), float(rec["total_amount"]),
            rec["voucher_no"], rec["vendor_name"], rec["bill_no"], rec["bill_date"], rec["remarks"], uname,
            rec["voucher_no"], rec["stock_category"], rec["challan_no"], rec["store_location"],
            rec["entered_by"], uname,
        ),
    )
    ledger_id = cur.lastrowid
    conn.execute(
        "UPDATE erp_pm_stock_receipts SET status='CONFIRMED', ledger_id=?, confirmed_by=?, confirmed_at=? WHERE id=?",
        (ledger_id, uname, ts, int(receipt_id)),
    )
    ef.log_audit(
        conn, user=user, module_code="pm_poshan", action="PM_POSHAN_RECEIPT_CONFIRM",
        entity_type="erp_pm_stock_receipts", entity_id=str(receipt_id),
        summary=f"Confirmed PM POSHAN receipt {rec['voucher_no']}: {rec['item_name']} +{rec['qty_received']} {rec['unit']}", ip=ip,
    )
    conn.commit()
    return dict(conn.execute("SELECT * FROM erp_pm_stock_receipts WHERE id=?", (int(receipt_id),)).fetchone())


def cancel_pm_stock_receipt(conn: sqlite3.Connection, receipt_id: int, user: dict) -> dict:
    core.ensure_pm_poshan_v2_schema(conn)
    rec = conn.execute("SELECT * FROM erp_pm_stock_receipts WHERE id=?", (int(receipt_id),)).fetchone()
    if not rec:
        raise LookupError("Stock receipt not found.")
    if rec["status"] != "DRAFT":
        raise ValueError("Confirmed receipts cannot be cancelled directly. Request a Stock Reversal adjustment instead.")
    conn.execute("UPDATE erp_pm_stock_receipts SET status='CANCELLED' WHERE id=?", (int(receipt_id),))
    conn.commit()
    return dict(conn.execute("SELECT * FROM erp_pm_stock_receipts WHERE id=?", (int(receipt_id),)).fetchone())


def issue_pm_stock_v2(conn: sqlite3.Connection, body: dict, user: dict, *, ip: str = "") -> dict:
    core.ensure_pm_poshan_v2_schema(conn)
    b = body or {}
    edate = ops._parse_iso_date_opt(b.get("entry_date") or b.get("issue_date"), "entry_date") or core._today()
    sid = ops._active_session_id(conn, b.get("session_id"))
    _ensure_unlocked(conn, sid, edate)

    item_name = str(b.get("item_name") or "").strip()
    if not item_name:
        raise ValueError("Item Name is required.")
    qty_out = float(b.get("qty_out") or b.get("quantity") or 0)
    if qty_out <= 0:
        raise ValueError("Issue quantity must be greater than zero.")

    avail = _item_available_balance(conn, item_name)
    if qty_out > avail + 1e-6:
        raise ValueError(f"Insufficient stock for {item_name}: available {avail}, requested {qty_out}. Negative stock is blocked.")

    norm = _norm_info(conn, item_name)
    scat = str(b.get("stock_category") or norm.get("stock_category") or ("RICE" if item_name.lower() == "rice" else "OTHER_INGREDIENT")).strip().upper()
    unit = str(b.get("unit") or norm.get("unit") or "kg").strip()
    loc = str(b.get("store_location") or norm.get("store_location") or "MDM Main Store").strip()
    vno = str(b.get("voucher_no") or "").strip() or _next_voucher_no(conn, "PMI", "erp_pm_stock_ledger", edate)
    meal_date = ops._parse_iso_date_opt(b.get("meal_date"), "meal_date") or edate
    uname = user.get("username", "")

    cur = conn.execute(
        """INSERT INTO erp_pm_stock_ledger
           (session_id, entry_date, item_name, entry_type, qty_in, qty_out, unit, unit_cost, total_cost,
            vendor_or_ref, meal_id, remarks, entered_by,
            voucher_no, stock_category, store_location, issued_by, received_by, authorised_by, purpose, meal_date, tx_status)
           VALUES (?,?,?,'ISSUE',0,?,?,0,0,?,?,?,?,?,?,?,?,?,?,?,?,'CONFIRMED')""",
        (
            sid, edate, item_name, qty_out, unit, vno, b.get("meal_id"),
            str(b.get("remarks") or "").strip(), uname, vno, scat, loc,
            str(b.get("issued_by") or uname).strip(),
            str(b.get("received_by") or "Head Cook").strip(),
            str(b.get("authorised_by") or uname).strip(),
            str(b.get("purpose") or "Daily Mid-Day Meal Preparation").strip(),
            meal_date,
        ),
    )
    lid = cur.lastrowid
    ef.log_audit(
        conn, user=user, module_code="pm_poshan", action="PM_POSHAN_STOCK_ISSUE",
        entity_type="erp_pm_stock_ledger", entity_id=str(lid),
        summary=f"Issued PM POSHAN {item_name} -{qty_out} {unit} ({vno})", ip=ip,
    )
    conn.commit()
    return dict(conn.execute("SELECT * FROM erp_pm_stock_ledger WHERE id=?", (lid,)).fetchone())


def get_pm_stock_voucher(conn: sqlite3.Connection, kind: str, record_id: int) -> dict:
    core.ensure_pm_poshan_v2_schema(conn)
    k = str(kind or "RECEIPT").strip().upper()
    if k == "RECEIPT":
        r = conn.execute("SELECT * FROM erp_pm_stock_receipts WHERE id=?", (int(record_id),)).fetchone()
        if not r:
            raise LookupError("Receipt voucher not found.")
        return {"voucher_kind": "STOCK RECEIPT VOUCHER", "record": dict(r)}
    r = conn.execute("SELECT * FROM erp_pm_stock_ledger WHERE id=?", (int(record_id),)).fetchone()
    if not r:
        raise LookupError("Stock ledger voucher not found.")
    return {"voucher_kind": f"STOCK {r['entry_type']} VOUCHER", "record": dict(r)}


def export_pm_stock_voucher_pdf(conn: sqlite3.Connection, kind: str, record_id: int) -> tuple[bytes, str]:
    v = get_pm_stock_voucher(conn, kind, record_id)
    r = v["record"]
    vno = r.get("voucher_no") or f"PMV-{r['id']}"
    sch = admin_modules.get_school_profile(conn)
    sname = sch.get("school_name", "Fuleswari Girls' HS School")
    saddr = sch.get("school_address", "Sivasagar, Assam")
    lines = [
        (13.0, True, sname),
        (9.5, False, saddr),
        (11.5, True, f"PM POSHAN - {v['voucher_kind']}"),
        (9.0, False, "=" * 88),
        (9.5, True, f"Voucher No : {vno:<28} Date : {r.get('receipt_date') or r.get('entry_date') or '-'}"),
        (9.5, False, f"Category   : {r.get('stock_category') or '-'} | Store: {r.get('store_location') or 'MDM Main Store'}"),
        (9.5, False, "-" * 88),
        (10.0, True, f"Item Name  : {r.get('item_name')} ({r.get('item_code') or '-'})"),
        (9.5, False, f"Quantity   : {r.get('qty_received') or r.get('qty_in') or r.get('qty_out') or 0} {r.get('unit') or 'kg'}"),
    ]
    if "RECEIPT" in v["voucher_kind"]:
        lines.extend([
            (9.5, False, f"Unit Rate  : Rs. {float(r.get('unit_rate') or 0):.2f}    Total Amount: Rs. {float(r.get('total_amount') or 0):.2f}"),
            (9.5, False, f"Vendor     : {r.get('vendor_name') or '-'}"),
            (9.5, False, f"Challan No : {r.get('challan_no') or '-'}   Bill No: {r.get('bill_no') or '-'}"),
            (9.5, False, f"Status     : {r.get('status') or 'DRAFT'}   Confirmed By: {r.get('confirmed_by') or '-'}"),
        ])
    else:
        lines.extend([
            (9.5, False, f"Purpose    : {r.get('purpose') or '-'}"),
            (9.5, False, f"Issued By  : {r.get('issued_by') or r.get('entered_by') or '-'}   Received By: {r.get('received_by') or '-'}"),
            (9.5, False, f"Authorised : {r.get('authorised_by') or '-'}"),
        ])
    lines.extend([
        (9.5, False, f"Remarks    : {r.get('remarks') or '-'}"),
        (9.5, False, "-" * 88),
        (9.0, False, ""),
        (9.0, True, "Store In-Charge Signature               Head of Institution / Principal Signature"),
    ])
    pdf = dc.build_multipage_pdf(lines, portrait=True, footer_left=f"PM POSHAN Voucher {vno}")
    return pdf, f"{vno}.pdf"


# ---------------------------------------------------------------------------
# Principal-Approved Stock Adjustments & Reversals
# ---------------------------------------------------------------------------

def list_pm_stock_adjustments(conn: sqlite3.Connection, *, status: str = "") -> list[dict]:
    core.ensure_pm_poshan_v2_schema(conn)
    sql = "SELECT * FROM erp_pm_stock_adjustments WHERE 1=1"
    params: list = []
    if status:
        sql += " AND status=?"
        params.append(status.strip().upper())
    sql += " ORDER BY id DESC LIMIT 200"
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def request_pm_stock_adjustment(conn: sqlite3.Connection, body: dict, user: dict, *, ip: str = "") -> dict:
    core.ensure_pm_poshan_v2_schema(conn)
    b = body or {}
    sid = ops._active_session_id(conn, b.get("session_id"))
    adate = ops._parse_iso_date_opt(b.get("adj_date"), "adj_date") or core._today()
    _ensure_unlocked(conn, sid, adate)

    atype = str(b.get("adj_type") or "").strip().upper()
    if atype not in ("SHORTAGE", "EXCESS", "SPOILAGE", "REVERSAL"):
        raise ValueError("Adjustment type must be SHORTAGE, EXCESS, SPOILAGE, or REVERSAL.")
    reason = str(b.get("reason") or "").strip()
    if len(reason) < 3:
        raise ValueError("A clear audit reason is mandatory for stock adjustment requests.")

    ref_id = int(b["ref_ledger_id"]) if b.get("ref_ledger_id") else None
    item_name = str(b.get("item_name") or "").strip()
    unit = str(b.get("unit") or "").strip()
    qty_delta = float(b.get("qty_delta") or 0)

    if atype == "REVERSAL":
        if not ref_id:
            raise ValueError("ref_ledger_id is required for a REVERSAL request.")
        ref = conn.execute("SELECT * FROM erp_pm_stock_ledger WHERE id=?", (ref_id,)).fetchone()
        if not ref:
            raise LookupError("Referenced stock ledger entry not found.")
        if (ref["tx_status"] or "CONFIRMED") == "REVERSED":
            raise ValueError("This ledger entry has already been reversed.")
        item_name = ref["item_name"]
        unit = ref["unit"]
        qty_delta = round(float(ref["qty_out"] or 0) - float(ref["qty_in"] or 0), 3)
    else:
        if not item_name:
            raise ValueError("Item Name is required.")
        if qty_delta == 0:
            raise ValueError("Adjustment quantity cannot be zero.")
        qty_delta = abs(qty_delta) if atype == "EXCESS" else -abs(qty_delta)
        norm = _norm_info(conn, item_name)
        unit = unit or norm.get("unit") or "kg"

    cur = conn.execute(
        """INSERT INTO erp_pm_stock_adjustments
           (session_id, adj_date, item_name, adj_type, qty_delta, unit, ref_ledger_id, reason, status, requested_by)
           VALUES (?,?,?,?,?,?,?,?,'PENDING',?)""",
        (sid, adate, item_name, atype, qty_delta, unit or "kg", ref_id, reason, user.get("username", "")),
    )
    aid = cur.lastrowid
    ef.log_audit(
        conn, user=user, module_code="pm_poshan", action="PM_POSHAN_STOCK_ADJ_REQ",
        entity_type="erp_pm_stock_adjustments", entity_id=str(aid),
        summary=f"Requested {atype} adjustment on {item_name} ({qty_delta:+.3f} {unit})", ip=ip,
    )
    conn.commit()
    return dict(conn.execute("SELECT * FROM erp_pm_stock_adjustments WHERE id=?", (aid,)).fetchone())


def transition_pm_stock_adjustment(conn: sqlite3.Connection, adj_id: int, action: str, remarks: str, user: dict, *, ip: str = "") -> dict:
    core.ensure_pm_poshan_v2_schema(conn)
    if user.get("role") not in ("principal", "super_admin"):
        raise PermissionError("Only Principal or Administrator can approve or reject stock adjustments.")
    adj = conn.execute("SELECT * FROM erp_pm_stock_adjustments WHERE id=?", (int(adj_id),)).fetchone()
    if not adj:
        raise LookupError("Stock adjustment request not found.")
    if adj["status"] != "PENDING":
        raise ValueError(f"Adjustment request is already {adj['status']}.")
    act = str(action or "").strip().upper()
    if act not in ("APPROVE", "REJECT"):
        raise ValueError("Action must be APPROVE or REJECT.")

    ts = core._now_ts()
    uname = user.get("username", "")
    if act == "REJECT":
        if not str(remarks or "").strip():
            raise ValueError("Remarks are required when rejecting a stock adjustment.")
        conn.execute(
            "UPDATE erp_pm_stock_adjustments SET status='REJECTED', approved_by=?, approval_remarks=?, approved_at=? WHERE id=?",
            (uname, str(remarks).strip(), ts, int(adj_id)),
        )
        conn.commit()
        return dict(conn.execute("SELECT * FROM erp_pm_stock_adjustments WHERE id=?", (int(adj_id),)).fetchone())

    # APPROVE -> post immutable ledger entry
    _ensure_unlocked(conn, adj["session_id"] or ops._active_session_id(conn), adj["adj_date"])
    delta = float(adj["qty_delta"] or 0)
    avail = _item_available_balance(conn, adj["item_name"])
    if delta < 0 and abs(delta) > avail + 1e-6:
        raise ValueError(f"Cannot approve adjustment: resulting stock for {adj['item_name']} would be negative (available {avail}, deduction {abs(delta)}).")

    etype = "REVERSAL" if adj["adj_type"] == "REVERSAL" else "ADJUSTMENT"
    qin = round(delta, 3) if delta > 0 else 0.0
    qout = round(abs(delta), 3) if delta < 0 else 0.0
    norm = _norm_info(conn, adj["item_name"])
    scat = norm.get("stock_category") or ("RICE" if adj["item_name"].lower() == "rice" else "OTHER_INGREDIENT")
    vno = _next_voucher_no(conn, "PMA", "erp_pm_stock_ledger", adj["adj_date"])

    conn.execute(
        """INSERT INTO erp_pm_stock_ledger
           (session_id, entry_date, item_name, entry_type, qty_in, qty_out, unit, unit_cost, total_cost,
            vendor_or_ref, remarks, entered_by, voucher_no, stock_category, store_location,
            authorised_by, purpose, tx_status, reversed_entry_id)
           VALUES (?,?,?,?,?,?,?,0,0,?,?,?,?,?,?,?,?, 'CONFIRMED', ?)""",
        (
            adj["session_id"] or ops._active_session_id(conn), adj["adj_date"], adj["item_name"],
            etype, qin, qout, adj["unit"], vno, f"{adj['adj_type']}: {adj['reason']}", uname,
            vno, scat, norm.get("store_location") or "MDM Main Store", uname,
            f"Approved Stock {adj['adj_type']}", adj["ref_ledger_id"],
        ),
    )
    if adj["adj_type"] == "REVERSAL" and adj["ref_ledger_id"]:
        conn.execute("UPDATE erp_pm_stock_ledger SET tx_status='REVERSED' WHERE id=?", (int(adj["ref_ledger_id"]),))

    conn.execute(
        "UPDATE erp_pm_stock_adjustments SET status='APPROVED', approved_by=?, approval_remarks=?, approved_at=? WHERE id=?",
        (uname, str(remarks or "Approved by Principal").strip(), ts, int(adj_id)),
    )
    ef.log_audit(
        conn, user=user, module_code="pm_poshan", action="PM_POSHAN_STOCK_ADJ_APPROVE",
        entity_type="erp_pm_stock_adjustments", entity_id=str(adj_id),
        summary=f"Approved {adj['adj_type']} on {adj['item_name']} ({delta:+.3f} {adj['unit']})", ip=ip,
    )
    conn.commit()
    return dict(conn.execute("SELECT * FROM erp_pm_stock_adjustments WHERE id=?", (int(adj_id),)).fetchone())


# ---------------------------------------------------------------------------
# Food Grain Allocations & Expected vs Actual Variance
# ---------------------------------------------------------------------------

def list_pm_foodgrain_allocations(conn: sqlite3.Connection, *, financial_year: str = "", session_id: int | None = None) -> list[dict]:
    core.ensure_pm_poshan_v2_schema(conn)
    sql = "SELECT * FROM erp_pm_foodgrain_allocations WHERE 1=1"
    params: list = []
    if financial_year:
        sql += " AND financial_year=?"
        params.append(financial_year.strip())
    if session_id:
        sql += " AND session_id=?"
        params.append(int(session_id))
    sql += " ORDER BY id DESC LIMIT 200"
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def save_pm_foodgrain_allocation(conn: sqlite3.Connection, body: dict, user: dict, *, ip: str = "") -> dict:
    core.ensure_pm_poshan_v2_schema(conn)
    b = body or {}
    sid = ops._active_session_id(conn, b.get("session_id"))
    fy = str(b.get("financial_year") or core._current_fy()).strip()
    period = str(b.get("allocation_period") or "").strip()
    if not period:
        raise ValueError("Allocation Period (e.g. Q1 Apr-Jun 2026) is required.")
    item_name = str(b.get("item_name") or "Rice").strip()
    op_kg = float(b.get("opening_balance_kg") or 0)
    alloc_kg = float(b.get("allocated_qty_kg") or 0)
    rec_kg = float(b.get("received_qty_kg") or 0)
    if any(x < 0 for x in (op_kg, alloc_kg, rec_kg)):
        raise ValueError("Food grain quantities must be non-negative.")

    rdate = ops._parse_iso_date_opt(b.get("receipt_date"), "receipt_date") or core._today()
    challan = str(b.get("challan_no") or "").strip()
    cur = conn.execute(
        """INSERT INTO erp_pm_foodgrain_allocations
           (session_id, financial_year, allocation_period, item_name, opening_balance_kg, allocated_qty_kg,
            received_qty_kg, distribution_agency, challan_no, receipt_date, remarks, status, entered_by)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,'ACTIVE',?)""",
        (
            sid, fy, period, item_name, op_kg, alloc_kg, rec_kg,
            str(b.get("distribution_agency") or "FCI / State Civil Supplies").strip(),
            challan, rdate, str(b.get("remarks") or "").strip(), user.get("username", ""),
        ),
    )
    aid = cur.lastrowid
    if b.get("post_to_stock") and rec_kg > 0:
        _ensure_unlocked(conn, sid, rdate)
        vno = _next_voucher_no(conn, "PMG", "erp_pm_stock_ledger", rdate)
        conn.execute(
            """INSERT INTO erp_pm_stock_ledger
               (session_id, entry_date, item_name, entry_type, qty_in, qty_out, unit, unit_cost, total_cost,
                vendor_or_ref, vendor_name, remarks, entered_by, voucher_no, stock_category, challan_no, store_location, received_by, tx_status)
               VALUES (?,?,?,'PURCHASE',?,0,'kg',0,0,?,?,?,?,?,'RICE',?,'MDM Main Store',?,'CONFIRMED')""",
            (
                sid, rdate, item_name, rec_kg, vno,
                str(b.get("distribution_agency") or "FCI / State Civil Supplies").strip(),
                f"Food grain receipt ({period})", user.get("username", ""), vno, challan, user.get("username", ""),
            ),
        )
    ef.log_audit(conn, user=user, module_code="pm_poshan", action="PM_POSHAN_GRAIN_SAVE", entity_type="erp_pm_foodgrain_allocations", entity_id=str(aid), summary=f"Saved grain allocation {period}: {item_name} rec {rec_kg} kg", ip=ip)
    conn.commit()
    return dict(conn.execute("SELECT * FROM erp_pm_foodgrain_allocations WHERE id=?", (aid,)).fetchone())


def get_pm_foodgrain_variance(conn: sqlite3.Connection, *, date_from: str = "", date_to: str = "", session_id: int | None = None) -> dict:
    core.ensure_pm_poshan_v2_schema(conn)
    df, dt = ops._validate_date_range(date_from, date_to)
    sid = ops._active_session_id(conn, session_id)
    norm_row = conn.execute("SELECT * FROM erp_pm_norms WHERE LOWER(item_name)='rice'").fetchone()
    up_g = float(norm_row["upper_primary_per_student_g"] if norm_row else 150.0)
    pr_g = float(norm_row["primary_per_student_g"] if norm_row else 100.0)

    sql = "SELECT * FROM erp_pm_daily_meals WHERE session_id=?"
    params: list = [sid]
    if df:
        sql += " AND meal_date >= ?"
        params.append(df)
    if dt:
        sql += " AND meal_date <= ?"
        params.append(dt)
    sql += " ORDER BY meal_date ASC"

    rows = []
    tot_expected = 0.0
    tot_actual = 0.0
    for r in conn.execute(sql, params).fetchall():
        d = dict(r)
        band = (d.get("grade_band") or "UPPER_PRIMARY").upper()
        g_rate = pr_g if band == "PRIMARY" else up_g
        meals = int(d.get("meals_served") or 0)
        exp_kg = round((meals * g_rate) / 1000.0, 3)
        act_kg = round(float(d.get("rice_consumed_kg") or 0), 3)
        var_kg = round(act_kg - exp_kg, 3)
        tot_expected = round(tot_expected + exp_kg, 3)
        tot_actual = round(tot_actual + act_kg, 3)
        rows.append({
            "meal_date": d["meal_date"],
            "classes_served": d["classes_served"],
            "meals_served": meals,
            "norm_g_per_student": g_rate,
            "expected_kg": exp_kg,
            "actual_kg": act_kg,
            "variance_kg": var_kg,
            "variance_status": "OVER" if var_kg > 0.05 else ("UNDER" if var_kg < -0.05 else "ON_NORM"),
        })

    return {
        "date_from": df,
        "date_to": dt,
        "norm_upper_primary_g": up_g,
        "norm_primary_g": pr_g,
        "total_expected_kg": tot_expected,
        "total_actual_kg": tot_actual,
        "total_variance_kg": round(tot_actual - tot_expected, 3),
        "daily_rows": rows,
        "note": "Actual consumption is taken strictly from recorded meal/stock entries and is never overwritten.",
    }


# ---------------------------------------------------------------------------
# Fund Management, Approval Gate & Supporting Bills
# ---------------------------------------------------------------------------

def get_pm_fund_summary_v2(conn: sqlite3.Connection, *, financial_year: str = "", session_id: int | None = None) -> dict:
    core.ensure_pm_poshan_v2_schema(conn)
    sid = ops._active_session_id(conn, session_id)
    sql = "SELECT * FROM erp_pm_fund_ledger WHERE session_id=?"
    params: list = [sid]
    if financial_year:
        sql += " AND (COALESCE(financial_year,'')='' OR financial_year=?)"
        params.append(financial_year.strip())
    rows = [dict(r) for r in conn.execute(sql, params).fetchall()]

    opening = 0.0
    received = 0.0
    approved_exp = 0.0
    refunds = 0.0
    pending_exp = 0.0
    by_head: dict[str, float] = {}

    for r in rows:
        amt = float(r["amount"] or 0)
        head = (r["fund_head"] or "OTHER_EXPENSE").upper()
        direction = (r["entry_direction"] or "OUT").upper()
        status = (r.get("approval_status") or "APPROVED").upper()
        if status == "REJECTED":
            continue
        if direction == "IN":
            if status in ("APPROVED", ""):
                if head == "OPENING_FUND":
                    opening += amt
                else:
                    received += amt
                by_head[head] = round(by_head.get(head, 0.0) + amt, 2)
        else:
            if status == "APPROVED":
                if head == "REFUND":
                    refunds += amt
                else:
                    approved_exp += amt
                by_head[head] = round(by_head.get(head, 0.0) + amt, 2)
            elif status in ("DRAFT", "SUBMITTED", "VERIFIED"):
                pending_exp += amt

    available = round(opening + received - approved_exp - refunds, 2)
    return {
        "session_id": sid,
        "financial_year": financial_year or core._current_fy(),
        "opening_fund": round(opening, 2),
        "total_received": round(received, 2),
        "total_in": round(opening + received, 2),
        "total_approved_expenditure": round(approved_exp, 2),
        "total_refunds": round(refunds, 2),
        "total_out": round(approved_exp + refunds, 2),
        "pending_expenditure": round(pending_exp, 2),
        "available_balance": available,
        "utilization_pct": round((approved_exp / (opening + received) * 100.0), 2) if (opening + received) > 0 else 0.0,
        "by_head": by_head,
    }


def list_pm_fund_entries_v2(
    conn: sqlite3.Connection,
    *,
    financial_year: str = "",
    fund_head: str = "",
    approval_status: str = "",
    date_from: str = "",
    date_to: str = "",
    voucher_no: str = "",
    limit: int = 200,
) -> list[dict]:
    core.ensure_pm_poshan_v2_schema(conn)
    df, dt = ops._validate_date_range(date_from, date_to)
    sql = "SELECT * FROM erp_pm_fund_ledger WHERE 1=1"
    params: list = []
    if financial_year:
        sql += " AND financial_year=?"
        params.append(financial_year.strip())
    if fund_head:
        sql += " AND fund_head=?"
        params.append(fund_head.strip().upper())
    if approval_status:
        sql += " AND COALESCE(approval_status,'APPROVED')=?"
        params.append(approval_status.strip().upper())
    if voucher_no:
        sql += " AND LOWER(voucher_no) LIKE LOWER(?)"
        params.append(f"%{voucher_no.strip()}%")
    if df:
        sql += " AND entry_date >= ?"
        params.append(df)
    if dt:
        sql += " AND entry_date <= ?"
        params.append(dt)
    sql += " ORDER BY entry_date DESC, id DESC LIMIT ?"
    params.append(max(1, min(int(limit or 200), 500)))
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def save_pm_fund_entry_v2(conn: sqlite3.Connection, body: dict, user: dict, *, ip: str = "") -> dict:
    core.ensure_pm_poshan_v2_schema(conn)
    b = body or {}
    sid = ops._active_session_id(conn, b.get("session_id"))
    edate = ops._parse_iso_date_opt(b.get("entry_date"), "entry_date") or core._today()
    _ensure_unlocked(conn, sid, edate)

    head = str(b.get("fund_head") or "COOKING_COST").strip().upper()
    direction = str(b.get("entry_direction") or ("IN" if head in ("OPENING_FUND", "GRANT_RECEIVED") else "OUT")).strip().upper()
    if direction not in ("IN", "OUT"):
        raise ValueError("Entry direction must be IN or OUT.")
    valid_heads = {h for h, _, _ in core.PM_FUND_CATEGORIES}
    if head not in valid_heads:
        raise ValueError("Invalid fund category.")
    amount = round(float(b.get("amount") or 0), 2)
    if amount <= 0:
        raise ValueError("Fund amount must be positive.")

    fy = str(b.get("financial_year") or core._current_fy()).strip()
    vno = str(b.get("voucher_no") or "").strip() or _next_voucher_no(conn, "PMF", "erp_pm_fund_ledger", edate)
    dup = conn.execute("SELECT id FROM erp_pm_fund_ledger WHERE session_id=? AND voucher_no=?", (sid, vno)).fetchone()
    if dup:
        raise ValueError(f"Duplicate voucher number '{vno}' in active session.")

    role = user.get("role", "")
    # Grants & Principal entries can approve directly when requested; Operator OUT expenditures start as SUBMITTED/DRAFT
    req_status = str(b.get("approval_status") or "").strip().upper()
    if direction == "IN":
        ap_status = "APPROVED" if (role in ("principal", "super_admin") or req_status == "APPROVED") else "SUBMITTED"
    else:
        if req_status == "APPROVED" and role in ("principal", "super_admin"):
            ap_status = "APPROVED"
        elif req_status == "DRAFT":
            ap_status = "DRAFT"
        else:
            ap_status = "SUBMITTED"

    if direction == "OUT" and ap_status == "APPROVED":
        bal = get_pm_fund_summary_v2(conn, session_id=sid)["available_balance"]
        if amount > bal + 0.01:
            raise ValueError(f"Insufficient available PM POSHAN fund balance (Rs. {bal:.2f}) for expenditure Rs. {amount:.2f}.")

    uname = user.get("username", "")
    ts = core._now_ts()
    cur = conn.execute(
        """INSERT INTO erp_pm_fund_ledger
           (session_id, entry_date, voucher_no, entry_direction, fund_head, amount, party_vendor, bill_no, remarks,
            created_by, financial_year, scheme_component, sanction_order_no, sanction_date, payment_ref, bank_ref,
            bill_date, approval_status, approved_by, approved_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            sid, edate, vno, direction, head, amount,
            str(b.get("party_vendor") or "").strip(), str(b.get("bill_no") or "").strip(),
            str(b.get("remarks") or "").strip(), uname, fy,
            str(b.get("scheme_component") or dict((x, l) for x, l, _ in core.PM_FUND_CATEGORIES).get(head, head)).strip(),
            str(b.get("sanction_order_no") or "").strip(), ops._parse_iso_date_opt(b.get("sanction_date"), "sanction_date") or "",
            str(b.get("payment_ref") or "").strip(), str(b.get("bank_ref") or "").strip(),
            ops._parse_iso_date_opt(b.get("bill_date"), "bill_date") or "",
            ap_status, uname if ap_status == "APPROVED" else "", ts if ap_status == "APPROVED" else "",
        ),
    )
    fid = cur.lastrowid
    ef.log_audit(
        conn, user=user, module_code="pm_poshan", action="PM_POSHAN_FUND_SAVE",
        entity_type="erp_pm_fund_ledger", entity_id=str(fid),
        summary=f"Recorded PM POSHAN fund {direction} {vno} ({head}) Rs. {amount:.2f} [{ap_status}]", ip=ip,
    )
    conn.commit()
    return dict(conn.execute("SELECT * FROM erp_pm_fund_ledger WHERE id=?", (fid,)).fetchone())


def transition_pm_fund_entry(conn: sqlite3.Connection, entry_id: int, action: str, remarks: str, user: dict, *, ip: str = "") -> dict:
    core.ensure_pm_poshan_v2_schema(conn)
    row = conn.execute("SELECT * FROM erp_pm_fund_ledger WHERE id=?", (int(entry_id),)).fetchone()
    if not row:
        raise LookupError("Fund voucher not found.")
    act = str(action or "").strip().upper()
    role = user.get("role", "")
    uname = user.get("username", "")
    ts = core._now_ts()

    if act == "SUBMIT":
        if (row["approval_status"] or "DRAFT") != "DRAFT":
            raise ValueError("Only DRAFT vouchers can be submitted.")
        conn.execute("UPDATE erp_pm_fund_ledger SET approval_status='SUBMITTED' WHERE id=?", (int(entry_id),))
    elif act == "VERIFY":
        if role not in ("office", "principal", "super_admin"):
            raise PermissionError("Only Office or Principal can verify fund vouchers.")
        if (row["approval_status"] or "") not in ("DRAFT", "SUBMITTED"):
            raise ValueError("Voucher is not awaiting verification.")
        conn.execute("UPDATE erp_pm_fund_ledger SET approval_status='VERIFIED', verified_by=? WHERE id=?", (uname, int(entry_id)))
    elif act == "APPROVE":
        if role not in ("principal", "super_admin"):
            raise PermissionError("Only Principal or Administrator can approve expenditure vouchers.")
        if (row["approval_status"] or "") not in ("DRAFT", "SUBMITTED", "VERIFIED"):
            raise ValueError("Voucher is already finalized.")
        if row["entry_direction"] == "OUT":
            bal = get_pm_fund_summary_v2(conn, session_id=row["session_id"])["available_balance"]
            if float(row["amount"] or 0) > bal + 0.01:
                raise ValueError(f"Insufficient available PM POSHAN fund balance (Rs. {bal:.2f}) to approve Rs. {float(row['amount']):.2f}.")
        conn.execute(
            "UPDATE erp_pm_fund_ledger SET approval_status='APPROVED', approved_by=?, approved_at=?, approval_remarks=? WHERE id=?",
            (uname, ts, str(remarks or "Approved").strip(), int(entry_id)),
        )
    elif act == "REJECT":
        if role not in ("principal", "super_admin"):
            raise PermissionError("Only Principal or Administrator can reject fund vouchers.")
        if not str(remarks or "").strip():
            raise ValueError("Remarks are mandatory when rejecting a fund voucher.")
        conn.execute(
            "UPDATE erp_pm_fund_ledger SET approval_status='REJECTED', approved_by=?, approved_at=?, approval_remarks=? WHERE id=?",
            (uname, ts, str(remarks).strip(), int(entry_id)),
        )
    else:
        raise ValueError("Invalid action. Use SUBMIT, VERIFY, APPROVE, or REJECT.")

    ef.log_audit(conn, user=user, module_code="pm_poshan", action=f"PM_POSHAN_FUND_{act}", entity_type="erp_pm_fund_ledger", entity_id=str(entry_id), summary=f"{act} fund voucher {row['voucher_no']}", ip=ip)
    conn.commit()
    return dict(conn.execute("SELECT * FROM erp_pm_fund_ledger WHERE id=?", (int(entry_id),)).fetchone())


def upload_pm_v2_supporting_doc(conn: sqlite3.Connection, target_type: str, target_id: int, body: dict, user: dict, *, ip: str = "") -> dict:
    core.ensure_pm_poshan_v2_schema(conn)
    b = body or {}
    t = str(target_type or "FUND").strip().upper()
    table = "erp_pm_stock_receipts" if t == "RECEIPT" else "erp_pm_fund_ledger"
    row = conn.execute(f"SELECT id, voucher_no FROM {table} WHERE id=?", (int(target_id),)).fetchone()
    if not row:
        raise LookupError(f"{t} record not found.")
    doc = ops._store_vault_attachment(
        conn,
        module_code="PM_POSHAN",
        entity_type=table,
        entity_id=str(target_id),
        subdir="pm_poshan_bills",
        filename=str(b.get("filename") or ""),
        content_base64=str(b.get("content_base64") or ""),
        allowed_exts=BILL_ALLOWED_EXTS,
        max_bytes=BILL_MAX_BYTES,
        audit_action="PM_POSHAN_BILL_UPLOAD",
        audit_summary_prefix=f"Uploaded PM POSHAN supporting bill for {row['voucher_no']}",
        user=user,
        ip=ip,
    )
    conn.execute(f"UPDATE {table} SET supporting_doc_id=? WHERE id=?", (doc["id"], int(target_id)))
    conn.commit()
    return doc


def download_pm_v2_supporting_doc(conn: sqlite3.Connection, doc_id: int, user: dict, *, ip: str = "") -> tuple[bytes, str, str]:
    core.ensure_pm_poshan_v2_schema(conn)
    return ops._read_vault_attachment(
        conn, doc_id=int(doc_id), module_code="PM_POSHAN", label="PM POSHAN Supporting Bill", user=user, ip=ip
    )


# ---------------------------------------------------------------------------
# Cook-Cum-Helper (CCH) Staff Registry & Monthly Attendance / Honorarium
# ---------------------------------------------------------------------------

def list_pm_cch_staff(conn: sqlite3.Connection, *, active_only: bool = False) -> list[dict]:
    core.ensure_pm_poshan_v2_schema(conn)
    sql = "SELECT * FROM erp_pm_cch_staff"
    if active_only:
        sql += " WHERE is_active=1"
    sql += " ORDER BY full_name ASC"
    return [dict(r) for r in conn.execute(sql).fetchall()]


def save_pm_cch_staff(conn: sqlite3.Connection, body: dict, user: dict, *, staff_id: int | None = None, ip: str = "") -> dict:
    core.ensure_pm_poshan_v2_schema(conn)
    b = body or {}
    full_name = str(b.get("full_name") or "").strip()
    if not full_name:
        raise ValueError("Cook-Cum-Helper full name is required.")
    hon = float(b.get("monthly_honorarium") if b.get("monthly_honorarium") not in (None, "") else 1000)
    if hon < 0:
        raise ValueError("Monthly honorarium cannot be negative.")
    sid = int(staff_id) if staff_id else (int(b["id"]) if b.get("id") else None)
    if sid:
        existing = conn.execute("SELECT * FROM erp_pm_cch_staff WHERE id=?", (sid,)).fetchone()
        if not existing:
            raise LookupError("Cook-Cum-Helper record not found.")
        code = str(b.get("staff_code") or existing["staff_code"]).strip().upper()
        conn.execute(
            """UPDATE erp_pm_cch_staff SET
                   staff_code=?, full_name=?, designation=?, phone=?, joining_date=?,
                   monthly_honorarium=?, is_active=?, remarks=?
               WHERE id=?""",
            (
                code, full_name, str(b.get("designation") or "Cook-Cum-Helper").strip(),
                str(b.get("phone") or "").strip(), ops._parse_iso_date_opt(b.get("joining_date"), "joining_date") or "",
                hon, 1 if b.get("is_active", True) else 0, str(b.get("remarks") or "").strip(), sid,
            ),
        )
    else:
        cnt = conn.execute("SELECT COUNT(*) FROM erp_pm_cch_staff").fetchone()[0] + 1
        code = str(b.get("staff_code") or f"CCH-{cnt:03d}").strip().upper()
        if conn.execute("SELECT 1 FROM erp_pm_cch_staff WHERE staff_code=?", (code,)).fetchone():
            raise ValueError(f"Staff code '{code}' already exists.")
        cur = conn.execute(
            """INSERT INTO erp_pm_cch_staff
               (staff_code, full_name, designation, phone, joining_date, monthly_honorarium, is_active, remarks)
               VALUES (?,?,?,?,?,?,?,?)""",
            (
                code, full_name, str(b.get("designation") or "Cook-Cum-Helper").strip(),
                str(b.get("phone") or "").strip(), ops._parse_iso_date_opt(b.get("joining_date"), "joining_date") or "",
                hon, 1 if b.get("is_active", True) else 0, str(b.get("remarks") or "").strip(),
            ),
        )
        sid = cur.lastrowid
    ef.log_audit(conn, user=user, module_code="pm_poshan", action="PM_POSHAN_CCH_SAVE", entity_type="erp_pm_cch_staff", entity_id=str(sid), summary=f"Saved Cook-Cum-Helper {full_name}", ip=ip)
    conn.commit()
    return dict(conn.execute("SELECT * FROM erp_pm_cch_staff WHERE id=?", (sid,)).fetchone())


def list_pm_cch_attendance(conn: sqlite3.Connection, *, month_key: str = "") -> list[dict]:
    core.ensure_pm_poshan_v2_schema(conn)
    sql = """
        SELECT s.id AS cch_id, s.staff_code, s.full_name, s.designation, s.monthly_honorarium, s.is_active,
               a.id AS attendance_id, COALESCE(a.month_key, ?) AS month_key,
               COALESCE(a.working_days, 0) AS working_days,
               COALESCE(a.days_present, 0) AS days_present,
               COALESCE(a.honorarium_due, s.monthly_honorarium) AS honorarium_due,
               COALESCE(a.honorarium_paid, 0) AS honorarium_paid,
               COALESCE(a.payment_status, 'PENDING') AS payment_status,
               COALESCE(a.payment_ref, '') AS payment_ref,
               COALESCE(a.remarks, '') AS remarks
        FROM erp_pm_cch_staff s
        LEFT JOIN erp_pm_cch_attendance a ON a.cch_id = s.id AND a.month_key = ?
        WHERE s.is_active = 1
        ORDER BY s.full_name ASC
    """
    mk = month_key.strip() or core._today()[:7]
    return [dict(r) for r in conn.execute(sql, (mk, mk)).fetchall()]


def save_pm_cch_attendance(conn: sqlite3.Connection, body: dict, user: dict, *, ip: str = "") -> dict:
    core.ensure_pm_poshan_v2_schema(conn)
    b = body or {}
    cid = int(b.get("cch_id") or 0)
    staff = conn.execute("SELECT * FROM erp_pm_cch_staff WHERE id=?", (cid,)).fetchone()
    if not staff:
        raise LookupError("Cook-Cum-Helper not found.")
    mk = str(b.get("month_key") or core._today()[:7]).strip()
    if len(mk) != 7:
        raise ValueError("month_key must be YYYY-MM.")
    wd = int(b.get("working_days") or 0)
    dp = int(b.get("days_present") or 0)
    if wd < 0 or dp < 0:
        raise ValueError("Working days and days present cannot be negative.")
    if wd > 0 and dp > wd:
        raise ValueError("Days present cannot exceed working days.")
    due = float(b.get("honorarium_due") if b.get("honorarium_due") not in (None, "") else (staff["monthly_honorarium"] or 1000))
    paid = float(b.get("honorarium_paid") or 0)
    pstat = str(b.get("payment_status") or ("PAID" if paid >= due and paid > 0 else "PENDING")).strip().upper()
    if pstat not in ("PENDING", "SUBMITTED", "PAID"):
        pstat = "PENDING"
    conn.execute(
        """INSERT INTO erp_pm_cch_attendance
           (cch_id, month_key, working_days, days_present, honorarium_due, honorarium_paid, payment_status, payment_ref, remarks, updated_by, updated_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,CURRENT_TIMESTAMP)
           ON CONFLICT(cch_id, month_key) DO UPDATE SET
               working_days=excluded.working_days, days_present=excluded.days_present,
               honorarium_due=excluded.honorarium_due, honorarium_paid=excluded.honorarium_paid,
               payment_status=excluded.payment_status, payment_ref=excluded.payment_ref,
               remarks=excluded.remarks, updated_by=excluded.updated_by, updated_at=CURRENT_TIMESTAMP""",
        (cid, mk, wd, dp, due, paid, pstat, str(b.get("payment_ref") or "").strip(), str(b.get("remarks") or "").strip(), user.get("username", "")),
    )
    ef.log_audit(conn, user=user, module_code="pm_poshan", action="PM_POSHAN_CCH_ATT", entity_type="erp_pm_cch_attendance", entity_id=f"{cid}:{mk}", summary=f"Updated CCH attendance {staff['full_name']} ({mk}): {dp}/{wd} days, {pstat}", ip=ip)
    conn.commit()
    return dict(conn.execute("SELECT * FROM erp_pm_cch_attendance WHERE cch_id=? AND month_key=?", (cid, mk)).fetchone())
