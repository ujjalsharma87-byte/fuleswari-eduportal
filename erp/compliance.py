"""Fuleswari EduPortal — Legal, Privacy, Consent, Retention, Accessibility & Risk Governance Framework."""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
import sqlite3
import time

from . import foundation as ef
from . import shiksha_integration as shiksha

MIGRATION_VERSION = "032_legal_privacy_governance"
CONSENT_VERSION = "1.0-draft"
COOKIE_CONSENT_VERSION = "1.0"

POLICY_STATUSES = ("DRAFT_PENDING_REVIEW", "UNDER_LEGAL_REVIEW", "APPROVED")
GRIEVANCE_CATEGORIES = (
    "PRIVACY",
    "DATA_CORRECTION",
    "CONSENT_WITHDRAWAL",
    "COPYRIGHT_REMOVAL",
    "ACCESSIBILITY",
    "GENERAL",
)
GRIEVANCE_STATUSES = ("OPEN", "IN_REVIEW", "RESOLVED", "CLOSED")

# Accurate register of browser cookies & localStorage keys actually observed in app.py / static/js/*.js
COOKIE_STORAGE_INVENTORY = [
    {
        "name": "sid",
        "storage_type": "HTTP Cookie (HttpOnly, SameSite=Strict, Path=/, Secure on HTTPS)",
        "category": "Essential / Strictly Necessary",
        "purpose": "Stores opaque cryptographic session token mapped to SHA-256 hash in server sessions table for authenticated portal access.",
        "duration": "Session TTL / sliding expiration (cleared on Sign Out)",
        "third_party": False,
        "essential": True,
    },
    {
        "name": "edtech-theme / edtech-appearance / erp_lang",
        "storage_type": "Browser localStorage (Client-only)",
        "category": "UI Preference",
        "purpose": "Remembers chosen EdTech palette, light/dark workspace preference, and English/Assamese bilingual toggle on the current browser.",
        "duration": "Persistent until cleared or disabled in Cookie & Storage Preferences",
        "third_party": False,
        "essential": False,
    },
    {
        "name": "edtech-sb-compact / edtech-sb-groups / *_anim",
        "storage_type": "Browser localStorage (Client-only)",
        "category": "Accessibility & Layout Preference",
        "purpose": "Stores sidebar collapse state and UI animation toggle (respecting reduced-motion preferences).",
        "duration": "Persistent until cleared by user",
        "third_party": False,
        "essential": False,
    },
    {
        "name": "tt-view / pz-diff / pz-pic",
        "storage_type": "Browser sessionStorage / localStorage (Client-only)",
        "category": "Functional UI State",
        "purpose": "Temporarily remembers active timetable view tab or offline educational puzzle difficulty; contains zero personal identifiers.",
        "duration": "Browser tab session / local state",
        "third_party": False,
        "essential": False,
    },
]

# Third-party services & external integrations register (audited strictly against codebase)
THIRD_PARTY_SERVICES_REGISTER = [
    {
        "service_id": "TP-01",
        "provider": "Google Fonts / External CDNs / Tracking Pixels",
        "status": "NOT USED (Blocked by CSP)",
        "purpose": "Strict offline Content-Security-Policy (script-src 'self'; font-src 'self' data:; style-src 'self' 'unsafe-inline') blocks all external CDNs, analytics pixels, and advertising trackers.",
        "data_collected": "None",
        "data_shared": "None",
        "service_url": "N/A (Enforced locally via 'self' CSP)",
        "review_notes": "Verified zero external script, font, map, or video iframe tags in static/index.html or static/js/*.",
    },
    {
        "service_id": "TP-02",
        "provider": "Assam Shiksha Setu / Official Teacher Registry API",
        "status": "OPTIONAL SERVER CONNECTOR (Default: Disabled / Admin Fallback)",
        "purpose": "Verifies teacher Employee ID during self-registration when SHIKSHA_PORTAL_API_BASE_URL & SHIKSHA_PORTAL_API_TOKEN are explicitly configured by School Authority.",
        "data_collected": "Reference/Teacher Name, DOB or Mobile (minimum lookup query only; never user portal passwords)",
        "data_shared": "Lookup query parameters over HTTPS when configured and user clicks 'Retrieve Employee ID'",
        "service_url": "Configured via server env SHIKSHA_PORTAL_API_BASE_URL (HTTPS required)",
        "review_notes": "Never scrapes portals; keeps teacher verification as Pending Admin Verification when unconfigured.",
    },
    {
        "service_id": "TP-03",
        "provider": "Google Gemini API / Local Ollama AI Assistant (eduportal_agent.py)",
        "status": "OPTIONAL AI ASSISTANT (Requires Server API Key)",
        "purpose": "Role-scoped conversational assistant answering school timetable/ERP queries using read-only permitted tools for authenticated users.",
        "data_collected": "Authenticated user question & scoped aggregate summary returned by role-safe tools",
        "data_shared": "Only when GEMINI_API_KEY is configured and an authenticated user initiates a query; falls back to local non-AI summary if unconfigured",
        "service_url": "https://aistudio.google.com/ (Google Generative Language API) or local http://localhost:11434/v1",
        "review_notes": "Audit log records query metadata without storing external prompt secrets; avoid pasting sensitive student PII into AI chat.",
    },
    {
        "service_id": "TP-04",
        "provider": "DocuSign E-Signature Workflow (Optional)",
        "status": "OPTIONAL ADMIN CONNECTOR (Requires Env Credentials)",
        "purpose": "Optional official timetable approval envelope integration restricted to Super Admin, Principal, Office, and Auditor roles.",
        "data_collected": "Timetable approval metadata & signer details when triggered by authorised officers",
        "data_shared": "Only when DOCUSIGN_ACCOUNT_ID, DOCUSIGN_BASE_URI, and DOCUSIGN_ACCESS_TOKEN are configured",
        "service_url": "Configured via server env DOCUSIGN_BASE_URI",
        "review_notes": "Disabled unless explicitly provisioned; contains zero student bulk records.",
    },
]

# Copyright & media asset register audited from static/ & inline SVGs
ASSET_COPYRIGHT_REGISTER = [
    {
        "asset_id": "AST-IMG-01",
        "path": "/logo.svg",
        "title": "Fuleswari Girls' HS School Crest Emblem",
        "asset_type": "Vector Logo (SVG)",
        "source_origin": "Fuleswari Girls' Higher Secondary School institutional emblem",
        "license_status": "School Institutional Property — Authorised Portal Use",
        "alt_text_standard": "Fuleswari Girls HS School Logo / Emblem",
        "notes": "Retain institutional copyright attribution; external reuse requires Principal authorisation.",
    },
    {
        "asset_id": "AST-IMG-02",
        "path": "/img/smart_owl_office_3d.jpg",
        "title": "Fuleswari Smart Owl Mascot (Office 3D Visual)",
        "asset_type": "Raster Artwork (JPEG)",
        "source_origin": "Portal-commissioned original mascot illustration for Fuleswari EduPortal",
        "license_status": "Original Project Asset — Pending Formal License Archive Confirmation",
        "alt_text_standard": "Fuleswari Smart Owl Mascot holding school tablet",
        "notes": "Do not redistribute externally without documented asset license confirmation.",
    },
    {
        "asset_id": "AST-SVG-03",
        "path": "/js/icons.js, /js/smart_owl.js, /js/game.js",
        "title": "Inline SVG UI Icons, Smart Owl Scenes & EduPuzzle Artwork",
        "asset_type": "Inline Vector Code (SVG)",
        "source_origin": "In-house portal SVG components & UI iconography",
        "license_status": "Project Source Artwork (Original / Standard Geometric UI Paths)",
        "alt_text_standard": "Decorative icons marked aria-hidden='true'; informative charts include .sr-only text summaries",
        "notes": "Served locally under strict 'self' CSP without third-party icon CDNs.",
    },
    {
        "asset_id": "AST-UPL-04",
        "path": "Private Server Vault (/api/erp/*/documents)",
        "title": "User-Uploaded Photos, Certificates, SMDC Minutes & Office Files",
        "asset_type": "Authenticated Vault Files (PDF/JPG/PNG/WebP)",
        "source_origin": "Uploaded by authorised school staff / registrars",
        "license_status": "Controlled School Records — Validated Magic-Byte Signatures & RBAC Access",
        "alt_text_standard": "Stored outside static web root; accessible only via permission-checked endpoints",
        "notes": "Subject to school copyright/privacy removal requests via Grievance Contact.",
    },
]

# Data minimisation & classification inventory across real ERP modules
DATA_MINIMISATION_INVENTORY = [
    {
        "module": "Students & Admissions",
        "table": "erp_student_profiles / erp_guardians",
        "fields": "full_name, dob, gender, roll_no, class/section, admission_date, parent/guardian name & contact",
        "optional_sensitive_fields": "religion (optional statutory), category (optional scheme), blood_group (optional), aadhaar_last4 (optional masked), apaar_id, samagra_id",
        "purpose": "Enrolment, attendance, examination registers, Transfer Certificates & statutory Assam/ASSEB reporting",
        "classification": "Child / Student PII & Confidential Academic Data",
        "authorized_roles": "super_admin, principal, academic, office, teacher (scoped), student/parent (own linked)",
        "retention": "Statutory permanent / extended school archive per Education Dept rules",
    },
    {
        "module": "Staff & Teacher Registration",
        "table": "erp_registration_requests / erp_staff_profiles / teachers",
        "fields": "full_name, mobile, email, employee_id, designation, department_subject, employment_status, username, password_hash",
        "optional_sensitive_fields": "dob (optional), gender (optional), address (optional), date_of_joining (optional), PAN/PRAN/Bank (masked & role-restricted)",
        "purpose": "Identity verification prior to account activation, timetable allocation, leave & service book administration",
        "classification": "Employee PII & Credential Data",
        "authorized_roles": "super_admin, principal, office (service view), teacher (own profile), auditor (read-only)",
        "retention": "Active service duration + post-retirement service book retention schedule",
    },
    {
        "module": "Attendance, Exams & Results",
        "table": "erp_student_attendance / erp_exams / erp_exam_marks / erp_asseb_marks",
        "fields": "section_id, student_id, att_date, status, subject marks, grades, correction audit trail",
        "optional_sensitive_fields": "Medical/leave remarks (strictly operational)",
        "purpose": "Daily attendance monitoring, ASSEB/board preparation, internal tabulation & verified report cards",
        "classification": "Academic Performance & Attendance Records",
        "authorized_roles": "super_admin, principal, academic, office, teacher (assigned classes), student/parent (own verified)",
        "retention": "Multi-year academic register archival; immutable correction audit",
    },
    {
        "module": "Authentication, Sessions & Audit",
        "table": "users / sessions / erp_audit_logs / erp_login_history",
        "fields": "username, password_hash (PBKDF2-SHA256), role, session token_hash, ip_address, user_agent, action audit",
        "optional_sensitive_fields": "mfa_secret (2FA TOTP encrypted/server-side only)",
        "purpose": "Access control, brute-force throttling, CSRF enforcement, non-repudiation & breach investigation",
        "classification": "Security & Authentication Metadata",
        "authorized_roles": "super_admin, principal, auditor (logs only; never hashes/tokens)",
        "retention": "Sessions auto-expire; Security Audit Logs retained for governance & CERT-In traceability",
    },
]

# Legal Applicability Matrix grounded strictly in Indian law & actual portal capabilities
LEGAL_APPLICABILITY_MATRIX = [
    {
        "law": "Digital Personal Data Protection Act, 2023 (DPDP Act)",
        "applicability": "Applicable to digital processing of student, parent, guardian, teacher, and staff personal data.",
        "functionality": "Student records, registration, consent capture, parent/guardian portal linking, data correction & breach governance.",
        "required_control": "Notice & purpose specification, verifiable non-bundled consent, guardian consent for children's digital features, data minimisation, security safeguards, grievance redressal.",
        "status": "TECHNICAL CONTROLS IMPLEMENTED — PENDING AUTHORITY POLICY APPROVAL",
        "evidence": "erp/compliance.py, erp_consent_records, masked Aadhaar/PAN, registration notice/consent, grievance workflow.",
        "responsible": "Principal / Designated Data Privacy Officer",
    },
    {
        "law": "Digital Personal Data Protection Rules, 2025 (Phased Commencement)",
        "applicability": "Operationalises consent notices, verifiable parental consent, reasonable security safeguards, retention limits, and breach intimation timelines as notified phases commence.",
        "functionality": "Consent receipts, data retention schedule, security backups, audit trails & breach SOP.",
        "required_control": "Clear consent notice, verifiable guardian link before parent portal access, retention configuration, audit logging & breach response readiness.",
        "status": "FRAMEWORK CONFIGURED — SUBJECT TO COMMENCEMENT & LEGAL REVIEW",
        "evidence": "erp_retention_policies, erp_student_guardians(is_verified), encrypted backup bundles, audit trail.",
        "responsible": "Principal / Super Administrator / Legal Counsel",
    },
    {
        "law": "Information Technology Act, 2000 & SPDI / Intermediary Rules (as applicable)",
        "applicability": "Reasonable security practices (Sec 43A principles / electronic records integrity) and credential protection.",
        "functionality": "PBKDF2 password hashing, TOTP 2FA, HttpOnly Strict cookies, CSRF protection, magic-byte upload checks & audit trail.",
        "required_control": "Access control, encryption/hashing, XSS/SQLi defence, audit trails & published privacy policy.",
        "status": "TECHNICAL CONTROLS VERIFIED BY SECURITY SUITES",
        "evidence": "tests/test_sec_phase2..7.py, CSP headers, parameterized SQL queries, vault storage.",
        "responsible": "Super Administrator / Principal",
    },
    {
        "law": "Rights of Persons with Disabilities Act, 2016 & GIGW / WCAG 2.2 AA",
        "applicability": "Target accessibility standard for educational portals and Indian government/public school digital interfaces (https://guidelines.india.gov.in/guidelines/).",
        "functionality": "All portal screens, keyboard navigation, skip links, screen-reader labels, alt text, reduced-motion, forms & data tables.",
        "required_control": "WCAG 2.2 AA contrast, keyboard-only operability, programmatic labels, accessible error/status announcements & Accessibility Statement.",
        "status": "CORE TARGETS IMPLEMENTED — MANUAL SCREEN-READER SIGN-OFF PENDING",
        "evidence": "static/index.html ARIA landmarks, ErpUiKit.bindAccessibleLabels, chart .sr-only summaries, test_ux_phase6.py.",
        "responsible": "UI Maintainer / Principal",
    },
    {
        "law": "Copyright Act, 1957",
        "applicability": "Applies to institutional emblems, portal code/artwork, syllabus uploads, photographs, and third-party media.",
        "functionality": "Asset attribution register, static media files, uploaded study materials & copyright removal request workflow.",
        "required_control": "Verified asset origins, attribution register & takedown/grievance channel.",
        "status": "ASSET REGISTER IMPLEMENTED — LICENSE DOCUMENTATION REVIEW PENDING",
        "evidence": "ASSET_COPYRIGHT_REGISTER, grievance COPYRIGHT_REMOVAL category & Copyright Policy page.",
        "responsible": "Principal / Authorised Media Custodian",
    },
    {
        "law": "Indian Contract Act, 1872 & Consumer Protection Act, 2019",
        "applicability": "Terms of Use governance (Contract Act); E-Commerce / Refund rules currently NON-APPLICABLE because no online payments or commercial subscriptions exist.",
        "functionality": "Terms of Use acceptance & Refund/Cancellation policy explicit non-payment disclosure.",
        "required_control": "Clear non-commercial Terms of Use & accurate Refund Policy conditional on future payment activation.",
        "status": "ACCURATELY SCOPED — NO ONLINE PAYMENTS ACTIVE",
        "evidence": "Zero payment gateway integrations in codebase; explicit Refund Policy disclosure.",
        "responsible": "Principal / Legal Counsel",
    },
    {
        "law": "CERT-In Directions (2022) & Assam Education / ASSEB Institutional Rules",
        "applicability": "Log retention, security incident reporting readiness, and official school admission/TC/PM POSHAN/ASSEB record preservation.",
        "functionality": "Centralised immutable audit logs, security login history, verified backups & statutory archival.",
        "required_control": "Synchronised server timestamps, log integrity, archival preservation instead of hard deletion of official student registers.",
        "status": "LOG & ARCHIVAL CONTROLS ACTIVE — OFFICER SOP REVIEW PENDING",
        "evidence": "erp_audit_logs, erp_login_history, erp_student_profiles soft-archival (is_archived).",
        "responsible": "Super Administrator / Principal",
    },
]

# Security & Legal Risk Register
RISK_REGISTER = [
    {
        "risk_id": "RISK-SEC-01",
        "category": "Data Security",
        "description": "Unauthorized access to student, staff, or exam records via privilege escalation or unauthenticated calls.",
        "severity": "HIGH",
        "likelihood": "LOW",
        "impact": "HIGH",
        "mitigation": "10-role RBAC permission matrix, SQLite/PG RLS binding, HttpOnly SameSite=Strict session cookies, MFA support & automated test_sec_phase2..7 suites.",
        "owner": "Super Administrator",
        "status": "MITIGATED (MONITORED)",
    },
    {
        "risk_id": "RISK-SEC-02",
        "category": "Data Security",
        "description": "Cross-site scripting (XSS), CSRF, or unsafe file upload malware in student/office document vaults.",
        "severity": "HIGH",
        "likelihood": "LOW",
        "impact": "HIGH",
        "mitigation": "Strict 'self' CSP disallowing inline scripts/handlers, X-Requested-With CSRF check, HTML escaping (esc()), and magic-byte signature validation outside web root.",
        "owner": "Super Administrator",
        "status": "MITIGATED (MONITORED)",
    },
    {
        "risk_id": "RISK-STU-01",
        "category": "Student Data",
        "description": "Unnecessary collection or exposure of sensitive child identifiers (Aadhaar, religion, parent phone numbers) in lists or exports.",
        "severity": "HIGH",
        "likelihood": "MEDIUM",
        "impact": "HIGH",
        "mitigation": "Aadhaar stored/displayed masked (last-4 only), Aadhaar/APAAR masked by role, clear (Optional) labels, purpose hints & Guardian Consent workflow.",
        "owner": "Principal / Office In-Charge",
        "status": "CONTROLLED — TRAINING REQUIRED",
    },
    {
        "risk_id": "RISK-APP-01",
        "category": "Application",
        "description": "Uncontrolled bulk imports or accidental loss/modification of verified marks & official student records.",
        "severity": "MEDIUM",
        "likelihood": "MEDIUM",
        "impact": "HIGH",
        "mitigation": "Two-step import preview+commit, timetable publish freeze locks, marks verification locking with audited corrections, encrypted full recovery bundles.",
        "owner": "Academic In-Charge / Principal",
        "status": "MITIGATED",
    },
    {
        "risk_id": "RISK-GOV-01",
        "category": "Governance",
        "description": "Published draft policies lack formal Principal sign-off or named Data Privacy / Grievance Officer contact details.",
        "severity": "MEDIUM",
        "likelihood": "HIGH",
        "impact": "MEDIUM",
        "mitigation": "Policies clearly display 'Draft — Pending School Authority & Legal Review' badge and provide admin UI inside Security & Governance to populate official Officer contact & approval.",
        "owner": "Principal / Management Committee",
        "status": "OPEN ACTION REQUIRED",
    },
    {
        "risk_id": "RISK-GOV-02",
        "category": "Governance",
        "description": "Unverified external backup restore drills or overdue cleanup of expired temporary tokens.",
        "severity": "MEDIUM",
        "likelihood": "MEDIUM",
        "impact": "MEDIUM",
        "mitigation": "Configurable retention schedules (erp_retention_policies), SHA-256 backup bundle verification & one-click expired session/rate-limit hygiene action.",
        "owner": "Super Administrator",
        "status": "CONTROLS READY — SCHEDULE DRILL",
    },
]

DEFAULT_RETENTION_POLICIES = [
    ("STUDENT_STATUTORY_RECORDS", "Student Admission Registers, TC & Academic Transcripts", "Preserved via Soft Archival (is_archived=1); never auto-deleted", 0, "Assam Education Dept / ASSEB Institutional Record Rules", "ARCHIVAL_ONLY"),
    ("EXAM_MARKS_RESULTS", "Examination Schedules, Tabulation & Verified Marksheets", "Locked & archived per Academic Session for long-term verification", 10, "ASSEB / School Examination Preservation Guidelines", "ARCHIVAL_ONLY"),
    ("ATTENDANCE_REGISTERS", "Daily Student & Staff Attendance Logs", "Retained per academic audit window before anonymised archival", 5, "School Administrative & Audit Requirements", "ARCHIVE_OR_ANONYMISE"),
    ("STAFF_SERVICE_RECORDS", "Teacher & Employee Profiles, Leaves & Service Book", "Duration of active employment plus statutory pension/audit archival", 10, "Assam Service Rules & School Records", "ARCHIVAL_ONLY"),
    ("REGISTRATION_REQUESTS", "Self-Registration Requests (Rejected / Stale Drafts)", "Rejected or abandoned applications eligible for review & pruning after 180 days (activated links kept)", 1, "DPDP Act Data Minimisation Principle", "REVIEW_AND_PURGE_NON_STATUTORY"),
    ("SECURITY_AUDIT_LOGS", "Security Audit Trail & Login History", "Immutable governance & incident investigation trace", 2, "CERT-In / IT Act Reasonable Security Practices", "EXPORT_AND_ROTATE"),
    ("EPHEMERAL_TOKENS", "Expired Login Sessions, Password Reset Tokens & Rate-Limit Buckets", "Auto-purged once expired; cleared immediately on logout", 0, "Security Hygiene & Storage Minimisation", "AUTO_PURGE_EXPIRED"),
    ("CONSENT_RECORDS", "User & Parent/Guardian Consent Receipts & Withdrawals", "Retained for accountability while processing continues plus audit window", 3, "DPDP Act Verifiable Consent Accountability", "RETAIN_WITH_AUDIT"),
]

DEFAULT_POLICY_DEFS = [
    ("privacy-policy", "Privacy Policy", "How personal information of students, parents, teachers, staff and applicants is collected, used, secured, and governed.", 1),
    ("terms-of-use", "Terms and Conditions / Terms of Use", "Acceptable use, authorised accounts, responsibilities, prohibited activities, availability and institutional governance.", 2),
    ("cookie-policy", "Cookie & Browser Storage Policy", "Transparent disclosure of the single HttpOnly session cookie (sid) and client UI preference keys — zero ad/tracking cookies.", 3),
    ("refund-cancellation", "Refund and Cancellation Policy", "Accurate payment capability disclosure (no online payments or paid subscriptions currently active) and future governance rules.", 4),
    ("user-consent-policy", "User Consent & Child Privacy Policy", "Specific, non-bundled purpose consent workflow and parent/guardian consent controls for minor students.", 5),
    ("data-collection-usage", "Data Collection, Minimisation & Retention Policy", "Purpose limitation, required vs optional fields, field classification inventory and archival/deletion rules.", 6),
    ("accessibility-statement", "Accessibility Statement (WCAG 2.2 AA & GIGW)", "Accessibility standards targeted, implemented assistive features, known limits and accessibility feedback channel.", 7),
    ("copyright-ip", "Copyright & Intellectual Property Policy", "Institutional logo/content ownership, original artwork attribution register and copyright takedown procedure.", 8),
    ("third-party-services", "Third-Party Services & Embedded Content Policy", "Strict 'self' CSP controls and complete register of optional server-side connectors (Shiksha, AI Assistant, DocuSign).", 9),
    ("information-security", "Information Security & Responsible Use Policy", "RBAC, MFA, encryption/hashing, audit logging, upload validation, backups and breach incident response procedure.", 10),
    ("disclaimer", "Portal Disclaimer", "Scope of institutional records, draft notice clarification, conditional availability and external link caution.", 11),
    ("grievance-contact", "Grievance Redressal & Data Privacy Contact", "Configurable school authority Grievance / Privacy Officer contact details and digital grievance submission.", 12),
]


def _default_grievance_config() -> dict:
    return {
        "institution_name": "Fuleswari Girls’ Higher Secondary School",
        "location": "Sivasagar, Assam, India (Established 1915)",
        "portal_name": "Fuleswari EduPortal",
        "privacy_officer_name": "[To be designated by Principal / School Authority]",
        "privacy_officer_designation": "[Designated Data Privacy / Grievance Officer — Pending Confirmation]",
        "grievance_email": "[Official Grievance Email — Configure in Legal & Governance Settings]",
        "grievance_phone": "[Official Office Phone — Configure in Legal & Governance Settings]",
        "office_address": "Fuleswari Girls’ HS School Campus, Sivasagar, Assam, India [Verify PIN & Office Room]",
        "configured_by_authority": False,
        "online_payments_enabled": False,
        "updated_at": "",
    }


def _policy_sections_for(slug: str, cfg: dict) -> list[dict]:
    inst = cfg["institution_name"]
    loc = cfg["location"]
    officer = cfg["privacy_officer_name"]
    g_email = cfg["grievance_email"]
    g_phone = cfg["grievance_phone"]
    addr = cfg["office_address"]

    if slug == "privacy-policy":
        return [
            {"heading": "1. Organisation Responsible for Data Processing", "body": f"{inst} ({loc}) administers Fuleswari EduPortal for internal school administration, academic timetabling, attendance, examinations, PM POSHAN, library operations, and authorised communication. Official Data Privacy / Grievance Officer: {officer} ({g_email})."},
            {"heading": "2. Categories of Personal Information Collected", "body": "Only categories required for school operations are collected across authorised modules: (a) Student & Admission records (name, date of birth, admission/registration number, class/section, attendance, examination marks, optional category/religion/masked Aadhaar last-4 only where statutorily needed); (b) Parent/Guardian details (name, relationship, verified phone/portal link); (c) Teacher & Staff records (name, employee ID, designation, subjects, attendance, leaves, service records); (d) Authentication & Technical logs (username, salted PBKDF2 password hash, session token hash, IP address, user-agent, audit events); and (e) Uploaded school documents stored in the private server vault."},
            {"heading": "3. Purpose & Legal / Institutional Basis", "body": "Personal data is processed strictly for academic instruction, timetable planning, attendance tracking, examinations & ASSEB preparation, PM POSHAN beneficiary reporting, staff administration, statutory institutional registers, security auditing, and authorised parent/teacher communication — under applicable school administrative mandates, public education requirements, and specific user/guardian consent where applicable."},
            {"heading": "4. Student & Child Privacy", "body": "Because this school ERP maintains records of minor students, no student data is used for advertising, commercial profiling, or behavioural tracking. Direct Student/Parent Portal access requires explicit verified account linking by authorised administration, and digital consent features capture Parent/Guardian authorisation separately."},
            {"heading": "5. Data Storage, Security Safeguards & Sharing", "body": "Records reside in the portal database and private non-web-root file vault protected by 10-role RBAC permissions, HttpOnly SameSite=Strict session cookies, CSRF request checks, masked display of high-risk identifiers (e.g., Aadhaar last 4 digits), and SHA-256 checksummed encrypted recovery bundles. Data is never sold; sharing occurs only with authorised school personnel, education boards/government schemes when officially mandated, or configured optional connectors (see Third-Party Services Register). Absolute security cannot be guaranteed over any network system, and security incidents are handled under institutional breach escalation procedures."},
            {"heading": "6. Retention, Correction, Consent Withdrawal & Breach Response", "body": "Official academic/admission registers are preserved via archival in accordance with school/Assam education rules rather than arbitrary deletion, while temporary sessions and eligible stale drafts follow configured retention limits. Users and parents/guardians may request data correction, withdrawal of optional consent, or raise privacy grievances via the Grievance Redressal channel."},
            {"heading": "7. Policy Revisions & Contact", "body": f"Policy revisions record version number, date, and authority review status. Privacy & Data Correction Contact: {officer}, {g_email}, {g_phone}, {addr}."},
        ]
    if slug == "terms-of-use":
        return [
            {"heading": "1. Institutional & Educational Purpose", "body": f"Fuleswari EduPortal is an internal school management and educational ERP operated for {inst} ({loc}). Access is strictly restricted to authorised Principal, Academic In-Charge, Office Staff, Teachers, Librarians, PM POSHAN coordinators, Students, Parents/Guardians, Auditors, and System Administrators."},
            {"heading": "2. Account Security & User Responsibilities", "body": "Users must safeguard login passwords and 2FA authenticators, provide accurate official information, use accounts solely for their assigned role, and immediately report suspected compromise. Credential sharing or attempting to access records outside one's assigned role is strictly prohibited."},
            {"heading": "3. Prohibited Activities", "body": "Users must not attempt unauthorised API calls, bypass role/office-role selection controls, scrape or bulk-download records without authorisation, upload malicious or infringing files, alter marks/attendance outside audited workflows, or misuse student/staff personal contact details."},
            {"heading": "4. Service Availability, Suspension & Termination", "body": "Scheduled maintenance, database backups, and academic-session transitions may temporarily pause access. Administrators may suspend or deactivate accounts upon staff transfer, student graduation/TC issuance, policy breach, or security concern."},
            {"heading": "5. Intellectual Property, Third-Party Connectors & Liability", "body": "School emblems, official circulars, and portal code remain institutional/project property subject to applicable copyright law. Optional server-side connectors are governed by institutional authorisation. Subject to applicable Indian law, the school provides this ERP on an institutional administrative basis without commercial marketplace warranties."},
            {"heading": "6. Governing Framework & Revisions", "body": f"These Terms are framed for institutional review in Assam, India, subject to formal School Authority & Legal Counsel approval. Updates carry a version and change note. Contact: {officer} ({g_email})."},
        ]
    if slug == "cookie-policy":
        return [
            {"heading": "1. Summary of Actual Cookies & Browser Storage Used", "body": "An audit of the EduPortal codebase confirms that ONLY one HTTP cookie ('sid') is issued by the server, strictly necessary for authenticated login sessions. No advertising cookies, social tracking cookies, or third-party analytics cookies exist."},
            {"heading": "2. Essential Session Cookie ('sid')", "body": "Cookie 'sid' is configured with Path=/, HttpOnly, SameSite=Strict (and Secure on HTTPS). It carries an opaque random session token verified against a SHA-256 hash in the server sessions table and expires automatically on sign-out or session timeout."},
            {"heading": "3. Local Browser Preference Storage (Non-Tracking)", "body": "The portal stores optional interface preferences in browser localStorage/sessionStorage (selected EdTech colour palette, light/dark appearance, English/Assamese language toggle, sidebar compact state, and reduced animation toggles). None of these keys contain analytics IDs or share data externally."},
            {"heading": "4. Managing Preferences", "body": "Because no non-essential analytics or advertising cookies are active, the portal avoids intrusive blocking popups while providing a transparent 'Cookie & Privacy Preferences' control in the footer where users can review every storage key and enable or reject optional UI preference persistence equally."},
        ]
    if slug == "refund-cancellation":
        return [
            {"heading": "1. Current Payment & Refund Applicability Statement", "body": "This portal currently does not process online payments or paid subscriptions. Therefore, refund and cancellation provisions are not applicable to the current services."},
            {"heading": "2. Internal Financial Accounting Scope", "body": "Existing Finance & Accounts registers inside Office Administration track internal school grants, cash/bank vouchers, and PM POSHAN funds for institutional accounting only; they do not accept online card/UPI/netbanking checkouts from students or parents."},
            {"heading": "3. Future Payment Governance Readiness", "body": "If online school fee collection is officially introduced in a future approved update, the competent School Authority must approve and publish configurable payment purpose, confirmation receipt rules, cancellation window, refund eligibility criteria, processing timeline, transaction reference tracking, and grievance contact prior to activation."},
        ]
    if slug == "user-consent-policy":
        return [
            {"heading": "1. Principle of Specific, Informed & Non-Bundled Consent", "body": "Where consent is the basis for processing (such as self-registration requests or optional student/guardian digital portal features), consent checkboxes are never pre-checked, never bundled with unrelated processing, and display visible links to the Privacy Policy and Terms of Use."},
            {"heading": "2. Verifiable Consent Records", "body": "Each granted consent is recorded in the backend erp_consent_records table with purpose code, policy/consent version, timestamp, user or registration request reference, and network source audit metadata."},
            {"heading": "3. Children & Parent/Guardian Authorisation", "body": "For students below legal majority, student self-consent is not treated as sufficient for digital portal processing. Parent/Guardian verification and explicit guardian consent records (with guardian name and relationship) are supported before enabling optional portal interactions, without making non-essential consent a barrier to core school admission or classroom education."},
            {"heading": "4. Withdrawal of Consent", "body": "Authenticated users and verified parents/guardians can review and withdraw optional consents inside their Privacy & Consent panel; withdrawal is logged immediately and stops non-statutory optional processing without deleting legally required school attendance or examination registers."},
        ]
    if slug == "data-collection-usage":
        return [
            {"heading": "1. Data Minimisation Principle", "body": "Fuleswari EduPortal enforces the principle: COLLECT ONLY THE DATA NECESSARY FOR THE SPECIFIC PURPOSE. Student data is never used for commercial profiling, marketing, or behavioural advertising, and sensitive PII is excluded from URLs, unauthenticated pages, and dispatch logs."},
            {"heading": "2. Required vs Optional & Sensitive Identifiers", "body": "Mandatory fields are explicitly marked (*), while optional fields remain genuinely optional. Sensitive fields such as Aadhaar (masked last-4 only), Religion, Category, or Staff PAN/Bank details carry explicit purpose explanations and role-restricted masking; unverified high-risk identifiers should only be recorded when specifically required by an official Assam/Government scheme or examination rule."},
            {"heading": "3. Data Inventory & Configurable Retention", "body": "A live Data Inventory and configurable Retention Schedule inside the Legal & Governance Center document exact fields, classifications, authorised roles, retention durations, and archival-vs-deletion rules for every module."},
        ]
    if slug == "accessibility-statement":
        return [
            {"heading": "1. Target Standard", "body": "Fuleswari EduPortal targets WCAG 2.2 Level AA accessibility and considers applicable Indian Rights of Persons with Disabilities Act, 2016 and Guidelines for Indian Government Websites (https://guidelines.india.gov.in/guidelines/) principles."},
            {"heading": "2. Accessibility Features Implemented", "body": "Implemented features include: skip-to-content link, semantic landmarks (nav/main/header/footer/dialog), visible high-contrast keyboard focus rings, Escape/Tab modal focus return, programmatic form label binding, clear inline validation errors, screen-reader summaries for visual charts, descriptive button/icon labels, bilingual English/Assamese support, reduced-motion toggles (prefers-reduced-motion), and mobile responsive reflow."},
            {"heading": "3. Ongoing Verification & Feedback", "body": f"Manual assistive-technology screen-reader and colour-contrast verification across custom views remains an ongoing review item. Report accessibility barriers or request accessible formats via Grievance Contact ({g_email})."},
        ]
    if slug == "copyright-ip":
        return [
            {"heading": "1. Institutional & Software Intellectual Property", "body": f"Official emblems, crests, school notices, and curated administrative documents belong to {inst}. Portal application assets are inventoried in the Copyright & Asset Attribution Register."},
            {"heading": "2. Verified Licensing & User Uploads", "body": "No unverified third-party stock images or scraped content from external school websites are bundled. User-uploaded photographs, certificates, and documents must be legally authorised by the uploader and are kept inside private RBAC-protected server storage."},
            {"heading": "3. Content Removal / Copyright Grievance Workflow", "body": f"Rightsholders or guardians requesting removal of unauthorised media or photographs may submit a 'Copyright / Image Removal' ticket through the Legal & Compliance Centre or contact {officer} ({g_email})."},
        ]
    if slug == "third-party-services":
        return [
            {"heading": "1. Zero Embedded Trackers or Ad Scripts", "body": "An audit confirms the portal loads zero Google Fonts, Google Maps iframes, YouTube embeds, social widgets, analytics beacons, or advertising networks. Strict HTTP Content-Security-Policy enforces script-src 'self' and connect-src 'self'."},
            {"heading": "2. Optional Server-Side Integrations Only", "body": "The only external API integrations in codebase are optional environment-configured server connectors: (1) Official Shiksha Portal Teacher Registry lookup (HTTPS REST, disabled by default with Admin Fallback); (2) Optional Google Gemini / Local Ollama AI assistant (role-scoped read-only tools); and (3) Optional DocuSign approval workflow (Admin/Office only). See the Third-Party Services Register tab for complete details."},
        ]
    if slug == "information-security":
        return [
            {"heading": "1. Technical Safeguards Implemented", "body": "The portal enforces PBKDF2-SHA256 salted password hashing, login brute-force throttling, optional TOTP 2FA, HttpOnly SameSite=Strict session cookies, CSRF header validation, parameterized SQL queries, file upload magic-byte verification outside web root, centralized immutable audit logging, and SHA-256 encrypted recovery bundles."},
            {"heading": "2. Acceptable Security Conduct & Incident Response", "body": "Users must lock unattended terminals, avoid downloading sensitive student reports onto shared public computers, and report suspected data exposure immediately. Incident response follows: (1) Containment & session revocation; (2) Audit trail inspection; (3) Encrypted backup integrity verification; (4) Authority assessment & statutory notification under applicable Indian timelines."},
        ]
    if slug == "disclaimer":
        return [
            {"heading": "1. Official Administrative Use & Review Status", "body": f"Information displayed inside Fuleswari EduPortal reflects records entered by authorised staff of {inst}. Generated timetables, marksheets, or registers marked 'DRAFT' remain unofficial until approved and published by the competent School Authority."},
            {"heading": "2. Legal Review Clarification", "body": "Policy texts whose status reads 'Draft — Pending School Authority & Legal Counsel Review' are structured operational templates grounded in actual portal behaviour and require formal review, completion of officer details, and approval by School Authority / legal counsel."},
        ]
    return [  # grievance-contact
        {"heading": "1. Designated Privacy & Grievance Contact", "body": f"Institution: {inst} ({loc}).\nDesignated Officer: {officer} — {cfg['privacy_officer_designation']}.\nOfficial Email: {g_email}\nOfficial Phone: {g_phone}\nOffice Address: {addr}"},
        {"heading": "2. Issues Handled", "body": "Use the Grievance Redressal submission form below for: (a) Personal data access or correction requests; (b) Withdrawal of optional consent; (c) Accessibility assistance or barrier reports; (d) Copyright or unauthorised image/document removal; and (e) Privacy or data security concerns."},
    ]


def ensure_compliance_schema(conn: sqlite3.Connection) -> None:
    """Apply idempotent migration 032_legal_privacy_governance."""
    ef.ensure_erp_foundation(conn)
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS erp_legal_policies (
            slug TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            summary TEXT DEFAULT '',
            version TEXT NOT NULL DEFAULT '1.0-draft',
            effective_date TEXT DEFAULT '',
            last_updated TEXT DEFAULT CURRENT_TIMESTAMP,
            review_status TEXT NOT NULL DEFAULT 'DRAFT_PENDING_REVIEW' CHECK (
                review_status IN ('DRAFT_PENDING_REVIEW','UNDER_LEGAL_REVIEW','APPROVED')
            ),
            approved_by TEXT DEFAULT '',
            approved_at TEXT DEFAULT '',
            change_history_json TEXT NOT NULL DEFAULT '[]',
            sort_order INTEGER NOT NULL DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS erp_consent_records (
            id INTEGER PRIMARY KEY,
            subject_type TEXT NOT NULL CHECK (subject_type IN ('USER','REGISTRATION','STUDENT_GUARDIAN','VISITOR')),
            subject_ref TEXT NOT NULL,
            user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            student_id INTEGER,
            guardian_name TEXT DEFAULT '',
            guardian_relation TEXT DEFAULT '',
            purpose_code TEXT NOT NULL,
            purpose_label TEXT NOT NULL,
            consent_version TEXT NOT NULL DEFAULT '1.0-draft',
            consent_text TEXT NOT NULL,
            accepted INTEGER NOT NULL DEFAULT 1 CHECK (accepted IN (0,1)),
            granted_at TEXT DEFAULT CURRENT_TIMESTAMP,
            withdrawn_at TEXT DEFAULT '',
            withdrawal_reason TEXT DEFAULT '',
            actor_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            ip_address TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE INDEX IF NOT EXISTS idx_consent_subject ON erp_consent_records(subject_type, subject_ref, purpose_code);
        CREATE INDEX IF NOT EXISTS idx_consent_user ON erp_consent_records(user_id);
        CREATE INDEX IF NOT EXISTS idx_consent_student ON erp_consent_records(student_id);

        CREATE TABLE IF NOT EXISTS erp_cookie_preferences (
            id INTEGER PRIMARY KEY,
            visitor_key TEXT NOT NULL UNIQUE,
            user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            essential_accepted INTEGER NOT NULL DEFAULT 1 CHECK (essential_accepted = 1),
            preferences_accepted INTEGER NOT NULL DEFAULT 1 CHECK (preferences_accepted IN (0,1)),
            analytics_accepted INTEGER NOT NULL DEFAULT 0 CHECK (analytics_accepted IN (0,1)),
            external_embeds_accepted INTEGER NOT NULL DEFAULT 0 CHECK (external_embeds_accepted IN (0,1)),
            consent_version TEXT NOT NULL DEFAULT '1.0',
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            ip_address TEXT DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS erp_retention_policies (
            category_code TEXT PRIMARY KEY,
            category_label TEXT NOT NULL,
            retention_rule TEXT NOT NULL,
            retention_years INTEGER NOT NULL DEFAULT 0,
            statutory_basis TEXT NOT NULL,
            deletion_method TEXT NOT NULL,
            review_status TEXT NOT NULL DEFAULT 'PENDING_AUTHORITY_REVIEW',
            updated_by TEXT DEFAULT '',
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS erp_grievance_requests (
            id INTEGER PRIMARY KEY,
            ticket_no TEXT NOT NULL UNIQUE,
            requester_name TEXT NOT NULL,
            requester_role TEXT DEFAULT 'Visitor',
            contact_info TEXT NOT NULL,
            category TEXT NOT NULL CHECK (category IN (
                'PRIVACY','DATA_CORRECTION','CONSENT_WITHDRAWAL','COPYRIGHT_REMOVAL','ACCESSIBILITY','GENERAL'
            )),
            details TEXT NOT NULL,
            asset_ref TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN','IN_REVIEW','RESOLVED','CLOSED')),
            resolution_notes TEXT DEFAULT '',
            handled_by TEXT DEFAULT '',
            user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS erp_compliance_rate_limits (
            bucket_key TEXT PRIMARY KEY,
            hits_json TEXT NOT NULL DEFAULT '[]',
            updated_at INTEGER NOT NULL
        );
        """
    )

    cfg_row = conn.execute("SELECT value FROM settings WHERE key='compliance_grievance_config'").fetchone()
    if not cfg_row:
        conn.execute(
            "INSERT INTO settings (key, value) VALUES ('compliance_grievance_config', ?)",
            (json.dumps(_default_grievance_config()),),
        )

    today = datetime.date.today().isoformat()
    for slug, title, summary, sort_ord in DEFAULT_POLICY_DEFS:
        conn.execute(
            """INSERT OR IGNORE INTO erp_legal_policies
               (slug, title, summary, version, effective_date, last_updated, review_status, change_history_json, sort_order)
               VALUES (?, ?, ?, '1.0-draft', '', ?, 'DRAFT_PENDING_REVIEW', ?, ?)""",
            (
                slug,
                title,
                summary,
                today,
                json.dumps([{"version": "1.0-draft", "date": today, "note": "Initial draft compiled from codebase audit; awaiting school authority & legal counsel review."}]),
                sort_ord,
            ),
        )

    for code, label, rule, yrs, basis, method in DEFAULT_RETENTION_POLICIES:
        conn.execute(
            """INSERT OR IGNORE INTO erp_retention_policies
               (category_code, category_label, retention_rule, retention_years, statutory_basis, deletion_method)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (code, label, rule, yrs, basis, method),
        )

    if not conn.execute("SELECT 1 FROM schema_migrations WHERE version=?", (MIGRATION_VERSION,)).fetchone():
        conn.execute("INSERT INTO schema_migrations (version) VALUES (?)", (MIGRATION_VERSION,))


def get_grievance_config(conn: sqlite3.Connection) -> dict:
    ensure_compliance_schema(conn)
    base = _default_grievance_config()
    row = conn.execute("SELECT value FROM settings WHERE key='compliance_grievance_config'").fetchone()
    if row and row["value"]:
        try:
            loaded = json.loads(row["value"])
            if isinstance(loaded, dict):
                base.update(loaded)
        except Exception:
            pass
    school_row = conn.execute("SELECT value FROM settings WHERE key='school_name'").fetchone()
    if school_row and school_row["value"]:
        base["portal_school_name"] = school_row["value"]
    else:
        base["portal_school_name"] = base["institution_name"]
    return base


def update_grievance_config(conn: sqlite3.Connection, body: dict, user: dict, *, ip: str = "") -> dict:
    ensure_compliance_schema(conn)
    cur = get_grievance_config(conn)
    for k in (
        "institution_name",
        "location",
        "privacy_officer_name",
        "privacy_officer_designation",
        "grievance_email",
        "grievance_phone",
        "office_address",
    ):
        if k in body and body[k] is not None:
            val = str(body[k]).strip()
            if val:
                cur[k] = val[:240]
    if "online_payments_enabled" in body:
        cur["online_payments_enabled"] = bool(body["online_payments_enabled"])
    cur["configured_by_authority"] = not cur["privacy_officer_name"].startswith("[") and not cur["grievance_email"].startswith("[")
    cur["updated_at"] = datetime.datetime.now().isoformat(timespec="seconds")
    conn.execute(
        "INSERT INTO settings (key, value) VALUES ('compliance_grievance_config', ?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (json.dumps(cur),),
    )
    ef.log_audit(
        conn,
        user=user,
        module_code="security",
        action="UPDATE_GRIEVANCE_CONTACT",
        entity_type="settings",
        entity_id="compliance_grievance_config",
        summary="Updated legal & data privacy grievance contact configuration",
        after={"officer": cur["privacy_officer_name"], "configured": cur["configured_by_authority"]},
        ip=ip,
    )
    return cur


def get_policy_centre_payload(conn: sqlite3.Connection) -> dict:
    ensure_compliance_schema(conn)
    cfg = get_grievance_config(conn)
    rows = [dict(r) for r in conn.execute("SELECT * FROM erp_legal_policies ORDER BY sort_order ASC").fetchall()]
    for r in rows:
        try:
            r["change_history"] = json.loads(r.pop("change_history_json", "[]") or "[]")
        except Exception:
            r["change_history"] = []
        r["sections"] = _policy_sections_for(r["slug"], cfg)
        r["review_status_label"] = {
            "DRAFT_PENDING_REVIEW": "Draft — Pending School Authority & Legal Review",
            "UNDER_LEGAL_REVIEW": "Under Legal / Authority Review",
            "APPROVED": "Approved by Competent School Authority",
        }.get(r["review_status"], r["review_status"])

    return {
        "config": cfg,
        "policies": rows,
        "cookies_and_storage": COOKIE_STORAGE_INVENTORY,
        "third_party_services": THIRD_PARTY_SERVICES_REGISTER,
        "asset_register": ASSET_COPYRIGHT_REGISTER,
        "data_inventory": DATA_MINIMISATION_INVENTORY,
        "accessibility_target": {
            "standard": "WCAG 2.2 Level AA",
            "india_guidance": "https://guidelines.india.gov.in/guidelines/",
            "statement_slug": "accessibility-statement",
        },
        "online_payments_active": bool(cfg.get("online_payments_enabled")),
    }


def get_single_policy(conn: sqlite3.Connection, slug: str) -> dict | None:
    centre = get_policy_centre_payload(conn)
    for p in centre["policies"]:
        if p["slug"] == slug:
            return {"policy": p, "config": centre["config"]}
    return None


def update_policy_status(conn: sqlite3.Connection, slug: str, body: dict, user: dict, *, ip: str = "") -> dict:
    ensure_compliance_schema(conn)
    row = conn.execute("SELECT * FROM erp_legal_policies WHERE slug=?", (slug,)).fetchone()
    if not row:
        raise LookupError(f"Policy '{slug}' not found.")
    review_status = str(body.get("review_status") or row["review_status"]).strip().upper()
    if review_status not in POLICY_STATUSES:
        raise ValueError(f"review_status must be one of {POLICY_STATUSES}.")
    version = str(body.get("version") or row["version"]).strip()[:32] or row["version"]
    effective_date = str(body.get("effective_date") if body.get("effective_date") is not None else row["effective_date"]).strip()[:32]
    note = str(body.get("change_note") or "").strip()[:300]
    today = datetime.date.today().isoformat()
    try:
        hist = json.loads(row["change_history_json"] or "[]")
    except Exception:
        hist = []
    if note or version != row["version"] or review_status != row["review_status"]:
        hist.insert(0, {
            "version": version,
            "date": today,
            "status": review_status,
            "by": user.get("username", ""),
            "note": note or f"Updated status to {review_status}",
        })
    approved_by = user.get("full_name") or user.get("username") if review_status == "APPROVED" else row["approved_by"]
    approved_at = today if review_status == "APPROVED" else row["approved_at"]
    conn.execute(
        """UPDATE erp_legal_policies
           SET version=?, effective_date=?, last_updated=?, review_status=?, approved_by=?, approved_at=?, change_history_json=?
           WHERE slug=?""",
        (version, effective_date, today, review_status, approved_by or "", approved_at or "", json.dumps(hist[:25]), slug),
    )
    ef.log_audit(
        conn,
        user=user,
        module_code="security",
        action="UPDATE_POLICY_STATUS",
        entity_type="erp_legal_policies",
        entity_id=slug,
        summary=f"Policy '{slug}' updated to {review_status} ({version})",
        after={"version": version, "review_status": review_status, "effective_date": effective_date},
        ip=ip,
    )
    return get_single_policy(conn, slug)["policy"]


def record_consent(
    conn: sqlite3.Connection,
    *,
    subject_type: str,
    subject_ref: str,
    purpose_code: str,
    purpose_label: str,
    consent_text: str,
    accepted: bool = True,
    consent_version: str = CONSENT_VERSION,
    user_id: int | None = None,
    student_id: int | None = None,
    guardian_name: str = "",
    guardian_relation: str = "",
    actor_user: dict | None = None,
    ip: str = "",
) -> dict:
    ensure_compliance_schema(conn)
    st = str(subject_type or "USER").strip().upper()
    if st not in ("USER", "REGISTRATION", "STUDENT_GUARDIAN", "VISITOR"):
        raise ValueError("Invalid consent subject_type.")
    sref = str(subject_ref or "").strip()[:120]
    pcode = str(purpose_code or "").strip()[:80]
    plbl = str(purpose_label or pcode).strip()[:180]
    ctext = str(consent_text or "").strip()[:1000]
    if not sref or not pcode or not ctext:
        raise ValueError("Consent requires subject_ref, purpose_code, and consent_text.")
    cur = conn.execute(
        """INSERT INTO erp_consent_records
           (subject_type, subject_ref, user_id, student_id, guardian_name, guardian_relation,
            purpose_code, purpose_label, consent_version, consent_text, accepted, actor_user_id, ip_address)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            st, sref, user_id, student_id,
            str(guardian_name or "").strip()[:120],
            str(guardian_relation or "").strip()[:60],
            pcode, plbl, str(consent_version or CONSENT_VERSION)[:32], ctext,
            1 if accepted else 0,
            actor_user["id"] if actor_user and actor_user.get("id") else None,
            str(ip or "")[:64],
        ),
    )
    row = dict(conn.execute("SELECT * FROM erp_consent_records WHERE id=?", (cur.lastrowid,)).fetchone())
    if actor_user:
        ef.log_audit(
            conn,
            user=actor_user,
            module_code="security",
            action="CONSENT_RECORDED",
            entity_type="erp_consent_records",
            entity_id=str(cur.lastrowid),
            summary=f"Consent recorded ({pcode} · {st})",
            after={"purpose_code": pcode, "accepted": bool(accepted), "version": row["consent_version"]},
            ip=ip,
        )
    return row


def withdraw_consent(conn: sqlite3.Connection, consent_id: int, user: dict, *, reason: str = "", ip: str = "") -> dict:
    ensure_compliance_schema(conn)
    row = conn.execute("SELECT * FROM erp_consent_records WHERE id=?", (int(consent_id),)).fetchone()
    if not row:
        raise LookupError("Consent record not found.")
    is_admin = user.get("role") in ("super_admin", "principal")
    owns = (row["user_id"] and int(row["user_id"]) == int(user.get("id") or -1)) or (
        row["actor_user_id"] and int(row["actor_user_id"]) == int(user.get("id") or -1)
    )
    if not (is_admin or owns):
        raise PermissionError("You can only withdraw your own consent records.")
    ts = datetime.datetime.now().isoformat(timespec="seconds")
    conn.execute(
        "UPDATE erp_consent_records SET accepted=0, withdrawn_at=?, withdrawal_reason=? WHERE id=?",
        (ts, str(reason or "Withdrawn by user / guardian")[:240], int(consent_id)),
    )
    ef.log_audit(
        conn,
        user=user,
        module_code="security",
        action="CONSENT_WITHDRAWN",
        entity_type="erp_consent_records",
        entity_id=str(consent_id),
        summary=f"Withdrew consent #{consent_id} ({row['purpose_code']})",
        after={"withdrawn_at": ts},
        ip=ip,
    )
    return dict(conn.execute("SELECT * FROM erp_consent_records WHERE id=?", (int(consent_id),)).fetchone())


def list_user_consents(conn: sqlite3.Connection, user: dict) -> list[dict]:
    ensure_compliance_schema(conn)
    uid = int(user.get("id") or 0)
    rows = conn.execute(
        "SELECT * FROM erp_consent_records WHERE user_id=? OR actor_user_id=? ORDER BY id DESC LIMIT 100",
        (uid, uid),
    ).fetchall()
    return [dict(r) for r in rows]


def _check_compliance_rate_limit(conn: sqlite3.Connection, bucket: str, ip: str, *, limit: int = 30, window: int = 300) -> None:
    now = int(time.time())
    key = f"{bucket}:{ip or 'local'}"
    row = conn.execute("SELECT hits_json FROM erp_compliance_rate_limits WHERE bucket_key=?", (key,)).fetchone()
    hits = []
    if row and row["hits_json"]:
        try:
            hits = [int(x) for x in json.loads(row["hits_json"]) if now - int(x) < window]
        except Exception:
            hits = []
    if len(hits) >= limit:
        raise ValueError("Too many requests submitted briefly. Please wait a few minutes and try again.")
    hits.append(now)
    conn.execute(
        "INSERT INTO erp_compliance_rate_limits (bucket_key, hits_json, updated_at) VALUES (?, ?, ?) "
        "ON CONFLICT(bucket_key) DO UPDATE SET hits_json=excluded.hits_json, updated_at=excluded.updated_at",
        (key, json.dumps(hits[-limit:]), now),
    )


def save_cookie_preferences(conn: sqlite3.Connection, body: dict, *, user: dict | None = None, ip: str = "") -> dict:
    ensure_compliance_schema(conn)
    _check_compliance_rate_limit(conn, "cookie_prefs", ip, limit=60, window=300)
    raw_key = str(body.get("visitor_key") or "").strip()
    if user and user.get("id"):
        vkey = f"user:{user['id']}"
    elif raw_key and len(raw_key) >= 6:
        vkey = "vis:" + hashlib.sha256(raw_key.encode("utf-8")).hexdigest()[:32]
    else:
        vkey = "ip:" + hashlib.sha256((ip or "anon").encode("utf-8")).hexdigest()[:24]
    prefs_ok = 1 if body.get("preferences_accepted", True) else 0
    embeds_ok = 1 if body.get("external_embeds_accepted", False) else 0
    analytics_ok = 0  # Portal enforces zero tracking analytics cookies
    ts = datetime.datetime.now().isoformat(timespec="seconds")
    conn.execute(
        """INSERT INTO erp_cookie_preferences
           (visitor_key, user_id, essential_accepted, preferences_accepted, analytics_accepted, external_embeds_accepted, consent_version, updated_at, ip_address)
           VALUES (?, ?, 1, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(visitor_key) DO UPDATE SET
             user_id=COALESCE(excluded.user_id, erp_cookie_preferences.user_id),
             preferences_accepted=excluded.preferences_accepted,
             analytics_accepted=excluded.analytics_accepted,
             external_embeds_accepted=excluded.external_embeds_accepted,
             consent_version=excluded.consent_version,
             updated_at=excluded.updated_at,
             ip_address=excluded.ip_address""",
        (vkey, user["id"] if user and user.get("id") else None, prefs_ok, analytics_ok, embeds_ok, COOKIE_CONSENT_VERSION, ts, str(ip or "")[:64]),
    )
    row = dict(conn.execute("SELECT * FROM erp_cookie_preferences WHERE visitor_key=?", (vkey,)).fetchone())
    return {
        "ok": True,
        "essential_accepted": True,
        "preferences_accepted": bool(row["preferences_accepted"]),
        "analytics_accepted": False,
        "external_embeds_accepted": bool(row["external_embeds_accepted"]),
        "consent_version": row["consent_version"],
        "updated_at": row["updated_at"],
    }


def _next_grievance_ticket(conn: sqlite3.Connection) -> str:
    yr = datetime.date.today().year
    prefix = f"GRV-{yr}-"
    row = conn.execute(
        "SELECT MAX(CAST(substr(ticket_no, ?) AS INTEGER)) FROM erp_grievance_requests WHERE ticket_no LIKE ?",
        (len(prefix) + 1, prefix + "%"),
    ).fetchone()
    seq = int(row[0] or 0) + 1
    return f"{prefix}{seq:04d}"


def submit_grievance_request(conn: sqlite3.Connection, body: dict, *, user: dict | None = None, ip: str = "") -> dict:
    ensure_compliance_schema(conn)
    _check_compliance_rate_limit(conn, "grievance", ip, limit=20, window=300)
    name = str(body.get("requester_name") or (user.get("full_name") if user else "") or "").strip()
    contact = str(body.get("contact_info") or (user.get("email") if user else "") or "").strip()
    cat = str(body.get("category") or "GENERAL").strip().upper()
    details = str(body.get("details") or "").strip()
    asset_ref = str(body.get("asset_ref") or "").strip()[:180]
    role_lbl = str(body.get("requester_role") or (user.get("role_label") if user else "") or "Visitor").strip()[:60]
    if not name or len(name) < 2:
        raise ValueError("Requester name is required.")
    if not contact or len(contact) < 4:
        raise ValueError("Valid contact email or phone number is required.")
    if cat not in GRIEVANCE_CATEGORIES:
        raise ValueError(f"category must be one of {GRIEVANCE_CATEGORIES}.")
    if not details or len(details) < 10:
        raise ValueError("Please describe your grievance or correction/removal request (at least 10 characters).")

    ticket = _next_grievance_ticket(conn)
    cur = conn.execute(
        """INSERT INTO erp_grievance_requests
           (ticket_no, requester_name, requester_role, contact_info, category, details, asset_ref, status, user_id)
           VALUES (?, ?, ?, ?, ?, ?, ?, 'OPEN', ?)""",
        (ticket, name[:120], role_lbl, contact[:140], cat, details[:2000], asset_ref, user["id"] if user and user.get("id") else None),
    )
    if user:
        ef.log_audit(
            conn,
            user=user,
            module_code="security",
            action="GRIEVANCE_SUBMITTED",
            entity_type="erp_grievance_requests",
            entity_id=ticket,
            summary=f"Compliance/Privacy grievance submitted ({cat})",
            after={"ticket_no": ticket, "category": cat},
            ip=ip,
        )
    return dict(conn.execute("SELECT * FROM erp_grievance_requests WHERE id=?", (cur.lastrowid,)).fetchone())


def resolve_grievance_request(conn: sqlite3.Connection, gid: int, body: dict, user: dict, *, ip: str = "") -> dict:
    ensure_compliance_schema(conn)
    row = conn.execute("SELECT * FROM erp_grievance_requests WHERE id=?", (int(gid),)).fetchone()
    if not row:
        raise LookupError("Grievance request not found.")
    st = str(body.get("status") or "RESOLVED").strip().upper()
    if st not in GRIEVANCE_STATUSES:
        raise ValueError(f"status must be one of {GRIEVANCE_STATUSES}.")
    notes = str(body.get("resolution_notes") or "").strip()[:1000]
    ts = datetime.datetime.now().isoformat(timespec="seconds")
    conn.execute(
        "UPDATE erp_grievance_requests SET status=?, resolution_notes=?, handled_by=?, updated_at=? WHERE id=?",
        (st, notes, user.get("full_name") or user.get("username") or "", ts, int(gid)),
    )
    ef.log_audit(
        conn,
        user=user,
        module_code="security",
        action="GRIEVANCE_UPDATED",
        entity_type="erp_grievance_requests",
        entity_id=row["ticket_no"],
        summary=f"Updated grievance {row['ticket_no']} -> {st}",
        after={"status": st},
        ip=ip,
    )
    return dict(conn.execute("SELECT * FROM erp_grievance_requests WHERE id=?", (int(gid),)).fetchone())


def update_retention_policy(conn: sqlite3.Connection, code: str, body: dict, user: dict, *, ip: str = "") -> dict:
    ensure_compliance_schema(conn)
    row = conn.execute("SELECT * FROM erp_retention_policies WHERE category_code=?", (code,)).fetchone()
    if not row:
        raise LookupError("Retention policy category not found.")
    yrs = int(body.get("retention_years") if body.get("retention_years") is not None else row["retention_years"])
    if yrs < 0 or yrs > 100:
        raise ValueError("retention_years must be between 0 and 100.")
    rule = str(body.get("retention_rule") or row["retention_rule"]).strip()[:300]
    status = str(body.get("review_status") or row["review_status"]).strip().upper()[:60]
    ts = datetime.datetime.now().isoformat(timespec="seconds")
    conn.execute(
        """UPDATE erp_retention_policies
           SET retention_rule=?, retention_years=?, review_status=?, updated_by=?, updated_at=?
           WHERE category_code=?""",
        (rule, yrs, status, user.get("username") or "", ts, code),
    )
    ef.log_audit(
        conn,
        user=user,
        module_code="security",
        action="UPDATE_RETENTION_POLICY",
        entity_type="erp_retention_policies",
        entity_id=code,
        summary=f"Updated retention policy {code} ({yrs} yrs)",
        after={"retention_years": yrs, "review_status": status},
        ip=ip,
    )
    return dict(conn.execute("SELECT * FROM erp_retention_policies WHERE category_code=?", (code,)).fetchone())


def run_retention_hygiene(conn: sqlite3.Connection, user: dict, *, dry_run: bool = True, ip: str = "") -> dict:
    """Safely inspect or purge ONLY expired ephemeral security tokens (never deletes statutory student/staff records)."""
    ensure_compliance_schema(conn)
    now_ts = int(time.time())
    exp_sessions = conn.execute("SELECT COUNT(*) FROM sessions WHERE expires_at <= ?", (now_ts,)).fetchone()[0]
    exp_reset = 0
    try:
        exp_reset = conn.execute(
            "SELECT COUNT(*) FROM password_resets WHERE expires_at <= ? OR used = 1",
            (now_ts,),
        ).fetchone()[0]
    except Exception:
        exp_reset = 0
    inactive_users = conn.execute("SELECT COUNT(*) FROM users WHERE active = 0").fetchone()[0]

    deleted_sessions = 0
    deleted_resets = 0
    if not dry_run:
        deleted_sessions = conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (now_ts,)).rowcount
        try:
            deleted_resets = conn.execute(
                "DELETE FROM password_resets WHERE expires_at <= ? OR used = 1",
                (now_ts,),
            ).rowcount
        except Exception:
            deleted_resets = 0
        ef.log_audit(
            conn,
            user=user,
            module_code="security",
            action="RETENTION_HYGIENE_RUN",
            entity_type="sessions",
            summary=f"Purged {deleted_sessions} expired sessions and {deleted_resets} used/expired reset tokens",
            after={"deleted_sessions": deleted_sessions, "deleted_resets": deleted_resets},
            ip=ip,
        )

    return {
        "dry_run": bool(dry_run),
        "expired_sessions_found": int(exp_sessions or 0),
        "expired_resets_found": int(exp_reset or 0),
        "inactive_accounts_count": int(inactive_users or 0),
        "deleted_sessions": int(deleted_sessions or 0),
        "deleted_resets": int(deleted_resets or 0),
        "statutory_records_preserved": True,
    }


def get_governance_overview(conn: sqlite3.Connection, user: dict) -> dict:
    ensure_compliance_schema(conn)
    centre = get_policy_centre_payload(conn)
    retention = [dict(r) for r in conn.execute("SELECT * FROM erp_retention_policies ORDER BY category_code").fetchall()]
    grievances = [dict(r) for r in conn.execute("SELECT * FROM erp_grievance_requests ORDER BY id DESC LIMIT 100").fetchall()]
    consents = [dict(r) for r in conn.execute(
        """SELECT id, subject_type, subject_ref, user_id, student_id, guardian_name, guardian_relation,
                  purpose_code, purpose_label, consent_version, accepted, granted_at, withdrawn_at
           FROM erp_consent_records ORDER BY id DESC LIMIT 100"""
    ).fetchall()]
    hygiene = run_retention_hygiene(conn, user, dry_run=True)
    approved_policies = sum(1 for p in centre["policies"] if p["review_status"] == "APPROVED")
    return {
        "config": centre["config"],
        "policies": centre["policies"],
        "policy_summary": {
            "total": len(centre["policies"]),
            "approved": approved_policies,
            "pending_review": len(centre["policies"]) - approved_policies,
        },
        "legal_applicability_matrix": LEGAL_APPLICABILITY_MATRIX,
        "risk_register": RISK_REGISTER,
        "data_inventory": DATA_MINIMISATION_INVENTORY,
        "third_party_services": THIRD_PARTY_SERVICES_REGISTER,
        "asset_register": ASSET_COPYRIGHT_REGISTER,
        "cookies_and_storage": COOKIE_STORAGE_INVENTORY,
        "retention_policies": retention,
        "retention_hygiene": hygiene,
        "grievances": grievances,
        "consents": consents,
        "shiksha_status": shiksha.get_integration_status(conn),
    }
