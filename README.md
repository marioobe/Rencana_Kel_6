# UAS TPS — Kelompok 6

**Repository:** https://github.com/marioobe/Rencana_Kel_6  
**Link sistem:** https://marioobe.pythonanywhere.com/projects/5  
**Login sistem:** kata sandi kelompok (diatur di WSGI PythonAnywhere)  
**Folder Google Drive:** https://drive.google.com/drive/folders/1liz373zDaGeEbpC5h0Zns3DuGgL-HGvh

**Mata kuliah:** Teknik Pemodelan dan Simulasi  
**Kelas:** Semester VD  
**Dosen:** Dian Grace Ludji, S.Si., M.Si.

## Anggota

- Benitrianus Nahak — 51240127
- Maria Yuliana Nesi — 51240129
- Mario Baatista Spanyola Obe — 51240130
- Simson Handrianus Tnesi — 51240145

## Isi paket

| Folder | Isi |
|---|---|
| `01_Laporan_Akhir/` | Makalah 5 BAB DOCX + PDF (21 halaman, cover logo Unimor, style template) |
| `02_Slide/` | Slide PPTX + PDF |
| `03_Aplikasi/` | Source ZIP, paket deploy PythonAnywhere (dengan database live), requirements, cara menjalankan |
| `04_Data_Proyek/` | Data JSON, workbook manual, ekspor CSV/XLSX |
| `05_Dokumentasi/` | Panduan penggunaan PDF |
| `06_Video/` | Naskah dan storyboard video |
| `07_Bukti_Pengujian/` | Laporan/Gantt PDF, bukti pengujian, screenshot |
| `08_Deploy_PythonAnywhere/` | Panduan deploy + wsgi.py |
| `09_Aset/` | Gambar yang dipakai di dokumen dan slide |

File penting di root:

- `00_Link_Sistem_dan_Video.pdf` — link sistem dan folder Drive; video ada di subfolder `03_Video`.
- `05_Google_Drive_Checklist.md` — langkah upload dan sharing Drive.
- `HIDUPKAN_SERVER.bat` dan `MATIKAN_SERVER.bat` — start/stop server lokal.
- `03_Aplikasi/Deploy_PythonAnywhere.zip` — paket siap upload ke PythonAnywhere,
  sudah berisi database Proyek #5 + 3 skenario.

## Menjalankan lokal

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -B run.py
```

Buka `http://127.0.0.1:5001`. Jika database belum ada, ekstrak
`instance/project_scheduler.sqlite` dari `03_Aplikasi/Deploy_PythonAnywhere.zip`.

## Angka acuan

- CPM baseline **37 hari kerja**
- TE PERT **37,833333**
- Target **40 hari kerja**
- Selesai CPM **2027-01-21**
- S1/S2/S3: **2027-01-21 / 2027-01-26 / 2027-01-20**

## Catatan

- Cover laporan sudah memakai Program Studi Teknologi Informasi, Fakultas Pertanian, Sains dan Kesehatan, Universitas Timor.
- Link sistem sudah aktif dan dilindungi kata sandi kelompok.
- Video demo tinggal direkam dan diunggah ke subfolder Drive `03_Video`.
- Source code di ZIP tidak menyertakan `.venv`; instal dependency dari `requirements.txt`.
- Update login untuk situs yang sudah jalan: `08_Deploy_PythonAnywhere/UPDATE_LOGIN.md`.
- Panduan deploy: `08_Deploy_PythonAnywhere/DEPLOY_PYTHONANYWHERE.md`.
