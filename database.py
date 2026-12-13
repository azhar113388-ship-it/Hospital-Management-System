"""SQLite database and hospital business rules."""
import sqlite3
from contextlib import contextmanager
from datetime import date

DB_PATH = "hospital.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS patients (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, age INTEGER NOT NULL,
    gender TEXT NOT NULL, phone TEXT NOT NULL, blood_group TEXT, address TEXT);
CREATE TABLE IF NOT EXISTS doctors (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, department TEXT NOT NULL,
    phone TEXT, active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS appointments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL REFERENCES patients(id),
    doctor_id INTEGER NOT NULL REFERENCES doctors(id),
    date TEXT NOT NULL, time TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'Scheduled');
CREATE UNIQUE INDEX IF NOT EXISTS one_per_slot
    ON appointments(doctor_id, date, time) WHERE status != 'Cancelled';
CREATE TABLE IF NOT EXISTS beds (
    id INTEGER PRIMARY KEY AUTOINCREMENT, label TEXT NOT NULL UNIQUE,
    ward TEXT NOT NULL, daily_rate INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS admissions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL REFERENCES patients(id),
    bed_id INTEGER NOT NULL REFERENCES beds(id),
    doctor_id INTEGER NOT NULL REFERENCES doctors(id),
    admitted TEXT NOT NULL, discharged TEXT, reason TEXT);
-- One bed holds one patient, and one patient holds one bed.
CREATE UNIQUE INDEX IF NOT EXISTS one_patient_per_bed
    ON admissions(bed_id) WHERE discharged IS NULL;
CREATE UNIQUE INDEX IF NOT EXISTS one_bed_per_patient
    ON admissions(patient_id) WHERE discharged IS NULL;
CREATE TABLE IF NOT EXISTS medicines (
    id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    price INTEGER NOT NULL, stock INTEGER NOT NULL CHECK (stock >= 0));
CREATE TABLE IF NOT EXISTS bills (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL REFERENCES patients(id),
    date TEXT NOT NULL, description TEXT NOT NULL, amount INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'Unpaid');
"""

# Parent tables first, so restore keeps foreign keys valid.
TABLES = ["patients", "doctors", "beds", "medicines", "appointments", "admissions", "bills"]


class RuleError(Exception):
    """A message that is safe to show to the user."""


@contextmanager
def connect():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        with conn:  # commit on success, roll back on any error
            yield conn
    finally:
        conn.close()


def init_db():
    with connect() as conn:
        conn.executescript(SCHEMA)


def query(sql, params=()):
    with connect() as conn:
        return [dict(row) for row in conn.execute(sql, params)]


def execute(sql, params=()):
    with connect() as conn:
        return conn.execute(sql, params).rowcount


def discharge(admission_id, day):
    """Frees the bed and creates the bed bill in one step. Returns the amount."""
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            """SELECT a.*, b.label, b.daily_rate FROM admissions a
               JOIN beds b ON b.id=a.bed_id
               WHERE a.id=? AND a.discharged IS NULL""", (admission_id,)).fetchone()
        if not row:
            raise RuleError("This patient is already discharged.")
        days = max(1, (date.fromisoformat(day) - date.fromisoformat(row["admitted"])).days)
        amount = days * row["daily_rate"]
        conn.execute("UPDATE admissions SET discharged=? WHERE id=?", (day, admission_id))
        conn.execute("INSERT INTO bills (patient_id,date,description,amount) VALUES (?,?,?,?)",
                     (row["patient_id"], day, f"Bed {row['label']}, {days} day(s)", amount))
    return amount


def dispense(medicine_id, patient_id, quantity, day):
    """Reduces stock and creates the medicine bill in one step."""
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        med = conn.execute("SELECT * FROM medicines WHERE id=?", (medicine_id,)).fetchone()
        if not med or quantity < 1 or med["stock"] < quantity:
            raise RuleError("Not enough stock for this quantity.")
        conn.execute("UPDATE medicines SET stock=stock-? WHERE id=?", (quantity, medicine_id))
        conn.execute("INSERT INTO bills (patient_id,date,description,amount) VALUES (?,?,?,?)",
                     (patient_id, day, f"{med['name']} x {quantity}", med["price"] * quantity))
    return med["price"] * quantity


def export_all():
    return {table: query(f"SELECT * FROM {table}") for table in TABLES}


def restore(data):
    """Replaces all data. If anything is wrong, the old data stays."""
    if not isinstance(data, dict) or not all(isinstance(data.get(t), list) for t in TABLES):
        raise RuleError("This is not a backup file from this app.")
    try:
        with connect() as conn:
            for table in reversed(TABLES):
                conn.execute(f"DELETE FROM {table}")
            for table in TABLES:
                cols = [c["name"] for c in conn.execute(f"PRAGMA table_info({table})")]
                sql = (f"INSERT INTO {table} ({','.join(cols)}) "
                       f"VALUES ({','.join('?' * len(cols))})")
                for row in data[table]:
                    if not isinstance(row, dict) or set(row) != set(cols):
                        raise RuleError(f"The '{table}' data is damaged.")
                    conn.execute(sql, [row[c] for c in cols])
    except sqlite3.Error:
        raise RuleError("The backup file contains invalid data.")
