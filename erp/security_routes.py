"""HTTP routes for Phase 1 ERP Security, RBAC Matrix, Audit Trail, Sessions, Backups & i18n."""

import hashlib
import os
import secrets
import time

from . import auth_security as asec
from . import deployment_qa as dqa
from . import foundation as ef
from .i18n import SUPPORTED_LANGUAGES, get_translations


def register_security_routes(route, ApiError, FileResult, dbm, db_health, ADMIN_ROLES, AUDIT_READERS, STAFF, EVERYONE):
    @route("GET", "/api/erp/i18n", roles=None)
    def erp_get_i18n(req):
        ef.ensure_erp_foundation(req.conn)
        lang = req.query.get("lang")
        if not lang:
            r = req.conn.execute("SELECT value FROM settings WHERE key='default_language'").fetchone()
            lang = r["value"] if r else "en"
        school_row = req.conn.execute("SELECT value FROM settings WHERE key='school_name'").fetchone()
        res = get_translations(lang)
        res["school"] = school_row["value"] if school_row else "FULESWARI GIRLS HS SCHOOL"
        return res

    @route("PUT", "/api/erp/settings/language", roles=ADMIN_ROLES)
    def erp_set_default_language(req):
        ef.ensure_erp_foundation(req.conn)
        lang = str((req.body or {}).get("lang") or "").strip().lower()
        if lang not in SUPPORTED_LANGUAGES:
            raise ApiError(400, "Supported languages are 'en' (English) and 'as' (Assamese).")
        req.conn.execute(
            "INSERT INTO settings (key, value) VALUES ('default_language', ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (lang,),
        )
        ef.log_audit(
            req.conn,
            user=req.user,
            module_code="security",
            action="SETTINGS_LANGUAGE",
            entity_type="settings",
            entity_id="default_language",
            summary=f"Updated default portal language to {lang}",
            after={"lang": lang},
            ip=req.ip,
        )
        return {"ok": True, "lang": lang}

    @route("GET", "/api/erp/roles", roles=EVERYONE)
    def erp_list_roles(req):
        ef.ensure_erp_foundation(req.conn)
        rows = [dict(r) for r in req.conn.execute("SELECT * FROM erp_roles ORDER BY sort_order").fetchall()]
        return {"items": rows}

    @route("GET", "/api/erp/permissions", roles=AUDIT_READERS, perm=("security", "view"))
    def erp_get_permissions(req):
        return ef.list_permissions_matrix(req.conn)

    @route("PUT", "/api/erp/permissions", roles=ADMIN_ROLES, perm=("security", "edit"))
    def erp_update_permission(req):
        b = req.body or {}
        role_code = str(b.get("role_code") or "").strip()
        module_code = str(b.get("module_code") or "").strip()
        action = str(b.get("action") or "").strip()
        allowed = bool(b.get("allowed"))
        try:
            return ef.set_role_permission(req.conn, role_code, module_code, action, allowed, req.user, ip=req.ip)
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/audit-logs", roles=AUDIT_READERS, perm=("audit", "view"))
    def erp_audit_logs(req):
        try:
            return ef.list_audit_logs(
                req.conn,
                module_code=req.query.get("module"),
                action=req.query.get("action"),
                status=req.query.get("status"),
                q=req.query.get("q"),
                date_from=req.query.get("date_from"),
                date_to=req.query.get("date_to"),
                page=req.query.get("page") or 1,
                page_size=req.query.get("page_size") or 50,
            )
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/audit-logs/export", roles=AUDIT_READERS, perm=("audit", "export"))
    def erp_audit_logs_export(req):
        try:
            data = ef.export_audit_logs_csv(
                req.conn,
                module_code=req.query.get("module"),
                action=req.query.get("action"),
                status=req.query.get("status"),
                q=req.query.get("q"),
                date_from=req.query.get("date_from"),
                date_to=req.query.get("date_to"),
            )
        except ValueError as exc:
            raise ApiError(400, str(exc))
        ef.log_audit(
            req.conn,
            user=req.user,
            module_code="audit",
            action="EXPORT_AUDIT_CSV",
            summary="Exported audit logs CSV",
            ip=req.ip,
        )
        return FileResult(data, "Fuleswari_EduPortal_Audit_Logs.csv", "text/csv; charset=utf-8")

    @route("GET", "/api/erp/login-history", roles=AUDIT_READERS, perm=("audit", "view"))
    def erp_login_history(req):
        return ef.list_login_history(
            req.conn,
            page=req.query.get("page") or 1,
            page_size=req.query.get("page_size") or 50,
        )

    @route("GET", "/api/erp/sessions", roles=AUDIT_READERS, perm=("security", "view"))
    def erp_sessions_list(req):
        return {"items": ef.list_active_sessions(req.conn, int(time.time()))}

    @route("POST", "/api/erp/sessions/revoke", roles=ADMIN_ROLES, perm=("security", "edit"))
    def erp_sessions_revoke(req):
        session_key = str((req.body or {}).get("session_key") or "").strip()
        try:
            return ef.revoke_session(req.conn, session_key, req.user, ip=req.ip)
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/security/users/(\\d+)/reset-code", roles=ADMIN_ROLES, perm=("security", "edit"))
    def erp_issue_reset_code(req, uid):
        ef.ensure_erp_foundation(req.conn)
        uid_int = int(uid)
        target = req.conn.execute("SELECT * FROM users WHERE id=?", (uid_int,)).fetchone()
        if not target:
            raise ApiError(404, "User account not found.")
        if not target["active"]:
            raise ApiError(400, "Cannot issue reset code for a disabled account.")
        if target["role"] == "super_admin" and req.user["role"] != "super_admin":
            raise ApiError(403, "Only a Super Administrator can issue a reset code for another Super Administrator.")

        now = int(time.time())
        req.conn.execute(
            "UPDATE password_resets SET used_at=? WHERE user_id=? AND used_at IS NULL",
            (now, uid_int),
        )
        otp = f"{secrets.randbelow(900000) + 100000:06d}"
        otp_hash = hashlib.sha256(otp.encode()).hexdigest()
        expires_at = now + 600
        req.conn.execute(
            """INSERT INTO password_resets (user_id, otp_hash, attempts, max_attempts, expires_at, request_ip)
               VALUES (?,?,0,5,?,?)""",
            (uid_int, otp_hash, expires_at, req.ip),
        )
        ef.log_audit(
            req.conn,
            user=req.user,
            module_code="security",
            action="ADMIN_RESET_CODE_ISSUED",
            entity_type="users",
            entity_id=str(uid_int),
            summary=f"Issued 10-minute password reset code for {target['username']}",
            ip=req.ip,
        )
        return {
            "ok": True,
            "user_id": uid_int,
            "username": target["username"],
            "full_name": target["full_name"],
            "otp_code": otp,
            "expires_in_seconds": 600,
        }

    @route("GET", "/api/erp/backups", roles=AUDIT_READERS, perm=("backups", "view"))
    def erp_backups_list(req):
        ef.ensure_erp_foundation(req.conn)
        return {"items": db_health.list_backups()}

    @route("POST", "/api/erp/backups/verify", roles=AUDIT_READERS, perm=("backups", "view"))
    def erp_backups_verify(req):
        ef.ensure_erp_foundation(req.conn)
        filename = str((req.body or {}).get("filename") or "").strip()
        try:
            res = ef.verify_backup(filename)
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))
        ef.log_audit(
            req.conn,
            user=req.user,
            module_code="backups",
            action="BACKUP_VERIFY",
            entity_type="backup_file",
            entity_id=res["filename"],
            summary=f"Verified backup {res['filename']} (valid={res['valid']})",
            after={"valid": res["valid"], "sha256": res["sha256"]},
            ip=req.ip,
        )
        return res

    @route("POST", "/api/erp/backups/restore", roles=ADMIN_ROLES, perm=("backups", "edit"))
    def erp_backups_restore(req):
        b = req.body or {}
        filename = str(b.get("filename") or "").strip()
        confirm = str(b.get("confirm_phrase") or "").strip()
        reason = str(b.get("reason") or "").strip()
        if confirm != "RESTORE BACKUP":
            raise ApiError(400, "Confirmation phrase must exactly match 'RESTORE BACKUP'.")
        try:
            return ef.restore_backup(req.conn, filename, req.user, reason, ip=req.ip)
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/health", roles=None)
    def erp_public_health(req):
        return dqa.get_public_health_check(req.conn)

    @route("GET", "/api/erp/qa/readiness", roles=AUDIT_READERS, perm=("security", "view"))
    def erp_qa_readiness(req):
        return dqa.get_deployment_readiness_report(req.conn)

    @route("GET", "/api/erp/dashboard/summary", roles=("super_admin", "principal", "academic", "office", "auditor"))
    def erp_dashboard_summary(req):
        return dqa.get_role_dashboard_summary(req.conn, req.user)

    @route("GET", "/api/erp/backups/bundles", roles=AUDIT_READERS, perm=("backups", "view"))
    def erp_backup_bundles_list(req):
        ef.ensure_erp_foundation(req.conn)
        return {"items": dqa.list_recovery_bundles()}

    @route("POST", "/api/erp/backups/bundles", roles=ADMIN_ROLES, perm=("backups", "create"))
    def erp_backup_bundles_create(req):
        label = str((req.body or {}).get("label") or "manual_full").strip()
        return {"bundle": dqa.create_full_recovery_bundle(req.conn, label=label, user=req.user, ip=req.ip)}

    @route("POST", "/api/erp/backups/bundles/verify", roles=AUDIT_READERS, perm=("backups", "view"))
    def erp_backup_bundles_verify(req):
        filename = str((req.body or {}).get("filename") or "").strip()
        try:
            return dqa.verify_full_recovery_bundle(filename)
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/backups/bundles/export-encrypted", roles=ADMIN_ROLES, perm=("backups", "export"))
    def erp_backup_bundles_export_encrypted(req):
        b = req.body or {}
        filename = str(b.get("filename") or "").strip()
        passphrase = str(b.get("passphrase") or os.environ.get("ERP_BACKUP_PASSPHRASE") or "")
        try:
            enc_bytes, enc_name = dqa.export_encrypted_recovery_bundle(
                req.conn, filename, passphrase, user=req.user, ip=req.ip
            )
            return FileResult(enc_bytes, enc_name, "application/octet-stream")
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/backups/bundles/restore", roles=ADMIN_ROLES, perm=("backups", "edit"))
    def erp_backup_bundles_restore(req):
        b = req.body or {}
        if not b.get("confirm_restore"):
            raise ApiError(400, "confirm_restore=true is required before restoring a full recovery bundle.")
        try:
            return dqa.restore_full_recovery_bundle(
                req.conn,
                str(b.get("filename") or ""),
                req.user,
                str(b.get("reason") or ""),
                ip=req.ip,
            )
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("GET", "/api/erp/security/mfa/status", roles=ADMIN_ROLES)
    def erp_mfa_status(req):
        return asec.get_mfa_status(req.conn, req.user["id"])

    @route("POST", "/api/erp/security/mfa/setup", roles=ADMIN_ROLES)
    def erp_mfa_setup(req):
        try:
            return asec.begin_mfa_enrollment(req.conn, req.user)
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/security/mfa/verify", roles=ADMIN_ROLES)
    def erp_mfa_verify(req):
        code = str((req.body or {}).get("code") or "").strip()
        try:
            return asec.confirm_mfa_enrollment(req.conn, req.user, code, ip=req.ip)
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("POST", "/api/erp/security/mfa/disable", roles=ADMIN_ROLES)
    def erp_mfa_disable(req):
        pw = str((req.body or {}).get("current_password") or "")
        try:
            return asec.disable_mfa(
                req.conn,
                req.user,
                pw,
                dbm.verify_password,
                keep_token_hash=req.user.get("_token_hash", ""),
                ip=req.ip,
            )
        except ValueError as exc:
            raise ApiError(400, str(exc))

    @route("PUT", "/api/erp/users/(\\d+)/office-roles", roles=ADMIN_ROLES, perm=("security", "edit"))
    def erp_update_user_office_roles(req, uid):
        try:
            assigned = ef.assign_user_office_roles(
                req.conn,
                int(uid),
                (req.body or {}).get("role_codes"),
                req.user,
                ip=req.ip,
            )
        except LookupError as exc:
            raise ApiError(404, str(exc))
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except ValueError as exc:
            raise ApiError(400, str(exc))
        return {"ok": True, "user_id": int(uid), "assigned_office_roles": assigned}

    @route("GET", "/api/erp/roadmap-status", roles=EVERYONE)
    def erp_roadmap_status(req):
        ef.ensure_erp_foundation(req.conn)
        return {
            "brand": "Fuleswari EduPortal",
            "current_phase": 9,
            "phases": [
                {"phase": 0, "name": "Read-Only Audit", "status": "DONE"},
                {"phase": 1, "name": "Security Hardening & ERP Foundation", "status": "DONE"},
                {"phase": 2, "name": "Master Data (Students, Staff, Sessions)", "status": "DONE"},
                {"phase": 3, "name": "Timetable Integration", "status": "DONE"},
                {"phase": 4, "name": "Attendance & Leave", "status": "DONE"},
                {"phase": 5, "name": "Academics & Examinations", "status": "DONE"},
                {"phase": 6, "name": "Administration (Finance, PM POSHAN, Office, Library)", "status": "DONE"},
                {"phase": 7, "name": "Gunotsav & Communication", "status": "DONE"},
                {"phase": 8, "name": "Student, Teacher & Parent Portals", "status": "DONE"},
                {"phase": 9, "name": "Security QA & Deployment", "status": "DONE"},
            ],
        }
