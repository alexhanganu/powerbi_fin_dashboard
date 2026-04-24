// ============================================================
// POWER QUERY M CODE — Novacap Financial Dashboard
// ============================================================
// HOW TO USE:
//   1. Power BI Desktop → Transform Data → Advanced Editor
//   2. Replace the content with each query below
//   3. Set the BasePath parameter FIRST, then run each table query
// ============================================================


// ── STEP 0: Create a Parameter called "BasePath" ──────────────
// Home → Manage Parameters → New Parameter
// Name: BasePath
// Type: Text
// Current Value: C:\Users\YourName\financial-dashboard\powerbi_data\
//   (use forward slashes or double-backslashes on Windows)


// ── dim_date ──────────────────────────────────────────────────
let
    Source = Csv.Document(
        File.Contents( BasePath & "dim_date.csv" ),
        [ Delimiter=",", Columns=20, Encoding=65001, QuoteStyle=QuoteStyle.None ]
    ),
    Headers     = Table.PromoteHeaders( Source, [ PromoteAllScalars=true ] ),
    TypedTable  = Table.TransformColumnTypes( Headers, {
        {"date_key",          Int64.Type},
        {"full_date",         type date},
        {"year",              Int64.Type},
        {"quarter",           Int64.Type},
        {"month",             Int64.Type},
        {"month_name",        type text},
        {"month_name_fr",     type text},
        {"week_of_year",      Int64.Type},
        {"day_of_week",       Int64.Type},
        {"day_name",          type text},
        {"is_weekend",        Int64.Type},
        {"is_month_end",      Int64.Type},
        {"is_quarter_end",    Int64.Type},
        {"fiscal_year",       Int64.Type},
        {"fiscal_quarter",    Int64.Type},
        {"fiscal_month",      Int64.Type},
        {"fiscal_year_label", type text},
        {"year_month_key",    Int64.Type},
        {"short_month_label", type text},
        {"fy_month_label",    type text}
    })
in
    TypedTable


// ── dim_account ───────────────────────────────────────────────
let
    Source     = Csv.Document(
        File.Contents( BasePath & "dim_account.csv" ),
        [ Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.None ]
    ),
    Headers    = Table.PromoteHeaders( Source, [ PromoteAllScalars=true ] ),
    TypedTable = Table.TransformColumnTypes( Headers, {
        {"account_key",      Int64.Type},
        {"account_code",     type text},
        {"account_name",     type text},
        {"account_type",     type text},
        {"account_category", type text},
        {"normal_balance",   type text},
        {"is_pl_account",    type logical},
        {"display_section",  type text},
        {"section_sort",     Int64.Type},
        {"account_sort",     Int64.Type},
        {"pl_sign",          Int64.Type}
    })
in
    TypedTable


// ── dim_department ────────────────────────────────────────────
let
    Source     = Csv.Document(
        File.Contents( BasePath & "dim_department.csv" ),
        [ Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.None ]
    ),
    Headers    = Table.PromoteHeaders( Source, [ PromoteAllScalars=true ] ),
    TypedTable = Table.TransformColumnTypes( Headers, {
        {"dept_key",         Int64.Type},
        {"dept_name",        type text},
        {"dept_code",        type text},
        {"division",         type text},
        {"parent_dept_key",  Int64.Type}
    })
in
    TypedTable


// ── dim_currency ──────────────────────────────────────────────
let
    Source     = Csv.Document(
        File.Contents( BasePath & "dim_currency.csv" ),
        [ Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.None ]
    ),
    Headers    = Table.PromoteHeaders( Source, [ PromoteAllScalars=true ] ),
    TypedTable = Table.TransformColumnTypes( Headers, {
        {"currency_key",   Int64.Type},
        {"currency_code",  type text},
        {"currency_name",  type text},
        {"symbol",         type text},
        {"is_functional",  type logical}
    })
in
    TypedTable


// ── dim_vendor ────────────────────────────────────────────────
let
    Source     = Csv.Document(
        File.Contents( BasePath & "dim_currency.csv" ),
        [ Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.None ]
    ),
    Headers    = Table.PromoteHeaders( Source, [ PromoteAllScalars=true ] ),
    TypedTable = Table.TransformColumnTypes( Headers, {
        {"vendor_key",      Int64.Type},
        {"vendor_name",     type text},
        {"vendor_category", type text},
        {"vendor_country",  type text},
        {"is_active",       type logical}
    })
in
    TypedTable


// ── fact_transactions ─────────────────────────────────────────
let
    Source     = Csv.Document(
        File.Contents( BasePath & "fact_transactions.csv" ),
        [ Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.None ]
    ),
    Headers    = Table.PromoteHeaders( Source, [ PromoteAllScalars=true ] ),
    TypedTable = Table.TransformColumnTypes( Headers, {
        {"transaction_key",   Int64.Type},
        {"transaction_id",    type text},
        {"date_key",          Int64.Type},
        {"posting_date",      type date},
        {"period_year",       Int64.Type},
        {"period_month",      Int64.Type},
        {"dept_key",          Int64.Type},
        {"account_key",       Int64.Type},
        {"vendor_key",        Int64.Type},
        {"currency_code",     type text},
        {"amount_local",      type number},
        {"amount_cad",        type number},
        {"transaction_type",  type text},
        {"description",       type text},
        {"reference_number",  type text},
        {"is_intercompany",   Int64.Type},
        {"is_reversal",       Int64.Type},
        {"created_by",        type text},
        {"approved_by",       type text},
        {"source_system",     type text},
        {"fiscal_year",       Int64.Type},
        {"fiscal_month",      Int64.Type},
        {"year_month_key",    Int64.Type},
        {"short_month_label", type text},
        {"fy_month_label",    type text},
        {"account_type",      type text},
        {"is_pl_account",     type logical},
        {"signed_amount_cad", type number}
    }),
    // Remove rows flagged as reversals for cleaner P&L
    // Comment out this step if you want full audit trail
    FilterReversals = Table.SelectRows( TypedTable, each [is_reversal] = 0 )
in
    FilterReversals


// ── fact_budget ───────────────────────────────────────────────
let
    Source     = Csv.Document(
        File.Contents( BasePath & "fact_budget.csv" ),
        [ Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.None ]
    ),
    Headers    = Table.PromoteHeaders( Source, [ PromoteAllScalars=true ] ),
    TypedTable = Table.TransformColumnTypes( Headers, {
        {"budget_key",          Int64.Type},
        {"fiscal_year",         Int64.Type},
        {"fiscal_month",        Int64.Type},
        {"dept_key",            Int64.Type},
        {"account_key",         Int64.Type},
        {"currency_code",       type text},
        {"budget_amount",       type number},
        {"budget_version",      type text},
        {"period_year",         Int64.Type},
        {"period_month",        Int64.Type},
        {"date_key",            Int64.Type},
        {"year_month_key",      Int64.Type},
        {"short_month_label",   type text},
        {"fiscal_year_label",   type text},
        {"fy_month_label",      type text},
        {"account_type",        type text},
        {"signed_budget_cad",   type number}
    })
in
    TypedTable


// ── fact_exchange_rates ───────────────────────────────────────
let
    Source     = Csv.Document(
        File.Contents( BasePath & "fact_exchange_rates.csv" ),
        [ Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.None ]
    ),
    Headers    = Table.PromoteHeaders( Source, [ PromoteAllScalars=true ] ),
    TypedTable = Table.TransformColumnTypes( Headers, {
        {"rate_key",        Int64.Type},
        {"date_key",        Int64.Type},
        {"from_currency",   type text},
        {"to_currency",     type text},
        {"exchange_rate",   type number},
        {"rate_source",     type text}
    })
in
    TypedTable
