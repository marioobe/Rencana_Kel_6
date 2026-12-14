# Naskah Narasi Video Demo

## Kelompok 6 TPS — Teknik Pemodelan dan Simulasi

**Durasi target:** 8–9 menit  
**Format:** 1920×1080, rekaman layar + narasi  
**Aplikasi:** https://marioobe.pythonanywhere.com  
**Login:** kata sandi kelompok (jangan ditampilkan saat rekaman)

---

## Pembagian peran

| Anggota | Bagian |
|---|---|
| **Beni** | Pembuka, login, dashboard, CPM, kesimpulan |
| **Maria** | Data aktivitas, PERT |
| **Mario** | AON, Gantt, skenario S1–S2 |
| **Simson** | Skenario S3, laporan, Excel, penutup |

---

# 1. Data acuan — jangan diubah

## Identitas proyek

- **Nama:** Analisis Perencanaan dan Penjadwalan Proyek Instalasi Pompa Air Tenaga Surya untuk Sistem Irigasi Lahan Pertanian di Wilayah Timor, NTT
- **Metode:** CPM, PERT, AON, Gantt Chart, simulasi skenario
- **Mulai:** 2 Desember 2026
- **Target:** 26 Januari 2027
- **Basis:** hari kerja Senin–Jumat
- **Target durasi:** 40 hari kerja
- **Jumlah aktivitas:** 12
- **Jumlah dependensi:** 15

## Tabel aktivitas

| Kode | Aktivitas | Predecessor | CPM | a | m | b |
|---|---|---|---:|---:|---:|---:|
| A | Survei lokasi | - | 3 | 2 | 3 | 4 |
| B | Analisis sumber air | A | 4 | 3 | 4 | 5 |
| C | Desain teknis sistem | B | 5 | 4 | 5 | 7 |
| D | Pengadaan peralatan | C | 8 | 6 | 8 | 11 |
| E | Persiapan lahan dan pondasi | C | 6 | 4 | 6 | 8 |
| F | Pembangunan tangki | E | 7 | 5 | 7 | 10 |
| G | Pemasangan panel surya | D, E | 4 | 3 | 4 | 6 |
| H | Pemasangan pompa dan controller | D, F | 3 | 2 | 3 | 5 |
| I | Instalasi jaringan perpipaan | F | 5 | 3 | 5 | 7 |
| J | Integrasi sistem kelistrikan | G, H | 3 | 2 | 3 | 5 |
| K | Pengujian dan commissioning | I, J | 4 | 3 | 4 | 6 |
| L | Serah terima proyek | K | 2 | 1 | 2 | 3 |

## Hasil CPM baseline

- **Durasi proyek:** 37 hari kerja
- **Jalur kritis:** A → B → C → E → F → H → J → K → L
- **Aktivitas kritis:** 9, yaitu A, B, C, E, F, H, J, K, L
- **Aktivitas nonkritis:** D, G, I
- **Slack:** D = 4 hari, G = 4 hari, I = 1 hari
- **Selesai:** 21 Januari 2027

| Kode | ES | EF | LS | LF | Slack | Status |
|---|---:|---:|---:|---:|---:|---|
| A | 0 | 3 | 0 | 3 | 0 | Kritis |
| B | 3 | 7 | 3 | 7 | 0 | Kritis |
| C | 7 | 12 | 7 | 12 | 0 | Kritis |
| D | 12 | 20 | 16 | 24 | 4 | Nonkritis |
| E | 12 | 18 | 12 | 18 | 0 | Kritis |
| F | 18 | 25 | 18 | 25 | 0 | Kritis |
| G | 20 | 24 | 24 | 28 | 4 | Nonkritis |
| H | 25 | 28 | 25 | 28 | 0 | Kritis |
| I | 25 | 30 | 26 | 31 | 1 | Nonkritis |
| J | 28 | 31 | 28 | 31 | 0 | Kritis |
| K | 31 | 35 | 31 | 35 | 0 | Kritis |
| L | 35 | 37 | 35 | 37 | 0 | Kritis |

## Hasil PERT baseline

- **TE proyek:** 37,833333 hari
- **Varians jalur kritis:** 2,472222
- **Standar deviasi:** 1,572330
- **Target:** 40 hari
- **Z:** 1,378
- **Peluang selesai ≤ target:** 91,59%
- Catatan: peluang dihitung **per jalur kritis**, bukan gabungan seluruh jaringan.

## Tiga skenario

| Skenario | Perubahan | CPM | Selesai | Jalur kritis |
|---|---|---:|---|---|
| S1 D+3 | D: 8 → 11 hari | 37 | 21-01-2027 | A-B-C-E-F-H-J-K-L (tetap) |
| S2 F+3 | F: 7 → 10 hari | 40 | 26-01-2027 | A-B-C-E-F-H-J-K-L (tetap) |
| S3 H-2 | H: 3 → 1 hari | 36 | 20-01-2027 | A-B-C-E-F-I-K-L (berubah) |

## Data validasi

- Workbook manual Excel: **71 sel** dibandingkan dengan aplikasi, semuanya **COCOK**.
- Tes otomatis: **88 tes fungsional utama + 10 tes login = 98 tes**, semuanya lulus.
- Laporan web: **15 bagian**.
- Laporan akhir: **21 halaman**.

---

# 2. Script narasi lengkap

## Scene 1 — Pembuka (0:00–0:35)

**Visual:** Slide judul atau halaman login.  
**Narator:** Beni

> Selamat pagi, kami dari Kelompok 6 TPS, mata kuliah Teknik Pemodelan dan Simulasi, Program Studi Teknologi Informasi, Universitas Timor.
>
> Video ini mendemonstrasikan aplikasi **Rencana** untuk perencanaan dan penjadwalan proyek instalasi pompa air tenaga surya menggunakan CPM, PERT, Gantt Chart, diagram AON, dan simulasi skenario.
>
> Anggota kelompok kami: Benitrianus Nahak, Maria Yuliana Nesi, Mario Baatista Spanyola Obe, dan Simson Handrianus Tnesi.

**Aksi:** Tampilkan judul, lalu masuk ke halaman login.

## Scene 2 — Login dan dashboard (0:35–1:20)

**Visual:** Halaman login, lalu dashboard `/projects/5`.  
**Narator:** Beni

> Aplikasi ini dilindungi kata sandi kelompok agar data tidak bisa diubah oleh orang yang tidak berwenang. Saya masukkan kata sandi, lalu masuk ke dashboard Proyek #5.
>
> Dashboard menampilkan 12 aktivitas, 15 dependensi, durasi CPM baseline 37 hari kerja, TE PERT 37 koma 833, target 40 hari kerja, dan peluang penyelesaian 91 koma 59 persen.
>
> Terlihat juga tiga skenario yang tersimpan: S1 D plus 3, S2 F plus 3, dan S3 H minus 2.

**Aksi:** Sorot kartu CPM, PERT, dan daftar skenario. Jangan tampilkan password.

## Scene 3 — Data aktivitas (1:20–2:20)

**Visual:** Halaman Data aktivitas.  
**Narator:** Maria

> Sebelum perhitungan, saya tunjukkan data yang dipakai. Ada 12 aktivitas dengan hubungan Finish-to-Start.
>
> Setiap aktivitas memiliki durasi CPM serta estimasi PERT: optimis a, paling mungkin m, dan pesimis b. Contohnya aktivitas A, Survei lokasi, durasi CPM 3 hari dengan estimasi 2, 3, dan 4. Aktivitas F, Pembangunan tangki, durasi 7 hari dengan estimasi 5, 7, dan 10.
>
> Dependensi utama: B menunggu A, C menunggu B, lalu D dan E menunggu C. F menunggu E. H menunggu D dan F. J menunggu G dan H. K menunggu I dan J, dan L menunggu K.
>
> Data ini yang menjadi dasar seluruh perhitungan CPM, PERT, AON, dan Gantt.

**Aksi:** Scroll tabel aktivitas, sorot baris A, F, H, dan kolom predecessor.

## Scene 4 — Analisis CPM (2:20–3:35)

**Visual:** Halaman Analisis CPM.  
**Narator:** Beni

> Pada halaman CPM, aplikasi menghitung ES, EF, LS, LF, slack, dan status kritis.
>
> Forward pass menghasilkan durasi proyek 37 hari. Backward pass menunjukkan aktivitas dengan slack nol. Ada 9 aktivitas kritis: A, B, C, E, F, H, J, K, dan L. Jalur kritisnya A menuju B, C, E, F, H, J, K, lalu L.
>
> Aktivitas D dan G memiliki slack 4 hari, sedangkan I memiliki slack 1 hari. Artinya D, G, dan I masih bisa terlambat tanpa menggeser durasi proyek, selama tidak melewati batas slack-nya.
>
> Jumlah durasi jalur kritis sama dengan durasi proyek, yaitu 37 hari kerja.

**Aksi:** Sorot baris kritis, kolom slack, dan badge verifikasi durasi jalur.

## Scene 5 — Analisis PERT (3:35–4:50)

**Visual:** Halaman Analisis PERT.  
**Narator:** Maria

> PERT menghitung waktu harapan dengan rumus TE sama dengan a plus 4m plus b dibagi 6.
>
> Untuk jalur kritis, TE proyek adalah 37 koma 833333 hari. Varians jalur 2 koma 472222, dan standar deviasi 1 koma 572330.
>
> Dengan target 40 hari kerja, nilai Z adalah 1 koma 378. Peluang selesai tepat waktu sekitar 91 koma 59 persen.
>
> Perlu dicatat, nilai ini dihitung per jalur kritis, bukan peluang gabungan seluruh jaringan. Aplikasi juga menampilkan tabel peluang per jalur agar tidak terjadi salah tafsir.

**Aksi:** Tunjukkan kartu TE, varians, SD, Z, peluang, lalu tabel peluang per jalur.

## Scene 6 — Jaringan AON (4:50–5:35)

**Visual:** Halaman Jaringan `/network`.  
**Narator:** Mario

> Diagram AON menampilkan aktivitas sebagai simpul dan dependensi sebagai panah.
>
> Simpul merah menandai aktivitas kritis, sedangkan simpul biru menandai aktivitas nonkritis. Dari diagram ini terlihat bahwa A, B, C, E, F, H, J, K, dan L berada di jalur kritis. D, G, dan I berada di luar jalur kritis.
>
> Diagram ini membantu menunjukkan bahwa perubahan pada aktivitas kritis akan langsung memengaruhi durasi proyek.

**Aksi:** Sorot simpul merah dan biru, lalu panah dependensi.

## Scene 7 — Gantt Chart (5:35–6:20)

**Visual:** Halaman Gantt `/gantt`.  
**Narator:** Mario

> Gantt Chart menampilkan ES dan EF setiap aktivitas. Batang merah adalah aktivitas kritis, sedangkan batang hijau adalah nonkritis.
>
> Garis target berada pada 40 hari kerja. Baseline CPM selesai pada 21 Januari 2027, atau tiga hari kerja lebih cepat dari target 26 Januari 2027.
>
> Gantt membantu membaca jadwal secara visual, termasuk aktivitas yang berjalan paralel.

**Aksi:** Tunjukkan garis target, batang merah/hijau, dan tanggal selesai.

## Scene 8 — Tiga skenario (6:20–7:50)

**Visual:** Daftar skenario dan detail S1/S2/S3.  
**Narator:** Mario, lalu Simson

**Mario:**

> Kami menguji tiga skenario perubahan durasi.
>
> S1 memperpanjang aktivitas D dari 8 menjadi 11 hari. Durasi proyek tetap 37 hari, selesai 21 Januari 2027. D masih memiliki slack 1 hari, dan jalur kritis tidak berubah.
>
> S2 memperpanjang aktivitas F dari 7 menjadi 10 hari. Durasi proyek menjadi 40 hari, selesai 26 Januari 2027, tepat pada target. Jalur kritis tetap sama.

**Simson:**

> S3 mempercepat aktivitas H dari 3 menjadi 1 hari. Durasi proyek menjadi 36 hari, selesai 20 Januari 2027.
>
> Yang menarik, jalur kritis berubah menjadi A, B, C, E, F, I, K, L. H tidak lagi kritis, dan I menjadi kritis. Ini menunjukkan simulasi tidak hanya mengubah durasi, tetapi juga dapat mengubah jalur kritis.

**Aksi:** Buka detail S2 dan S3, tunjukkan perbandingan jalur kritis.

## Scene 9 — Laporan dan Excel manual (7:50–8:40)

**Visual:** Halaman Laporan dan workbook Excel.  
**Narator:** Simson

> Aplikasi menyediakan laporan web dengan 15 bagian, termasuk kalender, diagram AON, Gantt ES–EF dan LS–LF, lampiran skenario, serta pemeriksaan konsistensi.
>
> Kami juga membuat workbook manual Excel dengan formula CPM dan PERT. Workbook ini dibandingkan dengan aplikasi pada 71 sel. Hasilnya semua cocok, dan sheet Validasi menampilkan status COCOK.
>
> Pengujian otomatis juga lulus: 88 tes fungsional utama dan 10 tes login, total 98 tes.

**Aksi:** Buka laporan, scroll ke kalender/AON/lampiran. Buka `Manual_CPM_PERT_Proyek_5.xlsx`, tunjukkan sheet CPM, PERT, dan VALIDASI.

## Scene 10 — Penutup (8:40–9:10)

**Visual:** Dashboard atau slide kesimpulan.  
**Narator:** Beni, Maria, Mario, Simson

**Beni:**

> Kesimpulannya, aplikasi Rencana berhasil menghitung CPM, PERT, jalur kritis, AON, dan Gantt secara konsisten.

**Maria:**

> Baseline menghasilkan CPM 37 hari, TE 37 koma 833, dan peluang 91 koma 59 persen.

**Mario:**

> Tiga skenario menghasilkan durasi 37, 40, dan 36 hari, dengan perubahan jalur kritis pada S3.

**Simson:**

> Link sistem, video, dan seluruh berkas tersedia di folder Google Drive kelompok. Terima kasih.

**Semua:** Terima kasih.

---

# 3. Checklist sebelum rekaman

- ☐ Login ke aplikasi, pastikan dashboard terbuka.
- ☐ Data 3 skenario tampil: S1 D+3, S2 F+3, S3 H-2.
- ☐ Buka tab CPM, PERT, AON, Gantt, Scenarios, Report.
- ☐ Buka `Manual_CPM_PERT_Proyek_5.xlsx` di sheet CPM, PERT, VALIDASI.
- ☐ Resolusi 1920×1080, browser zoom 100–110%.
- ☐ Tutup bookmark, notifikasi, dan data pribadi.
- ☐ Jangan tampilkan password saat login.
- ☐ Rekam per scene agar mudah diulang.
- ☐ Simpan MP4, lalu upload ke folder Drive `03_Video`.
