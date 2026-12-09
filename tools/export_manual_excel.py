"""Generate the formula-driven manual CPM/PERT Excel workbook.

Examples (from the workspace root):

    python -B tools/export_manual_excel.py --project 5
    python -B tools/export_manual_excel.py --project 5 \
        --database instance/project_scheduler.sqlite \
        --out docs/Manual_CPM_PERT_Proyek_5.xlsx
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import create_app  # noqa: E402
from app.db import get_db  # noqa: E402
from app.routes import project_analysis, report_scenarios, target_context  # noqa: E402
from app.services.manual_xlsx import build_manual_workbook  # noqa: E402
from app.services.pert import analyze_pert  # noqa: E402
from app.units import project_target_duration  # noqa: E402


def _scenario_payload(project, scenario, target, baseline_cpm):
    from app.services.simulation import compare_results

    activities, cpm = project_analysis(project["id"], scenario["id"])
    pert = analyze_pert(activities, cpm, target)
    return {
        "scenario": scenario,
        "activities": activities,
        "cpm": cpm,
        "pert": pert,
        "target_meta": target_context(project, cpm, pert),
        "comparison": compare_results(baseline_cpm, cpm),
    }


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=int, default=5, help="ID proyek")
    parser.add_argument(
        "--database",
        default=str(ROOT / "instance" / "project_scheduler.sqlite"),
        help="database sumber (dibaca saja)",
    )
    parser.add_argument(
        "--out",
        default=str(ROOT / "docs" / "Manual_CPM_PERT_Proyek_5.xlsx"),
        help="lokasi file .xlsx",
    )
    parser.add_argument("--scenario", type=int, default=None)
    parser.add_argument(
        "--no-scenarios", action="store_true",
        help="jangan sertakan blok S1/S2/S3 pada workbook baseline",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    if not os.path.exists(args.database):
        raise SystemExit(f"Database tidak ditemukan: {args.database}")

    app = create_app({
        "TESTING": True,
        "DATABASE": args.database,
        "SECRET_KEY": "manual-export",
        "SEED_EXAMPLE": False,
    })
    with app.app_context():
        project = get_db().execute(
            "SELECT * FROM projects WHERE id=?", (args.project,)
        ).fetchone()
        if not project:
            raise SystemExit(f"Proyek #{args.project} tidak ditemukan.")

        target = project_target_duration(project)
        if args.scenario is not None:
            scenario = get_db().execute(
                "SELECT * FROM scenarios WHERE id=? AND project_id=?",
                (args.scenario, args.project),
            ).fetchone()
            if not scenario:
                raise SystemExit(
                    f"Skenario #{args.scenario} tidak ditemukan pada proyek ini."
                )
            activities, cpm = project_analysis(project["id"], scenario["id"])
            pert = analyze_pert(activities, cpm, target)
            target_meta = target_context(project, cpm, pert)
            scenario_data = None
            label = f"proyek {project['id']} · skenario {scenario['name']}"
        else:
            activities, cpm = project_analysis(project["id"])
            pert = analyze_pert(activities, cpm, target)
            target_meta = target_context(project, cpm, pert)
            scenario_data = []
            if not args.no_scenarios:
                for scenario in report_scenarios(project["id"]):
                    scenario_data.append(
                        _scenario_payload(project, scenario, target, cpm)
                    )
            label = f"proyek {project['id']} · baseline"

        data = build_manual_workbook(
            project, activities, cpm, pert, target, target_meta, scenario_data
        )

    output = Path(args.out)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(output.name + ".tmp")
    temporary.write_bytes(data)
    temporary.replace(output)
    print(f"OK  {label}")
    print(f"    CPM {cpm['duration']:g} · TE {pert['project_te']:.6f} · "
          f"{len(scenario_data or [])} blok skenario")
    print(f"    {output} ({len(data):,} byte)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
