"""Central ERP Foundation: 10-Role RBAC matrix, Audit Trail, Login History, Vault & Verified Backups."""

import csv
import datetime
import hashlib
import io
import json
import os
import sqlite3

import database as dbm
import db_health

ERP_ROLES = [
    ("super_admin", "Super Administrator", "Administration", 1, "Technical configuration, system administration and controlled support"),
    ("principal", "Principal", "Administration", 2, "School-wide access, approvals and publication"),
    ("academic", "Academic In-Charge", "Academic", 3, "Academic structure, timetable and examinations"),
    ("office", "Office Staff", "Administration", 4, "Admissions, registers, correspondence and authorised reports"),
    ("teacher", "Teacher", "Academic", 5, "Assigned classes, attendance, marks and academic records"),
    ("pm_poshan", "PM POSHAN", "Operations", 6, "PM POSHAN meal management, daily meal records, beneficiary records, stock registers, fund records and reports."),
    ("librarian", "Librarian", "Operations", 7, "Library catalogue and circulation"),
    ("student", "Student", "Portal", 8, "Own permitted timetable, attendance, results and notices"),
    ("parent", "Parent / Guardian", "Portal", 9, "Permitted information for verified linked child/children"),
    ("auditor", "Auditor / Inspector", "Governance", 10, "Explicitly authorised read-only records and reports"),
]

OFFICE_PORTAL_ROLES = ("office", "super_admin", "pm_poshan", "librarian", "student", "parent", "auditor")

OFFICE_ROLE_UI_META = {
    "super_admin": ("shield", "dashboard"),
    "office": ("briefcase", "dashboard"),
    "pm_poshan": ("meal", "erp-pm-poshan"),
    "librarian": ("book", "erp-library"),
    "student": ("user", "portal-student"),
    "parent": ("users", "portal-parent"),
    "auditor": ("search", "security-settings"),
}

ERP_MODULES = [
    ("dashboard", "School Dashboard"),
    ("school_setup", "School & Academic Sessions"),
    ("students", "Student Admission & Management"),
    ("staff", "Teacher & Staff Management"),
    ("timetable", "Timetable Management"),
    ("attendance", "Student & Staff Attendance"),
    ("academics", "Academic Management"),
    ("exams", "Examination & Results"),
    ("finance", "Finance & Accounts"),
    ("pm_poshan", "PM POSHAN Management"),
    ("office", "School Office Management"),
    ("gunotsav", "Gunotsav Management"),
    ("library", "Library Management"),
    ("communication", "School Communication"),
    ("portals", "Student, Teacher & Parent Portals"),
    ("security", "Security & System Administration"),
    ("backups", "Backups & Recovery"),
    ("audit", "Audit Logs & Compliance"),
]

ERP_ACTIONS = ("view", "create", "edit", "archive", "approve", "publish", "export", "print")

ALL_ACTIONS = list(ERP_ACTIONS)
READ_EXPORT = ["view", "export", "print"]
CRUD_EXP = ["view", "create", "edit", "archive", "export", "print"]
EDIT_EXP = ["view", "create", "edit", "export", "print"]

DEFAULT_ROLE_PERMISSIONS = {
    "super_admin": {m: ALL_ACTIONS for m, _ in ERP_MODULES},
    "principal": {m: ALL_ACTIONS for m, _ in ERP_MODULES},
    "academic": {
        "dashboard": READ_EXPORT,
        "school_setup": READ_EXPORT + ["edit"],
        "students": EDIT_EXP,
        "staff": EDIT_EXP,
        "timetable": CRUD_EXP,
        "attendance": CRUD_EXP + ["approve"],
        "academics": ALL_ACTIONS,
        "exams": ALL_ACTIONS,
        "gunotsav": EDIT_EXP,
        "communication": EDIT_EXP + ["publish"],
        "backups": ["view", "create"],
    },
    "office": {
        "dashboard": ["view"],
        "school_setup": ["view"],
        "students": CRUD_EXP,
        "staff": EDIT_EXP,
        "timetable": READ_EXPORT,
        "attendance": EDIT_EXP,
        "academics": READ_EXPORT,
        "exams": EDIT_EXP,
        "finance": EDIT_EXP,
        "pm_poshan": CRUD_EXP,
        "office": CRUD_EXP + ["publish"],
        "gunotsav": EDIT_EXP,
        "communication": EDIT_EXP,
    },
    "teacher": {
        "dashboard": ["view"],
        "timetable": ["view", "export", "print"],
        "attendance": ["view", "create", "edit", "export"],
        "academics": ["view", "create", "edit", "export"],
        "exams": ["view", "create", "edit", "export"],
        "gunotsav": ["view", "create", "edit"],
        "library": ["view"],
        "communication": ["view"],
        "portals": ["view", "export", "print"],
    },
    "pm_poshan": {
        "dashboard": ["view"],
        "pm_poshan": CRUD_EXP,
        "communication": ["view"],
    },
    "librarian": {
        "dashboard": ["view"],
        "library": CRUD_EXP,
        "communication": ["view"],
    },
    "student": {
        "portals": ["view", "print"],
        "communication": ["view"],
    },
    "parent": {
        "portals": ["view", "print"],
        "communication": ["view"],
    },
    "auditor": {
        "dashboard": READ_EXPORT,
        "school_setup": READ_EXPORT,
        "students": READ_EXPORT,
        "staff": READ_EXPORT,
        "timetable": READ_EXPORT,
        "attendance": READ_EXPORT,
        "academics": READ_EXPORT,
        "exams": READ_EXPORT,
        "finance": READ_EXPORT,
        "pm_poshan": READ_EXPORT,
        "office": READ_EXPORT,
        "gunotsav": READ_EXPORT,
        "library": READ_EXPORT,
        "communication": READ_EXPORT,
        "security": ["view"],
        "backups": ["view"],
        "audit": READ_EXPORT,
    },
}

PROTECTED_ADMIN_PERMS = {
    ("super_admin", "security", "view"),
    ("super_admin", "security", "edit"),
    ("principal", "security", "view"),
    ("principal", "security", "edit"),
}


def vault_dir() -> str:
    return os.path.join(os.path.dirname(os.path.abspath(dbm.DB_PATH)), "vault")


def _table_columns(conn: sqlite3.Connection, table: str) -> set:
    return {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def _migrate_users_table_if_needed(conn: sqlite3.Connection) -> None:
    ddl_row = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='users'").fetchone()
    ddl = (ddl_row[0] if ddl_row else "") or ""
    cols = _table_columns(conn, "users")
    needs_role_expansion = "'super_admin'" not in ddl or "'auditor'" not in ddl
    needs_extra_cols = "last_login_at" not in cols or "mfa_enabled" not in cols

    if not needs_role_expansion and not needs_extra_cols:
        return

    if not needs_role_expansion:
        if "last_login_at" not in cols:
            conn.execute("ALTER TABLE users ADD COLUMN last_login_at TEXT")
        if "mfa_enabled" not in cols:
            conn.execute("ALTER TABLE users ADD COLUMN mfa_enabled INTEGER NOT NULL DEFAULT 0")
        return

    if conn.in_transaction:
        conn.commit()
    conn.execute("PRAGMA foreign_keys = OFF")
    try:
        conn.execute("""
            CREATE TABLE users_erp_new (
                id INTEGER PRIMARY KEY,
                username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK (role IN (
                    'super_admin','principal','academic','office','teacher',
                    'pm_poshan','librarian','student','parent','auditor'
                )),
                full_name TEXT NOT NULL,
                teacher_id INTEGER UNIQUE REFERENCES teachers(id) ON DELETE CASCADE,
                active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                wing TEXT DEFAULT 'all',
                email TEXT,
                last_login_at TEXT,
                mfa_enabled INTEGER NOT NULL DEFAULT 0
            )
        """)
        wing_expr = "COALESCE(wing, 'all')" if "wing" in cols else "'all'"
        email_expr = "email" if "email" in cols else "NULL"
        last_login_expr = "last_login_at" if "last_login_at" in cols else "NULL"
        mfa_expr = "COALESCE(mfa_enabled, 0)" if "mfa_enabled" in cols else "0"
        conn.execute(f"""
            INSERT INTO users_erp_new (
                id, username, password_hash, role, full_name, teacher_id,
                active, created_at, wing, email, last_login_at, mfa_enabled
            )
            SELECT id, username, password_hash, role, full_name, teacher_id,
                   active, created_at, {wing_expr}, {email_expr}, {last_login_expr}, {mfa_expr}
            FROM users
        """)
        conn.execute("DROP TABLE users")
        conn.execute("ALTER TABLE users_erp_new RENAME TO users")
        conn.commit()
    except Exception:
        if conn.in_transaction:
            conn.rollback()
        raise
    finally:
        conn.execute("PRAGMA foreign_keys = ON")

    fk_violations = conn.execute("PRAGMA foreign_key_check").fetchall()
    if fk_violations:
        raise RuntimeError(f"Foreign key check failed after users table migration: {fk_violations}")


def ensure_erp_foundation(conn: sqlite3.Connection) -> None:
    """Apply idempotent migration 003_erp_foundation without altering existing timetable tables."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version TEXT PRIMARY KEY,
            applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)

    _migrate_users_table_if_needed(conn)

    sess_cols = _table_columns(conn, "sessions")
    if "ip_address" not in sess_cols:
        conn.execute("ALTER TABLE sessions ADD COLUMN ip_address TEXT DEFAULT ''")
    if "user_agent" not in sess_cols:
        conn.execute("ALTER TABLE sessions ADD COLUMN user_agent TEXT DEFAULT ''")
    if "created_at" not in sess_cols:
        conn.execute("ALTER TABLE sessions ADD COLUMN created_at TEXT")
    if "selected_office_role" not in sess_cols:
        conn.execute("ALTER TABLE sessions ADD COLUMN selected_office_role TEXT DEFAULT ''")

    conn.executescript("""
        CREATE TABLE IF NOT EXISTS erp_roles (
            role_code TEXT PRIMARY KEY,
            role_label TEXT NOT NULL,
            scope_group TEXT NOT NULL,
            sort_order INTEGER NOT NULL DEFAULT 10,
            description TEXT NOT NULL DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS erp_role_permissions (
            id INTEGER PRIMARY KEY,
            role_code TEXT NOT NULL REFERENCES erp_roles(role_code) ON DELETE CASCADE,
            module_code TEXT NOT NULL,
            action TEXT NOT NULL CHECK (action IN ('view','create','edit','archive','approve','publish','export','print')),
            allowed INTEGER NOT NULL DEFAULT 1,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(role_code, module_code, action)
        );

        CREATE TABLE IF NOT EXISTS erp_audit_logs (
            id INTEGER PRIMARY KEY,
            actor_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            actor_username TEXT NOT NULL DEFAULT 'anonymous',
            actor_role TEXT NOT NULL DEFAULT 'anonymous',
            module_code TEXT NOT NULL,
            action TEXT NOT NULL,
            entity_type TEXT NOT NULL DEFAULT '',
            entity_id TEXT NOT NULL DEFAULT '',
            summary TEXT NOT NULL DEFAULT '',
            before_json TEXT NOT NULL DEFAULT '{}',
            after_json TEXT NOT NULL DEFAULT '{}',
            reason TEXT NOT NULL DEFAULT '',
            ip_address TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'SUCCESS' CHECK (status IN ('SUCCESS','DENIED','FAILED')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE INDEX IF NOT EXISTS idx_erp_audit_created ON erp_audit_logs(created_at DESC, id DESC);
        CREATE INDEX IF NOT EXISTS idx_erp_audit_mod_act ON erp_audit_logs(module_code, action);
        CREATE INDEX IF NOT EXISTS idx_erp_audit_actor ON erp_audit_logs(actor_user_id);

        CREATE TABLE IF NOT EXISTS erp_login_history (
            id INTEGER PRIMARY KEY,
            user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            username TEXT NOT NULL DEFAULT '',
            role TEXT NOT NULL DEFAULT '',
            event_type TEXT NOT NULL CHECK (event_type IN ('LOGIN_SUCCESS','LOGIN_FAILED','LOGOUT','PASSWORD_RESET','UNAUTHORIZED_ACCESS')),
            ip_address TEXT NOT NULL DEFAULT '',
            user_agent TEXT NOT NULL DEFAULT '',
            detail TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE INDEX IF NOT EXISTS idx_erp_login_created ON erp_login_history(created_at DESC, id DESC);

        CREATE TABLE IF NOT EXISTS erp_documents (
            id INTEGER PRIMARY KEY,
            module_code TEXT NOT NULL,
            entity_type TEXT NOT NULL DEFAULT '',
            entity_id TEXT NOT NULL DEFAULT '',
            original_name TEXT NOT NULL,
            stored_rel_path TEXT NOT NULL UNIQUE,
            mime_type TEXT NOT NULL DEFAULT 'application/octet-stream',
            size_bytes INTEGER NOT NULL DEFAULT 0,
            sha256 TEXT NOT NULL DEFAULT '',
            uploaded_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
            is_deleted INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
    """)

    for code, label, group, order, desc in ERP_ROLES:
        conn.execute(
            """INSERT INTO erp_roles (role_code, role_label, scope_group, sort_order, description)
               VALUES (?,?,?,?,?)
               ON CONFLICT(role_code) DO UPDATE SET
                   role_label=excluded.role_label,
                   scope_group=excluded.scope_group,
                   sort_order=excluded.sort_order,
                   description=excluded.description""",
            (code, label, group, order, desc),
        )

    existing_perm_count = conn.execute("SELECT COUNT(*) FROM erp_role_permissions").fetchone()[0]
    if existing_perm_count == 0:
        for role_code, mod_map in DEFAULT_ROLE_PERMISSIONS.items():
            for mod_code, actions in mod_map.items():
                for act in actions:
                    conn.execute(
                        "INSERT OR IGNORE INTO erp_role_permissions (role_code, module_code, action, allowed) VALUES (?,?,?,1)",
                        (role_code, mod_code, act),
                    )
    else:
        for role_code, mod_map in DEFAULT_ROLE_PERMISSIONS.items():
            for mod_code, actions in mod_map.items():
                for act in actions:
                    conn.execute(
                        "INSERT OR IGNORE INTO erp_role_permissions (role_code, module_code, action, allowed) VALUES (?,?,?,1)",
                        (role_code, mod_code, act),
                    )

    conn.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('default_language', 'en')")
    conn.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('portal_brand_title', 'Fuleswari EduPortal')")
    conn.execute(
        "INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)",
        ("003_erp_foundation",),
    )

    if not conn.execute("SELECT 1 FROM schema_migrations WHERE version='012_sec_rbac_enforcement'").fetchone():
        for act in ("create", "edit"):
            conn.execute(
                "INSERT OR IGNORE INTO erp_role_permissions (role_code, module_code, action, allowed) VALUES ('office', 'attendance', ?, 1)",
                (act,),
            )
        conn.execute(
            "INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)",
            ("012_sec_rbac_enforcement",),
        )

    conn.executescript("""
        CREATE TRIGGER IF NOT EXISTS trg_erp_audit_logs_no_delete
        BEFORE DELETE ON erp_audit_logs
        BEGIN
            SELECT RAISE(ABORT, 'Audit logs are immutable: deletion is forbidden.');
        END;

        CREATE TRIGGER IF NOT EXISTS trg_erp_audit_logs_no_update
        BEFORE UPDATE ON erp_audit_logs
        WHEN NOT (
            NEW.actor_user_id IS NULL AND OLD.actor_user_id IS NOT NULL
            AND NEW.id = OLD.id
            AND NEW.actor_username = OLD.actor_username
            AND NEW.actor_role = OLD.actor_role
            AND NEW.module_code = OLD.module_code
            AND NEW.action = OLD.action
            AND NEW.entity_type = OLD.entity_type
            AND NEW.entity_id = OLD.entity_id
            AND NEW.summary = OLD.summary
            AND NEW.before_json = OLD.before_json
            AND NEW.after_json = OLD.after_json
            AND NEW.reason = OLD.reason
            AND NEW.ip_address = OLD.ip_address
            AND NEW.status = OLD.status
            AND NEW.created_at = OLD.created_at
        )
        BEGIN
            SELECT RAISE(ABORT, 'Audit logs are immutable: modification is forbidden.');
        END;

        CREATE TRIGGER IF NOT EXISTS trg_erp_login_history_no_delete
        BEFORE DELETE ON erp_login_history
        BEGIN
            SELECT RAISE(ABORT, 'Login history is immutable: deletion is forbidden.');
        END;

        CREATE TRIGGER IF NOT EXISTS trg_erp_login_history_no_update
        BEFORE UPDATE ON erp_login_history
        WHEN NOT (
            NEW.user_id IS NULL AND OLD.user_id IS NOT NULL
            AND NEW.id = OLD.id
            AND NEW.username = OLD.username
            AND NEW.role = OLD.role
            AND NEW.event_type = OLD.event_type
            AND NEW.ip_address = OLD.ip_address
            AND NEW.user_agent = OLD.user_agent
            AND NEW.detail = OLD.detail
            AND NEW.created_at = OLD.created_at
        )
        BEGIN
            SELECT RAISE(ABORT, 'Login history is immutable: modification is forbidden.');
        END;
    """)
    conn.execute(
        "INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)",
        ("013_sec_audit_immutability",),
    )

    conn.execute("""
        CREATE TABLE IF NOT EXISTS erp_user_specialized_roles (
            id INTEGER PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            role_code TEXT NOT NULL REFERENCES erp_roles(role_code) ON DELETE CASCADE,
            is_active INTEGER NOT NULL DEFAULT 1,
            assigned_by TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, role_code)
        )
    """)
    conn.execute(
        "INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)",
        ("015_office_role_assignments",),
    )

    if not conn.execute("SELECT 1 FROM schema_migrations WHERE version='016_pm_poshan_office_roles'").fetchone():
        for urow in conn.execute(
            "SELECT id FROM users WHERE LOWER(username) IN ('office', 'demo_office') AND role='office'"
        ).fetchall():
            uid = int(urow["id"])
            existing_rows = conn.execute(
                "SELECT role_code, is_active FROM erp_user_specialized_roles WHERE user_id=?",
                (uid,),
            ).fetchall()
            if not any(int(r["is_active"] or 0) == 0 for r in existing_rows):
                for rc in ("office", "pm_poshan", "librarian"):
                    conn.execute(
                        """INSERT OR IGNORE INTO erp_user_specialized_roles (user_id, role_code, is_active, assigned_by)
                           VALUES (?, ?, 1, 'system_migration')""",
                        (uid, rc),
                    )
        conn.execute(
            "INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)",
            ("016_pm_poshan_office_roles",),
        )

    if not conn.execute("SELECT 1 FROM schema_migrations WHERE version='017_office_pm_poshan_permission'").fetchone():
        for act in CRUD_EXP:
            conn.execute(
                """INSERT OR IGNORE INTO erp_role_permissions (role_code, module_code, action, allowed)
                   VALUES ('office', 'pm_poshan', ?, 1)""",
                (act,),
            )
        conn.execute(
            "INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)",
            ("017_office_pm_poshan_permission",),
        )

    if not conn.execute("SELECT 1 FROM schema_migrations WHERE version='023_office_exams_edit_permission'").fetchone():
        for act in EDIT_EXP:
            conn.execute(
                """INSERT OR IGNORE INTO erp_role_permissions (role_code, module_code, action, allowed)
                   VALUES ('office', 'exams', ?, 1)""",
                (act,),
            )
        conn.execute(
            "INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)",
            ("023_office_exams_edit_permission",),
        )

    if not conn.execute("SELECT 1 FROM schema_migrations WHERE version='024_office_academics_view_permission'").fetchone():
        for act in READ_EXPORT:
            conn.execute(
                """INSERT OR IGNORE INTO erp_role_permissions (role_code, module_code, action, allowed)
                   VALUES ('office', 'academics', ?, 1)""",
                (act,),
            )
        conn.execute(
            "INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)",
            ("024_office_academics_view_permission",),
        )

    if not conn.execute("SELECT 1 FROM schema_migrations WHERE version='025_fix_auditor_exams_readonly'").fetchone():
        conn.execute(
            "DELETE FROM erp_role_permissions WHERE role_code='auditor' AND module_code='exams' AND action IN ('create','edit')"
        )
        conn.execute(
            "INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)",
            ("025_fix_auditor_exams_readonly",),
        )

    os.makedirs(vault_dir(), exist_ok=True)
    conn.commit()


def _role_has_any_permission(conn: sqlite3.Connection, role_code: str) -> bool:
    if role_code == "super_admin":
        return True
    row = conn.execute(
        "SELECT 1 FROM erp_role_permissions WHERE role_code=? AND allowed=1 LIMIT 1",
        (role_code,),
    ).fetchone()
    return row is not None


def get_user_assigned_office_roles(conn: sqlite3.Connection, user_id: int, base_role: str) -> list[dict]:
    """Return existing specialized ERP roles from erp_roles assigned to an authenticated Office-portal user."""
    ensure_erp_foundation(conn)
    if base_role not in OFFICE_PORTAL_ROLES:
        return []
    explicit = conn.execute(
        "SELECT role_code, is_active FROM erp_user_specialized_roles WHERE user_id=?",
        (int(user_id),),
    ).fetchall()
    if explicit:
        codes = [
            r["role_code"]
            for r in explicit
            if int(r["is_active"] or 0) == 1 and r["role_code"] in OFFICE_PORTAL_ROLES
        ]
    elif base_role == "super_admin":
        codes = ["super_admin", "office", "pm_poshan", "librarian", "auditor"]
    else:
        codes = [base_role]

    codes = [c for c in dict.fromkeys(codes) if _role_has_any_permission(conn, c)]
    if not codes:
        return []
    ph = ",".join("?" for _ in codes)
    rows = conn.execute(
        f"""SELECT role_code, role_label, scope_group, description
            FROM erp_roles
            WHERE role_code IN ({ph})
            ORDER BY sort_order, role_code""",
        tuple(codes),
    ).fetchall()
    out = []
    for r in rows:
        rc = r["role_code"]
        icon, target = OFFICE_ROLE_UI_META.get(rc, ("shield", "dashboard"))
        if rc == "super_admin":
            mods = sorted(m for m, _ in ERP_MODULES)
        else:
            mods = [
                mr["module_code"]
                for mr in conn.execute(
                    "SELECT DISTINCT module_code FROM erp_role_permissions WHERE role_code=? AND allowed=1 ORDER BY module_code",
                    (rc,),
                ).fetchall()
            ]
        out.append({
            "role_code": rc,
            "role_label": r["role_label"],
            "scope_group": r["scope_group"],
            "description": r["description"],
            "icon": icon,
            "target_route": target,
            "dashboard_url": f"/#/{target}",
            "permitted_modules": mods,
        })
    return out


def set_user_specialized_roles(
    conn: sqlite3.Connection,
    user_id: int,
    role_codes: list[str],
    actor: dict | None,
    *,
    ip: str = "",
) -> list[dict]:
    """Assign explicit specialized Office roles to a user cleanly (empty list revokes all)."""
    ensure_erp_foundation(conn)
    uid = int(user_id)
    urow = conn.execute("SELECT id, username, role FROM users WHERE id=?", (uid,)).fetchone()
    if not urow:
        raise LookupError("User not found.")
    if urow["role"] not in OFFICE_PORTAL_ROLES:
        raise ValueError("Specialized Office role assignments apply only to Office-portal accounts.")

    cleaned = []
    for rc in role_codes or []:
        code = str(rc or "").strip()
        if code:
            if code not in OFFICE_PORTAL_ROLES:
                raise ValueError(f"Unsupported specialized role: {code}")
            if code not in cleaned:
                cleaned.append(code)

    actor_name = (actor or {}).get("username", "system")
    conn.execute("UPDATE erp_user_specialized_roles SET is_active=0 WHERE user_id=?", (uid,))
    if not cleaned:
        conn.execute(
            """INSERT INTO erp_user_specialized_roles (user_id, role_code, is_active, assigned_by)
               VALUES (?, ?, 0, ?)
               ON CONFLICT(user_id, role_code) DO UPDATE SET is_active=0, assigned_by=excluded.assigned_by""",
            (uid, urow["role"], actor_name),
        )
    else:
        for code in cleaned:
            conn.execute(
                """INSERT INTO erp_user_specialized_roles (user_id, role_code, is_active, assigned_by)
                   VALUES (?, ?, 1, ?)
                   ON CONFLICT(user_id, role_code) DO UPDATE SET is_active=1, assigned_by=excluded.assigned_by""",
                (uid, code, actor_name),
            )
    assigned = get_user_assigned_office_roles(conn, uid, urow["role"])
    valid_codes = {r["role_code"] for r in assigned}
    for srow in conn.execute("SELECT token_hash, selected_office_role FROM sessions WHERE user_id=?", (uid,)).fetchall():
        sel_code = str(srow["selected_office_role"] or "").strip()
        if not valid_codes or (sel_code and sel_code not in valid_codes):
            conn.execute("UPDATE sessions SET selected_office_role='' WHERE token_hash=?", (srow["token_hash"],))
    log_audit(
        conn,
        user=actor,
        module_code="security",
        action="edit",
        entity_type="erp_user_specialized_roles",
        entity_id=str(uid),
        summary=f"Updated specialized Office roles for {urow['username']}: {[r['role_code'] for r in assigned]}",
        after={"roles": [r["role_code"] for r in assigned]},
        ip=ip,
    )
    conn.commit()
    return assigned


def assign_user_office_roles(
    conn: sqlite3.Connection,
    user_id: int,
    role_codes: object,
    actor: dict | None,
    *,
    ip: str = "",
) -> list[dict]:
    """Validate actor privileges, assign specialized Office roles, and clear invalidated sessions."""
    ensure_erp_foundation(conn)
    uid = int(user_id)
    target = conn.execute("SELECT id, username, role FROM users WHERE id=?", (uid,)).fetchone()
    if not target:
        raise LookupError("User account not found.")
    if target["role"] not in OFFICE_PORTAL_ROLES:
        raise ValueError("Specialized Office ERP role assignments apply only to Office-portal accounts.")
    actor_role = (actor or {}).get("role")
    if target["role"] == "super_admin" and actor_role != "super_admin":
        raise PermissionError("Only a Super Administrator can modify roles for a Super Administrator account.")
    if not isinstance(role_codes, list):
        raise ValueError("role_codes must be a list of specialized ERP role codes.")
    cleaned = [str(rc or "").strip() for rc in role_codes if str(rc or "").strip()]
    if "super_admin" in cleaned and actor_role != "super_admin":
        raise PermissionError("Only a Super Administrator can assign the Super Administrator role.")
    return set_user_specialized_roles(conn, uid, cleaned, actor, ip=ip)


def get_user_permissions(conn: sqlite3.Connection, role_code: str) -> dict:
    ensure_erp_foundation(conn)
    out = {}
    for r in conn.execute(
        "SELECT module_code, action FROM erp_role_permissions WHERE role_code=? AND allowed=1 ORDER BY module_code, action",
        (role_code,),
    ).fetchall():
        out.setdefault(r["module_code"], []).append(r["action"])
    return out


def has_permission(conn: sqlite3.Connection, user: dict | None, module_code: str, action: str) -> bool:
    if not user:
        return False
    role_code = user.get("role")
    if role_code == "super_admin":
        return True
    ensure_erp_foundation(conn)
    row = conn.execute(
        "SELECT allowed FROM erp_role_permissions WHERE role_code=? AND module_code=? AND action=?",
        (role_code, module_code, action),
    ).fetchone()
    return bool(row and row["allowed"] == 1)


def require_permission(conn: sqlite3.Connection, user: dict | None, module_code: str, action: str, api_error_cls):
    if not user:
        raise api_error_cls(401, "Please sign in to continue.")
    if not has_permission(conn, user, module_code, action):
        raise api_error_cls(403, f"Permission denied for {module_code}:{action}.")


def _safe_json(val) -> str:
    if val is None:
        return "{}"
    if isinstance(val, str):
        return val[:4000]
    try:
        return json.dumps(val, default=str)[:4000]
    except Exception:
        return "{}"


def log_audit(
    conn: sqlite3.Connection,
    *,
    user: dict | None = None,
    actor_username: str | None = None,
    actor_role: str | None = None,
    module_code: str,
    action: str,
    entity_type: str = "",
    entity_id: str = "",
    summary: str = "",
    before=None,
    after=None,
    reason: str = "",
    ip: str = "",
    status: str = "SUCCESS",
) -> None:
    uid = user["id"] if user and "id" in user.keys() else None
    uname = actor_username or (user["username"] if user else "anonymous")
    urole = actor_role or (user["role"] if user else "anonymous")
    if status not in ("SUCCESS", "DENIED", "FAILED"):
        status = "SUCCESS"
    conn.execute(
        """INSERT INTO erp_audit_logs (
               actor_user_id, actor_username, actor_role, module_code, action,
               entity_type, entity_id, summary, before_json, after_json, reason, ip_address, status
           ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            uid,
            str(uname)[:80],
            str(urole)[:40],
            str(module_code)[:40],
            str(action)[:60],
            str(entity_type)[:60],
            str(entity_id)[:60],
            str(summary)[:300],
            _safe_json(before),
            _safe_json(after),
            str(reason)[:300],
            str(ip)[:64],
            status,
        ),
    )


def log_login_event(
    conn: sqlite3.Connection,
    *,
    user_id: int | None = None,
    username: str = "",
    role: str = "",
    event_type: str,
    ip: str = "",
    user_agent: str = "",
    detail: str = "",
) -> None:
    if event_type not in ("LOGIN_SUCCESS", "LOGIN_FAILED", "LOGOUT", "PASSWORD_RESET", "UNAUTHORIZED_ACCESS"):
        event_type = "UNAUTHORIZED_ACCESS"
    conn.execute(
        """INSERT INTO erp_login_history (user_id, username, role, event_type, ip_address, user_agent, detail)
           VALUES (?,?,?,?,?,?,?)""",
        (user_id, str(username)[:80], str(role)[:40], event_type, str(ip)[:64], str(user_agent)[:240], str(detail)[:300]),
    )


def list_permissions_matrix(conn: sqlite3.Connection) -> dict:
    ensure_erp_foundation(conn)
    roles = [dict(r) for r in conn.execute("SELECT * FROM erp_roles ORDER BY sort_order").fetchall()]
    matrix = {r["role_code"]: {m: [] for m, _ in ERP_MODULES} for r in roles}
    for row in conn.execute("SELECT role_code, module_code, action, allowed FROM erp_role_permissions WHERE allowed=1").fetchall():
        rc = row["role_code"]
        mc = row["module_code"]
        if rc in matrix and mc in matrix[rc]:
            matrix[rc][mc].append(row["action"])
    return {
        "roles": roles,
        "modules": [{"code": m, "label": lbl} for m, lbl in ERP_MODULES],
        "actions": list(ERP_ACTIONS),
        "matrix": matrix,
    }


def set_role_permission(
    conn: sqlite3.Connection,
    role_code: str,
    module_code: str,
    action: str,
    allowed: bool,
    actor_user: dict,
    ip: str = "",
) -> dict:
    ensure_erp_foundation(conn)
    valid_roles = {c for c, *_ in ERP_ROLES}
    valid_mods = {m for m, _ in ERP_MODULES}
    if role_code not in valid_roles:
        raise ValueError("Invalid role code.")
    if module_code not in valid_mods:
        raise ValueError("Invalid module code.")
    if action not in ERP_ACTIONS:
        raise ValueError("Invalid action.")
    if role_code == "super_admin" and actor_user.get("role") != "super_admin":
        raise PermissionError("Only a Super Administrator can modify Super Administrator permissions.")
    if not allowed and (role_code, module_code, action) in PROTECTED_ADMIN_PERMS:
        raise ValueError(f"Cannot revoke protected administration permission {role_code}:{module_code}:{action}.")

    prev_row = conn.execute(
        "SELECT allowed FROM erp_role_permissions WHERE role_code=? AND module_code=? AND action=?",
        (role_code, module_code, action),
    ).fetchone()
    prev_val = bool(prev_row and prev_row["allowed"] == 1)

    conn.execute(
        """INSERT INTO erp_role_permissions (role_code, module_code, action, allowed, updated_at)
           VALUES (?,?,?,?,CURRENT_TIMESTAMP)
           ON CONFLICT(role_code, module_code, action)
           DO UPDATE SET allowed=excluded.allowed, updated_at=CURRENT_TIMESTAMP""",
        (role_code, module_code, action, 1 if allowed else 0),
    )
    log_audit(
        conn,
        user=actor_user,
        module_code="security",
        action="PERMISSION_UPDATE",
        entity_type="erp_role_permissions",
        entity_id=f"{role_code}:{module_code}:{action}",
        summary=f"Set {role_code} {module_code}:{action} = {bool(allowed)}",
        before={"allowed": prev_val},
        after={"allowed": bool(allowed)},
        ip=ip,
    )
    return {"ok": True, "role_code": role_code, "module_code": module_code, "action": action, "allowed": bool(allowed)}


def _parse_iso_date_opt(val, label: str) -> str | None:
    s = str(val or "").strip()
    if not s:
        return None
    try:
        return datetime.date.fromisoformat(s).isoformat()
    except ValueError as exc:
        raise ValueError(f"{label} must be in YYYY-MM-DD format.") from exc


def _build_audit_where(module_code=None, action=None, status=None, q=None, date_from=None, date_to=None):
    where = ["1=1"]
    args = []
    df = _parse_iso_date_opt(date_from, "date_from")
    dt = _parse_iso_date_opt(date_to, "date_to")
    if df and dt and df > dt:
        raise ValueError("date_from cannot be after date_to.")
    if module_code:
        where.append("module_code = ?")
        args.append(module_code.strip())
    if action:
        where.append("action = ?")
        args.append(action.strip())
    if status:
        where.append("status = ?")
        args.append(status.strip().upper())
    if df:
        where.append("substr(created_at, 1, 10) >= ?")
        args.append(df)
    if dt:
        where.append("substr(created_at, 1, 10) <= ?")
        args.append(dt)
    if q:
        pat = f"%{q.strip()}%"
        where.append("(actor_username LIKE ? OR summary LIKE ? OR entity_type LIKE ? OR entity_id LIKE ? OR reason LIKE ?)")
        args.extend([pat, pat, pat, pat, pat])
    return " AND ".join(where), args


def list_audit_logs(
    conn: sqlite3.Connection,
    *,
    module_code=None,
    action=None,
    status=None,
    q=None,
    date_from=None,
    date_to=None,
    page: int = 1,
    page_size: int = 50,
) -> dict:
    ensure_erp_foundation(conn)
    page = max(1, int(page or 1))
    page_size = max(1, min(200, int(page_size or 50)))
    where_sql, args = _build_audit_where(module_code, action, status, q, date_from=date_from, date_to=date_to)
    total = conn.execute(f"SELECT COUNT(*) FROM erp_audit_logs WHERE {where_sql}", args).fetchone()[0]
    offset = (page - 1) * page_size
    items = [
        dict(r)
        for r in conn.execute(
            f"SELECT * FROM erp_audit_logs WHERE {where_sql} ORDER BY id DESC LIMIT ? OFFSET ?",
            args + [page_size, offset],
        ).fetchall()
    ]
    return {"items": items, "total": total, "page": page, "page_size": page_size}


def export_audit_logs_csv(
    conn: sqlite3.Connection,
    *,
    module_code=None,
    action=None,
    status=None,
    q=None,
    date_from=None,
    date_to=None,
) -> bytes:
    ensure_erp_foundation(conn)
    where_sql, args = _build_audit_where(module_code, action, status, q, date_from=date_from, date_to=date_to)
    rows = conn.execute(
        f"SELECT id, created_at, actor_username, actor_role, module_code, action, status, entity_type, entity_id, summary, reason, ip_address "
        f"FROM erp_audit_logs WHERE {where_sql} ORDER BY id DESC LIMIT 5000",
        args,
    ).fetchall()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["ID", "Timestamp", "Actor", "Role", "Module", "Action", "Status", "Entity Type", "Entity ID", "Summary", "Reason", "IP Address"])
    for r in rows:
        w.writerow([r["id"], r["created_at"], r["actor_username"], r["actor_role"], r["module_code"], r["action"], r["status"], r["entity_type"], r["entity_id"], r["summary"], r["reason"], r["ip_address"]])
    return buf.getvalue().encode("utf-8-sig")


def list_login_history(conn: sqlite3.Connection, *, page: int = 1, page_size: int = 50) -> dict:
    ensure_erp_foundation(conn)
    page = max(1, int(page or 1))
    page_size = max(1, min(200, int(page_size or 50)))
    total = conn.execute("SELECT COUNT(*) FROM erp_login_history").fetchone()[0]
    offset = (page - 1) * page_size
    items = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM erp_login_history ORDER BY id DESC LIMIT ? OFFSET ?",
            (page_size, offset),
        ).fetchall()
    ]
    return {"items": items, "total": total, "page": page, "page_size": page_size}


def list_active_sessions(conn: sqlite3.Connection, now_ts: int) -> list:
    ensure_erp_foundation(conn)
    rows = conn.execute(
        """SELECT substr(s.token_hash, 1, 12) AS session_key, s.user_id, u.username, u.full_name, u.role,
                  COALESCE(s.ip_address, '') AS ip_address, COALESCE(s.user_agent, '') AS user_agent,
                  COALESCE(s.created_at, '') AS created_at, s.expires_at
           FROM sessions s
           JOIN users u ON u.id = s.user_id
           WHERE s.expires_at > ?
           ORDER BY s.expires_at DESC""",
        (int(now_ts),),
    ).fetchall()
    return [dict(r) for r in rows]


def revoke_session(conn: sqlite3.Connection, session_key: str, actor_user: dict, ip: str = "") -> dict:
    ensure_erp_foundation(conn)
    prefix = (session_key or "").strip()
    if len(prefix) < 8 or not prefix.isalnum():
        raise ValueError("Invalid session identifier.")
    target = conn.execute(
        "SELECT s.token_hash, u.username FROM sessions s JOIN users u ON u.id=s.user_id WHERE substr(s.token_hash, 1, ?) = ?",
        (len(prefix), prefix),
    ).fetchone()
    if not target:
        raise LookupError("Active session not found.")
    if target["token_hash"] == actor_user.get("_token_hash"):
        raise ValueError("Cannot revoke your own current session from this screen. Use Sign out instead.")
    conn.execute("DELETE FROM sessions WHERE token_hash = ?", (target["token_hash"],))
    log_audit(
        conn,
        user=actor_user,
        module_code="security",
        action="SESSION_REVOKED",
        entity_type="sessions",
        entity_id=prefix,
        summary=f"Revoked active session for {target['username']}",
        ip=ip,
    )
    return {"ok": True, "revoked_username": target["username"]}


def _safe_backup_path(filename: str) -> str:
    fn = (filename or "").strip()
    if not fn or "/" in fn or "\\" in fn or ".." in fn or not fn.endswith(".db"):
        raise ValueError("Invalid backup filename.")
    bdir = os.path.realpath(db_health.BACKUP_DIR)
    full = os.path.realpath(os.path.join(bdir, fn))
    if not full.startswith(bdir + os.sep) or not os.path.isfile(full):
        raise LookupError("Backup file not found.")
    return full


def verify_backup(filename: str) -> dict:
    full_path = _safe_backup_path(filename)
    h = hashlib.sha256()
    with open(full_path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    sha = h.hexdigest()
    size_bytes = os.path.getsize(full_path)

    bconn = sqlite3.connect(f"file:{full_path}?mode=ro", uri=True)
    try:
        bconn.execute("PRAGMA foreign_keys = ON")
        ic = bconn.execute("PRAGMA integrity_check").fetchone()[0]
        fk = bconn.execute("PRAGMA foreign_key_check").fetchall()
        counts = {}
        existing_tables = {r[0] for r in bconn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        for tbl in ("users", "teachers", "classes", "sections", "subjects", "assignments", "timetable", "v2_cells", "ix_students"):
            if tbl in existing_tables:
                counts[tbl] = bconn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
    finally:
        bconn.close()

    valid = (ic == "ok" and len(fk) == 0)
    return {
        "filename": os.path.basename(full_path),
        "valid": valid,
        "integrity_check": ic,
        "foreign_key_violations": len(fk),
        "sha256": sha,
        "size_bytes": size_bytes,
        "size_kb": round(size_bytes / 1024, 1),
        "counts": counts,
    }


def restore_backup(conn: sqlite3.Connection, filename: str, actor_user: dict, reason: str, ip: str = "") -> dict:
    if getattr(conn, "is_postgres", False):
        raise ValueError("Live binary SQLite restore is disabled when PostgreSQL (Supabase) is active; use Supabase PITR / SQL recovery.")
    reason_clean = (reason or "").strip()
    if len(reason_clean) < 3:
        raise ValueError("A restore reason (at least 3 characters) is required.")
    full_path = _safe_backup_path(filename)
    pre_check = verify_backup(filename)
    if not pre_check["valid"]:
        raise ValueError(f"Backup '{filename}' failed integrity verification and cannot be restored.")

    safety_backup = db_health.create_backup("pre_restore")

    if conn.in_transaction:
        conn.commit()

    src = sqlite3.connect(full_path, timeout=15)
    try:
        src.backup(conn)
    finally:
        src.close()

    conn.execute("PRAGMA foreign_keys = ON")
    ic = conn.execute("PRAGMA integrity_check").fetchone()[0]
    fk = conn.execute("PRAGMA foreign_key_check").fetchall()
    if ic != "ok" or fk:
        raise RuntimeError(f"Post-restore check failed: integrity={ic}, fk_violations={len(fk)}")

    ensure_erp_foundation(conn)
    post_counts = {}
    for tbl in ("users", "teachers", "classes", "sections", "subjects", "assignments", "timetable"):
        post_counts[tbl] = conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]

    log_audit(
        conn,
        user=actor_user,
        module_code="backups",
        action="BACKUP_RESTORE",
        entity_type="database",
        entity_id=os.path.basename(full_path),
        summary=f"Restored database from {os.path.basename(full_path)} (safety snapshot: {safety_backup['filename']})",
        after={"restored_from": os.path.basename(full_path), "safety_backup": safety_backup["filename"], "counts": post_counts},
        reason=reason_clean,
        ip=ip,
    )
    conn.commit()

    return {
        "ok": True,
        "restored_from": os.path.basename(full_path),
        "safety_backup": safety_backup,
        "integrity_check": ic,
        "foreign_key_violations": len(fk),
        "counts": post_counts,
    }
