"""Canonical Teacher Identity Resolver, Integrity Audit & Safe Correction Workflow."""

import re
import sqlite3

from . import foundation as ef


def _norm_name(val: str | None) -> str:
    s = re.sub(r"^(dr|mr|mrs|ms|smt|sri)\.?\s+", "", str(val or "").strip().lower())
    return re.sub(r"\s+", " ", s).strip()


def resolve_canonical_user_identity(conn: sqlite3.Connection, user_row: dict | None) -> dict | None:
    """Resolve authoritative official_teacher_name via teacher_id -> teachers.name (never substituting username)."""
    if not user_row:
        return user_row
    u = dict(user_row)
    tid = u.get("teacher_id")
    u["account_full_name"] = u.get("full_name") or ""
    u["official_teacher_name"] = ""
    u["employee_code"] = ""
    u["name_mismatch_detected"] = False

    if tid:
        t = conn.execute("SELECT id, name FROM teachers WHERE id=?", (int(tid),)).fetchone()
        if t:
            canonical = str(t["name"] or "").strip()
            sp = None
            try:
                sp = conn.execute(
                    "SELECT id, employee_code, full_name FROM erp_staff_profiles WHERE teacher_id=? AND is_archived=0 LIMIT 1",
                    (int(tid),),
                ).fetchone()
            except sqlite3.OperationalError:
                sp = None
            u["official_teacher_name"] = canonical
            if sp:
                u["employee_code"] = sp["employee_code"] or ""
            # Enforce canonical official name everywhere for linked teacher accounts
            if canonical:
                if u["account_full_name"] and _norm_name(u["account_full_name"]) != _norm_name(canonical):
                    u["name_mismatch_detected"] = True
                u["full_name"] = canonical
    return u


def sync_linked_teacher_records(
    conn: sqlite3.Connection,
    *,
    teacher_id: int | None = None,
    official_name: str | None = None,
    user_id: int | None = None,
) -> None:
    """Synchronize canonical teacher name & 1:1 user_id links cleanly without touching duplicate records."""
    if not teacher_id:
        return
    tid = int(teacher_id)
    t = conn.execute("SELECT id, name FROM teachers WHERE id=?", (tid,)).fetchone()
    if not t:
        return
    canon = str(official_name or t["name"] or "").strip()
    if not canon:
        return
    if t["name"] != canon:
        conn.execute("UPDATE teachers SET name=? WHERE id=?", (canon, tid))

    # Sync users linked uniquely to this teacher_id
    linked_users = conn.execute("SELECT id FROM users WHERE teacher_id=?", (tid,)).fetchall()
    if len(linked_users) == 1:
        only_uid = linked_users[0]["id"]
        conn.execute("UPDATE users SET full_name=? WHERE id=?", (canon, only_uid))
        if not user_id:
            user_id = only_uid
    elif user_id:
        conn.execute("UPDATE users SET full_name=? WHERE id=? AND teacher_id=?", (canon, int(user_id), tid))

    # Sync erp_staff_profiles name & user_id link
    try:
        sp_rows = conn.execute("SELECT id, user_id FROM erp_staff_profiles WHERE teacher_id=? AND is_archived=0", (tid,)).fetchall()
        if len(sp_rows) == 1:
            sp_id = sp_rows[0]["id"]
            if user_id:
                conn.execute("UPDATE erp_staff_profiles SET user_id=NULL WHERE user_id=? AND id<>?", (int(user_id), sp_id))
                conn.execute("UPDATE erp_staff_profiles SET full_name=?, user_id=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (canon, int(user_id), sp_id))
            else:
                conn.execute("UPDATE erp_staff_profiles SET full_name=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (canon, sp_id))
    except sqlite3.OperationalError:
        pass


def audit_teacher_identities(conn: sqlite3.Connection) -> dict:
    """Scan users, teachers, staff profiles & timetable assignments for identity mismatches without deleting data."""
    issues = []

    # 1. Missing or invalid teacher_id on teacher-role accounts
    for r in conn.execute(
        """SELECT u.id AS user_id, u.username, u.full_name, u.teacher_id, u.active
           FROM users u LEFT JOIN teachers t ON t.id = u.teacher_id
           WHERE u.role='teacher' AND (u.teacher_id IS NULL OR t.id IS NULL)
           ORDER BY u.id"""
    ).fetchall():
        issues.append({
            "code": "TEACHER_USER_MISSING_TEACHER_ID",
            "severity": "HIGH",
            "user_id": r["user_id"],
            "username": r["username"],
            "teacher_id": r["teacher_id"],
            "summary": f"Teacher login @{r['username']} ('{r['full_name']}') is not linked to a valid teacher record.",
            "can_auto_sync": False,
        })

    # 2. Mismatch between users.full_name / erp_staff_profiles.full_name vs canonical teachers.name, or missing sp.user_id
    for r in conn.execute(
        """SELECT u.id AS user_id, u.username, u.full_name AS user_full_name, u.teacher_id,
                  t.name AS canonical_name, sp.id AS staff_id, sp.employee_code,
                  sp.full_name AS staff_full_name, sp.user_id AS staff_user_id
           FROM users u
           JOIN teachers t ON t.id = u.teacher_id
           LEFT JOIN erp_staff_profiles sp ON sp.teacher_id = u.teacher_id AND sp.is_archived = 0
           ORDER BY u.id"""
    ).fetchall():
        u_nm = str(r["user_full_name"] or "").strip()
        c_nm = str(r["canonical_name"] or "").strip()
        sp_nm = str(r["staff_full_name"] or "").strip()
        name_diff = bool(u_nm != c_nm or (r["staff_id"] and sp_nm != c_nm))
        severe_identity_diff = bool(_norm_name(u_nm) != _norm_name(c_nm))
        link_diff = bool(r["staff_id"] and r["staff_user_id"] != r["user_id"])
        if name_diff or link_diff:
            issues.append({
                "code": "TEACHER_NAME_MISMATCH" if name_diff else "STAFF_USER_LINK_MISSING",
                "severity": "HIGH" if severe_identity_diff else ("MEDIUM" if name_diff else "LOW"),
                "user_id": r["user_id"],
                "username": r["username"],
                "teacher_id": r["teacher_id"],
                "staff_id": r["staff_id"],
                "employee_code": r["employee_code"] or "",
                "user_full_name": u_nm,
                "canonical_name": c_nm,
                "staff_full_name": sp_nm,
                "summary": (
                    f"Login @{r['username']} ('{u_nm}') -> Teacher #{r['teacher_id']} ('{c_nm}'"
                    + (f", {r['employee_code']}" if r["employee_code"] else "")
                    + ")"
                    + (" [staff user_id unlinked]" if link_diff else "")
                ),
                "can_auto_sync": True,
            })

    # 3. Duplicate user accounts pointing to same teacher_id
    for r in conn.execute(
        """SELECT u.teacher_id, t.name AS canonical_name, COUNT(*) AS cnt,
                  GROUP_CONCAT(u.id || ':' || u.username || ':' || u.full_name, ' | ') AS accounts
           FROM users u JOIN teachers t ON t.id = u.teacher_id
           WHERE u.teacher_id IS NOT NULL
           GROUP BY u.teacher_id HAVING cnt > 1"""
    ).fetchall():
        issues.append({
            "code": "DUPLICATE_TEACHER_USER",
            "severity": "HIGH",
            "teacher_id": r["teacher_id"],
            "canonical_name": r["canonical_name"],
            "summary": f"Teacher #{r['teacher_id']} ('{r['canonical_name']}') is linked to {r['cnt']} accounts: {r['accounts']}",
            "can_auto_sync": False,
        })

    # 4. Duplicate teacher names in master teachers table or staff table
    for r in conn.execute(
        """SELECT LOWER(TRIM(name)) AS norm_name, COUNT(*) AS cnt, GROUP_CONCAT(id || ':' || name, ' | ') AS rows_info
           FROM teachers GROUP BY norm_name HAVING cnt > 1"""
    ).fetchall():
        issues.append({
            "code": "DUPLICATE_TEACHER_PROFILE",
            "severity": "MEDIUM",
            "summary": f"Duplicate teacher profiles for '{r['norm_name']}': {r['rows_info']}",
            "can_auto_sync": False,
        })

    # 5. Orphan timetable/assignment teacher references
    for tbl, col in (
        ("assignments", "teacher_id"),
        ("timetable", "teacher_id"),
        ("erp_timetable_published_slots", "teacher_id"),
        ("v2_cells", "teacher_id"),
        ("hs_generation_entries", "teacher_id"),
    ):
        try:
            cnt = conn.execute(
                f"SELECT COUNT(*) FROM {tbl} x LEFT JOIN teachers t ON t.id = x.{col} WHERE x.{col} IS NOT NULL AND t.id IS NULL"
            ).fetchone()[0]
            if cnt:
                issues.append({
                    "code": "ORPHAN_TIMETABLE_TEACHER_REF",
                    "severity": "HIGH",
                    "table": tbl,
                    "count": cnt,
                    "summary": f"{cnt} row(s) in {tbl} reference non-existent {col}.",
                    "can_auto_sync": False,
                })
        except sqlite3.OperationalError:
            pass

    return {
        "total_issues": len(issues),
        "high_severity_count": sum(1 for i in issues if i["severity"] == "HIGH"),
        "syncable_count": sum(1 for i in issues if i.get("can_auto_sync")),
        "issues": issues,
        "clean": len(issues) == 0,
    }


def apply_teacher_identity_correction(conn: sqlite3.Connection, body: dict, actor_user: dict, *, ip: str = "") -> dict:
    """Safely synchronize or relink verified teacher account mappings without deleting/merging records."""
    b = body or {}
    action = str(b.get("action") or "").strip().upper()
    if action not in ("SYNC_USER_FROM_TEACHER", "RELINK_USER_TEACHER", "SYNC_ALL_LINKED"):
        raise ValueError("action must be SYNC_USER_FROM_TEACHER, RELINK_USER_TEACHER, or SYNC_ALL_LINKED.")

    updated_users = []

    if action == "SYNC_ALL_LINKED":
        dup_tids = {
            r[0]
            for r in conn.execute("SELECT teacher_id FROM users WHERE teacher_id IS NOT NULL GROUP BY teacher_id HAVING COUNT(*) > 1").fetchall()
        }
        for r in conn.execute(
            """SELECT u.id, u.username, u.full_name, u.teacher_id, t.name AS canonical_name
               FROM users u JOIN teachers t ON t.id = u.teacher_id"""
        ).fetchall():
            if r["teacher_id"] in dup_tids:
                continue
            sync_linked_teacher_records(conn, teacher_id=r["teacher_id"], official_name=r["canonical_name"], user_id=r["id"])
            updated_users.append({"user_id": r["id"], "username": r["username"], "official_name": r["canonical_name"]})
        ef.log_audit(
            conn, user=actor_user, module_code="security", action="TEACHER_IDENTITY_SYNC_ALL",
            entity_type="users", entity_id="bulk",
            summary=f"Synchronized {len(updated_users)} teacher account(s) to canonical teachers.name",
            after={"count": len(updated_users)}, ip=ip,
        )
    elif action == "SYNC_USER_FROM_TEACHER":
        uid = int(b.get("user_id") or 0)
        u = conn.execute("SELECT id, username, full_name, teacher_id FROM users WHERE id=?", (uid,)).fetchone()
        if not u or not u["teacher_id"]:
            raise LookupError("Linked teacher user not found.")
        t = conn.execute("SELECT id, name FROM teachers WHERE id=?", (u["teacher_id"],)).fetchone()
        if not t:
            raise LookupError("Canonical teacher record not found.")
        sync_linked_teacher_records(conn, teacher_id=t["id"], official_name=t["name"], user_id=u["id"])
        conn.execute("DELETE FROM sessions WHERE user_id=?", (u["id"],))
        ef.log_audit(
            conn, user=actor_user, module_code="security", action="TEACHER_IDENTITY_SYNC",
            entity_type="users", entity_id=str(u["id"]),
            summary=f"Synced @{u['username']} to official teacher name '{t['name']}'",
            before={"full_name": u["full_name"]}, after={"full_name": t["name"]}, ip=ip,
        )
        updated_users.append({"user_id": u["id"], "username": u["username"], "official_name": t["name"]})
    else:
        uid = int(b.get("user_id") or 0)
        new_tid = int(b.get("teacher_id") or 0)
        u = conn.execute("SELECT id, username, role, full_name, teacher_id FROM users WHERE id=?", (uid,)).fetchone()
        if not u:
            raise LookupError("User account not found.")
        t = conn.execute("SELECT id, name FROM teachers WHERE id=?", (new_tid,)).fetchone()
        if not t:
            raise LookupError("Target teacher profile not found.")
        conflict = conn.execute("SELECT id, username FROM users WHERE teacher_id=? AND id<>?", (new_tid, uid)).fetchone()
        if conflict:
            raise ValueError(f"Teacher #{new_tid} ('{t['name']}') is already linked to user @{conflict['username']}.")

        old_tid = u["teacher_id"]
        if old_tid:
            try:
                conn.execute("UPDATE erp_staff_profiles SET user_id=NULL WHERE teacher_id=? AND user_id=?", (old_tid, uid))
            except sqlite3.OperationalError:
                pass
        conn.execute("UPDATE users SET teacher_id=?, full_name=?, role='teacher' WHERE id=?", (new_tid, t["name"], uid))
        sync_linked_teacher_records(conn, teacher_id=new_tid, official_name=t["name"], user_id=uid)
        conn.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
        ef.log_audit(
            conn, user=actor_user, module_code="security", action="TEACHER_IDENTITY_RELINK",
            entity_type="users", entity_id=str(uid),
            summary=f"Relinked @{u['username']} from teacher #{old_tid} to #{new_tid} ('{t['name']}')",
            before={"teacher_id": old_tid, "full_name": u["full_name"]},
            after={"teacher_id": new_tid, "full_name": t["name"]}, ip=ip,
        )
        updated_users.append({"user_id": uid, "username": u["username"], "teacher_id": new_tid, "official_name": t["name"]})

    conn.commit()
    return {"ok": True, "action": action, "updated": updated_users, "audit": audit_teacher_identities(conn)}
