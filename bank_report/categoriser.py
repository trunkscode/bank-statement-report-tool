"""
bank_report/categoriser.py  (Step 6: give each row a category)

Rules live in an editable CSV file (rules.csv), so a client can change them without touching code:

    keyword,category,applies_to
    REFUND,Refunds,credit
    SWIGGY,Food,debit

How a rule matches a row:
  - keyword    : matches if it appears ANYWHERE in the Narration, ignoring upper/lower case.
                 'SWIGGY' matches 'UPI-SWIGGY-FOOD ORDER'.
  - applies_to : 'debit' (money out), 'credit' (money in), or blank (both).
  - Rules are checked from top to bottom, and the FIRST matching rule wins.
    So put specific rules (REFUND) above general ones (AMAZON).
  - No rule matches -> category 'Uncategorised', plus a note so it shows on Needs Review.
    The row still counts in totals.

Try it:
  python -m bank_report.categoriser
"""

import csv
from pathlib import Path

UNCATEGORISED = "Uncategorised"
ALLOWED_APPLIES_TO = {"", "debit", "credit"}


# ---------------------------------------------------------------------------
# 1. Read the rules file
# ---------------------------------------------------------------------------
def load_rules(rules_file):
    """
    Read rules.csv into a list of rules (kept in file order, because the first match wins).
    Each rule: {"line": 2, "keyword": "REFUND", "category": "Refunds", "applies_to": "credit"}
    A broken rules file stops the run with a plain message: it is a settings mistake to fix.
    """
    path = Path(rules_file)
    if not path.exists():
        raise ValueError(f"Rules file not found: {rules_file}")

    with path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        columns = [(c or "").strip().lower() for c in (reader.fieldnames or [])]
        for needed in ("keyword", "category"):
            if needed not in columns:
                raise ValueError(f"{rules_file}: header must have a '{needed}' column, found {columns}")

        rules = []
        for record in reader:
            # Tidy up: column names and values without extra spaces, names in lower case.
            record = {(k or "").strip().lower(): (v or "").strip() for k, v in record.items()}
            line = reader.line_num
            keyword, category = record.get("keyword", ""), record.get("category", "")
            applies_to = record.get("applies_to", "").lower()

            if not any(record.values()):                 # fully blank line: ignore
                continue
            if not keyword or not category:
                raise ValueError(f"{rules_file} line {line}: keyword and category are both required")
            if applies_to not in ALLOWED_APPLIES_TO:
                raise ValueError(f"{rules_file} line {line}: applies_to must be debit, credit or blank, "
                                 f"found '{applies_to}'")
            rules.append({"line": line, "keyword": keyword, "category": category, "applies_to": applies_to})

    if not rules:
        raise ValueError(f"{rules_file} has no rules")
    return rules


# ---------------------------------------------------------------------------
# 2. Categorise rows
# ---------------------------------------------------------------------------
def _direction(row):
    """'debit' for money out, 'credit' for money in, None if the amount couldn't be read."""
    amount = row["Amount"]
    if amount is None:
        return None
    return "debit" if amount < 0 else "credit"


def find_rule(row, rules):
    """Return the first rule that matches this row, or None."""
    narration = row["Narration"].casefold()               # casefold = lower case, works for all languages
    direction = _direction(row)
    for rule in rules:
        if rule["keyword"].casefold() not in narration:
            continue
        if rule["applies_to"] and rule["applies_to"] != direction:
            continue
        return rule
    return None


def categorise_rows(rows, rules):
    """
    Adds row["Category"] to every row (changes rows in place).
    Uncategorised rows also get a note, so they appear on Needs Review but still count.
    Returns a dict: category -> number of rows.
    """
    counts = {}
    for row in rows:
        rule = find_rule(row, rules)
        if rule:
            row["Category"] = rule["category"]
        else:
            row["Category"] = UNCATEGORISED
            row["notes"].append("Uncategorised: no rule in rules.csv matched this narration")
        counts[row["Category"]] = counts.get(row["Category"], 0) + 1
    return counts


# ---------------------------------------------------------------------------
# Quick manual check: python -m bank_report.categoriser
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import sys
    from bank_report.cleaner import clean_rows
    from bank_report.duplicates import find_duplicates
    from bank_report.reader import load_profile, read_statement

    # Windows may print with an old encoding (cp1252) that has no ₹ sign. UTF-8 has every character.
    sys.stdout.reconfigure(encoding="utf-8")

    PROFILES, PROFILE, RULES = "bank_profiles.csv", "fake_bank", "rules.csv"
    _columns, settings = load_profile(PROFILES, PROFILE)
    _header, raw_rows, _dropped = read_statement("sample_data/fake_statement.csv", PROFILES, PROFILE)
    rows = clean_rows(raw_rows, settings["date_order"])
    find_duplicates(rows)
    rules = load_rules(RULES)
    counts = categorise_rows(rows, rules)

    print(f"Rules loaded       : {len(rules)}")
    print(f"Rows categorised   : {len(rows)}")
    print("\nRows per category (all rows, including flagged ones):")
    for category, count in sorted(counts.items()):
        print(f"  {category:<16} {count:>3}")

    print("\nOne example per category:")
    seen = set()
    for r in rows:
        if r["Category"] not in seen:
            seen.add(r["Category"])
            kind = "credit" if (r["Amount"] or 0) > 0 else "debit"
            print(f"  line {r['line']:>2} {r['Narration']:<32} {kind:<6} -> {r['Category']}")

    print("\nUncategorised rows (these get a note for Needs Review):")
    for r in rows:
        if r["Category"] == UNCATEGORISED:
            print(f"  line {r['line']:>2} {r['Narration']}")
