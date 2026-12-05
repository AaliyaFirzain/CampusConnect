
import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env", override=False)

_PLACEHOLDER_SECRET_KEYS = {
    "replace-with-a-secure-random-key",
    "change-this-to-a-secure-random-secret-key",
    "your-secret-key",
    "your_secret_key",
    "changeme",
    "secret",
}


class Config:
    """Flask application configuration loaded from environment variables."""

    DEBUG = os.getenv("FLASK_DEBUG", "0").lower() in ("1", "true", "yes")
    SECRET_KEY = os.getenv("SECRET_KEY")

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.getenv(
        "SESSION_COOKIE_SECURE",
        "0" if DEBUG else "1",
    ).lower() in ("1", "true", "yes")

    PERMANENT_SESSION_LIFETIME = timedelta(hours=2)

    @classmethod
    def validate_secret_key(cls) -> str:
        secret_key = (cls.SECRET_KEY or "").strip()
        lowered = secret_key.lower()

        if (
            not secret_key
            or lowered in _PLACEHOLDER_SECRET_KEYS
            or lowered.startswith(("replace-with", "change-this", "your-"))
            or len(secret_key) < 16
        ):
            raise RuntimeError(
                "SECRET_KEY is missing or invalid. "
                "Set a secure random SECRET_KEY in .env."
            )

        return secret_key

    @staticmethod
    def get_db_config() -> dict:
        """Validate and return MySQL-compatible connection parameters."""

        db_host = os.getenv("DB_HOST")
        db_user = os.getenv("DB_USER")
        db_password = os.getenv("DB_PASSWORD")
        db_name = os.getenv("DB_NAME")

        required_vars = {
            "DB_HOST": db_host,
            "DB_USER": db_user,
            "DB_PASSWORD": db_password,
            "DB_NAME": db_name,
        }

        missing = [
            key for key, value in required_vars.items()
            if value is None or (key != "DB_PASSWORD" and not value.strip())
        ]

        if missing:
            raise RuntimeError(
                "Missing required database environment variables: "
                + ", ".join(missing)
            )

        raw_port = os.getenv("DB_PORT", "3306").strip()

        try:
            db_port = int(raw_port)
        except ValueError as exc:
            raise RuntimeError(
                "DB_PORT must be an integer between 1 and 65535."
            ) from exc

        if not 1 <= db_port <= 65535:
            raise RuntimeError("DB_PORT must be between 1 and 65535.")

        config = {
            "host": db_host.strip(),
            "port": db_port,
            "user": db_user.strip(),
            "password": db_password,
            "database": db_name.strip(),
            "charset": "utf8mb4",
            "collation": "utf8mb4_unicode_ci",
            "use_unicode": True,
            "connection_timeout": 5,
        }

        # Enable verified TLS when a CA certificate is configured.
        ssl_ca = os.getenv("DB_SSL_CA", "").strip()

        if ssl_ca:
            if not Path(ssl_ca).is_file():
                raise RuntimeError(
                    "DB_SSL_CA points to a certificate file that does not exist."
                )

            config.update({
                "ssl_ca": ssl_ca,
                "ssl_verify_cert": True,
                "ssl_verify_identity": True,
                "ssl_disabled": False,
            })

        return config
