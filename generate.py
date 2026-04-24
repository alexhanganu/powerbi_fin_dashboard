"""
Financial Data Generator
========================
Generates realistic synthetic financial data for the Power BI / Snowflake / Azure portfolio project.

Tables produced (CSV + Parquet in output/):
  - dim_date          : calendar spine with fiscal year attributes
  - dim_account       : chart of accounts (P&L + Balance Sheet)
  - dim_department    : org structure with cost-centre codes
  - dim_currency      : supported currencies
  - dim_vendor        : supplier master data
  - fact_transactions : GL-level transaction lines (~30 000 rows)
  - fact_budget       : monthly budget by department × account (~4 000 rows)
  - fact_exchange_rates: daily FX rates vs. CAD (~5 000 rows)

Usage:
  python generate.py                  # writes to ./output/
  python generate.py --rows 50000     # override transaction volume
  python generate.py --seed 99        # reproducible run
  python generate.py --format parquet # parquet only (default: both)
"""

import argparse
import os
import random
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
from faker import Faker

fake = Faker("fr_CA")   # French-Canadian locale for realism (Novacap context)
Faker.seed(0)

# ── CLI ────────────────────────────────────────────────────────────────────────

def parse_args():
    p = argparse.ArgumentParser(description="Synthetic financial data generator")
    p.add_argument("--rows",   type=int,   default=30_000,  help="Number of transaction rows")
    p.add_argument("--seed",   type=int,   default=42,      help="Random seed")
    p.add_argument("--start",  type=str,   default="2022-01-01", help="Start date YYYY-MM-DD")
    p.add_argument("--end",    type=str,   default="2024-12-31", help="End date YYYY-MM-DD")
    p.add_argument("--format", type=str,   default="both",
                   choices=["csv", "parquet", "both"], help="Output file format")
    p.add_argument("--output", type=str,   default="output", help="Output directory")
    return p.parse_args()

# ── Helpers ────────────────────────────────────────────────────────────────────

def save(df: pd.DataFrame, name: str, out: Path, fmt: str):
    out.mkdir(parents=True, exist_ok=True)
    if fmt in ("csv", "both"):
        df.to_csv(out / f"{name}.csv", index=False)
    if fmt in ("parquet", "both"):
        df.to_parquet(out / f"{name}.parquet", index=False)
    print(f"  ✓ {name:30s}  {len(df):>7,} rows")

def date_range(start: str, end: str):
    s, e = date.fromisoformat(start), date.fromisoformat(end)
    return [s + timedelta(days=i) for i in range((e - s).days + 1)]

# ── dim_date ───────────────────────────────────────────────────────────────────

def build_dim_date(start: str, end: str) -> pd.DataFrame:
    dates = date_range(start, end)
    rows = []
    for d in dates:
        fiscal_year   = d.year if d.month >= 4 else d.year - 1   # FY starts April
        fiscal_quarter = ((d.month - 4) % 12) // 3 + 1
        fiscal_month   = (d.month - 4) % 12 + 1
        rows.append({
            "date_key":           int(d.strftime("%Y%m%d")),
            "full_date":          d.isoformat(),
            "year":               d.year,
            "quarter":            (d.month - 1) // 3 + 1,
            "month":              d.month,
            "month_name":         d.strftime("%B"),
            "month_name_fr":      ["Janvier","Février","Mars","Avril","Mai","Juin",
                                   "Juillet","Août","Septembre","Octobre","Novembre","Décembre"][d.month-1],
            "week_of_year":       int(d.strftime("%V")),
            "day_of_week":        d.isoweekday(),          # 1=Mon … 7=Sun
            "day_name":           d.strftime("%A"),
            "is_weekend":         d.isoweekday() >= 6,
            "is_month_end":       (d + timedelta(days=1)).month != d.month,
            "is_quarter_end":     d.month in (3,6,9,12) and (d + timedelta(days=1)).month != d.month,
            "fiscal_year":        fiscal_year,
            "fiscal_quarter":     fiscal_quarter,
            "fiscal_month":       fiscal_month,
            "fiscal_year_label":  f"FY{fiscal_year}",
        })
    return pd.DataFrame(rows)

# ── dim_currency ───────────────────────────────────────────────────────────────

CURRENCIES = [
    ("CAD", "Canadian Dollar",  "$",  True),
    ("USD", "US Dollar",        "$",  False),
    ("EUR", "Euro",             "€",  False),
    ("GBP", "British Pound",    "£",  False),
    ("CHF", "Swiss Franc",      "Fr", False),
    ("JPY", "Japanese Yen",     "¥",  False),
    ("AUD", "Australian Dollar","$",  False),
]

def build_dim_currency() -> pd.DataFrame:
    rows = [{"currency_key": i+1, "currency_code": c, "currency_name": n,
             "symbol": s, "is_functional": f}
            for i, (c, n, s, f) in enumerate(CURRENCIES)]
    return pd.DataFrame(rows)

# ── dim_department ─────────────────────────────────────────────────────────────

DEPARTMENTS = [
    (1, "Finance",               "FIN", "Corporate",    None),
    (2, "Information Technology","IT",  "Corporate",    None),
    (3, "Human Resources",       "HR",  "Corporate",    None),
    (4, "Legal & Compliance",    "LEG", "Corporate",    None),
    (5, "Portfolio Management",  "PM",  "Investment",   None),
    (6, "Deal Origination",      "DO",  "Investment",   None),
    (7, "Value Creation",        "VC",  "Investment",   None),
    (8, "Investor Relations",    "IR",  "Investment",   None),
    (9, "Operations — Fund A",   "OFA", "Operations",   5),
    (10,"Operations — Fund B",   "OFB", "Operations",   5),
    (11,"Operations — Fund C",   "OFC", "Operations",   5),
    (12,"Marketing",             "MKT", "Corporate",    None),
]

def build_dim_department() -> pd.DataFrame:
    rows = [{"dept_key": dk, "dept_name": n, "dept_code": c,
             "division": div, "parent_dept_key": p}
            for dk, n, c, div, p in DEPARTMENTS]
    return pd.DataFrame(rows)

# ── dim_account (Chart of Accounts) ───────────────────────────────────────────

ACCOUNTS = [
    # (key, code,   name,                          type,    category,           normal_balance, is_pl)
    (1,  "1000", "Cash and equivalents",           "Asset",   "Current Assets",    "Debit",  False),
    (2,  "1100", "Accounts receivable",            "Asset",   "Current Assets",    "Debit",  False),
    (3,  "1200", "Prepaid expenses",               "Asset",   "Current Assets",    "Debit",  False),
    (4,  "1500", "Investments — Fund A",           "Asset",   "Non-Current Assets","Debit",  False),
    (5,  "1510", "Investments — Fund B",           "Asset",   "Non-Current Assets","Debit",  False),
    (6,  "1520", "Investments — Fund C",           "Asset",   "Non-Current Assets","Debit",  False),
    (7,  "2000", "Accounts payable",               "Liab",   "Current Liabilities","Credit", False),
    (8,  "2100", "Accrued liabilities",            "Liab",   "Current Liabilities","Credit", False),
    (9,  "2500", "Long-term debt",                 "Liab",   "Non-Current Liabilities","Credit",False),
    (10, "3000", "Partners' capital",              "Equity", "Equity",            "Credit", False),
    (11, "4000", "Management fees",               "Revenue","Revenue",            "Credit", True),
    (12, "4100", "Performance fees (carry)",       "Revenue","Revenue",            "Credit", True),
    (13, "4200", "Advisory fees",                 "Revenue","Revenue",            "Credit", True),
    (14, "4300", "Interest income",               "Revenue","Revenue",            "Credit", True),
    (15, "5000", "Salaries and benefits",         "Expense","Personnel",          "Debit",  True),
    (16, "5100", "Bonuses",                       "Expense","Personnel",          "Debit",  True),
    (17, "5200", "Recruiting",                    "Expense","Personnel",          "Debit",  True),
    (18, "5300", "Travel and entertainment",      "Expense","G&A",               "Debit",  True),
    (19, "5400", "Office and facilities",         "Expense","G&A",               "Debit",  True),
    (20, "5500", "Professional services",         "Expense","G&A",               "Debit",  True),
    (21, "5600", "Technology and software",       "Expense","G&A",               "Debit",  True),
    (22, "5700", "Marketing and communications",  "Expense","G&A",               "Debit",  True),
    (23, "5800", "Fund administration",           "Expense","Fund Ops",          "Debit",  True),
    (24, "5900", "Depreciation",                  "Expense","Non-cash",          "Debit",  True),
    (25, "6000", "FX gains / losses",             "Expense","Non-cash",          "Debit",  True),
]

def build_dim_account() -> pd.DataFrame:
    cols = ["account_key","account_code","account_name","account_type",
            "account_category","normal_balance","is_pl_account"]
    return pd.DataFrame(ACCOUNTS, columns=cols)

# ── dim_vendor ─────────────────────────────────────────────────────────────────

VENDOR_TEMPLATES = [
    ("Deloitte Canada",         "Professional services"),
    ("KPMG Inc.",               "Professional services"),
    ("Norton Rose Fulbright",   "Professional services"),
    ("Davies Ward Phillips",    "Professional services"),
    ("Fasken Martineau",        "Professional services"),
    ("Amazon Web Services",     "Technology and software"),
    ("Microsoft Azure",         "Technology and software"),
    ("Salesforce",              "Technology and software"),
    ("Bloomberg LP",            "Technology and software"),
    ("Refinitiv",               "Technology and software"),
    ("Air Canada",              "Travel and entertainment"),
    ("Marriott Hotels",         "Travel and entertainment"),
    ("WeWork",                  "Office and facilities"),
    ("Innergex Renewable",      "Fund administration"),
    ("TMX Group",               "Fund administration"),
    ("Computershare",           "Fund administration"),
    ("Morneau Shepell",         "Personnel"),
    ("ADP Canada",              "Personnel"),
]

def build_dim_vendor() -> pd.DataFrame:
    rows = [{"vendor_key": i+1, "vendor_name": n, "vendor_category": c,
             "vendor_country": "Canada", "is_active": True}
            for i, (n, c) in enumerate(VENDOR_TEMPLATES)]
    return pd.DataFrame(rows)

# ── fact_exchange_rates ────────────────────────────────────────────────────────

BASE_RATES = {      # approximate CAD-equivalent of 1 unit of foreign currency (2023 avg)
    "USD": 1.35,
    "EUR": 1.46,
    "GBP": 1.70,
    "CHF": 1.52,
    "JPY": 0.0095,
    "AUD": 0.89,
}

def build_fact_exchange_rates(start: str, end: str, rng: np.random.Generator) -> pd.DataFrame:
    dates = date_range(start, end)
    rows = []
    for ccy, base in BASE_RATES.items():
        rate = base
        for d in dates:
            # random-walk with mean reversion
            shock = rng.normal(0, 0.003)
            rate  = rate * (1 + shock) * 0.9995 + base * 0.0005
            rows.append({
                "rate_key":       int(d.strftime("%Y%m%d")) * 10 + list(BASE_RATES).index(ccy),
                "date_key":       int(d.strftime("%Y%m%d")),
                "from_currency":  ccy,
                "to_currency":    "CAD",
                "exchange_rate":  round(rate, 6),
                "rate_source":    "Bank of Canada (simulated)",
            })
    return pd.DataFrame(rows)

# ── fact_budget ────────────────────────────────────────────────────────────────

def build_fact_budget(start: str, end: str, rng: np.random.Generator) -> pd.DataFrame:
    start_y = date.fromisoformat(start).year
    end_y   = date.fromisoformat(end).year
    pl_accounts = [a[0] for a in ACCOUNTS if a[6]]   # is_pl_account
    dept_keys   = [d[0] for d in DEPARTMENTS]
    rows = []
    key = 1
    for year in range(start_y, end_y + 1):
        for month in range(1, 13):
            for dept_key in dept_keys:
                for acct_key in pl_accounts:
                    acct = ACCOUNTS[acct_key - 1]
                    # Revenue accounts only for investment depts; expense accounts everywhere
                    if acct[3] == "Revenue" and dept_key not in (5,6,7,8,11,12):
                        continue
                    base = {
                        11: 500_000, 12: 300_000, 13: 150_000, 14: 50_000,   # revenue
                        15: 80_000,  16: 20_000,  17: 5_000,   18: 8_000,
                        19: 12_000,  20: 25_000,  21: 15_000,  22: 6_000,
                        23: 10_000,  24: 3_000,   25: 1_000,
                    }.get(acct_key, 5_000)
                    noise = rng.normal(1.0, 0.05)
                    rows.append({
                        "budget_key":   key,
                        "fiscal_year":  year,
                        "fiscal_month": month,
                        "dept_key":     dept_key,
                        "account_key":  acct_key,
                        "currency_code":"CAD",
                        "budget_amount": round(base * noise, 2),
                        "budget_version":"Original",
                    })
                    key += 1
    return pd.DataFrame(rows)

# ── fact_transactions ──────────────────────────────────────────────────────────

TRANSACTION_TYPES = ["Invoice", "Journal Entry", "Credit Note", "Payment", "Accrual", "Reversal"]

def build_fact_transactions(n: int, start: str, end: str, rng: np.random.Generator) -> pd.DataFrame:
    all_dates  = date_range(start, end)
    weekdays   = [d for d in all_dates if d.isoweekday() < 6]   # no weekends for GL
    dept_keys  = [d[0] for d in DEPARTMENTS]
    pl_accounts = [a[0] for a in ACCOUNTS if a[6]]
    vendor_keys = list(range(1, len(VENDOR_TEMPLATES) + 1))
    ccys        = [c[0] for c in CURRENCIES]
    ccy_weights = [0.60, 0.22, 0.08, 0.04, 0.02, 0.02, 0.02]  # CAD dominant

    rows = []
    for i in range(n):
        txn_date  = random.choice(weekdays)
        dept_key  = int(rng.choice(dept_keys))
        acct_key  = int(rng.choice(pl_accounts))
        acct      = ACCOUNTS[acct_key - 1]

        # Revenue accounts → investment departments only
        if acct[3] == "Revenue" and dept_key not in (5,6,7,8,11,12):
            acct_key = int(rng.choice([a[0] for a in ACCOUNTS
                                        if a[6] and a[3] == "Expense"]))
            acct     = ACCOUNTS[acct_key - 1]

        # Amount: revenue higher and right-skewed; expenses moderate
        if acct[3] == "Revenue":
            amount = round(float(rng.lognormal(11, 1.2)), 2)    # ~60k median
        else:
            amount = round(float(rng.lognormal(9, 1.0)), 2)     # ~8k median

        ccy      = str(rng.choice(ccys, p=ccy_weights))
        vendor   = int(rng.choice(vendor_keys)) if acct[3] == "Expense" else None

        rows.append({
            "transaction_key":    i + 1,
            "transaction_id":     f"TXN-{2022 + (txn_date.year - 2022)}-{i+1:06d}",
            "date_key":           int(txn_date.strftime("%Y%m%d")),
            "posting_date":       txn_date.isoformat(),
            "period_year":        txn_date.year,
            "period_month":       txn_date.month,
            "dept_key":           dept_key,
            "account_key":        acct_key,
            "vendor_key":         vendor,
            "currency_code":      ccy,
            "amount_local":       amount,
            "amount_cad":         round(amount * (BASE_RATES.get(ccy, 1.0)
                                        + rng.normal(0, 0.01)), 2),
            "transaction_type":   str(rng.choice(TRANSACTION_TYPES,
                                        p=[0.50,0.20,0.10,0.10,0.06,0.04])),
            "description":        fake.bs().capitalize(),
            "reference_number":   fake.bothify(text="REF-####-???").upper(),
            "is_intercompany":    bool(rng.random() < 0.05),
            "is_reversal":        bool(rng.random() < 0.04),
            "created_by":         fake.name(),
            "approved_by":        fake.name() if rng.random() > 0.3 else None,
            "source_system":      rng.choice(["SAP","Oracle","Manual"], p=[0.55,0.35,0.10]),
        })
    return pd.DataFrame(rows)

# ── Main ───────────────────────────────────────────────────────────────────────

def main():
    args = parse_args()
    rng  = np.random.default_rng(args.seed)
    random.seed(args.seed)
    out  = Path(args.output)

    print(f"\nFinancial Data Generator")
    print(f"  Seed     : {args.seed}")
    print(f"  Period   : {args.start}  →  {args.end}")
    print(f"  Rows     : {args.rows:,}")
    print(f"  Format   : {args.format}")
    print(f"  Output   : {out.resolve()}\n")

    tables = [
        ("dim_date",           build_dim_date(args.start, args.end)),
        ("dim_currency",       build_dim_currency()),
        ("dim_department",     build_dim_department()),
        ("dim_account",        build_dim_account()),
        ("dim_vendor",         build_dim_vendor()),
        ("fact_exchange_rates",build_fact_exchange_rates(args.start, args.end, rng)),
        ("fact_budget",        build_fact_budget(args.start, args.end, rng)),
        ("fact_transactions",  build_fact_transactions(args.rows, args.start, args.end, rng)),
    ]

    for name, df in tables:
        save(df, name, out, args.format)

    print(f"\n✅  Done — {len(tables)} tables written to '{out}/'")
    print("\nNext steps:")
    print("  1. Upload output/ to ADLS Gen2 bronze container")
    print("  2. Run ADF pipeline to move to silver zone")
    print("  3. Load into Snowflake RAW schema via ADF connector")
    print("  4. Run dbt to build STAGING and ANALYTICS schemas")

if __name__ == "__main__":
    main()
