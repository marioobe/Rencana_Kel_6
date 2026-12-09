"""Verify that the manual Excel workbook recalculates to the web values.

The workbook is opened by Microsoft Excel through COM, forced to recalculate,
and selected cells are compared with the application engine.  When Excel is not
available the tool falls back to openpyxl's cached values and says so.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import create_app  # noqa: E402
from app.db import get_db  # noqa: E402
from app.routes import project_analysis, target_context  # noqa: E402
from app.services.pert import analyze_pert  # noqa: E402
from app.units import project_target_duration  # noqa: E402

EPS = 1e-9
PS1 = ROOT / "tools" / "read_excel_cells.ps1"


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", required=True, help="workbook .xlsx")
    parser.add_argument("--project", type=int, default=5)
    parser.add_argument("--scenario", type=int, default=None)
    parser.add_argument(
        "--database",
        default=str(ROOT / "instance" / "project_scheduler.sqlite"),
    )
    return parser.parse_args(argv)


def _serial_to_date(value):
    return date(1899, 12, 30) + timedelta(days=int(round(float(value))))


def _read_with_excel(path, spec):
    with tempfile.NamedTemporaryFile(
        "w", suffix=".json", delete=False, encoding="utf-8"
    ) as handle:
        json.dump(spec, handle)
        spec_path = handle.name
    try:
        process = subprocess.run(
            [
                "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                "-File", str(PS1), "-Path", str(path), "-SpecPath", spec_path,
            ],
            capture_output=True, text=True, timeout=180,
        )
        if process.returncode != 0:
            raise RuntimeError(process.stderr.strip() or process.stdout.strip())
        return json.loads(process.stdout.strip()), "Excel COM"
    finally:
        try:
            os.unlink(spec_path)
        except OSError:
            pass


def _read_with_openpyxl(path, spec):
    workbook = openpyxl.load_workbook(path, data_only=True)
    result = {}
    for item in spec:
        result[item["key"]] = workbook[item["sheet"]][item["cell"]].value
    return result, "openpyxl cache"


def main(argv=None):
    args = parse_args(argv)
    path = Path(args.file).resolve()
    if not path.exists():
        raise SystemExit(f"Workbook tidak ditemukan: {path}")
    if not os.path.exists(args.database):
        raise SystemExit(f"Database tidak ditemukan: {args.database}")

    app = create_app({
        "TESTING": True,
        "DATABASE": args.database,
        "SECRET_KEY": "manual-verify",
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
                "SELECT id, name FROM scenarios WHERE id=? AND project_id=?",
                (args.scenario, args.project),
            ).fetchone()
            if not scenario:
                raise SystemExit(
                    f"Skenario #{args.scenario} tidak ditemukan pada proyek ini."
                )
            activities, cpm = project_analysis(project["id"], scenario["id"])
            label = f"proyek {args.project} skenario {scenario['name']}"
        else:
            activities, cpm = project_analysis(project["id"])
            label = f"proyek {args.project} baseline"
        pert = analyze_pert(activities, cpm, target)
        target_meta = target_context(project, cpm, pert)

    count = len(activities)
    cpm_summary = 6 + count
    first_pert = 9 + max(1, len(cpm["critical_path_details"]))
    rows = {activity["activity_code"]: 5 + index
            for index, activity in enumerate(activities)}

    spec = [
        {"key": "cpm_duration", "sheet": "CPM", "cell": f"C{cpm_summary}"},
        {"key": "critical_count", "sheet": "CPM", "cell": f"C{cpm_summary + 1}"},
        {"key": "slack_min", "sheet": "CPM", "cell": f"C{cpm_summary + 2}"},
        {"key": "target", "sheet": "KALENDER", "cell": "C7"},
        {"key": "finish", "sheet": "KALENDER", "cell": "C9"},
        {"key": "te", "sheet": "JALUR KRITIS", "cell": f"C{first_pert}"},
        {"key": "variance", "sheet": "JALUR KRITIS", "cell": f"D{first_pert}"},
        {"key": "sd", "sheet": "JALUR KRITIS", "cell": f"E{first_pert}"},
        {"key": "z", "sheet": "JALUR KRITIS", "cell": f"F{first_pert}"},
        {"key": "probability", "sheet": "JALUR KRITIS", "cell": f"G{first_pert}"},
    ]
    for code, row in rows.items():
        for key, column in (
            ("es", "F"), ("ef", "G"), ("ls", "H"), ("lf", "I"), ("slack", "J"),
        ):
            spec.append({
                "key": f"{code}_{key}", "sheet": "CPM", "cell": f"{column}{row}",
            })

    workbook = openpyxl.load_workbook(path, data_only=False)
    expected_sheets = [
        "PETUNJUK", "DATA AKTIVITAS", "CPM", "PERT", "JALUR KRITIS",
        "KALENDER", "GANTT CHART", "DIAGRAM", "VALIDASI", "RINGKASAN",
    ]
    missing = [name for name in expected_sheets if name not in workbook.sheetnames]
    if missing:
        raise SystemExit(f"Sheet tidak lengkap: {missing}")
    if not workbook["DIAGRAM"]._images:
        raise SystemExit("Gambar AON tidak ditemukan pada sheet DIAGRAM.")
    if len(workbook["GANTT CHART"]._charts) < 4:
        raise SystemExit("Chart Gantt tidak lengkap pada sheet GANTT CHART.")
    validation_row = None
    for row in range(1, workbook["VALIDASI"].max_row + 1):
        if workbook["VALIDASI"].cell(row=row, column=1).value == "Status keseluruhan":
            validation_row = row
            break
    if validation_row is None:
        raise SystemExit("Baris status keseluruhan pada sheet VALIDASI tidak ditemukan.")
    spec.append({
        "key": "validation", "sheet": "VALIDASI", "cell": f"D{validation_row}",
    })

    try:
        values, source = _read_with_excel(path, spec)
        note = ""
    except Exception as error:
        values, source = _read_with_openpyxl(path, spec)
        note = f" (fallback: {error})"

    expected = {
        "cpm_duration": cpm["duration"],
        "critical_count": len(cpm["critical_activities"]),
        "slack_min": 0.0,
        "target": target_meta.get("target"),
        "finish": (
            target_meta["finish_date"].isoformat()
            if hasattr(target_meta.get("finish_date"), "isoformat")
            else target_meta.get("finish_date")
        ),
        "te": pert["project_te"],
        "variance": (pert.get("chosen") or {}).get("variance"),
        "sd": (pert.get("chosen") or {}).get("sd"),
        "z": (pert.get("chosen") or {}).get("z"),
        "probability": (pert.get("chosen") or {}).get("probability"),
        "validation": "SEMUA COCOK",
    }
    for activity in activities:
        code = activity["activity_code"]
        timing = cpm["timings"][code]
        for key in ("es", "ef", "ls", "lf", "slack"):
            expected[f"{code}_{key}"] = timing[key]

    failures = []
    for key, wanted in expected.items():
        actual = values.get(key)
        if key == "finish":
            if hasattr(actual, "date"):
                actual = actual.date().isoformat()
            elif isinstance(actual, str) and len(actual) >= 10:
                actual = actual[:10]
            else:
                try:
                    actual = _serial_to_date(actual).isoformat()
                except (TypeError, ValueError):
                    actual = str(actual)
            if actual != wanted:
                failures.append((key, wanted, actual))
        elif key == "validation":
            if str(actual).strip() != wanted:
                failures.append((key, wanted, actual))
        elif wanted is None:
            continue
        else:
            try:
                if abs(float(actual) - float(wanted)) > EPS:
                    failures.append((key, wanted, actual))
            except (TypeError, ValueError):
                failures.append((key, wanted, actual))

    print(f"Workbook : {path}")
    print(f"Sumber   : {source}{note}")
    print(f"Data     : {label} · {count} aktivitas · {len(spec)} sel diperiksa")
    if failures:
        print(f"GAGAL    : {len(failures)} sel berbeda")
        for key, wanted, actual in failures[:20]:
            print(f"  {key:16s} web={wanted!r} excel={actual!r}")
        return 1
    print("LULUS    : semua nilai Excel sama dengan web (toleransi 1e-9)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
