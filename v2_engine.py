"""Automatic School Timetable System v2.0 Engine.

Implements:
  * Dual-Mode Engine (AUTO vs MANUAL) with triple enforcement (UI / API 409 MODE_LOCKED / DB guard)
  * Version Lifecycle (DRAFT -> VALIDATED -> PUBLISHED -> ARCHIVED) & Revision cloning
  * Switching Protocol (AUTO -> MANUAL identical snapshot; MANUAL -> AUTO archive & clear working grid)
  * Class Teacher Period-1 Rule Engine v2 (R-CT-1..R-CT-10, Capacity Law E-P1-CAP, E-CT-DUP, E-CT-AVAIL, E-CT-MAP)
  * Preflight Diagnostics, Deterministic Seeded Solver, Independent Validator & Candidate Filter
  * Absence Calendar & Substitution Records (without mutating base timetable)
"""
import hashlib
import json
import random
import sqlite3
import time

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
PERIODS = [1, 2, 3, 4, 5, 6, 7, 8]
ADMIN_ROLES = ("principal", "academic")
LOCKED_WORKFLOW_STATES = (
    "SUBMITTED_FOR_APPROVAL",
    "UNDER_PRINCIPAL_REVIEW",
    "APPROVED",
    "PUBLISHED",
    "SUPERSEDED",
    "WITHDRAWN",
    "ARCHIVED",
)


def _ensure_mutable_version(ver: dict) -> None:
    if ver["state"] == "PUBLISHED":
        raise V2Error(409, "Published version is immutable. Create a Revision first.", "PUBLISHED_IMMUTABLE")
    if ver["state"] in LOCKED_WORKFLOW_STATES:
        raise V2Error(
            409,
            f"Timetable version in state '{ver['state']}' is locked. Wait for Principal review or create a new Revision.",
            "STATE_LOCKED",
        )


class V2Error(Exception):
    def __init__(self, status: int, message: str, code: str = ""):
        super().__init__(message)
        self.status = status
        self.message = message
        self.code = code


def _one(conn, sql, args=()):
    r = conn.execute(sql, args).fetchone()
    return dict(r) if r else None


def _rows(conn, sql, args=()):
    return [dict(r) for r in conn.execute(sql, args).fetchall()]


def _is_p1_eligible_subject(sub_name: str, sub_type: str) -> bool:
    n = (sub_name or "").upper()
    t = (sub_type or "").lower()
    if t == "optional" or "PRACTICAL" in n or "LAB" in n or "SPORTS" in n or "GAMES" in n or "SCOUTS" in n or "YOGA" in n:
        return False
    return True


def _is_p4_plus_subject(sub_name: str, sub_type: str) -> bool:
    n = (sub_name or "").upper()
    return (sub_type or "").lower() == "optional" or "HINDI" in n or "GRAMMAR" in n


def compute_grid_hash(cells: list) -> str:
    canonical = sorted(
        (
            int(c["section_id"]),
            str(c.get("group_code") or "ALL"),
            int(c["day"]),
            int(c["period"]),
            int(c["subject_id"]) if c.get("subject_id") else 0,
            int(c["teacher_id"]) if c.get("teacher_id") else 0,
            str(c.get("room_label") or ""),
        )
        for c in cells
    )
    return hashlib.sha256(json.dumps(canonical).encode("utf-8")).hexdigest()[:16]


def ensure_v2_schema(conn: sqlite3.Connection):
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS v2_versions (
        id INTEGER PRIMARY KEY,
        name TEXT NOT NULL,
        session TEXT NOT NULL DEFAULT '2026-27',
        mode TEXT NOT NULL DEFAULT 'AUTO' CHECK (mode IN ('AUTO', 'MANUAL')),
        state TEXT NOT NULL DEFAULT 'DRAFT' CHECK (state IN ('DRAFT', 'VALIDATED', 'PUBLISHED', 'ARCHIVED')),
        parent_version_id INTEGER REFERENCES v2_versions(id),
        seed INTEGER NOT NULL DEFAULT 42,
        time_limit INTEGER NOT NULL DEFAULT 10,
        grid_hash TEXT NOT NULL DEFAULT '',
        created_by TEXT,
        approved_by TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS v2_cells (
        id INTEGER PRIMARY KEY,
        version_id INTEGER NOT NULL REFERENCES v2_versions(id) ON DELETE CASCADE,
        section_id INTEGER NOT NULL REFERENCES sections(id) ON DELETE CASCADE,
        group_code TEXT NOT NULL DEFAULT 'ALL',
        day INTEGER NOT NULL CHECK (day BETWEEN 0 AND 5),
        period INTEGER NOT NULL CHECK (period BETWEEN 1 AND 8),
        subject_id INTEGER REFERENCES subjects(id) ON DELETE SET NULL,
        teacher_id INTEGER REFERENCES teachers(id) ON DELETE SET NULL,
        room_label TEXT DEFAULT '',
        is_p1_locked INTEGER NOT NULL DEFAULT 0,
        updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(version_id, section_id, group_code, day, period)
    );
    CREATE TABLE IF NOT EXISTS v2_snapshots (
        id INTEGER PRIMARY KEY,
        version_id INTEGER NOT NULL REFERENCES v2_versions(id) ON DELETE CASCADE,
        snapshot_kind TEXT NOT NULL,
        snapshot_hash TEXT NOT NULL,
        cells_json TEXT NOT NULL,
        created_by TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS v2_mode_switch_logs (
        id INTEGER PRIMARY KEY,
        version_id INTEGER NOT NULL REFERENCES v2_versions(id) ON DELETE CASCADE,
        from_mode TEXT NOT NULL,
        to_mode TEXT NOT NULL,
        actor TEXT NOT NULL,
        reason TEXT NOT NULL,
        snapshot_hash TEXT NOT NULL,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS v2_teacher_unavailability (
        id INTEGER PRIMARY KEY,
        teacher_id INTEGER NOT NULL REFERENCES teachers(id) ON DELETE CASCADE,
        day INTEGER NOT NULL CHECK (day BETWEEN 0 AND 5),
        period INTEGER NOT NULL CHECK (period BETWEEN 1 AND 8),
        reason TEXT DEFAULT 'Marked unavailable',
        UNIQUE(teacher_id, day, period)
    );
    CREATE TABLE IF NOT EXISTS v2_absence_calendar (
        id INTEGER PRIMARY KEY,
        teacher_id INTEGER NOT NULL REFERENCES teachers(id) ON DELETE CASCADE,
        absence_date TEXT NOT NULL,
        period_range TEXT NOT NULL DEFAULT 'P1-P8',
        reason TEXT DEFAULT '',
        status TEXT NOT NULL DEFAULT 'APPROVED',
        approved_by TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS v2_substitutions (
        id INTEGER PRIMARY KEY,
        absence_id INTEGER REFERENCES v2_absence_calendar(id) ON DELETE CASCADE,
        absence_date TEXT NOT NULL,
        section_id INTEGER NOT NULL REFERENCES sections(id) ON DELETE CASCADE,
        period INTEGER NOT NULL CHECK (period BETWEEN 1 AND 8),
        original_teacher_id INTEGER NOT NULL REFERENCES teachers(id),
        substitute_teacher_id INTEGER NOT NULL REFERENCES teachers(id),
        reason TEXT DEFAULT '',
        approved_by TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS v2_rules (
        id INTEGER PRIMARY KEY,
        code TEXT NOT NULL UNIQUE,
        name TEXT NOT NULL,
        rule_class TEXT NOT NULL CHECK (rule_class IN ('HARD', 'SOFT', 'POLICY')),
        source TEXT NOT NULL CHECK (source IN ('OFFICIAL', 'SCHOOL')),
        weight INTEGER NOT NULL DEFAULT 0,
        enabled INTEGER NOT NULL DEFAULT 1,
        description TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS v2_audit_logs (
        id INTEGER PRIMARY KEY,
        version_id INTEGER REFERENCES v2_versions(id) ON DELETE CASCADE,
        actor TEXT NOT NULL,
        action TEXT NOT NULL,
        before_json TEXT DEFAULT '{}',
        after_json TEXT DEFAULT '{}',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS v2_history (
        id INTEGER PRIMARY KEY,
        version_id INTEGER NOT NULL REFERENCES v2_versions(id) ON DELETE CASCADE,
        seq INTEGER NOT NULL,
        action_label TEXT NOT NULL,
        actor TEXT NOT NULL,
        before_json TEXT NOT NULL,
        after_json TEXT NOT NULL,
        undone INTEGER NOT NULL DEFAULT 0,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS v2_proposals (
        id INTEGER PRIMARY KEY,
        version_id INTEGER NOT NULL REFERENCES v2_versions(id) ON DELETE CASCADE,
        operation TEXT NOT NULL,
        options_json TEXT NOT NULL DEFAULT '{}',
        proposed_cells_json TEXT NOT NULL,
        diff_json TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'APPLIED', 'REJECTED')),
        created_by TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    """)
    c_cols = {r[1] for r in conn.execute("PRAGMA table_info(v2_cells)").fetchall()}
    if "is_locked" not in c_cols:
        conn.execute("ALTER TABLE v2_cells ADD COLUMN is_locked INTEGER NOT NULL DEFAULT 0")
    if "origin" not in c_cols:
        conn.execute("ALTER TABLE v2_cells ADD COLUMN origin TEXT NOT NULL DEFAULT 'AUTO'")
    conn.execute("UPDATE v2_cells SET is_locked=1 WHERE is_p1_locked=1 AND is_locked=0")

    rules_seed = [
        ("H1", "Slot Coverage", "HARD", "SCHOOL", 0, "Every instructional slot covers active student groups without unintended overlaps."),
        ("H2", "Weekly Subject Demand (IX-X = 43)", "HARD", "OFFICIAL", 0, "ASSEB Division-I Class IX-X weekly period allocation totals 43 periods."),
        ("H3", "Teacher Non-Overlap", "HARD", "SCHOOL", 0, "A teacher cannot be assigned to two classes in the same day and period."),
        ("H4", "Room Non-Overlap", "HARD", "SCHOOL", 0, "A room or laboratory cannot host two classes simultaneously."),
        ("R-CT-1", "Class Teacher in Period 1", "HARD", "SCHOOL", 0, "School rule, mandatory: Period 1 of every working day is taught by the designated Class Teacher."),
        ("R-CT-4", "Class Teacher Uniqueness", "HARD", "SCHOOL", 0, "School rule, mandatory: A teacher can be Class Teacher of at most one class-section."),
        ("R-CT-7", "No Silent CT Substitution", "HARD", "SCHOOL", 0, "School rule, mandatory: If CT is unavailable at P1, generation fails cleanly; daily leave uses Substitution Records."),
        ("P4-RULE", "Optional / Hindi / Grammar in P4+", "SOFT", "SCHOOL", 8, "Recommended placement from Period 4 onward."),
        ("S-SPREAD", "Core Subjects in First Half", "SOFT", "OFFICIAL", 7, "ASSEB recommends Maths, Science, and Languages in early instructional periods."),
    ]
    for code, name, rclass, src, w, desc in rules_seed:
        conn.execute(
            "INSERT OR IGNORE INTO v2_rules (code, name, rule_class, source, weight, enabled, description) VALUES (?,?,?,?,?,1,?)",
            (code, name, rclass, src, w, desc),
        )

    if _one(conn, "SELECT COUNT(*) AS c FROM v2_versions")["c"] == 0:
        cur = conn.execute(
            "INSERT INTO v2_versions (name, session, mode, state, seed, time_limit, created_by) VALUES ('Timetable 2026-27 · R1', '2026-27', 'AUTO', 'DRAFT', 42, 10, 'system')"
        )
        vid = cur.lastrowid
        # Seed initial cells from secondary timetable
        sec_rows = _rows(conn, """
            SELECT tt.section_id, tt.day, tt.period, a.subject_id, a.teacher_id, COALESCE(s.room, '') AS room_label,
                   CASE WHEN tt.period = 1 AND s.class_teacher_id = a.teacher_id THEN 1 ELSE 0 END AS is_p1
            FROM timetable tt
            JOIN assignments a ON a.id = tt.assignment_id
            JOIN sections s ON s.id = tt.section_id
            JOIN classes c ON c.id = s.class_id
            WHERE COALESCE(c.wing, 'secondary') = 'secondary'
        """)
        for r in sec_rows:
            conn.execute(
                """INSERT OR IGNORE INTO v2_cells
                   (version_id, section_id, group_code, day, period, subject_id, teacher_id, room_label, is_p1_locked)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (vid, r["section_id"], "ALL", r["day"], r["period"], r["subject_id"], r["teacher_id"], r["room_label"], r["is_p1"]),
            )
        cells = _rows(conn, "SELECT * FROM v2_cells WHERE version_id=?", (vid,))
        gh = compute_grid_hash(cells)
        conn.execute("UPDATE v2_versions SET grid_hash=? WHERE id=?", (gh, vid))


def _secondary_sections(conn):
    return _rows(conn, """
        SELECT s.id, s.name AS section_name, s.room, s.class_teacher_id,
               c.id AS class_id, c.name AS class_name,
               COALESCE(t.name, '') AS ct_name
        FROM sections s
        JOIN classes c ON c.id = s.class_id
        LEFT JOIN teachers t ON t.id = s.class_teacher_id
        WHERE COALESCE(c.wing, 'secondary') = 'secondary'
        ORDER BY c.id, s.name
    """)


def preflight_v2(conn: sqlite3.Connection, version_id: int) -> dict:
    ver = _one(conn, "SELECT * FROM v2_versions WHERE id=?", (version_id,))
    if not ver:
        raise V2Error(404, "Timetable version not found.")

    sections = _secondary_sections(conn)
    errors = []
    warnings = []

    # 1. CT uniqueness (E-CT-DUP / R-CT-4)
    ct_map = {}
    for sec in sections:
        ct_id = sec.get("class_teacher_id")
        sec_lbl = f"{sec['class_name']} - {sec['section_name']}"
        if not ct_id:
            warnings.append({
                "code": "W-CT-NONE",
                "title": "No Class Teacher assigned",
                "affected": sec_lbl,
                "message": f"{sec_lbl} has no Class Teacher designated; P1 lock cannot be enforced until assigned.",
            })
            continue
        ct_map.setdefault(ct_id, []).append(sec_lbl)

    for ct_id, sec_list in ct_map.items():
        if len(sec_list) > 1:
            tname = (_one(conn, "SELECT name FROM teachers WHERE id=?", (ct_id,)) or {}).get("name", f"Teacher #{ct_id}")
            errors.append({
                "code": "E-CT-DUP",
                "title": "Duplicate Class Teacher across sections",
                "affected": tname,
                "message": f"{tname} is Class Teacher of {' and '.join(sec_list)}. Both need Period 1 at the same time.",
                "suggestion": "Assign a distinct Class Teacher to each section (Rule R-CT-4).",
            })

    # Unavailability lookup
    unavail = {
        (r["teacher_id"], r["day"], r["period"])
        for r in _rows(conn, "SELECT teacher_id, day, period FROM v2_teacher_unavailability")
    }

    # 2. Per-section Slot balance, P1 capacity (E-P1-CAP), CT availability (E-CT-AVAIL), and Mapping (E-CT-MAP)
    teacher_demands = {}
    for sec in sections:
        sec_lbl = f"{sec['class_name']} - {sec['section_name']}"
        asgs = _rows(conn, """
            SELECT a.*, sub.name AS subject_name, sub.subject_type, t.name AS teacher_name
            FROM assignments a
            JOIN subjects sub ON sub.id = a.subject_id
            JOIN teachers t ON t.id = a.teacher_id
            WHERE a.section_id=?
        """, (sec["id"],))
        non_opt_w = sum(int(a["periods_per_week"]) for a in asgs if (a.get("subject_type") or "").lower() != "optional")
        opt_band_w = max([int(a["periods_per_week"]) for a in asgs if (a.get("subject_type") or "").lower() == "optional"], default=0)
        effective_w = non_opt_w + opt_band_w
        total_w = sum(int(a["periods_per_week"]) for a in asgs)
        for a in asgs:
            teacher_demands[a["teacher_id"]] = teacher_demands.get(a["teacher_id"], 0) + int(a["periods_per_week"])

        if effective_w > 44:
            errors.append({
                "code": "E-SLOT-BAL",
                "title": "Weekly demand exceeds 44 instructional slots",
                "affected": sec_lbl,
                "message": f"{sec_lbl} requires {effective_w} distinct slots/week ({total_w} total lessons incl. parallel Optional), exceeding 44 slots.",
                "suggestion": "Reduce subject periods so distinct weekly slots fit within 44 periods (Mon–Fri P1–P8, Sat P1–P4).",
            })
        elif total_w == 0:
            warnings.append({
                "code": "W-NO-ASG",
                "title": "No subject assignments",
                "affected": sec_lbl,
                "message": f"{sec_lbl} has 0 assigned periods.",
            })

        ct_id = sec.get("class_teacher_id")
        if ct_id:
            # E-CT-AVAIL: CT unavailable at P1 on any working day 0..5
            for d in range(len(DAYS)):
                if (ct_id, d, 1) in unavail:
                    errors.append({
                        "code": "E-CT-AVAIL",
                        "title": "Class Teacher unavailable at Period 1",
                        "affected": f"{sec_lbl} ({sec['ct_name']})",
                        "message": f"{sec_lbl} Class Teacher ({sec['ct_name']}) is marked unavailable on {DAYS[d]} Period 1.",
                        "suggestion": "Clear P1 unavailability for the Class Teacher or record an approved Absence Calendar substitution instead.",
                    })

            # E-P1-CAP: sum of W[c,s] for P1-eligible subjects mapped to CT >= 6
            ct_p1_cap = sum(
                int(a["periods_per_week"])
                for a in asgs
                if a["teacher_id"] == ct_id and _is_p1_eligible_subject(a["subject_name"], a["subject_type"])
            )
            if asgs and ct_p1_cap < len(DAYS):
                errors.append({
                    "code": "E-P1-CAP",
                    "title": "Class Teacher Period 1 capacity shortfall",
                    "affected": sec_lbl,
                    "message": f"{sec_lbl}: Class Teacher ({sec['ct_name']}) has {ct_p1_cap} P1-eligible periods/week but needs {len(DAYS)} first periods.",
                    "suggestion": "Map another approved P1-eligible subject to the Class Teacher or choose another Class Teacher.",
                })

    # 3. Teacher weekly capacity check (44 max slots: Mon-Fri 8 + Sat 4)
    for tid, load in teacher_demands.items():
        avail_slots = 44 - sum(1 for d in range(6) for p in range(1, (5 if d == 5 else 9)) if (tid, d, p) in unavail)
        if load > avail_slots:
            tname = (_one(conn, "SELECT name FROM teachers WHERE id=?", (tid,)) or {}).get("name", f"Teacher #{tid}")
            errors.append({
                "code": "E-TCH-CAP",
                "title": "Teacher demand exceeds available slots",
                "affected": tname,
                "message": f"{tname} is assigned {load} periods/week but only {avail_slots} slots are available.",
                "suggestion": "Reassign some periods or reduce teacher unavailability.",
            })

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "sections_checked": len(sections),
    }


def validate_v2_grid(conn: sqlite3.Connection, version_id: int) -> dict:
    ver = _one(conn, "SELECT * FROM v2_versions WHERE id=?", (version_id,))
    if not ver:
        raise V2Error(404, "Timetable version not found.")

    cells = _rows(conn, """
        SELECT c.*, s.name AS section_name, cl.id AS class_id, cl.name AS class_name, s.class_teacher_id,
               sub.name AS subject_name, sub.code AS subject_code, sub.subject_type,
               t.name AS teacher_name
        FROM v2_cells c
        JOIN sections s ON s.id = c.section_id
        JOIN classes cl ON cl.id = s.class_id
        LEFT JOIN subjects sub ON sub.id = c.subject_id
        LEFT JOIN teachers t ON t.id = c.teacher_id
        WHERE c.version_id=?
    """, (version_id,))

    issues = []
    # Teacher non-overlap (H3) - allow combined same-class Optional band (e.g. Class X-A & X-B Hindi Optional)
    t_seen = {}
    r_seen = {}
    p1_seen = {}
    sec_day_sub = {}
    for c in cells:
        if not c["subject_id"] or not c["teacher_id"]:
            continue
        sec_lbl = f"{c['class_name']} - {c['section_name']}"
        tk = (c["teacher_id"], c["day"], c["period"])
        if tk in t_seen:
            prev = t_seen[tk]
            is_combined_opt = (
                (c.get("subject_type") or "").lower() == "optional"
                and (prev.get("subject_type") or "").lower() == "optional"
                and c["class_id"] == prev["class_id"]
                and c["subject_id"] == prev["subject_id"]
            )
            if not is_combined_opt:
                issues.append({
                    "severity": "CRITICAL",
                    "rule_id": "H3",
                    "message": f"Teacher clash: {c['teacher_name']} on {DAYS[c['day']]} P{c['period']} ({prev['sec_lbl']} and {sec_lbl}).",
                })
        else:
            t_seen[tk] = {"sec_lbl": sec_lbl, "class_id": c["class_id"], "subject_id": c["subject_id"], "subject_type": c.get("subject_type")}

        if c["room_label"]:
            rk = (c["room_label"], c["day"], c["period"])
            if rk in r_seen:
                issues.append({
                    "severity": "CRITICAL",
                    "rule_id": "H4",
                    "message": f"Room clash: {c['room_label']} on {DAYS[c['day']]} P{c['period']} ({r_seen[rk]} and {sec_lbl}).",
                })
            else:
                r_seen[rk] = sec_lbl

        if c["period"] == 1:
            p1_seen[(c["section_id"], c["day"])] = c
            if c["class_teacher_id"] and c["teacher_id"] != c["class_teacher_id"]:
                issues.append({
                    "severity": "CRITICAL",
                    "rule_id": "R-CT-1",
                    "message": f"{sec_lbl} {DAYS[c['day']]} P1 is taught by {c['teacher_name']} instead of designated Class Teacher.",
                })

        if c["period"] <= 3 and _is_p4_plus_subject(c["subject_name"], c["subject_type"]):
            issues.append({
                "severity": "WARNING",
                "rule_id": "P4-RULE",
                "message": f"{sec_lbl} {DAYS[c['day']]} P{c['period']}: {c['subject_name']} is recommended from Period 4 onward.",
            })

        dk = (c["section_id"], c["day"], c["subject_id"])
        sec_day_sub[dk] = sec_day_sub.get(dk, 0) + 1
        if sec_day_sub[dk] > 2:
            issues.append({
                "severity": "WARNING",
                "rule_id": "H6",
                "message": f"{sec_lbl} {DAYS[c['day']]}: {c['subject_name']} exceeds daily cap (2).",
            })

    sections = _secondary_sections(conn)
    total_slots = len(sections) * 44
    distinct_placed = len({(c["section_id"], c["day"], c["period"]) for c in cells if c["subject_id"] and c["teacher_id"]})
    placed_slots = sum(1 for c in cells if c["subject_id"] and c["teacher_id"])
    critical = sum(1 for i in issues if i["severity"] == "CRITICAL")
    warnings = sum(1 for i in issues if i["severity"] == "WARNING")
    return {
        "valid": critical == 0,
        "critical": critical,
        "warnings": warnings,
        "empty_slots": max(0, total_slots - distinct_placed),
        "placed_slots": placed_slots,
        "distinct_slots": distinct_placed,
        "issues": issues,
    }


def generate_v2(conn: sqlite3.Connection, version_id: int, actor: str, seed: int = 42, time_limit: int = 10) -> dict:
    ver = _one(conn, "SELECT * FROM v2_versions WHERE id=?", (version_id,))
    if not ver:
        raise V2Error(404, "Timetable version not found.")
    _ensure_mutable_version(ver)
    if ver["mode"] != "AUTO":
        raise V2Error(409, "Generate is disabled in MANUAL mode. Switch mode to AUTOMATIC to run the solver.", "MODE_LOCKED")

    pre = preflight_v2(conn, version_id)
    if not pre["ok"]:
        return {"status": "PREFLIGHT_FAILED", "preflight": pre}

    rng = random.Random(int(seed))
    sections = _secondary_sections(conn)
    unavail = {
        (r["teacher_id"], r["day"], r["period"])
        for r in _rows(conn, "SELECT teacher_id, day, period FROM v2_teacher_unavailability")
    }

    # Build demand items per section
    teacher_busy = set()
    grid = {}  # (sec_id, day, period) -> dict
    remaining_demands = []

    # Step 1: Fill Period 1 (R-CT-1..R-CT-8) deterministically
    for sec in sections:
        sid = sec["id"]
        ct_id = sec["class_teacher_id"]
        asgs = _rows(conn, """
            SELECT a.*, sub.name AS subject_name, sub.subject_type
            FROM assignments a
            JOIN subjects sub ON sub.id = a.subject_id
            WHERE a.section_id=?
            ORDER BY a.id
        """, (sid,))
        rem = {a["id"]: int(a["periods_per_week"]) for a in asgs}

        if ct_id:
            ct_asgs = [a for a in asgs if a["teacher_id"] == ct_id and _is_p1_eligible_subject(a["subject_name"], a["subject_type"])]
            for d in range(6):
                # Prefer round-robin spread among CT's P1-eligible subjects
                ct_asgs_avail = [a for a in ct_asgs if rem[a["id"]] > 0]
                if not ct_asgs_avail:
                    return {"status": "INFEASIBLE", "reason": f"E-P1-CAP: {sec['class_name']}-{sec['section_name']} ran out of CT P1 periods."}
                pick = ct_asgs_avail[d % len(ct_asgs_avail)]
                rem[pick["id"]] -= 1
                grid[(sid, d, 1)] = {
                    "section_id": sid, "day": d, "period": 1,
                    "subject_id": pick["subject_id"], "teacher_id": ct_id,
                    "room_label": sec["room"] or "", "is_p1_locked": 1,
                }
                teacher_busy.add((ct_id, d, 1))

        for a in asgs:
            for _ in range(rem[a["id"]]):
                remaining_demands.append((sid, sec["room"] or "", a))

    # Deterministic sort: harder subjects first (P4+ and higher load), seeded tie-break
    remaining_demands.sort(key=lambda item: (
        0 if _is_p4_plus_subject(item[2]["subject_name"], item[2]["subject_type"]) else 1,
        rng.random(),
    ))

    # Step 2: Place remaining periods across slots (prefer P4+ for Optional/Hindi/Grammar, P2-P4 for Core)
    daily_sub_cnt = {}
    for (sid, d, p), cell in grid.items():
        daily_sub_cnt[(sid, d, cell["subject_id"])] = daily_sub_cnt.get((sid, d, cell["subject_id"]), 0) + 1

    unplaced = []
    for sid, room_lbl, a in remaining_demands:
        tid = a["teacher_id"]
        sub_id = a["subject_id"]
        is_p4 = _is_p4_plus_subject(a["subject_name"], a["subject_type"])
        p_order = [4, 5, 6, 7, 8, 2, 3] if is_p4 else [2, 3, 4, 5, 6, 7, 8]

        candidates = []
        for d in range(6):
            for p in p_order:
                if (sid, d, p) in grid:
                    continue
                if (tid, d, p) in teacher_busy or (tid, d, p) in unavail:
                    continue
                dc = daily_sub_cnt.get((sid, d, sub_id), 0)
                if dc >= 2:
                    continue
                score = (dc * 10) + (100 if (is_p4 and p <= 3) else 0) + p_order.index(p)
                candidates.append((score, rng.random(), d, p))

        if not candidates:
            # Relax daily cap to 3 only if impossible at 2, else fail cleanly
            unplaced.append(f"{a['subject_name']} (Sec #{sid})")
            continue

        candidates.sort()
        _, _, best_d, best_p = candidates[0]
        grid[(sid, best_d, best_p)] = {
            "section_id": sid, "day": best_d, "period": best_p,
            "subject_id": sub_id, "teacher_id": tid,
            "room_label": room_lbl, "is_p1_locked": 0,
        }
        teacher_busy.add((tid, best_d, best_p))
        daily_sub_cnt[(sid, best_d, sub_id)] = daily_sub_cnt.get((sid, best_d, sub_id), 0) + 1

    conn.execute("DELETE FROM v2_cells WHERE version_id=?", (version_id,))
    for cell in grid.values():
        conn.execute(
            """INSERT INTO v2_cells
               (version_id, section_id, group_code, day, period, subject_id, teacher_id, room_label, is_p1_locked)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (version_id, cell["section_id"], "ALL", cell["day"], cell["period"],
             cell["subject_id"], cell["teacher_id"], cell["room_label"], cell["is_p1_locked"]),
        )

    cells_saved = _rows(conn, "SELECT * FROM v2_cells WHERE version_id=?", (version_id,))
    gh = compute_grid_hash(cells_saved)
    val = validate_v2_grid(conn, version_id)
    new_state = "VALIDATED" if val["valid"] and not unplaced else "DRAFT"
    conn.execute(
        "UPDATE v2_versions SET state=?, seed=?, time_limit=?, grid_hash=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
        (new_state, int(seed), int(time_limit), gh, version_id),
    )
    conn.execute(
        "INSERT INTO v2_audit_logs (version_id, actor, action, after_json) VALUES (?,?,?,?)",
        (version_id, actor, "GENERATE_AUTO", json.dumps({"seed": seed, "grid_hash": gh, "placed": len(cells_saved), "unplaced": len(unplaced)})),
    )
    return {
        "status": "OPTIMAL" if not unplaced and val["valid"] else "FEASIBLE",
        "placed": len(cells_saved),
        "unplaced": unplaced,
        "grid_hash": gh,
        "state": new_state,
        "validation": val,
    }


def switch_mode_v2(conn: sqlite3.Connection, version_id: int, to_mode: str, confirm_text: str, reason: str, actor: str, role: str) -> dict:
    if role not in ADMIN_ROLES:
        raise V2Error(403, "Only an Administrator can switch timetable mode.")
    ver = _one(conn, "SELECT * FROM v2_versions WHERE id=?", (version_id,))
    if not ver:
        raise V2Error(404, "Timetable version not found.")
    if ver["state"] not in ("DRAFT", "VALIDATED"):
        raise V2Error(409, f"Cannot switch mode in state '{ver['state']}'. Create a Revision in DRAFT first.", "STATE_LOCKED")
    to_mode = (to_mode or "").upper().strip()
    if to_mode not in ("AUTO", "MANUAL"):
        raise V2Error(400, "Mode must be AUTO or MANUAL.")
    if to_mode == ver["mode"]:
        return {"unchanged": True, "version": ver}
    if (confirm_text or "").strip() != ver["name"]:
        raise V2Error(400, f"Typed confirmation must match version name '{ver['name']}'.")
    if not (reason or "").strip():
        raise V2Error(400, "A reason note is required for the mode switch audit log.")

    cells = _rows(conn, "SELECT * FROM v2_cells WHERE version_id=?", (version_id,))
    snap_hash = compute_grid_hash(cells)
    from_mode = ver["mode"]

    if from_mode == "AUTO" and to_mode == "MANUAL":
        conn.execute(
            "INSERT INTO v2_snapshots (version_id, snapshot_kind, snapshot_hash, cells_json, created_by) VALUES (?,?,?,?,?)",
            (version_id, "AUTO_TO_MANUAL", snap_hash, json.dumps(cells), actor),
        )
        new_hash = snap_hash
    else:
        # MANUAL -> AUTO: archive manual grid, clear working grid, re-derive empty P1 locks
        conn.execute(
            "INSERT INTO v2_snapshots (version_id, snapshot_kind, snapshot_hash, cells_json, created_by) VALUES (?,?,?,?,?)",
            (version_id, "MANUAL_TO_AUTO", snap_hash, json.dumps(cells), actor),
        )
        conn.execute("DELETE FROM v2_cells WHERE version_id=?", (version_id,))
        new_hash = compute_grid_hash([])

    conn.execute(
        "UPDATE v2_versions SET mode=?, state='DRAFT', grid_hash=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
        (to_mode, new_hash, version_id),
    )
    conn.execute(
        "INSERT INTO v2_mode_switch_logs (version_id, from_mode, to_mode, actor, reason, snapshot_hash) VALUES (?,?,?,?,?,?)",
        (version_id, from_mode, to_mode, actor, reason.strip(), snap_hash),
    )
    conn.execute(
        "INSERT INTO v2_audit_logs (version_id, actor, action, before_json, after_json) VALUES (?,?,?,?,?)",
        (version_id, actor, "MODE_SWITCH", json.dumps({"mode": from_mode, "hash": snap_hash}), json.dumps({"mode": to_mode, "hash": new_hash, "reason": reason})),
    )
    return {"version": _one(conn, "SELECT * FROM v2_versions WHERE id=?", (version_id,)), "snapshot_hash": snap_hash}


def manual_place_v2(conn: sqlite3.Connection, version_id: int, section_id: int, day: int, period: int,
                    subject_id, teacher_id, room_label: str, actor: str, group_code: str = "ALL") -> dict:
    ver = _one(conn, "SELECT * FROM v2_versions WHERE id=?", (version_id,))
    if not ver:
        raise V2Error(404, "Timetable version not found.")
    _ensure_mutable_version(ver)
    if ver["mode"] != "MANUAL":
        raise V2Error(409, "Grid is read-only in AUTOMATIC mode. Switch to MANUAL mode to edit cells.", "MODE_LOCKED")

    sec = _one(conn, "SELECT s.*, c.name AS class_name FROM sections s JOIN classes c ON c.id=s.class_id WHERE s.id=?", (section_id,))
    if not sec:
        raise V2Error(404, "Section not found.")

    if not subject_id or not teacher_id:
        conn.execute(
            "DELETE FROM v2_cells WHERE version_id=? AND section_id=? AND group_code=? AND day=? AND period=?",
            (version_id, section_id, group_code, day, period),
        )
    else:
        sub = _one(conn, "SELECT * FROM subjects WHERE id=?", (int(subject_id),))
        tch = _one(conn, "SELECT * FROM teachers WHERE id=?", (int(teacher_id),))
        if not sub or not tch:
            raise V2Error(404, "Subject or teacher not found.")

        # R-CT-1: P1 locked to Class Teacher + E(c)
        if int(period) == 1 and sec.get("class_teacher_id"):
            if int(teacher_id) != int(sec["class_teacher_id"]):
                ct = _one(conn, "SELECT name FROM teachers WHERE id=?", (sec["class_teacher_id"],))
                raise V2Error(409, f"Period 1 is locked to Class Teacher ({ct['name'] if ct else 'CT'}). Rule R-CT-1.", "P1_LOCKED")
            if not _is_p1_eligible_subject(sub["name"], sub["subject_type"]):
                raise V2Error(409, f"{sub['name']} is not P1-eligible (Rule R-CT-2).", "P1_INELIGIBLE")

        # H3: Teacher conflict in same (day, period)
        clash = _one(conn, """
            SELECT c.section_id, cl.name || ' - ' || s.name AS sec_label
            FROM v2_cells c
            JOIN sections s ON s.id = c.section_id
            JOIN classes cl ON cl.id = s.class_id
            WHERE c.version_id=? AND c.teacher_id=? AND c.day=? AND c.period=? AND c.section_id<>?
        """, (version_id, int(teacher_id), int(day), int(period), int(section_id)))
        if clash:
            raise V2Error(409, f"Teacher conflict: {tch['name']} is already assigned to {clash['sec_label']} on {DAYS[int(day)]} P{period}.", "TEACHER_CLASH")

        is_p1 = 1 if (int(period) == 1 and sec.get("class_teacher_id") == int(teacher_id)) else 0
        conn.execute(
            """INSERT INTO v2_cells (version_id, section_id, group_code, day, period, subject_id, teacher_id, room_label, is_p1_locked, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,CURRENT_TIMESTAMP)
               ON CONFLICT(version_id, section_id, group_code, day, period)
               DO UPDATE SET subject_id=excluded.subject_id, teacher_id=excluded.teacher_id,
                             room_label=excluded.room_label, is_p1_locked=excluded.is_p1_locked, updated_at=CURRENT_TIMESTAMP""",
            (version_id, section_id, group_code, int(day), int(period), int(subject_id), int(teacher_id), room_label or sec.get("room") or "", is_p1),
        )

    cells = _rows(conn, "SELECT * FROM v2_cells WHERE version_id=?", (version_id,))
    gh = compute_grid_hash(cells)
    # Any edit drops VALIDATED back to DRAFT
    conn.execute("UPDATE v2_versions SET state='DRAFT', grid_hash=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (gh, version_id))
    return {"grid_hash": gh, "validation": validate_v2_grid(conn, version_id)}


def candidates_v2(conn: sqlite3.Connection, version_id: int, section_id: int, day: int, period: int) -> dict:
    sec = _one(conn, "SELECT * FROM sections WHERE id=?", (section_id,))
    if not sec:
        raise V2Error(404, "Section not found.")
    asgs = _rows(conn, """
        SELECT a.*, sub.name AS subject_name, sub.code AS subject_code, sub.subject_type, t.name AS teacher_name
        FROM assignments a
        JOIN subjects sub ON sub.id = a.subject_id
        JOIN teachers t ON t.id = a.teacher_id
        WHERE a.section_id=?
    """, (section_id,))
    busy = {
        r["teacher_id"]: r["sec_label"]
        for r in _rows(conn, """
            SELECT c.teacher_id, cl.name || ' - ' || s.name AS sec_label
            FROM v2_cells c
            JOIN sections s ON s.id = c.section_id
            JOIN classes cl ON cl.id = s.class_id
            WHERE c.version_id=? AND c.day=? AND c.period=? AND c.section_id<>? AND c.teacher_id IS NOT NULL
        """, (version_id, int(day), int(period), int(section_id)))
    }
    used = {}
    for r in _rows(conn, "SELECT subject_id, COUNT(*) AS cnt FROM v2_cells WHERE version_id=? AND section_id=? GROUP BY subject_id", (version_id, section_id)):
        used[r["subject_id"]] = r["cnt"]

    out = []
    for a in asgs:
        reason = ""
        valid = True
        if int(period) == 1 and sec.get("class_teacher_id"):
            if int(a["teacher_id"]) != int(sec["class_teacher_id"]):
                valid = False; reason = "P1 locked to Class Teacher (R-CT-1)"
            elif not _is_p1_eligible_subject(a["subject_name"], a["subject_type"]):
                valid = False; reason = "Not P1-eligible (R-CT-2)"
        if valid and a["teacher_id"] in busy:
            valid = False; reason = f"Teacher busy in {busy[a['teacher_id']]}, P{period}"
        out.append({
            "subject_id": a["subject_id"],
            "subject_name": a["subject_name"],
            "subject_code": a["subject_code"],
            "teacher_id": a["teacher_id"],
            "teacher_name": a["teacher_name"],
            "placed": used.get(a["subject_id"], 0),
            "required": a["periods_per_week"],
            "valid": valid,
            "reason": reason,
        })
    return {"candidates": out}


def transition_v2(conn: sqlite3.Connection, version_id: int, action: str, actor: str, role: str) -> dict:
    ver = _one(conn, "SELECT * FROM v2_versions WHERE id=?", (version_id,))
    if not ver:
        raise V2Error(404, "Version not found.")
    action = (action or "").lower().strip()
    if action == "validate":
        _ensure_mutable_version(ver)
        val = validate_v2_grid(conn, version_id)
        if not val["valid"]:
            return {"ok": False, "validation": val, "state": ver["state"]}
        conn.execute("UPDATE v2_versions SET state='VALIDATED', updated_at=CURRENT_TIMESTAMP WHERE id=?", (version_id,))
        return {"ok": True, "validation": val, "state": "VALIDATED"}
    if action == "publish":
        if role != "principal":
            raise V2Error(403, "Head of Institution (Principal) approval is required to publish.")
        val = validate_v2_grid(conn, version_id)
        if val["critical"] > 0:
            raise V2Error(409, f"Cannot publish with {val['critical']} critical violations.", "CRITICAL_VIOLATIONS")
        conn.execute(
            "UPDATE v2_versions SET state='PUBLISHED', approved_by=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (actor, version_id),
        )
        conn.execute(
            "INSERT INTO v2_audit_logs (version_id, actor, action, after_json) VALUES (?,?,?,?)",
            (version_id, actor, "PUBLISH", json.dumps({"warnings": val["warnings"]})),
        )
        return {"ok": True, "state": "PUBLISHED", "validation": val}
    if action == "revision":
        cnt = _one(conn, "SELECT COUNT(*) AS c FROM v2_versions")["c"] + 1
        cur = conn.execute(
            "INSERT INTO v2_versions (name, session, mode, state, parent_version_id, seed, time_limit, grid_hash, created_by) VALUES (?,?,?,?,?,?,?,?,?)",
            (f"Timetable {ver['session']} · R{cnt}", ver["session"], ver["mode"], "DRAFT", version_id, ver["seed"], ver["time_limit"], ver["grid_hash"], actor),
        )
        new_id = cur.lastrowid
        for c in _rows(conn, "SELECT * FROM v2_cells WHERE version_id=?", (version_id,)):
            conn.execute(
                """INSERT INTO v2_cells (version_id, section_id, group_code, day, period, subject_id, teacher_id, room_label, is_p1_locked)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (new_id, c["section_id"], c["group_code"], c["day"], c["period"], c["subject_id"], c["teacher_id"], c["room_label"], c["is_p1_locked"]),
            )
        return {"ok": True, "version": _one(conn, "SELECT * FROM v2_versions WHERE id=?", (new_id,))}
    raise V2Error(400, "Invalid transition action.")


def derived_teacher_view_v2(conn: sqlite3.Connection, version_id: int) -> list:
    """Strictly derived read-only teacher projection from v2_cells."""
    return _rows(conn, """
        SELECT t.id AS teacher_id, t.name AS teacher_name, c.day, c.period,
               cl.name || ' - ' || s.name AS section_label, sub.name AS subject_name, sub.code AS subject_code
        FROM v2_cells c
        JOIN teachers t ON t.id = c.teacher_id
        JOIN sections s ON s.id = c.section_id
        JOIN classes cl ON cl.id = s.class_id
        JOIN subjects sub ON sub.id = c.subject_id
        WHERE c.version_id=?
        ORDER BY t.name, c.day, c.period
    """, (version_id,))


# --------------------------------------------------------------------------- Hybrid Engine (Continuous Grid, Locks, Preview & Undo/Redo)
def _snapshot_cells(conn: sqlite3.Connection, version_id: int) -> list:
    return _rows(conn, """
        SELECT section_id, group_code, day, period, subject_id, teacher_id,
               room_label, is_p1_locked, COALESCE(is_locked, 0) AS is_locked,
               COALESCE(origin, 'AUTO') AS origin
        FROM v2_cells WHERE version_id=?
        ORDER BY section_id, day, period
    """, (version_id,))


def _sync_v2_to_live_timetable(conn: sqlite3.Connection, version_id: int):
    """Keep live Secondary `timetable` table synchronized with active v2_cells."""
    latest = _one(conn, "SELECT id FROM v2_versions ORDER BY id DESC LIMIT 1")
    if not latest or latest["id"] != int(version_id):
        return
    sec_ids = [s["id"] for s in _secondary_sections(conn)]
    if not sec_ids:
        return
    marks = ",".join("?" * len(sec_ids))
    conn.execute(f"DELETE FROM timetable WHERE section_id IN ({marks})", sec_ids)
    cells = _rows(conn, "SELECT * FROM v2_cells WHERE version_id=? AND subject_id IS NOT NULL AND teacher_id IS NOT NULL", (version_id,))
    for c in cells:
        asg = _one(conn, "SELECT id FROM assignments WHERE section_id=? AND subject_id=? AND teacher_id=? LIMIT 1",
                   (c["section_id"], c["subject_id"], c["teacher_id"]))
        if not asg:
            asg = _one(conn, "SELECT id FROM assignments WHERE section_id=? AND subject_id=? LIMIT 1",
                       (c["section_id"], c["subject_id"]))
        if asg:
            conn.execute(
                "INSERT OR REPLACE INTO timetable (section_id, day, period, assignment_id, teacher_id) VALUES (?,?,?,?,?)",
                (c["section_id"], c["day"], c["period"], asg["id"], c["teacher_id"]),
            )


def _restore_cells(conn: sqlite3.Connection, version_id: int, cells: list):
    conn.execute("DELETE FROM v2_cells WHERE version_id=?", (version_id,))
    for c in cells:
        conn.execute(
            """INSERT INTO v2_cells
               (version_id, section_id, group_code, day, period, subject_id, teacher_id, room_label, is_p1_locked, is_locked, origin)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (version_id, int(c["section_id"]), c.get("group_code") or "ALL", int(c["day"]), int(c["period"]),
             c.get("subject_id"), c.get("teacher_id"), c.get("room_label") or "",
             int(c.get("is_p1_locked") or 0), int(c.get("is_locked") or 0), c.get("origin") or "AUTO"),
        )
    gh = compute_grid_hash(cells)
    conn.execute("UPDATE v2_versions SET grid_hash=?, state='DRAFT', updated_at=CURRENT_TIMESTAMP WHERE id=?", (gh, version_id))
    _sync_v2_to_live_timetable(conn, version_id)
    return gh


def _push_history(conn: sqlite3.Connection, version_id: int, label: str, actor: str, before_cells: list, after_cells: list):
    conn.execute("DELETE FROM v2_history WHERE version_id=? AND undone=1", (version_id,))
    seq = (_one(conn, "SELECT COALESCE(MAX(seq),0) AS s FROM v2_history WHERE version_id=?", (version_id,)) or {"s": 0})["s"] + 1
    conn.execute(
        "INSERT INTO v2_history (version_id, seq, action_label, actor, before_json, after_json, undone) VALUES (?,?,?,?,?,?,0)",
        (version_id, seq, label, actor, json.dumps(before_cells), json.dumps(after_cells)),
    )


def hybrid_history_status(conn: sqlite3.Connection, version_id: int) -> dict:
    items = _rows(conn, "SELECT id, seq, action_label, actor, undone, created_at FROM v2_history WHERE version_id=? ORDER BY seq DESC LIMIT 25", (version_id,))
    can_undo = any(i["undone"] == 0 for i in items)
    can_redo = any(i["undone"] == 1 for i in items)
    return {"can_undo": can_undo, "can_redo": can_redo, "items": items}


def hybrid_undo(conn: sqlite3.Connection, version_id: int, actor: str) -> dict:
    row = _one(conn, "SELECT * FROM v2_history WHERE version_id=? AND undone=0 ORDER BY seq DESC LIMIT 1", (version_id,))
    if not row:
        raise V2Error(400, "Nothing to undo.")
    before_cells = json.loads(row["before_json"])
    gh = _restore_cells(conn, version_id, before_cells)
    conn.execute("UPDATE v2_history SET undone=1 WHERE id=?", (row["id"],))
    return {"action_label": row["action_label"], "grid_hash": gh, "validation": validate_v2_grid(conn, version_id), "history": hybrid_history_status(conn, version_id)}


def hybrid_redo(conn: sqlite3.Connection, version_id: int, actor: str) -> dict:
    row = _one(conn, "SELECT * FROM v2_history WHERE version_id=? AND undone=1 ORDER BY seq ASC LIMIT 1", (version_id,))
    if not row:
        raise V2Error(400, "Nothing to redo.")
    after_cells = json.loads(row["after_json"])
    gh = _restore_cells(conn, version_id, after_cells)
    conn.execute("UPDATE v2_history SET undone=0 WHERE id=?", (row["id"],))
    return {"action_label": row["action_label"], "grid_hash": gh, "validation": validate_v2_grid(conn, version_id), "history": hybrid_history_status(conn, version_id)}


def hybrid_switch_mode(conn: sqlite3.Connection, version_id: int, to_mode: str, actor: str) -> dict:
    """Frictionless Hybrid Mode Switch: preserves 100% of current timetable data & manual edits."""
    ver = _one(conn, "SELECT * FROM v2_versions WHERE id=?", (version_id,))
    if not ver:
        raise V2Error(404, "Timetable version not found.")
    _ensure_mutable_version(ver)
    to_mode = (to_mode or "").upper().strip()
    if to_mode not in ("AUTO", "MANUAL"):
        raise V2Error(400, "Mode must be AUTO or MANUAL.")
    if ver["mode"] != to_mode:
        conn.execute("UPDATE v2_versions SET mode=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (to_mode, version_id))
        conn.execute(
            "INSERT INTO v2_mode_switch_logs (version_id, from_mode, to_mode, actor, reason, snapshot_hash) VALUES (?,?,?,?,?,?)",
            (version_id, ver["mode"], to_mode, actor, "Hybrid mode switch (timetable preserved)", ver["grid_hash"]),
        )
    return {"version": _one(conn, "SELECT * FROM v2_versions WHERE id=?", (version_id,))}


def hybrid_manual_edit(conn: sqlite3.Connection, version_id: int, section_id: int, day: int, period: int,
                       subject_id, teacher_id, room_label: str, actor: str, is_locked=None) -> dict:
    """Unrestricted Manual Edit: saves entry, records Undo history, returns non-blocking conflict warnings + suggestions."""
    ver = _one(conn, "SELECT * FROM v2_versions WHERE id=?", (version_id,))
    if not ver:
        raise V2Error(404, "Timetable version not found.")
    _ensure_mutable_version(ver)
    sec = _one(conn, "SELECT s.*, s.name AS section_name, c.name AS class_name FROM sections s JOIN classes c ON c.id=s.class_id WHERE s.id=?", (int(section_id),))
    if not sec:
        raise V2Error(404, "Section not found.")

    before_cells = _snapshot_cells(conn, version_id)
    sec_lbl = f"{sec['class_name']} - {sec['section_name']}"

    if not subject_id or not teacher_id:
        conn.execute(
            "DELETE FROM v2_cells WHERE version_id=? AND section_id=? AND group_code='ALL' AND day=? AND period=?",
            (version_id, int(section_id), int(day), int(period)),
        )
        label = f"Cleared {sec_lbl} {DAYS[int(day)]} P{period}"
    else:
        sub = _one(conn, "SELECT * FROM subjects WHERE id=?", (int(subject_id),))
        tch = _one(conn, "SELECT * FROM teachers WHERE id=?", (int(teacher_id),))
        if not sub or not tch:
            raise V2Error(404, "Subject or teacher not found.")
        cur_cell = _one(conn, "SELECT is_locked FROM v2_cells WHERE version_id=? AND section_id=? AND group_code='ALL' AND day=? AND period=?",
                        (version_id, int(section_id), int(day), int(period)))
        lock_val = int(is_locked) if is_locked is not None else (int(cur_cell["is_locked"]) if cur_cell else 0)
        is_p1 = 1 if (int(period) == 1 and sec.get("class_teacher_id") == int(teacher_id)) else 0
        conn.execute(
            """INSERT INTO v2_cells (version_id, section_id, group_code, day, period, subject_id, teacher_id, room_label, is_p1_locked, is_locked, origin, updated_at)
               VALUES (?,?,?,?,?,?,?,?,?,?, 'MANUAL', CURRENT_TIMESTAMP)
               ON CONFLICT(version_id, section_id, group_code, day, period)
               DO UPDATE SET subject_id=excluded.subject_id, teacher_id=excluded.teacher_id,
                             room_label=excluded.room_label, is_p1_locked=excluded.is_p1_locked,
                             is_locked=excluded.is_locked, origin='MANUAL', updated_at=CURRENT_TIMESTAMP""",
            (version_id, int(section_id), "ALL", int(day), int(period), int(subject_id), int(teacher_id), room_label or sec.get("room") or "", is_p1, lock_val),
        )
        label = f"Edited {sec_lbl} {DAYS[int(day)]} P{period} ({sub['name']})"

    after_cells = _snapshot_cells(conn, version_id)
    gh = compute_grid_hash(after_cells)
    conn.execute("UPDATE v2_versions SET grid_hash=?, state='DRAFT', updated_at=CURRENT_TIMESTAMP WHERE id=?", (gh, version_id))
    _sync_v2_to_live_timetable(conn, version_id)
    _push_history(conn, version_id, label, actor, before_cells, after_cells)

    val = validate_v2_grid(conn, version_id)
    # Build suggested solutions for any detected clash at this slot
    suggestions = []
    if subject_id and teacher_id:
        for iss in val["issues"]:
            if DAYS[int(day)] in iss["message"] and f"P{period}" in iss["message"]:
                # Find free periods for this teacher on the same day
                busy_ps = {r["period"] for r in _rows(conn, "SELECT period FROM v2_cells WHERE version_id=? AND teacher_id=? AND day=?", (version_id, int(teacher_id), int(day)))}
                free_ps = [f"P{p}" for p in range(1, 9) if p not in busy_ps]
                if free_ps:
                    suggestions.append(f"Move to a free period on {DAYS[int(day)]}: {', '.join(free_ps[:3])}.")
                suggestions.append("Or select another available teacher, or ignore the warning and retain.")
                break

    return {"ok": True, "grid_hash": gh, "validation": val, "suggestions": suggestions, "history": hybrid_history_status(conn, version_id)}


def hybrid_swap_cells(conn: sqlite3.Connection, version_id: int, a_sec: int, a_day: int, a_per: int,
                      b_sec: int, b_day: int, b_per: int, actor: str) -> dict:
    before_cells = _snapshot_cells(conn, version_id)
    ca = _one(conn, "SELECT * FROM v2_cells WHERE version_id=? AND section_id=? AND group_code='ALL' AND day=? AND period=?", (version_id, a_sec, a_day, a_per))
    cb = _one(conn, "SELECT * FROM v2_cells WHERE version_id=? AND section_id=? AND group_code='ALL' AND day=? AND period=?", (version_id, b_sec, b_day, b_per))
    conn.execute("DELETE FROM v2_cells WHERE version_id=? AND ((section_id=? AND day=? AND period=?) OR (section_id=? AND day=? AND period=?))",
                 (version_id, a_sec, a_day, a_per, b_sec, b_day, b_per))
    if cb:
        conn.execute(
            "INSERT INTO v2_cells (version_id, section_id, group_code, day, period, subject_id, teacher_id, room_label, is_p1_locked, is_locked, origin) VALUES (?,?,?,?,?,?,?,?,?,?, 'MANUAL')",
            (version_id, a_sec, "ALL", a_day, a_per, cb["subject_id"], cb["teacher_id"], cb["room_label"], cb["is_p1_locked"], cb.get("is_locked") or 0),
        )
    if ca:
        conn.execute(
            "INSERT INTO v2_cells (version_id, section_id, group_code, day, period, subject_id, teacher_id, room_label, is_p1_locked, is_locked, origin) VALUES (?,?,?,?,?,?,?,?,?,?, 'MANUAL')",
            (version_id, b_sec, "ALL", b_day, b_per, ca["subject_id"], ca["teacher_id"], ca["room_label"], ca["is_p1_locked"], ca.get("is_locked") or 0),
        )
    after_cells = _snapshot_cells(conn, version_id)
    gh = compute_grid_hash(after_cells)
    conn.execute("UPDATE v2_versions SET grid_hash=?, state='DRAFT', updated_at=CURRENT_TIMESTAMP WHERE id=?", (gh, version_id))
    _sync_v2_to_live_timetable(conn, version_id)
    _push_history(conn, version_id, f"Swapped {DAYS[a_day]} P{a_per} <-> {DAYS[b_day]} P{b_per}", actor, before_cells, after_cells)
    return {"ok": True, "grid_hash": gh, "validation": validate_v2_grid(conn, version_id), "history": hybrid_history_status(conn, version_id)}


def hybrid_toggle_lock(conn: sqlite3.Connection, version_id: int, section_id: int, day: int, period: int, locked: bool, actor: str) -> dict:
    before_cells = _snapshot_cells(conn, version_id)
    cur = conn.execute(
        "UPDATE v2_cells SET is_locked=?, updated_at=CURRENT_TIMESTAMP WHERE version_id=? AND section_id=? AND group_code='ALL' AND day=? AND period=?",
        (1 if locked else 0, version_id, int(section_id), int(day), int(period)),
    )
    if cur.rowcount == 0:
        raise V2Error(404, "No assignment in this slot to lock/unlock.")
    after_cells = _snapshot_cells(conn, version_id)
    _push_history(conn, version_id, f"{'Locked' if locked else 'Unlocked'} {DAYS[int(day)]} P{period}", actor, before_cells, after_cells)
    return {"ok": True, "is_locked": bool(locked), "history": hybrid_history_status(conn, version_id)}


def hybrid_propose_automation(conn: sqlite3.Connection, version_id: int, operation: str, options: dict, actor: str) -> dict:
    """Propose automated changes without mutating v2_cells; respects all Locked cells & preserves Manual cells."""
    ver = _one(conn, "SELECT * FROM v2_versions WHERE id=?", (version_id,))
    if not ver:
        raise V2Error(404, "Timetable version not found.")

    op = (operation or "fill_empty").lower().strip()
    preserve_manual = bool(options.get("preserve_manual", True))
    target_sections = set(int(x) for x in (options.get("section_ids") or []))
    target_days = set(int(x) for x in (options.get("days") or []))
    seed = int(options.get("seed") or ver["seed"] or 42)
    rng = random.Random(seed)

    sections = _secondary_sections(conn)
    sec_map = {s["id"]: s for s in sections}
    sub_names = {r["id"]: r["name"] for r in _rows(conn, "SELECT id, name FROM subjects")}
    tch_names = {r["id"]: r["name"] for r in _rows(conn, "SELECT id, name FROM teachers")}
    unavail = {(r["teacher_id"], r["day"], r["period"]) for r in _rows(conn, "SELECT teacher_id, day, period FROM v2_teacher_unavailability")}

    current_cells = _snapshot_cells(conn, version_id)
    cur_map = {(c["section_id"], c["day"], c["period"]): dict(c) for c in current_cells}

    # Decide which cells are FIXED (cannot be moved by this operation)
    fixed_map = {}
    for k, c in cur_map.items():
        sid, d, p = k
        is_locked = bool(c.get("is_locked"))
        is_manual = (c.get("origin") == "MANUAL")
        if is_locked:
            fixed_map[k] = c
        elif op == "fill_empty":
            fixed_map[k] = c
        elif op == "selected_classes" and target_sections and sid not in target_sections:
            fixed_map[k] = c
        elif op == "selected_days" and target_days and d not in target_days:
            fixed_map[k] = c
        elif op in ("optimise_existing", "resolve_conflicts", "balance_teachers", "balance_subjects") and preserve_manual and is_manual:
            fixed_map[k] = c
        elif op == "full_regen" and preserve_manual and is_manual:
            fixed_map[k] = c

    # Track already-used teacher slots & remaining subject demands
    proposed_map = dict(fixed_map)
    teacher_busy = {(c["teacher_id"], c["day"], c["period"]) for c in proposed_map.values() if c.get("teacher_id")}
    placed_counts = {}
    daily_sub = {}
    for c in proposed_map.values():
        if c.get("subject_id"):
            placed_counts[(c["section_id"], c["subject_id"])] = placed_counts.get((c["section_id"], c["subject_id"]), 0) + 1
            daily_sub[(c["section_id"], c["day"], c["subject_id"])] = daily_sub.get((c["section_id"], c["day"], c["subject_id"]), 0) + 1

    # Gather missing demands per section
    demands = []
    for sec in sections:
        sid = sec["id"]
        if op == "selected_classes" and target_sections and sid not in target_sections:
            continue
        asgs = _rows(conn, """
            SELECT a.*, sub.name AS subject_name, sub.subject_type
            FROM assignments a JOIN subjects sub ON sub.id=a.subject_id
            WHERE a.section_id=?
        """, (sid,))
        for a in asgs:
            need = int(a["periods_per_week"]) - placed_counts.get((sid, a["subject_id"]), 0)
            for _ in range(max(0, need)):
                demands.append((sid, sec.get("room") or "", a))

    rng.shuffle(demands)
    allowed_days = sorted(target_days) if (op == "selected_days" and target_days) else list(range(6))

    for sid, room_lbl, a in demands:
        tid = a["teacher_id"]
        sub_id = a["subject_id"]
        is_p4 = _is_p4_plus_subject(a["subject_name"], a["subject_type"])
        p_order = [4, 5, 6, 7, 8, 2, 3, 1] if is_p4 else [1, 2, 3, 4, 5, 6, 7, 8]
        best = None
        for d in allowed_days:
            for p in p_order:
                if (sid, d, p) in proposed_map:
                    continue
                if (tid, d, p) in teacher_busy or (tid, d, p) in unavail:
                    continue
                dc = daily_sub.get((sid, d, sub_id), 0)
                if dc >= 2:
                    continue
                score = (dc * 10) + (100 if (is_p4 and p <= 3) else 0) + p_order.index(p)
                cand = (score, rng.random(), d, p)
                if best is None or cand < best:
                    best = cand
        if best:
            _, _, bd, bp = best
            proposed_map[(sid, bd, bp)] = {
                "section_id": sid, "group_code": "ALL", "day": bd, "period": bp,
                "subject_id": sub_id, "teacher_id": tid, "room_label": room_lbl,
                "is_p1_locked": 1 if (bp == 1 and sec_map[sid].get("class_teacher_id") == tid) else 0,
                "is_locked": 0, "origin": "AUTO",
            }
            teacher_busy.add((tid, bd, bp))
            daily_sub[(sid, bd, sub_id)] = daily_sub.get((sid, bd, sub_id), 0) + 1

    # For optimise_existing / resolve_conflicts, keep untouched unlocked cells if demand wasn't replaced
    if op in ("optimise_existing", "resolve_conflicts", "balance_teachers", "balance_subjects"):
        for k, c in cur_map.items():
            if k not in proposed_map:
                proposed_map[k] = c

    # Build human-readable diff preview
    all_keys = sorted(set(cur_map.keys()) | set(proposed_map.keys()))
    diff = []
    for k in all_keys:
        sid, d, p = k
        c_old = cur_map.get(k)
        c_new = proposed_map.get(k)
        old_lbl = sub_names.get(c_old["subject_id"], "Free") if c_old and c_old.get("subject_id") else "Free"
        new_lbl = sub_names.get(c_new["subject_id"], "Free") if c_new and c_new.get("subject_id") else "Free"
        if c_old and c_new and c_old.get("subject_id") == c_new.get("subject_id") and c_old.get("teacher_id") == c_new.get("teacher_id"):
            action = "No change"
        elif not c_old and c_new:
            action = "Fill"
        elif c_old and not c_new:
            action = "Clear"
        else:
            action = "Change"
        if action != "No change":
            sec_obj = sec_map.get(sid, {})
            diff.append({
                "key": f"{sid}-{d}-{p}",
                "section_id": sid,
                "section_label": f"{sec_obj.get('class_name', '')} - {sec_obj.get('section_name', '')}",
                "day": d, "day_name": DAYS[d], "period": p,
                "current": old_lbl,
                "proposed": new_lbl,
                "proposed_teacher": tch_names.get(c_new["teacher_id"], "") if c_new and c_new.get("teacher_id") else "",
                "action": action,
            })

    proposed_list = sorted(proposed_map.values(), key=lambda x: (x["section_id"], x["day"], x["period"]))
    cur = conn.execute(
        "INSERT INTO v2_proposals (version_id, operation, options_json, proposed_cells_json, diff_json, status, created_by) VALUES (?,?,?,?,?, 'PENDING', ?)",
        (version_id, op, json.dumps(options), json.dumps(proposed_list), json.dumps(diff), actor),
    )
    return {
        "proposal_id": cur.lastrowid,
        "operation": op,
        "changes_count": len(diff),
        "changes": diff,
    }


def hybrid_apply_proposal(conn: sqlite3.Connection, proposal_id: int, apply_mode: str, selected_keys: list, actor: str) -> dict:
    prop = _one(conn, "SELECT * FROM v2_proposals WHERE id=?", (int(proposal_id),))
    if not prop:
        raise V2Error(404, "Automation proposal not found.")
    if prop["status"] != "PENDING":
        raise V2Error(400, f"Proposal already {prop['status'].lower()}.")

    vid = prop["version_id"]
    mode = (apply_mode or "all").lower().strip()
    if mode == "reject":
        conn.execute("UPDATE v2_proposals SET status='REJECTED' WHERE id=?", (prop["id"],))
        return {"status": "REJECTED", "version_id": vid}

    before_cells = _snapshot_cells(conn, vid)
    proposed_cells = json.loads(prop["proposed_cells_json"])
    if mode == "selected":
        sel = set(str(x) for x in (selected_keys or []))
        cur_map = {f"{c['section_id']}-{c['day']}-{c['period']}": c for c in before_cells}
        prop_map = {f"{c['section_id']}-{c['day']}-{c['period']}": c for c in proposed_cells}
        merged = dict(cur_map)
        for k in sel:
            if k in prop_map:
                merged[k] = prop_map[k]
            elif k in merged:
                del merged[k]
        final_cells = list(merged.values())
    else:
        final_cells = proposed_cells

    target_vid = vid
    if mode == "new_version":
        ver = _one(conn, "SELECT * FROM v2_versions WHERE id=?", (vid,))
        cnt = _one(conn, "SELECT COUNT(*) AS c FROM v2_versions")["c"] + 1
        target_vid = conn.execute(
            "INSERT INTO v2_versions (name, session, mode, state, parent_version_id, seed, time_limit, created_by) VALUES (?,?,?,?,?,?,?,?)",
            (f"Timetable {ver['session']} · R{cnt}", ver["session"], ver["mode"], "DRAFT", vid, ver["seed"], ver["time_limit"], actor),
        ).lastrowid

    gh = _restore_cells(conn, target_vid, final_cells)
    if target_vid == vid:
        _push_history(conn, vid, f"Automation ({prop['operation']})", actor, before_cells, final_cells)
    conn.execute("UPDATE v2_proposals SET status='APPLIED' WHERE id=?", (prop["id"],))
    return {
        "status": "APPLIED",
        "version_id": target_vid,
        "grid_hash": gh,
        "validation": validate_v2_grid(conn, target_vid),
        "history": hybrid_history_status(conn, target_vid),
    }
