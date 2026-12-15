"""
tests/test_categoriser.py  (Step 10: tests for bank_report/categoriser.py)

Checks how rules from rules.csv match rows (contains, ignore case, first match wins,
debit/credit/blank), the Uncategorised bucket, and that a broken rules file stops
with a plain message that names the line.

Run from the project folder:
  python -m unittest tests.test_categoriser -v
"""

import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from bank_report.categoriser import categorise_rows, find_rule, load_rules


def row(narration, amount):
    """Helper: a cleaned row with only the fields the categoriser looks at."""
    return {"line": 2, "Narration": narration,
            "Amount": None if amount is None else Decimal(amount), "notes": []}


def rule(keyword, category, applies_to=""):
    """Helper: one rule, the same shape load_rules returns."""
    return {"line": 2, "keyword": keyword, "category": category, "applies_to": applies_to}


class MatchingTests(unittest.TestCase):

    def test_keyword_matches_anywhere_ignoring_case(self):
        rules = [rule("swiggy", "Food")]
        self.assertEqual(find_rule(row("UPI-SWIGGY-FOOD ORDER", "-250"), rules)["category"], "Food")

    def test_first_matching_rule_wins(self):
        # A refund from Amazon: REFUND is above AMAZON in the file, so it wins.
        rules = [rule("REFUND", "Refunds"), rule("AMAZON", "Shopping")]
        self.assertEqual(find_rule(row("AMAZON REFUND 123", "499"), rules)["category"], "Refunds")

    def test_debit_rule_ignores_money_in(self):
        rules = [rule("AMAZON", "Shopping", "debit")]
        self.assertEqual(find_rule(row("AMAZON PURCHASE", "-499"), rules)["category"], "Shopping")
        self.assertIsNone(find_rule(row("AMAZON PAYOUT", "499"), rules))

    def test_credit_rule_ignores_money_out(self):
        rules = [rule("REFUND", "Refunds", "credit")]
        self.assertIsNone(find_rule(row("REFUND FEE", "-10"), rules))

    def test_unreadable_amount_only_matches_blank_applies_to(self):
        # Without an amount we don't know if it's money in or out.
        rules = [rule("SWIGGY", "Food", "debit"), rule("SWIGGY", "Food (either way)")]
        self.assertEqual(find_rule(row("UPI-SWIGGY", None), rules)["category"], "Food (either way)")


class CategoriseRowsTests(unittest.TestCase):

    def test_every_row_gets_a_category_and_counts_are_returned(self):
        rows = [row("UPI-SWIGGY", "-250"), row("UPI-SWIGGY", "-180"), row("PETROL PUMP", "-900")]
        counts = categorise_rows(rows, [rule("SWIGGY", "Food")])
        self.assertEqual([r["Category"] for r in rows], ["Food", "Food", "Uncategorised"])
        self.assertEqual(counts, {"Food": 2, "Uncategorised": 1})

    def test_uncategorised_row_gets_a_note_but_no_issue(self):
        rows = [row("PETROL PUMP", "-900")]
        categorise_rows(rows, [rule("SWIGGY", "Food")])
        self.assertIn("Uncategorised", rows[0]["notes"][0])
        self.assertNotIn("issues", rows[0])                    # the categoriser never adds issues


class LoadRulesTests(unittest.TestCase):

    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.folder = Path(self._temp.name)

    def tearDown(self):
        self._temp.cleanup()

    def rules_file(self, text):
        path = self.folder / "rules.csv"
        path.write_text(text, encoding="utf-8", newline="")
        return path

    def assert_refused(self, text, *words):
        """Helper: loading this text must stop with a message containing all the words."""
        with self.assertRaises(ValueError) as caught:
            load_rules(self.rules_file(text))
        for word in words:
            self.assertIn(word, str(caught.exception))

    def test_rules_load_in_file_order_with_spaces_tidied(self):
        rules = load_rules(self.rules_file(
            "keyword,category,applies_to\n"
            " REFUND , Refunds , CREDIT \n"
            "\n"                                                 # blank line: ignored
            "SWIGGY,Food,\n"))
        self.assertEqual([(r["keyword"], r["category"], r["applies_to"]) for r in rules],
                         [("REFUND", "Refunds", "credit"), ("SWIGGY", "Food", "")])

    def test_applies_to_column_is_optional(self):
        rules = load_rules(self.rules_file("keyword,category\nSWIGGY,Food\n"))
        self.assertEqual(rules[0]["applies_to"], "")

    def test_missing_rules_file(self):
        with self.assertRaises(ValueError) as caught:
            load_rules(self.folder / "nope.csv")
        self.assertIn("Rules file not found", str(caught.exception))

    def test_header_without_category_column(self):
        self.assert_refused("keyword,group\nSWIGGY,Food\n", "'category' column")

    def test_rule_without_category_names_the_line(self):
        self.assert_refused("keyword,category,applies_to\nSWIGGY,Food,\nUBER,,\n",
                            "line 3", "both required")

    def test_bad_applies_to_names_the_line(self):
        self.assert_refused("keyword,category,applies_to\nSWIGGY,Food,sometimes\n",
                            "line 2", "debit, credit or blank")

    def test_file_with_no_rules(self):
        self.assert_refused("keyword,category,applies_to\n", "has no rules")


if __name__ == "__main__":
    unittest.main()
