"""School Management, Academic Session Management & Student Excel Import (.xlsx/.csv)."""
import csv
import io
import re
import sqlite3
import xml.etree.ElementTree as ET
import zipfile

from xlsx_writer import Workbook

SCHOOL_PROFILE_KEYS = {
    "school_name": "FULESWARI GIRLS HS SCHOOL",
    "school_code": "FGHS-SIV",
    "udise_code": "18160100101",
    "board_affiliation": "ASSEB (Division-I & Division-II), Assam",
    "school_address": "Sivasagar, Assam",
    "school_phone": "",
    "school_email": "",
    "principal_name": "Principal",
    "school_motto": "Learn · Grow · Succeed",
}


def ensure_admin_schema(conn: sqlite3.Connection):
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS academic_sessions (
        id INTEGER PRIMARY KEY,
        session_name TEXT NOT NULL UNIQUE COLLATE NOCASE,
        start_date TEXT NOT NULL DEFAULT '2026-04-01',
        end_date TEXT NOT NULL DEFAULT '2027-03-31',
        is_active INTEGER NOT NULL DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'ARCHIVED')),
        notes TEXT DEFAULT '',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS students (
        id INTEGER PRIMARY KEY,
        session_id INTEGER REFERENCES academic_sessions(id) ON DELETE SET NULL,
        section_id INTEGER NOT NULL REFERENCES sections(id) ON DELETE CASCADE,
        roll_no TEXT NOT NULL,
        student_name TEXT NOT NULL,
        gender TEXT DEFAULT 'Female',
        guardian_name TEXT DEFAULT '',
        phone TEXT DEFAULT '',
        email TEXT DEFAULT '',
        elective_name TEXT DEFAULT '',
        status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'INACTIVE')),
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(session_id, section_id, roll_no)
    );
    """)
    for k, v in SCHOOL_PROFILE_KEYS.items():
        conn.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?,?)", (k, v))
    if conn.execute("SELECT COUNT(*) FROM academic_sessions").fetchone()[0] == 0:
        conn.execute(
            "INSERT INTO academic_sessions (session_name, start_date, end_date, is_active, status, notes) "
            "VALUES ('2026-2027', '2026-04-01', '2027-03-31', 1, 'ACTIVE', 'Default active academic session')"
        )


# --------------------------------------------------------------------------- 1. School Management
def get_school_profile(conn: sqlite3.Connection) -> dict:
    ensure_admin_schema(conn)
    out = dict(SCHOOL_PROFILE_KEYS)
    for r in conn.execute("SELECT key, value FROM settings").fetchall():
        if r["key"] in out:
            out[r["key"]] = r["value"]
    return out


def update_school_profile(conn: sqlite3.Connection, body: dict) -> dict:
    ensure_admin_schema(conn)
    for k in SCHOOL_PROFILE_KEYS:
        if k in body and body[k] is not None:
            val = str(body[k]).strip()
            if k == "school_name" and not val:
                raise ValueError("School name cannot be empty.")
            conn.execute(
                "INSERT INTO settings (key, value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (k, val),
            )
    return get_school_profile(conn)


# --------------------------------------------------------------------------- 2. Academic Session Management
def list_sessions(conn: sqlite3.Connection) -> list:
    ensure_admin_schema(conn)
    return [
        dict(r) for r in conn.execute(
            """SELECT s.*,
                      (SELECT COUNT(*) FROM students st WHERE st.session_id=s.id) AS student_count
               FROM academic_sessions s ORDER BY s.is_active DESC, s.id DESC"""
        ).fetchall()
    ]


def get_active_session(conn: sqlite3.Connection) -> dict:
    ensure_admin_schema(conn)
    r = conn.execute("SELECT * FROM academic_sessions WHERE is_active=1 ORDER BY id DESC LIMIT 1").fetchone()
    if not r:
        r = conn.execute("SELECT * FROM academic_sessions ORDER BY id DESC LIMIT 1").fetchone()
    return dict(r) if r else None


def create_session(conn: sqlite3.Connection, body: dict) -> dict:
    ensure_admin_schema(conn)
    name = str(body.get("session_name") or "").strip()
    if not name:
        raise ValueError("Session name is required (e.g. 2027-2028).")
    sd = str(body.get("start_date") or "2026-04-01").strip()
    ed = str(body.get("end_date") or "2027-03-31").strip()
    notes = str(body.get("notes") or "").strip()
    make_active = bool(body.get("is_active"))
    if make_active:
        conn.execute("UPDATE academic_sessions SET is_active=0")
    cur = conn.execute(
        "INSERT INTO academic_sessions (session_name, start_date, end_date, is_active, status, notes) VALUES (?,?,?,?, 'ACTIVE', ?)",
        (name, sd, ed, 1 if make_active else 0, notes),
    )
    return dict(conn.execute("SELECT * FROM academic_sessions WHERE id=?", (cur.lastrowid,)).fetchone())


def activate_session(conn: sqlite3.Connection, sid: int) -> dict:
    ensure_admin_schema(conn)
    row = conn.execute("SELECT * FROM academic_sessions WHERE id=?", (int(sid),)).fetchone()
    if not row:
        raise LookupError("Academic session not found.")
    conn.execute("UPDATE academic_sessions SET is_active=0")
    conn.execute("UPDATE academic_sessions SET is_active=1, status='ACTIVE' WHERE id=?", (int(sid),))
    return dict(conn.execute("SELECT * FROM academic_sessions WHERE id=?", (int(sid),)).fetchone())


def archive_session(conn: sqlite3.Connection, sid: int) -> dict:
    ensure_admin_schema(conn)
    row = conn.execute("SELECT * FROM academic_sessions WHERE id=?", (int(sid),)).fetchone()
    if not row:
        raise LookupError("Academic session not found.")
    if row["is_active"]:
        raise ValueError("Cannot archive the currently active session. Activate another session first.")
    conn.execute("UPDATE academic_sessions SET status='ARCHIVED' WHERE id=?", (int(sid),))
    return dict(conn.execute("SELECT * FROM academic_sessions WHERE id=?", (int(sid),)).fetchone())


# --------------------------------------------------------------------------- 3. Student Excel (.xlsx) & CSV Import
def _col_idx(ref: str) -> int:
    letters = "".join(ch for ch in ref if ch.isalpha()).upper()
    idx = 0
    for ch in letters:
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return max(0, idx - 1)


def _read_xlsx_rows(raw_bytes: bytes) -> list:
    with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
        shared = []
        if "xl/sharedStrings.xml" in zf.namelist():
            root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in root:
                txt = "".join(t.text or "" for t in si.iter() if t.tag.endswith("}t") or t.tag == "t")
                shared.append(txt)
        sheet_names = sorted(n for n in zf.namelist() if re.match(r"xl/worksheets/sheet\d+\.xml$", n))
        if not sheet_names:
            raise ValueError("No worksheet found inside .xlsx file.")
        sroot = ET.fromstring(zf.read(sheet_names[0]))
        table = []
        for row_el in sroot.iter():
            if not (row_el.tag.endswith("}row") or row_el.tag == "row"):
                continue
            row_vals = {}
            for cell in row_el:
                if not (cell.tag.endswith("}c") or cell.tag == "c"):
                    continue
                ref = cell.attrib.get("r", "A1")
                cidx = _col_idx(ref)
                ctype = cell.attrib.get("t", "")
                val = ""
                if ctype == "inlineStr":
                    val = "".join(t.text or "" for t in cell.iter() if t.tag.endswith("}t") or t.tag == "t")
                else:
                    v_el = next((ch for ch in cell if ch.tag.endswith("}v") or ch.tag == "v"), None)
                    if v_el is not None and v_el.text is not None:
                        if ctype == "s":
                            si_i = int(v_el.text)
                            val = shared[si_i] if 0 <= si_i < len(shared) else ""
                        else:
                            val = v_el.text
                row_vals[cidx] = str(val).strip()
            if row_vals:
                max_c = max(row_vals.keys())
                row_list = [row_vals.get(i, "") for i in range(max_c + 1)]
                if any(x.strip() for x in row_list):
                    table.append(row_list)
        return table


def _read_csv_rows(raw_bytes: bytes) -> list:
    txt = raw_bytes.decode("utf-8-sig", errors="replace")
    return [[c.strip() for c in r] for r in csv.reader(io.StringIO(txt)) if any(c.strip() for c in r)]


def _norm_header(h: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", (h or "").strip().lower()).strip("_")


def parse_and_import_students(conn: sqlite3.Connection, raw_bytes: bytes, filename: str,
                              session_id=None, default_section_id=None, commit: bool = False) -> dict:
    ensure_admin_schema(conn)
    if not session_id:
        act = get_active_session(conn)
        session_id = act["id"] if act else None

    fn = (filename or "").lower()
    if fn.endswith(".xlsx"):
        table = _read_xlsx_rows(raw_bytes)
    elif fn.endswith(".csv"):
        table = _read_csv_rows(raw_bytes)
    else:
        raise ValueError("Unsupported file format. Please upload an .xlsx or .csv file.")

    if len(table) < 2:
        raise ValueError("Spreadsheet must contain a header row and at least one student row.")

    headers = [_norm_header(h) for h in table[0]]
    col_map = {}
    aliases = {
        "roll_no": {"roll_no", "roll", "roll_number", "rollno"},
        "student_name": {"student_name", "name", "name_of_student", "full_name"},
        "class_name": {"class", "class_name", "cls"},
        "section_name": {"section", "section_name", "sec"},
        "gender": {"gender", "sex"},
        "guardian_name": {"guardian", "guardian_name", "father_name", "parent_name"},
        "phone": {"phone", "mobile", "mobile_no", "contact"},
        "email": {"email", "email_id"},
        "elective_name": {"elective", "elective_name", "optional", "stream"},
    }
    for idx, h in enumerate(headers):
        for target, keys in aliases.items():
            if h in keys and target not in col_map:
                col_map[target] = idx

    if "student_name" not in col_map or "roll_no" not in col_map:
        raise ValueError("Missing required columns: 'Roll No' and 'Student Name' must be present in the header row.")

    # Lookup map for (class_name_lower, section_name_lower) -> section_id
    sec_lookup = {}
    sec_by_id = {}
    for r in conn.execute(
        "SELECT s.id, s.name AS sname, cl.name AS cname FROM sections s JOIN classes cl ON cl.id=s.class_id"
    ).fetchall():
        sec_lookup[(r["cname"].strip().lower(), r["sname"].strip().lower())] = r["id"]
        sec_by_id[r["id"]] = f"{r['cname']} - {r['sname']}"

    existing_keys = {
        (r["section_id"], str(r["roll_no"]).strip().lower())
        for r in conn.execute("SELECT section_id, roll_no FROM students WHERE session_id=?", (session_id,)).fetchall()
    }
    seen_file = set()
    valid_rows, invalid_rows, duplicate_rows = [], [], []

    for r_idx, row in enumerate(table[1:], start=2):
        def val(key):
            i = col_map.get(key)
            return row[i].strip() if i is not None and i < len(row) else ""

        roll = val("roll_no")
        if roll.endswith(".0") and roll[:-2].isdigit():
            roll = roll[:-2]
        name = val("student_name")
        cname = val("class_name")
        sname = val("section_name")

        sid = None
        if cname and sname:
            sid = sec_lookup.get((cname.lower(), sname.lower()))
        elif default_section_id:
            sid = int(default_section_id)

        if not roll or not name:
            invalid_rows.append({"row": r_idx, "roll_no": roll, "student_name": name, "reason": "Missing Roll No or Student Name"})
            continue
        if not sid or sid not in sec_by_id:
            invalid_rows.append({"row": r_idx, "roll_no": roll, "student_name": name, "reason": f"Unknown Class/Section ({cname} - {sname})"})
            continue

        dup_key = (sid, roll.lower())
        if dup_key in seen_file:
            duplicate_rows.append({"row": r_idx, "roll_no": roll, "student_name": name, "section": sec_by_id[sid], "reason": "Duplicate Roll No in uploaded file"})
            continue
        seen_file.add(dup_key)

        rec = {
            "row": r_idx,
            "session_id": session_id,
            "section_id": sid,
            "section_label": sec_by_id[sid],
            "roll_no": roll,
            "student_name": name,
            "gender": val("gender") or "Female",
            "guardian_name": val("guardian_name"),
            "phone": val("phone"),
            "email": val("email"),
            "elective_name": val("elective_name"),
            "already_in_db": dup_key in existing_keys,
        }
        valid_rows.append(rec)

    imported, updated = 0, 0
    if commit and valid_rows:
        for r in valid_rows:
            if r["already_in_db"]:
                conn.execute(
                    """UPDATE students SET student_name=?, gender=?, guardian_name=?, phone=?, email=?, elective_name=?
                       WHERE session_id=? AND section_id=? AND roll_no=?""",
                    (r["student_name"], r["gender"], r["guardian_name"], r["phone"], r["email"], r["elective_name"],
                     r["session_id"], r["section_id"], r["roll_no"]),
                )
                updated += 1
            else:
                conn.execute(
                    """INSERT INTO students (session_id, section_id, roll_no, student_name, gender, guardian_name, phone, email, elective_name)
                       VALUES (?,?,?,?,?,?,?,?,?)""",
                    (r["session_id"], r["section_id"], r["roll_no"], r["student_name"], r["gender"],
                     r["guardian_name"], r["phone"], r["email"], r["elective_name"]),
                )
                imported += 1
        conn.commit()

    return {
        "committed": commit,
        "session_id": session_id,
        "total_rows": len(table) - 1,
        "valid_count": len(valid_rows),
        "invalid_count": len(invalid_rows),
        "duplicate_count": len(duplicate_rows),
        "imported": imported,
        "updated": updated,
        "valid_rows": valid_rows[:200],
        "invalid_rows": invalid_rows,
        "duplicate_rows": duplicate_rows,
    }


def build_student_template_xlsx(conn: sqlite3.Connection) -> bytes:
    wb = Workbook()
    ws = wb.add_sheet("Students")
    st_h = wb.style(bold=True, color="FFFFFF", fill="1E3A8A", border=True, h="center")
    st_c = wb.style(border=True)
    cols = ["Roll No", "Student Name", "Class", "Section", "Gender", "Guardian Name", "Phone", "Email", "Elective"]
    for ci, h in enumerate(cols, start=1):
        ws.set(1, ci, h, st_h)
        ws.widths[ci] = 18
    sec = conn.execute("SELECT cl.name AS cname, s.name AS sname FROM sections s JOIN classes cl ON cl.id=s.class_id ORDER BY cl.id, s.name LIMIT 1").fetchone()
    cname = sec["cname"] if sec else "Class IX"
    sname = sec["sname"] if sec else "A"
    sample = ["1", "Ankita Sharma", cname, sname, "Female", "Ramesh Sharma", "9876543210", "ankita@school.edu.in", "Geography"]
    for ci, v in enumerate(sample, start=1):
        ws.set(2, ci, v, st_c)
    return wb.to_bytes()
