# Rencana — Paket Deploy PythonAnywhere

Paket ini berisi aplikasi **Rencana** untuk UAS Teknik Pemodelan dan Simulasi
Kelompok 6, Program Studi Teknologi Informasi, Universitas Timor.

## Isi

```text
app/                            source aplikasi Flask
data/project_5_golden.json      data acuan Proyek #5
instance/project_scheduler.sqlite  database live: 1 proyek, 12 aktivitas,
                                   15 dependensi, 3 skenario
config.py
requirements.txt
run.py
wsgi.py                         konfigurasi WSGI untuk PythonAnywhere
```

## Deploy singkat

```bash
cd ~/rencana
unzip -o Deploy_PythonAnywhere.zip
mkvirtualenv --python=/usr/bin/python3.10 rencana
pip install --upgrade pip
pip install -r requirements.txt
```

Lalu di dashboard PythonAnywhere:

1. **Web → Add a new web app → Manual configuration → Python 3.10**
2. Source code: `/home/marioobe/rencana`
3. Virtualenv: `/home/marioobe/.virtualenvs/rencana`
4. WSGI configuration file: tempel isi `wsgi.py`
5. Ganti `APP_PASSWORD` dengan kata sandi kelompok; ganti `SECRET_KEY` dengan nilai acak
6. Static files: `/static/` → `/home/marioobe/rencana/app/static`
7. **Reload**

Buka:

```text
https://marioobe.pythonanywhere.com/
```

Masukkan kata sandi kelompok, lalu buka:

```text
https://marioobe.pythonanywhere.com/projects/5
```

Panduan lengkap ada di `08_Deploy_PythonAnywhere/DEPLOY_PYTHONANYWHERE.md`
pada repository GitHub.

## Menjalankan lokal (opsional)

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -B run.py
```

Buka `http://127.0.0.1:5001`.

## Data penting

- Proyek #5: 12 aktivitas, 15 dependensi.
- Baseline CPM: 37 hari; TE PERT: 37,833333; target: 40 hari.
- Skenario: S1 D+3, S2 F+3, S3 H-2.
