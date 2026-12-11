"""K-Means segmentation of customers (RFM + margin) and products.

Leakage control: scaler and K-Means are fitted on data up to the cut-off date only; the segments are
then validated on what happened AFTER the cut-off (the held-out year)."""
from __future__ import annotations
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import silhouette_score, adjusted_rand_score, davies_bouldin_score
from sklearn.preprocessing import StandardScaler

SEED = 42


def rfm_table(df: pd.DataFrame, asof: pd.Timestamp, id_col="customer_id", order_col="order_id",
              value_col="sales", profit_col=None) -> pd.DataFrame:
    g = df.groupby(id_col)
    t = pd.DataFrame({
        "recency": (asof - g["order_date"].max()).dt.days,
        "frequency": g[order_col].nunique(),
        "monetary": g[value_col].sum(),
    })
    if profit_col:
        t["profit"] = g[profit_col].sum()
        t["margin"] = (t["profit"] / t["monetary"]).clip(-1, 0.6)
    return t


def _choose_k(X, kmin=3, kmax=6, seed=SEED):
    rows = []
    for k in range(2, 9):
        km = KMeans(n_clusters=k, n_init=20, random_state=seed).fit(X)
        rows.append(dict(k=k, silhouette=float(silhouette_score(X, km.labels_)), inertia=float(km.inertia_),
                         davies_bouldin=float(davies_bouldin_score(X, km.labels_))))
    cand = [r for r in rows if kmin <= r["k"] <= kmax]
    best = max(cand, key=lambda r: r["silhouette"])["k"]
    return best, rows


def _name_clusters(prof: pd.DataFrame, kind: str) -> dict:
    """Give each cluster a business name from its centroid (rules are explicit and deterministic)."""
    names, left = {}, set(prof.index)

    def take(label, idx):
        if idx in left:
            names[idx] = label
            left.discard(idx)

    if kind == "customers":
        if "margin" in prof and (prof["margin"] < 0).any():
            take("Loss-makers", prof["margin"].idxmin())
        if left:
            take("Champions", (prof.loc[list(left), "monetary"].rank() + prof.loc[list(left), "frequency"].rank()
                               - prof.loc[list(left), "recency"].rank()).idxmax())
        if left:
            take("Lapsed", prof.loc[list(left), "recency"].idxmax())
        if left:
            take("Occasional", prof.loc[list(left), "monetary"].idxmin())
    else:
        if (prof["margin"] < 0).any():
            take("Margin drains", prof["margin"].idxmin())
        if left:
            take("Stars", prof.loc[list(left), "sales"].idxmax())
        if left:
            i = prof.loc[list(left), "avg_discount"].idxmax()
            if prof.loc[i, "avg_discount"] >= 0.25:
                take("Discount-heavy", i)
        if left:
            take("Long tail", prof.loc[list(left), "sales"].idxmin())
    for i in sorted(left):
        names[i] = "Core"
    # make duplicates unique
    seen = {}
    for i in sorted(names):
        n = names[i]
        seen[n] = seen.get(n, 0) + 1
        if seen[n] > 1:
            names[i] = f"{n} {seen[n]}"
    return names


def _fit_cluster(feat: pd.DataFrame, cols, seed=SEED):
    sc = StandardScaler().fit(feat[cols])
    X = sc.transform(feat[cols])
    k, ksweep = _choose_k(X, seed=seed)
    km = KMeans(n_clusters=k, n_init=20, random_state=seed).fit(X)
    aris = []
    for s in range(10):
        lab = KMeans(n_clusters=k, n_init=10, random_state=s).fit(X).labels_
        aris.append(float(adjusted_rand_score(km.labels_, lab)))
    pca = PCA(n_components=2, random_state=seed).fit(X)
    xy = pca.transform(X)
    return dict(sc=sc, X=X, k=k, ksweep=ksweep, km=km, ari=aris, xy=xy,
                evr=[float(v) for v in pca.explained_variance_ratio_])


def customer_segments(df: pd.DataFrame, train_end: str, seed=SEED, use_margin=True):
    cut = pd.Timestamp(train_end)
    tr = df[df["order_date"] <= cut]
    te = df[df["order_date"] > cut]
    f = rfm_table(tr, cut + pd.Timedelta(days=1), profit_col="profit" if use_margin else None)
    if not use_margin:
        f["profit"], f["margin"] = 0.0, 0.0
        te = te.assign(profit=0.0)
    feat = pd.DataFrame({"r": np.log1p(f["recency"]), "f": np.log1p(f["frequency"]),
                         "m": np.log(f["monetary"].clip(lower=1)), "margin": f["margin"]}, index=f.index)
    cols = ["r", "f", "m", "margin"] if use_margin else ["r", "f", "m"]
    fit = _fit_cluster(feat, cols, seed)
    f["cluster"] = fit["km"].labels_
    prof = f.groupby("cluster").agg(n=("monetary", "size"), recency=("recency", "mean"), frequency=("frequency", "mean"),
                                    monetary=("monetary", "mean"), margin=("margin", "mean"),
                                    sales=("monetary", "sum"), profit=("profit", "sum"))
    # use pooled margin for naming/reporting
    prof["margin"] = prof["profit"] / prof["sales"] if use_margin else 0.0
    names = _name_clusters(prof, "customers")
    prof["name"] = prof.index.map(names)
    # validation on the held-out year
    te_c = te.groupby("customer_id").agg(sales=("sales", "sum"), profit=("profit", "sum"))
    f = f.join(te_c.rename(columns={"sales": "sales_after", "profit": "profit_after"}))
    f["active_after"] = f["sales_after"].notna()
    val = f.groupby("cluster").agg(active=("active_after", "mean"), sales_after=("sales_after", "sum"),
                                   profit_after=("profit_after", "sum"), n=("monetary", "size"))
    val["sales_per_customer"] = val["sales_after"] / val["n"]
    clusters = []
    for c in prof.index:
        clusters.append(dict(id=int(c), name=names[c], n=int(prof.loc[c, "n"]),
                             recency=float(prof.loc[c, "recency"]), frequency=float(prof.loc[c, "frequency"]),
                             monetary=float(prof.loc[c, "monetary"]), margin=float(prof.loc[c, "margin"]),
                             share_sales=float(prof.loc[c, "sales"] / prof["sales"].sum()),
                             profit=float(prof.loc[c, "profit"]),
                             active_after=float(val.loc[c, "active"]),
                             sales_after=float(val.loc[c, "sales_after"]),
                             profit_after=float(val.loc[c, "profit_after"]),
                             sales_per_customer_after=float(val.loc[c, "sales_per_customer"])))
    pts = [dict(x=float(a), y=float(b), c=int(c)) for (a, b), c in zip(fit["xy"], f["cluster"])]
    return dict(kind="customers", k=fit["k"], ksweep=fit["ksweep"], clusters=clusters, points=pts,
                ari=fit["ari"], explained=fit["evr"], n=int(len(f)), cutoff=train_end,
                features=("log(recency), log(frequency), log(monetary), profit margin (RFM + margin)" if use_margin else "log(recency), log(frequency), log(monetary) (RFM)"),
                silhouette=[r for r in fit["ksweep"] if r["k"] == fit["k"]][0]["silhouette"])


def product_segments(df: pd.DataFrame, train_end: str, seed=SEED, min_lines=3):
    cut = pd.Timestamp(train_end)
    tr = df[df["order_date"] <= cut]
    te = df[df["order_date"] > cut]
    g = tr.groupby("product_id")
    p = pd.DataFrame({"lines": g.size(), "sales": g["sales"].sum(), "profit": g["profit"].sum(),
                      "avg_discount": g["discount"].mean()})
    n_sparse = int((p["lines"] < min_lines).sum())
    p = p[p["lines"] >= min_lines].copy()
    p["margin"] = (p["profit"] / p["sales"]).clip(-1, 0.6)
    feat = pd.DataFrame({"s": np.log(p["sales"].clip(lower=1)), "margin": p["margin"],
                         "d": p["avg_discount"], "l": np.log1p(p["lines"])}, index=p.index)
    fit = _fit_cluster(feat, ["s", "margin", "d", "l"], seed)
    p["cluster"] = fit["km"].labels_
    prof = p.groupby("cluster").agg(n=("sales", "size"), sales=("sales", "sum"), profit=("profit", "sum"),
                                    avg_discount=("avg_discount", "mean"), lines=("lines", "mean"))
    prof["margin"] = prof["profit"] / prof["sales"]
    names = _name_clusters(prof, "products")
    te_p = te.groupby("product_id").agg(sales=("sales", "sum"), profit=("profit", "sum"))
    p = p.join(te_p.rename(columns={"sales": "sales_after", "profit": "profit_after"}))
    val = p.groupby("cluster").agg(sales_after=("sales_after", "sum"), profit_after=("profit_after", "sum"),
                                   active=("sales_after", lambda s: s.notna().mean()))
    clusters = []
    for c in prof.index:
        clusters.append(dict(id=int(c), name=names[c], n=int(prof.loc[c, "n"]), sales=float(prof.loc[c, "sales"]),
                             profit=float(prof.loc[c, "profit"]), margin=float(prof.loc[c, "margin"]),
                             avg_discount=float(prof.loc[c, "avg_discount"]), lines=float(prof.loc[c, "lines"]),
                             share_sales=float(prof.loc[c, "sales"] / prof["sales"].sum()),
                             active_after=float(val.loc[c, "active"]),
                             sales_after=float(val.loc[c, "sales_after"]),
                             profit_after=float(val.loc[c, "profit_after"])))
    pts = [dict(x=float(a), y=float(b), c=int(c)) for (a, b), c in zip(fit["xy"], p["cluster"])]
    return dict(kind="products", k=fit["k"], ksweep=fit["ksweep"], clusters=clusters, points=pts, ari=fit["ari"],
                explained=fit["evr"], n=int(len(p)), cutoff=train_end, n_sparse=n_sparse,
                features="log(sales), profit margin, average discount, log(order lines)",
                silhouette=[r for r in fit["ksweep"] if r["k"] == fit["k"]][0]["silhouette"])
