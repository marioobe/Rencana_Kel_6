import os
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "local-dev-key-change-before-deployment")
    DATABASE = os.environ.get("DATABASE_PATH", str(BASE_DIR / "instance" / "project_scheduler.sqlite"))
    SEED_EXAMPLE = True


def runtime_options(environ=None):
    """Development server settings; Flask's production server configuration is untouched."""
    values = os.environ if environ is None else environ
    debug_value = str(values.get("DEBUG", "false")).strip().lower()
    return {
        "host": values.get("HOST", "127.0.0.1"),
        "port": int(values.get("PORT", "5001")),
        "debug": debug_value in {"1", "true", "yes", "on"},
    }
