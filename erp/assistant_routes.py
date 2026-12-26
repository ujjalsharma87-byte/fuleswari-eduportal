"""HTTP API routes exposing the Fuleswari EduPortal AI Agent Assistant."""

from __future__ import annotations

import eduportal_agent

from .foundation import log_audit


def _resolve_active_db_path(conn, dbm) -> str:
    row = conn.execute("PRAGMA database_list").fetchone()
    if row:
        try:
            path_val = row["file"] if isinstance(row, dict) or hasattr(row, "keys") else row[2]
        except Exception:
            path_val = ""
        if path_val:
            return path_val
    return getattr(dbm, "DB_PATH", eduportal_agent.DEFAULT_DB_PATH)


def register_assistant_routes(route, ApiError, dbm, EVERYONE):
    """Register read-only, role-scoped AI assistant endpoints."""

    @route("GET", "/api/erp/assistant/status", roles=EVERYONE)
    def assistant_status(req):
        db_path = _resolve_active_db_path(req.conn, dbm)
        status = eduportal_agent.get_assistant_status()
        tools, _ = eduportal_agent.build_erp_tools(
            db_path=db_path,
            role=req.user["role"],
            user_id=req.user["id"],
            office_role=req.user.get("active_office_role"),
        )
        status["role"] = req.user["role"]
        status["available_tools"] = [fn.__name__ for fn in tools]
        return status

    @route("POST", "/api/erp/assistant/ask", roles=EVERYONE)
    def assistant_ask(req):
        body = req.body or {}
        question = (body.get("question") or "").strip()
        if not question:
            raise ApiError(400, "Please enter a question for Smart Owl Assistant.")
        if len(question) > 1500:
            raise ApiError(400, "Question must be 1500 characters or fewer.")

        db_path = _resolve_active_db_path(req.conn, dbm)
        result = eduportal_agent.ask_assistant_sync(
            db_path=db_path,
            role=req.user["role"],
            question=question,
            user_id=req.user["id"],
            office_role=req.user.get("active_office_role"),
            full_name=req.user.get("full_name", ""),
        )
        log_audit(
            req.conn,
            user=req.user,
            module_code="assistant",
            action="ASSISTANT_QUERY",
            entity_type="assistant",
            summary=f"Smart Owl query ({result.get('mode')})",
            after={
                "mode": result.get("mode"),
                "backend": result.get("backend"),
                "tools_used": result.get("tools_used", []),
                "question_len": len(question),
            },
            ip=req.ip,
        )
        return result
