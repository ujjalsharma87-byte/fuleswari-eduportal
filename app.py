"""Green Valley Higher Secondary School - Timetable Management System.

Zero-dependency web server (Python standard library only):
  * JSON REST API with session-cookie authentication & role-based access control
  * SQLite storage, conflict-free timetable editing and auto-generation
  * Excel (.xlsx) export
Run:  python app.py            (then open http://localhost:8000)
      python app.py --reset    (recreate the database with sample data)
"""
import base64
import datetime
import hashlib
import hmac
import http.cookies
import json
import mimetypes
import os
import re
import secrets
import sqlite3
import sys
import threading
import time
import traceback
import webbrowser
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlparse

import admin_modules
import class9_engine
import database as dbm
import db_health
import erp
import hs_engine
import scheduler
import tt_intelligence
import v2_engine
from xlsx_writer import Workbook

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
SCHOOL_NAME = "Fuleswari Girls’ HS School, Sivasagar"
SESSION_TTL = 8 * 3600

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
PERIODS = [
    {"no": 1, "start": "08:00", "end": "08:45"}, {"no": 2, "start": "08:45", "end": "09:30"},
    {"no": 3, "start": "09:30", "end": "10:15"}, {"no": 4, "start": "10:15", "end": "11:00"},
    {"no": 5, "start": "11:30", "end": "12:15"}, {"no": 6, "start": "12:15", "end": "13:00"},
    {"no": 7, "start": "13:00", "end": "13:45"}, {"no": 8, "start": "13:45", "end": "14:30"},
]
BREAK = {"after": 4, "label": "Upper Primary Recess", "start": "11:00", "end": "11:30"}
BREAK2 = {"enabled": True, "after": 6, "label": "Secondary Recess", "start": "13:00", "end": "13:15"}

ADMIN_ROLES = ("super_admin", "principal")
AUDIT_READERS = ("super_admin", "principal", "auditor")
STAFF = ("super_admin", "principal", "academic", "office")
EDITORS = ("super_admin", "principal", "academic")
TT_EDITORS = ("super_admin", "academic")
EVERYONE = (
    "super_admin", "principal", "academic", "office", "teacher",
    "pm_poshan", "librarian", "student", "parent", "auditor",
)
ROLE_LABELS = {
    "super_admin": "Super Administrator",
    "principal": "Principal",
    "academic": "Academic In-Charge",
    "office": "Office Staff",
    "teacher": "Teacher",
    "pm_poshan": "PM POSHAN",
    "librarian": "Librarian",
    "student": "Student",
    "parent": "Parent / Guardian",
    "auditor": "Auditor / Inspector",
}
WING_LABELS = {"secondary": "Secondary (VI–X)", "hs": "Higher Secondary (XI–XII)", "all": "All Wings"}
PDF_MIME = "application/pdf"


class ApiError(Exception):
    def __init__(self, status, message, extra=None):
        super().__init__(message)
        self.status = status
        self.message = message
        self.extra = extra or {}


class FileResult:
    def __init__(self, data, filename, ctype):
        self.data, self.filename, self.ctype = data, filename, ctype


XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class Req:
    def __init__(self, conn, user, query, body, ip, user_agent="", path="", method="", is_https=False):
        self.conn, self.user, self.query, self.body, self.ip = conn, user, query, body, ip
        self.user_agent = user_agent
        self.path = path
        self.method = method
        self.is_https = is_https
        self.cookies = []
        self._audit_login_fail = None

    def require(self, *roles):
        if not self.user or self.user["role"] not in roles:
            raise ApiError(403, "You do not have permission to perform this action.")


ROUTES = []


def route(method, pattern, roles=EVERYONE, perm=None):
    def deco(fn):
        ROUTES.append((method, re.compile("^" + pattern + "$"), fn, roles, perm))
        return fn
    return deco


def rows(cur):
    return [dict(r) for r in cur.fetchall()]


def one(conn, sql, args=()):
    r = conn.execute(sql, args).fetchone()
    return dict(r) if r else None


# --------------------------------------------------------------------------- validation
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def clean(body, spec):
    """spec: key -> (label, type, required, extra)"""
    out = {}
    for key, (label, typ, required, extra) in spec.items():
        val = body.get(key)
        if isinstance(val, str):
            val = val.strip()
        if val is None or val == "":
            if required:
                raise ApiError(400, f"{label} is required.")
            out[key] = None
            continue
        if typ == "str":
            val = str(val)
            if len(val) > extra:
                raise ApiError(400, f"{label} must be at most {extra} characters.")
        elif typ == "int":
            try:
                val = int(val)
            except (TypeError, ValueError):
                raise ApiError(400, f"{label} must be a number.")
            lo, hi = extra
            if not lo <= val <= hi:
                raise ApiError(400, f"{label} must be between {lo} and {hi}.")
        elif typ == "email":
            val = str(val)
            if len(val) > 120 or not EMAIL_RE.match(val):
                raise ApiError(400, f"{label} is not a valid email address.")
        elif typ == "color":
            if not COLOR_RE.match(str(val)):
                raise ApiError(400, f"{label} must be a hex colour like #4f46e5.")
        out[key] = val
    return out


def friendly_integrity(err):
    msg = str(err)
    pgcode = str(getattr(err, "pgcode", "") or "")
    cname = str(getattr(err, "constraint_name", "") or "").lower()
    if "UNIQUE" in msg or pgcode == "23505" or "duplicate key" in msg.lower():
        if "subjects.code" in msg or "subjects_code" in cname or "subjects_code" in msg:
            return "A subject with this code and category (Core / Optional) already exists."
        if "classes.name" in msg or "classes_name" in cname or "classes_name" in msg:
            return "A class with this name already exists."
        if "sections.class_id" in msg or "sections_class_id" in cname or "sections_class_id" in msg:
            return "This class already has a section with that name."
        if "assignments.subject_id" in msg or "assignments_subject_id" in cname or "assignments_subject_id" in msg:
            return "This subject is already assigned to a teacher for this section."
        if "users.username" in msg or "users_username" in cname or "users_username" in msg:
            return "That username is already taken."
        if "users.teacher_id" in msg or "users_teacher_id" in cname or "users_teacher_id" in msg:
            return "This teacher already has a login account."
        if "timetable.teacher_id" in msg or "timetable_teacher_id" in cname or "timetable_teacher_id" in msg:
            return "Conflict: the teacher already has another class in one of these periods."
        if "timetable.section_id" in msg or "timetable_section_id" in cname or "timetable_section_id" in msg:
            return "Conflict: the section already has a class in one of these periods."
        return "Duplicate entry."
    if "FOREIGN KEY" in msg or pgcode == "23503":
        return "Referenced record does not exist."
    if "CHECK" in msg or pgcode == "23514":
        return "Invalid value supplied."
    return "Database constraint violated."


# --------------------------------------------------------------------------- auth
LOGIN_FAILS = {}
LOGIN_LOCK = threading.Lock()


def _token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def public_user(u):
    wing = (u["wing"] if "wing" in u.keys() and u["wing"] else "all")
    role = u["role"]
    base_role = u.get("base_role") or role
    label = ROLE_LABELS[role]
    if role == "academic" and wing in ("secondary", "hs"):
        label = f"Academic In-Charge ({WING_LABELS[wing]})"
    return {
        "id": u["id"],
        "username": u["username"],
        "full_name": u["full_name"],
        "official_teacher_name": u.get("official_teacher_name") or "",
        "account_full_name": u.get("account_full_name") or u["full_name"],
        "employee_code": u.get("employee_code") or "",
        "name_mismatch_detected": bool(u.get("name_mismatch_detected")),
        "role": role,
        "base_role": base_role,
        "selected_office_role": u.get("selected_office_role") or "",
        "role_label": label,
        "wing": wing,
        "wing_label": WING_LABELS.get(wing, "All Wings"),
        "teacher_id": u["teacher_id"],
    }


def _user_wing(req):
    if req.user and req.user["role"] == "academic":
        w = req.user["wing"] if "wing" in req.user.keys() and req.user["wing"] else "all"
        if w in ("secondary", "hs"):
            return w
    return "all"


def _infer_wing(name, explicit=None):
    if explicit in ("secondary", "hs"):
        return explicit
    s = str(name or "").upper()
    if re.search(r"\b(XI|XII|11|12|HS|HIGHER\s+SECONDARY)\b", s):
        return "hs"
    return "secondary"


def _check_wing_access(req, target_wing, action="modify"):
    uw = _user_wing(req)
    if uw in ("secondary", "hs") and target_wing != uw:
        my_lbl = WING_LABELS[uw]
        other_lbl = WING_LABELS.get(target_wing, target_wing)
        raise ApiError(
            403,
            f"Wing access denied: You are Academic In-Charge for {my_lbl}. "
            f"Only the {other_lbl} Academic In-Charge can {action} classes in {other_lbl}."
        )


def _cookie_attrs(req, max_age):
    sec = "; Secure" if (getattr(req, "is_https", False) or os.environ.get("ERP_HTTPS", "").strip() == "1") else ""
    return f"Path=/; HttpOnly; SameSite=Strict{sec}; Max-Age={max_age}"


@route("POST", "/api/login", roles=None)
def login(req):
    erp.ensure_auth_security_schema(req.conn)
    now = time.time()
    username = str(req.body.get("username", "")).strip()
    password = str(req.body.get("password", ""))
    role = str(req.body.get("role", ""))
    totp_input = str(req.body.get("totp_code", "")).strip()
    throttled, retry_after = erp.check_login_throttle(req.conn, req.ip, username)
    if throttled:
        req._audit_login_fail = (None, username[:80], role[:40], f"Rate limited ({retry_after}s remaining)")
        raise ApiError(
            429,
            f"Too many failed attempts. Please wait {retry_after} seconds and try again.",
            extra={"retry_after": retry_after},
        )
    if not username or not password:
        raise ApiError(400, "Please enter your username and password.")
    if role not in ROLE_LABELS:
        raise ApiError(400, "Please choose a valid role.")
    u = one(req.conn, "SELECT * FROM users WHERE username=?", (username,))
    ok = u is not None and dbm.verify_password(password, u["password_hash"])
    if not u:
        dbm.verify_password(password, dbm.hash_password("timing-equaliser"))
    if not ok or not u["active"]:
        reason = "Invalid username or password" if not ok else "Account disabled"
        req._record_throttle = (req.ip, username)
        req._audit_login_fail = (u["id"] if u else None, username, role, reason)
        raise ApiError(401, "Invalid username or password.")
    base_role = u["role"]
    is_office_login = role == "office" and base_role in erp.OFFICE_PORTAL_ROLES
    if base_role != role and not is_office_login:
        req._record_throttle = (req.ip, username)
        req._audit_login_fail = (u["id"], username, role, f"Role mismatch (actual={base_role})")
        raise ApiError(403, "Invalid username, password, or selected role.")
    if erp.is_mfa_enabled(req.conn, u["id"]):
        if not totp_input:
            raise ApiError(401, "Two-factor authentication code is required.", extra={"mfa_required": True})
        mfa_ok, mfa_method = erp.verify_user_mfa(req.conn, u["id"], totp_input)
        if not mfa_ok:
            req._record_throttle = (req.ip, username)
            req._audit_login_fail = (u["id"], username, role, "Invalid MFA code")
            raise ApiError(401, "Invalid two-factor authentication code.", extra={"mfa_required": True})
    erp.clear_login_throttle(req.conn, req.ip, username)
    assigned_office = erp.get_user_assigned_office_roles(req.conn, u["id"], base_role)
    assigned_codes = {r["role_code"] for r in assigned_office}
    initial_sel = "" if is_office_login else (base_role if base_role in assigned_codes else "")
    token = secrets.token_urlsafe(32)
    rls_user = dict(u)
    rls_user["selected_office_role"] = initial_sel
    rls_user["assigned_office_roles"] = [r["role_code"] for r in assigned_office]
    dbm.bind_rls_context(req.conn, rls_user)
    req.conn.execute("DELETE FROM sessions WHERE expires_at < ?", (int(now),))
    req.conn.execute(
        "INSERT INTO sessions (token_hash, user_id, expires_at, ip_address, user_agent, selected_office_role, created_at) "
        "VALUES (?,?,?,?,?,?,CURRENT_TIMESTAMP)",
        (_token_hash(token), u["id"], int(now) + SESSION_TTL, req.ip, req.user_agent[:240], initial_sel),
    )
    req.conn.execute("UPDATE users SET last_login_at=CURRENT_TIMESTAMP WHERE id=?", (u["id"],))
    erp.log_login_event(
        req.conn, user_id=u["id"], username=u["username"], role=base_role,
        event_type="LOGIN_SUCCESS", ip=req.ip, user_agent=req.user_agent, detail="Signed in via password",
    )
    erp.log_audit(
        req.conn, user=u, module_code="security", action="LOGIN_SUCCESS",
        entity_type="users", entity_id=str(u["id"]), summary=f"User {u['username']} signed in", ip=req.ip,
    )
    req.cookies.append(f"sid={token}; {_cookie_attrs(req, SESSION_TTL)}")
    u = erp.resolve_canonical_user_identity(req.conn, u)
    pu = public_user(u)
    pu["permissions"] = {} if (is_office_login and (not assigned_office or base_role not in assigned_codes or len(assigned_office) > 1)) else erp.get_user_permissions(req.conn, u["role"])
    pu["mfa_enabled"] = erp.is_mfa_enabled(req.conn, u["id"])
    pu["assigned_office_roles"] = assigned_office
    pu["office_portal_entry"] = is_office_login
    return {"user": pu}


def _validate_password(password: str, label: str = "Password"):
    if (
        len(password) < 8
        or re.search(r"\s", password)
        or not re.search(r"[A-Za-z]", password)
        or not re.search(r"[0-9]", password)
        or not re.search(r"[^A-Za-z0-9\s]", password)
    ):
        raise ApiError(
            400,
            f"{label} must be at least 8 characters (no spaces) and include letters (A–Z), numbers (0–9), and a special character (e.g. @ # $ !, like School@2026).",
        )


@route("POST", "/api/register", roles=None)
def register(req):
    raise ApiError(
        403,
        "Public self-registration is disabled for school security. Please ask the Principal or Super Administrator to create your account.",
    )


@route("POST", "/api/logout", roles=None)
def logout(req):
    erp.ensure_erp_foundation(req.conn)
    if req.user:
        req.conn.execute("DELETE FROM sessions WHERE token_hash=?", (req.user["_token_hash"],))
        erp.log_login_event(
            req.conn, user_id=req.user["id"], username=req.user["username"], role=req.user["role"],
            event_type="LOGOUT", ip=req.ip, user_agent=req.user_agent, detail="Signed out",
        )
        erp.log_audit(
            req.conn, user=req.user, module_code="security", action="LOGOUT",
            entity_type="users", entity_id=str(req.user["id"]), summary=f"User {req.user['username']} signed out", ip=req.ip,
        )
    req.cookies.append(f"sid=; {_cookie_attrs(req, 0)}")
    return {"ok": True}


# --------------------------------------------------------------------------- secure password reset (OTP + single-use token)
RESET_TTL_SECONDS = 600          # 10-minute OTP & reset-token expiry
RESET_MAX_ATTEMPTS = 5           # Max 5 OTP verification tries per issued code
RESET_REQ_HISTORY = {}           # ip -> [timestamps]
RESET_LOCK = threading.Lock()


def _mask_destination(email=None, phone=None, username=""):
    if email and "@" in email:
        local, dom = email.split("@", 1)
        m_local = (local[0] + "***" + local[-1]) if len(local) > 2 else (local[0] + "***")
        return f"{m_local}@{dom}"
    if phone and len(phone) >= 4:
        return f"***-***-{phone[-4:]}"
    return f"registered account ({username[:2]}***)" if username else "registered email/mobile"


def _find_user_for_reset(conn, identifier):
    ident = str(identifier or "").strip()
    if not ident:
        return None
    u_cols = {r[1] for r in conn.execute("PRAGMA table_info(users)").fetchall()}
    email_expr = "u.email" if "email" in u_cols else "NULL"
    return one(
        conn,
        f"""SELECT u.*, COALESCE({email_expr}, t.email) AS contact_email, t.phone AS contact_phone
            FROM users u
            LEFT JOIN teachers t ON t.id = u.teacher_id
            WHERE LOWER(u.username) = LOWER(?)
               OR (COALESCE({email_expr}, t.email) IS NOT NULL AND LOWER(COALESCE({email_expr}, t.email)) = LOWER(?))
               OR (t.phone IS NOT NULL AND t.phone = ?)
            LIMIT 1""",
        (ident, ident, ident),
    )


@route("POST", "/api/password-reset/request", roles=None)
def password_reset_request(req):
    """Step 1: Anti-enumeration password reset initiation. Never leaks OTP or account existence."""
    erp.ensure_erp_foundation(req.conn)
    now = int(time.time())
    with RESET_LOCK:
        hist = [t for t in RESET_REQ_HISTORY.get(req.ip, []) if now - t < 600]
        if len(hist) >= 8:
            raise ApiError(429, "Too many password reset requests from this device. Please wait 10 minutes and try again.")
        hist.append(now)
        RESET_REQ_HISTORY[req.ip] = hist

    identifier = str(req.body.get("identifier") or "").strip()
    if not identifier or len(identifier) < 2:
        raise ApiError(400, "Please enter your registered username, email address, or mobile number.")

    u = _find_user_for_reset(req.conn, identifier)
    # Equalize timing regardless of whether an active account exists
    dbm.verify_password("anti-enumeration-pad", dbm.hash_password("pad"))

    if u and u["active"]:
        # Preserve an already-issued active admin reset code; otherwise issue one without exposing it publicly.
        existing = one(
            req.conn,
            "SELECT id FROM password_resets WHERE user_id=? AND used_at IS NULL AND expires_at > ? ORDER BY id DESC LIMIT 1",
            (u["id"], now),
        )
        if not existing:
            otp = f"{secrets.randbelow(900000) + 100000:06d}"
            req.conn.execute(
                """INSERT INTO password_resets
                   (user_id, otp_hash, attempts, max_attempts, expires_at, request_ip)
                   VALUES (?,?,0,?,?,?)""",
                (u["id"], _token_hash(otp), RESET_MAX_ATTEMPTS, now + RESET_TTL_SECONDS, req.ip),
            )
        erp.log_audit(
            req.conn, actor_username=u["username"], actor_role=u["role"],
            module_code="security", action="PASSWORD_RESET_REQUESTED",
            entity_type="users", entity_id=str(u["id"]),
            summary="Password reset initiated via portal", ip=req.ip,
        )

    return {
        "ok": True,
        "message": "If an active account matches that identifier, please obtain your 6-digit verification code from the Principal or Super Administrator.",
        "expires_in_seconds": RESET_TTL_SECONDS,
        "max_attempts": RESET_MAX_ATTEMPTS,
    }


@route("POST", "/api/password-reset/verify", roles=None)
def password_reset_verify(req):
    """Step 2: Validate the 6-digit OTP with constant-time comparison, attempt limiting & expiry check."""
    now = int(time.time())
    identifier = str(req.body.get("identifier") or "").strip()
    otp = re.sub(r"\s+", "", str(req.body.get("otp") or ""))
    if not identifier:
        raise ApiError(400, "Account identifier is missing. Please restart the password reset process.")
    if not re.match(r"^\d{6}$", otp):
        raise ApiError(400, "Please enter a valid 6-digit numeric OTP code.")

    u = _find_user_for_reset(req.conn, identifier)
    if not u or not u["active"]:
        raise ApiError(400, "Invalid or expired OTP verification request.")

    rec = one(
        req.conn,
        """SELECT * FROM password_resets
           WHERE user_id=? AND used_at IS NULL
           ORDER BY id DESC LIMIT 1""",
        (u["id"],),
    )
    if not rec:
        raise ApiError(400, "No active OTP request found. Please request a new OTP.")
    if now > rec["expires_at"]:
        req.conn.execute("UPDATE password_resets SET used_at=? WHERE id=?", (now, rec["id"]))
        raise ApiError(410, "This OTP has expired (10-minute limit). Please request a new OTP.")
    if rec["attempts"] >= rec["max_attempts"]:
        req.conn.execute("UPDATE password_resets SET used_at=? WHERE id=?", (now, rec["id"]))
        raise ApiError(429, "Maximum OTP verification attempts (5) exceeded. For your security, please request a new OTP.")

    candidate_hash = _token_hash(otp)
    if not hmac.compare_digest(candidate_hash, rec["otp_hash"]):
        new_attempts = rec["attempts"] + 1
        req.conn.execute("UPDATE password_resets SET attempts=? WHERE id=?", (new_attempts, rec["id"]))
        rem = max(0, rec["max_attempts"] - new_attempts)
        if rem == 0:
            req.conn.execute("UPDATE password_resets SET used_at=? WHERE id=?", (now, rec["id"]))
            raise ApiError(429, "Invalid OTP code. Maximum attempts (5) reached — this OTP is now locked. Please request a new OTP.")
        raise ApiError(400, f"Invalid OTP code. Please check and try again ({rem} attempt{'s' if rem != 1 else ''} remaining).")

    # OTP verified! Issue a single-use cryptographic reset token for Step 3
    reset_token = secrets.token_urlsafe(32)
    req.conn.execute(
        "UPDATE password_resets SET reset_token_hash=?, verified_at=? WHERE id=?",
        (_token_hash(reset_token), now, rec["id"]),
    )
    return {
        "ok": True,
        "message": "OTP verified successfully. You may now set your new password.",
        "reset_token": reset_token,
        "username": u["username"],
        "expires_in_seconds": max(60, rec["expires_at"] - now),
    }


@route("POST", "/api/password-reset/confirm", roles=None)
def password_reset_confirm(req):
    """Step 3: Validate single-use reset token, enforce password policy, hash with PBKDF2-SHA256 & revoke old sessions."""
    now = int(time.time())
    reset_token = str(req.body.get("reset_token") or "").strip()
    new_password = str(req.body.get("new_password") or "")
    confirm_password = str(req.body.get("confirm_password") or "")

    if not reset_token:
        raise ApiError(400, "Reset session token is missing. Please verify your OTP first.")
    if not new_password or not confirm_password:
        raise ApiError(400, "Please enter and confirm your new password.")
    if new_password != confirm_password:
        raise ApiError(400, "New password and Confirm password do not match.")
    _validate_password(new_password, "New password")

    token_hash = _token_hash(reset_token)
    rec = one(
        req.conn,
        "SELECT * FROM password_resets WHERE reset_token_hash=? LIMIT 1",
        (token_hash,),
    )
    if not rec or not rec["verified_at"]:
        raise ApiError(400, "Invalid password reset token. Please restart the password reset process.")
    if rec["used_at"] is not None:
        raise ApiError(400, "This password reset token has already been used. Please sign in with your new password.")
    if now > rec["expires_at"]:
        req.conn.execute("UPDATE password_resets SET used_at=? WHERE id=?", (now, rec["id"]))
        raise ApiError(410, "Your password reset session has expired. Please request a new OTP.")

    u = one(req.conn, "SELECT * FROM users WHERE id=?", (rec["user_id"],))
    if not u or not u["active"]:
        raise ApiError(400, "Account is no longer active.")

    # Prevent reusing the exact same current password
    if dbm.verify_password(new_password, u["password_hash"]):
        raise ApiError(400, "Your new password must be different from your previous password.")

    # 1. Hash new password with PBKDF2-HMAC-SHA256 (200,000 iterations + 16-byte random salt)
    req.conn.execute(
        "UPDATE users SET password_hash=? WHERE id=?",
        (dbm.hash_password(new_password), u["id"]),
    )
    # 2. Mark token used (single-use) & invalidate any other reset records for this user
    req.conn.execute(
        "UPDATE password_resets SET used_at=? WHERE user_id=? AND used_at IS NULL",
        (now, u["id"]),
    )
    # 3. Revoke all active sessions for this user across all devices
    req.conn.execute("DELETE FROM sessions WHERE user_id=?", (u["id"],))
    erp.ensure_erp_foundation(req.conn)
    erp.log_login_event(
        req.conn, user_id=u["id"], username=u["username"], role=u["role"],
        event_type="PASSWORD_RESET", ip=req.ip, user_agent=req.user_agent, detail="Password reset via verified code",
    )
    erp.log_audit(
        req.conn, user=u, module_code="security", action="PASSWORD_RESET",
        entity_type="users", entity_id=str(u["id"]), summary=f"Password reset completed for {u['username']}", ip=req.ip,
    )
    with LOGIN_LOCK:
        LOGIN_FAILS.pop(req.ip, None)

    return {
        "ok": True,
        "username": u["username"],
        "role": u["role"],
        "message": f"Password for '{u['username']}' has been reset successfully. All previous sessions have been invalidated.",
    }


def get_school_name(conn):
    r = one(conn, "SELECT value FROM settings WHERE key='school_name'")
    return r["value"] if r and r["value"] else SCHOOL_NAME


def ensure_timings_schema(conn):
    cols = {r[1] for r in conn.execute("PRAGMA table_info(classes)").fetchall()}
    if "start_time" not in cols:
        conn.execute("ALTER TABLE classes ADD COLUMN start_time TEXT DEFAULT '08:00'")
    if "end_time" not in cols:
        conn.execute("ALTER TABLE classes ADD COLUMN end_time TEXT DEFAULT '14:30'")
    if "recess_time" not in cols:
        conn.execute("ALTER TABLE classes ADD COLUMN recess_time TEXT DEFAULT '11:00 - 11:30'")
    if "wing" not in cols:
        conn.execute("ALTER TABLE classes ADD COLUMN wing TEXT DEFAULT 'secondary'")
        for row in conn.execute("SELECT id, name FROM classes").fetchall():
            conn.execute("UPDATE classes SET wing=? WHERE id=?", (_infer_wing(row["name"]), row["id"]))
    u_cols = {r[1] for r in conn.execute("PRAGMA table_info(users)").fetchall()}
    if "wing" not in u_cols:
        conn.execute("ALTER TABLE users ADD COLUMN wing TEXT DEFAULT 'all'")
    if "email" not in u_cols:
        conn.execute("ALTER TABLE users ADD COLUMN email TEXT")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS password_resets (
            id INTEGER PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            otp_hash TEXT NOT NULL,
            reset_token_hash TEXT UNIQUE,
            attempts INTEGER NOT NULL DEFAULT 0,
            max_attempts INTEGER NOT NULL DEFAULT 5,
            expires_at INTEGER NOT NULL,
            verified_at INTEGER,
            used_at INTEGER,
            request_ip TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS docusign_envelopes (
            id INTEGER PRIMARY KEY,
            envelope_id TEXT NOT NULL UNIQUE,
            transaction_id TEXT NOT NULL UNIQUE,
            target_type TEXT NOT NULL,
            target_id INTEGER NOT NULL DEFAULT 0,
            target_label TEXT NOT NULL,
            recipient_name TEXT NOT NULL,
            recipient_email TEXT NOT NULL,
            recipient_role TEXT NOT NULL DEFAULT 'Principal / Approver',
            email_subject TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'sent',
            is_simulated INTEGER NOT NULL DEFAULT 1,
            environment TEXT NOT NULL DEFAULT 'simulated',
            status_history TEXT NOT NULL DEFAULT '[]',
            created_by TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    sec_cols = {r[1] for r in conn.execute("PRAGMA table_info(sections)").fetchall()}
    if "class_teacher_id" not in sec_cols:
        conn.execute("ALTER TABLE sections ADD COLUMN class_teacher_id INTEGER REFERENCES teachers(id) ON DELETE SET NULL")
    sub_cols = {r[1] for r in conn.execute("PRAGMA table_info(subjects)").fetchall()}
    if "subject_type" not in sub_cols:
        conn.execute("ALTER TABLE subjects ADD COLUMN subject_type TEXT DEFAULT 'Core'")
    if "applicable_classes" not in sub_cols:
        conn.execute("ALTER TABLE subjects ADD COLUMN applicable_classes TEXT DEFAULT 'All Classes'")
    # Migrate subjects table if it still has standalone UNIQUE on `code` so same subject can exist as both Core & Optional/Elective
    sub_ddl_row = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='subjects'").fetchone()
    sub_ddl = (sub_ddl_row[0] if sub_ddl_row else "") or ""
    if "UNIQUE (code, subject_type)" not in sub_ddl:
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute("""
            CREATE TABLE subjects_new (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                code TEXT NOT NULL COLLATE NOCASE,
                color TEXT NOT NULL DEFAULT '#6366f1',
                subject_type TEXT NOT NULL DEFAULT 'Core',
                applicable_classes TEXT NOT NULL DEFAULT 'All Classes',
                UNIQUE (code, subject_type)
            )
        """)
        conn.execute("""
            INSERT INTO subjects_new (id, name, code, color, subject_type, applicable_classes)
            SELECT id, name, code, color,
                   COALESCE(NULLIF(subject_type, ''), 'Core'),
                   COALESCE(NULLIF(applicable_classes, ''), 'All Classes')
            FROM subjects
        """)
        conn.execute("DROP TABLE subjects")
        conn.execute("ALTER TABLE subjects_new RENAME TO subjects")
        conn.execute("PRAGMA foreign_keys = ON")
    # Migrate timetable table to support Simultaneous Optional Subject blocks
    # (allows multiple Optional subjects in the same (section_id, day, period) & combined IX Optional batches,
    #  while strict teacher/core conflict validation is enforced by scheduler.validate_timetable & _clash_all)
    tt_ddl_row = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='timetable'").fetchone()
    tt_ddl = (tt_ddl_row[0] if tt_ddl_row else "") or ""
    if "UNIQUE (section_id, day, period, assignment_id)" not in tt_ddl:
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute("""
            CREATE TABLE timetable_new (
                id INTEGER PRIMARY KEY,
                section_id INTEGER NOT NULL REFERENCES sections(id) ON DELETE CASCADE,
                day INTEGER NOT NULL CHECK (day BETWEEN 0 AND 5),
                period INTEGER NOT NULL CHECK (period BETWEEN 1 AND 8),
                assignment_id INTEGER NOT NULL REFERENCES assignments(id) ON DELETE CASCADE,
                teacher_id INTEGER NOT NULL REFERENCES teachers(id) ON DELETE CASCADE,
                UNIQUE (section_id, day, period, assignment_id)
            )
        """)
        conn.execute("""
            INSERT OR IGNORE INTO timetable_new (id, section_id, day, period, assignment_id, teacher_id)
            SELECT id, section_id, day, period, assignment_id, teacher_id FROM timetable
        """)
        conn.execute("DROP TABLE timetable")
        conn.execute("ALTER TABLE timetable_new RENAME TO timetable")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_tt_assignment ON timetable(assignment_id)")
        conn.execute("PRAGMA foreign_keys = ON")
    conn.commit()


def sync_timings(conn):
    r = one(conn, "SELECT value FROM settings WHERE key='timings_json'")
    if not r or not r["value"]:
        return {"periods": PERIODS, "break": BREAK, "break2": BREAK2}
    try:
        data = json.loads(r["value"])
        if isinstance(data.get("periods"), list) and len(data["periods"]) >= 1:
            PERIODS[:] = [
                {"no": idx + 1, "start": str(p.get("start") or "08:00"), "end": str(p.get("end") or "08:45")}
                for idx, p in enumerate(data["periods"])
            ]
            scheduler.PERIODS = len(PERIODS)
        if isinstance(data.get("break"), dict):
            b = data["break"]
            BREAK.update({
                "after": max(1, min(len(PERIODS) - 1, int(b.get("after", 4)))),
                "label": str(b.get("label") or "1st Recess").strip() or "1st Recess",
                "start": str(b.get("start") or "11:00").strip(),
                "end": str(b.get("end") or "11:30").strip(),
            })
        if isinstance(data.get("break2"), dict):
            b2 = data["break2"]
            BREAK2.update({
                "enabled": bool(b2.get("enabled", False)),
                "after": max(1, min(len(PERIODS) - 1, int(b2.get("after", 6)))),
                "label": str(b2.get("label") or "2nd Recess").strip() or "2nd Recess",
                "start": str(b2.get("start") or "13:00").strip(),
                "end": str(b2.get("end") or "13:15").strip(),
            })
    except Exception:
        pass
    return {"periods": PERIODS, "break": BREAK, "break2": BREAK2}


@route("GET", "/api/settings/timings", roles=EVERYONE)
def get_timings_api(req):
    return sync_timings(req.conn)


@route("PUT", "/api/settings/timings", roles=TT_EDITORS)
def set_timings_api(req):
    raw_periods = req.body.get("periods")
    raw_break = req.body.get("break") or {}
    raw_break2 = req.body.get("break2") or {}
    if not isinstance(raw_periods, list) or not (1 <= len(raw_periods) <= 12):
        raise ApiError(400, "Please provide between 1 and 12 class periods.")
    time_rx = re.compile(r"^\d{2}:\d{2}$")
    clean_periods = []
    for idx, p in enumerate(raw_periods):
        if not isinstance(p, dict):
            raise ApiError(400, f"Invalid format for class period {idx + 1}.")
        st = str(p.get("start") or "").strip()
        et = str(p.get("end") or "").strip()
        if not (time_rx.match(st) and time_rx.match(et)):
            raise ApiError(400, f"Class Period {idx + 1}: start and end times must be in HH:MM format.")
        if st >= et:
            raise ApiError(400, f"Class Period {idx + 1}: end time ({et}) must be after start time ({st}).")
        clean_periods.append({"no": idx + 1, "start": st, "end": et})

    b_start = str(raw_break.get("start") or "11:00").strip()
    b_end = str(raw_break.get("end") or "11:30").strip()
    b_label = str(raw_break.get("label") or "1st Recess").strip()[:40] or "1st Recess"
    if not (time_rx.match(b_start) and time_rx.match(b_end)):
        raise ApiError(400, "1st Recess start and end times must be in HH:MM format.")
    if b_start >= b_end:
        raise ApiError(400, f"1st Recess end time ({b_end}) must be after start time ({b_start}).")
    try:
        b_after = int(raw_break.get("after", 4))
    except (TypeError, ValueError):
        b_after = 4
    b_after = max(1, min(len(clean_periods) - 1 if len(clean_periods) > 1 else 1, b_after))
    clean_break = {"after": b_after, "label": b_label, "start": b_start, "end": b_end}

    b2_enabled = bool(raw_break2.get("enabled", False))
    b2_start = str(raw_break2.get("start") or "13:00").strip()
    b2_end = str(raw_break2.get("end") or "13:15").strip()
    b2_label = str(raw_break2.get("label") or "2nd Recess").strip()[:40] or "2nd Recess"
    try:
        b2_after = int(raw_break2.get("after", 6))
    except (TypeError, ValueError):
        b2_after = 6
    b2_after = max(1, min(len(clean_periods) - 1 if len(clean_periods) > 1 else 1, b2_after))
    if b2_enabled:
        if not (time_rx.match(b2_start) and time_rx.match(b2_end)):
            raise ApiError(400, "2nd Recess start and end times must be in HH:MM format.")
        if b2_start >= b2_end:
            raise ApiError(400, f"2nd Recess end time ({b2_end}) must be after start time ({b2_start}).")
        if b2_after == b_after:
            raise ApiError(400, "2nd Recess must be placed after a different class period than 1st Recess.")
    clean_break2 = {"enabled": b2_enabled, "after": b2_after, "label": b2_label, "start": b2_start, "end": b2_end}

    payload = {"periods": clean_periods, "break": clean_break, "break2": clean_break2}
    req.conn.execute(
        "INSERT INTO settings (key, value) VALUES ('timings_json', ?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (json.dumps(payload),)
    )
    # Also update default class timings if requested
    if req.body.get("sync_classes", True):
        c_start = clean_periods[0]["start"]
        c_end = clean_periods[-1]["end"]
        c_rec = f"{b_start} - {b_end}" + (f" | {b2_start} - {b2_end}" if b2_enabled else "")
        req.conn.execute("UPDATE classes SET start_time=?, end_time=?, recess_time=?", (c_start, c_end, c_rec))
    return sync_timings(req.conn)


@route("GET", "/api/me")
def me(req):
    base_role = req.user.get("base_role") or req.user["role"]
    sel_role = req.user.get("selected_office_role") or ""
    pu = public_user(req.user)
    needs_sel = bool(req.user.get("_no_office_roles") or req.user.get("_needs_office_role_selection"))
    pu["permissions"] = {} if needs_sel else erp.get_user_permissions(req.conn, req.user["role"])
    pu["mfa_enabled"] = erp.is_mfa_enabled(req.conn, req.user["id"])
    pu["assigned_office_roles"] = erp.get_user_assigned_office_roles(req.conn, req.user["id"], base_role)
    pu["office_portal_entry"] = bool(base_role in erp.OFFICE_PORTAL_ROLES and not sel_role)
    return {"user": pu, "school": get_school_name(req.conn)}


@route("GET", "/api/erp/office-roles", roles=erp.OFFICE_PORTAL_ROLES)
def api_office_roles_list(req):
    if not req.user:
        raise ApiError(401, "Please sign in to continue.")
    base_role = req.user.get("base_role") or req.user["role"]
    if base_role not in erp.OFFICE_PORTAL_ROLES:
        erp.log_audit(
            req.conn, user=req.user, module_code="security", action="ACCESS_DENIED",
            entity_type="office_roles", status="DENIED",
            summary=f"Unauthorized access to Office Role Selection by {req.user['username']} ({base_role})",
            ip=req.ip,
        )
        raise ApiError(403, "Only authenticated Office users can access Office Role Selection.")
    roles = erp.get_user_assigned_office_roles(req.conn, req.user["id"], base_role)
    sel_role = req.user.get("selected_office_role") or ""
    pu = public_user(req.user)
    pu["permissions"] = {} if not sel_role else erp.get_user_permissions(req.conn, req.user["role"])
    pu["mfa_enabled"] = erp.is_mfa_enabled(req.conn, req.user["id"])
    pu["assigned_office_roles"] = roles
    pu["office_portal_entry"] = bool(base_role in erp.OFFICE_PORTAL_ROLES and not sel_role)
    notices = []
    try:
        rows = req.conn.execute(
            """SELECT a.id, a.title, a.category, a.event_date,
                      COALESCE(r.acknowledged_at, '') AS acknowledged_at
               FROM erp_announcements a
               LEFT JOIN erp_announcement_reads r
                 ON r.announcement_id = a.id AND r.user_id = ?
               WHERE a.publish_status = 'PUBLISHED'
                 AND a.audience IN ('ALL', 'STAFF')
               ORDER BY a.id DESC LIMIT 6""",
            (req.user["id"],),
        ).fetchall()
        notices = [
            {
                "id": row["id"],
                "title": row["title"],
                "category": row["category"],
                "event_date": row["event_date"] or "",
                "unread": not bool(row["acknowledged_at"]),
            }
            for row in rows
        ]
    except sqlite3.Error:
        notices = []
    return {
        "user": pu,
        "roles": roles,
        "selected_role": sel_role,
        "notifications": notices,
        "unread_count": sum(1 for n in notices if n.get("unread")),
    }


OFFICE_MODULE_ROUTE_PERMS = {
    "dashboard": "dashboard",
    "erp-pm-poshan": "pm_poshan",
    "erp-academics": "exams",
    "students-import": "students",
    "erp-staff": "staff",
    "erp-finance": "finance",
    "erp-office": "office",
    "erp-assets": "office",
    "erp-documents": "communication",
    "erp-comm": "communication",
    "erp-library": "library",
    "security-settings": "security",
    "portal-student": "portals",
    "portal-parent": "portals",
}


@route("POST", "/api/erp/office-roles/select", roles=erp.OFFICE_PORTAL_ROLES)
def api_office_role_select(req):
    if not req.user:
        raise ApiError(401, "Please sign in to continue.")
    base_role = req.user.get("base_role") or req.user["role"]
    if base_role not in erp.OFFICE_PORTAL_ROLES:
        erp.log_audit(
            req.conn, user=req.user, module_code="security", action="ACCESS_DENIED",
            entity_type="office_roles", status="DENIED",
            summary=f"Unauthorized Office role selection attempt by {req.user['username']} ({base_role})",
            ip=req.ip,
        )
        raise ApiError(403, "Only authenticated Office users can select specialized administrative roles.")
    body = req.body or {}
    role_code = str(body.get("role_code") or "").strip()
    req_target = str(body.get("target_route") or "").strip()
    assigned = erp.get_user_assigned_office_roles(req.conn, req.user["id"], base_role)
    chosen = next((r for r in assigned if r["role_code"] == role_code), None)
    if not chosen:
        erp.log_audit(
            req.conn, user=req.user, module_code="security", action="ACCESS_DENIED",
            entity_type="office_roles", entity_id=role_code or "none", status="DENIED",
            summary=f"Blocked unassigned Office role selection '{role_code}' for {req.user['username']}",
            ip=req.ip,
        )
        raise ApiError(403, "You are not authorised to access that specialized administrative role.")
    role_perms = erp.get_user_permissions(req.conn, chosen["role_code"])
    final_target = chosen["target_route"]
    if req_target:
        base_target = req_target.split("?", 1)[0]
        perm_mod = OFFICE_MODULE_ROUTE_PERMS.get(base_target)
        mod_perms = role_perms.get(perm_mod) if perm_mod else None
        has_view = bool(mod_perms.get("view")) if isinstance(mod_perms, dict) else ("view" in (mod_perms or []))
        if not perm_mod or (chosen["role_code"] != "super_admin" and not has_view):
            erp.log_audit(
                req.conn, user=req.user, module_code="security", action="ACCESS_DENIED",
                entity_type="office_roles", entity_id=f"{chosen['role_code']}:{req_target}", status="DENIED",
                summary=f"Blocked unauthorized module route '{req_target}' under role '{chosen['role_code']}' for {req.user['username']}",
                ip=req.ip,
            )
            raise ApiError(403, "You are not authorised to access that module.")
        final_target = req_target
    req.conn.execute(
        "UPDATE sessions SET selected_office_role=? WHERE token_hash=?",
        (chosen["role_code"], req.user["_token_hash"]),
    )
    updated_user = dict(req.user)
    updated_user["role"] = chosen["role_code"]
    updated_user["selected_office_role"] = chosen["role_code"]
    updated_user.pop("_no_office_roles", None)
    erp.log_audit(
        req.conn, user=updated_user, module_code="security", action="OFFICE_ROLE_SELECTED",
        entity_type="sessions", entity_id=chosen["role_code"],
        summary=f"Office user {req.user['username']} selected role {chosen['role_label']}",
        ip=req.ip,
    )
    pu = public_user(updated_user)
    pu["permissions"] = role_perms
    pu["mfa_enabled"] = erp.is_mfa_enabled(req.conn, req.user["id"])
    pu["assigned_office_roles"] = assigned
    pu["office_portal_entry"] = False
    return {
        "ok": True,
        "selected_role": chosen,
        "target_route": final_target,
        "dashboard_url": f"/#/{final_target}",
        "user": pu,
    }


@route("POST", "/api/erp/office-roles/clear", roles=erp.OFFICE_PORTAL_ROLES)
def api_office_role_clear(req):
    if not req.user:
        raise ApiError(401, "Please sign in to continue.")
    base_role = req.user.get("base_role") or req.user["role"]
    if base_role not in erp.OFFICE_PORTAL_ROLES:
        raise ApiError(403, "Only authenticated Office users can access Office Role Selection.")
    req.conn.execute("UPDATE sessions SET selected_office_role='' WHERE token_hash=?", (req.user["_token_hash"],))
    return {"ok": True}


@route("GET", "/api/settings/school", roles=None)
def api_get_school_public(req):
    prof = admin_modules.get_school_profile(req.conn)
    return {"school": prof["school_name"], "profile": prof, "active_session": admin_modules.get_active_session(req.conn)}


@route("PUT", "/api/settings/school", roles=EDITORS)
def set_school(req):
    erp.ensure_erp_foundation(req.conn)
    b = dict(req.body or {})
    if "school" in b and "school_name" not in b:
        b["school_name"] = b["school"]
    try:
        prof = admin_modules.update_school_profile(req.conn, b)
    except ValueError as exc:
        raise ApiError(400, str(exc))
    erp.log_audit(
        req.conn, user=req.user, module_code="school_setup", action="SCHOOL_PROFILE_UPDATE",
        entity_type="settings", entity_id="school_profile",
        summary=f"Updated school profile ({prof['school_name']})", after=prof, ip=req.ip,
    )
    return {"school": prof["school_name"], "profile": prof}


def clean_database(conn):
    """Remove all academic/demo records (timetables, assignments, sections, classes, subjects, teachers)
    while preserving staff accounts (principal, academic, office), active staff sessions, and school settings."""
    conn.execute("DELETE FROM timetable")
    conn.execute("DELETE FROM assignments")
    conn.execute("DELETE FROM sections")
    conn.execute("DELETE FROM classes")
    conn.execute("DELETE FROM subjects")
    conn.execute("DELETE FROM game_scores")
    conn.execute("DELETE FROM users WHERE role='teacher'")
    conn.execute("DELETE FROM teachers")
    conn.commit()
    return {
        "ok": True,
        "counts": {
            "teachers": 0,
            "classes": 0,
            "sections": 0,
            "subjects": 0,
            "assignments": 0,
            "timetable": 0,
        },
    }


@route("POST", "/api/database/clean", roles=ADMIN_ROLES, perm=("security", "edit"))
def api_clean_database(req):
    """Delete ONLY the scheduled timetable for ALL classes and sections after safety backup & confirmation."""
    erp.ensure_erp_foundation(req.conn)
    b = req.body or {}
    confirm = str(b.get("confirm_phrase") or "").strip()
    reason = str(b.get("reason") or "").strip()
    if confirm != "CLEAR TIMETABLE":
        raise ApiError(400, "Confirmation phrase must exactly match 'CLEAR TIMETABLE'.")
    if len(reason) < 3:
        raise ApiError(400, "A reason (at least 3 characters) is required to clear the timetable.")
    safety_bkp = db_health.create_backup("pre_clear_timetable")
    cur = req.conn.execute("DELETE FROM timetable")
    erp.log_audit(
        req.conn, user=req.user, module_code="timetable", action="TIMETABLE_CLEARED",
        entity_type="timetable", entity_id="all",
        summary=f"Cleared {cur.rowcount} timetable slot(s) (backup: {safety_bkp['filename']})",
        after={"deleted": cur.rowcount, "safety_backup": safety_bkp["filename"]},
        reason=reason, ip=req.ip,
    )
    req.conn.commit()
    return {"ok": True, "deleted": cur.rowcount, "safety_backup": safety_bkp}


@route("POST", "/api/me/password")
def change_password(req):
    erp.ensure_erp_foundation(req.conn)
    current = str(req.body.get("current", ""))
    new = str(req.body.get("new", ""))
    u = one(req.conn, "SELECT * FROM users WHERE id=?", (req.user["id"],))
    if not dbm.verify_password(current, u["password_hash"]):
        raise ApiError(400, "Current password is incorrect.")
    _validate_password(new, "New password")
    req.conn.execute("UPDATE users SET password_hash=? WHERE id=?", (dbm.hash_password(new), u["id"]))
    req.conn.execute("DELETE FROM sessions WHERE user_id=?", (u["id"],))
    new_token = secrets.token_urlsafe(32)
    req.conn.execute(
        "INSERT INTO sessions (token_hash, user_id, expires_at, ip_address, user_agent, created_at) "
        "VALUES (?,?,?,?,?,CURRENT_TIMESTAMP)",
        (_token_hash(new_token), u["id"], int(time.time()) + SESSION_TTL, req.ip, req.user_agent[:240]),
    )
    req.cookies.append(f"sid={new_token}; {_cookie_attrs(req, SESSION_TTL)}")
    erp.log_login_event(
        req.conn, user_id=u["id"], username=u["username"], role=u["role"],
        event_type="PASSWORD_CHANGED", ip=req.ip, user_agent=req.user_agent,
        detail="Self-service password changed; prior sessions revoked and current session rotated",
    )
    erp.log_audit(
        req.conn, user=u, module_code="security", action="PASSWORD_CHANGED",
        entity_type="users", entity_id=str(u["id"]),
        summary=f"User {u['username']} changed password and revoked previous sessions", ip=req.ip,
    )
    return {"ok": True}


def _portal_operational_context(conn) -> dict:
    """Read-only summary of active academic session, timetable version status, validation & approvals."""
    active_sess = {"session_name": "2026–27", "status": "ACTIVE", "start_date": "2026-04-01", "end_date": "2027-03-31"}
    try:
        s = admin_modules.get_active_session(conn)
        if s:
            active_sess = {
                "id": s.get("id"),
                "session_name": s.get("session_name") or "2026–27",
                "status": s.get("status") or "ACTIVE",
                "start_date": s.get("start_date") or "",
                "end_date": s.get("end_date") or "",
            }
    except Exception:
        pass

    tt_status = {
        "version_id": None,
        "version_name": "Working Timetable",
        "state": "DRAFT",
        "mode": "MANUAL",
        "critical_issues": 0,
        "warnings_count": 0,
        "empty_slots": 0,
        "updated_at": "",
        "approved_by": "",
        "approved_at": "",
        "published_by": "",
        "published_at": "",
        "published_version_id": None,
        "published_version_name": "",
        "latest_version_id": None,
        "latest_version_name": "",
        "latest_state": "DRAFT",
    }
    approvals = {
        "pending": 0,
        "approved": 0,
        "published": 0,
        "rejected": 0,
        "completed": 0,
        "latest_version_id": None,
        "latest_version_name": "",
        "latest_state": "DRAFT",
        "latest_submitted_by": "",
        "latest_approved_by": "",
        "latest_approved_at": "",
        "latest_published_by": "",
        "latest_published_at": "",
        "latest_rejection_remarks": "",
    }
    try:
        from erp import timetable_approval as ta
        ta.ensure_timetable_approval_schema(conn)
        has_v2 = conn.execute(
            "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='v2_versions'"
        ).fetchone()[0]
        if has_v2:
            vrow = one(
                conn,
                """
                SELECT * FROM v2_versions
                 WHERE state NOT IN ('SUPERSEDED', 'ARCHIVED', 'WITHDRAWN')
                 ORDER BY CASE
                     WHEN state IN ('PUBLISHED', 'APPROVED', 'UNDER_PRINCIPAL_REVIEW', 'SUBMITTED_FOR_APPROVAL', 'REJECTED', 'RETURNED_FOR_CORRECTION') THEN 0
                     WHEN state = 'VALIDATED' THEN 1
                     ELSE 2 END, id DESC
                 LIMIT 1
                """,
            )
            pub_row = one(conn, "SELECT * FROM v2_versions WHERE state='PUBLISHED' ORDER BY id DESC LIMIT 1")
            latest_row = one(
                conn,
                "SELECT * FROM v2_versions WHERE state NOT IN ('SUPERSEDED', 'ARCHIVED') ORDER BY id DESC LIMIT 1",
            )
            if vrow:
                tt_status["version_id"] = vrow["id"]
                tt_status["version_name"] = vrow.get("name") or f"v{vrow['id']}"
                tt_status["state"] = vrow.get("state") or "DRAFT"
                tt_status["mode"] = vrow.get("mode") or "MANUAL"
                tt_status["updated_at"] = (
                    vrow.get("published_at")
                    or vrow.get("approved_at")
                    or vrow.get("submitted_at")
                    or vrow.get("updated_at")
                    or vrow.get("created_at")
                    or ""
                )
                tt_status["approved_by"] = vrow.get("approved_by") or ""
                tt_status["approved_at"] = vrow.get("approved_at") or ""
                tt_status["published_by"] = vrow.get("published_by") or ""
                tt_status["published_at"] = vrow.get("published_at") or ""
                try:
                    val = v2_engine.validate_v2_grid(conn, vrow["id"])
                    tt_status["critical_issues"] = int(val.get("critical") or 0)
                    tt_status["warnings_count"] = int(val.get("warnings") or 0)
                    tt_status["empty_slots"] = int(val.get("empty_slots") or 0)
                except Exception:
                    pass
            if pub_row:
                tt_status["published_version_id"] = pub_row["id"]
                tt_status["published_version_name"] = pub_row.get("name") or f"v{pub_row['id']}"
            if latest_row:
                tt_status["latest_version_id"] = latest_row["id"]
                tt_status["latest_version_name"] = latest_row.get("name") or ""
                tt_status["latest_state"] = latest_row.get("state") or "DRAFT"
                approvals["latest_version_id"] = latest_row["id"]
                approvals["latest_version_name"] = latest_row.get("name") or ""
                approvals["latest_state"] = latest_row.get("state") or "DRAFT"
                approvals["latest_submitted_by"] = latest_row.get("submitted_by") or ""
                approvals["latest_approved_by"] = latest_row.get("approved_by") or ""
                approvals["latest_approved_at"] = latest_row.get("approved_at") or ""
                approvals["latest_published_by"] = latest_row.get("published_by") or ""
                approvals["latest_published_at"] = latest_row.get("published_at") or ""
                approvals["latest_rejection_remarks"] = latest_row.get("rejection_remarks") or ""

            counts = one(
                conn,
                """SELECT
                       COALESCE(SUM(CASE WHEN state IN ('SUBMITTED_FOR_APPROVAL', 'UNDER_PRINCIPAL_REVIEW') THEN 1 ELSE 0 END), 0) AS pending,
                       COALESCE(SUM(CASE WHEN state = 'APPROVED' THEN 1 ELSE 0 END), 0) AS approved,
                       COALESCE(SUM(CASE WHEN state = 'PUBLISHED' THEN 1 ELSE 0 END), 0) AS published,
                       COALESCE(SUM(CASE WHEN state IN ('REJECTED', 'RETURNED_FOR_CORRECTION') THEN 1 ELSE 0 END), 0) AS rejected,
                       COALESCE(SUM(CASE WHEN state IN ('APPROVED', 'PUBLISHED') THEN 1 ELSE 0 END), 0) AS completed
                   FROM v2_versions""",
            ) or {}
            approvals["pending"] = int(counts.get("pending") or 0)
            approvals["approved"] = int(counts.get("approved") or 0)
            approvals["published"] = int(counts.get("published") or 0)
            approvals["rejected"] = int(counts.get("rejected") or 0)
            approvals["completed"] = int(counts.get("completed") or 0)
            fs = ta.get_freeze_status(conn)
            tt_status["is_frozen"] = fs["is_frozen"]
            tt_status["frozen_by"] = fs["frozen_by"]
            tt_status["frozen_at"] = fs["frozen_at"]
            tt_status["freeze_reason"] = fs["freeze_reason"]
    except Exception:
        pass

    return {
        "active_session": active_sess,
        "timetable_status": tt_status,
        "approvals": approvals,
    }


@route("GET", "/api/meta")
def meta(req):
    sync_timings(req.conn)
    ctx = _portal_operational_context(req.conn)
    return {
        "days": DAYS,
        "periods": PERIODS,
        "break": BREAK,
        "break2": BREAK2,
        "saturday_periods": scheduler.SATURDAY_PERIODS,
        "school": get_school_name(req.conn),
        "active_session": ctx["active_session"],
        "timetable_status": ctx["timetable_status"],
        "approvals": ctx["approvals"],
    }


# --------------------------------------------------------------------------- generic CRUD
RESOURCES = {
    "classes": {
        "write": TT_EDITORS,
        "spec": {
            "name": ("Class name", "str", True, 40),
            "wing": ("Wing", "str", False, 20),
            "start_time": ("Starting time", "str", False, 20),
            "end_time": ("End time", "str", False, 20),
            "recess_time": ("Recess time", "str", False, 40),
            "description": ("Description", "str", False, 200),
        },
        "list": """SELECT c.*, (SELECT COUNT(*) FROM sections s WHERE s.class_id=c.id) AS section_count
                   FROM classes c ORDER BY CASE WHEN c.wing='secondary' THEN 0 ELSE 1 END, c.name""",
    },
    "sections": {
        "write": TT_EDITORS,
        "spec": {"class_id": ("Class", "int", True, (1, 10**9)), "name": ("Section name", "str", True, 10),
                 "stream": ("Stream", "str", False, 40), "room": ("Room", "str", False, 20)},
        "list": """SELECT s.*, c.name AS class_name, c.wing, c.name || ' - ' || s.name AS label,
                   ct.name AS class_teacher_name,
                   (SELECT COUNT(*) FROM assignments a WHERE a.section_id=s.id) AS subject_count,
                   (SELECT COALESCE(SUM(periods_per_week),0) FROM assignments a WHERE a.section_id=s.id)
                       AS periods_required,
                   (SELECT COUNT(*) FROM timetable t WHERE t.section_id=s.id) AS periods_scheduled
                   FROM sections s JOIN classes c ON c.id=s.class_id
                   LEFT JOIN teachers ct ON ct.id=s.class_teacher_id
                   ORDER BY CASE WHEN c.wing='secondary' THEN 0 ELSE 1 END, c.name, s.name""",
    },
    "subjects": {
        "write": TT_EDITORS,
        "spec": {
            "name": ("Subject name", "str", True, 60),
            "code": ("Subject code", "str", True, 10),
            "subject_type": ("Subject type", "str", False, 20),
            "applicable_classes": ("Applicable classes", "str", False, 60),
            "color": ("Colour", "color", False, None),
        },
        "list": """SELECT sub.*, (SELECT COUNT(*) FROM assignments a WHERE a.subject_id=sub.id) AS section_count,
                   (SELECT COUNT(DISTINCT teacher_id) FROM assignments a WHERE a.subject_id=sub.id) AS teacher_count
                   FROM subjects sub ORDER BY CASE WHEN sub.subject_type='Elective' THEN 1 ELSE 0 END, sub.name""",
    },
    "teachers": {
        "write": TT_EDITORS,
        "spec": {"name": ("Teacher name", "str", True, 80), "email": ("Email", "email", False, None),
                 "phone": ("Phone", "str", False, 20), "department": ("Department", "str", False, 60)},
        "list": """SELECT t.*, u.username,
                   (SELECT COALESCE(SUM(periods_per_week),0) FROM assignments a WHERE a.teacher_id=t.id) AS load,
                   (SELECT COUNT(*) FROM timetable tt WHERE tt.teacher_id=t.id) AS scheduled,
                   (SELECT GROUP_CONCAT(DISTINCT sub.name) FROM assignments a JOIN subjects sub ON sub.id=a.subject_id
                    WHERE a.teacher_id=t.id) AS subjects,
                   (SELECT GROUP_CONCAT(c.name || ' - ' || s.name, ', ')
                    FROM sections s JOIN classes c ON c.id=s.class_id
                    WHERE s.class_teacher_id=t.id) AS class_teacher_sections
                   FROM teachers t LEFT JOIN users u ON u.teacher_id=t.id ORDER BY t.name""",
    },
    "assignments": {
        "write": TT_EDITORS,
        "spec": {"teacher_id": ("Teacher", "int", True, (1, 10**9)),
                 "subject_id": ("Subject", "int", True, (1, 10**9)),
                 "section_id": ("Section", "int", True, (1, 10**9)),
                 "periods_per_week": ("Periods per week", "int", False, (1, 48))},
        "list": """SELECT a.*, s.class_id, s.class_teacher_id, ct.name AS class_teacher_name,
                   CASE WHEN s.class_teacher_id = a.teacher_id THEN 1 ELSE 0 END AS is_class_teacher,
                   c.name AS class_name, c.wing, s.name AS section_name,
                   t.name AS teacher_name, sub.name AS subject_name, sub.code AS subject_code,
                   sub.subject_type, sub.applicable_classes,
                   sub.color AS subject_color, c.name || ' - ' || s.name AS section_label, s.stream,
                   (SELECT COUNT(*) FROM timetable tt WHERE tt.assignment_id=a.id) AS scheduled
                   FROM assignments a JOIN teachers t ON t.id=a.teacher_id JOIN subjects sub ON sub.id=a.subject_id
                   JOIN sections s ON s.id=a.section_id JOIN classes c ON c.id=s.class_id
                   LEFT JOIN teachers ct ON ct.id=s.class_teacher_id
                   ORDER BY CASE WHEN c.wing='secondary' THEN 0 ELSE 1 END, c.name, s.name, sub.name""",
    },
}
RES_PATTERN = "(" + "|".join(RESOURCES) + ")"


def _get_res(name):
    return RESOURCES[name]


@route("GET", f"/api/{RES_PATTERN}", roles=("super_admin", "principal", "academic", "office", "auditor"))
def res_list(req, name):
    items = rows(req.conn.execute(_get_res(name)["list"]))
    if name == "teachers":
        sync_timings(req.conn)
        wl_map = {
            w["id"]: w
            for w in erp.compute_live_teacher_workloads(
                req.conn, periods_per_day=len(PERIODS), sat_periods=scheduler.SATURDAY_PERIODS
            )
        }
        for it in items:
            w = wl_map.get(it["id"])
            if w:
                it["scheduled"] = w["actual_weekly_periods"]
                it["actual_weekly_periods"] = w["actual_weekly_periods"]
                it["section_coverage"] = w["section_coverage"]
                it["combined_periods"] = w["combined_periods"]
                it["practical_periods"] = w["practical_periods"]
                it["double_periods"] = w["double_periods"]
                it["non_teaching_duties"] = w["non_teaching_duties"]
                it["max_weekly_periods"] = w["max_weekly_periods"]
                it["explanation"] = w["explanation"]
        return {"items": items}
    uw = _user_wing(req)
    if uw in ("secondary", "hs") and name in ("classes", "sections", "assignments"):
        items = [it for it in items if (it.get("wing") or "secondary") == uw]
    return {"items": items}


def _save_teacher_login(req, teacher_id, name, creating):
    username = str(req.body.get("username") or "").strip()
    password = str(req.body.get("password") or "")
    existing = one(req.conn, "SELECT * FROM users WHERE teacher_id=?", (teacher_id,))
    if not username:
        if existing:
            erp.sync_linked_teacher_records(req.conn, teacher_id=teacher_id, official_name=name, user_id=existing["id"])
        else:
            erp.sync_linked_teacher_records(req.conn, teacher_id=teacher_id, official_name=name)
        return
    if not re.match(r"^[A-Za-z0-9_.-]{3,30}$", username):
        raise ApiError(400, "Username must be 3-30 characters (letters, numbers, . _ -).")
    if password:
        _validate_password(password)
    if existing:
        old_uname = existing["username"]
        req.conn.execute("UPDATE users SET username=?, full_name=? WHERE id=?", (username, name, existing["id"]))
        if password:
            req.conn.execute("UPDATE users SET password_hash=? WHERE id=?",
                             (dbm.hash_password(password), existing["id"]))
        if password or username != old_uname:
            erp.ensure_erp_foundation(req.conn)
            req.conn.execute("DELETE FROM sessions WHERE user_id=?", (existing["id"],))
            erp.log_audit(
                req.conn, user=req.user, module_code="security", action="TEACHER_CREDENTIAL_UPDATED",
                entity_type="users", entity_id=str(existing["id"]),
                summary=f"Updated teacher credentials for {username} (sessions revoked)", ip=req.ip,
            )
        erp.sync_linked_teacher_records(req.conn, teacher_id=teacher_id, official_name=name, user_id=existing["id"])
    else:
        if not password:
            raise ApiError(400, "A password is required to create the teacher's login.")
        cur = req.conn.execute("INSERT INTO users (username, password_hash, role, full_name, teacher_id) "
                               "VALUES (?,?,?,?,?)", (username, dbm.hash_password(password), "teacher", name, teacher_id))
        erp.sync_linked_teacher_records(req.conn, teacher_id=teacher_id, official_name=name, user_id=cur.lastrowid)


def _check_section_capacity(conn, section_id, extra, exclude_id=None):
    total = conn.execute("SELECT COALESCE(SUM(periods_per_week),0) FROM assignments WHERE section_id=? AND id<>?",
                         (section_id, exclude_id or 0)).fetchone()[0]
    cap = len(DAYS) * len(PERIODS)
    if total + extra > cap:
        raise ApiError(400, f"This section would need {total + extra} periods per week, but only {cap} are "
                            f"available. Reduce the periods per week.")


@route("POST", f"/api/{RES_PATTERN}", roles=STAFF)
def res_create(req, name):
    res = _get_res(name)
    req.require(*res["write"])
    data = clean(req.body, res["spec"])
    uw = _user_wing(req)
    if name == "classes":
        inferred = _infer_wing(data["name"], data.get("wing"))
        if uw in ("secondary", "hs"):
            _check_wing_access(req, inferred, "create")
            data["wing"] = uw
        else:
            data["wing"] = inferred
    if name == "sections":
        cls = one(req.conn, "SELECT wing FROM classes WHERE id=?", (data["class_id"],))
        if not cls:
            raise ApiError(404, "Class not found.")
        _check_wing_access(req, cls["wing"] or "secondary", "add a section to")
        if data.get("class_teacher_id"):
            dup_ct = one(req.conn, "SELECT cl.name || ' - ' || s.name AS lbl FROM sections s JOIN classes cl ON cl.id=s.class_id WHERE s.class_teacher_id=?", (int(data["class_teacher_id"]),))
            if dup_ct:
                raise ApiError(409, f"E-CT-DUP: This teacher is already Class Teacher of {dup_ct['lbl']}. A teacher can be Class Teacher of at most one section.")
    if name == "subjects":
        data["code"] = data["code"].upper()
        data["color"] = data["color"] or "#6366f1"
        raw_st = str(data.get("subject_type") or "").strip().lower()
        if raw_st in ("evs", "evs / project", "project") or scheduler.is_evs_subject(data.get("name"), raw_st):
            data["subject_type"] = "EVS"
        elif raw_st == "grammar" or scheduler.is_grammar_subject(data.get("name"), raw_st):
            data["subject_type"] = "Grammar"
        elif raw_st == "optional":
            data["subject_type"] = "Optional"
        elif raw_st == "elective":
            data["subject_type"] = "Elective"
        else:
            data["subject_type"] = "Core"
        data["applicable_classes"] = str(data.get("applicable_classes") or "").strip() or (
            "Class IX & Class X" if data["subject_type"] in ("Optional", "Elective", "EVS") else "All Classes"
        )
    if name == "assignments":
        sec = _section(req.conn, data["section_id"])
        _check_wing_access(req, sec.get("wing") or "secondary", "assign subjects to")
        sub_row = one(req.conn, "SELECT name, subject_type FROM subjects WHERE id=?", (data["subject_id"],))
        if sub_row and scheduler.is_evs_subject(sub_row["name"], sub_row["subject_type"]) and scheduler._is_ix_x_class(sec.get("class_name")):
            data["periods_per_week"] = 1
        elif not data.get("periods_per_week"):
            data["periods_per_week"] = 5
    cols = ",".join(data)
    cur = req.conn.execute(f"INSERT INTO {name} ({cols}) VALUES ({','.join('?' * len(data))})",
                           list(data.values()))
    if name == "assignments":
        ict = req.body.get("is_class_teacher")
        if ict in (True, 1, "1", "yes", "true", "Yes"):
            req.conn.execute("UPDATE sections SET class_teacher_id=? WHERE id=?",
                             (data["teacher_id"], data["section_id"]))
    if name == "teachers":
        _save_teacher_login(req, cur.lastrowid, data["name"], True)
    return {"id": cur.lastrowid}


@route("PUT", f"/api/{RES_PATTERN}/(\\d+)", roles=STAFF)
def res_update(req, name, rid):
    res = _get_res(name)
    req.require(*res["write"])
    rid = int(rid)
    existing_rec = one(req.conn, f"SELECT * FROM {name} WHERE id=?", (rid,))
    if not existing_rec:
        raise ApiError(404, "Record not found.")
    data = clean(req.body, res["spec"])
    uw = _user_wing(req)
    if name == "classes":
        _check_wing_access(req, existing_rec["wing"] or "secondary", "edit")
        inferred = _infer_wing(data["name"], data.get("wing"))
        if uw in ("secondary", "hs"):
            _check_wing_access(req, inferred, "edit")
            data["wing"] = uw
        else:
            data["wing"] = inferred
    if name == "sections":
        cls = one(req.conn, "SELECT wing FROM classes WHERE id=?", (data["class_id"],))
        if not cls:
            raise ApiError(404, "Class not found.")
        _check_wing_access(req, cls["wing"] or "secondary", "edit a section in")
    if name == "subjects":
        data["code"] = data["code"].upper()
        data["color"] = data["color"] or "#6366f1"
        raw_st = str(data.get("subject_type") or "").strip().lower()
        if raw_st in ("evs", "evs / project", "project") or scheduler.is_evs_subject(data.get("name"), raw_st):
            data["subject_type"] = "EVS"
        elif raw_st == "grammar" or scheduler.is_grammar_subject(data.get("name"), raw_st):
            data["subject_type"] = "Grammar"
        elif raw_st == "optional":
            data["subject_type"] = "Optional"
        elif raw_st == "elective":
            data["subject_type"] = "Elective"
        else:
            data["subject_type"] = "Core"
        data["applicable_classes"] = str(data.get("applicable_classes") or "").strip() or (
            "Class IX & Class X" if data["subject_type"] in ("Optional", "Elective", "EVS") else "All Classes"
        )
    if name == "assignments":
        sec = _section(req.conn, data["section_id"])
        _check_wing_access(req, sec.get("wing") or "secondary", "update assignments in")
        sub_row = one(req.conn, "SELECT name, subject_type FROM subjects WHERE id=?", (data["subject_id"],))
        if sub_row and scheduler.is_evs_subject(sub_row["name"], sub_row["subject_type"]) and scheduler._is_ix_x_class(sec.get("class_name")):
            data["periods_per_week"] = 1
        elif not data.get("periods_per_week"):
            data["periods_per_week"] = existing_rec.get("periods_per_week") or 5
    sets = ",".join(f"{k}=?" for k in data)
    req.conn.execute(f"UPDATE {name} SET {sets} WHERE id=?", list(data.values()) + [rid])
    if name == "assignments":
        # keep denormalised timetable rows in sync; UNIQUE constraints reject teacher clashes
        try:
            req.conn.execute("UPDATE timetable SET teacher_id=?, section_id=? WHERE assignment_id=?",
                             (data["teacher_id"], data["section_id"], rid))
        except sqlite3.IntegrityError:
            raise ApiError(409, "Cannot change: the new teacher already teaches another class in one or more "
                                "periods where this subject is scheduled. Free those periods first.")
        ict = req.body.get("is_class_teacher")
        if ict in (True, 1, "1", "yes", "true", "Yes"):
            req.conn.execute("UPDATE sections SET class_teacher_id=? WHERE id=?",
                             (data["teacher_id"], data["section_id"]))
        elif ict in (False, 0, "0", "no", "false", "No"):
            req.conn.execute("UPDATE sections SET class_teacher_id=NULL WHERE id=? AND class_teacher_id=?",
                             (data["section_id"], data["teacher_id"]))
    if name == "teachers":
        _save_teacher_login(req, rid, data["name"], False)
    return {"ok": True}


@route("DELETE", f"/api/{RES_PATTERN}/(\\d+)", roles=STAFF)
def res_delete(req, name, rid):
    res = _get_res(name)
    req.require(*res["write"])
    rid = int(rid)
    if name == "classes":
        c = one(req.conn, "SELECT wing FROM classes WHERE id=?", (rid,))
        if c:
            _check_wing_access(req, c["wing"] or "secondary", "delete")
    elif name == "sections":
        s = one(req.conn, "SELECT c.wing FROM sections s JOIN classes c ON c.id=s.class_id WHERE s.id=?", (rid,))
        if s:
            _check_wing_access(req, s["wing"] or "secondary", "delete a section in")
    elif name == "assignments":
        a = one(req.conn, "SELECT c.wing FROM assignments a JOIN sections s ON s.id=a.section_id JOIN classes c ON c.id=s.class_id WHERE a.id=?", (rid,))
        if a:
            _check_wing_access(req, a["wing"] or "secondary", "delete assignments in")
    cur = req.conn.execute(f"DELETE FROM {name} WHERE id=?", (rid,))
    if cur.rowcount == 0:
        raise ApiError(404, "Record not found.")
    return {"ok": True}


@route("PUT", "/api/teachers/(\\d+)/class-teacher", roles=TT_EDITORS)
def set_teacher_class_teacher(req, tid):
    tid = int(tid)
    t = _teacher(req.conn, tid)
    is_ct = req.body.get("is_class_teacher") in (True, 1, "1", "yes", "true", "Yes")
    sid = req.body.get("section_id")
    if is_ct:
        try:
            sid = int(sid)
        except (TypeError, ValueError):
            raise ApiError(400, "Please select which Class and Section the teacher is Class Teacher of.")
        sec = _section(req.conn, sid)
        _check_wing_access(req, sec.get("wing") or "secondary", "assign Class Teacher for")
        dup_ct = one(req.conn, "SELECT cl.name || ' - ' || s.name AS lbl FROM sections s JOIN classes cl ON cl.id=s.class_id WHERE s.class_teacher_id=? AND s.id<>?", (tid, sid))
        if dup_ct:
            raise ApiError(409, f"E-CT-DUP: {t['name']} is already Class Teacher of {dup_ct['lbl']}. A teacher can be Class Teacher of at most one section.")
        req.conn.execute("UPDATE sections SET class_teacher_id=? WHERE id=?", (tid, sid))
        return {"ok": True, "teacher_name": t["name"], "section_label": sec["label"], "is_class_teacher": True}
    if sid:
        try:
            sid = int(sid)
            sec = _section(req.conn, sid)
            _check_wing_access(req, sec.get("wing") or "secondary", "update Class Teacher for")
            req.conn.execute("UPDATE sections SET class_teacher_id=NULL WHERE id=? AND class_teacher_id=?", (sid, tid))
        except (TypeError, ValueError):
            pass
    return {"ok": True, "teacher_name": t["name"], "is_class_teacher": False}


# --------------------------------------------------------------------------- user management (principal / super_admin)
def _apply_office_roles_if_supplied(conn, uid: int, target_role: str, body: dict, actor: dict, ip: str = ""):
    if not isinstance(body, dict) or "assigned_office_roles" not in body or target_role not in erp.OFFICE_PORTAL_ROLES:
        return
    try:
        erp.assign_user_office_roles(conn, uid, body.get("assigned_office_roles"), actor, ip=ip)
    except PermissionError as exc:
        raise ApiError(403, str(exc))
    except (ValueError, LookupError) as exc:
        raise ApiError(400, str(exc))


@route("GET", "/api/users", roles=ADMIN_ROLES)
def users_list(req):
    erp.ensure_erp_foundation(req.conn)
    items = rows(req.conn.execute(
        """SELECT u.id, u.username, u.full_name, u.role, u.wing, u.teacher_id, u.active, u.created_at,
                  u.last_login_at, t.name AS teacher_name
           FROM users u LEFT JOIN teachers t ON t.id=u.teacher_id
           ORDER BY CASE u.role
               WHEN 'super_admin' THEN 0 WHEN 'principal' THEN 1 WHEN 'academic' THEN 2
               WHEN 'office' THEN 3 WHEN 'teacher' THEN 4 WHEN 'pm_poshan' THEN 5
               WHEN 'librarian' THEN 6 WHEN 'auditor' THEN 7 WHEN 'student' THEN 8 ELSE 9 END,
           u.full_name"""))
    for it in items:
        it["identity_mismatch"] = bool(
            it.get("teacher_id") and it.get("teacher_name")
            and str(it.get("full_name") or "").strip().lower() != str(it.get("teacher_name") or "").strip().lower()
        )
        if it["role"] in erp.OFFICE_PORTAL_ROLES:
            it["assigned_office_roles"] = erp.get_user_assigned_office_roles(req.conn, it["id"], it["role"])
        else:
            it["assigned_office_roles"] = []
    return {"items": items}


def _user_payload(req, creating):
    b = req.body
    username = str(b.get("username") or "").strip()
    full_name = str(b.get("full_name") or "").strip()
    role = str(b.get("role") or "")
    password = str(b.get("password") or "")
    wing = str(b.get("wing") or "all").strip().lower()
    active = 1 if b.get("active", True) in (True, 1, "1", "true") else 0
    teacher_id = b.get("teacher_id") or None
    if not re.match(r"^[A-Za-z0-9_.-]{3,30}$", username):
        raise ApiError(400, "Username must be 3-30 characters (letters, numbers, . _ -).")
    if not full_name or len(full_name) > 80:
        raise ApiError(400, "Full name is required (max 80 characters).")
    if role not in ROLE_LABELS:
        raise ApiError(400, "Invalid role.")
    if role == "super_admin" and req.user["role"] != "super_admin":
        raise ApiError(403, "Only a Super Administrator can create or modify Super Administrator accounts.")
    if role == "academic":
        if wing not in ("secondary", "hs"):
            raise ApiError(400, "Please choose a wing for Academic In-Charge: Secondary (Class VI–X) or Higher Secondary (Class XI–XII).")
    else:
        wing = "all"
    if role == "teacher":
        try:
            teacher_id = int(teacher_id)
        except (TypeError, ValueError):
            raise ApiError(400, "Please link the teacher account to a teacher record.")
        t_row = one(req.conn, "SELECT id, name FROM teachers WHERE id=?", (teacher_id,))
        if not t_row:
            raise ApiError(400, "Selected teacher record was not found.")
        full_name = str(t_row["name"] or "").strip() or full_name
    else:
        teacher_id = None
    if creating or password:
        _validate_password(password)
    return username, full_name, role, wing, password, active, teacher_id


@route("POST", "/api/users", roles=ADMIN_ROLES)
def users_create(req):
    erp.ensure_erp_foundation(req.conn)
    username, full_name, role, wing, password, active, teacher_id = _user_payload(req, True)
    cur = req.conn.execute(
        "INSERT INTO users (username, password_hash, role, wing, full_name, teacher_id, active) VALUES (?,?,?,?,?,?,?)",
        (username, dbm.hash_password(password), role, wing, full_name, teacher_id, active))
    if teacher_id:
        erp.sync_linked_teacher_records(req.conn, teacher_id=teacher_id, official_name=full_name, user_id=cur.lastrowid)
    _apply_office_roles_if_supplied(req.conn, cur.lastrowid, role, req.body, req.user, ip=req.ip)
    erp.log_audit(
        req.conn, user=req.user, module_code="security", action="USER_CREATE",
        entity_type="users", entity_id=str(cur.lastrowid),
        summary=f"Created user {username} ({role})",
        after={"username": username, "role": role, "wing": wing, "active": active, "teacher_id": teacher_id}, ip=req.ip,
    )
    return {"id": cur.lastrowid, "wing": wing, "wing_label": WING_LABELS.get(wing, "All Wings")}


@route("PUT", "/api/users/(\\d+)", roles=ADMIN_ROLES)
def users_update(req, uid):
    erp.ensure_erp_foundation(req.conn)
    uid = int(uid)
    existing = one(req.conn, "SELECT * FROM users WHERE id=?", (uid,))
    if not existing:
        raise ApiError(404, "User not found.")
    if existing["role"] == "super_admin" and req.user["role"] != "super_admin":
        raise ApiError(403, "Only a Super Administrator can modify a Super Administrator account.")
    username, full_name, role, wing, password, active, teacher_id = _user_payload(req, False)
    if uid == req.user["id"] and (role != req.user["role"] or not active):
        raise ApiError(400, "You cannot change your own role or disable your own account.")
    cur = req.conn.execute("UPDATE users SET username=?, full_name=?, role=?, wing=?, teacher_id=?, active=? WHERE id=?",
                           (username, full_name, role, wing, teacher_id, active, uid))
    if cur.rowcount == 0:
        raise ApiError(404, "User not found.")
    if existing["teacher_id"] and existing["teacher_id"] != teacher_id:
        try:
            req.conn.execute("UPDATE erp_staff_profiles SET user_id=NULL WHERE teacher_id=? AND user_id=?", (existing["teacher_id"], uid))
        except sqlite3.OperationalError:
            pass
    if teacher_id:
        erp.sync_linked_teacher_records(req.conn, teacher_id=teacher_id, official_name=full_name, user_id=uid)
    if password:
        req.conn.execute("UPDATE users SET password_hash=? WHERE id=?", (dbm.hash_password(password), uid))
    if not active or password or existing["teacher_id"] != teacher_id:
        req.conn.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
    _apply_office_roles_if_supplied(req.conn, uid, role, req.body, req.user, ip=req.ip)
    erp.log_audit(
        req.conn, user=req.user, module_code="security", action="USER_UPDATE",
        entity_type="users", entity_id=str(uid),
        summary=f"Updated user {username} ({role}, active={active})",
        before={"username": existing["username"], "role": existing["role"], "active": existing["active"], "teacher_id": existing["teacher_id"]},
        after={"username": username, "role": role, "active": active, "teacher_id": teacher_id}, ip=req.ip,
    )
    return {"ok": True}


@route("DELETE", "/api/users/(\\d+)", roles=ADMIN_ROLES)
def users_delete(req, uid):
    erp.ensure_erp_foundation(req.conn)
    uid_int = int(uid)
    if uid_int == req.user["id"]:
        raise ApiError(400, "You cannot delete your own account.")
    existing = one(req.conn, "SELECT username, role FROM users WHERE id=?", (uid_int,))
    if not existing:
        raise ApiError(404, "User not found.")
    if existing["role"] == "super_admin" and req.user["role"] != "super_admin":
        raise ApiError(403, "Only a Super Administrator can delete a Super Administrator account.")
    req.conn.execute("DELETE FROM users WHERE id=?", (uid_int,))
    erp.log_audit(
        req.conn, user=req.user, module_code="security", action="USER_DELETE",
        entity_type="users", entity_id=str(uid_int),
        summary=f"Deleted user {existing['username']} ({existing['role']})",
        before=existing, ip=req.ip,
    )
    return {"ok": True}


# --------------------------------------------------------------------------- dashboard stats
@route("GET", "/api/stats", roles=STAFF)
def stats(req):
    c = req.conn
    uw = _user_wing(req)
    count = lambda t: c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
    sections = rows(c.execute(RESOURCES["sections"]["list"]))
    if uw in ("secondary", "hs"):
        sections = [s for s in sections if (s.get("wing") or "secondary") == uw]
        classes_cnt = c.execute("SELECT COUNT(*) FROM classes WHERE wing=?", (uw,)).fetchone()[0]
        assigns_cnt = c.execute(
            "SELECT COUNT(*) FROM assignments a JOIN sections s ON s.id=a.section_id JOIN classes cl ON cl.id=s.class_id WHERE cl.wing=?",
            (uw,)
        ).fetchone()[0]
        required = sum(s["periods_required"] for s in sections)
        scheduled = sum(s["periods_scheduled"] for s in sections)
    else:
        classes_cnt = count("classes")
        assigns_cnt = count("assignments")
        required = c.execute("SELECT COALESCE(SUM(periods_per_week),0) FROM assignments").fetchone()[0]
        scheduled = count("timetable")
    sync_timings(c)
    live_wl = erp.compute_live_teacher_workloads(c, periods_per_day=len(PERIODS), sat_periods=scheduler.SATURDAY_PERIODS)
    workloads = [
        {
            "id": w["id"],
            "name": w["name"],
            "department": w["department"],
            "periods": w["actual_weekly_periods"],
            "actual_weekly_periods": w["actual_weekly_periods"],
            "section_coverage": w["section_coverage"],
            "combined_periods": w["combined_periods"],
            "practical_periods": w["practical_periods"],
            "double_periods": w["double_periods"],
            "assigned_classes": w["assigned_classes"],
            "explanation": w["explanation"],
        }
        for w in live_wl
    ]
    op_ctx = _portal_operational_context(c)
    incomplete_sections = sum(
        1 for s in sections if (s.get("periods_required") or 0) > (s.get("periods_scheduled") or 0)
    )
    unconfigured_sections = sum(1 for s in sections if (s.get("periods_required") or 0) == 0)
    return {"counts": {"teachers": count("teachers"), "classes": classes_cnt, "sections": len(sections),
                       "subjects": count("subjects"), "assignments": assigns_cnt},
            "required": required, "scheduled": scheduled,
            "unscheduled": max(0, int(required or 0) - int(scheduled or 0)),
            "incomplete_sections": incomplete_sections,
            "unconfigured_sections": unconfigured_sections,
            "active_session": op_ctx["active_session"],
            "timetable_status": op_ctx["timetable_status"],
            "approvals": op_ctx["approvals"],
            "workloads": workloads, "sections": sections,
            "wing": uw, "wing_label": WING_LABELS.get(uw, "All Wings"),
            "capacity": len(DAYS) * len(PERIODS)}


# --------------------------------------------------------------------------- timetable
def _section(conn, sid):
    s = one(conn, """SELECT s.*, c.name AS class_name, c.wing, c.name || ' - ' || s.name AS label,
                     ct.name AS class_teacher_name
                     FROM sections s JOIN classes c ON c.id=s.class_id
                     LEFT JOIN teachers ct ON ct.id=s.class_teacher_id
                     WHERE s.id=?""", (sid,))
    if not s:
        raise ApiError(404, "Section not found.")
    return s


def _teacher(conn, tid):
    t = one(conn, "SELECT * FROM teachers WHERE id=?", (tid,))
    if not t:
        raise ApiError(404, "Teacher not found.")
    return t


def section_grid(conn, sid):
    sec = _section(conn, sid)
    sec_wing = sec.get("wing") or "secondary"
    cells = rows(conn.execute(
        """SELECT tt.day, tt.period, tt.assignment_id, sub.name AS subject, sub.code, sub.color,
                  COALESCE(NULLIF(sub.subject_type,''), 'Core') AS subject_type,
                  t.name AS teacher, t.id AS teacher_id
           FROM timetable tt JOIN assignments a ON a.id=tt.assignment_id JOIN subjects sub ON sub.id=a.subject_id
           JOIN teachers t ON t.id=tt.teacher_id WHERE tt.section_id=?
           ORDER BY tt.day, tt.period, sub.name""", (sid,)))
    alloc = rows(conn.execute(
        """SELECT a.id AS assignment_id, a.teacher_id, sub.name AS subject, sub.code, sub.color, t.name AS teacher,
                  t.department, a.periods_per_week AS ppw,
                  (SELECT COUNT(*) FROM timetable tt WHERE tt.assignment_id=a.id) AS scheduled,
                  (SELECT COUNT(DISTINCT tt.day || '-' || tt.period) FROM timetable tt WHERE tt.teacher_id=a.teacher_id) AS teacher_total_classes,
                  (SELECT COUNT(*) FROM timetable tt WHERE tt.teacher_id=a.teacher_id) AS teacher_section_coverage,
                  (SELECT COALESCE(SUM(a2.periods_per_week),0) FROM assignments a2 WHERE a2.teacher_id=a.teacher_id) AS teacher_assigned_classes
           FROM assignments a JOIN subjects sub ON sub.id=a.subject_id JOIN teachers t ON t.id=a.teacher_id
           WHERE a.section_id=? ORDER BY sub.name""", (sid,)))
    t_ids = sorted({a["teacher_id"] for a in alloc})
    busy_map = {str(tid): {} for tid in t_ids}
    teacher_daily = {str(tid): [0] * len(DAYS) for tid in t_ids}
    combined_by_slot: dict[tuple[int, int, int], list[str]] = {}
    if t_ids:
        marks = ",".join("?" * len(t_ids))
        other_rows = rows(conn.execute(
            f"""SELECT tt.teacher_id, tt.section_id, tt.day, tt.period,
                       sub.name AS subject, c.wing, c.name || ' - ' || s.name AS label
                FROM timetable tt
                JOIN assignments a ON a.id=tt.assignment_id
                JOIN subjects sub ON sub.id=a.subject_id
                JOIN sections s ON s.id=tt.section_id
                JOIN classes c ON c.id=s.class_id
                WHERE tt.teacher_id IN ({marks})""",
            t_ids
        ))
        daily_seen = {str(tid): [set() for _ in range(len(DAYS))] for tid in t_ids}
        for r in other_rows:
            tk = str(r["teacher_id"])
            if 0 <= r["day"] < len(DAYS):
                daily_seen[tk][r["day"]].add(r["period"])
            if r["section_id"] != sid:
                rw = r.get("wing") or "secondary"
                wing_prefix = f"[{WING_LABELS.get(rw, rw)}] " if rw != sec_wing else ""
                busy_map[tk][f"{r['day']}-{r['period']}"] = f"{wing_prefix}{r['label']} ({r['subject']})"
            combined_by_slot.setdefault((r["teacher_id"], r["day"], r["period"]), []).append(r["label"])
        for tk, sets in daily_seen.items():
            teacher_daily[tk] = [len(s) for s in sets]
    for a in alloc:
        a["teacher_combined_periods"] = max(0, int(a.get("teacher_section_coverage") or 0) - int(a.get("teacher_total_classes") or 0))
    for c in cells:
        lbls = list(dict.fromkeys(combined_by_slot.get((c["teacher_id"], c["day"], c["period"]), [])))
        c["is_combined"] = len(lbls) > 1
        c["combined_sections"] = " & ".join(lbls) if len(lbls) > 1 else ""
    distinct_slots = len({(c["day"], c["period"]) for c in cells})
    max_slots = 5 * len(PERIODS) + scheduler.SATURDAY_PERIODS
    return {
        "section": sec,
        "distinct_slots": distinct_slots,
        "max_slots": max_slots,
        "cells": cells,
        "allocation": alloc,
        "busy_map": busy_map,
        "teacher_daily": teacher_daily,
    }


def teacher_grid(conn, tid):
    t = _teacher(conn, tid)
    cells = rows(conn.execute(
        """SELECT tt.day, tt.period, sub.name AS subject, sub.code, sub.color,
                  COALESCE(NULLIF(sub.subject_type,''), 'Core') AS subject_type,
                  s.room, s.id AS section_id,
                  c.wing, c.name || ' - ' || s.name AS section_label, s.stream
           FROM timetable tt JOIN assignments a ON a.id=tt.assignment_id JOIN subjects sub ON sub.id=a.subject_id
           JOIN sections s ON s.id=tt.section_id JOIN classes c ON c.id=s.class_id WHERE tt.teacher_id=?""", (tid,)))
    slot_groups: dict[tuple[int, int], list[str]] = {}
    for c in cells:
        slot_groups.setdefault((c["day"], c["period"]), []).append(c["section_label"])
    for c in cells:
        lbls = list(dict.fromkeys(slot_groups.get((c["day"], c["period"]), [])))
        c["is_combined"] = len(lbls) > 1
        c["combined_sections"] = " & ".join(lbls) if len(lbls) > 1 else ""
    actual_slots = len(slot_groups)
    coverage_slots = len(cells)
    return {
        "teacher": t,
        "cells": cells,
        "actual_weekly_periods": actual_slots,
        "section_coverage": coverage_slots,
        "combined_periods": max(0, coverage_slots - actual_slots),
    }


def day_grid(conn, day_idx, wing="all"):
    sync_timings(conn)
    if not (0 <= day_idx < len(DAYS)):
        raise ApiError(400, "Invalid day index (0=Monday .. 5=Saturday).")
    secs = rows(conn.execute(RESOURCES["sections"]["list"]))
    if wing in ("secondary", "hs"):
        secs = [s for s in secs if (s.get("wing") or "secondary") == wing]
    sec_ids = [s["id"] for s in secs]
    cells = []
    if sec_ids:
        marks = ",".join("?" * len(sec_ids))
        cells = rows(conn.execute(
            f"""SELECT tt.section_id, tt.day, tt.period, tt.assignment_id,
                       sub.name AS subject, sub.code, sub.color, sub.subject_type,
                       t.name AS teacher, t.id AS teacher_id
                FROM timetable tt
                JOIN assignments a ON a.id=tt.assignment_id
                JOIN subjects sub ON sub.id=a.subject_id
                JOIN teachers t ON t.id=tt.teacher_id
                WHERE tt.day=? AND tt.section_id IN ({marks})
                ORDER BY tt.section_id, tt.period""",
            [day_idx] + sec_ids,
        ))
    is_sat = (day_idx == scheduler.SATURDAY_DAY)
    max_p = scheduler.SATURDAY_PERIODS if is_sat else len(PERIODS)
    return {
        "day": day_idx,
        "day_name": DAYS[day_idx],
        "is_saturday": is_sat,
        "max_period": max_p,
        "sections": secs,
        "cells": cells,
    }


@route("GET", "/api/timetable/day/(\\d+)", roles=STAFF)
def tt_day(req, day_idx):
    return day_grid(req.conn, int(day_idx), _user_wing(req))


@route("GET", "/api/timetable/section/(\\d+)", roles=STAFF)
def tt_section(req, sid):
    return section_grid(req.conn, int(sid))


@route("GET", "/api/timetable/teacher/(\\d+)", roles=STAFF)
def tt_teacher(req, tid):
    return teacher_grid(req.conn, int(tid))


def _slot_args(src):
    try:
        sid, day, period = int(src.get("section_id")), int(src.get("day")), int(src.get("period"))
    except (TypeError, ValueError):
        raise ApiError(400, "section_id, day and period are required.")
    if not (0 <= day < len(DAYS) and 1 <= period <= len(PERIODS)):
        raise ApiError(400, "Invalid day or period.")
    if day == scheduler.SATURDAY_DAY and period > scheduler.SATURDAY_PERIODS:
        raise ApiError(400, f"Saturday is a half-day (Periods 1–{scheduler.SATURDAY_PERIODS} only, ending by 12:30 PM).")
    return sid, day, period


def _clash_all(conn, teacher_id, day, period, sid):
    return rows(conn.execute(
        """SELECT tt.section_id, sub.name AS subject, c.wing, c.name || ' - ' || s.name AS label, t.name AS teacher
           FROM timetable tt JOIN assignments a ON a.id=tt.assignment_id
           JOIN subjects sub ON sub.id=a.subject_id JOIN sections s ON s.id=tt.section_id
           JOIN classes c ON c.id=s.class_id JOIN teachers t ON t.id=tt.teacher_id
           WHERE tt.teacher_id=? AND tt.day=? AND tt.period=? AND tt.section_id<>?
           ORDER BY c.wing, c.name, s.name""",
        (teacher_id, day, period, sid),
    ))


def _clash(conn, teacher_id, day, period, sid):
    items = _clash_all(conn, teacher_id, day, period, sid)
    return items[0] if items else None


def _format_conflict(c, day, period, cur_wing):
    cw = c.get("wing") or "secondary"
    w_lbl = WING_LABELS.get(cw, cw)
    cross = (cw != cur_wing)
    scope_txt = f" [{w_lbl}]"
    return {
        "teacher": c["teacher"],
        "subject": c["subject"],
        "section": c["label"],
        "wing": cw,
        "wing_label": w_lbl,
        "cross_wing": cross,
        "day": day,
        "day_name": DAYS[day],
        "period": period,
        "message": (
            f"Teacher conflict on {DAYS[day]}, Period {period}: "
            f"{c['teacher']} is already assigned to {c['label']}{scope_txt} ({c['subject']})."
        ),
    }


def _resolve_slot_choice(conn, sid, body):
    """Resolve either `assignment_id` OR `(subject_id, teacher_id)` for a section slot.

    Strictly ensures the selected teacher is assigned to the selected subject in `assignments`.
    """
    aid = body.get("assignment_id")
    sub_id = body.get("subject_id")
    tid = body.get("teacher_id")
    if aid not in (None, "", 0):
        a = one(conn, """SELECT a.*, sub.name AS subject, sub.code, sub.color,
                                COALESCE(NULLIF(sub.subject_type,''), 'Core') AS subject_type,
                                t.name AS teacher
                         FROM assignments a JOIN subjects sub ON sub.id=a.subject_id JOIN teachers t ON t.id=a.teacher_id
                         WHERE a.id=?""", (int(aid),))
        if not a or a["section_id"] != sid:
            raise ApiError(400, "This subject is not assigned to this section.")
        return a
    if sub_id in (None, "", 0):
        return None
    sub_id = int(sub_id)
    if tid in (None, "", 0):
        raise ApiError(400, "Please select a teacher assigned to this subject.")
    tid = int(tid)
    # Strictly verify this teacher is allotted to teach this subject
    allowed = one(conn, "SELECT 1 FROM assignments WHERE subject_id=? AND teacher_id=? LIMIT 1", (sub_id, tid))
    if not allowed:
        raise ApiError(400, "Selected teacher is not assigned to teach this subject. Please choose a teacher assigned to this subject.")
    sec_asg = one(conn, """SELECT a.*, sub.name AS subject, sub.code, sub.color,
                                  COALESCE(NULLIF(sub.subject_type,''), 'Core') AS subject_type
                           FROM assignments a JOIN subjects sub ON sub.id=a.subject_id
                           WHERE a.section_id=? AND a.subject_id=?""", (sid, sub_id))
    if not sec_asg:
        raise ApiError(400, "This subject is not assigned to this section.")
    t_row = _teacher(conn, tid)
    sec_asg["teacher_id"] = tid
    sec_asg["teacher"] = t_row["name"]
    return sec_asg


@route("GET", "/api/timetable/slot-options", roles=TT_EDITORS)
def slot_options(req):
    sid, day, period = _slot_args(req.query)
    sec = _section(req.conn, sid)
    sec_wing = sec.get("wing") or "secondary"
    _check_wing_access(req, sec_wing, "edit timetable for")
    current = one(req.conn, "SELECT assignment_id, teacher_id FROM timetable WHERE section_id=? AND day=? AND period=?",
                  (sid, day, period))
    opts = rows(req.conn.execute(
        """SELECT a.id, a.subject_id, a.teacher_id, a.periods_per_week AS ppw, sub.name AS subject, sub.code, sub.color,
                  COALESCE(NULLIF(sub.subject_type,''), 'Core') AS subject_type, t.name AS teacher,
                  (SELECT COUNT(*) FROM timetable tt WHERE tt.assignment_id=a.id) AS scheduled,
                  (SELECT COUNT(DISTINCT tt.day || '-' || tt.period) FROM timetable tt WHERE tt.teacher_id=a.teacher_id) AS teacher_total_classes,
                  (SELECT COALESCE(SUM(a2.periods_per_week),0) FROM assignments a2 WHERE a2.teacher_id=a.teacher_id) AS teacher_assigned_classes,
                  (SELECT COUNT(DISTINCT tt.period) FROM timetable tt WHERE tt.teacher_id=a.teacher_id AND tt.day=?) AS teacher_day_classes
           FROM assignments a JOIN subjects sub ON sub.id=a.subject_id JOIN teachers t ON t.id=a.teacher_id
           WHERE a.section_id=? ORDER BY sub.name""", (day, sid)))

    # Build strict Subject -> Teachers map (ONLY teachers assigned to that particular subject)
    sub_ids = sorted({o["subject_id"] for o in opts})
    subject_teachers = {}
    if sub_ids:
        smarks = ",".join("?" * len(sub_ids))
        t_sub_rows = rows(req.conn.execute(
            f"""SELECT DISTINCT a.subject_id, t.id AS teacher_id, t.name AS teacher, t.department,
                       (SELECT COUNT(DISTINCT tt.day || '-' || tt.period) FROM timetable tt WHERE tt.teacher_id=t.id) AS teacher_total_classes,
                       (SELECT COALESCE(SUM(a2.periods_per_week),0) FROM assignments a2 WHERE a2.teacher_id=t.id) AS teacher_assigned_classes,
                       (SELECT COUNT(DISTINCT tt.period) FROM timetable tt WHERE tt.teacher_id=t.id AND tt.day=?) AS teacher_day_classes
                FROM assignments a JOIN teachers t ON t.id=a.teacher_id
                WHERE a.subject_id IN ({smarks})
                ORDER BY t.name""",
            [day] + sub_ids,
        ))
        for tr in t_sub_rows:
            clashes = _clash_all(req.conn, tr["teacher_id"], day, period, sid)
            formatted = [_format_conflict(c, day, period, sec_wing) for c in clashes]
            tr["conflicts"] = formatted
            tr["busy"] = formatted[0]["message"] if formatted else None
            subject_teachers.setdefault(str(tr["subject_id"]), []).append(tr)

    for o in opts:
        clashes = _clash_all(req.conn, o["teacher_id"], day, period, sid)
        if clashes:
            formatted = [_format_conflict(c, day, period, sec_wing) for c in clashes]
            o["conflicts"] = formatted
            o["conflict"] = formatted[0]
            o["busy"] = formatted[0]["message"]
        else:
            o["conflicts"] = []
            o["conflict"] = None
            o["busy"] = None
        is_opt = scheduler.is_optional_subject(o["subject_type"], o["subject"])
        is_p4 = scheduler.is_p4_plus_subject(o["subject"], o["subject_type"])
        o["is_p4_subject"] = is_p4
        if is_opt and period not in scheduler.OPTIONAL_ALLOWED_PERIODS:
            o["p4_warning"] = (
                f"Optional Subject rule: {o['subject']} (Optional) must be scheduled in Period 4, 5, or 6 only (not Period {period})."
            )
        elif is_p4 and period < 4:
            o["p4_warning"] = (
                f"Scheduling rule notice: {o['subject']} ({o['subject_type']}) should be scheduled from Period 4 onward (not Period {period})."
            )
        else:
            o["p4_warning"] = None
        o["current"] = bool(current and current["assignment_id"] == o["id"])
        o["full"] = o["scheduled"] >= o["ppw"] and not o["current"]
        # Attach teachers assigned to this subject (section's primary assigned teacher first)
        t_list = [dict(t) for t in subject_teachers.get(str(o["subject_id"]), [])]
        for t_item in t_list:
            t_item["is_primary"] = (t_item["teacher_id"] == o["teacher_id"])
            t_item["is_current"] = bool(current and current["assignment_id"] == o["id"] and current["teacher_id"] == t_item["teacher_id"])
        t_list.sort(key=lambda x: (0 if x["is_primary"] else 1, x["teacher"]))
        o["teachers"] = t_list

    return {
        "options": opts,
        "current": current["assignment_id"] if current else None,
        "current_teacher_id": current["teacher_id"] if current else None,
        "section_label": sec["label"],
        "wing_label": WING_LABELS.get(sec_wing, sec_wing),
        "day_name": DAYS[day],
        "period": period,
    }


@route("POST", "/api/timetable/validate-slot", roles=TT_EDITORS)
def slot_validate(req):
    """Real-time conflict & rule validation before saving a manual timetable edit."""
    sid, day, period = _slot_args(req.body)
    sec = _section(req.conn, sid)
    sec_wing = sec.get("wing") or "secondary"
    _check_wing_access(req, sec_wing, "edit timetable for")
    a = _resolve_slot_choice(req.conn, sid, req.body)
    if a is None:
        return {"valid": True, "conflicts": [], "warnings": []}
    clashes = _clash_all(req.conn, a["teacher_id"], day, period, sid)
    conflicts = [_format_conflict(c, day, period, sec_wing) for c in clashes]
    # Also prevent assigning the same teacher to two different subjects in the SAME section & SAME period
    same_sec_other = rows(req.conn.execute(
        """SELECT sub.name AS subject, t.name AS teacher
           FROM timetable tt JOIN assignments a2 ON a2.id=tt.assignment_id
           JOIN subjects sub ON sub.id=a2.subject_id JOIN teachers t ON t.id=tt.teacher_id
           WHERE tt.section_id=? AND tt.day=? AND tt.period=? AND tt.teacher_id=? AND a2.subject_id<>?""",
        (sid, day, period, a["teacher_id"], a["subject_id"]),
    ))
    for sc in same_sec_other:
        conflicts.append({
            "teacher": sc["teacher"],
            "subject": sc["subject"],
            "section": sec["label"],
            "wing": sec_wing,
            "wing_label": WING_LABELS.get(sec_wing, sec_wing),
            "cross_wing": False,
            "day": day,
            "day_name": DAYS[day],
            "period": period,
            "message": (
                f"Teacher conflict on {DAYS[day]}, Period {period}: "
                f"{sc['teacher']} is already assigned to {sc['subject']} in {sec['label']}."
            ),
        })
    warnings = []
    if scheduler.is_optional_subject(a["subject_type"], a["subject"]) and period not in scheduler.OPTIONAL_ALLOWED_PERIODS:
        warnings.append(
            f"Optional Subject rule: {a['subject']} (Optional) must be scheduled in Period 4, 5, or 6 only (not Period {period})."
        )
    elif period < 4 and scheduler.is_p4_plus_subject(a["subject"], a["subject_type"]):
        warnings.append(
            f"Period 4+ rule notice: {a['subject']} ({a['subject_type']}) is recommended from Period 4 onward, not Period {period}."
        )
    warnings.extend(
        tt_intelligence.inspect_slot_quality_warnings(
            req.conn, sid, day, period, a["teacher_id"], a["subject_id"], a["subject"], a["subject_type"]
        )
    )
    return {
        "valid": len(conflicts) == 0,
        "teacher": a["teacher"],
        "subject": a["subject"],
        "section_label": sec["label"],
        "day_name": DAYS[day],
        "period": period,
        "conflicts": conflicts,
        "warnings": warnings,
    }


@route("GET", "/api/timetable/validate", roles=STAFF)
def tt_validate_all(req):
    """Validate the entire Secondary + Higher Secondary timetable."""
    return scheduler.validate_timetable(req.conn)


def _check_timetable_not_frozen(req, wing: str = "secondary") -> None:
    from erp import timetable_approval as ta
    try:
        ta.assert_master_timetable_not_frozen(req.conn, wing=wing)
    except ta.TimetableApprovalError as exc:
        raise ApiError(exc.status, exc.message, extra={"code": exc.code} if exc.code else None)


@route("PUT", "/api/timetable/slot", roles=TT_EDITORS)
def slot_set(req):
    sid, day, period = _slot_args(req.body)
    sec = _section(req.conn, sid)
    sec_wing = sec.get("wing") or "secondary"
    _check_wing_access(req, sec_wing, "edit timetable for")
    _check_timetable_not_frozen(req, wing=sec_wing)
    existing = one(req.conn, "SELECT * FROM timetable WHERE section_id=? AND day=? AND period=?", (sid, day, period))
    if req.body.get("assignment_id") in (None, "", 0) and req.body.get("subject_id") in (None, "", 0):
        req.conn.execute("DELETE FROM timetable WHERE section_id=? AND day=? AND period=?", (sid, day, period))
        return {"ok": True}
    a = _resolve_slot_choice(req.conn, sid, req.body)
    if existing and existing["assignment_id"] == a["id"] and existing["teacher_id"] == a["teacher_id"]:
        return {"ok": True}
    clashes = _clash_all(req.conn, a["teacher_id"], day, period, sid)
    if clashes:
        formatted = [_format_conflict(c, day, period, sec_wing) for c in clashes]
        classes_txt = ", ".join(f"{f['section']} [{f['wing_label']}] ({f['subject']})" for f in formatted)
        raise ApiError(
            409,
            f"Teacher time conflict on {DAYS[day]}, Period {period}: "
            f"{a['teacher']} is already assigned to {classes_txt}. "
            f"Please choose another teacher/subject or resolve the conflicting period before saving.",
        )
    used = req.conn.execute("SELECT COUNT(*) FROM timetable WHERE assignment_id=?", (a["id"],)).fetchone()[0]
    if used >= a["periods_per_week"]:
        req.conn.execute("UPDATE assignments SET periods_per_week=? WHERE id=?", (used + 1, a["id"]))
    req.conn.execute("DELETE FROM timetable WHERE section_id=? AND day=? AND period=?", (sid, day, period))
    req.conn.execute("INSERT INTO timetable (section_id, day, period, assignment_id, teacher_id) VALUES (?,?,?,?,?)",
                     (sid, day, period, a["id"], a["teacher_id"]))
    if sec_wing == "secondary":
        latest_v2 = one(req.conn, "SELECT id, state FROM v2_versions ORDER BY id DESC LIMIT 1")
        if latest_v2 and (latest_v2.get("state") or "DRAFT") in ("DRAFT", "VALIDATED", "REJECTED", "RETURNED_FOR_CORRECTION"):
            v2_engine.hybrid_manual_edit(
                req.conn, latest_v2["id"], sid, day, period,
                a["subject_id"], a["teacher_id"], sec.get("room") or "", req.user["username"],
            )
    return {"ok": True}


def calculate_teacher_class_counts(conn, section_id=None):
    sync_timings(conn)
    return erp.compute_live_teacher_workloads(
        conn,
        section_id=int(section_id) if section_id and str(section_id).isdigit() else None,
        periods_per_day=len(PERIODS),
        sat_periods=scheduler.SATURDAY_PERIODS,
    )


@route("GET", "/api/timetable/teacher-counts", roles=STAFF)
def tt_teacher_counts(req):
    sid = req.query.get("section_id")
    return {
        "teachers": calculate_teacher_class_counts(req.conn, sid),
        "days": DAYS,
        "periods_per_day": len(PERIODS),
        "capacity": len(DAYS) * len(PERIODS),
    }


@route("POST", "/api/timetable/generate", roles=TT_EDITORS)
def tt_generate(req):
    sync_timings(req.conn)
    uw = _user_wing(req)
    _check_timetable_not_frozen(req, wing=uw)
    target = req.body.get("section_id") or "all"
    if target == "all":
        if uw in ("secondary", "hs"):
            ids = [
                r[0] for r in req.conn.execute(
                    "SELECT s.id FROM sections s JOIN classes c ON c.id=s.class_id WHERE c.wing=?",
                    (uw,)
                )
            ]
            scope_label = f"{WING_LABELS[uw]} (All Classes & Sections)"
        else:
            ids = [r[0] for r in req.conn.execute("SELECT id FROM sections")]
            scope_label = "All Classes & Sections"
        sid_filter = None
    else:
        try:
            sec = _section(req.conn, int(target))
            _check_wing_access(req, sec.get("wing") or "secondary", "generate timetable for")
            ids = [sec["id"]]
            sid_filter = sec["id"]
            scope_label = sec["label"]
        except (TypeError, ValueError):
            raise ApiError(400, "Choose a section to generate.")
    # scheduler.generate automatically treats all sections NOT in `ids` (including the entire other wing!)
    # as fixed_busy constraints so Secondary (VI-X) and HS (XI-XII) NEVER conflict.
    result = scheduler.generate(req.conn, ids)
    result["scope"] = scope_label
    result["section_id"] = sid_filter
    result["sections_count"] = len(ids)
    result["wing"] = uw
    result["days"] = DAYS
    result["teacher_counts"] = calculate_teacher_class_counts(req.conn, sid_filter)
    return result


@route("DELETE", "/api/timetable/section/(\\d+)", roles=TT_EDITORS)
def tt_clear(req, sid):
    sec = _section(req.conn, int(sid))
    sec_wing = sec.get("wing") or "secondary"
    _check_wing_access(req, sec_wing, "clear timetable for")
    _check_timetable_not_frozen(req, wing=sec_wing)
    req.conn.execute("DELETE FROM timetable WHERE section_id=?", (int(sid),))
    return {"ok": True}


# --------------------------------------------------------------------------- Excel export
def _tint(hex_color, amount=0.8):
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    r, g, b = (int(x + (255 - x) * amount) for x in (r, g, b))
    return f"{r:02X}{g:02X}{b:02X}"


def _grid_sheet(wb, sheet_name, title, subtitle, cell_map, school_name=SCHOOL_NAME, governance=None):
    """cell_map: (day, period) -> (text, colour)"""
    ws = wb.add_sheet(sheet_name)
    st_title = wb.style(bold=True, size=16, color="312E81", h="left")
    st_sub = wb.style(italic=True, size=10, color="475569", h="left")
    st_head = wb.style(bold=True, color="FFFFFF", fill="4F46E5", border=True, h="center", wrap=True)
    st_day = wb.style(bold=True, color="312E81", fill="EEF2FF", border=True, h="center")
    st_break = wb.style(bold=True, color="92400E", fill="FEF3C7", border=True, h="center", rotate=90)
    st_free = wb.style(italic=True, size=9, color="94A3B8", fill="F8FAFC", border=True, h="center")
    active_breaks = [BREAK] + ([BREAK2] if BREAK2.get("enabled") and BREAK2.get("after") != BREAK.get("after") else [])
    breaks_by_after = {b["after"]: b for b in active_breaks}
    ncols = 1 + len(PERIODS) + len(breaks_by_after)
    ws.merge(1, 1, 1, ncols)
    ws.set(1, 1, title, st_title)
    ws.merge(2, 1, 2, ncols)
    ws.set(2, 1, subtitle, st_sub)
    if governance:
        st_gov = wb.style(
            bold=True,
            size=9,
            color="065F46" if governance.get("is_official") else "991B1B",
            fill="D1FAE5" if governance.get("is_official") else "FEE2E2",
            h="left",
        )
        ws.merge(3, 1, 3, ncols)
        ws.set(3, 1, governance.get("banner_text") or "", st_gov)
        ws.heights[3] = 20
    ws.heights[1] = 28
    ws.set(4, 1, "Day / Period", st_head)
    ws.widths[1] = 14
    col_of = {}
    col = 2
    for p in PERIODS:
        col_of[p["no"]] = col
        ws.set(4, col, f"Period {p['no']}\n{p['start']} - {p['end']}", st_head)
        ws.widths[col] = 19
        col += 1
        brk = breaks_by_after.get(p["no"])
        if brk:
            ws.set(4, col, f"{brk['label']}\n{brk['start']}", st_head)
            ws.widths[col] = 9
            ws.merge(5, col, 4 + len(DAYS), col)
            ws.set(5, col, brk["label"].upper(), st_break)
            for r in range(6, 5 + len(DAYS)):
                ws.set(r, col, "", st_break)
            col += 1
    ws.heights[4] = 34
    for d, day in enumerate(DAYS):
        r = 5 + d
        ws.heights[r] = 42
        ws.set(r, 1, day, st_day)
        for p in PERIODS:
            entry = cell_map.get((d, p["no"]))
            if entry:
                text, color = entry
                ws.set(r, col_of[p["no"]], text,
                       wb.style(size=10, color="1E293B", fill=_tint(color), border=True, h="center", wrap=True))
            elif d == scheduler.SATURDAY_DAY and p["no"] > scheduler.SATURDAY_PERIODS:
                ws.set(r, col_of[p["no"]], "Half-Day Off", st_free)
            else:
                ws.set(r, col_of[p["no"]], "Free", st_free)
    foot = 6 + len(DAYS)
    ws.merge(foot, 1, foot, ncols)
    gov_foot = f"  |  {governance['approval_footer']}" if governance and governance.get("approval_footer") else ""
    ws.set(foot, 1, f"Generated on {datetime.datetime.now():%d %b %Y, %I:%M %p} - {school_name}{gov_foot}  |  © 2026 Beehive. All rights reserved.",
           wb.style(italic=True, size=9, color="94A3B8", h="left"))
    ws.freeze = (5, 2)
    return ws


def _section_sheet(wb, conn, sid):
    sch = get_school_name(conn)
    gov = erp.get_export_governance_meta(conn)
    g = section_grid(conn, sid)
    s = g["section"]
    grouped = {}
    for c in g["cells"]:
        grouped.setdefault((c["day"], c["period"]), []).append(c)
    cmap = {}
    for k, items in grouped.items():
        if len(items) == 1:
            c = items[0]
            cmap[k] = (f"{c['subject']}\n{c['teacher']}", c["color"])
        else:
            lines = ["ALL OPTIONALS (Simultaneous)"] + [f"{c['subject']} ({c['teacher']})" for c in items]
            cmap[k] = ("\n".join(lines), "#7c3aed")
    sub = f"Session: {gov['session_name']}   |   Stream: {s['stream'] or '-'}   |   Room: {s['room'] or '-'}   |   {len(grouped)} period slots per week"
    _grid_sheet(wb, s["label"], f"{sch} - {s['label']} Timetable", sub, cmap, sch, governance=gov)
    return s


def _teacher_sheet(wb, conn, tid):
    sch = get_school_name(conn)
    gov = erp.get_export_governance_meta(conn)
    g = teacher_grid(conn, tid)
    t = g["teacher"]
    grouped = {}
    for c in g["cells"]:
        grouped.setdefault((c["day"], c["period"]), []).append(c)
    cmap = {}
    for k, items in grouped.items():
        c = items[0]
        secs = " & ".join(dict.fromkeys(x["section_label"] for x in items))
        room_txt = f" ({c['room']})" if (len(items) == 1 and c["room"]) else ""
        cmap[k] = (f"{c['subject']}\n{secs}{room_txt}", c["color"])
    actual_cnt = len(grouped)
    cov_cnt = len(g["cells"])
    comb_cnt = max(0, cov_cnt - actual_cnt)
    comb_note = f" ({cov_cnt} section coverage, {comb_cnt} combined)" if comb_cnt > 0 else ""
    sub = f"Session: {gov['session_name']}   |   Department: {t['department'] or '-'}   |   Teaching load: {actual_cnt} actual periods/wk{comb_note}"
    _grid_sheet(wb, t["name"], f"{sch} - Teacher Timetable: {t['name']}", sub, cmap, sch, governance=gov)
    return t


def _fname(s):
    return re.sub(r"[^A-Za-z0-9_-]+", "_", s).strip("_") + ".xlsx"


@route("GET", "/api/export/section/(\\d+)", roles=STAFF)
def export_section(req, sid):
    wb = Workbook()
    s = _section_sheet(wb, req.conn, int(sid))
    return FileResult(wb.to_bytes(), _fname(f"Timetable_{s['label']}"), XLSX)


@route("GET", "/api/export/teacher/(\\d+)", roles=EVERYONE)
def export_teacher(req, tid):
    tid = int(tid)
    if req.user["role"] == "teacher" and req.user["teacher_id"] != tid:
        raise ApiError(403, "Teachers can only download their own timetable.")
    wb = Workbook()
    t = _teacher_sheet(wb, req.conn, tid)
    return FileResult(wb.to_bytes(), _fname(f"Timetable_{t['name']}"), XLSX)


def _day_sheet(wb, conn, day_idx, wing="all"):
    sch = get_school_name(conn)
    gov = erp.get_export_governance_meta(conn)
    g = day_grid(conn, day_idx, wing)
    dname = g["day_name"]
    is_sat = g["is_saturday"]
    max_p = g["max_period"]
    show_periods = [p for p in PERIODS if p["no"] <= max_p]
    active_breaks = [BREAK] + ([BREAK2] if BREAK2.get("enabled") and BREAK2.get("after") != BREAK.get("after") else [])
    breaks_by_after = {b["after"]: b for b in active_breaks if b["after"] < max_p}

    ws = wb.add_sheet(dname)
    st_title = wb.style(bold=True, size=16, color="312E81", h="left")
    st_sub = wb.style(italic=True, size=10, color="475569", h="left")
    st_head = wb.style(bold=True, color="FFFFFF", fill="4F46E5", border=True, h="center", wrap=True)
    st_sec = wb.style(bold=True, color="312E81", fill="EEF2FF", border=True, h="left")
    st_break = wb.style(bold=True, color="92400E", fill="FEF3C7", border=True, h="center", rotate=90)
    st_free = wb.style(italic=True, size=9, color="94A3B8", fill="F8FAFC", border=True, h="center")

    secs = g["sections"]
    ncols = 1 + len(show_periods) + len(breaks_by_after)
    ws.merge(1, 1, 1, ncols)
    ws.set(1, 1, f"{sch} - {dname} Timetable (Day-Wise)", st_title)
    ws.merge(2, 1, 2, ncols)
    end_t = show_periods[-1]["end"] if show_periods else "12:10"
    start_t = show_periods[0]["start"] if show_periods else "09:20"
    sub = f"Session: {gov['session_name']}   |   Day: {dname}{' (Half-Day)' if is_sat else ' (Full Day)'}   |   Timings: {start_t} - {end_t}   |   {len(secs)} Classes/Sections"
    ws.set(2, 1, sub, st_sub)
    st_gov = wb.style(
        bold=True,
        size=9,
        color="065F46" if gov.get("is_official") else "991B1B",
        fill="D1FAE5" if gov.get("is_official") else "FEE2E2",
        h="left",
    )
    ws.merge(3, 1, 3, ncols)
    ws.set(3, 1, gov.get("banner_text") or "", st_gov)
    ws.heights[3] = 20
    ws.heights[1] = 28
    ws.set(4, 1, "Class & Section", st_head)
    ws.widths[1] = 20

    col_of = {}
    col = 2
    nrows = max(1, len(secs))
    for p in show_periods:
        col_of[p["no"]] = col
        ws.set(4, col, f"Period {p['no']}\n{p['start']} - {p['end']}", st_head)
        ws.widths[col] = 20
        col += 1
        brk = breaks_by_after.get(p["no"])
        if brk:
            ws.set(4, col, f"{brk['label']}\n{brk['start']}", st_head)
            ws.widths[col] = 9
            ws.merge(5, col, 4 + nrows, col)
            ws.set(5, col, brk["label"].upper(), st_break)
            for r in range(6, 5 + nrows):
                ws.set(r, col, "", st_break)
            col += 1
    ws.heights[4] = 34

    cmap = {(c["section_id"], c["period"]): c for c in g["cells"]}
    for idx, s in enumerate(secs):
        r = 5 + idx
        ws.heights[r] = 40
        ws.set(r, 1, s["label"], st_sec)
        for p in show_periods:
            entry = cmap.get((s["id"], p["no"]))
            if entry:
                text = f"{entry['subject']}\n{entry['teacher']}"
                ws.set(r, col_of[p["no"]], text,
                       wb.style(size=9, color="1E293B", fill=_tint(entry["color"]), border=True, h="center", wrap=True))
            else:
                ws.set(r, col_of[p["no"]], "Free", st_free)

    foot = 6 + nrows
    ws.merge(foot, 1, foot, ncols)
    ws.set(foot, 1, f"Generated on {datetime.datetime.now():%d %b %Y, %I:%M %p} - {sch}  |  {gov['approval_footer']}  |  © 2026 Beehive. All rights reserved.",
           wb.style(italic=True, size=9, color="94A3B8", h="left"))
    ws.freeze = (5, 2)
    return dname


@route("GET", "/api/export/day/(\\d+)", roles=STAFF)
def export_day(req, day_idx):
    wb = Workbook()
    dname = _day_sheet(wb, req.conn, int(day_idx), _user_wing(req))
    return FileResult(wb.to_bytes(), _fname(f"Timetable_{dname}_DayWise"), XLSX)


@route("GET", "/api/export/day/all", roles=STAFF)
def export_day_all(req):
    wb = Workbook()
    uw = _user_wing(req)
    for d_idx in range(len(DAYS)):
        _day_sheet(wb, req.conn, d_idx, uw)
    return FileResult(wb.to_bytes(), f"DayWise_Master_Timetable_{datetime.date.today():%Y-%m-%d}.xlsx", XLSX)


@route("GET", "/api/export/governance", roles=EVERYONE)
def export_governance(req):
    return {"school_name": get_school_name(req.conn), **erp.get_export_governance_meta(req.conn)}


@route("GET", "/api/export/all", roles=STAFF)
def export_all(req):
    wb = Workbook()
    conn = req.conn
    gov = erp.get_export_governance_meta(conn)
    summary = wb.add_sheet("Summary")
    st_title = wb.style(bold=True, size=16, color="312E81", h="left")
    st_gov = wb.style(
        bold=True,
        size=10,
        color="065F46" if gov.get("is_official") else "991B1B",
        fill="D1FAE5" if gov.get("is_official") else "FEE2E2",
        h="left",
    )
    st_head = wb.style(bold=True, color="FFFFFF", fill="4F46E5", border=True, h="center", wrap=True)
    st_td = wb.style(size=10, border=True, h="left")
    st_num = wb.style(size=10, border=True, h="center")
    summary.merge(1, 1, 1, 7)
    summary.set(1, 1, f"{get_school_name(conn)} - Master Timetable ({gov['session_name']})", st_title)
    summary.heights[1] = 28
    summary.merge(2, 1, 2, 7)
    summary.set(2, 1, gov["banner_text"], st_gov)
    summary.heights[2] = 22
    summary.set(3, 1, "Section", st_head)
    summary.set(3, 2, "Stream", st_head)
    summary.set(3, 3, "Room", st_head)
    summary.set(3, 4, "Periods Required", st_head)
    summary.set(3, 5, "Periods Scheduled", st_head)
    secs = rows(conn.execute(RESOURCES["sections"]["list"]))
    r = 4
    for s in secs:
        summary.set(r, 1, s["label"], st_td)
        summary.set(r, 2, s["stream"] or "-", st_td)
        summary.set(r, 3, s["room"] or "-", st_td)
        summary.set(r, 4, s["periods_required"], st_num)
        summary.set(r, 5, s["periods_scheduled"], st_num)
        r += 1
    r += 1
    summary.set(r, 1, "Teacher", st_head)
    summary.set(r, 2, "Department", st_head)
    summary.set(r, 3, "Subjects", st_head)
    summary.set(r, 4, "Periods Assigned", st_head)
    summary.set(r, 5, "Actual Teaching Periods", st_head)
    summary.set(r, 6, "Section Coverage", st_head)
    summary.set(r, 7, "Combined / Practical", st_head)
    r += 1
    wl_map = {w["id"]: w for w in erp.compute_live_teacher_workloads(conn, periods_per_day=len(PERIODS), sat_periods=scheduler.SATURDAY_PERIODS)}
    sub_by_tid = {t["id"]: (t["subjects"] or "-") for t in rows(conn.execute(RESOURCES["teachers"]["list"]))}
    for t in sorted(wl_map.values(), key=lambda x: x["name"]):
        summary.set(r, 1, t["name"], st_td)
        summary.set(r, 2, t["department"] or "-", st_td)
        summary.set(r, 3, (sub_by_tid.get(t["id"]) or "-").replace(",", ", "), st_td)
        summary.set(r, 4, t["assigned_classes"], st_num)
        summary.set(r, 5, t["actual_weekly_periods"], st_num)
        summary.set(r, 6, t["section_coverage"], st_num)
        summary.set(r, 7, f"{t['combined_periods']} comb / {t['practical_periods']} prac", st_num)
        r += 1
    for c, w in zip(range(1, 8), (26, 18, 32, 16, 20, 16, 20)):
        summary.widths[c] = w
    for s in secs:
        _section_sheet(wb, conn, s["id"])
    for t in rows(conn.execute("SELECT id FROM teachers ORDER BY name")):
        _teacher_sheet(wb, conn, t["id"])
    return FileResult(wb.to_bytes(), f"Master_Timetable_{datetime.date.today():%Y-%m-%d}.xlsx", XLSX)


# --------------------------------------------------------------------------- PDF export (Landscape A4 Grid)
def _pdf_esc(text: str) -> str:
    clean = re.sub(r"[^\x20-\x7e]", " ", str(text or ""))
    return clean.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _hex_rgb(hex_color: str, tint: float = 0.0):
    h = (hex_color or "#4f46e5").lstrip("#")
    if len(h) != 6:
        h = "4f46e5"
    r, g, b = (int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    if tint > 0:
        r = r + (1.0 - r) * tint
        g = g + (1.0 - g) * tint
        b = b + (1.0 - b) * tint
    return f"{r:.3f} {g:.3f} {b:.3f}"


def _build_pdf_document(page_streams: list) -> bytes:
    """Wrap one or more landscape A4 page content streams (842 x 595 pt) into a valid PDF."""
    import io
    objs = []

    def add_obj(b: bytes) -> int:
        objs.append(b)
        return len(objs)

    add_obj(b"<< /Type /Catalog /Pages 2 0 R >>")
    add_obj(b"")  # placeholder for Pages
    add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")

    page_ids = []
    for raw_stream in page_streams:
        comp = zlib.compress(raw_stream.encode("latin-1", errors="ignore"))
        sid = add_obj(
            f"<< /Length {len(comp)} /Filter /FlateDecode >>\nstream\n".encode("latin-1")
            + comp
            + b"\nendstream"
        )
        pid = add_obj(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 842 595] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {sid} 0 R >>".encode("latin-1")
        )
        page_ids.append(pid)

    kids = " ".join(f"{p} 0 R" for p in page_ids)
    objs[1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode("latin-1")

    buf = io.BytesIO()
    buf.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for i, body in enumerate(objs, 1):
        offsets.append(buf.tell())
        buf.write(f"{i} 0 obj\n".encode("latin-1"))
        buf.write(body)
        buf.write(b"\nendobj\n")

    xref_pos = buf.tell()
    buf.write(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("latin-1"))
    for off in offsets[1:]:
        buf.write(f"{off:010d} 00000 n \n".encode("latin-1"))
    buf.write(
        f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
    )
    return buf.getvalue()


def _render_grid_pdf_page(title: str, subtitle: str, cell_map: dict, school_name: str, governance: dict | None = None) -> str:
    """Render a full weekly timetable grid page in landscape A4 (842 x 595 pt)."""
    cmds = []
    # Top header banner
    cmds.append("0.192 0.180 0.506 rg 30 525 782 46 re f")
    cmds.append(f"BT /F2 15 Tf 1 1 1 rg 44 550 Td ({_pdf_esc(title)}) Tj ET")
    cmds.append(f"BT /F1 9.5 Tf 0.88 0.91 1 rg 44 534 Td ({_pdf_esc(subtitle)}) Tj ET")
    if governance:
        badge_col = "0.06 0.59 0.41" if governance.get("is_official") else "0.86 0.15 0.15"
        cmds.append(f"{badge_col} rg 602 533 200 28 re f")
        cmds.append(f"BT /F2 9 Tf 1 1 1 rg 612 544 Td ({_pdf_esc(governance.get('watermark_text') or governance.get('status_badge'))}) Tj ET")

    # Column geometry (dynamically fits 1 or 2 recess columns inside 782pt usable width)
    active_breaks = [BREAK] + ([BREAK2] if BREAK2.get("enabled") and BREAK2.get("after") != BREAK.get("after") else [])
    breaks_by_after = {b["after"]: b for b in active_breaks}
    x0 = 30
    day_w = 70
    brk_w = 42 if len(breaks_by_after) > 1 else 46
    per_w = (782 - day_w - brk_w * len(breaks_by_after)) / max(1, len(PERIODS))
    top_y = 510
    hdr_h = 34
    row_h = 68

    # Table Header Row
    cmds.append(f"0.310 0.275 0.898 rg {x0} {top_y - hdr_h} {day_w} {hdr_h} re f")
    cmds.append(f"BT /F2 10 Tf 1 1 1 rg {x0 + 14} {top_y - 21} Td (DAY) Tj ET")

    col_x = {}
    brk_cols = []
    cx = x0 + day_w
    for p in PERIODS:
        col_x[p["no"]] = cx
        cmds.append(f"0.310 0.275 0.898 rg {cx:.2f} {top_y - hdr_h} {per_w:.2f} {hdr_h} re f")
        cmds.append(f"0.85 0.88 0.95 RG 0.7 w {cx:.2f} {top_y - hdr_h} {per_w:.2f} {hdr_h} re S")
        cmds.append(f"BT /F2 9 Tf 1 1 1 rg {cx + 12:.2f} {top_y - 15} Td (Period {p['no']}) Tj ET")
        cmds.append(f"BT /F1 7.4 Tf 0.88 0.90 1 rg {cx + 10:.2f} {top_y - 27} Td ({p['start']}-{p['end']}) Tj ET")
        cx += per_w
        brk = breaks_by_after.get(p["no"])
        if brk:
            brk_cols.append((cx, brk))
            cmds.append(f"0.96 0.62 0.04 rg {cx:.2f} {top_y - hdr_h} {brk_w} {hdr_h} re f")
            cmds.append(f"BT /F2 8 Tf 1 1 1 rg {cx + 5:.2f} {top_y - 15} Td (RECESS) Tj ET")
            cmds.append(f"BT /F1 6.8 Tf 1 1 1 rg {cx + 3:.2f} {top_y - 27} Td ({brk['start']}-{brk['end']}) Tj ET")
            cx += brk_w

    # Day rows
    for d_idx, day_name in enumerate(DAYS):
        ry = top_y - hdr_h - (d_idx + 1) * row_h
        cmds.append(f"0.933 0.949 1.0 rg {x0} {ry} {day_w} {row_h} re f")
        cmds.append(f"0.79 0.83 0.91 RG 0.7 w {x0} {ry} {day_w} {row_h} re S")
        cmds.append(f"BT /F2 10 Tf 0.19 0.18 0.51 rg {x0 + 10} {ry + row_h / 2 - 4} Td ({_pdf_esc(day_name)}) Tj ET")

        for p in PERIODS:
            px = col_x[p["no"]]
            entry = cell_map.get((d_idx, p["no"]))
            if entry:
                line1, line2, code, color = entry
                cmds.append(f"{_hex_rgb(color, 0.84)} rg {px:.2f} {ry} {per_w:.2f} {row_h} re f")
                cmds.append(f"{_hex_rgb(color, 0.0)} rg {px:.2f} {ry} 3.5 {row_h} re f")
                cmds.append(f"0.80 0.84 0.90 RG 0.6 w {px:.2f} {ry} {per_w:.2f} {row_h} re S")
                cmds.append(f"BT /F2 7.5 Tf {_hex_rgb(color, 0.0)} rg {px + 7:.2f} {ry + row_h - 14} Td ({_pdf_esc(code)}) Tj ET")
                cmds.append(f"BT /F2 8.8 Tf 0.06 0.09 0.16 rg {px + 7:.2f} {ry + row_h - 30} Td ({_pdf_esc(line1[:14])}) Tj ET")
                cmds.append(f"BT /F1 7.6 Tf 0.28 0.33 0.41 rg {px + 7:.2f} {ry + row_h - 45} Td ({_pdf_esc(line2[:16])}) Tj ET")
            else:
                lbl_empty = "Half-Day" if (d_idx == scheduler.SATURDAY_DAY and p["no"] > scheduler.SATURDAY_PERIODS) else "Free"
                cmds.append(f"0.98 0.985 0.995 rg {px:.2f} {ry} {per_w:.2f} {row_h} re f")
                cmds.append(f"0.84 0.87 0.92 RG 0.6 w {px:.2f} {ry} {per_w:.2f} {row_h} re S")
                cmds.append(f"BT /F1 8.2 Tf 0.65 0.70 0.78 rg {px + per_w / 2 - 14:.2f} {ry + row_h / 2 - 3} Td ({lbl_empty}) Tj ET")

    # Break column(s) spanning all days
    total_rows_h = len(DAYS) * row_h
    by = top_y - hdr_h - total_rows_h
    for brk_x, brk in brk_cols:
        cmds.append(f"0.996 0.953 0.780 rg {brk_x:.2f} {by} {brk_w} {total_rows_h} re f")
        cmds.append(f"0.92 0.82 0.50 RG 0.7 w {brk_x:.2f} {by} {brk_w} {total_rows_h} re S")
        lbl = (brk.get("label") or "RECESS").upper()[:12]
        for idx, ch in enumerate(lbl):
            cy = by + total_rows_h - 42 - idx * 28
            cmds.append(f"BT /F2 9 Tf 0.57 0.25 0.05 rg {brk_x + brk_w / 2 - 3:.2f} {cy} Td ({_pdf_esc(ch)}) Tj ET")

    # Footer
    gov_foot = f"  |  {governance['approval_footer']}" if governance and governance.get("approval_footer") else ""
    stamp = f"Generated on {datetime.datetime.now():%d %b %Y, %I:%M %p}  |  {school_name}{gov_foot}  |  Copyright (c) 2026 Beehive. All rights reserved."
    cmds.append(f"BT /F1 8.2 Tf 0.45 0.50 0.58 rg 30 22 Td ({_pdf_esc(stamp)}) Tj ET")
    return "\n".join(cmds)


def _section_pdf_page(conn, sid):
    sch = get_school_name(conn)
    gov = erp.get_export_governance_meta(conn)
    g = section_grid(conn, sid)
    s = g["section"]
    cmap = {
        (c["day"], c["period"]): (c["subject"], c["teacher"], c["code"], c["color"])
        for c in g["cells"]
    }
    sub = f"Session: {gov['session_name']}  |  Stream: {s['stream'] or '-'}  |  Room: {s['room'] or '-'}  |  {len(g['cells'])} periods/wk"
    page = _render_grid_pdf_page(f"{sch} - {s['label']} Timetable", sub, cmap, sch, governance=gov)
    return s, page


def _teacher_pdf_page(conn, tid):
    sch = get_school_name(conn)
    gov = erp.get_export_governance_meta(conn)
    g = teacher_grid(conn, tid)
    t = g["teacher"]
    cmap = {
        (c["day"], c["period"]): (
            c["subject"],
            c["section_label"] + (f" ({c['room']})" if c["room"] else ""),
            c["code"],
            c["color"],
        )
        for c in g["cells"]
    }
    sub = f"Session: {gov['session_name']}  |  Department: {t['department'] or '-'}  |  Teaching Load: {len(g['cells'])} periods/wk"
    page = _render_grid_pdf_page(f"{sch} - Teacher Timetable: {t['name']}", sub, cmap, sch, governance=gov)
    return t, page


def _pdf_fname(s):
    return re.sub(r"[^A-Za-z0-9_-]+", "_", s).strip("_") + ".pdf"


@route("GET", "/api/export/pdf/section/(\\d+)", roles=STAFF)
def export_pdf_section(req, sid):
    s, page = _section_pdf_page(req.conn, int(sid))
    return FileResult(_build_pdf_document([page]), _pdf_fname(f"Timetable_{s['label']}"), PDF_MIME)


@route("GET", "/api/export/pdf/teacher/(\\d+)", roles=EVERYONE)
def export_pdf_teacher(req, tid):
    tid = int(tid)
    if req.user["role"] == "teacher" and req.user["teacher_id"] != tid:
        raise ApiError(403, "Teachers can only download their own timetable.")
    t, page = _teacher_pdf_page(req.conn, tid)
    return FileResult(_build_pdf_document([page]), _pdf_fname(f"Timetable_{t['name']}"), PDF_MIME)


def _day_pdf_page(conn, day_idx, wing="all"):
    sch = get_school_name(conn)
    gov = erp.get_export_governance_meta(conn)
    g = day_grid(conn, day_idx, wing)
    dname = g["day_name"]
    is_sat = g["is_saturday"]
    max_p = g["max_period"]
    show_periods = [p for p in PERIODS if p["no"] <= max_p]
    active_breaks = [BREAK] + ([BREAK2] if BREAK2.get("enabled") and BREAK2.get("after") != BREAK.get("after") else [])
    breaks_by_after = {b["after"]: b for b in active_breaks if b["after"] < max_p}
    secs = g["sections"]

    start_t = show_periods[0]["start"] if show_periods else "09:20"
    end_t = show_periods[-1]["end"] if show_periods else "12:10"
    title = f"{sch} - {dname} Timetable (Day-Wise)"
    sub = f"Session: {gov['session_name']}  |  {dname}{' (Half-Day)' if is_sat else ' (Full Day)'}  |  {start_t}-{end_t}  |  {len(secs)} Sections"

    cmds = []
    cmds.append("0.192 0.180 0.506 rg 30 525 782 46 re f")
    cmds.append(f"BT /F2 15 Tf 1 1 1 rg 44 550 Td ({_pdf_esc(title)}) Tj ET")
    cmds.append(f"BT /F1 9.5 Tf 0.88 0.91 1 rg 44 534 Td ({_pdf_esc(sub)}) Tj ET")
    badge_col = "0.06 0.59 0.41" if gov.get("is_official") else "0.86 0.15 0.15"
    cmds.append(f"{badge_col} rg 602 533 200 28 re f")
    cmds.append(f"BT /F2 9 Tf 1 1 1 rg 612 544 Td ({_pdf_esc(gov.get('watermark_text') or gov.get('status_badge'))}) Tj ET")

    x0 = 30
    sec_w = 88
    brk_w = 38 if len(breaks_by_after) > 1 else 44
    per_w = (782 - sec_w - brk_w * len(breaks_by_after)) / max(1, len(show_periods))
    top_y = 510
    hdr_h = 32
    avail_h = 442
    row_h = min(56.0, avail_h / max(1, len(secs)))

    cmds.append(f"0.310 0.275 0.898 rg {x0} {top_y - hdr_h} {sec_w} {hdr_h} re f")
    cmds.append(f"BT /F2 9.5 Tf 1 1 1 rg {x0 + 8} {top_y - 20} Td (CLASS / SEC) Tj ET")

    col_x = {}
    brk_cols = []
    cx = x0 + sec_w
    for p in show_periods:
        col_x[p["no"]] = cx
        cmds.append(f"0.310 0.275 0.898 rg {cx:.2f} {top_y - hdr_h} {per_w:.2f} {hdr_h} re f")
        cmds.append(f"0.85 0.88 0.95 RG 0.7 w {cx:.2f} {top_y - hdr_h} {per_w:.2f} {hdr_h} re S")
        cmds.append(f"BT /F2 9 Tf 1 1 1 rg {cx + 10:.2f} {top_y - 14} Td (Period {p['no']}) Tj ET")
        cmds.append(f"BT /F1 7.3 Tf 0.88 0.90 1 rg {cx + 8:.2f} {top_y - 25} Td ({p['start']}-{p['end']}) Tj ET")
        cx += per_w
        brk = breaks_by_after.get(p["no"])
        if brk:
            brk_cols.append((cx, brk))
            cmds.append(f"0.96 0.62 0.04 rg {cx:.2f} {top_y - hdr_h} {brk_w} {hdr_h} re f")
            cmds.append(f"BT /F2 7.5 Tf 1 1 1 rg {cx + 4:.2f} {top_y - 14} Td (RECESS) Tj ET")
            cmds.append(f"BT /F1 6.5 Tf 1 1 1 rg {cx + 2:.2f} {top_y - 25} Td ({brk['start']}-{brk['end']}) Tj ET")
            cx += brk_w

    cmap = {(c["section_id"], c["period"]): c for c in g["cells"]}
    for idx, s in enumerate(secs):
        ry = top_y - hdr_h - (idx + 1) * row_h
        cmds.append(f"0.933 0.949 1.0 rg {x0} {ry:.2f} {sec_w} {row_h:.2f} re f")
        cmds.append(f"0.79 0.83 0.91 RG 0.7 w {x0} {ry:.2f} {sec_w} {row_h:.2f} re S")
        cmds.append(f"BT /F2 8.8 Tf 0.19 0.18 0.51 rg {x0 + 7} {ry + row_h / 2 - 3:.2f} Td ({_pdf_esc(s['label'][:14])}) Tj ET")
        for p in show_periods:
            px = col_x[p["no"]]
            entry = cmap.get((s["id"], p["no"]))
            if entry:
                cmds.append(f"{_hex_rgb(entry['color'], 0.85)} rg {px:.2f} {ry:.2f} {per_w:.2f} {row_h:.2f} re f")
                cmds.append(f"{_hex_rgb(entry['color'], 0.0)} rg {px:.2f} {ry:.2f} 3 {row_h:.2f} re f")
                cmds.append(f"0.80 0.84 0.90 RG 0.6 w {px:.2f} {ry:.2f} {per_w:.2f} {row_h:.2f} re S")
                cmds.append(f"BT /F2 7.8 Tf 0.06 0.09 0.16 rg {px + 6:.2f} {ry + row_h - 15:.2f} Td ({_pdf_esc(entry['subject'][:14])}) Tj ET")
                cmds.append(f"BT /F1 6.9 Tf 0.28 0.33 0.41 rg {px + 6:.2f} {ry + row_h - 27:.2f} Td ({_pdf_esc(entry['teacher'][:16])}) Tj ET")
            else:
                cmds.append(f"0.98 0.985 0.995 rg {px:.2f} {ry:.2f} {per_w:.2f} {row_h:.2f} re f")
                cmds.append(f"0.84 0.87 0.92 RG 0.6 w {px:.2f} {ry:.2f} {per_w:.2f} {row_h:.2f} re S")
                cmds.append(f"BT /F1 7.8 Tf 0.65 0.70 0.78 rg {px + per_w / 2 - 8:.2f} {ry + row_h / 2 - 3:.2f} Td (Free) Tj ET")

    total_rows_h = max(1, len(secs)) * row_h
    by = top_y - hdr_h - total_rows_h
    for brk_x, brk in brk_cols:
        cmds.append(f"0.996 0.953 0.780 rg {brk_x:.2f} {by:.2f} {brk_w} {total_rows_h:.2f} re f")
        cmds.append(f"0.92 0.82 0.50 RG 0.7 w {brk_x:.2f} {by:.2f} {brk_w} {total_rows_h:.2f} re S")
        lbl = (brk.get("label") or "RECESS").upper()[:12]
        step = min(26.0, max(12.0, (total_rows_h - 30) / max(1, len(lbl))))
        for i_ch, ch in enumerate(lbl):
            cy = by + total_rows_h - 28 - i_ch * step
            cmds.append(f"BT /F2 8.5 Tf 0.57 0.25 0.05 rg {brk_x + brk_w / 2 - 3:.2f} {cy:.2f} Td ({_pdf_esc(ch)}) Tj ET")

    stamp = f"Generated on {datetime.datetime.now():%d %b %Y, %I:%M %p}  |  {sch}  |  {gov['approval_footer']}  |  Copyright (c) 2026 Beehive. All rights reserved."
    cmds.append(f"BT /F1 8.2 Tf 0.45 0.50 0.58 rg 30 22 Td ({_pdf_esc(stamp)}) Tj ET")
    return dname, "\n".join(cmds)


@route("GET", "/api/export/pdf/day/(\\d+)", roles=STAFF)
def export_pdf_day(req, day_idx):
    dname, page = _day_pdf_page(req.conn, int(day_idx), _user_wing(req))
    return FileResult(_build_pdf_document([page]), _pdf_fname(f"Timetable_{dname}_DayWise"), PDF_MIME)


@route("GET", "/api/export/pdf/day/all", roles=STAFF)
def export_pdf_day_all(req):
    uw = _user_wing(req)
    pages = [_day_pdf_page(req.conn, d_idx, uw)[1] for d_idx in range(len(DAYS))]
    return FileResult(_build_pdf_document(pages), f"DayWise_Master_Timetable_{datetime.date.today():%Y-%m-%d}.pdf", PDF_MIME)


@route("GET", "/api/export/pdf/all", roles=STAFF)
def export_pdf_all(req):
    pages = []
    for s in rows(req.conn.execute("SELECT id FROM sections ORDER BY class_id, name")):
        _, p = _section_pdf_page(req.conn, s["id"])
        pages.append(p)
    for t in rows(req.conn.execute("SELECT id FROM teachers ORDER BY name")):
        _, p = _teacher_pdf_page(req.conn, t["id"])
        pages.append(p)
    if not pages:
        raise ApiError(400, "No sections or teachers to export.")
    return FileResult(_build_pdf_document(pages), f"Master_Timetable_{datetime.date.today():%Y-%m-%d}.pdf", PDF_MIME)


# --------------------------------------------------------------------------- teacher area (individual classes only)
@route("GET", "/api/my/dashboard", roles=("teacher",))
def my_dashboard(req):
    sync_timings(req.conn)
    tid = req.user["teacher_id"]
    if not tid:
        raise ApiError(400, "Your account is not linked to a teacher record.")
    t_rec = _teacher(req.conn, tid)
    off = erp.get_official_published_timetable(req.conn, user=req.user, teacher_id=tid)
    cells = [
        {
            "day": it["day"],
            "period": it["period"],
            "subject": it["subject_name"],
            "code": it["subject_code"],
            "color": it["subject_color"],
            "room": it["room"],
            "section_id": it["section_id"],
            "wing": it["wing"],
            "section_label": it["section_label"],
            "stream": it["stream"],
        }
        for it in off["items"]
    ]
    g = {"teacher": t_rec, "cells": cells}
    assignments = rows(req.conn.execute(
        """SELECT a.id, a.section_id, s.class_id, c.name AS class_name, s.name AS section_name,
                  c.wing, c.start_time, c.end_time, c.recess_time,
                  a.periods_per_week, sub.name AS subject, sub.code, sub.color,
                  sub.subject_type, sub.applicable_classes,
                  c.name || ' - ' || s.name AS section_label, s.stream, s.room,
                  (SELECT COUNT(*) FROM timetable tt WHERE tt.assignment_id=a.id) AS scheduled
           FROM assignments a
           JOIN subjects sub ON sub.id=a.subject_id
           JOIN sections s ON s.id=a.section_id
           JOIN classes c ON c.id=s.class_id
           WHERE a.teacher_id=?
           ORDER BY CASE WHEN c.wing='secondary' THEN 0 ELSE 1 END, c.name, s.name, sub.name""", (tid,)))

    # Group assignments into individual classes (section-level) strictly belonging to this teacher
    cls_map = {}
    for a in assignments:
        sid = a["section_id"]
        w = a.get("wing") or "secondary"
        if sid not in cls_map:
            cls_map[sid] = {
                "section_id": sid,
                "class_id": a["class_id"],
                "class_name": a["class_name"],
                "section_name": a["section_name"],
                "section_label": a["section_label"],
                "wing": w,
                "wing_label": WING_LABELS.get(w, "Secondary (VI–X)"),
                "stream": a["stream"],
                "room": a["room"],
                "start_time": a["start_time"],
                "end_time": a["end_time"],
                "recess_time": a["recess_time"],
                "subjects": [],
                "total_periods": 0,
                "scheduled_periods": 0,
            }
        cls_map[sid]["subjects"].append({
            "assignment_id": a["id"],
            "subject": a["subject"],
            "code": a["code"],
            "color": a["color"],
            "subject_type": a.get("subject_type") or "Core",
            "periods_per_week": a["periods_per_week"],
            "scheduled": a["scheduled"],
        })
        cls_map[sid]["total_periods"] += a["periods_per_week"]
        cls_map[sid]["scheduled_periods"] += a["scheduled"]

    cap = len(DAYS) * len(PERIODS)
    sec_cnt = sum(1 for c in g["cells"] if (c.get("wing") or "secondary") != "hs")
    hs_cnt = sum(1 for c in g["cells"] if (c.get("wing") or "secondary") == "hs")
    summary = {
        "total_classes": len(g["cells"]),
        "secondary_classes": sec_cnt,
        "hs_classes": hs_cnt,
        "sections_count": len(cls_map),
        "free_periods": max(0, cap - len(g["cells"])),
        "capacity": cap,
    }
    return {
        "teacher": g["teacher"],
        "cells": g["cells"],
        "assignments": assignments,
        "classes": list(cls_map.values()),
        "summary": summary,
        "official_timetable": off["published"],
        "official_version": off["version"],
        "official_message": off["message"],
    }


@route("GET", "/api/my/class/(\\d+)", roles=("teacher",))
def my_individual_class(req, sid):
    sync_timings(req.conn)
    tid = req.user["teacher_id"]
    if not tid:
        raise ApiError(400, "Your account is not linked to a teacher record.")
    sid = int(sid)
    sec = _section(req.conn, sid)
    assignments = rows(req.conn.execute(
        """SELECT a.id, a.periods_per_week, sub.name AS subject, sub.code, sub.color,
                  sub.subject_type, sub.applicable_classes,
                  (SELECT COUNT(*) FROM timetable tt WHERE tt.assignment_id=a.id) AS scheduled
           FROM assignments a
           JOIN subjects sub ON sub.id=a.subject_id
           WHERE a.teacher_id=? AND a.section_id=?
           ORDER BY sub.name""", (tid, sid)))
    if not assignments:
        raise ApiError(403, "Access denied: you can only view individual classes assigned to you.")
    # Strictly return ONLY this teacher's scheduled periods in the Principal-published official timetable
    off = erp.get_official_published_timetable(req.conn, user=req.user, section_id=sid, teacher_id=tid)
    cells = [
        {
            "day": it["day"],
            "period": it["period"],
            "subject": it["subject_name"],
            "code": it["subject_code"],
            "color": it["subject_color"],
            "room": it["room"],
            "section_id": it["section_id"],
            "wing": it["wing"],
            "section_label": it["section_label"],
            "stream": it["stream"],
        }
        for it in off["items"]
    ]
    w = sec.get("wing") or "secondary"
    sec["wing_label"] = WING_LABELS.get(w, "Secondary (VI–X)")
    return {
        "teacher": _teacher(req.conn, tid),
        "section": sec,
        "assignments": assignments,
        "cells": cells,
        "official_timetable": off["published"],
    }


# --------------------------------------------------------------------------- puzzle game
@route("POST", "/api/game/score")
def game_score(req):
    diff = req.body.get("difficulty")
    if diff not in dbm.GAME_RULES:
        raise ApiError(400, "Invalid difficulty.")
    try:
        moves, seconds = int(req.body.get("moves")), int(req.body.get("seconds"))
    except (TypeError, ValueError):
        raise ApiError(400, "Invalid score data.")
    min_moves = {"easy": 1, "medium": 10, "hard": 20}[diff]
    if not (min_moves <= moves <= 100000 and 1 <= seconds <= 86400):
        raise ApiError(400, "Score rejected.")
    score = dbm.compute_score(diff, moves, seconds)
    prev = req.conn.execute("SELECT MAX(score) FROM game_scores WHERE user_id=? AND difficulty=?",
                            (req.user["id"], diff)).fetchone()[0]
    req.conn.execute("INSERT INTO game_scores (user_id, difficulty, moves, seconds, score) VALUES (?,?,?,?,?)",
                     (req.user["id"], diff, moves, seconds, score))
    return {"score": score, "new_best": prev is None or score > prev}


@route("GET", "/api/game/stats")
def game_stats(req):
    personal = {r["difficulty"]: dict(r) for r in req.conn.execute(
        """SELECT difficulty, MAX(score) AS best, COUNT(*) AS games, MIN(moves) AS fewest_moves,
                  MIN(seconds) AS fastest FROM game_scores WHERE user_id=? GROUP BY difficulty""", (req.user["id"],))}
    boards = {}
    for d in dbm.GAME_RULES:
        boards[d] = rows(req.conn.execute(
            """SELECT u.full_name AS name, MAX(g.score) AS score, u.id = ? AS me
               FROM game_scores g JOIN users u ON u.id=g.user_id WHERE g.difficulty=?
               GROUP BY g.user_id ORDER BY score DESC LIMIT 10""", (req.user["id"], d)))
    return {"personal": personal, "leaderboard": boards, "rules": dbm.GAME_RULES}


# --------------------------------------------------------------------------- HS Division-II Constraint Engine API
def _check_hs_write(req):
    if req.user["role"] not in EDITORS:
        raise ApiError(403, "Only Principal or Academic In-Charge can modify Higher Secondary configurations.")
    _check_wing_access(req, "hs", "manage Higher Secondary (XI–XII)")


def _check_secondary_write(req):
    if req.user["role"] not in EDITORS:
        raise ApiError(403, "Only Principal or Academic In-Charge can modify Secondary (VI–X) timetables.")
    _check_wing_access(req, "secondary", "modify Secondary (VI–X) timetable")


@route("GET", "/api/hs/overview", roles=STAFF)
def hs_overview(req):
    hs_engine.ensure_hs_schema(req.conn)
    sess = one(req.conn, "SELECT * FROM hs_academic_sessions WHERE is_active=1 ORDER BY id LIMIT 1")
    streams = rows(req.conn.execute(
        """SELECT st.*, rp.profile_name, rp.core_count, rp.elective_count, rp.skilled_count,
                  (SELECT COUNT(*) FROM hs_section_meta sm WHERE sm.stream_id=st.id) AS section_count,
                  (SELECT COUNT(*) FROM hs_subject_assignments a WHERE a.stream_id=st.id AND a.active=1) AS assignment_count,
                  (SELECT MAX(generation_number) FROM hs_generations g WHERE g.stream_id=st.id) AS latest_version,
                  (SELECT status FROM hs_generations g WHERE g.stream_id=st.id ORDER BY g.generation_number DESC LIMIT 1) AS latest_status
           FROM hs_streams st
           LEFT JOIN hs_rule_profiles rp ON rp.id=st.rule_profile_id
           WHERE st.session_id=? AND st.active=1
           ORDER BY st.is_custom, st.id""",
        (sess["id"],),
    ))
    profiles = rows(req.conn.execute("SELECT * FROM hs_rule_profiles ORDER BY id"))
    rules_lib = rows(req.conn.execute("SELECT * FROM hs_rules_library ORDER BY id"))
    rooms = rows(req.conn.execute("SELECT * FROM hs_rooms WHERE active=1 ORDER BY room_type, room_name"))
    teachers = rows(req.conn.execute(
        """SELECT t.id, t.name, t.department,
                  COALESCE(tp.max_weekly_periods, 28) AS max_weekly_periods,
                  COALESCE(tp.max_daily_periods, 6) AS max_daily_periods,
                  COALESCE(tp.max_consecutive_periods, 3) AS max_consecutive_periods,
                  COALESCE(tp.practical_lab_qualified, 1) AS practical_lab_qualified,
                  COALESCE(tp.stream_ids_json, '[]') AS stream_ids_json,
                  COALESCE(tp.active, 1) AS hs_active,
                  (SELECT COUNT(DISTINCT tt.day || '-' || tt.period) FROM timetable tt WHERE tt.teacher_id=t.id) AS secondary_load
           FROM teachers t
           LEFT JOIN hs_teacher_profiles tp ON tp.teacher_id=t.id
           ORDER BY t.name"""
    ))
    for t in teachers:
        t["stream_ids"] = hs_engine._jloads(t.pop("stream_ids_json", "[]"), [])
        av = rows(req.conn.execute(
            "SELECT day_of_week, period_number, available, preferred FROM hs_teacher_availability WHERE teacher_id=?",
            (t["id"],),
        ))
        t["availability"] = {f"{r['day_of_week']}-{r['period_number']}": {"available": bool(r["available"]), "preferred": bool(r["preferred"])} for r in av}
    subjects = rows(req.conn.execute("SELECT * FROM subjects ORDER BY name"))
    audit_logs = rows(req.conn.execute("SELECT * FROM hs_audit_logs ORDER BY id DESC LIMIT 25"))
    return {
        "session": sess,
        "streams": streams,
        "profiles": profiles,
        "rules_library": rules_lib,
        "rooms": rooms,
        "teachers": teachers,
        "subjects": subjects,
        "audit_logs": audit_logs,
        "days": DAYS,
        "periods": PERIODS,
    }


@route("POST", "/api/hs/streams", roles=EDITORS)
def hs_create_stream(req):
    _check_hs_write(req)
    hs_engine.ensure_hs_schema(req.conn)
    sess = one(req.conn, "SELECT id FROM hs_academic_sessions WHERE is_active=1 ORDER BY id LIMIT 1")
    name = str(req.body.get("stream_name") or "").strip()
    if not name or len(name) > 80:
        raise ApiError(400, "Stream name is required (max 80 chars).")
    desc = str(req.body.get("description") or "").strip() or f"Custom stream: {name}"
    color = str(req.body.get("color") or "#4338ca").strip()
    prof_id = req.body.get("rule_profile_id")
    if not prof_id:
        p = one(req.conn, "SELECT id FROM hs_rule_profiles ORDER BY id LIMIT 1")
        prof_id = p["id"] if p else None
    cur = req.conn.execute(
        """INSERT INTO hs_streams (session_id, stream_name, icon, color, description, is_custom, rule_profile_id, active)
           VALUES (?,?,'layers',?,?,1,?,1)""",
        (sess["id"], name, color, desc, int(prof_id) if prof_id else None),
    )
    hs_engine.log_audit(req.conn, "hs_stream", cur.lastrowid, "CREATE_STREAM", req.user["username"], {"stream_name": name})
    return {"id": cur.lastrowid, "stream_name": name}


@route("PUT", "/api/hs/streams/(\\d+)", roles=EDITORS)
def hs_update_stream(req, sid):
    _check_hs_write(req)
    sid = int(sid)
    prof_id = req.body.get("rule_profile_id")
    desc = req.body.get("description")
    if prof_id:
        req.conn.execute("UPDATE hs_streams SET rule_profile_id=? WHERE id=?", (int(prof_id), sid))
    if desc is not None:
        req.conn.execute("UPDATE hs_streams SET description=? WHERE id=?", (str(desc).strip(), sid))
    hs_engine.log_audit(req.conn, "hs_stream", sid, "UPDATE_STREAM", req.user["username"], req.body)
    return {"ok": True}


@route("POST", "/api/hs/sections", roles=EDITORS)
def hs_create_section(req):
    _check_hs_write(req)
    hs_engine.ensure_hs_schema(req.conn)
    sess = one(req.conn, "SELECT id FROM hs_academic_sessions WHERE is_active=1 ORDER BY id LIMIT 1")
    stream_id = int(req.body.get("stream_id") or 0)
    if not stream_id:
        raise ApiError(400, "stream_id is required.")
    cls_name = str(req.body.get("class_name") or "").strip()
    sec_name = str(req.body.get("section_name") or "").strip()
    if not cls_name or not sec_name:
        raise ApiError(400, "Class level (e.g. Class XI) and Section name (e.g. A) are required.")
    cls = one(req.conn, "SELECT id FROM classes WHERE LOWER(name)=LOWER(?)", (cls_name,))
    if not cls:
        cur_c = req.conn.execute(
            "INSERT INTO classes (name, description, wing, start_time, end_time, recess_time) VALUES (?,?,?,?,?,?)",
            (cls_name, "Higher Secondary (ASSEB Division-II)", "hs", PERIODS[0]["start"], PERIODS[-1]["end"], f"{BREAK['start']} - {BREAK['end']}"),
        )
        cls_id = cur_c.lastrowid
    else:
        cls_id = cls["id"]
        req.conn.execute("UPDATE classes SET wing='hs' WHERE id=?", (cls_id,))

    st_row = one(req.conn, "SELECT stream_name FROM hs_streams WHERE id=?", (stream_id,))
    stream_label = st_row["stream_name"] if st_row else "HS"
    ct_id = req.body.get("class_teacher_id")
    ct_id = int(ct_id) if ct_id not in (None, "", 0) else None
    room_id = req.body.get("preferred_room_id")
    room_id = int(room_id) if room_id not in (None, "", 0) else None
    room_name = None
    if room_id:
        rm = one(req.conn, "SELECT room_name FROM hs_rooms WHERE id=?", (room_id,))
        room_name = rm["room_name"] if rm else None
    student_count = max(1, min(300, int(req.body.get("student_count") or 45)))

    existing_sec = one(req.conn, "SELECT id FROM sections WHERE class_id=? AND LOWER(name)=LOWER(?)", (cls_id, sec_name))
    if existing_sec:
        sec_id = existing_sec["id"]
        if ct_id:
            req.conn.execute("UPDATE sections SET class_teacher_id=?, stream=? WHERE id=?", (ct_id, stream_label, sec_id))
    else:
        cur_s = req.conn.execute(
            "INSERT INTO sections (class_id, name, stream, room, class_teacher_id) VALUES (?,?,?,?,?)",
            (cls_id, sec_name, stream_label, room_name, ct_id),
        )
        sec_id = cur_s.lastrowid

    req.conn.execute(
        """INSERT INTO hs_section_meta (section_id, session_id, stream_id, student_count, preferred_room_id)
           VALUES (?,?,?,?,?)
           ON CONFLICT(section_id) DO UPDATE SET
             session_id=excluded.session_id, stream_id=excluded.stream_id,
             student_count=excluded.student_count, preferred_room_id=excluded.preferred_room_id""",
        (sec_id, sess["id"], stream_id, student_count, room_id),
    )
    hs_engine.log_audit(req.conn, "hs_section", sec_id, "UPSERT_SECTION", req.user["username"], {"class": cls_name, "section": sec_name, "stream": stream_label})
    return {"id": sec_id}


@route("POST", "/api/hs/rooms", roles=EDITORS)
def hs_create_room(req):
    _check_hs_write(req)
    hs_engine.ensure_hs_schema(req.conn)
    rname = str(req.body.get("room_name") or "").strip()
    rtype = str(req.body.get("room_type") or "Classroom").strip()
    cap = max(5, min(500, int(req.body.get("capacity") or 50)))
    if not rname:
        raise ApiError(400, "Room/Laboratory name is required.")
    cur = req.conn.execute("INSERT INTO hs_rooms (room_name, room_type, capacity, active) VALUES (?,?,?,1)", (rname, rtype, cap))
    return {"id": cur.lastrowid}


@route("DELETE", "/api/hs/rooms/(\\d+)", roles=EDITORS)
def hs_delete_room(req, rid):
    _check_hs_write(req)
    req.conn.execute("DELETE FROM hs_rooms WHERE id=?", (int(rid),))
    return {"ok": True}


@route("POST", "/api/hs/rules-library", roles=EDITORS)
def hs_add_rule_doc(req):
    _check_hs_write(req)
    title = str(req.body.get("title") or "").strip()
    auth = str(req.body.get("authority") or "Institution Curriculum Committee").strip()
    rstat = str(req.body.get("rule_status") or "Institutional Configuration").strip()
    eff = str(req.body.get("effective_date") or "").strip()
    src = str(req.body.get("source_document") or "").strip()
    summary = str(req.body.get("summary") or "").strip()
    if not title or not summary:
        raise ApiError(400, "Rule title and summary are required.")
    cur = req.conn.execute(
        "INSERT INTO hs_rules_library (title, authority, rule_status, effective_date, source_document, summary) VALUES (?,?,?,?,?,?)",
        (title, auth, rstat, eff, src, summary),
    )
    return {"id": cur.lastrowid}


@route("PUT", "/api/hs/teacher-config/(\\d+)", roles=EDITORS)
def hs_save_teacher_config(req, tid):
    _check_hs_write(req)
    hs_engine.ensure_hs_schema(req.conn)
    tid = int(tid)
    _teacher(req.conn, tid)
    max_wk = max(1, min(48, int(req.body.get("max_weekly_periods") or 28)))
    max_day = max(1, min(8, int(req.body.get("max_daily_periods") or 6)))
    max_consec = max(1, min(8, int(req.body.get("max_consecutive_periods") or 3)))
    lab_q = 1 if req.body.get("practical_lab_qualified", True) else 0
    active = 1 if req.body.get("active", True) else 0
    s_ids = req.body.get("stream_ids") or []
    req.conn.execute(
        """INSERT INTO hs_teacher_profiles
           (teacher_id, max_weekly_periods, max_daily_periods, max_consecutive_periods, practical_lab_qualified, stream_ids_json, active)
           VALUES (?,?,?,?,?,?,?)
           ON CONFLICT(teacher_id) DO UPDATE SET
             max_weekly_periods=excluded.max_weekly_periods,
             max_daily_periods=excluded.max_daily_periods,
             max_consecutive_periods=excluded.max_consecutive_periods,
             practical_lab_qualified=excluded.practical_lab_qualified,
             stream_ids_json=excluded.stream_ids_json,
             active=excluded.active""",
        (tid, max_wk, max_day, max_consec, lab_q, json.dumps([int(x) for x in s_ids]), active),
    )
    avail = req.body.get("availability")
    if isinstance(avail, dict):
        for k, val in avail.items():
            parts = str(k).split("-")
            if len(parts) != 2:
                continue
            d, p = int(parts[0]), int(parts[1])
            is_av = 1 if val.get("available", True) else 0
            is_pref = 1 if val.get("preferred", False) else 0
            req.conn.execute(
                """INSERT INTO hs_teacher_availability (teacher_id, day_of_week, period_number, available, preferred)
                   VALUES (?,?,?,?,?)
                   ON CONFLICT(teacher_id, day_of_week, period_number) DO UPDATE SET
                     available=excluded.available, preferred=excluded.preferred""",
                (tid, d, p, is_av, is_pref),
            )
    hs_engine.log_audit(req.conn, "hs_teacher", tid, "UPDATE_TEACHER_CONFIG", req.user["username"], {"max_wk": max_wk, "max_day": max_day})
    return {"ok": True}


@route("POST", "/api/hs/elective-groups", roles=EDITORS)
def hs_create_elective_group(req):
    _check_hs_write(req)
    stream_id = int(req.body.get("stream_id") or 0)
    section_id = int(req.body.get("section_id") or 0)
    gname = str(req.body.get("group_name") or "").strip()
    blk = str(req.body.get("compatible_block_id") or "BLOCK-1").strip()
    cnt = max(1, min(300, int(req.body.get("student_count") or 30)))
    if not stream_id or not section_id or not gname:
        raise ApiError(400, "stream_id, section_id, and group_name are required.")
    cur = req.conn.execute(
        "INSERT INTO hs_elective_groups (stream_id, section_id, group_name, compatible_block_id, student_count) VALUES (?,?,?,?,?)",
        (stream_id, section_id, gname, blk, cnt),
    )
    return {"id": cur.lastrowid}


@route("GET", "/api/hs/stream/(\\d+)/workspace", roles=STAFF)
def hs_stream_workspace(req, sid):
    hs_engine.ensure_hs_schema(req.conn)
    sid = int(sid)
    ctx = hs_engine._load_stream_context(req.conn, sid)
    elec_groups = rows(req.conn.execute(
        """SELECT eg.*, c.name || ' - ' || s.name AS section_label
           FROM hs_elective_groups eg
           JOIN sections s ON s.id=eg.section_id JOIN classes c ON c.id=s.class_id
           WHERE eg.stream_id=? ORDER BY s.id, eg.compatible_block_id, eg.group_name""",
        (sid,),
    ))
    gens = rows(req.conn.execute(
        """SELECT id, generation_number, status, solver_status, objective_score, solve_ms, locked,
                  created_by, approved_by, generated_at, validation_report_json
           FROM hs_generations WHERE stream_id=? ORDER BY generation_number DESC""",
        (sid,),
    ))
    for g in gens:
        g["audit"] = hs_engine._jloads(g.pop("validation_report_json", "{}"), {})
    diag = hs_engine.diagnose_configuration(req.conn, sid)
    return {
        "stream": ctx["stream"],
        "session": ctx["session"],
        "sections": ctx["sections"],
        "assignments": ctx["assignments"],
        "elective_groups": elec_groups,
        "generations": gens,
        "diagnostics": diag,
    }


@route("POST", "/api/hs/assignments", roles=EDITORS)
def hs_create_assignment(req):
    _check_hs_write(req)
    hs_engine.ensure_hs_schema(req.conn)
    b = req.body
    sess = one(req.conn, "SELECT id FROM hs_academic_sessions WHERE is_active=1 ORDER BY id LIMIT 1")
    stream_id = int(b.get("stream_id") or 0)
    section_id = int(b.get("section_id") or 0)
    teacher_id = int(b.get("teacher_id") or 0)
    weekly_periods = max(1, min(24, int(b.get("weekly_periods") or 5)))
    # Explicit category required — NEVER inferred from subject name!
    category = str(b.get("subject_category") or "").strip().upper()
    if category not in ("CORE", "ELECTIVE", "SKILLED"):
        raise ApiError(400, "Explicit Subject Category is required: choose CORE, ELECTIVE, or SKILLED.")
    if not stream_id or not section_id or not teacher_id:
        raise ApiError(400, "Stream, Section, and Teacher are required.")

    # Resolve or create Subject record by subject_id or subject_name
    sub_id = b.get("subject_id")
    if sub_id:
        sub_id = int(sub_id)
    else:
        sub_name = str(b.get("subject_name") or "").strip()
        if not sub_name:
            raise ApiError(400, "Subject name or subject_id is required.")
        st_label = "Core" if category == "CORE" else ("Elective" if category == "ELECTIVE" else "Optional")
        existing_sub = one(req.conn, "SELECT id FROM subjects WHERE LOWER(name)=LOWER(?) AND LOWER(subject_type)=LOWER(?)", (sub_name, st_label))
        if existing_sub:
            sub_id = existing_sub["id"]
        else:
            code = re.sub(r"[^A-Z0-9]", "", sub_name.upper())[:6] or "SUB"
            while one(req.conn, "SELECT id FROM subjects WHERE UPPER(code)=UPPER(?) AND LOWER(subject_type)=LOWER(?)", (code, st_label)):
                code = code[:4] + str(secrets.randbelow(90) + 10)
            cur_sub = req.conn.execute(
                "INSERT INTO subjects (name, code, color, subject_type, applicable_classes) VALUES (?,?,?,?,?)",
                (sub_name, code, "#1d4ed8" if category == "CORE" else ("#d97706" if category == "ELECTIVE" else "#0d9488"), st_label, "Higher Secondary (Class XI – XII)"),
            )
            sub_id = cur_sub.lastrowid

    prac_req = 1 if b.get("practical_required") else 0
    lab_req = 1 if b.get("lab_required") else 0
    dbl_req = 1 if b.get("double_period_required") else 0
    prac_periods = max(0, min(weekly_periods, int(b.get("practical_periods") or (2 if prac_req else 0))))
    prac_size = 2 if dbl_req else 1
    pref_room = int(b["preferred_room_id"]) if b.get("preferred_room_id") not in (None, "", 0) else None
    elec_grp = int(b["elective_group_id"]) if b.get("elective_group_id") not in (None, "", 0) else None
    is_ct = 1 if b.get("class_teacher_assignment") in (True, 1, "1", "yes", "true") else 0
    shared = 1 if b.get("shared_class") else 0
    pref_days = json.dumps([int(x) for x in (b.get("preferred_days") or [])])
    pref_periods = json.dumps([int(x) for x in (b.get("preferred_periods") or [])])
    avoid_periods = json.dumps([int(x) for x in (b.get("avoid_periods") or [])])
    notes = str(b.get("notes") or "").strip()

    if is_ct:
        req.conn.execute("UPDATE sections SET class_teacher_id=? WHERE id=?", (teacher_id, section_id))

    cur = req.conn.execute(
        """INSERT INTO hs_subject_assignments
           (session_id, stream_id, section_id, subject_id, subject_category, teacher_id, weekly_periods,
            class_teacher_assignment, practical_required, lab_required, double_period_required,
            practical_periods, practical_session_size, preferred_room_id, elective_group_id,
            preferred_days_json, preferred_periods_json, avoid_periods_json, shared_class, notes)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            sess["id"], stream_id, section_id, sub_id, category, teacher_id, weekly_periods,
            is_ct, prac_req, lab_req, dbl_req, prac_periods, prac_size, pref_room, elec_grp,
            pref_days, pref_periods, avoid_periods, shared, notes,
        ),
    )
    hs_engine.log_audit(req.conn, "hs_assignment", cur.lastrowid, "CREATE_ASSIGNMENT", req.user["username"], {"stream_id": stream_id, "category": category, "weekly_periods": weekly_periods})
    return {"id": cur.lastrowid}


@route("DELETE", "/api/hs/assignments/(\\d+)", roles=EDITORS)
def hs_delete_assignment(req, aid):
    _check_hs_write(req)
    req.conn.execute("DELETE FROM hs_subject_assignments WHERE id=?", (int(aid),))
    return {"ok": True}


@route("POST", "/api/hs/stream/(\\d+)/validate", roles=STAFF)
def hs_validate_stream(req, sid):
    hs_engine.ensure_hs_schema(req.conn)
    return hs_engine.diagnose_configuration(req.conn, int(sid))


@route("POST", "/api/hs/stream/(\\d+)/generate", roles=EDITORS)
def hs_generate_stream(req, sid):
    _check_hs_write(req)
    hs_engine.ensure_hs_schema(req.conn)
    return hs_engine.solve_stream_timetable(req.conn, int(sid), actor=req.user["username"])


@route("GET", "/api/hs/generations/(\\d+)", roles=STAFF)
def hs_get_generation(req, gid):
    gid = int(gid)
    gen = one(
        req.conn,
        """SELECT g.*, st.stream_name, s.session_name
           FROM hs_generations g
           JOIN hs_streams st ON st.id=g.stream_id
           JOIN hs_academic_sessions s ON s.id=g.session_id
           WHERE g.id=?""",
        (gid,),
    )
    if not gen:
        raise ApiError(404, "Generation version not found.")
    gen["snapshot"] = hs_engine._jloads(gen.pop("configuration_snapshot_json", "{}"), {})
    gen["audit"] = hs_engine._jloads(gen.pop("validation_report_json", "{}"), {})
    entries = rows(req.conn.execute(
        """SELECT ge.*, hsa.subject_category, hsa.double_period_required, hsa.elective_group_id,
                  sub.name AS subject_name, sub.code AS subject_code, sub.color AS subject_color,
                  t.name AS teacher_name, c.name || ' - ' || s.name AS section_label,
                  rm.room_name, rm.room_type, eg.group_name AS elective_group_name
           FROM hs_generation_entries ge
           JOIN hs_subject_assignments hsa ON hsa.id=ge.hs_assignment_id
           JOIN subjects sub ON sub.id=hsa.subject_id
           JOIN teachers t ON t.id=ge.teacher_id
           JOIN sections s ON s.id=ge.section_id
           JOIN classes c ON c.id=s.class_id
           LEFT JOIN hs_rooms rm ON rm.id=ge.room_id
           LEFT JOIN hs_elective_groups eg ON eg.id=hsa.elective_group_id
           WHERE ge.generation_id=?
           ORDER BY ge.section_id, ge.day_of_week, ge.period_number""",
        (gid,),
    ))
    return {"generation": gen, "entries": entries, "history": hs_engine.hs_hybrid_history_status(req.conn, gid)}


@route("POST", "/api/hs/hybrid/generations/(\\d+)/switch-mode", roles=EDITORS)
def hs_hybrid_switch_mode_route(req, gid):
    _check_hs_write(req)
    hs_engine.ensure_hs_schema(req.conn)
    return hs_engine.hs_hybrid_switch_mode(req.conn, int(gid), req.body.get("to_mode"), req.user["username"])


@route("POST", "/api/hs/hybrid/generations/(\\d+)/edit", roles=EDITORS)
def hs_hybrid_edit_route(req, gid):
    _check_hs_write(req)
    hs_engine.ensure_hs_schema(req.conn)
    b = req.body
    return hs_engine.hs_hybrid_manual_edit(
        req.conn, int(gid), b.get("hs_assignment_id"), b.get("section_id"),
        b.get("day_of_week"), b.get("period_number"), b.get("room_id"),
        req.user["username"], b.get("is_locked"), bool(b.get("delete_entry")),
    )


@route("POST", "/api/hs/hybrid/entries/(\\d+)/lock", roles=EDITORS)
def hs_hybrid_lock_route(req, eid):
    _check_hs_write(req)
    hs_engine.ensure_hs_schema(req.conn)
    return hs_engine.hs_hybrid_toggle_lock(req.conn, int(eid), bool(req.body.get("locked")), req.user["username"])


@route("POST", "/api/hs/hybrid/generations/(\\d+)/undo", roles=EDITORS)
def hs_hybrid_undo_route(req, gid):
    _check_hs_write(req)
    hs_engine.ensure_hs_schema(req.conn)
    return hs_engine.hs_hybrid_undo(req.conn, int(gid), req.user["username"])


@route("POST", "/api/hs/hybrid/generations/(\\d+)/redo", roles=EDITORS)
def hs_hybrid_redo_route(req, gid):
    _check_hs_write(req)
    hs_engine.ensure_hs_schema(req.conn)
    return hs_engine.hs_hybrid_redo(req.conn, int(gid), req.user["username"])


@route("POST", "/api/hs/hybrid/generations/(\\d+)/propose", roles=EDITORS)
def hs_hybrid_propose_route(req, gid):
    _check_hs_write(req)
    hs_engine.ensure_hs_schema(req.conn)
    b = req.body
    return hs_engine.hs_hybrid_propose_automation(
        req.conn, int(gid), b.get("operation") or "fill_empty", b.get("options") or {}, req.user["username"],
    )


@route("POST", "/api/hs/hybrid/proposals/(\\d+)/apply", roles=EDITORS)
def hs_hybrid_apply_route(req, pid):
    _check_hs_write(req)
    hs_engine.ensure_hs_schema(req.conn)
    b = req.body
    return hs_engine.hs_hybrid_apply_proposal(
        req.conn, int(pid), b.get("apply_mode") or "all", b.get("selected_keys") or [], req.user["username"],
    )


@route("POST", "/api/hs/generations/(\\d+)/transition", roles=EDITORS)
def hs_transition_generation(req, gid):
    _check_hs_write(req)
    gid = int(gid)
    gen = one(req.conn, "SELECT * FROM hs_generations WHERE id=?", (gid,))
    if not gen:
        raise ApiError(404, "Generation not found.")
    action = str(req.body.get("action") or "").upper()
    if gen["locked"] and action != "UNLOCK":
        raise ApiError(409, "This timetable version is LOCKED. Unlock it or generate a new version instead.")
    if action == "APPROVE":
        if req.user["role"] != "principal":
            raise ApiError(403, "Exclusive Principal authority required to approve timetables.")
        req.conn.execute("UPDATE hs_generations SET status='APPROVED', approved_by=? WHERE id=?", (req.user["username"], gid))
    elif action == "PUBLISH":
        if req.user["role"] != "principal":
            raise ApiError(403, "Exclusive Principal authority required to publish timetables.")
        req.conn.execute("UPDATE hs_generations SET status='PUBLISHED', approved_by=COALESCE(approved_by, ?) WHERE id=?", (req.user["username"], gid))
    elif action == "LOCK":
        req.conn.execute("UPDATE hs_generations SET locked=1 WHERE id=?", (gid,))
    elif action == "UNLOCK":
        if req.user["role"] != "principal":
            raise ApiError(403, "Only the Principal can unlock a locked timetable version.")
        req.conn.execute("UPDATE hs_generations SET locked=0 WHERE id=?", (gid,))
    else:
        raise ApiError(400, "Invalid lifecycle action (use APPROVE, PUBLISH, LOCK, or UNLOCK).")
    hs_engine.log_audit(req.conn, "hs_generation", gid, f"LIFECYCLE_{action}", req.user["username"], {})
    return {"ok": True}


@route("GET", "/api/hs/generations/(\\d+)/compare/(\\d+)", roles=STAFF)
def hs_compare_generations(req, g1_id, g2_id):
    g1_id, g2_id = int(g1_id), int(g2_id)
    def _map(gid):
        m = {}
        for r in req.conn.execute(
            """SELECT ge.section_id, ge.day_of_week, ge.period_number, ge.hs_assignment_id,
                      sub.name AS subject_name, t.name AS teacher_name, c.name || ' - ' || s.name AS section_label
               FROM hs_generation_entries ge
               JOIN hs_subject_assignments hsa ON hsa.id=ge.hs_assignment_id
               JOIN subjects sub ON sub.id=hsa.subject_id
               JOIN teachers t ON t.id=ge.teacher_id
               JOIN sections s ON s.id=ge.section_id
               JOIN classes c ON c.id=s.class_id
               WHERE ge.generation_id=?""",
            (gid,),
        ).fetchall():
            m[(r["section_id"], r["day_of_week"], r["period_number"], r["hs_assignment_id"])] = dict(r)
        return m
    m1, m2 = _map(g1_id), _map(g2_id)
    added = [v for k, v in m2.items() if k not in m1]
    removed = [v for k, v in m1.items() if k not in m2]
    unchanged = len(set(m1.keys()) & set(m2.keys()))
    return {"unchanged_slots": unchanged, "changed_or_added": len(added), "removed": len(removed), "added_sample": added[:15], "removed_sample": removed[:15]}


@route("GET", "/api/hs/generations/(\\d+)/export-xlsx", roles=STAFF)
def hs_export_generation_xlsx(req, gid):
    data = hs_get_generation(req, gid)
    gen, entries = data["generation"], data["entries"]
    sch = get_school_name(req.conn)
    wb = Workbook()
    # Sheet 1+: Section-wise sheets
    by_sec = {}
    by_tch = {}
    for e in entries:
        by_sec.setdefault(e["section_label"], []).append(e)
        by_tch.setdefault(e["teacher_name"], []).append(e)
    for sec_lbl, items in sorted(by_sec.items()):
        grouped = {}
        for e in items:
            grouped.setdefault((e["day_of_week"], e["period_number"]), []).append(e)
        cmap = {}
        for k, grp in grouped.items():
            txt = "\n".join(
                f"{x['subject_name']} [{x['subject_category']}]"
                + (" (PRAC)" if x["is_practical"] else "")
                + f"\n{x['teacher_name']}" + (f" · {x['room_name']}" if x["room_name"] else "")
                for x in grp
            )
            cmap[k] = (txt, grp[0]["subject_color"] or "#1d4ed8")
        _grid_sheet(wb, sec_lbl, f"{sch} — {gen['stream_name']} ({sec_lbl}) · v{gen['generation_number']}",
                    f"Session: {gen['session_name']} | Status: {gen['status']} | Score: {gen['objective_score']}", cmap, sch)
    # Teacher workload & audit summary sheet
    ws = wb.add_sheet("Validation & Metadata")
    st_h = wb.style(bold=True, color="FFFFFF", fill="1E3A8A", border=True, h="center")
    ws.set(1, 1, "Stream", st_h); ws.set(1, 2, "Version", st_h); ws.set(1, 3, "Status", st_h); ws.set(1, 4, "Solver", st_h); ws.set(1, 5, "Valid", st_h)
    ws.set(2, 1, gen["stream_name"]); ws.set(2, 2, f"v{gen['generation_number']}"); ws.set(2, 3, gen["status"]); ws.set(2, 4, gen["solver_status"]); ws.set(2, 5, "YES" if gen["audit"].get("valid") else "NO")
    for col in range(1, 6):
        ws.widths[col] = 20
    return FileResult(wb.to_bytes(), _fname(f"HS_{gen['stream_name']}_v{gen['generation_number']}"), XLSX)


# --------------------------------------------------------------------------- DocuSign Timetable Approval Workflow
def _docusign_env_config():
    """Read DocuSign config from environment without exposing secret values."""
    account_id = os.environ.get("DOCUSIGN_ACCOUNT_ID", "").strip()
    base_uri = os.environ.get("DOCUSIGN_BASE_URI", "").strip().rstrip("/")
    token = os.environ.get("DOCUSIGN_ACCESS_TOKEN", "").strip()
    env_name = os.environ.get("DOCUSIGN_ENV", "demo").strip().lower() or "demo"
    configured = bool(account_id and base_uri and token)
    return {
        "configured": configured,
        "environment": env_name if configured else "simulated",
        "account_id_present": bool(account_id),
        "base_uri": base_uri if configured else "",
        "mode_label": f"LIVE ({env_name.upper()})" if configured else "SIMULATED · LOCAL DEMO MODE",
    }


def _resolve_ds_target_label(conn, target_type: str, target_id: int) -> str:
    if target_type == "secondary_section":
        row = one(conn, "SELECT c.name AS cname, s.name AS sname FROM sections s JOIN classes c ON c.id=s.class_id WHERE s.id=?", (target_id,))
        if not row:
            raise ApiError(404, "Target section not found.")
        return f"{row['cname']} - {row['sname']}"
    if target_type == "hs_generation":
        row = one(conn, "SELECT g.generation_number, st.stream_name FROM hs_generations g JOIN hs_streams st ON st.id=g.stream_id WHERE g.id=?", (target_id,))
        if not row:
            raise ApiError(404, "Target HS generation not found.")
        return f"HS {row['stream_name']} · v{row['generation_number']}"
    if target_type == "school_master":
        return f"{get_school_name(conn)} — Master Timetable"
    raise ApiError(400, "Invalid target_type. Must be secondary_section, hs_generation, or school_master.")


@route("GET", "/api/docusign/config", roles=("super_admin", "principal", "office", "auditor"), perm=("office", "view"))
def docusign_config(req):
    return _docusign_env_config()


@route("GET", "/api/docusign/envelopes", roles=("super_admin", "principal", "office", "auditor"), perm=("office", "view"))
def docusign_list_envelopes(req):
    hs_engine.ensure_hs_schema(req.conn)
    cfg = _docusign_env_config()
    envelopes = rows(req.conn.execute(
        "SELECT * FROM docusign_envelopes ORDER BY id DESC"
    ))
    for e in envelopes:
        try:
            e["history"] = json.loads(e.get("status_history") or "[]")
        except Exception:
            e["history"] = []
    sections = rows(req.conn.execute(
        "SELECT s.id, c.name || ' - ' || s.name AS label FROM sections s JOIN classes c ON c.id=s.class_id ORDER BY c.id, s.name"
    ))
    hs_gens = rows(req.conn.execute(
        "SELECT g.id, 'HS ' || st.stream_name || ' · v' || g.generation_number || ' (' || g.status || ')' AS label "
        "FROM hs_generations g JOIN hs_streams st ON st.id=g.stream_id ORDER BY g.id DESC"
    ))
    return {"config": cfg, "envelopes": envelopes, "targets": {"sections": sections, "hs_generations": hs_gens}}


@route("GET", "/api/docusign/envelopes/reconcile", roles=("super_admin", "principal", "office", "auditor"), perm=("office", "view"))
def docusign_reconcile(req):
    tx_id = str(req.query.get("transaction_id") or "").strip()
    if not tx_id:
        raise ApiError(400, "transaction_id is required.")
    env = one(req.conn, "SELECT * FROM docusign_envelopes WHERE transaction_id=?", (tx_id,))
    if not env:
        return {"found": False, "transaction_id": tx_id}
    env["history"] = json.loads(env.get("status_history") or "[]")
    return {"found": True, "envelope": env}


@route("POST", "/api/docusign/envelopes", roles=("super_admin", "principal", "office"), perm=("office", "edit"))
def docusign_create_envelope(req):
    b = req.body
    target_type = str(b.get("target_type") or "school_master").strip()
    target_id = int(b.get("target_id") or 0)
    recipient_name = str(b.get("recipient_name") or "").strip()
    recipient_email = str(b.get("recipient_email") or "").strip().lower()
    recipient_role = str(b.get("recipient_role") or "Principal / Approver").strip()
    email_subject = str(b.get("email_subject") or "").strip()
    tx_id = str(b.get("transaction_id") or "").strip() or f"tx-{secrets.token_hex(8)}"

    if not recipient_name or not recipient_email or "@" not in recipient_email:
        raise ApiError(400, "Valid recipient name and email address are required.")

    target_label = _resolve_ds_target_label(req.conn, target_type, target_id)
    if not email_subject:
        email_subject = f"Timetable Approval Request: {target_label}"

    # Idempotency & duplicate prevention: return existing active envelope for same transactionId or active target+recipient
    existing = one(
        req.conn,
        """SELECT * FROM docusign_envelopes
           WHERE transaction_id = ?
              OR (target_type = ? AND target_id = ? AND recipient_email = ? AND status NOT IN ('voided', 'declined'))
           ORDER BY id DESC LIMIT 1""",
        (tx_id, target_type, target_id, recipient_email),
    )
    if existing:
        existing["history"] = json.loads(existing.get("status_history") or "[]")
        return {"deduplicated": True, "envelope": existing}

    cfg = _docusign_env_config()
    now_iso = time.strftime("%Y-%m-%d %H:%M:%S")
    actor = req.user.get("username", "staff")

    if cfg["configured"]:
        import urllib.request
        account_id = os.environ["DOCUSIGN_ACCOUNT_ID"].strip()
        token = os.environ["DOCUSIGN_ACCESS_TOKEN"].strip()
        url = f"{cfg['base_uri']}/restapi/v2.1/accounts/{account_id}/envelopes"
        summary_txt = f"{get_school_name(req.conn)}\nTimetable Approval Document\nTarget: {target_label}\nRequested by: {actor}\nTransaction ID: {tx_id}\n".encode("utf-8")
        payload = json.dumps({
            "emailSubject": email_subject,
            "status": "sent",
            "transactionId": tx_id,
            "documents": [{
                "documentBase64": base64.b64encode(summary_txt).decode("ascii"),
                "name": f"{target_label}.txt",
                "fileExtension": "txt",
                "documentId": "1",
            }],
            "recipients": {
                "signers": [{
                    "email": recipient_email,
                    "name": recipient_name,
                    "recipientId": "1",
                    "routingOrder": "1",
                    "tabs": {
                        "signHereTabs": [{"documentId": "1", "pageNumber": "1", "xPosition": "100", "yPosition": "200"}],
                        "dateSignedTabs": [{"documentId": "1", "pageNumber": "1", "xPosition": "100", "yPosition": "260"}],
                    },
                }]
            },
        }).encode("utf-8")
        http_req = urllib.request.Request(
            url, data=payload,
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(http_req, timeout=15) as resp:
                ds_res = json.loads(resp.read().decode("utf-8"))
        except Exception as exc:
            raise ApiError(502, f"DocuSign API error: {exc}")
        envelope_id = ds_res.get("envelopeId") or f"ds-live-{secrets.token_hex(6)}"
        status = ds_res.get("status") or "sent"
        is_sim = 0
        env_label = cfg["environment"]
    else:
        envelope_id = f"ds-sim-{secrets.token_hex(8)}"
        status = "created"
        is_sim = 1
        env_label = "simulated"

    history = [{"status": status, "timestamp": now_iso, "actor": actor, "note": "Envelope created" + (" (Simulated Demo Mode)" if is_sim else "")}]
    req.conn.execute(
        """INSERT INTO docusign_envelopes
           (envelope_id, transaction_id, target_type, target_id, target_label,
            recipient_name, recipient_email, recipient_role, email_subject,
            status, is_simulated, environment, status_history, created_by, created_at, updated_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (envelope_id, tx_id, target_type, target_id, target_label,
         recipient_name, recipient_email, recipient_role, email_subject,
         status, is_sim, env_label, json.dumps(history), actor, now_iso, now_iso),
    )
    created = one(req.conn, "SELECT * FROM docusign_envelopes WHERE envelope_id=?", (envelope_id,))
    created["history"] = history
    return {"deduplicated": False, "envelope": created}


@route("POST", "/api/docusign/envelopes/(\\d+)/advance", roles=("super_admin", "principal", "office"), perm=("office", "edit"))
def docusign_advance_envelope(req, row_id):
    env = one(req.conn, "SELECT * FROM docusign_envelopes WHERE id=?", (int(row_id),))
    if not env:
        raise ApiError(404, "DocuSign envelope not found.")

    action = str(req.body.get("action") or "next").strip().lower()
    note = str(req.body.get("note") or "").strip()
    now_iso = time.strftime("%Y-%m-%d %H:%M:%S")
    actor = req.user.get("username", "staff")
    history = json.loads(env.get("status_history") or "[]")

    if not env["is_simulated"]:
        cfg = _docusign_env_config()
        if not cfg["configured"]:
            raise ApiError(400, "Live DocuSign credentials are not configured in this environment.")
        import urllib.request
        account_id = os.environ["DOCUSIGN_ACCOUNT_ID"].strip()
        token = os.environ["DOCUSIGN_ACCESS_TOKEN"].strip()
        url = f"{cfg['base_uri']}/restapi/v2.1/accounts/{account_id}/envelopes/{env['envelope_id']}"
        http_req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"}, method="GET")
        try:
            with urllib.request.urlopen(http_req, timeout=15) as resp:
                ds_res = json.loads(resp.read().decode("utf-8"))
        except Exception as exc:
            raise ApiError(502, f"DocuSign status refresh failed: {exc}")
        new_status = ds_res.get("status") or env["status"]
        history.append({"status": new_status, "timestamp": now_iso, "actor": actor, "note": note or "Synced from DocuSign"})
    else:
        cur = env["status"]
        if cur in ("completed", "declined", "voided"):
            raise ApiError(400, f"Envelope is already in terminal status '{cur}'.")
        progression = {"created": "sent", "sent": "delivered", "delivered": "completed"}
        if action in ("void", "voided"):
            new_status = "voided"
        elif action in ("decline", "declined"):
            new_status = "declined"
        else:
            new_status = progression.get(cur, "completed")
        history.append({"status": new_status, "timestamp": now_iso, "actor": actor, "note": note or f"Simulated status -> {new_status}"})

    req.conn.execute(
        "UPDATE docusign_envelopes SET status=?, status_history=?, updated_at=? WHERE id=?",
        (new_status, json.dumps(history), now_iso, env["id"]),
    )
    updated = one(req.conn, "SELECT * FROM docusign_envelopes WHERE id=?", (env["id"],))
    updated["history"] = history
    return {"envelope": updated}


# --------------------------------------------------------------------------- Timetable System v2.0 (Dual-Mode + P1 Rule Engine)
@route("GET", "/api/v2/overview", roles=STAFF)
def v2_overview(req):
    v2_engine.ensure_v2_schema(req.conn)
    versions = rows(req.conn.execute("SELECT * FROM v2_versions ORDER BY id DESC"))
    rules = rows(req.conn.execute("SELECT * FROM v2_rules ORDER BY source, rule_class, id"))
    sections = v2_engine._secondary_sections(req.conn)
    teachers = rows(req.conn.execute("SELECT id, name, department FROM teachers ORDER BY name"))
    unavail = rows(req.conn.execute(
        "SELECT u.*, t.name AS teacher_name FROM v2_teacher_unavailability u JOIN teachers t ON t.id=u.teacher_id ORDER BY u.id DESC"
    ))
    absences = rows(req.conn.execute(
        "SELECT a.*, t.name AS teacher_name FROM v2_absence_calendar a JOIN teachers t ON t.id=a.teacher_id ORDER BY a.id DESC"
    ))
    subs = rows(req.conn.execute(
        """SELECT s.*, cl.name || ' - ' || sec.name AS section_label,
                  ot.name AS original_name, st.name AS substitute_name
           FROM v2_substitutions s
           JOIN sections sec ON sec.id=s.section_id
           JOIN classes cl ON cl.id=sec.class_id
           JOIN teachers ot ON ot.id=s.original_teacher_id
           JOIN teachers st ON st.id=s.substitute_teacher_id
           ORDER BY s.id DESC"""
    ))
    return {
        "versions": versions, "rules": rules, "sections": sections,
        "teachers": teachers, "unavailability": unavail, "absences": absences, "substitutions": subs,
    }


@route("GET", "/api/v2/versions/(\\d+)/workspace", roles=STAFF)
def v2_workspace(req, vid):
    v2_engine.ensure_v2_schema(req.conn)
    vid = int(vid)
    ver = one(req.conn, "SELECT * FROM v2_versions WHERE id=?", (vid,))
    if not ver:
        raise ApiError(404, "Timetable version not found.")
    cells = rows(req.conn.execute("""
        SELECT c.*, sub.name AS subject_name, sub.code AS subject_code, sub.color AS subject_color,
               t.name AS teacher_name
        FROM v2_cells c
        LEFT JOIN subjects sub ON sub.id = c.subject_id
        LEFT JOIN teachers t ON t.id = c.teacher_id
        WHERE c.version_id=?
    """, (vid,)))
    switch_logs = rows(req.conn.execute("SELECT * FROM v2_mode_switch_logs WHERE version_id=? ORDER BY id DESC", (vid,)))
    audit_logs = rows(req.conn.execute("SELECT * FROM v2_audit_logs WHERE version_id=? ORDER BY id DESC LIMIT 30", (vid,)))
    return {
        "version": ver,
        "cells": cells,
        "preflight": v2_engine.preflight_v2(req.conn, vid),
        "validation": v2_engine.validate_v2_grid(req.conn, vid),
        "switch_logs": switch_logs,
        "audit_logs": audit_logs,
        "teacher_view": v2_engine.derived_teacher_view_v2(req.conn, vid),
        "history": v2_engine.hybrid_history_status(req.conn, vid),
    }


@route("POST", "/api/v2/versions/(\\d+)/preflight", roles=STAFF)
def v2_preflight(req, vid):
    v2_engine.ensure_v2_schema(req.conn)
    return v2_engine.preflight_v2(req.conn, int(vid))


@route("POST", "/api/v2/versions/(\\d+)/generate", roles=EDITORS)
def v2_generate(req, vid):
    _check_secondary_write(req)
    v2_engine.ensure_v2_schema(req.conn)
    seed = int(req.body.get("seed") or 42)
    time_limit = int(req.body.get("time_limit") or 10)
    return v2_engine.generate_v2(req.conn, int(vid), req.user["username"], seed=seed, time_limit=time_limit)


@route("POST", "/api/v2/versions/(\\d+)/switch-mode", roles=EDITORS)
def v2_switch_mode(req, vid):
    _check_secondary_write(req)
    v2_engine.ensure_v2_schema(req.conn)
    return v2_engine.switch_mode_v2(
        req.conn, int(vid),
        req.body.get("to_mode"),
        req.body.get("confirm_text"),
        req.body.get("reason"),
        req.user["username"],
        req.user["role"],
    )


@route("POST", "/api/v2/versions/(\\d+)/cell", roles=EDITORS)
def v2_place_cell(req, vid):
    _check_secondary_write(req)
    v2_engine.ensure_v2_schema(req.conn)
    b = req.body
    return v2_engine.manual_place_v2(
        req.conn, int(vid),
        int(b.get("section_id")), int(b.get("day")), int(b.get("period")),
        b.get("subject_id"), b.get("teacher_id"), str(b.get("room_label") or ""),
        req.user["username"], str(b.get("group_code") or "ALL"),
    )


@route("GET", "/api/v2/versions/(\\d+)/candidates", roles=STAFF)
def v2_candidates(req, vid):
    v2_engine.ensure_v2_schema(req.conn)
    return v2_engine.candidates_v2(
        req.conn, int(vid),
        int(req.query.get("section_id") or 0),
        int(req.query.get("day") or 0),
        int(req.query.get("period") or 1),
    )


@route("POST", "/api/v2/versions/(\\d+)/transition", roles=EDITORS)
def v2_transition(req, vid):
    _check_secondary_write(req)
    v2_engine.ensure_v2_schema(req.conn)
    from erp import timetable_approval as ta

    action = str((req.body or {}).get("action") or "").lower().strip()
    try:
        if action == "publish":
            if (req.user or {}).get("role") != "principal":
                erp.log_audit(
                    req.conn,
                    user=req.user,
                    module_code="timetable",
                    action="ACCESS_DENIED",
                    entity_type="v2_versions",
                    entity_id=str(int(vid)),
                    status="DENIED",
                    summary=f"Blocked direct publish on v2_versions #{vid} by role '{(req.user or {}).get('role')}'",
                    ip=req.ip,
                )
                raise ApiError(403, "Exclusive Principal authority required to approve and publish timetables.")
            ta.ensure_timetable_approval_schema(req.conn)
            ver = one(req.conn, "SELECT * FROM v2_versions WHERE id=?", (int(vid),))
            if not ver:
                raise ApiError(404, "Version not found.")
            st = ver.get("state") or "DRAFT"
            if st == "APPROVED":
                return ta.publish_version(req.conn, int(vid), req.body or {}, req.user, ip=req.ip)
            if st in ("SUBMITTED_FOR_APPROVAL", "UNDER_PRINCIPAL_REVIEW"):
                return ta.approve_version(req.conn, int(vid), req.body or {}, req.user, ip=req.ip, auto_publish=True)
            raise ApiError(409, "Timetable must be submitted and approved by the Principal before publishing.")
        if action == "revision":
            res = ta.create_draft_revision(
                req.conn, {"source_version_id": int(vid), "from_working": False}, req.user, ip=req.ip
            )
            return {"ok": True, "version": res["version"]}
        return v2_engine.transition_v2(req.conn, int(vid), req.body.get("action"), req.user["username"], req.user["role"])
    except ta.TimetableApprovalError as exc:
        raise ApiError(exc.status, exc.message, extra={"code": exc.code} if exc.code else None)


@route("POST", "/api/v2/unavailability", roles=EDITORS)
def v2_add_unavail(req):
    v2_engine.ensure_v2_schema(req.conn)
    b = req.body
    tid, day, period = int(b.get("teacher_id")), int(b.get("day")), int(b.get("period"))
    reason = str(b.get("reason") or "Marked unavailable").strip()
    req.conn.execute(
        "INSERT OR REPLACE INTO v2_teacher_unavailability (teacher_id, day, period, reason) VALUES (?,?,?,?)",
        (tid, day, period, reason),
    )
    return {"ok": True}


@route("DELETE", "/api/v2/unavailability/(\\d+)", roles=EDITORS)
def v2_del_unavail(req, uid):
    v2_engine.ensure_v2_schema(req.conn)
    req.conn.execute("DELETE FROM v2_teacher_unavailability WHERE id=?", (int(uid),))
    return {"ok": True}


@route("POST", "/api/v2/absences", roles=EDITORS)
def v2_add_absence(req):
    v2_engine.ensure_v2_schema(req.conn)
    b = req.body
    tid = int(b.get("teacher_id"))
    adate = str(b.get("absence_date") or "").strip()
    prange = str(b.get("period_range") or "P1").strip()
    reason = str(b.get("reason") or "").strip()
    if not adate:
        raise ApiError(400, "absence_date is required.")
    cur = req.conn.execute(
        "INSERT INTO v2_absence_calendar (teacher_id, absence_date, period_range, reason, status, approved_by) VALUES (?,?,?,?, 'APPROVED', ?)",
        (tid, adate, prange, reason, req.user["username"]),
    )
    return {"id": cur.lastrowid}


@route("POST", "/api/v2/substitutions", roles=EDITORS)
def v2_add_substitution(req):
    v2_engine.ensure_v2_schema(req.conn)
    b = req.body
    cur = req.conn.execute(
        """INSERT INTO v2_substitutions
           (absence_id, absence_date, section_id, period, original_teacher_id, substitute_teacher_id, reason, approved_by)
           VALUES (?,?,?,?,?,?,?,?)""",
        (b.get("absence_id"), str(b.get("absence_date") or ""), int(b.get("section_id")),
         int(b.get("period") or 1), int(b.get("original_teacher_id")), int(b.get("substitute_teacher_id")),
         str(b.get("reason") or "Approved CT substitution"), req.user["username"]),
    )
    return {"id": cur.lastrowid}


@route("POST", "/api/hybrid/versions/(\\d+)/switch-mode", roles=EDITORS)
def hybrid_switch_mode(req, vid):
    _check_secondary_write(req)
    v2_engine.ensure_v2_schema(req.conn)
    return v2_engine.hybrid_switch_mode(req.conn, int(vid), req.body.get("to_mode"), req.user["username"])


@route("POST", "/api/hybrid/versions/(\\d+)/edit", roles=EDITORS)
def hybrid_edit_cell(req, vid):
    _check_secondary_write(req)
    v2_engine.ensure_v2_schema(req.conn)
    b = req.body
    return v2_engine.hybrid_manual_edit(
        req.conn, int(vid), int(b.get("section_id")), int(b.get("day")), int(b.get("period")),
        b.get("subject_id"), b.get("teacher_id"), str(b.get("room_label") or ""),
        req.user["username"], b.get("is_locked"),
    )


@route("POST", "/api/hybrid/versions/(\\d+)/swap", roles=EDITORS)
def hybrid_swap_cells(req, vid):
    _check_secondary_write(req)
    v2_engine.ensure_v2_schema(req.conn)
    b = req.body
    return v2_engine.hybrid_swap_cells(
        req.conn, int(vid),
        int(b.get("a_section_id")), int(b.get("a_day")), int(b.get("a_period")),
        int(b.get("b_section_id")), int(b.get("b_day")), int(b.get("b_period")),
        req.user["username"],
    )


@route("POST", "/api/hybrid/versions/(\\d+)/lock", roles=EDITORS)
def hybrid_lock_cell(req, eid):
    _check_secondary_write(req)
    v2_engine.ensure_v2_schema(req.conn)
    b = req.body
    return v2_engine.hybrid_toggle_lock(
        req.conn, int(eid), int(b.get("section_id")), int(b.get("day")), int(b.get("period")),
        bool(b.get("locked")), req.user["username"],
    )


@route("POST", "/api/hybrid/versions/(\\d+)/undo", roles=EDITORS)
def hybrid_undo(req, vid):
    _check_secondary_write(req)
    v2_engine.ensure_v2_schema(req.conn)
    return v2_engine.hybrid_undo(req.conn, int(vid), req.user["username"])


@route("POST", "/api/hybrid/versions/(\\d+)/redo", roles=EDITORS)
def hybrid_redo(req, vid):
    _check_secondary_write(req)
    v2_engine.ensure_v2_schema(req.conn)
    return v2_engine.hybrid_redo(req.conn, int(vid), req.user["username"])


@route("POST", "/api/hybrid/versions/(\\d+)/propose", roles=EDITORS)
def hybrid_propose(req, vid):
    _check_secondary_write(req)
    v2_engine.ensure_v2_schema(req.conn)
    b = req.body
    return v2_engine.hybrid_propose_automation(
        req.conn, int(vid), b.get("operation") or "fill_empty", b.get("options") or {}, req.user["username"],
    )


@route("POST", "/api/hybrid/proposals/(\\d+)/apply", roles=EDITORS)
def hybrid_apply(req, pid):
    _check_secondary_write(req)
    v2_engine.ensure_v2_schema(req.conn)
    b = req.body
    return v2_engine.hybrid_apply_proposal(
        req.conn, int(pid), b.get("apply_mode") or "all", b.get("selected_keys") or [], req.user["username"],
    )


# --------------------------------------------------------------------------- System Health, Quality & Class IX Prep
@route("GET", "/api/system/diagnostics", roles=STAFF)
def sys_diagnostics(req):
    db_health.ensure_migrations(req.conn)
    return db_health.get_system_diagnostics(req.conn)


@route("POST", "/api/system/backups", roles=EDITORS)
def sys_create_backup(req):
    erp.ensure_erp_foundation(req.conn)
    label = str(req.body.get("label") or "manual").strip()
    bkp = db_health.create_backup(label)
    erp.log_audit(
        req.conn, user=req.user, module_code="backups", action="BACKUP_CREATE",
        entity_type="backup_file", entity_id=bkp["filename"],
        summary=f"Created SQLite backup {bkp['filename']} ({bkp['size_kb']} KB)",
        after=bkp, ip=req.ip,
    )
    return bkp


@route("GET", "/api/timetable/quality-audit", roles=STAFF)
def tt_quality_audit(req):
    return tt_intelligence.audit_timetable_quality(req.conn)


@route("POST", "/api/timetable/optimize", roles=EDITORS)
def tt_optimize_quality(req):
    _check_timetable_not_frozen(req)
    return tt_intelligence.optimize_soft_quality(req.conn)


@route("GET", "/api/timetable/substitutes", roles=STAFF)
def tt_recommend_substitutes(req):
    sid, day, period = _slot_args(req.query)
    return {"candidates": tt_intelligence.recommend_substitutes(req.conn, sid, day, period)}


@route("GET", "/api/class9/workspace", roles=EVERYONE)
def class9_workspace(req):
    sid = req.query.get("section_id")
    weeks = int(req.query.get("weeks") or 10)
    return class9_engine.get_workspace(
        req.conn, section_id=int(sid) if sid else None, remaining_weeks=weeks, user=req.user
    )


@route("PUT", "/api/class9/chapters/(\\d+)", roles=EVERYONE)
def class9_update_chapter(req, cid):
    class9_engine.ensure_ix_schema(req.conn)
    chap = one(req.conn, "SELECT * FROM ix_chapters WHERE id=?", (int(cid),))
    if not chap:
        raise ApiError(404, "Chapter not found.")
    if req.user["role"] == "teacher":
        owns = one(
            req.conn,
            "SELECT 1 FROM assignments WHERE section_id=? AND subject_id=? AND teacher_id=?",
            (chap["section_id"], chap["subject_id"], req.user.get("teacher_id") or -1),
        )
        if not owns:
            raise ApiError(403, "You can only update chapters for subjects assigned to you.")
    elif req.user["role"] not in EDITORS:
        raise ApiError(403, "Only Principal, Academic In-Charge, or the assigned Subject Teacher can update chapters.")
    try:
        comp_p = req.body.get("completed_periods")
        return class9_engine.update_chapter_progress(
            req.conn,
            int(cid),
            req.body.get("status"),
            int(comp_p) if comp_p is not None and comp_p != "" else None,
            req.body.get("exam_tip"),
            req.user["username"],
        )
    except ValueError as e:
        raise ApiError(400, str(e))


@route("POST", "/api/class9/unit-tests/generate", roles=EDITORS)
def class9_gen_unit_tests(req):
    class9_engine.ensure_ix_schema(req.conn)
    sid = int(req.body.get("section_id") or 0)
    if not sid:
        raise ApiError(400, "Section is required.")
    cycle = str(req.body.get("exam_cycle") or "UT-2").strip()[:20]
    sdate = req.body.get("start_date") or None
    items = class9_engine.generate_unit_test_schedule(req.conn, sid, exam_cycle=cycle, start_date_str=sdate)
    return {"unit_tests": items}


@route("POST", "/api/class9/students", roles=EVERYONE)
def class9_save_student(req):
    class9_engine.ensure_ix_schema(req.conn)
    sid = int(req.body.get("section_id") or 0)
    if not sid:
        raise ApiError(400, "Section is required.")
    ix_sec_ids = {s["id"] for s in class9_engine.get_ix_sections(req.conn)}
    if sid not in ix_sec_ids:
        raise ApiError(404, "Class IX section not found.")

    allow_roster = True
    allowed_keys = None
    if req.user["role"] == "teacher":
        tid = req.user.get("teacher_id")
        if not tid:
            raise ApiError(403, "Teacher profile not linked.")
        scope = class9_engine.get_teacher_section_scope(req.conn, sid, int(tid))
        if not scope["assigned_in_section"]:
            raise ApiError(403, "You are not assigned to teach this Class IX section.")
        st_id = req.body.get("id")
        if not st_id:
            raise ApiError(403, "Only Principal, Academic In-Charge, or Office Staff can add new Class IX students.")
        st_row = one(req.conn, "SELECT * FROM ix_students WHERE id=? AND section_id=?", (int(st_id), sid))
        if not st_row:
            raise ApiError(404, "Student not found in this Class IX section.")
        allowed_keys = set(scope["eval_keys"])
        if "elec" in allowed_keys and scope["optional_names"]:
            st_elec = (st_row.get("elective_name") or "").strip().upper()
            if st_elec and st_elec not in scope["optional_names"]:
                allowed_keys.discard("elec")
        if not allowed_keys:
            raise ApiError(403, "You are not assigned to any evaluated ASSEB subject for this student.")
        allow_roster = False

    try:
        return class9_engine.save_student_with_marks(
            req.conn,
            sid,
            req.body,
            allowed_subject_keys=allowed_keys,
            allow_roster_edit=allow_roster,
        )
    except PermissionError as e:
        raise ApiError(403, str(e))
    except ValueError as e:
        raise ApiError(400, str(e))


@route("DELETE", "/api/class9/students/(\\d+)", roles=EDITORS)
def class9_delete_student(req, st_id):
    class9_engine.ensure_ix_schema(req.conn)
    req.conn.execute("DELETE FROM ix_students WHERE id=?", (int(st_id),))
    return {"deleted": True}


@route("PUT", "/api/class9/checklist/(\\d+)", roles=STAFF)
def class9_toggle_checklist(req, item_no):
    class9_engine.ensure_ix_schema(req.conn)
    checked = bool(req.body.get("checked"))
    return class9_engine.toggle_checklist_item(req.conn, int(item_no), checked, req.user["full_name"])


@route("GET", "/api/class9/export/(\\d+)", roles=EVERYONE)
def class9_export_xlsx(req, sid):
    class9_engine.ensure_ix_schema(req.conn)
    weeks = int(req.query.get("weeks") or 10)
    try:
        data, fname = class9_engine.export_ix_workbook(req.conn, int(sid), remaining_weeks=weeks)
    except ValueError as exc:
        raise ApiError(404, str(exc))
    return FileResult(data, fname, XLSX)


# --------------------------------------------------------------------------- School, Academic Sessions & Student Excel Import
@route("GET", "/api/academic-sessions", roles=("super_admin", "principal", "academic", "office", "auditor"))
def api_list_sessions(req):
    return {"items": admin_modules.list_sessions(req.conn), "active": admin_modules.get_active_session(req.conn)}


@route("POST", "/api/academic-sessions", roles=EDITORS)
def api_create_session(req):
    try:
        return {"session": admin_modules.create_session(req.conn, req.body)}
    except ValueError as exc:
        raise ApiError(400, str(exc))


@route("POST", "/api/academic-sessions/(\\d+)/activate", roles=EDITORS)
def api_activate_session(req, sid):
    try:
        return {"session": admin_modules.activate_session(req.conn, int(sid))}
    except LookupError as exc:
        raise ApiError(404, str(exc))


@route("POST", "/api/academic-sessions/(\\d+)/archive", roles=EDITORS)
def api_archive_session(req, sid):
    try:
        return {"session": admin_modules.archive_session(req.conn, int(sid))}
    except LookupError as exc:
        raise ApiError(404, str(exc))
    except ValueError as exc:
        raise ApiError(409, str(exc))


@route("GET", "/api/students", roles=STAFF)
def api_list_students(req):
    admin_modules.ensure_admin_schema(req.conn)
    sid = req.query.get("section_id")
    sess_id = req.query.get("session_id")
    if not sess_id:
        act = admin_modules.get_active_session(req.conn)
        sess_id = act["id"] if act else None
    sql = """
        SELECT st.*, cl.name AS class_name, s.name AS section_name,
               cl.name || ' - ' || s.name AS section_label,
               COALESCE(acs.session_name, '2026-2027') AS session_name
        FROM students st
        JOIN sections s ON s.id = st.section_id
        JOIN classes cl ON cl.id = s.class_id
        LEFT JOIN academic_sessions acs ON acs.id = st.session_id
        WHERE 1=1
    """
    args = []
    if sess_id:
        sql += " AND st.session_id = ?"
        args.append(int(sess_id))
    if sid:
        sql += " AND st.section_id = ?"
        args.append(int(sid))
    sql += " ORDER BY cl.id, s.name, CAST(st.roll_no AS INTEGER), st.roll_no"
    return {"items": rows(req.conn.execute(sql, args))}


@route("DELETE", "/api/students/(\\d+)", roles=EDITORS)
def api_delete_student(req, st_id):
    erp.ensure_erp_foundation(req.conn)
    st_id_int = int(st_id)
    prev = one(req.conn, "SELECT id, roll_no, student_name, section_id FROM students WHERE id=?", (st_id_int,))
    req.conn.execute("DELETE FROM students WHERE id=?", (st_id_int,))
    erp.log_audit(
        req.conn, user=req.user, module_code="students", action="STUDENT_DELETE",
        entity_type="students", entity_id=str(st_id_int),
        summary=f"Deleted student record #{st_id_int}", before=prev, ip=req.ip,
    )
    return {"ok": True}


@route("GET", "/api/students/template", roles=STAFF)
def api_student_template(req):
    return FileResult(admin_modules.build_student_template_xlsx(req.conn), "Student_Import_Template.xlsx", XLSX)


@route("POST", "/api/students/import", roles=EDITORS)
def api_student_import(req):
    b = req.body or {}
    filename = str(b.get("filename") or "students.xlsx").strip()
    b64 = str(b.get("content_base64") or "").strip()
    if not b64:
        raise ApiError(400, "Please upload an .xlsx or .csv file.")
    try:
        raw = erp.decode_base64_upload(b64)
        filename, _, _ = erp.validate_file_signature(filename, raw, allowed_exts={".xlsx", ".csv"})
        return admin_modules.parse_and_import_students(
            req.conn, raw, filename,
            session_id=b.get("session_id"),
            default_section_id=b.get("section_id"),
            commit=bool(b.get("commit")),
        )
    except ValueError as exc:
        raise ApiError(400, str(exc))


erp.register_security_routes(
    route, ApiError, FileResult, dbm, db_health, ADMIN_ROLES, AUDIT_READERS, STAFF, EVERYONE
)
erp.register_master_routes(
    route, ApiError, FileResult, dbm, ADMIN_ROLES, AUDIT_READERS, STAFF, EDITORS, EVERYONE
)
erp.register_timetable_routes(
    route, ApiError, FileResult, dbm, ADMIN_ROLES, AUDIT_READERS, STAFF, EDITORS, EVERYONE
)
erp.register_attendance_routes(
    route, ApiError, FileResult, dbm, ADMIN_ROLES, AUDIT_READERS, STAFF, EDITORS, EVERYONE
)
erp.register_academics_routes(
    route, ApiError, FileResult, dbm, ADMIN_ROLES, AUDIT_READERS, STAFF, EDITORS, EVERYONE
)
erp.register_asseb_routes(
    route, ApiError, FileResult, dbm, ADMIN_ROLES, AUDIT_READERS, STAFF, EDITORS, EVERYONE
)
erp.register_exam_v2_routes(
    route, ApiError, FileResult, dbm, ADMIN_ROLES, AUDIT_READERS, STAFF, EDITORS, EVERYONE
)
erp.register_admin_ops_routes(
    route, ApiError, FileResult, dbm, ADMIN_ROLES, AUDIT_READERS, STAFF, EDITORS, EVERYONE
)
erp.register_pm_poshan_routes(
    route, ApiError, FileResult, dbm, ADMIN_ROLES, AUDIT_READERS, STAFF, EDITORS, EVERYONE
)
erp.register_assets_routes(
    route, ApiError, FileResult, dbm, ADMIN_ROLES, AUDIT_READERS, STAFF, EDITORS, EVERYONE
)
erp.register_gunotsav_comm_routes(
    route, ApiError, FileResult, dbm, ADMIN_ROLES, AUDIT_READERS, STAFF, EDITORS, EVERYONE
)
erp.register_documents_routes(
    route, ApiError, FileResult, dbm, ADMIN_ROLES, AUDIT_READERS, STAFF, EDITORS, EVERYONE
)
erp.register_portals_routes(
    route, ApiError, FileResult, dbm, ADMIN_ROLES, AUDIT_READERS, STAFF, EDITORS, EVERYONE
)
erp.register_teacher_portal_v2_routes(
    route, ApiError, FileResult, dbm, ADMIN_ROLES, AUDIT_READERS, STAFF, EDITORS, EVERYONE
)
erp.register_registration_routes(route, ApiError, dbm, ADMIN_ROLES)
erp.register_assistant_routes(route, ApiError, dbm, EVERYONE)
erp.register_compliance_routes(route, ApiError, dbm, ADMIN_ROLES, AUDIT_READERS, EVERYONE)


# --------------------------------------------------------------------------- HTTP plumbing
CSP = ("default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; "
       "font-src 'self' data:; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'")


class Handler(BaseHTTPRequestHandler):
    server_version = "TimetableServer/1.0"
    sys_version = ""

    def log_message(self, fmt, *args):
        sys.stderr.write("[%s] %s\n" % (self.log_date_time_string(), fmt % args))

    def _common_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        if erp.is_trusted_https(self.client_address[0], self.headers):
            self.send_header("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        self.send_header("Content-Security-Policy", CSP)

    def send_json(self, obj, status=200, cookies=()):
        data = json.dumps(obj, default=str).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for c in cookies:
            self.send_header("Set-Cookie", c)
        self._common_headers()
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.dispatch("GET")

    def do_POST(self):
        self.dispatch("POST")

    def do_PUT(self):
        self.dispatch("PUT")

    def do_DELETE(self):
        self.dispatch("DELETE")

    def dispatch(self, method):
        parsed = urlparse(self.path)
        if parsed.path.startswith("/api/"):
            self.handle_api(method, parsed.path, parse_qs(parsed.query))
        elif method == "GET":
            self.serve_static(parsed.path)
        else:
            self.send_json({"error": "Method not allowed"}, 405)

    def current_user(self, conn):
        raw = self.headers.get("Cookie")
        if not raw:
            return None
        try:
            jar = http.cookies.SimpleCookie(raw)
        except http.cookies.CookieError:
            return None
        if "sid" not in jar:
            return None
        th = _token_hash(jar["sid"].value)
        sql = """SELECT u.*, COALESCE(s.selected_office_role, '') AS _selected_office_role
                 FROM sessions s JOIN users u ON u.id=s.user_id
                 WHERE s.token_hash=? AND s.expires_at>? AND u.active=1"""
        try:
            u = one(conn, sql, (th, int(time.time())))
        except Exception:
            erp.ensure_erp_foundation(conn)
            u = one(conn, sql, (th, int(time.time())))
        if u:
            u["_token_hash"] = th
            base_role = u["role"]
            u["base_role"] = base_role
            sel = str(u.pop("_selected_office_role", "") or "").strip()
            u["selected_office_role"] = ""
            if base_role in erp.OFFICE_PORTAL_ROLES:
                assigned = erp.get_user_assigned_office_roles(conn, u["id"], base_role)
                assigned_codes = [r["role_code"] for r in assigned]
                if not assigned_codes:
                    u["_no_office_roles"] = True
                elif sel and sel in assigned_codes:
                    u["role"] = sel
                    u["selected_office_role"] = sel
                elif base_role not in assigned_codes or len(assigned_codes) > 1:
                    u["_needs_office_role_selection"] = True
            u = erp.resolve_canonical_user_identity(conn, u)
        return u

    def read_json(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length > 10_000_000:
            raise ApiError(413, "Request too large.")
        if not length:
            return {}
        if "application/json" not in (self.headers.get("Content-Type") or ""):
            raise ApiError(415, "Expected JSON body.")
        try:
            body = json.loads(self.rfile.read(length))
        except ValueError:
            raise ApiError(400, "Malformed JSON.")
        if not isinstance(body, dict):
            raise ApiError(400, "Expected a JSON object.")
        return body

    def handle_api(self, method, path, query):
        conn = dbm.connect()
        user = None
        req = None
        ua = str(self.headers.get("User-Agent") or "")[:240]
        ip = erp.resolve_client_ip(self.client_address[0], self.headers)
        is_https = erp.is_trusted_https(self.client_address[0], self.headers)
        try:
            for m, rx, fn, roles, perm in ROUTES:
                if m != method:
                    continue
                match = rx.match(path)
                if not match:
                    continue
                if method != "GET" and self.headers.get("X-Requested-With") != "fetch":
                    user = self.current_user(conn)
                    raise ApiError(403, "Request blocked (missing CSRF header).")
                user = self.current_user(conn)
                dbm.bind_rls_context(conn, user)
                if user and user.get("_no_office_roles") and path not in (
                    "/api/me",
                    "/api/logout",
                    "/api/erp/office-roles",
                    "/api/erp/office-roles/clear",
                    "/api/settings/school",
                    "/api/erp/i18n",
                ):
                    raise ApiError(403, "No administrative roles have been assigned to your account.")
                if user and user.get("_needs_office_role_selection") and path not in (
                    "/api/me",
                    "/api/logout",
                    "/api/erp/office-roles",
                    "/api/erp/office-roles/select",
                    "/api/erp/office-roles/clear",
                    "/api/settings/school",
                    "/api/erp/i18n",
                ):
                    raise ApiError(403, "Please select an assigned Office administrative role to continue.")
                if roles is not None:
                    if not user:
                        raise ApiError(401, "Please sign in to continue.")
                    if user["role"] not in roles:
                        raise ApiError(403, "You do not have permission to access this resource.")
                if perm is not None:
                    erp.require_permission(conn, user, perm[0], perm[1], ApiError)
                body = self.read_json() if method in ("POST", "PUT") else {}
                req = Req(conn, user, {k: v[0] for k, v in query.items()}, body, ip, user_agent=ua, path=path, method=method, is_https=is_https)
                result = fn(req, *match.groups())
                conn.commit()
                if isinstance(result, FileResult):
                    self.send_response(200)
                    self.send_header("Content-Type", result.ctype)
                    self.send_header("Content-Length", str(len(result.data)))
                    safe_fname = erp.sanitize_download_filename(result.filename, fallback="download")
                    self.send_header("Content-Disposition",
                                     f"attachment; filename=\"{safe_fname}\"; "
                                     f"filename*=UTF-8''{quote(safe_fname)}")
                    self.send_header("Cache-Control", "no-store")
                    self._common_headers()
                    self.end_headers()
                    self.wfile.write(result.data)
                else:
                    self.send_json(result, 200, req.cookies)
                return
            raise ApiError(404, "API endpoint not found.")
        except v2_engine.V2Error as e:
            conn.rollback()
            payload = {"error": e.message}
            if e.code:
                payload["code"] = e.code
            self.send_json(payload, e.status)
        except ApiError as e:
            conn.rollback()
            try:
                dbm.bind_rls_context(conn, user)
                rec_throt = getattr(req, "_record_throttle", None) if req else None
                fail_info = getattr(req, "_audit_login_fail", None) if req else None
                if rec_throt:
                    erp.record_login_failure(conn, rec_throt[0], rec_throt[1])
                if fail_info:
                    erp.ensure_erp_foundation(conn)
                    uid_f, uname_f, role_f, reason_f = fail_info
                    erp.log_login_event(
                        conn, user_id=uid_f, username=uname_f, role=role_f,
                        event_type="LOGIN_FAILED", ip=ip, user_agent=ua, detail=reason_f,
                    )
                    erp.log_audit(
                        conn, actor_username=uname_f or "anonymous", actor_role=role_f or "anonymous",
                        module_code="security", action="LOGIN_FAILED", entity_type="auth", entity_id=path,
                        summary=f"Failed sign-in attempt for '{uname_f}'", reason=reason_f, ip=ip, status="DENIED",
                    )
                    conn.commit()
                elif rec_throt:
                    conn.commit()
                elif e.status in (401, 403):
                    erp.ensure_erp_foundation(conn)
                    erp.log_login_event(
                        conn,
                        user_id=(user["id"] if user else None),
                        username=(user["username"] if user else "anonymous"),
                        role=(user["role"] if user else "anonymous"),
                        event_type="UNAUTHORIZED_ACCESS",
                        ip=ip,
                        user_agent=ua,
                        detail=f"{method} {path}: {e.message}",
                    )
                    erp.log_audit(
                        conn,
                        user=user,
                        module_code="security",
                        action="ACCESS_DENIED",
                        entity_type="endpoint",
                        entity_id=f"{method} {path}",
                        summary=f"Unauthorized request ({e.status}) on {method} {path}",
                        reason=e.message,
                        ip=ip,
                        status="DENIED",
                    )
                    conn.commit()
            except Exception:
                conn.rollback()
            err_payload = {"error": e.message}
            if getattr(e, "extra", None):
                err_payload.update(e.extra)
            self.send_json(err_payload, e.status)
        except sqlite3.IntegrityError as e:
            conn.rollback()
            self.send_json({"error": friendly_integrity(e)}, 409)
        except Exception:
            conn.rollback()
            traceback.print_exc()
            self.send_json({"error": "Internal server error."}, 500)
        finally:
            conn.close()

    def serve_static(self, path):
        if path in ("", "/"):
            path = "/index.html"
        full = os.path.realpath(os.path.join(STATIC_DIR, path.lstrip("/")))
        if not full.startswith(os.path.realpath(STATIC_DIR) + os.sep) or not os.path.isfile(full):
            full = os.path.join(STATIC_DIR, "index.html")  # SPA fallback
        with open(full, "rb") as f:
            data = f.read()
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript",):
            ctype += "; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        self._common_headers()
        self.end_headers()
        self.wfile.write(data)


def main():
    mimetypes.add_type("application/javascript", ".js")
    mimetypes.add_type("text/css", ".css")
    mimetypes.add_type("image/svg+xml", ".svg")
    seed_on_empty = os.environ.get("ERP_SEED_ON_EMPTY", "").strip() == "1"
    dbm.init_db(reset="--reset" in sys.argv, seed_demo=seed_on_empty)
    init_conn = dbm.connect()
    try:
        with init_conn as conn:
            db_health.ensure_migrations(conn)
            erp.ensure_erp_foundation(conn)
            erp.ensure_master_schema(conn)
            erp.ensure_timetable_bridge_schema(conn)
            erp.ensure_attendance_schema(conn)
            erp.ensure_academics_schema(conn)
            erp.ensure_hs_results_schema(conn)
            erp.ensure_exam_mgmt_v2_schema(conn)
            erp.ensure_admin_ops_schema(conn)
            erp.ensure_pm_poshan_v2_schema(conn)
            erp.ensure_assets_schema(conn)
            erp.ensure_gunotsav_comm_schema(conn)
            erp.ensure_teacher_portal_v2_schema(conn)
            erp.ensure_documents_schema(conn)
            erp.ensure_portals_schema(conn)
            erp.ensure_auth_security_schema(conn)
            ensure_timings_schema(conn)
            sync_timings(conn)
            hs_engine.ensure_hs_schema(conn)
            v2_engine.ensure_v2_schema(conn)
            erp.ensure_timetable_approval_schema(conn)
            admin_modules.ensure_admin_schema(conn)
            class9_engine.ensure_ix_schema(conn)
    finally:
        init_conn.close()
    port = int(os.environ.get("PORT", "8000"))
    host = os.environ.get("HOST", "127.0.0.1")
    srv = ThreadingHTTPServer((host, port), Handler)
    url_host = "127.0.0.1" if host in ("127.0.0.1", "0.0.0.0") else host
    open_url = f"http://{url_host}:{port}/"
    print(f"\n  {SCHOOL_NAME} - Timetable Management System")
    print(f"  Running on {open_url} (also http://localhost:{port}/)\n")
    no_browser = ("--no-browser" in sys.argv) or (os.environ.get("TT_NO_BROWSER", "").strip() == "1")
    if not no_browser:
        t = threading.Timer(0.4, lambda: webbrowser.open(open_url))
        t.daemon = True
        t.start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")


if __name__ == "__main__":
    main()
