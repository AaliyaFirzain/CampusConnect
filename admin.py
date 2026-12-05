from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict

from flask import Blueprint, current_app, jsonify
from mysql.connector import Error as MySQLError

from auth import roles_required
from db import db_cursor, map_mysql_error

admin_bp = Blueprint("admin", __name__, url_prefix="/api/admin")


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


@admin_bp.get("/dashboard")
@roles_required("admin")
def get_dashboard_stats():
    """Return overall system statistics across Students, Clubs, Events, and Registrations."""
    query = """
        SELECT
            (
                SELECT COUNT(*)
                FROM Students s
                INNER JOIN Users u ON s.user_id = u.user_id
                WHERE u.role = 'student'
            ) AS total_students,
            (SELECT COUNT(*) FROM Clubs) AS total_clubs,
            (SELECT COUNT(*) FROM Events) AS total_events,
            (SELECT COUNT(*) FROM Events WHERE event_date >= NOW()) AS upcoming_events,
            (SELECT COUNT(*) FROM Registrations) AS total_registrations,
            (SELECT COUNT(*) FROM Registrations WHERE status = 'Confirmed') AS confirmed_registrations
    """

    try:
        with db_cursor(dictionary=True) as cursor:
            cursor.execute(query)
            row = cursor.fetchone()
            dashboard = _serialize_row(row) if row is not None else {
                "total_students": 0,
                "total_clubs": 0,
                "total_events": 0,
                "upcoming_events": 0,
                "total_registrations": 0,
                "confirmed_registrations": 0,
            }
        return jsonify({"dashboard": dashboard}), 200
    except MySQLError as exc:
        payload, status = map_mysql_error(exc)
        return jsonify(payload), status
    except RuntimeError as exc:
        current_app.logger.error(
            "Configuration error during admin dashboard fetch (%s)", type(exc).__name__
        )
        return jsonify({"error": "Server configuration error."}), 500


@admin_bp.get("/reports/events")
@roles_required("admin")
def get_events_report():
    """Return event-wise registration status breakdown, capacity, and available seats."""
    query = """
        SELECT
            e.event_id,
            e.title,
            e.event_date,
            e.venue,
            e.club_id,
            c.club_name,
            e.organizer_id,
            u.name AS organizer_name,
            e.max_participants,
            COALESCE(reg_stats.confirmed_registrations, 0) AS confirmed_registrations,
            COALESCE(reg_stats.pending_registrations, 0) AS pending_registrations,
            COALESCE(reg_stats.cancelled_registrations, 0) AS cancelled_registrations,
            COALESCE(reg_stats.total_registrations, 0) AS total_registrations,
            GREATEST(
                CAST(e.max_participants AS SIGNED) - COALESCE(reg_stats.confirmed_registrations, 0),
                0
            ) AS available_seats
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
        ORDER BY e.event_date ASC, e.event_id ASC
    """

    try:
        with db_cursor(dictionary=True) as cursor:
            cursor.execute(query)
            rows = [_serialize_row(row) for row in cursor.fetchall()]
        return jsonify({"events": rows, "count": len(rows)}), 200
    except MySQLError as exc:
        payload, status = map_mysql_error(exc)
        return jsonify(payload), status
    except RuntimeError as exc:
        current_app.logger.error(
            "Configuration error during admin events report (%s)", type(exc).__name__
        )
        return jsonify({"error": "Server configuration error."}), 500


@admin_bp.get("/reports/clubs")
@roles_required("admin")
def get_clubs_report():
    """Return club-wise membership counts and event counts without join inflation."""
    query = """
        SELECT
            c.club_id,
            c.club_name,
            c.description,
            c.faculty_incharge,
            c.created_at,
            COALESCE(member_stats.member_count, 0) AS member_count,
            COALESCE(event_stats.event_count, 0) AS event_count
        FROM Clubs c
        LEFT JOIN (
            SELECT
                cm.club_id,
                COUNT(*) AS member_count
            FROM Club_Members cm
            INNER JOIN Students s ON cm.student_id = s.user_id
            INNER JOIN Users u ON s.user_id = u.user_id
            WHERE u.role = 'student'
            GROUP BY cm.club_id
        ) member_stats ON c.club_id = member_stats.club_id
        LEFT JOIN (
            SELECT
                club_id,
                COUNT(*) AS event_count
            FROM Events
            WHERE club_id IS NOT NULL
            GROUP BY club_id
        ) event_stats ON c.club_id = event_stats.club_id
        ORDER BY c.club_id ASC
    """

    try:
        with db_cursor(dictionary=True) as cursor:
            cursor.execute(query)
            rows = [_serialize_row(row) for row in cursor.fetchall()]
        return jsonify({"clubs": rows, "count": len(rows)}), 200
    except MySQLError as exc:
        payload, status = map_mysql_error(exc)
        return jsonify(payload), status
    except RuntimeError as exc:
        current_app.logger.error(
            "Configuration error during admin clubs report (%s)", type(exc).__name__
        )
        return jsonify({"error": "Server configuration error."}), 500
