import os
import tempfile
import unittest

from werkzeug.security import generate_password_hash

from app import create_app


class AuthTests(unittest.TestCase):
    password = "rahasia-uji-kelompok-6"

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp.name, "auth.sqlite")
        self.app = create_app(
            {
                "TESTING": True,
                "DATABASE": self.db_path,
                "SECRET_KEY": "test-auth",
                "APP_PASSWORD": self.password,
            }
        )
        self.client = self.app.test_client()

    def tearDown(self):
        self.temp.cleanup()

    def csrf(self, path="/login"):
        self.client.get(path)
        with self.client.session_transaction() as session:
            return session["_csrf_token"]

    def login(self, password=None, next_url=""):
        token = self.csrf()
        return self.client.post(
            "/login",
            data={
                "_csrf_token": token,
                "password": self.password if password is None else password,
                "next": next_url,
            },
            follow_redirects=False,
        )

    def test_anonymous_is_redirected_to_login(self):
        response = self.client.get("/projects/1")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login?next=/projects/1", response.headers["Location"])

    def test_login_page_and_static_are_public(self):
        self.assertEqual(self.client.get("/login").status_code, 200)
        self.assertEqual(self.client.get("/static/css/app.css").status_code, 200)

    def test_wrong_password_is_rejected(self):
        response = self.login(password="salah")
        self.assertEqual(response.status_code, 401)
        self.assertIn(b"Kata sandi salah", response.data)
        self.assertEqual(self.client.get("/").status_code, 302)

    def test_correct_password_opens_the_app(self):
        response = self.login()
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/")
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertIn(b"Contoh", self.client.get("/").data)

    def test_next_url_is_preserved_and_open_redirect_is_blocked(self):
        response = self.login(next_url="/projects/1/pert")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/projects/1/pert")

        self.client.get("/projects/1/pert")
        with self.client.session_transaction() as session:
            token = session["_csrf_token"]
        self.client.post("/logout", data={"_csrf_token": token})
        response = self.login(next_url="https://contoh-berbahaya.test")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/")

    def test_logout_requires_csrf_and_clears_session(self):
        self.login()
        self.client.get("/")
        with self.client.session_transaction() as session:
            token = session["_csrf_token"]
        missing = self.client.post("/logout", data={})
        self.assertEqual(missing.status_code, 400)
        response = self.client.post("/logout", data={"_csrf_token": token})
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])
        self.assertEqual(self.client.get("/").status_code, 302)

    def test_login_post_requires_csrf(self):
        response = self.client.post("/login", data={"password": self.password})
        self.assertEqual(response.status_code, 400)

    def test_too_many_failures_are_locked(self):
        for _ in range(5):
            response = self.login(password="salah")
            self.assertEqual(response.status_code, 401)
        response = self.login(password="salah")
        self.assertEqual(response.status_code, 429)
        self.assertIn(b"Terlalu banyak percobaan", response.data)

    def test_password_hash_is_supported(self):
        self.temp.cleanup()
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp.name, "hash.sqlite")
        self.app = create_app(
            {
                "TESTING": True,
                "DATABASE": self.db_path,
                "SECRET_KEY": "test-auth-hash",
                "APP_PASSWORD": "",
                "APP_PASSWORD_HASH": generate_password_hash(self.password),
            }
        )
        self.client = self.app.test_client()
        response = self.login()
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.client.get("/").status_code, 200)

    def test_without_password_auth_is_disabled(self):
        self.temp.cleanup()
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp.name, "open.sqlite")
        self.app = create_app(
            {
                "TESTING": True,
                "DATABASE": self.db_path,
                "SECRET_KEY": "test-open",
                "APP_PASSWORD": "",
                "APP_PASSWORD_HASH": "",
            }
        )
        self.client = self.app.test_client()
        self.assertEqual(self.client.get("/").status_code, 200)
        response = self.client.get("/login")
        self.assertEqual(response.status_code, 302)


if __name__ == "__main__":
    unittest.main()
