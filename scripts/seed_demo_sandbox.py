"""Isolated Stakeholder Demo Sandbox Seeder (Outcome 10).

Populates an isolated SQLite database (default: data/demo_sandbox/demo_school.db)
with approved demo accounts across all 10 roles and realistic multi-module data.
NEVER modifies the live production school database (data/school.db).
"""

import argparse
import base64
import datetime
import json
import os
import shutil
import sqlite3
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DEMO_DB = os.path.join(ROOT_DIR, "data", "demo_sandbox", "demo_school.db")
LIVE_DB = os.path.join(ROOT_DIR, "data", "school.db")

DEMO_PASSWORD = "DemoPass@2026"
DEMO_SAMPLE_PDF = base64.b64encode(
    b"%PDF-1.4\n1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
    b"2 0 obj << /Type /Pages /Kids [] /Count 0 >> endobj\n%%EOF\n"
).decode("ascii")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Create an isolated Fuleswari EduPortal demo database")
    parser.add_argument("--out", default=DEFAULT_DEMO_DB, help="Target demo SQLite DB path")
    parser.add_argument("--force", action="store_true", help="Overwrite existing target demo DB & sandbox vault")
    args = parser.parse_args(argv)

    out_abs = os.path.abspath(args.out)
    if os.path.realpath(out_abs) == os.path.realpath(LIVE_DB):
        sys.stderr.write(
            json.dumps({"ok": False, "error": "SAFETY BLOCK: Refusing to seed demo data into live data/school.db."}) + "\n"
        )
        return 1

    sandbox_dir = os.path.dirname(out_abs)
    if os.path.exists(out_abs):
        if not args.force:
            sys.stderr.write(
                json.dumps({"ok": False, "error": f"Target '{out_abs}' already exists. Pass --force to rebuild."}) + "\n"
            )
            return 1
        for ext in ("", "-wal", "-shm"):
            p = out_abs + ext
            if os.path.isfile(p):
                os.remove(p)
        for sub in ("vault", "backups"):
            sp = os.path.join(sandbox_dir, sub)
            if os.path.isdir(sp):
                shutil.rmtree(sp, ignore_errors=True)

    os.makedirs(sandbox_dir, exist_ok=True)
    os.environ["TT_DB"] = out_abs
    if ROOT_DIR not in sys.path:
        sys.path.insert(0, ROOT_DIR)

    import app
    import database as dbm
    import db_health
    import erp
    from erp import academics as acad
    from erp import admin_ops as ops
    from erp import attendance as att
    from erp import gunotsav_comm as gc
    from erp import portals as pt
    from erp import students as stu

    dbm.DB_PATH = out_abs
    db_health.BACKUP_DIR = os.path.join(sandbox_dir, "backups")

    if os.path.isfile(LIVE_DB):
        src = sqlite3.connect(f"file:{os.path.abspath(LIVE_DB)}?mode=ro", uri=True)
        dst = sqlite3.connect(out_abs)
        try:
            src.backup(dst)
            dst.commit()
        finally:
            dst.close()
            src.close()
    else:
        dbm.init_db(reset=True, seed_demo=True)

    with dbm.connect() as conn:
        db_health.ensure_migrations(conn)
        erp.ensure_erp_foundation(conn)
        erp.ensure_master_schema(conn)
        erp.ensure_timetable_bridge_schema(conn)
        erp.ensure_attendance_schema(conn)
        erp.ensure_academics_schema(conn)
        erp.ensure_admin_ops_schema(conn)
        erp.ensure_gunotsav_comm_schema(conn)
        erp.ensure_portals_schema(conn)
        erp.ensure_auth_security_schema(conn)
        app.ensure_timings_schema(conn)
        app.sync_timings(conn)

        # Ensure isolated vault records start clean in the sandbox
        conn.execute("UPDATE erp_documents SET is_deleted=1")

        asg = conn.execute("SELECT teacher_id, section_id, subject_id FROM assignments ORDER BY id LIMIT 1").fetchone()
        tid1 = asg["teacher_id"] if asg else None
        tid1_row = conn.execute("SELECT name FROM teachers WHERE id=?", (tid1,)).fetchone() if tid1 else None
        tid1_name = (tid1_row["name"] if tid1_row else None) or "Demo Teacher"
        sec1 = asg["section_id"] if asg else conn.execute("SELECT id FROM sections ORDER BY id LIMIT 1").fetchone()[0]
        sub1 = asg["subject_id"] if asg else conn.execute("SELECT id FROM subjects ORDER BY id LIMIT 1").fetchone()[0]

        demo_specs = [
            ("demo_superadmin", "super_admin", "Demo Super Admin", None),
            ("demo_principal", "principal", "Dr. Runumi Borah (Demo Principal)", None),
            ("demo_academic", "academic", "Mr. Bhaben Kalita (Demo Academic)", None),
            ("demo_office", "office", "Mrs. Deepa Hazarika (Demo Office)", None),
            ("demo_teacher", "teacher", tid1_name, tid1),
            ("demo_pmposhan", "pm_poshan", "Mr. Ramen Gogoi (Demo PM POSHAN)", None),
            ("demo_librarian", "librarian", "Ms. Moni Saikia (Demo Librarian)", None),
            ("demo_student", "student", "Ananya Das (Demo Student)", None),
            ("demo_parent", "parent", "Mrs. Kalpana Das (Demo Parent)", None),
            ("demo_auditor", "auditor", "Inspector Audit (Demo Auditor)", None),
        ]
        uids = {}
        pw_hash = dbm.hash_password(DEMO_PASSWORD)
        for uname, role, fname, t_id in demo_specs:
            conn.execute(
                "DELETE FROM users WHERE username=? OR (teacher_id IS NOT NULL AND teacher_id=?)",
                (uname, t_id),
            )
            uid = conn.execute(
                "INSERT INTO users (username, password_hash, role, full_name, teacher_id, active, wing) VALUES (?,?,?,?,?,1,'all')",
                (uname, pw_hash, role, fname, t_id),
            ).lastrowid
            if t_id:
                erp.sync_linked_teacher_records(conn, teacher_id=t_id, official_name=fname, user_id=uid)
            uids[uname] = dict(conn.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone())

        prin_u = uids["demo_principal"]
        off_u = uids["demo_office"]
        tch_u = uids["demo_teacher"]
        pm_u = uids["demo_pmposhan"]
        lib_u = uids["demo_librarian"]
        erp.set_user_specialized_roles(
            conn,
            off_u["id"],
            ["office", "pm_poshan", "librarian"],
            uids["demo_superadmin"],
            ip="seed",
        )

        # Outcome 1: Students + Vault document + Portal linking
        s1 = stu.create_student_admission(
            conn,
            {
                "full_name": "Ananya Das",
                "section_id": sec1,
                "roll_no": "1",
                "dob": "2011-04-14",
                "gender": "Female",
                "guardian_name": "Kalpana Das",
                "guardian_phone": "9864011111",
                "registration_no": "DEMO-REG-001",
            },
            off_u,
            ip="seed",
        )
        s2 = stu.create_student_admission(
            conn,
            {
                "full_name": "Riya Kalita",
                "section_id": sec1,
                "roll_no": "2",
                "dob": "2011-06-22",
                "gender": "Female",
                "guardian_name": "Pronob Kalita",
                "guardian_phone": "9864022222",
                "registration_no": "DEMO-REG-002",
            },
            off_u,
            ip="seed",
        )
        stu.upload_student_document(
            conn,
            s1["profile"]["id"],
            filename="ananya_birth_certificate.pdf",
            content_base64=DEMO_SAMPLE_PDF,
            doc_type="birth_certificate",
            actor_user=off_u,
            ip="seed",
        )
        pt.link_student_account(conn, {"user_id": uids["demo_student"]["id"], "student_id": s1["profile"]["id"]}, off_u, ip="seed")
        pt.link_parent_child(
            conn,
            {"user_id": uids["demo_parent"]["id"], "student_id": s1["profile"]["id"], "relation": "Mother", "is_verified": True},
            off_u,
            ip="seed",
        )

        # Outcome 2: Attendance & Published Exam Marks
        today_s = datetime.date.today().isoformat()
        enrol1 = s1["enrolments"][0]["id"]
        enrol2 = s2["enrolments"][0]["id"]
        att.save_student_daily_attendance(
            conn,
            {
                "section_id": sec1,
                "att_date": today_s,
                "records": [
                    {"enrolment_id": enrol1, "status": "PRESENT"},
                    {"enrolment_id": enrol2, "status": "ABSENT", "remarks": "Medical leave"},
                ],
            },
            tch_u,
            ip="seed",
        )
        ex = acad.create_exam(conn, {"exam_name": "Half-Yearly Evaluation 2026", "exam_type": "HALF_YEARLY"}, prin_u, ip="seed")
        es = acad.configure_exam_subject(
            conn,
            ex["id"],
            {"section_id": sec1, "subject_id": sub1, "max_theory": 80, "max_practical": 0, "max_internal": 20, "pass_marks": 30},
            prin_u,
            ip="seed",
        )
        acad.save_marks_batch(
            conn,
            {
                "exam_subject_id": es["id"],
                "records": [
                    {"enrolment_id": enrol1, "theory_marks": 72, "internal_marks": 18, "status": "PRESENT"},
                    {"enrolment_id": enrol2, "theory_marks": 61, "internal_marks": 16, "status": "PRESENT"},
                ],
            },
            tch_u,
            ip="seed",
        )
        acad.transition_exam_status(conn, ex["id"], "PUBLISHED", prin_u, ip="seed")

        # Outcome 4 & 5 & 9: Finance, PM POSHAN, Office Templates/Attachments, Library, Gunotsav, Circulars
        fund = ops.create_fund(
            conn,
            {
                "fund_name": "Samagra Shiksha School Grant",
                "fund_code": "DEMO-SS-2026",
                "source_type": "SAMAGRA_SHIKSHA",
                "opening_balance": 10000,
                "allocated_budget": 75000,
            },
            off_u,
            ip="seed",
        )
        ops.record_transaction(
            conn,
            {"fund_id": fund["id"], "txn_type": "GRANT_IN", "ledger_book": "GRANT", "txn_date": today_s, "amount": 40000, "category": "Annual Composite Grant", "party_name": "SSA Sivasagar"},
            off_u,
            ip="seed",
        )
        ops.record_transaction(
            conn,
            {"fund_id": fund["id"], "txn_type": "PAYMENT", "ledger_book": "BANK", "txn_date": today_s, "amount": 6500, "category": "Science Lab Consumables", "party_name": "Assam Scientific Works"},
            off_u,
            ip="seed",
        )
        ops.record_pm_purchase(
            conn,
            {
                "item_name": "Rice",
                "entry_type": "PURCHASE",
                "entry_date": today_s,
                "quantity": 150.0,
                "unit_cost": 0.0,
                "vendor_name": "FCI Depot Sivasagar",
                "bill_no": "FCI-2026-001",
                "bill_date": today_s,
            },
            pm_u,
            ip="seed",
        )
        dal_entry = ops.record_pm_purchase(
            conn,
            {
                "item_name": "Dal / Pulses",
                "entry_type": "PURCHASE",
                "entry_date": today_s,
                "quantity": 35.0,
                "unit_cost": 120.0,
                "vendor_name": "SMDC Local Supply",
                "bill_no": "INV-DEMO-001",
                "bill_date": today_s,
            },
            pm_u,
            ip="seed",
        )
        ops.upload_pm_stock_bill(conn, dal_entry["id"], filename="dal_vendor_bill.pdf", content_base64=DEMO_SAMPLE_PDF, user=pm_u, ip="seed")
        ops.record_pm_purchase(conn, {"item_name": "Edible Oil", "entry_type": "PURCHASE", "entry_date": today_s, "quantity": 15.0, "unit_cost": 155.0, "vendor_name": "SMDC Local Supply", "bill_no": "INV-DEMO-002", "bill_date": today_s}, pm_u, ip="seed")
        ops.record_pm_daily_meal(
            conn,
            {"meal_date": today_s, "grade_band": "UPPER_PRIMARY", "enrolled_present": 210, "meals_served": 200, "menu_items": "Rice, Masoor Dal, Seasonal Sabzi", "veg_cost": 480, "attendance_verified": 1},
            pm_u,
            ip="seed",
        )
        plist = ops.generate_pm_purchase_list(conn, {"title": "Weekly Market Purchase Plan", "meal_days_planned": 6, "expected_students": 200, "grade_band": "UPPER_PRIMARY"}, pm_u, ip="seed")
        ops.verify_pm_purchase_list(conn, plist["id"], prin_u, ip="seed")
        ops.record_pm_fund_entry(conn, {"entry_date": today_s, "entry_direction": "IN", "fund_head": "GRANT_RECEIVED", "amount": 25000.0, "party_vendor": "Samagra Shiksha Assam", "remarks": "Quarterly PM POSHAN cooking cost grant"}, pm_u, ip="seed")
        ops.record_pm_fund_entry(conn, {"entry_date": today_s, "entry_direction": "OUT", "fund_head": "COOKING_COST", "amount": 480.0, "party_vendor": "Local Vegetable Market", "bill_no": "MDM-V-01", "remarks": "Daily vegetables & condiments"}, pm_u, ip="seed")

        rec = ops.create_office_record(
            conn,
            {
                "record_type": "OFFICE_ORDER",
                "record_date": today_s,
                "language": "BILINGUAL",
                "subject": "Examination Duty & Smart Classroom Readiness",
                "counterparty": "Faculty & Office Staff",
                "body_text": "All faculty members are requested to follow the notified examination timetable and verification checklist.",
                "assamese_text": "সকলো শিক্ষক-শিক্ষয়িত্ৰীক নিৰ্ধাৰিত সময়সূচী অনুসৰি পৰীক্ষাৰ দায়িত্ব পালন কৰিবলৈ জনোৱা হ’ল।",
            },
            off_u,
            ip="seed",
        )
        ops.upload_office_attachment(conn, rec["id"], filename="exam_duty_roster_signed.pdf", content_base64=DEMO_SAMPLE_PDF, user=off_u, ip="seed")

        bk = ops.add_or_update_book(
            conn,
            {
                "accession_no": "DEMO-BK-001",
                "title": "Burhi Aair Sadhu",
                "author": "Lakshminath Bezbaroa",
                "category": "Assamese Literature",
                "language": "AS",
                "shelf_location": "Rack-A1",
                "copies_total": 5,
                "price": 180,
            },
            lib_u,
            ip="seed",
        )
        ops.issue_book(conn, {"book_id": bk["id"], "borrower_type": "STUDENT", "borrower_name": "Ananya Das", "borrower_ref": s1["profile"]["student_uid"]}, lib_u, ip="seed")

        g_item = conn.execute("SELECT id FROM erp_gunotsav_items ORDER BY id LIMIT 1").fetchone()
        if g_item:
            gc.verify_gunotsav_item(conn, g_item["id"], {"status": "VERIFIED", "score_obtained": 9.5, "evidence_notes": "Demo dossier verified."}, prin_u, ip="seed")

        gc.save_announcement(
            conn,
            {
                "category": "EXAM_NOTICE",
                "audience": "ALL",
                "priority": "IMPORTANT",
                "language": "BILINGUAL",
                "title": "Half-Yearly Examination Results Published",
                "title_as": "ছমহীয়া পৰীক্ষাৰ ফলাফল প্ৰকাশ",
                "body_text": "Students and parents may now view report cards inside Fuleswari EduPortal.",
                "body_as": "ছাত্ৰী আৰু অভিভাৱকসকলে এতিয়া পৰ্টেলত ফলাফল চাব পাৰিব।",
                "publish_status": "PUBLISHED",
            },
            prin_u,
            ip="seed",
        )
        conn.commit()
        rep = erp.get_deployment_readiness_report(conn)

    print(
        json.dumps(
            {
                "ok": True,
                "demo_db": out_abs,
                "integrity_check": rep["database"]["integrity_check"],
                "foreign_key_violations": rep["database"]["foreign_key_violations"],
                "production_ready": rep["production_ready"],
                "demo_password": DEMO_PASSWORD,
                "roles_seeded": len(demo_specs),
            }
        )
    )
    return 0 if rep["production_ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
