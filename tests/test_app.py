import io
import os
import tempfile
import unittest
import zipfile
from xml.etree import ElementTree

from app import create_app


class AppFlowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp.name, "test.sqlite")
        self.app = create_app({"TESTING": True, "DATABASE": self.db_path, "SECRET_KEY": "test"})
        self.client = self.app.test_client()

    def tearDown(self):
        self.temp.cleanup()

    def token(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        with self.client.session_transaction() as session:
            return session["_csrf_token"]

    def test_seed_persists_and_pages_render(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Contoh", response.data)
        for path in ("/projects/1", "/projects/1/cpm", "/projects/1/network",
                     "/projects/1/pert", "/projects/1/gantt", "/projects/1/report",
                     "/projects/1/activities"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)
        self.assertIn(b"AKTIVITAS NONKRITIS", self.client.get("/projects/1").data)
        cpm_page = self.client.get("/projects/1/cpm")
        self.assertIn(b"ES(G) = max(EF(E)=7, EF(F)=6) = 7", cpm_page.data)
        pert_page = self.client.get("/projects/1/pert?target=34")
        self.assertIn(b"TE(A) = (1 + 4", pert_page.data)
        self.assertIn(b"94.88%", pert_page.data)
        with self.app.app_context():
            from app.db import get_db
            count = get_db().execute("SELECT COUNT(*) FROM activities WHERE project_id=1").fetchone()[0]
            self.assertEqual(count, 19)

    def test_seed_is_not_recreated_after_user_deletes_example(self):
        token = self.token()
        response = self.client.post(
            "/projects/1/delete", data={"_csrf_token": token}
        )
        self.assertEqual(response.status_code, 302)
        restarted = create_app({
            "TESTING": True, "DATABASE": self.db_path, "SECRET_KEY": "test",
        })
        with restarted.app_context():
            from app.db import get_db
            count = get_db().execute("SELECT COUNT(*) FROM projects").fetchone()[0]
            self.assertEqual(count, 0)

    def test_create_project_and_scenario(self):
        token = self.token()
        response = self.client.post("/projects/new", data={
            "_csrf_token": token, "name": "Proyek Uji", "description": "uji",
        })
        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            from app.db import get_db
            row = get_db().execute("SELECT id FROM projects WHERE name='Proyek Uji'").fetchone()
            self.assertIsNotNone(row)

    def test_project_create_read_update_delete(self):
        token = self.token()
        with self.app.app_context():
            from app.db import get_db
            starting_count = get_db().execute("SELECT COUNT(*) FROM projects").fetchone()[0]
        empty_project = self.client.post(
            "/projects/new", data={"_csrf_token": token, "name": "   "},
            follow_redirects=True,
        )
        self.assertIn(b"Nama proyek wajib diisi", empty_project.data)
        with self.app.app_context():
            from app.db import get_db
            self.assertEqual(
                get_db().execute("SELECT COUNT(*) FROM projects").fetchone()[0],
                starting_count,
            )
        created = self.client.post("/projects/new", data={
            "_csrf_token": token,
            "name": "CRUD Proyek",
            "description": "Deskripsi awal",
            "case_study": "Timor",
        })
        self.assertEqual(created.status_code, 302)
        with self.app.app_context():
            from app.db import get_db
            project_id = get_db().execute(
                "SELECT id FROM projects WHERE name='CRUD Proyek'"
            ).fetchone()["id"]
        self.assertIn(b"CRUD Proyek", self.client.get(f"/projects/{project_id}").data)

        updated = self.client.post(f"/projects/{project_id}/edit", data={
            "_csrf_token": token,
            "name": "CRUD Proyek Diperbarui",
            "description": "Deskripsi baru",
            "case_study": "Timor",
        })
        self.assertEqual(updated.status_code, 302)
        self.assertIn(
            b"CRUD Proyek Diperbarui",
            self.client.get(f"/projects/{project_id}").data,
        )
        deleted = self.client.post(
            f"/projects/{project_id}/delete", data={"_csrf_token": token}
        )
        self.assertEqual(deleted.status_code, 302)
        self.assertEqual(self.client.get(f"/projects/{project_id}").status_code, 404)

    def test_persisted_project_survives_app_restart(self):
        token = self.token()
        self.client.post("/projects/new", data={
            "_csrf_token": token, "name": "Persisten Setelah Restart",
        })
        with self.app.app_context():
            from app.db import get_db
            project_id = get_db().execute(
                "SELECT id FROM projects WHERE name='Persisten Setelah Restart'"
            ).fetchone()["id"]

        restarted = create_app({
            "TESTING": True, "DATABASE": self.db_path, "SECRET_KEY": "test",
        })
        self.assertEqual(
            restarted.test_client().get(f"/projects/{project_id}").status_code, 200
        )

    def test_scenario_override_and_baseline_immutability(self):
        token = self.token()
        with self.app.app_context():
            from app.db import get_db
            activity = get_db().execute(
                "SELECT id FROM activities WHERE project_id=1 AND activity_code='K'"
            ).fetchone()
            activity_id = activity["id"]
        response = self.client.post("/projects/1/scenarios/new", data={
            "_csrf_token": token, "name": "Pengadaan terlambat", "description": "Uji K=8",
        })
        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            from app.db import get_db
            scenario_id = get_db().execute(
                "SELECT id FROM scenarios WHERE project_id=1"
            ).fetchone()["id"]

        form = {"_csrf_token": token}
        with self.app.app_context():
            from app.db import get_db
            activities = get_db().execute(
                "SELECT * FROM activities WHERE project_id=1"
            ).fetchall()
        for row in activities:
            form[f"cpm_{row['id']}"] = str(8 if row["activity_code"] == "K" else row["cpm_duration"])
            form[f"a_{row['id']}"] = str(row["optimistic_a"])
            form[f"m_{row['id']}"] = str(row["most_likely_m"])
            form[f"b_{row['id']}"] = str(row["pessimistic_b"])
        response = self.client.post(
            f"/projects/1/scenarios/{scenario_id}", data=form, follow_redirects=True
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"33", response.data)
        self.assertEqual(self.client.get("/projects/1").status_code, 200)
        with self.app.app_context():
            from app.db import get_db
            baseline = get_db().execute(
                "SELECT cpm_duration FROM activities WHERE id=?", (activity_id,)
            ).fetchone()["cpm_duration"]
            override = get_db().execute(
                "SELECT cpm_duration_override FROM scenario_activity_durations "
                "WHERE scenario_id=? AND activity_id=?", (scenario_id, activity_id)
            ).fetchone()["cpm_duration_override"]
            self.assertEqual(baseline, 5)
            self.assertEqual(override, 8)
        self.assertEqual(
            self.client.get(f"/projects/1/gantt?scenario={scenario_id}").status_code, 200
        )

    def _run_web_scenario(self, code, duration):
        token = self.token()
        created = self.client.post("/projects/1/scenarios/new", data={
            "_csrf_token": token, "name": f"Uji {code}={duration}",
        })
        self.assertEqual(created.status_code, 302)
        with self.app.app_context():
            from app.db import get_db
            scenario_id = get_db().execute(
                "SELECT id FROM scenarios WHERE project_id=1 ORDER BY id DESC LIMIT 1"
            ).fetchone()["id"]
            rows = get_db().execute(
                "SELECT * FROM activities WHERE project_id=1 ORDER BY sort_order"
            ).fetchall()
        form = {"_csrf_token": token}
        for row in rows:
            form[f"cpm_{row['id']}"] = str(
                duration if row["activity_code"] == code else row["cpm_duration"]
            )
            form[f"a_{row['id']}"] = str(row["optimistic_a"])
            form[f"m_{row['id']}"] = str(row["most_likely_m"])
            form[f"b_{row['id']}"] = str(row["pessimistic_b"])
        response = self.client.post(
            f"/projects/1/scenarios/{scenario_id}", data=form, follow_redirects=True
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(str(duration).encode(), response.data)
        with self.app.app_context():
            from app.routes import project_analysis
            _, baseline = project_analysis(1)
            _, scenario = project_analysis(1, scenario_id)
            self.assertEqual(baseline["duration"], 30)
            return scenario_id, scenario

    def test_scenarios_l5_and_m2_through_web_without_baseline_changes(self):
        scenario_l_id, scenario_l = self._run_web_scenario("L", 5)
        self.assertEqual(scenario_l["duration"], 30)
        self.assertIn("L", scenario_l["critical_activities"])
        self.assertEqual(
            self.client.get(f"/projects/1/gantt?scenario={scenario_l_id}").status_code,
            200,
        )

        scenario_m_id, scenario_m = self._run_web_scenario("M", 2)
        self.assertEqual(scenario_m["duration"], 28)
        self.assertEqual(len(scenario_m["critical_paths"]), 4)
        with self.app.app_context():
            from app.routes import project_analysis
            _, baseline = project_analysis(1)
            self.assertEqual(baseline["duration"], 30)

    def test_csrf_rejects_post_without_token(self):
        response = self.client.post("/projects/new", data={"name": "Tidak boleh"})
        self.assertEqual(response.status_code, 400)
        self.assertIn(b"Sesi formulir tidak valid", response.data)

    def test_activity_crud_and_cycle_validation(self):
        token = self.token()
        response = self.client.post("/projects/new", data={
            "_csrf_token": token, "name": "Graf Uji",
        })
        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            from app.db import get_db
            project_id = get_db().execute(
                "SELECT id FROM projects WHERE name='Graf Uji'"
            ).fetchone()["id"]

        def activity_form(code, predecessor="", duration=1):
            return {
                "_csrf_token": token,
                "activity_code": code,
                "name": f"Aktivitas {code}",
                "cpm_duration": str(duration),
                "optimistic_a": "1",
                "most_likely_m": "1",
                "pessimistic_b": "1",
                "predecessors": [predecessor] if predecessor else [],
            }

        self.assertEqual(self.client.post(
            f"/projects/{project_id}/activities", data=activity_form("X")
        ).status_code, 302)
        self.assertEqual(self.client.post(
            f"/projects/{project_id}/activities", data=activity_form("Y", "X")
        ).status_code, 302)
        with self.app.app_context():
            from app.db import get_db
            x_id = get_db().execute(
                "SELECT id FROM activities WHERE project_id=? AND activity_code='X'",
                (project_id,),
            ).fetchone()["id"]
            y_id = get_db().execute(
                "SELECT id FROM activities WHERE project_id=? AND activity_code='Y'",
                (project_id,),
            ).fetchone()["id"]
        response = self.client.post(
            f"/projects/{project_id}/activities/{x_id}/edit",
            data=activity_form("X", "Y"),
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"siklus", response.data)
        self.assertEqual(self.client.get(f"/projects/{project_id}/cpm").status_code, 200)
        response = self.client.post(
            f"/projects/{project_id}/activities/{y_id}/delete",
            data={"_csrf_token": token},
        )
        self.assertEqual(response.status_code, 302)

    def test_activity_successful_update_and_invalid_inputs(self):
        token = self.token()
        self.client.post("/projects/new", data={
            "_csrf_token": token, "name": "Aktivitas Uji",
        })
        with self.app.app_context():
            from app.db import get_db
            project_id = get_db().execute(
                "SELECT id FROM projects WHERE name='Aktivitas Uji'"
            ).fetchone()["id"]
        base = {
            "_csrf_token": token, "activity_code": "A1", "name": "Aktivitas Awal",
            "cpm_duration": "2", "optimistic_a": "1", "most_likely_m": "2",
            "pessimistic_b": "3",
        }
        response = self.client.post(f"/projects/{project_id}/activities", data=base)
        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            from app.db import get_db
            activity_id = get_db().execute(
                "SELECT id FROM activities WHERE project_id=? AND activity_code='A1'",
                (project_id,),
            ).fetchone()["id"]

        invalid_empty = dict(base, name="")
        response = self.client.post(
            f"/projects/{project_id}/activities", data=invalid_empty, follow_redirects=True
        )
        self.assertIn(b"wajib diisi", response.data)
        invalid_pert = dict(base, activity_code="A2", optimistic_a="4",
                            most_likely_m="2", pessimistic_b="5")
        response = self.client.post(
            f"/projects/{project_id}/activities", data=invalid_pert, follow_redirects=True
        )
        self.assertIn(b"Estimasi PERT harus memenuhi", response.data)
        invalid_duration = dict(base, activity_code="A3", cpm_duration="-1")
        response = self.client.post(
            f"/projects/{project_id}/activities", data=invalid_duration, follow_redirects=True
        )
        self.assertIn(b"Durasi CPM tidak boleh negatif", response.data)
        unknown_predecessor = dict(base, activity_code="A4", predecessors=["DOES_NOT_EXIST"])
        response = self.client.post(
            f"/projects/{project_id}/activities", data=unknown_predecessor,
            follow_redirects=True,
        )
        self.assertIn(b"Predecessor tidak valid", response.data)
        with self.app.app_context():
            from app.db import get_db
            count = get_db().execute(
                "SELECT COUNT(*) FROM activities WHERE project_id=?", (project_id,)
            ).fetchone()[0]
            self.assertEqual(count, 1)

        updated = dict(base, name="Aktivitas Diubah", cpm_duration="4")
        response = self.client.post(
            f"/projects/{project_id}/activities/{activity_id}/edit", data=updated
        )
        self.assertEqual(response.status_code, 302)
        self.assertIn(b"Aktivitas Diubah", self.client.get(
            f"/projects/{project_id}/activities"
        ).data)

    def test_gantt_uses_computed_es_ef_and_pert_default_target(self):
        gantt = self.client.get("/projects/1/gantt")
        self.assertEqual(gantt.status_code, 200)
        self.assertIn(b"width: 6.667%", gantt.data)
        pert = self.client.get("/projects/1/pert?target=34")
        self.assertEqual(pert.status_code, 200)
        self.assertIn(b'value="34.0"', pert.data)
        self.assertIn(b"94.88%", pert.data)
        self.assertIn(b'class="distribution-svg"', pert.data)
        self.assertIn(b"Area peluang sampai target", pert.data)
        selected_second = self.client.get("/projects/1/pert?path=1&target=34")
        self.assertIn("A → C → E → G → I".encode(), selected_second.data)
        invalid_path = self.client.get("/projects/1/pert?path=999&target=34")
        self.assertIn("A → C → E → G → H".encode(), invalid_path.data)

    def test_project_schedule_fields_save_and_render(self):
        token = self.token()
        response = self.client.post("/projects/new", data={
            "_csrf_token": token,
            "name": "Proyek Mingguan",
            "description": "Uji tanggal dan satuan",
            "case_study": "Timor",
            "start_date": "2026-01-01",
            "target_date": "2026-01-29",
            "time_unit": "minggu",
        })
        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            from app.db import get_db
            row = get_db().execute(
                "SELECT * FROM projects WHERE name='Proyek Mingguan'"
            ).fetchone()
            project_id = row["id"]
            self.assertEqual(row["start_date"], "2026-01-01")
            self.assertEqual(row["target_date"], "2026-01-29")
            self.assertEqual(row["time_unit"], "minggu")
        dashboard = self.client.get(f"/projects/{project_id}")
        for text in ("2026-01-01", "2026-01-29", "minggu", "Target"):
            self.assertIn(text.encode(), dashboard.data)
        report = self.client.get(f"/projects/{project_id}/report")
        self.assertIn(b"Tanggal mulai", report.data)
        self.assertIn(b"2026-01-29", report.data)
        pert = self.client.get(f"/projects/{project_id}/pert")
        self.assertEqual(pert.status_code, 200)
        self.assertIn(b"Target PERT: 4.20 minggu", pert.data)
        self.assertIn(b"Satuan waktu: minggu", report.data)

    def test_pert_invalid_target_does_not_report_34_fallback(self):
        page = self.client.get("/projects/1/pert?target=abc")
        self.assertIn(
            b"Target durasi tidak valid. Isi angka target yang valid.", page.data
        )
        self.assertNotIn(b"34 digunakan", page.data)

    def test_invalid_project_date_window_is_rejected(self):
        token = self.token()
        with self.app.app_context():
            from app.db import get_db
            before = get_db().execute("SELECT COUNT(*) FROM projects").fetchone()[0]
        response = self.client.post("/projects/new", data={
            "_csrf_token": token,
            "name": "Tanggal Salah",
            "start_date": "2026-02-01",
            "target_date": "2026-01-01",
            "time_unit": "hari",
        }, follow_redirects=True)
        self.assertIn(b"tidak boleh sebelum tanggal mulai", response.data)
        response = self.client.post("/projects/new", data={
            "_csrf_token": token,
            "name": "Format Salah",
            "start_date": "2026-13-01",
            "time_unit": "hari",
        }, follow_redirects=True)
        self.assertIn(b"tidak valid", response.data)
        with self.app.app_context():
            from app.db import get_db
            after = get_db().execute("SELECT COUNT(*) FROM projects").fetchone()[0]
            self.assertEqual(after, before)

    def test_network_page_and_menu_accessibility(self):
        network = self.client.get("/projects/1/network")
        self.assertEqual(network.status_code, 200)
        for text in ("Network diagram (AON)", "Jaringan proyek", "Manajemen proyek",
                     "Data aktivitas", "Analisis CPM"):
            self.assertIn(text.encode(), network.data)
        self.assertIn(b'aria-current="page"', network.data)
        self.assertIn(b"Terverifikasi: jumlah durasi setiap jalur kritis", network.data)
        cpm = self.client.get("/projects/1/cpm")
        self.assertNotIn(b"Network diagram (AON)", cpm.data)
        self.assertIn(b"/projects/1/network", cpm.data)
        self.assertIn(b"Terverifikasi: jumlah durasi setiap jalur kritis", cpm.data)
        dashboard = self.client.get("/projects/1")
        self.assertIn(b"Jaringan proyek", dashboard.data)
        self.assertIn(b'aria-current="page"', dashboard.data)

    def test_reference_scenario_seed_and_scenario_pert_pages(self):
        token = self.token()
        response = self.client.post(
            "/projects/1/scenarios/seed-reference",
            data={"_csrf_token": token},
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        with self.app.app_context():
            from app.db import get_db
            rows = get_db().execute(
                "SELECT * FROM scenarios WHERE project_id=1 ORDER BY id"
            ).fetchall()
            self.assertEqual(len(rows), 3)
            self.assertIn("S1", rows[0]["name"])
            self.assertIn("S2", rows[1]["name"])
            self.assertIn("S3", rows[2]["name"])
            from app.routes import project_analysis
            _, baseline = project_analysis(1)
            _, s1 = project_analysis(1, rows[0]["id"])
            _, s2 = project_analysis(1, rows[1]["id"])
            _, s3 = project_analysis(1, rows[2]["id"])
            self.assertEqual(baseline["duration"], 30)
            self.assertEqual(s1["duration"], 30)
            self.assertEqual(s1["timings"]["L"]["slack"], 1)
            self.assertEqual(s2["duration"], 33)
            self.assertEqual(s3["duration"], 28)
            self.assertEqual(len(s3["critical_paths"]), 4)
        detail = self.client.get("/projects/1/scenarios/1")
        self.assertIn(b"Probabilitas PERT skenario", detail.data)
        self.assertIn(b"TE SKENARIO", detail.data)
        pert = self.client.get("/projects/1/pert?scenario=2&target=34")
        self.assertIn(b"S2", pert.data)
        self.assertIn(b"Kembali ke baseline", pert.data)
        self.client.post(
            "/projects/1/scenarios/seed-reference",
            data={"_csrf_token": token},
        )
        with self.app.app_context():
            from app.db import get_db
            self.assertEqual(
                get_db().execute("SELECT COUNT(*) FROM scenarios WHERE project_id=1").fetchone()[0],
                3,
            )

    def test_scenario_pert_recalculates_when_estimates_change(self):
        token = self.token()
        self.client.post("/projects/1/scenarios/new", data={
            "_csrf_token": token, "name": "Uji a m b",
        })
        with self.app.app_context():
            from app.db import get_db
            scenario_id = get_db().execute(
                "SELECT id FROM scenarios WHERE project_id=1 ORDER BY id DESC LIMIT 1"
            ).fetchone()["id"]
            rows = get_db().execute(
                "SELECT * FROM activities WHERE project_id=1 ORDER BY sort_order"
            ).fetchall()
        form = {"_csrf_token": token}
        for row in rows:
            changed = row["activity_code"] == "K"
            form[f"cpm_{row['id']}"] = "8" if changed else str(row["cpm_duration"])
            form[f"a_{row['id']}"] = "10" if changed else str(row["optimistic_a"])
            form[f"m_{row['id']}"] = "10" if changed else str(row["most_likely_m"])
            form[f"b_{row['id']}"] = "10" if changed else str(row["pessimistic_b"])
        response = self.client.post(
            f"/projects/1/scenarios/{scenario_id}", data=form, follow_redirects=True
        )
        self.assertIn(b"Probabilitas PERT skenario", response.data)
        self.assertIn(b"36.167", response.data)
        baseline = self.client.get("/projects/1/pert")
        self.assertIn(b"31.333", baseline.data)
        self.assertNotIn(b"36.167", baseline.data)
        scenario_pert = self.client.get(f"/projects/1/pert?scenario={scenario_id}&target=34")
        self.assertIn(b"36.167", scenario_pert.data)
        self.assertIn(b"Uji a m b", scenario_pert.data)

    def test_scenario_detail_shows_es_ef_ls_lf_schedule(self):
        token = self.token()
        self.client.post("/projects/1/scenarios/new", data={
            "_csrf_token": token, "name": "Uji LS LF",
        })
        with self.app.app_context():
            from app.db import get_db
            scenario_id = get_db().execute(
                "SELECT id FROM scenarios WHERE project_id=1 ORDER BY id DESC LIMIT 1"
            ).fetchone()["id"]
        page = self.client.get(f"/projects/1/scenarios/{scenario_id}")
        self.assertEqual(page.status_code, 200)
        for text in (b"Baseline ES", b"Skenario ES", b"LS", b"LF",
                     b"schedule-sub"):
            self.assertIn(text, page.data)

    def test_gantt_schedule_table_and_csv_export(self):
        page = self.client.get("/projects/1/gantt")
        for text in ("Tabel jadwal", "Predecessor", "Ekspor CSV", "Ekspor Excel",
                     "Cetak / PDF", "LS", "LF", "Slack", "Status"):
            self.assertIn(text.encode(), page.data)
        baseline = self.client.get("/projects/1/gantt/export.csv")
        self.assertEqual(baseline.status_code, 200)
        self.assertTrue(baseline.data.startswith(b"\xef\xbb\xbf"))
        self.assertIn("gantt-proyek-1-baseline.csv", baseline.headers["Content-Disposition"])
        text = baseline.data.decode("utf-8-sig")
        self.assertIn("Basis durasi", text)
        self.assertIn("Target global", text)
        self.assertIn("No,ID,Aktivitas,Predecessor,Durasi,ES,EF,LS,LF,Slack,Status", text)
        header = "No,ID,Aktivitas,Predecessor,Durasi,ES,EF,LS,LF,Slack,Status"
        rows = text.splitlines()[text.splitlines().index(header) + 1:]
        self.assertEqual(len([row for row in rows if row.strip()]), 19)
        token = self.token()
        self.client.post("/projects/1/scenarios/seed-reference", data={"_csrf_token": token})
        scenario_csv = self.client.get("/projects/1/gantt/export.csv?scenario=1")
        self.assertIn("skenario-1", scenario_csv.headers["Content-Disposition"])
        scenario_text = scenario_csv.data.decode("utf-8-sig")
        self.assertIn("Selesai CPM skenario", scenario_text)
        scenario_rows = scenario_text.splitlines()[
            scenario_text.splitlines().index(header) + 1:
        ]
        self.assertEqual(len([row for row in scenario_rows if row.strip()]), 19)

    def test_report_sections_and_csv_export(self):
        page = self.client.get("/projects/1/report")
        for text in ("Predecessor", "Kesimpulan dan rekomendasi", "Rekomendasi",
                     "Tanggal mulai", "Satuan", "TE proyek PERT", "Ekspor CSV",
                     "Ekspor Excel"):
            self.assertIn(text.encode(), page.data)
        exported = self.client.get("/projects/1/report/export.csv")
        self.assertTrue(exported.data.startswith(b"\xef\xbb\xbf"))
        text = exported.data.decode("utf-8-sig")
        for marker in ("LAPORAN HASIL PROYEK", "DAFTAR AKTIVITAS, CPM, DAN PERT",
                       "PERBANDINGAN JADWAL SKENARIO", "Jalur kritis PERT 1"):
            self.assertIn(marker, text)
        token = self.token()
        self.client.post("/projects/1/scenarios/seed-reference", data={"_csrf_token": token})
        page = self.client.get("/projects/1/report")
        self.assertIn(b"S1", page.data)
        self.assertIn(b"LS\xe2\x86\x92LF baseline", page.data)
        self.assertIn(b"LS\xe2\x86\x92LF skenario", page.data)
        exported = self.client.get("/projects/1/report/export.csv")
        self.assertIn("PERBANDINGAN AKTIVITAS", exported.data.decode("utf-8-sig"))

    def test_gantt_excel_export_is_valid_workbook(self):
        response = self.client.get("/projects/1/gantt/export.xlsx")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.content_type,
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        self.assertIn("gantt-proyek-1-baseline.xlsx",
                      response.headers["Content-Disposition"])
        archive = zipfile.ZipFile(io.BytesIO(response.data))
        self.assertIsNone(archive.testzip())
        for part in archive.namelist():
            if part.endswith((".xml", ".rels")):
                ElementTree.fromstring(archive.read(part))
        for part in ("[Content_Types].xml", "_rels/.rels", "xl/workbook.xml",
                     "xl/styles.xml", "xl/worksheets/sheet1.xml"):
            self.assertIn(part, archive.namelist())
        self.assertIn('name="Jadwal"',
                      archive.read("xl/workbook.xml").decode())
        sheet = archive.read("xl/worksheets/sheet1.xml").decode()
        for text in ("Aktivitas", "Predecessor", "Kritis", "Nonkritis"):
            self.assertIn(text, sheet)
        token = self.token()
        self.client.post("/projects/1/scenarios/seed-reference",
                         data={"_csrf_token": token})
        scenario = self.client.get("/projects/1/gantt/export.xlsx?scenario=1")
        self.assertEqual(scenario.status_code, 200)
        self.assertIn("skenario-1", scenario.headers["Content-Disposition"])

    def test_report_excel_export_has_multiple_sheets(self):
        response = self.client.get("/projects/1/report/export.xlsx")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.content_type,
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        self.assertIn("laporan-proyek-1.xlsx",
                      response.headers["Content-Disposition"])
        archive = zipfile.ZipFile(io.BytesIO(response.data))
        self.assertIsNone(archive.testzip())
        for part in archive.namelist():
            if part.endswith((".xml", ".rels")):
                ElementTree.fromstring(archive.read(part))
        workbook = archive.read("xl/workbook.xml").decode()
        for name in ("Ringkasan", "Aktivitas", "Skenario"):
            self.assertIn(f'name="{name}"', workbook)
        self.assertIn("TE proyek PERT",
                      archive.read("xl/worksheets/sheet1.xml").decode())
        self.assertIn("Varians",
                      archive.read("xl/worksheets/sheet2.xml").decode())
        token = self.token()
        self.client.post("/projects/1/scenarios/seed-reference",
                         data={"_csrf_token": token})
        with_scenarios = self.client.get("/projects/1/report/export.xlsx")
        archive = zipfile.ZipFile(io.BytesIO(with_scenarios.data))
        workbook = archive.read("xl/workbook.xml").decode()
        self.assertIn('name="Skenario 1"', workbook)
        self.assertIn("xl/worksheets/sheet6.xml", archive.namelist())

    def test_report_highlights_scenario_impact_and_critical_changes(self):
        token = self.token()
        self.client.post("/projects/1/scenarios/seed-reference", data={"_csrf_token": token})
        page = self.client.get("/projects/1/report")
        for text in ("perubahan slack terbesar", "Menjadi kritis",
                     "Skenario yang mengubah susunan jalur kritis", "S3"):
            self.assertIn(text.encode(), page.data)

    def test_pert_page_shows_cpm_vs_pert_comparison(self):
        page = self.client.get("/projects/1/pert")
        for text in ("Perbandingan jalur kritis CPM vs PERT", "Jalur sama",
                     "TE PROYEK (PERT)", "SELISIH TE"):
            self.assertIn(text.encode(), page.data)

    def _create_project_with_edges(self, name, edges, codes="ABCDEFGHIJKLMNOPQRSTU", baselines=None):
        """Insert a project whose activities match the given FS edge set."""
        baselines = baselines or {}
        with self.app.app_context():
            from app.db import get_db
            database = get_db()
            cursor = database.execute(
                "INSERT INTO projects(name, description, case_study, time_unit) "
                "VALUES (?, '', 'Uji dataset', 'hari')",
                (name,),
            )
            project_id = cursor.lastrowid
            activity_ids = {}
            for order, code in enumerate(codes, start=1):
                cpm, a, m, b = baselines.get(code, (1, 1, 1, 2))
                inserted = database.execute(
                    "INSERT INTO activities(project_id, activity_code, name, "
                    "cpm_duration, optimistic_a, most_likely_m, pessimistic_b, sort_order) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (project_id, code, f"Aktivitas {code}", cpm, a, m, b, order),
                )
                activity_ids[code] = inserted.lastrowid
            for predecessor, activity in edges:
                database.execute(
                    "INSERT INTO activity_dependencies(project_id, activity_id, predecessor_id) "
                    "VALUES (?, ?, ?)",
                    (project_id, activity_ids[activity], activity_ids[predecessor]),
                )
            database.commit()
            return project_id

    def test_21_activity_dataset_uses_bmc_presets(self):
        edges = {
            ("A", "B"), ("A", "C"), ("A", "D"), ("A", "E"),
            ("C", "F"), ("D", "F"), ("B", "G"), ("F", "H"), ("G", "H"),
            ("H", "I"), ("E", "J"), ("H", "J"), ("I", "K"), ("J", "K"),
            ("A", "L"), ("K", "M"), ("L", "M"), ("L", "N"), ("N", "O"),
            ("M", "P"), ("P", "Q"), ("K", "R"), ("O", "R"), ("Q", "S"),
            ("R", "S"), ("S", "T"), ("T", "U"),
        }
        project_id = self._create_project_with_edges(
            "Pompa surya 21", edges,
            baselines={
                "B": (2, 1, 2, 4),
                "M": (6, 4, 6, 9),
                "C": (2, 1, 2, 3),
            },
        )
        page = self.client.get(f"/projects/{project_id}/scenarios/new")
        self.assertIn(b"Dataset dikenali", page.data)
        self.assertIn("S1 · Nonkritis: B 2→4".encode(), page.data)
        token = self.token()
        response = self.client.post(
            f"/projects/{project_id}/scenarios/seed-reference",
            data={"_csrf_token": token}, follow_redirects=True,
        )
        self.assertIn("3 skenario preset dibuat".encode(), response.data)
        with self.app.app_context():
            from app.db import get_db
            rows = get_db().execute(
                "SELECT s.name, a.activity_code, o.cpm_duration_override, "
                "o.a_override, o.m_override, o.b_override "
                "FROM scenarios s JOIN scenario_activity_durations o ON o.scenario_id=s.id "
                "JOIN activities a ON a.id=o.activity_id WHERE s.project_id=? ORDER BY s.id",
                (project_id,),
            ).fetchall()
            self.assertEqual([row["activity_code"] for row in rows], ["B", "M", "C"])
            self.assertEqual(rows[0]["cpm_duration_override"], 4)
            self.assertEqual(rows[1]["cpm_duration_override"], 8)
            self.assertEqual(
                (rows[1]["a_override"], rows[1]["m_override"], rows[1]["b_override"]),
                (5, 8, 11),
            )
            self.assertEqual(
                (rows[2]["cpm_duration_override"], rows[2]["a_override"],
                 rows[2]["m_override"], rows[2]["b_override"]),
                (1, None, 1, 2),
            )
            baseline_b = get_db().execute(
                "SELECT cpm_duration FROM activities WHERE project_id=? AND activity_code='B'",
                (project_id,),
            ).fetchone()[0]
            self.assertEqual(baseline_b, 2)

    def test_scenario_new_one_page_creation_with_overrides(self):
        token = self.token()
        with self.app.app_context():
            from app.db import get_db
            rows = get_db().execute(
                "SELECT * FROM activities WHERE project_id=1 ORDER BY sort_order"
            ).fetchall()
        target_row = next(row for row in rows if row["activity_code"] == "L")
        new_duration = target_row["cpm_duration"] + 1
        form = {
            "_csrf_token": token,
            "name": "Skenario satu halaman",
            "description": "Uji pembuatan skenario dan override dalam satu form.",
            "target": "34",
        }
        for row in rows:
            changed = row["id"] == target_row["id"]
            form[f"cpm_{row['id']}"] = str(new_duration if changed else row["cpm_duration"])
            form[f"a_{row['id']}"] = str(row["optimistic_a"])
            form[f"m_{row['id']}"] = str(row["most_likely_m"])
            form[f"b_{row['id']}"] = str(row["pessimistic_b"])
        response = self.client.post(
            "/projects/1/scenarios/new", data=form, follow_redirects=True
        )
        self.assertEqual(response.status_code, 200)
        for text in ("Ringkasan perubahan", "Probabilitas PERT skenario",
                     "Alur simulasi skenario", "Skenario satu halaman"):
            self.assertIn(text.encode(), response.data)
        with self.app.app_context():
            from app.db import get_db
            scenario_id = get_db().execute(
                "SELECT id FROM scenarios WHERE project_id=1 ORDER BY id DESC LIMIT 1"
            ).fetchone()["id"]
            override = get_db().execute(
                "SELECT cpm_duration_override FROM scenario_activity_durations "
                "WHERE scenario_id=? AND activity_id=?",
                (scenario_id, target_row["id"]),
            ).fetchone()
            self.assertEqual(override["cpm_duration_override"], new_duration)
            baseline = get_db().execute(
                "SELECT cpm_duration FROM activities WHERE id=?", (target_row["id"],)
            ).fetchone()["cpm_duration"]
            self.assertEqual(baseline, target_row["cpm_duration"])

    def test_unknown_dataset_does_not_apply_presets(self):
        edges = {
            ("A", "B"), ("A", "C"), ("A", "D"), ("A", "E"),
            ("C", "F"), ("D", "F"), ("B", "G"), ("F", "H"), ("G", "H"),
            ("H", "I"), ("E", "J"), ("H", "J"), ("I", "K"), ("J", "K"),
            ("A", "L"), ("K", "M"), ("L", "M"), ("L", "N"), ("N", "O"),
            ("M", "P"), ("P", "Q"), ("K", "R"), ("O", "R"), ("Q", "S"),
            ("R", "S"), ("S", "T"),
        }
        project_id = self._create_project_with_edges("Dataset tidak dikenal", edges)
        page = self.client.get(f"/projects/{project_id}/scenarios/new")
        self.assertIn(b"Preset tidak diterapkan otomatis", page.data)
        token = self.token()
        response = self.client.post(
            f"/projects/{project_id}/scenarios/seed-reference",
            data={"_csrf_token": token}, follow_redirects=True,
        )
        self.assertIn(b"tidak dikenali", response.data)
        self.assertIn("Preset tidak dibuat".encode(), response.data)
        with self.app.app_context():
            from app.db import get_db
            count = get_db().execute(
                "SELECT COUNT(*) FROM scenarios WHERE project_id=?", (project_id,)
            ).fetchone()[0]
            self.assertEqual(count, 0)

    def test_bootstrap_assets_are_local_and_serve_expected_version(self):
        page = self.client.get("/projects/1")
        self.assertNotIn(b"cdn.jsdelivr.net", page.data)
        self.assertIn(b"/static/vendor/bootstrap/bootstrap.min.css", page.data)
        self.assertIn(b"/static/vendor/bootstrap/bootstrap.bundle.min.js", page.data)
        with self.client.get("/static/vendor/bootstrap/bootstrap.min.css") as css:
            self.assertEqual(css.status_code, 200)
            self.assertIn(b"Bootstrap  v5.3.3", css.data[:300])
        with self.client.get("/static/vendor/bootstrap/bootstrap.bundle.min.js") as js:
            self.assertEqual(js.status_code, 200)
            self.assertIn(b"Bootstrap v5.3.3", js.data[:300])
        with self.client.get("/static/vendor/bootstrap/LICENSE") as license_file:
            self.assertEqual(license_file.status_code, 200)
            self.assertIn(b"MIT License", license_file.data)

if __name__ == "__main__":
    unittest.main()
