"""Feature engineering: time features, margins, discount buckets, order and customer aggregates."""
from __future__ import annotations
import numpy as np
import pandas as pd

DISC_LEVEL_ORDER = [0.0, 0.1, 0.15, 0.2, 0.3, 0.32, 0.4, 0.45, 0.5, 0.6, 0.7, 0.8]


def discount_bucket(d: pd.Series) -> pd.Series:
    bins = [-0.001, 0.0, 0.10, 0.20, 0.40, 1.0]
    labels = ["0%", "1-10%", "11-20%", "21-40%", "41%+"]
    return pd.cut(d, bins=bins, labels=labels).astype(str)


def add_features(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy()
    d["year"] = d["order_date"].dt.year
    d["month"] = d["order_date"].dt.month
    d["quarter"] = d["order_date"].dt.quarter
    d["weekday"] = d["order_date"].dt.dayofweek
    d["ym"] = d["order_date"].dt.to_period("M").dt.to_timestamp()
    d["holiday_season"] = d["month"].isin([11, 12]).astype(int)
    d["margin"] = np.where(d["sales"] > 0, d["profit"] / d["sales"], 0.0)
    d["unit_price"] = d["sales"] / (d["quantity"] * (1 - d["discount"]).clip(lower=0.01))
    d["disc_bucket"] = discount_bucket(d["discount"])
    d["is_loss"] = (d["profit"] < 0).astype(int)
    g = d.groupby("order_id")
    d["order_value"] = g["sales"].transform("sum")
    d["basket_items"] = g["quantity"].transform("sum")
    d["basket_lines"] = g["product_id"].transform("count")
    return d


def monthly(df: pd.DataFrame, col: str = "sales", full_index: pd.DatetimeIndex | None = None) -> pd.Series:
    s = df.set_index("order_date")[col].resample("MS").sum()
    if full_index is not None:
        s = s.reindex(full_index, fill_value=0.0)
    return s


def lag_features(y: pd.Series) -> pd.DataFrame:
    """Lag / rolling features for a monthly series. All use only past values (shifted)."""
    f = pd.DataFrame({"y": y})
    f["lag1"] = y.shift(1)
    f["lag3"] = y.shift(3)
    f["lag12"] = y.shift(12)
    f["roll3"] = y.shift(1).rolling(3).mean()
    f["month"] = y.index.month
    return f


def category_region_summary(df: pd.DataFrame) -> pd.DataFrame:
    g = df.groupby(["category", "region"]).agg(sales=("sales", "sum"), profit=("profit", "sum"),
                                                lines=("sales", "size"), avg_discount=("discount", "mean"))
    g["margin"] = g["profit"] / g["sales"]
    return g.reset_index()
