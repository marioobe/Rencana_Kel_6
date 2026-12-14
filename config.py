import os
from datetime import timedelta
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent


def _env_flag(name, default="false"):
    return str(os.environ.get(name, default)).strip().lower() in {"1", "true", "yes", "on"}


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "local-dev-key-change-before-deployment")
    DATABASE = os.environ.get("DATABASE_PATH", str(BASE_DIR / "instance" / "project_scheduler.sqlite"))
    SEED_EXAMPLE = True

    # Login aplikasi. Aktif jika salah satu dari dua nilai ini diisi.
    APP_PASSWORD = os.environ.get("APP_PASSWORD", "")
    APP_PASSWORD_HASH = os.environ.get("APP_PASSWORD_HASH", "")

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _env_flag("SESSION_COOKIE_SECURE", "false")
    PERMANENT_SESSION_LIFETIME = timedelta(
        hours=int(os.environ.get("SESSION_HOURS", "8"))
    )


def runtime_options(environ=None):
    """Development server settings; Flask's production server configuration is untouched."""
    values = os.environ if environ is None else environ
    debug_value = str(values.get("DEBUG", "false")).strip().lower()
    return {
        "host": values.get("HOST", "127.0.0.1"),
        "port": int(values.get("PORT", "5001")),
        "debug": debug_value in {"1", "true", "yes", "on"},
    }
