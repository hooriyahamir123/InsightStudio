"""Insight Studio - Streamlit dashboard. Run: streamlit run streamlit_app.py
Uses the same tested engine (src/) as the Flask version; charts are matplotlib so no extra packages are needed."""
import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

from src import config, explore
from src.engine import Superstore

st.set_page_config(page_title="Insight Studio", page_icon="✨", layout="wide")
THEMES = {"Blue": "#2F5BEA", "Purple": "#7C3AED", "Pink": "#DB2777", "Teal": "#0F766E", "Orange": "#C2410C"}
st.sidebar.title("✨ Insight Studio")
st.sidebar.caption("Sales intelligence · Group 1")
BLUE = THEMES[st.sidebar.selectbox("🎨 Colour theme", list(THEMES))]   # BLUE = main accent colour
ORANGE, GREEN, RED, GREY = "#E69F00", "#12A07A", "#D64545", "#8A94A6"
st.markdown("""<style>
.block-container{padding-top:1.6rem} h1,h2,h3{letter-spacing:-.01em}
.hero{background:linear-gradient(135deg,#0B1226,#1B2E6B);color:#fff;border-radius:18px;padding:26px 30px;margin-bottom:18px}
.hero .big{font-size:56px;font-weight:800;line-height:1.05} .hero small{color:#9DB4FF}
.pill{display:inline-block;background:rgba(255,255,255,.12);border-radius:999px;padding:3px 12px;font-weight:600;margin-bottom:8px}
[data-testid="stMetric"]{border:1px solid ACC33;border-top:4px solid ACC;border-radius:14px;padding:12px 14px;background:ACC0F}
h1{color:ACC}
.stApp{background:radial-gradient(48vw 48vw at 8% 4%,ACC66,transparent 68%),radial-gradient(42vw 42vw at 96% 18%,rgba(236,72,153,.30),transparent 68%),radial-gradient(46vw 46vw at 72% 98%,rgba(34,211,238,.32),transparent 68%),#F4F5FA;background-attachment:fixed}
[data-testid="stHeader"]{background:transparent}
[data-testid="stSidebar"],[data-testid="stMetric"],[data-testid="stImage"],[data-testid="stDataFrame"],[data-testid="stFileUploaderDropzone"],[data-testid="stAlert"]{
background:rgba(255,255,255,.52);backdrop-filter:blur(18px) saturate(160%);-webkit-backdrop-filter:blur(18px) saturate(160%);box-shadow:0 8px 32px rgba(31,38,100,.13);border-radius:18px}
[data-testid="stSidebar"]{border-radius:0 24px 24px 0;border-right:1px solid rgba(255,255,255,.8)}
[data-testid="stMetric"]{border:1px solid rgba(255,255,255,.8);border-top:4px solid ACC}
[data-testid="stImage"]{padding:12px;border:1px solid rgba(255,255,255,.8)}
.hero{border:1px solid rgba(255,255,255,.4);box-shadow:0 12px 36px ACC40}
</style>""".replace("ACC", BLUE).replace("#1B2E6B", BLUE), unsafe_allow_html=True)


@st.cache_resource(show_spinner="Loading and cleaning data...")
def load(path: str):
    return Superstore(path)


def money(v):
    return f"-${abs(v):,.0f}" if v < 0 else f"${v:,.0f}"


def short(v):
    a = abs(v)
    s = f"{a/1e6:.2f}M" if a >= 1e6 else f"{a/1e3:.1f}K" if a >= 1e3 else f"{a:.0f}"
    return ("-$" if v < 0 else "$") + s


def fig(w=9, h=3.6):
    f, ax = plt.subplots(figsize=(w, h))
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.grid(axis="y", alpha=.25)
    return f, ax


def show(f):
    f.tight_layout()
    f.patch.set_alpha(0)
    for ax in f.axes:
        ax.patch.set_alpha(0)
    st.pyplot(f)
    plt.close(f)


# ------------------------------------------------------------------ sidebar
up = st.sidebar.file_uploader("Replace Superstore CSV (optional)", type=["csv"])
path = str(config.RAW / config.SS_FILE)
if up is not None:
    tmp = Path(config.UPLOADS)
    tmp.mkdir(parents=True, exist_ok=True)
    path = str(tmp / "superstore_upload.csv")
    Path(path).write_bytes(up.getvalue())
try:
    ss = load(path)
except Exception as e:  # noqa: BLE001
    st.error(f"Could not load the data: {e}")
    st.stop()
opts = ss.options()
page = st.sidebar.radio("Page", ["Overview", "Profit & discounts", "Forecast", "Segments", "Anomalies", "Actions", "Leaderboard", "Order explorer", "Customer 360", "Year compare", "What-if", "Data & quality"])
flt = {}
if page in ("Overview", "Profit & discounts"):
    st.sidebar.markdown("**Filters**")
    for k, lab in (("category", "Category"), ("region", "Region"), ("segment", "Segment")):
        v = st.sidebar.selectbox(lab, ["All"] + list(opts[k]), key="f_" + k)
        if v != "All":
            flt[k] = v

# ------------------------------------------------------------------ pages
if page == "Overview":
    st.title("Overview")
    c1, c2, c3 = st.columns(3)
    window = c1.selectbox("Window", [1, 3, 6, 12], index=1, format_func=lambda v: f"{v} month(s)")
    basis = c2.selectbox("Compare", ["prev", "yoy"], format_func=lambda v: "vs previous period" if v == "prev" else "vs same months last year")
    t0 = ss.truth(window=window, basis=basis, **flt)
    ends = list(reversed(t0.get("valid_ends", []))) if not t0.get("error") else []
    end = c3.selectbox("Ending", ends, format_func=lambda s: pd.Timestamp(s).strftime("%b %Y")) if ends else None
    tr = ss.truth(window=window, basis=basis, end=end, **flt) if end else t0
    if tr.get("error"):
        st.warning(tr["error"])
    else:
        st.markdown(f"""<div class="hero"><span class="pill">◎ Growth Truth Meter · {tr['verdict']}</span>
        <div class="big">{tr['reported']*100:+.1f}% <small>reported</small></div>
        <p>{tr['sentence']}</p><small>{tr['current']} vs {tr['compare']}</small></div>""", unsafe_allow_html=True)
        season = tr["reported"] - tr["oneoff"] - tr["genuine"]
        labels = ["Reported change", "One-off bulk orders", "Seasonality", "Genuine change"]
        widths = [tr["reported"], -tr["oneoff"], -season, tr["genuine"]]
        lefts = [0, tr["reported"], tr["reported"] - tr["oneoff"], 0]
        f, ax = fig(8, 2.8)
        ax.barh(labels, widths, left=lefts, color=[BLUE, ORANGE, ORANGE, GREEN if tr["genuine"] >= 0 else RED])
        ax.invert_yaxis(); ax.axvline(0, color="k", lw=.8)
        ax.xaxis.set_major_formatter(lambda v, _: f"{v*100:.0f}%")
        show(f)
    ov = ss.overview(**flt)
    k = ov["kpis"]
    cols = st.columns(6)
    for col, (lab, val) in zip(cols, [("Sales", short(k["sales"])), ("Profit", short(k["profit"])), ("Margin", f"{k['margin']*100:.1f}%"), ("Customers", f"{k['customers']:,}"), ("Avg discount", f"{k['avg_discount']*100:.1f}%"), ("Loss lines", f"{k['loss_share']*100:.1f}%")]):
        col.metric(lab, val)
    left, right = st.columns([2, 1])
    with left:
        st.subheader("Monthly sales vs seasonally adjusted")
        f, ax = fig(8, 3.4)
        x = pd.to_datetime([m["m"] + "-01" if len(m["m"]) == 7 else m["m"] for m in ov["monthly"]])
        ax.plot(x, [m["sales"] for m in ov["monthly"]], color=BLUE, label="Actual")
        ax.plot(x, [m["adjusted"] for m in ov["monthly"]], color=ORANGE, ls="--", label="Seasonally adjusted")
        ax.yaxis.set_major_formatter(lambda v, _: short(v)); ax.legend(frameon=False)
        show(f)
    with right:
        st.subheader("Seasonal index")
        f, ax = fig(4, 3.4)
        ax.bar(["J", "F", "M", "A", "M", "J", "J", "A", "S", "O", "N", "D"], ov["seasonal_index"], color=[BLUE if v >= 1 else GREY for v in ov["seasonal_index"]])
        ax.axhline(1, color="k", lw=.8, ls=":")
        show(f)
    st.subheader("Profit by sub-category")
    sc = pd.DataFrame(ov["subcats"]).sort_values("profit")
    f, ax = fig(9, 4.6)
    ax.barh(sc["sub_category"], sc["profit"], color=[RED if v < 0 else GREEN for v in sc["profit"]])
    ax.xaxis.set_major_formatter(lambda v, _: short(v))
    show(f)

elif page == "Profit & discounts":
    st.title("Profit & discounts")
    by = st.radio("Group by", ["category", "sub_category", "region", "segment", "state"], horizontal=True, index=1)
    p = ss.profit(by=by, **flt)
    df = pd.DataFrame(p["rows"])
    a, b = st.columns(2)
    with a:
        d = df.sort_values("profit").tail(20)
        f, ax = fig(5, max(3, .3 * len(d) + 1))
        ax.barh(d["name"], d["profit"], color=[RED if v < 0 else GREEN for v in d["profit"]])
        show(f)
    with b:
        st.dataframe(df[["name", "sales", "profit", "margin", "avg_discount", "loss_share"]].round(3), use_container_width=True, hide_index=True)
    st.subheader("Discount lab")
    cap = st.slider("Discount cap", 0.0, 0.6, 0.3, 0.05)
    d = ss.discount(cap=cap, **flt)
    ci = d["cap_impact"]
    m = st.columns(4)
    m[0].metric(f"Lines above {cap:.0%}", f"{ci['lines_above']:,}", f"{ci['share_lines']*100:.1f}% of lines", delta_color="off")
    m[1].metric("Their profit", short(ci["profit_above"]))
    m[2].metric("Share of all losses", f"{ci['share_of_total_loss']*100:.0f}%")
    m[3].metric("Profit at/below cap", short(ci["profit_below"]))
    lv = pd.DataFrame(d["levels"])
    f, ax = fig(9, 3)
    ax.bar([f"{v:.0%}" for v in lv["discount"]], lv["profit"], color=[RED if v < 0 else GREEN for v in lv["profit"]])
    ax.yaxis.set_major_formatter(lambda v, _: short(v)); ax.set_title("Profit by discount level")
    show(f)
    sp = d["spearman"]
    st.info(f"Spearman discount vs units: {sp['disc_qty']:+.2f}; discount vs margin: {sp['disc_margin']:+.2f} overall, {sp['disc_margin_within']:+.2f} within sub-categories. This is association in observational data, not proof of cause.")
    st.dataframe(pd.DataFrame(d["subcategories"]).round(3), use_container_width=True, hide_index=True)

elif page == "Forecast":
    st.title("Forecast")
    target = st.selectbox("Target", ss.meta()["targets"])
    p = ss.forecast(target)
    best = [m for m in p["metrics"] if m["key"] == p["best"]][0]
    c = st.columns(4)
    c[0].metric("Best model", best["model"])
    c[1].metric("MAE", money(best["mae"]))
    c[2].metric("RMSE", money(best["rmse"]))
    c[3].metric("MAE vs seasonal-naive", f"{best['vs_baseline']*100:+.1f}%")
    (st.success if p["criterion"]["met"] else st.warning)(f"Success target (>= {p['criterion']['target']:.0%} lower MAE than seasonal-naive): {'met' if p['criterion']['met'] else 'not met'}")
    names = {"snaive": "Seasonal-naive", "ma": "Moving average", "ets": "Holt-Winters ETS", "ridge": "Ridge (lags)"}
    show_m = st.multiselect("Models on chart", list(names), default=["snaive", "ets", "ridge"], format_func=lambda k: names[k])
    f, ax = fig(10, 4)
    hx = pd.to_datetime(p["history"]["dates"]); tx = pd.to_datetime(p["test"]["dates"]); fx = pd.to_datetime(p["future"]["dates"])
    ax.plot(hx, p["history"]["values"], color="#111", label="Actual")
    cols = {"snaive": ORANGE, "ma": GREY, "ets": GREEN, "ridge": "#7B5CD6"}
    for k in show_m:
        ax.plot(tx, p["test"]["preds"][k], color=cols[k], ls="--" if k in ("snaive", "ma") else "-", label=names[k])
    ax.plot(fx, p["future"]["values"], color=BLUE, lw=2.4, label="Forecast")
    ax.fill_between(fx, p["future"]["lo"], p["future"]["hi"], color=BLUE, alpha=.15)
    ax.axvline(tx[0], color=GREY, ls=":"); ax.yaxis.set_major_formatter(lambda v, _: short(v)); ax.legend(frameon=False, ncol=3)
    show(f)
    st.caption("Chronological split (train 2014-2016, test 2017). Forecast range = +/-1.28 x hold-out RMSE (about 80%).")
    mt = pd.DataFrame(p["metrics"])[["model", "mae", "rmse", "vs_baseline"]].round(3)
    st.dataframe(mt, use_container_width=True, hide_index=True)
    st.download_button("Download model comparison CSV", mt.to_csv(index=False), "model_comparison.csv", "text/csv")
    st.subheader("Largest misses")
    er = pd.DataFrame(p["errors"]).sort_values("abs_error", ascending=False).head(6)
    st.dataframe(er[["date", "actual", "pred", "error", "share"]].round(3), use_container_width=True, hide_index=True)

elif page == "Segments":
    st.title("Segments")
    kind = st.radio("Segment", ["customers", "products"], horizontal=True)
    s = ss.segments(kind)
    c = st.columns(4)
    c[0].metric("Segments (k)", s["k"]); c[1].metric("Silhouette", f"{s['silhouette']:.2f}"); c[2].metric("Min ARI (10 seeds)", f"{min(s['ari']):.2f}"); c[3].metric("Clustered", f"{s['n']:,}")
    pts = pd.DataFrame(s["points"]); names = {c_["id"]: c_["name"] for c_ in s["clusters"]}
    f, ax = fig(8, 4.4)
    pal = [BLUE, ORANGE, GREEN, RED, "#7B5CD6", GREY]
    for cid, g in pts.groupby("c"):
        ax.scatter(g["x"], g["y"], s=14, alpha=.75, color=pal[int(cid) % len(pal)], label=names.get(cid, str(cid)))
    ax.legend(frameon=False); ax.set_xlabel("PC1"); ax.set_ylabel("PC2")
    show(f)
    st.dataframe(pd.DataFrame(s["clusters"]).round(3), use_container_width=True, hide_index=True)

elif page == "Anomalies":
    st.title("Anomaly investigation")
    contam = st.slider("Share of order lines flagged", 0.01, 0.05, 0.02, 0.01)
    a = ss.anomalies(contamination=contam)
    c = st.columns(3)
    c[0].metric("Flagged lines", f"{a['n_flagged']:,}"); c[1].metric("Their sales", short(a["flagged_sales"]))
    if a.get("flagged_loss") is not None:
        c[2].metric("Their profit", short(a["flagged_loss"]))
    mo = pd.DataFrame(a["months"])
    f, ax = fig(10, 3.4)
    x = pd.to_datetime(mo["month"] + "-01")
    ax.plot(x, mo["actual"], color=BLUE, label="Actual"); ax.plot(x, mo["expected"], color=GREY, ls="--", label="Expected")
    fl = mo[mo["flag"]]
    ax.scatter(pd.to_datetime(fl["month"] + "-01"), fl["actual"], s=90, facecolors="none", edgecolors=RED, lw=2, label="Unusual month")
    ax.yaxis.set_major_formatter(lambda v, _: short(v)); ax.legend(frameon=False)
    show(f)
    if len(fl):
        st.dataframe(fl[["month", "actual", "expected", "z", "cause"]].round(2), use_container_width=True, hide_index=True)
    ln = pd.DataFrame(a["lines"]).drop(columns=["causes"], errors="ignore")
    st.dataframe(ln, use_container_width=True, hide_index=True)
    st.download_button("Download flagged lines CSV", ln.to_csv(index=False), "anomalies.csv", "text/csv")
    st.caption("Isolation Forest (200 trees, seed 42). Causes are rule-based suggestions that a person must confirm.")

elif page == "Actions":
    st.title("Recommendations")
    pr = st.radio("Priority", ["All", "High", "Medium", "Low"], horizontal=True)
    for r in ss.actions():
        if pr != "All" and r["priority"] != pr:
            continue
        with st.container(border=True):
            st.markdown(f"**{r['title']}**  \n`{r['priority']} priority` · `{r['area']}` · `confidence: {r['confidence']}`")
            st.write(r["action"])
            for e in r["evidence"]:
                st.markdown(f"- {e}")
            if r.get("caveat"):
                st.caption("Caveat: " + r["caveat"])

elif page == "Leaderboard":
    st.title("🏆 Leaderboard")
    a, b = st.columns(2)
    by = a.selectbox("Rank", list(explore.LEADER_KEYS), format_func=str.title)
    metric = b.selectbox("By", ["sales", "profit", "units"], format_func=str.title)
    lb = explore.leaderboard(ss.df, by, metric)
    for col, key, title in zip(st.columns(2), ("top", "bottom"), ("Top 10", "Bottom 10")):
        col.subheader(title)
        col.dataframe(pd.DataFrame(lb[key]).round(2), use_container_width=True, hide_index=True)

elif page == "Order explorer":
    st.title("🔎 Order explorer")
    a, b, c = st.columns([3, 1, 1])
    q = a.text_input("Search product, order ID, customer ID, state or city")
    year = b.selectbox("Year", ["All"] + sorted(ss.df["order_date"].dt.year.unique().tolist(), reverse=True))
    loss = c.checkbox("Loss-making only")
    d = explore.filter_orders(ss.df, q, None if year == "All" else year, loss)
    m = st.columns(3)
    m[0].metric("Matching lines", f"{len(d):,}"); m[1].metric("Sales", short(d["sales"].sum())); m[2].metric("Profit", short(d["profit"].sum()))
    st.dataframe(d.head(500), use_container_width=True, hide_index=True)
    st.download_button("Download all matching lines (CSV)", d.to_csv(index=False), "orders.csv", "text/csv")

elif page == "Customer 360":
    st.title("👤 Customer 360")
    q = st.text_input("Search customer ID (e.g. AB-10)")
    found = explore.customer_search(ss.df, q)
    if not found:
        st.warning("No customer matches.")
    else:
        cid = st.selectbox("Customer", [r["customer_id"] for r in found], format_func=lambda c: f"{c} · {short(next(r['sales'] for r in found if r['customer_id'] == c))}")
        p = explore.customer_profile(ss.df, cid)
        m = st.columns(5)
        m[0].metric("Segment", p["segment"]); m[1].metric("Sales", short(p["sales"])); m[2].metric("Orders", p["orders"]); m[3].metric("Profit", short(p["profit"])); m[4].metric("Last order", p["last"])
        st.caption(f"{p['city']}, {p['state']} · customer since {p['first']} · {p['days_since']} days before the data ends")
        mo = pd.DataFrame(p["monthly"])
        f, ax = fig(9, 3)
        ax.bar(mo["m"], mo["sales"], color=BLUE); ax.set_xticks(ax.get_xticks()[::max(1, len(mo) // 10)]); plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
        ax.yaxis.set_major_formatter(lambda v, _: short(v)); show(f)
        a, b = st.columns(2)
        a.subheader("Top products"); a.dataframe(pd.DataFrame(p["products"]).round(2), use_container_width=True, hide_index=True)
        b.subheader("Recent order lines"); b.dataframe(pd.DataFrame(p["recent"]).round(2), use_container_width=True, hide_index=True)

elif page == "Year compare":
    st.title("📊 Year compare")
    yrs = sorted(ss.df["order_date"].dt.year.unique().tolist())
    a, b = st.columns(2)
    y1 = a.selectbox("From", yrs, index=len(yrs) - 2); y2 = b.selectbox("To", yrs, index=len(yrs) - 1)
    cmp_ = explore.year_compare(ss.df, y1, y2)
    m = st.columns(4)
    for col, (lab, key, fm) in zip(m, [("Sales", "sales", short), ("Profit", "profit", short), ("Orders", "orders", str), ("Customers", "customers", str)]):
        old, new = cmp_["k1"][key], cmp_["k2"][key]
        col.metric(lab, fm(new), f"{(new - old) / abs(old) * 100:+.1f}% vs {y1}" if old else None)
    for key in ("category", "region"):
        t = pd.DataFrame(cmp_[key]); st.subheader(f"Sales by {key}")
        f, ax = fig(9, 2.8); x = range(len(t))
        ax.bar([i - .2 for i in x], t["sales1"], .4, color=GREY, label=str(y1)); ax.bar([i + .2 for i in x], t["sales2"], .4, color=BLUE, label=str(y2))
        ax.set_xticks(list(x)); ax.set_xticklabels(t["name"]); ax.yaxis.set_major_formatter(lambda v, _: short(v)); ax.legend(frameon=False); show(f)

elif page == "What-if":
    st.title("🎛️ What-if simulator")
    cap = st.slider("Maximum discount allowed (%)", 0, 80, 20, 5) / 100
    keep = st.slider("Affected lines that still sell (%)", 0, 100, 70, 5) / 100
    w = explore.what_if(ss.df, cap, keep)
    m = st.columns(4)
    m[0].metric("Profit now", short(w["profit_before"]))
    m[1].metric("Profit in scenario", short(w["profit_after"]), short(w["profit_after"] - w["profit_before"]))
    m[2].metric("Sales in scenario", short(w["sales_after"]), short(w["sales_after"] - w["sales_before"]))
    m[3].metric("Lines affected", f"{w['lines_affected']:,}")
    f, ax = fig(8, 2.4)
    ax.barh(["Now", "Scenario"], [w["profit_before"], w["profit_after"]], color=[GREY, BLUE])
    ax.invert_yaxis(); ax.xaxis.set_major_formatter(lambda v, _: short(v))
    show(f)
    st.info("A scenario, not a prediction: same unit cost and quantity for each line that still sells.")

else:
    st.title("Data & quality")
    q = ss.quality()
    c = st.columns(4)
    c[0].metric("Raw rows", f"{q['rows_raw']:,}"); c[1].metric("Clean rows", f"{q['rows_clean']:,}"); c[2].metric("Columns", q["columns"]); c[3].metric("Range", f"{q['date_min'][:7]} → {q['date_max'][:7]}")
    st.subheader("Validation checks")
    st.dataframe(pd.DataFrame(q["checks"]), use_container_width=True, hide_index=True)
    st.subheader("Cleaning log")
    cl = pd.DataFrame(q["cleaning_log"])
    st.dataframe(cl, use_container_width=True, hide_index=True)
    st.download_button("Download cleaning log CSV", cl.to_csv(index=False), "cleaning_log.csv", "text/csv")
    st.subheader("Data dictionary")
    st.dataframe(pd.DataFrame(q["dictionary"], columns=["Column", "Type", "Role"]), use_container_width=True, hide_index=True)
