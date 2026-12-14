# Update Login — Situs yang Sudah Jalan

Panduan ini untuk situs yang sudah aktif di
https://marioobe.pythonanywhere.com dan **tidak boleh menimpa database**.

## 1. Upload paket update

Upload `03_Aplikasi/Update_Login.zip` ke:

```text
/home/marioobe/rencana/
```

Lalu buka **Consoles → Bash**:

```bash
cd ~/rencana
unzip -o Update_Login.zip
ls
```

Paket ini hanya berisi kode (`app/`, `config.py`). Folder `instance/` dan
database **tidak** ikut, jadi data 12 aktivitas, 15 dependensi, dan 3 skenario
tetap aman.

## 2. Atur kata sandi

Buka **Web → WSGI configuration file**:

```text
/var/www/marioobe_pythonanywhere_com_wsgi.py
```

Tambahkan atau ganti bagian berikut:

```python
os.environ.setdefault("SECRET_KEY", "HASIL_RANDOM_32_BYTE")
os.environ.setdefault("APP_PASSWORD", "PASSWORD_PILIHAN_ANDA")
os.environ.setdefault("SESSION_COOKIE_SECURE", "true")
os.environ.setdefault("SESSION_HOURS", "8")
```

Ganti `HASIL_RANDOM_32_BYTE` dengan hasil:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

Jangan gunakan `SECRET_KEY` contoh. Jika `SECRET_KEY` diketahui orang lain,
sesi login bisa dipalsukan.

### Cara hash (disarankan)

Buat hash:

```bash
python -c "from werkzeug.security import generate_password_hash; print(generate_password_hash('PASSWORD_PILIHAN_ANDA'))"
```

Lalu di WSGI:

```python
os.environ["APP_PASSWORD_HASH"] = "hasil-hash-tadi"
```

Hapus atau kosongkan `APP_PASSWORD` jika memakai hash.

Jangan kirim kata sandi ke siapa pun. Simpan hanya di WSGI dan sampaikan
langsung ke anggota kelompok/dosen yang berhak.

## 3. Reload

Klik **Reload** pada halaman Web, tunggu 5–10 detik.

## 4. Uji

1. Buka `https://marioobe.pythonanywhere.com/`
   - harus diarahkan ke `/login`
2. Masukkan kata sandi salah
   - harus ditolak
3. Masukkan kata sandi benar
   - harus masuk ke dashboard
4. Buka `/projects/5`
   - 12 aktivitas, 15 dependensi, dan 3 skenario harus tetap ada
5. Klik **Keluar**
   - kembali ke halaman login

## 5. Jika error

Buka **Web → Log files → error log**:

```text
/var/log/marioobe.pythonanywhere.com.error.log
```

Penyebab umum:

| Gejala | Perbaikan |
|---|---|
| `ModuleNotFoundError: werkzeug` | Flask belum terpasang di virtualenv; jalankan `pip install -r requirements.txt`. |
| Login berhasil lalu kembali ke login | `SESSION_COOKIE_SECURE=true` tetapi situs dibuka lewat `http://`; gunakan `https://`. |
| Semua halaman 500 | Cek error log; biasanya `SECRET_KEY` atau sintaks WSGI salah. |
| Database hilang | Jangan ekstrak `Deploy_PythonAnywhere.zip`; pakai `Update_Login.zip` yang tidak berisi `instance/`. |
