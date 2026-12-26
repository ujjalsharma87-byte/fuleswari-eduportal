"""HTTP routes for Phase 7 Gunotsav & School Communication (Modules L & N)."""

import base64
import binascii

from . import gunotsav_comm as gc
from . import upload_security as us


def _decode_b64_payload(body: dict) -> tuple[str, bytes, str]:
    b = body or {}
    filename = str(b.get("filename") or "document.bin").strip()
    b64 = str(b.get("content_base64") or "").strip()
    mime = str(b.get("mime_type") or "application/octet-stream").strip()
    if not b64:
        raise ValueError("Please attach a file (content_base64 required).")
    if "," in b64 and b64.startswith("data:"):
        head, b64 = b64.split(",", 1)
        if ";" in head and ":" in head:
            mime = head.split(":", 1)[1].split(";", 1)[0] or mime
    raw = us.decode_base64_upload(b64, max_bytes=gc.MAX_VAULT_BYTES)
    return filename, raw, mime


def register_gunotsav_comm_routes(route, ApiError, FileResult, dbm, ADMIN_ROLES, AUDIT_READERS, STAFF, EDITORS, EVERYONE):
    GUN_READERS = ("super_admin", "principal", "academic", "office", "teacher", "auditor")
    GUN_WRITERS = ("super_admin", "principal", "academic", "office", "teacher")
    GUN_VERIFIERS = ("super_admin", "principal", "academic")

    COMM_WRITERS = ("super_admin", "principal", "academic", "office")
    COMM_READERS_ADMIN = ("super_admin", "principal", "academic", "office", "auditor")
    COMM_APPROVERS = ("super_admin", "principal")

    XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    PDF = "application/pdf"

    # ---------------------------------------------------------------- Module L: Gunotsav Management
    @route("GET", "/api/erp/gunotsav/dashboard", roles=GUN_READERS, perm=("gunotsav", "view"))
    def erp_gunotsav_dashboard(req):
        q = req.query
        try:
            return gc.get_gunotsav_dashboard(
                req.conn,
                cycle_id=int(q["cycle_id"]) if q.get("cycle_id") else None,
                domain=q.get("domain"),
                status=q.get("status"),
            )
        except LookupError as exc:
            raise ApiError(404, str(exc))

    @route("POST", "/api/erp/gunotsav/cycles", roles=GUN_VERIFIERS, perm=("gunotsav", "create"))
    def erp_gunotsav_cycle_create(req):
        try:
            return {"cycle": gc.create_gunotsav_cycle(req.conn, req.body, req.user, ip=req.ip)}
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/gunotsav/items", roles=GUN_WRITERS, perm=("gunotsav", "edit"))
    def erp_gunotsav_item_save(req):
        try:
            return {"item": gc.save_gunotsav_item(req.conn, req.body, req.user, ip=req.ip)}
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/gunotsav/items/(\\d+)/verify", roles=GUN_VERIFIERS, perm=("gunotsav", "edit"))
    def erp_gunotsav_item_verify(req, item_id):
        try:
            return {"item": gc.verify_gunotsav_item(req.conn, int(item_id), req.body, req.user, ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/gunotsav/items/(\\d+)/documents", roles=GUN_WRITERS, perm=("gunotsav", "edit"))
    def erp_gunotsav_doc_upload(req, item_id):
        try:
            fname, raw, mime = _decode_b64_payload(req.body)
            return {"document": gc.upload_gunotsav_document(req.conn, int(item_id), fname, raw, mime, req.user, ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/gunotsav/documents/(\\d+)", roles=GUN_READERS, perm=("gunotsav", "view"))
    def erp_gunotsav_doc_download(req, doc_id):
        try:
            meta, raw = gc.download_gunotsav_document(req.conn, int(doc_id))
            return FileResult(raw, meta["original_name"], meta["mime_type"])
        except LookupError as exc:
            raise ApiError(404, str(exc))

    @route("GET", "/api/erp/gunotsav/export-xlsx", roles=GUN_READERS, perm=("gunotsav", "export"))
    def erp_gunotsav_export_xlsx(req):
        cid = int(req.query["cycle_id"]) if req.query.get("cycle_id") else None
        raw, fname = gc.export_gunotsav_xlsx(req.conn, cycle_id=cid)
        return FileResult(raw, fname, XLSX)

    @route("GET", "/api/erp/gunotsav/export-pdf", roles=GUN_READERS, perm=("gunotsav", "export"))
    def erp_gunotsav_export_pdf(req):
        cid = int(req.query["cycle_id"]) if req.query.get("cycle_id") else None
        raw, fname = gc.export_gunotsav_pdf(req.conn, cycle_id=cid)
        return FileResult(raw, fname, PDF)

    # ---------------------------------------------------------------- Module N: School Communication
    @route("GET", "/api/erp/comm/announcements", roles=EVERYONE, perm=("communication", "view"))
    def erp_comm_list(req):
        q = req.query
        return {
            "items": gc.list_announcements(
                req.conn,
                req.user,
                category=q.get("category"),
                include_drafts=q.get("include_drafts") in ("1", "true", "yes"),
                section_id=int(q["section_id"]) if q.get("section_id") else None,
            )
        }

    @route("POST", "/api/erp/comm/announcements", roles=COMM_WRITERS, perm=("communication", "create"))
    def erp_comm_save(req):
        try:
            return {"announcement": gc.save_announcement(req.conn, req.body, req.user, ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/comm/announcements/(\\d+)/publish", roles=COMM_WRITERS, perm=("communication", "publish"))
    def erp_comm_publish(req, ann_id):
        try:
            return {"announcement": gc.publish_announcement(req.conn, int(ann_id), req.user, ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))

    @route("POST", "/api/erp/comm/announcements/(\\d+)/ack", roles=EVERYONE, perm=("communication", "view"))
    def erp_comm_ack(req, ann_id):
        try:
            ack_flag = (req.body or {}).get("acknowledge", True) not in (False, 0, "0", "false")
            return {"receipt": gc.acknowledge_announcement(req.conn, int(ann_id), req.user, acknowledge=ack_flag, ip=req.ip)}
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))

    @route("GET", "/api/erp/comm/announcements/(\\d+)/acks", roles=COMM_READERS_ADMIN, perm=("communication", "view"))
    def erp_comm_ack_report(req, ann_id):
        try:
            return gc.get_announcement_ack_report(req.conn, int(ann_id))
        except LookupError as exc:
            raise ApiError(404, str(exc))

    @route("POST", "/api/erp/comm/announcements/(\\d+)/attachments", roles=COMM_WRITERS, perm=("communication", "create"))
    def erp_comm_att_upload(req, ann_id):
        try:
            fname, raw, mime = _decode_b64_payload(req.body)
            return {"attachment": gc.upload_announcement_attachment(req.conn, int(ann_id), fname, raw, mime, req.user, ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/comm/attachments/(\\d+)", roles=EVERYONE, perm=("communication", "view"))
    def erp_comm_att_download(req, doc_id):
        try:
            meta, raw = gc.download_announcement_attachment(req.conn, int(doc_id), req.user)
            return FileResult(raw, meta["original_name"], meta["mime_type"])
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))

    @route("POST", "/api/erp/comm/announcements/(\\d+)/dispatch", roles=COMM_APPROVERS, perm=("communication", "publish"))
    def erp_comm_dispatch(req, ann_id):
        try:
            return {"dispatch": gc.dispatch_external_notification(req.conn, int(ann_id), req.body, req.user, ip=req.ip)}
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/comm/calendar", roles=EVERYONE)
    def erp_comm_calendar(req):
        sid = int(req.query["session_id"]) if req.query.get("session_id") else None
        return gc.get_academic_calendar_feed(req.conn, req.user, session_id=sid)

    @route("GET", "/api/erp/reports/udise-mis", roles=COMM_READERS_ADMIN, perm=("communication", "view"))
    def erp_reports_udise_mis(req):
        sid = int(req.query["session_id"]) if req.query.get("session_id") else None
        return gc.get_udise_mis_summary(req.conn, session_id=sid)

    @route("GET", "/api/erp/reports/udise-mis/export", roles=COMM_READERS_ADMIN, perm=("communication", "export"))
    def erp_reports_udise_mis_export(req):
        sid = int(req.query["session_id"]) if req.query.get("session_id") else None
        raw, fname = gc.export_udise_mis_xlsx(req.conn, session_id=sid)
        return FileResult(raw, fname, XLSX)

    @route("GET", "/api/erp/reports/archive", roles=COMM_READERS_ADMIN, perm=("communication", "view"))
    def erp_reports_archive(req):
        q = req.query
        return {"items": gc.list_unified_archive(req.conn, req.user, search=q.get("search"), module_code=q.get("module_code"))}
