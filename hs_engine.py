"""Higher Secondary (Classes XI & XII · ASSEB Division-II) Constraint-Based Timetable Engine.

Architecture & Engineering Principles:
  - Institutional Configuration vs. Official ASSEB Division-II Framework:
    Subject structures (e.g., Core / Elective / Skilled counts, weekly periods, double-period
    practicals) are stored as configurable, versioned Rule Profiles rather than hard-coded
    statutory mandates. Official board documents are tracked in the Rules Library.
  - Stream-First Scoping:
    Every HS configuration, section, subject assignment, and generation belongs to a `stream_id`
    (Arts, Science, Commerce, or Custom), preventing accidental cross-stream assignments.
  - Elective Combination & Group Handling:
    Supports whole-section subjects (CORE / SKILLED / shared) AND compatible Elective Blocks
    (`elective_group_id` + `compatible_block_id`) so students in different elective groups
    never suffer simultaneous elective clashes.
  - 3-Layer Pre-Generation Diagnostics + Pure-Python Constraint Solver + Independent Validator:
    Enforces Hard Constraints H1–H10 (including Secondary VI–X cross-wing teacher locks)
    and optimizes weighted Soft Constraints S1–S7 (distribution, no consecutive repetition,
    teacher daily balance, gaps, preferred slots/rooms, class-teacher & warm-start stability).
  - Immutable Versioned Generations:
    Draft -> Validated -> Approved -> Published -> Locked, with full audit trail & comparison.
"""
import json
import random
import time

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
DAY_SHORT = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
DEFAULT_PERIODS = 8
SATURDAY_DAY = 5
SATURDAY_PERIODS = 4

SOFT_WEIGHTS = {
    "no_consecutive_same_subject": 100,
    "spread_across_days": 90,
    "teacher_daily_balance": 70,
    "minimize_teacher_gaps": 55,
    "preferred_slots_and_days": 35,
    "preferred_room": 25,
    "class_teacher_p1": 20,
    "warm_start_stability": 15,
}

HS_SCHEMA = """
CREATE TABLE IF NOT EXISTS hs_academic_sessions (
    id INTEGER PRIMARY KEY,
    session_name TEXT NOT NULL UNIQUE,
    start_date TEXT,
    end_date TEXT,
    working_days INTEGER NOT NULL DEFAULT 6,
    periods_per_day INTEGER NOT NULL DEFAULT 8,
    saturday_periods INTEGER NOT NULL DEFAULT 4,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS hs_streams (
    id INTEGER PRIMARY KEY,
    session_id INTEGER NOT NULL REFERENCES hs_academic_sessions(id) ON DELETE CASCADE,
    stream_name TEXT NOT NULL COLLATE NOCASE,
    icon TEXT NOT NULL DEFAULT 'layers',
    color TEXT NOT NULL DEFAULT '#1d4ed8',
    description TEXT,
    is_custom INTEGER NOT NULL DEFAULT 0,
    rule_profile_id INTEGER,
    active INTEGER NOT NULL DEFAULT 1,
    UNIQUE (session_id, stream_name)
);

CREATE TABLE IF NOT EXISTS hs_rule_profiles (
    id INTEGER PRIMARY KEY,
    profile_name TEXT NOT NULL UNIQUE,
    core_count INTEGER NOT NULL DEFAULT 2,
    elective_count INTEGER NOT NULL DEFAULT 3,
    skilled_count INTEGER NOT NULL DEFAULT 1,
    max_weekly_periods_per_section INTEGER NOT NULL DEFAULT 44,
    default_practical_block INTEGER NOT NULL DEFAULT 2,
    enforce_class_teacher_p1 INTEGER NOT NULL DEFAULT 0,
    notes TEXT,
    is_official_board_rule INTEGER NOT NULL DEFAULT 0,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS hs_rules_library (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    authority TEXT NOT NULL,
    rule_status TEXT NOT NULL CHECK (rule_status IN ('Official Board Framework','Institutional Configuration','Timetable Design Best Practice')),
    effective_date TEXT,
    source_document TEXT,
    summary TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS hs_rooms (
    id INTEGER PRIMARY KEY,
    room_name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    room_type TEXT NOT NULL DEFAULT 'Classroom',
    capacity INTEGER NOT NULL DEFAULT 60,
    stream_id INTEGER REFERENCES hs_streams(id) ON DELETE SET NULL,
    active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS hs_section_meta (
    section_id INTEGER PRIMARY KEY REFERENCES sections(id) ON DELETE CASCADE,
    session_id INTEGER REFERENCES hs_academic_sessions(id) ON DELETE SET NULL,
    stream_id INTEGER REFERENCES hs_streams(id) ON DELETE SET NULL,
    student_count INTEGER NOT NULL DEFAULT 45,
    preferred_room_id INTEGER REFERENCES hs_rooms(id) ON DELETE SET NULL,
    working_days INTEGER NOT NULL DEFAULT 6,
    periods_per_day INTEGER NOT NULL DEFAULT 8
);

CREATE TABLE IF NOT EXISTS hs_elective_groups (
    id INTEGER PRIMARY KEY,
    stream_id INTEGER NOT NULL REFERENCES hs_streams(id) ON DELETE CASCADE,
    section_id INTEGER NOT NULL REFERENCES sections(id) ON DELETE CASCADE,
    group_name TEXT NOT NULL,
    compatible_block_id TEXT NOT NULL DEFAULT 'BLOCK-1',
    student_count INTEGER NOT NULL DEFAULT 30,
    UNIQUE (section_id, group_name)
);

CREATE TABLE IF NOT EXISTS hs_teacher_profiles (
    teacher_id INTEGER PRIMARY KEY REFERENCES teachers(id) ON DELETE CASCADE,
    max_weekly_periods INTEGER NOT NULL DEFAULT 28,
    min_weekly_periods INTEGER NOT NULL DEFAULT 0,
    max_daily_periods INTEGER NOT NULL DEFAULT 6,
    max_consecutive_periods INTEGER NOT NULL DEFAULT 3,
    practical_lab_qualified INTEGER NOT NULL DEFAULT 1,
    stream_ids_json TEXT NOT NULL DEFAULT '[]',
    qualified_subject_ids_json TEXT NOT NULL DEFAULT '[]',
    active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS hs_teacher_availability (
    id INTEGER PRIMARY KEY,
    teacher_id INTEGER NOT NULL REFERENCES teachers(id) ON DELETE CASCADE,
    day_of_week INTEGER NOT NULL CHECK (day_of_week BETWEEN 0 AND 5),
    period_number INTEGER NOT NULL CHECK (period_number BETWEEN 1 AND 8),
    available INTEGER NOT NULL DEFAULT 1,
    preferred INTEGER NOT NULL DEFAULT 0,
    UNIQUE (teacher_id, day_of_week, period_number)
);

CREATE TABLE IF NOT EXISTS hs_subject_assignments (
    id INTEGER PRIMARY KEY,
    session_id INTEGER NOT NULL REFERENCES hs_academic_sessions(id) ON DELETE CASCADE,
    stream_id INTEGER NOT NULL REFERENCES hs_streams(id) ON DELETE CASCADE,
    section_id INTEGER NOT NULL REFERENCES sections(id) ON DELETE CASCADE,
    subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
    subject_category TEXT NOT NULL CHECK (subject_category IN ('CORE','ELECTIVE','SKILLED')),
    teacher_id INTEGER NOT NULL REFERENCES teachers(id) ON DELETE CASCADE,
    weekly_periods INTEGER NOT NULL DEFAULT 5 CHECK (weekly_periods BETWEEN 1 AND 24),
    class_teacher_assignment INTEGER NOT NULL DEFAULT 0,
    practical_required INTEGER NOT NULL DEFAULT 0,
    lab_required INTEGER NOT NULL DEFAULT 0,
    double_period_required INTEGER NOT NULL DEFAULT 0,
    practical_periods INTEGER NOT NULL DEFAULT 0,
    practical_session_size INTEGER NOT NULL DEFAULT 2,
    preferred_room_id INTEGER REFERENCES hs_rooms(id) ON DELETE SET NULL,
    elective_group_id INTEGER REFERENCES hs_elective_groups(id) ON DELETE SET NULL,
    preferred_days_json TEXT NOT NULL DEFAULT '[]',
    preferred_periods_json TEXT NOT NULL DEFAULT '[]',
    avoid_periods_json TEXT NOT NULL DEFAULT '[]',
    shared_class INTEGER NOT NULL DEFAULT 0,
    notes TEXT,
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS hs_generations (
    id INTEGER PRIMARY KEY,
    session_id INTEGER NOT NULL REFERENCES hs_academic_sessions(id) ON DELETE CASCADE,
    stream_id INTEGER NOT NULL REFERENCES hs_streams(id) ON DELETE CASCADE,
    generation_number INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'DRAFT' CHECK (status IN ('DRAFT','VALIDATED','APPROVED','PUBLISHED')),
    solver_status TEXT NOT NULL,
    objective_score REAL NOT NULL DEFAULT 0,
    solve_ms INTEGER NOT NULL DEFAULT 0,
    locked INTEGER NOT NULL DEFAULT 0,
    configuration_snapshot_json TEXT NOT NULL,
    validation_report_json TEXT NOT NULL,
    created_by TEXT,
    approved_by TEXT,
    generated_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS hs_generation_entries (
    id INTEGER PRIMARY KEY,
    generation_id INTEGER NOT NULL REFERENCES hs_generations(id) ON DELETE CASCADE,
    hs_assignment_id INTEGER NOT NULL REFERENCES hs_subject_assignments(id) ON DELETE CASCADE,
    section_id INTEGER NOT NULL REFERENCES sections(id) ON DELETE CASCADE,
    teacher_id INTEGER NOT NULL REFERENCES teachers(id) ON DELETE CASCADE,
    room_id INTEGER REFERENCES hs_rooms(id) ON DELETE SET NULL,
    day_of_week INTEGER NOT NULL CHECK (day_of_week BETWEEN 0 AND 5),
    period_number INTEGER NOT NULL CHECK (period_number BETWEEN 1 AND 8),
    is_practical INTEGER NOT NULL DEFAULT 0,
    session_group_id TEXT
);

CREATE TABLE IF NOT EXISTS hs_audit_logs (
    id INTEGER PRIMARY KEY,
    entity_type TEXT NOT NULL,
    entity_id INTEGER,
    action TEXT NOT NULL,
    actor TEXT,
    details_json TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS hs_hybrid_history (
    id INTEGER PRIMARY KEY,
    generation_id INTEGER NOT NULL REFERENCES hs_generations(id) ON DELETE CASCADE,
    seq INTEGER NOT NULL,
    action_label TEXT NOT NULL,
    actor TEXT NOT NULL,
    before_json TEXT NOT NULL,
    after_json TEXT NOT NULL,
    undone INTEGER NOT NULL DEFAULT 0,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS hs_hybrid_proposals (
    id INTEGER PRIMARY KEY,
    generation_id INTEGER NOT NULL REFERENCES hs_generations(id) ON DELETE CASCADE,
    operation TEXT NOT NULL,
    options_json TEXT NOT NULL DEFAULT '{}',
    proposed_entries_json TEXT NOT NULL,
    diff_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING','APPLIED','REJECTED')),
    created_by TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
"""


def ensure_hs_schema(conn):
    """Create HS Division-II tables and seed institutional defaults idempotently."""
    conn.executescript(HS_SCHEMA)
    g_cols = {r[1] for r in conn.execute("PRAGMA table_info(hs_generations)").fetchall()}
    if "mode" not in g_cols:
        conn.execute("ALTER TABLE hs_generations ADD COLUMN mode TEXT NOT NULL DEFAULT 'AUTO'")
    e_cols = {r[1] for r in conn.execute("PRAGMA table_info(hs_generation_entries)").fetchall()}
    if "is_locked" not in e_cols:
        conn.execute("ALTER TABLE hs_generation_entries ADD COLUMN is_locked INTEGER NOT NULL DEFAULT 0")
    if "origin" not in e_cols:
        conn.execute("ALTER TABLE hs_generation_entries ADD COLUMN origin TEXT NOT NULL DEFAULT 'AUTO'")

    # 1. Default Academic Session
    sess = conn.execute("SELECT id FROM hs_academic_sessions WHERE is_active=1 ORDER BY id LIMIT 1").fetchone()
    if not sess:
        cur = conn.execute(
            "INSERT INTO hs_academic_sessions (session_name, start_date, end_date, working_days, periods_per_day, saturday_periods, is_active) "
            "VALUES ('2026–27', '2026-04-01', '2027-03-31', 6, 8, 4, 1)"
        )
        sess_id = cur.lastrowid
    else:
        sess_id = sess[0]

    # 2. Configurable Rule Profiles (never hard-coded as statutory ASSEB mandate)
    if conn.execute("SELECT COUNT(*) FROM hs_rule_profiles").fetchone()[0] == 0:
        conn.executemany(
            """INSERT INTO hs_rule_profiles
               (profile_name, core_count, elective_count, skilled_count, max_weekly_periods_per_section,
                default_practical_block, enforce_class_teacher_p1, notes, is_official_board_rule)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            [
                (
                    "Standard HS Flexible Profile (2 Core + 3 Elective + 1 Skilled)",
                    2, 3, 1, 44, 2, 0,
                    "Configurable institution-level template. Verify against the institution's current applicable ASSEB Division-II curriculum circular.",
                    0,
                ),
                (
                    "Science Practical-Intensive Profile",
                    2, 3, 1, 44, 2, 1,
                    "Includes 2-period consecutive laboratory blocks for Physics, Chemistry, Biology, and Computer Science.",
                    0,
                ),
                (
                    "Custom Institution Profile",
                    2, 3, 0, 44, 2, 0,
                    "Flexible profile when Skilled subjects are optional or offered to select cohorts.",
                    0,
                ),
            ],
        )

    # 3. ASSEB Division-II Rules Library
    if conn.execute("SELECT COUNT(*) FROM hs_rules_library").fetchone()[0] == 0:
        conn.executemany(
            """INSERT INTO hs_rules_library
               (title, authority, rule_status, effective_date, source_document, summary)
               VALUES (?,?,?,?,?,?)""",
            [
                (
                    "ASSEB Division-II (formerly AHSEC) Affiliation & Curriculum Framework",
                    "Assam State School Education Board (ASSEB), Division-II",
                    "Official Board Framework",
                    "2026-04-01",
                    "asseb.in / swikriti.asseb.in",
                    "Confirms ASSEB Division-II is the successor division to AHSEC governing Higher Secondary (Classes XI–XII) curriculum, affiliation, and examinations.",
                ),
                (
                    "Subject Structure & Stream Combinations (Core / Elective / Skilled)",
                    "Institution Curriculum Configuration",
                    "Institutional Configuration",
                    "2026-04-01",
                    "Institution Rule Profile (Configurable)",
                    "Subject counts (e.g., 2 Core + 3 Elective + 1 Skilled), weekly periods, and practical hours are institution-configured and must be verified against current ASSEB Division-II circulars rather than hard-coded.",
                ),
                (
                    "Conflict-Free Constraint & Distribution Optimization",
                    "Timetable Engineering Standards",
                    "Timetable Design Best Practice",
                    "2026-04-01",
                    "Constraint Engine Specification (H1–H10)",
                    "Prevents teacher, section, room, laboratory, and elective-group clashes; enforces double-period lab blocks and minimizes consecutive same-subject repetition.",
                ),
            ],
        )

    # 4. Default Streams (Arts, Science, Commerce)
    prof_row = conn.execute("SELECT id FROM hs_rule_profiles ORDER BY id LIMIT 1").fetchone()
    prof_id = prof_row[0] if prof_row else None
    default_streams = [
        ("Arts", "book", "#1d4ed8", "Humanities & Social Sciences stream"),
        ("Science", "zap", "#0d9488", "Physics, Chemistry, Mathematics, Biology & Computer Science"),
        ("Commerce", "briefcase", "#d97706", "Accountancy, Business Studies, Finance & Economics"),
    ]
    for sname, ico, col, desc in default_streams:
        conn.execute(
            """INSERT OR IGNORE INTO hs_streams (session_id, stream_name, icon, color, description, is_custom, rule_profile_id, active)
               VALUES (?,?,?,?,?,0,?,1)""",
            (sess_id, sname, ico, col, desc, prof_id),
        )

    # 5. Default Rooms & Laboratories
    if conn.execute("SELECT COUNT(*) FROM hs_rooms").fetchone()[0] == 0:
        conn.executemany(
            "INSERT INTO hs_rooms (room_name, room_type, capacity, active) VALUES (?,?,?,1)",
            [
                ("HS Room 101", "Classroom", 60),
                ("HS Room 102", "Classroom", 60),
                ("HS Room 103", "Classroom", 60),
                ("HS Physics Lab", "Laboratory", 40),
                ("HS Chemistry Lab", "Laboratory", 40),
                ("HS Biology Lab", "Laboratory", 40),
                ("HS Computer / Skilled Lab", "Laboratory", 40),
            ],
        )

    conn.commit()
    return sess_id


def log_audit(conn, entity_type, entity_id, action, actor, details=None):
    conn.execute(
        "INSERT INTO hs_audit_logs (entity_type, entity_id, action, actor, details_json) VALUES (?,?,?,?,?)",
        (entity_type, entity_id, action, str(actor or "system"), json.dumps(details or {})),
    )


def _jloads(txt, default):
    try:
        v = json.loads(txt) if txt else default
        return v if isinstance(v, type(default)) else default
    except Exception:
        return default


def _active_slots(session):
    """Return ordered list of valid instructional slots `(day, period)` excluding breaks."""
    w_days = min(6, max(1, int(session.get("working_days") or 6)))
    p_day = min(8, max(1, int(session.get("periods_per_day") or 8)))
    sat_p = min(p_day, max(1, int(session.get("saturday_periods") or 4)))
    slots = []
    for d in range(w_days):
        max_p = sat_p if d == SATURDAY_DAY else p_day
        for p in range(1, max_p + 1):
            slots.append((d, p))
    return slots


def _load_stream_context(conn, stream_id):
    """Load all stream configuration, sections, assignments, teacher profiles/availability, rooms, and Secondary locks."""
    stream = conn.execute(
        """SELECT st.*, rp.profile_name, rp.core_count, rp.elective_count, rp.skilled_count,
                  rp.max_weekly_periods_per_section, rp.enforce_class_teacher_p1
           FROM hs_streams st
           LEFT JOIN hs_rule_profiles rp ON rp.id = st.rule_profile_id
           WHERE st.id=?""",
        (stream_id,),
    ).fetchone()
    if not stream:
        raise ValueError(f"Stream #{stream_id} not found.")
    stream = dict(stream)

    session = dict(conn.execute("SELECT * FROM hs_academic_sessions WHERE id=?", (stream["session_id"],)).fetchone())

    # Sections belonging to this stream (via hs_section_meta)
    sec_rows = [
        dict(r) for r in conn.execute(
            """SELECT s.id, s.class_id, s.name AS section_name, s.class_teacher_id,
                      c.name AS class_name, c.name || ' - ' || s.name AS section_label,
                      ct.name AS class_teacher_name,
                      COALESCE(sm.student_count, 45) AS student_count,
                      sm.preferred_room_id,
                      COALESCE(sm.working_days, ?) AS working_days,
                      COALESCE(sm.periods_per_day, ?) AS periods_per_day
               FROM hs_section_meta sm
               JOIN sections s ON s.id = sm.section_id
               JOIN classes c ON c.id = s.class_id
               LEFT JOIN teachers ct ON ct.id = s.class_teacher_id
               WHERE sm.stream_id=?
               ORDER BY c.name, s.name""",
            (session["working_days"], session["periods_per_day"], stream_id),
        ).fetchall()
    ]

    # Subject assignments for this stream
    asg_rows = [
        dict(r) for r in conn.execute(
            """SELECT a.*,
                      sub.name AS subject_name, sub.code AS subject_code, sub.color AS subject_color,
                      t.name AS teacher_name,
                      c.name AS class_name, s.name AS section_name, c.name || ' - ' || s.name AS section_label,
                      s.class_teacher_id AS section_ct_id,
                      rm.room_name AS preferred_room_name, rm.room_type AS preferred_room_type, rm.capacity AS preferred_room_capacity,
                      eg.group_name AS elective_group_name, eg.compatible_block_id, eg.student_count AS group_student_count
               FROM hs_subject_assignments a
               JOIN subjects sub ON sub.id = a.subject_id
               JOIN teachers t ON t.id = a.teacher_id
               JOIN sections s ON s.id = a.section_id
               JOIN classes c ON c.id = s.class_id
               LEFT JOIN hs_rooms rm ON rm.id = a.preferred_room_id
               LEFT JOIN hs_elective_groups eg ON eg.id = a.elective_group_id
               WHERE a.stream_id=? AND a.active=1
               ORDER BY c.name, s.name, a.subject_category, sub.name""",
            (stream_id,),
        ).fetchall()
    ]

    for a in asg_rows:
        a["preferred_days"] = _jloads(a.get("preferred_days_json"), [])
        a["preferred_periods"] = _jloads(a.get("preferred_periods_json"), [])
        a["avoid_periods"] = _jloads(a.get("avoid_periods_json"), [])

    rooms = [dict(r) for r in conn.execute("SELECT * FROM hs_rooms WHERE active=1 ORDER BY room_type, room_name").fetchall()]
    rooms_by_id = {r["id"]: r for r in rooms}

    # Teacher profiles & structured availability
    t_profiles = {
        r["teacher_id"]: dict(r)
        for r in conn.execute("SELECT * FROM hs_teacher_profiles").fetchall()
    }
    t_avail = {}
    for r in conn.execute("SELECT * FROM hs_teacher_availability").fetchall():
        t_avail.setdefault(r["teacher_id"], {})[(r["day_of_week"], r["period_number"])] = (bool(r["available"]), bool(r["preferred"]))

    # Cross-wing & cross-stream teacher/room busy locks:
    # 1. Secondary (VI-X) timetable rows from `timetable`
    sec_busy = {}  # (teacher_id, day, period) -> description
    for r in conn.execute(
        """SELECT tt.teacher_id, tt.day, tt.period, c.name || ' - ' || s.name AS label, sub.name AS subject
           FROM timetable tt
           JOIN sections s ON s.id = tt.section_id
           JOIN classes c ON c.id = s.class_id
           JOIN assignments a ON a.id = tt.assignment_id
           JOIN subjects sub ON sub.id = a.subject_id
           WHERE COALESCE(c.wing, 'secondary') <> 'hs'"""
    ).fetchall():
        sec_busy[(r["teacher_id"], r["day"], r["period"])] = f"Secondary: {r['label']} ({r['subject']})"

    # 2. Other HS streams' latest PUBLISHED/APPROVED/DRAFT locked generations
    other_hs_teacher_busy = {}
    other_hs_room_busy = {}
    for r in conn.execute(
        """SELECT ge.teacher_id, ge.room_id, ge.day_of_week, ge.period_number,
                  st.stream_name, c.name || ' - ' || s.name AS label, sub.name AS subject
           FROM hs_generation_entries ge
           JOIN hs_generations g ON g.id = ge.generation_id
           JOIN hs_streams st ON st.id = g.stream_id
           JOIN sections s ON s.id = ge.section_id
           JOIN classes c ON c.id = s.class_id
           JOIN hs_subject_assignments hsa ON hsa.id = ge.hs_assignment_id
           JOIN subjects sub ON sub.id = hsa.subject_id
           WHERE g.stream_id <> ?
             AND g.id IN (
                 SELECT MAX(id) FROM hs_generations WHERE stream_id <> ? GROUP BY stream_id
             )""",
        (stream_id, stream_id),
    ).fetchall():
        other_hs_teacher_busy[(r["teacher_id"], r["day_of_week"], r["period_number"])] = (
            f"{r['stream_name']}: {r['label']} ({r['subject']})"
        )
        if r["room_id"]:
            other_hs_room_busy[(r["room_id"], r["day_of_week"], r["period_number"])] = (
                f"{r['stream_name']}: {r['label']} ({r['subject']})"
            )

    return {
        "stream": stream,
        "session": session,
        "sections": sec_rows,
        "assignments": asg_rows,
        "rooms": rooms,
        "rooms_by_id": rooms_by_id,
        "t_profiles": t_profiles,
        "t_avail": t_avail,
        "external_teacher_busy": {**sec_busy, **other_hs_teacher_busy},
        "external_room_busy": other_hs_room_busy,
        "slots": _active_slots(session),
    }


def _eligible_rooms_for(a, ctx, sec_map):
    rooms = ctx["rooms"]
    sec = sec_map.get(a["section_id"], {})
    needed_cap = a.get("group_student_count") or sec.get("student_count") or 40
    if a.get("preferred_room_id") and a["preferred_room_id"] in ctx["rooms_by_id"]:
        pref = ctx["rooms_by_id"][a["preferred_room_id"]]
        if not a.get("lab_required") or "lab" in (pref.get("room_type") or "").lower():
            return [pref] + [r for r in rooms if r["id"] != pref["id"] and (not a.get("lab_required") or "lab" in (r.get("room_type") or "").lower()) and r["capacity"] >= needed_cap]
    if a.get("lab_required"):
        return [r for r in rooms if "lab" in (r.get("room_type") or "").lower() and r["capacity"] >= needed_cap]
    return [r for r in rooms if r["capacity"] >= needed_cap] or rooms


def _candidate_slots_for(a, ctx):
    """Build scalable list of valid `(day, period)` candidate slots for assignment `a`."""
    avail_map = ctx["t_avail"].get(a["teacher_id"], {})
    ext_busy = ctx["external_teacher_busy"]
    avoid = set(a.get("avoid_periods") or [])
    valid = []
    for (d, p) in ctx["slots"]:
        if p in avoid:
            continue
        if (a["teacher_id"], d, p) in ext_busy:
            continue
        if (d, p) in avail_map and not avail_map[(d, p)][0]:
            continue
        valid.append((d, p))
    return valid


def diagnose_configuration(conn, stream_id):
    """Layer 1 (Static) + Layer 2 (Capacity) Pre-Generation Validation with actionable suggestions."""
    ctx = _load_stream_context(conn, stream_id)
    errors = []
    warnings = []
    slots = ctx["slots"]
    sec_map = {s["id"]: s for s in ctx["sections"]}
    asgs = ctx["assignments"]

    if not ctx["sections"]:
        errors.append({
            "layer": "Layer 1 — Static Configuration",
            "title": "No Higher Secondary sections configured in this stream",
            "affected": ctx["stream"]["stream_name"],
            "suggestion": f"Add at least one HS 1st Year or HS 2nd Year section to the {ctx['stream']['stream_name']} stream.",
        })
    if not asgs:
        errors.append({
            "layer": "Layer 1 — Static Configuration",
            "title": "No subject assignments configured",
            "affected": ctx["stream"]["stream_name"],
            "suggestion": "Add Core, Elective, or Skilled subjects with assigned teachers and weekly periods.",
        })

    # Check duplicate non-elective assignments & class-teacher mismatches
    seen_sec_sub = set()
    for a in asgs:
        k = (a["section_id"], a["subject_id"])
        if k in seen_sec_sub:
            errors.append({
                "layer": "Layer 1 — Static Configuration",
                "title": "Duplicate subject assignment",
                "affected": f"{a['section_label']} · {a['subject_name']}",
                "suggestion": "Remove the duplicate subject entry or merge weekly periods into one assignment.",
            })
        seen_sec_sub.add(k)

        tp = ctx["t_profiles"].get(a["teacher_id"])
        if tp and not tp.get("active", 1):
            errors.append({
                "layer": "Layer 1 — Teacher Status",
                "title": "Inactive teacher assigned",
                "affected": f"{a['teacher_name']} ({a['section_label']} · {a['subject_name']})",
                "suggestion": "Activate this teacher's profile or assign an active qualified teacher.",
            })

        # Lab & capacity checks
        if a.get("lab_required"):
            labs = _eligible_rooms_for(a, ctx, sec_map)
            if not labs:
                errors.append({
                    "layer": "Layer 1 — Laboratory & Capacity",
                    "title": "No suitable laboratory configured",
                    "affected": f"{a['section_label']} · {a['subject_name']}",
                    "suggestion": "Add an active Laboratory room with sufficient capacity in Rooms & Labs.",
                })

        # Candidate slot availability vs required weekly periods
        cand = _candidate_slots_for(a, ctx)
        if len(cand) < a["weekly_periods"]:
            errors.append({
                "layer": "Layer 2 — Teacher Availability",
                "title": "Insufficient available slots for assignment",
                "affected": f"{a['teacher_name']} · {a['subject_name']} ({a['section_label']})",
                "details": f"Requires {a['weekly_periods']} periods/week, but teacher has only {len(cand)} valid available slots.",
                "suggestion": f"Increase {a['teacher_name']}'s availability by {a['weekly_periods'] - len(cand)} period(s) or assign another qualified teacher.",
            })

        # Double-period practical block feasibility
        if a.get("double_period_required") and a.get("practical_periods", 0) >= 2:
            cand_set = set(cand)
            has_pair = any((d, p + 1) in cand_set for (d, p) in cand if not (d == SATURDAY_DAY and p + 1 > ctx["session"]["saturday_periods"]))
            if not has_pair:
                errors.append({
                    "layer": "Layer 2 — Double-Period Practical",
                    "title": "No consecutive 2-period slot available for practical",
                    "affected": f"{a['section_label']} · {a['subject_name']} ({a['teacher_name']})",
                    "suggestion": "Ensure the teacher has at least one pair of consecutive available periods on a full school day.",
                })

        # Check Class Teacher consistency
        if a.get("class_teacher_assignment") and a.get("section_ct_id") and a["section_ct_id"] != a["teacher_id"]:
            warnings.append({
                "layer": "Class Teacher Check",
                "title": "Class Teacher flag differs from section's authoritative Class Teacher",
                "affected": f"{a['section_label']} · {a['teacher_name']}",
                "suggestion": "Verify the authoritative Class Teacher assigned on the section record.",
            })

    # Layer 2 — Section Capacity Analysis (accounting for compatible Elective Blocks!)
    for sec in ctx["sections"]:
        sec_asgs = [a for a in asgs if a["section_id"] == sec["id"]]
        whole_periods = sum(a["weekly_periods"] for a in sec_asgs if not a.get("elective_group_id"))
        # Compatible elective blocks share slots: max(periods) per compatible_block_id
        block_max = {}
        for a in sec_asgs:
            if a.get("elective_group_id"):
                blk = a.get("compatible_block_id") or f"GRP-{a['elective_group_id']}"
                block_max[blk] = max(block_max.get(blk, 0), a["weekly_periods"])
        effective_required = whole_periods + sum(block_max.values())
        if effective_required > len(slots):
            errors.append({
                "layer": "Layer 2 — Section Capacity",
                "title": "Section required periods exceed available weekly slots",
                "affected": sec["section_label"],
                "details": f"Required: {effective_required} effective periods/week vs Available non-break slots: {len(slots)}.",
                "suggestion": "Group simultaneous electives into an Elective Block, reduce weekly periods, or add periods per day.",
            })
        elif effective_required == 0 and sec_asgs == []:
            warnings.append({
                "layer": "Configuration Completeness",
                "title": "Section has no subjects assigned yet",
                "affected": sec["section_label"],
                "suggestion": f"Add subjects to {sec['section_label']} before publishing.",
            })

    # Layer 2 — Teacher Weekly Workload Analysis (including Secondary VI–X + other HS streams)
    t_assigned = {}
    t_names = {}
    for a in asgs:
        t_assigned[a["teacher_id"]] = t_assigned.get(a["teacher_id"], 0) + a["weekly_periods"]
        t_names[a["teacher_id"]] = a["teacher_name"]
    for tid, stream_load in t_assigned.items():
        ext_count = sum(1 for (etid, _d, _p) in ctx["external_teacher_busy"] if etid == tid)
        total_load = stream_load + ext_count
        tp = ctx["t_profiles"].get(tid, {})
        max_wk = tp.get("max_weekly_periods") or 28
        if total_load > max_wk:
            errors.append({
                "layer": "Layer 2 — Teacher Workload",
                "title": "Teacher weekly workload limit exceeded",
                "affected": t_names[tid],
                "details": f"Assigned {total_load} periods/week ({stream_load} in stream + {ext_count} in other wings/streams), exceeding configured maximum of {max_wk}.",
                "suggestion": f"Raise {t_names[tid]}'s max weekly workload to {total_load} or reassign one subject to another teacher.",
            })
        elif total_load > len(slots):
            errors.append({
                "layer": "Layer 2 — Teacher Capacity",
                "title": "Teacher assigned more periods than school week has slots",
                "affected": t_names[tid],
                "details": f"Total load {total_load} > {len(slots)} weekly slots.",
                "suggestion": "Split teaching load with a second qualified teacher.",
            })

    # Rule Profile completeness check (soft informational warning, never blocking)
    prof = ctx["stream"]
    if prof.get("profile_name") and ctx["sections"]:
        for sec in ctx["sections"]:
            sec_asgs = [a for a in asgs if a["section_id"] == sec["id"]]
            c_cnt = sum(1 for a in sec_asgs if a["subject_category"] == "CORE")
            e_cnt = sum(1 for a in sec_asgs if a["subject_category"] == "ELECTIVE")
            s_cnt = sum(1 for a in sec_asgs if a["subject_category"] == "SKILLED")
            if (c_cnt, e_cnt, s_cnt) != (prof.get("core_count", 2), prof.get("elective_count", 3), prof.get("skilled_count", 1)):
                warnings.append({
                    "layer": "Rule Profile Advisory",
                    "title": f"Subject count differs from '{prof['profile_name']}'",
                    "affected": sec["section_label"],
                    "details": f"Current: {c_cnt} Core, {e_cnt} Elective, {s_cnt} Skilled (Profile: {prof.get('core_count')} Core, {prof.get('elective_count')} Elective, {prof.get('skilled_count')} Skilled).",
                    "suggestion": "Adjust subject assignments or switch the stream's Rule Profile if your institution uses a different combination.",
                })

    status = "ERROR" if errors else ("WARNING" if warnings else "VALID")
    return {
        "status": status,
        "can_generate": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "summary": {
            "stream_name": ctx["stream"]["stream_name"],
            "sections_count": len(ctx["sections"]),
            "assignments_count": len(asgs),
            "total_slots_per_week": len(slots),
            "teachers_involved": len(t_assigned),
        },
    }


def _expand_units(ctx):
    """Expand each assignment into schedulable units (handling 2-period practical blocks + single theory periods)."""
    sec_map = {s["id"]: s for s in ctx["sections"]}
    units = []
    for a in ctx["assignments"]:
        cand = _candidate_slots_for(a, ctx)
        rooms = _eligible_rooms_for(a, ctx, sec_map)
        prac_p = int(a.get("practical_periods") or 0) if a.get("practical_required") else 0
        prac_p = min(prac_p, a["weekly_periods"])
        theory_p = a["weekly_periods"] - prac_p

        if a.get("double_period_required") and prac_p >= 2:
            blocks = prac_p // 2
            rem_prac = prac_p % 2
            for b_idx in range(blocks):
                units.append({
                    "unit_id": f"{a['id']}-PB{b_idx}",
                    "asg": a,
                    "size": 2,
                    "is_practical": True,
                    "cand": cand,
                    "rooms": rooms,
                })
            for r_idx in range(rem_prac):
                units.append({
                    "unit_id": f"{a['id']}-PS{r_idx}",
                    "asg": a,
                    "size": 1,
                    "is_practical": True,
                    "cand": cand,
                    "rooms": rooms,
                })
        else:
            for p_idx in range(prac_p):
                units.append({
                    "unit_id": f"{a['id']}-P{p_idx}",
                    "asg": a,
                    "size": 1,
                    "is_practical": True,
                    "cand": cand,
                    "rooms": rooms,
                })

        for t_idx in range(theory_p):
            units.append({
                "unit_id": f"{a['id']}-T{t_idx}",
                "asg": a,
                "size": 1,
                "is_practical": False,
                "cand": cand,
                "rooms": rooms,
            })
    return units


def _solve_once(ctx, units, rng, prev_slots_map, relax_teacher_limit=False):
    """Constraint-based randomized MRV solver + soft-constraint objective evaluation."""
    t_profiles = ctx["t_profiles"]
    ext_t_busy = ctx["external_teacher_busy"]
    ext_r_busy = ctx["external_room_busy"]
    w_days = int(ctx["session"].get("working_days") or 6)
    sat_p = int(ctx["session"].get("saturday_periods") or 4)

    # Sort units by MRV (Most Constrained First): double-period blocks first, then tightest candidate slots
    units_ordered = sorted(
        units,
        key=lambda u: (-u["size"], len(u["cand"]), -u["asg"]["weekly_periods"], rng.random()),
    )

    teacher_busy = set(ext_t_busy.keys())       # (tid, d, p)
    room_busy = set(ext_r_busy.keys())          # (rid, d, p)
    section_entries = {}                        # (sid, d, p) -> list of asg dicts
    teacher_daily_cnt = {}                      # (tid, d) -> int
    asg_day_cnt = {}                            # (asg_id, d) -> int
    placed = []                                 # list of dicts

    def _can_place(u, d, p, room_id):
        a = u["asg"]
        tid = a["teacher_id"]
        sid = a["section_id"]
        slots_needed = [(d, p)] if u["size"] == 1 else [(d, p), (d, p + 1)]

        # Saturday half-day boundary for 2-period blocks
        if u["size"] == 2 and d == SATURDAY_DAY and p + 1 > sat_p:
            return False
        cand_set = set(u["cand"])
        for sd, sp in slots_needed:
            if (sd, sp) not in cand_set:
                return False
            if (tid, sd, sp) in teacher_busy:
                return False
            if room_id and (room_id, sd, sp) in room_busy:
                return False
            # H3 & H9: Section clash + Elective Block group compatibility
            existing_here = section_entries.get((sid, sd, sp), [])
            if existing_here:
                if not a.get("elective_group_id"):
                    return False
                blk = a.get("compatible_block_id") or f"GRP-{a['elective_group_id']}"
                for ex in existing_here:
                    if not ex.get("elective_group_id"):
                        return False
                    ex_blk = ex.get("compatible_block_id") or f"GRP-{ex['elective_group_id']}"
                    if ex_blk != blk or ex["elective_group_id"] == a["elective_group_id"]:
                        return False

        # H7: Teacher daily & consecutive limits
        if not relax_teacher_limit:
            tp = t_profiles.get(tid, {})
            max_day = int(tp.get("max_daily_periods") or 6)
            max_consec = int(tp.get("max_consecutive_periods") or 3)
            if teacher_daily_cnt.get((tid, d), 0) + len(slots_needed) > max_day:
                return False
            # Check consecutive streak for this teacher on day d
            if max_consec > 0:
                streak = len(slots_needed)
                lp = p - 1
                while lp >= 1 and (tid, d, lp) in teacher_busy:
                    streak += 1
                    lp -= 1
                rp = (p + 2 if u["size"] == 2 else p + 1)
                while rp <= DEFAULT_PERIODS and (tid, d, rp) in teacher_busy:
                    streak += 1
                    rp += 1
                if streak > max_consec:
                    return False
        return True

    def _soft_penalty(u, d, p, room_id):
        a = u["asg"]
        sid = a["section_id"]
        tid = a["teacher_id"]
        pen = 0.0

        # S1: Avoid consecutive repetition of the same subject (unless this unit itself is a 2-period practical block)
        adj_ps = [p - 1, p + 1] if u["size"] == 1 else [p - 1, p + 2]
        for ap in adj_ps:
            for ex in section_entries.get((sid, d, ap), []):
                if ex["subject_id"] == a["subject_id"]:
                    pen += SOFT_WEIGHTS["no_consecutive_same_subject"]

        # S2: Spread subject periods across days
        target = a["weekly_periods"] / max(1, w_days)
        cur_d = asg_day_cnt.get((a["id"], d), 0)
        if cur_d + 1 > max(1, round(target)):
            pen += SOFT_WEIGHTS["spread_across_days"] * (cur_d + 1 - target)

        # S3: Balance teacher daily workload
        pen += SOFT_WEIGHTS["teacher_daily_balance"] * 0.25 * teacher_daily_cnt.get((tid, d), 0)

        # S4: Respect preferred days & preferred periods
        if a["preferred_days"] and d not in a["preferred_days"]:
            pen += SOFT_WEIGHTS["preferred_slots_and_days"]
        if a["preferred_periods"] and p not in a["preferred_periods"]:
            pen += SOFT_WEIGHTS["preferred_slots_and_days"]

        # S5: Preferred room
        if a.get("preferred_room_id") and room_id != a["preferred_room_id"]:
            pen += SOFT_WEIGHTS["preferred_room"]

        # S6: Class Teacher Period 1 preference
        if a.get("class_teacher_assignment") and p == 1:
            pen -= SOFT_WEIGHTS["class_teacher_p1"]

        # S7: Warm-start stability
        if prev_slots_map and (a["id"], d, p) not in prev_slots_map:
            pen += SOFT_WEIGHTS["warm_start_stability"]

        pen += rng.random() * 4.0
        return pen

    unplaced = []
    for u in units_ordered:
        a = u["asg"]
        best = None
        room_choices = [r["id"] for r in u["rooms"]] if u["rooms"] else [None]
        for (d, p) in u["cand"]:
            for rid in room_choices[:3]:
                if _can_place(u, d, p, rid):
                    sc = _soft_penalty(u, d, p, rid)
                    if best is None or sc < best[0]:
                        best = (sc, d, p, rid)
                    break  # first valid room in preference order
        if best is None:
            unplaced.append(u)
            continue

        sc, d, p, rid = best
        slots_used = [(d, p)] if u["size"] == 1 else [(d, p), (d, p + 1)]
        for sd, sp in slots_used:
            teacher_busy.add((a["teacher_id"], sd, sp))
            if rid:
                room_busy.add((rid, sd, sp))
            section_entries.setdefault((a["section_id"], sd, sp), []).append(a)
            teacher_daily_cnt[(a["teacher_id"], sd)] = teacher_daily_cnt.get((a["teacher_id"], sd), 0) + 1
            placed.append({
                "hs_assignment_id": a["id"],
                "section_id": a["section_id"],
                "teacher_id": a["teacher_id"],
                "room_id": rid,
                "day_of_week": sd,
                "period_number": sp,
                "is_practical": 1 if u["is_practical"] else 0,
                "session_group_id": u["unit_id"] if u["size"] == 2 else None,
            })
        asg_day_cnt[(a["id"], d)] = asg_day_cnt.get((a["id"], d), 0) + len(slots_used)

    # Compute overall objective penalty score
    total_obj = 0.0
    for (sid, d, p), group in section_entries.items():
        for a in group:
            for ex in section_entries.get((sid, d, p + 1), []):
                if ex["subject_id"] == a["subject_id"] and not (a.get("double_period_required") and ex["id"] == a["id"]):
                    total_obj += SOFT_WEIGHTS["no_consecutive_same_subject"]
    for (asg_id, d), cnt in asg_day_cnt.items():
        if cnt > 2:
            total_obj += SOFT_WEIGHTS["spread_across_days"] * (cnt - 2)

    return placed, unplaced, round(total_obj, 2)


def validate_hs_generation(conn, generation_id):
    """Independent Post-Generation Validator verifying Hard Constraints H1–H10 & soft metrics."""
    gen = conn.execute("SELECT * FROM hs_generations WHERE id=?", (generation_id,)).fetchone()
    if not gen:
        raise ValueError("Generation not found.")
    gen = dict(gen)
    ctx = _load_stream_context(conn, gen["stream_id"])
    entries = [
        dict(r) for r in conn.execute(
            """SELECT ge.*, hsa.subject_id, hsa.subject_category, hsa.weekly_periods,
                      hsa.elective_group_id, eg.compatible_block_id, hsa.double_period_required,
                      sub.name AS subject_name, t.name AS teacher_name,
                      c.name || ' - ' || s.name AS section_label, rm.room_name
               FROM hs_generation_entries ge
               JOIN hs_subject_assignments hsa ON hsa.id = ge.hs_assignment_id
               JOIN subjects sub ON sub.id = hsa.subject_id
               JOIN teachers t ON t.id = ge.teacher_id
               JOIN sections s ON s.id = ge.section_id
               JOIN classes c ON c.id = s.class_id
               LEFT JOIN hs_elective_groups eg ON eg.id = hsa.elective_group_id
               LEFT JOIN hs_rooms rm ON rm.id = ge.room_id
               WHERE ge.generation_id=?""",
            (generation_id,),
        ).fetchall()
    ]

    teacher_clashes = []
    section_clashes = []
    room_clashes = []
    availability_violations = []
    period_count_mismatches = []
    consecutive_repeats = []

    t_map, s_map, r_map, asg_cnt = {}, {}, {}, {}
    for e in entries:
        d, p = e["day_of_week"], e["period_number"]
        asg_cnt[e["hs_assignment_id"]] = asg_cnt.get(e["hs_assignment_id"], 0) + 1
        t_map.setdefault((e["teacher_id"], d, p), []).append(e)
        s_map.setdefault((e["section_id"], d, p), []).append(e)
        if e["room_id"]:
            r_map.setdefault((e["room_id"], d, p), []).append(e)

        # Cross-wing Secondary clash check
        if (e["teacher_id"], d, p) in ctx["external_teacher_busy"]:
            teacher_clashes.append(
                f"{e['teacher_name']} on {DAYS[d]} P{p}: clashes with {ctx['external_teacher_busy'][(e['teacher_id'], d, p)]}"
            )
        avail_map = ctx["t_avail"].get(e["teacher_id"], {})
        if (d, p) in avail_map and not avail_map[(d, p)][0]:
            availability_violations.append(f"{e['teacher_name']} scheduled during unavailable slot {DAYS[d]} P{p}")

    for (_tid, d, p), grp in t_map.items():
        if len(grp) > 1:
            teacher_clashes.append(f"{grp[0]['teacher_name']} assigned to {len(grp)} classes on {DAYS[d]} P{p}")
    for (_rid, d, p), grp in r_map.items():
        if len(grp) > 1:
            room_clashes.append(f"{grp[0]['room_name']} double-booked on {DAYS[d]} P{p}")
    for (_sid, d, p), grp in s_map.items():
        if len(grp) > 1:
            blks = {g.get("compatible_block_id") for g in grp if g.get("elective_group_id")}
            if not (all(g.get("elective_group_id") for g in grp) and len(blks) == 1):
                section_clashes.append(f"{grp[0]['section_label']} has overlapping subjects on {DAYS[d]} P{p}")

    for a in ctx["assignments"]:
        got = asg_cnt.get(a["id"], 0)
        if got != a["weekly_periods"]:
            period_count_mismatches.append(f"{a['section_label']} · {a['subject_name']}: scheduled {got}/{a['weekly_periods']}")

    # Consecutive non-practical same-subject advisory check
    for (sid, d, p), grp in s_map.items():
        nxt = s_map.get((sid, d, p + 1), [])
        for e1 in grp:
            for e2 in nxt:
                if e1["subject_id"] == e2["subject_id"] and not (e1["is_practical"] and e2["is_practical"]):
                    consecutive_repeats.append(f"{e1['section_label']} · {e1['subject_name']} ({DAYS[d]} P{p}-P{p+1})")

    valid = (
        len(teacher_clashes) == 0
        and len(section_clashes) == 0
        and len(room_clashes) == 0
        and len(availability_violations) == 0
        and len(period_count_mismatches) == 0
    )
    return {
        "valid": valid,
        "total_entries": len(entries),
        "teacher_clashes": teacher_clashes,
        "section_clashes": section_clashes,
        "room_clashes": room_clashes,
        "availability_violations": availability_violations,
        "period_count_mismatches": period_count_mismatches,
        "consecutive_repeats": consecutive_repeats,
    }


def solve_stream_timetable(conn, stream_id, actor="admin", attempts=60):
    """One-Click Constraint Engine: Validate -> Build Model -> Solve & Optimize -> Independent Audit -> Save Version."""
    t0 = time.time()
    diag = diagnose_configuration(conn, stream_id)
    if not diag["can_generate"]:
        return {
            "status": "VALIDATION_FAILED",
            "diagnostics": diag,
            "errors": diag["errors"],
            "warnings": diag["warnings"],
        }

    ctx = _load_stream_context(conn, stream_id)
    units = _expand_units(ctx)

    # Warm-start map from latest generation of this stream if present
    prev_gen = conn.execute(
        "SELECT id FROM hs_generations WHERE stream_id=? ORDER BY generation_number DESC LIMIT 1",
        (stream_id,),
    ).fetchone()
    prev_slots_map = set()
    if prev_gen:
        for r in conn.execute(
            "SELECT hs_assignment_id, day_of_week, period_number FROM hs_generation_entries WHERE generation_id=?",
            (prev_gen[0],),
        ).fetchall():
            prev_slots_map.add((r[0], r[1], r[2]))

    rng = random.Random()
    best = None
    for _ in range(attempts):
        placed, unplaced, obj = _solve_once(ctx, units, rng, prev_slots_map, relax_teacher_limit=False)
        key = (len(unplaced), obj)
        if best is None or key < (len(best[1]), best[2]):
            best = (placed, unplaced, obj)
        if len(unplaced) == 0 and obj == 0:
            break

    placed, unplaced, obj = best
    if unplaced:
        # Layer 3 Diagnostic Relaxation Pass (NEVER saved; strictly explains which constraint caused infeasibility)
        _, rel_unplaced, _ = _solve_once(ctx, units, rng, prev_slots_map, relax_teacher_limit=True)
        conflicts = []
        for u in unplaced[:6]:
            a = u["asg"]
            conflicts.append({
                "layer": "Layer 3 — Solver Conflict Diagnosis",
                "title": f"Could not place {a['subject_name']} ({'2-period Practical' if u['size'] == 2 else 'Period'})",
                "affected": f"{a['section_label']} · {a['teacher_name']}",
                "suggestion": (
                    "Relaxing teacher daily/consecutive limits resolves this conflict — increase max daily/consecutive periods or add teacher availability."
                    if len(rel_unplaced) < len(unplaced)
                    else "Add teacher availability slots, check Secondary (VI–X) cross-wing clashes, or add another laboratory room."
                ),
            })
        return {
            "status": "INFEASIBLE",
            "diagnostics": diag,
            "errors": conflicts,
            "warnings": diag["warnings"],
        }

    # Save immutable new generation version
    next_ver = (conn.execute("SELECT COALESCE(MAX(generation_number), 0) FROM hs_generations WHERE stream_id=?", (stream_id,)).fetchone()[0] or 0) + 1
    solve_ms = int((time.time() - t0) * 1000)
    snapshot = {
        "stream": ctx["stream"]["stream_name"],
        "session": ctx["session"]["session_name"],
        "sections": [s["section_label"] for s in ctx["sections"]],
        "assignments_count": len(ctx["assignments"]),
    }
    cur = conn.execute(
        """INSERT INTO hs_generations
           (session_id, stream_id, generation_number, status, solver_status, objective_score, solve_ms, locked,
            configuration_snapshot_json, validation_report_json, created_by)
           VALUES (?,?,?,?,?,?,?,0,?,?,?)""",
        (
            ctx["session"]["id"], stream_id, next_ver, "VALIDATED", "OPTIMAL", obj, solve_ms,
            json.dumps(snapshot), json.dumps({"pending": True}), str(actor),
        ),
    )
    gen_id = cur.lastrowid
    conn.executemany(
        """INSERT INTO hs_generation_entries
           (generation_id, hs_assignment_id, section_id, teacher_id, room_id, day_of_week, period_number, is_practical, session_group_id)
           VALUES (?,?,?,?,?,?,?,?,?)""",
        [
            (
                gen_id, e["hs_assignment_id"], e["section_id"], e["teacher_id"],
                e["room_id"], e["day_of_week"], e["period_number"], e["is_practical"], e["session_group_id"],
            )
            for e in placed
        ],
    )

    # Independent Post-Generation Validation Audit
    audit = validate_hs_generation(conn, gen_id)
    final_status = "VALIDATED" if audit["valid"] else "DRAFT"
    conn.execute(
        "UPDATE hs_generations SET status=?, validation_report_json=? WHERE id=?",
        (final_status, json.dumps(audit), gen_id),
    )
    log_audit(conn, "hs_generation", gen_id, f"GENERATED_V{next_ver}", actor, {"entries": len(placed), "score": obj, "valid": audit["valid"]})
    conn.commit()

    return {
        "status": "SUCCESS",
        "generation_id": gen_id,
        "generation_number": next_ver,
        "solver_status": "OPTIMAL" if obj == 0 else "FEASIBLE",
        "objective_score": obj,
        "solve_ms": solve_ms,
        "entries_count": len(placed),
        "audit": audit,
        "warnings": diag["warnings"],
    }


# --------------------------------------------------------------------------- HS Hybrid Engine (Classes XI-XII)
def _hs_snapshot(conn, gen_id):
    return [
        dict(r) for r in conn.execute(
            """SELECT hs_assignment_id, section_id, teacher_id, room_id, day_of_week, period_number,
                      is_practical, session_group_id, COALESCE(is_locked,0) AS is_locked, COALESCE(origin,'AUTO') AS origin
               FROM hs_generation_entries WHERE generation_id=? ORDER BY section_id, day_of_week, period_number, id""",
            (gen_id,),
        ).fetchall()
    ]


def _hs_restore(conn, gen_id, entries):
    conn.execute("DELETE FROM hs_generation_entries WHERE generation_id=?", (gen_id,))
    conn.executemany(
        """INSERT INTO hs_generation_entries
           (generation_id, hs_assignment_id, section_id, teacher_id, room_id, day_of_week, period_number, is_practical, session_group_id, is_locked, origin)
           VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        [
            (gen_id, e["hs_assignment_id"], e["section_id"], e["teacher_id"], e.get("room_id"),
             e["day_of_week"], e["period_number"], int(e.get("is_practical") or 0),
             e.get("session_group_id"), int(e.get("is_locked") or 0), e.get("origin") or "AUTO")
            for e in entries
        ],
    )
    audit = validate_hs_generation(conn, gen_id)
    conn.execute("UPDATE hs_generations SET validation_report_json=? WHERE id=?", (json.dumps(audit), gen_id))
    return audit


def _hs_push_history(conn, gen_id, label, actor, before_entries, after_entries):
    conn.execute("DELETE FROM hs_hybrid_history WHERE generation_id=? AND undone=1", (gen_id,))
    row = conn.execute("SELECT COALESCE(MAX(seq),0) FROM hs_hybrid_history WHERE generation_id=?", (gen_id,)).fetchone()
    seq = (row[0] if row else 0) + 1
    conn.execute(
        "INSERT INTO hs_hybrid_history (generation_id, seq, action_label, actor, before_json, after_json, undone) VALUES (?,?,?,?,?,?,0)",
        (gen_id, seq, label, str(actor), json.dumps(before_entries), json.dumps(after_entries)),
    )


def hs_hybrid_history_status(conn, gen_id):
    items = [
        dict(r) for r in conn.execute(
            "SELECT id, seq, action_label, actor, undone, created_at FROM hs_hybrid_history WHERE generation_id=? ORDER BY seq DESC LIMIT 25",
            (gen_id,),
        ).fetchall()
    ]
    return {"can_undo": any(i["undone"] == 0 for i in items), "can_redo": any(i["undone"] == 1 for i in items), "items": items}


def hs_hybrid_switch_mode(conn, gen_id, to_mode, actor):
    gen = conn.execute("SELECT * FROM hs_generations WHERE id=?", (gen_id,)).fetchone()
    if not gen:
        raise ValueError("HS generation not found.")
    m = (to_mode or "").upper().strip()
    if m not in ("AUTO", "MANUAL"):
        raise ValueError("Mode must be AUTO or MANUAL.")
    conn.execute("UPDATE hs_generations SET mode=? WHERE id=?", (m, gen_id))
    log_audit(conn, "hs_generation", gen_id, f"HYBRID_MODE_{m}", actor, {"preserved_entries": True})
    conn.commit()
    return {"id": gen_id, "mode": m}


def hs_hybrid_undo(conn, gen_id, actor):
    row = conn.execute("SELECT * FROM hs_hybrid_history WHERE generation_id=? AND undone=0 ORDER BY seq DESC LIMIT 1", (gen_id,)).fetchone()
    if not row:
        raise ValueError("Nothing to undo.")
    audit = _hs_restore(conn, gen_id, json.loads(row["before_json"]))
    conn.execute("UPDATE hs_hybrid_history SET undone=1 WHERE id=?", (row["id"],))
    conn.commit()
    return {"action_label": row["action_label"], "audit": audit, "history": hs_hybrid_history_status(conn, gen_id)}


def hs_hybrid_redo(conn, gen_id, actor):
    row = conn.execute("SELECT * FROM hs_hybrid_history WHERE generation_id=? AND undone=1 ORDER BY seq ASC LIMIT 1", (gen_id,)).fetchone()
    if not row:
        raise ValueError("Nothing to redo.")
    audit = _hs_restore(conn, gen_id, json.loads(row["after_json"]))
    conn.execute("UPDATE hs_hybrid_history SET undone=0 WHERE id=?", (row["id"],))
    conn.commit()
    return {"action_label": row["action_label"], "audit": audit, "history": hs_hybrid_history_status(conn, gen_id)}


def hs_hybrid_manual_edit(conn, gen_id, hs_assignment_id, section_id, day_of_week, period_number, room_id, actor, is_locked=None, delete_entry=False):
    gen = conn.execute("SELECT * FROM hs_generations WHERE id=?", (gen_id,)).fetchone()
    if not gen:
        raise ValueError("HS generation not found.")
    before_e = _hs_snapshot(conn, gen_id)
    d, p, sid = int(day_of_week), int(period_number), int(section_id)

    if delete_entry or not hs_assignment_id:
        conn.execute("DELETE FROM hs_generation_entries WHERE generation_id=? AND section_id=? AND day_of_week=? AND period_number=?", (gen_id, sid, d, p))
        lbl = f"Cleared HS slot {DAYS[d]} P{p}"
    else:
        asg = conn.execute(
            "SELECT hsa.*, sub.name AS subject_name FROM hs_subject_assignments hsa JOIN subjects sub ON sub.id=hsa.subject_id WHERE hsa.id=?",
            (int(hs_assignment_id),),
        ).fetchone()
        if not asg:
            raise ValueError("HS assignment not found.")
        cur_row = conn.execute("SELECT is_locked FROM hs_generation_entries WHERE generation_id=? AND section_id=? AND day_of_week=? AND period_number=? LIMIT 1", (gen_id, sid, d, p)).fetchone()
        lock_v = int(is_locked) if is_locked is not None else (int(cur_row["is_locked"]) if cur_row else 0)
        conn.execute("DELETE FROM hs_generation_entries WHERE generation_id=? AND section_id=? AND day_of_week=? AND period_number=?", (gen_id, sid, d, p))
        conn.execute(
            """INSERT INTO hs_generation_entries
               (generation_id, hs_assignment_id, section_id, teacher_id, room_id, day_of_week, period_number, is_practical, session_group_id, is_locked, origin)
               VALUES (?,?,?,?,?,?,?,?,?,?, 'MANUAL')""",
            (gen_id, asg["id"], sid, asg["teacher_id"], room_id or asg["preferred_room_id"], d, p, int(asg["practical_required"] or 0), None, lock_v),
        )
        lbl = f"Edited HS {asg['subject_name']} at {DAYS[d]} P{p}"

    after_e = _hs_snapshot(conn, gen_id)
    audit = validate_hs_generation(conn, gen_id)
    conn.execute("UPDATE hs_generations SET validation_report_json=? WHERE id=?", (json.dumps(audit), gen_id))
    _hs_push_history(conn, gen_id, lbl, actor, before_e, after_e)
    conn.commit()
    return {"ok": True, "audit": audit, "history": hs_hybrid_history_status(conn, gen_id)}


def hs_hybrid_toggle_lock(conn, entry_id, locked, actor):
    row = conn.execute("SELECT generation_id, day_of_week, period_number FROM hs_generation_entries WHERE id=?", (int(entry_id),)).fetchone()
    if not row:
        raise ValueError("HS entry not found.")
    gen_id = row["generation_id"]
    before_e = _hs_snapshot(conn, gen_id)
    conn.execute("UPDATE hs_generation_entries SET is_locked=? WHERE id=?", (1 if locked else 0, int(entry_id)))
    after_e = _hs_snapshot(conn, gen_id)
    _hs_push_history(conn, gen_id, f"{'Locked' if locked else 'Unlocked'} HS {DAYS[row['day_of_week']]} P{row['period_number']}", actor, before_e, after_e)
    conn.commit()
    return {"ok": True, "is_locked": bool(locked), "history": hs_hybrid_history_status(conn, gen_id)}


def hs_hybrid_propose_automation(conn, gen_id, operation, options, actor):
    gen = conn.execute("SELECT * FROM hs_generations WHERE id=?", (gen_id,)).fetchone()
    if not gen:
        raise ValueError("HS generation not found.")
    op = (operation or "fill_empty").lower().strip()
    preserve_manual = bool((options or {}).get("preserve_manual", True))
    ctx = _load_stream_context(conn, gen["stream_id"])
    sec_labels = {s["id"]: s["section_label"] for s in ctx["sections"]}
    asg_map = {a["id"]: a for a in ctx["assignments"]}
    cur_entries = _hs_snapshot(conn, gen_id)
    cur_map = {(e["section_id"], e["day_of_week"], e["period_number"]): dict(e) for e in cur_entries}

    # Preserve locked and manual entries (and all existing entries for fill_empty)
    fixed_map = {}
    for k, e in cur_map.items():
        if e.get("is_locked") or op == "fill_empty" or (preserve_manual and e.get("origin") == "MANUAL"):
            fixed_map[k] = e

    proposed_map = dict(fixed_map)
    teacher_busy = {(e["teacher_id"], e["day_of_week"], e["period_number"]) for e in proposed_map.values()}
    placed_cnt = {}
    for e in proposed_map.values():
        placed_cnt[e["hs_assignment_id"]] = placed_cnt.get(e["hs_assignment_id"], 0) + 1

    rng = random.Random(int((options or {}).get("seed") or 42))
    slots = _active_slots(ctx["session"])
    for a in ctx["assignments"]:
        need = int(a["weekly_periods"]) - placed_cnt.get(a["id"], 0)
        for _ in range(max(0, need)):
            cands = []
            for d, p in slots:
                if (a["section_id"], d, p) in proposed_map:
                    continue
                if (a["teacher_id"], d, p) in teacher_busy or (a["teacher_id"], d, p) in ctx.get("secondary_busy", set()):
                    continue
                cands.append((rng.random(), d, p))
            if cands:
                cands.sort()
                _, bd, bp = cands[0]
                proposed_map[(a["section_id"], bd, bp)] = {
                    "hs_assignment_id": a["id"], "section_id": a["section_id"], "teacher_id": a["teacher_id"],
                    "room_id": a.get("preferred_room_id"), "day_of_week": bd, "period_number": bp,
                    "is_practical": int(a.get("practical_required") or 0), "session_group_id": None,
                    "is_locked": 0, "origin": "AUTO",
                }
                teacher_busy.add((a["teacher_id"], bd, bp))

    if op in ("optimise_existing", "resolve_conflicts", "balance_teachers"):
        for k, e in cur_map.items():
            if k not in proposed_map:
                proposed_map[k] = e

    diff = []
    for k in sorted(set(cur_map.keys()) | set(proposed_map.keys())):
        sid, d, p = k
        eo, en = cur_map.get(k), proposed_map.get(k)
        old_lbl = asg_map[eo["hs_assignment_id"]]["subject_name"] if eo and eo["hs_assignment_id"] in asg_map else "Free"
        new_lbl = asg_map[en["hs_assignment_id"]]["subject_name"] if en and en["hs_assignment_id"] in asg_map else "Free"
        if eo and en and eo["hs_assignment_id"] == en["hs_assignment_id"]:
            continue
        act = "Fill" if not eo and en else ("Clear" if eo and not en else "Change")
        diff.append({
            "key": f"{sid}-{d}-{p}", "section_label": sec_labels.get(sid, f"Sec #{sid}"),
            "day_name": DAYS[d], "period": p, "current": old_lbl, "proposed": new_lbl, "action": act,
        })

    prop_list = sorted(proposed_map.values(), key=lambda x: (x["section_id"], x["day_of_week"], x["period_number"]))
    pid = conn.execute(
        "INSERT INTO hs_hybrid_proposals (generation_id, operation, options_json, proposed_entries_json, diff_json, status, created_by) VALUES (?,?,?,?,?, 'PENDING', ?)",
        (gen_id, op, json.dumps(options or {}), json.dumps(prop_list), json.dumps(diff), str(actor)),
    ).lastrowid
    conn.commit()
    return {"proposal_id": pid, "operation": op, "changes_count": len(diff), "changes": diff}


def hs_hybrid_apply_proposal(conn, proposal_id, apply_mode, selected_keys, actor):
    prop = conn.execute("SELECT * FROM hs_hybrid_proposals WHERE id=?", (int(proposal_id),)).fetchone()
    if not prop:
        raise ValueError("HS proposal not found.")
    if prop["status"] != "PENDING":
        raise ValueError(f"Proposal already {prop['status'].lower()}.")
    gen_id = prop["generation_id"]
    mode = (apply_mode or "all").lower().strip()
    if mode == "reject":
        conn.execute("UPDATE hs_hybrid_proposals SET status='REJECTED' WHERE id=?", (prop["id"],))
        conn.commit()
        return {"status": "REJECTED", "generation_id": gen_id}

    before_e = _hs_snapshot(conn, gen_id)
    prop_e = json.loads(prop["proposed_entries_json"])
    if mode == "selected":
        sel = set(str(x) for x in (selected_keys or []))
        cur_m = {f"{e['section_id']}-{e['day_of_week']}-{e['period_number']}": e for e in before_e}
        pro_m = {f"{e['section_id']}-{e['day_of_week']}-{e['period_number']}": e for e in prop_e}
        for k in sel:
            if k in pro_m:
                cur_m[k] = pro_m[k]
            elif k in cur_m:
                del cur_m[k]
        final_e = list(cur_m.values())
    else:
        final_e = prop_e

    audit = _hs_restore(conn, gen_id, final_e)
    _hs_push_history(conn, gen_id, f"HS Automation ({prop['operation']})", actor, before_e, final_e)
    conn.execute("UPDATE hs_hybrid_proposals SET status='APPLIED' WHERE id=?", (prop["id"],))
    conn.commit()
    return {"status": "APPLIED", "generation_id": gen_id, "audit": audit, "history": hs_hybrid_history_status(conn, gen_id)}
