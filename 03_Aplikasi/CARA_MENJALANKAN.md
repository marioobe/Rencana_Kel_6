# Cara Menjalankan dan Mematikan Server

## Lokasi proyek asal

```text
D:\Kuliah Semester 5\Teknik Pemodelan dan Simulasi\materi\UAS
```

## Menghidupkan server

### Cara 1 — klik file

Klik dua kali:

```text
HIDUPKAN_SERVER.bat
```

Lalu buka:

```text
http://127.0.0.1:5001
```

### Cara 2 — PowerShell

```powershell
cd "D:\Kuliah Semester 5\Teknik Pemodelan dan Simulasi\materi\UAS"
.\.venv\Scripts\python.exe -B run.py
```

Buka `http://127.0.0.1:5001`.

## Mematikan server

### Jika terminal masih terbuka

Tekan:

```text
Ctrl + C
```

### Jika terminal sudah ditutup

Klik dua kali:

```text
MATIKAN_SERVER.bat
```

Atau jalankan:

```powershell
Get-NetTCPConnection -LocalPort 5001 -State Listen -ErrorAction SilentlyContinue |
  ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }
```

## Jika port 5001 sedang dipakai

Matikan proses lama terlebih dahulu, lalu jalankan ulang. Atau gunakan port lain:

```powershell
$env:PORT = "5005"
.\.venv\Scripts\python.exe -B run.py
```

Buka `http://127.0.0.1:5005`.

## Database

Database yang dipakai:

```text
instance\project_scheduler.sqlite
```

Mematikan server **tidak menghapus** data. Jangan menghapus atau mengganti file database kecuali sedang melakukan restore dari `07_DATABASE`.

## Jika `.venv` tidak ditemukan

Di folder proyek asal:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -B run.py
```

## Catatan

- `HIDUPKAN_SERVER.bat` dan `MATIKAN_SERVER.bat` mengandalkan posisi folder konsultasi di dalam folder proyek asal.
- Jika folder konsultasi dipindahkan, jalankan server dari folder proyek asal menggunakan perintah PowerShell di atas.
- Data skenario dan baseline tersimpan di SQLite, bukan di folder source.
