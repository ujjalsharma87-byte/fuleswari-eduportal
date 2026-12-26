"""Timetable Quality Intelligence: Soft-Rule Inspector, Quality Audit, Smart Substitutions & Swap Optimizer."""
import math
import sqlite3

import scheduler

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]


def _rows(conn: sqlite3.Connection, sql: str, args=()) -> list:
    return [dict(r) for r in conn.execute(sql, args).fetchall()]


def _one(conn: sqlite3.Connection, sql: str, args=()):
    r = conn.execute(sql, args).fetchone()
    return dict(r) if r else None


def _max_consecutive(periods: list[int]) -> int:
    if not periods:
        return 0
    s = sorted(set(periods))
    best = cur = 1
    for i in range(1, len(s)):
        if s[i] == s[i - 1] + 1:
            cur += 1
            best = max(best, cur)
        else:
            cur = 1
    return best


def _orphan_gaps(periods: list[int]) -> int:
    if len(periods) < 2:
        return 0
    s = sorted(set(periods))
    gaps = 0
    for i in range(1, len(s)):
        diff = s[i] - s[i - 1] - 1
        if diff == 1:
            gaps += 1
    return gaps


def inspect_slot_quality_warnings(
    conn: sqlite3.Connection,
    section_id: int,
    day: int,
    period: int,
    teacher_id: int,
    subject_id: int,
    subject_name: str,
    subject_type: str,
) -> list[str]:
    """Return human-readable soft-constraint quality warnings for a candidate manual slot placement."""
    notes = []

    # 1. Teacher consecutive streak check on `day`
    t_periods = [
        r["period"]
        for r in _rows(
            conn,
            "SELECT DISTINCT period FROM timetable WHERE teacher_id=? AND day=? AND NOT (section_id=? AND period=?)",
            (teacher_id, day, section_id, period),
        )
    ]
    streak = _max_consecutive(t_periods + [period])
    if streak >= 4:
        notes.append(
            f"Workload ergonomics: placing this class gives the teacher {streak} consecutive periods on {DAYS[day]}."
        )
    if len(set(t_periods + [period])) >= 7:
        notes.append(
            f"High daily load: teacher will have {len(set(t_periods + [period]))} periods on {DAYS[day]}."
        )

    # 2. Duplicate non-practical Core subject on the same day in this section
    if (subject_type or "").lower() not in ("optional",) and "PRACTICAL" not in (subject_name or "").upper():
        same_day_cnt = conn.execute(
            """
            SELECT COUNT(*) FROM timetable tt
              JOIN assignments a ON a.id = tt.assignment_id
             WHERE tt.section_id=? AND tt.day=? AND tt.period!=? AND a.subject_id=?
            """,
            (section_id, day, period, subject_id),
        ).fetchone()[0]
        if same_day_cnt >= 1:
            notes.append(
                f"Distribution notice: {subject_name} is already scheduled on {DAYS[day]} in this section."
            )

    return notes


def audit_timetable_quality(conn: sqlite3.Connection) -> dict:
    """Compute a 0–100 timetable ergonomics & pedagogical quality score alongside hard validation."""
    hard = scheduler.validate_timetable(conn)
    entries = _rows(
        conn,
        """
        SELECT tt.section_id, tt.day, tt.period, tt.teacher_id, a.subject_id,
               sub.name AS subject_name, sub.subject_type, t.name AS teacher_name,
               c.name || ' - ' || s.name AS section_label
          FROM timetable tt
          JOIN assignments a ON a.id = tt.assignment_id
          JOIN subjects sub ON sub.id = a.subject_id
          JOIN teachers t ON t.id = tt.teacher_id
          JOIN sections s ON s.id = tt.section_id
          JOIN classes c ON c.id = s.class_id
        """,
    )

    # Group teacher periods per day (count simultaneous optional in same class/period as 1 teaching slot)
    teacher_day_periods: dict[tuple[int, int], set[int]] = {}
    teacher_names: dict[int, str] = {}
    teacher_weekly: dict[int, set[tuple[int, int]]] = {}

    for e in entries:
        tid = e["teacher_id"]
        teacher_names[tid] = e["teacher_name"]
        teacher_day_periods.setdefault((tid, e["day"]), set()).add(e["period"])
        teacher_weekly.setdefault(tid, set()).add((e["day"], e["period"]))

    long_streaks = []
    total_orphan_gaps = 0
    for (tid, day), pset in sorted(teacher_day_periods.items()):
        plist = sorted(pset)
        mc = _max_consecutive(plist)
        if mc >= 4:
            long_streaks.append(
                {
                    "teacher_id": tid,
                    "teacher": teacher_names[tid],
                    "day": DAYS[day],
                    "consecutive_periods": mc,
                    "periods": plist,
                }
            )
        total_orphan_gaps += _orphan_gaps(plist)

    # Same-day subject repetition check per section (excluding Optionals & Practicals)
    sec_day_sub: dict[tuple[int, int, int], list[int]] = {}
    sec_sub_meta: dict[tuple[int, int], tuple[str, str]] = {}
    for e in entries:
        if (e["subject_type"] or "").lower() == "optional" or "PRACTICAL" in (e["subject_name"] or "").upper():
            continue
        key = (e["section_id"], e["day"], e["subject_id"])
        sec_day_sub.setdefault(key, []).append(e["period"])
        sec_sub_meta[(e["section_id"], e["subject_id"])] = (e["section_label"], e["subject_name"])

    same_day_repeats = []
    for (sid, day, sub_id), plist in sec_day_sub.items():
        if len(plist) > 1:
            sec_lbl, sub_nm = sec_sub_meta[(sid, sub_id)]
            same_day_repeats.append(
                {"section": sec_lbl, "day": DAYS[day], "subject": sub_nm, "periods": sorted(plist)}
            )

    loads = [len(slots) for slots in teacher_weekly.values()]
    avg_load = round(sum(loads) / len(loads), 1) if loads else 0.0
    std_load = round(math.sqrt(sum((x - avg_load) ** 2 for x in loads) / len(loads)), 1) if loads else 0.0

    # Score out of 100
    penalty = (
        (0 if hard.get("valid", True) else 35)
        + min(25, len(long_streaks) * 4)
        + min(20, len(same_day_repeats) * 2)
        + min(15, total_orphan_gaps // 3)
    )
    score = max(0, 100 - penalty)

    return {
        "quality_score": score,
        "hard_valid": bool(hard.get("valid", True)),
        "hard_violations_count": len(hard.get("violations", [])),
        "long_streaks_count": len(long_streaks),
        "long_streaks": long_streaks[:12],
        "same_day_repeats_count": len(same_day_repeats),
        "same_day_repeats": same_day_repeats[:12],
        "orphan_gaps_count": total_orphan_gaps,
        "workload": {
            "active_teachers": len(loads),
            "min_periods": min(loads) if loads else 0,
            "max_periods": max(loads) if loads else 0,
            "avg_periods": avg_load,
            "std_dev": std_load,
        },
    }


def recommend_substitutes(conn: sqlite3.Connection, section_id: int, day: int, period: int) -> list[dict]:
    """Rank free teachers for a substitution slot in (section_id, day, period)."""
    current = _one(
        conn,
        """
        SELECT tt.teacher_id, a.subject_id, sub.name AS subject_name, t.department AS absent_dept
          FROM timetable tt
          JOIN assignments a ON a.id = tt.assignment_id
          JOIN subjects sub ON sub.id = a.subject_id
          JOIN teachers t ON t.id = tt.teacher_id
         WHERE tt.section_id=? AND tt.day=? AND tt.period=?
        """,
        (section_id, day, period),
    )
    target_sub_id = current["subject_id"] if current else None
    absent_tid = current["teacher_id"] if current else None
    target_dept = (current["absent_dept"] or "").strip().lower() if current else ""

    busy_tids = {
        r["teacher_id"]
        for r in _rows(
            conn,
            "SELECT DISTINCT teacher_id FROM timetable WHERE day=? AND period=?",
            (day, period),
        )
    }

    teachers = _rows(conn, "SELECT id, name, department FROM teachers ORDER BY name")
    subject_teachers = {
        r["teacher_id"]
        for r in _rows(conn, "SELECT DISTINCT teacher_id FROM assignments WHERE subject_id=?", (target_sub_id or -1,))
    }

    candidates = []
    for t in teachers:
        tid = t["id"]
        if tid in busy_tids or tid == absent_tid:
            continue
        day_periods = [
            r["period"]
            for r in _rows(conn, "SELECT DISTINCT period FROM timetable WHERE teacher_id=? AND day=?", (tid, day))
        ]
        day_load = len(day_periods)
        new_streak = _max_consecutive(day_periods + [period])

        score = 50
        reasons = []
        if tid in subject_teachers:
            score += 40
            reasons.append("Subject specialist")
        elif target_dept and (t["department"] or "").strip().lower() == target_dept:
            score += 20
            reasons.append("Same department")

        score += max(0, (6 - day_load) * 5)
        reasons.append(f"{day_load} classes today")
        if new_streak >= 4:
            score -= 20
            reasons.append(f"Creates {new_streak}-period streak")

        candidates.append(
            {
                "teacher_id": tid,
                "teacher_name": t["name"],
                "department": t["department"] or "General",
                "day_load": day_load,
                "fit_score": score,
                "rationale": " · ".join(reasons),
            }
        )

    candidates.sort(key=lambda x: (-x["fit_score"], x["day_load"], x["teacher_name"]))
    return candidates[:8]


def optimize_soft_quality(conn: sqlite3.Connection) -> dict:
    """Safe intra-section period-swap optimizer that reduces streaks & same-day repeats without breaking hard rules."""
    before = audit_timetable_quality(conn)
    if not before["hard_valid"]:
        return {"optimized": False, "swaps_applied": 0, "before": before, "after": before}

    sections = _rows(conn, "SELECT id, class_teacher_id FROM sections ORDER BY id")
    swaps_applied = 0
    cur_best_score = before["quality_score"]

    for sec in sections:
        sid = sec["id"]
        ct_id = sec["class_teacher_id"]
        for day in range(6):
            max_p = 4 if day == 5 else 8
            day_rows = _rows(
                conn,
                """
                SELECT tt.id, tt.period, tt.assignment_id, tt.teacher_id,
                       sub.name AS subject_name, sub.subject_type
                  FROM timetable tt
                  JOIN assignments a ON a.id = tt.assignment_id
                  JOIN subjects sub ON sub.id = a.subject_id
                 WHERE tt.section_id=? AND tt.day=?
                """,
                (sid, day),
            )
            # Only consider single-entry periods (never touch multi-assignment simultaneous optional blocks)
            by_p: dict[int, list[dict]] = {}
            for r in day_rows:
                by_p.setdefault(r["period"], []).append(r)
            movable = []
            for p, rlist in sorted(by_p.items()):
                if len(rlist) != 1:
                    continue
                r = rlist[0]
                if p > max_p:
                    continue
                if p == 1 and ct_id and r["teacher_id"] == ct_id:
                    continue
                if scheduler.is_optional_subject(r["subject_type"], r["subject_name"]):
                    continue
                movable.append(r)

            for i in range(len(movable)):
                for j in range(i + 1, len(movable)):
                    r1, r2 = movable[i], movable[j]
                    p1, p2 = r1["period"], r2["period"]
                    if r1["teacher_id"] == r2["teacher_id"]:
                        continue
                    # Enforce P4+ rule on swap target
                    if scheduler.is_p4_plus_subject(r1["subject_name"], r1["subject_type"]) and p2 < 4:
                        continue
                    if scheduler.is_p4_plus_subject(r2["subject_name"], r2["subject_type"]) and p1 < 4:
                        continue

                    # Check zero teacher clash at target periods across all other sections
                    clash1 = conn.execute(
                        "SELECT 1 FROM timetable WHERE teacher_id=? AND day=? AND period=? AND section_id!=?",
                        (r1["teacher_id"], day, p2, sid),
                    ).fetchone()
                    clash2 = conn.execute(
                        "SELECT 1 FROM timetable WHERE teacher_id=? AND day=? AND period=? AND section_id!=?",
                        (r2["teacher_id"], day, p1, sid),
                    ).fetchone()
                    if clash1 or clash2:
                        continue

                    # Compute consecutive streak improvement for the two teachers on `day`
                    t1_other = [
                        x["period"]
                        for x in _rows(
                            conn,
                            "SELECT DISTINCT period FROM timetable WHERE teacher_id=? AND day=? AND id!=?",
                            (r1["teacher_id"], day, r1["id"]),
                        )
                    ]
                    t2_other = [
                        x["period"]
                        for x in _rows(
                            conn,
                            "SELECT DISTINCT period FROM timetable WHERE teacher_id=? AND day=? AND id!=?",
                            (r2["teacher_id"], day, r2["id"]),
                        )
                    ]
                    cur_cost = max(0, _max_consecutive(t1_other + [p1]) - 3) * 10 + max(0, _max_consecutive(t2_other + [p2]) - 3) * 10 + _orphan_gaps(t1_other + [p1]) + _orphan_gaps(t2_other + [p2])
                    new_cost = max(0, _max_consecutive(t1_other + [p2]) - 3) * 10 + max(0, _max_consecutive(t2_other + [p1]) - 3) * 10 + _orphan_gaps(t1_other + [p2]) + _orphan_gaps(t2_other + [p1])

                    if new_cost < cur_cost:
                        conn.execute("SAVEPOINT sp_opt_swap")
                        conn.execute("DELETE FROM timetable WHERE id IN (?, ?)", (r1["id"], r2["id"]))
                        c1 = conn.execute(
                            "INSERT INTO timetable (section_id, day, period, assignment_id, teacher_id) VALUES (?,?,?,?,?)",
                            (sid, day, p2, r1["assignment_id"], r1["teacher_id"]),
                        )
                        c2 = conn.execute(
                            "INSERT INTO timetable (section_id, day, period, assignment_id, teacher_id) VALUES (?,?,?,?,?)",
                            (sid, day, p1, r2["assignment_id"], r2["teacher_id"]),
                        )
                        probe = audit_timetable_quality(conn)
                        if probe["hard_valid"] and probe["quality_score"] >= cur_best_score:
                            conn.execute("RELEASE SAVEPOINT sp_opt_swap")
                            r1["id"], r1["period"] = c1.lastrowid, p2
                            r2["id"], r2["period"] = c2.lastrowid, p1
                            cur_best_score = probe["quality_score"]
                            swaps_applied += 1
                        else:
                            conn.execute("ROLLBACK TO SAVEPOINT sp_opt_swap")
                            conn.execute("RELEASE SAVEPOINT sp_opt_swap")

    conn.commit()
    after = audit_timetable_quality(conn)
    return {
        "optimized": swaps_applied > 0,
        "swaps_applied": swaps_applied,
        "before": before,
        "after": after,
    }
