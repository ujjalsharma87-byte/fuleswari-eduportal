"""Assets & Inventory Management (Part B): Item Catalog, Stock Receipts, Issues, Returns, Adjustments & Ledger."""

import datetime
import re
import sqlite3

import admin_modules
from . import admin_ops as ops
from . import assets as ast
from . import foundation as ef


def _today() -> str:
    return datetime.date.today().isoformat()


def _now_ts() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def _post_ledger_tx(
    conn: sqlite3.Connection,
    *,
    item_id: int,
    session_id: int | None,
    tx_date: str,
    voucher_no: str,
    tx_type: str,
    tx_ref_id: int,
    qty_in: float = 0.0,
    qty_out: float = 0.0,
    qty_returned: float = 0.0,
    qty_adjusted: float = 0.0,
    location: str = "",
    entered_by: str = "",
    remarks: str = "",
) -> dict:
    item = conn.execute("SELECT * FROM erp_inventory_items WHERE id=?", (int(item_id),)).fetchone()
    if not item:
        raise LookupError("Inventory item not found.")
    opening = round(float(item["current_balance"] or 0.0), 4)
    closing = round(opening + float(qty_in) + float(qty_returned) - float(qty_out) + float(qty_adjusted), 4)
    if closing < -1e-9:
        raise ValueError(
            f"Insufficient stock for '{item['item_name']}' ({item['item_code']}): available {opening} {item['unit']}, requested {qty_out or abs(qty_adjusted)}."
        )
    closing = max(0.0, closing)
    conn.execute(
        "UPDATE erp_inventory_items SET current_balance=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
        (closing, int(item_id)),
    )
    cur = conn.execute(
        """INSERT INTO erp_stock_ledger (
               session_id, tx_date, item_id, voucher_no, tx_type, tx_ref_id,
               opening_balance, qty_in, qty_out, qty_returned, qty_adjusted, closing_balance,
               unit, location, entered_by, remarks
           ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            session_id, tx_date, int(item_id), voucher_no, tx_type, int(tx_ref_id),
            opening, float(qty_in), float(qty_out), float(qty_returned), float(qty_adjusted), closing,
            item["unit"] or "Nos", location or item["store_location"] or "Central Store Room",
            entered_by, remarks,
        ),
    )
    return dict(conn.execute("SELECT * FROM erp_stock_ledger WHERE id=?", (cur.lastrowid,)).fetchone())


# --------------------------------------------------------------------------- Inventory Items & Alerts
def list_inventory_items(conn: sqlite3.Connection, *, category: str | None = None, item_type: str | None = None, q: str | None = None, low_only: bool = False) -> list[dict]:
    ast.ensure_assets_schema(conn)
    where = ["is_active = 1"]
    args = []
    if category:
        where.append("UPPER(category) = ?")
        args.append(category.strip().upper())
    if item_type:
        where.append("UPPER(item_type) = ?")
        args.append(item_type.strip().upper())
    if q:
        pat = f"%{q.strip()}%"
        where.append("(item_code LIKE ? OR item_name LIKE ? OR category LIKE ? OR store_location LIKE ?)")
        args.extend([pat, pat, pat, pat])
    if low_only:
        where.append("current_balance <= min_stock_level")
    rows = conn.execute(
        f"""SELECT *,
                   CASE
                       WHEN current_balance <= 0 THEN 'OUT_OF_STOCK'
                       WHEN current_balance <= min_stock_level THEN 'LOW_STOCK'
                       ELSE 'IN_STOCK'
                   END AS stock_status
            FROM erp_inventory_items WHERE {' AND '.join(where)}
            ORDER BY CASE WHEN current_balance <= 0 THEN 0 WHEN current_balance <= min_stock_level THEN 1 ELSE 2 END, item_name ASC""",
        args,
    ).fetchall()
    return [dict(r) for r in rows]


def save_inventory_item(conn: sqlite3.Connection, data: dict, user: dict, *, ip: str = "") -> dict:
    ast.ensure_assets_schema(conn)
    b = data or {}
    name = str(b.get("item_name") or "").strip()
    if not name or len(name) < 2:
        raise ValueError("Item name is required (at least 2 characters).")
    itype = str(b.get("item_type") or "CONSUMABLE").strip().upper()
    if itype not in ("CONSUMABLE", "NON_CONSUMABLE"):
        raise ValueError("item_type must be CONSUMABLE or NON_CONSUMABLE.")
    min_lvl = float(b.get("min_stock_level") if b.get("min_stock_level") not in (None, "") else 5)
    if min_lvl < 0:
        raise ValueError("min_stock_level cannot be negative.")
    ucost = float(b.get("unit_cost_ref") or 0)
    if ucost < 0:
        raise ValueError("unit_cost_ref cannot be negative.")

    item_id = int(b["id"]) if b.get("id") else None
    existing = conn.execute("SELECT * FROM erp_inventory_items WHERE id=?", (item_id,)).fetchone() if item_id else None
    code = str(b.get("item_code") or (existing["item_code"] if existing else "")).strip().upper()
    if not code:
        seq = conn.execute("SELECT COUNT(*) FROM erp_inventory_items").fetchone()[0] + 1
        while True:
            cand = f"STK-{seq:04d}"
            if not conn.execute("SELECT 1 FROM erp_inventory_items WHERE LOWER(item_code)=LOWER(?)", (cand,)).fetchone():
                code = cand
                break
            seq += 1

    dup = conn.execute(
        "SELECT id FROM erp_inventory_items WHERE LOWER(item_code)=LOWER(?) AND (? IS NULL OR id != ?)",
        (code, existing["id"] if existing else None, existing["id"] if existing else -1),
    ).fetchone()
    if dup:
        raise ValueError(f"Item code '{code}' already exists.")

    cat = str(b.get("category") or "STATIONERY").strip().upper()
    unit = str(b.get("unit") or "Nos").strip()
    loc = str(b.get("store_location") or "Central Store Room").strip()
    exp = str(b.get("expiry_date") or "").strip()
    rem = str(b.get("remarks") or "").strip()

    if existing:
        conn.execute(
            """UPDATE erp_inventory_items
               SET item_name=?, category=?, item_type=?, unit=?, min_stock_level=?,
                   store_location=?, expiry_date=?, unit_cost_ref=?, remarks=?, updated_at=CURRENT_TIMESTAMP
               WHERE id=?""",
            (name, cat, itype, unit, min_lvl, loc, exp, ucost, rem, existing["id"]),
        )
        iid = existing["id"]
    else:
        open_bal = float(b.get("opening_balance") or 0)
        if open_bal < 0:
            raise ValueError("opening_balance cannot be negative.")
        cur = conn.execute(
            """INSERT INTO erp_inventory_items
                   (item_code, item_name, category, item_type, unit, min_stock_level, current_balance, store_location, expiry_date, unit_cost_ref, remarks, created_by)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (code, name, cat, itype, unit, min_lvl, 0.0, loc, exp, ucost, rem, user.get("username", "")),
        )
        iid = cur.lastrowid
        if open_bal > 0:
            _post_ledger_tx(
                conn, item_id=iid, session_id=ast._act_session_id(conn), tx_date=_today(),
                voucher_no=f"OPEN-{code}", tx_type="OPENING", tx_ref_id=iid, qty_in=open_bal,
                location=loc, entered_by=user.get("username", ""), remarks="Initial opening stock",
            )

    row = dict(conn.execute("SELECT * FROM erp_inventory_items WHERE id=?", (iid,)).fetchone())
    ef.log_audit(conn, user=user, module_code="office", action="INVENTORY_ITEM_SAVE", entity_type="erp_inventory_items", entity_id=str(iid), summary=f"Saved inventory item {code} ({name})", after=row, ip=ip)
    conn.commit()
    return row


def get_stock_alerts(conn: sqlite3.Connection) -> dict:
    ast.ensure_assets_schema(conn)
    soon = (datetime.date.today() + datetime.timedelta(days=30)).isoformat()
    low = [dict(r) for r in conn.execute("SELECT * FROM erp_inventory_items WHERE is_active=1 AND current_balance > 0 AND current_balance <= min_stock_level ORDER BY current_balance ASC").fetchall()]
    out = [dict(r) for r in conn.execute("SELECT * FROM erp_inventory_items WHERE is_active=1 AND current_balance <= 0 ORDER BY item_name ASC").fetchall()]
    exp = [dict(r) for r in conn.execute("SELECT * FROM erp_inventory_items WHERE is_active=1 AND expiry_date != '' AND expiry_date <= ? ORDER BY expiry_date ASC", (soon,)).fetchall()]
    pen_rcpt = [dict(r) for r in conn.execute("SELECT r.*, i.item_name FROM erp_stock_receipts r JOIN erp_inventory_items i ON i.id=r.item_id WHERE r.status IN ('DRAFT','SUBMITTED') ORDER BY r.id DESC").fetchall()]
    pen_iss = [dict(r) for r in conn.execute("SELECT si.*, i.item_name FROM erp_stock_issues si JOIN erp_inventory_items i ON i.id=si.item_id WHERE si.status='REQUESTED' ORDER BY si.id DESC").fetchall()]
    disc = [dict(r) for r in conn.execute("SELECT d.*, a.asset_code, a.asset_name FROM erp_asset_discrepancies d JOIN erp_school_assets a ON a.id=d.asset_id WHERE d.status IN ('OPEN','IN_REVIEW') ORDER BY d.id DESC").fetchall()]
    return {
        "low_stock": low,
        "out_of_stock": out,
        "expiring_soon": exp,
        "pending_receipts": pen_rcpt,
        "pending_issues": pen_iss,
        "open_discrepancies": disc,
        "total_alerts": len(low) + len(out) + len(exp) + len(pen_rcpt) + len(pen_iss) + len(disc),
    }


# --------------------------------------------------------------------------- Stock Receipts (Draft -> Submit -> Verify)
def list_stock_receipts(conn: sqlite3.Connection, *, status: str | None = None, item_id: int | None = None) -> list[dict]:
    ast.ensure_assets_schema(conn)
    where = ["1=1"]
    args = []
    if status:
        where.append("r.status = ?")
        args.append(status.strip().upper())
    if item_id:
        where.append("r.item_id = ?")
        args.append(int(item_id))
    return [
        dict(r)
        for r in conn.execute(
            f"""SELECT r.*, i.item_code, i.item_name, i.unit, i.category AS item_category
                FROM erp_stock_receipts r
                JOIN erp_inventory_items i ON i.id = r.item_id
                WHERE {' AND '.join(where)}
                ORDER BY CASE r.status WHEN 'SUBMITTED' THEN 0 WHEN 'DRAFT' THEN 1 ELSE 2 END, r.id DESC LIMIT 300""",
            args,
        ).fetchall()
    ]


def save_stock_receipt(conn: sqlite3.Connection, data: dict, user: dict, *, ip: str = "") -> dict:
    ast.ensure_assets_schema(conn)
    b = data or {}
    item_id = int(b.get("item_id") or 0)
    item = conn.execute("SELECT * FROM erp_inventory_items WHERE id=?", (item_id,)).fetchone()
    if not item:
        raise LookupError("Inventory item not found.")
    qty = float(b.get("qty_received") or 0)
    if qty <= 0:
        raise ValueError("qty_received must be greater than zero.")
    ucost = float(b.get("unit_cost") if b.get("unit_cost") not in (None, "") else (item["unit_cost_ref"] or 0))
    if ucost < 0:
        raise ValueError("unit_cost cannot be negative.")
    tcost = round(float(b.get("total_cost") if b.get("total_cost") not in (None, "") else (qty * ucost)), 2)

    rdate = str(b.get("receipt_date") or _today()).strip()
    sid = ast._act_session_id(conn, b.get("session_id"))
    init_stat = "DRAFT" if b.get("as_draft") else "SUBMITTED"
    seq = conn.execute("SELECT COUNT(*) FROM erp_stock_receipts").fetchone()[0] + 1
    rcpt_no = str(b.get("receipt_no") or "").strip() or f"SR-{datetime.date.today().year}-{seq:04d}"
    while conn.execute("SELECT 1 FROM erp_stock_receipts WHERE receipt_no=?", (rcpt_no,)).fetchone():
        seq += 1
        rcpt_no = f"SR-{datetime.date.today().year}-{seq:04d}"

    cur = conn.execute(
        """INSERT INTO erp_stock_receipts (
               receipt_no, session_id, receipt_date, item_id, qty_received, unit_cost, total_cost,
               supplier_name, invoice_no, po_number, fund_source, fund_id, store_location, remarks,
               status, received_by
           ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            rcpt_no, sid, rdate, item_id, qty, ucost, tcost,
            str(b.get("supplier_name") or "").strip(), str(b.get("invoice_no") or "").strip(),
            str(b.get("po_number") or "").strip(), str(b.get("fund_source") or "School Fund").strip(),
            int(b["fund_id"]) if b.get("fund_id") else None,
            str(b.get("store_location") or item["store_location"] or "Central Store Room").strip(),
            str(b.get("remarks") or "").strip(), init_stat, user.get("username", ""),
        ),
    )
    rid = cur.lastrowid
    row = dict(conn.execute("SELECT * FROM erp_stock_receipts WHERE id=?", (rid,)).fetchone())
    ef.log_audit(conn, user=user, module_code="office", action="STOCK_RECEIPT_CREATE", entity_type="erp_stock_receipts", entity_id=str(rid), summary=f"Stock receipt {rcpt_no} ({item['item_name']} qty={qty}) [{init_stat}]", after=row, ip=ip)
    conn.commit()
    return row


def verify_or_transition_stock_receipt(conn: sqlite3.Connection, receipt_id: int, decision: str, remarks: str, user: dict, *, ip: str = "") -> dict:
    ast.ensure_assets_schema(conn)
    rid = int(receipt_id)
    rcpt = conn.execute("SELECT * FROM erp_stock_receipts WHERE id=?", (rid,)).fetchone()
    if not rcpt:
        raise LookupError("Stock receipt not found.")
    dec = str(decision or "").strip().upper()
    if dec == "SUBMIT":
        if rcpt["status"] != "DRAFT":
            raise ValueError("Only DRAFT receipts can be submitted.")
        conn.execute("UPDATE erp_stock_receipts SET status='SUBMITTED', remarks=? WHERE id=?", (remarks or rcpt["remarks"], rid))
        conn.commit()
        return dict(conn.execute("SELECT * FROM erp_stock_receipts WHERE id=?", (rid,)).fetchone())

    if user.get("role") not in ("super_admin", "principal", "office"):
        raise PermissionError("Only authorized administration or Principal can verify/reject stock receipts.")
    if rcpt["status"] not in ("DRAFT", "SUBMITTED"):
        raise ValueError(f"Stock receipt is already {rcpt['status']}.")
    if dec not in ("VERIFIED", "REJECTED"):
        raise ValueError("decision must be SUBMIT, VERIFIED, or REJECTED.")
    # Prevent unprivileged self-verification if submitted by another vs Principal; Principal can verify all
    if dec == "VERIFIED" and rcpt["received_by"] == user.get("username") and user.get("role") not in ("super_admin", "principal"):
        raise PermissionError("Another authorized officer or Principal must verify your submitted receipt.")

    uname = user.get("username", "")
    ts = _now_ts()
    if dec == "VERIFIED":
        _post_ledger_tx(
            conn,
            item_id=rcpt["item_id"],
            session_id=rcpt["session_id"],
            tx_date=rcpt["receipt_date"],
            voucher_no=rcpt["receipt_no"],
            tx_type="RECEIPT",
            tx_ref_id=rid,
            qty_in=float(rcpt["qty_received"]),
            location=rcpt["store_location"],
            entered_by=uname,
            remarks=f"Verified receipt {rcpt['receipt_no']} (Inv: {rcpt['invoice_no'] or '—'})",
        )
    conn.execute(
        "UPDATE erp_stock_receipts SET status=?, verified_by=?, verified_at=?, remarks=COALESCE(NULLIF(?,''),remarks) WHERE id=?",
        (dec, uname, ts, remarks, rid),
    )
    after = dict(conn.execute("SELECT * FROM erp_stock_receipts WHERE id=?", (rid,)).fetchone())
    ef.log_audit(conn, user=user, module_code="office", action="STOCK_RECEIPT_VERIFY", entity_type="erp_stock_receipts", entity_id=str(rid), summary=f"Receipt {rcpt['receipt_no']} -> {dec}", after=after, reason=remarks, ip=ip)
    conn.commit()
    return after


# --------------------------------------------------------------------------- Stock Issues & Returns
def list_stock_issues(conn: sqlite3.Connection, *, status: str | None = None, item_id: int | None = None) -> list[dict]:
    ast.ensure_assets_schema(conn)
    where = ["1=1"]
    args = []
    if status:
        where.append("si.status = ?")
        args.append(status.strip().upper())
    if item_id:
        where.append("si.item_id = ?")
        args.append(int(item_id))
    return [
        dict(r)
        for r in conn.execute(
            f"""SELECT si.*, i.item_code, i.item_name, i.unit, i.category AS item_category
                FROM erp_stock_issues si
                JOIN erp_inventory_items i ON i.id = si.item_id
                WHERE {' AND '.join(where)}
                ORDER BY CASE si.status WHEN 'REQUESTED' THEN 0 WHEN 'ISSUED' THEN 1 ELSE 2 END, si.id DESC LIMIT 300""",
            args,
        ).fetchall()
    ]


def create_or_request_stock_issue(conn: sqlite3.Connection, data: dict, user: dict, *, ip: str = "") -> dict:
    ast.ensure_assets_schema(conn)
    b = data or {}
    item_id = int(b.get("item_id") or 0)
    item = conn.execute("SELECT * FROM erp_inventory_items WHERE id=?", (item_id,)).fetchone()
    if not item:
        raise LookupError("Inventory item not found.")
    qty = float(b.get("qty_issued") or b.get("qty") or 0)
    if qty <= 0:
        raise ValueError("qty_issued must be greater than zero.")

    is_teacher = user.get("role") == "teacher"
    req_only = is_teacher or bool(b.get("request_only"))
    if not req_only and float(item["current_balance"] or 0) < qty:
        raise ValueError(f"Insufficient stock for '{item['item_name']}': available {item['current_balance']} {item['unit']}.")

    issued_to = str(b.get("issued_to_name") or (user.get("full_name") if is_teacher else "")).strip()
    if not issued_to:
        raise ValueError("Recipient / Issued To name is required.")

    sp = ast._resolve_staff_for_user(conn, user) if is_teacher else None
    cust_sid = int(b["custodian_staff_id"]) if b.get("custodian_staff_id") else (sp["id"] if sp else None)
    seq = conn.execute("SELECT COUNT(*) FROM erp_stock_issues").fetchone()[0] + 1
    vno = f"SI-{datetime.date.today().year}-{seq:04d}"
    while conn.execute("SELECT 1 FROM erp_stock_issues WHERE voucher_no=?", (vno,)).fetchone():
        seq += 1
        vno = f"SI-{datetime.date.today().year}-{seq:04d}"

    sid = ast._act_session_id(conn, b.get("session_id"))
    idate = str(b.get("issue_date") or _today()).strip()
    uname = user.get("username", "")
    init_stat = "REQUESTED" if req_only else "ISSUED"

    cur = conn.execute(
        """INSERT INTO erp_stock_issues (
               voucher_no, session_id, issue_date, item_id, qty_issued, returned_qty,
               issued_to_name, custodian_staff_id, designation, department_room, purpose,
               is_returnable, due_return_date, acknowledgement_note, remarks, status,
               requested_by, issued_by, authorised_by
           ) VALUES (?,?,?,?,?,0,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            vno, sid, idate, item_id, qty, issued_to, cust_sid,
            str(b.get("designation") or "").strip(), str(b.get("department_room") or "").strip(),
            str(b.get("purpose") or "").strip(), 1 if b.get("is_returnable") else 0,
            str(b.get("due_return_date") or "").strip(), str(b.get("acknowledgement_note") or "").strip(),
            str(b.get("remarks") or "").strip(), init_stat, uname,
            ("" if req_only else uname), (str(b.get("authorised_by") or uname).strip() if not req_only else ""),
        ),
    )
    iid = cur.lastrowid
    if init_stat == "ISSUED":
        _post_ledger_tx(
            conn, item_id=item_id, session_id=sid, tx_date=idate, voucher_no=vno,
            tx_type="ISSUE", tx_ref_id=iid, qty_out=qty,
            location=str(b.get("department_room") or item["store_location"] or "").strip(),
            entered_by=uname, remarks=f"Issued to {issued_to}: {b.get('purpose') or ''}",
        )
    row = dict(conn.execute("SELECT * FROM erp_stock_issues WHERE id=?", (iid,)).fetchone())
    ef.log_audit(conn, user=user, module_code="office", action="STOCK_ISSUE", entity_type="erp_stock_issues", entity_id=str(iid), summary=f"Stock voucher {vno} [{init_stat}] ({item['item_name']} qty={qty} to {issued_to})", after=row, ip=ip)
    conn.commit()
    return row


def process_stock_issue_action(conn: sqlite3.Connection, issue_id: int, body: dict, user: dict, *, ip: str = "") -> dict:
    ast.ensure_assets_schema(conn)
    iid = int(issue_id)
    row = conn.execute("SELECT * FROM erp_stock_issues WHERE id=?", (iid,)).fetchone()
    if not row:
        raise LookupError("Stock issue voucher not found.")
    if user.get("role") not in ("super_admin", "principal", "office"):
        raise PermissionError("Insufficient permissions to process stock issue vouchers.")
    b = body or {}
    act = str(b.get("action") or "").strip().upper()
    uname = user.get("username", "")

    if act == "ISSUE":
        if row["status"] != "REQUESTED":
            raise ValueError("Only REQUESTED vouchers can be issued.")
        _post_ledger_tx(
            conn, item_id=row["item_id"], session_id=row["session_id"], tx_date=_today(),
            voucher_no=row["voucher_no"], tx_type="ISSUE", tx_ref_id=iid, qty_out=float(row["qty_issued"]),
            location=row["department_room"], entered_by=uname, remarks=f"Issued against request to {row['issued_to_name']}",
        )
        conn.execute("UPDATE erp_stock_issues SET status='ISSUED', issued_by=?, authorised_by=?, issue_date=? WHERE id=?", (uname, uname, _today(), iid))
    elif act == "REJECT":
        if row["status"] != "REQUESTED":
            raise ValueError("Only REQUESTED vouchers can be rejected.")
        conn.execute("UPDATE erp_stock_issues SET status='REJECTED', authorised_by=?, remarks=? WHERE id=?", (uname, str(b.get("remarks") or "Rejected").strip(), iid))
    elif act == "RETURN":
        if row["status"] not in ("ISSUED", "PARTIAL_RETURN"):
            raise ValueError("Only issued stock can record returns.")
        rem = round(float(row["qty_issued"]) - float(row["returned_qty"] or 0), 4)
        ret_qty = float(b.get("return_qty") if b.get("return_qty") not in (None, "") else rem)
        if ret_qty <= 0 or ret_qty > rem + 1e-9:
            raise ValueError(f"return_qty must be between 0 and outstanding {rem}.")
        new_ret = round(float(row["returned_qty"] or 0) + ret_qty, 4)
        new_stat = "RETURNED" if new_ret >= float(row["qty_issued"]) - 1e-9 else "PARTIAL_RETURN"
        _post_ledger_tx(
            conn, item_id=row["item_id"], session_id=row["session_id"], tx_date=_today(),
            voucher_no=f"RET-{row['voucher_no']}", tx_type="RETURN", tx_ref_id=iid, qty_returned=ret_qty,
            location="Central Store Room", entered_by=uname, remarks=str(b.get("remarks") or f"Returned by {row['issued_to_name']}").strip(),
        )
        conn.execute("UPDATE erp_stock_issues SET returned_qty=?, status=?, last_return_date=? WHERE id=?", (new_ret, new_stat, _today(), iid))
    else:
        raise ValueError("action must be ISSUE, REJECT, or RETURN.")

    after = dict(conn.execute("SELECT * FROM erp_stock_issues WHERE id=?", (iid,)).fetchone())
    ef.log_audit(conn, user=user, module_code="office", action=f"STOCK_ISSUE_{act}", entity_type="erp_stock_issues", entity_id=str(iid), summary=f"Voucher {row['voucher_no']} -> {act}", before=dict(row), after=after, ip=ip)
    conn.commit()
    return after


# --------------------------------------------------------------------------- Stock Adjustments (Approval Required)
def list_stock_adjustments(conn: sqlite3.Connection, *, status: str | None = None) -> list[dict]:
    ast.ensure_assets_schema(conn)
    w = "WHERE a.status=?" if status else ""
    args = (status.strip().upper(),) if status else ()
    return [
        dict(r)
        for r in conn.execute(
            f"""SELECT a.*, i.item_code, i.item_name, i.unit
                FROM erp_stock_adjustments a
                JOIN erp_inventory_items i ON i.id = a.item_id
                {w} ORDER BY CASE a.status WHEN 'PENDING' THEN 0 ELSE 1 END, a.id DESC LIMIT 200""",
            args,
        ).fetchall()
    ]


def create_stock_adjustment(conn: sqlite3.Connection, data: dict, user: dict, *, ip: str = "") -> dict:
    ast.ensure_assets_schema(conn)
    b = data or {}
    item_id = int(b.get("item_id") or 0)
    if not conn.execute("SELECT 1 FROM erp_inventory_items WHERE id=?", (item_id,)).fetchone():
        raise LookupError("Inventory item not found.")
    atype = str(b.get("adj_type") or "SHORTAGE").strip().upper()
    if atype not in ("SHORTAGE", "EXCESS", "DAMAGED", "EXPIRED", "CORRECTION"):
        raise ValueError("Invalid adj_type.")
    delta = float(b.get("qty_delta") or 0)
    if abs(delta) < 1e-9:
        raise ValueError("qty_delta cannot be zero.")
    if atype in ("SHORTAGE", "DAMAGED", "EXPIRED") and delta > 0:
        delta = -abs(delta)
    reason = str(b.get("reason") or "").strip()
    if len(reason) < 3:
        raise ValueError("Reason (at least 3 characters) is required for stock adjustment.")

    sid = ast._act_session_id(conn, b.get("session_id"))
    cur = conn.execute(
        """INSERT INTO erp_stock_adjustments (session_id, adj_date, item_id, adj_type, qty_delta, reason, doc_id, status, requested_by)
           VALUES (?,?,?,?,?,?,?,'PENDING',?)""",
        (sid, str(b.get("adj_date") or _today()).strip(), item_id, atype, delta, reason, int(b["doc_id"]) if b.get("doc_id") else None, user.get("username", "")),
    )
    row = dict(conn.execute("SELECT * FROM erp_stock_adjustments WHERE id=?", (cur.lastrowid,)).fetchone())
    ef.log_audit(conn, user=user, module_code="office", action="STOCK_ADJUST_REQUEST", entity_type="erp_stock_adjustments", entity_id=str(row["id"]), summary=f"Requested {atype} adjustment delta={delta}", after=row, reason=reason, ip=ip)
    conn.commit()
    return row


def decide_stock_adjustment(conn: sqlite3.Connection, adj_id: int, decision: str, remarks: str, user: dict, *, ip: str = "") -> dict:
    ast.ensure_assets_schema(conn)
    if user.get("role") not in ("super_admin", "principal"):
        raise PermissionError("Only Principal or Super Administrator can approve stock adjustments.")
    aid = int(adj_id)
    row = conn.execute("SELECT * FROM erp_stock_adjustments WHERE id=?", (aid,)).fetchone()
    if not row:
        raise LookupError("Stock adjustment not found.")
    if row["status"] != "PENDING":
        raise ValueError(f"Adjustment is already {row['status']}.")
    dec = str(decision or "").strip().upper()
    if dec not in ("APPROVED", "REJECTED"):
        raise ValueError("decision must be APPROVED or REJECTED.")
    uname = user.get("username", "")
    ts = _now_ts()
    if dec == "APPROVED":
        _post_ledger_tx(
            conn, item_id=row["item_id"], session_id=row["session_id"], tx_date=row["adj_date"],
            voucher_no=f"ADJ-{aid:04d}", tx_type="ADJUSTMENT", tx_ref_id=aid,
            qty_adjusted=float(row["qty_delta"]), entered_by=uname, remarks=f"{row['adj_type']}: {row['reason']}",
        )
    conn.execute("UPDATE erp_stock_adjustments SET status=?, approved_by=?, approval_remarks=?, approved_at=? WHERE id=?", (dec, uname, str(remarks or "").strip(), ts, aid))
    after = dict(conn.execute("SELECT * FROM erp_stock_adjustments WHERE id=?", (aid,)).fetchone())
    ef.log_audit(conn, user=user, module_code="office", action="STOCK_ADJUST_DECISION", entity_type="erp_stock_adjustments", entity_id=str(aid), summary=f"Adjustment #{aid} -> {dec}", before=dict(row), after=after, reason=remarks, ip=ip)
    conn.commit()
    return after


# --------------------------------------------------------------------------- Chronological Ledger & Printable Vouchers
def list_stock_ledger(conn: sqlite3.Connection, *, item_id: int | None = None, from_date: str | None = None, to_date: str | None = None) -> list[dict]:
    ast.ensure_assets_schema(conn)
    where = ["1=1"]
    args = []
    if item_id:
        where.append("l.item_id = ?")
        args.append(int(item_id))
    if from_date:
        where.append("l.tx_date >= ?")
        args.append(from_date.strip())
    if to_date:
        where.append("l.tx_date <= ?")
        args.append(to_date.strip())
    return [
        dict(r)
        for r in conn.execute(
            f"""SELECT l.*, i.item_code, i.item_name
                FROM erp_stock_ledger l
                JOIN erp_inventory_items i ON i.id = l.item_id
                WHERE {' AND '.join(where)}
                ORDER BY l.id DESC LIMIT 400""",
            args,
        ).fetchall()
    ]


def get_stock_voucher_print_data(conn: sqlite3.Connection, kind: str, tx_id: int) -> dict:
    ast.ensure_assets_schema(conn)
    k = str(kind or "").strip().lower()
    tid = int(tx_id)
    if k == "receipt":
        r = conn.execute(
            """SELECT r.*, i.item_code, i.item_name, i.unit FROM erp_stock_receipts r JOIN erp_inventory_items i ON i.id=r.item_id WHERE r.id=?""",
            (tid,),
        ).fetchone()
        if not r:
            raise LookupError("Receipt voucher not found.")
        return {
            "kind": "STOCK RECEIPT VOUCHER",
            "voucher_no": r["receipt_no"],
            "date": r["receipt_date"],
            "item": f"{r['item_name']} ({r['item_code']})",
            "qty": f"{r['qty_received']} {r['unit']}",
            "party_label": "Supplier / Invoice",
            "party_value": f"{r['supplier_name'] or '—'} | Inv: {r['invoice_no'] or '—'} | PO: {r['po_number'] or '—'}",
            "amount": f"Rs {float(r['total_cost'] or 0):.2f} ({r['fund_source'] or 'School Fund'})",
            "location": r["store_location"],
            "status": r["status"],
            "actor_1": f"Received By: {r['received_by'] or '—'}",
            "actor_2": f"Verified By: {r['verified_by'] or 'Pending'}",
            "remarks": r["remarks"] or "",
        }
    elif k == "issue":
        r = conn.execute(
            """SELECT si.*, i.item_code, i.item_name, i.unit FROM erp_stock_issues si JOIN erp_inventory_items i ON i.id=si.item_id WHERE si.id=?""",
            (tid,),
        ).fetchone()
        if not r:
            raise LookupError("Issue voucher not found.")
        return {
            "kind": "STOCK ISSUE VOUCHER",
            "voucher_no": r["voucher_no"],
            "date": r["issue_date"],
            "item": f"{r['item_name']} ({r['item_code']})",
            "qty": f"{r['qty_issued']} {r['unit']} (Returned: {r['returned_qty'] or 0})",
            "party_label": "Issued To",
            "party_value": f"{r['issued_to_name']} ({r['designation'] or 'Staff'}) — {r['department_room'] or 'Campus'}",
            "amount": f"Returnable: {'Yes' if r['is_returnable'] else 'No'} | Purpose: {r['purpose'] or '—'}",
            "location": r["department_room"] or "Campus",
            "status": r["status"],
            "actor_1": f"Issued By: {r['issued_by'] or r['requested_by'] or '—'}",
            "actor_2": f"Authorised By: {r['authorised_by'] or '—'}",
            "remarks": f"{r['remarks'] or ''} {r['acknowledgement_note'] or ''}".strip(),
        }
    raise ValueError("kind must be receipt or issue.")


def export_stock_voucher_pdf(conn: sqlite3.Connection, kind: str, tx_id: int) -> tuple[bytes, str]:
    d = get_stock_voucher_print_data(conn, kind, tx_id)
    lines = [
        (13, True, "FULESHWARI GIRLS' HIGHER SECONDARY SCHOOL, SIVASAGAR"),
        (11, True, f"{d['kind']}   |   No: {d['voucher_no']}   |   Date: {d['date']}"),
        (9.5, False, "-" * 90),
        (10, True, f"Item: {d['item']}   |   Quantity: {d['qty']}"),
        (9.5, False, f"{d['party_label']}: {d['party_value']}"),
        (9.5, False, f"Details: {d['amount']}"),
        (9.5, False, f"Store / Room: {d['location']}   |   Status: {d['status']}"),
        (9.5, False, f"Remarks / Acknowledgement: {d['remarks'] or '—'}"),
        (9.5, False, " "),
        (9.5, True, f"{d['actor_1']}          {d['actor_2']}          [Principal / Store Seal]"),
    ]
    fname = f"Voucher_{re.sub(r'[^A-Za-z0-9_-]', '_', d['voucher_no'])}.pdf"
    return ops._build_pdf_bytes(lines), fname
