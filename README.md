# Fuleswari EduPortal — Integrated School ERP

**Deploy on Render (Backend):** https://render.com/deploy?repo=https://github.com/ujjalsharma87-byte/fuleswari-eduportal
**Deploy on Vercel (Frontend Proxy):** https://vercel.com/new/clone?repository-url=https%3A%2F%2Fgithub.com%2Fujjalsharma87-byte%2Ffuleswari-eduportal
**Previous Railway Host (Paused/Trial Expired):** https://eduportal-production-6defd967.up.railway.app

## Cloud Architecture (Frontend: Vercel · Backend: Render · Database: Supabase)
- **Frontend (`vercel.json`):** Serves [`static/`](file:///C:/Users/ujjal/.gemini/antigravity/scratch/school-timetable/static/) on Vercel and reverse-proxies `/api/:path*` to Render (`https://fuleswari-eduportal.onrender.com/api/:path*`) so `SameSite=Strict` cookies and `connect-src 'self'` CSP work on one origin. *(Update the rewrite URL in `vercel.json` if Render assigns a suffixed hostname.)*
- **Backend (`render.yaml` + `Dockerfile`):** Runs `python app.py --no-browser` with `/api/health` health checks and `ERP_HTTPS=1`. Set `DATABASE_URL` in Render's **Environment** tab to your Supabase Supavisor Transaction Pooler URI (`:6543`, `?sslmode=require`).
- **Database (Supabase Postgres 17):** Project `bkeduaywjxkirnocckpc` (`pg_compat` pool + RLS context binding).

**Fuleswari EduPortal** is an offline-capable, security-hardened Integrated School ERP built for **Fuleswari Girls' Higher Secondary School, Sivasagar, Assam**. It preserves and extends the school's verified Class VI–XII conflict-free timetable, substitution, and Class IX ASSEB ledger engines with centralised student/staff records, attendance, examinations, digital office registers, PM POSHAN, Gunotsav, Library, and role-scoped portals.

**Zero third-party Python dependencies:** Built strictly on Python 3.12+ standard library (`http.server`, `sqlite3` WAL, `hashlib`, `hmac`, `zipfile`) and a CSP-compliant Vanilla JS SPA ([static/](file:///C:/Users/ujjal/.gemini/antigravity/scratch/school-timetable/static/)).

## Quick Start

### 1. Run with Existing School Database (`data/school.db`)
```bash
python app.py
```
Opens **http://127.0.0.1:8000/** (use `--no-browser` or `TT_NO_BROWSER=1` for headless/service mode). Change host/port via `HOST` and `PORT`.

### 2. Run with Isolated Stakeholder Demo Sandbox (`data/demo_sandbox/demo_school.db`)
Seed an isolated demo database (never modifies real school records in `data/school.db`) and launch against it:
```powershell
python scripts/seed_demo_sandbox.py --force
$env:TT_DB = "data\demo_sandbox\demo_school.db"
python app.py --no-browser
```
See [DEMO_SCRIPT.md](file:///C:/Users/ujjal/.gemini/antigravity/scratch/school-timetable/DEMO_SCRIPT.md) for the step-by-step walkthrough across all 10 Expected Outcomes.

### 3. Automated Test Suite
```bash
python -m unittest discover -s tests -v
```

## 10-Role Access Model
| Role | Primary Workspace Scope |
|---|---|
| `super_admin` | System architecture, RBAC matrix, MFA, backups, sessions & audit logs |
| `principal` | School-wide dashboard, approvals, timetable governance, circulars & QA |
| `academic` | Academic sessions, syllabus, examinations, timetable generation & wing controls |
| `office` | Admissions, promotions, TC, finance registers, office correspondence & templates |
| `teacher` | Assigned classes/sections daily attendance, marks entry, timetable & materials |
| `pm_poshan` | PM POSHAN daily meal, ASSEB/mid-day grain norms, stock & expenditure ledger |
| `librarian` | Book catalogue, accessioning, issue/return/lost circulation & XLSX export |
| `student` | Own timetable, attendance summary, published report cards & notices |
| `parent` | Verified linked child/children attendance, report cards, notices & teacher messaging |
| `auditor` | Read-only inspection across academic, finance, operational, security & audit registers |

## Key Documentation
- **[USER_GUIDE.md](file:///C:/Users/ujjal/.gemini/antigravity/scratch/school-timetable/USER_GUIDE.md):** Role-by-role operational instructions, 2FA setup, known limitations & future roadmap.
- **[DEMO_SCRIPT.md](file:///C:/Users/ujjal/.gemini/antigravity/scratch/school-timetable/DEMO_SCRIPT.md):** End-to-end stakeholder demonstration script using `data/demo_school.db`.
- **[DEPLOYMENT_RUNBOOK.md](file:///C:/Users/ujjal/.gemini/antigravity/scratch/school-timetable/DEPLOYMENT_RUNBOOK.md):** TLS proxy setup, environment variables, `FGEB1` encrypted nightly backups, recovery & incident response SOP.

## Security & Data Protection Highlights
- PBKDF2-SHA256 password hashing (200,000 iterations), `HttpOnly; SameSite=Strict` hashed session cookies, RFC 6238 TOTP 2FA with single-use recovery codes, and persistent login throttling.
- Server-enforced RBAC matrix + ownership scoping (`teacher` section/subject checks, `student`/`parent` verified linking), strict CSRF (`X-Requested-With: fetch`) headers, and offline CSP (`script-src 'self'`, `object-src 'none'`, zero external font CDNs).
- Private SHA-256 document vault (`data/vault/`) with strict Base64 decoding, magic-byte & OOXML archive validation, and module isolation.
- Immutable SQLite audit & login history triggers (`013_sec_audit_immutability`) plus verified DB+Vault recovery bundles (`POST /api/erp/backups/bundles`) and authenticated encrypted off-site archives (`FGEB1`).
