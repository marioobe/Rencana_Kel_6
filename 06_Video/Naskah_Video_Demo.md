# Naskah Video Demonstrasi UAS
## Kelompok 6 TPS — Teknik Pemodelan dan Simulasi

> Versi pembagian peran 4 orang tersedia di `Naskah_Video_4_Orang.pdf`.

**Durasi target:** 7–10 menit  
**Format:** rekaman layar 1920×1080 + narasi suara  
**Aplikasi:** Rencana — Project Scheduling Studio  
**Link sistem:** https://marioobe.pythonanywhere.com/projects/5  
**Link video:** folder Drive (subfolder 03_Video): https://drive.google.com/drive/folders/1liz373zDaGeEbpC5h0Zns3DuGgL-HGvh

---

## 1. Pembuka (0:00–0:35)

**Visual:** Slide judul atau halaman Dashboard.

**Narasi:**
> Selamat pagi/siang. Kami dari Kelompok 6 TPS, mata kuliah Teknik Pemodelan dan Simulasi. Video ini mendemonstrasikan aplikasi Rencana untuk perencanaan dan penjadwalan proyek instalasi pompa air tenaga surya menggunakan CPM, PERT, Gantt Chart, diagram AON, dan simulasi skenario. Anggota kelompok: Benitrianus Nahak, Maria Yuliana Nesi, Mario Baatista Spanyola Obe, dan Simson Handrianus Tnesi.

**Aksi:** Buka link sistem, masukkan kata sandi kelompok, lalu tampilkan dashboard Proyek #5.

---

## 2. Dashboard (0:35–1:15)

**Visual:** Dashboard `/projects/5`.

**Narasi:**
> Dashboard menampilkan 12 aktivitas, 15 dependensi, CPM baseline 37 hari kerja, TE PERT 37 koma 833, target 40 hari kerja, dan peluang 91 koma 59 persen. Terlihat juga tiga skenario yang tersimpan.

**Aksi:**
- Sorot kartu CPM, PERT, dan status skenario.
- Buka daftar skenario sebentar.

---

## 3. Data aktivitas dan CPM (1:15–2:45)

**Visual:** Halaman Data aktivitas dan Analisis CPM.

**Narasi:**
> Data aktivitas memuat durasi CPM serta estimasi PERT a, m, dan b. Pada halaman CPM, aplikasi menghitung ES, EF, LS, LF, slack, dan status kritis. Aktivitas dengan slack nol berada pada jalur kritis. Baseline memiliki 9 aktivitas kritis dengan jalur A-B-C-E-F-H-J-K-L. Durasi jalur sama dengan durasi proyek, yaitu 37 hari kerja.

**Aksi:**
- Tunjukkan tabel CPM.
- Sorot baris kritis dan kolom slack.
- Tunjukkan badge verifikasi durasi jalur.

---

## 4. Jaringan AON (2:45–3:35)

**Visual:** Halaman Jaringan proyek `/network`.

**Narasi:**
> Diagram AON menampilkan aktivitas sebagai simpul dan dependensi sebagai panah. Simpul dan panah merah menandai jalur kritis. Dari diagram ini terlihat bahwa perubahan pada aktivitas kritis akan langsung memengaruhi durasi proyek.

**Aksi:**
- Tunjukkan A, B, C, E, F, H, J, K, L berwarna merah.
- Tunjukkan D, G, I berwarna biru.

---

## 5. PERT (3:35–4:45)

**Visual:** Halaman Analisis PERT `/pert`.

**Narasi:**
> PERT menghitung TE dengan rumus a plus 4m plus b dibagi 6. TE proyek 37 koma 833, varians jalur 2 koma 472, dan standar deviasi 1 koma 572. Dengan target 40 hari kerja, nilai Z 1 koma 378 dan peluang sekitar 91 koma 59 persen. Nilai ini dihitung per jalur kritis, bukan peluang gabungan seluruh jaringan.

**Aksi:**
- Tunjukkan kartu TE, varians, SD, Z, dan peluang.
- Tunjukkan tabel peluang per jalur.

---

## 6. Gantt Chart (4:45–5:35)

**Visual:** Halaman Gantt `/gantt`.

**Narasi:**
> Gantt Chart menampilkan ES–EF aktivitas. Batang merah adalah aktivitas kritis, sedangkan batang hijau adalah nonkritis. Garis target berada pada 40 hari kerja. Dari sini terlihat bahwa baseline selesai pada 21 Januari 2027, lebih cepat tiga hari dari target.

**Aksi:**
- Tunjukkan garis target.
- Tunjukkan aktivitas kritis dan nonkritis.

---

## 7. Tiga skenario (5:35–7:00)

**Visual:** Daftar skenario dan detail S1/S2/S3.

**Narasi:**
> Kami menguji tiga skenario. S1 memperpanjang D dari 8 menjadi 11 hari; durasi proyek tetap 37 hari. S2 memperpanjang F dari 7 menjadi 10 hari; durasi menjadi 40 hari dan selesai 26 Januari 2027. S3 mempercepat H dari 3 menjadi 1 hari; durasi menjadi 36 hari, selesai 20 Januari 2027, dan jalur kritis berubah melalui I.

**Aksi:**
- Tunjukkan daftar skenario, badge duplikat, dan tombol Lihat/Edit/Hapus.
- Buka detail S2 dan S3; tunjukkan perbandingan jalur.

---

## 8. Laporan dan Manual Excel (7:00–8:30)

**Visual:** Halaman Laporan dan workbook Excel.

**Narasi:**
> Laporan web terdiri atas 15 bagian, termasuk kalender, Gantt ES–EF dan LS–LF, diagram AON, lampiran skenario, dan konsistensi. Kami juga membuat workbook manual Excel dengan formula CPM/PERT. Workbook diverifikasi dengan Excel: 71 sel dibandingkan dengan aplikasi dan hasilnya semua cocok. Sheet Validasi menampilkan status COCOK.

**Aksi:**
- Buka laporan; scroll ke kalender, AON, dan lampiran.
- Buka `Manual_CPM_PERT_Proyek_5.xlsx`; tunjukkan sheet CPM, PERT, dan VALIDASI.

---

## 9. Penutup (8:30–9:00)

**Visual:** Slide kesimpulan atau Dashboard.

**Narasi:**
> Kesimpulannya, aplikasi berhasil menghitung CPM, PERT, jalur kritis, AON, dan Gantt dengan hasil yang konsisten. Baseline CPM 37 hari, TE 37 koma 833, dan peluang 91 koma 59 persen. Tiga skenario menghasilkan 37, 40, dan 36 hari. Link sistem dan video tersedia di dokumen link kelompok. Terima kasih.

---

## Checklist sebelum rekam

- [ ] Server menyala dan dashboard terbuka.
- [ ] Data 3 skenario tampil.
- [ ] Manual Excel terbuka di sheet CPM/PERT/VALIDASI.
- [ ] Resolusi 1920×1080; mikrofon jelas.
- [ ] Tidak ada data pribadi/notifikasi yang ikut terekam.
- [ ] Video disimpan MP4, lalu diunggah ke Google Drive.
- [ ] Link video dimasukkan ke `00_Link_Sistem_dan_Video.pdf`.
