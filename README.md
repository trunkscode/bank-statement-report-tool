# Bank Statement Report Tool

**Your bank statement CSV in, a clean monthly Excel report out, in one command.**

Every month, someone downloads the bank statement, deletes the junk lines, fixes the dates, removes the
duplicates, sorts the payments into categories and builds the same report again by hand.
This tool does all of that in a few seconds, the same way every time.

*This is a portfolio sample for my service "automate your recurring spreadsheet reports" for small businesses.
All data in this repository is **fake**, made by a script.*

## Before and after

**Before:** the top of the bank's CSV export, opened in Notepad: junk lines above the header, mixed date formats
(`01/10/2026`, `01-10-26`, `12-Oct-2026`), amounts with commas, quotes and extra spaces. Further down, the file also has
`₹` signs, blank lines, a row exported twice and a TOTAL line.

![The messy fake bank statement CSV, opened in Notepad](docs/before.png)

**After:** the Summary sheet of the October report. The balance check matches, and the payments are totalled per category.

![Summary sheet of the October report, made from the fake sample statement](docs/summary.png)

## What you get

- **Time saved every month.** One command replaces the manual copy, clean and sort work.
- **Numbers you can trust.** Opening balance + money in − money out is checked against the bank's own closing balance. If anything doesn't add up, the report says so in red.
- **Nothing is deleted silently.** A doubtful row (a possible duplicate, an unreadable date) is never thrown away. It is listed on a **Needs Review** sheet with the reason and what to do about it.
- **Your categories, your rules.** Categories come from a simple list you can edit in Notepad (e.g. `SWIGGY` → Food). No code changes.
- **Private by design.** It runs on your own computer. Your bank data is never uploaded or sent anywhere.

## What it cleans up

| Problem in the bank file | What the tool does |
|---|---|
| Bank name, account details and other text above the real header | Finds the real header and skips those lines |
| Blank lines and a "TOTAL" line | Skips them |
| Mixed dates: `05/10/2026`, `01-10-26`, `12-Oct-2026` | Reads them all. Whether `05/10` means 5 October or May 10 is a setting per bank |
| Messy amounts: `₹1,355.21`, `" 18,000.00 "`, `Rs. 500` | Reads them as exact money values (no rounding errors) |
| The same row exported twice | Leaves the copy out of the totals and lists it on Needs Review. **It never deletes a row** |
| Two genuine payments on the same day (e.g. two food orders of ₹250) | Keeps and counts both, with a note so you can glance at them |
| A date or amount that can't be read | Keeps the row, leaves it out of the totals and lists it on Needs Review. The run does not stop |

It also checks the bank's own running balance: **opening balance + money in − money out** must equal the closing
balance on the statement. If it doesn't, the report says so in red.

## The report

One file per month, for example `output/bank_report_2026-10.xlsx`:

| Sheet | What it shows |
|---|---|
| **Summary** | Opening balance, money in, money out, expected vs. actual closing balance (match or warning), and a table per category: count, money in, money out, net |
| **Transactions** | Every row that was counted, with its category. Its totals equal the Summary |
| **Needs Review** | Rows left out (e.g. a duplicate) and rows worth a look (e.g. no category found), with the original text from the file, the reason, and **what to do** about it |

Text from the bank file is always written as plain text, so a narration that starts with `=` can never become an
Excel formula.

---

## For developers: setup and details

### Quick start (Windows)

You need [Python](https://www.python.org/downloads/) (tested with 3.13) and Git. Both are free.

In PowerShell:

```powershell
git clone https://github.com/trunkscode/bank-statement-report-tool.git
cd bank-statement-report-tool
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m bank_report --input sample_data/fake_statement.csv
```

If PowerShell refuses to run `Activate.ps1`, run this once and try again:
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

You should see:

```text
Read sample_data/fake_statement.csv: 63 transaction rows, 9 lines skipped (text above the header, blank lines, totals)

2026-10: written output\bank_report_2026-10.xlsx
  40 rows counted, 6 on Needs Review, balance check matches
  WARNING: 1 row(s) of this month left out of totals: see Needs Review

2026-11: written output\bank_report_2026-11.xlsx
  22 rows counted, 1 on Needs Review, balance check matches
```

The warning is expected: the sample file contains one exported-twice row on purpose.

### Options

Run the commands from the project folder.

```powershell
python -m bank_report --input sample_data/fake_statement.csv                    # one report per month in the file
python -m bank_report --input sample_data/fake_statement.csv --month 2026-10    # only October 2026
python -m bank_report --help                                                    # all options
```

| Option | Meaning | Default |
|---|---|---|
| `--input` | The bank statement CSV (required) | |
| `--month` | One month as `YYYY-MM` | every month in the file |
| `--profile` | Which bank layout to use, from `bank_profiles.csv` | `fake_bank` |
| `--rules` | The category rules file | `rules.csv` |
| `--output` | Folder for the Excel reports | `output` |

If something is wrong (a missing file, a month that isn't in the file, a mistake in `rules.csv`),
the tool stops with a plain `ERROR:` message that says what to fix.
A report is replaced each time you run it. If the report is open in Excel, close it first.

### Make it fit your own statements

Both settings files are plain CSV files that you can edit in Notepad. No code changes are needed.

**Categories: `rules.csv`**

```csv
keyword,category,applies_to
REFUND,Refunds,credit
SWIGGY,Food,debit
LANDLORD,Rent,debit
```

- A rule matches if the keyword appears anywhere in the narration (upper/lower case doesn't matter).
- `applies_to` is `debit` (money out), `credit` (money in), or blank (both).
- Rules are checked from top to bottom and **the first match wins**, so put specific rules (`REFUND`) above general ones (`AMAZON`).
- A row that matches no rule goes to **Uncategorised**. It still counts, and it is listed on Needs Review so you can add a rule.

**Bank layout: `bank_profiles.csv`**

Each bank names its columns differently. A profile maps the bank's column names to the tool's standard ones:

```csv
profile,standard_column,bank_column
fake_bank,Date,Date
fake_bank,Narration,Narration
fake_bank,Ref No,Ref No
fake_bank,Debit,Debit
fake_bank,Credit,Credit
fake_bank,Balance,Balance
fake_bank,date_order,day_first
```

Required: `Date`, `Narration`, `Balance`, and either `Debit` + `Credit` or a single signed `Amount` column. `Ref No` is optional.
`date_order` is `day_first` (05/10 = 5 October) or `month_first` (05/10 = May 10).
A new bank needs a new profile, checked against a real export of that bank, then `--profile your_bank`.

### Tests

99 automatic tests (Python's built-in `unittest`) check every step on its own, plus the whole pipeline on the
sample file. That includes a test that two genuine same-day payments are both kept.

From the project folder, with the virtual environment active:

```powershell
python -m unittest -v
```

The last lines should be `Ran 99 tests` and `OK`.

### Project layout

```text
bank_report/
  reader.py         Step 1: find the header, skip junk, blank and totals lines
  cleaner.py        Step 2: read dates and amounts, check the running balance
  duplicates.py     Step 3: exact copies (left out) and same-day repeats (kept, noted)
  categoriser.py    Step 4: categories from rules.csv
  summary.py        Step 5: monthly numbers and the balance check
  excel_report.py   Step 6: the Excel file with its three sheets
  __main__.py       the command: python -m bank_report
tests/              one test file per step, plus test_pipeline.py
sample_data/        fake_statement.csv (fake, made by the script below)
generate_fake_statement.py   makes the fake statement (same file every run)
bank_profiles.csv   bank layouts
rules.csv           category rules
```

### Limits (version 1)

- Input is **CSV only**: no PDF or Excel statements yet.
- Only one bank layout (`fake_bank`) is included and tested. Other banks need their own profile and should be checked with a real export first.
- The statement must list the **oldest transaction first**.
- One report covers one calendar month.

---

## Built with AI assistance

This project was built with AI assistance (Anthropic's Claude, through Claude Code).
I made the design decisions, ran every step and every test myself, and checked the results by hand
against the sample data.

## Licence

[MIT](LICENSE): free to use and change, as long as the licence notice is kept. No warranty.
