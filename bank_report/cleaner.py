"""
bank_report/cleaner.py  (Step 4: parse dates and amounts)

Takes the raw rows from the reader and turns text into real values:
  - Date    : '05/10/2026', '01-10-26', '12-Oct-2026'  ->  a real date
  - Money   : ' 18,000.00 ', '₹1,355.21', '1377.87'    ->  an exact Decimal number
  - Amount  : new signed column = Credit - Debit (money out is negative)
  - Balance check: previous Balance + Amount must equal this row's Balance

A row with a problem is never dropped. It gets an "issues" list,
which later steps use to keep it out of totals and show it on Needs Review.

Try it:
  python -m bank_report.cleaner
"""

import re
from datetime import date
from decimal import Decimal, InvalidOperation

MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
          "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12}

# Date patterns we understand (re = "regular expression", a text pattern)
NUMERIC_DATE = re.compile(r"^(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{2}|\d{4})$")      # 05/10/2026, 01-10-26
MONTH_NAME_DATE = re.compile(r"^(\d{1,2})[\-/ ]([A-Za-z]{3,9})[\-/ ](\d{2}|\d{4})$")  # 12-Oct-2026
ISO_DATE = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})$")                          # 2026-10-05

# Text that may appear around money and should be removed
CURRENCY_MARKS = ["₹", "INR", "Rs.", "Rs"]


# ---------------------------------------------------------------------------
# 1. Dates
# ---------------------------------------------------------------------------
def _full_year(year_text):
    """'26' -> 2026 (two-digit years are always 20YY), '2026' -> 2026."""
    year = int(year_text)
    return 2000 + year if len(year_text) == 2 else year


def parse_date(text, date_order="day_first"):
    """
    Turn date text into a real date. Raises ValueError with a plain reason if it can't.
    date_order decides how 05/10/2026 is read: day_first = 5 Oct, month_first = May 10.
    """
    text = text.strip()
    if not text:
        raise ValueError("date is empty")

    try:
        m = ISO_DATE.match(text)                       # year first: never ambiguous
        if m:
            return date(int(m[1]), int(m[2]), int(m[3]))

        m = MONTH_NAME_DATE.match(text)                # month written as a word: never ambiguous
        if m:
            month = MONTHS.get(m[2][:3].casefold())
            if month is None:
                raise ValueError(f"unknown month name '{m[2]}'")
            return date(_full_year(m[3]), month, int(m[1]))

        m = NUMERIC_DATE.match(text)                   # all numbers: use the date_order setting
        if m:
            first, second = int(m[1]), int(m[2])
            day, month = (first, second) if date_order == "day_first" else (second, first)
            return date(_full_year(m[3]), month, day)
    except ValueError as error:
        # date() raises ValueError for impossible dates like 31/02/2026
        if "unknown month" in str(error):
            raise
        raise ValueError(f"date '{text}' does not exist") from None

    raise ValueError(f"could not read date '{text}'")


# ---------------------------------------------------------------------------
# 2. Money
# ---------------------------------------------------------------------------
def parse_money(text):
    """
    Turn money text into an exact Decimal. Empty text -> None (no value).
    Raises ValueError with a plain reason if it isn't a number.
    """
    cleaned = text.strip()
    for mark in CURRENCY_MARKS:
        cleaned = cleaned.replace(mark, "")
    cleaned = cleaned.replace(",", "").replace(" ", "")
    if cleaned == "":
        return None
    try:
        value = Decimal(cleaned)
    except InvalidOperation:
        raise ValueError(f"could not read amount '{text.strip()}'") from None
    if not value.is_finite():                           # Decimal accepts 'NaN'/'Infinity'; we don't
        raise ValueError(f"could not read amount '{text.strip()}'")
    return value


# ---------------------------------------------------------------------------
# 3. Clean every row
# ---------------------------------------------------------------------------
def clean_row(raw, date_order):
    """Clean one raw row from the reader. Problems go into row['issues'], never an exception."""
    issues = []

    def attempt(column, func, *args):
        """Run a parser; on failure note 'Column: reason' and return None."""
        try:
            return func(*args)
        except ValueError as error:
            issues.append(f"{column}: {error}")
            return None

    row = {
        "line": raw["line"],
        "Date": attempt("Date", parse_date, raw.get("Date", ""), date_order),
        "Narration": raw.get("Narration", "").strip(),
        "Ref No": raw.get("Ref No", "").strip(),
        "Balance": attempt("Balance", parse_money, raw.get("Balance", "")),
    }
    if row["Balance"] is None and raw.get("Balance", "").strip() == "":
        issues.append("Balance: empty")

    if "Amount" in raw:                                  # bank gives one signed column
        row["Amount"] = attempt("Amount", parse_money, raw["Amount"])
        if row["Amount"] is None and raw["Amount"].strip() == "":
            issues.append("Amount: empty")
        amount = row["Amount"]
        row["Debit"] = -amount if amount is not None and amount < 0 else None
        row["Credit"] = amount if amount is not None and amount > 0 else None
    else:                                                # bank gives Debit and Credit columns
        before = len(issues)
        row["Debit"] = attempt("Debit", parse_money, raw.get("Debit", ""))
        row["Credit"] = attempt("Credit", parse_money, raw.get("Credit", ""))
        row["Amount"] = None
        if len(issues) == before:                        # both read fine (or were empty)
            if row["Debit"] is not None and row["Credit"] is not None:
                issues.append("Debit and Credit are both filled")
            elif row["Debit"] is None and row["Credit"] is None:
                issues.append("Debit and Credit are both empty")
            else:
                row["Amount"] = (row["Credit"] or Decimal("0")) - (row["Debit"] or Decimal("0"))

    row["issues"] = issues                               # problems: row is left out of totals
    row["notes"] = []                                    # info only: row still counts (used from Step 5)
    row["raw"] = raw                                    # keep the original text for Needs Review
    return row


def check_balances(rows):
    """
    previous Balance + this Amount should equal this Balance.
    The first row can't be checked (we don't know the opening balance).
    """
    previous_balance = None
    for row in rows:
        if previous_balance is not None and row["Amount"] is not None and row["Balance"] is not None:
            expected = previous_balance + row["Amount"]
            if expected != row["Balance"]:
                row["issues"].append(
                    f"Balance: mismatch, expected {expected:,.2f}, statement says {row['Balance']:,.2f}")
        if row["Balance"] is not None:
            previous_balance = row["Balance"]


def clean_rows(raw_rows, date_order="day_first"):
    """The main function other steps call: clean all rows, then check balances."""
    rows = [clean_row(raw, date_order) for raw in raw_rows]
    check_balances(rows)
    return rows


# ---------------------------------------------------------------------------
# Quick manual check: python -m bank_report.cleaner
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import sys
    from bank_report.reader import load_profile, read_statement

    # Windows may print with an old encoding (cp1252) that has no ₹ sign. UTF-8 has every character.
    sys.stdout.reconfigure(encoding="utf-8")

    PROFILES, PROFILE = "bank_profiles.csv", "fake_bank"
    _columns, settings = load_profile(PROFILES, PROFILE)
    _header, raw_rows, _dropped = read_statement("sample_data/fake_statement.csv", PROFILES, PROFILE)
    rows = clean_rows(raw_rows, settings["date_order"])

    print(f"Date order setting : {settings['date_order']}")
    print(f"Rows cleaned       : {len(rows)}")

    print("\nExamples (raw text -> cleaned value):")
    by_line = {r["line"]: r for r in rows}
    for line, field in [(8, "Date"), (23, "Date"), (8, "Credit"), (10, "Debit"),
                        (50, "Debit"), (61, "Debit"), (71, "Credit")]:
        r = by_line[line]
        print(f"  line {line:>2} {field:<6}: {r['raw'][field]!r:<16} -> {r[field]}")
    print(f"  line 10 Amount: (Credit - Debit)  -> {by_line[10]['Amount']}")

    flagged = [r for r in rows if r["issues"]]
    print(f"\nRows with issues   : {len(flagged)}")
    for r in flagged:
        print(f"  line {r['line']}: {'; '.join(r['issues'])}")

    good = [r for r in rows if not r["issues"]]
    debits = sum((r["Debit"] or 0) for r in good)
    credits = sum((r["Credit"] or 0) for r in good)
    print(f"\nTotals of rows without issues:")
    print(f"  Debit  : {debits:,.2f}")
    print(f"  Credit : {credits:,.2f}")
    print(f"  (the statement's own TOTAL line says 113,665.65 and 184,743.24)")
