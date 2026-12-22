
import re

import click
from flask import Flask, jsonify, render_template
from mysql.connector import Error as MySQLError
from werkzeug.security import generate_password_hash

from auth import roles_required, verify_csrf_token
from config import Config
from db import close_db_resources, db_cursor, get_db_connection
from routes import register_blueprints

__all__ = ["app", "create_app", "get_db_connection"]

_CLI_EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def create_app() -> Flask:
    """Application factory for the CampusConnect Flask backend."""
    app = Flask(__name__)
    app.config.from_object(Config)
    app.config["SECRET_KEY"] = Config.validate_secret_key()

    @app.before_request
    def enforce_csrf():
        return verify_csrf_token()

    @app.get("/")
    def index():
        """Basic endpoint confirming the backend service is running."""
        return jsonify({"application": "CampusConnect", "status": "ok"}), 200

    @app.get("/health")
    def health_check():
        """Verify live connectivity to the MySQL database."""
        conn = None
        cursor = None
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT 1")
            cursor.fetchone()
            return jsonify({"status": "ok", "database": "connected"}), 200
        except (MySQLError, RuntimeError) as exc:
            app.logger.error(
                "Database health check failed (%s)", type(exc).__name__
            )
            return jsonify({
                "status": "error",
                "database": "disconnected"
            }), 503
        finally:
            close_db_resources(
                cursor=cursor, conn=conn, logger=app.logger
            )

    @app.get("/app")
    def login_page():
        """Render the CampusConnect role-selection landing page."""
        return render_template("portal_select.html")

    @app.get("/app/login/<role>")
    def role_login_page(role: str):
        """Render the login form for the selected portal."""
        if role not in ("student", "admin"):
            return jsonify({"error": "Portal not found."}), 404
        return render_template("login.html", selected_role=role)

    @app.get("/app/student")
    @roles_required("student")
    def student_dashboard_page():
        """Render the student dashboard for authenticated students."""
        return render_template("student_dashboard.html")

    @app.get("/app/admin")
    @roles_required("admin")
    def admin_dashboard_page():
        """Render the admin dashboard for authenticated admins."""
        return render_template("admin_dashboard.html")

    register_blueprints(app)

    # ----------------------------------------
    # CREATE ADMIN / ORGANIZER ACCOUNT
    # ----------------------------------------

    @app.cli.command("create-user")
    @click.option(
        "--name",
        prompt="Full name",
        help="User display name (max 100 chars)."
    )
    @click.option(
        "--email",
        prompt="Email",
        help="Unique email address (max 100 chars)."
    )
    @click.option(
        "--role",
        type=click.Choice(
            ["admin", "organizer"],
            case_sensitive=False
        ),
        prompt="Role (admin or organizer)",
        help="Account role (admin or organizer only).",
    )
    def create_privileged_user(name: str, email: str, role: str) -> None:
        """Terminal-only CLI command to create an admin or organizer account."""

        cleaned_name = name.strip()
        if not cleaned_name or len(cleaned_name) > 100:
            raise click.ClickException(
                "Name must be 1 to 100 characters."
            )

        cleaned_email = email.strip().lower()
        if (
            not cleaned_email
            or len(cleaned_email) > 100
            or not _CLI_EMAIL_REGEX.match(cleaned_email)
        ):
            raise click.ClickException(
                "Provide a valid email address up to 100 characters."
            )

        normalized_role = role.strip().lower()

        password = click.prompt(
            "Password",
            hide_input=True,
            confirmation_prompt=True
        )

        if (
            not password.strip()
            or len(password) < 8
            or len(password) > 128
        ):
            raise click.ClickException(
                "Password must be 8 to 128 non-whitespace characters."
            )

        password_hash = generate_password_hash(password)

        try:
            with db_cursor(dictionary=True, commit=True) as cursor:
                cursor.execute(
                    """
                    INSERT INTO Users (name, email, password_hash, role)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (
                        cleaned_name,
                        cleaned_email,
                        password_hash,
                        normalized_role
                    ),
                )
                user_id = cursor.lastrowid

        except MySQLError as exc:
            if getattr(exc, "errno", None) == 1062:
                raise click.ClickException(
                    "A user with this email already exists."
                ) from exc

            raise click.ClickException(
                f"Database error creating user ({type(exc).__name__})."
            ) from exc

        except RuntimeError as exc:
            raise click.ClickException(
                f"Configuration error creating user ({type(exc).__name__})."
            ) from exc

        click.echo(
            f"Created {normalized_role} user_id={user_id} ({cleaned_email})."
        )

    # ----------------------------------------
    # CREATE STUDENT ACCOUNT AND PROFILE
    # ----------------------------------------

    @app.cli.command("create-student")
    @click.option("--name", prompt="Full name")
    @click.option("--email", prompt="Email")
    @click.option("--department", prompt="Department")
    @click.option(
        "--year",
        type=click.IntRange(1, 8),
        prompt="Year of study"
    )
    @click.option("--roll-number", prompt="Roll number")
    def create_student(
        name: str,
        email: str,
        department: str,
        year: int,
        roll_number: str
    ) -> None:
        """Create a student login and linked student profile."""

        cleaned_name = name.strip()
        cleaned_email = email.strip().lower()
        cleaned_department = department.strip()
        cleaned_roll = roll_number.strip()

        if not cleaned_name or len(cleaned_name) > 100:
            raise click.ClickException("Invalid student name.")

        if (
            not cleaned_email
            or len(cleaned_email) > 100
            or not _CLI_EMAIL_REGEX.match(cleaned_email)
        ):
            raise click.ClickException("Invalid email address.")

        if not cleaned_department or len(cleaned_department) > 50:
            raise click.ClickException("Invalid department.")

        if not cleaned_roll or len(cleaned_roll) > 20:
            raise click.ClickException("Invalid roll number.")

        password = click.prompt(
            "Student password",
            hide_input=True,
            confirmation_prompt=True
        )

        if (
            not password.strip()
            or len(password) < 8
            or len(password) > 128
        ):
            raise click.ClickException(
                "Password must be 8 to 128 non-whitespace characters."
            )

        password_hash = generate_password_hash(password)

        try:
            with db_cursor(dictionary=True, commit=True) as cursor:
                cursor.execute(
                    """
                    INSERT INTO Users (name, email, password_hash, role)
                    VALUES (%s, %s, %s, 'student')
                    """,
                    (
                        cleaned_name,
                        cleaned_email,
                        password_hash
                    ),
                )

                user_id = cursor.lastrowid

                cursor.execute(
                    """
                    INSERT INTO Students
                    (user_id, department, year, roll_number)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (
                        user_id,
                        cleaned_department,
                        year,
                        cleaned_roll
                    ),
                )

        except MySQLError as exc:
            if getattr(exc, "errno", None) == 1062:
                raise click.ClickException(
                    "This email or roll number already exists."
                ) from exc

            raise click.ClickException(
                f"Database error creating student ({type(exc).__name__})."
            ) from exc

        except RuntimeError as exc:
            raise click.ClickException(
                f"Configuration error creating student ({type(exc).__name__})."
            ) from exc

        click.echo(
            f"Created student account successfully. User ID: {user_id}"
        )

    # ----------------------------------------
    # ERROR HANDLERS
    # ----------------------------------------

    @app.errorhandler(400)
    def handle_bad_request(_error):
        return jsonify({"error": "Bad request."}), 400

    @app.errorhandler(401)
    def handle_unauthorized(_error):
        return jsonify({"error": "Authentication required."}), 401

    @app.errorhandler(403)
    def handle_forbidden(_error):
        return jsonify({"error": "Forbidden."}), 403

    @app.errorhandler(404)
    def handle_not_found(_error):
        return jsonify({"error": "Resource not found."}), 404

    @app.errorhandler(405)
    def handle_method_not_allowed(_error):
        return jsonify({"error": "Method not allowed."}), 405

    @app.errorhandler(500)
    def handle_internal_error(_error):
        return jsonify({"error": "Internal server error."}), 500

    return app


app = create_app()


if __name__ == "__main__":
    app.run(debug=app.config["DEBUG"])
