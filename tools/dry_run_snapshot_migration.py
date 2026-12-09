"""Dry-run snapshot migration and page rendering against a copy of a database.

The source database is copied to a temporary file first, so the live database
is never modified. Parameters are explicit; no project or scenario is hardcoded.

Examples (from the workspace root):

    python -B tools/dry_run_snapshot_migration.py --project 5
    python -B tools/dry_run_snapshot_migration.py --project 4 --scenario 9
"""

import argparse
import os
import shutil
import sqlite3
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app import create_app  # noqa: E402
from app.db import SCENARIO_SNAPSHOT_MARKER, SCENARIO_SNAPSHOT_TABLE  # noqa: E402


def counts(path):
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    tables = [
        "projects", "activities", "activity_dependencies", "scenarios",
        "scenario_activity_durations", "app_meta",
    ]
    result = {}
    for table in tables:
        result[table] = connection.execute(
            f"SELECT COUNT(*) FROM {table}"
        ).fetchone()[0]
    try:
        result[SCENARIO_SNAPSHOT_TABLE] = connection.execute(
            f"SELECT COUNT(*) FROM {SCENARIO_SNAPSHOT_TABLE}"
        ).fetchone()[0]
    except sqlite3.OperationalError:
        result[SCENARIO_SNAPSHOT_TABLE] = None
    connection.close()
    return result


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=int, default=5, help="ID proyek")
    parser.add_argument("--scenario", type=int, action="append", default=[],
                        help="ID skenario; boleh diulang")
    parser.add_argument(
        "--database",
        default=os.path.join(ROOT, "instance", "project_scheduler.sqlite"),
        help="database sumber (disalin ke temp)",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    if not os.path.exists(args.database):
        raise SystemExit(f"Database tidak ditemukan: {args.database}")

    temp = tempfile.TemporaryDirectory(prefix="rencana-dryrun-")
    db_copy = os.path.join(temp.name, "copy.sqlite")
    shutil.copyfile(args.database, db_copy)
    print("sebelum:", counts(db_copy))

    app = create_app({
        "TESTING": True, "DATABASE": db_copy, "SECRET_KEY": "dryrun",
        "SEED_EXAMPLE": False,
    })
    print("sesudah:", counts(db_copy))

    with app.app_context():
        from app.db import get_db
        from app.routes import (
            project_analysis, report_scenarios, scenario_choices, unique_scenarios,
        )
        database = get_db()
        marker = database.execute(
            "SELECT value FROM app_meta WHERE key=?", (SCENARIO_SNAPSHOT_MARKER,)
        ).fetchone()
        print("marker:", marker["value"] if marker else None)
        per_scenario = database.execute(
            f"SELECT scenario_id, COUNT(*) AS n FROM {SCENARIO_SNAPSHOT_TABLE} "
            "GROUP BY scenario_id ORDER BY scenario_id"
        ).fetchall()
        print("snapshot per skenario:", [(r["scenario_id"], r["n"]) for r in per_scenario])
        print("skenario unik:",
              [(s["id"], s["name"]) for s in unique_scenarios(args.project)])
        print("pilihan dropdown:",
              [(s["id"], s["name"]) for s in scenario_choices(args.project)])

        activities, cpm = project_analysis(args.project)
        print("baseline CPM:", cpm["duration"], cpm["critical_paths"])
        scenario_ids = args.scenario or [s["id"] for s in report_scenarios(args.project)]
        for sid in scenario_ids:
            _, result = project_analysis(args.project, sid)
            print(f"skenario {sid}: durasi {result['duration']} jalur {result['critical_paths']}")

    client = app.test_client()
    base = f"/projects/{args.project}"
    checks = [
        ("/", "workspace"),
        (base, "dashboard"),
        (f"{base}/cpm", "cpm"),
        (f"{base}/gantt", "gantt baseline"),
        (f"{base}/pert", "pert baseline"),
        (f"{base}/report", "report baseline"),
        (f"{base}/report/export.csv", "csv baseline"),
        (f"{base}/report/export.xlsx", "xlsx baseline"),
        (f"{base}/gantt/export.csv", "gantt csv baseline"),
        (f"{base}/gantt/export.xlsx", "gantt xlsx baseline"),
    ]
    for sid in args.scenario or []:
        checks.extend([
            (f"{base}/gantt?scenario={sid}", f"gantt skenario {sid}"),
            (f"{base}/pert?scenario={sid}", f"pert skenario {sid}"),
            (f"{base}/report?scenario={sid}", f"report skenario {sid}"),
            (f"{base}/scenarios/{sid}", f"detail {sid}"),
            (f"{base}/report/export.csv?scenario={sid}", f"csv skenario {sid}"),
            (f"{base}/report/export.xlsx?scenario={sid}", f"xlsx skenario {sid}"),
        ])
    failures = 0
    for url, label in checks:
        response = client.get(url)
        print(f"{response.status_code}  {label:28s} {url}")
        if response.status_code != 200:
            failures += 1

    temp.cleanup()
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
