"""Examination Management v2 (Stage 2): Multi-Mode Seat Plan & 8-Type Exam Duty Manager."""

import json
import sqlite3

from . import admin_ops as ops
from . import exam_mgmt_core as core
from . import foundation as ef


def _interleave(lists: list[list[dict]]) -> list[dict]:
    out: list[dict] = []
    idx = 0
    while True:
        added = False
        for lst in lists:
            if idx < len(lst):
                out.append(lst[idx])
                added = True
        if not added:
            break
        idx += 1
    return out


def validate_seat_plan(conn: sqlite3.Connection, exam_id: int, *, section_ids: list[int] | None = None) -> dict:
    core.ensure_exam_mgmt_v2_schema(conn)
    eid = int(exam_id)
    ex = conn.execute("SELECT * FROM erp_exams WHERE id=?", (eid,)).fetchone()
    if not ex:
        raise LookupError("Examination not found.")

    seats = [
        dict(r)
        for r in conn.execute(
            """SELECT sp.*, st.full_name, e.roll_no, e.section_id, c.name || ' - ' || sec.name AS section_label
               FROM erp_exam_seating sp
               JOIN erp_student_enrolments e ON e.id=sp.enrolment_id
               JOIN erp_student_profiles st ON st.id=e.student_id
               JOIN sections sec ON sec.id=e.section_id
               JOIN classes c ON c.id=sec.class_id
               WHERE sp.exam_id=?
               ORDER BY sp.room_no, sp.seat_no""",
            (eid,),
        ).fetchall()
    ]
    rooms = {r["room_no"].lower(): dict(r) for r in conn.execute("SELECT * FROM erp_exam_rooms").fetchall()}

    seen_enrol: dict[tuple[int, str, str], int] = {}
    seen_seat: dict[tuple[str, str, str, str], int] = {}
    room_counts: dict[str, int] = {}
    errors: list[str] = []

    for s in seats:
        dt = s.get("seat_date") or ""
        sess = s.get("exam_session") or "MORNING"
        k_e = (s["enrolment_id"], dt, sess)
        if k_e in seen_enrol:
            errors.append(f"Duplicate seat assignment for {s['full_name']} ({dt or 'All dates'}).")
        seen_enrol[k_e] = s["id"]

        k_s = (s["room_no"].lower(), s["seat_no"], dt, sess)
        if k_s in seen_seat:
            errors.append(f"Duplicate seat label {s['seat_no']} in {s['room_no']}.")
        seen_seat[k_s] = s["id"]
        room_counts[s["room_no"]] = room_counts.get(s["room_no"], 0) + 1

    for rno, cnt in room_counts.items():
        rm = rooms.get(rno.lower())
        if rm and cnt > int(rm["total_capacity"]):
            errors.append(f"Room {rno} has {cnt} seats assigned, exceeding capacity ({rm['total_capacity']}).")

    # Find target active students (either selected sections or sections in exam_subjects)
    target_secs = section_ids
    if not target_secs:
        target_secs = [
            r[0] for r in conn.execute("SELECT DISTINCT section_id FROM erp_exam_subjects WHERE exam_id=?", (eid,)).fetchall()
        ]
    unassigned: list[dict] = []
    assigned_eids = {s["enrolment_id"] for s in seats}
    if target_secs:
        q = ",".join("?" for _ in target_secs)
        for st in conn.execute(
            f"""SELECT e.id AS enrolment_id, e.roll_no, p.full_name, c.name || ' - ' || sec.name AS section_label
                FROM erp_student_enrolments e
                JOIN erp_student_profiles p ON p.id=e.student_id
                JOIN sections sec ON sec.id=e.section_id
                JOIN classes c ON c.id=sec.class_id
                WHERE e.session_id=? AND e.section_id IN ({q}) AND e.enrolment_status='ACTIVE'
                ORDER BY sec.id, CAST(e.roll_no AS INTEGER), e.roll_no""",
            [ex["session_id"], *target_secs],
        ).fetchall():
            if st["enrolment_id"] not in assigned_eids:
                unassigned.append(dict(st))

    return {
        "exam_id": eid,
        "valid": len(errors) == 0,
        "assigned_count": len(seats),
        "unassigned_count": len(unassigned),
        "unassigned_students": unassigned[:50],
        "room_counts": room_counts,
        "errors": errors,
    }


def generate_seat_plan_v2(conn: sqlite3.Connection, exam_id: int, body: dict, user: dict, *, ip: str = "") -> dict:
    core.ensure_exam_mgmt_v2_schema(conn)
    if user.get("role") not in ("super_admin", "principal", "academic", "office"):
        raise PermissionError("Insufficient permissions to generate seat plans.")
    eid = int(exam_id)
    ex = conn.execute("SELECT * FROM erp_exams WHERE id=?", (eid,)).fetchone()
    if not ex:
        raise LookupError("Examination not found.")
    b = body or {}

    mode = str(b.get("arrangement_mode") or "SECTION_WISE").strip().upper()
    if mode not in {m for m, _ in core.SEATING_MODES}:
        mode = "SECTION_WISE"
    seat_date = ops._parse_iso_date_opt(b.get("seat_date"), "seat_date") or (ex["start_date"] or core._today())
    esess = str(b.get("exam_session") or "MORNING").strip().upper()
    if esess not in ("MORNING", "AFTERNOON"):
        esess = "MORNING"

    sec_ids = [int(x) for x in (b.get("section_ids") or []) if str(x).isdigit()]
    if not sec_ids and b.get("section_id"):
        sec_ids = [int(b["section_id"])]
    if not sec_ids:
        sec_ids = [r[0] for r in conn.execute("SELECT DISTINCT section_id FROM erp_exam_subjects WHERE exam_id=?", (eid,)).fetchall()]
    if not sec_ids:
        raise ValueError("Select at least one section (or configure routine papers first).")

    room_nos = [str(x).strip() for x in (b.get("room_nos") or []) if str(x).strip()]
    if not room_nos and b.get("room_no"):
        room_nos = [str(b["room_no"]).strip()]
    all_rooms = {r["room_no"].lower(): dict(r) for r in core.list_exam_rooms(conn)}
    if not room_nos:
        room_nos = [r["room_no"] for r in core.list_exam_rooms(conn)]

    rooms_cfg: list[dict] = []
    for rno in room_nos:
        rm = all_rooms.get(rno.lower()) or {
            "room_no": rno, "rows_count": int(b.get("rows_count") or 5),
            "cols_count": int(b.get("cols_count") or 6), "total_capacity": int(b.get("room_capacity") or 30),
        }
        rooms_cfg.append(rm)

    # Fetch ordered rosters per section
    rosters_by_sec: list[list[dict]] = []
    all_students: list[dict] = []
    for sc_id in sec_ids:
        rows = [
            dict(r)
            for r in conn.execute(
                """SELECT e.id AS enrolment_id, e.section_id, e.roll_no, p.full_name, p.student_uid, sec.class_id
                   FROM erp_student_enrolments e
                   JOIN erp_student_profiles p ON p.id=e.student_id
                   JOIN sections sec ON sec.id=e.section_id
                   WHERE e.session_id=? AND e.section_id=? AND e.enrolment_status='ACTIVE'
                   ORDER BY CAST(e.roll_no AS INTEGER), e.roll_no, p.full_name""",
                (ex["session_id"], sc_id),
            ).fetchall()
        ]
        if rows:
            rosters_by_sec.append(rows)
            all_students.extend(rows)

    if not all_students:
        raise ValueError("No active students enrolled in selected sections.")

    if mode == "MIXED_CLASS":
        ordered = _interleave(rosters_by_sec)
    elif mode in ("ROLL_ASC", "CLASS_WISE"):
        ordered = sorted(all_students, key=lambda x: (x["class_id"], int(x["roll_no"]) if str(x["roll_no"]).isdigit() else 999999, str(x["roll_no"])))
    else:
        ordered = all_students

    total_cap = sum(int(rm["total_capacity"]) for rm in rooms_cfg)
    if total_cap < len(ordered):
        raise ValueError(f"Selected rooms total capacity ({total_cap}) is less than {len(ordered)} active students.")

    # Clear existing seats for those sections (for this exam & date/session) before clean re-generation
    q_s = ",".join("?" for _ in sec_ids)
    conn.execute(
        f"""DELETE FROM erp_exam_seating
            WHERE exam_id=? AND enrolment_id IN (SELECT id FROM erp_student_enrolments WHERE session_id=? AND section_id IN ({q_s}))""",
        [eid, ex["session_id"], *sec_ids],
    )

    ver_no = conn.execute("SELECT COALESCE(MAX(version_no), 0) FROM erp_exam_seating_versions WHERE exam_id=?", (eid,)).fetchone()[0] + 1
    step = 2 if mode == "ALTERNATE_SEAT" else 1

    # Generate slot coordinates across configured rooms
    slots_pool: list[tuple[str, int, int, str]] = []
    for rm in rooms_cfg:
        rc = int(rm["rows_count"] or 5)
        cc = int(rm["cols_count"] or 6)
        cap = int(rm["total_capacity"] or (rc * cc))
        taken = 0
        for r_i in range(1, rc + 1):
            for c_i in range(1, cc + 1):
                if step == 2 and ((r_i + c_i) % 2 == 1) and (total_cap // 2 >= len(ordered)):
                    continue
                if taken >= cap:
                    break
                slots_pool.append((rm["room_no"], r_i, c_i, f"{rm['room_no']}-R{r_i}C{c_i}"))
                taken += 1
        # Fallback if alternate spacing wasn't enough seats
    if len(slots_pool) < len(ordered):
        slots_pool = []
        for rm in rooms_cfg:
            rc = int(rm["rows_count"] or 5)
            cc = int(rm["cols_count"] or 6)
            cap = int(rm["total_capacity"] or (rc * cc))
            for idx_s in range(cap):
                r_i = (idx_s // cc) + 1
                c_i = (idx_s % cc) + 1
                slots_pool.append((rm["room_no"], r_i, c_i, f"{rm['room_no']}-R{r_i}C{c_i}"))

    uname = user.get("username", "")
    for idx, stu in enumerate(ordered):
        rno, r_i, c_i, slabel = slots_pool[idx]
        conn.execute(
            """INSERT INTO erp_exam_seating
               (exam_id, enrolment_id, room_no, seat_no, assigned_by, seat_date, exam_session, row_no, col_no, arrangement_mode, version_no)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (eid, stu["enrolment_id"], rno, slabel, uname, seat_date, esess, r_i, c_i, mode, ver_no),
        )

    summary = {"total_assigned": len(ordered), "rooms_used": list({slots_pool[i][0] for i in range(len(ordered))}), "mode": mode, "date": seat_date, "session": esess}
    conn.execute(
        "INSERT INTO erp_exam_seating_versions (exam_id, version_no, arrangement_mode, summary_json, created_by) VALUES (?,?,?,?,?)",
        (eid, ver_no, mode, json.dumps(summary), uname),
    )
    ef.log_audit(conn, user=user, module_code="exams", action="SEAT_PLAN_GEN_V2", entity_type="erp_exam_seating", entity_id=str(eid), summary=f"Generated {mode} seat plan v{ver_no} ({len(ordered)} seats)", ip=ip)
    conn.commit()
    return {
        "exam_id": eid,
        "version_no": ver_no,
        "validation": validate_seat_plan(conn, eid, section_ids=sec_ids),
        "seating": list_seat_plan_v2(conn, eid),
    }


def list_seat_plan_v2(conn: sqlite3.Connection, exam_id: int, *, room_no: str = "") -> list[dict]:
    core.ensure_exam_mgmt_v2_schema(conn)
    sql = """
        SELECT sp.*, st.full_name, st.student_uid, e.roll_no, e.section_id,
               c.name || ' - ' || sec.name AS section_label
        FROM erp_exam_seating sp
        JOIN erp_student_enrolments e ON e.id=sp.enrolment_id
        JOIN erp_student_profiles st ON st.id=e.student_id
        JOIN sections sec ON sec.id=e.section_id
        JOIN classes c ON c.id=sec.class_id
        WHERE sp.exam_id=?
    """
    params: list = [int(exam_id)]
    if room_no:
        sql += " AND LOWER(sp.room_no)=LOWER(?)"
        params.append(room_no.strip())
    sql += " ORDER BY sp.room_no, sp.row_no, sp.col_no, sp.seat_no"
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def update_single_seat(conn: sqlite3.Connection, seat_id: int, body: dict, user: dict, *, ip: str = "") -> dict:
    core.ensure_exam_mgmt_v2_schema(conn)
    if user.get("role") not in ("super_admin", "principal", "academic", "office"):
        raise PermissionError("Insufficient permissions to edit seat assignments.")
    row = conn.execute("SELECT * FROM erp_exam_seating WHERE id=?", (int(seat_id),)).fetchone()
    if not row:
        raise LookupError("Seat record not found.")
    b = body or {}
    rno = str(b.get("room_no") or row["room_no"]).strip()
    sno = str(b.get("seat_no") or row["seat_no"]).strip()
    clash = conn.execute(
        "SELECT id FROM erp_exam_seating WHERE exam_id=? AND LOWER(room_no)=LOWER(?) AND LOWER(seat_no)=LOWER(?) AND id != ?",
        (row["exam_id"], rno, sno, int(seat_id)),
    ).fetchone()
    if clash:
        raise ValueError(f"Seat {sno} in {rno} is already occupied.")
    conn.execute("UPDATE erp_exam_seating SET room_no=?, seat_no=?, arrangement_mode='MANUAL' WHERE id=?", (rno, sno, int(seat_id)))
    ef.log_audit(conn, user=user, module_code="exams", action="SEAT_EDIT", entity_type="erp_exam_seating", entity_id=str(seat_id), summary=f"Moved seat #{seat_id} -> {rno} / {sno}", ip=ip)
    conn.commit()
    return dict(conn.execute("SELECT * FROM erp_exam_seating WHERE id=?", (int(seat_id),)).fetchone())


# ---------------------------------------------------------------------------
# Activity 2B: 8-Type Duty Management, Own-Subject & Limit Checks, Auto-Allocate
# ---------------------------------------------------------------------------

def assign_duty_v2(conn: sqlite3.Connection, exam_id: int, body: dict, user: dict, *, ip: str = "") -> dict:
    core.ensure_exam_mgmt_v2_schema(conn)
    if user.get("role") not in ("super_admin", "principal", "academic", "office"):
        raise PermissionError("Insufficient permissions to assign examination duties.")
    eid = int(exam_id)
    ex = conn.execute("SELECT * FROM erp_exams WHERE id=?", (eid,)).fetchone()
    if not ex:
        raise LookupError("Examination not found.")
    b = body or {}
    tid = int(b.get("teacher_id") or 0)
    ddate = ops._parse_iso_date_opt(b.get("duty_date"), "duty_date")
    stime = str(b.get("start_time") or "09:30").strip()
    etime = str(b.get("end_time") or "12:30").strip()
    rno = str(b.get("room_no") or "").strip()
    rtype = str(b.get("role_type") or "INVIGILATOR").strip().upper()
    if not tid or not ddate or not rno:
        raise ValueError("teacher_id, duty_date, and room_no are required.")
    if rtype not in core.VALID_DUTY_TYPES:
        raise ValueError("Invalid duty type.")

    on_leave = conn.execute(
        """SELECT l.id FROM erp_staff_leaves l
           JOIN erp_staff_profiles sp ON sp.id=l.staff_id
           WHERE sp.teacher_id=? AND l.status='APPROVED' AND l.start_date <= ? AND l.end_date >= ?""",
        (tid, ddate, ddate),
    ).fetchone()
    if on_leave:
        raise ValueError("Teacher has an approved leave on this date.")

    existing = conn.execute(
        "SELECT id, room_no, start_time, end_time FROM erp_exam_duties WHERE exam_id=? AND duty_date=? AND teacher_id=?",
        (eid, ddate, tid),
    ).fetchall()
    for d in existing:
        if core._times_overlap(d["start_time"], d["end_time"], stime, etime):
            raise ValueError(f"Teacher already assigned to {d['room_no']} ({d['start_time']}-{d['end_time']}) on {ddate}.")

    rules = core.get_exam_rules(conn, exam_id=eid)
    warnings: list[str] = []

    if int(rules.get("avoid_own_subject_invigilation") or 0) == 1:
        own = conn.execute(
            """SELECT sub.name FROM erp_exam_subjects es
               JOIN assignments a ON a.section_id=es.section_id AND a.subject_id=es.subject_id
               JOIN subjects sub ON sub.id=es.subject_id
               WHERE es.exam_id=? AND es.exam_date=? AND LOWER(COALESCE(es.room_no,''))=LOWER(?) AND a.teacher_id=?""",
            (eid, ddate, rno, tid),
        ).fetchall()
        if own:
            msg = f"Teacher teaches own subject ({own[0][0]}) scheduled in {rno} on {ddate}."
            if not b.get("allow_own_subject"):
                raise ValueError(msg + " Pass allow_own_subject to override.")
            warnings.append(msg)

    cnt_d = conn.execute("SELECT COUNT(*) FROM erp_exam_duties WHERE exam_id=? AND teacher_id=?", (eid, tid)).fetchone()[0]
    max_d = int(rules.get("max_duties_per_teacher") or 6)
    if cnt_d >= max_d:
        warnings.append(f"Teacher will exceed configured maximum duties ({cnt_d + 1} > {max_d}).")

    esess = str(b.get("exam_session") or ("AFTERNOON" if stime >= "13:00" else "MORNING")).strip().upper()
    desig = str(b.get("designation") or "Assistant Teacher").strip()
    rep_time = str(b.get("reporting_time") or "09:00").strip()

    cur = conn.execute(
        """INSERT INTO erp_exam_duties
           (exam_id, duty_date, start_time, end_time, room_no, teacher_id, role_type, remarks, assigned_by, exam_session, designation, reporting_time, duty_status)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,'ASSIGNED')""",
        (eid, ddate, stime, etime, rno, tid, rtype, str(b.get("remarks") or "").strip(), user.get("username", ""), esess, desig, rep_time),
    )
    did = cur.lastrowid
    ef.log_audit(conn, user=user, module_code="exams", action="DUTY_ASSIGN_V2", entity_type="erp_exam_duties", entity_id=str(did), summary=f"Assigned {rtype} teacher #{tid} -> {rno} on {ddate}", ip=ip)
    conn.commit()
    row = dict(conn.execute("SELECT d.*, t.name AS teacher_name FROM erp_exam_duties d JOIN teachers t ON t.id=d.teacher_id WHERE d.id=?", (did,)).fetchone())
    row["warnings"] = warnings
    return row


def auto_allocate_duties_v2(conn: sqlite3.Connection, exam_id: int, body: dict, user: dict, *, ip: str = "") -> dict:
    core.ensure_exam_mgmt_v2_schema(conn)
    if user.get("role") not in ("super_admin", "principal", "academic", "office"):
        raise PermissionError("Insufficient permissions to auto-allocate duties.")
    eid = int(exam_id)
    ex = conn.execute("SELECT * FROM erp_exams WHERE id=?", (eid,)).fetchone()
    if not ex:
        raise LookupError("Examination not found.")

    slots = conn.execute(
        """SELECT DISTINCT exam_date, start_time, end_time, COALESCE(NULLIF(room_no,''), 'Room 101') AS room_no
           FROM erp_exam_subjects WHERE exam_id=? AND COALESCE(exam_date,'') != ''
           ORDER BY exam_date, start_time, room_no""",
        (eid,),
    ).fetchall()
    if not slots:
        raise ValueError("Configure routine paper dates before auto-allocating invigilators.")

    teachers = [dict(r) for r in conn.execute("SELECT id, name FROM teachers ORDER BY id").fetchall()]
    if not teachers:
        raise ValueError("No teachers registered in master directory.")

    rules = core.get_exam_rules(conn, exam_id=eid)
    max_d = int(rules.get("max_duties_per_teacher") or 6)
    assigned_cnt = 0
    skipped: list[str] = []

    t_idx = 0
    for sl in slots:
        # Skip if room+date+time already has an INVIGILATOR
        has_inv = conn.execute(
            "SELECT 1 FROM erp_exam_duties WHERE exam_id=? AND duty_date=? AND start_time=? AND LOWER(room_no)=LOWER(?)",
            (eid, sl["exam_date"], sl["start_time"], sl["room_no"]),
        ).fetchone()
        if has_inv:
            continue

        placed = False
        for _ in range(len(teachers)):
            t = teachers[t_idx % len(teachers)]
            t_idx += 1
            cur_total = conn.execute("SELECT COUNT(*) FROM erp_exam_duties WHERE exam_id=? AND teacher_id=?", (eid, t["id"])).fetchone()[0]
            if cur_total >= max_d:
                continue
            try:
                assign_duty_v2(conn, eid, {
                    "teacher_id": t["id"],
                    "duty_date": sl["exam_date"],
                    "start_time": sl["start_time"],
                    "end_time": sl["end_time"],
                    "room_no": sl["room_no"],
                    "role_type": "INVIGILATOR",
                    "allow_own_subject": False,
                }, user, ip=ip)
                assigned_cnt += 1
                placed = True
                break
            except ValueError:
                continue
        if not placed:
            skipped.append(f"{sl['exam_date']} {sl['room_no']}")

    return {"assigned": assigned_cnt, "skipped_slots": skipped, "duties": list_duties_v2(conn, eid)}


def list_duties_v2(conn: sqlite3.Connection, exam_id: int) -> list[dict]:
    core.ensure_exam_mgmt_v2_schema(conn)
    return [
        dict(r)
        for r in conn.execute(
            """SELECT d.*, t.name AS teacher_name, COALESCE(t.department,'') AS department
               FROM erp_exam_duties d
               JOIN teachers t ON t.id=d.teacher_id
               WHERE d.exam_id=?
               ORDER BY d.duty_date, d.start_time, d.room_no, d.role_type""",
            (int(exam_id),),
        ).fetchall()
    ]


def update_duty_status(conn: sqlite3.Connection, duty_id: int, status: str, user: dict) -> dict:
    core.ensure_exam_mgmt_v2_schema(conn)
    if user.get("role") not in ("super_admin", "principal", "academic", "office"):
        raise PermissionError("Insufficient permissions to update duty status.")
    st = str(status or "COMPLETED").strip().upper()
    if st not in ("ASSIGNED", "COMPLETED", "EXCUSED"):
        raise ValueError("Duty status must be ASSIGNED, COMPLETED, or EXCUSED.")
    if not conn.execute("SELECT 1 FROM erp_exam_duties WHERE id=?", (int(duty_id),)).fetchone():
        raise LookupError("Duty record not found.")
    conn.execute("UPDATE erp_exam_duties SET duty_status=? WHERE id=?", (st, int(duty_id)))
    conn.commit()
    return dict(conn.execute("SELECT d.*, t.name AS teacher_name FROM erp_exam_duties d JOIN teachers t ON t.id=d.teacher_id WHERE d.id=?", (int(duty_id),)).fetchone())


def delete_duty_v2(conn: sqlite3.Connection, duty_id: int, user: dict) -> dict:
    core.ensure_exam_mgmt_v2_schema(conn)
    if user.get("role") not in ("super_admin", "principal", "academic", "office"):
        raise PermissionError("Insufficient permissions to remove duties.")
    cur = conn.execute("DELETE FROM erp_exam_duties WHERE id=?", (int(duty_id),))
    if cur.rowcount == 0:
        raise LookupError("Duty record not found.")
    conn.commit()
    return {"deleted_id": int(duty_id)}
