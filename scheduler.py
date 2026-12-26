"""Conflict-free automatic timetable generator & validator (Secondary + Higher Secondary).

Key scheduling rules enforced across Secondary (VI-X) and Higher Secondary (XI-XII):
  1. Strict Teacher-Subject Allocation: Every teacher teaches ONLY their assigned subjects from
     the `assignments` table (verified before saving).
  2. Zero Teacher Conflicts across all classes & both wings (combined Class IX or Class X Optional
     batches teaching the same Optional subject across sections A & B of the same class at the same
     period are counted as 1 class).
  3. Optional Subjects strictly in Period 4, 5, or 6 ONLY (never P1, P2, P3, P7, or P8).
  4. Core Hindi & Core Grammar strictly from Period 4 onward (never P1, P2, or P3); English Grammar
     and Assamese Grammar are scheduled as separate subjects.
  5. Class IX & Class X Simultaneous Optional Blocks: ALL Optional subjects for Class IX run
     simultaneously in one period from {4, 5, 6} (Mon-Fri, 5 days/week), and ALL Optional subjects
     for Class X run simultaneously in a distinct period from {4, 5, 6} (Mon-Fri, 5 days/week).
  6. Class Teacher Period 1 priority & Saturday Half-Day (P1-P4 only, ending by 12:30 PM).
  7. Distinct timetable variant generated on every Auto-Generate click + Pre-Save Validation.
"""
import random
import re
import secrets

DAYS = 6
PERIODS = 8
SATURDAY_DAY = 5
SATURDAY_PERIODS = 4
DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]

# Optional Subjects MUST be scheduled ONLY in Period 4, 5, or 6 (never P1, P2, P3, P7, or P8)
OPTIONAL_ALLOWED_PERIODS = (4, 5, 6)
SIMUL_CANDIDATE_PERIODS = [4, 5, 6]

_HINDI_RE = re.compile(r"\bhindi\b", re.IGNORECASE)
_GRAMMAR_RE = re.compile(r"\bgrammar\b", re.IGNORECASE)
_EVS_RE = re.compile(r"\b(environmental\s+(studies|science|education)|evs)\b", re.IGNORECASE)
_FIRST_HALF_CORE_RE = re.compile(
    r"\b(english|math|mathematics|general\s+mathematics|science|general\s+science)\b",
    re.IGNORECASE,
)
_PRACTICAL_RE = re.compile(r"\b(practical|lab|laboratory|activity|project)\b", re.IGNORECASE)
_COSCHOLASTIC_RE = re.compile(
    r"\b(work\s+experience|games|sports|literary|cultural|scouts|guides|moral|yoga|remedial|self[\s-]*study|environmental|evs)\b",
    re.IGNORECASE,
)

# Official ASSEB Division-I (2026-27) Classes IX-X Weekly Subject-Period Reference (43 periods, 9:00 AM - 3:25 PM)
ASSEB_2026_27_REFERENCE = {
    "authority": "Assam State School Education Board (ASSEB), Division-I — Academic Calendar 2026–27",
    "working_hours": "9:00 AM – 3:25 PM",
    "prescribed_weekly_periods": 43,
    "unit_test_slots": "Periods 5 & 6 (Weekdays) · Periods 3 & 4 (Saturday)",
    "allocations": [
        {"subject": "First Language (L1 — e.g. Assamese)", "periods": 6, "note": "Includes 2 periods/week for L1 Grammar (e.g. Assamese Grammar)", "status": "Official"},
        {"subject": "Second Language (L2 — English)", "periods": 7, "note": "Includes 3 periods/week for English Grammar & Oral/Spoken English", "status": "Official"},
        {"subject": "General Mathematics", "periods": 6, "note": "Includes 1 practical/activity period weekly (Wednesday)", "status": "Official"},
        {"subject": "General Science (Theory)", "periods": 6, "note": "Regular classroom periods; first-half placement recommended", "status": "Official"},
        {"subject": "Science Practical", "periods": 2, "note": "2 periods weekly (Tuesday & Friday per 2026–27 calendar)", "status": "Official"},
        {"subject": "Social Science", "periods": 6, "note": "Regular classroom periods", "status": "Official"},
        {"subject": "Elective Subject", "periods": 4, "note": "4 periods weekly according to student elective combinations", "status": "Official"},
        {"subject": "Environmental Studies / Project", "periods": 1, "note": "1 period weekly", "status": "Official"},
        {"subject": "Work Experience", "periods": 1, "note": "Co-scholastic activity period", "status": "Official"},
        {"subject": "Games & Sports", "periods": 1, "note": "Co-scholastic activity period", "status": "Official"},
        {"subject": "Literary, Art & Cultural Activities", "periods": 1, "note": "Co-scholastic activity period", "status": "Official"},
        {"subject": "Scouts & Guides", "periods": 1, "note": "1* period weekly (additional period adjustable with Literary/Art/Cultural)", "status": "Official"},
        {"subject": "Moral Education & Yoga", "periods": 1, "note": "Co-scholastic activity period", "status": "Official"},
    ],
}


def is_first_half_priority_subject(subject_name="", subject_type="Core"):
    """ASSEB official recommendation: place English (L2), Mathematics, and Science in the first half
    of the school day (Periods 1-4) as far as practicable."""
    if is_optional_subject(subject_type, subject_name) or is_grammar_subject(subject_name, subject_type):
        return False
    sname = str(subject_name or "")
    if _PRACTICAL_RE.search(sname) or _COSCHOLASTIC_RE.search(sname):
        return False
    return bool(_FIRST_HALF_CORE_RE.search(sname))


def is_practical_or_activity_subject(subject_name="", subject_type="Core"):
    sname = str(subject_name or "")
    return bool(_PRACTICAL_RE.search(sname) or _COSCHOLASTIC_RE.search(sname))


def _day_periods(d):
    return SATURDAY_PERIODS if d == SATURDAY_DAY else PERIODS


def _is_ix_class(name):
    return bool(re.search(r"\b(IX|9)\b", str(name or ""), re.IGNORECASE))


def _is_x_class(name):
    return bool(re.search(r"\b(X|10)\b", str(name or ""), re.IGNORECASE))


def _is_ix_x_class(name):
    return _is_ix_class(name) or _is_x_class(name)


def is_evs_subject(subject_name="", subject_type="Core"):
    """Return True for Environmental Studies / Environmental Science / Project (ASSEB 2026-27: 1 period/week in IX & X).

    EVS is neither a Core subject nor an Optional/Elective subject; it is scheduled as a standalone
    1-period/week class and never mixed into Class IX or Class X simultaneous Optional blocks.
    """
    stype = str(subject_type or "Core").strip().lower()
    if stype in ("evs", "evs / project", "project", "environmental studies"):
        return True
    return bool(_EVS_RE.search(str(subject_name or "")))


def is_grammar_subject(subject_name="", subject_type="Core"):
    """Return True for Language Grammar subjects (English Grammar, Assamese Grammar, Hindi Grammar).

    Grammar subjects are kept strictly separate from Optional/Elective subjects and are never mixed
    into Class IX or Class X simultaneous Optional blocks.
    """
    stype = str(subject_type or "Core").strip().lower()
    if stype == "grammar":
        return True
    return bool(_GRAMMAR_RE.search(str(subject_name or "")))


def is_optional_subject(subject_type="Core", subject_name=""):
    """Return True ONLY for true Optional/Elective subjects (never Core, never Grammar, never EVS)."""
    if is_grammar_subject(subject_name, subject_type) or is_evs_subject(subject_name, subject_type):
        return False
    return str(subject_type or "Core").strip().lower() not in ("core", "grammar", "evs", "evs / project", "project")


def is_p4_plus_subject(subject_name, subject_type="Core"):
    """Return True if a subject must be scheduled from Period 4 onward (never P1-P3)."""
    if (
        is_optional_subject(subject_type, subject_name)
        or is_grammar_subject(subject_name, subject_type)
        or is_evs_subject(subject_name, subject_type)
    ):
        return True
    sname = str(subject_name or "")
    if _HINDI_RE.search(sname):
        return True
    return False


def _allowed_slot(a, d, p):
    # Rule 1: True Optional Subjects ONLY in Period 4, 5, or 6 (never P1, P2, P3, P7, or P8)
    if a.get("is_optional"):
        return p in OPTIONAL_ALLOWED_PERIODS
    # Rule 2: SEBA Grammar (English/Assamese/Hindi Grammar) & Core Hindi from Period 4 onward (never P1-P3)
    if a.get("p4_only") and p < 4:
        return False
    return True


def _pick_simul_period(opt_asgs, busy_set, rng, prev_period=None, forbidden_periods=None):
    """Pick a period strictly from {4, 5, 6} free for all Optional teachers of a class across Mon-Fri."""
    forbidden = set(forbidden_periods or ())
    opt_tids = {a["teacher_id"] for a in opt_asgs}
    valid_p = []
    for p in SIMUL_CANDIDATE_PERIODS:
        if p in forbidden:
            continue
        if all((tid, d, p) not in busy_set for tid in opt_tids for d in range(5)):
            valid_p.append(p)
    if not valid_p:
        fallback = [p for p in SIMUL_CANDIDATE_PERIODS if p not in forbidden]
        return fallback[0] if fallback else 4
    fresh = [p for p in valid_p if p != prev_period]
    if fresh and rng.random() < 0.75:
        return rng.choice(fresh)
    return rng.choice(valid_p)


def _attempt(assigns, fixed_busy, class_teachers, ix_simul_sections, x_simul_sections, rng,
             prev_slots=None, prev_ix_period=None, prev_x_period=None):
    prev_slots = prev_slots or set()
    teacher_busy = set(fixed_busy)
    section_slot = {}            # (section, day, period) -> assignment id or "SIMUL_OPT_BLOCK"
    day_count = {}               # (assignment, day) -> count
    teacher_day = {}             # (teacher_id, day) -> count
    placed_for_asg = {}          # assignment_id -> count placed
    load = {}
    for a in assigns:
        load[a["teacher_id"]] = load.get(a["teacher_id"], 0) + a["periods_per_week"]
    for t, _d, _p in fixed_busy:
        load[t] = load.get(t, 0) + 1

    placed, unplaced = [], 0
    all_simul_sections = ix_simul_sections | x_simul_sections

    # Phase 0A: Class IX Simultaneous Optional Block (Period 4, 5, or 6 ONLY, Mon-Fri = 5 days/wk)
    ix_opt_asgs = [a for a in assigns if a["section_id"] in ix_simul_sections and a["is_optional"]]
    ix_opt_period = None
    if ix_opt_asgs:
        ix_opt_period = _pick_simul_period(ix_opt_asgs, teacher_busy, rng, prev_period=prev_ix_period)
        for d in range(5):
            seen_teachers_today = set()
            for sid in sorted(ix_simul_sections):
                section_slot[(sid, d, ix_opt_period)] = "SIMUL_OPT_BLOCK"
            for a in ix_opt_asgs:
                tid = a["teacher_id"]
                sid = a["section_id"]
                placed.append((sid, d, ix_opt_period, a["id"], tid))
                placed_for_asg[a["id"]] = placed_for_asg.get(a["id"], 0) + 1
                day_count[(a["id"], d)] = day_count.get((a["id"], d), 0) + 1
                if tid not in seen_teachers_today:
                    seen_teachers_today.add(tid)
                    teacher_busy.add((tid, d, ix_opt_period))
                    teacher_day[(tid, d)] = teacher_day.get((tid, d), 0) + 1

    # Phase 0B: Class X Simultaneous Optional Block (Period 4, 5, or 6 ONLY, Mon-Fri = 5 days/wk)
    x_opt_asgs = [a for a in assigns if a["section_id"] in x_simul_sections and a["is_optional"]]
    x_opt_period = None
    if x_opt_asgs:
        x_opt_period = _pick_simul_period(x_opt_asgs, teacher_busy, rng, prev_period=prev_x_period)
        for d in range(5):
            seen_teachers_today = set()
            for sid in sorted(x_simul_sections):
                section_slot[(sid, d, x_opt_period)] = "SIMUL_OPT_BLOCK"
            for a in x_opt_asgs:
                tid = a["teacher_id"]
                sid = a["section_id"]
                placed.append((sid, d, x_opt_period, a["id"], tid))
                placed_for_asg[a["id"]] = placed_for_asg.get(a["id"], 0) + 1
                day_count[(a["id"], d)] = day_count.get((a["id"], d), 0) + 1
                if tid not in seen_teachers_today:
                    seen_teachers_today.add(tid)
                    teacher_busy.add((tid, d, x_opt_period))
                    teacher_day[(tid, d)] = teacher_day.get((tid, d), 0) + 1

    # Phase 1: Assign each section's Class Teacher to Period 1 across the week first
    sec_asgs = {}
    for a in assigns:
        if a["section_id"] in all_simul_sections and a["is_optional"]:
            continue
        sec_asgs.setdefault(a["section_id"], []).append(a)

    ct_sections = {}
    for sid, ct_id in class_teachers.items():
        if ct_id and sid in sec_asgs:
            ct_sections.setdefault(ct_id, []).append(sid)

    for ct_id, sids in ct_sections.items():
        sids_sorted = sorted(sids)
        day_offset = rng.randrange(len(sids_sorted))
        for d in range(DAYS):
            rot = (d + day_offset) % len(sids_sorted)
            rotated = sids_sorted[rot:] + sids_sorted[:rot]
            for sid in rotated:
                if (sid, d, 1) in section_slot or (ct_id, d, 1) in teacher_busy:
                    continue
                ct_asgs = [
                    a for a in sec_asgs.get(sid, [])
                    if a["teacher_id"] == ct_id
                    and placed_for_asg.get(a["id"], 0) < a["periods_per_week"]
                    and _allowed_slot(a, d, 1)
                ]
                if not ct_asgs:
                    continue
                ct_asgs.sort(key=lambda a: -(a["periods_per_week"] - placed_for_asg.get(a["id"], 0)))
                a = ct_asgs[0]
                section_slot[(sid, d, 1)] = a["id"]
                teacher_busy.add((ct_id, d, 1))
                day_count[(a["id"], d)] = day_count.get((a["id"], d), 0) + 1
                teacher_day[(ct_id, d)] = teacher_day.get((ct_id, d), 0) + 1
                placed_for_asg[a["id"]] = placed_for_asg.get(a["id"], 0) + 1
                placed.append((sid, d, 1, a["id"], ct_id))
                break

    # Phase 2: Place all remaining units conflict-free
    # Most constrained first:
    #   0: Optional subjects (P4, P5, P6 only — 16 slots/wk)
    #   1: Core Hindi / Core Grammar (P4-P8 — 26 slots/wk)
    #   2: Regular Core subjects (P1-P8 — 44 slots/wk)
    units = []
    for a in assigns:
        if a["section_id"] in all_simul_sections and a["is_optional"]:
            continue
        rem = a["periods_per_week"] - placed_for_asg.get(a["id"], 0)
        if rem > 0:
            units.extend([a] * rem)
    rng.shuffle(units)
    units.sort(key=lambda a: (
        0 if a["is_optional"] else (1 if a["p4_only"] else 2),
        -load[a["teacher_id"]],
        -a["periods_per_week"],
    ))

    asg_by_id = {a["id"]: a for a in assigns}
    day_order = list(range(DAYS))

    def _slot_subject(sid, d, p):
        aid_val = section_slot.get((sid, d, p))
        if not aid_val or aid_val == "SIMUL_OPT_BLOCK":
            return None
        asg_obj = asg_by_id.get(aid_val)
        return asg_obj["subject_id"] if asg_obj else None

    def _is_consecutive(sid, d, p, sub_id, ignore_slot=None):
        for adj in (p - 1, p + 1):
            if ignore_slot and ignore_slot == (d, adj):
                continue
            if _slot_subject(sid, d, adj) == sub_id:
                return True
        return False

    for a in units:
        limit = -(-a["periods_per_week"] // DAYS)  # ceil
        best = None
        best_fallback = None
        rng.shuffle(day_order)
        for d in day_order:
            count = day_count.get((a["id"], d), 0)
            tday = teacher_day.get((a["teacher_id"], d), 0)
            max_p = _day_periods(d)
            for p in range(1, max_p + 1):
                if not _allowed_slot(a, d, p):
                    continue
                if (a["section_id"], d, p) in section_slot or (a["teacher_id"], d, p) in teacher_busy:
                    continue
                consec = _is_consecutive(a["section_id"], d, p, a["subject_id"])
                cost = count * 12 + tday * 1.5 + p * 0.15 + rng.random() * 4.5
                # ASSEB official recommendation: place English (L2), Mathematics & Science in first half (P1-P4) as far as practicable
                if a.get("first_half_pref"):
                    cost += (-3.2 if p <= 4 else 3.2)
                # Practical / Activity / Co-scholastic preference: later periods + ASSEB calendar day hints (Sci Practical Tue/Fri, Math Activity Wed)
                if a.get("is_prac_or_act"):
                    if p >= 5:
                        cost -= 2.5
                    sname_up = str(a.get("subject_name") or "").upper()
                    if "SCIENCE" in sname_up and "PRACTICAL" in sname_up and d in (1, 4):
                        cost -= 6.0  # Tuesday & Friday
                    elif "MATH" in sname_up and ("PRACTICAL" in sname_up or "ACTIVITY" in sname_up) and d == 2:
                        cost -= 6.0  # Wednesday
                # Best practice: avoid heavy continuous teaching streaks (3+ consecutive periods) for the same teacher
                tid_cur = a["teacher_id"]
                if ((tid_cur, d, p - 1) in teacher_busy and (tid_cur, d, p - 2) in teacher_busy) or (
                    (tid_cur, d, p - 1) in teacher_busy and (tid_cur, d, p + 1) in teacher_busy
                ) or ((tid_cur, d, p + 1) in teacher_busy and (tid_cur, d, p + 2) in teacher_busy):
                    cost += 4.0
                if a.get("is_grammar") and count >= 1:
                    cost += 250  # Grammar rule: spread across separate days (max 1/day per grammar subject)
                if (a["section_id"], d, p, a["id"]) in prev_slots:
                    cost += 6.5
                if count >= limit:
                    cost += 100
                if not consec:
                    if best is None or cost < best[0]:
                        best = (cost, d, p)
                else:
                    if best_fallback is None or cost < best_fallback[0]:
                        best_fallback = (cost, d, p)
        if best is None:
            # Try 1-step swap within the same section (preferring swaps that keep ZERO consecutive same-subject!)
            swapped = False
            free_in_sec = [
                (d, p)
                for d in range(DAYS)
                for p in range(1, _day_periods(d) + 1)
                if (a["section_id"], d, p) not in section_slot
            ]
            for strict_no_consec in (True, False):
                for d1, p1 in free_in_sec:
                    for idx, (esec, d2, p2, eaid, etid) in enumerate(placed):
                        if esec != a["section_id"]:
                            continue
                        if section_slot.get((esec, d2, p2)) == "SIMUL_OPT_BLOCK":
                            continue
                        if p2 == 1 and class_teachers.get(esec) == etid:
                            continue
                        ea = asg_by_id.get(eaid)
                        if not ea or not _allowed_slot(ea, d1, p1) or not _allowed_slot(a, d2, p2):
                            continue
                        if (a["teacher_id"], d2, p2) in teacher_busy:
                            continue
                        if (etid, d1, p1) in teacher_busy:
                            continue
                        if strict_no_consec:
                            if _is_consecutive(esec, d1, p1, ea["subject_id"], ignore_slot=(d2, p2)):
                                continue
                            if _is_consecutive(esec, d2, p2, a["subject_id"], ignore_slot=(d1, p1)):
                                continue
                            # Also check if (d1, p1) and (d2, p2) are adjacent and share subject_id (never for different subjects)
                            if d1 == d2 and abs(p1 - p2) == 1 and ea["subject_id"] == a["subject_id"]:
                                continue
                        teacher_busy.remove((etid, d2, p2))
                        teacher_busy.add((etid, d1, p1))
                        teacher_busy.add((a["teacher_id"], d2, p2))
                        section_slot[(esec, d1, p1)] = eaid
                        section_slot[(esec, d2, p2)] = a["id"]
                        day_count[(eaid, d2)] = max(0, day_count.get((eaid, d2), 1) - 1)
                        day_count[(eaid, d1)] = day_count.get((eaid, d1), 0) + 1
                        day_count[(a["id"], d2)] = day_count.get((a["id"], d2), 0) + 1
                        teacher_day[(etid, d2)] = max(0, teacher_day.get((etid, d2), 1) - 1)
                        teacher_day[(etid, d1)] = teacher_day.get((etid, d1), 0) + 1
                        teacher_day[(a["teacher_id"], d2)] = teacher_day.get((a["teacher_id"], d2), 0) + 1
                        placed[idx] = (esec, d1, p1, eaid, etid)
                        placed.append((a["section_id"], d2, p2, a["id"], a["teacher_id"]))
                        swapped = True
                        break
                    if swapped:
                        break
                if swapped:
                    break
            if swapped:
                continue
            if best_fallback is not None:
                best = best_fallback
            else:
                unplaced += 1
                continue
        _, d, p = best
        section_slot[(a["section_id"], d, p)] = a["id"]
        teacher_busy.add((a["teacher_id"], d, p))
        day_count[(a["id"], d)] = day_count.get((a["id"], d), 0) + 1
        teacher_day[(a["teacher_id"], d)] = teacher_day.get((a["teacher_id"], d), 0) + 1
        placed.append((a["section_id"], d, p, a["id"], a["teacher_id"]))

    # Phase 3: Post-placement Consecutive Same-Subject Elimination Pass
    # Intelligently swap any adjacent same-subject pair (p, p+1) with a non-adjacent slot in the same section
    placed_idx_by_slot = {}
    for idx, (esec, d, p, eaid, etid) in enumerate(placed):
        if section_slot.get((esec, d, p)) != "SIMUL_OPT_BLOCK":
            placed_idx_by_slot[(esec, d, p)] = idx

    for _pass in range(4):
        fixed_any = False
        for esec in sorted(sec_asgs.keys()):
            for d in range(DAYS):
                max_p = _day_periods(d)
                for p in range(1, max_p):
                    s1 = _slot_subject(esec, d, p)
                    s2 = _slot_subject(esec, d, p + 1)
                    if not s1 or s1 != s2:
                        continue
                    # Try swapping slot (d, p+1) (or (d, p) if not Class Teacher P1) with another slot (d2, p2) in esec
                    candidates_to_move = [(d, p + 1)]
                    if not (p == 1 and class_teachers.get(esec) == placed[placed_idx_by_slot[(esec, d, p)]][4]):
                        candidates_to_move.append((d, p))
                    resolved = False
                    for dm, pm in candidates_to_move:
                        idx1 = placed_idx_by_slot.get((esec, dm, pm))
                        if idx1 is None:
                            continue
                        _, _, _, aid1, tid1 = placed[idx1]
                        a1 = asg_by_id.get(aid1)
                        if not a1:
                            continue
                        for d2 in range(DAYS):
                            for p2 in range(1, _day_periods(d2) + 1):
                                if (d2, p2) == (dm, pm):
                                    continue
                                if section_slot.get((esec, d2, p2)) == "SIMUL_OPT_BLOCK":
                                    continue
                                idx2 = placed_idx_by_slot.get((esec, d2, p2))
                                if idx2 is None:
                                    continue
                                _, _, _, aid2, tid2 = placed[idx2]
                                a2 = asg_by_id.get(aid2)
                                if not a2 or a2["subject_id"] == a1["subject_id"]:
                                    continue
                                if p2 == 1 and class_teachers.get(esec) == tid2:
                                    continue
                                if not _allowed_slot(a1, d2, p2) or not _allowed_slot(a2, dm, pm):
                                    continue
                                if tid1 != tid2:
                                    if (tid1, d2, p2) in teacher_busy or (tid2, dm, pm) in teacher_busy:
                                        continue
                                # Check neither new position creates a consecutive same-subject pair
                                if _is_consecutive(esec, d2, p2, a1["subject_id"], ignore_slot=(dm, pm)):
                                    continue
                                if _is_consecutive(esec, dm, pm, a2["subject_id"], ignore_slot=(d2, p2)):
                                    continue
                                # Perform swap
                                if tid1 != tid2:
                                    teacher_busy.remove((tid1, dm, pm))
                                    teacher_busy.remove((tid2, d2, p2))
                                    teacher_busy.add((tid1, d2, p2))
                                    teacher_busy.add((tid2, dm, pm))
                                section_slot[(esec, dm, pm)] = aid2
                                section_slot[(esec, d2, p2)] = aid1
                                placed[idx1] = (esec, d2, p2, aid1, tid1)
                                placed[idx2] = (esec, dm, pm, aid2, tid2)
                                placed_idx_by_slot[(esec, d2, p2)] = idx1
                                placed_idx_by_slot[(esec, dm, pm)] = idx2
                                resolved = True
                                fixed_any = True
                                break
                            if resolved:
                                break
                        if resolved:
                            break
        if not fixed_any:
            break

    # Count any remaining consecutive same-subject pairs
    consec_count = 0
    for esec in sec_asgs.keys():
        for d in range(DAYS):
            for p in range(1, _day_periods(d)):
                s1 = _slot_subject(esec, d, p)
                if s1 and s1 == _slot_subject(esec, d, p + 1):
                    consec_count += 1

    return placed, unplaced, ix_opt_period, x_opt_period, consec_count


def validate_timetable(conn, proposed_rows=None, replace_section_ids=None, check_p4_sections=None):
    """Validate timetable across BOTH Secondary and Higher Secondary sections.

    Checks:
      1. Teacher-Subject Allocation Integrity (no teacher assigned outside their `assignments`).
      2. Zero Teacher Conflicts across all Secondary & HS sections.
      3. Zero Section Overlaps (allowing simultaneous Optional blocks).
      4. Optional Subjects strictly in Period 4, 5, or 6 ONLY.
      5. Core Hindi & Core Grammar strictly from Period 4 onward.
      6. Saturday Half-Day compliance (period <= 4).
    """
    sub_cols = {r[1] for r in conn.execute("PRAGMA table_info(subjects)").fetchall()}
    st_expr = "sub.subject_type" if "subject_type" in sub_cols else "'Core'"
    cls_cols = {r[1] for r in conn.execute("PRAGMA table_info(classes)").fetchall()}
    wing_expr = "c.wing" if "wing" in cls_cols else "'secondary'"

    valid_asg_map = {
        r[0]: (r[1], r[2], r[3])
        for r in conn.execute("SELECT id, teacher_id, section_id, subject_id FROM assignments").fetchall()
    }

    replace_set = {int(s) for s in (replace_section_ids or [])}
    entries = []

    if replace_set:
        marks = ",".join("?" * len(replace_set))
        existing = conn.execute(
            f"""SELECT tt.section_id, tt.day, tt.period, tt.assignment_id, tt.teacher_id,
                       c.id AS class_id, c.name AS class_name,
                       c.name || ' - ' || s.name AS section_label, {wing_expr} AS wing,
                       sub.id AS subject_id, sub.name AS subject, {st_expr} AS subject_type, t.name AS teacher
                FROM timetable tt
                JOIN sections s ON s.id=tt.section_id
                JOIN classes c ON c.id=s.class_id
                JOIN assignments a ON a.id=tt.assignment_id
                JOIN subjects sub ON sub.id=a.subject_id
                JOIN teachers t ON t.id=tt.teacher_id
                WHERE tt.section_id NOT IN ({marks})""",
            list(replace_set),
        ).fetchall()
    else:
        existing = conn.execute(
            f"""SELECT tt.section_id, tt.day, tt.period, tt.assignment_id, tt.teacher_id,
                       c.id AS class_id, c.name AS class_name,
                       c.name || ' - ' || s.name AS section_label, {wing_expr} AS wing,
                       sub.id AS subject_id, sub.name AS subject, {st_expr} AS subject_type, t.name AS teacher
                FROM timetable tt
                JOIN sections s ON s.id=tt.section_id
                JOIN classes c ON c.id=s.class_id
                JOIN assignments a ON a.id=tt.assignment_id
                JOIN subjects sub ON sub.id=a.subject_id
                JOIN teachers t ON t.id=tt.teacher_id"""
        ).fetchall()

    for r in existing:
        entries.append(dict(r))

    if proposed_rows:
        sec_info = {
            r[0]: (r[1], r[2], r[3], r[4])
            for r in conn.execute(
                f"SELECT s.id, c.id, c.name, c.name || ' - ' || s.name, {wing_expr} FROM sections s JOIN classes c ON c.id=s.class_id"
            ).fetchall()
        }
        asg_info = {
            r[0]: (r[1], r[2], r[3], r[4])
            for r in conn.execute(
                f"SELECT a.id, sub.id, sub.name, {st_expr}, t.name FROM assignments a JOIN subjects sub ON sub.id=a.subject_id JOIN teachers t ON t.id=a.teacher_id"
            ).fetchall()
        }
        for sid, d, p, aid, tid in proposed_rows:
            cid, cname, s_lbl, wing = sec_info.get(sid, (0, "", f"Section {sid}", "secondary"))
            sub_id, sub_name, stype, t_name = asg_info.get(aid, (0, "Unknown", "Core", f"Teacher {tid}"))
            entries.append({
                "section_id": sid,
                "class_id": cid,
                "class_name": cname,
                "day": d,
                "period": p,
                "assignment_id": aid,
                "teacher_id": tid,
                "section_label": s_lbl,
                "wing": wing or "secondary",
                "subject_id": sub_id,
                "subject": sub_name,
                "subject_type": stype or "Core",
                "teacher": t_name,
            })

    t_map = {}
    s_map = {}
    teacher_conflicts = []
    section_overlaps = []
    saturday_violations = []
    p4_violations = []
    optional_period_violations = []
    teacher_subject_mismatches = []
    grammar_optional_mix_violations = []
    wing_counts = {"secondary": 0, "hs": 0}
    scope_set = {int(s) for s in check_p4_sections} if check_p4_sections is not None else None

    for e in entries:
        w = e.get("wing") or "secondary"
        wing_counts[w] = wing_counts.get(w, 0) + 1
        d, p = e["day"], e["period"]
        d_name = DAY_NAMES[d] if 0 <= d < len(DAY_NAMES) else f"Day {d}"

        # Verify strict teacher-subject allocation
        expected_asg = valid_asg_map.get(e["assignment_id"])
        if not expected_asg or expected_asg[0] != e["teacher_id"] or expected_asg[1] != e["section_id"]:
            teacher_subject_mismatches.append({
                "section": e["section_label"],
                "day": d_name,
                "period": p,
                "teacher": e["teacher"],
                "subject": e["subject"],
                "message": f"Teacher-subject mismatch: {e['teacher']} is not assigned to {e['subject']} in {e['section_label']}.",
            })

        tk = (e["teacher_id"], d, p)
        t_map.setdefault(tk, []).append(e)

        sk = (e["section_id"], d, p)
        s_map.setdefault(sk, []).append(e)

        if d == SATURDAY_DAY and p > SATURDAY_PERIODS:
            saturday_violations.append({
                "section": e["section_label"],
                "wing": w,
                "day": d_name,
                "period": p,
                "subject": e["subject"],
                "teacher": e["teacher"],
            })

        in_scope = (scope_set is None or e["section_id"] in scope_set)
        if in_scope:
            if is_optional_subject(e["subject_type"], e["subject"]) and p not in OPTIONAL_ALLOWED_PERIODS:
                optional_period_violations.append({
                    "section": e["section_label"],
                    "wing": w,
                    "day": d_name,
                    "period": p,
                    "subject": e["subject"],
                    "teacher": e["teacher"],
                    "message": f"{e['section_label']} ({d_name}, Period {p}): Optional subject {e['subject']} must be in Period 4, 5, or 6 only.",
                })
            if p < 4 and is_p4_plus_subject(e["subject"], e["subject_type"]):
                p4_violations.append({
                    "section": e["section_label"],
                    "wing": w,
                    "day": d_name,
                    "period": p,
                    "subject": e["subject"],
                    "subject_type": e["subject_type"],
                    "teacher": e["teacher"],
                    "message": f"{e['section_label']} ({d_name}, Period {p}): {e['subject']} ({e['subject_type']}) must be scheduled from Period 4 onward.",
                })

    for (_tid, d, p), group in t_map.items():
        if len(group) > 1:
            all_same_class_opt = (
                all(is_optional_subject(g.get("subject_type"), g.get("subject")) for g in group)
                and len({g["class_id"] for g in group}) == 1
                and len({g["subject_id"] for g in group}) == 1
            )
            if all_same_class_opt:
                continue
            d_name = DAY_NAMES[d] if 0 <= d < len(DAY_NAMES) else f"Day {d}"
            classes = [f"{g['section_label']} ({g['subject']})" for g in group]
            teacher_conflicts.append({
                "teacher": group[0]["teacher"],
                "day": d_name,
                "period": p,
                "sections": [g["section_label"] for g in group],
                "wings": sorted({g.get("wing") or "secondary" for g in group}),
                "message": f"Teacher conflict: {group[0]['teacher']} is assigned to {', '.join(classes)} on {d_name}, Period {p}.",
            })

    for (_sid, d, p), group in s_map.items():
        if len(group) > 1:
            if all(is_optional_subject(g.get("subject_type"), g.get("subject")) for g in group):
                continue
            d_name = DAY_NAMES[d] if 0 <= d < len(DAY_NAMES) else f"Day {d}"
            if any(is_grammar_subject(g.get("subject"), g.get("subject_type")) for g in group):
                grammar_optional_mix_violations.append({
                    "section": group[0]["section_label"],
                    "day": d_name,
                    "period": p,
                    "subjects": [g["subject"] for g in group],
                    "message": f"Grammar mixed with another subject in {group[0]['section_label']} ({d_name}, Period {p}): {', '.join(g['subject'] for g in group)}.",
                })
            section_overlaps.append({
                "section": group[0]["section_label"],
                "day": d_name,
                "period": p,
                "subjects": [g["subject"] for g in group],
            })

    consecutive_same_subject = []
    # Check consecutive periods (p, p+1) within the same section & day for identical subject
    sec_day_slots = {}
    for e in entries:
        sec_day_slots.setdefault((e["section_id"], e["day"]), {}).setdefault(e["period"], []).append(e)
    for (sid, d), pmap in sec_day_slots.items():
        if scope_set is not None and sid not in scope_set:
            continue
        d_name = DAY_NAMES[d] if 0 <= d < len(DAY_NAMES) else f"Day {d}"
        for p in sorted(pmap.keys()):
            if (p + 1) not in pmap:
                continue
            g1, g2 = pmap[p], pmap[p + 1]
            # Compare subjects in adjacent periods
            subs1 = {x["subject_id"]: x for x in g1}
            for x2 in g2:
                if x2["subject_id"] in subs1:
                    consecutive_same_subject.append({
                        "section": x2["section_label"],
                        "day": d_name,
                        "periods": [p, p + 1],
                        "subject": x2["subject"],
                        "message": f"Consecutive same subject in {x2['section_label']} ({d_name}, Periods {p} & {p + 1}): {x2['subject']}.",
                    })

    # Check missing/excess periods per assignment, first-half English/Math/Science stats, and Class-wise <-> Teacher-wise cross-check
    asg_counts = {}
    first_half_hits = 0
    first_half_tot = 0
    for e in entries:
        asg_counts[e["assignment_id"]] = asg_counts.get(e["assignment_id"], 0) + 1
        if is_first_half_priority_subject(e["subject"], e["subject_type"]):
            first_half_tot += 1
            if e["period"] <= 4:
                first_half_hits += 1

    missing_periods = []
    excess_periods = []
    all_asgs_rows = conn.execute(
        f"""SELECT a.id, a.section_id, a.periods_per_week, c.name || ' - ' || s.name AS section_label,
                   sub.name AS subject, t.name AS teacher
            FROM assignments a
            JOIN sections s ON s.id=a.section_id
            JOIN classes c ON c.id=s.class_id
            JOIN subjects sub ON sub.id=a.subject_id
            JOIN teachers t ON t.id=a.teacher_id"""
    ).fetchall()
    for ar in all_asgs_rows:
        if scope_set is not None and ar["section_id"] not in scope_set:
            continue
        sch = asg_counts.get(ar["id"], 0)
        req_ppw = ar["periods_per_week"]
        if sch < req_ppw:
            missing_periods.append({
                "section": ar["section_label"],
                "subject": ar["subject"],
                "teacher": ar["teacher"],
                "scheduled": sch,
                "required": req_ppw,
                "missing": req_ppw - sch,
            })
        elif sch > req_ppw:
            excess_periods.append({
                "section": ar["section_label"],
                "subject": ar["subject"],
                "teacher": ar["teacher"],
                "scheduled": sch,
                "required": req_ppw,
                "excess": sch - req_ppw,
            })

    # Class-wise <-> Teacher-wise 1-to-1 Cross-Check
    class_view_set = {(e["section_id"], e["day"], e["period"], e["assignment_id"], e["teacher_id"]) for e in entries}
    teacher_view_set = {(e["teacher_id"], e["day"], e["period"], e["section_id"], e["assignment_id"]) for e in entries}
    crosscheck_ok = (len(class_view_set) == len(teacher_view_set) == len(entries))

    valid = (
        len(teacher_conflicts) == 0
        and len(section_overlaps) == 0
        and len(saturday_violations) == 0
        and len(p4_violations) == 0
        and len(optional_period_violations) == 0
        and len(teacher_subject_mismatches) == 0
        and len(grammar_optional_mix_violations) == 0
        and len(consecutive_same_subject) == 0
        and crosscheck_ok
    )
    return {
        "valid": valid,
        "total_entries": len(entries),
        "wing_counts": wing_counts,
        "teacher_conflicts": teacher_conflicts,
        "section_overlaps": section_overlaps,
        "saturday_violations": saturday_violations,
        "p4_violations": p4_violations,
        "optional_period_violations": optional_period_violations,
        "teacher_subject_mismatches": teacher_subject_mismatches,
        "grammar_optional_mix_violations": grammar_optional_mix_violations,
        "consecutive_same_subject": consecutive_same_subject,
        "missing_periods": missing_periods,
        "excess_periods": excess_periods,
        "first_half_stats": {
            "first_half_count": first_half_hits,
            "total_count": first_half_tot,
            "percentage": round(100.0 * first_half_hits / first_half_tot, 1) if first_half_tot else 100.0,
        },
        "class_teacher_crosscheck": {
            "consistent": crosscheck_ok,
            "class_view_entries": len(class_view_set),
            "teacher_view_entries": len(teacher_view_set),
            "distinct_sections": len({e["section_id"] for e in entries}),
            "distinct_teachers": len({e["teacher_id"] for e in entries}),
        },
        "asseb_reference": ASSEB_2026_27_REFERENCE,
    }


def _prev_simul_period(conn, sids):
    if not sids:
        return None
    marks = ",".join("?" * len(sids))
    row_p = conn.execute(
        f"""SELECT tt.period FROM timetable tt
            JOIN assignments a ON a.id=tt.assignment_id
            JOIN subjects sub ON sub.id=a.subject_id
            WHERE tt.section_id IN ({marks})
              AND COALESCE(NULLIF(sub.subject_type,''),'Core') NOT IN ('Core', 'Grammar', 'EVS', 'EVS / Project', 'Project')
              AND UPPER(sub.name) NOT LIKE '%GRAMMAR%'
              AND UPPER(sub.name) NOT LIKE '%ENVIRONMENTAL%'
            GROUP BY tt.period ORDER BY COUNT(*) DESC LIMIT 1""",
        list(sids),
    ).fetchone()
    return row_p[0] if row_p else None


def generate(conn, section_ids, seed=None, attempts=120):
    """Regenerate timetables for the given sections, keeping all other sections (both wings) fixed."""
    section_ids = [int(s) for s in section_ids]
    if not section_ids:
        return {"placed": 0, "unplaced": 0, "consecutive_violations": 0, "validation": validate_timetable(conn)}
    marks = ",".join("?" * len(section_ids))
    fixed = conn.execute(
        f"SELECT teacher_id, day, period FROM timetable WHERE section_id NOT IN ({marks})", section_ids).fetchall()
    fixed_busy = {(r[0], r[1], r[2]) for r in fixed}
    sub_cols = {r[1] for r in conn.execute("PRAGMA table_info(subjects)").fetchall()}
    st_expr = "sub.subject_type" if "subject_type" in sub_cols else "'Core'"
    assigns = [dict(r) for r in conn.execute(
        f"""SELECT a.id, a.teacher_id, a.section_id, a.subject_id, a.periods_per_week,
                   sub.name AS subject_name, {st_expr} AS subject_type
            FROM assignments a JOIN subjects sub ON sub.id=a.subject_id
            WHERE a.section_id IN ({marks})""",
        section_ids)]
    for a in assigns:
        a["is_evs"] = is_evs_subject(a.get("subject_name"), a.get("subject_type"))
        a["is_grammar"] = is_grammar_subject(a.get("subject_name"), a.get("subject_type"))
        a["is_optional"] = is_optional_subject(a.get("subject_type"), a.get("subject_name"))
        a["p4_only"] = is_p4_plus_subject(a.get("subject_name"), a.get("subject_type"))
        a["first_half_pref"] = is_first_half_priority_subject(a.get("subject_name"), a.get("subject_type"))
        a["is_prac_or_act"] = is_practical_or_activity_subject(a.get("subject_name"), a.get("subject_type"))

    sec_cols = {r[1] for r in conn.execute("PRAGMA table_info(sections)").fetchall()}
    ct_expr = "s.class_teacher_id" if "class_teacher_id" in sec_cols else "NULL"
    sec_rows = conn.execute(
        f"SELECT s.id, {ct_expr} AS class_teacher_id, c.name AS class_name "
        f"FROM sections s JOIN classes c ON c.id=s.class_id WHERE s.id IN ({marks})",
        section_ids,
    ).fetchall()
    class_teachers = {r[0]: r[1] for r in sec_rows}

    # Both Class IX AND Class X sections with Optional subjects -> Simultaneous Optional Block (Period 4, 5, or 6 ONLY, Mon-Fri)
    # And for Class IX & X, any assigned Environmental Studies / Science subject is strictly 1 period/week (neither Core nor Optional)
    ix_simul_sections = set()
    x_simul_sections = set()
    for r in sec_rows:
        sid, _ct, cname = r[0], r[1], r[2]
        if _is_ix_x_class(cname):
            for ea in (a for a in assigns if a["section_id"] == sid and a["is_evs"]):
                ea["periods_per_week"] = 1
                conn.execute("UPDATE assignments SET periods_per_week=1 WHERE id=?", (ea["id"],))
        opt_asgs = [a for a in assigns if a["section_id"] == sid and a["is_optional"]]
        if _is_ix_class(cname) and opt_asgs:
            ix_simul_sections.add(sid)
            for oa in opt_asgs:
                oa["periods_per_week"] = 5
        elif _is_x_class(cname) and opt_asgs:
            x_simul_sections.add(sid)
            for oa in opt_asgs:
                oa["periods_per_week"] = 5

    # Check P4-P6 capacity for Optional subjects (16 slots/wk) & P4-P8 capacity for P4+ subjects (26 slots/wk)
    max_opt_slots = 5 * len(OPTIONAL_ALLOWED_PERIODS) + (1 if 4 in OPTIONAL_ALLOWED_PERIODS and SATURDAY_PERIODS >= 4 else 0)
    max_p4_slots = 5 * (PERIODS - 3) + max(0, SATURDAY_PERIODS - 3)
    opt_load_by_t = {}
    p4_load_by_t = {}
    ix_opt_tids = set()
    x_opt_tids = set()
    for a in assigns:
        if a["section_id"] in ix_simul_sections and a["is_optional"]:
            if a["teacher_id"] not in ix_opt_tids:
                ix_opt_tids.add(a["teacher_id"])
                opt_load_by_t[a["teacher_id"]] = opt_load_by_t.get(a["teacher_id"], 0) + 5
                p4_load_by_t[a["teacher_id"]] = p4_load_by_t.get(a["teacher_id"], 0) + 5
        elif a["section_id"] in x_simul_sections and a["is_optional"]:
            if a["teacher_id"] not in x_opt_tids:
                x_opt_tids.add(a["teacher_id"])
                opt_load_by_t[a["teacher_id"]] = opt_load_by_t.get(a["teacher_id"], 0) + 5
                p4_load_by_t[a["teacher_id"]] = p4_load_by_t.get(a["teacher_id"], 0) + 5
        elif a["is_optional"]:
            opt_load_by_t[a["teacher_id"]] = opt_load_by_t.get(a["teacher_id"], 0) + a["periods_per_week"]
            p4_load_by_t[a["teacher_id"]] = p4_load_by_t.get(a["teacher_id"], 0) + a["periods_per_week"]
        elif a["p4_only"]:
            p4_load_by_t[a["teacher_id"]] = p4_load_by_t.get(a["teacher_id"], 0) + a["periods_per_week"]
    for t_id, d, p in fixed_busy:
        if t_id in opt_load_by_t and p in OPTIONAL_ALLOWED_PERIODS:
            opt_load_by_t[t_id] += 1
        if t_id in p4_load_by_t and p >= 4:
            p4_load_by_t[t_id] += 1
    capacity_warnings = []
    if opt_load_by_t or p4_load_by_t:
        t_names = {r[0]: r[1] for r in conn.execute("SELECT id, name FROM teachers").fetchall()}
        for tid, tot in opt_load_by_t.items():
            if tot > max_opt_slots:
                capacity_warnings.append(
                    f"{t_names.get(tid, f'Teacher #{tid}')} has {tot} Optional subject periods required, "
                    f"exceeding the {max_opt_slots} available Period 4–6 slots/week."
                )
        for tid, tot in p4_load_by_t.items():
            if tot > max_p4_slots:
                capacity_warnings.append(
                    f"{t_names.get(tid, f'Teacher #{tid}')} has {tot} weekly Period 4+ slots required, "
                    f"exceeding the {max_p4_slots} available Period 4–8 slots/week."
                )

    prev_slots = {
        (r[0], r[1], r[2], r[3])
        for r in conn.execute(
            f"SELECT section_id, day, period, assignment_id FROM timetable WHERE section_id IN ({marks})",
            section_ids,
        ).fetchall()
    }
    prev_ix_period = _prev_simul_period(conn, ix_simul_sections)
    prev_x_period = _prev_simul_period(conn, x_simul_sections)

    if seed is None:
        seed = secrets.randbits(64)
    rng = random.Random(seed)
    best = None            # (placed, unplaced, consec_cnt, diff_count, ix_opt_period, x_opt_period)
    perfect_found = 0
    for _ in range(attempts):
        placed, unplaced, ix_p, x_p, consec_cnt = _attempt(
            assigns, fixed_busy, class_teachers, ix_simul_sections, x_simul_sections,
            rng, prev_slots=prev_slots, prev_ix_period=prev_ix_period, prev_x_period=prev_x_period,
        )
        diff_count = sum(1 for (sid, d, p, aid, _tid) in placed if (sid, d, p, aid) not in prev_slots)
        cand_key = (unplaced, consec_cnt, -diff_count)
        if best is None or cand_key < (best[1], best[2], -best[3]):
            best = (placed, unplaced, consec_cnt, diff_count, ix_p, x_p)
        if unplaced == 0 and consec_cnt == 0:
            perfect_found += 1
            if not prev_slots or perfect_found >= 6:
                break

    # Pre-save validation across BOTH Secondary & Higher Secondary before writing to DB
    validation = validate_timetable(
        conn,
        proposed_rows=best[0],
        replace_section_ids=section_ids,
        check_p4_sections=section_ids,
    )
    validation["capacity_warnings"] = capacity_warnings
    if (
        validation["teacher_conflicts"]
        or validation["section_overlaps"]
        or validation["teacher_subject_mismatches"]
        or validation["optional_period_violations"]
    ):
        errs = (
            [c["message"] for c in validation["teacher_conflicts"]]
            + [m["message"] for m in validation["teacher_subject_mismatches"]]
            + [v["message"] for v in validation["optional_period_violations"]]
        )
        raise RuntimeError("Pre-save timetable validation failed: " + "; ".join(errs))

    conn.execute(f"DELETE FROM timetable WHERE section_id IN ({marks})", section_ids)
    conn.executemany(
        "INSERT INTO timetable (section_id, day, period, assignment_id, teacher_id) VALUES (?,?,?,?,?)", best[0])
    total_placed = len(best[0])
    changed_slots = best[3] if prev_slots else total_placed
    variation_pct = round(100.0 * changed_slots / total_placed, 1) if total_placed else 0.0
    return {
        "placed": total_placed,
        "unplaced": best[1],
        "consecutive_violations": best[2],
        "changed_slots": changed_slots,
        "variation_pct": variation_pct,
        "ix_optional_period": best[4],
        "x_optional_period": best[5],
        "seed": str(seed),
        "validation": validation,
    }
