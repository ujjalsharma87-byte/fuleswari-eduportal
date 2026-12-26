"""Phase 2 Master Data Schema, Holidays, Approval Queue & Teacher Backfill."""

import sqlite3

import admin_modules
from . import foundation as ef


def ensure_master_schema(conn: sqlite3.Connection) -> None:
    """Apply idempotent migration 004_erp_master_data without altering existing timetable tables."""
    ef.ensure_erp_foundation(conn)
    admin_modules.ensure_admin_schema(conn)

    conn.executescript("""
        CREATE TABLE IF NOT EXISTS erp_school_holidays (
            id INTEGER PRIMARY KEY,
            session_id INTEGER REFERENCES academic_sessions(id) ON DELETE CASCADE,
            holiday_date TEXT NOT NULL,
            title TEXT NOT NULL,
            title_as TEXT DEFAULT '',
            category TEXT NOT NULL DEFAULT 'HOLIDAY' CHECK (category IN ('HOLIDAY','VACATION','EXAM','EVENT','OBSERVANCE')),
            notes TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(session_id, holiday_date, title)
        );

        CREATE TABLE IF NOT EXISTS erp_approval_requests (
            id INTEGER PRIMARY KEY,
            module_code TEXT NOT NULL,
            request_type TEXT NOT NULL,
            entity_type TEXT NOT NULL DEFAULT '',
            entity_id TEXT NOT NULL DEFAULT '',
            title TEXT NOT NULL,
            payload_json TEXT NOT NULL DEFAULT '{}',
            status TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING','APPROVED','REJECTED')),
            requested_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
            reviewed_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
            review_note TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            reviewed_at TEXT
        );

        CREATE TABLE IF NOT EXISTS erp_student_profiles (
            id INTEGER PRIMARY KEY,
            student_uid TEXT NOT NULL UNIQUE,
            registration_no TEXT UNIQUE COLLATE NOCASE,
            full_name TEXT NOT NULL,
            dob TEXT DEFAULT '',
            gender TEXT NOT NULL DEFAULT 'Female',
            blood_group TEXT DEFAULT '',
            category TEXT DEFAULT '',
            religion TEXT DEFAULT '',
            aadhaar_last4 TEXT DEFAULT '',
            phone TEXT DEFAULT '',
            email TEXT DEFAULT '',
            address TEXT DEFAULT '',
            previous_school TEXT DEFAULT '',
            admission_date TEXT DEFAULT '',
            admission_class TEXT DEFAULT '',
            photo_doc_id INTEGER REFERENCES erp_documents(id) ON DELETE SET NULL,
            doc_checklist_json TEXT NOT NULL DEFAULT '{}',
            status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','TRANSFERRED','WITHDRAWN','ALUMNI')),
            tc_number TEXT DEFAULT '',
            tc_date TEXT DEFAULT '',
            tc_reason TEXT DEFAULT '',
            is_archived INTEGER NOT NULL DEFAULT 0,
            created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS erp_guardians (
            id INTEGER PRIMARY KEY,
            full_name TEXT NOT NULL,
            relation TEXT NOT NULL DEFAULT 'Guardian',
            phone TEXT DEFAULT '',
            alt_phone TEXT DEFAULT '',
            email TEXT DEFAULT '',
            occupation TEXT DEFAULT '',
            address TEXT DEFAULT '',
            user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS erp_student_guardians (
            id INTEGER PRIMARY KEY,
            student_id INTEGER NOT NULL REFERENCES erp_student_profiles(id) ON DELETE CASCADE,
            guardian_id INTEGER NOT NULL REFERENCES erp_guardians(id) ON DELETE CASCADE,
            relation TEXT NOT NULL DEFAULT 'Guardian',
            is_primary INTEGER NOT NULL DEFAULT 1,
            is_verified INTEGER NOT NULL DEFAULT 0,
            UNIQUE(student_id, guardian_id)
        );

        CREATE TABLE IF NOT EXISTS erp_student_enrolments (
            id INTEGER PRIMARY KEY,
            student_id INTEGER NOT NULL REFERENCES erp_student_profiles(id) ON DELETE CASCADE,
            session_id INTEGER NOT NULL REFERENCES academic_sessions(id) ON DELETE CASCADE,
            class_id INTEGER NOT NULL REFERENCES classes(id) ON DELETE CASCADE,
            section_id INTEGER NOT NULL REFERENCES sections(id) ON DELETE CASCADE,
            roll_no TEXT NOT NULL,
            stream TEXT DEFAULT '',
            elective_subjects TEXT DEFAULT '',
            enrolment_status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (enrolment_status IN ('ACTIVE','PROMOTED','TRANSFERRED','WITHDRAWN','COMPLETED')),
            promoted_from_enrolment_id INTEGER REFERENCES erp_student_enrolments(id) ON DELETE SET NULL,
            remarks TEXT DEFAULT '',
            enrolled_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(student_id, session_id),
            UNIQUE(session_id, section_id, roll_no)
        );

        CREATE INDEX IF NOT EXISTS idx_erp_enrol_sess_sec ON erp_student_enrolments(session_id, section_id);
        CREATE INDEX IF NOT EXISTS idx_erp_enrol_student ON erp_student_enrolments(student_id);
        CREATE INDEX IF NOT EXISTS idx_erp_enrol_status ON erp_student_enrolments(enrolment_status);

        CREATE TABLE IF NOT EXISTS erp_staff_profiles (
            id INTEGER PRIMARY KEY,
            employee_code TEXT NOT NULL UNIQUE COLLATE NOCASE,
            teacher_id INTEGER UNIQUE REFERENCES teachers(id) ON DELETE SET NULL,
            full_name TEXT NOT NULL,
            staff_category TEXT NOT NULL DEFAULT 'TEACHING' CHECK (staff_category IN ('TEACHING','NON_TEACHING','ADMINISTRATION','SUPPORT')),
            designation TEXT DEFAULT '',
            department TEXT DEFAULT '',
            qualification TEXT DEFAULT '',
            specialization_subject TEXT DEFAULT '',
            employment_type TEXT NOT NULL DEFAULT 'REGULAR' CHECK (employment_type IN ('REGULAR','CONTRACTUAL','PART_TIME','DEPUTATION')),
            date_of_birth TEXT DEFAULT '',
            date_of_joining TEXT DEFAULT '',
            date_of_retirement TEXT DEFAULT '',
            email TEXT DEFAULT '',
            phone TEXT DEFAULT '',
            address TEXT DEFAULT '',
            emergency_contact TEXT DEFAULT '',
            max_weekly_periods INTEGER NOT NULL DEFAULT 30,
            service_status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (service_status IN ('ACTIVE','ON_LEAVE','TRANSFERRED','RETIRED','RESIGNED')),
            notes TEXT DEFAULT '',
            is_archived INTEGER NOT NULL DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS erp_staff_service_history (
            id INTEGER PRIMARY KEY,
            staff_id INTEGER NOT NULL REFERENCES erp_staff_profiles(id) ON DELETE CASCADE,
            event_type TEXT NOT NULL CHECK (event_type IN ('JOINED','PROMOTION','DESIGNATION_CHANGE','TRANSFER','RETIREMENT','RESIGNATION','STATUS_CHANGE')),
            effective_date TEXT NOT NULL,
            old_value TEXT DEFAULT '',
            new_value TEXT DEFAULT '',
            remarks TEXT DEFAULT '',
            recorded_by TEXT DEFAULT '',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
    """)

    # Non-destructively backfill existing teachers into erp_staff_profiles
    teachers = conn.execute("SELECT id, name, email, phone, department FROM teachers ORDER BY id").fetchall()
    used_codes = {
        r[0].upper() for r in conn.execute("SELECT employee_code FROM erp_staff_profiles").fetchall()
    }
    for t in teachers:
        exists = conn.execute("SELECT id FROM erp_staff_profiles WHERE teacher_id=?", (t["id"],)).fetchone()
        if exists:
            continue
        seq = t["id"]
        code = f"EMP-{seq:04d}"
        while code.upper() in used_codes:
            seq += 1
            code = f"EMP-{seq:04d}"
        used_codes.add(code.upper())
        cur = conn.execute(
            """INSERT INTO erp_staff_profiles (
                   employee_code, teacher_id, full_name, staff_category, designation,
                   department, email, phone, service_status
               ) VALUES (?,?,?, 'TEACHING', 'Assistant Teacher', ?, ?, ?, 'ACTIVE')""",
            (code, t["id"], t["name"], t["department"] or "", t["email"] or "", t["phone"] or ""),
        )
        conn.execute(
            """INSERT INTO erp_staff_service_history (staff_id, event_type, effective_date, new_value, remarks, recorded_by)
               VALUES (?, 'JOINED', COALESCE((SELECT start_date FROM academic_sessions WHERE is_active=1 LIMIT 1), date('now')), 'Assistant Teacher', 'Backfilled from existing teacher directory', 'system')""",
            (cur.lastrowid,),
        )

    conn.execute(
        "INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)",
        ("004_erp_master_data",),
    )

    if not conn.execute("SELECT 1 FROM schema_migrations WHERE version='021_staff_duties_and_tc_reg'").fetchone():
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS erp_staff_duties (
                id INTEGER PRIMARY KEY,
                session_id INTEGER REFERENCES academic_sessions(id) ON DELETE CASCADE,
                staff_id INTEGER NOT NULL REFERENCES erp_staff_profiles(id) ON DELETE CASCADE,
                duty_category TEXT NOT NULL DEFAULT 'EVENT' CHECK (duty_category IN ('EXAM','EVENT','COMMITTEE','ADMIN_DUTY','DISCIPLINE')),
                title TEXT NOT NULL,
                start_date TEXT NOT NULL,
                end_date TEXT NOT NULL,
                venue TEXT DEFAULT '',
                remarks TEXT DEFAULT '',
                assigned_by TEXT DEFAULT '',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
        """)
        conn.execute(
            "INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)",
            ("021_staff_duties_and_tc_reg",),
        )

    if not conn.execute("SELECT 1 FROM schema_migrations WHERE version='025_student_records_v2'").fetchone():
        sp_cols = {r[1] for r in conn.execute("PRAGMA table_info(erp_student_profiles)").fetchall()}
        add_sp_cols = [
            ("full_name_as", "TEXT DEFAULT ''"),
            ("nationality", "TEXT DEFAULT 'Indian'"),
            ("mother_tongue", "TEXT DEFAULT ''"),
            ("apaar_id", "TEXT DEFAULT ''"),
            ("samagra_id", "TEXT DEFAULT ''"),
            ("permanent_address", "TEXT DEFAULT ''"),
            ("village_town", "TEXT DEFAULT ''"),
            ("post_office", "TEXT DEFAULT ''"),
            ("police_station", "TEXT DEFAULT ''"),
            ("district", "TEXT DEFAULT ''"),
            ("state", "TEXT DEFAULT 'Assam'"),
            ("pin_code", "TEXT DEFAULT ''"),
            ("father_name", "TEXT DEFAULT ''"),
            ("father_occupation", "TEXT DEFAULT ''"),
            ("mother_name", "TEXT DEFAULT ''"),
            ("mother_occupation", "TEXT DEFAULT ''"),
            ("emergency_contact", "TEXT DEFAULT ''"),
            ("previous_class", "TEXT DEFAULT ''"),
            ("previous_adm_no", "TEXT DEFAULT ''"),
            ("medium", "TEXT DEFAULT 'Assamese'"),
            ("remarks", "TEXT DEFAULT ''"),
            ("record_state", "TEXT NOT NULL DEFAULT 'CONFIRMED'"),
            ("rejection_reason", "TEXT DEFAULT ''"),
            ("updated_by", "INTEGER REFERENCES users(id) ON DELETE SET NULL"),
            ("archived_by", "TEXT DEFAULT ''"),
            ("archived_reason", "TEXT DEFAULT ''"),
        ]
        for cname, cdef in add_sp_cols:
            if cname not in sp_cols:
                conn.execute(f"ALTER TABLE erp_student_profiles ADD COLUMN {cname} {cdef}")

        sec_cols = {r[1] for r in conn.execute("PRAGMA table_info(sections)").fetchall()}
        if "student_capacity" not in sec_cols:
            conn.execute("ALTER TABLE sections ADD COLUMN student_capacity INTEGER NOT NULL DEFAULT 60")

        conn.executescript("""
            CREATE INDEX IF NOT EXISTS idx_erp_stu_name ON erp_student_profiles(full_name);
            CREATE INDEX IF NOT EXISTS idx_erp_stu_status ON erp_student_profiles(status, is_archived, record_state);

            CREATE TABLE IF NOT EXISTS erp_certificate_requests (
                id INTEGER PRIMARY KEY,
                student_id INTEGER NOT NULL REFERENCES erp_student_profiles(id) ON DELETE CASCADE,
                session_id INTEGER REFERENCES academic_sessions(id) ON DELETE SET NULL,
                cert_type TEXT NOT NULL CHECK (cert_type IN ('TC','CHARACTER')),
                status TEXT NOT NULL DEFAULT 'SUBMITTED' CHECK (
                    status IN ('SUBMITTED','VERIFIED','PENDING_APPROVAL','APPROVED','ISSUED','REJECTED','CANCELLED')
                ),
                serial_no TEXT DEFAULT '',
                verification_code TEXT DEFAULT '',
                application_date TEXT NOT NULL DEFAULT '',
                issue_date TEXT DEFAULT '',
                leaving_date TEXT DEFAULT '',
                last_class TEXT DEFAULT '',
                last_exam_passed TEXT DEFAULT '',
                reason TEXT DEFAULT '',
                conduct_remarks TEXT DEFAULT '',
                fee_cleared INTEGER NOT NULL DEFAULT 1,
                guardian_request_ref TEXT DEFAULT '',
                language TEXT NOT NULL DEFAULT 'EN' CHECK (language IN ('EN','AS','BILINGUAL')),
                seal_doc_id INTEGER REFERENCES erp_documents(id) ON DELETE SET NULL,
                signature_doc_id INTEGER REFERENCES erp_documents(id) ON DELETE SET NULL,
                requested_by TEXT DEFAULT '',
                verified_by TEXT DEFAULT '',
                verified_at TEXT DEFAULT '',
                approved_by TEXT DEFAULT '',
                approved_at TEXT DEFAULT '',
                issued_by TEXT DEFAULT '',
                issued_at TEXT DEFAULT '',
                cancellation_reason TEXT DEFAULT '',
                remarks TEXT DEFAULT '',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS idx_cert_req_student ON erp_certificate_requests(student_id, cert_type, status);

            CREATE TABLE IF NOT EXISTS erp_student_report_configs (
                id INTEGER PRIMARY KEY,
                preset_name TEXT NOT NULL UNIQUE,
                report_type TEXT NOT NULL DEFAULT 'CUSTOM',
                columns_json TEXT NOT NULL DEFAULT '[]',
                filters_json TEXT NOT NULL DEFAULT '{}',
                created_by TEXT DEFAULT '',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
        """)
        conn.execute(
            "INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)",
            ("025_student_records_v2",),
        )

    if not conn.execute("SELECT 1 FROM schema_migrations WHERE version='026_staff_management_v2'").fetchone():
        st_cols = {r[1] for r in conn.execute("PRAGMA table_info(erp_staff_profiles)").fetchall()}
        add_st_cols = [
            ("full_name_as", "TEXT DEFAULT ''"),
            ("blood_group", "TEXT DEFAULT ''"),
            ("nationality", "TEXT DEFAULT 'Indian'"),
            ("present_address", "TEXT DEFAULT ''"),
            ("permanent_address", "TEXT DEFAULT ''"),
            ("district", "TEXT DEFAULT ''"),
            ("state", "TEXT DEFAULT 'Assam'"),
            ("pin_code", "TEXT DEFAULT ''"),
            ("photo_doc_id", "INTEGER REFERENCES erp_documents(id) ON DELETE SET NULL"),
            ("prof_qualification", "TEXT DEFAULT ''"),
            ("date_of_appointment", "TEXT DEFAULT ''"),
            ("date_of_joining_school", "TEXT DEFAULT ''"),
            ("appointment_type", "TEXT DEFAULT 'SUBSTANTIVE'"),
            ("pay_scale_level", "TEXT DEFAULT ''"),
            ("current_basic_pay", "REAL DEFAULT 0"),
            ("academic_role", "TEXT DEFAULT ''"),
            ("class_teacher_section_id", "INTEGER REFERENCES sections(id) ON DELETE SET NULL"),
            ("additional_responsibilities", "TEXT DEFAULT ''"),
            ("pan_no", "TEXT DEFAULT ''"),
            ("pran_no", "TEXT DEFAULT ''"),
            ("bank_account_no", "TEXT DEFAULT ''"),
            ("bank_ifsc", "TEXT DEFAULT ''"),
            ("bank_name", "TEXT DEFAULT ''"),
            ("service_book_no", "TEXT DEFAULT ''"),
            ("employee_file_no", "TEXT DEFAULT ''"),
            ("family_nominee_json", "TEXT DEFAULT '{}'"),
            ("updated_by", "TEXT DEFAULT ''"),
            ("archived_by", "TEXT DEFAULT ''"),
            ("archived_reason", "TEXT DEFAULT ''"),
            ("user_id", "INTEGER REFERENCES users(id) ON DELETE SET NULL"),
        ]
        for cname, cdef in add_st_cols:
            if cname not in st_cols:
                conn.execute(f"ALTER TABLE erp_staff_profiles ADD COLUMN {cname} {cdef}")

        # Upgrade erp_staff_service_history non-destructively to support full Service Book verification & 18 event types
        sh_cols = {r[1] for r in conn.execute("PRAGMA table_info(erp_staff_service_history)").fetchall()}
        sh_sql_row = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='erp_staff_service_history'").fetchone()
        sh_sql = sh_sql_row[0] if sh_sql_row and sh_sql_row[0] else ""
        if "verification_status" not in sh_cols or "'INITIAL_APPOINTMENT'" not in sh_sql:
            ord_no_expr = "COALESCE(order_no,'')" if "order_no" in sh_cols else "''"
            ord_dt_expr = "COALESCE(order_date,'')" if "order_date" in sh_cols else "''"
            doc_expr = "supporting_doc_id" if "supporting_doc_id" in sh_cols else "NULL"
            vstat_expr = "COALESCE(verification_status,'VERIFIED')" if "verification_status" in sh_cols else "'VERIFIED'"
            vby_expr = "COALESCE(verified_by,'system_migration')" if "verified_by" in sh_cols else "'system_migration'"
            vat_expr = "COALESCE(verified_at, created_at)" if "verified_at" in sh_cols else "COALESCE(created_at, '')"
            vrem_expr = "COALESCE(verification_remarks,'')" if "verification_remarks" in sh_cols else "''"
            conn.executescript(f"""
                CREATE TABLE erp_staff_service_history__new (
                    id INTEGER PRIMARY KEY,
                    staff_id INTEGER NOT NULL REFERENCES erp_staff_profiles(id) ON DELETE CASCADE,
                    event_type TEXT NOT NULL CHECK (event_type IN (
                        'JOINED','INITIAL_APPOINTMENT','JOINING_REPORT','CONFIRMATION',
                        'PROMOTION','DESIGNATION_CHANGE','PAY_REVISION','INCREMENT',
                        'TRANSFER','DEPUTATION','TRAINING','LEAVE_ENTRY',
                        'SUSPENSION','REINSTATEMENT','PAY_LEVEL_CHANGE',
                        'RETIREMENT','RESIGNATION','STATUS_CHANGE','CORRECTION'
                    )),
                    effective_date TEXT NOT NULL,
                    old_value TEXT DEFAULT '',
                    new_value TEXT DEFAULT '',
                    order_no TEXT DEFAULT '',
                    order_date TEXT DEFAULT '',
                    supporting_doc_id INTEGER REFERENCES erp_documents(id) ON DELETE SET NULL,
                    remarks TEXT DEFAULT '',
                    recorded_by TEXT DEFAULT '',
                    verification_status TEXT NOT NULL DEFAULT 'DRAFT' CHECK (
                        verification_status IN ('DRAFT','SUBMITTED','VERIFIED','RETURNED','REJECTED')
                    ),
                    verified_by TEXT DEFAULT '',
                    verified_at TEXT DEFAULT '',
                    verification_remarks TEXT DEFAULT '',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
                INSERT INTO erp_staff_service_history__new
                    (id, staff_id, event_type, effective_date, old_value, new_value,
                     order_no, order_date, supporting_doc_id, remarks, recorded_by,
                     verification_status, verified_by, verified_at, verification_remarks, created_at)
                SELECT id, staff_id, event_type, effective_date, COALESCE(old_value,''), COALESCE(new_value,''),
                       {ord_no_expr}, {ord_dt_expr}, {doc_expr}, COALESCE(remarks,''), COALESCE(recorded_by,''),
                       {vstat_expr}, {vby_expr}, {vat_expr}, {vrem_expr}, created_at
                FROM erp_staff_service_history;
                DROP TABLE erp_staff_service_history;
                ALTER TABLE erp_staff_service_history__new RENAME TO erp_staff_service_history;
                CREATE INDEX IF NOT EXISTS idx_stf_srv_staff ON erp_staff_service_history(staff_id, effective_date DESC);
            """)

        # Upgrade erp_staff_duties non-destructively for configurable categories, time slots, priority, status, override & orders
        sd_cols = {r[1] for r in conn.execute("PRAGMA table_info(erp_staff_duties)").fetchall()}
        sd_sql_row = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='erp_staff_duties'").fetchone()
        sd_sql = sd_sql_row[0] if sd_sql_row and sd_sql_row[0] else ""
        if "start_time" not in sd_cols or "'COMMITTEE','ADMIN_DUTY','DISCIPLINE')" in sd_sql:
            conn.executescript("""
                CREATE TABLE erp_staff_duties__new (
                    id INTEGER PRIMARY KEY,
                    duty_code TEXT DEFAULT '',
                    session_id INTEGER REFERENCES academic_sessions(id) ON DELETE CASCADE,
                    staff_id INTEGER NOT NULL REFERENCES erp_staff_profiles(id) ON DELETE CASCADE,
                    duty_category TEXT NOT NULL DEFAULT 'EVENT',
                    title TEXT NOT NULL,
                    start_date TEXT NOT NULL,
                    end_date TEXT NOT NULL,
                    start_time TEXT DEFAULT '09:00',
                    end_time TEXT DEFAULT '15:00',
                    venue TEXT DEFAULT '',
                    description TEXT DEFAULT '',
                    instructions TEXT DEFAULT '',
                    responsible_officer TEXT DEFAULT '',
                    priority TEXT NOT NULL DEFAULT 'NORMAL' CHECK (priority IN ('LOW','NORMAL','HIGH','URGENT')),
                    status TEXT NOT NULL DEFAULT 'ASSIGNED' CHECK (status IN ('ASSIGNED','IN_PROGRESS','COMPLETED','CANCELLED')),
                    order_no TEXT DEFAULT '',
                    override_reason TEXT DEFAULT '',
                    override_by TEXT DEFAULT '',
                    remarks TEXT DEFAULT '',
                    assigned_by TEXT DEFAULT '',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
                INSERT INTO erp_staff_duties__new
                    (id, duty_code, session_id, staff_id, duty_category, title, start_date, end_date,
                     venue, remarks, assigned_by, created_at)
                SELECT id, 'DUTY-' || printf('%04d', id), session_id, staff_id, duty_category, title, start_date, end_date,
                       COALESCE(venue,''), COALESCE(remarks,''), COALESCE(assigned_by,''), created_at
                FROM erp_staff_duties;
                DROP TABLE erp_staff_duties;
                ALTER TABLE erp_staff_duties__new RENAME TO erp_staff_duties;
                CREATE INDEX IF NOT EXISTS idx_stf_duty_dates ON erp_staff_duties(staff_id, start_date, end_date);
            """)

        # Ensure erp_staff_leaves exists and upgrade non-destructively for DRAFT/SUBMITTED/RETURNED & configurable types
        conn.execute("""
            CREATE TABLE IF NOT EXISTS erp_staff_leaves (
                id INTEGER PRIMARY KEY,
                staff_id INTEGER NOT NULL REFERENCES erp_staff_profiles(id) ON DELETE CASCADE,
                leave_type TEXT NOT NULL,
                start_date TEXT NOT NULL,
                end_date TEXT NOT NULL,
                days_count REAL NOT NULL DEFAULT 1,
                reason TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'PENDING',
                applied_by TEXT DEFAULT '',
                reviewed_by TEXT DEFAULT '',
                review_note TEXT DEFAULT '',
                substitute_alert_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                reviewed_at TEXT
            )
        """)
        lv_cols = {r[1] for r in conn.execute("PRAGMA table_info(erp_staff_leaves)").fetchall()}
        lv_sql_row = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='erp_staff_leaves'").fetchone()
        lv_sql = lv_sql_row[0] if lv_sql_row and lv_sql_row[0] else ""
        if "application_date" not in lv_cols or "'DRAFT'" not in lv_sql:
            conn.executescript("""
                CREATE TABLE erp_staff_leaves__new (
                    id INTEGER PRIMARY KEY,
                    session_id INTEGER REFERENCES academic_sessions(id) ON DELETE SET NULL,
                    staff_id INTEGER NOT NULL REFERENCES erp_staff_profiles(id) ON DELETE CASCADE,
                    leave_type TEXT NOT NULL,
                    start_date TEXT NOT NULL,
                    end_date TEXT NOT NULL,
                    days_count REAL NOT NULL DEFAULT 1,
                    exclude_holidays_weekends INTEGER NOT NULL DEFAULT 1,
                    application_date TEXT DEFAULT '',
                    reason TEXT NOT NULL,
                    address_during_leave TEXT DEFAULT '',
                    contact_during_leave TEXT DEFAULT '',
                    reliever_staff_id INTEGER REFERENCES erp_staff_profiles(id) ON DELETE SET NULL,
                    supporting_doc_id INTEGER REFERENCES erp_documents(id) ON DELETE SET NULL,
                    remarks TEXT DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'PENDING' CHECK (
                        status IN ('DRAFT','SUBMITTED','PENDING','APPROVED','REJECTED','RETURNED','CANCELLED')
                    ),
                    applied_by TEXT DEFAULT '',
                    reviewed_by TEXT DEFAULT '',
                    review_note TEXT DEFAULT '',
                    returned_reason TEXT DEFAULT '',
                    substitute_alert_count INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    reviewed_at TEXT
                );
                INSERT INTO erp_staff_leaves__new
                    (id, staff_id, leave_type, start_date, end_date, days_count, application_date,
                     reason, status, applied_by, reviewed_by, review_note, substitute_alert_count, created_at, reviewed_at)
                SELECT id, staff_id, leave_type, start_date, end_date, COALESCE(days_count, 1), substr(COALESCE(created_at, ''), 1, 10),
                       reason, status, COALESCE(applied_by,''), COALESCE(reviewed_by,''), COALESCE(review_note,''),
                       COALESCE(substitute_alert_count, 0), created_at, reviewed_at
                FROM erp_staff_leaves;
                DROP TABLE erp_staff_leaves;
                ALTER TABLE erp_staff_leaves__new RENAME TO erp_staff_leaves;
                CREATE INDEX IF NOT EXISTS idx_erp_leaves_status ON erp_staff_leaves(status, start_date);
                CREATE INDEX IF NOT EXISTS idx_erp_leaves_staff ON erp_staff_leaves(staff_id, start_date);
            """)

        conn.executescript("""
            CREATE TABLE IF NOT EXISTS erp_leave_types (
                id INTEGER PRIMARY KEY,
                code TEXT NOT NULL UNIQUE COLLATE NOCASE,
                name TEXT NOT NULL,
                description TEXT DEFAULT '',
                annual_default_days REAL NOT NULL DEFAULT 0,
                exclude_holidays INTEGER NOT NULL DEFAULT 1,
                is_active INTEGER NOT NULL DEFAULT 1,
                sort_order INTEGER NOT NULL DEFAULT 10,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS erp_staff_leave_balances (
                id INTEGER PRIMARY KEY,
                session_id INTEGER REFERENCES academic_sessions(id) ON DELETE CASCADE,
                staff_id INTEGER NOT NULL REFERENCES erp_staff_profiles(id) ON DELETE CASCADE,
                leave_code TEXT NOT NULL,
                allocated_days REAL NOT NULL DEFAULT 0,
                used_days REAL NOT NULL DEFAULT 0,
                carried_forward REAL NOT NULL DEFAULT 0,
                verified_by TEXT DEFAULT '',
                verified_at TEXT DEFAULT '',
                remarks TEXT DEFAULT '',
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(session_id, staff_id, leave_code)
            );

            CREATE TABLE IF NOT EXISTS erp_duty_categories (
                id INTEGER PRIMARY KEY,
                code TEXT NOT NULL UNIQUE COLLATE NOCASE,
                name TEXT NOT NULL,
                description TEXT DEFAULT '',
                is_exam_related INTEGER NOT NULL DEFAULT 0,
                is_active INTEGER NOT NULL DEFAULT 1,
                sort_order INTEGER NOT NULL DEFAULT 10
            );

            CREATE TABLE IF NOT EXISTS erp_staff_correction_requests (
                id INTEGER PRIMARY KEY,
                staff_id INTEGER NOT NULL REFERENCES erp_staff_profiles(id) ON DELETE CASCADE,
                requested_by_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                requested_by TEXT DEFAULT '',
                payload_json TEXT NOT NULL,
                previous_json TEXT NOT NULL DEFAULT '{}',
                reason TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING','APPROVED','REJECTED')),
                reviewed_by TEXT DEFAULT '',
                review_remarks TEXT DEFAULT '',
                reviewed_at TEXT DEFAULT '',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS erp_staff_report_configs (
                id INTEGER PRIMARY KEY,
                preset_name TEXT NOT NULL UNIQUE,
                report_type TEXT NOT NULL DEFAULT 'CUSTOM',
                columns_json TEXT NOT NULL DEFAULT '[]',
                filters_json TEXT NOT NULL DEFAULT '{}',
                created_by TEXT DEFAULT '',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            CREATE INDEX IF NOT EXISTS idx_erp_stf_name ON erp_staff_profiles(full_name);
            CREATE INDEX IF NOT EXISTS idx_erp_stf_cat_stat ON erp_staff_profiles(staff_category, service_status, is_archived);
        """)

        default_leave_types = [
            ("CASUAL", "Casual Leave (CL)", "Short personal / urgent leave (configurable limit per Assam norms)", 0, 1, 10),
            ("EARNED", "Earned Leave (EL)", "Earned leave accumulated against service (configured & verified by Principal)", 0, 0, 20),
            ("MEDICAL", "Medical Leave", "Medical / commuted leave supported by medical certificate", 0, 0, 30),
            ("MATERNITY", "Maternity Leave", "Authorised maternity leave as per applicable rules", 0, 0, 40),
            ("PATERNITY", "Paternity Leave", "Authorised paternity leave as per applicable rules", 0, 0, 50),
            ("SPECIAL", "Special Leave", "Special leave sanctioned by competent authority", 0, 1, 60),
            ("DUTY", "On Official Duty (OD)", "Authorized deputation / election / Gunotsav / evaluation duty", 0, 0, 70),
            ("OTHER", "Other Authorised Leave", "Any other approved leave category", 0, 1, 80),
        ]
        for code, name, desc, adays, exhol, sord in default_leave_types:
            conn.execute(
                """INSERT OR IGNORE INTO erp_leave_types (code, name, description, annual_default_days, exclude_holidays, is_active, sort_order)
                   VALUES (?,?,?,?,?,1,?)""",
                (code, name, desc, adays, exhol, sord),
            )

        default_duty_cats = [
            ("EXAM", "Examination Duty", "General school/board examination management & coordination", 1, 10),
            ("INVIGILATION", "Invigilation Duty", "Examination hall invigilation assignment", 1, 20),
            ("CENTRE_SUPERINTENDENT", "Centre Superintendent Duty", "Chief / Centre Superintendent examination supervision", 1, 30),
            ("EXAM_ROOM_DUTY", "Examination Room Duty", "Room supervision, packet opening & distribution", 1, 40),
            ("ELECTION_DUTY", "Student Union Election Duty", "School student union election returning/polling duty", 0, 50),
            ("GUNOTSAV", "Gunotsav Duty", "Assam Gunotsav evaluation, documentation & coordination", 0, 60),
            ("EVENT", "School Event Duty", "Annual day, cultural, science exhibition & celebration duty", 0, 70),
            ("ASSEMBLY", "Morning Assembly Duty", "Daily assembly supervision, discipline & announcements", 0, 80),
            ("ADMISSION", "Admission Desk Duty", "Student admission verification & document scrutiny", 0, 90),
            ("ACADEMIC", "Academic & Co-Curricular Duty", "Practical lab, remedial coaching, academic coordination", 0, 100),
            ("TRAINING", "Training & Workshop Duty", "SCERT / Samagra Shiksha / DIET training deputation", 0, 110),
            ("MEETING", "Official Meeting Duty", "SMDC, parent-teacher, academic or inspection meeting", 0, 120),
            ("EMERGENCY", "Emergency Duty", "Urgent institutional or district administrative assignment", 0, 130),
            ("ADMIN_DUTY", "Other Administrative Duty", "Register audit, stocktaking, committee or office support", 0, 140),
            ("COMMITTEE", "School Committee Duty", "Internal grievance, anti-ragging, discipline or exam committee", 0, 150),
            ("DISCIPLINE", "Campus Discipline Duty", "Campus safety, gate supervision & recess discipline", 0, 160),
        ]
        for code, name, desc, is_ex, sord in default_duty_cats:
            conn.execute(
                """INSERT OR IGNORE INTO erp_duty_categories (code, name, description, is_exam_related, is_active, sort_order)
                   VALUES (?,?,?,?,1,?)""",
                (code, name, desc, is_ex, sord),
            )

        conn.execute(
            "INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)",
            ("026_staff_management_v2",),
        )
    conn.commit()


# --------------------------------------------------------------------------- School Holidays
def list_holidays(conn: sqlite3.Connection, session_id=None) -> dict:
    ensure_master_schema(conn)
    if not session_id:
        act = admin_modules.get_active_session(conn)
        session_id = act["id"] if act else None
    rows = conn.execute(
        """SELECT h.*, COALESCE(acs.session_name, '') AS session_name
           FROM erp_school_holidays h
           LEFT JOIN academic_sessions acs ON acs.id = h.session_id
           WHERE (? IS NULL OR h.session_id = ?)
           ORDER BY h.holiday_date ASC, h.id ASC""",
        (session_id, session_id),
    ).fetchall()
    return {"session_id": session_id, "items": [dict(r) for r in rows]}


def create_holiday(conn: sqlite3.Connection, body: dict, actor_user: dict, ip: str = "") -> dict:
    ensure_master_schema(conn)
    b = body or {}
    hdate = str(b.get("holiday_date") or "").strip()
    title = str(b.get("title") or "").strip()
    title_as = str(b.get("title_as") or "").strip()
    cat = str(b.get("category") or "HOLIDAY").strip().upper()
    notes = str(b.get("notes") or "").strip()
    session_id = b.get("session_id")
    if not session_id:
        act = admin_modules.get_active_session(conn)
        session_id = act["id"] if act else None
    if not hdate or len(hdate) < 8:
        raise ValueError("Holiday date (YYYY-MM-DD) is required.")
    if not title or len(title) > 120:
        raise ValueError("Holiday title is required (max 120 characters).")
    if cat not in ("HOLIDAY", "VACATION", "EXAM", "EVENT", "OBSERVANCE"):
        raise ValueError("Invalid holiday category.")
    cur = conn.execute(
        """INSERT INTO erp_school_holidays (session_id, holiday_date, title, title_as, category, notes)
           VALUES (?,?,?,?,?,?)""",
        (session_id, hdate, title, title_as, cat, notes),
    )
    row = dict(conn.execute("SELECT * FROM erp_school_holidays WHERE id=?", (cur.lastrowid,)).fetchone())
    ef.log_audit(
        conn, user=actor_user, module_code="school_setup", action="HOLIDAY_CREATE",
        entity_type="erp_school_holidays", entity_id=str(cur.lastrowid),
        summary=f"Added {cat}: {title} on {hdate}", after=row, ip=ip,
    )
    return row


def delete_holiday(conn: sqlite3.Connection, hid: int, actor_user: dict, ip: str = "") -> dict:
    ensure_master_schema(conn)
    prev = conn.execute("SELECT * FROM erp_school_holidays WHERE id=?", (int(hid),)).fetchone()
    if not prev:
        raise LookupError("Holiday record not found.")
    conn.execute("DELETE FROM erp_school_holidays WHERE id=?", (int(hid),))
    ef.log_audit(
        conn, user=actor_user, module_code="school_setup", action="HOLIDAY_DELETE",
        entity_type="erp_school_holidays", entity_id=str(hid),
        summary=f"Deleted holiday {prev['title']} ({prev['holiday_date']})",
        before=dict(prev), ip=ip,
    )
    return {"ok": True}
