"""HTTP routes for Phase 6 Administration (Modules I Finance, J PM POSHAN, K Office/Assets, M Library)."""

from . import admin_ops as ops


def register_admin_ops_routes(route, ApiError, FileResult, dbm, ADMIN_ROLES, AUDIT_READERS, STAFF, EDITORS, EVERYONE):
    FIN_READERS = ("super_admin", "principal", "office", "auditor")
    FIN_WRITERS = ("super_admin", "principal", "office")
    PM_READERS = ("super_admin", "principal", "office", "pm_poshan", "auditor")
    PM_WRITERS = ("super_admin", "principal", "office", "pm_poshan")
    OFF_READERS = ("super_admin", "principal", "office", "auditor")
    OFF_WRITERS = ("super_admin", "principal", "office")
    LIB_CATALOG_READERS = ("super_admin", "principal", "librarian", "teacher", "student", "auditor")
    LIB_CIRC_READERS = ("super_admin", "principal", "librarian", "auditor")
    LIB_WRITERS = ("super_admin", "principal", "librarian")

    XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    PDF = "application/pdf"

    # ---------------------------------------------------------------- Module I: Finance & Accounts
    @route("GET", "/api/erp/finance/overview", roles=FIN_READERS, perm=("finance", "view"))
    def erp_finance_overview(req):
        q = req.query
        try:
            return ops.list_finance_overview(
                req.conn,
                session_id=int(q["session_id"]) if q.get("session_id") else None,
                ledger_book=q.get("ledger_book"),
                fund_id=int(q["fund_id"]) if q.get("fund_id") else None,
                date_from=q.get("date_from"),
                date_to=q.get("date_to"),
            )
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/finance/funds", roles=FIN_WRITERS, perm=("finance", "create"))
    def erp_finance_fund_create(req):
        try:
            return {"fund": ops.create_fund(req.conn, req.body, req.user, ip=req.ip)}
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/finance/transactions", roles=FIN_WRITERS, perm=("finance", "create"))
    def erp_finance_txn_create(req):
        try:
            return {"transaction": ops.record_transaction(req.conn, req.body, req.user, ip=req.ip)}
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/finance/transactions/(\\d+)/reverse", roles=FIN_WRITERS, perm=("finance", "edit"))
    def erp_finance_txn_reverse(req, txn_id):
        try:
            res = ops.reverse_transaction(
                req.conn,
                int(txn_id),
                req.body.get("reason", ""),
                req.user,
                ip=req.ip,
            )
            return res
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/finance/export", roles=FIN_READERS, perm=("finance", "export"))
    def erp_finance_export(req):
        sid = int(req.query["session_id"]) if req.query.get("session_id") else None
        raw, fname = ops.export_finance_xlsx(req.conn, session_id=sid)
        return FileResult(raw, fname, XLSX)

    @route("POST", "/api/erp/finance/funds/(\\d+)/budget", roles=FIN_WRITERS, perm=("finance", "edit"))
    def erp_finance_fund_budget(req, fund_id):
        try:
            return {"fund": ops.update_fund_budget(req.conn, int(fund_id), req.body or {}, req.user, ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/finance/transactions/(\\d+)/bill", roles=FIN_WRITERS, perm=("finance", "edit"))
    def erp_finance_txn_bill_upload(req, txn_id):
        from . import upload_security as us

        b = req.body or {}
        b64 = str(b.get("content_base64") or "").strip()
        if not b64:
            raise ApiError(400, "Please select a bill or voucher file to upload.")
        try:
            raw = us.decode_base64_upload(b64)
            return {
                "attachment": ops.attach_voucher_bill(
                    req.conn,
                    int(txn_id),
                    str(b.get("filename") or "bill.pdf"),
                    raw,
                    str(b.get("mime_type") or ""),
                    req.user,
                    ip=req.ip,
                )
            }
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/finance/bills/(\\d+)/download", roles=FIN_READERS, perm=("finance", "view"))
    def erp_finance_bill_download(req, doc_id):
        try:
            raw, fname, mime = ops.read_finance_bill(req.conn, int(doc_id), req.user, ip=req.ip)
            return FileResult(raw, fname, mime)
        except LookupError as exc:
            raise ApiError(404, str(exc))

    @route("POST", "/api/erp/finance/transactions/(\\d+)/approve", roles=("super_admin", "principal"), perm=("finance", "edit"))
    def erp_finance_txn_approve(req, txn_id):
        try:
            return {"transaction": ops.approve_finance_voucher(req.conn, int(txn_id), req.body or {}, req.user, ip=req.ip)}
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/finance/period-lock", roles=FIN_WRITERS, perm=("finance", "edit"))
    def erp_finance_period_lock(req):
        try:
            return {"period_lock": ops.transition_finance_period_lock(req.conn, req.body or {}, req.user, ip=req.ip)}
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/finance/uc-summary", roles=FIN_READERS, perm=("finance", "view"))
    def erp_finance_uc_summary(req):
        q = req.query
        try:
            return ops.get_finance_uc_summary(
                req.conn,
                session_id=int(q["session_id"]) if q.get("session_id") else None,
                date_from=q.get("date_from"),
                date_to=q.get("date_to"),
            )
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/finance/uc-summary/pdf", roles=FIN_READERS, perm=("finance", "export"))
    def erp_finance_uc_pdf(req):
        q = req.query
        try:
            raw, fname = ops.export_finance_uc_pdf(
                req.conn,
                session_id=int(q["session_id"]) if q.get("session_id") else None,
                date_from=q.get("date_from"),
                date_to=q.get("date_to"),
            )
            return FileResult(raw, fname, PDF)
        except ValueError as exc:
            raise ApiError(400, str(exc))

    # ---------------------------------------------------------------- Module J: PM POSHAN (ERP-009 Complete)
    @route("GET", "/api/erp/pm-poshan/dashboard", roles=PM_READERS, perm=("pm_poshan", "view"))
    def erp_pm_dashboard(req):
        q = req.query
        sid = int(q["session_id"]) if q.get("session_id") else None
        try:
            return ops.get_pm_dashboard(
                req.conn,
                session_id=sid,
                date_from=q.get("date_from"),
                date_to=q.get("date_to"),
                month=q.get("month"),
            )
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/pm-poshan/balances", roles=PM_READERS, perm=("pm_poshan", "view"))
    def erp_pm_balances(req):
        return {"balances": ops.get_pm_stock_balances(req.conn)}

    @route("GET", "/api/erp/pm-poshan/menus", roles=PM_READERS, perm=("pm_poshan", "view"))
    def erp_pm_menus_list(req):
        active_only = req.query.get("active_only", "1") != "0"
        return {"items": ops.list_pm_menus(req.conn, active_only=active_only)}

    @route("POST", "/api/erp/pm-poshan/menus", roles=PM_WRITERS, perm=("pm_poshan", "edit"))
    def erp_pm_menu_save(req):
        try:
            return {"menu": ops.save_pm_menu(req.conn, req.body, req.user, ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/pm-poshan/eligible-attendance", roles=PM_READERS, perm=("pm_poshan", "view"))
    def erp_pm_eligible_attendance(req):
        q = req.query
        try:
            return ops.get_pm_eligible_attendance(
                req.conn,
                meal_date=q.get("meal_date"),
                grade_band=q.get("grade_band") or "UPPER_PRIMARY",
                session_id=int(q["session_id"]) if q.get("session_id") else None,
            )
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/pm-poshan/calculate", roles=PM_READERS, perm=("pm_poshan", "view"))
    def erp_pm_calculate(req):
        b = req.body or {}
        try:
            return ops.calculate_pm_requirements(
                req.conn,
                meals_served=int(b.get("meals_served") or 0),
                grade_band=b.get("grade_band") or "UPPER_PRIMARY",
                meal_days=int(b.get("meal_days") or 1),
            )
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/pm-poshan/norms", roles=PM_WRITERS, perm=("pm_poshan", "edit"))
    def erp_pm_norm_save(req):
        try:
            return {"norm": ops.save_pm_norm(req.conn, req.body, req.user, ip=req.ip)}
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/pm-poshan/purchases", roles=PM_WRITERS, perm=("pm_poshan", "create"))
    def erp_pm_purchase_save(req):
        try:
            return {"entry": ops.record_pm_purchase(req.conn, req.body, req.user, ip=req.ip)}
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/pm-poshan/issues", roles=PM_WRITERS, perm=("pm_poshan", "create"))
    def erp_pm_issue_save(req):
        try:
            return {"entry": ops.record_pm_stock_issue(req.conn, req.body, req.user, ip=req.ip)}
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/pm-poshan/ledger/(\\d+)/bills", roles=PM_READERS, perm=("pm_poshan", "view"))
    def erp_pm_bills_list(req, ledger_id):
        try:
            return {"items": ops.list_pm_stock_bills(req.conn, int(ledger_id))}
        except LookupError as exc:
            raise ApiError(404, str(exc))

    @route("POST", "/api/erp/pm-poshan/ledger/(\\d+)/bills", roles=PM_WRITERS, perm=("pm_poshan", "create"))
    def erp_pm_bill_upload(req, ledger_id):
        b = req.body or {}
        try:
            doc = ops.upload_pm_stock_bill(
                req.conn,
                int(ledger_id),
                filename=str(b.get("filename") or ""),
                content_base64=str(b.get("content_base64") or ""),
                user=req.user,
                ip=req.ip,
            )
            return {"bill": doc}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/pm-poshan/bills/(\\d+)", roles=PM_READERS, perm=("pm_poshan", "view"))
    def erp_pm_bill_download(req, doc_id):
        try:
            raw, fname, mime = ops.download_pm_stock_bill(req.conn, int(doc_id), req.user, ip=req.ip)
            return FileResult(raw, fname, mime)
        except LookupError as exc:
            raise ApiError(404, str(exc))

    @route("GET", "/api/erp/pm-poshan/purchase-lists", roles=PM_READERS, perm=("pm_poshan", "view"))
    def erp_pm_purchase_lists(req):
        sid = int(req.query["session_id"]) if req.query.get("session_id") else None
        return {"items": ops.list_pm_purchase_lists(req.conn, session_id=sid)}

    @route("POST", "/api/erp/pm-poshan/purchase-lists", roles=PM_WRITERS, perm=("pm_poshan", "create"))
    def erp_pm_purchase_list_create(req):
        try:
            return {"purchase_list": ops.generate_pm_purchase_list(req.conn, req.body, req.user, ip=req.ip)}
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/pm-poshan/purchase-lists/(\\d+)/verify", roles=PM_WRITERS, perm=("pm_poshan", "edit"))
    def erp_pm_purchase_list_verify(req, list_id):
        try:
            return {"purchase_list": ops.verify_pm_purchase_list(req.conn, int(list_id), req.user, ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))

    @route("POST", "/api/erp/pm-poshan/purchase-lists/items/(\\d+)/receive", roles=PM_WRITERS, perm=("pm_poshan", "create"))
    def erp_pm_purchase_list_receive(req, item_id):
        try:
            return ops.receive_pm_purchase_list_item(req.conn, int(item_id), req.body or {}, req.user, ip=req.ip)
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/pm-poshan/funds", roles=PM_READERS, perm=("pm_poshan", "view"))
    def erp_pm_funds_get(req):
        q = req.query
        try:
            return ops.get_pm_fund_summary(
                req.conn,
                session_id=int(q["session_id"]) if q.get("session_id") else None,
                date_from=q.get("date_from"),
                date_to=q.get("date_to"),
            )
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/pm-poshan/funds", roles=PM_WRITERS, perm=("pm_poshan", "create"))
    def erp_pm_fund_save(req):
        try:
            return {"entry": ops.record_pm_fund_entry(req.conn, req.body, req.user, ip=req.ip)}
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/pm-poshan/meals", roles=PM_WRITERS, perm=("pm_poshan", "create"))
    def erp_pm_meal_save(req):
        try:
            return {"meal": ops.record_pm_daily_meal(req.conn, req.body, req.user, ip=req.ip)}
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/pm-poshan/monthly-report", roles=PM_READERS, perm=("pm_poshan", "view"))
    def erp_pm_monthly_report(req):
        q = req.query
        try:
            return ops.get_pm_monthly_report(
                req.conn,
                month=q.get("month"),
                session_id=int(q["session_id"]) if q.get("session_id") else None,
            )
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/pm-poshan/report/pdf", roles=PM_READERS, perm=("pm_poshan", "export"))
    def erp_pm_report_pdf(req):
        q = req.query
        try:
            raw, fname = ops.export_pm_poshan_pdf(
                req.conn,
                session_id=int(q["session_id"]) if q.get("session_id") else None,
                month=q.get("month"),
            )
            return FileResult(raw, fname, PDF)
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/pm-poshan/export", roles=PM_READERS, perm=("pm_poshan", "export"))
    def erp_pm_export(req):
        q = req.query
        sid = int(q["session_id"]) if q.get("session_id") else None
        try:
            raw, fname = ops.export_pm_poshan_xlsx(
                req.conn,
                session_id=sid,
                date_from=q.get("date_from"),
                date_to=q.get("date_to"),
                month=q.get("month"),
            )
            return FileResult(raw, fname, XLSX)
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/pm-poshan/kitchen", roles=PM_READERS, perm=("pm_poshan", "view"))
    def erp_pm_kitchen_list(req):
        sid = int(req.query["session_id"]) if req.query.get("session_id") else None
        return {"items": ops.list_pm_kitchen_logs(req.conn, session_id=sid), "locks": ops.list_pm_month_locks(req.conn, session_id=sid)}

    @route("POST", "/api/erp/pm-poshan/kitchen", roles=PM_WRITERS, perm=("pm_poshan", "create"))
    def erp_pm_kitchen_save(req):
        try:
            return {"log": ops.save_pm_kitchen_log(req.conn, req.body, req.user, ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/pm-poshan/month-lock", roles=PM_WRITERS, perm=("pm_poshan", "edit"))
    def erp_pm_month_lock_transition(req):
        try:
            return {"lock": ops.transition_pm_month_lock(req.conn, req.body, req.user, ip=req.ip)}
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    # ---------------------------------------------------------------- Module K: Office & Assets
    @route("GET", "/api/erp/office/records", roles=OFF_READERS, perm=("office", "view"))
    def erp_office_records_list(req):
        q = req.query
        try:
            return {
                "items": ops.list_office_records(
                    req.conn,
                    session_id=int(q["session_id"]) if q.get("session_id") else None,
                    record_type=q.get("record_type"),
                    search=q.get("search"),
                    date_from=q.get("date_from"),
                    date_to=q.get("date_to"),
                )
            }
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/office/records", roles=OFF_WRITERS, perm=("office", "create"))
    def erp_office_records_create(req):
        try:
            return {"record": ops.create_office_record(req.conn, req.body, req.user, ip=req.ip)}
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("PUT", "/api/erp/office/records/(\\d+)/status", roles=OFF_WRITERS, perm=("office", "edit"))
    def erp_office_records_status(req, rec_id):
        try:
            return {"record": ops.update_office_record_status(req.conn, int(rec_id), req.body, req.user, ip=req.ip)}
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/office/records/(\\d+)/pdf", roles=OFF_READERS, perm=("office", "export"))
    def erp_office_record_pdf(req, rec_id):
        try:
            raw, fname = ops.export_office_record_pdf(req.conn, int(rec_id))
            return FileResult(raw, fname, PDF)
        except ValueError as exc:
            raise ApiError(404, str(exc))

    @route("GET", "/api/erp/office/records/export", roles=OFF_READERS, perm=("office", "export"))
    def erp_office_records_export(req):
        q = req.query
        try:
            raw, fname = ops.export_office_records_xlsx(
                req.conn,
                session_id=int(q["session_id"]) if q.get("session_id") else None,
                record_type=q.get("record_type"),
                search=q.get("search"),
                date_from=q.get("date_from"),
                date_to=q.get("date_to"),
            )
            return FileResult(raw, fname, XLSX)
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/office/templates", roles=OFF_READERS + ("academic",))
    def erp_office_templates(req):
        return {"items": ops.list_office_templates()}

    @route("GET", "/api/erp/office/records/(\\d+)/attachments", roles=OFF_READERS, perm=("office", "view"))
    def erp_office_record_attachments(req, rec_id):
        try:
            return {"items": ops.list_office_attachments(req.conn, int(rec_id))}
        except LookupError as exc:
            raise ApiError(404, str(exc))

    @route("POST", "/api/erp/office/records/(\\d+)/attachments", roles=OFF_WRITERS, perm=("office", "create"))
    def erp_office_record_attach_upload(req, rec_id):
        b = req.body or {}
        try:
            doc = ops.upload_office_attachment(
                req.conn,
                int(rec_id),
                filename=str(b.get("filename") or ""),
                content_base64=str(b.get("content_base64") or ""),
                user=req.user,
                ip=req.ip,
            )
            return {"attachment": doc}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/office/attachments/(\\d+)", roles=OFF_READERS, perm=("office", "view"))
    def erp_office_attachment_download(req, doc_id):
        try:
            raw, fname, mime = ops.download_office_attachment(req.conn, int(doc_id), req.user, ip=req.ip)
            return FileResult(raw, fname, mime)
        except LookupError as exc:
            raise ApiError(404, str(exc))

    @route("GET", "/api/erp/office/assets", roles=OFF_READERS, perm=("office", "view"))
    def erp_office_assets_list(req):
        return {"items": ops.list_assets(req.conn, category=req.query.get("category"))}

    @route("POST", "/api/erp/office/assets", roles=OFF_WRITERS, perm=("office", "create"))
    def erp_office_assets_save(req):
        try:
            return {"asset": ops.save_asset(req.conn, req.body, req.user, ip=req.ip)}
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/office/records/(\\d+)/workflow", roles=OFF_WRITERS + ("academic",), perm=("office", "edit"))
    def erp_office_record_workflow(req, rec_id):
        try:
            return {"record": ops.transition_office_record_workflow(req.conn, int(rec_id), req.body, req.user, ip=req.ip)}
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/office/visitors", roles=OFF_READERS, perm=("office", "view"))
    def erp_office_visitors_list(req):
        q = req.query
        return {"items": ops.list_visitors(req.conn, session_id=int(q["session_id"]) if q.get("session_id") else None, status=q.get("status"), search=q.get("search"))}

    @route("POST", "/api/erp/office/visitors", roles=OFF_WRITERS, perm=("office", "create"))
    def erp_office_visitors_log(req):
        try:
            return {"visitor": ops.log_visitor(req.conn, req.body, req.user, ip=req.ip)}
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/office/visitors/(\\d+)/checkout", roles=OFF_WRITERS, perm=("office", "edit"))
    def erp_office_visitors_checkout(req, vis_id):
        try:
            return {"visitor": ops.checkout_visitor(req.conn, int(vis_id), req.user, ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))

    @route("GET", "/api/erp/office/assets/movements", roles=OFF_READERS, perm=("office", "view"))
    def erp_office_asset_movements(req):
        q = req.query
        return {"items": ops.list_asset_movements(req.conn, session_id=int(q["session_id"]) if q.get("session_id") else None, asset_id=int(q["asset_id"]) if q.get("asset_id") else None)}

    @route("POST", "/api/erp/office/assets/movements", roles=OFF_WRITERS, perm=("office", "edit"))
    def erp_office_asset_movement_add(req):
        try:
            return {"movement": ops.record_asset_movement(req.conn, req.body, req.user, ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/office/assets/movements/(\\d+)/decision", roles=("super_admin", "principal"), perm=("office", "approve"))
    def erp_office_asset_disposal_decision(req, mov_id):
        b = req.body or {}
        try:
            return {"movement": ops.approve_asset_disposal(req.conn, int(mov_id), b.get("decision", ""), b.get("remarks", ""), req.user, ip=req.ip)}
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/office/assets/stocktaking", roles=OFF_READERS, perm=("office", "view"))
    def erp_office_asset_stocktaking_list(req):
        q = req.query
        return {"items": ops.list_asset_stocktaking(req.conn, session_id=int(q["session_id"]) if q.get("session_id") else None)}

    @route("POST", "/api/erp/office/assets/stocktaking", roles=OFF_WRITERS, perm=("office", "edit"))
    def erp_office_asset_stocktaking_add(req):
        try:
            return {"audit": ops.record_asset_stocktaking(req.conn, req.body, req.user, ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/office/assets/export", roles=OFF_READERS, perm=("office", "export"))
    def erp_office_assets_export(req):
        sid = int(req.query["session_id"]) if req.query.get("session_id") else None
        raw, fname = ops.export_assets_xlsx(req.conn, session_id=sid)
        return FileResult(raw, fname, XLSX)

    # ---------------------------------------------------------------- Module M: Library Management
    @route("GET", "/api/erp/library/books", roles=LIB_CATALOG_READERS)
    def erp_library_books_list(req):
        q = req.query
        return {
            "items": ops.list_books(
                req.conn,
                search=q.get("search"),
                category=q.get("category"),
                language=q.get("language"),
            )
        }

    @route("POST", "/api/erp/library/books", roles=LIB_WRITERS, perm=("library", "create"))
    def erp_library_books_save(req):
        try:
            return {"book": ops.add_or_update_book(req.conn, req.body, req.user, ip=req.ip)}
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/library/issues", roles=LIB_CIRC_READERS, perm=("library", "view"))
    def erp_library_issues_list(req):
        q = req.query
        return {"items": ops.list_issues(req.conn, status=q.get("status"), search=q.get("search"))}

    @route("POST", "/api/erp/library/issues", roles=LIB_WRITERS, perm=("library", "create"))
    def erp_library_issue_book(req):
        try:
            return {"issue": ops.issue_book(req.conn, req.body, req.user, ip=req.ip)}
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/library/issues/(\\d+)/return", roles=LIB_WRITERS, perm=("library", "edit"))
    def erp_library_return_book(req, issue_id):
        try:
            return {"issue": ops.return_book(req.conn, int(issue_id), req.body, req.user, ip=req.ip)}
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/library/export", roles=LIB_CIRC_READERS, perm=("library", "export"))
    def erp_library_export(req):
        raw, fname = ops.export_library_xlsx(req.conn)
        return FileResult(raw, fname, XLSX)
