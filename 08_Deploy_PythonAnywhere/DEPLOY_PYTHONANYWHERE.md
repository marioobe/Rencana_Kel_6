# Deploy PythonAnywhere

Panduan ini memakai **PythonAnywhere free tier** untuk link sistem publik.

## 1. Buat akun

1. Buka https://www.pythonanywhere.com/
2. Daftar akun gratis.
3. Catat username, misalnya `kelompok6tps`.
4. URL aplikasi nanti berbentuk:

```text
https://kelompok6tps.pythonanywhere.com
```

## 2. Upload source

1. Dashboard → **Files** → buat folder `rencana`.
2. Upload `03_Aplikasi/Source_Code_Rencana.zip`.
3. Buka **Consoles** → **Bash**.
4. Jalankan:

```bash
cd ~/rencana
unzip Source_Code_Rencana.zip
# jika zip memiliki folder Source_Code_Rencana, pindahkan isinya:
# mv Source_Code_Rencana/* . && rmdir Source_Code_Rencana
ls
```

Pastikan terlihat `run.py`, `app/`, `requirements.txt`.

## 3. Virtualenv dan dependency

```bash
mkvirtualenv --python=/usr/bin/python3.10 rencana
pip install -r requirements.txt
```

Jika `mkvirtualenv` tidak tersedia:

```bash
python3 -m venv ~/.virtualenvs/rencana
source ~/.virtualenvs/rencana/bin/activate
pip install -r requirements.txt
```

## 4. Database

Upload `07_DATABASE/project_scheduler.sqlite` ke:

```text
/home/USERNAME/rencana/instance/project_scheduler.sqlite
```

Buat folder `instance` terlebih dahulu jika belum ada. Database ini sudah berisi 12 aktivitas, 15 dependensi, dan 3 skenario.

Alternatif database baru:

```bash
python -B tools/seed_project5.py --database instance/project_scheduler.sqlite
```

## 5. Web app

1. Dashboard → **Web** → **Add a new web app**.
2. Pilih **Manual configuration** → **Python 3.10**.
3. Isi **Source code**: `/home/USERNAME/rencana`.
4. Isi **Virtualenv**: `/home/USERNAME/.virtualenvs/rencana`.
5. Klik **WSGI configuration file** dan ganti isinya dengan isi `wsgi.py` di folder ini. Ganti `USERNAME` dengan username PythonAnywhere.
6. Pada bagian **Static files**, tambahkan:

| URL | Directory |
|---|---|
| `/static/` | `/home/USERNAME/rencana/app/static` |

7. Klik **Reload**.

## 6. Uji

Buka:

```text
https://USERNAME.pythonanywhere.com/projects/5
```

Uji juga:

- `/projects/5/cpm`
- `/projects/5/network`
- `/projects/5/pert`
- `/projects/5/gantt`
- `/projects/5/scenarios`
- `/projects/5/report`
- `/projects/5/manual/export.xlsx`

## 7. Catatan

- Jangan upload `.venv` dari Windows; buat virtualenv baru di PythonAnywhere.
- Jangan set `DEBUG=true` di produksi.
- Ganti `SECRET_KEY` di WSGI dengan nilai acak.
- Free tier dapat diakses publik, tetapi ada batas CPU dan tidak mendukung custom domain.
- Jika database diubah dari web, perubahan tersimpan di disk PythonAnywhere.
- Simpan salinan database di Google Drive sebagai cadangan.
