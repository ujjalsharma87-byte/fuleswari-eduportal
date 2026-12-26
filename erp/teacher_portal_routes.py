"""HTTP routes for Teacher Login Portal v2 (Phases 1-4)."""

from . import teacher_academics_exams as tae
from . import teacher_attendance_leave as tal
from . import teacher_identity as ti
from . import teacher_portal_core as tpc
from . import teacher_reports_comm as trc
from . import upload_security as us
from .gunotsav_comm_routes import _decode_b64_payload


def register_teacher_portal_v2_routes(route, ApiError, FileResult, dbm, ADMIN_ROLES, AUDIT_READERS, STAFF, EDITORS, EVERYONE):
    TP_ROLES = ("teacher",)
    LP_READERS = ("super_admin", "principal", "academic", "office", "teacher", "auditor")
    LP_TRANS = ("super_admin", "principal", "academic", "teacher")
    PDF = "application/pdf"
    XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    CSV = "text/csv; charset=utf-8"

    def _call(fn, *args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    # ---------------------------------------------------------------- Phase 1: Dashboard, Profile & Settings
    @route("GET", "/api/erp/portal/teacher/v2/dashboard", roles=TP_ROLES)
    def erp_tp2_dashboard(req):
        return _call(tpc.get_teacher_dashboard_v2, req.conn, req.user)

    @route("GET", "/api/erp/portal/teacher/v2/profile", roles=TP_ROLES)
    def erp_tp2_profile_get(req):
        return _call(tpc.get_teacher_profile_v2, req.conn, req.user)

    @route("PUT", "/api/erp/portal/teacher/v2/profile", roles=TP_ROLES)
    def erp_tp2_profile_put(req):
        return _call(tpc.update_teacher_permitted_profile, req.conn, req.body, req.user, ip=req.ip)

    @route("POST", "/api/erp/portal/teacher/v2/profile/photo", roles=TP_ROLES)
    def erp_tp2_photo_upload(req):
        b = req.body or {}
        b64 = str(b.get("content_base64") or "").strip()
        if not b64:
            raise ApiError(400, "Please upload a PNG or JPG photo.")
        try:
            raw = us.decode_base64_upload(b64)
        except ValueError as exc:
            raise ApiError(400, str(exc))
        return _call(tpc.upload_teacher_own_photo, req.conn, str(b.get("filename") or "photo.png"), raw, req.user, ip=req.ip)

    @route("GET", "/api/erp/portal/teacher/v2/profile/photo", roles=TP_ROLES)
    def erp_tp2_photo_get(req):
        meta, raw = _call(tpc.get_teacher_own_photo, req.conn, req.user)
        return FileResult(raw, us.sanitize_download_filename(meta["original_name"]), meta["mime_type"])

    @route("GET", "/api/erp/portal/teacher/v2/settings", roles=TP_ROLES)
    def erp_tp2_prefs_get(req):
        return {"settings": _call(tpc.get_teacher_preferences, req.conn, req.user)}

    @route("PUT", "/api/erp/portal/teacher/v2/settings", roles=TP_ROLES)
    def erp_tp2_prefs_put(req):
        return {"settings": _call(tpc.save_teacher_preferences, req.conn, req.body, req.user, ip=req.ip)}

    # ---------------------------------------------------------------- Phase 2: Personal Attendance, Leave & Student Attendance
    @route("GET", "/api/erp/portal/teacher/v2/my-attendance", roles=TP_ROLES)
    def erp_tp2_my_att(req):
        q = req.query
        yr = int(q["year"]) if q.get("year") else None
        return _call(tal.get_teacher_personal_attendance, req.conn, req.user, month=q.get("month"), year=yr)

    @route("GET", "/api/erp/portal/teacher/v2/my-attendance/export", roles=TP_ROLES)
    def erp_tp2_my_att_export(req):
        q = req.query
        fmt = str(q.get("fmt") or "pdf").strip().lower()
        if fmt == "xlsx":
            raw, fname = _call(tal.export_teacher_personal_attendance_xlsx, req.conn, req.user, month=q.get("month"))
            return FileResult(raw, us.sanitize_download_filename(fname), XLSX)
        raw, fname = _call(tal.export_teacher_personal_attendance_pdf, req.conn, req.user, month=q.get("month"))
        return FileResult(raw, us.sanitize_download_filename(fname), PDF)

    @route("GET", "/api/erp/portal/teacher/v2/leaves", roles=TP_ROLES)
    def erp_tp2_leaves_ws(req):
        return _call(tal.get_teacher_leave_workspace, req.conn, req.user)

    @route("POST", "/api/erp/portal/teacher/v2/leaves/attachment", roles=TP_ROLES)
    def erp_tp2_leave_doc_upload(req):
        b = req.body or {}
        if not b.get("content_base64"):
            raise ApiError(400, "Please choose a supporting document file.")
        try:
            fname, raw, mime = _decode_b64_payload(b)
        except ValueError as exc:
            raise ApiError(400, str(exc))
        return {"document": _call(tal.upload_leave_supporting_doc, req.conn, fname, raw, mime, req.user, ip=req.ip)}

    @route("GET", "/api/erp/portal/teacher/v2/leaves/attachment/(\\d+)", roles=TP_ROLES + ("super_admin", "principal", "academic"))
    def erp_tp2_leave_doc_dl(req, doc_id):
        meta, raw = _call(tal.download_leave_supporting_doc, req.conn, int(doc_id), req.user)
        return FileResult(raw, us.sanitize_download_filename(meta["original_name"]), meta["mime_type"])

    @route("POST", "/api/erp/portal/teacher/v2/student-attendance", roles=TP_ROLES + ("super_admin", "principal", "academic", "office"))
    def erp_tp2_stu_att_save(req):
        return _call(tal.save_teacher_student_attendance, req.conn, req.body, req.user, ip=req.ip)

    @route("GET", "/api/erp/portal/teacher/v2/student-monitoring", roles=TP_ROLES + ("super_admin", "principal", "academic", "office"))
    def erp_tp2_stu_mon(req):
        q = req.query
        sec_id = int(q["section_id"]) if q.get("section_id") else 0
        if not sec_id:
            raise ApiError(400, "section_id is required.")
        thr = float(q["threshold"]) if q.get("threshold") else 75.0
        return _call(tal.get_teacher_student_monitoring, req.conn, req.user, section_id=sec_id, month=q.get("month"), threshold_pct=thr)

    # ---------------------------------------------------------------- Phase 3: Lesson Plans, Activities, Progress & Exam Workspace
    @route("GET", "/api/erp/portal/teacher/v2/lesson-plans", roles=LP_READERS)
    def erp_tp2_lp_list(req):
        q = req.query
        return {
            "items": _call(
                tae.list_lesson_plans,
                req.conn,
                req.user,
                section_id=int(q["section_id"]) if q.get("section_id") else None,
                subject_id=int(q["subject_id"]) if q.get("subject_id") else None,
                status=q.get("status") or "",
            )
        }

    @route("POST", "/api/erp/portal/teacher/v2/lesson-plans", roles=TP_ROLES + ("super_admin", "principal", "academic"))
    def erp_tp2_lp_save(req):
        return {"lesson_plan": _call(tae.save_lesson_plan, req.conn, req.body, req.user, ip=req.ip)}

    @route("POST", "/api/erp/portal/teacher/v2/lesson-plans/(\\d+)/transition", roles=LP_TRANS)
    def erp_tp2_lp_trans(req, lp_id):
        return {"lesson_plan": _call(tae.transition_lesson_plan, req.conn, int(lp_id), req.body, req.user, ip=req.ip)}

    @route("GET", "/api/erp/portal/teacher/v2/lesson-plans/export", roles=LP_READERS)
    def erp_tp2_lp_export(req):
        fmt = str(req.query.get("fmt") or "pdf").strip().lower()
        raw, fname = _call(tae.export_lesson_plan_report, req.conn, req.user, fmt=fmt)
        return FileResult(raw, us.sanitize_download_filename(fname), XLSX if fmt == "xlsx" else PDF)

    @route("GET", "/api/erp/portal/teacher/v2/activities", roles=TP_ROLES)
    def erp_tp2_act_list(req):
        sid = int(req.query["section_id"]) if req.query.get("section_id") else None
        return {"items": _call(tae.list_classroom_activities, req.conn, req.user, section_id=sid)}

    @route("POST", "/api/erp/portal/teacher/v2/activities", roles=TP_ROLES)
    def erp_tp2_act_save(req):
        b = req.body or {}
        fp = None
        if b.get("content_base64"):
            try:
                fp = _decode_b64_payload(b)
            except ValueError as exc:
                raise ApiError(400, str(exc))
        return {"activity": _call(tae.save_classroom_activity, req.conn, b, req.user, file_payload=fp, ip=req.ip)}

    @route("GET", "/api/erp/portal/teacher/v2/activities/(\\d+)/download", roles=LP_READERS)
    def erp_tp2_act_dl(req, aid):
        meta, raw = _call(tae.download_classroom_activity_doc, req.conn, int(aid), req.user)
        return FileResult(raw, us.sanitize_download_filename(meta["original_name"]), meta["mime_type"])

    @route("GET", "/api/erp/portal/teacher/v2/syllabus", roles=TP_ROLES)
    def erp_tp2_syllabus(req):
        q = req.query
        return _call(
            tae.get_teacher_syllabus_progress,
            req.conn,
            req.user,
            section_id=int(q["section_id"]) if q.get("section_id") else None,
            subject_id=int(q["subject_id"]) if q.get("subject_id") else None,
        )

    @route("GET", "/api/erp/portal/teacher/v2/student-progress", roles=TP_ROLES)
    def erp_tp2_prog_get(req):
        q = req.query
        return _call(
            tae.get_student_progress_workspace,
            req.conn,
            req.user,
            section_id=int(q["section_id"]) if q.get("section_id") else None,
            subject_id=int(q["subject_id"]) if q.get("subject_id") else None,
        )

    @route("POST", "/api/erp/portal/teacher/v2/student-progress", roles=TP_ROLES)
    def erp_tp2_prog_save(req):
        return {"note": _call(tae.save_student_progress_note, req.conn, req.body, req.user, ip=req.ip)}

    @route("GET", "/api/erp/portal/teacher/v2/exams", roles=TP_ROLES)
    def erp_tp2_exams(req):
        eid = int(req.query["exam_id"]) if req.query.get("exam_id") else None
        return _call(tae.get_teacher_exam_workspace, req.conn, req.user, exam_id=eid)

    @route("POST", "/api/erp/portal/teacher/v2/exams/marks", roles=TP_ROLES)
    def erp_tp2_exams_marks(req):
        return _call(tae.save_teacher_subject_marks, req.conn, req.body, req.user, ip=req.ip)

    # ---------------------------------------------------------------- Phase 4: Timetable & Duties, 10 Reports & Notifications
    @route("GET", "/api/erp/portal/teacher/v2/timetable-duties", roles=TP_ROLES)
    def erp_tp2_tt_duties(req):
        return _call(trc.get_teacher_timetable_and_duties, req.conn, req.user)

    @route("GET", "/api/erp/portal/teacher/v2/timetable/pdf", roles=TP_ROLES)
    def erp_tp2_tt_pdf(req):
        raw, fname = _call(trc.export_teacher_timetable_pdf, req.conn, req.user)
        return FileResult(raw, us.sanitize_download_filename(fname), PDF)

    @route("GET", "/api/erp/portal/teacher/v2/reports/catalog", roles=TP_ROLES)
    def erp_tp2_rpt_catalog(req):
        ctx = _call(tpc._resolve_teacher_context, req.conn, req.user)
        return {"items": trc.get_teacher_report_catalog(ctx)}

    @route("GET", "/api/erp/portal/teacher/v2/reports/([A-Za-z0-9_-]+)", roles=TP_ROLES)
    def erp_tp2_rpt_get(req, code_str):
        q = req.query
        return _call(
            trc.generate_teacher_report,
            req.conn,
            req.user,
            code_str,
            session_id=int(q["session_id"]) if q.get("session_id") else None,
            section_id=int(q["section_id"]) if q.get("section_id") else None,
            subject_id=int(q["subject_id"]) if q.get("subject_id") else None,
            month=q.get("month"),
            date_from=q.get("date_from") or "",
            date_to=q.get("date_to") or "",
            q=q.get("q") or "",
            sort_by=int(q.get("sort_by") or 0),
            sort_dir=q.get("sort_dir") or "asc",
            page=int(q.get("page") or 1),
            page_size=int(q.get("page_size") or 100),
        )

    @route("GET", "/api/erp/portal/teacher/v2/reports/([A-Za-z0-9_-]+)/export", roles=TP_ROLES)
    def erp_tp2_rpt_export(req, code_str):
        q = req.query
        pack = _call(
            trc.generate_teacher_report,
            req.conn,
            req.user,
            code_str,
            session_id=int(q["session_id"]) if q.get("session_id") else None,
            section_id=int(q["section_id"]) if q.get("section_id") else None,
            subject_id=int(q["subject_id"]) if q.get("subject_id") else None,
            month=q.get("month"),
            date_from=q.get("date_from") or "",
            date_to=q.get("date_to") or "",
            q=q.get("q") or "",
            sort_by=int(q.get("sort_by") or 0),
            sort_dir=q.get("sort_dir") or "asc",
            page=1,
            page_size=500,
        )
        fmt = str(q.get("fmt") or "pdf").strip().lower()
        portrait = str(q.get("orientation") or "landscape").strip().lower() == "portrait"
        raw, fname = trc.export_teacher_report(req.conn, pack, fmt=fmt, portrait=portrait)
        ctype = CSV if fmt == "csv" else (XLSX if fmt == "xlsx" else PDF)
        return FileResult(raw, us.sanitize_download_filename(fname), ctype)

    @route("GET", "/api/erp/portal/teacher/v2/notifications", roles=TP_ROLES)
    def erp_tp2_notifs_get(req):
        q = req.query
        return _call(trc.get_teacher_notifications_and_notices, req.conn, req.user, notice_type=q.get("notice_type") or "", q=q.get("q") or "")

    @route("POST", "/api/erp/portal/teacher/v2/notifications/read", roles=TP_ROLES)
    def erp_tp2_notifs_read(req):
        b = req.body or {}
        return _call(trc.mark_teacher_notification_read, req.conn, req.user, b.get("notif_key") or "")

    # ---------------------------------------------------------------- Canonical Teacher Identity Audit & Safe Fix
    @route("GET", "/api/erp/teachers/identity-audit", roles=ADMIN_ROLES)
    def erp_teacher_identity_audit(req):
        return _call(ti.audit_teacher_identities, req.conn)

    @route("POST", "/api/erp/teachers/identity-fix", roles=ADMIN_ROLES)
    def erp_teacher_identity_fix(req):
        return _call(ti.apply_teacher_identity_correction, req.conn, req.body, req.user, ip=req.ip)
