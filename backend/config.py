
import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent
FRONTEND_DIR = PROJECT_ROOT / "frontend"
DATABASE_DIR = PROJECT_ROOT / "database"

ENV = os.environ.get("IRMS_ENV", "development").strip().lower()
IS_PROD = ENV == "production"

_env_secret = os.environ.get("IRMS_SECRET_KEY", "").strip()
_database_url = os.environ.get("DATABASE_URL", "").strip()

if IS_PROD and not _env_secret:
    raise RuntimeError("IRMS_SECRET_KEY must be set when IRMS_ENV=production.")

if IS_PROD and not _database_url:
    raise RuntimeError("DATABASE_URL must be set in production.")


class Config:
    ENV = ENV
    IS_PROD = IS_PROD
    SECRET_KEY = _env_secret or secrets.token_hex(32)

    # PostgreSQL connection for production
    DATABASE_URL = _database_url

    # SQLite remains available for local development and tests
    DATABASE_PATH = os.environ.get(
        "IRMS_DATABASE_PATH",
        str(BASE_DIR / "database" / "irms.db")
    )

    UPLOAD_FOLDER = os.environ.get(
        "IRMS_UPLOAD_FOLDER",
        str(BASE_DIR / "uploads")
    )

    MAX_CONTENT_LENGTH = 5 * 1024 * 1024
    ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp", "pdf"}

    SESSION_COOKIE_NAME = "__Host-irms_session" if IS_PROD else "irms_session"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = IS_PROD

    SEED_ON_INIT = (
        os.environ.get("IRMS_SEED_DB", "0" if IS_PROD else "1").strip() == "1"
    )

    MAX_FIELD_LENGTHS = {
        "name": 120,
        "email": 254,
        "dept": 120,
        "password": 128,
        "title": 160,
        "location": 160,
        "peopleInvolved": 250,
        "description": 5000,
        "note": 2000,
        "subject": 120,
        "message": 4000,
        "phone": 40,
        "address": 250,
    }
