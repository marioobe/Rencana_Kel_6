"""Render and validate the Gantt/report PDFs with headless Edge.

Safety rules:
* the source page must return HTTP 200 and contain the expected report/Gantt
  markers before Edge is allowed to print anything;
* PDFs are written to a temporary directory first;
* files are copied to the destination only after every check passes;
* an existing destination file is backed up (not silently overwritten).

Usage (from the workspace root, while ``run.py`` is serving):

    python -B tools/render_pdfs.py --project 5
    python -B tools/render_pdfs.py --project 5 --scenario 14

Requirements: ``python -m pip install -r requirements-tools.txt`` (PyMuPDF).
Use the Python interpreter that has PyMuPDF installed; the application venv
does not need it for normal web usage.
"""

import argparse
import datetime
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

def load_fitz():
    try:
        import fitz  # noqa: PLC0415 - optional dependency, checked when needed
    except ImportError as exc:  # pragma: no cover - dependency guidance
        raise SystemExit(
            "PyMuPDF belum terpasang. Jalankan: "
            "python -m pip install -r requirements-tools.txt"
        ) from exc
    return fitz

SECTIONS = [
    "01 · Identitas dan informasi proyek",
    "02 · Daftar aktivitas dan predecessor",
    "03 · Hasil perhitungan CPM",
    "04 · Penentuan jalur kritis",
    "05 · Hasil perhitungan PERT",
    "06 · Analisis probabilitas",
    "07 · Kalender dan target",
    "08 · Gantt Chart ES–EF baseline",
    "09 · Gantt Chart LS–LF baseline",
    "10 · Diagram jaringan AON",
    "11 · Simulasi perubahan durasi",
    "12 · Perbandingan baseline dan skenario",
    "13 · Lampiran rincian skenario",
    "14 · Konsistensi perhitungan",
    "15 · Kesimpulan dan rekomendasi",
]
EDGE_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]


def find_edge():
    configured = os.environ.get("EDGE_PATH")
    if configured and os.path.exists(configured):
        return configured
    for candidate in EDGE_CANDIDATES:
        if os.path.exists(candidate):
            return candidate
    found = shutil.which("msedge")
    if found:
        return found
    raise SystemExit("Microsoft Edge tidak ditemukan. Set EDGE_PATH ke msedge.exe.")


def fetch(url, timeout=15):
    request = urllib.request.Request(url, headers={"User-Agent": "rencana-pdf-check/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = response.status
            body = response.read().decode("utf-8", "replace")
            final_url = response.geturl()
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"{url} mengembalikan HTTP {exc.code}") from exc
    except Exception as exc:
        raise RuntimeError(f"{url} tidak dapat dimuat: {exc}") from exc
    if status != 200:
        raise RuntimeError(f"{url} mengembalikan HTTP {status}")
    return final_url, body


def require_markers(url, markers, label):
    final_url, body = fetch(url)
    missing = [marker for marker in markers if marker not in body]
    if missing:
        raise RuntimeError(
            f"{label} tidak memuat penanda wajib: {', '.join(missing)} "
            f"(sumber {final_url})"
        )
    return final_url


def wait_for_server(base, timeout=40):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{base}/", timeout=3) as response:
                if response.status == 200:
                    return True
        except Exception:
            time.sleep(0.5)
    return False


def print_pdf(edge, url, path):
    profile = tempfile.mkdtemp(prefix="edge-profile-")
    command = [
        edge,
        "--headless=new",
        "--disable-gpu",
        "--no-first-run",
        "--no-default-browser-check",
        f"--user-data-dir={profile}",
        "--no-pdf-header-footer",
        "--virtual-time-budget=8000",
        f"--print-to-pdf={os.path.abspath(path)}",
        url,
    ]
    result = subprocess.run(command, capture_output=True, text=True, timeout=120)
    if result.returncode != 0 or not os.path.exists(path) or os.path.getsize(path) < 1000:
        raise RuntimeError(
            f"Edge gagal mencetak {url}: {result.stderr.strip()[:400]}"
        )
    return path


def analyse(path, expected_texts, label, require_bars=False):
    document = load_fitz().open(path)
    failures = []
    pages = document.page_count
    print(f"\n{label}: {pages} halaman · {path}")
    if pages == 0:
        failures.append(f"{label}: PDF tidak memiliki halaman")
        document.close()
        return failures

    def check(condition, message, detail=""):
        status = "PASS" if condition else "FAIL"
        print(f"  {status}  {message}" + (f" · {detail}" if detail and not condition else ""))
        if not condition:
            failures.append(f"{label}: {message}")

    all_text = ""
    blank_pages = []
    red_pixels = 0
    green_pixels = 0
    edge_touching = []
    for index, page in enumerate(document, start=1):
        text = page.get_text()
        all_text += "\n" + text
        drawings = page.get_drawings()
        if not text.strip() and not drawings:
            blank_pages.append(index)
        pixmap = page.get_pixmap(dpi=110)
        width, height, channels = pixmap.width, pixmap.height, pixmap.n
        samples = pixmap.samples
        step = 2
        for y in range(0, height, step):
            row = y * width * channels
            for x in range(0, width, step):
                offset = row + x * channels
                red, green, blue = (
                    samples[offset], samples[offset + 1], samples[offset + 2]
                )
                is_red = red > 130 and green < 110 and blue < 110
                is_green = green > 90 and green > red + 20 and green > blue + 20
                if is_red or is_green:
                    if is_red:
                        red_pixels += 1
                    if is_green:
                        green_pixels += 1
                    if x >= width - 3 or x <= 2 or y >= height - 3 or y <= 2:
                        edge_touching.append((index, x, y))

    check(not blank_pages, "tidak ada halaman kosong", f"halaman {blank_pages}")
    if require_bars:
        check(red_pixels > 400, "batang kritis merah tercetak", f"{red_pixels} piksel")
        check(green_pixels > 400, "batang nonkritis hijau tercetak", f"{green_pixels} piksel")
        check(not edge_touching, "tidak ada batang terpotong di tepi halaman",
              f"{len(edge_touching)} piksel tepi")
    for expected in expected_texts:
        check(expected in all_text, f"teks '{expected}' ada")
    document.close()
    return failures


def promote(source, destination):
    os.makedirs(os.path.dirname(os.path.abspath(destination)), exist_ok=True)
    if os.path.exists(destination):
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        backup = f"{destination}.bak-{stamp}"
        shutil.copy2(destination, backup)
        print(f"  backup bukti lama: {backup}")
    shutil.copy2(source, destination)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=int, required=True,
                        help="ID proyek yang akan dicetak")
    parser.add_argument("--scenario", type=int,
                        help="ID skenario; kosongkan untuk baseline")
    parser.add_argument("--base", default="http://127.0.0.1:5001",
                        help="basis URL server (default 5001)")
    parser.add_argument("--out-dir", default="screenshots",
                        help="folder tujuan setelah validasi lulus")
    parser.add_argument("--gantt-name", help="nama file PDF Gantt")
    parser.add_argument("--report-name", help="nama file PDF laporan")
    parser.add_argument("--expect-gantt", action="append", default=[],
                        help="teks tambahan yang wajib ada di halaman Gantt")
    parser.add_argument("--expect-report", action="append", default=[],
                        help="teks tambahan yang wajib ada di halaman laporan")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    if not wait_for_server(args.base):
        raise SystemExit(f"Server {args.base} tidak merespons HTTP 200.")
    edge = find_edge()
    suffix = "baseline" if not args.scenario else f"skenario-{args.scenario}"
    gantt_name = args.gantt_name or f"gantt-proyek-{args.project}-{suffix}.pdf"
    report_name = args.report_name or f"laporan-proyek-{args.project}-{suffix}.pdf"
    gantt_url = f"{args.base}/projects/{args.project}/gantt"
    report_url = f"{args.base}/projects/{args.project}/report"
    if args.scenario:
        gantt_url += f"?scenario={args.scenario}"
        report_url += f"?scenario={args.scenario}"

    # Validate the HTML before creating any PDF. This prevents a 404/500 page
    # from being promoted as evidence.
    gantt_markers = ["Gantt Chart", "Jadwal aktivitas", "Kritis", "Nonkritis", "Basis"]
    if args.scenario:
        gantt_markers.append("Menampilkan skenario")
    require_markers(gantt_url, gantt_markers, "Halaman Gantt")
    require_markers(report_url, SECTIONS, "Halaman laporan")

    temp_dir = tempfile.mkdtemp(prefix="rencana-pdf-")
    gantt_temp = os.path.join(temp_dir, gantt_name)
    report_temp = os.path.join(temp_dir, report_name)
    print(f"Halaman sumber valid. Mencetak ke folder sementara: {temp_dir}")
    print_pdf(edge, gantt_url, gantt_temp)
    print_pdf(edge, report_url, report_temp)

    failures = []
    failures += analyse(
        gantt_temp,
        ["Baseline", "Kritis", "Nonkritis", "Basis"] + args.expect_gantt,
        "Gantt",
        require_bars=True,
    )
    failures += analyse(
        report_temp,
        SECTIONS + args.expect_report,
        "Laporan",
        require_bars=False,
    )

    print()
    if failures:
        print(f"GAGAL: {len(failures)} pemeriksaan. File tujuan tidak diubah.")
        for item in failures:
            print(" -", item)
        print(f"PDF sementara tetap tersedia untuk inspeksi: {temp_dir}")
        return 1

    gantt_dest = os.path.join(args.out_dir, gantt_name)
    report_dest = os.path.join(args.out_dir, report_name)
    print("Semua pemeriksaan lulus. Mempromosikan PDF ke folder bukti:")
    promote(gantt_temp, gantt_dest)
    promote(report_temp, report_dest)
    print(f"  {gantt_dest}")
    print(f"  {report_dest}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except RuntimeError as error:
        print(f"GAGAL: {error}")
        print("Tidak ada file tujuan yang diubah.")
        sys.exit(1)
