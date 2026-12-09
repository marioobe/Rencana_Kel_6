"""Regression tests for scenario snapshots, deduplication and PERT probabilities.

These tests cover the integrity rules that keep the flow diagram honest:

* a saved scenario freezes its effective values and survives baseline edits;
* the one-time backfill is transactional and idempotent;
* duplicate scenario rows are only hidden in presentation, never merged;
* PERT probabilities are reported per critical path and never aggregated;
* the UAT reference numbers do not drift.
"""

import os
import sqlite3
import tempfile
import unittest
from unittest import mock

from app import create_app
from app.db import (
    SCENARIO_SNAPSHOT_MARKER,
    SCENARIO_SNAPSHOT_TABLE,
    get_db,
    migrate_scenario_snapshots,
)
from app.services.cpm import analyze_cpm
from app.services.pert import analyze_pert, normal_cdf
from app.services.simulation import compare_results

# Project 4 of the real database ("UAT — Instalasi Pompa Air Tenaga Surya").
UAT_ACTIVITIES = [
    ("A", "Survei lokasi", [], 2, 1, 2, 3),
    ("B", "Desain teknis", ["A"], 4, 3, 4, 5),
    ("C", "Perencanaan pengadaan", ["A"], 3, 2, 3, 4),
    ("D", "Persiapan lokasi", ["A"], 2, 1, 2, 3),
    ("E", "Pengadaan peralatan", ["B", "C"], 5, 4, 5, 8),
    ("F", "Pembuatan fondasi", ["D"], 3, 2, 3, 4),
    ("G", "Instalasi pompa dan panel", ["E", "F"], 4, 3, 4, 5),
    ("H", "Pengujian dan serah terima", ["G"], 2, 1, 2, 3),
]


def uat_activities():
    """Plain service-layer activities for the UAT dataset."""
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
            UAT_ACTIVITIES, start=1
        )
    ]


class ServiceLevelTests(unittest.TestCase):
    def test_cpm_regression_known_dataset(self):
        result = analyze_cpm(uat_activities())
        self.assertEqual(result["duration"], 17)
        self.assertEqual(result["critical_paths"], [["A", "B", "E", "G", "H"]])
        expected = {
            "A": (0, 2, 0, 2, 0),
            "B": (2, 6, 2, 6, 0),
            "C": (2, 5, 3, 6, 1),
            "D": (2, 4, 6, 8, 4),
            "E": (6, 11, 6, 11, 0),
            "F": (4, 7, 8, 11, 4),
            "G": (11, 15, 11, 15, 0),
            "H": (15, 17, 15, 17, 0),
        }
        for code, timing in expected.items():
            self.assertEqual(
                tuple(
                    result["timings"][code][key]
                    for key in ("es", "ef", "ls", "lf", "slack")
                ),
                timing,
                code,
            )
        self.assertEqual(
            sorted(result["critical_activities"]), ["A", "B", "E", "G", "H"]
        )

    def test_pert_baseline_unchanged(self):
        activities = uat_activities()
        cpm = analyze_cpm(activities)
        pert = analyze_pert(activities, cpm, target=18)
        self.assertEqual(len(pert["paths"]), 1)
        self.assertEqual(pert["paths"][0]["activities"], ["A", "B", "E", "G", "H"])
        self.assertAlmostEqual(pert["project_te"], 17.3333333333, places=8)
        self.assertAlmostEqual(pert["paths"][0]["variance"], 0.8888888889, places=8)
        self.assertAlmostEqual(pert["paths"][0]["sd"], 0.9428090416, places=8)
        self.assertAlmostEqual(pert["chosen"]["z"], 0.7071067812, places=8)
        self.assertAlmostEqual(pert["chosen"]["probability"], 0.76025, delta=0.0001)
        self.assertEqual(pert["probability_mode"], "single_path")

    def test_uat_numbers_unchanged(self):
        activities = uat_activities()
        cpm = analyze_cpm(activities)
        pert = analyze_pert(activities, cpm, target=18)
        self.assertEqual(cpm["duration"], 17)
        self.assertAlmostEqual(pert["project_te"], 17.333333, places=6)
        self.assertAlmostEqual(pert["chosen"]["variance"], 0.888889, places=6)
        self.assertAlmostEqual(pert["chosen"]["sd"], 0.942809, places=6)
        self.assertAlmostEqual(pert["chosen"]["z"], 0.707107, places=6)
        self.assertAlmostEqual(
            pert["chosen"]["probability"] * 100, 76.025, delta=0.001
        )

    def _two_path_activities(self):
        return [
            {"id": "A", "activity_code": "A", "predecessors": [], "cpm_duration": 2,
             "optimistic_a": 1, "most_likely_m": 2, "pessimistic_b": 3},
            {"id": "B", "activity_code": "B", "predecessors": ["A"], "cpm_duration": 3,
             "optimistic_a": 1, "most_likely_m": 3, "pessimistic_b": 5},
            {"id": "C", "activity_code": "C", "predecessors": ["A"], "cpm_duration": 3,
             "optimistic_a": 2, "most_likely_m": 3, "pessimistic_b": 4},
            {"id": "D", "activity_code": "D", "predecessors": ["B", "C"], "cpm_duration": 1,
             "optimistic_a": 1, "most_likely_m": 1, "pessimistic_b": 2},
        ]

    def test_multi_path_probabilities_per_path(self):
        activities = self._two_path_activities()
        cpm = analyze_cpm(activities)
        self.assertEqual(len(cpm["critical_paths"]), 2)
        pert = analyze_pert(activities, cpm, target=7)
        self.assertEqual(pert["probability_mode"], "per_path")
        self.assertEqual(len(pert["path_probabilities"]), 2)
        for path in pert["path_probabilities"]:
            expected = normal_cdf((7 - path["te"]) / path["sd"])
            self.assertAlmostEqual(path["probability"], expected, places=12)
            self.assertIn(path["activities"], [["A", "B", "D"], ["A", "C", "D"]])

    def test_path_probabilities_are_not_aggregated(self):
        activities = self._two_path_activities()
        pert = analyze_pert(activities, analyze_cpm(activities), target=7)
        for forbidden in (
            "overall_probability", "network_probability", "project_probability",
        ):
            self.assertNotIn(forbidden, pert)
        probability_keys = sorted(key for key in pert if "probab" in key)
        self.assertEqual(
            probability_keys,
            ["path_probabilities", "probability_mode", "probability_note"],
        )
        self.assertEqual(len(pert["path_probabilities"]), len(pert["paths"]))
        self.assertEqual(pert["probability_mode"], "per_path")
        self.assertEqual(
            pert["probability_note"],
            "Jalur-jalur ini berbagi aktivitas sehingga tidak saling bebas. "
            "Nilai di bawah adalah peluang masing-masing jalur, bukan peluang "
            "penyelesaian seluruh jaringan proyek.",
        )
        # Every value is computed from its own path, never from another path.
        for path in pert["path_probabilities"]:
            expected = normal_cdf((7 - path["te"]) / path["sd"])
            self.assertAlmostEqual(path["probability"], expected, places=12)

    def test_compare_results_includes_ls_lf_delta(self):
        activities = uat_activities()
        baseline = analyze_cpm(activities)
        scenario_activities = [
            {**item, "cpm_duration": 4} if item["id"] == "C" else item
            for item in activities
        ]
        scenario = analyze_cpm(scenario_activities)
        comparison = compare_results(baseline, scenario)
        rows = {row["id"]: row for row in comparison["activities"]}
        for row in comparison["activities"]:
            self.assertIn("ls_delta", row)
            self.assertIn("lf_delta", row)
        self.assertAlmostEqual(rows["C"]["ls_delta"], -1)
        self.assertAlmostEqual(rows["C"]["lf_delta"], 0)
        self.assertAlmostEqual(rows["C"]["slack_delta"], -1)


class ScenarioDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp.name, "test.sqlite")
        self.app = create_app({
            "TESTING": True, "DATABASE": self.db_path, "SECRET_KEY": "test",
        })
        self.client = self.app.test_client()

    def tearDown(self):
        self.temp.cleanup()

    def token(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        with self.client.session_transaction() as session:
            return session["_csrf_token"]

    def create_project(self, name="UAT", activities=UAT_ACTIVITIES):
        with self.app.app_context():
            database = get_db()
            project_id = database.execute(
                "INSERT INTO projects(name, description, case_study, time_unit) "
                "VALUES (?, '', 'Uji', 'hari')",
                (name,),
            ).lastrowid
            ids = {}
            for order, (code, activity_name, _preds, cpm, a, m, b) in enumerate(
                activities, start=1
            ):
                ids[code] = database.execute(
                    "INSERT INTO activities(project_id, activity_code, name, "
                    "cpm_duration, optimistic_a, most_likely_m, pessimistic_b, sort_order) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (project_id, code, activity_name, cpm, a, m, b, order),
                ).lastrowid
            for code, _name, preds, *_ in activities:
                for pred in preds:
                    database.execute(
                        "INSERT INTO activity_dependencies(project_id, activity_id, "
                        "predecessor_id) VALUES (?, ?, ?)",
                        (project_id, ids[code], ids[pred]),
                    )
            database.commit()
            return project_id

    def scenario_form(self, project_id, name, overrides=None):
        overrides = overrides or {}
        with self.app.app_context():
            rows = get_db().execute(
                "SELECT * FROM activities WHERE project_id=? ORDER BY sort_order",
                (project_id,),
            ).fetchall()
        form = {"_csrf_token": self.token(), "name": name}
        for row in rows:
            code = row["activity_code"]
            cpm, a, m, b = overrides.get(
                code,
                (row["cpm_duration"], row["optimistic_a"],
                 row["most_likely_m"], row["pessimistic_b"]),
            )
            form[f"cpm_{row['id']}"] = str(cpm)
            form[f"a_{row['id']}"] = str(a)
            form[f"m_{row['id']}"] = str(m)
            form[f"b_{row['id']}"] = str(b)
        return form

    def create_scenario(self, project_id, name, overrides=None):
        response = self.client.post(
            f"/projects/{project_id}/scenarios/new",
            data=self.scenario_form(project_id, name, overrides),
        )
        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            return get_db().execute(
                "SELECT id FROM scenarios WHERE project_id=? ORDER BY id DESC LIMIT 1",
                (project_id,),
            ).fetchone()["id"]

    def activity_id(self, project_id, code):
        with self.app.app_context():
            return get_db().execute(
                "SELECT id FROM activities WHERE project_id=? AND activity_code=?",
                (project_id, code),
            ).fetchone()["id"]

    # -- snapshots ---------------------------------------------------------

    def test_snapshot_freezes_effective_values(self):
        project_id = self.create_project()
        scenario_id = self.create_scenario(project_id, "S1", {"C": (4, 2, 3, 4)})

        from app.routes import activities_for_analysis, project_analysis
        with self.app.app_context():
            get_db().execute(
                "UPDATE activities SET cpm_duration=9 WHERE project_id=? AND activity_code='C'",
                (project_id,),
            )
            get_db().commit()
            baseline_activities, baseline_cpm = project_analysis(project_id)
            scenario_activities, scenario_cpm = project_analysis(project_id, scenario_id)
            snapshot_rows = get_db().execute(
                f"SELECT COUNT(*) FROM {SCENARIO_SNAPSHOT_TABLE} WHERE scenario_id=?",
                (scenario_id,),
            ).fetchone()[0]

        baseline_c = next(a for a in baseline_activities if a["activity_code"] == "C")
        scenario_c = next(a for a in scenario_activities if a["activity_code"] == "C")
        self.assertEqual(baseline_c["cpm_duration"], 9)
        self.assertEqual(scenario_c["cpm_duration"], 4)
        self.assertEqual(baseline_cpm["duration"], 22)
        self.assertEqual(scenario_cpm["duration"], 17)
        self.assertEqual(snapshot_rows, len(UAT_ACTIVITIES))

    def test_baseline_immutability(self):
        project_id = self.create_project()
        with self.app.app_context():
            before = [
                tuple(row) for row in get_db().execute(
                    "SELECT id, cpm_duration, optimistic_a, most_likely_m, "
                    "pessimistic_b FROM activities WHERE project_id=? ORDER BY id",
                    (project_id,),
                )
            ]
        self.create_scenario(project_id, "Ubah E", {"E": (7, 4, 5, 8)})
        with self.app.app_context():
            after = [
                tuple(row) for row in get_db().execute(
                    "SELECT id, cpm_duration, optimistic_a, most_likely_m, "
                    "pessimistic_b FROM activities WHERE project_id=? ORDER BY id",
                    (project_id,),
                )
            ]
        self.assertEqual(before, after)

    # -- migration ---------------------------------------------------------

    def test_backfill_idempotent(self):
        project_id = self.create_project()
        activity_id = self.activity_id(project_id, "C")
        with self.app.app_context():
            database = get_db()
            # Simulate a legacy scenario that predates the snapshot table.
            legacy_id = database.execute(
                "INSERT INTO scenarios(project_id, name, description) VALUES (?, ?, '')",
                (project_id, "Legacy"),
            ).lastrowid
            database.execute(
                "INSERT INTO scenario_activity_durations"
                "(scenario_id, activity_id, cpm_duration_override) VALUES (?, ?, 4)",
                (legacy_id, activity_id),
            )
            database.execute(
                "DELETE FROM app_meta WHERE key=?", (SCENARIO_SNAPSHOT_MARKER,)
            )
            database.commit()

            first = migrate_scenario_snapshots(database)
            self.assertTrue(first["migrated"])
            self.assertEqual(first["rows"], len(UAT_ACTIVITIES))
            count_after_first = database.execute(
                f"SELECT COUNT(*) FROM {SCENARIO_SNAPSHOT_TABLE} WHERE scenario_id=?",
                (legacy_id,),
            ).fetchone()[0]
            legacy_c = database.execute(
                f"SELECT cpm_duration FROM {SCENARIO_SNAPSHOT_TABLE} "
                "WHERE scenario_id=? AND activity_id=?",
                (legacy_id, activity_id),
            ).fetchone()[0]

            second = migrate_scenario_snapshots(database)
            self.assertFalse(second["migrated"])
            count_after_second = database.execute(
                f"SELECT COUNT(*) FROM {SCENARIO_SNAPSHOT_TABLE} WHERE scenario_id=?",
                (legacy_id,),
            ).fetchone()[0]

        self.assertEqual(count_after_first, len(UAT_ACTIVITIES))
        self.assertEqual(count_after_second, count_after_first)
        self.assertEqual(legacy_c, 4)

    def test_migration_rolls_back_on_failure(self):
        project_id = self.create_project()
        with self.app.app_context():
            database = get_db()
            database.execute(
                "INSERT INTO scenarios(project_id, name, description) VALUES (?, 'Legacy', '')",
                (project_id,),
            )
            database.execute(
                "DELETE FROM app_meta WHERE key=?", (SCENARIO_SNAPSHOT_MARKER,)
            )
            database.commit()

            import app.db as db_module
            real = db_module.effective_values
            calls = {"count": 0}

            def flaky(activity, override=None):
                calls["count"] += 1
                if calls["count"] >= 2:
                    raise RuntimeError("boom")
                return real(activity, override)

            with mock.patch.object(db_module, "effective_values", flaky):
                with self.assertRaises(RuntimeError):
                    migrate_scenario_snapshots(database)

            count = database.execute(
                f"SELECT COUNT(*) FROM {SCENARIO_SNAPSHOT_TABLE}"
            ).fetchone()[0]
            marker = database.execute(
                "SELECT value FROM app_meta WHERE key=?", (SCENARIO_SNAPSHOT_MARKER,)
            ).fetchone()

        self.assertEqual(count, 0)
        self.assertIsNone(marker)

    # -- deduplication -----------------------------------------------------

    def test_scenario_list_consistent_all_pages(self):
        project_id = self.create_project()
        first = self.create_scenario(project_id, "S1", {"C": (4, 2, 3, 4)})
        duplicate = self.create_scenario(project_id, "S1", {"C": (4, 2, 3, 4)})
        self.assertNotEqual(first, duplicate)

        from app.routes import unique_scenarios
        with self.app.app_context():
            ids = [row["id"] for row in unique_scenarios(project_id)]
        self.assertEqual(ids, [first])

        dashboard = self.client.get(f"/projects/{project_id}").data
        self.assertIn(f"/scenarios/{first}".encode(), dashboard)
        self.assertIn(f"/scenarios/{duplicate}".encode(), dashboard)
        self.assertIn(b"Duplikat", dashboard)

        gantt = self.client.get(f"/projects/{project_id}/gantt").data
        self.assertIn(f'value="{first}"'.encode(), gantt)
        self.assertNotIn(f'value="{duplicate}"'.encode(), gantt)

        pert = self.client.get(f"/projects/{project_id}/pert").data
        self.assertIn(f'value="{first}"'.encode(), pert)
        self.assertNotIn(f'value="{duplicate}"'.encode(), pert)

        with self.app.app_context():
            report = self.client.get(f"/projects/{project_id}/report")
            self.assertEqual(report.status_code, 200)
            self.assertIn(b"S1", report.data)

    def test_same_name_different_values_not_deduplicated(self):
        project_id = self.create_project()
        first = self.create_scenario(project_id, "Percepatan", {"C": (4, 2, 3, 4)})
        second = self.create_scenario(project_id, "Percepatan", {"B": (2, 3, 4, 5)})
        from app.routes import unique_scenarios
        with self.app.app_context():
            ids = [row["id"] for row in unique_scenarios(project_id)]
        self.assertEqual(sorted(ids), sorted([first, second]))
        dashboard = self.client.get(f"/projects/{project_id}").data
        self.assertIn(f"/scenarios/{first}".encode(), dashboard)
        self.assertIn(f"/scenarios/{second}".encode(), dashboard)

    def test_identical_name_and_values_is_deduplicated(self):
        project_id = self.create_project()
        first = self.create_scenario(project_id, "Percepatan", {"C": (4, 2, 3, 4)})
        second = self.create_scenario(project_id, "Percepatan", {"C": (4, 2, 3, 4)})
        from app.routes import unique_scenarios
        with self.app.app_context():
            ids = [row["id"] for row in unique_scenarios(project_id)]
        self.assertEqual(ids, [first])
        # Both rows and both snapshots survive in the database.
        with self.app.app_context():
            rows = get_db().execute(
                f"SELECT COUNT(DISTINCT scenario_id) FROM {SCENARIO_SNAPSHOT_TABLE} "
                "WHERE scenario_id IN (?, ?)",
                (first, second),
            ).fetchone()[0]
            scenario_count = get_db().execute(
                "SELECT COUNT(*) FROM scenarios WHERE project_id=?", (project_id,)
            ).fetchone()[0]
        self.assertEqual(rows, 2)
        self.assertEqual(scenario_count, 2)

    def test_duplicate_direct_link_redirects_to_canonical(self):
        project_id = self.create_project()
        first = self.create_scenario(project_id, "S1", {"C": (4, 2, 3, 4)})
        duplicate = self.create_scenario(project_id, "S1", {"C": (4, 2, 3, 4)})
        response = self.client.get(
            f"/projects/{project_id}/scenarios/{duplicate}", follow_redirects=False
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"S1", response.data)
        gantt = self.client.get(
            f"/projects/{project_id}/gantt?scenario={duplicate}", follow_redirects=False
        )
        self.assertEqual(gantt.status_code, 302)
        self.assertIn(f"scenario={first}", gantt.headers["Location"])


class ScenarioViewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp.name, "test.sqlite")
        self.app = create_app({
            "TESTING": True, "DATABASE": self.db_path, "SECRET_KEY": "test",
        })
        self.client = self.app.test_client()
        self.project_id = self.create_project()
        self.scenario_id = self.create_scenario()

    def tearDown(self):
        self.temp.cleanup()

    def token(self):
        self.client.get("/")
        with self.client.session_transaction() as session:
            return session["_csrf_token"]

    def create_project(self):
        with self.app.app_context():
            database = get_db()
            project_id = database.execute(
                "INSERT INTO projects(name, description, case_study, time_unit) "
                "VALUES ('UAT', '', 'Uji', 'hari')"
            ).lastrowid
            ids = {}
            for order, (code, name, _preds, cpm, a, m, b) in enumerate(
                UAT_ACTIVITIES, start=1
            ):
                ids[code] = database.execute(
                    "INSERT INTO activities(project_id, activity_code, name, "
                    "cpm_duration, optimistic_a, most_likely_m, pessimistic_b, sort_order) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (project_id, code, name, cpm, a, m, b, order),
                ).lastrowid
            for code, _name, preds, *_ in UAT_ACTIVITIES:
                for pred in preds:
                    database.execute(
                        "INSERT INTO activity_dependencies(project_id, activity_id, "
                        "predecessor_id) VALUES (?, ?, ?)",
                        (project_id, ids[code], ids[pred]),
                    )
            database.commit()
            return project_id

    def create_scenario(self):
        with self.app.app_context():
            rows = get_db().execute(
                "SELECT * FROM activities WHERE project_id=? ORDER BY sort_order",
                (self.project_id,),
            ).fetchall()
        form = {"_csrf_token": self.token(), "name": "S2 - Perpanjangan E"}
        for row in rows:
            cpm = 7 if row["activity_code"] == "E" else row["cpm_duration"]
            form[f"cpm_{row['id']}"] = str(cpm)
            form[f"a_{row['id']}"] = str(row["optimistic_a"])
            form[f"m_{row['id']}"] = str(row["most_likely_m"])
            form[f"b_{row['id']}"] = str(row["pessimistic_b"])
        response = self.client.post(
            f"/projects/{self.project_id}/scenarios/new", data=form
        )
        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            return get_db().execute(
                "SELECT id FROM scenarios WHERE project_id=?", (self.project_id,)
            ).fetchone()["id"]

    def test_gantt_page_renders_baseline_and_scenario(self):
        page = self.client.get(
            f"/projects/{self.project_id}/gantt?scenario={self.scenario_id}"
        )
        self.assertEqual(page.status_code, 200)
        html = page.data.decode()
        self.assertIn("gantt-compare", html)
        self.assertEqual(html.count('class="gantt-chart"'), 2)
        self.assertIn("Baseline", html)
        self.assertIn("S2 - Perpanjangan E", html)
        self.assertIn("Kritis", html)
        self.assertIn("Nonkritis", html)
        self.assertIn("Waktu ke-0", html)
        self.assertIn("width: 10.526%", html)  # H bar: 2 / 19

    def test_report_scenario_selector(self):
        page = self.client.get(
            f"/projects/{self.project_id}/report?scenario={self.scenario_id}"
        )
        self.assertEqual(page.status_code, 200)
        html = page.data.decode()
        self.assertIn('id="report-scenario"', html)
        self.assertIn(f'value="{self.scenario_id}" selected', html)
        self.assertIn("Menampilkan skenario", html)
        self.assertIn("19.00", html)  # scenario CPM duration
        self.assertIn("17.00", html)  # baseline duration still shown

    def test_report_sections_cover_manual_workbook(self):
        html = self.client.get(f"/projects/{self.project_id}/report").data.decode()
        for index, title in enumerate((
            "Identitas dan informasi proyek",
            "Daftar aktivitas dan predecessor",
            "Hasil perhitungan CPM",
            "Penentuan jalur kritis",
            "Hasil perhitungan PERT",
            "Analisis probabilitas",
            "Kalender dan target",
            "Gantt Chart ES\u2013EF baseline",
            "Gantt Chart LS\u2013LF baseline",
            "Diagram jaringan AON",
            "Simulasi perubahan durasi",
            "Perbandingan baseline dan skenario",
            "Lampiran rincian skenario",
            "Konsistensi perhitungan",
            "Kesimpulan dan rekomendasi",
        ), start=1):
            self.assertIn(f"{index:02d} \u00b7 {title}", html)
        for marker in ("report-aon-svg", "Selesai PERT", "Lampiran rincian skenario"):
            self.assertIn(marker, html)
    def test_report_exports_follow_selected_scenario(self):
        csv_response = self.client.get(
            f"/projects/{self.project_id}/report/export.csv"
            f"?scenario={self.scenario_id}"
        )
        text = csv_response.data.decode("utf-8-sig")
        self.assertIn("SKENARIO TERPILIH", text)
        self.assertIn("PELUANG PER JALUR KRITIS PERT", text)
        self.assertIn("S2 - Perpanjangan E", text)

        xlsx_response = self.client.get(
            f"/projects/{self.project_id}/report/export.xlsx"
            f"?scenario={self.scenario_id}"
        )
        self.assertEqual(xlsx_response.status_code, 200)
        import io
        import zipfile
        archive = zipfile.ZipFile(io.BytesIO(xlsx_response.data))
        workbook = archive.read("xl/workbook.xml").decode()
        self.assertIn('name="Skenario Terpilih"', workbook)

    def test_scenario_index_shows_duplicate_and_supports_edit_delete(self):
        self.create_scenario()
        with self.app.app_context():
            duplicate_id = get_db().execute(
                "SELECT MAX(id) FROM scenarios WHERE project_id=?",
                (self.project_id,),
            ).fetchone()[0]
            activity_count = get_db().execute(
                "SELECT COUNT(*) FROM activities WHERE project_id=?",
                (self.project_id,),
            ).fetchone()[0]

        page = self.client.get(f"/projects/{self.project_id}/scenarios")
        self.assertEqual(page.status_code, 200)
        html = page.data.decode()
        self.assertIn(f"/scenarios/{self.scenario_id}", html)
        self.assertIn(f"/scenarios/{duplicate_id}", html)
        self.assertIn("Duplikat", html)

        detail = self.client.get(
            f"/projects/{self.project_id}/scenarios/{duplicate_id}",
            follow_redirects=False,
        )
        self.assertEqual(detail.status_code, 200)

        token = self.token()
        updated = self.client.post(
            f"/projects/{self.project_id}/scenarios/{duplicate_id}/edit",
            data={
                "_csrf_token": token,
                "name": "S2 - Duplikat diperbarui",
                "description": "Catatan baru",
            },
        )
        self.assertEqual(updated.status_code, 302)
        with self.app.app_context():
            row = get_db().execute(
                "SELECT name, description FROM scenarios WHERE id=?",
                (duplicate_id,),
            ).fetchone()
            self.assertEqual(row["name"], "S2 - Duplikat diperbarui")
            self.assertEqual(row["description"], "Catatan baru")

        deleted = self.client.post(
            f"/projects/{self.project_id}/scenarios/{duplicate_id}/delete",
            data={"_csrf_token": token},
        )
        self.assertEqual(deleted.status_code, 302)
        with self.app.app_context():
            self.assertIsNone(get_db().execute(
                "SELECT id FROM scenarios WHERE id=?", (duplicate_id,)
            ).fetchone())
            self.assertEqual(get_db().execute(
                "SELECT COUNT(*) FROM activities WHERE project_id=?",
                (self.project_id,),
            ).fetchone()[0], activity_count)


if __name__ == "__main__":
    unittest.main()
