"""
tests/test_excel_report.py  (Step 10: tests for bank_report/excel_report.py)

Builds a tiny month through the real Steps 4-7, writes the Excel report into a
temporary folder (never output/), opens it again with openpyxl and checks what is inside.

Run from the project folder:
  python -m unittest tests.test_excel_report -v
"""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from openpyxl import load_workbook

from bank_report.categoriser import categorise_rows
from bank_report.cleaner import clean_rows
from bank_report.duplicates import find_duplicates
from bank_report.excel_report import ReportError, write_report
from bank_report.summary import summarise_month

FORMULA_TEXT = '=HYPERLINK("http://example.com","click me")'


def raw(line, date_text, narration, ref, debit, credit, balance):
    return {"line": line, "Date": date_text, "Narration": narration, "Ref No": ref,
            "Debit": debit, "Credit": credit, "Balance": balance}


def october_summary():
    """
    Line 2: salary              -> counted (Salary)
    Line 3: narration with '='  -> counted (Uncategorised, so also on Needs Review)
    Line 4: Swiggy              -> counted (Food)
    Line 5: exact copy of 4     -> left out (Needs Review)
    Opening 1,000.00 -> closing 4,394.79.
    """
    rows = clean_rows([
        raw(2, "01/10/2026", "NEFT-SALARY", "R1", "", "5,000.00", "6,000.00"),
        raw(3, "05/10/2026", FORMULA_TEXT, "R2", " 1,355.21 ", "", "4,644.79"),
        raw(4, "06/10/2026", "UPI-SWIGGY", "R3", "250.00", "", "4,394.79"),
        raw(5, "06/10/2026", "UPI-SWIGGY", "R3", "250.00", "", "4,394.79"),
    ])
    find_duplicates(rows)
    categorise_rows(rows, [
        {"line": 2, "keyword": "SALARY", "category": "Salary", "applies_to": ""},
        {"line": 3, "keyword": "SWIGGY", "category": "Food", "applies_to": ""},
    ])
    return summarise_month(rows, 2026, 10)


class ExcelReportTests(unittest.TestCase):

    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.folder = Path(self._temp.name)
        self.summary = october_summary()
        self.path = write_report(self.summary, self.folder / "out", "test.csv")
        self.book = load_workbook(self.path)

    def tearDown(self):
        self.book.close()
        self._temp.cleanup()

    def column(self, sheet_name, title):
        """Helper: all values under one header title (row 1) of a sheet."""
        sheet = self.book[sheet_name]
        titles = [c.value for c in sheet[1]]
        col = titles.index(title) + 1
        return [sheet.cell(row=r, column=col).value for r in range(2, sheet.max_row + 1)]

    def summary_values(self):
        """Helper: the Summary sheet's label (column A) -> value (column B)."""
        sheet = self.book["Summary"]
        return {sheet.cell(row=r, column=1).value: sheet.cell(row=r, column=2).value
                for r in range(1, sheet.max_row + 1)}

    # ----- file and sheets -----

    def test_file_name_and_sheet_names(self):
        self.assertEqual(self.path.name, "bank_report_2026-10.xlsx")
        self.assertEqual(self.book.sheetnames, ["Summary", "Transactions", "Needs Review"])

    def test_output_folder_is_created_if_missing(self):
        self.assertTrue((self.folder / "out").is_dir())

    # ----- Summary -----

    def test_summary_headline_numbers(self):
        values = self.summary_values()
        self.assertEqual(values["Opening balance"], 1000)
        self.assertEqual(values["Statement closing balance"], 4394.79)
        self.assertEqual(values["Balance check"], "Matches")
        self.assertEqual(values["Rows counted"], 3)
        self.assertEqual(values["Rows left out (see Needs Review)"], 1)

    def test_summary_has_no_formulas(self):
        # The numbers are fixed values from Python, so nothing can change or break in Excel.
        for row in self.book["Summary"].iter_rows():
            for cell in row:
                self.assertNotEqual(cell.data_type, "f", f"formula found in {cell.coordinate}")

    # ----- Transactions -----

    def test_transactions_has_only_counted_rows_and_adds_up(self):
        self.assertEqual(self.column("Transactions", "Source line"), [2, 3, 4])
        debits = sum(v or 0 for v in self.column("Transactions", "Debit"))
        self.assertAlmostEqual(debits, float(self.summary["money_out"]), places=2)

    def test_narration_starting_with_equals_is_plain_text(self):
        # Formula injection guard: '=HYPERLINK(...)' from a bank file must not become a live formula.
        sheet = self.book["Transactions"]
        cell = sheet.cell(row=3, column=2)                     # line 3's Narration
        self.assertEqual(cell.value, FORMULA_TEXT)
        self.assertEqual(cell.data_type, "s")                  # "s" = text, "f" would be a formula

    # ----- Needs Review -----

    def test_needs_review_lists_left_out_and_noted_rows(self):
        self.assertEqual(self.column("Needs Review", "Source line"), [3, 5])
        self.assertEqual(self.column("Needs Review", "Status"), ["Counted", "Left out"])

    def test_needs_review_shows_original_text_and_advice(self):
        self.assertEqual(self.column("Needs Review", "Debit")[0], " 1,355.21 ")   # exactly as in the file
        advice = self.column("Needs Review", "What to do")
        self.assertIn("rules.csv", advice[0])                                   # Uncategorised
        self.assertIn("already left out", advice[1])                            # duplicate


class ExcelReportEdgeTests(unittest.TestCase):

    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.folder = Path(self._temp.name)

    def tearDown(self):
        self._temp.cleanup()

    def test_month_with_nothing_to_review_says_so(self):
        rows = clean_rows([raw(2, "01/10/2026", "NEFT-SALARY", "R1", "", "5,000.00", "6,000.00")])
        categorise_rows(rows, [{"line": 2, "keyword": "SALARY", "category": "Salary", "applies_to": ""}])
        path = write_report(summarise_month(rows, 2026, 10), self.folder)
        book = load_workbook(path)
        self.assertEqual(book["Needs Review"]["A2"].value, "Nothing to review for this month.")
        book.close()

    def test_file_open_in_excel_gives_plain_message(self):
        # We can't open Excel in a test, so we pretend: mock.patch makes save() fail
        # the same way Windows does when Excel has the file open (PermissionError).
        with mock.patch("bank_report.excel_report.Workbook.save", side_effect=PermissionError):
            with self.assertRaises(ReportError) as caught:
                write_report(october_summary(), self.folder)
        self.assertIn("Is it open in Excel?", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
