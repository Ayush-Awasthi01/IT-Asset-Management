import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask

from config import config_by_name

from .extensions import csrf, db, login_manager, migrate


def create_app(config_object=None):
    load_dotenv()
    app = Flask(__name__, instance_relative_config=True)

    if config_object is None:
        env = os.environ.get("FLASK_ENV", "development")
        config_object = config_by_name[env]

    app.config.from_object(config_object)
    if app.config.get("PRODUCTION"):
        if len(os.getenv("SECRET_KEY", "")) < 32 or not app.config["SQLALCHEMY_DATABASE_URI"].startswith("postgresql"):
            raise RuntimeError("Production requires PostgreSQL and a random SECRET_KEY of 32+ characters.")
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)

    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)
    login_manager.login_view = "auth.login"
    login_manager.login_message_category = "warning"

    from .models import User

    @login_manager.user_loader
    def load_user(user_id):
        from secrets import compare_digest
        identity, _, key = user_id.partition(":")
        if not identity.isdecimal() or len(identity) > 10 or not key:
            return None
        user = db.session.get(User, int(identity))
        return user if user and user.active and user.session_key and compare_digest(user.session_key, key) else None

    from .operations import setup
    setup(app)
    register_blueprints(app)
    register_error_handlers(app)
    register_cli(app)
    from .security import install
    install(app)
    configure_logging(app)

    return app


def register_blueprints(app):
    from .routes.admin import bp as admin_bp
    from .routes.api import bp as api_bp
    from .routes.assets import bp as assets_bp
    from .routes.auth import bp as auth_bp
    from .routes.dashboard import bp as dashboard_bp
    from .routes.employees import bp as employees_bp
    from .routes.imports import bp as imports_bp
    from .routes.reports import bp as reports_bp
    from .routes.workflows import bp as workflows_bp

    from .network import bp as network_bp
    app.register_blueprint(network_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(employees_bp)
    app.register_blueprint(assets_bp)
    app.register_blueprint(workflows_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(imports_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(api_bp, url_prefix="/api")


def register_error_handlers(app):
    from .routes.errors import register_error_handlers as register_errors

    register_errors(app)


def register_cli(app):
    from .cli import register_commands

    register_commands(app)


def configure_logging(app):
    level = logging.DEBUG if app.debug else logging.INFO
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(message)s")

    # Persist logs to a rotating file inside the instance folder so operational
    # history survives restarts without exposing them via the web root.
    if not app.config.get("TESTING"):
        from logging.handlers import RotatingFileHandler

        log_path = Path(app.instance_path) / "itam.log"
        file_handler = RotatingFileHandler(log_path, maxBytes=1_000_000, backupCount=5)
        file_handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")
        )
        file_handler.setLevel(level)
        app.logger.addHandler(file_handler)
    app.logger.setLevel(level)
