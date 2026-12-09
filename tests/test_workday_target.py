"""End-to-end checks for the project #5 working-day target golden case."""

import csv
import io
import os
from datetime import date
import tempfile
import unittest
import zipfile

import openpyxl

from app import create_app
from app.db import get_db
from app.services.cpm import analyze_cpm
from app.services.pert import analyze_pert
from app.services.simulation import effective_activities
from app.units import project_finish_date, project_target_duration


P5_ACTIVITIES = [
    ("A", "Survei lokasi", [], 3, 2, 3, 4),
    ("B", "Analisis sumber air", ["A"], 4, 3, 4, 5),
    ("C", "Desain teknis sistem", ["B"], 5, 4, 5, 7),
    ("D", "Pengadaan peralatan", ["C"], 8, 6, 8, 11),
    ("E", "Persiapan lahan dan pondasi", ["C"], 6, 4, 6, 8),
    ("F", "Pembangunan tangki", ["E"], 7, 5, 7, 10),
    ("G", "Pemasangan panel surya", ["D", "E"], 4, 3, 4, 6),
    ("H", "Pemasangan pompa dan controller", ["D", "F"], 3, 2, 3, 5),
    ("I", "Instalasi jaringan perpipaan", ["F"], 5, 3, 5, 7),
    ("J", "Integrasi sistem kelistrikan", ["G", "H"], 3, 2, 3, 5),
    ("K", "Pengujian dan commissioning", ["I", "J"], 4, 3, 4, 6),
    ("L", "Serah terima proyek", ["K"], 2, 1, 2, 3),
]


def p5_activities():
    return [
        {
            "id": code,
            "activity_code": code,
            "name": name,
            "predecessors": predecessors,
            "cpm_duration": cpm,
            "optimistic_a": a,
            "most_likely_m": m,
            "pessimistic_b": b,
            "sort_order": order,
        }
        for order, (code, name, predecessors, cpm, a, m, b) in enumerate(
            P5_ACTIVITIES, start=1
        )
    ]


class WorkdayTargetGoldenTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp.name, "test.sqlite")
        self.app = create_app({
            "TESTING": True,
            "DATABASE": self.db_path,
            "SECRET_KEY": "test",
            "SEED_EXAMPLE": False,
        })
        self.client = self.app.test_client()
        with self.app.app_context():
            database = get_db()
            self.project_id = database.execute(
                "INSERT INTO projects(name, description, case_study, time_unit, "
                "duration_basis, start_date, target_date) "
                "VALUES ('Proyek #5', 'Golden case', 'Timor', 'hari', "
                "'hari_kerja', '2026-12-02', '2027-01-26')"
            ).lastrowid
            ids = {}
            for order, (code, name, _preds, cpm, a, m, b) in enumerate(
                P5_ACTIVITIES, start=1
            ):
                ids[code] = database.execute(
                    "INSERT INTO activities(project_id, activity_code, name, "
                    "cpm_duration, optimistic_a, most_likely_m, pessimistic_b, sort_order) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (self.project_id, code, name, cpm, a, m, b, order),
                ).lastrowid
            for code, _name, preds, *_ in P5_ACTIVITIES:
                for pred in preds:
                    database.execute(
                        "INSERT INTO activity_dependencies(project_id, activity_id, "
                        "predecessor_id) VALUES (?, ?, ?)",
                        (self.project_id, ids[code], ids[pred]),
                    )
            database.commit()
        self.ids = ids

    def tearDown(self):
        self.temp.cleanup()

    def _scenario(self, name, code, duration):
        with self.app.app_context():
            database = get_db()
            scenario_id = database.execute(
                "INSERT INTO scenarios(project_id, name, description) VALUES (?, ?, ?)",
                (self.project_id, name, "Uji tanggal selesai"),
            ).lastrowid
            database.execute(
                "INSERT INTO scenario_activity_durations"
                "(scenario_id, activity_id, cpm_duration_override) VALUES (?, ?, ?)",
                (scenario_id, self.ids[code], duration),
            )
            database.commit()
        return scenario_id

    def test_selected_scenario_uses_its_own_finish_date(self):
        cases = [
            ("S1 D+3", "D", 11, "2027-01-21", 37),
            ("S2 F+3", "F", 10, "2027-01-26", 40),
            ("S3 H-2", "H", 1, "2027-01-20", 36),
        ]
        for name, code, duration, expected_date, expected_cpm in cases:
            with self.subTest(name=name):
                scenario_id = self._scenario(name, code, duration)
                page = self.client.get(
                    f"/projects/{self.project_id}/report?scenario={scenario_id}"
                ).get_data(as_text=True)
                self.assertIn("Selesai CPM baseline: 2027-01-21", page)
                self.assertIn(f"Selesai CPM skenario: {expected_date}", page)
                self.assertIn(f"Skenario {name}", page)
                detail_page = self.client.get(
                    f"/projects/{self.project_id}/scenarios/{scenario_id}"
                ).get_data(as_text=True)
                self.assertIn(
                    "Terverifikasi: jumlah durasi setiap jalur kritis = "
                    f"{expected_cpm:.2f} hari kerja, sama dengan durasi total proyek.",
                    detail_page,
                )

                csv_response = self.client.get(
                    f"/projects/{self.project_id}/report/export.csv?scenario={scenario_id}"
                )
                rows = list(csv.reader(io.StringIO(
                    csv_response.data.decode("utf-8-sig")
                )))
                values = {row[0]: row[1] for row in rows if len(row) >= 2}
                self.assertEqual(values["Tanggal selesai CPM baseline"], "2027-01-21")
                self.assertEqual(values["Tanggal selesai CPM skenario"], expected_date)
                self.assertEqual(float(values["Durasi CPM skenario"]), expected_cpm)
                self.assertAlmostEqual(
                    float(values["Margin CPM skenario"]), 40 - expected_cpm
                )

                xlsx_response = self.client.get(
                    f"/projects/{self.project_id}/report/export.xlsx?scenario={scenario_id}"
                )
                archive = zipfile.ZipFile(io.BytesIO(xlsx_response.data))
                all_xml = "".join(
                    archive.read(entry).decode("utf-8", "ignore")
                    for entry in archive.namelist()
                    if entry.endswith(".xml")
                )
                self.assertIn("Tanggal selesai CPM skenario", all_xml)
                self.assertIn(expected_date, all_xml)

    def test_cpm_page_warns_when_scenario_parameter_is_ignored(self):
        scenario_id = self._scenario("S1 D+3", "D", 11)
        page = self.client.get(
            f"/projects/{self.project_id}/cpm?scenario={scenario_id}"
        ).get_data(as_text=True)
        self.assertIn("Halaman CPM selalu menampilkan baseline", page)
        self.assertIn("Buka detail skenario", page)

    def test_cpm_and_network_pages_verify_path_duration(self):
        expected = (
            "Terverifikasi: jumlah durasi setiap jalur kritis = 37.00 hari kerja, "
            "sama dengan durasi total proyek."
        )
        for path in (
            f"/projects/{self.project_id}/cpm",
            f"/projects/{self.project_id}/network",
        ):
            with self.subTest(path=path):
                page = self.client.get(path).get_data(as_text=True)
                self.assertIn(expected, page)
                if path.endswith("/cpm"):
                    self.assertIn("A → B → C → E → F → H → J → K → L", page)
                else:
                    self.assertIn("JALUR KRITIS 1", page)
                    self.assertIn(
                        '<span class="path-days">37.00 hari kerja</span>', page
                    )

    def test_baseline_and_inclusive_target(self):
        activities = p5_activities()
        cpm = analyze_cpm(activities)
        pert = analyze_pert(activities, cpm, 40)
        self.assertEqual(cpm["duration"], 37)
        self.assertEqual(
            cpm["critical_paths"], [["A", "B", "C", "E", "F", "H", "J", "K", "L"]]
        )
        self.assertEqual(len(cpm["critical_activities"]), 9)
        self.assertEqual(len(cpm["critical_path_details"]), 1)
        self.assertEqual(cpm["critical_path_details"][0]["duration"], 37)
        self.assertTrue(cpm["critical_path_details"][0]["matches_project"])
        self.assertTrue(cpm["all_paths_match_project"])
        self.assertAlmostEqual(pert["project_te"], 37.833333333333336, places=9)
        self.assertAlmostEqual(pert["chosen"]["variance"], 2.4722222222222223, places=9)
        self.assertAlmostEqual(pert["chosen"]["sd"], 1.5723301886761007, places=9)
        self.assertAlmostEqual(pert["chosen"]["probability"], 0.9158979304759096, places=9)
        project = {
            "start_date": "2026-12-02",
            "target_date": "2027-01-26",
            "time_unit": "hari",
            "duration_basis": "hari_kerja",
        }
        self.assertEqual(project_target_duration(project), 40)
        self.assertEqual(str(project_finish_date(project, cpm["duration"])), "2027-01-21")

    def test_manual_excel_export_is_formula_driven_and_validated(self):
        response = self.client.get(
            f"/projects/{self.project_id}/manual/export.xlsx"
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("spreadsheetml", response.headers["Content-Type"])
        workbook = openpyxl.load_workbook(io.BytesIO(response.data), data_only=False)
        for name in (
            "PETUNJUK", "DATA AKTIVITAS", "CPM", "PERT", "JALUR KRITIS",
            "KALENDER", "GANTT CHART", "DIAGRAM", "VALIDASI", "RINGKASAN",
        ):
            self.assertIn(name, workbook.sheetnames)
        self.assertEqual(workbook["CPM"]["B5"].value, "='DATA AKTIVITAS'!B5")
        self.assertEqual(workbook["CPM"]["C18"].value, "=MAX(G5:G16)")
        self.assertTrue(workbook["DIAGRAM"]._images)
        self.assertEqual(len(workbook["GANTT CHART"]._charts), 4)

        cached = openpyxl.load_workbook(io.BytesIO(response.data), data_only=True)
        self.assertEqual(cached["CPM"]["C18"].value, 37)
        self.assertEqual(cached["CPM"]["C19"].value, 9)
        self.assertEqual(cached["KALENDER"]["C7"].value, 40)
        self.assertEqual(cached["KALENDER"]["C9"].value.date(), date(2027, 1, 21))
        validation_row = next(
            row for row in range(1, cached["VALIDASI"].max_row + 1)
            if cached["VALIDASI"].cell(row=row, column=1).value == "Status keseluruhan"
        )
        self.assertEqual(
            cached["VALIDASI"].cell(row=validation_row, column=4).value,
            "SEMUA COCOK",
        )

    def test_manual_excel_scenario_export_uses_scenario_values(self):
        scenario_id = self._scenario("S3 H-2", "H", 1)
        response = self.client.get(
            f"/projects/{self.project_id}/manual/export.xlsx?scenario={scenario_id}"
        )
        self.assertEqual(response.status_code, 200)
        cached = openpyxl.load_workbook(io.BytesIO(response.data), data_only=True)
        self.assertEqual(cached["CPM"]["C18"].value, 36)
        self.assertEqual(cached["CPM"]["C19"].value, 8)
        self.assertEqual(cached["KALENDER"]["C9"].value.date(), date(2027, 1, 20))

    def test_three_golden_scenarios(self):
        base = p5_activities()
        by_code = {activity["activity_code"]: activity for activity in base}
        cases = [
            ("D", 3, 37, ["A", "B", "C", "E", "F", "H", "J", "K", "L"]),
            ("F", 3, 40, ["A", "B", "C", "E", "F", "H", "J", "K", "L"]),
            ("H", -2, 36, ["A", "B", "C", "E", "F", "I", "K", "L"]),
        ]
        for code, delta, expected_duration, expected_path in cases:
            with self.subTest(code=code, delta=delta):
                overrides = {
                    code: {
                        "cpm_duration_override": by_code[code]["cpm_duration"] + delta,
                    }
                }
                scenario = effective_activities(base, overrides)
                cpm = analyze_cpm(scenario)
                pert = analyze_pert(scenario, cpm, 40)
                self.assertEqual(cpm["duration"], expected_duration)
                self.assertEqual(cpm["critical_paths"], [expected_path])
                self.assertAlmostEqual(pert["project_te"], 37.833333333333336, places=9)
        # S1 D+3 reduces D/G slack to one without changing the project duration.
        s1 = analyze_cpm(effective_activities(base, {
            "D": {"cpm_duration_override": 11},
        }))
        self.assertEqual(s1["timings"]["D"]["slack"], 1)

    def test_report_and_csv_expose_global_workday_target(self):
        page = self.client.get(f"/projects/{self.project_id}/report")
        self.assertEqual(page.status_code, 200)
        html = page.get_data(as_text=True)
        self.assertIn("40.00 hari kerja", html)
        self.assertIn("91.59%", html)
        self.assertIn("2027-01-21", html)
        self.assertIn("Basis durasi: <b>hari kerja (Senin-Jumat)</b>", html)

        response = self.client.get(f"/projects/{self.project_id}/report/export.csv")
        self.assertEqual(response.status_code, 200)
        rows = list(csv.reader(io.StringIO(response.data.decode("utf-8-sig"))))
        values = {row[0]: row[1] for row in rows if len(row) >= 2}
        self.assertEqual(values["Basis durasi"], "hari kerja (Senin-Jumat)")
        self.assertEqual(values["Target durasi"], "40.0")
        self.assertEqual(values["Tanggal selesai CPM baseline"], "2027-01-21")
        self.assertAlmostEqual(float(values["Margin CPM baseline"]), 3.0)
        self.assertAlmostEqual(float(values["Margin PERT baseline"]), 2.166666666666664)
        self.assertAlmostEqual(float(values["Peluang mencapai target"]), 0.9158979304759096)

    def test_gantt_exports_include_target_and_basis(self):
        response = self.client.get(
            f"/projects/{self.project_id}/gantt/export.csv"
        )
        text = response.data.decode("utf-8-sig")
        self.assertIn("Basis durasi,hari kerja (Senin-Jumat)", text)
        self.assertIn("Target global,40.0", text)
        self.assertIn("Selesai CPM baseline,2027-01-21", text)

        scenario_id = self._scenario("S2 F+3", "F", 10)
        scenario = self.client.get(
            f"/projects/{self.project_id}/gantt/export.csv?scenario={scenario_id}"
        ).data.decode("utf-8-sig")
        self.assertIn("Selesai CPM baseline,2027-01-21", scenario)
        self.assertIn("Selesai CPM skenario,2027-01-26", scenario)
        self.assertIn("Target global,40.0", scenario)

        xlsx = self.client.get(
            f"/projects/{self.project_id}/gantt/export.xlsx?scenario={scenario_id}"
        )
        archive = zipfile.ZipFile(io.BytesIO(xlsx.data))
        all_xml = "".join(
            archive.read(entry).decode("utf-8", "ignore")
            for entry in archive.namelist()
            if entry.endswith(".xml")
        )
        self.assertIn("Target global", all_xml)
        self.assertIn("Basis durasi", all_xml)
        self.assertIn("Selesai CPM skenario", all_xml)
        self.assertIn("2027-01-26", all_xml)

    def test_scenario_exports_include_ls_lf_deltas(self):
        with self.app.app_context():
            database = get_db()
            scenario_id = database.execute(
                "INSERT INTO scenarios(project_id, name, description) VALUES (?, ?, ?)",
                (self.project_id, "S1 D +3", "Uji delta LS/LF"),
            ).lastrowid
            database.execute(
                "INSERT INTO scenario_activity_durations"
                "(scenario_id, activity_id, cpm_duration_override) VALUES (?, ?, ?)",
                (scenario_id, self.ids["D"], 11),
            )
            database.commit()

        csv_response = self.client.get(
            f"/projects/{self.project_id}/report/export.csv?scenario={scenario_id}"
        )
        text = csv_response.data.decode("utf-8-sig")
        self.assertIn("Delta LS", text)
        self.assertIn("Delta LF", text)

        xlsx_response = self.client.get(
            f"/projects/{self.project_id}/report/export.xlsx?scenario={scenario_id}"
        )
        archive = zipfile.ZipFile(io.BytesIO(xlsx_response.data))
        workbook = archive.read("xl/workbook.xml").decode()
        self.assertIn('name="Skenario 1"', workbook)
        self.assertIn('name="Skenario Terpilih"', workbook)
        all_sheets = "".join(
            archive.read(name).decode()
            for name in archive.namelist()
            if name.startswith("xl/worksheets/")
        )
        self.assertIn("Delta LS", all_sheets)
        self.assertIn("Delta LF", all_sheets)

        detail = self.client.get(
            f"/projects/{self.project_id}/scenarios/{scenario_id}"
        )
        detail_text = detail.get_data(as_text=True)
        self.assertIn("Target global proyek: <b>40.00 hari kerja</b>", detail_text)
        self.assertNotIn('name="target"', detail_text)

    def test_scenario_does_not_change_baseline(self):
        with self.app.app_context():
            database = get_db()
            before = database.execute(
                "SELECT cpm_duration FROM activities WHERE id=?", (self.ids["D"],)
            ).fetchone()[0]
            database.execute(
                "INSERT INTO scenarios(project_id, name, description) VALUES (?, ?, ?)",
                (self.project_id, "S3 H -2", "Uji baseline"),
            )
            scenario_id = database.execute("SELECT last_insert_rowid()").fetchone()[0]
            database.execute(
                "INSERT INTO scenario_activity_durations"
                "(scenario_id, activity_id, cpm_duration_override) VALUES (?, ?, ?)",
                (scenario_id, self.ids["H"], 1),
            )
            database.commit()
        response = self.client.get(
            f"/projects/{self.project_id}/report/export.csv?scenario={scenario_id}"
        )
        self.assertEqual(response.status_code, 200)
        with self.app.app_context():
            after = get_db().execute(
                "SELECT cpm_duration FROM activities WHERE id=?", (self.ids["D"],)
            ).fetchone()[0]
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
