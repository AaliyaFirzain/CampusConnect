
from functools import wraps
import hmac

from flask import current_app, g, jsonify, request, session
from mysql.connector import Error as MySQLError

from db import db_cursor


def _load_current_user():
    user_id = session.get("user_id")

    if not user_id:
        return None, (jsonify({"error": "Authentication required."}), 401)

    try:
        with db_cursor(dictionary=True) as cursor:
            cursor.execute(
                """
                SELECT user_id, name, email, role, created_at
                FROM Users
                WHERE user_id = %s
                """,
                (user_id,),
            )
            user = cursor.fetchone()

    except MySQLError as exc:
        current_app.logger.error(
            "Authentication database error (%s)", type(exc).__name__
        )
        return None, (
            jsonify({"error": "Authentication service unavailable."}),
            503,
        )

    except RuntimeError as exc:
        current_app.logger.error(
            "Authentication configuration error (%s)", type(exc).__name__
        )
        return None, (
            jsonify({"error": "Server configuration error."}),
            500,
        )

    if user is None:
        session.clear()
        return None, (jsonify({"error": "Authentication required."}), 401)

    g.current_user = user
    return user, None


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user, error_response = _load_current_user()
        if error_response:
            return error_response
        return view(*args, **kwargs)

    return wrapped


def roles_required(*allowed_roles):
    normalized_roles = {
        role.strip().lower()
        for role in allowed_roles
        if isinstance(role, str) and role.strip()
    }

    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            user, error_response = _load_current_user()
            if error_response:
                return error_response

            if user["role"].lower() not in normalized_roles:
                return jsonify({"error": "You do not have permission."}), 403

            return view(*args, **kwargs)

        return wrapped

    return decorator


def verify_csrf_token():
    if request.method not in {"POST", "PUT", "PATCH", "DELETE"}:
        return None

    if request.endpoint == "auth.login":
        return None

    if not session.get("user_id"):
        return None

    expected_token = session.get("csrf_token")
    provided_token = request.headers.get("X-CSRF-Token")

    if (
        not isinstance(expected_token, str)
        or not isinstance(provided_token, str)
        or not hmac.compare_digest(expected_token, provided_token)
    ):
        return jsonify({"error": "Invalid or missing CSRF token."}), 403

    return None
