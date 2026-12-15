"""
tests/test_main.py  (Step 10: tests for bank_report/__main__.py, the command line)

These tests run the real command, exactly as a user would type it:
  python -m bank_report --input ... --month ... --output ...
and check the exit code and the message. Reports go to a temporary folder, never output/.

Exit codes: 0 = all reports written, 1 = something stopped it, 2 = options typed wrong.

Run from the project folder:
  python -m unittest tests.test_main -v
"""

import argparse
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from bank_report.__main__ import parse_month

PROJECT_FOLDER = Path(__file__).resolve().parents[1]          # the folder above tests/
SAMPLE = PROJECT_FOLDER / "sample_data" / "fake_statement.csv"


class ParseMonthTests(unittest.TestCase):

    def test_good_month(self):
        self.assertEqual(parse_month("2026-10"), (2026, 10))
        self.assertEqual(parse_month(" 2026-01 "), (2026, 1))

    def test_bad_months_are_refused(self):
        for bad in ["10/2026", "2026-13", "2026-00", "2026-1", "October", ""]:
            with self.subTest(text=bad):
                with self.assertRaises(argparse.ArgumentTypeError):
                    parse_month(bad)


class CommandLineTests(unittest.TestCase):

    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.folder = Path(self._temp.name)
        self.output = self.folder / "reports"

    def tearDown(self):
        self._temp.cleanup()

    def run_tool(self, *options):
        """Helper: run `python -m bank_report <options>` from the project folder, like a user would."""
        return subprocess.run(
            [sys.executable, "-m", "bank_report", *options],
            cwd=PROJECT_FOLDER, capture_output=True, text=True, encoding="utf-8")

    def reports_written(self):
        return sorted(p.name for p in self.output.glob("*.xlsx")) if self.output.exists() else []

    # ----- exit code 0: it worked -----

    def test_one_month(self):
        result = self.run_tool("--input", str(SAMPLE), "--month", "2026-10", "--output", str(self.output))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("2026-10: written", result.stdout)
        self.assertEqual(self.reports_written(), ["bank_report_2026-10.xlsx"])

    def test_no_month_gives_one_report_per_month(self):
        result = self.run_tool("--input", str(SAMPLE), "--output", str(self.output))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.reports_written(), ["bank_report_2026-10.xlsx", "bank_report_2026-11.xlsx"])

    # ----- exit code 1: a plain ERROR message, no report -----

    def assert_stopped(self, result, *words):
        """Helper: exit code 1, an ERROR line with these words, and no long Python error dump."""
        self.assertEqual(result.returncode, 1)
        self.assertIn("ERROR:", result.stderr)
        for word in words:
            self.assertIn(word, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(self.reports_written(), [])

    def test_month_not_in_file_lists_months_found(self):
        result = self.run_tool("--input", str(SAMPLE), "--month", "2026-12", "--output", str(self.output))
        self.assert_stopped(result, "No transactions for 2026-12", "Months found: 2026-10, 2026-11")

    def test_missing_input_file(self):
        result = self.run_tool("--input", str(self.folder / "nope.csv"), "--output", str(self.output))
        self.assert_stopped(result, "Statement file not found")

    def test_unknown_profile_lists_known_profiles(self):
        result = self.run_tool("--input", str(SAMPLE), "--profile", "hdfc", "--output", str(self.output))
        self.assert_stopped(result, "Profile 'hdfc' not found", "fake_bank")

    def test_broken_rules_file(self):
        rules = self.folder / "bad_rules.csv"
        rules.write_text("keyword,category,applies_to\nSWIGGY,Food,sometimes\n", encoding="utf-8")
        result = self.run_tool("--input", str(SAMPLE), "--rules", str(rules), "--output", str(self.output))
        self.assert_stopped(result, "line 2", "applies_to")

    # ----- exit code 2: options typed wrong (argparse's own message) -----

    def test_month_in_wrong_format(self):
        result = self.run_tool("--input", str(SAMPLE), "--month", "10/2026", "--output", str(self.output))
        self.assertEqual(result.returncode, 2)
        self.assertIn("month must look like 2026-10", result.stderr)

    def test_input_is_required(self):
        result = self.run_tool("--output", str(self.output))
        self.assertEqual(result.returncode, 2)
        self.assertIn("--input", result.stderr)


if __name__ == "__main__":
    unittest.main()
