import os
import secrets
import warnings
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent
FRONTEND_DIR = PROJECT_ROOT / "frontend"
DATABASE_DIR = PROJECT_ROOT / "database"

ENV = os.environ.get("IRMS_ENV", "development").strip().lower()
IS_VERCEL = os.environ.get("VERCEL", "").strip() == "1"
VERCEL_ENV = os.environ.get("VERCEL_ENV", "").strip().lower()
IS_PROD = (ENV == "production") or (VERCEL_ENV == "production")
IS_HTTPS = IS_PROD or IS_VERCEL

_env_secret = os.environ.get("IRMS_SECRET_KEY", "").strip()
if IS_PROD and len(_env_secret) < 32:
    raise RuntimeError(
        "IRMS_SECRET_KEY must be set to at least 32 characters when IRMS_ENV=production or VERCEL_ENV=production."
    )
if IS_VERCEL and not IS_PROD and not _env_secret:
    warnings.warn(
        "IRMS_SECRET_KEY is not set on Vercel Preview; sessions will not persist across instances.",
        RuntimeWarning,
        stacklevel=2,
    )

_raw_db_url = (
    os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL") or ""
).strip()
if _raw_db_url.startswith("postgres://"):
    _raw_db_url = "postgresql://" + _raw_db_url[len("postgres://") :]

_default_db_path = "/tmp/irms.db" if IS_VERCEL else str(BASE_DIR / "database" / "irms.db")
_default_upload_dir = "/tmp/irms_uploads" if IS_VERCEL else str(BASE_DIR / "uploads")


class Config:
    ENV = ENV
    IS_VERCEL = IS_VERCEL
    IS_PROD = IS_PROD
    IS_HTTPS = IS_HTTPS
    TRUST_PROXY = (
        IS_PROD
        or IS_VERCEL
        or (os.environ.get("IRMS_TRUST_PROXY", "0").strip() == "1")
    )
    SECRET_KEY = _env_secret or secrets.token_hex(32)
    DATABASE_URL = _raw_db_url
    DATABASE_PATH = os.environ.get("IRMS_DATABASE_PATH", _default_db_path)
    UPLOAD_FOLDER = os.environ.get("IRMS_UPLOAD_FOLDER", _default_upload_dir)
    MAX_UPLOAD_BYTES = 4 * 1024 * 1024  # 4 MB per uploaded file
    MAX_CONTENT_LENGTH = int(4.25 * 1024 * 1024)  # 4.25 MB total request body (fits under Vercel's 4.5 MB cap)
    ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp", "pdf"}
    SESSION_COOKIE_NAME = "__Host-irms_session" if IS_HTTPS else "irms_session"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = IS_HTTPS
    SEED_ON_INIT = (
        os.environ.get("IRMS_SEED_DB", "0" if (IS_PROD or IS_VERCEL) else "1").strip()
        == "1"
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
