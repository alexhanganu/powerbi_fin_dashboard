"""
prepare_for_powerbi.py
======================
Transforms raw generated data into Power BI-ready CSVs.

Fixes applied
-------------
1. fact_budget — add date_key (first day of fiscal period) so it joins dim_date
2. fact_budget — add period_year / period_month (calendar) for clarity
3. fact_transactions — add signed_amount_cad (credits negative) for P&L math
4. fact_transactions — add fiscal_year / fiscal_month from dim_date join
5. fact_transactions — clean vendor_key (Int64, not float)
6. dim_account — add sort_order and display_section columns for visual ordering
7. dim_date — add year_month_key (YYYYMM int) and short_month_label for axis labels
8. fact_exchange_rates — pivot to wide format (one row per date, one col per currency)
   as an optional convenience table for Power BI calculated columns
9. All output written to ../powerbi_data/ as UTF-8 CSV (no BOM issues)

Usage
-----
  python prepare_for_powerbi.py
  python prepare_for_powerbi.py --source ../data_generation/output --dest ../powerbi_data
"""

import argparse
from pathlib import Path
import pandas as pd
import numpy as np

# ── CLI ────────────────────────────────────────────────────────────────────────
def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--source", default="../data_generation/output",
                   help="Folder containing raw CSVs from generate.py")
    p.add_argument("--dest",   default="../powerbi_data",
                   help="Output folder for Power BI-ready CSVs")
    return p.parse_args()

# ── Helpers ────────────────────────────────────────────────────────────────────
def read(folder: Path, name: str) -> pd.DataFrame:
    return pd.read_csv(folder / f"{name}.csv")

def write(df: pd.DataFrame, folder: Path, name: str):
    folder.mkdir(parents=True, exist_ok=True)
    df.to_csv(folder / f"{name}.csv", index=False, encoding="utf-8")
    print(f"  ✓ {name:35s}  {len(df):>7,} rows  {len(df.columns):>3} cols")

# ── fiscal → calendar month mapping ──────────────────────────────────────────
def fiscal_to_cal(fy: pd.Series, fm: pd.Series):
    """Return (calendar_year, calendar_month) Series given fiscal_year, fiscal_month."""
    cal_month = ((fm + 2) % 12 + 1)          # FM1=Apr(4) … FM12=Mar(3)
    cal_year  = fy.where(cal_month >= 4, fy + 1)
    return cal_year.astype(int), cal_month.astype(int)

# ── 1. dim_date ───────────────────────────────────────────────────────────────
def fix_dim_date(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["year_month_key"]    = df["year"] * 100 + df["month"]           # 202204
    df["short_month_label"] = df["full_date"].str[:7]                  # "2022-04"
    df["fy_month_label"]    = "FY" + df["fiscal_year"].astype(str) + \
                               "-M" + df["fiscal_month"].astype(str).str.zfill(2)
    # Boolean → int for Snowflake / PBI compatibility
    for col in ["is_weekend","is_month_end","is_quarter_end"]:
        df[col] = df[col].astype(int)
    return df

# ── 2. dim_account ────────────────────────────────────────────────────────────
ACCOUNT_ORDER = {
    "Revenue":  (1, "Revenue"),
    "Expense":  (2, "Operating Expenses"),
    "Asset":    (3, "Balance Sheet — Assets"),
    "Liab":     (4, "Balance Sheet — Liabilities"),
    "Equity":   (5, "Balance Sheet — Equity"),
}

def fix_dim_account(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["display_section"] = df["account_type"].map(
        lambda t: ACCOUNT_ORDER.get(t, (9, t))[1])
    df["section_sort"]    = df["account_type"].map(
        lambda t: ACCOUNT_ORDER.get(t, (9, t))[0])
    df["account_sort"]    = df["section_sort"] * 1000 + df["account_key"]
    df["pl_sign"]         = df["normal_balance"].map(
        {"Credit": 1, "Debit": -1}).fillna(1).astype(int)   # multiply to get income-positive
    return df

# ── 3. dim_department ─────────────────────────────────────────────────────────
def fix_dim_department(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["parent_dept_key"] = df["parent_dept_key"].astype("Int64")     # nullable int
    return df

# ── 4. fact_transactions ──────────────────────────────────────────────────────
def fix_fact_transactions(ft: pd.DataFrame, dd: pd.DataFrame,
                           da: pd.DataFrame) -> pd.DataFrame:
    ft = ft.copy()

    # Join fiscal columns from dim_date
    fiscal = dd[["date_key","fiscal_year","fiscal_month",
                 "year_month_key","short_month_label","fy_month_label"]].drop_duplicates()
    ft = ft.merge(fiscal, on="date_key", how="left")

    # Join account sign + type
    acct = da[["account_key","account_type","is_pl_account","pl_sign"]]
    ft   = ft.merge(acct, on="account_key", how="left")

    # Signed amount: Revenue positive, Expense negative (income-statement view)
    ft["signed_amount_cad"] = ft["amount_cad"] * ft["pl_sign"]

    # Clean vendor_key to nullable int
    ft["vendor_key"] = ft["vendor_key"].astype("Int64")

    # Drop helper column
    ft = ft.drop(columns=["pl_sign"])

    # Ensure booleans are int
    for col in ["is_intercompany","is_reversal"]:
        ft[col] = ft[col].astype(int)

    return ft

# ── 5. fact_budget ────────────────────────────────────────────────────────────
def fix_fact_budget(fb: pd.DataFrame, dd: pd.DataFrame,
                    da: pd.DataFrame) -> pd.DataFrame:
    fb = fb.copy()

    # Add calendar year/month
    fb["period_year"], fb["period_month"] = fiscal_to_cal(
        fb["fiscal_year"], fb["fiscal_month"])

    # Add date_key = first day of that calendar month
    fb["date_key"] = (fb["period_year"] * 10000 +
                      fb["period_month"] * 100 + 1).astype(int)

    # Validate the date_key exists in dim_date
    valid = set(dd["date_key"])
    orphans = fb[~fb["date_key"].isin(valid)]
    if len(orphans):
        print(f"    ⚠  {len(orphans)} budget rows with date_key not in dim_date — clamping")
        # Clamp to nearest valid date_key
        valid_sorted = sorted(valid)
        fb.loc[~fb["date_key"].isin(valid), "date_key"] = valid_sorted[0]

    # Add year_month_key and labels from dim_date
    date_lookup = dd.drop_duplicates("date_key").set_index("date_key")[
        ["year_month_key","short_month_label","fiscal_year_label","fy_month_label"]]
    fb = fb.join(date_lookup, on="date_key", how="left")

    # Join account sign
    acct = da[["account_key","account_type","pl_sign"]]
    fb   = fb.merge(acct, on="account_key", how="left")
    fb["signed_budget_cad"] = fb["budget_amount"] * fb["pl_sign"]
    fb = fb.drop(columns=["pl_sign"])

    return fb

# ── 6. fact_exchange_rates — wide pivot ───────────────────────────────────────
def build_exchange_rates_wide(fer: pd.DataFrame) -> pd.DataFrame:
    wide = fer.pivot_table(
        index="date_key", columns="from_currency",
        values="exchange_rate", aggfunc="mean").reset_index()
    wide.columns.name = None
    wide.columns = ["date_key"] + [f"rate_{c}_CAD" for c in wide.columns[1:]]
    wide = wide.sort_values("date_key").reset_index(drop=True)
    return wide

# ── Main ───────────────────────────────────────────────────────────────────────
def main():
    args   = parse_args()
    src    = Path(args.source)
    dst    = Path(args.dest)

    print(f"\n{'='*60}")
    print(f"  Power BI Data Prep")
    print(f"  Source : {src.resolve()}")
    print(f"  Dest   : {dst.resolve()}")
    print(f"{'='*60}\n")

    # Load raw
    dim_date     = read(src, "dim_date")
    dim_currency = read(src, "dim_currency")
    dim_dept     = read(src, "dim_department")
    dim_account  = read(src, "dim_account")
    dim_vendor   = read(src, "dim_vendor")
    fact_txn     = read(src, "fact_transactions")
    fact_budget  = read(src, "fact_budget")
    fact_fx      = read(src, "fact_exchange_rates")

    print("Transforming tables...")

    # Fix dims first (fact transforms depend on them)
    dim_date_out    = fix_dim_date(dim_date)
    dim_account_out = fix_dim_account(dim_account)
    dim_dept_out    = fix_dim_department(dim_dept)

    # Fix facts
    fact_txn_out    = fix_fact_transactions(fact_txn, dim_date_out, dim_account_out)
    fact_budget_out = fix_fact_budget(fact_budget, dim_date_out, dim_account_out)
    fx_wide         = build_exchange_rates_wide(fact_fx)

    print("\nWriting Power BI-ready CSVs...")
    write(dim_date_out,    dst, "dim_date")
    write(dim_account_out, dst, "dim_account")
    write(dim_dept_out,    dst, "dim_department")
    write(dim_currency,    dst, "dim_currency")
    write(dim_vendor,      dst, "dim_vendor")
    write(fact_txn_out,    dst, "fact_transactions")
    write(fact_budget_out, dst, "fact_budget")
    write(fact_fx,         dst, "fact_exchange_rates")
    write(fx_wide,         dst, "fact_exchange_rates_wide")

    print(f"\n✅  All tables written to '{dst}/'")
    return dst

if __name__ == "__main__":
    main()
