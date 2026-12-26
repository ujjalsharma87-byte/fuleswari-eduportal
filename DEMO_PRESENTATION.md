# Fuleswari EduPortal — Stakeholder Demonstration Presentation

**Institution:** Fuleswari Girls' Higher Secondary School, Sivasagar, Assam
**Release Target:** Integrated, Offline-Capable & Security-Hardened School ERP

---

## Slide 1 — Vision & Institutional Principles
- Replace scattered registers and spreadsheets with **one unified platform** (`Fuleswari EduPortal`).
- **Zero disruption:** Preserves all existing Class VI–XII timetables (`515` live slots), `33` faculty profiles, substitution logic, and Class IX ASSEB workflows.
- **Offline-first & zero-dependency:** Python 3.12 stdlib + SQLite WAL + SHA-256 Private Vault + Vanilla JS SPA — no cloud lock-in or external tracking fonts.

## Slide 2 — Centralised School Management (Outcome 1)
- Unique lifelong Student UIDs (`FGHS-YYYY-NNNN`) with guardian links and session-by-session enrolment history.
- Duplicate-safe CSV/XLSX bulk student admission preview and year-end promotions preserving historical attendance/marks.
- Centralised `33+` teacher & staff service directory linked directly to timetable assignments.

## Slide 3 — Automated Academic Management (Outcome 2)
- Daily/monthly student attendance with `PRESENT`, `ABSENT`, `LATE`, `ON_LEAVE`, `EXCUSED` tracking, consecutive-absence alerts, and reason-gated audited corrections.
- Multi-component exams (`Theory + Practical + Internal`), bulk marks validation, shared tabulation/report-card calculations (properly excluding `EXEMPTED` subjects from maximum totals), and instant PDF report cards / XLSX marksheets.

## Slide 4 — Improved Timetable System (Outcome 3)
- Dedicated **Manual Mode** (clash-checked interactive editor + undo/redo) and **Automated Mode** with three distinct dry-run preview workflows: **Fill Empty Slots**, **Optimise Existing**, and **Generate Fresh Timetable**.
- Enforces hard constraints (teacher/class/room clashes, unavailable slots, practical double blocks) and soft preferences with version history & safe rollback.

## Slide 5 — Digital Office, PM POSHAN & Gunotsav (Outcomes 4 & 5)
- **Office Administration:** Auto-numbered (`FGHS/TYPE/YEAR/SEQ`) inward/outward letters, office orders, notices & SMDC minutes with **6 reusable office templates**, **4 bilingual circular templates**, PDF printouts, Excel exports, and **private vault attachments**.
- **PM POSHAN & Gunotsav:** Automated Rice/Dal/Oil grain norm deduction against stock receipts, plus a 9-domain / 12-item Gunotsav self-evaluation dossier with verified scoring & evidence attachments.

## Slide 6 — Role-Based Portals & Accurate Reporting (Outcomes 6 & 9)
- Tailored workspaces across **10 roles** (`super_admin`, `principal`, `academic`, `office`, `teacher`, `pm_poshan`, `librarian`, `student`, `parent`, `auditor`), strictly isolated by server-side RBAC and record ownership.
- **Verified Reporting Accuracy:** Common `date_from`/`date_to` and `session_id` filters with XLSX/PDF exports; totals reconciled against raw SQLite source tables via `tests/test_outcome_reconciliation.py`.

## Slide 7 — Strong Security & Better User Experience (Outcomes 7 & 8)
- PBKDF2-SHA256 (`200k` iterations), optional RFC 6238 **2FA TOTP** + recovery codes, persistent login throttling, and `HttpOnly; SameSite=Strict` cookies.
- Magic-byte upload validation, XSS-safe DOM rendering, offline CSP (`script-src 'self'`, `object-src 'none'`), SQLite triggers blocking `erp_audit_logs` / `erp_login_history` modification or deletion (`013`), and **FGEB1 encrypted off-site backups** + restore verification.
- Accessible keyboard navigation, bilingual English/Assamese labels, and verified desktop (`1440px`), tablet (`768px`), and mobile (`375px`) responsiveness.

## Slide 8 — Live Demonstration & Verification Runbook (Outcome 10)
1. Launch isolated sandbox (`data/demo_sandbox/demo_school.db`) via `scripts/seed_demo_sandbox.py --force` — zero risk to real school data in `data/school.db`.
2. Walk through all 10 scenarios following [DEMO_SCRIPT.md](file:///C:/Users/ujjal/.gemini/antigravity/scratch/school-timetable/DEMO_SCRIPT.md) (`demo_principal`, `demo_office`, `demo_teacher`, `demo_pmposhan`, `demo_student`, `demo_parent`, `demo_auditor`).
3. Inspect automated QA & Readiness (`GET /api/erp/qa/readiness`) and CLI backup verification (`scripts/nightly_backup.py`).

## Slide 9 — Items for School Administration Confirmation
- Confirm ASSEB / school grading scale bands, `30%` subject pass mark, and `EXEMPTED` exclusion rule.
- Confirm Assam PM POSHAN gram-per-student allowances (`100g/150g` Rice, `20g/30g` Dal, `5g/7.5g` Oil) inside **PM POSHAN -> Norms**.
- Confirm Gunotsav 12-item weights, default 10-role permission matrix, and backup retention defaults (`20` DB snapshots / `30` recovery bundles).

## Slide 10 — Known Limitations & Prioritised Roadmap
- **Known Limitations:** Pure stdlib PDF generator renders ASCII text in PDF bytes (Assamese Unicode UTF-8 is preserved in UI, APIs, print views & `.xlsx`); TLS (`HTTPS`) and scheduled backups rely on host reverse proxy and Task Scheduler/`cron`.
- **Roadmap:** `P1` Embedded Assamese TTF PDF support & Windows Service wrapper; `P2` Opt-in SMS/WhatsApp absence alerts & QR ID/library cards; `P3` One-click UDISE+ annual return ZIP packet.
