
from .auth import auth_bp
from .admin import admin_bp
from .clubs import clubs_bp
from .events import events_bp
from .students import students_bp
from .registrations import registrations_bp


def register_blueprints(app):
    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(clubs_bp)
    app.register_blueprint(events_bp)
    app.register_blueprint(students_bp)
    app.register_blueprint(registrations_bp)
