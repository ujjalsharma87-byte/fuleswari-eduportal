"""Security Phase 2: Persistent Login Throttling, Trusted Proxy Checks & Privileged TOTP MFA."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import struct
import time
from urllib.parse import quote

from . import foundation as ef

ACCT_WINDOW_SEC = 600
IP_WINDOW_SEC = 600
IP_MAX_FAILS = 25
ACCT_BACKOFF = {
    5: 30,
    6: 60,
    7: 120,
    8: 300,
    9: 600,
}
MFA_ALLOWED_ROLES = ("super_admin", "principal")


def ensure_auth_security_schema(conn: sqlite3.Connection) -> None:
    """Create persistent login-throttle and TOTP MFA tables idempotently (Migration 011)."""
    ef.ensure_erp_foundation(conn)
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS erp_login_throttles (
            bucket_key TEXT PRIMARY KEY,
            fail_count INTEGER NOT NULL DEFAULT 0,
            first_fail_at INTEGER NOT NULL DEFAULT 0,
            last_fail_at INTEGER NOT NULL DEFAULT 0,
            locked_until INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS erp_user_mfa (
            user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            totp_secret TEXT NOT NULL,
            enabled INTEGER NOT NULL DEFAULT 0,
            recovery_hashes_json TEXT NOT NULL DEFAULT '[]',
            enrolled_at TEXT DEFAULT CURRENT_TIMESTAMP,
            verified_at TEXT,
            last_used_step INTEGER NOT NULL DEFAULT 0
        );
        """
    )
    conn.execute(
        "INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)",
        ("011_sec_auth_hardening",),
    )


def trusted_proxies() -> set[str]:
    """Return configured trusted reverse-proxy IPs (defaults to loopback)."""
    raw = os.environ.get("TRUSTED_PROXIES", "127.0.0.1,::1")
    return {p.strip() for p in raw.split(",") if p.strip()}


def resolve_client_ip(remote_addr: str, headers) -> str:
    """Trust X-Forwarded-For only when the peer socket is in TRUSTED_PROXIES."""
    peer = str(remote_addr or "").strip()
    if peer in trusted_proxies() and headers:
        xff = str(headers.get("X-Forwarded-For") or "").split(",")[0].strip()
        if xff and len(xff) <= 64 and re.match(r"^[A-Za-z0-9.:_-]+$", xff):
            return xff
    return peer or "127.0.0.1"


def is_trusted_https(remote_addr: str, headers) -> bool:
    """Emit Secure/HSTS only when ERP_HTTPS=1 or X-Forwarded-Proto arrives from a trusted proxy."""
    if os.environ.get("ERP_HTTPS", "").strip() == "1":
        return True
    peer = str(remote_addr or "").strip()
    if peer in trusted_proxies() and headers:
        return str(headers.get("X-Forwarded-Proto") or "").strip().lower() == "https"
    return False


def _acct_bucket(username: str) -> str:
    return f"acct:{str(username or '').strip().lower()[:80]}"


def _ip_bucket(ip: str) -> str:
    return f"ip:{str(ip or '').strip()[:64]}"


def check_login_throttle(conn: sqlite3.Connection, ip: str, username: str) -> tuple[bool, int]:
    """Return (is_throttled, retry_after_seconds) across account and IP buckets."""
    ensure_auth_security_schema(conn)
    now = int(time.time())
    buckets = [_ip_bucket(ip)]
    uname = str(username or "").strip()
    if uname:
        buckets.append(_acct_bucket(uname))

    max_wait = 0
    for bk in buckets:
        row = conn.execute(
            "SELECT locked_until FROM erp_login_throttles WHERE bucket_key=?",
            (bk,),
        ).fetchone()
        if row and int(row["locked_until"] or 0) > now:
            max_wait = max(max_wait, int(row["locked_until"]) - now)
    return (max_wait > 0), max_wait


def _bump_bucket(conn: sqlite3.Connection, bucket_key: str, window_sec: int, *, is_account: bool) -> int:
    now = int(time.time())
    row = conn.execute(
        "SELECT fail_count, first_fail_at, locked_until FROM erp_login_throttles WHERE bucket_key=?",
        (bucket_key,),
    ).fetchone()
    if not row or (now - int(row["first_fail_at"] or 0) > window_sec and int(row["locked_until"] or 0) <= now):
        fail_count = 1
        first_fail = now
    else:
        fail_count = int(row["fail_count"] or 0) + 1
        first_fail = int(row["first_fail_at"] or now)

    lock_sec = 0
    if is_account:
        if fail_count >= 10:
            lock_sec = 600
        elif fail_count >= 5:
            lock_sec = ACCT_BACKOFF.get(fail_count, 30)
    else:
        if fail_count >= IP_MAX_FAILS:
            lock_sec = 600

    locked_until = max(int(row["locked_until"] or 0) if row else 0, (now + lock_sec) if lock_sec else 0)
    conn.execute(
        """INSERT INTO erp_login_throttles (bucket_key, fail_count, first_fail_at, last_fail_at, locked_until)
           VALUES (?,?,?,?,?)
           ON CONFLICT(bucket_key) DO UPDATE SET
             fail_count=excluded.fail_count,
             first_fail_at=excluded.first_fail_at,
             last_fail_at=excluded.last_fail_at,
             locked_until=excluded.locked_until""",
        (bucket_key, fail_count, first_fail, now, locked_until),
    )
    return max(0, locked_until - now)


def record_login_failure(conn: sqlite3.Connection, ip: str, username: str) -> int:
    """Persist failed attempt in account & IP buckets and return active retry_after."""
    ensure_auth_security_schema(conn)
    wait = _bump_bucket(conn, _ip_bucket(ip), IP_WINDOW_SEC, is_account=False)
    if str(username or "").strip():
        wait = max(wait, _bump_bucket(conn, _acct_bucket(username), ACCT_WINDOW_SEC, is_account=True))
    return wait


def clear_login_throttle(conn: sqlite3.Connection, ip: str, username: str) -> None:
    """Clear per-account throttle and gently decay IP bucket upon valid authentication."""
    ensure_auth_security_schema(conn)
    if str(username or "").strip():
        conn.execute("DELETE FROM erp_login_throttles WHERE bucket_key=?", (_acct_bucket(username),))
    ip_bk = _ip_bucket(ip)
    row = conn.execute("SELECT fail_count FROM erp_login_throttles WHERE bucket_key=?", (ip_bk,)).fetchone()
    if row:
        nxt = max(0, int(row["fail_count"] or 0) - 1)
        if nxt == 0:
            conn.execute("DELETE FROM erp_login_throttles WHERE bucket_key=?", (ip_bk,))
        else:
            conn.execute(
                "UPDATE erp_login_throttles SET fail_count=?, locked_until=0 WHERE bucket_key=?",
                (nxt, ip_bk),
            )


def generate_totp_secret() -> str:
    """Generate a 160-bit Base32 TOTP shared secret."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def totp_code(secret_b32: str, for_time: int | None = None, period: int = 30, digits: int = 6) -> str:
    """Compute RFC 6238 TOTP code (HMAC-SHA1) for the given Base32 secret."""
    clean = re.sub(r"[^A-Z2-7]", "", str(secret_b32 or "").upper())
    pad_len = (-len(clean)) % 8
    key = base64.b32decode(clean + ("=" * pad_len), casefold=True)
    ts = int(time.time()) if for_time is None else int(for_time)
    step = ts // int(period)
    msg = struct.pack(">Q", step)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    binary = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(binary % (10 ** int(digits))).zfill(int(digits))


def verify_totp(
    secret_b32: str,
    code: str,
    *,
    last_used_step: int = 0,
    window: int = 1,
    now: int | None = None,
    period: int = 30,
) -> tuple[bool, int]:
    """Verify 6-digit TOTP with +/-window skew tolerance and replay step guard."""
    cleaned = re.sub(r"\s+", "", str(code or ""))
    if not re.match(r"^\d{6}$", cleaned):
        return False, 0
    ts = int(time.time()) if now is None else int(now)
    cur_step = ts // int(period)
    for delta in range(-int(window), int(window) + 1):
        step = cur_step + delta
        if step <= int(last_used_step or 0):
            continue
        expected = totp_code(secret_b32, for_time=step * int(period), period=period, digits=6)
        if hmac.compare_digest(cleaned, expected):
            return True, step
    return False, 0


def _hash_recovery(code: str) -> str:
    norm = re.sub(r"[^A-Z0-9]", "", str(code or "").upper())
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()


def is_mfa_enabled(conn: sqlite3.Connection, user_id: int) -> bool:
    ensure_auth_security_schema(conn)
    row = conn.execute("SELECT enabled FROM erp_user_mfa WHERE user_id=?", (int(user_id),)).fetchone()
    return bool(row and int(row["enabled"] or 0) == 1)


def get_mfa_status(conn: sqlite3.Connection, user_id: int) -> dict:
    ensure_auth_security_schema(conn)
    row = conn.execute("SELECT * FROM erp_user_mfa WHERE user_id=?", (int(user_id),)).fetchone()
    if not row:
        return {"enabled": False, "pending": False, "enrolled_at": "", "verified_at": "", "recovery_codes_remaining": 0}
    try:
        hashes = json.loads(row["recovery_hashes_json"] or "[]")
    except Exception:
        hashes = []
    enabled = int(row["enabled"] or 0) == 1
    return {
        "enabled": enabled,
        "pending": not enabled,
        "enrolled_at": row["enrolled_at"] or "",
        "verified_at": row["verified_at"] or "",
        "recovery_codes_remaining": len(hashes),
    }


def begin_mfa_enrollment(conn: sqlite3.Connection, user: dict, issuer: str = "Fuleswari EduPortal") -> dict:
    """Create or rotate a pending TOTP secret for a privileged user."""
    ensure_auth_security_schema(conn)
    if (user or {}).get("role") not in MFA_ALLOWED_ROLES:
        raise PermissionError("MFA enrollment is restricted to Super Administrator and Principal accounts.")
    secret = generate_totp_secret()
    uid = int(user["id"])
    existing = conn.execute("SELECT enabled FROM erp_user_mfa WHERE user_id=?", (uid,)).fetchone()
    if existing and int(existing["enabled"] or 0) == 1:
        raise ValueError("Two-factor authentication is already enabled on this account.")
    conn.execute(
        """INSERT INTO erp_user_mfa (user_id, totp_secret, enabled, recovery_hashes_json, enrolled_at, verified_at, last_used_step)
           VALUES (?,?,0,'[]',CURRENT_TIMESTAMP,NULL,0)
           ON CONFLICT(user_id) DO UPDATE SET
             totp_secret=excluded.totp_secret,
             enabled=0,
             recovery_hashes_json='[]',
             enrolled_at=CURRENT_TIMESTAMP,
             verified_at=NULL,
             last_used_step=0""",
        (uid, secret),
    )
    account = str(user.get("username") or f"user-{uid}")
    uri = f"otpauth://totp/{quote(issuer)}:{quote(account)}?secret={secret}&issuer={quote(issuer)}&digits=6&period=30"
    return {"secret": secret, "otpauth_uri": uri, "issuer": issuer, "account": account}


def confirm_mfa_enrollment(conn: sqlite3.Connection, user: dict, code: str, *, ip: str = "") -> dict:
    """Verify the first TOTP token, activate MFA, and return 6 single-use recovery codes."""
    ensure_auth_security_schema(conn)
    uid = int(user["id"])
    row = conn.execute("SELECT * FROM erp_user_mfa WHERE user_id=?", (uid,)).fetchone()
    if not row:
        raise ValueError("Start MFA setup before verifying a code.")
    ok, step = verify_totp(row["totp_secret"], code, last_used_step=int(row["last_used_step"] or 0))
    if not ok:
        raise ValueError("Invalid 6-digit verification code. Check device time and try again.")
    recovery_codes = [f"{secrets.token_hex(2).upper()}-{secrets.token_hex(2).upper()}" for _ in range(6)]
    recovery_hashes = [_hash_recovery(rc) for rc in recovery_codes]
    conn.execute(
        """UPDATE erp_user_mfa
           SET enabled=1, recovery_hashes_json=?, verified_at=CURRENT_TIMESTAMP, last_used_step=?
           WHERE user_id=?""",
        (json.dumps(recovery_hashes), step, uid),
    )
    ef.log_audit(
        conn, user=user, module_code="security", action="MFA_ENABLED",
        entity_type="users", entity_id=str(uid),
        summary=f"Enabled TOTP 2FA on privileged account {user.get('username')}", ip=ip,
    )
    return {"enabled": True, "recovery_codes": recovery_codes}


def verify_user_mfa(conn: sqlite3.Connection, user_id: int, code: str) -> tuple[bool, str]:
    """Validate either a fresh TOTP code (updating replay step) or an unused recovery code."""
    ensure_auth_security_schema(conn)
    uid = int(user_id)
    row = conn.execute("SELECT * FROM erp_user_mfa WHERE user_id=? AND enabled=1", (uid,)).fetchone()
    if not row:
        return True, "not_enabled"
    ok, step = verify_totp(row["totp_secret"], code, last_used_step=int(row["last_used_step"] or 0))
    if ok:
        conn.execute("UPDATE erp_user_mfa SET last_used_step=? WHERE user_id=?", (step, uid))
        return True, "totp"

    # Fallback: single-use recovery code (e.g. A1B2-C3D4)
    cand_hash = _hash_recovery(code)
    try:
        hashes = json.loads(row["recovery_hashes_json"] or "[]")
    except Exception:
        hashes = []
    for idx, stored in enumerate(hashes):
        if hmac.compare_digest(cand_hash, str(stored)):
            remaining = hashes[:idx] + hashes[idx + 1:]
            conn.execute(
                "UPDATE erp_user_mfa SET recovery_hashes_json=? WHERE user_id=?",
                (json.dumps(remaining), uid),
            )
            return True, "recovery"
    return False, "invalid"


def disable_mfa(
    conn: sqlite3.Connection,
    user: dict,
    current_password: str,
    verify_pw_fn,
    *,
    keep_token_hash: str = "",
    ip: str = "",
) -> dict:
    """Disable MFA after re-authenticating current password; revoke other active sessions."""
    ensure_auth_security_schema(conn)
    uid = int(user["id"])
    u_row = conn.execute("SELECT password_hash FROM users WHERE id=?", (uid,)).fetchone()
    if not u_row or not verify_pw_fn(str(current_password or ""), u_row["password_hash"]):
        raise ValueError("Current password is incorrect.")
    conn.execute("DELETE FROM erp_user_mfa WHERE user_id=?", (uid,))
    if keep_token_hash:
        conn.execute("DELETE FROM sessions WHERE user_id=? AND token_hash<>?", (uid, keep_token_hash))
    else:
        conn.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
    ef.log_audit(
        conn, user=user, module_code="security", action="MFA_DISABLED",
        entity_type="users", entity_id=str(uid),
        summary=f"Disabled TOTP 2FA on account {user.get('username')}", ip=ip,
    )
    return {"enabled": False}
