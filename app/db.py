import sqlite3
from pathlib import Path

from flask import current_app, g

SCENARIO_SNAPSHOT_TABLE = "scenario_activity_snapshots"
SCENARIO_SNAPSHOT_MARKER = "scenario_snapshots_migrated"

SCENARIO_SNAPSHOT_DDL = f"""
CREATE TABLE IF NOT EXISTS {SCENARIO_SNAPSHOT_TABLE} (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scenario_id INTEGER NOT NULL REFERENCES scenarios(id) ON DELETE CASCADE,
    activity_id INTEGER NOT NULL REFERENCES activities(id) ON DELETE CASCADE,
    cpm_duration REAL NOT NULL,
    optimistic_a REAL NOT NULL,
    most_likely_m REAL NOT NULL,
    pessimistic_b REAL NOT NULL,
    UNIQUE(scenario_id, activity_id)
)
"""

SNAPSHOT_FIELDS = (
    ("cpm_duration", "cpm_duration_override"),
    ("optimistic_a", "a_override"),
    ("most_likely_m", "m_override"),
    ("pessimistic_b", "b_override"),
)


def effective_values(activity, override=None):
    """Return (cpm, a, m, b) after applying a stored override row, if any."""
    values = []
    for field, override_field in SNAPSHOT_FIELDS:
        value = activity[field]
        if override is not None and override[override_field] is not None:
            value = override[override_field]
        values.append(float(value))
    return values


def get_db():
    if "db" not in g:
        db_path = current_app.config["DATABASE"]
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        g.db = sqlite3.connect(db_path)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(_error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db(app):
    Path(app.config["DATABASE"]).parent.mkdir(parents=True, exist_ok=True)
    with app.app_context():
        db = get_db()
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                case_study TEXT NOT NULL DEFAULT '',
                time_unit TEXT NOT NULL DEFAULT 'hari',
                duration_basis TEXT NOT NULL DEFAULT 'hari_kerja',
                start_date TEXT NOT NULL DEFAULT '',
                target_date TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS app_meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS activities (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                activity_code TEXT NOT NULL,
                name TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                cpm_duration REAL NOT NULL CHECK(cpm_duration >= 0),
                optimistic_a REAL NOT NULL CHECK(optimistic_a >= 0),
                most_likely_m REAL NOT NULL CHECK(most_likely_m >= 0),
                pessimistic_b REAL NOT NULL CHECK(pessimistic_b >= 0),
                sort_order INTEGER NOT NULL DEFAULT 0,
                UNIQUE(project_id, activity_code)
            );
            CREATE TABLE IF NOT EXISTS activity_dependencies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                activity_id INTEGER NOT NULL REFERENCES activities(id) ON DELETE CASCADE,
                predecessor_id INTEGER NOT NULL REFERENCES activities(id) ON DELETE CASCADE,
                UNIQUE(activity_id, predecessor_id),
                CHECK(activity_id != predecessor_id)
            );
            CREATE TABLE IF NOT EXISTS scenarios (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                name TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS scenario_activity_durations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                scenario_id INTEGER NOT NULL REFERENCES scenarios(id) ON DELETE CASCADE,
                activity_id INTEGER NOT NULL REFERENCES activities(id) ON DELETE CASCADE,
                cpm_duration_override REAL,
                a_override REAL,
                m_override REAL,
                b_override REAL,
                UNIQUE(scenario_id, activity_id)
            );
            """
        )
        columns = {row["name"] for row in db.execute("PRAGMA table_info(projects)")}
        for column, ddl in (
            ("start_date", "TEXT NOT NULL DEFAULT ''"),
            ("target_date", "TEXT NOT NULL DEFAULT ''"),
            ("duration_basis", "TEXT NOT NULL DEFAULT 'hari_kerja'"),
        ):
            if column not in columns:
                db.execute(f"ALTER TABLE projects ADD COLUMN {column} {ddl}")
        db.commit()
        if app.config.get("MIGRATE_SCENARIO_SNAPSHOTS", True):
            migrate_scenario_snapshots(db)
        if app.config.get("SEED_EXAMPLE", True):
            seed_example(db)
        app.teardown_appcontext(close_db)


def migrate_scenario_snapshots(connection):
    """Freeze every scenario's effective values in a single transaction.

    The backfill is a *freeze at migration time*: it combines the baseline as it
    exists right now with the overrides already stored for each scenario. It is
    not a reconstruction of the values a scenario had when it was first saved.

    The whole step (DDL, backfill, verification and the ``app_meta`` marker) runs
    inside one ``BEGIN IMMEDIATE`` transaction. Any failure rolls back and the
    exception propagates so the application refuses to start half-migrated.
    """
    marker = connection.execute(
        "SELECT value FROM app_meta WHERE key = ?", (SCENARIO_SNAPSHOT_MARKER,)
    ).fetchone()
    if marker:
        return {"migrated": False, "frozen_at": marker["value"], "rows": 0}

    frozen_at = connection.execute(
        "SELECT strftime('%Y-%m-%d %H:%M:%S', 'now')"
    ).fetchone()[0]
    previous_isolation = connection.isolation_level
    connection.isolation_level = None
    expected = 0
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("BEGIN IMMEDIATE")
        try:
            connection.execute(SCENARIO_SNAPSHOT_DDL)
            scenarios = connection.execute(
                "SELECT id, project_id FROM scenarios ORDER BY id"
            ).fetchall()
            for scenario in scenarios:
                activities = connection.execute(
                    "SELECT * FROM activities WHERE project_id = ? "
                    "ORDER BY sort_order, activity_code",
                    (scenario["project_id"],),
                ).fetchall()
                overrides = {
                    row["activity_id"]: row
                    for row in connection.execute(
                        "SELECT * FROM scenario_activity_durations WHERE scenario_id = ?",
                        (scenario["id"],),
                    )
                }
                for activity in activities:
                    connection.execute(
                        f"""INSERT OR IGNORE INTO {SCENARIO_SNAPSHOT_TABLE}
                            (scenario_id, activity_id, cpm_duration, optimistic_a,
                             most_likely_m, pessimistic_b)
                            VALUES (?, ?, ?, ?, ?, ?)""",
                        (
                            scenario["id"],
                            activity["id"],
                            *effective_values(activity, overrides.get(activity["id"])),
                        ),
                    )
                expected += len(activities)
            actual = connection.execute(
                f"SELECT COUNT(*) FROM {SCENARIO_SNAPSHOT_TABLE}"
            ).fetchone()[0]
            if actual != expected:
                raise RuntimeError(
                    "Verifikasi snapshot gagal: "
                    f"{actual} baris tersimpan, {expected} baris diharapkan."
                )
            connection.execute(
                "INSERT OR REPLACE INTO app_meta(key, value) VALUES (?, ?)",
                (SCENARIO_SNAPSHOT_MARKER, frozen_at),
            )
            connection.execute("COMMIT")
        except Exception:
            try:
                connection.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            raise
    finally:
        connection.isolation_level = previous_isolation
    return {"migrated": True, "frozen_at": frozen_at, "rows": expected}


def snapshot_marker(connection):
    """Return the migration timestamp, or None when the freeze has not run."""
    row = connection.execute(
        "SELECT value FROM app_meta WHERE key = ?", (SCENARIO_SNAPSHOT_MARKER,)
    ).fetchone()
    return row["value"] if row else None


ACTIVITIES = [
    ("A", "Survei lokasi proyek", [], 2, 1, 2, 3),
    ("B", "Pengukuran sumber air", ["A"], 2, 1, 2, 4),
    ("C", "Pengukuran lahan dan topografi", ["A"], 2, 1, 2, 3),
    ("D", "Survei paparan matahari dan bayangan", ["A"], 1, 1, 1, 2),
    ("E", "Analisis kebutuhan air irigasi", ["C"], 3, 2, 3, 5),
    ("F", "Analisis ketersediaan air", ["B"], 2, 1, 2, 4),
    ("G", "Perhitungan kapasitas pompa", ["E", "F"], 2, 1, 2, 4),
    ("H", "Perancangan sistem hidrolik dan pipa", ["G"], 3, 2, 3, 5),
    ("I", "Perancangan panel surya dan kelistrikan", ["G", "D"], 3, 2, 3, 5),
    ("J", "Penyusunan gambar teknis dan RAB", ["H", "I"], 2, 1, 2, 3),
    ("K", "Pengadaan panel, pompa, dan komponen", ["J"], 5, 3, 5, 8),
    ("L", "Persiapan lokasi dan rumah pompa", ["J"], 3, 2, 3, 5),
    ("M", "Pemasangan tandon dan jaringan pipa", ["K", "L"], 4, 3, 4, 6),
    ("N", "Pembuatan fondasi panel surya", ["L"], 3, 2, 3, 5),
    ("O", "Pemasangan pompa air", ["M"], 2, 1, 2, 3),
    ("P", "Pemasangan panel dan inverter", ["K", "N"], 3, 2, 3, 5),
    ("Q", "Instalasi kelistrikan dan kontrol", ["O", "P"], 2, 1, 2, 4),
    ("R", "Integrasi dan pengujian sistem", ["Q"], 2, 1, 2, 4),
    ("S", "Pelatihan operator dan serah terima", ["R"], 1, 1, 1, 2),
]


def seed_example(db):
    marker = db.execute(
        "SELECT value FROM app_meta WHERE key = 'example_seeded'"
    ).fetchone()
    if marker:
        return
    existing = db.execute(
        "SELECT id FROM projects WHERE name = ?", ("Contoh — Pompa Surya Irigasi",)
    ).fetchone()
    if existing:
        db.execute(
            "INSERT OR REPLACE INTO app_meta(key, value) VALUES ('example_seeded', '1')"
        )
        db.commit()
        return
    cursor = db.execute(
        """INSERT INTO projects(name, description, case_study)
           VALUES (?, ?, ?)""",
        (
            "Contoh — Pompa Surya Irigasi",
            "Skenario penjadwalan akademik instalasi pompa air tenaga surya.",
            "Irigasi lahan pertanian di wilayah Timor, Nusa Tenggara Timur",
        ),
    )
    project_id = cursor.lastrowid
    ids = {}
    for order, (code, name, _preds, cpm, a, m, b) in enumerate(ACTIVITIES, start=1):
        cur = db.execute(
            """INSERT INTO activities
               (project_id, activity_code, name, cpm_duration, optimistic_a,
                most_likely_m, pessimistic_b, sort_order)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (project_id, code, name, cpm, a, m, b, order),
        )
        ids[code] = cur.lastrowid
    for code, _name, preds, *_ in ACTIVITIES:
        for pred in preds:
            db.execute(
                """INSERT INTO activity_dependencies(project_id, activity_id, predecessor_id)
                   VALUES (?, ?, ?)""",
                (project_id, ids[code], ids[pred]),
            )
    db.execute(
        "INSERT OR REPLACE INTO app_meta(key, value) VALUES ('example_seeded', '1')"
    )
    db.commit()
