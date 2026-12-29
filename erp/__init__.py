"""Fuleswari EduPortal — Integrated School ERP Foundation Package."""

from .academics import ensure_academics_schema
from .academics_routes import register_academics_routes
from .asseb_results import ensure_hs_results_schema
from .asseb_routes import register_asseb_routes
from .admin_ops import ensure_admin_ops_schema
from .admin_ops_routes import register_admin_ops_routes
from .assets import ensure_assets_schema
from .assets_routes import register_assets_routes
from .assistant_routes import register_assistant_routes
from .attendance import ensure_attendance_schema
from .attendance_routes import register_attendance_routes
from .compliance import ensure_compliance_schema
from .compliance_routes import register_compliance_routes
from .auth_security import (
    begin_mfa_enrollment,
    check_login_throttle,
    clear_login_throttle,
    confirm_mfa_enrollment,
    disable_mfa,
    ensure_auth_security_schema,
    get_mfa_status,
    is_mfa_enabled,
    is_trusted_https,
    record_login_failure,
    resolve_client_ip,
    totp_code,
    verify_user_mfa,
)
from .backup_crypto import (
    decrypt_bundle_file,
    decrypt_bytes,
    encrypt_bundle_file,
    encrypt_bytes,
)
from .deployment_qa import (
    create_full_recovery_bundle,
    get_deployment_readiness_report,
    get_public_health_check,
    prune_recovery_bundles,
    restore_full_recovery_bundle,
    verify_full_recovery_bundle,
)
from .documents_core import ensure_documents_schema
from .documents_routes import register_documents_routes
from .exam_mgmt_core import ensure_exam_mgmt_v2_schema
from .exam_routes import register_exam_v2_routes
from .foundation import (
    ERP_ACTIONS,
    ERP_MODULES,
    ERP_ROLES,
    OFFICE_PORTAL_ROLES,
    assign_user_office_roles,
    ensure_erp_foundation,
    get_user_assigned_office_roles,
    get_user_permissions,
    has_permission,
    log_audit,
    log_login_event,
    require_permission,
    set_user_specialized_roles,
)
from .gunotsav_comm import ensure_gunotsav_comm_schema
from .gunotsav_comm_routes import register_gunotsav_comm_routes
from .i18n import get_translations
from .master_data import ensure_master_schema
from .master_routes import register_master_routes
from .pm_poshan_core import ensure_pm_poshan_v2_schema
from .pm_poshan_routes import register_pm_poshan_routes
from .portals import ensure_portals_schema
from .portals_routes import register_portals_routes
from .registration import (
    approve_registration,
    check_registration_status,
    create_principal_invitation,
    deactivate_registered_account,
    ensure_registration_schema,
    get_registration_detail,
    list_principal_invitations,
    list_registration_requests,
    mark_under_verification,
    reject_registration,
    request_registration_correction,
    resubmit_corrected_registration,
    submit_registration_request,
)
from .registration_routes import register_registration_routes
from .shiksha_integration import (
    ShikshaIntegrationError,
    ShikshaPortalProvider,
    ensure_shiksha_schema,
    get_integration_status as get_shiksha_integration_status,
    get_shiksha_provider,
    set_shiksha_provider,
)
from .security_routes import register_security_routes
from .teacher_identity import (
    apply_teacher_identity_correction,
    audit_teacher_identities,
    resolve_canonical_user_identity,
    sync_linked_teacher_records,
)
from .teacher_portal_core import ensure_teacher_portal_v2_schema
from .teacher_portal_routes import register_teacher_portal_v2_routes
from .timetable_bridge import ensure_timetable_bridge_schema
from .timetable_approval import (
    apply_balancing_suggestions_to_draft,
    assert_master_timetable_not_frozen,
    compare_versions,
    compute_live_teacher_workloads,
    ensure_timetable_approval_schema,
    generate_balancing_suggestions,
    get_export_governance_meta,
    get_freeze_status,
    get_official_published_timetable,
    get_timetable_analytics,
)
from .timetable_routes import register_timetable_routes
from .upload_security import (
    decode_base64_upload,
    sanitize_download_filename,
    validate_file_signature,
)

__all__ = [
    "ERP_ACTIONS",
    "ERP_MODULES",
    "ERP_ROLES",
    "OFFICE_PORTAL_ROLES",
    "assign_user_office_roles",
    "begin_mfa_enrollment",
    "check_login_throttle",
    "clear_login_throttle",
    "confirm_mfa_enrollment",
    "create_full_recovery_bundle",
    "decode_base64_upload",
    "decrypt_bundle_file",
    "decrypt_bytes",
    "disable_mfa",
    "encrypt_bundle_file",
    "encrypt_bytes",
    "apply_balancing_suggestions_to_draft",
    "apply_teacher_identity_correction",
    "assert_master_timetable_not_frozen",
    "audit_teacher_identities",
    "compare_versions",
    "compute_live_teacher_workloads",
    "ensure_academics_schema",
    "ensure_admin_ops_schema",
    "ensure_assets_schema",
    "ensure_attendance_schema",
    "ensure_auth_security_schema",
    "ensure_compliance_schema",
    "ensure_documents_schema",
    "ensure_erp_foundation",
    "ensure_exam_mgmt_v2_schema",
    "ensure_gunotsav_comm_schema",
    "ensure_hs_results_schema",
    "ensure_master_schema",
    "ensure_pm_poshan_v2_schema",
    "ensure_portals_schema",
    "ensure_registration_schema",
    "ensure_teacher_portal_v2_schema",
    "ensure_timetable_approval_schema",
    "ensure_timetable_bridge_schema",
    "generate_balancing_suggestions",
    "get_deployment_readiness_report",
    "get_export_governance_meta",
    "get_freeze_status",
    "get_mfa_status",
    "get_official_published_timetable",
    "get_public_health_check",
    "get_timetable_analytics",
    "get_translations",
    "get_user_assigned_office_roles",
    "get_user_permissions",
    "has_permission",
    "is_mfa_enabled",
    "is_trusted_https",
    "log_audit",
    "log_login_event",
    "prune_recovery_bundles",
    "record_login_failure",
    "register_academics_routes",
    "register_admin_ops_routes",
    "register_asseb_routes",
    "register_assets_routes",
    "register_assistant_routes",
    "register_attendance_routes",
    "register_compliance_routes",
    "register_documents_routes",
    "register_exam_v2_routes",
    "register_gunotsav_comm_routes",
    "register_master_routes",
    "register_pm_poshan_routes",
    "register_portals_routes",
    "register_registration_routes",
    "register_security_routes",
    "register_teacher_portal_v2_routes",
    "register_timetable_routes",
    "require_permission",
    "resolve_canonical_user_identity",
    "resolve_client_ip",
    "restore_full_recovery_bundle",
    "sanitize_download_filename",
    "set_user_specialized_roles",
    "sync_linked_teacher_records",
    "totp_code",
    "validate_file_signature",
    "verify_full_recovery_bundle",
    "verify_user_mfa",
]
