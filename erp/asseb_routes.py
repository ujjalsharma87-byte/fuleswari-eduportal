"""HTTP routes for Class XI & ASSEB Result Preparation inside Examination Module."""

from . import asseb_excel_pdf as aep
from . import asseb_results as ar
from . import upload_security as us


def register_asseb_routes(route, ApiError, FileResult, dbm, ADMIN_ROLES, AUDIT_READERS, STAFF, EDITORS, EVERYONE):
    AS_READERS = ("super_admin", "principal", "academic", "office", "teacher", "auditor")
    AS_WRITERS = ("super_admin", "principal", "academic", "office", "teacher")
    AS_CONFIG = ("super_admin", "principal", "academic")
    XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    PDF = "application/pdf"

    def _call(fn, *args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/asseb/overview", roles=AS_READERS, perm=("exams", "view"))
    def erp_asseb_overview(req):
        sid = int(req.query["session_id"]) if req.query.get("session_id") else None
        cc = req.query.get("class_code") or "XI-ARTS"
        return _call(ar.get_asseb_overview, req.conn, session_id=sid, class_code=cc)

    @route("POST", "/api/erp/asseb/classes/config", roles=AS_CONFIG, perm=("exams", "create"))
    def erp_asseb_class_config(req):
        return {"class_config": _call(ar.save_asseb_class_config, req.conn, req.body, req.user, ip=req.ip)}

    @route("POST", "/api/erp/asseb/students", roles=AS_WRITERS, perm=("exams", "create"))
    def erp_asseb_student_save(req):
        stid = int(req.body["id"]) if (req.body or {}).get("id") else None
        return {"student": _call(ar.save_asseb_student, req.conn, req.body, req.user, student_id=stid, ip=req.ip)}

    @route("GET", "/api/erp/asseb/students/template", roles=AS_READERS, perm=("exams", "view"))
    def erp_asseb_students_template(req):
        sid = int(req.query["session_id"]) if req.query.get("session_id") else None
        cc = req.query.get("class_code") or "XI-ARTS"
        data, fname = _call(aep.build_student_import_template_xlsx, req.conn, session_id=sid, class_code=cc)
        return FileResult(data, XLSX, us.sanitize_download_filename(fname))

    @route("POST", "/api/erp/asseb/students/import", roles=AS_WRITERS, perm=("exams", "create"))
    def erp_asseb_students_import(req):
        return _call(aep.parse_and_import_students, req.conn, req.body, req.user, ip=req.ip)

    @route("POST", "/api/erp/asseb/marks/batch", roles=AS_WRITERS, perm=("exams", "create"))
    def erp_asseb_marks_save(req):
        return _call(ar.save_asseb_marks_batch, req.conn, req.body, req.user, ip=req.ip)

    @route("GET", "/api/erp/asseb/marks/template", roles=AS_READERS, perm=("exams", "view"))
    def erp_asseb_marks_template(req):
        sid = int(req.query["session_id"]) if req.query.get("session_id") else None
        cc = req.query.get("class_code") or "XI-ARTS"
        ec = req.query.get("exam_code") or "annual"
        sec = req.query.get("section_code") or "A"
        data, fname = _call(aep.build_marks_template_xlsx, req.conn, session_id=sid, class_code=cc, exam_code=ec, section_code=sec)
        return FileResult(data, XLSX, us.sanitize_download_filename(fname))

    @route("POST", "/api/erp/asseb/marks/import", roles=AS_WRITERS, perm=("exams", "create"))
    def erp_asseb_marks_import(req):
        return _call(aep.parse_and_import_marks, req.conn, req.body, req.user, ip=req.ip)

    @route("GET", "/api/erp/asseb/marks/audit", roles=AS_READERS, perm=("exams", "view"))
    def erp_asseb_marks_audit(req):
        sid = int(req.query["session_id"]) if req.query.get("session_id") else None
        return {"items": _call(ar.list_asseb_marks_audit, req.conn, session_id=sid)}

    @route("POST", "/api/erp/asseb/cycle/workflow", roles=AS_WRITERS, perm=("exams", "edit"))
    def erp_asseb_cycle_workflow(req):
        return {"cycle": _call(ar.update_asseb_cycle_workflow, req.conn, req.body, req.user, ip=req.ip)}

    @route("POST", "/api/erp/asseb/sync-vidyaledger", roles=AS_CONFIG, perm=("exams", "create"))
    def erp_asseb_vl_sync(req):
        b = req.body or {}
        return _call(ar.sync_from_vidyaledger_db, req.conn, req.user, source_db_path=b.get("source_db_path") or "", ip=req.ip)

    @route("GET", "/api/erp/asseb/export/workbook", roles=AS_READERS, perm=("exams", "export"))
    def erp_asseb_export_xlsx(req):
        sid = int(req.query["session_id"]) if req.query.get("session_id") else None
        cc = req.query.get("class_code") or "XI-ARTS"
        data, fname = _call(aep.export_master_asseb_workbook, req.conn, session_id=sid, class_code=cc)
        return FileResult(data, XLSX, us.sanitize_download_filename(fname))

    @route("GET", "/api/erp/asseb/export/tabulation-pdf", roles=AS_READERS, perm=("exams", "export"))
    def erp_asseb_export_tr_pdf(req):
        sid = int(req.query["session_id"]) if req.query.get("session_id") else None
        cc = req.query.get("class_code") or "XI-ARTS"
        data, fname = _call(aep.export_tabulation_pdf, req.conn, session_id=sid, class_code=cc)
        return FileResult(data, PDF, us.sanitize_download_filename(fname))

    @route("GET", "/api/erp/asseb/marksheet/(\\d+)/pdf", roles=AS_READERS, perm=("exams", "export"))
    def erp_asseb_marksheet_pdf(req, student_id):
        data, fname = _call(aep.export_marksheet_pdf, req.conn, int(student_id))
        return FileResult(data, PDF, us.sanitize_download_filename(fname))
