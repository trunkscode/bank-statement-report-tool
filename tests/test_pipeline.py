"""
tests/test_pipeline.py  (Step 10: the whole pipeline on the sample file)

Runs every step together on sample_data/fake_statement.csv, with the real
bank_profiles.csv and rules.csv, and checks the numbers that were confirmed by hand
while building Steps 3-7. If any step changes its behaviour, a number here changes.

Note: if you change the generator, the sample CSV or rules.csv on purpose,
these expected numbers must be updated too.

Run from the project folder:
  python -m unittest tests.test_pipeline -v
"""

import unittest
from decimal import Decimal
from pathlib import Path

from bank_report.categoriser import categorise_rows, load_rules
from bank_report.cleaner import clean_rows
from bank_report.duplicates import find_duplicates
from bank_report.reader import load_profile, read_statement
from bank_report.summary import summarise_month

PROJECT_FOLDER = Path(__file__).resolve().parents[1]
SAMPLE = PROJECT_FOLDER / "sample_data" / "fake_statement.csv"
PROFILES = PROJECT_FOLDER / "bank_profiles.csv"
RULES = PROJECT_FOLDER / "rules.csv"


class SampleStatementPipelineTests(unittest.TestCase):

    # setUpClass runs ONCE for the whole class (not before every test): the pipeline runs one time
    # and every test below checks a different part of the result.
    @classmethod
    def setUpClass(cls):
        _columns, settings = load_profile(PROFILES, "fake_bank")
        cls.header_line, raw_rows, cls.dropped = read_statement(SAMPLE, PROFILES, "fake_bank")
        cls.rows = clean_rows(raw_rows, settings["date_order"])
        cls.exact, cls.near = find_duplicates(cls.rows)
        categorise_rows(cls.rows, load_rules(RULES))
        cls.by_line = {r["line"]: r for r in cls.rows}
        cls.october = summarise_month(cls.rows, 2026, 10)
        cls.november = summarise_month(cls.rows, 2026, 11)

    # ----- Step 3: reader -----

    def test_reader_finds_header_and_drops_junk(self):
        self.assertEqual(self.header_line, 6)
        self.assertEqual(len(self.rows), 63)                    # 62 real + 1 duplicate copy
        self.assertEqual(sorted(d["line"] for d in self.dropped), [1, 2, 3, 4, 5, 54, 64, 72, 73])

    # ----- Steps 4 and 5: cleaning and duplicates -----

    def test_only_the_exact_copy_has_an_issue(self):
        with_issues = [r["line"] for r in self.rows if r["issues"]]
        self.assertEqual(with_issues, [44])
        self.assertEqual(self.exact, [(44, 43)])

    def test_genuine_same_day_repeat_is_kept(self):
        self.assertEqual(self.near, [[27, 28]])
        self.assertEqual(self.by_line[27]["issues"], [])
        self.assertEqual(self.by_line[28]["issues"], [])

    def test_totals_match_the_statements_own_total_line(self):
        good = [r for r in self.rows if not r["issues"]]
        self.assertEqual(len(good), 62)
        self.assertEqual(sum(r["Debit"] or 0 for r in good), Decimal("113665.65"))
        self.assertEqual(sum(r["Credit"] or 0 for r in good), Decimal("184743.24"))

    # ----- Step 6: categoriser -----

    def test_uncategorised_rows(self):
        uncategorised = [r["line"] for r in self.rows if r["Category"] == "Uncategorised"]
        self.assertEqual(uncategorised, [11, 19, 32, 51])

    def test_refund_goes_to_refunds(self):
        self.assertEqual(self.by_line[42]["Category"], "Refunds")

    # ----- Step 7: monthly summaries -----

    def test_october_balances(self):
        s = self.october
        self.assertEqual(s["opening"], Decimal("50000.00"))
        self.assertEqual(s["closing"], Decimal("66081.27"))
        self.assertIs(s["balance_ok"], True)
        self.assertEqual(len(s["counted_rows"]), 40)
        self.assertEqual(len(s["left_out_rows"]), 1)

    def test_november_balances(self):
        s = self.november
        self.assertEqual(s["opening"], Decimal("66081.27"))      # = October's closing
        self.assertEqual(s["closing"], Decimal("121077.59"))
        self.assertIs(s["balance_ok"], True)
        self.assertEqual(len(s["counted_rows"]), 22)
        self.assertEqual(s["left_out_rows"], [])

    def test_two_months_together_equal_the_total_line(self):
        self.assertEqual(self.october["money_out"] + self.november["money_out"], Decimal("113665.65"))
        self.assertEqual(self.october["money_in"] + self.november["money_in"], Decimal("184743.24"))


if __name__ == "__main__":
    unittest.main()
