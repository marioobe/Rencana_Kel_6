# Bukti Pengujian

Tanggal pengujian: 26 November 2026 · pembaruan integritas CPM/PERT 2 Desember 2026
Aplikasi: Rencana — Project Scheduling Studio
Lingkungan: Python 3.12, Flask, SQLite, Bootstrap 5.3.3 lokal, Microsoft Edge headless (CDP)

## 0. Pembaruan target hari kerja (2 Desember 2026)

- Suite `unittest` terbaru: **88 tests, OK**.
- Migrasi aditif `projects.duration_basis` berhasil; Proyek #5 menjadi `hari_kerja`.
- Golden case Proyek #5: target 40 hari kerja; CPM 37; TE 37,833333; varians 2,472222; SD 1,572330; peluang target 91,59%; selesai CPM 2027-01-21.
- Target 40 hari kalender (2027-01-11) hanya memuat 29 hari kerja; tidak sebanding dengan CPM 37 hari kerja.
- Ekspor CSV/XLSX memuat basis durasi, target global, tanggal selesai CPM baseline/skenario, margin CPM/PERT, dan Delta LS/LF pada perbandingan skenario.
- Tanggal selesai skenario terverifikasi: S1 2027-01-21, S2 2027-01-26, S3 2027-01-20; baseline 2027-01-21.
- Gantt CSV/XLSX memuat basis durasi, target global, dan tanggal selesai baseline/skenario.
- Durasi setiap jalur kritis dihitung dari durasi aktivitas pada jalur tersebut dan diverifikasi sama dengan durasi total proyek; badge verifikasi tampil di halaman CPM, Jaringan, dashboard, detail skenario, dan laporan.
- Cetak/PDF Proyek #5: laporan 10 halaman, Gantt 2?3 halaman, tidak ada halaman kosong, tidak ada piksel batang yang menyentuh tepi halaman, dan seluruh 15 judul bagian laporan terdeteksi (termasuk kalender, AON, Gantt LS–LF, lampiran skenario, dan konsistensi).
- Backup sebelum perubahan: `C:\Users\ACER\AppData\Local\Temp\opencode\backup_p5_workday_20261202-135731`.

## 1. Pengujian otomatis

Perintah:

```powershell
python -B -m unittest discover -s tests -v
```

Hasil:

```text
Ran 88 tests
OK
```

Cakupan utama:

| Kelompok | Bukti |
|---|---|
| CRUD proyek dan aktivitas | `test_project_create_read_update_delete`, `test_activity_crud_and_cycle_validation`, `test_activity_successful_update_and_invalid_inputs` |
| CRUD dan manajemen skenario | `test_scenario_index_shows_duplicate_and_supports_edit_delete`, `test_scenario_list_consistent_all_pages` |
| Validasi predecessor, siklus, durasi, PERT | test validasi graf dan form |
| Tanggal proyek dan satuan waktu | `test_project_schedule_fields_save_and_render`, `test_invalid_project_date_window_is_rejected` |
| CPM dan seluruh jalur kritis | `test_forward_backward_pass_and_baseline_slack`, `test_all_critical_paths`, `test_critical_path_durations_match_project_duration`, `test_cpm_and_network_pages_verify_path_duration` |
| PERT dan probabilitas | `test_baseline_pert_and_probability`, `test_activity_estimate` |
| Jalur kritis PERT berbasis TE | `test_pert_critical_path_is_recomputed_from_expected_time` |
| Perbandingan CPM vs PERT | panel UI dan test jalur berbeda |
| Gantt dan ekspor CSV | `test_gantt_schedule_table_and_csv_export` |
| Ekspor Excel Gantt | `test_gantt_excel_export_is_valid_workbook` |
| Ekspor Excel laporan multi-sheet | `test_report_excel_export_has_multiple_sheets` |
| PERT sadar-skenario | `test_scenario_pert_recalculates_when_estimates_change` |
| Jadwal ES/EF/LS/LF detail skenario | `test_scenario_detail_shows_es_ef_ls_lf_schedule` |
| Tiga skenario acuan (19 aktivitas) | `test_reference_scenario_seed_and_scenario_pert_pages` |
| Preset dataset 21 aktivitas (B/M/C) | `test_21_activity_dataset_uses_bmc_presets` |
| Penolakan preset dataset tak dikenal | `test_unknown_dataset_does_not_apply_presets` |
| Pembuatan skenario satu halaman | `test_scenario_new_one_page_creation_with_overrides` |
| Laporan dan ekspor CSV | `test_report_sections_and_csv_export` |
| Menu dan aksesibilitas | `test_network_page_and_menu_accessibility` |
| Tata letak berlapis diagram AON | `test_horizontal_layout_orders_levels_left_to_right`, `test_edges_are_clipped_outside_node_circles` |
| Aset lokal dan CSRF | `test_bootstrap_assets_are_local_and_serve_expected_version`, `test_csrf_rejects_post_without_token` |
| Snapshot skenario dan imutabilitas baseline | `test_snapshot_freezes_effective_values`, `test_baseline_immutability` |
| Migrasi snapshot idempoten dan rollback | `test_backfill_idempotent`, `test_migration_rolls_back_on_failure` |
| Deduplikasi hanya di lapisan tampilan | `test_scenario_list_consistent_all_pages`, `test_same_name_different_values_not_deduplicated`, `test_identical_name_and_values_is_deduplicated` |
| Redirect ID skenario duplikat | `test_duplicate_direct_link_redirects_to_canonical` |
| Peluang per jalur kritis, tanpa agregasi | `test_multi_path_probabilities_per_path`, `test_path_probabilities_are_not_aggregated` |
| Delta LS/LF pada perbandingan | `test_compare_results_includes_ls_lf_delta` |
| Gantt berdampingan dan laporan 15 bagian | `test_gantt_page_renders_baseline_and_scenario`, `test_report_sections_cover_manual_workbook`, `test_report_exports_follow_selected_scenario` |
| Angka acuan UAT tidak berubah | `test_cpm_regression_known_dataset`, `test_pert_baseline_unchanged`, `test_uat_numbers_unchanged` |

## 2. Validasi baseline terhadap perhitungan manual

> **ARSIP HISTORIS - dataset 19 aktivitas.** Bagian 2, 2.1, dan 2.2 dipertahankan sebagai bukti pengujian dataset lama; bukan baseline Proyek #5. Acuan resmi: `docs/PROYEK_5_TARGET_HARI_KERJA.md`.

| Uraian | Manual/acuan | Aplikasi | Status |
|---|---:|---:|---|
| Jumlah aktivitas | 19 | 19 | Sesuai |
| Jumlah dependensi | 24 | 24 | Sesuai |
| Durasi CPM | 30 | 30 | Sesuai |
| Jumlah jalur kritis | 2 | 2 | Sesuai |
| TE proyek | 31,333 | 31,333 | Sesuai |
| Varians jalur | 2,667 | 2,667 | Sesuai |
| SD jalur | 1,633 | 1,633 | Sesuai |
| P(T ≤ 34) | 94,88% | 94,88% | Sesuai |

Jalur kritis baseline:

1. A-C-E-G-H-J-K-M-O-Q-R-S
2. A-C-E-G-I-J-K-M-O-Q-R-S

Contoh substitusi manual baseline yang diperiksa otomatis:

- `ES(G) = max(EF(E)=7, EF(F)=6) = 7`
- `LF(K) = min(LS(M)=19, LS(P)=22) = 19`
- `TE(A) = (1 + 4×2 + 3) / 6 = 2`
- `Var(A) = ((3 − 1) / 6)² = 0,111`

### 2.1 Verifikasi dataset manual baru (ARSIP 21 aktivitas)

Dataset baru pada `docs/PERHITUNGAN_MANUAL_POMPA_SURYA_CPM_PERT.md` (21 aktivitas, 27 dependensi) juga diuji pada salinan database sementara. Hasil aplikasi sama dengan perhitungan manual:

| Uraian | Manual | Aplikasi | Status |
|---|---:|---:|---|
| Jumlah aktivitas | 21 | 21 | Sesuai |
| Jumlah dependensi | 27 | 27 | Sesuai |
| Durasi CPM | 31 | 31 | Sesuai |
| Aktivitas kritis | 13 | 13 | Sesuai |
| Jalur kritis | 2 | 2 | Sesuai |
| TE PERT | 32,333 | 32,333 | Sesuai |
| Varians jalur | 2,667 | 2,667 | Sesuai |
| SD jalur | 1,633 | 1,633 | Sesuai |
| P(T ≤ 34) | 84,63% | 84,63% | Sesuai |

Halaman proyek, CPM, PERT, Gantt, dan jaringan dataset tersebut merespons HTTP 200. Database utama tidak diubah.

Contoh substitusi manual dataset baru:

- `ES(F) = max(EF(C)=4, EF(D)=3) = 4`
- `LF(K) = min(LS(M)=14, LS(R)=23) = 14`
- `TE(M) = (4 + 4×6 + 9) / 6 = 6,167`
- `Var(M) = ((9 − 4) / 6)² = 0,694`

### 2.2 Verifikasi tiga skenario (ARSIP dataset 21 aktivitas)

Tiga skenario pada `docs/SKENARIO_ANALISIS_POMPA_SURYA.md` juga diuji pada salinan database sementara. Hasil aplikasi sama dengan perhitungan manual:

| Skenario | Durasi CPM | Aktivitas kritis | Jalur kritis | TE PERT | SD | P(T ≤ 34) |
|---|---:|---:|---:|---:|---:|---:|
| Baseline | 31 | 13 | 2 | 32,333 | 1,633 | 84,63% |
| S1: B 2→4 | 32 | 13 | 2 | 32,333 | 1,633 | 84,63% |
| S2: M 6→8 | 33 | 13 | 2 | 34,167 | 1,724 | 46,15% |
| S3: C 2→1 | 30 | 16 | 6 | 31,500 | 1,675 | 93,22% |

Catatan: pada S3, jalur C–F/D–F memiliki varians lebih kecil sehingga peluangnya 94,01%; aplikasi memilih jalur B–G dengan peluang 93,22%.

Halaman detail skenario, Gantt, dan PERT untuk ketiga skenario merespons HTTP 200; tidak ada horizontal overflow halaman maupun error JavaScript pada viewport 1920, 1366, 768, dan 390 px.

Screenshot bukti: `screenshots/skenario-pompa-surya/` (13 berkas).

## 3. Validasi database

> **ARSIP HISTORIS - bagian 3-7** mendokumentasikan pengujian proyek #1, #2, dan #4 sebelum Proyek #5. Jangan memakai angka di bagian ini sebagai baseline Proyek #5.

Database proyek utama dibandingkan dengan backup pra-redesign:

- Proyek baseline (ID 1): 19 aktivitas, 24 dependensi, data aktivitas/dependensi identik.
- Kolom baru `start_date` dan `target_date` ditambahkan secara aditif; tidak menghapus data lama.
- Database pengguna juga berisi proyek lain (ID 2) dan skenario milik pengguna; data tersebut **tidak diubah** oleh pengujian.
- Pengujian dan screenshot memakai salinan database sementara di folder temp, sehingga tidak menulis skenario preview ke database utama.

## 4. Smoke test HTTP

Semua halaman utama diuji melalui Flask test client dan browser:

| Rute | Status |
|---|---|
| `/` dan `/projects` | 200 |
| `/projects/new` | 200 |
| `/projects/1` | 200 |
| `/projects/1/edit` | 200 |
| `/projects/1/activities` | 200 |
| `/projects/1/cpm` | 200 |
| `/projects/1/network` | 200 |
| `/projects/1/pert` | 200 |
| `/projects/1/pert?scenario=...` | 200 |
| `/projects/1/gantt` | 200 |
| `/projects/1/gantt?scenario=...` | 200 |
| `/projects/1/gantt/export.csv` | 200, `text/csv`, BOM UTF-8 |
| `/projects/1/gantt/export.xlsx` | 200, `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`, ZIP/OOXML valid |
| `/projects/1/scenarios/new` | 200 |
| `/projects/1/scenarios/<id>` | 200 |
| `/projects/1/report` | 200 |
| `/projects/1/report/export.csv` | 200, `text/csv`, BOM UTF-8 |
| `/projects/1/report/export.xlsx` | 200, multi-sheet (Ringkasan, Aktivitas, Skenario, detail per skenario) |

## 5. Pengujian browser dan responsif

Metode: Microsoft Edge headless + Chrome DevTools Protocol, viewport 1920×1200, 1366×900, 768×1024, dan 390×844.

Hasil:

- Matriks 10 rute × 4 viewport = 40 navigasi.
- Tidak ada horizontal overflow halaman: `document.documentElement.scrollWidth == clientWidth` pada seluruh rute/viewport yang diuji.
- Tidak ada error JavaScript/runtime pada halaman yang diuji.
- Tidak ada HTTP 4xx/5xx pada halaman yang diuji.
- Drawer mobile dapat dibuka.
- Dialog konfirmasi Bootstrap tampil saat tombol **Buat ketiga preset sekaligus** ditekan.
- Filter Gantt “Kritis saja” menampilkan 13 baris.
- Perubahan target PERT memicu auto-submit ke `?path=0&target=35`.
- Kurva distribusi PERT tampil dan penanda target terlihat pada viewport mobile.

Screenshot final redesign: `screenshots/redesign-2026-11-28/viewport/` (39 berkas) dan `screenshots/redesign-2026-11-28/` (lima PDF cetak serta drawer mobile). Cakupan: dashboard 1920/1366/768/390, daftar proyek, aktivitas, CPM, jaringan (node lingkaran, layout berlapis, plus tampilan penuh 2400 px), PERT baseline/skenario, Gantt baseline/skenario, form/detail skenario, form proyek, laporan desktop/mobile, drawer mobile, dan PDF laporan/Gantt/jaringan/CPM/detail skenario berlatar putih.
Screenshot tiga skenario dataset baru: `screenshots/skenario-pompa-surya/` (13 berkas), mencakup baseline CPM/PERT/Gantt, detail/Gantt/PERT S1–S3, dan laporan perbandingan.

## 6. Catatan keterbatasan pengujian

- Pengujian visual dilakukan dengan Edge headless dan screenshot, bukan interaksi manual pada semua browser.
- PDF dihasilkan melalui dialog cetak browser, sehingga kualitas akhir bergantung pada pengaturan printer/PDF pengguna.
- Probabilitas PERT dihitung per jalur kritis; nilai antarjalur tidak dijumlahkan, dirata-ratakan, atau digabung menjadi probabilitas jaringan penuh.

## 7. Pembaruan integritas CPM/PERT (2 Desember 2026)

> **ARSIP HISTORIS - proyek #4.** Bagian ini mendokumentasikan UAT proyek #4 (CPM 17, TE 17,333, peluang 76,02%), bukan Proyek #5.

Perubahan aditif pada snapshot skenario, deduplikasi tampilan, dan peluang per jalur kritis diuji ulang pada database UAT proyek #4.

| Pemeriksaan | Perintah | Hasil |
|---|---|---|
| Suite lengkap (unittest) | `python -B -m unittest discover -s tests` | `Ran 88 tests ... OK` |
| Suite lengkap (pytest) | `python -B -m pytest tests -q` | tidak dijalankan pada audit ini; pytest tidak tersedia di environment |
| Verifikasi halaman + ekspor pada salinan DB | `python -B tools/verify_pages.py --project 5` | seluruh pemeriksaan LULUS |
| PDF Gantt + laporan (Edge headless) | `python -m pip install -r requirements-tools.txt` lalu `python -B tools/render_pdfs.py --project 5 --scenario <id>` | baseline 2 + 10 halaman; S1/S2/S3 3 + 10 halaman; tanpa halaman kosong/batang terpotong; 15 bagian laporan; PDF S1 2027-01-21, S2 2027-01-26, S3 2027-01-20 |


Database utama:

- Backup terverifikasi: `instance/project_scheduler.backup-snapshot-20261202-122500.sqlite` (49.152 byte, `integrity_check=ok`, 0 pelanggaran FK, checksum per tabel sama dengan sumber).
- Migrasi berjalan dalam satu transaksi `BEGIN IMMEDIATE`; penanda `app_meta.scenario_snapshots_migrated = 2026-12-02 04:25:06`.
- 113 baris `scenario_activity_snapshots` untuk 8 skenario; 66 aktivitas, 85 dependensi, dan 92 baris override lama tidak berubah.
- `PRAGMA integrity_check = ok`, `PRAGMA foreign_key_check` = 0 baris.

Angka acuan proyek #4 tetap: CPM 17, jalur A-B-E-G-H, TE 17,333, varians 0,889, SD 0,943, Z 0,707, peluang 76,02%.

Bukti visual: `screenshots/gantt-skenario-9.pdf` dan `screenshots/laporan-skenario-9.pdf` telah dipulihkan pada 2 Desember 2026 melalui tool aman (validasi HTTP 200 + isi halaman sebelum promosi).

## 8. Manual Excel CPM/PERT (4 Desember 2026)

- Workbook: `docs/Manual_CPM_PERT_Proyek_5.xlsx` (11 sheet, 3 blok skenario, gambar AON, 4 chart Gantt).
- Data mentah hanya di `DATA AKTIVITAS`; CPM/PERT/Gantt/AON memakai formula dan referensi sel.
- `python -B tools/verify_manual_excel.py --file docs/Manual_CPM_PERT_Proyek_5.xlsx --project 5 --database <salinan DB dengan S1/S2/S3>` membuka workbook dengan Excel, memaksa `CalculateFull`, dan membandingkan 71 sel.
- Hasil: baseline **LULUS**, S1 **LULUS**, S2 **LULUS**, S3 **LULUS**; toleransi `1e-9`.
- Angka kunci: CPM 37; 9 aktivitas kritis; TE 37,833333; varians 2,472222; SD 1,572330; peluang 91,59%; selesai 2027-01-21; S1/S2/S3 = 2027-01-21/2027-01-26/2027-01-20.
- Sheet `VALIDASI` berisi `SEMUA COCOK`; seluruh formula CPM/PERT/Gantt/AON bebas error `#NAME?`/`#VALUE!`.
- Ekspor dinamis: `/projects/5/manual/export.xlsx` dan `?scenario=<id>`.

## 9. Laporan web 15 bagian (9 Desember 2026)

- Laporan web kini memuat: identitas, aktivitas, CPM, jalur kritis, PERT, probabilitas, **kalender/target**, **Gantt ES–EF**, **Gantt LS–LF**, **diagram AON**, simulasi, perbandingan, **lampiran CPM+AON semua skenario**, **konsistensi**, kesimpulan.
- Baseline dan skenario terpilih ditampilkan terpisah; bagian 02?06 selalu baseline.
- PDF baseline/S1/S2/S3: **10 halaman** masing-masing; tanpa halaman kosong.
- AON memakai layout kompak agar terbaca saat cetak; node/panah kritis tetap merah.
- `tools/verify_pages.py --project 5` dan varian skenario: **SEMUA PEMERIKSAAN LULUS**.
- Unit test: **88 tests, OK**.

## 10. Manajemen skenario (9 Desember 2026)

- Halaman **Daftar skenario** menampilkan semua baris `scenarios`, termasuk duplikat.
- Duplikat diberi badge `Duplikat #<id>`; tidak lagi disembunyikan dari dashboard.
- Detail skenario duplikat dapat dibuka langsung tanpa redirect ke skenario lama.
- Nama dan catatan skenario dapat diedit; durasi/a/m/b tetap dapat diedit; hapus tersedia di daftar dan detail.
- Baseline tetap 12 aktivitas/15 dependensi; penghapusan skenario tidak menyentuh baseline.
- Teks footer, brand subtitle, dan sidebar footer menjadi **Kelompok 6 TPS**.
- Unit test: **88 tests, OK**; audit viewport 1920/1366/768/390 tidak menemukan overflow halaman.

