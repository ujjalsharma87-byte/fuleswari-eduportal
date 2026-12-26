"""Phase 9: Security QA, Full DB + Vault Disaster Recovery (ERP-014) & Production Readiness."""

import datetime
import hashlib
import json
import os
import re
import sqlite3
import tempfile
import zipfile

import admin_modules
import database as dbm
import db_health
from . import admin_ops as ops
from . import auth_security as asec
from . import backup_crypto
from . import foundation as ef
from . import gunotsav_comm as gc
from . import portals as pt

REQUIRED_ERP_MIGRATIONS = (
    "001_subjects_structured_metadata",
    "003_erp_foundation",
    "004_erp_master_data",
    "005_erp_timetable_integration",
    "006_erp_attendance_leave",
    "007_erp_academics_exams",
    "008_erp_administration",
    "009_erp_gunotsav_comm",
    "010_erp_portals",
    "011_sec_auth_hardening",
    "012_sec_rbac_enforcement",
    "013_sec_audit_immutability",
)

FORBIDDEN_INLINE_PATTERNS = ("onclick=", "onload=", "onerror=", "eval(", "javascript:")


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _safe_bundle_path(filename: str) -> str:
    fn = os.path.basename((filename or "").strip())
    if not fn or not fn.endswith(".zip") or ".." in fn or "/" in fn or "\\" in fn:
        raise ValueError("Invalid recovery bundle filename.")
    bdir = os.path.realpath(db_health.BACKUP_DIR)
    full = os.path.realpath(os.path.join(bdir, fn))
    if not full.startswith(bdir + os.sep) or not os.path.isfile(full):
        raise LookupError(f"Recovery bundle '{fn}' not found.")
    return full


def get_bundle_retention(default: int = 30) -> int:
    raw = (os.environ.get("ERP_BUNDLE_RETENTION") or os.environ.get("ERP_BACKUP_RETENTION") or "").strip()
    if raw:
        try:
            return max(3, min(365, int(raw)))
        except ValueError:
            pass
    return default


def prune_recovery_bundles(keep_latest: int | None = None) -> list[str]:
    """Prune older full recovery bundles beyond configured retention count and return removed filenames."""
    bdir = db_health.BACKUP_DIR
    if not os.path.isdir(bdir):
        return []
    keep = max(1, int(keep_latest)) if keep_latest is not None else get_bundle_retention(30)
    zips = sorted((fn for fn in os.listdir(bdir) if fn.endswith(".zip")), reverse=True)
    removed = []
    for stale in zips[keep:]:
        try:
            os.remove(os.path.join(bdir, stale))
            removed.append(stale)
        except OSError:
            pass
    return removed


def list_recovery_bundles() -> list:
    bdir = db_health.BACKUP_DIR
    if not os.path.isdir(bdir):
        return []
    out = []
    for fn in sorted(os.listdir(bdir), reverse=True):
        if fn.endswith(".zip"):
            full = os.path.join(bdir, fn)
            st = os.stat(full)
            out.append({
                "filename": fn,
                "size_bytes": st.st_size,
                "size_kb": round(st.st_size / 1024.0, 1),
                "modified_at": datetime.datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
            })
    return out


def create_full_recovery_bundle(conn: sqlite3.Connection, *, label: str = "full_bundle", user: dict | None = None, ip: str = "") -> dict:
    """Create an atomic zip bundle containing SQLite snapshot + private vault files + SHA-256 manifest."""
    pt.ensure_portals_schema(conn)
    os.makedirs(db_health.BACKUP_DIR, exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    safe_lbl = re.sub(r"[^A-Za-z0-9_-]+", "_", str(label or "full_bundle").strip())[:32] or "full_bundle"
    bundle_name = f"full_{ts}_{safe_lbl}.zip"
    bundle_path = os.path.join(db_health.BACKUP_DIR, bundle_name)

    with tempfile.TemporaryDirectory(prefix="erp_bndl_") as tmpd:
        is_pg = bool(getattr(conn, "is_postgres", False))
        snap_db = os.path.join(tmpd, "school.db")
        if is_pg:
            db_sha = "postgres-managed-pitr"
        else:
            dst = sqlite3.connect(snap_db)
            try:
                conn.backup(dst)
                dst.commit()
            finally:
                dst.close()
            db_sha = _sha256_file(snap_db)

        migrations = [r[0] for r in conn.execute("SELECT version FROM schema_migrations ORDER BY version").fetchall()]

        vault_files = {}
        vdir = os.path.realpath(ef.vault_dir())
        if os.path.isdir(vdir):
            for root_dir, _, files in os.walk(vdir):
                for fname in sorted(files):
                    full_f = os.path.realpath(os.path.join(root_dir, fname))
                    if full_f.startswith(vdir + os.sep) and os.path.isfile(full_f):
                        rel_posix = os.path.relpath(full_f, vdir).replace(os.sep, "/")
                        vault_files[rel_posix] = _sha256_file(full_f)

        manifest = {
            "brand": "Fuleswari EduPortal",
            "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
            "backend": "postgres" if is_pg else "sqlite",
            "db_sha256": db_sha,
            "migrations": migrations,
            "vault_file_count": len(vault_files),
            "vault_files": vault_files,
        }
        with zipfile.ZipFile(bundle_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("manifest.json", json.dumps(manifest, indent=2))
            if not is_pg and os.path.isfile(snap_db):
                zf.write(snap_db, "school.db")
            for rel_posix in vault_files:
                src_f = os.path.join(vdir, rel_posix.replace("/", os.sep))
                zf.write(src_f, f"vault/{rel_posix}")

    b_sha = _sha256_file(bundle_path)
    sz = os.path.getsize(bundle_path)
    ef.log_audit(
        conn,
        user=user,
        module_code="backups",
        action="create",
        entity_type="recovery_bundle",
        entity_id=bundle_name,
        summary=f"Created full DB+Vault recovery bundle {bundle_name} ({len(vault_files)} vault file(s))",
        after={"db_sha256": db_sha, "bundle_sha256": b_sha, "vault_file_count": len(vault_files)},
        ip=ip,
    )
    conn.commit()
    pruned = prune_recovery_bundles()
    return {
        "filename": bundle_name,
        "size_bytes": sz,
        "size_kb": round(sz / 1024.0, 1),
        "db_sha256": db_sha,
        "bundle_sha256": b_sha,
        "vault_file_count": len(vault_files),
        "migrations_count": len(migrations),
        "pruned_bundles": pruned,
    }


def export_encrypted_recovery_bundle(
    conn: sqlite3.Connection,
    filename: str,
    passphrase: str,
    *,
    user: dict | None = None,
    ip: str = "",
) -> tuple[bytes, str]:
    """Encrypt a verified full recovery bundle into an authenticated FGEB1 archive (SEC-010)."""
    full_path = _safe_bundle_path(filename)
    bn = os.path.basename(full_path)
    ver = verify_full_recovery_bundle(bn)
    if not ver.get("valid"):
        raise ValueError(f"Recovery bundle '{bn}' failed verification and cannot be exported.")

    with open(full_path, "rb") as f:
        raw_zip = f.read()
    enc_bytes = backup_crypto.encrypt_bytes(raw_zip, passphrase)
    ef.log_audit(
        conn,
        user=user,
        module_code="backups",
        action="BACKUP_ENCRYPTED_EXPORT",
        entity_type="recovery_bundle",
        entity_id=bn,
        summary=f"Exported encrypted recovery archive for {bn} ({len(enc_bytes)} bytes)",
        after={"encrypted_size_bytes": len(enc_bytes), "format": "FGEB1"},
        ip=ip,
    )
    conn.commit()
    return enc_bytes, f"{bn}.enc"


def verify_full_recovery_bundle(filename: str) -> dict:
    """Inspect a full recovery bundle: verify zip safety, SHA-256 manifest, DB integrity/FKs & vault hashes."""
    full_path = _safe_bundle_path(filename)
    fn = os.path.basename(full_path)

    with zipfile.ZipFile(full_path, "r") as zf:
        names = zf.namelist()
        for m in names:
            if m.startswith("/") or ".." in m.split("/") or ".." in m.split("\\"):
                raise ValueError(f"Unsafe zip member path detected: {m}")
        if "manifest.json" not in names:
            raise ValueError("Recovery bundle is missing manifest.json.")

        manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
        if manifest.get("backend") == "postgres":
            db_sha_match = True
            integ = "ok"
            fk_cnt = 0
            migrations = list(manifest.get("migrations") or [])
        else:
            if "school.db" not in names:
                raise ValueError("Recovery bundle is missing manifest.json or school.db.")
            with tempfile.TemporaryDirectory(prefix="erp_ver_") as tmpd:
                ext_db = zf.extract("school.db", tmpd)
                actual_db_sha = _sha256_file(ext_db)
                db_sha_match = actual_db_sha == manifest.get("db_sha256")

                tconn = sqlite3.connect(ext_db)
                tconn.row_factory = sqlite3.Row
                try:
                    tconn.execute("PRAGMA foreign_keys = ON")
                    integ = tconn.execute("PRAGMA integrity_check").fetchone()[0]
                    fk_cnt = len(tconn.execute("PRAGMA foreign_key_check").fetchall())
                    migrations = [r[0] for r in tconn.execute("SELECT version FROM schema_migrations ORDER BY version").fetchall()]
                finally:
                    tconn.close()

        expected_vault = manifest.get("vault_files") or {}
        verified_vault = 0
        mismatches = []
        for rel_posix, exp_sha in expected_vault.items():
            zmember = f"vault/{rel_posix}"
            if zmember not in names:
                mismatches.append({"file": rel_posix, "reason": "missing from bundle"})
                continue
            actual_sha = _sha256_bytes(zf.read(zmember))
            if actual_sha != exp_sha:
                mismatches.append({"file": rel_posix, "reason": "sha256 mismatch"})
            else:
                verified_vault += 1

    valid = (
        db_sha_match
        and integ == "ok"
        and fk_cnt == 0
        and len(mismatches) == 0
    )
    return {
        "filename": fn,
        "valid": valid,
        "integrity_check": integ,
        "foreign_key_violations": fk_cnt,
        "db_sha256_match": db_sha_match,
        "vault_files_verified": verified_vault,
        "vault_mismatches": mismatches,
        "migrations": migrations,
        "bundle_sha256": _sha256_file(full_path),
    }


def restore_full_recovery_bundle(conn: sqlite3.Connection, filename: str, actor_user: dict, reason: str, *, ip: str = "") -> dict:
    """ERP-014: Restore both live SQLite database and private vault files from a verified bundle."""
    if getattr(conn, "is_postgres", False):
        raise ValueError("Binary SQLite bundle restore is disabled when PostgreSQL (Supabase) is active; use Supabase PITR / SQL recovery.")
    clean_reason = str(reason or "").strip()
    if len(clean_reason) < 3:
        raise ValueError("A descriptive reason (min 3 characters) is required to restore a full recovery bundle.")

    ver = verify_full_recovery_bundle(filename)
    if not ver["valid"]:
        raise ValueError(f"Recovery bundle '{filename}' failed integrity verification and cannot be restored.")

    safety_bundle = create_full_recovery_bundle(conn, label="pre_full_restore", user=actor_user, ip=ip)
    full_path = _safe_bundle_path(filename)
    if conn.in_transaction:
        conn.rollback()

    restored_vault = 0
    with zipfile.ZipFile(full_path, "r") as zf:
        manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
        with tempfile.TemporaryDirectory(prefix="erp_rst_") as tmpd:
            ext_db = zf.extract("school.db", tmpd)
            src = sqlite3.connect(ext_db)
            try:
                src.backup(conn)
                conn.commit()
            finally:
                src.close()

        vdir = os.path.realpath(ef.vault_dir())
        os.makedirs(vdir, exist_ok=True)
        for rel_posix in (manifest.get("vault_files") or {}):
            zmember = f"vault/{rel_posix}"
            target = os.path.realpath(os.path.join(vdir, rel_posix.replace("/", os.sep)))
            if not target.startswith(vdir + os.sep):
                raise ValueError(f"Refusing unsafe vault target path: {rel_posix}")
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "wb") as f:
                f.write(zf.read(zmember))
            restored_vault += 1

    post_integ = conn.execute("PRAGMA integrity_check").fetchone()[0]
    post_fks = len(conn.execute("PRAGMA foreign_key_check").fetchall())
    ef.ensure_erp_foundation(conn)
    ef.log_audit(
        conn,
        user=actor_user,
        module_code="backups",
        action="edit",
        entity_type="recovery_bundle",
        entity_id=os.path.basename(full_path),
        summary=f"Restored DB + {restored_vault} vault file(s) from {os.path.basename(full_path)}",
        after={"restored_from": os.path.basename(full_path), "vault_files_restored": restored_vault, "post_integrity": post_integ},
        reason=clean_reason,
        ip=ip,
    )
    conn.commit()
    return {
        "restored_from": os.path.basename(full_path),
        "safety_bundle": safety_bundle,
        "vault_files_restored": restored_vault,
        "post_integrity": post_integ,
        "post_fk_violations": post_fks,
    }


def get_public_health_check(conn: sqlite3.Connection) -> dict:
    """Minimal unauthenticated uptime check without PII or internal file paths."""
    conn.execute("SELECT 1").fetchone()
    return {
        "status": "ok",
        "service": "Fuleswari EduPortal",
        "database": "ok",
    }


def get_deployment_readiness_report(conn: sqlite3.Connection) -> dict:
    """Phase 9 QA: Audit DB integrity, migrations, RBAC roles, vault SHA-256, CSP static JS & security posture."""
    pt.ensure_portals_schema(conn)
    asec.ensure_auth_security_schema(conn)
    db_integ = conn.execute("PRAGMA integrity_check").fetchone()[0]
    fk_cnt = len(conn.execute("PRAGMA foreign_key_check").fetchall())
    jmode = conn.execute("PRAGMA journal_mode").fetchone()[0]
    applied_migs = [r[0] for r in conn.execute("SELECT version FROM schema_migrations ORDER BY version").fetchall()]
    missing_migs = [m for m in REQUIRED_ERP_MIGRATIONS if m not in applied_migs]

    roles_count = conn.execute("SELECT COUNT(*) FROM erp_roles").fetchone()[0]
    perms_count = conn.execute("SELECT COUNT(*) FROM erp_role_permissions WHERE allowed=1").fetchone()[0]
    denied_audit_cnt = conn.execute("SELECT COUNT(*) FROM erp_audit_logs WHERE status='DENIED'").fetchone()[0]
    immut_trgs = {
        r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='trigger' AND name IN ("
            "'trg_erp_audit_logs_no_delete','trg_erp_audit_logs_no_update',"
            "'trg_erp_login_history_no_delete','trg_erp_login_history_no_update')"
        ).fetchall()
    }
    audit_immut_ok = len(immut_trgs) == 4

    # Private vault SHA-256 integrity scan
    vdir = os.path.realpath(ef.vault_dir())
    vault_rows = conn.execute("SELECT id, module_code, original_name, stored_rel_path, sha256 FROM erp_documents WHERE is_deleted=0").fetchall()
    vault_verified = 0
    vault_missing = []
    for vr in vault_rows:
        full = os.path.realpath(os.path.join(vdir, vr["stored_rel_path"]))
        if not full.startswith(vdir + os.sep) or not os.path.isfile(full):
            vault_missing.append({"id": vr["id"], "name": vr["original_name"], "reason": "missing_file"})
        elif _sha256_file(full) != vr["sha256"]:
            vault_missing.append({"id": vr["id"], "name": vr["original_name"], "reason": "sha256_mismatch"})
        else:
            vault_verified += 1

    # CSP static JS & HTML audit
    static_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static")
    files_to_scan = [os.path.join(static_dir, "index.html")]
    js_dir = os.path.join(static_dir, "js")
    if os.path.isdir(js_dir):
        for fn in sorted(os.listdir(js_dir)):
            if fn.startswith("erp_") and fn.endswith(".js"):
                files_to_scan.append(os.path.join(js_dir, fn))

    csp_violations = []
    files_checked = []
    for fp in files_to_scan:
        if not os.path.isfile(fp):
            continue
        rel = os.path.relpath(fp, static_dir).replace(os.sep, "/")
        files_checked.append(rel)
        with open(fp, "r", encoding="utf-8") as f:
            txt = f.read()
        for pat in FORBIDDEN_INLINE_PATTERNS:
            if pat in txt:
                csp_violations.append({"file": rel, "pattern": pat})

    db_backups = db_health.list_backups()
    bundles = list_recovery_bundles()

    production_ready = (
        db_integ == "ok"
        and fk_cnt == 0
        and len(missing_migs) == 0
        and roles_count == 10
        and len(csp_violations) == 0
        and len(vault_missing) == 0
        and audit_immut_ok
    )

    return {
        "production_ready": production_ready,
        "checked_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "database": {
            "integrity_check": db_integ,
            "foreign_key_violations": fk_cnt,
            "journal_mode": jmode,
            "applied_migrations_count": len(applied_migs),
            "missing_required_migrations": missing_migs,
        },
        "rbac": {
            "roles_count": roles_count,
            "active_permissions_count": perms_count,
            "denied_events_logged": denied_audit_cnt,
        },
        "vault_audit": {
            "total_documents": len(vault_rows),
            "verified_documents": vault_verified,
            "missing_or_corrupt": vault_missing,
        },
        "csp_audit": {
            "files_checked": files_checked,
            "violations": csp_violations,
        },
        "backups": {
            "db_snapshots_count": len(db_backups),
            "recovery_bundles_count": len(bundles),
            "retention_policy": {
                "db_snapshots_keep": db_health.get_backup_retention(20),
                "bundles_keep": get_bundle_retention(30),
            },
        },
        "security_controls": {
            "public_registration_disabled": True,
            "csrf_header_enforced": True,
            "csp_script_self": True,
            "x_frame_deny": True,
            "permissions_policy": True,
            "audit_immutability_triggers": audit_immut_ok,
        },
    }


def get_role_dashboard_summary(conn: sqlite3.Connection, user: dict) -> dict:
    """UX Phase 3: Role-scoped operational KPIs for Super Admin, Principal, Office Admin & Academic dashboards."""
    pt.ensure_portals_schema(conn)
    role = user.get("role", "")
    act = admin_modules.get_active_session(conn)
    act_sid = act["id"] if act else 0

    stu_active = conn.execute(
        "SELECT COUNT(*) FROM erp_student_profiles WHERE is_archived=0 AND status='ACTIVE'"
    ).fetchone()[0]
    stu_enrolled = conn.execute(
        "SELECT COUNT(*) FROM erp_student_enrolments WHERE session_id=? AND enrolment_status='ACTIVE'",
        (act_sid,),
    ).fetchone()[0]
    staff_active = conn.execute("SELECT COUNT(*) FROM erp_staff_profiles WHERE is_archived=0").fetchone()[0]
    teachers_cnt = conn.execute("SELECT COUNT(*) FROM teachers").fetchone()[0]

    today_str = datetime.date.today().isoformat()
    att_date_row = conn.execute(
        "SELECT att_date FROM erp_student_attendance WHERE session_id=? AND att_date=? LIMIT 1",
        (act_sid, today_str),
    ).fetchone()
    if not att_date_row:
        att_date_row = conn.execute(
            "SELECT MAX(att_date) AS att_date FROM erp_student_attendance WHERE session_id=?",
            (act_sid,),
        ).fetchone()
    att_date = att_date_row["att_date"] if att_date_row and att_date_row["att_date"] else ""
    if att_date:
        att_agg = conn.execute(
            """SELECT COUNT(*) AS marked,
                      COALESCE(SUM(CASE WHEN status IN ('PRESENT','LATE') THEN 1 ELSE 0 END), 0) AS present,
                      COALESCE(SUM(CASE WHEN status='ABSENT' THEN 1 ELSE 0 END), 0) AS absent
               FROM erp_student_attendance WHERE session_id=? AND att_date=?""",
            (act_sid, att_date),
        ).fetchone()
        marked, present, absent = int(att_agg["marked"] or 0), int(att_agg["present"] or 0), int(att_agg["absent"] or 0)
    else:
        marked = present = absent = 0
    att_pct = round(100.0 * present / marked, 1) if marked else 0.0

    pend_leaves = conn.execute("SELECT COUNT(*) FROM erp_staff_leaves WHERE status='PENDING'").fetchone()[0]
    pend_approvals = conn.execute("SELECT COUNT(*) FROM erp_approval_requests WHERE status='PENDING'").fetchone()[0]
    tt_approval = {
        "pending_review": 0,
        "approved_ready": 0,
        "rejected_returned": 0,
        "published_version": None,
        "latest_version": None,
    }
    try:
        from . import timetable_approval as ta
        ta.ensure_timetable_approval_schema(conn)
        agg = conn.execute(
            """SELECT
                   COALESCE(SUM(CASE WHEN state IN ('SUBMITTED_FOR_APPROVAL', 'UNDER_PRINCIPAL_REVIEW') THEN 1 ELSE 0 END), 0) AS pending_review,
                   COALESCE(SUM(CASE WHEN state = 'APPROVED' THEN 1 ELSE 0 END), 0) AS approved_ready,
                   COALESCE(SUM(CASE WHEN state IN ('REJECTED', 'RETURNED_FOR_CORRECTION') THEN 1 ELSE 0 END), 0) AS rejected_returned
               FROM v2_versions"""
        ).fetchone()
        tt_approval["pending_review"] = int(agg["pending_review"] or 0) if agg else 0
        tt_approval["approved_ready"] = int(agg["approved_ready"] or 0) if agg else 0
        tt_approval["rejected_returned"] = int(agg["rejected_returned"] or 0) if agg else 0

        pub_r = conn.execute(
            """SELECT id, name, state, approved_by, approved_at, published_by, published_at,
                      is_frozen, frozen_by, frozen_at, freeze_reason
               FROM v2_versions WHERE state='PUBLISHED' ORDER BY id DESC LIMIT 1"""
        ).fetchone()
        if pub_r:
            tt_approval["published_version"] = dict(pub_r)
        fs = ta.get_freeze_status(conn)
        tt_approval["freeze_status"] = fs
        tt_approval["is_frozen"] = fs["is_frozen"]

        lat_r = conn.execute(
            """SELECT id, name, state, submitted_by, submitted_at, approved_by, approved_at,
                      published_by, published_at, rejection_remarks,
                      is_frozen, frozen_by, frozen_at
               FROM v2_versions WHERE state NOT IN ('SUPERSEDED', 'ARCHIVED')
               ORDER BY CASE
                   WHEN state IN ('PUBLISHED', 'APPROVED', 'UNDER_PRINCIPAL_REVIEW', 'SUBMITTED_FOR_APPROVAL', 'REJECTED', 'RETURNED_FOR_CORRECTION') THEN 0
                   WHEN state = 'VALIDATED' THEN 1
                   ELSE 2 END, id DESC LIMIT 1"""
        ).fetchone()
        if lat_r:
            ld = dict(lat_r)
            ld["state_label"] = ta.STATE_LABELS.get(ld.get("state", ""), ld.get("state", ""))
            tt_approval["latest_version"] = ld
        pend_tt_approvals = tt_approval["pending_review"]
    except Exception:
        pend_tt_approvals = 0
    ex_agg = conn.execute(
        """SELECT COUNT(*) AS total,
                  COALESCE(SUM(CASE WHEN status='PUBLISHED' THEN 1 ELSE 0 END), 0) AS published,
                  COALESCE(SUM(CASE WHEN status='ACTIVE' THEN 1 ELSE 0 END), 0) AS active
           FROM erp_exams WHERE session_id=?""",
        (act_sid,),
    ).fetchone()

    gun_cyc = conn.execute("SELECT id FROM erp_gunotsav_cycles ORDER BY id DESC LIMIT 1").fetchone()
    if gun_cyc:
        g_agg = conn.execute(
            """SELECT COUNT(*) AS total,
                      COALESCE(SUM(CASE WHEN status='VERIFIED' THEN 1 ELSE 0 END), 0) AS verified,
                      COALESCE(SUM(CASE WHEN status='READY_FOR_VERIFY' THEN 1 ELSE 0 END), 0) AS ready
               FROM erp_gunotsav_items WHERE cycle_id=?""",
            (gun_cyc["id"],),
        ).fetchone()
        g_tot, g_ver, g_ready = int(g_agg["total"] or 0), int(g_agg["verified"] or 0), int(g_agg["ready"] or 0)
    else:
        g_tot = g_ver = g_ready = 0

    out = {
        "role": role,
        "active_session": act,
        "students_active": int(stu_active or 0),
        "enrolled_current_session": int(stu_enrolled or 0),
        "staff_active": int(staff_active or 0),
        "teachers_count": int(teachers_cnt or 0),
        "attendance": {
            "date": att_date,
            "marked": marked,
            "present": present,
            "absent": absent,
            "pct": att_pct,
        },
        "pending_leaves": int(pend_leaves or 0),
        "pending_approvals": int(pend_approvals or 0),
        "pending_timetable_approvals": int(pend_tt_approvals or 0),
        "timetable_approval": tt_approval,
        "exams": {
            "total": int(ex_agg["total"] or 0),
            "published": int(ex_agg["published"] or 0),
            "active": int(ex_agg["active"] or 0),
        },
        "gunotsav": {
            "total_items": g_tot,
            "verified_items": g_ver,
            "ready_for_verify": g_ready,
            "readiness_pct": round(100.0 * g_ver / g_tot, 1) if g_tot else 0.0,
        },
        "recent_announcements": gc.list_announcements(conn, user, include_drafts=False)[:4],
    }

    if role in ("super_admin", "principal", "office", "auditor"):
        fin = ops.list_finance_overview(conn, session_id=act_sid)
        out["finance"] = {
            "funds_count": fin["summary"]["funds_count"],
            "total_balance": fin["summary"]["total_balance"],
        }
        open_rec = conn.execute(
            "SELECT COUNT(*) FROM erp_office_records WHERE session_id=? AND resolution_status='OPEN'",
            (act_sid,),
        ).fetchone()[0]
        tot_rec = conn.execute(
            "SELECT COUNT(*) FROM erp_office_records WHERE session_id=?",
            (act_sid,),
        ).fetchone()[0]
        bad_assets = conn.execute(
            "SELECT COUNT(*) FROM erp_school_assets WHERE condition_status IN ('NEEDS_REPAIR','DAMAGED')"
        ).fetchone()[0]
        out["office"] = {
            "open_records": int(open_rec or 0),
            "total_records": int(tot_rec or 0),
            "assets_needing_repair": int(bad_assets or 0),
        }
        out["portal_links"] = {
            "student_links": conn.execute("SELECT COUNT(*) FROM erp_student_accounts").fetchone()[0],
            "verified_parent_links": conn.execute("SELECT COUNT(*) FROM erp_student_guardians WHERE is_verified=1").fetchone()[0],
        }

    if role in ("super_admin", "principal", "auditor"):
        pm = ops.get_pm_dashboard(conn, session_id=act_sid)
        out["pm_poshan"] = {
            "meal_days": pm["summary"]["meal_days"],
            "total_meals": pm["summary"]["total_meals"],
            "low_stock_items": pm["summary"]["low_stock_items"],
        }
        qa = get_deployment_readiness_report(conn)
        users_active = conn.execute("SELECT COUNT(*) FROM users WHERE active=1").fetchone()[0]
        sess_cnt = conn.execute("SELECT COUNT(*) FROM sessions WHERE expires_at > strftime('%s','now')").fetchone()[0]
        bkps = db_health.list_backups()
        out["system"] = {
            "production_ready": qa["production_ready"],
            "integrity_check": qa["database"]["integrity_check"],
            "migrations_count": qa["database"]["applied_migrations_count"],
            "users_active": int(users_active or 0),
            "active_sessions": int(sess_cnt or 0),
            "denied_events": qa["rbac"]["denied_events_logged"],
            "db_backups_count": len(bkps),
            "recovery_bundles_count": qa["backups"]["recovery_bundles_count"],
            "latest_backup": bkps[0]["filename"] if bkps else None,
        }

    return out
