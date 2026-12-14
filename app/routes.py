import csv
import hashlib
import hmac
import io
import secrets
import sqlite3
import math
import threading
import time
from datetime import datetime, timezone
from functools import wraps

from flask import (
    Blueprint, Response, abort, current_app, flash, redirect, render_template,
    request, session, url_for,
)
from werkzeug.security import check_password_hash

from .db import ACTIVITIES, get_db, snapshot_marker
from .services.calculation_audit import build_cpm_audit, build_pert_audit
from .services.cpm import analyze_cpm
from .services.datasets import identify_dataset, preset_payloads
from .services.graph_validation import GraphValidationError, topological_order, validate_pert_values
from .services.manual_xlsx import build_manual_workbook
from .services.network import network_layout
from .services.pert import analyze_pert
from .services.simulation import (
    compare_results, effective_activities, snapshot_activities,
)
from .services.visualization import normal_distribution_chart
from .services.xlsx import XLSX_MIME, build_workbook
from .units import (
    activity_finish_date, activity_start_date, duration_basis_label, duration_basis_of,
    parse_iso_date, project_finish_date, project_target_duration, unit_of,
)

bp = Blueprint("main", __name__)

LOGIN_WINDOW_SECONDS = 600
LOGIN_MAX_ATTEMPTS = 5
LOGIN_LOCK_SECONDS = 600


def _auth_material():
    return (
        current_app.config.get("APP_PASSWORD_HASH")
        or current_app.config.get("APP_PASSWORD")
        or ""
    )


def _auth_enabled():
    return bool(_auth_material())


def _auth_fingerprint():
    material = _auth_material()
    if not material:
        return ""
    return hashlib.sha256(material.encode("utf-8")).hexdigest()[:16]


def _login_state():
    state = current_app.extensions.setdefault("login_attempts", {})
    lock = current_app.extensions.setdefault("login_attempts_lock", threading.Lock())
    return state, lock


def _client_ip():
    forwarded = request.headers.get("X-Forwarded-For", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.remote_addr or "unknown"


def _login_locked(ip):
    state, lock = _login_state()
    now = time.monotonic()
    with lock:
        record = state.get(ip)
        if not record:
            return False
        if record["locked_until"] > now:
            return True
        if now - record["first"] > LOGIN_WINDOW_SECONDS:
            state.pop(ip, None)
        return False


def _record_login_failure(ip):
    state, lock = _login_state()
    now = time.monotonic()
    with lock:
        record = state.get(ip)
        if not record or now - record["first"] > LOGIN_WINDOW_SECONDS:
            record = {"first": now, "count": 0, "locked_until": 0.0}
        record["count"] += 1
        if record["count"] >= LOGIN_MAX_ATTEMPTS:
            record["locked_until"] = now + LOGIN_LOCK_SECONDS
        state[ip] = record


def _clear_login_failures(ip):
    state, lock = _login_state()
    with lock:
        state.pop(ip, None)


def _verify_password(candidate):
    password_hash = current_app.config.get("APP_PASSWORD_HASH") or ""
    if password_hash:
        try:
            return check_password_hash(password_hash, candidate)
        except (ValueError, TypeError):
            return False
    expected = current_app.config.get("APP_PASSWORD") or ""
    return bool(expected) and hmac.compare_digest(candidate, expected)


def _safe_next(value):
    if value and value.startswith("/") and not value.startswith("//"):
        if not value.startswith("/login"):
            return value
    return url_for("main.index")


@bp.before_app_request
def require_login():
    if not _auth_enabled():
        return None
    if request.endpoint in {"main.login", "static"}:
        return None
    if session.get("authenticated") and session.get("auth_fingerprint") == _auth_fingerprint():
        return None
    if session.get("authenticated"):
        session.clear()
    return redirect(url_for("main.login", next=request.full_path.rstrip("?")))


@bp.before_app_request
def protect_posts():
    if request.method == "POST":
        supplied = request.form.get("_csrf_token", "")
        expected = session.get("_csrf_token", "")
        if not expected or not secrets.compare_digest(supplied, expected):
            abort(400, description="Sesi formulir tidak valid. Muat ulang halaman dan coba lagi.")


@bp.context_processor
def csrf_helpers():
    def csrf_token():
        if "_csrf_token" not in session:
            session["_csrf_token"] = secrets.token_urlsafe(32)
        return session["_csrf_token"]
    return {"csrf_token": csrf_token}


def db():
    return get_db()


def get_project(project_id):
    project = db().execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    if not project:
        abort(404)
    return project


def get_activities(project_id):
    rows = db().execute(
        """SELECT * FROM activities WHERE project_id = ?
           ORDER BY sort_order, activity_code""", (project_id,)
    ).fetchall()
    dependencies = db().execute(
        """SELECT d.activity_id, p.activity_code AS predecessor_code
           FROM activity_dependencies d
           JOIN activities p ON p.id = d.predecessor_id
           WHERE d.project_id = ?""", (project_id,)
    ).fetchall()
    by_activity = {row["id"]: [] for row in rows}
    for dep in dependencies:
        by_activity[dep["activity_id"]].append(dep["predecessor_code"])
    result = []
    for row in rows:
        activity = dict(row)
        activity["predecessors"] = by_activity[row["id"]]
        result.append(activity)
    return result


def scenario_snapshot_map(scenario_id):
    """Frozen effective values for a scenario, keyed by activity id."""
    rows = db().execute(
        "SELECT * FROM scenario_activity_snapshots WHERE scenario_id = ?",
        (scenario_id,),
    ).fetchall()
    return {row["activity_id"]: dict(row) for row in rows}


def activities_for_analysis(project_id, scenario_id=None):
    activities = get_activities(project_id)
    if scenario_id is None:
        return activities
    snapshots = scenario_snapshot_map(scenario_id)
    if snapshots:
        return snapshot_activities(activities, snapshots)
    rows = db().execute(
        """SELECT * FROM scenario_activity_durations WHERE scenario_id = ?""",
        (scenario_id,),
    ).fetchall()
    overrides = {str(row["activity_id"]): dict(row) for row in rows}
    return effective_activities(activities, overrides)


def save_scenario_snapshot(scenario_id, values):
    """Persist the full effective values so the scenario stays reproducible.

    ``values`` is an iterable of ``(activity_id, cpm, a, m, b)``. The snapshot
    is written on create and on every edit, so later baseline changes cannot
    silently rewrite an existing simulation.
    """
    db().execute(
        "DELETE FROM scenario_activity_snapshots WHERE scenario_id = ?",
        (scenario_id,),
    )
    for activity_id, cpm, a, m, b in values:
        db().execute(
            """INSERT INTO scenario_activity_snapshots
               (scenario_id, activity_id, cpm_duration, optimistic_a,
                most_likely_m, pessimistic_b)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (scenario_id, activity_id, float(cpm), float(a), float(m), float(b)),
        )


def activity_by_code(project_id):
    return {a["activity_code"]: a for a in get_activities(project_id)}


def prepare_graph(project_id, candidate=None):
    """Translate stored numeric IDs and proposed code dependencies for DAG validation."""
    activities = candidate if candidate is not None else get_activities(project_id)
    return [
        {"id": a["activity_code"], "predecessors": a.get("predecessors", []),
         "sort_order": a.get("sort_order", 0)}
        for a in activities
    ]


def project_analysis(project_id, scenario_id=None):
    activities = activities_for_analysis(project_id, scenario_id)
    cpm = analyze_cpm([
        {**a, "id": a["activity_code"]} for a in activities
    ])
    return activities, cpm


def dataset_context(project_id):
    """Identify the stored dataset and expose only its validated presets."""
    info = identify_dataset(get_activities(project_id))
    return {
        "dataset_info": info,
        "dataset": info["dataset"],
        "presets": preset_payloads(info["dataset"]),
    }


def report_scenario_signature(project_id, scenario):
    """Describe a scenario by its normalized name and effective schedule.

    Two stored rows can represent the same simulation (for example after a
    duplicate import) while one of them also carries all-null override rows.
    The report layer uses this signature so identical scenarios are shown once
    without modifying the underlying scenario records.
    """
    activities = activities_for_analysis(project_id, scenario["id"])
    normalized_name = " ".join((scenario["name"] or "").split()).casefold()
    effective_values = tuple(
        (
            activity["activity_code"],
            float(activity["cpm_duration"]),
            float(activity["optimistic_a"]),
            float(activity["most_likely_m"]),
            float(activity["pessimistic_b"]),
        )
        for activity in activities
    )
    return normalized_name, effective_values


def unique_scenarios(project_id):
    """Return one representative per identical scenario, in stored order.

    Duplicates are only hidden in presentation and exports. The stored rows are
    never deleted or merged, and each keeps its own frozen snapshot.
    """
    scenarios = db().execute(
        "SELECT * FROM scenarios WHERE project_id=? ORDER BY id ASC", (project_id,)
    ).fetchall()
    seen = set()
    unique = []
    for scenario in scenarios:
        signature = report_scenario_signature(project_id, scenario)
        if signature in seen:
            continue
        seen.add(signature)
        unique.append(scenario)
    return unique


def report_scenarios(project_id):
    """Backwards-compatible alias used by the report and exports."""
    return unique_scenarios(project_id)


def scenario_choices(project_id):
    """Newest-first unique scenarios for dropdown selectors."""
    return list(reversed(unique_scenarios(project_id)))


def scenario_summaries(project):
    """Return every stored scenario with metrics and duplicate markers.

    The management pages intentionally show all rows, including duplicates that
    the report layer collapses.  Duplicate rows are paired by the same
    normalized name and effective schedule signature.
    """
    rows = db().execute(
        "SELECT * FROM scenarios WHERE project_id=? ORDER BY id ASC",
        (project["id"],),
    ).fetchall()
    signatures = {
        row["id"]: report_scenario_signature(project["id"], row) for row in rows
    }
    groups = {}
    for row in rows:
        groups.setdefault(signatures[row["id"]], []).append(row["id"])
    duplicate_of = {}
    for ids in groups.values():
        if len(ids) < 2:
            continue
        for scenario_id in ids:
            duplicate_of[scenario_id] = next(
                other for other in ids if other != scenario_id
            )

    summaries = []
    for row in rows:
        _, cpm = project_analysis(project["id"], row["id"])
        target_meta = target_context(project, cpm, None)
        summaries.append({
            "scenario": row,
            "cpm": cpm,
            "finish_date": target_meta.get("finish_date"),
            "critical_count": len(cpm["critical_activities"]),
            "duplicate_of": duplicate_of.get(row["id"]),
        })
    return summaries


def canonical_scenario(project_id, scenario_id):
    """Return the lowest-id scenario with the same signature, or None."""
    scenario = db().execute(
        "SELECT * FROM scenarios WHERE id=? AND project_id=?",
        (scenario_id, project_id),
    ).fetchone()
    if not scenario:
        return None
    signature = report_scenario_signature(project_id, scenario)
    for candidate in db().execute(
        "SELECT * FROM scenarios WHERE project_id=? ORDER BY id ASC", (project_id,)
    ).fetchall():
        if report_scenario_signature(project_id, candidate) == signature:
            return candidate
    return scenario


def resolve_scenario(project_id, scenario_id, endpoint):
    """Load a scenario and redirect duplicate ids to their canonical row."""
    if not scenario_id:
        return None, None
    scenario = canonical_scenario(project_id, scenario_id)
    if scenario is None:
        return None, None
    if scenario["id"] != scenario_id:
        params = {
            key: value for key, value in request.args.items() if key != "scenario"
        }
        params["scenario"] = scenario["id"]
        return scenario, redirect(url_for(endpoint, project_id=project_id, **params))
    return scenario, None


def local_timestamp(value):
    """Render a stored UTC timestamp in the server's local timezone."""
    try:
        moment = datetime.strptime(value, "%Y-%m-%d %H:%M:%S").replace(
            tzinfo=timezone.utc
        )
    except (TypeError, ValueError):
        return value
    return moment.astimezone().strftime("%Y-%m-%d %H:%M")


def scenario_snapshot_labels(scenarios):
    """Mark scenarios whose values were frozen by the one-time migration.

    A scenario created before the migration marker was written has a snapshot
    that reflects the baseline at migration time, not the moment it was saved.
    """
    frozen_at = snapshot_marker(db())
    if not frozen_at:
        return {}
    return {
        scenario["id"]: local_timestamp(frozen_at)
        for scenario in scenarios
        if (scenario["created_at"] or "") <= frozen_at
    }


def parse_target(raw, fallback):
    """Parse an optional PERT target without inventing a numeric default."""
    text = str(raw).strip() if raw is not None else ""
    if not text:
        return fallback, None
    try:
        target = float(text)
        if target < 0 or target != target or target == float("inf"):
            raise ValueError
        return target, None
    except (TypeError, ValueError):
        return fallback, "Target durasi tidak valid. Isi angka target yang valid."


def target_context(project, cpm=None, pert=None):
    """Build the target/date metadata shared by pages and exports."""
    target = project_target_duration(project)
    target_date = parse_iso_date(project["target_date"]) if project["target_date"] else None
    finish_date = project_finish_date(project, cpm["duration"]) if cpm else None
    basis = duration_basis_of(project)
    return {
        "target": target,
        "target_date": target_date,
        "target_basis": basis,
        "target_basis_label": duration_basis_label(project),
        "finish_date": finish_date,
        "margin_cpm": (target - cpm["duration"]) if target is not None and cpm else None,
        "margin_pert": (
            target - pert["project_te"] if target is not None and pert is not None else None
        ),
        "calendar_buffer": (
            (target_date - finish_date).days
            if target_date is not None and finish_date is not None else None
        ),
    }


def preset_override_values(activity, preset):
    """Return override columns for one preset applied to one activity."""
    estimates = preset.get("estimates")
    return (
        preset["duration"] if float(activity["cpm_duration"]) != preset["duration"] else None,
        estimates[0] if estimates and float(activity["optimistic_a"]) != estimates[0] else None,
        estimates[1] if estimates and float(activity["most_likely_m"]) != estimates[1] else None,
        estimates[2] if estimates and float(activity["pessimistic_b"]) != estimates[2] else None,
    )


def preset_already_exists(project_id, activity_id, desired):
    """Detect an equivalent scenario so seeding stays idempotent.

    Scenarios created through the editor may store an all-null row for every
    activity, so compare only rows that actually override something.
    """
    scenarios = db().execute(
        "SELECT id FROM scenarios WHERE project_id=?", (project_id,)
    ).fetchall()
    for scenario in scenarios:
        overrides = db().execute(
            "SELECT * FROM scenario_activity_durations WHERE scenario_id=?",
            (scenario["id"],),
        ).fetchall()
        effective = [
            row for row in overrides
            if any(row[column] is not None for column in (
                "cpm_duration_override", "a_override", "m_override", "b_override",
            ))
        ]
        if len(effective) != 1 or effective[0]["activity_id"] != activity_id:
            continue
        row = effective[0]
        current = (
            row["cpm_duration_override"], row["a_override"],
            row["m_override"], row["b_override"],
        )
        if current == desired:
            return True
    return False


def require_project(f):
    @wraps(f)
    def wrapper(project_id, *args, **kwargs):
        project = get_project(project_id)
        return f(project, *args, **kwargs)
    return wrapper


def parse_number(value, label, allow_zero=True):
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{label} harus berupa angka.")
    if not math.isfinite(number):
        raise ValueError(f"{label} harus berupa angka yang valid.")
    if number < 0 or (not allow_zero and number == 0):
        raise ValueError(f"{label} tidak boleh negatif.")
    return number


def project_form_data():
    """Validate project metadata, including the optional schedule window."""
    name = request.form.get("name", "").strip()
    if not name:
        raise ValueError("Nama proyek wajib diisi.")
    time_unit = request.form.get("time_unit", "hari").strip().lower()
    if time_unit not in {"hari", "minggu"}:
        raise ValueError("Satuan waktu harus 'hari' atau 'minggu'.")
    duration_basis = request.form.get("duration_basis", "hari_kerja").strip().lower()
    if duration_basis not in {"hari_kerja", "hari_kalender"}:
        raise ValueError("Basis durasi harus 'hari kerja' atau 'hari kalender'.")
    date_values = {}
    for field, label in (("start_date", "Tanggal mulai"), ("target_date", "Target penyelesaian")):
        raw = request.form.get(field, "").strip()
        parsed = parse_iso_date(raw) if raw else None
        if raw and not parsed:
            raise ValueError(f"{label} tidak valid. Gunakan format YYYY-MM-DD.")
        date_values[field] = raw
    start = parse_iso_date(date_values["start_date"]) if date_values["start_date"] else None
    target = parse_iso_date(date_values["target_date"]) if date_values["target_date"] else None
    if start and target and target < start:
        raise ValueError("Target penyelesaian tidak boleh sebelum tanggal mulai.")
    return {
        "name": name,
        "description": request.form.get("description", "").strip(),
        "case_study": request.form.get("case_study", "").strip(),
        "time_unit": time_unit,
        "duration_basis": duration_basis,
        "start_date": date_values["start_date"],
        "target_date": date_values["target_date"],
    }


def activity_form_data(project_id, existing=None):
    code = request.form.get("activity_code", "").strip().upper()
    name = request.form.get("name", "").strip()
    if not code or not name:
        raise ValueError("ID dan nama aktivitas wajib diisi.")
    if len(code) > 12:
        raise ValueError("ID aktivitas maksimal 12 karakter.")
    cpm_duration = parse_number(request.form.get("cpm_duration"), "Durasi CPM")
    a = parse_number(request.form.get("optimistic_a"), "Estimasi optimistis")
    m = parse_number(request.form.get("most_likely_m"), "Estimasi paling mungkin")
    b = parse_number(request.form.get("pessimistic_b"), "Estimasi pesimistis")
    validate_pert_values(a, m, b)

    rows = db().execute(
        "SELECT id, activity_code, sort_order FROM activities WHERE project_id = ?",
        (project_id,),
    ).fetchall()
    code_to_id = {row["activity_code"]: row["id"] for row in rows}
    selected_codes = [x.strip().upper() for x in request.form.getlist("predecessors") if x.strip()]
    if code in selected_codes:
        raise ValueError("Aktivitas tidak boleh menjadi predecessor dirinya sendiri.")
    if len(selected_codes) != len(set(selected_codes)):
        raise ValueError("Predecessor yang sama dipilih lebih dari satu kali.")
    invalid = [x for x in selected_codes if x not in code_to_id or (existing and x == existing["activity_code"])]
    if invalid:
        raise ValueError("Predecessor tidak valid: " + ", ".join(invalid))
    if existing is None and code in code_to_id:
        raise ValueError(f"ID aktivitas {code} sudah digunakan dalam proyek ini.")
    if existing is not None and code != existing["activity_code"] and code in code_to_id:
        raise ValueError(f"ID aktivitas {code} sudah digunakan dalam proyek ini.")

    new_id_marker = f"NEW-{code}"
    candidate = []
    old_code = existing["activity_code"] if existing else None
    for row in rows:
        current = next((a for a in get_activities(project_id) if a["id"] == row["id"]), None)
        if not current:
            continue
        if old_code and old_code != code:
            current["predecessors"] = [
                code if predecessor == old_code else predecessor
                for predecessor in current["predecessors"]
            ]
        if existing and row["id"] == existing["id"]:
            current = {
                **current, "activity_code": code,
                "predecessors": selected_codes, "sort_order": current["sort_order"],
            }
        candidate.append(current)
    if existing is None:
        candidate.append({
            "activity_code": code, "predecessors": selected_codes,
            "sort_order": max((r["sort_order"] for r in rows), default=0) + 1,
        })
    try:
        topological_order([
            {"id": a["activity_code"], "predecessors": a.get("predecessors", []),
             "sort_order": a.get("sort_order", 0)}
            for a in candidate
        ])
    except GraphValidationError as exc:
        raise ValueError(str(exc))

    return {
        "code": code, "name": name,
        "description": request.form.get("description", "").strip(),
        "cpm": cpm_duration, "a": a, "m": m, "b": b,
        "predecessor_ids": [code_to_id[x] for x in selected_codes],
        "predecessor_codes": selected_codes,
    }


@bp.route("/login", methods=["GET", "POST"])
def login():
    if not _auth_enabled():
        return redirect(url_for("main.index"))
    if session.get("authenticated") and session.get("auth_fingerprint") == _auth_fingerprint():
        return redirect(url_for("main.index"))
    next_url = request.values.get("next", "")
    if request.method == "POST":
        ip = _client_ip()
        if _login_locked(ip):
            flash("Terlalu banyak percobaan. Coba lagi sekitar 10 menit.", "danger")
            return render_template("login.html", next_url=next_url, page_title="Masuk"), 429
        password = request.form.get("password", "")
        if _verify_password(password):
            session.clear()
            session["authenticated"] = True
            session["auth_fingerprint"] = _auth_fingerprint()
            session.permanent = True
            _clear_login_failures(ip)
            return redirect(_safe_next(next_url))
        _record_login_failure(ip)
        flash("Kata sandi salah.", "danger")
        return render_template("login.html", next_url=next_url, page_title="Masuk"), 401
    return render_template("login.html", next_url=next_url, page_title="Masuk")


@bp.post("/logout")
def logout():
    session.clear()
    if not _auth_enabled():
        return redirect(url_for("main.index"))
    flash("Anda telah keluar.", "info")
    return redirect(url_for("main.login"))


@bp.get("/")
def index():
    projects = db().execute(
        """SELECT p.*, COUNT(a.id) AS activity_count
           FROM projects p LEFT JOIN activities a ON a.project_id = p.id
           GROUP BY p.id ORDER BY p.updated_at DESC, p.id DESC"""
    ).fetchall()
    if not projects:
        return redirect(url_for("main.project_new"))
    return render_template("projects.html", projects=projects, page_title="Proyek")


@bp.get("/projects")
def projects():
    return index()


@bp.route("/projects/new", methods=["GET", "POST"])
def project_new():
    if request.method == "POST":
        try:
            data = project_form_data()
        except ValueError as exc:
            flash(str(exc), "danger")
        else:
            cur = db().execute(
                """INSERT INTO projects
                   (name, description, case_study, time_unit, duration_basis,
                    start_date, target_date)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (data["name"], data["description"], data["case_study"],
                 data["time_unit"], data["duration_basis"],
                 data["start_date"], data["target_date"]),
            )
            db().commit()
            flash("Proyek berhasil dibuat.", "success")
            return redirect(url_for("main.project_dashboard", project_id=cur.lastrowid))
    return render_template("project_form.html", project=None, page_title="Proyek baru")


@bp.route("/projects/<int:project_id>/edit", methods=["GET", "POST"])
@require_project
def project_edit(project):
    if request.method == "POST":
        try:
            data = project_form_data()
        except ValueError as exc:
            flash(str(exc), "danger")
        else:
            db().execute(
                """UPDATE projects SET name=?, description=?, case_study=?,
                   time_unit=?, duration_basis=?, start_date=?, target_date=?,
                   updated_at=CURRENT_TIMESTAMP WHERE id=?""",
                (data["name"], data["description"], data["case_study"],
                 data["time_unit"], data["duration_basis"],
                 data["start_date"], data["target_date"], project["id"]),
            )
            db().commit()
            flash("Perubahan proyek disimpan.", "success")
            return redirect(url_for("main.project_dashboard", project_id=project["id"]))
    return render_template("project_form.html", project=project, page_title="Ubah proyek")


@bp.post("/projects/<int:project_id>/delete")
@require_project
def project_delete(project):
    db().execute("DELETE FROM projects WHERE id=?", (project["id"],))
    db().commit()
    flash("Proyek berhasil dihapus.", "success")
    return redirect(url_for("main.index"))


@bp.post("/projects/<int:project_id>/duplicate")
@require_project
def project_duplicate(project):
    cur = db().execute(
        """INSERT INTO projects
           (name, description, case_study, time_unit, duration_basis,
            start_date, target_date)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (project["name"] + " — salinan", project["description"],
         project["case_study"], project["time_unit"], project["duration_basis"],
         project["start_date"], project["target_date"]),
    )
    new_project = cur.lastrowid
    old_activities = get_activities(project["id"])
    id_map = {}
    for activity in old_activities:
        result = db().execute(
            """INSERT INTO activities
               (project_id, activity_code, name, description, cpm_duration,
                optimistic_a, most_likely_m, pessimistic_b, sort_order)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (new_project, activity["activity_code"], activity["name"],
             activity["description"], activity["cpm_duration"],
             activity["optimistic_a"], activity["most_likely_m"],
             activity["pessimistic_b"], activity["sort_order"]),
        )
        id_map[activity["activity_code"]] = result.lastrowid
    for activity in old_activities:
        for pred in activity["predecessors"]:
            db().execute(
                """INSERT INTO activity_dependencies(project_id, activity_id, predecessor_id)
                   VALUES (?, ?, ?)""",
                (new_project, id_map[activity["activity_code"]], id_map[pred]),
            )
    db().commit()
    flash("Salinan proyek berhasil dibuat dan dapat diedit secara terpisah.", "success")
    return redirect(url_for("main.project_dashboard", project_id=new_project))


@bp.get("/projects/<int:project_id>")
@require_project
def project_dashboard(project):
    activities, cpm = project_analysis(project["id"])
    project_target = project_target_duration(project)
    pert_target = project_target
    pert = analyze_pert(activities, cpm, pert_target)
    target_meta = target_context(project, cpm, pert)
    noncritical_count = max(0, len(activities) - len(cpm["critical_activities"]))
    scenario_rows = scenario_summaries(project)
    scenarios = [item["scenario"] for item in scenario_rows]
    scenario_duplicates = {
        item["scenario"]["id"]: item["duplicate_of"] for item in scenario_rows
    }
    snapshot_labels = scenario_snapshot_labels(scenarios)
    checklist = [
        {
            "key": "activities",
            "label": "Lengkapi data aktivitas",
            "description": "Isi kode, nama, durasi CPM, estimasi a/m/b, dan predecessor.",
            "done": bool(activities),
            "endpoint": "main.activity_list",
            "action": "Kelola aktivitas",
        },
        {
            "key": "cpm",
            "label": "Periksa analisis CPM",
            "description": "Tinjau ES, EF, LS, LF, slack, dan jalur kritis.",
            "done": bool(activities and cpm["critical_paths"]),
            "endpoint": "main.cpm_page",
            "action": "Buka CPM",
        },
        {
            "key": "pert",
            "label": "Periksa analisis PERT",
            "description": "Lihat TE, varians, SD, Z, dan peluang terhadap target.",
            "done": bool(pert["chosen"]),
            "endpoint": "main.pert_page",
            "action": "Buka PERT",
        },
        {
            "key": "scenario",
            "label": "Buat simulasi skenario",
            "description": "Uji perubahan durasi tanpa mengubah baseline.",
            "done": bool(scenarios),
            "endpoint": "main.scenario_new",
            "action": "Buat skenario",
        },
        {
            "key": "report",
            "label": "Tinjau laporan",
            "description": "Baca ringkasan CPM, PERT, Gantt, dan perbandingan skenario.",
            "done": bool(activities),
            "endpoint": "main.report_page",
            "action": "Buka laporan",
        },
    ]
    next_step = next((item for item in checklist if not item["done"]), None)
    return render_template(
        "dashboard.html", project=project, activities=activities, cpm=cpm,
        pert=pert, scenarios=scenarios, noncritical_count=noncritical_count,
        scenario_duplicates=scenario_duplicates,
        project_target=project_target, pert_target=pert_target,
        target_meta=target_meta, snapshot_labels=snapshot_labels,
        checklist=checklist, next_step=next_step,
        page_title=project["name"],
    )


@bp.route("/projects/<int:project_id>/activities", methods=["GET", "POST"])
@require_project
def activity_list(project):
    if request.method == "POST":
        try:
            data = activity_form_data(project["id"])
            cur = db().execute(
                """INSERT INTO activities
                   (project_id, activity_code, name, description, cpm_duration,
                    optimistic_a, most_likely_m, pessimistic_b, sort_order)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (project["id"], data["code"], data["name"], data["description"],
                 data["cpm"], data["a"], data["m"], data["b"],
                 db().execute("SELECT COALESCE(MAX(sort_order), 0) + 1 FROM activities WHERE project_id=?",
                              (project["id"],)).fetchone()[0]),
            )
            activity_id = cur.lastrowid
            for predecessor_id in data["predecessor_ids"]:
                db().execute(
                    """INSERT INTO activity_dependencies(project_id, activity_id, predecessor_id)
                       VALUES (?, ?, ?)""",
                    (project["id"], activity_id, predecessor_id),
                )
            db().execute("UPDATE projects SET updated_at=CURRENT_TIMESTAMP WHERE id=?", (project["id"],))
            db().commit()
            flash(f"Aktivitas {data['code']} berhasil ditambahkan.", "success")
            return redirect(url_for("main.activity_list", project_id=project["id"]))
        except (ValueError, sqlite3.IntegrityError) as exc:
            db().rollback()
            flash(str(exc), "danger")
    activities = get_activities(project["id"])
    return render_template(
        "activities.html", project=project, activities=activities,
        edit_activity=None, page_title="Aktivitas",
    )


@bp.route("/projects/<int:project_id>/activities/<int:activity_id>/edit", methods=["GET", "POST"])
@require_project
def activity_edit(project, activity_id):
    row = db().execute(
        "SELECT * FROM activities WHERE id=? AND project_id=?", (activity_id, project["id"])
    ).fetchone()
    if not row:
        abort(404)
    activity = dict(row)
    activity["predecessors"] = [
        r["predecessor_code"] for r in db().execute(
            """SELECT p.activity_code AS predecessor_code FROM activity_dependencies d
               JOIN activities p ON p.id=d.predecessor_id WHERE d.activity_id=?""",
            (activity_id,),
        ).fetchall()
    ]
    if request.method == "POST":
        try:
            data = activity_form_data(project["id"], activity)
            db().execute(
                """UPDATE activities SET activity_code=?, name=?, description=?,
                   cpm_duration=?, optimistic_a=?, most_likely_m=?, pessimistic_b=?
                   WHERE id=? AND project_id=?""",
                (data["code"], data["name"], data["description"], data["cpm"],
                 data["a"], data["m"], data["b"], activity_id, project["id"]),
            )
            db().execute("DELETE FROM activity_dependencies WHERE activity_id=?", (activity_id,))
            for predecessor_id in data["predecessor_ids"]:
                db().execute(
                    """INSERT INTO activity_dependencies(project_id, activity_id, predecessor_id)
                       VALUES (?, ?, ?)""",
                    (project["id"], activity_id, predecessor_id),
                )
            db().execute("UPDATE projects SET updated_at=CURRENT_TIMESTAMP WHERE id=?", (project["id"],))
            db().commit()
            flash(f"Aktivitas {data['code']} berhasil diperbarui.", "success")
            return redirect(url_for("main.activity_list", project_id=project["id"]))
        except (ValueError, sqlite3.IntegrityError) as exc:
            db().rollback()
            flash(str(exc), "danger")
    activities = get_activities(project["id"])
    return render_template(
        "activities.html", project=project, activities=activities,
        edit_activity=activity, page_title="Ubah aktivitas",
    )


@bp.post("/projects/<int:project_id>/activities/<int:activity_id>/delete")
@require_project
def activity_delete(project, activity_id):
    row = db().execute(
        "SELECT activity_code FROM activities WHERE id=? AND project_id=?",
        (activity_id, project["id"]),
    ).fetchone()
    if not row:
        abort(404)
    db().execute("DELETE FROM activities WHERE id=?", (activity_id,))
    db().execute("UPDATE projects SET updated_at=CURRENT_TIMESTAMP WHERE id=?", (project["id"],))
    db().commit()
    flash(f"Aktivitas {row['activity_code']} dihapus. Dependensi terkait ikut dihapus.", "success")
    return redirect(url_for("main.activity_list", project_id=project["id"]))


@bp.get("/projects/<int:project_id>/cpm")
@require_project
def cpm_page(project):
    activities, cpm = project_analysis(project["id"])
    manual_steps = build_cpm_audit(activities, cpm)
    requested_scenario = request.args.get("scenario", type=int)
    scenario_warning = None
    scenario_detail_url = None
    if requested_scenario is not None:
        scenario = db().execute(
            "SELECT id, name FROM scenarios WHERE id=? AND project_id=?",
            (requested_scenario, project["id"]),
        ).fetchone()
        if scenario:
            scenario_detail_url = url_for(
                "main.scenario_detail", project_id=project["id"],
                scenario_id=scenario["id"],
            )
            scenario_warning = (
                f"Halaman CPM selalu menampilkan baseline. Parameter skenario "
                f"{scenario['name']} diabaikan; buka detail skenario untuk jadwal "
                f"CPM skenario."
            )
        else:
            scenario_warning = (
                f"Parameter skenario {requested_scenario} tidak ditemukan pada proyek "
                f"ini dan diabaikan. Halaman CPM menampilkan baseline."
            )
    return render_template(
        "cpm.html", project=project, activities=activities, cpm=cpm,
        manual_steps=manual_steps, scenario_warning=scenario_warning,
        scenario_detail_url=scenario_detail_url, page_title="Analisis CPM",
    )


@bp.get("/projects/<int:project_id>/network")
@require_project
def network_page(project):
    activities, cpm = project_analysis(project["id"])
    diagram = network_layout([{**a, "id": a["activity_code"]} for a in activities], cpm)
    return render_template(
        "network.html", project=project, activities=activities, cpm=cpm,
        diagram=diagram, page_title="Jaringan proyek",
    )


@bp.get("/projects/<int:project_id>/pert")
@require_project
def pert_page(project):
    scenarios = scenario_choices(project["id"])
    scenario_id = request.args.get("scenario", type=int)
    selected_scenario, redirect_response = resolve_scenario(
        project["id"], scenario_id, "main.pert_page"
    )
    if redirect_response:
        return redirect_response
    if selected_scenario:
        scenario_id = selected_scenario["id"]
        activities, cpm = project_analysis(project["id"], scenario_id)
    else:
        scenario_id = None
        activities, cpm = project_analysis(project["id"])

    project_target = project_target_duration(project)
    target = project_target
    if target is None:
        target, target_error = parse_target(request.args.get("target", ""), None)
        if target_error:
            flash(target_error, "danger")
    try:
        path_index = max(0, int(request.args.get("path", "0")))
    except ValueError:
        path_index = 0
    pert = analyze_pert(activities, cpm, target, path_index)
    path_index = pert["selected_path"]
    manual_pert = build_pert_audit(activities, cpm, target, path_index)
    distribution_chart = normal_distribution_chart(pert["chosen"])
    target_meta = target_context(project, cpm, pert)
    return render_template(
        "pert.html", project=project, activities=activities, cpm=cpm,
        pert=pert, manual_pert=manual_pert, path_index=path_index, target=target,
        distribution_chart=distribution_chart, scenarios=scenarios,
        selected_scenario=selected_scenario, scenario_id=scenario_id,
        project_target=project_target, target_meta=target_meta,
        page_title="Analisis PERT",
    )


@bp.get("/projects/<int:project_id>/gantt")
@require_project
def gantt_page(project):
    baseline_activities, baseline_cpm = project_analysis(project["id"])
    scenarios = scenario_choices(project["id"])
    scenario_id = request.args.get("scenario", type=int)
    selected_scenario, redirect_response = resolve_scenario(
        project["id"], scenario_id, "main.gantt_page"
    )
    if redirect_response:
        return redirect_response
    activities, cpm = baseline_activities, baseline_cpm
    if selected_scenario:
        activities, cpm = project_analysis(project["id"], selected_scenario["id"])
    target = project_target_duration(project)
    max_days = max(baseline_cpm["duration"], cpm["duration"], target or 0, 1)
    target_meta = target_context(project, cpm, None)
    return render_template(
        "gantt.html", project=project, activities=activities, cpm=cpm,
        baseline_activities=baseline_activities, baseline_cpm=baseline_cpm,
        max_days=max_days, target=target, target_meta=target_meta,
        selected_scenario=selected_scenario, scenarios=scenarios, page_title="Gantt Chart",
    )


@bp.get("/projects/<int:project_id>/gantt/export.csv")
@require_project
def gantt_export_csv(project):
    scenario_id = request.args.get("scenario", type=int)
    selected_scenario, redirect_response = resolve_scenario(
        project["id"], scenario_id, "main.gantt_export_csv"
    )
    if redirect_response:
        return redirect_response
    activities, cpm = project_analysis(
        project["id"], selected_scenario["id"] if selected_scenario else None
    )
    _baseline_activities, baseline_cpm = project_analysis(project["id"])
    target = project_target_duration(project)
    target_meta = target_context(project, cpm, None)
    baseline_meta = target_context(project, baseline_cpm, None)
    output = io.StringIO(newline="")
    output.write("\ufeff")
    writer = csv.writer(output)
    writer.writerow(["JADWAL PROYEK", project["name"]])
    writer.writerow([
        "Jadwal",
        f"Skenario: {selected_scenario['name']}" if selected_scenario else "Baseline",
    ])
    writer.writerow(["Satuan waktu", unit_of(project)])
    writer.writerow(["Basis durasi", target_meta["target_basis_label"]])
    writer.writerow(["Target global", target if target is not None else "-"])
    writer.writerow(["Tanggal target", project["target_date"] or "-"])
    writer.writerow(["Selesai CPM baseline", baseline_meta["finish_date"] or "-"])
    if selected_scenario:
        writer.writerow(["Selesai CPM skenario", target_meta["finish_date"] or "-"])
    writer.writerow([])
    writer.writerow([
        "No", "ID", "Aktivitas", "Predecessor", "Durasi", "ES", "EF",
        "LS", "LF", "Slack", "Status",
    ])
    for index, activity in enumerate(activities, start=1):
        timing = cpm["timings"][activity["activity_code"]]
        writer.writerow([
            index, activity["activity_code"], activity["name"],
            ", ".join(activity["predecessors"]), activity["cpm_duration"],
            timing["es"], timing["ef"], timing["ls"], timing["lf"],
            timing["slack"], "Kritis" if timing["slack"] == 0 else "Nonkritis",
        ])
    name = f"gantt-proyek-{project['id']}-" + (
        f"skenario-{selected_scenario['id']}" if selected_scenario else "baseline"
    ) + ".csv"
    return Response(
        output.getvalue(),
        content_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@bp.get("/projects/<int:project_id>/gantt/export.xlsx")
@require_project
def gantt_export_xlsx(project):
    scenario_id = request.args.get("scenario", type=int)
    selected_scenario, redirect_response = resolve_scenario(
        project["id"], scenario_id, "main.gantt_export_xlsx"
    )
    if redirect_response:
        return redirect_response
    activities, cpm = project_analysis(
        project["id"], selected_scenario["id"] if selected_scenario else None
    )
    _baseline_activities, baseline_cpm = project_analysis(project["id"])
    target = project_target_duration(project)
    target_meta = target_context(project, cpm, None)
    baseline_meta = target_context(project, baseline_cpm, None)
    schedule = "Baseline" if not selected_scenario else (
        f"Skenario: {selected_scenario['name']}"
    )
    rows = [
        [(f"JADWAL PROYEK — {project['name']}", "title")],
        [(f"{schedule} · satuan waktu: {unit_of(project)} · basis: {duration_basis_label(project)}", "subtitle")],
        [],
        [("INFORMASI JADWAL", "section")],
        [("Basis durasi", "text"), (target_meta["target_basis_label"], "text")],
        [("Target global", "text"), (target, "number")],
        [("Tanggal target", "text"), (project["target_date"] or "-", "text")],
        [("Selesai CPM baseline", "text"), (baseline_meta["finish_date"], "text")],
    ]
    if selected_scenario:
        rows.append(
            [("Selesai CPM skenario", "text"), (target_meta["finish_date"], "text")]
        )
    rows.extend([
        [],
        [
            ("No", "header"), ("ID", "header"), ("Aktivitas", "header"),
            ("Predecessor", "header"), ("Durasi", "header"), ("ES", "header"),
            ("EF", "header"), ("LS", "header"), ("LF", "header"),
            ("Slack", "header"), ("Status", "header"),
        ],
    ])
    header_row = len(rows)
    for index, activity in enumerate(activities, start=1):
        timing = cpm["timings"][activity["activity_code"]]
        critical = timing["slack"] == 0
        text = "critical_text" if critical else "text"
        number = "critical_number" if critical else "number"
        integer = "critical_integer" if critical else "integer"
        rows.append([
            (index, integer),
            (activity["activity_code"], text),
            (activity["name"], text),
            (", ".join(activity["predecessors"]), text),
            (activity["cpm_duration"], number),
            (timing["es"], number),
            (timing["ef"], number),
            (timing["ls"], number),
            (timing["lf"], number),
            (timing["slack"], number),
            ("Kritis" if critical else "Nonkritis", text),
        ])
    last_row = header_row + len(activities)
    data = build_workbook([{
        "name": "Jadwal",
        "widths": [6, 8, 44, 18, 10, 9, 9, 9, 9, 9, 12],
        "freeze_rows": header_row,
        "autofilter": f"A{header_row}:K{last_row}",
        "rows": rows,
    }])
    name = f"gantt-proyek-{project['id']}-" + (
        f"skenario-{selected_scenario['id']}" if selected_scenario else "baseline"
    ) + ".xlsx"
    return Response(
        data,
        content_type=XLSX_MIME,
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@bp.route("/projects/<int:project_id>/scenarios/new", methods=["GET", "POST"])
@require_project
def scenario_new(project):
    baseline_activities, baseline_cpm = project_analysis(project["id"])
    context = dataset_context(project["id"])
    project_target = project_target_duration(project)
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        if not name:
            flash("Nama skenario wajib diisi.", "danger")
        else:
            try:
                overrides = []
                snapshot_values = []
                has_override_fields = any(
                    f"cpm_{activity['id']}" in request.form
                    for activity in baseline_activities
                )
                if has_override_fields:
                    for activity in baseline_activities:
                        suffix = str(activity["id"])
                        values = (
                            parse_number(
                                request.form.get(f"cpm_{suffix}"),
                                f"Durasi CPM {activity['activity_code']}",
                            ),
                            parse_number(
                                request.form.get(f"a_{suffix}"),
                                f"a {activity['activity_code']}",
                            ),
                            parse_number(
                                request.form.get(f"m_{suffix}"),
                                f"m {activity['activity_code']}",
                            ),
                            parse_number(
                                request.form.get(f"b_{suffix}"),
                                f"b {activity['activity_code']}",
                            ),
                        )
                        validate_pert_values(*values[1:])
                        overrides.append((activity, *values))
                        snapshot_values.append((activity["id"], *values))
                else:
                    snapshot_values = [
                        (activity["id"], activity["cpm_duration"],
                         activity["optimistic_a"], activity["most_likely_m"],
                         activity["pessimistic_b"])
                        for activity in baseline_activities
                    ]
                cur = db().execute(
                    "INSERT INTO scenarios(project_id, name, description) VALUES (?, ?, ?)",
                    (project["id"], name, request.form.get("description", "").strip()),
                )
                scenario_id = cur.lastrowid
                for activity, cpm_value, a, m, b in overrides:
                    stored = (
                        cpm_value if cpm_value != activity["cpm_duration"] else None,
                        a if a != activity["optimistic_a"] else None,
                        m if m != activity["most_likely_m"] else None,
                        b if b != activity["pessimistic_b"] else None,
                    )
                    if any(value is not None for value in stored):
                        db().execute(
                            """INSERT INTO scenario_activity_durations
                               (scenario_id, activity_id, cpm_duration_override,
                                a_override, m_override, b_override)
                               VALUES (?, ?, ?, ?, ?, ?)""",
                            (scenario_id, activity["id"], *stored),
                        )
                save_scenario_snapshot(scenario_id, snapshot_values)
                db().execute(
                    "UPDATE projects SET updated_at=CURRENT_TIMESTAMP WHERE id=?",
                    (project["id"],),
                )
                db().commit()
                flash("Skenario dibuat; baseline tidak diubah.", "success")
                return redirect(url_for(
                    "main.scenario_detail", project_id=project["id"],
                    scenario_id=scenario_id,
                ))
            except (ValueError, sqlite3.IntegrityError) as exc:
                db().rollback()
                flash(str(exc), "danger")
    target_meta = target_context(project, baseline_cpm, None)
    return render_template(
        "scenario_new.html", project=project, activities=baseline_activities,
        baseline_cpm=baseline_cpm, project_target=project_target,
        target_meta=target_meta, **context, page_title="Skenario baru",
    )


@bp.get("/projects/<int:project_id>/scenarios")
@require_project
def scenario_index(project):
    rows = scenario_summaries(project)
    return render_template(
        "scenarios.html", project=project, scenario_rows=rows,
        page_title="Daftar skenario",
    )


@bp.post("/projects/<int:project_id>/scenarios/<int:scenario_id>/edit")
@require_project
def scenario_update(project, scenario_id):
    scenario = db().execute(
        "SELECT * FROM scenarios WHERE id=? AND project_id=?",
        (scenario_id, project["id"]),
    ).fetchone()
    if not scenario:
        abort(404)
    name = request.form.get("name", "").strip()
    description = request.form.get("description", "").strip()
    if not name:
        flash("Nama skenario wajib diisi.", "danger")
    elif len(name) > 120:
        flash("Nama skenario maksimal 120 karakter.", "danger")
    else:
        db().execute(
            "UPDATE scenarios SET name=?, description=? WHERE id=? AND project_id=?",
            (name, description, scenario_id, project["id"]),
        )
        db().execute(
            "UPDATE projects SET updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (project["id"],),
        )
        db().commit()
        flash("Identitas skenario diperbarui. Baseline tetap utuh.", "success")
    return redirect(url_for(
        "main.scenario_detail", project_id=project["id"], scenario_id=scenario_id,
    ))


@bp.route("/projects/<int:project_id>/scenarios/<int:scenario_id>", methods=["GET", "POST"])
@require_project
def scenario_detail(project, scenario_id):
    scenario = db().execute(
        "SELECT * FROM scenarios WHERE id=? AND project_id=?", (scenario_id, project["id"])
    ).fetchone()
    if not scenario:
        abort(404)
    baseline_activities = get_activities(project["id"])
    if request.method == "POST":
        try:
            changes = []
            for activity in baseline_activities:
                suffix = str(activity["id"])
                values = (
                    parse_number(request.form.get(f"cpm_{suffix}"), f"Durasi CPM {activity['activity_code']}"),
                    parse_number(request.form.get(f"a_{suffix}"), f"a {activity['activity_code']}"),
                    parse_number(request.form.get(f"m_{suffix}"), f"m {activity['activity_code']}"),
                    parse_number(request.form.get(f"b_{suffix}"), f"b {activity['activity_code']}"),
                )
                validate_pert_values(*values[1:])
                changes.append((activity["id"], *values))
            for activity_id, cpm_value, a, m, b in changes:
                base = next(item for item in baseline_activities if item["id"] == activity_id)
                overrides = (
                    cpm_value if cpm_value != base["cpm_duration"] else None,
                    a if a != base["optimistic_a"] else None,
                    m if m != base["most_likely_m"] else None,
                    b if b != base["pessimistic_b"] else None,
                )
                db().execute(
                    """INSERT INTO scenario_activity_durations
                       (scenario_id, activity_id, cpm_duration_override, a_override, m_override, b_override)
                       VALUES (?, ?, ?, ?, ?, ?)
                       ON CONFLICT(scenario_id, activity_id) DO UPDATE SET
                       cpm_duration_override=excluded.cpm_duration_override,
                       a_override=excluded.a_override, m_override=excluded.m_override,
                       b_override=excluded.b_override""",
                    (scenario_id, activity_id, *overrides),
                )
            save_scenario_snapshot(scenario_id, changes)
            db().commit()
            flash("Perubahan skenario disimpan. Data baseline tetap utuh.", "success")
            return redirect(url_for("main.scenario_detail", project_id=project["id"],
                                    scenario_id=scenario_id))
        except (ValueError, sqlite3.IntegrityError) as exc:
            db().rollback()
            flash(str(exc), "danger")

    activities, cpm = project_analysis(project["id"], scenario_id)
    base_activities, base_cpm = project_analysis(project["id"])
    project_target = project_target_duration(project)
    target = project_target
    scenario_pert = analyze_pert(activities, cpm, target)
    baseline_pert = analyze_pert(base_activities, base_cpm, target)
    target_meta = target_context(project, cpm, scenario_pert)
    overrides = db().execute(
        "SELECT * FROM scenario_activity_durations WHERE scenario_id=?", (scenario_id,)
    ).fetchall()
    override_map = {row["activity_id"]: dict(row) for row in overrides}
    return render_template(
        "scenario_detail.html", project=project, scenario=scenario,
        activities=activities, cpm=cpm, baseline_cpm=base_cpm,
        baseline_activities=base_activities, override_map=override_map,
        comparison=compare_results(base_cpm, cpm), scenario_pert=scenario_pert,
        baseline_pert=baseline_pert, target=target, project_target=project_target,
        target_meta=target_meta,
        snapshot_frozen_at=scenario_snapshot_labels([scenario]).get(scenario["id"]),
        page_title=scenario["name"],
    )


@bp.post("/projects/<int:project_id>/scenarios/seed-reference")
@require_project
def scenario_seed_reference(project):
    activities = get_activities(project["id"])
    info = identify_dataset(activities)
    dataset = info["dataset"]
    if not dataset:
        flash(f"{info['message']} Preset tidak dibuat.", "warning")
        return redirect(url_for("main.project_dashboard", project_id=project["id"]))

    by_code = {activity["activity_code"]: activity for activity in activities}
    created = 0
    skipped = 0
    for preset in dataset["presets"]:
        activity = by_code.get(preset["code"])
        if not activity:
            continue
        desired = preset_override_values(activity, preset)
        if preset_already_exists(project["id"], activity["id"], desired):
            skipped += 1
            continue
        cur = db().execute(
            "INSERT INTO scenarios(project_id, name, description) VALUES (?, ?, ?)",
            (project["id"], preset["name"], preset["description"]),
        )
        if any(value is not None for value in desired):
            db().execute(
                """INSERT INTO scenario_activity_durations
                   (scenario_id, activity_id, cpm_duration_override,
                    a_override, m_override, b_override)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (cur.lastrowid, activity["id"], *desired),
            )
        preset_activities = effective_activities(activities, {
            str(activity["id"]): {
                "cpm_duration_override": desired[0],
                "a_override": desired[1],
                "m_override": desired[2],
                "b_override": desired[3],
            }
        })
        save_scenario_snapshot(cur.lastrowid, [
            (item["id"], item["cpm_duration"], item["optimistic_a"],
             item["most_likely_m"], item["pessimistic_b"])
            for item in preset_activities
        ])
        created += 1
    db().execute("UPDATE projects SET updated_at=CURRENT_TIMESTAMP WHERE id=?", (project["id"],))
    db().commit()
    if created:
        flash(
            f"{created} skenario preset dibuat dari {dataset['label']}. "
            "Baseline tidak berubah.",
            "success",
        )
    elif skipped:
        flash(
            f"Ketiga skenario preset untuk {dataset['label']} sudah tersedia. "
            "Tidak ada duplikat yang dibuat.",
            "info",
        )
    else:
        flash("Preset tidak dapat dibuat karena aktivitas acuan tidak ditemukan.", "warning")
    return redirect(url_for("main.project_dashboard", project_id=project["id"]))


@bp.post("/projects/<int:project_id>/scenarios/<int:scenario_id>/delete")
@require_project
def scenario_delete(project, scenario_id):
    scenario = db().execute(
        "SELECT id, name FROM scenarios WHERE id=? AND project_id=?",
        (scenario_id, project["id"]),
    ).fetchone()
    if not scenario:
        abort(404)
    db().execute(
        "DELETE FROM scenarios WHERE id=? AND project_id=?",
        (scenario_id, project["id"]),
    )
    db().execute(
        "UPDATE projects SET updated_at=CURRENT_TIMESTAMP WHERE id=?",
        (project["id"],),
    )
    db().commit()
    flash(f"Skenario {scenario['name']} dihapus. Baseline tetap utuh.", "success")
    return redirect(url_for("main.scenario_index", project_id=project["id"]))


@bp.get("/projects/<int:project_id>/report")
@require_project
def report_page(project):
    activities, cpm = project_analysis(project["id"])
    project_target = project_target_duration(project)
    target = project_target
    pert = analyze_pert(activities, cpm, target)
    target_meta = target_context(project, cpm, pert)
    scenarios = report_scenarios(project["id"])
    raw_scenario_count = db().execute(
        "SELECT COUNT(*) FROM scenarios WHERE project_id=?", (project["id"],)
    ).fetchone()[0]
    duplicate_scenario_count = max(0, raw_scenario_count - len(scenarios))
    selected_scenario, redirect_response = resolve_scenario(
        project["id"], request.args.get("scenario", type=int), "main.report_page"
    )
    if redirect_response:
        return redirect_response
    reports = []
    for scenario in scenarios:
        scenario_activities, scenario_cpm = project_analysis(project["id"], scenario["id"])
        comparison = compare_results(cpm, scenario_cpm)
        scenario_pert = analyze_pert(scenario_activities, scenario_cpm, target)
        scenario_target_meta = target_context(project, scenario_cpm, scenario_pert)
        reports.append({
            "scenario": scenario,
            "activities": scenario_activities,
            "cpm": scenario_cpm,
            "pert": scenario_pert,
            "comparison": comparison,
            "target_meta": scenario_target_meta,
            "pert_finish": project_finish_date(project, scenario_pert["project_te"]),
            "diagram": network_layout(
                [{**a, "id": a["activity_code"]} for a in scenario_activities],
                scenario_cpm, compact=True,
            ),
        })
    selected = None
    if selected_scenario:
        selected = next(
            (item for item in reports if item["scenario"]["id"] == selected_scenario["id"]),
            None,
        )
    largest = max(reports, key=lambda item: abs(item["comparison"]["duration_delta"]), default=None)
    changed_paths = [item for item in reports if item["comparison"]["critical_paths_changed"]]
    insights = {
        "largest_scenario": largest,
        "path_changing_scenarios": changed_paths,
        "critical_count": len(cpm["critical_activities"]),
        "margin": target_meta["margin_cpm"],
        "margin_pert": target_meta["margin_pert"],
    }
    view_activities = selected["activities"] if selected else activities
    view_cpm = selected["cpm"] if selected else cpm
    view_pert = selected["pert"] if selected else pert
    selected_target_meta = selected["target_meta"] if selected else None
    report_max_days = max(cpm["duration"], view_cpm["duration"], target or 0, 1)
    baseline_diagram = network_layout(
        [{**a, "id": a["activity_code"]} for a in activities], cpm, compact=True
    )
    selected_diagram = selected["diagram"] if selected else None
    baseline_pert_finish = project_finish_date(project, pert["project_te"])
    selected_pert_finish = selected["pert_finish"] if selected else None
    return render_template(
        "report.html", project=project, activities=activities, cpm=cpm,
        pert=pert, reports=reports, target=target, project_target=project_target,
        target_meta=target_meta, selected_target_meta=selected_target_meta,
        insights=insights, scenarios=scenarios, selected=selected,
        selected_scenario=selected_scenario if selected else None,
        view_activities=view_activities, view_cpm=view_cpm, view_pert=view_pert,
        report_max_days=report_max_days,
        raw_scenario_count=raw_scenario_count,
        duplicate_scenario_count=duplicate_scenario_count,
        baseline_diagram=baseline_diagram, selected_diagram=selected_diagram,
        baseline_pert_finish=baseline_pert_finish,
        selected_pert_finish=selected_pert_finish,
        snapshot_labels=scenario_snapshot_labels(scenarios),
        page_title="Laporan",
    )


@bp.get("/projects/<int:project_id>/report/export.csv")
@require_project
def report_export_csv(project):
    activities, cpm = project_analysis(project["id"])
    project_target = project_target_duration(project)
    target = project_target
    pert = analyze_pert(activities, cpm, target)
    target_meta = target_context(project, cpm, pert)
    scenarios = report_scenarios(project["id"])
    selected_scenario, redirect_response = resolve_scenario(
        project["id"], request.args.get("scenario", type=int),
        "main.report_export_csv",
    )
    if redirect_response:
        return redirect_response
    comparison_rows = []
    for scenario in scenarios:
        scenario_activities, scenario_cpm = project_analysis(project["id"], scenario["id"])
        comparison = compare_results(cpm, scenario_cpm)
        comparison_rows.append({
            "scenario": scenario,
            "activities": scenario_activities,
            "cpm": scenario_cpm,
            "pert": analyze_pert(scenario_activities, scenario_cpm, target),
            "comparison": comparison,
        })
    selected = next(
        (item for item in comparison_rows
         if selected_scenario and item["scenario"]["id"] == selected_scenario["id"]),
        None,
    )
    selected_target_meta = (
        target_context(project, selected["cpm"], selected["pert"]) if selected else None
    )

    output = io.StringIO(newline="")
    output.write("\ufeff")
    writer = csv.writer(output)
    writer.writerow(["LAPORAN HASIL PROYEK", project["name"]])
    writer.writerow(["ID proyek", project["id"]])
    writer.writerow(["Kasus studi", project["case_study"]])
    writer.writerow(["Deskripsi", project["description"]])
    writer.writerow(["Satuan waktu", unit_of(project)])
    writer.writerow(["Basis durasi", target_meta["target_basis_label"]])
    writer.writerow(["Tanggal mulai", project["start_date"] or "-"])
    writer.writerow(["Target penyelesaian", project["target_date"] or "-"])
    writer.writerow(["Target durasi", target if target is not None else "-"])
    writer.writerow(["Tanggal selesai CPM baseline", target_meta["finish_date"] or "-"])
    if selected:
        writer.writerow([
            "Tanggal selesai CPM skenario",
            selected_target_meta["finish_date"] or "-",
        ])
    writer.writerow([
        "Margin CPM baseline", target_meta["margin_cpm"]
        if target_meta["margin_cpm"] is not None else "-",
    ])
    writer.writerow([
        "Margin PERT baseline", target_meta["margin_pert"]
        if target_meta["margin_pert"] is not None else "-",
    ])
    if selected:
        writer.writerow([
            "Margin CPM skenario", selected_target_meta["margin_cpm"]
            if selected_target_meta["margin_cpm"] is not None else "-",
        ])
        writer.writerow([
            "Margin PERT skenario", selected_target_meta["margin_pert"]
            if selected_target_meta["margin_pert"] is not None else "-",
        ])
    writer.writerow([
        "Skenario terpilih",
        selected["scenario"]["name"] if selected else "Baseline",
    ])
    writer.writerow(["Durasi CPM baseline", cpm["duration"]])
    writer.writerow(["TE proyek PERT baseline", pert["project_te"]])
    writer.writerow(["Jumlah aktivitas kritis CPM baseline", len(cpm["critical_activities"])])
    if pert["chosen"]:
        writer.writerow(["Varians jalur PERT terpilih", pert["chosen"]["variance"]])
        writer.writerow(["SD jalur PERT terpilih", pert["chosen"]["sd"]])
        writer.writerow([
            "Peluang mencapai target",
            pert["chosen"]["probability"]
            if pert["chosen"]["probability"] is not None else "-",
        ])
    for index, path in enumerate(cpm["critical_paths"], start=1):
        writer.writerow([f"Jalur kritis CPM {index}", " → ".join(path)])
    for index, path in enumerate(pert["paths"], start=1):
        writer.writerow([f"Jalur kritis PERT {index}", " → ".join(path["activities"])])

    writer.writerow([])
    writer.writerow(["PELUANG PER JALUR KRITIS PERT"])
    writer.writerow(["Jalur", "Aktivitas", "TE", "Varians", "SD", "Z", "Peluang"])
    for index, path in enumerate(pert["path_probabilities"], start=1):
        writer.writerow([
            f"Jalur {index}", " → ".join(path["activities"]), path["te"],
            path["variance"], path["sd"], path["z"], path["probability"],
        ])
    writer.writerow(["Catatan", pert["probability_note"]])

    writer.writerow([])
    writer.writerow(["DAFTAR AKTIVITAS, CPM, DAN PERT"])
    writer.writerow([
        "No", "ID", "Aktivitas", "Predecessor", "Durasi CPM", "ES", "EF",
        "LS", "LF", "Slack", "Status", "a", "m", "b", "TE", "Varians", "SD",
    ])
    for index, activity in enumerate(activities, start=1):
        timing = cpm["timings"][activity["activity_code"]]
        estimate = pert["estimates"][activity["activity_code"]]
        writer.writerow([
            index, activity["activity_code"], activity["name"],
            ", ".join(activity["predecessors"]), activity["cpm_duration"],
            timing["es"], timing["ef"], timing["ls"], timing["lf"], timing["slack"],
            "Kritis" if timing["slack"] == 0 else "Nonkritis",
            activity["optimistic_a"], activity["most_likely_m"],
            activity["pessimistic_b"], estimate["te"], estimate["variance"],
            estimate["sd"],
        ])

    writer.writerow([])
    writer.writerow(["PERBANDINGAN JADWAL SKENARIO"])
    writer.writerow([
        "Skenario", "Durasi baseline", "Durasi skenario", "Delta durasi",
        "Jumlah kritis baseline", "Jumlah kritis skenario",
        "Jalur kritis berubah", "Jalur kritis skenario",
    ])
    for item in comparison_rows:
        writer.writerow([
            item["scenario"]["name"], cpm["duration"], item["cpm"]["duration"],
            item["comparison"]["duration_delta"], len(cpm["critical_activities"]),
            len(item["cpm"]["critical_activities"]),
            "Ya" if item["comparison"]["critical_paths_changed"] else "Tidak",
            "; ".join(" → ".join(path) for path in item["cpm"]["critical_paths"]),
        ])
    for item in comparison_rows:
        writer.writerow([])
        writer.writerow([f"PERBANDINGAN AKTIVITAS · {item['scenario']['name']}"])
        writer.writerow([
            "ID", "Delta ES", "Delta EF", "Delta LS", "Delta LF",
            "Delta Slack", "Perubahan status",
        ])
        for row in item["comparison"]["activities"]:
            status = "Menjadi kritis" if row["became_critical"] else (
                "Tidak lagi kritis" if row["stopped_critical"] else "-"
            )
            writer.writerow([
                row["id"], row["es_delta"], row["ef_delta"], row["ls_delta"],
                row["lf_delta"], row["slack_delta"], status,
            ])

    if selected:
        writer.writerow([])
        writer.writerow([f"SKENARIO TERPILIH · {selected['scenario']['name']}"])
        writer.writerow(["Durasi CPM skenario", selected["cpm"]["duration"]])
        writer.writerow(["Tanggal selesai CPM skenario",
                         selected_target_meta["finish_date"] or "-"])
        writer.writerow(["Margin CPM skenario",
                         selected_target_meta["margin_cpm"]
                         if selected_target_meta["margin_cpm"] is not None else "-"])
        writer.writerow(["Margin PERT skenario",
                         selected_target_meta["margin_pert"]
                         if selected_target_meta["margin_pert"] is not None else "-"])
        writer.writerow(["TE proyek PERT skenario", selected["pert"]["project_te"]])
        writer.writerow(["Delta durasi", selected["comparison"]["duration_delta"]])
        writer.writerow([
            "Jalur kritis berubah",
            "Ya" if selected["comparison"]["critical_paths_changed"] else "Tidak",
        ])
        writer.writerow([])
        writer.writerow([
            "ID", "Aktivitas", "Durasi CPM", "ES", "EF", "LS", "LF", "Slack",
            "Status", "Delta ES", "Delta EF", "Delta LS", "Delta LF", "Delta Slack",
        ])
        deltas = {row["id"]: row for row in selected["comparison"]["activities"]}
        for activity in selected["activities"]:
            code = activity["activity_code"]
            timing = selected["cpm"]["timings"][code]
            delta = deltas.get(code, {})
            writer.writerow([
                code, activity["name"], activity["cpm_duration"],
                timing["es"], timing["ef"], timing["ls"], timing["lf"],
                timing["slack"],
                "Kritis" if timing["slack"] == 0 else "Nonkritis",
                delta.get("es_delta"), delta.get("ef_delta"),
                delta.get("ls_delta"), delta.get("lf_delta"),
                delta.get("slack_delta"),
            ])
        writer.writerow([])
        writer.writerow(["PELUANG PER JALUR KRITIS PERT · SKENARIO"])
        writer.writerow(["Jalur", "Aktivitas", "TE", "Varians", "SD", "Z", "Peluang"])
        for index, path in enumerate(selected["pert"]["path_probabilities"], start=1):
            writer.writerow([
                f"Jalur {index}", " → ".join(path["activities"]), path["te"],
                path["variance"], path["sd"], path["z"], path["probability"],
            ])
        writer.writerow(["Catatan", selected["pert"]["probability_note"]])

    name = f"laporan-proyek-{project['id']}.csv"
    return Response(
        output.getvalue(),
        content_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@bp.get("/projects/<int:project_id>/report/export.xlsx")
@require_project
def report_export_xlsx(project):
    activities, cpm = project_analysis(project["id"])
    target = project_target_duration(project)
    pert = analyze_pert(activities, cpm, target)
    target_meta = target_context(project, cpm, pert)
    scenarios = report_scenarios(project["id"])
    selected_scenario, redirect_response = resolve_scenario(
        project["id"], request.args.get("scenario", type=int),
        "main.report_export_xlsx",
    )
    if redirect_response:
        return redirect_response
    scenario_reports = []
    for scenario in scenarios:
        scenario_activities, scenario_cpm = project_analysis(project["id"], scenario["id"])
        scenario_reports.append({
            "scenario": scenario,
            "activities": scenario_activities,
            "cpm": scenario_cpm,
            "pert": analyze_pert(scenario_activities, scenario_cpm, target),
            "comparison": compare_results(cpm, scenario_cpm),
        })
    selected = next(
        (item for item in scenario_reports
         if selected_scenario and item["scenario"]["id"] == selected_scenario["id"]),
        None,
    )
    selected_target_meta = (
        target_context(project, selected["cpm"], selected["pert"]) if selected else None
    )

    summary_rows = [
        [("LAPORAN HASIL PROYEK", "title")],
        [(project["name"], "subtitle")],
        [],
        [("INFORMASI PROYEK", "section")],
        [("ID proyek", "text"), (project["id"], "integer")],
        [("Kasus studi", "text"), (project["case_study"], "text")],
        [("Deskripsi", "text"), (project["description"], "text")],
        [("Satuan waktu", "text"), (unit_of(project), "text")],
        [("Basis durasi", "text"), (target_meta["target_basis_label"], "text")],
        [("Tanggal mulai", "text"), (project["start_date"] or "-", "text")],
        [("Target penyelesaian", "text"), (project["target_date"] or "-", "text")],
        [("Target durasi", "text"), (target, "number")],
        [("Tanggal selesai CPM baseline", "text"), (target_meta["finish_date"], "text")],
        [("Margin CPM baseline", "text"), (target_meta["margin_cpm"], "number")],
        [("Margin PERT baseline", "text"), (target_meta["margin_pert"], "number")],
    ]
    if selected:
        summary_rows.extend([
            [("Tanggal selesai CPM skenario", "text"),
             (selected_target_meta["finish_date"], "text")],
            [("Margin CPM skenario", "text"),
             (selected_target_meta["margin_cpm"], "number")],
            [("Margin PERT skenario", "text"),
             (selected_target_meta["margin_pert"], "number")],
        ])
    summary_rows.extend([
        [("Skenario terpilih", "text"),
         (selected["scenario"]["name"] if selected else "Baseline", "text")],
        [],
        [("RINGKASAN CPM & PERT", "section")],
        [("Durasi CPM baseline", "text"), (cpm["duration"], "number")],
    ])
    if selected:
        summary_rows.append(
            [("Durasi CPM skenario", "text"), (selected["cpm"]["duration"], "number")]
        )
    summary_rows.extend([
        [("TE proyek PERT baseline", "text"), (pert["project_te"], "number")],
        [("Jumlah aktivitas kritis CPM baseline", "text"),
         (len(cpm["critical_activities"]), "integer")],
    ])
    if selected:
        summary_rows.append([
            ("Jumlah aktivitas kritis CPM skenario", "text"),
            (len(selected["cpm"]["critical_activities"]), "integer"),
        ])
    if pert["chosen"]:
        summary_rows.extend([
            [("Varians jalur PERT terpilih", "text"), (pert["chosen"]["variance"], "number")],
            [("SD jalur PERT terpilih", "text"), (pert["chosen"]["sd"], "number")],
            [("Peluang mencapai target", "text"),
             (f"{pert['chosen']['probability'] * 100:.2f}%"
              if pert["chosen"]["probability"] is not None else "-", "text")],
        ])
    summary_rows.extend([
        [],
        [("JALUR KRITIS CPM", "section")],
        [("Jalur", "header"), ("Urutan aktivitas", "header"), ("Durasi", "header")],
    ])
    for index, path in enumerate(cpm["critical_paths"], start=1):
        summary_rows.append([
            (f"Jalur {index}", "text"), (" → ".join(path), "text"),
            (cpm["duration"], "number"),
        ])
    summary_rows.extend([
        [],
        [("JALUR KRITIS PERT", "section")],
        [("Jalur", "header"), ("Urutan aktivitas", "header"), ("TE", "header")],
    ])
    for index, path in enumerate(pert["paths"], start=1):
        summary_rows.append([
            (f"Jalur {index}", "text"), (" → ".join(path["activities"]), "text"),
            (path["te"], "number"),
        ])
    summary_rows.extend([
        [],
        [("PELUANG PER JALUR KRITIS PERT", "section")],
        [
            ("Jalur", "header"), ("Urutan aktivitas", "header"), ("TE", "header"),
            ("Varians", "header"), ("SD", "header"), ("Z", "header"),
            ("Peluang", "header"),
        ],
    ])
    for index, path in enumerate(pert["path_probabilities"], start=1):
        summary_rows.append([
            (f"Jalur {index}", "text"), (" → ".join(path["activities"]), "text"),
            (path["te"], "number"), (path["variance"], "number"),
            (path["sd"], "number"), (path["z"], "number"),
            (path["probability"], "number"),
        ])
    summary_rows.append([("Catatan", "text"), (pert["probability_note"], "text")])

    activity_rows = [
        [("DAFTAR AKTIVITAS, CPM, DAN PERT", "title")],
        [(f"{project['name']} · satuan waktu: {unit_of(project)}", "subtitle")],
        [],
        [
            ("No", "header"), ("ID", "header"), ("Aktivitas", "header"),
            ("Predecessor", "header"), ("Durasi CPM", "header"), ("ES", "header"),
            ("EF", "header"), ("LS", "header"), ("LF", "header"),
            ("Slack", "header"), ("Status", "header"), ("a", "header"),
            ("m", "header"), ("b", "header"), ("TE", "header"),
            ("Varians", "header"), ("SD", "header"),
        ],
    ]
    for index, activity in enumerate(activities, start=1):
        timing = cpm["timings"][activity["activity_code"]]
        estimate = pert["estimates"][activity["activity_code"]]
        critical = timing["slack"] == 0
        text = "critical_text" if critical else "text"
        number = "critical_number" if critical else "number"
        integer = "critical_integer" if critical else "integer"
        activity_rows.append([
            (index, integer),
            (activity["activity_code"], text),
            (activity["name"], text),
            (", ".join(activity["predecessors"]), text),
            (activity["cpm_duration"], number),
            (timing["es"], number),
            (timing["ef"], number),
            (timing["ls"], number),
            (timing["lf"], number),
            (timing["slack"], number),
            ("Kritis" if critical else "Nonkritis", text),
            (activity["optimistic_a"], number),
            (activity["most_likely_m"], number),
            (activity["pessimistic_b"], number),
            (estimate["te"], number),
            (estimate["variance"], number),
            (estimate["sd"], number),
        ])

    comparison_rows = [
        [("PERBANDINGAN JADWAL SKENARIO", "title")],
        [(f"Baseline · satuan waktu: {unit_of(project)}", "subtitle")],
        [],
        [
            ("Skenario", "header"), ("Durasi baseline", "header"),
            ("Durasi skenario", "header"), ("Delta durasi", "header"),
            ("Jumlah kritis baseline", "header"),
            ("Jumlah kritis skenario", "header"),
            ("Jalur kritis berubah", "header"), ("Jalur kritis skenario", "header"),
        ],
    ]
    for item in scenario_reports:
        comparison_rows.append([
            (item["scenario"]["name"], "text"),
            (cpm["duration"], "number"),
            (item["cpm"]["duration"], "number"),
            (item["comparison"]["duration_delta"], "number"),
            (len(cpm["critical_activities"]), "integer"),
            (len(item["cpm"]["critical_activities"]), "integer"),
            ("Ya" if item["comparison"]["critical_paths_changed"] else "Tidak", "text"),
            ("; ".join(" → ".join(path) for path in item["cpm"]["critical_paths"]), "text"),
        ])
    if not scenario_reports:
        comparison_rows.append([("Belum ada skenario.", "text")])

    sheets = [
        {
            "name": "Ringkasan",
            "widths": [30, 70, 12],
            "rows": summary_rows,
        },
        {
            "name": "Aktivitas",
            "widths": [6, 8, 44, 18, 11, 9, 9, 9, 9, 9, 12, 8, 8, 8, 9, 10, 9],
            "freeze_rows": 4,
            "autofilter": f"A4:Q{4 + len(activities)}",
            "rows": activity_rows,
        },
        {
            "name": "Skenario",
            "widths": [30, 14, 14, 12, 16, 16, 14, 60],
            "freeze_rows": 4 if scenario_reports else 0,
            "autofilter": f"A4:H{4 + len(scenario_reports)}" if scenario_reports else None,
            "rows": comparison_rows,
        },
    ]
    for index, item in enumerate(scenario_reports, start=1):
        detail_rows = [
            [(f"PERBANDINGAN AKTIVITAS — {item['scenario']['name']}", "title")],
            [(f"Delta terhadap baseline · satuan waktu: {unit_of(project)}", "subtitle")],
            [],
            [
                ("ID", "header"), ("Delta ES", "header"), ("Delta EF", "header"),
                ("Delta LS", "header"), ("Delta LF", "header"),
                ("Delta Slack", "header"), ("Perubahan status", "header"),
            ],
        ]
        for row in item["comparison"]["activities"]:
            if row["became_critical"]:
                status = "Menjadi kritis"
            elif row["stopped_critical"]:
                status = "Tidak lagi kritis"
            else:
                status = "-"
            text = "critical_text" if row["became_critical"] else "text"
            number = "critical_number" if row["became_critical"] else "number"
            detail_rows.append([
                (row["id"], text),
                (row["es_delta"], number),
                (row["ef_delta"], number),
                (row["ls_delta"], number),
                (row["lf_delta"], number),
                (row["slack_delta"], number),
                (status, text),
            ])
        sheets.append({
            "name": f"Skenario {index}",
            "widths": [10, 12, 12, 12, 12, 14, 20],
            "freeze_rows": 4,
            "autofilter": f"A4:G{4 + len(item['comparison']['activities'])}",
            "rows": detail_rows,
        })

    if selected:
        selected_rows = [
            [(f"SKENARIO TERPILIH — {selected['scenario']['name']}", "title")],
            [(f"Delta terhadap baseline · satuan waktu: {unit_of(project)}", "subtitle")],
            [],
            [("Target global", "text"), (target, "number")],
            [("Basis durasi", "text"), (target_meta["target_basis_label"], "text")],
            [("Durasi CPM skenario", "text"), (selected["cpm"]["duration"], "number")],
            [("TE proyek PERT skenario", "text"),
             (selected["pert"]["project_te"], "number")],
            [("Delta durasi", "text"),
             (selected["comparison"]["duration_delta"], "number")],
            [("Jalur kritis berubah", "text"),
             ("Ya" if selected["comparison"]["critical_paths_changed"] else "Tidak",
              "text")],
            [],
            [
                ("ID", "header"), ("Aktivitas", "header"), ("Durasi", "header"),
                ("ES", "header"), ("EF", "header"), ("LS", "header"),
                ("LF", "header"), ("Slack", "header"), ("Status", "header"),
                ("Delta ES", "header"), ("Delta EF", "header"),
                ("Delta LS", "header"), ("Delta LF", "header"),
                ("Delta Slack", "header"),
            ],
        ]
        deltas = {row["id"]: row for row in selected["comparison"]["activities"]}
        for activity in selected["activities"]:
            code = activity["activity_code"]
            timing = selected["cpm"]["timings"][code]
            critical = timing["slack"] == 0
            text = "critical_text" if critical else "text"
            number = "critical_number" if critical else "number"
            delta = deltas.get(code, {})
            selected_rows.append([
                (code, text),
                (activity["name"], text),
                (activity["cpm_duration"], number),
                (timing["es"], number),
                (timing["ef"], number),
                (timing["ls"], number),
                (timing["lf"], number),
                (timing["slack"], number),
                ("Kritis" if critical else "Nonkritis", text),
                (delta.get("es_delta"), number),
                (delta.get("ef_delta"), number),
                (delta.get("ls_delta"), number),
                (delta.get("lf_delta"), number),
                (delta.get("slack_delta"), number),
            ])
        selected_rows.extend([
            [],
            [("PELUANG PER JALUR KRITIS PERT · SKENARIO", "section")],
            [
                ("Jalur", "header"), ("Urutan aktivitas", "header"),
                ("TE", "header"), ("Varians", "header"), ("SD", "header"),
                ("Z", "header"), ("Peluang", "header"),
            ],
        ])
        for index, path in enumerate(selected["pert"]["path_probabilities"], start=1):
            selected_rows.append([
                (f"Jalur {index}", "text"),
                (" → ".join(path["activities"]), "text"),
                (path["te"], "number"), (path["variance"], "number"),
                (path["sd"], "number"), (path["z"], "number"),
                (path["probability"], "number"),
            ])
        selected_rows.append([
            ("Catatan", "text"), (selected["pert"]["probability_note"], "text"),
        ])
        sheets.append({
            "name": "Skenario Terpilih",
            "widths": [10, 44, 11, 9, 9, 9, 9, 9, 12, 10, 10, 10, 10, 11],
            "rows": selected_rows,
        })

    data = build_workbook(sheets)
    name = f"laporan-proyek-{project['id']}.xlsx"
    return Response(
        data,
        content_type=XLSX_MIME,
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@bp.get("/projects/<int:project_id>/manual/export.xlsx")
@require_project
def manual_export_xlsx(project):
    selected_scenario, redirect_response = resolve_scenario(
        project["id"], request.args.get("scenario", type=int),
        "main.manual_export_xlsx",
    )
    if redirect_response:
        return redirect_response
    target = project_target_duration(project)
    if selected_scenario:
        activities, cpm = project_analysis(project["id"], selected_scenario["id"])
        pert = analyze_pert(activities, cpm, target)
        target_meta = target_context(project, cpm, pert)
        scenario_data = None
    else:
        activities, cpm = project_analysis(project["id"])
        pert = analyze_pert(activities, cpm, target)
        target_meta = target_context(project, cpm, pert)
        scenario_data = []
        for scenario in report_scenarios(project["id"]):
            scenario_activities, scenario_cpm = project_analysis(
                project["id"], scenario["id"]
            )
            scenario_pert = analyze_pert(scenario_activities, scenario_cpm, target)
            scenario_data.append({
                "scenario": scenario,
                "activities": scenario_activities,
                "cpm": scenario_cpm,
                "pert": scenario_pert,
                "target_meta": target_context(project, scenario_cpm, scenario_pert),
                "comparison": compare_results(cpm, scenario_cpm),
            })
    try:
        data = build_manual_workbook(
            project, activities, cpm, pert, target, target_meta, scenario_data
        )
    except ValueError as error:
        abort(400, description=str(error))
    name = f"manual-cpm-pert-proyek-{project['id']}.xlsx"
    if selected_scenario:
        name = (
            f"manual-cpm-pert-proyek-{project['id']}-"
            f"skenario-{selected_scenario['id']}.xlsx"
        )
    return Response(
        data,
        content_type=XLSX_MIME,
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@bp.errorhandler(GraphValidationError)
def handle_graph_error(error):
    flash(str(error), "danger")
    return redirect(request.referrer or url_for("main.index"))
