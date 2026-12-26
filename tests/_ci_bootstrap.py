"""Clean-checkout bootstrap helpers for integration test suites."""
import sqlite3

import class9_engine


def ensure_class9_secondary_demo(conn: sqlite3.Connection) -> None:
    """Seed minimal Class IX secondary sections and assignments when running without data/school.db."""
    if class9_engine.get_ix_sections(conn):
        class9_engine.ensure_ix_schema(conn)
        return

    teachers = [r[0] for r in conn.execute("SELECT id FROM teachers ORDER BY id").fetchall()]
    if len(teachers) < 2:
        cur = conn.execute("INSERT INTO teachers (name, department) VALUES ('CI Extra Teacher', 'Arts')")
        teachers.append(cur.lastrowid)

    cols = {r[1] for r in conn.execute("PRAGMA table_info(classes)").fetchall()}
    existing_ix = conn.execute("SELECT id FROM classes WHERE UPPER(name)='CLASS IX' LIMIT 1").fetchone()
    if existing_ix:
        cls_id = existing_ix["id"]
    elif "wing" in cols:
        cls_id = conn.execute(
            "INSERT INTO classes (name, description, wing) VALUES ('Class IX', 'Secondary - Class IX', 'secondary')"
        ).lastrowid
    else:
        cls_id = conn.execute(
            "INSERT INTO classes (name, description) VALUES ('Class IX', 'Secondary - Class IX')"
        ).lastrowid

    sec_specs = [("A", "General", "Room 9A"), ("B", "General", "Room 9B")]
    sec_ids = []
    for sname, stream, room in sec_specs:
        row = conn.execute("SELECT id FROM sections WHERE class_id=? AND name=?", (cls_id, sname)).fetchone()
        if row:
            sec_ids.append(row["id"])
        else:
            sec_ids.append(
                conn.execute(
                    "INSERT INTO sections (class_id, name, stream, room) VALUES (?, ?, ?, ?)",
                    (cls_id, sname, stream, room),
                ).lastrowid
            )

    sub_specs = [
        ("English", "ENG", "#6366f1", "Core", 6),
        ("Assamese (MIL)", "ASM", "#10b981", "Core", 6),
        ("General Mathematics", "MAT9", "#f59e0b", "Core", 6),
        ("General Science", "GSC", "#0ea5e9", "Core", 6),
        ("Social Science", "SSC", "#a855f7", "Core", 6),
        ("Environmental Science", "EVS", "#22c55e", "Core", 1),
    ]
    sub_ids = []
    for sname, scode, color, stype, ppw in sub_specs:
        srow = conn.execute(
            "SELECT id FROM subjects WHERE code=? AND subject_type=?", (scode, stype)
        ).fetchone()
        if not srow:
            sid = conn.execute(
                "INSERT INTO subjects (name, code, color, subject_type) VALUES (?, ?, ?, ?)",
                (sname, scode, color, stype),
            ).lastrowid
        else:
            sid = srow["id"]
        sub_ids.append((sid, ppw))

    # Leave the last demo teacher unassigned to Class IX so RBAC unassigned-teacher tests stay deterministic.
    pool = teachers[:-1] if len(teachers) > 2 else teachers[:1]
    for sec_id in sec_ids:
        for idx, (sub_id, ppw) in enumerate(sub_ids):
            tid = pool[idx % len(pool)]
            conn.execute(
                "INSERT OR IGNORE INTO assignments (teacher_id, subject_id, section_id, periods_per_week) VALUES (?, ?, ?, ?)",
                (tid, sub_id, sec_id, ppw),
            )

    import db_health

    db_health._backfill_subject_metadata(conn)
    db_health._reconcile_asseb_quotas(conn)
    class9_engine.ensure_ix_schema(conn)
    conn.commit()
