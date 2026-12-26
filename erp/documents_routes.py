"""HTTP routes for Documents & Reports Module (Letters, Notices, Templates, Gunotsav/UDISE+/MIS Reports, SMDC & Versioned Archive)."""

from . import documents_core as dc
from . import documents_reports as dr
from . import documents_smdc_archive as dsa
from . import gunotsav_comm as gc
from . import upload_security as us


def register_documents_routes(route, ApiError, FileResult, dbm, ADMIN_ROLES, AUDIT_READERS, STAFF, EDITORS, EVERYONE):
    DOC_READERS = ("super_admin", "principal", "academic", "office", "auditor")
    DOC_WRITERS = ("super_admin", "principal", "academic", "office")
    PRIN_ONLY = ("super_admin", "principal")
    XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    PDF = "application/pdf"
    DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

    # ----------------------------------------------------------------------- Dashboard, Config & Templates
    @route("GET", "/api/erp/documents/dashboard", roles=DOC_READERS + ("teacher",))
    def erp_docs_dashboard(req):
        return dc.get_documents_dashboard(req.conn, req.user)

    @route("GET", "/api/erp/documents/catalogs", roles=DOC_READERS + ("teacher",))
    def erp_docs_catalogs(req):
        return {
            "letter_categories": [{"code": c, "label": lbl} for c, lbl in dc.LETTER_CATEGORIES],
            "notice_categories": [{"code": c, "label": lbl, "ann_cat": ac} for c, lbl, ac in dc.NOTICE_CATEGORIES],
            "smdc_categories": dc.SMDC_CATEGORIES,
            "archive_categories": dc.ARCHIVE_CATEGORIES,
            "reports": dr.get_report_catalogs(),
            "letterhead": dc.get_letterhead_config(req.conn),
        }

    @route("POST", "/api/erp/documents/letterhead", roles=PRIN_ONLY)
    def erp_docs_letterhead_save(req):
        try:
            return {"letterhead": dc.save_letterhead_config(req.conn, req.body, req.user, ip=req.ip)}
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/documents/templates", roles=DOC_READERS + ("teacher",))
    def erp_docs_templates_list(req):
        return {"items": dc.list_document_templates(req.conn, doc_kind=req.query.get("doc_kind"))}

    @route("POST", "/api/erp/documents/templates", roles=DOC_WRITERS, perm=("communication", "create"))
    def erp_docs_templates_save(req):
        try:
            return {"template": dc.save_document_template(req.conn, req.body, req.user, ip=req.ip)}
        except ValueError as exc:
            raise ApiError(400, str(exc))

    # ----------------------------------------------------------------------- Activity 1A: Official Letters
    @route("GET", "/api/erp/documents/letters", roles=DOC_READERS, perm=("office", "view"))
    def erp_docs_letters_list(req):
        q = req.query
        return {
            "items": dc.list_official_letters(
                req.conn,
                session_id=int(q["session_id"]) if q.get("session_id") else None,
                letter_category=q.get("letter_category"),
                record_type=q.get("record_type"),
                workflow_stage=q.get("workflow_stage"),
                financial_year=q.get("financial_year"),
                department=q.get("department"),
                q=q.get("q"),
                include_archived=str(q.get("include_archived") or "").lower() in ("1", "true", "yes"),
            )
        }

    @route("POST", "/api/erp/documents/letters", roles=DOC_WRITERS, perm=("office", "create"))
    def erp_docs_letters_create(req):
        try:
            return {"letter": dc.save_official_letter(req.conn, req.body, req.user, ip=req.ip)}
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("PUT", "/api/erp/documents/letters/(\\d+)", roles=DOC_WRITERS, perm=("office", "edit"))
    def erp_docs_letters_update(req, lid):
        try:
            return {"letter": dc.save_official_letter(req.conn, req.body, req.user, letter_id=int(lid), ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/documents/letters/(\\d+)/preview", roles=DOC_READERS, perm=("office", "view"))
    def erp_docs_letters_preview(req, lid):
        try:
            return dc.get_official_letter_preview(req.conn, int(lid))
        except LookupError as exc:
            raise ApiError(404, str(exc))

    @route("POST", "/api/erp/documents/letters/(\\d+)/action", roles=DOC_WRITERS, perm=("office", "edit"))
    def erp_docs_letters_action(req, lid):
        b = req.body or {}
        try:
            return {"letter": dc.transition_letter_action(req.conn, int(lid), str(b.get("action") or ""), str(b.get("remarks") or ""), req.user, ip=req.ip)}
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/documents/letters/(\\d+)/pdf", roles=DOC_READERS, perm=("office", "export"))
    def erp_docs_letters_pdf(req, lid):
        try:
            raw, fname = dc.export_official_letter_pdf(req.conn, int(lid))
            return FileResult(raw, fname, PDF)
        except LookupError as exc:
            raise ApiError(404, str(exc))

    @route("GET", "/api/erp/documents/letters/(\\d+)/docx", roles=DOC_READERS, perm=("office", "export"))
    def erp_docs_letters_docx(req, lid):
        try:
            raw, fname = dc.export_official_letter_docx(req.conn, int(lid))
            return FileResult(raw, fname, DOCX)
        except LookupError as exc:
            raise ApiError(404, str(exc))

    # ----------------------------------------------------------------------- Activity 1B: Official Notices
    @route("GET", "/api/erp/documents/notices", roles=EVERYONE)
    def erp_docs_notices_list(req):
        q = req.query
        return {"items": dc.list_official_notices(req.conn, req.user, notice_type=q.get("notice_type"), publish_status=q.get("publish_status"), q=q.get("q"))}

    @route("POST", "/api/erp/documents/notices", roles=DOC_WRITERS, perm=("communication", "create"))
    def erp_docs_notices_create(req):
        try:
            return {"notice": dc.save_official_notice(req.conn, req.body, req.user, ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("PUT", "/api/erp/documents/notices/(\\d+)", roles=DOC_WRITERS, perm=("communication", "edit"))
    def erp_docs_notices_update(req, nid):
        try:
            return {"notice": dc.save_official_notice(req.conn, req.body, req.user, notice_id=int(nid), ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/documents/notices/(\\d+)/action", roles=DOC_WRITERS, perm=("communication", "edit"))
    def erp_docs_notices_action(req, nid):
        b = req.body or {}
        try:
            return {"notice": dc.transition_notice_action(req.conn, int(nid), str(b.get("action") or ""), req.user, ip=req.ip)}
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/documents/notices/(\\d+)/pdf", roles=EVERYONE)
    def erp_docs_notices_pdf(req, nid):
        try:
            raw, fname = dc.export_official_notice_pdf(req.conn, int(nid), req.user)
            return FileResult(raw, fname, PDF)
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))

    @route("GET", "/api/erp/documents/notices/(\\d+)/docx", roles=EVERYONE)
    def erp_docs_notices_docx(req, nid):
        try:
            raw, fname = dc.export_official_notice_docx(req.conn, int(nid), req.user)
            return FileResult(raw, fname, DOCX)
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))

    # ----------------------------------------------------------------------- Activity 2 & 5: Gunotsav (15), UDISE+ (15), MIS (32) Reports & Submissions
    @route("POST", "/api/erp/documents/reports/generate", roles=DOC_READERS + ("teacher",))
    def erp_docs_reports_generate(req):
        try:
            return dr.generate_unified_report(req.conn, req.body or {}, user=req.user)
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/documents/reports/export", roles=DOC_READERS + ("teacher",))
    def erp_docs_reports_export(req):
        q = req.query
        filters = {
            "report_type": q.get("report_type") or "udise_consolidated_session",
            "session_id": int(q["session_id"]) if q.get("session_id") else None,
            "financial_year": q.get("financial_year"),
            "from_date": q.get("from_date"),
            "to_date": q.get("to_date"),
            "class_id": q.get("class_id"),
        }
        try:
            raw, fname, mime = dr.export_unified_report_file(req.conn, filters, fmt=q.get("format") or "xlsx", orientation=q.get("orientation") or "portrait", user=req.user)
            return FileResult(raw, fname, mime)
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/documents/reports/submissions", roles=DOC_READERS)
    def erp_docs_report_subs_list(req):
        return {"items": dr.list_official_report_submissions(req.conn, report_suite=req.query.get("report_suite"))}

    @route("POST", "/api/erp/documents/reports/submissions", roles=DOC_WRITERS)
    def erp_docs_report_subs_save(req):
        try:
            return {"submission": dr.save_official_report_submission(req.conn, req.body, req.user, ip=req.ip)}
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/documents/reports/submissions/(\\d+)/transition", roles=DOC_WRITERS)
    def erp_docs_report_subs_trans(req, sid):
        b = req.body or {}
        try:
            return {"submission": dr.transition_official_report_submission(req.conn, int(sid), str(b.get("action") or ""), str(b.get("remarks") or ""), req.user, ip=req.ip)}
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    # ----------------------------------------------------------------------- Activity 3: SMDC & Council Documents + Resolutions
    @route("GET", "/api/erp/documents/smdc/meetings", roles=DOC_READERS, perm=("office", "view"))
    def erp_docs_smdc_list(req):
        q = req.query
        return {"items": dsa.list_smdc_meetings(req.conn, doc_category=q.get("doc_category"), status=q.get("status"), q=q.get("q"))}

    @route("POST", "/api/erp/documents/smdc/meetings", roles=DOC_WRITERS, perm=("office", "create"))
    def erp_docs_smdc_create(req):
        try:
            return dsa.save_smdc_meeting(req.conn, req.body, req.user, ip=req.ip)
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/documents/smdc/meetings/(\\d+)", roles=DOC_READERS, perm=("office", "view"))
    def erp_docs_smdc_detail(req, mid):
        try:
            return dsa.get_smdc_meeting_detail(req.conn, int(mid))
        except LookupError as exc:
            raise ApiError(404, str(exc))

    @route("PUT", "/api/erp/documents/smdc/meetings/(\\d+)", roles=DOC_WRITERS, perm=("office", "edit"))
    def erp_docs_smdc_update(req, mid):
        try:
            return dsa.save_smdc_meeting(req.conn, req.body, req.user, meeting_id=int(mid), ip=req.ip)
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/documents/smdc/meetings/(\\d+)/attendance", roles=DOC_WRITERS, perm=("office", "edit"))
    def erp_docs_smdc_att(req, mid):
        try:
            return {"attendance": dsa.add_smdc_attendance(req.conn, int(mid), req.body, req.user, ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/documents/smdc/resolutions", roles=DOC_READERS, perm=("office", "view"))
    def erp_docs_smdc_res_list(req):
        q = req.query
        return {"items": dsa.list_smdc_resolutions(req.conn, status=q.get("status"), meeting_id=int(q["meeting_id"]) if q.get("meeting_id") else None)}

    @route("POST", "/api/erp/documents/smdc/meetings/(\\d+)/resolutions", roles=DOC_WRITERS, perm=("office", "edit"))
    def erp_docs_smdc_res_add(req, mid):
        try:
            return {"resolution": dsa.save_smdc_resolution(req.conn, int(mid), req.body, req.user, ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("PUT", "/api/erp/documents/smdc/resolutions/(\\d+)", roles=DOC_WRITERS, perm=("office", "edit"))
    def erp_docs_smdc_res_update(req, rid):
        mid = int((req.body or {}).get("meeting_id") or 0)
        if not mid:
            r = req.conn.execute("SELECT meeting_id FROM erp_smdc_resolutions WHERE id=?", (int(rid),)).fetchone()
            mid = r["meeting_id"] if r else 0
        try:
            return {"resolution": dsa.save_smdc_resolution(req.conn, mid, req.body, req.user, res_id=int(rid), ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/documents/smdc/meetings/(\\d+)/transition", roles=DOC_WRITERS, perm=("office", "edit"))
    def erp_docs_smdc_trans(req, mid):
        b = req.body or {}
        try:
            return dsa.transition_smdc_meeting(req.conn, int(mid), str(b.get("action") or ""), str(b.get("remarks") or ""), req.user, ip=req.ip)
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/documents/smdc/meetings/(\\d+)/pdf", roles=DOC_READERS, perm=("office", "export"))
    def erp_docs_smdc_pdf(req, mid):
        try:
            raw, fname = dsa.export_smdc_meeting_pdf(req.conn, int(mid))
            return FileResult(raw, fname, PDF)
        except LookupError as exc:
            raise ApiError(404, str(exc))

    @route("GET", "/api/erp/documents/smdc/resolutions/export", roles=DOC_READERS, perm=("office", "export"))
    def erp_docs_smdc_res_export(req):
        raw, fname, mime = dsa.export_smdc_resolutions_file(req.conn, fmt=req.query.get("format") or "pdf")
        return FileResult(raw, fname, mime)

    # ----------------------------------------------------------------------- Activity 4: Versioned Digital Archive
    @route("GET", "/api/erp/documents/archive", roles=EVERYONE)
    def erp_docs_archive_list(req):
        q = req.query
        return {
            "items": dsa.list_digital_archive(req.conn, req.user, category=q.get("category"), financial_year=q.get("financial_year"), status=q.get("status"), q=q.get("q")),
            "vault_files": gc.list_unified_archive(req.conn, req.user, search=q.get("q")) if req.user.get("role") in DOC_READERS else [],
        }

    @route("POST", "/api/erp/documents/archive", roles=DOC_WRITERS, perm=("communication", "create"))
    def erp_docs_archive_upload(req):
        b = req.body or {}
        b64 = str(b.get("content_base64") or "").strip()
        if not b64:
            raise ApiError(400, "Please attach a document file.")
        try:
            raw = us.decode_base64_upload(b64, max_bytes=gc.MAX_VAULT_BYTES)
            return dsa.create_digital_archive_item(req.conn, b, str(b.get("filename") or "document.pdf"), raw, req.user, ip=req.ip)
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/documents/archive/(\\d+)", roles=EVERYONE)
    def erp_docs_archive_detail(req, aid):
        try:
            return dsa.get_digital_archive_detail(req.conn, int(aid), req.user)
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))

    @route("POST", "/api/erp/documents/archive/(\\d+)/version", roles=DOC_WRITERS, perm=("communication", "edit"))
    def erp_docs_archive_version(req, aid):
        b = req.body or {}
        b64 = str(b.get("content_base64") or "").strip()
        if not b64:
            raise ApiError(400, "Please attach the revised document file.")
        try:
            raw = us.decode_base64_upload(b64, max_bytes=gc.MAX_VAULT_BYTES)
            return dsa.check_in_archive_version(req.conn, int(aid), str(b.get("filename") or "revision.pdf"), raw, str(b.get("revision_remarks") or ""), req.user, ip=req.ip)
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/documents/archive/(\\d+)/status", roles=PRIN_ONLY)
    def erp_docs_archive_status(req, aid):
        b = req.body or {}
        try:
            return dsa.transition_archive_status(req.conn, int(aid), str(b.get("status") or ""), str(b.get("remarks") or ""), req.user, ip=req.ip)
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/documents/archive/(\\d+)/download", roles=EVERYONE)
    def erp_docs_archive_download(req, aid):
        ver = int(req.query["version"]) if req.query.get("version") else None
        try:
            raw, fname, mime = dsa.download_digital_archive_version(req.conn, int(aid), req.user, version_no=ver, ip=req.ip)
            return FileResult(raw, fname, mime)
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))
