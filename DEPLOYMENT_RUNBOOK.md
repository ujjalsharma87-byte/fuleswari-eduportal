# Fuleswari EduPortal — Production Deployment & Recovery Runbook

## 1. Architecture & Runtime Overview
- **Application**: Fuleswari EduPortal (Integrated School ERP for Fuleswari Girls' Higher Secondary School, Sivasagar, Assam)
- **Runtime**: Python 3.12 `ThreadingHTTPServer` (`app.py`) + SQLite WAL (`data/school.db`) + SHA-256 Private Document Vault (`data/vault/`) + Pure Vanilla JS SPA (`static/`)
- **Migrations**: `001` through `013_sec_audit_immutability` automatically ensured at server startup in `main()`

## 2. Environment Variables & Startup
| Variable | Default | Purpose |
|---|---|---|
| `HOST` | `127.0.0.1` | Bind address (`0.0.0.0` behind reverse proxy) |
| `PORT` | `8000` | HTTP listen port |
| `TT_DB` | `data/school.db` | SQLite database file path (`backups/` and `vault/` resolve adjacent to `TT_DB`) |
| `TRUSTED_PROXIES` | `127.0.0.1,::1` | Comma-separated proxy IPs allowed to supply `X-Forwarded-For` and `X-Forwarded-Proto` |
| `ERP_HTTPS` | *(unset)* | Set to `1` when TLS termination is enforced without forwarding `X-Forwarded-Proto` |
| `ERP_ALLOW_SIBLING_PROBE` | *(unset)* | Set to `1` only when local VidyaLedger Class IX sibling detection is explicitly needed |
| `ERP_BACKUP_RETENTION` | `20` | Number of `.db` snapshots retained (`3`–`365`) |
| `ERP_BUNDLE_RETENTION` | `30` | Number of full `.zip` recovery bundles retained (`3`–`365`, defaults to `ERP_BACKUP_RETENTION` or `30`) |
| `ERP_BACKUP_PASSPHRASE` | *(unset)* | Passphrase (`>= 12` chars) used to encrypt/decrypt `FGEB1` off-site recovery archives (set only in secret env, never commit) |
| `ERP_OFFSITE_BACKUP_DIR` | *(unset)* | Default target directory for `scripts/nightly_backup.py` off-site `.zip.enc` archives |
| `TT_NO_BROWSER` | *(unset)* | Set to `1` (or pass `--no-browser`) for headless/service launches |

Start portal daemon (headless):
```bash
python app.py --no-browser
```

Deploy behind TLS reverse proxy (Nginx / Caddy / Cloudflare Tunnel):
- Terminate TLS at the proxy and forward `X-Forwarded-Proto: https` and `X-Forwarded-For` to `http://127.0.0.1:8000`.
- When `X-Forwarded-Proto: https` is present, `app.py` emits `Strict-Transport-Security: max-age=31536000; includeSubDomains` and `Secure` cookie attributes automatically.

## 3. Health Monitoring & Security Headers
- **Uptime Endpoint**: `GET /api/health` (unauthenticated, returns `{"status": "ok", "service": "Fuleswari EduPortal", "database": "ok"}`)
- **QA & Readiness Audit**: `GET /api/erp/qa/readiness` (`super_admin`, `principal`, `auditor`)
- **Enforced HTTP Headers**:
  - `Content-Security-Policy: default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; font-src 'self' data:; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'` (strict offline policy, zero external CDNs)
  - `X-Content-Type-Options: nosniff`
  - `X-Frame-Options: DENY`
  - `Referrer-Policy: same-origin`
  - `Permissions-Policy: camera=(), microphone=(), geolocation=()`

## 4. Backup & Disaster Recovery Procedure (`ERP-014`)
1. **Create Full Bundle (Database + Vault)**:
   - UI: **Security & Settings -> QA & Readiness -> Create Full Recovery Bundle**
   - API: `POST /api/erp/backups/bundles` (`{"label": "nightly"}`)
   - Output: `data/backups/full_<timestamp>_<label>.zip` containing `school.db`, `vault/*`, and `manifest.json` (SHA-256 checksums for DB and all vault attachments).
2. **Verify Bundle Before Restore**:
   - API: `POST /api/erp/backups/bundles/verify` (`{"filename": "..."}`)
   - Validates zip traversal safety, DB SHA-256, SQLite `PRAGMA integrity_check == 'ok'`, `0` foreign key violations, and SHA-256 of every vault document.
3. **Full Restore & Rollback Safety**:
   - API: `POST /api/erp/backups/bundles/restore` (`{"filename": "...", "confirm_restore": true, "reason": "..."}`)
   - Automatically captures a `pre_full_restore` bundle first, restores `school.db` via SQLite `backup()` and restores `data/vault/`, verifies post-restore integrity & FKs, and writes an immutable entry in `erp_audit_logs`.
4. **Automated Nightly Schedule & Encrypted Off-Site Export (`SEC-010`)**:
   - **Retention Pruning**: `db_health.create_backup()` keeps the newest `ERP_BACKUP_RETENTION` `.db` snapshots (`20` default), and `create_full_recovery_bundle()` prunes older `.zip` bundles beyond `ERP_BUNDLE_RETENTION` (`30` default).
   - **Windows Task Scheduler (02:00 AM daily)**:
     ```powershell
     schtasks /Create /TN "FuleswariEduPortalNightlyBackup" /SC DAILY /ST 02:00 /TR "python C:\Users\ujjal\.gemini\antigravity\scratch\school-timetable\scripts\nightly_backup.py --label nightly --keep 30"
     ```
   - **Linux `cron` (02:00 AM daily)**:
     ```cron
     0 2 * * * /usr/bin/python3 /opt/school-timetable/scripts/nightly_backup.py --label nightly --keep 30 >> /var/log/eduportal_backup.log 2>&1
     ```
   - **Encrypted Off-Site Archive (`FGEB1` PBKDF2-HMAC-SHA256 + Encrypt-then-MAC)**:
     - API: `POST /api/erp/backups/bundles/export-encrypted` (`super_admin` / `principal`, downloads `<bundle>.zip.enc`).
     - CLI off-site export: set `ERP_BACKUP_PASSPHRASE` (`>= 12` chars) and run `python scripts/nightly_backup.py --label offsite --encrypt-out D:\OffsiteBackups`.
     - Emergency CLI decryption: `python scripts/nightly_backup.py --decrypt D:\OffsiteBackups\<file>.zip.enc --out restored.zip`.

## 5. Automated QA Suite Verification (`ERP-001` – `ERP-015` & Security Hardening)
Run full non-destructive test suite across ERP phases, UX hardening, and security controls:
```bash
python -m unittest discover -s tests -v
```
All test cases must pass cleanly with zero skipped or relaxed assertions prior to production promotion.

## 6. Security Incident Response, Account Compromise & Credential Rotation SOP
1. **Immediate Containment (First 15 Minutes)**:
   - Open **Security & Settings -> Sessions** as `super_admin` or `principal` and revoke all active sessions for any suspected account (`POST /api/erp/sessions/<token_prefix>/revoke` or force a password change).
   - Disable compromised accounts immediately (`active = 0` via **Security & Settings -> Users**) to invalidate future sign-in and session lookup.
   - Review `GET /api/erp/audit-logs?status=DENIED` and `GET /api/erp/login-history` for suspicious IPs, repeated `LOGIN_FAILED` bursts, or unexpected `DOCUMENT_DOWNLOAD` events. `erp_audit_logs` and `erp_login_history` are protected against modification or deletion by SQLite triggers (`013_sec_audit_immutability`).
2. **Credential & MFA Rotation**:
   - Issue an administrative reset code (`POST /api/erp/security/users/<id>/reset-code`) or rotate affected staff/admin passwords (`>= 8` characters, mixed character classes; changing password automatically revokes prior sessions).
   - Require `super_admin`, `principal`, `academic`, and `office` accounts to re-verify or re-enroll 2FA TOTP secrets (`Two-Factor Auth (2FA)` in **Security & Settings**) and generate fresh recovery codes if device compromise is suspected.
   - If reverse-proxy or host TLS keys were exposed, rotate proxy TLS certificates/keys and confirm `TRUSTED_PROXIES` includes only the institutional reverse proxy IPs.
3. **Integrity Verification & Recovery**:
   - Run `GET /api/erp/qa/readiness` to verify SQLite `integrity_check == 'ok'`, `0` foreign-key violations, `audit_immutability_triggers: true`, private vault SHA-256 checksums (`vault_audit.missing_or_corrupt == []`), and `0` static CSP violations.
   - If unauthorized data modification occurred, verify the last known-good recovery bundle (`POST /api/erp/backups/bundles/verify`) and execute controlled rollback (`POST /api/erp/backups/bundles/restore`) with a documented incident reason.
4. **Post-Incident Sign-Off**:
   - Export filtered audit & login history CSVs from **Security & Settings**, record root cause + preventive actions, and re-run `python -m unittest discover -s tests -v` before restoring normal operations.

---

## 7. Troubleshooting & Controlled Rollback Checklist

### Common Operational Issues & Diagnostics
| Symptom | Likely Cause | Diagnostic / Resolution |
| :--- | :--- | :--- |
| Server fails to bind (`Address already in use`) | Existing portal instance already listening on `PORT` (`8000` live / `8001` demo) | Identify the running Python process (`netstat -ano` on Windows) or pass an alternate port via `$env:PORT="8002"` (`set PORT=8002`). Never run `seed_demo_sandbox.py` against `data/school.db`. |
| Unexpected `401 Unauthorized` / forced sign-out | Session expired, idle timeout reached, password rotated, or session revoked | Re-authenticate at `/`; for `429 Too Many Requests` after repeated failed attempts, wait out the IP/username rate-limit window. |
| `403 Forbidden` with CSRF error on mutating API calls | Missing or mismatched `X-CSRF-Token` header for active session | Refresh the portal page to rehydrate the session CSRF token before submitting forms/actions. |
| Vault file verification alert in QA readiness | File moved, truncated, or modified outside the private vault API | Run `GET /api/erp/qa/readiness` to inspect `vault_audit.missing_or_corrupt`, restore the affected vault files from the latest verified bundle, and re-check SHA-256 hashes. |
| `SQLite database is locked` during heavy imports | Concurrent write transaction or unclean process termination | Ensure only one portal process writes to `data/school.db`, verify WAL mode (`-wal` / `-shm` accessible), and retry after active requests finish. |

### Controlled Rollback Procedure
1. **Verify Target Bundle Before Touching Live Data**:
   - Run `POST /api/erp/backups/bundles/verify` (or inspect bundle SHA-256 manifest in `data/backups/`) to confirm `integrity_check == 'ok'`, `0` foreign-key violations, and intact vault checksums.
2. **Capture Pre-Rollback Snapshot**:
   - Execute `python scripts/nightly_backup.py --label pre_rollback_snapshot` so current state and audit history remain preserved for forensics.
3. **Execute Controlled Restore**:
   - Trigger restore via **Security & Settings → Backups & Vault** (`POST /api/erp/backups/bundles/restore`) with a mandatory incident reason, OR stop the server cleanly, copy the verified snapshot into `data/school.db` and `data/vault/`, and remove stale `-wal`/`-shm` sidecars only when the server is stopped.
4. **Post-Rollback Verification**:
   - Start the portal, check `GET /api/erp/qa/readiness` (`production_ready: true`, `integrity_check: ok`, `foreign_key_violations: 0`), confirm timetable/user counts, and run `python -m unittest discover -s tests -v`.
