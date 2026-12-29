"""Safe QA runner for Fuleswari EduPortal (syntax checks, targeted tests, and clean-CI simulation)."""
from __future__ import annotations

import argparse
import glob
import os
import shutil
import subprocess
import sys
import tempfile

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))

COMPILE_TARGETS = [
    "app.py",
    "database.py",
    "db_health.py",
    "scheduler.py",
    "hs_engine.py",
    "v2_engine.py",
    "class9_engine.py",
    "admin_modules.py",
    "tt_intelligence.py",
    "xlsx_writer.py",
    "eduportal_agent.py",
    "erp",
]


def run_step(cmd: list[str], *, env: dict[str, str] | None = None) -> int:
    print(f"+ {' '.join(cmd)}", flush=True)
    proc = subprocess.run(cmd, cwd=ROOT_DIR, env=env)
    return proc.returncode


def check_syntax() -> int:
    targets = [t for t in COMPILE_TARGETS if os.path.exists(os.path.join(ROOT_DIR, t))]
    rc = run_step([sys.executable, "-m", "compileall", "-q", *targets])
    if rc != 0:
        return rc

    js_files = sorted(glob.glob(os.path.join(ROOT_DIR, "static", "js", "*.js")))
    if shutil.which("node"):
        for js in js_files:
            rc = run_step(["node", "--check", js])
            if rc != 0:
                return rc
    else:
        print("WARN: node not found on PATH; skipping JS syntax check.", file=sys.stderr)
    print(f"SYNTAX_OK python_targets={len(targets)} js_files={len(js_files)}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Fuleswari EduPortal safe QA runner")
    parser.add_argument("--syntax-only", action="store_true", help="Only run Python compileall and JS node --check")
    parser.add_argument("--clean-ci", action="store_true", help="Point TT_DB to an empty temp path to simulate clean CI")
    parser.add_argument("--full", action="store_true", help="Run full unittest discovery across tests/")
    parser.add_argument("--suite", nargs="+", default=[], help="Specific unittest test files to run")
    args = parser.parse_args()

    rc = check_syntax()
    if rc != 0 or args.syntax_only:
        return rc

    env = os.environ.copy()
    tmpdir = None
    try:
        if args.clean_ci:
            tmpdir = tempfile.mkdtemp(prefix="eduportal_ci_sim_")
            env["TT_DB"] = os.path.join(tmpdir, "school.db")
            print(f"CLEAN_CI_MODE TT_DB={env['TT_DB']}")

        if args.suite:
            rc = run_step([sys.executable, "-m", "unittest", *args.suite], env=env)
            if rc != 0:
                return rc

        if args.full or not args.suite:
            rc = run_step([sys.executable, "-m", "unittest", "discover", "-s", "tests"], env=env)
            if rc != 0:
                return rc
    finally:
        if tmpdir:
            shutil.rmtree(tmpdir, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
