"""HTTP routes for PM POSHAN (MDM) Management Module v2."""

from . import pm_poshan_core as core
from . import pm_poshan_reports as rep
from . import pm_poshan_stock_funds as sf
from . import upload_security as us


def register_pm_poshan_routes(route, ApiError, FileResult, dbm, ADMIN_ROLES, AUDIT_READERS, STAFF, EDITORS, EVERYONE):
    PM_READERS = ("super_admin", "principal", "office", "pm_poshan", "auditor")
    PM_WRITERS = ("super_admin", "principal", "office", "pm_poshan")
    PRIN_ONLY = ("super_admin", "principal")
    XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    PDF = "application/pdf"
    CSV = "text/csv; charset=utf-8"

    def _call(fn, *args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    # ----------------------------------------------------------------------- Dashboard & Config
    @route("GET", "/api/erp/pm-poshan/v2/dashboard", roles=PM_READERS)
    def erp_pm_v2_dashboard(req):
        sid = int(req.query["session_id"]) if req.query.get("session_id") else None
        return _call(
            core.get_pm_poshan_v2_dashboard,
            req.conn,
            session_id=sid,
            financial_year=req.query.get("financial_year") or None,
            date_from=req.query.get("date_from") or None,
            date_to=req.query.get("date_to") or None,
            month=req.query.get("month_key") or None,
        )

    @route("GET", "/api/erp/pm-poshan/v2/config", roles=PM_READERS)
    def erp_pm_v2_config_get(req):
        return {
            "config": core.get_pm_config(req.conn),
            "stock_categories": [{"code": c, "label": l} for c, l in core.STOCK_CATEGORIES],
            "fund_categories": [{"code": c, "label": l, "direction": d} for c, l, d in core.PM_FUND_CATEGORIES],
            "registers": rep.get_pm_register_catalog(),
            "reports": rep.get_pm_report_catalog(),
        }

    @route("POST", "/api/erp/pm-poshan/v2/config", roles=PRIN_ONLY)
    def erp_pm_v2_config_save(req):
        return {"config": _call(core.save_pm_config, req.conn, req.body, req.user, ip=req.ip)}

    # ----------------------------------------------------------------------- Daily Meal & Attendance
    @route("GET", "/api/erp/pm-poshan/v2/daily-entries", roles=PM_READERS)
    def erp_pm_v2_daily_list(req):
        sid = int(req.query["session_id"]) if req.query.get("session_id") else None
        items = _call(
            core.list_pm_daily_entries_v2,
            req.conn,
            session_id=sid,
            date_from=req.query.get("date_from") or None,
            date_to=req.query.get("date_to") or None,
            status=req.query.get("status") or None,
        )
        return {"items": items}

    @route("POST", "/api/erp/pm-poshan/v2/daily-entries", roles=PM_WRITERS)
    def erp_pm_v2_daily_save(req):
        eid = int(req.body["id"]) if (req.body or {}).get("id") else None
        return {"item": _call(core.save_pm_daily_entry_v2, req.conn, req.body, req.user, entry_id=eid, ip=req.ip)}

    @route("POST", "/api/erp/pm-poshan/v2/daily-entries/(\\d+)/transition", roles=PM_WRITERS)
    def erp_pm_v2_daily_transition(req, entry_id):
        b = req.body or {}
        return {
            "item": _call(
                core.transition_pm_daily_entry,
                req.conn, int(entry_id), b.get("action") or "", b.get("remarks") or "", req.user, ip=req.ip,
            )
        }

    @route("GET", "/api/erp/pm-poshan/v2/daily-entries/pdf", roles=PM_READERS)
    def erp_pm_v2_daily_pdf(req):
        sid = int(req.query["session_id"]) if req.query.get("session_id") else None
        data, fname = _call(
            core.export_pm_daily_register_pdf,
            req.conn, session_id=sid, date_from=req.query.get("date_from") or None, date_to=req.query.get("date_to") or None,
        )
        return FileResult(data, PDF, us.sanitize_download_filename(fname))

    # ----------------------------------------------------------------------- Stock Receipts, Issues, Ledger & Adjustments
    @route("GET", "/api/erp/pm-poshan/v2/stock/balances", roles=PM_READERS)
    def erp_pm_v2_stock_balances(req):
        low = str(req.query.get("low_stock_only") or "").lower() in ("1", "true", "yes")
        return {
            "items": _call(
                sf.get_pm_stock_balances_v2,
                req.conn,
                category=req.query.get("category") or "",
                store_location=req.query.get("store_location") or "",
                low_stock_only=low,
            )
        }

    @route("GET", "/api/erp/pm-poshan/v2/stock/ledger", roles=PM_READERS)
    def erp_pm_v2_stock_ledger(req):
        return _call(
            sf.get_pm_item_ledger,
            req.conn,
            item_name=req.query.get("item_name") or "",
            date_from=req.query.get("date_from") or "",
            date_to=req.query.get("date_to") or "",
            stock_category=req.query.get("stock_category") or "",
            entry_type=req.query.get("entry_type") or "",
        )

    @route("GET", "/api/erp/pm-poshan/v2/stock/receipts", roles=PM_READERS)
    def erp_pm_v2_receipts_list(req):
        return {
            "items": _call(
                sf.list_pm_stock_receipts,
                req.conn,
                status=req.query.get("status") or "",
                stock_category=req.query.get("stock_category") or "",
                date_from=req.query.get("date_from") or "",
                date_to=req.query.get("date_to") or "",
            )
        }

    @route("POST", "/api/erp/pm-poshan/v2/stock/receipts", roles=PM_WRITERS)
    def erp_pm_v2_receipts_save(req):
        rid = int(req.body["id"]) if (req.body or {}).get("id") else None
        return {"item": _call(sf.save_pm_stock_receipt, req.conn, req.body, req.user, receipt_id=rid, ip=req.ip)}

    @route("POST", "/api/erp/pm-poshan/v2/stock/receipts/(\\d+)/confirm", roles=PM_WRITERS)
    def erp_pm_v2_receipts_confirm(req, receipt_id):
        return {"item": _call(sf.confirm_pm_stock_receipt, req.conn, int(receipt_id), req.user, ip=req.ip)}

    @route("POST", "/api/erp/pm-poshan/v2/stock/receipts/(\\d+)/cancel", roles=PM_WRITERS)
    def erp_pm_v2_receipts_cancel(req, receipt_id):
        return {"item": _call(sf.cancel_pm_stock_receipt, req.conn, int(receipt_id), req.user)}

    @route("POST", "/api/erp/pm-poshan/v2/stock/issues", roles=PM_WRITERS)
    def erp_pm_v2_stock_issue(req):
        return {"item": _call(sf.issue_pm_stock_v2, req.conn, req.body, req.user, ip=req.ip)}

    @route("GET", "/api/erp/pm-poshan/v2/stock/vouchers/([A-Za-z_]+)/(\\d+)/pdf", roles=PM_READERS)
    def erp_pm_v2_stock_voucher_pdf(req, kind, record_id):
        data, fname = _call(sf.export_pm_stock_voucher_pdf, req.conn, kind, int(record_id))
        return FileResult(data, PDF, us.sanitize_download_filename(fname))

    @route("GET", "/api/erp/pm-poshan/v2/stock/adjustments", roles=PM_READERS)
    def erp_pm_v2_adj_list(req):
        return {"items": _call(sf.list_pm_stock_adjustments, req.conn, status=req.query.get("status") or "")}

    @route("POST", "/api/erp/pm-poshan/v2/stock/adjustments", roles=PM_WRITERS)
    def erp_pm_v2_adj_request(req):
        return {"item": _call(sf.request_pm_stock_adjustment, req.conn, req.body, req.user, ip=req.ip)}

    @route("POST", "/api/erp/pm-poshan/v2/stock/adjustments/(\\d+)/transition", roles=PRIN_ONLY)
    def erp_pm_v2_adj_transition(req, adj_id):
        b = req.body or {}
        return {"item": _call(sf.transition_pm_stock_adjustment, req.conn, int(adj_id), b.get("action") or "", b.get("remarks") or "", req.user, ip=req.ip)}

    # ----------------------------------------------------------------------- Food Grain & Variance
    @route("GET", "/api/erp/pm-poshan/v2/foodgrain/allocations", roles=PM_READERS)
    def erp_pm_v2_grain_alloc_list(req):
        sid = int(req.query["session_id"]) if req.query.get("session_id") else None
        return {"items": _call(sf.list_pm_foodgrain_allocations, req.conn, financial_year=req.query.get("financial_year") or "", session_id=sid)}

    @route("POST", "/api/erp/pm-poshan/v2/foodgrain/allocations", roles=PM_WRITERS)
    def erp_pm_v2_grain_alloc_save(req):
        return {"item": _call(sf.save_pm_foodgrain_allocation, req.conn, req.body, req.user, ip=req.ip)}

    @route("GET", "/api/erp/pm-poshan/v2/foodgrain/variance", roles=PM_READERS)
    def erp_pm_v2_grain_variance(req):
        sid = int(req.query["session_id"]) if req.query.get("session_id") else None
        return _call(sf.get_pm_foodgrain_variance, req.conn, date_from=req.query.get("date_from") or "", date_to=req.query.get("date_to") or "", session_id=sid)

    # ----------------------------------------------------------------------- Fund Management & Bills
    @route("GET", "/api/erp/pm-poshan/v2/funds/summary", roles=PM_READERS)
    def erp_pm_v2_funds_summary(req):
        sid = int(req.query["session_id"]) if req.query.get("session_id") else None
        return _call(sf.get_pm_fund_summary_v2, req.conn, financial_year=req.query.get("financial_year") or "", session_id=sid)

    @route("GET", "/api/erp/pm-poshan/v2/funds/entries", roles=PM_READERS)
    def erp_pm_v2_funds_entries(req):
        return {
            "items": _call(
                sf.list_pm_fund_entries_v2,
                req.conn,
                financial_year=req.query.get("financial_year") or "",
                fund_head=req.query.get("fund_head") or "",
                approval_status=req.query.get("approval_status") or "",
                date_from=req.query.get("date_from") or "",
                date_to=req.query.get("date_to") or "",
                voucher_no=req.query.get("voucher_no") or "",
            )
        }

    @route("POST", "/api/erp/pm-poshan/v2/funds/entries", roles=PM_WRITERS)
    def erp_pm_v2_funds_save(req):
        return {"item": _call(sf.save_pm_fund_entry_v2, req.conn, req.body, req.user, ip=req.ip)}

    @route("POST", "/api/erp/pm-poshan/v2/funds/entries/(\\d+)/transition", roles=PM_WRITERS)
    def erp_pm_v2_funds_transition(req, entry_id):
        b = req.body or {}
        return {"item": _call(sf.transition_pm_fund_entry, req.conn, int(entry_id), b.get("action") or "", b.get("remarks") or "", req.user, ip=req.ip)}

    @route("POST", "/api/erp/pm-poshan/v2/attachments/([A-Za-z_]+)/(\\d+)", roles=PM_WRITERS)
    def erp_pm_v2_attachment_upload(req, kind, target_id):
        return {"document": _call(sf.upload_pm_v2_supporting_doc, req.conn, kind, int(target_id), req.body, req.user, ip=req.ip)}

    @route("GET", "/api/erp/pm-poshan/v2/attachments/(\\d+)/download", roles=PM_READERS)
    def erp_pm_v2_attachment_download(req, doc_id):
        data, ctype, fname = _call(sf.download_pm_v2_supporting_doc, req.conn, int(doc_id), req.user, ip=req.ip)
        return FileResult(data, ctype, us.sanitize_download_filename(fname))

    # ----------------------------------------------------------------------- CCH Staff & Attendance
    @route("GET", "/api/erp/pm-poshan/v2/cch/staff", roles=PM_READERS)
    def erp_pm_v2_cch_staff_list(req):
        act = str(req.query.get("active_only") or "").lower() in ("1", "true")
        return {"items": _call(sf.list_pm_cch_staff, req.conn, active_only=act)}

    @route("POST", "/api/erp/pm-poshan/v2/cch/staff", roles=PM_WRITERS)
    def erp_pm_v2_cch_staff_save(req):
        sid = int(req.body["id"]) if (req.body or {}).get("id") else None
        return {"item": _call(sf.save_pm_cch_staff, req.conn, req.body, req.user, staff_id=sid, ip=req.ip)}

    @route("GET", "/api/erp/pm-poshan/v2/cch/attendance", roles=PM_READERS)
    def erp_pm_v2_cch_att_list(req):
        return {"items": _call(sf.list_pm_cch_attendance, req.conn, month_key=req.query.get("month_key") or "")}

    @route("POST", "/api/erp/pm-poshan/v2/cch/attendance", roles=PM_WRITERS)
    def erp_pm_v2_cch_att_save(req):
        return {"item": _call(sf.save_pm_cch_attendance, req.conn, req.body, req.user, ip=req.ip)}

    # ----------------------------------------------------------------------- Validator, 10 Registers & 24 Reports + Exports
    @route("GET", "/api/erp/pm-poshan/v2/validate", roles=PM_READERS)
    def erp_pm_v2_validate(req):
        sid = int(req.query["session_id"]) if req.query.get("session_id") else None
        return _call(
            rep.validate_pm_poshan_period,
            req.conn,
            date_from=req.query.get("date_from") or "",
            date_to=req.query.get("date_to") or "",
            month_key=req.query.get("month_key") or "",
            session_id=sid,
        )

    @route("GET", "/api/erp/pm-poshan/v2/registers/([A-Za-z0-9_-]+)", roles=PM_READERS)
    def erp_pm_v2_register_get(req, code_str):
        sid = int(req.query["session_id"]) if req.query.get("session_id") else None
        return _call(
            rep.generate_pm_register,
            req.conn, code_str,
            date_from=req.query.get("date_from") or "",
            date_to=req.query.get("date_to") or "",
            month_key=req.query.get("month_key") or "",
            session_id=sid,
        )

    @route("GET", "/api/erp/pm-poshan/v2/registers/([A-Za-z0-9_-]+)/export", roles=PM_READERS)
    def erp_pm_v2_register_export(req, code_str):
        sid = int(req.query["session_id"]) if req.query.get("session_id") else None
        pack = _call(
            rep.generate_pm_register,
            req.conn, code_str,
            date_from=req.query.get("date_from") or "",
            date_to=req.query.get("date_to") or "",
            month_key=req.query.get("month_key") or "",
            session_id=sid,
        )
        fmt = str(req.query.get("fmt") or "pdf").strip().lower()
        portrait = str(req.query.get("orientation") or "landscape").strip().lower() == "portrait"
        if fmt == "csv":
            data, fname = rep.export_pm_tabular_csv(pack)
            return FileResult(data, CSV, us.sanitize_download_filename(fname))
        if fmt == "xlsx":
            data, fname = rep.export_pm_tabular_xlsx(pack)
            return FileResult(data, XLSX, us.sanitize_download_filename(fname))
        data, fname = rep.export_pm_tabular_pdf(req.conn, pack, portrait=portrait)
        return FileResult(data, PDF, us.sanitize_download_filename(fname))

    @route("GET", "/api/erp/pm-poshan/v2/reports/([A-Za-z0-9_-]+)", roles=PM_READERS)
    def erp_pm_v2_report_get(req, code_str):
        sid = int(req.query["session_id"]) if req.query.get("session_id") else None
        return _call(
            rep.generate_pm_report,
            req.conn, code_str,
            month_key=req.query.get("month_key") or "",
            quarter_key=req.query.get("quarter_key") or "Q1",
            financial_year=req.query.get("financial_year") or "",
            date_from=req.query.get("date_from") or "",
            date_to=req.query.get("date_to") or "",
            session_id=sid,
        )

    @route("GET", "/api/erp/pm-poshan/v2/reports/([A-Za-z0-9_-]+)/export", roles=PM_READERS)
    def erp_pm_v2_report_export(req, code_str):
        sid = int(req.query["session_id"]) if req.query.get("session_id") else None
        pack = _call(
            rep.generate_pm_report,
            req.conn, code_str,
            month_key=req.query.get("month_key") or "",
            quarter_key=req.query.get("quarter_key") or "Q1",
            financial_year=req.query.get("financial_year") or "",
            date_from=req.query.get("date_from") or "",
            date_to=req.query.get("date_to") or "",
            session_id=sid,
        )
        fmt = str(req.query.get("fmt") or "pdf").strip().lower()
        portrait = str(req.query.get("orientation") or "landscape").strip().lower() == "portrait"
        if fmt == "csv":
            data, fname = rep.export_pm_tabular_csv(pack)
            return FileResult(data, CSV, us.sanitize_download_filename(fname))
        if fmt == "xlsx":
            data, fname = rep.export_pm_tabular_xlsx(pack)
            return FileResult(data, XLSX, us.sanitize_download_filename(fname))
        data, fname = rep.export_pm_tabular_pdf(req.conn, pack, portrait=portrait)
        return FileResult(data, PDF, us.sanitize_download_filename(fname))
