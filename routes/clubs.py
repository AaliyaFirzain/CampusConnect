from datetime import date, datetime
from typing import Any, Dict, Optional, Tuple

from flask import Blueprint, current_app, g, jsonify, request
from mysql.connector import Error as MySQLError

from auth import login_required, roles_required
from db import db_cursor, map_mysql_error

clubs_bp = Blueprint("clubs", __name__, url_prefix="/api/clubs")

_ALLOWED_CLUB_FIELDS = {"club_name", "description", "faculty_incharge"}
_ALLOWED_MEMBER_ADD_FIELDS = {"student_id", "role"}
_ALLOWED_MEMBER_PATCH_FIELDS = {"role"}
_VALID_MEMBER_ROLES = {"Member", "Coordinator"}


def _serialize_row(row: Dict[str, Any]) -> Dict[str, Any]:
    """Convert date/datetime values in a dictionary row to ISO-8601 strings."""
    serialized = {}
    for key, value in row.items():
        if isinstance(value, (datetime, date)):
            serialized[key] = value.isoformat()
        else:
            serialized[key] = value
    return serialized


def _get_json_object() -> Tuple[Optional[Dict[str, Any]], Optional[Tuple[Any, int]]]:
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return None, (jsonify({"error": "Request body must be a valid JSON object."}), 400)
    return data, None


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


def _validate_optional_str(
    value: Any, field_name: str, max_length: Optional[int] = None
) -> Tuple[Optional[str], Optional[str]]:
    if value is None:
        return None, None
    if not isinstance(value, str):
        return None, f"'{field_name}' must be a string or null."
    cleaned = value.strip()
    if not cleaned:
        return None, None
    if max_length is not None and len(cleaned) > max_length:
        return None, f"'{field_name}' must be at most {max_length} characters."
    return cleaned, None


def _validate_positive_int(value: Any, field_name: str) -> Tuple[Optional[int], Optional[str]]:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        return None, f"'{field_name}' must be a positive integer."
    return value, None


def _validate_member_role(value: Any) -> Tuple[Optional[str], Optional[str]]:
    if not isinstance(value, str):
        return None, "'role' must be 'Member' or 'Coordinator'."
    cleaned = value.strip()
    if cleaned not in _VALID_MEMBER_ROLES:
        return None, "'role' must be 'Member' or 'Coordinator'."
    return cleaned, None


def _fetch_club_by_id(cursor, club_id: int) -> Optional[Dict[str, Any]]:
    cursor.execute(
        """
        SELECT
            c.club_id,
            c.club_name,
            c.description,
            c.faculty_incharge,
            c.created_at,
            COUNT(cm.student_id) AS member_count
        FROM Clubs c
        LEFT JOIN Club_Members cm ON c.club_id = cm.club_id
        WHERE c.club_id = %s
        GROUP BY c.club_id, c.club_name, c.description, c.faculty_incharge, c.created_at
        """,
        (club_id,),
    )
    row = cursor.fetchone()
    return _serialize_row(row) if row is not None else None


def _fetch_membership(cursor, club_id: int, student_id: int) -> Optional[Dict[str, Any]]:
    cursor.execute(
        """
        SELECT
            cm.club_id,
            cm.student_id,
            u.name,
            s.department,
            s.year,
            s.roll_number,
            cm.role AS membership_role,
            cm.join_date
        FROM Club_Members cm
        INNER JOIN Students s ON cm.student_id = s.user_id
        INNER JOIN Users u ON s.user_id = u.user_id
        WHERE cm.club_id = %s AND cm.student_id = %s AND u.role = 'student'
        """,
        (club_id, student_id),
    )
    row = cursor.fetchone()
    return _serialize_row(row) if row is not None else None


@clubs_bp.get("")
@login_required
def list_clubs():
    """List all clubs with their current member counts."""
    try:
        with db_cursor(dictionary=True) as cursor:
            cursor.execute(
                """
                SELECT
                    c.club_id,
                    c.club_name,
                    c.description,
                    c.faculty_incharge,
                    c.created_at,
                    COUNT(cm.student_id) AS member_count
                FROM Clubs c
                LEFT JOIN Club_Members cm ON c.club_id = cm.club_id
                GROUP BY c.club_id, c.club_name, c.description, c.faculty_incharge, c.created_at
                ORDER BY c.club_id ASC
                """
            )
            rows = [_serialize_row(row) for row in cursor.fetchall()]
        return jsonify({"clubs": rows, "count": len(rows)}), 200
    except MySQLError as exc:
        payload, status = map_mysql_error(exc)
        return jsonify(payload), status
    except RuntimeError as exc:
        current_app.logger.error("Configuration error during club listing (%s)", type(exc).__name__)
        return jsonify({"error": "Server configuration error."}), 500


@clubs_bp.get("/<int:club_id>")
@login_required
def get_club(club_id: int):
    """Fetch a single club's details and events (member roster restricted to admin)."""
    try:
        with db_cursor(dictionary=True) as cursor:
            club = _fetch_club_by_id(cursor, club_id)
            if club is None:
                return jsonify({"error": "Club not found."}), 404

            if g.current_user["role"] == "admin":
                cursor.execute(
                    """
                    SELECT
                        u.user_id,
                        u.name,
                        s.department,
                        s.year,
                        s.roll_number,
                        cm.role AS membership_role,
                        cm.join_date
                    FROM Club_Members cm
                    INNER JOIN Students s ON cm.student_id = s.user_id
                    INNER JOIN Users u ON s.user_id = u.user_id
                    WHERE cm.club_id = %s AND u.role = 'student'
                    ORDER BY cm.role DESC, u.name ASC
                    """,
                    (club_id,),
                )
                club["members"] = [_serialize_row(row) for row in cursor.fetchall()]

            cursor.execute(
                """
                SELECT
                    e.event_id,
                    e.title,
                    e.description,
                    e.event_date,
                    e.venue,
                    e.max_participants,
                    e.organizer_id,
                    u.name AS organizer_name,
                    e.created_at
                FROM Events e
                INNER JOIN Users u ON e.organizer_id = u.user_id
                WHERE e.club_id = %s
                ORDER BY e.event_date DESC
                """,
                (club_id,),
            )
            club["events"] = [_serialize_row(row) for row in cursor.fetchall()]

        return jsonify({"club": club}), 200
    except MySQLError as exc:
        payload, status = map_mysql_error(exc)
        return jsonify(payload), status
    except RuntimeError as exc:
        current_app.logger.error("Configuration error during club fetch (%s)", type(exc).__name__)
        return jsonify({"error": "Server configuration error."}), 500


@clubs_bp.post("")
@roles_required("admin")
def create_club():
    """Create a new club."""
    data, error_response = _get_json_object()
    if error_response:
        return error_response

    unknown_fields = sorted(set(data.keys()) - _ALLOWED_CLUB_FIELDS)
    if unknown_fields:
        return jsonify(
            {"error": f"Unsupported or disallowed fields: {', '.join(unknown_fields)}"}
        ), 400

    if "club_name" not in data:
        return jsonify({"error": "Missing required field: club_name"}), 400

    club_name, err = _validate_non_empty_str(data["club_name"], "club_name", 100)
    if err:
        return jsonify({"error": err}), 400

    description, err = _validate_optional_str(data.get("description"), "description")
    if err:
        return jsonify({"error": err}), 400

    faculty_incharge, err = _validate_optional_str(
        data.get("faculty_incharge"), "faculty_incharge", 100
    )
    if err:
        return jsonify({"error": err}), 400

    try:
        with db_cursor(dictionary=True, commit=True) as cursor:
            cursor.execute(
                """
                INSERT INTO Clubs (club_name, description, faculty_incharge)
                VALUES (%s, %s, %s)
                """,
                (club_name, description, faculty_incharge),
            )
            club_id = cursor.lastrowid
            club = _fetch_club_by_id(cursor, club_id)

        return jsonify({"message": "Club created successfully.", "club": club}), 201
    except MySQLError as exc:
        payload, status = map_mysql_error(exc)
        return jsonify(payload), status
    except RuntimeError as exc:
        current_app.logger.error("Configuration error during club creation (%s)", type(exc).__name__)
        return jsonify({"error": "Server configuration error."}), 500


@clubs_bp.put("/<int:club_id>")
@roles_required("admin")
def update_club(club_id: int):
    """
    Update a club transactionally using validated partial updates.

    Allowed fields: club_name, description, faculty_incharge.
    At least one allowed field must be provided.
    """
    data, error_response = _get_json_object()
    if error_response:
        return error_response

    if not data:
        return jsonify({"error": "At least one updatable field must be provided."}), 400

    unknown_fields = sorted(set(data.keys()) - _ALLOWED_CLUB_FIELDS)
    if unknown_fields:
        return jsonify(
            {"error": f"Unsupported or disallowed fields: {', '.join(unknown_fields)}"}
        ), 400

    updates: Dict[str, Any] = {}

    if "club_name" in data:
        val, err = _validate_non_empty_str(data["club_name"], "club_name", 100)
        if err:
            return jsonify({"error": err}), 400
        updates["club_name"] = val

    if "description" in data:
        val, err = _validate_optional_str(data["description"], "description")
        if err:
            return jsonify({"error": err}), 400
        updates["description"] = val

    if "faculty_incharge" in data:
        val, err = _validate_optional_str(data["faculty_incharge"], "faculty_incharge", 100)
        if err:
            return jsonify({"error": err}), 400
        updates["faculty_incharge"] = val

    try:
        with db_cursor(dictionary=True, commit=True) as cursor:
            cursor.execute("SELECT club_id FROM Clubs WHERE club_id = %s FOR UPDATE", (club_id,))
            if cursor.fetchone() is None:
                return jsonify({"error": "Club not found."}), 404

            set_clause = ", ".join(f"{col} = %s" for col in updates)
            cursor.execute(
                f"UPDATE Clubs SET {set_clause} WHERE club_id = %s",
                tuple(updates.values()) + (club_id,),
            )
            club = _fetch_club_by_id(cursor, club_id)

        return jsonify({"message": "Club updated successfully.", "club": club}), 200
    except MySQLError as exc:
        payload, status = map_mysql_error(exc)
        return jsonify(payload), status
    except RuntimeError as exc:
        current_app.logger.error("Configuration error during club update (%s)", type(exc).__name__)
        return jsonify({"error": "Server configuration error."}), 500


@clubs_bp.delete("/<int:club_id>")
@roles_required("admin")
def delete_club(club_id: int):
    """
    Delete a club while respecting schema foreign keys
    (cascades Club_Members; sets Events.club_id to NULL).
    """
    try:
        with db_cursor(dictionary=True, commit=True) as cursor:
            cursor.execute("SELECT club_id FROM Clubs WHERE club_id = %s FOR UPDATE", (club_id,))
            if cursor.fetchone() is None:
                return jsonify({"error": "Club not found."}), 404

            cursor.execute("DELETE FROM Clubs WHERE club_id = %s", (club_id,))

        return jsonify({"message": "Club deleted successfully.", "club_id": club_id}), 200
    except MySQLError as exc:
        payload, status = map_mysql_error(exc)
        return jsonify(payload), status
    except RuntimeError as exc:
        current_app.logger.error("Configuration error during club deletion (%s)", type(exc).__name__)
        return jsonify({"error": "Server configuration error."}), 500


@clubs_bp.post("/<int:club_id>/members")
@roles_required("admin")
def add_club_member(club_id: int):
    """Add a verified student to a club with role 'Member' or 'Coordinator'."""
    data, error_response = _get_json_object()
    if error_response:
        return error_response

    unknown_fields = sorted(set(data.keys()) - _ALLOWED_MEMBER_ADD_FIELDS)
    if unknown_fields:
        return jsonify(
            {"error": f"Unsupported or disallowed fields: {', '.join(unknown_fields)}"}
        ), 400

    if "student_id" not in data:
        return jsonify({"error": "Missing required field: student_id"}), 400

    student_id, err = _validate_positive_int(data["student_id"], "student_id")
    if err:
        return jsonify({"error": err}), 400

    role = "Member"
    if "role" in data:
        role, err = _validate_member_role(data["role"])
        if err:
            return jsonify({"error": err}), 400

    try:
        with db_cursor(dictionary=True, commit=True) as cursor:
            cursor.execute("SELECT club_id FROM Clubs WHERE club_id = %s FOR UPDATE", (club_id,))
            if cursor.fetchone() is None:
                return jsonify({"error": "Club not found."}), 404

            cursor.execute(
                """
                SELECT s.user_id
                FROM Students s
                INNER JOIN Users u ON s.user_id = u.user_id
                WHERE s.user_id = %s AND u.role = 'student'
                """,
                (student_id,),
            )
            if cursor.fetchone() is None:
                return jsonify({"error": "Student not found."}), 404

            cursor.execute(
                """
                SELECT student_id
                FROM Club_Members
                WHERE club_id = %s AND student_id = %s
                FOR UPDATE
                """,
                (club_id, student_id),
            )
            if cursor.fetchone() is not None:
                return jsonify({"error": "This student is already a member of this club."}), 409

            cursor.execute(
                """
                INSERT INTO Club_Members (student_id, club_id, role)
                VALUES (%s, %s, %s)
                """,
                (student_id, club_id, role),
            )
            member = _fetch_membership(cursor, club_id, student_id)

        return jsonify({"message": "Student added to club successfully.", "member": member}), 201
    except MySQLError as exc:
        if getattr(exc, "errno", None) == 1062:
            return jsonify({"error": "This student is already a member of this club."}), 409
        payload, status = map_mysql_error(exc)
        return jsonify(payload), status
    except RuntimeError as exc:
        current_app.logger.error("Configuration error during member addition (%s)", type(exc).__name__)
        return jsonify({"error": "Server configuration error."}), 500


@clubs_bp.patch("/<int:club_id>/members/<int:student_id>")
@roles_required("admin")
def update_club_member_role(club_id: int, student_id: int):
    """Update a student's membership role within a club."""
    data, error_response = _get_json_object()
    if error_response:
        return error_response

    unknown_fields = sorted(set(data.keys()) - _ALLOWED_MEMBER_PATCH_FIELDS)
    if unknown_fields:
        return jsonify(
            {"error": f"Unsupported or disallowed fields: {', '.join(unknown_fields)}"}
        ), 400

    if "role" not in data:
        return jsonify({"error": "Missing required field: role"}), 400

    role, err = _validate_member_role(data["role"])
    if err:
        return jsonify({"error": err}), 400

    try:
        with db_cursor(dictionary=True, commit=True) as cursor:
            cursor.execute(
                """
                SELECT cm.student_id
                FROM Club_Members cm
                INNER JOIN Students s ON cm.student_id = s.user_id
                INNER JOIN Users u ON s.user_id = u.user_id
                WHERE cm.club_id = %s AND cm.student_id = %s AND u.role = 'student'
                FOR UPDATE
                """,
                (club_id, student_id),
            )
            if cursor.fetchone() is None:
                return jsonify({"error": "Club membership not found."}), 404

            cursor.execute(
                """
                UPDATE Club_Members
                SET role = %s
                WHERE club_id = %s AND student_id = %s
                """,
                (role, club_id, student_id),
            )
            member = _fetch_membership(cursor, club_id, student_id)

        return jsonify({"message": "Membership role updated successfully.", "member": member}), 200
    except MySQLError as exc:
        payload, status = map_mysql_error(exc)
        return jsonify(payload), status
    except RuntimeError as exc:
        current_app.logger.error("Configuration error during member role update (%s)", type(exc).__name__)
        return jsonify({"error": "Server configuration error."}), 500


@clubs_bp.delete("/<int:club_id>/members/<int:student_id>")
@roles_required("admin")
def remove_club_member(club_id: int, student_id: int):
    """Remove a student's membership from a club."""
    try:
        with db_cursor(dictionary=True, commit=True) as cursor:
            cursor.execute(
                """
                SELECT cm.student_id
                FROM Club_Members cm
                INNER JOIN Students s ON cm.student_id = s.user_id
                INNER JOIN Users u ON s.user_id = u.user_id
                WHERE cm.club_id = %s AND cm.student_id = %s AND u.role = 'student'
                FOR UPDATE
                """,
                (club_id, student_id),
            )
            if cursor.fetchone() is None:
                return jsonify({"error": "Club membership not found."}), 404

            cursor.execute(
                """
                DELETE FROM Club_Members
                WHERE club_id = %s AND student_id = %s
                """,
                (club_id, student_id),
            )

        return jsonify(
            {
                "message": "Club membership removed successfully.",
                "club_id": club_id,
                "student_id": student_id,
            }
        ), 200
    except MySQLError as exc:
        payload, status = map_mysql_error(exc)
        return jsonify(payload), status
    except RuntimeError as exc:
        current_app.logger.error("Configuration error during member removal (%s)", type(exc).__name__)
        return jsonify({"error": "Server configuration error."}), 500
