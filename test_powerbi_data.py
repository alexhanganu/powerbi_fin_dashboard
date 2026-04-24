"""
test_powerbi_data.py
====================
Validates the Power BI-ready CSVs produced by prepare_for_powerbi.py.

Checks
------
  Referential integrity  — all FK values exist in their dimension
  No nulls               — mandatory columns are complete
  Date spine             — dim_date covers full range without gaps
  Fiscal calendar        — fiscal mapping is consistent
  Budget ↔ date join     — every fact_budget.date_key resolves in dim_date
  Sign convention        — Revenue rows have positive signed amounts
  Amount sanity          — no extreme outliers that would break visuals
  Duplicate keys         — all dimension keys are unique

Usage
-----
  python test_powerbi_data.py
  python test_powerbi_data.py --data ../powerbi_data
"""

import argparse
import sys
from pathlib import Path
import pandas as pd
import numpy as np

PASS = "\033[92m✓\033[0m"
FAIL = "\033[91m✗\033[0m"
WARN = "\033[93m⚠\033[0m"

results = []

def check(label: str, condition: bool, detail: str = "", warn_only: bool = False):
    symbol  = PASS if condition else (WARN if warn_only else FAIL)
    status  = "PASS" if condition else ("WARN" if warn_only else "FAIL")
    results.append((label, status, detail))
    suffix  = f"  → {detail}" if detail else ""
    print(f"  {symbol}  {label}{suffix}")
    return condition

def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--data", default="../powerbi_data")
    return p.parse_args()

def load(folder: Path, name: str) -> pd.DataFrame:
    path = folder / f"{name}.csv"
    if not path.exists():
        print(f"  {FAIL}  {name}.csv NOT FOUND at {path}")
        sys.exit(1)
    return pd.read_csv(path)

# ── Test groups ────────────────────────────────────────────────────────────────

def test_dimensions(dd, da, dept, curr, vendor):
    print("\n── Dimensions ──")

    check("dim_date: no duplicate date_key",
          dd["date_key"].duplicated().sum() == 0)
    check("dim_date: year_month_key present",
          "year_month_key" in dd.columns)
    check("dim_date: fiscal mapping columns present",
          all(c in dd.columns for c in
              ["fiscal_year","fiscal_month","fy_month_label"]))

    # Date spine: count days 2022-01-01 → 2024-12-31
    expected_days = (pd.Timestamp("2025-03-31") - pd.Timestamp("2022-01-01")).days + 1
    actual_days   = len(dd)
    check("dim_date: correct number of days (1 186)",
          actual_days == expected_days,
          f"{actual_days} rows")

    check("dim_account: no duplicate account_key",
          da["account_key"].duplicated().sum() == 0)
    check("dim_account: pl_sign column present (+1/-1)",
          "pl_sign" in da.columns and set(da["pl_sign"].unique()).issubset({1,-1}))
    check("dim_account: display_section present",
          "display_section" in da.columns)

    check("dim_department: no duplicate dept_key",
          dept["dept_key"].duplicated().sum() == 0)
    check("dim_department: 12 departments",
          len(dept) == 12, f"{len(dept)} rows")

    check("dim_currency: 7 currencies",
          len(curr) == 7, f"{len(curr)} rows")
    check("dim_currency: exactly 1 functional currency",
          curr["is_functional"].sum() == 1)

    check("dim_vendor: 18 vendors",
          len(vendor) == 18, f"{len(vendor)} rows")

def test_fact_transactions(ft, dd, da, dept, vendor):
    print("\n── fact_transactions ──")

    check("No duplicate transaction_key",
          ft["transaction_key"].duplicated().sum() == 0)
    check("30 000 rows",
          len(ft) == 30_000, f"{len(ft)} rows")

    # Referential integrity
    valid_dates = set(dd["date_key"])
    valid_accts = set(da["account_key"])
    valid_depts = set(dept["dept_key"])
    valid_vends = set(vendor["vendor_key"])

    orphan_dates = (~ft["date_key"].isin(valid_dates)).sum()
    check("All date_key values in dim_date",
          orphan_dates == 0, f"{orphan_dates} orphans")

    orphan_accts = (~ft["account_key"].isin(valid_accts)).sum()
    check("All account_key values in dim_account",
          orphan_accts == 0, f"{orphan_accts} orphans")

    orphan_depts = (~ft["dept_key"].isin(valid_depts)).sum()
    check("All dept_key values in dim_department",
          orphan_depts == 0, f"{orphan_depts} orphans")

    # vendor_key nullable for revenue rows — only check non-null values
    non_null_vend = ft["vendor_key"].dropna()
    orphan_vends  = (~non_null_vend.isin(valid_vends)).sum()
    check("All non-null vendor_key values in dim_vendor",
          orphan_vends == 0, f"{orphan_vends} orphans")

    # Mandatory columns
    mandatory = ["transaction_key","date_key","account_key","dept_key",
                 "amount_cad","signed_amount_cad","currency_code",
                 "fiscal_year","fiscal_month"]
    for col in mandatory:
        null_count = ft[col].isna().sum()
        check(f"No nulls in {col}", null_count == 0, f"{null_count} nulls")

    # Sign convention
    revenue_rows = ft[ft["account_type"] == "Revenue"]
    expense_rows = ft[ft["account_type"] == "Expense"]
    pct_rev_pos  = (revenue_rows["signed_amount_cad"] > 0).mean()
    pct_exp_neg  = (expense_rows["signed_amount_cad"] < 0).mean()
    check("Revenue rows mostly positive signed_amount_cad",
          pct_rev_pos > 0.85, f"{pct_rev_pos*100:.1f}% positive")
    check("Expense rows mostly negative signed_amount_cad",
          pct_exp_neg > 0.85, f"{pct_exp_neg*100:.1f}% negative")

    # Amount sanity (99th percentile < 5M CAD)
    p99 = ft["amount_cad"].quantile(0.99)
    check("99th-percentile amount_cad < 5M",
          p99 < 5_000_000, f"p99 = {p99:,.0f} CAD", warn_only=True)

    # Fiscal columns present
    check("fiscal_year & fiscal_month populated on all rows",
          ft[["fiscal_year","fiscal_month"]].notna().all().all())

def test_fact_budget(fb, dd, da, dept):
    print("\n── fact_budget ──")

    check("No duplicate budget_key",
          fb["budget_key"].duplicated().sum() == 0)

    valid_dates = set(dd["date_key"])
    orphan_dates = (~fb["date_key"].isin(valid_dates)).sum()
    check("All date_key values in dim_date",
          orphan_dates == 0, f"{orphan_dates} orphans")

    valid_accts = set(da["account_key"])
    orphan_accts = (~fb["account_key"].isin(valid_accts)).sum()
    check("All account_key values in dim_account",
          orphan_accts == 0, f"{orphan_accts} orphans")

    valid_depts = set(dept["dept_key"])
    orphan_depts = (~fb["dept_key"].isin(valid_depts)).sum()
    check("All dept_key values in dim_department",
          orphan_depts == 0, f"{orphan_depts} orphans")

    check("signed_budget_cad column present",
          "signed_budget_cad" in fb.columns)
    check("period_year and period_month present",
          all(c in fb.columns for c in ["period_year","period_month"]))

    check("No nulls in budget_amount",
          fb["budget_amount"].isna().sum() == 0)

def test_fact_fx(fer, dd):
    print("\n── fact_exchange_rates ──")

    valid_dates = set(dd["date_key"])
    orphan = (~fer["date_key"].isin(valid_dates)).sum()
    check("All date_key values in dim_date",
          orphan == 0, f"{orphan} orphans")

    expected_ccys = {"USD","EUR","GBP","CHF","JPY","AUD"}
    actual_ccys   = set(fer["from_currency"].unique())
    check("All 6 foreign currencies present",
          expected_ccys == actual_ccys, str(actual_ccys))

    check("No null exchange_rate",
          fer["exchange_rate"].isna().sum() == 0)
    check("All rates > 0",
          (fer["exchange_rate"] > 0).all())

def test_fiscal_calendar(dd):
    print("\n── Fiscal calendar consistency ──")

    # April in dim_date should always be fiscal_month=1
    april_rows = dd[dd["month"] == 4]
    check("April → fiscal_month = 1",
          (april_rows["fiscal_month"] == 1).all())

    # March should be fiscal_month = 12
    march_rows = dd[dd["month"] == 3]
    check("March → fiscal_month = 12",
          (march_rows["fiscal_month"] == 12).all())

    # FY label format
    check("fiscal_year_label format = 'FY####'",
          dd["fiscal_year_label"].str.match(r"^FY\d{4}$").all())

# ── Summary ────────────────────────────────────────────────────────────────────

def print_summary():
    print("\n" + "="*56)
    fails = [r for r in results if r[1] == "FAIL"]
    warns = [r for r in results if r[1] == "WARN"]
    passes= [r for r in results if r[1] == "PASS"]
    print(f"  Results:  {len(passes)} passed  |  {len(warns)} warnings  |  {len(fails)} failed")
    if fails:
        print("\n  Failed checks:")
        for label, _, detail in fails:
            print(f"    {FAIL}  {label}  {detail}")
    print("="*56)
    return len(fails) == 0

# ── Main ───────────────────────────────────────────────────────────────────────

def main():
    args   = parse_args()
    folder = Path(args.data)

    print(f"\nPower BI Data Validation")
    print(f"Source: {folder.resolve()}\n")

    dd     = load(folder, "dim_date")
    da     = load(folder, "dim_account")
    dept   = load(folder, "dim_department")
    curr   = load(folder, "dim_currency")
    vendor = load(folder, "dim_vendor")
    ft     = load(folder, "fact_transactions")
    fb     = load(folder, "fact_budget")
    fer    = load(folder, "fact_exchange_rates")

    test_dimensions(dd, da, dept, curr, vendor)
    test_fact_transactions(ft, dd, da, dept, vendor)
    test_fact_budget(fb, dd, da, dept)
    test_fact_fx(fer, dd)
    test_fiscal_calendar(dd)

    ok = print_summary()
    sys.exit(0 if ok else 1)

if __name__ == "__main__":
    main()
