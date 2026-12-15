"""
tests/test_reader.py  (Step 10: tests for bank_report/reader.py)

Each test writes a tiny fake CSV into a temporary folder, runs the reader on it,
and checks the result. The temporary folder is deleted after every test.

Run from the project folder:
  python -m unittest tests.test_reader -v
"""

import tempfile
import unittest
from pathlib import Path

from bank_report.reader import ReaderError, load_profile, read_statement

# A small profiles file, the same shape as bank_profiles.csv.
PROFILES = """profile,standard_column,bank_column
test_bank,Date,Date
test_bank,Narration,Narration
test_bank,Ref No,Ref No
test_bank,Debit,Debit
test_bank,Credit,Credit
test_bank,Balance,Balance
"""

# A small messy statement. Line numbers (as Notepad shows them) are in the comments.
STATEMENT = (
    "TEST BANK STATEMENT\n"                                       # 1  junk above header
    "Account No: XXXX1234\n"                                      # 2  junk above header
    "\n"                                                          # 3  blank, above header
    "Date,Narration,Ref No,Debit,Credit,Balance\n"                # 4  header
    "01/10/2026,SALARY,R1,,1000.00,1000.00\n"                     # 5  kept
    ",,,,,\n"                                                     # 6  blank (only commas)
    "02/10/2026,UPI-TOTAL GAS,R2,200.00,,800.00\n"                # 7  kept: TOTAL is only part of the text
    "\n"                                                          # 8  blank
    ",TOTAL,,200.00,1000.00,\n"                                   # 9  totals line
)


class ReaderTests(unittest.TestCase):

    # setUp runs before EVERY test: make a fresh temporary folder with the two files.
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.folder = Path(self._temp.name)
        self.profiles = self.write("profiles.csv", PROFILES)
        self.statement = self.write("statement.csv", STATEMENT)

    # tearDown runs after EVERY test: delete the temporary folder.
    def tearDown(self):
        self._temp.cleanup()

    def write(self, name, text):
        """Helper: write a text file into the temporary folder and return its path."""
        path = self.folder / name
        path.write_text(text, encoding="utf-8", newline="")
        return path

    def read(self):
        return read_statement(self.statement, self.profiles, "test_bank")

    # ----- finding the header and keeping the right rows -----

    def test_header_line_is_found(self):
        header_line, _kept, _dropped = self.read()
        self.assertEqual(header_line, 4)

    def test_only_transaction_rows_are_kept_with_their_line_numbers(self):
        _header, kept, _dropped = self.read()
        self.assertEqual([r["line"] for r in kept], [5, 7])

    def test_values_are_kept_raw_not_cleaned(self):
        _header, kept, _dropped = self.read()
        self.assertEqual(kept[0]["Date"], "01/10/2026")
        self.assertEqual(kept[0]["Credit"], "1000.00")      # still text, not a number
        self.assertEqual(kept[0]["Debit"], "")

    def test_every_dropped_line_has_a_reason(self):
        _header, _kept, dropped = self.read()
        reasons = {d["line"]: d["reason"] for d in dropped}
        self.assertEqual(reasons, {
            1: "above header", 2: "above header", 3: "above header",
            6: "blank", 8: "blank", 9: "totals line",
        })

    def test_total_inside_a_narration_is_not_a_totals_line(self):
        _header, kept, _dropped = self.read()
        self.assertIn("UPI-TOTAL GAS", [r["Narration"] for r in kept])

    def test_header_match_ignores_case_and_spaces(self):
        self.statement = self.write("statement.csv",
                                    " date , NARRATION ,ref no,DEBIT,credit, Balance \n"
                                    "01/10/2026,SALARY,R1,,1000.00,1000.00\n")
        header_line, kept, _dropped = self.read()
        self.assertEqual(header_line, 1)
        self.assertEqual(kept[0]["Narration"], "SALARY")

    def test_file_saved_by_excel_with_bom_still_works(self):
        # Excel often adds an invisible marker (BOM) at the very start of the file.
        self.statement = self.write("statement.csv", "﻿" + STATEMENT)
        header_line, kept, _dropped = self.read()
        self.assertEqual(header_line, 4)
        self.assertEqual(len(kept), 2)

    # ----- problems stop with a plain message -----

    def test_header_not_found_gives_plain_error(self):
        self.statement = self.write("statement.csv", "Day,Details,Amount\n01/10/2026,X,1\n")
        with self.assertRaises(ReaderError) as caught:
            self.read()
        self.assertIn("Could not find the header row", str(caught.exception))

    def test_missing_statement_file_gives_plain_error(self):
        with self.assertRaises(ReaderError) as caught:
            read_statement(self.folder / "nope.csv", self.profiles, "test_bank")
        self.assertIn("Statement file not found", str(caught.exception))


class ProfileTests(unittest.TestCase):

    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.folder = Path(self._temp.name)

    def tearDown(self):
        self._temp.cleanup()

    def profiles_with(self, extra_lines=""):
        path = self.folder / "profiles.csv"
        path.write_text(PROFILES + extra_lines, encoding="utf-8", newline="")
        return path

    def test_profile_loads_columns_and_default_setting(self):
        columns, settings = load_profile(self.profiles_with(), "test_bank")
        self.assertEqual(columns["Debit"], "Debit")
        self.assertEqual(settings["date_order"], "day_first")   # default when not given

    def test_date_order_setting_is_read(self):
        _columns, settings = load_profile(
            self.profiles_with("test_bank,date_order,month_first\n"), "test_bank")
        self.assertEqual(settings["date_order"], "month_first")

    def test_bad_date_order_value_is_refused(self):
        with self.assertRaises(ReaderError) as caught:
            load_profile(self.profiles_with("test_bank,date_order,sideways\n"), "test_bank")
        self.assertIn("date_order must be one of", str(caught.exception))

    def test_unknown_profile_lists_the_known_ones(self):
        with self.assertRaises(ReaderError) as caught:
            load_profile(self.profiles_with(), "other_bank")
        self.assertIn("not found", str(caught.exception))
        self.assertIn("test_bank", str(caught.exception))

    def test_profile_missing_a_required_column_is_refused(self):
        path = self.folder / "profiles.csv"
        path.write_text("profile,standard_column,bank_column\n"
                        "half_bank,Date,Date\n"
                        "half_bank,Narration,Narration\n"
                        "half_bank,Debit,Debit\n", encoding="utf-8", newline="")
        with self.assertRaises(ReaderError) as caught:
            load_profile(path, "half_bank")
        message = str(caught.exception)
        self.assertIn("missing", message)
        self.assertIn("Balance", message)
        self.assertIn("Debit + Credit (or a single Amount)", message)


if __name__ == "__main__":
    unittest.main()
