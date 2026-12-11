"""
generate_fake_statement.py

Makes a FAKE, deliberately messy bank statement CSV for testing the tool.
Every name, number and reference in it is made up. No real data is used.

How to run:
    python generate_fake_statement.py

Output:
    sample_data/fake_statement.csv

The same file is produced every time (fixed random seed), so tests can rely on it.
"""

import csv
import random
from datetime import date, timedelta
from pathlib import Path

# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------
SEED = 42                                   # fixed seed = same "random" file every run
OUTPUT_FILE = Path("sample_data") / "fake_statement.csv"
START_DATE = date(2026, 10, 1)
END_DATE = date(2026, 11, 30)
OPENING_BALANCE_PAISE = 50_000_00           # Rs 50,000.00 (money is kept in paise to avoid rounding errors)
RANDOM_TRANSACTION_COUNT = 56               # plus 6 fixed ones below = 62 transactions

HEADER = ["Date", "Narration", "Ref No", "Debit", "Credit", "Balance"]
MONTH_ABBR = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
              "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

# Everyday spending: (narration, reference prefix, min rupees, max rupees)
DEBIT_TYPES = [
    ("UPI-SWIGGY-FOOD ORDER", "UPI", 150, 900),
    ("UPI-ZOMATO-ONLINE ORDER", "UPI", 150, 900),
    ("UPI-UBER INDIA-RIDE", "UPI", 120, 600),
    ("UPI-BIGBASKET-GROCERY", "UPI", 400, 3000),
    ("POS-DMART-GROCERY", "POS", 500, 4000),
    ("ATM WDL-CASH", "ATM", 1000, 5000),
    ("BILLPAY-ELECTRICITY BOARD", "BIL", 800, 2500),
    ("UPI-AIRTEL-MOBILE RECHARGE", "UPI", 199, 799),
    ("POS-AMAZON-SHOPPING", "POS", 300, 5000),
    ("UPI-PETROL PUMP-FUEL", "UPI", 500, 2500),
]

# Occasional money coming in
CREDIT_TYPES = [
    ("UPI-REFUND-AMAZON", "UPI", 300, 2000),
    ("NEFT-CLIENT PAYMENT-FAKE CLIENT", "NEFT", 5000, 20000),
    ("INTEREST CREDIT", "INT", 50, 400),
]


# ---------------------------------------------------------------------------
# Step A: build clean transactions
# ---------------------------------------------------------------------------
def make_transaction(day, narration, ref, debit_paise=0, credit_paise=0):
    """One transaction as a simple dictionary."""
    return {"date": day, "narration": narration, "ref": ref,
            "debit": debit_paise, "credit": credit_paise}


def build_transactions(rng):
    """Create fixed + random transactions, sorted by date."""
    transactions = [
        # Fixed ones that every month has
        make_transaction(date(2026, 10, 1), "NEFT-SALARY-FAKECO LTD", "SAL202610", credit_paise=85_000_00),
        make_transaction(date(2026, 10, 5), "NEFT-RENT-LANDLORD", "NEFT510001", debit_paise=18_000_00),
        make_transaction(date(2026, 11, 1), "NEFT-SALARY-FAKECO LTD", "SAL202611", credit_paise=85_000_00),
        make_transaction(date(2026, 11, 5), "NEFT-RENT-LANDLORD", "NEFT510002", debit_paise=18_000_00),
        # GENUINE same-day repeats: two real Swiggy orders, same day, same amount,
        # different reference numbers. The tool must NOT delete either of these.
        make_transaction(date(2026, 10, 15), "UPI-SWIGGY-FOOD ORDER", "UPI715001", debit_paise=350_00),
        make_transaction(date(2026, 10, 15), "UPI-SWIGGY-FOOD ORDER", "UPI715002", debit_paise=350_00),
    ]

    total_days = (END_DATE - START_DATE).days
    for _ in range(RANDOM_TRANSACTION_COUNT):
        day = START_DATE + timedelta(days=rng.randint(0, total_days))
        if rng.random() < 0.1:                       # about 1 in 10 is money coming in
            narration, prefix, low, high = rng.choice(CREDIT_TYPES)
            amount = rng.randint(low * 100, high * 100)
            transactions.append(make_transaction(day, narration, f"{prefix}{rng.randint(100000, 999999)}",
                                                 credit_paise=amount))
        else:
            narration, prefix, low, high = rng.choice(DEBIT_TYPES)
            amount = rng.randint(low * 100, high * 100)
            transactions.append(make_transaction(day, narration, f"{prefix}{rng.randint(100000, 999999)}",
                                                 debit_paise=amount))

    # Sort by date. Python's sort is "stable", so same-day rows keep their order
    # (the two Swiggy repeats stay next to each other).
    transactions.sort(key=lambda t: t["date"])
    return transactions


def add_running_balance(transactions):
    """Work out the Balance after each row, like a real statement."""
    balance = OPENING_BALANCE_PAISE
    for t in transactions:
        balance = balance - t["debit"] + t["credit"]
        t["balance"] = balance


# ---------------------------------------------------------------------------
# Step B: format values, adding mess on purpose
# ---------------------------------------------------------------------------
def clean_money(paise):
    """12345600 paise -> '123,456.00' (simple comma style, not Indian lakh style)."""
    return f"{paise // 100:,}.{paise % 100:02d}"


def messy_money(paise, rng):
    """Mostly '1,250.00', sometimes '₹1,250.00', ' 1,250.00 ' or '1250.00'."""
    r = rng.random()
    if r < 0.75:
        return clean_money(paise)
    if r < 0.85:
        return "₹" + clean_money(paise)
    if r < 0.93:
        return f" {clean_money(paise)} "
    return f"{paise // 100}.{paise % 100:02d}"


def messy_date(day, rng):
    """Mostly DD/MM/YYYY, sometimes DD-MM-YY or DD-Mon-YYYY."""
    r = rng.random()
    if r < 0.8:
        return f"{day.day:02d}/{day.month:02d}/{day.year}"
    if r < 0.9:
        return f"{day.day:02d}-{day.month:02d}-{day.year % 100:02d}"
    return f"{day.day:02d}-{MONTH_ABBR[day.month - 1]}-{day.year}"


def to_rows(transactions, rng):
    """Turn transactions into CSV rows (lists of text)."""
    rows = []
    for t in transactions:
        rows.append([
            messy_date(t["date"], rng),
            t["narration"],
            t["ref"],
            messy_money(t["debit"], rng) if t["debit"] else "",
            messy_money(t["credit"], rng) if t["credit"] else "",
            clean_money(t["balance"]),
        ])
    return rows


# ---------------------------------------------------------------------------
# Step C: add the structural mess (junk lines, duplicates, blanks, totals)
# ---------------------------------------------------------------------------
def add_structural_mess(rows, transactions, rng):
    # 1. One EXACT duplicate (same date, narration, ref, amounts AND balance),
    #    as if the bank export repeated a line. The tool should flag this one.
    dup_index = rng.randint(10, len(rows) - 10)
    rows.insert(dup_index + 1, list(rows[dup_index]))

    # 2. Blank rows in the middle: one truly empty, one with only commas.
    rows.insert(rng.randint(5, len(rows) - 5), [])
    rows.insert(rng.randint(5, len(rows) - 5), ["", "", "", "", "", ""])

    # 3. Totals line at the bottom (based on the real transactions only).
    total_debit = sum(t["debit"] for t in transactions)
    total_credit = sum(t["credit"] for t in transactions)
    rows.append([])
    rows.append(["", "TOTAL", "", clean_money(total_debit), clean_money(total_credit), ""])

    # 4. Junk lines above the header, like a real bank export.
    junk_top = [
        ["FAKE BANK OF INDIA (TEST DATA ONLY)"],
        ["Account Holder: TEST CUSTOMER"],
        ["Account No: XXXXXXXX1234"],
        [f"Statement Period: {START_DATE:%d/%m/%Y} to {END_DATE:%d/%m/%Y}"],
        [],
        HEADER,
    ]
    return junk_top + rows


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    rng = random.Random(SEED)

    transactions = build_transactions(rng)
    add_running_balance(transactions)
    rows = to_rows(transactions, rng)
    all_rows = add_structural_mess(rows, transactions, rng)

    OUTPUT_FILE.parent.mkdir(exist_ok=True)
    # utf-8-sig adds a small marker so Excel on Windows shows the ₹ sign correctly.
    with open(OUTPUT_FILE, "w", newline="", encoding="utf-8-sig") as f:
        csv.writer(f).writerows(all_rows)

    print(f"Wrote {OUTPUT_FILE}")
    print(f"  Real transactions : {len(transactions)}")
    print(f"  Total lines       : {len(all_rows)} (includes junk, blanks, duplicate, totals)")
    print(f"  Closing balance   : {clean_money(transactions[-1]['balance'])}")


if __name__ == "__main__":
    main()
