# Shopora

**Shopora** is a modular desktop retail, staff management, and accounting application for Windows with a right-to-left (RTL) interface. It is distributed both as a **Windows installer (Releases)** for end users and as **source code** for developers.

---

## Key Features

- **First-Run Setup Wizard:** Configure store details and create the main administrator account on initial launch.
- **Role-Based Access Control (RBAC):**
  - **Main Admin (`main_admin`):** Manage users directly, review/approve/reject hiring, deletion, resignation, and reactivation requests, resolve password resets, and configure store settings.
  - **Department Manager (`department_manager`):** View department staff and submit/forward hiring, deletion, reactivation, and password reset requests to the main admin.
  - **Staff (`staff`):** Access daily store operations and submit/track resignation requests with role separation enforced.
- **Authentication & Password Lifecycle:** Supports temporary passwords (`must_change_password`) with a password change dialog on sign-in to transition to a permanent password.
- **Store Operations:**
  - **POS Checkout:** Record sales and issue invoices.
  - **Inventory Management:** Manage products and stock levels.
  - **Accounting:** Track and manage store financial records.
- **Safe Windows Data Persistence:** Stores the SQLite database in `%LOCALAPPDATA%\Shopora` to avoid write permission errors under `Program Files` and preserve data across updates.

---

## Tech Stack

- **Desktop UI:** Python & PySide6 (Qt for Python) with RTL layout support
- **Backend / API Layer:** FastAPI & Pydantic
- **Database & ORM:** SQLite, SQLAlchemy, and Alembic
- **Packaging & Installer:** PyInstaller and Inno Setup 6

---

## Installation (Windows Installer)

1. Go to **[Releases](../../releases)** in this repository.
2. Download the latest Windows installer (such as `Shopora-Setup-1.0.1.exe`).
3. Run the installer (English wizard with optional Start Menu folder and Desktop shortcut tasks).
4. Launch **Shopora** and complete the initial store setup.

> **Data Directory:** Application data and `shopora.db` are stored automatically under `%LOCALAPPDATA%\Shopora`.

---

## Running from Source

### Prerequisites
- Windows 10 / 11
- Python **3.11+**

### Setup & Run

```powershell
git clone [https://github.com/kourosh13911712/Shopora.git](https://github.com/kourosh13911712/Shopora.git)
cd Shopora

python -m venv .venv
.\.venv\Scripts\Activate.ps1

pip install -r requirements.txt

$env:PYTHONPATH="."
python src\shopora\main.py```

```

---

## Project Structure

```text
Shopora/
├── assets/                  # Application and installer icons (shopora.ico)
├── alembic/                 # Database migration scripts
├── src/
│   └── shopora/
│       ├── main.py          # Application entry point
│       ├── core/            # Configuration, paths, and security
│       ├── db/              # SQLAlchemy models, session, and schema helpers
│       ├── api/             # FastAPI layer
│       └── modules/         # Feature modules (Modular Monolith)
│           ├── setup/       # Initial setup wizard
│           ├── auth_users/  # Users, role-aware dashboard, and request workflows
│           ├── store/       # Store settings and activity logs
│           ├── pos/         # Point of sale
│           ├── inventory/   # Products and inventory
│           └── accounting/  # Accounting
├── installer.iss            # Inno Setup installer script
└── requirements.txt         # Python dependencies
```

---

## Release Notes

### v1.0.1
- **Database Permissions Fix:** Moved database and data storage from the installation folder to `%LOCALAPPDATA%\Shopora` to prevent `[WinError 5] Access is denied` errors under `Program Files`.
- **Dashboard & Compilation Fixes:** Fixed syntax/indentation issues in `dashboard_view.py` and verified module compilation.
- **Password & Role Flow:** Enabled automatic password change dialog for temporary passwords (`must_change_password`) and removed password recovery UI from staff view.
- **Installer & Branding:** Added custom `assets\shopora.ico` icon, English installer wizard, and optional Start Menu folder selection.

### v1.0.0
- Initial release with setup wizard, role-based user and request workflows, POS, inventory, and accounting modules.

---

## Contributing

Issues and pull requests are welcome. Please open an issue if you encounter a bug or have a feature suggestion.