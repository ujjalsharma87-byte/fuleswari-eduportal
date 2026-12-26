# Fuleswari EduPortal — Stakeholder Demonstration Script

This script demonstrates all **10 Expected Outcomes** end-to-end without modifying real school data in `data/school.db`.

## 0. Launch the Isolated Demo Sandbox
```powershell
python scripts/seed_demo_sandbox.py --force
$env:TT_DB = "data\demo_sandbox\demo_school.db"
python app.py --no-browser
```
Open **http://127.0.0.1:8000/** in the browser.

### Approved Demo Accounts (Sandbox Only — Password for all: `DemoPass@2026`)
| Role | Username | Purpose in Demo |
|---|---|---|
| `principal` | `demo_principal` | Approvals, dashboards, QA & readiness, timetable publication |
| `super_admin` | `demo_superadmin` | 2FA, permissions matrix, backups & audit logs |
| `academic` | `demo_academic` | Sessions, exams, marks & timetable generation |
| `office` | `demo_office` | Admissions, finance, templates & office attachments |
| `teacher` | `demo_teacher` | Scoped attendance, marks correction & learning materials |
| `pm_poshan` | `demo_pmposhan` | Daily meals & grain stock norms |
| `librarian` | `demo_librarian` | Library catalogue & circulation |
| `student` | `demo_student` | Student portal (read-only own records) |
| `parent` | `demo_parent` | Linked child report card & teacher messaging |
| `auditor` | `demo_auditor` | Read-only inspection across registers & logs |

---

## Walkthrough Mapped to Expected Outcomes (1–10)

### Outcome 1 — Centralised School Management
1. Sign in as **Office (`demo_office`)** -> open **Students** and search `FGHS-2026-` or `Ananya`.
2. Open **Ananya Das** profile -> show linked permanent UID, guardian contacts, enrolment history, and uploaded vault birth certificate.
3. Open **Staff Directory** -> show backfilled `33+` teacher & staff service records with assigned subjects.

### Outcome 2 — Automated Academic Management
1. Open **Attendance** -> review daily attendance for Class X and show monthly register long-absence indicators.
2. Sign in as **Teacher (`demo_teacher`)** -> open **Exams & Marks** -> modify a mark without a reason (blocked by audit rule) and then save with a correction reason.
3. View **Exam Analysis** & download a student's **PDF Report Card** and Excel tabulation sheet.

### Outcome 3 — Improved Timetable System
1. Sign in as **Principal (`demo_principal`)** -> open **Timetable**.
2. Toggle between **Manual Mode** (slot-level conflict feedback + Undo/Redo) and **Automated Mode** (show separated **Fill Empty Slots**, **Optimise Schedule**, **Generate Fresh Timetable** preview workflow + **Version History** restore).
3. Inspect the **Class IX–XII** and **Validation** panel confirming zero clashes across `515+` live slots.

### Outcome 4 — Digital Office Administration
1. As **Office (`demo_office`)**, open **Office & Assets** -> click **New Office Record**.
2. Pick **Office Order — Examination Invigilation / Supervision Duty** from **Load Reusable Template** -> show auto-filled bilingual subject/body, save to receive automatic `FGHS/ORD/...` reference number.
3. Click the row's **Attachments** button -> upload/download a `.pdf` scan into the private vault, and click **PDF** to print the official document.

### Outcome 5 — PM POSHAN & Gunotsav Support
1. Sign in as **PM POSHAN (`demo_pmposhan`)** -> log daily meals under **PM POSHAN** and confirm automatic Rice/Dal/Oil deduction against stock balances.
2. Sign in as **Principal (`demo_principal`)** -> open **Gunotsav 2026** -> inspect the 9-domain / 12-item checklist, verified score totals, and export the Gunotsav dossier PDF/XLSX.

### Outcome 6 — Role-Based Dashboards & Isolation
1. Sign in as **Student (`demo_student`)** -> confirm only Student Portal views load (Timetable, Attendance, Published Results, Notices).
2. Sign in as **Parent (`demo_parent`)** -> view verified linked daughter's report card PDF and send a message to `demo_teacher`.

### Outcome 7 — Strong Security
1. Open **Security & Settings -> QA & Readiness** as `demo_superadmin` -> confirm `production_ready: true`, `10` roles, `0` CSP violations, and `audit_immutability_triggers: true`.
2. Show **Audit Trail** logging `DOCUMENT_DOWNLOAD`, `OFFICE_ATTACHMENT_UPLOAD`, and `ACCESS_DENIED` events (including blocked unlinked access attempts), plus **Two-Factor Auth (2FA)** enrollment and **Verified DB+Vault Recovery Bundles**.

### Outcome 8 — Better User Experience
1. Switch between **English** and **Assamese** labels in the header bar; switch visual palettes cleanly.
2. Resize viewport to mobile (`375px`) -> demonstrate accessible menu drawer, full-width touch buttons, and visible keyboard focus outlines (`Tab`).

### Outcome 9 — Accurate Reporting
1. Open **Finance (`demo_office`)**, **Library (`demo_librarian`)**, and **Exams (`demo_principal`)** summary cards and export XLSX/PDF files; note every summary figure reconciles directly to source ledger rows (verified continuously by `tests/test_outcome_reconciliation.py`).

### Outcome 10 — Practical Verification & Restore Readiness
1. In terminal, demonstrate live CLI backup & verification:
   ```powershell
   python scripts/nightly_backup.py --label demo_checkpoint
   python -m unittest discover -s tests -v
   ```
2. Remember to clear `$env:TT_DB` before launching back into the live production database (`data/school.db`).
