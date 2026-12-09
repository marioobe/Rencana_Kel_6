# Cara Menjalankan dan Mematikan Server

Panduan ini berlaku untuk repo yang sudah di-clone:

```text
https://github.com/marioobe/Rencana_Kel_6
```

## Prasyarat

- Python 3.10 atau lebih baru.
- Git (opsional, untuk clone).

## Instalasi pertama

Dari root repo:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Linux/macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

## Menghidupkan server

### Cara 1 — klik file (Windows)

Klik dua kali:

```text
HIDUPKAN_SERVER.bat
```

Lalu buka:

```text
http://127.0.0.1:5001
```

### Cara 2 — terminal

Windows:

```powershell
.\.venv\Scripts\python.exe -B run.py
```

Linux/macOS:

```bash
.venv/bin/python -B run.py
```

Buka `http://127.0.0.1:5001`.

## Mematikan server

### Jika terminal masih terbuka

Tekan `Ctrl + C`.

### Jika terminal sudah ditutup

Windows:

```text
MATIKAN_SERVER.bat
```

Atau:

```powershell
Get-NetTCPConnection -LocalPort 5001 -State Listen -ErrorAction SilentlyContinue |
  ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }
```

## Jika port 5001 sedang dipakai

Matikan proses lama, lalu jalankan ulang. Atau gunakan port lain:

```powershell
$env:PORT = "5005"
.\.venv\Scripts\python.exe -B run.py
```

Buka `http://127.0.0.1:5005`.

## Database

Database default:

```text
instance/project_scheduler.sqlite
```

Jika file belum ada, aplikasi membuat database baru dan mengisi satu proyek contoh.
Untuk memakai data **Proyek #5 + 3 skenario** (S1 D+3, S2 F+3, S3 H-2), ambil
database dari paket deploy:

```text
03_Aplikasi/Deploy_PythonAnywhere.zip
```

Ekstrak `instance/project_scheduler.sqlite` ke folder `instance/` di root repo,
lalu jalankan ulang server. Database ini berisi:

- 1 proyek (Proyek #5)
- 12 aktivitas
- 15 dependensi
- 3 skenario

Mematikan server **tidak menghapus** data. Jangan mengganti database kecuali
sedang melakukan restore dari cadangan.

## Jika `.venv` tidak ditemukan

Buat ulang dari root repo:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -B run.py
```

## Catatan

- `HIDUPKAN_SERVER.bat` mencari `.venv` di root repo; jika tidak ada, ia mencoba
  folder induk (kondisi workspace pengembangan).
- Data skenario dan baseline tersimpan di SQLite, bukan di folder source.
- Untuk link publik, gunakan panduan `08_Deploy_PythonAnywhere/DEPLOY_PYTHONANYWHERE.md`.
