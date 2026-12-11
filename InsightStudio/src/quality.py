"""Data import, validation and cleaning for the Sample Superstore data."""
from __future__ import annotations
import numpy as np
import pandas as pd

RAW_COLUMNS = [
    "Row ID", "Order ID", "Order Date", "Ship Date", "Ship Mode", "Customer ID",
    "Customer Name", "Segment", "Country", "City", "State", "Postal Code", "Region",
    "Product ID", "Category", "Sub-Category", "Product Name", "Sales", "Quantity",
    "Discount", "Profit",
]
RENAME = {c: c.lower().replace("-", "_").replace(" ", "_") for c in RAW_COLUMNS}

DICTIONARY = [
    ("Row ID", "integer", "Identifier (dropped from models)"),
    ("Order ID / Customer ID / Product ID", "text", "Identifiers used for grouping"),
    ("Order Date", "date", "Time index of all models"),
    ("Ship Date", "date", "Excluded from features (unknown when the order is placed)"),
    ("Ship Mode, Segment, Country, City, State, Postal Code, Region", "categorical", "Grouping keys / filters"),
    ("Category, Sub-Category, Product Name", "categorical", "Grouping keys / filters"),
    ("Sales", "USD", "Revenue of the order line (after discount); forecast target"),
    ("Quantity", "units", "Units sold in the line"),
    ("Discount", "0 - 1", "Discount rate applied to the line"),
    ("Profit", "USD", "Profit of the line (can be negative); profitability target"),
    ("Customer Name", "text", "Dropped for privacy"),
]


def read_csv_any(path_or_buffer) -> pd.DataFrame:
    """Read a CSV that may be utf-8 or latin-1 encoded."""
    try:
        return pd.read_csv(path_or_buffer, encoding="utf-8")
    except UnicodeDecodeError:
        if hasattr(path_or_buffer, "seek"):
            path_or_buffer.seek(0)
        return pd.read_csv(path_or_buffer, encoding="latin-1")


def validate_schema(df: pd.DataFrame) -> list[str]:
    """Return a list of blocking problems (empty list = file is usable)."""
    errors = []
    df_cols = [str(c).strip() for c in df.columns]
    missing = [c for c in RAW_COLUMNS if c not in df_cols]
    if missing:
        errors.append("Missing columns: " + ", ".join(missing))
        return errors
    d = df.copy()
    d.columns = df_cols
    for col in ("Order Date", "Ship Date"):
        parsed = pd.to_datetime(d[col], format="%m/%d/%Y", errors="coerce")
        if parsed.isna().mean() > 0.01:
            parsed = pd.to_datetime(d[col], errors="coerce")
        if parsed.isna().mean() > 0.01:
            errors.append(f"Column '{col}' contains dates that cannot be parsed")
    for col in ("Sales", "Quantity", "Discount", "Profit"):
        if pd.to_numeric(d[col], errors="coerce").isna().mean() > 0.01:
            errors.append(f"Column '{col}' must be numeric")
    if len(d) < 200:
        errors.append("File has fewer than 200 rows - too small for forecasting")
    return errors


def _parse_dates(s: pd.Series) -> pd.Series:
    out = pd.to_datetime(s, format="%m/%d/%Y", errors="coerce")
    if out.isna().any():
        out = out.fillna(pd.to_datetime(s, errors="coerce"))
    return out


def clean_superstore(raw: pd.DataFrame):
    """Clean the raw frame. Returns (clean_df, report dict). Every step is logged."""
    raw = raw.copy()
    raw.columns = [str(c).strip() for c in raw.columns]
    log = []
    n0 = len(raw)

    df = raw[RAW_COLUMNS].rename(columns=RENAME)
    df["order_date"] = _parse_dates(df["order_date"])
    df["ship_date"] = _parse_dates(df["ship_date"])
    for c in ("sales", "quantity", "discount", "profit"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    log.append(dict(step="Parse", rows_removed=0,
                    action="Dates parsed as MM/DD/YYYY, numeric columns coerced",
                    reason="Explicit formats avoid silent day/month swaps"))

    missing = {c: int(v) for c, v in df.isna().sum().items() if v > 0}
    # rows that cannot be used at all
    bad_core = df[["order_date", "sales", "quantity", "discount", "profit"]].isna().any(axis=1)
    if bad_core.any():
        df = df[~bad_core]
        log.append(dict(step="Missing values", rows_removed=int(bad_core.sum()),
                        action="Dropped rows with missing date/sales/quantity/discount/profit",
                        reason="Core fields are required by every model"))
    else:
        log.append(dict(step="Missing values", rows_removed=0,
                        action="No missing values in the core fields",
                        reason="Re-checked on every import"))

    # postal code -> 5 digit text
    pc = df["postal_code"].astype("string")
    pc = pc.str.replace(r"\.0$", "", regex=True)
    short = int((pc.str.len() < 5).fillna(False).sum())
    df["postal_code"] = pc.str.zfill(5)
    log.append(dict(step="Postal code", rows_removed=0,
                    action=f"Converted to 5-digit text ({short} lost a leading zero)",
                    reason="Identifier, not a number"))

    # duplicates
    key = [c for c in df.columns if c != "row_id"]
    dup_mask = df.duplicated(subset=key, keep="first")
    n_dup = int(dup_mask.sum())
    if n_dup:
        df = df[~dup_mask]
    log.append(dict(step="Duplicates", rows_removed=n_dup,
                    action="Removed exact duplicate lines (same order, product and values; Row ID ignored)",
                    reason="Same Order ID + Product ID + values is a double entry"))

    # invalid values
    checks = []
    bad_qty = df["quantity"] <= 0
    bad_disc = (df["discount"] < 0) | (df["discount"] > 1)
    bad_sales = df["sales"] <= 0
    ship_before = df["ship_date"] < df["order_date"]
    removed_invalid = bad_qty | bad_disc | bad_sales
    if removed_invalid.any():
        df = df[~removed_invalid]
    log.append(dict(step="Invalid values", rows_removed=int(removed_invalid.sum()),
                    action="Removed Quantity <= 0, Discount outside [0,1] or Sales <= 0",
                    reason="Impossible values; none expected in this dataset"))

    # informational checks
    up = df["sales"] / (df["quantity"] * (1 - df["discount"]).clip(lower=0.01))
    g = up.groupby(df["product_id"]).agg(["min", "max"])
    price_spread = int(((g["max"] / g["min"] - 1) > 0.01).sum())
    names = int((df.groupby("product_id")["product_name"].nunique() > 1).sum())
    ls = np.log(df["sales"])
    q1, q3 = ls.quantile([0.25, 0.75])
    sales_out = int(((ls < q1 - 1.5 * (q3 - q1)) | (ls > q3 + 1.5 * (q3 - q1))).sum())
    q1p, q3p = df["profit"].quantile([0.25, 0.75])
    profit_out = int(((df["profit"] < q1p - 3 * (q3p - q1p)) | (df["profit"] > q3p + 3 * (q3p - q1p))).sum())
    neg = int((df["profit"] < 0).sum())

    def chk(name, count, detail, level):
        checks.append(dict(name=name, count=int(count), detail=detail, level=level))

    chk("Missing values (core fields)", sum(missing.values()), "Cells missing in any column", "ok" if not missing else "warn")
    chk("Exact duplicate lines", n_dup, "Same order, product and values (Row ID ignored)", "ok" if n_dup == 0 else "warn")
    chk("Ship date before order date", int(ship_before.sum()), "Date consistency", "ok" if ship_before.sum() == 0 else "fail")
    chk("Quantity <= 0 or Sales <= 0", int((bad_qty | bad_sales).sum()), "Invalid values", "ok" if (bad_qty | bad_sales).sum() == 0 else "fail")
    chk("Discount outside [0, 1]", int(bad_disc.sum()), "Invalid values", "ok" if bad_disc.sum() == 0 else "fail")
    chk("Product IDs with more than one name", names, "Kept; grouping uses Product ID", "warn" if names else "ok")
    chk("Product IDs with >1% unit-price spread", price_spread, "Informational: list prices change over time", "info")
    chk("Sales outliers (IQR on log scale)", sales_out, "Kept and tagged, never silently dropped", "info")
    chk("Profit outliers (3 x IQR)", profit_out, "Kept and tagged: large losses are real signals", "info")
    chk("Loss-making lines (Profit < 0)", neg, f"{neg / len(df):.1%} of lines - valid business data", "info")

    df = df.sort_values(["order_date", "order_id"]).reset_index(drop=True)
    report = dict(
        rows_raw=int(n0), rows_clean=int(len(df)), columns=len(RAW_COLUMNS),
        date_min=str(df["order_date"].min().date()), date_max=str(df["order_date"].max().date()),
        missing_by_column=missing, checks=checks, cleaning_log=log, dictionary=DICTIONARY,
        n_orders=int(df["order_id"].nunique()), n_customers=int(df["customer_id"].nunique()),
        n_products=int(df["product_id"].nunique()),
    )
    return df, report
