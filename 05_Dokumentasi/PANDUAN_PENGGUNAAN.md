# Panduan Penggunaan — Rencana

Panduan ini menjelaskan alur penggunaan aplikasi dari input proyek sampai ekspor laporan.

## 1. Menjalankan aplikasi

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python run.py
```

Buka `http://127.0.0.1:5001`. Database SQLite dibuat otomatis di `instance/project_scheduler.sqlite` dan proyek contoh historis 19 aktivitas dimuat saat pertama kali dijalankan. Untuk database baru yang memerlukan golden case Proyek #5, jalankan `python -B tools/seed_project5.py --database instance/project_scheduler.sqlite`.

## 2. Manajemen proyek (Tahap 1)

1. Buka **Manajemen proyek**.
2. Klik **Proyek baru**.
3. Isi nama, deskripsi, kasus studi, **tanggal mulai**, **target penyelesaian**, **satuan waktu** (hari/minggu), dan **basis durasi** (hari kerja/hari kalender).
4. Simpan. Sistem memvalidasi tanggal; target tidak boleh sebelum tanggal mulai.
5. Dashboard menampilkan ID proyek, tanggal, satuan waktu, basis durasi, jumlah aktivitas, durasi CPM, TE PERT, jumlah aktivitas kritis/nonkritis, jalur kritis, perkiraan tanggal selesai CPM, dan peluang PERT.
6. Gunakan **Pengaturan proyek** untuk mengubah data proyek atau menghapus proyek.

Catatan: basis bawaan adalah **hari kerja Senin-Jumat**. Target dihitung inklusif; Proyek #5 (2026-12-02 sampai 2027-01-26) menghasilkan 40 hari kerja. Tidak ada fallback 34 hari. Jika tanggal belum diisi, halaman PERT hanya dapat memakai target sementara dan target itu tidak dipakai laporan. Libur nasional tidak dikecualikan pada simulasi ini.

## 3. Data aktivitas dan predecessor (Tahap 2)

1. Buka **Data aktivitas**.
2. Isi ID unik, nama, deskripsi opsional, durasi CPM, a, m, b, dan pilih satu atau beberapa predecessor.
3. Klik **Tambah aktivitas**.
4. Sistem menolak ID duplikat, predecessor tidak valid, self-dependency, siklus, durasi negatif, dan estimasi yang tidak memenuhi a ≤ m ≤ b.
5. Aktivitas tanpa predecessor adalah aktivitas awal; aktivitas tanpa successor adalah aktivitas akhir. Lebih dari satu awal/akhir diperbolehkan.
6. Gunakan **Ubah** atau **Hapus** pada tabel aktivitas. Penghapusan juga menghapus relasi terkait.

## 4. Analisis CPM (Tahap 3 dan 5)

1. Buka **Analisis CPM**.
2. Tinjau tabel ES, EF, LS, LF, slack, dan status.
3. Buka bagian **Uraian perhitungan manual CPM** untuk melihat substitusi forward pass, backward pass, dan slack per aktivitas.
4. Tinjau **Semua jalur kritis** beserta durasi total.
5. Buka **Jaringan proyek** untuk melihat graf AON dengan simpul lingkaran dalam tata letak berlapis kiri→kanan; simpul dan panah merah menandai jalur kritis.

## 5. Analisis PERT (Tahap 4)

1. Buka **Analisis PERT**.
2. Pilih jalur kritis PERT. Target mengikuti target global proyek; proyek tanpa tanggal dapat memakai target sementara.
3. Tinjau TE, varians, SD, Z, dan peluang.
4. Panel **Perbandingan jalur kritis CPM vs PERT** menunjukkan apakah jalur berubah ketika durasi diganti dengan TE.
5. Kurva normal menampilkan area P(T ≤ target).
6. Gunakan pemilih **Baseline / skenario** di kanan atas untuk menganalisis PERT skenario.

## 6. Gantt Chart (Tahap 6)

1. Buka **Gantt Chart**.
2. Pilih **Baseline** atau skenario pada pemilih jadwal.
3. Batang aktivitas mengikuti ES/EF; merah menandai aktivitas kritis.
4. Gunakan filter **Semua/Kritis/Nonkritis**.
5. Tinjau **Tabel jadwal** untuk nomor, ID, nama, predecessor, durasi, ES, EF, LS, LF, slack, dan status.
6. Klik **Ekspor CSV** untuk mengunduh jadwal baseline/skenario dalam format CSV, atau **Ekspor Excel** untuk berkas `.xlsx` terformat (header berwarna, border, freeze pane, AutoFilter, baris kritis disorot).
7. Klik **Cetak / PDF** lalu pilih **Save as PDF** pada dialog browser.

## 7. Simulasi (Tahap 7 dan 8)

### Membuat skenario manual

1. Buka **Simulasi skenario** → **Buat skenario**.
2. Isi nama dan catatan. Target mengikuti target global proyek; tidak ada target per skenario.
3. Setelah skenario dibuat, ubah durasi CPM dan/atau a/m/b pada tabel. Nilai yang berbeda dari baseline disimpan sebagai override.
4. Klik **Simpan & hitung ulang**.
5. Tinjau perbandingan durasi, ES/EF, LS/LF, slack, status kritis, jalur kritis, dan **Probabilitas PERT skenario**.
6. Buka **Gantt skenario** atau **Buka analisis PERT** untuk visualisasi terkait.
7. Buka **Daftar skenario** (menu **Simulasi skenario**) untuk melihat semua skenario, termasuk duplikat dengan badge **Duplikat**. Gunakan **Lihat**, **Edit** (nama/catatan atau durasi), dan **Hapus**.
8. Menghapus skenario tidak mengubah baseline; override dan snapshot skenario ikut terhapus.

### Membuat tiga preset skenario

Pada halaman **Simulasi skenario**, panel **Preset dataset** hanya menampilkan preset jika struktur proyek cocok persis dengan dataset acuan (jumlah aktivitas, kode, dan dependensi). Klik salah satu kartu preset untuk mengisi nama, catatan, dan nilai override, atau klik **Buat ketiga preset sekaligus**.

- **Dataset 21 aktivitas (A–U)** — S1 B 2→4; S2 M 6→8 dengan a/m/b 5/8/11; S3 C 2→1 dengan a/m/b 1/1/2.
- **Dataset 19 aktivitas (A–S)** — S1 L 3→4; S2 K 5→8; S3 M 4→2.

Baseline tidak berubah. Pembuatan massal bersifat idempoten: skenario dengan override setara tidak dibuat ulang. Dataset yang tidak dikenali tidak menerima preset otomatis dan menampilkan pesan; pengguna tetap dapat mengisi override secara manual.

## 8. Laporan (Tahap 9)

1. Buka **Laporan**.
2. Tinjau bagian:
   - tujuan, data proyek, dan asumsi;
   - daftar aktivitas dan predecessor;
   - hasil CPM dan jalur kritis;
   - Gantt baseline;
   - hasil PERT dan perbandingan CPM vs PERT;
   - simulasi dan perbandingan seluruh skenario;
   - kesimpulan dan rekomendasi;
   - keterbatasan.
3. Klik **Ekspor CSV** untuk mengunduh laporan multi-bagian (metadata, aktivitas/CPM/PERT, perbandingan skenario, dan perbandingan aktivitas per skenario), **Ekspor Excel** untuk berkas `.xlsx` dengan sheet **Ringkasan**, **Aktivitas**, **Skenario**, dan satu sheet detail per skenario, atau **Manual Excel** untuk workbook formula-driven (CPM, PERT, Gantt, AON, S1/S2/S3, validasi).
4. Bagian **07 Kalender dan target**, **08?09 Gantt ES?EF/LS?LF**, **10 Diagram AON**, **13 Lampiran rincian skenario**, dan **14 Konsistensi perhitungan** melengkapi laporan agar sepadan dengan workbook manual.
5. Klik **Cetak / Simpan PDF** untuk mencetak atau menyimpan laporan sebagai PDF.

## 9. Membandingkan dengan perhitungan manual

- **Manual Excel**: klik **Manual Excel** di halaman CPM atau Laporan. Workbook `docs/Manual_CPM_PERT_Proyek_5.xlsx` berisi formula CPM/PERT, kalender, jalur kritis, Gantt, diagram AON, tiga skenario, dan sheet **VALIDASI**.
- Halaman CPM menampilkan substitusi ES/EF/LS/LF/slack.
- Halaman PERT menampilkan substitusi TE/varians, agregasi jalur, Z, dan probabilitas.
- **Acuan resmi Proyek #5:** 12 aktivitas, 15 dependensi, CPM 37 hari kerja, TE 37,833333, varians 2,472222, SD 1,572330, target 40 hari kerja, P 91,59%, selesai CPM 2027-01-21. Rincian di `docs/PROYEK_5_TARGET_HARI_KERJA.md`.
- **ARSIP dataset 19 aktivitas:** CPM 30; dua jalur kritis; TE 31,333; varians 2,667; SD 1,633; P(≤ 34) 94,88%.
- **ARSIP dataset 21 aktivitas:** perhitungan manual tersedia di `docs/PERHITUNGAN_MANUAL_POMPA_SURYA_CPM_PERT.md`; CPM 31; TE 32,333; varians 2,667; SD 1,633; P(≤ 34) 84,63%.
- **ARSIP skenario 21 aktivitas:** `docs/SKENARIO_ANALISIS_POMPA_SURYA.md`.
- Untuk demo Proyek #5, gunakan `docs/NASKAH_DEMO_PROYEK_5.md`; dokumen 19/21 aktivitas tidak boleh disajikan sebagai hasil Proyek #5.

## 10. Pemecahan masalah

| Masalah | Penyelesaian |
|---|---|
| Port 5001 dipakai | Hentikan proses lain atau atur `$env:PORT` sebelum `python run.py`. |
| Halaman tidak memuat | Pastikan `python run.py` masih berjalan dan buka alamat yang benar. |
| Database baru tidak memuat Proyek #5 | Jalankan `python -B tools/seed_project5.py --database instance/project_scheduler.sqlite`. Seed historis 19 aktivitas tidak diganti. |
| Data ingin dikembalikan | Hentikan server, salin backup bertanggal ke `instance/project_scheduler.sqlite`, lalu jalankan `PRAGMA integrity_check`. Jangan mereset database live. |
| Ingin rollback tampilan | Backup pra-redesign: `backup_before_saas_redesign_2026-11-26/`; backup sebelum penyempurnaan spesifikasi: `backup_before_spec_completion_2026-11-26_*`. |
| Ekspor CSV terbuka tidak rapi di Excel | Gunakan tombol **Ekspor Excel** (`.xlsx` asli) atau buka CSV dengan BOM UTF-8 di Excel versi terbaru. |
| PDF tidak terbentuk otomatis | Gunakan **Cetak / Simpan PDF** dan pilih printer “Save as PDF”. |

## 11. Batasan

Probabilitas PERT adalah aproksimasi satu jalur kritis, bukan probabilitas jaringan penuh. Data adalah simulasi akademik, bukan jadwal aktual. Aplikasi tidak mengoptimalkan sumber daya atau biaya.
