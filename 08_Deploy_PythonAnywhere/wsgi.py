"""WSGI entry point untuk PythonAnywhere.

Ganti USERNAME dengan username PythonAnywhere, lalu tempel isi file ini ke
WSGI configuration file pada dashboard web app.
"""

import os
import sys

USERNAME = "USERNAME"
PROJECT = f"/home/{USERNAME}/rencana"

if PROJECT not in sys.path:
    sys.path.insert(0, PROJECT)

os.environ.setdefault("SECRET_KEY", "ganti-dengan-secret-key-acak")
os.environ.setdefault("DATABASE_PATH", f"{PROJECT}/instance/project_scheduler.sqlite")

from run import app as application  # noqa: E402
