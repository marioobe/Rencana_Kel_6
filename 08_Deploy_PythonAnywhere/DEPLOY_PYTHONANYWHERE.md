# Deploy PythonAnywhere — Kelompok 6 TPS

Panduan ini sudah disesuaikan untuk akun **marioobe** dan memakai paket
`03_Aplikasi/Deploy_PythonAnywhere.zip` yang **sudah berisi database live**
(12 aktivitas, 15 dependensi, 3 skenario: S1 D+3, S2 F+3, S3 H-2).

- **URL target:** https://marioobe.pythonanywhere.com
- **Folder aplikasi:** `/home/marioobe/rencana`
- **Virtualenv:** `/home/marioobe/.virtualenvs/rencana`
- **Database:** `/home/marioobe/rencana/instance/project_scheduler.sqlite`

---

## 1. Upload paket deploy

1. Login ke https://www.pythonanywhere.com/
2. Buka **Files**.
3. Buat folder `rencana` di `/home/marioobe/` jika belum ada.
4. Upload `03_Aplikasi/Deploy_PythonAnywhere.zip` ke dalam folder `rencana`.

Isi ZIP sudah lengkap:

```text
app/
data/project_5_golden.json
instance/project_scheduler.sqlite
README_DEPLOY.md
config.py
requirements.txt
run.py
wsgi.py
```

## 2. Ekstrak dan buat virtualenv

Buka **Consoles → Bash**, lalu jalankan:

```bash
cd ~/rencana
unzip -o Deploy_PythonAnywhere.zip
ls
```

Pastikan terlihat `app`, `run.py`, `requirements.txt`, `instance`, dan `wsgi.py`.

Buat virtualenv. Pilih versi Python yang sama dengan pilihan web app nanti
(contoh di bawah Python 3.10; jika dashboard hanya menyediakan 3.11/3.12,
ganti angka dan pilihan web app agar sama):

```bash
mkvirtualenv --python=/usr/bin/python3.10 rencana
pip install --upgrade pip
pip install -r requirements.txt
```

Jika `mkvirtualenv` tidak tersedia:

```bash
python3.10 -m venv ~/.virtualenvs/rencana
source ~/.virtualenvs/rencana/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

## 3. Buat web app

1. Buka **Web → Add a new web app**.
2. Pilih **Manual configuration**.
3. Pilih **Python 3.10** (atau versi yang sama dengan virtualenv).
4. Isi:

| Bagian | Nilai |
|---|---|
| Source code | `/home/marioobe/rencana` |
| Working directory | `/home/marioobe/rencana` |
| Virtualenv | `/home/marioobe/.virtualenvs/rencana` |

## 4. Konfigurasi WSGI

1. Pada halaman web app, klik **WSGI configuration file**.
2. Hapus seluruh isi default.
3. Tempel isi `08_Deploy_PythonAnywhere/wsgi.py`.
4. Ganti `SECRET_KEY` dengan nilai acak, misalnya hasil `python -c "import secrets; print(secrets.token_hex(32))"`.
5. Ganti `APP_PASSWORD` dengan kata sandi pilihan kelompok. Untuk cara hash, lihat bagian **5. Aktifkan login**.
6. Pastikan `USERNAME = "marioobe"`, `PROJECT = "/home/marioobe/rencana"`, dan `SESSION_COOKIE_SECURE = "true"`.
7. Simpan.

## 5. Aktifkan login

Login aktif jika `APP_PASSWORD` atau `APP_PASSWORD_HASH` diisi.

**Cara mudah:**

```python
os.environ.setdefault("APP_PASSWORD", "PASSWORD_PILIHAN_ANDA")
```

**Cara hash (disarankan):**

```bash
python -c "from werkzeug.security import generate_password_hash; print(generate_password_hash('PASSWORD_PILIHAN_ANDA'))"
```

Lalu di WSGI:

```python
os.environ["APP_PASSWORD_HASH"] = "hasil-hash-tadi"
```

Hapus atau kosongkan `APP_PASSWORD` jika memakai hash. Jangan gunakan
`SECRET_KEY` contoh; sesi login bergantung pada nilai itu.

## 6. Static files

Pada bagian **Static files**, tambahkan:

| URL | Directory |
|---|---|
| `/static/` | `/home/marioobe/rencana/app/static` |

## 7. Reload dan uji

Klik **Reload**, lalu buka:

```text
https://marioobe.pythonanywhere.com/
```

Halaman akan meminta kata sandi kelompok. Setelah login, buka:

```text
https://marioobe.pythonanywhere.com/projects/5
```

Uji juga:

- `/projects/5/cpm`
- `/projects/5/network`
- `/projects/5/pert`
- `/projects/5/gantt`
- `/projects/5/scenarios`
- `/projects/5/report`
- `/projects/5/manual/export.xlsx`

Yang harus terlihat:

- Proyek #5 dengan 12 aktivitas dan 15 dependensi.
- Tiga skenario: **S1 D+3**, **S2 F+3**, **S3 H-2**.
- CPM baseline 37 hari, TE 37,833333, target 40 hari.

## 8. Jika terjadi error

Buka **Web → Log files**:

- Error log: `/var/log/marioobe.pythonanywhere.com.error.log`
- Server log: `/var/log/marioobe.pythonanywhere.com.server.log`

Penyebab umum:

| Gejala | Perbaikan |
|---|---|
| `ModuleNotFoundError: flask` | Virtualenv belum benar; cek path `/home/marioobe/.virtualenvs/rencana` dan ulangi `pip install -r requirements.txt`. |
| `no such table: projects` | `instance/project_scheduler.sqlite` belum terupload; upload ulang dari ZIP. |
| `404` di `/projects/5` | Database bukan database live; pastikan memakai ZIP deploy ini. |
| CSS tidak muncul | Mapping static `/static/` belum ditambahkan. |
| `DisallowedHost` | Pastikan web app memakai domain `marioobe.pythonanywhere.com`. |

## 9. Catatan

- Jangan upload `.venv` dari Windows; virtualenv dibuat ulang di PythonAnywhere.
- Jangan set `DEBUG=true` di produksi.
- Free tier dapat diakses publik, tetapi ada batas CPU dan tidak mendukung custom domain.
- Perubahan data dari web tersimpan di disk PythonAnywhere.
- Simpan salinan database di Google Drive sebagai cadangan.
