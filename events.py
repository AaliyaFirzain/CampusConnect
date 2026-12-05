from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, Optional, Tuple

from flask import Blueprint, current_app, g, jsonify, request
from mysql.connector import Error as MySQLError

from auth import login_required, roles_required
from db import db_cursor, map_mysql_error

events_bp = Blueprint("events", __name__, url_prefix="/api/events")

_ALLOWED_EVENT_FIELDS = {
    "title",
    "description",
    "event_date",
    "venue",
    "max_participants",
    "club_id",
    "organizer_id",
}
_REQUIRED_CREATE_FIELDS = ("title", "event_date", "venue", "max_participants", "organizer_id")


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


def _validate_event_date(value: Any) -> Tuple[Optional[str], Optional[str]]:
    if not isinstance(value, str):
        return None, "'event_date' must be an ISO-8601 datetime string."
    cleaned = value.strip()
    if not cleaned:
        return None, "'event_date' cannot be empty."
    try:
        parsed = datetime.fromisoformat(cleaned)
    except ValueError:
        return None, "'event_date' must be a valid ISO-8601 datetime (e.g., '2026-12-20T10:00:00')."
    if parsed.tzinfo is not None:
        return None, "'event_date' must not include a timezone offset."
    return parsed.strftime("%Y-%m-%d %H:%M:%S"), None


def _validate_organizer_exists(cursor, organizer_id: int) -> Optional[Tuple[Any, int]]:
    cursor.execute("SELECT role FROM Users WHERE user_id = %s", (organizer_id,))
    user = cursor.fetchone()
    if user is None:
        return jsonify({"error": "Organizer user not found."}), 404
    if user["role"] != "organizer":
        return jsonify({"error": "Specified user does not have the 'organizer' role."}), 400
    return None


def _validate_club_exists(cursor, club_id: int) -> Optional[Tuple[Any, int]]:
    cursor.execute("SELECT club_id FROM Clubs WHERE club_id = %s", (club_id,))
    if cursor.fetchone() is None:
        return jsonify({"error": "Club not found."}), 404
    return None


def _fetch_event_by_id(cursor, event_id: int) -> Optional[Dict[str, Any]]:
    cursor.execute(
        """
        SELECT
            e.event_id,
            e.title,
            e.description,
            e.event_date,
            e.venue,
            e.max_participants,
            e.club_id,
            c.club_name,
            e.organizer_id,
            u.name AS organizer_name,
            COALESCE(reg_stats.confirmed_registrations, 0) AS confirmed_registrations,
            GREATEST(
                CAST(e.max_participants AS SIGNED) - COALESCE(reg_stats.confirmed_registrations, 0),
                0
            ) AS available_seats,
            COALESCE(reg_stats.pending_registrations, 0) AS pending_registrations,
            COALESCE(reg_stats.cancelled_registrations, 0) AS cancelled_registrations,
            COALESCE(reg_stats.total_registrations, 0) AS total_registrations,
            e.created_at
        FROM Events e
        LEFT JOIN Clubs c ON e.club_id = c.club_id
        INNER JOIN Users u ON e.organizer_id = u.user_id
        LEFT JOIN (
            SELECT
                event_id,
                COUNT(CASE WHEN status = 'Confirmed' THEN 1 END) AS confirmed_registrations,
                COUNT(CASE WHEN status = 'Pending' THEN 1 END) AS pending_registrations,
                COUNT(CASE WHEN status = 'Cancelled' THEN 1 END) AS cancelled_registrations,
                COUNT(*) AS total_registrations
            FROM Registrations
            GROUP BY event_id
        ) reg_stats ON e.event_id = reg_stats.event_id
        WHERE e.event_id = %s
        """,
        (event_id,),
    )
    row = cursor.fetchone()
    if row is None:
        return None

    serialized = _serialize_row(row)
    serialized["registration_summary"] = {
        "confirmed": serialized.pop("confirmed_registrations"),
        "pending": serialized.pop("pending_registrations"),
        "cancelled": serialized.pop("cancelled_registrations"),
        "total": serialized.pop("total_registrations"),
    }
    serialized["confirmed_registrations"] = serialized["registration_summary"]["confirmed"]
    return serialized


@events_bp.get("")
@login_required
def list_events():
    """List events with club name, organizer name, confirmed registration count, and available seats."""
    raw_club_id = request.args.get("club_id", type=str)
    raw_upcoming = request.args.get("upcoming", type=str)

    conditions = []
    params = []

    if raw_club_id is not None and raw_club_id.strip():
        try:
            club_id_val = int(raw_club_id.strip())
        except ValueError:
            return jsonify({"error": "'club_id' query parameter must be a positive integer."}), 400
        if club_id_val <= 0:
            return jsonify({"error": "'club_id' query parameter must be a positive integer."}), 400
        conditions.append("e.club_id = %s")
        params.append(club_id_val)

    if raw_upcoming is not None and raw_upcoming.strip():
        upcoming_flag = raw_upcoming.strip().lower()
        if upcoming_flag not in ("true", "false"):
            return jsonify({"error": "'upcoming' query parameter must be 'true' or 'false'."}), 400
        if upcoming_flag == "true":
            conditions.append("e.event_date >= NOW()")

    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    query = f"""
        SELECT
            e.event_id,
            e.title,
            e.description,
            e.event_date,
            e.venue,
            e.max_participants,
            e.club_id,
            c.club_name,
            u.name AS organizer_name,
            COALESCE(reg_stats.confirmed_registrations, 0) AS confirmed_registrations,
            GREATEST(
                CAST(e.max_participants AS SIGNED) - COALESCE(reg_stats.confirmed_registrations, 0),
                0
            ) AS available_seats,
            e.created_at
        FROM Events e
        LEFT JOIN Clubs c ON e.club_id = c.club_id
        INNER JOIN Users u ON e.organizer_id = u.user_id
        LEFT JOIN (
            SELECT
                event_id,
                COUNT(CASE WHEN status = 'Confirmed' THEN 1 END) AS confirmed_registrations
            FROM Registrations
            GROUP BY event_id
        ) reg_stats ON e.event_id = reg_stats.event_id
        {where_clause}
        ORDER BY e.event_date ASC, e.event_id ASC
    """

    try:
        with db_cursor(dictionary=True) as cursor:
            cursor.execute(query, tuple(params))
            rows = [_serialize_row(row) for row in cursor.fetchall()]
        return jsonify({"events": rows, "count": len(rows)}), 200
    except MySQLError as exc:
        payload, status = map_mysql_error(exc)
        return jsonify(payload), status
    except RuntimeError as exc:
        current_app.logger.error("Configuration error during event listing (%s)", type(exc).__name__)
        return jsonify({"error": "Server configuration error."}), 500


@events_bp.get("/<int:event_id>")
@login_required
def get_event(event_id: int):
    """Fetch one event's details (registrations list visible only to admin or owning organizer)."""
    try:
        with db_cursor(dictionary=True) as cursor:
            event = _fetch_event_by_id(cursor, event_id)
            if event is None:
                return jsonify({"error": "Event not found."}), 404

            can_view_registrations = (
                g.current_user["role"] == "admin"
                or (
                    g.current_user["role"] == "organizer"
                    and event["organizer_id"] == g.current_user["user_id"]
                )
            )
            if can_view_registrations:
                cursor.execute(
                    """
                    SELECT
                        r.registration_id,
                        u.name AS student_name,
                        r.status,
                        r.registration_date
                    FROM Registrations r
                    INNER JOIN Students s ON r.student_id = s.user_id
                    INNER JOIN Users u ON s.user_id = u.user_id
                    WHERE r.event_id = %s
                    ORDER BY r.registration_date DESC, r.registration_id DESC
                    """,
                    (event_id,),
                )
                event["registrations"] = [_serialize_row(row) for row in cursor.fetchall()]

        return jsonify({"event": event}), 200
    except MySQLError as exc:
        payload, status = map_mysql_error(exc)
        return jsonify(payload), status
    except RuntimeError as exc:
        current_app.logger.error("Configuration error during event fetch (%s)", type(exc).__name__)
        return jsonify({"error": "Server configuration error."}), 500


@events_bp.post("")
@roles_required("admin", "organizer")
def create_event():
    """
    Create a new event.

    Admins must supply organizer_id (verified as role='organizer').
    Organizers always have organizer_id taken from the authenticated session.
    An organizer request that includes organizer_id is rejected with 403 Forbidden.
    """
    data, error_response = _get_json_object()
    if error_response:
        return error_response

    unknown_fields = sorted(set(data.keys()) - _ALLOWED_EVENT_FIELDS)
    if unknown_fields:
        return jsonify(
            {"error": f"Unsupported or disallowed fields: {', '.join(unknown_fields)}"}
        ), 400

    if g.current_user["role"] == "organizer":
        if "organizer_id" in data:
            return jsonify(
                {"error": "Organizers cannot supply organizer_id; identity is derived from session."}
            ), 403
        required_fields = ("title", "event_date", "venue", "max_participants")
    else:
        required_fields = _REQUIRED_CREATE_FIELDS

    missing = [field for field in required_fields if field not in data]
    if missing:
        return jsonify({"error": f"Missing required fields: {', '.join(missing)}"}), 400

    title, err = _validate_non_empty_str(data["title"], "title", 150)
    if err:
        return jsonify({"error": err}), 400

    description, err = _validate_optional_str(data.get("description"), "description")
    if err:
        return jsonify({"error": err}), 400

    event_date, err = _validate_event_date(data["event_date"])
    if err:
        return jsonify({"error": err}), 400

    venue, err = _validate_non_empty_str(data["venue"], "venue", 100)
    if err:
        return jsonify({"error": err}), 400

    max_participants, err = _validate_positive_int(data["max_participants"], "max_participants")
    if err:
        return jsonify({"error": err}), 400

    if g.current_user["role"] == "organizer":
        organizer_id = g.current_user["user_id"]
    else:
        organizer_id, err = _validate_positive_int(data["organizer_id"], "organizer_id")
        if err:
            return jsonify({"error": err}), 400

    club_id = data.get("club_id")
    if club_id is not None:
        club_id, err = _validate_positive_int(club_id, "club_id")
        if err:
            return jsonify({"error": err}), 400

    try:
        with db_cursor(dictionary=True, commit=True) as cursor:
            org_error = _validate_organizer_exists(cursor, organizer_id)
            if org_error:
                return org_error

            if club_id is not None:
                club_error = _validate_club_exists(cursor, club_id)
                if club_error:
                    return club_error

            cursor.execute(
                """
                INSERT INTO Events (
                    title,
                    description,
                    event_date,
                    venue,
                    max_participants,
                    club_id,
                    organizer_id
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (title, description, event_date, venue, max_participants, club_id, organizer_id),
            )
            event_id = cursor.lastrowid
            event = _fetch_event_by_id(cursor, event_id)

        return jsonify({"message": "Event created successfully.", "event": event}), 201
    except MySQLError as exc:
        payload, status = map_mysql_error(exc)
        return jsonify(payload), status
    except RuntimeError as exc:
        current_app.logger.error("Configuration error during event creation (%s)", type(exc).__name__)
        return jsonify({"error": "Server configuration error."}), 500


@events_bp.put("/<int:event_id>")
@roles_required("admin", "organizer")
def update_event(event_id: int):
    """
    Partially update an event transactionally (admin or owning organizer).

    Locks the event row with SELECT ... FOR UPDATE before checking ownership
    and counting Confirmed registrations.
    """
    data, error_response = _get_json_object()
    if error_response:
        return error_response

    if not data:
        return jsonify({"error": "At least one updatable field must be provided."}), 400

    unknown_fields = sorted(set(data.keys()) - _ALLOWED_EVENT_FIELDS)
    if unknown_fields:
        return jsonify(
            {"error": f"Unsupported or disallowed fields: {', '.join(unknown_fields)}"}
        ), 400

    if g.current_user["role"] == "organizer" and "organizer_id" in data:
        if data["organizer_id"] != g.current_user["user_id"]:
            return jsonify(
                {"error": "Forbidden: organizers cannot reassign event ownership."}
            ), 403

    updates: Dict[str, Any] = {}

    if "title" in data:
        val, err = _validate_non_empty_str(data["title"], "title", 150)
        if err:
            return jsonify({"error": err}), 400
        updates["title"] = val

    if "description" in data:
        val, err = _validate_optional_str(data["description"], "description")
        if err:
            return jsonify({"error": err}), 400
        updates["description"] = val

    if "event_date" in data:
        val, err = _validate_event_date(data["event_date"])
        if err:
            return jsonify({"error": err}), 400
        updates["event_date"] = val

    if "venue" in data:
        val, err = _validate_non_empty_str(data["venue"], "venue", 100)
        if err:
            return jsonify({"error": err}), 400
        updates["venue"] = val

    if "max_participants" in data:
        val, err = _validate_positive_int(data["max_participants"], "max_participants")
        if err:
            return jsonify({"error": err}), 400
        updates["max_participants"] = val

    if "club_id" in data:
        if data["club_id"] is None:
            updates["club_id"] = None
        else:
            val, err = _validate_positive_int(data["club_id"], "club_id")
            if err:
                return jsonify({"error": err}), 400
            updates["club_id"] = val

    if "organizer_id" in data:
        val, err = _validate_positive_int(data["organizer_id"], "organizer_id")
        if err:
            return jsonify({"error": err}), 400
        updates["organizer_id"] = val

    try:
        with db_cursor(dictionary=True, commit=True) as cursor:
            cursor.execute(
                """
                SELECT event_id, max_participants, organizer_id
                FROM Events
                WHERE event_id = %s
                FOR UPDATE
                """,
                (event_id,),
            )
            event_row = cursor.fetchone()
            if event_row is None:
                return jsonify({"error": "Event not found."}), 404

            if (
                g.current_user["role"] == "organizer"
                and event_row["organizer_id"] != g.current_user["user_id"]
            ):
                return jsonify(
                    {"error": "Forbidden: you can only update events you own."}
                ), 403

            if "max_participants" in updates:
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
                if updates["max_participants"] < confirmed_count:
                    return jsonify(
                        {
                            "error": (
                                f"Cannot reduce max_participants below current confirmed "
                                f"registrations ({confirmed_count})."
                            )
                        }
                    ), 409

            if "organizer_id" in updates:
                org_error = _validate_organizer_exists(cursor, updates["organizer_id"])
                if org_error:
                    return org_error

            if "club_id" in updates and updates["club_id"] is not None:
                club_error = _validate_club_exists(cursor, updates["club_id"])
                if club_error:
                    return club_error

            set_clause = ", ".join(f"{col} = %s" for col in updates)
            cursor.execute(
                f"UPDATE Events SET {set_clause} WHERE event_id = %s",
                tuple(updates.values()) + (event_id,),
            )
            event = _fetch_event_by_id(cursor, event_id)

        return jsonify({"message": "Event updated successfully.", "event": event}), 200
    except MySQLError as exc:
        payload, status = map_mysql_error(exc)
        return jsonify(payload), status
    except RuntimeError as exc:
        current_app.logger.error("Configuration error during event update (%s)", type(exc).__name__)
        return jsonify({"error": "Server configuration error."}), 500


@events_bp.delete("/<int:event_id>")
@roles_required("admin", "organizer")
def delete_event(event_id: int):
    """
    Delete an event safely (admin or owning organizer) while respecting
    Registrations.event_id ON DELETE RESTRICT.
    """
    try:
        with db_cursor(dictionary=True, commit=True) as cursor:
            cursor.execute(
                "SELECT event_id, organizer_id FROM Events WHERE event_id = %s FOR UPDATE",
                (event_id,),
            )
            event_row = cursor.fetchone()
            if event_row is None:
                return jsonify({"error": "Event not found."}), 404

            if (
                g.current_user["role"] == "organizer"
                and event_row["organizer_id"] != g.current_user["user_id"]
            ):
                return jsonify(
                    {"error": "Forbidden: you can only delete events you own."}
                ), 403

            cursor.execute(
                "SELECT COUNT(*) AS reg_count FROM Registrations WHERE event_id = %s",
                (event_id,),
            )
            if int(cursor.fetchone()["reg_count"]) > 0:
                return jsonify(
                    {"error": "Cannot delete event because registrations exist for this event."}
                ), 409

            cursor.execute("DELETE FROM Events WHERE event_id = %s", (event_id,))

        return jsonify({"message": "Event deleted successfully.", "event_id": event_id}), 200
    except MySQLError as exc:
        payload, status = map_mysql_error(exc)
        return jsonify(payload), status
    except RuntimeError as exc:
        current_app.logger.error("Configuration error during event deletion (%s)", type(exc).__name__)
        return jsonify({"error": "Server configuration error."}), 500
