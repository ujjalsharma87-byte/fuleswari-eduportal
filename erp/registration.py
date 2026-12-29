"""Stage-wise Approval-Gated User Registration System (Principal, Office, Teacher)."""

import datetime
import hashlib
import json
import re
import secrets
import sqlite3
import time

import database as dbm
from . import foundation as ef
from . import master_data as md
from . import shiksha_integration as shiksha

ALLOWED_REG_ROLES = ("principal", "office", "teacher")
EMPLOYMENT_STATUSES = ("REGULAR", "CONTRACTUAL", "PROBATION", "DEPUTATION", "TEMPORARY")
GENDERS = ("", "FEMALE", "MALE", "OTHER", "PREFER_NOT_TO_SAY")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,32}$")
STATUS_LABELS = {
    "PENDING_APPROVAL": "Pending Approval",
    "UNDER_VERIFICATION": "Under Verification",
    "APPROVED": "Approved",
    "REJECTED": "Rejected",
    "CORRECTION_REQUIRED": "Correction Required",
}
CONFIRMATION_MSG = (
    "Your registration request has been submitted successfully. "
    "Your account will become active after verification and approval by the system administrator."
)
DEFAULT_SCHOOL_NAME = "Fuleswari Girls HS School, Sivasagar, Assam"


class RegistrationError(Exception):
    """Structured error carrying HTTP status code for registration handlers."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def ensure_registration_schema(conn: sqlite3.Connection) -> None:
    """Apply idempotent migration 016_user_registration_system without modifying existing user records."""
    md.ensure_master_schema(conn)
    shiksha.ensure_shiksha_schema(conn)
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS erp_principal_invitations (
            id INTEGER PRIMARY KEY,
            code_hash TEXT NOT NULL UNIQUE,
            code_hint TEXT DEFAULT '',
            intended_name TEXT DEFAULT '',
            intended_employee_id TEXT DEFAULT '',
            max_uses INTEGER NOT NULL DEFAULT 1 CHECK (max_uses >= 1),
            uses_count INTEGER NOT NULL DEFAULT 0 CHECK (uses_count >= 0),
            expires_at INTEGER NOT NULL,
            is_active INTEGER NOT NULL DEFAULT 1,
            created_by TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS erp_registration_requests (
            id INTEGER PRIMARY KEY,
            request_id TEXT NOT NULL UNIQUE COLLATE NOCASE,
            full_name TEXT NOT NULL,
            dob TEXT DEFAULT '',
            gender TEXT DEFAULT '',
            mobile TEXT NOT NULL,
            email TEXT NOT NULL,
            address TEXT DEFAULT '',
            employee_id TEXT NOT NULL COLLATE NOCASE,
            designation TEXT NOT NULL,
            department_subject TEXT DEFAULT '',
            date_of_joining TEXT DEFAULT '',
            employment_status TEXT NOT NULL DEFAULT 'REGULAR',
            school_name TEXT NOT NULL DEFAULT 'Fuleswari Girls HS School, Sivasagar, Assam',
            requested_role TEXT NOT NULL CHECK (requested_role IN ('principal','office','teacher')),
            username TEXT NOT NULL COLLATE NOCASE,
            password_hash TEXT NOT NULL,
            declaration_accepted INTEGER NOT NULL DEFAULT 1 CHECK (declaration_accepted = 1),
            invitation_id INTEGER REFERENCES erp_principal_invitations(id) ON DELETE SET NULL,
            staff_profile_id INTEGER REFERENCES erp_staff_profiles(id) ON DELETE SET NULL,
            teacher_id INTEGER REFERENCES teachers(id) ON DELETE SET NULL,
            employee_verified INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'PENDING_APPROVAL' CHECK (
                status IN ('PENDING_APPROVAL','UNDER_VERIFICATION','APPROVED','REJECTED','CORRECTION_REQUIRED')
            ),
            rejection_reason TEXT DEFAULT '',
            correction_notes TEXT DEFAULT '',
            admin_notes TEXT DEFAULT '',
            reviewed_by_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            reviewed_by_username TEXT DEFAULT '',
            reviewed_at TEXT DEFAULT '',
            activated_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            assigned_office_roles_json TEXT DEFAULT '[]',
            submitted_ip TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE INDEX IF NOT EXISTS idx_reg_status_role ON erp_registration_requests(status, requested_role);
        CREATE INDEX IF NOT EXISTS idx_reg_username ON erp_registration_requests(username);
        CREATE INDEX IF NOT EXISTS idx_reg_employee ON erp_registration_requests(employee_id);

        CREATE TABLE IF NOT EXISTS erp_registration_history (
            id INTEGER PRIMARY KEY,
            registration_id INTEGER NOT NULL REFERENCES erp_registration_requests(id) ON DELETE CASCADE,
            action TEXT NOT NULL,
            actor_username TEXT DEFAULT '',
            actor_role TEXT DEFAULT '',
            notes TEXT DEFAULT '',
            snapshot_json TEXT DEFAULT '{}',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS erp_reg_rate_limits (
            bucket_key TEXT PRIMARY KEY,
            hits_json TEXT NOT NULL DEFAULT '[]',
            updated_at INTEGER NOT NULL
        );
    """)
    conn.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('max_active_principals', '3')")
    existing_cols = {r[1] for r in conn.execute("PRAGMA table_info(erp_registration_requests)").fetchall()}
    for col_name, col_def in (
        ("employee_verification_status", "TEXT NOT NULL DEFAULT 'PENDING_ADMIN_VERIFICATION'"),
        ("employee_verification_source", "TEXT NOT NULL DEFAULT 'NONE'"),
        ("shiksha_lookup_id", "INTEGER"),
        ("shiksha_verified_json", "TEXT DEFAULT '{}'"),
    ):
        if col_name not in existing_cols:
            conn.execute(f"ALTER TABLE erp_registration_requests ADD COLUMN {col_name} {col_def}")
    conn.execute(
        "INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)",
        ("016_user_registration_system",),
    )
    conn.commit()


def _hash_invite(code: str) -> str:
    return hashlib.sha256(str(code or "").strip().encode("utf-8")).hexdigest()


def _normalize_mobile(val: str) -> str:
    digits = re.sub(r"[^0-9]", "", str(val or ""))
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if not re.match(r"^[6-9]\d{9}$", digits):
        raise RegistrationError(400, "Mobile number must be a valid 10-digit Indian mobile number.")
    return digits


def _normalize_email(val: str) -> str:
    em = str(val or "").strip().lower()
    if not EMAIL_RE.match(em) or len(em) > 120:
        raise RegistrationError(400, "Please enter a valid email address.")
    return em


def _validate_password_complexity(pw: str, confirm_pw: str | None = None) -> None:
    if (
        not pw
        or len(pw) < 8
        or re.search(r"\s", pw)
        or not re.search(r"[A-Za-z]", pw)
        or not re.search(r"[0-9]", pw)
        or not re.search(r"[^A-Za-z0-9\s]", pw)
    ):
        raise RegistrationError(
            400,
            "Password must be at least 8 characters (no spaces) and include letters, numbers, and a special character.",
        )
    if confirm_pw is not None and pw != confirm_pw:
        raise RegistrationError(400, "Password and Confirm Password do not match.")


def _check_rate_limit(conn: sqlite3.Connection, bucket: str, ip: str, *, limit: int = 20, window: int = 300) -> None:
    now = int(time.time())
    key = f"{bucket}:{ip or 'local'}"
    row = conn.execute("SELECT hits_json FROM erp_reg_rate_limits WHERE bucket_key=?", (key,)).fetchone()
    hits = []
    if row and row["hits_json"]:
        try:
            hits = [int(t) for t in json.loads(row["hits_json"]) if now - int(t) < window]
        except Exception:
            hits = []
    if len(hits) >= limit:
        raise RegistrationError(429, "Too many registration requests from this address. Please try again later.")
    hits.append(now)
    conn.execute(
        """INSERT INTO erp_reg_rate_limits (bucket_key, hits_json, updated_at)
           VALUES (?, ?, ?)
           ON CONFLICT(bucket_key) DO UPDATE SET hits_json=excluded.hits_json, updated_at=excluded.updated_at""",
        (key, json.dumps(hits[-60:]), now),
    )


def _max_active_principals(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT value FROM settings WHERE key='max_active_principals'").fetchone()
    try:
        return max(1, int(row["value"])) if row else 3
    except Exception:
        return 3


def _active_principal_count(conn: sqlite3.Connection) -> int:
    return int(conn.execute("SELECT COUNT(*) FROM users WHERE role='principal' AND active=1").fetchone()[0] or 0)


def _school_display_name(conn: sqlite3.Connection) -> str:
    row = conn.execute("SELECT value FROM settings WHERE key='school_name'").fetchone()
    base = str(row["value"]).strip() if row and row["value"] else "Fuleswari Girls HS School"
    if "sivasagar" not in base.lower():
        return f"{base}, Sivasagar, Assam"
    return base


def _sanitize_request_row(row: sqlite3.Row | dict, *, include_staff_hint: bool = False) -> dict:
    d = dict(row)
    d.pop("password_hash", None)
    d["status_label"] = STATUS_LABELS.get(d.get("status", ""), d.get("status", ""))
    try:
        d["assigned_office_roles"] = json.loads(d.get("assigned_office_roles_json") or "[]")
    except Exception:
        d["assigned_office_roles"] = []
    d.pop("assigned_office_roles_json", None)
    try:
        d["shiksha_verified"] = json.loads(d.get("shiksha_verified_json") or "{}")
    except Exception:
        d["shiksha_verified"] = {}
    d.pop("shiksha_verified_json", None)
    if include_staff_hint and d.get("staff_profile_id"):
        # caller attaches details if needed
        pass
    return d


def _record_history(
    conn: sqlite3.Connection,
    registration_id: int,
    action: str,
    *,
    actor_username: str = "applicant",
    actor_role: str = "public",
    notes: str = "",
    snapshot: dict | None = None,
) -> None:
    snap = dict(snapshot or {})
    snap.pop("password_hash", None)
    conn.execute(
        """INSERT INTO erp_registration_history
           (registration_id, action, actor_username, actor_role, notes, snapshot_json)
           VALUES (?,?,?,?,?,?)""",
        (int(registration_id), action, actor_username, actor_role, notes, json.dumps(snap, default=str)[:4000]),
    )


def _check_duplicates(
    conn: sqlite3.Connection,
    *,
    username: str,
    employee_id: str,
    email: str,
    mobile: str,
    exclude_reg_id: int | None = None,
) -> None:
    if conn.execute("SELECT 1 FROM users WHERE lower(username)=lower(?)", (username,)).fetchone():
        raise RegistrationError(409, f"Username '{username}' is already registered.")
    if conn.execute("SELECT 1 FROM users WHERE lower(COALESCE(email,''))=lower(?)", (email,)).fetchone():
        raise RegistrationError(409, "An active user account with this email address already exists.")

    ex_clause = "AND id != ?" if exclude_reg_id else ""
    args_base = (exclude_reg_id,) if exclude_reg_id else ()

    dup_u = conn.execute(
        f"SELECT request_id FROM erp_registration_requests WHERE lower(username)=lower(?) AND status != 'REJECTED' {ex_clause}",
        (username, *args_base),
    ).fetchone()
    if dup_u:
        raise RegistrationError(409, f"Username '{username}' is already in an active registration request ({dup_u['request_id']}).")

    if employee_id:
        dup_e = conn.execute(
            f"SELECT request_id FROM erp_registration_requests WHERE lower(employee_id)=lower(?) AND employee_id != '' AND status != 'REJECTED' {ex_clause}",
            (employee_id, *args_base),
        ).fetchone()
        if dup_e:
            raise RegistrationError(409, f"Employee ID '{employee_id}' already has an existing registration request ({dup_e['request_id']}).")
        active_emp_user = conn.execute(
            """SELECT u.username
               FROM users u
               JOIN erp_staff_profiles s ON s.teacher_id = u.teacher_id
               WHERE lower(s.employee_code)=lower(?) AND u.active=1""",
            (employee_id,),
        ).fetchone()
        if active_emp_user:
            raise RegistrationError(409, f"Employee ID '{employee_id}' is already linked to active user '{active_emp_user['username']}'.")

    dup_em = conn.execute(
        f"SELECT request_id FROM erp_registration_requests WHERE lower(email)=lower(?) AND status != 'REJECTED' {ex_clause}",
        (email, *args_base),
    ).fetchone()
    if dup_em:
        raise RegistrationError(409, f"Email address is already associated with registration request ({dup_em['request_id']}).")

    dup_mob = conn.execute(
        f"SELECT request_id FROM erp_registration_requests WHERE mobile=? AND status != 'REJECTED' {ex_clause}",
        (mobile, *args_base),
    ).fetchone()
    if dup_mob:
        raise RegistrationError(409, f"Mobile number is already associated with registration request ({dup_mob['request_id']}).")


def _find_active_staff_by_employee_id(conn: sqlite3.Connection, employee_id: str) -> sqlite3.Row | None:
    """Resolve active school staff profile using exact, compact, or zero-padded numeric EMP matching."""
    raw = str(employee_id or "").strip()
    if not raw:
        return None
    cols = "id, employee_code, teacher_id, full_name, staff_category"
    row = conn.execute(
        f"SELECT {cols} FROM erp_staff_profiles WHERE lower(employee_code)=lower(?) AND is_archived=0",
        (raw,),
    ).fetchone()
    if row:
        return row
    compact = re.sub(r"[\s_-]+", "", raw).lower()
    if compact:
        row = conn.execute(
            f"""SELECT {cols} FROM erp_staff_profiles
                WHERE replace(replace(replace(lower(employee_code), '-', ''), '_', ''), ' ', '') = ?
                  AND is_archived=0""",
            (compact,),
        ).fetchone()
        if row:
            return row
    m = re.match(r"^(?:emp[\s_-]*)?0*(\d{1,6})$", raw, re.IGNORECASE)
    if m:
        num = int(m.group(1))
        for cand in (f"EMP-{num:04d}", f"EMP-{num:03d}", f"EMP-{num}"):
            row = conn.execute(
                f"SELECT {cols} FROM erp_staff_profiles WHERE lower(employee_code)=lower(?) AND is_archived=0",
                (cand,),
            ).fetchone()
            if row:
                return row
    return None


def _validate_role_requirements(
    conn: sqlite3.Connection,
    *,
    requested_role: str,
    employee_id: str,
    department_subject: str,
    invitation_code: str,
    existing_invitation_id: int | None = None,
) -> dict:
    """Validate role-specific institutional requirements for Principal, Office, or Teacher."""
    if requested_role not in ALLOWED_REG_ROLES:
        raise RegistrationError(403, "Public registration is permitted only for Principal, Office, or Teacher roles.")

    staff = _find_active_staff_by_employee_id(conn, employee_id)
    canonical_emp_id = staff["employee_code"] if staff else employee_id

    inv_id = existing_invitation_id
    if requested_role == "principal":
        active_p = _active_principal_count(conn)
        limit_p = _max_active_principals(conn)
        if active_p >= limit_p:
            raise RegistrationError(403, f"Maximum active Principal account limit ({limit_p}) reached under school policy.")
        if not inv_id:
            code = str(invitation_code or "").strip()
            if not code:
                raise RegistrationError(400, "Principal registration requires a valid administrator-issued invitation code.")
            inv = conn.execute(
                "SELECT * FROM erp_principal_invitations WHERE code_hash=? AND is_active=1",
                (_hash_invite(code),),
            ).fetchone()
            if not inv or int(inv["expires_at"]) < int(time.time()) or int(inv["uses_count"]) >= int(inv["max_uses"]):
                raise RegistrationError(403, "Invalid or expired Principal invitation code.")
            intended = inv["intended_employee_id"].strip().lower()
            if intended and intended not in (employee_id.lower(), canonical_emp_id.lower()):
                raise RegistrationError(403, "This Principal invitation code was issued for a different Employee ID.")
            inv_id = inv["id"]

    if requested_role == "teacher":
        if not department_subject:
            raise RegistrationError(400, "Department / Subject is required for Teacher registration.")
        if not employee_id:
            st = shiksha.get_integration_status(conn)
            if st["connected"]:
                raise RegistrationError(
                    400,
                    "Retrieve and verify your Employee ID from the Shiksha Portal before submitting.",
                )
            return {
                "invitation_id": inv_id,
                "staff_profile_id": None,
                "teacher_id": None,
                "employee_verified": 0,
                "employee_verification_status": "PENDING_ADMIN_VERIFICATION",
                "employee_verification_source": "NONE",
                "canonical_employee_id": "",
            }
        if not staff:
            raise RegistrationError(
                400,
                f"Employee ID '{employee_id}' was not found in active school staff records. "
                "Enter your assigned school staff code (e.g. EMP-0001 to EMP-0033 — check Staff & Service Records).",
            )
        if staff["teacher_id"]:
            existing_user = conn.execute(
                "SELECT username FROM users WHERE teacher_id=? AND active=1",
                (staff["teacher_id"],),
            ).fetchone()
            if existing_user:
                raise RegistrationError(409, f"Staff record '{canonical_emp_id}' is already linked to active user '{existing_user['username']}'.")

    return {
        "invitation_id": inv_id,
        "staff_profile_id": staff["id"] if staff else None,
        "teacher_id": staff["teacher_id"] if staff else None,
        "employee_verified": 1 if staff else 0,
        "employee_verification_status": "DIRECTORY_MATCHED" if staff else "PENDING_ADMIN_VERIFICATION",
        "employee_verification_source": "STAFF_DIRECTORY" if staff else "NONE",
        "canonical_employee_id": canonical_emp_id,
    }


def create_principal_invitation(conn: sqlite3.Connection, data: dict, actor: dict, *, ip: str = "") -> dict:
    """Issue a time-limited SHA-256 hashed invitation code for Principal registration (Super Admin only)."""
    ensure_registration_schema(conn)
    if (actor or {}).get("role") != "super_admin":
        raise RegistrationError(403, "Only the Super Administrator can issue Principal invitation codes.")
    intended_name = str(data.get("intended_name") or "").strip()[:120]
    intended_emp = str(data.get("intended_employee_id") or "").strip()[:40]
    max_uses = max(1, min(5, int(data.get("max_uses") or 1)))
    valid_days = max(1, min(30, int(data.get("valid_days") or 7)))
    raw_code = str(data.get("custom_code") or "").strip().upper()
    if raw_code:
        if len(raw_code) < 8 or re.search(r"\s", raw_code):
            raise RegistrationError(400, "Custom invitation code must be at least 8 characters with no spaces.")
    else:
        raw_code = f"PRIN-{secrets.token_hex(4).upper()}"
    code_hint = f"{raw_code[:5]}***{raw_code[-4:]}"
    expires_at = int(time.time()) + valid_days * 86400
    cur = conn.execute(
        """INSERT INTO erp_principal_invitations
           (code_hash, code_hint, intended_name, intended_employee_id, max_uses, expires_at, is_active, created_by)
           VALUES (?,?,?,?,?,?,1,?)""",
        (_hash_invite(raw_code), code_hint, intended_name, intended_emp, max_uses, expires_at, actor.get("username", "")),
    )
    iid = cur.lastrowid
    ef.log_audit(
        conn,
        user=actor,
        module_code="security",
        action="PRINCIPAL_INVITE_CREATE",
        entity_type="erp_principal_invitations",
        entity_id=str(iid),
        summary=f"Issued Principal registration invitation {code_hint} for {intended_name or 'Principal candidate'}",
        ip=ip,
    )
    conn.commit()
    return {
        "id": iid,
        "invitation_code": raw_code,
        "code_hint": code_hint,
        "intended_name": intended_name,
        "intended_employee_id": intended_emp,
        "expires_at": expires_at,
        "max_uses": max_uses,
    }


def list_principal_invitations(conn: sqlite3.Connection) -> list[dict]:
    ensure_registration_schema(conn)
    rows = conn.execute(
        "SELECT id, code_hint, intended_name, intended_employee_id, max_uses, uses_count, expires_at, is_active, created_by, created_at FROM erp_principal_invitations ORDER BY id DESC LIMIT 40"
    ).fetchall()
    return [dict(r) for r in rows]


def _next_request_id(conn: sqlite3.Connection) -> str:
    yr = datetime.date.today().strftime("%Y")
    seq = int(conn.execute("SELECT COUNT(*) FROM erp_registration_requests").fetchone()[0] or 0) + 1
    while True:
        cand = f"REG-{yr}-{seq:04d}"
        if not conn.execute("SELECT 1 FROM erp_registration_requests WHERE request_id=?", (cand,)).fetchone():
            return cand
        seq += 1


def submit_registration_request(conn: sqlite3.Connection, data: dict, *, ip: str = "") -> dict:
    """Validate and submit a Principal, Office, or Teacher registration request as Pending Approval."""
    ensure_registration_schema(conn)
    _check_rate_limit(conn, "submit", ip, limit=20, window=300)

    if data.get("assigned_office_roles") or data.get("office_roles") or data.get("permissions"):
        raise RegistrationError(403, "Applicants cannot self-assign privileged roles or permissions.")
    if data.get("employee_verified") in (True, 1, "1", "true") and not data.get("shiksha_verification_token"):
        raise RegistrationError(403, "Employee ID verification status is controlled exclusively by the server.")
    if str(data.get("employee_verification_source") or "").upper() == "SHIKSHA_PORTAL" and not data.get("shiksha_verification_token"):
        raise RegistrationError(403, "Shiksha Portal verification requires a valid server-issued verification token.")

    requested_role = str(data.get("requested_role") or "").strip().lower()
    full_name = str(data.get("full_name") or "").strip()
    dob = str(data.get("dob") or "").strip()
    gender = str(data.get("gender") or "").strip().upper()
    if gender not in GENDERS:
        raise RegistrationError(400, "Invalid gender selection.")
    mobile = _normalize_mobile(data.get("mobile") or "")
    email = _normalize_email(data.get("email") or "")
    address = str(data.get("address") or "").strip()[:300]
    employee_id = str(data.get("employee_id") or "").strip()
    shiksha_token = str(data.get("shiksha_verification_token") or "").strip()
    verification_mode = str(data.get("verification_mode") or "").strip().upper()
    designation = str(data.get("designation") or "").strip()
    dept_subject = str(data.get("department_subject") or "").strip()
    doj = str(data.get("date_of_joining") or "").strip()
    emp_status = str(data.get("employment_status") or "REGULAR").strip().upper()
    if emp_status not in EMPLOYMENT_STATUSES:
        raise RegistrationError(400, "Invalid employment status.")
    username = str(data.get("username") or "").strip()
    password = str(data.get("password") or "")
    confirm_pw = str(data.get("confirm_password") if "confirm_password" in data else password)
    decl = data.get("declaration_accepted") in (True, 1, "1", "true", "on")
    has_priv_key = "privacy_consent_accepted" in data
    priv_ok = data.get("privacy_consent_accepted") in (True, 1, "1", "true", "on")
    if has_priv_key and not priv_ok:
        raise RegistrationError(400, "Please confirm that you have read the Privacy Policy and consent to registration processing.")

    if not full_name or len(full_name) < 2:
        raise RegistrationError(400, "Full Name is required.")
    allow_pending_fallback = (
        requested_role == "teacher"
        and verification_mode == "ADMIN_FALLBACK"
        and not employee_id
        and not shiksha_token
    )
    if not employee_id and not shiksha_token and not allow_pending_fallback:
        raise RegistrationError(400, "Valid Employee ID is required.")
    if not designation:
        raise RegistrationError(400, "Designation is required.")
    if not USERNAME_RE.match(username):
        raise RegistrationError(400, "Preferred username must be 3–32 characters (letters, numbers, _, ., -).")
    _validate_password_complexity(password, confirm_pw)
    if not decl:
        raise RegistrationError(400, "You must confirm the declaration before submitting.")

    shiksha_verified = None
    if shiksha_token:
        try:
            shiksha_verified = shiksha.verify_verification_token(conn, shiksha_token)
        except shiksha.ShikshaIntegrationError as exc:
            raise RegistrationError(exc.status, exc.message)
        tok_emp = str(shiksha_verified.get("employee_id") or "").strip()
        if employee_id and employee_id.lower() != tok_emp.lower():
            raise RegistrationError(403, "Employee ID cannot be modified after Shiksha Portal verification.")
        employee_id = tok_emp
        from . import teacher_identity as ti
        tok_name = str(shiksha_verified.get("official_name") or "").strip()
        if tok_name and ti._norm_name(full_name) != ti._norm_name(tok_name):
            raise RegistrationError(
                409,
                f"Official teacher name mismatch: Shiksha Portal verified '{tok_name}' for {employee_id}.",
            )

    if shiksha_verified and requested_role == "teacher":
        if not dept_subject:
            raise RegistrationError(400, "Department / Subject is required for Teacher registration.")
        staff = _find_active_staff_by_employee_id(conn, employee_id)
        if staff and staff["teacher_id"]:
            existing_user = conn.execute(
                "SELECT username FROM users WHERE teacher_id=? AND active=1",
                (staff["teacher_id"],),
            ).fetchone()
            if existing_user:
                raise RegistrationError(409, f"Staff record '{staff['employee_code']}' is already linked to active user '{existing_user['username']}'.")
        canonical_emp = staff["employee_code"] if staff else employee_id
        role_meta = {
            "invitation_id": None,
            "staff_profile_id": staff["id"] if staff else None,
            "teacher_id": staff["teacher_id"] if staff else None,
            "employee_verified": 1,
            "employee_verification_status": "SHIKSHA_VERIFIED",
            "employee_verification_source": "SHIKSHA_PORTAL",
            "canonical_employee_id": canonical_emp,
        }
    else:
        role_meta = _validate_role_requirements(
            conn,
            requested_role=requested_role,
            employee_id=employee_id,
            department_subject=dept_subject,
            invitation_code=str(data.get("invitation_code") or ""),
        )
    employee_id = role_meta["canonical_employee_id"]
    if not allow_pending_fallback and len(employee_id) < 3:
        raise RegistrationError(400, "Valid Employee ID is required.")
    _check_duplicates(conn, username=username, employee_id=employee_id, email=email, mobile=mobile)

    req_id = _next_request_id(conn)
    school_name = _school_display_name(conn)
    pw_hash = dbm.hash_password(password)

    cur = conn.execute(
        """INSERT INTO erp_registration_requests
           (request_id, full_name, dob, gender, mobile, email, address, employee_id, designation,
            department_subject, date_of_joining, employment_status, school_name, requested_role,
            username, password_hash, declaration_accepted, invitation_id, staff_profile_id,
            teacher_id, employee_verified, employee_verification_status, employee_verification_source,
            shiksha_lookup_id, shiksha_verified_json, status, submitted_ip)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?,?,?,?,?,?,?,?,'PENDING_APPROVAL',?)""",
        (
            req_id,
            full_name,
            dob,
            gender,
            mobile,
            email,
            address,
            employee_id,
            designation,
            dept_subject,
            doj,
            emp_status,
            school_name,
            requested_role,
            username,
            pw_hash,
            role_meta["invitation_id"],
            role_meta["staff_profile_id"],
            role_meta["teacher_id"],
            role_meta["employee_verified"],
            role_meta.get("employee_verification_status", "PENDING_ADMIN_VERIFICATION"),
            role_meta.get("employee_verification_source", "NONE"),
            shiksha_verified["lookup_id"] if shiksha_verified else None,
            json.dumps(shiksha_verified or {}, default=str),
            ip,
        ),
    )
    pk = cur.lastrowid
    if shiksha_verified:
        conn.execute(
            "UPDATE erp_shiksha_verifications SET status='CONSUMED', consumed_at=CURRENT_TIMESTAMP WHERE id=?",
            (shiksha_verified["lookup_id"],),
        )
    if role_meta["invitation_id"]:
        conn.execute(
            "UPDATE erp_principal_invitations SET uses_count = uses_count + 1 WHERE id=?",
            (role_meta["invitation_id"],),
        )
    row = conn.execute("SELECT * FROM erp_registration_requests WHERE id=?", (pk,)).fetchone()
    clean = _sanitize_request_row(row)
    if priv_ok:
        from . import compliance as comp
        comp.record_consent(
            conn,
            subject_type="REGISTRATION",
            subject_ref=req_id,
            purpose_code="REGISTRATION_PROCESSING",
            purpose_label="Self-Registration Verification & Account Provisioning",
            consent_text=str(data.get("privacy_consent_text") or "I have read the Privacy Policy and understand how my personal information will be collected and used for account verification and registration."),
            accepted=True,
            consent_version=str(data.get("privacy_consent_version") or comp.CONSENT_VERSION),
            ip=ip,
        )
    _record_history(
        conn,
        pk,
        "SUBMITTED",
        actor_username=username,
        actor_role="applicant",
        notes=f"Submitted {requested_role} registration request",
        snapshot=clean,
    )
    ef.log_audit(
        conn,
        actor_username=username,
        actor_role="applicant",
        module_code="security",
        action="REG_SUBMIT",
        entity_type="erp_registration_requests",
        entity_id=req_id,
        summary=f"Submitted {requested_role} registration {req_id} for {full_name} ({employee_id})",
        after={"request_id": req_id, "requested_role": requested_role, "employee_id": employee_id, "status": "PENDING_APPROVAL"},
        ip=ip,
    )
    conn.commit()
    return {
        "ok": True,
        "request_id": req_id,
        "status": "PENDING_APPROVAL",
        "status_label": STATUS_LABELS["PENDING_APPROVAL"],
        "message": CONFIRMATION_MSG,
    }


def _find_applicant_request(conn: sqlite3.Connection, request_id: str, contact: str) -> sqlite3.Row:
    rid = str(request_id or "").strip()
    cnt = str(contact or "").strip()
    if not rid or not cnt:
        raise RegistrationError(400, "Registration Request ID and registered Mobile Number or Email are required.")
    row = conn.execute("SELECT * FROM erp_registration_requests WHERE lower(request_id)=lower(?)", (rid,)).fetchone()
    if not row:
        raise RegistrationError(404, "No matching registration request found.")
    matched = False
    if "@" in cnt:
        matched = cnt.lower() == str(row["email"] or "").lower()
    else:
        digits = re.sub(r"[^0-9]", "", cnt)
        if len(digits) == 12 and digits.startswith("91"):
            digits = digits[2:]
        matched = bool(digits) and digits == str(row["mobile"] or "")
    if not matched:
        raise RegistrationError(404, "No matching registration request found.")
    return row


def check_registration_status(conn: sqlite3.Connection, data: dict, *, ip: str = "") -> dict:
    """Return non-PII status tracking summary for a matching Request ID + registered Mobile/Email."""
    ensure_registration_schema(conn)
    _check_rate_limit(conn, "status", ip, limit=40, window=300)
    contact = data.get("contact") or data.get("mobile") or data.get("email") or ""
    row = _find_applicant_request(conn, data.get("request_id") or "", contact)
    st = row["status"]
    out = {
        "ok": True,
        "request_id": row["request_id"],
        "requested_role": row["requested_role"],
        "status": st,
        "status_label": STATUS_LABELS.get(st, st),
        "submitted_at": row["created_at"],
        "reviewed_at": row["reviewed_at"] or "",
        "can_correct": st == "CORRECTION_REQUIRED",
        "rejection_reason": row["rejection_reason"] if st == "REJECTED" else "",
        "correction_notes": row["correction_notes"] if st == "CORRECTION_REQUIRED" else "",
    }
    return out


def resubmit_corrected_registration(conn: sqlite3.Connection, data: dict, *, ip: str = "") -> dict:
    """Allow an applicant with CORRECTION_REQUIRED status to update and resubmit while retaining history."""
    ensure_registration_schema(conn)
    _check_rate_limit(conn, "correct", ip, limit=15, window=300)
    contact = data.get("verify_contact") or data.get("contact") or data.get("mobile") or data.get("email") or ""
    row = _find_applicant_request(conn, data.get("request_id") or "", contact)
    if row["status"] != "CORRECTION_REQUIRED":
        raise RegistrationError(400, "This registration request is not open for applicant corrections.")

    prev_snap = _sanitize_request_row(row)
    full_name = str(data.get("full_name") or row["full_name"]).strip()
    dob = str(data.get("dob") if "dob" in data else row["dob"]).strip()
    gender = str(data.get("gender") if "gender" in data else row["gender"]).strip().upper()
    if gender not in GENDERS:
        raise RegistrationError(400, "Invalid gender selection.")
    mobile = _normalize_mobile(data.get("mobile") or row["mobile"])
    email = _normalize_email(data.get("email") or row["email"])
    address = str(data.get("address") if "address" in data else row["address"]).strip()[:300]
    if row["employee_verification_source"] == "SHIKSHA_PORTAL" and "employee_id" in data and str(data["employee_id"] or "").strip().lower() != str(row["employee_id"] or "").strip().lower():
        raise RegistrationError(403, "Shiksha Portal verified Employee ID cannot be manually changed.")
    employee_id = str(data.get("employee_id") if "employee_id" in data else row["employee_id"]).strip()
    designation = str(data.get("designation") or row["designation"]).strip()
    dept_subject = str(data.get("department_subject") if "department_subject" in data else row["department_subject"]).strip()
    emp_status = str(data.get("employment_status") or row["employment_status"]).strip().upper()
    if emp_status not in EMPLOYMENT_STATUSES:
        raise RegistrationError(400, "Invalid employment status.")
    username = str(data.get("username") or row["username"]).strip()
    if not USERNAME_RE.match(username):
        raise RegistrationError(400, "Preferred username must be 3–32 characters.")

    pw_hash = row["password_hash"]
    if str(data.get("password") or ""):
        _validate_password_complexity(str(data.get("password")), str(data.get("confirm_password") or ""))
        pw_hash = dbm.hash_password(str(data.get("password")))

    allow_pending_fallback = (
        row["requested_role"] == "teacher"
        and row["employee_verification_status"] == "PENDING_ADMIN_VERIFICATION"
        and not employee_id
    )
    if not employee_id and not allow_pending_fallback:
        raise RegistrationError(400, "Valid Employee ID is required.")
    role_meta = _validate_role_requirements(
        conn,
        requested_role=row["requested_role"],
        employee_id=employee_id,
        department_subject=dept_subject,
        invitation_code=str(data.get("invitation_code") or ""),
        existing_invitation_id=row["invitation_id"],
    )
    employee_id = role_meta["canonical_employee_id"]
    if not allow_pending_fallback and len(employee_id) < 3:
        raise RegistrationError(400, "Valid Employee ID is required.")
    _check_duplicates(
        conn,
        username=username,
        employee_id=employee_id,
        email=email,
        mobile=mobile,
        exclude_reg_id=row["id"],
    )

    conn.execute(
        """UPDATE erp_registration_requests
           SET full_name=?, dob=?, gender=?, mobile=?, email=?, address=?, employee_id=?,
               designation=?, department_subject=?, employment_status=?, username=?, password_hash=?,
               staff_profile_id=?, teacher_id=?, employee_verified=?, status='PENDING_APPROVAL',
               correction_notes='', updated_at=CURRENT_TIMESTAMP
           WHERE id=?""",
        (
            full_name,
            dob,
            gender,
            mobile,
            email,
            address,
            employee_id,
            designation,
            dept_subject,
            emp_status,
            username,
            pw_hash,
            role_meta["staff_profile_id"],
            role_meta["teacher_id"],
            role_meta["employee_verified"],
            row["id"],
        ),
    )
    updated = _sanitize_request_row(conn.execute("SELECT * FROM erp_registration_requests WHERE id=?", (row["id"],)).fetchone())
    _record_history(
        conn,
        row["id"],
        "RESUBMITTED",
        actor_username=username,
        actor_role="applicant",
        notes="Applicant submitted requested corrections",
        snapshot={"before": prev_snap, "after": updated},
    )
    ef.log_audit(
        conn,
        actor_username=username,
        actor_role="applicant",
        module_code="security",
        action="REG_RESUBMIT",
        entity_type="erp_registration_requests",
        entity_id=row["request_id"],
        summary=f"Corrected & resubmitted registration {row['request_id']}",
        ip=ip,
    )
    conn.commit()
    return {
        "ok": True,
        "request_id": row["request_id"],
        "status": "PENDING_APPROVAL",
        "status_label": STATUS_LABELS["PENDING_APPROVAL"],
        "message": "Your corrected registration details have been resubmitted for verification.",
    }


def list_unlinked_staff_candidates(conn: sqlite3.Connection) -> list[dict]:
    """List active school staff profiles alongside existing user links for Admin fallback verification."""
    ensure_registration_schema(conn)
    rows = conn.execute(
        """SELECT s.id, s.employee_code, s.teacher_id, s.full_name, s.staff_category,
                  s.designation, s.department, s.specialization_subject,
                  COALESCE(t.name, s.full_name) AS official_name,
                  u.id AS linked_user_id, u.username AS linked_username
           FROM erp_staff_profiles s
           LEFT JOIN teachers t ON t.id = s.teacher_id
           LEFT JOIN users u ON u.teacher_id = s.teacher_id AND u.active = 1
           WHERE s.is_archived = 0
           ORDER BY (CASE WHEN u.id IS NULL THEN 0 ELSE 1 END), s.employee_code ASC"""
    ).fetchall()
    return [dict(r) for r in rows]


def list_registration_requests(
    conn: sqlite3.Connection,
    *,
    status: str | None = None,
    role: str | None = None,
    q: str | None = None,
) -> list[dict]:
    ensure_registration_schema(conn)
    where = ["1=1"]
    args: list = []
    if status and str(status).upper() != "ALL":
        where.append("r.status = ?")
        args.append(str(status).upper())
    if role and str(role).lower() != "all":
        where.append("r.requested_role = ?")
        args.append(str(role).lower())
    if q and str(q).strip():
        like = f"%{str(q).strip()}%"
        where.append("(r.request_id LIKE ? OR r.full_name LIKE ? OR r.employee_id LIKE ? OR r.username LIKE ? OR r.mobile LIKE ?)")
        args.extend([like, like, like, like, like])

    rows = conn.execute(
        f"""SELECT r.*, u.active AS activated_user_active
            FROM erp_registration_requests r
            LEFT JOIN users u ON u.id = r.activated_user_id
            WHERE {' AND '.join(where)}
            ORDER BY CASE r.status
                WHEN 'PENDING_APPROVAL' THEN 1
                WHEN 'UNDER_VERIFICATION' THEN 2
                WHEN 'CORRECTION_REQUIRED' THEN 3
                WHEN 'APPROVED' THEN 4
                ELSE 5 END, r.id DESC""",
        tuple(args),
    ).fetchall()
    return [_sanitize_request_row(r) for r in rows]


def get_registration_detail(conn: sqlite3.Connection, reg_pk: int) -> dict:
    ensure_registration_schema(conn)
    row = conn.execute(
        """SELECT r.*, u.active AS activated_user_active
           FROM erp_registration_requests r
           LEFT JOIN users u ON u.id = r.activated_user_id
           WHERE r.id=?""",
        (int(reg_pk),),
    ).fetchone()
    if not row:
        raise RegistrationError(404, "Registration request not found.")
    item = _sanitize_request_row(row)
    staff = None
    if row["staff_profile_id"]:
        srow = conn.execute(
            "SELECT id, employee_code, full_name, staff_category, designation, department, specialization_subject, service_status FROM erp_staff_profiles WHERE id=?",
            (row["staff_profile_id"],),
        ).fetchone()
        staff = dict(srow) if srow else None
    hist = [
        dict(h)
        for h in conn.execute(
            "SELECT id, action, actor_username, actor_role, notes, snapshot_json, created_at FROM erp_registration_history WHERE registration_id=? ORDER BY id DESC",
            (int(reg_pk),),
        ).fetchall()
    ]
    return {"request": item, "staff_match": staff, "history": hist}


def mark_under_verification(conn: sqlite3.Connection, reg_pk: int, actor: dict, *, ip: str = "") -> dict:
    ensure_registration_schema(conn)
    row = conn.execute("SELECT * FROM erp_registration_requests WHERE id=?", (int(reg_pk),)).fetchone()
    if not row:
        raise RegistrationError(404, "Registration request not found.")
    if row["status"] not in ("PENDING_APPROVAL", "UNDER_VERIFICATION"):
        raise RegistrationError(400, "Only pending requests can be marked Under Verification.")
    conn.execute(
        "UPDATE erp_registration_requests SET status='UNDER_VERIFICATION', reviewed_by_user_id=?, reviewed_by_username=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
        (actor["id"], actor["username"], row["id"]),
    )
    _record_history(
        conn,
        row["id"],
        "UNDER_VERIFICATION",
        actor_username=actor["username"],
        actor_role=actor["role"],
        notes="Application opened for administrator verification",
    )
    ef.log_audit(
        conn,
        user=actor,
        module_code="security",
        action="REG_VERIFY",
        entity_type="erp_registration_requests",
        entity_id=row["request_id"],
        summary=f"Marked registration {row['request_id']} Under Verification",
        ip=ip,
    )
    conn.commit()
    return _sanitize_request_row(conn.execute("SELECT * FROM erp_registration_requests WHERE id=?", (row["id"],)).fetchone())


def approve_registration(conn: sqlite3.Connection, reg_pk: int, data: dict, actor: dict, *, ip: str = "") -> dict:
    """Verify, assign authorized roles/permissions, activate user account, and record approval."""
    ensure_registration_schema(conn)
    row = conn.execute("SELECT * FROM erp_registration_requests WHERE id=?", (int(reg_pk),)).fetchone()
    if not row:
        raise RegistrationError(404, "Registration request not found.")
    if row["status"] == "APPROVED":
        raise RegistrationError(400, "This registration request is already approved.")
    if row["status"] == "REJECTED":
        raise RegistrationError(400, "Rejected registration requests cannot be approved.")

    role = row["requested_role"]
    if role == "principal" and actor.get("role") != "super_admin":
        raise RegistrationError(403, "Only a Super Administrator can approve a Principal registration.")
    if data.get("verify_employee_id") is False:
        raise RegistrationError(400, "Employee ID verification confirmation is required before approval.")
    if data.get("requested_role") and str(data["requested_role"]).strip().lower() != role:
        raise RegistrationError(403, "Cannot escalate or alter the applicant's requested role during approval.")

    if role == "principal":
        active_p = _active_principal_count(conn)
        limit_p = _max_active_principals(conn)
        if active_p >= limit_p:
            raise RegistrationError(409, f"Cannot approve: active Principal limit ({limit_p}) already reached.")

    if conn.execute("SELECT 1 FROM users WHERE lower(username)=lower(?)", (row["username"],)).fetchone():
        raise RegistrationError(409, f"Cannot activate: username '{row['username']}' already exists in users.")

    assigned_emp_input = str(data.get("assign_employee_id") or "").strip()
    if assigned_emp_input and row["employee_verification_source"] == "SHIKSHA_PORTAL" and assigned_emp_input.lower() != str(row["employee_id"] or "").lower():
        raise RegistrationError(403, "Shiksha Portal verified Employee ID cannot be overridden during approval.")
    effective_emp_id = assigned_emp_input or str(row["employee_id"] or "").strip()
    staff_match = _find_active_staff_by_employee_id(conn, effective_emp_id)
    teacher_id = (staff_match["teacher_id"] if staff_match else None) or row["teacher_id"]
    if role == "teacher" and not staff_match:
        raise RegistrationError(
            400,
            "Teacher approval requires verifying and linking an active school Employee ID in Staff Records.",
        )
    if staff_match:
        dup_emp = conn.execute(
            "SELECT request_id FROM erp_registration_requests WHERE lower(employee_id)=lower(?) AND status='APPROVED' AND id != ?",
            (staff_match["employee_code"], row["id"]),
        ).fetchone()
        if dup_emp:
            raise RegistrationError(409, f"Employee ID '{staff_match['employee_code']}' is already approved under registration '{dup_emp['request_id']}'.")
    if teacher_id and conn.execute("SELECT 1 FROM users WHERE teacher_id=?", (teacher_id,)).fetchone():
        raise RegistrationError(409, "Staff member's teacher profile is already linked to another user account.")

    canonical_name = row["full_name"]
    if role == "teacher" and staff_match:
        from . import teacher_identity as ti
        t_row = conn.execute("SELECT id, name FROM teachers WHERE id=?", (teacher_id,)).fetchone() if teacher_id else None
        official = str((t_row["name"] if t_row else staff_match["full_name"]) or "").strip()
        if official:
            if ti._norm_name(row["full_name"]) != ti._norm_name(official) and not data.get("confirm_name_mismatch"):
                raise RegistrationError(
                    409,
                    f"Name/Employee ID mismatch: Employee ID '{staff_match['employee_code']}' belongs to official staff '{official}', "
                    f"whereas the applicant entered '{row['full_name']}'. Verify identity or confirm override before approval.",
                )
            canonical_name = official

    office_roles: list[str] = []
    if role == "office":
        if "office_roles" in data and data["office_roles"] is not None:
            raw_roles = [str(x).strip() for x in (data["office_roles"] or []) if str(x).strip()]
        else:
            raw_roles = ["office"]
        for rc in raw_roles:
            if rc not in ef.OFFICE_PORTAL_ROLES:
                raise RegistrationError(400, f"Invalid Office specialized role: {rc}")
            if rc == "super_admin" and actor.get("role") != "super_admin":
                raise RegistrationError(403, "Only Super Administrator can grant Super Administrator Office access.")
            if rc not in office_roles:
                office_roles.append(rc)

    cur = conn.execute(
        """INSERT INTO users (username, password_hash, role, full_name, teacher_id, active, wing, email)
           VALUES (?,?,?,?,?,1,'all',?)""",
        (row["username"], row["password_hash"], role, canonical_name, teacher_id if role == "teacher" else None, row["email"]),
    )
    new_uid = cur.lastrowid
    if role == "teacher" and staff_match:
        conn.execute("UPDATE erp_staff_profiles SET user_id=? WHERE id=?", (new_uid, staff_match["id"]))
        if teacher_id:
            from . import teacher_identity as ti
            ti.sync_linked_teacher_records(conn, teacher_id=teacher_id, official_name=canonical_name, user_id=new_uid)

    if role == "office":
        ef.set_user_specialized_roles(conn, new_uid, office_roles, actor, ip=ip)

    admin_notes = str(data.get("admin_notes") or "").strip()[:500]
    final_emp_id = staff_match["employee_code"] if staff_match else effective_emp_id
    ver_source = "SHIKSHA_PORTAL" if row["employee_verification_source"] == "SHIKSHA_PORTAL" else "ADMIN_VERIFIED"
    ver_status = "SHIKSHA_VERIFIED" if ver_source == "SHIKSHA_PORTAL" else "ADMIN_VERIFIED"
    conn.execute(
        """UPDATE erp_registration_requests
           SET status='APPROVED', employee_id=?, employee_verified=1,
               employee_verification_status=?, employee_verification_source=?,
               staff_profile_id=COALESCE(?, staff_profile_id),
               teacher_id=COALESCE(?, teacher_id), admin_notes=?, reviewed_by_user_id=?,
               reviewed_by_username=?, reviewed_at=CURRENT_TIMESTAMP, activated_user_id=?,
               assigned_office_roles_json=?, updated_at=CURRENT_TIMESTAMP
           WHERE id=?""",
        (
            final_emp_id,
            ver_status,
            ver_source,
            staff_match["id"] if staff_match else None,
            teacher_id,
            admin_notes,
            actor["id"],
            actor["username"],
            new_uid,
            json.dumps(office_roles),
            row["id"],
        ),
    )

    updated = _sanitize_request_row(conn.execute("SELECT * FROM erp_registration_requests WHERE id=?", (row["id"],)).fetchone())
    _record_history(
        conn,
        row["id"],
        "APPROVED",
        actor_username=actor["username"],
        actor_role=actor["role"],
        notes=admin_notes or f"Approved and activated user '{row['username']}' ({role})",
        snapshot=updated,
    )
    ef.log_audit(
        conn,
        user=actor,
        module_code="security",
        action="REG_APPROVED",
        entity_type="erp_registration_requests",
        entity_id=row["request_id"],
        summary=f"Approved {row['request_id']}: activated user '{row['username']}' ({role})",
        after={"activated_user_id": new_uid, "role": role, "office_roles": office_roles},
        ip=ip,
    )

    # Best-effort institutional notice for audit/configured communication log
    try:
        has_ann = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='erp_announcements'").fetchone()
        if has_ann:
            conn.execute(
                """INSERT INTO erp_announcements
                   (category, audience, priority, language, title, body_text, publish_status, published_by, published_at)
                   VALUES ('GENERAL','STAFF','NORMAL','EN',?,?,'PUBLISHED',?,CURRENT_TIMESTAMP)""",
                (
                    f"Account Activated: {row['full_name']} ({row['request_id']})",
                    f"Registration {row['request_id']} for {row['full_name']} ({role}) has been verified and approved by {actor['username']}.",
                    actor["username"],
                ),
            )
    except Exception:
        pass

    conn.commit()
    return updated


def reject_registration(conn: sqlite3.Connection, reg_pk: int, reason: str, actor: dict, *, ip: str = "") -> dict:
    ensure_registration_schema(conn)
    row = conn.execute("SELECT * FROM erp_registration_requests WHERE id=?", (int(reg_pk),)).fetchone()
    if not row:
        raise RegistrationError(404, "Registration request not found.")
    if row["status"] == "APPROVED":
        raise RegistrationError(400, "Approved accounts must be deactivated rather than rejected.")
    clean_reason = str(reason or "").strip()
    if len(clean_reason) < 3:
        raise RegistrationError(400, "A clear rejection reason is required.")
    conn.execute(
        """UPDATE erp_registration_requests
           SET status='REJECTED', rejection_reason=?, reviewed_by_user_id=?, reviewed_by_username=?,
               reviewed_at=CURRENT_TIMESTAMP, updated_at=CURRENT_TIMESTAMP
           WHERE id=?""",
        (clean_reason[:500], actor["id"], actor["username"], row["id"]),
    )
    updated = _sanitize_request_row(conn.execute("SELECT * FROM erp_registration_requests WHERE id=?", (row["id"],)).fetchone())
    _record_history(
        conn,
        row["id"],
        "REJECTED",
        actor_username=actor["username"],
        actor_role=actor["role"],
        notes=clean_reason[:500],
        snapshot=updated,
    )
    ef.log_audit(
        conn,
        user=actor,
        module_code="security",
        action="REG_REJECTED",
        entity_type="erp_registration_requests",
        entity_id=row["request_id"],
        summary=f"Rejected registration {row['request_id']}: {clean_reason[:120]}",
        ip=ip,
    )
    conn.commit()
    return updated


def request_registration_correction(conn: sqlite3.Connection, reg_pk: int, notes: str, actor: dict, *, ip: str = "") -> dict:
    ensure_registration_schema(conn)
    row = conn.execute("SELECT * FROM erp_registration_requests WHERE id=?", (int(reg_pk),)).fetchone()
    if not row:
        raise RegistrationError(404, "Registration request not found.")
    if row["status"] in ("APPROVED", "REJECTED"):
        raise RegistrationError(400, "Completed registration requests cannot be sent back for correction.")
    clean_notes = str(notes or "").strip()
    if len(clean_notes) < 3:
        raise RegistrationError(400, "Please provide correction instructions for the applicant.")
    conn.execute(
        """UPDATE erp_registration_requests
           SET status='CORRECTION_REQUIRED', correction_notes=?, reviewed_by_user_id=?, reviewed_by_username=?,
               reviewed_at=CURRENT_TIMESTAMP, updated_at=CURRENT_TIMESTAMP
           WHERE id=?""",
        (clean_notes[:500], actor["id"], actor["username"], row["id"]),
    )
    updated = _sanitize_request_row(conn.execute("SELECT * FROM erp_registration_requests WHERE id=?", (row["id"],)).fetchone())
    _record_history(
        conn,
        row["id"],
        "CORRECTION_REQUESTED",
        actor_username=actor["username"],
        actor_role=actor["role"],
        notes=clean_notes[:500],
        snapshot=updated,
    )
    ef.log_audit(
        conn,
        user=actor,
        module_code="security",
        action="REG_CORRECTION_REQUESTED",
        entity_type="erp_registration_requests",
        entity_id=row["request_id"],
        summary=f"Requested corrections on {row['request_id']}",
        ip=ip,
    )
    conn.commit()
    return updated


def deactivate_registered_account(conn: sqlite3.Connection, reg_pk: int, reason: str, actor: dict, *, ip: str = "") -> dict:
    """Deactivate an approved user account and terminate its active sessions."""
    ensure_registration_schema(conn)
    row = conn.execute("SELECT * FROM erp_registration_requests WHERE id=?", (int(reg_pk),)).fetchone()
    if not row or not row["activated_user_id"]:
        raise RegistrationError(404, "No activated user account is linked to this registration request.")
    uid = int(row["activated_user_id"])
    if uid == actor["id"]:
        raise RegistrationError(400, "You cannot deactivate your own active administrator account.")
    note = str(reason or "Account deactivated by administrator").strip()[:300]
    conn.execute("UPDATE users SET active=0 WHERE id=?", (uid,))
    conn.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
    conn.execute(
        "UPDATE erp_registration_requests SET admin_notes=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
        (f"Deactivated: {note}", row["id"]),
    )
    _record_history(
        conn,
        row["id"],
        "DEACTIVATED",
        actor_username=actor["username"],
        actor_role=actor["role"],
        notes=note,
    )
    ef.log_audit(
        conn,
        user=actor,
        module_code="security",
        action="USER_DEACTIVATED",
        entity_type="users",
        entity_id=str(uid),
        summary=f"Deactivated account for registration {row['request_id']}: {note}",
        ip=ip,
    )
    conn.commit()
    return {"ok": True, "activated_user_id": uid, "active": 0}
