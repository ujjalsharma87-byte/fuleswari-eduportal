"""HTTP routes for User Registration Requests, Status Tracking & Administrator Approval Management."""

from . import registration as reg
from . import shiksha_integration as shiksha


def register_registration_routes(route, ApiError, dbm, ADMIN_ROLES):
    def _wrap(fn, *args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except reg.RegistrationError as exc:
            raise ApiError(exc.status, exc.message)
        except shiksha.ShikshaIntegrationError as exc:
            extra = dict(exc.extra or {})
            extra["code"] = exc.code
            raise ApiError(exc.status, exc.message, extra=extra)

    # ---------------------------------------------------------------- Public Self-Registration Endpoints (Rate-Limited)
    @route("GET", "/api/registration/shiksha/status", roles=None)
    def api_reg_shiksha_status(req):
        return shiksha.get_integration_status(req.conn)

    @route("POST", "/api/registration/shiksha/lookup", roles=None)
    def api_reg_shiksha_lookup(req):
        reg.ensure_registration_schema(req.conn)
        reg._check_rate_limit(req.conn, "shiksha_lookup", req.ip, limit=25, window=300)
        return _wrap(shiksha.lookup_employee_from_shiksha, req.conn, req.body or {}, ip=req.ip)

    @route("POST", "/api/registration/submit", roles=None)
    def api_reg_submit(req):
        return _wrap(reg.submit_registration_request, req.conn, req.body or {}, ip=req.ip)

    @route("POST", "/api/registration/status", roles=None)
    def api_reg_status(req):
        return _wrap(reg.check_registration_status, req.conn, req.body or {}, ip=req.ip)

    @route("POST", "/api/registration/correct", roles=None)
    def api_reg_correct(req):
        return _wrap(reg.resubmit_corrected_registration, req.conn, req.body or {}, ip=req.ip)

    # ---------------------------------------------------------------- Admin Registration Management (RBAC-Protected)
    @route("GET", "/api/erp/registrations", roles=ADMIN_ROLES, perm=("security", "view"))
    def api_reg_list(req):
        q = req.query
        return {
            "items": reg.list_registration_requests(
                req.conn,
                status=q.get("status"),
                role=q.get("role"),
                q=q.get("q"),
            )
        }

    @route("GET", "/api/erp/registrations/staff-candidates", roles=ADMIN_ROLES, perm=("security", "view"))
    def api_reg_staff_candidates(req):
        return {"items": reg.list_unlinked_staff_candidates(req.conn)}

    @route("GET", "/api/erp/registrations/(\\d+)", roles=ADMIN_ROLES, perm=("security", "view"))
    def api_reg_detail(req, reg_pk):
        return _wrap(reg.get_registration_detail, req.conn, int(reg_pk))

    @route("POST", "/api/erp/registrations/(\\d+)/verify", roles=ADMIN_ROLES, perm=("security", "edit"))
    def api_reg_verify(req, reg_pk):
        return {"request": _wrap(reg.mark_under_verification, req.conn, int(reg_pk), req.user, ip=req.ip)}

    @route("POST", "/api/erp/registrations/(\\d+)/approve", roles=ADMIN_ROLES, perm=("security", "edit"))
    def api_reg_approve(req, reg_pk):
        return {"request": _wrap(reg.approve_registration, req.conn, int(reg_pk), req.body or {}, req.user, ip=req.ip)}

    @route("POST", "/api/erp/registrations/(\\d+)/reject", roles=ADMIN_ROLES, perm=("security", "edit"))
    def api_reg_reject(req, reg_pk):
        return {"request": _wrap(reg.reject_registration, req.conn, int(reg_pk), (req.body or {}).get("reason", ""), req.user, ip=req.ip)}

    @route("POST", "/api/erp/registrations/(\\d+)/request-correction", roles=ADMIN_ROLES, perm=("security", "edit"))
    def api_reg_req_correction(req, reg_pk):
        return {"request": _wrap(reg.request_registration_correction, req.conn, int(reg_pk), (req.body or {}).get("notes", ""), req.user, ip=req.ip)}

    @route("POST", "/api/erp/registrations/(\\d+)/deactivate", roles=ADMIN_ROLES, perm=("security", "edit"))
    def api_reg_deactivate(req, reg_pk):
        return _wrap(reg.deactivate_registered_account, req.conn, int(reg_pk), (req.body or {}).get("reason", ""), req.user, ip=req.ip)

    @route("GET", "/api/erp/registrations/principal-invitations", roles=("super_admin",), perm=("security", "view"))
    def api_reg_inv_list(req):
        return {"items": reg.list_principal_invitations(req.conn)}

    @route("POST", "/api/erp/registrations/principal-invitations", roles=("super_admin",), perm=("security", "edit"))
    def api_reg_inv_create(req):
        return {"invitation": _wrap(reg.create_principal_invitation, req.conn, req.body or {}, req.user, ip=req.ip)}
