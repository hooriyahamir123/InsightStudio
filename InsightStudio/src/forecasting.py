"""Forecasting: seasonal-naive and moving-average baselines, Holt-Winters ETS (own implementation,
because statsmodels is not required) and a recursive Ridge regression on lag features.

All evaluation is chronological: the model only ever sees data before the forecast origin.
"""
from __future__ import annotations
import numpy as np
from scipy.optimize import minimize
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler

MODEL_NAMES = {
    "snaive": "Seasonal-naive (baseline)",
    "ma": "Moving average (baseline)",
    "ets": "Holt-Winters ETS",
    "ridge": "Ridge on lag features",
}


def mae(a, p): return float(np.mean(np.abs(np.asarray(a) - np.asarray(p))))
def rmse(a, p): return float(np.sqrt(np.mean((np.asarray(a) - np.asarray(p)) ** 2)))


# ----------------------------------------------------------------- baselines
def snaive(y, H, m):
    y = np.asarray(y, float)
    out = []
    for i in range(H):
        out.append(y[len(y) - m + (i % m)] if len(y) >= m else y[-1])
    return np.array(out)


def moving_average(y, H, w):
    y = np.asarray(y, float)
    return np.repeat(y[-w:].mean(), H)


# ------------------------------------------------------------- Holt-Winters
def _hw_run(y, a, b, g, phi, m, season):
    n = len(y)
    l = y[:m].mean()
    tr = (y[m:2 * m].mean() - y[:m].mean()) / m if (phi > 0 and n >= 2 * m) else 0.0
    s = list(y[:m] - l) if season == "add" else list(y[:m] / max(l, 1e-9))
    sse = 0.0
    for t in range(n):
        st = s[t % m]
        base = l + phi * tr
        pred = base + st if season == "add" else base * st
        e = y[t] - pred
        if t >= m:
            sse += e * e
        if season == "add":
            ln = a * (y[t] - st) + (1 - a) * base
            s[t % m] = g * (y[t] - base) + (1 - g) * st
        else:
            ln = a * (y[t] / (st if abs(st) > 1e-9 else 1e-9)) + (1 - a) * base
            s[t % m] = g * (y[t] / (base if abs(base) > 1e-9 else 1e-9)) + (1 - g) * st
        tr = b * (ln - l) + (1 - b) * phi * tr
        l = ln
    return sse, l, tr, s


def _hw_fit(y, m, season, damped):
    y = np.asarray(y, float)
    if damped:
        f = lambda p: _hw_run(y, p[0], p[1], p[2], p[3], m, season)[0]
        bounds = [(0.01, 0.99), (0.01, 0.99), (0.01, 0.99), (0.80, 0.98)]
        starts = [(0.3, 0.1, 0.1, 0.9), (0.6, 0.2, 0.3, 0.95), (0.15, 0.05, 0.5, 0.85)]
    else:
        f = lambda p: _hw_run(y, p[0], 0.0, p[1], 0.0, m, season)[0]
        bounds = [(0.01, 0.99), (0.01, 0.99)]
        starts = [(0.3, 0.1), (0.6, 0.3), (0.15, 0.5)]
    best = None
    for x0 in starts:
        r = minimize(f, x0, bounds=bounds, method="L-BFGS-B")
        if best is None or r.fun < best.fun:
            best = r
    p = best.x
    return (p[0], p[1], p[2], p[3]) if damped else (p[0], 0.0, p[1], 0.0)


def hw_forecast(y, H, m, config=None):
    """Fit and forecast. config = (season, damped). Returns (forecast, config, params)."""
    y = np.asarray(y, float)
    if len(y) < 2 * m:
        return snaive(y, H, m), ("add", False), None
    season, damped = config
    a, b, g, phi = _hw_fit(y, m, season, damped)
    _, l, tr, s = _hw_run(y, a, b, g, phi, m, season)
    n = len(y)
    out = []
    for i in range(1, H + 1):
        phis = sum(phi ** j for j in range(1, i + 1)) if damped else 0.0
        base = l + phis * tr
        si = s[(n + i - 1) % m]
        out.append(base + si if season == "add" else base * si)
    return np.maximum(np.array(out), 0.0), config, dict(alpha=a, beta=b, gamma=g, phi=phi)


def _origins(n, h, k=3, step=3):
    return [n - h - step * i for i in range(k - 1, -1, -1)]


def hw_select(y, m, h_cv, configs, k=3, step=3):
    """Choose (season, damped) by rolling-origin validation INSIDE the training data."""
    y = np.asarray(y, float)
    best, best_err = configs[0], np.inf
    for cfg in configs:
        errs = []
        for o in _origins(len(y), h_cv, k, step):
            if o < 2 * m:
                continue
            fc, _, _ = hw_forecast(y[:o], h_cv, m, cfg)
            errs.append(mae(y[o:o + h_cv], fc))
        if errs and np.mean(errs) < best_err:
            best, best_err = cfg, float(np.mean(errs))
    return best


# ------------------------------------------------------------ Ridge (recursive)
class RidgeForecaster:
    """Ridge regression on lag, rolling-mean and calendar features; multi-step by recursion."""

    def __init__(self, m, alpha=1.0):
        self.m, self.alpha = m, alpha
        self.lags = [1, 12] if m == 12 else [7, 14]
        self.roll = 3 if m == 12 else 7
        self.start = max(self.lags)

    def _row(self, hist, t, month, dow, scale):
        f = [hist[t - L] for L in self.lags]
        f.append(float(np.mean(hist[t - self.roll:t])))
        f += [np.sin(2 * np.pi * month / 12), np.cos(2 * np.pi * month / 12), t / scale]
        if self.m == 7:
            f += [1.0 if dow == d else 0.0 for d in range(6)]
        return f

    def fit(self, y, month, dow):
        y = np.asarray(y, float)
        self.scale = float(len(y) + 60)
        X = [self._row(y, t, month[t], dow[t] if dow is not None else 0, self.scale) for t in range(self.start, len(y))]
        self.sc = StandardScaler().fit(X)
        self.model = Ridge(alpha=self.alpha).fit(self.sc.transform(X), y[self.start:])
        return self

    def predict(self, y, H, month, dow):
        hist = list(np.asarray(y, float))
        n0 = len(hist)
        out = []
        for i in range(H):
            t = n0 + i
            x = self._row(hist, t, month[i], dow[i] if dow is not None else 0, self.scale)
            p = float(self.model.predict(self.sc.transform([x]))[0])
            p = max(p, 0.0)
            hist.append(p)
            out.append(p)
        return np.array(out)


def ridge_forecast(y, H, m, month_hist, dow_hist, month_fut, dow_fut, alpha=None, h_cv=6, alphas=(0.01, 0.1, 1, 10, 100)):
    y = np.asarray(y, float)
    rf0 = RidgeForecaster(m)
    if len(y) < rf0.start + 8:
        return snaive(y, H, m), 1.0
    if alpha is None:
        best, best_err = alphas[0], np.inf
        for a in alphas:
            errs = []
            k = 3 if m == 12 else 2
            step = 3 if m == 12 else 28
            for o in _origins(len(y), h_cv, k, step):
                if o < rf0.start + 8:
                    continue
                rf = RidgeForecaster(m, a).fit(y[:o], month_hist[:o], None if dow_hist is None else dow_hist[:o])
                fc = rf.predict(y[:o], h_cv, month_hist[o:o + h_cv], None if dow_hist is None else dow_hist[o:o + h_cv])
                errs.append(mae(y[o:o + h_cv], fc))
            if errs and np.mean(errs) < best_err:
                best, best_err = a, float(np.mean(errs))
        alpha = best
    rf = RidgeForecaster(m, alpha).fit(y, month_hist, dow_hist)
    return rf.predict(y, H, month_fut, dow_fut), alpha


# ------------------------------------------------------------------ evaluation
def evaluate(y, dates, n_train, m, ma_window, h_cv, hw_configs, ridge_alphas=(0.01, 0.1, 1, 10, 100)):
    """Chronological hold-out evaluation of all four models. dates: DatetimeIndex aligned with y."""
    y = np.asarray(y, float)
    tr, te = y[:n_train], y[n_train:]
    H = len(te)
    month = dates.month.values
    dow = dates.dayofweek.values if m == 7 else None
    preds, info = {}, {}
    preds["snaive"] = snaive(tr, H, m)
    preds["ma"] = moving_average(tr, H, ma_window)
    cfg = hw_select(tr, m, h_cv, hw_configs, k=3 if m == 12 else 2, step=3 if m == 12 else 28)
    preds["ets"], _, par = hw_forecast(tr, H, m, cfg)
    info["ets"] = dict(season=cfg[0], damped=cfg[1], **(par or {}))
    preds["ridge"], alpha = ridge_forecast(tr, H, m, month[:n_train], None if dow is None else dow[:n_train],
                                           month[n_train:], None if dow is None else dow[n_train:],
                                           alphas=ridge_alphas, h_cv=h_cv)
    info["ridge"] = dict(alpha=alpha)
    rows = []
    base = mae(te, preds["snaive"])
    for k, p in preds.items():
        rows.append(dict(key=k, model=MODEL_NAMES[k], mae=mae(te, p), rmse=rmse(te, p),
                         vs_baseline=(1 - mae(te, p) / base) if base else 0.0))
    best = min(rows, key=lambda r: r["mae"])["key"]
    return dict(preds={k: v.tolist() for k, v in preds.items()}, metrics=rows, best=best, info=info,
                actual=te.tolist(), dates=[d.strftime("%Y-%m-%d") for d in dates[n_train:]])


def future_forecast(y, dates, m, H, best, info, future_dates, ma_window):
    """Refit the chosen model on ALL data and forecast beyond the last observation."""
    y = np.asarray(y, float)
    month_f = future_dates.month.values
    dow_f = future_dates.dayofweek.values if m == 7 else None
    if best == "snaive":
        return snaive(y, H, m)
    if best == "ma":
        return moving_average(y, H, ma_window)
    if best == "ets":
        cfg = (info["ets"]["season"], info["ets"]["damped"])
        return hw_forecast(y, H, m, cfg)[0]
    month_h = dates.month.values
    dow_h = dates.dayofweek.values if m == 7 else None
    return ridge_forecast(y, H, m, month_h, dow_h, month_f, dow_f, alpha=info["ridge"]["alpha"])[0]
