"""HTTP routes for Phase 3 Timetable Integration Bridge (Module D)."""

from . import timetable_approval as ta
from . import timetable_bridge as tb


def register_timetable_routes(route, ApiError, FileResult, dbm, ADMIN_ROLES, AUDIT_READERS, STAFF, EDITORS, EVERYONE):
    TT_READERS = ("super_admin", "principal", "academic", "office", "auditor")
    TT_APPROVAL_EDITORS = ("principal", "academic")
    XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

    def _wrap_ta(fn, *args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except ta.TimetableApprovalError as exc:
            raise ApiError(exc.status, exc.message, extra={"code": exc.code} if exc.code else None)

    @route("GET", "/api/erp/timetable/health-bridge", roles=TT_READERS)
    def erp_tt_health_bridge(req):
        return tb.get_health_bridge(req.conn)

    @route("GET", "/api/erp/timetable/unified", roles=EVERYONE)
    def erp_tt_unified(req):
        q = req.query
        teacher_id = int(q["teacher_id"]) if q.get("teacher_id") else None
        if req.user["role"] == "teacher" and req.user.get("teacher_id"):
            teacher_id = req.user["teacher_id"]
        return tb.get_unified_schedule(
            req.conn,
            section_id=int(q["section_id"]) if q.get("section_id") else None,
            teacher_id=teacher_id,
            subject_id=int(q["subject_id"]) if q.get("subject_id") else None,
            room=q.get("room"),
            stream=q.get("stream"),
            day=int(q["day"]) if q.get("day") is not None and q.get("day") != "" else None,
            sub_date=q.get("sub_date"),
        )

    @route("GET", "/api/erp/timetable/reports", roles=TT_READERS)
    def erp_tt_reports(req):
        try:
            return tb.get_timetable_reports(req.conn, req.query.get("type") or "room")
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/timetable/reports/export", roles=TT_READERS)
    def erp_tt_reports_export(req):
        try:
            data, fname = tb.export_timetable_report_xlsx(req.conn, req.query.get("type") or "room")
            return FileResult(data, fname, XLSX)
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/timetable/substitutes/recommend", roles=TT_READERS)
    def erp_tt_sub_recommend(req):
        q = req.query
        try:
            sid = int(q.get("section_id") or 0)
            day = int(q.get("day_index") if q.get("day_index") is not None else -1)
            period = int(q.get("period") or 0)
        except (TypeError, ValueError):
            raise ApiError(400, "Valid section_id, day_index, and period are required.")
        if not sid or not 0 <= day <= 5 or not 1 <= period <= 8:
            raise ApiError(400, "Valid section_id, day_index (0-5), and period (1-8) are required.")
        return {
            "candidates": tb.recommend_erp_substitutes(
                req.conn,
                section_id=sid,
                day_index=day,
                period=period,
                sub_date=q.get("sub_date"),
            )
        }

    @route("GET", "/api/erp/timetable/substitutions", roles=TT_READERS)
    def erp_tt_sub_list(req):
        return {"items": tb.list_substitutions(req.conn, sub_date=req.query.get("sub_date"))}

    @route("POST", "/api/erp/timetable/substitutions", roles=EDITORS)
    def erp_tt_sub_create(req):
        try:
            return {"substitution": tb.allocate_substitute(req.conn, req.body, req.user, ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/timetable/substitutions/(\\d+)/cancel", roles=EDITORS)
    def erp_tt_sub_cancel(req, sub_id):
        try:
            return tb.cancel_substitute(req.conn, int(sub_id), req.user, ip=req.ip)
        except LookupError as exc:
            raise ApiError(404, str(exc))

    @route("POST", "/api/erp/timetable/generate-controlled", roles=EDITORS)
    def erp_tt_generate_controlled(req):
        _wrap_ta(ta.assert_master_timetable_not_frozen, req.conn)
        try:
            return tb.run_controlled_generation(req.conn, req.body, req.user, ip=req.ip)
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/timetable/notifications", roles=EVERYONE)
    def erp_tt_notifications(req):
        return {"items": tb.list_notifications(req.conn, req.user)}

    @route("POST", "/api/erp/timetable/notifications/(\\d+)/read", roles=EVERYONE)
    def erp_tt_notification_read(req, nid):
        try:
            return tb.mark_notification_read(req.conn, int(nid), req.user)
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))

    # ---------------------------------------------------------------- Principal Timetable Approval & Publishing Workflow
    @route("GET", "/api/erp/timetable/approvals", roles=TT_READERS)
    def erp_tt_approvals_list(req):
        sid = int(req.query["session_id"]) if req.query.get("session_id") else None
        return ta.list_approval_versions(req.conn, status_filter=req.query.get("status"), session_id=sid)

    @route("GET", "/api/erp/timetable/approvals/(\\d+)", roles=TT_READERS)
    def erp_tt_approvals_detail(req, vid):
        return _wrap_ta(ta.get_version_detail, req.conn, int(vid))

    @route("GET", "/api/erp/timetable/approvals/(\\d+)/compare/(\\d+)", roles=TT_READERS)
    def erp_tt_approvals_compare(req, base_vid, target_vid):
        return _wrap_ta(ta.compare_versions, req.conn, int(base_vid), int(target_vid))

    @route("POST", "/api/erp/timetable/approvals/draft-revision", roles=TT_APPROVAL_EDITORS)
    def erp_tt_approvals_draft_revision(req):
        return _wrap_ta(ta.create_draft_revision, req.conn, req.body or {}, req.user, ip=req.ip)

    @route("POST", "/api/erp/timetable/approvals/(\\d+)/sync-working", roles=TT_APPROVAL_EDITORS)
    def erp_tt_approvals_sync(req, vid):
        return _wrap_ta(ta.sync_draft_from_live_timetable, req.conn, int(vid), req.user, ip=req.ip)

    @route("POST", "/api/erp/timetable/approvals/(\\d+)/validate", roles=TT_APPROVAL_EDITORS)
    def erp_tt_approvals_validate(req, vid):
        return _wrap_ta(ta.validate_version, req.conn, int(vid), req.user, ip=req.ip)

    @route("POST", "/api/erp/timetable/approvals/(\\d+)/submit", roles=TT_APPROVAL_EDITORS)
    def erp_tt_approvals_submit(req, vid):
        return _wrap_ta(ta.submit_for_approval, req.conn, int(vid), req.body or {}, req.user, ip=req.ip)

    @route("POST", "/api/erp/timetable/approvals/(\\d+)/revise", roles=TT_APPROVAL_EDITORS)
    def erp_tt_approvals_revise(req, vid):
        return _wrap_ta(ta.revise_rejected_version, req.conn, int(vid), req.user, ip=req.ip)

    @route("POST", "/api/erp/timetable/approvals/(\\d+)/start-review", roles=EVERYONE)
    def erp_tt_approvals_start_review(req, vid):
        return _wrap_ta(ta.start_principal_review, req.conn, int(vid), req.user, ip=req.ip)

    @route("POST", "/api/erp/timetable/approvals/(\\d+)/approve", roles=EVERYONE)
    def erp_tt_approvals_approve(req, vid):
        return _wrap_ta(ta.approve_version, req.conn, int(vid), req.body or {}, req.user, ip=req.ip, auto_publish=False)

    @route("POST", "/api/erp/timetable/approvals/(\\d+)/approve-and-publish", roles=EVERYONE)
    def erp_tt_approvals_approve_publish(req, vid):
        return _wrap_ta(ta.approve_version, req.conn, int(vid), req.body or {}, req.user, ip=req.ip, auto_publish=True)

    @route("POST", "/api/erp/timetable/approvals/(\\d+)/publish", roles=EVERYONE)
    def erp_tt_approvals_publish(req, vid):
        return _wrap_ta(ta.publish_version, req.conn, int(vid), req.body or {}, req.user, ip=req.ip)

    @route("POST", "/api/erp/timetable/approvals/(\\d+)/reject", roles=EVERYONE)
    def erp_tt_approvals_reject(req, vid):
        remarks = (req.body or {}).get("remarks") or (req.body or {}).get("reason") or ""
        return _wrap_ta(ta.reject_or_return_version, req.conn, int(vid), "REJECT", remarks, req.user, ip=req.ip)

    @route("POST", "/api/erp/timetable/approvals/(\\d+)/return", roles=EVERYONE)
    def erp_tt_approvals_return(req, vid):
        remarks = (req.body or {}).get("remarks") or (req.body or {}).get("reason") or ""
        return _wrap_ta(ta.reject_or_return_version, req.conn, int(vid), "RETURN", remarks, req.user, ip=req.ip)

    @route("POST", "/api/erp/timetable/approvals/(\\d+)/withdraw", roles=EVERYONE)
    def erp_tt_approvals_withdraw(req, vid):
        reason = (req.body or {}).get("reason") or (req.body or {}).get("remarks") or ""
        return _wrap_ta(ta.withdraw_published_version, req.conn, int(vid), reason, req.user, ip=req.ip)

    @route("GET", "/api/erp/timetable/freeze-status", roles=EVERYONE)
    def erp_tt_freeze_status(req):
        return ta.get_freeze_status(req.conn, wing=req.query.get("wing") or "secondary")

    @route("POST", "/api/erp/timetable/approvals/(\\d+)/freeze", roles=EVERYONE)
    def erp_tt_approvals_freeze(req, vid):
        reason = (req.body or {}).get("reason") or (req.body or {}).get("remarks") or ""
        return _wrap_ta(ta.freeze_published_version, req.conn, int(vid), reason, req.user, ip=req.ip)

    @route("POST", "/api/erp/timetable/approvals/(\\d+)/unfreeze", roles=EVERYONE)
    def erp_tt_approvals_unfreeze(req, vid):
        reason = (req.body or {}).get("reason") or (req.body or {}).get("remarks") or ""
        return _wrap_ta(ta.unfreeze_published_version, req.conn, int(vid), reason, req.user, ip=req.ip)

    @route("GET", "/api/erp/timetable/official", roles=EVERYONE)
    def erp_tt_official(req):
        q = req.query
        sec_id = int(q["section_id"]) if q.get("section_id") else None
        tid = int(q["teacher_id"]) if q.get("teacher_id") else None
        if req.user["role"] == "teacher":
            tid = req.user.get("teacher_id")
            if not tid:
                return {"published": False, "version": None, "items": [], "message": "Account not linked to teacher record."}
        elif req.user["role"] == "student":
            link = req.conn.execute("SELECT student_id FROM erp_student_accounts WHERE user_id=?", (req.user["id"],)).fetchone()
            enr = (
                req.conn.execute("SELECT section_id FROM erp_student_enrolments WHERE student_id=? AND status='ACTIVE' ORDER BY id DESC LIMIT 1", (link["student_id"],)).fetchone()
                if link else None
            )
            if not enr:
                return {"published": False, "version": None, "items": [], "message": "Student enrolment not linked yet."}
            sec_id = int(enr["section_id"])
        return ta.get_official_published_timetable(req.conn, user=req.user, section_id=sec_id, teacher_id=tid)

    @route("GET", "/api/erp/timetable/balancing-suggestions", roles=TT_READERS)
    def erp_tt_balancing_suggestions(req):
        return ta.generate_balancing_suggestions(req.conn)

    @route("POST", "/api/erp/timetable/balancing-suggestions/apply", roles=TT_APPROVAL_EDITORS)
    def erp_tt_balancing_apply(req):
        return _wrap_ta(ta.apply_balancing_suggestions_to_draft, req.conn, req.body or {}, req.user, ip=req.ip)

    @route("GET", "/api/erp/timetable/substitutions/report", roles=TT_READERS)
    def erp_tt_sub_report(req):
        return tb.get_daily_substitution_report(req.conn, sub_date=req.query.get("sub_date"))

    @route("GET", "/api/erp/timetable/substitutions/report/export", roles=TT_READERS)
    def erp_tt_sub_report_export(req):
        sub_date = (req.query.get("sub_date") or "").strip() or None
        raw = tb.export_substitutions_report_xlsx(req.conn, sub_date=sub_date)
        tag = sub_date or "Daily"
        return FileResult(raw, f"Daily_Substitution_Report_{tag}.xlsx", XLSX)

    @route("GET", "/api/erp/timetable/analytics", roles=TT_READERS)
    def erp_tt_analytics(req):
        return ta.get_timetable_analytics(req.conn)
