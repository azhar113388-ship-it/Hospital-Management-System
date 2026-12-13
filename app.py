"""Hospital Management System (Streamlit)."""
import hmac
import html
import json
import sqlite3
from datetime import datetime, time
from zoneinfo import ZoneInfo

import streamlit as st

import database as db

st.set_page_config(page_title="Hospital Management", page_icon="🏥", layout="wide")

DEPARTMENTS = ["General Medicine", "Cardiology", "Pediatrics", "Gynecology", "Orthopedics",
               "Dermatology", "Neurology", "ENT", "Surgery", "Emergency"]
WARDS = ["General", "Private", "ICU", "Maternity", "Emergency"]
BLOOD = ["Unknown", "A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]
GENDERS = ["Female", "Male", "Other"]

CSS = """
<style>
.hero {background:linear-gradient(135deg,#14233D,#1F4E8C); border-bottom:4px solid #D8B46A;
       border-radius:1rem; padding:1.3rem 1.8rem; margin-bottom:1rem;}
.hero h1 {color:#FFFDF7; font-family:Georgia,serif; font-size:1.75rem; margin:0; padding:0;}
.hero p {color:#E3E9F4; margin:.3rem 0 0;}
[data-testid="stMetric"] {background:#FFFFFF; border:1px solid #E5DFD0;
       border-top:4px solid #D8B46A; border-radius:.8rem; padding:1rem;
       box-shadow:0 4px 14px rgba(20,35,61,.07);}
</style>
"""


# ---------- Helpers ----------
def secret(name, default=""):
    try:
        return st.secrets.get(name, default)
    except FileNotFoundError:
        return default


def today():
    return datetime.now(ZoneInfo(secret("APP_TIMEZONE", "Asia/Karachi"))).date()


def hero(title, subtitle):
    st.html(f'<div class="hero"><h1>{html.escape(title)}</h1><p>{html.escape(subtitle)}</p></div>')


def table(rows, empty="No records yet."):
    if rows:
        st.dataframe(rows, hide_index=True, width="stretch")
    else:
        st.info(empty)


def pick(label, rows, text, key=None):
    by_id = {r["id"]: r for r in rows}
    chosen = st.selectbox(label, list(by_id), format_func=lambda i: text(by_id[i]), key=key)
    return by_id[chosen]


def patient_text(p):
    return f"#{p['id']} {p['name']} ({p['phone']})"


def patients_list():
    return db.query("SELECT * FROM patients ORDER BY name")


def active_doctors():
    return db.query("SELECT * FROM doctors WHERE active=1 ORDER BY name")


def done(message, form=None):
    """Shows a success message and clears the given form."""
    if form:
        st.session_state["v_" + form] = st.session_state.get("v_" + form, 0) + 1
    st.session_state["flash"] = message
    st.rerun()


def form_key(name):
    return f"{name}_{st.session_state.get('v_' + name, 0)}"


def is_admin():
    return st.session_state.get("role") == "Admin"


# ---------- Login ----------
def login():
    if "role" in st.session_state:
        return
    _, middle, _ = st.columns([1, 2, 1])
    with middle:
        hero("🏥 Hospital Management", "Please sign in to continue.")
        passwords = {"Admin": str(secret("ADMIN_PASSWORD")),
                     "Staff": str(secret("STAFF_PASSWORD"))}
        if not passwords["Admin"]:
            st.error("ADMIN_PASSWORD is not set. Add it in Streamlit Secrets (see README).")
            st.stop()
        with st.form("login"):
            role = st.selectbox("Sign in as", ["Admin", "Staff"])
            entered = st.text_input("Password", type="password")
            if st.form_submit_button("Sign in", type="primary", width="stretch"):
                expected = passwords[role]
                if expected and hmac.compare_digest(entered.encode(), expected.encode()):
                    st.session_state["role"] = role
                    st.rerun()
                st.error("Wrong password.")
    st.stop()


# ---------- Pages ----------
def dashboard():
    hero("Dashboard", f"Hospital overview for {today():%A, %d %B %Y}")
    n = lambda sql, p=(): db.query(sql, p)[0]["n"]
    beds = n("SELECT COUNT(*) n FROM beds")
    admitted = n("SELECT COUNT(*) n FROM admissions WHERE discharged IS NULL")
    c = st.columns(3)
    c[0].metric("Patients", n("SELECT COUNT(*) n FROM patients"))
    c[1].metric("Active doctors", n("SELECT COUNT(*) n FROM doctors WHERE active=1"))
    c[2].metric("Today's appointments", n(
        "SELECT COUNT(*) n FROM appointments WHERE date=? AND status!='Cancelled'",
        (today().isoformat(),)))
    c = st.columns(3)
    c[0].metric("Admitted patients", admitted)
    c[1].metric("Free beds", beds - admitted)
    c[2].metric("Unpaid bills", "Rs {:,}".format(
        n("SELECT COALESCE(SUM(amount),0) n FROM bills WHERE status='Unpaid'")))
    st.subheader("Low medicine stock (10 or fewer)")
    table(db.query("SELECT name, stock FROM medicines WHERE stock<=10 ORDER BY stock"),
          "No medicines are low on stock.")


def patient_form(p):
    name = st.text_input("Full name *", p.get("name", ""), max_chars=60)
    c1, c2, c3 = st.columns(3)
    age = c1.number_input("Age", 0, 130, p.get("age", 30))
    gender = c2.selectbox("Gender", GENDERS, index=GENDERS.index(p["gender"]) if p else 0)
    blood = c3.selectbox("Blood group", BLOOD, index=BLOOD.index(p["blood_group"]) if p else 0)
    phone = st.text_input("Phone *", p.get("phone", ""), max_chars=20)
    address = st.text_input("Address", p.get("address", ""), max_chars=150)
    return (name.strip(), int(age), gender, phone.strip(), blood, address.strip())


def valid_patient(values):
    digits = values[3].replace(" ", "").replace("-", "").removeprefix("+")
    if len(values[0]) < 3:
        st.error("Enter the patient's full name.")
    elif not (digits.isdigit() and 10 <= len(digits) <= 15):
        st.error("Enter a valid phone number (10 to 15 digits).")
    else:
        return True
    return False


def patients():
    hero("Patients", "Register, search and update patient records.")
    rows = patients_list()
    t_list, t_add, t_edit = st.tabs(["All patients", "Register", "Edit"])
    with t_list:
        term = st.text_input("Search by name or phone").strip().lower()
        table([r for r in rows if term in r["name"].lower() or term in r["phone"]])
    with t_add:
        with st.form(form_key("patient")):
            values = patient_form({})
            if st.form_submit_button("Register patient", type="primary") and valid_patient(values):
                db.execute("""INSERT INTO patients (name,age,gender,phone,blood_group,address)
                              VALUES (?,?,?,?,?,?)""", values)
                done("Patient registered.", "patient")
    with t_edit:
        if not rows:
            st.info("Register a patient first.")
            return
        p = pick("Patient", rows, patient_text, "edit_patient")
        with st.form(f"edit_{p['id']}"):
            values = patient_form(p)
            if st.form_submit_button("Save changes", type="primary") and valid_patient(values):
                db.execute("""UPDATE patients SET name=?,age=?,gender=?,phone=?,
                              blood_group=?,address=? WHERE id=?""", (*values, p["id"]))
                done("Patient updated.")


def doctors():
    hero("Doctors", "Medical staff by department.")
    if is_admin():
        with st.form(form_key("doctor")):
            c1, c2, c3 = st.columns(3)
            name = c1.text_input("Doctor name *", max_chars=60).strip()
            dept = c2.selectbox("Department", DEPARTMENTS)
            phone = c3.text_input("Phone", max_chars=20).strip()
            if st.form_submit_button("Add doctor", type="primary"):
                if len(name) < 3:
                    st.error("Enter the doctor's name.")
                else:
                    db.execute("INSERT INTO doctors (name,department,phone) VALUES (?,?,?)",
                               (name, dept, phone))
                    done("Doctor added.", "doctor")
    rows = db.query("SELECT * FROM doctors ORDER BY department, name")
    table([{**r, "active": "Yes" if r["active"] else "No"} for r in rows])
    if rows and is_admin():
        d = pick("Change status", rows,
                 lambda r: f"{r['name']} ({'Active' if r['active'] else 'Inactive'})")
        if st.button("Deactivate" if d["active"] else "Activate"):
            db.execute("UPDATE doctors SET active=? WHERE id=?", (0 if d["active"] else 1, d["id"]))
            done("Doctor status changed.")


def appointments():
    hero("Appointments", "Book and track outpatient visits.")
    people, docs = patients_list(), active_doctors()
    if not people or not docs:
        st.warning("Add at least one patient and one active doctor first.")
    else:
        with st.form(form_key("appt")):
            p = pick("Patient", people, patient_text)
            d = pick("Doctor", docs, lambda r: f"{r['name']} - {r['department']}")
            c1, c2 = st.columns(2)
            day = c1.date_input("Date", today(), min_value=today())
            slot = c2.time_input("Time", time(10, 0), step=900)
            if st.form_submit_button("Book appointment", type="primary"):
                try:
                    db.execute("""INSERT INTO appointments (patient_id,doctor_id,date,time)
                                  VALUES (?,?,?,?)""",
                               (p["id"], d["id"], day.isoformat(), slot.strftime("%H:%M")))
                except sqlite3.IntegrityError:
                    st.error("This doctor is already booked at that time.")
                else:
                    done("Appointment booked.", "appt")
    rows = db.query("""SELECT a.id, a.date, a.time, p.name AS patient, d.name AS doctor, a.status
        FROM appointments a JOIN patients p ON p.id=a.patient_id
        JOIN doctors d ON d.id=a.doctor_id ORDER BY a.date DESC, a.time DESC""")
    table(rows)
    open_rows = [r for r in rows if r["status"] == "Scheduled"]
    if open_rows:
        a = pick("Update appointment", open_rows,
                 lambda r: f"#{r['id']} {r['date']} {r['time']} {r['patient']}")
        c1, c2 = st.columns(2)
        for column, label, status in ((c1, "Mark completed", "Completed"),
                                      (c2, "Cancel appointment", "Cancelled")):
            if column.button(label, width="stretch"):
                db.execute("UPDATE appointments SET status=? WHERE id=?", (status, a["id"]))
                done("Appointment updated.")


def admissions():
    hero("Admissions & Beds", "Admit and discharge patients. Bed bills are automatic.")
    current = db.query("""SELECT a.id, p.name AS patient, b.label AS bed, b.ward,
        d.name AS doctor, a.admitted, a.reason FROM admissions a
        JOIN patients p ON p.id=a.patient_id JOIN beds b ON b.id=a.bed_id
        JOIN doctors d ON d.id=a.doctor_id WHERE a.discharged IS NULL ORDER BY b.label""")
    t_now, t_admit, t_beds = st.tabs(["Current patients", "Admit", "Beds"])
    with t_now:
        table(current, "No patients are admitted.")
        if current:
            a = pick("Discharge patient", current, lambda r: f"{r['patient']} - {r['bed']}")
            sure = st.checkbox("Confirm discharge", key=f"sure_{a['id']}")
            if st.button("Discharge and create bill", type="primary", disabled=not sure):
                try:
                    amount = db.discharge(a["id"], today().isoformat())
                except db.RuleError as error:
                    st.error(str(error))
                else:
                    done(f"Discharged. Bed bill: Rs {amount:,}")
    with t_admit:
        people = db.query("""SELECT * FROM patients WHERE id NOT IN
            (SELECT patient_id FROM admissions WHERE discharged IS NULL) ORDER BY name""")
        free = db.query("""SELECT * FROM beds WHERE id NOT IN
            (SELECT bed_id FROM admissions WHERE discharged IS NULL) ORDER BY label""")
        docs = active_doctors()
        if not (people and free and docs):
            st.warning("You need a patient who is not admitted, a free bed and an active doctor.")
        else:
            with st.form(form_key("admit")):
                p = pick("Patient", people, patient_text)
                b = pick("Bed", free,
                         lambda r: f"{r['label']} - {r['ward']} (Rs {r['daily_rate']:,}/day)")
                d = pick("Doctor", docs, lambda r: f"{r['name']} - {r['department']}")
                reason = st.text_input("Reason", max_chars=150).strip()
                if st.form_submit_button("Admit patient", type="primary"):
                    try:
                        db.execute("""INSERT INTO admissions
                            (patient_id,bed_id,doctor_id,admitted,reason) VALUES (?,?,?,?,?)""",
                            (p["id"], b["id"], d["id"], today().isoformat(), reason))
                    except sqlite3.IntegrityError:
                        st.error("That bed or patient was just taken. Please try again.")
                    else:
                        done("Patient admitted.", "admit")
    with t_beds:
        if is_admin():
            with st.form(form_key("bed")):
                c1, c2, c3 = st.columns(3)
                label = c1.text_input("Bed number *", placeholder="G-101", max_chars=15).strip().upper()
                ward = c2.selectbox("Ward", WARDS)
                rate = c3.number_input("Daily rate (Rs)", 1, 1000000, 2000, step=500)
                if st.form_submit_button("Add bed", type="primary"):
                    if not label:
                        st.error("Enter a bed number.")
                    else:
                        try:
                            db.execute("INSERT INTO beds (label,ward,daily_rate) VALUES (?,?,?)",
                                       (label, ward, int(rate)))
                        except sqlite3.IntegrityError:
                            st.error("This bed number already exists.")
                        else:
                            done("Bed added.", "bed")
        table(db.query("""SELECT label AS bed, ward, daily_rate, CASE WHEN id IN
            (SELECT bed_id FROM admissions WHERE discharged IS NULL)
            THEN 'Occupied' ELSE 'Free' END AS status FROM beds ORDER BY label"""))


def pharmacy():
    hero("Pharmacy", "Medicine stock and dispensing.")
    meds = db.query("SELECT * FROM medicines ORDER BY name")
    t_stock, t_give, t_add = st.tabs(["Stock", "Dispense", "Add / Restock"])
    with t_stock:
        table(meds, "No medicines added yet.")
    with t_give:
        people = patients_list()
        available = [m for m in meds if m["stock"] > 0]
        if not people or not available:
            st.info("You need a patient and a medicine in stock.")
        else:
            with st.form(form_key("give")):
                p = pick("Patient", people, patient_text)
                m = pick("Medicine", available,
                         lambda r: f"{r['name']} - Rs {r['price']:,} ({r['stock']} left)")
                qty = st.number_input("Quantity", 1, 10000, 1)
                if st.form_submit_button("Dispense and bill", type="primary"):
                    try:
                        amount = db.dispense(m["id"], p["id"], int(qty), today().isoformat())
                    except db.RuleError as error:
                        st.error(str(error))
                    else:
                        done(f"Dispensed. Bill: Rs {amount:,}", "give")
    with t_add:
        with st.form(form_key("med")):
            name = st.text_input("Medicine name *", max_chars=60).strip()
            price = st.number_input("Price per unit (Rs)", 1, 1000000, 10)
            qty = st.number_input("Quantity to add", 1, 100000, 100)
            st.caption("If the medicine exists, stock is added and the price is updated.")
            if st.form_submit_button("Save", type="primary"):
                if not name:
                    st.error("Enter the medicine name.")
                else:
                    db.execute("""INSERT INTO medicines (name,price,stock) VALUES (?,?,?)
                        ON CONFLICT(name) DO UPDATE SET price=excluded.price,
                        stock=stock+excluded.stock""", (name, int(price), int(qty)))
                    done("Stock saved.", "med")


def billing():
    hero("Billing", "Charges, payments and receipts.")
    people = patients_list()
    if not people:
        st.info("Register a patient first.")
        return
    with st.form(form_key("bill")):
        p = pick("Patient", people, patient_text)
        text = st.text_input("Description *", placeholder="Consultation fee", max_chars=100).strip()
        amount = st.number_input("Amount (Rs)", 0, 10000000, 0, step=100)
        if st.form_submit_button("Create bill", type="primary"):
            if not text or amount <= 0:
                st.error("Enter a description and an amount above 0.")
            else:
                db.execute("INSERT INTO bills (patient_id,date,description,amount) VALUES (?,?,?,?)",
                           (p["id"], today().isoformat(), text, int(amount)))
                done("Bill created.", "bill")
    rows = db.query("""SELECT b.id, b.date, p.name AS patient, b.description, b.amount, b.status
        FROM bills b JOIN patients p ON p.id=b.patient_id ORDER BY b.id DESC""")
    table(rows)
    if rows:
        b = pick("Select a bill", rows,
                 lambda r: f"#{r['id']} {r['patient']} - Rs {r['amount']:,} ({r['status']})")
        c1, c2 = st.columns(2)
        if c1.button("Mark as paid", disabled=b["status"] == "Paid", width="stretch"):
            db.execute("UPDATE bills SET status='Paid' WHERE id=?", (b["id"],))
            done("Payment recorded.")
        receipt = "\n".join(["HOSPITAL RECEIPT", f"Bill: #{b['id']}", f"Date: {b['date']}",
                             f"Patient: {b['patient']}", f"Item: {b['description']}",
                             f"Amount: Rs {b['amount']:,}", f"Status: {b['status']}"])
        c2.download_button("Download receipt", receipt, f"receipt_{b['id']}.txt", width="stretch")


def backup():
    hero("Backup & Restore", "Keep a safe copy of your hospital data.")
    st.download_button("Download backup", json.dumps(db.export_all(), indent=2),
                       f"hospital_backup_{today()}.json", "application/json", type="primary")
    file = st.file_uploader("Restore from a backup file", type="json")
    sure = st.checkbox("Yes, replace all current data")
    if st.button("Restore", disabled=not (file and sure)):
        try:
            db.restore(json.loads(file.getvalue()))
        except (ValueError, db.RuleError) as error:
            st.error(f"Restore failed: {error}")
        else:
            done("Data restored.")


# ---------- Main ----------
def main():
    st.html(CSS)
    login()
    db.init_db()
    pages = {"Dashboard": dashboard, "Patients": patients, "Doctors": doctors,
             "Appointments": appointments, "Admissions & Beds": admissions,
             "Pharmacy": pharmacy, "Billing": billing}
    if is_admin():
        pages["Backup"] = backup
    st.sidebar.title("🏥 City Care")
    st.sidebar.caption(f"Signed in as {st.session_state['role']}")
    choice = st.sidebar.radio("Menu", list(pages))
    if st.sidebar.button("Sign out", width="stretch"):
        st.session_state.clear()
        st.rerun()
    if "flash" in st.session_state:
        st.success(st.session_state.pop("flash"))
    pages[choice]()


main()
