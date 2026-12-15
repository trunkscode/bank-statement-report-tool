"""
tests/test_cleaner.py  (Step 10: tests for bank_report/cleaner.py)

Checks that date and money text becomes real values, that problems are
marked on the row (never dropped, never a crash), and the balance check.

Run from the project folder:
  python -m unittest tests.test_cleaner -v
"""

import unittest
from datetime import date
from decimal import Decimal

from bank_report.cleaner import clean_row, clean_rows, parse_date, parse_money


def raw_row(line, date_text="01/10/2026", narration="TEST", debit="", credit="", balance=""):
    """Helper: build one raw row, the same shape the reader returns."""
    return {"line": line, "Date": date_text, "Narration": narration, "Ref No": f"R{line}",
            "Debit": debit, "Credit": credit, "Balance": balance}


class ParseDateTests(unittest.TestCase):

    def test_day_first_is_the_default(self):
        self.assertEqual(parse_date("05/10/2026"), date(2026, 10, 5))          # 5 Oct

    def test_month_first_setting(self):
        self.assertEqual(parse_date("05/10/2026", "month_first"), date(2026, 5, 10))  # May 10

    def test_other_separators(self):
        self.assertEqual(parse_date("05-10-2026"), date(2026, 10, 5))
        self.assertEqual(parse_date("05.10.2026"), date(2026, 10, 5))

    def test_two_digit_year_is_20YY(self):
        self.assertEqual(parse_date("01-10-26"), date(2026, 10, 1))

    def test_month_written_as_a_word(self):
        self.assertEqual(parse_date("12-Oct-2026"), date(2026, 10, 12))
        self.assertEqual(parse_date("12 October 2026"), date(2026, 10, 12))

    def test_year_first_ignores_the_date_order_setting(self):
        self.assertEqual(parse_date("2026-10-05", "month_first"), date(2026, 10, 5))

    def test_spaces_around_the_date_are_ignored(self):
        self.assertEqual(parse_date("  05/10/2026 "), date(2026, 10, 5))

    def test_impossible_date_gives_plain_reason(self):
        with self.assertRaises(ValueError) as caught:
            parse_date("31/02/2026")
        self.assertIn("does not exist", str(caught.exception))

    def test_unknown_month_name(self):
        with self.assertRaises(ValueError) as caught:
            parse_date("12-Abc-2026")
        self.assertIn("unknown month name", str(caught.exception))

    def test_empty_and_unreadable_dates(self):
        with self.assertRaises(ValueError) as caught:
            parse_date("   ")
        self.assertIn("empty", str(caught.exception))
        with self.assertRaises(ValueError) as caught:
            parse_date("next tuesday")
        self.assertIn("could not read date", str(caught.exception))


class ParseMoneyTests(unittest.TestCase):

    def test_commas_spaces_and_rupee_marks_are_removed(self):
        self.assertEqual(parse_money(" 18,000.00 "), Decimal("18000.00"))
        self.assertEqual(parse_money("₹1,355.21"), Decimal("1355.21"))
        self.assertEqual(parse_money("Rs. 500"), Decimal("500"))
        self.assertEqual(parse_money("INR 1,00,000.50"), Decimal("100000.50"))   # Indian grouping

    def test_result_is_exact_decimal_not_float(self):
        # With normal floats, 0.1 + 0.2 is 0.30000000000000004. Decimal stays exact.
        self.assertEqual(parse_money("0.10") + parse_money("0.20"), Decimal("0.30"))

    def test_empty_cell_means_no_value(self):
        self.assertIsNone(parse_money(""))
        self.assertIsNone(parse_money("   "))

    def test_text_that_is_not_a_number(self):
        for bad in ["abc", "12.34.56", "NaN", "Infinity"]:
            with self.subTest(text=bad):                    # subTest: report each value on its own
                with self.assertRaises(ValueError):
                    parse_money(bad)


class CleanRowTests(unittest.TestCase):

    def test_amount_is_credit_minus_debit(self):
        money_out = clean_row(raw_row(1, debit="250.00", balance="750.00"), "day_first")
        money_in = clean_row(raw_row(2, credit="1,000.00", balance="1750.00"), "day_first")
        self.assertEqual(money_out["Amount"], Decimal("-250.00"))
        self.assertEqual(money_in["Amount"], Decimal("1000.00"))
        self.assertEqual(money_out["issues"], [])

    def test_bad_date_is_kept_with_an_issue_not_dropped(self):
        row = clean_row(raw_row(1, date_text="31/02/2026", debit="10", balance="90"), "day_first")
        self.assertIsNone(row["Date"])
        self.assertEqual(row["Amount"], Decimal("-10"))     # the rest of the row is still read
        self.assertTrue(any(i.startswith("Date:") for i in row["issues"]))

    def test_debit_and_credit_both_filled(self):
        row = clean_row(raw_row(1, debit="10", credit="20", balance="10"), "day_first")
        self.assertIn("Debit and Credit are both filled", row["issues"])
        self.assertIsNone(row["Amount"])

    def test_debit_and_credit_both_empty(self):
        row = clean_row(raw_row(1, balance="10"), "day_first")
        self.assertIn("Debit and Credit are both empty", row["issues"])

    def test_empty_balance_is_an_issue(self):
        row = clean_row(raw_row(1, debit="10"), "day_first")
        self.assertIn("Balance: empty", row["issues"])

    def test_signed_amount_column_fills_debit_and_credit(self):
        raw = {"line": 1, "Date": "01/10/2026", "Narration": "X", "Ref No": "",
               "Amount": "-250.00", "Balance": "750.00"}
        row = clean_row(raw, "day_first")
        self.assertEqual(row["Debit"], Decimal("250.00"))
        self.assertIsNone(row["Credit"])
        self.assertEqual(row["issues"], [])

    def test_original_text_is_kept(self):
        raw = raw_row(1, debit=" 1,355.21 ", balance="100")
        row = clean_row(raw, "day_first")
        self.assertEqual(row["raw"]["Debit"], " 1,355.21 ")


class BalanceCheckTests(unittest.TestCase):

    def test_running_balance_that_adds_up_has_no_issues(self):
        rows = clean_rows([
            raw_row(1, credit="1000", balance="1000"),
            raw_row(2, debit="300", balance="700"),
            raw_row(3, credit="50", balance="750"),
        ])
        self.assertEqual([r["issues"] for r in rows], [[], [], []])

    def test_balance_mismatch_is_flagged_on_that_row_only(self):
        rows = clean_rows([
            raw_row(1, credit="1000", balance="1000"),
            raw_row(2, debit="300", balance="600"),           # should be 700
            raw_row(3, debit="100", balance="500"),           # 600 - 100 = 500: fine
        ])
        self.assertEqual(rows[0]["issues"], [])
        self.assertEqual(len(rows[1]["issues"]), 1)
        self.assertIn("expected 700.00, statement says 600.00", rows[1]["issues"][0])
        self.assertEqual(rows[2]["issues"], [])

    def test_first_row_is_not_checked(self):
        # We don't know the balance before the first row, so it can't be wrong.
        rows = clean_rows([raw_row(1, debit="300", balance="12345")])
        self.assertEqual(rows[0]["issues"], [])


if __name__ == "__main__":
    unittest.main()
