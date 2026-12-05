
from datetime import date, datetime
import secrets
from typing import Any, Dict, Optional, Tuple

from flask import Blueprint, current_app, g, jsonify, request, session
from mysql.connector import Error as MySQLError
from werkzeug.security import check_password_hash

from auth import login_required
from db import db_cursor, map_mysql_error

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")

_ALLOWED_LOGIN_FIELDS = {"email", "password"}


def _serialize_row(row: Dict[str, Any]) -> Dict[str, Any]:
    """Convert date/datetime values to ISO-8601 strings."""
    serialized = {}
    for key, value in row.items():
        if isinstance(value, (datetime, date)):
            serialized[key] = value.isoformat()
        else:
            serialized[key] = value
    return serialized


def _get_json_object() -> Tuple[
    Optional[Dict[str, Any]], Optional[Tuple[Any, int]]
]:
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return None, (
            jsonify({"error": "Request body must be a valid JSON object."}),
            400,
        )
    return data, None


@auth_bp.post("/login")
def login():
    """Authenticate a user and establish a signed cookie session."""
    data, error_response = _get_json_object()
    if error_response:
        return error_response

    unknown_fields = sorted(set(data.keys()) - _ALLOWED_LOGIN_FIELDS)
    if unknown_fields:
        return jsonify({
            "error": f"Unsupported or disallowed fields: {', '.join(unknown_fields)}"
        }), 400

    missing = [
        field for field in ("email", "password")
        if field not in data
    ]
    if missing:
        return jsonify({
            "error": f"Missing required fields: {', '.join(missing)}"
        }), 400

    raw_email = data["email"]
    raw_password = data["password"]

    if (
        not isinstance(raw_email, str)
        or not raw_email.strip()
        or len(raw_email.strip()) > 100
    ):
        return jsonify({
            "error": "'email' must be a non-empty string up to 100 characters."
        }), 400

    if not isinstance(raw_password, str) or not raw_password:
        return jsonify({
            "error": "'password' must be a non-empty string."
        }), 400

    email = raw_email.strip().lower()

    try:
        with db_cursor(dictionary=True) as cursor:
            cursor.execute(
                """
                SELECT user_id, name, email, password_hash, role, created_at
                FROM Users
                WHERE email = %s
                """,
                (email,),
            )
            user = cursor.fetchone()

    except MySQLError as exc:
        payload, status = map_mysql_error(exc)
        return jsonify(payload), status

    except RuntimeError as exc:
        current_app.logger.error(
            "Configuration error during login (%s)",
            type(exc).__name__,
        )
        return jsonify({"error": "Server configuration error."}), 500

    if user is None or not check_password_hash(
        user["password_hash"], raw_password
    ):
        return jsonify({"error": "Invalid email or password."}), 401

    csrf_token = secrets.token_hex(32)

    session.clear()
    session["user_id"] = int(user["user_id"])
    session["csrf_token"] = csrf_token
    session.permanent = True

    safe_user = _serialize_row({
        "user_id": user["user_id"],
        "name": user["name"],
        "email": user["email"],
        "role": user["role"],
        "created_at": user["created_at"],
    })

    return jsonify({
        "message": "Logged in successfully.",
        "user": safe_user,
        "csrf_token": csrf_token,
    }), 200


@auth_bp.post("/logout")
def logout():
    """Clear the current user's session."""
    session.clear()
    return jsonify({"message": "Logged out successfully."}), 200


@auth_bp.get("/me")
@login_required
def get_current_user():
    """Return the authenticated user's profile and CSRF token."""
    user = _serialize_row(dict(g.current_user))

    if user["role"] == "student":
        try:
            with db_cursor(dictionary=True) as cursor:
                cursor.execute(
                    """
                    SELECT department, year, phone, roll_number
                    FROM Students
                    WHERE user_id = %s
                    """,
                    (user["user_id"],),
                )
                student_details = cursor.fetchone()

                if student_details is not None:
                    user.update(_serialize_row(student_details))

        except MySQLError as exc:
            payload, status = map_mysql_error(exc)
            return jsonify(payload), status

        except RuntimeError as exc:
            current_app.logger.error(
                "Configuration error during /api/auth/me (%s)",
                type(exc).__name__,
            )
            return jsonify({"error": "Server configuration error."}), 500

    return jsonify({
        "user": user,
        "csrf_token": session.get("csrf_token"),
    }), 200

