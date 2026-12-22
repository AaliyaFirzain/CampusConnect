from flask import Flask

from routes.admin import admin_bp
from routes.auth import auth_bp
from routes.clubs import clubs_bp
from routes.events import events_bp
from routes.registrations import registrations_bp
from routes.students import students_bp


def register_blueprints(app: Flask) -> None:
    """Register all API blueprints with the Flask application."""
    app.register_blueprint(auth_bp)
    app.register_blueprint(students_bp)
    app.register_blueprint(clubs_bp)
    app.register_blueprint(events_bp)
    app.register_blueprint(registrations_bp)
    app.register_blueprint(admin_bp)
