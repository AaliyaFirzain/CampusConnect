from functools import wraps
import hmac
from typing import Any, Dict, Optional

from flask import current_app, g, jsonify, request, session
from mysql.connector import Error as MySQLError

from db import db_cursor, map_mysql_error

_STATE_CHANGING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
_CSRF_EXEMPT_ENDPOINTS = {"auth.login"}


def load_current_user() -> Optional[Dict[str, Any]]:
    """
    Load the authenticated user from MySQL using session['user_id'].

    Re-fetches user details and role on every protected request and clears the
    session immediately if the account no longer exists.
    """
    user_id = session.get("user_id")
    if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
        if "user_id" in session:
            session.clear()
        g.current_user = None
        return None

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

    if user is None:
        session.clear()
        g.current_user = None
        return None

    g.current_user = user
    return user


def verify_csrf_token():
    """
    Enforce X-CSRF-Token header validation for authenticated state-changing requests.

    Exempts POST /api/auth/login and unauthenticated requests (until routes require login).
    """
    if request.method not in _STATE_CHANGING_METHODS:
        return None

    if request.endpoint in _CSRF_EXEMPT_ENDPOINTS:
        return None

    if "user_id" not in session:
        return None

    session_token = session.get("csrf_token")
    provided_token = request.headers.get("X-CSRF-Token")

    if (
        not isinstance(session_token, str)
        or not session_token
        or not isinstance(provided_token, str)
        or not provided_token
        or not hmac.compare_digest(provided_token, session_token)
    ):
        return jsonify({"error": "Invalid or missing CSRF token."}), 403

    return None


def login_required(view_func):
    """Require an active authenticated session backed by an existing Users row."""

    @wraps(view_func)
    def wrapped(*args, **kwargs):
        try:
            user = load_current_user()
        except MySQLError as exc:
            payload, status = map_mysql_error(exc)
            return jsonify(payload), status
        except RuntimeError as exc:
            current_app.logger.error(
                "Configuration error during session verification (%s)",
                type(exc).__name__,
            )
            return jsonify({"error": "Server configuration error."}), 500

        if user is None:
            return jsonify({"error": "Authentication required."}), 401

        return view_func(*args, **kwargs)

    return wrapped


def roles_required(*allowed_roles: str):
    """Require an authenticated user whose current MySQL role is in allowed_roles."""

    def decorator(view_func):
        @wraps(view_func)
        @login_required
        def wrapped(*args, **kwargs):
            if g.current_user["role"] not in allowed_roles:
                return jsonify({"error": "Forbidden: insufficient permissions."}), 403
            return view_func(*args, **kwargs)

        return wrapped

    return decorator
