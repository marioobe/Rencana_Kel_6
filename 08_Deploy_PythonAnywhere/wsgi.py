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

# Ganti dengan nilai acak sebelum deploy final.
os.environ.setdefault("SECRET_KEY", "ganti-dengan-secret-key-acak-kelompok-6")
os.environ.setdefault(
    "DATABASE_PATH", f"{PROJECT}/instance/project_scheduler.sqlite"
)

from run import app as application  # noqa: E402
