# Hospital Management System

Python, Streamlit and SQLite. No paid service or API key is needed.

## Requirements
- Python 3.10 or newer (only for running on your own computer)
- `streamlit` 1.50 or newer, and `tzdata` (listed in `requirements.txt`)
- Free GitHub and Streamlit Community Cloud accounts
- Secret `ADMIN_PASSWORD` (required) and `STAFF_PASSWORD` (optional)

## Features
| Module | What it does |
|---|---|
| Dashboard | Patients, doctors, appointments, beds, unpaid bills, low stock |
| Patients | Register, search, edit |
| Doctors | Departments, activate or deactivate (Admin) |
| Appointments | Book, complete, cancel. No double booking |
| Admissions & Beds | Admit, discharge, automatic bed bill (minimum 1 day) |
| Pharmacy | Stock, restock, dispense with automatic bill |
| Billing | Charges, payments, receipts |
| Backup | Download and restore all data (Admin) |

## Files
`app.py` (screens), `database.py` (data and rules), `requirements.txt`,
`.streamlit/config.toml` (colour theme), `.gitignore`.

## Upload to GitHub
1. Create a new repository, for example `hospital-management-system`.
2. Extract the ZIP. Choose **Add file > Upload files** and drag in everything
   inside the folder, including `.streamlit`. Commit.
3. If `.streamlit/config.toml` is missing, choose **Add file > Create new file**,
   name it `.streamlit/config.toml`, paste the content and commit.
   (On a Mac, press Cmd+Shift+. to see hidden files.)

## Deploy on Streamlit
1. Sign in at share.streamlit.io with GitHub.
2. **Create app**, choose the repository, branch `main`, file `app.py`.
3. In **Advanced settings > Secrets** paste:

```toml
ADMIN_PASSWORD = "choose-a-strong-password"
STAFF_PASSWORD = "another-password"
```
4. **Deploy**.

## First-time setup (sign in as Admin)
1. **Doctors**: add your doctors.
2. **Admissions & Beds > Beds**: add beds.
3. **Pharmacy > Add / Restock**: add medicines.
4. **Patients > Register**: add patients.

## Run on your computer (optional)
Put the secrets in `.streamlit/secrets.toml`, then:
```
pip install -r requirements.txt
streamlit run app.py
```

## Important
- Streamlit Cloud can erase the SQLite file when the app restarts. Download
  backups often, or connect a hosted database.
- Meant for learning and demonstration. Real patient data needs individual
  accounts, encryption, audit logs and legal compliance.
