"""
tests/test_summary.py  (Step 10: tests for bank_report/summary.py)

Checks the monthly numbers: opening + money in - money out = expected closing,
compared with the statement's own closing balance; the category table; and
which rows count, are left out, or are undated.

The rows here are built by hand in their CLEANED shape (as if Steps 3-6 already ran),
so each test controls exactly which rows have issues.

Run from the project folder:
  python -m unittest tests.test_summary -v
"""

import unittest
from datetime import date
from decimal import Decimal

from bank_report.summary import summarise_month


def row(line, day, amount, balance, category="Food", issues=(), month=10):
    """Helper: one cleaned row. day=None means the date could not be read."""
    return {
        "line": line,
        "Date": None if day is None else date(2026, month, day),
        "Narration": f"ROW {line}",
        "Amount": None if amount is None else Decimal(amount),
        "Balance": None if balance is None else Decimal(balance),
        "Category": category,
        "issues": list(issues),
        "notes": [],
    }


# A small two-month statement that adds up. Opening balance before line 2 = 1000.00.
def good_statement():
    return [
        row(2, 1, "5000.00", "6000.00", "Salary"),
        row(3, 5, "-250.00", "5750.00", "Food"),
        row(4, 9, "-1200.00", "4550.00", "Uncategorised"),
        row(5, 20, "-50.00", "4500.00", "Food"),
        row(6, 2, "-500.00", "4000.00", "Bills", month=11),
    ]


class HeadlineTests(unittest.TestCase):

    def test_first_month_adds_up(self):
        s = summarise_month(good_statement(), 2026, 10)
        self.assertEqual(s["month"], "2026-10")
        self.assertEqual(s["opening"], Decimal("1000.00"))       # first Balance - first Amount
        self.assertEqual(s["money_in"], Decimal("5000.00"))
        self.assertEqual(s["money_out"], Decimal("1500.00"))
        self.assertEqual(s["net"], Decimal("3500.00"))
        self.assertEqual(s["expected_closing"], Decimal("4500.00"))
        self.assertEqual(s["closing"], Decimal("4500.00"))
        self.assertIs(s["balance_ok"], True)
        self.assertEqual(s["warnings"], [])

    def test_next_month_opens_with_last_balance_before_it(self):
        s = summarise_month(good_statement(), 2026, 11)
        self.assertEqual(s["opening"], Decimal("4500.00"))
        self.assertEqual(s["closing"], Decimal("4000.00"))
        self.assertIs(s["balance_ok"], True)

    def test_only_rows_of_the_chosen_month_count(self):
        s = summarise_month(good_statement(), 2026, 11)
        self.assertEqual([r["line"] for r in s["counted_rows"]], [6])


class CategoryTableTests(unittest.TestCase):

    def test_table_is_alphabetical_with_uncategorised_last(self):
        s = summarise_month(good_statement(), 2026, 10)
        self.assertEqual([c["Category"] for c in s["categories"]], ["Food", "Salary", "Uncategorised"])

    def test_each_category_line_adds_up(self):
        s = summarise_month(good_statement(), 2026, 10)
        food = s["categories"][0]
        self.assertEqual(food, {"Category": "Food", "Count": 2, "Money in": Decimal("0.00"),
                                "Money out": Decimal("300.00"), "Net": Decimal("-300.00")})


class LeftOutRowTests(unittest.TestCase):

    def test_exact_duplicate_is_left_out_and_balance_still_matches(self):
        # Line 4 is a copy of line 3 (same balance): leaving it out is exactly right.
        rows = [
            row(2, 1, "5000.00", "6000.00", "Salary"),
            row(3, 5, "-250.00", "5750.00"),
            row(4, 5, "-250.00", "5750.00", issues=["Duplicate: exact copy of line 3."]),
        ]
        s = summarise_month(rows, 2026, 10)
        self.assertEqual(s["money_out"], Decimal("250.00"))         # counted once, not twice
        self.assertEqual([r["line"] for r in s["left_out_rows"]], [4])
        self.assertIs(s["balance_ok"], True)
        self.assertIn("1 row(s) of this month left out of totals", s["warnings"][0])

    def test_bad_row_at_end_of_month_makes_the_check_fail(self):
        # Regression test for the Step 7 fix: the last row's amount can't be read, but the
        # bank's balance shows money went out. The closing balance must come from that row,
        # so the check fails instead of quietly matching.
        rows = [
            row(2, 1, "5000.00", "6000.00", "Salary"),
            row(3, 5, "-250.00", "5750.00"),
            row(4, 30, None, "5000.00", issues=["Debit: could not read amount 'abc'"]),
        ]
        s = summarise_month(rows, 2026, 10)
        self.assertEqual(s["closing"], Decimal("5000.00"))
        self.assertEqual(s["expected_closing"], Decimal("5750.00"))
        self.assertIs(s["balance_ok"], False)
        self.assertTrue(any("Balance check failed: expected closing 5,750.00, statement says 5,000.00"
                            in w for w in s["warnings"]))

    def test_undated_rows_are_listed_in_every_month(self):
        rows = good_statement() + [row(7, None, "-99.00", "3901.00", issues=["Date: date is empty"])]
        for month in (10, 11):
            with self.subTest(month=month):
                s = summarise_month(rows, 2026, month)
                self.assertEqual([r["line"] for r in s["undated_rows"]], [7])
                self.assertTrue(any("unreadable date" in w for w in s["warnings"]))


class EmptyMonthTests(unittest.TestCase):

    def test_month_with_no_rows_warns_and_skips_the_check(self):
        s = summarise_month(good_statement(), 2026, 12)
        self.assertEqual(s["counted_rows"], [])
        self.assertIsNone(s["balance_ok"])
        self.assertIn("No transactions found for 2026-12", s["warnings"])


if __name__ == "__main__":
    unittest.main()
