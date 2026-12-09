from flask import Flask, render_template
from werkzeug.exceptions import HTTPException

from config import Config
from .db import init_db
from .routes import bp
from .units import duration_basis_label, unit_of


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    init_db(app)
    app.register_blueprint(bp)
    app.jinja_env.globals["unit_of"] = unit_of
    app.jinja_env.globals["duration_basis_label"] = duration_basis_label

    def format_number(value, places=2):
        if value is None:
            return "—"
        return f"{float(value):.{int(places)}f}"

    app.jinja_env.filters["num"] = format_number

    @app.errorhandler(HTTPException)
    def render_http_error(error):
        return render_template("error.html", error=error, page_title=error.name), error.code

    @app.context_processor
    def inject_globals():
        return {"app_name": "Rencana", "academic_note": (
            "Studi literatur dengan data simulasi akademik. Durasi dan jadwal "
            "merupakan asumsi kelompok, bukan hasil observasi atau jadwal proyek aktual."
        )}

    return app
