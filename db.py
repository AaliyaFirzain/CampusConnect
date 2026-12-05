from contextlib import contextmanager
from typing import Tuple

from flask import current_app, has_app_context
import mysql.connector
from mysql.connector import Error as MySQLError

from config import Config


def get_db_connection():
    """Create and return a new connection to the MySQL database."""
    return mysql.connector.connect(**Config.get_db_config())


def close_db_resources(cursor=None, conn=None, logger=None) -> None:
    """Safely close cursor and connection independently without checking is_connected()."""
    if cursor is not None:
        try:
            cursor.close()
        except Exception as exc:
            if logger is not None:
                logger.warning(
                    "Failed to close database cursor cleanly (%s)",
                    type(exc).__name__,
                )

    if conn is not None:
        try:
            conn.close()
        except Exception as exc:
            if logger is not None:
                logger.warning(
                    "Failed to close database connection cleanly (%s)",
                    type(exc).__name__,
                )


@contextmanager
def db_cursor(dictionary: bool = True, commit: bool = False):
    """Provide a managed MySQL cursor with optional transaction commit/rollback."""
    conn = None
    cursor = None
    logger = current_app.logger if has_app_context() else None

    try:
        conn = get_db_connection()
        if commit:
            conn.start_transaction()
        cursor = conn.cursor(dictionary=dictionary)
        yield cursor
        if commit:
            conn.commit()
    except Exception:
        if commit and conn is not None:
            try:
                conn.rollback()
            except Exception as rollback_exc:
                if logger is not None:
                    logger.warning(
                        "Database transaction rollback failed (%s)",
                        type(rollback_exc).__name__,
                    )
        raise
    finally:
        close_db_resources(cursor=cursor, conn=conn, logger=logger)


def map_mysql_error(exc: MySQLError) -> Tuple[dict, int]:
    """Map MySQL errors to safe JSON payloads without leaking raw DB details or credentials."""
    errno = getattr(exc, "errno", None)
    logger = current_app.logger if has_app_context() else None

    if errno == 1062:
        msg = (getattr(exc, "msg", "") or "").lower()
        if "uq_users_email" in msg or "email" in msg:
            return {"error": "A user with this email already exists."}, 409
        if "uq_students_roll_number" in msg or "roll_number" in msg:
            return {"error": "A student with this roll number already exists."}, 409
        if "uq_clubs_club_name" in msg or "club_name" in msg:
            return {"error": "A club with this name already exists."}, 409
        if "uq_registrations_student_event" in msg:
            return {"error": "This student is already registered for the event."}, 409
        return {"error": "A record with a conflicting unique value already exists."}, 409

    if errno == 1451:
        return {
            "error": "Cannot delete or update this record because related records exist."
        }, 409

    if errno == 1452:
        return {"error": "Referenced parent record does not exist."}, 400

    if errno == 3819:
        return {"error": "One or more values violate database check constraints."}, 400

    if errno == 1406:
        return {"error": "One or more values exceed the maximum allowed length."}, 400

    if errno in (2002, 2003, 2005, 2006, 2013):
        if logger is not None:
            logger.error("Database connectivity error (%s, errno=%s)", type(exc).__name__, errno)
        return {"error": "Database service is temporarily unavailable."}, 503

    if logger is not None:
        logger.error("Database operation failed (%s, errno=%s)", type(exc).__name__, errno)
    return {"error": "An internal database error occurred."}, 500
