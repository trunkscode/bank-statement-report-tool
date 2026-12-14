"""
bank_report/duplicates.py  (Step 5: duplicate check)

Rules (strict, nothing is ever deleted):
  - EXACT DUPLICATE: same Date, Narration, Ref No, Amount AND Balance as an earlier row.
      The earlier row counts normally. The later copy gets an ISSUE
      ("exact duplicate of line N"), so it is left out of totals and shown on Needs Review.
  - NEAR REPEAT: same Date, Narration and Amount, but a different Ref No or Balance
      (e.g. two real Swiggy orders on the same day).
      All of them count normally. Each gets a NOTE so a human can glance at it.

Try it:
  python -m bank_report.duplicates
"""


def _exact_key(row):
    """Everything must match for a row to be a true copy."""
    return (row["Date"], row["Narration"], row["Ref No"], row["Amount"], row["Balance"])


def _near_key(row):
    """Looser match: same day, same description, same amount."""
    return (row["Date"], row["Narration"], row["Amount"])


def find_duplicates(rows):
    """
    Adds issues (exact duplicates) and notes (near repeats) to the rows. Changes rows in place.
    Returns (exact_duplicates, near_repeat_groups) for reporting:
      exact_duplicates   : list of (duplicate line, original line)
      near_repeat_groups : list of [line, line, ...]
    """
    # 1. Exact duplicates: remember the first line for each exact key.
    first_seen = {}
    exact_duplicates = []
    for index, row in enumerate(rows):
        key = _exact_key(row)
        if key in first_seen:
            original_line = first_seen[key]
            text = f"Duplicate: exact copy of line {original_line}."
            # A copy of the row directly above repeats its balance, so the balance check (Step 4)
            # also fails. That is not a second problem but proof of the copy: show one reason.
            mismatches = [i for i in row["issues"] if i.startswith("Balance: mismatch")]
            if mismatches and index > 0 and rows[index - 1]["line"] == original_line:
                for issue in mismatches:
                    row["issues"].remove(issue)
                text += " The balance did not change, which confirms it is a copy."
            row["issues"].append(text)
            exact_duplicates.append((row["line"], original_line))
        else:
            first_seen[key] = row["line"]

    # 2. Near repeats: group the remaining (non-duplicate) rows by the looser key.
    #    Rows we can't read (no date or amount) are skipped: they already have issues.
    groups = {}
    for row in rows:
        if row["Date"] is None or row["Amount"] is None:
            continue
        if any(i.startswith("Duplicate:") for i in row["issues"]):
            continue
        groups.setdefault(_near_key(row), []).append(row)

    near_repeat_groups = []
    for group in groups.values():
        if len(group) > 1:
            lines = [r["line"] for r in group]
            near_repeat_groups.append(lines)
            for r in group:
                other_lines = [str(n) for n in lines if n != r["line"]]
                word = "line" if len(other_lines) == 1 else "lines"
                r["notes"].append(
                    f"Same-day repeat with {word} {', '.join(other_lines)}: same date, narration and amount, "
                    f"different reference/balance. Looks genuine, counted normally.")

    return exact_duplicates, near_repeat_groups


# ---------------------------------------------------------------------------
# Quick manual check: python -m bank_report.duplicates
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import sys
    from bank_report.cleaner import clean_rows
    from bank_report.reader import load_profile, read_statement

    # Windows may print with an old encoding (cp1252) that has no ₹ sign. UTF-8 has every character.
    sys.stdout.reconfigure(encoding="utf-8")

    PROFILES, PROFILE = "bank_profiles.csv", "fake_bank"
    _columns, settings = load_profile(PROFILES, PROFILE)
    _header, raw_rows, _dropped = read_statement("sample_data/fake_statement.csv", PROFILES, PROFILE)
    rows = clean_rows(raw_rows, settings["date_order"])
    exact, near = find_duplicates(rows)

    print(f"Rows checked       : {len(rows)}")
    print(f"Exact duplicates   : {len(exact)}")
    for dup_line, original_line in exact:
        print(f"  line {dup_line} is an exact copy of line {original_line} -> flagged, left out of totals")
    print(f"Near-repeat groups : {len(near)}")
    for lines in near:
        print(f"  lines {', '.join(map(str, lines))} -> kept and counted, note added")

    print("\nAll marks on affected rows:")
    for r in rows:
        if r["issues"] or r["notes"]:
            for text in r["issues"]:
                print(f"  line {r['line']} ISSUE: {text}")
            for text in r["notes"]:
                print(f"  line {r['line']} NOTE : {text}")

    counted = [r for r in rows if not r["issues"]]
    print(f"\nRows counted in totals: {len(counted)} (expected 62 real transactions)")
