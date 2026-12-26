"""Fuleswari EduPortal — Google Antigravity SDK AI Agent Assistant.

Provides a role-scoped, read-only AI assistant powered by the Google
Antigravity SDK (`google-antigravity`). Designed so the core ERP server remains
zero-dependency while optionally delegating AI queries to `.venv` (or running
standalone via CLI).
"""

from __future__ import annotations

import argparse
import asyncio
import datetime
import json
import os
import sqlite3
import subprocess
import sys
from typing import Any

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DB_PATH = os.path.join(ROOT_DIR, "data", "school.db")
AI_STUDIO_KEYS_URL = "https://aistudio.google.com/app/api-keys"

STAFF_ANALYTICS_ROLES = frozenset(
    {"super_admin", "principal", "academic", "office", "teacher", "auditor"}
)
ATTENDANCE_POSHAN_ROLES = frozenset(
    {"super_admin", "principal", "academic", "office", "pm_poshan", "auditor"}
)


def _load_dotenv_key(key_name: str) -> str:
    """Read a single key from local .env without mutating process environ."""
    env_path = os.path.join(ROOT_DIR, ".env")
    if not os.path.isfile(env_path):
        return ""
    try:
        with open(env_path, "r", encoding="utf-8") as fh:
            for raw_line in fh:
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                if k.strip() == key_name:
                    return v.strip().strip('"').strip("'")
    except OSError:
        return ""
    return ""


def _resolve_venv_python() -> str | None:
    """Locate isolated .venv Python if present alongside this repo."""
    candidates = [
        os.path.join(ROOT_DIR, ".venv", "Scripts", "python.exe"),
        os.path.join(ROOT_DIR, ".venv", "bin", "python"),
    ]
    for path in candidates:
        if os.path.isfile(path):
            return path
    return None


def _sdk_importable_in_current_python() -> bool:
    try:
        import google.antigravity  # noqa: F401
        return True
    except Exception:
        return False


def _sdk_importable_in_venv(venv_python: str | None) -> bool:
    if not venv_python:
        return False
    site_pkg_hints = [
        os.path.join(ROOT_DIR, ".venv", "Lib", "site-packages", "google", "antigravity"),
        os.path.join(ROOT_DIR, ".venv", "lib"),
    ]
    if os.path.isdir(site_pkg_hints[0]):
        return True
    try:
        proc = subprocess.run(
            [venv_python, "-c", "import google.antigravity"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        return proc.returncode == 0
    except Exception:
        return False


def get_assistant_status() -> dict[str, Any]:
    """Return non-sensitive runtime status of the Google Antigravity assistant."""
    backend = os.environ.get("EDUPORTAL_AGENT_BACKEND", "gemini").strip().lower() or "gemini"
    venv_python = _resolve_venv_python()
    in_proc_sdk = _sdk_importable_in_current_python()
    venv_sdk = in_proc_sdk or _sdk_importable_in_venv(venv_python)

    gemini_key = os.environ.get("GEMINI_API_KEY") or _load_dotenv_key("GEMINI_API_KEY")
    litert_model = os.environ.get("EDUPORTAL_LITERT_MODEL", "").strip()
    local_url = os.environ.get("EDUPORTAL_LOCAL_URL", "").strip()
    vertex_project = os.environ.get("GOOGLE_CLOUD_PROJECT", "").strip()
    vertex_key = os.environ.get("EDUPORTAL_VERTEX_API_KEY", "").strip()

    credentials_configured = False
    if backend == "litert":
        credentials_configured = bool(litert_model and os.path.isfile(os.path.expanduser(litert_model)))
    elif backend == "ollama":
        credentials_configured = bool(local_url or os.environ.get("EDUPORTAL_AGENT_MODEL", "").strip())
    elif backend == "vertex":
        credentials_configured = bool(vertex_key or vertex_project or os.environ.get("GOOGLE_APPLICATION_CREDENTIALS"))
    else:
        credentials_configured = bool(gemini_key)

    return {
        "sdk_installed": bool(in_proc_sdk or venv_sdk),
        "in_process_sdk": bool(in_proc_sdk),
        "venv_python_available": bool(venv_python),
        "backend": backend,
        "credentials_configured": credentials_configured,
        "setup_guide_url": AI_STUDIO_KEYS_URL,
        "ready_for_llm": bool((in_proc_sdk or venv_sdk) and credentials_configured),
    }


def _open_ro_db(
    db_path: str,
    *,
    role: str = "teacher",
    user_id: int | None = None,
    office_role: str | None = None,
):
    """Open strictly read-only connection (pooled Postgres when DATABASE_URL is set, else RO SQLite)."""
    import database as dbm

    if dbm.is_postgres():
        conn = dbm.connect()
        try:
            conn.execute("SET TRANSACTION READ ONLY")
            dbm.bind_rls_context(
                conn,
                {
                    "id": user_id,
                    "role": role or "anon",
                    "base_role": role or "anon",
                    "selected_office_role": office_role or "",
                },
            )
            return conn
        except Exception:
            conn.close()
            raise

    abs_path = os.path.abspath(db_path)
    conn = sqlite3.connect(f"file:{abs_path}?mode=ro", uri=True, timeout=5)
    conn.row_factory = sqlite3.Row
    return conn


def build_erp_tools(
    db_path: str,
    role: str,
    user_id: int | None = None,
    office_role: str | None = None,
) -> tuple[list[Any], list[str]]:
    """Build read-only, role-scoped custom tool callables for the Antigravity Agent."""
    role_clean = (role or "teacher").strip().lower()
    tools_called: list[str] = []

    def get_school_overview() -> str:
        """Read high-level school statistics, active academic session, and timetable status.

        Args:
            None. Uses the signed-in user's role scope from Fuleswari EduPortal.
        """
        import database as dbm

        tools_called.append("get_school_overview")
        if not dbm.is_postgres() and not os.path.isfile(db_path):
            return json.dumps({"error": "School database file not found."})
        conn = _open_ro_db(db_path, role=role_clean, user_id=user_id, office_role=office_role)
        try:
            settings_rows = conn.execute(
                "SELECT key, value FROM settings WHERE key IN ('school_name', 'academic_year', 'session_label')"
            ).fetchall()
            settings = {r["key"]: r["value"] for r in settings_rows}
            active_sess = conn.execute(
                "SELECT id, session_name AS label, start_date, end_date FROM academic_sessions WHERE is_active=1 LIMIT 1"
            ).fetchone()
            classes_count = conn.execute("SELECT COUNT(*) FROM classes").fetchone()[0]
            sections_count = conn.execute("SELECT COUNT(*) FROM sections").fetchone()[0]
            teachers_count = conn.execute("SELECT COUNT(*) FROM teachers").fetchone()[0]
            payload: dict[str, Any] = {
                "school_name": settings.get("school_name", "Fuleswari Girls' HS School"),
                "active_session": dict(active_sess) if active_sess else {"label": settings.get("academic_year", "")},
                "classes_count": classes_count,
                "sections_count": sections_count,
                "teachers_count": teachers_count,
                "caller_role": role_clean,
                "office_specialized_role": office_role or None,
            }
            if role_clean in STAFF_ANALYTICS_ROLES and _table_or_view_exists(conn, "erp_student_profiles"):
                payload["active_students_count"] = conn.execute(
                    "SELECT COUNT(*) FROM erp_student_profiles WHERE COALESCE(is_archived, 0)=0 AND COALESCE(status, 'ACTIVE')='ACTIVE'"
                ).fetchone()[0]
            if role_clean in STAFF_ANALYTICS_ROLES and _table_or_view_exists(conn, "v2_versions"):
                v2_cols = {r[1] for r in conn.execute("PRAGMA table_info(v2_versions)").fetchall()}
                sel_parts = ["name AS version_no", "state AS approval_status"]
                for col in ("submitted_at", "approved_at", "published_at", "is_frozen"):
                    if col in v2_cols:
                        sel_parts.append(col)
                tt_latest = conn.execute(
                    f"SELECT {', '.join(sel_parts)} FROM v2_versions ORDER BY id DESC LIMIT 1"
                ).fetchone()
                payload["latest_timetable_version"] = dict(tt_latest) if tt_latest else None
            if role_clean in ("super_admin", "principal") and _table_or_view_exists(conn, "erp_registration_requests"):
                payload["pending_registrations"] = conn.execute(
                    "SELECT COUNT(*) FROM erp_registration_requests WHERE status IN ('PENDING_APPROVAL', 'UNDER_VERIFICATION')"
                ).fetchone()[0]
            return json.dumps(payload, default=str)
        finally:
            conn.close()

    def get_timetable_analytics_and_workload(limit: int = 12) -> str:
        """Inspect master timetable approval/freeze state and teacher weekly workload summary.

        Args:
            limit: Maximum number of teacher workload rows to include (1 to 30).
        """
        tools_called.append("get_timetable_analytics_and_workload")
        if role_clean not in STAFF_ANALYTICS_ROLES:
            return json.dumps({"error": "Not permitted for this role.", "allowed_roles": sorted(STAFF_ANALYTICS_ROLES)})
        safe_limit = max(1, min(int(limit or 12), 30))
        conn = _open_ro_db(db_path, role=role_clean, user_id=user_id, office_role=office_role)
        try:
            import erp
            import tt_intelligence

            pending_cnt = 0
            pub_cnt = 0
            total_vers = 0
            is_frozen = False
            if _table_or_view_exists(conn, "v2_versions"):
                v2_cols = {r[1] for r in conn.execute("PRAGMA table_info(v2_versions)").fetchall()}
                pending_cnt = conn.execute(
                    "SELECT COUNT(*) FROM v2_versions WHERE state IN ('SUBMITTED_FOR_APPROVAL', 'UNDER_PRINCIPAL_REVIEW')"
                ).fetchone()[0]
                pub_cnt = conn.execute("SELECT COUNT(*) FROM v2_versions WHERE state='PUBLISHED'").fetchone()[0]
                total_vers = conn.execute("SELECT COUNT(*) FROM v2_versions").fetchone()[0]
                if "is_frozen" in v2_cols:
                    frozen_row = conn.execute(
                        "SELECT COALESCE(is_frozen, 0) AS is_frozen FROM v2_versions WHERE state='PUBLISHED' ORDER BY id DESC LIMIT 1"
                    ).fetchone()
                    is_frozen = bool(frozen_row["is_frozen"]) if frozen_row else False

            workloads = erp.compute_live_teacher_workloads(conn)
            qual = tt_intelligence.audit_timetable_quality(conn)
            summary_rows = [
                {
                    "teacher_name": w.get("name"),
                    "actual_weekly_periods": w.get("actual_weekly_periods"),
                    "section_coverage_periods": w.get("section_coverage_periods"),
                    "combined_periods": w.get("combined_periods"),
                    "practical_double_periods": w.get("practical_double_periods"),
                    "max_weekly_periods": w.get("max_weekly_periods"),
                }
                for w in workloads[:safe_limit]
            ]
            analytics = {
                "pending_approvals": int(pending_cnt or 0),
                "published_versions_count": int(pub_cnt or 0),
                "total_versions": int(total_vers or 0),
                "is_frozen": is_frozen,
                "teacher_conflicts": int(qual.get("hard_conflicts", 0) if isinstance(qual, dict) else 0),
                "missing_periods": int(qual.get("missing_periods", 0) if isinstance(qual, dict) else 0),
            }
            return json.dumps(
                {
                    "analytics": analytics,
                    "teacher_workloads_sample": summary_rows,
                    "total_teachers_counted": len(workloads),
                },
                default=str,
            )
        finally:
            conn.close()

    def get_attendance_and_pm_poshan_summary(target_date: str = "") -> str:
        """Read aggregate daily attendance counts and PM Poshan grain/oil stock balances.

        Args:
            target_date: Optional ISO date YYYY-MM-DD (defaults to today).
        """
        tools_called.append("get_attendance_and_pm_poshan_summary")
        if role_clean not in ATTENDANCE_POSHAN_ROLES:
            return json.dumps(
                {"error": "Attendance & PM Poshan summary is restricted to staff/admin/PM Poshan roles."}
            )
        date_str = (target_date or "").strip() or datetime.date.today().isoformat()
        conn = _open_ro_db(db_path, role=role_clean, user_id=user_id, office_role=office_role)
        try:
            stu_rows = conn.execute(
                "SELECT status, COUNT(*) AS cnt FROM erp_student_attendance WHERE att_date=? GROUP BY status",
                (date_str,),
            ).fetchall()
            staff_rows = conn.execute(
                "SELECT status, COUNT(*) AS cnt FROM erp_staff_attendance WHERE att_date=? GROUP BY status",
                (date_str,),
            ).fetchall()
            poshan_stock = conn.execute(
                "SELECT item_name, unit, ROUND(SUM(COALESCE(qty_in, 0) - COALESCE(qty_out, 0)), 2) AS closing_qty "
                "FROM erp_pm_stock_ledger GROUP BY item_name, unit ORDER BY item_name"
            ).fetchall()
            return json.dumps(
                {
                    "date": date_str,
                    "student_attendance": {r["status"]: r["cnt"] for r in stu_rows},
                    "staff_attendance": {r["status"]: r["cnt"] for r in staff_rows},
                    "pm_poshan_items": [dict(r) for r in poshan_stock[:12]],
                },
                default=str,
            )
        except sqlite3.OperationalError:
            # Fallback using simple safe aggregates if specific view differs
            stu_rows = conn.execute(
                "SELECT status, COUNT(*) AS cnt FROM erp_student_attendance WHERE att_date=? GROUP BY status",
                (date_str,),
            ).fetchall()
            staff_rows = conn.execute(
                "SELECT status, COUNT(*) AS cnt FROM erp_staff_attendance WHERE att_date=? GROUP BY status",
                (date_str,),
            ).fetchall()
            return json.dumps(
                {
                    "date": date_str,
                    "student_attendance": {r["status"]: r["cnt"] for r in stu_rows},
                    "staff_attendance": {r["status"]: r["cnt"] for r in staff_rows},
                },
                default=str,
            )
        finally:
            conn.close()

    def get_recent_school_notices(limit: int = 6) -> str:
        """Fetch recent school announcements and official circulars visible to the caller's role.

        Args:
            limit: Maximum number of notices to return (1 to 15).
        """
        tools_called.append("get_recent_school_notices")
        safe_limit = max(1, min(int(limit or 6), 15))
        conn = _open_ro_db(db_path, role=role_clean, user_id=user_id, office_role=office_role)
        try:
            if not _table_or_view_exists(conn, "erp_announcements"):
                return json.dumps({"announcements": []})
            rows = conn.execute(
                "SELECT title, category, audience, COALESCE(published_at, event_date, created_at) AS publish_date "
                "FROM erp_announcements WHERE COALESCE(publish_status, 'PUBLISHED')='PUBLISHED' ORDER BY id DESC LIMIT ?",
                (safe_limit * 2,),
            ).fetchall()
            allowed_aud = {"ALL", role_clean.upper()}
            if role_clean in STAFF_ANALYTICS_ROLES:
                allowed_aud.add("STAFF")
            filtered = []
            for r in rows:
                aud = (r["audience"] or "ALL").upper()
                if aud in allowed_aud or role_clean in ("super_admin", "principal", "office"):
                    filtered.append(dict(r))
                if len(filtered) >= safe_limit:
                    break
            return json.dumps({"announcements": filtered}, default=str)
        finally:
            conn.close()

    def get_erp_workflow_help(topic: str) -> str:
        """Get authoritative Fuleswari EduPortal SOP instructions for a school ERP workflow.

        Args:
            topic: Topic name such as timetable_approval, office_roles, substitutions, backups, or registration.
        """
        tools_called.append("get_erp_workflow_help")
        key = (topic or "").strip().lower()
        guides = {
            "timetable_approval": (
                "Academic In-Charge creates/edits drafts, validates conflicts, and submits to the Principal. "
                "Only the Principal can Approve, Reject/Return with remarks, Publish, or Freeze/Unfreeze the master timetable."
            ),
            "office_roles": (
                "Office users sign in on the main login page using their Office username and password, then choose their "
                "assigned Specialized ERP Role on /office/role-selection before opening the Office Dashboard."
            ),
            "substitutions": (
                "Open Timetable Hub & Substitutes -> Substitutions to assign a date-specific substitute without altering the "
                "published master timetable. Double-booking of substitute teachers is automatically blocked."
            ),
            "backups": (
                "Use Security & Settings -> Backups or `scripts/nightly_backup.py` to create verified .zip recovery bundles "
                "containing school.db, data/vault/, and manifest.json SHA-256 checksums."
            ),
            "registration": (
                "Applicants submit registrations from Create Account / Register with Employee ID and receive a Request ID. "
                "Only authorized administrators (Principal / Super Admin) can approve, reject, or request corrections."
            ),
        }
        matched = next((v for k, v in guides.items() if k in key or key in k), None)
        if not matched:
            return json.dumps({"available_topics": sorted(guides), "overview": guides})
        return json.dumps({"topic": key, "guidance": matched})

    tools = [
        get_school_overview,
        get_recent_school_notices,
        get_erp_workflow_help,
    ]
    if role_clean in STAFF_ANALYTICS_ROLES:
        tools.append(get_timetable_analytics_and_workload)
    if role_clean in ATTENDANCE_POSHAN_ROLES:
        tools.append(get_attendance_and_pm_poshan_summary)
    return tools, tools_called


def _table_or_view_exists(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type IN ('table', 'view') AND name=?",
        (name,),
    ).fetchone()
    return row is not None


def _build_system_instructions(role: str, full_name: str, office_role: str | None) -> str:
    return (
        "You are the **Fuleswari Smart Owl AI Assistant** for Fuleswari Girls' HS School, Sivasagar, Assam.\n"
        f"- Active authenticated user: {full_name or 'Portal User'} (role: {role}"
        + (f", office workspace: {office_role}" if office_role else "")
        + ").\n"
        "- Use the provided read-only ERP tools to answer questions accurately from live school records.\n"
        "- NEVER invent student grades, attendance numbers, timetable approvals, or financial figures.\n"
        "- Respect role boundaries: never suggest bypassing Principal timetable approval or administrator registration approval.\n"
        "- Keep responses concise, structured, and actionable."
    )


def _create_antigravity_config(
    *,
    tools: list[Any],
    system_instructions: str,
    status: dict[str, Any],
):
    from google.antigravity import (
        LiteRTAgentConfig,
        LocalAgentConfig,
        LocalOpenAIAgentConfig,
        types,
    )
    from google.antigravity.hooks import policy

    disabled = [
        types.BuiltinTools.RUN_COMMAND,
        types.BuiltinTools.CREATE_FILE,
        types.BuiltinTools.EDIT_FILE,
        types.BuiltinTools.LIST_DIR,
        types.BuiltinTools.SEARCH_DIR,
        types.BuiltinTools.FIND_FILE,
        types.BuiltinTools.VIEW_FILE,
        types.BuiltinTools.INVOKE_SUBAGENT,
        types.BuiltinTools.RUN_WORKFLOW,
        types.BuiltinTools.GENERATE_IMAGE,
        types.BuiltinTools.SEARCH_WEB,
        types.BuiltinTools.READ_URL_CONTENT,
        types.BuiltinTools.SCHEDULE,
    ]
    capabilities = types.CapabilitiesConfig(
        agent_behavior=types.AgentBehavior.AUTONOMOUS,
        enable_subagents=False,
        disabled_tools=disabled,
    )
    policies = [
        policy.deny("run_command"),
        policy.deny("create_file"),
        policy.deny("edit_file"),
        policy.allow("get_school_overview"),
        policy.allow("get_timetable_analytics_and_workload"),
        policy.allow("get_attendance_and_pm_poshan_summary"),
        policy.allow("get_recent_school_notices"),
        policy.allow("get_erp_workflow_help"),
    ]
    budget = types.BudgetConfig(
        max_model_calls=6,
        max_tool_calls=8,
        max_total_tokens=40_000,
    )
    model_override = os.environ.get("EDUPORTAL_AGENT_MODEL", "").strip() or None
    backend = status["backend"]

    if backend == "litert":
        model_path = os.path.expanduser(os.environ.get("EDUPORTAL_LITERT_MODEL", ""))
        return LiteRTAgentConfig(
            model_path=model_path,
            system_instructions=system_instructions,
            tools=tools,
            policies=policies,
            budget_config=budget,
        )
    if backend == "ollama":
        return LocalOpenAIAgentConfig(
            model=model_override or "gemma4:26b",
            base_url=os.environ.get("EDUPORTAL_LOCAL_URL", "http://localhost:11434/v1"),
            system_instructions=system_instructions,
            tools=tools,
            policies=policies,
            budget_config=budget,
        ).lightweight()
    if backend == "vertex":
        kwargs: dict[str, Any] = {
            "vertex": True,
            "system_instructions": system_instructions,
            "capabilities": capabilities,
            "tools": tools,
            "policies": policies,
            "budget_config": budget,
        }
        vkey = os.environ.get("EDUPORTAL_VERTEX_API_KEY", "").strip()
        if vkey:
            kwargs["api_key"] = vkey
        else:
            kwargs["project"] = os.environ.get("GOOGLE_CLOUD_PROJECT", "").strip() or None
            kwargs["location"] = os.environ.get("GOOGLE_CLOUD_LOCATION", "us-central1").strip()
        if model_override:
            kwargs["model"] = model_override
        return LocalAgentConfig(**kwargs)

    gemini_key = os.environ.get("GEMINI_API_KEY") or _load_dotenv_key("GEMINI_API_KEY")
    retry_cfg = types.RetryConfig(
        api_retry=types.ModelAPIRetryConfig(
            max_retries=1,
            initial_sleep_duration_ms=500,
        ),
        model_output_retry=types.ModelOutputRetryConfig(max_retries=1),
    )
    kwargs = {
        "api_key": gemini_key,
        "system_instructions": system_instructions,
        "capabilities": capabilities,
        "tools": tools,
        "policies": policies,
        "budget_config": budget,
        "retry_config": retry_cfg,
    }
    if model_override:
        kwargs["model"] = model_override
    return LocalAgentConfig(**kwargs)


async def run_antigravity_query(
    *,
    db_path: str,
    role: str,
    question: str,
    user_id: int | None = None,
    office_role: str | None = None,
    full_name: str = "",
) -> dict[str, Any]:
    """Run an interactive question through the Google Antigravity SDK Agent."""
    from google.antigravity import Agent

    status = get_assistant_status()
    tools, tools_called = build_erp_tools(
        db_path=db_path, role=role, user_id=user_id, office_role=office_role
    )
    sys_prompt = _build_system_instructions(role, full_name, office_role)
    cfg = _create_antigravity_config(
        tools=tools, system_instructions=sys_prompt, status=status
    )

    chunks: list[str] = []
    async with Agent(config=cfg) as agent:
        resp = await agent.chat(question)
        async for chunk in resp:
            if chunk:
                chunks.append(str(chunk))
        text_reply = "".join(chunks).strip()
        if not text_reply and hasattr(resp, "text"):
            text_reply = (await resp.text() or "").strip()
        usage_obj = getattr(agent.conversation, "total_usage", None)
        usage = {
            "prompt_token_count": getattr(usage_obj, "prompt_token_count", 0) if usage_obj else 0,
            "candidates_token_count": getattr(usage_obj, "candidates_token_count", 0) if usage_obj else 0,
            "thoughts_token_count": getattr(usage_obj, "thoughts_token_count", 0) if usage_obj else 0,
            "total_token_count": getattr(usage_obj, "total_token_count", 0) if usage_obj else 0,
        }

    return {
        "ok": True,
        "mode": "google_antigravity",
        "backend": status["backend"],
        "reply": text_reply or "No response returned by agent.",
        "tools_used": list(dict.fromkeys(tools_called)),
        "usage": usage,
        "setup": status,
    }


def build_role_snapshot_response(
    *,
    db_path: str,
    role: str,
    question: str,
    user_id: int | None = None,
    office_role: str | None = None,
) -> dict[str, Any]:
    """Provide a strictly read-only live ERP snapshot + setup instructions when LLM keys are unset."""
    status = get_assistant_status()
    tools, tools_called = build_erp_tools(
        db_path=db_path, role=role, user_id=user_id, office_role=office_role
    )
    tool_map = {fn.__name__: fn for fn in tools}

    overview = json.loads(tool_map["get_school_overview"]())
    notices = json.loads(tool_map["get_recent_school_notices"](3))

    q_lower = (question or "").lower()
    extra: dict[str, Any] = {}
    if ("timetable" in q_lower or "workload" in q_lower or "approval" in q_lower) and "get_timetable_analytics_and_workload" in tool_map:
        extra["timetable"] = json.loads(tool_map["get_timetable_analytics_and_workload"](8))
    if ("attendance" in q_lower or "poshan" in q_lower or "meal" in q_lower or "stock" in q_lower) and "get_attendance_and_pm_poshan_summary" in tool_map:
        extra["attendance_poshan"] = json.loads(tool_map["get_attendance_and_pm_poshan_summary"]())

    session_lbl = (overview.get("active_session") or {}).get("label") or "Current Session"
    lines = [
        f"Live ERP Snapshot for {overview.get('school_name', 'Fuleswari Girls HS School')} ({session_lbl}):",
        f"- Classes / Sections: {overview.get('classes_count', 0)} classes, {overview.get('sections_count', 0)} sections, {overview.get('teachers_count', 0)} faculty.",
    ]
    if "active_students_count" in overview:
        lines.append(f"- Active Students: {overview.get('active_students_count', 0)}")
    tt_ver = overview.get("latest_timetable_version")
    if tt_ver:
        lines.append(
            f"- Master Timetable: Version {tt_ver.get('version_no', 1)} ({tt_ver.get('approval_status', 'DRAFT')})."
        )
    if "pending_registrations" in overview:
        lines.append(f"- Pending Registration Requests: {overview.get('pending_registrations', 0)}")

    ann_list = notices.get("announcements") or []
    if ann_list:
        lines.append(f"- Latest Notice: {ann_list[0].get('title', '')} ({ann_list[0].get('publish_date', '')}).")

    if extra.get("timetable"):
        tt_a = extra["timetable"].get("analytics") or {}
        lines.append(
            f"- Timetable Readiness: {tt_a.get('teacher_conflicts', 0)} teacher conflicts, "
            f"{tt_a.get('missing_periods', 0)} missing periods."
        )
    if extra.get("attendance_poshan"):
        ap = extra["attendance_poshan"]
        lines.append(f"- Attendance ({ap.get('date')}): Students={ap.get('student_attendance', {})}, Staff={ap.get('staff_attendance', {})}.")

    if not status["credentials_configured"]:
        lines.append(
            f"Note: Conversational Google Antigravity AI requires setting GEMINI_API_KEY "
            f"(get a key at {AI_STUDIO_KEYS_URL}) or configuring a local LiteRT/Ollama backend."
        )

    return {
        "ok": True,
        "mode": "setup_required" if not status["ready_for_llm"] else "erp_snapshot",
        "backend": status["backend"],
        "reply": "\n".join(lines),
        "snapshot": {"overview": overview, "notices": ann_list, **extra},
        "tools_used": list(dict.fromkeys(tools_called)),
        "usage": None,
        "setup": status,
    }


def ask_assistant_sync(
    *,
    db_path: str,
    role: str,
    question: str,
    user_id: int | None = None,
    office_role: str | None = None,
    full_name: str = "",
) -> dict[str, Any]:
    """Synchronously execute an assistant query using Antigravity SDK or isolated .venv bridge."""
    status = get_assistant_status()
    if not status["ready_for_llm"]:
        return build_role_snapshot_response(
            db_path=db_path,
            role=role,
            question=question,
            user_id=user_id,
            office_role=office_role,
        )

    if status["in_process_sdk"]:
        try:
            return asyncio.run(
                asyncio.wait_for(
                    run_antigravity_query(
                        db_path=db_path,
                        role=role,
                        question=question,
                        user_id=user_id,
                        office_role=office_role,
                        full_name=full_name,
                    ),
                    timeout=25.0,
                )
            )
        except Exception as exc:
            fallback = build_role_snapshot_response(
                db_path=db_path,
                role=role,
                question=question,
                user_id=user_id,
                office_role=office_role,
            )
            fallback["mode"] = "fallback_after_error"
            fallback["agent_error"] = str(exc)
            return fallback

    venv_python = _resolve_venv_python()
    if not venv_python:
        return build_role_snapshot_response(
            db_path=db_path,
            role=role,
            question=question,
            user_id=user_id,
            office_role=office_role,
        )

    cmd = [
        venv_python,
        os.path.abspath(__file__),
        "--json",
        "--db",
        os.path.abspath(db_path),
        "--role",
        role,
        "--ask",
        question,
    ]
    if user_id is not None:
        cmd.extend(["--user-id", str(int(user_id))])
    if office_role:
        cmd.extend(["--office-role", office_role])
    if full_name:
        cmd.extend(["--full-name", full_name])

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=False)
        if proc.returncode == 0 and proc.stdout.strip():
            return json.loads(proc.stdout.strip())
    except Exception:
        pass

    fallback = build_role_snapshot_response(
        db_path=db_path,
        role=role,
        question=question,
        user_id=user_id,
        office_role=office_role,
    )
    fallback["mode"] = "fallback_after_error"
    return fallback


def _run_cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fuleswari EduPortal Google Antigravity Agent")
    parser.add_argument("--status", action="store_true", help="Print SDK and credential readiness")
    parser.add_argument("--db", default=os.environ.get("TT_DB", DEFAULT_DB_PATH), help="SQLite DB path")
    parser.add_argument("--role", default="principal", help="Caller role for scoped ERP tools")
    parser.add_argument("--user-id", type=int, default=None, help="Authenticated user ID")
    parser.add_argument("--office-role", default=None, help="Optional Office specialized role")
    parser.add_argument("--full-name", default="", help="Display name")
    parser.add_argument("--ask", default="", help="Single question to run")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    parser.add_argument("--interactive", action="store_true", help="Run interactive terminal loop")
    args = parser.parse_args(argv)

    if args.status:
        print(json.dumps(get_assistant_status(), indent=2))
        return 0

    if args.ask:
        result = ask_assistant_sync(
            db_path=args.db,
            role=args.role,
            question=args.ask,
            user_id=args.user_id,
            office_role=args.office_role,
            full_name=args.full_name,
        )
        if args.json:
            print(json.dumps(result))
        else:
            print(f"[{result.get('mode')}] {result.get('reply')}")
        return 0

    if args.interactive:
        print("Fuleswari Smart Owl AI Assistant (type 'exit' to quit)")
        while True:
            try:
                q = input("\nYou> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not q or q.lower() in ("exit", "quit"):
                break
            res = ask_assistant_sync(
                db_path=args.db,
                role=args.role,
                question=q,
                user_id=args.user_id,
                office_role=args.office_role,
                full_name=args.full_name,
            )
            print(f"\nSmart Owl [{res.get('mode')}]>\n{res.get('reply')}")
        return 0

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(_run_cli())
