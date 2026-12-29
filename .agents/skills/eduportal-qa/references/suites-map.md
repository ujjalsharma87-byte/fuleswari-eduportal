# Fuleswari EduPortal Test Suite Map

Use `--suite` with `scripts/run_qa.py` to run targeted checks before running `--full`:

| Feature / Area | Test Files |
|---|---|
| Core Timetable, Class IX Engine & Hardening | `tests/test_portal_suite.py` |
| Timetable Approval, Clearance & Freeze | `tests/test_timetable_approval.py`, `tests/test_erp_phase3.py` |
| Postgres Dual-Backend Compatibility | `tests/test_pg_compat_suite.py` |
| Auth, Registration & Shiksha Lookup | `tests/test_user_registration.py`, `tests/test_shiksha_teacher_registration_suite.py`, `tests/test_sec_phase2.py` |
| Office 8-Module & Specialized Role Selection | `tests/test_office_role_selection.py`, `tests/test_office_8_modules.py` |
| Student Records & Staff Management | `tests/test_student_records_suite.py`, `tests/test_staff_management_suite.py`, `tests/test_erp_phase2.py` |
| Attendance & Leave | `tests/test_erp_phase4.py` |
| Examinations & Class XI ASSEB | `tests/test_exam_management_v2_suite.py`, `tests/test_asseb_class_xi_suite.py`, `tests/test_erp_phase5.py` |
| PM POSHAN / MDM | `tests/test_pm_poshan_v2_suite.py` |
| Assets & Inventory / Documents & Reports | `tests/test_assets_inventory_suite.py`, `tests/test_documents_reports_suite.py`, `tests/test_erp_phase6.py` |
| Teacher Portal & Identity Parity | `tests/test_teacher_portal_v2_suite.py`, `tests/test_teacher_identity_mismatch_suite.py`, `tests/test_erp_phase8.py` |
| Gunotsav, Library & Finance | `tests/test_erp_phase6.py`, `tests/test_erp_phase7.py` |
| Security Phases (RBAC, Upload/CSP, Audit, Release Gate) | `tests/test_sec_phase3.py`, `tests/test_sec_phase4.py`, `tests/test_sec_phase5.py`, `tests/test_sec_phase6.py`, `tests/test_sec_phase7.py` |
| Smart Owl AI Assistant | `tests/test_assistant_agent.py` |
| Full UX & Cross-Module Reconciliation | `tests/test_ux_phase2.py`, `tests/test_ux_phase3.py`, `tests/test_ux_phase4.py`, `tests/test_ux_phase5.py`, `tests/test_ux_phase6.py`, `tests/test_ux_phase7.py`, `tests/test_outcome_reconciliation.py` |
| Clean-Checkout Bootstrap Helper | `tests/_ci_bootstrap.py` |
