"""Seed the Project #5 golden case into a database.

This is opt-in and idempotent: it does not replace the historical 19-activity
example seed and it never updates an existing project with the same name.
It is intended for a fresh database or a controlled recovery copy.

Examples (from the workspace root):

    python -B tools/seed_project5.py --database instance/new.sqlite
    python -B tools/seed_project5.py --database instance/new.sqlite --dry-run

After seeding, point the application at the database:

    $env:DATABASE_PATH = "instance/new.sqlite"
    python run.py
"""

import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app import create_app  # noqa: E402
from app.db import get_db  # noqa: E402
from app.services.cpm import analyze_cpm  # noqa: E402
from app.units import project_target_duration  # noqa: E402

DEFAULT_FIXTURE = os.path.join(ROOT, "data", "project_5_golden.json")


def load_fixture(path):
    with open(path, encoding="utf-8") as handle:
        payload = json.load(handle)
    project = payload["project"]
    activities = payload["activities"]
    if len(activities) != 12:
        raise SystemExit(f"Fixture harus berisi 12 aktivitas, ditemukan {len(activities)}.")
    dependencies = sum(len(item.get("predecessors", [])) for item in activities)
    if dependencies != 15:
        raise SystemExit(f"Fixture harus berisi 15 dependensi, ditemukan {dependencies}.")
    return project, activities


def seed(database, fixture=DEFAULT_FIXTURE, dry_run=False):
    project_data, activities = load_fixture(fixture)
    app = create_app({
        "TESTING": False,
        "DATABASE": database,
        "SEED_EXAMPLE": False,
        "SECRET_KEY": "seed-project5",
    })
    with app.app_context():
        database_handle = get_db()
        existing = database_handle.execute(
            "SELECT id FROM projects WHERE name=?", (project_data["name"],)
        ).fetchone()
        if existing:
            count = database_handle.execute(
                "SELECT COUNT(*) FROM activities WHERE project_id=?", (existing["id"],)
            ).fetchone()[0]
            print(
                f"Proyek #5 sudah ada (ID {existing['id']}, {count} aktivitas). "
                "Tidak ada data yang diubah."
            )
            return existing["id"]

        if dry_run:
            print("DRY RUN: proyek dan 12 aktivitas/15 dependensi akan dibuat.")
            return None

        cursor = database_handle.execute(
            """INSERT INTO projects
               (name, description, case_study, time_unit, duration_basis,
                start_date, target_date)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                project_data["name"], project_data["description"],
                project_data["case_study"], project_data["time_unit"],
                project_data["duration_basis"], project_data["start_date"],
                project_data["target_date"],
            ),
        )
        project_id = cursor.lastrowid
        ids = {}
        for order, item in enumerate(activities, start=1):
            ids[item["code"]] = database_handle.execute(
                """INSERT INTO activities
                   (project_id, activity_code, name, description, cpm_duration,
                    optimistic_a, most_likely_m, pessimistic_b, sort_order)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    project_id, item["code"], item["name"], item.get("description", ""),
                    item["cpm_duration"], item["optimistic_a"],
                    item["most_likely_m"], item["pessimistic_b"], order,
                ),
            ).lastrowid
        for item in activities:
            for predecessor in item.get("predecessors", []):
                database_handle.execute(
                    """INSERT INTO activity_dependencies
                       (project_id, activity_id, predecessor_id) VALUES (?, ?, ?)""",
                    (project_id, ids[item["code"]], ids[predecessor]),
                )
        database_handle.commit()

        rows = database_handle.execute(
            "SELECT * FROM activities WHERE project_id=? ORDER BY sort_order",
            (project_id,),
        ).fetchall()
        dependencies = database_handle.execute(
            "SELECT COUNT(*) FROM activity_dependencies WHERE project_id=?",
            (project_id,),
        ).fetchone()[0]
        project = database_handle.execute(
            "SELECT * FROM projects WHERE id=?", (project_id,)
        ).fetchone()
        predecessors = {row["id"]: [] for row in rows}
        for dep in database_handle.execute(
            """SELECT d.activity_id, p.activity_code
               FROM activity_dependencies d
               JOIN activities p ON p.id = d.predecessor_id
               WHERE d.project_id=?""",
            (project_id,),
        ):
            predecessors[dep["activity_id"]].append(dep["activity_code"])
        analysis = analyze_cpm([
            {**dict(row), "id": row["activity_code"],
             "predecessors": predecessors[row["id"]]}
            for row in rows
        ])
        target = project_target_duration(project)
        print(f"Proyek #5 dibuat: ID {project_id}, {len(rows)} aktivitas, "
              f"{dependencies} dependensi, target {target:g} hari kerja.")
        print(f"CPM: {analysis['duration']:g} hari; jalur kritis: "
              f"{' → '.join(analysis['critical_paths'][0]) if analysis['critical_paths'] else '-'}")
        return project_id


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--database", default=os.path.join(ROOT, "instance", "project_scheduler.sqlite"),
        help="database tujuan (default: instance/project_scheduler.sqlite)",
    )
    parser.add_argument("--fixture", default=DEFAULT_FIXTURE, help="file JSON fixture")
    parser.add_argument("--dry-run", action="store_true", help="validasi tanpa menulis")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    seed(args.database, args.fixture, args.dry_run)
    return 0


if __name__ == "__main__":
    sys.exit(main())
