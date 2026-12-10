# Attendance Tracker and Internal Marks Management System

A full-stack, responsive web application built with **Django**, **MySQL**, **HTML5**, **CSS3**, **JavaScript**, and **Chart.js** for engineering colleges to manage student attendance, calculate subject-wise and overall attendance percentages, display weekly attendance graphs, configure assessment rules, and publish internal marks across **Student**, **Staff (Class Incharge & Subject Handler)**, and **Administrator** portals.

---

## Key Features

- **Role-Based Authentication & Portal Selection**: Modern 3-portal login landing page (**Admin Login**, **Staff Login**, **Student Login**) supporting username or registered email login, show/hide password toggle, Django PBKDF2 password hashing, and strict server-side RBAC enforcement.
- **Student Module**:
  - Read-only Student Profile & registered subjects.
  - Attendance Dashboard with Overall %, Total Conducted, Attended, Absent, configurable threshold status badges (Green / Light Orange / Soft Red), automatic Low-Attendance warnings, Chart.js Weekly Attendance Bar/Line chart, Overall Doughnut chart, and subject-filterable daily attendance history.
  - Separate **Internal Marks** tab with dynamically generated assessment columns, maximum marks, weighted contributions, published-only visibility, and Pending indicators for unpublished assessments.
- **Staff Module**:
  - **Class Incharge Dashboard**: Restricted to assigned classes; displays class attendance summary, student attendance table with search/subject/low-attendance filters, daily attendance summary, and CSV export.
  - **Attendance Management**: Interactive Present/Absent toggle pills, "Mark All Present / Absent" quick actions, duplicate session & record prevention, session correction with audit trail.
  - **Subject Handler Dashboard & Internal Marks Entry**: Restricted to assigned subjects and student classes; bulk or individual mark entry with numeric & max-marks validation, **Preview & Publish** workflow, and immutable `MarkChangeHistory` audit log (with authorization + reason required to modify already-published marks).
- **Admin Module**:
  - Live KPI dashboard with Chart.js department statistics and attendance breakdown.
  - Complete CRUD for **Students** (with CSV Import & Export, activate/deactivate, subject enrollment), **Staff**, **Departments**, **Classes** (with one-click Auto-Enroll Subjects), and **Subjects & Configurable Assessments** (Weighted Percentage, Direct Sum, Scaled Sum, Missing-Mark Policy, Rounding Rules, mathematical consistency checks).
  - Dedicated **Assign Class Incharge** (with conflict prevention) and **Assign Subject Handler** pages.
  - **All Records** centralized inspection view, **Audit Logs**, **College Settings**, and **Reports & CSV Exports**.

---

## Project Structure

```text
atndtrker/
├── manage.py
├── requirements.txt
├── .env.example
├── README.md
├── config/                  # Django settings (MySQL via env vars), root URLs, WSGI/ASGI
├── accounts/                # Custom User model, Email/Username auth backend, RBAC decorators
├── academics/               # Department, AcademicClass, Subject, CollegeSettings, AuditLog, Admin views
├── students/                # StudentProfile, StudentSubjectEnrollment, Student portal views
├── staff/                   # StaffProfile, ClassInchargeAssignment, SubjectHandlerAssignment, Staff views
├── attendance/              # AttendanceSession, AttendanceRecord, calculation services, logging views
├── assessments/             # Assessment, InternalMark, MarkChangeHistory, calculation services, marks views
├── reports/                 # Admin & Staff analytical reports + CSV exports
├── templates/               # Shared base layout + role-specific Django templates
└── static/
    ├── css/style.css        # Gentle pastel palette + editorial dashboard responsive CSS
    └── js/
        ├── main.js          # Password toggle, mobile drawer, attendance toggles, confirmations
        └── attendance_charts.js  # Chart.js weekly bar/line & doughnut visualisations
```

---

## Setup Instructions (Windows / VS Code / MySQL Workbench)

### 1. Create the MySQL Database
Open **MySQL Workbench** (or MySQL CLI) and run:

```sql
CREATE DATABASE attendance_tracker_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;
```

### 2. Create & Activate a Python Virtual Environment
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```
*(If `python` opens the Microsoft Store on Windows, use the full path to your installed Python executable, e.g., `& "$env:LOCALAPPDATA\Programs\Python\Python315\python.exe" -m venv venv`.)*

### 3. Configure Environment Variables
Copy `.env.example` to `.env` and fill in your local MySQL credentials:

```powershell
Copy-Item .env.example .env
```

Edit `.env`:
```env
DJANGO_SECRET_KEY=replace-with-a-strong-random-secret-key
DJANGO_DEBUG=True
DJANGO_ALLOWED_HOSTS=127.0.0.1,localhost

DB_ENGINE=mysql.connector.django
DB_NAME=attendance_tracker_db
DB_USER=root
DB_PASSWORD=your_mysql_root_password
DB_HOST=127.0.0.1
DB_PORT=3306

INITIAL_ADMIN_USERNAME=admin
INITIAL_ADMIN_EMAIL=admin@college.edu
INITIAL_ADMIN_PASSWORD=ChangeMe@12345
```
> **Security Note:** `.env` is ignored by `.gitignore`. Never commit real database passwords or secret keys to GitHub.

### 4. Apply Migrations to MySQL
```powershell
python manage.py makemigrations
python manage.py migrate
```

### 5. Create Initial Administrator & Optional Sample Data
To create only the initial administrator safely from `.env`:
```powershell
python manage.py setup_initial_admin
```

To populate complete engineering college sample data (departments, classes, subjects, staff, students, weekly attendance, and internal marks):
```powershell
python manage.py seed_sample_data
```

**Sample Demo Credentials (created by `seed_sample_data`):**
| Role | Username | Email | Password | Notes |
|---|---|---|---|---|
| **Admin** | `admin` | `admin@college.edu` | `Admin@12345` | Full college access |
| **Staff (Dual)** | `staff_ananya` | `ananya.sharma@college.edu` | `Staff@12345` | Class Incharge (CSE Y2-A) + Subject Handler (CS301) |
| **Staff (SH)** | `staff_vikram` | `vikram.rao@college.edu` | `Staff@12345` | Subject Handler (CS302 & CS303) |
| **Student** | `student_aarav` | `aarav@college.edu` | `Student@12345` | Satisfactory attendance + published & pending marks |
| **Student** | `student_kabir` | `kabir@college.edu` | `Student@12345` | Low attendance warning example (<75%) |

### 6. Run the Development Server
```powershell
python manage.py runserver
```
Open **http://127.0.0.1:8000/** in your browser.

---

## Running Automated Tests

To run the full test suite against MySQL (requires MySQL user to have `CREATE DATABASE` permission for Django's test database):
```powershell
python manage.py test
```

To run the test suite offline without connecting to MySQL:
```powershell
$env:USE_SQLITE_FOR_TESTS="1"; python manage.py test
```
