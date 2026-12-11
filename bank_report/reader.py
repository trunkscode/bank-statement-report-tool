"""
bank_report/reader.py  (Step 3: the reader)

Reads a bank statement CSV and keeps only the transaction rows.

What it does:
  - Loads a bank profile from bank_profiles.csv (which bank column = which standard column).
  - Finds the real header row by looking for the profile's column names.
  - Drops junk lines above the header, blank rows and totals lines,
    and keeps a list of every dropped line with the reason.

What it does NOT do (on purpose):
  - It does not clean values (dates, amounts, spaces, the rupee sign). That is Step 4.
  - It does not remove duplicates. That is Step 5.

Try it:
  python -m bank_report.reader
"""

import csv
from pathlib import Path

# Standard column names the rest of the tool works with.
STANDARD_COLUMNS = ["Date", "Narration", "Ref No", "Debit", "Credit", "Amount", "Balance"]
ALWAYS_REQUIRED = ["Date", "Narration", "Balance"]

# Settings are extra lines in bank_profiles.csv that are not columns.
# Each has a default and a list of allowed values.
SETTING_DEFAULTS = {"date_order": "day_first"}
SETTING_ALLOWED = {"date_order": {"day_first", "month_first"}}

# A row counts as a totals line if a whole cell equals one of these
# (and the Date cell is empty). Whole-cell match, so "UPI-TOTAL GAS" is safe.
TOTALS_WORDS = {"TOTAL", "TOTALS", "GRAND TOTAL", "CLOSING BALANCE"}


class ReaderError(Exception):
    """A problem with the statement or the profile, explained in plain words."""


def _norm(text):
    """Compare names loosely: ignore spaces around them and upper/lower case."""
    return text.strip().casefold()


# ---------------------------------------------------------------------------
# 1. Load the bank profile (like a SnapLogic account/config: settings, not code)
# ---------------------------------------------------------------------------
def load_profile(profiles_file, profile_name):
    """
    Return (columns, settings) for one bank:
      columns  : {standard column: bank column}, e.g. {"Debit": "Withdrawal Amt."}
      settings : {setting name: value},          e.g. {"date_order": "day_first"}
    """
    profiles_file = Path(profiles_file)
    if not profiles_file.exists():
        raise ReaderError(f"Profiles file not found: {profiles_file}")

    # utf-8-sig: also works if Excel saved the file with a hidden marker (BOM) at the start.
    with open(profiles_file, newline="", encoding="utf-8-sig") as f:
        all_rows = list(csv.DictReader(f))

    mapping = {}
    settings = dict(SETTING_DEFAULTS)
    for row in all_rows:
        if _norm(row.get("profile") or "") == _norm(profile_name):
            standard = (row.get("standard_column") or "").strip()
            bank = (row.get("bank_column") or "").strip()
            if standard in SETTING_DEFAULTS:                 # a setting line, not a column
                value = bank.casefold()
                if value not in SETTING_ALLOWED[standard]:
                    raise ReaderError(
                        f"Profile '{profile_name}': {standard} must be one of "
                        f"{', '.join(sorted(SETTING_ALLOWED[standard]))}, not '{bank}'")
                settings[standard] = value
                continue
            if standard not in STANDARD_COLUMNS:
                raise ReaderError(
                    f"Profile '{profile_name}': '{standard}' is not a known standard column "
                    f"or setting. Use one of: {', '.join(STANDARD_COLUMNS + list(SETTING_DEFAULTS))}")
            mapping[standard] = bank

    if not mapping:
        known = sorted({(r.get("profile") or "").strip() for r in all_rows} - {""})
        raise ReaderError(
            f"Profile '{profile_name}' not found in {profiles_file}. "
            f"Available profiles: {', '.join(known) or '(none)'}")

    missing = [c for c in ALWAYS_REQUIRED if c not in mapping]
    has_debit_credit = "Debit" in mapping and "Credit" in mapping
    has_amount = "Amount" in mapping
    if not (has_debit_credit or has_amount):
        missing.append("Debit + Credit (or a single Amount)")
    if missing:
        raise ReaderError(f"Profile '{profile_name}' is missing: {', '.join(missing)}")

    return mapping, settings


# ---------------------------------------------------------------------------
# 2. Find the header row
# ---------------------------------------------------------------------------
def find_header(lines, profile, profile_name):
    """
    Look from the top for the first row that contains ALL the profile's bank column names.
    Returns (position in list, {standard column: cell position}).
    """
    wanted = {_norm(bank) for bank in profile.values()}
    for index, (_line_no, row) in enumerate(lines):
        cells = [_norm(c) for c in row]
        if wanted.issubset(cells):
            positions = {standard: cells.index(_norm(bank)) for standard, bank in profile.items()}
            return index, positions

    expected = ", ".join(profile.values())
    raise ReaderError(
        f"Could not find the header row for profile '{profile_name}'. "
        f"Expected a row containing these columns: {expected}. "
        f"Check that you chose the right bank profile, or that the column names "
        f"in bank_profiles.csv match the statement exactly.")


# ---------------------------------------------------------------------------
# 3. Decide if a row is blank or a totals line
# ---------------------------------------------------------------------------
def is_blank(row):
    """True for an empty line [] and for a line with only commas/spaces."""
    return all(cell.strip() == "" for cell in row)


def is_totals(row, positions):
    """True if the Date cell is empty and some whole cell says TOTAL (or similar)."""
    date_pos = positions["Date"]
    date_cell = row[date_pos].strip() if date_pos < len(row) else ""
    if date_cell:
        return False
    return any(cell.strip().upper() in TOTALS_WORDS for cell in row)


# ---------------------------------------------------------------------------
# 4. Read the statement (the main function other steps will call)
# ---------------------------------------------------------------------------
def read_statement(statement_file, profiles_file, profile_name):
    """
    Returns (header_line, kept_rows, dropped_lines)
      header_line   : line number of the header (as Notepad shows it)
      kept_rows     : list of {"line": n, "Date": "...", "Narration": "...", ...}  (raw text)
      dropped_lines : list of {"line": n, "reason": "...", "text": "..."}
    """
    profile, _settings = load_profile(profiles_file, profile_name)   # settings are used in Step 4

    statement_file = Path(statement_file)
    if not statement_file.exists():
        raise ReaderError(f"Statement file not found: {statement_file}")

    # Read every line, remembering its line number.
    with open(statement_file, newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        lines = [(reader.line_num, row) for row in reader]

    header_index, positions = find_header(lines, profile, profile_name)
    header_line = lines[header_index][0]

    kept_rows = []
    dropped_lines = []

    # Everything above the header is junk (bank name, account details...).
    for line_no, row in lines[:header_index]:
        dropped_lines.append({"line": line_no, "reason": "above header", "text": ",".join(row)})

    # Everything below the header: drop blanks and totals, keep the rest.
    for line_no, row in lines[header_index + 1:]:
        if is_blank(row):
            dropped_lines.append({"line": line_no, "reason": "blank", "text": ",".join(row)})
            continue
        if is_totals(row, positions):
            dropped_lines.append({"line": line_no, "reason": "totals line", "text": ",".join(row)})
            continue

        record = {"line": line_no}
        for standard, pos in positions.items():
            record[standard] = row[pos] if pos < len(row) else ""   # raw value, not cleaned
        kept_rows.append(record)

    return header_line, kept_rows, dropped_lines


# ---------------------------------------------------------------------------
# Quick manual check: python -m bank_report.reader
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import sys

    # Windows may print with an old encoding (cp1252) that has no ₹ sign. UTF-8 has every character.
    sys.stdout.reconfigure(encoding="utf-8")

    header_line, kept, dropped = read_statement(
        "sample_data/fake_statement.csv", "bank_profiles.csv", "fake_bank")

    print(f"Header found on line : {header_line}")
    print(f"Kept transaction rows: {len(kept)}")
    print(f"Dropped lines        : {len(dropped)}")
    for d in dropped:
        print(f"  line {d['line']:>2}  {d['reason']:<12}  {d['text']}")
    print("First 2 kept rows (raw, not cleaned yet):")
    for r in kept[:2]:
        print(f"  {r}")
