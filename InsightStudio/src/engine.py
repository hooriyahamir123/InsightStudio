"""Dataset engines: they own the cleaned data and compute (and cache) every section the API serves."""
from __future__ import annotations
import threading
import time
import numpy as np
import pandas as pd

from . import config, quality, features, forecasting as F, segmentation as S, anomalies as A, insights as I
from .util import jsonable

CFGS_MONTHLY = [("add", False), ("add", True), ("mul", False), ("mul", True)]
CFGS_DAILY = [("add", False), ("add", True)]
SUCCESS_TARGET = 0.10          # criterion (i) of the proposal: >= 10% lower MAE than seasonal-naive


def forecast_payload(y: pd.Series, n_train: int, m: int, ma_window: int, h_cv: int, cfgs, H_future: int, freq: str):
    dates = y.index
    ev = F.evaluate(y.values, dates, n_train, m, ma_window, h_cv, cfgs)
    best = ev["best"]
    fut_dates = pd.date_range(dates[-1] + pd.tseries.frequencies.to_offset(freq), periods=H_future, freq=freq)
    fut = F.future_forecast(y.values, dates, m, H_future, best, ev["info"], fut_dates, ma_window)
    sigma = [r for r in ev["metrics"] if r["key"] == best][0]["rmse"]
    snaive_row = [r for r in ev["metrics"] if r["key"] == "snaive"][0]
    best_row = [r for r in ev["metrics"] if r["key"] == best][0]
    actual = np.array(ev["actual"])
    ae = np.abs(actual - np.array(ev["preds"][best]))
    tot = ae.sum() or 1.0
    errs = [dict(date=d, actual=float(a), pred=float(p), error=float(p - a), abs_error=float(abs(p - a)), share=float(abs(p - a) / tot))
            for d, a, p in zip(ev["dates"], actual, ev["preds"][best])]
    return dict(
        freq=freq, m=m, history=dict(dates=[d.strftime("%Y-%m-%d") for d in dates], values=[float(v) for v in y.values]),
        n_train=n_train, test=dict(dates=ev["dates"], actual=ev["actual"], preds=ev["preds"]),
        metrics=ev["metrics"], best=best, info=ev["info"], errors=errs,
        future=dict(dates=[d.strftime("%Y-%m-%d") for d in fut_dates], values=[float(v) for v in fut],
                    lo=[float(max(v - 1.28 * sigma, 0)) for v in fut], hi=[float(v + 1.28 * sigma) for v in fut]),
        criterion=dict(target=SUCCESS_TARGET, achieved=float(best_row["vs_baseline"]),
                       met=bool(best_row["vs_baseline"] >= SUCCESS_TARGET and best_row["rmse"] <= snaive_row["rmse"])),
    )


class BaseData:
    id = ""
    name = ""
    kind = "retail"
    caps = {}

    def __init__(self):
        self.cache = {}
        self._locks = {}
        self._guard = threading.Lock()

    def cached(self, key, fn):
        """Compute once per key; concurrent requests for the same key wait instead of recomputing."""
        if key in self.cache:
            return self.cache[key]
        with self._guard:
            lock = self._locks.setdefault(key, threading.Lock())
        with lock:
            if key not in self.cache:
                self.cache[key] = fn()
        return self.cache[key]


# ============================================================================ SUPERSTORE
class Superstore(BaseData):
    id = "superstore"
    name = "Sample Superstore"
    kind = "retail"
    caps = dict(profit=True, discount=True, categories=True, truth=True, forecast=True, segments=True, anomalies=True, lab=True)

    def __init__(self, path):
        super().__init__()
        raw = quality.read_csv_any(path)
        errs = quality.validate_schema(raw)
        if errs:
            raise ValueError("; ".join(errs))
        clean, self.report = quality.clean_superstore(raw)
        self.df = features.add_features(clean)
        self.idx = I.month_index(self.df)
        self.n_train = int((self.idx <= pd.Timestamp(config.SS_TRAIN_END)).sum())
        self.source = str(path)

    # --- helpers
    def filt(self, category=None, region=None, segment=None):
        return I.apply_filters(self.df, category, region, segment)

    def options(self):
        return dict(category=sorted(self.df["category"].unique()), region=sorted(self.df["region"].unique()),
                    segment=sorted(self.df["segment"].unique()))

    def meta(self):
        d = self.df
        return dict(id=self.id, name=self.name, kind=self.kind, caps=self.caps, options=self.options(),
                    rows=int(len(d)), date_min=str(d["order_date"].min().date()), date_max=str(d["order_date"].max().date()),
                    train_end=config.SS_TRAIN_END, source="Tableau Community sample data via Kaggle (Vivek Chowdhury); educational use",
                    months=[x.strftime("%Y-%m") for x in self.idx],
                    targets=["Total"] + [f"Category: {c}" for c in self.options()["category"]] + [f"Region: {r}" for r in self.options()["region"]],
                    currency="$")

    # --- simple sections
    def overview(self, category=None, region=None, segment=None):
        return I.overview(self.filt(category, region, segment), self.idx)

    def truth(self, category=None, region=None, segment=None, end=None, window=3, basis="prev"):
        return I.truth_meter(self.filt(category, region, segment), self.idx, end or None, window, basis)

    def profit(self, by="sub_category", category=None, region=None, segment=None):
        d = self.filt(category, region, segment)
        out = dict(rows=I.profit_table(d, by), by=by)
        out["watch"] = I.product_watch(d, pd.Timestamp(config.SS_TRAIN_END) + pd.Timedelta(days=1))
        return out

    def discount(self, cap=0.30, category=None, region=None, segment=None):
        return I.discount_analysis(self.filt(category, region, segment), float(cap))

    def quality(self):
        return self.report

    # --- forecasting
    def _target_series(self, target, clean=False):
        d = self.df
        if target.startswith("Category: "):
            d = d[d["category"] == target[10:]]
        elif target.startswith("Region: "):
            d = d[d["region"] == target[8:]]
        y = I.monthly_sum(d, "sales", self.idx)
        if clean:
            ex, _ = I.bulk_excess_by_month(d, self.idx)
            y = y - ex
        return y

    def forecast(self, target="Total"):
        def run():
            y = self._target_series(target)
            p = forecast_payload(y, self.n_train, 12, 3, 6, CFGS_MONTHLY, 6, "MS")
            p["target"] = target
            an = self.anomalies()["months"]
            flagged = {a["month"] for a in an if a["flag"]}
            ex, _ = I.bulk_excess_by_month(self.df, self.idx)
            for e in p["errors"]:
                mth = e["date"][:7]
                notes = []
                if int(mth[5:7]) in (11, 12):
                    notes.append("Holiday season")
                if mth in flagged:
                    notes.append("Flagged unusual month")
                if target == "Total" and float(ex.get(pd.Timestamp(mth + "-01"), 0)) > 0:
                    notes.append("Bulk orders")
                e["notes"] = notes
            return p
        return self.cached(("forecast", target), run)

    def forecast_summary(self):
        def run():
            rows = []
            for t in self.meta()["targets"]:
                p = self.forecast(t)
                mt = {r["key"]: r for r in p["metrics"]}
                rows.append(dict(target=t, best=p["best"], best_name=F.MODEL_NAMES[p["best"]],
                                 mae_snaive=mt["snaive"]["mae"], mae_best=mt[p["best"]]["mae"],
                                 rmse_best=mt[p["best"]]["rmse"], improvement=mt[p["best"]]["vs_baseline"],
                                 mean_sales=float(np.mean(p["test"]["actual"]))))
            tot = sum(r["mae_best"] for r in rows if r["target"] != "Total") or 1
            for r in rows:
                r["error_share"] = r["mae_best"] / tot if r["target"] != "Total" else None
            return rows
        return self.cached("fsum", run)

    # --- segments
    def segments(self, kind="customers"):
        def run():
            if kind == "products":
                return S.product_segments(self.df, config.SS_TRAIN_END)
            return S.customer_segments(self.df, config.SS_TRAIN_END)
        return self.cached(("seg", kind), run)

    # --- anomalies
    def anomalies(self, contamination=0.02):
        def run():
            y = I.monthly_sum(self.df, "sales", self.idx)
            pa = A.period_anomalies(y, "month", 2.5)
            ex, _ = I.bulk_excess_by_month(self.df, self.idx)
            months = []
            for ts, r in pa.iterrows():
                dm = self.df[self.df["ym"] == ts]
                months.append(dict(month=ts.strftime("%Y-%m"), actual=float(r["actual"]), expected=float(r["expected"]),
                                   z=float(r["z"]), flag=bool(r["flag"]),
                                   avg_discount=float(dm["discount"].mean()) if len(dm) else 0.0,
                                   bulk_excess=float(ex.get(ts, 0.0)),
                                   cause=("Unusually low sales" if r["z"] < 0 else "Unusually high sales") if r["flag"] else ""))
            score, pred = A.line_anomalies(self.df, contamination)
            d = self.df.assign(score=score, flag=pred)
            fl = d[d["flag"]].copy()
            fl["causes"] = A.tag_causes(fl, self.df)
            fl["primary"] = fl["causes"].map(lambda t: t[0])
            top = fl.sort_values("score", ascending=False).head(40)
            lines = [dict(order_id=r.order_id, date=r.order_date.strftime("%Y-%m-%d"), customer_id=r.customer_id,
                          sub_category=r.sub_category, region=r.region, sales=float(r.sales), quantity=int(r.quantity),
                          discount=float(r.discount), profit=float(r.profit), score=float(r.score),
                          cause=r.primary, causes=r.causes) for r in top.itertuples()]
            counts = fl["primary"].value_counts()
            return dict(months=months, lines=lines, n_flagged=int(len(fl)), contamination=contamination,
                        cause_counts=[dict(cause=k, n=int(v)) for k, v in counts.items()],
                        flagged_loss=float(fl["profit"].sum()), flagged_sales=float(fl["sales"].sum()),
                        sub_counts=[dict(name=k, n=int(v)) for k, v in fl["sub_category"].value_counts().head(8).items()])
        return self.cached(("anom", contamination), run)

    # --- robustness lab
    def lab(self):
        def run():
            out = {}
            y = self._target_series("Total")
            yc = self._target_series("Total", clean=True)
            nt = self.n_train

            def models(series, n_train, ma_w=3):
                ev = F.evaluate(series.values, series.index, n_train, 12, ma_w, 6, CFGS_MONTHLY)
                return {r["key"]: r["mae"] for r in ev["metrics"]}

            def row(label, maes):
                best = min(maes, key=maes.get)
                return dict(setting=label, **{k: float(v) for k, v in maes.items()}, winner=F.MODEL_NAMES[best], winner_key=best)

            base = models(y, nt, 3)
            exp1 = [row("Moving-average window = 2", models(y, nt, 2)), row("Moving-average window = 3 (default)", base),
                    row("Moving-average window = 6", models(y, nt, 6))]
            y24 = y.iloc[nt - 24:]
            exp2 = [row("Train on 36 months (default)", base), row("Train on last 24 months", models(y24, 24, 3))]
            exp3 = [row("With bulk orders (default)", base), row("Bulk-order excess removed", models(yc, nt, 3))]
            roll = []
            for o in (24, 30, 36):
                ev = F.evaluate(y.values[:o + 12], y.index[:o + 12], o, 12, 3, 6, CFGS_MONTHLY)
                roll.append({r["key"]: r["mae"] for r in ev["metrics"]})
            keys = list(roll[0])
            exp4 = [dict(model=F.MODEL_NAMES[k], mean=float(np.mean([r[k] for r in roll])), std=float(np.std([r[k] for r in roll])),
                         folds=[float(r[k]) for r in roll]) for k in keys]
            out["forecast"] = dict(ma=exp1, window=exp2, bulk=exp3, rolling=exp4,
                                   base_winner=F.MODEL_NAMES[min(base, key=base.get)],
                                   stable=bool(all(r["winner_key"] == min(base, key=base.get) for r in exp1 + exp2 + exp3)))
            # anomalies: contamination sweep
            base_flag = A.line_anomalies(self.df, 0.02)[1]
            sweep = []
            for c in (0.01, 0.02, 0.03, 0.05):
                pr = A.line_anomalies(self.df, c)[1]
                sweep.append(dict(contamination=c, flagged=int(pr.sum()), jaccard=float(A.jaccard(base_flag, pr)),
                                  loss_share=float((self.df.loc[pr, "profit"] < 0).mean())))
            out["anomaly"] = sweep
            seeds = []
            for s in range(5):
                pr = A.line_anomalies(self.df, 0.02, seed=s)[1]
                seeds.append(float(A.jaccard(base_flag, pr)))
            out["anomaly_seeds"] = dict(mean_jaccard=float(np.mean(seeds)), min_jaccard=float(np.min(seeds)))
            sc = self.segments("customers")
            out["kmeans"] = dict(k=sc["k"], sweep=sc["ksweep"], ari=sc["ari"], ari_min=float(min(sc["ari"])), silhouette=sc["silhouette"])
            caps = []
            for c in (0.2, 0.3, 0.4, 0.5):
                di = I.discount_analysis(self.df, c)["cap_impact"]
                caps.append(dict(cap=c, lines_above=di["lines_above"], profit_above=di["profit_above"],
                                 share_of_total_loss=di["share_of_total_loss"]))
            out["discount_caps"] = caps
            return out
        return self.cached("lab", run)

    # --- recommendations
    def actions(self):
        def run():
            recs = []
            d = self.df
            di = I.discount_analysis(d, 0.30)
            ci = di["cap_impact"]
            sp = di["spearman"]
            ceil = di["overall_ceiling"]
            recs.append(dict(
                priority="High", area="Discounts",
                title=f"Cap routine discounts at {ceil * 100:.0f}% unless approved",
                action=f"Require manager approval for discounts above {ceil * 100:.0f}%. Review the {ci['lines_above']:,} lines already sold above 30%.",
                evidence=[f"Lines with discount above 30%: {ci['lines_above']:,} ({ci['share_lines']:.1%} of lines) with total profit {ci['profit_above']:+,.0f}",
                          f"They hold {ci['share_of_total_loss']:.0%} of all losses made on loss-making lines",
                          f"Discount vs quantity per line: Spearman {sp['disc_qty']:+.2f} - deeper discounts do not sell more units",
                          f"Discount vs profit margin: Spearman {sp['disc_margin']:+.2f} (within sub-category {sp['disc_margin_within']:+.2f})"],
                confidence="High", caveat="Observational data: discounts are not randomised, so this shows association, not proof of cause."))
            neg = [c for c in di["subcategories"] if c["profit"] < 0]
            if neg:
                tot_loss = sum(c["profit"] for c in neg)
                recs.append(dict(
                    priority="High", area="Products",
                    title=f"Fix pricing in {', '.join(c['name'] for c in neg)}",
                    action="Re-price or stop discounting these sub-categories before pushing volume.",
                    evidence=[f"{c['name']}: profit {c['profit']:+,.0f}; lines above 20% discount earn {c['profit_high']:+,.0f}, the rest {c['profit_low']:+,.0f}" for c in neg] +
                             [f"Together they lose {abs(tot_loss):,.0f}"],
                    confidence="High" if min(c["lines"] for c in neg) >= 100 else "Medium",
                    caveat="Loss may also come from product cost, which is not in the data."))
            fc = self.forecast("Total")
            s = I.seasonal_index(I.monthly_sum(d, "sales", self.idx) - I.bulk_excess_by_month(d, self.idx)[0])
            top2 = np.argsort(s)[::-1][:2]
            mn = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
            recs.append(dict(
                priority="Medium", area="Planning",
                title=f"Prepare stock and staff for {mn[top2[0]]} and {mn[top2[1]]}",
                action="Build inventory and staffing plans around the seasonal peak instead of last month's sales.",
                evidence=[f"Seasonal index: {mn[top2[0]]} {s[top2[0]]:.2f}x and {mn[top2[1]]} {s[top2[1]]:.2f}x an average month",
                          f"Next 6 months forecast ({F.MODEL_NAMES[fc['best']]}): {fc['future']['values'][0]:,.0f} to {max(fc['future']['values']):,.0f} per month",
                          f"Forecast error on the 2017 hold-out: MAE {[r for r in fc['metrics'] if r['key'] == fc['best']][0]['mae']:,.0f} "
                          f"({fc['criterion']['achieved']:+.1%} vs seasonal-naive; target {fc['criterion']['target']:.0%} {'met' if fc['criterion']['met'] else 'not met'})"],
                confidence="Medium" if fc["criterion"]["achieved"] > 0 else "Low",
                caveat="Only 4 years of history (12 test months): treat forecasts as ranges, not promises."))
            cs = self.segments("customers")
            lm = [c for c in cs["clusters"] if c["name"] == "Loss-makers"]
            ch = [c for c in cs["clusters"] if c["name"] == "Champions"]
            if lm:
                c = lm[0]
                recs.append(dict(
                    priority="Medium", area="Customers",
                    title="Stop buying loss-making customers",
                    action="Limit discounts for this segment and use bundles or minimum order values instead.",
                    evidence=[f"Segment of {c['n']} customers (pre-2017) with margin {c['margin']:+.0%} and profit {c['profit']:+,.0f} on {c['share_sales']:.0%} of sales",
                              f"In the held-out year they still bought: {c['active_after']:.0%} active, profit {c['profit_after']:+,.0f}"],
                    confidence="Medium", caveat="Segments are fitted on data up to 2016 and validated on 2017 only."))
            if ch:
                c = ch[0]
                recs.append(dict(
                    priority="Low", area="Customers",
                    title="Protect the Champions segment",
                    action="Offer loyalty benefits that do not rely on deep discounts.",
                    evidence=[f"{c['n']} customers generate {c['share_sales']:.0%} of pre-2017 sales; {c['active_after']:.0%} were still active in 2017",
                              f"Their 2017 profit: {c['profit_after']:+,.0f}"], confidence="High", caveat="Descriptive segmentation, not a causal retention model."))
            ov = d.groupby(["category", "region"]).agg(s=("sales", "sum"), p=("profit", "sum")).reset_index()
            ov["m"] = ov["p"] / ov["s"]
            w = ov.sort_values("m").iloc[0]
            recs.append(dict(
                priority="Medium", area="Regions",
                title=f"Investigate {w['category']} in the {w['region']} region",
                action="Compare discount and pricing rules with the best-performing region.",
                evidence=[f"Lowest margin cell: {w['category']} / {w['region']} at {w['m']:.1%} margin on {w['s']:,.0f} sales"],
                confidence="Medium", caveat="Region effects may reflect product mix and customer mix."))
            an = self.anomalies()
            if an["cause_counts"]:
                top = an["cause_counts"][0]
                recs.append(dict(
                    priority="Medium", area="Anomalies",
                    title=f"Review flagged order lines ({top['cause'].lower()})",
                    action="Check the top flagged lines in the Anomalies page and decide whether each discount was justified.",
                    evidence=[f"Isolation Forest flagged {an['n_flagged']} lines ({an['contamination']:.0%}), total profit {an['flagged_loss']:+,.0f}",
                              f"Most common cause: {top['cause']} ({top['n']} lines)"],
                    confidence="Medium", caveat="Causes are rule-based suggestions; a human must confirm each case."))
            fsum = self.forecast_summary()
            weak = max((r for r in fsum if r["target"] != "Total"), key=lambda r: r["mae_best"] / max(r["mean_sales"], 1))
            recs.append(dict(
                priority="Low", area="Forecast quality",
                title=f"Do not rely on single-segment forecasts for {weak['target']}",
                action="Use the total forecast for planning; use segment forecasts only as a rough guide.",
                evidence=[f"{weak['target']}: MAE {weak['mae_best']:,.0f} on average monthly sales {weak['mean_sales']:,.0f} ({weak['mae_best'] / weak['mean_sales']:.0%} error)"],
                confidence="High", caveat="Small segments have fewer orders and noisier months."))
            return recs
        return self.cached("actions", run)
