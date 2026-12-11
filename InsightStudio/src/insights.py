"""Descriptive analytics: overview, profitability, discount analysis, the Growth Truth Meter,
and evidence-backed recommendations. Nothing here is hard-coded: every number comes from the data."""
from __future__ import annotations
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

from .config import BULK_QUANTILE


# ------------------------------------------------------------------ filters
def apply_filters(df, category=None, region=None, segment=None):
    d = df
    if category and category != "All":
        d = d[d["category"] == category]
    if region and region != "All":
        d = d[d["region"] == region]
    if segment and segment != "All":
        d = d[d["segment"] == segment]
    return d


def month_index(df_all: pd.DataFrame) -> pd.DatetimeIndex:
    return pd.date_range(df_all["order_date"].min().to_period("M").to_timestamp(),
                         df_all["order_date"].max().to_period("M").to_timestamp(), freq="MS")


def monthly_sum(d: pd.DataFrame, col: str, idx: pd.DatetimeIndex) -> pd.Series:
    if len(d) == 0:
        return pd.Series(0.0, index=idx)
    return d.set_index("order_date")[col].resample("MS").sum().reindex(idx, fill_value=0.0)


# ----------------------------------------------------------- Growth Truth Meter
def bulk_excess_by_month(d: pd.DataFrame, idx, order_col="order_id", value_col="sales", q=BULK_QUANTILE) -> tuple[pd.Series, dict]:
    """One-off 'bulk' orders: the part of an order's value above the q-quantile of order values."""
    if len(d) == 0:
        return pd.Series(0.0, index=idx), dict(threshold=0.0, n_orders=0)
    o = d.groupby(order_col).agg(value=(value_col, "sum"), date=("order_date", "min"))
    thr = float(o["value"].quantile(q))
    big = o[o["value"] > thr].copy()
    big["excess"] = big["value"] - thr
    big["ym"] = big["date"].dt.to_period("M").dt.to_timestamp()
    ex = big.groupby("ym")["excess"].sum().reindex(idx, fill_value=0.0)
    return ex, dict(threshold=thr, n_orders=int(len(big)))


def seasonal_index(y: pd.Series) -> np.ndarray:
    """Calendar-month seasonal index (mean 1) from ratio-to-centred-moving-average."""
    v = y.values.astype(float)
    n = len(v)
    s = np.ones(12)
    if n < 24:
        return s
    w = np.r_[0.5, np.ones(11), 0.5] / 12.0
    ma = np.convolve(v, w, mode="valid")           # centred 2x12 MA; ma[i] centred at i+6
    ratios = {m: [] for m in range(1, 13)}
    for i, m_ in enumerate(ma):
        t = i + 6
        if m_ > 0:
            ratios[y.index[t].month].append(v[t] / m_)
    for m in range(1, 13):
        if ratios[m]:
            s[m - 1] = float(np.mean(ratios[m]))
    return s / s.mean()


def _verdict(g, one, sea, gen):
    if abs(g) < 0.01 and abs(gen) < 0.01:
        return "Flat", "neutral"
    if g > 0:
        if gen >= 0.6 * g:
            return "Real growth", "good"
        if gen <= 0:
            return ("Seasonal bump", "warn") if sea >= one else ("Spike-driven", "bad")
        top = max((sea, "Mostly seasonal"), (one, "Spike-driven"))
        return (top[1], "warn") if top[0] >= 0.5 * g else ("Mixed", "neutral")
    # g < 0
    if gen >= 0:
        return "Hidden growth", "good"
    if gen <= 0.6 * g:
        return "Real decline", "bad"
    if sea < 0 and abs(sea) >= 0.5 * abs(g):
        return "Seasonal dip", "neutral"
    if one < 0 and abs(one) >= 0.5 * abs(g):
        return "Base effect", "neutral"
    return "Mixed decline", "warn"


def truth_meter(d: pd.DataFrame, idx: pd.DatetimeIndex, end: str | None = None, window=3, basis="prev"):
    """Split the reported change between two windows into seasonality, one-off bulk orders and genuine
    growth. The split is sequential and exact: reported = one-off + seasonal + genuine (percentage points)."""
    y = monthly_sum(d, "sales", idx)
    ex, bulk = bulk_excess_by_month(d, idx)
    y1 = y - ex
    s = seasonal_index(y1)
    sidx = np.array([s[m - 1] for m in idx.month])
    y2 = y1 / sidx
    n = len(idx)
    e = n - 1 if not end else int(np.where(idx == pd.Timestamp(end))[0][0])
    N = int(window)
    cur = list(range(e - N + 1, e + 1))
    cmp_ = list(range(e - 2 * N + 1, e - N + 1)) if basis == "prev" else [i - 12 for i in cur]
    if min(cur + cmp_) < 0:
        return dict(error="Not enough history for this window - choose a later end month or a shorter window.")
    A, B = np.array(cur), np.array(cmp_)
    if y.values[B].sum() <= 0:
        return dict(error="The comparison window has no sales, so growth is undefined.")
    g = y.values[A].sum() / y.values[B].sum() - 1
    g1 = y1.values[A].sum() / y1.values[B].sum() - 1
    g2 = y2.values[A].sum() / y2.values[B].sum() - 1
    one, sea, gen = g - g1, g1 - g2, g2
    verdict, tone = _verdict(g, one, sea, gen)
    lab = lambda ii: f"{idx[ii[0]].strftime('%b %Y')} - {idx[ii[-1]].strftime('%b %Y')}" if len(ii) > 1 else idx[ii[0]].strftime("%b %Y")
    basis_txt = "the previous" if basis == "prev" else "the same months a year earlier"
    pts = lambda v: f"{v * 100:+.1f} pts"
    sentence = (f"Sales {'rose' if g >= 0 else 'fell'} {abs(g) * 100:.1f}% against {basis_txt} {N} month{'s' if N > 1 else ''}. "
                f"Seasonality accounts for {pts(sea)}, one-off bulk orders for {pts(one)}, "
                f"leaving {pts(gen)} of genuine change.")
    months = [dict(m=idx[i].strftime("%Y-%m"), sales=float(y.values[i]), adjusted=float(y2.values[i] * s.mean()),
                   oneoff=float(ex.values[i]), role=("current" if i in cur else "compare" if i in cmp_ else "")) for i in range(n)]
    return dict(reported=g, oneoff=one, seasonal=sea, genuine=gen, verdict=verdict, tone=tone, sentence=sentence,
                window=N, basis=basis, current=lab(cur), compare=lab(cmp_), end=idx[e].strftime("%Y-%m"),
                seasonal_index=[float(v) for v in s], bulk=bulk, months=months,
                short_history=bool(n < 36),
                valid_ends=[idx[i].strftime("%Y-%m") for i in range(n) if (i - 2 * N + 1 >= 0 if basis == "prev" else i - N + 1 - 12 >= 0)])


# ----------------------------------------------------------------- overview
def overview(d: pd.DataFrame, idx: pd.DatetimeIndex):
    sales, profit = monthly_sum(d, "sales", idx), monthly_sum(d, "profit", idx)
    ex, _ = bulk_excess_by_month(d, idx)
    s = seasonal_index(sales - ex)
    adj = (sales / np.array([s[m - 1] for m in idx.month]))
    last12 = d[d["order_date"] > idx[-1] - pd.DateOffset(months=11) - pd.Timedelta(days=1)]
    kpis = dict(sales=float(d["sales"].sum()), profit=float(d["profit"].sum()),
                margin=float(d["profit"].sum() / d["sales"].sum()) if len(d) else 0.0,
                orders=int(d["order_id"].nunique()), customers=int(d["customer_id"].nunique()),
                avg_discount=float(d["discount"].mean()) if len(d) else 0.0,
                loss_share=float((d["profit"] < 0).mean()) if len(d) else 0.0,
                avg_order=float(d.groupby("order_id")["sales"].sum().mean()) if len(d) else 0.0)
    yearly = d.groupby("year").agg(sales=("sales", "sum"), profit=("profit", "sum")).reset_index()
    heat = d.groupby(["category", "region"]).agg(sales=("sales", "sum"), profit=("profit", "sum")).reset_index()
    heat["margin"] = heat["profit"] / heat["sales"]
    sub = d.groupby("sub_category").agg(sales=("sales", "sum"), profit=("profit", "sum")).reset_index()
    sub["margin"] = sub["profit"] / sub["sales"]
    return dict(kpis=kpis, yearly=yearly.to_dict("records"),
                monthly=[dict(m=idx[i].strftime("%Y-%m"), sales=float(sales.values[i]), profit=float(profit.values[i]),
                              adjusted=float(adj.values[i])) for i in range(len(idx))],
                heat=heat.to_dict("records"), subcats=sub.sort_values("profit").to_dict("records"),
                seasonal_index=[float(v) for v in s])


# --------------------------------------------------------------- profitability
def profit_table(d: pd.DataFrame, by: str):
    g = d.groupby(by).agg(sales=("sales", "sum"), profit=("profit", "sum"), lines=("sales", "size"),
                          orders=("order_id", "nunique"), avg_discount=("discount", "mean"),
                          loss_share=("is_loss", "mean")).reset_index().rename(columns={by: "name"})
    g["margin"] = g["profit"] / g["sales"]
    return g.sort_values("profit", ascending=False).to_dict("records")


def product_watch(d: pd.DataFrame, first_test_date: pd.Timestamp, min_lines=3, top=10):
    g = d.groupby("product_id").agg(name=("product_name", "first"), sub_category=("sub_category", "first"),
                                    sales=("sales", "sum"), profit=("profit", "sum"), lines=("sales", "size"),
                                    avg_discount=("discount", "mean"), first=("order_date", "min"))
    sparse = g["lines"] < min_lines
    new = g["first"] >= first_test_date
    losers = g[(~sparse) & (g["profit"] < 0)].sort_values("profit").head(top).reset_index()
    return dict(
        n_products=int(len(g)), n_sparse=int(sparse.sum()), sparse_share=float(sparse.mean()),
        sparse_sales_share=float(g.loc[sparse, "sales"].sum() / g["sales"].sum()),
        n_new=int(new.sum()), new_sales_share=float(g.loc[new, "sales"].sum() / g["sales"].sum()),
        n_loss_products=int(((~sparse) & (g["profit"] < 0)).sum()),
        losers=[dict(product_id=r.product_id, name=r.name[:60], sub_category=r.sub_category, sales=float(r.sales),
                     profit=float(r.profit), lines=int(r.lines), avg_discount=float(r.avg_discount)) for r in losers.itertuples()])


# ------------------------------------------------------------ discount analysis
def _ceiling(sub: pd.DataFrame, min_lines=5):
    g = sub.groupby("discount").agg(lines=("profit", "size"), profit=("profit", "sum")).sort_index()
    g = g[g["lines"] >= min_lines]
    last = 0.0
    for lvl, r in g.iterrows():
        if r["profit"] < 0:
            return float(last)
        last = lvl
    return float(g.index.max()) if len(g) else 0.0


def discount_analysis(d: pd.DataFrame, cap: float = 0.30):
    lv = d.groupby("discount").agg(lines=("profit", "size"), sales=("sales", "sum"), profit=("profit", "sum"),
                                   loss_share=("is_loss", "mean"), avg_qty=("quantity", "mean"),
                                   avg_line_sales=("sales", "mean")).reset_index()
    lv["margin"] = lv["profit"] / lv["sales"]
    rho_q = spearmanr(d["discount"], d["quantity"])[0]
    rho_m = spearmanr(d["discount"], d["margin"])[0]
    dm = d.copy()
    for c in ("discount", "quantity", "margin"):
        dm[c + "_c"] = dm[c] - dm.groupby("sub_category")[c].transform("mean")
    rho_q_in = spearmanr(dm["discount_c"], dm["quantity_c"])[0]
    rho_m_in = spearmanr(dm["discount_c"], dm["margin_c"])[0]
    above = d[d["discount"] > cap + 1e-9]
    below = d[d["discount"] <= cap + 1e-9]
    cats = []
    for name, sub in d.groupby("sub_category"):
        hi = sub[sub["discount"] > 0.20]
        lo = sub[sub["discount"] <= 0.20]
        cats.append(dict(name=name, lines=int(len(sub)), profit=float(sub["profit"].sum()),
                         profit_low=float(lo["profit"].sum()), profit_high=float(hi["profit"].sum()),
                         lines_high=int(len(hi)), avg_discount=float(sub["discount"].mean()), ceiling=_ceiling(sub)))
    cats.sort(key=lambda r: r["profit"])
    return dict(levels=lv.to_dict("records"), cap=cap,
                spearman=dict(disc_qty=float(rho_q), disc_margin=float(rho_m),
                              disc_qty_within=float(rho_q_in), disc_margin_within=float(rho_m_in)),
                cap_impact=dict(lines_above=int(len(above)), share_lines=float(len(above) / max(1, len(d))),
                                sales_above=float(above["sales"].sum()), profit_above=float(above["profit"].sum()),
                                profit_below=float(below["profit"].sum()),
                                loss_above=float(above.loc[above["profit"] < 0, "profit"].sum()),
                                share_of_total_loss=float(above.loc[above["profit"] < 0, "profit"].sum() /
                                                          d.loc[d["profit"] < 0, "profit"].sum()) if (d["profit"] < 0).any() else 0.0),
                overall_ceiling=_ceiling(d), subcategories=cats)
