"""HTTP routes for Phase 4 Attendance & Leave (Modules E & F)."""

from . import attendance as att


def register_attendance_routes(route, ApiError, FileResult, dbm, ADMIN_ROLES, AUDIT_READERS, STAFF, EDITORS, EVERYONE):
    ATT_READERS = ("super_admin", "principal", "academic", "office", "auditor")
    ATT_MARKERS = ("super_admin", "principal", "academic", "office", "teacher")
    ATT_ALL = ATT_MARKERS + ("auditor",)
    XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

    @route("GET", "/api/erp/attendance/sections", roles=ATT_ALL, perm=("attendance", "view"))
    def erp_att_sections(req):
        return att.get_accessible_sections(req.conn, req.user)

    @route("GET", "/api/erp/attendance/students/daily", roles=ATT_ALL, perm=("attendance", "view"))
    def erp_att_stu_daily_get(req):
        q = req.query
        try:
            sid = int(q.get("section_id") or 0)
            if not sid:
                raise ValueError("section_id is required.")
            return att.get_student_daily_attendance(
                req.conn,
                section_id=sid,
                att_date=q.get("date") or "",
                session_id=int(q["session_id"]) if q.get("session_id") else None,
                user=req.user,
            )
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/attendance/students/daily", roles=ATT_MARKERS, perm=("attendance", "create"))
    def erp_att_stu_daily_post(req):
        try:
            return att.save_student_daily_attendance(req.conn, req.body, req.user, ip=req.ip)
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/attendance/students/monthly", roles=ATT_ALL, perm=("attendance", "view"))
    def erp_att_stu_monthly(req):
        q = req.query
        try:
            sid = int(q.get("section_id") or 0)
            if not sid:
                raise ValueError("section_id is required.")
            return att.get_student_monthly_register(
                req.conn,
                section_id=sid,
                month=q.get("month") or "",
                session_id=int(q["session_id"]) if q.get("session_id") else None,
                absence_threshold=int(q.get("threshold") or 3),
                user=req.user,
            )
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/attendance/students/monthly/export", roles=ATT_READERS, perm=("attendance", "export"))
    def erp_att_stu_monthly_export(req):
        q = req.query
        try:
            sid = int(q.get("section_id") or 0)
            if not sid:
                raise ValueError("section_id is required.")
            data, fname = att.export_student_monthly_xlsx(
                req.conn,
                section_id=sid,
                month=q.get("month") or "",
                session_id=int(q["session_id"]) if q.get("session_id") else None,
            )
            return FileResult(data, fname, XLSX)
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/attendance/students/corrections", roles=ATT_READERS, perm=("attendance", "view"))
    def erp_att_stu_corrections(req):
        q = req.query
        return {
            "items": att.list_attendance_corrections(
                req.conn,
                section_id=int(q["section_id"]) if q.get("section_id") else None,
                month=q.get("month"),
            )
        }

    @route("GET", "/api/erp/attendance/staff/daily", roles=ATT_READERS + ("teacher",), perm=("attendance", "view"))
    def erp_att_stf_daily_get(req):
        try:
            return att.get_staff_daily_attendance(req.conn, att_date=req.query.get("date") or "")
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/attendance/staff/daily", roles=STAFF, perm=("attendance", "create"))
    def erp_att_stf_daily_post(req):
        try:
            return att.save_staff_daily_attendance(req.conn, req.body, req.user, ip=req.ip)
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/attendance/staff/monthly", roles=ATT_READERS, perm=("attendance", "view"))
    def erp_att_stf_monthly(req):
        try:
            return att.get_staff_monthly_report(req.conn, month=req.query.get("month") or "")
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/attendance/staff/monthly/export", roles=ATT_READERS, perm=("attendance", "export"))
    def erp_att_stf_monthly_export(req):
        try:
            data, fname = att.export_staff_attendance_xlsx(req.conn, month=req.query.get("month") or "")
            return FileResult(data, fname, XLSX)
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/leaves", roles=ATT_ALL, perm=("attendance", "view"))
    def erp_leaves_list(req):
        q = req.query
        return {
            "items": att.list_leaves(
                req.conn,
                user=req.user,
                status=q.get("status"),
                staff_id=int(q["staff_id"]) if q.get("staff_id") else None,
                leave_type=q.get("leave_type"),
                session_id=int(q["session_id"]) if q.get("session_id") else None,
            )
        }

    @route("GET", "/api/erp/leaves/dashboard", roles=ATT_ALL, perm=("attendance", "view"))
    def erp_leaves_dashboard(req):
        return att.get_leave_dashboard_summary(req.conn, user=req.user)

    @route("GET", "/api/erp/leaves/types", roles=ATT_ALL + ("teacher",), perm=("attendance", "view"))
    def erp_leave_types_list(req):
        return {"items": att.list_leave_types(req.conn)}

    @route("POST", "/api/erp/leaves/types", roles=("super_admin", "principal"), perm=("attendance", "approve"))
    def erp_leave_types_save(req):
        try:
            return {"leave_type": att.save_leave_type(req.conn, req.body, req.user, ip=req.ip)}
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/leaves/balances", roles=ATT_ALL, perm=("attendance", "view"))
    def erp_leave_balances_list(req):
        q = req.query
        return att.list_leave_balances(
            req.conn,
            actor_user=req.user,
            staff_id=int(q["staff_id"]) if q.get("staff_id") else None,
            session_id=int(q["session_id"]) if q.get("session_id") else None,
        )

    @route("POST", "/api/erp/leaves/balances", roles=("super_admin", "principal"), perm=("attendance", "approve"))
    def erp_leave_balances_set(req):
        try:
            return {"balance": att.set_leave_balance(req.conn, req.body, req.user, ip=req.ip)}
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/leaves", roles=ATT_MARKERS, perm=("attendance", "create"))
    def erp_leaves_apply(req):
        try:
            return {"leave": att.apply_leave(req.conn, req.body, req.user, ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("PUT", "/api/erp/leaves/(\\d+)", roles=ATT_MARKERS, perm=("attendance", "create"))
    def erp_leaves_update(req, lid):
        try:
            return {"leave": att.update_or_submit_leave(req.conn, int(lid), req.body, req.user, ip=req.ip)}
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/leaves/(\\d+)/cancel", roles=ATT_MARKERS, perm=("attendance", "create"))
    def erp_leaves_cancel(req, lid):
        try:
            return {"leave": att.cancel_leave(req.conn, int(lid), req.user, ip=req.ip)}
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/leaves/(\\d+)/review", roles=EDITORS, perm=("attendance", "approve"))
    def erp_leaves_review(req, lid):
        try:
            return att.review_leave(req.conn, int(lid), req.body, req.user, ip=req.ip)
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/attendance/substitute-alerts", roles=ATT_READERS, perm=("attendance", "view"))
    def erp_att_sub_alerts(req):
        try:
            return att.get_substitute_alerts(req.conn, target_date=req.query.get("date"))
        except ValueError as exc:
            raise ApiError(400, str(exc))
