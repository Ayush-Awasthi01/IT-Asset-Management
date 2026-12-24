import os
import secrets
from datetime import timedelta
from dotenv import load_dotenv

load_dotenv()
from pathlib import Path

from sqlalchemy.pool import StaticPool

BASE_DIR = Path(__file__).resolve().parent


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY") or secrets.token_hex(32)
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"
    SQLALCHEMY_DATABASE_URI = (
        os.getenv("DATABASE_URL", "").replace("postgresql://", "postgresql+psycopg2://", 1)
        or f"sqlite:///{BASE_DIR / 'instance' / 'itam-dev.sqlite'}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    WTF_CSRF_TIME_LIMIT = 3600
    UPLOAD_FOLDER = os.environ.get("UPLOAD_FOLDER") or str(BASE_DIR / "uploads")
    MAX_CONTENT_LENGTH = int(os.environ.get("MAX_CONTENT_LENGTH", 16 * 1024 * 1024))
    MAIL_SERVER = os.environ.get("MAIL_SERVER")
    MAIL_PORT = int(os.environ.get("MAIL_PORT", 587))
    MAIL_USERNAME = os.environ.get("MAIL_USERNAME")
    MAIL_PASSWORD = os.environ.get("MAIL_PASSWORD")
    MAIL_USE_TLS = os.environ.get("MAIL_USE_TLS", "true").lower() in {"1", "true", "yes"}
    DEFAULT_ADMIN_PASSWORD = os.getenv("DEFAULT_ADMIN_PASSWORD")
    PASSWORD_MIN = max(12,min(128,int(os.getenv("PASSWORD_MIN","12"))))
    SESSION_COOKIE_HTTPONLY = True
    PERMANENT_SESSION_LIFETIME = timedelta(minutes=max(5,min(480,int(os.getenv("SESSION_MINUTES","30")))))
    REMEMBER_COOKIE_DURATION = timedelta(hours=8)
    MAX_FORM_MEMORY_SIZE = 256 * 1024
    MAX_FORM_PARTS = 100
    SESSION_COOKIE_SAMESITE = "Lax"


class DevelopmentConfig(Config):
    DEBUG = True


class TestingConfig(Config):
    TESTING = True
    WTF_CSRF_ENABLED = False
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    # A single shared in-memory connection: without StaticPool every checkout
    # would create a fresh, empty database and the test client would not see
    # the schema created during fixture setup.
    SQLALCHEMY_ENGINE_OPTIONS = {
        "connect_args": {"check_same_thread": False},
        "poolclass": StaticPool,
    }
    SERVER_NAME = "localhost.localdomain"
    DEFAULT_ADMIN_PASSWORD = "test-admin-password"


class ProductionConfig(Config):
    PRODUCTION = True
    REMEMBER_COOKIE_SECURE = True
    DEBUG = False
    # Secure cookies by default; allow disabling for a local HTTP demo (e.g. the
    # bundled docker-compose stack served over plain http://localhost).
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "true").lower() in {
        "1",
        "true",
        "yes",
    }


config_by_name = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}
