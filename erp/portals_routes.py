"""HTTP routes for Phase 8 Student, Teacher & Parent Portals (Modules O, P & Q)."""

from . import portals as pt
from .gunotsav_comm_routes import _decode_b64_payload


def register_portals_routes(route, ApiError, FileResult, dbm, ADMIN_ROLES, AUDIT_READERS, STAFF, EDITORS, EVERYONE):
    LINK_READERS = ("super_admin", "principal", "academic", "office", "auditor")
    LINK_WRITERS = ("super_admin", "principal", "office")
    MAT_WRITERS = ("super_admin", "principal", "academic", "teacher")

    # ---------------------------------------------------------------- Portal Access Linking (Admin/Office)
    @route("GET", "/api/erp/portals/links", roles=LINK_READERS)
    def erp_portal_links_list(req):
        return pt.list_portal_links(req.conn)

    @route("POST", "/api/erp/portals/link-student", roles=LINK_WRITERS)
    def erp_portal_link_student(req):
        try:
            return {"link": pt.link_student_account(req.conn, req.body, req.user, ip=req.ip)}
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/portals/link-parent", roles=LINK_WRITERS)
    def erp_portal_link_parent(req):
        try:
            return {"link": pt.link_parent_child(req.conn, req.body, req.user, ip=req.ip)}
        except ValueError as exc:
            raise ApiError(400, str(exc))

    # ---------------------------------------------------------------- Module O: Student Portal (ERP-011)
    @route("GET", "/api/erp/portal/student/overview", roles=("student",))
    def erp_portal_student_overview(req):
        return pt.get_student_portal_overview(req.conn, req.user)

    @route("GET", "/api/erp/portal/student/report-card/(\\d+)/pdf", roles=("student",))
    def erp_portal_student_pdf(req, exam_id):
        try:
            raw, fname = pt.export_student_own_report_card_pdf(req.conn, req.user, int(exam_id))
            return FileResult(raw, fname, "application/pdf")
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))

    # ---------------------------------------------------------------- Module Q: Parent Portal (ERP-012)
    @route("GET", "/api/erp/portal/parent/overview", roles=("parent",))
    def erp_portal_parent_overview(req):
        sid = int(req.query["student_id"]) if req.query.get("student_id") else None
        try:
            return pt.get_parent_portal_overview(req.conn, req.user, student_id=sid)
        except PermissionError as exc:
            raise ApiError(403, str(exc))

    @route("GET", "/api/erp/portal/parent/child/(\\d+)/report-card/(\\d+)/pdf", roles=("parent",))
    def erp_portal_parent_pdf(req, student_id, exam_id):
        try:
            raw, fname = pt.export_parent_child_report_card_pdf(req.conn, req.user, int(student_id), int(exam_id))
            return FileResult(raw, fname, "application/pdf")
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))

    # ---------------------------------------------------------------- Module P: Teacher Portal (ERP-013)
    @route("GET", "/api/erp/portal/teacher/overview", roles=("teacher",))
    def erp_portal_teacher_overview(req):
        try:
            return pt.get_teacher_portal_overview(req.conn, req.user)
        except PermissionError as exc:
            raise ApiError(403, str(exc))

    @route("GET", "/api/erp/portal/teacher/section/(\\d+)/report", roles=("teacher",))
    def erp_portal_teacher_section_report(req, section_id):
        try:
            return pt.get_teacher_section_report(req.conn, req.user, int(section_id))
        except PermissionError as exc:
            raise ApiError(403, str(exc))

    # ---------------------------------------------------------------- Learning Materials & Messaging
    @route("POST", "/api/erp/portal/materials", roles=MAT_WRITERS)
    def erp_portal_materials_create(req):
        try:
            b = req.body or {}
            file_payload = _decode_b64_payload(b) if b.get("content_base64") else None
            return {"material": pt.create_learning_material(req.conn, b, req.user, file_payload=file_payload, ip=req.ip)}
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/portal/materials/(\\d+)/download", roles=EVERYONE)
    def erp_portal_materials_download(req, mat_id):
        try:
            meta, raw = pt.download_learning_material(req.conn, int(mat_id), req.user)
            return FileResult(raw, meta["original_name"], meta["mime_type"])
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))

    @route("POST", "/api/erp/portal/messages", roles=("parent", "teacher"))
    def erp_portal_messages_send(req):
        try:
            return {"message": pt.send_parent_teacher_message(req.conn, req.body, req.user, ip=req.ip)}
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))
