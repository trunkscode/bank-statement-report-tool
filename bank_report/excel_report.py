"""
bank_report/excel_report.py  (Step 8: write the Excel report)

Takes the summary of one month (from Step 7) and writes an .xlsx file with 3 sheets:

  Summary      : headline box (balances + balance check), warnings, category table.
                 Fixed numbers calculated by Python (no formulas), so they look the same
                 in Excel, email previews and phones.
  Transactions : only the rows counted in the totals, so a SUM in Excel matches the Summary.
  Needs Review : rows with a problem (left out) or a note (counted, worth a look),
                 showing the ORIGINAL text from the file, plus Status, Reason and What to do.
                 Fixes happen in the inputs (rules.csv or a copy of the CSV), then re-run.

All text is stored as plain text, never as a formula (see _put).

The file is output/bank_report_YYYY-MM.xlsx and is replaced on each run.

Try it:
  python -m bank_report.excel_report
"""

from datetime import date, datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

MONEY = "#,##0.00"
SIGNED_MONEY = "+#,##0.00;-#,##0.00;0.00"     # Excel format: positive;negative;zero
DATE = "dd-mmm-yyyy"                          # 05-Oct-2026: no day/month confusion for anyone
BOLD = Font(bold=True)
TITLE = Font(bold=True, size=14)
HEADER_FILL = PatternFill("solid", fgColor="DDEBF7")    # light blue
GOOD = Font(bold=True, color="008000")                  # green
BAD = Font(bold=True, color="C00000")                   # red


class ReportError(Exception):
    """A problem writing the report, with a plain-language message."""


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def _put(sheet, row_no, col, value):
    """
    Write one cell. Text is ALWAYS stored as plain text, never as a formula.
    Excel (and openpyxl) treat text starting with '=' as a formula. A narration like
    '=HYPERLINK(...)' from a bank file could otherwise run as a formula in the report
    ("formula injection"), and a label like '= Total' would show #NAME?.
    """
    cell = sheet.cell(row=row_no, column=col, value=value)
    if isinstance(value, str):
        cell.data_type = "s"                      # "s" = string
    return cell


def _header_row(sheet, row_no, titles):
    """Write bold column titles with a light blue background."""
    for col, title in enumerate(titles, start=1):
        cell = _put(sheet, row_no, col, title)
        cell.font = BOLD
        cell.fill = HEADER_FILL


def _set_widths(sheet, widths):
    """Column widths in characters, e.g. [12, 34, 14]."""
    for col, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(col)].width = width


def _month_title(month_text):
    """'2026-10' -> 'October 2026'."""
    year, month = map(int, month_text.split("-"))
    return date(year, month, 1).strftime("%B %Y")


# ---------------------------------------------------------------------------
# Sheet 1: Summary
# ---------------------------------------------------------------------------
def _write_summary(sheet, s, source_file):
    _put(sheet, 1, 1, f"Bank statement report - {_month_title(s['month'])}").font = TITLE
    _put(sheet, 2, 1, f"Source file: {source_file}")
    _put(sheet, 3, 1, f"Created: {datetime.now():%d-%b-%Y %H:%M} (on this computer, no data sent anywhere)")

    # Headline box
    if s["balance_ok"] is True:
        check, check_font = "Matches", GOOD
    elif s["balance_ok"] is False:
        check, check_font = "DOES NOT MATCH - see warnings", BAD
    else:
        check, check_font = "Not checked (no rows)", BAD

    headline = [
        ("Opening balance", s["opening"]),
        ("+ Money in", s["money_in"]),
        ("- Money out", s["money_out"]),
        ("Expected closing balance", s["expected_closing"]),
        ("Statement closing balance", s["closing"]),
        ("Balance check", check),
        ("Rows counted", len(s["counted_rows"])),
        ("Rows left out (see Needs Review)", len(s["left_out_rows"])),
        ("Rows with unreadable date", len(s["undated_rows"])),
    ]
    row_no = 5
    for label, value in headline:
        _put(sheet, row_no, 1, label).font = BOLD
        cell = _put(sheet, row_no, 2, value)
        if label == "Balance check":
            cell.font = check_font
        elif not isinstance(value, int):          # money (Decimal) or empty
            cell.number_format = MONEY
        row_no += 1

    # Warnings (plain sentences from Step 7)
    row_no += 1
    _put(sheet, row_no, 1, "Warnings").font = BOLD
    row_no += 1
    for warning in s["warnings"] or ["None"]:
        cell = _put(sheet, row_no, 1, warning)
        if s["warnings"]:
            cell.font = Font(color="C00000")
        row_no += 1

    # Category table
    row_no += 1
    titles = ["Category", "Count", "Money in", "Money out", "Net"]
    _header_row(sheet, row_no, titles)
    for line in s["categories"]:
        row_no += 1
        for col, key in enumerate(titles, start=1):
            _put(sheet, row_no, col, line[key])
        for col in (3, 4):
            sheet.cell(row=row_no, column=col).number_format = MONEY
        sheet.cell(row=row_no, column=5).number_format = SIGNED_MONEY

    # Total line
    row_no += 1
    total = ["Total", len(s["counted_rows"]), s["money_in"], s["money_out"], s["net"]]
    for col, value in enumerate(total, start=1):
        cell = _put(sheet, row_no, col, value)
        cell.font = BOLD
        if col in (3, 4):
            cell.number_format = MONEY
        elif col == 5:
            cell.number_format = SIGNED_MONEY

    _set_widths(sheet, [36, 14, 14, 14, 14])


# ---------------------------------------------------------------------------
# Sheet 2: Transactions (counted rows only)
# ---------------------------------------------------------------------------
def _write_transactions(sheet, s):
    titles = ["Date", "Narration", "Ref No", "Debit", "Credit", "Balance", "Category", "Source line"]
    _header_row(sheet, 1, titles)
    for row_no, r in enumerate(s["counted_rows"], start=2):
        values = [r["Date"], r["Narration"], r["Ref No"], r["Debit"], r["Credit"],
                  r["Balance"], r["Category"], r["line"]]
        for col, value in enumerate(values, start=1):
            _put(sheet, row_no, col, value)
        sheet.cell(row=row_no, column=1).number_format = DATE
        for col in (4, 5, 6):
            sheet.cell(row=row_no, column=col).number_format = MONEY

    sheet.freeze_panes = "A2"                       # header stays visible when scrolling
    sheet.auto_filter.ref = sheet.dimensions        # filter arrows on the header
    _set_widths(sheet, [13, 34, 14, 13, 13, 14, 16, 11])


# ---------------------------------------------------------------------------
# Sheet 3: Needs Review (original text + Status + Reason + What to do)
# ---------------------------------------------------------------------------
def _what_to_do(r):
    """Plain advice for one row, based on its issues and notes. Fixes happen in the inputs, then re-run."""
    fix_csv = (f"Correct line {r['line']} in a copy of the CSV (or download a fresh export "
               f"from the bank), then run the report again.")
    advice = []
    for text in r["issues"]:
        if text.startswith("Duplicate:"):
            advice.append("Nothing to do: already left out of the totals. Just confirm it is a copy.")
        elif text.startswith("Balance: mismatch"):
            advice.append(f"Compare line {r['line']} and the line above it with the bank's statement: "
                          f"a row may be missing or wrong. Fix the CSV copy, then run again.")
        else:                                           # unreadable or empty date / amount / balance
            advice.append(fix_csv)
    for text in r["notes"]:
        if text.startswith("Uncategorised:"):
            advice.append("Add a keyword for this narration to rules.csv, then run the report again.")
        elif text.startswith("Same-day repeat"):
            advice.append("Nothing to do if both payments are real. If one is a mistake, raise it with the bank.")
    unique = list(dict.fromkeys(advice))                # remove repeats, keep the order
    return "\n".join(unique) or "Check this row in the CSV."


def _review_rows(s):
    """Rows to review: this month's left-out rows, counted rows with notes, and undated rows."""
    with_notes = [r for r in s["counted_rows"] if r["notes"]]
    rows = s["left_out_rows"] + with_notes + s["undated_rows"]
    return sorted(rows, key=lambda r: r["line"])


def _write_needs_review(sheet, s):
    review = _review_rows(s)

    # The original columns, in the order the reader found them (e.g. Date, Narration, Ref No, ...)
    raw_columns = []
    for r in review:
        for key in r["raw"]:
            if key != "line" and key not in raw_columns:
                raw_columns.append(key)

    titles = ["Source line", "Status", "Reason", "What to do"] + raw_columns
    _header_row(sheet, 1, titles)
    for row_no, r in enumerate(review, start=2):
        status = "Left out" if r["issues"] else "Counted"
        reason = "\n".join(r["issues"] + r["notes"])
        values = [r["line"], status, reason, _what_to_do(r)] + [r["raw"].get(c, "") for c in raw_columns]
        for col, value in enumerate(values, start=1):
            cell = _put(sheet, row_no, col, value)
            cell.alignment = Alignment(wrap_text=True, vertical="top")
            if col > 4:
                cell.number_format = "@"            # "@" = text: show it exactly as in the file
        sheet.cell(row=row_no, column=2).font = BAD if r["issues"] else Font()

    if not review:
        _put(sheet, 2, 1, "Nothing to review for this month.")

    sheet.freeze_panes = "A2"
    _set_widths(sheet, [11, 10, 50, 50] + [16] * len(raw_columns))


# ---------------------------------------------------------------------------
# Main function: build and save the workbook
# ---------------------------------------------------------------------------
def write_report(summary, output_dir="output", source_file=""):
    """Write output/bank_report_YYYY-MM.xlsx and return its path."""
    workbook = Workbook()
    summary_sheet = workbook.active
    summary_sheet.title = "Summary"
    _write_summary(summary_sheet, summary, source_file)
    _write_transactions(workbook.create_sheet("Transactions"), summary)
    _write_needs_review(workbook.create_sheet("Needs Review"), summary)

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"bank_report_{summary['month']}.xlsx"
    try:
        workbook.save(path)
    except PermissionError:
        # On Windows, Excel locks a file while it is open.
        raise ReportError(f"Could not save {path}. Is it open in Excel? Close it and run again.") from None
    return path


# ---------------------------------------------------------------------------
# Quick manual check: python -m bank_report.excel_report
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import sys
    from bank_report.categoriser import categorise_rows, load_rules
    from bank_report.cleaner import clean_rows
    from bank_report.duplicates import find_duplicates
    from bank_report.reader import load_profile, read_statement
    from bank_report.summary import summarise_month

    # Windows may print with an old encoding (cp1252) that has no ₹ sign. UTF-8 has every character.
    sys.stdout.reconfigure(encoding="utf-8")

    STATEMENT, PROFILES, PROFILE, RULES = "sample_data/fake_statement.csv", "bank_profiles.csv", "fake_bank", "rules.csv"
    _columns, settings = load_profile(PROFILES, PROFILE)
    _header, raw_rows, _dropped = read_statement(STATEMENT, PROFILES, PROFILE)
    rows = clean_rows(raw_rows, settings["date_order"])
    find_duplicates(rows)
    categorise_rows(rows, load_rules(RULES))

    for year, month in [(2026, 10), (2026, 11)]:
        s = summarise_month(rows, year, month)
        try:
            path = write_report(s, "output", STATEMENT)
        except ReportError as error:
            print(f"ERROR: {error}")
            continue
        print(f"Written: {path}")
        print(f"  Summary      : {len(s['categories'])} categories, balance check "
              f"{'matches' if s['balance_ok'] else 'FAILED'}")
        print(f"  Transactions : {len(s['counted_rows'])} rows")
        print(f"  Needs Review : {len(_review_rows(s))} rows")
