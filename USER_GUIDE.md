# Fuleswari EduPortal — User Guide, Known Limitations & Future Roadmap

## 1. Sign-In, Password Hygiene & Navigation
1. Open **http://127.0.0.1:8000/** (or the school intranet HTTPS URL).
2. Select your institutional **Role**, enter **Username** and **Password**, and click **Sign In**.
   - Accounts with **Two-Factor Authentication (2FA)** enabled will be prompted for their 6-digit authenticator code or an 8-character single-use recovery code.
   - Public self-registration is disabled (`403`). Accounts are provisioned by **Super Admin** / **Principal** inside **Security & Settings**.
3. **Password rules:** Minimum `8` characters (administrators can update their own password under **Profile / Password**; changing password automatically revokes prior sessions).
4. **Navigation:** Desktop shows the persistent sidebar and top theme/language selector (**English / Assamese**). On tablet/mobile (`<= 1024px`), tap the menu button to open the slide-over navigation drawer, or use **Tab** / **Shift+Tab** / **Escape** for keyboard navigation.

## 2. Role-by-Role Quick Guide
- **Super Administrator (`super_admin`) & Principal (`principal`):**
  - **Dashboard & QA:** Review school KPIs and open **Security & Settings -> QA & Readiness** (`GET /api/erp/qa/readiness`) to inspect SQLite integrity, migrations, vault checksums, audit immutability triggers, and backup retention.
  - **2FA Security:** Enable TOTP 2FA under **Security & Settings -> Two-Factor Auth (2FA)** and store the 6 printed recovery codes securely offline.
  - **Backups & Encrypted Off-Site Export:** Create full DB+Vault bundles under **QA & Readiness** or schedule `scripts/nightly_backup.py`; download `FGEB1` encrypted archives when transporting copies off-site.
- **Academic In-Charge (`academic`):**
  - Manage academic sessions, classes, sections, subjects, syllabus progress, homework, and exam setup.
  - **Timetable Management:** Use **Manual Mode** for exact slot placement with live teacher/room/clash validation, or **Automated Mode** for **Fill Empty Slots**, **Optimise Schedule**, or **Generate Fresh Timetable** — each shows a dry-run preview, validation checks, and version history before publishing.
- **Office Staff (`office`):**
  - **Students & Staff:** Admit students (`FGHS-YYYY-NNNN` permanent UID auto-assigned), preview & commit duplicate-safe bulk CSV/XLSX imports, upload student documents to the private vault, process year-end promotions (retaining prior session history), and issue Transfer Certificates (TC).
  - **Finance Registers:** Create funds/grants, post `GRANT_IN` / `PAYMENT` / receipt vouchers, and run audited `REVERSAL` entries (requires reason; never deletes ledger history). Export multi-sheet trial-balance Excel workbooks.
  - **Office Correspondence & Templates:** Click **New Office Record**, pick a **Reusable Template** (Official Letter, Office Order, Bilingual Notice, SMDC Minutes, Inward/Outward Register) to pre-fill standard text, print letterheads (`PDF`), and attach/download scanned PDFs or documents directly on each record.
- **Teacher (`teacher`):**
  - View **Teacher Portal** (`My Sections`, assigned timetable, substitutions, homework/materials upload, and parent messages).
  - Mark daily attendance and subject marks strictly for assigned sections/subjects (any overwrite requires a mandatory **Correction Reason** and is logged).
- **PM POSHAN Operator (`pm_poshan`):**
  - Log grain/oil/condiment stock purchases and daily served meal counts (`PRIMARY`, `UPPER_PRIMARY`, `SECONDARY`). Stock balances reconcile automatically using configured gram/student norms.
- **Librarian (`librarian`):**
  - Maintain book accession catalogue, issue books to students/staff, record returns or lost books with fine tracking, and export stock/circulation Excel registers.
- **Student (`student`) & Parent (`parent`):**
  - View only your own (or verified linked children's) attendance summary, published exam results & downloadable PDF report cards, learning materials, school circulars, and direct teacher messages.
- **Auditor (`auditor`):**
  - Read-only governance access to registers, exam/attendance/finance/PM POSHAN/library/Gunotsav exports, permissions matrix, and immutable audit/login logs.

## 3. Known Limitations
1. **PDF Assamese Script Rendering:** Pure stdlib PDF generation uses PDF Type-1 `Courier` metrics (ASCII transliteration/notes notice in PDFs while preserving full UTF-8 Assamese Unicode strings in SQLite, JSON APIs, Web UI print views, and `.xlsx` exports). Rich embedded Unicode TTF PDF subsetting requires external libraries omitted by the zero-dependency policy.
2. **Offline Font Fallbacks:** Google Fonts CDN links were removed to enforce zero external data leakage and full offline LAN operation; typography relies on system UI and `Nirmala UI` Assamese/Bengali fonts installed on Windows/Linux clients.
3. **Host-Level TLS & Scheduling:** Python `ThreadingHTTPServer` serves plain HTTP locally; production internet/LAN TLS (`HTTPS`) should terminate at Nginx, Caddy, or Cloudflare Tunnel with `TRUSTED_PROXIES` configured, and automated nightly backups rely on Windows Task Scheduler or OS `cron`.
4. **Live School Ledger Data:** Out of the box, `data/school.db` preserves real school timetable (`515` slots), staff (`33` teachers), and class structure without injecting fake student or finance records; use `scripts/seed_demo_sandbox.py` (`data/demo_school.db`) for demonstrations.

## 4. Prioritised Future Roadmap
| Priority | Enhancement | Value |
|---|---|---|
| **P1** | Embedded Noto Sans Bengali / Assamese TTF font subsetting in stdlib PDF writer | Native Assamese script inside downloadable office/circular/report-card PDFs without external dependencies |
| **P1** | Automatic Windows Service / NSSM wrapper & GUI backup scheduler settings screen | Zero-command-line maintenance for school office administrators |
| **P2** | SMS / WhatsApp gateway adapter (opt-in webhook) for long-absence alerts & emergency notices | Faster parent outreach when parents are offline |
| **P2** | Optical/QR student ID & library card printing + barcode scanner issue/return mode | Faster morning circulation at the school library desk |
| **P3** | Multi-year UDISE+ statutory annual return packet exporter (ZIP of PDF + XLSX checklists) | One-click district inspection submission |

---

## 5. Administrator Guide (Users, Permissions & 2FA)
1. **User Provisioning & Role Assignment (`super_admin`, `principal`)**
   - Public self-registration is intentionally disabled (`SEC-001`); create institutional staff, student, parent, and auditor accounts from **Security & Settings → Users**.
   - Select one of the 10 role profiles (`super_admin`, `principal`, `academic`, `office`, `teacher`, `pmposhan`, `librarian`, `student`, `parent`, `auditor`), enforce passwords of at least 8 characters with mixed character classes, and optionally link a staff/teacher or student record.
   - To suspend access immediately, set the user's `active` status to disabled or revoke their active tokens in **Security & Settings → Sessions**.
2. **Permission Checks & Two-Factor Authentication (2FA)**
   - **Privileged Roles (`super_admin`, `principal`, `academic`, `office`)**: Enroll TOTP 2FA under **Security & Settings → Two-Factor Auth (2FA)** using an authenticator app, verify the 6-digit code, and store the generated single-use recovery codes offline.
   - **Administrative Reset Codes**: If a user forgets their password, an administrator can generate a single-use short-lived reset code (`POST /api/erp/security/users/<id>/reset-code`) for secure recovery.
   - **Audit & Login Forensics**: Review `erp_audit_logs` and `erp_login_history` in **Security & Settings** (protected against tampering by SQLite immutability triggers).

---

## 6. Timetable Operation Guide
1. **Master Timetable Setup & Live Editing (`super_admin`, `principal`, `academic`)**
   - Open the **Academic & Timetable** module from the main portal shell (connected directly to `/api/teachers`, `/api/classes`, `/api/subjects`, and `/api/timetable`).
   - Review weekly class/section grids across Classes VI–X (`10` active sections) and the `33` faculty assignments (`515` persisted timetable slots in live school operations).
   - Add, move, or swap period slots with built-in teacher/class/room conflict detection before saving changes.
2. **Teacher Allocation, Exempted Periods & Substitutions**
   - Configure daily/weekly teaching load limits and monitor `EXEMPTED` period allocations alongside regular instructional periods.
   - Use **Daily Substitutions** when faculty are absent to assign eligible free teachers while keeping conflict checks intact and preserving historical substitution records.
3. **Printing & Notice Publication**
   - Print clean class-wise, teacher-wise, or master weekly timetables directly via browser print views, or attach approved timetable PDFs/notices for staff and student viewing.

---

## 7. Report & Export Guide
1. **Excel / CSV & Print Report Exports**
   - **Office & Registers**: Generate print/PDF admission registers, TC/bonafide certificates, and filtered Excel/CSV reports across Office, Finance, Library, and Audit logs (`date_from` / `date_to` filtering supported across financial, ledger, circular, audit, and login history exports).
   - **Finance & Fee Operations**: Export fee receipts, payment ledgers, and defaulter summaries from **Accounts & Finance**; monitor fee structure totals and collection status.
   - **PM POSHAN & Library**: Export monthly Mid-Day Meal (MDM) consumption registers, stock balances, library catalogue/circulation logs, and overdue borrower lists.
2. **Statutory Audit & Governance Exports (`super_admin`, `principal`, `auditor`)**
   - **Audit Log Export**: Download filtered CSV audit trails via `GET /api/erp/audit-logs/export` (or from **Security & Settings**) with event type, actor, status, and date-range filters.
   - **Production Readiness & Integrity Summary**: Inspect `GET /api/erp/qa/readiness` anytime for real-time SQLite `integrity_check`, foreign-key status, vault SHA-256 checksums, and trigger verification.
   - **Inspection Backup Bundles**: Create, download, verify, or restore self-contained SHA-256 recovery bundles in **Security & Settings → Backups & Vault** (`python scripts/nightly_backup.py`).
