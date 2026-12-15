"""
tests/test_duplicates.py  (Step 10: tests for bank_report/duplicates.py)

The most important rule of the tool: a doubtful row is never deleted.
  - Genuine same-day repeats (e.g. two real Swiggy orders) count normally, with a note.
  - Only an exact copy (same Date, Narration, Ref No, Amount AND Balance) is left out.

The rows go through the real cleaner first (clean_rows), so the balance check runs too,
just like in a real run.

Run from the project folder:
  python -m unittest tests.test_duplicates -v
"""

import unittest
from decimal import Decimal

from bank_report.cleaner import clean_rows
from bank_report.duplicates import find_duplicates

OPENING = Decimal("1000.00")


def statement(entries):
    """
    Helper: build raw rows from (date, narration, ref, debit, credit) with a CORRECT running
    balance, so a row only gets an issue for the reason a test is about.
    Line numbers start at 2 (line 1 would be the header).
    """
    rows, balance = [], OPENING
    for offset, (date_text, narration, ref, debit, credit) in enumerate(entries):
        balance = balance - Decimal(debit or "0") + Decimal(credit or "0")
        rows.append({"line": offset + 2, "Date": date_text, "Narration": narration, "Ref No": ref,
                     "Debit": debit, "Credit": credit, "Balance": f"{balance:.2f}"})
    return rows


def exact_copy(raw, line):
    """Helper: a word-for-word copy of a raw row, placed on another line."""
    copy = dict(raw)
    copy["line"] = line
    return copy


def run(raw_rows):
    rows = clean_rows(raw_rows)
    exact, near = find_duplicates(rows)
    return {r["line"]: r for r in rows}, exact, near


class SameDayRepeatTests(unittest.TestCase):

    def test_genuine_same_day_repeats_are_not_deleted(self):
        # Two real Swiggy orders: same day, same text, same amount, but different Ref No and Balance.
        rows, exact, near = run(statement([
            ("05/10/2026", "UPI-SWIGGY", "UPI111", "250.00", ""),
            ("05/10/2026", "UPI-SWIGGY", "UPI222", "250.00", ""),
        ]))
        self.assertEqual(sorted(rows), [2, 3])                 # both rows are still there
        self.assertEqual(rows[2]["issues"], [])                # neither is left out of totals
        self.assertEqual(rows[3]["issues"], [])
        self.assertIn("Same-day repeat with line 3", rows[2]["notes"][0])   # both get a note
        self.assertIn("Same-day repeat with line 2", rows[3]["notes"][0])
        self.assertEqual(exact, [])
        self.assertEqual(near, [[2, 3]])

    def test_three_repeats_name_both_other_lines(self):
        rows, _exact, near = run(statement([
            ("05/10/2026", "UPI-SWIGGY", "UPI111", "250.00", ""),
            ("05/10/2026", "UPI-SWIGGY", "UPI222", "250.00", ""),
            ("05/10/2026", "UPI-SWIGGY", "UPI333", "250.00", ""),
        ]))
        self.assertIn("Same-day repeat with lines 2, 3", rows[4]["notes"][0])
        self.assertEqual(near, [[2, 3, 4]])

    def test_same_order_on_different_days_is_not_a_repeat(self):
        rows, _exact, near = run(statement([
            ("05/10/2026", "UPI-SWIGGY", "UPI111", "250.00", ""),
            ("06/10/2026", "UPI-SWIGGY", "UPI222", "250.00", ""),
        ]))
        self.assertEqual(near, [])
        self.assertEqual(rows[2]["notes"], [])

    def test_different_amount_same_day_is_not_a_repeat(self):
        _rows, _exact, near = run(statement([
            ("05/10/2026", "UPI-SWIGGY", "UPI111", "250.00", ""),
            ("05/10/2026", "UPI-SWIGGY", "UPI222", "180.00", ""),
        ]))
        self.assertEqual(near, [])


class ExactDuplicateTests(unittest.TestCase):

    def test_copy_directly_below_gets_one_combined_reason(self):
        raw = statement([
            ("05/10/2026", "NEFT-SALARY", "SAL1", "", "5000.00"),
            ("06/10/2026", "UPI-SWIGGY", "UPI111", "250.00", ""),
        ])
        raw.append(exact_copy(raw[1], line=4))                 # line 4 = copy of line 3
        rows, exact, near = run(raw)

        self.assertEqual(rows[3]["issues"], [])                # the first copy counts normally
        self.assertEqual(len(rows[4]["issues"]), 1)            # ONE reason, no separate mismatch
        self.assertIn("exact copy of line 3", rows[4]["issues"][0])
        self.assertIn("balance did not change", rows[4]["issues"][0])
        self.assertEqual(exact, [(4, 3)])
        self.assertEqual(near, [])                             # the copy is not also a "repeat"

    def test_far_away_copy_keeps_both_reasons(self):
        raw = statement([
            ("05/10/2026", "UPI-SWIGGY", "UPI111", "250.00", ""),
            ("06/10/2026", "NEFT-SALARY", "SAL1", "", "5000.00"),
        ])
        raw.append(exact_copy(raw[0], line=4))                 # line 4 = copy of line 2, not just above
        rows, exact, _near = run(raw)

        issues = rows[4]["issues"]
        self.assertEqual(len(issues), 2)
        self.assertTrue(any("exact copy of line 2" in i for i in issues))
        self.assertTrue(any(i.startswith("Balance: mismatch") for i in issues))
        self.assertEqual(exact, [(4, 2)])

    def test_same_everything_but_ref_no_is_not_an_exact_duplicate(self):
        # Same date, text, amount and even balance: still not a copy if the Ref No differs.
        raw = statement([("05/10/2026", "UPI-SWIGGY", "UPI111", "250.00", "")])
        copy = exact_copy(raw[0], line=3)
        copy["Ref No"] = "UPI999"
        rows, exact, _near = run(raw + [copy])
        self.assertEqual(exact, [])
        self.assertFalse(any(i.startswith("Duplicate:") for i in rows[3]["issues"]))

    def test_rows_are_never_deleted(self):
        raw = statement([
            ("05/10/2026", "UPI-SWIGGY", "UPI111", "250.00", ""),
            ("05/10/2026", "UPI-SWIGGY", "UPI222", "250.00", ""),
        ])
        raw.append(exact_copy(raw[1], line=4))
        rows, _exact, _near = run(raw)
        self.assertEqual(sorted(rows), [2, 3, 4])               # 3 rows in, 3 rows out


class UnreadableRowTests(unittest.TestCase):

    def test_rows_without_a_date_are_not_grouped_as_repeats(self):
        raw = statement([
            ("05/10/2026", "UPI-SWIGGY", "UPI111", "250.00", ""),
            ("05/10/2026", "UPI-SWIGGY", "UPI222", "250.00", ""),
        ])
        raw[0]["Date"] = raw[1]["Date"] = "not a date"
        rows, _exact, near = run(raw)
        self.assertEqual(near, [])
        self.assertEqual(rows[2]["notes"], [])


if __name__ == "__main__":
    unittest.main()
