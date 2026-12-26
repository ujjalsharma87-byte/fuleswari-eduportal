"""Authorised Shiksha Portal Integration Interface & Server-Side Verification Tokens.

IMPORTANT:
- This module defines a strict server-side integration contract for retrieving and
  verifying teacher Employee IDs from an official, authorised Shiksha Portal API.
- It NEVER scrapes external portals, NEVER stores or requests user Shiksha Portal
  passwords, NEVER exposes API tokens to frontend code, and NEVER fabricates fake
  Employee IDs when no authorised external connector is configured.
- When official API credentials/endpoints are absent, callers must keep verification
  pending and route registration through the authorised Administrator Verification
  fallback workflow.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
from abc import ABC, abstractmethod
from typing import Any


TOKEN_TTL_SECONDS = 900  # 15 minutes


class ShikshaIntegrationError(Exception):
    """Structured error carrying HTTP status code and machine-readable reason."""

    def __init__(self, status: int, message: str, *, code: str = "SHIKSHA_ERROR", extra: dict | None = None):
        super().__init__(message)
        self.status = status
        self.message = message
        self.code = code
        self.extra = dict(extra or {})


def ensure_shiksha_schema(conn: sqlite3.Connection) -> None:
    """Create audit table for external Shiksha Portal lookup & verification attempts."""
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS erp_shiksha_verifications (
            id INTEGER PRIMARY KEY,
            lookup_ref TEXT NOT NULL UNIQUE,
            provider_name TEXT NOT NULL,
            status TEXT NOT NULL CHECK (
                status IN ('VERIFIED','NOT_CONFIGURED','NOT_FOUND','ERROR','CONSUMED')
            ),
            request_name TEXT DEFAULT '',
            employee_id TEXT DEFAULT '' COLLATE NOCASE,
            official_name TEXT DEFAULT '',
            designation TEXT DEFAULT '',
            school_posting TEXT DEFAULT '',
            employment_status TEXT DEFAULT '',
            payload_hash TEXT DEFAULT '',
            error_message TEXT DEFAULT '',
            requested_ip TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            consumed_at TEXT DEFAULT ''
        );

        CREATE INDEX IF NOT EXISTS idx_shiksha_lookup_ref ON erp_shiksha_verifications(lookup_ref);
        CREATE INDEX IF NOT EXISTS idx_shiksha_emp_id ON erp_shiksha_verifications(employee_id);
        """
    )


class ShikshaPortalProvider(ABC):
    """Interface that any authorised Shiksha Portal / Government Registry adapter must implement."""

    provider_name: str = "Shiksha Portal Official Connector"

    @abstractmethod
    def is_configured(self) -> bool:
        """Return True only when an official endpoint and server-side authorisation exist."""

    @abstractmethod
    def missing_requirements(self) -> list[str]:
        """Describe what API endpoint/authorisation configuration is still required."""

    @abstractmethod
    def lookup_teacher(self, query: dict[str, str], *, school_context: dict[str, str]) -> dict[str, Any]:
        """Query the authorised Shiksha API and return verified teacher identity fields.

        Expected return keys when verified:
            employee_id (str), official_name (str), designation (str),
            school_posting (str), employment_status (str)
        Raise ShikshaIntegrationError on lookup failure or not-found.
        """


class ShikshaPortalHttpAdapter(ShikshaPortalProvider):
    """HTTPS REST client adapter backed exclusively by server environment variables."""

    provider_name = "Assam Shiksha Setu / Official Teacher Registry API"

    def _config(self) -> tuple[str, str, str, float]:
        base_url = os.environ.get("SHIKSHA_PORTAL_API_BASE_URL", "").strip().rstrip("/")
        token = os.environ.get("SHIKSHA_PORTAL_API_TOKEN", "").strip()
        lookup_path = os.environ.get("SHIKSHA_PORTAL_LOOKUP_PATH", "/api/v1/teachers/verify").strip() or "/api/v1/teachers/verify"
        if not lookup_path.startswith("/"):
            lookup_path = "/" + lookup_path
        try:
            timeout = max(2.0, min(20.0, float(os.environ.get("SHIKSHA_PORTAL_TIMEOUT_SEC", "8"))))
        except Exception:
            timeout = 8.0
        return base_url, token, lookup_path, timeout

    def is_configured(self) -> bool:
        base_url, token, _, _ = self._config()
        if not base_url or not token:
            return False
        parsed = urllib.parse.urlparse(base_url)
        is_local = parsed.hostname in ("127.0.0.1", "localhost")
        return parsed.scheme == "https" or (parsed.scheme == "http" and is_local)

    def missing_requirements(self) -> list[str]:
        base_url, token, _, _ = self._config()
        missing: list[str] = []
        if not base_url:
            missing.append("Official authorised Shiksha Portal API HTTPS endpoint URL")
        else:
            parsed = urllib.parse.urlparse(base_url)
            if parsed.scheme != "https" and parsed.hostname not in ("127.0.0.1", "localhost"):
                missing.append("Shiksha Portal API endpoint URL must use HTTPS")
        if not token:
            missing.append("Authorised institutional API authorisation / credentials on server")
        return missing

    def lookup_teacher(self, query: dict[str, str], *, school_context: dict[str, str]) -> dict[str, Any]:
        if not self.is_configured():
            raise ShikshaIntegrationError(
                503,
                "Official Shiksha Portal API integration is not configured on this server.",
                code="INTEGRATION_NOT_CONFIGURED",
                extra={"missing_requirements": self.missing_requirements()},
            )

        base_url, token, lookup_path, timeout = self._config()
        endpoint = base_url + lookup_path
        payload = {
            "full_name": query.get("full_name", ""),
            "date_of_birth": query.get("dob", ""),
            "mobile": query.get("mobile", ""),
            "verification_reference": query.get("reference_code", ""),
            "school_udise": school_context.get("udise_code", ""),
            "school_name": school_context.get("school_name", ""),
        }
        req = urllib.request.Request(
            endpoint,
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "Authorization": f"Bearer {token}",
                "User-Agent": "FuleswariEduPortal/1.0",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                data = json.loads(raw or "{}")
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                raise ShikshaIntegrationError(
                    502,
                    "Authorised Shiksha Portal gateway rejected institutional credentials.",
                    code="SHIKSHA_AUTH_FAILED",
                )
            if exc.code == 404:
                raise ShikshaIntegrationError(
                    404,
                    "No matching teacher record was found on the Shiksha Portal for these details.",
                    code="TEACHER_NOT_FOUND",
                )
            raise ShikshaIntegrationError(
                502,
                f"Shiksha Portal service returned HTTP {exc.code}.",
                code="SHIKSHA_UPSTREAM_ERROR",
            )
        except Exception as exc:
            raise ShikshaIntegrationError(
                502,
                f"Unable to reach authorised Shiksha Portal service ({exc}).",
                code="SHIKSHA_CONNECTION_ERROR",
            )

        emp_id = str(data.get("employee_id") or data.get("teacher_code") or "").strip()
        official_name = str(data.get("official_name") or data.get("teacher_name") or data.get("full_name") or "").strip()
        if not emp_id or not official_name:
            raise ShikshaIntegrationError(
                502,
                "Shiksha Portal response was incomplete (missing Employee ID or Official Teacher Name).",
                code="SHIKSHA_INVALID_RESPONSE",
            )

        return {
            "employee_id": emp_id,
            "official_name": official_name,
            "designation": str(data.get("designation") or "").strip(),
            "school_posting": str(data.get("school_posting") or data.get("school_name") or "").strip(),
            "employment_status": str(data.get("employment_status") or "REGULAR").strip().upper(),
        }


_DEFAULT_PROVIDER = ShikshaPortalHttpAdapter()
_ACTIVE_PROVIDER: ShikshaPortalProvider | None = None


def set_shiksha_provider(provider: ShikshaPortalProvider | None) -> None:
    """Register or clear a custom ShikshaPortalProvider (for authorised plugins or tests)."""
    global _ACTIVE_PROVIDER
    _ACTIVE_PROVIDER = provider


def get_shiksha_provider() -> ShikshaPortalProvider:
    return _ACTIVE_PROVIDER if _ACTIVE_PROVIDER is not None else _DEFAULT_PROVIDER


def _hmac_secret(conn: sqlite3.Connection) -> bytes:
    env_sec = os.environ.get("SHIKSHA_TOKEN_SIGNING_SECRET", "").strip()
    if env_sec:
        return env_sec.encode("utf-8")
    row = conn.execute("SELECT value FROM settings WHERE key='shiksha_hmac_secret'").fetchone()
    if row and row["value"]:
        return str(row["value"]).encode("utf-8")
    fresh = secrets.token_hex(32)
    conn.execute(
        "INSERT OR REPLACE INTO settings (key, value) VALUES ('shiksha_hmac_secret', ?)",
        (fresh,),
    )
    return fresh.encode("utf-8")


def _b64u_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64u_decode(val: str) -> bytes:
    pad = "=" * (-len(val) % 4)
    return base64.urlsafe_b64decode(val + pad)


def sign_verification_token(conn: sqlite3.Connection, payload: dict[str, Any]) -> str:
    body = dict(payload)
    body["exp"] = int(time.time()) + TOKEN_TTL_SECONDS
    raw = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    b64 = _b64u_encode(raw)
    sig = hmac.new(_hmac_secret(conn), b64.encode("ascii"), hashlib.sha256).digest()
    return f"{b64}.{_b64u_encode(sig)}"


def verify_verification_token(conn: sqlite3.Connection, token: str) -> dict[str, Any]:
    ensure_shiksha_schema(conn)
    raw_tok = str(token or "").strip()
    if "." not in raw_tok:
        raise ShikshaIntegrationError(403, "Invalid or missing Shiksha verification token.", code="INVALID_TOKEN")
    b64, sig_b64 = raw_tok.split(".", 1)
    expected = _b64u_encode(hmac.new(_hmac_secret(conn), b64.encode("ascii"), hashlib.sha256).digest())
    if not hmac.compare_digest(sig_b64, expected):
        raise ShikshaIntegrationError(403, "Shiksha verification token signature check failed.", code="TAMPERED_TOKEN")
    try:
        payload = json.loads(_b64u_decode(b64).decode("utf-8"))
    except Exception:
        raise ShikshaIntegrationError(403, "Malformed Shiksha verification token.", code="INVALID_TOKEN")
    if int(payload.get("exp") or 0) < int(time.time()):
        raise ShikshaIntegrationError(403, "Shiksha verification token has expired. Please retrieve details again.", code="EXPIRED_TOKEN")

    lookup_ref = str(payload.get("lookup_ref") or "").strip()
    row = conn.execute(
        "SELECT * FROM erp_shiksha_verifications WHERE lookup_ref=?",
        (lookup_ref,),
    ).fetchone()
    if not row or row["status"] != "VERIFIED":
        raise ShikshaIntegrationError(403, "Shiksha verification record is invalid, revoked, or already consumed.", code="UNVERIFIED_LOOKUP")
    if str(row["employee_id"] or "").strip().lower() != str(payload.get("employee_id") or "").strip().lower():
        raise ShikshaIntegrationError(403, "Employee ID mismatch against server verification log.", code="TOKEN_MISMATCH")
    return {
        "lookup_id": row["id"],
        "lookup_ref": lookup_ref,
        "provider_name": row["provider_name"],
        "employee_id": row["employee_id"],
        "official_name": row["official_name"],
        "designation": row["designation"],
        "school_posting": row["school_posting"],
        "employment_status": row["employment_status"],
    }


def _school_context(conn: sqlite3.Connection) -> dict[str, str]:
    school_name = "Fuleswari Girls HS School, Sivasagar, Assam"
    udise_code = os.environ.get("SHIKSHA_PORTAL_SCHOOL_UDISE", "").strip()
    try:
        r = conn.execute("SELECT value FROM settings WHERE key='school_name'").fetchone()
        if r and r["value"]:
            school_name = str(r["value"]).strip()
    except Exception:
        pass
    if not udise_code:
        try:
            sp = conn.execute("SELECT udise_code FROM erp_school_profile LIMIT 1").fetchone()
            if sp and sp["udise_code"]:
                udise_code = str(sp["udise_code"]).strip()
        except Exception:
            pass
    return {"school_name": school_name, "udise_code": udise_code}


def get_integration_status(conn: sqlite3.Connection) -> dict[str, Any]:
    """Return non-secret status of the Shiksha Portal Employee ID integration."""
    ensure_shiksha_schema(conn)
    provider = get_shiksha_provider()
    connected = bool(provider.is_configured())
    missing = [] if connected else list(provider.missing_requirements())
    ctx = _school_context(conn)
    return {
        "ok": True,
        "connected": connected,
        "status": "CONNECTED" if connected else "NOT_CONFIGURED",
        "mode": "SHIKSHA_PORTAL" if connected else "ADMIN_VERIFICATION_FALLBACK",
        "provider_name": provider.provider_name,
        "school_name": ctx["school_name"],
        "school_udise_configured": bool(ctx["udise_code"]),
        "missing_requirements": missing,
        "message": (
            "Authorised Shiksha Portal integration is connected and ready for read-only Employee ID retrieval."
            if connected
            else "Official Shiksha Portal API integration is not currently connected. Employee ID auto-retrieval is unavailable; Teacher registrations are routed with Employee ID verification kept pending for authorised Administrator verification."
        ),
    }


def lookup_employee_from_shiksha(conn: sqlite3.Connection, data: dict[str, Any], *, ip: str = "") -> dict[str, Any]:
    """Validate identity inputs, call authorised Shiksha provider if configured, and audit outcome."""
    ensure_shiksha_schema(conn)
    if any(k in data for k in ("shiksha_password", "portal_password", "password")):
        raise ShikshaIntegrationError(
            400,
            "External Shiksha Portal passwords must never be submitted or stored here.",
            code="FORBIDDEN_CREDENTIAL_INPUT",
        )

    full_name = str(data.get("full_name") or "").strip()
    dob = str(data.get("dob") or data.get("date_of_birth") or "").strip()
    mobile = str(data.get("mobile") or "").strip()
    ref_code = str(data.get("reference_code") or "").strip()

    if not full_name or len(full_name) < 2:
        raise ShikshaIntegrationError(400, "Enter your Full Name before requesting Shiksha Portal Employee ID retrieval.", code="MISSING_NAME")
    if not (mobile or dob or ref_code):
        raise ShikshaIntegrationError(
            400,
            "Enter your Date of Birth, registered Mobile Number, or Shiksha Verification Reference to verify identity.",
            code="MISSING_IDENTITY_FACTORS",
        )

    provider = get_shiksha_provider()
    lookup_ref = f"SHK-{int(time.time())}-{secrets.token_hex(4).upper()}"
    ctx = _school_context(conn)

    if not provider.is_configured():
        missing = list(provider.missing_requirements())
        err_msg = (
            "Official Shiksha Portal API connector is not available on this server. "
            "Employee ID cannot be auto-retrieved electronically; please submit your registration for Administrator Verification."
        )
        conn.execute(
            """INSERT INTO erp_shiksha_verifications
               (lookup_ref, provider_name, status, request_name, error_message, requested_ip)
               VALUES (?, ?, 'NOT_CONFIGURED', ?, ?, ?)""",
            (lookup_ref, provider.provider_name, full_name, err_msg, ip),
        )
        conn.commit()
        raise ShikshaIntegrationError(
            503,
            err_msg,
            code="INTEGRATION_NOT_CONFIGURED",
            extra={
                "connected": False,
                "fallback_mode": "ADMIN_VERIFICATION_FALLBACK",
                "missing_requirements": missing,
                "lookup_ref": lookup_ref,
            },
        )

    try:
        res = provider.lookup_teacher(
            {"full_name": full_name, "dob": dob, "mobile": mobile, "reference_code": ref_code},
            school_context=ctx,
        )
    except ShikshaIntegrationError as exc:
        st_code = "NOT_FOUND" if exc.status == 404 else "ERROR"
        conn.execute(
            """INSERT INTO erp_shiksha_verifications
               (lookup_ref, provider_name, status, request_name, error_message, requested_ip)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (lookup_ref, provider.provider_name, st_code, full_name, exc.message, ip),
        )
        conn.commit()
        raise

    emp_id = str(res.get("employee_id") or "").strip()
    official_name = str(res.get("official_name") or "").strip()
    designation = str(res.get("designation") or "").strip()
    school_posting = str(res.get("school_posting") or "").strip()
    emp_status = str(res.get("employment_status") or "REGULAR").strip().upper()

    if school_posting and "fuleswari" not in school_posting.lower() and ctx["udise_code"] and ctx["udise_code"] not in school_posting:
        err_msg = f"Shiksha Portal record belongs to '{school_posting}', which does not match this institution."
        conn.execute(
            """INSERT INTO erp_shiksha_verifications
               (lookup_ref, provider_name, status, request_name, employee_id, official_name, school_posting, error_message, requested_ip)
               VALUES (?, ?, 'ERROR', ?, ?, ?, ?, ?, ?)""",
            (lookup_ref, provider.provider_name, full_name, emp_id, official_name, school_posting, err_msg, ip),
        )
        conn.commit()
        raise ShikshaIntegrationError(403, err_msg, code="SCHOOL_MISMATCH")

    payload_hash = hashlib.sha256(
        json.dumps(
            {
                "employee_id": emp_id,
                "official_name": official_name,
                "designation": designation,
                "school_posting": school_posting,
                "employment_status": emp_status,
            },
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()

    conn.execute(
        """INSERT INTO erp_shiksha_verifications
           (lookup_ref, provider_name, status, request_name, employee_id, official_name, designation,
            school_posting, employment_status, payload_hash, requested_ip)
           VALUES (?, ?, 'VERIFIED', ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            lookup_ref,
            provider.provider_name,
            full_name,
            emp_id,
            official_name,
            designation,
            school_posting or ctx["school_name"],
            emp_status,
            payload_hash,
            ip,
        ),
    )
    token = sign_verification_token(
        conn,
        {
            "lookup_ref": lookup_ref,
            "employee_id": emp_id,
            "official_name": official_name,
            "designation": designation,
            "school_posting": school_posting or ctx["school_name"],
            "employment_status": emp_status,
        },
    )
    conn.commit()
    return {
        "ok": True,
        "connected": True,
        "status": "SHIKSHA_VERIFIED",
        "verification_source": "SHIKSHA_PORTAL",
        "provider_name": provider.provider_name,
        "lookup_ref": lookup_ref,
        "employee_id": emp_id,
        "official_name": official_name,
        "designation": designation,
        "school_posting": school_posting or ctx["school_name"],
        "employment_status": emp_status,
        "verification_token": token,
        "expires_in_seconds": TOKEN_TTL_SECONDS,
    }
