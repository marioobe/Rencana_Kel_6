"""Tests for the opt-in Project #5 seed and verification tools."""

import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Project5ToolTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.database = os.path.join(self.temp.name, "new.sqlite")

    def tearDown(self):
        self.temp.cleanup()

    def run_tool(self, *args):
        return subprocess.run(
            [sys.executable, "-B", *args],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=120,
        )

    def test_seed_project5_is_idempotent_and_reproduces_golden_case(self):
        result = self.run_tool(
            "tools/seed_project5.py", "--database", self.database
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("12 aktivitas", result.stdout)
        self.assertIn("CPM: 37", result.stdout)

        second = self.run_tool(
            "tools/seed_project5.py", "--database", self.database
        )
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertIn("Tidak ada data yang diubah", second.stdout)

        connection = sqlite3.connect(self.database)
        try:
            project = connection.execute(
                "SELECT start_date, target_date, duration_basis FROM projects"
            ).fetchone()
            self.assertEqual(project, ("2026-12-02", "2027-01-26", "hari_kerja"))
            self.assertEqual(
                connection.execute("SELECT COUNT(*) FROM activities").fetchone()[0], 12
            )
            self.assertEqual(
                connection.execute(
                    "SELECT COUNT(*) FROM activity_dependencies"
                ).fetchone()[0],
                15,
            )
        finally:
            connection.close()

    def test_verify_pages_runs_from_root_on_a_seeded_database(self):
        seeded = self.run_tool(
            "tools/seed_project5.py", "--database", self.database
        )
        self.assertEqual(seeded.returncode, 0, seeded.stderr)
        result = self.run_tool(
            "tools/verify_pages.py", "--project", "1", "--database", self.database
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("SEMUA PEMERIKSAAN LULUS", result.stdout)

    def test_pdf_tool_help_does_not_require_a_server(self):
        result = self.run_tool("tools/render_pdfs.py", "--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--project", result.stdout)


if __name__ == "__main__":
    unittest.main()
