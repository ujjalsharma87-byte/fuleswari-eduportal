"""Assets & Inventory Management (Part C): Annual Stocktaking Cycles, Discrepancies & 36 Official Reports."""

import csv
import datetime
import io
import json
import sqlite3

from xlsx_writer import Workbook
from . import admin_ops as ops
from . import assets as ast
from . import foundation as ef
from . import inventory_stock as stk

VALID_VER_STATUSES = (
    "VERIFIED", "NOT_FOUND", "DAMAGED", "EXCESS",
    "SHORTAGE", "LOCATION_MISMATCH", "UNDER_REPAIR", "INVESTIGATION",
)

ASSET_REPORT_CATALOG = [
    # 16 Asset Reports
    {"key": "asset_master", "title": "A01. Asset Master Register", "group": "Asset Reports", "desc": "Complete institutional register with tags, specs, locations & costs"},
    {"key": "category_wise_assets", "title": "A02. Category-Wise Asset Register", "group": "Asset Reports", "desc": "Assets grouped by Furniture, ICT, Labs, Library, Sports & Utility"},
    {"key": "room_wise_assets", "title": "A03. Room-Wise Asset Register", "group": "Asset Reports", "desc": "Room & building breakdown across campus"},
    {"key": "department_wise_assets", "title": "A04. Department-Wise Asset Register", "group": "Asset Reports", "desc": "Departmental allocation, custodians & totals"},
    {"key": "custodian_wise_assets", "title": "A05. Custodian-Wise Asset Register", "group": "Asset Reports", "desc": "Responsibility register by assigned custodian/teacher"},
    {"key": "acquisition_register", "title": "A06. Asset Acquisition Register", "group": "Asset Reports", "desc": "Purchase date, supplier, invoice, PO & funding source"},
    {"key": "asset_value_summary", "title": "A07. Asset Value Summary", "group": "Asset Reports", "desc": "Category-wise asset count, unit totals & capital value"},
    {"key": "furniture_register", "title": "A08. Furniture Register", "group": "Asset Reports", "desc": "Student desks, benches, chairs, tables & almirahs"},
    {"key": "ict_equipment_register", "title": "A09. ICT Equipment Register", "group": "Asset Reports", "desc": "Computers, projectors, smart boards, serials & warranty"},
    {"key": "lab_equipment_register", "title": "A10. Laboratory Equipment Register", "group": "Asset Reports", "desc": "Science, Physics, Chemistry, Biology & Vocational equipment"},
    {"key": "library_asset_register", "title": "A11. Library Asset Register", "group": "Asset Reports", "desc": "Library fixtures/computers + live catalogue summary"},
    {"key": "sports_equipment_register", "title": "A12. Sports Equipment Register", "group": "Asset Reports", "desc": "Sports & PE assets with custodian and condition"},
    {"key": "condition_report", "title": "A13. Asset Condition Report", "group": "Asset Reports", "desc": "Serviceable vs Damaged, Under Repair, Missing & Condemned"},
    {"key": "maintenance_report", "title": "A14. Asset Maintenance Report", "group": "Asset Reports", "desc": "Scheduled & completed repairs, vendors & maintenance costs"},
    {"key": "transfer_register", "title": "A15. Asset Transfer Register", "group": "Asset Reports", "desc": "Inter-room / department transfers & custody changes"},
    {"key": "disposal_register", "title": "A16. Asset Disposal Register", "group": "Asset Reports", "desc": "Disposal proposals & Principal-approved write-offs"},
    # 12 Stock Reports
    {"key": "stock_register", "title": "S01. Stock Register", "group": "Stock Reports", "desc": "All consumable & non-consumable stock items & balances"},
    {"key": "stock_receipt_register", "title": "S02. Stock Receipt Register", "group": "Stock Reports", "desc": "Receipts with invoice, supplier, fund source & verification"},
    {"key": "stock_issue_register", "title": "S03. Stock Issue Register", "group": "Stock Reports", "desc": "Issued vouchers, recipients, rooms & returnable status"},
    {"key": "stock_balance_report", "title": "S04. Stock Balance Report", "group": "Stock Reports", "desc": "Current available balance vs min threshold & estimated value"},
    {"key": "item_stock_ledger", "title": "S05. Item-Wise Stock Ledger", "group": "Stock Reports", "desc": "Chronological Opening + Receipt + Return - Issue +/- Adj = Closing"},
    {"key": "low_stock_report", "title": "S06. Low Stock Report", "group": "Stock Reports", "desc": "Items at or below configured minimum stock alert level"},
    {"key": "out_of_stock_report", "title": "S07. Out-of-Stock Report", "group": "Stock Reports", "desc": "Depleted items with zero available balance"},
    {"key": "stock_adjustment_register", "title": "S08. Stock Adjustment Register", "group": "Stock Reports", "desc": "Shortage, Excess, Damaged & Expired adjustments & approvals"},
    {"key": "consumable_stock_report", "title": "S09. Consumable Stock Report", "group": "Stock Reports", "desc": "Stationery, lab consumables & operational supplies"},
    {"key": "non_consumable_stock_report", "title": "S10. Non-Consumable Stock Report", "group": "Stock Reports", "desc": "Reusable store inventory items & balance"},
    {"key": "supplier_stock_report", "title": "S11. Supplier-Wise Stock Report", "group": "Stock Reports", "desc": "Receipts & acquisition value grouped by vendor/supplier"},
    {"key": "stock_movement_report", "title": "S12. Stock Movement Report", "group": "Stock Reports", "desc": "Combined store ledger inflows & outflows by period"},
    # 8 Verification Reports
    {"key": "annual_stocktaking_report", "title": "V01. Annual Stocktaking Report", "group": "Verification Reports", "desc": "Stocktaking cycle overview, teams, status & audit counts"},
    {"key": "physical_verification_register", "title": "V02. Asset Physical Verification Register", "group": "Verification Reports", "desc": "Recorded vs Found quantity, location & condition per check"},
    {"key": "missing_asset_report", "title": "V03. Missing Asset Report", "group": "Verification Reports", "desc": "Assets flagged NOT_FOUND / MISSING in physical checks"},
    {"key": "damaged_asset_report", "title": "V04. Damaged Asset Report", "group": "Verification Reports", "desc": "Damaged, Unserviceable & Under Repair assets"},
    {"key": "location_mismatch_report", "title": "V05. Location Mismatch Report", "group": "Verification Reports", "desc": "Assets found in rooms different from official register"},
    {"key": "stock_discrepancy_report", "title": "V06. Stock Discrepancy Report", "group": "Verification Reports", "desc": "All flagged quantity/location/condition verification mismatches"},
    {"key": "verification_completion_summary", "title": "V07. Verification Completion Summary", "group": "Verification Reports", "desc": "Cycle-wise verified vs pending % progress"},
    {"key": "corrective_action_report", "title": "V08. Corrective Action Report", "group": "Verification Reports", "desc": "Discrepancy explanations, Principal approvals & resolutions"},
]


def _today() -> str:
    return datetime.date.today().isoformat()


# --------------------------------------------------------------------------- Activity 4: Verification Cycles & Discrepancy Approval
def list_verification_cycles(conn: sqlite3.Connection) -> list[dict]:
    ast.ensure_assets_schema(conn)
    return [
        dict(r)
        for r in conn.execute(
            """SELECT c.*,
                      (SELECT COUNT(*) FROM erp_asset_stocktaking s WHERE s.cycle_id = c.id) AS checked_count,
                      (SELECT COUNT(*) FROM erp_asset_discrepancies d WHERE d.cycle_id = c.id) AS discrepancy_count,
                      (SELECT COUNT(*) FROM erp_asset_discrepancies d WHERE d.cycle_id = c.id AND d.status IN ('OPEN','IN_REVIEW')) AS open_discrepancies
               FROM erp_stocktaking_cycles c
               ORDER BY c.id DESC"""
        ).fetchall()
    ]


def create_verification_cycle(conn: sqlite3.Connection, data: dict, user: dict, *, ip: str = "") -> dict:
    ast.ensure_assets_schema(conn)
    b = data or {}
    title = str(b.get("title") or "").strip() or f"Annual Physical Verification {ast._current_fy()}"
    fy = str(b.get("financial_year") or ast._current_fy()).strip()
    vdate = str(b.get("verification_date") or _today()).strip()
    sid = ast._act_session_id(conn, b.get("session_id"))
    seq = conn.execute("SELECT COUNT(*) FROM erp_stocktaking_cycles").fetchone()[0] + 1
    code = str(b.get("cycle_code") or "").strip().upper() or f"VER-{fy}-{seq:03d}"
    while conn.execute("SELECT 1 FROM erp_stocktaking_cycles WHERE cycle_code=?", (code,)).fetchone():
        seq += 1
        code = f"VER-{fy}-{seq:03d}"

    init_stat = "IN_PROGRESS" if b.get("start_now", True) else "DRAFT"
    cur = conn.execute(
        """INSERT INTO erp_stocktaking_cycles (
               cycle_code, financial_year, session_id, title, category_scope, room_scope,
               verification_date, team_members, status, summary_notes, created_by
           ) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        (
            code, fy, sid, title,
            str(b.get("category_scope") or "").strip().upper(),
            str(b.get("room_scope") or "").strip(),
            vdate, str(b.get("team_members") or "").strip(), init_stat,
            str(b.get("summary_notes") or "").strip(), user.get("username", ""),
        ),
    )
    cid = cur.lastrowid
    row = dict(conn.execute("SELECT * FROM erp_stocktaking_cycles WHERE id=?", (cid,)).fetchone())
    ef.log_audit(conn, user=user, module_code="office", action="VERIFICATION_CYCLE_CREATE", entity_type="erp_stocktaking_cycles", entity_id=str(cid), summary=f"Created stocktaking cycle {code} ({title})", after=row, ip=ip)
    conn.commit()
    return row


def get_verification_cycle_detail(conn: sqlite3.Connection, cycle_id: int) -> dict:
    ast.ensure_assets_schema(conn)
    cid = int(cycle_id)
    cyc = conn.execute("SELECT * FROM erp_stocktaking_cycles WHERE id=?", (cid,)).fetchone()
    if not cyc:
        raise LookupError("Verification cycle not found.")

    where = ["a.is_archived = 0"]
    args = []
    if cyc["category_scope"]:
        where.append("UPPER(a.category) = ?")
        args.append(cyc["category_scope"].upper())
    if cyc["room_scope"]:
        rp = f"%{cyc['room_scope']}%"
        where.append("(a.room_number LIKE ? OR a.location LIKE ?)")
        args.extend([rp, rp])

    scoped = [
        dict(r)
        for r in conn.execute(
            f"""SELECT a.*,
                       (SELECT s.verification_status FROM erp_asset_stocktaking s WHERE s.cycle_id=? AND s.asset_id=a.id ORDER BY s.id DESC LIMIT 1) AS cycle_ver_status,
                       (SELECT s.found_qty FROM erp_asset_stocktaking s WHERE s.cycle_id=? AND s.asset_id=a.id ORDER BY s.id DESC LIMIT 1) AS cycle_found_qty
                FROM erp_school_assets a
                WHERE {' AND '.join(where)}
                ORDER BY a.asset_code""",
            [cid, cid] + args,
        ).fetchall()
    ]
    records = [
        dict(r)
        for r in conn.execute(
            """SELECT s.*, a.asset_code, a.asset_name, a.category
               FROM erp_asset_stocktaking s
               JOIN erp_school_assets a ON a.id = s.asset_id
               WHERE s.cycle_id=? ORDER BY s.id DESC""",
            (cid,),
        ).fetchall()
    ]
    discrepancies = [
        dict(r)
        for r in conn.execute(
            """SELECT d.*, a.asset_code, a.asset_name, a.location, a.condition_status, a.quantity
               FROM erp_asset_discrepancies d
               JOIN erp_school_assets a ON a.id = d.asset_id
               WHERE d.cycle_id=? ORDER BY CASE d.status WHEN 'OPEN' THEN 0 WHEN 'IN_REVIEW' THEN 1 ELSE 2 END, d.id DESC""",
            (cid,),
        ).fetchall()
    ]
    return {"cycle": dict(cyc), "scoped_assets": scoped, "records": records, "discrepancies": discrepancies}


def record_physical_verification_v2(conn: sqlite3.Connection, cycle_id: int, data: dict, user: dict, *, ip: str = "") -> dict:
    ast.ensure_assets_schema(conn)
    cid = int(cycle_id)
    cyc = conn.execute("SELECT * FROM erp_stocktaking_cycles WHERE id=?", (cid,)).fetchone()
    if not cyc:
        raise LookupError("Verification cycle not found.")
    if cyc["status"] in ("FINALISED", "ARCHIVED"):
        raise ValueError(f"Cycle {cyc['cycle_code']} is {cyc['status']} and cannot be modified.")

    b = data or {}
    aid = int(b.get("asset_id") or 0)
    asset = conn.execute("SELECT * FROM erp_school_assets WHERE id=?", (aid,)).fetchone()
    if not asset:
        raise LookupError("Asset not found.")

    rec_qty = int(asset["quantity"] or 0)
    found_qty = int(b.get("found_qty") if b.get("found_qty") not in (None, "") else rec_qty)
    if found_qty < 0:
        raise ValueError("found_qty cannot be negative.")
    rec_loc = (asset["room_number"] or asset["location"] or "").strip()
    act_loc = str(b.get("actual_location") or rec_loc).strip()
    rec_cond = (asset["condition_status"] or "GOOD").strip().upper()
    act_cond = str(b.get("actual_condition") or rec_cond).strip().upper()
    vstat = str(b.get("verification_status") or "VERIFIED").strip().upper()
    if vstat not in VALID_VER_STATUSES:
        raise ValueError("Invalid verification_status.")

    disc_qty = found_qty - rec_qty
    vdate = str(b.get("verification_date") or _today()).strip()
    uname = user.get("username", "")

    cur = conn.execute(
        """INSERT INTO erp_asset_stocktaking (
               session_id, cycle_id, audit_date, asset_id, recorded_qty, found_qty, discrepancy,
               recorded_location, actual_location, recorded_condition, actual_condition,
               verification_status, photo_doc_id, remarks, verified_by
           ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            cyc["session_id"] or ast._act_session_id(conn), cid, vdate, aid,
            rec_qty, found_qty, disc_qty, rec_loc, act_loc, rec_cond, act_cond,
            vstat, int(b["photo_doc_id"]) if b.get("photo_doc_id") else None,
            str(b.get("remarks") or "").strip(), uname,
        ),
    )
    stk_id = cur.lastrowid

    # Auto-create discrepancy flags WITHOUT mutating erp_school_assets!
    created_discs = []
    def _add_disc(dtype, exp_v, fnd_v, adj_patch):
        dc = conn.execute(
            """INSERT INTO erp_asset_discrepancies
                   (cycle_id, stocktaking_id, asset_id, discrepancy_type, expected_value, found_value, apply_to_register_json, status)
               VALUES (?,?,?,?,?,?,?,'OPEN')""",
            (cid, stk_id, aid, dtype, str(exp_v), str(fnd_v), json.dumps(adj_patch)),
        )
        created_discs.append(dc.lastrowid)

    if vstat == "NOT_FOUND":
        _add_disc("MISSING", rec_qty, 0, {"condition_status": "MISSING"})
    elif found_qty < rec_qty or vstat == "SHORTAGE":
        _add_disc("SHORTAGE", rec_qty, found_qty, {"quantity": found_qty})
    elif found_qty > rec_qty or vstat == "EXCESS":
        _add_disc("EXCESS", rec_qty, found_qty, {"quantity": found_qty})
    if act_loc.lower() != rec_loc.lower() or vstat == "LOCATION_MISMATCH":
        _add_disc("LOCATION_MISMATCH", rec_loc, act_loc, {"location": act_loc, "room_number": act_loc})
    if act_cond != rec_cond or vstat in ("DAMAGED", "UNDER_REPAIR"):
        _add_disc("CONDITION_MISMATCH", rec_cond, act_cond if act_cond != rec_cond else vstat, {"condition_status": act_cond if act_cond != rec_cond else vstat})
    if vstat == "INVESTIGATION" and not created_discs:
        _add_disc("UNTAGGED", "Confirmed", "Needs Investigation", {})

    if cyc["status"] == "DRAFT":
        conn.execute("UPDATE erp_stocktaking_cycles SET status='IN_PROGRESS' WHERE id=?", (cid,))

    ef.log_audit(conn, user=user, module_code="office", action="ASSET_PHYSICAL_CHECK", entity_type="erp_asset_stocktaking", entity_id=str(stk_id), summary=f"Verified {asset['asset_code']} in {cyc['cycle_code']} -> {vstat} (found {found_qty}/{rec_qty}, discs={len(created_discs)})", ip=ip)
    conn.commit()
    return {"record": dict(conn.execute("SELECT * FROM erp_asset_stocktaking WHERE id=?", (stk_id,)).fetchone()), "discrepancies_created": len(created_discs)}


def transition_verification_cycle(conn: sqlite3.Connection, cycle_id: int, action: str, remarks: str, user: dict, *, ip: str = "") -> dict:
    ast.ensure_assets_schema(conn)
    cid = int(cycle_id)
    cyc = conn.execute("SELECT * FROM erp_stocktaking_cycles WHERE id=?", (cid,)).fetchone()
    if not cyc:
        raise LookupError("Verification cycle not found.")
    act = str(action or "").strip().upper()
    is_prin = user.get("role") in ("super_admin", "principal")
    ts = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    uname = user.get("username", "")

    if act == "SUBMIT":
        if cyc["status"] not in ("DRAFT", "IN_PROGRESS"):
            raise ValueError("Cycle must be DRAFT or IN_PROGRESS to submit.")
        conn.execute("UPDATE erp_stocktaking_cycles SET status='SUBMITTED', submitted_at=?, summary_notes=COALESCE(NULLIF(?,''),summary_notes) WHERE id=?", (ts, remarks, cid))
    elif act == "REVIEW":
        if not is_prin:
            raise PermissionError("Only Principal or Super Administrator can review verification cycles.")
        conn.execute("UPDATE erp_stocktaking_cycles SET status='REVIEWED', reviewed_by=? WHERE id=?", (uname, cid))
    elif act == "FINALISE":
        if not is_prin:
            raise PermissionError("Only Principal or Super Administrator can finalise annual stocktaking.")
        open_d = conn.execute("SELECT COUNT(*) FROM erp_asset_discrepancies WHERE cycle_id=? AND status IN ('OPEN','IN_REVIEW')", (cid,)).fetchone()[0]
        if open_d > 0:
            raise ValueError(f"Resolve or approve all {open_d} open discrepancy item(s) before finalising the cycle.")
        conn.execute("UPDATE erp_stocktaking_cycles SET status='FINALISED', finalised_by=?, finalised_at=? WHERE id=?", (uname, ts, cid))
    elif act == "ARCHIVE":
        if not is_prin:
            raise PermissionError("Only Principal or Super Administrator can archive finalised cycles.")
        if cyc["status"] != "FINALISED":
            raise ValueError("Cycle must be FINALISED before archiving.")
        conn.execute("UPDATE erp_stocktaking_cycles SET status='ARCHIVED', archived_at=? WHERE id=?", (ts, cid))
    else:
        raise ValueError("action must be SUBMIT, REVIEW, FINALISE, or ARCHIVE.")

    after = dict(conn.execute("SELECT * FROM erp_stocktaking_cycles WHERE id=?", (cid,)).fetchone())
    ef.log_audit(conn, user=user, module_code="office", action=f"VERIFICATION_CYCLE_{act}", entity_type="erp_stocktaking_cycles", entity_id=str(cid), summary=f"Cycle {cyc['cycle_code']} -> {after['status']}", reason=remarks, ip=ip)
    conn.commit()
    return after


def resolve_discrepancy(conn: sqlite3.Connection, disc_id: int, data: dict, user: dict, *, ip: str = "") -> dict:
    ast.ensure_assets_schema(conn)
    if user.get("role") not in ("super_admin", "principal"):
        raise PermissionError("Only Principal or Super Administrator can approve discrepancy corrective actions.")
    did = int(disc_id)
    disc = conn.execute("SELECT * FROM erp_asset_discrepancies WHERE id=?", (did,)).fetchone()
    if not disc:
        raise LookupError("Discrepancy record not found.")
    if disc["status"] in ("RESOLVED", "DISMISSED"):
        raise ValueError(f"Discrepancy is already {disc['status']}.")

    b = data or {}
    dec = str(b.get("decision") or "APPROVED").strip().upper()
    if dec not in ("APPROVED", "DISMISSED"):
        raise ValueError("decision must be APPROVED or DISMISSED.")
    explanation = str(b.get("explanation") or disc["explanation"] or "").strip()
    corrective = str(b.get("corrective_action") or disc["corrective_action"] or "").strip()
    resp = str(b.get("responsible_person") or disc["responsible_person"] or "").strip()
    apply_reg = bool(b.get("apply_to_register", dec == "APPROVED"))
    uname = user.get("username", "")
    rdate = _today()

    if dec == "APPROVED" and apply_reg:
        patch = json.loads(disc["apply_to_register_json"] or "{}")
        sets, vals = [], []
        for col in ("quantity", "location", "room_number", "condition_status"):
            if col in patch and patch[col] not in (None, ""):
                sets.append(f"{col}=?")
                vals.append(patch[col])
        if sets:
            sets.extend(["last_inspected_date=?", "updated_by=?", "updated_at=CURRENT_TIMESTAMP"])
            vals.extend([rdate, uname, disc["asset_id"]])
            conn.execute(f"UPDATE erp_school_assets SET {', '.join(sets)} WHERE id=?", tuple(vals))
        final_status = "RESOLVED"
    else:
        final_status = "APPROVED" if dec == "APPROVED" else "DISMISSED"

    conn.execute(
        """UPDATE erp_asset_discrepancies
           SET explanation=?, corrective_action=?, responsible_person=?, status=?, approved_by=?, resolution_date=?, remarks=?
           WHERE id=?""",
        (explanation, corrective, resp, final_status, uname, rdate, str(b.get("remarks") or "").strip(), did),
    )
    after = dict(conn.execute("SELECT * FROM erp_asset_discrepancies WHERE id=?", (did,)).fetchone())
    ef.log_audit(conn, user=user, module_code="office", action="ASSET_DISCREPANCY_RESOLVE", entity_type="erp_asset_discrepancies", entity_id=str(did), summary=f"Discrepancy #{did} ({disc['discrepancy_type']}) -> {final_status} (applied={apply_reg})", after=after, ip=ip)
    conn.commit()
    return after


# --------------------------------------------------------------------------- Activity 5: 36 Asset, Stock & Verification Reports Center
def generate_asset_report(conn: sqlite3.Connection, filters: dict | None = None, *, actor_user: dict | None = None) -> dict:
    ast.ensure_assets_schema(conn)
    f = filters or {}
    rtype = str(f.get("report_type") or "asset_master").strip().lower()
    meta = next((m for m in ASSET_REPORT_CATALOG if m["key"] == rtype), None)
    if not meta:
        raise ValueError(f"Unknown report_type '{rtype}'.")

    assets = ast.list_assets_v2(
        conn,
        category=f.get("category") or None,
        condition_status=f.get("condition_status") or None,
        location=f.get("location") or f.get("room_number") or None,
        custodian=f.get("custodian") or None,
        financial_year=f.get("financial_year") or None,
        q=f.get("q") or f.get("item_name") or None,
        include_archived=bool(f.get("include_archived")),
        page=1,
        page_size=2500,
    )["items"]
    dept_f = str(f.get("department") or "").strip().lower()
    if dept_f:
        assets = [a for a in assets if dept_f in (a.get("department") or "").lower() or dept_f in (a.get("responsible_department") or "").lower()]

    items = stk.list_inventory_items(conn, q=f.get("q") or f.get("item_name") or None)
    stk_f = str(f.get("stock_status") or "").strip().upper()
    if stk_f:
        items = [i for i in items if i["stock_status"] == stk_f]

    fy_label = str(f.get("financial_year") or "").strip() or ast._current_fy()
    columns: list[str] = []
    rows: list[list] = []

    def _asset_std_cols(subset):
        cols = ["Asset Code", "Asset Name", "Category", "Type", "Room / Location", "Custodian", "Qty", "Unit", "Cost (Rs)", "Condition", "Purchase Date"]
        rws = [[a["asset_code"], a["asset_name"], a["category_label"], a["asset_type"], a.get("room_number") or a.get("location") or "—", a.get("resolved_custodian") or "—", a["quantity"], a.get("unit") or "Nos", round(float(a.get("purchase_value") or 0), 2), a["condition_status"], a.get("purchase_date") or "—"] for a in subset]
        return cols, rws

    # --- 16 Asset Reports ---
    if rtype == "asset_master":
        columns, rows = _asset_std_cols(assets)
    elif rtype == "category_wise_assets":
        columns = ["Category", "Records", "Total Units", "Acquisition Value (Rs)", "Good/New", "Damaged/Repair"]
        grp = {}
        for a in assets:
            k = a["category_label"] or a["category"]
            b = grp.setdefault(k, {"c": 0, "u": 0, "v": 0.0, "ok": 0, "dmg": 0})
            b["c"] += 1; b["u"] += int(a["quantity"] or 0); b["v"] += float(a["purchase_value"] or 0)
            if a["condition_status"] in ("NEW", "GOOD", "FAIR"): b["ok"] += 1
            else: b["dmg"] += 1
        rows = [[k, v["c"], v["u"], round(v["v"], 2), v["ok"], v["dmg"]] for k, v in sorted(grp.items())]
    elif rtype == "room_wise_assets":
        columns = ["Room / Location", "Building", "Asset Code", "Asset Name", "Category", "Qty", "Condition", "Custodian"]
        rows = [[a.get("room_number") or a.get("location") or "—", a.get("building") or "—", a["asset_code"], a["asset_name"], a["category"], a["quantity"], a["condition_status"], a.get("resolved_custodian") or "—"] for a in sorted(assets, key=lambda x: (x.get("room_number") or x.get("location") or "", x["asset_code"]))]
    elif rtype == "department_wise_assets":
        columns = ["Department", "Assets Count", "Total Units", "Total Value (Rs)"]
        grp = {}
        for a in assets:
            k = (a.get("department") or a.get("responsible_department") or "General").strip() or "General"
            b = grp.setdefault(k, {"c": 0, "u": 0, "v": 0.0})
            b["c"] += 1; b["u"] += int(a["quantity"] or 0); b["v"] += float(a["purchase_value"] or 0)
        rows = [[k, v["c"], v["u"], round(v["v"], 2)] for k, v in sorted(grp.items())]
    elif rtype == "custodian_wise_assets":
        columns = ["Custodian", "Asset Code", "Asset Name", "Room", "Qty", "Condition"]
        rows = [[a.get("resolved_custodian") or "Office Store", a["asset_code"], a["asset_name"], a.get("room_number") or a.get("location") or "—", a["quantity"], a["condition_status"]] for a in sorted(assets, key=lambda x: x.get("resolved_custodian") or "")]
    elif rtype == "acquisition_register":
        columns = ["FY", "Purchase Date", "Asset Code", "Asset Name", "Supplier", "Invoice No", "PO No", "Funding Source", "Qty", "Total Cost (Rs)"]
        rows = [[a.get("financial_year") or "—", a.get("purchase_date") or "—", a["asset_code"], a["asset_name"], a.get("supplier_name") or "—", a.get("invoice_number") or "—", a.get("po_number") or "—", a.get("funding_source") or "—", a["quantity"], round(float(a.get("purchase_value") or 0), 2)] for a in assets]
    elif rtype == "asset_value_summary":
        columns = ["Financial Year", "Category", "Assets", "Units", "Total Cost (Rs)"]
        grp = {}
        for a in assets:
            key = (a.get("financial_year") or "Legacy", a["category"])
            b = grp.setdefault(key, {"c": 0, "u": 0, "v": 0.0})
            b["c"] += 1; b["u"] += int(a["quantity"] or 0); b["v"] += float(a["purchase_value"] or 0)
        rows = [[k[0], k[1], v["c"], v["u"], round(v["v"], 2)] for k, v in sorted(grp.items())]
    elif rtype == "furniture_register":
        columns, rows = _asset_std_cols([a for a in assets if a["category"] == "FURNITURE"])
    elif rtype == "ict_equipment_register":
        sub = [a for a in assets if a["category"] in ("ICT_LAB", "ICT")]
        columns = ["Asset Code", "Equipment", "Brand / Model", "Serial No", "Room", "Warranty End", "Custodian", "Condition"]
        rows = [[a["asset_code"], a["asset_name"], f"{a.get('brand') or ''} {a.get('model_number') or ''}".strip() or "—", a.get("serial_number") or "—", a.get("room_number") or a.get("location") or "—", a.get("warranty_end") or "—", a.get("resolved_custodian") or "—", a["condition_status"]] for a in sub]
    elif rtype == "lab_equipment_register":
        columns, rows = _asset_std_cols([a for a in assets if "LAB" in a["category"] and a["category"] != "ICT_LAB"])
    elif rtype == "library_asset_register":
        sub = [a for a in assets if a["category"] in ("LIBRARY_FIXTURE", "LIBRARY")]
        lib = conn.execute("SELECT COUNT(*) AS titles, COALESCE(SUM(copies_total),0) AS copies, COALESCE(SUM(price*copies_total),0) AS val FROM erp_library_books WHERE status='ACTIVE'").fetchone()
        columns = ["Source / Code", "Item / Description", "Location", "Qty / Copies", "Value (Rs)", "Condition"]
        rows = [[a["asset_code"], a["asset_name"], a.get("room_number") or "Library", a["quantity"], round(float(a.get("purchase_value") or 0), 2), a["condition_status"]] for a in sub]
        rows.append(["LIB-CATALOG", f"Library Books Collection ({lib['titles']} titles)", "Library Hall", lib["copies"], round(float(lib["val"] or 0), 2), "ACTIVE"])
    elif rtype == "sports_equipment_register":
        columns, rows = _asset_std_cols([a for a in assets if a["category"] == "SPORTS"])
    elif rtype == "condition_report":
        columns = ["Condition Status", "Assets Count", "Total Units", "Total Value (Rs)"]
        grp = {}
        for a in assets:
            k = a["condition_status"]
            b = grp.setdefault(k, {"c": 0, "u": 0, "v": 0.0})
            b["c"] += 1; b["u"] += int(a["quantity"] or 0); b["v"] += float(a["purchase_value"] or 0)
        rows = [[k, v["c"], v["u"], round(v["v"], 2)] for k, v in sorted(grp.items())]
    elif rtype == "maintenance_report":
        mrows = conn.execute("SELECT m.*, a.asset_code, a.asset_name FROM erp_asset_maintenance m JOIN erp_school_assets a ON a.id=m.asset_id ORDER BY m.schedule_date DESC LIMIT 300").fetchall()
        columns = ["Date", "Asset Code", "Asset Name", "Type", "Vendor", "Cost (Rs)", "Status", "Notes"]
        rows = [[r["schedule_date"], r["asset_code"], r["asset_name"], r["maintenance_type"], r["vendor_name"] or "—", r["cost"], r["status"], r["notes"] or "—"] for r in mrows]
    elif rtype in ("transfer_register", "disposal_register"):
        tfilter = "('TRANSFER')" if rtype == "transfer_register" else "('DISPOSAL_PROPOSAL')"
        mv = conn.execute(f"SELECT m.*, a.asset_code, a.asset_name FROM erp_asset_movements m JOIN erp_school_assets a ON a.id=m.asset_id WHERE m.movement_type IN {tfilter} ORDER BY m.id DESC LIMIT 300").fetchall()
        columns = ["Date", "Asset Code", "Asset Name", "Qty", "From", "To", "Status", "Approved By", "Reason"]
        rows = [[r["movement_date"], r["asset_code"], r["asset_name"], r["qty"], r["from_location"] or "—", r["to_location"] or "—", r["status"], r["approved_by"] or "—", r["reason"] or "—"] for r in mv]

    # --- 12 Stock Reports ---
    elif rtype in ("stock_register", "stock_balance_report", "low_stock_report", "out_of_stock_report", "consumable_stock_report", "non_consumable_stock_report"):
        sub = items
        if rtype == "low_stock_report":
            sub = [i for i in items if i["current_balance"] <= i["min_stock_level"]]
        elif rtype == "out_of_stock_report":
            sub = [i for i in items if i["current_balance"] <= 0]
        elif rtype == "consumable_stock_report":
            sub = [i for i in items if i["item_type"] == "CONSUMABLE"]
        elif rtype == "non_consumable_stock_report":
            sub = [i for i in items if i["item_type"] == "NON_CONSUMABLE"]
        columns = ["Item Code", "Item Name", "Category", "Type", "Unit", "Current Balance", "Min Level", "Status", "Store Location"]
        rows = [[i["item_code"], i["item_name"], i["category"], i["item_type"], i["unit"], i["current_balance"], i["min_stock_level"], i["stock_status"], i["store_location"]] for i in sub]
    elif rtype == "stock_receipt_register":
        rcpts = stk.list_stock_receipts(conn)
        columns = ["Receipt No", "Date", "Item", "Qty", "Unit", "Total Cost (Rs)", "Supplier", "Invoice", "Status", "Verified By"]
        rows = [[r["receipt_no"], r["receipt_date"], r["item_name"], r["qty_received"], r["unit"], r["total_cost"], r["supplier_name"] or "—", r["invoice_no"] or "—", r["status"], r["verified_by"] or "—"] for r in rcpts]
    elif rtype == "stock_issue_register":
        isss = stk.list_stock_issues(conn)
        columns = ["Voucher No", "Date", "Item", "Issued", "Returned", "Issued To", "Room / Dept", "Returnable", "Status"]
        rows = [[i["voucher_no"], i["issue_date"], i["item_name"], i["qty_issued"], i["returned_qty"], i["issued_to_name"], i["department_room"] or "—", "Yes" if i["is_returnable"] else "No", i["status"]] for i in isss]
    elif rtype in ("item_stock_ledger", "stock_movement_report"):
        led = stk.list_stock_ledger(conn, from_date=f.get("from_date"), to_date=f.get("to_date"))
        columns = ["Date", "Voucher", "Item Code", "Item Name", "Tx Type", "Opening", "In", "Out", "Return", "Adjust", "Closing"]
        rows = [[l["tx_date"], l["voucher_no"], l["item_code"], l["item_name"], l["tx_type"], l["opening_balance"], l["qty_in"], l["qty_out"], l["qty_returned"], l["qty_adjusted"], l["closing_balance"]] for l in led]
    elif rtype == "stock_adjustment_register":
        adjs = stk.list_stock_adjustments(conn)
        columns = ["Date", "Item", "Type", "Qty Delta", "Status", "Requested By", "Approved By", "Reason"]
        rows = [[a["adj_date"], a["item_name"], a["adj_type"], a["qty_delta"], a["status"], a["requested_by"], a["approved_by"] or "—", a["reason"]] for a in adjs]
    elif rtype == "supplier_stock_report":
        srows = conn.execute(
            """SELECT COALESCE(NULLIF(supplier_name,''), 'Unspecified Vendor') AS supplier, COUNT(*) AS receipts,
                      COALESCE(SUM(qty_received),0) AS total_qty, COALESCE(SUM(total_cost),0) AS total_spend
               FROM erp_stock_receipts WHERE status='VERIFIED' GROUP BY supplier ORDER BY total_spend DESC"""
        ).fetchall()
        columns = ["Supplier Name", "Verified Receipts", "Total Qty Received", "Total Cost (Rs)"]
        rows = [[r["supplier"], r["receipts"], r["total_qty"], round(float(r["total_spend"] or 0), 2)] for r in srows]

    # --- 8 Verification Reports ---
    elif rtype == "annual_stocktaking_report":
        cycs = list_verification_cycles(conn)
        columns = ["Cycle Code", "FY", "Title", "Verification Date", "Team", "Checked", "Discrepancies", "Status"]
        rows = [[c["cycle_code"], c["financial_year"], c["title"], c["verification_date"], c["team_members"] or "—", c["checked_count"], c["discrepancy_count"], c["status"]] for c in cycs]
    elif rtype in ("physical_verification_register", "verification_completion_summary"):
        vrows = conn.execute(
            """SELECT s.*, a.asset_code, a.asset_name, c.cycle_code
               FROM erp_asset_stocktaking s
               JOIN erp_school_assets a ON a.id=s.asset_id
               LEFT JOIN erp_stocktaking_cycles c ON c.id=s.cycle_id
               ORDER BY s.id DESC LIMIT 400"""
        ).fetchall()
        columns = ["Date", "Cycle", "Asset Code", "Asset Name", "Recorded Qty", "Found Qty", "Diff", "Status", "Verified By"]
        rows = [[v["audit_date"], v["cycle_code"] or "Ad-Hoc", v["asset_code"], v["asset_name"], v["recorded_qty"], v["found_qty"], v["discrepancy"], v["verification_status"] or "VERIFIED", v["verified_by"]] for v in vrows]
    elif rtype == "missing_asset_report":
        sub = [a for a in assets if a["condition_status"] == "MISSING"]
        columns, rows = _asset_std_cols(sub)
    elif rtype == "damaged_asset_report":
        sub = [a for a in assets if a["condition_status"] in ("DAMAGED", "NEEDS_REPAIR", "UNDER_REPAIR", "UNSERVICEABLE", "CONDEMNED")]
        columns, rows = _asset_std_cols(sub)
    elif rtype in ("location_mismatch_report", "stock_discrepancy_report", "corrective_action_report"):
        w = "WHERE d.discrepancy_type='LOCATION_MISMATCH'" if rtype == "location_mismatch_report" else ""
        drows = conn.execute(
            f"""SELECT d.*, a.asset_code, a.asset_name, c.cycle_code
                FROM erp_asset_discrepancies d
                JOIN erp_school_assets a ON a.id=d.asset_id
                LEFT JOIN erp_stocktaking_cycles c ON c.id=d.cycle_id
                {w} ORDER BY d.id DESC LIMIT 400"""
        ).fetchall()
        columns = ["Cycle", "Asset Code", "Asset Name", "Discrepancy Type", "Expected", "Found", "Corrective Action", "Status", "Approved By"]
        rows = [[d["cycle_code"] or "—", d["asset_code"], d["asset_name"], d["discrepancy_type"], d["expected_value"], d["found_value"], d["corrective_action"] or d["explanation"] or "—", d["status"], d["approved_by"] or "—"] for d in drows]

    return {
        "report_type": rtype,
        "title": meta["title"],
        "group": meta["group"],
        "financial_year": fy_label,
        "generated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "prepared_by": (actor_user or {}).get("full_name") or (actor_user or {}).get("username") or "Office Administration",
        "total_rows": len(rows),
        "columns": columns,
        "rows": rows,
    }


def export_asset_report_file(conn: sqlite3.Connection, filters: dict, fmt: str = "xlsx", orientation: str = "portrait", actor_user: dict | None = None) -> tuple[bytes, str, str]:
    rep = generate_asset_report(conn, filters, actor_user=actor_user)
    f = str(fmt or "xlsx").strip().lower()
    base = f"FGHS_Assets_{rep['report_type']}_{_today()}"

    if f == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["FULESHWARI GIRLS' HIGHER SECONDARY SCHOOL, SIVASAGAR"])
        w.writerow([rep["title"], f"FY: {rep['financial_year']}", f"Generated: {rep['generated_at']}", f"By: {rep['prepared_by']}"])
        w.writerow([])
        w.writerow(rep["columns"])
        for row in rep["rows"]:
            w.writerow(row)
        return buf.getvalue().encode("utf-8-sig"), f"{base}.csv", "text/csv; charset=utf-8"

    if f == "pdf":
        max_cols = 10 if str(orientation).lower() == "landscape" else 7
        lines = [
            (13, True, "FULESHWARI GIRLS' HIGHER SECONDARY SCHOOL, SIVASAGAR"),
            (11, True, f"{rep['title']}   |   FY: {rep['financial_year']}   |   [{orientation.title()}]"),
            (8.5, False, f"Generated: {rep['generated_at']}   |   Records: {rep['total_rows']}   |   Prepared By: {rep['prepared_by']}"),
            (8.5, False, "-" * 96),
            (8.5, True, " | ".join(str(c)[:15] for c in rep["columns"][:max_cols])),
        ]
        for row in rep["rows"][:65]:
            lines.append((8.0, False, " | ".join(str(v)[:15] for v in row[:max_cols])))
        if rep["total_rows"] > 65:
            lines.append((8.0, False, f"... ({rep['total_rows'] - 65} more rows available in XLSX/CSV export) ..."))
        lines.extend([(8.5, False, " "), (8.5, True, "Store / Inventory In-Charge                    Signature of Principal & Seal")])
        return ops._build_pdf_bytes(lines), f"{base}.pdf", "application/pdf"

    wb = Workbook()
    ws = wb.add_sheet("Assets Stock Report")
    st_t = wb.style(bold=True, size=12, color="1E3A8A")
    st_h = wb.style(bold=True, color="FFFFFF", fill="1E3A8A", border=True, h="center")
    st_c = wb.style(border=True)
    ws.set(1, 1, "FULESHWARI GIRLS' HIGHER SECONDARY SCHOOL, SIVASAGAR", st_t)
    ws.set(2, 1, f"{rep['title']} | FY: {rep['financial_year']} | Generated: {rep['generated_at']} | Prepared By: {rep['prepared_by']}")
    for ci, col in enumerate(rep["columns"], start=1):
        ws.set(4, ci, col, st_h)
        ws.widths[ci] = 18
    for ri, row in enumerate(rep["rows"], start=5):
        for ci, val in enumerate(row, start=1):
            ws.set(ri, ci, val, st_c)
    return wb.to_bytes(), f"{base}.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
