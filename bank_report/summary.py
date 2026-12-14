"""
bank_report/summary.py  (Step 7: monthly summary)

Takes the cleaned, checked and categorised rows and works out the numbers
for ONE month (the Summary sheet of the report):

  1. Headline : opening balance + money in - money out = expected closing balance,
                compared with the statement's own closing balance (warning if different).
  2. Table    : one line per category with Count, Money in, Money out, Net.

Which rows count:
  - Only rows WITHOUT issues count in totals (e.g. the exact duplicate is left out).
  - Rows of the month WITH issues are listed as "left out" (they go to Needs Review).
  - Rows whose date could not be read can't be placed in any month, so they are
    listed as "undated" in EVERY month's summary (and on every Needs Review sheet).

Note: like the balance check in Step 4, this assumes the statement lists
the oldest transaction first.

Try it:
  python -m bank_report.summary
"""

from decimal import Decimal

from bank_report.categoriser import UNCATEGORISED

ZERO = Decimal("0.00")


def _opening_balance(rows, month_rows):
    """
    Balance just before the month's first row.
      - Normally: the Balance of the last row BEFORE this month in the file.
      - First month in the file (no earlier row): first row's Balance minus its Amount.
    Returns None if it can't be worked out.
    """
    if not month_rows:
        return None
    first_index = next(i for i, r in enumerate(rows) if r is month_rows[0])
    earlier = [r["Balance"] for r in rows[:first_index] if r["Balance"] is not None]
    if earlier:
        return earlier[-1]
    first = month_rows[0]
    if first["Balance"] is None or first["Amount"] is None:
        return None
    return first["Balance"] - first["Amount"]


def summarise_month(rows, year, month):
    """
    Build the summary for one month, e.g. summarise_month(rows, 2026, 10).
    Returns a dict (see the bottom of this function for what is in it).
    """
    # 1. Filter: which rows belong to this month? (like a SnapLogic Filter snap)
    month_rows = [r for r in rows if r["Date"] and (r["Date"].year, r["Date"].month) == (year, month)]
    counted = [r for r in month_rows if not r["issues"]]
    left_out = [r for r in month_rows if r["issues"]]
    undated = [r for r in rows if r["Date"] is None]

    # 2. Group by category and add up (like a SnapLogic Aggregate snap)
    table = {}
    for r in counted:
        line = table.setdefault(r["Category"], {"Category": r["Category"], "Count": 0,
                                                "Money in": ZERO, "Money out": ZERO})
        line["Count"] += 1
        if r["Amount"] > 0:
            line["Money in"] += r["Amount"]
        else:
            line["Money out"] += -r["Amount"]
    for line in table.values():
        line["Net"] = line["Money in"] - line["Money out"]
    # Alphabetical order, with Uncategorised always at the bottom
    categories = sorted(table.values(), key=lambda l: (l["Category"] == UNCATEGORISED, l["Category"]))

    money_in = sum((l["Money in"] for l in categories), ZERO)
    money_out = sum((l["Money out"] for l in categories), ZERO)

    # 3. Headline balances, taken from the statement's own Balance column.
    #    We use ALL rows here (also left-out ones): the Balance column is what the bank says,
    #    so a missing or unreadable row in the totals makes the check fail, as it should.
    opening = _opening_balance(rows, month_rows)
    month_balances = [r["Balance"] for r in month_rows if r["Balance"] is not None]
    closing = month_balances[-1] if month_balances else None     # balance after the month's last row
    if opening is not None and closing is not None:
        expected_closing = opening + money_in - money_out
        balance_ok = expected_closing == closing
    else:
        expected_closing = balance_ok = None

    # 4. Plain-language warnings for the headline
    warnings = []
    if not month_rows:
        warnings.append(f"No transactions found for {year}-{month:02d}")
    if balance_ok is False:
        warnings.append(f"Balance check failed: expected closing {expected_closing:,.2f}, "
                        f"statement says {closing:,.2f}. Some rows may be missing or left out.")
    if left_out:
        warnings.append(f"{len(left_out)} row(s) of this month left out of totals: see Needs Review")
    if undated:
        warnings.append(f"{len(undated)} row(s) have an unreadable date and are in no month: see Needs Review")

    return {
        "month": f"{year}-{month:02d}",
        "opening": opening,                 # Decimal or None
        "money_in": money_in,
        "money_out": money_out,
        "net": money_in - money_out,
        "expected_closing": expected_closing,
        "closing": closing,
        "balance_ok": balance_ok,           # True / False / None (no rows to check)
        "categories": categories,           # list of {Category, Count, Money in, Money out, Net}
        "counted_rows": counted,            # rows in the totals (Transactions sheet)
        "left_out_rows": left_out,          # rows of this month with issues (Needs Review)
        "undated_rows": undated,            # rows with no readable date (Needs Review, every month)
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# Quick manual check: python -m bank_report.summary
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import sys
    from bank_report.categoriser import categorise_rows, load_rules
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
    categorise_rows(rows, load_rules(RULES))

    for year, month in [(2026, 10), (2026, 11)]:
        s = summarise_month(rows, year, month)
        check = {True: "✔ matches", False: "✘ DOES NOT MATCH", None: "-"}[s["balance_ok"]]
        print(f"=============== {s['month']} ===============")
        print(f"Opening balance   {s['opening']:>12,.2f}")
        print(f"+ Money in        {s['money_in']:>12,.2f}")
        print(f"- Money out       {s['money_out']:>12,.2f}")
        print(f"= Expected close  {s['expected_closing']:>12,.2f}")
        print(f"Statement close   {s['closing']:>12,.2f}   {check}")
        print(f"Rows counted {len(s['counted_rows'])} · left out {len(s['left_out_rows'])} "
              f"· undated {len(s['undated_rows'])}")
        for w in s["warnings"]:
            print(f"  WARNING: {w}")
        print(f"\n  {'Category':<16}{'Count':>6}{'Money in':>13}{'Money out':>13}{'Net':>13}")
        for l in s["categories"]:
            print(f"  {l['Category']:<16}{l['Count']:>6}{l['Money in']:>13,.2f}"
                  f"{l['Money out']:>13,.2f}{l['Net']:>+13,.2f}")
        print()
