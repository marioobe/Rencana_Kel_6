"""WSGI entry point untuk PythonAnywhere — Kelompok 6 TPS.

Tempel isi file ini ke WSGI configuration file pada dashboard web app
https://www.pythonanywhere.com/user/marioobe/webapps/
"""

import os
import sys

USERNAME = "marioobe"
PROJECT = f"/home/{USERNAME}/rencana"

if PROJECT not in sys.path:
    sys.path.insert(0, PROJECT)

# WAJIB diganti dengan nilai acak. Contoh membuatnya:
#   python -c "import secrets; print(secrets.token_hex(32))"
os.environ.setdefault("SECRET_KEY", "GANTI_SECRET_KEY_ACAK_SEBELUM_RELOAD")

os.environ.setdefault(
    "DATABASE_PATH", f"{PROJECT}/instance/project_scheduler.sqlite"
)

# --- Login aplikasi -------------------------------------------------------
# Pilih SALAH SATU cara di bawah, lalu ganti nilainya.
#
# Cara 1 (mudah): kata sandi biasa.
os.environ.setdefault("APP_PASSWORD", "GANTI_PASSWORD_KELOMPOK_6")
#
# Cara 2 (disarankan): simpan hash, bukan kata sandi asli.
# Buat hash dengan:
#   python -c "from werkzeug.security import generate_password_hash; print(generate_password_hash('PASSWORD_ANDA'))"
# lalu aktifkan baris berikut dan hapus/komentari APP_PASSWORD di atas.
# os.environ.setdefault("APP_PASSWORD_HASH", "scrypt:...")

os.environ.setdefault("SESSION_COOKIE_SECURE", "true")
os.environ.setdefault("SESSION_HOURS", "8")

from run import app as application  # noqa: E402
