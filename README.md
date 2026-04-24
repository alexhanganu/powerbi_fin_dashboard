Power BI Dashboard project on financial synthetic data

# data_generation

Synthetic financial data generator for the Power BI / Snowflake / Azure portfolio project.

## Tables produced

| Table | Rows (default) | Description |
|---|---|---|
| `dim_date` | 1 096 | Calendar spine with fiscal year (April start) and ISO week attributes |
| `dim_currency` | 7 | Supported currencies — CAD functional + 6 foreign |
| `dim_department` | 12 | Org structure: Corporate / Investment / Operations divisions |
| `dim_account` | 25 | Chart of accounts — Assets, Liabilities, Equity, Revenue, Expense |
| `dim_vendor` | 18 | Supplier master with category mapping |
| `fact_exchange_rates` | 6 576 | Daily FX rates (random-walk with mean reversion) vs. CAD |
| `fact_budget` | 5 616 | Monthly budget by department × P&L account |
| `fact_transactions` | 30 000 | GL transaction lines with multi-currency amounts |

## Star schema

```
                    dim_date
                       │
dim_department ─── fact_transactions ─── dim_account
                       │
                    dim_vendor
                       │
                    dim_currency ─── fact_exchange_rates
                       │
                    fact_budget
```

## Usage

```bash
# Install dependencies
pip install faker pandas numpy pyarrow

# Default run (30 000 transactions, 2022–2024, CSV + Parquet)
python generate.py

# Custom run
python generate.py --rows 100000 --start 2021-01-01 --end 2025-12-31 --format parquet --seed 7

# CSV only (faster, no pyarrow needed)
python generate.py --format csv
```

### Arguments

| Argument | Default | Description |
|---|---|---|
| `--rows` | 30 000 | Number of transaction rows |
| `--seed` | 42 | Random seed for reproducibility |
| `--start` | 2022-01-01 | Start date |
| `--end` | 2024-12-31 | End date |
| `--format` | both | `csv`, `parquet`, or `both` |
| `--output` | output/ | Output directory |

## Next steps (data pipeline)

1. Upload `data/*` to **ADLS Gen2** bronze container
2. Run **ADF pipeline** to copy and type-cast to silver zone
3. Load silver files into **Snowflake RAW schema** via ADF Snowflake connector
4. Run **dbt** to build `STAGING` and `ANALYTICS` schemas (star schema)
5. Connect **Power BI** to Snowflake `ANALYTICS` schema

```bash
> python prepare_for_powerbi.py

> python test_powerbi_data.py

```

## Design notes

- Fiscal year starts **April 1** (common for Canadian PE firms like Novacap)
- Currency distribution: CAD 60 %, USD 22 %, EUR 8 %, GBP 4 %, others 6 %
- Revenue accounts are restricted to investment departments (Portfolio Mgmt, Deal Origination, Value Creation, Investor Relations, Operations Funds)
- FX rates follow a random walk with mean reversion toward 2023 Bank of Canada averages
- Transaction amounts follow a log-normal distribution (revenue skewed higher than expenses)
