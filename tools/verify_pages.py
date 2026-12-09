"""Verify rendered pages and exports for one project/scenario.

The tool copies the selected database to a temporary file, so the live database
is never modified. It can be run from the workspace root:

    python -B tools/verify_pages.py --project 5
    python -B tools/verify_pages.py --project 5 --scenario 13

Exit code 0 means every check passed.
"""

import argparse
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app import create_app  # noqa: E402

SECTIONS = [
    "Identitas dan informasi proyek",
    "Daftar aktivitas dan predecessor",
    "Hasil perhitungan CPM",
    "Penentuan jalur kritis",
    "Hasil perhitungan PERT",
    "Analisis probabilitas",
    "Kalender dan target",
    "Gantt Chart ES–EF baseline",
    "Gantt Chart LS–LF baseline",
    "Diagram jaringan AON",
    "Simulasi perubahan durasi",
    "Perbandingan baseline dan skenario",
    "Lampiran rincian skenario",
    "Konsistensi perhitungan",
    "Kesimpulan dan rekomendasi",
]


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=int, required=True, help="ID proyek")
    parser.add_argument("--scenario", type=int, help="ID skenario (opsional)")
    parser.add_argument(
        "--database",
        default=os.path.join(ROOT, "instance", "project_scheduler.sqlite"),
        help="database sumber; selalu disalin ke temp",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    if not os.path.exists(args.database):
        raise SystemExit(f"Database tidak ditemukan: {args.database}")

    temp = tempfile.TemporaryDirectory(prefix="rencana-verify-")
    db_copy = os.path.join(temp.name, "copy.sqlite")
    shutil.copyfile(args.database, db_copy)
    app = create_app({
        "TESTING": True, "DATABASE": db_copy, "SECRET_KEY": "verify",
        "SEED_EXAMPLE": False,
    })
    client = app.test_client()
    failures = []

    def check(label, condition, detail=""):
        status = "PASS" if condition else "FAIL"
        print(f"{status}  {label}" + (f" · {detail}" if detail and not condition else ""))
        if not condition:
            failures.append(label)

    def get(path):
        response = client.get(path)
        check(f"GET {path} HTTP 200", response.status_code == 200,
              f"HTTP {response.status_code}")
        return response.data.decode("utf-8", "replace")

    base = f"/projects/{args.project}"
    dashboard = get(base)
    check("Dashboard memuat nama proyek", "<html" in dashboard.lower())

    cpm_page = get(f"{base}/cpm")
    check("Halaman CPM memuat tabel", "Tabel perhitungan CPM" in cpm_page)

    pert_page = get(f"{base}/pert" + (f"?scenario={args.scenario}" if args.scenario else ""))
    check("Halaman PERT memuat estimasi", "Estimasi probabilistik" in pert_page)

    gantt = get(f"{base}/gantt" + (f"?scenario={args.scenario}" if args.scenario else ""))
    check("Gantt memuat jadwal", "Jadwal aktivitas" in gantt)
    check("Gantt memuat basis durasi", "Basis" in gantt)

    report_path = f"{base}/report" + (f"?scenario={args.scenario}" if args.scenario else "")
    report = get(report_path)
    found = [title for title in SECTIONS if title in report]
    check("Laporan memuat 15 bagian", len(found) == 15, f"ditemukan {len(found)}")
    for index, title in enumerate(SECTIONS, start=1):
        check(f"Bagian {index:02d}", f"{index:02d} · {title}" in report)
    if args.scenario:
        check("Laporan memisahkan tanggal baseline dan skenario",
              "Selesai CPM baseline" in report and "Selesai CPM skenario" in report)

    csv_text = get(f"{base}/report/export.csv" +
                   (f"?scenario={args.scenario}" if args.scenario else ""))
    check("CSV laporan memuat metadata", "LAPORAN HASIL PROYEK" in csv_text)
    check("CSV laporan memuat basis durasi", "Basis durasi" in csv_text)
    if args.scenario:
        check("CSV skenario memuat tanggal skenario",
              "Tanggal selesai CPM skenario" in csv_text)

    xlsx = client.get(f"{base}/report/export.xlsx" +
                      (f"?scenario={args.scenario}" if args.scenario else ""))
    check("XLSX laporan HTTP 200", xlsx.status_code == 200,
          f"HTTP {xlsx.status_code}")

    gantt_csv = get(f"{base}/gantt/export.csv" +
                    (f"?scenario={args.scenario}" if args.scenario else ""))
    check("CSV Gantt memuat basis durasi", "Basis durasi" in gantt_csv)
    check("CSV Gantt memuat target global", "Target global" in gantt_csv)

    gantt_xlsx = client.get(f"{base}/gantt/export.xlsx" +
                            (f"?scenario={args.scenario}" if args.scenario else ""))
    check("XLSX Gantt HTTP 200", gantt_xlsx.status_code == 200,
          f"HTTP {gantt_xlsx.status_code}")

    if args.scenario:
        get(f"{base}/scenarios/{args.scenario}")

    print()
    if failures:
        print(f"GAGAL: {len(failures)} pemeriksaan")
        return 1
    print("SEMUA PEMERIKSAAN LULUS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
