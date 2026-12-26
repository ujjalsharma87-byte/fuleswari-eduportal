"""Examination Management v2 (Stage 3): Marks Submission Workflow, Grace, Result Processing, Analytics & Report Cards."""

import datetime
import json
import sqlite3
import statistics

from . import academics as acad
from . import exam_mgmt_core as core
from . import foundation as ef


def transition_subject_marks_v2(conn: sqlite3.Connection, es_id: int, action: str, remarks: str, user: dict, *, ip: str = "") -> dict:
    core.ensure_exam_mgmt_v2_schema(conn)
    eid = int(es_id)
    row = conn.execute("SELECT * FROM erp_exam_subjects WHERE id=?", (eid,)).fetchone()
    if not row:
        raise LookupError("Exam subject paper not found.")
    act = str(action or "").strip().upper()
    role = user.get("role", "")
    uname = user.get("username", "")
    ts = core._now_ts()

    if act == "SUBMIT":
        acad._check_teacher_subject_scope(conn, user, row["section_id"], row["subject_id"])
        mcnt = conn.execute("SELECT COUNT(*) FROM erp_exam_marks WHERE exam_subject_id=?", (eid,)).fetchone()[0]
        if mcnt == 0:
            raise ValueError("Cannot submit: no marks entered yet for this paper.")
        conn.execute(
            "UPDATE erp_exam_subjects SET submission_status='SUBMITTED', submitted_by=?, submitted_at=? WHERE id=?",
            (uname, ts, eid),
        )
    elif act == "VERIFY":
        if role not in ("super_admin", "principal", "academic", "office"):
            raise PermissionError("Only Academic Coordinator, Office, or Principal can verify marks.")
        mcnt = conn.execute("SELECT COUNT(*) FROM erp_exam_marks WHERE exam_subject_id=?", (eid,)).fetchone()[0]
        if mcnt == 0:
            raise ValueError("Cannot verify: no marks entered yet.")
        conn.execute(
            "UPDATE erp_exam_subjects SET submission_status='VERIFIED', verified_by=?, verified_at=? WHERE id=?",
            (uname, ts, eid),
        )
    elif act in ("APPROVE", "LOCK"):
        if role not in ("super_admin", "principal"):
            raise PermissionError("Only Principal or Super Administrator can approve and lock subject marks.")
        st = "LOCKED" if act == "LOCK" else "APPROVED"
        conn.execute(
            "UPDATE erp_exam_subjects SET submission_status=?, approved_by=?, approved_at=? WHERE id=?",
            (st, uname, ts, eid),
        )
        conn.execute("UPDATE erp_exam_marks SET approval_status='APPROVED' WHERE exam_subject_id=?", (eid,))
    elif act in ("RETURN", "UNLOCK"):
        if role not in ("super_admin", "principal", "academic"):
            raise PermissionError("Insufficient permissions to return or unlock subject marks.")
        if not str(remarks or "").strip():
            raise ValueError("Remarks are mandatory when returning or unlocking marks.")
        conn.execute("UPDATE erp_exam_subjects SET submission_status='DRAFT' WHERE id=?", (eid,))
    else:
        raise ValueError("Action must be SUBMIT, VERIFY, APPROVE, LOCK, RETURN, or UNLOCK.")

    ef.log_audit(conn, user=user, module_code="exams", action=f"MARKS_{act}", entity_type="erp_exam_subjects", entity_id=str(eid), summary=f"Marks workflow {row['submission_status']} -> {act}", reason=str(remarks or ""), ip=ip)
    conn.commit()
    return dict(conn.execute("SELECT * FROM erp_exam_subjects WHERE id=?", (eid,)).fetchone())


def apply_grace_marks(conn: sqlite3.Connection, mark_id: int, grace: float, reason: str, user: dict, *, ip: str = "") -> dict:
    core.ensure_exam_mgmt_v2_schema(conn)
    if user.get("role") not in ("super_admin", "principal"):
        raise PermissionError("Only Principal or Super Administrator can grant authorized grace marks.")
    m = conn.execute("SELECT * FROM erp_exam_marks WHERE id=?", (int(mark_id),)).fetchone()
    if not m:
        raise LookupError("Marks entry not found.")
    es = conn.execute("SELECT * FROM erp_exam_subjects WHERE id=?", (m["exam_subject_id"],)).fetchone()
    rules = core.get_exam_rules(conn, exam_id=m["exam_id"])
    g = round(float(grace or 0), 2)
    if g < 0 or g > float(rules.get("grace_max_marks") or 5.0):
        raise ValueError(f"Grace marks must be between 0 and configured max ({rules.get('grace_max_marks', 5)}).")
    if len(str(reason or "").strip()) < 3:
        raise ValueError("Reason is mandatory when awarding grace marks.")

    base_tot = float(m["theory_marks"] or 0) + float(m["practical_marks"] or 0) + float(m["internal_marks"] or 0)
    new_tot = min(float(es["max_total"]), round(base_tot + g, 2))
    pct = (100.0 * new_tot / float(es["max_total"])) if es["max_total"] > 0 else 0.0
    grade = acad._compute_grade(pct, rules.get("grading_scale"))
    passed = 1 if new_tot >= float(es["pass_marks"]) else 0

    conn.execute(
        """INSERT INTO erp_marks_audit_history
           (mark_id, exam_id, exam_subject_id, enrolment_id,
            old_theory, old_practical, old_internal, old_total, old_status,
            new_theory, new_practical, new_internal, new_total, new_status, reason, edited_by)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            m["id"], m["exam_id"], m["exam_subject_id"], m["enrolment_id"],
            m["theory_marks"], m["practical_marks"], m["internal_marks"], m["total_marks"], m["status"],
            m["theory_marks"], m["practical_marks"], m["internal_marks"], new_tot, m["status"],
            f"Grace +{g}: {reason}", user.get("username", ""),
        ),
    )
    conn.execute(
        "UPDATE erp_exam_marks SET grace_marks=?, total_marks=?, grade=?, passed=?, updated_by=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
        (g, new_tot, grade, passed, user.get("username", ""), int(mark_id)),
    )
    conn.commit()
    return dict(conn.execute("SELECT * FROM erp_exam_marks WHERE id=?", (int(mark_id),)).fetchone())


# ---------------------------------------------------------------------------
# Tabulation, Validation Gate & Result Processing
# ---------------------------------------------------------------------------

def validate_exam_results(conn: sqlite3.Connection, exam_id: int, *, section_id: int | None = None) -> dict:
    core.ensure_exam_mgmt_v2_schema(conn)
    eid = int(exam_id)
    ex = conn.execute("SELECT * FROM erp_exams WHERE id=?", (eid,)).fetchone()
    if not ex:
        raise LookupError("Examination not found.")

    sql = """
        SELECT es.id, es.section_id, es.subject_id, es.max_total, es.pass_marks,
               COALESCE(es.submission_status,'DRAFT') AS submission_status,
               c.name || ' - ' || s.name AS section_label, sub.name AS subject_name
        FROM erp_exam_subjects es
        JOIN sections s ON s.id=es.section_id JOIN classes c ON c.id=s.class_id JOIN subjects sub ON sub.id=es.subject_id
        WHERE es.exam_id=?
    """
    params: list = [eid]
    if section_id:
        sql += " AND es.section_id=?"
        params.append(int(section_id))
    papers = [dict(r) for r in conn.execute(sql, params).fetchall()]

    errors: list[dict] = []
    warnings: list[dict] = []
    if not papers:
        errors.append({"code": "NO_PAPERS", "message": "No exam subject papers configured for this examination."})

    for p in papers:
        expected = conn.execute(
            "SELECT COUNT(*) FROM erp_student_enrolments WHERE session_id=? AND section_id=? AND enrolment_status='ACTIVE'",
            (ex["session_id"], p["section_id"]),
        ).fetchone()[0]
        entered = conn.execute("SELECT COUNT(*) FROM erp_exam_marks WHERE exam_subject_id=?", (p["id"],)).fetchone()[0]
        if expected > 0 and entered < expected:
            errors.append({"code": "INCOMPLETE_MARKS", "message": f"{p['section_label']} — {p['subject_name']}: {entered}/{expected} students have marks."})
        if (p["submission_status"] or "DRAFT") == "DRAFT":
            warnings.append({"code": "UNSUBMITTED_PAPER", "message": f"{p['section_label']} — {p['subject_name']} is still in DRAFT."})

        bad_vals = conn.execute(
            "SELECT COUNT(*) FROM erp_exam_marks WHERE exam_subject_id=? AND status='PRESENT' AND (total_marks < 0 OR total_marks > ?)",
            (p["id"], p["max_total"]),
        ).fetchone()[0]
        if bad_vals > 0:
            errors.append({"code": "INVALID_MARKS_RANGE", "message": f"{p['subject_name']} has {bad_vals} out-of-range marks."})

    return {
        "exam_id": eid,
        "ready": len(errors) == 0,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
        "papers_checked": len(papers),
    }


def compute_tabulation_v2(
    conn: sqlite3.Connection,
    exam_id: int,
    *,
    section_id: int | None = None,
    subject_id: int | None = None,
    stream_filter: str = "",
) -> dict:
    core.ensure_exam_mgmt_v2_schema(conn)
    eid = int(exam_id)
    ex = conn.execute("SELECT ex.*, acs.session_name FROM erp_exams ex JOIN academic_sessions acs ON acs.id=ex.session_id WHERE ex.id=?", (eid,)).fetchone()
    if not ex:
        raise LookupError("Examination not found.")
    rules = core.get_exam_rules(conn, exam_id=eid)
    scale = rules.get("grading_scale") or acad.DEFAULT_GRADING_SCALE

    es_sql = """
        SELECT es.*, c.id AS class_id, c.name AS class_name, c.name || ' - ' || s.name AS section_label,
               sub.name AS subject_name, sub.code AS subject_code
        FROM erp_exam_subjects es
        JOIN sections s ON s.id=es.section_id JOIN classes c ON c.id=s.class_id JOIN subjects sub ON sub.id=es.subject_id
        WHERE es.exam_id=?
    """
    es_params: list = [eid]
    if section_id:
        es_sql += " AND es.section_id=?"
        es_params.append(int(section_id))
    if subject_id:
        es_sql += " AND es.subject_id=?"
        es_params.append(int(subject_id))
    es_sql += " ORDER BY c.id, s.name, sub.name"
    papers = [dict(r) for r in conn.execute(es_sql, es_params).fetchall()]

    target_secs = sorted({p["section_id"] for p in papers})
    students: list[dict] = []
    if target_secs:
        q_s = ",".join("?" for _ in target_secs)
        students = [
            dict(r)
            for r in conn.execute(
                f"""SELECT e.id AS enrolment_id, e.student_id, e.section_id, e.roll_no,
                           p.student_uid, p.full_name, p.gender, c.name || ' - ' || s.name AS section_label, c.name AS class_name
                    FROM erp_student_enrolments e
                    JOIN erp_student_profiles p ON p.id=e.student_id
                    JOIN sections s ON s.id=e.section_id
                    JOIN classes c ON c.id=s.class_id
                    WHERE e.session_id=? AND e.section_id IN ({q_s}) AND e.enrolment_status='ACTIVE'
                    ORDER BY s.id, CAST(e.roll_no AS INTEGER), e.roll_no, p.full_name""",
                [ex["session_id"], *target_secs],
            ).fetchall()
        ]

    marks_rows = conn.execute("SELECT * FROM erp_exam_marks WHERE exam_id=?", (eid,)).fetchall()
    marks_by_key = {(m["exam_subject_id"], m["enrolment_id"]): dict(m) for m in marks_rows}

    pass_pct_rule = float(rules.get("pass_pct") or 30.0)
    sep_tp = int(rules.get("separate_theory_practical") or 0) == 1
    rank_on = int(rules.get("rank_enabled") or 1) == 1

    tabulation = []
    for stu in students:
        sec_papers = [p for p in papers if p["section_id"] == stu["section_id"]]
        if not sec_papers:
            continue
        sub_cells = []
        g_tot = 0.0
        g_max = 0.0
        failed_subs = []
        absent_subs = []
        missing_cnt = 0

        for p in sec_papers:
            m = marks_by_key.get((p["id"], stu["enrolment_id"]))
            if not m:
                missing_cnt += 1
                g_max += float(p["max_total"])
                sub_cells.append({"subject_name": p["subject_name"], "status": "PENDING", "total_marks": 0.0, "max_total": p["max_total"], "grade": "-", "passed": False})
                continue

            mst = m["status"]
            if mst == "EXEMPTED":
                sub_cells.append({"subject_name": p["subject_name"], "status": "EXEMPTED", "total_marks": 0.0, "max_total": 0.0, "grade": "EX", "passed": True})
                continue
            if mst == "ABSENT":
                g_max += float(p["max_total"])
                absent_subs.append(p["subject_name"])
                sub_cells.append({"subject_name": p["subject_name"], "status": "ABSENT", "total_marks": 0.0, "max_total": p["max_total"], "grade": "AB", "passed": False})
                continue

            tot = float(m["total_marks"] or 0)
            g_tot += tot
            g_max += float(p["max_total"])
            passed = bool(m["passed"])
            if sep_tp and float(p["max_practical"] or 0) > 0:
                if float(m["practical_marks"] or 0) < (float(p["max_practical"]) * 0.3) or float(m["theory_marks"] or 0) < (float(p["max_theory"]) * 0.3):
                    passed = False
            if not passed:
                failed_subs.append(p["subject_name"])
            sub_cells.append({
                "subject_name": p["subject_name"], "theory_marks": float(m["theory_marks"] or 0),
                "practical_marks": float(m["practical_marks"] or 0), "internal_marks": float(m["internal_marks"] or 0),
                "grace_marks": float(m.get("grace_marks") or 0), "total_marks": tot,
                "max_total": float(p["max_total"]), "status": mst, "grade": m["grade"], "passed": passed,
            })

        pct = round((100.0 * g_tot / g_max), 2) if g_max > 0 else 0.0
        if missing_cnt > 0 and len(sec_papers) == missing_cnt:
            overall_res = "PENDING"
        elif absent_subs and not failed_subs and g_tot == 0:
            overall_res = "ABSENT"
        elif failed_subs or absent_subs or pct < pass_pct_rule:
            overall_res = "FAIL"
        else:
            overall_res = "PASS"

        grade = "E" if overall_res == "FAIL" else ("AB" if overall_res == "ABSENT" else acad._compute_grade(pct, scale))
        division = ("1st Div" if pct >= 60 else ("2nd Div" if pct >= 45 else "3rd Div")) if overall_res == "PASS" else "-"
        tabulation.append({
            **stu,
            "subjects": sub_cells,
            "subjects_count": len(sec_papers),
            "grand_total": round(g_tot, 2),
            "grand_max": round(g_max, 2),
            "percentage": pct,
            "overall_grade": grade,
            "division": division,
            "overall_result": overall_res,
            "failed_subjects": failed_subs,
            "absent_subjects": absent_subs,
            "missing_subjects_count": missing_cnt,
            "rank": None,
        })

    if rank_on:
        passed_rows = sorted([r for r in tabulation if r["overall_result"] == "PASS"], key=lambda x: (-x["percentage"], -x["grand_total"]))
        last_pct = None
        last_rank = 0
        for idx, r in enumerate(passed_rows, start=1):
            if r["percentage"] != last_pct:
                last_rank = idx
                last_pct = r["percentage"]
            r["rank"] = last_rank

    return {
        "exam": dict(ex),
        "rules": rules,
        "papers": papers,
        "tabulation": tabulation,
        "validation": validate_exam_results(conn, eid, section_id=section_id),
    }


def transition_exam_result_status(conn: sqlite3.Connection, exam_id: int, action: str, remarks: str, user: dict, *, ip: str = "") -> dict:
    core.ensure_exam_mgmt_v2_schema(conn)
    eid = int(exam_id)
    ex = conn.execute("SELECT * FROM erp_exams WHERE id=?", (eid,)).fetchone()
    if not ex:
        raise LookupError("Examination not found.")
    act = str(action or "").strip().upper()
    role = user.get("role", "")
    uname = user.get("username", "")

    if act == "VALIDATE":
        val = validate_exam_results(conn, eid)
        if not val["ready"]:
            raise ValueError(f"Result validation failed: {val['errors'][0]['message']}")
        conn.execute("UPDATE erp_exams SET result_status='VALIDATED' WHERE id=?", (eid,))
    elif act == "APPROVE":
        if role not in ("super_admin", "principal"):
            raise PermissionError("Only Principal or Super Administrator can approve examination results.")
        val = validate_exam_results(conn, eid)
        if not val["ready"]:
            raise ValueError(f"Cannot approve incomplete/invalid results: {val['errors'][0]['message']}")
        conn.execute("UPDATE erp_exams SET result_status='APPROVED', status='LOCKED', approved_by=?, approved_at=? WHERE id=?", (uname, core._now_ts(), eid))
    elif act == "PUBLISH":
        if role not in ("super_admin", "principal"):
            raise PermissionError("Only Principal or Super Administrator can publish results.")
        val = validate_exam_results(conn, eid)
        if not val["ready"]:
            raise ValueError(f"Cannot publish results with unresolved errors: {val['errors'][0]['message']}")
        conn.execute("UPDATE erp_exams SET result_status='PUBLISHED', status='PUBLISHED', published_by=?, published_at=CURRENT_TIMESTAMP WHERE id=?", (uname, eid))
        conn.execute("UPDATE erp_exam_report_cards SET status='PUBLISHED', published_by=?, published_at=CURRENT_TIMESTAMP WHERE exam_id=? AND status IN ('DRAFT','VERIFIED','APPROVED')", (uname, eid))
    elif act == "ARCHIVE":
        if role not in ("super_admin", "principal"):
            raise PermissionError("Only Principal or Administrator can archive results.")
        conn.execute("UPDATE erp_exams SET result_status='ARCHIVED', status='ARCHIVED' WHERE id=?", (eid,))
    else:
        raise ValueError("Action must be VALIDATE, APPROVE, PUBLISH, or ARCHIVE.")

    ef.log_audit(conn, user=user, module_code="exams", action=f"RESULT_{act}", entity_type="erp_exams", entity_id=str(eid), summary=f"Result workflow -> {act}", reason=str(remarks or ""), ip=ip)
    conn.commit()
    return dict(conn.execute("SELECT * FROM erp_exams WHERE id=?", (eid,)).fetchone())


# ---------------------------------------------------------------------------
# Statistical Result Analysis & Bulk Versioned Report Cards
# ---------------------------------------------------------------------------

def get_exam_analytics_v2(
    conn: sqlite3.Connection,
    exam_id: int,
    *,
    section_id: int | None = None,
    subject_id: int | None = None,
    gender: str = "",
) -> dict:
    tab_data = compute_tabulation_v2(conn, exam_id, section_id=section_id, subject_id=subject_id)
    rows = tab_data["tabulation"]
    if gender:
        rows = [r for r in rows if (r.get("gender") or "").lower() == gender.strip().lower()]

    appeared = [r for r in rows if r["overall_result"] in ("PASS", "FAIL")]
    passed = [r for r in appeared if r["overall_result"] == "PASS"]
    failed = [r for r in appeared if r["overall_result"] == "FAIL"]

    pcts = [r["percentage"] for r in appeared]
    grade_dist: dict[str, int] = {}
    for r in rows:
        g = r["overall_grade"] or "-"
        grade_dist[g] = grade_dist.get(g, 0) + 1

    sec_map: dict[str, dict] = {}
    for r in appeared:
        lbl = r["section_label"]
        b = sec_map.setdefault(lbl, {"section_label": lbl, "appeared": 0, "passed": 0, "pct_sum": 0.0})
        b["appeared"] += 1
        b["passed"] += 1 if r["overall_result"] == "PASS" else 0
        b["pct_sum"] += r["percentage"]
    section_comparison = [
        {
            "section_label": v["section_label"], "appeared": v["appeared"], "passed": v["passed"],
            "pass_pct": round((v["passed"] / v["appeared"]) * 100.0, 2) if v["appeared"] else 0.0,
            "avg_pct": round(v["pct_sum"] / v["appeared"], 2) if v["appeared"] else 0.0,
        }
        for v in sec_map.values()
    ]

    # Subject statistics
    sub_stats = []
    for p in tab_data["papers"]:
        scores = []
        p_pass = 0
        for r in rows:
            for sc in r["subjects"]:
                if sc["subject_name"] == p["subject_name"] and sc["status"] == "PRESENT":
                    scores.append(sc["total_marks"])
                    if sc["passed"]:
                        p_pass += 1
        sub_stats.append({
            "section_label": p["section_label"], "subject_name": p["subject_name"], "max_total": p["max_total"],
            "appeared": len(scores), "passed": p_pass,
            "pass_pct": round((p_pass / len(scores)) * 100.0, 2) if scores else 0.0,
            "mean": round(statistics.mean(scores), 2) if scores else 0.0,
            "median": round(statistics.median(scores), 2) if scores else 0.0,
            "highest": max(scores) if scores else 0.0,
            "lowest": min(scores) if scores else 0.0,
        })

    top_performers = sorted(passed, key=lambda x: (-x["percentage"], -x["grand_total"]))[:10]
    needs_improvement = [r for r in rows if r["overall_result"] == "FAIL" or (r["overall_result"] == "PASS" and r["percentage"] < 40)][:25]

    return {
        "exam": tab_data["exam"],
        "rules": tab_data["rules"],
        "sample_size": len(rows),
        "appeared_count": len(appeared),
        "passed_count": len(passed),
        "failed_count": len(failed),
        "pass_percentage": round((len(passed) / len(appeared)) * 100.0, 2) if appeared else 0.0,
        "mean_pct": round(statistics.mean(pcts), 2) if pcts else 0.0,
        "median_pct": round(statistics.median(pcts), 2) if pcts else 0.0,
        "highest_pct": max(pcts) if pcts else 0.0,
        "lowest_pct": min(pcts) if pcts else 0.0,
        "grade_distribution": grade_dist,
        "section_comparison": section_comparison,
        "subject_stats": sub_stats,
        "top_performers": top_performers,
        "needs_improvement": needs_improvement,
        "calculation_note": "Computed strictly from live erp_exam_marks records; pass_pct = (Passed / Appeared) x 100.",
    }


def generate_report_cards_batch(conn: sqlite3.Connection, exam_id: int, body: dict, user: dict, *, ip: str = "") -> dict:
    core.ensure_exam_mgmt_v2_schema(conn)
    if user.get("role") not in ("super_admin", "principal", "academic", "office"):
        raise PermissionError("Insufficient permissions to generate report cards.")
    b = body or {}
    sec_id = int(b["section_id"]) if b.get("section_id") else None
    tab = compute_tabulation_v2(conn, int(exam_id), section_id=sec_id)
    t_rem = str(b.get("teacher_remarks") or "").strip()
    p_rem = str(b.get("principal_remarks") or "").strip()
    uname = user.get("username", "")

    generated = 0
    for row in tab["tabulation"]:
        cur_v = conn.execute("SELECT COALESCE(MAX(version_no), 0) FROM erp_exam_report_cards WHERE exam_id=? AND enrolment_id=?", (int(exam_id), row["enrolment_id"])).fetchone()[0] + 1
        conn.execute(
            """INSERT INTO erp_exam_report_cards
               (exam_id, enrolment_id, version_no, grand_total, grand_max, percentage, grade, rank_no,
                overall_result, teacher_remarks, principal_remarks, status, generated_by)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,'DRAFT',?)""",
            (
                int(exam_id), row["enrolment_id"], cur_v, row["grand_total"], row["grand_max"], row["percentage"],
                row["overall_grade"], row["rank"], row["overall_result"], t_rem, p_rem, uname,
            ),
        )
        generated += 1

    ef.log_audit(conn, user=user, module_code="exams", action="REPORT_CARDS_GEN", entity_type="erp_exams", entity_id=str(exam_id), summary=f"Generated {generated} versioned report cards", ip=ip)
    conn.commit()
    return {"generated": generated, "exam_id": int(exam_id), "items": list_report_cards(conn, int(exam_id), section_id=sec_id)}


def list_report_cards(conn: sqlite3.Connection, exam_id: int, *, section_id: int | None = None) -> list[dict]:
    core.ensure_exam_mgmt_v2_schema(conn)
    sql = """
        SELECT rc.*, e.roll_no, p.full_name, p.student_uid, c.name || ' - ' || s.name AS section_label
        FROM erp_exam_report_cards rc
        JOIN erp_student_enrolments e ON e.id=rc.enrolment_id
        JOIN erp_student_profiles p ON p.id=e.student_id
        JOIN sections s ON s.id=e.section_id
        JOIN classes c ON c.id=s.class_id
        WHERE rc.exam_id=?
          AND rc.id = (SELECT MAX(r2.id) FROM erp_exam_report_cards r2 WHERE r2.exam_id=rc.exam_id AND r2.enrolment_id=rc.enrolment_id)
    """
    params: list = [int(exam_id)]
    if section_id:
        sql += " AND e.section_id=?"
        params.append(int(section_id))
    sql += " ORDER BY s.id, CAST(e.roll_no AS INTEGER), e.roll_no"
    return [dict(r) for r in conn.execute(sql, params).fetchall()]
