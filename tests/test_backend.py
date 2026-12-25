"""MySQL integration tests for the CampusConnect API.

These tests never use SQLite and never connect to the campusconnect database.
They run only when CAMPUSCONNECT_TEST_DB names a separate database whose name
contains "test". The variable is read from the process environment, not from .env.
"""

import os
import re
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_IDENTIFIER = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,63}")
_CREATE_TABLE = re.compile(r"CREATE\s+TABLE\s+(`?)([A-Za-z0-9_]+)\1", re.IGNORECASE)
_TRUNCATE_ORDER = (
    "Registrations",
    "Club_Members",
    "Events",
    "Students",
    "Clubs",
    "Users",
)
PASSWORD = "Test-Pass-123"
ADMIN_EMAIL = "admin@campusconnect.test"
ORGANIZER_ONE_EMAIL = "organizer.one@campusconnect.test"
ORGANIZER_TWO_EMAIL = "organizer.two@campusconnect.test"
STUDENT_ONE_EMAIL = "student.one@campusconnect.test"
STUDENT_TWO_EMAIL = "student.two@campusconnect.test"
FUTURE_EVENT = (datetime.now() + timedelta(days=30)).strftime("%Y-%m-%dT10:00:00")


def _validated_test_db():
    raw = os.environ.get("CAMPUSCONNECT_TEST_DB", "").strip()
    if not raw:
        return None
    if not _IDENTIFIER.fullmatch(raw) or raw.lower() == "campusconnect" or "test" not in raw.lower():
        raise RuntimeError(
            "Refusing to run tests. CAMPUSCONNECT_TEST_DB must be a plain identifier, "
            "must contain 'test', and must not be 'campusconnect'."
        )
    return raw


TEST_DB = _validated_test_db()
if TEST_DB:
    # Set before importing config so load_dotenv does not keep the application database.
    os.environ["DB_NAME"] = TEST_DB


def _schema_statements():
    statements = []
    for raw_statement in (ROOT / "database" / "schema.sql").read_text(encoding="utf-8").split(";"):
        lines = [
            line
            for line in raw_statement.splitlines()
            if line.strip() and not line.strip().startswith("--")
        ]
        statement = "\n".join(lines).strip()
        if not statement:
            continue
        leading = statement.lstrip().upper()
        if leading.startswith("CREATE DATABASE") or leading.startswith("USE "):
            continue
        statements.append(statement)
    return statements


@unittest.skipUnless(
    TEST_DB,
    "Set CAMPUSCONNECT_TEST_DB to an isolated MySQL database name before running tests.",
)
class CampusConnectBackendTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import mysql.connector
        from mysql.connector import Error as MySQLError

        from config import Config

        cls.mysql_error = MySQLError
        cls.mysql_connector = mysql.connector
        configured = Config.get_db_config()
        if configured["database"] != TEST_DB or configured["database"].lower() == "campusconnect":
            raise RuntimeError("Refusing to start: application config is not pointed at the test database.")

        env_database = None
        for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
            if line.startswith("DB_NAME="):
                env_database = line.split("=", 1)[1].strip()
                break
        if env_database != "campusconnect":
            raise RuntimeError("Refusing to start: .env DB_NAME is no longer the application database.")

        server_config = {key: value for key, value in configured.items() if key != "database"}
        connection = mysql.connector.connect(**server_config)
        cursor = connection.cursor()
        try:
            cursor.execute(
                f"CREATE DATABASE IF NOT EXISTS `{TEST_DB}` "
                "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
            connection.commit()
        finally:
            cursor.close()
            connection.close()

        from db import get_db_connection

        cls.get_db_connection = staticmethod(get_db_connection)
        connection = cls._checked_connection()
        cursor = connection.cursor()
        try:
            cursor.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_schema = %s",
                (TEST_DB,),
            )
            existing = {row[0].lower() for row in cursor.fetchall()}
            for statement in _schema_statements():
                match = _CREATE_TABLE.search(statement)
                if match and match.group(2).lower() in existing:
                    continue
                cursor.execute(statement)
            connection.commit()
            cursor.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_schema = %s",
                (TEST_DB,),
            )
            present = {row[0].lower() for row in cursor.fetchall()}
            required = {name.lower() for name in _TRUNCATE_ORDER}
            if not required.issubset(present):
                raise RuntimeError(
                    "Test schema is incomplete. Missing tables: "
                    + ", ".join(sorted(required - present))
                )
        finally:
            cursor.close()
            connection.close()

        from app import app

        cls.app = app
        cls.app.config["TESTING"] = True

    @classmethod
    def _checked_connection(cls):
        connection = cls.get_db_connection()
        cursor = connection.cursor()
        cursor.execute("SELECT DATABASE()")
        current = cursor.fetchone()[0]
        cursor.close()
        if current != TEST_DB or str(current).lower() == "campusconnect":
            connection.close()
            raise RuntimeError(f"Refusing to use database {current!r}.")
        return connection

    def setUp(self):
        self._truncate_and_seed()
        self.client = self.app.test_client()

    @classmethod
    def tearDownClass(cls):
        if not hasattr(cls, "get_db_connection"):
            return
        connection = cls._checked_connection()
        try:
            cls._truncate(connection)
        finally:
            connection.close()

    @classmethod
    def _truncate(cls, connection):
        cursor = connection.cursor()
        try:
            cursor.execute("SELECT DATABASE()")
            current = cursor.fetchone()[0]
            if current != TEST_DB or str(current).lower() == "campusconnect":
                raise RuntimeError(f"Refusing to truncate {current!r}.")
            cursor.execute("SET FOREIGN_KEY_CHECKS = 0")
            for table in _TRUNCATE_ORDER:
                cursor.execute(f"TRUNCATE TABLE `{table}`")
            cursor.execute("SET FOREIGN_KEY_CHECKS = 1")
            connection.commit()
        finally:
            cursor.close()

    def _truncate_and_seed(self):
        from werkzeug.security import generate_password_hash

        connection = self._checked_connection()
        try:
            self._truncate(connection)
            cursor = connection.cursor()
            password_hash = generate_password_hash(PASSWORD)
            users = (
                ("Test Admin", ADMIN_EMAIL, "admin"),
                ("Organizer One", ORGANIZER_ONE_EMAIL, "organizer"),
                ("Organizer Two", ORGANIZER_TWO_EMAIL, "organizer"),
            )
            self.user_ids = {}
            for name, email, role in users:
                cursor.execute(
                    """
                    INSERT INTO Users (name, email, password_hash, role)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (name, email, password_hash, role),
                )
                self.user_ids[email] = cursor.lastrowid
            connection.commit()
            cursor.close()
        finally:
            connection.close()

    def _login(self, email):
        response = self.client.post(
            "/api/auth/login",
            json={"email": email, "password": PASSWORD},
        )
        self.assertEqual(response.status_code, 200, response.get_json())
        body = response.get_json()
        self.assertNotIn("password_hash", body["user"])
        self.assertEqual(body["user"]["email"], email)
        return body["csrf_token"], body["user"]

    def _write(self, method, path, token, payload=None):
        kwargs = {"headers": {"X-CSRF-Token": token}}
        if payload is not None:
            kwargs["json"] = payload
        return getattr(self.client, method)(path, **kwargs)

    def _create_student(self, admin_token, email, roll_number, name="Test Student"):
        response = self._write(
            "post",
            "/api/students",
            admin_token,
            {
                "name": name,
                "email": email,
                "password": PASSWORD,
                "department": "Computer Science",
                "year": 2,
                "phone": "9876543210",
                "roll_number": roll_number,
            },
        )
        self.assertEqual(response.status_code, 201, response.get_json())
        student = response.get_json()["student"]
        self.assertNotIn("password_hash", student)
        self.assertEqual(student["role"], "student")
        return student

    def _create_event(self, token, organizer_id=None, max_participants=2, title="Tech Talk"):
        payload = {
            "title": title,
            "description": "Campus session",
            "event_date": FUTURE_EVENT,
            "venue": "Auditorium",
            "max_participants": max_participants,
        }
        if organizer_id is not None:
            payload["organizer_id"] = organizer_id
        response = self._write("post", "/api/events", token, payload)
        return response

    def test_service_and_health_use_mysql(self):
        index_response = self.client.get("/")
        self.assertEqual(index_response.status_code, 200)
        self.assertEqual(index_response.get_json()["application"], "CampusConnect")

        health_response = self.client.get("/health")
        self.assertEqual(health_response.status_code, 200)
        self.assertEqual(health_response.get_json()["database"], "connected")

    def test_login_logout_and_csrf(self):
        bad_login = self.client.post(
            "/api/auth/login",
            json={"email": ADMIN_EMAIL, "password": "wrong-password"},
        )
        self.assertEqual(bad_login.status_code, 401)

        token, user = self._login(ADMIN_EMAIL)
        me_response = self.client.get("/api/auth/me")
        self.assertEqual(me_response.status_code, 200)
        self.assertEqual(me_response.get_json()["user"]["user_id"], user["user_id"])
        self.assertNotIn("password_hash", me_response.get_json()["user"])

        missing_csrf = self.client.post("/api/auth/logout")
        self.assertEqual(missing_csrf.status_code, 403)

        wrong_csrf = self.client.post(
            "/api/auth/logout",
            headers={"X-CSRF-Token": "not-the-session-token"},
        )
        self.assertEqual(wrong_csrf.status_code, 403)

        logged_out = self._write("post", "/api/auth/logout", token)
        self.assertEqual(logged_out.status_code, 200)
        self.assertEqual(self.client.get("/api/auth/me").status_code, 401)
        self.assertEqual(self.client.get("/api/students").status_code, 401)

    def test_roles_cannot_cross_their_boundaries(self):
        admin_token, _admin = self._login(ADMIN_EMAIL)
        student = self._create_student(admin_token, STUDENT_ONE_EMAIL, "CS2001")
        self.client.post("/api/auth/logout", headers={"X-CSRF-Token": admin_token})

        student_token, _student_user = self._login(STUDENT_ONE_EMAIL)
        self.assertEqual(self.client.get("/api/students").status_code, 403)
        self.assertEqual(self.client.get("/api/admin/dashboard").status_code, 403)
        other_student = self.client.get(f"/api/students/{student['user_id'] + 1}")
        self.assertIn(other_student.status_code, (403, 404))
        own_student = self.client.get(f"/api/students/{student['user_id']}")
        self.assertEqual(own_student.status_code, 200)

        forbidden_update = self._write(
            "put",
            f"/api/students/{student['user_id']}",
            student_token,
            {"roll_number": "CS9999", "role": "admin"},
        )
        self.assertEqual(forbidden_update.status_code, 400)

        allowed_update = self._write(
            "put",
            f"/api/students/{student['user_id']}",
            student_token,
            {"phone": "9123456780"},
        )
        self.assertEqual(allowed_update.status_code, 200, allowed_update.get_json())
        self.assertEqual(allowed_update.get_json()["student"]["phone"], "9123456780")

        create_event = self._create_event(student_token, max_participants=5)
        self.assertEqual(create_event.status_code, 403)
        create_club = self._write("post", "/api/clubs", student_token, {"club_name": "Student Club"})
        self.assertEqual(create_club.status_code, 403)

        privileged = self._write(
            "post",
            "/api/students",
            student_token,
            {
                "name": "Escalated",
                "email": "escalated@campusconnect.test",
                "password": PASSWORD,
                "department": "Physics",
                "year": 1,
                "roll_number": "PH1001",
                "role": "admin",
            },
        )
        self.assertEqual(privileged.status_code, 403)
        missing_registration = self._write(
            "post",
            "/api/auth/register",
            student_token,
            {"email": "new.student@campusconnect.test", "password": PASSWORD},
        )
        self.assertEqual(missing_registration.status_code, 404)

    def test_admin_student_club_and_report_workflows(self):
        admin_token, _admin = self._login(ADMIN_EMAIL)
        student = self._create_student(admin_token, STUDENT_ONE_EMAIL, "CS2001", name="Asha Rao")
        listed = self.client.get("/api/students?department=computer%20science&year=2")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.get_json()["count"], 1)

        club_response = self._write(
            "post",
            "/api/clubs",
            admin_token,
            {
                "club_name": "Coding Club",
                "description": "Programming events",
                "faculty_incharge": "Dr. Iyer",
            },
        )
        self.assertEqual(club_response.status_code, 201, club_response.get_json())
        club_id = club_response.get_json()["club"]["club_id"]

        member_response = self._write(
            "post",
            f"/api/clubs/{club_id}/members",
            admin_token,
            {"student_id": student["user_id"], "role": "Coordinator"},
        )
        self.assertEqual(member_response.status_code, 201, member_response.get_json())
        duplicate_member = self._write(
            "post",
            f"/api/clubs/{club_id}/members",
            admin_token,
            {"student_id": student["user_id"]},
        )
        self.assertEqual(duplicate_member.status_code, 409)

        clubs_response = self.client.get("/api/clubs")
        self.assertEqual(clubs_response.status_code, 200)
        self.assertEqual(clubs_response.get_json()["clubs"][0]["member_count"], 1)

        admin_club = self.client.get(f"/api/clubs/{club_id}")
        self.assertIn("members", admin_club.get_json()["club"])
        self.client.post("/api/auth/logout", headers={"X-CSRF-Token": admin_token})
        student_token, _student = self._login(STUDENT_ONE_EMAIL)
        student_club = self.client.get(f"/api/clubs/{club_id}")
        self.assertEqual(student_club.status_code, 200)
        self.assertNotIn("members", student_club.get_json()["club"])
        self.client.post("/api/auth/logout", headers={"X-CSRF-Token": student_token})

        admin_token, _admin = self._login(ADMIN_EMAIL)
        role_response = self._write(
            "patch",
            f"/api/clubs/{club_id}/members/{student['user_id']}",
            admin_token,
            {"role": "Member"},
        )
        self.assertEqual(role_response.status_code, 200)
        self.assertEqual(role_response.get_json()["member"]["membership_role"], "Member")

        event_response = self._create_event(
            admin_token,
            organizer_id=self.user_ids[ORGANIZER_ONE_EMAIL],
            title="Admin Created Talk",
        )
        self.assertEqual(event_response.status_code, 201, event_response.get_json())
        event = event_response.get_json()["event"]
        self.assertEqual(event["organizer_id"], self.user_ids[ORGANIZER_ONE_EMAIL])
        self.assertNotIn("password_hash", event)

        missing_event = self._write(
            "post",
            "/api/events",
            admin_token,
            {"title": "Incomplete", "organizer_id": self.user_ids[ORGANIZER_ONE_EMAIL]},
        )
        self.assertEqual(missing_event.status_code, 400)

        dashboard = self.client.get("/api/admin/dashboard")
        self.assertEqual(dashboard.status_code, 200)
        self.assertEqual(dashboard.get_json()["dashboard"]["total_students"], 1)
        self.assertEqual(dashboard.get_json()["dashboard"]["total_clubs"], 1)
        self.assertGreaterEqual(dashboard.get_json()["dashboard"]["total_events"], 1)

        event_report = self.client.get("/api/admin/reports/events")
        club_report = self.client.get("/api/admin/reports/clubs")
        self.assertEqual(event_report.status_code, 200)
        self.assertEqual(club_report.status_code, 200)
        self.assertEqual(club_report.get_json()["clubs"][0]["member_count"], 1)
        self.assertEqual(club_report.get_json()["clubs"][0]["event_count"], 0)

    def test_organizer_owns_only_their_events(self):
        organizer_token, organizer = self._login(ORGANIZER_ONE_EMAIL)
        created = self._create_event(organizer_token, title="Owned Event")
        self.assertEqual(created.status_code, 201, created.get_json())
        event = created.get_json()["event"]
        self.assertEqual(event["organizer_id"], organizer["user_id"])

        supplied_owner = self._create_event(
            organizer_token,
            organizer_id=self.user_ids[ORGANIZER_TWO_EMAIL],
            title="Spoofed Owner",
        )
        self.assertEqual(supplied_owner.status_code, 403)

        self.client.post("/api/auth/logout", headers={"X-CSRF-Token": organizer_token})
        other_token, _other = self._login(ORGANIZER_TWO_EMAIL)
        update_response = self._write(
            "put",
            f"/api/events/{event['event_id']}",
            other_token,
            {"title": "Taken Over"},
        )
        self.assertEqual(update_response.status_code, 403)
        delete_response = self._write("delete", f"/api/events/{event['event_id']}", other_token)
        self.assertEqual(delete_response.status_code, 403)

        hidden_roster = self.client.get(f"/api/events/{event['event_id']}")
        self.assertEqual(hidden_roster.status_code, 200)
        self.assertNotIn("registrations", hidden_roster.get_json()["event"])
        self.assertEqual(hidden_roster.get_json()["event"]["title"], "Owned Event")

        self.client.post("/api/auth/logout", headers={"X-CSRF-Token": other_token})
        owner_token, _owner = self._login(ORGANIZER_ONE_EMAIL)
        visible_roster = self.client.get(f"/api/events/{event['event_id']}")
        self.assertIn("registrations", visible_roster.get_json()["event"])
        renamed = self._write(
            "put",
            f"/api/events/{event['event_id']}",
            owner_token,
            {"title": "Renamed Owned Event"},
        )
        self.assertEqual(renamed.status_code, 200, renamed.get_json())
        self.assertEqual(renamed.get_json()["event"]["organizer_id"], organizer["user_id"])

    def test_registration_capacity_cancellation_and_reactivation(self):
        admin_token, _admin = self._login(ADMIN_EMAIL)
        first = self._create_student(admin_token, STUDENT_ONE_EMAIL, "CS2001", name="Asha Rao")
        second = self._create_student(admin_token, STUDENT_TWO_EMAIL, "CS2002", name="Rohan Das")
        event_response = self._create_event(
            admin_token,
            organizer_id=self.user_ids[ORGANIZER_ONE_EMAIL],
            max_participants=1,
            title="Single Seat Workshop",
        )
        self.assertEqual(event_response.status_code, 201, event_response.get_json())
        event_id = event_response.get_json()["event"]["event_id"]
        self.client.post("/api/auth/logout", headers={"X-CSRF-Token": admin_token})

        first_token, _first_user = self._login(STUDENT_ONE_EMAIL)
        spoofed = self._write(
            "post",
            "/api/registrations",
            first_token,
            {"student_id": second["user_id"], "event_id": event_id},
        )
        self.assertEqual(spoofed.status_code, 403)
        direct_status = self._write(
            "post",
            "/api/registrations",
            first_token,
            {"event_id": event_id, "status": "Pending"},
        )
        self.assertEqual(direct_status.status_code, 403)

        registered = self._write(
            "post",
            "/api/registrations",
            first_token,
            {"event_id": event_id},
        )
        self.assertEqual(registered.status_code, 201, registered.get_json())
        registration = registered.get_json()["registration"]
        self.assertEqual(registration["status"], "Confirmed")
        self.assertNotIn("student_id", registration)
        self.assertNotIn("roll_number", registration)
        self.assertNotIn("password_hash", registration)

        duplicate = self._write(
            "post",
            "/api/registrations",
            first_token,
            {"event_id": event_id},
        )
        self.assertEqual(duplicate.status_code, 409)
        self.client.post("/api/auth/logout", headers={"X-CSRF-Token": first_token})

        second_token, _second_user = self._login(STUDENT_TWO_EMAIL)
        full = self._write("post", "/api/registrations", second_token, {"event_id": event_id})
        self.assertEqual(full.status_code, 409)
        self.client.post("/api/auth/logout", headers={"X-CSRF-Token": second_token})

        admin_token, _admin = self._login(ADMIN_EMAIL)
        pending = self._write(
            "post",
            "/api/registrations",
            admin_token,
            {"student_id": second["user_id"], "event_id": event_id, "status": "Pending"},
        )
        self.assertEqual(pending.status_code, 201, pending.get_json())
        pending_id = pending.get_json()["registration"]["registration_id"]
        event_after_pending = self.client.get(f"/api/events/{event_id}")
        summary = event_after_pending.get_json()["event"]["registration_summary"]
        self.assertEqual(summary["confirmed"], 1)
        self.assertEqual(summary["pending"], 1)
        self.assertEqual(event_after_pending.get_json()["event"]["available_seats"], 0)

        promote_pending = self._write(
            "patch",
            f"/api/registrations/{pending_id}",
            admin_token,
            {"status": "Confirmed"},
        )
        self.assertEqual(promote_pending.status_code, 409)

        registrations = self.client.get(f"/api/registrations?event_id={event_id}")
        self.assertEqual(registrations.status_code, 200)
        first_registration_id = next(
            row["registration_id"]
            for row in registrations.get_json()["registrations"]
            if row["student_name"] == "Asha Rao"
        )
        blocked_delete = self._write(
            "delete",
            f"/api/registrations/{first_registration_id}",
            admin_token,
        )
        self.assertEqual(blocked_delete.status_code, 409)
        self.client.post("/api/auth/logout", headers={"X-CSRF-Token": admin_token})

        first_token, _first_user = self._login(STUDENT_ONE_EMAIL)
        cancelled = self._write(
            "patch",
            f"/api/registrations/{first_registration_id}",
            first_token,
            {"status": "Cancelled"},
        )
        self.assertEqual(cancelled.status_code, 200, cancelled.get_json())
        self.assertEqual(cancelled.get_json()["registration"]["status"], "Cancelled")
        confirm_other = self._write(
            "patch",
            f"/api/registrations/{pending_id}",
            first_token,
            {"status": "Confirmed"},
        )
        self.assertEqual(confirm_other.status_code, 403)

        reactivated = self._write(
            "post",
            "/api/registrations",
            first_token,
            {"event_id": event_id},
        )
        self.assertEqual(reactivated.status_code, 200, reactivated.get_json())
        self.assertEqual(reactivated.get_json()["registration"]["status"], "Confirmed")
        self.assertIn("reactivated", reactivated.get_json()["message"].lower())
        self.client.post("/api/auth/logout", headers={"X-CSRF-Token": first_token})

        second_token, _second_user = self._login(STUDENT_TWO_EMAIL)
        still_full = self._write(
            "patch",
            f"/api/registrations/{pending_id}",
            second_token,
            {"status": "Confirmed"},
        )
        self.assertEqual(still_full.status_code, 403)
        self.client.post("/api/auth/logout", headers={"X-CSRF-Token": second_token})

        organizer_token, _organizer = self._login(ORGANIZER_ONE_EMAIL)
        other_events = self.client.get("/api/registrations")
        self.assertEqual(other_events.status_code, 200)
        self.assertEqual(other_events.get_json()["count"], 2)
        promoted = self._write(
            "patch",
            f"/api/registrations/{pending_id}",
            organizer_token,
            {"status": "Confirmed"},
        )
        self.assertEqual(promoted.status_code, 409)
        self.client.post("/api/auth/logout", headers={"X-CSRF-Token": organizer_token})

        other_organizer_token, _other = self._login(ORGANIZER_TWO_EMAIL)
        foreign = self._write(
            "patch",
            f"/api/registrations/{first_registration_id}",
            other_organizer_token,
            {"status": "Cancelled"},
        )
        self.assertEqual(foreign.status_code, 403)

    def test_cancelled_registration_can_be_removed_and_student_delete_is_protected(self):
        admin_token, _admin = self._login(ADMIN_EMAIL)
        student = self._create_student(admin_token, STUDENT_ONE_EMAIL, "CS2001")
        event_response = self._create_event(
            admin_token,
            organizer_id=self.user_ids[ORGANIZER_ONE_EMAIL],
            max_participants=3,
            title="Removable Event",
        )
        event_id = event_response.get_json()["event"]["event_id"]
        self.client.post("/api/auth/logout", headers={"X-CSRF-Token": admin_token})

        student_token, _student = self._login(STUDENT_ONE_EMAIL)
        created = self._write("post", "/api/registrations", student_token, {"event_id": event_id})
        registration_id = created.get_json()["registration"]["registration_id"]
        self._write(
            "patch",
            f"/api/registrations/{registration_id}",
            student_token,
            {"status": "Cancelled"},
        )
        removed = self._write("delete", f"/api/registrations/{registration_id}", student_token)
        self.assertEqual(removed.status_code, 200, removed.get_json())
        self.client.post("/api/auth/logout", headers={"X-CSRF-Token": student_token})

        admin_token, _admin = self._login(ADMIN_EMAIL)
        deleted_student = self._write("delete", f"/api/students/{student['user_id']}", admin_token)
        self.assertEqual(deleted_student.status_code, 200, deleted_student.get_json())

        replacement = self._create_student(admin_token, STUDENT_TWO_EMAIL, "CS2002")
        reregistered = self._write(
            "post",
            "/api/registrations",
            admin_token,
            {"student_id": replacement["user_id"], "event_id": event_id, "status": "Confirmed"},
        )
        self.assertEqual(reregistered.status_code, 201, reregistered.get_json())
        blocked_student_delete = self._write(
            "delete",
            f"/api/students/{replacement['user_id']}",
            admin_token,
        )
        self.assertEqual(blocked_student_delete.status_code, 409)
        blocked_event_delete = self._write(
            "delete",
            f"/api/events/{event_id}",
            admin_token,
        )
        self.assertEqual(blocked_event_delete.status_code, 409)

    def test_dual_portals_and_club_member_lifecycle(self):
        # Role-selection landing and separate portal logins render cleanly
        portal_select = self.client.get("/app")
        self.assertEqual(portal_select.status_code, 200)
        self.assertIn("Choose your portal", portal_select.get_data(as_text=True))

        student_login_page = self.client.get("/app/login/student")
        admin_login_page = self.client.get("/app/login/admin")
        self.assertEqual(student_login_page.status_code, 200)
        self.assertEqual(admin_login_page.status_code, 200)
        self.assertIn('data-selected-role="student"', student_login_page.get_data(as_text=True))
        self.assertIn('data-selected-role="admin"', admin_login_page.get_data(as_text=True))

        # Unauthenticated dashboard access blocked
        self.assertEqual(self.client.get("/app/student").status_code, 401)
        self.assertEqual(self.client.get("/app/admin").status_code, 401)

        # Admin portal access & club member lifecycle
        admin_token, _admin = self._login(ADMIN_EMAIL)
        self.assertEqual(self.client.get("/app/admin").status_code, 200)
        self.assertEqual(self.client.get("/app/student").status_code, 403)

        s1 = self._create_student(admin_token, STUDENT_ONE_EMAIL, "CS2201", name="Sara Khan")
        s2 = self._create_student(admin_token, STUDENT_TWO_EMAIL, "CS2202", name="Nikhil Roy")

        c1_res = self._write("post", "/api/clubs", admin_token, {"club_name": "Dataverse"})
        c2_res = self._write("post", "/api/clubs", admin_token, {"club_name": "Astra Club"})
        self.assertEqual(c1_res.status_code, 201)
        self.assertEqual(c2_res.status_code, 201)
        c1_id = c1_res.get_json()["club"]["club_id"]
        c2_id = c2_res.get_json()["club"]["club_id"]

        ev_res = self._create_event(
            admin_token,
            organizer_id=self.user_ids[ORGANIZER_ONE_EMAIL],
            max_participants=5,
            title="AI Expo",
        )
        self.assertEqual(ev_res.status_code, 201, ev_res.get_json())
        event_id = ev_res.get_json()["event"]["event_id"]

        add1 = self._write(
            "post",
            f"/api/clubs/{c1_id}/members",
            admin_token,
            {"student_id": s1["user_id"], "role": "Coordinator"},
        )
        add2 = self._write(
            "post",
            f"/api/clubs/{c1_id}/members",
            admin_token,
            {"student_id": s2["user_id"], "role": "Member"},
        )
        add_c2 = self._write(
            "post",
            f"/api/clubs/{c2_id}/members",
            admin_token,
            {"student_id": s1["user_id"], "role": "Member"},
        )
        self.assertEqual(add1.status_code, 201)
        self.assertEqual(add2.status_code, 201)
        self.assertEqual(add_c2.status_code, 201)

        dup = self._write(
            "post",
            f"/api/clubs/{c1_id}/members",
            admin_token,
            {"student_id": s1["user_id"], "role": "Member"},
        )
        self.assertEqual(dup.status_code, 409)

        clubs_after_add = self.client.get("/api/clubs").get_json()["clubs"]
        counts = {c["club_id"]: c["member_count"] for c in clubs_after_add}
        self.assertEqual(counts[c1_id], 2)
        self.assertEqual(counts[c2_id], 1)

        c1_details = self.client.get(f"/api/clubs/{c1_id}").get_json()["club"]
        by_id = {m["user_id"]: m for m in c1_details["members"]}
        self.assertEqual(by_id[s1["user_id"]]["membership_role"], "Coordinator")
        self.assertEqual(by_id[s2["user_id"]]["membership_role"], "Member")

        del_res = self._write("delete", f"/api/clubs/{c1_id}/members/{s2['user_id']}", admin_token)
        self.assertEqual(del_res.status_code, 200)
        clubs_after_del = self.client.get("/api/clubs").get_json()["clubs"]
        counts_after = {c["club_id"]: c["member_count"] for c in clubs_after_del}
        self.assertEqual(counts_after[c1_id], 1)
        self.assertEqual(counts_after[c2_id], 1)

        self.client.post("/api/auth/logout", headers={"X-CSRF-Token": admin_token})

        # Student portal access, club view (with member_count, no PII roster), event registration
        student_token, _stu = self._login(STUDENT_ONE_EMAIL)
        self.assertEqual(self.client.get("/app/student").status_code, 200)
        self.assertEqual(self.client.get("/app/admin").status_code, 403)

        stu_clubs = self.client.get("/api/clubs").get_json()["clubs"]
        self.assertEqual({c["club_id"]: c["member_count"] for c in stu_clubs}[c1_id], 1)
        self.assertNotIn("members", self.client.get(f"/api/clubs/{c1_id}").get_json()["club"])

        upcoming = self.client.get("/api/events?upcoming=true")
        self.assertEqual(upcoming.status_code, 200)
        self.assertEqual(upcoming.get_json()["events"][0]["title"], "AI Expo")

        reg = self._write("post", "/api/registrations", student_token, {"event_id": event_id})
        self.assertEqual(reg.status_code, 201)
        regs = self.client.get("/api/registrations")
        self.assertEqual(regs.status_code, 200)
        self.assertEqual(regs.get_json()["count"], 1)


if __name__ == "__main__":
    unittest.main()
