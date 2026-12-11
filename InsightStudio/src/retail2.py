"""Online Retail II (UCI, CC BY 4.0) adapter: import, cleaning and the analytics that its columns allow.

Columns: Invoice, StockCode, Description, Quantity, InvoiceDate, Price, Customer ID, Country.
It has no profit, discount, category or segment, so only revenue-based analysis is offered."""
from __future__ import annotations
import numpy as np
import pandas as pd

from . import config, features, forecasting as F, segmentation as S, anomalies as A, insights as I
from .engine import BaseData, forecast_payload, CFGS_DAILY

COLS = ["Invoice", "StockCode", "Description", "Quantity", "InvoiceDate", "Price", "Customer ID", "Country"]
DICT = [("Invoice", "text", "Invoice number; starts with C for a cancellation"),
        ("StockCode", "text", "Product code"), ("Description", "text", "Product name"),
        ("Quantity", "integer", "Units; negative for returns"), ("InvoiceDate", "datetime", "Time index"),
        ("Price", "GBP", "Unit price"), ("Customer ID", "number", "Anonymised; missing for ~23% of lines"),
        ("Country", "text", "Customer country")]


def read_any(path, ext: str | None = None) -> list[pd.DataFrame]:
    """Return one frame per Excel sheet (or a single frame for a CSV). `ext` is needed for file-like objects."""
    p = (ext or str(path)).lower()
    if p.endswith((".xlsx", ".xls")):
        sheets = pd.read_excel(path, sheet_name=None)
        return [sh for _, sh in sorted(sheets.items())]
    return [quality_csv(path)]


def quality_csv(path):
    from .quality import read_csv_any
    return read_csv_any(path)


def validate(frames: list[pd.DataFrame]) -> list[str]:
    errs = []
    for f in frames:
        cols = [str(c).strip() for c in f.columns]
        miss = [c for c in COLS if c not in cols]
        if miss:
            return ["Missing columns: " + ", ".join(miss) + ". Expected the UCI Online Retail II layout."]
    if sum(len(f) for f in frames) < 1000:
        errs.append("File has fewer than 1,000 rows")
    return errs


def clean(frames: list[pd.DataFrame]):
    log = []
    fs = []
    for f in frames:
        f = f.copy()
        f.columns = [str(c).strip() for c in f.columns]
        fs.append(f[COLS])
    n_raw = sum(len(f) for f in fs)
    overlap = 0
    if len(fs) > 1:
        fs = [f.assign(InvoiceDate=pd.to_datetime(f["InvoiceDate"], errors="coerce")) for f in fs]
        fs.sort(key=lambda f: f["InvoiceDate"].min())
        out = [fs[0]]
        for nxt in fs[1:]:
            lo = nxt["InvoiceDate"].min()
            prev = out[-1]
            cut = prev["InvoiceDate"] >= lo
            overlap += int(cut.sum())
            out[-1] = prev[~cut]
            out.append(nxt)
        fs = out
    df = pd.concat(fs, ignore_index=True)
    log.append(dict(step="Merge sheets", rows_removed=overlap,
                    action=f"Sheets merged; {overlap:,} overlapping rows of the older sheet removed" if len(fs) > 1 else "Single file",
                    reason="Consecutive sheets share their first days; keeping both would double count"))
    df["InvoiceDate"] = pd.to_datetime(df["InvoiceDate"], errors="coerce")
    bad_date = df["InvoiceDate"].isna()
    if bad_date.any():
        df = df[~bad_date]
    df["Invoice"] = df["Invoice"].astype(str)
    df["is_cancel"] = df["Invoice"].str.startswith("C")
    df["value"] = df["Quantity"] * df["Price"]
    n_cust_missing = int(df["Customer ID"].isna().sum())
    n_desc_missing = int(df["Description"].isna().sum())
    n_dups = int(df.duplicated(subset=COLS).sum())
    ret = df["is_cancel"] | (df["Quantity"] <= 0)
    bad_price = (df["Price"] <= 0) | df["Description"].isna()
    sales = df[~ret & ~bad_price].copy()
    returns = df[ret & (df["Price"] > 0)].copy()
    log.append(dict(step="Returns", rows_removed=int(ret.sum()),
                    action="Cancellations and Quantity <= 0 moved to a separate returns table",
                    reason="Returns are analysed separately, not netted blindly into demand"))
    log.append(dict(step="Invalid price / description", rows_removed=int((bad_price & ~ret).sum()),
                    action="Excluded rows with Price <= 0 or no description from revenue",
                    reason="Adjustments and non-product lines are not sales"))
    log.append(dict(step="Customer ID", rows_removed=0,
                    action=f"{n_cust_missing:,} lines without Customer ID kept for revenue, excluded from RFM",
                    reason="Guest checkouts still count as revenue"))
    sales = sales.rename(columns={"Invoice": "order_id", "StockCode": "product_id", "Description": "product_name",
                                  "Quantity": "quantity", "Price": "unit_price", "Customer ID": "customer_id",
                                  "Country": "country"})
    sales["order_date"] = sales["InvoiceDate"]
    sales["sales"] = sales["value"]
    sales["day"] = sales["order_date"].dt.normalize()
    sales["customer_id"] = sales["customer_id"].astype("float").astype("Int64")
    returns["day"] = returns["InvoiceDate"].dt.normalize()
    checks = [
        dict(name="Missing Customer ID", count=n_cust_missing, detail=f"{n_cust_missing / len(df):.1%} of lines - guest checkouts", level="warn"),
        dict(name="Missing description", count=n_desc_missing, detail="Excluded from revenue", level="warn"),
        dict(name="Overlapping rows between sheets", count=overlap, detail="Removed before analysis", level="warn" if overlap else "ok"),
        dict(name="Exact duplicate rows (after overlap removal)", count=n_dups, detail="Kept: repeated scans of the same item are legitimate", level="info"),
        dict(name="Cancellations (Invoice starts with C)", count=int(df["is_cancel"].sum()), detail="Analysed as returns", level="info"),
        dict(name="Quantity <= 0", count=int((df["Quantity"] <= 0).sum()), detail="Returns and adjustments", level="info"),
        dict(name="Price <= 0", count=int((df["Price"] <= 0).sum()), detail="Excluded from revenue", level="warn"),
    ]
    report = dict(rows_raw=int(n_raw), rows_clean=int(len(sales)), columns=len(COLS),
                  date_min=str(df["InvoiceDate"].min().date()), date_max=str(df["InvoiceDate"].max().date()),
                  missing_by_column={c: int(v) for c, v in df[COLS].isna().sum().items() if v > 0},
                  checks=checks, cleaning_log=log, dictionary=DICT, n_orders=int(sales["order_id"].nunique()),
                  n_customers=int(sales["customer_id"].nunique()), n_products=int(sales["product_id"].nunique()))
    return sales, returns, report


class OnlineRetail(BaseData):
    id = "retail2"
    name = "Online Retail II"
    kind = "revenue"
    caps = dict(profit=False, discount=False, categories=False, truth=True, forecast=True, segments=True, anomalies=True, lab=False)

    def __init__(self, path):
        super().__init__()
        frames = read_any(path)
        errs = validate(frames)
        if errs:
            raise ValueError("; ".join(errs))
        self.df, self.returns, self.report = clean(frames)
        self.source = str(path)
        d = self.df
        self.last_day = d["day"].max()
        self.month_idx = pd.date_range(d["day"].min().to_period("M").to_timestamp(),
                                       (self.last_day.to_period("M").to_timestamp() - pd.DateOffset(months=1))
                                       if self.last_day.day < self.last_day.days_in_month else self.last_day.to_period("M").to_timestamp(),
                                       freq="MS")
        self.days = pd.date_range(d["day"].min(), self.last_day, freq="D")
        self.n_train = int((self.days <= pd.Timestamp(config.R2_TRAIN_END)).sum())
        self.daily = d.groupby("day")["sales"].sum().reindex(self.days, fill_value=0.0)

    def meta(self):
        d = self.df
        return dict(id=self.id, name=self.name, kind=self.kind, caps=self.caps, options=dict(),
                    rows=int(len(d)), date_min=str(d["day"].min().date()), date_max=str(self.last_day.date()),
                    train_end=config.R2_TRAIN_END, source="UCI Machine Learning Repository, CC BY 4.0 (Chen, 2012)",
                    months=[x.strftime("%Y-%m") for x in self.month_idx], targets=["Daily revenue"], currency="£")

    def quality(self):
        return self.report

    def overview(self, **_):
        d, idx = self.df, self.month_idx
        rev = I.monthly_sum(d, "sales", idx)
        ex, _b = I.bulk_excess_by_month(d, idx)
        s = I.seasonal_index(rev - ex)
        adj = rev / np.array([s[m - 1] for m in idx.month])
        ret = self.returns.set_index("day")["value"].abs().resample("MS").sum().reindex(idx, fill_value=0.0)
        top_c = d.groupby("country")["sales"].sum().sort_values(ascending=False).head(10)
        top_p = d.groupby(["product_id"]).agg(name=("product_name", "first"), sales=("sales", "sum")).sort_values("sales", ascending=False).head(10)
        kpis = dict(sales=float(d["sales"].sum()), orders=int(d["order_id"].nunique()),
                    customers=int(d["customer_id"].nunique()), countries=int(d["country"].nunique()),
                    products=int(d["product_id"].nunique()), avg_order=float(d.groupby("order_id")["sales"].sum().mean()),
                    returns_value=float(self.returns["value"].abs().sum()),
                    returns_share=float(self.returns["value"].abs().sum() / d["sales"].sum()),
                    guest_share=float(d["customer_id"].isna().mean()))
        return dict(kpis=kpis, monthly=[dict(m=idx[i].strftime("%Y-%m"), sales=float(rev.values[i]), profit=None,
                                              adjusted=float(adj.values[i]), returns=float(ret.values[i])) for i in range(len(idx))],
                    countries=[dict(name=k, sales=float(v)) for k, v in top_c.items()],
                    products=[dict(name=str(r.name)[:40], sales=float(r.sales)) for r in top_p.itertuples()],
                    seasonal_index=[float(v) for v in s], note=f"Months shown: {idx[0].strftime('%b %Y')} - {idx[-1].strftime('%b %Y')} (the last, incomplete month is left out)")

    def truth(self, end=None, window=3, basis="prev", **_):
        return I.truth_meter(self.df, self.month_idx, end or None, window, basis)

    def forecast(self, target="Daily revenue"):
        def run():
            p = forecast_payload(self.daily, self.n_train, 7, 7, 28, CFGS_DAILY, 28, "D")
            p["target"] = target
            for e in p["errors"]:
                dt = pd.Timestamp(e["date"])
                notes = []
                if dt.month in (11, 12):
                    notes.append("Holiday season")
                if dt.dayofweek == 5:
                    notes.append("Saturday (shop closed)")
                e["notes"] = notes
            # collapse to weekly view for readability
            te = pd.DataFrame(dict(date=pd.to_datetime(p["test"]["dates"]), actual=p["test"]["actual"],
                                   **{k: v for k, v in p["test"]["preds"].items()}))
            wk = te.set_index("date").resample("W-SUN").sum().reset_index()
            p["weekly"] = dict(dates=[x.strftime("%Y-%m-%d") for x in wk["date"]], actual=wk["actual"].tolist(),
                               preds={k: wk[k].tolist() for k in p["test"]["preds"]})
            return p
        return self.cached(("forecast", target), run)

    def forecast_summary(self):
        p = self.forecast()
        mt = {r["key"]: r for r in p["metrics"]}
        return [dict(target="Daily revenue", best=p["best"], best_name=F.MODEL_NAMES[p["best"]], mae_snaive=mt["snaive"]["mae"],
                     mae_best=mt[p["best"]]["mae"], rmse_best=mt[p["best"]]["rmse"], improvement=mt[p["best"]]["vs_baseline"],
                     mean_sales=float(np.mean(p["test"]["actual"])), error_share=None)]

    def segments(self, kind="customers"):
        def run():
            d = self.df[self.df["customer_id"].notna()].copy()
            d["customer_id"] = d["customer_id"].astype("int64")
            return S.customer_segments(d, config.R2_TRAIN_END, use_margin=False)
        return self.cached(("seg", "customers"), run)

    def anomalies(self, contamination=0.01):
        def run():
            pa = A.period_anomalies(self.daily, "day", 3.5)
            months = []
            for ts, r in pa.iterrows():
                if not r["flag"]:
                    continue
                cause = "Shop closed / no sales" if r["actual"] <= 0 else ("Unusually high revenue" if r["z"] > 0 else "Unusually low revenue")
                if r["actual"] <= 0 and (ts.month == 12 and ts.day >= 23 or ts.month == 1 and ts.day <= 3):
                    cause = "Christmas shutdown"
                months.append(dict(month=ts.strftime("%Y-%m-%d"), actual=float(r["actual"]), expected=float(r["expected"]),
                                   z=float(r["z"]), flag=True, avg_discount=0.0, bulk_excess=0.0, cause=cause))
            months.sort(key=lambda r: -abs(r["z"]))
            o = self.df.groupby("order_id").agg(date=("order_date", "min"), value=("sales", "sum"), items=("quantity", "sum"),
                                                lines=("product_id", "count"), customer_id=("customer_id", "first"),
                                                country=("country", "first"))
            X = np.column_stack([np.log1p(o["value"]), np.log1p(o["items"]), np.log1p(o["lines"]), np.log1p(o["value"] / o["items"].clip(lower=1))])
            from sklearn.ensemble import IsolationForest
            iso = IsolationForest(n_estimators=200, contamination=contamination, random_state=config.SEED).fit(X)
            o["score"] = -iso.score_samples(X)
            fl = o[iso.predict(X) == -1].copy()
            p99 = o["value"].quantile(0.99)
            def cause(r):
                if r.value >= p99:
                    return "Bulk / large order"
                if r.items >= o["items"].quantile(0.99):
                    return "Very many units"
                if r.value / max(r.items, 1) <= o["value"].quantile(0.01) / max(o["items"].median(), 1):
                    return "Very low unit value"
                return "Unusual combination"
            fl["cause"] = [cause(r) for r in fl.itertuples()]
            top = fl.sort_values("score", ascending=False).head(40)
            lines = [dict(order_id=str(i), date=r["date"].strftime("%Y-%m-%d"),
                          customer_id=("guest" if pd.isna(r["customer_id"]) else int(r["customer_id"])),
                          sub_category=r["country"], region=r["country"], sales=float(r["value"]), quantity=int(r["items"]),
                          discount=0.0, profit=None, score=float(r["score"]), cause=r["cause"], causes=[r["cause"]])
                     for i, r in top.iterrows()]
            counts = fl["cause"].value_counts()
            return dict(months=months, lines=lines, n_flagged=int(len(fl)), contamination=contamination,
                        cause_counts=[dict(cause=k, n=int(v)) for k, v in counts.items()],
                        flagged_loss=None, flagged_sales=float(fl["value"].sum()), sub_counts=[], granularity="day")
        return self.cached(("anom", contamination), run)

    def actions(self):
        def run():
            recs = []
            fc = self.forecast()
            ov = self.overview()
            s = np.array(ov["seasonal_index"])
            mn = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
            top = np.argsort(s)[::-1][:2]
            recs.append(dict(priority="High", area="Planning", title=f"Plan stock and staffing around {mn[top[0]]} and {mn[top[1]]}",
                             action="Order stock early for the seasonal peak.",
                             evidence=[f"Seasonal index {mn[top[0]]} {s[top[0]]:.2f}x and {mn[top[1]]} {s[top[1]]:.2f}x an average month",
                                       "Only two years of history: the index rests on one observation per month"],
                             confidence="Low", caveat="Two years cannot separate a stable seasonal pattern from a one-off year."))
            best = [r for r in fc["metrics"] if r["key"] == fc["best"]][0]
            recs.append(dict(priority="Medium", area="Forecast quality", title="Use the weekly pattern, distrust the long horizon",
                             action="Use the daily forecast for the next 1-2 weeks only.",
                             evidence=[f"Best model on the held-out Aug-Dec 2011 period: {F.MODEL_NAMES[fc['best']]} (MAE {best['mae']:,.0f} per day, {best['vs_baseline']:+.1%} vs seasonal-naive)",
                                       "The Nov-Dec peak is the biggest source of error (no annual seasonality can be learned from 12 months)"],
                             confidence="Medium", caveat="Daily revenue is noisy; shutdown days are zero."))
            k = ov["kpis"]
            recs.append(dict(priority="Medium", area="Returns", title="Track returns as their own KPI",
                             action="Report returns separately from sales and look at the top returned products.",
                             evidence=[f"Returns equal {k['returns_share']:.1%} of sales value ({k['returns_value']:,.0f})"],
                             confidence="High", caveat="Returns can refer to earlier invoices."))
            cs = self.segments()
            lap = [c for c in cs["clusters"] if c["name"] == "Lapsed"]
            if lap:
                c = lap[0]
                recs.append(dict(priority="Medium", area="Customers", title="Re-activate lapsed customers",
                                 action="Run a win-back campaign for this segment.",
                                 evidence=[f"{c['n']} customers, average recency {c['recency']:.0f} days; {c['active_after']:.0%} bought again after the cut-off"],
                                 confidence="Medium", caveat="Customer ID is missing for guest checkouts."))
            recs.append(dict(priority="Low", area="Data", title="Capture Customer ID at checkout",
                             action="Customer-level analysis covers only identified customers.",
                             evidence=[f"{k['guest_share']:.1%} of lines have no Customer ID"], confidence="High", caveat=""))
            return recs
        return self.cached("actions", run)

    def lab(self):
        return {}

    def profit(self, *a, **k):
        raise ValueError("Online Retail II has no profit data")

    def discount(self, *a, **k):
        raise ValueError("Online Retail II has no discount data")
