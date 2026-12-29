---
name: eduportal-qa
description: >-
  Run safe verification, syntax checks, clean-checkout CI simulation, and QA audits
  for Fuleswari EduPortal without modifying live school records in data/school.db.
  Use when verifying changes to Python backend modules, static/js/*.js frontend scripts,
  RBAC/security rules, database migrations, or preparing a release push.
---

# Fuleswari EduPortal QA & Safe Testing

Follow this runbook before declaring any Fuleswari EduPortal change complete or ready to push.

## Safety Rules

1. **Never mutate live `data/school.db` during tests.** Either let each suite copy to a temporary database or run with `TT_DB` pointed at a temporary path (`--clean-ci` mode).
2. **Preserve schema bootstrap ordering.** On a fresh DB without `data/school.db`, `app.ensure_timings_schema(conn)` and `app.sync_timings(conn)` must run before `v2_engine.ensure_v2_schema(conn)` or `erp.ensure_timetable_approval_schema(conn)`.
3. **Inspect targeted suites before full discovery.** Use [the suite map](./references/suites-map.md) to run fast domain checks in seconds before running the full 217-test suite.

## Workflow

1. **Run fast static & syntax checks** (`compileall` + `node --check` on all `static/js/*.js`):
   ```powershell
   python .agents/skills/eduportal-qa/scripts/run_qa.py --syntax-only
   ```
2. **Run targeted test suites for the modified module(s)** (see [the suite map](./references/suites-map.md)):
   ```powershell
   python .agents/skills/eduportal-qa/scripts/run_qa.py --suite tests/test_portal_suite.py tests/test_timetable_approval.py
   ```
3. **Simulate clean-checkout GitHub Actions CI** (forces `TT_DB` to a non-existent temporary DB so `data/school.db` is never read, matching Ubuntu CI):
   ```powershell
   python .agents/skills/eduportal-qa/scripts/run_qa.py --clean-ci --full
   ```
4. **Optional isolated demo sandbox check** (never modifies `data/school.db`):
   ```powershell
   python scripts/seed_demo_sandbox.py --force
   ```

## Validation Gate

- `compileall` exits `0` and every `static/js/*.js` file passes `node --check`.
- Targeted tests and clean-checkout full discovery (`python -m unittest discover -s tests`) report `0` failures and `0` errors.
- If running the local server on Windows for manual/browser QA, start `python app.py --no-browser` outside the sandbox and confirm `GET /api/health` returns `{"status": "ok", ...}`.
