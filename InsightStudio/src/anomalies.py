"""Anomaly detection: (1) unusual periods via leave-one-out regression residuals,
(2) unusual order lines via Isolation Forest, each with a rule-based suggested cause."""
from __future__ import annotations
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

SEED = 42


def period_anomalies(y: pd.Series, kind="month", thr=2.5, log=True):
    """Trend + seasonal-dummy regression; leave-one-out residuals; robust z-score (median/MAD)."""
    v = y.values.astype(float)
    n = len(v)
    t = np.arange(n)
    cols = [np.ones(n), t / n]
    if kind == "month" and n >= 24:
        for mth in range(2, 13):
            cols.append((y.index.month == mth).astype(float))
    elif kind == "day":
        for d in range(1, 7):
            cols.append((y.index.dayofweek == d).astype(float))
        for mth in range(2, 13):
            cols.append((y.index.month == mth).astype(float))
    X = np.column_stack(cols)
    z_y = np.log1p(np.maximum(v, 0)) if log else v
    beta = np.linalg.pinv(X) @ z_y
    e = z_y - X @ beta
    hat = np.einsum("ij,jk,ik->i", X, np.linalg.pinv(X.T @ X), X)
    loo = e / np.clip(1 - hat, 1e-6, None)
    med = np.median(loo)
    mad = 1.4826 * np.median(np.abs(loo - med)) or 1e-9
    z = (loo - med) / mad
    exp = np.expm1(z_y - loo) if log else z_y - loo
    out = pd.DataFrame({"actual": v, "expected": np.maximum(exp, 0), "z": z}, index=y.index)
    out["flag"] = np.abs(out["z"]) >= thr
    return out


def line_features(d: pd.DataFrame) -> np.ndarray:
    return np.column_stack([
        np.log(d["sales"].clip(lower=0.01)), np.log1p(d["quantity"]), d["discount"],
        d["margin"].clip(-3, 1), np.log(d["unit_price"].clip(lower=0.01)),
    ])


def tag_causes(d: pd.DataFrame, ref: pd.DataFrame) -> pd.Series:
    p99s, p99q = ref["sales"].quantile(0.99), ref["quantity"].quantile(0.99)
    p1p, p99p = ref["profit"].quantile(0.01), ref["profit"].quantile(0.99)
    causes = []
    for r in d.itertuples():
        tags = []
        if r.discount >= 0.30 and r.profit < 0:
            tags.append("Heavy-discount loss")
        if r.profit <= p1p:
            tags.append("Very large loss")
        if r.sales >= p99s or r.quantity >= p99q:
            tags.append("Bulk / large order")
        if r.profit >= p99p:
            tags.append("Very high profit")
        causes.append(tags or ["Unusual combination"])
    return pd.Series(causes, index=d.index)


def line_anomalies(df: pd.DataFrame, contamination=0.02, seed=SEED, n_estimators=200):
    X = line_features(df)
    iso = IsolationForest(n_estimators=n_estimators, contamination=contamination, random_state=seed).fit(X)
    score = -iso.score_samples(X)           # higher = more unusual
    pred = iso.predict(X) == -1
    return score, pred


def jaccard(a: np.ndarray, b: np.ndarray) -> float:
    a, b = set(np.where(a)[0]), set(np.where(b)[0])
    return len(a & b) / max(1, len(a | b))
