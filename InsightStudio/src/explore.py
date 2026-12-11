"""Extra sections: leaderboard, order explorer and a what-if discount simulator (Superstore)."""
from __future__ import annotations
import pandas as pd

LEADER_KEYS = {"product": "product_name", "customer": "customer_id", "state": "state", "city": "city"}
ORDER_COLS = ["order_id", "order_date", "customer_id", "state", "category", "sub_category",
              "product_name", "sales", "quantity", "discount", "profit"]


def leaderboard(df: pd.DataFrame, by: str = "product", metric: str = "sales", n: int = 10) -> dict:
    key = LEADER_KEYS[by]
    g = df.groupby(key).agg(sales=("sales", "sum"), profit=("profit", "sum"),
                            orders=("order_id", "nunique"), units=("quantity", "sum")).reset_index()
    g = g.rename(columns={key: "name"}).sort_values(metric, ascending=False)
    return dict(by=by, metric=metric, total=int(len(g)),
                top=g.head(n).to_dict("records"),
                bottom=g.tail(n).iloc[::-1].to_dict("records"))


def filter_orders(df: pd.DataFrame, q: str = "", year: int | None = None, loss_only: bool = False) -> pd.DataFrame:
    d = df
    if year:
        d = d[d["order_date"].dt.year == year]
    if loss_only:
        d = d[d["profit"] < 0]
    q = (q or "").strip()
    if q:
        hit = pd.Series(False, index=d.index)
        for c in ("order_id", "customer_id", "product_name", "sub_category", "state", "city"):
            hit |= d[c].astype(str).str.contains(q, case=False, regex=False)
        d = d[hit]
    d = d.sort_values("order_date", ascending=False)[ORDER_COLS].copy()
    d["order_date"] = d["order_date"].dt.strftime("%Y-%m-%d")
    return d


def what_if(df: pd.DataFrame, cap: float = 0.2, retention: float = 0.7) -> dict:
    """Reprice lines discounted above `cap` at `cap`; only `retention` of them still sell.

    A scenario built on stated assumptions (same unit cost, same quantity per kept line), not a forecast.
    """
    above = df["discount"] > cap + 1e-9
    a = df[above]
    cost = a["sales"] - a["profit"]
    new_sales = a["sales"] / (1 - a["discount"]).clip(lower=0.01) * (1 - cap)
    sales_after = df.loc[~above, "sales"].sum() + retention * new_sales.sum()
    profit_after = df.loc[~above, "profit"].sum() + retention * (new_sales - cost).sum()
    return dict(cap=cap, retention=retention, lines_affected=int(above.sum()),
                sales_before=float(df["sales"].sum()), sales_after=float(sales_after),
                profit_before=float(df["profit"].sum()), profit_after=float(profit_after))


def customer_search(df: pd.DataFrame, q: str = "") -> list:
    g = df.groupby("customer_id").agg(sales=("sales", "sum"), orders=("order_id", "nunique"), state=("state", "last")).reset_index()
    q = (q or "").strip()
    if q:
        g = g[g["customer_id"].str.contains(q, case=False, regex=False)]
    return g.sort_values("sales", ascending=False).head(8).to_dict("records")


def customer_profile(df: pd.DataFrame, cid: str) -> dict | None:
    d = df[df["customer_id"] == cid]
    if d.empty:
        return None
    last = d["order_date"].max()
    monthly = d.groupby(d["order_date"].dt.to_period("M").astype(str))["sales"].sum()
    prods = d.groupby("product_name").agg(sales=("sales", "sum"), profit=("profit", "sum"), qty=("quantity", "sum")).reset_index()
    cats = d.groupby("category")["sales"].sum()
    recent = d.sort_values("order_date", ascending=False)[["order_date", "order_id", "product_name", "sales", "discount", "profit"]].head(12).copy()
    recent["order_date"] = recent["order_date"].dt.strftime("%Y-%m-%d")
    return dict(id=cid, segment=str(d["segment"].iloc[0]), state=str(d["state"].iloc[-1]), city=str(d["city"].iloc[-1]),
                orders=int(d["order_id"].nunique()), sales=float(d["sales"].sum()), profit=float(d["profit"].sum()),
                avg_discount=float(d["discount"].mean()), first=str(d["order_date"].min().date()), last=str(last.date()),
                days_since=int((df["order_date"].max() - last).days),
                monthly=[dict(m=k, sales=float(v)) for k, v in monthly.items()],
                products=prods.sort_values("sales", ascending=False).head(6).to_dict("records"),
                categories=[dict(name=k, sales=float(v)) for k, v in cats.items()], recent=recent.to_dict("records"))


def year_compare(df: pd.DataFrame, y1: int, y2: int) -> dict:
    def kp(y):
        d = df[df["order_date"].dt.year == y]
        return dict(sales=float(d["sales"].sum()), profit=float(d["profit"].sum()), orders=int(d["order_id"].nunique()),
                    customers=int(d["customer_id"].nunique()), avg_discount=float(d["discount"].mean()) if len(d) else 0.0)

    def by(col):
        a = df[df["order_date"].dt.year.isin([y1, y2])].pivot_table(index=col, columns=df["order_date"].dt.year, values=["sales", "profit"], aggfunc="sum", fill_value=0)
        out = []
        for k in a.index:
            out.append(dict(name=str(k), sales1=float(a["sales"].get(y1, pd.Series(0, a.index))[k]), sales2=float(a["sales"].get(y2, pd.Series(0, a.index))[k]),
                            profit1=float(a["profit"].get(y1, pd.Series(0, a.index))[k]), profit2=float(a["profit"].get(y2, pd.Series(0, a.index))[k])))
        return sorted(out, key=lambda r: -r["sales2"])
    return dict(y1=y1, y2=y2, k1=kp(y1), k2=kp(y2), category=by("category"), region=by("region"))
