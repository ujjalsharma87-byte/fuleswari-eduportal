"""HTTP routes for Phase 2 Master Data: Holidays, Permanent Students, Promotions, TC, Vault & Staff."""

import base64

from . import master_data as md
from . import staff as stf
from . import staff_reports as stfrep
from . import student_reports as srep
from . import students as stu
from . import upload_security as us


def register_master_routes(route, ApiError, FileResult, dbm, ADMIN_ROLES, AUDIT_READERS, STAFF, EDITORS, EVERYONE):
    MASTER_READERS = ("super_admin", "principal", "academic", "office", "auditor")
    MASTER_WRITERS = ("super_admin", "principal", "academic", "office")
    XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

    # ----------------------------------------------------------------------- School Holidays
    @route("GET", "/api/erp/holidays", roles=MASTER_READERS)
    def erp_list_holidays(req):
        sid = req.query.get("session_id")
        return md.list_holidays(req.conn, session_id=int(sid) if sid else None)

    @route("POST", "/api/erp/holidays", roles=EDITORS)
    def erp_create_holiday(req):
        try:
            return {"holiday": md.create_holiday(req.conn, req.body, req.user, ip=req.ip)}
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("DELETE", "/api/erp/holidays/(\\d+)", roles=EDITORS)
    def erp_delete_holiday(req, hid):
        try:
            return md.delete_holiday(req.conn, int(hid), req.user, ip=req.ip)
        except LookupError as exc:
            raise ApiError(404, str(exc))

    # ----------------------------------------------------------------------- Students (Module B)
    @route("GET", "/api/erp/students/dashboard", roles=MASTER_READERS, perm=("students", "view"))
    def erp_students_dashboard(req):
        sid = req.query.get("session_id")
        return stu.get_student_records_dashboard(req.conn, req.user, session_id=int(sid) if sid else None)

    @route("GET", "/api/erp/students", roles=MASTER_READERS, perm=("students", "view"))
    def erp_list_students(req):
        q = req.query
        return stu.list_students(
            req.conn,
            session_id=int(q["session_id"]) if q.get("session_id") else None,
            class_id=int(q["class_id"]) if q.get("class_id") else None,
            section_id=int(q["section_id"]) if q.get("section_id") else None,
            status=q.get("status"),
            q=q.get("q"),
            page=q.get("page") or 1,
            page_size=q.get("page_size") or 50,
            sort_by=q.get("sort_by"),
            sort_dir=q.get("sort_dir"),
            include_archived=q.get("include_archived") == "1",
            record_state=q.get("record_state"),
            gender=q.get("gender"),
            stream=q.get("stream"),
            actor_user=req.user,
        )

    @route("POST", "/api/erp/students/bulk-update", roles=MASTER_WRITERS, perm=("students", "edit"))
    def erp_bulk_update_students(req):
        try:
            return stu.bulk_update_students(req.conn, req.body, req.user, ip=req.ip)
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/students/(\\d+)/archive", roles=("super_admin", "principal"), perm=("students", "archive"))
    def erp_archive_student(req, sid):
        b = req.body or {}
        try:
            return {"profile": stu.archive_or_restore_student(req.conn, int(sid), "ARCHIVE", str(b.get("reason") or ""), req.user, ip=req.ip)}
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/students/(\\d+)/restore", roles=("super_admin", "principal"), perm=("students", "archive"))
    def erp_restore_student(req, sid):
        b = req.body or {}
        try:
            return {"profile": stu.archive_or_restore_student(req.conn, int(sid), "RESTORE", str(b.get("reason") or "Restored by Principal"), req.user, ip=req.ip)}
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/students", roles=MASTER_WRITERS, perm=("students", "create"))
    def erp_create_student(req):
        try:
            return stu.create_student_admission(req.conn, req.body, req.user, ip=req.ip)
        except stu.DuplicateStudentError as exc:
            raise ApiError(409, exc.message)
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/students/(\\d+)", roles=MASTER_READERS, perm=("students", "view"))
    def erp_get_student(req, sid):
        try:
            return stu.get_student_detail(req.conn, int(sid), actor_user=req.user)
        except LookupError as exc:
            raise ApiError(404, str(exc))

    @route("PUT", "/api/erp/students/(\\d+)", roles=MASTER_WRITERS, perm=("students", "edit"))
    def erp_update_student(req, sid):
        try:
            return stu.update_student_profile(req.conn, int(sid), req.body, req.user, ip=req.ip)
        except stu.DuplicateStudentError as exc:
            raise ApiError(409, exc.message)
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/students/promote/preview", roles=EDITORS, perm=("students", "edit"))
    def erp_promote_preview(req):
        try:
            return stu.preview_promotion(req.conn, req.body)
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/students/promote", roles=EDITORS, perm=("students", "edit"))
    def erp_promote_students(req):
        try:
            return stu.promote_students(req.conn, req.body, req.user, ip=req.ip)
        except stu.DuplicateStudentError as exc:
            raise ApiError(409, exc.message)
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/students/(\\d+)/transfer-section", roles=MASTER_WRITERS, perm=("students", "edit"))
    def erp_transfer_section(req, sid):
        try:
            return stu.transfer_student_section(req.conn, int(sid), req.body, req.user, ip=req.ip)
        except stu.DuplicateStudentError as exc:
            raise ApiError(409, exc.message)
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/sections/(\\d+)/capacity", roles=MASTER_WRITERS, perm=("students", "edit"))
    def erp_section_capacity_set(req, sec_id):
        try:
            return {"section": stu.set_section_capacity(req.conn, int(sec_id), (req.body or {}).get("student_capacity"), req.user, ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/students/attendance-dashboard", roles=MASTER_READERS, perm=("students", "view"))
    def erp_students_attendance_dash(req):
        q = req.query
        return stu.get_students_attendance_dashboard(
            req.conn,
            session_id=int(q["session_id"]) if q.get("session_id") else None,
            class_id=int(q["class_id"]) if q.get("class_id") else None,
            month=q.get("month"),
        )

    @route("GET", "/api/erp/students/(\\d+)/attendance-pdf", roles=MASTER_READERS, perm=("students", "export"))
    def erp_student_attendance_pdf(req, sid):
        try:
            raw, fname = stu.export_student_attendance_pdf(req.conn, int(sid), actor_user=req.user)
            return FileResult(raw, fname, "application/pdf")
        except LookupError as exc:
            raise ApiError(404, str(exc))

    # ----------------------------------------------------------------------- Activity 3: Certificate Approval Workflow
    @route("GET", "/api/erp/certificates", roles=MASTER_READERS, perm=("students", "view"))
    def erp_cert_requests_list(req):
        q = req.query
        return stu.list_certificate_requests(req.conn, cert_type=q.get("cert_type"), status=q.get("status"), search=q.get("search"))

    @route("POST", "/api/erp/students/(\\d+)/certificates/apply", roles=MASTER_WRITERS, perm=("students", "edit"))
    def erp_cert_request_apply(req, sid):
        try:
            return {"request": stu.apply_certificate_request(req.conn, int(sid), req.body, req.user, ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/certificates/(\\d+)/transition", roles=MASTER_WRITERS, perm=("students", "edit"))
    def erp_cert_request_transition(req, req_id):
        try:
            return {"request": stu.transition_certificate_request(req.conn, int(req_id), req.body, req.user, ip=req.ip)}
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/certificates/(\\d+)/print-data", roles=MASTER_READERS, perm=("students", "view"))
    def erp_cert_print_data(req, req_id):
        try:
            return stu.get_certificate_print_data(req.conn, int(req_id))
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/certificates/(\\d+)/pdf", roles=MASTER_READERS, perm=("students", "export"))
    def erp_cert_request_pdf(req, req_id):
        try:
            raw, fname = stu.export_certificate_request_pdf(req.conn, int(req_id))
            return FileResult(raw, fname, "application/pdf")
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/certificates/authority-asset", roles=("super_admin", "principal"), perm=("students", "edit"))
    def erp_cert_authority_asset_upload(req):
        b = req.body or {}
        b64 = str(b.get("content_base64") or "").strip()
        if not b64:
            raise ApiError(400, "Please choose a PNG or JPG image.")
        try:
            return {"asset": stu.upload_cert_authority_asset(req.conn, str(b.get("asset_kind") or "SEAL"), str(b.get("filename") or "asset.png"), b64, req.user, ip=req.ip)}
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/certificates/authority-asset/(\\d+)", roles=MASTER_READERS, perm=("students", "view"))
    def erp_cert_authority_asset_get(req, doc_id):
        try:
            data, fname, mime = stu.read_vault_document(req.conn, int(doc_id), expected_module="students", actor_user=req.user, ip=req.ip)
            return FileResult(data, fname, mime)
        except LookupError as exc:
            raise ApiError(404, str(exc))

    # ----------------------------------------------------------------------- Activity 5: 24-Report Student Center
    @route("GET", "/api/erp/students/reports/catalog", roles=MASTER_READERS, perm=("students", "view"))
    def erp_students_report_catalog(req):
        return {"catalog": srep.STUDENT_REPORT_CATALOG, "custom_columns": srep.CUSTOM_COLUMN_OPTIONS}

    @route("POST", "/api/erp/students/reports/generate", roles=MASTER_READERS, perm=("students", "view"))
    def erp_students_report_generate(req):
        try:
            return srep.generate_student_report(req.conn, req.body or {}, actor_user=req.user)
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/students/reports/export", roles=MASTER_READERS, perm=("students", "export"))
    def erp_students_report_export(req):
        q = req.query
        filters = {
            "report_type": q.get("report_type") or "master_register",
            "session_id": q.get("session_id"),
            "class_id": q.get("class_id"),
            "section_id": q.get("section_id"),
            "gender": q.get("gender"),
            "status": q.get("status"),
            "record_state": q.get("record_state"),
            "month": q.get("month"),
            "q": q.get("q"),
            "columns": [x for x in str(q.get("columns") or "").split(",") if x],
        }
        try:
            raw, fname, mime = srep.export_student_report_file(req.conn, filters, fmt=q.get("format") or "xlsx", actor_user=req.user)
            return FileResult(raw, fname, mime)
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/students/(\\d+)/tc", roles=EDITORS, perm=("students", "edit"))
    def erp_issue_tc(req, sid):
        try:
            return stu.issue_tc_or_withdraw(req.conn, int(sid), req.body, req.user, ip=req.ip)
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/students/template", roles=MASTER_READERS, perm=("students", "view"))
    def erp_student_template(req):
        md.ensure_master_schema(req.conn)
        return FileResult(stu.build_erp_student_template_xlsx(req.conn), "ERP_Student_Admission_Template.xlsx", XLSX)

    @route("POST", "/api/erp/students/import", roles=MASTER_WRITERS, perm=("students", "create"))
    def erp_student_import(req):
        b = req.body or {}
        filename = str(b.get("filename") or "students.xlsx").strip()
        b64 = str(b.get("content_base64") or "").strip()
        if not b64:
            raise ApiError(400, "Please upload an .xlsx or .csv file.")
        try:
            raw = us.decode_base64_upload(b64)
            filename, _, _ = us.validate_file_signature(filename, raw, allowed_exts={".xlsx", ".csv"})
            return stu.import_students_bulk(
                req.conn,
                raw,
                filename,
                session_id=b.get("session_id"),
                default_section_id=b.get("section_id"),
                commit=bool(b.get("commit")),
                duplicate_strategy=str(b.get("duplicate_strategy") or "skip"),
                actor_user=req.user,
                ip=req.ip,
            )
        except stu.DuplicateStudentError as exc:
            raise ApiError(409, exc.message)
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/students/export", roles=MASTER_READERS, perm=("students", "export"))
    def erp_student_export(req):
        q = req.query
        data = stu.export_students_xlsx(
            req.conn,
            session_id=int(q["session_id"]) if q.get("session_id") else None,
            section_id=int(q["section_id"]) if q.get("section_id") else None,
        )
        return FileResult(data, "Fuleswari_EduPortal_Students.xlsx", XLSX)

    @route("POST", "/api/erp/students/(\\d+)/documents", roles=MASTER_WRITERS, perm=("students", "create"))
    def erp_upload_student_doc(req, sid):
        b = req.body or {}
        try:
            return stu.upload_student_document(
                req.conn,
                int(sid),
                filename=str(b.get("filename") or ""),
                content_base64=str(b.get("content_base64") or ""),
                doc_type=str(b.get("doc_type") or "other"),
                actor_user=req.user,
                ip=req.ip,
            )
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/documents/(\\d+)/download", roles=MASTER_READERS, perm=("students", "view"))
    def erp_download_doc(req, doc_id):
        try:
            data, fname, mime = stu.read_vault_document(
                req.conn,
                int(doc_id),
                expected_module="students",
                actor_user=req.user,
                ip=req.ip,
            )
            return FileResult(data, fname, mime)
        except LookupError as exc:
            raise ApiError(404, str(exc))

    # ----------------------------------------------------------------------- Staff & Service Records (Module C)
    @route("GET", "/api/erp/staff/dashboard", roles=MASTER_READERS, perm=("staff", "view"))
    def erp_staff_dashboard(req):
        return stf.get_staff_dashboard(req.conn)

    @route("GET", "/api/erp/staff", roles=MASTER_READERS, perm=("staff", "view"))
    def erp_list_staff(req):
        q = req.query
        return stf.list_staff(
            req.conn,
            category=q.get("category"),
            service_status=q.get("service_status"),
            department=q.get("department"),
            employment_type=q.get("employment_type"),
            q=q.get("q"),
            include_archived=str(q.get("include_archived") or "").lower() in ("1", "true", "yes"),
            incomplete_only=str(q.get("incomplete_only") or "").lower() in ("1", "true", "yes"),
            sort_by=q.get("sort_by") or "default",
            sort_dir=q.get("sort_dir") or "asc",
            page=q.get("page") or 1,
            page_size=q.get("page_size") or 100,
        )

    @route("POST", "/api/erp/staff", roles=MASTER_WRITERS, perm=("staff", "create"))
    def erp_create_staff(req):
        try:
            return stf.create_staff_member(req.conn, req.body, req.user, ip=req.ip)
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/staff/me", roles=("super_admin", "principal", "academic", "office", "teacher"))
    def erp_staff_self_overview(req):
        try:
            return stf.get_my_staff_overview(req.conn, req.user)
        except LookupError as exc:
            raise ApiError(404, str(exc))

    @route("POST", "/api/erp/staff/me/correction-request", roles=("super_admin", "principal", "academic", "office", "teacher"))
    def erp_staff_self_correction(req):
        try:
            return {"request": stf.submit_personal_correction_request(req.conn, None, req.body, req.user, ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/staff/template", roles=MASTER_READERS, perm=("staff", "view"))
    def erp_staff_template(req):
        md.ensure_master_schema(req.conn)
        return FileResult(stf.build_staff_template_xlsx(req.conn), "ERP_Staff_Import_Template.xlsx", XLSX)

    @route("POST", "/api/erp/staff/import", roles=MASTER_WRITERS, perm=("staff", "create"))
    def erp_staff_import(req):
        b = req.body or {}
        filename = str(b.get("filename") or "staff.xlsx").strip()
        b64 = str(b.get("content_base64") or "").strip()
        if not b64:
            raise ApiError(400, "Please upload an .xlsx or .csv file.")
        try:
            raw = us.decode_base64_upload(b64)
            filename, _, _ = us.validate_file_signature(filename, raw, allowed_exts={".xlsx", ".csv"})
            return stf.import_staff_bulk(
                req.conn,
                raw,
                filename,
                commit=bool(b.get("commit")),
                duplicate_strategy=str(b.get("duplicate_strategy") or "skip"),
                actor_user=req.user,
                ip=req.ip,
            )
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/staff/(\\d+)", roles=MASTER_READERS, perm=("staff", "view"))
    def erp_get_staff(req, sid):
        try:
            return stf.get_staff_detail(req.conn, int(sid), actor_user=req.user)
        except LookupError as exc:
            raise ApiError(404, str(exc))

    @route("PUT", "/api/erp/staff/(\\d+)", roles=MASTER_WRITERS, perm=("staff", "edit"))
    def erp_update_staff(req, sid):
        try:
            return stf.update_staff_member(req.conn, int(sid), req.body, req.user, ip=req.ip)
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/staff/(\\d+)/archive", roles=("super_admin", "principal"), perm=("staff", "edit"))
    def erp_archive_staff(req, sid):
        try:
            return stf.archive_or_restore_staff(req.conn, int(sid), archive=True, reason=(req.body or {}).get("reason") or "", actor_user=req.user, ip=req.ip)
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/staff/(\\d+)/restore", roles=("super_admin", "principal"), perm=("staff", "edit"))
    def erp_restore_staff(req, sid):
        try:
            return stf.archive_or_restore_staff(req.conn, int(sid), archive=False, reason=(req.body or {}).get("reason") or "Restored", actor_user=req.user, ip=req.ip)
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))

    @route("POST", "/api/erp/staff/(\\d+)/photo", roles=MASTER_WRITERS, perm=("staff", "edit"))
    def erp_staff_photo_upload(req, sid):
        b = req.body or {}
        b64 = str(b.get("content_base64") or "").strip()
        if not b64:
            raise ApiError(400, "Please upload a PNG or JPG photo.")
        try:
            raw = us.decode_base64_upload(b64)
            return stf.upload_staff_photo(req.conn, int(sid), str(b.get("filename") or "photo.png"), raw, req.user, ip=req.ip)
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/staff/(\\d+)/service-event", roles=EDITORS, perm=("staff", "edit"))
    def erp_staff_service_event(req, sid):
        try:
            return stf.record_service_event(req.conn, int(sid), req.body, req.user, ip=req.ip)
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/staff/service-book", roles=MASTER_READERS, perm=("staff", "view"))
    def erp_staff_service_book_list(req):
        q = req.query
        return stf.list_service_book(
            req.conn,
            staff_id=int(q["staff_id"]) if q.get("staff_id") else None,
            verification_status=q.get("verification_status"),
            event_type=q.get("event_type"),
        )

    @route("POST", "/api/erp/staff/(\\d+)/service-book", roles=MASTER_WRITERS, perm=("staff", "edit"))
    def erp_staff_service_book_add(req, sid):
        try:
            return {"entry": stf.add_service_book_entry(req.conn, int(sid), req.body, req.user, ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("PUT", "/api/erp/staff/service-book/(\\d+)", roles=MASTER_WRITERS, perm=("staff", "edit"))
    def erp_staff_service_book_update(req, eid):
        try:
            return {"entry": stf.update_service_book_entry(req.conn, int(eid), req.body, req.user, ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/staff/service-book/(\\d+)/verify", roles=("super_admin", "principal"), perm=("staff", "edit"))
    def erp_staff_service_book_verify(req, eid):
        try:
            return {"entry": stf.verify_service_book_entry(req.conn, int(eid), req.body, req.user, ip=req.ip)}
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/staff/correction-requests", roles=MASTER_READERS + ("teacher",), perm=("staff", "view"))
    def erp_staff_corrections_list(req):
        q = req.query
        return stf.list_personal_correction_requests(
            req.conn,
            actor_user=req.user,
            status=q.get("status"),
            staff_id=int(q["staff_id"]) if q.get("staff_id") else None,
        )

    @route("POST", "/api/erp/staff/(\\d+)/correction-request", roles=MASTER_WRITERS + ("teacher",))
    def erp_staff_correction_submit(req, sid):
        try:
            return {"request": stf.submit_personal_correction_request(req.conn, int(sid), req.body, req.user, ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/staff/correction-requests/(\\d+)/review", roles=EDITORS + ("office",), perm=("staff", "edit"))
    def erp_staff_correction_review(req, rid):
        try:
            return {"request": stf.review_personal_correction_request(req.conn, int(rid), req.body, req.user, ip=req.ip)}
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/staff/assign-subject", roles=EDITORS, perm=("staff", "edit"))
    def erp_staff_assign_subject(req):
        try:
            return stf.assign_teacher_to_subject(req.conn, req.body, req.user, ip=req.ip)
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/staff/export", roles=MASTER_READERS, perm=("staff", "export"))
    def erp_staff_export(req):
        return FileResult(stf.export_staff_xlsx(req.conn), "Fuleswari_EduPortal_Staff_Directory.xlsx", XLSX)

    @route("GET", "/api/erp/students/tc-register", roles=MASTER_READERS, perm=("students", "view"))
    def erp_students_tc_register(req):
        return {"items": stu.list_tc_register(req.conn, search=req.query.get("search"))}

    @route("GET", "/api/erp/students/(\\d+)/certificate-pdf", roles=MASTER_READERS, perm=("students", "export"))
    def erp_students_cert_pdf(req, sid):
        try:
            raw, fname = stu.export_student_certificate_pdf(req.conn, int(sid), req.query.get("type") or "TC")
            return FileResult(raw, fname, "application/pdf")
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/staff/duty-categories", roles=MASTER_READERS, perm=("staff", "view"))
    def erp_staff_duty_categories(req):
        return {"items": stf.list_duty_categories(req.conn)}

    @route("POST", "/api/erp/staff/duty-categories", roles=("super_admin", "principal"), perm=("staff", "edit"))
    def erp_staff_duty_categories_save(req):
        try:
            return {"category": stf.save_duty_category(req.conn, req.body, req.user, ip=req.ip)}
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/staff/duties", roles=MASTER_READERS, perm=("staff", "view"))
    def erp_staff_duties_list(req):
        q = req.query
        return stf.list_staff_duties(
            req.conn,
            staff_id=int(q["staff_id"]) if q.get("staff_id") else None,
            category=q.get("category"),
            status=q.get("status"),
            from_date=q.get("from_date"),
            to_date=q.get("to_date"),
        )

    @route("POST", "/api/erp/staff/duties", roles=EDITORS + ("office",), perm=("staff", "edit"))
    def erp_staff_duties_assign(req):
        try:
            res = stf.assign_staff_duty(req.conn, req.body, req.user, ip=req.ip)
            return res if isinstance(res, dict) and "items" in res else {"duty": res}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("PUT", "/api/erp/staff/duties/(\\d+)", roles=EDITORS + ("office",), perm=("staff", "edit"))
    def erp_staff_duties_update(req, did):
        try:
            return {"duty": stf.update_staff_duty(req.conn, int(did), req.body, req.user, ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/staff/duties/order-print", roles=MASTER_READERS, perm=("staff", "view"))
    def erp_staff_duty_order_print(req):
        q = req.query
        try:
            return stf.get_duty_order_print_data(
                req.conn,
                duty_id=int(q["duty_id"]) if q.get("duty_id") else None,
                order_no=q.get("order_no"),
            )
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/staff/duties/order-pdf", roles=MASTER_READERS, perm=("staff", "export"))
    def erp_staff_duty_order_pdf(req):
        q = req.query
        try:
            raw, fname = stf.export_duty_order_pdf(
                req.conn,
                duty_id=int(q["duty_id"]) if q.get("duty_id") else None,
                order_no=q.get("order_no"),
            )
            return FileResult(raw, fname, "application/pdf")
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/staff/reports/catalog", roles=MASTER_READERS, perm=("staff", "view"))
    def erp_staff_report_catalog(req):
        return {"catalog": stfrep.STAFF_REPORT_CATALOG, "custom_columns": stfrep.STAFF_CUSTOM_COLUMNS}

    @route("POST", "/api/erp/staff/reports/generate", roles=MASTER_READERS, perm=("staff", "view"))
    def erp_staff_report_generate(req):
        try:
            return stfrep.generate_staff_report(req.conn, req.body or {}, actor_user=req.user)
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/staff/reports/export", roles=MASTER_READERS, perm=("staff", "export"))
    def erp_staff_report_export(req):
        q = req.query
        filters = {
            "report_type": q.get("report_type") or "master_register",
            "session_id": q.get("session_id"),
            "staff_category": q.get("staff_category"),
            "service_status": q.get("service_status"),
            "employment_type": q.get("employment_type"),
            "designation": q.get("designation"),
            "subject": q.get("subject"),
            "leave_type": q.get("leave_type"),
            "leave_status": q.get("leave_status"),
            "duty_category": q.get("duty_category"),
            "duty_date": q.get("duty_date"),
            "service_entry_type": q.get("service_entry_type"),
            "q": q.get("q"),
            "columns": [x for x in str(q.get("columns") or "").split(",") if x],
        }
        try:
            raw, fname, mime = stfrep.export_staff_report_file(req.conn, filters, fmt=q.get("format") or "xlsx", actor_user=req.user)
            return FileResult(raw, fname, mime)
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/staff/(\\d+)/documents", roles=MASTER_WRITERS, perm=("staff", "edit"))
    def erp_staff_doc_upload(req, sid):
        b = req.body or {}
        b64 = str(b.get("content_base64") or "").strip()
        if not b64:
            raise ApiError(400, "Please attach a document.")
        try:
            raw = us.decode_base64_upload(b64)
            return {"document": stf.upload_staff_document(req.conn, int(sid), str(b.get("filename") or "doc.pdf"), raw, str(b.get("mime_type") or ""), str(b.get("doc_type") or "SERVICE_DOC"), req.user, ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/staff/documents/(\\d+)/download", roles=MASTER_READERS, perm=("staff", "view"))
    def erp_staff_doc_download(req, doc_id):
        try:
            raw, fname, mime = stu.read_vault_document(req.conn, int(doc_id), expected_module="staff", actor_user=req.user, ip=req.ip)
            return FileResult(raw, fname, mime)
        except LookupError as exc:
            raise ApiError(404, str(exc))
