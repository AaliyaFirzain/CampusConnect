# CampusConnect – Smart College Event & Student Management System

CampusConnect is a web-based application developed to simplify college event and student management. It provides a centralized platform for managing student information, college clubs, campus events, and event registrations.

The application is built using Python Flask, MySQL, HTML, CSS, and JavaScript.

## Project Overview

The purpose of CampusConnect is to organize college-related information and activities through a single application. It provides role-based access for administrators and organizers and supports the management of campus events and clubs.

## Technologies Used

| Component | Technology |
|---|---|
| Backend | Python |
| Web Framework | Flask |
| Database | MySQL |
| Frontend | HTML5 |
| Styling | CSS3 |
| Client-side Functionality | JavaScript |
| Password Hashing | Werkzeug |

## Features

### Authentication
- User login and logout.
- Session-based authentication.
- Role-based access for administrators and organizers.
- Password hashing.

### Admin Dashboard
- Overview of students, clubs, events, and registrations.
- Access to club and event reports.
- Management of college-related records.

### Club Management
- View and manage college clubs.
- Maintain club information.
- Manage club membership.

### Event Management
- Create and manage college events.
- Associate events with clubs and organizers.
- View upcoming events.
- Set event capacity.
- Validate event information.

### Student and Registration Management
- Maintain student information.
- Manage event registrations.
- Track registration information and status.

## Project Structure

```text
CampusConnect/
│
├── database/
│   └── schema.sql
│
├── routes/
│   ├── __init__.py
│   ├── admin.py
│   ├── auth.py
│   ├── clubs.py
│   ├── events.py
│   ├── registrations.py
│   └── students.py
│
├── static/
│   ├── css/
│   │   └── style.css
│   └── js/
│       ├── admin.js
│       ├── api.js
│       ├── clubs.js
│       ├── events.js
│       └── login.js
│
├── templates/
│   ├── login.html
│   └── admin_dashboard.html
│
├── tests/
│   └── test_backend.py
│
├── app.py
├── auth.py
├── config.py
├── db.py
├── requirements.txt
├── .gitignore
└── README.md
```

## Installation and Setup

### Prerequisites
- Python
- MySQL Server
- Web browser

### 1. Download the Project

Download the project source code from this repository and extract it.

### 2. Create a Virtual Environment

```bash
python -m venv venv
```

Activate it on Windows PowerShell:

```powershell
.\venv\Scripts\Activate.ps1
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure the Database

- Start MySQL Server.
- Create the required database.
- Execute the SQL statements in `database/schema.sql`.
- Configure the database connection in a local `.env` file.

Do not upload database credentials or private environment variables.

### 5. Run the Application

```bash
python app.py
```

Open the application in your browser:

```text
http://127.0.0.1:5000
```

## Database

The application uses MySQL to manage the following entities:

- Users
- Students
- Clubs
- Events
- Registrations
- Club Members

The database schema is provided in the `database` directory.

## Project Objective

CampusConnect aims to simplify the management of college activities by bringing student, club, and event-related information into one centralized application.

## Developed By

**Aaliya Firzain**  
B.E. – Computer Science and Engineering  
BMS Institute of Technology & Management

---

*CampusConnect – Smart College Event & Student Management System.*
