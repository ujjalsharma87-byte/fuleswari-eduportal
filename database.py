"""Dual-backend database layer (SQLite default + Supabase Postgres when DATABASE_URL is set)."""
import hashlib
import hmac
import os
import secrets
import sqlite3

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("TT_DB", os.path.join(BASE_DIR, "data", "school.db"))
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()

# PgIntegrityError / PgOperationalError / PgDatabaseError inherit from sqlite3.*,
# so these tuples catch both SQLite and Postgres compat errors without circular imports.
INTEGRITY_ERRORS = (sqlite3.IntegrityError,)
OPERATIONAL_ERRORS = (sqlite3.OperationalError,)
DB_ERRORS = (sqlite3.Error,)

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS teachers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT,
    phone TEXT,
    department TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN (
        'super_admin','principal','academic','office','teacher',
        'pm_poshan','librarian','student','parent','auditor'
    )),
    full_name TEXT NOT NULL,
    teacher_id INTEGER UNIQUE REFERENCES teachers(id) ON DELETE CASCADE,
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS password_resets (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    otp_hash TEXT NOT NULL,
    reset_token_hash TEXT UNIQUE,
    attempts INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 5,
    expires_at INTEGER NOT NULL,
    verified_at INTEGER,
    used_at INTEGER,
    request_ip TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS classes (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    description TEXT
);
CREATE TABLE IF NOT EXISTS sections (
    id INTEGER PRIMARY KEY,
    class_id INTEGER NOT NULL REFERENCES classes(id) ON DELETE CASCADE,
    name TEXT NOT NULL COLLATE NOCASE,
    stream TEXT,
    room TEXT,
    UNIQUE (class_id, name)
);
CREATE TABLE IF NOT EXISTS subjects (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    code TEXT NOT NULL COLLATE NOCASE,
    color TEXT NOT NULL DEFAULT '#6366f1',
    subject_type TEXT NOT NULL DEFAULT 'Core',
    applicable_classes TEXT NOT NULL DEFAULT 'All Classes',
    UNIQUE (code, subject_type)
);
CREATE TABLE IF NOT EXISTS assignments (
    id INTEGER PRIMARY KEY,
    teacher_id INTEGER NOT NULL REFERENCES teachers(id) ON DELETE CASCADE,
    subject_id INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
    section_id INTEGER NOT NULL REFERENCES sections(id) ON DELETE CASCADE,
    periods_per_week INTEGER NOT NULL DEFAULT 5 CHECK (periods_per_week BETWEEN 1 AND 48),
    UNIQUE (subject_id, section_id)
);
CREATE TABLE IF NOT EXISTS timetable (
    id INTEGER PRIMARY KEY,
    section_id INTEGER NOT NULL REFERENCES sections(id) ON DELETE CASCADE,
    day INTEGER NOT NULL CHECK (day BETWEEN 0 AND 5),
    period INTEGER NOT NULL CHECK (period BETWEEN 1 AND 8),
    assignment_id INTEGER NOT NULL REFERENCES assignments(id) ON DELETE CASCADE,
    teacher_id INTEGER NOT NULL REFERENCES teachers(id) ON DELETE CASCADE,
    UNIQUE (section_id, day, period, assignment_id)
);
CREATE TABLE IF NOT EXISTS game_scores (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    difficulty TEXT NOT NULL CHECK (difficulty IN ('easy','medium','hard')),
    moves INTEGER NOT NULL,
    seconds INTEGER NOT NULL,
    score INTEGER NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_tt_assignment ON timetable(assignment_id);
CREATE INDEX IF NOT EXISTS idx_scores ON game_scores(difficulty, score DESC);
"""

PBKDF2_ITERATIONS = 200_000


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iters, salt_hex, hash_hex = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), int(iters))
        return hmac.compare_digest(digest.hex(), hash_hex)
    except (ValueError, TypeError):
        return False


def _active_database_url() -> str:
    return (os.environ.get("DATABASE_URL", "") or DATABASE_URL).strip()


def is_postgres(conn=None) -> bool:
    """Return True when the given connection (or active configuration) uses Postgres."""
    if conn is not None:
        return bool(getattr(conn, "is_postgres", False))
    dsn = _active_database_url().lower()
    return dsn.startswith("postgres://") or dsn.startswith("postgresql://")


def bind_rls_context(conn, user) -> None:
    """Bind transaction-local RLS user/role claims on Postgres connections (no-op on SQLite)."""
    if is_postgres(conn):
        from erp import pg_compat
        pg_compat.bind_rls_context(conn, user)


def connect():
    """Return a Postgres pooled connection when DATABASE_URL is set, otherwise SQLite."""
    dsn = _active_database_url()
    if dsn.lower().startswith(("postgres://", "postgresql://")):
        from erp import pg_compat
        return pg_compat.connect(dsn)
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    conn.execute("PRAGMA synchronous = NORMAL")
    return conn


def init_db(reset: bool = False, seed_demo: bool = False) -> None:
    if is_postgres():
        conn = connect()
        try:
            conn.executescript(SCHEMA)
            conn.execute(
                "INSERT OR IGNORE INTO settings (key, value) VALUES ('school_name', 'Fuleswari Girls’ HS School, Sivasagar')"
            )
            if seed_demo and conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
                seed(conn)
            conn.commit()
        finally:
            conn.close()
        return

    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    if reset and os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    conn = connect()
    try:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript(SCHEMA)
        conn.execute(
            "INSERT OR IGNORE INTO settings (key, value) VALUES ('school_name', 'Fuleswari Girls’ HS School, Sivasagar')"
        )
        if seed_demo and conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            seed(conn)
        conn.commit()
    finally:
        conn.close()


# --------------------------------------------------------------------------- sample data
SUBJECTS = [
    ("English", "ENG", "#6366f1"),
    ("Physics", "PHY", "#0ea5e9"),
    ("Chemistry", "CHE", "#14b8a6"),
    ("Mathematics", "MAT", "#f59e0b"),
    ("Biology", "BIO", "#22c55e"),
    ("Computer Science", "CS", "#8b5cf6"),
    ("Accountancy", "ACC", "#ef4444"),
    ("Business Studies", "BST", "#ec4899"),
    ("Economics", "ECO", "#f97316"),
    ("History", "HIS", "#a16207"),
    ("Political Science", "POL", "#0891b2"),
    ("Geography", "GEO", "#65a30d"),
    ("Physical Education", "PE", "#e11d48"),
]

# name, email, phone, department, username
TEACHERS = [
    ("Anita Sharma", "anita.sharma@greenvalley.edu", "98300 11001", "Languages", "anita"),
    ("Rajesh Kumar", "rajesh.kumar@greenvalley.edu", "98300 11002", "Languages", "rajesh"),
    ("Dr. Suresh Iyer", "suresh.iyer@greenvalley.edu", "98300 11003", "Science", "suresh"),
    ("Meera Nair", "meera.nair@greenvalley.edu", "98300 11004", "Science", "meera"),
    ("Vikram Singh", "vikram.singh@greenvalley.edu", "98300 11005", "Mathematics", "vikram"),
    ("Priya Das", "priya.das@greenvalley.edu", "98300 11006", "Computer Science", "priya"),
    ("Kavita Rao", "kavita.rao@greenvalley.edu", "98300 11007", "Science", "kavita"),
    ("Arjun Mehta", "arjun.mehta@greenvalley.edu", "98300 11008", "Commerce", "arjun"),
    ("Neha Gupta", "neha.gupta@greenvalley.edu", "98300 11009", "Commerce", "neha"),
    ("Sanjay Verma", "sanjay.verma@greenvalley.edu", "98300 11010", "Commerce", "sanjay"),
    ("Ritu Banerjee", "ritu.banerjee@greenvalley.edu", "98300 11011", "Humanities", "ritu"),
    ("Deepa Menon", "deepa.menon@greenvalley.edu", "98300 11012", "Humanities", "deepa"),
    ("Amit Joshi", "amit.joshi@greenvalley.edu", "98300 11013", "Humanities", "amit"),
    ("Farhan Ali", "farhan.ali@greenvalley.edu", "98300 11014", "Humanities", "farhan"),
    ("Rohit Yadav", "rohit.yadav@greenvalley.edu", "98300 11015", "Sports", "rohit"),
]

CLASSES = [("Class XI", "Higher Secondary - First Year"), ("Class XII", "Higher Secondary - Final Year")]
SECTIONS = [("A", "Science", "Room 101"), ("B", "Commerce", "Room 102"), ("C", "Arts", "Room 103")]

# stream -> list of (subject code, teacher username for XI, teacher username for XII, periods/week)
CURRICULUM = {
    "Science": [("ENG", "anita", "rajesh", 6), ("PHY", "suresh", "suresh", 7), ("CHE", "meera", "meera", 7),
                ("MAT", "vikram", "vikram", 7), ("BIO", "kavita", "kavita", 5), ("CS", "priya", "priya", 5),
                ("PE", "rohit", "rohit", 3)],
    "Commerce": [("ENG", "anita", "rajesh", 6), ("ACC", "arjun", "arjun", 7), ("BST", "neha", "neha", 7),
                 ("ECO", "sanjay", "sanjay", 7), ("MAT", "vikram", "priya", 6), ("PE", "rohit", "rohit", 3)],
    "Arts": [("ENG", "anita", "rajesh", 6), ("HIS", "deepa", "deepa", 7), ("POL", "amit", "amit", 7),
             ("GEO", "farhan", "farhan", 6), ("ECO", "ritu", "ritu", 6), ("PE", "rohit", "rohit", 3)],
}


def seed(conn: sqlite3.Connection) -> None:
    import scheduler

    staff = [
        ("principal", "principal123", "principal", "Dr. Kalpana Bose"),
        ("academic", "academic123", "academic", "Mr. Debashis Roy"),
        ("office", "office123", "office", "Ms. Sunita Paul"),
    ]
    for username, pw, role, name in staff:
        conn.execute("INSERT INTO users (username, password_hash, role, full_name) VALUES (?,?,?,?)",
                     (username, hash_password(pw), role, name))

    subject_ids = {}
    for name, code, color in SUBJECTS:
        cur = conn.execute("INSERT INTO subjects (name, code, color) VALUES (?,?,?)", (name, code, color))
        subject_ids[code] = cur.lastrowid

    teacher_ids = {}
    teacher_pw = hash_password("teacher123")
    for name, email, phone, dept, username in TEACHERS:
        cur = conn.execute("INSERT INTO teachers (name, email, phone, department) VALUES (?,?,?,?)",
                           (name, email, phone, dept))
        teacher_ids[username] = cur.lastrowid
        conn.execute("INSERT INTO users (username, password_hash, role, full_name, teacher_id) VALUES (?,?,?,?,?)",
                     (username, teacher_pw, "teacher", name, cur.lastrowid))

    for ci, (cname, desc) in enumerate(CLASSES):
        class_id = conn.execute("INSERT INTO classes (name, description) VALUES (?,?)", (cname, desc)).lastrowid
        for sname, stream, room in SECTIONS:
            room_no = room if ci == 0 else room.replace("10", "20")
            section_id = conn.execute("INSERT INTO sections (class_id, name, stream, room) VALUES (?,?,?,?)",
                                      (class_id, sname, stream, room_no)).lastrowid
            for code, t_xi, t_xii, ppw in CURRICULUM[stream]:
                teacher = t_xi if ci == 0 else t_xii
                conn.execute("INSERT INTO assignments (teacher_id, subject_id, section_id, periods_per_week) "
                             "VALUES (?,?,?,?)", (teacher_ids[teacher], subject_ids[code], section_id, ppw))

    section_ids = [r[0] for r in conn.execute("SELECT id FROM sections")]
    scheduler.generate(conn, section_ids, seed=2026)

    # a few demo puzzle scores so the leaderboard is not empty
    demo = [("anita", "easy", 28, 34), ("vikram", "easy", 22, 25), ("priya", "medium", 140, 150),
            ("suresh", "medium", 118, 131), ("meera", "hard", 420, 510)]
    for username, diff, moves, secs in demo:
        uid = conn.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone()[0]
        conn.execute("INSERT INTO game_scores (user_id, difficulty, moves, seconds, score) VALUES (?,?,?,?,?)",
                     (uid, diff, moves, secs, compute_score(diff, moves, secs)))


GAME_RULES = {
    "easy": {"base": 1000, "move": 8, "sec": 5},
    "medium": {"base": 3000, "move": 6, "sec": 4},
    "hard": {"base": 6000, "move": 5, "sec": 3},
}


def compute_score(difficulty: str, moves: int, seconds: int) -> int:
    r = GAME_RULES[difficulty]
    return int(max(r["base"] * 0.1, r["base"] - moves * r["move"] - seconds * r["sec"]))
