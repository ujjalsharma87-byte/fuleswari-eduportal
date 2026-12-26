"""HTTP routes for Phase 5 Academics & Examinations (Modules G & H)."""

import base64

from . import academics as acad
from . import upload_security as us


def register_academics_routes(route, ApiError, FileResult, dbm, ADMIN_ROLES, AUDIT_READERS, STAFF, EDITORS, EVERYONE):
    EX_READERS = ("super_admin", "principal", "academic", "office", "auditor")
    EX_WRITERS = ("super_admin", "principal", "academic", "office", "teacher")
    EX_ALL = EX_WRITERS + ("auditor",)
    XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    PDF = "application/pdf"

    @route("GET", "/api/erp/academics/meta", roles=EX_ALL, perm=("academics", "view"))
    def erp_acad_meta(req):
        return acad.get_academics_meta(req.conn, req.user)

    @route("GET", "/api/erp/academics/syllabus", roles=EX_ALL, perm=("academics", "view"))
    def erp_acad_syllabus_list(req):
        q = req.query
        return {
            "items": acad.list_syllabus(
                req.conn,
                session_id=int(q["session_id"]) if q.get("session_id") else None,
                section_id=int(q["section_id"]) if q.get("section_id") else None,
                subject_id=int(q["subject_id"]) if q.get("subject_id") else None,
                user=req.user,
            )
        }

    @route("POST", "/api/erp/academics/syllabus", roles=EX_WRITERS, perm=("academics", "create"))
    def erp_acad_syllabus_save(req):
        try:
            return {"unit": acad.save_syllabus_unit(req.conn, req.body, req.user, ip=req.ip)}
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/academics/progress", roles=EX_READERS, perm=("academics", "view"))
    def erp_acad_progress(req):
        sid = req.query.get("session_id")
        return acad.get_academic_progress_report(req.conn, session_id=int(sid) if sid else None)

    @route("GET", "/api/erp/academics/homework", roles=EX_ALL, perm=("academics", "view"))
    def erp_acad_homework_list(req):
        q = req.query
        return {
            "items": acad.list_homework(
                req.conn,
                session_id=int(q["session_id"]) if q.get("session_id") else None,
                section_id=int(q["section_id"]) if q.get("section_id") else None,
                subject_id=int(q["subject_id"]) if q.get("subject_id") else None,
                user=req.user,
            )
        }

    @route("POST", "/api/erp/academics/homework", roles=EX_WRITERS, perm=("academics", "create"))
    def erp_acad_homework_create(req):
        try:
            return {"homework": acad.create_homework(req.conn, req.body, req.user, ip=req.ip)}
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    # ----------------------------------------------------------------------- Exams
    @route("GET", "/api/erp/exams", roles=EX_ALL, perm=("exams", "view"))
    def erp_exams_list(req):
        sid = req.query.get("session_id")
        return {"items": acad.list_exams(req.conn, session_id=int(sid) if sid else None)}

    @route("POST", "/api/erp/exams", roles=EDITORS, perm=("exams", "create"))
    def erp_exams_create(req):
        try:
            return {"exam": acad.create_exam(req.conn, req.body, req.user, ip=req.ip)}
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/exams/(\\d+)/status", roles=EDITORS, perm=("exams", "publish"))
    def erp_exams_status(req, eid):
        try:
            return {"exam": acad.transition_exam_status(req.conn, int(eid), (req.body or {}).get("status"), req.user, ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/exams/(\\d+)/subjects", roles=EDITORS, perm=("exams", "create"))
    def erp_exams_config_subject(req, eid):
        try:
            return {"exam_subject": acad.configure_exam_subject(req.conn, int(eid), req.body, req.user, ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/exams/subjects/(\\d+)/marks", roles=EX_ALL, perm=("exams", "view"))
    def erp_exams_marks_get(req, es_id):
        try:
            return acad.get_marks_sheet(req.conn, exam_subject_id=int(es_id), user=req.user)
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))

    @route("POST", "/api/erp/exams/subjects/(\\d+)/marks", roles=EX_WRITERS, perm=("exams", "create"))
    def erp_exams_marks_save(req, es_id):
        b = dict(req.body or {})
        b["exam_subject_id"] = int(es_id)
        try:
            return acad.save_marks_batch(req.conn, b, req.user, ip=req.ip)
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/exams/subjects/(\\d+)/marks/bulk", roles=EX_WRITERS, perm=("exams", "create"))
    def erp_exams_marks_bulk(req, es_id):
        b = req.body or {}
        filename = str(b.get("filename") or "marks.csv").strip()
        b64 = str(b.get("content_base64") or "").strip()
        if not b64:
            raise ApiError(400, "Please upload an .xlsx or .csv file.")
        try:
            raw = us.decode_base64_upload(b64)
            filename, _, _ = us.validate_file_signature(filename, raw, allowed_exts={".xlsx", ".csv"})
            return acad.bulk_upload_marks(
                req.conn,
                raw,
                filename,
                exam_subject_id=int(es_id),
                commit=bool(b.get("commit")),
                correction_reason=str(b.get("correction_reason") or ""),
                actor_user=req.user,
                ip=req.ip,
            )
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/exams/(\\d+)/audit-history", roles=EX_READERS, perm=("exams", "view"))
    def erp_exams_audit_history(req, eid):
        return {"items": acad.list_marks_audit_history(req.conn, exam_id=int(eid))}

    @route("GET", "/api/erp/exams/(\\d+)/analysis", roles=EX_ALL, perm=("exams", "view"))
    def erp_exams_analysis(req, eid):
        try:
            sid = req.query.get("section_id")
            return acad.get_exam_analysis(req.conn, exam_id=int(eid), section_id=int(sid) if sid else None, user=req.user)
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))

    @route("GET", "/api/erp/exams/(\\d+)/report-card/(\\d+)", roles=EX_ALL, perm=("exams", "view"))
    def erp_exams_report_card(req, eid, enrol_id):
        try:
            return acad.get_student_report_card(req.conn, exam_id=int(eid), enrolment_id=int(enrol_id), user=req.user)
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))

    @route("GET", "/api/erp/exams/(\\d+)/report-card/(\\d+)/pdf", roles=EX_READERS, perm=("exams", "export"))
    def erp_exams_report_card_pdf(req, eid, enrol_id):
        try:
            data, fname = acad.export_report_card_pdf(req.conn, exam_id=int(eid), enrolment_id=int(enrol_id))
            return FileResult(data, fname, PDF)
        except LookupError as exc:
            raise ApiError(404, str(exc))

    @route("GET", "/api/erp/exams/(\\d+)/export-xlsx", roles=EX_READERS, perm=("exams", "export"))
    def erp_exams_export_xlsx(req, eid):
        try:
            sid = req.query.get("section_id")
            data, fname = acad.export_exam_marksheet_xlsx(req.conn, exam_id=int(eid), section_id=int(sid) if sid else None)
            return FileResult(data, fname, XLSX)
        except LookupError as exc:
            raise ApiError(404, str(exc))

    @route("GET", "/api/erp/exams/class9-bridge", roles=EX_READERS)
    def erp_exams_class9_bridge(req):
        return acad.get_class9_bridge_summary(req.conn)

    @route("GET", "/api/erp/exams/(\\d+)/logistics", roles=EX_READERS, perm=("exams", "view"))
    def erp_exams_logistics_get(req, eid):
        try:
            return acad.get_exam_logistics(req.conn, exam_id=int(eid))
        except LookupError as exc:
            raise ApiError(404, str(exc))

    @route("POST", "/api/erp/exams/subjects/(\\d+)/schedule", roles=EDITORS + ("office",), perm=("exams", "edit"))
    def erp_exams_subject_schedule(req, es_id):
        try:
            return {"exam_subject": acad.update_exam_routine_slot(req.conn, int(es_id), req.body, req.user, ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/exams/subjects/(\\d+)/verify", roles=EDITORS, perm=("exams", "approve"))
    def erp_exams_subject_verify(req, es_id):
        try:
            return {"exam_subject": acad.verify_exam_subject_marks(req.conn, int(es_id), req.user, ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/exams/(\\d+)/seating", roles=EDITORS + ("office",), perm=("exams", "edit"))
    def erp_exams_seating_gen(req, eid):
        try:
            return {"seating": acad.generate_exam_seating(req.conn, int(eid), req.body, req.user, ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/exams/(\\d+)/duties", roles=EDITORS + ("office",), perm=("exams", "edit"))
    def erp_exams_duty_assign(req, eid):
        try:
            return {"duty": acad.assign_exam_duty(req.conn, int(eid), req.body, req.user, ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))
