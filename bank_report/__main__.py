"""
bank_report/__main__.py  (Step 9: the one command that runs everything)

Python runs this file when you type:  python -m bank_report ...

Examples:
  python -m bank_report --input sample_data/fake_statement.csv
      -> one report per month found in the file (October and November 2026)
  python -m bank_report --input sample_data/fake_statement.csv --month 2026-10
      -> only October 2026
  python -m bank_report --help
      -> list of all options

The steps, in order (like snaps in a SnapLogic pipeline):
  read (Step 3) -> clean (4) -> duplicates (5) -> categorise (6) -> summary (7) -> Excel (8)

Exit code (useful if the tool is ever scheduled):
  0 = all reports written
  1 = something stopped it (missing file, bad rules, report open in Excel...)
  2 = the options were typed wrong (e.g. --month 10/2026)
"""

import argparse
import re
import sys
from pathlib import Path

from bank_report.categoriser import categorise_rows, load_rules
from bank_report.cleaner import clean_rows
from bank_report.duplicates import find_duplicates
from bank_report.excel_report import ReportError, review_rows, write_report
from bank_report.reader import ReaderError, load_profile, read_statement
from bank_report.summary import summarise_month

# Settings files live in the project folder (the folder above bank_report/), so the tool
# finds them even when it is run from another folder.
PROJECT_FOLDER = Path(__file__).resolve().parent.parent
PROFILES_FILE = PROJECT_FOLDER / "bank_profiles.csv"
DEFAULT_RULES = PROJECT_FOLDER / "rules.csv"


# ---------------------------------------------------------------------------
# 1. Command-line options (like SnapLogic pipeline parameters)
# ---------------------------------------------------------------------------
def parse_month(text):
    """'2026-10' -> (2026, 10). Anything else stops with a plain message."""
    match = re.fullmatch(r"(\d{4})-(\d{2})", text.strip())
    if not match or not 1 <= int(match[2]) <= 12:
        raise argparse.ArgumentTypeError(f"month must look like 2026-10 (year-month), not '{text}'")
    return int(match[1]), int(match[2])


def build_parser():
    parser = argparse.ArgumentParser(
        prog="python -m bank_report",
        description="Read a bank statement CSV and write a monthly Excel report. Runs locally: "
                    "no data leaves this computer.")
    parser.add_argument("--input", required=True,
                        help="the bank statement CSV file, e.g. sample_data/fake_statement.csv")
    parser.add_argument("--month", type=parse_month,
                        help="one month as YYYY-MM, e.g. 2026-10. Leave out for one report per month in the file")
    parser.add_argument("--profile", default="fake_bank",
                        help="bank profile name from bank_profiles.csv (default: fake_bank)")
    parser.add_argument("--rules", default=DEFAULT_RULES,
                        help="category rules file (default: rules.csv)")
    parser.add_argument("--output", default="output",
                        help="folder for the Excel reports (default: output)")
    return parser


# ---------------------------------------------------------------------------
# 2. Run the pipeline
# ---------------------------------------------------------------------------
def run(args):
    """Run all steps. Returns the exit code (0 = fine, 1 = a report could not be written)."""
    # Load settings first, so a mistake in them stops the run before any work is done.
    _columns, settings = load_profile(PROFILES_FILE, args.profile)
    rules = load_rules(args.rules)

    _header, raw_rows, dropped = read_statement(args.input, PROFILES_FILE, args.profile)
    rows = clean_rows(raw_rows, settings["date_order"])
    find_duplicates(rows)
    categorise_rows(rows, rules)

    print(f"Read {args.input}: {len(rows)} transaction rows, {len(dropped)} lines skipped "
          f"(text above the header, blank lines, totals)")

    months_in_file = sorted({(r["Date"].year, r["Date"].month) for r in rows if r["Date"]})
    if args.month:
        if args.month not in months_in_file:
            found = ", ".join(f"{y}-{m:02d}" for y, m in months_in_file) or "none"
            raise ReaderError(f"No transactions for {args.month[0]}-{args.month[1]:02d} in this file. "
                              f"Months found: {found}")
        months = [args.month]
    else:
        if not months_in_file:
            raise ReaderError("No row in this file has a readable date, so no monthly report can be made.")
        months = months_in_file

    exit_code = 0
    for year, month in months:
        summary = summarise_month(rows, year, month)
        try:
            path = write_report(summary, args.output, args.input)
        except ReportError as error:
            print(f"ERROR: {error}", file=sys.stderr)
            exit_code = 1                                   # carry on with the other months
            continue
        check = "matches" if summary["balance_ok"] else "DOES NOT MATCH"
        print(f"\n{summary['month']}: written {path}")
        print(f"  {len(summary['counted_rows'])} rows counted, {len(review_rows(summary))} on Needs Review, "
              f"balance check {check}")
        for warning in summary["warnings"]:
            print(f"  WARNING: {warning}")
    return exit_code


def main():
    # Windows may print with an old encoding (cp1252) that has no ₹ sign. UTF-8 has every character.
    # line_buffering: print each line at once, so normal lines and ERROR lines appear in the right order.
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    sys.stderr.reconfigure(encoding="utf-8")
    args = build_parser().parse_args()
    try:
        return run(args)
    except (ReaderError, ValueError, ReportError) as error:
        # Expected problems (wrong file name, bad rules file...): plain message, no long error dump.
        print(f"ERROR: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
