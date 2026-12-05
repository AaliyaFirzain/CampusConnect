import re
from datetime import date, datetime
from typing import Any, Dict, Optional, Tuple

from flask import Blueprint, current_app, g, jsonify, request
from mysql.connector import Error as MySQLError
from werkzeug.security import generate_password_hash

from auth import roles_required
from db import db_cursor, map_mysql_error

students_bp = Blueprint("students", __name__, url_prefix="/api/students")

_EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_PHONE_REGEX = re.compile(r"^[+\d\s()-]{7,15}$")
_ALLOWED_CREATE_FIELDS = {
    "name",
    "email",
    "password",
    "department",
    "year",
    "phone",
    "roll_number",
}
_ALLOWED_UPDATE_FIELDS = {"name", "email", "department", "year", "phone", "roll_number"}
_ALLOWED_STUDENT_SELF_UPDATE_FIELDS = {"name", "phone"}


def _serialize_row(row: Dict[str, Any]) -> Dict[str, Any]:
    """Convert date/datetime values in a dictionary row to ISO-8601 strings."""
    serialized = {}
    for key, value in row.items():
        if isinstance(value, (datetime, date)):
            serialized[key] = value.isoformat()
        else:
            serialized[key] = value
    return serialized


def _validate_non_empty_str(
    value: Any, field_name: str, max_length: int
) -> Tuple[Optional[str], Optional[str]]:
    if not isinstance(value, str):
        return None, f"'{field_name}' must be a string."
    cleaned = value.strip()
    if not cleaned:
        return None, f"'{field_name}' cannot be empty."
    if len(cleaned) > max_length:
        return None, f"'{field_name}' must be at most {max_length} characters."
    return cleaned, None


def _validate_email(value: Any) -> Tuple[Optional[str], Optional[str]]:
    cleaned, err = _validate_non_empty_str(value, "email", 100)
    if err:
        return None, err
    normalized = cleaned.lower()
    if not _EMAIL_REGEX.match(normalized):
        return None, "'email' must be a valid email address."
    return normalized, None


def _validate_password(value: Any) -> Tuple[Optional[str], Optional[str]]:
    if not isinstance(value, str):
        return None, "'password' must be a string."
    if not value.strip():
        return None, "'password' cannot be empty or whitespace."
    if len(value) < 8 or len(value) > 128:
        return None, "'password' must be between 8 and 128 characters."
    return value, None


def _validate_year(value: Any) -> Tuple[Optional[int], Optional[str]]:
    if isinstance(value, bool) or not isinstance(value, int):
        return None, "'year' must be an integer between 1 and 4."
    if not (1 <= value <= 4):
        return None, "'year' must be between 1 and 4."
    return value, None


def _validate_phone(value: Any) -> Tuple[Optional[str], Optional[str]]:
    if value is None:
        return None, None
    if not isinstance(value, str):
        return None, "'phone' must be a string or null."
    cleaned = value.strip()
    if not cleaned:
        return None, None
    if len(cleaned) > 15 or not _PHONE_REGEX.match(cleaned):
        return None, "'phone' must be 7–15 characters containing digits or +, -, (), spaces."
    return cleaned, None


def _get_json_object() -> Tuple[Optional[Dict[str, Any]], Optional[Tuple[Any, int]]]:
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return None, (jsonify({"error": "Request body must be a valid JSON object."}), 400)
    return data, None


def _fetch_student_by_id(cursor, user_id: int) -> Optional[Dict[str, Any]]:
    cursor.execute(
        """
        SELECT
            u.user_id,
            u.name,
            u.email,
            u.role,
            u.created_at,
            s.department,
            s.year,
            s.phone,
            s.roll_number
        FROM Students s
        INNER JOIN Users u ON s.user_id = u.user_id
        WHERE s.user_id = %s AND u.role = 'student'
        """,
        (user_id,),
    )
    row = cursor.fetchone()
    return _serialize_row(row) if row is not None else None


@students_bp.get("")
@roles_required("admin")
def list_students():
    """List students with optional department and year filters."""
    department = request.args.get("department", type=str)
    raw_year = request.args.get("year", type=str)

    conditions = ["u.role = 'student'"]
    params = []

    if department is not None and department.strip():
        conditions.append("LOWER(s.department) = LOWER(%s)")
        params.append(department.strip())

    if raw_year is not None and raw_year.strip():
        try:
            year_val = int(raw_year.strip())
        except ValueError:
            return jsonify({"error": "'year' query parameter must be an integer between 1 and 4."}), 400
        if not (1 <= year_val <= 4):
            return jsonify({"error": "'year' query parameter must be between 1 and 4."}), 400
        conditions.append("s.year = %s")
        params.append(year_val)

    query = f"""
        SELECT
            u.user_id,
            u.name,
            u.email,
            u.role,
            u.created_at,
            s.department,
            s.year,
            s.phone,
            s.roll_number
        FROM Students s
        INNER JOIN Users u ON s.user_id = u.user_id
        WHERE {' AND '.join(conditions)}
        ORDER BY s.user_id ASC
    """

    try:
        with db_cursor(dictionary=True) as cursor:
            cursor.execute(query, tuple(params))
            rows = [_serialize_row(row) for row in cursor.fetchall()]
        return jsonify({"students": rows, "count": len(rows)}), 200
    except MySQLError as exc:
        payload, status = map_mysql_error(exc)
        return jsonify(payload), status
    except RuntimeError as exc:
        current_app.logger.error("Configuration error during student listing (%s)", type(exc).__name__)
        return jsonify({"error": "Server configuration error."}), 500


@students_bp.get("/<int:user_id>")
@roles_required("admin", "student")
def get_student(user_id: int):
    """Fetch a student's profile, club memberships, and event registrations (admin or self)."""
    if g.current_user["role"] == "student" and g.current_user["user_id"] != user_id:
        return jsonify({"error": "Forbidden: you can only access your own student record."}), 403
    try:
        with db_cursor(dictionary=True) as cursor:
            student = _fetch_student_by_id(cursor, user_id)
            if student is None:
                return jsonify({"error": "Student not found."}), 404

            cursor.execute(
                """
                SELECT
                    c.club_id,
                    c.club_name,
                    cm.role AS membership_role,
                    cm.join_date
                FROM Club_Members cm
                INNER JOIN Clubs c ON cm.club_id = c.club_id
                WHERE cm.student_id = %s
                ORDER BY c.club_name ASC
                """,
                (user_id,),
            )
            student["clubs"] = [_serialize_row(row) for row in cursor.fetchall()]

            cursor.execute(
                """
                SELECT
                    r.registration_id,
                    r.event_id,
                    e.title AS event_title,
                    e.event_date,
                    e.venue,
                    r.status,
                    r.registration_date
                FROM Registrations r
                INNER JOIN Events e ON r.event_id = e.event_id
                WHERE r.student_id = %s
                ORDER BY r.registration_date DESC
                """,
                (user_id,),
            )
            student["registrations"] = [_serialize_row(row) for row in cursor.fetchall()]

        return jsonify({"student": student}), 200
    except MySQLError as exc:
        payload, status = map_mysql_error(exc)
        return jsonify(payload), status
    except RuntimeError as exc:
        current_app.logger.error("Configuration error during student fetch (%s)", type(exc).__name__)
        return jsonify({"error": "Server configuration error."}), 500


@students_bp.post("")
@roles_required("admin")
def create_student():
    """Create a new student (admin only) across Users and Students within a single transaction."""
    data, error_response = _get_json_object()
    if error_response:
        return error_response

    if "role" in data and data["role"] != "student":
        return jsonify({"error": "Cannot assign a privileged or non-student role."}), 400

    unknown_fields = sorted(set(data.keys()) - _ALLOWED_CREATE_FIELDS)
    if unknown_fields:
        return jsonify(
            {"error": f"Unsupported or disallowed fields: {', '.join(unknown_fields)}"}
        ), 400

    required_fields = ("name", "email", "password", "department", "year", "roll_number")
    missing = [field for field in required_fields if field not in data]
    if missing:
        return jsonify({"error": f"Missing required fields: {', '.join(missing)}"}), 400

    name, err = _validate_non_empty_str(data["name"], "name", 100)
    if err:
        return jsonify({"error": err}), 400

    email, err = _validate_email(data["email"])
    if err:
        return jsonify({"error": err}), 400

    password, err = _validate_password(data["password"])
    if err:
        return jsonify({"error": err}), 400

    department, err = _validate_non_empty_str(data["department"], "department", 50)
    if err:
        return jsonify({"error": err}), 400

    year, err = _validate_year(data["year"])
    if err:
        return jsonify({"error": err}), 400

    roll_number, err = _validate_non_empty_str(data["roll_number"], "roll_number", 20)
    if err:
        return jsonify({"error": err}), 400

    phone, err = _validate_phone(data.get("phone"))
    if err:
        return jsonify({"error": err}), 400

    password_hash = generate_password_hash(password)

    try:
        with db_cursor(dictionary=True, commit=True) as cursor:
            cursor.execute(
                """
                INSERT INTO Users (name, email, password_hash, role)
                VALUES (%s, %s, %s, 'student')
                """,
                (name, email, password_hash),
            )
            user_id = cursor.lastrowid

            cursor.execute(
                """
                INSERT INTO Students (user_id, department, year, phone, roll_number)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (user_id, department, year, phone, roll_number),
            )

            student = _fetch_student_by_id(cursor, user_id)

        return jsonify({"message": "Student created successfully.", "student": student}), 201
    except MySQLError as exc:
        payload, status = map_mysql_error(exc)
        return jsonify(payload), status
    except RuntimeError as exc:
        current_app.logger.error("Configuration error during student creation (%s)", type(exc).__name__)
        return jsonify({"error": "Server configuration error."}), 500


@students_bp.put("/<int:user_id>")
@roles_required("admin", "student")
def update_student(user_id: int):
    """
    Update a student's profile transactionally using validated partial updates (admin or self).

    Admin allowed fields: name, email (Users); department, year, phone, roll_number (Students).
    Student self-update allowed fields: name, phone only.
    At least one allowed field must be provided. Disallowed or unknown fields
    (including role, password, password_hash, and user_id) are rejected with 400 Bad Request.
    """
    if g.current_user["role"] == "student" and g.current_user["user_id"] != user_id:
        return jsonify({"error": "Forbidden: you can only update your own student record."}), 403
    data, error_response = _get_json_object()
    if error_response:
        return error_response

    if not data:
        return jsonify({"error": "At least one updatable field must be provided."}), 400

    allowed_fields = (
        _ALLOWED_UPDATE_FIELDS
        if g.current_user["role"] == "admin"
        else _ALLOWED_STUDENT_SELF_UPDATE_FIELDS
    )
    unknown_fields = sorted(set(data.keys()) - allowed_fields)
    if unknown_fields:
        return jsonify(
            {"error": f"Unsupported or disallowed fields: {', '.join(unknown_fields)}"}
        ), 400

    user_updates: Dict[str, Any] = {}
    student_updates: Dict[str, Any] = {}

    if "name" in data:
        val, err = _validate_non_empty_str(data["name"], "name", 100)
        if err:
            return jsonify({"error": err}), 400
        user_updates["name"] = val

    if "email" in data:
        val, err = _validate_email(data["email"])
        if err:
            return jsonify({"error": err}), 400
        user_updates["email"] = val

    if "department" in data:
        val, err = _validate_non_empty_str(data["department"], "department", 50)
        if err:
            return jsonify({"error": err}), 400
        student_updates["department"] = val

    if "year" in data:
        val, err = _validate_year(data["year"])
        if err:
            return jsonify({"error": err}), 400
        student_updates["year"] = val

    if "phone" in data:
        val, err = _validate_phone(data["phone"])
        if err:
            return jsonify({"error": err}), 400
        student_updates["phone"] = val

    if "roll_number" in data:
        val, err = _validate_non_empty_str(data["roll_number"], "roll_number", 20)
        if err:
            return jsonify({"error": err}), 400
        student_updates["roll_number"] = val

    try:
        with db_cursor(dictionary=True, commit=True) as cursor:
            cursor.execute(
                """
                SELECT s.user_id
                FROM Students s
                INNER JOIN Users u ON s.user_id = u.user_id
                WHERE s.user_id = %s AND u.role = 'student'
                FOR UPDATE
                """,
                (user_id,),
            )
            if cursor.fetchone() is None:
                return jsonify({"error": "Student not found."}), 404

            if user_updates:
                set_clause = ", ".join(f"{col} = %s" for col in user_updates)
                cursor.execute(
                    f"UPDATE Users SET {set_clause} WHERE user_id = %s AND role = 'student'",
                    tuple(user_updates.values()) + (user_id,),
                )

            if student_updates:
                set_clause = ", ".join(f"{col} = %s" for col in student_updates)
                cursor.execute(
                    f"UPDATE Students SET {set_clause} WHERE user_id = %s",
                    tuple(student_updates.values()) + (user_id,),
                )

            student = _fetch_student_by_id(cursor, user_id)

        return jsonify({"message": "Student updated successfully.", "student": student}), 200
    except MySQLError as exc:
        payload, status = map_mysql_error(exc)
        return jsonify(payload), status
    except RuntimeError as exc:
        current_app.logger.error("Configuration error during student update (%s)", type(exc).__name__)
        return jsonify({"error": "Server configuration error."}), 500


@students_bp.delete("/<int:user_id>")
@roles_required("admin")
def delete_student(user_id: int):
    """
    Delete a student via Users (cascades to Students and Club_Members;
    blocked with 409 Conflict if Registrations exist due to ON DELETE RESTRICT).
    """
    try:
        with db_cursor(dictionary=True, commit=True) as cursor:
            cursor.execute(
                """
                SELECT s.user_id
                FROM Students s
                INNER JOIN Users u ON s.user_id = u.user_id
                WHERE s.user_id = %s AND u.role = 'student'
                FOR UPDATE
                """,
                (user_id,),
            )
            if cursor.fetchone() is None:
                return jsonify({"error": "Student not found."}), 404

            cursor.execute(
                "DELETE FROM Users WHERE user_id = %s AND role = 'student'",
                (user_id,),
            )

        return jsonify({"message": "Student deleted successfully.", "user_id": user_id}), 200
    except MySQLError as exc:
        payload, status = map_mysql_error(exc)
        return jsonify(payload), status
    except RuntimeError as exc:
        current_app.logger.error("Configuration error during student deletion (%s)", type(exc).__name__)
        return jsonify({"error": "Server configuration error."}), 500
