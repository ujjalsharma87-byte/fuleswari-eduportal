"""HTTP API routes for Legal Policy Centre, Consent Management, Cookies, Retention & Risk Governance."""

from . import compliance as comp


def register_compliance_routes(route, ApiError, dbm, ADMIN_ROLES, AUDIT_READERS, EVERYONE):
    def _wrap(fn, *args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except ValueError as exc:
            raise ApiError(400, str(exc))
        except PermissionError as exc:
            raise ApiError(403, str(exc))
        except LookupError as exc:
            raise ApiError(404, str(exc))

    # ------------------------------------------------------------------ Public Legal Policy Centre & Cookie Preferences
    @route("GET", "/api/legal/centre", roles=None)
    def api_legal_centre(req):
        return comp.get_policy_centre_payload(req.conn)

    @route("GET", "/api/legal/policy/([a-z0-9-]+)", roles=None)
    def api_legal_single_policy(req, slug):
        res = comp.get_single_policy(req.conn, slug)
        if not res:
            raise ApiError(404, "Requested policy document not found.")
        return res

    @route("POST", "/api/legal/cookie-preferences", roles=None)
    def api_legal_cookie_prefs(req):
        return _wrap(comp.save_cookie_preferences, req.conn, req.body or {}, user=req.user, ip=req.ip)

    @route("POST", "/api/legal/grievance", roles=None)
    def api_legal_submit_grievance(req):
        return {"grievance": _wrap(comp.submit_grievance_request, req.conn, req.body or {}, user=req.user, ip=req.ip)}

    # ------------------------------------------------------------------ Authenticated User & Guardian Consent Controls
    @route("GET", "/api/erp/compliance/my-consents", roles=EVERYONE)
    def api_compliance_my_consents(req):
        return {"items": comp.list_user_consents(req.conn, req.user)}

    @route("POST", "/api/erp/compliance/consents", roles=EVERYONE)
    def api_compliance_record_consent(req):
        b = req.body or {}
        if not bool(b.get("accepted")):
            raise ApiError(400, "Consent must be explicitly checked before recording acceptance.")
        rec = _wrap(
            comp.record_consent,
            req.conn,
            subject_type=b.get("subject_type") or "USER",
            subject_ref=b.get("subject_ref") or req.user.get("username") or str(req.user["id"]),
            purpose_code=b.get("purpose_code") or "PORTAL_PROCESSING",
            purpose_label=b.get("purpose_label") or "Portal Account & Academic Services Processing",
            consent_text=b.get("consent_text") or "I have read the Privacy Policy and understand how my personal information will be collected and used for the stated purpose.",
            accepted=True,
            consent_version=b.get("consent_version") or comp.CONSENT_VERSION,
            user_id=req.user["id"],
            student_id=b.get("student_id"),
            guardian_name=b.get("guardian_name") or "",
            guardian_relation=b.get("guardian_relation") or "",
            actor_user=req.user,
            ip=req.ip,
        )
        return {"consent": rec}

    @route("POST", "/api/erp/compliance/consents/(\\d+)/withdraw", roles=EVERYONE)
    def api_compliance_withdraw_consent(req, consent_id):
        reason = (req.body or {}).get("reason", "")
        return {"consent": _wrap(comp.withdraw_consent, req.conn, int(consent_id), req.user, reason=reason, ip=req.ip)}

    # ------------------------------------------------------------------ Governance, Risk Register, Retention & Approvals
    @route("GET", "/api/erp/compliance/governance", roles=AUDIT_READERS, perm=("security", "view"))
    def api_compliance_governance(req):
        return comp.get_governance_overview(req.conn, req.user)

    @route("PUT", "/api/erp/compliance/grievance-contact", roles=ADMIN_ROLES, perm=("security", "edit"))
    def api_compliance_update_contact(req):
        return {"config": _wrap(comp.update_grievance_config, req.conn, req.body or {}, req.user, ip=req.ip)}

    @route("PUT", "/api/erp/compliance/policies/([a-z0-9-]+)/status", roles=ADMIN_ROLES, perm=("security", "edit"))
    def api_compliance_update_policy(req, slug):
        return {"policy": _wrap(comp.update_policy_status, req.conn, slug, req.body or {}, req.user, ip=req.ip)}

    @route("PUT", "/api/erp/compliance/retention/([A-Z0-9_]+)", roles=ADMIN_ROLES, perm=("security", "edit"))
    def api_compliance_update_retention(req, code):
        return {"retention_policy": _wrap(comp.update_retention_policy, req.conn, code, req.body or {}, req.user, ip=req.ip)}

    @route("POST", "/api/erp/compliance/retention/run-cleanup", roles=ADMIN_ROLES, perm=("security", "edit"))
    def api_compliance_run_cleanup(req):
        dry_run = bool((req.body or {}).get("dry_run", True))
        return _wrap(comp.run_retention_hygiene, req.conn, req.user, dry_run=dry_run, ip=req.ip)

    @route("POST", "/api/erp/compliance/grievances/(\\d+)/resolve", roles=ADMIN_ROLES, perm=("security", "edit"))
    def api_compliance_resolve_grievance(req, gid):
        return {"grievance": _wrap(comp.resolve_grievance_request, req.conn, int(gid), req.body or {}, req.user, ip=req.ip)}
