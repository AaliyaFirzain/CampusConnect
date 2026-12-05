# CampusConnect – Smart College Event & Student Management System

CampusConnect is a web-based college event and student management system designed to simplify student administration, club management, event organization, and event registrations.

Built using **Python Flask, MySQL, HTML, CSS, and JavaScript**, the application provides role-based access for administrators, organizers, and students.

## Features

- **Admin Dashboard:** View dashboard statistics and manage students, clubs, and events.
- **Student Management:** Create, view, update, and manage student records.
- **Club Management:** Manage college clubs and their memberships.
- **Event Management:** Create, update, view, and delete college events.
- **Event Registrations:** Handle student registrations and registration statuses.
- **Role-Based Access:** Separate permissions for administrators, organizers, and students.
- **Secure Authentication:** Password hashing and signed session cookies.
- **CSRF Protection:** Protect state-changing authenticated requests.
- **Dashboard Reports:** View event and club reports.

## Technology Stack

| Component | Technology |
|---|---|
| Backend | Python, Flask |
| Database | MySQL 8 |
| Frontend | HTML, CSS, JavaScript |
| Authentication | Flask sessions, Werkzeug password hashing |
| Security | CSRF protection, role-based authorization |
| Testing | Python unittest, MySQL integration tests |

## Project Structure

```text
CampusConnect/
├── database/
│   └── schema.sql
├── routes/
│   ├── __init__.py
│   ├── admin.py
│   ├── auth.py
│   ├── clubs.py
│   ├── events.py
│   ├── registrations.py
│   └── students.py
├── static/
│   ├── css/
│   │   └── style.css
│   └── js/
│       ├── admin.js
│       ├── api.js
│       ├── clubs.js
│       ├── events.js
│       └── login.js
├── templates/
│   ├── admin_dashboard.html
│   └── login.html
├── tests/
│   └── test_backend.py
├── app.py
├── auth.py
├── config.py
├── db.py
├── .gitignore
├── README.md
└── requirements.txt
```

## Prerequisites

- Python 3.10 or later
- MySQL Server 8
- Git
- A modern web browser

## Installation and Setup

### 1. Clone the repository

```bash
git clone https://github.com/AaliyaFirzain/CampusConnect.git
cd CampusConnect
```

### 2. Create a virtual environment

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

Create a `.env` file in the project root.

Configure the following variables:

```env
SECRET_KEY=your_random_secret_key
FLASK_DEBUG=1

DB_HOST=localhost
DB_PORT=3306
DB_USER=your_mysql_username
DB_PASSWORD=your_mysql_password
DB_NAME=campusconnect
```

**Important:** Replace the placeholder values with your own local configuration. Never commit `.env` or actual credentials to GitHub.

For local HTTP development, use `FLASK_DEBUG=1`. For HTTPS deployment, use production settings and secure cookies.

### 5. Create the database

Run the SQL script in MySQL:

```sql
SOURCE database/schema.sql;
```

The script creates the `campusconnect` database and its six tables:

- Users
- Students
- Clubs
- Events
- Registrations
- Club_Members

### 6. Create the first administrator or organizer

```bash
flask --app app create-user
```

Follow the prompts to create an account.

There is no public registration for administrator or organizer accounts. Students are created through the administrator functionality.

### 7. Run the application

```bash
python app.py
```

Open the application:

```text
http://127.0.0.1:5000/
```

Health check:

```text
http://127.0.0.1:5000/health
```

The health endpoint checks the MySQL database connection.

## Authentication and Security

- Passwords are stored using secure password hashing.
- Authentication uses signed HTTP-only session cookies.
- Role-based authorization protects restricted operations.
- CSRF tokens are required for authenticated state-changing requests.
- SQL queries use parameterized statements.
- Database transactions and rollback protect data consistency.
- Sensitive configuration is stored in environment variables.
- Password hashes and database credentials are not exposed in API responses.

## User Roles

| Feature | Admin | Organizer | Student |
|---|---|---|---|
| Manage students | Yes | No | Own profile |
| Manage clubs | Yes | No | View clubs |
| Manage events | Yes | Own events | No |
| Event registrations | Manage all | Own event rosters | Register for events |
| Dashboard and reports | Yes | No | No |

## API Overview

| Module | Endpoints |
|---|---|
| Authentication | `/api/auth/login`, `/api/auth/logout`, `/api/auth/me` |
| Students | `/api/students` |
| Clubs | `/api/clubs` |
| Memberships | `/api/clubs/<club_id>/members` |
| Events | `/api/events` |
| Registrations | `/api/registrations` |
| Admin Dashboard | `/api/admin/dashboard` |
| Reports | `/api/admin/reports/events`, `/api/admin/reports/clubs` |

All application routes except the public health/status endpoints and login require authentication.

## Testing

The project includes automated MySQL integration tests.

Create or choose an empty test database whose name contains `test`.

```powershell
$env:CAMPUSCONNECT_TEST_DB = "campusconnect_test"
.\venv\Scripts\python.exe -m unittest tests.test_backend -v
```

The test suite uses MySQL and refuses to run against the main `campusconnect` database. It creates and cleans test data only in the designated test database.

## Database Design

The database uses six related tables with primary keys, foreign keys, unique constraints, and validation checks to maintain data integrity.

## Project Goal

CampusConnect aims to simplify college event coordination and student administration through a centralized web-based management platform.

## Author

**Aaliya Firzain**

GitHub: [@AaliyaFirzain](https://github.com/AaliyaFirzain)

---

*Developed as a college DBMS project.*
