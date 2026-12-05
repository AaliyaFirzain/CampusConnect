from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, Optional, Tuple

from flask import Blueprint, current_app, g, jsonify, request
from mysql.connector import Error as MySQLError

from auth import login_required, roles_required
from db import db_cursor, map_mysql_error

registrations_bp = Blueprint("registrations", __name__, url_prefix="/api/registrations")

_ALLOWED_CREATE_FIELDS = {"student_id", "event_id", "status"}
_ALLOWED_PATCH_FIELDS = {"status"}
_VALID_STATUSES = {"Pending", "Confirmed", "Cancelled"}
_VALID_CREATE_STATUSES = {"Pending", "Confirmed"}


def _serialize_row(row: Dict[str, Any]) -> Dict[str, Any]:
    """Convert date, datetime, and Decimal values in a dictionary row to JSON-safe types."""
    serialized = {}
    for key, value in row.items():
        if isinstance(value, (datetime, date)):
            serialized[key] = value.isoformat()
        elif isinstance(value, Decimal):
            serialized[key] = int(value)
        else:
            serialized[key] = value
    return serialized


def _to_public_registration(row: Dict[str, Any]) -> Dict[str, Any]:
    """Remove internal/sensitive student identifiers before returning registration JSON."""
    return {
        key: value
        for key, value in row.items()
        if key not in ("student_id", "roll_number")
    }


def _get_json_object() -> Tuple[Optional[Dict[str, Any]], Optional[Tuple[Any, int]]]:
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return None, (jsonify({"error": "Request body must be a valid JSON object."}), 400)
    return data, None


def _validate_positive_int(value: Any, field_name: str) -> Tuple[Optional[int], Optional[str]]:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        return None, f"'{field_name}' must be a positive integer."
    return value, None


def _validate_status(value: Any, allowed: set) -> Tuple[Optional[str], Optional[str]]:
    if not isinstance(value, str):
        allowed_list = ", ".join(sorted(allowed))
        return None, f"'status' must be one of: {allowed_list}."
    cleaned = value.strip()
    if cleaned not in allowed:
        allowed_list = ", ".join(sorted(allowed))
        return None, f"'status' must be one of: {allowed_list}."
    return cleaned, None


def _fetch_registration_by_id(cursor, registration_id: int) -> Optional[Dict[str, Any]]:
    cursor.execute(
        """
        SELECT
            r.registration_id,
            r.student_id,
            u.name AS student_name,
            s.roll_number,
            r.event_id,
            e.title AS event_title,
            e.event_date,
            e.venue,
            r.status,
            r.registration_date
        FROM Registrations r
        INNER JOIN Students s ON r.student_id = s.user_id
        INNER JOIN Users u ON s.user_id = u.user_id
        INNER JOIN Events e ON r.event_id = e.event_id
        WHERE r.registration_id = %s
        """,
        (registration_id,),
    )
    row = cursor.fetchone()
    return _serialize_row(row) if row is not None else None


@registrations_bp.get("")
@login_required
def list_registrations():
    """
    List registrations scoped by caller role:
    - admin: all registrations (optional student_id/event_id/status filters)
    - organizer: registrations only for events they own
    - student: only their own registrations
    """
    raw_student_id = request.args.get("student_id", type=str)
    raw_event_id = request.args.get("event_id", type=str)
    raw_status = request.args.get("status", type=str)

    conditions = []
    params = []

    if raw_student_id is not None and raw_student_id.strip():
        try:
            student_id_val = int(raw_student_id.strip())
        except ValueError:
            return jsonify({"error": "'student_id' query parameter must be a positive integer."}), 400
        if student_id_val <= 0:
            return jsonify({"error": "'student_id' query parameter must be a positive integer."}), 400
        if g.current_user["role"] == "student" and student_id_val != g.current_user["user_id"]:
            return jsonify(
                {"error": "Forbidden: students can only view their own registrations."}
            ), 403
        conditions.append("r.student_id = %s")
        params.append(student_id_val)

    event_id_val = None
    if raw_event_id is not None and raw_event_id.strip():
        try:
            event_id_val = int(raw_event_id.strip())
        except ValueError:
            return jsonify({"error": "'event_id' query parameter must be a positive integer."}), 400
        if event_id_val <= 0:
            return jsonify({"error": "'event_id' query parameter must be a positive integer."}), 400
        conditions.append("r.event_id = %s")
        params.append(event_id_val)

    if raw_status is not None and raw_status.strip():
        status_val = raw_status.strip()
        if status_val not in _VALID_STATUSES:
            return jsonify(
                {"error": "'status' query parameter must be 'Pending', 'Confirmed', or 'Cancelled'."}
            ), 400
        conditions.append("r.status = %s")
        params.append(status_val)

    role = g.current_user["role"]
    if role == "student" and not (raw_student_id is not None and raw_student_id.strip()):
        conditions.append("r.student_id = %s")
        params.append(g.current_user["user_id"])
    elif role == "organizer":
        conditions.append("e.organizer_id = %s")
        params.append(g.current_user["user_id"])

    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    query = f"""
        SELECT
            r.registration_id,
            u.name AS student_name,
            r.event_id,
            e.title AS event_title,
            e.event_date,
            e.venue,
            r.status,
            r.registration_date
        FROM Registrations r
        INNER JOIN Students s ON r.student_id = s.user_id
        INNER JOIN Users u ON s.user_id = u.user_id
        INNER JOIN Events e ON r.event_id = e.event_id
        {where_clause}
        ORDER BY r.registration_date DESC, r.registration_id DESC
    """

    try:
        with db_cursor(dictionary=True) as cursor:
            if role == "organizer" and event_id_val is not None:
                cursor.execute(
                    "SELECT organizer_id FROM Events WHERE event_id = %s",
                    (event_id_val,),
                )
                ev = cursor.fetchone()
                if ev is not None and ev["organizer_id"] != g.current_user["user_id"]:
                    return jsonify(
                        {"error": "Forbidden: you can only view registrations for your own events."}
                    ), 403
            cursor.execute(query, tuple(params))
            rows = [_to_public_registration(_serialize_row(row)) for row in cursor.fetchall()]
        return jsonify({"registrations": rows, "count": len(rows)}), 200
    except MySQLError as exc:
        payload, status = map_mysql_error(exc)
        return jsonify(payload), status
    except RuntimeError as exc:
        current_app.logger.error(
            "Configuration error during registration listing (%s)", type(exc).__name__
        )
        return jsonify({"error": "Server configuration error."}), 500


@registrations_bp.get("/<int:registration_id>")
@login_required
def get_registration(registration_id: int):
    """Fetch a single registration (admin, owning student, or owning event organizer)."""
    try:
        with db_cursor(dictionary=True) as cursor:
            registration = _fetch_registration_by_id(cursor, registration_id)
            if registration is None:
                return jsonify({"error": "Registration not found."}), 404

            role = g.current_user["role"]
            if role == "student" and registration["student_id"] != g.current_user["user_id"]:
                return jsonify(
                    {"error": "Forbidden: you can only view your own registrations."}
                ), 403
            if role == "organizer":
                cursor.execute(
                    "SELECT organizer_id FROM Events WHERE event_id = %s",
                    (registration["event_id"],),
                )
                ev = cursor.fetchone()
                if ev is None or ev["organizer_id"] != g.current_user["user_id"]:
                    return jsonify(
                        {
                            "error": (
                                "Forbidden: you can only view registrations for your own events."
                            )
                        }
                    ), 403
        return jsonify({"registration": _to_public_registration(registration)}), 200
    except MySQLError as exc:
        payload, status = map_mysql_error(exc)
        return jsonify(payload), status
    except RuntimeError as exc:
        current_app.logger.error(
            "Configuration error during registration fetch (%s)", type(exc).__name__
        )
        return jsonify({"error": "Server configuration error."}), 500


@registrations_bp.post("")
@roles_required("admin", "student")
def create_registration():
    """
    Register a verified student for an event inside a transaction.

    Students can register only themselves (student_id derived from g.current_user)
    and cannot directly supply a registration status.
    Verifies the student exists, then locks the Events row using SELECT ... FOR UPDATE
    before checking existing registrations and Confirmed capacity to prevent overbooking.
    Reactivates an existing Cancelled row instead of inserting a duplicate.
    """
    data, error_response = _get_json_object()
    if error_response:
        return error_response

    unknown_fields = sorted(set(data.keys()) - _ALLOWED_CREATE_FIELDS)
    if unknown_fields:
        return jsonify(
            {"error": f"Unsupported or disallowed fields: {', '.join(unknown_fields)}"}
        ), 400

    if g.current_user["role"] == "student":
        if "student_id" in data:
            return jsonify(
                {"error": "Forbidden: students cannot supply 'student_id'; identity is derived from session."}
            ), 403
        if "status" in data:
            return jsonify(
                {"error": "Forbidden: students cannot directly set registration status."}
            ), 403
        if "event_id" not in data:
            return jsonify({"error": "Missing required fields: event_id"}), 400
        student_id = g.current_user["user_id"]
        target_status = "Confirmed"
    else:
        missing = [field for field in ("student_id", "event_id") if field not in data]
        if missing:
            return jsonify({"error": f"Missing required fields: {', '.join(missing)}"}), 400

        student_id, err = _validate_positive_int(data["student_id"], "student_id")
        if err:
            return jsonify({"error": err}), 400

        target_status = "Confirmed"
        if "status" in data:
            target_status, err = _validate_status(data["status"], _VALID_CREATE_STATUSES)
            if err:
                return jsonify({"error": err}), 400

    event_id, err = _validate_positive_int(data["event_id"], "event_id")
    if err:
        return jsonify({"error": err}), 400

    try:
        with db_cursor(dictionary=True, commit=True) as cursor:
            # Verify student_id belongs to an actual Students row and Users.role = 'student'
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

            # Lock the Events row next (consistent lock order: Events -> Registrations)
            cursor.execute(
                "SELECT event_id, max_participants FROM Events WHERE event_id = %s FOR UPDATE",
                (event_id,),
            )
            event = cursor.fetchone()
            if event is None:
                return jsonify({"error": "Event not found."}), 404

            # Lock any existing registration for (student_id, event_id)
            cursor.execute(
                """
                SELECT registration_id, status
                FROM Registrations
                WHERE student_id = %s AND event_id = %s
                FOR UPDATE
                """,
                (student_id, event_id),
            )
            existing = cursor.fetchone()

            if existing is not None and existing["status"] in ("Confirmed", "Pending"):
                return jsonify(
                    {
                        "error": (
                            f"Student already has a {existing['status']} registration "
                            f"for this event."
                        )
                    }
                ), 409

            if target_status == "Confirmed":
                cursor.execute(
                    """
                    SELECT COUNT(*) AS confirmed_count
                    FROM Registrations
                    WHERE event_id = %s AND status = 'Confirmed'
                    FOR UPDATE
                    """,
                    (event_id,),
                )
                confirmed_count = int(cursor.fetchone()["confirmed_count"])
                if confirmed_count >= int(event["max_participants"]):
                    return jsonify(
                        {"error": "Event is full. Maximum participant capacity reached."}
                    ), 409

            if existing is not None and existing["status"] == "Cancelled":
                registration_id = existing["registration_id"]
                cursor.execute(
                    """
                    UPDATE Registrations
                    SET status = %s, registration_date = CURRENT_TIMESTAMP
                    WHERE registration_id = %s
                    """,
                    (target_status, registration_id),
                )
                message = "Cancelled registration reactivated successfully."
                status_code = 200
            else:
                cursor.execute(
                    """
                    INSERT INTO Registrations (student_id, event_id, status)
                    VALUES (%s, %s, %s)
                    """,
                    (student_id, event_id, target_status),
                )
                registration_id = cursor.lastrowid
                message = "Registration created successfully."
                status_code = 201

            registration = _fetch_registration_by_id(cursor, registration_id)

        return jsonify({"message": message, "registration": _to_public_registration(registration)}), status_code
    except MySQLError as exc:
        payload, status = map_mysql_error(exc)
        return jsonify(payload), status
    except RuntimeError as exc:
        current_app.logger.error(
            "Configuration error during registration creation (%s)", type(exc).__name__
        )
        return jsonify({"error": "Server configuration error."}), 500


@registrations_bp.patch("/<int:registration_id>")
@login_required
def update_registration_status(registration_id: int):
    """
    Update a registration's status inside a transaction.

    - admin: any registration, any valid status
    - organizer: registrations for events they own, any valid status
    - student: own registrations only, restricted to status='Cancelled'

    Maintains consistent lock ordering (Events -> Registrations):
    1. Non-locking SELECT to discover event_id (and check preliminary ownership).
    2. Lock Events row with FOR UPDATE.
    3. Lock Registrations row with FOR UPDATE and recheck ownership & event_id.
    4. Check Confirmed capacity only when transitioning from Pending/Cancelled to Confirmed.
    """
    data, error_response = _get_json_object()
    if error_response:
        return error_response

    unknown_fields = sorted(set(data.keys()) - _ALLOWED_PATCH_FIELDS)
    if unknown_fields:
        return jsonify(
            {"error": f"Unsupported or disallowed fields: {', '.join(unknown_fields)}"}
        ), 400

    if "status" not in data:
        return jsonify({"error": "Missing required field: status"}), 400

    new_status, err = _validate_status(data["status"], _VALID_STATUSES)
    if err:
        return jsonify({"error": err}), 400

    role = g.current_user["role"]
    current_user_id = g.current_user["user_id"]

    if role == "student" and new_status != "Cancelled":
        return jsonify(
            {"error": "Forbidden: students can only cancel their own registrations."}
        ), 403

    try:
        with db_cursor(dictionary=True, commit=True) as cursor:
            # 1. Non-locking lookup to discover event_id and check preliminary ownership
            cursor.execute(
                """
                SELECT r.event_id, r.student_id, e.organizer_id
                FROM Registrations r
                INNER JOIN Events e ON r.event_id = e.event_id
                WHERE r.registration_id = %s
                """,
                (registration_id,),
            )
            lookup = cursor.fetchone()
            if lookup is None:
                return jsonify({"error": "Registration not found."}), 404

            if role == "student" and lookup["student_id"] != current_user_id:
                return jsonify(
                    {"error": "Forbidden: you can only modify your own registrations."}
                ), 403
            if role == "organizer" and lookup["organizer_id"] != current_user_id:
                return jsonify(
                    {"error": "Forbidden: you can only manage registrations for your own events."}
                ), 403

            event_id = lookup["event_id"]

            # 2. Lock Events row first
            cursor.execute(
                "SELECT event_id, max_participants, organizer_id FROM Events WHERE event_id = %s FOR UPDATE",
                (event_id,),
            )
            event = cursor.fetchone()
            if event is None:
                return jsonify({"error": "Associated event not found."}), 404

            # 3. Lock Registrations row and recheck existence, ownership & matching event_id
            cursor.execute(
                """
                SELECT registration_id, student_id, event_id, status
                FROM Registrations
                WHERE registration_id = %s
                FOR UPDATE
                """,
                (registration_id,),
            )
            reg = cursor.fetchone()
            if reg is None:
                return jsonify({"error": "Registration not found."}), 404
            if reg["event_id"] != event["event_id"]:
                return jsonify({"error": "Registration event mismatch; please retry."}), 409
    
            if role == "student" and reg["student_id"] != current_user_id:
                return jsonify(
                    {"error": "Forbidden: you can only modify your own registrations."}
                ), 403
            if role == "organizer" and event["organizer_id"] != current_user_id:
                return jsonify(
                    {"error": "Forbidden: you can only manage registrations for your own events."}
                ), 403

            current_status = reg["status"]

            # 4. Only check capacity when transitioning into Confirmed
            if current_status != "Confirmed" and new_status == "Confirmed":
                cursor.execute(
                    """
                    SELECT COUNT(*) AS confirmed_count
                    FROM Registrations
                    WHERE event_id = %s AND status = 'Confirmed'
                    FOR UPDATE
                    """,
                    (event_id,),
                )
                confirmed_count = int(cursor.fetchone()["confirmed_count"])
                if confirmed_count >= int(event["max_participants"]):
                    return jsonify(
                        {"error": "Cannot confirm registration because the event is full."}
                    ), 409

            if current_status != new_status:
                cursor.execute(
                    """
                    UPDATE Registrations
                    SET status = %s
                    WHERE registration_id = %s
                    """,
                    (new_status, registration_id),
                )
                message = "Registration status updated successfully."
            else:
                message = f"Registration status is already '{new_status}'."

            registration = _fetch_registration_by_id(cursor, registration_id)

        return jsonify({"message": message, "registration": _to_public_registration(registration)}), 200
    except MySQLError as exc:
        payload, status = map_mysql_error(exc)
        return jsonify(payload), status
    except RuntimeError as exc:
        current_app.logger.error(
            "Configuration error during registration status update (%s)", type(exc).__name__
        )
        return jsonify({"error": "Server configuration error."}), 500


@registrations_bp.delete("/<int:registration_id>")
@login_required
def delete_registration(registration_id: int):
    """
    Delete a Pending or Cancelled registration (admin, owning organizer, or owning student).
    Rejects direct deletion of Confirmed registrations with 409 Conflict.
    Maintains lock order: Events -> Registrations.
    """
    role = g.current_user["role"]
    current_user_id = g.current_user["user_id"]

    try:
        with db_cursor(dictionary=True, commit=True) as cursor:
            cursor.execute(
                """
                SELECT r.event_id, r.student_id, e.organizer_id
                FROM Registrations r
                INNER JOIN Events e ON r.event_id = e.event_id
                WHERE r.registration_id = %s
                """,
                (registration_id,),
            )
            lookup = cursor.fetchone()
            if lookup is None:
                return jsonify({"error": "Registration not found."}), 404

            if role == "student" and lookup["student_id"] != current_user_id:
                return jsonify(
                    {"error": "Forbidden: you can only delete your own registrations."}
                ), 403
            if role == "organizer" and lookup["organizer_id"] != current_user_id:
                return jsonify(
                    {"error": "Forbidden: you can only manage registrations for your own events."}
                ), 403

            cursor.execute(
                "SELECT event_id, organizer_id FROM Events WHERE event_id = %s FOR UPDATE",
                (lookup["event_id"],),
            )
            event = cursor.fetchone()
            if event is None:
                return jsonify({"error": "Associated event not found."}), 404

            cursor.execute(
                """
                SELECT registration_id, student_id, event_id, status
                FROM Registrations
                WHERE registration_id = %s
                FOR UPDATE
                """,
                (registration_id,),
            )
            reg = cursor.fetchone()
            if reg is None:
                return jsonify({"error": "Registration not found."}), 404
            if reg["event_id"] != event["event_id"]:
                return jsonify({"error": "Registration event mismatch; please retry."}), 409

            if role == "student" and reg["student_id"] != current_user_id:
                return jsonify(
                    {"error": "Forbidden: you can only delete your own registrations."}
                ), 403
            if role == "organizer" and event["organizer_id"] != current_user_id:
                return jsonify(
                    {"error": "Forbidden: you can only manage registrations for your own events."}
                ), 403

            if reg["status"] == "Confirmed":
                return jsonify(
                    {
                        "error": (
                            "Cannot delete a Confirmed registration. "
                            "Cancel it via PATCH before deleting."
                        )
                    }
                ), 409

            cursor.execute(
                "DELETE FROM Registrations WHERE registration_id = %s",
                (registration_id,),
            )

        return jsonify(
            {
                "message": "Registration deleted successfully.",
                "registration_id": registration_id,
            }
        ), 200
    except MySQLError as exc:
        payload, status = map_mysql_error(exc)
        return jsonify(payload), status
    except RuntimeError as exc:
        current_app.logger.error(
            "Configuration error during registration deletion (%s)", type(exc).__name__
        )
        return jsonify({"error": "Server configuration error."}), 500
