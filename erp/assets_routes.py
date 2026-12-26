"""HTTP routes for Assets & Inventory Management (Master, Stock Ledger, Verification Cycles & 36 Reports)."""

from . import admin_ops as ops
from . import assets as ast
from . import assets_verification_reports as avr
from . import inventory_stock as stk
from . import students as stu
from . import upload_security as us


def register_assets_routes(route, ApiError, FileResult, dbm, ADMIN_ROLES, AUDIT_READERS, STAFF, EDITORS, EVERYONE):
    ASSET_READERS = ("super_admin", "principal", "academic", "office", "auditor")
    ASSET_WRITERS = ("super_admin", "principal", "office")
    PRIN_ONLY = ("super_admin", "principal")
    TEACHER_AND_ADMIN = ASSET_READERS + ("teacher",)
    XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

    # ----------------------------------------------------------------------- Dashboard & Catalogs
    @route("GET", "/api/erp/assets/dashboard", roles=ASSET_READERS, perm=("office", "view"))
    def erp_assets_dashboard(req):
        return ast.get_assets_dashboard(req.conn)

    @route("GET", "/api/erp/assets/catalogs", roles=TEACHER_AND_ADMIN)
    def erp_assets_catalogs(req):
        return ast.list_asset_catalogs(req.conn)

    @route("POST", "/api/erp/assets/catalogs/([a-z]+)", roles=ASSET_WRITERS, perm=("office", "edit"))
    def erp_assets_catalogs_save(req, kind):
        try:
            return {"item": ast.save_asset_catalog_entry(req.conn, kind, req.body, req.user, ip=req.ip)}
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    # ----------------------------------------------------------------------- Activity 1: Asset Master v2
    @route("GET", "/api/erp/assets", roles=ASSET_READERS, perm=("office", "view"))
    def erp_assets_list_v2(req):
        q = req.query
        return ast.list_assets_v2(
            req.conn,
            category=q.get("category"),
            asset_type=q.get("asset_type"),
            condition_status=q.get("condition_status"),
            location=q.get("location"),
            custodian=q.get("custodian"),
            financial_year=q.get("financial_year"),
            q=q.get("q"),
            include_archived=str(q.get("include_archived") or "").lower() in ("1", "true", "yes"),
            sort_by=q.get("sort_by") or "asset_code",
            sort_dir=q.get("sort_dir") or "asc",
            page=q.get("page") or 1,
            page_size=q.get("page_size") or 100,
            actor_user=req.user,
        )

    @route("POST", "/api/erp/assets", roles=ASSET_WRITERS, perm=("office", "create"))
    def erp_assets_create_v2(req):
        try:
            return {"asset": ast.save_asset_v2(req.conn, req.body, req.user, ip=req.ip)}
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/assets/(\\d+)", roles=ASSET_READERS, perm=("office", "view"))
    def erp_assets_detail_v2(req, aid):
        try:
            return ast.get_asset_detail(req.conn, int(aid))
        except LookupError as exc:
            raise ApiError(404, str(exc))

    @route("PUT", "/api/erp/assets/(\\d+)", roles=ASSET_WRITERS, perm=("office", "edit"))
    def erp_assets_update_v2(req, aid):
        try:
            return {"asset": ast.save_asset_v2(req.conn, req.body, req.user, asset_id=int(aid), ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/assets/(\\d+)/tag", roles=ASSET_READERS, perm=("office", "view"))
    def erp_assets_tag_print(req, aid):
        try:
            return ast.get_asset_tag_print_data(req.conn, int(aid))
        except LookupError as exc:
            raise ApiError(404, str(exc))

    @route("POST", "/api/erp/assets/(\\d+)/archive", roles=PRIN_ONLY, perm=("office", "approve"))
    def erp_assets_archive(req, aid):
        try:
            return {"asset": ast.archive_or_restore_asset(req.conn, int(aid), archive=True, reason=(req.body or {}).get("reason") or "", user=req.user, ip=req.ip)}
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/assets/(\\d+)/restore", roles=PRIN_ONLY, perm=("office", "approve"))
    def erp_assets_restore(req, aid):
        try:
            return {"asset": ast.archive_or_restore_asset(req.conn, int(aid), archive=False, reason=(req.body or {}).get("reason") or "Restored", user=req.user, ip=req.ip)}
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))

    @route("POST", "/api/erp/assets/(\\d+)/documents", roles=ASSET_WRITERS, perm=("office", "edit"))
    def erp_assets_doc_upload(req, aid):
        b = req.body or {}
        b64 = str(b.get("content_base64") or "").strip()
        if not b64:
            raise ApiError(400, "Please choose a file.")
        try:
            raw = us.decode_base64_upload(b64)
            return {"document": ast.upload_asset_document(req.conn, int(aid), str(b.get("filename") or "doc.pdf"), raw, str(b.get("doc_category") or "INVOICE"), req.user, ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/assets/documents/(\\d+)/download", roles=TEACHER_AND_ADMIN)
    def erp_assets_doc_download(req, doc_id):
        try:
            raw, fname, mime = stu.read_vault_document(req.conn, int(doc_id), expected_module="assets", actor_user=req.user, ip=req.ip)
            return FileResult(raw, fname, mime)
        except LookupError as exc:
            raise ApiError(404, str(exc))

    @route("GET", "/api/erp/assets/template", roles=ASSET_READERS, perm=("office", "view"))
    def erp_assets_template(req):
        return FileResult(ast.build_asset_template_xlsx(req.conn), "ERP_Assets_Import_Template.xlsx", XLSX)

    @route("POST", "/api/erp/assets/import", roles=ASSET_WRITERS, perm=("office", "create"))
    def erp_assets_import(req):
        b = req.body or {}
        b64 = str(b.get("content_base64") or "").strip()
        if not b64:
            raise ApiError(400, "Please upload an .xlsx or .csv file.")
        try:
            raw = us.decode_base64_upload(b64)
            fn, _, _ = us.validate_file_signature(str(b.get("filename") or "assets.xlsx"), raw, allowed_exts={".xlsx", ".csv"})
            return ast.import_assets_bulk(req.conn, raw, fn, commit=bool(b.get("commit")), duplicate_strategy=str(b.get("duplicate_strategy") or "skip"), user=req.user, ip=req.ip)
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/assets/maintenance", roles=ASSET_WRITERS, perm=("office", "edit"))
    def erp_assets_maintenance_add(req):
        try:
            return {"maintenance": ast.record_asset_maintenance(req.conn, req.body, req.user, ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    # ----------------------------------------------------------------------- Activity 3 & Teacher Self-Service
    @route("GET", "/api/erp/assets/specialised", roles=ASSET_READERS, perm=("office", "view"))
    def erp_assets_specialised(req):
        return ast.get_specialised_inventory(req.conn, domain=req.query.get("domain") or "ALL", room=req.query.get("room"))

    @route("GET", "/api/erp/assets/my", roles=TEACHER_AND_ADMIN)
    def erp_assets_my_list(req):
        return ast.get_teacher_assigned_assets_and_requests(req.conn, req.user)

    @route("POST", "/api/erp/assets/acknowledge", roles=TEACHER_AND_ADMIN)
    def erp_assets_ack(req):
        b = req.body or {}
        try:
            return ast.acknowledge_assigned_item(req.conn, kind=str(b.get("kind") or "asset"), target_id=int(b.get("target_id") or 0), note=str(b.get("note") or ""), user=req.user, ip=req.ip)
        except LookupError as exc:
            raise ApiError(404, str(exc))

    # ----------------------------------------------------------------------- Activity 2: Stock Receipt, Issue, Adjustment & Ledger
    @route("GET", "/api/erp/stock/items", roles=ASSET_READERS, perm=("office", "view"))
    def erp_stock_items_list(req):
        q = req.query
        return {"items": stk.list_inventory_items(req.conn, category=q.get("category"), item_type=q.get("item_type"), q=q.get("q"), low_only=str(q.get("low_only") or "").lower() in ("1", "true"))}

    @route("POST", "/api/erp/stock/items", roles=ASSET_WRITERS, perm=("office", "create"))
    def erp_stock_items_save(req):
        try:
            return {"item": stk.save_inventory_item(req.conn, req.body, req.user, ip=req.ip)}
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/stock/alerts", roles=ASSET_READERS, perm=("office", "view"))
    def erp_stock_alerts_get(req):
        return stk.get_stock_alerts(req.conn)

    @route("GET", "/api/erp/stock/receipts", roles=ASSET_READERS, perm=("office", "view"))
    def erp_stock_receipts_list(req):
        q = req.query
        return {"items": stk.list_stock_receipts(req.conn, status=q.get("status"), item_id=int(q["item_id"]) if q.get("item_id") else None)}

    @route("POST", "/api/erp/stock/receipts", roles=ASSET_WRITERS, perm=("office", "create"))
    def erp_stock_receipts_create(req):
        try:
            return {"receipt": stk.save_stock_receipt(req.conn, req.body, req.user, ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/stock/receipts/(\\d+)/decision", roles=ASSET_WRITERS, perm=("office", "edit"))
    def erp_stock_receipts_decide(req, rid):
        b = req.body or {}
        try:
            return {"receipt": stk.verify_or_transition_stock_receipt(req.conn, int(rid), str(b.get("decision") or ""), str(b.get("remarks") or ""), req.user, ip=req.ip)}
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/stock/issues", roles=ASSET_READERS, perm=("office", "view"))
    def erp_stock_issues_list(req):
        q = req.query
        return {"items": stk.list_stock_issues(req.conn, status=q.get("status"), item_id=int(q["item_id"]) if q.get("item_id") else None)}

    @route("POST", "/api/erp/stock/issues", roles=TEACHER_AND_ADMIN)
    def erp_stock_issues_create(req):
        try:
            return {"issue": stk.create_or_request_stock_issue(req.conn, req.body, req.user, ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/stock/issues/(\\d+)/action", roles=ASSET_WRITERS, perm=("office", "edit"))
    def erp_stock_issues_act(req, iid):
        try:
            return {"issue": stk.process_stock_issue_action(req.conn, int(iid), req.body, req.user, ip=req.ip)}
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/stock/adjustments", roles=ASSET_READERS, perm=("office", "view"))
    def erp_stock_adjustments_list(req):
        return {"items": stk.list_stock_adjustments(req.conn, status=req.query.get("status"))}

    @route("POST", "/api/erp/stock/adjustments", roles=ASSET_WRITERS, perm=("office", "edit"))
    def erp_stock_adjustments_create(req):
        try:
            return {"adjustment": stk.create_stock_adjustment(req.conn, req.body, req.user, ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/stock/adjustments/(\\d+)/decision", roles=PRIN_ONLY, perm=("office", "approve"))
    def erp_stock_adjustments_decide(req, aid):
        b = req.body or {}
        try:
            return {"adjustment": stk.decide_stock_adjustment(req.conn, int(aid), str(b.get("decision") or ""), str(b.get("remarks") or ""), req.user, ip=req.ip)}
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/stock/ledger", roles=ASSET_READERS, perm=("office", "view"))
    def erp_stock_ledger_list(req):
        q = req.query
        return {"items": stk.list_stock_ledger(req.conn, item_id=int(q["item_id"]) if q.get("item_id") else None, from_date=q.get("from_date"), to_date=q.get("to_date"))}

    @route("GET", "/api/erp/stock/voucher/([a-z]+)/(\\d+)/print", roles=TEACHER_AND_ADMIN)
    def erp_stock_voucher_print(req, kind, tid):
        try:
            return stk.get_stock_voucher_print_data(req.conn, kind, int(tid))
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/stock/voucher/([a-z]+)/(\\d+)/pdf", roles=TEACHER_AND_ADMIN)
    def erp_stock_voucher_pdf(req, kind, tid):
        try:
            raw, fname = stk.export_stock_voucher_pdf(req.conn, kind, int(tid))
            return FileResult(raw, fname, "application/pdf")
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    # ----------------------------------------------------------------------- Activity 4: Verification Cycles & Discrepancies
    @route("GET", "/api/erp/assets/verification/cycles", roles=ASSET_READERS, perm=("office", "view"))
    def erp_assets_ver_cycles_list(req):
        return {"items": avr.list_verification_cycles(req.conn)}

    @route("POST", "/api/erp/assets/verification/cycles", roles=ASSET_WRITERS, perm=("office", "create"))
    def erp_assets_ver_cycles_create(req):
        try:
            return {"cycle": avr.create_verification_cycle(req.conn, req.body, req.user, ip=req.ip)}
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/assets/verification/cycles/(\\d+)", roles=ASSET_READERS, perm=("office", "view"))
    def erp_assets_ver_cycles_detail(req, cid):
        try:
            return avr.get_verification_cycle_detail(req.conn, int(cid))
        except LookupError as exc:
            raise ApiError(404, str(exc))

    @route("POST", "/api/erp/assets/verification/cycles/(\\d+)/record", roles=ASSET_WRITERS, perm=("office", "edit"))
    def erp_assets_ver_record(req, cid):
        try:
            return avr.record_physical_verification_v2(req.conn, int(cid), req.body, req.user, ip=req.ip)
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/assets/verification/cycles/(\\d+)/transition", roles=ASSET_WRITERS, perm=("office", "edit"))
    def erp_assets_ver_transition(req, cid):
        b = req.body or {}
        try:
            return {"cycle": avr.transition_verification_cycle(req.conn, int(cid), str(b.get("action") or ""), str(b.get("remarks") or ""), req.user, ip=req.ip)}
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/assets/verification/discrepancies/(\\d+)/resolve", roles=PRIN_ONLY, perm=("office", "approve"))
    def erp_assets_disc_resolve(req, did):
        try:
            return {"discrepancy": avr.resolve_discrepancy(req.conn, int(did), req.body, req.user, ip=req.ip)}
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    # ----------------------------------------------------------------------- Activity 5: 36 Asset & Stock Reports
    @route("GET", "/api/erp/assets/reports/catalog", roles=ASSET_READERS, perm=("office", "view"))
    def erp_assets_reports_catalog(req):
        return {"catalog": avr.ASSET_REPORT_CATALOG}

    @route("POST", "/api/erp/assets/reports/generate", roles=ASSET_READERS, perm=("office", "view"))
    def erp_assets_reports_generate(req):
        try:
            return avr.generate_asset_report(req.conn, req.body or {}, actor_user=req.user)
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/assets/reports/export", roles=ASSET_READERS, perm=("office", "export"))
    def erp_assets_reports_export(req):
        q = req.query
        filters = {
            "report_type": q.get("report_type") or "asset_master",
            "financial_year": q.get("financial_year"),
            "category": q.get("category"),
            "room_number": q.get("room_number"),
            "department": q.get("department"),
            "custodian": q.get("custodian"),
            "condition_status": q.get("condition_status"),
            "stock_status": q.get("stock_status"),
            "q": q.get("q"),
            "from_date": q.get("from_date"),
            "to_date": q.get("to_date"),
        }
        try:
            raw, fname, mime = avr.export_asset_report_file(req.conn, filters, fmt=q.get("format") or "xlsx", orientation=q.get("orientation") or "portrait", actor_user=req.user)
            return FileResult(raw, fname, mime)
        except ValueError as exc:
            raise ApiError(400, str(exc))
