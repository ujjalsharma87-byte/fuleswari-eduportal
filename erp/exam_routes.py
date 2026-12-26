"""HTTP routes for Complete Examination Management Module v2."""

from . import exam_logistics as logi
from . import exam_mgmt_core as core
from . import exam_reports as rep
from . import exam_results_analytics as era
from . import upload_security as us


def register_exam_v2_routes(route, ApiError, FileResult, dbm, ADMIN_ROLES, AUDIT_READERS, STAFF, EDITORS, EVERYONE):
    EX_ALL = tuple(STAFF) + ("teacher", "auditor")
    EX_COORD = ("super_admin", "principal", "academic", "office")
    EX_ADM = ("super_admin", "principal", "academic")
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

    # ----------------------------------------------------------------------- Dashboard, Catalogs, Rules & Rooms
    @route("GET", "/api/erp/exam-v2/dashboard", roles=EX_ALL, perm=("exams", "view"))
    def erp_exv2_dashboard(req):
        q = req.query
        return _call(
            core.get_exam_v2_dashboard,
            req.conn,
            session_id=int(q["session_id"]) if q.get("session_id") else None,
            class_id=int(q["class_id"]) if q.get("class_id") else None,
            section_id=int(q["section_id"]) if q.get("section_id") else None,
            exam_type=q.get("exam_type") or "",
        )

    @route("GET", "/api/erp/exam-v2/catalogs", roles=EX_ALL, perm=("exams", "view"))
    def erp_exv2_catalogs(req):
        eid = int(req.query["exam_id"]) if req.query.get("exam_id") else None
        teachers = [dict(r) for r in req.conn.execute("SELECT id, name, department FROM teachers ORDER BY name").fetchall()]
        classes = [dict(r) for r in req.conn.execute("SELECT id, name, wing FROM classes ORDER BY id").fetchall()]
        return {
            "exam_types": [{"code": c, "label": l} for c, l in core.EXAM_TYPES],
            "duty_types": [{"code": c, "label": l} for c, l in core.DUTY_TYPES],
            "seating_modes": [{"code": c, "label": l} for c, l in core.SEATING_MODES],
            "reports": rep.get_exam_report_catalog(),
            "rooms": core.list_exam_rooms(req.conn),
            "rules": core.get_exam_rules(req.conn, exam_id=eid),
            "teachers": teachers,
            "classes": classes,
        }

    @route("POST", "/api/erp/exam-v2/rules", roles=PRIN_ONLY, perm=("exams", "edit"))
    def erp_exv2_rules_save(req):
        return {"rules": _call(core.save_exam_rules, req.conn, req.body, req.user, ip=req.ip)}

    @route("POST", "/api/erp/exam-v2/rooms", roles=EX_COORD, perm=("exams", "edit"))
    def erp_exv2_rooms_save(req):
        return {"room": _call(core.save_exam_room, req.conn, req.body, req.user)}

    # ----------------------------------------------------------------------- Exam Setup & Routine Builder
    @route("POST", "/api/erp/exam-v2/exams", roles=EX_ADM, perm=("exams", "create"))
    def erp_exv2_exam_save(req):
        eid = int(req.body["id"]) if (req.body or {}).get("id") else None
        return {"exam": _call(core.save_exam_v2, req.conn, req.body, req.user, exam_id=eid, ip=req.ip)}

    @route("POST", "/api/erp/exam-v2/exams/(\\d+)/routine-slot", roles=EX_COORD, perm=("exams", "edit"))
    def erp_exv2_routine_slot_save(req, exam_id):
        return {"slot": _call(core.save_routine_slot_v2, req.conn, int(exam_id), req.body, req.user, ip=req.ip)}

    @route("DELETE", "/api/erp/exam-v2/routine-slots/(\\d+)", roles=EX_ADM, perm=("exams", "edit"))
    def erp_exv2_routine_slot_del(req, es_id):
        return _call(core.delete_routine_slot_v2, req.conn, int(es_id), req.user)

    @route("GET", "/api/erp/exam-v2/exams/(\\d+)/routine/validate", roles=EX_ALL, perm=("exams", "view"))
    def erp_exv2_routine_validate(req, exam_id):
        return _call(core.validate_exam_routine, req.conn, int(exam_id))

    @route("POST", "/api/erp/exam-v2/exams/(\\d+)/routine/publish", roles=EX_ADM, perm=("exams", "publish"))
    def erp_exv2_routine_publish(req, exam_id):
        return _call(core.publish_exam_routine, req.conn, int(exam_id), req.body, req.user, ip=req.ip)

    @route("GET", "/api/erp/exam-v2/exams/(\\d+)/routine/versions", roles=EX_ALL, perm=("exams", "view"))
    def erp_exv2_routine_versions(req, exam_id):
        return {"items": _call(core.list_routine_versions, req.conn, int(exam_id))}

    # ----------------------------------------------------------------------- Seat Plan & 8-Type Duties
    @route("GET", "/api/erp/exam-v2/exams/(\\d+)/seat-plan", roles=EX_ALL, perm=("exams", "view"))
    def erp_exv2_seat_list(req, exam_id):
        return {
            "seating": _call(logi.list_seat_plan_v2, req.conn, int(exam_id), room_no=req.query.get("room_no") or ""),
            "validation": _call(logi.validate_seat_plan, req.conn, int(exam_id)),
        }

    @route("POST", "/api/erp/exam-v2/exams/(\\d+)/seat-plan/generate", roles=EX_COORD, perm=("exams", "edit"))
    def erp_exv2_seat_generate(req, exam_id):
        return _call(logi.generate_seat_plan_v2, req.conn, int(exam_id), req.body, req.user, ip=req.ip)

    @route("POST", "/api/erp/exam-v2/seat-plan/(\\d+)", roles=EX_COORD, perm=("exams", "edit"))
    def erp_exv2_seat_edit(req, seat_id):
        return {"seat": _call(logi.update_single_seat, req.conn, int(seat_id), req.body, req.user, ip=req.ip)}

    @route("GET", "/api/erp/exam-v2/exams/(\\d+)/duties", roles=EX_ALL, perm=("exams", "view"))
    def erp_exv2_duties_list(req, exam_id):
        return {"items": _call(logi.list_duties_v2, req.conn, int(exam_id))}

    @route("POST", "/api/erp/exam-v2/exams/(\\d+)/duties", roles=EX_COORD, perm=("exams", "edit"))
    def erp_exv2_duty_assign(req, exam_id):
        return {"duty": _call(logi.assign_duty_v2, req.conn, int(exam_id), req.body, req.user, ip=req.ip)}

    @route("POST", "/api/erp/exam-v2/exams/(\\d+)/duties/auto-allocate", roles=EX_COORD, perm=("exams", "edit"))
    def erp_exv2_duty_auto(req, exam_id):
        return _call(logi.auto_allocate_duties_v2, req.conn, int(exam_id), req.body, req.user, ip=req.ip)

    @route("POST", "/api/erp/exam-v2/duties/(\\d+)/status", roles=EX_COORD, perm=("exams", "edit"))
    def erp_exv2_duty_status(req, duty_id):
        b = req.body or {}
        return {"duty": _call(logi.update_duty_status, req.conn, int(duty_id), b.get("duty_status") or "COMPLETED", req.user)}

    @route("DELETE", "/api/erp/exam-v2/duties/(\\d+)", roles=EX_COORD, perm=("exams", "edit"))
    def erp_exv2_duty_del(req, duty_id):
        return _call(logi.delete_duty_v2, req.conn, int(duty_id), req.user)

    # ----------------------------------------------------------------------- Marks Workflow, Grace, Tabulation & Results
    @route("POST", "/api/erp/exam-v2/subjects/(\\d+)/transition", roles=EX_COORD + ("teacher",), perm=("exams", "edit"))
    def erp_exv2_marks_transition(req, es_id):
        b = req.body or {}
        return {"exam_subject": _call(era.transition_subject_marks_v2, req.conn, int(es_id), b.get("action") or "", b.get("remarks") or "", req.user, ip=req.ip)}

    @route("POST", "/api/erp/exam-v2/marks/(\\d+)/grace", roles=PRIN_ONLY, perm=("exams", "approve"))
    def erp_exv2_marks_grace(req, mark_id):
        b = req.body or {}
        return {"mark": _call(era.apply_grace_marks, req.conn, int(mark_id), float(b.get("grace_marks") or 0), b.get("reason") or "", req.user, ip=req.ip)}

    @route("GET", "/api/erp/exam-v2/exams/(\\d+)/tabulation", roles=EX_ALL, perm=("exams", "view"))
    def erp_exv2_tabulation(req, exam_id):
        q = req.query
        return _call(
            era.compute_tabulation_v2, req.conn, int(exam_id),
            section_id=int(q["section_id"]) if q.get("section_id") else None,
            subject_id=int(q["subject_id"]) if q.get("subject_id") else None,
        )

    @route("GET", "/api/erp/exam-v2/exams/(\\d+)/results/validate", roles=EX_ALL, perm=("exams", "view"))
    def erp_exv2_results_validate(req, exam_id):
        sid = int(req.query["section_id"]) if req.query.get("section_id") else None
        return _call(era.validate_exam_results, req.conn, int(exam_id), section_id=sid)

    @route("POST", "/api/erp/exam-v2/exams/(\\d+)/results/transition", roles=EX_COORD, perm=("exams", "publish"))
    def erp_exv2_results_transition(req, exam_id):
        b = req.body or {}
        return {"exam": _call(era.transition_exam_result_status, req.conn, int(exam_id), b.get("action") or "", b.get("remarks") or "", req.user, ip=req.ip)}

    @route("GET", "/api/erp/exam-v2/exams/(\\d+)/analytics", roles=EX_ALL, perm=("exams", "view"))
    def erp_exv2_analytics(req, exam_id):
        q = req.query
        return _call(
            era.get_exam_analytics_v2, req.conn, int(exam_id),
            section_id=int(q["section_id"]) if q.get("section_id") else None,
            subject_id=int(q["subject_id"]) if q.get("subject_id") else None,
            gender=q.get("gender") or "",
        )

    # ----------------------------------------------------------------------- Bulk Report Cards & All 28 Reports
    @route("GET", "/api/erp/exam-v2/exams/(\\d+)/report-cards", roles=EX_ALL, perm=("exams", "view"))
    def erp_exv2_rc_list(req, exam_id):
        sid = int(req.query["section_id"]) if req.query.get("section_id") else None
        return {"items": _call(era.list_report_cards, req.conn, int(exam_id), section_id=sid)}

    @route("POST", "/api/erp/exam-v2/exams/(\\d+)/report-cards/generate", roles=EX_COORD, perm=("exams", "create"))
    def erp_exv2_rc_generate(req, exam_id):
        return _call(era.generate_report_cards_batch, req.conn, int(exam_id), req.body, req.user, ip=req.ip)

    @route("GET", "/api/erp/exam-v2/exams/(\\d+)/report-cards/bulk-pdf", roles=EX_ALL, perm=("exams", "export"))
    def erp_exv2_rc_bulk_pdf(req, exam_id):
        sid = int(req.query["section_id"]) if req.query.get("section_id") else None
        data, fname = _call(rep.export_bulk_report_cards_pdf, req.conn, int(exam_id), section_id=sid)
        return FileResult(data, PDF, us.sanitize_download_filename(fname))

    @route("GET", "/api/erp/exam-v2/reports/([A-Za-z0-9_-]+)", roles=EX_ALL, perm=("exams", "view"))
    def erp_exv2_report_get(req, code_str):
        q = req.query
        eid = int(q["exam_id"]) if q.get("exam_id") else 0
        if not eid:
            raise ApiError(400, "exam_id is required.")
        return _call(
            rep.generate_exam_report, req.conn, code_str,
            exam_id=eid,
            section_id=int(q["section_id"]) if q.get("section_id") else None,
            subject_id=int(q["subject_id"]) if q.get("subject_id") else None,
            room_no=q.get("room_no") or "",
        )

    @route("GET", "/api/erp/exam-v2/reports/([A-Za-z0-9_-]+)/export", roles=EX_ALL, perm=("exams", "export"))
    def erp_exv2_report_export(req, code_str):
        q = req.query
        eid = int(q["exam_id"]) if q.get("exam_id") else 0
        if not eid:
            raise ApiError(400, "exam_id is required.")
        pack = _call(
            rep.generate_exam_report, req.conn, code_str,
            exam_id=eid,
            section_id=int(q["section_id"]) if q.get("section_id") else None,
            subject_id=int(q["subject_id"]) if q.get("subject_id") else None,
            room_no=q.get("room_no") or "",
        )
        fmt = str(q.get("fmt") or "pdf").strip().lower()
        portrait = str(q.get("orientation") or "landscape").strip().lower() == "portrait"
        if fmt == "csv":
            data, fname = rep.export_exam_report_csv(pack)
            return FileResult(data, CSV, us.sanitize_download_filename(fname))
        if fmt == "xlsx":
            data, fname = rep.export_exam_report_xlsx(pack)
            return FileResult(data, XLSX, us.sanitize_download_filename(fname))
        data, fname = rep.export_exam_report_pdf(req.conn, pack, portrait=portrait)
        return FileResult(data, PDF, us.sanitize_download_filename(fname))
