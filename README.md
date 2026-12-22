# CampusConnect

CampusConnect is a college event and student management API. The backend is Python Flask with MySQL 8. The frontend is not implemented yet.

Accounts use signed cookie sessions. Privileged roles are stored in MySQL and loaded on every protected request. State-changing requests from a signed-in user require a CSRF token.

## Project structure

```text
CampusConnect/
├── database/
│   └── schema.sql
├── routes/
│   ├── admin.py
│   ├── auth.py
│   ├── clubs.py
│   ├── events.py
│   ├── registrations.py
│   └── students.py
├── tests/
│   └── test_backend.py
├── app.py
├── auth.py
├── config.py
├── db.py
├── requirements.txt
├── .env
├── .gitignore
└── README.md
```

## Prerequisites

- Python 3.10+
- MySQL Server 8 with the `campusconnect` database created from `database/schema.sql`

The schema has six tables: `Users`, `Students`, `Clubs`, `Events`, `Registrations`, and `Club_Members`. Do not edit `database/schema.sql` for application changes.

## Setup

1. Create and activate a virtual environment:

   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   ```

2. Install dependencies:

   ```powershell
   pip install -r requirements.txt
   ```

3. Copy the required settings into `.env` in the project root. The file is ignored by git.

   - `SECRET_KEY`: random string of at least 16 characters
   - `FLASK_DEBUG`: `1` for local HTTP development, `0` otherwise
   - `DB_HOST`: MySQL host
   - `DB_PORT`: MySQL port, usually `3306`
   - `DB_USER`: MySQL username
   - `DB_PASSWORD`: MySQL password
   - `DB_NAME`: `campusconnect`

   When `FLASK_DEBUG` is off, the session cookie is marked `Secure`. Browsers send that cookie only over HTTPS. Local HTTP development needs `FLASK_DEBUG=1`, or an explicit `SESSION_COOKIE_SECURE=0` in the environment. Leave the secure default in place for any HTTPS deployment.

4. Create the database by applying `database/schema.sql` in MySQL. The script creates `campusconnect` if it is missing and then creates the six tables.

5. Create the first admin or organizer from the project directory. There is no public registration for these roles.

   ```powershell
   flask --app app create-user
   ```

   The command prompts for name, email, role (`admin` or `organizer`), and password. Students are created later by an admin through the API.

6. Start the development server:

   ```powershell
   python app.py
   ```

7. Check the service:

   - `GET http://127.0.0.1:5000/` returns the application status
   - `GET http://127.0.0.1:5000/health` runs `SELECT 1` against MySQL

## Authentication and roles

`POST /api/auth/login` accepts `email` and `password`. A successful login sets an HttpOnly session cookie and returns the user plus `csrf_token`. Send that token on later `POST`, `PUT`, `PATCH`, and `DELETE` requests in the `X-CSRF-Token` header. Login is the only state-changing route that does not require the header.

`GET /api/auth/me` returns the current user and CSRF token. For a student it also returns department, year, phone, and roll number. `POST /api/auth/logout` clears the session and requires the CSRF token when a session exists.

`Users.role` is `admin`, `organizer`, or `student`. The API reads the role from MySQL for every protected request. `Club_Members.role` (`Member` or `Coordinator`) is membership data and does not grant extra API access.

| Action | Admin | Organizer | Student |
|---|---|---|---|
| List and manage students | Yes | No | Own profile only. Self-update allows `name` and `phone`. |
| Manage clubs and memberships | Yes | No | Can view clubs, not member rosters |
| Create, update, and delete events | Any event. `organizer_id` must be an organizer. | Own events only. The owner id comes from the session. | No |
| View an event's registration roster | Yes | Own events only | No |
| Register a student for an event | Any student. Status may be `Pending` or `Confirmed`. | No | Self only. Status is `Confirmed`. |
| Change registration status | Any status | Any status on own events | Own registration, `Cancelled` only |
| Delete a registration | `Pending` or `Cancelled` | Same, for own events | Same, for own registration |
| Dashboard and reports | Yes | No | No |

Only `Confirmed` registrations count toward `max_participants`. A confirmed registration must be cancelled before it can be deleted. Registering again after cancellation reactivates that row instead of inserting a duplicate. Deleting a student or an event is rejected while registrations still reference it.

## API summary

All application routes except `GET /`, `GET /health`, and `POST /api/auth/login` require a signed-in user.

- Auth: `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me`
- Students: `GET/POST /api/students`, `GET/PUT/DELETE /api/students/<user_id>`
- Clubs: `GET/POST /api/clubs`, `GET/PUT/DELETE /api/clubs/<club_id>`
- Memberships: `POST /api/clubs/<club_id>/members`, `PATCH/DELETE /api/clubs/<club_id>/members/<student_id>`
- Events: `GET/POST /api/events`, `GET/PUT/DELETE /api/events/<event_id>`
- Event filters: `club_id` and `upcoming=true`
- Student filters: `department` and `year`
- Registrations: `GET/POST /api/registrations`, `GET/PATCH/DELETE /api/registrations/<registration_id>`
- Registration filters: `student_id`, `event_id`, and `status`, scoped by the caller's role
- Admin: `GET /api/admin/dashboard`, `GET /api/admin/reports/events`, `GET /api/admin/reports/clubs`

Passwords are stored as hashes. Responses do not include `password_hash` or database credentials. Duplicate emails, roll numbers, club names, and student-event pairs return 409.

## Tests

The automated tests use MySQL through the same connection settings as the app, except the database name. They refuse to run against `campusconnect`.

Create or choose an empty database name that contains `test`, then run:

```powershell
$env:CAMPUSCONNECT_TEST_DB = "campusconnect_test"
.\venv\Scripts\python.exe -m unittest tests.test_backend -v
```

On the first run the suite creates that database if the MySQL account is allowed to, applies the existing table definitions, and deletes only rows inside that test database. It does not modify `.env` or `database/schema.sql`. If `CAMPUSCONNECT_TEST_DB` is unset, the tests are skipped.
